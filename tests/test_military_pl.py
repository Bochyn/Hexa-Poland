import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import military as M
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import INTERIM, WEB_DATA

GRID = HexGrid(10.0, 14, 10)


class EncampmentRuleTest(unittest.TestCase):
    def test_thresholds(self):
        tier = M.encampment_tier
        self.assertEqual(tier(210, 100_000, True), "garrison")
        self.assertIsNone(tier(190, 100_000, True))
        self.assertEqual(tier(320, 380_000, True), "garrison")
        self.assertIsNone(tier(299, 300_000, True))
        self.assertIsNone(tier(400, 600_000, True))
        self.assertEqual(tier(500, 100_000, True), "fortress")
        self.assertEqual(tier(499, 100_000, True), "garrison")

    def test_needs_a_site_and_a_count(self):
        self.assertIsNone(M.encampment_tier(900, 100_000, False))
        self.assertIsNone(M.encampment_tier(None, 100_000, True))
        self.assertIsNone(M.encampment_tier(900, None, True))


class PlacesTest(unittest.TestCase):
    TOWNS = [
        {"name": "Olsztyn", "lon": 20.5, "lat": 53.8, "population": 170000, "gmina": "2862011", "powiat": "2862"},
        {"name": "Olsztyn", "lon": 19.4, "lat": 50.7, "population": 7000, "gmina": "2406052", "powiat": "2404"},
        {"name": "Mińsk Mazowiecki", "lon": 21.57, "lat": 52.18, "population": 40000, "gmina": "1417011", "powiat": "1417"},
    ]
    GMINAS = [
        {"geoid": "1417022", "name": "Cewice", "powiat": "1417", "lon": 17.5, "lat": 54.4},
        {"geoid": "0001011", "name": "Janów", "powiat": "0001", "lon": 1.0, "lat": 1.0},
        {"geoid": "0002011", "name": "Janów", "powiat": "0002", "lon": 2.0, "lat": 2.0},
    ]

    def setUp(self):
        self.p = M.Places(self.TOWNS, self.GMINAS, {"Mińsk": "Mińsk Mazowiecki"})

    def test_most_populous_town_wins_a_shared_name(self):
        self.assertEqual(self.p.resolve("Olsztyn")["powiat"], "2862")

    def test_alias_then_town(self):
        r = self.p.resolve("Mińsk")
        self.assertEqual((r["place"], r["kind"]), ("Mińsk Mazowiecki", "town"))

    def test_gmina_centre_when_no_town(self):
        r = self.p.resolve("Cewice")
        self.assertEqual((r["kind"], r["county"], r["powiat"]), ("gmina", "1417022", "1417"))

    def test_ambiguous_gmina_and_unknown_names_do_not_resolve(self):
        self.assertIsNone(self.p.resolve("Janów"))
        self.assertIsNone(self.p.resolve("Nigdzie"))


class PointTest(unittest.TestCase):
    def test_known_point_takes_the_powiat_of_its_gmina_polygon(self):
        from pipeline.core.geo import Shape
        sq = lambda x: Shape([[(x, 0), (x + 1, 0), (x + 1, 1), (x, 1)]])
        shapes = [(sq(0), {"geoid": "1261011", "powiat": "1261"}), (sq(1), {"geoid": "1206162", "powiat": "1206"})]
        towns = [{"name": "Kraków", "lon": 0.5, "lat": 0.5, "population": 1, "gmina": "1261011", "powiat": "1261"}]
        p = M.Places(towns, [], {}, {"Balice": (1.5, 0.5)}, shapes)
        r = p.resolve("Balice")
        self.assertEqual((r["kind"], r["county"], r["powiat"]), ("point", "1206162", "1206"))
        self.assertIsNone(M.Places(towns, [], {}, {"Nigdzie": (9, 9)}, shapes).resolve("Nigdzie"))


class WotCountTest(unittest.TestCase):
    def test_wot_units_count_in_the_powiat_but_never_qualify_it(self):
        inst = [{"id": "w", "kind": "wot_unit", "city": "0001", "area_km2": None, "name": "w"}]
        city = [{"id": "0001", "tier": "city", "population": 1000}]
        out, camps = M.build_cities(inst, city, {"0001": 900})
        self.assertEqual((out["0001"]["installations"], out["0001"]["installation_count"], out["0001"]["tier"]), (["w"], 1, None))
        self.assertEqual(camps, [])


class RangeTest(unittest.TestCase):
    def test_names_by_position_one_per_polygon_within_range(self):
        polys = [{"id": "a", "lon": 15.77, "lat": 53.39}, {"id": "b", "lon": 18.0, "lat": 52.0}, {"id": "c", "lon": 15.51, "lat": 51.47}]
        refs = {"Drawsko": (15.81, 53.53), "Żagań": (15.32, 51.62), "Świętoszów": (15.5, 51.4), "Nigdzie": (22.0, 50.0)}
        got = M.name_ranges(polys, refs)
        self.assertEqual(got["a"][0], "Drawsko")
        self.assertEqual(got["c"][0], "Świętoszów")
        self.assertNotIn("b", got)
        self.assertEqual(len(got), 2)

    def test_cells_cover_hex_centres_inside_the_polygon(self):
        x, y = GRID.center(5, 4)
        sq = [(x - 6, y - 6), (x + 6, y - 6), (x + 6, y + 6), (x - 6, y + 6)]
        owner = [0] * GRID.size
        self.assertEqual(M.range_cells(GRID, owner, [sq]), [GRID.index(5, 4)])

    def test_hole_and_water_are_left_out(self):
        x, y = GRID.center(5, 4)
        outer = [(x - 6, y - 6), (x + 6, y - 6), (x + 6, y + 6), (x - 6, y + 6)]
        hole = [(x - 2, y - 2), (x + 2, y - 2), (x + 2, y + 2), (x - 2, y + 2)]
        owner = [0] * GRID.size
        self.assertEqual(M.range_cells(GRID, owner, [outer, hole]), [])
        owner[GRID.index(5, 4)] = -1
        self.assertEqual(M.range_cells(GRID, owner, [outer]), [])


class SlugTest(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(M.slug("Świnoujście"), "swinoujscie")
        self.assertEqual(M.slug("ORP „Generał Tadeusz Kościuszko”"), "orp-general-tadeusz-kosciuszko")
        self.assertEqual(M.slug("Bielsko-Biała"), "bielsko-biala")


class PolishTextsTest(unittest.TestCase):
    def test_every_text_has_a_polish_wording(self):
        self.assertEqual([k for k, v in M.TEXTS.items() if not (v.get("pl") or "").strip()], [])


class CheckTest(unittest.TestCase):
    def test_missing_file_is_a_note(self):
        with tempfile.TemporaryDirectory() as d:
            out = M.check(Path(d))
        self.assertEqual([l for l, _ in out], ["NOTE"])


FILE = WEB_DATA / "military.json"
NEEDS = all((INTERIM / f"{n}.json").exists() for n in ("pl_mon_garrisons", "mon_dane", "pl_bdoo_kupw"))


@unittest.skipUnless(FILE.exists(), "run: pipeline build military --offline")
class BuiltFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(FILE.read_text())
        cls.world = json.loads((WEB_DATA / "world.json").read_text())
        cls.inst = cls.doc["installations"]

    def kind(self, k):
        return [i for i in self.inst if i["kind"] == k]

    def test_counts(self):
        self.assertEqual(len(self.kind("garrison")), 108)
        self.assertEqual(len(self.kind("airfield")), 18)
        self.assertEqual(len(self.kind("landing_site")), 17)
        self.assertGreaterEqual(len(self.kind("airfield")) + len(self.kind("landing_site")), 30)
        self.assertEqual(len(self.kind("wot_unit")), 85)
        self.assertEqual(len({i["id"] for i in self.inst}), len(self.inst))

    def test_balice_is_in_powiat_krakowski_and_wot_is_listed(self):
        by = {i["id"]: i for i in self.inst}
        for k in ("garrison-krakow-balice", "airfield-krakow-balice"):
            self.assertEqual((by[k]["city"], by[k]["county"]), ("1206", "1206162"))
        self.assertIn("garrison-krakow-balice", self.doc["cities"]["1206"]["installations"])
        wot = [i["id"] for i in self.kind("wot_unit")]
        self.assertTrue(any(w in c["installations"] for c in self.doc["cities"].values() for w in wot))

    def test_drawsko_is_the_largest_range(self):
        ranges = self.kind("range")
        top = max(ranges, key=lambda r: r["area_km2"])
        self.assertAlmostEqual(top["area_km2"], 348, delta=8)
        self.assertEqual(top["name"], "Drawsko")
        self.assertTrue(top["name_assigned"] and top["name_note"])
        self.assertTrue(all(r["area_km2"] >= 10 for r in ranges))
        self.assertTrue(all(r["cells"] for r in ranges))

    def test_troops_never_written(self):
        self.assertTrue(all(i["troops"] is None for i in self.inst))
        self.assertIsNone(self.doc["states"])
        self.assertIsNone(self.doc["national"])

    def test_zagan_qualifies(self):
        enc = {e["city"]: e for e in self.doc["encampments"]}
        self.assertIn("0810", enc)
        self.assertIn(enc["0810"]["tier"], ("garrison", "fortress"))
        self.assertEqual(self.doc["cities"]["0810"]["tier"], enc["0810"]["tier"])

    def test_every_cell_is_polish_land(self):
        owner = self.world["owner"]
        cells = [i["cell"] for i in self.inst] + [c for i in self.kind("range") for c in i["cells"]]
        self.assertTrue(all(isinstance(c, int) and owner[c] >= 0 for c in cells))

    def test_every_pl_field_is_non_empty(self):
        def pl_fields(d):
            for key, val in d.items():
                if key.endswith("_pl") and key not in ("rules_pl",) and isinstance(val, str):
                    yield key, val
        doc = self.doc
        for key, val in pl_fields(doc):
            self.assertTrue(val.strip(), key)
        for key in doc["rules"]:
            self.assertTrue(doc["rules_pl"][key].strip(), f"rules_pl.{key}")
        self.assertEqual(set(doc["rules_pl"]), set(doc["rules"]))
        for k in doc["kinds"] + doc["components"]:
            self.assertTrue(k["name_pl"].strip(), k["id"])
        for i in self.inst:
            if i["name_note"]:
                self.assertTrue(i["name_note_pl"].strip(), i["id"])
        self.assertTrue(doc["veterans"]["unit_label_pl"].strip())

    def test_size_and_check(self):
        self.assertLess(FILE.stat().st_size, 300_000)
        self.assertFalse([m for l, m in M.check(WEB_DATA) if l == "FAIL"])


if __name__ == "__main__":
    unittest.main()
