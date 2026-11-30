from __future__ import annotations

SECTIONS = list("ABCDEFGHIJKLMNOPQRS")
INDUSTRIES = {
    "A": "Agriculture, forestry and fishing",
    "B": "Mining and quarrying",
    "C": "Manufacturing",
    "D": "Electricity, gas, steam and air conditioning supply",
    "E": "Water supply, sewerage and waste",
    "F": "Construction",
    "G": "Trade; repair of motor vehicles",
    "H": "Transport and warehousing",
    "I": "Accommodation and food service",
    "J": "Information and communication",
    "K": "Financial and insurance activities",
    "L": "Real estate activities",
    "M": "Professional, scientific and technical activities",
    "N": "Administrative and support services",
    "O": "Public administration and defence",
    "P": "Education",
    "Q": "Human health and social work",
    "R": "Culture, entertainment and recreation",
    "S": "Other service activities",
}

YIELD_SECTIONS = {"food": ["A"], "production": list("BCDEF"), "science": ["J", "M"], "culture": ["R"]}

YIELDS = [
    {"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Food", "color": "#7fbf3f", "unit": "workers",
     "industries": ["A"], "description": "Workers in agriculture, forestry, hunting and fishing (section A), counted where "
     "they live (GUS, Tabl. 26, December 2025, powiat level)."},
    {"key": "production", "icon": "y-production", "emoji": "⚙️", "label": "Production", "color": "#d9823b", "unit": "workers",
     "industries": ["B", "C", "D", "E", "F"], "description": "Workers in mining, manufacturing, energy, water supply and "
     "construction (sections B to F), counted where they live (GUS, Tabl. 26, December 2025, powiat level)."},
    {"key": "gold", "icon": "y-gold", "emoji": "💰", "label": "Gold", "color": "#f2c94c", "unit": "PLN",
     "industries": [], "description": "Gross domestic product in 2024, at current prices, in zloty (GUS DBW, podregion level). "
     "Exact for the six cities that are their own podregion; for the other powiats an estimate: the podregion's gross value "
     "added divided by workers in each sector, corrected for commuting (see the GDP rule)."},
    {"key": "science", "icon": "y-science", "emoji": "🔬", "label": "Science", "color": "#4fa3e0", "unit": "workers",
     "industries": ["J", "M"], "description": "Workers in information and communication and in professional, scientific and "
     "technical activities (sections J and M), counted where they live (GUS, Tabl. 26, December 2025, powiat level)."},
    {"key": "culture", "icon": "y-culture", "emoji": "🎭", "label": "Culture", "color": "#b07ce0", "unit": "workers",
     "industries": ["R"], "description": "Workers in culture, entertainment and recreation (section R), counted where they "
     "live (GUS, Tabl. 26, December 2025, powiat level)."},
]

GVA_GROUPS = {
    "agriculture": ["A"],
    "industry": list("BCDE"),
    "construction": ["F"],
    "trade_transport_ict": list("GHIJ"),
    "finance_prof": list("KLMN"),
    "other_services": list("OPQRS"),
}
MIN_COMMUTE_FACTOR = 0.05


def yields_from_jobs(jobs: dict[str, int | None] | None, gdp: int | None) -> dict[str, int | None]:
    out = {}
    for y in YIELDS:
        k = y["key"]
        if k == "gold":
            out[k] = gdp
            continue
        vals = [jobs.get(s) for s in YIELD_SECTIONS[k]] if jobs else [None]
        out[k] = None if any(v is None for v in vals) else sum(vals)
    return out


def economy(rec: dict | None = None) -> dict:
    rec = rec or {}
    return {
        "population": rec.get("population"),
        "yields": yields_from_jobs(rec.get("jobs"), rec.get("gdp")) if rec.get("jobs") else {y["key"]: None for y in YIELDS},
        "jobs": rec.get("jobs"),
        "employed": rec.get("employed"),
        "median_income": rec.get("median_income"),
        "median_rent": None,
        "home_value": rec.get("home_value"),
        "unemployment": rec.get("unemployment"),
        "rent_burden": None,
        "gdp": rec.get("gdp"),
        "gdp_year": rec.get("gdp_year"),
        "gdp_by_industry": None,
        "gdp_undisclosed": None,
        "gdp_estimated": rec.get("gdp_estimated"),
    }


def apportion(total: int, weights: list[float]) -> list[int]:
    s = sum(weights)
    if s <= 0:
        weights, s = [1] * len(weights), len(weights)
    raw = [total * w / s for w in weights]
    out = [int(r) for r in raw]
    left = total - sum(out)
    for i in sorted(range(len(raw)), key=lambda i: (-(raw[i] - out[i]), i))[:left]:
        out[i] += 1
    return out


def fill_jobs(jobs: dict[str, int | None], total: int | None) -> dict[str, float]:
    known = sum(v for v in jobs.values() if v is not None)
    missing = [s for s, v in jobs.items() if v is None]
    share = max((total or known) - known, 0) / len(missing) if missing else 0
    return {s: (share if v is None else v) for s, v in jobs.items()}


def split_gdp(gdp_pln: int, gva: dict[str, float], powiats: dict[str, dict]) -> dict[str, int]:
    codes = list(powiats)
    if len(codes) == 1:
        return {codes[0]: gdp_pln}
    weights = {c: {} for c in codes}
    for c in codes:
        p = powiats[c]
        jobs = fill_jobs(p["jobs"], p["total"])
        non_farm = sum(v for s, v in jobs.items() if s != "A")
        f = max((non_farm + (p.get("net") or 0)) / non_farm, MIN_COMMUTE_FACTOR) if non_farm > 0 else 1.0
        for g, secs in GVA_GROUPS.items():
            weights[c][g] = sum(jobs.get(s, 0) for s in secs) * (1.0 if g == "agriculture" else f)
    value = {c: 0.0 for c in codes}
    for g in GVA_GROUPS:
        tot = sum(weights[c][g] for c in codes)
        for c in codes:
            share = weights[c][g] / tot if tot > 0 else (powiats[c]["total"] or 0) / (sum(powiats[x]["total"] or 0 for x in codes) or 1)
            value[c] += (gva.get(g) or 0) * share
    return dict(zip(codes, apportion(gdp_pln, [value[c] for c in codes])))
