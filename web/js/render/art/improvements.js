import { bucketPx, deviceScale, getSprite, drawSprite } from "./sprites.js";
import { rgba } from "../../palette.js";

function stamp(ctx, key, x, y, size, box, paint) {
  const k = size / 2;
  const upx = bucketPx(deviceScale(ctx) * k, { min: 3, max: 200 });
  const spr = getSprite(key, upx, box, paint);
  drawSprite(ctx, spr, x, y, k);
}

const BOX = { x0: -1.25, y0: -1.25, x1: 1.25, y1: 1.25 };

function shadow(g, y = 0.78, rx = 0.9, ry = 0.22, a = 0.32) {
  g.fillStyle = `rgba(107,138,146,${a})`;
  g.beginPath();
  g.ellipse(0, y, rx, ry, 0, 0, Math.PI * 2);
  g.fill();
}

function inkStroke(g, upx, wPx = 1.1, col = "rgba(107,138,146,.9)") {
  g.lineWidth = wPx / upx;
  g.strokeStyle = col;
  g.stroke();
}

export function portTier(p) {
  const t = p?.tons;
  return t == null ? 2 : t >= 1e8 ? 0 : t >= 2.5e7 ? 1 : 2;
}

export function drawPort(ctx, x, y, size, { tier = 1, type = "coastal" } = {}) {
  const river = type === "inland";
  stamp(ctx, `imp:port:${tier}:${river ? "r" : "c"}`, x, y, size, BOX, (g, upx) => paintPort(g, upx, tier, river));
}

function paintPort(g, upx, tier, river) {
  g.fillStyle = "#97a9ae";
  g.beginPath();
  g.moveTo(-1.05, 0.45); g.lineTo(1.05, 0.45); g.lineTo(0.95, 0.95); g.lineTo(-0.95, 0.95); g.closePath();
  g.fill();
  g.strokeStyle = "rgba(214,214,214,.75)";
  g.lineWidth = 1 / upx;
  g.beginPath();
  g.moveTo(-0.8, 0.72); g.quadraticCurveTo(-0.65, 0.64, -0.5, 0.72);
  g.moveTo(0.1, 0.84); g.quadraticCurveTo(0.25, 0.76, 0.4, 0.84);
  g.stroke();
  g.fillStyle = "#93a7ac";
  g.beginPath();
  g.rect(-1.0, 0.28, 2.0, 0.2);
  g.fill();
  inkStroke(g, upx, 1);
  g.strokeStyle = "rgba(107,138,146,.6)";
  g.lineWidth = 0.8 / upx;
  g.beginPath();
  for (let k = -0.8; k <= 0.85; k += 0.27) { g.moveTo(k, 0.48); g.lineTo(k, 0.6); }
  g.stroke();
  if (river) {
    g.fillStyle = "#829ba1";
    g.beginPath();
    g.moveTo(-0.95, 0.56); g.lineTo(0.15, 0.56); g.lineTo(0.05, 0.78); g.lineTo(-0.85, 0.78); g.closePath();
    g.fill();
    inkStroke(g, upx, 1);
    g.fillStyle = "#6b8a92";
    g.beginPath();
    g.ellipse(-0.6, 0.57, 0.18, 0.12, 0, Math.PI, 0); g.ellipse(-0.22, 0.57, 0.18, 0.12, 0, Math.PI, 0);
    g.fill();
  } else {
    const box = (bx, by, c) => {
      g.fillStyle = c;
      g.beginPath();
      g.rect(bx, by, 0.36, 0.2);
      g.fill();
      inkStroke(g, upx, 0.9);
    };
    box(-0.95, 0.08, "#99abaf"); box(-0.57, 0.08, "#94a7ac");
    if (tier <= 1) { box(-0.76, -0.12, "#b8c1c3"); box(-0.19, 0.08, "#97a9ae"); }
    if (tier === 0) box(-0.38, -0.12, "#99abaf");
  }
  const col = "#a3b2b6";
  g.strokeStyle = col;
  g.lineCap = "butt";
  if (tier <= 1) {
    const h = tier === 0 ? -0.95 : -0.72;
    g.lineWidth = Math.max(1.6 / upx, 0.09);
    g.beginPath();
    g.moveTo(0.25, 0.3); g.lineTo(0.3, h); g.moveTo(0.75, 0.3); g.lineTo(0.7, h);
    g.stroke();
    g.fillStyle = col;
    g.beginPath();
    g.rect(0.12, h - 0.08, 1.0, 0.14);
    g.fill();
    inkStroke(g, upx, 0.9);
    g.strokeStyle = "rgba(107,138,146,.8)";
    g.lineWidth = 0.9 / upx;
    g.beginPath();
    g.moveTo(1.0, h + 0.06); g.lineTo(1.0, 0.1);
    g.stroke();
    g.fillStyle = "#77929a";
    g.fillRect(0.93, 0.08, 0.14, 0.08);
    g.strokeStyle = "rgba(134,157,163,.9)";
    g.lineWidth = 0.9 / upx;
    g.beginPath();
    g.moveTo(0.27, -0.1); g.lineTo(0.73, h + 0.2); g.moveTo(0.73, -0.1); g.lineTo(0.27, h + 0.2);
    g.stroke();
  } else {
    g.lineWidth = Math.max(1.4 / upx, 0.08);
    g.beginPath();
    g.moveTo(0.45, 0.3); g.lineTo(0.45, -0.55); g.lineTo(0.95, -0.2);
    g.stroke();
    g.strokeStyle = "rgba(107,138,146,.8)";
    g.lineWidth = 0.9 / upx;
    g.beginPath();
    g.moveTo(0.95, -0.2); g.lineTo(0.95, 0.2);
    g.stroke();
  }
  g.fillStyle = "#6b8a92";
  for (const bx of [-0.2, 0.55]) { g.beginPath(); g.arc(bx, 0.3, 0.05, 0, Math.PI * 2); g.fill(); }
}

const HUB_ORDER = { L: 0, M: 1, S: 2, N: 3 };
export const airportTier = (a) => (a?.hub && HUB_ORDER[a.hub] != null ? HUB_ORDER[a.hub] : 4);

export function drawAirport(ctx, x, y, size, { tier = 2 } = {}) {
  stamp(ctx, `imp:air:${tier}`, x, y, size, BOX, (g, upx) => paintAirport(g, upx, tier));
}

function plane(g, upx, x, y, k, rot, col = "#d6d6d6") {
  g.save();
  g.translate(x, y);
  g.rotate(rot);
  g.scale(k, k);
  g.beginPath();
  g.moveTo(0, -1); g.quadraticCurveTo(0.12, -0.9, 0.12, -0.55);
  g.lineTo(0.12, -0.2); g.lineTo(0.95, 0.15); g.lineTo(0.95, 0.32); g.lineTo(0.12, 0.12);
  g.lineTo(0.1, 0.62); g.lineTo(0.38, 0.8); g.lineTo(0.38, 0.92); g.lineTo(0, 0.84);
  g.lineTo(-0.38, 0.92); g.lineTo(-0.38, 0.8); g.lineTo(-0.1, 0.62); g.lineTo(-0.12, 0.12);
  g.lineTo(-0.95, 0.32); g.lineTo(-0.95, 0.15); g.lineTo(-0.12, -0.2); g.lineTo(-0.12, -0.55);
  g.quadraticCurveTo(-0.12, -0.9, 0, -1);
  g.closePath();
  g.fillStyle = col;
  g.fill();
  g.lineWidth = 0.9 / upx / k;
  g.strokeStyle = "rgba(107,138,146,.9)";
  g.stroke();
  g.restore();
}

function paintAirport(g, upx, tier) {
  shadow(g, 0.7, 1.0, 0.26, 0.22);
  g.fillStyle = "rgba(160,176,180,.55)";
  g.beginPath();
  g.ellipse(0, 0.25, 1.08, 0.62, -0.42, 0, Math.PI * 2);
  g.fill();
  const len = tier <= 1 ? 1.12 : tier <= 3 ? 0.95 : 0.88, wid = tier <= 1 ? 0.2 : 0.15;
  g.save();
  g.translate(0, 0.25);
  g.rotate(-0.42);
  g.fillStyle = "#8199a0";
  g.beginPath();
  g.rect(-len, -wid / 2, 2 * len, wid);
  g.fill();
  inkStroke(g, upx, 0.9, "rgba(107,138,146,.8)");
  g.strokeStyle = "#d6d6d6";
  g.lineWidth = Math.max(0.8 / upx, wid * 0.12);
  g.setLineDash([0.12, 0.09]);
  g.beginPath();
  g.moveTo(-len + 0.22, 0); g.lineTo(len - 0.22, 0);
  g.stroke();
  g.setLineDash([]);
  g.lineWidth = 0.8 / upx;
  g.beginPath();
  for (const e of [-1, 1]) for (let k = -2; k <= 2; k++) {
    const yy = (k / 2.6) * (wid / 2);
    g.moveTo(e * (len - 0.04), yy); g.lineTo(e * (len - 0.15), yy);
  }
  g.stroke();
  if (tier === 0) {
    g.fillStyle = "#879ea4";
    g.beginPath();
    g.rect(-len * 0.7, -0.42, 1.4 * len, wid * 0.8);
    g.fill();
    inkStroke(g, upx, 0.8, "rgba(107,138,146,.7)");
  }
  g.restore();
  if (tier <= 2) {
    const tw = tier === 0 ? 0.95 : tier === 1 ? 0.75 : 0.5;
    g.fillStyle = "#d6d6d6";
    g.beginPath();
    g.rect(-0.95, -0.55, tw, 0.34);
    g.fill();
    inkStroke(g, upx, 1);
    g.fillStyle = "#9dadb2";
    g.fillRect(-0.9, -0.48, tw - 0.1, 0.1);
    g.fillStyle = "#d3d4d4";
    g.beginPath();
    g.rect(-0.95 + tw + 0.04, -0.95, 0.16, 0.74);
    g.fill();
    inkStroke(g, upx, 1);
    g.fillStyle = "#9dadb2";
    g.beginPath();
    g.moveTo(-0.95 + tw - 0.01, -1.02); g.lineTo(-0.95 + tw + 0.25, -1.02);
    g.lineTo(-0.95 + tw + 0.22, -0.88); g.lineTo(-0.95 + tw + 0.02, -0.88); g.closePath();
    g.fill();
    inkStroke(g, upx, 0.9);
  } else {
    g.fillStyle = tier === 4 ? "#a9b6ba" : "#bac2c4";
    g.beginPath();
    g.moveTo(-0.95, -0.2); g.lineTo(-0.95, -0.4); g.quadraticCurveTo(-0.65, -0.78, -0.35, -0.4); g.lineTo(-0.35, -0.2);
    g.closePath();
    g.fill();
    inkStroke(g, upx, 1);
    if (tier === 4) {
      g.fillStyle = "#aab7ba";
      g.beginPath();
      g.rect(-0.28, -0.42, 0.24, 0.22);
      g.fill();
      inkStroke(g, upx, 0.9);
    }
  }
  if (tier <= 1 || tier === 4) plane(g, upx, 0.55, -0.35, tier === 0 ? 0.48 : 0.4, 0.55, tier === 4 ? "#d6d6d6" : "#d6d6d6");
}
