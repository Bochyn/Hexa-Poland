from __future__ import annotations

import re
from collections import Counter

from ..core.pdf_text import extract
from ..core.source import Source, SourceInfo

URL = "https://dziennikustaw.gov.pl/D2022000051301.pdf"
FILE = "klasyfikacja_2022_513.pdf"
DOCUMENT = (
    "Obwieszczenie Ministra Finansów z dnia 17 stycznia 2022 r. w sprawie ogłoszenia jednolitego tekstu "
    "rozporządzenia Ministra Finansów w sprawie szczegółowej klasyfikacji dochodów, wydatków, przychodów i rozchodów "
    "oraz środków pochodzących ze źródeł zagranicznych (Dz. U. 2022 poz. 513), załącznik nr 2"
)
MIN_DIVISIONS = 30
REQUIRED = ("010", "600", "700", "750", "801", "851", "852", "855", "900", "921", "926")

DIVISIONS_EN = {
    "010": "Agriculture and hunting",
    "020": "Forestry",
    "050": "Fishing and fish farming",
    "100": "Mining and quarrying",
    "150": "Manufacturing",
    "400": "Electricity, gas and water supply",
    "500": "Trade",
    "550": "Hotels and restaurants",
    "600": "Transport and communications",
    "630": "Tourism",
    "700": "Housing",
    "710": "Services",
    "720": "Information technology",
    "730": "Higher education and science",
    "750": "Public administration",
    "751": "Central state bodies, control, law protection and the judiciary",
    "752": "National defence",
    "753": "Compulsory social insurance",
    "754": "Public safety and fire protection",
    "755": "Administration of justice",
    "756": "Income from legal and natural persons and other entities, and collection costs",
    "757": "Public debt service",
    "758": "Miscellaneous settlements",
    "801": "Education",
    "851": "Health care",
    "852": "Social assistance",
    "853": "Other social policy tasks",
    "854": "Educational care",
    "855": "Family",
    "900": "Municipal services and environmental protection",
    "921": "Culture and heritage protection",
    "925": "Botanical and zoological gardens and protected natural areas",
    "926": "Physical culture",
}

_HEAD = re.compile(r"^Dział (\d{3}) ?[–-] (.+)$")
_WORD = re.compile(r"[^\W\d_]+")


def _clean(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip()


def _mend(name: str, freq: Counter) -> str:
    toks = name.split(" ")
    out: list[str] = []
    for tok in toks:
        if out:
            a, b = out[-1], tok
            wa, wb = a.lower().strip(",.;:"), b.lower().strip(",.;:")
            whole = freq[wa + wb]
            if whole and wa.isalpha() and wb.isalpha() and (min(freq[wa], freq[wb]) == 0 or whole >= 5 * min(freq[wa], freq[wb])):
                out[-1] = a + b
                continue
        out.append(tok)
    return " ".join(out)


def parse_divisions(lines: list[str]) -> dict[str, str]:
    rows = [_clean(x) for x in lines]
    freq = Counter(w.lower() for r in rows if not _HEAD.match(r) for w in _WORD.findall(r))
    out: dict[str, str] = {}
    for i, row in enumerate(rows):
        m = _HEAD.match(row)
        if not m:
            continue
        name = m.group(2)
        for nxt in rows[i + 1 : i + 3]:
            if nxt[:1].islower():
                name += " " + nxt
            else:
                break
        out.setdefault(m.group(1), _mend(name, freq))
    return out


class PlMfKlasyfikacja(Source):
    info = SourceInfo(
        id="pl_mf_klasyfikacja",
        title="Budget classification: divisions (działy)",
        publisher="Minister Finansów, published in Dziennik Ustaw",
        homepage="https://www.gov.pl/web/finanse/klasyfikacja-dochodow-wydatkow-przychodow-i-rozchodow-oraz-srodkow-pochodzacych-ze-zrodel-zagranicznych",
        license="Public information (an official legal act, Dz.U. 2022 poz. 513; legal acts are not protected by copyright)",
        description="Official names of the divisions (działy) of the Polish budget classification, from annex 2 of "
        "the Minister of Finance regulation on the detailed classification of incomes, expenditures, revenues and "
        "outgoings (consolidated text of 17 January 2022; later amendments through 2025 change chapters, not "
        "division names).",
        used_for=["Powiat panel: names of the budget divisions (e.g. 801 Education)"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        divisions = parse_divisions("\n".join(extract(str(self.raw_dir / FILE))).splitlines())
        if len(divisions) < MIN_DIVISIONS:
            raise ValueError(f"expected at least {MIN_DIVISIONS} divisions, found {len(divisions)}")
        missing = [c for c in REQUIRED if c not in divisions]
        if missing:
            raise ValueError(f"divisions missing from the classification: {missing}")
        if set(DIVISIONS_EN) != set(divisions):
            raise ValueError(f"English labels out of step with the divisions: {sorted(set(DIVISIONS_EN) ^ set(divisions))}")
        return {
            "vintage": "Dz.U. 2022 poz. 513 (consolidated text of 17 January 2022); amendments to 2025 checked, none renames a division",
            "document": DOCUMENT,
            "divisions": dict(sorted(divisions.items())),
            "divisions_en": dict(sorted(DIVISIONS_EN.items())),
            "rules": [
                "A division is a 3-digit code and its name as printed in the Polish headings of annex 2 'Klasyfikacja "
                "rozdziałów'; whitespace is normalised and words the PDF text layer split in two are rejoined.",
                "Chapters (rozdziały, 5-digit codes) are not read; the first 3 digits of a chapter code are its division.",
                "Division 803 (repealed) and divisions without a heading in annex 2 are absent.",
                "The English labels in divisions_en are this project's translation of the official Polish names, "
                "a translation of a label and not a value from the source.",
            ],
            "_files": [FILE],
        }
