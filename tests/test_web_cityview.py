import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_web_i18n import string_literals

ROOT = Path(__file__).resolve().parent.parent
CV = ROOT / "web/js/ext/cityView"

BANNED = re.compile(r"\b[Cc]ount(?:y|ies)\b|\bCBSA\b|\bACS\b|\bCensus\b|\bU\.S\.|\bUS\b|\bNAICS\b|\bQCEW\b|\bIPEDS\b|\bBLS\b|\bBEA\b"
                    r"|[Mm]etro area|[Mm]etropolitan|[Mm]icropolitan|\$")

SCRIPT = """
import { setLang } from "./web/js/i18n.js";
const out = {};
const run = async (lang) => {
  setLang(lang);
  const { townPanel, townHtml, townLinkText } = await import("./web/js/ext/cityView/town.js");
  const fmt = await import("./web/js/ext/cityView/fmt.js");
  const cz = await import("./web/js/ext/cityView/citizens.js");
  const dist = await import("./web/js/ext/cityView/districts.js");
  const model = await import("./web/js/ext/cityView/model.js");
  const screen = await import("./web/js/ext/cityView/screen.js");
  const charts = await import("./web/js/ext/cityView/charts.js");
  const gdansk = { id: "2261", tier: "city", name: "Gdańsk", population: 489050 };
  const rumia = { id: "2215021", tier: "town", name: "Rumia", city: "2215", population: 54286, level_population: "town", counties: ["2215021"] };
  const rumiaCity = { id: "2215", tier: "city", name: "Powiat wejherowski", population: 200000 };
  const byId = new Map([[gdansk.id, gdansk], [rumiaCity.id, rumiaCity], [rumia.id, rumia]]);
  const counties = {
    columns: ["geoid", "name", "density", "income", "home_value", "unemployment", "median_age"],
    fields: [{ key: "density", level: "gmina", year: 2026 }, { key: "income", level: "gmina", year: 2026 },
             { key: "home_value", level: "powiat", year: 2025 }, { key: "unemployment", level: "powiat", year: 2026 },
             { key: "median_age", level: "gmina", year: 2025 }],
    rows: [["2215021", "Rumia", 1805.9, 8143, 8403, null, 41.8]],
  };
  const town = townPanel(rumia, byId, counties);
  const bare = townPanel(rumia, byId, null);
  const m = { city: gdansk, nation: { industries: {} }, tiles: [], peers: [], inds: [] };
  const natCz = { cities: { "2261": { age: { total: 489050, counts: { child: 1, young: 1, midlife: 1, elder: 1 }, shares: { child: 0.25, young: 0.25, midlife: 0.25, elder: 0.25 }, figures: { child: 3, young: 2, midlife: 3, elder: 2 }, median: 42.4 }, work: null, commute: null, education: null, origin: null, specialists: [] } },
    national: { age: { total: 1, counts: {}, shares: { child: 0.14, young: 0.15, midlife: 0.43, elder: 0.28 } } },
    rows: { age: "Residents by age" }, rows_pl: { age: "Mieszkańcy według wieku" },
    groups: { work: [{ key: "agriculture" }], age: [{ key: "child", icon: "c-child", label: "Children (0 to 14)", label_pl: "Dzieci (0–14 lat)" }, { key: "young", icon: "c-young" }, { key: "midlife" }, { key: "elder" }], commute: [{ key: "own_gmina" }] },
    deferred: [{ row: "commute" }], figures: { work: 20, age: 10, commute: 10 }, vintage: "GUS NSP 2021; GUS 30.06.2026", rule: { text: "x", text_pl: "" } };
  const sc = { ...gdansk, full: "Gdańsk, woj. pomorskie", states: ["PM"], gdp: 75263603161, median_income: 8813.64, home_value: 12523, unemployment: 0.033, growth: 0.0063 };
  const peer = { id: "3021", name: "Poznań", states: ["WP"], population: 540000, gdp: 90e9, median_income: 9000, growth: -0.01 };
  const landPeer = { id: "0212", tier: "city", name: "Lwówek Śląski", powiat_name: "powiat lwówecki", powiat_rights: false, states: ["DS"], population: 41740, gdp: 2.3e9, median_income: 6785, growth: -0.035 };
  const cmpModel = { city: sc, peers: [peer, landPeer] };
  const gm = screen.gminasTable({ city: { counties: ["2261011"] } }, { columns: ["geoid", "name", "population", "density", "income"], rows: [["2261011", "Gdańsk", 489050, 1900, 8813]], vintage: "GUS 2026" });
  return {
    cmpSize: screen.compareTable(cmpModel, "size"), cmpWork: screen.compareTable(cmpModel, "work"),
    peerShort: [screen.peerShortName(landPeer), screen.peerShortName(sc)],
    divBars: [charts.divergingBar(0.02, 0.04), charts.divergingBar(-0.02, 0.04), charts.divergingBar(null, 0.04)],
    cmpBars: charts.compareBars([{ key: "a", label: "A", share: 0.486, natShare: 0.251 }, { key: "b", label: "B", share: 0.1, natShare: 0.18 }], { showKey: true }),
    donut: charts.donutChart([{ key: "a", label: "Local", share: 0.62, natShare: 0.68 }, { key: "b", label: "Other", share: 0.38, natShare: 0.25 }], { centerValue: "38%", centerLabel: "commute", ariaLabel: "Commute" }),
    gminas: gm, gminasNone: screen.gminasTable({ city: sc }, null),
    town, bare, townHtml: townHtml(town), bareHtml: townHtml(bare), link: townLinkText(town), noLink: townLinkText(townPanel({ ...rumia, city: "9999" }, byId, null)),
    money: [1234567890, 4193202, 54286, null].map(fmt.money),
    yieldPln: fmt.yieldValue({ unit: "PLN" }, 3669529000000), yieldWorkers: fmt.yieldValue({ unit: "workers" }, 999600),
    zl: fmt.zl(8143),
    field: fmt.field({ name: "A", name_pl: "B" }, "name"), fieldStrict: fmt.fieldStrict({ name: "A", name_pl: "" }, "name"),
    czAge: cz.citizensHtml(m, natCz), czNull: cz.citizensHtml(m, null), czNone: cz.citizensHtml({ city: { id: "0001", name: "X" } }, natCz),
    czLoading: cz.citizensHtml(m, undefined),
    rows: cz.rowsOf(natCz, natCz.cities["2261"]).map((r) => r.id),
    oneIn: [0.14, 0.4, 0.0004, 0, null].map((x) => cz.oneIn(x)),
    distNull: dist.districtsHtml(m, null, null), distNoRow: dist.districtsHtml(m, { cities: {} }, null), distLoading: dist.districtsHtml(m, undefined, null),
    badgeNull: dist.badgeOf(null, "2261"),
    rank: model.rankCount([{ tier: "city", ranks: { population: 1 } }, { tier: "town", ranks: { population: 1 } }, { tier: "city", ranks: { population: null } }], "population"),
    cityFor: [model.cityFor(rumia, byId)?.id, model.cityFor(gdansk, byId)?.id, model.cityFor({ ...rumia, city: "9999" }, byId)],
  };
};
out.pl = await run("pl");
out.en = await run("en");
console.log(JSON.stringify(out));
"""

DATA_SCRIPT = """
import fs from "node:fs";
import { setLang } from "./web/js/i18n.js";
const rd = (n) => JSON.parse(fs.readFileSync(`./web/data/${n}.json`, "utf8"));
const dd = rd("districts"), cz = rd("citizens"), metros = rd("metros"), cities = rd("cities"), mil = rd("military");
const cityList = Array.isArray(cities) ? cities : cities.cities;
const byId = new Map(cityList.map((c) => [c.id, c]));
const dist = await import("./web/js/ext/cityView/districts.js");
const model = await import("./web/js/ext/cityView/model.js");
const czm = await import("./web/js/ext/cityView/citizens.js");
const metro = await import("./web/js/ext/cityView/metro.js");
const screen = await import("./web/js/ext/cityView/screen.js");
const info = await import("./web/js/ui/infoPanel.js");
const cp = await import("./web/js/ui/cityPanel.js");
const nat = rd("nation");
const out = {};
const placed = (id) => {
  const c = byId.get(id);
  const m = { city: c, free: [101, 102, 103], placed: [], inCity: [], districts: [] };
  model.placeDistricts(m, dist.cityDistricts(dd, mil, id, null));
  return { placed: m.placed.map((d) => [d.id, d.cell, !!d.approx]), inCity: m.inCity.length };
};
for (const id of ["1261", "1465", "2261"]) out["d" + id] = placed(id);
{
  const m = { city: { id: "x", cell: 5 }, free: [101, 102], placed: [], inCity: [], districts: [] };
  model.placeDistricts(m, [{ id: "campus", cell: null }, { id: "harbor", cell: null }, { id: "aerodrome", cell: null }]);
  out.fallback = { placed: m.placed.map((d) => [d.cell, !!d.approx]), inCity: m.inCity.map((d) => !!d.approx) };
}
out.groups = {};
for (const lang of ["pl", "en"]) {
  setLang(lang);
  const res = {};
  for (const id of ["1465", "2261", "1434"]) {
    const c = byId.get(id);
    const html = czm.citizensHtml({ city: c, nation: {} }, cz);
    res["cz" + id] = { rows: [...html.matchAll(/data-row="([a-z_]+)"/g)].map((x) => x[1]), html };
    const mm = metro.metroModel(c, metros, dd, byId);
    res["m" + id] = mm && { id: mm.id, name: mm.name, count: mm.count, population: mm.population, core: mm.core, members: mm.members.map((x) => x.id), flag: mm.flag };
    res["mh" + id] = metro.metroHtml(mm);
  }
  res.distEmpty = { html: dist.districtsHtml({ city: byId.get("0212"), nation: nat }, dd, mil), badge: dist.badgeHtml({ city: byId.get("0212") }, dd) };
  res.distWarsaw = { html: dist.districtsHtml({ city: byId.get("1465"), nation: nat }, dd, mil), badge: dist.badgeHtml({ city: byId.get("1465") }, dd) };
  const ddWithTransportYear = JSON.parse(JSON.stringify(dd));
  for (const d of ddWithTransportYear.cities["1465"].districts) {
    if (d.id === "aerodrome") d.site_value_year = 2024;
  }
  res.distWarsawOwnYear = dist.districtsHtml({ city: byId.get("1465"), nation: nat }, ddWithTransportYear, mil);
  res.jobs1465 = info.industries(byId.get("1465"), nat, 5);
  res.metroLine1465 = screen.metroLine(byId.get("1465"), metros);
  res.metroLine3062 = screen.metroLine(byId.get("3062"), metros);
  res.mh3062 = metro.metroHtml(metro.metroModel(byId.get("3062"), metros, dd, byId));
  const bench = info.powiatBenchmarks(cityList);
  res.bench = {
    unempMed: bench.unemployment?.median, homeMed: bench.home_value?.median,
    wUnempRk: bench.unemployment?.rankOf(byId.get("1465").unemployment),
    wWageRk: bench.median_income?.rankOf(byId.get("1465").median_income),
    wHomeRk: bench.home_value?.rankOf(byId.get("1465").home_value),
    lwWageRk: bench.median_income?.rankOf(byId.get("0212").median_income),
    lwHomeRk: bench.home_value?.rankOf(byId.get("0212").home_value),
  };
  res.metroNone = [metro.metroModel(cityList.find((c) => c.tier === "city" && !c.metro_id), metros, dd, byId), metro.metroModel(byId.get("2261"), null, dd, byId), metro.metroHtml(null)];
  for (const id of ["1434", "1465"]) {
    const c = byId.get(id);
    const m = { city: c, nation: nat, cityList, states: [{ abbr: "MZ", index: -1, name: "mazowieckie" }], stateRGB: [100, 100, 100] };
    res["label" + id] = info.powiatLabel(c);
    res["note" + id] = info.powiatNote(c);
    res["head" + id] = screen.header(m);
    res["panel" + id] = cp.panelHead(c);
  }
  res.townLabel = info.powiatLabel({ tier: "town", name: "Rumia", powiat_name: "powiat x" });
  res.site = dist.siteLabel({ site_source: "ourairports", site_name: "Warszawa Chopin" });
  res.siteCentre = dist.siteLabel({ site_source: "centre", site_name: null });
  out[lang] = res;
}
console.log(JSON.stringify(out));
"""

CHIP_SCRIPT = """
import { setLang } from "./web/js/i18n.js";
const screen = await import("./web/js/ext/cityView/screen.js");
const cp = await import("./web/js/ui/cityPanel.js");
const out = {};
for (const lang of ["pl", "en"]) {
  setLang(lang);
  const m = { city: { id: "x", name: "Ostrowiec", tier: "city", states: ["SK"] }, nation: { nation: {} }, cityList: [],
    states: [{ abbr: "SK", index: 3, name: "świętokrzyskie" }], stateRGB: [205, 205, 205] };
  const w = { raw: { states: [{ abbr: "DS", name: "dolnośląskie" }, { abbr: "KP", name: "kujawsko-pomorskie" }, { abbr: "LB", name: "lubelskie" }, { abbr: "SK", name: "świętokrzyskie" }] } };
  out[lang] = { head: screen.header(m), chips: cp.stateChips({ states: ["SK"] }, w, true), plain: cp.stateChips({ states: ["SK"] }, w, false) };
}
console.log(JSON.stringify(out));
"""

DICT_SCRIPT = """
import PL from "./web/js/i18n/city-pl.js";
import EN from "./web/js/i18n/city-en.js";
console.log(JSON.stringify({ pl: PL, en: EN }));
"""


def node(script):
    r = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        raise AssertionError(r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1].replace("\u00a0", " "))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class CityViewTextTests(unittest.TestCase):
    def test_header_and_panel_name_the_powiat(self):
        d = node(DATA_SCRIPT)
        pl, en = d["pl"], d["en"]
        self.assertEqual(pl["label1434"], "Powiat wołomiński")
        self.assertEqual(en["label1434"], "Powiat wołomiński")
        self.assertIn("Powiat wołomiński", pl["head1434"])
        self.assertIn("Powiat wołomiński", en["head1434"])
        self.assertIn("Powiat wołomiński", pl["panel1434"]["title"])
        self.assertIn("Powiat wołomiński", en["panel1434"]["title"])
        self.assertIn("Wołomin", pl["note1434"])
        self.assertEqual(pl["label1465"], "Warszawa")
        self.assertEqual(en["label1465"], "Warszawa")
        self.assertIn("miasto na prawach powiatu", pl["note1465"])
        self.assertIn("city with powiat rights", en["note1465"])
        self.assertIn("Warszawa", pl["panel1465"]["title"])
        self.assertEqual(pl["panel1465"]["sub"], "")
        self.assertEqual(en["panel1465"]["sub"], "")
        self.assertIn("Wołomin", pl["panel1434"]["sub"])
        self.assertIn("z 380", pl["head1465"])
        self.assertIn("of 380", en["head1465"])
        self.assertEqual(pl["townLabel"], "Rumia")

    def test_header_has_no_ribbon(self):
        head = node(CHIP_SCRIPT)["pl"]["head"]
        self.assertNotIn("cv-ribbon", head)
        self.assertNotIn(".cv-ribbon", (ROOT / "web/css/cityview.css").read_text(encoding="utf-8"))

    def test_close_controls_stay_pinned_with_esc_hint(self):
        head = node(CHIP_SCRIPT)["pl"]["head"]
        self.assertIn("cv-close-pin", head)
        self.assertIn("data-close", head)
        self.assertIn(">Esc<", head)
        self.assertIn('class="cv-tabs-rail"', head)
        cv_css = (ROOT / "web/css/cityview.css").read_text(encoding="utf-8")
        self.assertRegex(cv_css, r"\.cv-close-pin\s*\{[^}]*position:\s*sticky")
        tabs_block = re.search(r"\.cv-tabs\s*\{([^}]*)\}", cv_css)
        rail_block = re.search(r"\.cv-tabs-rail\s*\{([^}]*)\}", cv_css)
        self.assertIsNotNone(tabs_block)
        self.assertIsNotNone(rail_block)
        self.assertNotIn("overflow-x", tabs_block.group(1))
        self.assertRegex(tabs_block.group(1), r"padding:\s*\d+px\s+(?:7[6-9]|8\d|9\d)px")
        self.assertIn("overflow-x: auto", rail_block.group(1))
        style_css = (ROOT / "web/css/style.css").read_text(encoding="utf-8")
        self.assertRegex(style_css, r"\.cp-close-pin\s*\{[^}]*position:\s*sticky")
        self.assertRegex(style_css, r"\.cc-head\s*\{[^}]*position:\s*sticky")
        self.assertIn("cp-close-pin", (ROOT / "web/js/ui/infoPanel.js").read_text(encoding="utf-8"))
        share_js = (ROOT / "web/js/app/share.js").read_text(encoding="utf-8")
        self.assertIn("cc-close", share_js)
        self.assertIn(">Esc<", share_js)

    def test_state_chips_show_the_full_name_not_the_abbreviation(self):
        d = node(CHIP_SCRIPT)
        for lang, name in (("pl", "woj. świętokrzyskie"), ("en", "Świętokrzyskie voivodeship")):
            for html in (d[lang]["head"], d[lang]["chips"], d[lang]["plain"]):
                self.assertIn(f">{name}<", html)
                self.assertNotIn(">SK<", html)

    @classmethod
    def setUpClass(cls):
        cls.d = node(DICT_SCRIPT)

    def test_dictionaries_match_and_are_filled(self):
        pl, en = self.d["pl"], self.d["en"]
        self.assertEqual(set(pl) ^ set(en), set())
        self.assertGreater(len(pl), 100)
        for k in ("cv.metro.title", "cv.metro.members", "cv.cz.deferred", "cv.site.centre", "cv.site.ourairports"):
            self.assertIn(k, pl)
        for name, d in self.d.items():
            for k, v in d.items():
                self.assertTrue(k.startswith("cv."), k)
                self.assertTrue(isinstance(v, str) and v.strip(), f"{name}:{k}")

    def test_no_american_wording_in_dictionaries(self):
        for name, d in self.d.items():
            for k, v in d.items():
                self.assertIsNone(BANNED.search(v), f"{name}:{k}: {v}")

    def test_every_used_key_is_defined(self):
        used = set()
        for p in CV.glob("*.js"):
            used |= set(re.findall(r'\bt\("(cv\.[A-Za-z0-9_.]+)"', p.read_text()))
        self.assertGreater(len(used), 100)
        for k in used:
            self.assertIn(k, self.d["pl"], k)
        for k in "ABCDEFGHIJKLMNOPQRS":
            self.assertIn(f"cv.ind.{k}", self.d["pl"])
        for k in ("built", "farm", "forest", "open"):
            self.assertIn(f"cv.land.{k}", self.d["pl"])
        for k in ("campus", "commercial_hub", "industrial_zone", "harbor", "theater_square", "entertainment_complex",
                  "aerodrome", "government_plaza", "encampment", "aqueduct"):
            self.assertIn(f"cv.dist.{k}", self.d["pl"])

    def test_no_american_wording_in_literals(self):
        files = sorted(CV.rglob("*.js"))
        self.assertGreater(len(files), 8)
        for path in files:
            for lit in string_literals(path.read_text()):
                self.assertIsNone(BANNED.search(lit), f"{path.relative_to(ROOT)}: {lit[:80]!r}")

    def test_no_hardcoded_american_citizen_keys(self):
        for key in ("drove_alone", "carpool", "born_in_state", "less_than_hs", "bachelors_plus", "foreign_born"):
            for lit in string_literals((CV / "citizens.js").read_text()):
                self.assertNotIn(key, lit)


WEB_DATA = ROOT / "web/data"


def load(name):
    return json.loads((WEB_DATA / f"{name}.json").read_text())


@unittest.skipUnless(shutil.which("node") and (WEB_DATA / "districts.json").exists(), "node or data missing")
class CityViewDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.o = node(DATA_SCRIPT)
        cls.dd = load("districts")
        cls.cz = load("citizens")
        cls.metros = load("metros")

    def test_districts_stand_on_the_cells_of_the_data(self):
        for cid in ("1261", "1465", "2261"):
            want = [(d["id"], d["cell"]) for d in self.dd["cities"][cid]["districts"]]
            self.assertTrue(want and all(c is not None for _, c in want), cid)
            got = self.o["d" + cid]
            self.assertEqual([(i, c) for i, c, _ in got["placed"]], want)
            self.assertFalse(any(a for _, _, a in got["placed"]))
            self.assertEqual(got["inCity"], 0)

    def test_warsaw_airport_hex_is_the_one_in_the_data(self):
        air = next(d for d in self.dd["cities"]["1465"]["districts"] if d["id"] == "aerodrome")
        chopin = next(a for a in load("infrastructure")["airports"] if a.get("name") == air["site_name"] or a.get("name") == "Warszawa Chopin"
                      or air["site_name"] in str(a.get("name", "")))
        self.assertEqual(air["cell"], chopin["cell"])
        placed = dict((i, c) for i, c, _ in self.o["d1465"]["placed"])
        self.assertEqual(placed["aerodrome"], chopin["cell"])
        self.assertNotEqual(placed["aerodrome"], placed["campus"])

    def test_districts_without_a_cell_fall_back_and_say_so(self):
        fb = self.o["fallback"]
        self.assertEqual(fb["placed"], [[101, True], [102, True]])
        self.assertEqual(fb["inCity"], [True])

    def test_citizen_rows_are_the_keys_of_the_data(self):
        deferred = {d["row"] for d in self.cz.get("deferred", [])}
        order = ["education", "age", "commute", "origin"]
        for cid in ("1465", "2261", "1434"):
            row = self.cz["cities"][cid]
            avail = [k for k in self.cz["groups"] if k != "work" and k not in deferred and row.get(k) and row[k].get("total") is not None]
            want = [k for k in order if k in avail] + [k for k in avail if k not in order]
            self.assertTrue(want)
            for lang in ("pl", "en"):
                self.assertEqual(self.o[lang]["cz" + cid]["rows"], want)
                self.assertNotIn("work", self.o[lang]["cz" + cid]["rows"])
            for lang, lbl_key in (("pl", "label_pl"), ("en", "label")):
                html = self.o[lang]["cz" + cid]["html"]
                for k in want:
                    seg = html.split(f'data-row="{k}"')[1].split('data-row="')[0]
                    for g in self.cz["groups"][k]:
                        if k == "commute" and g["key"] == "metro_core" and not row["commute"].get("metro_core_applicable"):
                            continue
                        self.assertIn(g[lbl_key], seg, f"{cid}/{lang}/{k}/{g['key']}")
            html = self.o["pl"]["cz" + cid]["html"]
            for k in ("education", "age"):
                seg = html.split(f'data-row="{k}"')[1].split('data-row="')[0]
                self.assertIn("cv-hb-list", seg)
                self.assertIn("cv-hb-tick", seg)
                self.assertIn(self.cz["rows_pl"][k], seg)
            edu_seg = html.split('data-row="education"')[1].split('data-row="')[0]
            self.assertLess(edu_seg.index('data-k="higher"'), edu_seg.index('data-k="primary"'))
            for k in ("commute", "origin"):
                seg = html.split(f'data-row="{k}"')[1].split('data-row="')[0]
                self.assertIn("cv-dn-svg", seg)
            com_seg = html.split('data-row="commute"')[1].split('data-row="')[0]
            if row["commute"].get("metro_core_applicable"):
                self.assertIn('data-k="metro_core"', com_seg)
            else:
                self.assertNotIn('data-k="metro_core"', com_seg)
            self.assertIn(self.cz["rule"]["text_pl"][:40], html)
            if not deferred:
                self.assertNotIn("w przygotowaniu", html)

    def test_districts_hidden_when_empty_and_show_register_metrics(self):
        self.assertEqual(self.o["pl"]["distEmpty"]["html"], "")
        self.assertEqual(self.o["pl"]["distEmpty"]["badge"], "")
        w_pl = self.o["pl"]["distWarsaw"]["html"]
        w_en = self.o["en"]["distWarsaw"]["html"]
        self.assertIn("cv-dc-hex", w_pl)
        self.assertIn("24 mln", w_pl)
        self.assertIn("pasażerów · GUS Transport 2025<", w_pl)
        self.assertIn("pasażerów · GUS Transport 2024<", self.o["pl"]["distWarsawOwnYear"])
        self.assertIn("położenie: OurAirports", w_pl)
        self.assertIn("pracujących w PKD J+M (powiat)", w_pl)
        self.assertIn("pracujących powiatu", w_pl)
        self.assertIn("24m", w_en)
        self.assertIn("passengers · GUS Transport 2025<", w_en)
        self.assertIn("passengers · GUS Transport 2024<", self.o["en"]["distWarsawOwnYear"])
        self.assertIn("location: OurAirports", w_en)
        self.assertIn("powiat workers in PKD J+M", w_en)
        self.assertIn("of powiat workers", w_en)
        self.assertNotIn("Ponad normę", w_pl)
        self.assertNotIn("Above norm", w_en)
        self.assertIn("Stolica kraju", self.o["pl"]["distWarsaw"]["badge"])

    def test_workforce_bars_use_shared_fixed_scale_and_label_it(self):
        for lang in ("pl", "en"):
            h = self.o[lang]["jobs1465"]
            self.assertNotIn("width:100.0%", h)
            self.assertIn("0–50%", h)
        scr = (CV / "screen.js").read_text(encoding="utf-8")
        self.assertIn("WORKFORCE_BAR_MAX", scr)
        self.assertIn("cv.res.note", scr)
        self.assertIn("cv.res.capacity", scr)
        cp_src = (ROOT / "web/js/ui/cityPanel.js").read_text(encoding="utf-8")
        self.assertNotIn("gdp / city.population", cp_src)
        self.assertNotIn("panel.sourceGdp", cp_src)

    def test_powiat_benchmarks_compute_real_medians_and_ranks(self):
        b = self.o["pl"]["bench"]
        self.assertAlmostEqual(b["unempMed"], 0.073, places=3)
        self.assertAlmostEqual(b["homeMed"], 6157.0, places=0)
        self.assertEqual((b["wUnempRk"], b["wWageRk"], b["wHomeRk"]), (2, 1, 3))
        self.assertEqual((b["lwWageRk"], b["lwHomeRk"]), (314, 365))

    def test_metropolis_block_for_gdansk_and_warsaw(self):
        by_id = {m["id"]: m for m in self.metros["metros"]}
        for cid, name in (("2261", "Gdańsk"), ("1465", "Warszawa")):
            mt = by_id[next(m["id"] for m in self.metros["metros"] if cid in m["members"])]
            got = self.o["pl"]["m" + cid]
            self.assertEqual(got["name"], name)
            self.assertEqual(got["count"], len(mt["members"]))
            self.assertEqual(got["members"], mt["members"])
            self.assertEqual(got["population"], mt["population"])
            self.assertEqual(got["core"], mt["core"])
            html = self.o["pl"]["mh" + cid]
            self.assertIn("Metropolia", html)
            self.assertIn(self.metros["rule_pl"][:40], html)
            self.assertEqual(html.count("data-peer="), len(mt["members"]))
            self.assertIn("metropolia", html)
            self.assertIn("metropolis", self.o["en"]["mh" + cid])
            self.assertNotIn("Metropolia ", self.o["en"]["mh" + cid])
            if got["flag"]:
                self.assertIn("przybliżenie", html)
                self.assertIn("approx.", self.o["en"]["mh" + cid])
        self.assertNotIn("przybliżenie", self.o["pl"]["metroLine1465"])
        self.assertIn("przybliżenie", self.o["pl"]["metroLine3062"])
        self.assertIn("approx.", self.o["en"]["metroLine3062"])
        self.assertNotIn("≈", self.o["pl"]["metroLine3062"])
        self.assertNotIn("≈", self.o["en"]["metroLine3062"])
        self.assertIn("przybliżenie", self.o["pl"]["mh3062"])
        self.assertIn("approx.", self.o["en"]["mh3062"])
        self.assertNotIn("≈ 193", self.o["pl"]["mh3062"])
        self.assertNotIn("≈ 193", self.o["en"]["mh3062"])
        self.assertEqual(self.o["pl"]["m2261"]["count"], 3)

    def test_metropolis_block_is_absent_without_data(self):
        none_city, none_file, none_html = self.o["pl"]["metroNone"]
        self.assertIsNone(none_city)
        self.assertIsNone(none_file)
        self.assertEqual(none_html, "")

    def test_site_labels_name_the_source(self):
        self.assertEqual(self.o["pl"]["site"], "Warszawa Chopin · OurAirports")
        self.assertEqual(self.o["pl"]["siteCentre"], "centrum miasta")
        self.assertEqual(self.o["en"]["siteCentre"], "city centre")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class CityViewLogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.o = node(SCRIPT)

    def test_town_panel_has_link_and_no_citizens_or_districts(self):
        for lang in ("pl", "en"):
            tp = self.o[lang]["town"]
            self.assertEqual(tp["city"], {"id": "2215", "name": "Powiat wejherowski", "label": "Powiat wejherowski", "population": 200000})
            self.assertIsNone(tp["citizens"])
            self.assertIsNone(tp["districts"])
            self.assertEqual(tp["population"], 54286)
            self.assertEqual(tp["level"], "town")
            self.assertIn("Powiat wejherowski", self.o[lang]["link"])
        self.assertTrue(self.o["pl"]["link"].startswith("Otwórz: Powiat"))
        self.assertEqual(self.o["en"]["link"], "Open: Powiat wejherowski")
        self.assertEqual(self.o["pl"]["noLink"], "")

    def test_town_indicators_come_from_the_gmina_and_hide_nulls(self):
        keys = [i["key"] for i in self.o["pl"]["town"]["indicators"]]
        self.assertEqual(keys, ["density", "median_age", "income", "home_value"])
        lv = {i["key"]: i["level"] for i in self.o["pl"]["town"]["indicators"]}
        self.assertEqual(lv["home_value"], "powiat")
        self.assertEqual(self.o["pl"]["bare"]["indicators"], [])
        self.assertEqual(self.o["pl"]["bareHtml"], "")
        html = self.o["pl"]["townHtml"]
        self.assertIn("8 143 zł", html)
        self.assertIn("1 806 os./km²", html)
        self.assertNotIn("Bezrobocie", html)
        self.assertIn("gmina", html)

    def test_amounts_are_zloty(self):
        self.assertEqual(self.o["pl"]["money"], ["1,2 mld zł", "4,2 mln zł", "54 tys. zł", "–"])
        self.assertEqual(self.o["en"]["money"], ["PLN 1.2bn", "PLN 4.2m", "PLN 54k", "–"])
        self.assertEqual(self.o["pl"]["yieldPln"], "3,7 bln zł")
        self.assertEqual(self.o["pl"]["yieldWorkers"], "1 mln")
        self.assertEqual(self.o["en"]["yieldWorkers"], "1m")
        self.assertEqual(self.o["pl"]["zl"], "8 143 zł")
        self.assertEqual(self.o["en"]["zl"], "PLN 8,143")
        for lang in ("pl", "en"):
            blob = json.dumps(self.o[lang]["money"])
            self.assertNotIn("$", blob)
            self.assertNotRegex(blob, r"1000")

    def test_field_picks_polish_text_and_never_falls_back_for_long_texts(self):
        self.assertEqual(self.o["pl"]["field"], "B")
        self.assertEqual(self.o["en"]["field"], "A")
        self.assertEqual(self.o["pl"]["fieldStrict"], "")
        self.assertEqual(self.o["en"]["fieldStrict"], "A")

    def test_citizens_follow_the_data_and_hide_null_rows(self):
        self.assertEqual(self.o["pl"]["rows"], ["age"])
        html = self.o["pl"]["czAge"]
        self.assertIn("Mieszkańcy według wieku", html)
        self.assertIn("Dzieci (0–14 lat)", html)
        self.assertIn("mediana wieku 42,4", html)
        self.assertEqual(html.count("data-row="), 1)
        self.assertNotIn("missing", html)
        self.assertIn("w przygotowaniu", html)
        self.assertEqual(self.o["pl"]["czNull"], "")
        self.assertEqual(self.o["pl"]["czNone"], "")
        self.assertIn("Wczytuję", self.o["pl"]["czLoading"])
        self.assertIn("Residents by age", self.o["en"]["czAge"])
        self.assertIn("Children (0 to 14)", self.o["en"]["czAge"])

    def test_one_in(self):
        pl = self.o["pl"]["oneIn"]
        self.assertEqual(pl[0], {"text": "1 na 7", "all": False})
        self.assertEqual(pl[1], {"text": "4 na 10", "all": False})
        self.assertEqual(pl[2]["text"], "mniej niż 1 na 1 000")
        self.assertEqual(pl[3]["text"], "nikt")
        self.assertIsNone(pl[4])

    def test_districts_are_hidden_without_the_file(self):
        self.assertEqual(self.o["pl"]["distNull"], "")
        self.assertEqual(self.o["pl"]["distNoRow"], "")
        self.assertIn("Wczytuję", self.o["pl"]["distLoading"])
        self.assertIsNone(self.o["pl"]["badgeNull"])

    def test_compare_and_gmina_tables_are_polish_and_in_zloty(self):
        size = self.o["pl"]["cmpSize"]
        self.assertIn("PKB/os.", size)
        self.assertIn("8 814 zł", size)
        self.assertIn("−1,0%", size)
        self.assertNotIn("$", size)
        self.assertEqual(self.o["pl"]["peerShort"], ["Lwówecki", "Gdańsk"])
        self.assertIn(">Lwówecki<", size)
        self.assertIn("cv-div-bar pos", size)
        self.assertIn("cv-div-bar neg", size)
        self.assertNotIn("cv-bar", size)
        self.assertIn("Cena m²", self.o["pl"]["cmpWork"])
        self.assertIn("GDP/person", self.o["en"]["cmpSize"])
        self.assertIn("Gmina", self.o["pl"]["gminas"])
        self.assertIn("8 813 zł", self.o["pl"]["gminas"])
        self.assertIn("GUS 2026", self.o["pl"]["gminas"])
        self.assertIn("Tabeli gmin nie ma", self.o["pl"]["gminasNone"])

    def test_charts_compare_bars_donut_and_diverging(self):
        pos, neg, empty = self.o["pl"]["divBars"]
        self.assertIn('class="cv-div-bar pos" style="width:25.0%"', pos)
        self.assertIn('class="cv-div-bar neg" style="width:25.0%"', neg)
        self.assertNotIn("cv-div-bar", empty)
        hb = self.o["pl"]["cmpBars"]
        self.assertIn("cv-hb-tick", hb)
        self.assertIn("0–50%", hb)
        dn = self.o["en"]["donut"]
        self.assertIn("cv-dn-svg", dn)
        self.assertIn(">38%<", dn)
        self.assertIn(">commute<", dn)
        self.assertIn("PL 68%", dn)

    def test_ranks_count_within_the_tier_and_towns_lead_to_their_city(self):
        self.assertEqual(self.o["pl"]["rank"], 1)
        self.assertEqual(self.o["pl"]["cityFor"], ["2215", "2261", None])


if __name__ == "__main__":
    unittest.main()
