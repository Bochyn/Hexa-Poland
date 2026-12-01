import { css, smoothstep } from "../color.js";
import { MAP, NAVY, RESOURCE, SELECT, WHITE, rgba } from "../palette.js";
import { lang } from "../i18n.js";
import { selectionProgress } from "./fade.js";
import { LABEL_FONT, LABEL_SPACING, stateIndex, stateOutline, pickRegionLabels, REGION_SPACING, REGION_STYLE } from "../world.js";
import { bannerOrder, bannerCut } from "./banners.js";
import { bannerBoxes } from "./roads.js";
import { drawIcon, hasIcon, resourceClass } from "../icons.js";
import { drawSpits } from "./art/terrain.js";
import { drawCityTile, cityTileVisible, cityIsDot, metroSpill } from "./art/city.js";
import { drawRivers, shoreRegions } from "./art/water.js";
import { lodFor } from "./art/lod.js";
import { hexCellsPathData } from "../hex.js";
import { drawNeighbourLand, drawNeighbourLabels } from "./neighbours.js";

export const OCEAN_BG = MAP.sea;
export { cityIsDot } from "./art/city.js";

export const Z = Object.freeze({
  WATER: 10, LAND: 20, GRID: 30, GLYPHS: 40, RIVERS_BORDERS: 50, CITIES: 60, FOG: 70, RESOURCES: 80, LABELS: 90,
});

export function layerActive(l, Rpx) {
  if (!l || typeof l.draw !== "function") return false;
  if (l.minRpx != null && Rpx < l.minRpx) return false;
  if (l.maxRpx != null && Rpx >= l.maxRpx) return false;
  try {
    return typeof l.visible !== "function" || l.visible() !== false;
  } catch (err) {
    layerError(l, "visible", err);
    return false;
  }
}

const failedLayers = new WeakSet();
export function layerError(l, what, err) {
  if (failedLayers.has(l)) return;
  failedLayers.add(l);
  console.error(`static layer "${l?.id}" ${what}() failed; it is skipped while it keeps failing`, err);
}

function layerOpts(ctx, vp, w, opts, extra) {
  const { s, dpr } = vp;
  const Rpx = w.grid.R * s;
  return {
    Rpx, s, dpr, lod: lodFor(Rpx),
    lens: opts.lens || null, selectedCity: opts.selectedCity || null, showResources: !!opts.showResources,
    snapshot: !!opts.snapshot, app: opts.app || null,
    world: () => ctx.setTransform(dpr * s, 0, 0, dpr * s, -vp.x0 * dpr * s, -vp.y0 * dpr * s),
    screen: () => ctx.setTransform(dpr, 0, 0, dpr, 0, 0),
    toScreen: (x, y) => [(x - vp.x0) * s, (y - vp.y0) * s],
    ...extra,
  };
}

export function drawStatic(ctx, vp, w, opts) {
  const { grid } = w;
  const { s, dpr } = vp;
  const R = grid.R;
  const Rpx = R * s;
  const lod = lodFor(Rpx);
  const W = w.raw.width, H = w.raw.height;
  const lens = !!opts.lens;
  const { r0, r1, c0, c1 } = grid.range(vp.x0, vp.y0, vp.x1, vp.y1);
  const worldT = (c = ctx) => c.setTransform(dpr * s, 0, 0, dpr * s, -vp.x0 * dpr * s, -vp.y0 * dpr * s);

  const T = opts.timings;
  let tMark = T ? performance.now() : 0;
  const lap = (name) => {
    if (!T) return;
    const t = performance.now();
    T[name] = (T[name] || 0) + t - tMark;
    tMark = t;
  };
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.fillStyle = OCEAN_BG;
  ctx.fillRect(0, 0, ctx.canvas.width, ctx.canvas.height);
  worldT();

  const cells = [];
  for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) cells.push(r * grid.cols + c);

  const layers = (opts.layers || []).filter((l) => layerActive(l, Rpx)).sort((a, b) => (a.z ?? 0) - (b.z ?? 0));
  let nextLayer = 0;
  let lo = null;
  const upTo = (z) => {
    while (nextLayer < layers.length && (layers[nextLayer].z ?? 0) < z) {
      const l = layers[nextLayer++];
      lo ??= layerOpts(ctx, vp, w, opts, { cells, range: { r0, r1, c0, c1 } });
      ctx.save();
      lo.world();
      try {
        l.draw(ctx, vp, w, lo);
      } catch (err) {
        layerError(l, "draw", err);
      }
      ctx.restore();
      lap(`layer:${l.id}`);
    }
    worldT();
  };
  upTo(Z.WATER);

  const grow = (R + 0.7 / s) / R;
  const K = grid.corners.map(([x, y]) => [x * grow, y * grow]);
  const tile = (c, i) => {
    const x = grid.cx(i), y = grid.cy(i);
    c.beginPath();
    c.moveTo(x + K[0][0], y + K[0][1]);
    for (let k = 1; k < 6; k++) c.lineTo(x + K[k][0], y + K[k][1]);
    c.fillStyle = w.colors[i];
    c.fill();
  };

  const lakeCells = drawNeighbourLand(ctx, w, s, vp);
  for (const i of lakeCells) {
    const c = i % grid.cols, r = (i - c) / grid.cols;
    if (r >= r0 && r <= r1 && c >= c0 && c <= c1) tile(ctx, i);
  }
  lap("water");

  const P = landPaths(w);
  const blurOut = Math.min(34, Math.max(5, Rpx * 0.9));
  shadow(ctx, P.land, blurOut, MAP.aoOut, vp, w, dpr, s, false);
  lap("shadow");

  upTo(Z.LAND);
  if (w.extrasLoad && opts.app && !w.extrasHooked) {
    w.extrasHooked = true;
    w.extrasLoad.then((ok) => ok && opts.app.invalidate?.());
  }
  if (!w.reliefImage && opts.app && !w.reliefHooked) {
    w.reliefHooked = true;
    w.reliefLoad?.then((img) => img && opts.app.invalidate?.());
  }
  const side = P.side;
  for (const i of cells) if (side[i] === LAND_INSIDE) tile(ctx, i);
  ctx.save();
  ctx.clip(shoreRegions(w).land, "evenodd");
  for (const i of cells) if (side[i] === LAND_RIM) tile(ctx, i);
  ctx.clip(P.land);
  lap("land");
  drawRelief(ctx, w, lens, vp);
  lap("relief");
  if (!lens) {
    for (const [path, a, k] of [[P.forest, MAP.aoIn, 0.55], [P.built, MAP.aoIn * 1.1, 0.5], [P.mountain, MAP.aoIn * 0.8, 0.9]]) {
      shadow(ctx, path, Math.min(24, Math.max(3, Rpx * k)), Math.min(1, a * 1.5), vp, w, dpr, s, true);
    }
  }
  ctx.restore();
  lap("occlusion");
  if (w.dim) drawBandEdge(ctx, w, r0, r1, c0, c1, s);

  upTo(Z.GRID);
  ctx.fillStyle = MAP.lake;
  const lp = lakesPath(w);
  if (lp) ctx.fill(lp);
  else {
    for (const lk of w.raw.lakes || []) {
      const p = lk.pts;
      if (!p || p.length < 6) continue;
      ctx.beginPath();
      ctx.moveTo(p[0], p[1]);
      for (let k = 2; k < p.length; k += 2) ctx.lineTo(p[k], p[k + 1]);
      ctx.closePath();
      ctx.fill();
    }
  }

  lap("lakes");
  upTo(Z.RIVERS_BORDERS);
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, 0, W, H);
  ctx.clip();
  drawRivers(ctx, w, { s, Rpx, lens });
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  const powiats = opts.borders === "powiat" && w.powiatEdges?.length;
  if (powiats) strokePowiatEdges(ctx, w.powiatEdges, vp, s);
  const sbp = stateBorderPath(w);
  ctx.strokeStyle = stateBorderStyle(powiats, !!sbp);
  if (sbp) {
    ctx.lineWidth = (powiats ? 1.6 : 1) / s;
    ctx.stroke(sbp);
  } else {
    for (const [, list] of w.borderEdges) strokeEdges(ctx, list, [true, false, false], 0, (powiats ? 1.6 : 1) / s);
  }
  drawSpits(ctx, w, { s, color: MAP.landLight });
  const nationW = Math.max(1.2, Math.min(2.2, Rpx * 0.06)) / s;
  for (const [style, shift] of [[WHITE, -nationW / 2], [MAP.nationRed, nationW / 2]]) {
    ctx.strokeStyle = style;
    for (const [, list] of w.borderEdges) strokeEdges(ctx, list, [false, false, true], shift, nationW);
  }
  ctx.restore();
  lap("rivers+borders");

  upTo(Z.CITIES);
  drawCityTiles(ctx, w, Rpx, s, lod, opts.selectedCity || null, vp);
  lap("cities");
  upTo(Z.FOG);

  upTo(Z.RESOURCES);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const placed = opts.showResources && w.resources ? drawResources(ctx, vp, w, r0, r1, c0, c1, Rpx, opts.resourceFilter) : [];
  if (opts.hits) opts.hits.resources = placed;
  lap("resources");
  upTo(Z.LABELS);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  if (opts.labels !== false) {
    const taken = drawStateLabels(ctx, vp, w, Rpx);
    lap("labels");
    drawRegionLabels(ctx, vp, w, Rpx, taken, opts);
    lap("regions");
    drawNeighbourNames(ctx, vp, w, Rpx, taken, opts);
    lap("neighbours");
  }
  upTo(Infinity);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

const pool = [];
function scratch(k, width, height) {
  const c = (pool[k] ??= document.createElement("canvas"));
  if (c.width !== width || c.height !== height) { c.width = width; c.height = height; }
  const g = c.getContext("2d");
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.globalCompositeOperation = "source-over";
  g.globalAlpha = 1;
  g.filter = "none";
  g.imageSmoothingEnabled = true;
  g.clearRect(0, 0, c.width, c.height);
  return c;
}

export const LAND_INSIDE = 1;
export const LAND_RIM = 2;

export function landSides(w) {
  const { grid } = w, owner = w.raw.owner;
  const land = (i) => i >= 0 && !w.water[i] && owner[i] >= 0;
  const side = new Uint8Array(grid.size);
  for (let i = 0; i < grid.size; i++) {
    if (!land(i)) continue;
    side[i] = LAND_INSIDE;
    for (let d = 0; d < 6; d++) {
      if (!land(grid.neighbour(i, d))) { side[i] = LAND_RIM; break; }
    }
  }
  return side;
}

function landPaths(w) {
  if (w._landPaths) return w._landPaths;
  const { grid } = w;
  const side = landSides(w);
  const cells = { land: [], forest: [], built: [], mountain: [] };
  for (let i = 0; i < grid.size; i++) {
    if (!side[i]) continue;
    cells.land.push(i);
    const cv = w.cover[i];
    if (cv >= 1 && cv <= 3) cells.forest.push(i);
    if (cv === 9 || w.cityByCell.has(i)) cells.built.push(i);
    if (w.relief[i] >= 2) cells.mountain.push(i);
  }
  const P = { side };
  for (const [k, list] of Object.entries(cells)) P[k] = new Path2D(hexCellsPathData(grid, list, 1.03));
  return (w._landPaths = P);
}

const BLUR = typeof CanvasRenderingContext2D !== "undefined" && "filter" in CanvasRenderingContext2D.prototype;

function shadow(ctx, path, px, a, vp, w, dpr, s, halo) {
  if (!BLUR || !a) return;
  const cw = ctx.canvas.width, ch = ctx.canvas.height;
  const f = px >= 12 ? 0.25 : 0.5;
  const low = scratch(f < 0.5 ? 1 : 2, Math.ceil(cw * f), Math.ceil(ch * f)), lg = low.getContext("2d");
  lg.filter = `blur(${(px * dpr * f).toFixed(1)}px)`;
  lg.setTransform(f * dpr * s, 0, 0, f * dpr * s, -vp.x0 * f * dpr * s, -vp.y0 * f * dpr * s);
  lg.fillStyle = "#000";
  lg.fill(path);
  ctx.save();
  if (halo) {
    const S = scratch(0, cw, ch), sg = S.getContext("2d");
    sg.drawImage(low, 0, 0, low.width, low.height, 0, 0, cw, ch);
    sg.globalCompositeOperation = "destination-out";
    sg.setTransform(dpr * s, 0, 0, dpr * s, -vp.x0 * dpr * s, -vp.y0 * dpr * s);
    sg.fill(path);
    ctx.globalCompositeOperation = "multiply";
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = a;
    ctx.drawImage(S, 0, 0);
  } else {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = a;
    ctx.drawImage(low, 0, 0, low.width, low.height, 0, 0, cw, ch);
  }
  ctx.restore();
}

export function stateBorderStyle(powiats, singlePass = true) {
  const perSide = powiats ? 0.55 : 0.2;
  return rgba(NAVY, singlePass ? +(1 - (1 - perSide) ** 2).toFixed(4) : perSide);
}

export function indexResourceHits(grid, resHits) {
  const resByCell = new Map();
  const resourceMap = new Map();
  const loose = [];
  let maxR = 0, maxOffsetKm = 0;
  for (let idx = 0; idx < resHits.length; idx++) {
    const p = resHits[idx];
    resourceMap.set(p.item, p);
    if (p.r > maxR) maxR = p.r;
    const cell = p.item?.cell;
    if (cell != null && cell >= 0) {
      const off = Math.hypot(p.x - grid.cx(cell), p.y - grid.cy(cell));
      if (off > maxOffsetKm) maxOffsetKm = off;
      let list = resByCell.get(cell);
      if (!list) resByCell.set(cell, (list = []));
      list.push({ p, idx });
    } else {
      loose.push({ p, idx });
    }
  }
  return { resources: resHits, resourceMap, resByCell, loose, maxR, maxOffsetKm };
}

export function findResourceHit(grid, hits, cam, cacheScale, mx, my, reach = 0) {
  if (!hits?.resources?.length) return null;
  const k = cam.scale / cacheScale;
  let best = null, bestIdx = Infinity, bestD = Infinity;
  const test = (list) => {
    if (!list) return;
    for (const { p, idx } of list) {
      if (!reach && idx >= bestIdx) continue;
      const [sx, sy] = cam.toScreen(p.x, p.y);
      const r = Math.max(p.r * k + 1, reach), d = Math.hypot(mx - sx, my - sy);
      if (d > r || (reach && d >= bestD)) continue;
      best = p.item; bestIdx = idx; bestD = d;
    }
  };
  if (hits.resByCell) {
    const [wx, wy] = cam.toWorld(mx, my);
    const reachKm = Math.max(hits.maxR * k + 1, reach) / cam.scale + hits.maxOffsetKm;
    const { r0, r1, c0, c1 } = grid.range(wx - reachKm, wy - reachKm, wx + reachKm, wy + reachKm);
    for (let r = r0; r <= r1; r++) {
      const base = r * grid.cols;
      for (let c = c0; c <= c1; c++) test(hits.resByCell.get(base + c));
    }
    test(hits.loose);
    return best;
  }
  for (const p of hits.resources) {
    const [sx, sy] = cam.toScreen(p.x, p.y);
    const r = p.r * k + 1;
    if ((mx - sx) ** 2 + (my - sy) ** 2 <= r * r) return p.item;
  }
  return null;
}

function lakesPath(w) {
  if (typeof Path2D !== "function") return null;
  if (w._lakesPath) return w._lakesPath;
  const path = new Path2D();
  for (const lk of w.raw.lakes || []) {
    const p = lk.pts;
    if (!p || p.length < 6) continue;
    path.moveTo(p[0], p[1]);
    for (let k = 2; k < p.length; k += 2) path.lineTo(p[k], p[k + 1]);
    path.closePath();
  }
  return (w._lakesPath = path);
}

function stateBorderPath(w) {
  if (typeof Path2D !== "function") return null;
  if (w._stateBorderPath) return w._stateBorderPath;
  const path = new Path2D();
  const seen = new Set();
  for (const [, list] of w.borderEdges) {
    for (let k = 0; k < list.length; k += 7) {
      if (list[k] !== 0) continue;
      const x0 = list[k + 1], y0 = list[k + 2], x1 = list[k + 3], y1 = list[k + 4];
      const a = `${Math.round(x0 * 10)},${Math.round(y0 * 10)}`, b = `${Math.round(x1 * 10)},${Math.round(y1 * 10)}`;
      const key = a < b ? `${a}|${b}` : `${b}|${a}`;
      if (seen.has(key)) continue;
      seen.add(key);
      path.moveTo(x0, y0);
      path.lineTo(x1, y1);
    }
  }
  return (w._stateBorderPath = path);
}

function drawCityTiles(ctx, w, Rpx, s, lod, selectedCity, vp) {
  const { grid } = w;
  const R = grid.R;
  const m = 3 * R;
  for (const [cell, city] of w.cityByCell) {
    if (!cityTileVisible(city, Rpx)) continue;
    if (vp) {
      const x = grid.cx(cell), y = grid.cy(cell);
      if (x < vp.x0 - m || x > vp.x1 + m || y < vp.y0 - m || y > vp.y1 + m) continue;
    }
    const stateColor = w.stateColor[w.raw.owner[cell]] || [200, 200, 200];
    drawCityTile(ctx, city, grid.cx(cell), grid.cy(cell), R, { Rpx, s, lod, stateColor, seed: cell, selected: city === selectedCity });
  }
  for (const [cell, spill] of metroSpill(w)) {
    if (cityIsDot(spill, Rpx) || !cityTileVisible(spill.of, Rpx) || cityIsDot(spill.of, Rpx)) continue;
    const x = grid.cx(cell), y = grid.cy(cell);
    if (vp && (x < vp.x0 - m || x > vp.x1 + m || y < vp.y0 - m || y > vp.y1 + m)) continue;
    const stateColor = w.stateColor[w.raw.owner[cell]] || [200, 200, 200];
    drawCityTile(ctx, spill, x, y, R, { Rpx, s, lod, stateColor, seed: cell });
  }
}

export function warmSprites(ctx, vp, w, opts = {}) {
  const { grid } = w;
  const { s, dpr } = vp;
  const Rpx = grid.R * s;
  const lod = lodFor(Rpx);
  ctx.setTransform(dpr * s, 0, 0, dpr * s, -vp.x0 * dpr * s, -vp.y0 * dpr * s);
  drawCityTiles(ctx, w, Rpx, s, lod, opts.selectedCity || null, vp);
  const layers = (opts.layers || []).filter((l) => typeof l.warm === "function" && layerActive(l, Rpx));
  if (layers.length) {
    const { r0, r1, c0, c1 } = grid.range(vp.x0, vp.y0, vp.x1, vp.y1);
    const cells = [];
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) cells.push(r * grid.cols + c);
    const lo = layerOpts(ctx, vp, w, opts, { cells, range: { r0, r1, c0, c1 } });
    for (const l of layers) {
      ctx.save();
      lo.world();
      try {
        l.warm(ctx, vp, w, lo);
      } catch (err) {
        layerError(l, "warm", err);
      }
      ctx.restore();
    }
  }
  ctx.setTransform(1, 0, 0, 1, 0, 0);
}

const RELIEF_ALPHA_LENS = 0.7;

function reliefShade(w) {
  const img = w.reliefImage;
  if (!img) return null;
  if (w._reliefShade) return w._reliefShade;
  const c = document.createElement("canvas");
  c.width = img.width;
  c.height = img.height;
  const g = c.getContext("2d");
  g.drawImage(img, 0, 0);
  const d = g.getImageData(0, 0, c.width, c.height), p = d.data;
  for (let k = 0; k < p.length; k += 4) {
    const dark = Math.min(1, Math.max(0, (128 - p[k]) / 128) * 2.6);
    p[k] = p[k + 1] = p[k + 2] = 255 * (1 - MAP.reliefK * dark);
  }
  g.putImageData(d, 0, 0);
  return (w._reliefShade = c);
}

function drawRelief(ctx, w, lens, vp = null) {
  const shade = reliefShade(w), m = w.raw.relief_image;
  if (!shade || !m) return;
  const k = m.km_per_px, rx0 = m.x0 || 0, ry0 = m.y0 || 0;
  const rw = shade.width * k, rh = shade.height * k;
  ctx.save();
  ctx.globalCompositeOperation = "multiply";
  ctx.globalAlpha = lens ? RELIEF_ALPHA_LENS : 1;
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  if (vp) {
    const x0 = Math.max(rx0, vp.x0), y0 = Math.max(ry0, vp.y0);
    const x1 = Math.min(rx0 + rw, vp.x1), y1 = Math.min(ry0 + rh, vp.y1);
    if (x1 > x0 && y1 > y0) {
      const sx = Math.max(0, Math.floor((x0 - rx0) / k));
      const sy = Math.max(0, Math.floor((y0 - ry0) / k));
      const ex = Math.min(shade.width, Math.ceil((x1 - rx0) / k));
      const ey = Math.min(shade.height, Math.ceil((y1 - ry0) / k));
      ctx.drawImage(shade, sx, sy, ex - sx, ey - sy, rx0 + sx * k, ry0 + sy * k, (ex - sx) * k, (ey - sy) * k);
    }
  } else {
    ctx.drawImage(shade, rx0, ry0, rw, rh);
  }
  ctx.restore();
}

function strokeEdges(ctx, list, kinds, shift, width) {
  ctx.beginPath();
  for (let k = 0; k < list.length; k += 7) {
    if (!kinds[list[k]]) continue;
    const dx = list[k + 5] * shift, dy = list[k + 6] * shift;
    ctx.moveTo(list[k + 1] + dx, list[k + 2] + dy);
    ctx.lineTo(list[k + 3] + dx, list[k + 4] + dy);
  }
  ctx.lineWidth = width;
  ctx.stroke();
}

function strokePowiatEdges(ctx, edges, vp, s) {
  const pad = 2;
  ctx.beginPath();
  for (let k = 0; k < edges.length; k += 4) {
    const x0 = edges[k], y0 = edges[k + 1], x1 = edges[k + 2], y1 = edges[k + 3];
    if (Math.max(x0, x1) < vp.x0 - pad || Math.min(x0, x1) > vp.x1 + pad || Math.max(y0, y1) < vp.y0 - pad || Math.min(y0, y1) > vp.y1 + pad) continue;
    ctx.moveTo(x0, y0);
    ctx.lineTo(x1, y1);
  }
  ctx.strokeStyle = rgba(NAVY, 0.38);
  ctx.lineWidth = 0.8 / s;
  ctx.stroke();
}

export function hexPath(ctx, grid, i, f = 1) {
  const x = grid.cx(i), y = grid.cy(i);
  ctx.beginPath();
  ctx.moveTo(x + grid.corners[0][0] * f, y + grid.corners[0][1] * f);
  for (let k = 1; k < 6; k++) ctx.lineTo(x + grid.corners[k][0] * f, y + grid.corners[k][1] * f);
  ctx.closePath();
}

export const RESOURCE_MIN_RPX = 11;
const RESOURCE_OVERVIEW_MIN_RPX = 2.5;
const RESOURCE_OVERVIEW_PER_STATE = 2;
const RES_SLOTS = {
  free: [[[0, 0.08]], [[-0.36, 0.12], [0.36, 0.12]], [[-0.4, 0.22], [0.4, 0.22], [0, -0.34]]],
  city: [[[0.46, 0.4]], [[0.46, 0.4], [-0.46, 0.4]], [[0.46, 0.4], [-0.46, 0.4], [0, 0.66]]],
};

export function resourceIconSize(Rpx, norm = 0) {
  if (Rpx < RESOURCE_MIN_RPX) return 11 + 3 * smoothstep(RESOURCE_OVERVIEW_MIN_RPX, RESOURCE_MIN_RPX, Rpx) + 3 * smoothstep(0.6, 1, norm);
  const base = Math.max(16, Math.min(24, 16 + (Rpx - RESOURCE_MIN_RPX) * 0.2));
  return base + 5 * smoothstep(0.45, 1, norm);
}

function overviewItems(w, filter = null, sig = "") {
  const res = w.resources;
  if (res.overview && res.overviewSig === sig) return res.overview;
  const owner = w.raw.owner;
  const cand = new Map();
  for (const [i, list] of res.byCell) {
    const st = owner[i];
    if (st == null || st < 0) continue;
    if (!cand.has(st)) cand.set(st, new Map());
    const m = cand.get(st);
    for (const it of list) {
      if (filter && !filter(it)) continue;
      const cur = m.get(it.type);
      if (!cur || (res.norm.get(it) ?? 0) > (res.norm.get(cur) ?? 0)) m.set(it.type, it);
    }
  }
  const used = new Map();
  const out = new Map();
  const states = [...cand.keys()].sort((a, b) => a - b);
  for (let round = 0; round < RESOURCE_OVERVIEW_PER_STATE; round++) {
    for (const st of states) {
      const m = cand.get(st);
      let best = null, bestScore = 0.02;
      for (const it of m.values()) {
        if (out.has(it.cell)) continue;
        const score = (res.norm.get(it) ?? 0) * 0.8 ** (used.get(it.type) ?? 0);
        if (score > bestScore) { best = it; bestScore = score; }
      }
      if (!best) continue;
      out.set(best.cell, best);
      m.delete(best.type);
      used.set(best.type, (used.get(best.type) ?? 0) + 1);
    }
  }
  res.overview = out;
  res.overviewSig = sig;
  return out;
}

export function resourcePredicate(f) {
  if (!f || (!f.types && !(f.minValue > 0))) return null;
  return (it) => (!f.types || f.types.has(it.type)) && (!(f.minValue > 0) || (Number.isFinite(it.value) && it.value >= f.minValue));
}
export function resourceFilterSig(f) {
  if (!f) return "";
  return `${f.types ? [...f.types].sort().join(",") : "*"}|${f.minValue ?? ""}`;
}

function drawResources(ctx, vp, w, r0, r1, c0, c1, Rpx, filterSpec = null) {
  if (Rpx < RESOURCE_OVERVIEW_MIN_RPX) return [];
  const filter = resourcePredicate(filterSpec);
  const overview = Rpx < RESOURCE_MIN_RPX ? overviewItems(w, filter, resourceFilterSig(filterSpec)) : null;
  const { grid } = w;
  const R = grid.R;
  const { typeById, byCell, norm } = w.resources;
  const perCell = overview ? 1 : Rpx < 26 ? 1 : Rpx < 42 ? 2 : 3;
  const badges = !overview && Rpx >= 24;
  const toS = (x, y) => [(x - vp.x0) * vp.s, (y - vp.y0) * vp.s];

  const cells = [];
  for (let r = r0; r <= r1; r++) {
    for (let c = c0; c <= c1; c++) {
      const i = r * grid.cols + c;
      if (overview) {
        const it = overview.get(i);
        if (it) cells.push([i, [it]]);
        continue;
      }
      let list = byCell.get(i);
      if (list && filter) list = list.filter(filter);
      if (list && list.length) cells.push([i, list]);
    }
  }
  const prio = overview ? (it) => -(norm?.get(it) ?? 0) : (it) => typeById.get(it.type).cat * 2 - (norm?.get(it) ?? 0);
  cells.sort((a, b) => prio(a[1][0]) - prio(b[1][0]));

  const placed = [];
  const gap = overview ? 1.6 ** 2 : (1.3 - 0.45 * smoothstep(13, 30, Rpx)) ** 2;
  const free = (x, y, r) => placed.every(([px, py, pr]) => (px - x) ** 2 + (py - y) ** 2 > (pr + r) ** 2 * gap);
  const draws = [], extras = [];
  for (const [i, list] of cells) {
    const n = Math.min(perCell, list.length);
    const slots = overview ? [[0, 0]] : RES_SLOTS[w.cityByCell.has(i) ? "city" : "free"][n - 1];
    let shown = 0, last = null;
    for (let k = 0; k < n; k++) {
      const it = list[k];
      const size = resourceIconSize(Rpx, norm?.get(it) ?? 0);
      const [sx, sy] = toS(grid.cx(i) + slots[k][0] * R, grid.cy(i) + slots[k][1] * R);
      if (!free(sx, sy, size / 2)) continue;
      placed.push([sx, sy, size / 2]);
      draws.push({ it, sx, sy, size, dim: w.dim && w.dim[i] });
      shown++;
      last = [sx, sy, size];
    }
    if (badges && last && list.length > shown) extras.push([last, list.length - shown]);
  }

  for (let k = draws.length - 1; k >= 0; k--) {
    const { it, sx, sy, size, dim } = draws[k];
    const t = typeById.get(it.type);
    if (dim) ctx.globalAlpha = 0.45;
    const id = t.icon || `r-${t.id}`;
    const cls = RESOURCE[resourceClass(t)] || RESOURCE.bonus;
    if (!hasIcon(id) || !drawIcon(ctx, id, sx, sy, size, { shape: "octagon", bg: rgba(cls.face, 1), ring: rgba(cls.rim, 1) })) {
      ctx.beginPath();
      ctx.arc(sx, sy, size / 2, 0, Math.PI * 2);
      ctx.fillStyle = css(t.rgb);
      ctx.fill();
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = MAP.pillRim;
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  ctx.font = "700 9px -apple-system, system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  for (const [[sx, sy, size], n] of extras) {
    const text = `+${n}`;
    const bw = Math.max(14, ctx.measureText(text).width + 7), bh = 12;
    const bx = sx + size * 0.32, by = sy - size * 0.5 - 1;
    pill(ctx, bx, by, bw, bh);
    ctx.fillStyle = MAP.pill;
    ctx.fill();
    ctx.lineWidth = 1;
    ctx.strokeStyle = MAP.pillRim;
    ctx.stroke();
    ctx.fillStyle = MAP.pillText;
    ctx.fillText(text, bx + bw / 2, by + bh / 2 + 0.5);
  }
  return draws.map((d) => ({ item: d.it, x: vp.x0 + d.sx / vp.s, y: vp.y0 + d.sy / vp.s, r: d.size / 2 }));
}

function pill(ctx, x, y, w, h) {
  const r = h / 2;
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.arc(x + w - r, y + r, r, -Math.PI / 2, Math.PI / 2);
  ctx.lineTo(x + r, y + h);
  ctx.arc(x + r, y + r, r, Math.PI / 2, (3 * Math.PI) / 2);
  ctx.closePath();
}

function drawBandEdge(ctx, w, r0, r1, c0, c1, s) {
  const { grid, dim } = w;
  const owner = w.raw.owner;
  ctx.beginPath();
  for (let r = r0; r <= r1; r++) {
    for (let c = c0; c <= c1; c++) {
      const i = r * grid.cols + c;
      if (owner[i] < 0 || dim[i]) continue;
      const x = grid.cx(i), y = grid.cy(i);
      for (let d = 0; d < 6; d++) {
        const j = grid.neighbour(i, d);
        if (j < 0 || owner[j] < 0 || !dim[j]) continue;
        const [ax, ay] = grid.corners[d], [bx, by] = grid.corners[(d + 1) % 6];
        ctx.moveTo(x + ax, y + ay);
        ctx.lineTo(x + bx, y + by);
      }
    }
  }
  ctx.lineCap = "round";
  ctx.strokeStyle = rgba(MAP.bandEdge, 0.55);
  ctx.lineWidth = 3 / s;
  ctx.stroke();
  ctx.strokeStyle = MAP.bandEdgeHalo;
  ctx.lineWidth = 1.3 / s;
  ctx.stroke();
}

export function stateLabelAlpha(lbl, Rpx, s) {
  const px = lbl.size * s;
  return smoothstep(8, 13, px) * (1 - smoothstep(13, 22, Rpx));
}

function stateCells(w) {
  if (!w._stateCells) {
    const n = new Int32Array(w.raw.states.length);
    for (const o of w.raw.owner) if (o >= 0) n[o]++;
    w._stateCells = n;
  }
  return w._stateCells;
}

function drawStateLabels(ctx, vp, w, Rpx) {
  const { s } = vp;
  const spaced = "letterSpacing" in ctx;
  const cells = stateCells(w);
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.lineJoin = "round";
  const order = [...w.stateLabels].sort((a, b) => b.size - a.size);
  const placed = [];
  const visible = [];
  for (const lbl of order) {
    let a = stateLabelAlpha(lbl, Rpx, s);
    if (a < 0.02) continue;
    let px = Math.min(lbl.size * s, 110);
    const abbr = lbl.text.length <= 3;
    if (abbr) {
      const extent = Math.sqrt(cells[lbl.state] || 1) * Rpx * 1.6;
      px = Math.min(px, 15, extent * 0.42);
      if (px < 9) continue;
      a = Math.min(a, smoothstep(9, 11, px));
    }
    const sx = (lbl.x - vp.x0) * s, sy = (lbl.y - vp.y0) * s;
    if (sx < -600 || sy < -200 || sx > vp.cssW + 600 || sy > vp.cssH + 200) continue;
    const tw = px * (lbl.text.length * 0.78 + LABEL_SPACING * (lbl.text.length - 1)), th = px * 0.8;
    const c = Math.abs(Math.cos(lbl.angle)), sn = Math.abs(Math.sin(lbl.angle));
    const bw = (tw * c + th * sn) / 2, bh = (tw * sn + th * c) / 2;
    const box = [sx - bw, sy - bh, sx + bw, sy + bh];
    if (placed.some((p) => box[0] < p[2] && p[0] < box[2] && box[1] < p[3] && p[1] < box[3])) continue;
    placed.push(box);
    if (a >= 0.3) visible.push(box);
    ctx.save();
    ctx.translate(sx, sy);
    ctx.rotate(lbl.angle);
    ctx.font = `${abbr ? "bold " : ""}${px.toFixed(1)}px ${LABEL_FONT}`;
    ctx.globalAlpha = a;
    ctx.lineWidth = Math.max(2, px * 0.05);
    ctx.strokeStyle = MAP.halo;
    ctx.fillStyle = MAP.label;
    const gap = px * (abbr ? 0.12 : LABEL_SPACING);
    if (spaced) {
      ctx.letterSpacing = `${gap.toFixed(1)}px`;
      ctx.strokeText(lbl.text, gap / 2, 0);
      ctx.fillText(lbl.text, gap / 2, 0);
      ctx.letterSpacing = "0px";
    } else {
      const widths = [...lbl.text].map((ch) => ctx.measureText(ch).width);
      let x = -(widths.reduce((p, q) => p + q, 0) + gap * (widths.length - 1)) / 2;
      ctx.textAlign = "left";
      [...lbl.text].forEach((ch, k) => {
        ctx.strokeText(ch, x, 0);
        ctx.fillText(ch, x, 0);
        x += widths[k] + gap;
      });
      ctx.textAlign = "center";
    }
    ctx.restore();
  }
  return visible;
}

function plateBoxes(ctx, vp, w, Rpx, opts) {
  if (vp._plateBoxes) return vp._plateBoxes;
  const live = opts.app ? (vp._bannerBoxes ??= bannerBoxes(ctx, vp, w, opts.app, opts.selectedCity || null, !!opts.snapshot)) : [];
  const real = live.map((r) => [r[0] - 8, r[1] - 4, r[2] + 8, r[3] + 4]);
  return (vp._plateBoxes = [...bannerRects(vp, w, Rpx), ...real]);
}

function drawNeighbourNames(ctx, vp, w, Rpx, taken, opts) {
  const view = opts.app && !opts.snapshot ? opts.app.cam?.view?.() : null;
  const screen = view ? [(view.x0 - vp.x0) * vp.s, (view.y0 - vp.y0) * vp.s, (view.x1 - vp.x0) * vp.s, (view.y1 - vp.y0) * vp.s] : [0, 0, vp.cssW, vp.cssH];
  drawNeighbourLabels(ctx, w, {
    lang: opts.lang || lang(), s: vp.s, screen, taken: [...taken, ...plateBoxes(ctx, vp, w, Rpx, opts)],
    toScreen: (x, y) => [(x - vp.x0) * vp.s, (y - vp.y0) * vp.s],
  });
}

const REGION_FONT = '"Crimson Pro", "Palatino Linotype", Palatino, Georgia, serif';
const regionFont = (px) => `italic ${REGION_STYLE.weight} ${px.toFixed(1)}px ${REGION_FONT}`;
let regionFontAsked = false;

function bannerRects(vp, w, Rpx) {
  const grid = w.grid, rects = [];
  if (!w.cityByCell?.size) return rects;
  w._bannerOrder ??= bannerOrder([...w.cityByCell.values()]);
  const near = w._bannerOrder.filter((c) => {
    const sx = (grid.cx(c.cell) - vp.x0) * vp.s, sy = (grid.cy(c.cell) - vp.y0) * vp.s;
    return sx > -200 && sy > -80 && sx < vp.cssW + 200 && sy < vp.cssH + 100;
  });
  const half = Rpx < 8 ? 50 : 72;
  for (const c of bannerCut(near, Rpx)) {
    const sx = (grid.cx(c.cell) - vp.x0) * vp.s, sy = (grid.cy(c.cell) - vp.y0) * vp.s;
    rects.push([sx - half, sy - 28, sx + half, sy + 24]);
  }
  return rects;
}

function drawRegionLabels(ctx, vp, w, Rpx, taken, opts) {
  if (!w.regionCands?.length) return;
  if (!regionFontAsked && typeof document !== "undefined" && document.fonts?.load) {
    regionFontAsked = true;
    document.fonts.load(regionFont(14), "Aa").then(() => opts.app?.invalidate?.()).catch(() => {});
  }
  const view = { s: vp.s, x0: vp.x0, y0: vp.y0, x1: vp.x1, y1: vp.y1, cssW: vp.cssW, cssH: vp.cssH };
  const fade = 1 - smoothstep(60, 90, Rpx);
  if (fade < 0.02) return;
  const av = [...(taken || []), ...plateBoxes(ctx, vp, w, Rpx, opts)];
  const width = (name, px) => {
    ctx.font = regionFont(px);
    return ctx.measureText(name).width + [...name].length * px * REGION_SPACING;
  };
  const list = pickRegionLabels(w.regionCands, view, { avoid: av, width });
  ctx.save();
  ctx.setTransform(vp.dpr, 0, 0, vp.dpr, 0, 0);
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.lineJoin = "round";
  const spaced = "letterSpacing" in ctx;
  for (const l of list) {
    const sx = (l.x - vp.x0) * vp.s, sy = (l.y - vp.y0) * vp.s;
    ctx.save();
    ctx.translate(sx, sy);
    ctx.rotate(l.angle);
    ctx.font = regionFont(l.px);
    const gap = l.px * l.spacing;
    if (spaced) ctx.letterSpacing = `${gap.toFixed(1)}px`;
    ctx.lineWidth = Math.max(REGION_STYLE.haloMin, l.px * REGION_STYLE.halo);
    ctx.globalAlpha = fade;
    ctx.strokeStyle = MAP.halo;
    ctx.fillStyle = MAP.regionLabel;
    const wt = w.water[w.grid.cellAt(l.x, l.y)];
    if (wt === 1 || wt === 2) {
      ctx.fillStyle = MAP.labelOnWater;
      ctx.lineWidth = 0;
      ctx.strokeStyle = "rgba(0,0,0,0)";
    }
    const dx = spaced ? gap / 2 : 0;
    ctx.strokeText(l.name, dx, 0);
    ctx.fillText(l.name, dx, 0);
    ctx.restore();
  }
  ctx.restore();
}

const reducedMotion = (() => {
  try {
    return matchMedia("(prefers-reduced-motion: reduce)");
  } catch {
    return { matches: false };
  }
})();

const SELECT_ANIM_MS = Math.round(420 * (3 * Math.PI - Math.asin(0.2)));
let selAnim = { key: null, t0: 0 };

export function isAnimating(state) {
  if (state?.selectedState == null || reducedMotion.matches) return false;
  return selAnim.key !== state.selectedState || performance.now() - selAnim.t0 < SELECT_ANIM_MS;
}

export function drawOverlay(ctx, cam, w, state, now = performance.now()) {
  const { grid } = w;
  const s = cam.scale;
  const si = state.selectedState != null ? stateIndex(w, state.selectedState) : -1;
  if (now && selAnim.key !== state.selectedState) selAnim = { key: state.selectedState, t0: now };
  const t = now && !reducedMotion.matches && si >= 0 ? Math.min(SELECT_ANIM_MS, Math.max(0, now - selAnim.t0)) : -1;
  if (si >= 0) drawSelectedState(ctx, cam, w, si, t);
  const selId = state.selectedCity?.id ?? null;
  const sp = selectionProgress(selId, now);
  if (state.selectedCity && state.selectedCity.cell != null && sp > 0) {
    hexPath(ctx, grid, state.selectedCity.cell, 1 + 0.3 * (1 - sp));
    ctx.save();
    ctx.lineJoin = "round";
    ctx.globalAlpha = sp;
    ctx.strokeStyle = MAP.select;
    ctx.lineWidth = SELECT.width / s;
    ctx.setLineDash(SELECT.dash.map((d) => d / s));
    ctx.stroke();
    ctx.restore();
  }
  if (state.hoverCell >= 0) {
    hexPath(ctx, grid, state.hoverCell);
    ctx.strokeStyle = MAP.hover;
    ctx.lineWidth = 2 / s;
    ctx.stroke();
  }
}

let dimPath = null, dimFor = -1, dimWorld = null;
function drawSelectedState(ctx, cam, w, si, t) {
  const s = cam.scale;
  const o = stateOutline(w, si);
  if (dimFor !== si || dimWorld !== w) {
    dimPath = new Path2D();
    dimPath.rect(-1e5, -1e5, 2e5 + w.raw.width, 2e5 + w.raw.height);
    dimPath.addPath(o.path);
    dimFor = si;
    dimWorld = w;
  }
  ctx.save();
  ctx.fillStyle = MAP.dim;
  ctx.fill(dimPath, "evenodd");
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  const pulse = t >= 0 ? 0.5 + 0.5 * Math.sin(t / 420) : 0.6;
  ctx.strokeStyle = rgba(MAP.select, 0.1 + 0.08 * pulse);
  ctx.lineWidth = 11 / s;
  ctx.stroke(o.path);
  ctx.strokeStyle = rgba(MAP.select, 0.22 + 0.12 * pulse);
  ctx.lineWidth = 5.5 / s;
  ctx.stroke(o.path);
  ctx.strokeStyle = "rgba(255,255,255,.9)";
  ctx.lineWidth = 3.2 / s;
  ctx.stroke(o.path);
  ctx.strokeStyle = MAP.select;
  ctx.lineWidth = 2 / s;
  ctx.setLineDash([9 / s, 6 / s]);
  ctx.lineDashOffset = -((Math.max(0, t) / 1000) * 22) / s;
  ctx.stroke(o.path);
  ctx.restore();
}
