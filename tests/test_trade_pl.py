import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import trade
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import INTERIM, WEB_DATA

GRID = HexGrid(10.0, 14, 10)


def centre(col, row):
    return GRID.center(col, row)


def row_line(row, c0, c1):
    y = centre(0, row)[1]
    return [[centre(c0, row)[0], y], [centre(c1, row)[0], y]]


def section(nr, row, c0, c1, hgv, road="A2"):
    return {"nr": nr, "road": road, "hgv": hgv, "lines": [row_line(row, c0, c1)]}


class IdentityProj:
    def __call__(self, lon, lat):
        return lon, lat


class TraceTest(unittest.TestCase):
    def test_edges_are_neighbours_and_lengths_add_up_to_the_line(self):
        edges = trade.trace_section(GRID, IdentityProj(), [row_line(3, 0, 8)])
        self.assertEqual(len(edges), 8)
        for (a, b), km in edges.items():
            self.assertIn(b, GRID.neighbours(a))
        total = sum(edges.values())
        self.assertAlmostEqual(total, 8 * GRID.center(1, 3)[0] - 8 * GRID.center(0, 3)[0], delta=0.5)

    def test_a_section_inside_one_cell_has_no_edges(self):
        x, y = centre(4, 4)
        self.assertEqual(trade.trace_section(GRID, IdentityProj(), [[[x, y], [x + 1.0, y]]]), {})


class RoadLabelTest(unittest.TestCase):
    def test_labels(self):
        self.assertEqual([trade.road_label(r) for r in ("A4", "S7", "94", "S19")], ["A4", "S7", "DK 94", "S19"])

    def test_motorway_sub_labels_group_by_base_number(self):
        self.assertEqual([trade.road_label(r) for r in ("A1a", "A1d", "S8b", "A1", "94g", "A1b\nA1a")],
                         ["A1", "A1", "S8", "A1", "DK 94", "A1"])


def secn(nr, row, c0, c1, hgv, road, len_km, name=None):
    s = section(nr, row, c0, c1, hgv, road)
    s.update({"len_km": len_km, "name": name or f"SEC {nr}"})
    return s


class GraphTest(unittest.TestCase):
    def test_busiest_section_wins_on_a_shared_edge(self):
        secs = [section("1", 3, 0, 4, 1000, "A2"), section("4", 3, 0, 2, 9000, "A1")]
        g = trade.build_graph(GRID, IdentityProj(), secs)
        e = g[(GRID.index(0, 3), GRID.index(1, 3))]
        self.assertEqual((e["hgv"], e["road"]), (9000, "A1"))

    def test_null_traffic_is_not_zero(self):
        g = trade.build_graph(GRID, IdentityProj(), [section("9", 3, 0, 2, None)])
        self.assertEqual(g, {})

    def test_links_are_the_measured_infrastructure_pairs_a_below_b(self):
        graph = trade.build_graph(GRID, IdentityProj(), [section("1", 3, 0, 4, 1500, "S8")])
        c = [GRID.index(i, 3) for i in range(5)]
        infra = {(c[0], c[1]), (c[1], c[2]), (c[3], c[4]), (c[0], GRID.index(0, 5))}
        self.assertEqual(trade.road_links(graph, infra), sorted([[c[0], c[1], 1500, "S8"], [c[1], c[2], 1500, "S8"],
                                                                 [c[3], c[4], 1500, "S8"]]))


class CorridorTest(unittest.TestCase):
    def test_a_gap_keeps_the_longest_continuous_piece(self):
        secs = [secn("1", 3, 0, 3, 5000, "A2", 30), secn("2", 3, 6, 10, 9000, "A2", 40, "BUSIEST"),
                secn("3", 3, 10, 13, 3000, "A2a", 30), secn("4", 1, 0, 13, 1000, "S8", 120)]
        a2 = {c["road"]: c for c in trade.corridors(GRID, IdentityProj(), secs)}["A2"]
        self.assertEqual(a2["length_km"], 70.0)
        self.assertEqual(a2["road_total_km"], 100.0)
        self.assertEqual(a2["value"], round((9000 * 40 + 3000 * 30) / 70))
        self.assertEqual(a2["work"], 9000 * 40 + 3000 * 30)
        self.assertEqual((a2["value_peak"], a2["peak_section"]), (9000, {"id": "2", "name": "BUSIEST"}))
        self.assertEqual(a2["sections"], 2)
        self.assertEqual(sorted(a2["path"]), sorted(GRID.index(c, 3) for c in range(6, 14)))

    def test_path_is_continuous(self):
        secs = [secn("1", 3, 0, 6, 100, "S7", 60), secn("2", 3, 6, 12, 200, "S7", 60)]
        (c,) = trade.corridors(GRID, IdentityProj(), secs)
        self.assertEqual(len(c["path"]), 13)
        for u, v in zip(c["path"], c["path"][1:]):
            self.assertIn(v, GRID.neighbours(u))

    def test_a_side_branch_is_not_in_the_chain(self):
        secs = [secn("1", 3, 0, 12, 100, "S5", 120)]
        branch = {"nr": "2", "road": "S5", "hgv": 100, "len_km": 20, "name": "B",
                  "lines": [[centre(6, 3), centre(6, 5)]]}
        (c,) = trade.corridors(GRID, IdentityProj(), secs + [branch])
        self.assertEqual(c["sections"], 1)
        self.assertEqual(len(c["path"]), 13)

    def test_null_traffic_sections_are_left_out(self):
        self.assertEqual(trade.corridors(GRID, IdentityProj(), [secn("1", 3, 0, 6, None, "A4", 60)]), [])


class RailTest(unittest.TestCase):
    def cell(self, a, b, v, flag=""):
        return {"load": a, "unload": b, "value": v, "flag": flag}

    def test_pairs_sum_both_directions_and_flag_partial_and_count_suppressed(self):
        cells = [self.cell("PL21", "PL22", 10), self.cell("PL22", "PL21", 5),
                 self.cell("PL21", "PL41", 7), self.cell("PL41", "PL21", None, "C"),
                 self.cell("PL22", "PL41", None, "C"), self.cell("PL41", "PL22", None),
                 self.cell("PL21", "PL21", 99), self.cell("PL21", "PLXX", 4)]
        flows, sup = trade.rail_flows(cells, ["PL21", "PL22", "PL41"])
        self.assertEqual(flows, [{"a": "PL21", "b": "PL22", "value": 15, "partial": False},
                                 {"a": "PL21", "b": "PL41", "value": 7, "partial": True}])
        self.assertEqual(sup["pairs"], 1)
        self.assertEqual(sup["cells_confidential"], 2)
        self.assertEqual(sup["cells_missing"], 1)


class CheckTest(unittest.TestCase):
    def test_missing_file_is_a_note(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(trade.check(Path(d))[0][0], "NOTE")


GPR = INTERIM / "gddkia_gpr.json"
OUT = WEB_DATA / "trade.json"


@unittest.skipUnless(GPR.exists(), "run: pipeline fetch gddkia_gpr && pipeline process gddkia_gpr")
class SectionDataTest(unittest.TestCase):
    def test_s2_opacz_section_has_18185_heavy_vehicles(self):
        secs = json.loads(GPR.read_text())["data"]["sections"]
        s2 = [s for s in secs if s["road"] == "S2" and "OPACZ" in s["name"].upper()]
        self.assertIn(18185, [s["hgv"] for s in s2])


@unittest.skipUnless(OUT.exists(), "run: pipeline build trade")
class BuiltFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(OUT.read_text())
        w = json.loads((WEB_DATA / "world.json").read_text())
        cls.grid = HexGrid(**w["grid"])

    def test_fifteen_corridors_by_work_each_at_least_100_km(self):
        cs = self.doc["corridors"]
        self.assertEqual(len(cs), 15)
        self.assertEqual([c["rank"] for c in cs], list(range(1, 16)))
        self.assertEqual([c["work"] for c in cs], sorted((c["work"] for c in cs), reverse=True))
        self.assertTrue(all(c["length_km"] >= 100 for c in cs))
        self.assertEqual(len({c["road"] for c in cs}), 15)

    def test_a1_a2_a4_are_in_the_top_five(self):
        self.assertTrue({"A1", "A2", "A4"} <= {c["road"] for c in self.doc["corridors"][:5]})

    def test_every_path_is_continuous(self):
        for c in self.doc["corridors"]:
            p = c["path"]
            self.assertEqual(len(set(p)), len(p), c["road"])
            for u, v in zip(p, p[1:]):
                self.assertIn(v, self.grid.neighbours(u), c["road"])

    def test_corridor_numbers_agree(self):
        for c in self.doc["corridors"]:
            self.assertGreaterEqual(c["value_peak"], c["value"])
            self.assertAlmostEqual(c["work"], c["value"] * c["length_km"], delta=c["work"] * 0.001 + c["length_km"])
            self.assertLessEqual(c["length_km"], c["road_total_km"])
            self.assertTrue(c["peak_section"]["id"] and c["peak_section"]["name"])

    def test_links_are_unique_ordered_neighbouring_pairs_on_infrastructure(self):
        infra = {tuple(sorted(r[:2])) for r in json.loads((WEB_DATA / "infrastructure.json").read_text())["roads"]}
        links = self.doc["links"]
        pairs = [(a, b) for a, b, *_ in links]
        self.assertGreater(len(links), 1000)
        self.assertEqual(len(set(pairs)), len(pairs))
        for a, b, hgv, road in links:
            self.assertLess(a, b)
            self.assertIn(b, self.grid.neighbours(a))
            self.assertIn((a, b), infra)
            self.assertGreater(hgv, 0)
            self.assertTrue(road)

    def test_size_and_texts(self):
        self.assertLess(OUT.stat().st_size, 300_000)
        for k in ("rule", "rule_pl", "path_note", "path_note_pl", "unit_label", "unit_label_pl", "links_note", "links_note_pl"):
            self.assertTrue(self.doc[k].strip(), k)
        self.assertEqual(self.doc["unit"], "heavy_vehicles_per_day")

    def test_legacy_routes_and_zones_are_gone(self):
        self.assertNotIn("routes", self.doc)
        self.assertNotIn("zones", self.doc)

    def test_rail_layer_states_its_confidential_cells(self):
        rail = self.doc["rail"]
        self.assertEqual(len(rail["regions"]), 17)
        self.assertGreater(rail["suppressed"], 0)
        self.assertEqual(len(rail["flows"]) + rail["suppressed"], 17 * 16 // 2)
        self.assertTrue(all(f["a"] < f["b"] for f in rail["flows"]))


def pl_gaps(node, path="$"):
    gaps = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k.endswith("_pl"):
                items = v.values() if isinstance(v, dict) else v if isinstance(v, list) else [v]
                if any(not isinstance(x, str) or not x.strip() for x in items):
                    gaps.append(f"{path}.{k}")
            else:
                gaps += pl_gaps(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            gaps += pl_gaps(v, f"{path}[{i}]")
    return gaps


@unittest.skipUnless((WEB_DATA / "trade.json").exists(), "run: pipeline build trade")
class PlFilledTest(unittest.TestCase):
    def test_every_pl_field_is_filled(self):
        self.assertEqual(pl_gaps(json.loads((WEB_DATA / "trade.json").read_text())), [])


if __name__ == "__main__":
    unittest.main()
