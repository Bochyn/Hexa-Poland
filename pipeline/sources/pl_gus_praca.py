from __future__ import annotations

import re

from ..core import teryt
from ..core.source import Source, SourceInfo
from ..core.xlsx import Book, num

BASE = "https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/"
WORK_URL = BASE + "5474/27/37/1/pracujacy_w_gospodarce_narodowej_w_polsce_w_grudniu_2025_tab.xlsx"
WORK_FILE = "pracujacy.xlsx"
UNEMP_URL = BASE + "5473/2/171/1/liczba_bezrobotnych_i_stopa_bezrobocia_pow_10_2026.xlsx"
UNEMP_FILE = "bezrobocie.xlsx"

SECTIONS = list("ABCDEFGHIJKLMNOPQRS")
_LETTER = re.compile(r"\(([A-S])\)")


def section_columns(header_rows: list[dict]) -> dict[str, str]:
    out = {}
    for r in header_rows:
        for col, text in r.items():
            m = _LETTER.search(text) if isinstance(text, str) and col != "_r" else None
            if m and m.group(1) not in out:
                out[m.group(1)] = col
    return out


def _is_data(r: dict) -> bool:
    return len(r.get("A", "")) == 14 and r["A"].isdigit()


def powiats_by_section(rows: list[dict]) -> tuple[dict, int]:
    cols = section_columns(rows[:8])
    if sorted(cols) != SECTIONS:
        raise ValueError(f"Tabl. 26 sections found: {sorted(cols)}")
    out, suppressed = {}, 0
    for r in rows:
        if not _is_data(r) or r.get("F", "00") == "00":
            continue
        secs = {}
        for letter in SECTIONS:
            v = num(r.get(cols[letter]))
            suppressed += v is None
            secs[letter] = v
        out[r["C"] + r["F"]] = {"total": num(r["H"]), "sections": secs}
    return out, suppressed


def levels_by_section(rows: list[dict]) -> dict:
    cols = section_columns(rows[:8])
    if sorted(cols) != SECTIONS:
        raise ValueError(f"Tabl. 26 sections found: {sorted(cols)}")

    def level(r: dict) -> dict:
        return {"total": num(r["H"]), "sections": {s: num(r.get(cols[s])) for s in SECTIONS}}

    out: dict = {"poland": None, "voivodeships": {}}
    for r in rows:
        if not _is_data(r) or r.get("E") != "00" or r.get("F") != "00":
            continue
        if r.get("G") == "Polska":
            out["poland"] = level(r)
        elif r.get("G", "").startswith("Województwo ") and r.get("D") == "0":
            out["voivodeships"][r["C"]] = level(r)
    return out


def gmina_code(r: dict) -> str | None:
    if not _is_data(r) or r.get("H") not in ("1", "2", "3"):
        return None
    return teryt.valid_gmina(r["C"] + r["F"] + r["G"] + r["H"])


def gmina_totals(rows: list[dict]) -> tuple[dict[str, int | None], int]:
    out, supp = {}, 0
    for r in rows:
        g = gmina_code(r)
        if g:
            out[g] = num(r.get("J"))
            supp += out[g] is None
    return out, supp


def gmina_sectors(rows: list[dict]) -> tuple[dict[str, dict], int]:
    out, supp = {}, 0
    for r in rows:
        g = gmina_code(r)
        if g:
            s = {"agri": num(r.get("K")), "industry": num(r.get("L")), "services": num(r.get("M"))}
            supp += sum(v is None for v in s.values())
            out[g] = s
    return out, supp


def unemployment(rows: list[dict]) -> tuple[dict, int]:
    out, supp = {}, 0
    for r in rows:
        a, b = r.get("A", ""), r.get("B", "")
        if re.fullmatch(r"\d\d", a) and re.fullmatch(r"\d\d", b) and b != "00":
            rate, th = num(r.get("E")), num(r.get("D"))
            supp += (rate is None) + (th is None)
            out[a + b] = {"name": r.get("C"), "rate_pct": rate, "unemployed_thousands": th}
    return out, supp


class PlGusPraca(Source):
    info = SourceInfo(
        id="pl_gus_praca",
        title="Working residents by PKD section and registered unemployment",
        publisher="GUS (Główny Urząd Statystyczny)",
        homepage="https://stat.gov.pl/obszary-tematyczne/rynek-pracy/",
        license="GUS, CC BY 4.0",
        description="People working in the national economy by place of residence, December 2025: "
        "19 PKD sections per powiat (Tabl. 26), total per gmina (Tabl. 29), three sectors per gmina "
        "(Tabl. 3); registered unemployment per powiat, October 2026.",
        used_for=["City yields (jobs by section)", "Unemployment lens", "Districts"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(WORK_URL, WORK_FILE, force=force, expect_binary=True)
        self.download(UNEMP_URL, UNEMP_FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        book = Book(self.raw_dir / WORK_FILE)
        t26 = book.rows("Tabl. 26")
        powiats, s26 = powiats_by_section(t26)
        title26 = t26[0]["A"].replace("\n", " ")
        levels = levels_by_section(t26)
        gtot, s29 = gmina_totals(book.rows("Tabl. 29"))
        gsec, s3 = gmina_sectors(book.rows("Tabl. 3"))
        unemp, su = unemployment(Book(self.raw_dir / UNEMP_FILE).rows("Tabl.1a"))
        poland = next(r for r in t26 if r.get("G") == "Polska")
        return {
            "vintage": "GUS Pracujący w gospodarce narodowej XII 2025; bezrobocie rejestrowane X 2026",
            "work_date": "2025-12-31",
            "unemployment_date": "2026-10-31",
            "table_26": title26,
            "poland_total": num(poland["H"]),
            "sections": SECTIONS,
            "powiats": powiats,
            "poland": levels["poland"],
            "voivodeships": levels["voivodeships"],
            "gminas": {
                g: {"working": gtot[g], "sectors": gsec.get(g)} for g in sorted(gtot)
            },
            "unemployment": unemp,
            "suppressed": {"table_26": s26, "table_29": s29, "table_3": s3, "unemployment": su},
            "rules": [
                "`poland` and `voivodeships` are the published national and voivodeship rows of the same Tabl. 26 "
                "(Polska, Województwo ...): used for the level values, not sums of the powiats.",
                "Working residents are counted where they live (Tabl. 26, 29, 3), not at the employer's seat.",
                "Powiat code = voivodeship + powiat number (4 digits); city-powiat rows are powiats. "
                "Warszawa is 1465 and its value is the exact figure in the file (941 200).",
                "sections are PKD 2007 A to S (T and U are not published). A '.' cell is withheld by GUS: "
                "null, counted in `suppressed`, never 0. `total` is Ogółem and is not the sum of the sections.",
                "Gmina rows are types 1, 2, 3 of Tabl. 29 and 3 (2,479 as in December 2025). Six gminas changed "
                "type in 2026 (rural 2 to urban-rural 3, e.g. 0601052 is 0601053 in 2026): join those on the "
                "first 6 digits.",
                "Registered unemployment: rate in % and unemployed in thousands (one decimal, as published; "
                "no exact count exists in the file). Stan w końcu października 2026.",
            ],
            "_files": [WORK_FILE, UNEMP_FILE],
        }
