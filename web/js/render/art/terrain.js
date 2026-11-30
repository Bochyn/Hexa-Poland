import { spitPaths } from "../../world.js";

function visibleBounds(ctx) {
  const cv = ctx.canvas;
  if (!cv || !(cv.width > 0) || !(cv.height > 0)) return null;
  const m = ctx.getTransform();
  if (!m.is2D || m.b || m.c) return null;
  const inv = m.inverse();
  if (!Number.isFinite(inv.a) || !Number.isFinite(inv.d)) return null;
  const p = inv.transformPoint({ x: 0, y: 0 }), q = inv.transformPoint({ x: cv.width, y: cv.height });
  return { x0: Math.min(p.x, q.x), y0: Math.min(p.y, q.y), x1: Math.max(p.x, q.x), y1: Math.max(p.y, q.y) };
}

const spitCache = new WeakMap();
function spitGeom(w) {
  let G = spitCache.get(w);
  if (G) return G;
  const { grid } = w;
  const apo = grid.W / 2;
  const land = new Path2D(), coast = new Path2D();
  const bounds = [];
  for (const { cell, pts } of spitPaths(w.raw)) {
    const cx = grid.cx(cell), cy = grid.cy(cell);
    const n = pts.length / 2;
    const onEdge = (x, y) => Math.max(Math.abs(x - cx), Math.abs((x - cx) * 0.5 + (y - cy) * 0.8660254), Math.abs((x - cx) * 0.5 - (y - cy) * 0.8660254)) >= apo - 0.08;
    land.moveTo(pts[0], pts[1]);
    for (let k = 1; k < n; k++) land.lineTo(pts[2 * k], pts[2 * k + 1]);
    land.closePath();
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (let k = 0; k < n; k++) {
      const ax = pts[2 * k], ay = pts[2 * k + 1], bx = pts[2 * ((k + 1) % n)], by = pts[2 * ((k + 1) % n) + 1];
      x0 = Math.min(x0, ax); y0 = Math.min(y0, ay); x1 = Math.max(x1, ax); y1 = Math.max(y1, ay);
      if (onEdge(ax, ay) && onEdge(bx, by) && onEdge((ax + bx) / 2, (ay + by) / 2)) continue;
      coast.moveTo(ax, ay);
      coast.lineTo(bx, by);
    }
    bounds.push({ x0, y0, x1, y1 });
  }
  G = { land, coast, bounds };
  spitCache.set(w, G);
  return G;
}

export function drawSpits(ctx, w, { s, color }) {
  if (!spitPaths(w.raw).length) return;
  const G = spitGeom(w);
  const view = visibleBounds(ctx);
  if (view && !G.bounds.some((b) => b.x1 > view.x0 && b.x0 < view.x1 && b.y1 > view.y0 && b.y0 < view.y1)) return;
  const dil = Math.min(0.5, 2 / s);
  ctx.save();
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.fillStyle = ctx.strokeStyle = color;
  ctx.lineWidth = 2 * dil + 0.5 / s;
  ctx.stroke(G.coast);
  ctx.fill(G.land);
  ctx.lineWidth = 0.9 / s;
  ctx.stroke(G.land);
  ctx.restore();
}
