import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources import pl_bdoo_kupw as K

GML = """<?xml version="1.0"?>
<root xmlns:ot="urn:gugik:specyfikacje:gmlas:bazaDanychObiektowTopograficznych10k:2.0" xmlns:gml="http://www.opengis.net/gml/3.2">
<ot:OT_KUPW_A>
  <ot:lokalnyId>A-1</ot:lokalnyId>
  <ot:geometria><gml:Polygon>
    <gml:exterior><gml:LinearRing><gml:posList>500000 500000 510000 500000 510000 510000 500000 510000 500000 500000</gml:posList></gml:LinearRing></gml:exterior>
    <gml:interior><gml:LinearRing><gml:posList>502000 502000 504000 502000 504000 504000 502000 504000 502000 502000</gml:posList></gml:LinearRing></gml:interior>
  </gml:Polygon></ot:geometria>
</ot:OT_KUPW_A>
<ot:OT_KUPW_A>
  <ot:lokalnyId>A-2</ot:lokalnyId>
  <ot:geometria><gml:Polygon>
    <gml:exterior><gml:LinearRing><gml:posList>600000 600000 601000 600000 601000 601000 600000 601000 600000 600000</gml:posList></gml:LinearRing></gml:exterior>
  </gml:Polygon></ot:geometria>
</ot:OT_KUPW_A>
</root>""".encode()


class ParseTest(unittest.TestCase):
    def test_area_subtracts_holes_and_features_are_sorted_by_area(self):
        f = K.parse_kupw(GML)
        self.assertEqual([x["id"] for x in f], ["A-1", "A-2"])
        self.assertAlmostEqual(f[0]["area_km2"], 96.0, places=3)
        self.assertAlmostEqual(f[1]["area_km2"], 1.0, places=3)

    def test_rings_are_lonlat_and_centroid_lies_inside_the_outer_ring(self):
        f = K.parse_kupw(GML)[0]
        self.assertEqual(len(f["rings"]), 2)
        lons = [p[0] for p in f["rings"][0]]
        lats = [p[1] for p in f["rings"][0]]
        self.assertTrue(min(lons) < f["lon"] < max(lons) and min(lats) < f["lat"] < max(lats))
        self.assertTrue(10 < f["lon"] < 25 and 48 < f["lat"] < 56)


@unittest.skipUnless((INTERIM / "pl_bdoo_kupw.json").exists(), "run: pipeline process pl_bdoo_kupw")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((INTERIM / "pl_bdoo_kupw.json").read_text())["data"]

    def test_43_polygons_and_the_drawsko_area(self):
        p = self.d["ranges"]
        self.assertEqual(len(p), 43)
        self.assertAlmostEqual(p[0]["area_km2"], 348, delta=8)
        self.assertEqual(p, sorted(p, key=lambda r: -r["area_km2"]))


if __name__ == "__main__":
    unittest.main()
