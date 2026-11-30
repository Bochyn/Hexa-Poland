export function overlap(a, b) {
  const w = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
  const h = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
  return w > 0 && h > 0 ? w * h : 0;
}

export function pathRects(pts, pad = 40, step = 30) {
  const out = [];
  for (let k = 2; k < pts.length; k += 2) {
    const dx = pts[k] - pts[k - 2], dy = pts[k + 1] - pts[k - 1];
    const n = Math.max(1, Math.ceil(Math.hypot(dx, dy) / step));
    for (let i = 0; i < n; i++) out.push({ x: pts[k - 2] + (dx * i) / n - pad, y: pts[k - 1] + (dy * i) / n - pad, w: 2 * pad, h: 2 * pad });
  }
  return out;
}

export function pickSpot(spots, samples) {
  let best = null;
  for (const spot of spots) {
    let cover = 0;
    for (const obstacles of samples) for (const o of obstacles) cover += overlap(spot, o);
    if (!best || cover < best.cover) best = { spot, cover };
  }
  return best;
}

export function plateRects(recs, ss, pad = 8) {
  return recs
    .filter((r) => r.fill === "rgba(34, 24, 12, 0.92)")
    .map((r) => ({ x: r.x / ss - pad, y: r.y / ss - pad, w: r.w / ss + 2 * pad, h: r.h / ss + 2 * pad }));
}
