import { drawIcon, hasIcon } from "../../js/icons.js";
import { drawCitizen } from "../../js/render/art/people.js";

export const SERIF = '"Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif';
export const SANS = '-apple-system, "Helvetica Neue", "Segoe UI", system-ui, sans-serif';
const GOLD = "#c9a45c", GOLD_HI = "#ecd08e", INK = "#efe4c6", INK_DIM = "#b9ab88";

export const clamp01 = (t) => Math.max(0, Math.min(1, t));
export const smooth = (t) => { t = clamp01(t); return t * t * (3 - 2 * t); };
export const easeInOut = (t) => { t = clamp01(t); return t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2; };
export const easeOut = (t) => { t = clamp01(t); return 1 - (1 - t) ** 3; };
export const lerp = (a, b, t) => a + (b - a) * t;
export function win(t, a, b, fin = 0.35, fout = 0.35) {
  if (t < a || t > b) return 0;
  return Math.min(fin > 0 ? smooth((t - a) / fin) : 1, fout > 0 ? smooth((b - t) / fout) : 1);
}

function spacing(ctx, px) {
  if ("letterSpacing" in ctx) ctx.letterSpacing = `${px}px`;
}

export function vignette(ctx, W, H, k = 0.55) {
  if (k <= 0) return;
  const g = ctx.createRadialGradient(W / 2, H / 2, H * 0.35, W / 2, H / 2, H * 1.05);
  g.addColorStop(0, "rgba(4,8,14,0)");
  g.addColorStop(1, `rgba(4,8,14,${k})`);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, H);
}

export function darken(ctx, W, H, a) {
  if (a <= 0) return;
  ctx.fillStyle = `rgba(5,9,15,${a})`;
  ctx.fillRect(0, 0, W, H);
}

function bottomShade(ctx, W, H, h, a) {
  const g = ctx.createLinearGradient(0, H - h, 0, H);
  g.addColorStop(0, "rgba(5,9,15,0)");
  g.addColorStop(0.55, `rgba(5,9,15,${a * 0.75})`);
  g.addColorStop(1, `rgba(5,9,15,${a})`);
  ctx.fillStyle = g;
  ctx.fillRect(0, H - h, W, h);
}

function topShade(ctx, W, h, a) {
  const g = ctx.createLinearGradient(0, 0, 0, h);
  g.addColorStop(0, `rgba(5,9,15,${a})`);
  g.addColorStop(0.45, `rgba(5,9,15,${a * 0.75})`);
  g.addColorStop(1, "rgba(5,9,15,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, h);
}

let blurBuf = null;
export function blurBehind(ctx, W, H, px, k = 1) {
  if (k <= 0) return;
  if (!blurBuf || blurBuf.width !== W || blurBuf.height !== H) { blurBuf = document.createElement("canvas"); blurBuf.width = W; blurBuf.height = H; }
  const b = blurBuf.getContext("2d");
  b.setTransform(1, 0, 0, 1, 0, 0);
  b.globalAlpha = 1;
  b.clearRect(0, 0, W, H);
  b.drawImage(ctx.canvas, 0, 0, W, H);
  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.globalAlpha = k;
  ctx.filter = `blur(${px}px)`;
  ctx.drawImage(blurBuf, -3 * px, -3 * px, W + 6 * px, H + 6 * px);
  ctx.restore();
}

function hexPath(ctx, x, y, r) {
  ctx.beginPath();
  for (let k = 0; k < 6; k++) {
    const a = -Math.PI / 2 + (k * Math.PI) / 3;
    ctx.lineTo(x + Math.cos(a) * r, y + Math.sin(a) * r);
  }
  ctx.closePath();
}

function emblem(ctx, x, y, r) {
  hexPath(ctx, x, y, r + 4); ctx.fillStyle = "#120d06"; ctx.fill();
  hexPath(ctx, x, y, r);
  const g = ctx.createLinearGradient(x, y - r, x, y + r);
  g.addColorStop(0, "#f1d690"); g.addColorStop(1, "#9c7633");
  ctx.fillStyle = g; ctx.fill();
  hexPath(ctx, x, y, r * 0.8); ctx.fillStyle = "#1f3a52"; ctx.fill();
  hexPath(ctx, x, y, r * 0.42); ctx.fillStyle = "#f8f0d8"; ctx.fill();
}

function ornament(ctx, cx, y, half, alpha = 1) {
  ctx.save();
  ctx.globalAlpha *= alpha;
  const g = ctx.createLinearGradient(cx - half, 0, cx + half, 0);
  g.addColorStop(0, "rgba(201,164,92,0)");
  g.addColorStop(0.5, "rgba(236,208,142,1)");
  g.addColorStop(1, "rgba(201,164,92,0)");
  ctx.fillStyle = g;
  ctx.fillRect(cx - half, y - 1, half - 18, 2);
  ctx.fillRect(cx + 18, y - 1, half - 18, 2);
  ctx.beginPath();
  ctx.moveTo(cx, y - 7); ctx.lineTo(cx + 9, y); ctx.lineTo(cx, y + 7); ctx.lineTo(cx - 9, y); ctx.closePath();
  ctx.fillStyle = GOLD_HI;
  ctx.fill();
  ctx.restore();
}

function goldText(ctx, text, x, y, px, { track = 0.12, align = "center", weight = "bold", maxW } = {}) {
  ctx.save();
  ctx.font = `${weight} ${px}px ${SERIF}`;
  spacing(ctx, px * track);
  ctx.textAlign = align;
  ctx.textBaseline = "alphabetic";
  ctx.fillStyle = "rgba(0,0,0,.75)";
  ctx.shadowColor = "rgba(0,0,0,.8)";
  ctx.shadowBlur = px * 0.25;
  ctx.fillText(text, x, y + px * 0.04, maxW);
  ctx.shadowBlur = 0;
  ctx.shadowColor = "transparent";
  const g = ctx.createLinearGradient(0, y - px * 0.8, 0, y + px * 0.1);
  g.addColorStop(0, "#fff0c4");
  g.addColorStop(0.45, "#ecd08e");
  g.addColorStop(0.55, "#c9a45c");
  g.addColorStop(1, "#8f6a2c");
  ctx.fillStyle = g;
  ctx.fillText(text, x, y, maxW);
  ctx.lineWidth = Math.max(1, px / 60);
  ctx.strokeStyle = "rgba(60,40,10,.55)";
  ctx.strokeText(text, x, y, maxW);
  ctx.restore();
}

function plainText(ctx, text, x, y, font, color, { align = "center", track = 0, shadow = true, maxW } = {}) {
  ctx.save();
  ctx.font = font;
  spacing(ctx, track);
  ctx.textAlign = align;
  ctx.textBaseline = "alphabetic";
  if (shadow) {
    ctx.shadowColor = "rgba(0,0,0,.85)";
    ctx.shadowBlur = 10;
    ctx.shadowOffsetY = 2;
  }
  ctx.fillStyle = color;
  ctx.fillText(text, x, y, maxW);
  ctx.restore();
}

export function titleCard(ctx, W, H, cfg, alpha, k = 1) {
  if (alpha <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  const cy = H * 0.46;
  emblem(ctx, W / 2, cy - 170, 38);
  goldText(ctx, cfg.title.toUpperCase(), W / 2, cy, 118, { track: 0.06 + 0.06 * easeOut(k) });
  ornament(ctx, W / 2, cy + 44, 360, smooth(k * 1.4 - 0.2));
  if (cfg.subtitle) plainText(ctx, cfg.subtitle, W / 2, cy + 108, `italic 46px ${SERIF}`, INK, { track: 0.5 });
  ctx.restore();
}

export function endCard(ctx, W, H, cfg, lines, alpha, k = 1) {
  if (alpha <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  const cy = H * 0.42;
  emblem(ctx, W / 2, cy - 160, 36);
  goldText(ctx, cfg.title.toUpperCase(), W / 2, cy, 104, { track: 0.11 });
  ornament(ctx, W / 2, cy + 40, 340);
  if (cfg.subtitle) plainText(ctx, cfg.subtitle, W / 2, cy + 102, `italic 42px ${SERIF}`, INK, { track: 0.4 });
  ctx.globalAlpha = alpha * smooth(k * 2);
  plainText(ctx, lines.facts, W / 2, cy + 196, `600 38px ${SANS}`, GOLD_HI, { track: 1.5 });
  const cta = cfg.url || lines.fallback;
  if (cta) {
    ctx.globalAlpha = alpha * smooth(k * 2 - 0.4);
    plainText(ctx, cta, W / 2, cy + 290, `600 ${cfg.url ? 54 : 44}px ${SANS}`, "#ffffff", { track: cfg.url ? 1 : 3 });
  }
  ctx.restore();
}

function titleLayout(ctx, text, maxW, wrap) {
  const track = 78 * 0.03;
  if (!wrap) return { px: fitPx(ctx, text, 78, "bold", SERIF, track, maxW, 40), lines: [text] };
  const one = fitPx(ctx, text, 78, "bold", SERIF, track, maxW, 56);
  const width = (t, px) => { ctx.save(); ctx.font = `bold ${px}px ${SERIF}`; spacing(ctx, track * (px / 78)); const w = ctx.measureText(t).width; ctx.restore(); return w; };
  if (width(text, one) <= maxW) return { px: one, lines: [text] };
  for (let px = 66; px >= 44; px -= 2) {
    const lines = [];
    let cur = "";
    for (const word of text.split(" ")) {
      if (cur && width(`${cur} ${word}`, px) > maxW) { lines.push(cur); cur = word; } else cur = cur ? `${cur} ${word}` : word;
    }
    lines.push(cur);
    if (lines.length <= 2) return { px, lines };
  }
  return { px: 44, lines: [text] };
}
const LINE = 70;

export function captionHeight(ctx, c, maxW, wrap = true) {
  const lines = c.title ? titleLayout(ctx, c.title, maxW, wrap).lines.length : 0;
  return (c.source ? 58 : 0) + (c.sub ? 70 : 0) + (lines ? 92 + LINE * (lines - 1) : 0) + 60;
}

export function caption(ctx, W, H, c, alpha, p = 1, maxW = W - 192, spot = null) {
  if (alpha <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  const x = 96;
  if (spot) maxW = spot.w;
  const tl = c.title ? titleLayout(ctx, c.title, maxW, !!spot) : null;
  const slide = (1 - easeOut(p)) * 30;
  let y = H - 92 + slide;
  if (spot && spot.side === "mid") {
    const h = captionHeight(ctx, c, maxW);
    ctx.save();
    ctx.fillStyle = ctx.shadowColor = "rgba(5,9,15,.62)";
    ctx.shadowBlur = 70;
    ctx.fillRect(spot.x - 20, spot.y + 10, spot.w + 40, h - 30);
    ctx.restore();
    ctx.translate(spot.x - x, spot.y - (H - 92 - h + 60 - 30) - slide);
  } else if (spot && spot.side === "top") {
    const h = captionHeight(ctx, c, maxW);
    topShade(ctx, W, spot.y + h + 60, 0.9);
    ctx.translate(spot.x - x, spot.y - (H - 92 - h + 60 - 30) - slide);
  } else {
    bottomShade(ctx, W, H, 420, 0.9);
    if (spot) ctx.translate(spot.x - x, 0);
  }
  if (c.source) {
    plainText(ctx, c.source, x, y, `500 ${fitPx(ctx, c.source, 30, 500, SANS, 0.5, maxW, 20)}px ${SANS}`, "#cfc29f", { align: "left", track: 0.5, maxW });
    y -= 58;
  }
  if (c.sub) {
    plainText(ctx, c.sub, x, y, `600 ${fitPx(ctx, c.sub, 42, 600, SANS, 0, maxW, 26)}px ${SANS}`, INK, { align: "left", maxW });
    y -= 70;
  }
  if (tl) {
    const last = y;
    tl.lines.forEach((line, i) => goldText(ctx, line, x, last - (tl.lines.length - 1 - i) * LINE, tl.px, { align: "left", track: 0.03, maxW }));
    y -= 92 + LINE * (tl.lines.length - 1);
  }
  if (c.kicker) {
    ctx.fillStyle = GOLD;
    ctx.fillRect(x, y - 13, 46, 3);
    plainText(ctx, c.kicker.toUpperCase(), x + 62, y, `600 28px ${SANS}`, GOLD_HI, { align: "left", track: 5 });
  }
  ctx.restore();
}

function fitPx(ctx, text, px, weight, family, track, maxW, min) {
  ctx.save();
  let size = px;
  for (; size > min; size -= 2) {
    ctx.font = `${weight} ${size}px ${family}`;
    spacing(ctx, track * (size / px));
    if (ctx.measureText(text).width <= maxW) break;
  }
  ctx.restore();
  return size;
}

export function chip(ctx, x, y, c, alpha, { size = 1 } = {}) {
  if (alpha <= 0) return 0;
  ctx.save();
  ctx.globalAlpha = alpha;
  const h = 76 * size, ic = 58 * size;
  ctx.font = `bold ${36 * size}px ${SERIF}`;
  spacing(ctx, 1.5);
  const lw = ctx.measureText(c.label).width;
  ctx.font = `500 ${25 * size}px ${SANS}`;
  spacing(ctx, 0.4);
  const sw = c.sub ? ctx.measureText(c.sub).width : 0;
  const wdt = h + 18 * size + Math.max(lw, sw) + 34 * size;
  const r = h / 2;
  ctx.beginPath();
  ctx.roundRect(x, y, wdt, h, r);
  const g = ctx.createLinearGradient(0, y, 0, y + h);
  g.addColorStop(0, "rgba(36,54,74,.94)");
  g.addColorStop(1, "rgba(17,26,37,.94)");
  ctx.fillStyle = g;
  ctx.shadowColor = "rgba(0,0,0,.6)";
  ctx.shadowBlur = 18;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.lineWidth = 2;
  ctx.strokeStyle = GOLD;
  ctx.stroke();
  if (c.icon && hasIcon(c.icon)) drawIcon(ctx, c.icon, x + r, y + r, ic, { shadow: true });
  const tx = x + h + 14 * size;
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  ctx.font = `bold ${36 * size}px ${SERIF}`;
  spacing(ctx, 1.5);
  ctx.fillStyle = GOLD_HI;
  ctx.fillText(c.label, tx, y + (c.sub ? 38 : 50) * size);
  if (c.sub) {
    ctx.font = `500 ${25 * size}px ${SANS}`;
    spacing(ctx, 0.4);
    ctx.fillStyle = "#cfc29f";
    ctx.fillText(c.sub, tx, y + 65 * size);
  }
  ctx.restore();
  return h;
}

export function lensLegend(ctx, W, H, A, alpha, B = null, k = 0) {
  if (alpha <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  const wdt = 620, x = W - wdt - 80, y = 70, h = 196;
  ctx.beginPath();
  ctx.roundRect(x, y, wdt, h, 14);
  const g = ctx.createLinearGradient(0, y, 0, y + h);
  g.addColorStop(0, "rgba(36,54,74,.95)");
  g.addColorStop(1, "rgba(15,23,33,.95)");
  ctx.fillStyle = g;
  ctx.shadowColor = "rgba(0,0,0,.6)";
  ctx.shadowBlur = 24;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.lineWidth = 2;
  ctx.strokeStyle = GOLD;
  ctx.stroke();
  ctx.save();
  ctx.clip();
  const rx = x + 34, ry = y + 118, rw = wdt - 68, rh = 22;
  ctx.fillStyle = "rgba(0,0,0,.7)";
  ctx.fillRect(rx - 2, ry - 2, rw + 4, rh + 4);
  const ramp = (L, a) => {
    if (a <= 0) return;
    const rg = ctx.createLinearGradient(rx, 0, rx + rw, 0);
    L.ramp.forEach((c, i) => rg.addColorStop(i / (L.ramp.length - 1), c));
    ctx.globalAlpha = alpha * a;
    ctx.fillStyle = rg;
    ctx.fillRect(rx, ry, rw, rh);
  };
  ramp(A, 1);
  if (B) ramp(B, smooth(k));
  const text = (L, a, dy) => {
    if (a <= 0) return;
    ctx.globalAlpha = alpha * a;
    if (L.icon && hasIcon(L.icon)) drawIcon(ctx, L.icon, x + 58, y + 58 + dy, 66, { shadow: true });
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    ctx.font = `bold 46px ${SERIF}`;
    spacing(ctx, 3);
    ctx.fillStyle = GOLD_HI;
    ctx.fillText(L.name.toUpperCase(), x + 110, y + 62 + dy, wdt - 140);
    ctx.font = `500 23px ${SANS}`;
    spacing(ctx, 0.3);
    ctx.fillStyle = INK_DIM;
    ctx.fillText(L.unit, x + 112, y + 94 + dy, wdt - 140);
    ctx.font = `600 25px ${SANS}`;
    spacing(ctx, 0);
    ctx.fillStyle = INK;
    ctx.fillText(L.lo, rx, ry + rh + 34 + dy * 0.4);
    ctx.textAlign = "right";
    ctx.fillText(L.hi, rx + rw, ry + rh + 34 + dy * 0.4);
  };
  if (B && k > 0) {
    const out = smooth(k / 0.55), inn = smooth((k - 0.45) / 0.55);
    text(A, 1 - out, -28 * out);
    text(B, inn, 28 * (1 - inn));
  } else text(A, 1, 0);
  ctx.restore();
  ctx.restore();
}

export function pulseRing(ctx, x, y, r, alpha, t) {
  if (alpha <= 0) return;
  ctx.save();
  for (let i = 0; i < 2; i++) {
    const p = ((t * 0.9 + i * 0.5) % 1);
    ctx.globalAlpha = alpha * (1 - p) * 0.85;
    ctx.beginPath();
    ctx.arc(x, y, r * (0.75 + 0.6 * p), 0, Math.PI * 2);
    ctx.lineWidth = 5 * (1 - p) + 1.5;
    ctx.strokeStyle = GOLD_HI;
    ctx.shadowColor = "rgba(255,210,120,.9)";
    ctx.shadowBlur = 18;
    ctx.stroke();
  }
  ctx.restore();
}

export function cityPanel(ctx, W, H, P, alpha, slide, tt) {
  if (alpha <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  const pw = 820, x = W - pw - 56 + (1 - easeOut(slide)) * (pw + 80), y = 56, h = H - 112;
  ctx.beginPath();
  ctx.roundRect(x, y, pw, h, 16);
  const g = ctx.createLinearGradient(0, y, 0, y + h);
  g.addColorStop(0, "rgba(30,46,64,.96)");
  g.addColorStop(1, "rgba(12,19,28,.96)");
  ctx.fillStyle = g;
  ctx.shadowColor = "rgba(0,0,0,.7)";
  ctx.shadowBlur = 30;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = GOLD;
  ctx.stroke();
  ctx.save();
  ctx.clip();
  const px = x + 44;
  let cy = y + 92;
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";
  goldText(ctx, P.name.toUpperCase(), px, cy, 64, { align: "left", track: 0.08 });
  if (P.badge) {
    ctx.font = `bold 26px ${SANS}`;
    spacing(ctx, 1.5);
    const bw = ctx.measureText(P.badge.label.toUpperCase()).width + 74;
    const bx = x + pw - 44 - bw, by = cy - 46;
    ctx.beginPath();
    ctx.roundRect(bx, by, bw, 50, 25);
    ctx.fillStyle = P.badge.color;
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "rgba(255,240,200,.7)";
    ctx.stroke();
    if (P.badge.icon && hasIcon(P.badge.icon)) drawIcon(ctx, P.badge.icon, bx + 26, by + 25, 40, { shadow: false });
    ctx.fillStyle = "#fffaf0";
    ctx.fillText(P.badge.label.toUpperCase(), bx + 52, by + 35);
  }
  cy += 40;
  ctx.font = `500 22px ${SANS}`;
  spacing(ctx, 0.3);
  ctx.fillStyle = INK_DIM;
  ctx.fillText(P.full, px, cy, pw - 88);
  cy += 30;
  ctx.fillStyle = "rgba(201,164,92,.5)";
  ctx.fillRect(px, cy, pw - 88, 1.5);
  cy += 66;
  const colW = (pw - 88) / P.stats.length;
  P.stats.forEach(([val, lab], i) => {
    const sx = px + i * colW;
    ctx.font = `bold 46px ${SERIF}`;
    spacing(ctx, 0.5);
    ctx.fillStyle = INK;
    ctx.fillText(val, sx, cy);
    ctx.font = `500 21px ${SANS}`;
    spacing(ctx, 1.2);
    ctx.fillStyle = INK_DIM;
    ctx.fillText(lab.toUpperCase(), sx, cy + 32);
  });
  cy += 74;
  ctx.fillStyle = "rgba(201,164,92,.5)";
  ctx.fillRect(px, cy, pw - 88, 1.5);
  cy += 52;
  ctx.font = `600 24px ${SANS}`;
  spacing(ctx, 4);
  ctx.fillStyle = GOLD_HI;
  ctx.fillText(P.labels?.citizens ?? "CITIZENS", px, cy);
  if (P.highlight) {
    cy += 42;
    ctx.font = `600 30px ${SANS}`;
    spacing(ctx, 0);
    ctx.fillStyle = INK;
    ctx.fillText(P.highlight, px, cy, pw - 88);
  }
  cy += 14;
  const n = Math.max(...P.rows.map((r) => r.figs.length));
  const gap = (pw - 88) / n, fig = Math.min(40, gap * 1.05);
  P.rows.forEach((row, ri) => {
    const ly = cy + 40 + ri * 112;
    ctx.font = `bold 28px ${SERIF}`;
    spacing(ctx, 1);
    ctx.fillStyle = INK;
    ctx.textAlign = "left";
    ctx.fillText(row.label, px, ly);
    if (row.ratio) {
      ctx.font = `bold 34px ${SERIF}`;
      ctx.textAlign = "right";
      ctx.fillStyle = GOLD_HI;
      ctx.fillText(row.ratio, px + pw - 88, ly + 2);
      ctx.textAlign = "left";
    }
    const fy = ly + 44;
    row.figs.forEach((kind, i) => {
      const a = smooth((tt - 0.35 - ri * 0.25 - i * 0.03) / 0.18);
      if (a <= 0) return;
      const fx = px + i * gap + gap / 2;
      const hi = kind === row.hi;
      ctx.save();
      ctx.globalAlpha *= a * (hi || !row.hi ? 1 : 0.4);
      if (hi) {
        const gl = ctx.createRadialGradient(fx, fy, 0, fx, fy, fig * 0.95);
        gl.addColorStop(0, "rgba(255,214,120,.85)");
        gl.addColorStop(0.55, "rgba(236,180,80,.45)");
        gl.addColorStop(1, "rgba(236,180,80,0)");
        ctx.fillStyle = gl;
        ctx.fillRect(fx - fig, fy - fig, fig * 2, fig * 2);
      }
      drawCitizen(ctx, kind, fx, fy - (1 - a) * 8, fig * 1.55, { variant: i, dim: !hi && !!row.hi });
      ctx.restore();
    });
  });
  cy += 40 + P.rows.length * 112 - 26;
  ctx.fillStyle = "rgba(201,164,92,.5)";
  ctx.fillRect(px, cy, pw - 88, 1.5);
  cy += 54;
  ctx.font = `600 24px ${SANS}`;
  spacing(ctx, 4);
  ctx.fillStyle = GOLD_HI;
  ctx.fillText(P.labels?.districts ?? "DISTRICTS", px, cy);
  cy += 26;
  P.districts.forEach((d, i) => {
    const a = smooth((tt - 1.2 - i * 0.25) / 0.3);
    if (a <= 0) return;
    ctx.save();
    ctx.globalAlpha *= a;
    const dy = cy + i * 84;
    if (d.icon && hasIcon(d.icon)) drawIcon(ctx, d.icon, px + 32, dy + 34, 60, { shadow: true });
    ctx.font = `bold 34px ${SERIF}`;
    spacing(ctx, 1);
    ctx.fillStyle = INK;
    ctx.fillText(d.name, px + 82, dy + 30);
    ctx.font = `500 23px ${SANS}`;
    spacing(ctx, 0.2);
    ctx.fillStyle = INK_DIM;
    ctx.fillText(d.line, px + 82, dy + 62, pw - 170);
    ctx.restore();
  });
  ctx.font = `500 19px ${SANS}`;
  spacing(ctx, 0.5);
  ctx.fillStyle = "rgba(185,171,136,.85)";
  ctx.fillText(P.source, px, y + h - 30, pw - 88);
  ctx.restore();
  ctx.restore();
}

function along(pts, len, t) {
  let goal = len * t;
  for (let k = 2; k < pts.length; k += 2) {
    const l = Math.hypot(pts[k] - pts[k - 2], pts[k + 1] - pts[k - 1]);
    if (goal <= l || k === pts.length - 2) {
      const f = l ? Math.min(1, goal / l) : 0;
      return [pts[k - 2] + (pts[k] - pts[k - 2]) * f, pts[k - 1] + (pts[k + 1] - pts[k - 1]) * f];
    }
    goal -= l;
  }
  return [pts[0], pts[1]];
}

export function caravans(ctx, routes, toScreen, sec, alpha, kpx = 1) {
  if (alpha <= 0 || !routes?.length) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.globalCompositeOperation = "lighter";
  for (const rt of routes) {
    if (!rt.pts || !(rt.len > 0)) continue;
    const r = (rt.top ? 4.5 : 3.2) * kpx * (0.8 + 0.4 * (rt.weight ?? 0.5));
    const spacingKm = 420;
    const n = Math.max(1, Math.round(rt.len / spacingKm));
    const speed = 300;
    for (let i = 0; i < n; i++) {
      for (const dir of [1, -1]) {
        let f = ((sec * speed) / rt.len + i / n + (dir < 0 ? 0.5 / n : 0)) % 1;
        if (dir < 0) f = 1 - f;
        const [x, y] = along(rt.pts, rt.len, f);
        const [sx, sy] = toScreen(x, y);
        const g = ctx.createRadialGradient(sx, sy, 0, sx, sy, r * 2.6);
        g.addColorStop(0, "rgba(255,248,224,.95)");
        g.addColorStop(0.3, "rgba(255,206,110,.4)");
        g.addColorStop(1, "rgba(255,170,60,0)");
        ctx.fillStyle = g;
        ctx.fillRect(sx - r * 2.6, sy - r * 2.6, r * 5.2, r * 5.2);
      }
    }
  }
  ctx.restore();
}

export function routeGlow(ctx, rt, toScreen, sec, alpha, widthPx = 8) {
  if (alpha <= 0 || !rt?.pts) return;
  ctx.save();
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.beginPath();
  for (let k = 0; k < rt.pts.length; k += 2) {
    const [x, y] = toScreen(rt.pts[k], rt.pts[k + 1]);
    if (k) ctx.lineTo(x, y); else ctx.moveTo(x, y);
  }
  const pulse = 0.75 + 0.25 * Math.sin(sec * 5);
  ctx.globalCompositeOperation = "lighter";
  ctx.globalAlpha = alpha * 0.5 * pulse;
  ctx.strokeStyle = "rgba(255,190,90,1)";
  ctx.lineWidth = widthPx * 3;
  ctx.shadowColor = "rgba(255,200,110,1)";
  ctx.shadowBlur = widthPx * 3;
  ctx.stroke();
  ctx.shadowBlur = 0;
  ctx.globalAlpha = alpha * pulse;
  ctx.strokeStyle = "rgba(255,244,214,1)";
  ctx.lineWidth = widthPx;
  ctx.stroke();
  ctx.restore();
}
