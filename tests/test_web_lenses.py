import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { legendBins, lensAreaCells } from "./web/js/ui/lenses.js";
const raw = { county: [0, 0, 1, 2, 2, -1], counties: [{ name: "A", powiat: "0201" }, { name: "B", powiat: "0201" }, { name: "C", powiat: "0202" }] };
const area = (level, cell) => [...lensAreaCells(raw, { level }, cell)].sort();
const ramp = ["#000000", "#808080", "#ffffff"];
const lin = { id: "x", domain: [0, 100], scale: "linear", ramp, format: "pct" };
const log = { id: "y", domain: [10, 1000], scale: "log", ramp, format: "int" };
const cat = { id: "z", format: "category", domain: [0, 2], scale: "linear", ramp: ["#ff0000", "#00ff00", "#0000ff"],
  categories: [{ name: "a" }, { name: "b" }, { name: "c" }] };
console.log(JSON.stringify({ lin: legendBins(lin), log: legendBins(log), seven: legendBins(lin, 7), cat: legendBins(cat),
  area: { gmina: area("gmina", 0), powiat: area("powiat", 0), hex: area("hex", 0), podregion: area("podregion", 3), outside: area("gmina", 5) } }));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class LensKeyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)

    def test_a_tapped_value_belongs_to_its_gmina_or_powiat(self):
        a = self.o["area"]
        self.assertEqual(a["gmina"], [0, 1])
        self.assertEqual(a["powiat"], [0, 1, 2])
        self.assertEqual(a["hex"], [0])
        self.assertEqual(a["podregion"], [3])
        self.assertEqual(a["outside"], [5])

    def test_continuous_bins_are_five_to_seven_and_ascending(self):
        for name in ("lin", "log", "seven"):
            bins = self.o[name]
            self.assertTrue(5 <= len(bins) <= 7, name)
            self.assertEqual(bins[0]["t0"], 0)
            self.assertEqual(bins[-1]["t1"], 1)
            for a, b in zip(bins, bins[1:]):
                self.assertEqual(a["t1"], b["t0"])
                self.assertLess(a["lo"], b["lo"])
            for b in bins:
                self.assertLess(b["lo"], b["hi"])
                self.assertRegex(b["color"], r"^#[0-9a-f]{6}$")

    def test_bins_span_the_domain(self):
        lin, log = self.o["lin"], self.o["log"]
        self.assertAlmostEqual(lin[0]["lo"], 0)
        self.assertAlmostEqual(lin[-1]["hi"], 100)
        self.assertAlmostEqual(log[0]["lo"], 10)
        self.assertAlmostEqual(log[-1]["hi"], 1000)
        self.assertAlmostEqual(log[1]["lo"] / log[0]["lo"], log[2]["lo"] / log[1]["lo"])

    def test_category_bins_are_one_per_category_with_its_colour(self):
        cat = self.o["cat"]
        cols = [[int(b["color"][i:i + 2], 16) for i in (1, 3, 5)] for b in cat]
        self.assertEqual([c.index(max(c)) for c in cols], [0, 1, 2])
        self.assertEqual(len({b["color"] for b in cat}), 3)
        self.assertNotIn("#ff0000", [b["color"] for b in cat])
        self.assertEqual([b["k"] for b in cat], [0, 1, 2])


if __name__ == "__main__":
    unittest.main()
