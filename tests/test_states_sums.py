import json
import unittest

from pipeline.build import states as S
from pipeline.core.paths import WEB_DATA


def city(abbr, pop, food, gdp, est=False, s21=100, s25=110):
    return {"tier": "city", "states": [abbr], "population": pop, "employed": pop // 2, "jobs": {"A": food, "B": 1},
            "yields": {"food": food, "production": 1, "gold": gdp, "science": 1, "culture": 1}, "gdp": gdp, "gdp_year": 2024,
            "gdp_estimated": est, "pop_series": {"2021": s21, "2025": s25}}


class StatesSumsTest(unittest.TestCase):
    def test_sums_and_flags(self):
        e = S.economy_of([city("DS", 10, 3, 100), city("DS", 5, 4, 50, est=True)])
        self.assertEqual((e["population"], e["employed"], e["gdp"], e["yields"]["food"], e["jobs"]["A"]), (15, 7, 150, 7, 7))
        self.assertTrue(e["gdp_estimated"])
        self.assertEqual((e["growth"], e["growth_years"]), (0.1, [2021, 2025]))

    def test_null_propagates(self):
        e = S.economy_of([city("DS", 10, None, 100), city("DS", 5, 4, None)])
        self.assertIsNone(e["yields"]["food"])
        self.assertIsNone(e["gdp"])
        self.assertIsNone(e["yields"]["gold"])
        self.assertEqual(e["yields"]["production"], 2)

    def test_published_level_sets_jobs_and_production_but_not_the_other_yields(self):
        level = {"total": 500, "sections": {k: 1 for k in "ABCDEFGHIJKLMNOPQRS"} | {"B": 10, "C": 20, "D": 30, "E": 40, "F": 50}}
        e = S.economy_of([city("DS", 10, None, 100), city("DS", 5, 4, 50)], level)
        self.assertEqual(e["jobs"]["B"], 10)
        self.assertEqual(e["yields"]["production"], 150)
        self.assertIsNone(e["yields"]["food"])
        self.assertEqual((e["production_level"], e["production_lower_bound"]), ("published", False))
        self.assertNotIn("production_level", S.economy_of([city("DS", 10, 3, 100)]))

    def test_rank_desc(self):
        self.assertEqual(S.rank_desc([5, None, 9, 5]), [2, None, 1, 3])

    def test_energy(self):
        res = {"types": [{"id": "wind", "unit": "MW"}, {"id": "coal", "unit": "km²"}, {"id": "hydro", "unit": "MW"}],
               "items": [{"type": "wind", "state": "DS", "value": 50.5}, {"type": "wind", "state": "DS", "value": 60},
                         {"type": "coal", "state": "DS", "value": 9}, {"type": "wind", "state": "LD", "value": 70}]}
        e = S.energy_of(res, "DS")
        self.assertEqual((e["by_type"], e["sites"], e["total"]), ({"wind": 110.5, "hydro": 0}, {"wind": 2, "hydro": 0}, 110.5))
        self.assertIsNone(S.energy_of(None, "DS"))

    def test_energy_note_has_a_polish_sibling_in_the_built_file(self):
        path = WEB_DATA / "states.json"
        if not path.exists():
            self.skipTest("states.json not built")
        for state in json.loads(path.read_text()):
            if state["energy"] is not None:
                note = state["energy"]["note_pl"]
                self.assertTrue(isinstance(note, str) and note.strip(), state["abbr"])


if __name__ == "__main__":
    unittest.main()
