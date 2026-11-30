import { drawIcon, hasIcon } from "../../icons.js";
import { compact, field } from "./fmt.js";
import { css } from "../../color.js";
import { GROUND, NAVY, RED, SLATE_DEEP, SLATE_LIGHT, WHITE, rgba } from "../../palette.js";
import { LAND, resourceValue } from "./model.js";
import { clip, districtItems, roundRect } from "./districtMarks.js";
import { cityDistricts } from "./districts.js";

const SANS = "-apple-system, 'Segoe UI', system-ui, sans-serif";
const SERIF = '"Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif';
const reduced = (() => {
  try { return matchMedia("(prefers-reduced-motion: reduce)"); } catch { return { matches: false }; }
})();

function edgePath(grid, mask) {
  const p = new Path2D();
  const C = grid.corners;
  for (const i of mask) {
    const x = grid.cx(i), y = grid.cy(i);
    for (let d = 0; d < 6; d++) {
      const j = grid.neighbour(i, d);
      if (j >= 0 && mask.has(j)) continue;
      p.moveTo(x + C[d][0], y + C[d][1]);
      p.lineTo(x + C[(d + 1) % 6][0], y + C[(d + 1) % 6][1]);
    }
  }
  return p;
}

function fillPath(grid, mask) {
  const p = new Path2D();
  const C = grid.corners;
  for (const i of mask) {
    const x = grid.cx(i), y = grid.cy(i);
    p.moveTo(x + C[0][0], y + C[0][1]);
    for (let k = 1; k < 6; k++) p.lineTo(x + C[k][0], y + C[k][1]);
    p.closePath();
  }
  return p;
}

const overlaps = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

const ANIM_MS = Math.round(520 * (2 * Math.PI + Math.asin(0.2)));

export function createMapLayer(app, { focusRect = () => null } = {}) {
  let view = null;
  let focusCell = -1;
  let animT0 = 0;

  function set(model) {
    if (!model) { view = null; return; }
    const g = app.w.grid;
    if (view?.model !== model) animT0 = performance.now();
    view = { model, edge: edgePath(g, model.mask), fill: fillPath(g, model.mask) };
  }
  const animTime = () => (reduced.matches ? -1 : Math.min(ANIM_MS, Math.max(0, performance.now() - animT0)));

  const border = {
    id: "cityview-border", z: 6, space: "world", snapshot: true,
    draw(ctx, cam) {
      if (!view) return;
      const s = cam.scale;
      const col = view.model.stateRGB;
      const t = animTime();
      const pulse = t >= 0 ? 0.5 + 0.5 * Math.sin(t / 520) : 0.6;
      ctx.lineJoin = "round";
      ctx.lineCap = "round";
      ctx.fillStyle = css(col, 0.07);
      ctx.fill(view.fill);
      ctx.strokeStyle = css(col, 0.14 + 0.08 * pulse);
      ctx.lineWidth = 16 / s;
      ctx.stroke(view.edge);
      ctx.strokeStyle = css(col, 0.32 + 0.12 * pulse);
      ctx.lineWidth = 8 / s;
      ctx.stroke(view.edge);
      ctx.strokeStyle = rgba(WHITE, 0.92);
      ctx.lineWidth = 4.2 / s;
      ctx.stroke(view.edge);
      ctx.strokeStyle = RED;
      ctx.lineWidth = 2.6 / s;
      ctx.stroke(view.edge);
      ctx.strokeStyle = rgba(WHITE, 0.8);
      ctx.lineWidth = 0.9 / s;
      ctx.setLineDash([10 / s, 7 / s]);
      ctx.lineDashOffset = -((Math.max(0, t) / 1000) * 18) / s;
      ctx.stroke(view.edge);
      ctx.setLineDash([]);
      if (focusCell >= 0) {
        const g = app.w.grid;
        const x = g.cx(focusCell), y = g.cy(focusCell);
        ctx.beginPath();
        for (let k = 0; k < 6; k++) {
          const px = x + g.corners[k][0] * 0.92, py = y + g.corners[k][1] * 0.92;
          if (k) ctx.lineTo(px, py); else ctx.moveTo(px, py);
        }
        ctx.closePath();
        ctx.fillStyle = rgba(RED, 0.1 + 0.1 * pulse);
        ctx.fill();
        ctx.strokeStyle = RED;
        ctx.lineWidth = 2.5 / s;
        ctx.stroke();
      }
    },
  };

  let marksCache = { key: "", under: [], over: [] };

  function layoutMarks(ctx, cam) {
    const m = view.model;
    const g = app.w.grid;
    const Rpx = g.R * cam.scale;
    const under = [], over = [];
    if (Rpx < 7) return { under, over };
    const onScreen = (sx, sy, pad) => sx > -pad && sy > -pad && sx < cam.w + pad && sy < cam.h + pad;
    ctx.textBaseline = "middle";
    const banner = cam === app.cam ? focusRect(ctx, cam) : null;
    const push = (rect, fn, forceOver = false) => {
      if (!forceOver && banner && overlaps(rect, banner)) under.push(fn);
      else over.push(fn);
    };

    const obstacles = banner ? [{ x: banner.x - 2, y: banner.y - 2, w: banner.w + 4, h: banner.h + 4 }] : [];
    let plaques = [];
    if (Rpx >= 9) {
      const lift = Rpx >= 18 ? Rpx * 0.12 : 0;
      const list = m.inCity.length && m.city.cell != null ? [...m.placed, ...m.inCity.map((d) => ({ ...d, cell: m.city.cell }))] : m.placed;
      plaques = districtItems(ctx, (c) => cam.toScreen(g.cx(c), g.cy(c)), list, Rpx, lift, onScreen, banner, false, cam !== app.cam);
    }
    const plaqueRects = plaques.map((p) => p.rect);

    if (Rpx >= 18) {
      const full = Rpx >= 30;
      const phone = cam.w <= 700;
      let tiles = m.tiles.filter((t) => !t.isCity);
      if (phone) tiles = [...tiles].sort((a, b) => (b.residents || 0) - (a.residents || 0)).slice(0, 5);
      const taken = [];
      for (const t of tiles) {
        const [sx, sy0] = cam.toScreen(t.x, t.y);
        if (!onScreen(sx, sy0, Rpx * 1.2)) continue;
        const sy = sy0 + Rpx * (m.placed.some((d) => d.cell === t.cell) ? 0.74 : 0.56);
        const W = pillWidth(ctx, t, full), h = full ? 16 : 13;
        const rect = { x: sx - W / 2 - 2, y: sy - h / 2 - 2, w: W + 4, h: h + 4 };
        if (taken.some((o) => overlaps(o, rect)) || plaqueRects.some((o) => overlaps(o, rect))) continue;
        taken.push(rect);
        obstacles.push(rect);
        push(rect, (c) => pill(c, sx, sy, t, full));
      }
    }
    for (const p of plaques) push(p.rect, (c) => p.paint(c));
    obstacles.push(...plaqueRects);

    if (Rpx >= 14) {
      const cells = [...m.siteCells.keys()];
      if (focusCell >= 0 && m.siteCells.has(focusCell)) cells.sort((a, b) => (b === focusCell) - (a === focusCell));
      const pillH = Rpx >= 18 ? (Rpx >= 30 ? 16 : 13) : 0;
      for (const cell of cells) {
        const list = m.siteCells.get(cell);
        const [sx, sy0] = cam.toScreen(g.cx(cell), g.cy(cell));
        if (!onScreen(sx, sy0, 160)) continue;
        const top = list[0];
        const isCity = cell === m.city.cell;
        const name = clip(field(top.item, "name") || field(top.type, "name"), Rpx >= 40 ? 26 : 16);
        const val = Rpx >= 30 ? resourceValue(top.item, top.type, compact) : "";
        const more = list.length > 1 ? ` +${list.length - 1}` : "";
        const W = siteLabelWidth(ctx, name, val, more), H = 17;
        const below = sy0 + Rpx * 0.56 + (pillH ? pillH / 2 + 2 : 0) + H / 2;
        const spots = isCity
          ? [sy0 + Rpx * 0.98, sy0 + Rpx * 0.98 + H + 3]
          : [sy0 - Rpx * 0.56, sy0 - Rpx * 0.56 - H - 3, below];
        const focused = cell === focusCell;
        const boxAt = (y) => ({ x: sx - W / 2 - 2, y: y - H / 2 - 2, w: W + 4, h: H + 4 });
        let sy = spots.find((y) => !obstacles.some((o) => overlaps(o, boxAt(y))));
        if (sy == null && focused) sy = spots[0];
        if (sy == null) continue;
        const box = boxAt(sy);
        obstacles.push(box);
        const col = top.type?.color || SLATE_LIGHT;
        push(box, (c) => siteLabel(c, sx, sy, name, val, more, col, focused), focused);
      }
    }
    return { under, over };
  }

  function drawMarks(ctx, cam, pass) {
    if (!view) return;
    if (pass === "all") {
      const res = layoutMarks(ctx, cam);
      ctx.textBaseline = "middle";
      for (const fn of res.under) fn(ctx);
      for (const fn of res.over) fn(ctx);
      return;
    }
    const m = view.model;
    const key = `${cam.x},${cam.y},${cam.scale},${cam.w},${cam.h},${m.city.id},${m.placed.length},${m.inCity.length},${focusCell},${app.state.cityBadges ? 1 : 0}`;
    if (marksCache.key !== key) {
      marksCache = { key, ...layoutMarks(ctx, cam) };
    }
    ctx.textBaseline = "middle";
    const list = pass === "under" ? marksCache.under : marksCache.over;
    for (const fn of list) fn(ctx);
  }

  const live = (cam) => cam === app.cam;
  const marksUnder = {
    id: "cityview-marks", z: 8, space: "screen", snapshot: true,
    draw(ctx, cam) { drawMarks(ctx, cam, live(cam) ? "under" : "all"); },
  };
  const marksOver = {
    id: "cityview-marks-over", z: 120, space: "screen",
    draw(ctx, cam) { if (live(cam)) drawMarks(ctx, cam, "over"); },
  };

  function pillWidth(ctx, t, full) {
    const h = full ? 16 : 13;
    ctx.font = `600 ${full ? 10 : 9}px ${SANS}`;
    const resTxt = t.residents != null ? `≈${compact(t.residents)}` : "–";
    const landTxt = t.land && full ? `${Math.round(t.land.share * 100)}%` : "";
    const ic = h - 4;
    const wRes = ic + 2 + ctx.measureText(resTxt).width;
    const wLand = t.land ? ic + (landTxt ? 2 + ctx.measureText(landTxt).width : 0) : 0;
    return 8 + wRes + (t.land ? 6 : 0) + wLand;
  }

  function pill(ctx, sx, sy, t, full) {
    const h = full ? 16 : 13;
    const fs = full ? 10 : 9;
    ctx.font = `600 ${fs}px ${SANS}`;
    const resTxt = t.residents != null ? `≈${compact(t.residents)}` : "–";
    const landTxt = t.land && full ? `${Math.round(t.land.share * 100)}%` : "";
    const ic = h - 4;
    const wRes = ic + 2 + ctx.measureText(resTxt).width;
    const wLand = t.land ? ic + (landTxt ? 2 + ctx.measureText(landTxt).width : 0) : 0;
    const gap = t.land ? 6 : 0;
    const W = 8 + wRes + gap + wLand;
    const x = sx - W / 2, y = sy - h / 2;
    roundRect(ctx, x, y, W, h, h / 2);
    ctx.fillStyle = rgba(NAVY, 0.9);
    ctx.fill();
    ctx.lineWidth = 1;
    ctx.strokeStyle = SLATE_LIGHT;
    ctx.stroke();
    let px = x + 4;
    drawIcon(ctx, "pop", px + ic / 2, sy, ic, { medallion: false, color: GROUND, shadow: false });
    px += ic + 2;
    ctx.fillStyle = GROUND;
    ctx.textAlign = "left";
    ctx.fillText(resTxt, px, sy + 0.5);
    px += wRes - ic - 2 + gap;
    if (t.land) {
      const rgb = LAND_COLORS[t.land.key];
      if (t.land.icon && hasIcon(t.land.icon)) {
        drawIcon(ctx, t.land.icon, px + ic / 2, sy, ic, { medallion: false, color: rgb, shadow: false });
      } else {
        ctx.beginPath();
        ctx.arc(px + ic / 2, sy, ic * 0.32, 0, Math.PI * 2);
        ctx.fillStyle = rgb;
        ctx.fill();
      }
      if (landTxt) {
        ctx.fillStyle = rgb;
        ctx.fillText(landTxt, px + ic + 2, sy + 0.5);
      }
    }
  }

  function siteLabelWidth(ctx, name, val, more) {
    ctx.font = `bold 11px ${SERIF}`;
    const nw = ctx.measureText(name).width;
    ctx.font = `600 10px ${SANS}`;
    const vw = val ? ctx.measureText(val).width + 6 : 0;
    const mw = more ? ctx.measureText(more).width + 2 : 0;
    return 14 + nw + vw + mw + 8;
  }

  function siteLabel(ctx, sx, sy, name, val, more, color, focused) {
    ctx.font = `bold 11px ${SERIF}`;
    const nw = ctx.measureText(name).width;
    ctx.font = `600 10px ${SANS}`;
    const vw = val ? ctx.measureText(val).width + 6 : 0;
    const mw = more ? ctx.measureText(more).width + 2 : 0;
    const W = 14 + nw + vw + mw + 8, h = 17;
    const x = sx - W / 2, y = sy - h / 2;
    roundRect(ctx, x, y, W, h, 3);
    ctx.fillStyle = focused ? SLATE_DEEP : rgba(NAVY, 0.92);
    ctx.fill();
    ctx.lineWidth = focused ? 1.6 : 1;
    ctx.strokeStyle = focused ? RED : SLATE_LIGHT;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(x + 8, sy, 3.6, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.lineWidth = 1;
    ctx.strokeStyle = rgba(NAVY, 0.6);
    ctx.stroke();
    ctx.textAlign = "left";
    ctx.font = `bold 11px ${SERIF}`;
    ctx.fillStyle = WHITE;
    ctx.fillText(name, x + 14, sy + 0.5);
    ctx.font = `600 10px ${SANS}`;
    if (val) {
      ctx.fillStyle = GROUND;
      ctx.fillText(val, x + 14 + nw + 6, sy + 0.5);
    }
    if (more) {
      ctx.fillStyle = SLATE_LIGHT;
      ctx.fillText(more, x + 14 + nw + vw + 2, sy + 0.5);
    }
  }

  const LAND_COLORS = {};
  for (const g of LAND) {
    const rgb = app.w.coverRGB?.[g.cover];
    LAND_COLORS[g.key] = rgb ? css(rgb.map((v) => Math.min(255, v * 0.55 + 255 * 0.45))) : SLATE_LIGHT;
  }

  const DISTRICT_RPX = 18;
  const byDistricts = new WeakMap();
  const placedOf = (dd) => {
    let mp = byDistricts.get(dd);
    if (!mp) {
      mp = new Map();
      for (const c of app.data.cities || []) if (c.tier === "city" && dd.cities?.[c.id]) mp.set(c.id, cityDistricts(dd, null, c.id).filter((d) => d.cell != null));
      byDistricts.set(dd, mp);
    }
    return mp;
  };
  const mainDistricts = {
    id: "cityview-districts-main", z: 8, space: "screen",
    draw(ctx, cam) {
      const dd = app.data.districts;
      const g = app.w.grid;
      const Rpx = g.R * cam.scale;
      if (view || Rpx < DISTRICT_RPX || !dd?.cities) return;
      const onScreen = (sx, sy, pad) => sx > -pad && sy > -pad && sx < cam.w + pad && sy < cam.h + pad;
      const pos = (c) => cam.toScreen(g.cx(c), g.cy(c));
      for (const all of placedOf(dd).values()) {
        const list = all.filter((d) => { const [sx, sy] = pos(d.cell); return onScreen(sx, sy, Rpx * 3); });
        if (!list.length) continue;
        for (const it of districtItems(ctx, pos, list, Rpx, Rpx * 0.12, onScreen, null, true)) it.paint(ctx);
      }
    },
  };

  const offs = [
    app.registerOverlay(border),
    app.registerOverlay(marksUnder),
    app.registerOverlay(marksOver),
    app.registerOverlay(mainDistricts),
  ];
  return {
    set,
    focus(cell) {
      if (cell === focusCell) return;
      focusCell = cell ?? -1;
      app.requestDraw();
    },
    landColor: (key) => LAND_COLORS[key],
    dispose() { offs.forEach((f) => f()); },
    animates: () => !reduced.matches && !!view && performance.now() - animT0 < ANIM_MS,
  };
}
