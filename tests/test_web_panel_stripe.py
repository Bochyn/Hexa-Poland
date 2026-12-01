import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { showPanel } from "./web/js/ui/infoPanel.js";

const panel = {
  id: "city-panel",
  dataset: {},
  hidden: true,
  innerHTML: "",
  scrollTop: 0,
  style: { transform: "" },
  classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
  setAttribute() {},
  removeAttribute() {},
  addEventListener() {},
  removeEventListener() {},
  querySelector: () => ({ onclick: null, setAttribute() {}, removeAttribute() {}, tagName: "BUTTON" }),
};
globalThis.document = {
  body: { classList: { add() {}, remove() {}, toggle() {} } },
  documentElement: {},
  activeElement: null,
  getElementById: () => panel,
  querySelector: () => null,
};
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });

showPanel({ kind: "city", title: "Powiat", sections: [], onClose() {} });
const withoutStripe = panel.innerHTML;
showPanel({ kind: "road", stripe: "#c8352f", title: "A4", sections: [], onClose() {} });
const withStripe = panel.innerHTML;
console.log(JSON.stringify({ withoutStripe, withStripe }));
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class PanelStripeTests(unittest.TestCase):
    def test_stripe_renders_only_when_specified(self):
        out = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        r = json.loads(out.stdout)
        self.assertNotIn('class="stripe"', r["withoutStripe"])
        self.assertNotIn("has-stripe", r["withoutStripe"])
        self.assertIn('class="stripe" style="background:#c8352f"', r["withStripe"])
        self.assertIn('class="cp-head has-stripe"', r["withStripe"])

    def test_uniform_state_stripe_removed_but_road_and_place_keep_theirs(self):
        info = (ROOT / "web/js/ui/infoPanel.js").read_text(encoding="utf-8")
        city = (ROOT / "web/js/ui/cityPanel.js").read_text(encoding="utf-8")
        state = (ROOT / "web/js/ui/statePanel.js").read_text(encoding="utf-8")
        road = (ROOT / "web/js/ui/roadPanel.js").read_text(encoding="utf-8")
        place = (ROOT / "web/js/ui/placeCard.js").read_text(encoding="utf-8")
        style = (ROOT / "web/css/style.css").read_text(encoding="utf-8")

        self.assertNotIn("stateColor", info + city + state)
        self.assertIn("stripe:", road)
        self.assertIn("stripe:", place)
        self.assertRegex(style, r"\.cp-head \{ padding: 14px 16px 12px;")
        self.assertRegex(style, r"\.cp-head\.has-stripe \{ padding-left: 22px; \}")


if __name__ == "__main__":
    unittest.main()
