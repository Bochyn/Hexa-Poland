import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { readFileSync } from "node:fs";
import { prepareRegions, pickRegionLabels, regionFontPx, REGION_SPACING, REGION_STYLE, LABEL_SPACING, LABEL_FONT } from "./web/js/world.js";
import { makeGrid } from "./web/js/hex.js";
const rd = (n) => JSON.parse(readFileSync(`web/data/${n}.json`, "utf8"));
const world = rd("world"), regions = rd("regions"), cities = rd("cities");
const grid = makeGrid(world.grid);
const cands = prepareRegions(regions, grid);
const W = 1600, H = 1000;
const view = (cx, cy, s) => ({ s, x0: cx - W / s / 2, y0: cy - H / s / 2, x1: cx + W / s / 2, y1: cy + H / s / 2, cssW: W, cssH: H });
const sCountry = Math.min(W / world.width, H / world.height);
const overlap = (a, b) => a.box[0] < b.box[2] && b.box[0] < a.box[2] && a.box[1] < b.box[3] && b.box[1] < a.box[3];
const clash = (L) => L.some((a, i) => L.slice(i + 1).some((b) => overlap(a, b)));
const names = (L) => L.map((l) => l.name);
const country = pickRegionLabels(cands, view(world.width / 2, world.height / 2, sCountry));
const city = (n) => cities.find((c) => c.name === n && c.tier !== "town") || cities.find((c) => c.name === n);
const at = (n, s) => { const c = city(n); return view(grid.cx(c.cell), grid.cy(c.cell), s); };
const mazury = pickRegionLabels(cands, at("Giżycko", 4));
const podhale = pickRegionLabels(cands, at("Zakopane", 7));
const kaszuby = pickRegionLabels(cands, at("Kartuzy", 4));
const mid = pickRegionLabels(cands, view(world.width / 2, world.height / 2, sCountry * 2));
const avoid = [[0, 0, W, H / 2]];
const blocked = pickRegionLabels(cands, view(world.width / 2, world.height / 2, sCountry), { avoid });
console.log(JSON.stringify({
  type: { spacing: REGION_SPACING, style: REGION_STYLE, px: [regionFontPx(1, 0.1), regionFontPx(1, 100)], stateSpacing: LABEL_SPACING, stateFont: LABEL_FONT },
  nCands: cands.length, country: names(country), countryClash: clash(country), mid: mid.length, midClash: clash(mid),
  mazury: names(mazury), mazuryClash: clash(mazury), podhale: names(podhale), kaszuby: names(kaszuby),
  inside: country.every((l) => l.box[0] >= 0 && l.box[2] <= W && l.box[1] >= 0 && l.box[3] <= H),
  blockedOk: blocked.every((l) => l.box[1] >= H / 2 - 1), blockedN: blocked.length,
  none: [pickRegionLabels([], view(1, 1, 1)).length, pickRegionLabels(prepareRegions({}, grid), view(1, 1, 1)).length],
}));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebRegionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT],
                           cwd=ROOT, capture_output=True, text=True, check=True)
        cls.out = json.loads(r.stdout)

    def test_whole_country_has_a_handful_of_labels(self):
        n = len(self.out["country"])
        self.assertTrue(6 <= n <= 14, self.out["country"])
        self.assertFalse(self.out["countryClash"])
        self.assertTrue(self.out["inside"])

    def test_zooming_in_adds_labels(self):
        self.assertGreater(self.out["mid"], len(self.out["country"]))
        self.assertFalse(self.out["midClash"])

    def test_no_overlap_in_close_views(self):
        self.assertFalse(self.out["mazuryClash"])

    def test_mazury_kaszuby_and_podhale_show_up_over_their_area(self):
        self.assertIn("Kraina Wielkich Jezior Mazurskich", self.out["mazury"])
        self.assertIn("Pojezierze Kaszubskie", self.out["kaszuby"])
        self.assertTrue(any("Nowotarska" in n or "Podtatrza" in n for n in self.out["podhale"]), self.out["podhale"])

    def test_big_regions_are_named_on_the_country_view(self):
        names = " ".join(self.out["country"])
        self.assertTrue("Mazurskich" in names or "Kaszubskie" in names, names)

    def test_avoid_rectangles_are_kept_free(self):
        self.assertTrue(self.out["blockedOk"])
        self.assertGreater(self.out["blockedN"], 0)

    def test_captions_read_as_words_not_spaced_letters(self):
        t = self.out["type"]
        self.assertEqual(t["spacing"], 0.05)
        self.assertEqual((t["style"]["weight"], t["style"]["haloMin"]), (500, 3.2))
        self.assertEqual(t["px"], [13, 21])
        self.assertEqual(t["stateSpacing"], 0.22)
        self.assertTrue(t["stateFont"].startswith('"Crimson Pro"'))

    def test_nothing_without_data(self):
        self.assertEqual(self.out["none"], [0, 0])

    def test_regions_file_has_the_contracted_shape(self):
        d = json.loads((ROOT / "web/data/regions.json").read_text(encoding="utf-8"))
        self.assertGreater(sum(1 for r in d["regions"] if r["label"]), 50)
        self.assertTrue(all(isinstance(r["name"], str) and r["name"] for r in d["regions"]))


if __name__ == "__main__":
    unittest.main()
