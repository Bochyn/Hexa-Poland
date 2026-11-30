import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SEA_SCRIPT = """
import { seaIslands } from "./web/js/world.js";
import { makeGrid } from "./web/js/hex.js";
const grid = makeGrid({ radius: 5, cols: 20, rows: 20 });
const owner = new Array(grid.size).fill(-1), water = new Array(grid.size).fill(1);
for (let i = 0; i < grid.size; i++) if (((i / 20) | 0) >= 15) { owner[i] = 3; water[i] = 0; }
const centre = 6 * 20 + 10;
let ring = [centre];
water[centre] = 0;
for (let d = 0; d < 3; d++) {
  const next = [];
  for (const c of ring) for (let k = 0; k < 6; k++) { const j = grid.neighbour(c, k); if (j >= 0 && water[j]) { water[j] = 0; next.push(j); } }
  ring = next;
}
for (let i = centre + 3 * 20; i < 15 * 20; i += 20) water[i] = 0;
const w = { grid, raw: { owner }, water };
const sea = [...seaIslands(w)];
console.log(JSON.stringify({ sea, centre }));
"""


class SeaIslandsTest(unittest.TestCase):
    def test_lone_hex_left_by_the_fringe_rule_reads_as_sea(self):
        out = subprocess.run(["node", "--input-type=module", "-e", SEA_SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        d = json.loads(out.stdout)
        self.assertNotIn("error", d, d.get("error"))
        self.assertIn(d["centre"], d["sea"])


if __name__ == "__main__":
    unittest.main()
