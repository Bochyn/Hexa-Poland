import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_nsp_wyznania import parse_gminas

FILE = INTERIM / "pl_nsp_wyznania.json"


def block(code, total, answered, rc, other, none, refused, ne=None):
    rows = [
        {"E": code, "F": "Ogółem", "I": str(total)},
        {"E": code, "F": "Udzielający odpowiedzi na pytanie o wyznanie", "I": str(answered)},
        {"E": code, "G": "należący do wyznania\n    w tym:", "I": str(rc + sum(other.values()))},
        {"E": code, "H": "Kościół katolicki - obrządek łaciński (Kościół rzymskokatolicki)", "I": str(rc)},
    ]
    rows += [{"E": code, "H": k, "I": str(v)} for k, v in other.items()]
    rows += [
        {"E": code, "G": "nienależący do żadnego wyznania", "I": str(none)},
        {"E": code, "F": "Odmawiający odpowiedzi na pytanie o wyznanie", "I": str(refused)},
    ]
    if ne:
        rows.append({"E": code, "F": "Nie ustalono", "I": str(ne)})
    return rows


class ParseTest(unittest.TestCase):
    def test_block_to_gmina(self):
        rows = [{"B": "DOLNOŚLĄSKIE"}] + block("0201011", 100, 80, 60, {"Świadkowie Jehowy": 5}, 15, 19, 1)
        got, supp = parse_gminas(rows)
        g = got["0201011"]
        self.assertEqual((g["population"], g["roman_catholic"], g["none"], g["refused"], g["not_established"]), (100, 60, 15, 19, 1))
        self.assertEqual(g["denominations"], {"Świadkowie Jehowy": 5})
        self.assertEqual(g["answered"] + g["refused"] + g["not_established"], g["population"])
        self.assertEqual(supp, 0)

    def test_status_row_left_out_is_null_not_zero(self):
        got, _ = parse_gminas(block("0201022", 50, 40, 30, {}, 10, 10))
        self.assertIsNone(got["0201022"]["not_established"])

    def test_x_cell_counts_as_suppressed(self):
        rows = block("0201022", 50, 40, 30, {"Kościół Prawosławny": 5}, 5, 10)
        rows[-2]["I"] = "x"
        got, supp = parse_gminas(rows)
        self.assertIsNone(got["0201022"]["none"])
        self.assertEqual(supp, 1)


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch pl_nsp_wyznania && pipeline process pl_nsp_wyznania")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = json.loads(FILE.read_text())["data"]["gminas"]

    def test_all_gminas_add_up_to_the_census_population(self):
        self.assertEqual(len(self.g), 2477)
        self.assertEqual(sum(x["population"] for x in self.g.values()), 38_036_118)

    def test_answers_add_up_in_every_gmina(self):
        for code, x in self.g.items():
            self.assertEqual(x["answered"] + x["refused"] + (x["not_established"] or 0), x["population"], code)
            self.assertGreater(x["roman_catholic"], 0, code)

    def test_orthodox_are_present_in_hajnowka(self):
        h = self.g["2005011"]
        self.assertGreater(h["denominations"]["Kościół Prawosławny"], h["roman_catholic"])


if __name__ == "__main__":
    unittest.main()
