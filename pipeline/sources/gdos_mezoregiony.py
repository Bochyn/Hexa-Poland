from __future__ import annotations

import json

from ..core.source import Source, SourceInfo
from .pl_parki import polygon_km2, ring_km2, simplify

WFS_URL = ("https://sdi.gdos.gov.pl/wfs?service=WFS&version=2.0.0&request=GetFeature&typeNames=GDOS:Mezoregiony"
           "&outputFormat=application/json&srsName=EPSG:4326")
WFS_FILE = "mezoregiony.json"
TOLERANCE_DEG = 0.002
MIN_PIECE_KM2 = 0.3
RULE = (
    "All 344 features of the GDOŚ WFS layer GDOS:Mezoregiony (mezo_k = code, mezo_n = name, kept as the service writes "
    "them), sorted by code. Outlines are simplified with a 0.002 degree (about 200 m) Douglas-Peucker tolerance; pieces "
    "and holes under 0.3 km2 are dropped, except that a region always keeps its largest piece."
)


def _ring(r) -> list[list[float]]:
    return [[round(p[0], 4), round(p[1], 4)] for p in simplify([tuple(p[:2]) for p in r], TOLERANCE_DEG)]


def regions_of(features: list[dict]) -> list[dict]:
    out, seen = [], set()
    for f in features:
        code, name = f["properties"]["mezo_k"].strip(), f["properties"]["mezo_n"].strip()
        if code in seen:
            raise ValueError(f"duplicate mesoregion code {code}")
        seen.add(code)
        geom = f["geometry"]
        polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        sized = sorted(((polygon_km2([[tuple(p[:2]) for p in r] for r in poly]), poly) for poly in polys), key=lambda t: -t[0])
        kept = [p for a, p in sized if a >= MIN_PIECE_KM2] or [sized[0][1]]
        out.append({"id": code, "name": name,
                    "polygons": [[_ring(poly[0])] + [_ring(h) for h in poly[1:] if ring_km2(h) >= MIN_PIECE_KM2] for poly in kept]})
    return sorted(out, key=lambda r: r["id"])


class GdosMezoregiony(Source):
    info = SourceInfo(
        id="gdos_mezoregiony",
        title="Mesoregions of Poland (GDOŚ)",
        publisher="General Directorate for Environmental Protection (GDOŚ)",
        homepage="https://sdi.gdos.gov.pl/",
        license="Open data of the Polish public administration (GDOŚ capabilities: no fees, no access constraints)",
        description="Outlines, codes and names of the physical-geographic mesoregions of Poland (layer GDOS:Mezoregiony of the GDOŚ WFS service).",
        used_for=["Named regions: map labels and the region of each hex"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(WFS_URL, WFS_FILE, force=force)

    def process(self) -> dict:
        feats = json.loads((self.raw_dir / WFS_FILE).read_text(encoding="utf-8"))["features"]
        return {"vintage": "GDOŚ WFS GDOS:Mezoregiony", "rule": RULE, "regions": regions_of(feats), "_files": [WFS_FILE]}
