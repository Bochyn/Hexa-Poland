from __future__ import annotations

import io
import re
import zipfile

from ..core.source import Source, SourceInfo
from ..core.xlsx import Book, num

URL = (
    "https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/"
    "5511/9/25/1/transport_wyniki_dzialalnosci_w_2025_r.zip"
)
FILE = "transport.zip"
AIR_FILE = "dzial_4_transport_lotniczy.xlsx"
SEA_FILE = "dzial_8_porty_morskie.xlsx"
YEAR = "2025"
AIR_CARGO_SHEET = "10(110)"
AIR_PAX_SHEET = "11(111)"
SEA_SHEET = "4(137)"
SEAPORT_MIN_KT = 100


def _count(v) -> int | None:
    if isinstance(v, str) and v.strip() in ("–", "-"):
        return 0
    n = num(v)
    return None if n is None else int(round(n))


def _name(a: str) -> str:
    return a.replace("\xa0", " ").replace("Warszawa Modlin", "Warszawa-Modlin").strip()


def airport_rows(rows: list[dict], *, stop: str = "w tym") -> tuple[dict[str, int | None], int | None]:
    out: dict[str, int | None] = {}
    total = None
    for r in rows:
        a = r.get("A", "").replace("\xa0", " ")
        if a.startswith(stop):
            break
        if r.get("B") == YEAR and a == "Total":
            total = _sum(r)
        elif "C" in r and "D" in r and "B" not in r and not a.startswith(("a ", "Tablica")) and a:
            out[_name(a)] = _sum(r)
    return out, total


def _sum(r: dict) -> int | None:
    c, d = _count(r.get("C")), _count(r.get("D"))
    return None if c is None or d is None else c + d


def seaports(rows: list[dict]) -> dict[str, int | None]:
    out: dict[str, int | None] = {}
    cur = None
    for r in rows:
        a = r.get("A", "")
        keys = set(r) - {"_r"}
        head = a.split("\n")[0].strip()
        if keys == {"A"} and head and head.upper() == head and not a.startswith(("KATEGORIE", "Tablica")):
            cur = head.title()
        elif cur and r.get("B") == YEAR and a == "Total":
            kt = num(r.get("C"))
            out[cur] = None if kt is None else int(round(kt * 1000))
            cur = None
    return out


class PlGusTransport(Source):
    info = SourceInfo(
        id="pl_gus_transport",
        title="Airports and seaports, 2025",
        publisher="GUS (Główny Urząd Statystyczny)",
        homepage="https://stat.gov.pl/obszary-tematyczne/transport-i-lacznosc/",
        license="GUS, CC BY 4.0",
        description="Passengers and freight of the 15 Polish airports (Tabl. 110, 111) and cargo of "
        "seaports (Tabl. 137), year 2025.",
        used_for=["Airports and ports on the infrastructure layer"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        with zipfile.ZipFile(self.raw_dir / FILE) as zf:
            air = Book(io.BytesIO(zf.read(AIR_FILE)))
            pax, pax_total = airport_rows(air.rows(AIR_PAX_SHEET))
            cargo, cargo_total = airport_rows(air.rows(AIR_CARGO_SHEET))
            ports = seaports(Book(io.BytesIO(zf.read(SEA_FILE))).rows(SEA_SHEET))
        national = ports.pop("Ogółem", None)
        airports = {
            n: {"passengers": pax[n], "cargo_t": cargo.get(n)} for n in sorted(pax)
        }
        big = {p: t for p, t in ports.items() if t is not None and t >= SEAPORT_MIN_KT * 1000}
        return {
            "vintage": "GUS Transport, wyniki działalności w 2025 r. (30.09.2026)",
            "year": 2025,
            "airports": airports,
            "airports_total": {"passengers": pax_total, "cargo_t": cargo_total},
            "seaports": {p: {"tons": t} for p, t in ports.items()},
            "seaports_total_tons": national,
            "seaports_100kt": sorted(big, key=big.get, reverse=True),
            "rules": [
                "airports: passengers = domestic + foreign handled in commercial air service (Tabl. 111, "
                "'Ogółem'); cargo_t = freight and mail loaded and unloaded, domestic + foreign (Tabl. 110), in tonnes. "
                "GUS '–' (none) is 0 here; an airport missing from a table is null. Names as in GUS.",
                "seaports: cargo turnover 2025 in tonnes (GUS gives thousand tonnes with 3 decimals), Tabl. 137, "
                "'Total'. seaports_100kt lists ports with 100 kt or more, largest first. Inland ports have no "
                "port-level figure in this publication.",
            ],
            "_files": [FILE],
        }
