import json
import re
import shutil
import subprocess
import unittest
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import PL from "./web/js/i18n/pl.js";
import EN from "./web/js/i18n/en.js";
console.log(JSON.stringify({ pl: PL, en: EN }));
"""

KEYS = ["app.name", "app.tagline", "app.pageTitle", "app.byline", "app.description"]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebBrandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT,
                           capture_output=True, text=True, check=True)
        cls.d = json.loads(r.stdout)
        counties = json.loads((ROOT / "web/data/counties.json").read_text(encoding="utf-8"))
        i = counties["columns"].index("powiat")
        cls.gminas = len(counties["rows"])
        cls.powiats = len({row[i] for row in counties["rows"]})
        cls.sources = len(json.loads((ROOT / "web/data/sources.json").read_text(encoding="utf-8")))

    def test_name_and_keys(self):
        for lang in ("pl", "en"):
            self.assertEqual(self.d[lang]["app.name"], "Hexa Poland")
            for k in KEYS:
                self.assertTrue(self.d[lang].get(k), f"{lang} lacks {k}")

    def test_description_counts_match_the_data(self):
        pl, en = self.d["pl"]["app.description"], self.d["en"]["app.description"]
        g_pl = f"{self.gminas:,}".replace(",", " ")
        self.assertIn(f"{self.powiats} powiatów", pl)
        self.assertIn(f"{g_pl} gmin", pl)
        n = self.sources
        word = "źródło publiczne" if n == 1 else "źródła publiczne" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "źródeł publicznych"
        self.assertIn(f"{n} {word}", pl)
        self.assertIn(f"{self.powiats} counties", en)
        self.assertIn(f"{self.gminas:,} municipalities", en)
        self.assertIn(f"{self.sources} public sources", en)

    def test_static_polish_texts_in_index_match_the_dictionary(self):
        html = (ROOT / "web/index.html").read_text(encoding="utf-8")
        pl = self.d["pl"]

        def meta(attr, name):
            m = re.search(r'<meta %s="%s" content="([^"]*)"' % (attr, re.escape(name)), html)
            self.assertIsNotNone(m, name)
            return unescape(m.group(1))

        title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S).group(1)
        self.assertEqual(unescape(title), pl["app.pageTitle"])
        for attr, name in (("name", "description"), ("property", "og:description"), ("name", "twitter:description")):
            self.assertEqual(meta(attr, name), pl["app.description"], name)
        for attr, name in (("property", "og:title"), ("name", "twitter:title")):
            self.assertEqual(meta(attr, name), pl["app.pageTitle"], name)
        self.assertEqual(meta("property", "og:site_name"), pl["app.name"])

    def test_without_scripts_the_page_says_what_it_is_and_links_the_plain_pages(self):
        html = (ROOT / "web/index.html").read_text(encoding="utf-8")
        m = re.search(r"<noscript>(.*?)</noscript>", html, re.S)
        self.assertIsNotNone(m)
        paragraphs = [unescape(re.sub(r"<[^>]+>", "", p)) for p in re.findall(r"<p[^>]*>(.*?)</p>", m.group(1), re.S)]
        self.assertEqual(paragraphs[0], self.d["pl"]["app.description"])
        self.assertEqual(paragraphs[2], self.d["en"]["app.description"])
        self.assertEqual(re.findall(r'href="([^"]+)"', m.group(1)), ["powiaty/", "en/counties/"])
        self.assertNotRegex(m.group(1), r"<script|style=")

    def test_author_line_links_the_profiles_and_names_no_studio(self):
        r = subprocess.run(["node", "--input-type=module", "-e",
                            'import { AUTHOR } from "./web/js/brand.js"; console.log(JSON.stringify(AUTHOR));'],
                           cwd=ROOT, capture_output=True, text=True, check=True)
        author = json.loads(r.stdout)
        self.assertEqual([p["name"] for p in author["profiles"]], ["LinkedIn", "X"])
        html = (ROOT / "web/index.html").read_text(encoding="utf-8")
        legal = re.search(r'<p id="legal".*?</p>', html, re.S).group(0)
        self.assertIn(f'<a href="{author["url"]}" target="_blank" rel="noopener">{author["name"]}</a>', legal)
        for p in author["profiles"]:
            self.assertIn(f'<a href="{p["url"]}" target="_blank" rel="noopener">{p["name"]}</a>', legal)
        self.assertNotIn(author["studio"], legal)
        help_js = (ROOT / "web/js/app/help.js").read_text(encoding="utf-8")
        self.assertIn("AUTHOR.profiles.map", help_js)
        self.assertNotIn("AUTHOR.studio", help_js)

    def test_old_name_is_gone(self):
        for lang in ("pl", "en"):
            for k, v in self.d[lang].items():
                self.assertNotIn("w heksach", str(v).lower(), k)
                self.assertNotIn("in hexes", str(v).lower(), k)


if __name__ == "__main__":
    unittest.main()
