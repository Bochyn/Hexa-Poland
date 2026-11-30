import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { districtItems } from "./web/js/ext/cityView/districtMarks.js";
const ctx = { font: "", canvas: { width: 1600 }, getTransform: () => ({ a: 1 }), measureText: (s) => ({ width: s.length * 5.5 }) };
const mk = (cell, short) => ({ cell, short, color: "#4A6670", icon: null });
const placed = [mk(1, "Centrum"), mk(1, "Rzad"), mk(1, "Handel"), mk(2, "Kampus"), mk(3, "Port"), mk(4, "Przemysl")];
const at = { 1: [500, 500], 2: [505, 535], 3: [470, 560], 4: [540, 575] };
const banner = { x: 440, y: 470, w: 130, h: 40 };
const out = {};
for (const R of [20, 26, 30]) {
  const items = districtItems(ctx, (c) => at[c], placed, R, 0, () => true, banner);
  out[R] = items.map((i) => i.rect);
}
const phone = { ...ctx, canvas: { width: 390 } };
const col = [mk(1, "Centrum finansowe"), mk(1, "Administracja"), mk(1, "Handel hurtowy")];
const widthAt = (x) => Math.max(...districtItems(phone, () => [x, 300], col, 30, 0, () => true, null).map((i) => i.rect.w));
console.log(JSON.stringify({ out, banner, pan: [widthAt(120), widthAt(300)] }));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class DistrictMarks(unittest.TestCase):
    def test_tablets_do_not_overlap(self):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        banner = data["banner"]

        def hit(a, b):
            return a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]

        for R, rects in data["out"].items():
            self.assertGreaterEqual(len(rects), 4, R)
            tall = [x for x in rects if x["h"] > 30]
            for i, a in enumerate(rects):
                for b in rects[i + 1:]:
                    if a in tall or b in tall:
                        self.assertFalse(hit(a, b), f"R={R}: {a} overlaps {b}")
            for a in tall:
                self.assertFalse(hit(a, banner), f"R={R}: {a} overlaps the banner")

    def test_a_column_row_is_not_rewritten_by_a_pan(self):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        left, right = json.loads(r.stdout)["pan"]
        self.assertEqual(left, right)


if __name__ == "__main__":
    unittest.main()
