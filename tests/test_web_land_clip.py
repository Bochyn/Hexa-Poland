import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { makeGrid } from "./web/js/hex.js";
import { drawStatic, landSides, LAND_INSIDE, LAND_RIM } from "./web/js/render/map.js";
import { shoreRegions } from "./web/js/render/art/water.js";
globalThis.Path2D = class { constructor() {} moveTo() {} lineTo() {} closePath() {} rect() {} addPath() {} };
const grid = makeGrid({ radius: 5, cols: 7, rows: 7 });
const n = grid.size;
const at = (r, c) => r * grid.cols + c;
const world = (edit = () => {}) => {
  const w = {
    grid,
    raw: { owner: new Int16Array(n).fill(0), states: [], lakes: [], rivers: [], spits: [] },
    water: new Uint8Array(n), cover: new Uint8Array(n), relief: new Uint8Array(n),
    colors: new Array(n).fill("#ededed"), stateColor: [], cityByCell: new Map(), borderEdges: new Map(),
  };
  edit(w);
  return w;
};
const count = (side, kind) => side.reduce((s, v) => s + (v === kind ? 1 : 0), 0);
const plain = landSides(world());
const lake = landSides(world((w) => { w.water[at(3, 3)] = 3; }));
const abroad = landSides(world((w) => { w.raw.owner[at(3, 3)] = -2; }));
const w = world((x) => { x.water[at(1, 1)] = 1; x.raw.owner[at(5, 5)] = -2; });
const side = landSides(w);
const shore = shoreRegions(w).land;
const tiles = {};
const order = [];
const images = [];
const saved = [];
const clips = [];
const under = () => clips.join(" > ") || "none";
const ctx = new Proxy({
  canvas: { width: 400, height: 400 }, measureText: () => ({ width: 20 }), getTransform: () => ({ a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 }),
  save() { saved.push(clips.length); }, restore() { clips.length = saved.pop() ?? 0; },
  clip(path, rule) { clips.push(`${path === shore ? "shore" : "hexes"} ${rule ?? "nonzero"}`); },
  fill(path) {
    if (path !== undefined) return;
    tiles[under()] = (tiles[under()] || 0) + 1;
    order.push(under());
  },
  drawImage() { images.push(under()); },
}, { get: (t, k) => (k in t ? t[k] : () => {}), set: (t, k, v) => ((t[k] = v), true) });
w.reliefImage = { width: 2, height: 2 };
w._reliefShade = { width: 2, height: 2 };
w.raw.relief_image = { km_per_px: 40, x0: 0, y0: 0 };
const span = { x0: -20, y0: -20, x1: 200, y1: 200, s: 2, cssW: 440, cssH: 440, dpr: 1 };
drawStatic(ctx, span, w, { labels: false });
console.log(JSON.stringify({
  centre: [plain[at(3, 3)], plain[at(0, 0)], plain[at(3, 0)]],
  lake: [lake[at(3, 3)], lake[at(3, 2)], lake[at(3, 5)]],
  abroad: [abroad[at(3, 3)], abroad[at(3, 4)]],
  kinds: [0, LAND_INSIDE, LAND_RIM],
  inside: count(side, LAND_INSIDE), rim: count(side, LAND_RIM),
  tiles, images, insideFirst: order.lastIndexOf("none") < order.indexOf("shore evenodd"),
}));
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class LandClipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.r = json.loads(out.stdout)

    def test_a_land_cell_is_rim_when_it_touches_water_another_country_or_the_grid_edge(self):
        none, inside, rim = self.r["kinds"]
        self.assertEqual(self.r["centre"], [inside, rim, rim])
        self.assertEqual(self.r["lake"], [none, rim, inside])
        self.assertEqual(self.r["abroad"], [none, rim])

    def test_only_rim_tiles_are_filled_under_the_shore_clip(self):
        tiles = self.r["tiles"]
        self.assertGreater(self.r["inside"], 3)
        self.assertGreater(self.r["rim"], 3)
        self.assertEqual(tiles, {"none": self.r["inside"], "shore evenodd": self.r["rim"]})
        self.assertTrue(self.r["insideFirst"])

    def test_the_hill_shade_is_still_drawn_inside_both_clips(self):
        self.assertEqual(self.r["images"], ["shore evenodd > hexes nonzero"])


if __name__ == "__main__":
    unittest.main()
