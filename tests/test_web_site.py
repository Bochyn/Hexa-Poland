import json
import re
import shutil
import subprocess
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://przyklad.example/atlas/"

FIXTURE_JS = r"""
import { readFileSync } from "node:fs";
import * as S from "./web/dev/cards/site.mjs";
export const base = "https://przyklad.example/atlas/";
export const T = {
  pl: { siteName: "Hexa Poland", tagline: "Dane publiczne o Polsce na jednej mapie", home: "Strona główna", privacy: "Prywatność", index: "Powiaty", indexTitle: "Wszystkie powiaty Polski", indexDescription: "380 powiatów pogrupowanych według województw.", indexLead: "Wybierz powiat, żeby zobaczyć jego dane z rejestrów publicznych.", openMap: "Otwórz na mapie", facts: "Dane", rank: "Miejsce w Polsce", budget: "Budżet", companies: "Firmy", neighbours: "Sąsiedzi", sources: "Źródła", voivodeship: "Województwo", seat: "Siedziba", largest: "Największe miasto", gmina: "Największa gmina", cityRights: "miasto na prawach powiatu", otherLang: "English", author: "Autor:", license: "Dane: licencje źródeł. Kod: MIT.", cardAlt: "Karta powiatu", estimated: "Wartość szacunkowa", year: "Rok", share: "Udział", perResident: "na mieszkańca", citRules: "Zasady listy", indexSources: "Źródła danych" },
  en: { siteName: "Hexa Poland", tagline: "Poland's public data on one map", home: "Home", privacy: "Privacy", index: "Counties", indexTitle: "All counties of Poland", indexDescription: "380 counties grouped by voivodeship.", indexLead: "Pick a county to see its data from public registers.", openMap: "Open on the map", facts: "Facts", rank: "Rank in Poland", budget: "Budget", companies: "Companies", neighbours: "Neighbours", sources: "Sources", voivodeship: "Voivodeship", seat: "Seat", largest: "Largest town", gmina: "Largest gmina", cityRights: "city with county rights", otherLang: "Polski", author: "By", license: "Data: source licences. Code: MIT.", cardAlt: "County card", estimated: "Estimate", year: "Year", share: "Share", perResident: "per resident", citRules: "How the list is made", indexSources: "Data sources" },
};
const mk = (lang, o) => ({
  id: "2261", lang, slug: "gdansk", name: "Gdańsk", official: "Miasto Gdańsk", kind: "rights", seat: "Gdańsk",
  voivodeship: lang === "pl" ? "Pomorskie" : "Pomeranian", voivodeshipSlug: "pomorskie",
  title: lang === "pl" ? "Gdańsk: dane powiatu | Hexa Poland" : "Gdańsk: county data | Hexa Poland",
  description: lang === "pl" ? "Gdańsk w liczbach: ludność, zarobki, budżet, firmy." : "Gdańsk in numbers: population, wages, budget, companies.",
  lead: lang === "pl" ? ["Gdańsk to miasto na prawach powiatu nad Zatoką Gdańską, stolica województwa pomorskiego.", "Drugi akapit opisu."] : ["Gdańsk is a city with county rights on the Bay of Gdańsk.", "Second paragraph."],
  facts: [
    { id: "pop", label: lang === "pl" ? "Ludność" : "Population", text: "486 492", unit: lang === "pl" ? "osób" : "people", year: 2023, rank: 6, of: 380, estimated: false, note: null },
    { id: "wage", label: lang === "pl" ? "Średnie wynagrodzenie" : "Average wage", text: "8 912", unit: "zł", year: 2023, rank: 12, of: 380, estimated: true, note: lang === "pl" ? "Szacunek z danych wojewódzkich." : "Estimate from regional data." },
    { id: "area", label: lang === "pl" ? "Powierzchnia" : "Area", text: "262", unit: "km²", year: 2023, rank: 120, of: 380, estimated: false, note: null },
    { id: "lb", label: "Produkcja", text: "≥ 1 200", unit: null, year: 2023, rank: null, of: null, estimated: false, note: null, lowerNote: "co najmniej: GUS nie opublikował części danych" },
    { id: "x", label: "Dane brakujące", text: "–", unit: null, year: null, rank: null, of: null, estimated: false, note: null },
  ],
  neighbours: [{ id: "2262", slug: "gdynia", name: "Gdynia" }, { id: "2263", slug: "sopot", name: "Sopot" }, { id: "2201", slug: "powiat-gdanski", name: "Powiat gdański" }],
  neighboursRule: lang === "pl" ? "Powiaty ze wspólną granicą lądową." : "Counties sharing a land border.",
  finance: { year: 2023, caption: lang === "pl" ? "Budżet miasta, dane RIO." : "City budget, regional audit data.", rows: [
    { id: "inc", label: lang === "pl" ? "Dochody" : "Income", text: "4,8 mld zł", perCapita: "9 870 zł", rank: 8, of: 380 },
    { id: "exp", label: lang === "pl" ? "Wydatki" : "Spending", text: "5,1 mld zł", perCapita: "10 480 zł", rank: 7, of: 380 } ],
    ranksNote: lang === "pl" ? "Rangi od 1 do 380." : "Ranks run 1 to 380.",
    divisions: [{ code: "801", name: lang === "pl" ? "Oświata i wychowanie" : "Education", text: "1,6 mld zł", share: 0.314 }, { code: "600", name: lang === "pl" ? "Transport i łączność" : "Transport", text: "0,9 mld zł", share: 0.176 }, { code: "852", name: lang === "pl" ? "Pomoc społeczna" : "Social care", text: "0,4 mld zł", share: 0.08 }],
    note: lang === "pl" ? "Działy klasyfikacji budżetowej." : "Budget classification divisions." },
  cit: { caption: lang === "pl" ? "Największe firmy według CIT." : "Largest companies by CIT.", note: lang === "pl" ? "Podatek CIT jest krajowy, nie lokalny." : "CIT is a national tax, not a local one.", empty: "—", rules: lang === "pl" ? ["Tylko dodatni podatek.", "Grupy pominięto."] : ["Only positive tax.", "Groups left out."], companies: [
    { name: "Lotos Asfalt", text: "12 mln zł", state: "state", stateLabel: lang === "pl" ? "Skarb Państwa" : "State-owned", logo: { src: "data/logos/123.svg", alt: "Logo Lotos", sourceUrl: "https://upload.wikimedia.org/x.svg", pageUrl: "https://commons.wikimedia.org/wiki/File:X.svg", license: "CC BY-SA 4.0", author: "A. Autor" } },
    { name: "Bez Logo sp. z o.o.", text: "3 mln zł", state: "private", stateLabel: null, logo: null } ] },
  sources: [{ id: "gus", name: "GUS BDL", url: "https://bdl.stat.gov.pl/" }, { id: "rio", name: "RIO", url: "https://www.rio.gov.pl/" }],
  mapHash: "#city=2261", ...o,
});
export const plFull = mk("pl"), enFull = mk("en");
export const plMin = mk("pl", { id: "1", slug: "tczew", name: 'Powiat <b>"x"</b> & \'y\'', official: "Powiat tczewski", kind: "powiat", seat: "Tczew", finance: null, cit: null, neighbours: [], mapHash: "#city=1" });
export const enMin = mk("en", { id: "1", slug: "tczew", name: 'Powiat <b>"x"</b> & \'y\'', official: "Powiat tczewski", kind: "powiat", seat: "Tczew", finance: null, cit: null, neighbours: [], mapHash: "#city=1" });
export const voivodeships = [
  { abbr: "PM", name: "Pomorskie", slug: "pomorskie", counties: [{ id: "2261", slug: "gdansk", name: "Gdańsk", kind: "rights", population: 486492 }, { id: "1", slug: "tczew", name: "Tczew", kind: "powiat", population: 115000 }] },
  { abbr: "MZ", name: "Mazowieckie", slug: "mazowieckie", counties: [{ id: "3", slug: "warszawa", name: "Warszawa", kind: "rights", population: 1860000 }] },
];
"""

SCRIPT = FIXTURE_JS + r"""
const src = readFileSync("web/index.html", "utf8");
const d = "Polska jako mapa z heksów.";
const out = {
  plFull: S.countyHtml(plFull, { base, t: T.pl, other: { slug: "gdansk" } }),
  enFull: S.countyHtml(enFull, { base, t: T.en, other: { slug: "gdansk" } }),
  plMin: S.countyHtml(plMin, { base, t: T.pl, other: { slug: "tczew" } }),
  plRing: S.countyHtml({ ...plMin, seat: "Skawina", seatKind: "largest" }, { base, t: T.pl, other: { slug: "tczew" } }),
  enNoTown: S.countyHtml({ ...enMin, seat: "Suwałki", seatKind: "gmina" }, { base, t: T.en, other: { slug: "tczew" } }),
  enMin: S.countyHtml(enMin, { base, t: T.en, other: { slug: "tczew" } }),
  idxPl: S.indexHtml({ lang: "pl", base, t: T.pl, voivodeships, sources: [{ id: "pl_prg", name: "PRG", url: "https://www.geoportal.gov.pl/prg" }] }),
  idxEn: S.indexHtml({ lang: "en", base, t: T.en, voivodeships }),
  home: S.homeIndexHtml(src, { base, t: T.pl, description: d }),
  homeSrc: src,
  homeNoBase: S.homeIndexHtml(src, { base: "", t: T.pl, description: d }),
  homeEn: S.homeEnHtml({ base, t: T.en, description: "Poland as a hex map.", pageTitle: "Hexa Poland: the map", voivodeships }),
  homeBroken: (() => { try { S.homeIndexHtml("<html></html>", { base, t: T.pl, description: d }); return false; } catch (e) { return e instanceof Error; } })(),
  stub: S.shareStubHtml({ id: "2261", slug: "gdansk", base, t: T.pl, name: "Gdańsk", description: "Opis" }),
  sitemap: S.sitemapXml({ base, entries: [{ pl: "", en: "en/" }, { pl: "powiaty/", en: "en/counties/" }, { pl: "powiat/gdansk/", en: "en/powiat/gdansk/" }, { pl: "powiat/a&b/", en: "en/powiat/a&b/" }] }),
  robots: S.robotsTxt(base),
  rel: [["en/powiat/gdansk/", ""], ["powiat/gdansk/", ""], ["", "en/"], ["en/", ""], ["powiat/a/", "powiat/b/"], ["en/powiat/a/", "en/counties/"], ["powiat/a/", "site/site.css"], ["en/", "site/r.js"], ["p/1/", "powiat/x/"], ["", ""], ["powiaty/", "powiaty/"], ["en/powiat/a/", "powiaty/"]].map(([a, b]) => S.rel(a, b)),
  paths: [S.countyPath("pl", "x"), S.countyPath("en", "x"), S.indexPath("pl"), S.indexPath("en"), S.homePath("pl"), S.homePath("en")],
};
console.log(JSON.stringify(out));
"""

ALLOWED_EXT_LINKS = re.compile(r"^(canonical|alternate)$")


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.ld = []
        self._ld = False

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        self._ld = tag == "script" and dict(attrs).get("type") == "application/ld+json"

    def handle_data(self, data):
        if self._ld:
            self.ld.append(data)

    def handle_endtag(self, tag):
        self._ld = False


def parse(html):
    p = Tags()
    p.feed(html)
    return p


def metas(p, key="property"):
    return {a.get(key): a.get("content") for t, a in p.tags if t == "meta" and a.get(key)}


def link_href(p, rel, hreflang=None):
    return [a["href"] for t, a in p.tags if t == "link" and a.get("rel") == rel and a.get("hreflang") == hreflang]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)

    def pages(self):
        return {k: self.o[k] for k in ("plFull", "enFull", "plMin", "enMin", "idxPl", "idxEn", "homeEn", "stub")}

    def test_canonical_and_alternates(self):
        for k, own in {"plFull": "powiat/gdansk/", "enFull": "en/powiat/gdansk/", "plMin": "powiat/tczew/", "enMin": "en/powiat/tczew/",
                       "idxPl": "powiaty/", "idxEn": "en/counties/", "homeEn": "en/"}.items():
            p = parse(self.o[k])
            self.assertEqual(link_href(p, "canonical"), [BASE + own], k)
            self.assertEqual(metas(p)["og:url"], BASE + own, k)
            self.assertEqual(len(link_href(p, "alternate", "pl")), 1, k)
            self.assertEqual(link_href(p, "alternate", "x-default"), link_href(p, "alternate", "pl"), k)

    def test_hreflang_reciprocal(self):
        for pl, en in (("plFull", "enFull"), ("plMin", "enMin"), ("idxPl", "idxEn")):
            a, b = parse(self.o[pl]), parse(self.o[en])
            for lang in ("pl", "en"):
                self.assertEqual(link_href(a, "alternate", lang), link_href(b, "alternate", lang))
            self.assertEqual(link_href(a, "alternate", "pl"), link_href(a, "canonical"))
            self.assertEqual(link_href(b, "alternate", "en"), link_href(b, "canonical"))

    def test_og_image_and_twitter(self):
        for k in ("plFull", "enFull", "plMin", "enMin"):
            p, m = parse(self.o[k]), None
            m = metas(p)
            self.assertTrue(m["og:image"].startswith(BASE) and m["og:image"].endswith("/card.jpg"), k)
            self.assertEqual(m["og:image"], metas(p, "name")["twitter:image"])
            self.assertEqual((m["og:image:width"], m["og:image:height"], m["og:image:type"]), ("1200", "630", "image/jpeg"))
            self.assertEqual(metas(p, "name")["twitter:card"], "summary_large_image")
        self.assertEqual(metas(parse(self.o["plFull"]))["og:image"], BASE + "powiat/gdansk/card.jpg")
        self.assertEqual(metas(parse(self.o["enFull"]))["og:locale"], "en_GB")
        self.assertEqual(metas(parse(self.o["idxEn"]))["og:image"], BASE + "og-en.jpg")

    def test_json_ld(self):
        for k in ("plFull", "enFull", "plMin", "enMin"):
            p = parse(self.o[k])
            data = json.loads("".join(p.ld))
            types = {n["@type"] for n in data["@graph"]}
            self.assertTrue({"WebPage", "AdministrativeArea", "BreadcrumbList"} <= types, k)
            area = next(n for n in data["@graph"] if n["@type"] == "AdministrativeArea")
            self.assertEqual(area["containedInPlace"]["containedInPlace"]["@type"], "Country")
            crumbs = next(n for n in data["@graph"] if n["@type"] == "BreadcrumbList")
            self.assertEqual(len(crumbs["itemListElement"]), 4)
            self.assertTrue(all(i["item"].startswith(BASE) for i in crumbs["itemListElement"]))
        hostile = json.loads("".join(parse(self.o["plMin"]).ld))["@graph"][1]["name"]
        self.assertEqual(hostile, 'Powiat <b>"x"</b> & \'y\'')
        self.assertNotIn("<b>", re.search(r'<script type="application/ld\+json">(.*?)</script>', self.o["plMin"], re.S).group(1))
        for k in ("idxPl", "home", "homeEn"):
            json.loads("".join(parse(self.o[k]).ld))

    def test_no_inline_code_and_no_external_loads(self):
        for k, html in {**self.pages(), "home": self.o["home"]}.items():
            self.assertNotIn("<style", html, k)
            p = parse(html)
            for tag, a in p.tags:
                if tag == "script":
                    self.assertTrue(a.get("type") == "application/ld+json" or "src" in a, k)
                    if "src" in a:
                        self.assertFalse(re.match(r"\w+:|//", a["src"]), k)
                if tag in ("img", "script") and a.get("src") and k != "home":
                    self.assertFalse(re.match(r"\w+:|//", a["src"]), (k, a["src"]))
                if tag == "link" and a.get("rel") not in ("canonical", "alternate") and k != "home":
                    self.assertFalse(re.match(r"\w+:|//", a["href"]), (k, a["href"]))
            if k != "home":
                self.assertNotIn("<script>", html)

    def test_relative_internal_links(self):
        h = self.o["enFull"]
        self.assertIn('href="../../../?lang=en#city=2261"', h)
        self.assertIn('href="../../../site/site.css"', h)
        self.assertIn('href="../../counties/#pomorskie"', h)
        self.assertIn('src="card.jpg" width="1200" height="630"', h)
        self.assertIn('href="../../../powiat/gdansk/"', h)
        pl = self.o["plFull"]
        self.assertIn('href="../../#city=2261"', pl)
        self.assertIn('href="../../en/powiat/gdansk/"', pl)
        self.assertIn('href="../gdynia/"', pl)
        self.assertIn('src="../../data/logos/123.svg"', pl)
        self.assertIn('width="56" height="56" loading="lazy"', pl)
        self.assertIn("CC BY-SA 4.0", pl)
        self.assertIn("https://commons.wikimedia.org/wiki/File:X.svg", pl)

    def test_content_sections(self):
        pl = self.o["plFull"]
        for s in ("Budżet", "Firmy", "Sąsiedzi", "Źródła", "Podatek CIT jest krajowy", "≈&nbsp;8 912", "6 / 380", "8/380", "Zasady listy", "Tylko dodatni podatek.", "Rangi od 1 do 380.", "co najmniej: GUS nie", "miasto na prawach powiatu", "Mateusz Bochyński", "https://github.com/Bochyn/Hexa-Poland"):
            self.assertIn(s, pl, s)
        foot = pl[pl.index('<footer class="ft">'):]
        for s in ('<a href="https://www.linkedin.com/in/mateusz-bochy%C5%84ski/" rel="noopener">LinkedIn</a>',
                  '<a href="https://x.com/M8Mateusz" rel="noopener">X</a>'):
            self.assertIn(s, foot, s)
        self.assertNotIn("Proposition Studio", foot)
        self.assertIn('style="width:31.4%"', pl)
        self.assertIn("8,0%", pl)
        self.assertNotIn("#8", pl)
        mn = self.o["plMin"]
        for s in ("Budżet", "Firmy", "Sąsiedzi"):
            self.assertNotIn(s, mn, s)
        self.assertIn("Siedziba: Tczew", mn)
        self.assertIn("Największe miasto: Skawina", self.o["plRing"])
        self.assertNotIn("Siedziba", self.o["plRing"])
        self.assertIn("Largest gmina: Suwałki", self.o["enNoTown"])
        self.assertNotIn("Seat", self.o["enNoTown"])

    def test_footer_links_the_privacy_page_of_the_map(self):
        for k, link in {"plFull": '<a href="../../#almanac=privacy">Prywatność</a>',
                        "enFull": '<a href="../../../?lang=en#almanac=privacy">Privacy</a>',
                        "idxPl": '<a href="../#almanac=privacy">Prywatność</a>',
                        "idxEn": '<a href="../../?lang=en#almanac=privacy">Privacy</a>',
                        "homeEn": '<a href="../?lang=en#almanac=privacy">Privacy</a>'}.items():
            html = self.o[k]
            self.assertIn(link, html[html.index('<footer class="ft">'):], k)

    def test_structured_data_shares_identifiers_with_the_author_site(self):
        site_id, person_id = BASE + "#website", "https://mateuszbochynski.com/#person"
        for k, lang in (("home", "pl"), ("homeEn", "en")):
            node = json.loads("".join(parse(self.o[k]).ld))
            self.assertEqual((node["@id"], node["url"]), (site_id, BASE), k)
            self.assertEqual((node["author"]["@id"], node["publisher"]["@id"]), (person_id, person_id), k)
            self.assertEqual(node["subjectOf"], {"@type": "CreativeWork", "name": "Hexa Poland",
                                                 "url": f"https://mateuszbochynski.com/{lang}/builds/hexa-poland"}, k)
        for k in ("plFull", "enFull", "idxPl", "idxEn"):
            page = json.loads("".join(parse(self.o[k]).ld))["@graph"][0]
            self.assertEqual((page["isPartOf"]["@id"], page["isPartOf"]["url"]), (site_id, BASE), k)
            self.assertEqual(page["author"]["@id"], person_id, k)

    def test_escaping(self):
        for k in ("plMin", "enMin"):
            h = self.o[k]
            self.assertNotIn("<b>", h)
            self.assertIn("Powiat &lt;b&gt;&quot;x&quot;&lt;/b&gt; &amp; &#39;y&#39;", h)

    def test_rel_and_paths(self):
        self.assertEqual(self.o["rel"], ["../../../", "../../", "en/", "../", "../b/", "../../counties/", "../../site/site.css", "../site/r.js", "../../powiat/x/", "./", "./", "../../../powiaty/"])
        self.assertEqual(self.o["paths"], ["powiat/x/", "en/powiat/x/", "powiaty/", "en/counties/", "", "en/"])

    def test_sitemap(self):
        root = ET.fromstring(self.o["sitemap"])
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}
        urls = root.findall("s:url", ns)
        self.assertEqual(len(urls), 8)
        for u in urls:
            links = u.findall("x:link", ns)
            self.assertEqual(sorted(l.get("hreflang") for l in links), ["en", "pl", "x-default"])
            self.assertTrue(u.find("s:loc", ns).text.startswith(BASE))
        self.assertEqual(urls[0].find("s:loc", ns).text, BASE)
        self.assertIn("a&amp;b", self.o["sitemap"])

    def test_home_index_keeps_app(self):
        h, src = self.o["home"], self.o["homeSrc"]
        self.assertIn('<script type="module" src="js/main.js">', h)
        p = parse(h)
        self.assertEqual(link_href(p, "canonical"), [BASE])
        self.assertEqual(link_href(p, "alternate", "x-default"), [BASE])
        self.assertEqual(link_href(p, "alternate", "en"), [BASE + "en/"])
        self.assertEqual(metas(p, "name")["twitter:card"], "summary_large_image")
        self.assertEqual(metas(p)["og:image"], BASE + "og-pl.jpg")
        self.assertEqual(json.loads("".join(p.ld))["@type"], "WebSite")
        self.assertEqual(self.o["homeNoBase"], src)
        self.assertEqual(h.count('<link rel="stylesheet"'), src.count('<link rel="stylesheet"'))

    def test_home_en(self):
        h = self.o["homeEn"]
        self.assertNotIn("refresh", h)
        self.assertNotIn("r.js", h)
        self.assertNotIn("<script>", h)
        self.assertIn("<h1", h)
        self.assertIn('class="cta big" href="../?lang=en"', h)
        self.assertIn('href="counties/"', h)
        self.assertIn('href="counties/#pomorskie"', h)
        self.assertIn('href="counties/#mazowieckie"', h)
        self.assertTrue(self.o["homeBroken"])

    def test_source_links_open_in_a_new_tab(self):
        for k in ("plFull", "enFull"):
            h = self.o[k]
            self.assertIn('<a href="https://bdl.stat.gov.pl/" target="_blank" rel="noopener">GUS BDL</a>', h)
            self.assertNotIn("nofollow", h)
        self.assertIn('<a href="https://www.geoportal.gov.pl/prg" target="_blank" rel="noopener">PRG</a>', self.o["idxPl"])
        self.assertIn("Źródła danych", self.o["idxPl"])
        self.assertNotIn('class="src"', self.o["idxEn"])

    def test_share_stub(self):
        h = self.o["stub"]
        p = parse(h)
        self.assertEqual(metas(p, "name")["robots"], "noindex")
        self.assertEqual(link_href(p, "canonical"), [BASE + "powiat/gdansk/"])
        self.assertEqual(metas(p)["og:image"], BASE + "powiat/gdansk/card.jpg")
        self.assertIn('content="0;url=../../#card=2261&amp;src=og"', h)
        self.assertIn('<script src="../../site/r.js" defer></script>', h)
        self.assertIn('href="../../powiat/gdansk/"', h)

    def test_robots(self):
        self.assertEqual(self.o["robots"], f"User-agent: *\nAllow: /\n\nSitemap: {BASE}sitemap.xml\n")

    def test_county_page_type_hierarchy(self):
        css = (ROOT / "web/dev/cards/site.css").read_text()
        self.assertIn("lining-nums tabular-nums", css)
        self.assertIn(".lead p{font-size:1.18rem;line-height:1.6;margin:0 0 .8em;max-width:62ch}", css)
        self.assertIn("h1{font-size:clamp(1.9rem,6vw,2.875rem)}", css)

    def test_stylesheet_and_redirect_files(self):
        css = (ROOT / "web/dev/cards/site.css").read_text()
        self.assertLess(len(css.encode()), 12 * 1024)
        self.assertNotRegex(css, r"https?://|@import")
        self.assertTrue(re.findall(r'url\("\.\./fonts/[\w-]+\.woff2"\)', css))
        for f in re.findall(r"\.\./fonts/([\w-]+\.woff2)", css):
            self.assertTrue((ROOT / "web/fonts" / f).exists(), f)
        self.assertIn("location.replace", (ROOT / "web/dev/cards/r.js").read_text())


if __name__ == "__main__":
    unittest.main()
