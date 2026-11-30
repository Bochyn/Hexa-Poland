from __future__ import annotations

import re

from ..core.source import Source, SourceInfo
from ..core.xlsx import XlsBook, num

PAGE = "https://www.gov.pl/web/finanse/2025-bis"
FILES = {
    "taxpayers": ("podatnicy_2025.xls", "https://www.gov.pl/attachment/a88d35b3-81b9-41a4-8d28-f148e8182c00"),
    "groups": ("pgk_2025.xls", "https://www.gov.pl/attachment/a727b881-e562-42fc-94cd-9d5330bbd63a"),
}
PAGES = {
    "strona_cit.html": "https://www.gov.pl/web/finanse/indywidualne-dane-podatnikow-cit",
    "strona_2025.html": PAGE,
    "ponowne_wykorzystywanie.html": "https://www.gov.pl/web/finanse/ponowne-wykorzystywanie",
    "warunki_korzystania.html": "https://www.gov.pl/web/gov/warunki-korzystania",
    "prawa_autorskie.html": "https://www.gov.pl/web/gov/prawa-autorskie",
}
TAXPAYERS_RANGE = (4000, 5500)
GROUPS_RANGE = (80, 200)

_PARTNERSHIP = re.compile(
    r"SPÓŁKA\s+(?:JAWNA|KOMANDYTOWA|KOMANDYTOWO\s*-\s*AKCYJNA|PARTNERSKA|CYWILNA)"
    r"|(?<![\w.])(?:SP\.?\s?K\.?|SP\.?\s?J\.?|S\.?\s?J\.|S\.C\.|SP\.?\s?P\.?|SKA)(?![\w])",
    re.I,
)
_COMPANY_PARTNER = re.compile(
    r"Z\s+OGRANICZONĄ\s+ODPOWIEDZIALNOŚCIĄ|Z\s+O\.\s?O\.|SPÓŁKA\s+AKCYJNA|PROSTA\s+SPÓŁKA\s+AKCYJNA"
    r"|\bS\.\s?A\.|\bSA\b|\bGMBH\b",
    re.I,
)

RULES = [
    "Source: the Ministry of Finance publication under art. 27b of the CIT act: taxpayers whose revenue in the tax "
    "year exceeded EUR 50 million, and tax capital groups (PGK, whose revenue and costs are the sum of all their "
    "companies). Tax year 2025, state of 1 August 2026. The files have no address and no representing company.",
    "Names are kept exactly as published. Amounts are PLN as published; a missing cell is null, never 0. "
    "tax_due is 'podatek należny' after art. 24b; 0 means the taxpayer reported no tax due.",
    "person_name is true when the name contains a partnership form (spółka jawna, komandytowa, "
    "komandytowo-akcyjna, partnerska, cywilna, or sp.k., sp.j., s.c., SKA) and no company among the partners "
    "(sp. z o.o., spółka akcyjna, S.A., GmbH). Such a name usually carries the surname of a natural person "
    "(the general partner). Limits: a partnership whose general partner is a company is not flagged even if a "
    "person's name is in the brand; the check does not recognise other names of persons.",
]


def person_name(name: str) -> bool:
    return bool(_PARTNERSHIP.search(name)) and not _COMPANY_PARTNER.search(name)


def _nip(v: str | None) -> str | None:
    d = re.sub(r"\D", "", v or "")
    return d if len(d) == 10 else None


def parse(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        nip = _nip(r.get("C"))
        if not (r.get("B") and nip):
            continue
        out.append({
            "nip": nip,
            "name": r["B"],
            "tax_due": num(r.get("X")),
            "revenue": num(r.get("F")),
            "income": num(r.get("N")),
            "period_from": r.get("D"),
            "period_to": r.get("E"),
        })
    return out


def _check(label: str, n: int, rng: tuple[int, int]) -> None:
    if not rng[0] <= n <= rng[1]:
        raise ValueError(f"pl_mf_cit: {n} {label}, expected {rng[0]}..{rng[1]}")


class PlMfCit(Source):
    info = SourceInfo(
        id="pl_mf_cit",
        title="Individual CIT taxpayer data (art. 27b), tax year 2025",
        publisher="Ministerstwo Finansów (MF), published on gov.pl",
        homepage="https://www.gov.pl/web/finanse/indywidualne-dane-podatnikow-cit",
        license="Public sector information, reuse free of charge; cite MF as the source and say that the data was processed",
        description="Revenue, income and tax due of corporate taxpayers with revenue above EUR 50 million and of tax "
        "capital groups, from the tax returns for 2025 (state of 1 August 2026).",
        used_for=["Powiat panel: the largest companies with a seat in the powiat, by corporate income tax"],
        attribution="Source: Ministerstwo Finansów (MF), Indywidualne dane podatników CIT, tax year 2025, state of "
        "1 August 2026. Processed by Hexa Poland.",
    )

    def fetch(self, force: bool = False) -> None:
        for rel, url in PAGES.items():
            self.download(url, rel, force=force)
        for rel, url in FILES.values():
            self.download(url, rel, force=force, expect_binary=True)

    def _read(self, key: str, rng: tuple[int, int]) -> list[dict]:
        book = XlsBook(str(self.raw_dir / FILES[key][0]))
        rows = parse(book.rows(book.sheet_names()[0]))
        _check(key, len(rows), rng)
        return rows

    def process(self) -> dict:
        taxpayers = self._read("taxpayers", TAXPAYERS_RANGE)
        groups = self._read("groups", GROUPS_RANGE)
        for t in taxpayers:
            t["person_name"] = person_name(t["name"])
        for g in groups:
            g["representative_nip"] = None
        return {
            "vintage": "MF indywidualne dane podatników CIT, rok podatkowy 2025, stan 1.08.2026",
            "rules": RULES,
            "taxpayers": taxpayers,
            "groups": groups,
            "counts": {
                "taxpayers": len(taxpayers),
                "taxpayers_tax_due_positive": sum(1 for t in taxpayers if (t["tax_due"] or 0) > 0),
                "groups": len(groups),
                "person_name": sum(t["person_name"] for t in taxpayers),
            },
            "_files": [f for f, _ in FILES.values()],
        }
