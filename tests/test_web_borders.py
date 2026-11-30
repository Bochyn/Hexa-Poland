import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { powiatEdges } from "./web/js/world.js";
import { makeGrid } from "./web/js/hex.js";
import { initBordersSwitch, parseBorders } from "./web/js/ui/borders.js";
import { createHashState } from "./web/js/app/api.js";
const grid = makeGrid({ radius: 10, cols: 4, rows: 2 });
const counties = { columns: ["geoid", "powiat"], rows: [["a1", "A"], ["a2", "A"], ["b1", "B"], ["b2", "B"]] };
const mk = (owner, county) => powiatEdges({ owner, county }, counties, grid);
const out = {};
out.seam = Array.from(mk([0, 0, 0, 0, 0, 0, 0, 0], [0, 0, 2, 2, 1, 1, 3, 3]));
out.samePowiat = mk([0, 0, 0, 0, 0, 0, 0, 0], [0, 1, 0, 1, 0, 1, 0, 1]).length;
out.otherState = mk([0, 0, 1, 0, 0, 0, 0, 0], [0, 0, 2, 2, 1, 1, 3, 3]).length;
out.noGmina = mk([0, 0, 0, 0, 0, 0, 0, 0], [0, 0, -1, 2, 1, 1, 3, 3]).length;
out.grid = { corners: grid.corners.map((c) => Array.from(c)), cx: [0, 1, 2, 3, 4, 5, 6, 7].map((i) => grid.cx(i)), cy: [0, 1, 2, 3, 4, 5, 6, 7].map((i) => grid.cy(i)) };
out.parse = [parseBorders("powiat"), parseBorders("x"), parseBorders(null)];

const calls = [];
globalThis.location = { hash: "#borders=powiat", pathname: "/", search: "" };
const go = (_, __, u) => { calls.push(u); globalThis.location.hash = u.includes("#") ? u.slice(u.indexOf("#")) : ""; };
globalThis.history = { replaceState: go, pushState: go };
globalThis.window = { addEventListener() {} };
const el = () => { const e = { children: [], style: {}, classList: { toggle() {} }, setAttribute() {}, addEventListener() {}, querySelector: () => e, querySelectorAll: () => [], insertBefore(c) { e.children.push(c); }, contains: () => false, focus() {}, parentNode: null }; return e; };
globalThis.document = { createElement: el, addEventListener() {}, activeElement: null, contains: () => true };
const hs = createHashState({ read: () => ({}), apply() {}, busy: () => false });
let level = "voivodeship";
initBordersSwitch({ dock: el(), before: null, area: el(), hash: { register: hs.register, update: hs.flush }, get: () => level, set: (v) => { level = v; } });
await Promise.resolve(); await Promise.resolve();
out.fromUrl = level;
level = "voivodeship";
hs.flush();
out.defaultHash = globalThis.location.hash;
level = "powiat";
hs.flush();
out.powiatHash = globalThis.location.hash;
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class BordersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.o = json.loads(r.stdout)

    def test_edges_between_two_powiats_each_once(self):
        e = self.o["seam"]
        self.assertGreater(len(e), 0)
        self.assertEqual(len(e) % 4, 0)
        segs = [tuple(round(v, 6) for v in e[k:k + 4]) for k in range(0, len(e), 4)]
        self.assertEqual(len(segs), len(set(segs)))
        rev = {(s[2], s[3], s[0], s[1]) for s in segs}
        self.assertFalse(rev & set(segs))
        xs = self.o["grid"]["cx"]
        lo, hi = xs[1], xs[2] + 11
        for s in segs:
            self.assertTrue(all(lo - 1 <= x <= hi for x in (s[0], s[2])), s)

    def test_no_edges_inside_a_powiat_or_without_data(self):
        self.assertEqual(self.o["samePowiat"], 0)
        self.assertLess(self.o["otherState"], len(self.o["seam"]))
        self.assertLess(self.o["noGmina"], len(self.o["seam"]))

    def test_switch_round_trips_through_the_url(self):
        self.assertEqual(self.o["fromUrl"], "powiat")
        self.assertEqual(self.o["defaultHash"], "")
        self.assertEqual(self.o["powiatHash"], "#borders=powiat")
        self.assertEqual(self.o["parse"], ["powiat", "voivodeship", "voivodeship"])


if __name__ == "__main__":
    unittest.main()
