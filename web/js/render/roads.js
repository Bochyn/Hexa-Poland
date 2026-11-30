import { ROADS, ROAD_LINES } from "../palette.js";
import { bannerRects, stillBanners } from "./banners.js";
import { esc } from "../format.js";
import { dataText } from "../ui/tx.js";

export const ROAD_STYLE = {
  plate: { fill: ROADS.plate, stroke: ROADS.plateRim, text: ROADS.plateText, font: '700 {fs}px "Source Sans 3", -apple-system, system-ui, sans-serif' },
  plateMinor: { fill: ROADS.plateMinor, stroke: ROADS.plateMinorRim, text: ROADS.plateMinorText },
};

export const plateStyle = (cls) => (cls === "national" || cls === "regional" ? ROAD_STYLE.plateMinor : ROAD_STYLE.plate);

export const LEVEL_MIN_RPX = [0, 14, 28];
const CLASS_LEVEL = { motorway: 0, expressway: 0, national: 1, regional: 2, rail_main: 1, rail_secondary: 2 };
const DRAW_ORDER = ["rail_secondary", "rail_main", "regional", "national", "expressway", "motorway"];
const PLATE_ORDER = ["motorway", "expressway", "national", "regional"];

export function levelAt(Rpx) {
  let k = 0;
  LEVEL_MIN_RPX.forEach((m, i) => { if (Rpx >= m) k = i; });
  return k;
}

export function visibleClasses(Rpx) {
  const k = levelAt(Rpx);
  const pick = (names) => names.filter((c) => CLASS_LEVEL[c] <= k);
  return { roads: pick(["motorway", "expressway", "national", "regional"]), rail: pick(["rail_main", "rail_secondary"]).map((c) => c.slice(5)) };
}

export const needsRegional = (Rpx) => Rpx >= LEVEL_MIN_RPX[2];

const clsKey = (it) => (it.kind === "rail" ? `rail_${it.tier}` : it.class);

function lineBBox(ln) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let i = 0; i < ln.length; i += 2) {
    const x = ln[i], y = ln[i + 1];
    if (x < x0) x0 = x;
    if (x > x1) x1 = x;
    if (y < y0) y0 = y;
    if (y > y1) y1 = y;
  }
  return [x0, y0, x1, y1];
}

function itemBBox(lines) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const ln of lines) {
    for (let i = 0; i < ln.length; i += 2) {
      const x = ln[i], y = ln[i + 1];
      if (x < x0) x0 = x;
      if (x > x1) x1 = x;
      if (y < y0) y0 = y;
      if (y > y1) y1 = y;
    }
  }
  return Number.isFinite(x0) ? [x0, y0, x1, y1] : null;
}

export function prepareRoads(roads, regional) {
  const items = [];
  for (const r of roads?.roads || []) items.push({ ...r, kind: "road" });
  for (const r of regional?.roads || []) items.push({ ...r, kind: "road" });
  for (const r of roads?.rail || []) items.push({ ...r, kind: "rail" });
  for (const it of items) {
    it._boxes = (it.geom || []).map((lines) => (lines?.length ? itemBBox(lines) : null));
  }
  const cache = [];
  const level = (k) => {
    if (cache[k]) return cache[k];
    const by = {};
    for (const it of items) {
      const c = clsKey(it), lines = it.geom?.[k];
      if (!lines || !(c in CLASS_LEVEL) || CLASS_LEVEL[c] > k) continue;
      const g = (by[c] ||= { lines: [], boxes: [], path: null });
      for (const ln of lines) {
        if (ln.length < 4) continue;
        g.lines.push(ln);
        g.boxes.push(lineBBox(ln));
      }
    }
    if (typeof Path2D === "function") {
      for (const g of Object.values(by)) {
        const p = new Path2D();
        for (const ln of g.lines) {
          p.moveTo(ln[0], ln[1]);
          for (let i = 2; i < ln.length; i += 2) p.lineTo(ln[i], ln[i + 1]);
        }
        g.path = p;
      }
    }
    return (cache[k] = by);
  };
  return { items, level };
}

function strokeGroup(ctx, g, vp = null) {
  const cull = vp && Number.isFinite(vp.x0) && Number.isFinite(vp.x1) && vp.x1 - vp.x0 <= 450 && g.boxes?.length === g.lines.length;
  if (!cull && g.path) { ctx.stroke(g.path); return; }
  const pad = cull ? 4 / Math.max(vp.s || 1, 0.1) + 2 : 0;
  ctx.beginPath();
  for (let idx = 0; idx < g.lines.length; idx++) {
    if (cull) {
      const b = g.boxes[idx];
      if (b[2] < vp.x0 - pad || b[0] > vp.x1 + pad || b[3] < vp.y0 - pad || b[1] > vp.y1 + pad) continue;
    }
    const ln = g.lines[idx];
    ctx.moveTo(ln[0], ln[1]);
    for (let i = 2; i < ln.length; i += 2) ctx.lineTo(ln[i], ln[i + 1]);
  }
  ctx.stroke();
}

export function drawRoads(ctx, prepared, vp, Rpx) {
  const by = prepared.level(levelAt(Rpx)), px = (v) => v / vp.s;
  ctx.save();
  ctx.lineJoin = "round";
  for (const c of DRAW_ORDER) {
    const g = by[c], st = ROAD_LINES[c], rail = c.startsWith("rail");
    if (!g) continue;
    ctx.setLineDash(rail ? ROADS.railDash.map(px) : []);
    ctx.lineCap = rail ? "butt" : "round";
    if (st.outline) { ctx.strokeStyle = st.outline; ctx.lineWidth = px(st.width + st.outlineWidth); strokeGroup(ctx, g, vp); }
    ctx.strokeStyle = st.color;
    ctx.lineWidth = px(st.width);
    strokeGroup(ctx, g, vp);
  }
  ctx.restore();
}

const plateSize = (cls, label) => {
  const small = cls === "regional" || cls === "national", fs = small ? 9 : 11.5;
  return { fs, w: Math.round(label.length * fs * 0.6 + (small ? 6 : 9)), h: small ? 12 : 15 };
};
const plateLabel = (it) => (it.class === "regional" ? String(it.label || it.number).replace(/^DW\s*/i, "") : String(it.label || it.number).replace(/\s+/g, ""));
const overlaps = (a, b, gap = 3) => a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap;

function anchors(lines, vp, margin, shares) {
  const s = vp.s, m = margin / s;
  const x0 = vp.x0 + m, x1 = vp.x1 - m, y0 = vp.y0 + m, y1 = vp.y1 - m;
  let best = null;
  for (const ln of lines) {
    const segs = [];
    let tot = 0;
    for (let i = 2; i < ln.length; i += 2) {
      const mx = (ln[i] + ln[i - 2]) / 2, my = (ln[i + 1] + ln[i - 1]) / 2;
      if (mx < x0 || mx > x1 || my < y0 || my > y1) continue;
      const len = Math.hypot(ln[i] - ln[i - 2], ln[i + 1] - ln[i - 1]);
      segs.push([ln[i - 2], ln[i - 1], ln[i], ln[i + 1], len]);
      tot += len;
    }
    if (tot > 0 && (!best || tot > best.tot)) best = { segs, tot };
  }
  if (!best) return [];
  return shares.map((f) => {
    let d = f * best.tot;
    for (const [ax, ay, bx, by, len] of best.segs) {
      if (d <= len) { const u = len ? d / len : 0; return [(ax + (bx - ax) * u - vp.x0) * s, (ay + (by - ay) * u - vp.y0) * s]; }
      d -= len;
    }
    const [, , bx, by] = best.segs.at(-1);
    return [(bx - vp.x0) * s, (by - vp.y0) * s];
  });
}

const SHARES = [0.5, 0.38, 0.62, 0.25, 0.75, 0.12, 0.88];

export function placePlates(prepared, vp, Rpx, taken = [], opts = {}) {
  const items = Array.isArray(prepared) ? prepared : prepared?.items || [];
  const k = levelAt(Rpx), margin = opts.margin ?? 0;
  const cap = opts.cap ?? Math.round(8 + Rpx * 2);
  const roads = items.filter((it) => it.kind !== "rail" && it.number && CLASS_LEVEL[it.class] <= k && it.geom?.[k]);
  roads.sort((a, b) => PLATE_ORDER.indexOf(a.class) - PLATE_ORDER.indexOf(b.class) || (b.length_km || 0) - (a.length_km || 0));
  const blocked = taken.map((r) => (Array.isArray(r) ? { x: r[0], y: r[1], w: r[2] - r[0], h: r[3] - r[1] } : r));
  const out = [];
  const mKm = margin / Math.max(vp.s || 1, 1e-4);
  const vx0 = vp.x0 + mKm, vx1 = vp.x1 - mKm, vy0 = vp.y0 + mKm, vy1 = vp.y1 - mKm;
  for (const it of roads) {
    if (out.length >= cap) break;
    const b = it._boxes?.[k];
    if (b && (b[2] < vx0 || b[0] > vx1 || b[3] < vy0 || b[1] > vy1)) continue;
    const label = plateLabel(it), { w, h } = plateSize(it.class, label);
    const was = opts.keep?.get(it.id);
    const held = was && was.k === k && was.x >= vx0 - mKm / 2 && was.x <= vx1 + mKm / 2 && was.y >= vy0 - mKm / 2 && was.y <= vy1 + mKm / 2
      ? [[(was.x - vp.x0) * vp.s, (was.y - vp.y0) * vp.s]] : [];
    for (const [cx, cy] of [...held, ...anchors(it.geom[k], vp, margin, SHARES)]) {
      const p = { id: it.id, label, number: it.number, cls: it.class, x: cx - w / 2, y: cy - h / 2, w, h };
      if (blocked.some((b) => overlaps(p, b)) || out.some((b) => overlaps(p, b))) continue;
      out.push(p);
      opts.keep?.set(it.id, { k, x: vp.x0 + cx / vp.s, y: vp.y0 + cy / vp.s });
      break;
    }
  }
  return out;
}

export function drawPlates(ctx, plates, vp) {
  if (!plates.length) return;
  ctx.save();
  ctx.setTransform(vp.dpr || 1, 0, 0, vp.dpr || 1, 0, 0);
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.lineJoin = "round";
  for (const p of plates) {
    const small = p.cls === "regional" || p.cls === "national", st = plateStyle(p.cls);
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(p.x, p.y, p.w, p.h, small ? 3 : 4); else ctx.rect(p.x, p.y, p.w, p.h);
    ctx.fillStyle = st.fill;
    ctx.fill();
    ctx.lineWidth = 1;
    ctx.strokeStyle = st.stroke;
    ctx.stroke();
    ctx.font = ROAD_STYLE.plate.font.replace("{fs}", small ? 9 : 11.5);
    ctx.fillStyle = st.text;
    ctx.fillText(p.label, p.x + p.w / 2, p.y + p.h / 2 + 0.5);
  }
  ctx.restore();
}

export function plateAt(plates, sx, sy, pad = 0) {
  for (let i = plates.length - 1; i >= 0; i--) {
    const p = plates[i];
    if (sx >= p.x - pad && sx <= p.x + p.w + pad && sy >= p.y - pad && sy <= p.y + p.h + pad) return p.id;
  }
  return null;
}

export function bannerBoxes(ctx, vp, w, app, selectedCity = null, snapshot = false) {
  const st = app?.state, nation = app?.data?.nation;
  if (!st?.cities || !nation) return [];
  const view = snapshot ? null : app.cam?.view?.();
  const dx = view ? (view.x0 - vp.x0) * vp.s : 0, dy = view ? (view.y0 - vp.y0) * vp.s : 0;
  const cam = view
    ? { w: app.cam.w, h: app.cam.h, scale: app.cam.scale, toScreen: (x, y) => app.cam.toScreen(x, y) }
    : { w: vp.cssW, h: vp.cssH, scale: vp.s, toScreen: (x, y) => [(x - vp.x0) * vp.s, (y - vp.y0) * vp.s] };
  const lift = w.grid.R * vp.s > 24 ? 16 : 0;
  return bannerRects(ctx, cam, w, { ...(snapshot ? stillBanners(st, vp.cssW) : st), selectedCity, hoverCell: -1 }, nation.yields, nation)
    .map((r) => [r.x + dx - 4, r.y + dy - lift - 4, r.x + dx + r.w + 4, r.y + dy + r.h + 4]);
}

export function createRoadLayer(app, opts = {}) {
  const state = { plates: [], vp: null, prepared: null, regionalAsked: false, w: null, ctx: null, gen: 0, keep: new Map() };
  const rebuild = () => { state.prepared = prepareRoads(app.data?.roads, app.data?.roads_regional); app.invalidate?.(); };
  app.loadData("roads").then(rebuild, () => {});
  const visible = () => (opts.visible ? !!opts.visible() : true) && !!state.prepared;
  const sig = () => `${state.prepared ? state.prepared.items.length : 0}`;
  let ov = { key: "", val: "" };
  const bannerOverlap = () => {
    const cam = app.cam, v = state.vp, st = app.state, nation = app.data?.nation;
    if (!state.plates.length || !cam || !v || !state.w || !st?.cities || !nation) return "";
    if (cam.moving || st.bannerMemo?.hold) return ov.val;
    const key = `${cam.x},${cam.y},${cam.scale},${cam.w},${cam.h},${st.selectedCity?.id ?? ""},${state.gen}`;
    if (ov.key === key) return ov.val;
    state.ctx.save();
    const boxes = bannerRects(state.ctx, cam, state.w, { ...st, hoverCell: -1 }, nation.yields, nation);
    state.ctx.restore();
    const k = cam.scale / v.s, [dx, dy] = cam.toScreen(v.x0, v.y0);
    const hit = state.plates.filter((p) => {
      const x = dx + p.x * k, y = dy + p.y * k, w = p.w * k, h = p.h * k;
      return boxes.some((b) => x + 4 < b.x + b.w && b.x + 4 < x + w && y + 4 < b.y + b.h && b.y + 4 < y + h);
    }).map((p) => p.id);
    ov = { key, val: hit.join(",") };
    return ov.val;
  };
  const lines = {
    id: "roads",
    z: 55,
    visible,
    sig,
    draw(ctx, vp, w, o) {
      const Rpx = o?.Rpx ?? w.grid.R * vp.s;
      if (needsRegional(Rpx) && !state.regionalAsked) {
        state.regionalAsked = true;
        app.loadData("roads_regional").then(rebuild, () => {});
      }
      if (o?.lens) ctx.globalAlpha = 0.3;
      drawRoads(ctx, state.prepared, vp, Rpx);
    },
  };
  const plates = {
    id: "road-plates",
    z: 69,
    visible,
    sig: () => `${sig()}|${bannerOverlap()}`,
    clearsSelection: true,
    draw(ctx, vp, w, o) {
      const Rpx = o?.Rpx ?? w.grid.R * vp.s;
      state.vp = vp;
      state.w = w;
      state.ctx = ctx;
      state.gen++;
      const taken = opts.taken
        ? opts.taken(ctx, vp, w, o)
        : (vp._bannerBoxes ??= bannerBoxes(ctx, vp, w, app, o?.selectedCity, o?.snapshot));
      state.plates = placePlates(state.prepared, vp, Rpx, taken || [], { margin: 160, keep: o?.snapshot ? null : state.keep });
      if (o?.lens) ctx.globalAlpha = 0.5;
      drawPlates(ctx, state.plates, vp);
      ctx.globalAlpha = 1;
    },
    hit(x, y, Rpx, reach = 0) {
      const v = state.vp;
      const id = v ? plateAt(state.plates, (x - v.x0) * v.s, (y - v.y0) * v.s, reach) : null;
      return id == null ? null : { id };
    },
    tooltip(item) {
      const r = state.prepared?.items.find((q) => q.id === item.id);
      if (!r) return null;
      const kind = (app.data?.roads?.classes || []).find((c) => c.id === r.class);
      return `<b>${esc(r.label || r.number || r.id)}</b> <span class="muted">${esc(kind ? dataText(kind, "name") : "")}</span>`;
    },
    click(item, ev) {
      if (!opts.onOpen) return false;
      opts.onOpen(item.id, ev);
      return true;
    },
  };
  const offs = [app.registerStaticLayer(lines), app.registerStaticLayer(plates)];
  return {
    get plates() { return state.plates; },
    get vp() { return state.vp; },
    road: (id) => state.prepared?.items.find((r) => r.id === id) || null,
    dispose() { for (const off of offs) if (typeof off === "function") off(); },
  };
}
