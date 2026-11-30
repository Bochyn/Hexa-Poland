import json
import math
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_bdoo import shoelace_m2, stitch, thin

PATH = INTERIM / "pl_bdoo.json"


def haversine_km(a, b):
    (lo1, la1), (lo2, la2) = (map(math.radians, p) for p in (a, b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


def chain_km(coords):
    return sum(haversine_km(a, b) for a, b in zip(coords, coords[1:]))


class HelpersTest(unittest.TestCase):
    def test_stitch_joins_flipped_segments_within_tolerance(self):
        segs = [[(0, 0), (100, 0)], [(200, 0), (100.4, 0.3)], [(200, 0), (300, 0)], [(5000, 5000), (5100, 5000)]]
        chains = sorted(stitch(segs), key=lambda c: -len(c[1]))
        self.assertEqual(sorted(chains[0][1]), [0, 1, 2])
        xs = [p[0] for p in chains[0][0]]
        self.assertTrue(xs == sorted(xs) or xs == sorted(xs, reverse=True))
        self.assertEqual(len(chains), 2)

    def test_stitch_takes_straightest_branch(self):
        segs = [[(0, 0), (100, 0)], [(100, 0), (200, 0)], [(100, 0), (100, 100)]]
        chain, members = max(stitch(segs), key=lambda c: len(c[1]))
        self.assertEqual({p[1] for p in chain}, {0})
        self.assertEqual(len(members), 2)

    def test_shoelace_and_thin(self):
        self.assertEqual(shoelace_m2([(0, 0), (1000, 0), (1000, 1000), (0, 1000)]), 1e6)
        self.assertIsNone(thin([(0, 0), (1, 0), (0, 1), (0, 0)], closed=True))


@unittest.skipUnless(PATH.exists(), "data/interim/pl_bdoo.json missing (run pipeline fetch/process pl_bdoo)")
class PlBdooDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(PATH.read_text(encoding="utf-8"))["data"]

    def longest(self, name):
        return max((chain_km(r["coords"]) for r in self.d["rivers"] if r["name"] == name), default=0)

    def test_big_rivers(self):
        self.assertGreater(self.longest("Wisła"), 900)
        self.assertGreater(self.longest("Odra"), 500)

    def test_lakes(self):
        lakes = self.d["lakes"]
        self.assertGreater(sum(1 for l in lakes if l["name"]), 200)
        self.assertGreater(max(l["area_km2"] for l in lakes if l["name"] == "Śniardwy"), 100)
        self.assertTrue(all(l["area_km2"] >= 1 for l in lakes))

    def test_shape_and_nulls(self):
        for r in self.d["rivers"][:200]:
            self.assertEqual(set(r), {"name", "mphp", "width_m", "coords"})
            self.assertGreaterEqual(len(r["coords"]), 2)
            self.assertNotEqual(r["width_m"], 0)
        lon, lat = self.d["rivers"][0]["coords"][0]
        self.assertTrue(14 < lon < 25 and 48 < lat < 55.5)
        self.assertIn("river_rule", self.d)
        self.assertIn("lake_rule", self.d)


if __name__ == "__main__":
    unittest.main()
