from __future__ import annotations

import json
import urllib.parse

from ..core.source import Source, SourceInfo

BASE = "https://cbdgmapa.pgi.gov.pl/arcgis/rest/services/midas/MapServer/1/query"
PAGE = 1000
KINDS = {
    "coal": ["WĘGLE KAMIENNE"],
    "lignite": ["WĘGLE BRUNATNE"],
    "copper": ["RUDY MIEDZI"],
    "salt": ["SOLE KAMIENNE", "SOLE POTASOWE", "SOLANKA"],
    "oil": ["ROPY NAFTOWE"],
    "gas": ["GAZY ZIEMNE", "GAZ ZIEMNY"],
}
WHERE = " OR ".join(f"KOPALINA LIKE '%{s}%'" for subs in KINDS.values() for s in subs)


def kinds_of(kopalina: str) -> list[str]:
    k = (kopalina or "").upper()
    return [t for t, subs in KINDS.items() if any(s in k for s in subs)]


def ring_centroid(ring: list[list[float]]) -> tuple[float, float, float]:
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
        c = x0 * y1 - x1 * y0
        a += c
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    if abs(a) < 1e-15:
        n = max(len(ring) - 1, 1)
        return sum(p[0] for p in ring[:-1]) / n, sum(p[1] for p in ring[:-1]) / n, 0.0
    return cx / (3 * a), cy / (3 * a), a / 2


def centroid(geom: dict) -> tuple[float, float] | None:
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    sx = sy = sa = 0.0
    for poly in polys:
        x, y, a = ring_centroid(poly[0])
        sx, sy, sa = sx + x * abs(a), sy + y * abs(a), sa + abs(a)
    return (sx / sa, sy / sa) if sa else None


class PlMidas(Source):
    info = SourceInfo(
        id="pl_midas",
        title="MIDAS active mining areas",
        publisher="PIG-PIB (Państwowy Instytut Geologiczny), MIDAS",
        homepage="https://dane.gov.pl/pl/dataset/567",
        license="CC BY 4.0",
        description="Polygons of mining areas (obszary górnicze) with status 'aktualny' whose minerals include hard coal, "
        "lignite, copper ore, salt, crude oil or natural gas, as WGS84 GeoJSON from the PIG ArcGIS service.",
        used_for=["Mineral sites on the resources layer"],
    )

    def _query(self, offset: int) -> str:
        q = {"where": f"({WHERE}) AND STATUS='aktualny'", "outFields": "*", "outSR": "4326", "f": "geojson",
             "orderByFields": "OBJECTID", "resultOffset": str(offset), "resultRecordCount": str(PAGE)}
        return BASE + "?" + urllib.parse.urlencode(q)

    def fetch(self, force: bool = False) -> None:
        offset = 0
        while True:
            name = f"areas_{offset:05d}.json"
            path = self.download(self._query(offset), name, force=force)
            n = len(json.loads(path.read_text(encoding="utf-8")).get("features", []))
            if n < PAGE:
                return
            offset += PAGE

    def process(self) -> dict:
        areas, files, offset = [], [], 0
        while (self.raw_dir / f"areas_{offset:05d}.json").exists():
            name = f"areas_{offset:05d}.json"
            files.append(name)
            feats = json.loads((self.raw_dir / name).read_text(encoding="utf-8")).get("features", [])
            for f in feats:
                p, g = f["properties"], f.get("geometry")
                types = kinds_of(p.get("KOPALINA"))
                if not g or not types or p.get("STATUS") != "aktualny":
                    continue
                c = centroid(g)
                if not c:
                    continue
                areas.append({
                    "id": p.get("ID_KONTURU"), "name": (p.get("NAZWA_OG") or "").strip(),
                    "deposit": (p.get("NAZWA_ZLOZA") or "").strip(), "minerals": p.get("KOPALINA"),
                    "types": types, "area_km2": round((p.get("POWIERZCHNIA") or 0) / 1e6, 3),
                    "lon": round(c[0], 5), "lat": round(c[1], 5),
                })
            offset += PAGE
        return {
            "vintage": "PIG-PIB MIDAS, retrieved 2026-11-28",
            "areas": areas,
            "rules": ["Areas with STATUS 'aktualny' whose KOPALINA contains the mineral (coal: WĘGLE KAMIENNE; lignite: "
                      "WĘGLE BRUNATNE; copper: RUDY MIEDZI; salt: SOLE KAMIENNE, SOLE POTASOWE, SOLANKA; oil: ROPY NAFTOWE; "
                      "gas: GAZY ZIEMNE, GAZ ZIEMNY, coal-bed methane excluded). An area with several minerals appears "
                      "under each. Point = area-weighted centroid of the outer rings."],
            "_files": files,
        }
