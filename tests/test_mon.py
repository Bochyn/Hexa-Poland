import json
import unittest

from pipeline.core.paths import INTERIM, RAW
from pipeline.sources import mon as M

SAMPLE = """Dziennik Ustaw   –   3   –   Poz.  934
Lp.   Garnizon   Siedziba dowódcy
1   BARTOSZYCE   BARTOSZYCE   bartoszycki    
2   BIELSKO - BIAŁA   BIELSKO - BIAŁA  
bielski    
m. Bielsko - Biała    
 
Dziennik Ustaw   –   4   –   Poz.  934
 
3   CHOJNICE   NIEŻYCHOWICE   chojnicki    
4   KRAKÓW   KRAKÓW
bocheński    
47 Krowodrza  
018 Rząska) oraz 
5
DRAWSKO  
POMORSKIE  
OLESZNO  
drawski (część)  
6
NOWY DWÓR 
MAZOWIECKI  
NOWY DWÓR 
MAZOWIECKI  
nowodworski    
7
 
 
 
KOSZALIN  
białogardzki    
8   LIDZBARK WARMIŃSKI  
LIDZBARK  
WARMIŃSKI  
lidzbarski    
"""


class GarrisonParseTest(unittest.TestCase):
    def setUp(self):
        self.rows = M.parse_garrisons(SAMPLE.splitlines(), expect=8)

    def test_names_and_seats(self):
        by = {r["n"]: (r["name"], r["seat"]) for r in self.rows}
        self.assertEqual(by[1], ("Bartoszyce", "Bartoszyce"))
        self.assertEqual(by[2], ("Bielsko-Biała", "Bielsko-Biała"))
        self.assertEqual(by[3], ("Chojnice", "Nieżychowice"))

    def test_a_row_number_inside_the_powiat_text_is_not_a_row(self):
        self.assertEqual([r["n"] for r in self.rows], [1, 2, 3, 4, 5, 6, 7, 8])

    def test_wrapped_names_and_number_on_its_own_line(self):
        by = {r["n"]: (r["name"], r["seat"]) for r in self.rows}
        self.assertEqual(by[5], ("Drawsko Pomorskie", "Oleszno"))
        self.assertEqual(by[6], ("Nowy Dwór Mazowiecki", "Nowy Dwór Mazowiecki"))
        self.assertEqual(by[7], ("Koszalin", "Koszalin"))
        self.assertEqual(by[8], ("Lidzbark Warmiński", "Lidzbark Warmiński"))

    def test_wrong_count_fails(self):
        with self.assertRaises(ValueError):
            M.parse_garrisons(SAMPLE.splitlines(), expect=108)


class AirfieldTest(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(M.airfield_kind("lotnisko"), "airfield")
        self.assertEqual(M.airfield_kind("lądowisko"), "landing_site")
        with self.assertRaises(ValueError):
            M.airfield_kind("port")


class WotTest(unittest.TestCase):
    def test_unit_types(self):
        self.assertEqual(M.wot_unit("1 PODLASKA BRYGADA OBRONY TERYTORIALNEJ (DOWÓDZTWO)"), ("brigade", "1", "1 Podlaska Brygada Obrony Terytorialnej"))
        self.assertEqual(M.wot_unit("2 LUBELSKA BRYGADA OT (DOWÓDZTWO)")[2], "2 Lubelska Brygada Obrony Terytorialnej")
        self.assertEqual(M.wot_unit("15 Batalion Lekkiej Piechoty")[:2], ("battalion", "15"))
        self.assertEqual(M.wot_unit("203 Batalon Obrony Pogranicza")[2], "203 Batalion Obrony Pogranicza")
        self.assertIsNone(M.wot_unit("CENTRUM SZKOLENIA WOT (DOWÓDZTWO)"))
        self.assertIsNone(M.wot_unit("BATALION DOWODZENIA (DOWÓDZTWO)"))
        self.assertIsNone(M.wot_unit("kdow, kwsp, ksap"))


@unittest.skipUnless((INTERIM / "pl_mon_garrisons.json").exists(), "run: pipeline process pl_mon_garrisons")
class GarrisonDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((INTERIM / "pl_mon_garrisons.json").read_text())["data"]

    def test_108_garrisons_numbered_in_order(self):
        g = self.d["garrisons"]
        self.assertEqual([r["n"] for r in g], list(range(1, 109)))

    def test_known_seats(self):
        by = {r["name"]: r["seat"] for r in self.d["garrisons"]}
        self.assertEqual(by["Żagań"], "Żagań")
        self.assertEqual(by["Chojnice"], "Nieżychowice")
        self.assertEqual(by["Tarnów"], "Tarnów")
        self.assertEqual(by["Łódź"], "Łódź")


@unittest.skipUnless((INTERIM / "mon_dane.json").exists(), "run: pipeline process mon_dane")
class DaneDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((INTERIM / "mon_dane.json").read_text())["data"]

    def test_register_counts(self):
        kinds = [r["kind"] for r in self.d["airfields"]]
        self.assertEqual((kinds.count("airfield"), kinds.count("landing_site")), (18, 17))

    def test_wot_counts(self):
        units = [r["unit_type"] for r in self.d["wot"]]
        self.assertEqual(units.count("brigade"), 18)
        self.assertGreaterEqual(units.count("battalion"), 60)


if __name__ == "__main__":
    unittest.main()
