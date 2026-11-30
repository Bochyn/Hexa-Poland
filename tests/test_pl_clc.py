import json
import unittest
from collections import Counter

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_clc import CELL, Raster

PATH = INTERIM / "pl_clc.json"
FOREST = {311, 312, 313}
WATER = {511, 512, 521, 523}


class RasterTest(unittest.TestCase):
    def setUp(self):
        self.r = Raster(20.0, 52.1, 40, 40)

    def pixel(self, lon, lat):
        c = int((lon - 20.0) / CELL)
        i = int((52.1 - lat) / CELL)
        return self.r.cells[i * 40 + c]

    def test_polygon_with_hole(self):
        outer = [(20.01, 52.0), (20.09, 52.0), (20.09, 52.08), (20.01, 52.08), (20.01, 52.0)]
        hole = [(20.04, 52.03), (20.06, 52.03), (20.06, 52.05), (20.04, 52.05), (20.04, 52.03)]
        self.r.paint([outer, hole], 7)
        self.assertEqual(self.pixel(20.02, 52.01), 7)
        self.assertEqual(self.pixel(20.08, 52.07), 7)
        self.assertEqual(self.pixel(20.05, 52.04), 0)
        self.assertEqual(self.pixel(20.00, 52.09), 0)
        self.assertEqual(sum(1 for v in self.r.cells if v == 7), 32 * 32 - 8 * 8)

    def test_polygon_outside_the_grid_is_clipped(self):
        big = [(19.0, 51.0), (21.0, 51.0), (21.0, 53.0), (19.0, 53.0), (19.0, 51.0)]
        self.r.paint([big], 3)
        self.assertTrue(all(v == 3 for v in self.r.cells))

    def fill(self, c0, c1, r0, r1, value):
        for r in range(r0, r1):
            for c in range(c0, c1):
                self.r.cells[r * 40 + c] = value

    def test_close_gaps_fills_one_pixel_slivers_between_polygons(self):
        self.fill(2, 20, 2, 30, 1)
        self.fill(21, 38, 2, 30, 2)
        self.fill(2, 38, 31, 38, 3)
        self.r.close_gaps()
        self.assertIn(self.r.cells[10 * 40 + 20], (1, 2))
        self.assertIn(self.r.cells[30 * 40 + 10], (1, 2, 3))
        self.assertEqual(self.r.cells.count(0), 40 * 40 - 36 * 36)

    def test_close_gaps_leaves_wide_gaps_and_the_outside_alone(self):
        self.fill(2, 10, 2, 30, 1)
        self.fill(14, 38, 2, 30, 2)
        self.r.close_gaps()
        self.assertEqual(self.r.cells[10 * 40 + 12], 0)
        self.assertEqual(self.r.cells[10 * 40 + 0], 0)
        self.assertEqual(self.r.cells[35 * 40 + 20], 0)
        self.assertEqual(self.r.cells[10 * 40 + 39], 0)


@unittest.skipUnless(PATH.exists(), "data/interim/pl_clc.json missing (run pipeline fetch/process pl_clc)")
class PlClcDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(PATH.read_text(encoding="utf-8"))["data"]

    def code_at(self, lon, lat):
        d = self.d
        c = int((lon - d["lon0"]) / d["dlon"])
        r = int((d["lat0"] - lat) / d["dlat"])
        ch = d["rows"][r][c]
        return None if ch == d["nodata"] else d["legend"][ch]

    def test_shape(self):
        d = self.d
        self.assertEqual(d["crs"], "EPSG:4326")
        self.assertEqual(len(d["rows"]), d["rows_n"])
        self.assertTrue(all(len(r) == d["cols"] for r in d["rows"]))
        self.assertEqual(d["polygons"], 150510)
        self.assertNotIn(d["nodata"], d["legend"])
        self.assertTrue(all(isinstance(v, int) for v in d["legend"].values()))

    def test_forest_share_of_land(self):
        d = self.d
        n = Counter()
        for row in d["rows"]:
            n.update(row)
        land = sum(v for ch, v in n.items() if ch != d["nodata"] and d["legend"][ch] not in WATER)
        forest = sum(v for ch, v in n.items() if ch != d["nodata"] and d["legend"][ch] in FOREST)
        self.assertTrue(0.29 <= forest / land <= 0.33, forest / land)

    def test_bialowieza_is_forest(self):
        self.assertIn(self.code_at(23.85, 52.75), FOREST)

    def test_warsaw_centre_is_urban_fabric(self):
        self.assertIn(self.code_at(21.01, 52.23), {111, 112})

    def test_kaliningrad_is_nodata(self):
        self.assertIsNone(self.code_at(20.5, 54.7))


WORLD_INTERIM = INTERIM / "_world.json"


@unittest.skipUnless(PATH.exists() and WORLD_INTERIM.exists(), "run process pl_clc and build world first")
class UnclassifiedShareTest(unittest.TestCase):
    def test_pixels_without_a_class_are_rare_on_polish_land(self):
        stat = json.loads(WORLD_INTERIM.read_text(encoding="utf-8"))["data"]["clc_nodata"]
        self.assertGreater(stat["samples"], 1_000_000)
        self.assertLess(stat["nodata"] / stat["samples"], 0.002, stat)
