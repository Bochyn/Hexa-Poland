import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_prg import simplify

PATH = INTERIM / "pl_prg.json"


def inside(pt, rings):
    x, y = pt
    hit = False
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                hit = not hit
    return hit


class SimplifyTest(unittest.TestCase):
    def test_drops_close_vertices_keeps_closing_point(self):
        ring = [(17.0, 51.0), (17.0005, 51.0), (17.01, 51.0), (17.01, 51.01), (17.0, 51.0)]
        out = simplify(ring)
        self.assertNotIn((17.0005, 51.0), out)
        self.assertEqual(out[0], out[-1])
        self.assertEqual(len(out), 4)

    def test_tiny_ring_is_dropped(self):
        self.assertIsNone(simplify([(17.0, 51.0), (17.0001, 51.0), (17.0, 51.0001), (17.0, 51.0)]))


@unittest.skipUnless(PATH.exists(), "data/interim/pl_prg.json missing (run pipeline fetch/process pl_prg)")
class PlPrgDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(PATH.read_text(encoding="utf-8"))["data"]

    def test_counts_and_unique_codes(self):
        d = self.d
        self.assertEqual((len(d["states"]), len(d["powiaty"]), len(d["counties"])), (16, 380, 2479))
        self.assertEqual(len({s["fips"] for s in d["states"]}), 16)
        self.assertEqual(len({p["teryt"] for p in d["powiaty"]}), 380)
        self.assertEqual(len({c["geoid"] for c in d["counties"]}), 2479)

    def test_every_gmina_has_listed_powiat(self):
        codes = {p["teryt"] for p in self.d["powiaty"]}
        for c in self.d["counties"]:
            self.assertIn(c["powiat"], codes)
            self.assertEqual(c["powiat"], c["geoid"][:4])
            self.assertIn(c["type"], ("urban", "rural", "urban_rural"))

    def test_hala_stulecia_in_wroclaw(self):
        pt = (17.0770, 51.1069)
        hits = [c["geoid"] for c in self.d["counties"] if inside(pt, c["rings"])]
        self.assertEqual(hits, ["0264011"])

    def test_zalew_wislany_is_inland_water(self):
        self.assertTrue(inside((19.55, 54.36), self.d["inland_waters"]))
