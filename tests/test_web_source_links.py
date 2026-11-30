import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { sourceHref, sourceLink, findSource, tSource } from "./web/js/ui/sourceLink.js";
import { renderRoadPanel } from "./web/js/ui/roadPanel.js";
import { setLang } from "./web/js/i18n.js";
import { readFileSync } from "node:fs";

const out = {};
const ok = { id: "a", homepage: "https://example.org/a?x=1&y=2" };
out.link = sourceLink(ok, 'Name <b>"x"</b>');
out.http = sourceLink({ homepage: "http://example.org/" }, "h");
for (const bad of ["javascript:alert(1)", "data:text/html,x", "ftp://example.org", "//example.org", "example.org", "",
  "https://a.example/x; https://b.example/", " javascript:alert(1)", null, undefined, 5]) {
  out[`bad:${bad}`] = sourceLink({ homepage: bad }, "<i>t</i>");
}
out.noSource = sourceLink(null, "plain & text");
out.find = [findSource([ok], "a")?.id, findSource([ok], "zz"), findSource(undefined, "a")];
out.tSource = tSource((k, v) => `Source: ${v.src}.`, "k", "src", "BDOO <2026>", ok);
out.tSourcePlain = tSource((k, v) => `Source: ${v.src}.`, "k", "src", "BDOO <2026>", null);

setLang("en");
const sources = JSON.parse(readFileSync("web/data/sources.json", "utf8"));
const file = JSON.parse(readFileSync("web/data/roads.json", "utf8"));
const a1 = file.roads.find((r) => r.traffic) || file.roads[0];
out.roadPanel = renderRoadPanel(a1, { file, powiatName: (id) => id, sources });
out.roadPanelNoSources = renderRoadPanel(a1, { file, powiatName: (id) => id });
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SourceLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        cls.o = json.loads(r.stdout)

    def test_link_opens_in_new_tab_with_noopener_and_escapes(self):
        a = self.o["link"]
        self.assertIn('href="https://example.org/a?x=1&amp;y=2"', a)
        self.assertIn('target="_blank"', a)
        self.assertIn('rel="noopener"', a)
        self.assertIn("Name &lt;b&gt;&quot;x&quot;&lt;/b&gt;", a)
        self.assertNotIn("<b>", a)
        self.assertIn('href="http://example.org/"', self.o["http"])

    def test_link_carries_the_source_id_when_the_row_has_one(self):
        self.assertIn('class="src-link" data-src="a" href=', self.o["link"])
        self.assertNotIn("data-src", self.o["http"])

    def test_refuses_anything_but_one_http_address(self):
        for k, v in self.o.items():
            if k.startswith("bad:"):
                self.assertEqual(v, "&lt;i&gt;t&lt;/i&gt;", k)
        self.assertEqual(self.o["noSource"], "plain &amp; text")

    def test_lookup_and_dictionary_line(self):
        self.assertEqual(self.o["find"], ["a", None, None])
        self.assertTrue(self.o["tSource"].startswith("Source: <a "))
        self.assertIn("BDOO &lt;2026&gt;</a>.", self.o["tSource"])
        self.assertEqual(self.o["tSourcePlain"], "Source: BDOO &lt;2026&gt;.")

    def test_road_panel_links_its_sources(self):
        self.assertIn('target="_blank" rel="noopener"', self.o["roadPanel"])
        self.assertNotIn("<a ", self.o["roadPanelNoSources"])

    def test_each_place_uses_the_helper(self):
        places = {
            "web/js/ui/lenses.js": "sourceLink(",
            "web/js/ui/pedia.js": "srcLink(",
            "web/js/ui/roadPanel.js": "tSource(",
            "web/js/ext/advisors/core/view.js": "sourceLink(",
        }
        for path, needle in places.items():
            self.assertIn(needle, (ROOT / path).read_text(encoding="utf-8"), path)
        pedia = (ROOT / "web/js/ui/pedia.js").read_text(encoding="utf-8")
        self.assertIn('sourceLink(s, t("pedia.sources.homepage"))', pedia)
        self.assertNotIn("<a href", pedia.replace('<a href="${esc(a.issues_url)}"', ""), "a source link in the Almanac goes through sourceLink")


if __name__ == "__main__":
    unittest.main()
