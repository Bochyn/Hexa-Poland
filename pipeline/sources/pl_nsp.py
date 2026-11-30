from __future__ import annotations

import json
import urllib.error

from ..core import gus_api, teryt
from ..core.store import load_interim
from ..core.source import Source, SourceInfo
from ..core.xlsx import Book
from . import pl_nsp_wyznania

YEAR = 2021
UNIT_LEVEL = 6
VARS = {
    "foreign_born": (1654830, "P4299", "ogółem, urodzeni za granicą"),
    "higher_education": (1719969, "P4318", "ogółem, wykształcenie wyższe (ludność 13+)"),
    "higher_education_base": (1719968, "P4318", "ogółem, ogółem (ludność 13+)"),
    "dwellings_natural": (1723641, "P4388", "osób fizycznych, mieszkania ogółem"),
    "dwellings_total": (1723638, "P4388", "ogółem, mieszkania ogółem"),
}
SEWERAGE_VAR = 9153
SEWERAGE_YEAR = 2024


def unit_to_gmina(unit_id: str) -> str | None:
    if len(unit_id) != 12 or not unit_id.isascii() or not unit_id.isdigit():
        return None
    code = unit_id[2:4] + unit_id[7:]
    try:
        return teryt.valid_gmina(code)
    except ValueError:
        return None


def sewerage_share(persons: int | None, residents: int | None) -> float | None:
    if persons is None or not residents:
        return None
    share = persons / residents
    return round(min(share, 1.0), 4) if share <= 1.05 else None


def gmina_values(rows: list[dict]) -> dict[str, int | None]:
    parts: dict[str, list] = {}
    totals: dict[str, int | None] = {}
    for r in rows:
        code = unit_to_gmina(r["id"])
        if code is None:
            continue
        vals = r.get("values") or []
        v = vals[0].get("val") if vals else None
        if code[6] in "45":
            parts.setdefault(code[:6] + "3", []).append(v)
        else:
            totals[code] = v
    out = {k: (None if any(v is None for v in vs) else sum(vs)) for k, vs in parts.items() if k not in totals}
    out.update(totals)
    return out


class PlNsp(Source):
    info = SourceInfo(
        id="pl_nsp",
        title="NSP 2021 by gmina: country of birth, education, dwelling owners",
        publisher="GUS (Główny Urząd Statystyczny), BDL",
        homepage="https://bdl.stat.gov.pl/",
        license="GUS, CC BY 4.0",
        description="Residents born abroad (BDL P4299) and residents 13+ with higher education (BDL P4318), "
        "census 31.03.2021, per gmina.",
        used_for=["Foreign-born lens", "Education lens"],
    )

    def fetch(self, force: bool = False) -> None:
        jobs = [(f, v, YEAR) for f, (v, _, _) in VARS.items()] + [("sewerage", SEWERAGE_VAR, SEWERAGE_YEAR)]
        for field, var, year in jobs:
            try:
                gus_api.bdl_rows(self, var, UNIT_LEVEL, year)
            except (gus_api.BdlRateLimited, gus_api.BdlBudgetExceeded, urllib.error.URLError) as exc:
                print(f"pl_nsp: BDL stopped at {field}: {exc}")
                return

    def _cached(self, var: int, year: int = YEAR) -> bool:
        bdl = self.raw_dir / "bdl"
        p0 = bdl / f"{var}_L{UNIT_LEVEL}_{year}_p0.json"
        if not p0.exists():
            return False
        pages = -(-int(json.loads(p0.read_text()).get("totalRecords") or 0) // gus_api.BDL_PAGE)
        return all((bdl / f"{var}_L{UNIT_LEVEL}_{year}_p{i}.json").exists() for i in range(pages))

    def _population(self) -> dict[str, int]:
        gm, _ = pl_nsp_wyznania.parse_gminas(Book(pl_nsp_wyznania.PlNspWyznania().raw_dir / pl_nsp_wyznania.FILE).rows(pl_nsp_wyznania.SHEET))
        return {c: g["population"] for c, g in gm.items() if g["population"] is not None}

    def _sewerage(self, gminas: dict) -> None:
        persons = gmina_values(gus_api.bdl_rows(self, SEWERAGE_VAR, UNIT_LEVEL, SEWERAGE_YEAR))
        pop = {c[:6]: g["population"] for c, g in load_interim("pl_gus_ludnosc")["gminas"].items()}
        for c, g in gminas.items():
            p = persons.get(c)
            g["sewerage_persons"], g["sewerage_year"], g["sewerage"] = p, SEWERAGE_YEAR if p is not None else None, None
            g["sewerage"] = sewerage_share(p, pop.get(c[:6]))

    def process(self) -> dict:
        pop = self._population()
        gminas = {c: {"population": p} for c, p in pop.items()}
        deferred = []
        got = []
        for field, (var, _, _) in VARS.items():
            if not self._cached(var):
                deferred.append({"lens": field, "variable": var, "reason": "BDL variable not fully fetched: the "
                                 "server answered HTTP 500 on every request from page 19 of 38 (BDL outage), "
                                 "or the call budget ended; re-run fetch with BDL_BUDGET=200"})
                continue
            vals = gmina_values(gus_api.bdl_rows(self, var, UNIT_LEVEL, YEAR))
            got.append(var)
            for c, g in gminas.items():
                g[field] = vals.get(c)
        base_estimated = "higher_education_base" not in {k for k, v in VARS.items() if v[0] in got}
        if base_estimated:
            for g in gminas.values():
                g["higher_education_base"] = g["population"]
        files = []
        if self._cached(SEWERAGE_VAR, SEWERAGE_YEAR):
            self._sewerage(gminas)
            files += sorted(f"bdl/{q.name}" for q in (self.raw_dir / "bdl").glob(f"{SEWERAGE_VAR}_L{UNIT_LEVEL}_{SEWERAGE_YEAR}_p*.json"))
        else:
            deferred.append({"lens": "sewerage", "variable": SEWERAGE_VAR, "reason": "BDL variable not fully fetched; "
                             "re-run fetch with BDL_BUDGET=300"})
        files += sorted(f"bdl/{q.name}" for v in got for q in (self.raw_dir / "bdl").glob(f"{v}_L{UNIT_LEVEL}_{YEAR}_p*.json"))
        files.append(f"../{pl_nsp_wyznania.PlNspWyznania.info.id}/{pl_nsp_wyznania.FILE}")
        return {
            "vintage": "NSP 2021, stan 31.03.2021",
            "census_date": "2021-03-31",
            "gminas": gminas,
            "deferred": deferred,
            "rules": [
                "sewerage_persons = BDL P1601 variable 9153 (ludność korzystająca z sieci kanalizacyjnej, persons) for "
                "2024, the latest year; BDL has no gmina percentage. sewerage = persons / residents of the gmina at "
                "30.06.2026 (pl_gus_ludnosc, joined on the first 6 TERYT digits), capped at 1; the denominator is two "
                "years newer than the numerator, so the share is approximate. sewerage_year = 2024.",
                "foreign_born = BDL P4299 variable 1654830 (urodzeni za granicą); population = NSP 2021 "
                "residents (Tabl. 7 of the religion workbook, 'Ogółem').",
                "higher_education = BDL P4318 variable 1719969 (wykształcenie wyższe); higher_education_base = "
                "variable 1719968 (ludność 13+ ogółem); while that variable is deferred the base is all NSP residents and higher_education_base_estimated is true. Share = higher_education / higher_education_base.",
                "dwellings_natural = BDL P4388 variable 1723641 (osób fizycznych, mieszkania ogółem); "
                "dwellings_total = variable 1723638 (ogółem). Owner type, not tenure; BDL gives no separate "
                "count of occupied dwellings, so the base is all dwellings counted in P4388.",
                "BDL unit id (12 digits) maps to TERYT as voivodeship = chars 3-4, powiat+gmina+type = last 5 "
                "chars. Town (type 4) and rural part (type 5) of an urban-rural gmina are summed into the "
                "type-3 code; a missing part makes the gmina null.",
                "A gmina absent from BDL, or with a suppressed value, is null, never 0. Gmina codes are those "
                "of March 2021 (population workbook); about 70 differ from 2026 in the type digit: join on "
                "the first 6 digits.",
            ],
            "_files": files,
        }
