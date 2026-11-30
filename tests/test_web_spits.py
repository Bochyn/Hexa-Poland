import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { readFileSync } from "node:fs";
import { spitPaths } from "./web/js/world.js";
import { makeGrid } from "./web/js/hex.js";
const world = JSON.parse(readFileSync("web/data/world.json", "utf8"));
const cities = JSON.parse(readFileSync("web/data/cities.json", "utf8"));
const grid = makeGrid(world.grid);
const paths = spitPaths(world);
const hel = cities.find((c) => c.name === "Hel" && c.tier === "town");
const out = {
  helCell: hel.cell,
  helPaths: paths.filter((p) => p.cell === hel.cell).map((p) => p.pts.length),
  spitCells: [...new Set(paths.map((p) => p.cell))],
  worldSpits: world.spits.map((s) => s.cell),
  W: grid.W,
  anchor: cities.filter((c) => c.cell != null && c.x != null)
    .map((c) => ({ name: c.name, d: Math.hypot(grid.cx(c.cell) - c.x, grid.cy(c.cell) - c.y), spit: c.placement === "spit" })),
  empty: [spitPaths({}).length, spitPaths({ spits: [{ cell: 1 }] }).length],
};
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebSpitsTests(unittest.TestCase):
    def run_node(self):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT],
                           cwd=ROOT, capture_output=True, text=True, check=True)
        return json.loads(r.stdout)

    def test_hel_is_drawn_from_rings(self):
        o = self.run_node()
        self.assertIn(o["helCell"], o["spitCells"])
        self.assertTrue(o["helPaths"], "Hel's cell has no ring")
        self.assertTrue(all(n >= 6 and n % 2 == 0 for n in o["helPaths"]))
        self.assertEqual(sorted(o["spitCells"]), sorted(set(o["worldSpits"])))
        self.assertEqual(o["empty"], [0, 0])

    def test_banner_within_one_hex_of_the_city(self):
        o = self.run_node()
        far = [(a["name"], round(a["d"], 1)) for a in o["anchor"] if a["d"] > o["W"]]
        self.assertEqual(far, [], "banner anchor farther than one hex from the city")


if __name__ == "__main__":
    unittest.main()
