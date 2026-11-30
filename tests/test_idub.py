import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.idub import UNIVERSITIES, parse_announcement, parse_reply, queries

PATH = INTERIM / "idub.json"


class HelpersTest(unittest.TestCase):
    def test_queries_try_the_address_then_numbers_next_to_it(self):
        self.assertEqual(queries("Kraków, Gołębia 24"),
                         ["Kraków, Gołębia 24", "Kraków, Gołębia 25", "Kraków, Gołębia 23", "Kraków, Gołębia 26", "Kraków, Gołębia 22"])
        self.assertEqual(queries("Gdańsk, Narutowicza 11/12")[0], "Gdańsk, Narutowicza 11/12")
        self.assertEqual(queries("Gdańsk, Narutowicza 11/12")[1], "Gdańsk, Narutowicza 12")

    def test_reply_without_results_is_none(self):
        self.assertIsNone(parse_reply({"results": None}))

    def test_announcement_gives_the_date_and_the_names_in_printed_order(self):
        html = ("<h1>Poznaliśmy laureatów</h1><a>Powrót</a><h2>Poznaliśmy laureatów</h2><p>05.11.2026</p>"
                "<p>Laureatami II edycji programu &bdquo;IDUB&rdquo; zostały:</p>"
                "<p>Akademia G&oacute;rniczo-Hutnicza im.&nbsp;Staszica w Krakowie</p>,<p>Politechnika Gdańska</p>.<h2>Wartość dofinansowania</h2>")
        self.assertEqual(parse_announcement(html), {"date": "2026-11-05", "names": [
            "Akademia Górniczo-Hutnicza im. Staszica w Krakowie", "Politechnika Gdańska"]})

    def test_announcement_without_the_list_is_an_error(self):
        with self.assertRaises(ValueError):
            parse_announcement("<p>nothing</p>")

    def test_table_has_ten_distinct_universities(self):
        self.assertEqual(len(UNIVERSITIES), 10)
        self.assertEqual(len({u[0] for u in UNIVERSITIES}), 10)
        self.assertEqual(len({u[1] for u in UNIVERSITIES}), 10)


@unittest.skipUnless(PATH.exists(), "idub interim not built")
class DataTest(unittest.TestCase):
    def test_every_university_has_a_position_in_poland(self):
        for u in json.loads(PATH.read_text())["data"]["universities"]:
            self.assertTrue(14 < u["lon"] < 25 and 49 < u["lat"] < 55, u["id"])

    def test_the_ten_names_come_from_the_ministry_announcement(self):
        data = json.loads(PATH.read_text())["data"]
        self.assertEqual(data["announced"], "2026-11-05")
        self.assertEqual({u["ministry_name"] for u in data["universities"]}, {u[1] for u in UNIVERSITIES})
        self.assertEqual(len(data["universities"]), 10)
