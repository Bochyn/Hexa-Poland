import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { readFileSync } from "node:fs";
import { setLang } from "./web/js/i18n.js";
import { finderEntries, findPowiat, padTopForBoard, shouldShowFinder } from "./web/js/app/finder.js";
const cities = JSON.parse(readFileSync("web/data/cities.json", "utf8"));
setLang("pl");
const entries = finderEntries(cities);
const q = (s) => findPowiat(entries, s).map((r) => r.id);
const out = {
  wolomin: q("wolomin"), wolominAccent: q("Wołomin"), zakopane: q("zakopane"), hel: q("hel"), powiat: q("powiat pucki"),
  lodz: q("lodz"), empty: q(""), nonsense: q("qqqzzz"), rumia: q("rumia"),
  max: findPowiat(entries, "a").length,
  uniq: (() => { const r = q("gdynia"); return r.length === new Set(r).size; })(),
  firstLabel: findPowiat(entries, "wolomin")[0].label,
  pad: { phone: padTopForBoard(52, 760, 250), tall: padTopForBoard(52, 760, 600), under: padTopForBoard(52, 760, 30) },
  first: {
    fresh: shouldShowFinder({ seen: false, hash: "" }),
    seen: shouldShowFinder({ seen: true, hash: "" }),
    city: shouldShowFinder({ seen: false, hash: "#city=1465" }),
    card: shouldShowFinder({ seen: false, hash: "#card=1465" }),
    at: shouldShowFinder({ seen: false, hash: "#at=500,400,1" }),
    lensOnly: shouldShowFinder({ seen: false, hash: "#lens=forest" }),
    srcOnly: shouldShowFinder({ seen: false, hash: "#src=x" }),
    almanac: shouldShowFinder({ seen: false, hash: "#almanac=privacy" }),
  },
};
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebFinderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)

    def test_names_find_their_powiat(self):
        self.assertEqual(self.o["wolomin"][0], "1434")
        self.assertEqual(self.o["wolominAccent"][0], "1434")
        self.assertEqual(self.o["zakopane"][0], "1217")
        self.assertEqual(self.o["hel"][0], "2211")
        self.assertEqual(self.o["powiat"][0], "2211")
        self.assertEqual(self.o["rumia"][0], "2215")

    def test_edges(self):
        self.assertEqual(self.o["empty"], [])
        self.assertEqual(self.o["nonsense"], [])
        self.assertLessEqual(self.o["max"], 6)
        self.assertTrue(self.o["uniq"])
        self.assertEqual(self.o["firstLabel"], "Powiat wołomiński")

    def test_frame_below_board(self):
        p = self.o["pad"]
        self.assertEqual(p["phone"], 206)
        self.assertIsNone(p["tall"])
        self.assertEqual(p["under"], 8)

    def test_first_opening_rule(self):
        f = self.o["first"]
        self.assertTrue(f["fresh"])
        self.assertFalse(f["seen"])
        self.assertFalse(f["city"])
        self.assertFalse(f["card"])
        self.assertFalse(f["at"])
        self.assertTrue(f["lensOnly"])
        self.assertTrue(f["srcOnly"])
        self.assertFalse(f["almanac"])


if __name__ == "__main__":
    unittest.main()
