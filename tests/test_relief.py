import json
import math
import statistics
import unittest

from pipeline.build import world as W
from pipeline.core.country import GRID, PROJECTION
from pipeline.core.paths import WEB_DATA
from pipeline.core.png import read_png

WORLD = WEB_DATA / "world.json"
PNG = WEB_DATA / "relief.png"


class HillshadeTest(unittest.TestCase):
    def grid(self, f, n=7):
        return [[f(i, j) for i in range(n)] for j in range(n)]

    def test_flat_ground_is_exactly_128(self):
        grey = W.hillshade(self.grid(lambda i, j: 300.0), 500.0)
        self.assertTrue(all(v == 128 for row in grey for v in row))

    def test_north_west_light_brightens_north_west_slopes(self):
        rising_to_se = W.hillshade(self.grid(lambda i, j: 40.0 * (i + j)), 500.0)
        rising_to_nw = W.hillshade(self.grid(lambda i, j: -40.0 * (i + j)), 500.0)
        self.assertGreater(rising_to_se[3][3], 128)
        self.assertLess(rising_to_nw[3][3], 128)

    def test_values_are_clamped_to_bytes(self):
        grey = W.hillshade(self.grid(lambda i, j: 5000.0 * (i + j)), 500.0)
        self.assertTrue(all(0 <= v <= 255 for row in grey for v in row))

    def test_bilinear_sampling(self):
        rows = [[0.0, 10.0], [20.0, 30.0]]
        self.assertAlmostEqual(W.bilinear(rows, 0.5, 0.5), 15.0)
        self.assertAlmostEqual(W.bilinear(rows, 1.0, 0.0), 10.0)
        self.assertAlmostEqual(W.bilinear(rows, -3.0, 9.0), 20.0)


@unittest.skipUnless(WORLD.exists() and PNG.exists(), "run: uv run --frozen python -m pipeline build world --force")
class ReliefImageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = json.loads(WORLD.read_text())
        cls.img = cls.w["relief_image"]
        cls.width, cls.height, cls.mode, cls.rows = read_png(PNG)

    def px(self, lonlat):
        x, y = PROJECTION(*lonlat)
        return int(x / 0.5), int(y / 0.5)

    def grey(self, i, j):
        return self.rows[j][2 * i]

    def alpha(self, i, j):
        return self.rows[j][2 * i + 1]

    def spread(self, lonlat, half=10):
        i, j = self.px(lonlat)
        return statistics.pstdev(self.grey(a, b) for a in range(i - half, i + half) for b in range(j - half, j + half))

    def test_image_matches_the_grid_and_the_description(self):
        im = self.img
        self.assertEqual((self.width, self.height, self.mode), (im["width"], im["height"], "LA"))
        self.assertEqual(im["width"], math.ceil(self.w["width"] / 0.5))
        self.assertEqual(im["height"], math.ceil(self.w["height"] / 0.5))
        self.assertEqual((im["file"], im["km_per_px"], im["x0"], im["y0"]), ("relief.png", 0.5, 0, 0))
        self.assertEqual((im["azimuth"], im["altitude"], im["z_factor"]), (315, 45, 2))
        self.assertTrue(im["source"].startswith("ETOPO 2022"))

    def test_file_stays_under_3_mb(self):
        self.assertLess(PNG.stat().st_size, 3_000_000)

    def test_tatra_pixels_vary_more_than_mazovian_ones(self):
        self.assertGreater(self.spread((19.95, 49.20)), 3 * self.spread((21.0, 52.2)) + 1)

    def test_water_is_transparent_and_land_opaque(self):
        i, j = self.px((18.0, 55.0))
        self.assertEqual(self.alpha(i, j), 0)
        i, j = self.px((21.0122, 52.2297))
        self.assertEqual(self.alpha(i, j), 255)
        i, j = self.px((14.0, 51.0))
        self.assertEqual(self.alpha(i, j), 255)
        for cell in (GRID.cell_at(*PROJECTION(19.0, 52.0)), GRID.cell_at(*PROJECTION(18.0, 55.0))):
            cx, cy = GRID.center(*GRID.col_row(cell))
            i, j = int(cx / 0.5), int(cy / 0.5)
            self.assertEqual(self.alpha(i, j), 0 if self.w["water"][cell] else 255)

    def test_flat_land_is_mid_grey(self):
        i, j = self.px((19.5, 52.4))
        self.assertTrue(100 <= self.grey(i, j) <= 156)
