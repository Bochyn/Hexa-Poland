from __future__ import annotations

from collections import defaultdict

from ..core.source import Source, SourceInfo
from ..core.xlsx import Book, num

URL = "https://www.ure.gov.pl/download/9/16535/MAPAOZEna30092026nastroneURE.xlsx"
FILE = "mapa_oze.xlsx"
SHEET = "MAPA na 30.09.2026"
TYPES = {"WIL": "wind", "PVA": "solar", "WO": "hydro"}


def aggregate(rows: list[dict]) -> dict:
    gm = defaultdict(lambda: {"mw": 0.0, "n": 0, "places": defaultdict(float)})
    hydro = defaultdict(float)
    totals = defaultdict(lambda: [0, 0.0])
    for r in rows:
        t = TYPES.get(r.get("H", ""))
        mw = num(r.get("G"))
        if not t or mw is None or "D" not in r:
            continue
        woj, powiat, gmina, place = r["D"], r.get("E", ""), r.get("F", ""), " ".join(r.get("C", "").split())
        totals[t][0] += 1
        totals[t][1] += mw
        if t == "hydro":
            hydro[(woj, powiat, gmina, place)] += mw
            continue
        g = gm[(woj, powiat, gmina, t)]
        g["mw"] += mw
        g["n"] += 1
        g["places"][place] += mw
    return {
        "gminas": [{"woj": k[0], "powiat": k[1], "gmina": k[2], "type": k[3], "mw": round(v["mw"], 3), "n": v["n"],
                    "places": [p for p, _ in sorted(v["places"].items(), key=lambda kv: -kv[1])[:3]]}
                   for k, v in sorted(gm.items())],
        "hydro": [{"woj": k[0], "powiat": k[1], "gmina": k[2], "place": k[3], "mw": round(v, 3)}
                  for k, v in sorted(hydro.items()) if v >= 5],
        "totals": {t: {"installations": n, "mw": round(mw, 1)} for t, (n, mw) in totals.items()},
    }


class PlUreOze(Source):
    info = SourceInfo(
        id="pl_ure_oze",
        title="URE Mapa OZE (renewable installations)",
        publisher="URE (Urząd Regulacji Energetyki)",
        homepage="https://www.ure.gov.pl/pl/oze/potencjal-krajowy-oze",
        license="Public sector information (Polish open data act)",
        description="Licensed renewable installations with locality, gmina, powiat, voivodeship, electric capacity (MW) "
        "and type, as of 30.09.2026; micro-installations and offshore wind are not included.",
        used_for=["Wind and solar farms and hydro plants on the resources layer"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        data = aggregate(Book(self.raw_dir / FILE).rows(SHEET)[1:])
        return {
            "vintage": "URE Mapa OZE, 30.09.2026",
            **data,
            "rules": ["Wind (WIL), solar (PVA) and hydro (WO) rows; co-firing (WS), biogas, biomass and other codes are "
                      "dropped. Wind and solar are summed per gmina exactly as URE names it (voivodeship, powiat, gmina "
                      "string); hydro per locality in a gmina, kept from 5 MW. Capacity is installed electric MW. No "
                      "micro-installations, no offshore wind, no pumped storage."],
            "_files": [FILE],
        }
