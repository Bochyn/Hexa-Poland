import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { readFileSync } from "node:fs";
import { fieldPattern, fieldClass, farmSizesFor } from "./web/js/world.js";
import { makeGrid } from "./web/js/hex.js";
const rd = (n) => JSON.parse(readFileSync(`web/data/${n}.json`, "utf8"));
const world = rd("world"), counties = rd("counties"), cities = rd("cities");
const grid = makeGrid(world.grid);
const sizes = farmSizesFor(world, counties, grid);
const farm = (n) => { const c = cities.find((x) => x.name === n); return sizes[c.cell]; };
const has = (v) => (fieldPattern(v) || {});
const ladder = [0.5, 1, 2, 3, 4, 6, 8, 12, 16, 25, 40, 80, 400].map((v) => ({ v, p: has(v), cls: fieldClass(v) }));
console.log(JSON.stringify({
  ladder, none: [fieldPattern(null), fieldPattern(NaN), fieldPattern(undefined), fieldClass(null), fieldClass(NaN)],
  rz: farm("Rzeszów"), nt: farm("Nowy Targ"), kos: farm("Koszalin"), szcz: farm("Goleniów"), len: sizes.length, cells: world.owner.length,
  known: Array.from(sizes).filter((v) => !Number.isNaN(v)).length,
}));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebFieldsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT],
                           cwd=ROOT, capture_output=True, text=True, check=True)
        cls.out = json.loads(r.stdout)

    def test_pattern_is_monotonic_in_farm_size(self):
        lad = self.out["ladder"]
        for a, b in zip(lad, lad[1:]):
            self.assertLessEqual(a["p"]["stripWidth"], b["p"]["stripWidth"] + 1e-9, (a, b))
            self.assertGreaterEqual(a["p"]["count"], b["p"]["count"] - 1e-9, (a, b))
            self.assertLessEqual(a["cls"], b["cls"])

    def test_extremes(self):
        lad = self.out["ladder"]
        self.assertGreater(lad[0]["p"]["count"], 8)
        self.assertLess(lad[-1]["p"]["count"], 2.1)
        self.assertLess(lad[0]["p"]["stripWidth"], 1.2)

    def test_no_data_means_todays_pattern(self):
        p0, p1, p2, c0, c1 = self.out["none"]
        self.assertIsNone(p0)
        self.assertIsNone(p1)
        self.assertIsNone(p2)
        self.assertEqual((c0, c1), (-1, -1))

    def test_podkarpacie_has_more_strips_than_zachodniopomorskie(self):
        o = self.out
        self.assertIsNotNone(o["rz"])
        self.assertIsNotNone(o["kos"])
        self.assertLess(o["rz"], o["kos"])
        self.assertGreater(o["nt"], 0)
        self.assertLess(o["rz"], 8)

    def test_every_land_hex_of_the_files_is_covered_by_a_size(self):
        self.assertEqual(self.out["len"], self.out["cells"])
        self.assertGreater(self.out["known"], 4000)


if __name__ == "__main__":
    unittest.main()
