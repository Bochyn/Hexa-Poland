import json
import posixpath
import random
import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from decimal import ROUND_HALF_UP, Decimal
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
BASE = "https://hexapoland.app/"
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}
RUN = f"""
import {{ writePages }} from "{(WEB / 'dev/cards/pages.mjs').as_uri()}";
const c = writePages({{ base: {json.dumps(BASE)}, out: process.argv[1] }});
console.log(JSON.stringify(c));
"""


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.refs, self.scripts, self.styles, self.ld = [], [], [], 0, []
        self._ld = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("rel") in ("canonical", "alternate") and a.get("href"):
            self.links.append((a["rel"], a.get("hreflang"), a["href"]))
        if tag == "meta":
            self.refs.append(("meta", a.get("property") or a.get("name"), a.get("content")))
        for k in ("href", "src"):
            if a.get(k) is not None and tag in ("a", "link", "img", "script"):
                self.refs.append((tag, k, a[k]))
        if tag == "script":
            if a.get("type") == "application/ld+json":
                self._ld = True
                self.ld.append("")
            elif "src" not in a:
                self.scripts.append(a)
        if tag == "style":
            self.styles += 1

    def handle_endtag(self, tag):
        if tag == "script":
            self._ld = False

    def handle_data(self, data):
        if self._ld:
            self.ld[-1] += data

    def meta(self, name):
        return [c for t, n, c in self.refs if t == "meta" and n == name]


def parse(path: Path) -> Page:
    p = Page()
    p.feed(path.read_text(encoding="utf-8"))
    return p


def pl_number(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def pl_money(v: float) -> str:
    d = Decimal(repr(v))

    def r(x, places):
        q = (d / Decimal(x)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
        return f"{q:,.{places}f}".replace(",", " ").replace(".", ",")
    if abs(v) >= 1e9:
        return r(10 ** 9, 2) + " mld zł"
    if abs(v) >= 1e6:
        return r(10 ** 6, 1) + " mln zł"
    return r(10 ** 3, 0) + " tys. zł"


def norm(s: str) -> str:
    return re.sub(r"[\s  ]+", " ", s)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebPagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.out = cls.tmp / "out"
        r = subprocess.run(["node", "--input-type=module", "-e", RUN, str(cls.out)], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-2000:]
        cls.counts = json.loads(r.stdout)
        cls.dirs = {"pl": sorted(p.parent for p in (cls.out / "powiat").glob("*/index.html")),
                    "en": sorted(p.parent for p in (cls.out / "en" / "powiat").glob("*/index.html"))}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_380_pages_per_language_with_unique_ascii_slugs(self):
        self.assertEqual((len(self.dirs["pl"]), len(self.dirs["en"])), (380, 380))
        self.assertEqual([d.name for d in self.dirs["pl"]], [d.name for d in self.dirs["en"]])
        for d in self.dirs["pl"]:
            self.assertRegex(d.name, r"^[a-z0-9-]+$")
        self.assertEqual(len({d.name for d in self.dirs["pl"]}), 380)

    def test_every_county_page_meta_pairs_and_json_ld(self):
        for lang, other in (("pl", "en"), ("en", "pl")):
            prefix = "" if lang == "pl" else "en/"
            oprefix = "" if other == "pl" else "en/"
            for d in self.dirs[lang]:
                slug = d.name
                own = f"{BASE}{prefix}powiat/{slug}/"
                pair = f"{BASE}{oprefix}powiat/{slug}/"
                p = parse(d / "index.html")
                self.assertEqual([h for r, _, h in p.links if r == "canonical"], [own], slug)
                alt = {hl: h for r, hl, h in p.links if r == "alternate"}
                pl_url, en_url = (own, pair) if lang == "pl" else (pair, own)
                self.assertEqual(alt, {"pl": pl_url, "en": en_url, "x-default": pl_url}, slug)
                self.assertEqual(p.meta("og:image"), [own + "card.jpg"], slug)
                self.assertEqual(p.meta("og:url"), [own], slug)
                back = parse(self.out / oprefix / "powiat" / slug / "index.html")
                self.assertEqual({hl: h for r, hl, h in back.links if r == "alternate"}, alt, slug)
                self.assertTrue(p.ld, slug)
                for block in p.ld:
                    json.loads(block)
                self.assertEqual((p.scripts, p.styles), ([], 0), slug)

    def test_no_inline_code_anywhere(self):
        for f in self.out.rglob("*.html"):
            p = parse(f)
            self.assertEqual((p.scripts, p.styles), ([], 0), str(f))

    def test_internal_links_resolve(self):
        for f in self.out.rglob("*.html"):
            here = "/" + f.relative_to(self.out).parent.as_posix()
            for tag, k, ref in parse(f).refs:
                if tag == "meta" or ref.startswith(("#", "mailto:", "http:", "https:", "data:")):
                    continue
                path = unquote(urlparse(ref).path)
                if path.endswith("card.jpg"):
                    continue
                target = posixpath.normpath(posixpath.join(here, path)).lstrip("/")
                if ref.split("?")[0].split("#")[0].endswith("/") or path == "":
                    target = target.rstrip("/")
                    ok = (self.out / target / "index.html").is_file() if target else (self.out / "index.html").is_file()
                else:
                    ok = (self.out / target).is_file() or (WEB / target).is_file()
                self.assertTrue(ok, f"{f.relative_to(self.out)}: {ref} -> {target}")

    def test_sitemap(self):
        root = ET.parse(self.out / "sitemap.xml").getroot()
        locs = set()
        for url in root.findall("s:url", NS):
            locs.add(url.find("s:loc", NS).text)
            links = url.findall("x:link", NS)
            self.assertEqual(sorted(e.get("hreflang") for e in links), ["en", "pl", "x-default"])
        pages = {BASE + (f.parent.relative_to(self.out).as_posix() + "/" if f.parent != self.out else "")
                 for f in self.out.rglob("index.html") if f.parent.relative_to(self.out).parts[:1] != ("p",)}
        self.assertEqual(locs, pages)
        self.assertEqual(len(locs), 2 + 2 + 760)

    def test_robots_and_share_stubs(self):
        self.assertIn(f"Sitemap: {BASE}sitemap.xml", (self.out / "robots.txt").read_text())
        stubs = list((self.out / "p").glob("*/index.html"))
        self.assertEqual(len(stubs), 380)
        p = parse(stubs[0])
        self.assertEqual(p.meta("robots"), ["noindex"])
        self.assertTrue(p.links[0][2].startswith(BASE + "powiat/"))
        self.assertTrue((self.out / "site" / "site.css").is_file() and (self.out / "site" / "r.js").is_file())

    def test_home_pages(self):
        root, en = parse(self.out / "index.html"), parse(self.out / "en" / "index.html")
        self.assertEqual([h for r, _, h in root.links if r == "canonical"], [BASE])
        self.assertEqual([h for r, _, h in en.links if r == "canonical"], [BASE + "en/"])
        self.assertEqual(root.meta("og:image"), [BASE + "og-pl.jpg"])
        self.assertEqual(en.meta("og:image"), [BASE + "og-en.jpg"])

    def test_no_company_section_while_the_lookup_is_unfinished(self):
        finance = json.loads((WEB / "data/finance.json").read_text())
        unfinished = not finance["cit"]["progress"]["complete"]
        for lang in ("pl", "en"):
            for d in self.dirs[lang]:
                text = (d / "index.html").read_text(encoding="utf-8")
                if unfinished:
                    self.assertNotIn('id="h-co"', text, d.name)
                    self.assertNotIn('class="cos"', text, d.name)
                self.assertIn('id="h-budget"', text, d.name)
                for bad in ("-0,0", "undefined", "NaN"):
                    self.assertNotIn(bad, text, d.name)

    def test_source_links_and_english_landing(self):
        sources = json.loads((WEB / "data/sources.json").read_text())
        sources = sources if isinstance(sources, list) else sources["sources"]
        home = {s["id"]: s["homepage"] for s in sources}
        for rel in ("powiaty/index.html", "en/counties/index.html", "powiat/gdansk/index.html"):
            text = (self.out / rel).read_text(encoding="utf-8")
            for sid in ("pl_gus_ludnosc", "pl_prg"):
                self.assertRegex(text, rf'<a href="{re.escape(home[sid])}" target="_blank" rel="noopener">', (rel, sid))
            self.assertNotIn("nofollow", text)
        en = (self.out / "en/index.html").read_text(encoding="utf-8")
        self.assertNotIn("refresh", en)
        self.assertIn('href="../?lang=en"', en)
        self.assertEqual(len(re.findall(r'href="counties/#[a-z-]+"', en)), 16)

    def test_numbers_match_the_data(self):
        cities = json.loads((WEB / "data/cities.json").read_text())
        finance = json.loads((WEB / "data/finance.json").read_text())
        slugs = {}
        for stub in (self.out / "p").glob("*/index.html"):
            slugs[stub.parent.name] = [h for r, _, h in parse(stub).links if r == "canonical"][0].rstrip("/").rsplit("/", 1)[1]
        powiats = [c for c in cities if c["tier"] == "city"]
        for c in random.Random(7).sample(powiats, 5):
            text = norm((self.out / "powiat" / slugs[c["id"]] / "index.html").read_text(encoding="utf-8"))
            self.assertIn(pl_number(c["population"]), text, c["id"])
            income = finance["cities"][c["id"]]["total"]["income"]
            self.assertIn(pl_money(income), text, c["id"])


if __name__ == "__main__":
    unittest.main()
