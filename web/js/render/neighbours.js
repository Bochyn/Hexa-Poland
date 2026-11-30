import { MAP } from "../palette.js";

const FONT = '600 {px}px "Source Sans 3", -apple-system, system-ui, sans-serif';
export const NAME_SPACING = 0.42;
const NAME_H = 0.72;

const FOREIGN = -2;

function ringPath(path, ring) {
  path.moveTo(ring[0], ring[1]);
  for (let k = 2; k < ring.length; k += 2) path.lineTo(ring[k], ring[k + 1]);
  path.closePath();
}

const numbers = (a, minLen, even) => Array.isArray(a) && a.length >= minLen && (!even || a.length % 2 === 0) && a.every(Number.isFinite);
const validRings = (list) => Array.isArray(list) && list.every((r) => numbers(r, 8, true));
const validBorders = (list) => Array.isArray(list) && list.every((b) => numbers(b, 0, true));
const validLabels = (list) => Array.isArray(list) && list.every((l) => numbers(l, 3, false) && l.length === 3);

export function neighboursValid(d, w) {
  const win = d?.window;
  return !!d && d.version === 1 && Array.isArray(d.countries) && d.countries.length > 0
    && !!win && [win.x0, win.y0, win.x1, win.y1].every(Number.isFinite)
    && d.countries.every((c) => c && validRings(c.rings) && validLabels(c.labels))
    && validRings(d.lakes || []) && validBorders(d.borders || [])
    && Array.isArray(d.cell_country) && d.cell_country.length === w.grid.size
    && d.cell_country.every((v) => Number.isInteger(v) && v >= -1 && v < d.countries.length);
}

export function polishLakeCells(water, cellCountry, countries, polishNeighbours = null) {
  const pol = countries.findIndex((c) => c.id === "POL");
  const out = [];
  for (let i = 0; i < water.length; i++) {
    if (water[i] !== 3 || pol < 0 || cellCountry[i] !== pol) continue;
    if (polishNeighbours) {
      const [pl, foreign] = polishNeighbours(i);
      if (pl < 3 || foreign > 0) continue;
    }
    out.push(i);
  }
  return out;
}

function hexPath(grid, cells, grow) {
  const path = new Path2D();
  const K = grid.corners.map(([x, y]) => [x * grow, y * grow]);
  for (const i of cells) {
    const x = grid.cx(i), y = grid.cy(i);
    path.moveTo(x + K[0][0], y + K[0][1]);
    for (let k = 1; k < 6; k++) path.lineTo(x + K[k][0], y + K[k][1]);
    path.closePath();
  }
  return path;
}

export function neighboursFor(w) {
  if (w._neighbours !== undefined) return w._neighbours;
  const { grid } = w, owner = w.raw.owner;
  const foreign = [];
  for (let i = 0; i < grid.size; i++) if (owner[i] === FOREIGN && !w.water[i]) foreign.push(i);
  const N = { data: null, foreignHexes: hexPath(grid, foreign, 1.03), lakeCells: [], fills: [], fillBoxes: [], land: null, sea: null, lakes: null, borders: null };
  const d = w.neighbours;
  if (d && neighboursValid(d, w)) {
    const win = d.window;
    N.data = d;
    N.lakeCells = polishLakeCells(w.water, d.cell_country, d.countries, (i) => {
      let pl = 0, fo = 0;
      for (let k = 0; k < 6; k++) { const j = grid.neighbour(i, k); if (j >= 0 && !w.water[j]) owner[j] >= 0 ? pl++ : owner[j] === FOREIGN && fo++; }
      return [pl, fo];
    });
    const kept = new Set(N.lakeCells);
    for (let i = 0; i < grid.size; i++) if (w.water[i] === 3 && !kept.has(i)) foreign.push(i);
    N.foreignHexes = hexPath(grid, foreign, 1.03);
    N.land = new Path2D();
    for (const c of d.countries) {
      const p = new Path2D();
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const r of c.rings) {
        ringPath(p, r);
        ringPath(N.land, r);
        for (let i = 0; i < r.length; i += 2) {
          const x = r[i], y = r[i + 1];
          if (x < x0) x0 = x;
          if (x > x1) x1 = x;
          if (y < y0) y0 = y;
          if (y > y1) y1 = y;
        }
      }
      if (c.id !== "POL") {
        N.fills.push(p);
        N.fillBoxes.push([x0, y0, x1, y1]);
      }
    }
    N.sea = new Path2D();
    N.sea.rect(win.x0, win.y0, win.x1 - win.x0, win.y1 - win.y0);
    N.sea.addPath(N.land);
    N.lakes = new Path2D();
    for (const r of d.lakes || []) ringPath(N.lakes, r);
    N.borders = new Path2D();
    for (const b of d.borders || []) {
      if (b.length < 4) continue;
      N.borders.moveTo(b[0], b[1]);
      for (let k = 2; k < b.length; k += 2) N.borders.lineTo(b[k], b[k + 1]);
    }
  } else {
    for (let i = 0; i < grid.size; i++) if (w.water[i] === 3) N.lakeCells.push(i);
  }
  return (w._neighbours = N);
}

export function drawNeighbourLand(ctx, w, s, vp = null) {
  const N = neighboursFor(w);
  if (vp && w.grid && w.raw?.owner && vp.x0 >= 0 && vp.y0 >= 0 && vp.x1 <= w.raw.width && vp.y1 <= w.raw.height) {
    const { grid } = w, owner = w.raw.owner;
    const { r0, r1, c0, c1 } = grid.range(vp.x0, vp.y0, vp.x1, vp.y1);
    let touchesForeign = false;
    outer: for (let r = r0; r <= r1; r++) {
      for (let c = c0; c <= c1; c++) {
        if (owner[r * grid.cols + c] < 0) { touchesForeign = true; break outer; }
      }
    }
    if (!touchesForeign) return N.lakeCells;
  }
  if (!N.data) {
    ctx.fillStyle = MAP.fog;
    ctx.fill(N.foreignHexes);
    return N.lakeCells;
  }
  ctx.fillStyle = MAP.fog;
  for (let i = 0; i < N.fills.length; i++) {
    const b = N.fillBoxes[i];
    if (vp && b && (b[2] < vp.x0 || b[0] > vp.x1 || b[3] < vp.y0 || b[1] > vp.y1)) continue;
    ctx.fill(N.fills[i], "evenodd");
  }
  ctx.save();
  ctx.clip(N.foreignHexes);
  ctx.fill(N.foreignHexes);
  ctx.fillStyle = MAP.sea;
  ctx.fill(N.sea, "evenodd");
  ctx.restore();
  ctx.fillStyle = MAP.sea;
  ctx.fill(N.lakes, "evenodd");
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.lineWidth = 1.1 / s;
  ctx.strokeStyle = MAP.neighbourBorder;
  ctx.stroke(N.borders);
  return N.lakeCells;
}

const overlaps = (a, b, pad = 0) => a[0] < b[2] + pad && b[0] < a[2] + pad && a[1] < b[3] + pad && b[1] < a[3] + pad;

export const nameSize = (s) => Math.max(15, Math.min(22, 15 + 2.2 * Math.log2(Math.max(s, 0.05) / 0.45)));

export function pickNeighbourLabels(countries, opts) {
  const { lang = "en", s, toScreen, screen, taken = [], measure } = opts;
  const m = { top: 64, bottom: 72, side: 8, ...opts.margin };
  const px = nameSize(s);
  const area = [screen[0] + m.side, screen[1] + m.top, screen[2] - m.side, screen[3] - m.bottom];
  const out = [], boxes = [...taken];
  for (const c of countries) {
    if (c.id === "POL" || !c.labels?.length) continue;
    const text = ((lang === "pl" && c.name_pl) || c.name || "").toLocaleUpperCase(lang);
    if (!text) continue;
    const hw = (measure ? measure(text, px) : text.length * px * (0.62 + NAME_SPACING)) / 2, hh = (px * NAME_H) / 2;
    for (const [x, y, r] of c.labels) {
      if (hw > 1.4 * r * s || hh > r * s) continue;
      const [sx, sy] = toScreen(x, y);
      const box = [sx - hw, sy - hh, sx + hw, sy + hh];
      if (box[0] < area[0] || box[1] < area[1] || box[2] > area[2] || box[3] > area[3]) continue;
      if (boxes.some((b) => overlaps(box, b, 2))) continue;
      boxes.push(box);
      out.push({ id: c.id, text, x: sx, y: sy, px });
      break;
    }
  }
  return out;
}

export function drawNeighbourLabels(ctx, w, o) {
  const N = neighboursFor(w);
  if (!N.data) return [];
  const spaced = "letterSpacing" in ctx;
  const measure = (text, px) => {
    ctx.font = FONT.replace("{px}", px.toFixed(1));
    return ctx.measureText(text).width + (text.length - 1) * px * NAME_SPACING;
  };
  const list = pickNeighbourLabels(N.data.countries, { ...o, measure });
  ctx.save();
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.lineJoin = "round";
  for (const l of list) {
    ctx.font = FONT.replace("{px}", l.px.toFixed(1));
    const gap = l.px * NAME_SPACING;
    ctx.lineWidth = 2.4;
    ctx.strokeStyle = MAP.neighbourNameHalo;
    ctx.fillStyle = MAP.neighbourName;
    if (spaced) {
      ctx.letterSpacing = `${gap.toFixed(1)}px`;
      ctx.strokeText(l.text, l.x + gap / 2, l.y);
      ctx.fillText(l.text, l.x + gap / 2, l.y);
      ctx.letterSpacing = "0px";
    } else {
      const chars = [...l.text], widths = chars.map((ch) => ctx.measureText(ch).width);
      let x = l.x - (widths.reduce((p, q) => p + q, 0) + gap * (chars.length - 1)) / 2;
      ctx.textAlign = "left";
      chars.forEach((ch, k) => { ctx.strokeText(ch, x, l.y); ctx.fillText(ch, x, l.y); x += widths[k] + gap; });
      ctx.textAlign = "center";
    }
  }
  ctx.restore();
  return list;
}

export function cellCountry(w, i) {
  const d = w.neighbours;
  if (!d || !Array.isArray(d.cell_country)) return null;
  const c = d.countries?.[d.cell_country[i]];
  return c && c.id !== "POL" ? c : null;
}
