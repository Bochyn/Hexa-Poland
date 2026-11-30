import json
import unittest

from pipeline.core.paths import INTERIM

PATH = INTERIM / "nid.json"


@unittest.skipUnless(PATH.exists(), "nid interim not built")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(PATH.read_text())["data"]
        cls.by_name = {m["name"]: m for m in cls.data["monuments"]}

    def test_components_are_merged_by_name(self):
        self.assertEqual(self.data["components"], 184)
        self.assertLess(len(self.data["monuments"]), 184)
        zabrze = self.by_name["Zabrze - zespół zabytkowych kopalni węgla kamiennego"]
        self.assertEqual(zabrze["parts"], 2)
        self.assertAlmostEqual(zabrze["lat"], 50.2952, places=3)

    def test_shipyard_is_a_technical_monument_entered_in_2018(self):
        m = self.by_name["Gdańsk - Stocznia Gdańska, miejsce narodzin Solidarności"]
        self.assertEqual((m["class"], m["entered"]), ("zabytek techniki", "2018-12-10"))

    def test_first_list_is_dated_1994_09_08(self):
        first = [m for m in self.data["monuments"] if m["entered"] == "1994-09-08"]
        self.assertEqual(len(first), 15)
