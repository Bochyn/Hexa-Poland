import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_gus_praca import gmina_code, levels_by_section, powiats_by_section, section_columns, unemployment

FILE = INTERIM / "pl_gus_praca.json"
LETTERS = list("ABCDEFGHIJKLMNOPQRS")


def table26():
    head = {"J": "Rolnictwo\n(A)"} | {chr(ord("L") + 2 * i): f"Sekcja\n({c})" for i, c in enumerate(LETTERS[1:])}
    cols = ["J", "L", "N", "P", "R", "T", "V", "X", "Z", "AB", "AD", "AF", "AH", "AJ", "AL", "AN", "AP", "AR", "AT"]
    head = {c: f"Sekcja\n({L})" for c, L in zip(cols, LETTERS)}
    row = {"A": "10011212061000", "C": "12", "F": "61", "G": "Powiat m.Kraków", "H": "100"}
    row |= {c: str(i + 1) for i, c in enumerate(cols)}
    row["L"] = "."
    poland = {"A": "10000000000000", "C": "00", "F": "00", "G": "Polska", "H": "999"}
    return [{"A": "TABL. 26"}, head, row, poland], cols


class ParseTest(unittest.TestCase):
    def test_sections_found_from_header_letters(self):
        rows, cols = table26()
        self.assertEqual(section_columns(rows), dict(zip(LETTERS, cols)))

    def test_powiat_code_and_withheld_cell_is_none_and_counted(self):
        rows, _ = table26()
        out, supp = powiats_by_section(rows)
        self.assertEqual(list(out), ["1261"])
        self.assertEqual(out["1261"]["total"], 100)
        self.assertIsNone(out["1261"]["sections"]["B"])
        self.assertEqual(out["1261"]["sections"]["A"], 1)
        self.assertEqual(supp, 1)

    def test_national_and_voivodeship_rows_are_published_levels(self):
        rows, cols = table26()
        voiv = {"A": "10031200000000", "C": "12", "D": "0", "E": "00", "F": "00", "G": "Województwo Małopolskie", "H": "500"}
        voiv |= {c: str(10 * (i + 1)) for i, c in enumerate(cols)}
        region = voiv | {"A": "10031210000000", "D": "1", "G": "Region Małopolskie"}
        poland = rows[3] | {c: str(100 * (i + 1)) for i, c in enumerate(cols)}
        poland["D"], poland["E"] = "0", "00"
        out = levels_by_section([*rows[:3], poland, voiv, region])
        self.assertEqual(out["poland"]["total"], 999)
        self.assertEqual(out["poland"]["sections"]["B"], 200)
        self.assertEqual(list(out["voivodeships"]), ["12"])
        self.assertEqual(out["voivodeships"]["12"]["sections"]["C"], 30)

    def test_gmina_code_only_for_types_1_to_3(self):
        base = {"A": "10071412865011", "C": "14", "F": "65", "G": "01", "H": "1"}
        self.assertEqual(gmina_code(base), "1465011")
        self.assertIsNone(gmina_code(base | {"H": "4"}))
        self.assertIsNone(gmina_code(base | {"H": "0"}))
        self.assertIsNone(gmina_code({"A": "KTS", "H": "Typ gminy"}))

    def test_unemployment_rows(self):
        rows = [
            {"A": "02", "B": "00", "C": "Woj. DOLNOŚLĄSKIE", "D": "65.9", "E": "5.5"},
            {"A": "02", "B": "01", "C": "bolesławiecki", "D": "1.2", "E": "3.9"},
        ]
        out, supp = unemployment(rows)
        self.assertEqual(out, {"0201": {"name": "bolesławiecki", "rate_pct": 3.9, "unemployed_thousands": 1.2}})
        self.assertEqual(supp, 0)


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch pl_gus_praca && pipeline process pl_gus_praca")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(FILE.read_text())["data"]

    def test_powiat_totals_add_up_to_poland(self):
        self.assertEqual(len(self.d["powiats"]), 380)
        self.assertEqual(sum(p["total"] for p in self.d["powiats"].values()), 15_099_918)

    def test_warszawa_exact_and_agriculture(self):
        w = self.d["powiats"]["1465"]
        self.assertEqual(w["total"], 941_200)
        self.assertEqual(w["sections"]["A"], 4853)
        self.assertEqual(self.d["gminas"]["1465011"]["working"], 941_200)

    def test_withheld_cells_are_null_and_counted(self):
        nulls = sum(v is None for p in self.d["powiats"].values() for v in p["sections"].values())
        self.assertEqual(nulls, self.d["suppressed"]["table_26"])
        self.assertEqual(nulls, 16)

    def test_published_national_and_voivodeship_levels(self):
        pl = self.d["poland"]
        self.assertEqual(pl["total"], 15_099_918)
        self.assertEqual(len(self.d["voivodeships"]), 16)
        self.assertEqual(sum(v["total"] for v in self.d["voivodeships"].values()), 15_099_918)
        for lv in [pl, *self.d["voivodeships"].values()]:
            self.assertTrue(all(v is not None for v in lv["sections"].values()))
        self.assertEqual(pl["sections"]["B"], 126_120)

    def test_gmina_count_and_unemployment(self):
        self.assertEqual(len(self.d["gminas"]), 2479)
        self.assertEqual(len(self.d["unemployment"]), 380)
        self.assertEqual(self.d["unemployment"]["1465"]["rate_pct"], 1.6)


if __name__ == "__main__":
    unittest.main()
