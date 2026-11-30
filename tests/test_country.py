import unittest

from pipeline.core import country
from pipeline.core.country import BBOX, GRID, PROJECTION, WOJ
from pipeline.core.geo import MapProjection, puwg92_to_lonlat


class CountryTests(unittest.TestCase):
    def test_grid_size(self):
        self.assertEqual(GRID.size, 9964)
        self.assertEqual((GRID.cols, GRID.rows, GRID.radius), (94, 106, 5.0))

    def test_warsaw_cell(self):
        x, y = PROJECTION(21.0122, 52.2297)
        cell = GRID.cell_at(x, y)
        self.assertEqual(cell, 4667)
        self.assertEqual(GRID.col_row(4667), (61, 49))

    def test_inverse_roundtrip(self):
        for lon, lat in ((21.0122, 52.2297), (14.2, 49.0), (24.1, 54.8), (14.12, 54.5)):
            lo, la = PROJECTION.inverse(*PROJECTION(lon, lat))
            self.assertAlmostEqual(lo, lon, delta=1e-6)
            self.assertAlmostEqual(la, lat, delta=1e-6)

    def test_projection_dict_roundtrip(self):
        d = PROJECTION.to_dict()
        self.assertEqual(set(d), {"min_x", "max_y", "margin_x", "margin_y", "lat1", "lat2", "lat0", "lon0"})
        self.assertEqual(MapProjection(**d).to_dict(), d)

    def test_legacy_margin(self):
        p = MapProjection(1.0, 2.0, margin=3.0)
        self.assertEqual((p.margin_x, p.margin_y), (3.0, 3.0))
        q = MapProjection(1.0, 2.0, 3.0)
        self.assertEqual((q.margin_x, q.margin_y), (3.0, 3.0))

    def test_puwg92(self):
        lon, lat = puwg92_to_lonlat(637000, 487000)
        self.assertAlmostEqual(lon, 21.0067041, delta=1e-3)
        self.assertAlmostEqual(lat, 52.2319774, delta=1e-3)
        self.assertLess(abs(lon - 21.0122), 0.02)
        self.assertLess(abs(lat - 52.2297), 0.02)

    def test_constants(self):
        self.assertEqual(BBOX, (13.0, 48.4, 25.2, 55.5))
        self.assertEqual(len(WOJ), 16)
        self.assertEqual([w["fips"] for w in WOJ], [f"{i:02d}" for i in range(2, 34, 2)])
        self.assertEqual(WOJ[6]["abbr"], "MZ")
        self.assertTrue(hasattr(country, "GRID"))


if __name__ == "__main__":
    unittest.main()
