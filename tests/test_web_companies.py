from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { setLang } from "./web/js/i18n.js";
import * as mod from "./web/js/ui/companies.js";
import PL from "./web/js/i18n/companies-pl.js";
import EN from "./web/js/i18n/companies-en.js";

const { sectionCompanies, sectionCompaniesHtml, companiesNoteHtml, companiesMethodHtml, noCompanies, sizeClassesHtml, showMoreCompanies } = mod;

const file = {
  version: 1,
  year: 2025,
  sources: ["pl_mf_cit", "pl_mf_wl", "pl_krs_pkd", "pl_gus_podmioty"],
  note: "Head counts are not published; listed are CIT taxpayers seated here.",
  note_pl: "Liczba pracowników nie jest publikowana; pokazano podatników CIT z siedzibą w powiecie.",
  size_classes: {
    year: 2025,
    source: "pl_gus_podmioty",
    bands: [
      { id: "0_9", label: "0–9", label_pl: "0–9" },
      { id: "10_49", label: "10–49", label_pl: "10–49" },
      { id: "50_249", label: "50–249", label_pl: "50–249" },
      { id: "250_999", label: "250–999", label_pl: "250–999" },
      { id: "1000_plus", label: "1,000+", label_pl: "1000+" },
    ],
    rule: "REGON entities by declared size class.",
    rule_pl: "Podmioty REGON według deklarowanej klasy wielkości.",
  },
  cities: {
    "1465": {
      sections: {
        "C": {
          n: 4,
          top: [
            { nip: "1111111111", name: "ALFA PRODUKCJA SPÓŁKA AKCYJNA", pkd: "26.30.Z", revenue: 1200000000, tax_due: 50000000 },
            { nip: "2222222222", name: "BETA SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ", pkd: "25.11.Z", revenue: 450000000, tax_due: 0 },
            { nip: "3333333333", name: "GAMMA SPÓŁKA KOMANDYTOWA", pkd: "28.99.Z", revenue: null, tax_due: null },
            { nip: "4444444444", name: "DELTA S.A.", pkd: "10.11.Z", revenue: 210000000, tax_due: 1000000 },
          ],
        },
        "D": {
          n: 1,
          top: [
            { nip: "5555555555", name: "ENERGIA POLSKA SPÓŁKA AKCYJNA", pkd: "35.11.Z", revenue: 900000000, tax_due: 10000000 },
          ],
        },
      },
      unclassified: 0,
      sizes: { "0_9": 583510, "10_49": 11925, "50_249": 2738, "250_999": 0, "1000_plus": null },
    },
    "0201": { sections: {}, unclassified: 0 },
    "1802": { sections: {}, unclassified: 1 },
  },
};

const logos = {
  notice: { text: "Logos are trademarks.", text_pl: "Logotypy są znakami towarowymi." },
  logos: {
    "1111111111": { file: "logos/1111111111.png", page_url: "https://commons.wikimedia.org/wiki/File:Alfa.png" },
    "2222222222": { file: "https://evil.example/x.png", page_url: "javascript:alert(1)" },
    "3333333333": { file: "logos/../etc/passwd", page_url: "https://ok.example/" },
  },
};

const sources = [
  { id: "pl_mf_cit", title: "Individual CIT", title_pl: "Podatnicy CIT", homepage: "https://www.gov.pl/web/finanse/indywidualne-dane-podatnikow-cit" },
  { id: "pl_mf_wl", title: "VAT white list", title_pl: "Biała lista VAT", homepage: "https://www.gov.pl/web/kas/api-wykazu-podatnikow-vat" },
  { id: "pl_krs_pkd", title: "KRS Open API", title_pl: "Otwarte API KRS", homepage: "https://prs.ms.gov.pl/krs/open-api" },
  { id: "pl_gus_podmioty", title: "REGON size classes", title_pl: "Podmioty REGON wg klas", homepage: "https://bdl.stat.gov.pl/" },
];

const out = {
  keysPl: Object.keys(PL).sort(),
  keysEn: Object.keys(EN).sort(),
  exports: Object.keys(mod).sort(),
  lookupHit: sectionCompanies(file, "1465", "C"),
  lookupEmpty: [
    sectionCompanies(file, "1465", "A"),
    sectionCompanies(file, "0201", "C"),
    sectionCompanies(file, "9999", "C"),
    sectionCompanies(null, "1465", "C"),
  ],
};

setLang("pl");
out.plMany = sectionCompaniesHtml(file, "1465", "C", logos);
out.plOne = sectionCompaniesHtml(file, "1465", "D", logos);
out.plEmpty = sectionCompaniesHtml(file, "0201", "C", logos);
out.plNoLogos = sectionCompaniesHtml(file, "1465", "C", null);
out.plNote = companiesNoteHtml(file, sources);
out.plNoteNoSrc = companiesNoteHtml(file, null);
out.plSizes = sizeClassesHtml(file, "1465", sources);
out.none = [noCompanies(file, "1465"), noCompanies(file, "0201"), noCompanies(file, "9999"), noCompanies(null, "1465"), noCompanies(file, "1802")];
out.plNoteNone = companiesNoteHtml(file, sources, { none: true });
const ruled = { ...file, rules: [{ id: "scope", source_id: "pl_mf_cit", text: "Rule <b>one</b>.", text_pl: "Zasada <b>pierwsza</b>." }, { id: "empty", text: "" }] };
out.plMethod = companiesMethodHtml(ruled, sources);
out.plMethodNone = [companiesMethodHtml(file, sources), companiesMethodHtml(null, sources)];
out.plSizesMissing = sizeClassesHtml(file, "0201", sources);

setLang("en");
out.enMany = sectionCompaniesHtml(file, "1465", "C", logos);
out.enOne = sectionCompaniesHtml(file, "1465", "D", logos);
out.enNote = companiesNoteHtml(file, sources);
out.enSizes = sizeClassesHtml(file, "1465", sources);

const evil = JSON.parse(JSON.stringify(file));
evil.note = '<script>alert(1)</script>';
evil.note_pl = '<img src=x onerror=alert(2)>';
evil.size_classes.rule_pl = '<img src=x onerror=alert(8)>';
evil.size_classes.bands[0].label_pl = '<script>alert(9)</script>';
evil.cities["1465"].sections.D.top[0].name = '<img src=x onerror=alert(3)> "BAD"';
evil.cities["1465"].sections.D.top[0].pkd = '"><svg onload=alert(4)>';
const evilLogos = {
  notice: { text: '<b onmouseover=alert(5)>trademark</b>', text_pl: '<b onmouseover=alert(5)>znak</b>' },
  logos: { "5555555555": { file: "logos/5555555555.png", page_url: "javascript:alert(6)" } },
};
const evilSources = [
  { id: "pl_mf_cit", title: '<i>Evil</i>', title_pl: '<i>Złe</i>', homepage: "javascript:alert(7)" },
  { id: "pl_gus_podmioty", title: '<i>BDL</i>', title_pl: '<i>BDL</i>', homepage: "javascript:alert(10)" },
];
setLang("pl");
out.evilSec = sectionCompaniesHtml(evil, "1465", "D", evilLogos);
out.evilNote = companiesNoteHtml(evil, evilSources);
out.evilSizes = sizeClassesHtml(evil, "1465", evilSources);
out.nullNote = companiesNoteHtml(null, sources);
out.nullSizes = sizeClassesHtml(null, "1465", sources);

setLang("en");
const fakeSec = (count) => {
  const rows = Array.from({ length: count }, () => ({ hidden: true }));
  const btn = { textContent: "", removed: false, remove() { this.removed = true; } };
  return { rows, btn, querySelectorAll: () => rows.filter((r) => r.hidden), querySelector: () => (btn.removed ? null : btn) };
};
const sec = fakeSec(45);
out.more = [showMoreCompanies(sec), sec.rows.filter((r) => !r.hidden).length, sec.btn.textContent];
out.more.push(showMoreCompanies(sec), showMoreCompanies(sec), sec.btn.removed, sec.rows.every((r) => !r.hidden));
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebCompaniesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        cls.o = json.loads(r.stdout)

    def test_dicts_match_and_exports_present(self):
        self.assertEqual(self.o["keysPl"], self.o["keysEn"])
        self.assertTrue(len(self.o["keysPl"]) >= 5)
        for fn in ("sectionCompanies", "sectionCompaniesHtml", "companiesNoteHtml", "sizeClassesHtml"):
            self.assertIn(fn, self.o["exports"])

    def test_lookup_returns_null_when_missing(self):
        self.assertEqual(self.o["lookupHit"]["n"], 4)
        self.assertEqual(self.o["lookupEmpty"], [None, None, None, None])
        self.assertEqual(self.o["plEmpty"], "")
        self.assertEqual(self.o["nullNote"], "")

    def test_polish_and_english_rendering(self):
        pl = self.o["plMany"]
        self.assertIn('<details class="co-sec" open>', pl)
        self.assertIn("Największe firmy z siedzibą tutaj (4)", pl)
        self.assertIn("ALFA PRODUKCJA S.A.", pl)
        self.assertIn("BETA sp. z o.o.", pl)
        self.assertIn("GAMMA sp.k.", pl)
        self.assertEqual(pl.count('<li class="co-row'), 4)
        self.assertEqual(pl.count(" hidden title="), 1)
        self.assertIn('hidden title="DELTA S.A. (PKD 10.11.Z)"', pl)
        self.assertIn('data-co-more>Pokaż więcej (jeszcze 1)</button>', pl)
        self.assertIn("1,2 mld zł", pl)
        self.assertIn(">–<", pl)
        self.assertNotIn("0 zł", pl)
        self.assertIn('src="data/logos/1111111111.png"', pl)
        self.assertIn("Logotypy są znakami towarowymi.", pl)
        self.assertNotIn("evil.example", pl)
        self.assertNotIn("etc/passwd", pl)
        self.assertNotIn("style=", pl)

        en = self.o["enMany"]
        self.assertIn("Largest companies seated here (4)", en)
        self.assertIn("Show more (1 left)", en)
        self.assertIn("PLN 1.2bn", en)
        self.assertIn("Logos are trademarks.", en)

        self.assertIn("Największa firma z siedzibą tutaj", self.o["plOne"])
        self.assertNotIn("więcej", self.o["plOne"])
        self.assertNotIn("data-co-more", self.o["plOne"])
        self.assertIn("Largest company seated here", self.o["enOne"])
        self.assertNotIn("more", self.o["enOne"])

        self.assertNotIn("co-logo-box", self.o["plNoLogos"])
        self.assertNotIn("co-notice", self.o["plNoLogos"])

    def test_show_more_reveals_twenty_at_a_time_then_drops_the_button(self):
        self.assertEqual(self.o["more"], [25, 20, "Show more (25 left)", 5, 0, True, True])
        screen = (ROOT / "web/js/ext/cityView/screen.js").read_text()
        self.assertIn('const more = e.target.closest("[data-co-more]");', screen)
        self.assertIn('if (more) showMoreCompanies(more.closest(".co-sec"));', screen)

    def test_note_with_source_links(self):
        pl = self.o["plNote"]
        self.assertIn("Liczba pracowników nie jest publikowana", pl)
        self.assertIn('class="src-link" data-src="pl_mf_cit"', pl)
        self.assertIn('class="src-link" data-src="pl_krs_pkd"', pl)
        self.assertIn("Otwarte API KRS", pl)
        self.assertNotIn("co-sources", self.o["plNoteNoSrc"])

        en = self.o["enNote"]
        self.assertIn("Head counts are not published", en)
        self.assertIn("KRS Open API", en)

    def test_a_powiat_without_a_listed_company_says_so(self):
        self.assertEqual(self.o["none"], [False, True, False, False, False])
        note = self.o["plNoteNone"]
        self.assertIn("Żadna firma z wykazu nie ma siedziby w tym powiecie.", note)
        self.assertIn("Liczba pracowników nie jest publikowana", note)
        self.assertNotIn("Żadna firma", self.o["plNote"])

    def test_rules_for_the_footer(self):
        m = self.o["plMethod"]
        self.assertIn("Firmy według branż (2025)", m)
        self.assertEqual(m.count("<li>"), 1)
        self.assertIn("Zasada &lt;b&gt;pierwsza&lt;/b&gt;.", m)
        self.assertIn("Podatnicy CIT", m)
        self.assertEqual(self.o["plMethodNone"], ["", ""])

    def test_size_classes_rendering(self):
        self.assertEqual(self.o["plSizesMissing"], "")
        self.assertEqual(self.o["nullSizes"], "")
        pl = self.o["plSizes"]
        self.assertIn("Podmioty REGON wg klas wielkości (2025)", pl)
        self.assertIn("583\u00a0510", pl)
        self.assertIn(">0<", pl)
        self.assertIn(">–<", pl)
        self.assertIn('data-src="pl_gus_podmioty"', pl)
        self.assertIn("Podmioty REGON według deklarowanej klasy wielkości.", pl)
        self.assertNotIn("style=", pl)

        en = self.o["enSizes"]
        self.assertIn("REGON entities by size class (2025)", en)
        self.assertIn("583,510", en)
        self.assertIn("1,000+", en)
        self.assertIn("REGON size classes", en)

    def test_hostile_data_stays_text(self):
        for html in (self.o["evilSec"], self.o["evilNote"], self.o["evilSizes"]):
            self.assertNotIn("<script", html)
            self.assertNotIn("<img src=x", html)
            self.assertNotIn("<svg", html)
            self.assertNotIn("<b onmouseover", html)
            self.assertNotIn("<i>", html)
            self.assertNotIn("javascript:", html)
        self.assertIn("&lt;img src=x onerror=alert(3)&gt;", self.o["evilSec"])
        self.assertIn("&lt;img src=x onerror=alert(2)&gt;", self.o["evilNote"])
        self.assertIn("&lt;i&gt;Złe&lt;/i&gt;", self.o["evilNote"])
        self.assertIn("&lt;img src=x onerror=alert(8)&gt;", self.o["evilSizes"])


if __name__ == "__main__":
    unittest.main()
