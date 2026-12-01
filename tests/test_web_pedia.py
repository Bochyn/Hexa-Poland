import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

try:
    from test_web_i18n import BANNED_LITERAL, DICT_SCRIPT, T_CALL, string_literals
except ImportError:
    from tests.test_web_i18n import BANNED_LITERAL, DICT_SCRIPT, T_CALL, string_literals

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "web/data"

BANNED = re.compile(r"Civilopedia|Civilization|\bCiv\b|Sid Meier|Firaxis|Take-Two|\b2K\b|\b[Cc]ount(?:y|ies)\b|\bACS\b|\bCensus\b|U\.S\.|United States|lower 48|\$")
FOOTER = {
    "pl": "Niezależny, niekomercyjny atlas danych. Inspirowany turowymi grami strategicznymi 4X; cała grafika i kod są oryginalne. "
          "Projekt nie jest powiązany z Take-Two Interactive, 2K ani Firaxis Games.",
    "en": "Independent, non-commercial data atlas. Inspired by turn-based 4X strategy games; all art and code are original. "
          "Not affiliated with or endorsed by Take-Two Interactive, 2K or Firaxis Games.",
}

SCRIPT = """
import { readFileSync } from "node:fs";
import { setLang } from "./web/js/i18n.js";
import PL from "./web/js/i18n/pedia-pl.js";
import EN from "./web/js/i18n/pedia-en.js";
const { buildPages, PAGE_IDS, resolvePage, almanacPage } = await import("./web/js/ui/pedia.js");
const rd = (f) => JSON.parse(readFileSync("./web/data/" + f + ".json", "utf8"));
const world = rd("world");
const data = {
  world, nation: rd("nation"), lenses: rd("lenses"), sources: rd("sources"), resources: rd("resources"), states: rd("states"),
  cities: rd("cities"), metros: rd("metros"), infrastructure: rd("infrastructure"), accuracy: rd("accuracy"), site: null,
};
const out = { dpl: PL, den: EN, ids: PAGE_IDS, alias: ["About this map", "Yields", "Sources", "nope"].map(resolvePage), pages: { pl: {}, en: {} }, bare: {} };
out.almanac = ["privacy", "sources", "Sources", "YIELDS", "nope", "", null, undefined].map(almanacPage);
for (const l of ["pl", "en"]) {
  setLang(l);
  const pages = buildPages(data);
  for (const id of PAGE_IDS) out.pages[l][id] = pages[id]();
}
setLang("pl");
const bare = buildPages({ world, nation: data.nation, lenses: data.lenses, sources: [] });
for (const id of PAGE_IDS) out.bare[id] = bare[id]();
const site = { privacy: { lead: "Counted <b>.", lead_pl: "Liczone.", sections: [{ title: "What", title_pl: "Co", text: "Views.", text_pl: "Odsłony." }] } };
out.sitePrivacy = {};
for (const l of ["pl", "en"]) { setLang(l); out.sitePrivacy[l] = buildPages({ ...data, site }).privacy(); }
out.privacyLoading = buildPages({ ...data, site: undefined }).privacy();
out.privacyEmpty = buildPages({ ...data, site: {} }).privacy();
const syn = (production) => {
  const nation = JSON.parse(JSON.stringify(data.nation));
  nation.nation.yields.production = production;
  const o = {};
  for (const l of ["pl", "en"]) { setLang(l); o[l] = buildPages({ ...data, nation, cities: [] }).Yields(); }
  return o;
};
const share = (await import("./web/js/i18n/share-pl.js")).default, shareEn = (await import("./web/js/i18n/share-en.js")).default;
const { t } = await import("./web/js/i18n.js");
const nCity = data.cities.filter((c) => c.tier === "city").length;
const { RANK_INDICATORS, RANK_MAX_PLACE, RANK_LINES } = await import("./web/js/app/share.js");
const rule = (l) => { setLang(l); return t("card.rankRule", { n: nCity, k: RANK_INDICATORS.length, m: RANK_MAX_PLACE, l: RANK_LINES }); };
out.rankRule = { pl: share["card.rankRule"] ? rule("pl") : "", en: shareEn["card.rankRule"] ? rule("en") : "" };
setLang("pl");
out.synth = { null: syn(null), value: syn(2400000) };
const { buildReport } = await import("./web/js/ui/yieldReport.js");
const keysIn = (html) => [...html.matchAll(/data-report-key="([^"]+)"/g)].map((m) => m[1]);
out.reportKeys = { pl: keysIn(out.pages.pl.Yields), en: keysIn(out.pages.en.Yields), noProduction: keysIn(out.synth.null.pl) };
out.reportBuilds = out.reportKeys.pl.map((k) => !!buildReport(k, { nation: data.nation, states: data.states, cities: data.cities, lenses: data.lenses.lenses }));
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebPediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.o = json.loads(r.stdout.replace("\u00a0", " "))
        r = subprocess.run(["node", "--input-type=module", "-e", DICT_SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.dicts = json.loads(r.stdout)

    def test_dictionaries_match_and_are_filled(self):
        pl, en = self.o["dpl"], self.o["den"]
        self.assertGreater(len(pl), 60)
        self.assertEqual(set(pl) - set(en), set())
        self.assertEqual(set(en) - set(pl), set())
        for d in (pl, en):
            for k, v in d.items():
                self.assertTrue(k.startswith("pedia."), k)
                self.assertTrue(isinstance(v, str) and v.strip(), k)
        for k in set(pl):
            self.assertEqual(sorted(re.findall(r"\{\w+\}", pl[k])), sorted(re.findall(r"\{\w+\}", en[k])), k)

    def test_dictionary_wording(self):
        for name in ("dpl", "den"):
            for k, v in self.o[name].items():
                self.assertIsNone(BANNED.search(v), f"{name}:{k}")

    def test_source_wording(self):
        src = (ROOT / "web/js/ui/pedia.js").read_text()
        for lit in string_literals(src):
            self.assertIsNone(BANNED_LITERAL.search(lit) or re.search(r"Civilopedia|Civilization|Sid Meier", lit), lit[:80])

    def test_used_keys_exist(self):
        src = (ROOT / "web/js/ui/pedia.js").read_text()
        for k in set(T_CALL.findall(src)):
            for lang in ("pl", "en"):
                self.assertIn(k, self.dicts[lang], f"{k} missing in {lang}")
        for k in set(re.findall(r'"(pedia\.[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*)"', src)):
            for lang in ("pl", "en"):
                self.assertIn(k, self.dicts[lang], f"{k} missing in {lang}")
        res = json.loads((DATA / "resources.json").read_text())
        for typ in res["types"]:
            self.assertIn(f"pedia.res.{typ['id']}", self.o["dpl"])
        for i in range(1, 4):
            self.assertIn(f"pedia.terrain.water.{i}", self.o["dpl"])
        for i in range(4):
            self.assertIn(f"pedia.terrain.relief.{i}", self.o["dpl"])
        for pid in self.o["ids"]:
            self.assertIn(f"pedia.nav.{pid}", self.o["dpl"])

    def test_page_ids_and_aliases(self):
        self.assertEqual(self.o["ids"], ["map", "division", "Yields", "lenses", "terrain", "resources", "Sources", "accuracy", "privacy"])
        self.assertEqual(self.o["alias"], ["map", "Yields", "Sources", "map"])

    def test_pages_render_clean(self):
        for lang, pages in self.o["pages"].items():
            for pid, html in pages.items():
                self.assertGreater(len(html), 400, f"{lang}:{pid}")
                self.assertNotRegex(html, r"NaN|undefined|\[object" if pid == "lenses" else r"NaN|undefined|\[object|null", f"{lang}:{pid}")
                text = html.replace(FOOTER[lang], "")
                body = re.sub(r"<[^>]+>", " ", text)
                if pid == "lenses" and lang == "en":
                    continue
                if pid != "Sources":
                    self.assertIsNone(BANNED.search(body), f"{lang}:{pid}: {BANNED.search(body)}")
                else:
                    self.assertNotRegex(body, r"Civilopedia|Civilization|\$", f"{lang}:{pid}")

    def test_accuracy_page_renders_the_nine_tests(self):
        acc = json.loads((DATA / "accuracy.json").read_text())
        self.assertEqual(len(acc["tests"]), 9)
        esc = lambda x: x.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;")
        for lang, sfx in (("pl", "_pl"), ("en", "")):
            html = self.o["pages"][lang]["accuracy"]
            self.assertEqual(html.count('class="acc-test"'), 9, lang)
            for tst in acc["tests"]:
                self.assertIn(f'data-test="{tst["id"]}"', html)
                self.assertIn(esc(tst["name" + sfx]), html, f"{lang}:{tst['id']}")
                self.assertIn(esc(tst["description" + sfx]), html, f"{lang}:{tst['id']}")
            self.assertIn(f'href="{acc["issues_url"]}"', html)
            self.assertIn(acc["version"] and str(acc["version"]), html)
        pl = self.o["pages"]["pl"]["accuracy"]
        for tst in acc["tests"]:
            self.assertNotIn(esc(tst["description"]), pl, tst["id"])
            for ex in tst["exceptions"][:3]:
                self.assertNotIn(esc(ex["reason"]), pl, tst["id"])
                self.assertIn(esc(ex["reason_pl"]), pl)
        self.assertTrue(self.o["bare"]["accuracy"])

    def test_rank_rule_only_when_the_share_text_exists(self):
        pl = self.o["pages"]["pl"]["division"]
        rule = self.o["rankRule"]["pl"]
        if rule:
            self.assertIn(rule.replace("&", "&amp;").replace("'", "&#39;"), pl)
        else:
            self.assertNotIn("card.rankRule", pl)

    def test_pages_without_optional_data(self):
        for pid, html in self.o["bare"].items():
            self.assertGreater(len(html), 100, pid)
            self.assertNotRegex(html, r"NaN|undefined|\[object", pid)

    def test_map_page_numbers_come_from_the_data(self):
        w = json.loads((DATA / "world.json").read_text())
        land = sum(1 for o in w["owner"] if o >= 0)
        pl = self.o["pages"]["pl"]["map"]
        en = self.o["pages"]["en"]["map"]
        g = w["grid"]
        self.assertIn(f"{g['cols']}×{g['rows']}", pl)
        self.assertIn(f"{land:,}".replace(",", " "), pl)
        self.assertIn(f"{land:,}", en)
        self.assertIn(FOOTER["pl"], pl)
        self.assertIn(FOOTER["en"], en)
        self.assertIn("Albers", pl)
        self.assertIn("19,3", pl)
        self.assertIn("19.3", en)

    def test_division_page(self):
        pl = self.o["pages"]["pl"]["division"]
        for s in ("2 479", "380", "66", "314", "55", "16", "37 242 958", "30.06.2026"):
            self.assertIn(s, pl, s)
        self.assertIn("37,242,958", self.o["pages"]["en"]["division"])
        self.assertIn("30 June 2026", self.o["pages"]["en"]["division"])
        self.assertIn("Warszawa", pl)

    def test_empty_yield_is_stated_not_zero(self):
        n = json.loads((DATA / "nation.json").read_text())
        pl = self.o["pages"]["pl"]["Yields"]
        self.assertIn("1,1 mln", pl)
        if n["nation"]["yields"]["production"] is not None:
            self.assertIn("4,2 mln", pl)
        self.assertIn("brak danych", self.o["synth"]["null"]["pl"])
        self.assertIn("no data", self.o["synth"]["null"]["en"])
        self.assertIn("2,4 mln", self.o["synth"]["value"]["pl"])
        self.assertNotIn("brak danych", self.o["synth"]["value"]["pl"].split("Gdy liczby brak")[0])

    def test_yields_page_opens_the_reports(self):
        keys = self.o["reportKeys"]
        self.assertGreaterEqual(len(keys["pl"]), 5)
        self.assertEqual(keys["pl"], keys["en"])
        self.assertTrue(all(self.o["reportBuilds"]), dict(zip(keys["pl"], self.o["reportBuilds"])))
        self.assertNotIn("production", keys["noProduction"])
        self.assertIn("Otwórz raport", self.o["pages"]["pl"]["Yields"])
        self.assertIn("Open the report", self.o["pages"]["en"]["Yields"])
        pedia = (ROOT / "web/js/ui/pedia.js").read_text(encoding="utf-8")
        self.assertIn("data.onReport(r.dataset.reportKey)", pedia)
        self.assertIn("onReport: (key) => reports.open(key)", (ROOT / "web/js/main.js").read_text(encoding="utf-8"))

    def test_withheld_powiats_are_stated_from_the_flag(self):
        cities = json.loads((DATA / "cities.json").read_text())
        flagged = sum(1 for c in cities if c["tier"] == "city" and c.get("production_lower_bound") is True)
        pl = self.o["pages"]["pl"]["Yields"]
        self.assertEqual("co najmniej" in pl, flagged > 0)
        if flagged:
            self.assertIn(f"W {flagged} powiatach", pl)
        self.assertNotIn("co najmniej", self.o["synth"]["value"]["pl"])

    def test_lenses_and_deferred(self):
        lenses = json.loads((DATA / "lenses.json").read_text())
        pl = self.o["pages"]["pl"]["lenses"]
        en = self.o["pages"]["en"]["lenses"]
        for lens in lenses["lenses"]:
            self.assertIn(lens.get("name_pl") or self.dicts["pl"].get(f"lens.{lens['id']}", lens["name"]), pl, lens["id"])
            self.assertIn(lens["name"], en, lens["id"])
        for d in lenses["deferred"]:
            self.assertIn(self.o["dpl"][f"pedia.deferred.{d['id']}"], pl)
        if lenses["deferred"]:
            self.assertIn("w przygotowaniu", pl.lower())
        self.assertIn("Lasy", pl)
        self.assertIn("dane gminne", pl)

    def test_lens_source_reads_in_the_interface_language(self):
        sources = json.loads((DATA / "sources.json").read_text())
        lenses = json.loads((DATA / "lenses.json").read_text())["lenses"]
        by = {s["id"]: s for s in sources}
        s = next(by[l["source"]] for l in lenses if l.get("source") in by and by[l["source"]].get("title_pl") not in (None, by[l["source"]]["title"]))
        unq = lambda h: h.replace("&amp;", "&").replace("&#39;", "'").replace("&quot;", '"')
        self.assertIn(s["title_pl"], unq(self.o["pages"]["pl"]["lenses"]))
        self.assertNotIn(s["title"], unq(self.o["pages"]["pl"]["lenses"]))
        self.assertIn(s["title"], unq(self.o["pages"]["en"]["lenses"]))

    def test_numeric_headers_align_with_their_cells(self):
        for lang in ("pl", "en"):
            d = self.o["dpl" if lang == "pl" else "den"]
            pages = self.o["pages"][lang]
            for page, key in (("division", "pedia.division.th.powiats"), ("division", "pedia.division.th.members"),
                              ("resources", "pedia.resources.th.sites"), ("resources", "pedia.resources.th.total"),
                              ("resources", "pedia.infra.th.passengers"), ("resources", "pedia.infra.th.cargo")):
                self.assertIn(f'<th class="num">{d[key]}</th>', pages[page], f"{lang}:{key}")

    def test_search_keys_are_named_for_every_system(self):
        main = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        self.assertIn('(e.metaKey || e.ctrlKey) && !e.altKey && k === "k"', main)
        self.assertIn("Ctrl K (⌘K", self.o["dpl"]["pedia.map.controls.p1"])
        self.assertIn("Ctrl K (⌘K", self.o["den"]["pedia.map.controls.p1"])

    def test_sources_page_lists_every_source(self):
        sources = json.loads((DATA / "sources.json").read_text())
        pl = self.o["pages"]["pl"]["Sources"]
        for s in sources:
            self.assertIn(s["title"].replace("&", "&amp;"), pl.replace("&#39;", "'"), s["id"])
        self.assertIn("clc.gios.gov.pl", pl)

    def test_map_page_links_the_story_of_the_build(self):
        for lg in ("pl", "en"):
            label = self.o["d" + lg]["pedia.map.story"]
            self.assertIn(f'<a class="src-link" href="https://mateuszbochynski.com/{lg}/builds/hexa-poland" target="_blank" rel="noopener">{label}</a>',
                          self.o["pages"][lg]["map"])

    def test_an_address_names_an_almanac_page_without_regard_to_case(self):
        self.assertEqual(self.o["almanac"], ["privacy", "Sources", "Sources", "Yields", None, None, None, None])

    def test_the_map_opens_the_named_page_and_drops_the_key_from_the_address(self):
        main = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        self.assertRegex(main, r'import \{[^}]*\balmanacPage\b[^}]*\} from "\./ui/pedia\.js";')
        self.assertIn("      const page = almanacPage(p.almanac);\n      if (page) {\n        pedia.open(page);\n        url.soon();\n      }\n", main)

    def test_privacy_page_says_nothing_is_sent_without_site_json(self):
        self.assertEqual(self.o["ids"][-1], "privacy")
        for lg in ("pl", "en"):
            page, d = self.o["pages"][lg]["privacy"], self.o["d" + lg]
            self.assertIn(d["pedia.privacy.title"], page)
            self.assertIn(d["pedia.privacy.off.lead"], page)
            self.assertIn(d["pedia.privacy.local.p"], page)

    def test_privacy_text_from_site_json_replaces_the_default(self):
        en, pl = self.o["sitePrivacy"]["en"], self.o["sitePrivacy"]["pl"]
        self.assertIn("<p>Counted &lt;b&gt;.</p><h4>What</h4><p>Views.</p>", en)
        self.assertIn("<p>Liczone.</p><h4>Co</h4><p>Odsłony.</p>", pl)
        self.assertNotIn(self.o["den"]["pedia.privacy.off.lead"], en)
        self.assertNotIn(self.o["dpl"]["pedia.privacy.off.lead"], pl)

    def test_privacy_page_makes_no_claim_before_site_json_is_read(self):
        self.assertNotIn("<p>", self.o["privacyLoading"])
        self.assertIn(self.o["den"]["pedia.privacy.off.lead"], self.o["privacyEmpty"])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(shutil.which("node"), "node not installed")
class CollapsedFilesTests(unittest.TestCase):
    SCRIPT = """
import { setLang } from "./web/js/i18n.js";
const { buildPages } = await import("./web/js/ui/pedia.js");
const src = [{ id: "x", title: "X", publisher: "P", license: "CC0", homepage: "https://example.org/", description: "d",
  files_rule: "Cited once.", files_rule_pl: "Podane razem.",
  files: [{ file: "612 requests", url: "https://example.org/api", retrieved: "2026-11-29T15:05:17+00:00", retrieved_to: "2026-11-30T16:56:22+00:00", count: 612, bytes: 2e6 },
          { file: "a.csv", retrieved: "2026-11-29T10:00:00+00:00", bytes: 1e6 }] },
  { id: "y", title: "Y", description: "d", files: [{ file: "b.csv", retrieved: "2026-11-29T10:00:00+00:00", bytes: 1e6 }] }];
const out = {};
for (const l of ["pl", "en"]) {
  setLang(l);
  out[l] = buildPages({ world: { grid: {} }, nation: {}, lenses: { lenses: [] }, sources: src }).Sources();
}
console.log(JSON.stringify(out));
"""

    def test_counted_entries(self):
        r = subprocess.run(["node", "--input-type=module", "-e", self.SCRIPT], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout.replace(" ", " "))
        pl, en = o["pl"], o["en"]
        self.assertIn("613 pozycji, w tym 612 odpowiedzi API", pl)
        self.assertIn("×612 odpowiedzi API", pl)
        self.assertIn("2026-11-29 – 2026-11-30", pl)
        self.assertEqual(pl.count("Podane razem."), 1)
        self.assertNotIn("Cited once.", pl)
        self.assertIn("Cited once.", en)
        self.assertIn("×612 API responses", en)
        self.assertIn("613 items, including 612 API responses", en)
        self.assertEqual(pl.count("2026-11-29 – "), 1)
