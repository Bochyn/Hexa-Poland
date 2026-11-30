import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources import radon


def inst(name, city="Kraków", start="1945-01-01", kind="Uczelnia publiczna", status="Działająca", street="ul. Warszawska", no="24"):
    return {"id": name, "institutionUuid": "u-" + name, "name": name, "city": city, "street": street, "bNumber": no,
            "postalCd": "31-155", "iKindName": kind, "status": status, "iStartDT": start, "uTypeName": "akademicka"}


class SafeNameTest(unittest.TestCase):
    def test_hostile_ids_cannot_leave_the_folder(self):
        for hostile in ("../../etc/passwd", "a/b", "..\\x", "/abs", "..", "id with space"):
            name = radon.safe_name(hostile)
            self.assertRegex(name, r"^[A-Za-z0-9._-]+$")
            self.assertNotIn("/", name)
            self.assertNotEqual(name, "..")
        self.assertEqual(radon.safe_name("3f2a-9b"), "3f2a-9b")


class SelectionTest(unittest.TestCase):
    def test_only_active_public_universities_are_candidates(self):
        self.assertTrue(radon.is_candidate(inst("Uniwersytet X")))
        self.assertFalse(radon.is_candidate(inst("Uniwersytet X", kind="Uczelnia niepubliczna")))
        self.assertFalse(radon.is_candidate(inst("Uniwersytet X", status="Zlikwidowana")))
        self.assertFalse(radon.is_candidate(inst("Instytut Y", kind="Instytucja naukowa")))

    def test_general_university_beats_technical_beats_subject_university_beats_specialised(self):
        rows = [inst("Uniwersytet Ekonomiczny w Katowicach", city="Katowice", start="1936-01-01"),
                inst("Uniwersytet Śląski w Katowicach", city="Katowice", start="1968-01-01"),
                inst("Akademia Muzyczna w Katowicach", city="Katowice", start="1929-01-01")]
        self.assertEqual(radon.best_by_city(rows)["Katowice"]["name"], "Uniwersytet Śląski w Katowicach")
        self.assertEqual(radon.best_by_city(rows[::2])["Katowice"]["name"], "Uniwersytet Ekonomiczny w Katowicach")
        tech = [inst("Politechnika Śląska", city="Gliwice"), inst("Uniwersytet Ekonomiczny", city="Gliwice", start="1900-01-01")]
        self.assertEqual(radon.best_by_city(tech)["Gliwice"]["name"], "Politechnika Śląska")

    def test_oldest_of_the_same_class_wins(self):
        rows = [inst("Akademia Muzyczna w Krakowie", start="1888-01-01"), inst("Politechnika Krakowska", start="1945-04-01"),
                inst("Uniwersytet Ekonomiczny w Krakowie", start="1925-01-01"), inst("Uniwersytet Jagielloński", start="1364-05-12"),
                inst("Akademia Górniczo-Hutnicza", start="1919-04-20")]
        best = radon.best_by_city(rows)
        self.assertEqual(best["Kraków"]["name"], "Uniwersytet Jagielloński")
        self.assertEqual(best["Kraków"]["candidates"], 5)
        rows.pop(3)
        self.assertEqual(radon.best_by_city(rows)["Kraków"]["name"], "Akademia Górniczo-Hutnicza")

    def test_a_city_with_only_a_conservatoire_still_gets_it(self):
        best = radon.best_by_city([inst("Akademia Muzyczna", city="Bydgoszcz")])
        self.assertEqual(best["Bydgoszcz"]["name"], "Akademia Muzyczna")


class GeocodeTest(unittest.TestCase):
    def test_queries_drop_the_street_prefix_first_and_keep_the_raw_street_second(self):
        q = radon.queries(inst("U", city="Poznań", street="ul. Wieniawskiego", no="1"))
        self.assertEqual(q, ["Poznań, Wieniawskiego 1", "Poznań, ul. Wieniawskiego 1"])
        self.assertEqual(radon.queries(inst("U", city="Poznań", street="al. Niepodległości", no="10"))[0], "Poznań, al. Niepodległości 10")
        self.assertEqual(len(radon.queries(inst("U", street="Plac Politechniki", no="1"))), 1)
        self.assertEqual(radon.queries(inst("U", street="ul. Świerkowa", no="20 B", city="Białystok"))[0], "Białystok, Świerkowa 20B")

    def test_nearby_numbers_start_with_the_first_of_a_range(self):
        self.assertEqual(radon.nearby(inst("U", city="Gdynia", street="ul. Morska", no="81-87"))[:3],
                         ["Gdynia, Morska 81", "Gdynia, Morska 82", "Gdynia, Morska 80"])
        self.assertEqual(radon.nearby(inst("U", street="ul. Gołębia", no="1"))[:2], ["Kraków, Gołębia 2", "Kraków, Gołębia 3"])
        self.assertEqual(radon.nearby(inst("U", no=None)), [])

    def test_reply_picks_the_most_accurate_hit_and_converts_puwg92(self):
        reply = {"results": {"1": {"x": "637692.74", "y": "487889.69", "accuracy": "0.86", "teryt": "146501"},
                             "2": {"x": "1.0", "y": "2.0", "accuracy": "0.5", "teryt": "x"}}}
        lon, lat, acc, teryt = radon.parse_reply(reply)
        self.assertAlmostEqual(lon, 21.01, delta=0.03)
        self.assertAlmostEqual(lat, 52.24, delta=0.03)
        self.assertEqual((acc, teryt), (0.86, "146501"))

    def test_empty_reply_is_none_not_zero(self):
        self.assertIsNone(radon.parse_reply({"results": None, "returned objects": 0}))


FILE = INTERIM / "radon.json"


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch radon && pipeline process radon")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(FILE.read_text())["data"]

    def test_krakow_university_is_geocoded_inside_krakow(self):
        u = self.d["universities"]["Kraków"]
        self.assertIn(u["name"], ("Uniwersytet Jagielloński w Krakowie", "Akademia Górniczo-Hutnicza im. Stanisława Staszica w Krakowie"))
        self.assertAlmostEqual(u["lon"], 19.93, delta=0.1)
        self.assertAlmostEqual(u["lat"], 50.06, delta=0.1)

    def test_every_geocoded_point_is_in_poland(self):
        for city, u in self.d["universities"].items():
            if u["lon"] is not None:
                self.assertTrue(14 < u["lon"] < 24.5 and 49 < u["lat"] < 55, city)
            else:
                self.assertIsNone(u["lat"], city)
