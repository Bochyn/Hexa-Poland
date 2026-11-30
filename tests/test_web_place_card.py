import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests/fixtures"

SCRIPT = """
import { readFileSync } from "node:fs";
import { setLang } from "./web/js/i18n.js";
import { esc } from "./web/js/format.js";
import { placeCardSpec, buildIndex, findPlace, placesOfPowiat, safeHref, wikiHref, figureText, clubLogoSrc, clubLogoCredits } from "./web/js/ui/placeCard.js";
import { placesHtml } from "./web/js/ext/cityView/places.js";

const read = (p) => JSON.parse(readFileSync(p, "utf8"));
const file = read("tests/fixtures/places_min.json");
const wiki = read("tests/fixtures/places_wiki_min.json");
const sources = read("web/data/sources.json");
const html = (spec) => [esc(spec.title), spec.sub, esc(spec.kindLabel), ...spec.sections.filter(Boolean).map((s) => s.title + s.html)].join("\\n");
const ctx = (f = file, w = wiki) => ({ file: f, wiki: w, sources, powiatLabel: (id) => (id === "1465" ? "Warszawa" : "Powiat bełchatowski"), canOpenPowiat: true });
const byId = (id, f = file) => f.places.find((p) => p.id === id);
const out = {};

setLang("pl");
const epwa = placeCardSpec(byId("airport:EPWA"), ctx());
out.plSpec = { title: epwa.title, sub: epwa.sub, kind: epwa.kindLabel, html: html(epwa), sections: epwa.sections.map((s) => s && s.title) };
setLang("en");
const epwaEn = placeCardSpec(byId("airport:EPWA"), ctx());
out.enSpec = { kind: epwaEn.kindLabel, html: html(epwaEn), sections: epwaEn.sections.map((s) => s && s.title) };

setLang("pl");
out.bare = html(placeCardSpec(byId("port:EPWA"), ctx()));
out.bareSections = placeCardSpec(byId("port:EPWA"), { ...ctx(), canOpenPowiat: true }).sections.map((s) => s && s.title);
out.plant = html(placeCardSpec(byId("coal_plant:belchatow"), ctx()));
out.wind = html(placeCardSpec(byId("wind:slug"), ctx()));

const evil = JSON.parse(JSON.stringify(file));
const e = evil.places[0];
e.name = '<img src=x onerror=alert(1)>';
e.gmina_name = '<script>alert(2)</script>';
e.text = '<b onmouseover=alert(3)>t</b>'; e.text_pl = e.text;
e.figures[0].label = '<i>x</i>'; e.figures[0].label_pl = '<i>x</i>'; e.figures[0].unit = '"><svg onload=alert(4)>';
e.figures[0].source = 'a"><u>';
e.links = { qid: "Q1<script>", wiki_pl: '"><x', wiki_en: "Title with space/und <b>", website: "javascript:alert(5)" };
const wev = JSON.parse(JSON.stringify(wiki));
wev.quotes["airport:EPWA"].pl.text = '<img src=x onerror=alert(6)>';
wev.quotes["airport:EPWA"].pl.title = '<b>T</b>';
wev.authors_pl = '<i>a</i>';
out.evil = html(placeCardSpec(e, ctx(evil, wev)));

out.hrefs = ["https://example.org/a?x=1&y=2", "http://example.org/", "javascript:alert(1)", "data:text/html,x", "//example.org", "ftp://example.org", "https://a.example/x https://b.example/", "", null, 5].map((u) => safeHref(u));
out.wikiHref = [wikiHref("pl", "Port lotniczy Warszawa-Okęcie"), wikiHref("en", "A/B ?x"), wikiHref("pl", ""), wikiHref("p l", "T"), wikiHref("pl", null)];

const bad = (url) => { const w2 = JSON.parse(JSON.stringify(wiki)); w2.quotes["airport:EPWA"].pl.url = url; return html(placeCardSpec(byId("airport:EPWA"), ctx(file, w2))).includes("pc-quote"); };
out.badQuoteUrls = ["javascript:alert(1)", "https://evil.example/wiki/X", "https://en.wikipedia.org/wiki/X", "", null].map(bad);
const dupSrc = [{ id: "pl_gus_transport", title: "Lotniska i porty morskie, 2025", homepage: "https://example.org/" }];
out.yearDup = (placeCardSpec(byId("airport:EPWA"), { ...ctx(), sources: dupSrc }).sections[0].html.match(/<div class="pc-fig">.*?<\\/div>/) || [""])[0];
{ const w2 = JSON.parse(JSON.stringify(file)); out.pluralGminas = [1, 2, 4, 5, 12, 14, 22, 24, 112, 1266].map((n) => { w2.gmina_income.mining_fee_gminas = n;
  return placeCardSpec(byId("coal_plant:belchatow", w2), ctx(w2)).sections.map((x) => x && x.html).join("").match(/mediana wśród ([^,]*), które/)?.[1]; }); }
out.noWiki = html(placeCardSpec(byId("airport:EPWA"), ctx(file, null))).includes("pc-quote");

const index = buildIndex(file);
out.find = [findPlace(index, "hubs", "EPWA", "airport")?.id, findPlace(index, "hubs", "EPWA", "port")?.id, findPlace(index, "hubs", "EPWA")?.id,
  findPlace(index, "resources", 7)?.id, findPlace(index, "resources", 999), findPlace(index, "wonders", "unesco-33")?.id, findPlace(null, "hubs", "x")];
out.figures = [figureText({ value: 24088535 }), figureText({ value: 12.5, unit: "MW", estimated: true }), figureText({ value: 5298, unit: "MW" }), figureText({ value: null }), figureText({ value: "7" }), figureText(null)];

const bel = placeCardSpec(byId("coal_plant:belchatow"), ctx());
out.gmina = { pl: html(bel), sections: bel.sections.map((x) => x && x.title) };
out.gminaOff = html(placeCardSpec(byId("wind:slug"), ctx())); out.gminaNone = html(placeCardSpec(byId("port:EPWA"), ctx()));
const noFlags = JSON.parse(JSON.stringify(file)); noFlags.gminas["1001000"].show_property_tax = false; noFlags.gminas["1001000"].show_mining_fee = false;
out.gminaFlagsOff = html(placeCardSpec(byId("coal_plant:belchatow"), ctx(noFlags)));
const landmark = placeCardSpec(byId("landmark:Q1"), ctx());
out.landmarkCard = { title: landmark.title, kind: landmark.kindLabel, html: html(landmark) };
out.rows = placesOfPowiat(file, "1001").map((g) => [g.group.id, g.places.map((p) => p.id)]);
out.rowsNone = placesOfPowiat(file, "9999");
out.rowsNull = placesOfPowiat(null, "1001");
const tab = placesHtml(file, "1001", sources);
out.gminaPlaces = tab.gminaPlaces.map((p) => p.id);
out.tab = tab.html; out.tabOrder = tab.places.map((p) => p.id);
const lm = JSON.parse(JSON.stringify(file)); lm.places.find((p) => p.id === "landmark:Q1").name = "Ratusz w Kleszczów";
out.landmarkHolds = placesHtml(lm, "1001", sources).html;
const venue = placeCardSpec(byId("venue:Q1"), ctx());
out.venuePl = html(venue); out.venueSections = venue.sections.map((x) => x && x.title);
setLang("en"); out.venueEn = html(placeCardSpec(byId("venue:Q1"), ctx())); out.clubsEn = placesHtml(file, "1001", sources).html; setLang("pl");
{ const o2 = JSON.parse(JSON.stringify(file)); o2.places.find((p) => p.id === "venue:Q2").clubs[0] = { qid: "QC", name: "Klub Wielosekcyjny", sport: "other", league: null, top_league: false };
  out.otherSport = placesHtml(o2, "1001", sources).html + placeCardSpec(o2.places.find((p) => p.id === "venue:Q2"), ctx(o2)).sections.map((x) => x && x.html).join(""); }
out.noClubsTab = placesHtml(file, "1465", sources).html;
out.shared = html(placeCardSpec(byId("venue:Q2"), ctx()));
const evilV = JSON.parse(JSON.stringify(file));
const ev = evilV.places.find((p) => p.id === "venue:Q1");
ev.name = '<img src=x onerror=alert(1)>'; ev.clubs[0].name = '<script>alert(2)</script>'; evilV.leagues[0].name = '"><svg onload=alert(3)>'; evilV.leagues[0].note_pl = '"><b onmouseover=alert(4)>';
out.evilClubsCard = html(placeCardSpec(ev, ctx(evilV))); out.evilClubsTab = placesHtml(evilV, "1001", sources).html;
const logos = { notice: { text: "Logos are trademarks of their owners.", text_pl: "Logotypy są znakami towarowymi ich właścicieli." },
  logos: { QA: { file: "club_logos/Q1.png", origin: "commons", license: "CC BY-SA 4.0", author: "<b>Autor</b>", page_url: "https://commons.wikimedia.org/wiki/File:X.png" },
    QB: { file: "club_logos/Q2.png", origin: "website", license: null, author: null, page_url: "https://basket.example/" },
    QC: { file: "https://evil.example/x.png", page_url: "javascript:alert(1)" } } };
out.logoTab = placesHtml(file, "1001", sources, logos).html;
out.logoCard = html(placeCardSpec(byId("venue:Q1"), { ...ctx(), logos }));
out.logoCardNone = html(placeCardSpec(byId("venue:Q2"), { ...ctx(), logos }));
out.credits = clubLogoCredits({ logos: {
  Q1: { file: "club_logos/Q1.png", origin: "commons", license: "CC0", author: "https://i.example/originals/2f/x.png", page_url: "https://commons.wikimedia.org/wiki/File:A.png" },
  Q2: { file: "club_logos/Q2.png", origin: "commons", license: "Public domain", author: "Unknown author Unknown author", page_url: "https://commons.wikimedia.org/wiki/File:B.png" } } },
  [{ qid: "Q1", name: "A" }, { qid: "Q2", name: "B" }, { qid: "Q1", name: "A" }, { qid: "Q9", name: "C" }]);
out.logoSrc = [clubLogoSrc(logos, "QA"), clubLogoSrc(logos, "QC"), clubLogoSrc(logos, "QZ"), clubLogoSrc(null, "QA"),
  clubLogoSrc({ logos: { QA: { file: "club_logos/../x.png" } } }, "QA"), clubLogoSrc({ logos: { QA: { file: "logos/1234567890.png" } } }, "QA")];
out.tabEmpty = placesHtml(file, "9999").html;
out.tabNoFile = placesHtml(null, "1001");
out.tabEvil = placesHtml(evil, "1465").html;
setLang("en");
out.gminaEn = html(placeCardSpec(byId("coal_plant:belchatow"), ctx()));
out.gminaTabEn = placesHtml(file, "1001", sources).html;
out.tabEn = placesHtml(file, "1001").html;
out.tabEmptyEn = placesHtml(file, "9999").html;
out.enQuoteMissing = html(placeCardSpec(byId("airport:EPWA"), ctx())).includes("pc-quote");
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PlaceCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        cls.o = json.loads(r.stdout.replace("\u00a0", " "))

    def test_card_shows_figures_with_year_and_a_source_link(self):
        h = self.o["plSpec"]["html"]
        self.assertEqual(self.o["plSpec"]["title"], "Warszawa Chopin")
        self.assertEqual(self.o["plSpec"]["kind"], "Lotnisko")
        self.assertIn("Pasażerowie", h)
        self.assertIn("24 088 535", h)
        self.assertIn("146 016 t", h)
        self.assertIn("2025", h)
        self.assertIn('class="src-link" data-src="pl_gus_transport"', h)
        self.assertIn("Lotnisko w Warszawie.", h)
        self.assertNotIn("An airport in Warsaw.", h)
        self.assertEqual(self.o["plSpec"]["sub"], "Gmina Warszawa")

    def test_english_card_uses_english_texts(self):
        h = self.o["enSpec"]["html"]
        self.assertEqual(self.o["enSpec"]["kind"], "Airport")
        self.assertIn("An airport in Warsaw.", h)
        self.assertIn("Passengers", h)
        self.assertIn("24,088,535", h)
        self.assertIn("Show powiat", h)
        self.assertIn("Warsaw Chopin Airport", "".join(re.findall(r'href="([^"]+)"', h)).replace("_", " ").replace("%20", " "))

    def test_figures_are_capped_and_estimates_marked(self):
        self.assertEqual(self.o["figures"][0], "24 088 535")
        self.assertEqual(self.o["figures"][2], "5 298 MW")
        self.assertTrue(self.o["figures"][1].startswith("≈ 12"))
        self.assertTrue(self.o["figures"][1].endswith(" MW"))
        self.assertEqual(self.o["figures"][3:], ["", "", ""])
        self.assertIn("≈", self.o["wind"])

    def test_hostile_texts_stay_text(self):
        h = self.o["evil"]
        for bad in ("<img", "<script", "<svg", "<b onmouse", "<b>", "<i>", "<u>", "<x", "onerror=alert(6)>"):
            self.assertNotIn(bad, h, bad)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", h)
        self.assertIn("&lt;img src=x onerror=alert(6)&gt;", h)
        self.assertNotIn("javascript:", h)
        self.assertNotIn("Q1&lt;script", h)
        self.assertNotIn("wikidata.org", h)
        self.assertNotIn("<img", self.o["tabEvil"])

    def test_only_http_links_pass_and_all_open_safely(self):
        self.assertEqual(self.o["hrefs"], ["https://example.org/a?x=1&y=2", "http://example.org/", "", "", "", "", "", "", "", ""])
        self.assertEqual(self.o["wikiHref"][0], "https://pl.wikipedia.org/wiki/Port_lotniczy_Warszawa-Ok%C4%99cie")
        self.assertEqual(self.o["wikiHref"][1], "https://en.wikipedia.org/wiki/A%2FB_%3Fx")
        self.assertEqual(self.o["wikiHref"][2:], ["", "", ""])
        h = self.o["plSpec"]["html"]
        for a in re.findall(r"<a [^>]*>", h):
            self.assertIn('target="_blank"', a)
            self.assertIn('rel="noopener"', a)
            self.assertRegex(a, r'href="https?://')
        self.assertIn("https://www.wikidata.org/wiki/Q123", h)
        self.assertIn("https://www.lotnisko-chopina.pl/", h)

    def test_wikipedia_quote_block(self):
        h = self.o["plSpec"]["html"]
        self.assertIn("Z Wikipedii", self.o["plSpec"]["sections"])
        self.assertIn('<blockquote class="pc-quote" lang="pl">Port lotniczy w Warszawie.</blockquote>', h)
        self.assertIn('href="https://pl.wikipedia.org/w/index.php?title=Port_lotniczy_Warszawa-Ok%C4%99cie&amp;oldid=123"', h)
        self.assertIn(">Port lotniczy Warszawa-Okęcie</a>", h)
        self.assertIn('href="https://creativecommons.org/licenses/by-sa/4.0/"', h)
        self.assertIn("CC BY-SA 4.0", h)
        self.assertIn("autorzy: współtwórcy artykułu", h)

    def test_a_missing_quote_hides_the_block_cleanly(self):
        self.assertFalse(self.o["enQuoteMissing"])
        self.assertNotIn("From Wikipedia", self.o["enSpec"]["sections"])
        self.assertFalse(self.o["noWiki"])
        self.assertEqual(self.o["badQuoteUrls"], [False] * 5)
        self.assertNotIn("pc-quote", self.o["bare"])
        self.assertNotIn("pc-links", self.o["bare"])
        self.assertNotIn("pc-figs", self.o["bare"])
        self.assertNotIn("null", self.o["bare"])
        self.assertEqual([s for s in self.o["bareSections"] if s], [])

    def test_the_year_is_not_printed_twice(self):
        self.assertIn("2019 · ", self.o["plant"])
        self.assertNotIn("2025 · Lotniska i porty morskie, 2025", self.o["yearDup"])
        self.assertIn("Lotniska i porty morskie, 2025", self.o["yearDup"])
        self.assertEqual(self.o["yearDup"].count("2025"), 1)

    def test_figures_without_links_still_name_their_source(self):
        h = self.o["plant"]
        self.assertIn("Moc", h)
        self.assertIn("5 298 MW", h)
        self.assertIn("2019", h)
        self.assertIn('data-src="jrc_ppdb"', h)
        self.assertIn("Źródło danych:", h)
        self.assertNotIn("Wikipedia", h)
        self.assertIn("środek gminy", self.o["wind"])

    def test_lookup_by_layer_ref_and_kind(self):
        self.assertEqual(self.o["find"], ["airport:EPWA", "port:EPWA", "airport:EPWA", "coal_plant:belchatow", None, "unesco:33", None])

    def test_places_tab_lists_the_powiats_places_by_group(self):
        self.assertEqual(self.o["rows"], [["energy", ["coal_plant:belchatow", "wind:slug"]], ["landmarks", ["unesco:33", "landmark:Q1"]]])
        self.assertEqual(self.o["tabOrder"], ["coal_plant:belchatow", "wind:slug", "unesco:33", "landmark:Q1", "venue:Q1", "venue:Q1", "venue:Q2", "venue:Q2"])
        h = self.o["tab"]
        self.assertIn("Energia", h)
        self.assertEqual(h.count('class="cv-place"'), 4)
        self.assertIn("Charakterystyczne budynki", h)
        self.assertIn("Ratusz Testowy", h)
        self.assertNotIn('cv-place-c">Charakterystyczny budynek', h)
        self.assertIn('Ratusz Testowy<small class="cv-place-c">Gmina Kleszczów</small>', h)
        self.assertNotIn('Ratusz w Kleszczów<small', self.o["landmarkHolds"])
        self.assertEqual(h.count('cv-place-n">Test UNESCO'), 1)
        self.assertIn('data-place="0"', h)
        self.assertIn('data-place="3"', h)
        self.assertIn("5 298 MW", h)
        self.assertIn("<small>Moc 2019</small>", h)
        self.assertIn("6 miejsc", h)
        self.assertIn("Elektrownia węglowa", h)
        self.assertIn("6 places", self.o["tabEn"])
        self.assertIn("Energy", self.o["tabEn"])

    def test_card_gmina_section_numbers_rule_and_neighbours(self):
        h = self.o["gmina"]["pl"]
        self.assertIn("Gmina", self.o["gmina"]["sections"])
        self.assertIn("Podatek od nieruchomości: 45,6% dochodów gminy (mediana gmin: 7,8%)", h)
        self.assertIn("Opłata eksploatacyjna: 4,8% dochodów gminy (mediana wśród 1 266 gmin, które ją dostają: 0,06%)", h)
        self.assertIn("2025", h)
        self.assertIn('data-src="pl_mf_jst"', h)
        self.assertIn("<summary>Reguła</summary>", h)
        self.assertIn("Dochody to kolumna R4", h)
        self.assertIn(">Ratusz Testowy (charakterystyczny budynek)</button>", h)
        self.assertIn('data-place-id="unesco:33"', h)
        self.assertIn('data-place-id="landmark:Q1"', h)
        self.assertNotIn('data-place-id="coal_plant:belchatow"', h)
        en = self.o["gminaEn"]
        self.assertIn("Property tax: 45.6% of the gmina&#39;s revenue (median of gminas: 7.8%)", en)
        self.assertIn("Revenue is column R4", en)
        self.assertIn("median among the 1,266 gminas that receive it: 0.06%", en)
        self.assertIn(">Test UNESCO (UNESCO site)</button>", en)
        self.assertIn("In the gmina:", en)

    def test_fee_median_count_follows_the_polish_plural_rule(self):
        self.assertEqual(self.o["pluralGminas"], ["1 gminy", "2 gmin", "4 gmin", "5 gmin", "12 gmin", "14 gmin", "22 gmin", "24 gmin", "112 gmin", "1 266 gmin"])

    def test_card_gmina_section_hides_without_a_flag_or_a_gmina(self):
        for key in ("gminaOff", "gminaNone", "gminaFlagsOff"):
            self.assertNotIn("pc-gline", self.o[key], key)
            self.assertNotIn("Reguła", self.o[key], key)

    def test_tab_gmina_row(self):
        self.assertEqual(self.o["gminaPlaces"], ["coal_plant:belchatow"])
        h = self.o["tab"]
        self.assertIn("Gmina Kleszczów: podatek od nieruchomości 45,6% dochodów (mediana 7,8%)", h)
        self.assertIn("Gmina Kleszczów: opłata eksploatacyjna 4,8% dochodów (mediana wśród 1 266 gmin, które ją dostają: 0,06%)", h)
        self.assertNotIn("Cicha", h)
        self.assertLess(h.index("Dochody gmin"), h.index("Energia"))
        self.assertIn("Gmina Kleszczów: property tax 45.6% of revenue (median 7.8%)", self.o["gminaTabEn"])

    def test_a_landmark_has_a_card_without_a_layer(self):
        c = self.o["landmarkCard"]
        self.assertEqual((c["title"], c["kind"]), ("Ratusz Testowy", "Charakterystyczny budynek"))
        self.assertIn("Wikipedia PL", c["html"])
        self.assertIn("Gmina Kleszczów", c["html"])

    def test_no_wording_that_implies_a_cause(self):
        words = re.compile(r"dzięki|because|płaci|pays|zawdzięcza|due to|z powodu|wskutek|owing", re.I)
        for f in ("places-pl.js", "places-en.js", "city-pl.js", "city-en.js"):
            text = (ROOT / "web/js/i18n" / f).read_text(encoding="utf-8")
            for line in text.splitlines():
                if "gmina" in line.lower() and ("places" in line or "place." in line):
                    self.assertIsNone(words.search(line), line)

    def test_clubs_sub_section_rows_in_order_with_sport_league_venue_and_capacity(self):
        h = self.o["tab"]
        self.assertIn('Kluby <span class="muted">(4)</span>', h)
        order = [h.index(x) for x in ("Skra Testowa", "Basket Testowy", "Klub Testowy<", "Klub Testowy (hokej)")]
        self.assertEqual(order, sorted(order))
        self.assertIn("siatkówka · PlusLiga", h)
        self.assertIn("koszykówka", h)
        self.assertIn("Hala Testowa", h)
        self.assertIn("2 900", h)
        self.assertIn("<small>pojemność 2019</small>", h)
        self.assertIn("piłka nożna", h)
        self.assertIn("hokej", h)
        self.assertEqual(h.count("cv-club"), 4)
        self.assertIn("Clubs", self.o["clubsEn"])
        self.assertIn("volleyball · PlusLiga", self.o["clubsEn"])
        self.assertIn("<small>capacity 2019</small>", self.o["clubsEn"])

    def test_a_multi_sport_club_shows_no_sport_label(self):
        self.assertNotIn(">sport<", self.o["otherSport"])
        self.assertIn("Klub Wielosekcyjny", self.o["otherSport"])

    def test_no_clubs_no_sub_section(self):
        self.assertNotIn("Kluby", self.o["noClubsTab"])
        self.assertNotIn("cv-club", self.o["noClubsTab"])
        self.assertNotIn("Kluby", self.o["tabEmpty"])

    def test_venue_card_lists_every_club_with_league_note_capacity_and_year_opened(self):
        h = self.o["venuePl"]
        self.assertIn("Kluby", self.o["venueSections"])
        self.assertIn("Obiekt sportowy", h)
        self.assertIn("Pojemność (Wikidane)", h)
        self.assertIn("2 900", h)
        self.assertIn("2019", h)
        self.assertIn("Rok otwarcia", h)
        self.assertIn("2009", h)
        for c in ("Skra Testowa", "Basket Testowy"):
            self.assertIn(c, h)
        self.assertIn("siatkówka · PlusLiga", h)
        self.assertIn("Najwyższa męska liga siatkówki.", h)
        self.assertIn('title="Najwyższa męska liga siatkówki."', h)
        self.assertIn("Klub Testowy", self.o["shared"])
        self.assertIn("Klub Testowy (hokej)", self.o["shared"])
        self.assertIn("hokej", self.o["shared"])
        self.assertIn("Opened", self.o["venueEn"])
        self.assertIn("ice hockey", self.o["venueEn"] + self.o["shared"] + self.o["clubsEn"])

    def test_a_club_logo_comes_only_from_our_folder_and_frames_every_row_of_its_list(self):
        self.assertEqual(self.o["logoSrc"], ["data/club_logos/Q1.png", "", "", "", "", ""])
        tab = self.o["logoTab"]
        self.assertEqual(tab.count('src="data/club_logos/Q1.png"'), 1)
        self.assertEqual(tab.count('src="data/club_logos/Q2.png"'), 1)
        self.assertEqual(tab.count('class="club-frame"'), 4)
        self.assertIn('Źródła logotypów: <a href="https://commons.wikimedia.org/wiki/File:X.png" target="_blank" rel="noopener">Skra Testowa</a> '
                      '(Wikimedia Commons, CC BY-SA 4.0, &lt;b&gt;Autor&lt;/b&gt;); '
                      '<a href="https://basket.example/" target="_blank" rel="noopener">Basket Testowy</a> (strona klubu). '
                      'Pliki przeskalowane i zapisane jako PNG.', tab)
        self.assertEqual(self.o["credits"], 'Źródła logotypów: <a href="https://commons.wikimedia.org/wiki/File:A.png" target="_blank" rel="noopener">A</a> '
                         '(Wikimedia Commons, CC0); <a href="https://commons.wikimedia.org/wiki/File:B.png" target="_blank" rel="noopener">B</a> '
                         '(Wikimedia Commons, Public domain). Pliki przeskalowane i zapisane jako PNG.')
        self.assertIn("Źródła logotypów:", self.o["logoCard"])
        self.assertNotIn("Źródła logotypów", self.o["tab"])
        self.assertIn("Logotypy są znakami towarowymi ich właścicieli.", tab)
        self.assertNotIn("club-frame", self.o["tab"])
        self.assertNotIn("znakami towarowymi", self.o["tab"])
        for h in (tab, self.o["logoCard"], self.o["logoCardNone"]):
            self.assertNotIn("evil.example", h)
            self.assertNotIn("javascript:", h)
        card = self.o["logoCard"]
        self.assertIn('href="https://commons.wikimedia.org/wiki/File:X.png" target="_blank" rel="noopener" title="Źródło logo: Skra Testowa"', card)
        self.assertEqual(card.count("club-frame"), 2)
        self.assertEqual(card.count("<a class=\"club-frame\""), 2)
        self.assertIn("Logotypy są znakami towarowymi", card)
        self.assertNotIn("club-frame", self.o["logoCardNone"])

    def test_club_texts_are_escaped(self):
        for key in ("evilClubsCard", "evilClubsTab"):
            h = self.o[key]
            for bad in ("<img", "<script", "<svg", "<b onmouse", '"><svg', '"><b '):
                self.assertNotIn(bad, h, f"{key}: {bad}")
        self.assertIn("&lt;script&gt;alert(2)&lt;/script&gt;", self.o["evilClubsCard"])

    def test_places_tab_empty_and_missing_file(self):
        self.assertEqual(self.o["rowsNone"], [])
        self.assertEqual(self.o["rowsNull"], [])
        self.assertIn("nie ma miejsc", self.o["tabEmpty"])
        self.assertIn("no places", self.o["tabEmptyEn"])
        self.assertEqual(self.o["tabNoFile"], {"html": "", "places": [], "gminaPlaces": []})


PL_SCRIPT = """
import { setLang } from "./web/js/i18n.js";
import { placeCardSpec } from "./web/js/ui/placeCard.js";
import { placesHtml } from "./web/js/ext/cityView/places.js";
const file = {
  groups: [{ id: "energy", name: "Energy", name_pl: "Energia" }],
  categories: [{ id: "solar", group: "energy", name: "Solar farms", name_pl: "Farmy fotowoltaiczne" }],
  places: [{ id: "solar:x", category: "solar", layer: "resources", ref: 1, name: "Solar farms, gmina X", name_pl: "Farmy fotowoltaiczne, gmina X",
    city: "1001", gmina_name: "X", point: "gmina_centre", text: "Seven installations.", text_pl: "Siedem instalacji.",
    figures: [{ key: "capacity", label: "Installed capacity", label_pl: "Moc zainstalowana", value: 57.1, unit: "MW", unit_pl: "MW", year: 2026, source: "x" }],
    links: {} }],
};
const html = (spec) => [spec.title, spec.kindLabel, spec.sub, ...spec.sections.filter(Boolean).map((x) => x.html)].join("|");
const out = {};
for (const l of ["pl", "en"]) {
  setLang(l);
  out[l] = { card: html(placeCardSpec(file.places[0], { file, powiatLabel: () => "P" })), tab: placesHtml(file, "1001").html };
}
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PolishNamesTests(unittest.TestCase):
    def test_polish_ui_never_shows_the_english_name_label_or_category(self):
        r = subprocess.run(["node", "--input-type=module", "-e", PL_SCRIPT], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        for part in ("card", "tab"):
            pl = o["pl"][part]
            for en in ("Solar farms", "Installed capacity", "Energy"):
                self.assertNotIn(en, pl, f"{part}: {en}")
            self.assertIn("Farmy fotowoltaiczne", pl)
        self.assertIn("Moc zainstalowana", o["pl"]["card"])
        self.assertIn("Energia", o["pl"]["tab"])
        self.assertIn("Solar farms, gmina X", o["en"]["card"])
        self.assertIn("Solar farms, gmina X", o["en"]["tab"])
        self.assertNotIn("Farmy", o["en"]["card"] + o["en"]["tab"])


RES_SCRIPT = """
import { readFileSync } from "node:fs";
import { setLang } from "./web/js/i18n.js";
import { field } from "./web/js/ext/cityView/fmt.js";
import { dataText } from "./web/js/ui/tx.js";
const items = JSON.parse(readFileSync("web/data/resources.json", "utf8")).items;
const out = {};
for (const l of ["pl", "en"]) {
  setLang(l);
  out[l] = items.filter((it) => /farms/.test(it.name)).map((it) => [field(it, "name"), dataText(it, "name")]);
}
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ResourceNameTests(unittest.TestCase):
    def test_resource_names_follow_the_ui_language_everywhere(self):
        r = subprocess.run(["node", "--input-type=module", "-e", RES_SCRIPT], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        self.assertTrue(o["pl"])
        for pair in o["pl"]:
            for name in pair:
                self.assertNotRegex(name, r"Solar farms|Wind farms")
        self.assertTrue(all("farms" in a for a, _ in o["en"]))
        for f, bad in (("ext/cityView/screen.js", r"s\.item\.name"), ("ext/cityView/mapLayer.js", r"top\.item\.name"),
                       ("ui/tooltip.js", r"esc\(it\.name"), ("ext/advisors/views/energy.js", r"\.\.\.it, idx: i")):
            self.assertNotRegex((ROOT / "web/js" / f).read_text(encoding="utf-8"), bad, f)


CTRL_SCRIPT = """
import { installPlaceCard, placeCardSpec } from "./web/js/ui/placeCard.js";
import { setLang } from "./web/js/i18n.js";
const calls = [];
const mk = (loadData) => ({ loadData, data: { resources: { items: [] }, sources: [] }, cityById: new Map(), state: {}, mode: null,
  selectCity: (c) => calls.push(["city", c]), selectState: (i) => calls.push(["state", i]), clearSelection: () => calls.push(["clear"]) });
const item = { kind: "port", data: { id: "nowhere" } };
const ev = { city: "C", state: 3 };
const out = {};
const tick = () => new Promise((r) => setTimeout(r, 20));
let a = mk(() => Promise.reject(new Error("x")));
let pc = installPlaceCard(a);
out.failTaken = pc.openForItem("hubs", item, ev); await tick(); out.failCalls = calls.splice(0);
a = mk(async (n) => (n === "places" ? { places: [] } : null)); pc = installPlaceCard(a);
out.missTaken = pc.openForItem("hubs", item, ev); await tick(); out.missCalls = calls.splice(0);
out.laterTaken = pc.openForItem("hubs", item, ev); out.laterCalls = calls.splice(0);
a = mk(async () => null); pc = installPlaceCard(a);
pc.openForItem("hubs", item, ev); await tick(); calls.splice(0);
out.noFile = [pc.usable, pc.openForItem("hubs", item, ev)];
a = mk(async () => null); pc = installPlaceCard(a); pc.openForItem("hubs", item, { city: null, state: 3 }); await tick(); out.stateCalls = calls.splice(0);
setLang("pl");
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ControllerTests(unittest.TestCase):
    def test_a_click_before_the_files_load_is_never_lost(self):
        r = subprocess.run(["node", "--input-type=module", "-e", CTRL_SCRIPT], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        self.assertTrue(o["failTaken"])
        self.assertEqual(o["failCalls"], [["city", "C"]])
        self.assertTrue(o["missTaken"])
        self.assertEqual(o["missCalls"], [["city", "C"]])
        self.assertFalse(o["laterTaken"])
        self.assertEqual(o["laterCalls"], [])
        self.assertEqual(o["noFile"], [False, False])
        self.assertEqual(o["stateCalls"], [["state", 3]])

    def test_escape_closes_the_card_before_the_mode_and_the_card_goes_with_the_view(self):
        main = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        self.assertLess(main.index("app.placeCard?.close()"), main.index("modes.escape()"))
        self.assertIn('app.on("mode", (m) => { if (!m?.name) placeCard.close(); })', (ROOT / "web/js/ext/layers/index.js").read_text(encoding="utf-8"))
        self.assertIn("setTimeout(() => placeCard.prefetch(), 150)", (ROOT / "web/js/ext/layers/index.js").read_text(encoding="utf-8"))


class LoadTriggerTests(unittest.TestCase):
    def test_the_tab_loads_places_only_when_shown_or_pressed(self):
        src = (ROOT / "web/js/ext/cityView/screen.js").read_text(encoding="utf-8")
        self.assertEqual(src.count('loadData?.("places")'), 1)
        body = src[src.index("const loadPlaces"):src.index("pTab?.addEventListener")]
        self.assertIn('loadData?.("places")', body)
        self.assertIn('pTab?.addEventListener("click", loadPlaces)', src)
        self.assertIn("new IntersectionObserver", src)
        self.assertNotIn('id === "places" ? " hidden"', src)

    def test_wiki_quotes_load_with_a_card_and_touch_prefetch_starts_on_pointerdown(self):
        layers = (ROOT / "web/js/ext/layers/index.js").read_text(encoding="utf-8")
        self.assertIn('addEventListener("pointerdown"', layers)
        self.assertIn('e.pointerType !== "touch"', layers)
        self.assertIn("placeCard.prefetch()", layers)
        self.assertNotIn('"places_wiki"', (ROOT / "web/js/ext/cityView/screen.js").read_text(encoding="utf-8"))

    def test_nothing_loads_until_asked(self):
        script = """
import { installPlaceCard } from "./web/js/ui/placeCard.js";
const asked = [];
const app = { loadData: async (n) => { asked.push(n); return null; }, data: {}, state: {} };
const pc = installPlaceCard(app);
const out = { atInstall: asked.splice(0) };
pc.prefetch(); await new Promise((r) => setTimeout(r, 10));
out.atPrefetch = asked.slice().sort();
console.log(JSON.stringify(out));
"""
        r = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        self.assertEqual(o["atInstall"], [])
        self.assertEqual(o["atPrefetch"], ["club_logos", "places", "places_wiki"])


class WiringTests(unittest.TestCase):
    def test_card_loads_nothing_from_other_hosts_and_writes_no_inline_code(self):
        src = (ROOT / "web/js/ui/placeCard.js").read_text(encoding="utf-8")
        hosts = set(re.findall(r"https?://([a-z0-9.${}\-]+)", src))
        self.assertLessEqual(hosts, {"${lng}.wikipedia.org", "www.wikidata.org"})
        self.assertNotRegex(src, r"\bfetch\(|new Image|<script|<style|XMLHttpRequest|eval\(")
        self.assertEqual(re.findall(r"<img[^>]*>", src), ['<img class="club-logo" src="${esc(src)}" alt="" loading="lazy" width="36" height="36">'])
        self.assertIn("const src = clubLogoSrc(logos, club?.qid);", src)
        page = (ROOT / "web/index.html").read_text(encoding="utf-8")
        self.assertIn("css/places.css", page)
        self.assertNotRegex(page, r"<style|\sstyle=|\sonclick=|<script(?![^>]*\bsrc=)")

    def test_dictionaries_carry_the_same_keys(self):
        def keys(name):
            return set(re.findall(r'^  "([a-zA-Z0-9_.]+)":', (ROOT / "web/js/i18n" / name).read_text(encoding="utf-8"), re.M))

        self.assertEqual(keys("places-pl.js"), keys("places-en.js"))
        for k in ("cv.tab.places", "cv.places.empty", "cv.places.lead", "cv.places.title"):
            self.assertIn(k, keys("city-pl.js"))
            self.assertIn(k, keys("city-en.js"))


class RenameTests(unittest.TestCase):
    PL = re.compile(r"[Ww]idok(?:u|iem|owi)? miasta", re.I)
    EN = re.compile(r"\bCity[ -][Vv]iew\b")

    def files(self):
        out = sorted((ROOT / "web/js/i18n").glob("*.js")) + sorted((ROOT / "web/dev/cards").glob("*.mjs"))
        out += sorted((ROOT / "web/dev/cards").glob("*.js")) + [ROOT / "web/index.html"] + sorted((ROOT / "web/js").rglob("*.js"))
        return out

    def test_no_old_name_in_strings_comments_or_pages(self):
        bad = []
        for f in self.files():
            for no, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if self.PL.search(line) or self.EN.search(line):
                    bad.append(f"{f.relative_to(ROOT)}:{no}")
        self.assertEqual(bad, [])

    def test_new_names_are_in_both_languages(self):
        pl = (ROOT / "web/js/i18n/city-pl.js").read_text(encoding="utf-8")
        en = (ROOT / "web/js/i18n/city-en.js").read_text(encoding="utf-8")
        self.assertIn('"cv.open": "Otwórz widok powiatu"', pl)
        self.assertIn("w Widoku powiatu", pl)
        self.assertIn("Zamknij Widok powiatu (Esc)", pl)
        self.assertIn('"cv.open": "Open Powiat View"', en)
        self.assertIn("Close the Powiat View (Esc)", en)


if __name__ == "__main__":
    unittest.main()
