from __future__ import annotations

import urllib.error

from ..core import gus_api
from ..core.source import Source, SourceInfo
from .pl_nsp_obywatele import unit_to_powiat

VAR = 1633208
UNIT_LEVEL = 5
YEAR = 2020


def farm_size_values(rows: list[dict]) -> dict[str, float | None]:
    out: dict[str, float | None] = {}
    for r in rows:
        code = unit_to_powiat(r["id"])
        if code is None:
            continue
        vals = r.get("values") or []
        v = vals[0].get("val") if vals else None
        out[code] = v if isinstance(v, (int, float)) and v > 0 else None
    return out


class PlGospodarstwa(Source):
    info = SourceInfo(
        id="pl_gospodarstwa",
        title="Average farm size by powiat (Agricultural Census 2020)",
        publisher="GUS (Główny Urząd Statystyczny), BDL",
        homepage="https://bdl.stat.gov.pl/",
        license="GUS, CC BY 4.0",
        description="Average agricultural land per agricultural holding (ha, BDL P4138) per powiat, "
        "Agricultural Census (PSR) 2020.",
        used_for=["Explorer table: average farm size"],
    )

    def fetch(self, force: bool = False) -> None:
        try:
            gus_api.bdl_rows(self, VAR, UNIT_LEVEL, YEAR)
        except (gus_api.BdlRateLimited, gus_api.BdlBudgetExceeded, urllib.error.URLError) as exc:
            print(f"pl_gospodarstwa: BDL stopped: {exc}")

    def process(self) -> dict:
        rows = gus_api.bdl_rows(self, VAR, UNIT_LEVEL, YEAR)
        pages = sorted(f"bdl/{q.name}" for q in (self.raw_dir / "bdl").glob(f"{VAR}_L{UNIT_LEVEL}_{YEAR}_p*.json"))
        return {
            "vintage": f"PSR {YEAR}, GUS BDL",
            "year": YEAR,
            "powiats": farm_size_values(rows),
            "rules": [f"BDL P4138 variable {VAR} 'gospodarstwa rolne ogółem, użytki rolne ogółem' (average agricultural "
                      f"land per holding, ha), unit level {UNIT_LEVEL}, year {YEAR}; BDL powiat unit id chars 3-4 + "
                      "8-9 = 4-digit TERYT. A missing or suppressed value is null, never 0."],
            "_files": pages,
        }
