import { makeGrid } from "./hex.js";
import { V1_TERRAIN, resolveTables, elevColor } from "./terrain.js";
import { MAP, LENS, SLATE_LIGHT, lensRamp } from "./palette.js";
import { css, mix, shade, desaturate, rampColor, parseHex } from "./color.js";

export const WATER = -1;
export const FOREIGN = -2;

const PCT_COVER = { forest: 3, crop: 7, pasture: 6, grass: 5, shrub: 4, wetland: 8, developed: 9 };

export function prepareWorld(world, cities, extras = {}) {
  const grid = makeGrid(world.grid);
  const n = grid.size;
  const { owner, elev } = world;
  const v2 = Array.isArray(world.water);

  const water = v2 ? world.water : world.terrain.map((t) => V1_TERRAIN[t]?.water || 0);
  const relief = Array.isArray(world.relief) ? world.relief : (world.terrain || []).map((t) => V1_TERRAIN[t]?.relief || 0);
  const cover = Array.isArray(world.cover) ? world.cover : new Array(n).fill(0);
  const pct = world.pct && typeof world.pct === "object" ? world.pct : null;
  const tables = resolveTables(world.tables);

  const shadeK = new Float32Array(n);
  const e = (j, fallback) => (j < 0 || water[j] ? fallback : elev[j]);
  for (let i = 0; i < n; i++) {
    if (water[i]) continue;
    const z = elev[i];
    const dzx = e(grid.neighbour(i, 0), z) - e(grid.neighbour(i, 3), z);
    const north = (e(grid.neighbour(i, 4), z) + e(grid.neighbour(i, 5), z)) / 2;
    const south = (e(grid.neighbour(i, 1), z) + e(grid.neighbour(i, 2), z)) / 2;
    const illum = dzx / (2 * grid.W) + (south - north) / (3 * grid.R);
    shadeK[i] = Math.max(-0.32, Math.min(0.32, illum * 0.03));
  }

  const stateColor = new Array(world.states.length).fill(parseHex(MAP.state));

  const edges = new Map();
  const stateLines = [], nationLines = [], coastLines = [];
  for (let i = 0; i < n; i++) {
    const o = owner[i];
    if (o < 0) continue;
    const cx = grid.cx(i), cy = grid.cy(i);
    for (let d = 0; d < 6; d++) {
      const j = grid.neighbour(i, d);
      const oj = j < 0 ? WATER : owner[j];
      if (oj === o) continue;
      const [ax, ay] = grid.corners[d];
      const [bx, by] = grid.corners[(d + 1) % 6];
      const seg = [cx + ax, cy + ay, cx + bx, cy + by];
      const kind = oj >= 0 ? 0 : oj === FOREIGN ? 2 : 1;
      if (!edges.has(o)) edges.set(o, []);
      const a = (Math.PI * d) / 3;
      edges.get(o).push(kind, ...seg, -Math.cos(a), -Math.sin(a));
      if (kind === 0) { if (j > i) stateLines.push(...seg); }
      else if (kind === 2) nationLines.push(...seg);
      else coastLines.push(...seg);
    }
  }
  const foreignCoast = [];
  for (let i = 0; i < n; i++) {
    if (owner[i] !== FOREIGN) continue;
    const cx = grid.cx(i), cy = grid.cy(i);
    for (let d = 0; d < 6; d++) {
      const j = grid.neighbour(i, d);
      if (j < 0 || owner[j] !== WATER) continue;
      const [ax, ay] = grid.corners[d];
      const [bx, by] = grid.corners[(d + 1) % 6];
      foreignCoast.push(cx + ax, cy + ay, cx + bx, cy + by);
    }
  }

  const cityByCell = new Map();
  for (const c of cities) {
    if (c.cell == null || c.shared_cell) continue;
    const held = cityByCell.get(c.cell);
    if (!held || (c.population || 0) > (held.population || 0)) cityByCell.set(c.cell, c);
  }

  const prepared = {
    raw: world, version: v2 ? 2 : 1, grid, water, relief, cover, pct, tables, shadeK, stateColor, borderEdges: edges,
    stateLines, nationLines, coastLines, foreignCoast, cityByCell, coverRGB: null, stateLabels: null,
    resources: null, terrainColors: null, colors: null, rgb: null, dim: null,
  };
  prepared.coverRGB = tables.cover.reduce((a, t) => ((a[t.id] = t.color ? parseHex(t.color) : null), a), []);
  prepared.terrainColors = terrainColors(prepared);
  prepared.stateLabels = computeStateLabels(prepared);
  prepared.resources = prepareResources(extras.resources);
  prepared.reliefImage = null;
  prepared.reliefLoad = loadReliefImage(prepared);
  prepared.regionCands = null;
  prepared.farmSize = null;
  prepared.powiatEdges = null;
  prepared.extrasLoad = loadMapExtras(prepared);
  return prepared;
}

export const isCapital = (city) => (city.capital != null ? !!city.capital : city.id === "47900");

function landRGB(w, i) {
  const { elev } = w.raw;
  const cv = w.cover[i];
  let c = cv > 0 && w.coverRGB[cv] ? w.coverRGB[cv] : elevColor(elev[i]);
  if (cv > 0 && w.pct) {
    let tot = 0, r = 0, g = 0, b = 0;
    for (const [key, id] of Object.entries(PCT_COVER)) {
      const p = w.pct[key]?.[i] || 0;
      const col = w.coverRGB[id];
      if (!p || !col) continue;
      tot += p; r += col[0] * p; g += col[1] * p; b += col[2] * p;
    }
    if (tot > 0) c = mix(c, [r / tot, g / tot, b / tot], 0.3);
  }
  if (cv > 0) {
    const t = Math.max(0, Math.min(1, (elev[i] - 300) / 2800));
    c = mix(c, [176, 160, 128], t * 0.28);
  }
  const rel = w.relief[i];
  if (rel >= 2) c = mix(c, rel === 3 ? [200, 204, 208] : [128, 116, 102], rel === 3 ? 0.45 : 0.32);
  else if (rel === 1) c = shade(c, -0.05);
  return c;
}

function landGrey(rgb) {
  const Y = (0.3 * rgb[0] + 0.59 * rgb[1] + 0.11 * rgb[2]) / 255;
  let t = Math.min(1, Math.max(0, (Y - 0.26) / 0.44));
  t = t * t * (3 - 2 * t);
  return mix(parseHex(MAP.landDark), parseHex(MAP.landLight), t);
}

export function seaIslands(w) {
  const { grid } = w, n = grid.size, out = new Set();
  const loose = () => {
    const seen = new Uint8Array(n);
    for (let i = 0; i < n; i++) {
      if (seen[i] || w.water[i] || out.has(i)) continue;
      const comp = [i];
      seen[i] = 1;
      let polish = false;
      for (let q = 0; q < comp.length; q++) {
        const c = comp[q];
        if (w.raw.owner[c] >= 0) polish = true;
        for (let k = 0; k < 6; k++) {
          const j = grid.neighbour(c, k);
          if (j >= 0 && !seen[j] && !w.water[j] && !out.has(j)) { seen[j] = 1; comp.push(j); }
        }
      }
      if (!polish && comp.length < 60) for (const c of comp) out.add(c);
    }
  };
  loose();
  for (let pass = 0; pass < 3; pass++) {
    const add = [];
    for (let i = 0; i < n; i++) {
      if (w.water[i] || out.has(i) || w.raw.owner[i] >= 0) continue;
      let cnt = 0;
      for (let k = 0; k < 6; k++) {
        const j = grid.neighbour(i, k);
        if (j >= 0 && (w.water[j] || out.has(j))) cnt++;
      }
      if (cnt >= 3) add.push(i);
    }
    for (const i of add) out.add(i);
  }
  loose();
  return out;
}

function terrainRGB(w, i) {
  const wt = w.water[i];
  if (w._sea?.has(i)) return parseHex(MAP.sea);
  if (wt === 3) return parseHex(MAP.landLight);
  if (wt) return parseHex(MAP.sea);
  if (w.raw.owner[i] < 0) return parseHex(MAP.fog);
  return landGrey(landRGB(w, i));
}

export function terrainColors(w) {
  w._sea = seaIslands(w);
  const rgb = [];
  for (let i = 0; i < w.grid.size; i++) rgb.push(terrainRGB(w, i));
  return rgb;
}

const NO_DATA = parseHex(LENS.noData);
export const LENS_TINT = 0.6;
const LENS_TINT_CATEGORY = 0.75;
const DIM_RGB = [36, 42, 52];

export function lensScale(lens) {
  const [d0, d1] = lens.domain;
  if (lens.scale === "log") {
    const l0 = Math.log(d0), l1 = Math.log(d1);
    return (v) => (Math.log(Math.max(v, 1e-9)) - l0) / (l1 - l0);
  }
  return (v) => (v - d0) / (d1 - d0);
}

export function applyLens(w, lens, band = null) {
  const n = w.grid.size;
  const rgb = new Array(n);
  const dim = new Uint8Array(n);
  if (!lens) {
    for (let i = 0; i < n; i++) rgb[i] = w.terrainColors[i];
  } else {
    const stops = lensRamp(lens).map(parseHex);
    const tint = lens.format === "category" ? LENS_TINT_CATEGORY : LENS_TINT;
    const t = lensScale(lens);
    const { owner } = w.raw;
    for (let i = 0; i < n; i++) {
      const base = w.terrainColors[i];
      if (owner[i] < 0) {
        rgb[i] = base;
        continue;
      }
      const v = lens.values[i];
      const tv = v == null ? null : t(v);
      let c = mix(base, tv == null ? NO_DATA : rampColor(stops, tv), tint);
      if (band && (tv == null || tv < band[0] || tv > band[1])) {
        c = mix(desaturate(c, 0.92), DIM_RGB, 0.66);
        dim[i] = 1;
      }
      rgb[i] = shade(c, w.shadeK[i] * 0.6);
    }
  }
  w.rgb = rgb;
  w.dim = band ? dim : null;
  w.colors = rgb.map((c) => css(c));
}

function computeStateLabels(w) {
  const { grid } = w;
  const { owner, states } = w.raw;
  const n = grid.size;
  const dist = new Int16Array(n).fill(-1);
  const queue = new Int32Array(n);
  let qh = 0, qt = 0;
  for (let i = 0; i < n; i++) {
    if (owner[i] < 0) continue;
    for (let d = 0; d < 6; d++) {
      const j = grid.neighbour(i, d);
      if (j < 0 || owner[j] !== owner[i]) { dist[i] = 0; queue[qt++] = i; break; }
    }
  }
  while (qh < qt) {
    const i = queue[qh++];
    for (let d = 0; d < 6; d++) {
      const j = grid.neighbour(i, d);
      if (j >= 0 && dist[j] < 0 && owner[j] === owner[i]) { dist[j] = dist[i] + 1; queue[qt++] = j; }
    }
  }

  const cxs = new Float64Array(states.length), cys = new Float64Array(states.length), cnt = new Int32Array(states.length);
  for (let i = 0; i < n; i++) {
    const o = owner[i];
    if (o < 0) continue;
    cxs[o] += grid.cx(i); cys[o] += grid.cy(i); cnt[o]++;
  }
  const best = new Int32Array(states.length).fill(-1);
  const score = (i) => {
    const o = owner[i];
    return dist[i] * 1e6 - Math.hypot(grid.cx(i) - cxs[o] / cnt[o], grid.cy(i) - cys[o] / cnt[o]);
  };
  for (let i = 0; i < n; i++) {
    const o = owner[i];
    if (o < 0) continue;
    if (best[o] < 0 || score(i) > score(best[o])) best[o] = i;
  }

  const labels = [];
  const seen = new Uint8Array(n);
  for (let s = 0; s < states.length; s++) {
    const a = best[s];
    if (a < 0) continue;
    let sx = 0, sy = 0, sxx = 0, syy = 0, sxy = 0, m = 0;
    const part = [a];
    seen[a] = 1;
    for (let k = 0; k < part.length; k++) {
      const i = part[k];
      const x = grid.cx(i), y = grid.cy(i);
      sx += x; sy += y; sxx += x * x; syy += y * y; sxy += x * y; m++;
      for (let d = 0; d < 6; d++) {
        const j = grid.neighbour(i, d);
        if (j >= 0 && !seen[j] && owner[j] === s) { seen[j] = 1; part.push(j); }
      }
    }
    const mx = sx / m, my = sy / m;
    const vxx = sxx / m - mx * mx, vyy = syy / m - my * my, vxy = sxy / m - mx * my;
    const tr = vxx + vyy, det = vxx * vyy - vxy * vxy;
    const disc = Math.sqrt(Math.max(0, (tr * tr) / 4 - det));
    const l1 = tr / 2 + disc, l2 = Math.max(tr / 2 - disc, 1);
    let angle = 0.5 * Math.atan2(2 * vxy, vxx - vyy);
    if (angle > Math.PI / 2) angle -= Math.PI;
    if (angle < -Math.PI / 2) angle += Math.PI;
    if (l1 / l2 < 1.6) angle = 0;
    const lim = (35 * Math.PI) / 180;
    angle = Math.max(-lim, Math.min(lim, angle));
    const across = (ang) => {
      const ux = Math.cos(ang), uy = Math.sin(ang);
      return 3.46 * Math.sqrt(Math.max(vxx * uy * uy - 2 * vxy * ux * uy + vyy * ux * ux, 0)) + grid.W;
    };
    const depth = (dist[a] + 0.7) * 2 * grid.H;
    const name = states[s].name.toUpperCase();
    const tries = [angle, 0, angle / 2].filter((t, k, arr) => arr.findIndex((u) => Math.abs(u - t) < 0.03) === k);
    const bestFit = (text) => {
      let pick = null;
      for (const ang of tries) {
        const f = fitAlong(w, s, a, ang, text, Math.min(0.62 * across(ang), 0.75 * depth, 150));
        const score = f.size * (ang === angle ? 1.1 : 1);
        if (!pick || score > pick.score) pick = { ...f, text, angle: ang, score };
      }
      return pick;
    };
    let pick = bestFit(name);
    if (pick.size < 18 && states[s].abbr) {
      pick = bestFit(states[s].abbr);
      pick.size = Math.min(pick.size, 40);
    }
    labels.push({ state: s, text: pick.text, x: pick.x, y: pick.y, angle: pick.angle, size: pick.size, depth: dist[a] });
  }
  return labels;
}

export const LABEL_FONT = '"Crimson Pro", Palatino, "Palatino Linotype", Georgia, serif';
export const LABEL_SPACING = 0.22;
let measureCtx = null;
function labelEm(text) {
  try {
    measureCtx ??= document.createElement("canvas").getContext("2d");
    measureCtx.font = `100px ${LABEL_FONT}`;
    let wsum = 0;
    for (const ch of text) wsum += measureCtx.measureText(ch).width;
    return wsum / 100 + LABEL_SPACING * (text.length - 1);
  } catch {
    return text.length * 1.02;
  }
}

function fitAlong(w, s, a, ang, text, cap) {
  const { grid } = w, owner = w.raw.owner;
  const ux = Math.cos(ang), uy = Math.sin(ang), nx = -uy, ny = ux;
  const em = labelEm(text);
  const step = grid.H * 0.25;
  const inside = (x, y) => {
    const i = grid.cellAt(x, y);
    return i >= 0 && owner[i] === s;
  };
  const run = (x, y, dir) => {
    let t = 0;
    while (t < 4000 && inside(x + ux * (t + step) * dir, y + uy * (t + step) * dir)) t += step;
    return t;
  };
  let x = grid.cx(a), y = grid.cy(a), size = cap;
  for (let it = 0; it < 4; it++) {
    const h = 0.36 * size;
    let lo = Infinity, hi = Infinity;
    for (const off of [0, -h, h]) {
      const px = x + nx * off, py = y + ny * off;
      if (!inside(px, py)) { if (off === 0) lo = hi = 0; continue; }
      lo = Math.min(lo, run(px, py, -1));
      hi = Math.min(hi, run(px, py, 1));
    }
    const len = lo + hi + grid.H * 0.6;
    const shift = (hi - lo) / 2;
    x += ux * shift; y += uy * shift;
    size = Math.min(cap, (0.92 * len) / em);
  }
  return { x, y, size };
}

export const RESOURCE_CATEGORY_RANK = { energy: 0, mineral: 1, agri: 2 };

function prepareResources(res) {
  if (!res || !Array.isArray(res.items) || !Array.isArray(res.types)) return null;
  const typeById = new Map(res.types.map((t, k) => [t.id, {
    ...t, rank: k, rgb: parseHex(t.color || SLATE_LIGHT), cat: RESOURCE_CATEGORY_RANK[t.category] ?? 3, max: 0,
  }]));
  for (const it of res.items) {
    const t = typeById.get(it.type);
    if (t && Number.isFinite(it.value) && it.value > t.max) t.max = it.value;
  }
  const norm = new Map();
  const byCell = new Map();
  for (const it of res.items) {
    if (it.cell == null || it.cell < 0 || !typeById.has(it.type)) continue;
    const t = typeById.get(it.type);
    norm.set(it, t.max > 0 && Number.isFinite(it.value) ? Math.max(0, it.value / t.max) : 0);
    if (!byCell.has(it.cell)) byCell.set(it.cell, []);
    byCell.get(it.cell).push(it);
  }
  const key = (it) => typeById.get(it.type);
  for (const list of byCell.values()) {
    list.sort((a, b) => key(a).cat - key(b).cat || norm.get(b) - norm.get(a) || key(a).rank - key(b).rank);
  }
  return { types: res.types, typeById, byCell, norm, count: res.items.length };
}

export function stateIndex(w, ref) {
  if (ref == null) return -1;
  const states = w.raw.states;
  if (typeof ref === "number") return ref >= 0 && ref < states.length ? ref : -1;
  if (typeof ref === "object") {
    if (Number.isInteger(ref.index)) return stateIndex(w, ref.index);
    ref = ref.abbr ?? ref.fips ?? null;
    if (ref == null) return -1;
  }
  const s = String(ref);
  return states.findIndex((st) => st.abbr === s || st.fips === s);
}

export function stateOutline(w, s) {
  w.stateOutlines ??= new Map();
  let o = w.stateOutlines.get(s);
  if (o) return o;
  const { grid } = w;
  const owner = w.raw.owner;
  const key = (x, y) => `${Math.round(x * 20)},${Math.round(y * 20)}`;
  const from = new Map();
  const edges = [];
  for (let i = 0; i < grid.size; i++) {
    if (owner[i] !== s) continue;
    const cx = grid.cx(i), cy = grid.cy(i);
    for (let d = 0; d < 6; d++) {
      const j = grid.neighbour(i, d);
      if (j >= 0 && owner[j] === s) continue;
      const [ax, ay] = grid.corners[d], [bx, by] = grid.corners[(d + 1) % 6];
      const e = { ax: cx + ax, ay: cy + ay, bx: cx + bx, by: cy + by, used: false };
      edges.push(e);
      const k = key(e.ax, e.ay);
      if (!from.has(k)) from.set(k, []);
      from.get(k).push(e);
    }
  }
  const loops = [];
  for (const e0 of edges) {
    if (e0.used) continue;
    const pts = [e0.ax, e0.ay];
    let e = e0;
    while (e && !e.used) {
      e.used = true;
      pts.push(e.bx, e.by);
      e = (from.get(key(e.bx, e.by)) || []).find((n) => !n.used);
    }
    loops.push(pts);
  }
  const path = new Path2D();
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const p of loops) {
    path.moveTo(p[0], p[1]);
    for (let k = 2; k < p.length; k += 2) {
      path.lineTo(p[k], p[k + 1]);
      x0 = Math.min(x0, p[k]); y0 = Math.min(y0, p[k + 1]); x1 = Math.max(x1, p[k]); y1 = Math.max(y1, p[k + 1]);
    }
    path.closePath();
  }
  o = { loops, path, bbox: { x0, y0, x1, y1 } };
  w.stateOutlines.set(s, o);
  return o;
}

export { css };

export function spitPaths(world) {
  const out = [];
  for (const s of world?.spits || []) {
    for (const ring of s.rings || []) if (ring.length >= 6) out.push({ cell: s.cell, pts: ring });
  }
  return out;
}

const RELIEF_GAIN = 3;

function loadReliefImage(w) {
  const meta = w.raw.relief_image;
  if (!meta || typeof document === "undefined" || !/^[\w.-]+$/.test(meta.file || "")) return Promise.resolve(null);
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => {
      try {
        const cv = document.createElement("canvas");
        cv.width = img.width;
        cv.height = img.height;
        const g = cv.getContext("2d");
        g.drawImage(img, 0, 0);
        const d = g.getImageData(0, 0, cv.width, cv.height);
        const px = d.data;
        for (let k = 0; k < px.length; k += 4) {
          if (!px[k + 3]) continue;
          const v = Math.max(0, Math.min(255, 128 + (px[k] - 128) * RELIEF_GAIN));
          px[k] = px[k + 1] = px[k + 2] = v;
        }
        g.putImageData(d, 0, 0);
        resolve((w.reliefImage = cv));
      } catch {
        resolve(null);
      }
    };
    img.onerror = () => resolve(null);
    img.src = `data/${meta.file}`;
  });
}

const NOTABLE_REGION = /Mazurski|Kaszubsk|Podtatrz|Nowotarsk|Roztocz|Bieszczad|Kurpiowsk|Żuław|Suwalsk|Podlask|Bory Tucholskie|Karkonosz|Sudet|Beskid|Tatry|Mierzej|Wielkopolsk|Kujawsk/;
const REGION_UNLABELLED_MIN_CELLS = 3;
const REGION_SMALL_MIN_SCALE = 3;

export function prepareRegions(regions, grid) {
  const list = regions && Array.isArray(regions.regions) ? regions.regions : [];
  const out = [];
  for (const r of list) {
    if (!r || typeof r.name !== "string") continue;
    const notable = NOTABLE_REGION.test(r.name);
    const area = Number.isFinite(r.area_km2) ? r.area_km2 : 0;
    if (r.label && Number.isFinite(r.label.x) && Number.isFinite(r.label.y)) {
      out.push({ id: r.id, name: r.name, x: r.label.x, y: r.label.y, angle: r.label.angle || 0, size: r.label.size || 5,
        score: area * (notable ? 3 : 1), minS: 0 });
    } else if (Array.isArray(r.cells) && r.cells.length >= REGION_UNLABELLED_MIN_CELLS) {
      let mx = 0, my = 0;
      for (const c of r.cells) { mx += grid.cx(c); my += grid.cy(c); }
      mx /= r.cells.length; my /= r.cells.length;
      let best = r.cells[0], bd = Infinity;
      for (const c of r.cells) {
        const d = (grid.cx(c) - mx) ** 2 + (grid.cy(c) - my) ** 2;
        if (d < bd) { bd = d; best = c; }
      }
      out.push({ id: r.id, name: r.name, x: grid.cx(best), y: grid.cy(best), angle: 0, size: 4, score: area * (notable ? 3 : 1) * 0.2,
        minS: REGION_SMALL_MIN_SCALE });
    }
  }
  return out;
}

export const REGION_SPACING = 0.05;
export const REGION_STYLE = { weight: 500, minPx: 13, maxPx: 21, k: 0.95, halo: 0.3, haloMin: 3.2 };
const REGION_NUDGES = [[0, 0], [0, -1], [0, 1], [-0.3, 0], [0.3, 0], [-0.3, -1], [0.3, 1], [0.3, -1], [-0.3, 1], [0, -2], [0, 2], [0.6, 0], [-0.6, 0], [0.6, -1], [-0.6, 1], [0.6, 1], [-0.6, -1]];
export const REGION_MAX_ANGLE = 38;

export function regionFontPx(size, s) {
  return Math.max(REGION_STYLE.minPx, Math.min(REGION_STYLE.maxPx, size * s * REGION_STYLE.k));
}

export function pickRegionLabels(cands, view, opts = {}) {
  const { s } = view;
  if (!cands || !cands.length || !(s > 0)) return [];
  const cap = Math.max(8, Math.min(70, Math.round(10 * (s / 1.25) ** 1.15)));
  const margin = 40 / s;
  const pool = cands
    .filter((c) => c.minS <= s && c.x >= view.x0 - margin && c.x <= view.x1 + margin && c.y >= view.y0 - margin && c.y <= view.y1 + margin)
    .sort((a, b) => b.score - a.score || (a.name < b.name ? -1 : 1));
  const placed = [...(opts.avoid || [])];
  const out = [];
  for (const c of pool) {
    if (out.length >= cap) break;
    const deg = Math.max(-REGION_MAX_ANGLE, Math.min(REGION_MAX_ANGLE, c.angle));
    const ang = (deg * Math.PI) / 180;
    const co = Math.abs(Math.cos(ang)), si = Math.abs(Math.sin(ang));
    let spot = null, px = 0;
    for (const k of [1, 0.8]) {
      px = regionFontPx(c.size, s) * k;
      const tw = opts.width ? opts.width(c.name, px) : [...c.name].length * px * (0.58 + REGION_SPACING), th = px * 1.1;
      const bw = (tw * co + th * si) / 2, bh = (tw * si + th * co) / 2;
      for (const [fx, fy] of REGION_NUDGES) {
        const sx = (c.x - view.x0) * s + fx * tw * 0.5 * Math.cos(ang) - fy * px * 1.1 * Math.sin(ang);
        const sy = (c.y - view.y0) * s + fx * tw * 0.5 * Math.sin(ang) + fy * px * 1.1 * Math.cos(ang);
        const box = [sx - bw, sy - bh, sx + bw, sy + bh];
        if (box[0] < 0 || box[1] < 0 || box[2] > view.cssW || box[3] > view.cssH) continue;
        if (placed.some((p) => box[0] < p[2] + 4 && p[0] < box[2] + 4 && box[1] < p[3] + 3 && p[1] < box[3] + 3)) continue;
        spot = { sx, sy, box };
        break;
      }
      if (spot) break;
    }
    if (!spot) continue;
    placed.push(spot.box);
    out.push({ id: c.id, name: c.name, x: view.x0 + spot.sx / s, y: view.y0 + spot.sy / s, angle: ang, px, spacing: REGION_SPACING, box: spot.box });
  }
  return out;
}

const HEX_KM2 = 65;
const FARM_CLASS_EDGES = [4, 6, 9, 14, 22, 35];
const FARM_CLASS_REP = [3, 5, 7.5, 11.5, 18, 28, 50];

export function fieldPattern(ha) {
  if (!Number.isFinite(ha) || ha <= 0) return null;
  const area = Math.max(3, Math.min(55, 1.6 * ha ** 1.15));
  const t = Math.max(0, Math.min(1, Math.log(ha / 3) / Math.log(40 / 3)));
  const ratio = 9 - 7.8 * t;
  return { stripWidth: Math.sqrt(area / ratio), length: Math.sqrt(area * ratio), count: HEX_KM2 / area, ratio };
}

export function fieldClass(ha) {
  if (!Number.isFinite(ha) || ha <= 0) return -1;
  let k = 0;
  while (k < FARM_CLASS_EDGES.length && ha >= FARM_CLASS_EDGES[k]) k++;
  return k;
}
export const fieldClassFarm = (k) => FARM_CLASS_REP[k] ?? null;

export function farmSizesFor(world, counties, grid) {
  const n = world.owner.length;
  const out = new Float32Array(n).fill(NaN);
  const col = counties && Array.isArray(counties.columns) ? counties.columns.indexOf("farm_size") : -1;
  if (col < 0 || !Array.isArray(counties.rows)) return out;
  const raw = new Float32Array(n).fill(NaN);
  for (let i = 0; i < n; i++) {
    const g = world.county[i];
    const v = g >= 0 ? counties.rows[g]?.[col] : null;
    if (Number.isFinite(v)) raw[i] = v;
  }
  for (let i = 0; i < n; i++) {
    if (Number.isNaN(raw[i])) continue;
    let sum = raw[i] * 2, wt = 2;
    for (let d = 0; d < 6; d++) {
      const j = grid.neighbour(i, d);
      if (j >= 0 && !Number.isNaN(raw[j])) { sum += raw[j]; wt++; }
    }
    out[i] = sum / wt;
  }
  return out;
}

export function powiatEdges(world, counties, grid) {
  const col = counties && Array.isArray(counties.columns) ? counties.columns.indexOf("powiat") : -1;
  if (col < 0 || !Array.isArray(counties.rows)) return new Float64Array(0);
  const { owner, county } = world;
  const powiat = (i) => (county[i] >= 0 ? counties.rows[county[i]]?.[col] ?? null : null);
  const out = [];
  for (let i = 0; i < owner.length; i++) {
    const pi = powiat(i);
    if (pi == null) continue;
    const cx = grid.cx(i), cy = grid.cy(i);
    for (let d = 0; d < 6; d++) {
      const j = grid.neighbour(i, d);
      if (j <= i || owner[j] !== owner[i]) continue;
      const pj = powiat(j);
      if (pj == null || pj === pi) continue;
      const [ax, ay] = grid.corners[d];
      const [bx, by] = grid.corners[(d + 1) % 6];
      out.push(cx + ax, cy + ay, cx + bx, cy + by);
    }
  }
  return Float64Array.from(out);
}

function loadMapExtras(w) {
  if (typeof document === "undefined" || typeof fetch !== "function" || !w.raw?.projection) return Promise.resolve(false);
  const get = (name) => fetch(`data/${name}.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  return Promise.all([get("regions"), get("counties")]).then(([regions, counties]) => {
    try {
      w.regionCands = prepareRegions(regions, w.grid);
      if (counties) {
        w.farmSize = farmSizesFor(w.raw, counties, w.grid);
        w.powiatEdges = powiatEdges(w.raw, counties, w.grid);
      }
    } catch {
    }
    return true;
  });
}
