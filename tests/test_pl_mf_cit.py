import unittest

from pipeline.core.paths import RAW
from pipeline.sources import pl_mf_cit as S

ROWS = [
    {"A": "L.p.", "B": "Nazwa podatnika", "C": "Numer NIP", "_r": 5},
    {"D": "od", "E": "do", "_r": 6},
    {"A": "1", "B": "ACME SPÓŁKA AKCYJNA", "C": "5260000001", "D": "2025-01-01", "E": "2025-12-31",
     "F": "1000.5", "N": "10", "X": "0", "_r": 9},
    {"A": "2", "B": "BEZ PODATKU SP. Z O.O.", "C": "526-000-00-02", "D": "2025-01-01", "E": "2025-12-31", "F": "5", "_r": 10},
    {"A": "3", "B": "ZŁY NIP", "C": "123", "_r": 11},
]


class ParseTest(unittest.TestCase):
    def test_only_rows_with_name_and_ten_digit_nip(self):
        got = S.parse(ROWS)
        self.assertEqual([t["nip"] for t in got], ["5260000001", "5260000002"])

    def test_zero_is_kept_and_a_missing_cell_is_null(self):
        a, b = S.parse(ROWS)
        self.assertEqual(a["tax_due"], 0)
        self.assertEqual(a["revenue"], 1000.5)
        self.assertIsNone(b["tax_due"])
        self.assertIsNone(b["income"])


class PersonNameTest(unittest.TestCase):
    def test_partnership_with_a_surname_is_flagged(self):
        for n in ("JAROSŁAW DOWHAN SPÓŁKA KOMANDYTOWA", "TOYOTA DOBRYGOWSKI SPÓŁKA KOMANDYTOWA",
                  "KED KRASNODĘBSKI SP. K.", "KOWALSKI SPÓŁKA JAWNA", "A. NOWAK, B. LIS SPÓŁKA KOMANDYTOWO - AKCYJNA"):
            self.assertTrue(S.person_name(n), n)

    def test_company_partner_or_no_partnership_is_not(self):
        for n in ("LIDL SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ SPÓŁKA KOMANDYTOWA",
                  "FOO SP. Z O.O. SP.K.", "POLMAX SPÓŁKA AKCYJNA SPÓŁKA KOMANDYTOWO-AKCYJNA",
                  "VAN GRAAF GMBH SPÓŁKA KOMANDYTOWA", "ORLEN SPÓŁKA AKCYJNA", "TOYOTA MOTOR POLAND SP. Z O.O."):
            self.assertFalse(S.person_name(n), n)


@unittest.skipUnless((RAW / "pl_mf_cit" / S.FILES["taxpayers"][0]).exists(), "needs the cached MF files")
class DataTest(unittest.TestCase):
    def test_real_files(self):
        out = S.PlMfCit().process()
        self.assertGreater(out["counts"]["taxpayers"], 4000)
        self.assertGreater(out["counts"]["groups"], 100)
        self.assertTrue(all(len(t["nip"]) == 10 for t in out["taxpayers"] + out["groups"]))
        self.assertTrue(any(t["person_name"] for t in out["taxpayers"]))


if __name__ == "__main__":
    unittest.main()
