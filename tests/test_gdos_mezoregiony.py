import json
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources.gdos_mezoregiony import regions_of

PATH = INTERIM / "gdos_mezoregiony.json"


def feature(code, name, polys):
    return {"type": "Feature", "properties": {"mezo_k": code, "mezo_n": name, "opis": None},
            "geometry": {"type": "MultiPolygon", "coordinates": polys}}


SQUARE = [[[20.0, 50.0], [20.1, 50.0], [20.1, 50.1], [20.0, 50.1], [20.0, 50.0]]]
SPECK = [[[21.0, 51.0], [21.0001, 51.0], [21.0001, 51.0001], [21.0, 51.0001], [21.0, 51.0]]]


class ParseTest(unittest.TestCase):
    def test_id_and_name_are_taken_as_the_service_writes_them(self):
        out = regions_of([feature("318.52", " Równina Wołomińska ", [SQUARE])])
        self.assertEqual([(r["id"], r["name"]) for r in out], [("318.52", "Równina Wołomińska")])

    def test_rings_are_kept_closed_and_a_tiny_piece_is_dropped_unless_it_is_all_there_is(self):
        out = regions_of([feature("1.1", "A", [SQUARE, SPECK]), feature("1.2", "B", [SPECK])])
        self.assertEqual(len(out[0]["polygons"]), 1)
        ring = out[0]["polygons"][0][0]
        self.assertEqual(ring[0], ring[-1])
        self.assertEqual(len(out[1]["polygons"]), 1)

    def test_a_duplicate_code_is_an_error(self):
        with self.assertRaises(ValueError):
            regions_of([feature("1.1", "A", [SQUARE]), feature("1.1", "B", [SQUARE])])

    def test_regions_come_back_sorted_by_code(self):
        out = regions_of([feature("2.1", "B", [SQUARE]), feature("1.1", "A", [SQUARE])])
        self.assertEqual([r["id"] for r in out], ["1.1", "2.1"])


@unittest.skipUnless(PATH.exists(), "gdos_mezoregiony interim not built")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(PATH.read_text())["data"]

    def test_344_regions_with_unique_ids_and_names_and_outlines(self):
        regs = self.data["regions"]
        self.assertEqual(len(regs), 344)
        self.assertEqual(len({r["id"] for r in regs}), 344)
        self.assertEqual(len({r["name"] for r in regs}), 344)
        self.assertTrue(all(r["polygons"] for r in regs))

    def test_outlines_lie_in_poland(self):
        for r in self.data["regions"]:
            for poly in r["polygons"]:
                for lon, lat in poly[0]:
                    self.assertTrue(13.5 < lon < 25.0 and 48.9 < lat < 55.0, (r["id"], lon, lat))
