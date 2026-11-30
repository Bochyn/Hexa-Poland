import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import roads
from pipeline.build.trade import road_label
from pipeline.core.paths import RAW, WEB_DATA


def sec(nr, road, len_km, sdrr, hgv, name="x"):
    return {"nr": nr, "road": road, "name": name, "len_km": len_km, "sdrr": sdrr, "hgv": hgv}


class Identity(unittest.TestCase):
    KNOWN = {"S7", "S6", "A8"}

    def test_published_national_numbers(self):
        self.assertEqual(roads.identify("A", "A2", self.KNOWN), ("motorway", "A2", "A2"))
        self.assertEqual(roads.identify("S", "S7", self.KNOWN), ("expressway", "S7", "S7"))
        self.assertEqual(roads.identify("DK", "7", self.KNOWN), ("national", "DK 7", "7"))

    def test_class_follows_the_number(self):
        self.assertEqual(roads.identify("DK", "S8", self.KNOWN), ("expressway", "S8", "S8"))

    def test_bare_number_on_fast_road_needs_a_published_one(self):
        self.assertEqual(roads.identify("S", "7", self.KNOWN), ("expressway", "S7", "S7"))
        self.assertIsNone(roads.identify("S", "434", self.KNOWN))
        self.assertIsNone(roads.identify("A", "75", self.KNOWN))

    def test_european_number_alone_uses_overlap(self):
        self.assertEqual(roads.identify("S", "E28", self.KNOWN, {"7": 5, "6": 1}), ("expressway", "S7", "S7"))
        self.assertEqual(roads.identify("DK", "E28", self.KNOWN, {}), ("national", "DK 6", "6"))
        self.assertIsNone(roads.identify("DK", "E999", self.KNOWN, {}))

    def test_voivodeship_numbers(self):
        self.assertEqual(roads.identify("DW", "627", set()), ("regional", "DW 627", "627"))
        self.assertIsNone(roads.identify("DW", "520012W", set()))
        self.assertIsNone(roads.identify("DW", None, set()))
        self.assertEqual(roads.road_id("DW 627"), "DW627")


class Traffic(unittest.TestCase):
    def test_length_weighted_means_and_peak(self):
        t = roads.traffic_of([sec("1", "A2", 10, 1000, 100, "a"), sec("2", "A2b", 30, 2000, 300, "b")])
        self.assertEqual(t["sdrr"], 1750)
        self.assertEqual(t["hgv"], 250)
        self.assertEqual((t["sdrr_peak"], t["peak_section"]), (2000, {"id": "2", "name": "b"}))
        self.assertEqual((t["sections"], t["measured_km"]), (2, 40.0))

    def test_missing_heavy_count_is_left_out_not_zero(self):
        t = roads.traffic_of([sec("1", "A2", 10, 1000, None), sec("2", "A2", 10, 2000, 400)])
        self.assertEqual((t["sdrr"], t["hgv"]), (1500, 400))
        self.assertIsNone(roads.traffic_of([sec("1", "A2", 10, 1000, None)])["hgv"])

    def test_no_sections_is_null(self):
        self.assertIsNone(roads.traffic_of([]))

    def test_grouping_like_trade(self):
        g = roads.group_sections([sec("1", "A1a", 1, 1, 1), sec("2", "A1b\nA1a", 1, 1, 1), sec("3", "94g", 1, 1, 1)])
        self.assertEqual({k: len(v) for k, v in g.items()}, {"A1": 2, "DK 94": 1})
        self.assertEqual(road_label("S8b"), "S8")

    def test_section_naming_several_roads_counts_for_each(self):
        g = roads.group_sections([sec("1", "S6\nA1", 1, 1, 1), sec("2", "A8e/S5f", 1, 1, 1), sec("3", "35/S8e", 1, 1, 1),
                                  sec("4", "A1b\nA1a", 1, 1, 1)])
        self.assertEqual({k: [s["nr"] for s in v] for k, v in g.items()},
                         {"S6": ["1"], "A1": ["1", "4"], "A8": ["2"], "S5": ["2"], "DK 35": ["3"], "S8": ["3"]})


class Geometry(unittest.TestCase):
    LINE = [(0.0, 0.0), (5.0, 0.2), (10.0, 0.0), (10.0, 10.0)]

    def test_levels_below_the_road_are_null(self):
        g = roads.level_geom([self.LINE], 1)
        self.assertIsNone(g[0])
        self.assertIsNotNone(g[1])
        self.assertIsNotNone(g[2])
        self.assertEqual([x is None for x in roads.level_geom([self.LINE], 2)], [True, True, False])

    def test_coarse_level_drops_what_the_tolerance_allows(self):
        g = roads.level_geom([self.LINE], 0)
        self.assertEqual(g[0], [[0.0, 0.0, 10.0, 0.0, 10.0, 10.0]])
        self.assertEqual(len(g[2][0]), 8)

    def test_flat_two_decimals_and_degenerate_lines_dropped(self):
        g = roads.level_geom([[(0.001, 0.0), (1.234, 5.678)], [(3.0, 3.0), (3.001, 3.001)]], 0)
        self.assertEqual(g[2], [[0.0, 0.0, 1.23, 5.68]])


class Powiaty(unittest.TestCase):
    def test_first_appearance_order_unique(self):
        at = lambda x, y: "B" if x < 3 else "A" if x < 6 else None if x < 8 else "B"
        got = roads.powiaty_along([[(0.0, 0.0), (10.0, 0.0)]], at)
        self.assertEqual(got, ["B", "A"])

    def test_second_line_adds_new_ones(self):
        at = lambda x, y: "C" if y > 0 else "B"
        self.assertEqual(roads.powiaty_along([[(0.0, 0.0), (2.0, 0.0)], [(0.0, 1.0), (2.0, 1.0)]], at), ["B", "C"])


class Rail(unittest.TestCase):
    def seg(self, m, tracks, el):
        return {"length_m": m, "tracks": tracks, "electrified": el}

    def test_main_by_length_share(self):
        self.assertEqual(roads.rail_tier([self.seg(6000, 2, True), self.seg(4000, 1, False)]), ("main", 2, True))
        self.assertEqual(roads.rail_tier([self.seg(4000, 2, True), self.seg(6000, 1, True)]), ("secondary", 2, True))
        self.assertEqual(roads.rail_tier([self.seg(1000, None, False)]), ("secondary", None, False))


class Check(unittest.TestCase):
    def web(self, doc, name="roads.json"):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        web = Path(d.name)
        (web / "world.json").write_text(json.dumps({"width": 100, "height": 100}))
        (web / "cities.json").write_text(json.dumps([{"id": "1465", "tier": "city"}]))
        (web / name).write_text(json.dumps(doc))
        return web

    def doc(self):
        return {"version": 1, "vintage": {"a": "x"}, "vintage_pl": {"a": "y"}, "year": 2025, "sources": [], "rule": "a", "rule_pl": "b", "traffic_rule": "c",
                "traffic_rule_pl": "d", "powiat_rule": "e", "powiat_rule_pl": "f", "levels": roads.LEVELS,
                "classes": roads.CLASSES, "rail_tiers": roads.RAIL_TIERS, "rail": [],
                "roads": [{"id": "DK7", "class": "national", "number": "7", "label": "DK 7", "level": 1, "length_km": 5.0,
                           "powiaty": ["1465"], "traffic": None, "corridor": None,
                           "geom": [None, [[1.0, 1.0, 2.0, 2.0]], [[1.0, 1.0, 2.0, 2.0]]]}]}

    def levels(self, web):
        return [lv for lv, _ in roads.check(web)]

    def test_missing_files_are_notes(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(set(self.levels(Path(d))), {"NOTE"})

    def test_good_file_passes(self):
        lv = self.levels(self.web(self.doc()))
        self.assertIn("PASS", lv)
        self.assertNotIn("FAIL", lv)

    def test_geometry_below_level_fails(self):
        d = self.doc()
        d["roads"][0]["geom"][0] = [[1.0, 1.0, 2.0, 2.0]]
        self.assertIn("FAIL", self.levels(self.web(d)))

    def test_regional_traffic_fails(self):
        d = self.doc()
        r = d["roads"][0]
        r.update({"class": "regional", "level": 2, "geom": [None, None, [[1.0, 1.0, 2.0, 2.0]]],
                  "traffic": {"sdrr": 1, "hgv": 1, "sdrr_peak": 1, "peak_section": {"id": "1", "name": "x"},
                              "sections": 1, "measured_km": 1.0}})
        self.assertIn("FAIL", self.levels(self.web(d)))

    def test_outside_the_map_and_unknown_powiat_fail(self):
        d = self.doc()
        d["roads"][0]["geom"][2] = [[1.0, 1.0, 200.0, 2.0]]
        self.assertIn("FAIL", self.levels(self.web(d)))
        d = self.doc()
        d["roads"][0]["powiaty"] = ["9999"]
        self.assertIn("FAIL", self.levels(self.web(d)))

    def test_zero_length_and_missing_vintage_pl_fail(self):
        d = self.doc()
        d["roads"][0]["length_km"] = 0.0
        self.assertIn("FAIL", self.levels(self.web(d)))
        d = self.doc()
        del d["vintage_pl"]
        self.assertIn("FAIL", self.levels(self.web(d)))

    def test_missing_polish_text_fails(self):
        d = self.doc()
        d["rule_pl"] = ""
        self.assertIn("FAIL", self.levels(self.web(d)))


ROADS, REGIONAL = WEB_DATA / "roads.json", WEB_DATA / "roads_regional.json"
GPR = RAW / "gddkia_gpr"


@unittest.skipUnless(ROADS.exists() and REGIONAL.exists() and (GPR / "gpr2025_sdrr.xlsx").exists(), "roads files or the GPR workbook missing")
class BuiltFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roads = json.loads(ROADS.read_text())
        cls.regional = json.loads(REGIONAL.read_text())

    def test_a2_panel_numbers_equal_the_raw_workbook(self):
        from pipeline.core.xlsx import Book
        from pipeline.sources import gddkia_gpr

        book = Book(GPR / gddkia_gpr.XLSX)
        secs = {}
        for name in book.sheet_names():
            for s in gddkia_gpr.parse_sections(book.rows(name)):
                secs.setdefault(s["nr"], s)
        a2 = [s for s in secs.values() if "A2" in roads.road_labels(s["road"])]
        km = sum(s["len_km"] for s in a2)
        hs = [s for s in a2 if s["hgv"] is not None]
        peak = max(a2, key=lambda s: (s["sdrr"], s["nr"]))
        want = {"sdrr": int(round(sum(s["sdrr"] * s["len_km"] for s in a2) / km)),
                "hgv": int(round(sum(s["hgv"] * s["len_km"] for s in hs) / sum(s["len_km"] for s in hs))),
                "sdrr_peak": peak["sdrr"], "peak_section": {"id": peak["nr"], "name": peak["name"]},
                "sections": len(a2), "measured_km": round(km, 1)}
        got = next(r for r in self.roads["roads"] if r["id"] == "A2")["traffic"]
        self.assertEqual(got, want)

    def test_voivodeship_roads_and_rail_have_no_traffic(self):
        self.assertTrue(self.regional["roads"])
        self.assertTrue(self.roads["rail"])
        self.assertTrue(all(r["traffic"] is None for r in self.regional["roads"]))
        self.assertTrue(all(r["traffic"] is None for r in self.roads["rail"]))
        self.assertNotIn("rail", self.regional)

    def test_national_traffic_is_never_zero(self):
        for r in self.roads["roads"]:
            t = r["traffic"]
            if t:
                self.assertTrue(t["sdrr"] > 0 and (t["hgv"] is None or t["hgv"] > 0), r["id"])

    def test_levels_and_unnumbered_entries(self):
        for doc in (self.roads, self.regional):
            for r in doc["roads"]:
                self.assertEqual([g is None for g in r["geom"]], [k < r["level"] for k in range(3)], r["id"])
                if r["number"] is None:
                    self.assertTrue(r["id"].endswith("-unnumbered") and r["label"] is None and r["traffic"] is None)
        self.assertIn("regional-unnumbered", {r["id"] for r in self.regional["roads"]})


if __name__ == "__main__":
    unittest.main()
