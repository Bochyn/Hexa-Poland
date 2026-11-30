import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
const rect = (left, top, right, bottom) => ({ left, top, right, bottom, width: right - left, height: bottom - top });
const run = async (panels, { my = 330, bodyClasses = [], zeroFirst = false } = {}) => {
  let writes = 0, reads = 0, queries = 0;
  let hiddenCss = zeroFirst;
  const tip = {
    hidden: true,
    style: {},
    set innerHTML(_) { writes++; },
    getBoundingClientRect: () => {
      reads++;
      return hiddenCss ? rect(0, 0, 0, 0) : rect(0, 0, 200, 80);
    },
  };
  const cls = new Set(bodyClasses);
  globalThis.window = { innerWidth: 1600, innerHeight: 1000 };
  globalThis.document = {
    body: { classList: { contains: (c) => cls.has(c) } },
    getElementById: () => tip,
    querySelectorAll: () => { queries++; return panels.map((b) => ({ getBoundingClientRect: () => b })); },
  };
  const { showHtmlTooltip } = await import("./web/js/ui/tooltip.js");
  showHtmlTooltip(1085, my, "x");
  const first = { left: parseFloat(tip.style.left), top: parseFloat(tip.style.top), writes, reads, queries };
  hiddenCss = false;
  showHtmlTooltip(1090, my + 5, "x");
  return {
    ...first,
    movedLeft: parseFloat(tip.style.left),
    writesAfter: writes,
    readsAfter: reads,
    queriesAfter: queries,
  };
};
console.log(JSON.stringify({
  none: await run([]),
  side: await run([rect(1118, 64, 1588, 974)], { bodyClasses: ["panel-open"] }),
  sheet: await run([rect(10, 700, 1590, 990)], { my: 690, bodyClasses: ["dock-open"] }),
  advZero: await run([rect(1118, 64, 1588, 974)], { bodyClasses: ["panel-open"], zeroFirst: true }),
}));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TooltipPlacementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(r.stderr[-2000:])
        cls.d = json.loads(r.stdout.strip().splitlines()[-1])

    def test_without_a_panel_the_tooltip_stays_by_the_pointer_and_skips_panel_query(self):
        self.assertEqual((self.d["none"]["left"], self.d["none"]["top"]), (1101, 346))
        self.assertEqual(self.d["none"]["queries"], 0)
        self.assertEqual(self.d["none"]["queriesAfter"], 0)

    def test_same_content_repositions_without_reflow(self):
        self.assertEqual((self.d["none"]["writes"], self.d["none"]["writesAfter"]), (1, 1))
        self.assertEqual((self.d["none"]["reads"], self.d["none"]["readsAfter"]), (1, 1))
        self.assertEqual(self.d["none"]["movedLeft"], 1106)

    def test_it_ends_before_the_left_edge_of_a_side_panel(self):
        self.assertEqual(self.d["side"]["queries"], 1)
        self.assertLessEqual(self.d["side"]["left"] + 200, 1118)

    def test_it_sits_above_a_bottom_sheet(self):
        self.assertEqual(self.d["sheet"]["queries"], 1)
        self.assertLessEqual(self.d["sheet"]["top"] + 80, 700)

    def test_zero_size_from_hidden_css_is_remeasured_once_visible(self):
        self.assertEqual(self.d["advZero"]["writesAfter"], 1)
        self.assertEqual(self.d["advZero"]["readsAfter"], 2)
        self.assertLessEqual(self.d["advZero"]["movedLeft"] + 200, 1118)


if __name__ == "__main__":
    unittest.main()
