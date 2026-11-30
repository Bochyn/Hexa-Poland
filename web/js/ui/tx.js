import { lang, t } from "../i18n.js";
import PL from "../i18n/pl.js";
import EN from "../i18n/en.js";
import { dec, int } from "../format.js";

const has = (key) => key in (lang() === "pl" ? PL : EN);

export const tOr = (key, fallback, vars) => (has(key) ? t(key, vars) : fallback);

export function dataText(obj, field, key) {
  const base = obj?.[field];
  if (lang() === "pl") {
    const pl = obj?.[`${field}_pl`];
    if (pl) return pl;
    return key ? tOr(key, base ?? "") : base ?? "";
  }
  return base ?? (key ? tOr(key, "") : "");
}

export function powiatName(c) {
  const n = c?.powiat_name;
  return n ? n[0].toUpperCase() + n.slice(1) : "";
}

export const voivodeshipName = (name) => (lang() === "pl" || !name ? name ?? "" : name[0].toUpperCase() + name.slice(1));

export const isPln = (u) => /^pln$/i.test(u || "");

export const zl = (n) => (n == null || !Number.isFinite(n) ? "–" : lang() === "pl" ? `${int(n)} zł` : `PLN ${int(n)}`);

export const signedPct = (g, d = 1) => (Number.isFinite(g) ? `${Math.round(Math.abs(g) * 100 * 10 ** d) === 0 ? "" : g >= 0 ? "+" : "−"}${dec(Math.abs(g * 100), d)}%` : "–");

export const yieldName = (y) => dataText(y, "label") || y.key;
export const yieldDesc = (y) => dataText(y, "description");
export const yieldUnit = (y) => dataText(y, "unit");
export const industryName = (nation, k) => dataText({ n: nation?.industries?.[k], n_pl: nation?.industries_pl?.[k] }, "n") || k;
export const levelName = (level) => tOr(`level.${level}`, level);
