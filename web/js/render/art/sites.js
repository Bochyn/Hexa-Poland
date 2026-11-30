import { bucketPx, deviceScale, getSprite, drawSprite, makePattern } from "./sprites.js";
import { GROUND, NAVY, SLATE, SLATE_LIGHT, muted, rgba } from "../../palette.js";

const TAU = Math.PI * 2;

function stamp(ctx, key, x, y, size, box, paint) {
  const k = size / 2;
  const upx = bucketPx(deviceScale(ctx) * k, { min: 3, max: 220 });
  const spr = getSprite(key, upx, box, paint);
  drawSprite(ctx, spr, x, y, k);
}

function ink(g, upx, wPx = 1.1, col = "rgba(107,138,146,.92)") {
  g.lineWidth = wPx / upx;
  g.strokeStyle = col;
  g.stroke();
}

function groundShadow(g, y = 0.72, rx = 0.95, ry = 0.24, a = 0.3) {
  g.fillStyle = `rgba(107,138,146,${a})`;
  g.beginPath();
  g.ellipse(0, y, rx, ry, 0, 0, TAU);
  g.fill();
}

function star(g, x, y, r, n = 5, inner = 0.45, rot = -Math.PI / 2) {
  for (let k = 0; k < n * 2; k++) {
    const a = rot + (k * Math.PI) / n;
    const rr = k % 2 ? r * inner : r;
    k ? g.lineTo(x + rr * Math.cos(a), y + rr * Math.sin(a)) : g.moveTo(x + rr * Math.cos(a), y + rr * Math.sin(a));
  }
  g.closePath();
}

function flag(g, upx, x, y, h, col) {
  g.strokeStyle = "#708d95";
  g.lineWidth = Math.max(1 / upx, 0.05);
  g.beginPath();
  g.moveTo(x, y); g.lineTo(x, y - h);
  g.stroke();
  g.fillStyle = col;
  g.beginPath();
  g.moveTo(x, y - h); g.quadraticCurveTo(x + 0.22, y - h - 0.05, x + 0.4, y - h + 0.05);
  g.lineTo(x + 0.4, y - h + 0.25); g.quadraticCurveTo(x + 0.22, y - h + 0.18, x, y - h + 0.22);
  g.closePath();
  g.fill();
  ink(g, upx, 0.8);
}

export const FORT_KINDS = {
  army: { name: "Army", wall: "#aebabd", accent: muted("#5f6b3a"), flag: "#c1c7c9", pad: rgba(muted("#5f6b3a"), .72) },
  navy: { name: "Navy", wall: "#b5bfc1", accent: muted("#22406a"), flag: "#d6d6d6", pad: rgba(muted("#22406a"), .62) },
  air: { name: "Air Force & Space Force", wall: "#c3c8ca", accent: muted("#3a6aa8"), flag: "#c5cacb", pad: rgba(muted("#3a6aa8"), .55) },
  marines: { name: "Marine Corps", wall: "#afbbbd", accent: muted("#8a2a2a"), flag: "#c3c8ca", pad: rgba(muted("#8a2a2a"), .6) },
  guard: { name: "Army National Guard", wall: "#b5bec1", accent: muted("#6a6a52"), flag: "#c9cdce", pad: rgba(muted("#6a6a52"), .55) },
  air_guard: { name: "Air National Guard", wall: "#bdc4c6", accent: muted("#5a6a7a"), flag: "#cacecf", pad: rgba(muted("#5a6a7a"), .55) },
  reserve: { name: "Reserve", wall: "#b3bdc0", accent: muted("#6a6258"), flag: "#d0d2d2", pad: rgba(muted("#6a6258"), .5) },
  heli: { name: "Landing site", wall: "#bdc5c6", accent: muted("#3f5f7a"), flag: "#d6d6d6", pad: rgba(muted("#3f5f7a"), .55) },
  wot: { name: "Territorial Defence", wall: "#b6bfc1", accent: muted("#5f7040"), flag: "#cbcecf", pad: rgba(muted("#5f7040"), .6) },
  other: { name: "Defense agency", wall: "#b5bfc1", accent: muted("#4a4a5a"), flag: "#d1d2d3", pad: rgba(muted("#4a4a5a"), .5) },
};

export function fortGlyph(kind) {
  switch (kind) {
    case "garrison": return "army";
    case "airfield": return "air";
    case "landing_site": return "heli";
    case "wot_unit": return "wot";
    default: return "other";
  }
}

export function drawFort(ctx, kind, x, y, size, { tier = "base", joint = false, muted = false, coastal = true, airfield = false } = {}) {
  const air = airfield && (kind === "navy" || kind === "marines") ? 1 : 0;
  const sea = kind === "navy" && coastal && !air ? 1 : 0;
  const key = `site:fort:${kind}:${tier}:${joint ? 1 : 0}:${muted ? 1 : 0}:${sea}:${air}`;
  stamp(ctx, key, x, y, size, { x0: -1.25, y0: -1.35, x1: 1.25, y1: 1.15 }, (g, upx) => paintFort(g, upx, kind, tier, joint, muted, !!sea, !!air));
}

function paintFort(g, upx, kind, tier, joint, muted, sea, air = false) {
  const pal = FORT_KINDS[kind] || FORT_KINDS.other;
  const small = tier === "site";
  const k = small ? 0.72 : 1;
  if (muted) g.globalAlpha = 0.85;
  groundShadow(g, 0.62, 1.0 * k, 0.26 * k);
  g.beginPath();
  g.ellipse(0, 0.42, 1.04 * k, 0.4 * k, 0, 0, TAU);
  g.fillStyle = pal.pad;
  g.fill();
  ink(g, upx, 0.9, "rgba(107,138,146,.55)");
  if (joint) {
    g.beginPath();
    g.ellipse(0, 0.45, 1.08 * k, 0.42 * k, 0, 0, TAU);
    g.lineWidth = Math.max(1.6 / upx, 0.1);
    g.strokeStyle = "#cacdce";
    g.stroke();
    ink(g, upx, 0.7, "rgba(119,146,154,.8)");
  }
  g.save();
  g.scale(k, k);
  if (air) paintAirBase(g, upx / k, pal, tier, "anchor");
  else if (kind === "army" || kind === "other") paintStarFort(g, upx / k, pal, tier);
  else if (kind === "navy") paintNavalFort(g, upx / k, pal, tier, sea);
  else if (kind === "air" || kind === "air_guard") paintAirBase(g, upx / k, pal, tier);
  else if (kind === "heli") paintHelipad(g, upx / k, pal, tier);
  else if (kind === "marines") paintPalisade(g, upx / k, pal, tier, true);
  else paintPalisade(g, upx / k, pal, tier, false);
  g.restore();
  g.globalAlpha = 1;
}

function paintStarFort(g, upx, pal, tier) {
  g.save();
  g.translate(0, 0.25);
  g.scale(1, 0.62);
  g.beginPath();
  star(g, 0, 0, 1.0, 5, 0.62, -Math.PI / 2);
  g.fillStyle = "#8fa4a9";
  g.fill();
  g.restore();
  g.save();
  g.translate(0, 0.12);
  g.scale(1, 0.62);
  g.beginPath();
  star(g, 0, 0, 1.0, 5, 0.62, -Math.PI / 2);
  g.fillStyle = pal.wall;
  g.fill();
  ink(g, upx / 0.62 * 0.8, 1.1);
  g.beginPath();
  star(g, 0, 0, 0.6, 5, 0.7, -Math.PI / 2);
  g.fillStyle = "#b9c1c3";
  g.fill();
  g.restore();
  g.fillStyle = pal.accent;
  for (const [bx, by] of [[-0.3, 0.02], [0.08, 0.18]]) {
    g.beginPath();
    g.rect(bx, by - 0.14, 0.26, 0.14);
    g.fill();
    ink(g, upx, 0.8);
  }
  if (tier === "major") {
    g.fillStyle = pal.wall;
    g.beginPath();
    g.rect(-0.18, -0.42, 0.36, 0.42);
    g.fill();
    ink(g, upx, 1);
    g.fillStyle = "#728f96";
    for (let c = 0; c < 3; c++) g.fillRect(-0.18 + c * 0.14, -0.5, 0.08, 0.08);
    flag(g, upx, 0, -0.5, 0.7, pal.flag);
  } else {
    flag(g, upx, 0.05, 0.0, 0.62, pal.flag);
  }
}

function paintNavalFort(g, upx, pal, tier, sea) {
  g.fillStyle = sea ? "#97a9ae" : "#a7b4b8";
  g.beginPath();
  g.moveTo(-1.1, 0.5); g.lineTo(1.1, 0.5); g.lineTo(1.0, 0.95); g.lineTo(-1.0, 0.95); g.closePath();
  g.fill();
  g.fillStyle = pal.wall;
  g.beginPath();
  g.moveTo(-1.0, 0.52); g.lineTo(-0.9, 0.12); g.lineTo(0.9, 0.12); g.lineTo(1.0, 0.52); g.closePath();
  g.fill();
  ink(g, upx, 1);
  g.strokeStyle = "rgba(109,139,147,.45)";
  g.lineWidth = 0.8 / upx;
  g.beginPath();
  g.moveTo(-0.95, 0.32); g.lineTo(0.95, 0.32);
  for (let x = -0.7; x < 0.9; x += 0.3) { g.moveTo(x, 0.12); g.lineTo(x, 0.32); g.moveTo(x + 0.15, 0.32); g.lineTo(x + 0.15, 0.52); }
  g.stroke();
  g.fillStyle = "#d2d3d4";
  g.beginPath();
  g.rect(-0.8, -0.28, 0.7, 0.4);
  g.fill();
  ink(g, upx, 1);
  g.fillStyle = pal.accent;
  g.beginPath();
  g.moveTo(-0.86, -0.26); g.lineTo(-0.45, -0.56); g.lineTo(-0.04, -0.26); g.closePath();
  g.fill();
  ink(g, upx, 1);
  g.beginPath();
  g.arc(0.42, -0.18, 0.34, 0, TAU);
  g.fillStyle = pal.accent;
  g.fill();
  ink(g, upx, 1);
  g.strokeStyle = "#d6d6d6";
  g.lineWidth = Math.max(1.2 / upx, 0.06);
  g.beginPath();
  g.moveTo(0.42, -0.4); g.lineTo(0.42, 0.04);
  g.moveTo(0.3, -0.3); g.lineTo(0.54, -0.3);
  g.moveTo(0.24, -0.08); g.quadraticCurveTo(0.42, 0.12, 0.6, -0.08);
  g.stroke();
  g.beginPath();
  g.arc(0.42, -0.44, 0.05, 0, TAU);
  g.stroke();
  if (tier === "major" && sea) {
    g.fillStyle = "#99aaaf";
    g.beginPath();
    g.moveTo(-0.95, 0.6); g.lineTo(0.75, 0.6); g.lineTo(0.95, 0.56); g.lineTo(0.7, 0.8); g.lineTo(-0.85, 0.8); g.closePath();
    g.fill();
    ink(g, upx, 0.9);
    g.fillStyle = "#acb8bb";
    g.beginPath();
    g.rect(-0.35, 0.46, 0.4, 0.14); g.rect(-0.2, 0.36, 0.14, 0.1);
    g.fill();
    ink(g, upx, 0.8);
    flag(g, upx, 0.86, 0.12, 0.6, pal.flag);
  }
}

function paintAirBase(g, upx, pal, tier, emblem = "star") {
  g.save();
  g.translate(0, 0.42);
  g.rotate(-0.12);
  g.fillStyle = "#899fa5";
  g.beginPath();
  g.rect(-1.05, -0.11, 2.1, 0.22);
  g.fill();
  ink(g, upx, 0.9);
  g.strokeStyle = "#d6d6d6";
  g.lineWidth = 0.9 / upx;
  g.setLineDash([0.14, 0.1]);
  g.beginPath();
  g.moveTo(-0.85, 0); g.lineTo(0.85, 0);
  g.stroke();
  g.setLineDash([]);
  g.restore();
  g.fillStyle = pal.wall;
  g.beginPath();
  g.moveTo(-0.95, 0.2); g.lineTo(-0.95, -0.05); g.bezierCurveTo(-0.9, -0.52, -0.1, -0.52, -0.05, -0.05); g.lineTo(-0.05, 0.2);
  g.closePath();
  g.fill();
  ink(g, upx, 1);
  g.fillStyle = "#78939a";
  g.beginPath();
  g.rect(-0.72, -0.04, 0.44, 0.24);
  g.fill();
  g.fillStyle = pal.accent;
  g.beginPath();
  g.moveTo(0.05, -0.3); g.lineTo(0.98, -0.42); g.lineTo(0.9, -0.28); g.lineTo(0.55, -0.16); g.lineTo(0.05, -0.16); g.closePath();
  g.fill();
  ink(g, upx, 0.9);
  g.beginPath();
  g.arc(0.42, -0.24, 0.24, 0, TAU);
  g.fillStyle = "#d6d6d6";
  g.fill();
  ink(g, upx, 0.9);
  if (emblem === "anchor") {
    g.strokeStyle = pal.accent;
    g.lineWidth = Math.max(1.2 / upx, 0.045);
    g.lineCap = "round";
    g.beginPath();
    g.moveTo(0.42, -0.38); g.lineTo(0.42, -0.1);
    g.moveTo(0.34, -0.31); g.lineTo(0.5, -0.31);
    g.moveTo(0.3, -0.18); g.quadraticCurveTo(0.42, -0.04, 0.54, -0.18);
    g.stroke();
    g.lineCap = "butt";
  } else {
    g.beginPath();
    star(g, 0.42, -0.24, 0.17, 5, 0.42);
    g.fillStyle = pal.accent;
    g.fill();
  }
  if (tier === "major") {
    g.save();
    g.translate(0.55, 0.18);
    g.rotate(-0.2);
    g.fillStyle = "#ced0d1";
    g.beginPath();
    g.moveTo(0.38, 0); g.lineTo(-0.3, -0.05); g.lineTo(-0.1, -0.3); g.lineTo(-0.2, -0.3); g.lineTo(-0.42, -0.05);
    g.lineTo(-0.5, -0.14); g.lineTo(-0.56, -0.14); g.lineTo(-0.5, 0); g.lineTo(-0.56, 0.14); g.lineTo(-0.5, 0.14);
    g.lineTo(-0.42, 0.05); g.lineTo(-0.2, 0.3); g.lineTo(-0.1, 0.3); g.lineTo(-0.3, 0.05); g.closePath();
    g.fill();
    ink(g, upx, 0.8);
    g.restore();
  }
}

function paintHelipad(g, upx, pal, tier) {
  g.save();
  g.translate(0, 0.2);
  g.scale(1, 0.62);
  g.beginPath();
  g.arc(0, 0, 0.78, 0, TAU);
  g.fillStyle = "#96a9ad";
  g.fill();
  ink(g, upx / 0.62 * 0.8, 1);
  g.beginPath();
  g.arc(0, 0, 0.62, 0, TAU);
  g.lineWidth = Math.max(1.2 / upx, 0.05) / 0.62;
  g.strokeStyle = "#d6d6d6";
  g.stroke();
  g.restore();
  g.strokeStyle = "#d6d6d6";
  g.lineCap = "butt";
  g.lineWidth = Math.max(1.6 / upx, 0.11);
  g.beginPath();
  g.moveTo(-0.22, -0.02); g.lineTo(-0.22, 0.4);
  g.moveTo(0.22, -0.02); g.lineTo(0.22, 0.4);
  g.moveTo(-0.22, 0.19); g.lineTo(0.22, 0.19);
  g.stroke();
  g.strokeStyle = "#708d95";
  g.lineWidth = Math.max(1 / upx, 0.05);
  g.beginPath();
  g.moveTo(0.72, 0.3); g.lineTo(0.72, -0.5);
  g.stroke();
  g.fillStyle = tier === "major" ? pal.accent : "#acb8bb";
  g.beginPath();
  g.moveTo(0.72, -0.5); g.lineTo(1.05, -0.42); g.lineTo(1.05, -0.26); g.lineTo(0.72, -0.3); g.closePath();
  g.fill();
  ink(g, upx, 0.8);
}

function paintPalisade(g, upx, pal, tier, chevron) {
  g.save();
  g.translate(0, 0.25);
  g.scale(1, 0.5);
  g.beginPath();
  g.arc(0, 0, 0.92, 0, TAU);
  g.fillStyle = "#9cadb1";
  g.fill();
  ink(g, upx / 0.5 * 0.7, 1);
  g.beginPath();
  g.arc(0, -0.1, 0.72, 0, TAU);
  g.fillStyle = "#b7c0c2";
  g.fill();
  g.restore();
  g.fillStyle = "#869da3";
  for (let a = 0.15; a < Math.PI - 0.1; a += 0.22) {
    const sx = Math.cos(a) * 0.92, sy = 0.25 + Math.sin(a) * 0.46;
    g.beginPath();
    g.moveTo(sx - 0.05, sy); g.lineTo(sx - 0.05, sy - 0.2); g.lineTo(sx, sy - 0.27); g.lineTo(sx + 0.05, sy - 0.2); g.lineTo(sx + 0.05, sy);
    g.closePath();
    g.fill();
  }
  g.fillStyle = pal.wall;
  g.beginPath();
  g.rect(-0.32, -0.25, 0.64, 0.42);
  g.fill();
  ink(g, upx, 1);
  g.fillStyle = pal.accent;
  g.beginPath();
  g.moveTo(-0.4, -0.22); g.lineTo(0, -0.52); g.lineTo(0.4, -0.22); g.closePath();
  g.fill();
  ink(g, upx, 1);
  g.fillStyle = "#6b8a92";
  g.fillRect(-0.07, -0.05, 0.14, 0.22);
  if (chevron) {
    g.strokeStyle = "#708d95";
    g.lineWidth = Math.max(1 / upx, 0.05);
    g.beginPath(); g.moveTo(0.6, 0.2); g.lineTo(0.6, -0.75); g.stroke();
    g.fillStyle = pal.accent;
    g.beginPath();
    g.moveTo(0.6, -0.75); g.lineTo(1.02, -0.75); g.lineTo(1.02, -0.28); g.lineTo(0.81, -0.4); g.lineTo(0.6, -0.28); g.closePath();
    g.fill();
    ink(g, upx, 0.8);
    g.strokeStyle = pal.flag;
    g.lineWidth = Math.max(1.2 / upx, 0.06);
    g.beginPath(); g.moveTo(0.66, -0.62); g.lineTo(0.81, -0.52); g.lineTo(0.96, -0.62); g.stroke();
  } else {
    flag(g, upx, 0.55, 0.15, tier === "major" ? 0.85 : 0.65, pal.flag);
  }
}

export function prepareCellSet(w, cells) {
  const { grid } = w;
  const set = new Set(cells);
  const path = new Path2D(), edges = new Path2D();
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  const C = grid.corners;
  for (const i of set) {
    const x = grid.cx(i), y = grid.cy(i);
    path.moveTo(x + C[0][0], y + C[0][1]);
    for (let k = 1; k < 6; k++) path.lineTo(x + C[k][0], y + C[k][1]);
    path.closePath();
    for (let d = 0; d < 6; d++) {
      const j = grid.neighbour(i, d);
      if (j >= 0 && set.has(j)) continue;
      edges.moveTo(x + C[d][0], y + C[d][1]);
      edges.lineTo(x + C[(d + 1) % 6][0], y + C[(d + 1) % 6][1]);
    }
    x0 = Math.min(x0, x - grid.R); y0 = Math.min(y0, y - grid.R);
    x1 = Math.max(x1, x + grid.R); y1 = Math.max(y1, y + grid.R);
  }
  return { path, edges, bbox: [x0, y0, x1, y1], cells: set };
}

export function prepareOutline(rings) {
  const path = new Path2D();
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const ring of rings || []) {
    ring.forEach(([x, y], k) => {
      k ? path.lineTo(x, y) : path.moveTo(x, y);
      x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y);
    });
    path.closePath();
  }
  return { path, edges: path, bbox: [x0, y0, x1, y1] };
}

const inView = (b, vp, pad) => !(b[2] < vp.x0 - pad || b[0] > vp.x1 + pad || b[3] < vp.y0 - pad || b[1] > vp.y1 + pad);

function hatchPattern(ctx, dpr, s) {
  const p = makePattern(ctx, "site:hatch", 10, dpr, (g, n) => {
    g.strokeStyle = "rgba(118,146,153,.55)";
    g.lineWidth = 1.6;
    g.lineCap = "butt";
    for (const o of [-n, 0, n]) {
      g.beginPath();
      g.moveTo(o, n); g.lineTo(o + n, 0);
      g.stroke();
    }
  });
  try { p.setTransform(new DOMMatrix().scale(1 / s)); } catch {  }
  return p;
}

export function drawRestricted(ctx, sets, vp, o) {
  const s = vp.s;
  const pad = 2 * (o.Rpx / s);
  const vis = sets.filter((st) => inView(st.bbox, vp, pad));
  if (!vis.length) return;
  ctx.fillStyle = "rgba(135,158,164,.12)";
  for (const st of vis) ctx.fill(st.path);
  if (o.Rpx >= 5) {
    ctx.fillStyle = hatchPattern(ctx, vp.dpr, s);
    for (const st of vis) ctx.fill(st.path);
  }
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.strokeStyle = "rgba(107,138,146,.45)";
  ctx.lineWidth = Math.max(1.6, Math.min(3.4, o.Rpx * 0.1)) / s;
  for (const st of vis) ctx.stroke(st.edges);
  ctx.strokeStyle = "rgba(159,175,179,.9)";
  ctx.lineWidth = Math.max(1, Math.min(2.2, o.Rpx * 0.06)) / s;
  ctx.setLineDash([5 / s, 3.5 / s]);
  for (const st of vis) ctx.stroke(st.edges);
  ctx.setLineDash([]);
}

export function drawProtected(ctx, sets, vp, o) {
  const s = vp.s;
  const pad = 2 * (o.Rpx / s);
  const vis = sets.filter((st) => inView(st.bbox, vp, pad));
  if (!vis.length) return;
  ctx.fillStyle = "rgba(166,180,184,.14)";
  for (const st of vis) ctx.fill(st.path);
  ctx.lineCap = "round";
  ctx.strokeStyle = "rgba(107,138,146,.35)";
  ctx.lineWidth = Math.max(1.4, Math.min(3, o.Rpx * 0.09)) / s;
  for (const st of vis) ctx.stroke(st.edges);
  ctx.strokeStyle = "rgba(206,208,209,.9)";
  ctx.lineWidth = Math.max(1, Math.min(2.2, o.Rpx * 0.06)) / s;
  ctx.setLineDash([0.1 / s, 4 / s]);
  ctx.lineWidth = Math.max(1.8, Math.min(3.2, o.Rpx * 0.08)) / s;
  for (const st of vis) ctx.stroke(st.edges);
  ctx.setLineDash([]);
}

export const WONDER_KINDS = {
  natural: { name: "Natural wonder", ring: muted("#8fd07a"), base: muted("#3f6a34"), icon: "w-park" },
  university: { name: "Great university", ring: muted("#8fb8ec"), base: muted("#2c4a78"), icon: "w-university" },
  landmark: { name: "Landmark", ring: muted("#B7CCD2"), base: muted("#3F5560"), icon: "w-landmark" },
  memorial: { name: "Memorial site", ring: SLATE_LIGHT, base: SLATE, icon: "w-landmark" },
};

export const WONDER_MOTIFS = {
  natural: ["peak", "canyon", "forest", "desert", "coast", "bridge", "dam", "obelisk"],
  university: ["hall", "redhall", "spire"],
  landmark: ["gantry", "mound", "brickhall", "rotunda", "quarter", "dam", "obelisk", "memorial"],
};
export const MOTIF_LABELS = {
  peak: "Snow peak", canyon: "Canyon", forest: "Forest", desert: "Dunes", coast: "Coast & lighthouse",
  bridge: "Bridge", dam: "Dam", obelisk: "Obelisk", hall: "Domed hall", redhall: "Domed hall (red)",
  spire: "Bell tower", gantry: "Headframe", mound: "Earth mound",
  brickhall: "Brick hall", rotunda: "Rotunda", quarter: "Old quarter",
  memorial: "Memorial arch",
  wawel: "Wawel", warszawa: "Old Town", wieliczka: "Salt mine", malbork: "Malbork", hala: "Centennial Hall", tatry: "Tatra tarn",
};
const FALLBACK = { natural: ["peak", "forest", "canyon"], university: ["hall", "redhall", "spire"], landmark: ["obelisk", "memorial", "rotunda"] };

export function drawWonder(ctx, kind, x, y, size, { variant = 0, rank = null, motif = null } = {}) {
  if (kind === "memorial") {
    stamp(ctx, "site:memorial", x, y, size, { x0: -1.0, y0: -1.2, x1: 1.0, y1: 1.0 }, (g, upx) => paintMemorial(g, upx));
    return;
  }
  const fb = FALLBACK[kind] || FALLBACK.landmark;
  const mo = motif && MOTIF_LABELS[motif] ? motif : fb[((variant % 3) + 3) % 3];
  const top = rank != null && rank <= 3 ? 1 : 0;
  stamp(ctx, `site:wonder:${kind}:${mo}:${top}`, x, y, size, { x0: -1.2, y0: -1.45, x1: 1.2, y1: 1.1 }, (g, upx) => paintWonder(g, upx, kind, mo, top));
}

function paintMemorial(g, upx) {
  groundShadow(g, 0.66, 0.95, 0.26, 0.3);
  g.beginPath();
  g.ellipse(0, 0.5, 0.92, 0.3, 0, 0, TAU);
  g.fillStyle = "#97a9ae";
  g.fill();
  ink(g, upx, 0.9, "rgba(107,138,146,.8)");
  g.beginPath();
  g.moveTo(-0.34, 0.42); g.lineTo(-0.34, -0.62); g.lineTo(-0.2, -0.82); g.lineTo(0.2, -0.82); g.lineTo(0.34, -0.62); g.lineTo(0.34, 0.42);
  g.closePath();
  const gr = g.createLinearGradient(-0.34, 0, 0.34, 0);
  gr.addColorStop(0, "#b6bfc1");
  gr.addColorStop(1, "#9eaeb3");
  g.fillStyle = gr;
  g.fill();
  ink(g, upx, 1, "rgba(107,138,146,.85)");
  g.strokeStyle = "rgba(108,139,147,.45)";
  g.lineWidth = Math.max(0.9 / upx, 0.03);
  g.beginPath();
  g.moveTo(-0.18, -0.46); g.lineTo(0.18, -0.46);
  g.moveTo(-0.18, -0.3); g.lineTo(0.18, -0.3);
  g.moveTo(-0.18, -0.14); g.lineTo(0.1, -0.14);
  g.stroke();
  g.fillStyle = "#aab7ba";
  g.beginPath();
  g.rect(0.42, 0.14, 0.26, 0.3);
  g.fill();
  ink(g, upx, 0.8, "rgba(107,138,146,.8)");
  g.beginPath();
  g.moveTo(0.55, -0.12); g.quadraticCurveTo(0.7, 0.04, 0.55, 0.14); g.quadraticCurveTo(0.4, 0.04, 0.55, -0.12);
  g.fillStyle = "#d6d6d6";
  g.fill();
  ink(g, upx, 0.6, "rgba(107,138,146,.7)");
}

function plinth(g, upx, pal, top) {
  groundShadow(g, 0.66, 1.05, 0.3, 0.35);
  g.fillStyle = "#829aa0";
  g.beginPath();
  g.ellipse(0, 0.5, 0.98, 0.34, 0, 0, Math.PI);
  g.lineTo(-0.98, 0.36);
  g.ellipse(0, 0.36, 0.98, 0.34, 0, Math.PI, 0, true);
  g.closePath();
  g.fill();
  ink(g, upx, 1);
  g.beginPath();
  g.ellipse(0, 0.36, 0.98, 0.34, 0, 0, TAU);
  g.fillStyle = pal.base;
  g.fill();
  g.lineWidth = Math.max(1.6 / upx, top ? 0.09 : 0.06);
  g.strokeStyle = top ? "#d2d3d3" : "#b8c1c3";
  g.stroke();
  ink(g, upx, 0.7, "rgba(107,138,146,.8)");
}

function paintWonder(g, upx, kind, motif, top) {
  const pal = WONDER_KINDS[kind] || WONDER_KINDS.landmark;
  plinth(g, upx, pal, top);
  (MOTIF_PAINT[motif] || MOTIF_PAINT.obelisk)(g, upx);
  if (top) {
    g.beginPath();
    star(g, 0.82, -1.18, 0.2, 5, 0.45);
    g.fillStyle = "#d2d3d3";
    g.fill();
    ink(g, upx, 0.8, "rgba(109,140,148,.9)");
  }
}

function pine(g, upx, x, y, h, col = "#80999f") {
  g.fillStyle = col;
  g.beginPath();
  g.moveTo(x, y - h); g.lineTo(x + h * 0.32, y - h * 0.35); g.lineTo(x + h * 0.18, y - h * 0.35); g.lineTo(x + h * 0.38, y);
  g.lineTo(x - h * 0.38, y); g.lineTo(x - h * 0.18, y - h * 0.35); g.lineTo(x - h * 0.32, y - h * 0.35); g.closePath();
  g.fill();
  ink(g, upx, 0.8);
}

function paintPeak(g, upx) {
  g.fillStyle = "#a2b1b5";
  g.beginPath();
  g.moveTo(-0.92, 0.36); g.lineTo(-0.3, -0.85); g.lineTo(-0.05, -0.45); g.lineTo(0.2, -1.05); g.lineTo(0.92, 0.36); g.closePath();
  g.fill();
  ink(g, upx, 1.1);
  g.fillStyle = "rgba(107,138,146,.18)";
  g.beginPath();
  g.moveTo(0.2, -1.05); g.lineTo(0.92, 0.36); g.lineTo(0.3, 0.36); g.lineTo(0.35, -0.4); g.closePath();
  g.fill();
  g.fillStyle = "#d6d6d6";
  g.beginPath();
  g.moveTo(0.2, -1.05); g.lineTo(0.42, -0.62); g.lineTo(0.3, -0.68); g.lineTo(0.18, -0.58); g.lineTo(0.06, -0.7); g.closePath();
  g.moveTo(-0.3, -0.85); g.lineTo(-0.16, -0.58); g.lineTo(-0.28, -0.63); g.lineTo(-0.4, -0.62); g.closePath();
  g.fill();
  g.fillStyle = "#d6d6d6";
  g.beginPath();
  g.moveTo(-0.08, -0.35); g.lineTo(0.06, -0.35); g.lineTo(0.12, 0.3); g.lineTo(-0.12, 0.3); g.closePath();
  g.fill();
  g.fillStyle = "#afbabd";
  g.beginPath();
  g.ellipse(0, 0.36, 0.32, 0.1, 0, 0, TAU);
  g.fill();
  pine(g, upx, -0.62, 0.42, 0.52);
  pine(g, upx, -0.38, 0.48, 0.4, "#889ea4");
  pine(g, upx, 0.6, 0.44, 0.5);
}

function paintUniversity(g, upx, v) {
  const stone = "#d6d6d6", shade = "#c3c8ca", roof = v === 1 ? "#849ca2" : v === 2 ? "#90a5aa" : "#8ea3a8";
  g.fillStyle = stone;
  g.beginPath();
  g.rect(-0.82, -0.2, 1.3, 0.56);
  g.fill();
  ink(g, upx, 1);
  g.fillStyle = shade;
  for (let c = 0; c < 5; c++) g.fillRect(-0.68 + c * 0.24, -0.08, 0.08, 0.42);
  g.fillStyle = stone;
  g.beginPath();
  g.moveTo(-0.9, -0.18); g.lineTo(-0.17, -0.52); g.lineTo(0.56, -0.18); g.closePath();
  g.fill();
  ink(g, upx, 1);
  g.fillStyle = roof;
  g.beginPath();
  g.moveTo(-0.48, -0.42); g.bezierCurveTo(-0.46, -0.95, 0.12, -0.95, 0.14, -0.42); g.closePath();
  g.fill();
  ink(g, upx, 1);
  g.fillStyle = "#d2d3d3";
  g.beginPath(); g.arc(-0.17, -0.86, 0.06, 0, TAU); g.fill();
  g.fillStyle = stone;
  g.beginPath();
  g.rect(0.52, -0.82, 0.3, 1.18);
  g.fill();
  ink(g, upx, 1);
  g.fillStyle = roof;
  g.beginPath();
  g.moveTo(0.48, -0.8); g.lineTo(0.67, -1.22); g.lineTo(0.86, -0.8); g.closePath();
  g.fill();
  ink(g, upx, 1);
  g.beginPath(); g.arc(0.67, -0.6, 0.09, 0, TAU);
  g.fillStyle = "#d6d6d6"; g.fill(); ink(g, upx, 0.8);
  g.fillStyle = "#718e96";
  g.fillRect(0.62, -0.38, 0.1, 0.16);
  g.fillStyle = "#cbcecf";
  g.fillRect(-0.86, 0.32, 1.38, 0.08);
}

function paintLandmark(g, upx, v) {
  const stone = "#d6d6d6";
  if (v === 1) {
    g.fillStyle = stone;
    g.beginPath();
    g.moveTo(-0.7, 0.36); g.lineTo(-0.7, -0.72); g.lineTo(0.7, -0.72); g.lineTo(0.7, 0.36);
    g.lineTo(0.3, 0.36); g.lineTo(0.3, -0.1); g.bezierCurveTo(0.3, -0.46, -0.3, -0.46, -0.3, -0.1); g.lineTo(-0.3, 0.36);
    g.closePath();
    g.fill();
    ink(g, upx, 1.1);
    g.fillStyle = "#cccfd0";
    g.fillRect(-0.76, -0.86, 1.52, 0.16);
    g.strokeStyle = "rgba(107,138,146,.9)";
    g.lineWidth = 1 / upx;
    g.strokeRect(-0.76, -0.86, 1.52, 0.16);
  } else if (v === 2) {
    g.fillStyle = stone;
    g.beginPath();
    g.rect(-0.72, -0.25, 1.44, 0.6);
    g.fill();
    ink(g, upx, 1);
    g.fillStyle = "#c8cccd";
    for (let c = 0; c < 6; c++) g.fillRect(-0.62 + c * 0.24, -0.18, 0.08, 0.5);
    g.fillStyle = "#d5d5d5";
    g.beginPath();
    g.moveTo(-0.62, -0.25); g.bezierCurveTo(-0.6, -1.0, 0.6, -1.0, 0.62, -0.25); g.closePath();
    g.fill();
    ink(g, upx, 1);
  } else {
    g.fillStyle = "#cfd1d1";
    g.beginPath();
    g.rect(-0.85, -0.05, 1.7, 0.4);
    g.fill();
    ink(g, upx, 0.9);
    g.fillStyle = "#c1c7c9";
    for (let c = 0; c < 7; c++) g.fillRect(-0.78 + c * 0.24, 0.02, 0.07, 0.3);
    g.fillStyle = stone;
    g.beginPath();
    g.moveTo(-0.14, 0.36); g.lineTo(-0.09, -0.98); g.lineTo(0, -1.12); g.lineTo(0.09, -0.98); g.lineTo(0.14, 0.36); g.closePath();
    g.fill();
    ink(g, upx, 1.1);
    g.fillStyle = "rgba(107,138,146,.14)";
    g.beginPath();
    g.moveTo(0, -1.12); g.lineTo(0.09, -0.98); g.lineTo(0.14, 0.36); g.lineTo(0.02, 0.36); g.closePath();
    g.fill();
  }
}

function poly(g, pts) {
  g.beginPath();
  for (let k = 0; k < pts.length; k += 2) (k ? g.lineTo : g.moveTo).call(g, pts[k], pts[k + 1]);
  g.closePath();
}
function fillInk(g, upx, fill, w = 1) {
  g.fillStyle = fill;
  g.fill();
  ink(g, upx, w);
}
function roundTree(g, upx, x, y, r, col = "#91a5aa") {
  g.fillStyle = "#7d969d";
  g.fillRect(x - r * 0.12, y - r * 0.9, r * 0.24, r * 0.9);
  g.beginPath();
  g.arc(x, y - r * 1.2, r * 0.7, 0, TAU);
  fillInk(g, upx, col, 0.8);
}
function water(g, upx, y0 = 0.2) {
  g.beginPath();
  g.ellipse(0, 0.36, 0.96, 0.33, 0, 0, TAU);
  g.save();
  g.clip();
  g.fillStyle = "#a7b5b8";
  g.fillRect(-1, y0, 2, 1);
  g.strokeStyle = "rgba(214,214,214,.75)";
  g.lineWidth = 0.9 / upx;
  g.beginPath();
  for (const [x, y] of [[-0.6, y0 + 0.14], [0.1, y0 + 0.24], [0.5, y0 + 0.12], [-0.25, y0 + 0.32]]) {
    g.moveTo(x - 0.14, y); g.quadraticCurveTo(x - 0.07, y - 0.05, x, y); g.quadraticCurveTo(x + 0.07, y + 0.05, x + 0.14, y);
  }
  g.stroke();
  g.restore();
}

function paintCanyon(g, upx) {
  poly(g, [-0.2, 0.1, -0.14, -0.86, 0.12, -0.92, 0.18, 0.1]);
  fillInk(g, upx, "#acb8bb", 0.9);
  const left = [-0.94, 0.36, -0.94, -0.3, -0.84, -0.44, -0.4, -0.44, -0.3, -0.3, -0.24, -0.1, -0.12, 0.36];
  const right = [0.06, 0.36, 0.16, -0.5, 0.26, -0.66, 0.84, -0.66, 0.94, -0.5, 0.94, 0.36];
  for (const pts of [left, right]) {
    poly(g, pts);
    g.fillStyle = "#98aaaf";
    g.fill();
    g.save();
    g.clip();
    g.strokeStyle = "rgba(214,214,214,.6)";
    g.lineWidth = Math.max(1 / upx, 0.05);
    g.beginPath();
    for (const y of [-0.42, -0.24, -0.04, 0.16]) { g.moveTo(-1, y); g.lineTo(1, y + 0.03); }
    g.stroke();
    g.fillStyle = "rgba(107,138,146,.22)";
    g.fillRect(pts === left ? -0.4 : 0.6, -1, 0.4, 2);
    g.restore();
    poly(g, pts);
    ink(g, upx, 1.1);
  }
  poly(g, [-0.12, 0.36, -0.2, -0.05, 0.12, -0.05, 0.06, 0.36]);
  g.fillStyle = "#79949b";
  g.fill();
  poly(g, [-0.06, 0.36, -0.03, 0.02, 0.02, 0.02, 0.04, 0.36]);
  g.fillStyle = "#afbabd";
  g.fill();
}

function paintForest(g, upx) {
  g.beginPath();
  g.moveTo(-0.95, 0.3); g.bezierCurveTo(-0.7, -0.6, -0.35, -0.75, -0.05, -0.45); g.bezierCurveTo(0.2, -0.85, 0.65, -0.7, 0.95, 0.1);
  g.lineTo(0.95, 0.36); g.lineTo(-0.95, 0.36); g.closePath();
  fillInk(g, upx, "#9bacb0", 1);
  g.fillStyle = "rgba(214,214,214,.55)";
  g.beginPath(); g.ellipse(0, -0.12, 0.92, 0.13, 0, 0, TAU); g.fill();
  g.beginPath();
  g.moveTo(-0.95, 0.36); g.bezierCurveTo(-0.6, -0.05, -0.2, 0.0, 0.1, 0.08); g.bezierCurveTo(0.45, -0.08, 0.75, -0.02, 0.95, 0.2); g.lineTo(0.95, 0.4); g.lineTo(-0.95, 0.4);
  g.closePath();
  fillInk(g, upx, "#91a5aa", 0.9);
  roundTree(g, upx, -0.2, 0.36, 0.34, "#a4b3b6");
  pine(g, upx, -0.66, 0.44, 0.62);
  pine(g, upx, -0.44, 0.48, 0.5, "#889ea4");
  roundTree(g, upx, 0.3, 0.42, 0.3, "#9cadb1");
  pine(g, upx, 0.64, 0.42, 0.66);
  pine(g, upx, 0.06, 0.5, 0.42, "#7c969d");
}

function joshua(g, upx, x, y, h) {
  g.strokeStyle = "#869da3";
  g.lineCap = "round";
  g.lineWidth = Math.max(1.6 / upx, h * 0.1);
  g.beginPath();
  g.moveTo(x, y); g.lineTo(x, y - h * 0.55);
  g.moveTo(x, y - h * 0.5); g.quadraticCurveTo(x - h * 0.3, y - h * 0.55, x - h * 0.32, y - h * 0.85);
  g.moveTo(x, y - h * 0.55); g.quadraticCurveTo(x + h * 0.15, y - h * 0.7, x + h * 0.08, y - h * 0.95);
  g.moveTo(x, y - h * 0.45); g.quadraticCurveTo(x + h * 0.35, y - h * 0.45, x + h * 0.4, y - h * 0.7);
  g.stroke();
  for (const [tx, ty] of [[x - h * 0.32, y - h * 0.85], [x + h * 0.08, y - h * 0.95], [x + h * 0.4, y - h * 0.7]]) {
    star(g, tx, ty, h * 0.13, 7, 0.4);
    fillInk(g, upx, "#9eafb3", 0.7);
  }
}

function paintDesert(g, upx) {
  g.fillStyle = "#c2c8ca";
  g.beginPath(); g.arc(0.56, -0.86, 0.2, 0, TAU); g.fill();
  g.beginPath();
  g.moveTo(-0.95, 0.36); g.bezierCurveTo(-0.6, -0.12, -0.25, -0.1, 0.05, 0.08); g.bezierCurveTo(0.35, -0.02, 0.7, -0.08, 0.95, 0.3); g.lineTo(0.95, 0.4); g.lineTo(-0.95, 0.4);
  g.closePath();
  fillInk(g, upx, "#c2c8ca", 0.9);
  for (const [bx, by, r] of [[0.48, 0.18, 0.22], [0.7, 0.24, 0.15], [-0.62, 0.22, 0.14]]) {
    g.beginPath(); g.ellipse(bx, by, r, r * 0.8, 0, 0, TAU);
    fillInk(g, upx, "#afbbbd", 0.8);
  }
  joshua(g, upx, -0.18, 0.4, 1.15);
  joshua(g, upx, 0.32, 0.34, 0.7);
}

function paintCoast(g, upx) {
  water(g, upx, 0.24);
  g.beginPath();
  g.moveTo(-0.95, 0.32); g.bezierCurveTo(-0.6, 0.02, 0.1, 0.0, 0.55, 0.3); g.closePath();
  fillInk(g, upx, "#cfd1d1", 0.9);
  g.strokeStyle = "#9fafb3";
  g.lineWidth = Math.max(0.9 / upx, 0.04);
  g.beginPath();
  for (const x of [-0.7, -0.62, 0.26, 0.34]) { g.moveTo(x, 0.22); g.lineTo(x - 0.05, 0.06); g.moveTo(x, 0.22); g.lineTo(x + 0.05, 0.08); }
  g.stroke();
  poly(g, [-0.36, 0.14, -0.28, -0.82, -0.04, -0.82, 0.04, 0.14]);
  g.fillStyle = "#d6d6d6";
  g.fill();
  g.save();
  g.clip();
  g.fillStyle = "#8fa3a9";
  g.fillRect(-0.4, -0.58, 0.5, 0.16);
  g.fillRect(-0.4, -0.22, 0.5, 0.16);
  g.restore();
  poly(g, [-0.36, 0.14, -0.28, -0.82, -0.04, -0.82, 0.04, 0.14]);
  ink(g, upx, 1);
  g.beginPath(); g.rect(-0.3, -1.02, 0.28, 0.2);
  fillInk(g, upx, "#d2d3d3", 0.9);
  poly(g, [-0.36, -1.02, -0.16, -1.22, 0.04, -1.02]);
  fillInk(g, upx, "#749098", 0.9);
  g.fillStyle = "rgba(214,214,214,.45)";
  poly(g, [-0.02, -0.96, 0.7, -1.18, 0.7, -0.82]);
  g.fill();
}

function paintBridge(g, upx) {
  water(g, upx, 0.12);
  poly(g, [-0.96, 0.36, -0.96, -0.12, -0.7, -0.2, -0.5, 0.2, -0.5, 0.36]);
  fillInk(g, upx, "#9eaeb2", 0.9);
  poly(g, [0.96, 0.36, 0.96, -0.06, 0.72, -0.14, 0.52, 0.2, 0.52, 0.36]);
  fillInk(g, upx, "#9eaeb2", 0.9);
  const red = "#92a6ab";
  g.strokeStyle = red;
  g.lineWidth = Math.max(1.2 / upx, 0.05);
  g.beginPath();
  g.moveTo(-0.96, -0.02); g.quadraticCurveTo(-0.66, -0.35, -0.44, -0.92); g.quadraticCurveTo(0, 0.0, 0.44, -0.92); g.quadraticCurveTo(0.66, -0.35, 0.96, -0.02);
  g.stroke();
  g.lineWidth = Math.max(0.7 / upx, 0.025);
  g.beginPath();
  for (let k = -3; k <= 3; k++) {
    const x = k * 0.11, t = (x + 0.44) / 0.88, yc = (1 - t) * (1 - t) * -0.92 + 2 * (1 - t) * t * 0 + t * t * -0.92;
    g.moveTo(x, yc); g.lineTo(x, 0.04);
  }
  g.stroke();
  g.beginPath(); g.rect(-0.96, 0.02, 1.92, 0.08);
  fillInk(g, upx, red, 0.9);
  for (const tx of [-0.44, 0.44]) {
    g.beginPath(); g.rect(tx - 0.08, -1.02, 0.05, 1.24); g.rect(tx + 0.03, -1.02, 0.05, 1.24);
    g.rect(tx - 0.08, -0.98, 0.16, 0.05); g.rect(tx - 0.08, -0.62, 0.16, 0.05); g.rect(tx - 0.08, -0.28, 0.16, 0.05);
    fillInk(g, upx, red, 0.8);
  }
}

function paintDam(g, upx) {
  poly(g, [-0.96, 0.36, -0.96, -0.74, -0.56, -0.8, -0.38, 0.36]);
  fillInk(g, upx, "#9eaeb2", 1);
  poly(g, [0.96, 0.36, 0.96, -0.74, 0.56, -0.8, 0.38, 0.36]);
  fillInk(g, upx, "#96a8ad", 1);
  g.beginPath(); g.moveTo(-0.6, -0.62); g.quadraticCurveTo(0, -0.74, 0.6, -0.62); g.lineTo(0.6, -0.5); g.lineTo(-0.6, -0.5); g.closePath();
  g.fillStyle = "#9eaeb2"; g.fill();
  g.beginPath();
  g.moveTo(-0.6, -0.56); g.quadraticCurveTo(0, -0.36, 0.6, -0.56);
  g.lineTo(0.4, 0.3); g.quadraticCurveTo(0, 0.42, -0.4, 0.3); g.closePath();
  g.fillStyle = "#d1d3d3"; g.fill();
  g.save(); g.clip();
  g.fillStyle = "rgba(107,138,146,.12)";
  g.fillRect(0.1, -1, 0.6, 2);
  g.strokeStyle = "rgba(127,152,159,.4)";
  g.lineWidth = 0.8 / upx;
  g.beginPath();
  for (const y of [-0.3, -0.1, 0.1]) { g.moveTo(-0.6, y); g.quadraticCurveTo(0, y + 0.18, 0.6, y); }
  g.stroke();
  g.restore();
  g.beginPath();
  g.moveTo(-0.6, -0.56); g.quadraticCurveTo(0, -0.36, 0.6, -0.56); g.lineTo(0.4, 0.3); g.quadraticCurveTo(0, 0.42, -0.4, 0.3); g.closePath();
  ink(g, upx, 1.1);
  for (const tx of [-0.48, 0.42]) { g.beginPath(); g.rect(tx, -0.86, 0.08, 0.32); fillInk(g, upx, "#d6d6d6", 0.8); }
  g.beginPath(); g.ellipse(0, 0.38, 0.3, 0.07, 0, 0, TAU);
  g.fillStyle = "#afbabd"; g.fill();
}

function paintGantry(g, upx) {
  poly(g, [-0.8, 0.36, -0.7, 0.2, 0.7, 0.2, 0.8, 0.36]);
  fillInk(g, upx, "#b3bdc0", 0.9);
  const red = "#94a7ac";
  g.strokeStyle = red;
  g.lineWidth = Math.max(1 / upx, 0.04);
  g.beginPath();
  g.moveTo(-0.58, 0.2); g.lineTo(-0.58, -1.12); g.moveTo(-0.3, 0.2); g.lineTo(-0.3, -1.12);
  for (let y = 0.2; y > -1.1; y -= 0.22) { g.moveTo(-0.58, y); g.lineTo(-0.3, y - 0.22); g.moveTo(-0.58, y - 0.22); g.lineTo(-0.3, y); g.moveTo(-0.58, y); g.lineTo(-0.3, y); }
  g.moveTo(-0.3, -0.7); g.lineTo(0.02, -0.7); g.moveTo(-0.3, -0.36); g.lineTo(0.02, -0.36);
  g.stroke();
  g.beginPath(); g.rect(-0.64, -1.2, 0.4, 0.08);
  fillInk(g, upx, red, 0.8);
  g.beginPath();
  g.moveTo(0.1, 0.14); g.lineTo(0.1, -0.84); g.quadraticCurveTo(0.1, -1.14, 0.22, -1.3); g.quadraticCurveTo(0.34, -1.14, 0.34, -0.84); g.lineTo(0.34, 0.14); g.closePath();
  fillInk(g, upx, "#d6d6d6", 1);
  g.fillStyle = "#6f8d95";
  g.fillRect(0.1, -0.5, 0.24, 0.06);
  poly(g, [0.1, 0.14, 0.1, -0.12, 0.0, 0.18]);
  fillInk(g, upx, "#6f8d95", 0.8);
  poly(g, [0.34, 0.14, 0.34, -0.12, 0.44, 0.18]);
  fillInk(g, upx, "#6f8d95", 0.8);
  g.beginPath();
  for (const [cx, cy, r] of [[0.0, 0.3, 0.12], [0.22, 0.3, 0.16], [0.46, 0.3, 0.12]]) { g.moveTo(cx + r, cy); g.arc(cx, cy, r, 0, TAU); }
  g.fillStyle = "rgba(214,214,214,.9)";
  g.fill();
}

function paintMound(g, upx) {
  poly(g, [-0.92, 0.36, -0.52, -0.38, 0.52, -0.38, 0.92, 0.36]);
  fillInk(g, upx, "#a3b1b5", 1.1);
  g.fillStyle = "rgba(110,140,148,.18)";
  poly(g, [0.52, -0.38, 0.92, 0.36, 0.5, 0.36]);
  g.fill();
  poly(g, [-0.1, 0.36, -0.06, -0.38, 0.06, -0.38, 0.1, 0.36]);
  g.fillStyle = "#b2bcbf";
  g.fill();
  g.strokeStyle = "rgba(122,148,155,.6)";
  g.lineWidth = 0.7 / upx;
  g.beginPath();
  for (let y = -0.28; y < 0.36; y += 0.12) { g.moveTo(-0.1, y); g.lineTo(0.1, y); }
  g.stroke();
  g.beginPath(); g.rect(-0.3, -0.66, 0.6, 0.28);
  fillInk(g, upx, "#a8b5b8", 0.9);
  poly(g, [-0.42, -0.62, 0, -1.0, 0.42, -0.62]);
  fillInk(g, upx, "#bac2c4", 0.9);
  g.fillStyle = "#6f8d95";
  g.fillRect(-0.06, -0.56, 0.12, 0.18);
}

function paintBrickHall(g, upx) {
  const brick = "#92a6ab";
  g.beginPath(); g.rect(-0.9, -0.24, 1.8, 0.6);
  fillInk(g, upx, brick, 1);
  g.fillStyle = "#d6d6d6";
  for (const x of [-0.78, -0.58, -0.38, 0.28, 0.48, 0.68]) { g.fillRect(x, -0.14, 0.1, 0.14); g.fillRect(x, 0.12, 0.1, 0.14); }
  g.beginPath(); g.rect(-0.18, -0.62, 0.36, 0.98);
  fillInk(g, upx, brick, 1);
  g.beginPath(); g.moveTo(-0.08, 0.36); g.lineTo(-0.08, 0.14); g.arc(0, 0.14, 0.08, Math.PI, 0); g.lineTo(0.08, 0.36); g.closePath();
  g.fillStyle = "#6d8b93"; g.fill();
  g.fillStyle = "#d6d6d6";
  g.fillRect(-0.05, -0.44, 0.1, 0.18);
  g.beginPath(); g.rect(-0.14, -0.9, 0.28, 0.28);
  fillInk(g, upx, "#d6d6d6", 0.9);
  g.beginPath(); g.arc(0, -0.76, 0.06, 0, TAU); g.fillStyle = "#749098"; g.fill();
  g.beginPath(); g.rect(-0.1, -1.06, 0.2, 0.16);
  fillInk(g, upx, "#d6d6d6", 0.9);
  poly(g, [-0.08, -1.06, 0, -1.4, 0.08, -1.06]);
  fillInk(g, upx, "#d6d6d6", 0.9);
  g.fillStyle = "#7c969d";
  g.fillRect(-0.92, -0.3, 0.74, 0.07);
  g.fillRect(0.18, -0.3, 0.74, 0.07);
}

function paintQuarter(g, upx) {
  g.beginPath(); g.rect(-0.46, -0.62, 0.92, 0.4);
  fillInk(g, upx, "#cfd1d2", 0.9);
  for (const [x, w, top] of [[-0.46, 0.22, -0.86], [0.24, 0.22, -0.86], [-0.12, 0.24, -0.98]]) {
    g.beginPath(); g.rect(x, top, w, -top - 0.22);
    fillInk(g, upx, "#d6d6d6", 0.9);
    g.fillStyle = "#77939a";
    g.fillRect(x + w * 0.32, top + 0.1, w * 0.36, 0.14);
    const tip = top - (x === -0.12 ? 0.42 : 0.34);
    poly(g, [x - 0.02, top, x + w / 2, tip, x + w + 0.02, top]);
    fillInk(g, upx, "#889ea4", 0.9);
    g.strokeStyle = "#6b8a92";
    g.lineWidth = Math.max(1.1 / upx, 0.04);
    g.beginPath();
    g.moveTo(x + w / 2, tip); g.lineTo(x + w / 2, tip - 0.16);
    g.moveTo(x + w / 2 - 0.05, tip - 0.1); g.lineTo(x + w / 2 + 0.05, tip - 0.1);
    g.stroke();
  }
  const houses = [[-0.9, "#c6cbcc"], [-0.3, "#bac2c4"], [0.3, "#b4bec0"]];
  for (const [x, col] of houses) {
    g.beginPath(); g.rect(x, -0.3, 0.6, 0.66);
    fillInk(g, upx, col, 1);
    g.fillStyle = "#7b959c";
    for (const dx of [0.08, 0.34]) { g.fillRect(x + dx, -0.22, 0.18, 0.18); g.fillRect(x + dx, 0.08, 0.18, 0.24); }
    g.strokeStyle = "#6b8a92";
    g.lineWidth = Math.max(1 / upx, 0.035);
    g.beginPath();
    g.moveTo(x + 0.02, 0.0); g.lineTo(x + 0.58, 0.0); g.moveTo(x + 0.02, -0.08); g.lineTo(x + 0.58, -0.08);
    for (let k = 0; k <= 8; k++) { g.moveTo(x + 0.04 + k * 0.065, -0.08); g.lineTo(x + 0.04 + k * 0.065, 0.0); }
    g.stroke();
    g.fillStyle = "#79949b";
    g.fillRect(x - 0.02, -0.34, 0.64, 0.06);
  }
}

export const SIGNATURE_MOTIFS = {
  "unesco-29": "wawel", "unesco-30": "warszawa", "unesco-32": "wieliczka", "unesco-847": "malbork", "unesco-1165": "hala",
  "national_park-tatrzanski": "tatry",
};
export function signatureMotif(id, generic = null) {
  return SIGNATURE_MOTIFS[id] || generic || null;
}

const lerp = (a, b, t) => a + (b - a) * t;
function battlements(g, x0, x1, y, h, n) {
  const w = (x1 - x0) / (n * 2 - 1);
  for (let i = 0; i < n; i++) g.rect(x0 + i * 2 * w, y - h, w, h + 0.02);
}

function paintWawel(g, upx) {
  const fine = upx >= 16;
  g.beginPath();
  g.moveTo(-0.95, 0.36); g.quadraticCurveTo(-0.7, 0.0, -0.4, -0.02); g.lineTo(0.5, -0.04); g.quadraticCurveTo(0.8, 0.0, 0.95, 0.36);
  g.closePath();
  fillInk(g, upx, "#aab6ba", 1);
  g.fillStyle = "rgba(122,148,155,.35)";
  g.beginPath(); g.moveTo(0.1, 0.2); g.quadraticCurveTo(0.5, 0.05, 0.9, 0.34); g.lineTo(0.5, 0.36); g.closePath(); g.fill();
  g.beginPath(); g.rect(-0.82, -0.06, 1.55, 0.16);
  fillInk(g, upx, "#c3c8ca", 0.8);
  g.beginPath(); g.rect(-0.78, -0.44, 0.66, 0.4);
  fillInk(g, upx, "#d6d6d6", 1);
  poly(g, [-0.82, -0.44, -0.7, -0.62, -0.2, -0.62, -0.08, -0.44]);
  fillInk(g, upx, "#96a9ad", 0.9);
  g.beginPath(); g.rect(-0.9, -0.74, 0.2, 0.7);
  fillInk(g, upx, "#d1d3d3", 1);
  poly(g, [-0.93, -0.74, -0.8, -1.0, -0.67, -0.74]);
  fillInk(g, upx, "#96a9ad", 0.9);
  if (fine) {
    g.fillStyle = "#849ca2";
    for (const x of [-0.66, -0.54, -0.42, -0.3, -0.18]) g.fillRect(x, -0.3, 0.06, 0.16);
    g.fillStyle = "#79949b"; g.fillRect(-0.83, -0.58, 0.06, 0.1);
  }
  g.beginPath(); g.rect(-0.02, -0.5, 0.72, 0.42);
  fillInk(g, upx, "#d6d6d6", 1);
  poly(g, [-0.04, -0.5, 0.08, -0.7, 0.58, -0.7, 0.72, -0.5]);
  fillInk(g, upx, "#a3b2b6", 0.9);
  g.beginPath(); g.rect(-0.1, -0.98, 0.22, 0.9);
  fillInk(g, upx, "#d5d5d5", 1);
  g.beginPath();
  g.moveTo(-0.12, -0.98); g.quadraticCurveTo(-0.12, -1.1, -0.04, -1.12); g.quadraticCurveTo(-0.14, -1.2, 0.01, -1.34);
  g.quadraticCurveTo(0.16, -1.2, 0.06, -1.12); g.quadraticCurveTo(0.14, -1.1, 0.14, -0.98); g.closePath();
  fillInk(g, upx, "#8ba1a6", 0.9);
  if (fine) { g.fillStyle = "#728f97"; g.fillRect(-0.04, -0.9, 0.1, 0.2); }
  g.beginPath(); g.rect(0.4, -0.76, 0.24, 0.3);
  fillInk(g, upx, "#d6d6d6", 0.9);
  g.beginPath(); g.arc(0.52, -0.76, 0.18, Math.PI, 0);
  const gr = g.createLinearGradient(0.34, -0.94, 0.7, -0.76);
  gr.addColorStop(0, "#d6d6d6"); gr.addColorStop(1, "#b0bbbe");
  fillInk(g, upx, gr, 1);
  g.beginPath(); g.rect(0.5, -1.06, 0.04, 0.12);
  fillInk(g, upx, "#c2c8ca", 0.7);
  g.beginPath(); g.arc(0.52, -1.08, 0.04, 0, TAU);
  fillInk(g, upx, "#cfd1d1", 0.7);
  if (fine) {
    g.fillStyle = "#849ca2";
    for (const x of [0.06, 0.2, 0.34, 0.5, 0.62]) { g.beginPath(); g.moveTo(x, -0.1); g.lineTo(x, -0.28); g.arc(x + 0.03, -0.28, 0.03, Math.PI, 0); g.lineTo(x + 0.06, -0.1); g.fill(); }
  }
  pine(g, upx, 0.84, 0.36, 0.36, "#90a5aa");
  pine(g, upx, -0.7, 0.4, 0.3, "#889fa5");
}

function paintWarszawa(g, upx) {
  const fine = upx >= 16;
  const cols = [["#cacdce", "#97a9ae"], ["#d6d6d6", "#97a9ae"], ["#c6cbcc", "#839ba1"], ["#c4c9cb", "#8ea3a8"], ["#d0d1d2", "#8ea3a8"]];
  const hx = [0.14, 0.34, 0.54, 0.7, 0.86];
  const tops = [-0.2, -0.32, -0.22, -0.3, -0.18];
  hx.forEach((x, i) => {
    const w = 0.2, t = tops[i];
    g.beginPath(); g.rect(x - w / 2 + 0.02, t, w, 0.36 - t);
    fillInk(g, upx, cols[i][0], 0.8);
    poly(g, [x - w / 2, t, x + 0.02, t - 0.15, x + w / 2 + 0.04, t]);
    fillInk(g, upx, cols[i][1], 0.8);
    if (fine) { g.fillStyle = "rgba(111,141,148,.55)"; g.fillRect(x - 0.05, t + 0.1, 0.05, 0.08); g.fillRect(x + 0.04, t + 0.1, 0.05, 0.08); }
  });
  g.beginPath(); g.rect(-0.9, -0.42, 1.04, 0.78);
  fillInk(g, upx, "#a9b6ba", 1);
  g.beginPath(); g.rect(-0.9, -0.5, 1.04, 0.1);
  fillInk(g, upx, "#d5d5d5", 0.8);
  poly(g, [-0.94, -0.5, -0.82, -0.66, 0.08, -0.66, 0.2, -0.5]);
  fillInk(g, upx, "#94a7ac", 0.9);
  if (fine) {
    g.fillStyle = "#d6d6d6";
    for (let x = -0.82; x < 0.1; x += 0.15) { g.fillRect(x, -0.3, 0.07, 0.14); g.fillRect(x, -0.02, 0.07, 0.14); }
  }
  g.beginPath(); g.rect(-0.36, -1.02, 0.28, 0.62);
  fillInk(g, upx, "#b8c1c3", 1);
  g.beginPath(); g.arc(-0.22, -0.8, 0.075, 0, TAU);
  fillInk(g, upx, "#d6d6d6", 0.8);
  if (fine) { g.strokeStyle = "#728f97"; g.lineWidth = Math.max(0.7 / upx, 0.02); g.beginPath(); g.moveTo(-0.22, -0.85); g.lineTo(-0.22, -0.8); g.lineTo(-0.18, -0.78); g.stroke(); }
  g.beginPath();
  g.moveTo(-0.4, -1.02); g.quadraticCurveTo(-0.4, -1.2, -0.3, -1.22); g.quadraticCurveTo(-0.36, -1.3, -0.22, -1.44);
  g.quadraticCurveTo(-0.08, -1.3, -0.14, -1.22); g.quadraticCurveTo(-0.04, -1.2, -0.04, -1.02); g.closePath();
  fillInk(g, upx, "#a3b2b6", 0.9);
  g.beginPath(); g.rect(-0.78, -1.0, 0.1, 0.64);
  fillInk(g, upx, "#c0c6c8", 0.9);
  g.beginPath(); g.rect(-0.82, -0.42, 0.18, 0.1);
  fillInk(g, upx, "#afbabd", 0.8);
  g.beginPath(); g.arc(-0.73, -1.07, 0.06, 0, TAU);
  fillInk(g, upx, "#96a8ad", 0.8);
  g.strokeStyle = "#96a8ad"; g.lineWidth = Math.max(1 / upx, 0.04);
  g.beginPath(); g.moveTo(-0.66, -1.04); g.lineTo(-0.66, -1.24); g.moveTo(-0.72, -1.16); g.lineTo(-0.6, -1.16); g.stroke();
}

function paintWieliczka(g, upx) {
  const fine = upx >= 16;
  g.beginPath(); g.ellipse(0, 0.36, 0.96, 0.3, 0, 0, TAU);
  fillInk(g, upx, "#d6d6d6", 0.8);
  g.beginPath(); g.rect(-0.88, -0.1, 0.78, 0.42);
  fillInk(g, upx, "#97a9ae", 1);
  poly(g, [-0.94, -0.1, -0.76, -0.36, -0.22, -0.36, -0.04, -0.1]);
  fillInk(g, upx, "#7e979e", 0.9);
  g.fillStyle = "#d6d6d6"; g.fillRect(-0.78, 0.04, 0.12, 0.14); g.fillRect(-0.52, 0.04, 0.12, 0.14); g.fillRect(-0.26, 0.04, 0.12, 0.14);
  g.strokeStyle = "#97aaae"; g.lineWidth = Math.max(1.8 / upx, 0.06);
  g.beginPath();
  g.moveTo(-0.62, -0.34); g.lineTo(-0.3, -1.12); g.moveTo(-0.1, -0.34); g.lineTo(-0.3, -1.12);
  g.stroke();
  if (fine) {
    g.lineWidth = Math.max(1 / upx, 0.03);
    g.beginPath();
    for (let t = 0.2; t < 1; t += 0.2) { const y = lerp(-0.34, -1.12, t), hw = lerp(0.26, 0.0, t) * 1; g.moveTo(-0.36 - hw + 0.06, y); g.lineTo(-0.24 + hw - 0.06, y); }
    g.stroke();
  }
  const wheel = (cx, cy, r) => {
    g.beginPath(); g.arc(cx, cy, r, 0, TAU);
    g.fillStyle = "rgba(212,213,213,.35)"; g.fill();
    g.strokeStyle = "#749098"; g.lineWidth = Math.max(1.6 / upx, 0.05); g.stroke();
    g.lineWidth = Math.max(0.8 / upx, 0.025);
    g.beginPath();
    for (let k = 0; k < 6; k++) { const a = (k * Math.PI) / 3; g.moveTo(cx, cy); g.lineTo(cx + r * Math.cos(a), cy + r * Math.sin(a)); }
    g.stroke();
  };
  wheel(-0.3, -1.14, 0.2);
  g.fillStyle = "#749098"; g.beginPath(); g.arc(-0.3, -1.14, 0.04, 0, TAU); g.fill();
  const crystal = (x, y, s, rot) => {
    g.save(); g.translate(x, y); g.rotate(rot);
    g.beginPath(); g.rect(-s / 2, -s / 2, s, s);
    const gr = g.createLinearGradient(-s / 2, -s / 2, s / 2, s / 2);
    gr.addColorStop(0, "#d6d6d6"); gr.addColorStop(1, "#c7cbcc");
    fillInk(g, upx, gr, 0.9);
    g.strokeStyle = "rgba(214,214,214,.8)"; g.lineWidth = Math.max(0.8 / upx, 0.02);
    g.beginPath(); g.moveTo(-s / 2 + s * 0.15, -s / 2 + s * 0.15); g.lineTo(s / 2 - s * 0.25, -s / 2 + s * 0.15); g.stroke();
    g.restore();
  };
  crystal(0.4, 0.14, 0.36, 0.2);
  crystal(0.7, 0.2, 0.26, -0.3);
  crystal(0.52, -0.16, 0.26, 0.5);
  if (fine) crystal(0.2, 0.26, 0.16, 0.1);
  if (fine) {
    g.fillStyle = "#829aa1"; g.fillRect(0.0, 0.3, 0.3, 0.02);
    g.beginPath(); g.moveTo(0.06, 0.1); g.lineTo(0.24, 0.1); g.lineTo(0.2, 0.26); g.lineTo(0.1, 0.26); g.closePath();
    fillInk(g, upx, "#8ea3a8", 0.8);
  }
}

function paintMalbork(g, upx) {
  const fine = upx >= 16;
  const brick = "#96a8ad", band = "#849ca2", cream = "#d6d6d6", roof = "#769299";
  water(g, upx, 0.24);
  g.beginPath(); g.rect(-0.94, -0.16, 1.88, 0.42);
  fillInk(g, upx, brick, 1);
  g.beginPath(); battlements(g, -0.94, 0.94, -0.16, 0.1, 13);
  fillInk(g, upx, brick, 0.7);
  if (fine) {
    g.fillStyle = band;
    g.fillRect(-0.94, 0.0, 1.88, 0.04); g.fillRect(-0.94, 0.16, 1.88, 0.04);
    g.fillStyle = "#6d8b93";
    for (const x of [-0.7, -0.3, 0.3, 0.7]) g.fillRect(x, -0.08, 0.04, 0.12);
  }
  g.beginPath(); g.rect(-0.46, -0.78, 0.72, 0.64);
  fillInk(g, upx, brick, 1);
  poly(g, [-0.5, -0.78, -0.46, -0.96, -0.3, -1.0, -0.14, -1.04, 0.02, -1.0, 0.18, -0.96, 0.3, -0.78]);
  fillInk(g, upx, roof, 0.9);
  if (fine) {
    g.strokeStyle = cream; g.lineWidth = Math.max(0.9 / upx, 0.03);
    g.beginPath(); for (let i = 0; i < 4; i++) { const x = -0.38 + i * 0.2; g.moveTo(x, -0.7); g.lineTo(x, -0.2); } g.stroke();
    g.fillStyle = "#6b8a92";
    for (const x of [-0.4, -0.2, 0, 0.2]) { g.beginPath(); g.moveTo(x - 0.04, -0.46); g.lineTo(x - 0.04, -0.58); g.arc(x, -0.58, 0.04, Math.PI, 0); g.lineTo(x + 0.04, -0.46); g.fill(); }
  }
  g.beginPath(); g.rect(-0.78, -0.66, 0.26, 0.74);
  fillInk(g, upx, brick, 1);
  poly(g, [-0.82, -0.66, -0.65, -1.18, -0.48, -0.66]);
  fillInk(g, upx, roof, 0.9);
  g.beginPath(); g.rect(0.34, -0.56, 0.3, 0.64);
  fillInk(g, upx, brick, 1);
  g.beginPath(); battlements(g, 0.34, 0.64, -0.56, 0.1, 3);
  fillInk(g, upx, brick, 0.7);
  g.beginPath(); g.moveTo(0.42, 0.24); g.lineTo(0.42, 0.02); g.arc(0.49, 0.02, 0.07, Math.PI, 0); g.lineTo(0.56, 0.24); g.closePath();
  g.fillStyle = "#6b8a92"; g.fill();
  flag(g, upx, 0.49, -0.68, 0.34, "#d6d6d6");
  if (fine) { g.fillStyle = "rgba(150,168,173,.35)"; g.fillRect(-0.8, 0.28, 1.6, 0.07); }
}

function paintHala(g, upx) {
  const fine = upx >= 16;
  g.beginPath(); g.ellipse(-0.62, 0.26, 0.34, 0.2, 0, Math.PI, 0); g.lineTo(-0.28, 0.36); g.lineTo(-0.96, 0.36); g.closePath();
  fillInk(g, upx, "#cdd0d0", 0.9);
  g.beginPath(); g.ellipse(0.62, 0.26, 0.34, 0.2, 0, Math.PI, 0); g.lineTo(0.96, 0.36); g.lineTo(0.28, 0.36); g.closePath();
  fillInk(g, upx, "#cdd0d0", 0.9);
  g.beginPath(); g.rect(-0.56, -0.14, 1.12, 0.5);
  fillInk(g, upx, "#d6d6d6", 1);
  if (fine) {
    g.fillStyle = "#91a5aa";
    for (let x = -0.5; x < 0.5; x += 0.17) g.fillRect(x, -0.04, 0.11, 0.22);
  } else { g.fillStyle = "#91a5aa"; g.fillRect(-0.5, -0.02, 1.0, 0.16); }
  g.beginPath(); g.moveTo(-0.6, -0.14); g.bezierCurveTo(-0.6, -0.9, -0.3, -1.12, 0, -1.12); g.bezierCurveTo(0.3, -1.12, 0.6, -0.9, 0.6, -0.14); g.closePath();
  const gr = g.createLinearGradient(-0.5, -1, 0.5, -0.1);
  gr.addColorStop(0, "#d6d6d6"); gr.addColorStop(0.6, "#d4d4d4"); gr.addColorStop(1, "#bbc3c5");
  fillInk(g, upx, gr, 1.1);
  g.strokeStyle = "rgba(142,163,168,.7)"; g.lineWidth = Math.max(0.9 / upx, 0.03);
  g.beginPath();
  const ribs = fine ? [-0.5, -0.33, -0.17, 0, 0.17, 0.33, 0.5] : [-0.4, 0, 0.4];
  for (const x of ribs) { g.moveTo(x, -0.14); g.quadraticCurveTo(x * 0.9, -0.8, x * 0.12, -1.1); }
  g.stroke();
  g.beginPath(); g.rect(-0.1, -1.3, 0.2, 0.2);
  fillInk(g, upx, "#d6d6d6", 0.9);
  g.fillStyle = "#91a5aa"; g.fillRect(-0.07, -1.25, 0.14, 0.1);
  g.beginPath(); g.moveTo(-0.13, -1.3); g.lineTo(0, -1.42); g.lineTo(0.13, -1.3); g.closePath();
  fillInk(g, upx, "#a9b6ba", 0.8);
  if (fine) {
    g.strokeStyle = "#97aaae"; g.lineWidth = Math.max(1 / upx, 0.03);
    g.beginPath(); g.moveTo(0.82, 0.3); g.lineTo(0.84, -1.0); g.stroke();
  }
}

function paintTatry(g, upx) {
  const fine = upx >= 16;
  g.beginPath();
  g.moveTo(-0.96, 0.1); g.lineTo(-0.8, -0.36); g.lineTo(-0.62, -0.7); g.lineTo(-0.44, -0.4); g.lineTo(-0.3, -1.18); g.lineTo(-0.16, -0.62);
  g.lineTo(-0.02, -0.92); g.lineTo(0.14, -0.56); g.lineTo(0.3, -0.86); g.lineTo(0.5, -0.44); g.lineTo(0.7, -0.5); g.lineTo(0.96, 0.1);
  g.closePath();
  fillInk(g, upx, "#a3b2b6", 1.1);
  g.fillStyle = "rgba(107,138,146,.2)";
  g.beginPath(); g.moveTo(-0.3, -1.18); g.lineTo(-0.16, -0.62); g.lineTo(-0.2, 0.1); g.lineTo(-0.34, 0.1); g.lineTo(-0.38, -0.5); g.closePath(); g.fill();
  g.beginPath(); g.moveTo(0.3, -0.86); g.lineTo(0.5, -0.44); g.lineTo(0.6, 0.1); g.lineTo(0.4, 0.1); g.closePath(); g.fill();
  g.fillStyle = "#d6d6d6";
  g.beginPath();
  g.moveTo(-0.3, -1.18); g.lineTo(-0.2, -0.9); g.lineTo(-0.27, -0.94); g.lineTo(-0.33, -0.84); g.lineTo(-0.4, -0.92); g.closePath();
  g.moveTo(0.3, -0.86); g.lineTo(0.4, -0.66); g.lineTo(0.32, -0.7); g.lineTo(0.24, -0.62); g.lineTo(0.2, -0.7); g.closePath();
  g.moveTo(-0.02, -0.92); g.lineTo(0.06, -0.72); g.lineTo(-0.02, -0.76); g.lineTo(-0.1, -0.7); g.closePath();
  g.fill();
  if (fine) {
    g.strokeStyle = "rgba(214,214,214,.9)"; g.lineWidth = Math.max(1.2 / upx, 0.04);
    g.beginPath(); g.moveTo(-0.55, -0.5); g.lineTo(-0.5, -0.1); g.moveTo(0.1, -0.5); g.lineTo(0.16, -0.05); g.moveTo(-0.62, -0.7); g.lineTo(-0.6, -0.4); g.stroke();
  }
  g.fillStyle = "#889ea4";
  g.beginPath(); g.moveTo(-0.96, 0.1); g.quadraticCurveTo(-0.5, -0.12, 0, 0.0); g.quadraticCurveTo(0.5, -0.1, 0.96, 0.1); g.lineTo(0.96, 0.36); g.lineTo(-0.96, 0.36); g.closePath();
  g.fill(); ink(g, upx, 0.9);
  g.beginPath(); g.ellipse(0, 0.22, 0.6, 0.15, 0, 0, TAU);
  const wg = g.createLinearGradient(0, 0.08, 0, 0.36);
  wg.addColorStop(0, "#bac2c5"); wg.addColorStop(1, "#94a7ac");
  fillInk(g, upx, wg, 0.9);
  g.fillStyle = "rgba(214,214,214,.55)";
  g.beginPath(); g.moveTo(-0.34, 0.14); g.lineTo(-0.3, 0.3); g.lineTo(-0.26, 0.14); g.closePath(); g.fill();
  if (fine) { g.fillStyle = "rgba(214,214,214,.7)"; g.fillRect(0.1, 0.2, 0.2, 0.02); g.fillRect(-0.2, 0.26, 0.24, 0.02); }
  pine(g, upx, -0.84, 0.36, 0.56);
  pine(g, upx, -0.68, 0.42, 0.42, "#889ea4");
  pine(g, upx, 0.74, 0.4, 0.54);
  pine(g, upx, 0.9, 0.34, 0.4, "#889ea4");
  g.beginPath(); g.rect(0.56, 0.14, 0.16, 0.1);
  fillInk(g, upx, "#d6d6d6", 0.7);
  poly(g, [0.54, 0.14, 0.64, 0.04, 0.74, 0.14]);
  fillInk(g, upx, "#849ca2", 0.7);
}

const MOTIF_PAINT = {
  peak: paintPeak,
  canyon: paintCanyon, forest: paintForest, desert: paintDesert, coast: paintCoast, bridge: paintBridge,
  dam: paintDam,
  obelisk: (g, upx) => paintLandmark(g, upx, 0),
  memorial: (g, upx) => paintLandmark(g, upx, 1),
  rotunda: (g, upx) => paintLandmark(g, upx, 2),
  hall: (g, upx) => paintUniversity(g, upx, 0),
  redhall: (g, upx) => paintUniversity(g, upx, 1),
  spire: (g, upx) => paintUniversity(g, upx, 2),
  gantry: paintGantry, mound: paintMound, brickhall: paintBrickHall, quarter: paintQuarter,
  wawel: paintWawel, warszawa: paintWarszawa, wieliczka: paintWieliczka, malbork: paintMalbork, hala: paintHala, tatry: paintTatry,
};

const PLAQUE_FONT = '"Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif';

export function drawPlaque(ctx, text, x, y, { kind = "landmark", sub = "", scale = 1, measureOnly = false } = {}) {
  const fs = 10.5 * scale, fs2 = 9 * scale;
  ctx.font = `600 ${fs.toFixed(1)}px ${PLAQUE_FONT}`;
  const tw = ctx.measureText(text).width;
  let sw = 0;
  if (sub) {
    ctx.font = `${fs2.toFixed(1)}px -apple-system, system-ui, sans-serif`;
    sw = ctx.measureText(sub).width;
  }
  const w = Math.max(tw, sw) + 14 * scale, h = (sub ? 27 : 16) * scale;
  const x0 = x - w / 2, y0 = y;
  if (measureOnly) return [x0, y0, x0 + w, y0 + h];
  const rim = kind === "fort" ? SLATE_LIGHT : WONDER_KINDS[kind]?.ring || SLATE_LIGHT;
  const r = 4 * scale;
  ctx.beginPath();
  ctx.moveTo(x0 + r, y0); ctx.lineTo(x0 + w - r, y0); ctx.quadraticCurveTo(x0 + w, y0, x0 + w, y0 + r);
  ctx.lineTo(x0 + w, y0 + h - r); ctx.quadraticCurveTo(x0 + w, y0 + h, x0 + w - r, y0 + h);
  ctx.lineTo(x0 + r, y0 + h); ctx.quadraticCurveTo(x0, y0 + h, x0, y0 + h - r);
  ctx.lineTo(x0, y0 + r); ctx.quadraticCurveTo(x0, y0, x0 + r, y0);
  ctx.closePath();
  ctx.fillStyle = rgba(NAVY, 0.94);
  ctx.fill();
  ctx.lineWidth = 1.2;
  ctx.strokeStyle = rim;
  ctx.stroke();
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.font = `600 ${fs.toFixed(1)}px ${PLAQUE_FONT}`;
  ctx.fillStyle = GROUND;
  ctx.fillText(text, x, y0 + 8.4 * scale);
  if (sub) {
    ctx.font = `${fs2.toFixed(1)}px -apple-system, system-ui, sans-serif`;
    ctx.fillStyle = SLATE_LIGHT;
    ctx.fillText(sub, x, y0 + 19.6 * scale);
  }
  return [x0, y0, x0 + w, y0 + h];
}
