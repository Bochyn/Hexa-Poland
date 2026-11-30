from __future__ import annotations

from collections import defaultdict

from .citizens import age_row

_DEFS = [
    ("median_wage", "pln", "desc", "PLN per month", "zł miesięcznie", "powiat", 2026, "pl_gus_place", False,
     "highest median wage", "najwyższa mediana płac",
     "Median gross monthly pay of employees who live in the powiat, May 2026. The pay of a person, not household income.",
     "Mediana miesięcznego wynagrodzenia brutto pracowników mieszkających w powiecie, maj 2026. To zarobki osoby, nie dochód gospodarstwa."),
    ("price_m2", "pln", "desc", "PLN per m²", "zł za m²", "powiat", 2025, "pl_dbw", False,
     "highest flat prices", "najdroższe mieszkania",
     "Average price of a flat sold in the powiat in 2025, new and used flats together.",
     "Średnia cena metra kwadratowego mieszkania sprzedanego w powiecie w 2025 roku, rynek pierwotny i wtórny razem."),
    ("gdp_per_capita", "pln", "desc", "PLN per resident", "zł na mieszkańca", "podregion", 2024, "pl_dbw", "city",
     "highest GDP per resident", "najwyższy PKB na mieszkańca",
     "GUS publishes GDP for 73 subregions. A powiat inside a larger subregion gets a share by its jobs, so its value is an "
     "estimate (≈); only six cities are a whole subregion. Estimated and exact values are ranked together.",
     "GUS podaje PKB dla 73 podregionów. Powiat w większym podregionie dostaje udział według liczby miejsc pracy, więc jego "
     "wartość jest szacunkiem (≈); tylko sześć miast to cały podregion. Wartości szacowane i dokładne są w jednym rankingu."),
    ("unemployment", "pct", "asc", "share of the labour force", "udział aktywnych zawodowo", "powiat", 2026, "pl_gus_praca", False,
     "lowest unemployment", "najniższe bezrobocie",
     "Registered unemployment, October 2026. The lowest rate takes first place.",
     "Bezrobocie rejestrowane, październik 2026. Pierwsze miejsce ma najniższa stopa."),
    ("median_age_youngest", "years", "asc", "years", "lat", "gmina_to_powiat", 2026, "pl_gus_ludnosc", True,
     "youngest residents", "najmłodsi mieszkańcy",
     "Median age worked out from the 5-year age groups of the powiat's gminas at 30 June 2026. The youngest powiat takes first place.",
     "Mediana wieku policzona z pięcioletnich grup wieku gmin powiatu na 30 czerwca 2026. Pierwsze miejsce ma najmłodszy powiat."),
    ("median_age_oldest", "years", "desc", "years", "lat", "gmina_to_powiat", 2026, "pl_gus_ludnosc", True,
     "oldest residents", "najstarsi mieszkańcy",
     "The same median age as for the youngest residents, ranked the other way: the oldest powiat takes first place.",
     "Ta sama mediana wieku co przy najmłodszych mieszkańcach, uszeregowana odwrotnie: pierwsze miejsce ma najstarszy powiat."),
    ("higher_education", "pct", "desc", "share of residents aged 13+", "udział mieszkańców w wieku 13+", "powiat", 2021, "pl_nsp_obywatele", False,
     "highest share with higher education", "najwyższy udział osób z wyższym wykształceniem",
     "Residents aged 13 and over with a university degree, census 2021.",
     "Mieszkańcy w wieku 13 lat i więcej z wyższym wykształceniem, spis 2021."),
    ("workers_science", "float", "desc", "workers per 1 000 residents", "pracujących na 1000 mieszkańców", "powiat", 2025, "pl_gus_praca", False,
     "most information and professional-services workers", "najwięcej pracujących w informacji i usługach profesjonalnych",
     "Working residents in information and communication plus professional, scientific and technical activity, per 1 000 "
     "residents, December 2025. Empty where GUS withholds a section.",
     "Pracujący mieszkańcy w informacji i komunikacji oraz w działalności profesjonalnej, naukowej i technicznej na 1000 "
     "mieszkańców, grudzień 2025. Brak wartości, gdy GUS ukrywa sekcję."),
    ("workers_culture", "float", "desc", "workers per 1 000 residents", "pracujących na 1000 mieszkańców", "powiat", 2025, "pl_gus_praca", False,
     "most culture and recreation workers", "najwięcej pracujących w kulturze i rekreacji",
     "Working residents in culture, entertainment and recreation per 1 000 residents, December 2025. Empty where GUS withholds the section.",
     "Pracujący mieszkańcy w kulturze, rozrywce i rekreacji na 1000 mieszkańców, grudzień 2025. Brak wartości, gdy GUS ukrywa sekcję."),
    ("workers_production", "float", "desc", "workers per 1 000 residents", "pracujących na 1000 mieszkańców", "powiat", 2025, "pl_gus_praca", False,
     "most industry and construction workers", "najwięcej pracujących w przemyśle i budownictwie",
     "Working residents in mining, manufacturing, energy, water and construction per 1 000 residents, December 2025. Where "
     "GUS withholds a section the number is a lower bound and is marked so.",
     "Pracujący mieszkańcy w górnictwie, przetwórstwie, energetyce, gospodarce wodnej i budownictwie na 1000 mieszkańców, "
     "grudzień 2025. Gdy GUS ukrywa sekcję, liczba jest dolną granicą i jest tak oznaczona."),
    ("workers_food", "float", "desc", "workers per 1 000 residents", "pracujących na 1000 mieszkańców", "powiat", 2025, "pl_gus_praca", False,
     "most farm, forest and fishing workers", "najwięcej pracujących w rolnictwie, leśnictwie i rybactwie",
     "Working residents in agriculture, forestry and fishing per 1 000 residents, December 2025. Empty where GUS withholds the section.",
     "Pracujący mieszkańcy w rolnictwie, leśnictwie i rybactwie na 1000 mieszkańców, grudzień 2025. Brak wartości, gdy GUS ukrywa sekcję."),
    ("forest_share", "pct", "desc", "share of land", "udział powierzchni", "hex", 2018, "pl_clc", True,
     "highest forest cover", "najwyższa lesistość",
     "Share of forest (CORINE 2018), averaged over the map hexes that belong to the powiat. An estimate that follows hex edges, not the border. Empty for the few small city powiats that own no hex.",
     "Udział lasów (CORINE 2018), uśredniony po heksach mapy należących do powiatu. To szacunek, który idzie po krawędziach heksów, a nie po granicy. Brak wartości w kilku małych powiatach miejskich, które nie mają własnego heksa."),
    ("built_up_share", "pct", "desc", "share of land", "udział powierzchni", "hex", 2018, "pl_clc", True,
     "most built-up land", "najwięcej zabudowy",
     "Share of built-up land (CORINE 2018), averaged over the map hexes that belong to the powiat. An estimate that follows hex edges, not the border. Empty for the few small city powiats that own no hex.",
     "Udział zabudowy (CORINE 2018), uśredniony po heksach mapy należących do powiatu. To szacunek, który idzie po krawędziach heksów, a nie po granicy. Brak wartości w kilku małych powiatach miejskich, które nie mają własnego heksa."),
    ("farm_size", "float", "desc", "ha per farm", "ha na gospodarstwo", "powiat", 2020, "pl_gospodarstwa", False,
     "largest farms", "największe gospodarstwa",
     "Average farmland per farm, Agricultural Census 2020.",
     "Średnia powierzchnia użytków rolnych na jedno gospodarstwo, Powszechny Spis Rolny 2020."),
    ("growth", "pct", "desc", "change 2021 to 2025", "zmiana 2021–2025", "powiat", 2025, "pl_dbw", False,
     "fastest population growth", "najszybszy wzrost liczby ludności",
     "Change in the number of residents between the end of 2021 and the end of 2025. Empty where the gmina codes changed in between.",
     "Zmiana liczby mieszkańców między końcem 2021 a końcem 2025 roku. Brak wartości, gdy w tym czasie zmieniły się kody gmin."),
    ("density", "float", "desc", "people per km²", "osób na km²", "gmina_to_powiat", 2026, "pl_gus_ludnosc", False,
     "most densely populated", "największa gęstość zaludnienia",
     "Residents at 30 June 2026 divided by the area of the powiat, the sum of its gminas.",
     "Mieszkańcy na 30 czerwca 2026 podzieleni przez powierzchnię powiatu, czyli sumę jego gmin."),
    ("commute_out", "pct", "desc", "share of working residents", "udział pracujących mieszkańców", "gmina_to_powiat", 2021, "pl_nsp_dojazdy", False,
     "most people working outside their own gmina", "najwięcej osób pracujących poza własną gminą",
     "Residents who leave their gmina for work (census 2021) as a share of working residents (December 2025). The two dates "
     "differ, so the share is approximate. In a city with powiat rights the gmina is the whole city; in a land powiat "
     "it is one of several, so those powiats rank high.",
     "Mieszkańcy wyjeżdżający do pracy poza swoją gminę (spis 2021) jako udział pracujących mieszkańców (grudzień 2025). Daty "
     "się różnią, więc udział jest przybliżony. W mieście na prawach powiatu gmina to całe miasto, a w powiecie ziemskim to "
     "jedna z kilku gmin, więc takie powiaty są wysoko."),
]
KEYS = ("id", "format", "direction", "unit", "unit_pl", "level", "year", "source", "estimated", "label", "label_pl", "note", "note_pl")
INDICATORS = [dict(zip(KEYS, d)) for d in _DEFS]
NOT_COMPARABLE = {"commute_out": "powiat_type"}
for d in INDICATORS:
    d["comparable"] = d["id"] not in NOT_COMPARABLE
    d["not_comparable_between"] = ["city_with_powiat_rights", "land_powiat"] if d["id"] in NOT_COMPARABLE else None
IDS = [d["id"] for d in INDICATORS]
DIRECTIONS = {d["id"]: d["direction"] for d in INDICATORS}


def competition_ranks(values: dict, direction: str) -> dict:
    if direction not in ("desc", "asc"):
        raise ValueError(f"direction {direction!r}")
    sign = -1 if direction == "desc" else 1
    have = sorted((v for v in values.values() if v is not None), key=lambda v: sign * v)
    first: dict = {}
    for r, v in enumerate(have, 1):
        first.setdefault(v, r)
    return {k: (None if v is None else first[v]) for k, v in values.items()}


def _per_1000(n, population):
    return None if n is None or not population else round(n * 1000 / population, 1)


def mean_share(cell_values: list[float | None], cell_powiat: list[str | None]) -> dict[str, float]:
    tot, cnt = defaultdict(float), defaultdict(int)
    for v, p in zip(cell_values, cell_powiat):
        if p is not None and v is not None:
            tot[p] += v
            cnt[p] += 1
    return {p: round(tot[p] / cnt[p] / 100, 4) for p in cnt}


def commuting_sums(praca: dict, doj: dict) -> tuple[dict, dict]:
    work: dict[str, int | None] = defaultdict(int)
    for g, rec in praca["gminas"].items():
        w = rec.get("working")
        work[g[:4]] = None if w is None or work[g[:4]] is None else work[g[:4]] + w
    out: dict[str, int] = defaultdict(int)
    for g, rec in doj["gminas"].items():
        out[g[:4]] += rec["out"]
    return dict(work), dict(out)


def city_values(c: dict, lud: dict, nsp: dict, work: dict, out: dict, farm: dict, forest: dict, built: dict) -> dict:
    pid, pop = c["id"], c["population"]
    gm = c["counties"]
    y = c["yields"]
    age = age_row([lud["gminas"][g].get("age5") for g in gm])
    area = [lud["gminas"][g].get("area_km2") for g in gm]
    edu = nsp["powiats"].get(pid) or {}
    parts = [edu.get(k) for k in ("edu_higher", "edu_secondary", "edu_vocational", "edu_lower_primary", "edu_lower_none")]
    work_total, leavers = work.get(pid), out.get(pid, 0)
    gdp = c["gdp"]
    return {
        "median_wage": c["median_income"],
        "price_m2": c["home_value"],
        "gdp_per_capita": None if gdp is None or not pop else round(gdp / pop),
        "unemployment": c["unemployment"],
        "median_age_youngest": age["median"] if age else None,
        "median_age_oldest": age["median"] if age else None,
        "higher_education": None if None in parts or not sum(parts) else round(parts[0] / sum(parts), 4),
        "workers_science": _per_1000(y["science"], pop),
        "workers_culture": _per_1000(y["culture"], pop),
        "workers_production": _per_1000(y["production"], pop),
        "workers_food": _per_1000(y["food"], pop),
        "forest_share": forest.get(pid),
        "built_up_share": built.get(pid),
        "farm_size": None if farm.get(pid) is None else round(farm[pid], 1),
        "growth": c["growth"],
        "density": None if None in area or not sum(area) else round(pop / sum(area), 1),
        "commute_out": (None if work_total is None or not work_total or leavers > work_total
                        else round(leavers / work_total, 4)),
    }


def add_indicators(cities: list[dict], values: dict[str, dict]) -> None:
    for c in cities:
        c["indicators"] = values[c["id"]]
        c["indicator_flags"] = {
            **({"gdp_per_capita": "estimated"} if c["gdp_estimated"] and c["indicators"]["gdp_per_capita"] is not None else {}),
            **({"workers_production": "lower_bound"} if c["production_lower_bound"] else {}),
        }
        c["indicator_ranks"] = {}
    for i in IDS:
        ranks = competition_ranks({c["id"]: c["indicators"][i] for c in cities}, DIRECTIONS[i])
        for c in cities:
            c["indicator_ranks"][i] = ranks[c["id"]]
