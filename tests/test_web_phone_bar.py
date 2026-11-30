import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "web/index.html").read_text(encoding="utf-8")
CSS = re.sub(r"/\*.*?\*/", "", (ROOT / "web/css/style.css").read_text(encoding="utf-8"), flags=re.S)
HELP = (ROOT / "web/js/app/help.js").read_text(encoding="utf-8")

SCRIPT = """
import PL from "./web/js/i18n/pl.js";
import EN from "./web/js/i18n/en.js";
console.log(JSON.stringify({ pl: PL, en: EN }));
"""


def phone_block():
    start = CSS.index("@media (max-width: 700px) {\n  :root { --edge: 8px")
    return CSS[start:CSS.index("\n.legal {", start)]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PhoneBarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.d = json.loads(r.stdout)

    def test_bar_buttons_have_a_name_in_both_languages(self):
        bar = re.search(r'<div class="tb-buttons">(.*?)</div>', HTML, re.S).group(1)
        buttons = re.findall(r"<button\b[^>]*>", bar)
        self.assertEqual(len(buttons), 4)
        for b in buttons:
            m = re.search(r'data-i18n-attr="([^"]*)"', b)
            self.assertIsNotNone(m, b)
            keys = [pair.split(":")[1] for pair in m.group(1).split(";") if pair.startswith("aria-label:")]
            self.assertEqual(len(keys), 1, b)
            for lang in ("pl", "en"):
                self.assertTrue(self.d[lang].get(keys[0]), f"{lang} lacks {keys[0]}")
        self.assertIn('aria-label:search.label', HTML)

    def test_open_search_hides_the_bar_buttons_and_sits_above_its_field(self):
        block = phone_block()
        self.assertIn("#topbar:has(.search:focus-within) > :not(.search) { visibility: hidden; }", block)
        self.assertRegex(block, r"#search-input \{ position: relative;")

    def test_yields_leave_the_phone_bar(self):
        self.assertRegex(phone_block(), r"\.yields \{ display: none; \}")

    def test_phone_footer_is_links_only_and_help_keeps_the_disclaimer(self):
        self.assertRegex(phone_block() + CSS, r"\.legal > span:first-child \{ display: none; \}")
        self.assertIn('t("legal.footer")', HELP)
        self.assertIn('data-i18n="legal.footer"', HTML)
        self.assertIn("@media (max-width: 349px) { .legal-profiles { display: none; } }", CSS)
        self.assertIn('class="legal-profiles"', HTML)


if __name__ == "__main__":
    unittest.main()
