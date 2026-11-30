import { Camera } from "../camera.js";
import { drawStatic, drawOverlay } from "./map.js";
import { drawBanners, stillBanners } from "./banners.js";
import { drawHighlight, drawOverlays } from "./overlays.js";
import { NAVY, WHITE, RED, rgba } from "../palette.js";

export function renderToCanvas(target, cam, w, state, nation, opts = {}) {
  const { banners = true, overlay = true, dpr = 1, fit = "contain" } = opts;
  const ctx = typeof target.getContext === "function" ? target.getContext("2d") : target;
  const canvas = ctx.canvas;
  const cssW = canvas.width / dpr, cssH = canvas.height / dpr;

  const tmp = new Camera(cam.worldW, cam.worldH);
  tmp.resize(cssW, cssH);
  tmp.minScale = 1e-4;
  tmp.maxScale = Infinity;
  tmp.fitScale = cam.fitScale;
  const kx = cssW / Math.max(1, cam.w), ky = cssH / Math.max(1, cam.h);
  const k = fit === "same" ? 1 : fit === "cover" ? Math.max(kx, ky) : Math.min(kx, ky);
  tmp.scale = opts.scale ?? cam.scale * k;
  tmp.x = opts.x ?? cam.x;
  tmp.y = opts.y ?? cam.y;

  const v = tmp.view();
  const vp = { ...v, s: tmp.scale, dpr, cssW, cssH };
  ctx.save();
  const hitsOut = {};
  const app = opts.app ?? null;
  drawStatic(ctx, vp, w, {
    lens: state.lens, showResources: state.showResources, resourceFilter: state.resourceFilter, selectedCity: state.selectedCity, hits: hitsOut,
    layers: opts.staticLayers || [], app, snapshot: true,
  });

  const s = tmp.scale;
  if (overlay) {
    ctx.setTransform(dpr * s, 0, 0, dpr * s, dpr * (cssW / 2 - tmp.x * s), dpr * (cssH / 2 - tmp.y * s));
    drawOverlay(ctx, tmp, w, { ...state, hoverCell: -1 }, 0);
    if (state.highlight) {
      drawHighlight(ctx, tmp, w, state, {
        resourceHits: hitsOut.resources, items: app?.data?.resources?.items, cityById: app?.cityById,
      });
    }
  }
  const overlays = opts.overlays || [];
  if (overlays.length) drawOverlays(ctx, tmp, overlays, app, { dpr, zMax: 100 });
  let hits = [];
  if (banners) {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    hits = drawBanners(ctx, tmp, w, stillBanners(state, cssW), nation?.yields ?? [], nation ?? state.nation);
  }
  if (overlays.length) drawOverlays(ctx, tmp, overlays, app, { dpr, zMin: 100 });
  ctx.restore();
  return { cam: tmp, hits };
}

export function powiatCells(raw, powiatId) {
  const out = [];
  const { county, counties } = raw || {};
  if (!county || !counties) return out;
  const id = String(powiatId);
  for (let i = 0; i < county.length; i++) {
    const c = county[i];
    if (c >= 0 && counties[c]?.powiat === id) out.push(i);
  }
  return out;
}

export function renderCellsFrame(target, w, nation, cells, opts = {}) {
  const ctx = typeof target.getContext === "function" ? target.getContext("2d") : target;
  const W = ctx.canvas.width, H = ctx.canvas.height;
  const g = w.grid;
  const set = new Set(cells);
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const i of cells) {
    const x = g.cx(i), y = g.cy(i);
    x0 = Math.min(x0, x - g.R); x1 = Math.max(x1, x + g.R);
    y0 = Math.min(y0, y - g.R); y1 = Math.max(y1, y + g.R);
  }
  if (!cells.length) { x0 = x1 = w.raw.width / 2; y0 = y1 = w.raw.height / 2; }
  const minSpan = opts.minSpan ?? 120, pad = opts.pad ?? 1.6;
  const vw = Math.max((x1 - x0) * pad, minSpan), vh = Math.max((y1 - y0) * pad, (minSpan * H) / W);
  const s = Math.min(W / vw, H / vh);
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;

  const cam = new Camera(w.raw.width, w.raw.height);
  cam.resize(W, H);
  const state = { ...(opts.state || {}), lens: null, showResources: false, resourceFilter: null, selectedCity: null, selectedState: null, selectedCell: null, highlight: null, hoverCell: -1 };
  const res = renderToCanvas(ctx, cam, w, state, nation, { banners: false, overlay: false, dpr: 1, scale: s, x: cx, y: cy, app: opts.app });

  ctx.save();
  ctx.setTransform(s, 0, 0, s, W / 2 - cx * s, H / 2 - cy * s);
  const corner = (i, k) => [g.cx(i) + g.corners[k][0], g.cy(i) + g.corners[k][1]];
  ctx.beginPath();
  for (const i of cells) {
    for (let k = 0; k < 6; k++) { const [px, py] = corner(i, k); ctx[k ? "lineTo" : "moveTo"](px, py); }
    ctx.closePath();
  }
  ctx.fillStyle = rgba(WHITE, 0.16);
  ctx.fill();
  const county = w.raw.county;
  const edges = (pick) => {
    ctx.beginPath();
    for (const i of cells) {
      for (let d = 0; d < 6; d++) {
        const j = g.neighbour(i, d);
        if (!pick(i, j)) continue;
        const [ax, ay] = corner(i, d), [bx, by] = corner(i, (d + 1) % 6);
        ctx.moveTo(ax, ay); ctx.lineTo(bx, by);
      }
    }
  };
  ctx.lineJoin = ctx.lineCap = "round";
  edges((i, j) => j >= 0 && set.has(j) && j > i && county[j] !== county[i]);
  ctx.strokeStyle = rgba(WHITE, 0.5);
  ctx.lineWidth = 1.2 / s;
  ctx.stroke();
  edges((i, j) => j < 0 || !set.has(j));
  ctx.strokeStyle = rgba(WHITE, 0.9);
  ctx.lineWidth = 7.5 / s;
  ctx.stroke();
  ctx.strokeStyle = RED;
  ctx.lineWidth = 4 / s;
  ctx.stroke();
  const mk = opts.marker;
  if (mk && mk.cell != null && mk.cell >= 0) {
    const mx = g.cx(mk.cell), my = g.cy(mk.cell);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    const px = W / 2 + (mx - cx) * s, py = H / 2 + (my - cy) * s;
    ctx.beginPath(); ctx.arc(px, py, 11, 0, Math.PI * 2); ctx.fillStyle = NAVY; ctx.fill();
    ctx.beginPath(); ctx.arc(px, py, 8.5, 0, Math.PI * 2); ctx.fillStyle = WHITE; ctx.fill();
    ctx.beginPath(); ctx.arc(px, py, 4.2, 0, Math.PI * 2); ctx.fillStyle = RED; ctx.fill();
  }
  ctx.restore();
  return { cam: res.cam, scale: s, x: cx, y: cy };
}
