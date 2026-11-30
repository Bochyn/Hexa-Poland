import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.pl_gus_transport import airport_rows, seaports

FILE = INTERIM / "pl_gus_transport.json"


class ParseTest(unittest.TestCase):
    def test_airports_sum_domestic_and_foreign_and_stop_at_the_polish_aircraft_block(self):
        rows = [
            {"A": "Tablica 11"},
            {"A": "Total", "B": "2025", "C": "10", "D": "90"},
            {"A": "Warszawa", "C": "4", "D": "60"},
            {"A": "Warszawa Modlin", "C": "–", "D": "40"},
            {"A": "w\xa0tym SAMOLOTY POLSKIE"},
            {"A": "Warszawa", "C": "1", "D": "1"},
        ]
        got, total = airport_rows(rows)
        self.assertEqual(got, {"Warszawa": 64, "Warszawa-Modlin": 40})
        self.assertEqual(total, 100)

    def test_seaports_blocks_take_total_2025_in_tonnes(self):
        rows = [
            {"A": "OGÓŁEM \nTOTAL"},
            {"A": "Total", "B": "2025", "C": "300.5"},
            {"A": "GDAŃSK"},
            {"A": "Razem", "B": "2024", "C": "1"},
            {"A": "Total", "B": "2025", "C": "75385.878"},
            {"A": "Liquid bulk", "B": "2025", "C": "5"},
        ]
        self.assertEqual(seaports(rows), {"Ogółem": 300500, "Gdańsk": 75385878})


@unittest.skipUnless(FILE.exists(), "run: pipeline fetch pl_gus_transport && pipeline process pl_gus_transport")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(FILE.read_text())["data"]

    def test_15_airports_adding_up_to_the_published_total(self):
        a = self.d["airports"]
        self.assertEqual(len(a), 15)
        self.assertEqual(sum(x["passengers"] for x in a.values()), self.d["airports_total"]["passengers"])
        self.assertEqual(sum(x["cargo_t"] for x in a.values()), self.d["airports_total"]["cargo_t"])
        self.assertEqual(a["Radom" if "Radom" in a else "Warszawa-Radom"]["passengers"], 95_450)
        self.assertEqual(a["Zielona Góra"]["passengers"], 80_579)

    def test_seven_ports_over_100_kt(self):
        self.assertEqual(
            self.d["seaports_100kt"], ["Gdańsk", "Gdynia", "Świnoujście", "Szczecin", "Police", "Darłowo", "Kołobrzeg"]
        )
        self.assertEqual(self.d["seaports"]["Gdańsk"]["tons"], 75_385_878)


if __name__ == "__main__":
    unittest.main()
