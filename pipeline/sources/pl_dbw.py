from __future__ import annotations

import json
import os
import re

from ..core import gus_api
from ..core.source import Source, SourceInfo

BASE = "https://api-dbw.stat.gov.pl/api/variable"
POSITION_URL = BASE + "/variable-section-position?id-przekroj={section}&lang=pl"
CATALOGUE_URL = BASE + "/variable-section-periods?ile-na-stronie=5000&numer-strony={page}&lang=pl"
CATALOGUE_PAGES = 2

DATA = [
    ("price_m2", 307, 485, 2025),
    ("social_assistance", 503, 214, 2025),
    ("median_age", 7, 1193, 2025),
    ("gdp", 1173, 398, 2024),
    ("gva", 1174, 1302, 2024),
    ("life_expectancy", 961, 640, 2024),
    ("population_powiat_2021", 581, 52, 2021),
    ("population_powiat_2025", 581, 52, 2025),
]
EXTRAS = {
    "PL_DBW_GMINA_POPULATION": [("population_gmina_2021", 581, 51, 2021), ("population_gmina_2025", 581, 51, 2025)],
    "PL_DBW_PODREGION_DEATHS": [("deaths_podregion", 574, 558, 2025)],
    "PL_DBW_POWIAT_DEATHS": [("deaths_powiat", 574, 551, 2025)],
}
WOP_URL = "https://api-dbw.stat.gov.pl/api/dictionaries/way-of-presentation?page=0&page-size=5000&lang=pl"
WOP_FILE = "dictionaries/way_of_presentation.json"


def plan() -> list[tuple[str, int, int, int]]:
    extra = [row for env, rows in EXTRAS.items() if os.environ.get(env) == "1" for row in rows]
    return DATA + extra


def _position_file(section: int) -> str:
    return f"positions/{section}.json"


def nts_unit(symbol: str) -> tuple[str, str | None] | None:
    s = symbol
    if len(s) != 14 or not s.isdigit():
        return None
    if s == "1" + "0" * 13:
        return "polska", None
    if s[4:] == "0" * 10:
        return "macroregion", s
    if s[6:] == "0" * 8:
        return "wojewodztwo", s[4:6]
    if s[7:] == "0" * 7:
        return "region", s
    if s[9:] == "0" * 5:
        return "podregion", s
    if s[11:] == "000":
        return "powiat", s[4:6] + s[9:11]
    if s[13] in "123":
        return "gmina", s[4:6] + s[9:11] + s[11:13] + s[13]
    return None


def podregion_of(symbol: str) -> str:
    return symbol[:9] + "00000"


def cause_group(symbol: str) -> str | None:
    if symbol == TOTAL_CAUSE:
        return "total"
    m = re.match(r"([A-Z])(\d\d)", symbol)
    if not m:
        return None
    letter, num = m.group(1), int(m.group(2))
    if letter == "I":
        return "circulatory"
    if letter == "C" or (letter == "D" and num <= 48):
        return "neoplasms"
    return None


TOTAL_CAUSE = "OG119336"
CAUSE_DIM = 450
GROUP_DIM = 1044
GVA_GROUPS = {
    "OG119340": "total",
    "A": "agriculture",
    "GR218736": "industry",
    "C": "manufacturing",
    "F": "construction",
    "GR272114": "trade_transport_ict",
    "GR218738": "finance_prof",
    "GR218739": "other_services",
}
GVA_LABELS = {
    "agriculture": "A: agriculture, forestry, hunting, fishing",
    "industry": "B to E: industry",
    "manufacturing": "C: manufacturing (a part of industry)",
    "construction": "F: construction",
    "trade_transport_ict": "G to J: trade, vehicle repair, transport, accommodation, food, information and communication",
    "finance_prof": "K to N: finance, insurance, real estate, professional, scientific, technical, administrative services",
    "other_services": "O to U: public administration, education, health, culture, other services",
    "total": "all sections",
}
MEASURES = {25: "share_of_poland_pct", 105: "gdp_mln_pln", 122: "per_capita_pln", 253: "per_capita_index_pl100"}
NSP_TOPICS = {
    "birthplace": r"kraj\w* urodz|miejsce urodz|urodzon\w* za granic|cudzoziem|obywatelstw",
    "education": r"wykszta",
    "dwelling_owner": r"mieszka\w*.*(własno|właściciel|sektor)|(własno|właściciel)\w*.*mieszka",
    "sewerage": r"kanaliz",
}
NSP_EXCLUDE = r"BAEL|przedsiębiorstw|zgon|szkoł|niepełnospr|pomoc|pomocy|stypend|uczni|studen"
NSP_NAMES = r"ludność|osob|mieszka|spis|NSP|gospodarstw"


def _level(section_name: str) -> str:
    first = section_name.split(";")[0].lower()
    for key, level in (("gmin", "gmina"), ("powiat", "powiat"), ("podregion", "podregion"), ("województw", "wojewodztwo")):
        if key in first:
            return level
    return "country"


def nsp_candidates(catalogue: list[dict]) -> list[dict]:
    out = {}
    for r in catalogue:
        name, section = r["nazwa-zmienna"], r["nazwa-przekroj"]
        if re.search(NSP_EXCLUDE, name + " " + section, re.I):
            continue
        for topic, pat in NSP_TOPICS.items():
            if re.search(pat, name, re.I) and re.search(NSP_NAMES, name, re.I):
                out[(r["id-zmienna"], r["id-przekroj"])] = {
                    "topic": topic,
                    "variable": r["id-zmienna"],
                    "name": name,
                    "section": r["id-przekroj"],
                    "section_name": section,
                    "level": _level(section),
                }
    return sorted(out.values(), key=lambda c: (c["topic"], c["variable"], c["section"]))


def _is_total(pos: dict) -> bool:
    return pos["symbol"] == "0" or pos["nazwa-pozycja"].lower() == "ogółem"


def _num(value) -> float | int | None:
    if value is None:
        return None
    return int(value) if float(value).is_integer() else value


class PlDbwData:
    def __init__(self, source: Source):
        self.source = source

    def positions(self, section: int) -> dict[int, dict]:
        path = self.source.raw_dir / _position_file(section)
        return {p["id-pozycja"]: p for p in json.loads(path.read_text())}

    def scan(self, variable: int, section: int, year: int):
        pos = self.positions(section)
        for row in gus_api.dbw_rows(self.source, variable, section, year):
            territory, others = None, []
            for i in range(1, 6):
                pid = row.get(f"id-pozycja-{i}")
                if pid is None:
                    continue
                p = pos[pid]
                if len(p["symbol"]) == 14 and p["symbol"].isdigit():
                    territory = p["symbol"]
                else:
                    others.append(p)
            secret = row["id-tajnosci"] != 43 or row["id-brak-wartosci"] == 38
            yield territory, others, None if secret else _num(row["wartosc"]), row["id-sposob-prezentacji-miara"]

    def totals(self, variable: int, section: int, year: int, kind: str, free_dim: int | None = None) -> dict[str, dict[tuple[int, str], int | float | None]]:
        out: dict[str, dict] = {}
        for territory, others, value, measure in self.scan(variable, section, year):
            unit = nts_unit(territory) if territory else None
            if not unit or unit[0] != kind:
                continue
            key = "all"
            for p in others:
                if p["id-wymiar"] == free_dim:
                    key = "all" if _is_total(p) else p["symbol"]
                elif not _is_total(p):
                    key = None
                    break
            if key is not None:
                out.setdefault(unit[1], {})[(measure, key)] = value
        return out


def _members(positions: dict[int, dict]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for p in positions.values():
        unit = nts_unit(p["symbol"])
        if unit and unit[0] == "powiat" and p["data-konca"].startswith("9999"):
            out.setdefault(podregion_of(p["symbol"]), []).append(unit[1])
    return {k: sorted(v) for k, v in out.items()}


def _podregions(positions: dict[int, dict], members: dict[str, list[str]]) -> list[dict]:
    names = {p["symbol"]: p["nazwa-pozycja"] for p in positions.values() if nts_unit(p["symbol"]) and nts_unit(p["symbol"])[0] == "podregion"}
    return [{"code": c, "name": names[c], "powiats": members.get(c, [])} for c in sorted(names)]


RULES = [
    "Territory is read from the DBW position symbol (14 digits): powiat TERYT = digits 5-6 + 10-11, gmina TERYT = "
    "powiat + digits 12-14 (gmina types 1, 2, 3 only; parts of gminas and city districts are dropped), podregion = the symbol itself "
    "(GUS NTS code as DBW writes it, not the NUTS 3 code).",
    "Podregion membership: a current powiat belongs to the podregion whose symbol has the same first 9 digits (DBW position "
    "dictionary of section 485; ended units are dropped). 380 powiats in 73 podregions.",
    "Rows with a non-total value in any dimension other than the one a field reports are dropped: sex, character of place "
    "(urban/rural) and age are always 'Ogółem'.",
    "gdp: DBW 1173, section 398. gva: DBW 1174, section 1302 (NUTS 3 groups); manufacturing (C) is part of industry (B to E); "
    "total is the sum of A, B to E, F, G to J, K to N and O to U.",
    "deaths (when fetched): DBW 574, section 558 (podregion) or 551 (powiat), persons by place of residence, both sexes. circulatory = sum of ICD-10 codes I00 to I99, "
    "neoplasms = C00 to D48 (malignant, in situ and uncertain), total = DBW 'Ogółem' (it includes deaths with no cause recorded, "
    "so the three codes sum to less than total only by that margin). No code appears both as parent and as child.",
    "Deaths by cause (podregion: section 558, ~84 pages; powiat: section 551, ~114 pages) and gmina population (581, section 51, "
    "~133 pages per year) are fetched only with PL_DBW_PODREGION_DEATHS=1, PL_DBW_POWIAT_DEATHS=1 and PL_DBW_GMINA_POPULATION=1, "
    "because DBW has no filters and pages hold 5 000 rows. Without them 'deaths' is null and 'population' is powiat only.",
    "population: DBW 581, section 52, both sexes, urban and rural, all ages, 31 Dec.",
    "A value DBW withholds (secrecy flag 601, or 'no value' flag 38; DBW sends 0.0 for it) is null, never 0. A median price of 0 "
    "(no transactions, 36 powiats on the primary market) is null too.",
    "nsp_candidates: DBW has no census 2021 tables as such; the list holds catalogue variables whose name matches a topic "
    "(birthplace, education, dwelling owner, sewerage) with the level of each section. Census figures themselves stay with BDL (C2).",
]


class PlDbw(Source):
    info = SourceInfo(
        id="pl_dbw",
        title="GUS Dziedzinowa Baza Wiedzy (DBW)",
        publisher="GUS",
        homepage="https://dbw.stat.gov.pl",
        license="CC BY 4.0",
        description="Median flat price per m2 (powiat), GDP and GVA (podregion), median age (gmina), social assistance "
        "(powiat), population (powiat, optionally gmina), deaths by cause (powiat), life expectancy (podregion).",
        used_for=["Home value", "GDP", "Median age", "Poverty", "Growth", "Amenities"],
    )

    def fetch(self, force: bool = False) -> None:
        for page in range(CATALOGUE_PAGES):
            self.download(CATALOGUE_URL.format(page=page), f"catalogue/sections_p{page}.json", force=force)
        self.download(WOP_URL, WOP_FILE, force=force)
        for section in sorted({sec for _, _, sec, _ in plan()}):
            self.download(POSITION_URL.format(section=section), _position_file(section), force=force)
        for _, variable, section, year in plan():
            gus_api.dbw_rows(self, variable, section, year)

    def _catalogue(self) -> list[dict]:
        rows: list[dict] = []
        for page in range(CATALOGUE_PAGES):
            rows += json.loads((self.raw_dir / f"catalogue/sections_p{page}.json").read_text())["data"]
        return rows

    @staticmethod
    def _deaths(db: PlDbwData, section: int, kind: str) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for territory, others, value, _ in db.scan(574, section, 2025):
            unit = nts_unit(territory) if territory else None
            if not unit or unit[0] != kind or value is None:
                continue
            cause = next(p for p in others if p["id-wymiar"] == CAUSE_DIM)
            if not all(_is_total(p) for p in others if p is not cause):
                continue
            group = cause_group(cause["symbol"])
            if group:
                row = out.setdefault(unit[1], dict.fromkeys(("total", "circulatory", "neoplasms"), 0))
                row[group] += value
        return out

    def process(self) -> dict:
        db = PlDbwData(self)
        members = _members(db.positions(485))
        podregions = _podregions(db.positions(1302), members)
        codes = sorted(p["code"] for p in podregions)

        def pick(table: dict, measure: int, keys: dict[str, str]) -> dict:
            return {u: {name: row.get((measure, k)) for name, k in keys.items()} for u, row in table.items()}

        price = pick(db.totals(307, 485, 2025, "powiat", free_dim=423), 180, {"all": "all", "primary": "1", "secondary": "2"})
        price = {u: {k: v or None for k, v in row.items()} for u, row in price.items()}
        assistance = pick(
            db.totals(503, 214, 2025, "powiat", free_dim=186), 93,
            {"all": "all", "below_income_threshold": "1", "above_income_threshold": "2"},
        )
        age = pick(db.totals(7, 1193, 2025, "gmina", free_dim=1), 208, {"all": "all", "men": "1", "women": "2"})

        gdp_rows = db.totals(1173, 398, 2024, "podregion")
        gdp = {c: {name: gdp_rows.get(c, {}).get((m, "all")) for m, name in MEASURES.items()} for c in codes}
        national = db.totals(1173, 398, 2024, "polska").get(None, {})
        gdp_national = {name: national.get((m, "all")) for m, name in MEASURES.items()}
        gva_rows = db.totals(1174, 1302, 2024, "podregion", free_dim=GROUP_DIM)
        gva = {c: {name: gva_rows.get(c, {}).get((105, sym)) for sym, name in GVA_GROUPS.items()} for c in codes}
        gva_national = db.totals(1174, 1302, 2024, "polska", free_dim=GROUP_DIM).get(None, {})
        gva_national = {name: gva_national.get((105, sym)) for sym, name in GVA_GROUPS.items()}

        life: dict[str, dict] = {}
        for territory, others, value, _ in db.scan(961, 640, 2024):
            unit = nts_unit(territory)
            if unit and unit[0] == "podregion":
                sex = next(p for p in others if p["id-wymiar"] == 339)["symbol"]
                age_at = next(p for p in others if p["id-wymiar"] == 526)["symbol"].removeprefix("Y")
                life.setdefault(unit[1], {}).setdefault({"1": "men", "2": "women"}[sex], {})[age_at] = value

        population: dict[str, dict] = {}
        for year in (2021, 2025):
            for u, row in db.totals(581, 52, year, "powiat").items():
                population.setdefault(u, {})[str(year)] = row.get((93, "all"))

        deaths = {"year": 2025, "unit": "persons", "podregion": None, "powiat": None}
        if os.environ.get("PL_DBW_PODREGION_DEATHS") == "1":
            deaths["podregion"] = self._deaths(db, 558, "podregion")
        if os.environ.get("PL_DBW_POWIAT_DEATHS") == "1":
            deaths["powiat"] = self._deaths(db, 551, "powiat")
        pop = {"unit": "persons, 31 Dec", "powiat": population}
        if os.environ.get("PL_DBW_GMINA_POPULATION") == "1":
            pop["gmina"] = {}
            for year in (2021, 2025):
                for u, row in db.totals(581, 51, year, "gmina").items():
                    pop["gmina"].setdefault(u, {})[str(year)] = row.get((93, "all"))

        files = sorted(
            str(p.relative_to(self.raw_dir))
            for p in self.raw_dir.rglob("*.json")
            if p.relative_to(self.raw_dir).parts[0] in ("dbw", "positions", "dictionaries")
        )
        return {
            "vintage": "GUS DBW, read 2026-11: GDP and GVA 2024, life expectancy 2024; prices, median age, social assistance, deaths 2025; population 31 Dec 2021 and 2025",
            "podregions": podregions,
            "price_m2": {"year": 2025, "unit": "PLN per m2", "level": "powiat", "powiat": price},
            "social_assistance": {"year": 2025, "unit": "persons", "level": "powiat", "powiat": assistance},
            "median_age": {"year": 2025, "unit": "years", "level": "gmina", "gmina": age},
            "gdp": {"year": 2024, "unit": "mln PLN, current prices", "level": "podregion", "national": gdp_national, "podregion": gdp},
            "gva": {
                "year": 2024, "unit": "mln PLN, current prices", "level": "podregion",
                "groups": GVA_LABELS, "national": gva_national, "podregion": gva,
            },
            "life_expectancy": {"year": 2024, "unit": "years remaining at the given age", "level": "podregion", "podregion": life},
            "deaths": deaths,
            "population": pop,
            "nsp_candidates": nsp_candidates(self._catalogue()),
            "rules": RULES,
            "_files": files,
        }
