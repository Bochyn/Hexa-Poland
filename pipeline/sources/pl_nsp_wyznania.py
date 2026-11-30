from __future__ import annotations

import re

from ..core import teryt
from ..core.source import Source, SourceInfo
from ..core.xlsx import Book, num

URL = (
    "https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/"
    "6536/10/1/1/przynaleznosc_wyznaniowa_-_dane_nsp_2021_dla_kraju_i_jednostek_podzialu_terytorialnego_1.xlsx"
)
FILE = "wyznania.xlsx"
SHEET = "TABL.7"
CENSUS_DATE = "2021-03-31"
ROMAN_CATHOLIC = "Kościół katolicki - obrządek łaciński"
STATUS = {
    "Ogółem": "population",
    "Udzielający odpowiedzi na pytanie o wyznanie": "answered",
    "należący do wyznania": "belonging",
    "nienależący do żadnego wyznania": "none",
    "Odmawiający odpowiedzi na pytanie o wyznanie": "refused",
    "Nie ustalono": "not_established",
}


def parse_gminas(rows: list[dict]) -> tuple[dict, int]:
    out: dict[str, dict] = {}
    suppressed = 0
    for r in rows:
        code = r.get("E", "")
        if not re.fullmatch(r"\d{7}", code):
            continue
        g = out.setdefault(
            teryt.valid_gmina(code),
            {k: None for k in STATUS.values()} | {"roman_catholic": None, "denominations": {}},
        )
        label = next((r[c] for c in "FGH" if c in r), None)
        if label is None:
            continue
        label = re.sub(r"\s+", " ", label.replace("\n", " ")).strip()
        n = num(r.get("I"))
        suppressed += n is None
        key = next((v for k, v in STATUS.items() if label.startswith(k)), None)
        if key:
            g[key] = n
        elif "H" in r and "F" not in r and "G" not in r:
            if label.startswith(ROMAN_CATHOLIC):
                g["roman_catholic"] = n
            else:
                g["denominations"][label] = n
    return out, suppressed


class PlNspWyznania(Source):
    info = SourceInfo(
        id="pl_nsp_wyznania",
        title="Religious affiliation by gmina, NSP 2021",
        publisher="GUS (Główny Urząd Statystyczny)",
        homepage="https://stat.gov.pl/spisy-powszechne/nsp-2021/",
        license="GUS, CC BY 4.0",
        description="Population of every gmina by declared religious affiliation (Tabl. 7): Roman Catholic, "
        "each other denomination, no denomination, refused, not established.",
        used_for=["Faith and tradition lenses"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        gminas, suppressed = parse_gminas(Book(self.raw_dir / FILE).rows(SHEET))
        return {
            "vintage": "NSP 2021, stan 31.03.2021",
            "census_date": CENSUS_DATE,
            "gminas": gminas,
            "suppressed_cells": suppressed,
            "rules": [
                "population is 'Ogółem' of NSP 2021; answered + refused + not_established = population.",
                "roman_catholic is 'Kościół katolicki - obrządek łaciński'. Other Catholic rites "
                "(Greek Catholic, Armenian) are listed in denominations, by GUS name.",
                "denominations holds every denomination row GUS prints for the gmina (names as published); "
                "a denomination missing from a gmina is not published there (small groups), so it is absent, "
                "not 0. none = 'nienależący do żadnego wyznania'. A status row GUS leaves out is null.",
                "Gmina codes are those of March 2021 (2,477 gminas); about 70 differ from the 2026 codes in "
                "the type digit: join on the first 6 digits.",
            ],
            "_files": [FILE],
        }
