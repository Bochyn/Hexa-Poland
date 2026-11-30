import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { MOTION, motionMs, SELECT } from "./web/js/palette.js";
import { selectionProgress, selectionBusy, resetSelectionFade } from "./web/js/render/fade.js";
import { Camera } from "./web/js/camera.js";

import { createRoadLayer } from "./web/js/render/roads.js";
const layers = [];
createRoadLayer({ loadData: () => new Promise(() => {}), registerStaticLayer: (l) => { layers.push(l); return () => {}; }, data: {}, state: {} });
const plates = layers.find((l) => l.id === "road-plates");

const out = {};
out.plates = { clears: plates.clearsSelection, sig: typeof plates.sig() };
out.normal = ["fast", "mid", "slow"].map((k) => motionMs(k, false));
out.reduced = ["fast", "mid", "slow"].map((k) => motionMs(k, true));
out.custom = motionMs("mid", false, { mid: 321 });
out.unknown = motionMs("nope", false);
out.select = SELECT;

resetSelectionFade();
out.fadeStart = selectionProgress("a", 1000, false);
out.fadeMid = selectionProgress("a", 1000 + MOTION.mid / 2, false);
out.fadeBusy = selectionBusy(1000 + 10);
out.fadeEnd = selectionProgress("a", 1000 + MOTION.mid, false);
out.fadeDone = selectionBusy(1000 + MOTION.mid + 1);
resetSelectionFade();
out.fadeReduced = selectionProgress("b", 5000, true);
out.fadeReducedBusy = selectionBusy(5001);
selectionProgress(null, 5002);
out.fadeAgain = selectionProgress("b", 9000, false);
out.fadeShare = selectionProgress("c", 0, false);

const cam = () => { const c = new Camera(1000, 1000); c.resize(800, 600); c.scale = 1; c.minScale = 0.1; return c; };
let c = cam(); c.flyTo(700, 300, 2, 600);
out.flight = { has: !!c.flight, ms: c.flight?.ms };
globalThis.matchMedia = () => ({ matches: true });
c = cam(); c.flyTo(700, 300, 2, 600);
out.jump = { flight: !!c.flight, x: c.x, y: c.y, scale: c.scale };
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SelectMotion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_durations(self):
        self.assertEqual(self.out["normal"], [150, 250, 500])
        self.assertEqual(self.out["custom"], 321)
        self.assertEqual(self.out["unknown"], 0)

    def test_reduced_motion_is_instant(self):
        self.assertEqual(self.out["reduced"], [0, 0, 0])
        self.assertEqual(self.out["fadeReduced"], 1)
        self.assertFalse(self.out["fadeReducedBusy"])

    def test_selection_fade(self):
        o = self.out
        self.assertEqual(o["fadeStart"], 0)
        self.assertTrue(0 < o["fadeMid"] < 1)
        self.assertTrue(o["fadeBusy"])
        self.assertEqual(o["fadeEnd"], 1)
        self.assertFalse(o["fadeDone"])
        self.assertEqual(o["fadeAgain"], 0)
        self.assertEqual(o["fadeShare"], 1)

    def test_selection_outline_is_thin_and_dashed(self):
        self.assertLessEqual(self.out["select"]["width"], 1.5)
        self.assertEqual(len(self.out["select"]["dash"]) % 2, 0)
        self.assertTrue(all(d > 0 for d in self.out["select"]["dash"]))

    def test_road_plates_clear_the_city_selection(self):
        self.assertEqual(self.out["plates"], {"clears": True, "sig": "string"})

    def test_fly(self):
        o = self.out
        self.assertTrue(o["flight"]["has"])
        self.assertGreaterEqual(o["flight"]["ms"], 450)
        self.assertLessEqual(o["flight"]["ms"], 1200)
        self.assertEqual(o["jump"], {"flight": False, "x": 700, "y": 300, "scale": 2})


if __name__ == "__main__":
    unittest.main()
