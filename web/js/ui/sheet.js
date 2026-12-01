import { esc } from "../format.js";
import { t } from "../i18n.js";
import { leaveMs } from "./motion.js";

export const MOBILE_QUERY = "(max-width: 700px)";
export const DRAG_SLOP = 6;
export const CLOSE_DISTANCE = 80;
export const FLICK_VELOCITY = 0.45;
export const FLICK_MIN_DIST = 18;

const DEFAULT_HEAD = ".sheet-grip, .cv-grip, .adv-grip, .cp-head, .cv-head, .adv-head";
const INTERACTIVE = "button, a, input, select, textarea, summary";
const controllers = new WeakMap();

export function nextSheetState(state, { dy = 0, velocity = 0, travel = 240 } = {}) {
  const step = travel > 0 ? Math.min(CLOSE_DISTANCE, Math.max(32, travel * 0.25), travel * 0.5) : 64;
  if (state === "full") {
    if (velocity >= FLICK_VELOCITY && dy >= FLICK_MIN_DIST) return "half";
    if (velocity <= -FLICK_VELOCITY) return "full";
    return dy >= step ? "half" : "full";
  }
  if (velocity <= -FLICK_VELOCITY && dy <= -FLICK_MIN_DIST) return "full";
  if (velocity >= FLICK_VELOCITY && dy >= FLICK_MIN_DIST) return "closed";
  if (velocity >= FLICK_VELOCITY && dy < 0) return "half";
  if (velocity <= -FLICK_VELOCITY && dy > 0) return "half";
  if (dy <= -step) return "full";
  if (dy >= CLOSE_DISTANCE) return "closed";
  return "half";
}

export function dragVelocity(samples, now = null) {
  if (!samples || samples.length < 2) return 0;
  const last = samples[samples.length - 1];
  if (now != null && now - last.t > 120) return 0;
  let ref = samples[0];
  for (let i = samples.length - 2; i >= 0; i--) {
    ref = samples[i];
    if (last.t - ref.t >= 60) break;
  }
  const dt = last.t - ref.t;
  if (dt <= 0 || dt > 250) return 0;
  return (last.y - ref.y) / dt;
}

export function sheetGripHtml(extraClass = "", controlsId = "") {
  const cls = extraClass ? `sheet-grip ${extraClass}` : "sheet-grip";
  const ctrl = controlsId ? ` aria-controls="${esc(controlsId)}"` : "";
  return `<button type="button" class="${cls}" aria-expanded="false" aria-label="${esc(t("sheet.fullHeight"))}"${ctrl}></button>`;
}

function isMobileViewport() {
  return typeof matchMedia === "function" && matchMedia(MOBILE_QUERY).matches;
}

function prefersReducedMotion() {
  return typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function syncBodyFull() {
  if (typeof document === "undefined" || !document.body) return;
  const any = !!document.querySelector?.("#city-panel.sheet-full:not([hidden]), .app-dock.sheet-full:not([hidden])");
  document.body.classList.toggle("sheet-full", any);
}

function ensureGripButton(el, expanded) {
  const raw = el.querySelector?.(".sheet-grip, .cv-grip, .adv-grip");
  if (!raw) return null;
  let btn = raw;
  if (raw.tagName !== "BUTTON" && typeof document !== "undefined" && typeof document.createElement === "function") {
    btn = document.createElement("button");
    btn.type = "button";
    const classes = new Set(["sheet-grip"]);
    for (const c of String(raw.className || "").split(/\s+/)) if (c) classes.add(c);
    btn.className = [...classes].join(" ");
    raw.replaceWith?.(btn);
  }
  btn.removeAttribute?.("aria-hidden");
  btn.setAttribute("aria-expanded", String(expanded));
  btn.setAttribute("aria-label", t("sheet.fullHeight"));
  if (el.id) btn.setAttribute("aria-controls", el.id);
  else btn.removeAttribute?.("aria-controls");
  return btn;
}

function currentTranslateY(el) {
  if (typeof getComputedStyle !== "function") return 0;
  const tr = getComputedStyle(el).transform;
  if (!tr || tr === "none") return 0;
  const m = tr.match(/matrix\(([^)]+)\)/);
  if (!m) return 0;
  const parts = m[1].split(",");
  const y = parseFloat(parts[5]);
  return Number.isFinite(y) ? y : 0;
}

export function attachSheet(el, opts = {}) {
  if (!el) return null;
  const existing = controllers.get(el);
  if (existing) {
    if (opts.onClose !== undefined) existing._setOnClose(opts.onClose);
    if (opts.headSelector !== undefined) existing._setHeadSelector(opts.headSelector);
    existing.sync();
    return existing;
  }

  let state = "half";
  let onClose = opts.onClose || null;
  let headSelector = opts.headSelector || DEFAULT_HEAD;
  let drag = null;
  let savedTravel = 0;
  let savedHeight = 0;
  let suppressClickUntil = 0;
  let settleCleanup = null;

  function cancelSettle() {
    if (!settleCleanup) return;
    const fn = settleCleanup;
    settleCleanup = null;
    fn();
  }

  function releaseCapture(d) {
    if (!d?.captured) return;
    d.captured = false;
    try { el.releasePointerCapture?.(d.id); } catch {}
  }

  function waitTransition(dur, onDone) {
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      settleCleanup = null;
      el.removeEventListener("transitionend", onEnd);
      clearTimeout(timer);
      onDone?.();
    };
    const onEnd = (ev) => {
      if (ev.target === el && ev.propertyName === "transform") finish();
    };
    const timer = setTimeout(finish, dur + 80);
    el.addEventListener("transitionend", onEnd);
    settleCleanup = () => {
      if (done) return;
      done = true;
      el.removeEventListener("transitionend", onEnd);
      clearTimeout(timer);
    };
  }

  function sync() {
    ensureGripButton(el, state === "full");
    syncBodyFull();
  }

  function snapToHalfDom() {
    el.classList.add("sheet-dragging");
    el.classList.remove("sheet-full");
    el.style.transform = "";
    el.getBoundingClientRect?.();
    el.classList.remove("sheet-dragging");
    syncBodyFull();
  }

  function measureHalfTravel() {
    const rect = el.getBoundingClientRect?.();
    const bar = document.getElementById?.("topbar")?.getBoundingClientRect?.();
    const fullTop = (bar ? bar.bottom : 52) + 6;
    if (!rect) return 240;
    return Math.max(0, rect.top - fullTop);
  }

  function measureFullTravel() {
    const h = typeof innerHeight === "number" ? innerHeight : 0;
    if (savedTravel > 0 && savedHeight === h) return savedTravel;
    const fullTop = el.getBoundingClientRect?.().top ?? 0;
    el.classList.add("sheet-dragging");
    el.classList.remove("sheet-full");
    const halfTop = el.getBoundingClientRect?.().top ?? fullTop;
    el.classList.add("sheet-full");
    el.getBoundingClientRect?.();
    el.classList.remove("sheet-dragging");
    savedTravel = Math.max(0, halfTop - fullTop);
    savedHeight = h;
    return savedTravel;
  }

  function setState(next, { animate = true } = {}) {
    cancelSettle();
    if (!isMobileViewport()) {
      reset();
      return;
    }
    if (next === "closed") {
      state = "half";
      el.classList.remove("sheet-dragging", "sheet-full");
      el.style.transform = "";
      sync();
      onClose?.();
      return;
    }

    const dur = animate && !prefersReducedMotion() ? leaveMs() : 0;
    if (next === "full") {
      if (!el.classList.contains("sheet-full")) {
        const halfTop = el.getBoundingClientRect?.().top ?? 0;
        el.classList.add("sheet-dragging", "sheet-full");
        const fullTop = el.getBoundingClientRect?.().top ?? halfTop;
        const travel = Math.max(0, halfTop - fullTop);
        savedTravel = travel;
        savedHeight = typeof innerHeight === "number" ? innerHeight : 0;
        if (travel > 1 && dur > 0) {
          el.style.transform = `translateY(${travel}px)`;
          el.getBoundingClientRect?.();
        }
      }
      const willMove = dur > 0 && (!!el.style.transform || currentTranslateY(el) > 0.5);
      state = "full";
      el.classList.remove("sheet-dragging");
      el.style.transform = "";
      sync();
      if (willMove) waitTransition(dur, null);
      return;
    }

    state = "half";
    sync();
    if (!el.classList.contains("sheet-full")) {
      const willMove = dur > 0 && (!!el.style.transform || currentTranslateY(el) > 0.5);
      el.classList.remove("sheet-dragging");
      el.style.transform = "";
      if (willMove) waitTransition(dur, null);
      return;
    }

    const travel = measureFullTravel();
    if (dur <= 0 || travel <= 1) {
      snapToHalfDom();
      return;
    }

    el.classList.remove("sheet-dragging");
    el.style.transform = `translateY(${travel}px)`;
    waitTransition(dur, snapToHalfDom);
  }

  function reset() {
    cancelSettle();
    if (drag) {
      if (drag.moved) suppressClickUntil = performance.now() + 350;
      releaseCapture(drag);
      drag = null;
    }
    state = "half";
    el.classList.remove("sheet-dragging", "sheet-full");
    el.style.transform = "";
    sync();
  }

  el.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" || !isMobileViewport() || el.hidden) return;
    if (e.isPrimary === false || drag) return;
    const onGrip = e.target?.closest?.(".sheet-grip, .cv-grip, .adv-grip");
    if (!onGrip) {
      if (!e.target?.closest?.(headSelector)) return;
      if (e.target?.closest?.(INTERACTIVE)) return;
    }
    let baseOffset = null;
    if (settleCleanup) {
      baseOffset = currentTranslateY(el);
      cancelSettle();
      el.classList.add("sheet-dragging");
      el.style.transform = `translateY(${baseOffset}px)`;
    }
    const ts = e.timeStamp || performance.now();
    const isFullDom = el.classList.contains("sheet-full");
    const travel = isFullDom ? measureFullTravel() : 0;
    drag = {
      id: e.pointerId,
      startX: e.clientX,
      startY: e.clientY,
      dy: 0,
      moved: false,
      captured: false,
      onGrip: !!onGrip,
      startState: state,
      fullDuringDrag: isFullDom,
      startOffset: baseOffset != null ? baseOffset : (isFullDom && state === "half" ? travel : 0),
      travel,
      samples: [{ y: e.clientY, t: ts }],
    };
  });

  el.addEventListener("pointermove", (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.startX;
    const dy = e.clientY - drag.startY;
    drag.dy = dy;
    drag.samples.push({ y: e.clientY, t: e.timeStamp || performance.now() });
    if (drag.samples.length > 8) drag.samples.shift();

    if (!drag.moved) {
      if (!drag.onGrip && Math.abs(dx) >= DRAG_SLOP && Math.abs(dx) > Math.abs(dy)) {
        drag = null;
        return;
      }
      if (Math.abs(dy) < DRAG_SLOP) return;
      drag.moved = true;
      try { el.setPointerCapture?.(e.pointerId); drag.captured = true; } catch {}
    }

    if (drag.startState === "half") {
      if (drag.startOffset + dy < 0 && !drag.fullDuringDrag) {
        const halfTop = el.getBoundingClientRect?.().top ?? 0;
        el.classList.add("sheet-dragging", "sheet-full");
        const fullTop = el.getBoundingClientRect?.().top ?? halfTop;
        drag.travel = Math.max(0, halfTop - fullTop);
        drag.startOffset += drag.travel;
        savedTravel = drag.travel;
        savedHeight = typeof innerHeight === "number" ? innerHeight : 0;
        drag.fullDuringDrag = true;
      }
      el.classList.add("sheet-dragging");
      el.style.transform = `translateY(${Math.max(0, drag.startOffset + dy)}px)`;
      return;
    }

    el.classList.add("sheet-dragging");
    el.style.transform = `translateY(${Math.max(0, drag.startOffset + dy)}px)`;
  });

  const finishDrag = (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const d = drag;
    drag = null;
    releaseCapture(d);
    if (!d.moved) {
      if (el.classList.contains("sheet-dragging")) setState(d.startState);
      return;
    }
    suppressClickUntil = performance.now() + 350;
    if (e.type === "pointercancel") {
      setState(d.startState);
      return;
    }
    const now = e.timeStamp || performance.now();
    if (d.samples.length && d.samples[d.samples.length - 1].y !== e.clientY) {
      d.samples.push({ y: e.clientY, t: now });
    }
    const velocity = dragVelocity(d.samples, now);
    const travel = d.travel || (d.startState === "full" ? measureFullTravel() : measureHalfTravel());
    const next = nextSheetState(d.startState, { dy: d.dy, velocity, travel });
    setState(next);
  };

  el.addEventListener("pointerup", finishDrag);
  el.addEventListener("pointercancel", finishDrag);

  el.addEventListener("click", (e) => {
    const grip = e.target?.closest?.(".sheet-grip");
    if (!grip || !isMobileViewport()) return;
    if (drag || performance.now() < suppressClickUntil) {
      e.preventDefault();
      return;
    }
    setState(state === "full" ? "half" : "full");
  });

  if (typeof MutationObserver === "function") {
    const mo = new MutationObserver(() => {
      const raw = el.querySelector?.(".sheet-grip, .cv-grip, .adv-grip");
      if (raw && raw.tagName !== "BUTTON") sync();
    });
    mo.observe(el, { childList: true });
  }

  if (typeof matchMedia === "function") {
    const mq = matchMedia(MOBILE_QUERY);
    const onMq = () => { if (!mq.matches) reset(); };
    if (typeof mq.addEventListener === "function") mq.addEventListener("change", onMq);
  }

  const api = {
    get state() { return state; },
    setState,
    toggle: () => setState(state === "full" ? "half" : "full"),
    reset,
    sync,
    _setOnClose(fn) { onClose = fn; },
    _setHeadSelector(sel) { headSelector = sel || DEFAULT_HEAD; },
  };
  controllers.set(el, api);
  sync();
  return api;
}

export function resetSheet(el) {
  controllers.get(el)?.reset();
}
