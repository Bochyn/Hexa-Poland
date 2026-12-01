import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { makeGrid, hexCellsPathData } from "./web/js/hex.js";
const built = [];
globalThis.Path2D = class {
  constructor(d) { this.d = d; this.ops = 0; built.push(this); }
  moveTo() { this.ops++; } lineTo() { this.ops++; } closePath() { this.ops++; } rect() { this.ops++; } addPath() { this.ops++; }
};
const { neighboursFor } = await import("./web/js/render/neighbours.js");
const grid = makeGrid({ radius: 2, cols: 4, rows: 3 });
const d = hexCellsPathData(grid, [0, 5], 1.5);
const round = (v) => Math.round(v * 1000) / 1000;
const FOREIGN = -2;
const owner = [FOREIGN, FOREIGN, 0, 0, FOREIGN, 0, 0, 0, FOREIGN, FOREIGN, 0, 0];
const water = [0, 0, 0, 0, 3, 0, 0, 3, 0, 1, 0, 0];
const ring = [0, 0, 10, 0, 10, 10, 0, 10];
const neighbours = {
  version: 1, window: { x0: 0, y0: 0, x1: 20, y1: 20 },
  countries: [{ id: "POL", rings: [ring], labels: [] }, { id: "DEU", rings: [ring], labels: [] }],
  lakes: [], borders: [], cell_country: owner.map((o) => (o >= 0 ? 0 : 1)),
};
const w = { grid, raw: { owner }, water, neighbours };
const N = neighboursFor(w);
const hexBuilds = built.filter((p) => typeof p.d === "string");
console.log(JSON.stringify({
  d,
  first: [round(grid.cx(0) + grid.corners[0][0] * 1.5), round(grid.cy(0) + grid.corners[0][1] * 1.5)],
  empty: hexCellsPathData(grid, [], 1),
  hexBuilds: hexBuilds.length,
  foreignIsString: typeof N.foreignHexes.d === "string",
  foreignSubpaths: (N.foreignHexes.d || "").split("M").length - 1,
  foreignExpected: owner.filter((o, i) => o === FOREIGN && !water[i]).length + water.filter((v, i) => v === 3 && !N.lakeCells.includes(i)).length,
}));
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class HexPathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.r = json.loads(out.stdout)

    def test_one_closed_subpath_per_cell(self):
        d = self.r["d"]
        self.assertEqual(d.count("M"), 2)
        self.assertEqual(d.count("L"), 10)
        self.assertEqual(d.count("Z"), 2)
        self.assertEqual(self.r["empty"], "")

    def test_first_corner_is_grown_and_rounded(self):
        x, y = self.r["first"]
        self.assertTrue(self.r["d"].startswith(f"M{x:g} {y:g}L"), self.r["d"][:40])

    def test_neighbour_fog_builds_its_hex_path_once_from_one_string(self):
        self.assertEqual(self.r["hexBuilds"], 1)
        self.assertTrue(self.r["foreignIsString"])
        self.assertEqual(self.r["foreignSubpaths"], self.r["foreignExpected"])
        self.assertGreater(self.r["foreignExpected"], 3)


if __name__ == "__main__":
    unittest.main()
