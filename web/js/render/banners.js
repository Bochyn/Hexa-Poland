import { BANNER, MAP, NAVY, SELECT, muted, rgba } from "../palette.js";
import { selectionProgress } from "./fade.js";
import { drawIcon, hasIcon } from "../icons.js";
import { compact, popShort } from "../ext/cityView/fmt.js";
import { isCapital } from "../world.js";
import { bannerRankLimit, shownPopulation } from "../country.js";
import { cityIsDot } from "./art/city.js";

const FALLBACK_SERIF = '"Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif';
const SERIF = `"Crimson Pro", ${FALLBACK_SERIF}`;
const CAPS = `"Alegreya SC", ${FALLBACK_SERIF}`;
const SANS = '"Source Sans 3", -apple-system, system-ui, sans-serif';

const BASE = {
  full: { name: "full", h: 27, numPx: 20, unitPx: 10, bigPx: 14.5, capMin: 0, star: 10, chev: 7, yieldH: 17, yieldIcon: 12, yieldFont: `600 10.5px ${SANS}`, yieldGap: 13 },
  compact: { name: "compact", h: 22, numPx: 16, unitPx: 8.5, bigPx: 12.5, capMin: 0, star: 8.5, chev: 6, yieldH: 15, yieldIcon: 11, yieldFont: `600 9.5px ${SANS}`, yieldGap: 11 },
};
function derive(b) {
  return {
    ...b, cut: Math.round(b.h * 0.3), d: Math.round(b.h * 1.12),
    num: `700 ${b.numPx}px ${SERIF}`, unit: `600 ${b.unitPx}px ${SANS}`,
    big: `700 ${b.bigPx}px ${CAPS}`,
  };
}
const LAYOUTS = { full: derive(BASE.full), compact: derive(BASE.compact) };
const POINTER = 4;
const TAB_H = 11;
const TAB_FONT = `700 7.6px ${SANS}`;
const PAD = 8;
const GROWTH_FLAT = 0.005;
const GROWTH_FAST = 0.05;

const TIER_MAX = 7;
const TIER_AREA = 250000;
const GAP_X = 5, GAP_Y = 4;
const EDGE = 8;
const FILL_RPX = 8;
const FILL_SHARE = 1 / 3;
const FILL_AIR = 30;
const FOCUS_FADE = 0.35;

const INDUSTRY_ICON = {
  agriculture: ["y-food", "#4f7a2a"], mining: ["r-coal_mine", "#56606a"], construction: ["y-production", "#5d6670"],
  manufacturing: ["y-production", "#5d6670"], wholesale: ["y-gold", "#46605a"], retail: ["y-gold", "#46605a"],
  utilities: ["r-hydro", "#2a5f86"], information: ["y-science", "#25557e"], finance: ["y-gold", "#46605a"],
  real_estate: ["l-home", "#5a5a6e"], professional: ["y-science", "#25557e"], education: ["l-degrees", "#2a3f7a"],
  health: ["l-uninsured", "#7a2f2f"], arts: ["y-culture", "#5b3a7e"], accommodation: ["y-culture", "#5b3a7e"],
};
const MIN_SHARE = 0.02;

const nationShares = new WeakMap();
function sharesOf(jobs) {
  if (!jobs) return null;
  let tot = 0;
  for (const v of Object.values(jobs)) if (Number.isFinite(v)) tot += v;
  if (!(tot > 0)) return null;
  const out = {};
  for (const [k, v] of Object.entries(jobs)) if (Number.isFinite(v)) out[k] = v / tot;
  return out;
}

export function specialty(city, nation) {
  const nj = nation?.nation?.jobs ?? nation?.jobs;
  if (!nj || !city.jobs) return null;
  let ns = nationShares.get(nj);
  if (ns === undefined) {
    ns = sharesOf(nj);
    nationShares.set(nj, ns);
  }
  const cs = sharesOf(city.jobs);
  if (!ns || !cs) return null;
  let best = null;
  for (const [k, share] of Object.entries(cs)) {
    if (share < MIN_SHARE || !(ns[k] > 0)) continue;
    const icon = hasIcon(`i-${k}`) ? [`i-${k}`, INDUSTRY_ICON[k]?.[1] || "#3a4a5e"] : INDUSTRY_ICON[k];
    if (!icon || !hasIcon(icon[0])) continue;
    const lq = share / ns[k];
    if (!best || lq > best.lq) best = { key: k, lq, icon: icon[0], bg: muted(icon[1]) };
  }
  return best && best.lq >= 1.15 ? best : null;
}

const sizeOf = (city) => city.seat_population ?? city.population ?? 0;
const shownOf = (city) => shownPopulation(city) ?? 0;
const yieldSign = (city, key) => (key === "gold" && city.gdp_estimated ? "≈" : key === "production" && city.production_lower_bound ? "≥" : "");

function growthOf(city) {
  let g = city.growth;
  if (g && typeof g === "object") g = g.rate ?? (g.pct != null ? g.pct / 100 : g.value);
  if (!Number.isFinite(g)) return null;
  return Math.abs(g) > 1.5 ? g / 100 : g;
}

const NAME_TRACK = 0.05;
const setTrack = (ctx, px) => { if ("letterSpacing" in ctx) ctx.letterSpacing = `${(px * NAME_TRACK).toFixed(2)}px`; };

const metrics = new Map();

function splitPop(txt) {
  const mm = /^([\d.,]+)\s+(\S.*)$/.exec(txt);
  return mm ? [mm[1], mm[2]] : [txt, ""];
}

function measure(ctx, city, yields, nation, L) {
  const key = `${city.id}|${L.name}`;
  let m = metrics.get(key);
  if (m && m.nation === nation && m.yields === yields && m.cityRef === city.name + shownOf(city)) return m;
  ctx.save();
  ctx.font = L.big;
  setTrack(ctx, L.bigPx);
  const nameW = ctx.measureText(city.name).width;
  setTrack(ctx, 0);
  const capital = isCapital(city);
  const [pop, unitTxt] = splitPop(popShort(shownOf(city)));
  ctx.font = L.num;
  const popW = ctx.measureText(pop).width;
  ctx.font = L.unit;
  const unitW = unitTxt ? ctx.measureText(unitTxt).width : 0;
  const growth = growthOf(city);
  const chevW = growth == null ? 0 : L.chev + 3;
  const figW = popW + (unitW ? unitW + 2.5 : 0) + chevW;
  ctx.font = L.yieldFont;
  const some = (yields || []).some((yd) => city.yields?.[yd.key] != null);
  const parts = (some ? yields : []).map((yd) => {
    const v = city.yields?.[yd.key];
    const t = (v != null ? yieldSign(city, yd.key) : "") + compact(v);
    return { yd, t, w: ctx.measureText(t).width };
  });
  const yieldsW = parts.reduce((a, p) => a + L.yieldIcon + 2 + p.w + L.yieldGap, 0) - L.yieldGap;
  ctx.restore();
  const spec = specialty(city, nation);
  const padL = Math.max(6, Math.round(L.cut * 0.8) + 3);
  const over = Math.round(L.d / 2);
  const bodyW = padL + figW + 15 + nameW + 5 + L.d / 2;
  const plateW = Math.ceil(bodyW) + over;
  const tierW = parts.length ? Math.ceil(yieldsW + 18) : 0;
  m = {
    name: city.name, nameW, capital, pop, unitTxt, popW, unitW, chevW, figW, parts, yieldsW, tierW, spec, padL, over, plateW,
    growth, nation, yields, cityRef: city.name + shownOf(city),
  };
  metrics.set(key, m);
  return m;
}

function chamfer(ctx, x, y, w, h, c) {
  c = Math.max(0, Math.min(c, w / 2, h / 2));
  ctx.beginPath();
  ctx.moveTo(x + c, y);
  ctx.lineTo(x + w - c, y);
  ctx.lineTo(x + w, y + c);
  ctx.lineTo(x + w, y + h - c);
  ctx.lineTo(x + w - c, y + h);
  ctx.lineTo(x + c, y + h);
  ctx.lineTo(x, y + h - c);
  ctx.lineTo(x, y + c);
  ctx.closePath();
}

function roundRect(ctx, x, y, w, h, r) {
  r = Math.max(0, Math.min(r, w / 2, h / 2));
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

const rimColor = () => BANNER.plate;

function chamferFrame(ctx, x, y, w, h, c, rim, fill) {
  chamfer(ctx, x, y, w, h, c);
  ctx.fillStyle = rim;
  ctx.fill();
  const b = 1.5;
  const inner = [x + b, y + b, w - 2 * b, h - 2 * b, Math.max(1, c - b * 0.42)];
  chamfer(ctx, ...inner);
  fill(...inner);
  return inner;
}

function star(ctx, cx, cy, r) {
  ctx.beginPath();
  for (let i = 0; i < 10; i++) {
    const a = -Math.PI / 2 + (i * Math.PI) / 5, rr = i % 2 ? r * 0.45 : r;
    ctx[i ? "lineTo" : "moveTo"](cx + Math.cos(a) * rr, cy + Math.sin(a) * rr);
  }
  ctx.closePath();
}

function hexagon(ctx, cx, cy, r) {
  ctx.beginPath();
  for (let i = 0; i < 6; i++) {
    const a = -Math.PI / 2 + (i * Math.PI) / 3;
    ctx[i ? "lineTo" : "moveTo"](cx + Math.cos(a) * r, cy + Math.sin(a) * r);
  }
  ctx.closePath();
}

function paintMedal(ctx, cx, cy, d, selected, capital, spec) {
  const r = d / 2;
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.fillStyle = rimColor(selected);
  ctx.fill();
  const fr = r - 1.3;
  ctx.beginPath();
  ctx.arc(cx, cy, fr, 0, Math.PI * 2);
  ctx.fillStyle = BANNER.medalFace;
  ctx.fill();
  if (spec && !capital) {
    drawIcon(ctx, spec.icon, cx, cy, fr * 1.5, { bg: spec.bg });
    return;
  }
  const sr = fr * (capital ? 0.74 : 0.52);
  if (capital) star(ctx, cx, cy + 0.3, sr);
  else hexagon(ctx, cx, cy, sr);
  ctx.fillStyle = BANNER.medalSym;
  ctx.fill();
}

function growthMark(ctx, cx, cy, s, g, color) {
  const flat = Math.abs(g) < GROWTH_FLAT;
  const fast = Math.abs(g) >= GROWTH_FAST;
  const up = g >= 0;
  ctx.beginPath();
  if (flat) {
    const d = s * 0.36;
    ctx.moveTo(cx, cy - d);
    ctx.lineTo(cx + d, cy);
    ctx.lineTo(cx, cy + d);
    ctx.lineTo(cx - d, cy);
    ctx.closePath();
  } else {
    const hw = s / 2, h = s * (fast ? 0.42 : 0.6), t = h * 0.55;
    const dir = up ? -1 : 1;
    const one = (oy) => {
      const Y = (v) => cy + oy + dir * (h / 2 - v);
      ctx.moveTo(cx, Y(0));
      ctx.lineTo(cx + hw, Y(h - t));
      ctx.lineTo(cx + hw, Y(h));
      ctx.lineTo(cx, Y(t));
      ctx.lineTo(cx - hw, Y(h));
      ctx.lineTo(cx - hw, Y(h - t));
      ctx.closePath();
    };
    if (fast) {
      one(-h * 0.55);
      one(h * 0.55);
    } else one(0);
  }
  ctx.fillStyle = color;
  ctx.fill();
}

function plainText(ctx, t, x, y, color) {
  ctx.fillStyle = color;
  ctx.fillText(t, x, y);
}

const tabWidths = new Map();
function tabTextWidth(ctx, label) {
  let w = tabWidths.get(label);
  if (w == null) {
    ctx.save();
    ctx.font = TAB_FONT;
    w = ctx.measureText(label.toUpperCase()).width + label.length * 0.5;
    ctx.restore();
    tabWidths.set(label, w);
  }
  return w;
}

function paintTab(ctx, ox, oy, W, badge) {
  const txt = badge.label.toUpperCase();
  const tw = Math.min(W - 16, Math.ceil(tabTextWidth(ctx, badge.label) + 12));
  const x = ox + (W - tw) / 2, y = oy - TAB_H + 1;
  ctx.save();
  roundRect(ctx, x, y, tw, TAB_H + 4, 3.5);
  ctx.fillStyle = BANNER.tab;
  ctx.fill();
  ctx.restore();
  ctx.save();
  roundRect(ctx, x, y, tw, TAB_H - 1.2, 3.5);
  ctx.clip();
  ctx.font = TAB_FONT;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  if ("letterSpacing" in ctx) ctx.letterSpacing = "0.5px";
  plainText(ctx, txt, x + tw / 2, y + (TAB_H - 1.2) / 2 + 0.8, BANNER.tabText);
  ctx.restore();
}

function shadowOn(ctx) {
  ctx.shadowColor = BANNER.shadow;
  ctx.shadowBlur = 7;
  ctx.shadowOffsetY = 2;
}

function steppedOutline(ctx, [ax0, ay0, ax1], y1, [bx0, bx1], y2, cTop, cLow) {
  const pts = [[ax0, ay0, cTop], [ax1, ay0, cTop], [ax1, y1, 3], [bx1, y1, 3], [bx1, y2, cLow], [bx0, y2, cLow], [bx0, y1, 3], [ax0, y1, 3]];
  const n = pts.length;
  ctx.beginPath();
  for (let i = 0; i < n; i++) {
    const [x, y, c] = pts[i], [px, py] = pts[(i + n - 1) % n], [nx, ny] = pts[(i + 1) % n];
    const k = Math.min(c, Math.hypot(px - x, py - y) / 2, Math.hypot(nx - x, ny - y) / 2);
    const cut = (qx, qy) => { const d = Math.hypot(qx - x, qy - y) || 1; return [x + ((qx - x) / d) * k, y + ((qy - y) / d) * k]; };
    const [sx, sy] = cut(px, py), [ex, ey] = cut(nx, ny);
    if (i) ctx.lineTo(sx, sy); else ctx.moveTo(sx, sy);
    ctx.lineTo(ex, ey);
  }
  ctx.closePath();
}

function paintSelection(ctx, ox, oy, bodyW, m, L, tiered, p) {
  const out = 1.5 + 5 * (1 - p), c = L.cut;
  ctx.save();
  ctx.beginPath();
  ctx.rect(ox - 50, oy - 50, bodyW + 200, L.h + L.yieldH + 100);
  ctx.arc(ox + bodyW, oy + L.h / 2, L.d / 2 + 1, 0, Math.PI * 2);
  ctx.clip("evenodd");
  ctx.globalAlpha *= p;
  ctx.strokeStyle = BANNER.selected;
  ctx.lineWidth = SELECT.width;
  ctx.setLineDash(SELECT.dash);
  ctx.lineJoin = "round";
  const top = [ox - out, oy - out, ox + bodyW + out], by = oy + L.h + out;
  if (tiered && m.parts.length) {
    const tw = Math.min(bodyW - 10, m.tierW), tx = ox + (bodyW - tw) / 2;
    steppedOutline(ctx, top, by, [tx - out, tx + tw + out], oy + L.h + L.yieldH - 2 + out, c + out, 3 + out);
  } else {
    chamfer(ctx, top[0], top[1], top[2] - top[0], by - top[1], c + out);
  }
  ctx.stroke();
  ctx.restore();
}

function paintBanner(ctx, ox, oy, W, m, L, { selected, showYields, ptr = null, badge = null }) {
  const NH = L.h, c = L.cut, d = L.d;
  const bodyW = W - m.over;
  if (badge) paintTab(ctx, ox, oy, bodyW, badge);
  const rim = rimColor(selected);
  const tierH = showYields && m.parts.length ? L.yieldH : 0;
  const bottom = oy + NH + (tierH ? tierH - 2 : 0);
  const tw = Math.min(bodyW - 10, m.tierW), tx = ox + (bodyW - tw) / 2;
  const cy = oy + NH / 2;
  const mcx = ox + bodyW;

  ctx.save();
  shadowOn(ctx);
  ctx.fillStyle = BANNER.plate;
  chamfer(ctx, ox, oy, bodyW, NH, c);
  ctx.fill();
  if (tierH) {
    chamfer(ctx, tx, oy + NH - 4, tw, tierH + 2, 3);
    ctx.fill();
  }
  ctx.beginPath();
  ctx.arc(mcx, cy, d / 2, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
  const pcx = ox + (ptr == null ? bodyW / 2 : ptr);
  ctx.beginPath();
  ctx.moveTo(pcx - 4.5, bottom - 1);
  ctx.lineTo(pcx + 4.5, bottom - 1);
  ctx.lineTo(pcx, bottom + POINTER);
  ctx.closePath();
  ctx.fillStyle = BANNER.plate;
  ctx.fill();

  if (tierH) {
    const ty = oy + NH - 4;
    const [ix, iy, iw, ih, ic] = chamferFrame(ctx, tx, ty, tw, tierH + 2, 3, rim, (x, y, w, h) => {
      ctx.fillStyle = BANNER.plate;
      ctx.fill();
    });
    ctx.save();
    chamfer(ctx, ix, iy, iw, ih, ic);
    ctx.clip();
    ctx.font = L.yieldFont;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    const yy = iy + 2 + (ih - 2) / 2;
    let yx = tx + (tw - m.yieldsW) / 2;
    m.parts.forEach((p, i) => {
      if (i) {
        const dx = yx - L.yieldGap / 2;
        ctx.beginPath();
        ctx.moveTo(dx, yy - 1.8);
        ctx.lineTo(dx + 1.8, yy);
        ctx.lineTo(dx, yy + 1.8);
        ctx.lineTo(dx - 1.8, yy);
        ctx.closePath();
        ctx.fillStyle = BANNER.line;
        ctx.fill();
      }
      const icx = yx + L.yieldIcon / 2;
      if (!drawIcon(ctx, p.yd.icon || `y-${p.yd.key}`, icx, yy, L.yieldIcon,
        { medallion: false, color: BANNER.text, shadow: false })) {
        ctx.fillStyle = BANNER.text;
        ctx.beginPath();
        ctx.arc(icx, yy, 3.5, 0, Math.PI * 2);
        ctx.fill();
      }
      plainText(ctx, p.t, yx + L.yieldIcon + 2, yy + 0.5, BANNER.text);
      yx += L.yieldIcon + 2 + p.w + L.yieldGap;
    });
    ctx.restore();
  }

  const [ix, iy, iw, ih] = chamferFrame(ctx, ox, oy, bodyW, NH, c, rim, (x, y, w, h) => {
    ctx.fillStyle = BANNER.plate;
    ctx.fill();
  });

  const px0 = ox + m.padL;
  const base = cy + L.numPx * 0.33;
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";
  ctx.font = L.num;
  plainText(ctx, m.pop, px0, base, BANNER.text);
  let fx = px0 + m.popW;
  if (m.unitTxt) {
    ctx.font = L.unit;
    plainText(ctx, m.unitTxt, fx + 2.5, base, BANNER.text);
    fx += m.unitW + 2.5;
  }
  if (m.growth != null) growthMark(ctx, fx + 3 + L.chev / 2, cy, L.chev, m.growth, BANNER.text);

  const dvx = px0 + m.figW + 7;
  ctx.lineWidth = 1;
  ctx.strokeStyle = BANNER.line;
  ctx.beginPath();
  ctx.moveTo(dvx, iy + 4);
  ctx.lineTo(dvx, iy + ih - 4);
  ctx.stroke();

  const nz0 = dvx + 8, nz1 = mcx - d / 2 - 5;
  let tx0 = (nz0 + nz1) / 2 - m.nameW / 2;
  const nbase = cy + 0.5 + L.bigPx * 0.35;
  ctx.font = L.big;
  setTrack(ctx, L.bigPx);
  plainText(ctx, m.name, tx0, nbase, BANNER.text);
  setTrack(ctx, 0);

  paintMedal(ctx, mcx, cy, d, selected, m.capital, m.spec);
}

const SPRITE_MAX = 500;
const sprites = new Map();

function newCanvas(w, h) {
  if (typeof OffscreenCanvas !== "undefined") return new OffscreenCanvas(w, h);
  if (typeof document === "undefined") return null;
  const cv = document.createElement("canvas");
  cv.width = w;
  cv.height = h;
  return cv;
}

function bannerSprite(key, m, L, W, H, scale, flags) {
  let sp = sprites.get(key);
  if (sp && sp.m === m) {
    sprites.delete(key);
    sprites.set(key, sp);
    return sp;
  }
  const top = flags.badge ? TAB_H : 0;
  const cssW = W + PAD * 2, cssH = H + PAD * 2 + POINTER + top;
  const canvas = newCanvas(Math.ceil(cssW * scale), Math.ceil(cssH * scale));
  const c = canvas && canvas.getContext("2d");
  if (!c) return null;
  c.scale(scale, scale);
  paintBanner(c, PAD, PAD + top, W, m, L, flags);
  sp = { m, canvas, cssW, cssH };
  sprites.set(key, sp);
  if (sprites.size > SPRITE_MAX) sprites.delete(sprites.keys().next().value);
  return sp;
}

function inFocus(focus, city, sel) {
  if (focus === true) return city === sel;
  if (focus instanceof Set) return focus.has(city) || focus.has(city.id);
  if (Array.isArray(focus)) return focus.some((f) => f === city || f === city.id || (f && f.id === city.id));
  if (typeof focus === "object") return focus === city || focus.id === city.id;
  return focus === city.id;
}

export function bannerCities(cities) {
  const best = new Map();
  for (const c of cities) {
    if (c.cell == null) continue;
    const b = best.get(c.cell);
    const p = sizeOf(c), bp = b ? sizeOf(b) : 0;
    if (!b || p > bp || (p === bp && c.name < b.name)) best.set(c.cell, c);
  }
  return cities.filter((c) => c.cell != null && best.get(c.cell) === c);
}
function spitLabel(ctx, city, sx, sy, Rpx, placed, blocked) {
  const text = city.name;
  ctx.save();
  ctx.font = `700 12px ${CAPS}`;
  ctx.textBaseline = "middle";
  const tw = Math.ceil(ctx.measureText(text).width);
  const h = 14, drop = Math.max(10, Rpx * 0.55);
  const spots = [[sx - tw / 2, sy + drop], [sx + Rpx * 0.7, sy + 2], [sx - Rpx * 0.7 - tw, sy + 2]];
  for (const [x, y] of spots) {
    const rect = { x: x - 4, y: y - h / 2 - 2, w: tw + 8, h: h + 4 };
    if (blocked(rect)) continue;
    placed.push(rect);
    ctx.lineJoin = "round";
    ctx.lineWidth = 3.5;
    ctx.strokeStyle = rgba(NAVY, 0.85);
    ctx.strokeText(text, x, y);
    ctx.fillStyle = MAP.labelOnWater;
    ctx.fillText(text, x, y);
    break;
  }
  ctx.restore();
}

const bannerLists = new WeakMap();
const spitLists = new WeakMap();
const SPIT_BANNER_RPX = 20;
function spitList(cities) {
  let l = spitLists.get(cities);
  if (!l) {
    const all = bannerList(cities), extras = all.filter((c) => c.tier === "town" && c.placement === "spit");
    spitLists.set(cities, (l = { extras, order: extras.concat(all.filter((c) => !extras.includes(c))) }));
  }
  return l;
}
const roughlyOnScreen = (cam, sx, sy) => !(sx < -200 || sy < -80 || sx > cam.w + 200 || sy > cam.h + 100);
const onScreenRough = (cam, grid, c) => roughlyOnScreen(cam, ...cam.toScreen(grid.cx(c.cell), grid.cy(c.cell)));
const tierOf = (c) => (c.capital ? 0 : c.voivodeship_seat ? 1 : 2);
export function bannerOrder(cities) {
  return bannerCities(cities).sort((a, b) => tierOf(a) - tierOf(b) || sizeOf(b) - sizeOf(a) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
}
export function bannerCut(ordered, Rpx) {
  return ordered.slice(0, bannerRankLimit(Rpx));
}
function bannerList(cities) {
  let l = bannerLists.get(cities);
  if (!l) bannerLists.set(cities, (l = bannerOrder(cities)));
  return l;
}

if (typeof document !== "undefined" && document.fonts?.load) {
  const faces = [`700 16px ${SERIF}`, `600 12px ${SERIF}`, `700 12px ${CAPS}`, `600 10px ${SANS}`, `700 8px ${SANS}`];
  Promise.all(faces.map((f) => document.fonts.load(f, "Aa0Łł").catch(() => null)))
    .then(() => document.fonts.ready)
    .then(() => {
      metrics.clear();
      sprites.clear();
      globalThis.dispatchEvent?.(new Event("map:fonts"));
    });
}

function badgeFor(badges, city) {
  const b = badges.get?.(city.id);
  if (!b || !b.label) return null;
  return { label: b.label, color: b.color };
}

export function drawBanners(ctx, cam, w, state, yields, nation = state.nation, dry = false) {
  const { grid } = w;
  const Rpx = grid.R * cam.scale;
  const cities = bannerList(state.cities);
  const allowed = new Set(bannerCut(cities.filter((c) => c.cell != null && onScreenRough(cam, grid, c)), Rpx));
  const showYields = Rpx > 24;
  const L = Rpx < 8 ? LAYOUTS.compact : LAYOUTS.full;
  const unit = L === LAYOUTS.compact ? 170 * 50 : 320 * 90;
  const budget = Math.max(6, Math.round(((cam.w * cam.h) / unit) * 0.3));
  const tierMax = Math.max(3, Math.min(TIER_MAX, Math.round((cam.w * cam.h) / TIER_AREA)));
  const t = typeof ctx.getTransform === "function" ? ctx.getTransform() : null;
  const scale = t ? Math.max(0.5, Math.round(Math.hypot(t.a, t.b) * 4) / 4) : 1;
  const placed = [];
  const hits = [];
  const sel = state.selectedCity || null;
  const hov = state.hoverCell >= 0 ? w.cityByCell?.get(state.hoverCell) ?? null : null;
  const focus = state.bannerFocus || null;
  const spits = Rpx >= SPIT_BANNER_RPX ? spitList(state.cities) : null;
  const extras = spits ? spits.extras : [];
  const bounds = state.bannerBounds || null;
  const badges = state.cityBadges || null;
  const blocked = (r) => placed.some((p) => r.x < p.x + p.w && p.x < r.x + r.w && r.y < p.y + p.h && p.y < r.y + r.h);
  let shown = 0, tiers = 0, filled = 0;
  const fillMax = Math.round(budget * FILL_SHARE);

  const memo = state.bannerMemo || null;
  const memoKey = `${cam.scale}|${cam.w}|${cam.h}|${L.name}`;
  const kept = memo && memo.hold && memo.key === memoKey && memo.cities === state.cities && memo.focus === focus ? memo.placed : null;
  const next = memo && !dry ? new Map() : null;
  const ranked = spits ? spits.order : cities;
  const first = (c) => kept.has(c) || tierOf(c) < 2;
  const order = kept ? [...ranked.filter(first), ...ranked.filter((c) => !first(c))] : ranked;
  const extraSet = new Set(extras);
  const n = order.length;
  for (let step = sel ? -1 : 0; step < (Rpx >= FILL_RPX ? 2 * n : n); step++) {
    const k = step < 0 ? -1 : step % n;
    const filling = step >= n;
    const pinned = k < 0;
    const city = pinned ? sel : order[k];
    const extra = !pinned && extraSet.has(city);
    const was = kept ? kept.get(city) : undefined;
    if (!pinned) {
      if (city === sel || (sel && city.cell === sel.cell)) continue;
      if (filling) {
        if (filled >= fillMax) break;
        if (extra || city.tier !== "city") continue;
      } else if (was?.fill) {
        continue;
      } else if (!extra && was === undefined) {
        if (!allowed.has(city)) continue;
        if (shown >= budget) { if (!(kept && tierOf(city) < 2)) step = n - 1; continue; }
      }
    }
    if (city.cell == null) continue;
    const [sx, sy] = cam.toScreen(grid.cx(city.cell), grid.cy(city.cell));
    if (!roughlyOnScreen(cam, sx, sy)) continue;
    if (filling && (!(sx >= 0 && sx <= cam.w && sy >= 0 && sy <= cam.h))) continue;

    const focused = focus == null || inFocus(focus, city, sel);
    const m = measure(ctx, city, yields, nation, L);
    const baseOk = was !== undefined ? was.row : focus != null ? focused : tiers < tierMax;
    const tierOk = pinned || city === hov || baseOk;
    let tiered = showYields && m.parts.length > 0 && tierOk && !extra;
    const badge0 = badges && showYields ? badgeFor(badges, city) : null;
    let width, height, x, y, rect, ptr, tab;
    const layout = () => {
      width = Math.ceil(tiered ? Math.max(m.plateW, m.tierW + 12 + m.over) : m.plateW);
      height = L.h + (tiered ? L.yieldH - 2 : 0);
      x = Math.round(sx - width / 2);
      ptr = null;
      if (bounds && sx >= bounds.x0 - 24 && sx <= bounds.x1 + 24 && bounds.x1 - bounds.x0 > width + 16) {
        const cx = Math.max(bounds.x0 + EDGE, Math.min(bounds.x1 - EDGE - width, x));
        if (cx !== x) {
          x = cx;
          ptr = Math.round(Math.max(9, Math.min(width - 9, sx - x)));
        }
      }
      y = Math.round(sy - Math.max(10, Rpx * (cityIsDot(city, Rpx) ? 0.55 : 0.75)) - height);
      tab = tiered && badge0 ? TAB_H : 0;
      rect = { x: x - GAP_X, y: y - GAP_Y - tab, w: width + 2 * GAP_X, h: height + POINTER + 2 * GAP_Y + tab };
    };
    layout();
    const fillBlocked = () => filling && !was?.fill && blocked({ x: rect.x - FILL_AIR, y: rect.y - FILL_AIR, w: rect.w + 2 * FILL_AIR, h: rect.h + 2 * FILL_AIR });
    if ((blocked(rect) || fillBlocked()) && tiered) {
      tiered = false;
      layout();
    }
    if (blocked(rect) || fillBlocked()) {
      if (extra && !dry) spitLabel(ctx, city, sx, sy, Rpx, placed, blocked);
      continue;
    }
    const onScreen = x + width > 0 && x < cam.w && y + height > 0 && y < cam.h;
    if (kept && was === undefined && !pinned && !onScreen) continue;
    placed.push(rect);
    next?.set(city, { row: tiered && baseOk, fill: filling });
    if (filling) filled++;
    if (!pinned && onScreen) {
      shown++;
      if (tiered && city !== hov) tiers++;
    }

    if (!dry) {
      const selected = sel === city;
      const dimmed = !selected && w.dim && w.dim[city.cell];
      const alpha = Math.min(focused || city === hov ? 1 : FOCUS_FADE, dimmed ? 0.5 : 1);
      const badge = tab ? badge0 : null;
      const flags = { selected: false, showYields: tiered, ptr, badge };
      const key = `${city.id}|${L.name}|${tiered ? 1 : 0}|${scale}|${width}|${ptr ?? ""}|${badge ? `${badge.label}|${badge.color}` : ""}`;
      const sp = bannerSprite(key, m, L, width, height, scale, flags);
      if (alpha < 1) ctx.globalAlpha = alpha;
      if (sp) {
        let dx = x - PAD, dy = y - PAD - tab;
        if (t && t.b === 0 && t.c === 0 && t.a > 0 && t.d > 0) {
          dx = (Math.round(t.a * dx + t.e) - t.e) / t.a;
          dy = (Math.round(t.d * dy + t.f) - t.f) / t.d;
        }
        ctx.drawImage(sp.canvas, dx, dy, sp.cssW, sp.cssH);
      } else {
        ctx.save();
        paintBanner(ctx, x, y, width, m, L, flags);
        ctx.restore();
      }
      if (selected) paintSelection(ctx, x, y, width - m.over, m, L, tiered, selectionProgress(city.id, performance.now()));
      ctx.globalAlpha = 1;
    }
    hits.push({ x, y: y - tab, w: width, h: height + tab, city, specialty: m.spec?.key ?? null });
  }
  if (next) Object.assign(memo, { key: memoKey, cities: state.cities, focus, placed: next });
  return hits;
}

export const stillBanners = (state, cssW) => ({ ...state, bannerMemo: null, bannerBounds: { x0: 0, x1: cssW } });

export function bannerRects(ctx, cam, w, state, yields, nation) {
  return drawBanners(ctx, cam, w, state, yields, nation, true).map((h) => ({ x: h.x, y: h.y, w: h.w, h: h.h + POINTER }));
}
