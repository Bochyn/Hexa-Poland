import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { footprintSpill } from "./web/js/render/art/city.js";
import { makeGrid } from "./web/js/hex.js";
import { readFileSync } from "node:fs";
const w = JSON.parse(readFileSync("web/data/world.json", "utf8"));
const cities = JSON.parse(readFileSync("web/data/cities.json", "utf8"));
const grid = makeGrid(w.grid);
const uf = w.pct.urban_fabric;
const held = new Map();
for (const c of cities) if (!held.has(c.cell) || c.population > held.get(c.cell).population) held.set(c.cell, c);
const blocked = (j) => !!w.water[j] || held.has(j) || w.owner[j] < 0;
const spill = footprintSpill([...held.values()], uf, blocked);
const out = {};
out.warsawOwn = held.get(4667) && held.get(4667).name;
out.warsaw = [...spill].filter(([, s]) => s.of.id === "1465").map(([j]) => j);
out.noFabric = [...spill.keys()].filter((j) => !(uf[j] > 0)).length;
out.onCities = [...spill.keys()].filter((j) => held.has(j)).length;
const gzm = ["2469", "2475", "2463", "2466", "2478", "2472", "2474", "2470", "2468"].map((id) => cities.find((c) => c.id === id));
const belt = new Set(gzm.filter(Boolean).map((c) => c.cell).concat([...spill].filter(([, s]) => gzm.some((c) => c.id === s.of.id)).map(([j]) => j)));
const start = cities.find((c) => c.id === "2469").cell;
const seen = new Set([start]), q = [start];
while (q.length) { const i = q.pop(); for (let d = 0; d < 6; d++) { const j = grid.neighbour(i, d); if (belt.has(j) && !seen.has(j)) { seen.add(j); q.push(j); } } }
out.beltSize = belt.size; out.beltConnected = seen.size;
out.names = gzm.filter(Boolean).map((c) => c.name);
const fake = footprintSpill([{ id: "x", population: 5e5, cell: 1, footprint: [1, 2, 3] }], [0, 50, 0, 40], () => false);
out.fake = [...fake.keys()];
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebFootprintTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.out = json.loads(r.stdout)

    def test_warsaw_spreads_over_its_footprint(self):
        self.assertEqual(self.out["warsawOwn"], "Warszawa")
        self.assertGreater(len(self.out["warsaw"]), 1)

    def test_no_urban_art_without_urban_fabric_or_on_city_hexes(self):
        self.assertEqual(self.out["noFabric"], 0)
        self.assertEqual(self.out["onCities"], 0)
        self.assertNotIn(2, self.out["fake"])
        self.assertEqual(self.out["fake"], [3])

    def test_upper_silesia_is_one_belt(self):
        self.assertGreater(self.out["beltSize"], 3)
        self.assertEqual(self.out["beltConnected"], self.out["beltSize"])


if __name__ == "__main__":
    unittest.main()
