from __future__ import annotations

import re

from ..core.source import Source, SourceInfo
from ..core.xlsx import Book, num

WAGES_URL = (
    "https://publikacje.new.stat.gov.pl/sites/default/files/2026-11/"
    "Rozk%C5%82ad%20wynagrodze%C5%84%20w%20gospodarce%20narodowej%20w%20maju%202026%20r%20Tablice.xlsx"
)
WAGES_FILE = "rozklad_wynagrodzen_maj_2026.xlsx"
MONTH = "2026-05"
GMINA_SHEET = "Tabl. 13.B"
POWIAT_SHEET = "Tabl. 11.B"
GMINA_TYPES = ("1", "2", "3")
POLAND_LABEL = "Polska"
TOWN_SUFFIX = re.compile(r"\s*\(\d\)$")


def gmina_code(row: dict) -> str | None:
    if row.get("H") not in GMINA_TYPES:
        return None
    return row["C"] + row["F"] + row["G"] + row["H"]


def powiat_code(row: dict) -> str:
    return row["C"] + row["F"]


def _wage(value: str | None) -> float | None:
    v = num(value)
    return None if v is None else round(float(v), 2)


def _clean_name(text: str) -> str:
    return TOWN_SUFFIX.sub("", text).strip()


class PlGusPlace(Source):
    info = SourceInfo(
        id="pl_gus_place",
        title="Median gross wage by place of residence (GUS)",
        publisher="GUS",
        homepage="https://stat.gov.pl/obszary-tematyczne/rynek-pracy/",
        license="CC BY 4.0",
        description="Median gross monthly pay of employees by place of residence, May 2026: "
        "gmina (Tabl. 13.B) and powiat (Tabl. 11.B), with the Poland value.",
        used_for=["Median wage by gmina", "Median wage by powiat"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(WAGES_URL, WAGES_FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        book = Book(self.raw_dir / WAGES_FILE)

        poland = None
        gminas = []
        for row in book.rows(GMINA_SHEET):
            if row.get("I") == POLAND_LABEL and row.get("C") == "00":
                poland = _wage(row.get("J"))
            code = gmina_code(row) if "C" in row else None
            if code is None:
                continue
            gminas.append({"gmina": code, "name": _clean_name(row["I"]), "median_wage": _wage(row.get("J"))})

        powiats = []
        for row in book.rows(POWIAT_SHEET):
            if not row.get("G", "").startswith("Powiat"):
                continue
            powiats.append(
                {"powiat": powiat_code(row), "name": row["G"], "median_wage": _wage(row.get("H"))}
            )

        gminas.sort(key=lambda g: g["gmina"])
        powiats.sort(key=lambda p: p["powiat"])
        matched = sum(g["median_wage"] is not None for g in gminas)
        return {
            "vintage": f"GUS Rozkład wynagrodzeń w maju 2026 r. (Tabl. 11.B, 13.B), {MONTH}",
            "month": MONTH,
            "unit": "zł, gross monthly, median",
            "poland_median": poland,
            "gminas": gminas,
            "powiats": powiats,
            "rules": [
                "Median gross monthly pay of employees by place of residence (ZUS), Tabl. 13.B (gminas) "
                "and Tabl. 11.B (powiats). Wage of a person, not household income.",
                "gmina = Tabl. 13.B row with Typ gminy 1, 2 or 3 (urban, rural, urban-rural as a whole); "
                "code = voivodeship + powiat + gmina + Typ gminy (TERYT 7). Town (4) and rural (5) parts of "
                "urban-rural gminas are not used. Names drop the GUS '(n)' suffix.",
                "powiat = Tabl. 11.B row whose name starts with 'Powiat' (380); code = voivodeship + powiat (TERYT 4).",
                "poland_median is the row 'Polska' of Tabl. 13.B (7552, by place of residence, comparable with the "
                "powiat and gmina medians). The row 'OGÓŁEM' (7550.32) also counts people living abroad "
                "(GUS footnote 1) and is not used.",
                f"{matched} of {len(gminas)} gminas have a median. null where GUS withholds the cell; never 0.",
            ],
            "_files": [WAGES_FILE],
        }
