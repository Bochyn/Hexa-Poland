import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources import pl_etopo as m

PATH = INTERIM / "pl_etopo.json"


class GridLogicTest(unittest.TestCase):
    def test_native_range_is_the_window(self):
        self.assertEqual(m._native_range(13.0, 25.2), (3120, 6047))
        self.assertEqual(m._native_range(48.4, 55.5), (11616, 13319))

    def test_bands_cover_every_row_once(self):
        bands = m._bands()
        n_lat = m._native_range(48.4, 55.5)
        self.assertEqual(bands[0][0], n_lat[1])
        self.assertEqual(bands[-1][1], n_lat[0])
        self.assertEqual(sum(top - bottom + 1 for top, bottom, _ in bands), n_lat[1] - n_lat[0] + 1)
        for (_, bottom, _), (top, _, _) in zip(bands, bands[1:]):
            self.assertEqual(bottom - 1, top)
        self.assertTrue(all((top - bottom + 1) % m.STRIDE == 0 for top, bottom, _ in bands[:-1]))


@unittest.skipUnless(PATH.exists(), "run: uv run --frozen python -m pipeline fetch pl_etopo && process pl_etopo")
class RealDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = json.loads(PATH.read_text())["data"]

    def at(self, lon, lat):
        return self.g["alt"][round((self.g["lat0"] - lat) / self.g["dlat"])][round((lon - self.g["lon0"]) / self.g["dlon"])]

    def window(self, lon, lat, d=0.02):
        g = self.g
        r0, r1 = round((g["lat0"] - (lat + d)) / g["dlat"]), round((g["lat0"] - (lat - d)) / g["dlat"])
        c0, c1 = round((lon - d - g["lon0"]) / g["dlon"]), round((lon + d - g["lon0"]) / g["dlon"])
        rows = g["alt"][max(r0, 0) : min(r1, g["nrows"] - 1) + 1]
        return [v for row in rows for v in row[max(c0, 0) : min(c1, g["ncols"] - 1) + 1] if v is not None]

    def test_grid_shape(self):
        g = self.g
        self.assertEqual((g["nrows"], g["ncols"]), (852, 1464))
        self.assertEqual(len(g["alt"]), g["nrows"])
        self.assertTrue(all(len(row) == g["ncols"] for row in g["alt"]))
        self.assertTrue(g["rules"])

    def test_rysy_summit_area_above_2000m(self):
        self.assertGreater(max(self.window(20.0881, 49.1795)), 2000)

    def test_gdansk_deep_below_minus_80m(self):
        self.assertLess(min(self.window(19.25, 54.83)), -80)

    def test_warsaw_between_70_and_130m(self):
        self.assertTrue(70 <= self.at(21.0122, 52.2297) <= 130)


if __name__ == "__main__":
    unittest.main()
