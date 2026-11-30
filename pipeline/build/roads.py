from __future__ import annotations

import gzip
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.simplify import simplify
from ..core.store import load_interim_payload, write_web
from ..package import MAX_FILE_BYTES
from ..sources.pl_bdoo import stitch
from .infrastructure import resolve_e, route_key, sample_cells
from .trade import road_label

REQUIRES = ["pl_bdoo", "gddkia_gpr", "world.json", "cities.json", "trade.json"]
PRODUCES = ["roads.json", "roads_regional.json"]

LEVELS = [{"id": 0, "tolerance_km": 1.0}, {"id": 1, "tolerance_km": 0.25}, {"id": 2, "tolerance_km": 0.06}]
CLASSES = [
    {"id": "motorway", "name": "Motorway", "name_pl": "Autostrada", "level": 0},
    {"id": "expressway", "name": "Expressway", "name_pl": "Droga ekspresowa", "level": 0},
    {"id": "national", "name": "National road", "name_pl": "Droga krajowa", "level": 1},
    {"id": "regional", "name": "Voivodeship road", "name_pl": "Droga wojewódzka", "level": 2},
]
CLASS_LEVEL = {c["id"]: c["level"] for c in CLASSES}
RAIL_TIERS = [{"id": "main", "name": "Main line", "name_pl": "Linia główna", "level": 1},
              {"id": "secondary", "name": "Secondary line", "name_pl": "Linia pozostała", "level": 2}]
TIER_LEVEL = {t["id"]: t["level"] for t in RAIL_TIERS}
SNAP_KM = 0.01
SAMPLE_KM = 1.0
DECIMALS = 2
SIZE_WARN = 1_500_000
MAIN_SHARE = 0.5


def identify(cls: str, number: str | None, known: set, overlap: dict | None = None) -> tuple[str, str, str] | None:
    if not number:
        return None
    if cls == "DW":
        return ("regional", f"DW {number}", number) if re.fullmatch(r"\d{1,4}", number) else None
    if number.startswith("E"):
        n = resolve_e(number, overlap or {})
        if n is None:
            return None
        number = f"A{n}" if cls == "A" else str(n)
    if re.fullmatch(r"[AS]\d{1,3}", number):
        return ("motorway" if number[0] == "A" else "expressway"), number, number
    if re.fullmatch(r"\d{1,3}", number):
        if cls == "DK":
            return "national", f"DK {number}", number
        label = f"{cls}{number}"
        if label in known and cls in ("A", "S"):
            return ("motorway" if cls == "A" else "expressway"), label, label
    return None


def unnumbered_id(cls_id: str) -> str:
    return f"{cls_id}-unnumbered"


def road_id(label: str) -> str:
    return label.replace(" ", "")


def traffic_of(sections: list[dict]) -> dict | None:
    sections = [s for s in sections if s.get("sdrr") is not None and s.get("len_km")]
    if not sections:
        return None
    km = sum(s["len_km"] for s in sections)
    peak = max(sections, key=lambda s: (s["sdrr"], s["nr"]))
    hs = [s for s in sections if s.get("hgv") is not None]
    hkm = sum(s["len_km"] for s in hs)
    return {"sdrr": int(round(sum(s["sdrr"] * s["len_km"] for s in sections) / km)),
            "hgv": int(round(sum(s["hgv"] * s["len_km"] for s in hs) / hkm)) if hkm else None,
            "sdrr_peak": peak["sdrr"], "peak_section": {"id": peak["nr"], "name": peak["name"]},
            "sections": len(sections), "measured_km": round(km, 1)}


def road_labels(road: str) -> list[str]:
    return list(dict.fromkeys(road_label(t) for t in re.split(r"[\s/]+", road) if t))


def group_sections(sections: list[dict]) -> dict[str, list[dict]]:
    out = defaultdict(list)
    for s in sections:
        for label in road_labels(s["road"]):
            out[label].append(s)
    return out


def sample_line(pts: list[tuple[float, float]], step: float = SAMPLE_KM):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / step))
        for i in range(n):
            yield x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
    if pts:
        yield pts[-1]


def powiaty_along(chains: list[list[tuple[float, float]]], powiat_at) -> list[str]:
    seen = {}
    for chain in chains:
        for x, y in sample_line(chain):
            p = powiat_at(x, y)
            if p is not None and p not in seen:
                seen[p] = None
    return list(seen)


def level_geom(chains: list[list[tuple[float, float]]], level: int) -> list:
    out = []
    for lv in LEVELS:
        if lv["id"] < level:
            out.append(None)
            continue
        lines = []
        for chain in chains:
            pts = []
            for x, y in simplify(chain, lv["tolerance_km"]):
                p = (round(x, DECIMALS), round(y, DECIMALS))
                if not pts or pts[-1] != p:
                    pts.append(p)
            if len(pts) >= 2:
                lines.append([v for p in pts for v in p])
        out.append(lines)
    return out


def stitched(segments: list[list[tuple[float, float]]]) -> list[list[tuple[float, float]]]:
    chains = [c for c, _ in stitch(segments, SNAP_KM)]
    chains.sort(key=lambda c: -line_km(c))
    return chains


def line_km(chain) -> float:
    return sum(math.dist(a, b) for a, b in zip(chain, chain[1:]))


def rail_tier(segments: list[dict]) -> tuple[str, int | None, bool]:
    total = sum(s["length_m"] for s in segments) or 1.0
    main = sum(s["length_m"] for s in segments if s["tracks"] is not None and s["tracks"] >= 2 and s["electrified"])
    elec = sum(s["length_m"] for s in segments if s["electrified"])
    tracks = [s["tracks"] for s in segments if s["tracks"] is not None]
    return ("main" if main / total >= MAIN_SHARE else "secondary"), (max(tracks) if tracks else None), elec / total >= MAIN_SHARE


TEXTS = {
    "rule": {
        "en": "Smooth lines of the roads and railways in operation in the BDOO general geographic database (GUGiK, 1:250,000): "
        "motorways (A), expressways (S), other national roads (DK) and rail lines in one file, voivodeship roads (DW) in the other. "
        "A road is one number: its segments are joined end to end into lines, so one road can have several lines where a gap "
        "breaks it. A segment that carries a European number beside the national one ({e_both} segments) takes the national "
        "number, and where a segment lists several numbers that are not European the first listed wins; a segment with a European number only would take the national number of the route it overlaps in the same hexes "
        "({e_only} such segments, {e_unresolved} left without a number). A bare number on a motorway or expressway segment counts "
        "only when that A or S number is published elsewhere in the data. A segment with no usable number is drawn but belongs to "
        "no road: {unnumbered} segments are kept in one entry per class, with no number, no name and no traffic. "
        "The length of a road is the length of its segments, measured in the national grid before simplifying. Each road is stored at three "
        "levels of detail, simplified to {tolerances} km (Douglas-Peucker), and only at the levels from its own level up; "
        "the coarser levels have no geometry. Rail lines are grouped by line number; narrow-gauge tracks are not included; a line is a main line when at least half "
        "of its length is double-track and electrified, otherwise a secondary line; its track count is the most tracks on any "
        "segment, and it is electrified when at least half of its length is. A road or line whose segments are all shorter than a metre has nothing to draw and is left out. Coordinates are map km, two decimals.",
        "pl": "Gładkie linie dróg i linii kolejowych w eksploatacji z bazy ogólnogeograficznej BDOO (GUGiK, 1:250 000): "
        "autostrady (A), drogi ekspresowe (S), pozostałe drogi krajowe (DK) i linie kolejowe w jednym pliku, drogi wojewódzkie "
        "(DW) w drugim. Droga to jeden numer: jej odcinki łączą się końcami w linie, więc jedna droga może mieć kilka linii "
        "tam, gdzie przerywa ją luka. Odcinek z numerem europejskim obok krajowego ({e_both} odcinków) dostaje numer krajowy, a gdy odcinek ma kilka numerów innych niż europejskie, wygrywa pierwszy z listy; "
        "odcinek wyłącznie z numerem europejskim dostałby numer krajowy trasy, z którą pokrywa się w tych samych heksach "
        "({e_only} takich odcinków, {e_unresolved} bez numeru). Sam numer bez litery na odcinku autostrady lub drogi ekspresowej "
        "liczy się tylko wtedy, gdy ten numer A albo S występuje gdzie indziej w danych. Odcinek bez użytecznego numeru jest "
        "rysowany, ale nie należy do żadnej drogi: {unnumbered} odcinków trafia do jednego wpisu na klasę, bez numeru, bez "
        "nazwy i bez ruchu. Długość drogi to długość jej odcinków, zmierzona w układzie krajowym przed uproszczeniem. Każda droga jest "
        "zapisana na trzech poziomach szczegółowości, uproszczona do {tolerances} km (Douglas-Peucker), i tylko na poziomach od "
        "własnego w górę; grubsze poziomy nie mają geometrii. Linie kolejowe są grupowane według numeru linii; tory wąskotorowe nie są uwzględnione; linia jest główna, "
        "gdy co najmniej połowa jej długości jest dwutorowa i zelektryfikowana, w przeciwnym razie pozostała; liczba torów to "
        "najwięcej torów na którymkolwiek odcinku, a linia jest zelektryfikowana, gdy co najmniej połowa jej długości jest. "
        "Droga lub linia, której odcinki są wszystkie krótsze niż metr, nie ma czego rysować i jest pominięta. Współrzędne w km mapy, dwa miejsca po przecinku.",
    },
    "rule_regional": {
        "en": "Smooth lines of the voivodeship roads (DW) in operation in the BDOO general geographic database (GUGiK, 1:250,000). "
        "A road is one number: its segments are joined end to end into lines. A segment whose number is missing or is not a "
        "plain road number (a manager code such as 520012W) is drawn but belongs to no road: {unnumbered} segments are kept in "
        "one entry, with no number, no name and no traffic. The length of a road is the length of its segments, measured in the national "
        "grid before simplifying. Each road is stored at three levels of detail, simplified to {tolerances} km "
        "(Douglas-Peucker); voivodeship roads have geometry at the finest level only. Coordinates are map km, two decimals.",
        "pl": "Gładkie linie dróg wojewódzkich (DW) w eksploatacji z bazy ogólnogeograficznej BDOO (GUGiK, 1:250 000). "
        "Droga to jeden numer: jej odcinki łączą się końcami w linie. Odcinek bez numeru albo z numerem, który nie jest zwykłym "
        "numerem drogi (kod zarządcy, np. 520012W), jest rysowany, ale nie należy do żadnej drogi: {unnumbered} odcinków trafia "
        "do jednego wpisu, bez numeru, bez nazwy i bez ruchu. Długość drogi to długość jej odcinków, zmierzona w układzie krajowym przed "
        "uproszczeniem. Każda droga jest zapisana na trzech poziomach szczegółowości, uproszczona do {tolerances} km "
        "(Douglas-Peucker); drogi wojewódzkie mają geometrię tylko na najdokładniejszym poziomie. Współrzędne w km mapy, dwa "
        "miejsca po przecinku.",
    },
    "traffic_rule": {
        "en": "Traffic is from the GDDKiA General Traffic Measurement {year}, which counts national roads only. The daily "
        "traffic of a road is the mean over its measured sections, weighted by section length, of all vehicles per day; heavy "
        "vehicles are lorries without and with trailer, per day, the same way. The peak is the busiest section, with its "
        "section number and name. The number of measured sections and their total length are given with it. A road the measurement "
        "does not cover, every rail line and every entry without a number has no traffic figure; it is never shown as zero. "
        "A section of the measurement that names several roads, on separate lines (such as S6 and A1) or joined by a slash "
        "(such as A8e/S5f), counts for each of them; the freight-corridor figures come from the corridor file, which counts a section "
        "with several roads only for the first one; "
        "sections with no all-vehicle count are left out of the number of sections and of the measured length.",
        "pl": "Ruch pochodzi z Generalnego Pomiaru Ruchu {year} (GDDKiA), który obejmuje wyłącznie drogi krajowe. Średni ruch "
        "dobowy drogi to średnia z jej zmierzonych odcinków, ważona długością odcinka, liczby wszystkich pojazdów na dobę; "
        "pojazdy ciężkie to samochody ciężarowe bez przyczep i z przyczepami, na dobę, liczone tak samo. Szczyt to najbardziej "
        "obciążony odcinek, z jego numerem i nazwą. Podajemy też liczbę zmierzonych odcinków i ich łączną długość. Droga, "
        "której pomiar nie obejmuje, każda linia kolejowa i każdy wpis bez numeru nie mają danych o ruchu; nigdy nie pokazują zera. "
        "Odcinek pomiaru, który wymienia kilka dróg, w osobnych wierszach (np. S6 i A1) albo przez ukośnik (np. A8e/S5f), "
        "liczy się dla każdej z nich; dane korytarzy towarowych pochodzą z pliku korytarzy, który odcinek z kilkoma drogami liczy "
        "tylko dla pierwszej; "
        "odcinki bez liczby wszystkich pojazdów nie wchodzą do liczby odcinków ani do zmierzonej długości.",
    },
    "traffic_rule_regional": {
        "en": "Voivodeship roads have no traffic figures: the GDDKiA General Traffic Measurement counts national roads only, so "
        "nothing is shown for them, and never a zero.",
        "pl": "Drogi wojewódzkie nie mają danych o ruchu: Generalny Pomiar Ruchu (GDDKiA) obejmuje wyłącznie drogi krajowe, więc "
        "nic dla nich nie pokazujemy, a już na pewno nie zera.",
    },
    "powiat_rule": {
        "en": "Powiaty along a road are found by hex: the road's lines are sampled every {step} km, each sample falls in a hex of "
        "5 km, a hex belongs to the gmina holding its centre, and the gmina to its powiat. Each powiat is listed once, in order of "
        "first appearance along the lines (the longest line first). Because the hex decides, a powiat next to the road can appear "
        "and a narrow one the road crosses can be missing.",
        "pl": "Powiaty wzdłuż drogi wyznacza heks: linie drogi są próbkowane co {step} km, każda próbka wpada w heks o wielkości "
        "5 km, heks należy do gminy, w której leży jego środek, a gmina do swojego powiatu. Każdy powiat jest wymieniony raz, w "
        "kolejności pierwszego pojawienia się wzdłuż linii (najdłuższa linia pierwsza). Ponieważ rozstrzyga heks, może się pojawić "
        "powiat sąsiadujący z drogą, a brakować wąskiego powiatu, który droga przecina.",
    },
}


def text(key: str, **fmt) -> tuple[str, str]:
    t = TEXTS[key]
    return t["en"].format(**fmt), t["pl"].format(**fmt)


def collect_roads(feats: list[dict], proj, known: set, overlap) -> tuple[dict, Counter]:
    groups, stats = defaultdict(list), Counter()
    for f in feats:
        if f["european"]:
            stats["e_both" if f["number"] and not f["number"].startswith("E") else "e_only"] += 1
        ident = identify(f["class"], f["number"], known, overlap(f) if f["number"] and f["number"].startswith("E") else None)
        if f["number"] and f["number"].startswith("E") and ident is None:
            stats["e_unresolved"] += 1
        if ident is None:
            base = {"A": "motorway", "S": "expressway", "DK": "national", "DW": "regional"}[f["class"]]
            ident = (base, None, None)
            stats["unnumbered_" + base] += 1
        groups[ident].append(f)
    return groups, stats


def build_entries(groups: dict, proj, powiat_at, traffic_by_label: dict, corridors: dict) -> list[dict]:
    out = []
    for (cls_id, label, number), feats in groups.items():
        segs = [[proj(lon, lat) for lon, lat in f["coords"]] for f in feats]
        chains = stitched(segs)
        level = CLASS_LEVEL[cls_id]
        c = corridors.get(label) if label else None
        out.append({
            "id": road_id(label) if label else unnumbered_id(cls_id), "class": cls_id, "number": number, "label": label,
            "level": level, "length_km": max(0.01, round(sum(f["length_m"] for f in feats) / 1000, 2)),
            "powiaty": powiaty_along(chains, powiat_at),
            "traffic": traffic_of(traffic_by_label.get(label, [])) if label and cls_id != "regional" else None,
            "corridor": {k: c[k] for k in ("rank", "value", "value_peak", "work", "length_km")} if c else None,
            "geom": level_geom(chains, level),
        })
    out = [r for r in out if r["geom"][r["level"]]]
    order = {c["id"]: i for i, c in enumerate(CLASSES)}
    out.sort(key=lambda r: (order[r["class"]], r["label"] is None, route_key(r["number"] or "")))
    return out


def build_rail(rail: list[dict], proj, powiat_at) -> list[dict]:
    by_line = defaultdict(list)
    for r in rail:
        by_line[r["line"]].append(r)
    groups = []
    for line, segs in by_line.items():
        if line is not None:
            tier, tracks, elec = rail_tier(segs)
            groups.append((f"rail-{line}", line, tier, tracks, elec, segs))
        else:
            for tier in ("main", "secondary"):
                part = [s for s in segs if (rail_tier([s])[0] == tier)]
                if part:
                    _, tracks, elec = rail_tier(part)
                    groups.append((f"rail-unnumbered-{tier}", None, tier, tracks, elec, part))
    out = []
    for gid, line, tier, tracks, elec, segs in groups:
        chains = stitched([[proj(lon, lat) for lon, lat in s["coords"]] for s in segs])
        out.append({"id": gid, "line": line, "tier": tier, "level": TIER_LEVEL[tier],
                    "length_km": max(0.01, round(sum(s["length_m"] for s in segs) / 1000, 2)), "tracks_max": tracks,
                    "electrified": elec, "powiaty": powiaty_along(chains, powiat_at), "traffic": None,
                    "geom": level_geom(chains, TIER_LEVEL[tier])})
    out = [r for r in out if r["geom"][r["level"]]]
    out.sort(key=lambda r: (r["tier"] != "main", r["line"] is None, route_key(r["line"] or "")))
    return out


def build() -> None:
    world = json.loads((WEB_DATA / "world.json").read_text())
    grid, proj = HexGrid(**world["grid"]), MapProjection(**world["projection"])
    cities = {c["id"] for c in json.loads((WEB_DATA / "cities.json").read_text()) if c["tier"] == "city"}
    counties, county = world["counties"], world["county"]

    def powiat_at(x, y):
        c = grid.cell_at(x, y)
        gi = county[c] if c >= 0 else -1
        p = counties[gi]["powiat"] if gi >= 0 else None
        return p if p in cities else None

    bdoo_payload = load_interim_payload("pl_bdoo")
    bdoo = bdoo_payload["data"]
    gpr = load_interim_payload("gddkia_gpr")
    year = gpr["data"]["year"]
    trade = json.loads((WEB_DATA / "trade.json").read_text())
    corridors = {c["road"]: c for c in trade["corridors"]}
    traffic = group_sections(gpr["data"]["sections"])

    nat = [f for f in bdoo["roads_lines"] if f["manager"] == "krajowa"]
    reg = [f for f in bdoo["roads_lines"] if f["manager"] != "krajowa"]
    known = {f["number"] for f in nat if f["number"] and re.fullmatch(r"[AS]\d{1,3}", f["number"])}

    bare = defaultdict(Counter)

    def overlap(f):
        if not bare:
            for g in nat:
                n = g["number"]
                if n and re.fullmatch(r"\d{1,3}", n):
                    pts = [proj(lon, lat) for lon, lat in g["coords"]]
                    for run in sample_cells(grid, pts):
                        for c in run:
                            bare[c][n] += 1
        total = Counter()
        for c in {c for run in sample_cells(grid, [proj(lon, lat) for lon, lat in f["coords"]]) for c in run}:
            total.update(bare.get(c, {}))
        return total

    groups, stats = collect_roads(nat, proj, known, overlap)
    roads = build_entries(groups, proj, powiat_at, traffic, corridors)
    rgroups, rstats = collect_roads(reg, proj, known, overlap)
    regional = build_entries(rgroups, proj, powiat_at, {}, {})
    rail = build_rail(bdoo["rail_lines"], proj, powiat_at)

    tol = ", ".join(f"{lv['tolerance_km']:g}" for lv in LEVELS)
    n_un = sum(v for k, v in stats.items() if k.startswith("unnumbered_"))
    rule, rule_pl = text("rule", e_both=stats["e_both"], e_only=stats["e_only"], e_unresolved=stats["e_unresolved"],
                         unnumbered=n_un, tolerances=tol)
    rrule, rrule_pl = text("rule_regional", unnumbered=rstats["unnumbered_regional"], tolerances=tol)
    tr, tr_pl = text("traffic_rule", year=year)
    rtr, rtr_pl = text("traffic_rule_regional")
    pr, pr_pl = text("powiat_rule", step=f"{SAMPLE_KM:g}")
    vintage = {"roads": bdoo_payload["vintage"], "traffic": f"GDDKiA GPR {year}"}
    vintage_pl = {"roads": bdoo_payload["vintage"].replace("object versions", "wersje obiektów z"), "traffic": vintage["traffic"]}
    common = {"version": 1, "vintage": vintage, "vintage_pl": vintage_pl, "year": year, "sources": ["pl_bdoo", "gddkia_gpr"]}
    write_web("roads.json", {
        **common, "rule": rule, "rule_pl": rule_pl, "traffic_rule": tr, "traffic_rule_pl": tr_pl,
        "powiat_rule": pr, "powiat_rule_pl": pr_pl, "levels": LEVELS, "classes": CLASSES, "rail_tiers": RAIL_TIERS,
        "roads": roads, "rail": rail})
    write_web("roads_regional.json", {
        **common, "rule": rrule, "rule_pl": rrule_pl, "traffic_rule": rtr, "traffic_rule_pl": rtr_pl,
        "powiat_rule": pr, "powiat_rule_pl": pr_pl, "levels": LEVELS, "classes": CLASSES, "roads": regional})
    by_class = Counter(r["class"] for r in roads if r["number"])
    print(f"    roads {dict(by_class)}, DW {sum(1 for r in regional if r['number'])}, rail {len(rail)} lines; "
          f"unnumbered national {dict((k[11:], v) for k, v in stats.items() if k.startswith('unnumbered_'))}, "
          f"DW {rstats['unnumbered_regional']}; E segments: {stats['e_both']} with a national number, "
          f"{stats['e_only']} E only ({stats['e_unresolved']} unresolved)")


TOP = ("version", "vintage", "year", "sources", "rule", "rule_pl", "traffic_rule", "traffic_rule_pl", "powiat_rule",
       "powiat_rule_pl", "levels", "classes", "roads")
TEXT_KEYS = ("rule", "traffic_rule", "powiat_rule")
ROAD_KEYS = ("id", "class", "number", "label", "level", "length_km", "powiaty", "traffic", "corridor", "geom")
RAIL_KEYS = ("id", "line", "tier", "level", "length_km", "tracks_max", "electrified", "powiaty", "traffic", "geom")


def _geom_problems(r, width, height) -> list[str]:
    g = r.get("geom")
    if not (isinstance(g, list) and len(g) == len(LEVELS)):
        return [f"{r.get('id')}: geom is not {len(LEVELS)} levels"]
    out = []
    for k, lines in enumerate(g):
        if k < r["level"]:
            if lines is not None:
                out.append(f"{r['id']}: geom level {k} must be empty below the road's level {r['level']}")
            continue
        if not lines:
            out.append(f"{r['id']}: no geometry at level {k}")
            continue
        for line in lines:
            if len(line) < 4 or len(line) % 2:
                out.append(f"{r['id']}: bad line at level {k}")
                break
            xs, ys = line[0::2], line[1::2]
            if min(xs) < 0 or max(xs) > width or min(ys) < 0 or max(ys) > height:
                out.append(f"{r['id']}: coordinates outside the map at level {k}")
                break
    return out


def _check_doc(name, doc, world, city_ids, kinds) -> list[tuple[str, str]]:
    out = []
    missing = [k for k in TOP if k not in doc] + (["rail", "rail_tiers"] if "rail" in kinds and not {"rail", "rail_tiers"} <= doc.keys() else [])
    if missing:
        return [("FAIL", f"{name} lacks {missing}")]
    if doc["version"] != 1:
        out.append(("FAIL", f"{name} version {doc['version']!r} (expected 1)"))
    probs = []
    v, vp = doc.get("vintage"), doc.get("vintage_pl")
    if not (isinstance(v, dict) and isinstance(vp, dict) and v.keys() == vp.keys() and all(vp.values())):
        probs.append("vintage_pl is missing or does not match vintage")
    for k in TEXT_KEYS:
        for key in (k, k + "_pl"):
            if not (isinstance(doc[key], str) and doc[key].strip()):
                probs.append(f"{key} is missing or empty")
        if doc[k] == doc[k + "_pl"]:
            probs.append(f"{k}_pl equals the English text")
    for c in doc["classes"]:
        if not (c.get("name") and c.get("name_pl")):
            probs.append(f"class {c.get('id')}: name or name_pl missing")
    for t in doc.get("rail_tiers", []):
        if not (t.get("name") and t.get("name_pl")):
            probs.append(f"rail tier {t.get('id')}: name or name_pl missing")
    cls_level = {c["id"]: c["level"] for c in doc["classes"]}
    width, height = world["width"], world["height"]
    ids = [r.get("id") for r in doc["roads"]] + [r.get("id") for r in doc.get("rail", [])]
    if len(ids) != len(set(ids)):
        probs.append("duplicate ids")
    for r in doc["roads"]:
        if any(k not in r for k in ROAD_KEYS):
            probs.append(f"{r.get('id')}: missing keys")
            continue
        if r["class"] not in cls_level or r["level"] != cls_level[r["class"]]:
            probs.append(f"{r['id']}: class {r['class']!r} and level {r['level']!r} disagree")
        if (r["number"] is None) != (r["label"] is None):
            probs.append(f"{r['id']}: number and label must both be set or both be empty")
        if not (isinstance(r["length_km"], (int, float)) and r["length_km"] > 0):
            probs.append(f"{r['id']}: length_km {r['length_km']!r}")
        bad = [p for p in r["powiaty"] if p not in city_ids] if city_ids else []
        if bad or len(r["powiaty"]) != len(set(r["powiaty"])):
            probs.append(f"{r['id']}: powiaty not unique city ids ({bad[:2]})")
        t = r["traffic"]
        if r["class"] == "regional" and t is not None:
            probs.append(f"{r['id']}: voivodeship road has traffic")
        if r["number"] is None and (t is not None or r["corridor"] is not None):
            probs.append(f"{r['id']}: unnumbered entry has traffic or corridor")
        if t is not None:
            for k in ("sdrr", "sdrr_peak", "sections"):
                if not (isinstance(t.get(k), int) and t[k] > 0):
                    probs.append(f"{r['id']}: traffic {k} {t.get(k)!r}")
            if t.get("hgv") is not None and not (isinstance(t["hgv"], int) and t["hgv"] > 0):
                probs.append(f"{r['id']}: traffic hgv {t['hgv']!r}")
            if not (isinstance(t.get("measured_km"), (int, float)) and t["measured_km"] > 0) or not (t.get("peak_section") or {}).get("id"):
                probs.append(f"{r['id']}: traffic measured_km or peak_section")
        probs += _geom_problems(r, width, height)
    for r in doc.get("rail", []):
        if any(k not in r for k in RAIL_KEYS):
            probs.append(f"{r.get('id')}: missing keys")
            continue
        if not (isinstance(r["length_km"], (int, float)) and r["length_km"] > 0):
            probs.append(f"{r['id']}: length_km {r['length_km']!r}")
        if r["traffic"] is not None:
            probs.append(f"{r['id']}: rail has traffic")
        if r["tier"] not in TIER_LEVEL or r["level"] != TIER_LEVEL[r["tier"]]:
            probs.append(f"{r['id']}: tier {r['tier']!r} and level {r['level']!r} disagree")
        if bad := [p for p in r["powiaty"] if city_ids and p not in city_ids]:
            probs.append(f"{r['id']}: powiaty not city ids ({bad[:2]})")
        probs += _geom_problems(r, width, height)
    if probs:
        out.append(("FAIL", f"{name}: {len(probs)} problems, e.g. {probs[:3]}"))
    else:
        by = Counter(r["class"] for r in doc["roads"])
        un = sum(1 for r in doc["roads"] if r["number"] is None)
        tr = sum(1 for r in doc["roads"] if r["traffic"] is not None)
        msg = f"{name}: {len(doc['roads'])} roads {dict(by)} ({un} unnumbered, {tr} with traffic)"
        if "rail" in doc:
            msg += f", {len(doc['rail'])} rail lines"
        out.append(("PASS", msg))
    return out


def check(web_dir: Path) -> list[tuple[str, str]]:
    web = Path(web_dir)
    out = []
    wpath, cpath = web / "world.json", web / "cities.json"
    world = json.loads(wpath.read_text()) if wpath.exists() else None
    city_ids = {c["id"] for c in json.loads(cpath.read_text()) if c.get("tier") == "city"} if cpath.exists() else set()
    for name, kinds in (("roads.json", ("roads", "rail")), ("roads_regional.json", ("roads",))):
        path = web / name
        if not path.exists():
            out.append(("NOTE", f"{name} not built (run: build roads --deps)"))
            continue
        doc = json.loads(path.read_text())
        if not world or "width" not in world:
            out.append(("NOTE", f"{name}: world.json unavailable, coordinate checks skipped"))
            continue
        out += _check_doc(name, doc, world, city_ids, kinds)
        size = path.stat().st_size
        gz = len(gzip.compress(path.read_bytes(), 6))
        out.append(("NOTE", f"{name} is {size:,} bytes ({gz:,} gzipped)"))
        if size > MAX_FILE_BYTES:
            out.append(("FAIL", f"{name} is {size:,} bytes, over the {MAX_FILE_BYTES:,} byte file limit"))
        elif name == "roads.json" and size > SIZE_WARN:
            out.append(("WARN", f"{name} is {size / 1e6:.2f} MB (eager file; over {SIZE_WARN / 1e6:.1f} MB)"))
    return out
