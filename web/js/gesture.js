export const DOUBLE_MS = 260;
export const DOUBLE_PX = 12;
export const TAP_GUARD_MS = 400;
export const GESTURE_RENDER_MS = 170;

export function tapPlan(last, tap, pointerType) {
  const second = last && tap.t - last.t < DOUBLE_MS && Math.hypot(tap.x - last.x, tap.y - last.y) < DOUBLE_PX;
  if (pointerType === "touch") return second ? "skip" : "now";
  return second ? "zoom" : "wait";
}

export const tapSlop = (pointerType) => (pointerType === "mouse" ? 4 : 10);
export const leftTapSpot = (x0, y0, x, y, pointerType) => Math.hypot(x - x0, y - y0) > tapSlop(pointerType);

export const TOUCH_PLATE_PAD = 11;
export const touchReach = (Rpx) => Math.min(16, Rpx * 2.2);
export function nearestRect(rects, x, y, padY = 0) {
  let best = null, bestD = Infinity;
  for (const r of rects) {
    const dx = Math.max(r.x - x, 0, x - r.x - r.w), dy = Math.max(r.y - y, 0, y - r.y - r.h);
    if (dx > padY / 2 || dy > padY) continue;
    const d = Math.hypot(dx, dy);
    if (d < bestD) { bestD = d; best = r; }
  }
  return best;
}

export const GESTURE_MIN_COVER = 0.6;
export const GESTURE_MAX_BLUR = 3;
export const SLOW_REDRAW_MS = 100;
export const QUICK_REDRAW_MS = 70;
export const HOLD_PAUSE_MS = 140;
export const SETTLE_MS = 260;
export const REST_SLOP = 3;

export function coverShare(v, c) {
  const w = Math.min(v.x1, c.x1) - Math.max(v.x0, c.x0), h = Math.min(v.y1, c.y1) - Math.max(v.y0, c.y0);
  const area = (v.x1 - v.x0) * (v.y1 - v.y0);
  return w > 0 && h > 0 && area > 0 ? (w * h) / area : 0;
}

export function staticRenderDue({ gesture, hasCache, keyMatches, now, lastRender, cover = 0, ratio = 1, hold = false }) {
  if (!hasCache || !keyMatches) return true;
  if (hold) return false;
  if (!gesture) return true;
  if (cover >= GESTURE_MIN_COVER && ratio <= GESTURE_MAX_BLUR) return false;
  return now - lastRender >= GESTURE_RENDER_MS;
}

export function heldRedraw({ slow, busy, paused, rest, sameLook }) {
  return !!slow && !!sameLook && !paused && (!!busy || rest < SETTLE_MS);
}

export function heldWait({ touching, moving, rest, sinceMove }) {
  if (touching) return { timer: "pause", ms: Math.max(1, HOLD_PAUSE_MS - sinceMove + 1) };
  if (moving) return null;
  return { timer: "settle", ms: Math.max(1, SETTLE_MS - rest + 1) };
}

export function redrawPace(keep = 3) {
  const last = [];
  let slow = false;
  const cost = () => {
    if (!last.length) return 0;
    const middle = [...last].sort((a, b) => a - b)[Math.floor((last.length - 1) / 2)];
    return Math.max(last[last.length - 1], middle);
  };
  return {
    note(ms) {
      if (!(ms >= 0) || !Number.isFinite(ms)) return;
      last.push(ms);
      if (last.length > keep) last.shift();
      const c = cost();
      if (c > SLOW_REDRAW_MS) slow = true;
      else if (c < QUICK_REDRAW_MS) slow = false;
    },
    get cost() { return cost(); },
    get slow() { return slow; },
  };
}

export function redrawStopwatch(pace) {
  let open = null;
  const close = (now) => {
    pace.note(now - open.t0);
    open = null;
  };
  return {
    start(t0, epoch) {
      open = { t0, epoch };
      return open;
    },
    check(now, epoch) {
      if (open && open.epoch === epoch && now - open.t0 > SLOW_REDRAW_MS) close(now);
    },
    finish(mark, now, epoch) {
      if (open !== mark) return false;
      if (mark.epoch === epoch) close(now);
      else open = null;
      return true;
    },
  };
}

export const fingerRests = (x0, y0, x, y) => Math.hypot(x - x0, y - y0) < REST_SLOP;
