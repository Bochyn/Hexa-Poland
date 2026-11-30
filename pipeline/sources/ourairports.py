from __future__ import annotations

import csv
import io

from ..core.source import Source, SourceInfo

URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
FILE = "airports.csv"
GUS_ICAO = {
    "Bydgoszcz": "EPBY", "Gdańsk": "EPGD", "Katowice": "EPKT", "Kraków": "EPKK", "Lublin": "EPLB",
    "Olsztyn-Mazury": "EPSY", "Poznań": "EPPO", "Rzeszów": "EPRZ", "Szczecin": "EPSC", "Warszawa": "EPWA",
    "Warszawa-Modlin": "EPMO", "Warszawa-Radom": "EPRA", "Wrocław": "EPWR", "Zielona Góra": "EPZG",
    "Łódź": "EPLL",
}
PL_NAMES = {
    "Bydgoszcz": "Bydgoszcz Szwederowo", "Gdańsk": "Gdańsk Rębiechowo", "Katowice": "Katowice Pyrzowice",
    "Kraków": "Kraków Balice", "Lublin": "Lublin Świdnik", "Olsztyn-Mazury": "Olsztyn-Mazury Szymany",
    "Poznań": "Poznań Ławica", "Rzeszów": "Rzeszów Jasionka", "Szczecin": "Szczecin Goleniów",
    "Warszawa": "Warszawa Chopin", "Warszawa-Modlin": "Warszawa Modlin", "Warszawa-Radom": "Radom Sadków",
    "Wrocław": "Wrocław Strachowice", "Zielona Góra": "Zielona Góra Babimost", "Łódź": "Łódź Lublinek",
}


class OurAirports(Source):
    info = SourceInfo(
        id="ourairports",
        title="OurAirports airport list",
        publisher="OurAirports (David Megginson)",
        homepage="https://ourairports.com/data/",
        license="Public domain (OurAirports data dedication)",
        description="Worldwide airport list; only the 15 Polish airports of GUS Transport are kept, for their coordinates.",
        used_for=["Airport positions on the map"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        with open(self.raw_dir / FILE, encoding="utf-8", newline="") as f:
            rows = {r["ident"]: r for r in csv.DictReader(f) if r["iso_country"] == "PL"}
        airports = {}
        for gus, icao in GUS_ICAO.items():
            r = rows.get(icao)
            airports[gus] = None if r is None else {
                "icao": icao, "name": r["name"], "pl_name": PL_NAMES[gus], "lat": round(float(r["latitude_deg"]), 5),
                "lon": round(float(r["longitude_deg"]), 5), "type": r["type"],
            }
        return {
            "vintage": "OurAirports airports.csv",
            "_files": [FILE],
            "rule": "Rows with iso_country PL; GUS airport name -> ICAO ident by a fixed table, coordinates = OurAirports airport reference point.",
            "airports": airports,
        }
