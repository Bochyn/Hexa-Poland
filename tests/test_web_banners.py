import json
import shutil
import subprocess
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { bannerCities, bannerOrder, bannerCut } from "./web/js/render/banners.js";
import { readFileSync } from "node:fs";
import { drawBanners } from "./web/js/render/banners.js";
import { Camera } from "./web/js/camera.js";
import { makeGrid } from "./web/js/hex.js";
const out = {};
const two = [
  { id: "a", name: "Mniejsze", cell: 5, population: 100, shared_cell: true },
  { id: "b", name: "Wieksze", cell: 5, population: 900 },
  { id: "c", name: "Samo", cell: 6, population: 50 },
  { id: "d", name: "Bravo", cell: 7, population: 70 },
  { id: "e", name: "Alfa", cell: 7, population: 70 },
  { id: "f", name: "Bez pola", cell: null, population: 10 },
  { id: "g", name: "Powiat", cell: 8, population: 900, seat_population: 100, tier: "city" },
  { id: "h", name: "Gmina", cell: 8, population: 500, tier: "town" },
];
out.two = bannerCities(two).map((c) => c.id);
const rk = Array.from({ length: 10 }, (_, i) => ({ id: "r" + i, name: "R" + i, cell: 100 + i, population: 1e6 - i, seat_population: 10000 * (i + 1) }));
rk.push({ id: "big", name: "Powiat", cell: 200, population: 900000, seat_population: 15000, tier: "city" });
out.order = bannerOrder(rk).map((c) => c.id);
out.cut = [bannerCut(bannerOrder(rk), 4).map((c) => c.id), bannerCut(bannerOrder(rk), 100).length];
const prec = [
  { id: "9001", name: "Duze", cell: 1, population: 900000, seat_population: 900000 },
  { id: "2469", name: "Katowice", cell: 2, population: 276563, seat_population: 276563, voivodeship_seat: true },
  { id: "1465", name: "Warszawa", cell: 3, population: 10, seat_population: 10, capital: true },
  { id: "9002", name: "Male", cell: 4, population: 5, seat_population: 5 },
];
for (let i = 0; i < 6; i++) prec.push({ id: "80" + i, name: "F" + i, cell: 10 + i, population: 800000 - i, seat_population: 800000 - i });
out.prec = bannerOrder(prec).map((c) => c.id);
out.precCut = bannerCut(bannerOrder(prec), 4).map((c) => c.id);
const all = JSON.parse(readFileSync("web/data/cities.json", "utf8"));
out.kept = bannerCities(all).map((c) => c.id);
const grid = makeGrid(JSON.parse(readFileSync("web/data/world.json", "utf8")).grid);
const frame = (x, y, scale) => {
  const cam = new Camera(818.4, 797.5);
  cam.resize(1600, 1000);
  Object.assign(cam, { x, y, scale });
  const nop = () => {};
  const ctx = new Proxy({ measureText: () => ({ width: 30 }), createLinearGradient: () => ({ addColorStop: nop }), save: nop, restore: nop }, {
    get: (t, k) => (k in t ? t[k] : nop), set: () => true,
  });
  const w = { grid, stateColor: [], raw: { owner: new Proxy([], { get: () => 0 }) }, cityByCell: new Map(all.map((c) => [c.cell, c])) };
  const state = { cities: all, selectedCity: null, hoverCell: -1, cityBadges: null };
  return drawBanners(ctx, cam, w, state, [], null).map((h) => h.city.id);
};
out.tatry = frame(462, 665, 5.5);
out.country = frame(409, 399, 1.15);
console.log(JSON.stringify(out));
"""

COLOURS_SCRIPT = """
import { drawBanners } from "./web/js/render/banners.js";
import { BANNER, NAVY } from "./web/js/palette.js";
import { readFileSync } from "node:fs";
import { Camera } from "./web/js/camera.js";
import { makeGrid } from "./web/js/hex.js";
const all = JSON.parse(readFileSync("web/data/cities.json", "utf8"));
const grid = makeGrid(JSON.parse(readFileSync("web/data/world.json", "utf8")).grid);
const paint = (selectedCity) => {
  const cam = new Camera(818.4, 797.5);
  cam.resize(1600, 1000);
  Object.assign(cam, { x: 462, y: 665, scale: 5.5 });
  const used = new Set(), nop = () => {};
  const ctx = new Proxy({ measureText: () => ({ width: 30 }), createLinearGradient: () => ({ addColorStop: nop }), save: nop, restore: nop }, {
    get: (t, k) => (k in t ? t[k] : nop),
    set: (t, k, v) => { if (k === "fillStyle" || k === "strokeStyle" || k === "shadowColor") used.add(String(v).toLowerCase()); return true; },
  });
  const w = { grid, stateColor: [[200, 40, 40]], raw: { owner: new Proxy([], { get: () => 0 }) }, cityByCell: new Map(all.map((c) => [c.cell, c])) };
  const state = { cities: all, selectedCity, hoverCell: -1, cityBadges: null };
  drawBanners(ctx, cam, w, state, [], null);
  return [...used];
};
const sel = all.find((c) => c.id === "1217");
console.log(JSON.stringify({ plain: paint(null), selected: paint(sel), banner: BANNER, navy: NAVY }));
"""

SELECTION_SCRIPT = """
import { drawBanners } from "./web/js/render/banners.js";
import { SELECT, BANNER } from "./web/js/palette.js";
import { readFileSync } from "node:fs";
import { Camera } from "./web/js/camera.js";
import { makeGrid } from "./web/js/hex.js";
globalThis.Path2D = class { addPath() {} };
const all = JSON.parse(readFileSync("web/data/cities.json", "utf8"));
const nation = JSON.parse(readFileSync("web/data/nation.json", "utf8"));
const grid = makeGrid(JSON.parse(readFileSync("web/data/world.json", "utf8")).grid);
const dashed = (id, scale) => {
  const city = all.find((c) => c.id === id);
  const cam = new Camera(818.4, 797.5);
  cam.resize(1600, 1000);
  Object.assign(cam, { x: city.x, y: city.y, scale });
  const nop = () => {}, strokes = [];
  let dash = [], style = "", width = 0;
  const ctx = new Proxy({ measureText: () => ({ width: 30 }), createLinearGradient: () => ({ addColorStop: nop }), save: nop, restore: nop,
    setLineDash: (d) => { dash = d; }, stroke: () => strokes.push([dash.join(), style, width]) },
    { get: (t, k) => (k in t ? t[k] : nop), set: (t, k, v) => { if (k === "strokeStyle") style = v; if (k === "lineWidth") width = v; return true; } });
  const w = { grid, stateColor: [], raw: { owner: new Proxy([], { get: () => 0 }) }, cityByCell: new Map(all.map((c) => [c.cell, c])) };
  drawBanners(ctx, cam, w, { cities: all, selectedCity: city, hoverCell: -1, cityBadges: null }, nation.yields, nation);
  return strokes.filter(([d, c, lw]) => d === SELECT.dash.join() && c === BANNER.selected && lw === SELECT.width).length;
};
console.log(JSON.stringify({ gdansk: dashed("2261", 8), sopot: dashed("2264", 8), warszawa: dashed("1465", 8) }));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebBannerColourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", COLOURS_SCRIPT],
                           cwd=ROOT, capture_output=True, text=True, check=True)
        cls.out = json.loads(r.stdout)

    def test_plates_and_text_take_their_colours_from_the_palette(self):
        b = self.out["banner"]
        for key in ("plate", "text"):
            self.assertIn(b[key].lower(), self.out["plain"], key)
        self.assertNotIn("rgb(200,40,40)", self.out["plain"])

    def test_the_selected_city_keeps_a_red_rim(self):
        self.assertIn(self.out["banner"]["selected"].lower(), self.out["selected"])
        self.assertNotIn(self.out["banner"]["selected"].lower(), self.out["plain"])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebBannerSelectionTests(unittest.TestCase):
    def test_selection_is_one_dashed_outline_round_plate_and_strip(self):
        r = subprocess.run(["node", "--input-type=module", "-e", SELECTION_SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(r.stdout), {"gdansk": 1, "sopot": 1, "warszawa": 1})


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebBannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT],
                           cwd=ROOT, capture_output=True, text=True, check=True)
        cls.out = json.loads(r.stdout)

    def test_two_cities_in_one_cell_only_the_larger_gets_a_banner(self):
        self.assertEqual(self.out["two"], ["b", "c", "e", "h"])

    def test_rank_and_cut_follow_the_plate_figure(self):
        self.assertEqual(self.out["order"][:3], ["r9", "r8", "r7"])
        self.assertEqual(self.out["order"].index("big"), 9)
        self.assertEqual(self.out["cut"], [["r9", "r8", "r7", "r6", "r5", "r4"], 11])

    def test_capital_then_voivodeship_seat_beat_a_bigger_town(self):
        self.assertEqual(self.out["prec"][:4], ["1465", "2469", "9001", "800"])
        self.assertEqual(self.out["precCut"], ["1465", "2469", "9001", "800", "801", "802"])
        self.assertNotIn("9002", self.out["precCut"])

    def test_zakopane_gets_a_banner_in_the_tatra_frame(self):
        self.assertIn("1217", self.out["tatry"])

    def test_whole_country_keeps_about_a_dozen_banners(self):
        self.assertTrue(10 <= len(self.out["country"]) <= 15, len(self.out["country"]))
        self.assertEqual(self.out["country"][0], "1465")

    def test_real_data_one_banner_per_cell(self):
        cities = json.loads((ROOT / "web/data/cities.json").read_text())
        kept = set(self.out["kept"])
        cells = Counter(c["cell"] for c in cities if c["id"] in kept)
        self.assertEqual([k for k, v in cells.items() if v > 1], [])

    def test_real_data_smaller_shared_city_gets_none(self):
        cities = json.loads((ROOT / "web/data/cities.json").read_text())
        kept = set(self.out["kept"])
        by_cell = {}
        for c in cities:
            by_cell.setdefault(c["cell"], []).append(c)
        shared = [c for c in cities if c.get("shared_cell")]
        self.assertTrue(shared)
        for c in shared:
            if max(x["population"] for x in by_cell[c["cell"]]) > c["population"]:
                self.assertNotIn(c["id"], kept, c["name"])


NAME_SCRIPT = """
import { drawBanners } from "./web/js/render/banners.js";
import { readFileSync } from "node:fs";
import { Camera } from "./web/js/camera.js";
import { makeGrid } from "./web/js/hex.js";
globalThis.Path2D = class { addPath() {} };
const all = JSON.parse(readFileSync("web/data/cities.json", "utf8"));
const nation = JSON.parse(readFileSync("web/data/nation.json", "utf8"));
const grid = makeGrid(JSON.parse(readFileSync("web/data/world.json", "utf8")).grid);
const city = all.find((c) => c.id === "2261");
const cam = new Camera(818.4, 797.5);
cam.resize(1600, 1000);
Object.assign(cam, { x: city.x, y: city.y, scale: 8 });
const nop = () => {}, texts = [];
const st = { font: "", letterSpacing: "0px" };
const ctx = new Proxy({ measureText: () => ({ width: 30 }), createLinearGradient: () => ({ addColorStop: nop }), save: nop, restore: nop, letterSpacing: "0px",
  fillText: (t) => texts.push([t, st.font, st.letterSpacing]) },
  { get: (t, k) => (k in st ? st[k] : k in t ? t[k] : nop), set: (t, k, v) => { st[k] = v; return true; } });
const w = { grid, stateColor: [], raw: { owner: new Proxy([], { get: () => 0 }) }, cityByCell: new Map(all.map((c) => [c.cell, c])) };
drawBanners(ctx, cam, w, { cities: all, selectedCity: city, hoverCell: -1, cityBadges: null }, nation.yields, nation);
console.log(JSON.stringify({ name: city.name, texts }));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebBannerNameTests(unittest.TestCase):
    def test_name_is_one_run_in_alegreya_sc_with_tracking(self):
        r = subprocess.run(["node", "--input-type=module", "-e", NAME_SCRIPT],
                           cwd=ROOT, capture_output=True, text=True, check=True)
        out = json.loads(r.stdout)
        hits = [t for t in out["texts"] if t[0] == out["name"]]
        self.assertEqual(len(hits), 1, out["texts"][:12])
        _, font, track = hits[0]
        self.assertIn("Alegreya SC", font)
        self.assertNotEqual(track, "0px")


PIN_SCRIPT = """
import { drawBanners, stillBanners } from "./web/js/render/banners.js";
import { readFileSync } from "node:fs";
import { Camera } from "./web/js/camera.js";
import { makeGrid } from "./web/js/hex.js";
globalThis.Path2D = class { addPath() {} };
const all = JSON.parse(readFileSync("web/data/cities.json", "utf8"));
const nation = JSON.parse(readFileSync("web/data/nation.json", "utf8"));
const grid = makeGrid(JSON.parse(readFileSync("web/data/world.json", "utf8")).grid);
const nop = () => {};
const ctx = new Proxy({ measureText: (t) => ({ width: String(t).length * 6 }), createLinearGradient: () => ({ addColorStop: nop }), save: nop, restore: nop },
  { get: (t, k) => (k in t ? t[k] : nop), set: () => true });
const w = { grid, stateColor: [], raw: { owner: new Proxy([], { get: () => 0 }) }, cityByCell: new Map(all.map((c) => [c.cell, c])) };
const camAt = (px, scale = 1.7) => { const cam = new Camera(818.4, 797.5); cam.resize(390, 844); Object.assign(cam, { x: 374 + px / scale, y: 120, scale }); return cam; };
const at = (cam, c) => cam.toScreen(grid.cx(c.cell), grid.cy(c.cell));
const inView = (cam, c) => { const [sx, sy] = at(cam, c); return sx > 20 && sx < 370 && sy > 60 && sy < 800; };
const plates = (cam, st) => drawBanners(ctx, cam, w, st, nation.yields, nation).map((h) => ({ city: h.city, off: Math.round(h.x + h.w / 2 - at(cam, h.city)[0]), h: h.h }));
const view = () => ({ cities: all, selectedCity: null, hoverCell: -1, cityBadges: null, bannerMemo: { hold: false } });
const sig = (list) => list.map((r) => `${r.city.id}:${r.off}:${r.h}`).sort().join(" ");
const fresh = (px, scale) => plates(camAt(px, scale), view());
const camOver = (x, y, scale) => { const cam = new Camera(818.4, 797.5); cam.resize(390, 844); Object.assign(cam, { x, y, scale }); return cam; };
const places = [[374, 120], [530, 368], [400, 600], [550, 500], [250, 300]];
let stillSame = true, aboveRest = 0;
for (const scale of [1.3, 1.7, 3]) for (const [x, y] of places) {
  const calm = view();
  const atRest = sig(plates(camOver(x, y, scale), calm));
  calm.bannerMemo.hold = true;
  for (let i = 0; i < 10; i++) stillSame &&= sig(plates(camOver(x, y, scale), calm)) === atRest;
  for (let px = 12; px <= 1500; px += 12) {
    const cam = camOver(x + px / scale, y, scale);
    aboveRest = Math.max(aboveRest, plates(cam, calm).length - plates(cam, view()).length);
  }
}
const live = view();
plates(camAt(0), live);
live.bannerMemo.hold = true;
let prev = null, lost = 0, changed = 0, offCentre = 0, most = 0, mostAtRest = 0;
for (let px = 0; px <= 240; px += 8) {
  const cam = camAt(px), now = plates(cam, live);
  for (const p of prev || []) {
    const q = now.find((r) => r.city === p.city);
    if (!q) lost += inView(cam, p.city) ? 1 : 0;
    else if (q.off !== p.off || q.h !== p.h) changed++;
  }
  offCentre += now.filter((r) => Math.abs(r.off) > 1).length;
  most = Math.max(most, now.length);
  mostAtRest = Math.max(mostAtRest, fresh(px).length);
  prev = now;
}
const rest = [1.7, 3].map((scale) => {
  const st = view();
  plates(camAt(0, scale), st);
  st.bannerMemo.hold = true;
  let held = 0, calmest = 0;
  for (let i = 0; i < 3; i++) {
    for (const px of [...Array(16).keys()].map((k) => k * 40).concat([...Array(16).keys()].map((k) => 600 - k * 40))) {
      held = Math.max(held, plates(camAt(px, scale), st).length);
      calmest = Math.max(calmest, fresh(px, scale).length);
    }
  }
  st.bannerMemo.hold = false;
  return { same: sig(plates(camAt(0, scale), st)) === sig(fresh(0, scale)), held, calmest };
});
const still = plates(camAt(0), stillBanners(view(), 390));
console.log(JSON.stringify({ lost, changed, offCentre, stillSame, aboveRest, most, mostAtRest, rest, stillSlid: still.filter((r) => Math.abs(r.off) > 1).length, shown: prev.length }));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebBannerPinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", PIN_SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.out = json.loads(r.stdout)

    def test_a_pan_takes_no_plate_from_a_city_in_view_and_changes_none(self):
        self.assertGreater(self.out["shown"], 2)
        self.assertEqual(self.out["lost"], 0)
        self.assertEqual(self.out["changed"], 0)

    def test_the_plates_of_a_view_at_rest_do_not_depend_on_the_way_there(self):
        for r in self.out["rest"]:
            self.assertTrue(r["same"])

    def test_holding_the_map_adds_no_plates(self):
        self.assertTrue(self.out["stillSame"])
        self.assertLessEqual(self.out["most"], self.out["mostAtRest"] + 2)
        for r in self.out["rest"]:
            self.assertLessEqual(r["held"], r["calmest"] + 2)
        self.assertLessEqual(self.out["aboveRest"], 6)

    def test_a_live_plate_stays_centred_on_its_city(self):
        self.assertEqual(self.out["offCentre"], 0)

    def test_a_still_image_keeps_plates_inside_its_frame(self):
        self.assertGreater(self.out["stillSlid"], 0)


if __name__ == "__main__":
    unittest.main()
