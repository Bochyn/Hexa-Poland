from __future__ import annotations

import json
import re

from ..core.source import Source, SourceInfo
from ..core.xlsx import XlsBook, num

API = "https://api.dane.gov.pl/1.4/datasets/1198/resources?per_page=100&sort=-data_date"
LISTING = "resources.json"
COMPANIES_RANGE = (250, 600)

RULES = [
    "Source: the quarterly list of companies with State Treasury shareholding kept by Prokuratoria Generalna "
    "(dane.gov.pl dataset 1198); the resource with the latest data date is used.",
    "A company is identified by its NIP (10 digits). A company listed under several State Treasury "
    "representatives appears once, with the name of its first row. status is the publisher's text "
    "(for example 'aktywna', 'w likwidacji'); share_pct is the State Treasury's share of the share capital "
    "in the first row, null when not given.",
]


def newest(listing: dict) -> dict:
    best = max(listing["data"], key=lambda x: (x["attributes"]["data_date"], int(x["id"])))
    a = best["attributes"]
    return {"id": best["id"], "data_date": a["data_date"], "url": a["download_url"]}


def parse(rows: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    for r in rows:
        nip = re.sub(r"\D", "", r.get("B", ""))
        if len(nip) != 10 or not r.get("C") or nip in seen:
            continue
        seen[nip] = {"nip": nip, "name": r["C"], "status": r.get("E"), "share_pct": num(r.get("F"))}
    return list(seen.values())


class PlSpSpolki(Source):
    info = SourceInfo(
        id="pl_sp_spolki",
        title="Companies with State Treasury shareholding",
        publisher="Prokuratoria Generalna Rzeczypospolitej Polskiej, on dane.gov.pl",
        homepage="https://dane.gov.pl/pl/dataset/1198,wykaz-spoek-z-udziaem-skarbu-panstwa",
        license="CC BY 4.0",
        description="List of companies in which the State Treasury holds shares directly, with NIP, "
        "status and the Treasury's share of the capital.",
        used_for=["Powiat panel: the mark for companies with direct State Treasury shareholding"],
        attribution="Source: Prokuratoria Generalna Rzeczypospolitej Polskiej, Wykaz spółek z udziałem Skarbu "
        "Państwa (dane.gov.pl, CC BY 4.0).",
    )

    def _newest(self) -> dict:
        return newest(json.loads((self.raw_dir / LISTING).read_text()))

    @staticmethod
    def _file(res: dict) -> str:
        return f"wykaz_{res['data_date']}.xls"

    def fetch(self, force: bool = False) -> None:
        self.download(API, LISTING, force=force)
        res = self._newest()
        self.download(res["url"], self._file(res), force=force, expect_binary=True)

    def process(self) -> dict:
        res = self._newest()
        book = XlsBook(str(self.raw_dir / self._file(res)))
        companies = parse(book.rows(book.sheet_names()[0]))
        if not COMPANIES_RANGE[0] <= len(companies) <= COMPANIES_RANGE[1]:
            raise ValueError(f"pl_sp_spolki: {len(companies)} companies, expected {COMPANIES_RANGE}")
        return {
            "vintage": f"Prokuratoria Generalna, wykaz spółek z udziałem Skarbu Państwa, stan {res['data_date']}",
            "rules": RULES,
            "companies": companies,
            "_files": [LISTING, self._file(res)],
        }
