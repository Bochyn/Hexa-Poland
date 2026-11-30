import json
import math
import shutil
import subprocess
import unittest
from pathlib import Path

from pipeline import check
from pipeline.build import cities as C
from pipeline.core.country import GRID, WOJ
from pipeline.core.paths import WEB_DATA

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    p = WEB_DATA / name
    if not p.exists():
        raise unittest.SkipTest(f"{name} not built")
    return json.loads(p.read_text())


def town(name, cell, pop, dx=0.0, dy=0.0):
    cx, cy = GRID.center(*GRID.col_row(cell))
    return {"name": name, "population": pop, "x_exact": cx + dx, "y_exact": cy + dy}


class PlacementRulesTest(unittest.TestCase):
    def setUp(self):
        self.mid = GRID.index(40, 40)
        self.owner = [-1] * GRID.size

    def land(self, *cells):
        for c in cells:
            self.owner[c] = 0

    def test_own_cell_and_spit(self):
        self.land(self.mid)
        spit = GRID.index(10, 10)
        a, b = C.place([town("A", self.mid, 9), town("B", spit, 5)], self.owner, {spit})
        self.assertEqual((a["cell"], a["placement"]), (self.mid, "own"))
        self.assertEqual((b["cell"], b["placement"]), (spit, "spit"))

    def test_sea_cell_not_in_spits_moves_to_nearest_land(self):
        self.land(self.mid)
        sea = GRID.neighbours(self.mid)[0]
        (t,) = C.place([town("Sea", sea, 5)], self.owner, set())
        self.assertEqual((t["cell"], t["placement"]), (self.mid, "nearest_land"))

    def test_bigger_town_keeps_the_cell_smaller_moves_to_a_free_neighbour(self):
        nb = GRID.neighbours(self.mid)
        self.land(self.mid, *nb)
        big, small = C.place([town("Big", self.mid, 9), town("Small", self.mid, 5)], self.owner, set())
        self.assertEqual(big["cell"], self.mid)
        self.assertEqual(small["placement"], "neighbour")
        self.assertIn(small["cell"], nb)
        cx, cy = GRID.center(*GRID.col_row(small["cell"]))
        self.assertLessEqual(math.hypot(cx - small["x_exact"], cy - small["y_exact"]), C.MAX_SHIFT_KM)
        self.assertNotIn("shared_cell", small)

    def test_no_free_neighbour_means_a_shared_cell(self):
        self.land(self.mid)
        big, small = C.place([town("Big", self.mid, 9), town("Small", self.mid, 5)], self.owner, set())
        self.assertEqual((small["cell"], small["placement"], small["shared_cell"]), (self.mid, "shared", True))
        self.assertNotIn("shared_cell", big)

    def test_neighbour_farther_than_the_limit_is_not_taken(self):
        nb = GRID.neighbours(self.mid)
        self.land(self.mid, nb[0])
        (mx, my), (nx, ny) = (GRID.center(*GRID.col_row(c)) for c in (self.mid, nb[0]))
        d = math.hypot(nx - mx, ny - my)
        far = town("Far", self.mid, 5, dx=-4.9 * (nx - mx) / d, dy=-4.9 * (ny - my) / d)
        cx, cy = GRID.center(*GRID.col_row(nb[0]))
        self.assertGreater(math.hypot(cx - far["x_exact"], cy - far["y_exact"]), C.MAX_SHIFT_KM)
        _, small = C.place([town("Big", self.mid, 9), far], self.owner, set())
        self.assertEqual(small["placement"], "shared")


class BootDataTest(unittest.TestCase):
    def test_cities(self):
        rows, world = load("cities.json"), load("world.json")
        spits = {s["cell"] for s in world["spits"]}
        cities = [c for c in rows if c["tier"] == "city"]
        self.assertEqual(len(cities), 380)
        self.assertEqual(len({c["id"] for c in rows}), len(rows))
        self.assertTrue(all(len(c["id"]) == (4 if c["tier"] == "city" else 7) for c in rows))
        self.assertEqual([c["name"] for c in rows if c["capital"]], ["Warszawa"])
        self.assertEqual(rows[0]["name"], "Warszawa")
        self.assertEqual(rows[0]["ranks"]["population"], 1)
        far = []
        for c in rows:
            cx, cy = GRID.center(*GRID.col_row(c["cell"]))
            if math.hypot(cx - c["x"], cy - c["y"]) > C.MAX_SHIFT_KM + 0.1:
                far.append(c["name"])
            self.assertTrue(world["owner"][c["cell"]] >= 0 or c["cell"] in spits, c["name"])
        self.assertEqual(far, [])
        hel = next(c for c in rows if c["name"] == "Hel")
        self.assertIn(hel["cell"], spits)
        self.assertLess(world["owner"][hel["cell"]], 0)
        shared = [c for c in rows if c.get("shared_cell")]
        self.assertTrue(all(c["placement"] == "shared" for c in shared))
        by_cell = {}
        for c in rows:
            by_cell.setdefault(c["cell"], []).append(c)
        self.assertTrue(all(len(v) == 1 or all(x.get("shared_cell") for x in v[1:]) for v in by_cell.values()))
        print(f"\ncities: {len(shared)} with shared_cell; placements "
              f"{ {p: sum(c['placement'] == p for c in rows) for p in ('own', 'spit', 'nearest_land', 'neighbour', 'shared')} }")

    def test_states(self):
        states = load("states.json")
        self.assertEqual([s["fips"] for s in states], [w["fips"] for w in WOJ])
        self.assertEqual([s["abbr"] for s in states], [w["abbr"] for w in WOJ])
        for s in states:
            self.assertTrue(s["name"] and s["label"] and all(s["label"][k] is not None for k in ("x", "y", "angle", "size")))
            self.assertTrue(s["population"] > 0 and s["gdp"] > 0 and s["yields"]["gold"] == s["gdp"])
            self.assertEqual(sorted(s["ranks"]), ["culture", "food", "gold", "production", "science"])
        nation = load("nation.json")["nation"]
        self.assertEqual(sum(s["population"] for s in states), nation["population"])
        self.assertEqual(sum(s["gdp"] for s in states), nation["gdp"])
        self.assertEqual(sorted(s["ranks"]["gold"] for s in states), list(range(1, 17)))
        self.assertTrue(all(s["energy"]["unit"] == "MW" for s in states))

    def test_nation_lenses_resources_sources(self):
        nation = load("nation.json")
        self.assertEqual(nation["nation"]["population"], 37_242_958)
        self.assertEqual([y["key"] for y in nation["yields"]], ["food", "production", "gold", "science", "culture"])
        self.assertIn("cell", nation["rules"])
        lenses = load("lenses.json")
        built = {l["id"] for l in lenses["lenses"]}
        self.assertTrue({"forest", "farmland", "developed", "density"} <= built)
        self.assertEqual(len(built) + len(lenses["deferred"]), 19)
        res = load("resources.json")
        self.assertTrue(res["types"] and res["items"])
        sources = load("sources.json")
        clc = next(s for s in sources if s["id"] == "pl_clc")
        self.assertTrue(clc["attribution_pl"].startswith("Projekt Corine Land Cover 2018 w Polsce"))
        self.assertTrue(all(s["license"] for s in sources) and all("attribution" in s for s in sources))
        self.assertTrue({"pl_prg", "pl_towns", "pl_clc"} <= {s["id"] for s in sources})
        self.assertTrue(all(s["files"] for s in sources))

    def test_check_passes(self):
        self.assertEqual(check.main(), 0)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class CityByCellTest(unittest.TestCase):
    def test_bigger_city_wins_and_shared_cell_gets_no_banner(self):
        script = """
        import { prepareWorld } from "./web/js/world.js";
        import { readFileSync } from "node:fs";
        const world = JSON.parse(readFileSync("web/data/world.json"));
        const cell = world.owner.findIndex((o) => o >= 0);
        const mk = (id, population, extra = {}) => ({ id, population, cell, ...extra });
        const cities = [mk("small", 5), mk("big", 9), mk("shared", 7, { shared_cell: true })];
        const w = prepareWorld(world, cities, {});
        console.log(JSON.stringify([w.cityByCell.get(cell).id, w.cityByCell.size]));
        """
        if not (WEB_DATA / "world.json").exists():
            self.skipTest("world.json not built")
        r = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(r.stdout), ["big", 1])


if __name__ == "__main__":
    unittest.main()
