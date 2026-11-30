import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources import eurostat_rago as e


class ParseTest(unittest.TestCase):
    def test_cells(self):
        self.assertEqual(e.parse_cell("877272 "), (877272.0, ""))
        self.assertEqual(e.parse_cell(": "), (None, ""))
        self.assertEqual(e.parse_cell(":@C"), (None, "C"))
        self.assertEqual(e.parse_cell("12 p"), (12.0, "p"))
        self.assertEqual(e.parse_cell("0 "), (0.0, ""))

    def test_rows_keep_only_polish_region_pairs_of_the_year(self):
        lines = [
            "freq,unit,c_unload,c_load,geo\\TIME_PERIOD\t2015 \t2020 ",
            "A,T,PL22,PL21,PL\t1 \t3995662 ",
            "A,T,PL22,PL21,DE\t1 \t5 ",
            "A,T,AL,PL51,PL\t1 \t9 ",
            "A,T,PL51,PL52,PL\t1 \t:@C",
            "A,THS_T,PL51,PL52,PL\t1 \t7 ",
        ]
        self.assertEqual(e.parse_rows(lines), [{"load": "PL21", "unload": "PL22", "value": 3995662.0, "flag": ""},
                                               {"load": "PL52", "unload": "PL51", "value": None, "flag": "C"}])

    def test_unknown_year_is_an_error(self):
        with self.assertRaises(ValueError):
            e.parse_rows(["freq,unit,c_unload,c_load,geo\\TIME_PERIOD\t2015 "], year="2020")


@unittest.skipUnless((INTERIM / "eurostat_rago.json").exists(), "run: pipeline fetch eurostat_rago && process eurostat_rago")
class DataTest(unittest.TestCase):
    def test_cells_include_confidential(self):
        c = json.loads((INTERIM / "eurostat_rago.json").read_text())["data"]["cells"]
        self.assertTrue(any(x["flag"] == "C" and x["value"] is None for x in c))
        self.assertTrue(any(x["load"] == "PL21" and x["unload"] == "PL22" and x["value"] == 3995662 for x in c))


if __name__ == "__main__":
    unittest.main()
