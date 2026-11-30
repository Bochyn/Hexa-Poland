import math
import time
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict

from ..core.geo import puwg92_to_lonlat
from ..core.source import Source, SourceInfo

BASE = "https://opendata.geoportal.gov.pl/bdoo/2026"
CODES = [f"{n:02d}" for n in range(2, 33, 2)]
PAUSE_S = 0.3
MIN_VERTEX_M = 50.0
SNAP_M = 10.0
BRIDGE_M = 5000.0
MIN_LAKE_KM2 = 1.0
MIN_LINE_VERTEX_M = 100.0
MIN_DRAWN_VERTEX_M = 20.0
REGIONAL_CLASS = "DW"
ROAD_CODE = {"autostrada": "A", "droga ekspresowa": "S"}

NS_OT = "{urn:gugik:specyfikacje:gmlas:bazaDanychObiektowTopograficznych10k:2.0}"
NS_GML = "{http://www.opengis.net/gml/3.2}"
LAKE_KIND = "woda stojąca"


def _pairs(text):
    v = [float(t) for t in text.split()]
    return list(zip(v[0::2], v[1::2]))


def thin(pts, min_m=MIN_VERTEX_M, closed=False):
    out = [pts[0]]
    for p in pts[1:-1]:
        if math.dist(p, out[-1]) >= min_m:
            out.append(p)
    out.append(pts[-1])
    if closed and len(out) < 4:
        return None
    return out


def shoelace_m2(ring):
    s = 0.0
    for (a, b), (c, d) in zip(ring, ring[1:] + ring[:1]):
        s += a * d - c * b
    return abs(s) / 2


def _lonlat(pts):
    return [[round(lon, 5), round(lat, 5)] for lon, lat in (puwg92_to_lonlat(x, y) for x, y in pts)]


def stitch(segs, tol=SNAP_M):
    cell = lambda p: (round(p[0] / tol), round(p[1] / tol))
    index = defaultdict(list)
    for i, s in enumerate(segs):
        index[cell(s[0])].append((i, 0))
        index[cell(s[-1])].append((i, 1))
    used = [False] * len(segs)

    def candidates(p):
        cx, cy = cell(p)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for i, e in index.get((cx + dx, cy + dy), ()):
                    s = segs[i]
                    if not used[i] and math.dist(s[-e], p) <= tol:
                        yield i, e

    def turn(chain, s):
        a = math.atan2(chain[-1][1] - chain[-2][1], chain[-1][0] - chain[-2][0])
        b = math.atan2(s[1][1] - s[0][1], s[1][0] - s[0][0])
        return abs((b - a + math.pi) % (2 * math.pi) - math.pi)

    def grow(chain, members):
        while True:
            options = []
            for i, e in candidates(chain[-1]):
                s = segs[i] if e == 0 else segs[i][::-1]
                options.append((turn(chain, s), i, s))
            if not options:
                return chain
            _, i, s = min(options, key=lambda o: o[0])
            used[i] = True
            members.append(i)
            chain = chain + s[1:]

    chains = []
    for i in sorted(range(len(segs)), key=lambda k: -len(segs[k])):
        if used[i]:
            continue
        used[i] = True
        members = [i]
        chain = grow(list(segs[i]), members)
        chain = grow(chain[::-1], members)[::-1]
        chains.append((chain, members))
    return chains


def length_m(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


class PlBdoo(Source):
    info = SourceInfo(
        id="pl_bdoo",
        title="BDOO 2026: rivers, lakes, national roads and rail",
        publisher="Główny Urząd Geodezji i Kartografii (GUGiK)",
        homepage="https://dane.gov.pl/pl/dataset/1371,baza-danych-obiektow-ogolnogeograficznych-bdoo",
        license="Free for any use (GUGiK open data); credit GUGiK",
        description="General-geographic database (1:250,000), 16 voivodeship packages; layers OT_SWRS_L (rivers), OT_PTWP_A (surface water polygons), OT_SKDR_L (roads) and OT_SKTR_L (rail).",
        used_for=["Map: rivers and lakes", "River and lake names", "Roads and rail on the hex map", "Smooth road and rail lines with their lengths"],
    )

    def _path(self, code):
        return f"PL.PZGiK.201.{code}.zip"

    def fetch(self, force=False):
        for code in CODES:
            rel = self._path(code)
            cached = (self.raw_dir / rel).exists() and not force
            self.download(f"{BASE}/{rel}", rel, force=force, expect_binary=True)
            if not cached:
                time.sleep(PAUSE_S)

    def _features(self, code, layer):
        with zipfile.ZipFile(self.raw_dir / self._path(code)) as z:
            member = next(n for n in z.namelist() if n.endswith(f"__{layer}.gml"))
            with z.open(member) as f:
                for _, el in ET.iterparse(f):
                    if el.tag == NS_OT + layer:
                        yield el
                        el.clear()

    def _rivers(self):
        groups = defaultdict(list)
        for code in CODES:
            for el in self._features(code, "OT_SWRS_L"):
                pos = el.find(f".//{NS_GML}posList")
                pts = _pairs(pos.text)
                if len(pts) < 2:
                    continue
                name = (el.findtext(NS_OT + "nazwa") or "").strip() or None
                mphp = (el.findtext(NS_OT + "identyfikatorMPHP") or "").strip() or None
                w = el.findtext(NS_OT + "szerokosc")
                width = float(w) if w else None
                key = ("m", mphp) if mphp else ("n", name) if name else ("x", len(groups))
                groups[key].append((pts, name, width, mphp))
        out = []
        for items in groups.values():
            chains = stitch([it[0] for it in items])
            if items[0][3]:
                bridged = stitch([c for c, _ in chains], BRIDGE_M)
                chains = [(c, [i for k in ks for i in chains[k][1]]) for c, ks in bridged]
            for chain, members in chains:
                part = [items[i] for i in members]
                names, widths = Counter(), []
                for pts, name, width, _ in part:
                    if name:
                        names[name] += length_m(pts)
                    if width is not None:
                        widths.append(width)
                out.append(
                    {
                        "name": names.most_common(1)[0][0] if names else None,
                        "mphp": part[0][3],
                        "width_m": max(widths) if widths else None,
                        "coords": _lonlat(thin(chain)),
                        "_len": length_m(chain),
                    }
                )
        out.sort(key=lambda r: -r["_len"])
        for r in out:
            del r["_len"]
        return out

    def _lakes(self):
        pieces = {}
        for code in CODES:
            for el in self._features(code, "OT_PTWP_A"):
                if el.findtext(NS_OT + "rodzaj") != LAKE_KIND:
                    continue
                name = (el.findtext(NS_OT + "nazwa") or "").strip() or None
                mphp = (el.findtext(NS_OT + "identyfikatorMPHP") or "").strip() or None
                outer = [_pairs(p.text) for p in el.iterfind(f".//{NS_GML}exterior//{NS_GML}posList")]
                inner = [_pairs(p.text) for p in el.iterfind(f".//{NS_GML}interior//{NS_GML}posList")]
                if not outer:
                    continue
                area = sum(shoelace_m2(r) for r in outer) - sum(shoelace_m2(r) for r in inner)
                key = (name, mphp) if name and mphp else ("id", el.findtext(NS_OT + "lokalnyId"))
                lake = pieces.setdefault(key, {"name": name, "area_m2": 0.0, "rings": []})
                lake["area_m2"] += area
                lake["rings"] += [r for r in (thin(r, closed=True) for r in outer + inner) if r]
        return sorted(
            (
                {"name": l["name"], "area_km2": round(l["area_m2"] / 1e6, 2), "rings": [_lonlat(r) for r in l["rings"]]}
                for l in pieces.values()
                if l["area_m2"] / 1e6 >= MIN_LAKE_KM2 and l["rings"]
            ),
            key=lambda l: -l["area_km2"],
        )

    def _roads(self):
        out = []
        for code in CODES:
            for el in self._features(code, "OT_SKDR_L"):
                if el.findtext(NS_OT + "kategoriaIstnienia") != "eksploatowany" or el.findtext(NS_OT + "kategoriaZarzadzania") != "krajowa":
                    continue
                pts = [p for pos in el.iterfind(f".//{NS_GML}posList") for p in _pairs(pos.text)]
                if len(pts) < 2:
                    continue
                cls = ROAD_CODE.get(el.findtext(NS_OT + "klasaDrogi"), "DK")
                out.append({"class": cls, "number": (el.findtext(NS_OT + "numerDrogi") or "").strip() or None,
                            "coords": _lonlat(thin(pts, MIN_LINE_VERTEX_M))})
        return out

    def _rail(self):
        out = []
        for code in CODES:
            for el in self._features(code, "OT_SKTR_L"):
                if el.findtext(NS_OT + "kategoriaIstnienia") != "eksploatowany" or el.findtext(NS_OT + "rodzajTorow") == "tor wąski":
                    continue
                pts = [p for pos in el.iterfind(f".//{NS_GML}posList") for p in _pairs(pos.text)]
                if len(pts) < 2:
                    continue
                tracks = (el.findtext(NS_OT + "liczbaTorow") or "").strip()
                out.append({"line": (el.findtext(NS_OT + "numerLinii") or "").strip() or None,
                            "tracks": int(tracks) if tracks.isdigit() else None,
                            "electrified": el.findtext(NS_OT + "rodzajTrakcji") == "zelektryfikowana",
                            "coords": _lonlat(thin(pts, MIN_LINE_VERTEX_M))})
        return out

    def _road_lines(self):
        out = []
        for code in CODES:
            for el in self._features(code, "OT_SKDR_L"):
                manager = el.findtext(NS_OT + "kategoriaZarzadzania")
                if el.findtext(NS_OT + "kategoriaIstnienia") != "eksploatowany" or manager not in ("krajowa", "wojewódzka"):
                    continue
                numbers = [(n.text or "").strip() for n in el.iterfind(NS_OT + "numerDrogi")]
                numbers = [n for n in numbers if n]
                number = next((n for n in numbers if not n.startswith("E")), numbers[0] if numbers else None)
                european = next((n for n in numbers if n.startswith("E")), None)
                cls = ROAD_CODE.get(el.findtext(NS_OT + "klasaDrogi"), "DK") if manager == "krajowa" else REGIONAL_CLASS
                for pos in el.iterfind(f".//{NS_GML}posList"):
                    pts = _pairs(pos.text)
                    if len(pts) < 2:
                        continue
                    out.append({"manager": manager, "class": cls, "number": number, "european": european,
                                "length_m": round(length_m(pts), 1),
                                "coords": _lonlat(thin(pts, MIN_DRAWN_VERTEX_M))})
        return out

    def _rail_lines(self):
        out = []
        for code in CODES:
            for el in self._features(code, "OT_SKTR_L"):
                if el.findtext(NS_OT + "kategoriaIstnienia") != "eksploatowany" or el.findtext(NS_OT + "rodzajTorow") == "tor wąski":
                    continue
                tracks = (el.findtext(NS_OT + "liczbaTorow") or "").strip()
                line = (el.findtext(NS_OT + "numerLinii") or "").strip() or None
                for pos in el.iterfind(f".//{NS_GML}posList"):
                    pts = _pairs(pos.text)
                    if len(pts) < 2:
                        continue
                    out.append({"line": line, "tracks": int(tracks) if tracks.isdigit() else None,
                                "electrified": el.findtext(NS_OT + "rodzajTrakcji") == "zelektryfikowana",
                                "length_m": round(length_m(pts), 1), "coords": _lonlat(thin(pts, MIN_DRAWN_VERTEX_M))})
        return out

    def process(self):
        rivers = self._rivers()
        lakes = self._lakes()
        return {
            "vintage": "BDOO 2026 (object versions 2026-04-27)",
            "_files": [self._path(c) for c in CODES],
            "river_rule": (
                "All OT_SWRS_L segments (rodzaj 'rzeka' and 'strumień, potok lub struga'). Segments are grouped by identyfikatorMPHP "
                "(by name when the id is missing; a segment with neither stands alone) and joined into chains by endpoints within "
                f"{SNAP_M:g} m, across voivodeship files. At a branch the segment that turns least is taken. "
                f"Chains of one MPHP id are then joined across gaps up to {BRIDGE_M:g} m (reservoirs, towns) by a straight line, so a bridged river counts as one chain; "
                "what is still apart (side arms, real ends) stays as separate chains, all kept (no MultiLine). Chains are sorted longest first. "
                "name = the name carrying most length in the chain; mphp = the group id (null when absent); "
                "width_m = the maximum szerokosc of the chain's segments (null when none has one). "
                f"Coordinates are lon/lat, 5 decimals, vertices closer than {MIN_VERTEX_M:g} m dropped."
            ),
            "lake_rule": (
                f"OT_PTWP_A polygons with rodzaj '{LAKE_KIND}' (standing water: lakes and reservoirs; 'woda płynąca' and 'woda morska' dropped). "
                "Polygons with the same name and identyfikatorMPHP (a lake cut by a voivodeship border) are merged. "
                "area_km2 = exterior rings minus interior rings, shoelace in EPSG:2180 metres, before reprojection. "
                f"Kept: area at least {MIN_LAKE_KM2:g} km2. rings = all exterior rings then holes, closed, lon/lat 5 decimals, "
                f"vertices closer than {MIN_VERTEX_M:g} m dropped. name is null when missing."
            ),
            "road_rule": (
                "OT_SKDR_L segments with kategoriaIstnienia 'eksploatowany' and kategoriaZarzadzania 'krajowa' (national roads). "
                "class = A for klasaDrogi 'autostrada', S for 'droga ekspresowa', DK otherwise; number = numerDrogi as published "
                "(may be a European E-number such as E77; null when empty). "
                f"Coordinates are lon/lat, 5 decimals, vertices closer than {MIN_LINE_VERTEX_M:g} m dropped."
            ),
            "rail_rule": (
                "OT_SKTR_L segments with kategoriaIstnienia 'eksploatowany'; narrow-gauge tracks ('tor wąski') dropped. "
                "line = numerLinii (null when empty), tracks = liczbaTorow (null when missing), electrified = rodzajTrakcji "
                f"'zelektryfikowana'. Coordinates are lon/lat, 5 decimals, vertices closer than {MIN_LINE_VERTEX_M:g} m dropped."
            ),
            "roads_lines_rule": (
                "OT_SKDR_L segments with kategoriaIstnienia 'eksploatowany' and kategoriaZarzadzania 'krajowa' or 'wojewódzka', one record per "
                "geometry part. manager = the kategoriaZarzadzania; class = A, S or DK for national roads as in road_rule, DW for every voivodeship road; "
                "number = the first numerDrogi that is not a European number (A4 beside E40 gives A4), else the first one (null when empty); european = the segment's European number such as E40, or null; "
                "length_m = the part's length in EPSG:2180 metres, measured before thinning. "
                f"Coordinates are lon/lat, 5 decimals, vertices closer than {MIN_DRAWN_VERTEX_M:g} m dropped."
            ),
            "rail_lines_rule": (
                "The segments of rail_rule, one record per geometry part, with length_m = the part's length in EPSG:2180 metres, measured before "
                f"thinning. Coordinates are lon/lat, 5 decimals, vertices closer than {MIN_DRAWN_VERTEX_M:g} m dropped."
            ),
            "rivers": rivers,
            "lakes": lakes,
            "roads": self._roads(),
            "rail": self._rail(),
            "roads_lines": self._road_lines(),
            "rail_lines": self._rail_lines(),
        }
