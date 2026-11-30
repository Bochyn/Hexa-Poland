import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import infrastructure as infra
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import INTERIM, WEB_DATA

GRID = HexGrid(10.0, 12, 10)


class IdentityProj:
    def __call__(self, lon, lat):
        return lon, lat


def centre(cell):
    return GRID.center(*GRID.col_row(cell))


def row_line(row, x0=1.0, x1=190.0):
    y = centre(GRID.index(0, row))[1]
    return [(x0, y), (x1, y)]


class HexLineTest(unittest.TestCase):
    def test_walk_steps_are_neighbours_and_ends_are_kept(self):
        for a, b in [(0, GRID.size - 1), (13, 58), (5, 5), (40, 41), (GRID.index(11, 0), GRID.index(0, 9))]:
            path = infra.hex_walk(GRID, a, b)
            self.assertEqual((path[0], path[-1]), (a, b))
            self.assertEqual(len(path), infra.hex_distance(GRID, a, b) + 1)
            for u, v in zip(path, path[1:]):
                self.assertIn(v, GRID.neighbours(u))

    def test_line_along_row_boundary_does_not_zigzag(self):
        y = (centre(GRID.index(0, 2))[1] + centre(GRID.index(0, 3))[1]) / 2
        runs = infra.sample_cells(GRID, [(1.0, y), (180.0, y)])
        links = {l for run in runs for l in infra.links_of(GRID, run)}
        cells = {c for l in links for c in l}
        self.assertGreater(len(links), 5)
        self.assertLessEqual(len(links), len(cells) - 1)


class NamingTest(unittest.TestCase):
    def test_labels_of_plain_numbers(self):
        self.assertEqual(infra.route_label("A", "A4"), "A4")
        self.assertEqual(infra.route_label("S", "S7"), "S7")
        self.assertEqual(infra.route_label("S", "12"), "S12")
        self.assertEqual(infra.route_label("DK", "94"), "DK 94")
        self.assertEqual(infra.route_label("DK", "S5"), "S5")
        self.assertIsNone(infra.route_label("DK", "2088K"))
        self.assertIsNone(infra.route_label("A", "75"))
        self.assertIsNone(infra.route_label("DK", None))

    def test_e_number_picks_the_allowed_number_it_overlaps(self):
        self.assertEqual(infra.resolve_e("E28", {"22": 9, "7": 2, "37": 40}), 22)
        self.assertEqual(infra.resolve_e("E28", {}), 6)
        self.assertEqual(infra.resolve_e("E30", {"79": 30}), 2)
        self.assertIsNone(infra.resolve_e("E999", {}))

    def test_route_order(self):
        self.assertEqual(min(["A18", "A2", "A4"], key=infra.route_key), "A2")
        self.assertEqual(min(["DK 8", "DK 12"], key=infra.route_key), "DK 8")


class RoadsTest(unittest.TestCase):
    def build(self, features, owner=None):
        owner = owner if owner is not None else [0] * GRID.size
        return infra.build_roads(GRID, IdentityProj(), owner, features)

    def test_class_name_and_land_rules(self):
        owner = [0] * GRID.size
        foreign = GRID.index(9, 5)
        owner[foreign] = -2
        roads = self.build([
            {"class": "A", "number": "A4", "coords": row_line(5)},
            {"class": "DK", "number": "4", "coords": row_line(5, 1.0, 60.0) },
            {"class": "DK", "number": "9", "coords": row_line(7, 1.0, 100.0)},
        ], owner)
        pairs = [(a, b) for a, b, *_ in roads]
        self.assertEqual(len(pairs), len(set(pairs)))
        for a, b, cls, name in roads:
            self.assertLess(a, b)
            self.assertIn(b, GRID.neighbours(a))
            self.assertNotIn(foreign, (a, b))
        row5 = [r for r in roads if GRID.col_row(r[0])[1] == 5 and GRID.col_row(r[1])[1] == 5]
        self.assertTrue(row5 and all(r[2:] == [0, "A4"] for r in row5), "motorway wins on shared links")
        row7 = [r for r in roads if GRID.col_row(r[0])[1] == 7]
        self.assertTrue(row7 and all(r[2:] == [2, "DK 9"] for r in row7))

    def test_e_number_becomes_national_number_via_overlap(self):
        roads = self.build([
            {"class": "S", "number": "E77", "coords": row_line(2)},
            {"class": "DK", "number": "7", "coords": row_line(2)},
            {"class": "S", "number": "E28", "coords": row_line(4)},
            {"class": "DK", "number": "22", "coords": row_line(4)},
            {"class": "A", "number": "E30", "coords": row_line(6)},
        ])
        names = {GRID.col_row(r[0])[1]: r[3] for r in roads if r[2] != 2}
        self.assertEqual(names, {2: "S7", 4: "S22", 6: "A2"})


def write_world(web, owner=None):
    owner = owner if owner is not None else [0] * GRID.size
    (web / "world.json").write_text(json.dumps({
        "grid": GRID.to_dict(), "owner": owner,
        "counties": [{"geoid": "1465011", "name": "A", "powiat": "1465"}]}))


def good_doc():
    a = GRID.index(3, 3)
    b = GRID.neighbours(a)[0]
    x, y = centre(a)
    return {
        "version": 1, "vintage": {"roads": "v"}, "sources": ["pl_bdoo"],
        "road_classes": infra.ROAD_CLASSES, "rail_tiers": infra.RAIL_TIERS,
        "roads": [[min(a, b), max(a, b), 0, "A1"]], "rail": [[min(a, b), max(a, b), 1]],
        "ports": [{"id": "p", "name": "P", "tons": 5, "rank": 1, "x": x, "y": y, "cell": a, "county": "1465011", "city": "1465"}],
        "airports": [{"id": "EPWA", "hub": "L", "passengers": 10, "cargo_t": None, "x": x + 3, "y": y, "cell": a,
                      "county": None, "city": None}],
    }


class CheckTest(unittest.TestCase):
    def run_check(self, doc, owner=None):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            write_world(web, owner)
            if doc is not None:
                (web / "infrastructure.json").write_text(json.dumps(doc))
            return infra.check(web)

    def levels(self, lines):
        return {lv for lv, _ in lines}

    def test_missing_file_is_a_note(self):
        self.assertEqual(self.levels(self.run_check(None)), {"NOTE"})

    def test_good_file_passes(self):
        lines = self.run_check(good_doc())
        self.assertNotIn("FAIL", self.levels(lines), lines)

    def test_violations_fail(self):
        def non_neighbour(d):
            d["roads"][0][1] = d["roads"][0][0] + 5

        def dup(d):
            d["rail"].append(list(d["rail"][0]))

        def water_site(d):
            d["ports"][0]["cell"] = 0

        def bad_city(d):
            d["airports"][0]["city"] = "99999"

        def zero_cargo(d):
            d["airports"][0]["cargo_t"] = 0

        def missing_key(d):
            del d["airports"]

        owner = [0] * GRID.size
        owner[0] = -1
        for change in (non_neighbour, dup, water_site, bad_city, zero_cargo, missing_key):
            doc = good_doc()
            change(doc)
            with self.subTest(change.__name__):
                self.assertIn("FAIL", self.levels(self.run_check(doc, owner)))


INFRA = WEB_DATA / "infrastructure.json"
WORLD = WEB_DATA / "world.json"
TOWNS = INTERIM / "pl_towns.json"


@unittest.skipUnless(INFRA.exists() and WORLD.exists() and TOWNS.exists(), "infrastructure.json, world.json or pl_towns missing")
class BuiltFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(INFRA.read_text())
        world = json.loads(WORLD.read_text())
        cls.grid = HexGrid(**world["grid"])
        from pipeline.core.country import PROJECTION
        towns = json.loads(TOWNS.read_text())["data"]["towns"]
        cls.cell = {}
        for t in towns:
            if t["name"] in {"Gdańsk", "Łódź", "Poznań", "Warszawa", "Wrocław", "Kraków"} and t["name"] not in cls.cell:
                cls.cell[t["name"]] = cls.grid.cell_at(*PROJECTION(t["lon"], t["lat"]))

    def near(self, city, route):
        c = self.cell[city]
        return any(r[3] == route and min(infra.hex_distance(self.grid, c, r[0]), infra.hex_distance(self.grid, c, r[1])) <= 2
                   for r in self.doc["roads"])

    def test_motorways_reach_their_cities(self):
        for city, route in [("Gdańsk", "A1"), ("Łódź", "A1"), ("Poznań", "A2"), ("Warszawa", "A2"),
                            ("Wrocław", "A4"), ("Kraków", "A4")]:
            with self.subTest(city=city, route=route):
                self.assertTrue(self.near(city, route))

    def test_no_e_numbers_left_in_names(self):
        self.assertFalse([r for r in self.doc["roads"] if r[3] and r[3].startswith("E")])

    def test_ports_and_airports(self):
        self.assertEqual(len(self.doc["ports"]), 7)
        self.assertEqual(len(self.doc["airports"]), 15)
        chopin = next(a for a in self.doc["airports"] if a["id"] == "EPWA")
        c = self.cell["Warszawa"]
        self.assertIn(chopin["cell"], {c, *self.grid.neighbours(c)})
        self.assertEqual(chopin["hub"], "L")
        self.assertEqual(self.doc["airports"][0]["id"], "EPWA")
        self.assertEqual([p["rank"] for p in self.doc["ports"]], list(range(1, 8)))
        self.assertTrue(all(len(a["city"]) == 4 for a in self.doc["airports"] + self.doc["ports"] if a["city"]))
        self.assertTrue(all("cbsa" not in a for a in self.doc["airports"] + self.doc["ports"]))
        self.assertEqual(chopin["city_name"], "Warszawa")

    def test_pairs_are_neighbours_and_unique(self):
        for key in ("roads", "rail"):
            pairs = [(l[0], l[1]) for l in self.doc[key]]
            self.assertEqual(len(pairs), len(set(pairs)))
            self.assertTrue(all(a < b and b in self.grid.neighbours(a) for a, b in pairs))

    def test_polish_texts_present(self):
        d = self.doc
        self.assertEqual(set(d["rules_pl"]), set(d["rules"]))
        self.assertTrue(all(v.strip() for v in d["rules_pl"].values()))
        for group in ("road_classes", "rail_tiers"):
            self.assertTrue(all(row["name_pl"].strip() for row in d[group]), group)
        self.assertEqual(set(d["hubs_pl"]), set(d["hubs"]))
        self.assertTrue(all(v.strip() for v in d["hubs_pl"].values()))

    def test_size(self):
        self.assertLess(INFRA.stat().st_size, 300_000)


if __name__ == "__main__":
    unittest.main()
