import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { setLang } from "./web/js/i18n.js";
import { int, dec } from "./web/js/format.js";
import { levelAt, visibleClasses, needsRegional, prepareRoads, placePlates, plateAt, LEVEL_MIN_RPX } from "./web/js/render/roads.js";
import { renderRoadPanel } from "./web/js/ui/roadPanel.js";
import PL from "./web/js/i18n/roads-pl.js";
import EN from "./web/js/i18n/roads-en.js";
import { readFileSync } from "node:fs";

const line = (x0, y0, x1, y1, n = 20) => {
  const a = [];
  for (let i = 0; i <= n; i++) a.push(x0 + ((x1 - x0) * i) / n, y0 + ((y1 - y0) * i) / n);
  return a;
};
const road = (id, cls, level, ln, extra = {}) => ({
  id, class: cls, number: id, label: id, level, length_km: 100, powiaty: [],
  geom: [0, 1, 2].map((k) => (k >= level ? [ln] : null)), ...extra,
});
const roads = { roads: [
  road("A2", "motorway", 0, line(0, 100, 400, 100)),
  road("A4", "motorway", 0, line(0, 100, 400, 110)),
  road("S8", "expressway", 0, line(200, 0, 200, 300)),
  road("DK7", "national", 1, line(50, 50, 350, 250)),
  road("DK-", "national", 1, line(50, 280, 350, 280), { number: null, label: null }),
], rail: [{ id: "rail-1", kind: "rail", line: "1", tier: "main", level: 1, geom: [null, [line(0, 0, 100, 100)], [line(0, 0, 100, 100)]] }] };
const regional = { roads: [road("DW100", "regional", 2, line(100, 200, 300, 200), { number: "DW100", label: "DW 100" })] };
const vp = { x0: 0, y0: 0, x1: 400, y1: 300, s: 2, dpr: 1 };

const out = {};
out.levels = [0, 8, 13.9, 14, 27.9, 28, 60].map((r) => [r, levelAt(r), visibleClasses(r), needsRegional(r)]);
out.min = LEVEL_MIN_RPX;

const prep0 = prepareRoads(roads, null);
const ids = (p) => p.map((x) => x.id);
const overlap = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
const p8 = placePlates(prep0, vp, 8, []);
out.p8 = ids(p8);
const p14 = placePlates(prep0, vp, 14, []);
out.p14 = ids(p14);
out.p28 = ids(placePlates(prepareRoads(roads, regional), vp, 28, []));
out.p14noReg = ids(placePlates(prepareRoads(roads, regional), vp, 14, []));
out.overlap = p14.some((a, i) => p14.some((b, j) => j > i && overlap(a, b)));
const taken = p14.map((p) => [p.x, p.y, p.x + p.w, p.y + p.h]);
out.takenRespected = placePlates(prep0, vp, 14, taken.slice(0, 1)).every((p) => !overlap(p, { x: taken[0][0], y: taken[0][1], w: taken[0][2] - taken[0][0], h: taken[0][3] - taken[0][1] }));
out.capped = placePlates(prep0, vp, 14, [], { cap: 1 }).length;
const pl = p14[0];
out.hit = [plateAt(p14, pl.x + 1, pl.y + 1), plateAt(p14, -50, -50), pl.id];
const worldX = (plates, v) => { const q = plates.find((x) => x.id === "A2"); return Math.round(v.x0 + (q.x + q.w / 2) / v.s); };
const keep = new Map(), vpPan = { ...vp, x0: 60, x1: 460 };
out.keep = [worldX(placePlates(prep0, vp, 8, [], { keep }), vp), worldX(placePlates(prep0, vpPan, 8, [], { keep }), vpPan), worldX(placePlates(prep0, vpPan, 8, []), vpPan)];

const file = {
  vintage: { traffic: "GDDKiA GPR 2025" },
  traffic_rule: "GPR 2025 measures national roads only.", traffic_rule_pl: "GPR 2025 mierzy tylko drogi krajowe.",
  classes: [{ id: "motorway", name: "Motorway", name_pl: "Autostrada" }, { id: "regional", name: "Regional road", name_pl: "Droga wojewódzka" }],
  rail_tiers: [{ id: "main", name: "Main line", name_pl: "Linia magistralna" }],
};
const A2 = { id: "A2", class: "motorway", number: "A2", label: "A2", length_km: 475.3, powiaty: ["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9", "p10"],
  traffic: { sdrr: 31234, hgv: 7012, sdrr_peak: 70000, peak_section: { id: "1", name: "Sekcja <b>X</b>" }, sections: 61, measured_km: 470.1 },
  corridor: { rank: 1, value: 9120, value_peak: 17402, work: 5756000, length_km: 631.2 } };
const DW = { id: "DW100", class: "regional", number: "DW100", label: "DW 100", length_km: 80.5, powiaty: ["p1"], traffic: null, corridor: null };
const RAIL = { id: "rail-1", kind: "rail", line: "1", tier: "main", length_km: 300, tracks_max: 2, electrified: true, powiaty: ["p1"], traffic: null };
const names = { p1: "Warszawa", p2: "Mal<ice>" };
out.panel = {};
for (const l of ["pl", "en"]) {
  setLang(l);
  const c = { file, powiatName: (id) => names[id] ?? id };
  out.panel[l] = { a2: renderRoadPanel(A2, c), dw: renderRoadPanel(DW, c), rail: renderRoadPanel(RAIL, c),
    railFile: renderRoadPanel({ id: "rail-unnumbered-main", line: null, tier: "main", length_km: 5, tracks_max: 2, electrified: true, powiaty: [], traffic: null }, c),
    fmt: { sdrr: int(31234), hgv: int(7012), peak: int(70000), sections: int(61), km: dec(470.1, 1), len: dec(475.3, 1), work: int(5756000), mean: int(9120), pk: int(17402) } };
}
out.dictKeys = { pl: Object.keys(PL), en: Object.keys(EN) };
const src = readFileSync("./web/js/ui/roadPanel.js", "utf8");
out.used = [...new Set([...src.matchAll(/"(roads\\.[\\w.]+)"/g)].map((m) => m[1]))];
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebRoadsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT,
                           capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)

    def test_levels(self):
        self.assertEqual(self.o["min"], [0, 14, 28])
        for rpx, level, vis, reg in self.o["levels"]:
            want = 0 if rpx < 14 else 1 if rpx < 28 else 2
            self.assertEqual(level, want, rpx)
            self.assertEqual(reg, rpx >= 28, rpx)
            self.assertEqual("motorway" in vis["roads"] and "expressway" in vis["roads"], True)
            self.assertEqual("national" in vis["roads"], rpx >= 14, rpx)
            self.assertEqual("regional" in vis["roads"], rpx >= 28, rpx)
            self.assertEqual("main" in vis["rail"], rpx >= 14, rpx)
            self.assertEqual("secondary" in vis["rail"], rpx >= 28, rpx)

    def test_plates_visible_classes_and_numbers(self):
        self.assertEqual(set(self.o["p8"]), {"A2", "A4", "S8"})
        self.assertNotIn("DK7", self.o["p8"])
        self.assertIn("DK7", self.o["p14"])
        self.assertNotIn("DK-", self.o["p14"])
        self.assertNotIn("DW100", self.o["p14noReg"])
        self.assertIn("DW100", self.o["p28"])
        self.assertEqual(self.o["p14"][0], "A2")

    def test_plates_do_not_overlap(self):
        self.assertFalse(self.o["overlap"])
        self.assertTrue(self.o["takenRespected"])
        self.assertEqual(self.o["capped"], 1)

    def test_plate_hit(self):
        hit, miss, first = self.o["hit"]
        self.assertEqual(hit, first)
        self.assertIsNone(miss)

    def test_a_kept_plate_stays_at_its_point_of_the_road_through_a_pan(self):
        first, panned, free = self.o["keep"]
        self.assertEqual(panned, first)
        self.assertNotEqual(free, first)

    def test_panel_with_traffic(self):
        for lang in ("pl", "en"):
            p = self.o["panel"][lang]
            html, f = p["a2"], p["fmt"]
            for key in ("sdrr", "hgv", "peak", "sections", "km", "work", "mean", "pk", "len"):
                self.assertIn(f[key], html, (lang, key))
            self.assertIn("GPR 2025", html)
            self.assertIn("#1", html)
        self.assertIn("Autostrada", self.o["panel"]["pl"]["a2"])
        self.assertIn("Motorway", self.o["panel"]["en"]["a2"])
        self.assertIn("31\u00a0234", self.o["panel"]["pl"]["a2"])
        self.assertIn("31,234", self.o["panel"]["en"]["a2"])

    def test_panel_without_traffic(self):
        for lang, note in (("pl", "GPR 2025 mierzy tylko drogi krajowe."), ("en", "GPR 2025 measures national roads only.")):
            for key in ("dw", "rail"):
                html = self.o["panel"][lang][key]
                self.assertIn(note, html)
                traffic = re.search(r'<section class="road-traffic">(.*?)</section>', html).group(1)
                self.assertNotRegex(re.sub(r"<[^>]+>", "", traffic).replace(note, "").replace("Ruch", "").replace("Traffic", ""), r"\d")

    def test_rail_from_the_file_without_kind_or_number(self):
        for lang, tier in (("pl", "Linia magistralna"), ("en", "Main line")):
            self.assertIn(tier, self.o["panel"][lang]["railFile"])

    def test_panel_escapes(self):
        html = self.o["panel"]["en"]["a2"]
        self.assertNotIn("<b>X</b>", html)
        self.assertIn("&lt;b&gt;X&lt;/b&gt;", html)
        self.assertIn("Mal&lt;ice&gt;", html)
        self.assertNotIn("Mal<ice>", html)

    def test_dictionaries(self):
        pl, en = set(self.o["dictKeys"]["pl"]), set(self.o["dictKeys"]["en"])
        self.assertEqual(pl, en)
        self.assertTrue(set(self.o["used"]) <= pl, set(self.o["used"]) - pl)


WIRING_SCRIPT = """
import { readFileSync } from "node:fs";
globalThis.document = {};
globalThis.Image = class { set src(v) { this.onerror?.(); } };
globalThis.fetch = () => Promise.resolve({ ok: false });
const { prepareWorld } = await import("./web/js/world.js");
const { prepareRoads, placePlates, createRoadLayer, bannerBoxes, plateStyle, ROAD_STYLE } = await import("./web/js/render/roads.js");
const read = (n) => JSON.parse(readFileSync(`web/data/${n}.json`, "utf8"));
const world = read("world"), cities = read("cities"), nation = read("nation"), roads = read("roads"), regional = read("roads_regional");
const w = prepareWorld(world, cities, {});
w.cityByCell ??= new Map();
const warsaw = cities.find((c) => c.name === "Warszawa");
const ctx = new Proxy({}, { get: (_, k) => (k === "measureText" ? (s) => ({ width: String(s).length * 6 }) : () => {}), set: () => true });
const overlap = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
const vpAt = (Rpx, c) => {
  const s = Rpx / w.grid.R, W = 1400 + 320, H = 800 + 320, cx = w.grid.cx(c.cell), cy = w.grid.cy(c.cell);
  return { x0: cx - W / 2 / s, y0: cy - H / 2 / s, x1: cx + W / 2 / s, y1: cy + H / 2 / s, s, dpr: 1, cssW: W, cssH: H };
};
const app = { state: { cities }, data: { roads, roads_regional: regional, nation } };
const out = { banners: [] };
out.style = { A: plateStyle("motorway"), S: plateStyle("expressway"), DK: plateStyle("national"), DW: plateStyle("regional"), minor: ROAD_STYLE.plateMinor, major: ROAD_STYLE.plate };
{
  const vp = vpAt(60, warsaw);
  const sum = (a) => a.reduce((t, r) => t + (r[3] - r[1]), 0);
  const plain = bannerBoxes(ctx, vp, w, app);
  const badges = new Map(cities.map((c) => [c.id, { label: "CITY", color: "#4A6670" }]));
  const tabbed = bannerBoxes(ctx, vp, w, { ...app, state: { cities, cityBadges: badges } });
  out.badges = { plain: sum(plain), tabbed: sum(tabbed), n: [plain.length, tabbed.length] };
}
for (const Rpx of [8, 14, 30, 60]) {
  const vp = vpAt(Rpx, warsaw);
  const rects = bannerBoxes(ctx, vp, w, app);
  const plates = placePlates(prepareRoads(roads, regional), vp, Rpx, rects, { margin: 160 });
  const boxes = rects.map(([x0, y0, x1, y1]) => ({ x: x0, y: y0, w: x1 - x0, h: y1 - y0 }));
  out.banners.push({ Rpx, rects: rects.length, plates: plates.length, hits: plates.filter((p) => boxes.some((b) => overlap(p, b))).length });
}

const asked = [], layers = [], opened = [];
const fake = {
  data: { roads, roads_regional: null, nation }, state: { cities }, invalidate() {},
  loadData(n) { asked.push(n); return Promise.resolve(n === "roads_regional" ? regional : roads).then((d) => { fake.data[n] = d; return d; }); },
  registerStaticLayer(l) { layers.push(l); return () => {}; },
};
const handle = createRoadLayer(fake, { onOpen: (id) => opened.push(id) });
await Promise.resolve(); await Promise.resolve();
out.z = layers.map((l) => [l.id, l.z]);
const vp = vpAt(14, warsaw);
const o = (Rpx) => ({ Rpx, lens: null, selectedCity: null });
const [lines, platesLayer] = layers;
out.regionalAsked = () => asked.filter((n) => n === "roads_regional").length;
lines.draw(ctx, vp, w, o(14));
platesLayer.draw(ctx, vp, w, o(14));
out.askedAt14 = [...asked];
lines.draw(ctx, vpAt(30, warsaw), w, o(30));
lines.draw(ctx, vpAt(30, warsaw), w, o(30));
out.askedAt30 = [...asked];
out.tip = platesLayer.tooltip({ id: "A2" });
const hidden = [];
const off = createRoadLayer({ ...fake, registerStaticLayer(l) { hidden.push(l); return () => {}; } }, { visible: () => false });
await Promise.resolve(); await Promise.resolve();
out.offVisible = hidden.map((l) => l.visible());
platesLayer.draw(ctx, vp, w, o(14));
const p = handle.plates[0];
const toWorld = (sx, sy) => [vp.x0 + sx / vp.s, vp.y0 + sy / vp.s];
const [wx, wy] = toWorld(p.x + p.w / 2, p.y + p.h / 2);
const item = platesLayer.hit(wx, wy);
out.hit = { plate: p.id, item, miss: platesLayer.hit(vp.x0 - 100, vp.y0 - 100), clicked: platesLayer.click(item, {}), opened };
console.log(JSON.stringify({ ...out, regionalAsked: undefined, regionalCount: out.regionalAsked() }));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebRoadsWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", WIRING_SCRIPT], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-2000:]
        cls.o = json.loads(r.stdout.strip().splitlines()[-1])

    def test_no_plate_stands_under_a_banner(self):
        close = [b for b in self.o["banners"] if b["Rpx"] >= 14]
        for b in close:
            self.assertGreater(b["rects"], 0, b)
            self.assertGreater(b["plates"], 0, b)
        for b in self.o["banners"]:
            self.assertEqual(b["hits"], 0, b)

    def test_layers_sit_around_the_city_tiles(self):
        z = dict(self.o["z"])
        self.assertEqual(z["roads"], 55)
        self.assertTrue(68 < z["road-plates"] < 70)

    def test_regional_file_waits_for_level_two(self):
        self.assertEqual(self.o["askedAt14"], ["roads"])
        self.assertIn("roads_regional", self.o["askedAt30"])
        self.assertEqual(self.o["regionalCount"], 1)

    def test_switch_off_hides_both_layers(self):
        self.assertEqual(self.o["offVisible"], [False, False])

    def test_plate_tooltip_names_road_and_class(self):
        self.assertIn("<b>A2</b>", self.o["tip"])
        self.assertIn("Autostrada" if "Autostrada" in self.o["tip"] else "Motorway", self.o["tip"])

    def test_minor_plates_for_national_and_regional_roads(self):
        st = self.o["style"]
        self.assertEqual(st["DK"], st["minor"])
        self.assertEqual(st["DW"], st["minor"])
        self.assertEqual(st["A"], st["major"])
        self.assertEqual(st["S"], st["major"])
        self.assertNotEqual(st["major"]["fill"], st["minor"]["fill"])

    def test_type_tabs_make_banner_boxes_taller(self):
        b = self.o["badges"]
        self.assertGreater(b["tabbed"], b["plain"], b)

    def test_a_plate_is_hit_and_opens_its_road(self):
        h = self.o["hit"]
        self.assertEqual(h["item"], {"id": h["plate"]})
        self.assertIsNone(h["miss"])
        self.assertTrue(h["clicked"])
        self.assertEqual(h["opened"], [h["plate"]])

    def test_main_loads_roads_at_once_and_the_regional_file_later(self):
        src = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        eager = re.search(r"const EAGER_DATA = \[(.*?)\];", src).group(1)
        self.assertIn('"roads"', eager)
        self.assertNotIn("roads_regional", eager)

    def test_the_old_road_and_trade_layers_are_gone(self):
        self.assertFalse((ROOT / "web/js/ext/layers/trade.js").exists())
        index = (ROOT / "web/js/ext/layers/index.js").read_text(encoding="utf-8")
        layers = (ROOT / "web/js/ext/layers/layers.js").read_text(encoding="utf-8")
        art = (ROOT / "web/js/render/art/improvements.js").read_text(encoding="utf-8")
        for src in (index, layers):
            self.assertNotRegex(src, r"tradeRail|id: \"trade\"|drawRail|drawRoads")
        self.assertNotRegex(art, r"export function (drawRoads|drawRail|prepareNetwork|routeArc)")


if __name__ == "__main__":
    unittest.main()


DRAW_SCRIPT = """
import { drawRoads } from "./web/js/render/roads.js";
import { ROAD_LINES } from "./web/js/palette.js";
const line = [0, 0, 100, 100];
const g = (c) => ({ lines: [line], path: null });
const by = Object.fromEntries(Object.keys(ROAD_LINES).map((c) => [c, g(c)]));
const strokes = [];
const ctx = { save() {}, restore() {}, setLineDash() {}, beginPath() {}, moveTo() {}, lineTo() {}, lineWidth: 0, strokeStyle: "", stroke() { strokes.push([this.strokeStyle, this.lineWidth]); } };
drawRoads(ctx, { level: () => by }, { s: 1 }, 60);
console.log(JSON.stringify(strokes));
"""


ROAD_RED = "#C8352F"


@unittest.skipUnless(shutil.which("node"), "node not installed")
class RoadLineTests(unittest.TestCase):
    def test_each_class_is_drawn_with_its_palette_colour_and_the_motorway_is_the_thickest_line(self):
        r = subprocess.run(["node", "--input-type=module", "-e", DRAW_SCRIPT], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-2000:]
        strokes = json.loads(r.stdout)
        self.assertEqual(len(strokes), 8)
        self.assertEqual([c for c, _ in strokes[4:]], ["#8E211C", ROAD_RED, "#8E211C", ROAD_RED])
        widths = [w for _, w in strokes]
        self.assertEqual(widths[4:], [3.8, 2.4, 4.6, 3.2])
        road_widths = [widths[2], widths[3], widths[5], widths[7]]
        self.assertEqual(road_widths, sorted(road_widths))
        self.assertEqual(len(set(road_widths)), 4)
        self.assertEqual(max(widths), widths[6])
