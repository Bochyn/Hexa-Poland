import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SIX = {
    "unesco-29": "wawel",
    "unesco-30": "warszawa",
    "unesco-32": "wieliczka",
    "unesco-847": "malbork",
    "unesco-1165": "hala",
    "national_park-tatrzanski": "tatry",
}

SCRIPT = """
import { readFileSync } from "node:fs";
import { signatureMotif, SIGNATURE_MOTIFS, WONDER_MOTIFS, MOTIF_LABELS } from "./web/js/render/art/sites.js";
import { wonderGlyph } from "./web/js/ext/layers/data.js";
const won = JSON.parse(readFileSync("./web/data/wonders.json", "utf8")).wonders;
const generic = new Set(Object.values(WONDER_MOTIFS).flat());
const out = { ids: won.map((x) => x.id), sig: {}, generic: [...generic], labels: Object.keys(MOTIF_LABELS),
  sigAll: Object.keys(SIGNATURE_MOTIFS), fallback: signatureMotif("unesco-564", "quarter"), nul: signatureMotif(undefined, null) };
for (const x of won) { const m = signatureMotif(x.id, null); if (m) out.sig[x.id] = m; }
const ausch = won.find((x) => x.category === "memorial");
out.ausch = { glyph: wonderGlyph(ausch), sig: signatureMotif(ausch.id, "memorial") };
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WondersArtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)

    def test_six_wonders_have_own_motifs(self):
        o = self.o
        self.assertEqual(o["sig"], SIX)
        for wid, motif in SIX.items():
            self.assertIn(wid, o["ids"])
            self.assertNotIn(motif, o["generic"])
            self.assertIn(motif, o["labels"])
        self.assertEqual(len(set(o["sig"].values())), 6)

    def test_others_keep_their_generic_motif(self):
        self.assertEqual(self.o["fallback"], "quarter")
        self.assertIsNone(self.o["nul"])
        self.assertEqual(sorted(self.o["sigAll"]), sorted(SIX))

    def test_memorial_stays_muted(self):
        self.assertEqual(self.o["ausch"]["glyph"], "memorial")
        self.assertEqual(self.o["ausch"]["sig"], "memorial")


if __name__ == "__main__":
    unittest.main()
