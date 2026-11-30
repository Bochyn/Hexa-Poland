import json
import math
import random
import unittest
from collections import Counter

from pipeline.build import world as W
from pipeline.core.country import GRID, PROJECTION
from pipeline.core.geo import Shape
from pipeline.core.paths import INTERIM, WEB_DATA

WORLD = WEB_DATA / "world.json"
HAVE_DATA = WORLD.exists() and all((INTERIM / f"{n}.json").exists() for n in ("pl_prg", "pl_bdoo", "_world"))

WARSAW, ZAKOPANE, HEL = (21.0122, 52.2297), (19.95, 49.30), (18.80, 54.61)
VISTULA_TOWNS = {"Kraków": (19.9449, 50.0647), "Warszawa": (21.0122, 52.2297), "Toruń": (18.5984, 53.0138), "Tczew": (18.7786, 54.0919)}
OFFSETS = [(0.0, 0.0)] + [
    (W.SAMPLE_FRACTION * 5.0 * math.cos(math.radians(60 * k - 30)), W.SAMPLE_FRACTION * 5.0 * math.sin(math.radians(60 * k - 30)))
    for k in range(6)
]


def cell_of(lonlat):
    return GRID.cell_at(*PROJECTION(*lonlat))


class RulesTest(unittest.TestCase):
    def test_strip_shape_matches_the_plain_polygon_test(self):
        rnd = random.Random(7)
        outer = [(0, 0), (40, 0), (40, 30), (0, 30)]
        hole = [(10, 10), (25, 10), (25, 20), (10, 20)]
        star = [(60 + (20 if k % 2 else 9) * math.cos(k * math.pi / 6), 15 + (20 if k % 2 else 9) * math.sin(k * math.pi / 6)) for k in range(12)]
        rings = [outer, hole, star]
        fast, plain = W.StripShape(rings, 1.3), Shape(rings)
        for _ in range(3000):
            x, y = rnd.uniform(-5, 90), rnd.uniform(-5, 40)
            self.assertEqual(fast.contains(x, y), plain.contains(x, y), (x, y))
        self.assertFalse(fast.contains(15, 15))

    def test_relief_thresholds(self):
        c = W.classify_relief
        self.assertEqual(c(100, 10, 120), W.FLAT)
        self.assertEqual(c(100, 28, 120), W.HILLS)
        self.assertEqual(c(500, 110, 900), W.MOUNTAINS)
        self.assertEqual(c(750, 20, 900), W.MOUNTAINS)
        self.assertEqual(c(900, 200, 1449), W.MOUNTAINS)
        self.assertEqual(c(900, 200, 1450), W.PEAKS)
        self.assertEqual(c(100, 20, 1500), W.FLAT)

    def test_dominant_cover(self):
        self.assertEqual(W.dominant_cover(Counter(), 0), 0)
        urban = Counter({111: 36, 312: 64})
        self.assertEqual(W.dominant_cover(urban, 100), W.URBAN_ID)
        self.assertEqual(W.dominant_cover(Counter({112: 34, 312: 66}), 100), 2)
        self.assertEqual(W.dominant_cover(Counter({311: 10, 312: 5, 313: 20, 211: 40}), 100), 7)
        self.assertEqual(W.dominant_cover(Counter({311: 30, 312: 5, 313: 5, 211: 30, 231: 30}), 100), 1)
        self.assertEqual(W.dominant_cover(Counter({112: 30}), 30 + 70), 0)

    def test_spit_lattice_is_37_points_inside_the_hex(self):
        pts = W.spit_lattice(5.0)
        self.assertEqual(len(pts), 37)
        half_w = math.sqrt(3) / 2 * 5.0
        for x, y in pts:
            self.assertLessEqual(abs(x), half_w)
            self.assertLessEqual(abs(y), 5.0 - abs(x) / math.sqrt(3))
        self.assertIn((0.0, 0.0), pts)

    def test_clip_to_hex_keeps_only_the_inside(self):
        hexagon = W.hex_corners(100.0, 50.0, 5.0)
        half_w = math.sqrt(3) / 2 * 5.0
        big = [(0.0, 0.0), (200.0, 0.0), (200.0, 100.0), (0.0, 100.0)]
        self.assertAlmostEqual(W.ring_area(W.clip_to_hex(big, hexagon)), 1.5 * math.sqrt(3) * 25, places=6)
        self.assertEqual(W.clip_to_hex([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)], hexagon), [])
        half = [(100.0, 0.0), (200.0, 0.0), (200.0, 100.0), (100.0, 100.0)]
        clipped = W.clip_to_hex(half, hexagon)
        self.assertAlmostEqual(W.ring_area(clipped), 1.5 * math.sqrt(3) * 25 / 2, places=6)
        self.assertTrue(all(100.0 - 1e-9 <= x <= 100.0 + half_w + 1e-9 for x, _ in clipped))

    def test_trace_rings_follows_a_mask_and_drops_holes(self):
        def disk(x, y):
            d = math.hypot(x - 5, y - 5)
            return d < 4 and d > 1.5

        rings = W.trace_rings(disk, 0.0, 0.0, 10.0, 10.0, 0.1)
        self.assertEqual(len(rings), 1)
        self.assertAlmostEqual(W.ring_area(rings[0]), math.pi * 4**2, delta=0.8)
        self.assertEqual(rings[0][0], rings[0][-1])

    def test_join_river_appends_the_nearest_ends_within_the_gap(self):
        main = [(14.0, 52.0), (14.0, 52.5)]
        far = [(14.0, 55.0), (14.0, 55.1)]
        pieces = [[(14.0, 53.0), (14.0, 53.2)], [(14.0, 52.8), (14.0, 52.7)], far]
        chain, used = W.join_river(main, pieces, 30.0)
        self.assertEqual(used, [1, 0])
        self.assertEqual(chain, main + [(14.0, 52.7), (14.0, 52.8), (14.0, 53.0), (14.0, 53.2)])

    def test_inland_water_rule(self):
        self.assertTrue(W.is_inland_water(0, 120))
        self.assertTrue(W.is_inland_water(11, 128))
        self.assertFalse(W.is_inland_water(13, 128))
        self.assertFalse(W.is_inland_water(0, 0))

    def test_every_rule_is_text_in_the_tables(self):
        for table in (W.WATER_TABLE, W.RELIEF_TABLE):
            self.assertTrue(all(isinstance(e["rule"], str) and e["rule"] for e in table))
        self.assertEqual([c[0] for c in W.COVER], list(range(1, 12)))


@unittest.skipUnless(HAVE_DATA, "run: uv run --frozen python -m pipeline build world --force")
class BuiltWorldTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = json.loads(WORLD.read_text())
        cls.prg = json.loads((INTERIM / "pl_prg.json").read_text())["data"]
        cls.bdoo = json.loads((INTERIM / "pl_bdoo.json").read_text())["data"]
        cls.land = [i for i, o in enumerate(cls.w["owner"]) if o >= 0]

    def test_contract_shape(self):
        w, n = self.w, GRID.size
        self.assertEqual(w["version"], 2)
        self.assertEqual(w["grid"], GRID.to_dict())
        self.assertEqual(w["projection"], PROJECTION.to_dict())
        for key in ("owner", "county", "elev", "elev_max", "water", "relief", "cover"):
            self.assertEqual(len(w[key]), n, key)
        self.assertTrue(all(len(v) == n for v in w["pct"].values()))
        self.assertTrue(all({"cell", "land_share"} <= s.keys() and s["land_share"] >= 0.02 for s in w["spits"]))
        self.assertTrue(all(lk["area_km2"] >= 2 and len(lk["pts"]) >= 6 for lk in w["lakes"]))
        self.assertEqual({r["rank"] for r in w["rivers"]}, {1, 2, 3})
        self.assertTrue(w["tables"]["notes"]["water"])

    def test_polish_texts_present(self):
        t = self.w["tables"]
        for group in ("water", "relief", "cover"):
            for row in t[group]:
                for key in ("name", "rule"):
                    self.assertTrue(row[key + "_pl"].strip(), f"{group} {row['id']} {key}_pl")
        self.assertEqual(set(t["notes_pl"]), set(t["notes"]))
        self.assertTrue(all(v.strip() for v in t["notes_pl"].values()))

    def test_counts(self):
        self.assertEqual(len(self.w["states"]), 16)
        self.assertEqual(len(self.w["counties"]), 2479)
        self.assertTrue(all({"geoid", "name", "powiat", "type"} <= c.keys() for c in self.w["counties"]))
        self.assertGreater(len(self.land), 4700)
        self.assertLess(len(self.land), 4900)

    def test_world_interim_has_powiaty(self):
        wi = json.loads((INTERIM / "_world.json").read_text())["data"]
        self.assertEqual(len(wi["powiaty"]), 380)
        self.assertEqual(len(wi["county_powiat"]), 2479)
        self.assertEqual(wi["powiaty"][wi["county_powiat"][0]], self.w["counties"][0]["powiat"])

    def test_forest_share_of_land_cells(self):
        mean = sum(self.w["pct"]["forest"][i] for i in self.land) / len(self.land)
        self.assertGreater(mean, 28)
        self.assertLess(mean, 33)

    def test_cover_only_on_polish_land(self):
        w = self.w
        for i, o in enumerate(w["owner"]):
            if o < 0:
                self.assertEqual(w["cover"][i], 0)
                self.assertTrue(all(w["pct"][k][i] == 0 for k in w["pct"]))
        urban = [i for i in self.land if w["cover"][i] == W.URBAN_ID]
        self.assertGreaterEqual(len(urban), 40)
        self.assertLessEqual(len(urban), 120)
        for name, lonlat in (("Warszawa", WARSAW), ("Łódź", (19.4560, 51.7592)), ("Katowice", (19.0238, 50.2649))):
            self.assertEqual(w["cover"][cell_of(lonlat)], W.URBAN_ID, name)

    def test_lagoon_cells_are_water(self):
        from pipeline.core.geo import ring_contains

        rings = [[PROJECTION(lon, lat) for lon, lat in r] for r in self.prg["inland_waters"]]
        boxes = [(min(p[0] for p in r), min(p[1] for p in r), max(p[0] for p in r), max(p[1] for p in r)) for r in rings]

        def inside(x, y):
            return sum(ring_contains(r, x, y) for r, b in zip(rings, boxes) if b[0] <= x <= b[2] and b[1] <= y <= b[3]) % 2 == 1

        cells = []
        for i in range(GRID.size):
            cx, cy = GRID.center(*GRID.col_row(i))
            if not any(b[0] - 6 <= cx <= b[2] + 6 and b[1] - 6 <= cy <= b[3] + 6 for b in boxes):
                continue
            if sum(inside(cx + dx, cy + dy) for dx, dy in OFFSETS) >= 4:
                cells.append(i)
        self.assertGreaterEqual(len(cells), 4)
        for i in cells:
            self.assertEqual(self.w["owner"][i], -1, i)
            self.assertEqual(self.w["water"][i], W.COAST, i)

    def test_sniardwy_is_a_lake_cell(self):
        lake = next(l for l in self.bdoo["lakes"] if l["name"] == "Śniardwy")
        shape = Shape([[PROJECTION(lon, lat) for lon, lat in r] for r in lake["rings"]])
        hits = [i for i in range(GRID.size) if self.w["water"][i] == W.LAKE and shape.contains(*GRID.center(*GRID.col_row(i)))]
        self.assertTrue(hits)

    def test_tatra_cells_and_control_reliefs(self):
        w = self.w
        tatra = {k for k, c in enumerate(w["counties"]) if c["powiat"] == "1217"}
        self.assertTrue(tatra)
        self.assertTrue(any(w["county"][i] in tatra and w["relief"][i] == W.PEAKS for i in self.land))
        self.assertGreaterEqual(w["relief"][cell_of(ZAKOPANE)], W.MOUNTAINS)
        self.assertEqual(w["relief"][cell_of(WARSAW)], W.FLAT)
        self.assertTrue(all(w["relief"][i] == 0 for i in range(GRID.size) if w["water"][i]))

    def test_hel_is_a_spit(self):
        cell = cell_of(HEL)
        self.assertIn(cell, [s["cell"] for s in self.w["spits"]])
        self.assertTrue(self.w["water"][cell])

    def test_hel_rings_are_land_inside_the_hex(self):
        cell = cell_of(HEL)
        spit = next(s for s in self.w["spits"] if s["cell"] == cell)
        cx, cy = GRID.center(*GRID.col_row(cell))
        hexagon = W.hex_corners(cx, cy, GRID.radius)
        total = 0.0
        for ring in spit["rings"]:
            pts = list(zip(ring[::2], ring[1::2]))
            self.assertEqual(pts[0], pts[-1])
            area = W.ring_area(pts[:-1])
            self.assertGreaterEqual(area, 0.05)
            total += area
            for x, y in pts:
                self.assertTrue(W.inside_hex(x, y, hexagon, tol=2e-3), (x, y))
            for a, b in zip(pts[:-2], pts[1:-1]):
                self.assertGreaterEqual(math.dist(a, b), 0.2 - 1e-3)
        self.assertTrue(1.0 <= total <= 20.0, total)
        self.assertTrue(all(s["rings"] and all(r[:2] == r[-2:] for r in s["rings"]) for s in self.w["spits"]))

    def test_hel_peninsula_is_continuous(self):
        prg = json.loads((INTERIM / "pl_prg.json").read_text())["data"]
        shape = lambda rings: W.StripShape([[PROJECTION(lon, lat) for lon, lat in r] for r in rings])
        state_idx = W.ShapeIndex([shape(s["rings"]) for s in prg["states"]], cell_km=100)
        inland_idx = W.ShapeIndex([shape(prg["inland_waters"])], cell_km=100)
        spits = {s["cell"]: [list(zip(r[::2], r[1::2])) for r in s["rings"]] for s in self.w["spits"]}

        def in_ring(x, y, pts):
            inside = False
            for (a, b), (c, d) in zip(pts, pts[1:]):
                if (b > y) != (d > y) and x < (c - a) * (y - b) / (d - b) + a:
                    inside = not inside
            return inside

        def edge_km(x, y, pts):
            best = math.inf
            for (a, b), (c, d) in zip(pts, pts[1:]):
                t = max(0.0, min(1.0, ((x - a) * (c - a) + (y - b) * (d - b)) / ((c - a) ** 2 + (d - b) ** 2 or 1.0)))
                best = min(best, math.dist((x, y), (a + t * (c - a), b + t * (d - b))))
            return best

        (x0, y0), (x1, y1) = PROJECTION(18.35, 54.82), PROJECTION(18.9, 54.58)
        missing, n, y = [], 0, min(y0, y1)
        while y < max(y0, y1):
            x = x0
            while x < x1:
                if inland_idx.locate(x, y) < 0 and state_idx.locate(x, y) >= 0:
                    n += 1
                    c = GRID.cell_at(x, y)
                    rings = spits.get(c, ())
                    if not (self.w["water"][c] == 0 or any(in_ring(x, y, r) or edge_km(x, y, r) <= 0.25 for r in rings)):
                        missing.append((round(x, 2), round(y, 2), c))
                x += 0.25
            y += 0.25
        self.assertGreater(n, 3000)
        self.assertEqual(missing, [], f"{len(missing)} of {n} land points on the peninsula are drawn by no hex")

    def test_no_inland_water_has_the_coastal_class(self):
        w = self.w
        for i in (cell_of((15.81, 50.71)), cell_of((20.70, 49.41)), cell_of((21.95, 49.32))):
            self.assertEqual((w["owner"][i], w["water"][i]), (-1, W.LAKE), i)
        from pipeline.core.geo import ring_contains

        ne = json.loads((INTERIM / "natural_earth.json").read_text())["data"]
        inland = [[PROJECTION(lon, lat) for lon, lat in r] for r in self.prg["inland_waters"]]
        vistula = [[PROJECTION(lon, lat) for lon, lat in r] for l in ne["lakes"] for r in l["rings"]]

        def in_lagoon(x, y):
            return any(sum(ring_contains(r, x, y) for r in rings) % 2 for rings in (inland, vistula))

        etopo = json.loads((INTERIM / "pl_etopo.json").read_text())["data"]
        n, below = Counter(), Counter()
        for k, row in enumerate(etopo["alt"]):
            lat = etopo["lat0"] - k * etopo["dlat"]
            for j, alt in enumerate(row):
                if alt is not None:
                    c = GRID.cell_at(*PROJECTION(etopo["lon0"] + j * etopo["dlon"], lat))
                    if c >= 0:
                        n[c] += 1
                        below[c] += alt < 0
        stray = []
        for i in range(GRID.size):
            if w["water"][i] == W.COAST and n[i] and below[i] / n[i] < 0.1:
                cx, cy = GRID.center(*GRID.col_row(i))
                if sum(in_lagoon(cx + dx, cy + dy) for dx, dy in OFFSETS) < 4:
                    stray.append(i)
        self.assertEqual(stray, [])

    def test_urban_fabric_is_a_subset_of_developed(self):
        w = self.w
        uf, dev = w["pct"]["urban_fabric"], w["pct"]["developed"]
        self.assertEqual(len(uf), GRID.size)
        self.assertTrue(all(0 <= uf[i] <= dev[i] + 1 for i in range(GRID.size)))
        self.assertTrue(all(uf[i] == 0 for i, o in enumerate(w["owner"]) if o < 0))
        self.assertGreaterEqual(uf[cell_of(WARSAW)], 50)
        self.assertEqual(uf[cell_of((23.85, 52.75))], 0)

    def test_relief_image_is_described(self):
        self.assertEqual(self.w["relief_image"]["file"], "relief.png")

    def test_vistula_passes_the_big_towns(self):
        vistula = [r for r in self.w["rivers"] if r["name"] == "Wisła" and r["rank"] == 1]
        self.assertEqual(len(vistula), 1)
        pts = list(zip(vistula[0]["pts"][::2], vistula[0]["pts"][1::2]))
        crossed = set()
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            n = max(1, math.ceil(math.dist((x0, y0), (x1, y1))))
            crossed.update(GRID.cell_at(x0 + (x1 - x0) * t / n, y0 + (y1 - y0) * t / n) for t in range(n + 1))
        for town, lonlat in VISTULA_TOWNS.items():
            c = cell_of(lonlat)
            self.assertTrue(crossed & {c, *GRID.neighbours(c)}, town)

    def test_odra_reaches_szczecin(self):
        odra = next(r for r in self.w["rivers"] if r["name"] == "Odra" and r["rank"] == 1)
        ys = odra["pts"][1::2]
        szczecin_y = PROJECTION(14.55, 53.43)[1]
        self.assertLess(min(ys), szczecin_y + 8.0)

    def test_two_rank_one_rivers(self):
        self.assertEqual(sorted(r["name"] for r in self.w["rivers"] if r["rank"] == 1), ["Odra", "Wisła"])


if __name__ == "__main__":
    unittest.main()
