from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from .core.country import GRID, PROJECTION, WOJ
from .core.paths import INTERIM, WEB_DATA

LENS_NULL_WARN = 0.05

EXPECTED = {"radius": GRID.radius, "cols": GRID.cols, "rows": GRID.rows, "states": len(WOJ), "counties": 2479}
PROJECTION_KEYS = tuple(PROJECTION.to_dict())

REQUIRED = ["world.json", "cities.json", "metros.json", "states.json", "nation.json", "lenses.json", "sources.json"]
OPTIONAL = ["resources.json", "counties.json"]
TERYT_GMINA = re.compile(r"\d{7}")
TERYT_POWIAT = re.compile(r"\d{4}")
TERYT_WOJ = re.compile(r"\d{2}")
ID_BY_TIER = {"city": TERYT_POWIAT, "town": TERYT_GMINA}

WATER_IDS = range(0, 4)
RELIEF_IDS = range(0, 4)
COVER_KEYS = [
    "none", "forest_deciduous", "forest_evergreen", "forest_mixed", "scrub", "grassland",
    "pasture", "cropland", "wetland", "urban", "barren", "ice",
]
PCT_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]
YIELD_KEYS = ["food", "production", "gold", "science", "culture"]
LENS_FORMATS = {"int", "pln", "pct", "float", "years", "category"}
LEVELS_OK = {"gmina", "powiat", "podregion", "hex", "wojewodztwo"}
LENS_SCALES = {"log", "linear"}
HIGHER_IS = {"good", "bad", "neutral"}
RESOURCE_CATEGORIES = {"energy", "mineral"}
RESOURCE_CLASSES = {"bonus", "luxury", "strategic"}
COLOR = re.compile(r"^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?([0-9a-fA-F]{2})?$")
ECON_NUMBERS = ["population", "employed", "median_income", "median_rent", "home_value", "unemployment", "rent_burden", "gdp"]
ECON_KEYS = ["population", "employed", "yields", "jobs", "median_income", "median_rent", "home_value",
             "unemployment", "rent_burden", "gdp", "gdp_year", "growth", "growth_years"]
GROWTH_MAX = 0.25
CITY_RANK_BASE = ["population", "gdp", "gdp_per_capita", "growth"]
PEERS = 5
COUNTY_FORMATS = (LENS_FORMATS - {"category"}) | {"text", "km2"}
COUNTY_COLUMNS = ["geoid", "name", "state", "powiat", "city", "type", "population", "land_km2", "density", "income",
                  "home_value", "poverty", "median_age", "foreign_born", "bachelors", "sewerage", "commute", "homeownership",
                  "unemployment", "forest", "crop", "pasture", "developed", "faith", "faith_tradition", "amenities",
                  "disasters", "veterans", "cell"]
COUNTY_TYPES = {"urban", "rural", "urban_rural"}
METRO_ID = re.compile(r"PL\d{3}")
RELIEF_MAX_BYTES = 3_000_000
SPIT_MIN_VERTEX_KM, SPIT_MIN_AREA_KM2 = 0.2, 0.05
NOT_ADDITIVE = {"oil", "gas"}


class Report:
    def __init__(self, quiet: bool = False):
        self.lines: list[tuple[str, str]] = []
        self.quiet = quiet

    def _add(self, level: str, msg: str) -> None:
        self.lines.append((level, msg))
        if not self.quiet:
            print(f"  {level:4}  {msg}")

    def ok(self, msg):
        self._add("PASS", msg)

    def warn(self, msg):
        self._add("WARN", msg)

    def fail(self, msg):
        self._add("FAIL", msg)

    def note(self, msg):
        self._add("NOTE", msg)

    def section(self, title):
        if not self.quiet:
            print(f"\n[{title}]")

    def count(self, level: str) -> int:
        return sum(1 for lv, _ in self.lines if lv == level)

    @property
    def failed(self) -> bool:
        return self.count("FAIL") > 0


def is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _sample(items, n=5) -> str:
    items = list(items)
    more = f" … (+{len(items) - n})" if len(items) > n else ""
    return ", ".join(str(x) for x in items[:n]) + more


def need_keys(r: Report, what: str, obj, keys) -> bool:
    if not isinstance(obj, dict):
        r.fail(f"{what}: expected an object, got {type(obj).__name__}")
        return False
    missing = [k for k in keys if k not in obj]
    if missing:
        r.fail(f"{what}: missing {', '.join(missing)}")
        return False
    return True


def check_cells(r: Report, name: str, arr, n: int, lo=None, hi=None, *, kind="int") -> bool:
    if not isinstance(arr, list) or len(arr) != n:
        got = len(arr) if isinstance(arr, list) else type(arr).__name__
        r.fail(f"{name}: expected {n} values, got {got}")
        return False
    test = is_int if kind == "int" else is_num
    bad = [i for i, v in enumerate(arr) if not test(v) or (lo is not None and v < lo) or (hi is not None and v > hi)]
    if bad:
        r.fail(f"{name}: {len(bad)} values not {kind} in [{lo}, {hi}] (cells {_sample(bad)}; e.g. {arr[bad[0]]!r})")
        return False
    return True


def check_world(r: Report, w, web_dir: Path | None = None) -> dict | None:
    if not isinstance(w, dict):
        r.fail("world.json: not an object")
        return None
    fails_before = r.count("FAIL")
    if w.get("version") != 2:
        r.fail(f"world.json: version is {w.get('version')!r}, expected 2 (still v1?)")
    if not need_keys(r, "world.json grid", w.get("grid"), ["radius", "cols", "rows"]):
        return None
    g = w["grid"]
    if not (is_num(g["radius"]) and g["radius"] > 0 and is_int(g["cols"]) and is_int(g["rows"]) and g["cols"] > 0 and g["rows"] > 0):
        r.fail(f"world.json grid: bad values {g}")
        return None
    n = g["cols"] * g["rows"]
    need_keys(r, "world.json", w, ["width", "height", "margin", "projection", "owner", "county", "elev", "water", "relief", "cover", "pct", "tables", "states", "counties", "rivers", "lakes", "spits"])
    for k in ("width", "height", "margin"):
        if k in w and not is_num(w[k]):
            r.fail(f"world.json {k}: not a number ({w[k]!r})")
    if (g["radius"], g["cols"], g["rows"]) != (EXPECTED["radius"], EXPECTED["cols"], EXPECTED["rows"]):
        r.fail(f"world.json grid: {g} is not the country grid {EXPECTED['cols']}×{EXPECTED['rows']} of radius {EXPECTED['radius']:g} km")
    proj = w.get("projection")
    if "projection" in w and need_keys(r, "world.json projection", proj, PROJECTION_KEYS):
        if not all(is_num(proj[k]) for k in PROJECTION_KEYS):
            r.fail(f"world.json projection: values must be numbers ({proj})")
        elif any(abs(proj[k] - v) > 1e-9 for k, v in PROJECTION.to_dict().items()):
            r.fail(f"world.json projection: {proj} differs from the country projection {PROJECTION.to_dict()}")

    states, counties = w.get("states") or [], w.get("counties") or []
    if not all(isinstance(s, dict) and {"fips", "abbr", "name"} <= s.keys() for s in states):
        r.fail("world.json states: every entry needs fips, abbr, name")
    elif not all(isinstance(s["fips"], str) and TERYT_WOJ.fullmatch(s["fips"]) for s in states):
        r.fail("world.json states: fips must be 2-digit TERYT strings")
    if not all(isinstance(c, dict) and {"geoid", "name", "powiat", "type"} <= c.keys() for c in counties):
        r.fail("world.json counties: every entry needs geoid, name, powiat, type")
    elif not all(isinstance(c["geoid"], str) and TERYT_GMINA.fullmatch(c["geoid"]) and isinstance(c["powiat"], str)
                 and TERYT_POWIAT.fullmatch(c["powiat"]) and c["geoid"].startswith(c["powiat"]) for c in counties):
        r.fail("world.json counties: geoid must be 7 digits, powiat 4 digits and a prefix of the geoid")
    if len(states) != EXPECTED["states"]:
        r.fail(f"world.json states: {len(states)} voivodeships, expected {EXPECTED['states']}")
    if len(counties) != EXPECTED["counties"]:
        r.fail(f"world.json counties: {len(counties)} gminas, expected {EXPECTED['counties']}")

    ok = True
    owner = w.get("owner")
    ok &= check_cells(r, "world.json owner", owner, n, -2, len(states) - 1)
    ok &= check_cells(r, "world.json county", w.get("county"), n, -1, len(counties) - 1)
    ok &= check_cells(r, "world.json elev", w.get("elev"), n)
    if "elev_max" in w:
        ok &= check_cells(r, "world.json elev_max", w["elev_max"], n, 0, 9000)
    water = w.get("water")
    if "water" in w:
        ok &= check_cells(r, "world.json water", water, n, 0, 3)
    if "relief" in w:
        ok &= check_cells(r, "world.json relief", w["relief"], n, 0, 3)
    if "cover" in w:
        ok &= check_cells(r, "world.json cover", w["cover"], n, 0, len(COVER_KEYS) - 1)
    owner_ok = isinstance(owner, list) and len(owner) == n and all(is_int(v) for v in owner)

    if owner_ok and isinstance(water, list) and len(water) == n:
        wet_land = sum(1 for o, wt in zip(owner, water) if o != -1 and wt != 0)
        dry_water = sum(1 for o, wt in zip(owner, water) if o == -1 and wt == 0)
        if wet_land or dry_water:
            r.warn(f"world.json: owner/water disagree on {wet_land} land cells with water>0 and {dry_water} water cells with water=0")
        if isinstance(w.get("relief"), list) and len(w["relief"]) == n:
            bad = sum(1 for wt, rl in zip(water, w["relief"]) if is_int(wt) and wt != 0 and rl != 0)
            if bad:
                r.fail(f"world.json relief: {bad} water cells have relief != 0")
        elev = w.get("elev")
        if isinstance(elev, list) and len(elev) == n:
            high = [i for i, (wt, e) in enumerate(zip(water, elev)) if is_int(wt) and wt != 0 and is_num(e) and e > 0]
            if high:
                r.fail(f"world.json elev: {len(high)} water cells have elev > 0 (water elev is mean depth, <= 0; cells {_sample(high)})")

    pct = w.get("pct")
    if "pct" in w:
        if need_keys(r, "world.json pct", pct, PCT_KEYS + ["urban_fabric"]):
            for k in PCT_KEYS + ["urban_fabric"]:
                ok &= check_cells(r, f"world.json pct.{k}", pct[k], n, 0, 100)
            if owner_ok and all(isinstance(pct[k], list) and len(pct[k]) == n for k in PCT_KEYS + ["urban_fabric"]):
                if any(pct["urban_fabric"][i] > pct["developed"][i] for i in range(n) if is_int(pct["urban_fabric"][i]) and is_int(pct["developed"][i])):
                    r.fail("world.json pct.urban_fabric: must be a subset of developed (never above it)")
                over = [i for i in range(n) if sum(pct[k][i] or 0 for k in PCT_KEYS if is_num(pct[k][i])) > 100 + len(PCT_KEYS)]
                outside = [i for i in range(n) if owner[i] < 0 and any(pct[k][i] for k in PCT_KEYS + ["urban_fabric"])]
                if over:
                    r.fail(f"world.json pct: {len(over)} cells sum above 100% (cells {_sample(over)})")
                if outside:
                    r.fail(f"world.json pct: {len(outside)} cells outside Poland have non-zero land-cover shares (must be 0)")

    tables = w.get("tables")
    if "tables" in w and need_keys(r, "world.json tables", tables, ["water", "relief", "cover"]):
        for t, ids in (("water", WATER_IDS), ("relief", RELIEF_IDS)):
            got = sorted(e.get("id") for e in tables[t] if isinstance(e, dict))
            if got != list(ids) or not all("name" in e for e in tables[t]):
                r.fail(f"world.json tables.{t}: expected ids {list(ids)} with names, got {got}")
        bad = [e for e in tables["cover"] if not isinstance(e, dict) or not is_int(e.get("id")) or not 0 <= e["id"] < len(COVER_KEYS)
               or e.get("key") != COVER_KEYS[e["id"]] or "name" not in e or (e["id"] and not COLOR.match(str(e.get("color", ""))))]
        if bad:
            r.fail(f"world.json tables.cover: {len(bad)} entries don't match the fixed cover ids/keys or lack name/color: {_sample(bad, 2)}")

    rivers = w.get("rivers") or []
    bad = [i for i, rv in enumerate(rivers) if not isinstance(rv, dict) or not {"name", "rank", "pts"} <= rv.keys()
           or not is_int(rv["rank"]) or not isinstance(rv["pts"], list) or len(rv["pts"]) < 4 or len(rv["pts"]) % 2 or not all(is_num(v) for v in rv["pts"])]
    if bad:
        r.fail(f"world.json rivers: {len(bad)} malformed (need name, int rank, pts=[x0,y0,x1,y1,…])")

    lakes, spits = w.get("lakes") or [], w.get("spits") or []
    bad = [i for i, lk in enumerate(lakes) if not isinstance(lk, dict) or not {"name", "area_km2", "pts"} <= lk.keys() or not is_num(lk["area_km2"])
           or not isinstance(lk["pts"], list) or len(lk["pts"]) < 6 or len(lk["pts"]) % 2 or not all(is_num(v) for v in lk["pts"])]
    if bad:
        r.fail(f"world.json lakes: {len(bad)} malformed (need name, area_km2, pts=[x0,y0,x1,y1,…] of at least 3 points)")
    bad = [i for i, sp in enumerate(spits) if not isinstance(sp, dict) or not is_int(sp.get("cell")) or not 0 <= sp["cell"] < n
           or not is_num(sp.get("land_share")) or not 0 < sp["land_share"] <= 1]
    if bad:
        r.fail(f"world.json spits: {len(bad)} malformed (need cell in 0..{n - 1} and land_share in (0, 1])")
    else:
        _check_spit_rings(r, spits, g)
    _check_relief_image(r, w, web_dir)
    if ok and r.count("FAIL") == fails_before:
        r.ok(f"world.json: {g['cols']}×{g['rows']} grid, {len(states)} voivodeships, {len(counties)} gminas, {len(rivers)} rivers, {len(lakes)} lakes, {len(spits)} spit hexes")
    return {
        "n": n, "grid": g, "owner": owner if owner_ok else None, "states": states, "counties": counties,
        "width": w.get("width"), "height": w.get("height"), "rivers": rivers,
    }


def _check_spit_rings(r: Report, spits: list, g: dict) -> None:
    from .core.hexgrid import HexGrid

    grid = HexGrid(g["radius"], g["cols"], g["rows"])
    errs = Counter()
    for sp in spits:
        rings = sp.get("rings")
        if not isinstance(rings, list) or not rings:
            errs["no rings"] += 1
            continue
        cx, cy = grid.center(*grid.col_row(sp["cell"]))
        for ring in rings:
            if not (isinstance(ring, list) and len(ring) >= 8 and len(ring) % 2 == 0 and all(is_num(v) for v in ring)):
                errs["ring not a flat list of at least 4 points"] += 1
                continue
            pts = list(zip(ring[0::2], ring[1::2]))
            if pts[0] != pts[-1]:
                errs["ring not closed"] += 1
            if any(math.hypot(x - cx, y - cy) > g["radius"] * 1.001 for x, y in pts):
                errs["point outside its hex"] += 1
            if any(math.hypot(b[0] - a[0], b[1] - a[1]) < SPIT_MIN_VERTEX_KM - 0.01 for a, b in zip(pts, pts[1:])):
                errs["vertices closer than 0.2 km"] += 1
            area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:]))) / 2
            if area < SPIT_MIN_AREA_KM2 - 1e-6:
                errs["ring under 0.05 km2"] += 1
    if errs:
        r.fail(f"world.json spits rings: {dict(errs)}")


def _check_relief_image(r: Report, w: dict, web_dir: Path | None) -> None:
    img = w.get("relief_image")
    if img is None:
        r.note("world.json relief_image: none (optional)")
        return
    keys = ["file", "width", "height", "km_per_px", "x0", "y0", "azimuth", "altitude", "z_factor", "source"]
    if not need_keys(r, "world.json relief_image", img, keys):
        return
    if not (is_int(img["width"]) and is_int(img["height"]) and is_num(img["km_per_px"]) and img["km_per_px"] > 0):
        r.fail("world.json relief_image: width/height ints and km_per_px a positive number")
        return
    if is_num(w.get("width")) and is_num(w.get("height")) and (
            img["width"] != math.ceil(w["width"] / img["km_per_px"]) or img["height"] != math.ceil(w["height"] / img["km_per_px"])):
        r.fail(f"world.json relief_image: {img['width']}×{img['height']} px is not ceil(world size / km_per_px)")
    if web_dir is None:
        return
    path = Path(web_dir) / str(img["file"])
    if not path.exists():
        r.fail(f"world.json relief_image: {img['file']} is missing")
        return
    head = path.read_bytes()[:33]
    if len(head) < 33 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        r.fail(f"{img['file']}: not a PNG")
        return
    width, height = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    depth, ctype = head[24], head[25]
    if (width, height) != (img["width"], img["height"]) or (depth, ctype) != (8, 4):
        r.fail(f"{img['file']}: {width}×{height} depth {depth} colour type {ctype}; expected {img['width']}×{img['height']} 8-bit grey+alpha (type 4)")
    elif path.stat().st_size > RELIEF_MAX_BYTES:
        r.fail(f"{img['file']}: {path.stat().st_size} bytes, over {RELIEF_MAX_BYTES}")
    else:
        r.ok(f"{img['file']}: {width}×{height} 8-bit grey+alpha, {path.stat().st_size // 1000} kB")


def _check_econ(r: Report, what: str, obj: dict, yield_keys, nullable: bool = False) -> None:
    bad = [k for k in ECON_NUMBERS if k in obj and obj[k] is not None and not is_num(obj[k])]
    if bad:
        r.fail(f"{what}: non-numeric {', '.join(bad)}")
    y = obj.get("yields")
    if not (nullable and y is None) and (not isinstance(y, dict) or set(y) != set(yield_keys) or not all(v is None or is_num(v) for v in y.values())):
        r.fail(f"{what}: yields must have exactly {list(yield_keys)} with number|null values, got {y!r}"[:240])
    if not (nullable and obj.get("jobs") is None) and (not isinstance(obj.get("jobs"), dict) or not all(v is None or is_num(v) for v in obj["jobs"].values())):
        r.fail(f"{what}: jobs must be {{industry: number|null}}")
    for k in ("unemployment", "rent_burden"):
        v = obj.get(k)
        if is_num(v) and not 0 <= v <= 1:
            r.fail(f"{what}: {k}={v} is not a 0..1 fraction")
    g, gy = obj.get("growth"), obj.get("growth_years")
    if g is not None and not (is_num(g) and abs(g) <= GROWTH_MAX):
        r.fail(f"{what}: growth={g!r} must be null or a fraction within ±{GROWTH_MAX:.0%}")
    if gy is not None and not (isinstance(gy, list) and len(gy) == 2 and all(is_int(v) for v in gy) and gy[0] < gy[1]):
        r.fail(f"{what}: growth_years must be null or [earlier, later] ints, got {gy!r}")
    elif g is not None and gy is None:
        r.fail(f"{what}: growth without growth_years")


def check_growth(r: Report, docs: dict) -> None:
    nat = docs.get("nation.json") if isinstance(docs.get("nation.json"), dict) else None
    nation = nat.get("nation") if nat and isinstance(nat.get("nation"), dict) else None
    states = [s for s in docs.get("states.json") or [] if isinstance(s, dict)]
    cities = [c for c in docs.get("cities.json") or [] if isinstance(c, dict)]
    fixed = [("nation.json nation", nation)] if nation else []
    fixed += [(f"states.json {s.get('abbr') or s.get('fips')}", s) for s in states]
    rows = fixed + [(f"cities.json {c.get('id')}", c) for c in cities]
    windows = {tuple(o["growth_years"]) for _, o in rows if isinstance(o.get("growth_years"), list)}
    bad = 0
    if len(windows) > 1:
        r.fail(f"growth_years differ between rows: {sorted(windows)}")
        bad += 1
    for what, o in fixed:
        if o.get("growth_years") is not None and o.get("growth") is None:
            r.fail(f"{what}: growth is null although growth_years is set (states and the nation always have one)")
            bad += 1
    if not bad and windows:
        (w,) = windows
        r.ok(f"growth: one window {w[0]}→{w[1]}; every state and the nation have a rate")


def check_cities(r: Report, cities, ctx: dict | None, yield_keys=YIELD_KEYS, metro_ids: set | None = None) -> None:
    if not isinstance(cities, list) or not cities:
        r.fail("cities.json: expected a non-empty list")
        return
    keys = ["id", "name", "full", "states", "metro", "capital", "x", "y", "cell"] + ECON_KEYS
    fails_before = r.count("FAIL")
    missing = Counter(k for c in cities for k in keys if not isinstance(c, dict) or k not in c)
    if missing:
        r.fail(f"cities.json: missing keys {dict(missing)} (counts of cities)")
    ids = Counter(c.get("id") for c in cities)
    dup = [i for i, k in ids.items() if k > 1]
    if dup:
        r.fail(f"cities.json: duplicate ids {_sample(dup)}")
    bad_tier = [c.get("id") for c in cities if c.get("tier") not in ID_BY_TIER]
    if bad_tier:
        r.fail(f"cities.json: tier must be 'city' or 'town': {_sample(bad_tier)}")
    bad_id = [c.get("id") for c in cities if c.get("tier") in ID_BY_TIER
              and not (isinstance(c.get("id"), str) and ID_BY_TIER[c["tier"]].fullmatch(c["id"]))]
    if bad_id:
        r.fail(f"cities.json: ids must be 4-digit powiat codes (tier city) or 7-digit gmina codes (tier town): {_sample(bad_id)}")
    city_ids = {c.get("id") for c in cities if c.get("tier") == "city"}
    tier_ids = {t: {c.get("id") for c in cities if c.get("tier") == t} for t in ID_BY_TIER}
    pops = [c.get("population") for c in cities]
    if any(not is_num(p) or p <= 0 for p in pops):
        r.fail("cities.json: every city needs a positive population")
    elif pops != sorted(pops, reverse=True):
        r.fail("cities.json: not sorted by population, descending")
    capitals = [c.get("name") for c in cities if c.get("capital") is True]
    if len(capitals) != 1:
        r.warn(f"cities.json: expected exactly one capital (Warszawa), found {capitals}")
    n = ctx["n"] if ctx else None
    abbrs = {s.get("abbr") for s in ctx["states"] if isinstance(s, dict)} if ctx and ctx["states"] else None
    for c in cities:
        what = f"cities.json {c.get('id')} {c.get('name')}"
        if not (is_num(c.get("x")) and is_num(c.get("y"))):
            r.fail(f"{what}: x/y must be numbers")
        if not is_int(c.get("cell")) or (n is not None and not 0 <= c["cell"] < n):
            r.fail(f"{what}: cell {c.get('cell')!r} out of range")
        if not isinstance(c.get("states"), list) or not c.get("states"):
            r.fail(f"{what}: states must be a non-empty list")
        elif abbrs is not None and not set(c["states"]) <= abbrs:
            r.fail(f"{what}: states {sorted(set(map(str, c['states'])) - abbrs)} are not world.json state abbrs")
        if not (isinstance(c.get("metro"), bool) and isinstance(c.get("capital"), bool)):
            r.fail(f"{what}: metro and capital must be true/false")
        if "shared_cell" in c and c["shared_cell"] is not True:
            r.fail(f"{what}: shared_cell is true or absent")
        town = c.get("tier") == "town"
        _check_econ(r, what, c, yield_keys, nullable=town)
        _check_tier(r, what, c, city_ids, metro_ids)
        _check_city_view(r, what, c, ctx, tier_ids.get(c.get("tier"), set()), town)
        if r.count("FAIL") - fails_before > 20:
            r.fail("cities.json: too many errors, stopping")
            return
    only = [c for c in cities if c.get("tier") == "city"]
    _check_city_ranks(r, only, CITY_RANK_BASE + list(yield_keys))
    _check_city_ranks(r, [c for c in cities if c.get("tier") == "town"], ["population"])
    if r.count("FAIL") == fails_before:
        r.ok(f"cities.json: {len(only)} cities and {len(cities) - len(only)} towns, footprints {sum(len(c.get('footprint') or []) for c in cities)} hexes, "
             f"ranks are 1..N permutations")


def _check_tier(r: Report, what: str, c: dict, city_ids: set, metro_ids: set | None) -> None:
    if c.get("tier") == "town":
        if c.get("city") not in city_ids:
            r.fail(f"{what}: town.city {c.get('city')!r} is not a city id")
        if c.get("level_population") != "town":
            r.fail(f"{what}: town level_population must be 'town'")
        nulls = [k for k in ("employed", "yields", "jobs", "gdp", "growth", "pop_series") if c.get(k) is not None]
        if nulls:
            r.fail(f"{what}: a town has {', '.join(nulls)} = null (found values)")
        if c.get("metro") is not False or c.get("metro_id") is not None:
            r.fail(f"{what}: a town is not in a metropolis (metro false, metro_id null)")
        return
    if c.get("level_population") != "powiat":
        r.fail(f"{what}: city level_population must be 'powiat'")
    if not (isinstance(c.get("seat"), str) and TERYT_GMINA.fullmatch(c["seat"]) and c["seat"].startswith(str(c.get("id")))
            and isinstance(c.get("seat_name"), str) and is_num(c.get("seat_population")) and c["seat_population"] > 0
            and isinstance(c.get("powiat_rights"), bool)):
        r.fail(f"{what}: a city needs seat (7 digits within its powiat), seat_name, seat_population > 0 and powiat_rights (bool)")
    mid = c.get("metro_id")
    if (mid is not None) != (c.get("metro") is True) or (mid is not None and not METRO_ID.fullmatch(str(mid))) or (
            mid is not None and metro_ids is not None and mid not in metro_ids):
        r.fail(f"{what}: metro {c.get('metro')!r} and metro_id {mid!r} disagree or name no metropolis")
    if c.get("gdp") is not None:
        if c.get("gdp_level") not in ("podregion", "podregion_share") or not isinstance(c.get("gdp_estimated"), bool) or (
                (c["gdp_level"] == "podregion") == c["gdp_estimated"]):
            r.fail(f"{what}: gdp needs gdp_level podregion|podregion_share and a bool gdp_estimated (true for podregion_share)")


def _check_city_view(r: Report, what: str, c: dict, ctx: dict | None, ids: set, town: bool = False) -> None:
    fp = c.get("footprint")
    if not (isinstance(fp, list) and fp and all(is_int(v) for v in fp) and fp == sorted(set(fp))):
        r.fail(f"{what}: footprint must be a non-empty sorted list of distinct cell ints")
    else:
        if c.get("cell") not in fp:
            r.fail(f"{what}: footprint does not include the city's own cell {c.get('cell')}")
        owner = ctx["owner"] if ctx else None
        spits = ctx.get("spits", set()) if ctx else set()
        if owner and any(not 0 <= v < ctx["n"] or (owner[v] < 0 and v not in spits) for v in fp):
            r.fail(f"{what}: footprint has cells that are neither Polish land nor spits")
    cs = c.get("counties")
    if not (isinstance(cs, list) and all(isinstance(g, str) and TERYT_GMINA.fullmatch(g) for g in cs)):
        r.fail(f"{what}: counties must be a list of 7-digit TERYT gmina codes")
    ps = c.get("pop_series")
    if town and fp != [c.get("cell")]:
        r.fail(f"{what}: a town's footprint is [cell]")
    if ps is not None and not (isinstance(ps, dict) and ps and all(re.fullmatch(r"\d{4}", str(y)) for y in ps)
                               and all(v is None or (is_num(v) and v > 0) for v in ps.values())):
        r.fail(f"{what}: pop_series must be null or {{year: positive number|null}}")
    peers, n_peers = c.get("peers"), min(PEERS, len(ids) - 1)
    if not (isinstance(peers, list) and len(peers) == n_peers and len(set(peers)) == len(peers)
            and c.get("id") not in peers and set(peers) <= ids):
        r.fail(f"{what}: peers must be {n_peers} distinct other ids of the same tier, got {peers!r}"[:200])


def _check_city_ranks(r: Report, cities: list, keys: list) -> None:
    def value(c, k):
        if k == "gdp_per_capita":
            return c["gdp"] / c["population"] if is_num(c.get("gdp")) and is_num(c.get("population")) and c["population"] else None
        return c.get(k) if k in CITY_RANK_BASE else (c.get("yields") or {}).get(k)

    rows = [c for c in cities if isinstance(c, dict)]
    bad = [c.get("id") for c in rows if not isinstance(c.get("ranks"), dict) or set(c["ranks"]) != set(keys)]
    if bad:
        r.fail(f"cities.json ranks: must have exactly {keys} ({_sample(bad)})")
        return
    for k in keys:
        ranked = [(c["ranks"][k], value(c, k), c.get("id")) for c in rows]
        mismatch = [i for rk, v, i in ranked if (rk is None) != (v is None)]
        have = sorted((rk, v) for rk, v, _ in ranked if is_int(rk) and is_num(v))
        if mismatch:
            r.fail(f"cities.json ranks.{k}: rank and value disagree on null for {_sample(mismatch)}")
        if [rk for rk, _ in have] != list(range(1, len(have) + 1)):
            r.fail(f"cities.json ranks.{k}: not a permutation of 1..{len(have)}")
        elif any(have[i][1] < have[i + 1][1] - 1e-9 * abs(have[i + 1][1]) for i in range(len(have) - 1)):
            r.fail(f"cities.json ranks.{k}: rank order does not follow the value (1 = highest)")


def check_states(r: Report, states, ctx: dict | None, yield_keys=YIELD_KEYS) -> None:
    if not isinstance(states, list) or not states:
        r.fail("states.json: expected a non-empty list")
        return
    fails_before = r.count("FAIL")
    if ctx and [s.get("fips") for s in states] != [s.get("fips") for s in ctx["states"]]:
        r.fail("states.json: not in the same order (fips) as world.json states")
    for s in states:
        what = f"states.json {s.get('abbr') if isinstance(s, dict) else s!r}"
        if not need_keys(r, what, s, ["fips", "abbr", "name", "ranks"] + ECON_KEYS):
            continue
        _check_econ(r, what, s, yield_keys)
        if not (isinstance(s["fips"], str) and TERYT_WOJ.fullmatch(s["fips"])):
            r.fail(f"{what}: fips must be a 2-digit TERYT string")
        ranks = s["ranks"]
        if not isinstance(ranks, dict) or set(ranks) != set(yield_keys) or not all(v is None or (is_int(v) and 1 <= v <= len(states)) for v in ranks.values()):
            r.fail(f"{what}: ranks must be {{yieldKey: 1..{len(states)}}} for exactly {list(yield_keys)}, got {ranks!r}"[:240])
        lab = s.get("label")
        if lab is not None and not (isinstance(lab, dict) and all(is_num(lab.get(k)) for k in ("x", "y", "angle", "size"))):
            r.fail(f"{what}: label must be {{x, y, angle, size}} numbers")
        land = s.get("land", "missing")
        if land is not None and not (isinstance(land, dict) and set(land) == set(PCT_KEYS)
                                     and all(is_num(v) and 0 <= v <= 1 for v in land.values())
                                     and sum(land.values()) <= 1 + 0.01 * len(PCT_KEYS)):
            r.fail(f"{what}: land must be null or {{{', '.join(PCT_KEYS)}}} 0..1 fractions, got {land!r}"[:240])
        _check_energy(r, what, s.get("energy", "missing"))
        if r.count("FAIL") - fails_before > 20:
            r.fail("states.json: too many errors, stopping")
            return
    _check_ranks(r, states, yield_keys)
    if r.count("FAIL") == fails_before:
        r.ok(f"states.json: {len(states)} states, ranks are 1..N permutations ordered by yield")


def _check_energy(r: Report, what: str, e) -> None:
    if e is None:
        return
    if not need_keys(r, f"{what} energy", e, ["unit", "total", "by_type", "sites", "note"]):
        return
    bt, st = e["by_type"], e["sites"]
    if e["unit"] != "MW" or not isinstance(e["note"], str) or not e["note"]:
        r.fail(f"{what} energy: unit must be 'MW' and note a non-empty string")
    if not (isinstance(bt, dict) and isinstance(st, dict) and set(bt) == set(st)
            and all(is_num(v) and v >= 0 for v in bt.values()) and all(is_int(v) and v >= 0 for v in st.values())):
        r.fail(f"{what} energy: by_type/sites must be {{type: MW >= 0}} / {{type: count}} with the same keys")
    elif not is_num(e["total"]) or abs(e["total"] - sum(bt.values())) > 1:
        r.fail(f"{what} energy: total {e['total']!r} != sum of by_type {sum(bt.values())}")
    elif any((bt[k] > 0) != (st[k] > 0) for k in bt):
        r.fail(f"{what} energy: MW and site counts disagree on which types are present")


def _check_ranks(r: Report, states: list, yield_keys) -> None:
    rows = [s for s in states if isinstance(s, dict) and isinstance(s.get("ranks"), dict) and isinstance(s.get("yields"), dict)]
    for k in yield_keys:
        ranked = [(s["ranks"].get(k), s["yields"].get(k), s.get("abbr")) for s in rows]
        mismatch = [a for rk, y, a in ranked if (rk is None) != (y is None)]
        have = sorted((rk, y, a) for rk, y, a in ranked if is_int(rk) and is_num(y))
        if mismatch:
            r.fail(f"states.json ranks.{k}: rank and yield disagree on null for {_sample(mismatch)}")
        if [rk for rk, _, _ in have] != list(range(1, len(have) + 1)):
            r.fail(f"states.json ranks.{k}: not a permutation of 1..{len(have)}")
        elif any(have[i][1] < have[i + 1][1] for i in range(len(have) - 1)):
            r.fail(f"states.json ranks.{k}: rank order does not follow the yield (1 = largest)")


def check_nation(r: Report, nat) -> list[str]:
    if not need_keys(r, "nation.json", nat, ["vintage", "year", "gdp_vintage", "nation", "yields", "industries"]):
        return [y.get("key") for y in nat.get("yields", []) if isinstance(y, dict)] if isinstance(nat, dict) else YIELD_KEYS
    fails_before = r.count("FAIL")
    if not isinstance(nat["vintage"], str) or not is_int(nat["year"]):
        r.fail("nation.json: vintage must be a string and year an int")
    if nat.get("currency") != "PLN":
        r.fail(f"nation.json: currency must be 'PLN', got {nat.get('currency')!r}")
    if not (isinstance(nat.get("population_date"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", nat["population_date"])):
        r.fail("nation.json: population_date must be a YYYY-MM-DD string")
    if nat["gdp_vintage"] is not None and not isinstance(nat["gdp_vintage"], str):
        r.fail("nation.json: gdp_vintage must be a string or null")
    keys = []
    for y in nat["yields"]:
        if not need_keys(r, f"nation.json yield {y.get('key') if isinstance(y, dict) else y!r}", y,
                         ["key", "icon", "emoji", "label", "color", "unit", "description"]):
            continue
        keys.append(y["key"])
        if y["unit"] not in ("workers", "PLN") or not COLOR.match(str(y["color"])):
            r.fail(f"nation.json yield {y['key']}: unit must be workers|PLN and color #hex")
    if not isinstance(nat["industries"], dict) or not all(isinstance(v, str) for v in nat["industries"].values()):
        r.fail("nation.json: industries must be {key: label}")
    if need_keys(r, "nation.json nation", nat["nation"], ECON_KEYS):
        _check_econ(r, "nation.json nation", nat["nation"], keys)
    if r.count("FAIL") == fails_before:
        r.ok(f"nation.json: {nat['vintage']}, yields {keys}")
    return keys


def check_lenses(r: Report, doc, ctx: dict | None, source_ids: set | None) -> None:
    if not need_keys(r, "lenses.json", doc, ["vintage", "groups", "lenses"]):
        return
    fails_before = r.count("FAIL")
    groups = {g.get("id") for g in doc["groups"] if isinstance(g, dict) and "name" in g}
    if len(groups) != len(doc["groups"]):
        r.fail("lenses.json groups: every group needs id and name")
    ids = Counter(l.get("id") for l in doc["lenses"] if isinstance(l, dict))
    if any(k > 1 for k in ids.values()):
        r.fail(f"lenses.json: duplicate lens ids {[i for i, k in ids.items() if k > 1]}")
    keys = ["id", "group", "name", "icon", "emoji", "unit", "format", "scale", "domain", "ramp", "higher_is", "source", "description",
            "values", "year", "level", "note"]
    deferred = doc.get("deferred", [])
    if not (isinstance(deferred, list) and all(isinstance(d, dict) and isinstance(d.get("id"), str) and isinstance(d.get("reason"), str)
                                               and d["reason"] for d in deferred)):
        r.fail("lenses.json deferred: must be a list of {id, reason}")
        deferred = []
    clash = sorted(ids.keys() & {d.get("id") for d in deferred if isinstance(d, dict)})
    if clash:
        r.fail(f"lenses.json: lenses both built and deferred: {clash}")
    for lens in doc["lenses"]:
        what = f"lenses.json {lens.get('id') if isinstance(lens, dict) else lens!r}"
        if not need_keys(r, what, lens, keys):
            continue
        if lens["group"] not in groups:
            r.fail(f"{what}: unknown group {lens['group']!r}")
        if lens["level"] not in LEVELS_OK or not (is_int(lens["year"]) or (isinstance(lens["year"], str) and lens["year"])):
            r.fail(f"{what}: level must be one of {sorted(LEVELS_OK)} and year an int or string, got {lens['level']!r}/{lens['year']!r}")
        if not (lens["note"] is None or isinstance(lens["note"], str)) or (lens["level"] in ("powiat", "podregion") and not lens["note"]):
            r.fail(f"{what}: note must be a string (required when the level is powiat or podregion)")
        if lens["format"] not in LENS_FORMATS or lens["scale"] not in LENS_SCALES or lens["higher_is"] not in HIGHER_IS:
            r.fail(f"{what}: format/scale/higher_is must be one of {sorted(LENS_FORMATS)}/{sorted(LENS_SCALES)}/{sorted(HIGHER_IS)}")
        d = lens["domain"]
        if not (isinstance(d, list) and len(d) == 2 and all(is_num(v) for v in d) and d[0] < d[1]) or (lens["scale"] == "log" and d[0] <= 0):
            r.fail(f"{what}: domain must be [lo, hi] with lo < hi (lo > 0 for log): {d!r}")
        if not (isinstance(lens["ramp"], list) and len(lens["ramp"]) >= 2 and all(COLOR.match(str(c)) for c in lens["ramp"])):
            r.fail(f"{what}: ramp must be ≥2 #hex colours")
        if source_ids is not None and lens["source"] not in source_ids:
            r.warn(f"{what}: source {lens['source']!r} is not in sources.json")
        if lens["format"] == "category":
            _check_categories(r, what, lens)
        elif "categories" in lens:
            r.fail(f"{what}: categories is only for format 'category'")
        vals = lens["values"]
        if ctx is None:
            continue
        if not isinstance(vals, list) or len(vals) != ctx["n"]:
            r.fail(f"{what}: values must have {ctx['n']} entries, got {len(vals) if isinstance(vals, list) else type(vals).__name__}")
            continue
        bad = [i for i, v in enumerate(vals) if v is not None and not is_num(v)]
        if bad:
            r.fail(f"{what}: {len(bad)} values are neither number nor null (cells {_sample(bad)})")
        if ctx["owner"]:
            off = [i for i, v in enumerate(vals) if v is not None and ctx["owner"][i] < 0]
            if off:
                r.fail(f"{what}: {len(off)} values on non-Polish cells (must be null)")
        if lens["format"] == "pct" and any(is_num(v) and not -1e-9 <= v <= 1 + 1e-9 for v in vals):
            r.fail(f"{what}: format pct but some values are outside 0..1 (pct lenses are fractions)")
        if lens["format"] == "category":
            n = len(lens["categories"]) if isinstance(lens.get("categories"), list) else 0
            if any(is_num(v) and not (is_int(v) and 0 <= v < n) for v in vals):
                r.fail(f"{what}: category values must be integer indices into categories (0..{n - 1}) or null")
    if r.count("FAIL") == fails_before:
        r.ok(f"lenses.json: {len(doc['lenses'])} lenses in {len(groups)} groups, {len(deferred)} deferred ({doc['vintage']})")


def _check_categories(r: Report, what: str, lens: dict) -> None:
    cats = lens.get("categories")
    if not (isinstance(cats, list) and len(cats) >= 2
            and all(isinstance(c, dict) and {"id", "name", "color"} <= c.keys() and COLOR.match(str(c["color"])) for c in cats)):
        r.fail(f"{what}: format category needs categories: [{{id, name, color}}] (≥2, #hex colours)")
        return
    n = len(cats)
    if [str(c).lower() for c in lens["ramp"]] != [str(c["color"]).lower() for c in cats]:
        r.fail(f"{what}: ramp must list the categories' colours in order")
    if lens["scale"] != "linear" or lens["domain"] != [0, n - 1]:
        r.fail(f"{what}: a categorical lens needs scale 'linear' and domain [0, {n - 1}]")
    if len({c["id"] for c in cats}) != n:
        r.fail(f"{what}: duplicate category ids")


def check_resources(r: Report, doc, ctx: dict | None, source_ids: set | None, city_ids: set | None = None) -> None:
    if not need_keys(r, "resources.json", doc, ["types", "items"]):
        return
    fails_before = r.count("FAIL")
    types = {}
    for t in doc["types"]:
        what = f"resources.json type {t.get('id') if isinstance(t, dict) else t!r}"
        if not need_keys(r, what, t, ["id", "name", "category", "emoji", "icon", "color", "unit", "description", "source"]):
            continue
        types[t["id"]] = t
        if t["category"] not in RESOURCE_CATEGORIES or not COLOR.match(str(t["color"])):
            r.fail(f"{what}: category must be {sorted(RESOURCE_CATEGORIES)} and color #hex")
        if t.get("class") not in RESOURCE_CLASSES:
            r.fail(f"{what}: class must be one of {sorted(RESOURCE_CLASSES)}")
        if source_ids is not None and t["source"] not in source_ids:
            r.warn(f"{what}: source {t['source']!r} is not in sources.json")
    abbrs = {s.get("abbr") for s in ctx["states"] if isinstance(s, dict)} if ctx and ctx["states"] else None
    bad_type, bad_shape, outside, bad_place = Counter(), 0, 0, 0
    for it in doc["items"]:
        if not isinstance(it, dict) or not {"type", "name", "x", "y", "cell", "value", "detail", "state", "cbsa"} <= it.keys():
            bad_shape += 1
            continue
        if it["type"] not in types:
            bad_type[it["type"]] += 1
        if (it["state"] is not None and abbrs is not None and it["state"] not in abbrs) or not (
                it["cbsa"] is None or (city_ids is None and isinstance(it["cbsa"], str)) or (city_ids and it["cbsa"] in city_ids)):
            bad_place += 1
        if not (is_num(it["x"]) and is_num(it["y"]) and is_int(it["cell"])) or (it["value"] is not None and not is_num(it["value"])):
            bad_shape += 1
        elif ctx and (not 0 <= it["cell"] < ctx["n"] or not (0 <= it["x"] <= (ctx["width"] or math.inf) and 0 <= it["y"] <= (ctx["height"] or math.inf))):
            outside += 1
    if bad_shape:
        r.fail(f"resources.json: {bad_shape} items malformed (need type, name, x, y, cell, value number|null, detail, state, cbsa)")
    if bad_place:
        r.fail(f"resources.json: {bad_place} items with a state that is not a world.json abbr or a cbsa that is not a cities.json id")
    _check_resource_summary(r, doc.get("summary"), types, [it for it in doc["items"] if isinstance(it, dict)])
    if bad_type:
        r.fail(f"resources.json: items with unknown types {dict(bad_type)}")
    if outside:
        r.warn(f"resources.json: {outside} items outside the map")
    if r.count("FAIL") == fails_before:
        per = Counter(it.get("type") for it in doc["items"] if isinstance(it, dict))
        r.ok(f"resources.json: {len(types)} types, {len(doc['items'])} items ({_sample(f'{k} {v}' for k, v in per.most_common())})")


def _check_resource_summary(r: Report, summary, types: dict, items: list) -> None:
    if not need_keys(r, "resources.json summary", summary, ["note", "national", "states"]):
        return
    expect_n: dict = defaultdict(lambda: [0, 0, 0])
    expect_s: dict = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    for it in items:
        has = is_num(it.get("value"))
        for row in [expect_n[it.get("type")]] + ([expect_s[it["state"]][it.get("type")]] if it.get("state") else []):
            row[0] += 1
            row[1] += it["value"] if has else 0
            row[2] += has

    def same(what, got, want, t):
        if not (isinstance(got, dict) and {"count", "value", "unit"} <= got.keys()):
            return f"{what}: needs count, value, unit"
        if got["count"] != want[0] or (types.get(t) and got["unit"] != types[t]["unit"]):
            return f"{what}: count/unit {got['count']}/{got['unit']!r} do not match the items ({want[0]})"
        if want[2] == 0 or (t in NOT_ADDITIVE and got["value"] is None):
            return None if got["value"] is None else f"{what}: value must be null when no item has a value"
        if not is_num(got["value"]) or abs(got["value"] - want[1]) > 1:
            return f"{what}: value {got['value']!r} != sum of item values {round(want[1])}"
        return None

    errs = []
    nat = summary["national"]
    if not isinstance(nat, dict) or set(nat) != set(types):
        errs.append(f"national must have exactly the types {sorted(types)}")
    else:
        errs += [e for t in types if (e := same(f"national.{t}", nat[t], expect_n[t], t))]
    st = summary["states"]
    if not isinstance(st, dict) or set(st) != set(expect_s):
        errs.append(f"states must have exactly the states with items {sorted(expect_s)}")
    else:
        for a, rows in expect_s.items():
            if not isinstance(st[a], dict) or set(st[a]) != set(rows):
                errs.append(f"states.{a}: types {sorted(st[a]) if isinstance(st[a], dict) else st[a]!r} != {sorted(rows)}")
                continue
            errs += [e for t in rows if (e := same(f"states.{a}.{t}", st[a][t], rows[t], t))]
    for e in errs[:5]:
        r.fail(f"resources.json summary {e}")


def check_counties(r: Report, doc, ctx: dict | None, city_ids: set | None, source_ids: set | None = None) -> None:
    if not need_keys(r, "counties.json", doc, ["vintage", "fields", "columns", "rows"]):
        return
    fails_before = r.count("FAIL")
    fields, cols, rows = doc["fields"], doc["columns"], doc["rows"]
    fkeys = ["key", "label", "format", "unit", "higher_is", "source", "description", "year", "level", "estimated"]
    if not (isinstance(fields, list) and all(isinstance(f, dict) and set(fkeys) <= f.keys() for f in fields)):
        r.fail(f"counties.json fields: each needs {', '.join(fkeys)}")
        return
    if [f["key"] for f in fields] != cols:
        r.fail("counties.json: fields[].key must equal columns, in order")
        return
    bad = [f["key"] for f in fields if f["format"] not in COUNTY_FORMATS or f["higher_is"] not in HIGHER_IS]
    if bad:
        r.fail(f"counties.json fields: bad format/higher_is for {_sample(bad)} (formats {sorted(COUNTY_FORMATS)})")
    bad = [f["key"] for f in fields if f["level"] not in LEVELS_OK or not isinstance(f["estimated"], bool)
           or not (is_int(f["year"]) or (isinstance(f["year"], str) and f["year"]))
           or (source_ids is not None and f["source"] not in source_ids)]
    if bad:
        r.fail(f"counties.json fields: level/year/estimated/source invalid for {_sample(bad)}")
    missing = [k for k in COUNTY_COLUMNS if k not in cols]
    if missing:
        r.fail(f"counties.json: missing columns {missing}")
        return
    if not isinstance(rows, list) or any(not isinstance(row, list) or len(row) != len(cols) for row in rows):
        r.fail(f"counties.json: rows must be lists of {len(cols)} values")
        return
    fmt = {f["key"]: f["format"] for f in fields}
    abbrs = {s.get("abbr") for s in ctx["states"] if isinstance(s, dict)} if ctx and ctx["states"] else None
    errs = Counter()
    for row in rows:
        rec = dict(zip(cols, row))
        for k, v in rec.items():
            if v is None:
                continue
            if fmt[k] == "text":
                if not isinstance(v, str):
                    errs[f"{k} not text"] += 1
            elif not is_num(v) or (fmt[k] == "pct" and not 0 <= v <= 1) or (k in ("population", "land_km2", "density") and v < 0):
                errs[f"{k} out of range"] += 1
        if not (isinstance(rec["geoid"], str) and TERYT_GMINA.fullmatch(rec["geoid"])):
            errs["geoid not 7 digits"] += 1
        elif not (isinstance(rec["powiat"], str) and TERYT_POWIAT.fullmatch(rec["powiat"]) and rec["geoid"].startswith(rec["powiat"])):
            errs["powiat not the 4-digit prefix of geoid"] += 1
        if rec["city"] is None or (city_ids is not None and rec["city"] not in city_ids):
            errs["city missing or not a cities.json city id"] += 1
        if rec["type"] not in COUNTY_TYPES:
            errs["type not urban|rural|urban_rural"] += 1
        if abbrs is not None and rec["state"] not in abbrs:
            errs["state not a world.json abbr"] += 1
        if rec["cell"] is not None and (not is_int(rec["cell"]) or (ctx and not 0 <= rec["cell"] < ctx["n"])):
            errs["cell out of range"] += 1
    if errs:
        r.fail(f"counties.json: {dict(errs)}")
    if ctx and ctx["counties"]:
        want = [c.get("geoid") for c in ctx["counties"] if isinstance(c, dict)]
        if [row[cols.index("geoid")] for row in rows] != want:
            r.fail("counties.json: rows must be world.json counties, in the same order")
        elif [row[cols.index("powiat")] for row in rows] != [c.get("powiat") for c in ctx["counties"]]:
            r.fail("counties.json: powiat column differs from world.json counties")
    if r.count("FAIL") == fails_before:
        r.ok(f"counties.json: {len(rows)} counties × {len(cols)} columns ({doc['vintage']})")


def check_metros(r: Report, doc, cities) -> set | None:
    if not need_keys(r, "metros.json", doc, ["version", "vintage", "sources", "rule", "metros"]):
        return None
    fails_before = r.count("FAIL")
    city_ids = {c.get("id") for c in cities if isinstance(c, dict) and c.get("tier") == "city"} if isinstance(cities, list) else None
    ids = []
    for m in doc["metros"]:
        what = f"metros.json {m.get('id') if isinstance(m, dict) else m!r}"
        if not need_keys(r, what, m, ["id", "name", "core", "members", "population", "gdp", "gdp_estimated", "fua_population", "ratio", "flag"]):
            continue
        ids.append(m["id"])
        if not (isinstance(m["id"], str) and METRO_ID.fullmatch(m["id"])):
            r.fail(f"{what}: id must be PL + 3 digits")
        mem = m["members"]
        if not (isinstance(mem, list) and mem and mem[0] == m["core"] and len(set(mem)) == len(mem)
                and all(isinstance(p, str) and TERYT_POWIAT.fullmatch(p) for p in mem)) or (
                city_ids is not None and not set(mem) <= city_ids):
            r.fail(f"{what}: members must be distinct city ids, core first")
        if m["flag"] not in (None, "ratio_out_of_range") or (m["ratio"] is not None and not is_num(m["ratio"])):
            r.fail(f"{what}: flag null|ratio_out_of_range and ratio a number")
        elif (m["flag"] is not None) != (is_num(m["ratio"]) and not 0.8 <= m["ratio"] <= 1.25):
            r.fail(f"{what}: flag must be set exactly when ratio is below 0.8 or above 1.25")
        if not is_num(m["population"]) or m["population"] <= 0 or not isinstance(m["gdp_estimated"], bool):
            r.fail(f"{what}: population > 0 and gdp_estimated bool")
    if len(set(ids)) != len(ids):
        r.fail("metros.json: duplicate ids")
    if r.count("FAIL") == fails_before:
        r.ok(f"metros.json: {len(ids)} metropolises")
    return set(ids)


PL_PATHS: dict[str, list[str]] = {
    "lenses.json": ["groups[].name", "lenses[].name", "lenses[].unit", "lenses[].description", "lenses[].note",
                    "lenses[].categories[].name", "lenses[].categories[].description", "deferred[].reason"],
    "nation.json": ["yields[].label", "yields[].description", "yields[].unit", "indicators[].label", "indicators[].unit",
                    "indicators[].note", "industries{}", "rules{}"],
    "world.json": ["tables.water[].name", "tables.water[].rule", "tables.relief[].name", "tables.relief[].rule",
                   "tables.cover[].name", "tables.cover[].rule", "tables.notes{}"],
    "cities.json": ["[].full"],
    "metros.json": ["rule"],
    "states.json": ["[].energy.note"],
    "counties.json": ["fields[].label", "fields[].unit", "fields[].description", "fields[].note"],
    "resources.json": ["class_rule", "types[].name", "types[].unit", "types[].description", "items[].detail", "summary.note",
                       "summary.output_rule"],
    "regions.json": ["rule"],
    "infrastructure.json": ["rules{}", "road_classes[].name", "rail_tiers[].name", "hubs{}"],
    "sources.json": ["[].title", "[].publisher", "[].description", "[].license", "[].used_for[]", "[].attribution"],
    "citizens.json": ["rows{}", "groups.*[].label", "rule.text"],
    "districts.json": ["rule.text", "rule.site_note", "catalog[].name", "catalog[].description", "catalog[].caveat",
                       "catalog[].site_rule", "catalog[].sub{}", "catalog[].badge.label", "catalog[].badge.labels{}",
                       "cities.*.districts[].site_source_name", "cities.*.badge.label", "cities.*.badge.text", "metros.*.badge.label", "metros.*.badge.text"],
    "trade.json": ["rule", "path_note", "unit_label", "links_note", "rail.rule", "rail.unit_label", "rail.note"],
    "military.json": ["rule", "caveats", "rules{}", "kinds[].name", "components[].name", "installations[].name_note"],
    "wonders.json": ["rules[].text", "categories[].name", "categories[].description", "wonders[].note"],
    "disasters.json": ["psp.rule", "psp.unit_label", "psp.types[].name", "imgw.rule", "imgw.unit_label", "imgw.types[].name"],
    "accuracy.json": ["tests[].name", "tests[].description", "tests[].threshold", "tests[].exceptions[].reason",
                      "tests[].values.definition_note", "tests[].values.rule", "tests[].values.sums[].name",
                      "tests[].values.places[].name"],
    "finance.json": ["rules[].text", "divisions.*.name", "cit.caption", "cit.empty", "cit.zero", "cit.state_label"],
    "neighbours.json": ["countries[].name", "rules{}"],
}

PL_PATHS_NOTE_ONLY: set[tuple[str, str]] = set()


def _pl_tokens(path: str) -> list[str]:
    out = []
    for part in path.split("."):
        if part.endswith("[]") and part != "[]":
            out += [part[:-2], "[]"]
        else:
            out.append(part)
    return out


def pl_targets(doc, path: str):
    toks = _pl_tokens(path)
    kind = "str"
    if toks[-1] == "[]":
        kind, toks = "list", toks[:-1]
    elif toks[-1].endswith("{}"):
        kind, toks[-1] = "map", toks[-1][:-2]
    field, walk = toks[-1], toks[:-1]
    nodes = [("", doc)]
    for t in walk:
        nxt = []
        for where, node in nodes:
            if t == "[]":
                if isinstance(node, list):
                    nxt += [(f"{where}[{i}]", x) for i, x in enumerate(node)]
            elif t == "*":
                if isinstance(node, dict):
                    nxt += [(f"{where}.{k}", x) for k, x in node.items()]
            elif isinstance(node, dict) and node.get(t) is not None:
                nxt.append((f"{where}.{t}" if where else t, node[t]))
        nodes = nxt
    for where, node in nodes:
        if isinstance(node, dict):
            yield (f"{where}.{field}" if where else field), node, field, kind


def _filled(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _pl_problem(base, pl, kind: str) -> str | None:
    if kind == "str":
        have, want = _filled(pl), _filled(base)
    elif kind == "list":
        have = isinstance(pl, list) and bool(pl) and all(_filled(x) for x in pl)
        want = isinstance(base, list) and bool(base)
        if want and have and len(pl) != len(base):
            have = False
        if not want:
            have = isinstance(pl, list) and bool(pl)
    else:
        have = isinstance(pl, dict) and bool(pl) and all(_filled(x) for x in pl.values())
        want = isinstance(base, dict) and bool(base)
        if want and have and set(pl) != set(base):
            have = False
        if not want:
            have = isinstance(pl, dict) and bool(pl)
    if want and not have:
        return "missing"
    if have and not want:
        return "orphan"
    return None


def check_texts(r: Report, name: str, doc) -> None:
    if doc is None:
        return
    for path in PL_PATHS.get(name, []):
        n = {"missing": 0, "orphan": 0}
        first: dict[str, str] = {}
        seen = same = 0
        for where, parent, field, kind in pl_targets(doc, path):
            base, pl = parent.get(field), parent.get(field + "_pl")
            bad = _pl_problem(base, pl, kind)
            if bad:
                n[bad] += 1
                first.setdefault(bad, where)
            elif kind == "str" and _filled(base):
                seen += 1
                same += pl == base and len(base) > 12
        soft = (name, path) in PL_PATHS_NOTE_ONLY
        for bad, why in (("missing", "has no Polish text"), ("orphan", "has a Polish text but an empty base")):
            if n[bad]:
                (r.note if soft else r.fail)(f"{name}: {path} (_pl): {n[bad]} {why} (first: {first[bad]})")
        if same:
            r.note(f"{name}: {path} (_pl): {same} of {seen} equal the English text (untranslated?)")


def check_sources(r: Report, doc) -> set | None:
    if not isinstance(doc, list):
        r.fail("sources.json: expected a list")
        return None
    fails_before = r.count("FAIL")
    keys = ["id", "title", "publisher", "homepage", "license", "attribution", "description", "used_for", "vintage", "files"]
    ids = set()
    for s in doc:
        what = f"sources.json {s.get('id') if isinstance(s, dict) else s!r}"
        if not need_keys(r, what, s, keys):
            continue
        if s["id"] in ids:
            r.fail(f"{what}: duplicate id")
        if not (isinstance(s["license"], str) and s["license"].strip()):
            r.fail(f"{what}: license is required")
        if not (s["attribution"] is None or (isinstance(s["attribution"], str) and s["attribution"].strip())):
            r.fail(f"{what}: attribution must be a non-empty string or null")
        if s["id"] == "pl_clc" and not s["attribution"]:
            r.fail(f"{what}: pl_clc must carry the GIOŚ attribution sentence")
        ids.add(s["id"])
        bad = [f for f in s["files"] if not isinstance(f, dict) or not {"file", "url", "retrieved", "sha256", "bytes"} <= f.keys()]
        if bad:
            r.fail(f"{what}: {len(bad)} file entries lack file/url/retrieved/sha256/bytes")
        if not s["files"]:
            r.warn(f"{what}: no files cited (not fetched yet?)")
    if r.count("FAIL") == fails_before:
        r.ok(f"sources.json: {len(doc)} sources, {sum(len(s['files']) for s in doc if isinstance(s, dict))} files")
    return ids


def quality_cities(r: Report, ctx: dict, cities: list) -> None:
    owner, spits = ctx["owner"], ctx.get("spits", set())
    if owner:
        wet = [c["name"] for c in cities if is_int(c.get("cell")) and 0 <= c["cell"] < ctx["n"]
               and owner[c["cell"]] < 0 and c["cell"] not in spits]
        (r.warn if wet else r.ok)(f"cities on cells that are neither Polish land nor spits: {len(wet)}" + (f" ({_sample(wet, 8)})" if wet else ""))
        on_spits = sum(1 for c in cities if is_int(c.get("cell")) and 0 <= c["cell"] < ctx["n"] and owner[c["cell"]] < 0 and c["cell"] in spits)
        r.note(f"cities on spit cells: {on_spits}")
    by_cell = defaultdict(list)
    for c in cities:
        by_cell[c.get("cell")].append(c)
    crowded = {cell: cs for cell, cs in by_cell.items() if len(cs) > 1}
    unflagged = {cell: cs for cell, cs in crowded.items() if not all(c.get("shared_cell") is True for c in cs[1:])}
    flagged = sum(1 for c in cities if c.get("shared_cell") is True)
    stray = [c.get("name") for c in cities if c.get("shared_cell") is True and len(by_cell[c.get("cell")]) < 2]
    r.note(f"cities with shared_cell: {flagged}")
    (r.warn if unflagged or stray else r.ok)(
        f"cells holding more than one city without shared_cell: {len(unflagged)}"
        + (f" ({_sample(['+'.join(str(c.get('name')) for c in cs) for cs in unflagged.values()], 6)})" if unflagged else "")
        + (f"; shared_cell on a city alone in its cell: {_sample(stray)}" if stray else ""))


def quality_null_yields(r: Report, name: str, rows: list) -> None:
    nulls, zeros = Counter(), Counter()
    for row in rows:
        for k, v in (row.get("yields") or {}).items():
            if v is None:
                nulls[k] += 1
            elif v == 0:
                zeros[k] += 1
    r.note(f"{name} null yields: {dict(nulls) or 'none'}")
    if zeros:
        r.warn(f"{name} yields exactly 0 (a stand-in for unknown?): {dict(zeros)}")


def quality_growth(r: Report, name: str, rows: list) -> None:
    have = [row["growth"] for row in rows if is_num(row.get("growth"))]
    if not rows:
        return
    years = next((row.get("growth_years") for row in rows if row.get("growth_years")), None)
    span = f" {years[0]}→{years[1]}" if isinstance(years, list) and len(years) == 2 else ""
    rng = f", range {min(have):+.1%} … {max(have):+.1%}" if have else ""
    r.note(f"{name} growth{span}: {len(have)} of {len(rows)} have a rate{rng}")


def quality_rivers(r: Report, ctx: dict) -> None:
    W, H = ctx["width"], ctx["height"]
    if not (is_num(W) and is_num(H)):
        return
    outside_all, stray = [], 0
    for rv in ctx["rivers"]:
        pts = rv.get("pts") if isinstance(rv, dict) else None
        if not isinstance(pts, list):
            continue
        inside = [0 <= pts[j] <= W and 0 <= pts[j + 1] <= H for j in range(0, len(pts) - 1, 2)]
        if not any(inside):
            outside_all.append(rv.get("name"))
        stray += inside.count(False)
    if outside_all:
        r.warn(f"rivers entirely outside the map: {len(outside_all)} ({_sample(outside_all)})")
    elif stray:
        r.warn(f"rivers: {stray} vertices outside the map (contract says clipped)")
    else:
        r.ok(f"rivers: all {len(ctx['rivers'])} inside the map")


def quality_lens_nulls(r: Report, ctx: dict, lenses: dict) -> None:
    if not ctx["owner"]:
        return
    us = [i for i, o in enumerate(ctx["owner"]) if o >= 0]
    for lens in lenses.get("lenses", []):
        vals = lens.get("values") if isinstance(lens, dict) else None
        if not isinstance(vals, list) or len(vals) != ctx["n"] or not us:
            continue
        share = sum(1 for i in us if vals[i] is None) / len(us)
        (r.warn if share > LENS_NULL_WARN else r.ok)(f"lens {lens.get('id')}: {share:.1%} of {len(us)} Polish land cells are null (warn above {LENS_NULL_WARN:.0%})")


GUS_POPULATION = 37_242_958
GUS_WORKING = 15_099_918
GUS_GDP_MLN = 3_669_531
GUS_FOREST_PCT = 29.6
FOREST_TOLERANCE_PP = 3.0
TOWN_MAX_KM = 8.7
HEX_AREA_KM2 = 1.5 * math.sqrt(3) * GRID.radius ** 2
PLACE_RINGS = 2
PLACE_PEAK_KM = 15.0


KNOWN_PLACE_GAPS: dict[str, str] = {}


def _interim_data(interim_dir: Path, name: str):
    try:
        return json.loads((Path(interim_dir) / f"{name}.json").read_text())["data"]
    except (OSError, ValueError, KeyError):
        return None


def is_polish_dataset(docs: dict) -> bool:
    w = docs.get("world.json")
    g = w.get("grid") if isinstance(w, dict) else None
    return (isinstance(g, dict) and (g.get("cols"), g.get("rows"), g.get("radius")) == (GRID.cols, GRID.rows, GRID.radius)
            and isinstance(docs.get("cities.json"), list) and sum(c.get("tier") == "city" for c in docs["cities.json"]) > 300)


def gminas_without_hex(world: dict, counties: dict | None) -> list[tuple[str, str, str]]:
    held = {i for i in world["county"] if i >= 0}
    area = {}
    if counties:
        cols = counties["columns"]
        area = {r[cols.index("geoid")]: r[cols.index("land_km2")] for r in counties["rows"]}
    out = []
    for i, g in enumerate(world["counties"]):
        if i in held:
            continue
        a = area.get(g["geoid"])
        if a is None:
            reason = "area unknown"
        elif a < HEX_AREA_KM2:
            reason = f"smaller than one hex ({HEX_AREA_KM2:.0f} km2); every hex it touches is held by a bigger gmina"
        else:
            reason = "larger than one hex, but each hex centre inside it is held by a neighbouring gmina"
        out.append((g["geoid"], g["name"], reason))
    return out


def town_positions(world: dict, cities: list, towns: list) -> dict:
    seats, plain = defaultdict(list), {}
    for c in cities:
        if c.get("tier") == "city":
            seats[c["seat"]].append(c)
        elif c.get("tier") == "town":
            plain[c["id"]] = c
    powiat_of = [g["powiat"] for g in world["counties"]]
    fips = [s["fips"] for s in world["states"]]
    res = {"n": 0, "unmatched": [], "far": [], "other_powiat": [], "other_voivodeship": [], "max_km": 0.0}
    for t in towns:
        b = next((c for c in seats.get(t["gmina"], []) if c["seat_name"] == t["name"]), None) or plain.get(t["gmina"])
        if b is None:
            res["unmatched"].append(t["name"])
            continue
        res["n"] += 1
        x, y = PROJECTION(t["lon"], t["lat"])
        cx, cy = GRID.center(*GRID.col_row(b["cell"]))
        d = math.hypot(x - cx, y - cy)
        res["max_km"] = max(res["max_km"], d)
        if d > TOWN_MAX_KM:
            res["far"].append((t["name"], round(d, 1), b["placement"]))
        ci, o = world["county"][b["cell"]], world["owner"][b["cell"]]
        if o >= 0 and fips[o] != t["state_fips"]:
            res["other_voivodeship"].append((t["name"], b["placement"], fips[o], t["state_fips"]))
        if o >= 0 and ci >= 0 and powiat_of[ci] != t["powiat"]:
            res["other_powiat"].append((t["name"], b["placement"], powiat_of[ci], t["powiat"]))
    return res


def forest_by_voivodeship(world: dict) -> tuple[dict, float]:
    f, owner = world["pct"]["forest"], world["owner"]
    per = defaultdict(list)
    for v, o in zip(f, owner):
        if o >= 0:
            per[o].append(v)
    allv = [v for vs in per.values() for v in vs]
    return ({world["states"][o]["abbr"]: sum(vs) / len(vs) for o, vs in sorted(per.items())}, sum(allv) / len(allv))


def _rings(cell: int, k: int = PLACE_RINGS) -> set[int]:
    seen = {cell}
    for _ in range(k):
        seen |= {m for c in list(seen) for m in GRID.neighbours(c)}
    return seen


def _place(id, kind, name, name_pl, **params):
    return {"id": id, "kind": kind, "name": name, "name_pl": name_pl, **params}


def _river_places(river: str, river_pl: str, cities: list[str]) -> list[dict]:
    return [_place(f"river-{river.lower()}-{c.lower().replace(' ', '-')}", "river_city", f"{river} passes {c}",
                   f"{river_pl} płynie przez {c}", river=river, city=c) for c in cities]


def _road_places(ref: str, cities: list[str]) -> list[dict]:
    return [_place(f"road-{ref.lower()}-{c.lower().replace(' ', '-')}", "road_city", f"{ref} passes {c}",
                   f"{ref} biegnie przez {c}", ref=ref, city=c) for c in cities]


PLACES: list[dict] = [
    _place("hel", "spit", "Hel is a spit hex with water on both sides", "Hel to heks mierzei z wodą po obu stronach",
           lon=18.80, lat=54.608),
    _place("vistula-spit", "spit", "The Vistula Spit is a spit hex with water on both sides",
           "Mierzeja Wiślana to heks mierzei z wodą po obu stronach", lon=19.30, lat=54.355),
    _place("lagoon-vistula", "water", "Vistula Lagoon is water", "Zalew Wiślany to woda",
           pts=[(19.50, 54.40), (19.70, 54.38)]),
    _place("lagoon-szczecin", "water", "Szczecin Lagoon is water", "Zalew Szczeciński to woda",
           pts=[(14.20, 53.85), (14.40, 53.75)]),
    _place("lake-sniardwy", "lake", "Śniardwy is a lake hex and a named lake", "Śniardwy to heks jeziora z nazwą",
           lon=21.74, lat=53.75, lake="Śniardwy"),
    _place("peaks-rysy", "peaks", "Rysy area has Polish peak hexes", "Okolice Rysów mają polskie heksy szczytów",
           lon=20.088, lat=49.179, min_elev=2000),
    _place("peaks-sniezka", "peaks", "Śnieżka area has Polish peak hexes", "Okolice Śnieżki mają polskie heksy szczytów",
           lon=15.740, lat=50.736, min_elev=1400),
    *_river_places("Wisła", "Wisła", ["Kraków", "Warszawa", "Toruń", "Gdańsk", "Sandomierz", "Płock", "Włocławek",
                                     "Grudziądz", "Tczew"]),
    *_river_places("Odra", "Odra", ["Wrocław", "Szczecin", "Opole", "Racibórz", "Głogów"]),
    *_river_places("Warta", "Warta", ["Poznań"]),
    *_river_places("Bug", "Bug", ["Wyszków"]),
    *_road_places("A1", ["Gdańsk", "Toruń", "Łódź", "Częstochowa"]),
    *_road_places("A2", ["Poznań", "Łódź", "Warszawa"]),
    *_road_places("A4", ["Wrocław", "Opole", "Katowice", "Kraków", "Rzeszów"]),
    *_road_places("S7", ["Kielce", "Warszawa"]),
    *_road_places("S8", ["Białystok"]),
    _place("tricity", "separate_banners", "Gdańsk, Gdynia and Sopot have three separate banners",
           "Gdańsk, Gdynia i Sopot mają trzy osobne banery", cities=["Gdańsk", "Gdynia", "Sopot"]),
    _place("wawel", "landmark", "Wawel lies in the Kraków hex", "Wawel leży w heksie Krakowa",
           city="Kraków", lon=19.9354, lat=50.0540, wonder="unesco-29"),
    _place("jasna-gora", "landmark", "Jasna Góra lies in the Częstochowa hex", "Jasna Góra leży w heksie Częstochowy",
           city="Częstochowa", lon=19.0977, lat=50.8122, wonder="monument_1994-8406"),
    _place("old-town-warsaw", "landmark", "The Warsaw Old Town lies in the Warszawa hex", "Stare Miasto w Warszawie leży w heksie Warszawy",
           city="Warszawa", lon=21.0122, lat=52.2497, wonder="unesco-30"),
    _place("malbork", "landmark", "Malbork Castle lies in the Malbork hex", "Zamek w Malborku leży w heksie Malborka",
           city="Malbork", lon=19.0285, lat=54.0397, wonder="unesco-847"),
    _place("okecie", "airport", "Okęcie airport sits on the airport hex", "Lotnisko Okęcie leży w heksie lotniska",
           airport="EPWA", lon=20.9671, lat=52.1657, city_id="1465"),
    _place("port-gdansk", "port_water", "The port of Gdańsk touches the water", "Port Gdańsk graniczy z wodą", port="gdansk"),
    _place("port-gdynia", "port_water", "The port of Gdynia touches the water", "Port Gdynia graniczy z wodą", port="gdynia"),
    _place("belchatow", "resource", "Bełchatów lignite lies in the Bełchatów powiat", "Węgiel brunatny Bełchatowa leży w powiecie bełchatowskim",
           rtype="lignite", prefix="Bełchatów-pole Bełchatów", city="Bełchatów"),
    _place("kghm", "resource_state", "KGHM copper lies in Dolnośląskie", "Miedź KGHM leży na Dolnym Śląsku",
           rtype="copper", state="DS", at_least=2),
    _place("tatra", "park", "The Tatra National Park lies in the Tatra powiat", "Tatrzański Park Narodowy leży w powiecie tatrzańskim",
           wonder="national_park-tatrzanski", powiat="1217"),
    _place("drawsko", "range", "The Drawsko training range lies in the Drawsko Pomorskie powiat",
           "Poligon Drawsko leży w powiecie drawskim", range_name="Drawsko", city="Drawsko Pomorskie"),
]


def _cell_at(lon, lat) -> int:
    return GRID.cell_at(*PROJECTION(lon, lat))


def _city_by_name(docs: dict) -> dict:
    return {c["name"]: c for c in docs["cities.json"] if c.get("tier") == "city"}


def _spit(docs, lon, lat):
    w = docs["world.json"]
    cell = _cell_at(lon, lat)
    cx, cy = GRID.center(*GRID.col_row(cell))
    vec = [(GRID.center(*GRID.col_row(n))[0] - cx, GRID.center(*GRID.col_row(n))[1] - cy)
           for n in GRID.neighbours(cell) if w["water"][n] in (1, 2)]
    both = any(a[0] * b[0] + a[1] * b[1] < 0 for i, a in enumerate(vec) for b in vec[i + 1:])
    spit = cell in {s["cell"] for s in w.get("spits") or []}
    return spit and w["owner"][cell] == -1 and both, f"cell={cell} spit={spit} water_neighbours={len(vec)}"


def _water(docs, pts):
    w = docs["world.json"]
    cells = [_cell_at(*p) for p in pts]
    return all(w["water"][c] > 0 and w["owner"][c] == -1 for c in cells), f"cells={cells}"


def _lake(docs, lon, lat, lake):
    w = docs["world.json"]
    cell = _cell_at(lon, lat)
    named = any(l["name"] == lake for l in w["lakes"])
    return w["water"][cell] == 3 and named, f"cell={cell} water={w['water'][cell]} named={named}"


def _peaks(docs, lon, lat, min_elev):
    w = docs["world.json"]
    rx, ry = PROJECTION(lon, lat)
    peaks = [i for i in range(GRID.size) if w["owner"][i] >= 0 and w["relief"][i] == 3
             and math.hypot(GRID.center(*GRID.col_row(i))[0] - rx, GRID.center(*GRID.col_row(i))[1] - ry) <= PLACE_PEAK_KM]
    top = max((w["elev_max"][i] for i in peaks), default=0)
    return bool(peaks) and top >= min_elev, f"peak_hexes={len(peaks)} within_km={PLACE_PEAK_KM:.0f} highest_m={top}"


def _river_city(docs, river, city):
    w, c = docs["world.json"], _city_by_name(docs).get(city)
    cells = {GRID.cell_at(p[i], p[i + 1]) for r in w["rivers"] if r["name"] == river for p in [r["pts"]] for i in range(0, len(p), 2)}
    return c is not None and bool(_rings(c["cell"]) & cells), f"banner_cell={c and c['cell']}"


def _road_city(docs, ref, city):
    infra, c = docs.get("infrastructure.json"), _city_by_name(docs).get(city)
    if not infra:
        return None, "infrastructure.json missing"
    road = {x for a, b, _cls, r in infra["roads"] if r == ref for x in (a, b)}
    return c is not None and bool(_rings(c["cell"]) & road), f"banner_cell={c and c['cell']}"


def _separate_banners(docs, cities):
    tri = [_city_by_name(docs).get(n) for n in cities]
    return (all(tri) and len({c["cell"] for c in tri}) == len(tri) and not any(c.get("shared_cell") for c in tri),
            f"cells={[c and c['cell'] for c in tri]}")


def _landmark(docs, city, lon, lat, wonder):
    wonders, c = docs.get("wonders.json"), _city_by_name(docs).get(city)
    if not wonders:
        return None, "wonders.json missing"
    wc = {x["id"]: x["cell"] for x in wonders["wonders"]}.get(wonder)
    here = _cell_at(lon, lat)
    return c is not None and c["cell"] == here == wc, f"site={here} banner={c and c['cell']} wonder={wc}"


def _airport(docs, airport, lon, lat, city_id):
    infra, districts = docs.get("infrastructure.json"), docs.get("districts.json")
    if not infra:
        return None, "infrastructure.json missing"
    air = next((a for a in infra["airports"] if a["id"] == airport), None)
    dist = None
    if districts:
        dist = next((d["cell"] for d in districts["cities"][city_id]["districts"] if d["id"] == "aerodrome"), None)
    here = _cell_at(lon, lat)
    return air is not None and air["cell"] == here and dist in (None, here), f"site={here} airport={air and air['cell']} district={dist}"


def _port_water(docs, port):
    infra, w = docs.get("infrastructure.json"), docs["world.json"]
    p = next((x for x in (infra or {}).get("ports", []) if x["id"] == port), None)
    if infra is None:
        return None, "infrastructure.json missing"
    wet = [n for n in GRID.neighbours(p["cell"]) if w["water"][n] in (1, 2)] if p else []
    return bool(wet), f"cell={p and p['cell']} water_neighbours={len(wet)}"


def _resource(docs, rtype, prefix, city):
    res, c = docs.get("resources.json"), _city_by_name(docs).get(city)
    if not res:
        return None, "resources.json missing"
    hits = [i for i in res["items"] if i["type"] == rtype and i["name"].startswith(prefix)]
    return c is not None and any(i["city"] == c["id"] for i in hits), f"items={len(hits)} powiat={c and c['id']}"


def _resource_state(docs, rtype, state, at_least):
    res = docs.get("resources.json")
    if not res:
        return None, "resources.json missing"
    n = sum(1 for i in res["items"] if i["type"] == rtype and i["state"] == state)
    return n >= at_least, f"items={n} required={at_least}"


def _park(docs, wonder, powiat):
    wonders = docs.get("wonders.json")
    if not wonders:
        return None, "wonders.json missing"
    x = next((x for x in wonders["wonders"] if x["id"] == wonder), None)
    return x is not None and x["county"][:4] == powiat, f"county={x and x['county']}"


def _range(docs, range_name, city):
    mil, c = docs.get("military.json"), _city_by_name(docs).get(city)
    if not mil:
        return None, "military.json missing"
    r = next((i for i in mil["installations"] if i["kind"] == "range" and i["name"] == range_name), None)
    return c is not None and r is not None and r.get("city") == c["id"], f"powiat={r and r.get('city')}"


PLACE_CHECKS = {"spit": _spit, "water": _water, "lake": _lake, "peaks": _peaks, "river_city": _river_city,
                "road_city": _road_city, "separate_banners": _separate_banners, "landmark": _landmark,
                "airport": _airport, "port_water": _port_water, "resource": _resource,
                "resource_state": _resource_state, "park": _park, "range": _range}


def check_places(docs: dict) -> list[dict]:
    out = []
    for p in PLACES:
        params = {k: v for k, v in p.items() if k not in ("id", "kind", "name", "name_pl")}
        ok, detail = PLACE_CHECKS[p["kind"]](docs, **params)
        out.append({"id": p["id"], "name": p["name"], "name_pl": p["name_pl"], "ok": ok, "detail": detail})
    return out


def named_places(docs: dict) -> list[tuple[str, bool, str]]:
    return [(p["name"], bool(p["ok"]), p["detail"]) for p in check_places(docs) if p["ok"] is not None]


RESULT_LEVEL = {"pass": "PASS", "pass_with_exceptions": "PASS", "warn": "WARN", "fail": "FAIL"}
BANNER_POWIAT_MAX = 100
BANNER_VOIVODESHIP_MAX = 20
KNOWN_FOREST_EXCEPTIONS = ("LB", "MA", "PK", "PM", "ZP")
EXPECTED_UNITS = (16, 380, 2479)
EXPECTED_TOWNS = 1026
EXPECTED_EXACT_GDP = 6


def _verdict(failed: bool, exceptions: list, warned: bool = False) -> str:
    return "fail" if failed else "warn" if warned else "pass_with_exceptions" if exceptions else "pass"


def judge_sums(sums: list) -> tuple[str, list[dict]]:
    exc = [{"item": name, "reason": "sum_rounding", "value": round(abs(ours - expected), 6)}
           for name, ours, expected, _src, tol in sums if 0 < abs(ours - expected) <= tol]
    return _verdict(any(abs(o - e) > tol for _n, o, e, _s, tol in sums), exc), exc


def judge_forest(rows: list, known=KNOWN_FOREST_EXCEPTIONS, tol=FOREST_TOLERANCE_PP) -> tuple[str, list[dict]]:
    out = {a for a, o, g in rows if abs(o - g) > tol}
    exc = [{"item": a, "reason": "forest_definition", "value": round(o - g, 1)} for a, o, g in rows if a in out]
    return _verdict(bool(out - set(known)), exc, warned=bool(set(known) - out)), exc


def accuracy_tests(docs: dict, interim_dir: Path, rep: dict | None = None) -> list[dict]:
    rep = rep or accuracy_report(docs, interim_dir)
    tests = []

    def add(id, result, checked, exceptions=(), **values):
        tests.append({"id": id, "result": result, "checked": checked, "exceptions": list(exceptions), "values": values})

    def skipped(id, source):
        add(id, "warn", None, skipped=source)

    u = rep["units"]
    got = (u["voivodeships"], u["powiats"], u["gminas"])
    no_hex = [{"item": f"{g} {n}", "reason": "no_hex_small" if r.startswith("smaller") else "no_hex_held" if r.startswith("larger")
               else "no_hex_unknown"} for g, n, r in rep["no_hex"]]
    add("complete_units", _verdict(got != EXPECTED_UNITS, no_hex), u["gminas"], no_hex, **u)
    t = rep["towns"]
    if t is None:
        skipped("town_positions", "pl_towns")
        skipped("banner_powiat", "pl_towns")
    else:
        add("town_positions", _verdict(t["n"] != EXPECTED_TOWNS or bool(t["unmatched"]) or bool(t["far"]), []), t["n"],
            max_km=round(t["max_km"], 2), threshold_km=TOWN_MAX_KM, unmatched=len(t["unmatched"]), farther=len(t["far"]),
            in_own_powiat=t["n"] - len(t["other_powiat"]))
        exc = [{"item": x[0], "reason": "other_powiat"} for x in t["other_powiat"]]
        bad = len(exc) > BANNER_POWIAT_MAX or len(t["other_voivodeship"]) > BANNER_VOIVODESHIP_MAX
        add("banner_powiat", _verdict(bad, exc), t["n"], exc, other_voivodeship=len(t["other_voivodeship"]))
    sums = [s for s in rep["sums"] if not s[0].startswith("forest")]
    result, exc = judge_sums(sums)
    add("control_sums", result, len(sums), exc,
        sums=[{"name": n, "ours": round(o, 1), "expected": e, "source": s, "tolerance": tol} for n, o, e, s, tol in sums])
    f = rep.get("forest_gus")
    if f is None:
        skipped("forest_share", "pl_lesistosc")
    else:
        result, exc = judge_forest([(a, o, g) for a, o, g in f])
        nat_ok = abs(rep["forest"]["country"] - GUS_FOREST_PCT) <= FOREST_TOLERANCE_PP
        add("forest_share", "fail" if not nat_ok else result, len(f), exc, tolerance_pp=FOREST_TOLERANCE_PP,
            country=round(rep["forest"]["country"], 1), country_gus=GUS_FOREST_PCT,
            voivodeships=[{"abbr": a, "ours_pct": round(o, 1), "gus_pct": round(g, 1), "diff_pp": round(o - g, 1)} for a, o, g in f])
    places = check_places(docs)
    have = [p for p in places if p["ok"] is not None]
    failing = [p for p in have if not p["ok"]]
    exc = [{"item": p["name"], "reason": "place_gap"} for p in failing if p["name"] in KNOWN_PLACE_GAPS]
    unknown = [p for p in failing if p["name"] not in KNOWN_PLACE_GAPS]
    add("named_places", _verdict(bool(unknown) or len(have) != len(places), exc), len(have), exc,
        places=[{k: p[k] for k in ("id", "name", "name_pl", "ok", "detail")} for p in have])
    cities = [c for c in docs["cities.json"] if c.get("tier") == "city"]
    low = [c for c in cities if c.get("production_lower_bound")]
    add("withheld_production", "pass_with_exceptions" if low else "pass", len(cities),
        [{"item": c["name"], "reason": "withheld_sections"} for c in low], count=len(low))
    est = [c for c in cities if c.get("gdp_estimated")]
    exact = [c for c in cities if c.get("gdp") is not None and c.get("gdp_estimated") is False and c.get("gdp_level") == "podregion"]
    nation = docs.get("nation.json") or {}
    ok = len(exact) == EXPECTED_EXACT_GDP and len(est) + len(exact) == len(cities)
    add("estimated_gdp", _verdict(not ok, []), len(cities), estimated=len(est), exact=len(exact),
        exact_names=[c["name"] for c in exact], rule=(nation.get("rules") or {}).get("gdp"),
        rule_pl=(nation.get("rules_pl") or {}).get("gdp"))
    return tests


def _test_summary(t: dict) -> str:
    v = t["values"]
    n = len(t["exceptions"])
    if "skipped" in v:
        return f"not checked, interim {v['skipped']} is not cached"
    extra = {
        "complete_units": lambda: f"{v['voivodeships']} voivodeships, {v['powiats']} powiats, {v['gminas']} gminas (expected 16, 380, 2479)",
        "town_positions": lambda: f"max {v['max_km']} km from the PRNG point (limit {TOWN_MAX_KM}), {v['farther']} farther, {v['unmatched']} unmatched",
        "banner_powiat": lambda: f"{v['other_voivodeship']} of them in another voivodeship (border hexes belong to the gmina holding their centre)",
        "control_sums": lambda: "; ".join(f"{s['name']} {s['ours']:,.0f} vs {s['expected']:,.0f}" for s in v["sums"]),
        "forest_share": lambda: (f"country {v['country']} % vs GUS {v['country_gus']} %, tolerance {v['tolerance_pp']} pp; "
                                 + ", ".join(f"{x['abbr']} {x['diff_pp']:+.1f}" for x in v["voivodeships"])),
        "named_places": lambda: "; ".join(p["name"] for p in v["places"] if not p["ok"]),
        "withheld_production": lambda: f"{v['count']} powiats hold a lower bound",
        "estimated_gdp": lambda: f"{v['estimated']} estimated by rule, {v['exact']} exact podregions",
    }.get(t["id"], lambda: "")()
    return f"{t['checked']} checked, {n} exceptions" + (f"; {extra}" if extra else "")


def accuracy_lines(tests: list[dict]) -> list[tuple[str, str]]:
    out = []
    for t in tests:
        skip = "skipped" in t["values"]
        out.append(("NOTE" if skip else RESULT_LEVEL[t["result"]], f"{t['id']}: {t['result']}: {_test_summary(t)}"))
        if t["exceptions"] and not skip:
            out.append(("NOTE", f"{t['id']}: exceptions: " + ", ".join(str(e["item"]) for e in t["exceptions"][:8])
                        + (f", and {len(t['exceptions']) - 8} more" if len(t["exceptions"]) > 8 else "")))
    return out


def accuracy_report(docs: dict, interim_dir: Path) -> dict:
    w, cities = docs["world.json"], docs["cities.json"]
    counties = docs.get("counties.json")
    rep: dict = {"units": {"voivodeships": len(w["states"]), "powiats": len({g["powiat"] for g in w["counties"]}),
                           "gminas": len(w["counties"])}}
    rep["no_hex"] = gminas_without_hex(w, counties)
    towns = _interim_data(interim_dir, "pl_towns")
    rep["towns"] = town_positions(w, cities, towns["towns"]) if towns else None
    sums = []
    pop = _interim_data(interim_dir, "pl_gus_ludnosc")
    if counties and pop:
        i = counties["columns"].index("population")
        sums.append(("gmina population = Poland", sum(r[i] for r in counties["rows"]), pop["national"]["population"],
                     "GUS Ludność, stan 30.06.2026", 0))
    work = _interim_data(interim_dir, "pl_gus_praca")
    sums.append(("working residents, sum of 380 powiats", sum(c["employed"] or 0 for c in cities if c.get("tier") == "city"),
                 GUS_WORKING, "GUS Tabl. 26, XII 2025", 0))
    if work:
        sums.append(("working residents, GUS powiat rows", sum(p["total"] for p in work["powiats"].values()),
                     work["poland_total"], "GUS Tabl. 26 (pl_gus_praca)", 0))
    dbw = _interim_data(interim_dir, "pl_dbw")
    if dbw:
        pods = sum(p["gdp_mln_pln"] for p in dbw["gdp"]["podregion"].values())
        sums.append(("GDP of 73 podregions, mln PLN", pods, dbw["gdp"]["national"]["gdp_mln_pln"], "GUS DBW 2024", 5))
        sums.append(("GDP of 380 powiats, mln PLN", sum(c["gdp"] or 0 for c in cities if c.get("tier") == "city") / 1e6, pods,
                     "podregions (pl_dbw)", 0))
    per, nat = forest_by_voivodeship(w)
    rep["forest"] = {"voivodeships": per, "country": nat}
    sums.append(("forest share of Polish hexes, %", round(nat, 1), GUS_FOREST_PCT, "GUS Leśnictwo 2025 (national)", FOREST_TOLERANCE_PP))
    rep["sums"] = sums
    gus, states = _interim_data(interim_dir, "pl_lesistosc"), docs.get("states.json")
    rep["forest_gus"] = ([(s["abbr"], s["land"]["forest"] * 100, gus["voivodeships"][s["fips"]]) for s in states]
                         if gus and isinstance(states, list) and len(states) == 16 else None)
    rep["places"] = named_places(docs)
    return rep


def check_accuracy(r: Report, web_dir: Path, interim_dir: Path, docs: dict) -> None:
    r.section("accuracy checks")
    for name in ("infrastructure.json", "wonders.json", "districts.json", "military.json"):
        docs.setdefault(name, _load_optional(web_dir, name))
    for level, msg in accuracy_lines(accuracy_tests(docs, interim_dir)):
        r._add(level, msg)


def _load(r: Report, web_dir: Path, name: str, required: bool):
    p = web_dir / name
    if not p.exists():
        (r.fail if required else r.note)(f"{name}: missing" + ("" if required else " (optional, skipped)"))
        return None
    try:
        return json.loads(p.read_text())
    except ValueError as exc:
        r.fail(f"{name}: invalid JSON ({exc})")
        return None


def _load_optional(web_dir: Path, name: str):
    try:
        return json.loads((web_dir / name).read_text())
    except (OSError, ValueError):
        return None


LEVELS = ("PASS", "NOTE", "WARN", "FAIL")


def builder_checks() -> list[tuple[str, object]]:
    import importlib
    import pkgutil

    from . import build as build_pkg

    out = []
    for m in sorted(pkgutil.iter_modules(build_pkg.__path__), key=lambda m: m.name):
        mod = importlib.import_module(f"{build_pkg.__name__}.{m.name}")
        fn = getattr(mod, "check", None)
        if callable(fn):
            out.append((m.name, fn))
    return out


def run_builder_checks(r: Report, web_dir: Path, checks=None) -> None:
    checks = builder_checks() if checks is None else checks
    if not checks:
        return
    r.section("builder checks")
    for name, fn in checks:
        try:
            lines = fn(web_dir) or []
        except Exception as exc:
            r.fail(f"{name}: check() raised {type(exc).__name__}: {exc}")
            continue
        for item in lines:
            try:
                level, msg = item
            except (TypeError, ValueError):
                r.fail(f"{name}: check() returned {item!r}, expected (level, message)")
                continue
            level = str(level).upper()
            if level not in LEVELS:
                r.fail(f"{name}: unknown level {level!r} for: {msg}")
                continue
            r._add(level, f"{name}: {msg}")


def run(web_dir: Path = WEB_DATA, interim_dir: Path = INTERIM, quiet: bool = False, builder_checks_=None) -> Report:
    r = Report(quiet)
    r.section("contracts (docs/DATA_CONTRACTS.md v2)")
    docs = {name: _load(r, web_dir, name, True) for name in REQUIRED}
    docs.update({name: _load(r, web_dir, name, False) for name in OPTIONAL})
    ctx = check_world(r, docs["world.json"], web_dir) if docs["world.json"] is not None else None
    if ctx is not None:
        ctx["spits"] = {sp["cell"] for sp in docs["world.json"].get("spits") or [] if isinstance(sp, dict) and is_int(sp.get("cell"))}
    source_ids = check_sources(r, docs["sources.json"]) if docs["sources.json"] is not None else None
    yield_keys = check_nation(r, docs["nation.json"]) if docs["nation.json"] is not None else YIELD_KEYS
    city_ids = None
    metro_ids = check_metros(r, docs["metros.json"], docs["cities.json"]) if docs["metros.json"] is not None else None
    if docs["cities.json"] is not None:
        check_cities(r, docs["cities.json"], ctx, yield_keys, metro_ids)
        if isinstance(docs["cities.json"], list):
            city_ids = {c.get("id") for c in docs["cities.json"] if isinstance(c, dict) and c.get("tier") == "city"}
    if docs["states.json"] is not None:
        check_states(r, docs["states.json"], ctx, yield_keys)
    if docs["lenses.json"] is not None:
        check_lenses(r, docs["lenses.json"], ctx, source_ids)
    if docs["resources.json"] is not None:
        check_resources(r, docs["resources.json"], ctx, source_ids, city_ids)
    if docs["counties.json"] is not None:
        check_counties(r, docs["counties.json"], ctx, city_ids, source_ids)
    check_growth(r, docs)
    r.section("Polish texts (_pl)")
    before = r.count("FAIL")
    for name in PL_PATHS:
        doc = docs[name] if name in docs else _load_optional(web_dir, name)
        check_texts(r, name, doc)
    if r.count("FAIL") == before:
        r.ok("every listed _pl text is present and has a base")

    r.section("data quality")
    if ctx is None:
        r.note("world.json unusable; skipping the data-quality report")
        run_builder_checks(r, web_dir, builder_checks_)
        return r
    if isinstance(docs["lenses.json"], dict):
        quality_lens_nulls(r, ctx, docs["lenses.json"])
    if isinstance(docs["cities.json"], list):
        cities = [c for c in docs["cities.json"] if isinstance(c, dict)]
        quality_cities(r, ctx, cities)
        only = [c for c in cities if c.get("tier") == "city"]
        quality_null_yields(r, "cities", only)
        quality_growth(r, "cities", only)
    if isinstance(docs["states.json"], list):
        states = [s for s in docs["states.json"] if isinstance(s, dict)]
        quality_null_yields(r, "states", states)
        quality_growth(r, "states", states)
    quality_rivers(r, ctx)
    if is_polish_dataset(docs):
        check_accuracy(r, web_dir, interim_dir, docs)
    run_builder_checks(r, web_dir, builder_checks_)
    return r


def main(web_dir: Path = WEB_DATA, interim_dir: Path = INTERIM) -> int:
    r = run(web_dir, interim_dir)
    print(f"\ncheck: {r.count('PASS')} pass, {r.count('WARN')} warn, {r.count('FAIL')} fail")
    return 1 if r.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
