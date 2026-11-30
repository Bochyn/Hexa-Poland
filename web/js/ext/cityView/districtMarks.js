import { drawIcon, hasIcon } from "../../icons.js";
import { dec } from "../../format.js";
import { GROUND, NAVY, SLATE_LIGHT, rgba } from "../../palette.js";
import { siteLabel } from "./districts.js";

const LABEL_RPX = 20, COLUMN_RPX = 26;
const SANS = "-apple-system, 'Segoe UI', system-ui, sans-serif";

export function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

export function hexScreen(ctx, sx, sy, r) {
  ctx.beginPath();
  for (let k = 0; k < 6; k++) {
    const a = ((60 * k - 30) * Math.PI) / 180;
    const x = sx + r * Math.cos(a), y = sy + r * Math.sin(a);
    if (k) ctx.lineTo(x, y); else ctx.moveTo(x, y);
  }
  ctx.closePath();
}

function tentMark(ctx, x, y, r) {
  const k = r * 0.5;
  ctx.beginPath();
  ctx.moveTo(x, y - k);
  ctx.lineTo(x + k * 0.95, y + k * 0.7);
  ctx.lineTo(x - k * 0.95, y + k * 0.7);
  ctx.closePath();
  ctx.fillStyle = GROUND;
  ctx.fill();
  ctx.lineWidth = Math.max(1, r * 0.06);
  ctx.strokeStyle = NAVY;
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(x, y - k * 0.1);
  ctx.lineTo(x + k * 0.32, y + k * 0.7);
  ctx.lineTo(x - k * 0.32, y + k * 0.7);
  ctx.closePath();
  ctx.fillStyle = NAVY;
  ctx.fill();
}

export const clip = (s, n) => (s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s);

const overlaps = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

const lqText = (d) => (d.lq != null ? ` ×${dec(d.lq, 1)}` : "");

function paintPlaque(ctx, d, sx, sy, r, iconDy = 0) {
  hexScreen(ctx, sx, sy, r);
  const grd = ctx.createLinearGradient(sx, sy - r, sx, sy + r);
  grd.addColorStop(0, d.color);
  grd.addColorStop(1, rgba(NAVY, 0.92));
  ctx.fillStyle = grd;
  ctx.globalAlpha = 0.92;
  ctx.fill();
  ctx.globalAlpha = 1;
  ctx.lineWidth = Math.max(1.5, r * 0.09);
  ctx.strokeStyle = NAVY;
  ctx.stroke();
  ctx.lineWidth = Math.max(1, r * 0.05);
  ctx.strokeStyle = d.approx ? rgba(SLATE_LIGHT, 0.55) : SLATE_LIGHT;
  if (d.approx) ctx.setLineDash([r * 0.3, r * 0.2]);
  ctx.stroke();
  ctx.setLineDash([]);
  const iy = sy - iconDy;
  if (!(d.icon && hasIcon(d.icon) && drawIcon(ctx, d.icon, sx, iy, r * 1.05, { bg: d.color }))) tentMark(ctx, sx, iy, r);
}

function loneItem(ctx, d, sx, sy, r, label) {
  if (!label) return { rect: { x: sx - r, y: sy - r, w: 2 * r, h: 2 * r }, paint: (c) => paintPlaque(c, d, sx, sy, r) };
  const fs = Math.round(Math.min(11, Math.max(9, r * 0.32)));
  const l1 = `${clip(d.short || "", 18)}${lqText(d)}`;
  const l2 = clip(siteLabel(d), 30);
  ctx.font = `600 ${fs}px ${SANS}`;
  const w1 = ctx.measureText(l1).width;
  ctx.font = `${fs - 1}px ${SANS}`;
  const w2 = l2 ? ctx.measureText(l2).width : 0;
  const tw = Math.max(w1, w2) + 10;
  const th = l2 ? 25 : 14;
  const ty = sy + r * 0.98 - 7;
  const rect = { x: Math.min(sx - r, sx - tw / 2), y: sy - r, w: Math.max(2 * r, tw), h: ty + th - (sy - r) };
  return {
    rect,
    paint(c) {
      paintPlaque(c, d, sx, sy, r, r * 0.08);
      roundRect(c, sx - tw / 2, ty, tw, th, 7);
      c.fillStyle = rgba(NAVY, 0.94);
      c.fill();
      c.lineWidth = 1;
      c.strokeStyle = SLATE_LIGHT;
      c.stroke();
      c.textAlign = "center";
      c.textBaseline = "middle";
      c.font = `600 ${fs}px ${SANS}`;
      c.fillStyle = GROUND;
      c.fillText(l1, sx, ty + 7.5);
      if (l2) {
        c.font = `${fs - 1}px ${SANS}`;
        c.fillStyle = SLATE_LIGHT;
        c.fillText(l2, sx, ty + 18);
      }
    },
  };
}

function columnItem(ctx, list, sx, sy, still) {
  const rowH = 17, n = list.length;
  const top = sy - 6;
  const wide = ctx.canvas.width / ctx.getTransform().a;
  const room = Math.min(360, wide / 2 - 22, still ? wide - 6 - (sx - 16) : Infinity);
  ctx.font = `600 10px ${SANS}`;
  const rows = list.map((d) => {
    let a = `${clip(d.short || "", 16)}${lqText(d)}`;
    let b = clip(siteLabel(d), 30);
    ctx.font = `600 10px ${SANS}`;
    while (a.length > 4 && 24 + ctx.measureText(a).width > room) a = clip(a, a.length - 1);
    const wa = ctx.measureText(a).width;
    ctx.font = `10px ${SANS}`;
    while (b.length > 3 && 24 + wa + 8 + ctx.measureText(b).width > room) b = clip(b, b.length - 1);
    const wb = b ? ctx.measureText(b).width + 8 : 0;
    ctx.font = `600 10px ${SANS}`;
    return { d, a, b, wa, w: 24 + wa + wb };
  });
  const W = Math.max(...rows.map((x) => x.w));
  return {
    rect: { x: sx - 16, y: top, w: W, h: n * rowH },
    paint(c) {
      c.textBaseline = "middle";
      c.textAlign = "left";
      rows.forEach((rw, i) => {
        const y = top + i * rowH + rowH / 2;
        const x0 = sx - 16;
        roundRect(c, x0, y - 7.5, W, 15, 7.5);
        c.fillStyle = rgba(NAVY, 0.94);
        c.fill();
        c.lineWidth = 1;
        c.strokeStyle = SLATE_LIGHT;
        c.stroke();
        paintPlaque(c, rw.d, x0 + 9, y, 7);
        c.font = `600 10px ${SANS}`;
        c.fillStyle = GROUND;
        c.fillText(rw.a, x0 + 19, y + 0.5);
        if (rw.b) {
          c.font = `10px ${SANS}`;
          c.fillStyle = SLATE_LIGHT;
          c.fillText(rw.b, x0 + 19 + rw.wa + 8, y + 0.5);
        }
      });
    },
  };
}

function clusterItems(list, sx, sy, Rpx) {
  const n = list.length;
  const r = Math.max(6, Math.min(13, Rpx * 0.2));
  const step = r * 2.15;
  const perRow = n <= 3 ? n : Math.ceil(n / 2);
  return list.map((d, i) => {
    const row = i < perRow ? 0 : 1;
    const inRow = row ? n - perRow : perRow;
    const col = row ? i - perRow : i;
    const x = sx + (col - (inRow - 1) / 2) * step;
    const y = sy + (n <= 3 ? 0 : (row ? 0.95 : -0.95) * r);
    return { rect: { x: x - r, y: y - r, w: 2 * r, h: 2 * r }, paint: (c) => paintPlaque(c, d, x, y, r) };
  });
}

export function districtItems(ctx, pos, placed, Rpx, lift, onScreen, avoid = null, plain = false, still = false) {
  const taken = avoid ? [avoid] : [];
  const byCell = new Map();
  for (const d of placed) {
    if (!byCell.has(d.cell)) byCell.set(d.cell, []);
    byCell.get(d.cell).push(d);
  }
  const out = [];
  for (const [cell, list] of [...byCell].sort((a, b) => b[1].length - a[1].length)) {
    const [sx, sy0] = pos(cell);
    if (!onScreen(sx, sy0, Rpx * 3)) continue;
    const build = (sy, tablet = true) => {
      if (list.length === 1) return [loneItem(ctx, list[0], sx, sy, Math.max(9, Math.min(30, Rpx * 0.42)), tablet && !plain && Rpx >= LABEL_RPX)];
      return Rpx >= COLUMN_RPX && !plain ? [columnItem(ctx, list, sx, sy, still)] : clusterItems(list, sx, sy, Rpx);
    };
    const place = (tablet, limit = Rpx * 1.6) => {
      for (const dir of [1, -1]) {
        let dy = 0;
        for (let n = 0; n < 12; n++) {
          const its = build(sy0 - lift + dy, tablet);
          const hit = its.flatMap((it) => taken.filter((o) => overlaps(it.rect, o)));
          if (!hit.length) return its;
          const top = Math.min(...its.map((it) => it.rect.y)), bottom = Math.max(...its.map((it) => it.rect.y + it.rect.h));
          dy += dir > 0 ? Math.max(...hit.map((o) => o.y + o.h)) + 3 - top : Math.min(...hit.map((o) => o.y)) - 3 - bottom;
          if (Math.abs(dy) > limit) break;
        }
      }
      return null;
    };
    const items = place(true) || (list.length === 1 ? place(false, Rpx * 3) : null) || build(sy0 - lift, false);
    taken.push(...items.map((it) => it.rect));
    out.push(...items);
  }
  return out;
}
