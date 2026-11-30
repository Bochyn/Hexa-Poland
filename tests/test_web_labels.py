import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { readFileSync } from "node:fs";
import { setLang } from "./web/js/i18n.js";
import { namedAfterPowiat, seatKind, shownPopulation } from "./web/js/country.js";
import { powiatNote } from "./web/js/ui/infoPanel.js";
import { peopleCount, peopleWord } from "./web/js/ext/cityView/fmt.js";
import { barStats } from "./web/js/ui/topbar.js";
import { hasIcon } from "./web/js/icons.js";
import { keyDigits, legendBins, lensValueAt } from "./web/js/ui/lenses.js";
import { pct } from "./web/js/format.js";
import { drawBanners } from "./web/js/render/banners.js";
import "./web/js/app/share.js";
import { finderEntries, findPowiat } from "./web/js/app/finder.js";
import { Camera } from "./web/js/camera.js";
import { makeGrid } from "./web/js/hex.js";

globalThis.Path2D = class {};
const read = (n) => JSON.parse(readFileSync(`web/data/${n}.json`, "utf8"));
const cities = read("cities"), nation = read("nation"), lenses = read("lenses"), world = read("world");
const by = (name) => cities.find((c) => c.name === name);
const out = {};
const ring = by("Powiat krakowski"), land = by("Wieliczka"), city = by("Kraków"), town = cities.find((c) => c.tier === "town");
out.named = [ring, land, city, town].map(namedAfterPowiat);
out.shown = [ring, land, city, town].map((c) => [shownPopulation(c), c.population, c.seat_population ?? null]);
out.rings = cities.filter(namedAfterPowiat).length;
const noTown = by("Powiat suwalski");
out.kinds = [ring, noTown, land, city, town].map(seatKind);
out.kindCount = cities.filter((c) => seatKind(c) === "gmina").length;
setLang("pl");
out.notePl = [powiatNote(ring), powiatNote(land)];
out.noTownPl = [powiatNote(noTown), findPowiat(finderEntries(cities), "powiat suwalski")[0].sub];
out.finder = [findPowiat(finderEntries(cities), "powiat krakowski")[0], findPowiat(finderEntries(cities), "aleksandrow lodzki")[0], findPowiat(finderEntries(cities), "wieliczka")[0]].map((h) => [h.label, h.sub]);
out.peoplePl = [1, 2, 5, 22, 25, 112, 823, 1825, 12400].map(peopleCount);
out.wordPl = [1, 3, 14, 1823].map(peopleWord);
setLang("en");
out.noteEn = [powiatNote(ring), powiatNote(land)];
out.noTownEn = powiatNote(noTown);
out.peopleEn = [1, 823, 12400].map(peopleCount);
setLang("pl");

out.bar = barStats(nation).map((d) => d.key);
const gap = JSON.parse(JSON.stringify(nation));
for (const o of [gap, gap.nation ?? {}]) { o.population = null; o.unemployment = null; }
out.barGap = barStats(gap).map((d) => d.key);
out.keys = Object.fromEntries(lenses.lenses.filter((l) => l.format === "pct").map((l) => {
  const bins = legendBins(l), d = keyDigits(l, bins);
  return [l.id, [d, bins.slice(1).map((b) => pct(lensValueAt(l, b.t0), d))]];
}));
out.keyOther = keyDigits(lenses.lenses.find((l) => l.format !== "pct"), []);
out.lensIcons = lenses.lenses.filter((l) => !hasIcon(l.icon)).map((l) => l.id);

const grid = makeGrid(world.grid);
const texts = (target) => {
  const cam = new Camera(818.4, 797.5);
  cam.resize(1600, 1000);
  Object.assign(cam, { x: grid.cx(target.cell), y: grid.cy(target.cell), scale: 9 });
  const nop = () => {}, seen = [];
  const ctx = new Proxy({ measureText: (s) => ({ width: String(s).length * 6 }), createLinearGradient: () => ({ addColorStop: nop }), save: nop, restore: nop,
    fillText: (s) => seen.push(String(s)) }, { get: (o, k) => (k in o ? o[k] : nop), set: () => true });
  const w = { grid, stateColor: [], raw: { owner: new Proxy([], { get: () => 0 }) }, cityByCell: new Map(cities.map((c) => [c.cell, c])) };
  drawBanners(ctx, cam, w, { cities: [target], selectedCity: target, hoverCell: -1, cityBadges: null }, nation.yields, nation);
  return seen;
};
out.ringPlate = texts(ring);
out.cityPlate = texts(cities.find((c) => c.tier === "city" && c.gdp_estimated === false && c.yields?.gold != null));
out.townPlate = texts(town);
out.ringFacts = { est: ring.gdp_estimated, lower: ring.production_lower_bound };
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class LabelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        cls.o = json.loads(r.stdout)

    def test_a_powiat_named_after_itself_carries_its_own_residents(self):
        o = self.o
        self.assertEqual(o["named"], [True, False, False, False])
        self.assertEqual(o["rings"], 45)
        ring, land, city, town = o["shown"]
        self.assertEqual(ring[0], ring[1])
        self.assertNotEqual(ring[1], ring[2])
        self.assertEqual(land[0], land[2])
        self.assertEqual(city[0], city[1])
        self.assertEqual(town[0], town[1])

    def test_the_largest_town_is_not_called_the_seat(self):
        self.assertEqual(self.o["notePl"], ["największe miasto: Skawina", "siedziba: Wieliczka"])
        self.assertEqual(self.o["noteEn"][0], "largest town: Skawina")
        self.assertIn('t({ seat: "card.seat", largest: "card.largest", gmina: "card.gmina" }[seatKind(c)], { name: c.seat_name })', (ROOT / "web/js/app/share.js").read_text(encoding="utf-8"))
        self.assertEqual(self.o["finder"], [
            ["Powiat krakowski", "największe miasto: Skawina · woj. małopolskie"],
            ["Aleksandrów Łódzki", "Powiat zgierski · woj. łódzkie"],
            ["Powiat wielicki", "Wieliczka · woj. małopolskie"],
        ])

    def test_a_powiat_without_a_town_names_its_largest_gmina(self):
        o = self.o
        self.assertEqual(o["kinds"], ["largest", "gmina", "seat", "seat", "seat"])
        self.assertEqual(o["kindCount"], 1)
        self.assertEqual(o["noTownPl"], ["największa gmina: Suwałki", "największa gmina: Suwałki · woj. podlaskie"])
        self.assertEqual(o["noTownEn"], "largest gmina: Suwałki")

    def test_the_plate_of_a_ring_powiat_shows_the_powiat_and_marks_an_estimate(self):
        o = self.o
        ring = o["ringPlate"]
        self.assertIn("Powiat krakowski", " ".join(ring))
        self.assertIn("305", ring)
        self.assertNotIn("24", ring)
        self.assertTrue(o["ringFacts"]["est"])
        self.assertTrue(any(t.startswith("≈") for t in ring), ring)
        self.assertFalse(any(t.startswith("≈") for t in o["cityPlate"]), o["cityPlate"])

    def test_a_town_without_yields_gets_no_row_of_dashes(self):
        self.assertNotIn("–", self.o["townPlate"])
        self.assertTrue(self.o["townPlate"])

    def test_people_take_the_form_the_number_asks_for(self):
        self.assertEqual(self.o["peoplePl"], ["1 osoba", "2 osoby", "5 osób", "22 osoby", "25 osób", "112 osób", "823 osoby",
                                              "1,8 tys. osób", "12 tys. osób"])
        self.assertEqual(self.o["wordPl"], ["osoba", "osoby", "osób", "osoby"])
        self.assertEqual(self.o["peopleEn"], ["1 person", "823 people", "12k people"])

    def test_the_bar_leaves_out_a_figure_the_data_does_not_have(self):
        nation = json.loads((ROOT / "web/data/nation.json").read_text(encoding="utf-8"))
        has = (nation.get("nation") or nation).get("unemployment") is not None
        want = ["population"] + [y["key"] for y in nation["yields"]] + (["unemployment"] if has else [])
        self.assertEqual(self.o["bar"], want)
        self.assertNotIn("unemployment", self.o["barGap"])
        self.assertNotIn("population", self.o["barGap"])

    def test_one_key_writes_every_percentage_with_the_same_decimals(self):
        self.assertIsNone(self.o["keyOther"])
        self.assertIn("unemployment", self.o["keys"])
        for lens, (digits, ticks) in self.o["keys"].items():
            decimals = {len(t.rstrip("%").split(",")[1]) if "," in t else 0 for t in ticks}
            self.assertEqual(decimals, {digits}, f"{lens}: {ticks}")
        self.assertEqual(self.o["keys"]["unemployment"][0], 1)

    def test_every_lens_has_a_drawn_icon(self):
        self.assertEqual(self.o["lensIcons"], [])


class WiringTests(unittest.TestCase):
    def test_the_report_of_unemployment_points_at_its_own_lens(self):
        src = (ROOT / "web/js/ui/yieldReport.js").read_text(encoding="utf-8")
        self.assertIn('unemployment: "unemployment"', src)

    def test_shortcuts_stay_off_behind_a_modal_board(self):
        src = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        guard = src.index('document.querySelector(".cc-back, .finder-back:not(.leaving)")')
        self.assertLess(guard, src.index('if (k === "?") { e.preventDefault(); help.toggle(); return; }'))
        self.assertGreater(guard, src.index('if (k === "Escape") { escape(); return; }'))

    def test_file_names_use_the_one_slug(self):
        for path in ("web/js/main.js", "web/js/app/share.js"):
            src = (ROOT / path).read_text(encoding="utf-8")
            self.assertIn("const slug = slugify;", src)
            self.assertNotIn('.normalize("NFD")', src)

    def test_the_finder_says_to_drop_the_word_only_when_it_was_typed(self):
        src = (ROOT / "web/js/app/finder.js").read_text(encoding="utf-8")
        self.assertIn('t(/powiat/i.test(q) ? "find.empty" : "find.none")', src)
        self.assertIn('if (e.key !== "Tab") return;', src)

    def test_the_headline_figures_of_a_powiat_carry_their_year(self):
        src = (ROOT / "web/js/ext/cityView/screen.js").read_text(encoding="utf-8")
        for indicator in ("unemployment", "median_wage", "price_m2"):
            self.assertIn(f'yearOf("{indicator}")', src)
        nation = json.loads((ROOT / "web/data/nation.json").read_text(encoding="utf-8"))
        years = {i["id"]: i.get("year") for i in nation["indicators"]}
        self.assertTrue(all(years.get(i) for i in ("unemployment", "median_wage", "price_m2")))

    def test_a_row_that_shows_one_line_takes_its_hidden_buttons_out_of_the_tab_order(self):
        css = (ROOT / "web/css/style.css").read_text(encoding="utf-8")
        self.assertIn(".yields > .wrapped, .lens-quick > .wrapped { visibility: hidden; }", css)
        src = (ROOT / "web/js/ui/topbar.js").read_text(encoding="utf-8")
        self.assertIn('child.classList.toggle("wrapped", child.offsetTop > top + 2)', src)
        self.assertIn('watchWrapped(document.getElementById("lens-quick"));', src)

    def test_the_tabs_wrap_only_where_there_is_height_for_them(self):
        css = (ROOT / "web/css/cityview.css").read_text(encoding="utf-8")
        self.assertIn("@media (pointer: fine) and (min-width: 701px) and (min-height: 501px) {", css)
        src = (ROOT / "web/js/ext/cityView/screen.js").read_text(encoding="utf-8")
        pressed = src.index("chosen = b.dataset.tab;")
        self.assertLess(src.index("runSpy();", pressed) - pressed, 60)

    def test_the_legend_names_the_year_of_the_lens(self):
        src = (ROOT / "web/js/ui/lenses.js").read_text(encoding="utf-8")
        self.assertIn('lens.year != null ? String(lens.year).replace("-", "–")', src)
        lenses = json.loads((ROOT / "web/data/lenses.json").read_text(encoding="utf-8"))["lenses"]
        self.assertTrue(all(lens.get("year") for lens in lenses))


if __name__ == "__main__":
    unittest.main()
