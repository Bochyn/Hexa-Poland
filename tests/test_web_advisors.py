import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

try:
    from test_web_i18n import string_literals
except ImportError:
    from tests.test_web_i18n import string_literals

ROOT = Path(__file__).resolve().parent.parent
ADV = ROOT / "web/js/ext/advisors"

SCRIPT = """
import { readFileSync } from "node:fs";
import { setLang } from "./web/js/i18n.js";
import PL from "./web/js/i18n/advisors-pl.js";
import EN from "./web/js/i18n/advisors-en.js";
setLang("pl");
const rd = (n) => JSON.parse(readFileSync(`./web/data/${n}.json`, "utf8"));
const names = ["cities", "states", "nation", "counties", "lenses", "resources", "sources", "metros", "military", "districts",
  "citizens", "wonders", "infrastructure", "trade", "disasters"];
const files = Object.fromEntries(names.map((n) => [n, rd(n)]));
const world = rd("world");
const app = {
  data: { cities: files.cities, states: files.states, nation: files.nation, counties: files.counties, resources: files.resources,
    sources: files.sources, metros: files.metros },
  w: { grid: { size: world.owner.length, cx: () => 0, cy: () => 0 }, raw: world },
  lensById: new Map(files.lenses.lenses.map((l) => [l.id, l])),
  selectCity() {}, selectState() {},
  async loadData(n) { this.data[n] = files[n] ?? null; return this.data[n]; },
};
const { buildData, extendData } = await import("./web/js/ext/advisors/core/data.js");
const data = buildData(app);
await extendData(data, ["military", "districts", "citizens", "wonders", "infrastructure"]);
const { ADVISORS } = await import("./web/js/ext/advisors/index.js");
const out = { dpl: PL, den: EN, menu: ADVISORS.map((a) => a.id), names: ADVISORS.map((a) => a.name), levels: {}, views: {}, bad: [] };
for (const [id, lv] of Object.entries(data.levels)) {
  out.levels[id] = { rows: lv.rows.length, fields: lv.fields.length };
  for (const f of lv.fields) {
    if (/^adv\\./.test(f.label) || /^adv\\./.test(f.description)) out.bad.push(`${id}.${f.key}`);
  }
}
const cities = data.levels.cities;
for (const id of out.menu) {
  const mod = await import(`./web/js/ext/advisors/views/${id}.js`);
  const cnt = {};
  for (const k of mod.FIELDS || []) {
    const f = cities.field(k);
    cnt[k] = f ? cities.rows.filter((r) => r.v[k] != null && r.v[k] !== "").length : -1;
  }
  const sparse = {};
  for (const k of mod.SPARSE_FIELDS || []) sparse[k] = cities.field(k) ? cities.rows.filter((r) => r.v[k] != null && r.v[k] !== "").length : -1;
  out.views[id] = { mount: typeof mod.mount, fields: cnt, sparse };
}
const r = cities.rows.find((x) => x.key === "1465");
out.warsaw = { name: r.name, sub: r.sub, pop: r.v.population, gdp: r.v.gdp, income: r.v.median_income, density: Math.round(r.v.density) };
const w = cities.rows.find((x) => x.key === "1434");
out.wolomin = { name: w.name, seat: w.seat };
out.landLabels = ["forest", "crop", "pasture", "developed"].map((k) => cities.field(k)?.label);
const { mwFor } = await import("./web/js/ext/advisors/core/fmt.js");
const natMix = mwFor([26851, 6515, 451, 40]), small = mwFor([6656, 127]);
out.mw = { mix: [26851, 6515, 451, 40].map(natMix), small: [6656, 127].map(small) };
const { careHex } = await import("./web/js/ext/advisors/views/land.js");
out.careHex = careHex(world.grid);
out.cellRows = [0, 1, 2, 3].map((i) => cities.rowAtCell(world.county.findIndex((c, j) => c >= 0 && j > i * 2000))?.key || null);
console.log(JSON.stringify(out));
"""

BANNED = re.compile(
    r"\b[Cc]ount(?:y|ies)\b|\bCBSA\b|\bACS\b|Census Bureau|\bU\.S\.|United States|[Dd]ollar|\$|\bDoD\b|\bFEMA\b|"
    r"\bNAICS\b|\bQCEW\b|\bIPEDS\b|\bEIA\b|\bFIPS\b")
WORDS = re.compile(BANNED.pattern.replace("|\\$", ""))
ALLOWED = re.compile(r"\.(?:county|counties)\b|counties\.json|\bcounties\s*:")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebAdvisorsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(r.stderr[-2000:])
        cls.o = json.loads(r.stdout)

    def test_dictionaries_match_and_are_filled(self):
        pl, en = self.o["dpl"], self.o["den"]
        self.assertEqual(set(pl) ^ set(en), set())
        self.assertGreater(len(pl), 300)
        for d in (pl, en):
            for k, v in d.items():
                self.assertTrue(k.startswith("adv.") and isinstance(v, str) and v.strip(), k)

    def test_every_used_key_exists(self):
        used = set()
        for p in ADV.rglob("*.js"):
            used |= set(re.findall(r'\bt(?:r)?\("(adv\.[a-z0-9_.]+)"', p.read_text()))
        self.assertGreater(len(used), 300)
        for k in used:
            self.assertIn(k, self.o["dpl"], k)
            self.assertIn(k, self.o["den"], k)

    def test_no_american_wording_in_code_or_dictionaries(self):
        for p in sorted(ADV.rglob("*.js")):
            src = p.read_text()
            for lit in string_literals(src):
                if lit == "counties":
                    continue
                self.assertIsNone(BANNED.search(lit), f"{p.name}: {lit[:80]!r}")
            self.assertIsNone(WORDS.search(ALLOWED.sub("", src)), p.name)
        for lang in ("dpl", "den"):
            for k, v in self.o[lang].items():
                self.assertIsNone(BANNED.search(v), f"{lang}:{k}")
        for k, v in self.o["dpl"].items():
            self.assertIsNone(re.search(r"\bveterans?\b", v, re.I), k)
        self.assertEqual(self.o["dpl"]["adv.f.veterans"], "Weterani")

    def test_menu_matches_the_view_files(self):
        files = sorted(p.stem for p in (ADV / "views").glob("*.js"))
        self.assertEqual(sorted(self.o["menu"]), files)
        self.assertEqual(len(files), 10)
        self.assertEqual(
            self.o["names"],
            ["Energia i surowce", "Gospodarka", "Ludzie", "Dobrobyt i mieszkania", "Wiedza", "Ziemia", "Wojsko", "Handel", "Kultura", "Odkrywca"])

    def test_model_on_the_real_files(self):
        lv = self.o["levels"]
        self.assertEqual(lv["cities"]["rows"], 380)
        self.assertEqual(lv["states"]["rows"], 16)
        self.assertEqual(set(lv), {"cities", "states"})
        self.assertEqual(self.o["bad"], [], "fields with a missing label or description key")
        w = self.o["warsaw"]
        self.assertEqual(w["name"], "Warszawa")
        self.assertEqual(w["sub"], "mazowieckie")
        self.assertGreater(w["pop"], 1_800_000)
        self.assertGreater(w["gdp"], 5e11)
        self.assertGreater(w["density"], 3000)
        self.assertTrue(all(self.o["cellRows"]), "hexes of Polish land map to a powiat row")

    def test_each_land_cover_field_has_its_own_label(self):
        self.assertEqual(self.o["landLabels"], ["Lasy", "Pola uprawne", "Łąki i pastwiska", "Zabudowa"])

    def test_a_capacity_list_uses_one_unit(self):
        self.assertEqual(self.o["mw"]["mix"], ["26,9 GW", "6,5 GW", "0,5 GW", "0,04 GW"])
        self.assertEqual([v.replace("\u00a0", " ") for v in self.o["mw"]["small"]], ["6 656 MW", "127 MW"])

    def test_land_caveat_states_the_hex_size_of_the_grid(self):
        self.assertIn("8,7 km (65 km²)", self.o["careHex"].replace("\u00a0", " "))
        for d in ("dpl", "den"):
            self.assertNotIn("2 km", self.o[d]["adv.land.care1"])

    def test_rows_are_named_by_the_powiat(self):
        w = self.o["wolomin"]
        self.assertEqual(w["name"], "Powiat wołomiński")
        self.assertEqual(w["seat"], "Wołomin")

    def test_every_view_has_non_empty_columns(self):
        for vid, v in self.o["views"].items():
            self.assertEqual(v["mount"], "function", vid)
            self.assertTrue(v["fields"], f"{vid} lists no FIELDS")
            for k, n in v["fields"].items():
                self.assertGreater(n, 100, f"{vid}.{k}: only {n} of 380 powiats have a value")
            for k, n in v["sparse"].items():
                self.assertGreater(n, 0, f"{vid}.{k}: no powiat has a value")


if __name__ == "__main__":
    unittest.main()
