import { compact, dec, int, money, pct } from "../../../format.js";
import { t } from "../../../i18n.js";
import { signedPct, zl, dataText } from "../../../ui/tx.js";
import { fin } from "./util.js";

export { compact, dec, int, money, pct, signedPct, zl };

export const count3 = (n) => (!fin(n) ? "–" : Math.abs(n) >= 1e4 ? compact(n) : int(n));

export const mw = (v) => (fin(v) ? (Math.abs(v) >= 10000 ? `${dec(v / 1000, v >= 1e5 ? 0 : 1)} GW` : `${int(v)} MW`) : "–");
export const mwFor = (values) => {
  if (!values.some((v) => fin(v) && Math.abs(v) >= 10000)) return mw;
  return (v) => (fin(v) ? `${dec(v / 1000, v !== 0 && Math.abs(v) < 100 ? 2 : 1)} GW` : "–");
};

export function fmtValue(format, v, unit) {
  if (format === "text") return v == null || v === "" ? "–" : String(v);
  if (!fin(v)) return "–";
  switch (format) {
    case "int": case "count": return Math.abs(v) >= 1e6 ? compact(v) : int(v);
    case "zl": case "pln": return zl(v);
    case "money": return money(v);
    case "pct": return pct(v);
    case "signed": return signedPct(v);
    case "lq": return `×${dec(v, 2)}`;
    case "ratio": return `×${dec(v, 1)}`;
    case "years": return `${dec(v, 1)} ${t("adv.u.years_short")}`;
    case "km2": return `${int(v)} km²`;
    case "mw": return mw(v);
    case "float": return Math.abs(v) >= 100 ? int(v) : Math.abs(v) >= 10 ? dec(v, 1) : dec(v, 2);
    default:
      if (unit === "MW") return mw(v);
      return Math.abs(v) >= 1e4 ? compact(v) : Math.abs(v) >= 100 ? int(v) : dec(v, 2);
  }
}

export function fmtCell(format, v, unit) {
  if (format === "text") return v == null || v === "" ? "–" : String(v);
  if (!fin(v)) return "–";
  const a = Math.abs(v);
  switch (format) {
    case "int": case "count": return a >= 1e4 ? compact(v) : int(v);
    case "zl": case "pln": return a >= 1e5 ? money(v) : zl(v);
    case "km2": return a >= 1e5 ? `${compact(v)} km²` : `${int(v)} km²`;
    case "float": return a >= 1e4 ? compact(v) : fmtValue(format, v, unit);
    default: return fmtValue(format, v, unit);
  }
}

export function fmtShort(format, v) {
  if (!fin(v)) return "–";
  switch (format) {
    case "zl": case "pln": case "money": return Math.abs(v) >= 1e5 ? money(v) : int(v);
    case "pct": return `${dec(v * 100, Math.abs(v) < 0.1 && v !== 0 ? 1 : 0)}%`;
    case "signed": return `${v > 0 ? "+" : v < 0 ? "−" : ""}${dec(Math.abs(v * 100), 1)}%`;
    case "lq": case "ratio": return `×${dec(v, 1)}`;
    case "mw": return mw(v);
    case "years": return String(+v.toFixed(0));
    default: return Math.abs(v) >= 1000 ? compact(v) : String(+v.toPrecision(3));
  }
}

export function parseNum(text, format) {
  if (text == null) return null;
  let s = String(text).trim().toLowerCase().replace(/zł|pln/g, "").replace(/\s+/g, "").replace(/^−/, "-").replace(",", ".");
  if (!s) return null;
  let isPct = false;
  if (s.endsWith("%")) { isPct = true; s = s.slice(0, -1); }
  const m = /^(-?\d*\.?\d+)(mld|mln|tys\.?|bln|[kmbt]?)$/.exec(s);
  if (!m) return null;
  const mult = { "": 1, k: 1e3, "tys": 1e3, "tys.": 1e3, m: 1e6, mln: 1e6, b: 1e9, mld: 1e9, t: 1e12, bln: 1e12 }[m[2]] ?? 1;
  let v = parseFloat(m[1]) * mult;
  if ((format === "pct" || format === "signed") && (isPct || Math.abs(v) > 1)) v /= 100;
  return v;
}

export const txt = (obj, field) => dataText(obj, field).replace(/`/g, "");
