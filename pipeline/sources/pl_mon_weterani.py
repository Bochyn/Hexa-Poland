from __future__ import annotations

import json

from ..core import xlsx
from ..core.paths import INTERIM
from ..core.source import Source, SourceInfo

URL = "https://api.dane.gov.pl/resources/2759842/file"
FILE = "weterani.xlsx"
DATE = "2026-09-30"
ALIASES = {"jeleniogórski": "karkonoski"}


def match_powiat(name: str, powiaty: list[dict], state_fips: str | None = None) -> str:
    name = ALIASES.get(name.strip(), name.strip())
    hits = [p["teryt"] for p in powiaty if p["name"].removeprefix("powiat ").strip() == name
            and state_fips in (None, p["state_fips"])]
    if len(hits) != 1:
        raise ValueError(f"powiat {name!r} matches {hits}")
    return hits[0]


class PlMonWeterani(Source):
    info = SourceInfo(
        id="pl_mon_weterani",
        title="Veterans per powiat",
        publisher="Ministerstwo Obrony Narodowej (dane.gov.pl)",
        homepage="https://dane.gov.pl",
        license="CC0",
        description="Veterans and wounded veterans (status holders) per powiat, quarterly.",
        used_for=["Veterans lens"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        prg = json.loads((INTERIM / "pl_prg.json").read_text())["data"]
        powiaty = prg["powiaty"]
        fips = {s["name"]: s["fips"] for s in prg["states"]}
        book = xlsx.Book(self.raw_dir / FILE)
        out = []
        for r in book.rows(book.sheet_names()[0])[1:]:
            out.append(
                {
                    "teryt": match_powiat(r["C"], powiaty, fips[r["B"]]),
                    "name": r["C"],
                    "veterans": xlsx.num(r["D"]),
                    "wounded": xlsx.num(r["E"]),
                    "total": xlsx.num(r["F"]),
                }
            )
        return {
            "vintage": f"MON veterans statistics, {DATE}",
            "date": DATE,
            "total": sum(r["total"] for r in out),
            "powiaty": out,
            "rules": [
                "veterans = WETERAN, wounded = WETERAN POSZKODOWANY, total = SUMA (as in the file); the lens uses total.",
                "Names carry no TERYT: matched exactly to PRG powiat names within the voivodeship ('powiat ' removed, case kept so 'Kraków' "
                "(city) and 'krakowski' (land) stay apart); 'jeleniogórski' is read as GUS 'karkonoski'.",
                f"Reference date {DATE} is taken from the research notes; the sheet itself prints no date.",
            ],
            "_files": [FILE],
        }
