from __future__ import annotations

import math
from collections import deque

import json
from pathlib import Path

from ..core.country import WOJ
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from . import growth as G
from .yields import SECTIONS, YIELD_SECTIONS, YIELDS, economy

REQUIRES = ["_world", "pl_gus_praca", "cities.json", "resources.json"]
PRODUCES = ["states.json"]

MIN_LABEL_KM, MAX_LABEL_KM = 14.0, 110.0


def label_anchor(grid: HexGrid, owner: list[int], s: int, name: str) -> dict | None:
    cells = [i for i, o in enumerate(owner) if o == s]
    if not cells:
        return None
    dist = {}
    queue = deque()
    for c in cells:
        nb = grid.neighbours(c)
        if len(nb) < 6 or any(owner[n] != s for n in nb):
            dist[c] = 0
            queue.append(c)
    while queue:
        c = queue.popleft()
        for n in grid.neighbours(c):
            if owner[n] == s and n not in dist:
                dist[n] = dist[c] + 1
                queue.append(n)
    pts = {c: grid.center(*grid.col_row(c)) for c in cells}
    mx = sum(p[0] for p in pts.values()) / len(cells)
    my = sum(p[1] for p in pts.values()) / len(cells)

    sxx = sum((p[0] - mx) ** 2 for p in pts.values())
    syy = sum((p[1] - my) ** 2 for p in pts.values())
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts.values())
    theta = 0.5 * math.atan2(2 * sxy, sxx - syy)
    angles = [0.0] + ([theta] if 1 <= abs(math.degrees(theta)) <= 45 else [])
    step = grid.radius / 4

    def reach(x: float, y: float, ux: float, uy: float) -> float:
        t = 0.0
        while True:
            c = grid.cell_at(x + (t + step) * ux, y + (t + step) * uy)
            if c < 0 or owner[c] != s:
                return t + step / 2
            t += step

    def fit(c: int, t: float) -> float:
        (x, y), ux, uy = pts[c], math.cos(t), math.sin(t)
        across = 2 * min(reach(x, y, -uy, ux), reach(x, y, uy, -ux))
        h, offsets = 0.8 * across, [0.0]
        for _ in range(3):
            along = min(
                2 * min(reach(x - o * uy, y + o * ux, ux, uy), reach(x - o * uy, y + o * ux, -ux, -uy))
                for o in offsets
            )
            h = min(h, 0.9 * along / (0.6 * max(len(name), 4)))
            offsets = [0.0, h / 2, -h / 2]
        return h

    far = max(dist.values())
    best = None
    for c in cells:
        if dist[c] < far - 1:
            continue
        for t in angles:
            size = fit(c, t) / (1.25 if t else 1.0)
            score = (round(size), -math.hypot(pts[c][0] - mx, pts[c][1] - my))
            if best is None or score > best[0]:
                best = (score, c, t, size * (1.25 if t else 1.0))
    _, pole, angle, size = best
    px, py = pts[pole]
    return {
        "x": round(px, 1),
        "y": round(py, 1),
        "angle": round(math.degrees(angle), 1),
        "size": round(max(MIN_LABEL_KM, min(MAX_LABEL_KM, size)), 1),
    }


PCT_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]


def land_shares(world: dict, s: int) -> dict | None:
    pct, cover, owner = world.get("pct"), world.get("cover"), world["owner"]
    if not pct or not cover:
        return None
    cells = [i for i, o in enumerate(owner) if o == s and cover[i]]
    if not cells:
        return None
    return {k: round(sum(pct[k][i] for i in cells) / len(cells) / 100, 3) for k in PCT_KEYS}


ENERGY_NOTE = (
    "Only the mapped sites in the resources layer (each type's size threshold applies), not the voivodeship's total "
    "capacity; 0 means no mapped site."
)
ENERGY_NOTE_PL = (
    "Tylko zmapowane obiekty z warstwy zasobów (obowiązuje próg wielkości każdego typu), a nie łączna moc województwa; "
    "0 oznacza brak zmapowanego obiektu."
)


def sum_or_none(values) -> int | None:
    values = list(values)
    return None if not values or any(v is None for v in values) else sum(values)


def rank_desc(values: list) -> list[int | None]:
    order = sorted((i for i, v in enumerate(values) if v is not None), key=lambda i: (-values[i], i))
    out: list[int | None] = [None] * len(values)
    for r, i in enumerate(order, 1):
        out[i] = r
    return out


def economy_of(cities: list[dict], level: dict | None = None) -> dict:
    jobs = {k: sum_or_none(c["jobs"][k] if c.get("jobs") else None for c in cities) for k in (cities[0]["jobs"] or {})} if cities else None
    gold = sum_or_none(c["gdp"] for c in cities)
    yields = {}
    for y in YIELDS:
        k = y["key"]
        yields[k] = gold if k == "gold" else sum_or_none((c.get("yields") or {}).get(k) for c in cities)
    published = {}
    if level:
        jobs = {k: level["sections"][k] for k in SECTIONS}
        yields["production"] = sum(jobs[k] for k in YIELD_SECTIONS["production"])
        published = {"production_level": "published", "production_lower_bound": False}
    s21 = sum_or_none((c.get("pop_series") or {}).get("2021") for c in cities)
    s25 = sum_or_none((c.get("pop_series") or {}).get("2025") for c in cities)
    growth = G.rate(s25, s21)
    return {
        **economy(),
        "population": sum_or_none(c["population"] for c in cities),
        "employed": sum_or_none(c["employed"] for c in cities),
        "jobs": jobs,
        "yields": yields,
        **published,
        "gdp": gold,
        "gdp_year": next((c["gdp_year"] for c in cities if c.get("gdp_year")), None) if gold is not None else None,
        "gdp_estimated": any(c.get("gdp_estimated") for c in cities) if cities else None,
        "growth": growth,
        "growth_years": G.YEARS if growth is not None else None,
        "pop_series": {"2021": s21, "2025": s25} if growth is not None else None,
    }


def energy_of(resources: dict | None, abbr: str) -> dict | None:
    if resources is None:
        return None
    types = [t["id"] for t in resources["types"] if t.get("unit") == "MW"]
    by_type = {t: 0 for t in types}
    sites = {t: 0 for t in types}
    for it in resources["items"]:
        if it["state"] == abbr and it["type"] in by_type:
            by_type[it["type"]] += it["value"] or 0
            sites[it["type"]] += 1
    by_type = {t: round(v, 1) for t, v in by_type.items()}
    return {"unit": "MW", "total": round(sum(by_type.values()), 1), "by_type": by_type, "sites": sites, "note": ENERGY_NOTE,
            "note_pl": ENERGY_NOTE_PL}


def _read(name: str) -> dict | list | None:
    p = Path(WEB_DATA) / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def build_states(world: dict, grid: HexGrid, cities: list[dict], resources: dict | None, levels: dict) -> list[dict]:
    owner = world["owner"]
    cities = [c for c in cities if c.get("tier") == "city"]
    states = []
    for i, w in enumerate(WOJ):
        mine = [c for c in cities if w["abbr"] in c["states"]]
        states.append(
            {
                "fips": w["fips"],
                "abbr": w["abbr"],
                "name": w["name"],
                **economy_of(mine, levels[w["fips"]]),
                "label": label_anchor(grid, owner, i, w["name"]),
                "land": land_shares(world, i),
                "energy": energy_of(resources, w["abbr"]),
            }
        )
    for y in YIELDS:
        for s, r in zip(states, rank_desc([s["yields"][y["key"]] for s in states])):
            s.setdefault("ranks", {})[y["key"]] = r
    return states


def build() -> None:
    world = load_interim("_world")
    grid = HexGrid(**world["grid"])
    levels = load_interim("pl_gus_praca")["voivodeships"]
    states = build_states(world, grid, _read("cities.json"), _read("resources.json"), levels)
    if [s["fips"] for s in states] != world["states"]:
        raise ValueError("country.WOJ and _world states are not in the same order")
    write_web("states.json", states)
    print(f"    {len(states)} voivodeships, population {sum(s['population'] or 0 for s in states)}")


def check(web_dir: Path) -> list[tuple[str, str]]:
    web = Path(web_dir)
    try:
        states = json.loads((web / "states.json").read_text())
        rows = json.loads((web / "cities.json").read_text())
    except (OSError, ValueError):
        return [("NOTE", "states.json or cities.json missing: nothing to check")]
    cities = [c for c in rows if isinstance(c, dict) and c.get("tier") == "city"]
    if not cities:
        return []
    errs = []
    for s in states:
        mine = [c for c in cities if s["abbr"] in c["states"]]
        want = economy_of(mine)
        for k in ("population", "employed", "gdp", "gdp_estimated", "growth"):
            if s.get(k) != want[k]:
                errs.append(f"{s['abbr']} {k}")
        if {k: v for k, v in s["yields"].items() if k != "production"} != {k: v for k, v in want["yields"].items() if k != "production"}:
            errs.append(f"{s['abbr']} yields")
        jobs = s.get("jobs") or {}
        if s.get("production_level") != "published" or s.get("production_lower_bound") is not False:
            errs.append(f"{s['abbr']} production_level")
        elif any(jobs.get(k) is None for k in YIELD_SECTIONS["production"]) or s["yields"]["production"] != sum(jobs[k] for k in YIELD_SECTIONS["production"]):
            errs.append(f"{s['abbr']} production")
    try:
        nat = json.loads((web / "nation.json").read_text())["nation"]
        if nat["population"] != sum(s["population"] or 0 for s in states):
            errs.append("population does not add up to nation.json")
    except (OSError, ValueError, KeyError):
        pass
    return [("FAIL", f"states.json differs from the cities: {errs[:6]}")] if errs else [
        ("PASS", f"states.json: {len(states)} states, sums equal the {len(cities)} cities, population = nation")]
