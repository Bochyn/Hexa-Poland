import json
import re
import unittest

from pipeline.build.regions import (MIN_CELLS, MOUNTAIN_M, TEXTS, area_of, axis_angle, clip, label_size, name_box_overlap, pole,
                                    scan, shrink_overlaps, subtract, union)
from pipeline.core.geo import MapProjection, Shape
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import WEB_DATA
from pipeline.core.store import load_interim

FILE = WEB_DATA / "regions.json"
WORLD = WEB_DATA / "world.json"
PROCESS_WORDS = r"\b(plan|planned|budget|stage|null)\b"


def square(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


class RasterTest(unittest.TestCase):
    def test_even_odd_scan_leaves_the_hole_out(self):
        rows = scan([square(0, 0, 10, 10), square(4, 4, 6, 6)], 0.5)
        self.assertAlmostEqual(area_of(rows, 0.5), 96.0, places=6)

    def test_clip_and_subtract_and_union_of_interval_lists(self):
        a, b = [(0.0, 10.0)], [(2.0, 4.0), (8.0, 12.0)]
        self.assertEqual(clip(a, b), [(2.0, 4.0), (8.0, 10.0)])
        self.assertEqual(subtract(a, b), [(0.0, 2.0), (4.0, 8.0)])
        self.assertEqual(union([[(0.0, 3.0)], [(2.0, 5.0), (7.0, 8.0)]]), [(0.0, 5.0), (7.0, 8.0)])

    def test_pole_of_a_strip_is_on_its_middle_line(self):
        rows = scan([square(0, 0, 40, 10)], 1.0)
        x, y, depth = pole(rows, 1.0)
        self.assertAlmostEqual(y, 5.0, delta=1.0)
        self.assertGreater(depth, 4.0)

    def test_pole_of_a_c_shape_lies_inside_it(self):
        c = [(0, 0), (30, 0), (30, 10), (10, 10), (10, 20), (30, 20), (30, 30), (0, 30), (0, 0)]
        x, y, _ = pole(scan([c], 1.0), 1.0)
        self.assertTrue(0 < x < 30 and (y < 10 or y > 20 or x < 10), (x, y))


class LabelTest(unittest.TestCase):
    def test_a_compact_region_is_labelled_flat(self):
        pts = [(x, y) for x in range(0, 20) for y in range(0, 20)]
        self.assertEqual(axis_angle(pts), 0.0)

    def test_a_diagonal_strip_gets_its_angle_clockwise_on_screen(self):
        pts = [(t + dx * 0.2, t + dy * 0.2) for t in range(0, 60) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
        self.assertAlmostEqual(axis_angle(pts), 45.0, delta=3.0)

    def test_a_strip_steeper_than_60_degrees_is_labelled_flat(self):
        pts = [(t * 0.2, t) for t in range(0, 60)]
        self.assertEqual(axis_angle(pts), 0.0)

    def test_size_is_capped_by_the_room_and_by_the_area(self):
        small = label_size(name_len=20, area_km2=10000, along_km=40, across_km=500)
        wide = label_size(name_len=20, area_km2=10000, along_km=2000, across_km=500)
        self.assertLess(small, wide)
        self.assertLessEqual(wide, 40.0)
        self.assertGreaterEqual(label_size(name_len=20, area_km2=50, along_km=5, across_km=5), 5.0)

    def test_boxes_overlap_test_is_rotation_aware(self):
        a = {"x": 0, "y": 0, "angle": 0, "size": 10, "n": 10}
        self.assertTrue(name_box_overlap(a, {"x": 20, "y": 0, "angle": 0, "size": 10, "n": 10}))
        self.assertFalse(name_box_overlap(a, {"x": 20, "y": 30, "angle": 0, "size": 10, "n": 10}))
        self.assertFalse(name_box_overlap(a, {"x": 40, "y": 0, "angle": 90, "size": 10, "n": 10}))


class ShrinkTest(unittest.TestCase):
    def test_the_smaller_region_shrinks_until_the_boxes_clear_and_the_bigger_keeps_its_size(self):
        big = {"x": 0.0, "y": 0.0, "angle": 0.0, "size": 20.0, "n": 10, "weight": 50}
        small = {"x": 0.0, "y": 14.0, "angle": 0.0, "size": 20.0, "n": 10, "weight": 9}
        self.assertTrue(name_box_overlap(big, small))
        self.assertEqual(shrink_overlaps([small, big]), [])
        self.assertEqual(big["size"], 20.0)
        self.assertFalse(name_box_overlap(big, small))
        self.assertGreaterEqual(small["size"], 5.0)

    def test_a_label_that_still_overlaps_at_the_minimum_size_is_dropped(self):
        a = {"x": 0.0, "y": 0.0, "angle": 0.0, "size": 5.0, "n": 10, "weight": 50}
        b = {"x": 1.0, "y": 0.0, "angle": 0.0, "size": 5.0, "n": 10, "weight": 9}
        self.assertEqual(shrink_overlaps([a, b]), [b])
        self.assertEqual(b["size"], 5.0)


class TextTest(unittest.TestCase):
    def test_texts_have_english_and_polish_and_no_process_words(self):
        for key, t in TEXTS.items():
            self.assertTrue(t["en"] and t["pl"], key)
            self.assertFalse(re.search(PROCESS_WORDS, t["en"], re.I), key)

    def test_the_rule_names_the_real_threshold(self):
        self.assertIn(str(MIN_CELLS), TEXTS["rule"]["en"].format(n=MIN_CELLS, m=MOUNTAIN_M, total=344))


@unittest.skipUnless(FILE.exists() and WORLD.exists(), "regions.json not built")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(FILE.read_text())
        cls.world = json.loads(WORLD.read_text())
        cls.regs = cls.doc["regions"]
        cls.by_name = {r["name"]: r for r in cls.regs}
        try:
            parks = load_interim("pl_parki")["parks"]
        except Exception:
            cls.park_regions = None
            return
        proj = MapProjection(**cls.world["projection"])
        grid = HexGrid(**cls.world["grid"])
        shapes = [Shape([[proj(lon, lat) for lon, lat in ring] for ring in p["rings"]]) for p in parks.values()]
        cls.park_regions = {r["id"] for r in cls.regs
                            if any(sh.contains(*grid.center(*grid.col_row(c))) for sh in shapes for c in r["cells"])}

    def test_at_least_300_regions_have_cells(self):
        self.assertGreaterEqual(sum(bool(r["cells"]) for r in self.regs), 300)

    def test_large_regions_are_there_as_the_service_writes_them(self):
        for name in ("Wysoczyzna Białostocka", "Pojezierze Kaszubskie", "Bory Tucholskie"):
            self.assertIn(name, self.by_name)
            self.assertGreater(self.by_name[name]["area_km2"], 1000, name)

    def test_every_cell_is_polish_land_and_in_at_most_one_region(self):
        owner, seen = self.world["owner"], {}
        for r in self.regs:
            for c in r["cells"]:
                self.assertGreaterEqual(owner[c], 0, (r["id"], c))
                self.assertNotIn(c, seen, (r["id"], seen.get(c), c))
                seen[c] = r["id"]
        self.assertGreater(len(seen), 4000)

    def test_a_label_point_is_inside_its_region_and_on_a_cell_of_it_or_near(self):
        grid = HexGrid(**self.world["grid"])
        n = 0
        for r in self.regs:
            lab = r["label"]
            if lab is None:
                continue
            n += 1
            self.assertTrue(r["cells"], r["id"])
            self.assertTrue(0 <= lab["x"] <= self.world["width"] and 0 <= lab["y"] <= self.world["height"], r["id"])
            self.assertTrue(-90 < lab["angle"] <= 90 and lab["size"] > 0, r["id"])
            c = grid.cell_at(lab["x"], lab["y"])
            near = {c, *grid.neighbours(c)}
            self.assertTrue(near & set(r["cells"]), r["id"])
        self.assertTrue(80 <= n <= 150, n)

    def test_small_regions_in_a_park_or_in_the_mountains_are_labelled(self):
        for name in ("Bruzda Podtatrzańska", "Kotlina Orawsko-Nowotarska", "Tatry Wysokie", "Tatry Zachodnie"):
            r = self.by_name[name]
            self.assertLess(len(r["cells"]), MIN_CELLS, name)
            self.assertIsNotNone(r["label"], name)
            self.assertGreaterEqual(r["label"]["size"], 2.0, name)

    def test_other_small_regions_are_not_labelled_unless_they_are_mountain_land(self):
        if self.park_regions is None:
            self.skipTest("park outlines not downloaded")
        w_elev = self.world["elev"]
        for r in self.regs:
            if r["label"] and len(r["cells"]) < MIN_CELLS:
                high = sum(w_elev[c] for c in r["cells"]) / len(r["cells"]) >= MOUNTAIN_M
                self.assertTrue(high or r["id"] in self.park_regions, r["id"])
        self.assertTrue(120 <= sum(r["label"] is not None for r in self.regs) < 140)

    def test_a_label_point_is_inside_its_region_outline(self):
        try:
            src = {r["id"]: r for r in load_interim("gdos_mezoregiony")["regions"]}
        except Exception:
            self.skipTest("region outlines not downloaded")
        proj = MapProjection(**self.world["projection"])
        for r in self.regs:
            if r["label"]:
                shapes = [Shape([[proj(lon, lat) for lon, lat in ring] for ring in poly]) for poly in src[r["id"]]["polygons"]]
                self.assertTrue(any(sh.contains(r["label"]["x"], r["label"]["y"]) for sh in shapes), r["id"])

    def test_labels_do_not_overlap(self):
        boxes = [{**r["label"], "n": len(r["name"])} for r in self.regs if r["label"]]
        pairs = sum(name_box_overlap(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1:])
        self.assertEqual(pairs, 0)

    def test_ids_and_texts_and_size(self):
        self.assertEqual(len({r["id"] for r in self.regs}), len(self.regs))
        self.assertTrue(self.doc["rule"] and self.doc["rule_pl"])
        self.assertEqual(self.doc["sources"], ["gdos_mezoregiony"])
        self.assertLess(FILE.stat().st_size, 300_000)
        self.assertTrue(all(r["area_km2"] is None or r["area_km2"] > 0 for r in self.regs))
