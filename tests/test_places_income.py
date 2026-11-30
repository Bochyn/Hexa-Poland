import json
import unittest

from pipeline.build import places
from pipeline.core.paths import RAW, WEB_DATA

COUNTIES = [{"geoid": f"01010{i}1", "name": f"G{i}", "powiat": "0101", "state_fips": "01", "type": "urban", "rings": []}
            for i in range(1, 10)]


def unit(income, tax, fee=None):
    return {"income": income * 100, "property_tax": None if tax is None else tax * 100, "mining_fee": None if fee is None else fee * 100}


class ThresholdTest(unittest.TestCase):
    def test_median_and_thresholds(self):
        units = {k: unit(100, t, f) for k, (t, f) in zip(("010101", "010102", "010103", "010104", "010105", "010106", "010107"),
                                                         [(5, None), (6, None), (7, None), (8, None), (9, 3), (20, None), (30, 40)])}
        gminas, info = places.income_block(units, COUNTIES, {c["geoid"] for c in COUNTIES})
        self.assertEqual(info["median_property_tax_share"], 0.08)
        self.assertEqual(info["thresholds"], {"property_tax_share": 0.16, "mining_fee_share": 0.02})
        shown = {g["name"]: (g["show_property_tax"], g["show_mining_fee"]) for g in gminas.values()}
        self.assertEqual(shown["G5"], (False, True))
        self.assertEqual(shown["G6"], (True, False))
        self.assertEqual(shown["G7"], (True, True))
        self.assertEqual(shown["G3"], (False, False))
        self.assertIsNone(gminas["0101011"]["mining_fee_share"])

    def test_median_among_the_gminas_that_receive_the_fee(self):
        units = {"010101": unit(100, 5, 4), "010102": unit(100, 5, 10), "010103": unit(100, 5, 6), "010104": unit(100, 5),
                 "010105": unit(100, 5, 0), "010106": unit(100, 5, -1)}
        _, info = places.income_block(units, COUNTIES, set())
        self.assertEqual((info["mining_fee_gminas"], info["median_mining_fee_share_receiving"]), (3, 0.06))
        self.assertEqual(info["median_mining_fee_share"], 0.05)
        en, pl = places.income_rules(info)
        self.assertIn("3 gminas that receive it (6.00%)", en)
        self.assertIn("3 gminach, które ją otrzymują (6,00%)", pl)

    def test_units_with_no_share_are_left_out_of_the_median_not_counted_as_zero(self):
        units = {"010101": unit(100, 5, 10), "010102": unit(100, 5, 20), "010103": unit(100, 5, -3), "010104": unit(100, 5)}
        _, info = places.income_block(units, COUNTIES, set())
        self.assertEqual(info["median_mining_fee_share"], 0.15)
        self.assertEqual((info["mining_fee_with_figure"], info["mining_fee_gminas"]), (2, 2))

    def test_the_rule_does_not_claim_most_gminas_receive_nothing(self):
        _, info = places.income_block({"010101": unit(100, 5, 10), "010102": unit(100, 5)}, COUNTIES, set())
        en, pl = places.income_rules(info)
        self.assertNotIn("most gminas receive none", en)
        self.assertNotIn("większość gmin jej nie dostaje", pl)
        self.assertIn("left out of that paragraph's median", en)

    def test_a_high_median_is_capped_at_25_per_cent(self):
        units = {f"01010{i}": unit(100, 40 + i) for i in range(1, 8)}
        _, info = places.income_block(units, COUNTIES, set())
        self.assertEqual(info["thresholds"]["property_tax_share"], 0.25)

    def test_only_gminas_with_a_place_get_an_entry_and_amounts_are_whole_pln(self):
        units = {"010101": unit(1000.55, 100.4), "010102": unit(500, 10)}
        gminas, _ = places.income_block(units, COUNTIES, {"0101011"})
        self.assertEqual(list(gminas), ["0101011"])
        self.assertEqual((gminas["0101011"]["revenue"], gminas["0101011"]["property_tax"]), (1001, 100))

    def test_a_negative_paragraph_keeps_its_amount_and_has_no_share(self):
        self.assertEqual(places.income_shares({"income": 10000, "property_tax": 500, "mining_fee": -5}), (0.05, None))
        self.assertEqual(places.income_shares({"income": 0, "property_tax": 5, "mining_fee": None}), (None, None))
        units = {"010101": unit(100, 10, -2), "010102": unit(100, 9), "010103": unit(100, 8)}
        gminas, _ = places.income_block(units, COUNTIES, {"0101011"})
        g = gminas["0101011"]
        self.assertEqual((g["mining_fee"], g["mining_fee_share"], g["show_mining_fee"]), (-2, None, False))

    def test_rule_text_is_neutral_about_cause(self):
        _, info = places.income_block({"010101": unit(100, 10)}, COUNTIES, set())
        en, pl = places.income_rules(info)
        for t in (en, pl):
            self.assertIn("0310", t)
            self.assertIn("0460", t)
        self.assertIn("does not publish who pays", en)
        self.assertIn("nie publikuje, kto płaci", pl)
        self.assertIn("does not say that one causes the other", en)
        self.assertNotIn("—", en + pl)


@unittest.skipUnless((WEB_DATA / "places.json").exists(), "places.json not built")
class BuiltIncomeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((WEB_DATA / "places.json").read_text(encoding="utf-8"))

    def test_research_numbers(self):
        if "gminas" not in self.doc:
            self.skipTest("no income block")
        g, info = self.doc["gminas"], self.doc["gmina_income"]
        self.assertAlmostEqual(g["1001042"]["property_tax_share"], 0.456, places=3)
        self.assertAlmostEqual(g["0225033"]["mining_fee_share"], 0.048, places=3)
        self.assertTrue(g["0225033"]["show_mining_fee"] and g["1001042"]["show_property_tax"])
        self.assertAlmostEqual(info["median_property_tax_share"], 0.078, places=3)
        self.assertEqual(info["count"], 2479)
        self.assertGreater(info["mining_fee_gminas"], 100)
        self.assertGreater(info["median_mining_fee_share_receiving"], 0)
        self.assertEqual({p["gmina"] for p in self.doc["places"] if p["gmina"]}, set(g))

    def test_paragraph_names_are_those_of_the_classification(self):
        pdf = RAW / "pl_mf_klasyfikacja" / "klasyfikacja_2022_513.pdf"
        if not pdf.exists():
            self.skipTest("classification PDF not present")
        from pipeline.core.pdf_text import extract
        text = "\n".join(extract(pdf))
        for code, (_, pl) in places.PARAGRAPHS.items():
            self.assertRegex(text, rf"(?m)^{code[:3]}\s+{pl}\s*$")


if __name__ == "__main__":
    unittest.main()
