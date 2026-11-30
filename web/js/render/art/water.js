import { MAP } from "../../palette.js";
import { parseHex } from "../../color.js";

const tint = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
const RIVER_BODY = MAP.river;
const RIVER_THIN = 0.45;

const CHAIKIN_ITERS = 3;

const geomCache = new WeakMap();
function shoreGeom(w) {
  let G = geomCache.get(w);
  if (G && G.water === w.water) return G;
  const { grid, water } = w;
  const n = grid.size, K = grid.corners, R = grid.R;
  const ex0 = [], ey0 = [], ex1 = [], ey1 = [];
  const out = new Map();
  const key = (x, y) => `${Math.round(x * 16)},${Math.round(y * 16)}`;
  const addEdge = (ax, ay, bx, by) => {
    out.set(key(ax, ay), ex0.length);
    ex0.push(ax); ey0.push(ay); ex1.push(bx); ey1.push(by);
  };
  let xMin = Infinity, yMin = Infinity, xMax = -Infinity, yMax = -Infinity;
  for (let i = 0; i < n; i++) {
    const x = grid.cx(i), y = grid.cy(i);
    if (x < xMin) xMin = x;
    if (x > xMax) xMax = x;
    if (y < yMin) yMin = y;
    if (y > yMax) yMax = y;
    for (let d = 0; d < 6; d++) {
      const j = grid.neighbour(i, d);
      const a = K[d], b = K[(d + 1) % 6];
      if (water[i]) {
        if (j >= 0 && !water[j]) addEdge(x + a[0], y + a[1], x + b[0], y + b[1]);
      } else if (j < 0) {
        addEdge(x + b[0], y + b[1], x + a[0], y + a[1]);
      }
    }
  }

  const loops = [];
  const used = new Uint8Array(ex0.length);
  for (let e0 = 0; e0 < ex0.length; e0++) {
    if (used[e0]) continue;
    const es = [];
    for (let e = e0; e != null && !used[e]; e = out.get(key(ex1[e], ey1[e]))) {
      used[e] = 1;
      es.push(e);
    }
    if (es.length < 3) continue;
    let xs = es.map((e) => (ex0[e] + ex1[e]) / 2), ys = es.map((e) => (ey0[e] + ey1[e]) / 2);
    for (let it = 0; it < CHAIKIN_ITERS; it++) {
      const m = xs.length;
      const nx = new Array(2 * m), ny = new Array(2 * m);
      for (let k = 0; k < m; k++) {
        const k1 = (k + 1) % m;
        nx[2 * k] = 0.75 * xs[k] + 0.25 * xs[k1];
        ny[2 * k] = 0.75 * ys[k] + 0.25 * ys[k1];
        nx[2 * k + 1] = 0.25 * xs[k] + 0.75 * xs[k1];
        ny[2 * k + 1] = 0.25 * ys[k] + 0.75 * ys[k1];
      }
      xs = nx; ys = ny;
    }
    loops.push({ x: xs, y: ys });
  }

  const pad = 6 * R;
  const rect = [xMin - pad, yMin - pad, xMax - xMin + 2 * pad, yMax - yMin + 2 * pad];
  const waterRegion = new Path2D();
  waterRegion.rect(...rect);
  for (const L of loops) {
    waterRegion.moveTo(L.x[0], L.y[0]);
    for (let k = 1; k < L.x.length; k++) waterRegion.lineTo(L.x[k], L.y[k]);
    waterRegion.closePath();
  }
  const landRegion = new Path2D(waterRegion);
  landRegion.rect(...rect);

  G = { water, waterRegion, landRegion };
  geomCache.set(w, G);
  return G;
}

export function shoreRegions(w) {
  const G = shoreGeom(w);
  return { water: G.waterRegion, land: G.landRegion };
}

const riverCache = new WeakMap();

function prepRivers(w) {
  const rivers = w.raw?.rivers || [];
  let prep = riverCache.get(rivers);
  if (prep) return prep;
  const grid = w.grid, elev = w.raw?.elev, water = w.water;
  const height = (x, y) => {
    if (!grid || !elev) return null;
    const c = grid.cellAt(x, y);
    if (c < 0) return null;
    return water && water[c] ? -1e4 : elev[c];
  };
  prep = [];
  for (const rv of rivers) {
    let p = rv.pts;
    if (!p || p.length < 4) continue;
    const n = p.length;
    const h0 = height(p[0], p[1]), h1 = height(p[n - 2], p[n - 1]);
    if (h0 != null && h1 != null && h0 < h1) {
      const q = [];
      for (let k = n - 2; k >= 0; k -= 2) q.push(p[k], p[k + 1]);
      p = q;
    }
    const cum = new Float64Array(n / 2);
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (let k = 0; k < n; k += 2) {
      if (k) cum[k / 2] = cum[k / 2 - 1] + Math.hypot(p[k] - p[k - 2], p[k + 1] - p[k - 1]);
      x0 = Math.min(x0, p[k]); x1 = Math.max(x1, p[k]);
      y0 = Math.min(y0, p[k + 1]); y1 = Math.max(y1, p[k + 1]);
    }
    prep.push({ pts: p, cum, len: cum[cum.length - 1], bbox: [x0, y0, x1, y1], rank: rv.rank });
  }
  riverCache.set(rivers, prep);
  return prep;
}

function visibleRect(ctx) {
  if (!ctx.getTransform || !ctx.canvas) return null;
  const m = ctx.getTransform();
  if (!m.a || !m.d || m.b || m.c) return null;
  const xa = -m.e / m.a, xb = (ctx.canvas.width - m.e) / m.a;
  const ya = -m.f / m.d, yb = (ctx.canvas.height - m.f) / m.d;
  return [Math.min(xa, xb), Math.min(ya, yb), Math.max(xa, xb), Math.max(ya, yb)];
}

function ribbon(P, p, halfWidth) {
  const n = p.length / 2;
  const L = new Float64Array(n * 2), Rr = new Float64Array(n * 2);
  for (let k = 0; k < n; k++) {
    const i0 = Math.max(0, k - 1) * 2, i1 = Math.min(n - 1, k + 1) * 2;
    let dx = p[i1] - p[i0], dy = p[i1 + 1] - p[i0 + 1];
    const dl = Math.hypot(dx, dy) || 1;
    dx /= dl; dy /= dl;
    let miter = 1;
    if (k > 0 && k < n - 1) {
      let sx = p[k * 2 + 2] - p[k * 2], sy = p[k * 2 + 3] - p[k * 2 + 1];
      const sl = Math.hypot(sx, sy) || 1;
      sx /= sl; sy /= sl;
      miter = 1 / Math.max(0.55, dx * sx + dy * sy);
    }
    const hw = halfWidth(k) * miter;
    L[k * 2] = p[k * 2] - dy * hw; L[k * 2 + 1] = p[k * 2 + 1] + dx * hw;
    Rr[k * 2] = p[k * 2] + dy * hw; Rr[k * 2 + 1] = p[k * 2 + 1] - dx * hw;
  }
  P.moveTo(L[0], L[1]);
  for (let k = 1; k < n; k++) P.lineTo(L[k * 2], L[k * 2 + 1]);
  const e = (n - 1) * 2;
  const ex = p[e] - p[Math.max(0, e - 2)], ey = p[e + 1] - p[Math.max(1, e - 1)];
  const el = Math.hypot(ex, ey) || 1;
  const hwEnd = halfWidth(n - 1);
  P.lineTo(p[e] + (ex / el) * hwEnd * 0.8, p[e + 1] + (ey / el) * hwEnd * 0.8);
  for (let k = n - 1; k >= 0; k--) P.lineTo(Rr[k * 2], Rr[k * 2 + 1]);
  P.closePath();
}

export function drawRivers(ctx, w, { s, Rpx, lens = false }) {
  const R = w.grid?.R ?? (Rpx && s ? Rpx / s : 25);
  Rpx = Rpx ?? R * s;
  const rivers = prepRivers(w);
  const view = visibleRect(ctx);
  ctx.lineJoin = "round";
  ctx.lineCap = "round";

  const mouthPx = (rank) => Math.min(Math.max(0.8, (10 - rank) * 0.24 * Math.sqrt(s / 0.25)), Rpx * 0.3) * RIVER_THIN;
  const visible = (rv, padKm) =>
    !view || !(rv.bbox[2] < view[0] - padKm || rv.bbox[0] > view[2] + padKm || rv.bbox[3] < view[1] - padKm || rv.bbox[1] > view[3] + padKm);

  if (lens) {
    ctx.strokeStyle = tint(parseHex(RIVER_BODY), 0.55);
    for (const rv of rivers) {
      if (!visible(rv, 10)) continue;
      ctx.lineWidth = mouthPx(rv.rank) * 0.8 / s;
      strokePolyline(ctx, rv.pts);
    }
    return;
  }

  const sb = 2 ** (Math.round(Math.log2(Math.max(s, 0.05)) * 4) / 4);
  const RpxB = R * sb;
  const mouthPxB = (rank) => Math.min(Math.max(0.8, (10 - rank) * 0.24 * Math.sqrt(sb / 0.25)), RpxB * 0.3) * RIVER_THIN;
  const key = sb.toFixed(4);
  ctx.fillStyle = RIVER_BODY;
  for (const rv of rivers) {
    const Wm = mouthPxB(rv.rank);
    if (!visible(rv, (Wm * 2) / s)) continue;
    let body = rv._ribbons?.get(key);
    if (!body) {
      const taper = Math.min(1, rv.len / 450);
      const frac = (k) => 1 - taper * (1 - (0.32 + 0.68 * Math.sqrt(rv.len ? rv.cum[k] / rv.len : 1)));
      body = new Path2D();
      ribbon(body, rv.pts, (k) => Math.max(0.35, (Wm * frac(k)) / 2) / sb);
      rv._ribbons ??= new Map();
      if (rv._ribbons.size >= 8) rv._ribbons.delete(rv._ribbons.keys().next().value);
      rv._ribbons.set(key, body);
    }
    ctx.fill(body);
  }
}

function strokePolyline(ctx, p) {
  ctx.beginPath();
  ctx.moveTo(p[0], p[1]);
  for (let k = 2; k < p.length; k += 2) ctx.lineTo(p[k], p[k + 1]);
  ctx.stroke();
}
