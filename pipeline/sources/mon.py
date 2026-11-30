from __future__ import annotations

import re

from ..core import xlsx
from ..core.pdf_text import extract
from ..core.source import Source, SourceInfo

GARRISONS_URL = "https://dziennikustaw.gov.pl/D2025000093401.pdf"
GARRISONS_FILE = "garnizony_dz_u_2025_934.pdf"
GARRISONS_DOCUMENT = (
    "Rozporządzenie Ministra Obrony Narodowej z dnia 3 lipca 2025 r. w sprawie utworzenia garnizonów, przekształcenia niektórych "
    "garnizonów oraz zmiany rozporządzenia w sprawie utworzenia, przekształcenia i zniesienia garnizonów (Dz.U. 2025 poz. 934), załącznik"
)
AIRFIELDS_URL = "https://api.dane.gov.pl/resources/993648/file"
AIRFIELDS_FILE = "lotniska.xlsx"
WOT_URL = "https://api.dane.gov.pl/resources/1303549/file"
WOT_FILE = "wot.xlsx"

CAPS = "A-ZĄĆĘŁŃÓŚŹŻ"
_CELL_SPLIT = re.compile(r"\s{2,}")


def _title(s: str) -> str:
    return re.sub(r"\s*-\s*", "-", s.strip()).title()


def _row_start(line: str, n: int):
    if re.fullmatch(rf"{n}\s*", line):
        return ""
    m = re.match(rf"{n}\s+(?=[{CAPS}][{CAPS} .\-]*(?:\s{{2,}}|$))", line)
    return line[m.end():] if m else None


def parse_garrisons(lines: list[str], expect: int = 108) -> list[dict]:
    lines = [l.replace("\xa0", " ").rstrip() for l in lines if not l.strip().startswith("Dziennik Ustaw")]
    start = next((i for i, l in enumerate(lines) if l.strip().startswith("Lp.")), None)
    if start is None:
        raise ValueError("annex header 'Lp.' not found")
    rows, pos = [], start + 1
    for n in range(1, expect + 1):
        found = next(((i, rest) for i in range(pos, len(lines)) if (rest := _row_start(lines[i].strip(), n)) is not None), None)
        if found is None:
            raise ValueError(f"garrison row {n} not found (expected {expect} rows)")
        i, rest = found
        pos = i + 1
        cells = []
        for line in [rest, *lines[i + 1:]]:
            parts = [p.strip() for p in _CELL_SPLIT.split(line.strip()) if p.strip()]
            if any(re.search(r"[a-ząćęłńóśźż]", p) for p in parts):
                parts = parts[: next(k for k, p in enumerate(parts) if re.search(r"[a-ząćęłńóśźż]", p))]
                cells += parts
                break
            cells += parts
        if len(cells) == 1:
            name = seat = cells[0]
        elif len(cells) == 2:
            name, seat = cells
        elif len(cells) % 2 == 0 and cells[: len(cells) // 2] == cells[len(cells) // 2:]:
            name = seat = " ".join(cells[: len(cells) // 2])
        elif len(cells) > 2 and cells[0] == " ".join(cells[1:]):
            name = seat = cells[0]
        elif len(cells) == 3:
            name, seat = " ".join(cells[:2]), cells[2]
        else:
            raise ValueError(f"garrison row {n}: cannot split {cells}")
        rows.append({"n": n, "name": _title(name), "seat": _title(seat)})
    return rows


def airfield_kind(text: str) -> str:
    kinds = {"lotnisko": "airfield", "lądowisko": "landing_site"}
    if text.strip().lower() not in kinds:
        raise ValueError(f"unknown register object kind {text!r}")
    return kinds[text.strip().lower()]


def _flat(s: str | None) -> str | None:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s or None


def wot_unit(name: str):
    name = _flat(name) or ""
    if "BRYGADA" in name.upper() and "DOWÓDZTWO" in name.upper():
        base = re.sub(r"\s*\(DOWÓDZTWO\)", "", name.upper())
        base = re.sub(r"\bOT\b", "OBRONY TERYTORIALNEJ", base)
        m = re.match(r"(\d+)\s", base)
        return ("brigade", m.group(1), base.title()) if m else None
    m = re.match(r"(\d+)\s+Batal(?:io|o)n\b\s*(.*)", name)
    if m:
        rest = re.sub(r"\s*\b\d+klp\b", "", m.group(2)).strip()
        return "battalion", m.group(1), f"{m.group(1)} Batalion {rest}".strip()
    return None


class PlMonGarrisons(Source):
    info = SourceInfo(
        id="pl_mon_garrisons",
        title="Garrisons of the Polish Armed Forces",
        publisher="Minister Obrony Narodowej, Dziennik Ustaw 2025 poz. 934",
        homepage="https://dziennikustaw.gov.pl/DU/2025/934",
        license="Legal act (public information)",
        description="The 108 garrisons with the seat of their commander, from the annex to the regulation of 3 July 2025.",
        used_for=["Military layer: garrisons"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(GARRISONS_URL, GARRISONS_FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        rows = parse_garrisons("\n".join(extract(str(self.raw_dir / GARRISONS_FILE))).splitlines())
        return {
            "vintage": "Dz.U. 2025 poz. 934 (regulation of 3 July 2025, in force from 28 July 2025)",
            "document": GARRISONS_DOCUMENT,
            "url": GARRISONS_URL,
            "garrisons": rows,
            "rules": [
                "One row per garrison in the annex table: the garrison name and the seat of its commander. The annex lists powiat "
                "coverage too; it is not used. Capital-letter names are set in title case."
            ],
            "_files": [GARRISONS_FILE],
        }


class MonDane(Source):
    info = SourceInfo(
        id="mon_dane",
        title="Military airfields, landing sites and WOT units",
        publisher="Ministerstwo Obrony Narodowej (dane.gov.pl)",
        homepage="https://dane.gov.pl",
        license="CC0",
        description="Register of military airfields and landing sites (decisions of the Minister of National Defence) and the "
        "brigades and battalions of the Territorial Defence Force with their addresses.",
        used_for=["Military layer: airfields, landing sites, WOT units"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(AIRFIELDS_URL, AIRFIELDS_FILE, force=force, expect_binary=True)
        self.download(WOT_URL, WOT_FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        book = xlsx.Book(self.raw_dir / AIRFIELDS_FILE)
        airfields = []
        for r in book.rows(book.sheet_names()[0])[1:]:
            airfields.append({
                "n": int(r["A"]), "kind": airfield_kind(r["B"]), "name": _flat(r["C"]), "user": _flat(r.get("D")),
                "civil_operator": _flat(r.get("E")), "decision": _flat(r.get("F")),
            })
        book = xlsx.Book(self.raw_dir / WOT_FILE)
        wot = []
        for r in book.rows(book.sheet_names()[0])[1:]:
            unit = wot_unit(r["A"])
            if unit:
                wot.append({"unit_type": unit[0], "number": unit[1], "name": unit[2], "place": _flat(r.get("E")),
                            "address": _flat(" ".join(filter(None, [r.get("B"), r.get("C")])))})
        return {
            "vintage": "MON, api.dane.gov.pl (airfield register published 2025-12-30)",
            "airfields": airfields,
            "wot": wot,
            "rules": [
                "Airfields and landing sites: every row of the register, kind from the 'Rodzaj obiektu' column; no coordinates are published.",
                "WOT: rows that are a brigade command or a battalion (Batalion Lekkiej Piechoty, Batalion Obrony Pogranicza); commands, schools "
                "and training centres are left out. Place = the 'Miejscowość' column as printed.",
            ],
            "_files": [AIRFIELDS_FILE, WOT_FILE],
        }
