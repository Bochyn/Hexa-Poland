from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web

REQUIRES = ["pl_bdoo", "pl_gus_transport", "ourairports", "gisco_ports", "world.json"]
PRODUCES = ["infrastructure.json"]

SAMPLE_KM = 4.0
SITE_RINGS = 2
ROAD_CLASSES = [{"id": "motorway", "name": "Motorway", "name_pl": "Autostrada"},
                {"id": "expressway", "name": "Expressway", "name_pl": "Droga ekspresowa"},
                {"id": "national", "name": "National road", "name_pl": "Droga krajowa"}]
CLASS_INDEX = {"A": 0, "S": 1, "DK": 2}
RAIL_TIERS = [{"id": "main", "name": "Main line", "name_pl": "Linia główna"},
              {"id": "secondary", "name": "Secondary line", "name_pl": "Linia pozostała"}]
HUBS = {"L": "Large hub", "M": "Medium hub", "S": "Small hub"}
HUBS_PL = {"L": "Duży węzeł lotniczy", "M": "Średni węzeł lotniczy", "S": "Mały węzeł lotniczy"}
HUB_L, HUB_M = 0.01, 0.001

E_ROUTES = {
    "E28": [6, 7, 22], "E30": [2], "E40": [4], "E65": [3], "E67": [8, 61], "E75": [1], "E77": [7],
    "E261": [5, 12, 15], "E371": [19], "E372": [17, 12], "E373": [12, 17], "E462": [1, 52, 86],
}

RULES = {
    "roads": "BDOO national roads in operation (managed nationally), sampled every 4 km and snapped to hex-centre "
             "links. Class 0: autostrada (A). Class 1: droga ekspresowa (S). Class 2: every other national road (DK). "
             "Where several routes share a link the lowest class wins, then the lowest number. A European number "
             "(E77, E28 ...) is replaced by the national number it overlaps in the same hexes, among the numbers of "
             "that E-road (a fixed list kept with the build), else by the first one listed; a segment whose number is not "
             "a national one has no name.",
    "rail": "BDOO railway lines in operation, standard and broad gauge, sampled every 4 km and snapped to hex-centre links. "
            "Tier 0 (main line): two or more tracks and electrified. Tier 1: every other line.",
    "ports": "The seaports of at least 100 thousand tonnes in GUS Transport 2025 (7), placed at the GISCO 2013 port point of "
             "the port, on the nearest Polish land hex within two hexes.",
    "airports": "The 15 civil airports of GUS Transport 2025, placed at the OurAirports reference point of the airport. "
                "Hub class by share of all their passengers: L from 1%, M from 0.1%, S below. Cargo has no data where GUS "
                "reports none.",
}
RULES_PL = {
    "roads": "Krajowe drogi BDOO w eksploatacji (zarządzane krajowo), próbkowane co 4 km i przypisane do odcinków "
             "łączących środki heksów. Klasa 0: autostrada (A). Klasa 1: droga ekspresowa (S). Klasa 2: każda inna droga "
             "krajowa (DK). Gdy kilka tras biegnie tym samym odcinkiem, wygrywa niższa klasa, a potem niższy numer. Numer "
             "europejski (E77, E28 ...) zastępuje się numerem krajowym, z którym pokrywa się w tych samych heksach, spośród "
             "numerów tej drogi E (stała lista prowadzona przy budowie danych), a jeśli takiego nie ma, pierwszym z listy; odcinek, którego "
             "numer nie jest krajowy, nie ma nazwy.",
    "rail": "Linie kolejowe BDOO w eksploatacji, normalnotorowe i szerokotorowe, próbkowane co 4 km i przypisane do odcinków "
            "łączących środki heksów. Poziom 0 (linia główna): dwa lub więcej torów i zelektryfikowana. Poziom 1: każda inna "
            "linia.",
    "ports": "Porty morskie z przeładunkiem co najmniej 100 tys. ton wg GUS Transport 2025 (7), umieszczone w punkcie portu "
             "z wykazu portów GISCO z 2013 r., na najbliższym polskim heksie lądowym w odległości do dwóch heksów.",
    "airports": "15 cywilnych lotnisk z GUS Transport 2025, umieszczonych w punkcie referencyjnym lotniska z OurAirports. "
                "Klasa węzła według udziału we wszystkich pasażerach: L od 1%, M od 0,1%, S poniżej. Ładunek nie ma danych, gdy GUS "
                "nie podaje ładunków.",
}


def _axial(grid: HexGrid, cell: int) -> tuple[int, int]:
    col, row = grid.col_row(cell)
    return col - (row - (row & 1)) // 2, row


def _from_axial(grid: HexGrid, q: int, r: int) -> int:
    col = q + (r - (r & 1)) // 2
    if 0 <= col < grid.cols and 0 <= r < grid.rows:
        return grid.index(col, r)
    return -1


def hex_distance(grid: HexGrid, a: int, b: int) -> int:
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    return (abs(q1 - q2) + abs(r1 - r2) + abs((q1 + r1) - (q2 + r2))) // 2


def hex_walk(grid: HexGrid, a: int, b: int) -> list[int]:
    n = hex_distance(grid, a, b)
    if n <= 1:
        return [a, b] if a != b else [a]
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    out = []
    for i in range(n + 1):
        t = i / n
        x = q1 + (q2 - q1) * t + 1e-6
        z = r1 + (r2 - r1) * t + 1e-6
        y = -x - z
        rx, ry, rz = round(x), round(y), round(z)
        dx, dy, dz = abs(rx - x), abs(ry - y), abs(rz - z)
        if dx > dy and dx > dz:
            rx = -ry - rz
        elif dy <= dz:
            rz = -rx - ry
        c = _from_axial(grid, rx, rz)
        if c >= 0 and (not out or out[-1] != c):
            out.append(c)
    return out


def sample_cells(grid: HexGrid, pts: list[tuple[float, float]], keep=None) -> list[list[int]]:
    runs, run = [], []

    def add(x, y):
        nonlocal run
        if keep is not None and not keep(x, y):
            if len(run) > 1:
                runs.append(run)
            run = []
            return
        c = grid.cell_at(x, y)
        if c < 0:
            return
        if not run or run[-1] != c:
            run.append(c)

    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        steps = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / SAMPLE_KM))
        for i in range(steps):
            t = i / steps
            add(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
    if pts:
        add(*pts[-1])
    if len(run) > 1:
        runs.append(run)
    return runs


def straighten(grid: HexGrid, run: list[int]) -> list[int]:
    out = []
    for c in run:
        while len(out) >= 2 and c in grid.neighbours(out[-2]):
            out.pop()
        if not out or out[-1] != c:
            out.append(c)
    return out


def links_of(grid: HexGrid, run: list[int]) -> list[tuple[int, int]]:
    out = []
    run = straighten(grid, [c for path in ([run[0]], *(hex_walk(grid, a, b)[1:] for a, b in zip(run, run[1:])))
                            for c in path])
    for a, b in zip(run, run[1:]):
        path = hex_walk(grid, a, b)
        for u, v in zip(path, path[1:]):
            if u != v:
                out.append((u, v) if u < v else (v, u))
    return out


def route_key(name: str) -> tuple:
    digits = "".join(ch for ch in name if ch.isdigit())
    return (len(digits) or 9, int(digits) if digits else 999, name)


def route_label(cls: str, number: str | None) -> str | None:
    if not number:
        return None
    if re.fullmatch(r"[AS]\d{1,3}", number):
        return number
    if re.fullmatch(r"\d{1,3}", number):
        return {"S": f"S{number}", "DK": f"DK {number}"}.get(cls)
    return None


def resolve_e(number: str, overlap: dict) -> int | None:
    allowed = E_ROUTES.get(number)
    if not allowed:
        return None
    return max(allowed, key=lambda n: (overlap.get(str(n), 0), -allowed.index(n)))


def _bare(number: str | None) -> str | None:
    m = re.fullmatch(r"(?:[ASE]*)?(\d{1,3})", number or "")
    return None if not number or number.startswith("E") or not m else m.group(1)


def build_roads(grid, proj, owner, roads):
    runs_of = []
    seen = defaultdict(Counter)
    for f in roads:
        pts = [proj(lon, lat) for lon, lat in f["coords"]]
        links = set()
        for run in sample_cells(grid, pts):
            for a, b in links_of(grid, run):
                if owner[a] == -2 or owner[b] == -2 or (owner[a] < 0 and owner[b] < 0):
                    continue
                links.add((a, b))
        runs_of.append(links)
        bare = _bare(f["number"])
        if bare:
            for l in links:
                seen[l][bare] += 1
    cls_of, names = {}, defaultdict(set)
    for f, links in zip(roads, runs_of):
        cls = CLASS_INDEX[f["class"]]
        if f["number"] and f["number"].startswith("E"):
            counts = Counter()
            for l in links:
                counts.update(seen[l])
            n = resolve_e(f["number"], counts)
            name = None if n is None else route_label(f["class"], f"{'A' if f['class'] == 'A' else ''}{n}")
        else:
            name = route_label(f["class"], f["number"])
        for l in links:
            if cls < cls_of.get(l, 9):
                cls_of[l] = cls
                names[l] = set()
            if cls == cls_of[l] and name:
                names[l].add(name)
    return [[a, b, cls, min(names[(a, b)], key=route_key) if names[(a, b)] else None]
            for (a, b), cls in sorted(cls_of.items())]


def rail_tier(tracks: int | None, electrified: bool) -> int:
    return 0 if tracks is not None and tracks >= 2 and electrified else 1


def build_rail(grid, proj, owner, rail):
    tier_of = {}
    for f in rail:
        tier = rail_tier(f["tracks"], f["electrified"])
        pts = [proj(lon, lat) for lon, lat in f["coords"]]
        for run in sample_cells(grid, pts):
            for a, b in links_of(grid, run):
                if owner[a] == -2 or owner[b] == -2 or (owner[a] < 0 and owner[b] < 0):
                    continue
                tier_of[(a, b)] = min(tier, tier_of.get((a, b), 9))
    return [[a, b, t] for (a, b), t in sorted(tier_of.items())]


class Locator:
    def __init__(self, world: dict):
        self.grid, self.proj = HexGrid(**world["grid"]), MapProjection(**world["projection"])
        self.owner, self.county, self.counties = world["owner"], world["county"], world["counties"]
        self.abbrs = [s["abbr"] for s in world["states"]]

    def land_cell(self, x, y, rings=SITE_RINGS) -> int:
        grid, owner = self.grid, self.owner
        cell = grid.cell_at(x, y)
        if cell < 0:
            return -1
        if owner[cell] >= 0:
            return cell
        seen, frontier = {cell}, [cell]
        for _ in range(rings):
            ring = list(dict.fromkeys(n for c in frontier for n in grid.neighbours(c) if n not in seen))
            seen.update(ring)
            land = [n for n in ring if owner[n] >= 0]
            if land:
                return min(land, key=lambda n: math.dist(grid.center(*grid.col_row(n)), (x, y)))
            frontier = ring
        return -1

    def place(self, lon, lat) -> dict | None:
        if lon is None or lat is None:
            return None
        x, y = self.proj(lon, lat)
        cell = self.land_cell(x, y)
        if cell < 0:
            return None
        ci = self.county[cell]
        county = self.counties[ci] if ci >= 0 else None
        return {"x": round(x, 1), "y": round(y, 1), "cell": cell, "county": county["geoid"] if county else None,
                "city": county["powiat"] if county else None,
                "state": self.abbrs[self.owner[cell]]}


PORT_IDS = {"Gdańsk": "gdansk", "Gdynia": "gdynia", "Szczecin": "szczecin", "Świnoujście": "swinoujscie",
            "Police": "police", "Darłowo": "darlowo", "Kołobrzeg": "kolobrzeg"}


def build_ports(loc: Locator, gus: dict, gisco: dict, year: int) -> tuple[list[dict], list[str]]:
    out, unplaced = [], []
    for name in gus["seaports_100kt"]:
        g = gisco["ports"].get(name)
        at = loc.place(g["lon"], g["lat"]) if g else None
        if at is None:
            unplaced.append(name)
            continue
        out.append({"id": PORT_IDS[name], "name": name, "type": "coastal", "tons": gus["seaports"][name]["tons"],
                    "year": year, **at})
    out.sort(key=lambda p: -p["tons"])
    for i, p in enumerate(out, 1):
        p["rank"] = i
    return out, unplaced


def hub_class(share: float) -> str:
    return "L" if share >= HUB_L else "M" if share >= HUB_M else "S"


def build_airports(loc: Locator, gus: dict, oa: dict, year: int) -> tuple[list[dict], list[str]]:
    out, unplaced = [], []
    total = gus["airports_total"]["passengers"]
    for name, t in gus["airports"].items():
        o = oa["airports"].get(name)
        at = loc.place(o["lon"], o["lat"]) if o else None
        if at is None:
            unplaced.append(name)
            continue
        pax = t["passengers"]
        out.append({"id": o["icao"], "name": o["pl_name"], "city_name": name, "hub": hub_class(pax / total),
                    "passengers": pax, "cargo_t": t["cargo_t"] or None, "year": year, **at})
    out.sort(key=lambda a: -a["passengers"])
    return out, unplaced


def build() -> None:
    world = json.loads((WEB_DATA / "world.json").read_text())
    grid, proj, owner = HexGrid(**world["grid"]), MapProjection(**world["projection"]), world["owner"]
    bdoo = load_interim("pl_bdoo")
    roads = build_roads(grid, proj, owner, bdoo["roads"])
    rail = build_rail(grid, proj, owner, bdoo["rail"])

    loc = Locator(world)
    gus = load_interim_payload("pl_gus_transport")
    year = gus["data"]["year"]
    ports, lost_p = build_ports(loc, gus["data"], load_interim("gisco_ports"), year)
    airports, lost_a = build_airports(loc, gus["data"], load_interim("ourairports"), year)

    doc = {
        "version": 1,
        "vintage": {"roads": load_interim_payload("pl_bdoo")["vintage"], "rail": load_interim_payload("pl_bdoo")["vintage"],
                    "ports": f"GUS Transport {year}, seaports of 100 thousand tonnes and up",
                    "airports": f"GUS Transport {year}, civil airports"},
        "sources": ["pl_bdoo", "pl_gus_transport", "ourairports", "gisco_ports"],
        "rules": RULES,
        "rules_pl": RULES_PL,
        "road_classes": ROAD_CLASSES,
        "rail_tiers": RAIL_TIERS,
        "hubs": HUBS,
        "hubs_pl": HUBS_PL,
        "roads": roads,
        "rail": rail,
        "ports": ports,
        "airports": airports,
    }
    write_web("infrastructure.json", doc)
    by_class = Counter(r[2] for r in roads)
    by_tier = Counter(r[2] for r in rail)
    hubs = Counter(a["hub"] for a in airports)
    print(f"    roads: {dict(sorted(by_class.items()))} links ({sum(1 for r in roads if r[3] is None)} unnamed); "
          f"rail: {dict(sorted(by_tier.items()))}; {len(ports)} ports, {len(airports)} airports {dict(hubs)}; "
          f"unplaced: {lost_p + lost_a or 'none'}")


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "infrastructure.json"
    if not path.exists():
        return [("NOTE", "infrastructure.json not built (run: build infrastructure --deps)")]
    out = []
    doc = json.loads(path.read_text())
    for k in ("version", "vintage", "sources", "road_classes", "rail_tiers", "roads", "rail", "ports", "airports"):
        if k not in doc:
            out.append(("FAIL", f"infrastructure.json lacks '{k}'"))
    if out:
        return out
    if doc["version"] != 1:
        out.append(("FAIL", f"infrastructure.json version {doc['version']!r} (expected 1)"))
    wpath = Path(web_dir) / "world.json"
    world = json.loads(wpath.read_text()) if wpath.exists() else None
    if not world or "grid" not in world:
        return out + [("NOTE", "infrastructure.json: world.json unavailable, cell checks skipped")]
    grid = HexGrid(**world["grid"])
    owner = world.get("owner") or []
    n = grid.size
    county_ids = {c["geoid"] for c in world.get("counties", [])}
    cpath = Path(web_dir) / "cities.json"
    city_ids = {c["id"] for c in json.loads(cpath.read_text()) if c.get("tier") == "city"} if cpath.exists() else set()

    def bad_link(link, ncls):
        if not isinstance(link, list) or len(link) < 3:
            return "shape"
        a, b, c = link[:3]
        if not all(isinstance(v, int) for v in (a, b, c)):
            return "types"
        if not (0 <= a < b < n):
            return "order/range"
        if b not in grid.neighbours(a):
            return "not neighbours"
        if len(owner) == n and (owner[a] == -2 or owner[b] == -2 or (owner[a] < 0 and owner[b] < 0)):
            return "foreign or no Polish land"
        if not 0 <= c < ncls:
            return "class"
        return None

    for key, ncls in (("roads", len(doc["road_classes"])), ("rail", len(doc["rail_tiers"]))):
        links = doc[key]
        bad = [(l, why) for l in links if (why := bad_link(l, ncls))]
        pairs = [tuple(l[:2]) for l in links if isinstance(l, list)]
        dup = len(pairs) - len(set(pairs))
        if bad or dup:
            out.append(("FAIL", f"infrastructure.json {key}: {len(bad)} bad links (e.g. {bad[:2]}), {dup} duplicates"))
        else:
            cells = {c for l in links for c in l[:2]}
            out.append(("PASS", f"infrastructure.json {key}: {len(links)} neighbour links on {len(cells)} hexes"))
    if any(not (r[3] is None or isinstance(r[3], str)) for r in doc["roads"] if len(r) > 3):
        out.append(("FAIL", "infrastructure.json roads: route name must be a string or null"))
    if any(isinstance(r[3], str) and r[3].startswith("E") for r in doc["roads"] if len(r) > 3):
        out.append(("FAIL", "infrastructure.json roads: a European number was left in a route name"))

    def check_sites(key, num_keys):
        probs = []
        for s in doc[key]:
            c = s.get("cell")
            if not isinstance(c, int) or not 0 <= c < n or (len(owner) == n and owner[c] < 0):
                probs.append(f"{s.get('id')}: cell {c!r} is not Polish land")
                continue
            for k in num_keys:
                v = s.get(k)
                if v is not None and (not isinstance(v, (int, float)) or v <= 0):
                    probs.append(f"{s.get('id')}: {k} must be a positive number or null")
            cx, cy = grid.center(*grid.col_row(c))
            if not all(isinstance(s.get(k), (int, float)) for k in ("x", "y")) or \
                    math.dist((cx, cy), (s["x"], s["y"])) > (SITE_RINGS + 1) * world["grid"]["radius"] * 2:
                probs.append(f"{s.get('id')}: x/y far from its cell")
            if s.get("county") is not None and county_ids and s["county"] not in county_ids:
                probs.append(f"{s.get('id')}: unknown county {s['county']}")
            cb = s.get("city")
            if cb is not None and not (isinstance(cb, str) and len(cb) == 4 and cb.isdigit()):
                probs.append(f"{s.get('id')}: city {cb!r} is not a 4-digit powiat")
            elif cb is not None and city_ids and cb not in city_ids and any(len(i) == 4 for i in city_ids):
                probs.append(f"{s.get('id')}: city {cb} is no city of cities.json")
            if "cbsa" in s:
                probs.append(f"{s.get('id')}: legacy cbsa is removed")
        ids = [s.get("id") for s in doc[key]]
        if len(ids) != len(set(ids)):
            probs.append("duplicate ids")
        return probs

    for key, nums in (("ports", ("tons", "rank")), ("airports", ("passengers", "cargo_t"))):
        probs = check_sites(key, nums)
        if probs:
            out.append(("FAIL", f"infrastructure.json {key}: {len(probs)} problems, e.g. {probs[:3]}"))
        else:
            out.append(("PASS", f"infrastructure.json {key}: {len(doc[key])} sites"))
    hubs = Counter(a.get("hub") for a in doc["airports"])
    out.append(("NOTE", "infrastructure.json airports by hub: " + ", ".join(f"{k} {v}" for k, v in sorted(hubs.items(), key=lambda kv: str(kv[0])))))
    size = path.stat().st_size
    if size > 300_000:
        out.append(("WARN", f"infrastructure.json is {size / 1e3:.0f} kB (eager files should stay under ~300 kB)"))
    return out
