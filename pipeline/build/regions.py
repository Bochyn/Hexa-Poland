from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

from ..core.geo import MapProjection, Shape
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web

REQUIRES = ["gdos_mezoregiony", "pl_prg", "pl_parki", "world.json"]
PRODUCES = ["regions.json"]

MIN_CELLS = 15
MOUNTAIN_M = 600
SMALL_MIN_KM = 2.0
AREA_ROW_KM = 0.5
LABEL_ROW_KM = 1.0
MIN_SIZE_KM, MAX_SIZE_KM = 5.0, 40.0
ELONGATION = 1.5
MAX_TILT = 60.0
EM = 0.6

TEXTS = {
    "rule": {
        "en": "Regions are the {total} mesoregions of the GDOŚ layer GDOS:Mezoregiony, names and codes as the service writes "
              "them; the macroregion is left empty because the layer carries none. The area is the part inside Polish land "
              "(voivodeship outlines of the PRG without the lagoons), estimated from rows of 0.5 km and so accurate to about "
              "1%. The hexes of a region are the Polish land hexes whose centre lies in the region (a hex goes to the first region by code "
              "when outlines overlap). Every region with at least {n} hexes is a candidate for a map label, and so is every smaller region that has "
              "a hex inside a national park (GDOŚ outline) or whose hexes stand on average at least {m} m above sea level; "
              "the others are listed without a label. The label point is the deepest point (pole of inaccessibility, 1 km grid) of the largest piece "
              "inside Polish land. The angle follows the main axis of that piece when it is at least 1.5 times longer than "
              "wide and tilted by no more than 60 degrees, else 0. The size is the font height in map km: at most 0.8 of "
              "the breadth across the label, at most what lets the name fit the length along it (0.6 em a character, 90% "
              "of the length) and at most half the square root of the area, kept between 5 and 40 km. Where two label boxes would overlap, the label of "
              "the label of the region with fewer hexes shrinks in 5% steps until they clear, so a region that qualified by park or "
              "height (under {n} hexes) always yields to a larger one; its floor is 2 km, the others' 5 km, and a label that still "
              "overlaps at its floor is left out.",
        "pl": "Regiony to {total} mezoregionów warstwy GDOŚ GDOS:Mezoregiony, nazwy i kody tak, jak podaje usługa; "
              "makroregion zostaje pusty, bo warstwa go nie zawiera. Powierzchnia to część w granicach lądu Polski (obrysy "
              "województw z PRG bez zalewów), oszacowana z wierszy co 0,5 km, więc dokładna do około 1%. Heksy regionu to heksy lądu "
              "Polski, których środek leży w regionie (przy nakładających się obrysach heks trafia do pierwszego regionu "
              "według kodu). Kandydatem do etykiety na mapie jest każdy region z co najmniej {n} heksami oraz każdy mniejszy region, który ma heks "
              "w parku narodowym (obrys GDOŚ) albo którego heksy leżą średnio co najmniej {m} m n.p.m.; pozostałe są wypisane bez etykiety. "
              "Punkt etykiety to najgłębszy punkt (biegun niedostępności, siatka 1 km) największego kawałka w granicach "
              "lądu Polski. Kąt biegnie wzdłuż głównej osi tego kawałka, gdy jest on co najmniej 1,5 raza dłuższy niż "
              "szeroki, a oś nachylona o najwyżej 60 stopni, w przeciwnym razie 0. Rozmiar to wysokość czcionki w km mapy: "
              "najwyżej 0,8 szerokości w poprzek etykiety, najwyżej tyle, by nazwa mieściła się na długości wzdłuż niej "
              "(0,6 em na znak, 90% długości) i najwyżej połowa pierwiastka z pola, w granicach od 5 do 40 km. Gdy ramki dwóch etykiet nakładałyby się, etykieta "
              "regionu z mniejszą liczbą heksów maleje co 5%, aż się rozejdą, więc region zakwalifikowany przez park lub wysokość "
              "(poniżej {n} heksów) zawsze ustępuje większemu; jego dolna granica to 2 km, u pozostałych 5 km, a etykieta, która "
              "przy swojej dolnej granicy nadal się nakłada, odpada.",
    },
}


def text(key: str, **fmt) -> tuple[str, str]:
    t = TEXTS[key]
    return t["en"].format(**fmt), t["pl"].format(**fmt)


def scan(rings, h: float) -> dict[int, list[tuple[float, float]]]:
    cross: dict[int, list[float]] = defaultdict(list)
    for ring in rings:
        pts = ring if ring[0] == ring[-1] else ring + [ring[0]]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if y0 == y1:
                continue
            lo, hi = (y0, y1) if y0 < y1 else (y1, y0)
            for j in range(math.ceil(lo / h - 0.5), math.ceil(hi / h - 0.5)):
                cross[j].append(x0 + ((j + 0.5) * h - y0) * (x1 - x0) / (y1 - y0))
    rows = {}
    for j, xs in cross.items():
        xs.sort()
        rows[j] = [(xs[k], xs[k + 1]) for k in range(0, len(xs) - 1, 2)]
    return rows


def union(lists) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for a, b in sorted(i for lst in lists for i in lst):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def clip(a, b):
    out, i, j = [], 0, 0
    while i < len(a) and j < len(b):
        lo, hi = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if lo < hi:
            out.append((lo, hi))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return out


def subtract(a, b):
    out = []
    for lo, hi in a:
        for blo, bhi in b:
            if bhi <= lo or blo >= hi:
                continue
            if blo > lo:
                out.append((lo, blo))
            lo = max(lo, bhi)
            if lo >= hi:
                break
        if lo < hi:
            out.append((lo, hi))
    return out


def area_of(rows, h: float) -> float:
    return sum(b - a for iv in rows.values() for a, b in iv) * h


def clip_rows(rows, land):
    return {j: c for j, iv in rows.items() if (c := clip(iv, land.get(j, [])))}


def pixels(rows, h: float) -> set[tuple[int, int]]:
    return {(i, j) for j, iv in rows.items() for a, b in iv for i in range(math.ceil(a / h - 0.5), math.ceil(b / h - 0.5))}


def pole(rows, h: float, pix=None) -> tuple[float, float, float]:
    pix = pixels(rows, h) if pix is None else pix
    i0, i1 = min(p[0] for p in pix) - 1, max(p[0] for p in pix) + 1
    j0, j1 = min(p[1] for p in pix) - 1, max(p[1] for p in pix) + 1
    w = i1 - i0 + 1
    big = 10 ** 6
    d = {p: big for p in pix}
    order = sorted(pix, key=lambda p: (p[1], p[0]))
    r2 = math.sqrt(2)
    for pass_, nbrs in ((order, ((-1, 0, 1), (-1, -1, r2), (0, -1, 1), (1, -1, r2))),
                        (order[::-1], ((1, 0, 1), (1, 1, r2), (0, 1, 1), (-1, 1, r2)))):
        for i, j in pass_:
            v = d[(i, j)]
            for di, dj, c in nbrs:
                v = min(v, d.get((i + di, j + dj), 0) + c)
            d[(i, j)] = v
    best = max(order, key=lambda p: (d[p], -p[1], -p[0]))
    return (best[0] + 0.5) * h, (best[1] + 0.5) * h, d[best] * h


def axis_angle(points) -> float:
    n = len(points)
    mx, my = sum(p[0] for p in points) / n, sum(p[1] for p in points) / n
    sxx = sum((p[0] - mx) ** 2 for p in points)
    syy = sum((p[1] - my) ** 2 for p in points)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in points)
    tr, det = sxx + syy, sxx * syy - sxy * sxy
    disc = math.sqrt(max(0.0, tr * tr / 4 - det))
    l1, l2 = tr / 2 + disc, tr / 2 - disc
    if l2 <= 0 or math.sqrt(l1 / l2) < ELONGATION:
        return 0.0
    theta = math.degrees(0.5 * math.atan2(2 * sxy, sxx - syy))
    return round(theta, 1) if abs(theta) <= MAX_TILT else 0.0


def label_size(name_len: int, area_km2: float, along_km: float, across_km: float, floor: float = MIN_SIZE_KM) -> float:
    size = min(0.8 * across_km, 0.9 * along_km / (EM * max(name_len, 4)), 0.5 * math.sqrt(area_km2))
    return round(max(floor, min(MAX_SIZE_KM, size)), 1)


def _corners(b):
    w, h = EM * b["size"] * b["n"] / 2, b["size"] / 2
    c, s = math.cos(math.radians(b["angle"])), math.sin(math.radians(b["angle"]))
    return [(b["x"] + dx * c - dy * s, b["y"] + dx * s + dy * c) for dx, dy in ((-w, -h), (w, -h), (w, h), (-w, h))]


def name_box_overlap(a: dict, b: dict) -> bool:
    ca, cb = _corners(a), _corners(b)
    for box in (ca, cb):
        for k in range(2):
            ex, ey = box[k + 1][0] - box[k][0], box[k + 1][1] - box[k][1]
            pa = [p[0] * ey - p[1] * ex for p in ca]
            pb = [p[0] * ey - p[1] * ex for p in cb]
            if max(pa) <= min(pb) or max(pb) <= min(pa):
                return False
    return True


def shrink_overlaps(labels: list[dict]) -> list[dict]:
    kept, dropped = [], []
    for lab in sorted(labels, key=lambda l: (-l["weight"], l["x"], l["y"])):
        floor = lab.get("min", MIN_SIZE_KM)
        while lab["size"] > floor and any(name_box_overlap(lab, o) for o in kept):
            lab["size"] = max(floor, round(lab["size"] * 0.95, 1))
        (dropped if any(name_box_overlap(lab, o) for o in kept) else kept).append(lab)
    return dropped


def reach(pix, h: float, x: float, y: float, ux: float, uy: float) -> float:
    t = 0.0
    while (math.floor((x + (t + h / 2) * ux) / h), math.floor((y + (t + h / 2) * uy) / h)) in pix:
        t += h / 2
    return t


def poland_rows(prg: dict, proj, h: float) -> dict:
    def projected(rings):
        return [[proj(lon, lat) for lon, lat in r] for r in rings]

    land: dict[int, list] = defaultdict(list)
    for s in prg["states"]:
        for j, iv in scan(projected(s["rings"]), h).items():
            land[j].extend(iv)
    water = scan(projected(prg["inland_waters"]), h)
    return {j: subtract(union([iv]), water.get(j, [])) for j, iv in land.items()}


def build_regions(src: dict, world: dict, prg: dict, parks: dict) -> list[dict]:
    proj, grid, owner = MapProjection(**world["projection"]), HexGrid(**world["grid"]), world["owner"]
    land = poland_rows(prg, proj, AREA_ROW_KM)
    land_label = poland_rows(prg, proj, LABEL_ROW_KM)
    centres = {c: grid.center(*grid.col_row(c)) for c in range(grid.size) if owner[c] >= 0}
    park_cells: set[int] = set()
    for park in parks.values():
        shape = Shape([[proj(lon, lat) for lon, lat in r] for r in park["rings"]])
        x0, y0, x1, y1 = shape.bbox
        park_cells |= {c for c, (x, y) in centres.items() if x0 <= x <= x1 and y0 <= y <= y1 and shape.contains(x, y)}
    elev = world["elev"]
    taken: set[int] = set()
    out = []
    priority: set[str] = set()
    for reg in src["regions"]:
        parts = []
        for poly in reg["polygons"]:
            rings = [[proj(lon, lat) for lon, lat in r] for r in poly]
            parts.append((area_of(clip_rows(scan(rings, AREA_ROW_KM), land), AREA_ROW_KM), rings))
        area = sum(a for a, _ in parts)
        cells = []
        for _, rings in parts:
            shape = Shape(rings)
            x0, y0, x1, y1 = shape.bbox
            cells += [c for c, (x, y) in centres.items()
                      if c not in taken and x0 <= x <= x1 and y0 <= y <= y1 and shape.contains(x, y)]
        cells = sorted(set(cells))
        taken.update(cells)
        label = None
        if cells and (park_cells.intersection(cells) or sum(elev[c] for c in cells) / len(cells) >= MOUNTAIN_M):
            priority.add(reg["id"])
        if area > 0 and (len(cells) >= MIN_CELLS or reg["id"] in priority):
            best = max(parts, key=lambda p: p[0])[1]
            rows = clip_rows(scan(best, LABEL_ROW_KM), land_label)
            pix = pixels(rows, LABEL_ROW_KM)
            x, y, _ = pole(rows, LABEL_ROW_KM, pix)
            angle = axis_angle([((i + 0.5) * LABEL_ROW_KM, (j + 0.5) * LABEL_ROW_KM) for i, j in pix])
            ux, uy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            along = 2 * min(reach(pix, LABEL_ROW_KM, x, y, ux, uy), reach(pix, LABEL_ROW_KM, x, y, -ux, -uy))
            across = 2 * min(reach(pix, LABEL_ROW_KM, x, y, -uy, ux), reach(pix, LABEL_ROW_KM, x, y, uy, -ux))
            label = {"x": round(x, 1), "y": round(y, 1), "angle": angle,
                     "size": label_size(len(reg["name"]), area, along, across,
                                                MIN_SIZE_KM if len(cells) >= MIN_CELLS else SMALL_MIN_KM)}
        out.append({"id": reg["id"], "name": reg["name"], "area_km2": round(area, 1) if area > 0 else None,
                    "label": label, "cells": cells, "macroregion": None})
    boxes = [{**r["label"], "n": len(r["name"]), "weight": len(r["cells"]),
              "min": MIN_SIZE_KM if len(r["cells"]) >= MIN_CELLS else SMALL_MIN_KM, "r": r} for r in out if r["label"]]
    dropped = {id(b) for b in shrink_overlaps(boxes)}
    for b in boxes:
        b["r"]["label"] = None if id(b) in dropped else {**b["r"]["label"], "size": b["size"]}
    return out


def build() -> None:
    world = json.loads((WEB_DATA / "world.json").read_text())
    src = load_interim("gdos_mezoregiony")
    regions = build_regions(src, world, load_interim("pl_prg"), load_interim("pl_parki")["parks"])
    rule, rule_pl = text("rule", n=MIN_CELLS, m=MOUNTAIN_M, total=len(regions))
    write_web("regions.json", {"version": 1, "vintage": "GDOŚ WFS GDOS:Mezoregiony", "sources": ["gdos_mezoregiony"],
                               "rule": rule, "rule_pl": rule_pl, "regions": regions})
    labelled = sum(r["label"] is not None for r in regions)
    print(f"    {len(regions)} regions, {sum(bool(r['cells']) for r in regions)} with cells, {labelled} labelled")


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "regions.json"
    if not path.exists():
        return [("NOTE", "regions.json not built (run: build regions --deps)")]
    doc = json.loads(path.read_text())
    regs = doc.get("regions") or []
    out = []
    ids = [r["id"] for r in regs]
    if not regs or len(set(ids)) != len(ids):
        out.append(("FAIL", "regions.json: no regions or duplicate ids"))
    for r in regs:
        if r["label"] is not None and not r["cells"]:
            out.append(("FAIL", f"regions.json {r['id']}: has a label but no cells"))
    wpath = Path(web_dir) / "world.json"
    if wpath.exists():
        owner = json.loads(wpath.read_text())["owner"]
        seen = set()
        for r in regs:
            for c in r["cells"]:
                if not 0 <= c < len(owner) or owner[c] < 0 or c in seen:
                    out.append(("FAIL", f"regions.json {r['id']}: cell {c} is not Polish land or is in two regions"))
                seen.add(c)
    else:
        out.append(("NOTE", "regions.json: world.json unavailable, cell checks skipped"))
    if not out:
        n = sum(r["label"] is not None for r in regs)
        out.append(("PASS", f"regions.json: {len(regs)} regions, {n} labelled (from {MIN_CELLS} cells, smaller ones in a park or above {MOUNTAIN_M} m)"))
    return out
