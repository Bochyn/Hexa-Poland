import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { countyCardInfo, countyIds, shareUrl, topRanks } from "./web/js/app/share.js";
import { writePages } from "./web/dev/cards/pages.mjs";
const read = (n) => JSON.parse(readFileSync(`web/data/${n}`, "utf8"));
const cities = read("cities.json"), nation = read("nation.json"), world = read("world.json");
const out = process.argv[1];
writePages({ base: "https://example.org/", out });
const dirs = (d) => readdirSync(join(out, d), { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name);
const ids = countyIds(cities);
const links = { pl: [], en: [] };
for (const id of ids) {
  const info = countyCardInfo(id, { cities, nation, world });
  for (const language of ["pl", "en"]) links[language].push(shareUrl(id, "copy", { siteUrl: "https://example.org/", origin: "", pathname: "", slug: info.slug, language }));
}
const res = {
  generated: { pl: dirs("powiat"), en: dirs("en/powiat") },
  links,
  stubs: dirs("p").length,
  stub: readFileSync(join(out, "p", ids[0], "index.html"), "utf8"),
  gdansk: countyCardInfo("2261", { cities, nation, world }).slug,
  noSlug: shareUrl("2261", "x", { siteUrl: "example.org", origin: "", pathname: "", slug: null, language: "pl" }),
};
const ind = [{ id: "growth", direction: "desc" }, { id: "wage", direction: "desc" }, { id: "unemp", direction: "asc" }];
const c = (values) => ({ indicator_ranks: { growth: 3, wage: 40, unemp: 60 }, indicators: values });
res.top = {
  zero: topRanks(c({ growth: 0, wage: 9000, unemp: 0 }), ind).map((r) => r.key),
  negative: topRanks(c({ growth: -0.0002, wage: 9000, unemp: 0 }), ind).map((r) => r.key),
  positive: topRanks(c({ growth: 0.002, wage: 9000, unemp: 0 }), ind).map((r) => r.key),
};
console.log(JSON.stringify(res));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ShareLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT, str(Path(tmp) / "site")],
                               cwd=ROOT, capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)

    def test_site_slug_equals_generated_page_path_in_both_languages(self):
        for lang, prefix in (("pl", "https://example.org/powiat/"), ("en", "https://example.org/en/powiat/")):
            slugs = [u[len(prefix):].split("/")[0] for u in self.o["links"][lang]]
            self.assertTrue(all(u.startswith(prefix) and u.endswith("/?src=copy") for u in self.o["links"][lang]))
            self.assertEqual(len(slugs), 380)
            self.assertEqual(sorted(slugs), sorted(self.o["generated"][lang]))

    def test_known_slugs(self):
        self.assertEqual(self.o["gdansk"], "gdansk")
        self.assertIn("brzeski-malopolskie", self.o["generated"]["pl"])

    def test_old_share_stubs_are_kept_noindex(self):
        self.assertEqual(self.o["stubs"], 380)
        self.assertIn('<meta name="robots" content="noindex">', self.o["stub"])
        self.assertIn("http-equiv=\"refresh\"", self.o["stub"])

    def test_without_a_slug_the_old_stub_address_is_used(self):
        self.assertEqual(self.o["noSlug"], "https://example.org/p/2261/?src=x")

    def test_zero_or_negative_growth_gets_no_rank_phrase(self):
        self.assertEqual(self.o["top"]["zero"], ["wage"])
        self.assertEqual(self.o["top"]["negative"], ["wage"])
        self.assertEqual(self.o["top"]["positive"], ["growth", "wage"])


if __name__ == "__main__":
    unittest.main()
