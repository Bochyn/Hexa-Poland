import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_parki import match_name, parse_visits, simplify

PATH = INTERIM / "pl_parki.json"


class HelpersTest(unittest.TestCase):
    def test_visits_are_persons_and_whole_thousands_are_flagged_estimates(self):
        rows = [{"A": "Karkonoski", "M": "2400"}, {"A": "Tatrzański", "M": "5091.7719999999999"},
                {"A": "Gór Stołowych", "M": "1296.3"}, {"A": "O G Ó Ł E M", "M": "16390.5"}, {"A": "Ujście Warty", "M": "–"}]
        got = parse_visits(rows)
        self.assertEqual(got["Karkonoski"], (2400000, True))
        self.assertEqual(got["Tatrzański"], (5091772, False))
        self.assertEqual(got["Gór Stołowych"], (1296300, False))
        self.assertNotIn("O G Ó Ł E M", got)
        self.assertEqual(got["Ujście Warty"], (None, False))

    def test_gus_names_match_the_gdos_names(self):
        names = ["Tatrzański Park Narodowy", "Park Narodowy Gór Stołowych", "Babiogórski Park Narodowy z siedzibą w Zawoi",
                 "Park Narodowy Bory Tucholskie", "Park Narodowy Ujście Warty"]
        for gus, want in [("Tatrzański", names[0]), ("Gór Stołowych", names[1]), ("Babiogórski", names[2]),
                          ("Bory Tucholskie", names[3]), ("Ujście Warty", names[4])]:
            self.assertEqual(match_name(gus, names), want)
        self.assertIsNone(match_name("Nieistniejący", names))

    def test_simplify_keeps_corners_and_drops_collinear_points(self):
        ring = [(0, 0), (1, 0.0001), (2, 0), (2, 2), (0, 2), (0, 0)]
        out = simplify(ring, 0.01)
        self.assertEqual(out, [(0, 0), (2, 0), (2, 2), (0, 2), (0, 0)])


@unittest.skipUnless(PATH.exists(), "pl_parki interim not built")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(PATH.read_text())["data"]

    def test_23_parks_with_visits_in_2024(self):
        parks = self.data["parks"]
        self.assertEqual(len(parks), 23)
        self.assertEqual(parks["Tatrzański"]["visits"], 5091772)
        self.assertTrue(all(p["rings"] for p in parks.values()))

    def test_tatra_area_is_about_212_km2(self):
        self.assertAlmostEqual(self.data["parks"]["Tatrzański"]["area_km2"], 212, delta=8)
