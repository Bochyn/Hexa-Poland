import { parseHex, mix, desaturate } from "./color.js";

export const NAVY = "#20303C";
export const GROUND = "#EDEDED";
export const WHITE = "#FFFFFF";
export const SLATE = "#586B71";
export const SLATE_DEEP = "#4A6670";
export const SLATE_MID = "#6B8A92";
export const SLATE_LIGHT = "#90A3A9";
export const RED = "#C8352F";

export const rgba = (hex, a) => {
  const c = parseHex(hex);
  return `rgba(${c[0]},${c[1]},${c[2]},${a})`;
};

export const MAP = Object.freeze({
  ground: GROUND, fog: "#7E8790", sea: NAVY,
  neighbourBorder: "rgba(235,240,244,0.55)", neighbourName: "rgba(240,244,247,0.78)", neighbourNameHalo: "rgba(32,48,60,0.35)", lagoon: NAVY, lake: NAVY, river: NAVY,
  landLight: "#FAFAFA", landDark: "#D9D9D9",
  reliefK: 0.24, aoOut: 0.26, aoIn: 0.17,
  stateBorder: rgba(NAVY, 0.2), nation: rgba(NAVY, 0.5), nationRed: RED,
  label: rgba(NAVY, 0.6), regionLabel: rgba(NAVY, 0.8), labelOnWater: GROUND, halo: "rgba(255,255,255,0.7)",
  layerLo: SLATE_MID, layerHi: "#D6D6D6",
  cityLo: "#B5B5B5", cityHi: WHITE, cityShadow: "rgba(0,0,0,0.25)",
  select: RED, hover: NAVY, dim: rgba(NAVY, 0.4),
  state: "#CDCDCD",
  pill: NAVY, pillText: GROUND, pillRim: SLATE_LIGHT,
  view: RED, viewHalo: WHITE,
  bandEdge: NAVY, bandEdgeHalo: WHITE,
});

export const SELECT = { width: 1.25, dash: [6, 3] };

export const MOTION = Object.freeze({ fast: 150, mid: 250, slow: 500 });

export function prefersReducedMotion() {
  try {
    return typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

let motionTable = null;
function motionDurations() {
  if (motionTable) return motionTable;
  const t = { ...MOTION };
  if (typeof document !== "undefined" && typeof getComputedStyle === "function") {
    try {
      const cs = getComputedStyle(document.documentElement);
      for (const k of Object.keys(t)) {
        const m = /^([\d.]+)(ms|s)$/.exec(cs.getPropertyValue(`--dur-${k}`).trim());
        if (m) t[k] = Math.round(parseFloat(m[1]) * (m[2] === "s" ? 1000 : 1));
      }
    } catch {  }
  }
  return (motionTable = t);
}

export function motionMs(kind, reduced = prefersReducedMotion(), table = null) {
  if (reduced) return 0;
  return (table || motionDurations())[kind] ?? 0;
}

export const easeOut = (t) => 1 - (1 - Math.min(1, Math.max(0, t))) ** 3;

export const BANNER = Object.freeze({
  plate: NAVY, text: GROUND, tab: SLATE_DEEP, tabText: GROUND, line: rgba(GROUND, 0.3),
  medalFace: SLATE_DEEP, medalSym: GROUND, selected: RED, shadow: "rgba(0,0,0,0.22)",
});

const ROAD_NATIONAL = "#D0504A", ROAD_REGIONAL = "#D9605A", RAIL_GREY = "#5A5A5A", ROAD_OUTLINE = "#8E211C";

export const ROADS = Object.freeze({
  motorway: RED, expressway: RED, casing: null,
  national: ROAD_NATIONAL, voivodeship: ROAD_REGIONAL,
  rail: RAIL_GREY, railDash: [5, 3.5],
  plate: RED, plateText: WHITE, plateRim: WHITE,
  plateMinor: WHITE, plateMinorText: NAVY, plateMinorRim: ROAD_NATIONAL,
});

export const ROAD_LINES = {
  motorway: { color: ROADS.motorway, width: 3.2, outline: ROAD_OUTLINE, outlineWidth: 1.4 },
  expressway: { color: ROADS.expressway, width: 2.4, outline: ROAD_OUTLINE, outlineWidth: 1.4 },
  national: { color: ROADS.national, width: 1.5, outline: null, outlineWidth: 0 },
  regional: { color: ROADS.voivodeship, width: 1.0, outline: null, outlineWidth: 0 },
  rail_main: { color: ROADS.rail, width: 1.1, outline: null, outlineWidth: 0 },
  rail_secondary: { color: ROADS.rail, width: 0.8, outline: null, outlineWidth: 0 },
};

export const LENS = Object.freeze({
  sequential: ["#C3D1D6", SLATE_LIGHT, SLATE_MID, SLATE_DEEP, NAVY],
  diverging: ["#9E4A43", "#C99A94", "#E6E6E6", SLATE_LIGHT, NAVY],
  noData: "#A9A9A9",
  neutralSat: 0.2, neutralToGround: 0.75,
  muteSat: 0.35, muteToGround: 0.15,
});

const hex = (c) => "#" + c.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");

export function muted(color) {
  const c = parseHex(color);
  if ((Math.max(...c) - Math.min(...c)) / (Math.max(...c) || 1) < LENS.neutralSat) return hex(mix(c, parseHex(GROUND), LENS.neutralToGround));
  return hex(mix(desaturate(parseHex(color), LENS.muteSat), parseHex(GROUND), LENS.muteToGround));
}

export const RESOURCE = Object.freeze({
  bonus: { face: SLATE_DEEP, rim: "#C3D1D6" },
  luxury: { face: NAVY, rim: SLATE_LIGHT },
  strategic: { face: NAVY, rim: RED },
});

const isDiverging = (lens) => lens.diverging === true || lens.center != null || (lens.domain?.[0] < 0 && lens.domain?.[1] > 0);

export function lensRamp(lens) {
  if (!lens?.ramp) return null;
  if (lens.format === "category") return lens.ramp.map(muted);
  return isDiverging(lens) ? LENS.diverging : LENS.sequential;
}

const INK_LIGHT = Object.freeze({
  text: NAVY, muted: "#34464F", accent: SLATE_DEEP, strong: "#2C434D", danger: "#B02F29", good: "#1A501D", bad: "#8A2A14",
  line: rgba(NAVY, 0.16), lineStrong: rgba(NAVY, 0.34), track: rgba(NAVY, 0.12), panel: "rgba(250,250,250,0.94)",
});

export function ink() {
  if (typeof document === "undefined" || typeof getComputedStyle !== "function") return INK_LIGHT;
  const cs = getComputedStyle(document.documentElement);
  const v = (name, fb) => cs.getPropertyValue(name).trim() || fb;
  return {
    text: v("--text", INK_LIGHT.text), muted: v("--text-muted", INK_LIGHT.muted), accent: v("--accent", INK_LIGHT.accent),
    strong: v("--accent-strong", INK_LIGHT.strong), danger: v("--danger", INK_LIGHT.danger), good: v("--good", INK_LIGHT.good),
    bad: v("--bad", INK_LIGHT.bad), line: v("--line", INK_LIGHT.line), lineStrong: v("--line-strong", INK_LIGHT.lineStrong),
    track: v("--track", INK_LIGHT.track), panel: v("--glass-fill-strong", INK_LIGHT.panel),
  };
}

export const SERIES = Object.freeze([NAVY, SLATE_MID, SLATE_DEEP, SLATE_LIGHT, "#7F8F5F", "#B08A5A", "#7C6A8E", "#5E8C7B", "#A0697A", "#8B8B8B", "#4E7DA8", "#9AA85E"]);

export const SECTION = Object.freeze({
  energy: "#B8715F", economy: SLATE_MID, people: "#A0697A", prosperity: "#5E8C7B", knowledge: "#4E7DA8",
  land: "#7F9A5F", military: "#8796AB", commerce: "#4A9AAB", culture: "#9A6A98", explorer: "#7C6A8E",
});
