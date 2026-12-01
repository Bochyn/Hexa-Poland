import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DECISION_SCRIPT = """
import { nextSheetState, dragVelocity, FLICK_VELOCITY, FLICK_MIN_DIST, CLOSE_DISTANCE } from "./web/js/ui/sheet.js";
console.log(JSON.stringify({
  halfSmallUp: nextSheetState("half", { dy: -20, velocity: -0.1, travel: 350 }),
  halfSmallDown: nextSheetState("half", { dy: 30, velocity: 0.1, travel: 350 }),
  halfDragUp: nextSheetState("half", { dy: -90, velocity: -0.1, travel: 350 }),
  halfFlickUp: nextSheetState("half", { dy: -24, velocity: -0.6, travel: 350 }),
  halfTinyFlick: nextSheetState("half", { dy: -6, velocity: -1.2, travel: 350 }),
  halfDragDown: nextSheetState("half", { dy: CLOSE_DISTANCE, velocity: 0.05, travel: 350 }),
  halfFlickDown: nextSheetState("half", { dy: 24, velocity: 0.6, travel: 350 }),
  halfCancelUp: nextSheetState("half", { dy: -120, velocity: 0.7, travel: 350 }),
  halfCancelDown: nextSheetState("half", { dy: 120, velocity: -0.7, travel: 350 }),
  halfShortScreen: nextSheetState("half", { dy: -36, velocity: 0, travel: 100 }),
  fullSmallDown: nextSheetState("full", { dy: 20, velocity: 0.1, travel: 350 }),
  fullDragUp: nextSheetState("full", { dy: -100, velocity: -0.5, travel: 350 }),
  fullDragDown: nextSheetState("full", { dy: 90, velocity: 0.1, travel: 350 }),
  fullBigDragDown: nextSheetState("full", { dy: 400, velocity: 0.1, travel: 350 }),
  fullFlickDown: nextSheetState("full", { dy: 24, velocity: 0.6, travel: 350 }),
  fullCancelDown: nextSheetState("full", { dy: 120, velocity: -0.7, travel: 350 }),
  velUp: dragVelocity([{ y: 420, t: 100 }, { y: 390, t: 130 }, { y: 360, t: 160 }], 175),
  velDown: dragVelocity([{ y: 100, t: 100 }, { y: 160, t: 160 }], 170),
  velPaused: dragVelocity([{ y: 420, t: 100 }, { y: 360, t: 160 }], 320),
  velEmpty: dragVelocity([{ y: 100, t: 10 }]),
  consts: { FLICK_VELOCITY, FLICK_MIN_DIST, CLOSE_DISTANCE },
}));
"""

CONTROLLER_SCRIPT = """
import { setLang } from "./web/js/i18n.js";
import { attachSheet, resetSheet } from "./web/js/ui/sheet.js";
import { createUi } from "./web/js/app/api.js";

let mobile = true;
let reduced = true;
let durToken = "0ms";
let computedMatrix = "none";
const mqListeners = [];
const moCallbacks = [];
globalThis.matchMedia = (q) => ({
  get matches() { return q.includes("700px") ? mobile : q.includes("reduce") ? reduced : false; },
  addEventListener: (_t, fn) => mqListeners.push(fn),
});
globalThis.innerHeight = 932;
globalThis.addEventListener = () => {};
globalThis.getComputedStyle = () => ({ getPropertyValue: () => durToken, transform: computedMatrix });
globalThis.MutationObserver = class {
  constructor(cb) { this.cb = cb; moCallbacks.push(cb); }
  observe() {}
  disconnect() {}
};

function mkClassList(init = "") {
  const s = new Set(init.split(/\\s+/).filter(Boolean));
  return {
    add: (...a) => a.forEach((x) => s.add(x)),
    remove: (...a) => a.forEach((x) => s.delete(x)),
    toggle: (x, f) => { const on = f === undefined ? !s.has(x) : !!f; on ? s.add(x) : s.delete(x); return on; },
    contains: (x) => s.has(x),
    toString: () => [...s].join(" "),
  };
}

function mkNode(tag, cls = "", parent = null) {
  const attrs = new Map();
  const listeners = new Map();
  const captured = [];
  const released = [];
  const node = {
    id: "",
    tagName: tag.toUpperCase(),
    parentNode: parent,
    children: [],
    dataset: {},
    hidden: false,
    offsetWidth: 0,
    style: { transform: "", setProperty() {} },
    classList: mkClassList(cls),
    get className() { return this.classList.toString(); },
    set className(v) { this.classList = mkClassList(v); },
    setAttribute(k, v) { attrs.set(k, String(v)); },
    getAttribute(k) { return attrs.get(k) ?? null; },
    removeAttribute(k) { attrs.delete(k); },
    addEventListener(type, fn) { if (!listeners.has(type)) listeners.set(type, []); listeners.get(type).push(fn); },
    removeEventListener(type, fn) { const l = listeners.get(type); if (l) { const i = l.indexOf(fn); if (i >= 0) l.splice(i, 1); } },
    dispatch(type, ev = {}) { for (const fn of [...(listeners.get(type) || [])]) fn({ type, preventDefault() {}, ...ev }); },
    appendChild(ch) { ch.parentNode = this; this.children.push(ch); return ch; },
    matches(sel) {
      return sel.split(",").some((part) => {
        const p = part.trim();
        if (p.startsWith(".")) return this.classList.contains(p.slice(1));
        return this.tagName === p.toUpperCase();
      });
    },
    closest(sel) {
      let cur = this;
      while (cur) { if (cur.matches?.(sel)) return cur; cur = cur.parentNode; }
      return null;
    },
    querySelector(sel) {
      for (const ch of this.children) {
        if (ch.matches?.(sel)) return ch;
        const hit = ch.querySelector?.(sel);
        if (hit) return hit;
      }
      return null;
    },
    replaceWith(next) {
      if (!this.parentNode) return;
      const i = this.parentNode.children.indexOf(this);
      if (i >= 0) this.parentNode.children[i] = next;
      next.parentNode = this.parentNode;
    },
    getBoundingClientRect() {
      return this.classList.contains("sheet-full") ? { top: 58, bottom: 926, height: 868 } : { top: 413, bottom: 926, height: 513 };
    },
    setPointerCapture(id) { captured.push(id); },
    releasePointerCapture(id) { released.push(id); },
    _captured: captured,
    _released: released,
  };
  if (parent) parent.children.push(node);
  return node;
}

const body = mkNode("body");
const panel = mkNode("aside", "panel app-dock cv-dock", body);
panel.id = "app-dock-right";
const oldGrip = mkNode("div", "sheet-grip cv-grip", panel);
oldGrip.setAttribute("aria-hidden", "true");
const head = mkNode("header", "cv-head", panel);
const chipBtn = mkNode("button", "chip", head);
const bodySec = mkNode("section", "cv-sec", panel);

globalThis.document = {
  body,
  documentElement: mkNode("html"),
  createElement: (tag) => mkNode(tag),
  getElementById: (id) => (id === "topbar" ? { getBoundingClientRect: () => ({ bottom: 52 }) } : null),
  querySelector: () => (panel.classList.contains("sheet-full") && !panel.hidden ? panel : null),
};

setLang("pl");
let closedCount = 0;
const ctrl = attachSheet(panel, { onClose: () => { closedCount++; panel.hidden = true; } });
const upgradedGrip = panel.querySelector(".sheet-grip");
const initial = {
  tag: upgradedGrip.tagName,
  ariaHidden: upgradedGrip.getAttribute("aria-hidden"),
  expanded: upgradedGrip.getAttribute("aria-expanded"),
  controls: upgradedGrip.getAttribute("aria-controls"),
  labelPl: upgradedGrip.getAttribute("aria-label"),
  state: ctrl.state,
};

panel.dispatch("click", { target: upgradedGrip });
const afterTapFull = {
  state: ctrl.state,
  hasFull: panel.classList.contains("sheet-full"),
  bodyFull: body.classList.contains("sheet-full"),
  expanded: upgradedGrip.getAttribute("aria-expanded"),
  labelPl: upgradedGrip.getAttribute("aria-label"),
};

setLang("en");
panel.dispatch("click", { target: upgradedGrip });
const afterTapHalf = {
  state: ctrl.state,
  hasFull: panel.classList.contains("sheet-full"),
  bodyFull: body.classList.contains("sheet-full"),
  expanded: upgradedGrip.getAttribute("aria-expanded"),
  labelEn: upgradedGrip.getAttribute("aria-label"),
};

function dragOn(target, ys, { pointerType = "touch", dt = 20, cancel = false, pointerId = 1 } = {}) {
  let t = 1000;
  panel.dispatch("pointerdown", { pointerId, pointerType, clientX: 200, clientY: ys[0], timeStamp: t, target });
  for (let i = 1; i < ys.length; i++) {
    t += dt;
    panel.dispatch("pointermove", { pointerId, pointerType, clientX: 200, clientY: ys[i], timeStamp: t, target });
  }
  panel.dispatch(cancel ? "pointercancel" : "pointerup", { pointerId, pointerType, clientX: 200, clientY: ys[ys.length - 1], timeStamp: t + 10, target });
}

dragOn(head, [440, 420, 380, 320], { pointerType: "mouse" });
const afterMouseDrag = ctrl.state;

dragOn(chipBtn, [440, 400, 320]);
const afterChipDrag = ctrl.state;

dragOn(bodySec, [560, 500, 420]);
const afterBodyDrag = ctrl.state;

dragOn(head, [440, 410, 360, 310]);
const afterHeadDragUp = { state: ctrl.state, full: panel.classList.contains("sheet-full") };

panel.dispatch("click", { target: upgradedGrip });
const afterClickRightAfterDrag = ctrl.state;

dragOn(upgradedGrip, [70, 120, 190], { cancel: true });
const afterCancelFromFull = { state: ctrl.state, full: panel.classList.contains("sheet-full") };

dragOn(upgradedGrip, [70, 120, 190]);
const afterDragDownToHalf = { state: ctrl.state, full: panel.classList.contains("sheet-full"), closedCount };

dragOn(upgradedGrip, [425, 380, 300], { cancel: true });
const afterCancelFromHalf = { state: ctrl.state, full: panel.classList.contains("sheet-full") };

panel.dispatch("pointerdown", { pointerId: 3, pointerType: "touch", clientX: 200, clientY: 425, timeStamp: 2000, target: head });
panel.dispatch("pointermove", { pointerId: 3, pointerType: "touch", clientX: 200, clientY: 360, timeStamp: 2020, target: head });
panel.dispatch("click", { target: upgradedGrip });
const clickDuringLiveDragState = ctrl.state;
panel.dispatch("pointerup", { pointerId: 3, pointerType: "touch", clientX: 200, clientY: 310, timeStamp: 2040, target: head });
const afterLiveDragRelease = ctrl.state;

panel.dispatch("pointerdown", { pointerId: 7, pointerType: "touch", clientX: 200, clientY: 80, timeStamp: 3000, target: head });
panel.dispatch("pointermove", { pointerId: 7, pointerType: "touch", clientX: 200, clientY: 130, timeStamp: 3020, target: head });
const capturedBeforeReset = panel._captured.slice();
resetSheet(panel);
const releasedOnReset = panel._released.slice();
panel.dispatch("pointermove", { pointerId: 7, pointerType: "touch", clientX: 200, clientY: 220, timeStamp: 3040, target: head });
panel.dispatch("pointerup", { pointerId: 7, pointerType: "touch", clientX: 200, clientY: 220, timeStamp: 3050, target: head });
const afterResetMidDrag = {
  state: ctrl.state,
  full: panel.classList.contains("sheet-full"),
  transform: panel.style.transform,
  capturedBeforeReset,
  releasedOnReset,
};

reduced = false;
durToken = "240ms";
ctrl.setState("full");
computedMatrix = "matrix(1, 0, 0, 1, 0, 140)";
panel.dispatch("pointerdown", { pointerId: 9, pointerType: "touch", clientX: 200, clientY: 200, timeStamp: 4000, target: head });
panel.dispatch("pointermove", { pointerId: 9, pointerType: "touch", clientX: 200, clientY: 220, timeStamp: 4020, target: head });
const midFlightUpGrabTransform = panel.style.transform;
panel.dispatch("pointerup", { pointerId: 9, pointerType: "touch", clientX: 200, clientY: 220, timeStamp: 4040, target: head });

ctrl.setState("half");
computedMatrix = "matrix(1, 0, 0, 1, 0, 180)";
panel.dispatch("pointerdown", { pointerId: 10, pointerType: "touch", clientX: 200, clientY: 240, timeStamp: 5000, target: head });
panel.dispatch("pointermove", { pointerId: 10, pointerType: "touch", clientX: 200, clientY: 200, timeStamp: 5020, target: head });
const midFlightDownGrabTransform = panel.style.transform;
panel.dispatch("pointerup", { pointerId: 10, pointerType: "touch", clientX: 200, clientY: 200, timeStamp: 5040, target: head });
reduced = true;
durToken = "0ms";
computedMatrix = "none";
resetSheet(panel);

dragOn(upgradedGrip, [425, 470, 540]);
const afterDragDownClose = { state: ctrl.state, closedCount, hidden: panel.hidden };

const ui = createUi({ mode: "advisor", setMode() {} }, { toast() {}, onLayout() {} });
const leftDock = ui.dock("left", { width: 380, label: "Advisors" });
const advRoot = mkNode("div", "adv-root", leftDock);
const rawAdvGrip = mkNode("div", "adv-grip", advRoot);
rawAdvGrip.setAttribute("aria-hidden", "true");
moCallbacks.forEach((cb) => cb());
const upgradedAdvGrip = leftDock.querySelector(".sheet-grip");
const dockUpgrade = {
  dockId: leftDock.id,
  tag: upgradedAdvGrip?.tagName,
  controls: upgradedAdvGrip?.getAttribute("aria-controls"),
  expanded: upgradedAdvGrip?.getAttribute("aria-expanded"),
  label: upgradedAdvGrip?.getAttribute("aria-label"),
};

panel.hidden = false;
ctrl.setState("full");
mobile = false;
mqListeners.forEach((fn) => fn());
const afterDesktop = { state: ctrl.state, full: panel.classList.contains("sheet-full"), bodyFull: body.classList.contains("sheet-full") };

console.log(JSON.stringify({
  initial, afterTapFull, afterTapHalf, afterMouseDrag, afterChipDrag, afterBodyDrag,
  afterHeadDragUp, afterClickRightAfterDrag, afterCancelFromFull, afterDragDownToHalf, afterCancelFromHalf,
  clickDuringLiveDragState, afterLiveDragRelease, afterResetMidDrag,
  midFlightUpGrabTransform, midFlightDownGrabTransform,
  afterDragDownClose, dockUpgrade, afterDesktop,
}));
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class SheetTests(unittest.TestCase):
    def test_next_state_decisions(self):
        out = subprocess.run(["node", "--input-type=module", "-e", DECISION_SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        r = json.loads(out.stdout)
        self.assertEqual(r["halfSmallUp"], "half")
        self.assertEqual(r["halfSmallDown"], "half")
        self.assertEqual(r["halfDragUp"], "full")
        self.assertEqual(r["halfFlickUp"], "full")
        self.assertEqual(r["halfTinyFlick"], "half")
        self.assertEqual(r["halfDragDown"], "closed")
        self.assertEqual(r["halfFlickDown"], "closed")
        self.assertEqual(r["halfCancelUp"], "half")
        self.assertEqual(r["halfCancelDown"], "half")
        self.assertEqual(r["halfShortScreen"], "full")
        self.assertEqual(r["fullSmallDown"], "full")
        self.assertEqual(r["fullDragUp"], "full")
        self.assertEqual(r["fullDragDown"], "half")
        self.assertEqual(r["fullBigDragDown"], "half")
        self.assertEqual(r["fullFlickDown"], "half")
        self.assertEqual(r["fullCancelDown"], "full")
        self.assertAlmostEqual(r["velUp"], -1.0, places=3)
        self.assertAlmostEqual(r["velDown"], 1.0, places=3)
        self.assertEqual(r["velPaused"], 0)
        self.assertEqual(r["velEmpty"], 0)

    def test_controller_lifecycle_and_accessibility(self):
        out = subprocess.run(["node", "--input-type=module", "-e", CONTROLLER_SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        r = json.loads(out.stdout)
        self.assertEqual(r["initial"]["tag"], "BUTTON")
        self.assertIsNone(r["initial"]["ariaHidden"])
        self.assertEqual(r["initial"]["expanded"], "false")
        self.assertEqual(r["initial"]["controls"], "app-dock-right")
        self.assertTrue(r["initial"]["labelPl"])
        self.assertEqual(r["initial"]["state"], "half")

        self.assertEqual(r["afterTapFull"]["state"], "full")
        self.assertTrue(r["afterTapFull"]["hasFull"])
        self.assertTrue(r["afterTapFull"]["bodyFull"])
        self.assertEqual(r["afterTapFull"]["expanded"], "true")
        self.assertEqual(r["afterTapFull"]["labelPl"], r["initial"]["labelPl"])

        self.assertEqual(r["afterTapHalf"]["state"], "half")
        self.assertFalse(r["afterTapHalf"]["hasFull"])
        self.assertFalse(r["afterTapHalf"]["bodyFull"])
        self.assertEqual(r["afterTapHalf"]["expanded"], "false")
        self.assertIn("full", r["afterTapHalf"]["labelEn"].lower())

        self.assertEqual(r["afterMouseDrag"], "half")
        self.assertEqual(r["afterChipDrag"], "half")
        self.assertEqual(r["afterBodyDrag"], "half")
        self.assertEqual(r["afterHeadDragUp"], {"state": "full", "full": True})
        self.assertEqual(r["afterClickRightAfterDrag"], "full")
        self.assertEqual(r["afterCancelFromFull"], {"state": "full", "full": True})
        self.assertEqual(r["afterDragDownToHalf"], {"state": "half", "full": False, "closedCount": 0})
        self.assertEqual(r["afterCancelFromHalf"], {"state": "half", "full": False})
        self.assertEqual(r["clickDuringLiveDragState"], "half")
        self.assertEqual(r["afterLiveDragRelease"], "full")
        self.assertIn(7, r["afterResetMidDrag"]["capturedBeforeReset"])
        self.assertIn(7, r["afterResetMidDrag"]["releasedOnReset"])
        self.assertEqual(r["afterResetMidDrag"]["state"], "half")
        self.assertFalse(r["afterResetMidDrag"]["full"])
        self.assertEqual(r["afterResetMidDrag"]["transform"], "")
        self.assertEqual(r["midFlightUpGrabTransform"], "translateY(160px)")
        self.assertEqual(r["midFlightDownGrabTransform"], "translateY(140px)")
        self.assertEqual(r["afterDragDownClose"], {"state": "half", "closedCount": 1, "hidden": True})
        self.assertEqual(r["dockUpgrade"]["dockId"], "app-dock-left")
        self.assertEqual(r["dockUpgrade"]["tag"], "BUTTON")
        self.assertEqual(r["dockUpgrade"]["controls"], "app-dock-left")
        self.assertEqual(r["dockUpgrade"]["expanded"], "false")
        self.assertTrue(r["dockUpgrade"]["label"])
        self.assertEqual(r["afterDesktop"], {"state": "half", "full": False, "bodyFull": False})

    def test_single_implementation_and_css_guards(self):
        style = (ROOT / "web/css/style.css").read_text(encoding="utf-8")
        cityview = (ROOT / "web/css/cityview.css").read_text(encoding="utf-8")
        motion = (ROOT / "web/css/motion.css").read_text(encoding="utf-8")
        info = (ROOT / "web/js/ui/infoPanel.js").read_text(encoding="utf-8")
        cv = (ROOT / "web/js/ext/cityView/index.js").read_text(encoding="utf-8")
        screen = (ROOT / "web/js/ext/cityView/screen.js").read_text(encoding="utf-8")
        api = (ROOT / "web/js/app/api.js").read_text(encoding="utf-8")

        self.assertRegex(style, r"\.cp-close \{[^}]*position: relative;")
        self.assertNotRegex(style, r"\.cp-close \{[^}]*position: static;")
        self.assertRegex(style, r"#city-panel\.sheet-full, \.app-dock\.sheet-full \{ top: calc\(var\(--topbar-h\) \+ 6px\); height: auto; \}")
        self.assertRegex(style, r"\.sheet-grip \{[^}]*height: 44px;")
        self.assertRegex(style, r"\.sheet-grip \{[^}]*background: var\(--fill-solid\);")
        self.assertRegex(style, r"\.cv-dock \.cv-tabs, \.app-dock\.adv-dock \.adv-head \{ background: var\(--fill-solid\); \}")
        self.assertRegex(style, r"\.app-dock\.adv-dock \.adv-grip \{[^}]*position: sticky; top: 0;")
        self.assertRegex(style, r"\.app-dock\.adv-dock \.adv-head \{ top: 44px;")
        self.assertRegex(style, r"\.yield-grid \{ grid-template-columns: repeat\(5, minmax\(0, auto\)\);")
        self.assertNotRegex(style, r"\.yield-tile \.lbl \{[^}]*font-size: 10px")
        self.assertRegex(cityview, r"\.cv-dock \.cv-grip \{[^}]*height: 44px;")
        self.assertRegex(cityview, r"\.cv-tabs \{ top: 44px; z-index: 5; padding: 5px 8px; \}")
        self.assertIn("function stickyOffset(el)", screen)
        self.assertIn("#city-panel.sheet-dragging, .app-dock.sheet-dragging { transition: none; }", motion)
        self.assertNotIn("dragging-sheet", info + motion)
        self.assertNotIn("cv-dragging", cv + motion)
        self.assertNotIn("installSheetSwipe", info)
        self.assertNotIn("installSwipe", cv)
        self.assertIn("./sheet.js", info)
        self.assertIn("../../ui/sheet.js", cv)
        self.assertIn("../ui/sheet.js", api)


if __name__ == "__main__":
    unittest.main()
