import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { setLang } from "./web/js/i18n.js";
import { int, dec, compact, pct, money, popShort, yieldValue } from "./web/js/format.js";
const out = {};
for (const l of ["pl", "en"]) {
  setLang(l);
  out[l] = {
    int: [1234567, 0, null, NaN].map(int),
    dec: [1234.5, 0.25, -0.04].map((n) => dec(n, 1)),
    compact: [850, 12000, 1900000, 538e9, 1.2e12, 999600, null].map(compact),
    pct: [0.125, null].map((x) => pct(x)),
    money: [538e9, 1.9e6, 850, null].map(money),
    pop: [1866729, 489000, 38e6, 999600, 950].map(popShort),
    yv: [yieldValue({ unit: "pln" }, 1.9e6), yieldValue({ unit: "workers" }, 12000)],
  };
}
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebFormatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT,
                           capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)

    def test_polish(self):
        o = self.o["pl"]
        self.assertEqual(o["int"], ["1 234 567", "0", "–", "–"])
        self.assertEqual(o["dec"], ["1 234,5", "0,3", "0,0"])
        self.assertEqual(o["compact"], ["850", "12 tys.", "1,9 mln", "538 mld", "1,2 bln", "1 mln", "–"])
        self.assertEqual(o["pct"], ["12,5%", "–"])
        self.assertEqual(o["money"], ["538 mld zł", "1,9 mln zł", "850 zł", "–"])
        self.assertEqual(o["pop"], ["1,9 mln", "489 tys.", "38 mln", "1 mln", "950"])
        self.assertEqual(o["yv"], ["1,9 mln zł", "12 tys."])

    def test_english(self):
        o = self.o["en"]
        self.assertEqual(o["int"], ["1,234,567", "0", "–", "–"])
        self.assertEqual(o["dec"], ["1,234.5", "0.3", "0.0"])
        self.assertEqual(o["compact"], ["850", "12k", "1.9m", "538bn", "1.2tn", "1m", "–"])
        self.assertEqual(o["pct"], ["12.5%", "–"])
        self.assertEqual(o["money"], ["PLN 538bn", "PLN 1.9m", "PLN 850", "–"])
        self.assertEqual(o["pop"], ["1.9m", "489k", "38m", "1m", "950"])
        self.assertEqual(o["yv"], ["PLN 1.9m", "12k"])

    def test_no_dollars_left(self):
        text = (ROOT / "web/js/format.js").read_text()
        self.assertNotIn("$", text.replace("${", ""))
        self.assertNotIn("en-US", text)


if __name__ == "__main__":
    unittest.main()
