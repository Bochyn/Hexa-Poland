from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from ..core.country import WOJ
from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

REQUIRES = ["_world", "pl_clc", "pl_prg", "pl_gus_ludnosc", "pl_gus_place", "pl_dbw", "pl_nsp", "pl_nsp_dojazdy",
            "pl_gus_praca", "pl_nsp_wyznania", "pl_psp", "pl_mon_weterani"]
PRODUCES = ["lenses.json"]

GROUPS = [
    {"id": "people", "name": "People", "name_pl": "Ludzie"},
    {"id": "prosperity", "name": "Prosperity", "name_pl": "Dobrobyt"},
    {"id": "knowledge", "name": "Knowledge", "name_pl": "Wiedza"},
    {"id": "life", "name": "Daily life", "name_pl": "Życie codzienne"},
    {"id": "faith", "name": "Faith", "name_pl": "Wiara"},
    {"id": "hazards", "name": "Hazards", "name_pl": "Zagrożenia"},
    {"id": "land", "name": "Land", "name_pl": "Ziemia"},
]
STATE_ABBR = {w["fips"]: w["abbr"] for w in WOJ}


def nice(v: float, up: bool) -> float:
    if v == 0:
        return 0
    mag = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return round((math.ceil if up else math.floor)(v / mag) * mag, 10)


def percentile_domain(values: list, log: bool) -> list[float] | None:
    vals = sorted(v for v in values if v is not None and (v > 0 or not log))
    if not vals:
        return None
    lo, hi = vals[int(0.02 * (len(vals) - 1))], vals[int(0.98 * (len(vals) - 1))]
    lo, hi = nice(lo, False), nice(hi, True)
    return [lo, hi] if hi > lo else [lo, nice(vals[-1], True)]


DOMAIN_NOTE = " Colours span the 2nd–98th percentile of hexes; values beyond are drawn at the end colours."
SPREAD_NOTE = " A hex shows the mean of the gminas in it, weighted by the residents each puts in the hex."
DOMAIN_NOTE_PL = " Barwy obejmują 2.–98. percentyl pól; wartości poza nim rysuje się skrajnymi barwami."
SPREAD_NOTE_PL = " Pole pokazuje średnią gmin w nim, ważoną mieszkańcami, których każda gmina wnosi do pola."
SEX_PL = {"men": "mężczyźni", "women": "kobiety"}


def with_pl(meta: dict, pl: dict) -> dict:
    return {**meta, **{k + "_pl": v for k, v in pl.items()}}


FAITH_CATEGORIES = [
    {"id": "orthodox", "name": "Orthodox", "color": "#2f9e95",
     "description": "The Polish Orthodox Church, Old Believers and the Armenian Apostolic Church.",
     "name_pl": "Prawosławni",
     "description_pl": "Kościół Prawosławny, staroobrzędowcy i Ormiański Kościół Apostolski."},
    {"id": "lutheran", "name": "Lutheran", "color": "#4f7cc0",
     "description": "The Evangelical-Augsburg (Lutheran) Church.",
     "name_pl": "Luteranie", "description_pl": "Kościół Ewangelicko-Augsburski."},
    {"id": "greek_catholic", "name": "Greek Catholic", "color": "#e3b23c",
     "description": "Catholic churches of the Byzantine rite (Ukrainian and Slavic).",
     "name_pl": "Grekokatolicy",
     "description_pl": "Katolickie kościoły obrządku bizantyjskiego (ukraińskiego i słowiańskiego)."},
    {"id": "jehovah", "name": "Jehovah's Witnesses", "color": "#c8643b", "description": "Jehovah's Witnesses.",
     "name_pl": "Świadkowie Jehowy", "description_pl": "Świadkowie Jehowy."},
    {"id": "other_christian", "name": "Other Christian", "color": "#8a5bb5",
     "description": "Every other Christian church or declaration (Pentecostal, Baptist, Adventist, Old Catholic, "
                    "Mariavite, Reformed, Methodist, general 'Christianity' and so on); not Roman Catholics.",
     "name_pl": "Inni chrześcijanie",
     "description_pl": "Każdy inny kościół lub deklaracja chrześcijańska (zielonoświątkowcy, baptyści, adwentyści, "
                       "Stary Kościół Katolicki, mariawici, reformowani, metodyści, ogólna deklaracja „chrześcijaństwo” "
                       "i tym podobne); bez katolików rzymskich."},
    {"id": "other", "name": "Other faiths", "color": "#9a9aa8",
     "description": "Islam, Buddhism, Judaism, Hinduism, neopagan and individual beliefs, and unclassified answers.",
     "name_pl": "Inne wyznania",
     "description_pl": "Islam, buddyzm, judaizm, hinduizm, neopogaństwo i wyznania indywidualne oraz odpowiedzi "
                       "niesklasyfikowane."},
    {"id": "none", "name": "No minority", "color": "#3a3a46",
     "description": "No religious minority reaches 1% of residents.",
     "name_pl": "Brak mniejszości", "description_pl": "Żadna mniejsza religia nie osiąga 1% mieszkańców."},
]
FAITH_IDS = [c["id"] for c in FAITH_CATEGORIES]
OTHER_FAITH_STEMS = (
    "budd", "muzu", "islam", "jud", "żydow", "mojżesz", "starozakon", "karaim", "hindu", "kryszn", "pogańsk", "rodzim",
    "słońca", "słowiańsk", "jedi", "pastafar", "satan", "deizm", "teizm", "wicca", "baha", "tao", "ezoteryc", "własne",
    "niesklasyfik", "ajapa", "ligmincha", "śardza", "dzogcz", "khordong", "bencien", "gurudwara", "rosicrucianum",
    "ahmadiyya", "ahl", "kanzeon", "czan", "karma", "wietnamsk", "bhavan",
)
OTHER_FAITH_WORDS = ("zen",)
TRADITION_MIN_SHARE = 0.01


def classify_denomination(name: str) -> str:
    n = name.lower()
    if "prawosławn" in n or "staroobrzęd" in n or "ormiański kościół apostolski" in n:
        return "orthodox"
    if "ewangelicko-augsburski" in n:
        return "lutheran"
    if "bizantyjsk" in n:
        return "greek_catholic"
    if "jehowy" in n:
        return "jehovah"
    words = re.findall(r"\w+", n)
    if any(w.startswith(OTHER_FAITH_STEMS) or w in OTHER_FAITH_WORDS for w in words):
        return "other"
    return "other_christian"


def adherents_by_category(rec: dict | None) -> dict[str, int]:
    out: Counter = Counter()
    for name, n in ((rec or {}).get("denominations") or {}).items():
        if n:
            out[classify_denomination(name)] += n
    return dict(out)


def gmina_tradition(rec: dict | None) -> str | None:
    if not rec or not rec.get("population") or not rec.get("answered"):
        return None
    adh = adherents_by_category(rec)
    if adh:
        best = max(FAITH_IDS, key=lambda c: adh.get(c, 0))
        if adh[best] >= TRADITION_MIN_SHARE * rec["population"]:
            return best
    return "none"


def index_6(d: dict) -> dict:
    out, dup = {}, set()
    for code, v in d.items():
        k = code[:6]
        if k in out:
            dup.add(k)
        out[k] = v
    return {k: v for k, v in out.items() if k not in dup}


class Gminas:
    def __init__(self, d: dict):
        self.d, self.d6 = d, index_6(d)

    def get(self, geoid: str):
        return self.d.get(geoid) if geoid in self.d else self.d6.get(geoid[:6])


def amenities_by_podregion(life: dict) -> tuple[dict, dict]:
    full = {p: v for p, v in life.items() if v.get("men") is not None and v.get("women") is not None}
    stats = {}
    for sex in ("men", "women"):
        vals = [v[sex] for v in full.values()]
        mean = sum(vals) / len(vals)
        stats[sex] = (mean, math.sqrt(sum((x - mean) ** 2 for x in vals) / len(vals)))
    idx = {p: 100 + 10 * sum((v[s] - stats[s][0]) / stats[s][1] for s in stats) / len(stats) for p, v in full.items()}
    return idx, stats


def per_1000(count, residents) -> float | None:
    if count is None or not residents:
        return None
    return round(count / residents * 1000, 1)


def spread(weights, cvals: list, digits: int) -> list:
    out = [None] * len(weights)
    for i, parts in enumerate(weights):
        vals = [(cvals[k], p) for k, p in parts if cvals[k] is not None]
        wsum = sum(p for _, p in vals)
        if wsum:
            out[i] = round(sum(v * p for v, p in vals) / wsum, digits)
    return out


def ratio(num, den, cap: float | None = 1.0) -> float | None:
    if num is None or not den:
        return None
    v = num / den
    return None if cap is not None and v > cap else round(v, 4)


def centroid_lonlat(rings) -> tuple[float, float]:
    sx = sy = sa = 0.0
    for ring in rings:
        a = cx = cy = 0.0
        for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
            cr = x0 * y1 - x1 * y0
            a += cr
            cx += (x0 + x1) * cr
            cy += (y0 + y1) * cr
        if a:
            w = abs(a)
            sx, sy, sa = sx + cx / (3 * a) * w, sy + cy / (3 * a) * w, sa + w
    if not sa:
        pts = [p for ring in rings for p in ring]
        return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    return sx / sa, sy / sa


def nearest_land(grid: HexGrid, owner: list[int], cell: int, x: float, y: float, state: int, max_rings: int = 8) -> int:
    seen, frontier, best, found = {cell}, [cell], None, None
    for ring in range(max_rings + 1):
        if found is not None and ring > found + 1:
            break
        for c in frontier:
            if owner[c] >= 0:
                found = ring if found is None else found
                cx, cy = grid.center(*grid.col_row(c))
                score = (owner[c] != state, math.hypot(cx - x, cy - y))
                if best is None or score < best[0]:
                    best = (score, c)
        nxt = []
        for c in frontier:
            for n in grid.neighbours(c):
                if n not in seen:
                    seen.add(n)
                    nxt.append(n)
        frontier = nxt
    return best[1] if best else -1


LAND_KEYS = ("forest", "crop", "pasture", "developed")
WEATHER = ("Silne wiatry", "Opady deszczu", "Opady śniegu", "Przybory wód")
PSP_YEARS = ("2024", "2025")


def county_table() -> dict:
    world = load_interim("_world")
    prg = {c["geoid"]: c for c in load_interim("pl_prg")["counties"]}
    geoids = world["counties"]
    n = len(geoids)
    lud = Gminas(load_interim("pl_gus_ludnosc")["gminas"])
    place = Gminas({g["gmina"]: g for g in load_interim("pl_gus_place")["gminas"]})
    dbw = load_interim("pl_dbw")
    nsp = load_interim("pl_nsp")
    nsp_g = Gminas(nsp["gminas"])
    flows = Gminas(load_interim("pl_nsp_dojazdy")["gminas"])
    praca = load_interim("pl_gus_praca")
    work = Gminas(praca["gminas"])
    wyz = Gminas(load_interim("pl_nsp_wyznania")["gminas"])
    psp = Gminas(load_interim("pl_psp")["gminas"])
    age = Gminas(dbw["median_age"]["gmina"])
    vets = {p["teryt"]: p["total"] for p in load_interim("pl_mon_weterani")["powiaty"]}

    powiat_of = [world["powiaty"][i] for i in world["county_powiat"]]
    pop = []
    for g in geoids:
        rec = lud.get(g)
        pop.append(rec["population"] if rec else None)
    powiat_pop: Counter = Counter()
    for p, v in zip(powiat_of, pop):
        powiat_pop[p] += v or 0

    life = {code: {"men": (v.get("men") or {}).get("0"), "women": (v.get("women") or {}).get("0")}
            for code, v in dbw["life_expectancy"]["podregion"].items()}
    amen_idx, amen_stats = amenities_by_podregion(life)
    podregion_of = {p: pr["code"] for pr in dbw["podregions"] for p in pr["powiats"]}

    dpop = (dbw.get("population") or {}).get("powiat") or {}
    price, soc = dbw["price_m2"]["powiat"], dbw["social_assistance"]["powiat"]
    unemp = praca["unemployment"]

    cols = {k: [None] * n for k in (
        "name", "state", "powiat", "city", "type", "population", "land_km2", "density", "income", "home_value", "poverty",
        "median_age", "foreign_born", "bachelors", "sewerage", "commute", "homeownership", "unemployment", "faith",
        "faith_tradition", "amenities", "disasters", "veterans")}
    adherents: list[dict | None] = [None] * n
    for k, g in enumerate(geoids):
        c = prg[g]
        p4 = powiat_of[k]
        cols["name"][k], cols["state"][k], cols["powiat"][k], cols["city"][k], cols["type"][k] = (
            c["name"], STATE_ABBR[g[:2]], p4, p4, c["type"])
        rec = lud.get(g)
        if rec:
            cols["population"][k] = rec["population"]
            area = rec.get("area_km2")
            cols["land_km2"][k] = round(area, 1) if area else None
            cols["density"][k] = round(rec["population"] / area, 1) if area else None
        w = place.get(g)
        cols["income"][k] = round(w["median_wage"]) if w and w.get("median_wage") else None
        cols["home_value"][k] = (price.get(p4) or {}).get("all")
        cols["poverty"][k] = per_1000((soc.get(p4) or {}).get("all"), (dpop.get(p4) or {}).get("2025"))
        a = age.get(g)
        cols["median_age"][k] = a.get("all") if a else None
        r = nsp_g.get(g) or {}
        cols["foreign_born"][k] = ratio(r.get("foreign_born"), r.get("population"))
        cols["bachelors"][k] = ratio(r.get("higher_education"), r.get("higher_education_base"))
        cols["homeownership"][k] = ratio(r.get("dwellings_natural"), r.get("dwellings_total"))
        f, wk = flows.get(g), work.get(g)
        cols["commute"][k] = ratio(f.get("out") if f else None, wk.get("working") if wk else None)
        u = unemp.get(p4)
        cols["unemployment"][k] = round(u["rate_pct"] / 100, 4) if u and u.get("rate_pct") is not None else None
        y = wyz.get(g)
        if y and y.get("population") and y.get("roman_catholic") is not None:
            cols["faith"][k] = min(round(y["roman_catholic"] / y["population"] * 100, 1), 100.0)
        cols["faith_tradition"][k] = gmina_tradition(y)
        if cols["faith_tradition"][k] is not None:
            adherents[k] = adherents_by_category(y)
        cols["amenities"][k] = round(amen_idx[podregion_of[p4]], 1) if podregion_of.get(p4) in amen_idx else None
        s = psp.get(g) or {}
        counts = [sum((s.get(yr) or {}).get(cat) or 0 for cat in WEATHER) if s.get(yr) else None for yr in PSP_YEARS]
        cols["disasters"][k] = per_1000(None if None in counts else sum(counts), pop[k])
        cols["veterans"][k] = per_1000(vets.get(p4), powiat_pop[p4])

    grid, owner = HexGrid(**world["grid"]), world["owner"]
    proj = MapProjection(**world["projection"])
    pct, cover, samples = world["pct"], world["cover"], world["county_samples"]
    land_sum = [Counter() for _ in geoids]
    hits: Counter = Counter()
    for cell, s in enumerate(samples):
        if owner[cell] < 0 or not s:
            continue
        for k in s:
            if k >= 0:
                hits[k] += 1
                if cover[cell]:
                    for key in LAND_KEYS:
                        land_sum[k][key] += pct[key][cell]
    land_n: Counter = Counter()
    for cell, s in enumerate(samples):
        if owner[cell] >= 0 and cover[cell]:
            for k in s:
                if k >= 0:
                    land_n[k] += 1
    for key in LAND_KEYS:
        cols[key] = [round(land_sum[k][key] / land_n[k] / 100, 4) if land_n[k] else None for k in range(n)]
    state_idx = {fips: i for i, fips in enumerate(world["states"])}
    cell_of = []
    for k, g in enumerate(geoids):
        lon, lat = centroid_lonlat(prg[g]["rings"])
        x, y = proj(lon, lat)
        c = nearest_land(grid, owner, max(grid.cell_at(x, y), 0), x, y, state_idx.get(g[:2], -9))
        cell_of.append(c if c >= 0 else None)
    cols["cell"] = cell_of
    sew_name, sew_year, cols["sewerage"] = sewerage_column(geoids, {"pl_nsp": nsp})

    return {
        "world": world, "geoids": geoids, "cols": cols, "pop": pop, "adherents": adherents, "hits": hits,
        "national_population": load_interim("pl_gus_ludnosc")["national"]["population"],
        "amenities_stats": amen_stats, "amenities_podregions": len(amen_idx),
        "sewerage": {"source": sew_name, "year": sew_year} if sew_name else None,
        "flags": {
            "bachelors_estimated": bool(nsp.get("higher_education_base_estimated", False)),
            "has_bachelors": any(v is not None for v in cols["bachelors"]),
            "has_homeownership": any(v is not None for v in cols["homeownership"]),
            "has_sewerage": sew_name is not None,
        },
    }


SEWERAGE_MAX = 1.05


def sewerage_column(geoids: list[str], sources: dict[str, dict]) -> tuple[str | None, int | None, list]:
    recs = (sources.get("pl_nsp") or {}).get("gminas") or {}
    if not any(r.get("sewerage") is not None for r in recs.values()):
        return None, None, [None] * len(geoids)
    g = Gminas(recs)
    vals = []
    for geoid in geoids:
        v = (g.get(geoid) or {}).get("sewerage")
        vals.append(None if v is None or v > SEWERAGE_MAX else round(min(v, 1.0), 4))
    years = Counter(r.get("sewerage_year") for r in recs.values() if r.get("sewerage") is not None)
    return "pl_nsp", years.most_common(1)[0][0], vals


def hex_weights(t: dict) -> tuple[list, list]:
    world, pop, hits = t["world"], t["pop"], t["hits"]
    owner, samples = world["owner"], world["county_samples"]
    weights: list[list[tuple[int, float]]] = [[] for _ in owner]
    for i, s in enumerate(samples):
        if owner[i] >= 0 and s:
            weights[i] = [(k, pop[k] * h / hits[k]) for k, h in Counter(x for x in s if x >= 0).items() if pop[k]]
    for k, c in enumerate(t["cols"]["cell"]):
        if pop[k] and not hits[k] and c is not None:
            weights[c].append((k, pop[k]))
    return weights, [sum(p for _, p in w) or None for w in weights]


RAMPS = {
    "density": ["#1b1035", "#4b2377", "#9a3b8a", "#e0645e", "#f9b24a", "#fff3a8"],
    "income": ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"],
    "home": ["#0b2a2e", "#165a5c", "#2f8f83", "#7cc29a", "#d4ecb0", "#ffffe0"],
    "poverty": ["#03051a", "#4c1d4b", "#a11a5b", "#e83f3f", "#f69c73", "#faebdd"],
    "age": ["#00224e", "#35456c", "#666970", "#948e77", "#c8b866", "#fee838"],
    "foreign_born": ["#0b0405", "#382a54", "#395d9c", "#3497a9", "#60ceac", "#def5e5"],
    "bachelors": ["#08203e", "#0f4c81", "#2a7fc1", "#5fa8e0", "#a6d1f2", "#eaf5ff"],
    "commute": ["#2b0b1e", "#5e1742", "#93275f", "#c84f7c", "#ea8fa8", "#fbd9e1"],
    "homeownership": ["#1c1a05", "#45410f", "#76701d", "#a8a033", "#d4ce62", "#f8f6c4"],
    "unemployment": ["#1a0505", "#4a0f0f", "#80201a", "#b8452b", "#e07b54", "#f9c9a8"],
    "faith": ["#1a1033", "#3d2466", "#6b3d8f", "#a5649c", "#d99a8f", "#f7dca0"],
    "amenities": ["#3b0a1e", "#7a1f3d", "#b9534f", "#e3a35c", "#c9d97a", "#7ecf8e"],
    "disasters": ["#14161f", "#2e2a4a", "#5b3466", "#93405f", "#cf6a4a", "#f4b860"],
    "veterans": ["#0d1a12", "#1f3d2a", "#3b6340", "#6b8a4e", "#a9b46a", "#ece2a6"],
    "sewerage": ["#1d1b2e", "#2d3d6b", "#3b6fa0", "#5aa6b8", "#9ad6c9", "#e6f7ef"],
}

COUNTY_LENSES = {
    "density": {
        "column": "density", "group": "people", "name": "Population", "icon": "l-people", "emoji": "👥",
        "unit": "people / km²", "format": "int", "scale": "log", "higher_is": "neutral", "digits": 2,
        "source": "pl_gus_ludnosc", "year": 2026, "level": "gmina",
        "note": "Residents on 30 June 2026 per km² of land in the hex.",
        "description": "Residents per km². Each gmina's population (GUS, 30 June 2026) is spread over its hexes in "
        "proportion to the share of its sample points in each; a hex's density is its residents over the land area "
        "of the hex. The gmina table gives population ÷ gmina area (GUS Tabl. 19).",
    },
    "income": {
        "column": "income", "group": "prosperity", "name": "Income", "icon": "l-income", "emoji": "💵",
        "unit": "median gross monthly wage, PLN", "format": "pln", "scale": "linear", "higher_is": "good", "digits": 0,
        "source": "pl_gus_place", "year": 2026, "level": "gmina",
        "note": "Wages of employees only, not self-employed or farmers; a person's wage, not household income.",
        "description": "Median gross monthly wage of employees by place of residence, May 2026 (GUS Rozkład wynagrodzeń, "
        "Tabl. 13.B, from ZUS records), per gmina.",
    },
    "home": {
        "column": "home_value", "group": "prosperity", "name": "Home price", "icon": "l-home", "emoji": "🏠",
        "unit": "median price per m², PLN", "format": "pln", "scale": "log", "higher_is": "neutral", "digits": 0,
        "source": "pl_dbw", "year": 2025, "level": "powiat",
        "note": "Powiat data; price per m² of flats sold, not a house value.",
        "description": "Median price per m² of flats sold in 2025, all markets (GUS DBW 307), assigned to every gmina of "
        "the powiat. No data where DBW has no transactions.",
    },
    "poverty": {
        "column": "poverty", "group": "prosperity", "name": "Social assistance", "icon": "l-poverty", "emoji": "🥣",
        "unit": "people per 1,000 residents", "format": "float", "scale": "linear", "higher_is": "bad", "digits": 1,
        "source": "pl_dbw", "year": 2025, "level": "powiat",
        "note": "Powiat data; a benefit count, not an income measure.",
        "description": "People in households receiving social assistance in 2025 (GUS DBW 503, all) per 1 000 residents "
        "(powiat population, 31 December 2025, GUS DBW 581), assigned to every gmina of the powiat.",
    },
    "age": {
        "column": "median_age", "group": "people", "name": "Median age", "icon": "l-age", "emoji": "🎂",
        "unit": "years", "format": "years", "scale": "linear", "higher_is": "neutral", "digits": 1,
        "source": "pl_dbw", "year": 2025, "level": "gmina",
        "note": "A hex mixing gminas shows the weighted mean of their medians, an approximation of the true median.",
        "description": "Median age of residents, 2025, both sexes (GUS DBW 7), per gmina.",
    },
    "foreign_born": {
        "column": "foreign_born", "group": "people", "name": "Born abroad", "icon": "l-foreign-born", "emoji": "🌍",
        "unit": "share of residents born outside Poland", "format": "pct", "scale": "linear", "higher_is": "neutral",
        "digits": 4, "source": "pl_nsp", "year": 2021, "level": "gmina",
        "note": "Census 2021 (31 March 2021); Ukrainians who arrived after 2021 are not in it.",
        "description": "Residents born abroad ÷ residents (NSP 2021, BDL P4299), per gmina. Gmina codes are those of "
        "March 2021, joined on the first six TERYT digits.",
    },
    "bachelors": {
        "column": "bachelors", "group": "knowledge", "name": "Degrees", "icon": "l-degrees", "emoji": "🎓",
        "unit": "share with higher education", "format": "pct", "scale": "linear", "higher_is": "good", "digits": 4,
        "source": "pl_nsp", "year": 2021, "level": "gmina",
        "note": "Census 2021; people 13+, not 25+.",
        "description": "Residents with higher education ÷ residents aged 13 and over (NSP 2021, BDL P4318).",
    },
    "commute": {
        "column": "commute", "group": "life", "name": "Out-commuters", "icon": "l-commute", "emoji": "🚗",
        "unit": "share of working residents working outside their gmina", "format": "pct", "scale": "linear",
        "higher_is": "neutral", "digits": 4, "source": "pl_nsp_dojazdy", "year": 2021, "level": "gmina",
        "note": "The census records neither time nor mode. Commuters are from 2021, "
        "working residents from December 2025.",
        "description": "Residents who work outside their own gmina (NSP 2021 commuting matrix, 'Wyjeżdżający', flows of "
        "under 3 people included) ÷ working residents of the gmina (GUS Tabl. 29, 31 December 2025). "
        "No data where the ratio would exceed 1 or a gmina is absent from either file.",
    },
    "homeownership": {
        "column": "homeownership", "group": "life", "name": "Owned dwellings", "icon": "l-homeownership", "emoji": "🔑",
        "unit": "share of dwellings owned by natural persons", "format": "pct", "scale": "linear",
        "higher_is": "neutral", "digits": 4, "source": "pl_nsp", "year": 2021, "level": "gmina",
        "note": "Census 2021; ownership type of the dwelling, not whether the owner lives in it.",
        "description": "Dwellings owned by natural persons ÷ all dwellings counted in the same table (NSP 2021, BDL "
        "P4388), per gmina.",
    },
    "unemployment": {
        "column": "unemployment", "group": "prosperity", "name": "Unemployment", "icon": "l-unemployment", "emoji": "🩺",
        "unit": "registered unemployment rate", "format": "pct", "scale": "linear", "higher_is": "bad", "digits": 4,
        "source": "pl_gus_praca", "year": 2026, "level": "powiat",
        "note": "Powiat data; registered unemployment (end of October 2026), not the labour-force survey rate.",
        "description": "Registered unemployment rate at the end of October 2026 (GUS), assigned to every gmina of the powiat.",
    },
    "faith": {
        "column": "faith", "group": "faith", "name": "Roman Catholics", "icon": "l-faith", "emoji": "🕍",
        "unit": "Roman Catholics per 100 residents", "format": "float", "scale": "linear", "higher_is": "neutral",
        "digits": 1, "domain": [0, 100], "source": "pl_nsp_wyznania", "year": 2021, "level": "gmina",
        "note": "20.6% of residents did not answer the question about religion; they are in the denominator.",
        "description": "Members of the Roman Catholic Church (rite: Latin) per 100 residents (NSP 2021, Tabl. 7), "
        "whether or not the resident answered the question.",
    },
    "amenities": {
        "column": "amenities", "group": "life", "name": "Life expectancy", "icon": "l-amenities", "emoji": "🎭",
        "unit": "index (100 = average podregion)", "format": "float", "scale": "linear", "higher_is": "good",
        "digits": 1, "source": "pl_dbw", "year": 2024, "level": "podregion",
        "note": "Podregion data; life expectancy only (deaths by cause are not included), not a "
        "survey of happiness.",
        "description": "Life expectancy index = 100 + 10 × the mean z-score of life expectancy at birth of men and of women "
        "in 2024 (GUS DBW 961), z-scores against the mean and standard deviation of all {n} podregions (unweighted): "
        "{recipe}. 110 means one standard deviation above average for both sexes. Every gmina carries the index of "
        "its podregion. Deaths by cause are not included; the index uses life expectancy only.",
    },
    "disasters": {
        "column": "disasters", "group": "hazards", "name": "Weather callouts", "icon": "l-disasters", "emoji": "🌪️",
        "unit": "callouts per 1,000 residents, 2024 + 2025", "format": "float", "scale": "linear",
        "higher_is": "bad", "digits": 1, "source": "pl_psp", "year": "2024-2025", "level": "gmina",
        "note": "Callouts of the fire service, not damage. No data "
        "where a gmina is missing from either year.",
        "description": "Fire-service (KG PSP) interventions for strong wind, rain, snow and rising water in 2024 and "
        "2025 together, per 1 000 residents (GUS population, 30 June 2026). City districts are summed into their "
        "city; a gmina missing from a year's file has no data, a true zero stays 0.",
    },
    "veterans": {
        "column": "veterans", "group": "people", "name": "Veterans", "icon": "l-veterans", "emoji": "🎖️",
        "unit": "veterans per 1,000 residents", "format": "float", "scale": "linear", "higher_is": "neutral",
        "digits": 1, "source": "pl_mon_weterani", "year": 2026, "level": "powiat",
        "note": "Powiat data (30 September 2026); includes wounded veterans.",
        "description": "Veterans and wounded veterans (MON, 30 September 2026) per 1 000 residents of the powiat "
        "(sum of its gminas, GUS 30 June 2026), assigned to every gmina of the powiat.",
    },
}

COUNTY_LENSES["sewerage"] = {
    "column": "sewerage", "group": "life", "name": "Sewerage", "icon": "l-sewerage", "emoji": "🚰",
    "unit": "share of residents on sewerage", "format": "pct", "scale": "linear", "higher_is": "good", "digits": 4,
    "source": None, "year": None, "level": "gmina",
    "note": "Share computed against the 2026 population, so a 2024 network count can read high; capped at 1, no data above 1.05.",
    "description": "Residents on the public sewerage network (BDL variable 9153, 2024) ÷ residents on 30 June 2026 (GUS), "
    "per gmina. Values above 1.05 have no data; values between 1 and 1.05 are capped at 1.",
}

LENS_PL = {
    "density": {
        "name": "Ludność", "unit": "osób / km²", "note": "Mieszkańcy na 30 czerwca 2026 na km² lądu w polu.",
        "description": "Mieszkańcy na km² lądu. Ludność gminy (GUS, 30 czerwca 2026) rozkładamy na jej pola proporcjonalnie "
        "do próbek punktowych w każdym z nich; gęstość pola to mieszkańcy podzieleni przez powierzchnię lądu pola. "
        "Kolumna powiatu to ludność podzielona przez powierzchnię gminy (GUS, tabl. 19).",
    },
    "income": {
        "name": "Zarobki", "unit": "mediana wynagrodzenia brutto, zł",
        "note": "Tylko pracownicy najemni, bez samozatrudnionych i rolników; to płaca osoby, nie dochód gospodarstwa.",
        "description": "Mediana miesięcznego wynagrodzenia brutto pracowników według miejsca zamieszkania, maj 2026 (GUS, "
        "rozkład wynagrodzeń, tabl. 13.B, z rejestrów ZUS), dla gminy.",
    },
    "home": {
        "name": "Ceny mieszkań", "unit": "mediana ceny za m², zł",
        "note": "Dane powiatowe; cena za m² sprzedanych mieszkań, nie wartość domu.",
        "description": "Mediana ceny za m² mieszkań sprzedanych w 2025 r., wszystkie rynki (GUS DBW 307), przypisana każdej "
        "gminie powiatu. Brak wartości, gdy nie było transakcji.",
    },
    "poverty": {
        "name": "Pomoc społeczna", "unit": "os. na 1 000 mieszkańców",
        "note": "Dane powiatowe; liczba świadczeniobiorców, nie miara dochodu.",
        "description": "Osoby w gospodarstwach korzystających z pomocy społecznej w 2025 r. (GUS DBW 503, ogółem) na 1 000 "
        "mieszkańców powiatu (GUS DBW 581, stan na 31 grudnia 2025), przypisane każdej gminie powiatu.",
    },
    "age": {
        "name": "Wiek", "unit": "lat",
        "note": "Pole łączące kilka gmin pokazuje ważoną średnią ich median, czyli przybliżenie mediany.",
        "description": "Mediana wieku mieszkańców w 2025 r., obie płcie (GUS DBW 7), dla gminy.",
    },
    "foreign_born": {
        "name": "Urodzeni za granicą", "unit": "udział mieszkańców urodzonych poza Polską",
        "note": "NSP 2021 (stan na 31 marca 2021); nie obejmuje Ukraińców, którzy przybyli po 2021 r.",
        "description": "Mieszkańcy urodzeni za granicą podzieleni przez mieszkańców gminy (NSP 2021, BDL P4299), dla gminy. "
        "Kody gmin z marca 2021 r., łączone po pierwszych sześciu cyfrach TERYT.",
    },
    "bachelors": {
        "name": "Wyższe wykształcenie", "unit": "udział z wyższym wykształceniem",
        "note": "NSP 2021; osoby w wieku 13 lat i więcej, nie 25+.",
        "description": "Mieszkańcy z wyższym wykształceniem podzieleni przez mieszkańców w wieku 13 lat i więcej "
        "(NSP 2021, BDL P4318).",
    },
    "commute": {
        "name": "Dojazdy do pracy", "unit": "udział pracujących mieszkańców, którzy pracują poza gminą",
        "note": "Spis nie podaje czasu ani środka dojazdu. Dojeżdżający pochodzą z 2021 r., pracujący z grudnia 2025 r.",
        "description": "Mieszkańcy pracujący poza własną gminą (macierz dojazdów NSP 2021, „wyjeżdżający”, z przepływami "
        "poniżej 3 osób) podzieleni przez pracujących mieszkańców gminy (GUS, tabl. 29, stan na 31 grudnia 2025). "
        "Brak wartości, gdy iloraz przekracza 1 albo gminy nie ma w jednym z plików.",
    },
    "homeownership": {
        "name": "Mieszkania we własności", "unit": "udział mieszkań będących własnością osób fizycznych",
        "note": "Spis 2021; rodzaj własności mieszkania, nie to, czy właściciel w nim mieszka.",
        "description": "Mieszkania będące własnością osób fizycznych podzielone przez wszystkie mieszkania ujęte w tej "
        "samej tabeli (NSP 2021, BDL P4388), dla gminy.",
    },
    "unemployment": {
        "name": "Bezrobocie", "unit": "stopa bezrobocia rejestrowanego",
        "note": "Dane powiatowe; bezrobocie rejestrowane (koniec października 2026), nie stopa z badania aktywności ekonomicznej.",
        "description": "Stopa bezrobocia rejestrowanego na koniec października 2026 (GUS), przypisana każdej gminie powiatu.",
    },
    "faith": {
        "name": "Katolicy", "unit": "katolików na 100 mieszkańców",
        "note": "20,6% mieszkańców nie odpowiedziało na pytanie o religię; są w mianowniku.",
        "description": "Członkowie Kościoła rzymskokatolickiego (obrządek łaciński) na 100 mieszkańców gminy (NSP 2021, "
        "tabl. 7), także gdy mieszkaniec nie odpowiedział na pytanie.",
    },
    "faith_tradition": {
        "name": "Największa mniejszość", "unit": "największa mniejszość wyznaniowa powyżej 1% mieszkańców",
        "note": "Kategorie nie obejmują katolików, więc pokazana jest największa mniejszość. „Brak mniejszości” znaczy, że żadna nie osiąga 1% mieszkańców. NSP 2021.",
        "description": "Mniejszość wyznaniowa z największą liczbą wyznawców, gdy ma co najmniej 1% mieszkańców (NSP 2021, "
        "tabl. 7). Wyznawcy każdej kategorii są sumowani po gminach w polu, proporcjonalnie do mieszkańców, których "
        "każda gmina wnosi do pola. Nazwy wyznań grupujemy tak: prawosławni (Prawosławny, staroobrzędowcy, Ormiański "
        "Kościół Apostolski), luteranie (Ewangelicko-Augsburski), grekokatolicy (obrządek bizantyjski), Świadkowie "
        "Jehowy; pozostałe nazwy są niechrześcijańskie (muzułmańskie, buddyjskie, żydowskie, hinduistyczne, "
        "neopogańskie, indywidualne, niesklasyfikowane), gdy zawierają słowo kluczowe tej religii, a w pozostałych "
        "przypadkach należą do innych chrześcijan.",
    },
    "amenities": {
        "name": "Długość życia", "unit": "pkt (100 = przeciętny podregion)",
        "note": "Dane podregionalne; wskaźnik oparty tylko na długości życia (zgony według przyczyn nie są w nim), nie "
        "badanie szczęścia.",
        "description": "Wskaźnik = 100 + 10 × średni wynik standaryzowany oczekiwanej długości życia przy urodzeniu "
        "mężczyzn i kobiet w 2024 r. (GUS DBW 961). Wyniki standaryzuje się względem średniej i odchylenia "
        "standardowego wszystkich {n} podregionów (bez wag): {recipe}. 110 oznacza jedno odchylenie standardowe powyżej "
        "średniej dla obu płci. Każda gmina ma wskaźnik swojego podregionu. Zgony według przyczyn nie są w indeksie; "
        "wskaźnik opiera się wyłącznie na długości życia.",
    },
    "disasters": {
        "name": "Interwencje pogodowe", "unit": "na 1 000 mieszkańców, 2024–2025",
        "note": "To liczba interwencji, nie szkody. Brak wartości, gdy gminy nie ma w danych któregoś roku.",
        "description": "Interwencje straży pożarnej (KG PSP) przy silnym wietrze, deszczu, śniegu i podtopieniach w latach "
        "2024 i 2025 razem, na 1 000 mieszkańców (GUS, stan na 30 czerwca 2026). Dzielnice miast są zsumowane w swoim "
        "mieście; gmina nieobecna w pliku danego roku nie ma danych, prawdziwe zero pozostaje 0.",
    },
    "veterans": {
        "name": "Weterani", "unit": "na 1 000 mieszkańców",
        "note": "Dane powiatowe (30 września 2026); łącznie z weteranami poszkodowanymi.",
        "description": "Weterani i weterani poszkodowani (MON, 30 września 2026) na 1 000 mieszkańców powiatu (suma jego "
        "gmin, GUS, 30 czerwca 2026), przypisani każdej gminie powiatu.",
    },
    "sewerage": {
        "name": "Kanalizacja", "unit": "udział mieszkańców korzystających z kanalizacji",
        "note": "Udział liczony względem ludności z 2026 r., więc wynik z 2024 r. może wyjść zawyżony; ograniczony do 1, "
        "brak wartości powyżej 1,05.",
        "description": "Mieszkańcy podłączeni do publicznej sieci kanalizacyjnej (BDL, zmienna 9153, 2024) ÷ mieszkańcy "
        "z 30 czerwca 2026 (GUS), dla gminy. Wartości powyżej 1,05 są puste; od 1 do 1,05 ograniczamy do 1.",
    },
}

DEFERRED_REASONS = {
    "sewerage": (
        "Not yet loaded from GUS BDL; DBW publishes this variable only for voivodeships.",
        "Jeszcze nie pobrane z BDL GUS; DBW publikuje tę zmienną tylko dla województw.",
    ),
    "homeownership": (
        "BDL variables 1723641 and 1723638 (dwellings by owner) are not loaded.",
        "Zmienne BDL 1723641 i 1723638 (mieszkania według właściciela) nie są pobrane.",
    ),
    "bachelors": (
        "BDL variable 1719969 (higher education) is not loaded.",
        "Zmienna BDL 1719969 (wykształcenie wyższe) nie jest pobrana.",
    ),
}
BACHELORS_ESTIMATED = {
    "note": "Census 2021; share of ALL residents, not of people 13+ (the 13+ base is not in this source), so it reads low.",
    "note_pl": "NSP 2021; udział wśród wszystkich mieszkańców, nie osób w wieku 13+ (tej bazy nie ma w źródle), więc wynik jest niższy.",
    "description": "Residents with higher education ÷ all residents of the gmina (NSP 2021, BDL P4318 variable 1719969). The "
    "base is the whole population, not people aged 13 and over, so the share is lower than GUS's own.",
    "description_pl": "Mieszkańcy z wyższym wykształceniem podzieleni przez wszystkich mieszkańców gminy (NSP 2021, BDL P4318, "
    "zmienna 1719969). Baza to cała ludność, nie osoby w wieku 13 lat i więcej, więc udział jest niższy niż w danych GUS.",
}

LAND_LENSES = {
    "forest": (
        ["forest"],
        {
            "name": "Forest", "icon": "l-forest", "emoji": "🌲",
            "ramp": ["#0b1f0f", "#14401c", "#1f6b2b", "#3a9443", "#7fc07a", "#d5efcd"],
            "description": "Share of the hex's land covered by broad-leaved, coniferous or mixed forest (CORINE 311-313).",
        },
    ),
    "farmland": (
        ["crop", "pasture"],
        {
            "name": "Farmland", "icon": "l-farmland", "emoji": "🚜",
            "ramp": ["#141d05", "#2f4510", "#557019", "#84a02a", "#b8cf55", "#eef7b8"],
            "description": "Share of the hex's land in arable land, orchards, complex cultivation and pasture (CORINE 211, 222, 231, 242, 243).",
        },
    ),
    "developed": (
        ["developed"],
        {
            "name": "Built-up", "icon": "l-developed", "emoji": "🏙️",
            "ramp": ["#121218", "#2c2c3c", "#4b4b66", "#727294", "#a3a3c2", "#e2e2f0"],
            "description": "Share of the hex's land that is built up: urban fabric, industry, roads, ports, airports and dumps "
            "(CORINE 111, 112, 121-124, 133); urban green and sports areas are not counted.",
        },
    ),
}
LAND_NOTE = "CORINE 2018 land cover mapped per hex; no data on hexes with no land-cover samples."
LAND_NOTE_PL = "CORINE 2018, pokrycie terenu liczone dla każdego pola; brak wartości tam, gdzie nie ma próbek pokrycia."
LAND_UNIT_PL = "udział powierzchni"
LAND_PL = {
    "forest": {"name": "Lasy", "description": "Jaką część lądu w polu zajmują lasy liściaste, iglaste i mieszane (CORINE 311–313)."},
    "farmland": {"name": "Pola uprawne", "description": "Jaką część lądu w polu zajmują grunty orne, sady, uprawy złożone i pastwiska (CORINE 211, 222, 231, 242, 243)."},
    "developed": {"name": "Zabudowa", "description": "Jaką część lądu w polu zajmuje zabudowa: miejska, przemysłowa, drogi, porty, lotniska i składowiska (CORINE 111, 112, 121–124, 133). Zieleń miejska i tereny sportowe nie wchodzą."},
}


def lens_meta(lid: str, t: dict) -> dict:
    meta = with_pl(COUNTY_LENSES[lid], LENS_PL[lid])
    if lid == "sewerage" and t["sewerage"]:
        meta["source"], meta["year"] = t["sewerage"]["source"], t["sewerage"]["year"]
    if lid == "amenities":
        stats = t["amenities_stats"]
        recipe = "; ".join(f"{s} {m:.1f} ± {sd:.2f} years" for s, (m, sd) in stats.items())
        recipe_pl = "; ".join(f"{SEX_PL[s]} {m:.1f} ± {sd:.2f} lat" for s, (m, sd) in stats.items()).replace(".", ",")
        meta["description"] = meta["description"].format(n=t["amenities_podregions"], recipe=recipe)
        meta["description_pl"] = meta["description_pl"].format(n=t["amenities_podregions"], recipe=recipe_pl)
    if lid == "bachelors" and t["flags"]["bachelors_estimated"]:
        meta.update(BACHELORS_ESTIMATED)
    return meta


def deferred_entry(lid: str) -> dict:
    reason, reason_pl = DEFERRED_REASONS[lid]
    return {"id": lid, "reason": reason, "reason_pl": reason_pl}


def build_lenses(t: dict) -> tuple[list[dict], list[dict]]:
    world = t["world"]
    owner, pct, cover = world["owner"], world["pct"], world["cover"]
    size = len(owner)
    lenses, deferred = [], []
    for lid, (keys, meta) in LAND_LENSES.items():
        values = [round(sum(pct[k][i] for k in keys) / 100, 2) if owner[i] >= 0 and cover[i] else None for i in range(size)]
        lens = {"id": lid, "group": "land", **with_pl(meta, LAND_PL[lid]), "unit": "share of land", "unit_pl": LAND_UNIT_PL,
                "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "pl_clc", "year": 2018, "level": "hex",
                "note": LAND_NOTE, "note_pl": LAND_NOTE_PL, "values": values, "domain": percentile_domain(values, False)}
        lens["description"] += DOMAIN_NOTE
        lens["description_pl"] += DOMAIN_NOTE_PL
        lenses.append(lens)

    weights, people = hex_weights(t)
    hex_area = 1.5 * math.sqrt(3) * world["grid"]["radius"] ** 2
    cols, pop, flags = t["cols"], t["pop"], t["flags"]
    present = {"bachelors": flags["has_bachelors"], "homeownership": flags["has_homeownership"],
               "sewerage": flags["has_sewerage"]}
    for lid in COUNTY_LENSES:
        meta = lens_meta(lid, t)
        if not present.get(lid, True):
            deferred.append(deferred_entry(lid))
            continue
        if lid == "density":
            land = [sum(1 for x in s if x >= 0) or 1 for s in world["county_samples"]]
            values = [round(people[i] / (hex_area * land[i] / len(world["county_samples"][i])), 2)
                      if owner[i] >= 0 and people[i] else None for i in range(size)]
        else:
            values = spread(weights, cols[meta["column"]], meta["digits"] if meta["format"] != "pln" else 0)
            if meta["format"] == "pln":
                values = [None if v is None else int(v) for v in values]
        values = [v if owner[i] >= 0 else None for i, v in enumerate(values)]
        lens = {"id": lid, **{k: v for k, v in meta.items() if k not in ("column", "digits", "domain")}, "values": values}
        lens["domain"] = meta.get("domain") or percentile_domain(values, meta["scale"] == "log")
        lens["ramp"] = RAMPS[lid]
        lens["description"] += SPREAD_NOTE if lid != "density" else ""
        lens["description_pl"] += SPREAD_NOTE_PL if lid != "density" else ""
        if "domain" not in meta:
            lens["description"] += DOMAIN_NOTE
            lens["description_pl"] += DOMAIN_NOTE_PL
        lenses.append(lens)

    lenses.append(tradition_lens(t, weights))
    order = {lid: i for i, lid in enumerate(
        ["forest", "farmland", "developed", "density", "income", "home", "poverty", "age", "foreign_born", "bachelors",
         "sewerage", "commute", "homeownership", "unemployment", "faith", "faith_tradition", "amenities", "disasters",
         "veterans"])}
    lenses.sort(key=lambda l: order[l["id"]])
    deferred.sort(key=lambda d: order[d["id"]])
    return lenses, deferred


def tradition_lens(t: dict, weights) -> dict:
    owner, pop, adh = t["world"]["owner"], t["pop"], t["adherents"]
    values = []
    for i, parts in enumerate(weights):
        tot: Counter = Counter()
        residents = 0.0
        for k, p in parts:
            if adh[k] is not None and pop[k]:
                residents += p
                for cat, a in adh[k].items():
                    tot[cat] += a * p / pop[k]
        if owner[i] < 0 or not residents:
            values.append(None)
        elif tot and max(tot.values()) >= TRADITION_MIN_SHARE * residents:
            values.append(FAITH_IDS.index(max(FAITH_IDS, key=lambda c: tot.get(c, 0))))
        else:
            values.append(FAITH_IDS.index("none"))
    rules = ("Denominations are grouped by name: Orthodox (Prawosławny, Old Believers, Armenian Apostolic), Lutheran "
             "(Ewangelicko-Augsburski), Greek Catholic (Byzantine rite), Jehovah's Witnesses; other names are "
             "non-Christian (Muslim, Buddhist, Jewish, Hindu, neopagan, individual, unclassified) when they contain a "
             "keyword for those faiths, else Other Christian.")
    return with_pl({
        "id": "faith_tradition", "group": "faith", "name": "Largest minority", "icon": "l-faith-tradition", "emoji": "⛪",
        "unit": "largest religious minority above 1% of residents", "format": "category", "scale": "linear",
        "higher_is": "neutral", "categories": FAITH_CATEGORIES, "ramp": [c["color"] for c in FAITH_CATEGORIES],
        "domain": [0, len(FAITH_CATEGORIES) - 1], "source": "pl_nsp_wyznania", "year": 2021, "level": "gmina",
        "note": "The categories exclude Roman Catholics, so this shows the largest minority; 'No minority' means none "
        "reaches 1% of residents. Census 2021.",
        "description": "The religious minority with the most adherents, when it has at least 1% of the residents "
        "(NSP 2021, Tabl. 7), summing each category's adherents over the gminas in the hex in proportion to the "
        "residents each puts there. " + rules,
        "values": values,
    }, LENS_PL["faith_tradition"])


def build() -> None:
    t = county_table()
    lenses, deferred = build_lenses(t)
    write_web("lenses.json", {"vintage": "GUS 2021-2026; CORINE 2018", "groups": GROUPS, "lenses": lenses, "deferred": deferred})
    people = sum(t["pop"][k] or 0 for k in range(len(t["pop"])))
    print(f"    {len(lenses)} lenses + {len(deferred)} deferred: " +
          ", ".join(f"{l['id']} {sum(v is not None for v in l['values'])}" for l in lenses))
    print(f"    population of the table {people:,} (GUS national {t['national_population']:,})")


LENS_IDS = ["forest", "farmland", "developed", "density", "income", "home", "poverty", "age", "foreign_born", "bachelors",
            "sewerage", "commute", "homeownership", "unemployment", "faith", "faith_tradition", "amenities", "disasters",
            "veterans"]


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "lenses.json"
    if not path.exists():
        return [("NOTE", "lenses.json missing (pipeline.check reports it)")]
    doc = json.loads(path.read_text())
    if "deferred" not in doc:
        return [("NOTE", "lenses.json has no `deferred` list: pre-contract shape, 19-lens checks skipped")]
    out = []
    by_id = {l.get("id"): l for l in doc.get("lenses", []) if isinstance(l, dict)}
    deferred = {d.get("id"): d for d in doc.get("deferred", []) if isinstance(d, dict)}
    missing = [i for i in LENS_IDS if i not in by_id and i not in deferred]
    if missing:
        out.append(("FAIL", f"lenses of the 19 neither built nor deferred: {missing}"))
    both = sorted(set(by_id) & set(deferred))
    if both:
        out.append(("FAIL", f"lenses both built and deferred: {both}"))
    for d in deferred.values():
        ok = bool(d.get("reason") and str(d.get("reason_pl") or "").strip())
        out.append(("PASS" if ok else "FAIL", f"lens {d.get('id')}: deferred" + ("" if ok else " without a reason or reason_pl")))
    world_path = Path(web_dir) / "world.json"
    owner = json.loads(world_path.read_text())["owner"] if world_path.exists() else None
    for lid, lens in by_id.items():
        lacking = [k for k in ("source", "year", "level", "note") if not lens.get(k)]
        lacking += [k + "_pl" for k in ("name", "unit", "note", "description") if not str(lens.get(k + "_pl") or "").strip()]
        if lacking:
            out.append(("FAIL", f"lens {lid}: missing {lacking}"))
        elif lens["level"] not in ("gmina", "powiat", "podregion", "hex"):
            out.append(("FAIL", f"lens {lid}: unknown level {lens['level']!r}"))
        vals = lens.get("values") or []
        n = sum(v is not None for v in vals)
        if owner is not None and any(v is not None and owner[i] < 0 for i, v in enumerate(vals)):
            out.append(("FAIL", f"lens {lid}: values on non-Polish cells"))
        if lid == "faith" and lens.get("domain") != [0, 100]:
            out.append(("FAIL", "lens faith: domain must be [0, 100]"))
        if lid == "faith_tradition":
            cats = lens.get("categories") or []
            if [c.get("id") for c in cats] != FAITH_IDS:
                out.append(("FAIL", "lens faith_tradition: categories differ from the contract"))
            mix = ", ".join(f"{cats[i]['id']} {c}" for i, c in Counter(v for v in vals if v is not None).most_common() if i < len(cats))
            out.append(("PASS", f"lens {lid}: {n} hexes; {mix}"))
        else:
            nums = sorted(v for v in vals if v is not None)
            if nums:
                out.append(("PASS", f"lens {lid} ({lens.get('level')}): {n} hexes, median {nums[len(nums) // 2]}, range {nums[0]}…{nums[-1]}"))
            else:
                out.append(("FAIL", f"lens {lid}: no values"))
    return out
