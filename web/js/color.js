export function parseHex(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];

const srgbToLin = (v) => {
  v /= 255;
  return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
};

const linToSrgb = (v) => {
  const c = v <= 0.0031308 ? 12.92 * v : 1.055 * (Math.max(0, v) ** (1 / 2.4)) - 0.055;
  return Math.max(0, Math.min(255, c * 255));
};

export function rgbToOklab(c) {
  const lr = srgbToLin(c[0]), lg = srgbToLin(c[1]), lb = srgbToLin(c[2]);
  const l = Math.cbrt(0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb);
  const m = Math.cbrt(0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb);
  const s = Math.cbrt(0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb);
  return [
    0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
  ];
}

export function oklabToRgb(lab) {
  const l = (lab[0] + 0.3963377774 * lab[1] + 0.2158037573 * lab[2]) ** 3;
  const m = (lab[0] - 0.1055613458 * lab[1] - 0.0638541728 * lab[2]) ** 3;
  const s = (lab[0] - 0.0894841775 * lab[1] - 1.2914855480 * lab[2]) ** 3;
  return [
    linToSrgb(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s),
    linToSrgb(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s),
    linToSrgb(-0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s),
  ];
}

export function mixOklab(a, b, t) {
  return oklabToRgb(mix(rgbToOklab(a), rgbToOklab(b), t));
}

export function shade(c, k) {
  return k >= 0 ? mix(c, [255, 255, 255], k) : mix(c, [0, 0, 0], -k);
}

export function desaturate(c, t) {
  const g = 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2];
  return mix(c, [g, g, g], t);
}

export const css = (c, a = 1) =>
  a >= 1 ? `rgb(${c[0] | 0},${c[1] | 0},${c[2] | 0})` : `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;

const oklabStopsCache = new WeakMap();

function oklabStops(stops) {
  let lab = oklabStopsCache.get(stops);
  if (!lab) {
    lab = stops.map(rgbToOklab);
    oklabStopsCache.set(stops, lab);
  }
  return lab;
}

export function rampColor(stops, t) {
  t = Math.min(1, Math.max(0, t));
  const f = t * (stops.length - 1);
  const k = Math.min(stops.length - 2, Math.floor(f));
  const lab = oklabStops(stops);
  return oklabToRgb(mix(lab[k], lab[k + 1], f - k));
}

const toHex = (c) => "#" + c.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");

export function rampHexStops(hexStops, samples = 13) {
  if (!hexStops?.length) return [];
  if (hexStops.length < 2) return [...hexStops];
  const stops = hexStops.map(parseHex);
  return Array.from({ length: samples }, (_, i) => toHex(rampColor(stops, i / (samples - 1))));
}

export const STATE_PALETTE = [
  "#d8483f", "#3b7dd8", "#e2b23a", "#3aa865", "#9a58d0", "#e57c32",
  "#2fb3b0", "#d9549b", "#8cb83a", "#5b6fd8", "#b8653a", "#56c1e6",
].map(parseHex);

export function luminance(c) {
  const f = (v) => {
    v /= 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]);
}

export const smoothstep = (a, b, x) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
