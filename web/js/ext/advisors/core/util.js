import { LENS, RED, SLATE_LIGHT } from "../../../palette.js";
import { rampColor as sampleRamp } from "../../../color.js";
export { esc } from "../../../format.js";

export const fin = Number.isFinite;
export const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const ratio = (a, b) => (fin(a) && fin(b) && b !== 0 ? a / b : null);
export const sum = (list, f = (x) => x) => list.reduce((a, x) => { const v = f(x); return fin(v) ? a + v : a; }, 0);
export const uid = (() => { let n = 0; return (p = "adv") => `${p}-${++n}`; })();

export function quantile(sortedVals, q) {
  if (!sortedVals.length) return null;
  const k = (sortedVals.length - 1) * q;
  const lo = Math.floor(k), hi = Math.ceil(k);
  return sortedVals[lo] + (sortedVals[hi] - sortedVals[lo]) * (k - lo);
}

export function extent(vals, positive = false) {
  let a = Infinity, b = -Infinity;
  for (const v of vals) {
    if (!fin(v) || (positive && v <= 0)) continue;
    if (v < a) a = v;
    if (v > b) b = v;
  }
  return a <= b ? [a, b] : null;
}

export function robustDomain(vals, q = 0.02, positive = false) {
  const s = vals.filter((v) => fin(v) && (!positive || v > 0)).sort((a, b) => a - b);
  if (!s.length) return null;
  let lo = quantile(s, q), hi = quantile(s, 1 - q);
  if (!(hi > lo)) { lo = s[0]; hi = s[s.length - 1]; }
  if (!(hi > lo)) hi = lo + 1;
  return [lo, hi];
}

export function scale(domain, range, { log = false, clampOut = false } = {}) {
  const [d0, d1] = domain;
  const [r0, r1] = range;
  const t = log ? (v) => (v > 0 ? Math.log10(v) : null) : (v) => v;
  const a = t(d0), b = t(d1);
  const f = (v) => {
    if (!fin(v)) return null;
    const tv = t(v);
    if (tv == null) return null;
    let k = b === a ? 0.5 : (tv - a) / (b - a);
    if (clampOut) k = clamp(k, 0, 1);
    return r0 + k * (r1 - r0);
  };
  f.invert = (p) => {
    const k = (p - r0) / (r1 - r0 || 1);
    const tv = a + k * (b - a);
    return log ? 10 ** tv : tv;
  };
  f.domain = domain;
  f.range = range;
  f.log = log;
  return f;
}

export function ticks(d0, d1, n = 5) {
  if (!(d1 > d0)) return [d0];
  const step0 = (d1 - d0) / Math.max(1, n);
  const mag = 10 ** Math.floor(Math.log10(step0));
  const err = step0 / mag;
  const step = mag * (err >= 7.5 ? 10 : err >= 3.5 ? 5 : err >= 1.5 ? 2 : 1);
  const out = [];
  for (let v = Math.ceil(d0 / step) * step; v <= d1 + step * 1e-9; v += step) out.push(Math.abs(v) < step * 1e-9 ? 0 : +v.toPrecision(12));
  return out;
}

export function logTicks(d0, d1) {
  if (!(d0 > 0) || !(d1 > d0)) return [d0];
  const e0 = Math.floor(Math.log10(d0)), e1 = Math.ceil(Math.log10(d1));
  const mult = e1 - e0 <= 2 ? [1, 2, 5] : e1 - e0 <= 4 ? [1, 3] : [1];
  const out = [];
  for (let e = e0; e <= e1; e++) for (const m of mult) {
    const v = m * 10 ** e;
    if (v >= d0 * 0.999 && v <= d1 * 1.001) out.push(v);
  }
  return out.length >= 2 ? out : [d0, d1];
}

export function pad(domain, k = 0.04, log = false) {
  const [a, b] = domain;
  if (log) { const f = (b / a) ** k; return [a / f, b * f]; }
  const p = (b - a) * k || Math.abs(a) * 0.1 || 1;
  return [a - p, b + p];
}

export const RAMPS = {
  seq: LENS.sequential,
  div: LENS.diverging,
  heat: ["#E6E6E6", "#E2B4AF", "#D2625A", RED, "#7A1F1A"],
};

const hex2rgb = (h) => {
  let x = h.replace("#", "");
  if (x.length === 3) x = x[0] + x[0] + x[1] + x[1] + x[2] + x[2];
  const n = parseInt(x, 16);
  return [n >> 16, (n >> 8) & 255, n & 255];
};
const parsedRamps = new WeakMap();
function parsedRamp(ramp) {
  let stops = parsedRamps.get(ramp);
  if (!stops) {
    stops = ramp.map(hex2rgb);
    parsedRamps.set(ramp, stops);
  }
  return stops;
}
export function rampColor(ramp, t) {
  if (!fin(t)) return LENS.noData;
  const c = sampleRamp(parsedRamp(ramp), clamp(t, 0, 1));
  return `rgb(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])})`;
}
export function withAlpha(color, a) {
  if (color.startsWith("#")) return `rgba(${hex2rgb(color).join(",")},${a})`;
  const m = /rgba?\(([^)]+)\)/.exec(color);
  if (!m) return color;
  const p = m[1].split(",").slice(0, 3);
  return `rgba(${p.join(",")},${a})`;
}

export function colorScale(spec) {
  if (!spec) return () => SLATE_LIGHT;
  if (spec.type === "cat") {
    const m = spec.categories instanceof Map ? spec.categories : new Map(Object.entries(spec.categories || {}));
    return (v) => m.get(v) || spec.other || LENS.noData;
  }
  const ramp = spec.ramp || (spec.type === "div" ? RAMPS.div : RAMPS.seq);
  if (spec.type === "div") {
    const m = Math.max(Math.abs(spec.domain[0]), Math.abs(spec.domain[1])) || 1;
    const mid = spec.mid ?? 0;
    return (v) => (fin(v) ? rampColor(ramp, 0.5 + (v - mid) / (2 * m)) : LENS.noData);
  }
  const s = scale(spec.domain, [0, 1], { log: !!spec.log, clampOut: true });
  return (v) => {
    const t = s(v);
    return t == null ? LENS.noData : rampColor(ramp, t);
  };
}

export function el(tag, cls, html) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (html != null) e.innerHTML = html;
  return e;
}

export function rafThrottle(fn) {
  let queued = false, args = null;
  return (...a) => {
    args = a;
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; fn(...args); });
  };
}

export function onWidth(node, fn) {
  if (typeof ResizeObserver !== "function") return () => {};
  let last = -1;
  const run = rafThrottle(() => {
    const w = Math.round(node.clientWidth);
    if (w > 0 && w !== last) { last = w; fn(w); }
  });
  const ro = new ResizeObserver(run);
  ro.observe(node);
  return () => ro.disconnect();
}

export function sizeCanvas(cv, w, h) {
  const dpr = window.devicePixelRatio || 1;
  cv.width = Math.max(1, Math.round(w * dpr));
  cv.height = Math.max(1, Math.round(h * dpr));
  cv.style.width = `${w}px`;
  cv.style.height = `${h}px`;
  const c = cv.getContext("2d");
  c.setTransform(dpr, 0, 0, dpr, 0, 0);
  return c;
}
