import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.imgw import parse_bulletin, tally

FILE = INTERIM / "imgw_warnings.json"
FIPS = {"dolnośląskie": "02", "opolskie": "16", "mazowieckie": "14"}


def bulletin(title="Ostrzeżenie hydrologiczne Nr: 203", degree="3", phenomenon="wezbranie z przekroczeniem stanów alarmowych",
             issued="12.09.2024 - godz. 13:52", area="Opawa, Odra od Koźla do ujścia Nysy Kłodzkiej (część lewobrzeżna), Nysa Kłodzka",
             states="dolnośląskie, opolskie"):
    return (f"Data i godzina wydania: {issued}\n"
            "Nazwa biura prognoz hydrologicznych: Biuro Prognoz Hydrologicznych we Wrocławiu\n\n"
            f"{title}\nZjawisko: {phenomenon}\nStopień: {degree}\n\n"
            "Ważność: od godz. 14:00 dnia 12.09.2024 do godz. 11:00 dnia 16.09.2024\n"
            f"Obszar: {area}\n ({states})\n"
            "Przebieg: W związku z prognozowanymi opadami spodziewane są wzrosty stanów wody.\n"
            "Prawdopodobieństwo wystąpienia zjawiska: 80%\n")


class ParseTest(unittest.TestCase):
    def test_new_degree_3_warning_with_multiline_area(self):
        b = parse_bulletin(bulletin())
        self.assertEqual(b["kind"], "new")
        self.assertEqual(b["degree"], 3)
        self.assertEqual(b["year"], 2024)
        self.assertEqual(b["states"], ["dolnośląskie", "opolskie"])

    def test_change_and_cancellation_are_kinds_of_their_own(self):
        self.assertEqual(parse_bulletin(bulletin(title="Zmiana ostrzeżenia Nr: 203 z dnia 11.09.2024"))["kind"], "change")
        self.assertEqual(parse_bulletin(bulletin(title="Odwołanie ostrzeżenia Nr: 28 z dnia 10.01.2024"))["kind"], "cancel")

    def test_xml_bulletin_below_degree_3_is_skipped(self):
        xml = '<?xml version="1.0" encoding="utf-8"?>\n<warn-msg no="205" degree="1" type="ZOH">\n</warn-msg>'
        self.assertIsNone(parse_bulletin(xml))

    def test_xml_bulletin_of_degree_3_fails_loudly(self):
        with self.assertRaises(ValueError):
            parse_bulletin('<?xml version="1.0" encoding="utf-8"?>\n<warn-msg no="9" degree="3" type="ZOH">\n</warn-msg>')

    def test_area_without_voivodeship_list_fails(self):
        with self.assertRaises(ValueError):
            parse_bulletin("Data i godzina wydania: 12.09.2024 - godz. 13:52\n\nOstrzeżenie hydrologiczne Nr: 1\n"
                           "Zjawisko: wezbranie z przekroczeniem stanów alarmowych\nStopień: 3\n"
                           "Obszar: Odra od Koźla\nPrzebieg: x\n")


class TallyTest(unittest.TestCase):
    def test_counts_new_degree_3_once_per_voivodeship_and_zero_fills(self):
        out = tally([bulletin(), bulletin(), bulletin(title="Zmiana ostrzeżenia Nr: 203 z dnia 11.09.2024"),
                     bulletin(title="Odwołanie ostrzeżenia Nr: 203 z dnia 11.09.2024"),
                     bulletin(degree="2", phenomenon="wezbranie z przekroczeniem stanów ostrzegawczych"),
                     bulletin(issued="12.09.2023 - godz. 13:52")],
                    FIPS)
        self.assertEqual(out[2024]["02"]["alarm_rise"], 2)
        self.assertEqual(out[2024]["16"]["alarm_rise"], 2)
        self.assertEqual(out[2024]["14"]["alarm_rise"], 0)
        self.assertEqual(out[2025]["02"]["alarm_rise"], 0)

    def test_unknown_voivodeship_fails(self):
        with self.assertRaises(ValueError):
            tally([bulletin(states="nowhere")], FIPS)

    def test_unknown_phenomenon_at_degree_3_fails(self):
        with self.assertRaises(ValueError):
            tally([bulletin(phenomenon="nowe zjawisko")], FIPS)


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch imgw_warnings && pipeline process imgw_warnings")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.counts = json.loads(FILE.read_text())["data"]["counts"]

    def test_2024_flood_shows_in_lower_silesia_and_opole(self):
        self.assertGreater(self.counts["2024"]["02"]["alarm_rise"], 0)
        self.assertGreater(self.counts["2024"]["16"]["alarm_rise"], 0)

    def test_both_years_cover_all_16_voivodeships(self):
        for year in ("2024", "2025"):
            self.assertEqual(len(self.counts[year]), 16)
