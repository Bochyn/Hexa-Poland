from __future__ import annotations

import urllib.error

from ..core import gus_api
from ..core.source import Source, SourceInfo

VAR = 194828
UNIT_LEVEL = 2
YEAR = 2025


def unit_to_voivodeship(unit_id: str) -> str | None:
    if len(unit_id) != 12 or not unit_id.isascii() or not unit_id.isdigit() or unit_id[4:] != "00000000":
        return None
    return unit_id[2:4]


def voivodeship_values(rows: list[dict]) -> dict[str, float | None]:
    out: dict[str, float | None] = {}
    for r in rows:
        code = unit_to_voivodeship(r["id"])
        if code is None:
            continue
        vals = r.get("values") or []
        out[code] = vals[0].get("val") if vals else None
    return out


class PlLesistosc(Source):
    info = SourceInfo(
        id="pl_lesistosc",
        title="Forest cover by voivodeship",
        publisher="GUS (Główny Urząd Statystyczny), BDL",
        homepage="https://bdl.stat.gov.pl/",
        license="GUS, CC BY 4.0",
        description="Forest cover (lesistość, % of land area, BDL P1591) per voivodeship, 2025.",
        used_for=["Accuracy test: forest share per voivodeship"],
    )

    def fetch(self, force: bool = False) -> None:
        try:
            gus_api.bdl_rows(self, VAR, UNIT_LEVEL, YEAR)
        except (gus_api.BdlRateLimited, gus_api.BdlBudgetExceeded, urllib.error.URLError) as exc:
            print(f"pl_lesistosc: BDL stopped: {exc}")

    def process(self) -> dict:
        vals = voivodeship_values(gus_api.bdl_rows(self, VAR, UNIT_LEVEL, YEAR))
        return {
            "vintage": f"GUS BDL, {YEAR}",
            "year": YEAR,
            "voivodeships": vals,
            "rules": [f"BDL P1591 variable {VAR} 'lesistość w %' (forest area / total area), unit level 2, year "
                      f"{YEAR}; BDL voivodeship unit id chars 3-4 = TERYT voivodeship."],
            "_files": [f"bdl/{VAR}_L{UNIT_LEVEL}_{YEAR}_p0.json"],
        }
