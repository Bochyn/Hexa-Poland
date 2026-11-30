import { lang } from "./i18n.js";

const NONE = "–";
const bad = (n) => n == null || Number.isNaN(n);
const pl = () => lang() === "pl";
const group = (digits) => digits.replace(/\B(?=(\d{3})+(?!\d))/g, pl() ? " " : ",");
const sep = (s) => (pl() ? s.replace(".", ",") : s);

export function dec(n, d = 1) {
  if (bad(n)) return NONE;
  const [i, f] = Math.abs(n).toFixed(d).split(".");
  return (n < 0 && /[1-9]/.test(i + (f || "")) ? "-" : "") + group(i) + (f ? sep("." + f) : "");
}

export const int = (n) => (bad(n) ? NONE : dec(Math.round(n), 0));

const STEPS = [[1, "", ""], [1e3, " tys.", "k"], [1e6, " mln", "m"], [1e9, " mld", "bn"], [1e12, " bln", "tn"]];

export function compact(n) {
  if (bad(n)) return NONE;
  const a = Math.abs(n);
  let i = STEPS.findLastIndex(([v]) => a >= v);
  if (i < 0) i = 0;
  const fix = (k) => { const x = a / STEPS[k][0]; return Math.round(x * (x < 10 && k ? 10 : 1)) / (x < 10 && k ? 10 : 1); };
  if (fix(i) >= 1000 && i < STEPS.length - 1) i++;
  const v = fix(i);
  const s = sep(String(v));
  return (n < 0 ? "-" : "") + s + STEPS[i][pl() ? 1 : 2];
}

export const pct = (x, d = 1) => (bad(x) ? NONE : sep((x * 100).toFixed(d)) + "%");

export function money(n) {
  if (bad(n)) return NONE;
  return pl() ? compact(n) + " zł" : "PLN " + compact(n);
}

export function yieldValue(y, v) {
  return y.unit === "pln" ? money(v) : compact(v);
}

export const popShort = (n) => (bad(n) ? NONE : compact(n));

export const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
