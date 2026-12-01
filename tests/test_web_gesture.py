import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { tapPlan, leftTapSpot, nearestRect, touchReach, staticRenderDue, coverShare, DOUBLE_MS, GESTURE_RENDER_MS } from "./web/js/gesture.js";
import { hitSites } from "./web/js/ext/layers/model.js";
const plates = [{ id: "up", x: 0, y: 0, w: 100, h: 22 }, { id: "low", x: 0, y: 44, w: 100, h: 22 }];
const rectId = (x, y, pad) => nearestRect(plates, x, y, pad)?.id ?? null;
const grid = { R: 5 }, sites = [{ id: "left", kind: "wonder", data: { rank: 9 }, x: 100, y: 100 }, { id: "right", kind: "wonder", data: { rank: 9 }, x: 130, y: 100 }];
const siteId = (x, reach) => hitSites(sites, x, 100, 5, grid, reach)?.id ?? null;
const at = (t, x = 100, y = 100) => ({ t, x, y });
const due = (o) => staticRenderDue({ gesture: true, hasCache: true, keyMatches: true, now: 1000, lastRender: 900, cover: 0.3, ...o });
console.log(JSON.stringify({
  slop: [leftTapSpot(100, 100, 104, 104, "touch"), leftTapSpot(100, 100, 108, 108, "touch"), leftTapSpot(100, 100, 102, 102, "mouse"), leftTapSpot(100, 100, 105, 100, "mouse")],
  rect: [rectId(50, 10), rectId(50, 30), rectId(50, 30, 11), rectId(50, 70, 11), rectId(170, 10, 11)],
  reach: [touchReach(2), touchReach(20)],
  site: [siteId(100), siteId(112), siteId(112, 16), siteId(116, 16), siteId(115, 0)],
  firstTouch: tapPlan(null, at(0), "touch"),
  firstMouse: tapPlan(null, at(0), "mouse"),
  secondTouch: tapPlan(at(0), at(DOUBLE_MS - 1, 105, 100), "touch"),
  secondMouse: tapPlan(at(0), at(DOUBLE_MS - 1), "mouse"),
  lateTouch: tapPlan(at(0), at(DOUBLE_MS + 1), "touch"),
  farTouch: tapPlan(at(0), at(100, 140, 100), "touch"),
  pinchSoon: due({}),
  pinchCovered: due({ cover: 0.9, lastRender: 0 }),
  pinchBlurry: due({ cover: 1, ratio: 4, lastRender: 0 }),
  half: coverShare({ x0: 0, y0: 0, x1: 10, y1: 10 }, { x0: 5, y0: -5, x1: 20, y1: 20 }),
  apart: coverShare({ x0: 0, y0: 0, x1: 10, y1: 10 }, { x0: 11, y0: 0, x1: 20, y1: 10 }),
  pinchLater: due({ lastRender: 1000 - GESTURE_RENDER_MS }),
  noGesture: due({ gesture: false, cover: 0.99, lastRender: 999 }),
  noCache: due({ hasCache: false }),
  otherLayer: due({ keyMatches: false }),
}));
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class GestureTests(unittest.TestCase):
    def test_decisions(self):
        out = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        r = json.loads(out.stdout)
        self.assertEqual(r["slop"], [False, True, False, True])
        self.assertEqual(r["rect"], ["up", None, "up", "low", None])
        self.assertEqual(r["reach"], [4.4, 16])
        self.assertEqual(r["site"], ["left", None, "left", "right", None])
        self.assertEqual((r["firstTouch"], r["firstMouse"]), ("now", "wait"))
        self.assertEqual((r["secondTouch"], r["secondMouse"]), ("skip", "zoom"))
        self.assertEqual((r["lateTouch"], r["farTouch"]), ("now", "now"))
        self.assertFalse(r["pinchSoon"])
        self.assertTrue(r["pinchLater"])
        self.assertFalse(r["pinchCovered"])
        self.assertTrue(r["pinchBlurry"])
        self.assertEqual((r["half"], r["apart"]), (0.5, 0))
        self.assertTrue(r["noGesture"] and r["noCache"] and r["otherLayer"])

    def test_camera_reaches_close_lod(self):
        script = 'import { Camera } from "./web/js/camera.js"; import { lodFor } from "./web/js/render/art/lod.js"; const c = new Camera(800, 800); console.log(JSON.stringify({ max: c.maxScale, lod: lodFor(5 * c.maxScale) }));'
        out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        r = json.loads(out.stdout)
        self.assertGreaterEqual(r["max"], 14)
        self.assertEqual(r["lod"], "close")

    def test_motion_render_gate_only_throttles_pinch_not_camera_motion(self):
        src = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        m_call = re.search(r"staticRenderDue\(\s*\{([^}]*)\}", src)
        self.assertIsNotNone(m_call, "staticRenderDue call not found in web/js/main.js")
        m_arg = re.search(r"\bgesture\s*:\s*([^,}]+)", m_call.group(1))
        self.assertIsNotNone(m_arg, "gesture field missing in staticRenderDue call")
        expr = m_arg.group(1).strip()
        script = f"""
import {{ staticRenderDue }} from "./web/js/gesture.js";
const pred = new Function("gestureZoom", "moving", "dragging", "settling", "return Boolean(" + {json.dumps(expr)} + ");");
const check = (gestureZoom, moving) => staticRenderDue({{
  gesture: pred(gestureZoom, moving, false, moving || gestureZoom),
  hasCache: true, keyMatches: true, now: 1000, lastRender: 999, cover: 0.95, ratio: 1,
}});
console.log(JSON.stringify({{
  idle: check(false, false),
  cameraMoving: check(false, true),
  pinchStill: check(true, false),
  pinchMoving: check(true, true),
}}));
"""
        out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        r = json.loads(out.stdout)
        self.assertTrue(r["idle"])
        self.assertTrue(r["cameraMoving"])
        self.assertFalse(r["pinchStill"])
        self.assertFalse(r["pinchMoving"])

    def test_main_uses_them(self):
        src = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        self.assertIn("tapPlan(lastTap, tap, e.pointerType)", src)
        self.assertIn("staticRenderDue({", src)
        self.assertIn('if (plan === "skip")', src)
        self.assertRegex(src, r'window\.addEventListener\("click", \(e\) => \{\n\s+if \(e\.target !== canvas && performance\.now\(\) < tapGuardUntil\)')
        self.assertIn("tapGuardUntil = performance.now() + TAP_GUARD_MS", src)
        self.assertIn("pinchRetry = setTimeout(", src)

    def test_draw_static_strokes_voivodeship_borders_with_compounded_single_pass_alpha(self):
        script = """
import { makeGrid } from "./web/js/hex.js";
import { drawStatic, stateBorderStyle } from "./web/js/render/map.js";
class FakePath2D {
  constructor() { this.ops = []; }
  moveTo(x, y) { this.ops.push(["M", x, y]); }
  lineTo(x, y) { this.ops.push(["L", x, y]); }
  quadraticCurveTo() {}
  rect() {}
  closePath() {}
}
const makeCtx = () => {
  const strokes = [];
  const ctx = {
    canvas: { width: 200, height: 200 },
    strokeStyle: "", fillStyle: "", lineWidth: 1, globalAlpha: 1, globalCompositeOperation: "source-over",
    font: "", textAlign: "", textBaseline: "", lineCap: "", lineJoin: "", filter: "none",
    imageSmoothingEnabled: true, imageSmoothingQuality: "high",
    save() {}, restore() {}, beginPath() {}, closePath() {}, moveTo() {}, lineTo() {},
    rect() {}, arc() {}, clip() {}, fill() {}, clearRect() {}, fillRect() {}, drawImage() {},
    setTransform() {}, setLineDash() {}, measureText: () => ({ width: 20 }), fillText() {}, strokeText() {},
    stroke(p) { strokes.push({ style: this.strokeStyle, hasPath: !!p, ops: p?.ops?.length || 0 }); },
  };
  return { ctx, strokes };
};
globalThis.Path2D = FakePath2D;
const grid = makeGrid({ radius: 5, cols: 4, rows: 4 });
const n = grid.size;
const w = {
  grid,
  raw: { owner: new Int16Array(n).fill(0), states: [{ abbr: "A", name: "a" }, { abbr: "B", name: "b" }], lakes: [], rivers: [], spits: [] },
  water: new Uint8Array(n), cover: new Uint8Array(n), relief: new Uint8Array(n),
  colors: new Array(n).fill("#ededed"),
  stateColor: [[100, 100, 100], [120, 120, 120]],
  cityByCell: new Map(),
  borderEdges: new Map([
    [0, [0, 10, 10, 20, 10, 0, -1]],
    [1, [0, 20, 10, 10, 10, 0, 1]],
  ]),
  powiatEdges: [10, 10, 10, 20],
};
const vp = { x0: 0, y0: 0, x1: 40, y1: 40, s: 2, cssW: 80, cssH: 80, dpr: 1 };
const cVoiv = makeCtx();
drawStatic(cVoiv.ctx, vp, w, { labels: false, borders: "voivodeship" });
const cPow = makeCtx();
drawStatic(cPow.ctx, vp, w, { labels: false, borders: "powiat" });
console.log(JSON.stringify({
  voivPath: cVoiv.strokes.filter((s) => s.hasPath),
  powiatPath: cPow.strokes.filter((s) => s.hasPath),
  perSide: [stateBorderStyle(false, false), stateBorderStyle(true, false)],
}));
"""
        out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        r = json.loads(out.stdout)
        self.assertEqual(r["voivPath"], [{"style": "rgba(32,48,60,0.36)", "hasPath": True, "ops": 2}])
        self.assertEqual(r["powiatPath"], [{"style": "rgba(32,48,60,0.7975)", "hasPath": True, "ops": 2}])
        self.assertEqual(r["perSide"], ["rgba(32,48,60,0.2)", "rgba(32,48,60,0.55)"])

    def test_late_relief_redraws_the_map_once(self):
        script = """
import { makeGrid } from "./web/js/hex.js";
import { drawStatic } from "./web/js/render/map.js";
globalThis.Path2D = class { constructor() {} moveTo() {} lineTo() {} closePath() {} rect() {} addPath() {} };
const ctx = new Proxy({ canvas: { width: 200, height: 200 }, measureText: () => ({ width: 20 }), getTransform: () => ({ a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 }) }, {
  get: (t, k) => (k in t ? t[k] : () => {}),
  set: (t, k, v) => ((t[k] = v), true),
});
const grid = makeGrid({ radius: 5, cols: 4, rows: 4 });
const n = grid.size;
const world = (reliefLoad) => ({
  grid,
  raw: { owner: new Int16Array(n).fill(0), states: [], lakes: [], rivers: [], spits: [] },
  water: new Uint8Array(n), cover: new Uint8Array(n), relief: new Uint8Array(n),
  colors: new Array(n).fill("#ededed"), stateColor: [], cityByCell: new Map(), borderEdges: new Map(),
  reliefImage: null, reliefLoad,
});
const vp = { x0: 0, y0: 0, x1: 40, y1: 40, s: 2, cssW: 80, cssH: 80, dpr: 1 };
const draws = async (reliefLoad) => {
  let calls = 0;
  const w = world(reliefLoad), app = { invalidate: () => calls++ };
  drawStatic(ctx, vp, w, { labels: false, app });
  drawStatic(ctx, vp, w, { labels: false, app });
  await new Promise((r) => setTimeout(r, 0));
  return calls;
};
console.log(JSON.stringify({ arrived: await draws(Promise.resolve({ width: 1 })), missing: await draws(Promise.resolve(null)) }));
"""
        out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), {"arrived": 1, "missing": 0})

    def test_site_flights_keep_landing_scale_6(self):
        script = """
import { makeGrid } from "./web/js/hex.js";
import { installPlaceCard } from "./web/js/ui/placeCard.js";
import { install as installCityView } from "./web/js/ext/cityView/index.js";

globalThis.Path2D = class { moveTo() {} lineTo() {} closePath() {} };
globalThis.MutationObserver = class { observe() {} disconnect() {} };
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
globalThis.addEventListener = () => {};
globalThis.requestAnimationFrame = () => 1;
globalThis.innerWidth = 1440;
globalThis.innerHeight = 900;
globalThis.window = { innerWidth: 1440, innerHeight: 900 };

const mkEl = (extra = {}) => ({
  dataset: {}, hidden: true, style: { setProperty() {} }, innerHTML: "", scrollTop: 0, scrollWidth: 0, clientWidth: 0,
  classList: { add() {}, remove() {}, toggle() {} },
  getContext: () => ({ measureText: () => ({ width: 20 }) }),
  setAttribute() {}, removeAttribute() {}, appendChild() {}, addEventListener() {}, removeEventListener() {},
  getBoundingClientRect: () => ({ top: 0, left: 0, right: 100, bottom: 100, width: 100, height: 100 }),
  querySelector: () => mkEl(), querySelectorAll: () => [],
  hasAttribute: () => true, focus() {}, remove() {},
  ...extra,
});

const pcFlights = [];
const panel = mkEl();
globalThis.document = {
  getElementById: (id) => (id === "cityview-css" ? {} : panel),
  createElement: () => mkEl(),
  body: mkEl(), head: mkEl(), querySelector: () => null,
};
const pcApp = {
  cam: { scale: 1, maxScale: 16 },
  w: { grid: { R: 5 } },
  data: { sources: [], resources: { items: [] } },
  cityById: new Map(), state: {}, mode: null,
  loadData: async (n) => (n === "places" ? { places: [{ id: "p1", name: "X", category: "airport", x: 100, y: 200, links: {} }], categories: [{ id: "airport", name: "Airport", name_pl: "Lotnisko" }], groups: [] } : null),
  flyTo: (x, y, s, ms) => pcFlights.push([x, y, s, ms]),
};
const pc = installPlaceCard(pcApp);
pc.open({ id: "p1", name: "X", category: "airport", x: 100, y: 200, links: {} }, { fly: true });
await new Promise((r) => setTimeout(r, 20));
pcApp.cam.scale = 10;
pc.open({ id: "p1", name: "X", category: "airport", x: 100, y: 200, links: {} }, { fly: true });

const grid = makeGrid({ radius: 5, cols: 4, rows: 4 });
const n = grid.size;
const siteBtn = mkEl({ dataset: { site: "0" } });
const dock = mkEl({ hidden: false, querySelectorAll: (sel) => (sel === "[data-site]" ? [siteBtn] : []) });
let modeDef = null;
const cvFlights = [];
const siteItem = { type: "coal_plant", name: "EC", cell: 5, city: "1465", x: 50, y: 60 };
const city = { id: "1465", tier: "city", name: "Warszawa", states: ["MZ"], cell: 5, counties: ["1465011"], population: 1860000, powiat_rights: true };
const cvApp = {
  w: {
    grid, raw: { owner: new Int16Array(n).fill(0), states: [{ abbr: "MZ", name: "mazowieckie" }], cover: new Uint8Array(n), counties: ["1465011"], county: new Int32Array(n).fill(0) },
    water: new Uint8Array(n), cover: new Uint8Array(n), relief: new Uint8Array(n), coverRGB: {},
    stateColor: [[100, 100, 100]], cityByCell: new Map([[5, city]]),
    resources: { items: [siteItem], typeById: new Map([["coal_plant", { id: "coal_plant", name: "Coal", color: "#555" }]]), byCell: new Map([[5, [siteItem]]]), norm: new Map() },
  },
  cam: { x: 10, y: 10, scale: 1, maxScale: 16, w: 1440, h: 900, toScreen: (x, y) => [x, y] },
  data: { cities: [city], nation: { nation: {}, industries: {} }, states: [], sources: [], resources: { items: [siteItem] } },
  cityById: new Map([["1465", city]]),
  state: { selectedCity: city, cities: [city] },
  mode: null,
  panels: { city() {}, close() {}, element: null },
  ui: { dock: () => dock, undock() {} },
  hash: { register() {}, update() {} },
  isMobile: () => false,
  registerOverlay: () => () => {},
  registerMode: (_name, def) => { modeDef = def; },
  setMode: () => {},
  on: () => () => {},
  loadData: async () => null,
  loadCounties: async () => null,
  fitBounds() {},
  flyTo: (x, y, s, ms) => cvFlights.push([x, y, s, ms]),
  requestDraw() {}, setHighlight() {}, clearSelection() {}, selectCity() {}, selectState() {}, setShowResources() {},
};
await installCityView(cvApp);
modeDef.enter({ id: "1465" });
siteBtn.onclick();
cvApp.cam.scale = 10;
siteBtn.onclick();

console.log(JSON.stringify({ pcFlights, cvFlights }));
"""
        out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        r = json.loads(out.stdout)
        self.assertEqual([f[2] for f in r["pcFlights"]], [6, 10])
        self.assertEqual([f[2] for f in r["cvFlights"]], [6, 10])

    def test_find_resource_hit_covers_full_icon_disc_at_low_zoom(self):
        script = """
import { makeGrid } from "./web/js/hex.js";
import { resourceIconSize, indexResourceHits, findResourceHit } from "./web/js/render/map.js";
const g = makeGrid({ radius: 5, cols: 94, rows: 106 });
const cell = 50 * 94 + 40;
const cx = g.cx(cell), cy = g.cy(cell);
const misses = [];
for (const Rpx of [2.5, 3, 3.5, 4]) {
  const s = Rpx / g.R;
  const cam = {
    scale: s,
    toScreen: (x, y) => [x * s, y * s],
    toWorld: (mx, my) => [mx / s, my / s],
  };
  for (const norm of [0, 1]) {
    for (const off of [0, 0.45 * g.R]) {
      const size = resourceIconSize(Rpx, norm);
      const item = { id: `${Rpx}-${norm}-${off}`, cell };
      const px = cx + off, py = cy;
      const hits = indexResourceHits(g, [{ x: px, y: py, r: size / 2, item }]);
      const r = size / 2 + 1;
      const [sx0, sy0] = cam.toScreen(px, py);
      let miss = 0;
      for (let dx = -r; dx <= r; dx += 0.25) {
        for (let dy = -r; dy <= r; dy += 0.25) {
          if (dx * dx + dy * dy > (r - 1e-6) ** 2) continue;
          if (findResourceHit(g, hits, cam, s, sx0 + dx, sy0 + dy) !== item) miss++;
        }
      }
      if (miss) misses.push({ Rpx, norm, off, miss });
    }
  }
}
console.log(JSON.stringify(misses));
"""
        out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), [])


class StartTests(unittest.TestCase):
    def test_loading_screen_waits_for_the_first_frame_and_the_relief_fades_in(self):
        src = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        self.assertNotRegex(src, r"await[^;\n]*reliefLoad")
        self.assertIn('const look = `${state.lens?.id ?? "terrain"}|${w.reliefImage ? "relief" : ""}`;', src)
        self.assertIn("if (cache.vp && cache.look !== look && fadeMs > 0", src)
        self.assertIn('const dropLoading = () => document.getElementById("loading")?.remove();', src)
        self.assertIn("requestAnimationFrame(() => requestAnimationFrame(dropLoading));", src)
        self.assertRegex(src, r"setTimeout\(dropLoading, \d+\)")

    def test_keys_wait_for_the_home_fit(self):
        src = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        self.assertIn("if (e.defaultPrevented || !booted) return;", src)
        self.assertLess(src.index("url.applyCurrent(true);"), src.index("booted = true;"))

    def test_voivodeship_face_is_loaded_before_the_names_are_measured(self):
        src = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        self.assertLess(src.index("document.fonts.load(`100px ${LABEL_FONT}`"), src.index("prepareWorld(world"))
        self.assertRegex(src, r"await Promise\.race\(\[labelFace, ")

    def test_relief_is_preloaded(self):
        html = (ROOT / "web/index.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'<link rel="preload" as="image" href="data/relief\.png"')

    def test_relief_yields_bandwidth_to_the_boot_data(self):
        html = (ROOT / "web/index.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'href="data/relief\.png" fetchpriority="low"')


if __name__ == "__main__":
    unittest.main()
