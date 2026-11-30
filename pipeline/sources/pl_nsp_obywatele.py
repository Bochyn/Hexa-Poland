from __future__ import annotations

import json
import urllib.error

from ..core import gus_api
from ..core.store import load_interim
from .pl_nsp import gmina_values
from ..core.source import Source, SourceInfo

YEAR = 2021
UNIT_LEVEL = 5
VARS = {
    "edu_higher": (1671149, "wykształcenie wyższe"),
    "edu_secondary": (1671150, "średnie i policealne - ogółem"),
    "edu_vocational": (1671153, "zasadnicze zawodowe/branżowe"),
    "edu_lower_primary": (1671154, "gimnazjalne i podstawowe ukończone"),
    "edu_lower_none": (1671155, "podstawowe nieukończone i bez wykształcenia szkolnego"),
}
ORIGIN_VAR = 1734737
GMINA_LEVEL = 6


def origin_by_powiat(since_birth: dict[str, int | None], nsp_gminas: dict) -> dict[str, dict]:
    acc: dict[str, dict] = {}
    for code, g in nsp_gminas.items():
        a = acc.setdefault(code[:4], {"origin_total": 0, "origin_since_birth": 0, "origin_abroad": 0})
        for field, v in (("origin_total", g.get("population")), ("origin_since_birth", since_birth.get(code)),
                         ("origin_abroad", g.get("foreign_born"))):
            a[field] = None if a[field] is None or v is None else a[field] + v
    return acc


def unit_to_powiat(unit_id: str) -> str | None:
    if len(unit_id) != 12 or not unit_id.isascii() or not unit_id.isdigit() or unit_id[9:] != "000":
        return None
    if unit_id[7:9] == "00":
        return None
    return unit_id[2:4] + unit_id[7:9]


def powiat_values(rows: list[dict]) -> dict[str, int | None]:
    out: dict[str, int | None] = {}
    for r in rows:
        code = unit_to_powiat(r["id"])
        if code is None:
            continue
        vals = r.get("values") or []
        out[code] = vals[0].get("val") if vals else None
    return out


class PlNspObywatele(Source):
    info = SourceInfo(
        id="pl_nsp_obywatele",
        title="NSP 2021 by powiat: education and origin",
        publisher="GUS (Główny Urząd Statystyczny), BDL",
        homepage="https://bdl.stat.gov.pl/",
        license="GUS, CC BY 4.0",
        description="Residents 13+ by level of "
        "education (BDL P4314) per powiat, census 31.03.2021.",
        used_for=["Citizens rows: education, origin"],
    )

    def fetch(self, force: bool = False) -> None:
        for field, (var, _) in VARS.items():
            try:
                gus_api.bdl_rows(self, var, UNIT_LEVEL, YEAR)
            except (gus_api.BdlRateLimited, gus_api.BdlBudgetExceeded, urllib.error.URLError) as exc:
                print(f"pl_nsp_obywatele: BDL stopped at {field}: {exc}")
                return
        try:
            gus_api.bdl_rows(self, ORIGIN_VAR, GMINA_LEVEL, YEAR)
        except (gus_api.BdlRateLimited, gus_api.BdlBudgetExceeded, urllib.error.URLError) as exc:
            print(f"pl_nsp_obywatele: BDL stopped at origin: {exc}")

    def _cached(self, var: int, level: int = UNIT_LEVEL) -> bool:
        bdl = self.raw_dir / "bdl"
        p0 = bdl / f"{var}_L{level}_{YEAR}_p0.json"
        if not p0.exists():
            return False
        pages = -(-int(json.loads(p0.read_text()).get("totalRecords") or 0) // gus_api.BDL_PAGE)
        return all((bdl / f"{var}_L{level}_{YEAR}_p{i}.json").exists() for i in range(pages))

    def process(self) -> dict:
        powiats: dict[str, dict] = {}
        deferred = []
        files: list[str] = []
        for field, (var, _) in VARS.items():
            if not self._cached(var):
                deferred.append({"field": field, "variable": var, "reason": "BDL variable not fetched (HTTP 500 "
                                 "outage or call budget); re-run fetch with BDL_BUDGET=300"})
                continue
            for code, v in powiat_values(gus_api.bdl_rows(self, var, UNIT_LEVEL, YEAR)).items():
                powiats.setdefault(code, {})[field] = v
            files += sorted(f"bdl/{q.name}" for q in (self.raw_dir / "bdl").glob(f"{var}_L{UNIT_LEVEL}_{YEAR}_p*.json"))
        if self._cached(ORIGIN_VAR, GMINA_LEVEL):
            vals = gmina_values(gus_api.bdl_rows(self, ORIGIN_VAR, GMINA_LEVEL, YEAR))
            for code, rec in origin_by_powiat(vals, load_interim("pl_nsp")["gminas"]).items():
                powiats.setdefault(code, {}).update(rec)
            files += sorted(f"bdl/{q.name}" for q in (self.raw_dir / "bdl").glob(f"{ORIGIN_VAR}_L{GMINA_LEVEL}_{YEAR}_p*.json"))
        else:
            deferred.append({"field": "origin", "variable": ORIGIN_VAR, "reason": "BDL variable 1734737 not fetched "
                             "(call budget); re-run fetch with BDL_BUDGET=340"})
        return {
            "vintage": "NSP 2021, stan 31.03.2021",
            "census_date": "2021-03-31",
            "powiats": powiats,
            "deferred": deferred,
            "rules": [
                "edu_* = BDL P4314, age 'ogółem': higher 1671149, secondary and post-secondary 1671150, basic "
                "vocational 1671153, lower secondary and primary completed 1671154, primary not completed or no "
                "schooling 1671155; 'nieustalony' (1671156) is not fetched, so the education total is the sum of the five.",
                "BDL powiat unit id (12 digits, ends 000): voivodeship = chars 3-4, powiat = chars 8-9. A missing "
                "or suppressed value is null, never 0.",
                "origin_since_birth = BDL P4463 variable 1734737 (zamieszkała od urodzenia), gmina level; origin_abroad "
                "= P4299 variable 1654830 and origin_total = NSP 2021 residents, both from pl_nsp. Gminas sum into the "
                "powiat by the first 4 TERYT digits; a gmina with a missing value makes that powiat field null.",
            ],
            "_files": files,
        }
