from __future__ import annotations

import json

from ..core.source import Source, SourceInfo

URL = "https://api.zabytek.gov.pl/nidrestapi/api/data/geoportal/otwarteDaneZestawieniePh?format=json"
FILE = "pomniki_historii.json"


class Nid(Source):
    info = SourceInfo(
        id="nid",
        title="Pomniki Historii register (NID)",
        publisher="Narodowy Instytut Dziedzictwa (NID)",
        homepage="https://zabytek.gov.pl/pl/dziedzictwo/pomniki-historii",
        license="Open data of the Polish public administration (NID)",
        description="Components of the Historical Monuments of Poland with class (rodzajPomnikaHistorii), date of "
                    "entry (dataWpisu), location and coordinates.",
        used_for=["Wonders: technical monuments and the 1994 list of Historical Monuments"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force)

    def process(self) -> dict:
        rows = json.loads((self.raw_dir / FILE).read_text(encoding="utf-8"))["data"]
        groups: dict[str, list[dict]] = {}
        for r in rows:
            groups.setdefault(r["nazwa"].strip(), []).append(r)
        monuments = []
        for name, parts in groups.items():
            parts = sorted(parts, key=lambda r: r["inspireId"])
            pts = [(r["e"], r["n"]) for r in parts if r.get("e") is not None and r.get("n") is not None]
            monuments.append({
                "id": parts[0]["inspireId"].rsplit(".", 1)[-1], "name": name, "class": parts[0]["rodzajPomnikaHistorii"],
                "entered": parts[0]["dataWpisu"] or None, "voivodeship": parts[0]["wojewodztwo"],
                "locality": parts[0]["miejscowosc"], "parts": len(parts),
                "lon": round(sum(p[0] for p in pts) / len(pts), 6) if pts else None,
                "lat": round(sum(p[1] for p in pts) / len(pts), 6) if pts else None,
            })
        monuments.sort(key=lambda m: (m["entered"] or "9999", m["name"]))
        return {"vintage": "NID Pomniki Historii register, retrieved 2026-11-28", "components": len(rows),
                "monuments": monuments, "_files": [FILE]}
