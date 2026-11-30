import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { pickNeighbourLabels, polishLakeCells, nameSize } from "./web/js/render/neighbours.js";
const s = 1, measure = (text, px) => text.length * px;
const toScreen = (x, y) => [x, y];
const screen = [0, 0, 1000, 800];
const base = { lang: "pl", s, toScreen, screen, taken: [], measure };
const pick = (countries, o = {}) => pickNeighbourLabels(countries, { ...base, ...o });
const de = (labels) => ({ id: "DEU", name: "Germany", name_pl: "Niemcy", labels });
const out = {};

out.offscreen = pick([de([[500, 30, 200], [500, 300, 200]])]);
out.banner = pick([de([[500, 300, 200], [700, 300, 200]])], { taken: [[450, 280, 560, 320]] });
out.narrow = pick([de([[500, 300, 20]])]);
out.snug = pick([de([[500, 300, 40]])]);
out.pl = pick([de([[500, 300, 200]])]);
out.en = pick([de([[500, 300, 200]])], { lang: "en" });
out.fallback = pick([{ id: "XXX", name: "Elbonia", labels: [[500, 300, 200]] }], { lang: "pl" });
out.skipped = pick([{ id: "POL", name: "Poland", name_pl: "Polska", labels: [[500, 300, 200]] }, de([])]);
out.second = pick([de([[500, 300, 200]]), { id: "CZE", name: "Czechia", name_pl: "Czechy", labels: [[510, 300, 200], [800, 300, 200]] }]);
out.dock = pick([de([[500, 760, 200]])]);
out.size = [nameSize(0.1), nameSize(1.6), nameSize(50)];

const countries = [{ id: "DEU" }, { id: "POL" }, { id: "CZE" }];
const water = [3, 3, 3, 1, 0, 3];
const cellCountry = [1, 0, 2, 1, 1, -1];
out.lakes = polishLakeCells(water, cellCountry, countries);
out.lakesNoPol = polishLakeCells(water, cellCountry, [{ id: "DEU" }]);
out.lakesGap = polishLakeCells(water, cellCountry, countries, (i) => (i === 0 ? [2, 0] : [4, 0]));
out.lakesBorder = polishLakeCells(water, cellCountry, countries, () => [4, 1]);
out.lakesInland = polishLakeCells(water, cellCountry, countries, () => [4, 0]);
console.log(JSON.stringify(out));
"""


class NeighbourLabelsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.d = json.loads(out.stdout)

    def test_offscreen_candidate_is_skipped_for_the_next(self):
        self.assertEqual([(l["x"], l["y"]) for l in self.d["offscreen"]], [(500, 300)])

    def test_candidate_under_a_banner_is_skipped(self):
        self.assertEqual([(l["x"], l["y"]) for l in self.d["banner"]], [(700, 300)])

    def test_name_too_wide_for_its_circle_is_dropped(self):
        self.assertEqual(self.d["narrow"], [])
        self.assertEqual(len(self.d["snug"]), 1)

    def test_polish_and_english_capitals(self):
        self.assertEqual(self.d["pl"][0]["text"], "NIEMCY")
        self.assertEqual(self.d["en"][0]["text"], "GERMANY")
        self.assertEqual(self.d["fallback"][0]["text"], "ELBONIA")

    def test_poland_and_countries_without_candidates_are_not_named(self):
        self.assertEqual(self.d["skipped"], [])

    def test_a_placed_name_blocks_the_next_one(self):
        self.assertEqual([(l["id"], l["x"]) for l in self.d["second"]], [("DEU", 500), ("CZE", 800)])

    def test_dock_margin_keeps_names_off_the_bottom(self):
        self.assertEqual(self.d["dock"], [])

    def test_size_rises_gently_between_15_and_22(self):
        self.assertEqual(self.d["size"][0], 15)
        self.assertGreater(self.d["size"][1], 17)
        self.assertEqual(self.d["size"][2], 22)


class PolishLakeCellsTest(unittest.TestCase):
    def test_only_water_3_cells_centred_in_poland(self):
        out = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        d = json.loads(out.stdout)
        self.assertEqual(d["lakes"], [0])
        self.assertEqual(d["lakesNoPol"], [])
        self.assertEqual(d["lakesGap"], [])
        self.assertEqual(d["lakesBorder"], [])
        self.assertEqual(d["lakesInland"], [0])


VALID_SCRIPT = """
import { neighboursValid } from "./web/js/render/neighbours.js";
const w = { grid: { size: 3 } };
const square = [0, 0, 1, 0, 1, 1, 0, 1];
const base = () => ({
  version: 1,
  window: { x0: 0, y0: 0, x1: 10, y1: 10 },
  countries: [{ id: "DEU", name: "Germany", rings: [square], labels: [[5, 5, 3]] }],
  lakes: [square],
  borders: [[0, 0, 1, 1]],
  cell_country: [0, -1, 0],
});
const cases = {
  valid: base(),
  oddRing: { ...base(), countries: [{ id: "DEU", rings: [[...square, 9]], labels: [] }] },
  twoNumberLabel: { ...base(), countries: [{ id: "DEU", rings: [square], labels: [[5, 5]] }] },
  cellLength: { ...base(), cell_country: [0, -1] },
  cellRange: { ...base(), cell_country: [0, 1, 0] },
  oddBorder: { ...base(), borders: [[0, 0, 1]] },
  nullInput: null,
};
const out = {};
for (const [k, v] of Object.entries(cases)) out[k] = neighboursValid(v, w);
console.log(JSON.stringify(out));
"""


class NeighboursValidTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(["node", "--input-type=module", "-e", VALID_SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.d = json.loads(out.stdout)

    def test_minimal_valid_object_passes(self):
        self.assertIs(self.d["valid"], True)

    def test_malformed_data_falls_back(self):
        for key in ("oddRing", "twoNumberLabel", "cellLength", "cellRange", "oddBorder", "nullInput"):
            with self.subTest(case=key):
                self.assertIs(self.d[key], False)


MINIMAP_SCRIPT = """
class FakePath2D {
  moveTo() {} lineTo() {} closePath() {} rect() {} addPath() {}
}
globalThis.Path2D = FakePath2D;
globalThis.window = { devicePixelRatio: 1 };
const fills = [];
const makeCtx = () => ({
  setTransform() {}, fillRect() {}, save() {}, scale() {}, restore() {}, drawImage() {}, strokeRect() {},
  fill(path) {
    if (!(path instanceof FakePath2D)) throw new TypeError("parameter 1 is not of type 'Path2D'");
    fills.push(path);
  },
});
const makeCanvas = () => ({ width: 0, height: 0, style: {}, addEventListener() {}, getContext: () => makeCtx() });
globalThis.document = { createElement: () => makeCanvas() };
const { Minimap } = await import("./web/js/ui/minimap.js");
const w = {
  raw: { width: 100, height: 100, owner: [-1, 0] },
  water: [0, 0],
  colors: ["#fff", "#eee"],
  grid: { size: 2, W: 10, H: 10, corners: [[1,0],[0,1],[-1,0],[0,-1],[1,0],[0,1]], cx: (i) => i * 10, cy: () => 10, neighbour: () => -1 },
  neighbours: {
    version: 1, window: { x0: 0, y0: 0, x1: 100, y1: 100 },
    countries: [
      { id: "DEU", name: "Germany", rings: [[0, 0, 10, 0, 10, 10, 0, 10]], labels: [[5, 5, 3]] },
      { id: "POL", name: "Poland", rings: [[10, 0, 20, 0, 20, 10, 10, 10]], labels: [] },
    ],
    lakes: [[2, 2, 4, 2, 4, 4, 2, 4]], borders: [[10, 0, 10, 10]], cell_country: [0, 1],
  },
};
const cam = { view: () => ({ x0: 0, y0: 0, x1: 100, y1: 100 }) };
const mm = new Minimap(makeCanvas(), w, cam, () => {});
mm.rebuild();
console.log(JSON.stringify({ fills: fills.length }));
"""


class MinimapNeighboursTest(unittest.TestCase):
    def test_minimap_rebuild_fills_real_path2d_instances(self):
        out = subprocess.run(["node", "--input-type=module", "-e", MINIMAP_SCRIPT], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        d = json.loads(out.stdout)
        self.assertGreaterEqual(d["fills"], 2)


if __name__ == "__main__":
    unittest.main()
