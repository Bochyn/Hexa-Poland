from __future__ import annotations

import json
import math
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

from ..core.country import GRID
from ..core.simplify import _segment_distance
from ..core.store import load_interim, load_interim_payload, write_web
from ..sources.natural_earth import TAG

REQUIRES = ["natural_earth", "world.json"]
PRODUCES = ["neighbours.json"]

GROW_X, GROW_Y = 2700.0, 1500.0
TOL_NEAR, TOL_FAR, TOL_DIV = 0.25, 6.0, 250.0
SMOOTH_UNTIL, CHAIKIN_PASSES = 900.0, 2
POST_TOL = 0.5
POST_MIN = 0.1
MIN_RING_KM2 = 0.2
EXTEND_KM = 6.0
RASTER_KM = 5.0
LABEL_PADS = (60.0, 200.0, 600.0)
LABEL_MIN_R, LABEL_SEP, LABEL_SEP_NEAR, LABEL_MAX = 12.0, 120.0, 60.0, 24
MAX_BYTES = 400_000
RULE_KEYS = ("window", "outlines", "borders", "cells", "labels")
POL = "POL"


def rect_distance(p, rect):
    dx = max(rect[0] - p[0], 0.0, p[0] - rect[2])
    dy = max(rect[1] - p[1], 0.0, p[1] - rect[3])
    return math.hypot(dx, dy)


def simplify_var(pts, tol_at):
    n = len(pts)
    if n < 3:
        return list(pts)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        lo, hi = stack.pop()
        if hi - lo < 2:
            continue
        a, b = pts[lo], pts[hi]
        best, best_i = 0.0, -1
        for i in range(lo + 1, hi):
            excess = _segment_distance(pts[i], a, b) - tol_at(pts[i])
            if excess > best:
                best, best_i = excess, i
        if best_i >= 0:
            keep[best_i] = True
            stack.append((lo, best_i))
            stack.append((best_i, hi))
    return [p for p, k in zip(pts, keep) if k]


def chaikin(pts, free, passes):
    for _ in range(passes):
        if len(pts) < 3:
            break
        out = [pts[0]]
        for i in range(1, len(pts) - 1):
            p = pts[i]
            if not free(p):
                out.append(p)
                continue
            a, b = pts[i - 1], pts[i + 1]
            out.append((p[0] + 0.25 * (a[0] - p[0]), p[1] + 0.25 * (a[1] - p[1])))
            out.append((p[0] + 0.25 * (b[0] - p[0]), p[1] + 0.25 * (b[1] - p[1])))
        out.append(pts[-1])
        pts = out
    return pts


def smooth_run(pts, rect):
    def tol_at(p):
        return min(max(rect_distance(p, rect) / TOL_DIV, TOL_NEAR), TOL_FAR)

    def post_at(p):
        return max(POST_TOL * tol_at(p), POST_MIN)

    run = simplify_var(pts, tol_at)
    run = chaikin(run, lambda p: rect_distance(p, rect) < SMOOTH_UNTIL, CHAIKIN_PASSES)
    return simplify_var(run, post_at)


def process_ring(keys, xy, shared, rect):
    pts = [xy[k] for k in keys]
    n = len(pts)
    cuts = [i for i, k in enumerate(keys) if k in shared]
    if not cuts:
        far = max(range(n), key=lambda i: math.hypot(pts[i][0] - pts[0][0], pts[i][1] - pts[0][1]))
        cuts = [0, far] if far else [0]
    out = []
    for a, b in zip(cuts, cuts[1:] + [cuts[0] + n]):
        run = [pts[i % n] for i in range(a, b + 1)]
        out += smooth_run(run, rect)[:-1]
    return out


def clip_ring(ring, rect):
    x0, y0, x1, y1 = rect
    edges = (
        (lambda p: p[0] >= x0, lambda a, b: (x0, a[1] + (b[1] - a[1]) * (x0 - a[0]) / (b[0] - a[0]))),
        (lambda p: p[0] <= x1, lambda a, b: (x1, a[1] + (b[1] - a[1]) * (x1 - a[0]) / (b[0] - a[0]))),
        (lambda p: p[1] >= y0, lambda a, b: (a[0] + (b[0] - a[0]) * (y0 - a[1]) / (b[1] - a[1]), y0)),
        (lambda p: p[1] <= y1, lambda a, b: (a[0] + (b[0] - a[0]) * (y1 - a[1]) / (b[1] - a[1]), y1)),
    )
    for inside, cross in edges:
        if not ring:
            return []
        out = []
        prev = ring[-1]
        for cur in ring:
            if inside(cur):
                if not inside(prev):
                    out.append(cross(prev, cur))
                out.append(cur)
            elif inside(prev):
                out.append(cross(prev, cur))
            prev = cur
        ring = out
    return ring


def clip_line(line, rect):
    x0, y0, x1, y1 = rect
    pieces, cur = [], []
    for a, b in zip(line, line[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        t0, t1 = 0.0, 1.0
        for p, q in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
            if p == 0:
                if q < 0:
                    t0, t1 = 1.0, 0.0
                    break
            else:
                t = q / p
                if p < 0:
                    t0 = max(t0, t)
                else:
                    t1 = min(t1, t)
        if t0 > t1:
            if len(cur) > 1:
                pieces.append(cur)
            cur = []
            continue
        pa = (a[0] + t0 * dx, a[1] + t0 * dy)
        pb = (a[0] + t1 * dx, a[1] + t1 * dy)
        if cur and cur[-1] == pa:
            cur.append(pb)
        else:
            if len(cur) > 1:
                pieces.append(cur)
            cur = [pa, pb]
        if t1 < 1.0:
            pieces.append(cur)
            cur = []
    if len(cur) > 1:
        pieces.append(cur)
    return pieces


def ring_area(ring):
    s = 0.0
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        s += ax * by - bx * ay
    return abs(s) / 2


def shared_keys(rings_by_country):
    users = defaultdict(set)
    for cid, rings in rings_by_country.items():
        for ring in rings:
            for k in ring:
                users[k].add(cid)
    return {k for k, u in users.items() if len(u) > 1}


def border_lines(rings_by_country, xy, pol_keys, extend_km=EXTEND_KM):
    users = defaultdict(set)
    for cid, rings in rings_by_country.items():
        for ring in rings:
            for a, b in zip(ring, ring[1:] + ring[:1]):
                if a != b:
                    users[frozenset((a, b))].add(cid)
    adj = defaultdict(set)
    for e, u in users.items():
        if len(u) >= 2 and POL not in u:
            a, b = tuple(e)
            adj[a].add(b)
            adj[b].add(a)
    used, chains = set(), []

    def walk(start, nxt):
        chain = [start, nxt]
        used.add(frozenset(chain))
        while len(adj[chain[-1]]) == 2:
            a, b = adj[chain[-1]]
            step = b if a == chain[-2] else a
            e = frozenset((chain[-1], step))
            if e in used:
                break
            used.add(e)
            chain.append(step)
        return chain

    for v in sorted(adj):
        if len(adj[v]) != 2:
            for w in sorted(adj[v]):
                if frozenset((v, w)) not in used:
                    chains.append(walk(v, w))
    for v in sorted(adj):
        for w in sorted(adj[v]):
            if frozenset((v, w)) not in used:
                chains.append(walk(v, w))
    lines = []
    for chain in chains:
        pts = [xy[k] for k in chain]
        if chain[0] in pol_keys and len(pts) > 1:
            pts.insert(0, _extended(pts[1], pts[0], extend_km))
        if chain[-1] in pol_keys and len(pts) > 1:
            pts.append(_extended(pts[-2], pts[-1], extend_km))
        lines.append(pts)
    return lines


def _extended(a, b, km):
    d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    return (b[0] + (b[0] - a[0]) / d * km, b[1] + (b[1] - a[1]) / d * km)


def crossings(rings, y0, step, rows):
    cols = [[] for _ in range(rows)]
    for ring in rings:
        for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
            if ay == by:
                continue
            lo, hi = (ay, by) if ay < by else (by, ay)
            j0, j1 = max(math.ceil((lo - y0) / step), 0), min(math.ceil((hi - y0) / step) - 1, rows - 1)
            for j in range(j0, j1 + 1):
                cols[j].append(ax + (bx - ax) * (y0 + j * step - ay) / (by - ay))
    for c in cols:
        c.sort()
    return cols


def inside(xs, x):
    return (len(xs) - bisect_right(xs, x)) % 2 == 1


def rasterize(ids, width, height, x0, y0, step, rings, value):
    for j, xs in enumerate(crossings(rings, y0 + step / 2, step, height)):
        for a, b in zip(xs[::2], xs[1::2]):
            i0, i1 = max(math.ceil((a - x0) / step - 0.5), 0), min(math.ceil((b - x0) / step - 0.5) - 1, width - 1)
            for i in range(i0, i1 + 1):
                ids[j * width + i] = value


def distance_field(ids, width, height):
    inf = float("inf")
    d = [inf] * (width * height)
    for j in range(height):
        for i in range(width):
            v = ids[j * width + i]
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                a, b = i + di, j + dj
                if not (0 <= a < width and 0 <= b < height) or ids[b * width + a] != v:
                    d[j * width + i] = 0.5
                    break
    r2 = math.sqrt(2)
    for j in range(height):
        for i in range(width):
            k = j * width + i
            best = d[k]
            if i > 0:
                best = min(best, d[k - 1] + 1)
            if j > 0:
                best = min(best, d[k - width] + 1)
                if i > 0:
                    best = min(best, d[k - width - 1] + r2)
                if i < width - 1:
                    best = min(best, d[k - width + 1] + r2)
            d[k] = best
    for j in range(height - 1, -1, -1):
        for i in range(width - 1, -1, -1):
            k = j * width + i
            best = d[k]
            if i < width - 1:
                best = min(best, d[k + 1] + 1)
            if j < height - 1:
                best = min(best, d[k + width] + 1)
                if i < width - 1:
                    best = min(best, d[k + width + 1] + r2)
                if i > 0:
                    best = min(best, d[k + width - 1] + r2)
            d[k] = best
    return d


def pick_labels(dist, ids, width, height, x0, y0, step, cid, min_r=LABEL_MIN_R, sep=LABEL_SEP, max_n=LABEL_MAX):
    cand = []
    for j in range(height):
        for i in range(width):
            k = j * width + i
            if ids[k] != cid or dist[k] * step < min_r:
                continue
            v = dist[k]
            if all(dist[b * width + a] <= v for a in range(max(i - 1, 0), min(i + 2, width))
                   for b in range(max(j - 1, 0), min(j + 2, height))):
                cand.append((-v, j, i))
    out = []
    for nv, j, i in sorted(cand):
        x, y = x0 + (i + 0.5) * step, y0 + (j + 0.5) * step
        if all(math.hypot(x - ox, y - oy) >= sep for ox, oy, _ in out):
            out.append((x, y, -nv * step))
            if len(out) == max_n:
                break
    return [[round(x, 1), round(y, 1), round(r, 1)] for x, y, r in out]


def merge_labels(cands, max_n=LABEL_MAX):
    out = []
    for r, x, y, sep in sorted(cands, key=lambda c: (-c[0], c[2], c[1])):
        if all(math.hypot(x - ox, y - oy) >= max(sep, osep) for ox, oy, _, osep in out):
            out.append((x, y, r, sep))
            if len(out) == max_n:
                break
    return [[x, y, r] for x, y, r, _ in out]


def _grid_size():
    from math import sqrt
    radius = GRID.radius
    return (GRID.cols + 0.5) * sqrt(3) * radius, (GRID.rows - 1) * 1.5 * radius + 2 * radius


def _flat(ring):
    pts = []
    for x, y in ring:
        q = (round(x, 1), round(y, 1))
        if not pts or pts[-1] != q:
            pts.append(q)
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    if len(pts) < 3 or ring_area(pts) < MIN_RING_KM2:
        return None
    pts.append(pts[0])
    return pts


def _texts(w, h, window, stats):
    x0, y0, x1, y1 = window
    pads = ", ".join(f"{p:g}" for p in LABEL_PADS[:-1]) + f" and {LABEL_PADS[-1]:g}"
    pads_pl = ", ".join(f"{p:g}" for p in LABEL_PADS[:-1]) + f" i {LABEL_PADS[-1]:g}"
    en = {
        "window": f"The grid rectangle (0, 0, {w:g}, {h:g}) km grown by {GROW_X:g} km west and east and {GROW_Y:g} km north "
                  f"and south: x from {x0:g} to {x1:g}, y from {y0:g} to {y1:g} (map km). Rings and lines are clipped to it.",
        "outlines": f"Natural Earth {TAG} 1:50m countries and lakes in the map projection: {stats['countries']} countries with "
                    f"land in the window, Poland included, {stats['rings']} rings, {stats['vertices']} vertices, "
                    f"{stats['lakes']} lakes. Each ring is cut at the vertices it shares with another country (these never "
                    f"move) and every run between them is simplified (Douglas-Peucker, tolerance = distance from the grid "
                    f"rectangle / {TOL_DIV:g}, between {TOL_NEAR:g} and {TOL_FAR:g} km), smoothed by {CHAIKIN_PASSES} passes "
                    f"of Chaikin corner cutting where that distance is under {SMOOTH_UNTIL:g} km, then thinned again at "
                    f"{POST_TOL:g} of the tolerance (at least {POST_MIN:g} km). Rings under {MIN_RING_KM2:g} km² are dropped. "
                    f"Coordinates are rounded to 0.1 km.",
        "borders": f"{stats['borders']} lines ({stats['border_km']:.0f} km) along the edges that two countries share, neither "
                   f"of them Poland, chained at their end vertices, smoothed like the coast (Chaikin, {CHAIKIN_PASSES} passes under {SMOOTH_UNTIL:g} km) and thinned at the same fine tolerance. A line that ends at a vertex "
                   f"of Poland's ring is extended {EXTEND_KM:g} km straight on, so it reaches under the Polish hexes.",
        "cells": f"For each of the {GRID.size} hexes of the map, the country whose rings hold the hex centre "
                 f"(lakes not cut out); -1 where no ring holds it (sea).",
        "labels": f"{RASTER_KM:g} km rasters over the grid rectangle grown by {pads} km, each point holding the country "
                  f"(lakes count as not land; outside a raster counts as an edge, so the small ones give maxima close to "
                  f"Poland). For each country other than Poland the local maxima of the distance to the nearest point that "
                  f"is not the same country, merged from the three rasters, largest first, at least {LABEL_SEP_NEAR:g} km "
                  f"apart for those of the {LABEL_PADS[0]:g} km raster and {LABEL_SEP:g} km otherwise, r of at least "
                  f"{LABEL_MIN_R:g} km, at most {LABEL_MAX} per country. r is that distance in km.",
    }
    pl = {
        "window": f"Prostokąt siatki (0, 0, {w:g}, {h:g}) km powiększony o {GROW_X:g} km na zachód i wschód oraz {GROW_Y:g} km "
                  f"na północ i południe: x od {x0:g} do {x1:g}, y od {y0:g} do {y1:g} (km mapy). Kontury i linie są do niego przycięte.",
        "outlines": f"Kraje i jeziora Natural Earth {TAG} 1:50m w odwzorowaniu mapy: {stats['countries']} krajów z lądem w oknie, "
                    f"razem z Polską, {stats['rings']} konturów, {stats['vertices']} wierzchołków, {stats['lakes']} jezior. "
                    f"Każdy kontur jest cięty w wierzchołkach wspólnych z innym krajem (te nigdy się nie przesuwają), a każdy "
                    f"odcinek między nimi jest upraszczany (Douglas-Peucker, tolerancja = odległość od prostokąta siatki / "
                    f"{TOL_DIV:g}, od {TOL_NEAR:g} do {TOL_FAR:g} km), wygładzany {CHAIKIN_PASSES} przebiegami ścinania "
                    f"narożników Chaikina tam, gdzie ta odległość jest mniejsza niż {SMOOTH_UNTIL:g} km, i ponownie "
                    f"przerzedzany przy {POST_TOL:g} tolerancji (co najmniej {POST_MIN:g} km). Kontury poniżej "
                    f"{MIN_RING_KM2:g} km² są pomijane. Współrzędne zaokrąglono do 0,1 km.",
        "borders": f"{stats['borders']} linii ({stats['border_km']:.0f} km) wzdłuż krawędzi wspólnych dla dwóch krajów, z których "
                   f"żaden nie jest Polską, łączonych w końcowych wierzchołkach, wygładzanych jak wybrzeże (Chaikin, {CHAIKIN_PASSES} przebiegi poniżej {SMOOTH_UNTIL:g} km) i przerzedzanych tą samą drobną tolerancją. Linia "
                   f"kończąca się w wierzchołku konturu Polski jest przedłużona o {EXTEND_KM:g} km prosto, żeby sięgała pod "
                   f"polskie heksy.",
        "cells": f"Dla każdego z {GRID.size} heksów z mapy: kraj, którego kontury obejmują środek heksa (jeziora nie są "
                 f"wycinane); -1, gdy żaden kontur go nie obejmuje (morze).",
        "labels": f"Rastry {RASTER_KM:g} km nad prostokątem siatki powiększonym o {pads_pl} km, każdy punkt z przypisanym krajem "
                  f"(jeziora liczą się jako nie-ląd; poza rastrem to krawędź, więc małe rastry dają maksima blisko Polski). "
                  f"Dla każdego kraju poza Polską lokalne maksima odległości do najbliższego punktu, który nie należy do "
                  f"tego samego kraju, scalone z trzech rastrów, od największego, co najmniej {LABEL_SEP_NEAR:g} km od "
                  f"siebie dla maksimów rastra {LABEL_PADS[0]:g} km i {LABEL_SEP:g} km dla pozostałych, z r co najmniej "
                  f"{LABEL_MIN_R:g} km, najwyżej {LABEL_MAX} na kraj. r to ta odległość w km.",
    }
    return en, pl


def build() -> None:
    from ..core.country import PROJECTION as proj

    ne = load_interim("natural_earth")
    w, h = _grid_size()
    grid_rect = (0.0, 0.0, w, h)
    window = (-GROW_X, -GROW_Y, w + GROW_X, h + GROW_Y)

    xy: dict = {}
    names: dict = {}
    keyed: dict[str, list[list]] = defaultdict(list)
    for c in ne["wide_countries"]:
        names[c["id"]] = (c["name"], c["name_pl"])
        for ring in c["rings"]:
            ring = [tuple(p) for p in ring]
            if len(ring) > 1 and ring[0] == ring[-1]:
                ring = ring[:-1]
            pts = [xy.setdefault(k, proj(*k)) for k in ring]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            if len(ring) >= 3 and max(xs) >= window[0] and min(xs) <= window[2] and max(ys) >= window[1] and min(ys) <= window[3]:
                keyed[c["id"]].append(ring)

    shared = shared_keys(keyed)
    pol_keys = {k for ring in keyed[POL] for k in ring}

    countries = []
    for cid in sorted(keyed):
        rings = []
        for ring in keyed[cid]:
            out = clip_ring(process_ring(ring, xy, shared, grid_rect), window)
            flat = _flat(out)
            if flat:
                rings.append(flat)
        if rings:
            countries.append({"id": cid, "name": names[cid][0], "name_pl": names[cid][1], "rings": rings})
    index = {c["id"]: i for i, c in enumerate(countries)}

    lakes = []
    for lake in ne["wide_lakes"]:
        for ring in lake["rings"]:
            keys = [tuple(p) for p in ring]
            if len(keys) > 1 and keys[0] == keys[-1]:
                keys = keys[:-1]
            if len(keys) < 3:
                continue
            pts = {k: proj(*k) for k in keys}
            flat = _flat(clip_ring(process_ring(keys, pts, set(), grid_rect), window))
            if flat:
                lakes.append(flat)

    borders = []
    for line in border_lines(keyed, xy, pol_keys):
        line = chaikin(line, lambda p: rect_distance(p, grid_rect) < SMOOTH_UNTIL, CHAIKIN_PASSES)
        line = simplify_var(line, lambda p: max(POST_TOL * min(max(rect_distance(p, grid_rect) / TOL_DIV, TOL_NEAR), TOL_FAR), POST_MIN))
        for piece in clip_line(line, window):
            pts = []
            for p in piece:
                q = (round(p[0], 1), round(p[1], 1))
                if not pts or pts[-1] != q:
                    pts.append(q)
            if len(pts) > 1:
                borders.append(pts)
    border_km = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for line in borders for a, b in zip(line, line[1:]))

    cell_country = [-1] * GRID.size
    for ci, c in enumerate(countries):
        rows = crossings([r[:-1] for r in c["rings"]], 0.0, 1.5 * GRID.radius, GRID.rows)
        for row in range(GRID.rows):
            if not rows[row]:
                continue
            for col in range(GRID.cols):
                i = GRID.index(col, row)
                if cell_country[i] < 0 and inside(rows[row], GRID.center(col, row)[0]):
                    cell_country[i] = ci

    pool = defaultdict(list)
    for wi, pad in enumerate(LABEL_PADS):
        rx0, ry0 = -pad, -pad
        rw, rh = math.ceil((w + 2 * pad) / RASTER_KM), math.ceil((h + 2 * pad) / RASTER_KM)
        ids = [-1] * (rw * rh)
        for ci, c in enumerate(countries):
            rasterize(ids, rw, rh, rx0, ry0, RASTER_KM, [r[:-1] for r in c["rings"]], ci)
        for lake in lakes:
            rasterize(ids, rw, rh, rx0, ry0, RASTER_KM, [lake[:-1]], -1)
        dist = distance_field(ids, rw, rh)
        for ci, c in enumerate(countries):
            if c["id"] != POL:
                sep = LABEL_SEP_NEAR if wi == 0 else LABEL_SEP
                for x, y, r in pick_labels(dist, ids, rw, rh, rx0, ry0, RASTER_KM, ci, sep=sep, max_n=LABEL_MAX):
                    pool[ci].append((r, x, y, sep))
    for ci, c in enumerate(countries):
        c["labels"] = merge_labels(pool[ci])

    stats = {
        "countries": len(countries),
        "rings": sum(len(c["rings"]) for c in countries),
        "vertices": sum(len(r) - 1 for c in countries for r in c["rings"]),
        "lakes": len(lakes),
        "borders": len(borders),
        "border_km": border_km,
    }
    rules, rules_pl = _texts(round(w, 1), round(h, 1), tuple(round(v, 1) for v in window), stats)
    doc = {
        "version": 1,
        "vintage": load_interim_payload("natural_earth")["vintage"],
        "sources": ["natural_earth"],
        "window": {"x0": round(window[0], 1), "y0": round(window[1], 1), "x1": round(window[2], 1), "y1": round(window[3], 1)},
        "countries": [
            {**c, "rings": [[round(v, 1) for p in r for v in p] for r in c["rings"]]} for c in countries
        ],
        "lakes": [[round(v, 1) for p in r for v in p] for r in lakes],
        "borders": [[round(v, 1) for p in b for v in p] for b in borders],
        "cell_country": cell_country,
        "rules": rules,
        "rules_pl": rules_pl,
    }
    print(f"    {stats['countries']} countries, {stats['rings']} rings, {stats['vertices']} vertices, {stats['lakes']} lakes, "
          f"{stats['borders']} borders ({border_km:.0f} km)")
    write_web("neighbours.json", doc)


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "neighbours.json"
    if not path.exists():
        return [("NOTE", "neighbours.json not built (optional; the map falls back to foreign hexes)")]
    out: list[tuple[str, str]] = []

    def fail(msg):
        out.append(("FAIL", f"neighbours.json {msg}"))

    size = path.stat().st_size
    if size >= MAX_BYTES:
        fail(f"is {size} bytes, limit {MAX_BYTES}")
    try:
        doc = json.loads(path.read_text())
        win = doc["window"]
        x0, y0, x1, y1 = (win[k] for k in ("x0", "y0", "x1", "y1"))
        if doc["version"] != 1 or doc["sources"] != ["natural_earth"] or not (x0 < x1 and y0 < y1):
            fail("has a wrong version, sources or window")
            return out
        countries, lakes, borders, cells = doc["countries"], doc["lakes"], doc["borders"], doc["cell_country"]
    except (KeyError, TypeError, ValueError) as e:
        fail(f"is not valid: {e!r}")
        return out

    def bad_points(flat):
        return any(not (isinstance(v, (int, float)) and math.isfinite(v)) for v in flat) or any(
            not (x0 <= flat[i] <= x1 and y0 <= flat[i + 1] <= y1) for i in range(0, len(flat) - 1, 2))

    def bad_ring(r):
        return len(r) < 8 or len(r) % 2 or r[:2] != r[-2:] or bad_points(r)

    ids = [c.get("id") for c in countries]
    if POL not in ids:
        fail("has no POL")
    for c in countries:
        cid = c.get("id")
        if not c.get("rings") or any(bad_ring(r) for r in c["rings"]):
            fail(f"country {cid} has an invalid ring (needs an even length of at least 8, closed, inside the window)")
        if cid == POL:
            if c.get("labels") != []:
                fail("POL must have no labels")
            continue
        if not c.get("name") or not c.get("name_pl"):
            fail(f"country {cid} lacks name or name_pl")
        for lab in c.get("labels", []):
            if len(lab) != 3 or not (x0 <= lab[0] <= x1 and y0 <= lab[1] <= y1) or lab[2] <= 0:
                fail(f"country {cid} has an invalid label {lab}")
                break
    if any(bad_ring(r) for r in lakes):
        fail("has an invalid lake ring")
    if any(len(b) < 4 or len(b) % 2 or bad_points(b) for b in borders):
        fail("has an invalid border line")
    if len(cells) != GRID.size or any(not isinstance(v, int) or not -1 <= v < len(countries) for v in cells):
        fail(f"cell_country must hold {GRID.size} integers in -1..{len(countries) - 1}")
    for key in ("rules", "rules_pl"):
        if not isinstance(doc.get(key), dict) or set(doc[key]) != set(RULE_KEYS) or not all(
                isinstance(v, str) and v.strip() for v in doc[key].values()):
            fail(f"{key} must hold non-empty texts for {', '.join(RULE_KEYS)}")
    return out
