from __future__ import annotations

import json

from ..core.source import Source, SourceInfo

FILE = "whc001_pl.json"
URL = "https://data.unesco.org/api/explore/v2.1/catalog/datasets/whc001/exports/json?refine=iso_codes:PL"


class Unesco(Source):
    info = SourceInfo(
        id="unesco",
        title="UNESCO World Heritage List (whc001)",
        publisher="UNESCO World Heritage Centre",
        homepage="https://whc.unesco.org/en/list/",
        license="CC BY-SA 4.0",
        description="Properties inscribed on the World Heritage List with Poland in `iso_codes`: inscription year, "
                    "category, registered point and serial components.",
        used_for=["Wonders: UNESCO properties and the Auschwitz-Birkenau memorial site"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force)

    def process(self) -> dict:
        rows = json.loads((self.raw_dir / FILE).read_text(encoding="utf-8"))
        props = []
        for r in rows:
            comps = [{"ref": c["ref"], "name": c["name"].strip(), "lat": c["latitude"], "lon": c["longitude"]}
                     for c in json.loads(r["components_list"] or "[]")]
            pt = r.get("geo_point_2d") or {}
            props.append({
                "whc_id": int(r["id_no"]), "name": r["name_en"], "inscribed": int(r["date_inscribed"]),
                "category": r["category"], "states": r["iso_codes"], "transboundary": str(r["transboundary"]).lower() == "true",
                "lon": pt.get("lon"), "lat": pt.get("lat"), "components": comps,
            })
        props.sort(key=lambda p: p["whc_id"])
        return {"vintage": "UNESCO whc001 (data.unesco.org), retrieved 2026-11-28", "properties": props, "_files": [FILE]}
