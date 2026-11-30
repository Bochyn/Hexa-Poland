import json
import shutil
import subprocess
import unittest
from pathlib import Path

from pipeline.core.country import PROJECTION

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { resolveProjection, makeForward, makeInverse, POLAND_PROJECTION, bannerPopFloor, bannerRankLimit, popRank } from "./web/js/country.js";
const out = {};
const pl = resolveProjection(%(pl)s);
out.warsaw = makeForward(pl)(21.0122, 52.2297);
out.back = makeInverse(pl)(...out.warsaw);
out.legacy = resolveProjection({ min_x: 1, max_y: 2, margin: 77 });
out.fallback = resolveProjection(undefined);
out.pl_default = POLAND_PROJECTION;
const cities = Array.from({ length: 300 }, (_, i) => ({ population: 1e6 / (i + 1), ranks: { population: i + 1 } }));
out.limits = [3, 6, 10, 20, 30, 50, 80].map(bannerRankLimit);
out.shown = cities.filter((c) => c.population >= bannerPopFloor(cities, 6.5)).length;
out.small = bannerPopFloor(cities.slice(0, 5), 3);
out.rank = [popRank({ of: { ranks: { population: 4 } } }), popRank({})];
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebCountryTests(unittest.TestCase):
    def run_node(self):
        pl = json.dumps(PROJECTION.to_dict())
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT % {"pl": pl}],
                           cwd=ROOT, capture_output=True, text=True, check=True)
        return json.loads(r.stdout)

    def test_projection_and_thresholds(self):
        o = self.run_node()
        x, y = PROJECTION(21.0122, 52.2297)
        self.assertAlmostEqual(o["warsaw"][0], x, places=4)
        self.assertAlmostEqual(o["warsaw"][1], y, places=4)
        self.assertAlmostEqual(o["back"][0], 21.0122, places=5)
        self.assertAlmostEqual(o["back"][1], 52.2297, places=5)
        self.assertEqual((o["legacy"]["margin_x"], o["legacy"]["margin_y"], o["legacy"]["lat1"]), (77, 77, 50))
        self.assertEqual(o["fallback"], o["pl_default"])
        self.assertEqual(o["pl_default"], json.loads(json.dumps(PROJECTION.to_dict())))
        self.assertEqual((o["pl_default"]["lat2"], o["pl_default"]["lat0"], o["pl_default"]["lon0"]), (54, 52, 19.3))
        self.assertTrue(10 <= o["shown"] <= 15)
        self.assertEqual(o["limits"][1], 12)
        self.assertEqual(o["limits"][-1], None)
        finite = [n for n in o["limits"] if n is not None]
        self.assertEqual(finite, sorted(finite))
        self.assertEqual(o["small"], 0)
        self.assertEqual(o["rank"], [4, 1])

    def test_no_us_constants_left(self):
        for rel in ("web/js/render/art/terrain.js", "web/js/render/banners.js", "web/js/render/art/city.js"):
            text = (ROOT / rel).read_text()
            self.assertNotIn("29.5 * RAD", text, rel)
            self.assertNotIn("2.5e5", text, rel)
        self.assertNotIn("karpathy.ai", (ROOT / "web/js/app/share.js").read_text())
        self.assertNotIn("karpathy.ai", (ROOT / "web/index.html").read_text())


if __name__ == "__main__":
    unittest.main()
