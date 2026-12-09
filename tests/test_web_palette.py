import colorsys
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PALETTE_SCRIPT = """
import * as P from "./web/js/palette.js";
console.log(JSON.stringify({ NAVY: P.NAVY, GROUND: P.GROUND, SLATE: P.SLATE, SLATE_DEEP: P.SLATE_DEEP, SLATE_MID: P.SLATE_MID,
  SLATE_LIGHT: P.SLATE_LIGHT, RED: P.RED, MAP: P.MAP, BANNER: P.BANNER, ROADS: P.ROADS, ROAD_LINES: P.ROAD_LINES, LENS: P.LENS, muted: P.muted("#3aa865") }));
"""

WORLD_SCRIPT = """
import { readFileSync } from "node:fs";
globalThis.Image = class { set src(v) { this.onerror?.(); } };
globalThis.fetch = () => Promise.resolve({ ok: false });
const { prepareWorld, applyLens } = await import("./web/js/world.js");
const world = JSON.parse(readFileSync("web/data/world.json"));
const w = prepareWorld(world, [], {});
applyLens(w, null);
const kinds = { sea: new Set(), foreign: new Set(), land: new Set(), lake: new Set() };
for (let i = 0; i < w.grid.size; i++) {
  const k = w.water[i] === 3 ? "lake" : w.water[i] ? "sea" : world.owner[i] < 0 ? "foreign" : "land";
  kinds[k].add(w.colors[i]);
}
const lens = JSON.parse(readFileSync("web/data/lenses.json")).lenses?.[0] ?? JSON.parse(readFileSync("web/data/lenses.json"))[0];
applyLens(w, lens);
const under = { sea: new Set(), foreign: new Set() };
for (let i = 0; i < w.grid.size; i++) {
  if (w.water[i] && w.water[i] !== 3) under.sea.add(w.colors[i]);
  else if (!w.water[i] && world.owner[i] < 0) under.foreign.add(w.colors[i]);
}
console.log(JSON.stringify({ kinds: Object.fromEntries(Object.entries(kinds).map(([k, v]) => [k, [...v]])),
  under: Object.fromEntries(Object.entries(under).map(([k, v]) => [k, [...v]])) }));
"""

LENS_SCRIPT = """
import { readFileSync } from "node:fs";
import * as P from "./web/js/palette.js";
const raw = JSON.parse(readFileSync("web/data/lenses.json"));
const lenses = raw.lenses ?? raw;
const out = lenses.map((l) => ({ id: l.id, format: l.format, data: l.ramp, ramp: P.lensRamp(l), n: l.categories?.length ?? 0 }));
const div = { id: "x-div", format: "pct", domain: [-0.05, 0.05], ramp: lenses[0].ramp };
out.push({ id: div.id, format: div.format, data: div.ramp, ramp: P.lensRamp(div), n: 0 });
console.log(JSON.stringify({ lenses: out, noRamp: P.lensRamp({ id: null }) }));
"""

OWN_FILES = [
    "web/js/palette.js", "web/js/render/map.js", "web/js/world.js", "web/js/render/art/water.js",
    "web/js/render/art/terrain.js", "web/js/render/art/lod.js", "web/js/ui/minimap.js", "web/js/ui/pedia.js",
    "web/js/i18n/pedia-pl.js", "web/js/i18n/pedia-en.js", "web/js/terrain.js", "web/js/color.js",
]
OLD_LOOK = re.compile(r"parchment|pergamin|sepia|cartouche|kartusz|drawRose|drawPergamin", re.IGNORECASE)

PANEL_FILES = sorted(str(p.relative_to(ROOT)) for d in ("web/js/ext/advisors", "web/js/ext/cityView") for p in (ROOT / d).rglob("*.js")) + [
    "web/css/advisors.css", "web/css/cityview.css", "web/js/ui/lenses.js",
]
PANEL_OLD_LOOK = re.compile(r"parchment|pergamin|sepia|brass|bronze|silver|\bgold\b(?<![\"-]gold)(?!\")|#c9a45c|#e8c77a|#ffd36a|#e0b54c|#120d06|#f3e6c4|#f8f0d8|#ecd08e|#fff3c4", re.IGNORECASE)


WARM_ALLOWED = {
    "#e2b23a",
    "#d2c457", "#b9b06a",
    "#d98a2b",
    "#b08a5a",
    "#ee8a1e",
    "#b8a26a", "#c2b65c", "#c9b44c",
    "#f6e8a6", "#cbb970",
}
HEX = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")


def warm_hex(text):
    found = []
    for m in HEX.finditer(text):
        h = m.group(0)[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        hue, light, sat = colorsys.rgb_to_hls(*(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)))
        if 30 <= hue * 360 <= 60 and sat > 0.35 and 0.3 <= light <= 0.9:
            found.append("#" + h.lower())
    return found


def rgb(color):
    color = color.strip()
    if color.startswith("#"):
        return [int(color[i:i + 2], 16) for i in (1, 3, 5)] + [1.0]
    m = re.fullmatch(r"rgba?\(([^)]*)\)", color)
    parts = [float(p) for p in m.group(1).split(",")]
    return parts[:3] + [parts[3] if len(parts) > 3 else 1.0]


def over(fg, bg):
    f, b = rgb(fg), rgb(bg)
    return [f[k] * f[3] + b[k] * (1 - f[3]) for k in range(3)]


def luminance(c):
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])


def contrast(fg, bg):
    a, b = luminance(over(fg, bg)), luminance(rgb(bg)[:3])
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


SMALL, LARGE = 4.5, 3.0


def map_pairs(p):
    return [
        ("MAP.regionLabel on MAP.landLight", p["MAP"]["regionLabel"], p["MAP"]["landLight"], SMALL),
        ("MAP.label on MAP.landLight", p["MAP"]["label"], p["MAP"]["landLight"], LARGE),
        ("MAP.labelOnWater on MAP.sea", p["MAP"]["labelOnWater"], p["MAP"]["sea"], SMALL),
        ("BANNER.text on BANNER.plate", p["BANNER"]["text"], p["BANNER"]["plate"], SMALL),
        ("BANNER.tabText on BANNER.tab", p["BANNER"]["tabText"], p["BANNER"]["tab"], SMALL),
        ("MAP.pillText on MAP.pill", p["MAP"]["pillText"], p["MAP"]["pill"], SMALL),
        ("ROADS.plateText on ROADS.plate", p["ROADS"]["plateText"], p["ROADS"]["plate"], SMALL),
        ("ROADS.plateMinorText on ROADS.plateMinor", p["ROADS"]["plateMinorText"], p["ROADS"]["plateMinor"], SMALL),
    ]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebPaletteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", PALETTE_SCRIPT], cwd=ROOT,
                           capture_output=True, text=True, check=True)
        cls.p = json.loads(r.stdout)
        r = subprocess.run(["node", "--input-type=module", "-e", WORLD_SCRIPT], cwd=ROOT,
                           capture_output=True, text=True, check=True)
        cls.world = json.loads(r.stdout)

    def test_core_values(self):
        p = self.p
        self.assertEqual((p["NAVY"], p["GROUND"]), ("#20303C", "#EDEDED"))
        self.assertEqual((p["SLATE"], p["SLATE_DEEP"], p["SLATE_MID"], p["SLATE_LIGHT"]),
                         ("#586B71", "#4A6670", "#6B8A92", "#90A3A9"))
        m = p["MAP"]
        for water in ("sea", "lagoon", "lake", "river"):
            self.assertEqual(m[water], p["NAVY"], water)
        self.assertEqual(m["ground"], p["GROUND"])
        self.assertEqual((m["landLight"], m["landDark"]), ("#FAFAFA", "#D9D9D9"))
        self.assertEqual(p["BANNER"]["plate"], p["NAVY"])
        self.assertEqual(p["ROADS"]["motorway"], p["RED"])

    def test_text_contrast(self):
        for name, fg, bg, need in map_pairs(self.p):
            self.assertGreaterEqual(contrast(fg, bg), need, f"{name}: {contrast(fg, bg):.2f} < {need}")

    def test_road_widths_grow_with_class(self):
        r = self.p["ROAD_LINES"]
        full = lambda c: r[c]["width"] + r[c]["outlineWidth"]
        for lo, hi in (("regional", "national"), ("national", "expressway"), ("expressway", "motorway")):
            self.assertLess(r[lo]["width"], r[hi]["width"], f"{lo} must be thinner than {hi}")
            self.assertLess(full(lo), full(hi), f"{lo} must look thinner than {hi}")
        self.assertEqual(max(r, key=full), "motorway")

    def test_motorways_and_expressways_have_a_dark_red_outline_others_none(self):
        r = self.p["ROAD_LINES"]
        for cls in ("motorway", "expressway"):
            self.assertEqual((r[cls]["outline"], r[cls]["outlineWidth"]), ("#8E211C", 1.4), cls)
        for cls in ("national", "regional", "rail_main", "rail_secondary"):
            self.assertEqual((r[cls]["outline"], r[cls]["outlineWidth"]), (None, 0), cls)

    def test_road_lines_are_visible_on_land_and_ground(self):
        r, m = self.p["ROAD_LINES"], self.p["MAP"]
        self.assertEqual((m["landLight"], m["ground"]), ("#FAFAFA", "#EDEDED"))
        for cls, st in r.items():
            for bg in (m["landLight"], m["ground"]):
                self.assertGreaterEqual(contrast(st["color"], bg), LARGE, f"{cls} {st['color']} on {bg}")
                if st["outline"]:
                    self.assertGreaterEqual(contrast(st["outline"], bg), LARGE, f"{cls} outline {st['outline']} on {bg}")
        self.assertIsNone(self.p["ROADS"]["casing"])

    def test_road_colours_differ_from_rivers_and_rail(self):
        r, rivers = self.p["ROAD_LINES"], self.p["MAP"]["river"]
        for cls in ("motorway", "expressway", "national", "regional"):
            red, g, b = rgb(r[cls]["color"])[:3]
            self.assertGreater(red, g + 40, f"{cls} is a red, not a grey or blue")
            self.assertGreater(red, b + 40)
            self.assertNotEqual(r[cls]["color"], rivers)
        self.assertNotEqual(r["national"]["color"], r["motorway"]["color"])
        self.assertNotEqual(r["regional"]["color"], r["national"]["color"])
        rail = rgb(r["rail_main"]["color"])
        self.assertLess(max(rail[:3]) - min(rail[:3]), 12, "rail is a neutral grey")

    def test_minor_plate_matches_national_line(self):
        self.assertEqual(self.p["ROADS"]["plateMinorRim"], self.p["ROAD_LINES"]["national"]["color"])

    def test_contrast_helper_is_wcag(self):
        self.assertAlmostEqual(contrast("#000000", "#FFFFFF"), 21.0, places=1)
        self.assertAlmostEqual(contrast("#FFFFFF", "#FFFFFF"), 1.0, places=2)
        self.assertLess(contrast("rgba(32,48,60,0.4)", "#FAFAFA"), SMALL)

    def test_muted_colours_stay_light(self):
        c = rgb(self.p["muted"])
        self.assertGreater(sum(c[:3]) / 3, 100)

    def test_map_colours_are_flat(self):
        k, p = self.world["kinds"], self.p
        self.assertEqual(len(k["sea"]), 1, "sea hexes are not one flat colour")
        self.assertEqual(self.hex(k["sea"][0]), p["NAVY"])
        self.assertEqual(sorted(self.hex(c) for c in k["foreign"]), sorted([p["MAP"]["fog"], p["NAVY"]]))
        self.assertEqual(self.hex(k["lake"][0]), p["MAP"]["landLight"])
        lo, hi = rgb(p["MAP"]["landDark"])[0], rgb(p["MAP"]["landLight"])[0]
        for c in k["land"]:
            r, g, b = rgb(c)[:3]
            self.assertTrue(r == g == b and lo - 1 <= r <= hi + 1, f"Polish land hex {c} is not a light grey")

    def test_lens_leaves_sea_and_foreign_ground_alone(self):
        u = self.world["under"]
        self.assertEqual([self.hex(c) for c in u["sea"]], [self.p["NAVY"]])
        self.assertEqual(sorted(self.hex(c) for c in u["foreign"]), sorted([self.p["MAP"]["fog"], self.p["NAVY"]]))

    @staticmethod
    def hex(css_rgb):
        return "#" + "".join(f"{round(v):02X}" for v in rgb(css_rgb)[:3])

    def test_lens_ramps(self):
        r = subprocess.run(["node", "--input-type=module", "-e", LENS_SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        d = json.loads(r.stdout)
        self.assertIsNone(d["noRamp"])
        p, seen = self.p, {"cat": 0, "seq": 0, "div": 0}
        for l in d["lenses"]:
            if l["format"] == "category":
                seen["cat"] += 1
                self.assertEqual(len(l["ramp"]), len(l["data"]), l["id"])
                self.assertEqual(len(set(l["ramp"])), len(set(l["data"])), f"{l['id']}: category colours merged")
                self.assertNotEqual(l["ramp"], p["LENS"]["sequential"], l["id"])
                for raw, c in zip(l["data"], l["ramp"]):
                    r = rgb(raw)[:3]
                    if (max(r) - min(r)) / (max(r) or 1) < 0.2:
                        self.assertGreater(sum(rgb(c)[:3]) / 3, 185, f"{l['id']}: neutral category {raw} stays dark")
            elif l["id"] == "x-div":
                seen["div"] += 1
                self.assertEqual(l["ramp"], p["LENS"]["diverging"])
            else:
                seen["seq"] += 1
                self.assertEqual(l["ramp"], p["LENS"]["sequential"], f"{l['id']}: a continuous lens must be navy")
        self.assertTrue(all(seen.values()), seen)

    def test_navy_ramp_is_ordered_and_distinct(self):
        seq, nd = self.p["LENS"]["sequential"], self.p["LENS"]["noData"]
        lum = [luminance(rgb(c)[:3]) for c in seq]
        self.assertEqual(lum, sorted(lum, reverse=True), "sequential stops must darken with the value")
        self.assertEqual(seq[-1], self.p["NAVY"])
        hues = [colorsys.rgb_to_hls(*(v / 255 for v in rgb(c)[:3]))[0] * 360 for c in seq]
        self.assertGreater(max(hues) - min(hues), 90, "sequential ramp must span multiple hues")
        land = rgb(self.p["MAP"]["landLight"])
        def over_land(c):
            return [rgb(c)[k] * 0.8 + land[k] * 0.2 for k in range(3)]
        def dist(a, b):
            return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5
        self.assertGreater(dist(over_land(seq[0]), land[:3]), 12, "lowest stop vanishes into the land")
        self.assertGreater(dist(over_land(seq[0]), over_land(nd)), 20, "lowest stop looks like no data")
        self.assertLess(max(rgb(nd)[:3]) - min(rgb(nd)[:3]), 3, "no-data grey must stay neutral")

    def test_oklab_ramp_interpolation_and_roundtrip(self):
        script = """
        import { parseHex, mix, rgbToOklab, oklabToRgb, rampColor, rampHexStops } from "./web/js/color.js";
        import { LENS } from "./web/js/palette.js";
        import { LENS_TINT } from "./web/js/world.js";
        import { rampColor as advRamp } from "./web/js/ext/advisors/core/util.js";
        const stops = [parseHex("#FDE725"), parseHex("#2B6A88")];
        const midOk = rampColor(stops, 0.5);
        const midSrgb = mix(stops[0], stops[1], 0.5);
        const labA = rgbToOklab(stops[0]), labB = rgbToOklab(stops[1]);
        const labOk = rgbToOklab(midOk), labSrgb = rgbToOklab(midSrgb);
        const rt = [...LENS.sequential, ...LENS.diverging].map((h) => {
          const c = parseHex(h);
          const back = oklabToRgb(rgbToOklab(c));
          return Math.max(...c.map((v, i) => Math.abs(v - back[i])));
        });
        console.log(JSON.stringify({
          midOk, midSrgb, lMid: (labA[0] + labB[0]) / 2, lOk: labOk[0], lSrgb: labSrgb[0],
          rt, hexStops: rampHexStops(LENS.sequential, 9), tint: LENS_TINT,
          advMid: advRamp(["#FDE725", "#2B6A88"], 0.5),
        }));
        """
        r = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        d = json.loads(r.stdout)
        self.assertEqual(d["tint"], 0.8)
        self.assertLess(max(d["rt"]), 0.5)
        self.assertAlmostEqual(d["lOk"], d["lMid"], places=4)
        self.assertGreater(abs(d["lSrgb"] - d["lMid"]), 0.005)
        self.assertEqual(d["advMid"], f"rgb({round(d['midOk'][0])},{round(d['midOk'][1])},{round(d['midOk'][2])})")
        self.assertEqual(len(d["hexStops"]), 9)
        self.assertEqual(d["hexStops"][0].upper(), self.p["LENS"]["sequential"][0].upper())
        self.assertEqual(d["hexStops"][-1].upper(), self.p["LENS"]["sequential"][-1].upper())

    def test_panels_keep_clear_of_the_old_look(self):
        for rel in PANEL_FILES:
            text = (ROOT / rel).read_text(encoding="utf-8")
            hit = PANEL_OLD_LOOK.search(text)
            self.assertIsNone(hit, f"{rel} still has {hit.group(0) if hit else ''}")

    def test_no_warm_old_look_hues(self):
        self.assertEqual(warm_hex("a #d9a982 b #e0c36a c #7a5a24 d #FFF"), ["#e0c36a", "#7a5a24"])
        for base in ("web/js", "web/css"):
            for path in sorted((ROOT / base).rglob("*")):
                if path.suffix not in (".js", ".css"):
                    continue
                bad = sorted(set(warm_hex(path.read_text(encoding="utf-8"))) - WARM_ALLOWED)
                self.assertEqual(bad, [], f"{path.relative_to(ROOT)} has warm old-look colours {bad}")

    def test_no_trace_of_the_old_look(self):
        for rel in OWN_FILES:
            text = (ROOT / rel).read_text(encoding="utf-8")
            hit = OLD_LOOK.search(text)
            self.assertIsNone(hit, f"{rel} still mentions {hit.group(0) if hit else ''}")


if __name__ == "__main__":
    unittest.main()
