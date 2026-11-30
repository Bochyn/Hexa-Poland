import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.cordis import PIC, sum_rows

PATH = INTERIM / "cordis.json"


def row(pic, project, net, name="X"):
    return {"organisationID": pic, "projectID": project, "netEcContribution": net, "name": name}


class SumTest(unittest.TestCase):
    def test_sums_by_pic_and_ignores_other_organisations(self):
        rows = [row("1", "p1", "100.5", "ONE"), row("1", "p2", "200", "ONE"), row("2", "p1", "7"), row("9", "p3", "1000")]
        out = sum_rows(rows, {"a": "1", "b": "2", "c": "3"})
        self.assertEqual(out["a"], {"pic": "1", "name": "ONE", "participations": 2, "projects": 2, "net_ec_eur": 300.5})
        self.assertEqual(out["b"]["net_ec_eur"], 7)
        self.assertEqual((out["c"]["participations"], out["c"]["net_ec_eur"], out["c"]["name"]), (0, 0, None))

    def test_an_empty_amount_counts_as_zero_and_a_project_is_counted_once(self):
        out = sum_rows([row("1", "p1", ""), row("1", "p1", "5")], {"a": "1"})
        self.assertEqual((out["a"]["participations"], out["a"]["projects"], out["a"]["net_ec_eur"]), (2, 1, 5))

    def test_ten_distinct_pics(self):
        self.assertEqual(len(set(PIC.values())), 10)


@unittest.skipUnless(PATH.exists(), "cordis interim not built")
class DataTest(unittest.TestCase):
    def test_every_university_has_participations_and_a_cordis_name(self):
        data = json.loads(PATH.read_text())["data"]
        self.assertEqual(data["snapshot"], "2026-11-05")
        self.assertEqual(set(data["universities"]), set(PIC))
        for u, v in data["universities"].items():
            self.assertGreater(v["participations"], 0, u)
            self.assertTrue(v["name"], u)
