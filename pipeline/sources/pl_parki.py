from __future__ import annotations

import io
import json
import zipfile

from ..core.geo import Albers
from ..core.source import Source, SourceInfo
from ..core.xlsx import Book, num

GUS_URL = "https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/5484/1/26/1/ochrona_srodowiska_2025_tablice.zip"
GUS_FILE = "ochrona_srodowiska_2025_tablice.zip"
WFS_URL = ("https://sdi.gdos.gov.pl/wfs?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=GDOS:ParkiNarodowe"
           "&outputFormat=application/json&srsName=EPSG:4326")
WFS_FILE = "parki_narodowe.json"


CHAPTER = "Chapter 5"
SHEET = "TABL. 9(175)"
TOLERANCE_DEG = 0.002
MIN_RING_KM2 = 0.3
RULE = (
    "Visitors: GUS 'Ochrona środowiska 2025', table 9(175), 'The number of tourists in thousands of people' in 2024, "
    "times 1 000. A count given in whole thousands only (no digit below the thousands) is flagged as estimated: GUS repeats "
    "some directorate estimates. Outlines: GDOŚ WFS layer ParkiNarodowe, the features without '- otulina' (buffer "
    "zone), simplified with a 0.002 degree (about 200 m) Douglas-Peucker tolerance; rings under 0.3 km2 are dropped. "
    "Area is computed from the unsimplified outline with an equal-area projection."
)


def parse_visits(rows: list[dict]) -> dict[str, tuple[int | None, bool]]:
    out = {}
    for r in rows:
        name, thousands = r.get("A", ""), num(r.get("M"))
        if not name or "M" not in r or name.isupper() or "O G" in name:
            continue
        visits = None if thousands is None else round(thousands * 1000)
        out[name] = (visits, visits is not None and visits % 1000 == 0)
    return out


def match_name(gus: str, gdos_names: list[str]) -> str | None:
    for n in gdos_names:
        core = n.replace("Park Narodowy", "").replace(" z siedzibą w Zawoi", "").strip()
        if core == gus:
            return n
    return None


def simplify(ring: list[tuple[float, float]], tol: float) -> list[tuple[float, float]]:
    n = len(ring)
    if n <= 4:
        return list(ring)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = ring[a], ring[b]
        dx, dy = bx - ax, by - ay
        norm = (dx * dx + dy * dy) ** 0.5
        far, far_d = -1, tol
        for i in range(a + 1, b):
            px, py = ring[i]
            d = abs(dy * (px - ax) - dx * (py - ay)) / norm if norm else ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
            if d > far_d:
                far, far_d = i, d
        if far >= 0:
            keep[far] = True
            stack += [(a, far), (far, b)]
    return [p for p, k in zip(ring, keep) if k]


_ALBERS = None


def ring_km2(ring) -> float:
    global _ALBERS
    _ALBERS = _ALBERS or Albers()
    pts = [_ALBERS(lon, lat) for lon, lat in ring]
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:]))) / 2


def polygon_km2(poly: list) -> float:
    return ring_km2(poly[0]) - sum(ring_km2(h) for h in poly[1:])


class PlParki(Source):
    info = SourceInfo(
        id="pl_parki",
        title="National parks: visitors and outlines",
        publisher="Statistics Poland (GUS); General Directorate for Environmental Protection (GDOŚ)",
        homepage="https://sdi.gdos.gov.pl/",
        license="GUS: reuse with attribution; GDOŚ: open data of the Polish public administration",
        description="Visitors of the 23 national parks in 2024 (GUS table 9(175), part of it rounded estimates of park "
                    "directorates) and the park outlines from the GDOŚ WFS service.",
        used_for=["Wonders: national parks"],
        attribution="Source: Statistics Poland (GUS), Ochrona środowiska 2025.",
    )

    def fetch(self, force: bool = False) -> None:
        self.download(WFS_URL, WFS_FILE, force=force)
        self.download(GUS_URL, GUS_FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        with zipfile.ZipFile(self.raw_dir / GUS_FILE) as z:
            member = next(n for n in z.namelist() if CHAPTER in n)
            visits = parse_visits(Book(io.BytesIO(z.read(member))).rows(SHEET))
        feats = json.loads((self.raw_dir / WFS_FILE).read_text(encoding="utf-8"))["features"]
        parks = [f for f in feats if "otulina" not in f["properties"]["nazwa"]]
        by_name = {f["properties"]["nazwa"]: f for f in parks}
        out = {}
        for gus, (count, estimated) in sorted(visits.items()):
            name = match_name(gus, list(by_name))
            if name is None:
                raise ValueError(f"GUS park {gus!r} has no GDOŚ outline")
            geom = by_name[name]["geometry"]
            polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
            rings = []
            for poly in polys:
                for ring in poly:
                    if ring_km2(ring) >= MIN_RING_KM2:
                        rings.append([[round(x, 4), round(y, 4)] for x, y in simplify([tuple(p[:2]) for p in ring], TOLERANCE_DEG)])
            out[gus] = {"name": name, "visits": count, "visits_estimated": estimated if count is not None else None,
                        "area_km2": round(sum(polygon_km2([[tuple(p[:2]) for p in r] for r in poly]) for poly in polys), 1),
                        "inspire": by_name[name]["properties"].get("kodinspire"), "rings": rings}
        return {"vintage": "GUS Ochrona środowiska 2025 (visitors 2024); GDOŚ WFS ParkiNarodowe", "rule": RULE, "parks": out,
                "_files": [GUS_FILE, WFS_FILE]}
