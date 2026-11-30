import http.client
import json
import math
import re
import string
import time
import urllib.error
import urllib.parse

from ..core import country
from ..core.source import Source, SourceInfo

SERVICE = "https://clc.gios.gov.pl/arcgis/rest/services/CLC/CLC2018/MapServer/0/query"
POLYGONS = 150_510
PAGE = 1000
PAUSE_S = 0.3
OUTAGE_ROUNDS = 5
OUTAGE_WAIT_S = 120
CELL = 0.0025
NODATA = "."
MAX_SLIVER_PX = 2

CLC_CODES = [
    111, 112, 121, 122, 123, 124, 131, 132, 133, 141, 142, 211, 212, 213, 221, 222, 223, 231, 241, 242, 243, 244,
    311, 312, 313, 321, 322, 323, 324, 331, 332, 333, 334, 335, 411, 412, 421, 422, 423, 511, 512, 521, 522, 523,
]
CHARS = string.ascii_lowercase + string.ascii_uppercase
WATER_CODES = [511, 512, 521, 523]

NOTE = (
    "Pixel (col, row) is the square lon0 + col*dlon .. +dlon, lat0 - row*dlat - dlat .. lat0 - row*dlat: "
    "lon0 is the WEST EDGE of column 0 and lat0 the NORTH EDGE of row 0 (not pixel centres); rows run north to south, "
    "dlon = dlat = 0.0025 degrees, both positive. The pixel centre is (lon0 + (col + 0.5)*dlon, lat0 - (row + 0.5)*dlat). "
    "The grid is the extent of the data rounded out to multiples of 0.0025 degrees (not the download window). "
    "Selection rule: a pixel takes the class of the CLC 2018 polygon that contains its centre (even-odd rule, so holes stay "
    "open; where polygons overlap after simplification the later FID wins). The service simplifies each polygon on its own "
    "(0.001 degrees), which leaves slivers between neighbours: a run of at most 2 empty pixels with a class on both sides "
    "(checked along rows, then along columns) takes the class of the nearer side (the left or upper one on a tie). A pixel "
    "with no polygon left (outside Poland and about 1 km beyond its border) is `nodata` and "
    "belongs to no class. Legend values are integer CLC level-3 codes. Codes 511, 512, 521, 523 (`water_codes`) are water "
    "and not land. Geometry was simplified by the service (maxAllowableOffset 0.001 degrees, 4 decimals); minimum mapping unit is 25 ha."
)


def _expected_pages():
    return [(start, min(start + PAGE, POLYGONS)) for start in range(0, POLYGONS, PAGE)]


def page_url(a, b):
    where = urllib.parse.quote(f"FID>={a} AND FID<{b}")
    return (
        f"{SERVICE}?where={where}&outFields=FID,CODE_18,Area_Ha&outSR=4326"
        "&geometryPrecision=4&maxAllowableOffset=0.001&f=geojson"
    )


def count_url():
    where = urllib.parse.quote(f"FID>=0 AND FID<{POLYGONS * 2}")
    return f"{SERVICE}?where={where}&returnCountOnly=true&f=json"


class Raster:
    def __init__(self, west, north, cols, rows):
        self.cols, self.rows = cols, rows
        self.left = round(west / CELL)
        self.top = round(north / CELL)
        self.cells = bytearray(cols * rows)

    def paint(self, rings, value):
        by_row = {}
        for ring in rings:
            for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
                if y1 == y2:
                    continue
                if y1 > y2:
                    x1, y1, x2, y2 = x2, y2, x1, y1
                for r in range(math.ceil(y1 / CELL - 0.5), math.ceil(y2 / CELL - 0.5)):
                    i = self.top - 1 - r
                    if 0 <= i < self.rows:
                        by_row.setdefault(i, []).append(x1 + ((r + 0.5) * CELL - y1) * (x2 - x1) / (y2 - y1))
        stamp = bytes([value])
        for i, xs in by_row.items():
            xs.sort()
            for xa, xb in zip(xs[0::2], xs[1::2]):
                c0 = max(math.ceil(xa / CELL - 0.5) - self.left, 0)
                c1 = min(math.ceil(xb / CELL - 0.5) - self.left, self.cols)
                if c1 > c0:
                    self.cells[i * self.cols + c0 : i * self.cols + c1] = stamp * (c1 - c0)

    def close_gaps(self):
        self.cells = _close_runs(self.cells, self.cols, self.rows, 1)
        self.cells = _close_runs(self.cells, self.cols, self.rows, self.cols)


_RUN = re.compile(rb"(?<=[^\x00])\x00{1,%d}(?=[^\x00])" % MAX_SLIVER_PX)


def _close_runs(cells, cols, rows, step):
    lines, length = (rows, cols) if step == 1 else (cols, rows)
    for k in range(lines):
        sl = slice(k * cols, (k + 1) * cols) if step == 1 else slice(k, None, cols)
        line = bytes(cells[sl])
        if 0 not in line:
            continue
        out = bytearray(line)
        for m in _RUN.finditer(line):
            a, b = m.span()
            half = (b - a + 1) // 2
            out[a : a + half] = line[a - 1 : a] * half
            out[a + half : b] = line[b : b + 1] * (b - a - half)
        cells[sl] = out
    return cells


def polygons(geometry):
    if geometry is None:
        return []
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return geometry["coordinates"]
    raise ValueError(f"unexpected geometry type {geometry['type']}")


class PlClc(Source):
    info = SourceInfo(
        id="pl_clc",
        title="CORINE Land Cover 2018 (CLC18_PL)",
        publisher="Główny Inspektorat Ochrony Środowiska (GIOŚ), Instytut Geodezji i Kartografii (IGiK)",
        homepage="https://clc.gios.gov.pl/",
        license="Free for any use; credit IGiK / GIOŚ / the European Union (CORINE Land Cover 2018, clc.gios.gov.pl) and state that the data were processed",
        description="Land cover polygons (150,510 of them, 44-class CORINE nomenclature, 25 ha minimum unit) of Poland plus about 1 km "
        "beyond its border, read page by page from GIOŚ's ArcGIS service and rasterised to a 0.0025 degree lon/lat grid. "
        "Each hex's land-cover shares and biome come from the pixels inside it.",
        used_for=["Hex land cover (biomes)", "Forest / cropland / urban shares"],
        attribution="Projekt Corine Land Cover 2018 w Polsce został zrealizowany przez Instytut Geodezji i Kartografii i sfinansowany ze środków Unii Europejskiej. Wyniki projektu zostały pozyskane ze strony internetowej Głównego Inspektoratu Ochrony Środowiska clc.gios.gov.pl. Dane zostały przetworzone na potrzeby mapy.",
    )

    def _page_files(self):
        return [(a, b, f"fid_{a:06d}.json") for a, b in _expected_pages()]

    def _read_page(self, rel, a, b):
        with open(self.raw_dir / rel, encoding="utf-8") as f:
            body = json.load(f)
        feats = body.get("features")
        if feats is None or len(feats) != b - a:
            raise ValueError(f"{rel}: {None if feats is None else len(feats)} features, expected {b - a} ({str(body)[:120]})")
        return feats

    def fetch(self, force=False):
        self._get(count_url(), "count.json", force)
        count = json.loads((self.raw_dir / "count.json").read_text(encoding="utf-8")).get("count")
        if count != POLYGONS:
            self.discard("count.json")
            raise ValueError(f"the service reports {count} polygons, expected {POLYGONS}")
        for a, b, rel in self._page_files():
            cached = (self.raw_dir / rel).exists() and not force
            self._get(page_url(a, b), rel, force, check=lambda a=a, b=b, rel=rel: self._read_page(rel, a, b))
            if not cached:
                time.sleep(PAUSE_S)

    def _get(self, url, rel, force, check=None):
        for n in range(1, OUTAGE_ROUNDS + 1):
            try:
                self.download(url, rel, force=force)
                if check:
                    check()
                return
            except ValueError as exc:
                self.discard(rel)
                err = exc
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as exc:
                err = exc
            if n == OUTAGE_ROUNDS:
                raise err
            print(f"      {rel}: {err}; host unavailable, waiting {OUTAGE_WAIT_S}s (round {n}/{OUTAGE_ROUNDS})")
            time.sleep(OUTAGE_WAIT_S)
            force = False

    def process(self):
        west, south, east, north = country.BBOX
        cols, rows = round((east - west) / CELL), round((north - south) / CELL)
        raster = Raster(west, north, cols, rows)
        codes_seen, fids, attribute_ha = {}, set(), 0.0
        for a, b, rel in self._page_files():
            for ft in self._read_page(rel, a, b):
                p = ft["properties"]
                fid, code = p["FID"], int(p["CODE_18"])
                if code not in CLC_CODES:
                    raise ValueError(f"FID {fid}: unknown CLC code {code}")
                if fid in fids or not a <= fid < b:
                    raise ValueError(f"FID {fid} duplicated or outside page {rel}")
                fids.add(fid)
                attribute_ha += p["Area_Ha"]
                value = codes_seen.setdefault(code, len(codes_seen) + 1)
                for poly in polygons(ft["geometry"]):
                    raster.paint(poly, value)
        if len(fids) != POLYGONS:
            raise ValueError(f"{len(fids)} unique FIDs, expected {POLYGONS}")
        raster.close_gaps()
        used = sorted(codes_seen)
        char_of = {code: CHARS[CLC_CODES.index(code)] for code in used}
        table = bytearray(NODATA.encode()) + bytearray(256 - 1)
        for code, value in codes_seen.items():
            table[value] = ord(char_of[code])

        lines = [bytes(raster.cells[i * cols : (i + 1) * cols]) for i in range(rows)]
        filled = [i for i, line in enumerate(lines) if line.count(0) < cols]
        i0, i1 = filled[0], filled[-1] + 1
        c0 = min(cols - len(lines[i].lstrip(b"\0")) for i in filled)
        c1 = max(len(lines[i].rstrip(b"\0")) for i in filled)
        if i0 == 0 or i1 == rows or c0 == 0 or c1 == cols:
            raise ValueError("CLC data reaches the edge of the download window; widen country.BBOX")
        raster_ha = 0.0
        out = []
        for i in range(i0, i1):
            line = lines[i][c0:c1]
            lat = north - (i + 0.5) * CELL
            raster_ha += (len(line) - line.count(0)) * 111.32 * math.cos(math.radians(lat)) * CELL * 111.2 * CELL * 100
            out.append(line.translate(bytes(table)).decode("ascii"))
        return {
            "vintage": "CORINE Land Cover 2018 (CLC18_PL)",
            "_files": ["count.json"] + [rel for _, _, rel in self._page_files()],
            "crs": "EPSG:4326",
            "lon0": raster.left * CELL + c0 * CELL,
            "lat0": (raster.top - i0) * CELL,
            "dlon": CELL, "dlat": CELL,
            "cols": c1 - c0, "rows_n": i1 - i0,
            "nodata": NODATA,
            "legend": {char_of[code]: code for code in used},
            "water_codes": WATER_CODES,
            "polygons": len(fids),
            "attribute_ha": round(attribute_ha),
            "raster_ha": round(raster_ha),
            "note": NOTE,
            "rows": out,
        }
