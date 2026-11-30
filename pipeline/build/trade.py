from __future__ import annotations

import json
import math
import re
from collections import defaultdict, deque
from pathlib import Path

from ..core.country import WOJ
from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web
from .infrastructure import hex_walk

REQUIRES = ["gddkia_gpr", "eurostat_rago", "world.json", "cities.json", "infrastructure.json"]
PRODUCES = ["trade.json"]

TOP_N = 15
MIN_KM = 100
STEP_KM = 1.0
SIZE_LIMIT = 300_000

REGIONS = {
    "PL21": ("MA", "Małopolskie", None), "PL22": ("SL", "Śląskie", None), "PL41": ("WP", "Wielkopolskie", None),
    "PL42": ("ZP", "Zachodniopomorskie", None), "PL43": ("LB", "Lubuskie", None), "PL51": ("DS", "Dolnośląskie", None),
    "PL52": ("OP", "Opolskie", None), "PL61": ("KP", "Kujawsko-pomorskie", None),
    "PL62": ("WN", "Warmińsko-mazurskie", None), "PL63": ("PM", "Pomorskie", None), "PL71": ("LD", "Łódzkie", None),
    "PL72": ("SK", "Świętokrzyskie", None), "PL81": ("LU", "Lubelskie", None), "PL82": ("PK", "Podkarpackie", None),
    "PL84": ("PD", "Podlaskie", None), "PL91": ("MZ", "Warszawski stołeczny", "Warszawa"),
    "PL92": ("MZ", "Mazowiecki regionalny", "Radom"),
}

TEXTS = {
    "unit_label": {"en": "heavy vehicles per day", "pl": "pojazdy ciężkie na dobę"},
    "rule": {
        "en": "The {n} longest-running heavy-traffic corridors of the national roads in the GDDKiA General Traffic "
        "Measurement {year}. A corridor is one road end to end (A1a to A1d count as A1), taken as its longest continuous "
        "piece of measured sections, at least {min_km} km; the roads are ranked by work, the sum of heavy vehicles per day "
        "times section length (vehicle-km per day). Heavy vehicles are lorries without and with trailer, counted per day "
        "on a section (annual mean). A corridor's value is the mean heavy vehicles per day weighted by section length; "
        "its peak is its busiest section. The top three: {top}. The busiest single section is {busiest}. "
        "These are vehicles on a section, including transit: not tonnes, not zloty.",
        "pl": "{n} najdłuższych korytarzy ciężkiego ruchu na drogach krajowych w Generalnym Pomiarze Ruchu {year} (GDDKiA). "
        "Korytarz to jedna droga od końca do końca (A1a do A1d liczą się jako A1), wzięta jako jej najdłuższy ciągły "
        "fragment zmierzonych odcinków, co najmniej {min_km} km; drogi uszeregowano według pracy, czyli sumy liczby "
        "pojazdów ciężkich na dobę razy długość odcinka (pojazdokilometry na dobę). Pojazdy ciężkie to ciężarówki bez "
        "przyczepy i z przyczepą, liczone na dobę na odcinku (średnia roczna). Wartość korytarza to średnia liczba pojazdów "
        "ciężkich na dobę ważona długością odcinka; jego szczyt to najbardziej obciążony odcinek. Trzy pierwsze: "
        "{top}. Najbardziej obciążony pojedynczy odcinek to {busiest}. To pojazdy na odcinku, łącznie z tranzytem: "
        "nie tony i nie złote.",
    },
    "top": {"en": "{road} {value} per day over {km} km", "pl": "{road} {value} na dobę na {km} km"},
    "busiest": {"en": "{road} {stretch} ({value} per day)", "pl": "{road} {stretch} ({value} na dobę)"},
    "path_note": {
        "en": "GPR measures a section, not a trip: the count includes transit and every other journey on the road. The "
        "line drawn follows the national road on the hex grid and is a drawing aid, not the way particular goods travel.",
        "pl": "GPR mierzy odcinek, nie przejazd: liczba obejmuje tranzyt i wszystkie inne przejazdy tą drogą. Narysowana "
        "linia biegnie drogą krajową po siatce heksów, ale służy tylko do rysowania, nie pokazuje drogi konkretnych "
        "towarów.",
    },
    "links_note": {
        "en": "Heavy vehicles per day on every road link of the map that GPR {year} measures, busiest section where several "
        "share a link. Links of roads GPR does not measure are not listed, never shown as zero.",
        "pl": "Pojazdy ciężkie na dobę na każdym odcinku sieci dróg na mapie, który mierzy GPR {year}; gdy kilka odcinków "
        "dzieli łącze, liczy się najbardziej obciążony. Łączy dróg, których GPR nie mierzy, nie ma na liście i nigdy nie "
        "pokazują zera.",
    },
    "rail_unit_label": {"en": "tonnes", "pl": "tony"},
    "rail_rule": {
        "en": "Tonnes of goods moved by rail between the 17 NUTS-2 regions in {year} (Eurostat tran_r_rago, reported by "
        "Poland), both directions summed. Eurostat withholds many cells as confidential or does not have them: a pair is "
        "listed when at least one direction is published, and marked as partial when the other is not (its value is then a "
        "lower bound). Pairs with no published direction are counted as suppressed and never shown as zero.",
        "pl": "Tony towarów przewiezionych koleją między 17 regionami NUTS-2 w {year} r. (Eurostat tran_r_rago, dane Polski), "
        "suma obu kierunków. Eurostat ukrywa część komórek jako poufne albo ich nie ma: para jest na liście, gdy "
        "opublikowany jest co najmniej jeden kierunek; jest oznaczona jako częściowa, gdy drugiego nie ma (wtedy wartość jest "
        "dolną granicą). Pary bez żadnego opublikowanego kierunku są liczone jako utajnione i nigdy nie pokazują zera.",
    },
    "rail_note": {
        "en": "Of the {cells} region-to-region cells, {conf} are confidential and {miss} are not available; {pairs} of "
        "the {all_pairs} region pairs have no published direction at all. Any ranking of these flows is a ranking of "
        "published cells only.",
        "pl": "Z {cells} komórek region-region {conf} jest poufnych, a {miss} nie ma w danych; {pairs} z {all_pairs} par "
        "regionów nie ma żadnego opublikowanego kierunku. Każdy ranking tych przepływów to ranking tylko opublikowanych "
        "komórek.",
    },
}


def text(key: str, **fmt) -> tuple[str, str]:
    t = TEXTS[key]
    en = t["en"].format(**{k: v[0] if isinstance(v, tuple) else v for k, v in fmt.items()})
    pl = t["pl"].format(**{k: v[1] if isinstance(v, tuple) else v for k, v in fmt.items()}) if t["pl"] else ""
    return en, pl


def thousands(v: int, lang: str) -> str:
    return f"{v:,}" if lang == "en" else f"{v:,}".replace(",", " ")


def road_label(road: str) -> str:
    road = re.sub(r"(\d+)[a-z]$", r"\1", (road.split() or [""])[0])
    return road if road[:1] in ("A", "S") else f"DK {road}"


def trace_section(grid: HexGrid, proj, lines: list[list[list[float]]]) -> dict[tuple[int, int], float]:
    out: dict[tuple[int, int], float] = defaultdict(float)
    for line in lines:
        pts = [proj(lon, lat) for lon, lat in line]
        samples, s = [], 0.0
        for i, ((x0, y0), (x1, y1)) in enumerate(zip(pts, pts[1:])):
            seg = math.hypot(x1 - x0, y1 - y0)
            steps = max(1, math.ceil(seg / STEP_KM))
            for k in range(steps):
                samples.append((s + seg * k / steps, x0 + (x1 - x0) * k / steps, y0 + (y1 - y0) * k / steps))
            s += seg
        if pts:
            samples.append((s, *pts[-1]))
        trans, cur = [], None
        for d, x, y in samples:
            c = grid.cell_at(x, y)
            if c < 0:
                continue
            if cur is not None and c != cur:
                trans.append((d, cur, c))
            cur = c
        if not trans:
            continue
        bounds = [0.0] + [(t0[0] + t1[0]) / 2 for t0, t1 in zip(trans, trans[1:])] + [s]
        for (_, a, b), lo, hi in zip(trans, bounds, bounds[1:]):
            walk = hex_walk(grid, a, b) if b not in grid.neighbours(a) else [a, b]
            for u, v in zip(walk, walk[1:]):
                out[(u, v) if u < v else (v, u)] += (hi - lo) / (len(walk) - 1)
    return dict(out)


def build_graph(grid: HexGrid, proj, sections: list[dict]) -> dict[tuple[int, int], dict]:
    per_edge: dict[tuple[int, int], dict[str, tuple[float, dict]]] = defaultdict(dict)
    for s in sections:
        if s["hgv"] is None:
            continue
        for key, km in trace_section(grid, proj, s["lines"]).items():
            prev = per_edge[key].get(s["nr"], (0.0, s))[0]
            per_edge[key][s["nr"]] = (prev + km, s)
    graph = {}
    for key, secs in per_edge.items():
        km, s = max(secs.values(), key=lambda t: (t[1]["hgv"], t[0]))
        graph[key] = {"hgv": s["hgv"], "km": km, "road": road_label(s["road"]), "nr": s["nr"]}
    return graph


def road_links(graph: dict, infra: set[tuple[int, int]]) -> list[list]:
    return sorted([a, b, e["hgv"], e["road"]] for (a, b), e in graph.items() if (a, b) in infra)


def _sweep(adj: dict, src: int) -> tuple[dict, dict]:
    dist, prev, queue = {src: 0}, {}, deque([src])
    while queue:
        u = queue.popleft()
        for v in sorted(adj[u]):
            if v not in dist:
                dist[v], prev[v] = dist[u] + 1, u
                queue.append(v)
    return dist, prev


def longest_chain(links: set[tuple[int, int]]) -> list[int]:
    adj: dict[int, set[int]] = defaultdict(set)
    for a, b in links:
        adj[a].add(b)
        adj[b].add(a)
    seen, pieces = set(), []
    for n in sorted(adj):
        if n not in seen:
            piece = _sweep(adj, n)[0]
            seen |= set(piece)
            pieces.append(sorted(piece))
    start = max(pieces, key=lambda p: (sum(len(adj[n]) for n in p), -p[0]))[0]
    d, _ = _sweep(adj, start)
    u = max(sorted(d), key=lambda k: d[k])
    d, prev = _sweep(adj, u)
    v = max(sorted(d), key=lambda k: d[k])
    path = [v]
    while path[-1] != u:
        path.append(prev[path[-1]])
    return path


def corridors(grid: HexGrid, proj, sections: list[dict]) -> list[dict]:
    per_road: dict[str, list[tuple[dict, list]]] = defaultdict(list)
    for s in sections:
        if s["hgv"] is not None:
            per_road[road_label(s["road"])].append((s, list(trace_section(grid, proj, s["lines"]))))
    out = []
    for road, secs in per_road.items():
        links = {e for _, es in secs for e in es}
        if not links:
            continue
        path = longest_chain(links)
        on = {(u, v) if u < v else (v, u) for u, v in zip(path, path[1:])}
        picked = [s for s, es in secs if es and 2 * sum(e in on for e in es) >= len(es)]
        km = sum(s["len_km"] for s in picked)
        if not km:
            continue
        peak = max(picked, key=lambda s: (s["hgv"], s["nr"]))
        work = sum(s["hgv"] * s["len_km"] for s in picked)
        out.append({"id": road, "road": road, "length_km": round(km, 1), "value": round(work / km),
                    "value_peak": peak["hgv"], "peak_section": {"id": peak["nr"], "name": peak["name"]},
                    "work": round(work), "sections": len(picked),
                    "road_total_km": round(sum(s["len_km"] for s, _ in secs), 1), "path": path})
    return out


def rail_flows(cells: list[dict], regions: list[str]) -> tuple[list[dict], dict]:
    want = set(regions)
    cell = {(c["load"], c["unload"]): c for c in cells if c["load"] in want and c["unload"] in want and c["load"] != c["unload"]}
    flows, none, conf, miss = [], 0, 0, 0
    for i, a in enumerate(sorted(regions)):
        for b in sorted(regions)[i + 1:]:
            vals = []
            for k in ((a, b), (b, a)):
                c = cell.get(k)
                v = None if c is None else c["value"]
                vals.append(v)
                if v is None:
                    if c is not None and c["flag"] == "C":
                        conf += 1
                    else:
                        miss += 1
            got = [v for v in vals if v is not None]
            if got:
                flows.append({"a": a, "b": b, "value": round(sum(got)), "partial": len(got) < 2})
            else:
                none += 1
    return flows, {"pairs": none, "cells_confidential": conf, "cells_missing": miss}


def build() -> None:
    world = json.loads((WEB_DATA / "world.json").read_text())
    grid, proj = HexGrid(**world["grid"]), MapProjection(**world["projection"])
    gpr = load_interim_payload("gddkia_gpr")
    sections, year = gpr["data"]["sections"], gpr["data"]["year"]

    graph = build_graph(grid, proj, sections)
    infra = {tuple(sorted((a, b))) for a, b, *_ in json.loads((WEB_DATA / "infrastructure.json").read_text())["roads"]}
    links = road_links(graph, infra)
    cand = [c for c in corridors(grid, proj, sections) if c["length_km"] >= MIN_KM]
    cand.sort(key=lambda c: (-c["work"], c["road"]))
    top3 = [c for c in cand[:3]]
    top = tuple(", ".join(TEXTS["top"][lang].format(road=c["road"], value=thousands(c["value"], lang),
                                                    km=round(c["length_km"])) for c in top3) for lang in ("en", "pl"))
    corr = [{"id": c["id"], "rank": i, **{k: v for k, v in c.items() if k != "id"}} for i, c in enumerate(cand[:TOP_N], 1)]

    peak = max((s for s in sections if s["hgv"] is not None), key=lambda s: s["hgv"])
    stretch = re.sub(r"\bW\. ", "", re.sub(r"\s*/[^/]*/", "", peak["name"])).title()
    busiest = text("busiest", road=road_label(peak["road"]), stretch=stretch,
                   value=(thousands(peak["hgv"], "en"), thousands(peak["hgv"], "pl")))
    rule, rule_pl = text("rule", n=len(corr), year=year, min_km=MIN_KM, top=top, busiest=busiest)
    note, note_pl = text("path_note")
    lnote, lnote_pl = text("links_note", year=year)
    unit, unit_pl = text("unit_label")

    rago = load_interim_payload("eurostat_rago")
    cities = [c for c in json.loads((WEB_DATA / "cities.json").read_text()) if c["tier"] == "city"]
    rail = build_rail(cities, rago["data"], world["owner"])

    doc = {
        "version": 2,
        "vintage": f"GDDKiA GPR {year}; Eurostat tran_r_rago {rago['data']['year']}",
        "year": year,
        "sources": ["gddkia_gpr", "eurostat_rago"],
        "unit": "heavy_vehicles_per_day",
        "unit_label": unit, "unit_label_pl": unit_pl,
        "rule": rule, "rule_pl": rule_pl,
        "path_note": note, "path_note_pl": note_pl,
        "links_note": lnote, "links_note_pl": lnote_pl,
        "corridors": corr,
        "links": links,
        "rail": rail,
    }
    write_web("trade.json", doc)
    print(f"    {len(graph)} traced links, {len(links)} on infrastructure road links; {len(cand)} corridors of "
          f">= {MIN_KM} km, {len(corr)} kept; top: {corr[0]['road']} {corr[0]['length_km']} km {corr[0]['value']}; "
          f"rail: {len(rail['flows'])} pairs, {rail['suppressed']} suppressed")


def build_rail(cities: list[dict], rago: dict, owner: list) -> dict:
    anchors, regions = {}, []
    for code, (abbr, name, override) in REGIONS.items():
        pool = [c for c in cities if abbr in c["states"]]
        c = next((c for c in pool if c["name"] == override), None) if override else max(pool, key=lambda c: c["population"])
        if c is None:
            raise ValueError(f"no anchor city for {code}")
        anchors[code] = c
        regions.append({"id": code, "name": name, "cell": c["cell"], "x": c["x"], "y": c["y"]})
    codes = [r["id"] for r in regions]
    flows, sup = rail_flows(rago["cells"], codes)
    n_pairs = len(codes) * (len(codes) - 1) // 2
    rule, rule_pl = text("rail_rule", year=rago["year"])
    note, note_pl = text("rail_note", cells=len(codes) * (len(codes) - 1), conf=sup["cells_confidential"],
                         miss=sup["cells_missing"], pairs=sup["pairs"], all_pairs=n_pairs)
    unit, unit_pl = text("rail_unit_label")
    return {"unit": "t", "unit_label": unit, "unit_label_pl": unit_pl, "year": rago["year"], "level": "nuts2",
            "rule": rule, "rule_pl": rule_pl, "note": note, "note_pl": note_pl,
            "suppressed": sup["pairs"], "suppressed_cells": sup["cells_confidential"], "missing_cells": sup["cells_missing"],
            "regions": regions, "flows": flows}


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "trade.json"
    if not path.exists():
        return [("NOTE", "trade.json not built (run: build trade --deps)")]
    doc = json.loads(path.read_text())
    keys = ("version", "vintage", "year", "sources", "unit", "unit_label", "unit_label_pl", "rule", "rule_pl", "path_note",
            "path_note_pl", "links_note", "links_note_pl", "corridors", "links", "rail")
    missing = [k for k in keys if k not in doc]
    if missing:
        return [("FAIL", f"trade.json lacks {missing}")]
    out = []
    if doc["version"] != 2:
        out.append(("FAIL", f"trade.json version {doc['version']!r} (expected 2)"))
    wpath = Path(web_dir) / "world.json"
    world = json.loads(wpath.read_text()) if wpath.exists() else None
    grid = HexGrid(**world["grid"]) if world and "grid" in world else None
    land = (world or {}).get("owner") or []

    def on_land(c):
        return isinstance(c, int) and grid is not None and 0 <= c < grid.size and (not land or land[c] >= 0)

    probs = []
    cs = doc["corridors"]
    for i, c in enumerate(cs, 1):
        if c.get("rank") != i:
            probs.append(f"corridor {i}: rank {c.get('rank')!r}")
        for k in ("value", "value_peak", "work"):
            if not isinstance(c.get(k), int) or c[k] <= 0:
                probs.append(f"corridor {i} {c.get('road')}: {k} {c.get(k)!r}")
        if not (isinstance(c.get("length_km"), (int, float)) and c["length_km"] >= MIN_KM):
            probs.append(f"corridor {i} {c.get('road')}: length_km {c.get('length_km')!r}")
        if isinstance(c.get("value"), int) and isinstance(c.get("value_peak"), int) and c["value_peak"] < c["value"]:
            probs.append(f"corridor {i} {c.get('road')}: value_peak below value")
        if not (c.get("peak_section") or {}).get("id"):
            probs.append(f"corridor {i} {c.get('road')}: no peak_section")
        p = c.get("path")
        if not p:
            probs.append(f"corridor {i} {c.get('road')}: no path")
        elif grid is not None:
            if not all(isinstance(x, int) and 0 <= x < grid.size for x in p):
                probs.append(f"corridor {i} {c['road']}: path cell outside the grid")
            elif any(v not in grid.neighbours(u) for u, v in zip(p, p[1:])):
                probs.append(f"corridor {i} {c['road']}: path is not continuous")
    works = [c.get("work") for c in cs]
    if all(isinstance(w, int) for w in works) and works != sorted(works, reverse=True):
        probs.append("corridors are not sorted by work")
    if len({c.get("road") for c in cs}) != len(cs):
        probs.append("duplicate roads")
    if len(cs) != TOP_N:
        probs.append(f"{len(cs)} corridors, expected {TOP_N}")
    pairs = [(l[0], l[1]) for l in doc["links"]]
    if len(set(pairs)) != len(pairs):
        probs.append("duplicate links")
    for l in doc["links"]:
        if not (len(l) == 4 and l[0] < l[1] and isinstance(l[2], int) and l[2] > 0 and l[3]):
            probs.append(f"bad link {l}")
            break
    if grid is not None and any(b not in grid.neighbours(a) for a, b, *_ in doc["links"]):
        probs.append("a link joins cells that are not neighbours")
    if any(not doc.get(k) for k in ("rule", "path_note", "links_note", "unit_label")):
        probs.append("an English text is empty")
    if probs:
        out.append(("FAIL", f"trade.json roads: {len(probs)} problems, e.g. {probs[:3]}"))
    else:
        top = cs[0]
        out.append(("PASS", f"trade.json roads: {len(cs)} corridors, {len(doc['links'])} links; #1 {top['road']} "
                            f"{top['length_km']} km, {top['value']:,} heavy vehicles/day"))

    rail = doc["rail"]
    rp = []
    ids = [r.get("id") for r in rail.get("regions", [])]
    for k in ("unit", "unit_label", "unit_label_pl", "year", "level", "rule", "rule_pl", "note", "note_pl", "suppressed", "regions", "flows"):
        if k not in rail:
            rp.append(f"rail lacks {k}")
    if not rp:
        for r in rail["regions"]:
            if grid is not None and not on_land(r.get("cell")):
                rp.append(f"region {r.get('id')} anchor is not Polish land")
        seen = set()
        for f in rail["flows"]:
            if not (f.get("a") in ids and f.get("b") in ids and f["a"] < f["b"]):
                rp.append(f"flow {f.get('a')}-{f.get('b')} is not an ordered pair of regions")
            elif (f["a"], f["b"]) in seen:
                rp.append(f"duplicate flow {f['a']}-{f['b']}")
            seen.add((f.get("a"), f.get("b")))
            if not isinstance(f.get("value"), int) or f["value"] < 0 or not isinstance(f.get("partial"), bool):
                rp.append(f"flow {f.get('a')}-{f.get('b')}: bad value or partial")
        n = len(ids) * (len(ids) - 1) // 2
        if len(rail["flows"]) + rail["suppressed"] != n:
            rp.append(f"{len(rail['flows'])} flows + {rail['suppressed']} suppressed != {n} pairs")
    if rp:
        out.append(("FAIL", f"trade.json rail: {len(rp)} problems, e.g. {rp[:3]}"))
    else:
        out.append(("PASS", f"trade.json rail: {len(ids)} regions, {len(rail['flows'])} pairs published "
                            f"({sum(f['partial'] for f in rail['flows'])} partial), {rail['suppressed']} withheld"))
    size = path.stat().st_size
    if size > SIZE_LIMIT:
        out.append(("WARN", f"trade.json is {size / 1e3:.0f} kB (eager files should stay under ~{SIZE_LIMIT // 1000} kB)"))
    return out
