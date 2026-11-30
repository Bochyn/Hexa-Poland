import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_psp import WEATHER, assign_rows

FILE = INTERIM / "pl_psp.json"

GMINAS = [
    {"geoid": "0603032", "name": "Chełm", "powiat": "0603"},
    {"geoid": "0603102", "name": "Sawin", "powiat": "0603"},
    {"geoid": "1465011", "name": "Warszawa", "powiat": "1465"},
    {"geoid": "0201011", "name": "Bolesławiec", "powiat": "0201"},
]


def row(code, name, **counts):
    return {"code": code, "name": name, "counts": {"OGÓŁEM": 10, **counts}}


class AssignTest(unittest.TestCase):
    def test_city_districts_fold_into_the_city_gmina(self):
        out = assign_rows([row("146501", "Warszawa", **{"Przybory wód": 1}),
                           row("146502", "Warszawa", **{"Przybory wód": 2})], GMINAS)
        self.assertEqual(out["1465011"]["Przybory wód"], 3)
        self.assertEqual(out["1465011"]["OGÓŁEM"], 20)

    def test_repeated_code_is_resolved_by_name_in_the_powiat(self):
        out = assign_rows([row("060303", "Chełm"), row("060303", "Sawin")], GMINAS)
        self.assertEqual(sorted(out), ["0603032", "0603102"])

    def test_unknown_code_outside_city_powiat_fails(self):
        with self.assertRaises(ValueError):
            assign_rows([row("020199", "Nigdzie")], GMINAS)


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch pl_psp && pipeline process pl_psp")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(FILE.read_text())["data"]
        cls.g = cls.data["gminas"]

    def test_bielsko_biala_flood_calls_2024(self):
        self.assertEqual(self.g["2461011"]["2024"]["Przybory wód"], 715)

    def test_every_gmina_present_and_codes_are_7_digits(self):
        self.assertEqual(len(self.g), 2479)
        self.assertTrue(all(len(k) == 7 for k in self.g))

    def test_weather_is_the_sum_of_the_four_categories(self):
        y = self.g["2461011"]["2024"]
        self.assertEqual(y["weather"], sum(y[c] for c in WEATHER))

    def test_szczawa_missing_in_2025_is_null_not_zero(self):
        self.assertIsNone(self.g["1207132"]["2025"])
