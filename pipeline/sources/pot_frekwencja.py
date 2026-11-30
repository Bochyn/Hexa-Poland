from __future__ import annotations

import re

from ..core.pdf_text import extract
from ..core.source import Source, SourceInfo

URL = "https://www.pot.gov.pl/wp-content/uploads/documents/Raport%20Frekwencja%20w%20atrakcjach%20turystycznych%20w%202024%20r.pdf"
FILE = "frekwencja_2024.pdf"


ROWS = {
    "wawel_total": (r"ZAMEK KR\S*LEWSKI NA WAWELU RAZEM Z ODDZ", 3182246, "Wawel Royal Castle with its branches"),
    "wawel_hill": (r"ZAMEK KR\S*LEWSKI NA WAWELU\s+-\s+PA", 2696733, "Wawel Royal Castle, the hill (State Art Collections)"),
    "royal_castle_warsaw": (r"^\d+\.\s+Zamek Kr\S*lewski w Warszawie", 1950421, "Royal Castle in Warsaw"),
    "wieliczka": (r"TRASA TURYSTYCZNA I MUZEUM \S*UP KRAKOWSKICH WIELICZKA", 1700052, "Wieliczka Salt Mine"),
    "malbork": (r"Muzeum Zamkowe w Malborku", 662025, "Malbork Castle Museum"),
    "powroznik": (r"CERKIEW W POWRO\S*NIKU", 32254, "Tserkva in Powroźnik"),
}


def confirm(line: str, value: int) -> bool:
    tokens = re.search(r"((?:\d+\s+)*\d+)\s*$", line)
    if not tokens:
        return False
    parts = tokens.group(1).split()
    want = str(value)
    return any("".join(parts[i:]) == want for i in range(len(parts)))


class PotFrekwencja(Source):
    info = SourceInfo(
        id="pot_frekwencja",
        title="Attendance at tourist attractions in 2024",
        publisher="Polska Organizacja Turystyczna (POT)",
        homepage="https://www.pot.gov.pl/",
        license="Public report of a state organisation; no licence stated",
        description="PDF report with the visitor counts of museums and sites in 2024 (museum figures are GUS data).",
        used_for=["Wonders: the most visited object of a UNESCO property"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        pages = extract(self.raw_dir / FILE)
        rows = {}
        for key, (pattern, value, label) in ROWS.items():
            hit = next(((n, line) for n, text in enumerate(pages, 1) for line in text.splitlines()
                        if re.search(pattern, re.sub(r"\s+", " ", line).strip(), re.I) and confirm(line, value)), None)
            if hit is None:
                raise ValueError(f"POT row {key!r} not found with its 2024 figure {value}")
            rows[key] = {"label": label, "visits": value, "year": 2024, "page": hit[0],
                         "text": re.sub(r"\s+", " ", hit[1]).strip()}
        return {"vintage": "POT, Frekwencja w atrakcjach turystycznych w 2024 r.", "rows": rows, "_files": [FILE]}
