import re
import tempfile
import unittest
from pathlib import Path

from pipeline.core.paths import ROOT
from pipeline.package import cmd_package, check_limits

INDEX = """<!doctype html><html><head>
  <meta property="og:type" content="website">
</head><body><script type="module">import "./js/main.js";</script></body></html>"""
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'")
ICONS = ("favicon.svg", "favicon-16.png", "favicon-32.png", "apple-touch-icon.png")
CONFIG = 'export const SITE_URL = "";\n'


def make_web(root: Path) -> Path:
    web = root / "web"
    (web / "js").mkdir(parents=True)
    (web / "data").mkdir()
    (web / "dev" / "cards").mkdir(parents=True)
    (web / "index.html").write_text(INDEX)
    (web / "js" / "config.js").write_text(CONFIG)
    (web / "data" / "cities.json").write_text("[]")
    (web / "dev" / "art.html").write_text("dev")
    (web / "dev" / "brand").mkdir()
    (web / "dev" / "brand" / "favicons.py").write_text("dev")
    for name in ICONS:
        (web / name).write_bytes(b"x")
    return web


class PackageTest(unittest.TestCase):
    def run_pkg(self, **kw):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        web, dist = make_web(tmp), tmp / "dist"
        cmd_package("https://example.org", cards=False, web=web, dist=dist, **kw)
        return dist

    def test_base_url_dev_excluded_headers_robots(self):
        dist = self.run_pkg()
        self.assertFalse((dist / "dev").exists())
        for name in ICONS:
            self.assertTrue((dist / name).is_file(), name)
        self.assertIn('SITE_URL = "https://example.org/"', (dist / "js" / "config.js").read_text())
        idx = (dist / "index.html").read_text()
        self.assertIn('<link rel="canonical" href="https://example.org/">', idx)
        self.assertIn('<meta property="og:url" content="https://example.org/">', idx)
        headers = (dist / "_headers").read_text()
        self.assertIn("X-Content-Type-Options: nosniff", headers)
        self.assertNotIn("sha256-", headers)
        self.assertNotIn("example.org", headers)
        self.assertIn("Allow: /", (dist / "robots.txt").read_text())
        self.assertEqual((dist / "data" / "site.json").read_text(), "{}\n")

    def test_source_web_untouched(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        web = make_web(tmp)
        cmd_package("https://example.org/", cards=False, web=web, dist=tmp / "dist")
        self.assertEqual((web / "js" / "config.js").read_text(), CONFIG)

    def test_pages_load_only_own_scripts(self):
        dist = self.run_pkg()
        county = next((dist / "powiat").glob("*/index.html")).read_text()
        self.assertRegex(county, r'class="cta"[^>]*data-county="[^"]+"')
        for f in dist.rglob("*.html"):
            self.assertNotRegex(f.read_text(encoding="utf-8"), r'<script[^>]*src="(https?:)?//', str(f))

    def test_headers_csp_exact_without_other_hosts(self):
        headers = (self.run_pkg() / "_headers").read_text()
        self.assertIn("  Content-Security-Policy: " + CSP, headers)
        self.assertNotRegex(headers, r"https?://")
        self.assertNotIn("/p/*\n  ! Content-Security-Policy", headers)
        for h in ("X-Content-Type-Options: nosniff", "Referrer-Policy: strict-origin-when-cross-origin",
                  "Permissions-Policy: camera=(), microphone=(), geolocation=()", "Strict-Transport-Security: max-age=31536000",
                  "Cache-Control: public, max-age=3600"):
            self.assertIn(h, headers)

    def test_layout_and_no_inline_code(self):
        dist = self.run_pkg()
        for d in ("powiat", "en/powiat", "powiaty", "en/counties", "p", "site"):
            self.assertTrue((dist / d).is_dir(), d)
        self.assertEqual(len(list((dist / "powiat").glob("*/index.html"))), 380)
        self.assertEqual(len(list((dist / "en" / "powiat").glob("*/index.html"))), 380)
        for f in ("sitemap.xml", "robots.txt", "_headers", "site/site.css", "site/r.js"):
            self.assertTrue((dist / f).is_file(), f)
        self.assertFalse((dist / "p" / "r.js").exists())
        self.assertFalse((dist / "p" / "card.css").exists())
        self.assertIn("Sitemap: https://example.org/sitemap.xml", (dist / "robots.txt").read_text())
        for f in dist.rglob("*.html"):
            t = f.read_text(encoding="utf-8")
            self.assertNotRegex(t, r'<script(?![^>]*\bsrc=)(?![^>]*application/ld\+json)[^>]*>', str(f))
            self.assertNotIn("<style", t, str(f))

    def test_home_pages_in_dist(self):
        dist = self.run_pkg()
        en = (dist / "en" / "index.html").read_text()
        self.assertIn('<html lang="en">', en)
        self.assertIn('property="og:image" content="https://example.org/og-en.jpg"', en)
        self.assertNotIn("Polska jako interaktywna mapa", en)
        root = (dist / "index.html").read_text()
        self.assertIn('<html lang="pl"', root)
        self.assertIn("Polska jako interaktywna mapa", root)
        self.assertIn('property="og:image" content="https://example.org/og-pl.jpg"', root)
        self.assertEqual(root.count('rel="canonical"'), 1)
        self.assertEqual(root.count('property="og:url"'), 1)

    def test_base_url_with_path(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        web = make_web(tmp)
        cmd_package("https://example.org/atlas/", cards=False, web=web, dist=tmp / "dist")
        self.assertIn('SITE_URL = "https://example.org/atlas/"', (tmp / "dist" / "js" / "config.js").read_text())
        self.assertIn('<link rel="canonical" href="https://example.org/atlas/">', (tmp / "dist" / "index.html").read_text())

    def test_headers_paths_match_files_and_card_is_jpg(self):
        dist = self.run_pkg()
        for d in ("powiat/x", "en/powiat/x"):
            (dist / d).mkdir(parents=True, exist_ok=True)
            (dist / d / "card.jpg").write_bytes(b"x")
        patterns = [ln.strip() for ln in (dist / "_headers").read_text().splitlines() if ln.startswith("/")]
        self.assertNotIn("/p/*/card.jpg", patterns)
        for pat in ("/powiat/*/card.jpg", "/en/powiat/*/card.jpg", "/site/*", "/sitemap.xml"):
            self.assertIn(pat, patterns)
        for d in ("css", "fonts"):
            (dist / d).mkdir(exist_ok=True)
            (dist / d / "x").write_bytes(b"x")
        self.assert_headers_match_files(dist, patterns)

    def assert_headers_match_files(self, dist, patterns):
        files = ["/" + f.relative_to(dist).as_posix() for f in dist.rglob("*") if f.is_file()]
        for pat in patterns:
            if pat in ("/*", "/"):
                continue
            rx = re.compile("^" + re.escape(pat).replace(r"\*", ".*") + "$")
            self.assertTrue(any(rx.match(f) for f in files), f"_headers rule {pat} matches no file")

    @unittest.skipUnless((ROOT / "dist" / "_headers").exists() and (ROOT / "dist" / "powiat").exists(), "no built dist/")
    def test_real_dist_headers_rules_all_match(self):
        dist = ROOT / "dist"
        self.assert_headers_match_files(dist, [ln.strip() for ln in (dist / "_headers").read_text().splitlines() if ln.startswith("/")])

    def test_limits_fail(self):
        with self.assertRaises(SystemExit) as e:
            self.run_pkg(max_bytes=10)
        self.assertEqual(e.exception.code, 1)

    def test_check_limits_counts(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        (tmp / "a").write_bytes(b"x" * 5)
        (tmp / "b").write_bytes(b"x" * 9)
        n, total, big, size, problems = check_limits(tmp)
        self.assertEqual((n, total, big.name, size, problems), (2, 14, "b", 9, []))


if __name__ == "__main__":
    unittest.main()
