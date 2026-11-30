from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile

from ..core.geo import puwg92_to_lonlat
from ..core.paths import RAW
from ..core.source import Source, SourceInfo
from .pl_bdoo import CODES, NS_GML, NS_OT, shoelace_m2, thin

LAYER = "OT_KUPW_A"
MIN_VERTEX_M = 100.0


def _ring(text: str) -> list[tuple[float, float]]:
    v = [float(t) for t in text.split()]
    return list(zip(v[0::2], v[1::2]))


def parse_kupw(gml: bytes) -> list[dict]:
    out = []
    for f in ET.fromstring(gml).iter(NS_OT + LAYER):
        outer = [_ring(e.text) for e in f.iterfind(f".//{NS_GML}exterior//{NS_GML}posList")]
        holes = [_ring(e.text) for e in f.iterfind(f".//{NS_GML}interior//{NS_GML}posList")]
        if not outer:
            continue
        area = sum(shoelace_m2(r) for r in outer) - sum(shoelace_m2(r) for r in holes)
        cx = cy = w = 0.0
        for r in outer:
            a = shoelace_m2(r)
            cx += a * sum(p[0] for p in r) / len(r)
            cy += a * sum(p[1] for p in r) / len(r)
            w += a
        lon, lat = puwg92_to_lonlat(cx / w, cy / w)
        rings = [[(round(lo, 5), round(la, 5)) for lo, la in (puwg92_to_lonlat(*p) for p in (thin(r, MIN_VERTEX_M, closed=True) or r))]
                 for r in outer + holes]
        out.append({"id": (f.findtext(NS_OT + "lokalnyId") or "").strip(), "area_km2": round(area / 1e6, 3),
                    "lon": round(lon, 5), "lat": round(lat, 5), "rings": [[list(p) for p in r] for r in rings],
                    "outer": len(outer)})
    return sorted(out, key=lambda r: -r["area_km2"])


class PlBdooKupw(Source):
    info = SourceInfo(
        id="pl_bdoo_kupw",
        title="BDOO 2026: military training grounds",
        publisher="Główny Urząd Geodezji i Kartografii (GUGiK)",
        homepage="https://dane.gov.pl/pl/dataset/1371,baza-danych-obiektow-ogolnogeograficznych-bdoo",
        license="Free for any use (GUGiK open data); credit GUGiK",
        description="Layer OT_KUPW_A (poligon wojskowy) of the general-geographic database, from the 16 voivodeship packages "
        "downloaded by the pl_bdoo source.",
        used_for=["Military layer: training grounds"],
    )

    @property
    def raw_dir(self):
        return RAW / "pl_bdoo"

    def fetch(self, force: bool = False) -> None:
        missing = [c for c in CODES if not (self.raw_dir / f"PL.PZGiK.201.{c}.zip").exists()]
        if missing:
            raise FileNotFoundError(f"BDOO packages {missing} are not cached: run 'fetch pl_bdoo' first")

    def process(self) -> dict:
        ranges, files = [], []
        for code in CODES:
            rel = f"PL.PZGiK.201.{code}.zip"
            files.append(rel)
            with zipfile.ZipFile(self.raw_dir / rel) as z:
                member = next((n for n in z.namelist() if n.endswith(f"__{LAYER}.gml")), None)
                if member:
                    for f in parse_kupw(z.read(member)):
                        ranges.append({**f, "state_fips": code})
        ranges.sort(key=lambda r: -r["area_km2"])
        return {
            "vintage": "BDOO 2026 (GUGiK), layer OT_KUPW_A",
            "ranges": ranges,
            "rules": [
                "Every OT_KUPW_A feature of the 16 packages (state_fips = the package code, a voivodeship TERYT code). BDOO gives no "
                "name or kind. Areas are planar km2 in EPSG:2180, holes subtracted; rings thinned to 100 m.",
            ],
            "_files": files,
        }
