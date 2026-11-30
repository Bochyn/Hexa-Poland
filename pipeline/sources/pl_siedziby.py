from __future__ import annotations

import re

from ..core.country import WOJ
from ..core.pdf_text import extract
from ..core.source import Source, SourceInfo

URL = "https://www.gov.pl/attachment/cb87c3fd-93f3-4a16-8325-1a4799c9c8b9"
FILE = "wykaz_powiatow_siedziby.pdf"
DOCUMENT = "Podział administracyjny Polski 2022, Wykaz powiatów i ich siedzib wg województw (stan 1.01.2022)"
FIPS = {w["name"]: w["fips"] for w in WOJ}
_VOIV = re.compile(r"województwo ([\w-]+)\s+Siedziba")
_ROW = re.compile(r"\d+\.\s+(powiat(?:\s+[a-ząćęłńóśźż-]+)+?)\s+([A-ZĄĆĘŁŃÓŚŹŻ].*)")


def parse_seats(text: str) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    fips = None
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        m = _VOIV.fullmatch(line)
        if m:
            fips = FIPS[m.group(1)]
            continue
        m = _ROW.fullmatch(line)
        if m and fips:
            seat = re.sub(r"\s*\(.*\)\s*$", "", m.group(2)).strip()
            out.setdefault(fips, {})[m.group(1)] = seat
    return out


class PlSiedziby(Source):
    info = SourceInfo(
        id="pl_siedziby",
        title="Seats of powiats",
        publisher="GUS (Główny Urząd Statystyczny), published on gov.pl",
        homepage="https://stat.gov.pl/statystyka-regionalna/jednostki-terytorialne/podzial-administracyjny-polski/",
        license="Public information (GUS, source cited)",
        description="Official list of the 314 powiats and the towns that are their seats, as of 1 January 2022 "
        "(314 land powiats and 66 cities with powiat rights, unchanged since).",
        used_for=["City banners (the seat of each powiat)"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        seats = parse_seats("\n".join(extract(str(self.raw_dir / FILE))))
        n = sum(len(v) for v in seats.values())
        if n != 314:
            raise ValueError(f"expected 314 land powiats in the seat list, found {n}")
        return {
            "vintage": "GUS Wykaz powiatów i ich siedzib, stan 1.01.2022",
            "document": DOCUMENT,
            "seats": seats,
            "rules": [
                "A land powiat's seat is the town in the official list; a seat outside the powiat (a ring around a "
                "big city) is kept as the seat name. Cities with powiat rights are their own seat.",
            ],
            "_files": [FILE],
        }
