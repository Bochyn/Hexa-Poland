import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources import pl_lesistosc as S

FILE = INTERIM / "pl_lesistosc.json"


def row(uid, val):
    return {"id": uid, "name": "x", "values": [{"year": "2025", "val": val, "attrId": 1}]}


class ParseTest(unittest.TestCase):
    def test_unit_id_gives_voivodeship_code(self):
        self.assertEqual(S.unit_to_voivodeship("011200000000"), "12")
        self.assertIsNone(S.unit_to_voivodeship("011212001000"))
        self.assertIsNone(S.unit_to_voivodeship("0112"))

    def test_values_by_voivodeship_keeps_null(self):
        got = S.voivodeship_values([row("011200000000", 28.6), row("071400000000", None), row("011212001000", 9)])
        self.assertEqual(got, {"12": 28.6, "14": None})


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch pl_lesistosc && pipeline process pl_lesistosc")
class DataTest(unittest.TestCase):
    def test_sixteen_voivodeships_in_percent(self):
        d = json.loads(FILE.read_text())["data"]
        v = d["voivodeships"]
        self.assertEqual(len(v), 16)
        self.assertTrue(all(0 < x < 100 for x in v.values()))
        self.assertEqual(v["12"], 28.6)
