import unittest
from pathlib import Path

from pipeline.core.pdf_text import extract
from pipeline.sources.pl_mf_klasyfikacja import DIVISIONS_EN, FILE, REQUIRED, parse_divisions

RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "pl_mf_klasyfikacja" / FILE

FIXTURE = """KLASYFIKACJA ROZDZIAŁÓW
Dział 010 – Rolnictwo i łowiectwo
01001  Centrum Doradztwa Rolniczego
01002  Wojewódzkie ośrodki doradztwa rolniczego
Dział 400  – Wytwarzanie i zaopatrywanie w energię e lektryczną, gaz i wodę
40001  Dostarczanie ciepła
40002  Zakłady wytwarzające energię elektryczną
Dział 751  – Urzędy naczelnych organów władzy państwowej, kontr oli i ochrony
prawa oraz sądownictwa
75101  Urzędy  naczelnych  organów  władzy  państwowej,  kontroli  i ochrony
Dział 801 – Oświata i wychowanie
80101  Szkoły podstawowe
"""


class Divisions(unittest.TestCase):
    def test_codes_names_and_wrapped_lines(self):
        d = parse_divisions(FIXTURE.splitlines())
        self.assertEqual(list(d), ["010", "400", "751", "801"])
        self.assertEqual(d["801"], "Oświata i wychowanie")
        self.assertEqual(d["751"], "Urzędy naczelnych organów władzy państwowej, kontroli i ochrony prawa oraz sądownictwa")

    def test_split_word_is_rejoined_but_real_words_are_not(self):
        d = parse_divisions(FIXTURE.splitlines())
        self.assertEqual(d["400"], "Wytwarzanie i zaopatrywanie w energię elektryczną, gaz i wodę")

    def test_english_labels_cover_required(self):
        self.assertTrue(set(REQUIRED) <= set(DIVISIONS_EN))

    @unittest.skipUnless(RAW.exists(), "annex not downloaded")
    def test_real_annex(self):
        d = parse_divisions("\n".join(extract(str(RAW))).splitlines())
        self.assertGreaterEqual(len(d), 30)
        self.assertEqual(d["801"], "Oświata i wychowanie")
        self.assertEqual(d["600"], "Transport i łączność")
        self.assertEqual(set(d), set(DIVISIONS_EN))
        self.assertFalse([v for v in d.values() if "  " in v])


if __name__ == "__main__":
    unittest.main()
