import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_gus_ludnosc import age_blocks, area_km2, gmina_rows

FILE = INTERIM / "pl_gus_ludnosc.json"


def band(a, n):
    return {"A": a, "C": str(n)}


class ParseTest(unittest.TestCase):
    def test_gmina_rows_skip_districts_and_units_above_gmina(self):
        rows = [
            {"A": "Powiat x", "B": "0201000", "C": "9"},
            {"A": "m. A", "B": "0201011", "C": "5"},
            {"A": "dzielnica", "B": "1465018", "C": "7"},
            {"A": "gm. B", "B": "0201043", "C": "4"},
        ]
        self.assertEqual(gmina_rows(rows, "C"), {"0201011": 5, "0201043": 4})

    def test_age_blocks_merge_75_plus_and_ignore_single_years_and_aggregates(self):
        rows = [{"A": "Big", "B": "0201011", "C": "100"}]
        for i, lo in enumerate(range(0, 75, 5)):
            rows += [band(f"{lo}    -    {lo + 4}", 5), band(str(lo), 99)]
        rows += [band("75   -    79", 3), band("80   -    84", 2), band("85 i więcej", 1), band("Wiek  produkcyjny", 77)]
        rows += [{"A": "Small", "B": "0201022", "C": "8"}] + [band(f"{lo}    -    {lo + 4}", 1) for lo in range(0, 70, 5)]
        rows += [band("70   -    74", 1), band("75 i więcej", 2)]
        rows += [{"A": "Dzielnica", "B": "1465018", "C": "1"}, band("0    -    4", 1)]
        got = age_blocks(rows)
        self.assertEqual(got["0201011"], [5] * 15 + [6])
        self.assertEqual(got["0201022"], [1] * 15 + [2])
        self.assertNotIn("1465018", got)

    def test_area_from_hectares(self):
        rows = [{"A": "020101 1", "C": "2285"}, {"A": "020104 3", "C": "17659"}, {"A": "x", "C": "1"}]
        self.assertEqual(area_km2(rows), {"0201011": 22.85, "0201043": 176.59})


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch pl_gus_ludnosc && pipeline process pl_gus_ludnosc")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(FILE.read_text())["data"]

    def test_gmina_sum_equals_national_total_to_the_person(self):
        pops = [g["population"] for g in self.data["gminas"].values()]
        self.assertEqual(len(pops), 2479)
        self.assertEqual(sum(pops), self.data["national"]["population"])
        self.assertEqual(self.data["national"]["date"], "2026-06-30")

    def test_warszawa(self):
        w = self.data["gminas"]["1465011"]
        self.assertGreater(w["population"], 1_800_000)
        self.assertEqual(sum(w["age5"]), w["population"])

    def test_every_gmina_has_16_age_groups_adding_up_and_area(self):
        for code, g in self.data["gminas"].items():
            self.assertEqual(len(code), 7)
            self.assertEqual(len(g["age5"]), 16, code)
            self.assertEqual(sum(g["age5"]), g["population"], code)
            self.assertGreater(g["area_km2"], 0, code)


if __name__ == "__main__":
    unittest.main()
