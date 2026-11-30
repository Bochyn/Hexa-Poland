import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

from pipeline.core.paths import RAW
from pipeline.sources import pl_mf_jst as S


def make_dbf(cols, rows):
    rec_len = 1 + sum(c[2] for c in cols)
    out = bytearray(struct.pack("<BBBBIHH20x", 3, 26, 3, 18, len(rows), 32 + 32 * len(cols) + 1, rec_len))
    for name, typ, length, dec in cols:
        out += name.encode().ljust(11, b"\0") + typ.encode() + b"\0" * 4 + bytes([length, dec]) + b"\0" * 14
    out += b"\r"
    for row in rows:
        out += b" "
        for (name, typ, length, dec), v in zip(cols, row):
            out += (f"{v:.{dec}f}".encode().rjust(length) if typ == "N" else str(v).encode().ljust(length))
    return bytes(out) + b"\x1a"


ID = [("WK", "C", 2, 0), ("PK", "C", 2, 0), ("GK", "C", 2, 0), ("GT", "C", 1, 0), ("PT", "C", 1, 0), ("WERSJA", "N", 2, 0)]
CLS = [("DZIAL", "C", 3, 0), ("PAR", "C", 3, 0), ("PAR4", "C", 1, 0)]
R4 = [("R4", "N", 15, 2)]


LAND = ("02", "01", "00", "0", "1", 0)
G1 = ("02", "01", "01", "2", "0", 0)
G2 = ("02", "01", "02", "3", "0", 0)
CITY = ("14", "65", "00", "0", "2", 0)
VOIV = ("02", "00", "00", "0", "0", 0)
UNION = ("02", "01", "01", "Z", "8", 0)

INCOME = [
    (*LAND, "756", "001", "0", 10.00),
    (*LAND, "758", "231", "0", 1.50),
    (*G1, "756", "001", "0", 100.00),
    (*G1, "756", "002", "0", 5.25),
    (*G1, "700", "097", "0", 20.00),
    (*G2, "756", "001", "0", 50.00),
    (*G2, "758", "662", "0", 2.00),
    (*CITY, "756", "001", "0", 1000.00),
    (*CITY, "756", "002", "0", 300.00),
    (*VOIV, "756", "001", "0", 99999.00),
    (*UNION, "700", "097", "0", 77777.00),
    ("02", "01", "01", "2", "0", 0, "700", "097", "0", 0.5),
]
SPENDING = [
    (*LAND, "600", "401", "0", 8.00),
    (*LAND, "600", "605", "0", 2.00),
    (*G1, "801", "401", "0", 60.00),
    (*G1, "801", "605", "0", 40.00),
    (*G1, "600", "231", "0", 3.00),
    (*G2, "801", "401", "0", 30.00),
    (*G2, "801", "661", "0", 4.00),
    (*CITY, "801", "401", "0", 500.00),
    (*CITY, "600", "606", "0", 200.00),
    (*VOIV, "600", "605", "0", 99999.00),
    (*UNION, "600", "605", "0", 88888.00),
]
DEBT = [(*G1, 7.0), (*G2, 3.0), (*CITY, 12.5)]


def fixture(tmp: Path):
    for name, member, cols, rows in (
        ("rb27s_2025.zip", "Rb27S.dbf", ID + CLS + R4, INCOME),
        ("rb28s_2025.zip", "Rb28S.dbf", ID + CLS + R4, SPENDING),
        ("rbz_2025.zip", "RbZ.dbf", ID + [("E", "N", 15, 2)], DEBT),
    ):
        with zipfile.ZipFile(tmp / name, "w") as z:
            z.writestr(member, make_dbf(cols, rows))
    return tmp


def run(tmp):
    inc, spe, debt = (
        S.read_income(tmp / "rb27s_2025.zip"),
        S.read_spending(tmp / "rb28s_2025.zip"),
        S.read_debt(tmp / "rbz_2025.zip"),
    )
    latest = S.merge(inc.latest(), spe.latest(), debt.latest())
    powiaty, total = S.aggregate(latest)
    return powiaty, total, inc, spe


class AggregateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.powiaty, cls.total, cls.inc, cls.spe = run(fixture(Path(cls._tmp.name)))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_only_powiat_and_city_units_make_powiaty(self):
        self.assertEqual(sorted(self.powiaty), ["0201", "1465"])
        self.assertEqual([self.powiaty[t]["city"] for t in sorted(self.powiaty)], [False, True])

    def test_city_is_counted_once_in_county_block_without_gminas(self):
        c = self.powiaty["1465"]
        self.assertEqual((c["n_gminas"], c["gminas"]), (0, None))
        self.assertEqual(c["county"]["income"], 1300.0)
        self.assertEqual(c["county"]["spending"], 700.0)
        self.assertEqual(c["county"]["debt"], 12.5)

    def test_gminas_are_summed_and_county_is_separate(self):
        p = self.powiaty["0201"]
        self.assertEqual(p["n_gminas"], 2)
        self.assertEqual(p["county"]["income"], 11.5)
        self.assertEqual(p["gminas"]["income"], 177.75)
        self.assertEqual(p["gminas"]["spending"], 137.0)
        self.assertEqual(p["gminas"]["debt"], 10.0)

    def test_pit_cit_capital_transfers_and_divisions(self):
        g = self.powiaty["0201"]["gminas"]
        self.assertEqual((g["pit_share"], g["cit_share"]), (150.0, 5.25))
        self.assertEqual(g["capital_spending"], 44.0)
        self.assertEqual(g["transfers_in"], 2.0)
        self.assertEqual(g["transfers_out"], 7.0)
        self.assertEqual(g["divisions"], {"600": 3.0, "801": 134.0})

    def test_missing_is_null_not_zero(self):
        county = self.powiaty["0201"]["county"]
        self.assertIsNone(county["debt"])
        self.assertIsNone(county["cit_share"])
        self.assertIsNone(self.powiaty["1465"]["county"]["transfers_in"])

    def test_voivodeships_and_unions_are_excluded_from_totals_but_listed_in_the_reference(self):
        self.assertEqual(self.total["income"], 11.5 + 177.75 + 1300.0)
        by = self.inc.by_type
        self.assertEqual(by["voivodeship"]["income"], 9999900)
        self.assertEqual(by["union"]["income"], 7777700)
        self.assertEqual(self.spe.by_type["union"]["spending"], 8888800)

    def test_highest_version_of_a_unit_wins(self):
        u = S.Units()
        u.acc[("a",)][0.0]["income"] = 5
        u.acc[("a",)][2.0]["income"] = 7
        u.acc[("a",)][1.0]["income"] = 9
        self.assertEqual(u.latest()[("a",)]["income"], 7)

    def test_unknown_unit_type_raises_and_gmina_without_powiat_raises(self):
        with self.assertRaises(ValueError):
            S.classify("9", "0", "00")
        with self.assertRaises(ValueError):
            S.aggregate({("02", "01", "01", "2", "0"): {"income": 1}})


@unittest.skipUnless((RAW / "pl_mf_jst" / "rb27s_2025.zip").exists(), "needs the cached MF files")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = S.PlMfJst().process()

    def test_380_powiaty_and_known_units(self):
        p = self.out["powiaty"]
        self.assertEqual(len(p), 380)
        self.assertEqual(sum(v["city"] for v in p.values()), 66)
        self.assertAlmostEqual(p["1465"]["county"]["income"] / 1e9, 28.13, places=2)

    def test_powiaty_sum_to_the_file_total(self):
        n = self.out["national"]
        ref = n["all_rows_by_unit_type"]
        file_total = sum(ref[k]["income"] for k in ("gmina", "city", "powiat"))
        per_powiat = sum(
            (b["income"] or 0) for v in self.out["powiaty"].values() for b in (v["county"], v["gminas"]) if b
        )
        self.assertAlmostEqual(per_powiat, file_total, delta=1)
        self.assertAlmostEqual(n["included"]["income"], file_total, delta=1)


if __name__ == "__main__":
    unittest.main()
