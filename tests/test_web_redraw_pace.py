import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { staticRenderDue, redrawPace, redrawStopwatch, fingerRests, heldRedraw, heldWait, SLOW_REDRAW_MS, QUICK_REDRAW_MS, HOLD_PAUSE_MS, SETTLE_MS, REST_SLOP } from "./web/js/gesture.js";
import { makeGrid } from "./web/js/hex.js";
globalThis.Path2D = class { constructor() {} moveTo() {} lineTo() {} closePath() {} rect() {} addPath() {} };
const blank = new Proxy({}, { get: () => () => {}, set: () => true });
globalThis.window = { devicePixelRatio: 2 };
globalThis.document = { createElement: () => ({ width: 0, height: 0, getContext: () => blank }) };
const { Minimap } = await import("./web/js/ui/minimap.js");
const due = (o) => staticRenderDue({ gesture: false, hasCache: true, keyMatches: true, now: 1000, lastRender: 0, cover: 0.2, ratio: 1, ...o });
const pace = redrawPace();
const steps = [];
for (const ms of [400, 30, 30, 200, 210, 30, 30]) { pace.note(ms); steps.push([Math.round(pace.cost), pace.slow]); }
const odd = redrawPace();
for (const ms of [NaN, -5, Infinity]) odd.note(ms);
const between = (SLOW_REDRAW_MS + QUICK_REDRAW_MS) / 2;
const sticky = redrawPace();
const stays = [];
for (const ms of [between, SLOW_REDRAW_MS + 20, between, between, QUICK_REDRAW_MS - 10, QUICK_REDRAW_MS - 10]) { sticky.note(ms); stays.push(sticky.slow); }
const timed = (run) => {
  const notes = [];
  const done = run(redrawStopwatch({ note: (ms) => notes.push(Math.round(ms)) }));
  return { notes, done };
};
const watch = {
  alone: timed((s) => { const a = s.start(1000, 0); s.check(1016, 0); return s.finish(a, 1040, 0); }),
  longFrame: timed((s) => { const a = s.start(1000, 0); s.check(1300, 0); return s.finish(a, 1340, 0); }),
  atTheLimit: timed((s) => { const a = s.start(0, 0); s.check(SLOW_REDRAW_MS, 0); return s.finish(a, SLOW_REDRAW_MS + 20, 0); }),
  quickPair: timed((s) => { const a = s.start(1000, 0); s.check(1016, 0); const b = s.start(1016, 0); return [s.finish(a, 1033, 0), s.finish(b, 1050, 0)]; }),
  longRun: timed((s) => { const a = s.start(1000, 0); s.check(1300, 0); const b = s.start(1300, 0); s.check(1600, 0); return [s.finish(a, 1620, 0), s.finish(b, 1640, 0)]; }),
  hiddenMeanwhile: timed((s) => { const a = s.start(1000, 0); s.check(9000, 1); return s.finish(a, 9000, 1); }),
};
const held = (o) => heldRedraw({ slow: true, busy: true, paused: false, rest: 0, sameLook: true, ...o });
const grid = makeGrid({ radius: 2, cols: 4, rows: 3 });
const world = { grid, raw: { width: 800, height: 400, owner: new Array(grid.size).fill(0) }, water: new Array(grid.size).fill(0), colors: new Array(grid.size).fill("#eee") };
const cam = { scale: 2, toScreen: (x, y) => [(x - 100) * 2 + 50, (y - 50) * 2 + 20], view: () => ({ x0: 0, y0: 0, x1: 1, y1: 1 }) };
const canvas = { style: {}, width: 0, height: 0, addEventListener() {}, getContext: () => blank };
const mm = new Minimap(canvas, world, cam, () => {});
const drawn = [];
const out = { drawImage: (img, ...box) => drawn.push({ base: img === mm.base, box }) };
const early = mm.backdrop(out, cam);
mm.rebuild();
const late = mm.backdrop(out, cam);
console.log(JSON.stringify({
  heldMotion: due({ hold: true }),
  heldPinch: due({ hold: true, gesture: true, cover: 0, ratio: 9 }),
  heldNoCache: due({ hold: true, hasCache: false }),
  heldOtherLook: due({ hold: true, keyMatches: false }),
  freeMotion: due({}),
  steps, odd: [odd.cost, odd.slow], stays,
  limits: [SLOW_REDRAW_MS, HOLD_PAUSE_MS, SETTLE_MS, QUICK_REDRAW_MS],
  waits: {
    fingerJustLanded: heldWait({ touching: true, moving: false, rest: 0, sinceMove: 40 }),
    fingerLongStill: heldWait({ touching: true, moving: true, rest: 0, sinceMove: 5000 }),
    flying: heldWait({ touching: false, moving: true, rest: 0, sinceMove: 9000 }),
    justStopped: heldWait({ touching: false, moving: false, rest: 100, sinceMove: 9000 }),
    jumped: heldWait({ touching: false, moving: false, rest: 0, sinceMove: 9000 }),
    longStopped: heldWait({ touching: false, moving: false, rest: 5000, sinceMove: 9000 }),
  },
  held: {
    moving: held({}), fast: held({ slow: false }), fingerStill: held({ paused: true }), otherLook: held({ sameLook: false }),
    justStopped: held({ busy: false, rest: SETTLE_MS - 1 }), settled: held({ busy: false, rest: SETTLE_MS }),
  },
  early, late, drawn, watch,
  rests: [fingerRests(100, 100, 101, 99), fingerRests(100, 100, 100, 100), fingerRests(100, 100, 100 + REST_SLOP, 100), fingerRests(100, 100, 100, 92)],
  slop: REST_SLOP,
}));
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class RedrawPaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.r = json.loads(out.stdout)

    def test_a_held_redraw_waits_unless_the_cache_is_missing_or_shows_another_look(self):
        r = self.r
        self.assertFalse(r["heldMotion"])
        self.assertFalse(r["heldPinch"])
        self.assertTrue(r["heldNoCache"])
        self.assertTrue(r["heldOtherLook"])
        self.assertTrue(r["freeMotion"])

    def test_one_slow_redraw_marks_the_device_slow_and_two_quick_ones_clear_it(self):
        slow, pause, settle, quick = self.r["limits"]
        self.assertTrue(80 <= slow <= 130, slow)
        self.assertTrue(40 <= quick < slow, quick)
        self.assertTrue(80 <= pause <= 250, pause)
        self.assertTrue(150 <= settle <= 400, settle)
        self.assertEqual(self.r["steps"], [[400, True], [30, False], [30, False], [200, True], [210, True], [200, True], [30, False]])
        self.assertEqual(self.r["odd"], [0, False])

    def test_a_redraw_between_the_two_limits_keeps_the_device_in_the_mode_it_was_in(self):
        self.assertEqual(self.r["stays"], [False, True, True, True, True, False])

    def test_a_slow_device_holds_redraws_while_the_map_moves_and_shortly_after(self):
        self.assertEqual(self.r["held"], {
            "moving": True, "fast": False, "fingerStill": False, "otherLook": False, "justStopped": True, "settled": False,
        })

    def test_a_held_redraw_always_has_a_frame_coming_a_timer_or_a_moving_camera(self):
        slow, pause, settle, quick = self.r["limits"]
        waits = self.r["waits"]
        self.assertEqual(waits["fingerJustLanded"], {"timer": "pause", "ms": pause - 40 + 1})
        self.assertEqual(waits["fingerLongStill"], {"timer": "pause", "ms": 1})
        self.assertIsNone(waits["flying"])
        self.assertEqual(waits["justStopped"], {"timer": "settle", "ms": settle - 100 + 1})
        self.assertEqual(waits["jumped"], {"timer": "settle", "ms": settle + 1})
        self.assertEqual(waits["longStopped"], {"timer": "settle", "ms": 1})

    def test_a_redraw_is_timed_two_frames_later_or_at_the_next_frame_once_that_frame_ran_long(self):
        slow = self.r["limits"][0]
        watch = self.r["watch"]
        self.assertEqual(watch["alone"], {"notes": [40], "done": True})
        self.assertEqual(watch["longFrame"], {"notes": [300], "done": False})
        self.assertEqual(watch["atTheLimit"], {"notes": [slow + 20], "done": True})
        self.assertEqual(watch["quickPair"], {"notes": [34], "done": [False, True]})
        self.assertEqual(watch["longRun"], {"notes": [300, 300], "done": [False, False]})
        self.assertEqual(watch["hiddenMeanwhile"], {"notes": [], "done": True})

    def test_a_finger_that_trembles_within_a_few_pixels_counts_as_resting(self):
        self.assertTrue(1 <= self.r["slop"] <= 6, self.r["slop"])
        self.assertEqual(self.r["rests"], [True, True, False, False])

    def test_the_minimap_base_is_drawn_over_the_whole_world_as_the_backdrop(self):
        self.assertFalse(self.r["early"])
        self.assertTrue(self.r["late"])
        self.assertEqual(len(self.r["drawn"]), 1)
        shot = self.r["drawn"][0]
        self.assertTrue(shot["base"])
        x, y, w, h = shot["box"]
        self.assertEqual((x, y), (-150, -80))
        self.assertAlmostEqual(w, 1600, places=6)
        self.assertAlmostEqual(h, 800, places=6)


class MainHoldsRedrawsTest(unittest.TestCase):
    def test_main_times_redraws_holds_them_in_motion_on_a_slow_device_and_fills_the_edges(self):
        src = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        self.assertIn("const pace = redrawPace();", src)
        self.assertIn("timeRedraw(t0);", src)
        self.assertIn("const stopwatch = redrawStopwatch(pace);", src)
        self.assertIn("const mark = stopwatch.start(t0, shownEpoch);", src)
        self.assertIn("if (!stopwatch.finish(mark, performance.now(), document.hidden ? -1 : shownEpoch)) return;", src)
        self.assertLess(src.index("stopwatch.check(t0, shownEpoch);"), src.index("const hold = heldRedraw("))
        self.assertIn("const busy = settling || touching || camNow !== drawnCam;", src)
        self.assertIn("const paused = touching && !moving && t0 - lastMoveAt >= HOLD_PAUSE_MS;", src)
        self.assertIn("const rest = t0 - Math.max(lastBusyAt, lastStaticAt);", src)
        self.assertIn("const hold = heldRedraw({ slow: pace.slow, busy, paused, rest, sameLook: !!c && cache.loose === cacheKey(false, false) });", src)
        self.assertIn("warmWanted = !settling;", src)
        self.assertIn("if (warmWanted && !pace.slow) scheduleWarm();", src)
        self.assertIn("staticRenderDue({ gesture: gestureZoom, hold, hasCache: !!c, keyMatches: sameKey || hold,", src)
        self.assertIn("cache.loose = cacheKey(false, false);", src)
        self.assertIn("const wait = heldWait({ touching, moving, rest, sinceMove: t0 - lastMoveAt });", src)
        self.assertIn('if (wait?.timer === "pause" && !pauseTimer) pauseTimer = setTimeout(() => { pauseTimer = 0; requestDraw(); }, wait.ms);', src)
        self.assertIn('if (wait?.timer === "settle" && !settleTimer) settleTimer = setTimeout(() => { settleTimer = 0; requestDraw(); }, wait.ms);', src)
        backdrop = src.index("minimap.backdrop(ctx, cam);")
        self.assertLess(backdrop, src.index("ctx.drawImage(cache.cv, dx, dy, vp.cssW * k, vp.cssH * k);"))
        self.assertEqual(src.count("waitForPause(p);"), 2)
        self.assertIn("if (fingerRests(p.restX, p.restY, p.x, p.y)) return;", src)
        down = src[src.index('canvas.addEventListener("pointerdown"'):src.index('canvas.addEventListener("pointermove"')]
        self.assertTrue("lastMoveAt = performance.now();" in down, "a new touch does not restart the pause clock")
        self.assertTrue("restX: e.clientX, restY: e.clientY" in down, "a new touch does not remember where it landed")
        self.assertFalse("waitForPause(" in down, "a finger that only rests must not schedule a redraw")


if __name__ == "__main__":
    unittest.main()
