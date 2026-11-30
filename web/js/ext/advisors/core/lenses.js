import { t } from "../../../i18n.js";
import { fin, quantile, RAMPS } from "./util.js";
import { LENS } from "../../../palette.js";

const GROWTH_RAMP = LENS.diverging;
const SCIENCE_RAMP = LENS.sequential;

const cache = new WeakMap();

function memo(data, key, make) {
  let m = cache.get(data);
  if (!m) cache.set(data, (m = new Map()));
  if (!m.has(key)) m.set(key, make());
  return m.get(key);
}

const symDomain = (vals, q = 0.03) => {
  const s = vals.filter(fin).map(Math.abs).sort((a, b) => a - b);
  const d = s.length ? quantile(s, 1 - q) : 0.05;
  const r = Math.max(0.005, Math.round(d * 200) / 200);
  return [-r, r];
};
const robust = (vals, q = 0.02) => {
  const s = vals.filter(fin).sort((a, b) => a - b);
  return s.length ? [quantile(s, q), quantile(s, 1 - q)] : [0, 1];
};

export function growthLens(data, by = "cities") {
  return memo(data, `growth-${by}`, () => {
    const { app } = data;
    const lv = data.levels[by === "states" ? "states" : "cities"];
    const n = app.w.grid.size;
    const values = new Array(n).fill(null);
    const yrs = (data.nat.growth_years || []).join("–");
    for (let i = 0; i < n; i++) { const r = lv.rowAtCell(i); const v = r?.v.growth; if (fin(v)) values[i] = v; }
    const name = t(by === "states" ? "adv.lens.growth_states" : "adv.lens.growth_cities");
    return {
      id: `adv-growth-${by}`, group: "people", name, name_pl: name,
      icon: "l-people", emoji: "📈", unit: t("adv.u.change"), unit_pl: t("adv.u.change"), format: "pct", scale: "linear",
      domain: symDomain(lv.rows.map((r) => r.v.growth)), ramp: GROWTH_RAMP, higher_is: "neutral", source: "pl_gus_ludnosc",
      description: t(by === "states" ? "adv.lens.growth_states_desc" : "adv.lens.growth_cities_desc", { years: yrs }),
      description_pl: t(by === "states" ? "adv.lens.growth_states_desc" : "adv.lens.growth_cities_desc", { years: yrs }),
      values,
    };
  });
}

export function scienceLens(data) {
  return memo(data, "science", () => {
    const { app } = data;
    const lv = data.levels.cities;
    const n = app.w.grid.size;
    const values = new Array(n).fill(null);
    for (let i = 0; i < n; i++) { const r = lv.rowAtCell(i); const v = r?.v.science_share; if (fin(v)) values[i] = v; }
    const name = t("adv.lens.science");
    const desc = t("adv.lens.science_desc");
    return {
      id: "adv-science-share", group: "knowledge", name, name_pl: name,
      icon: "l-degrees", emoji: "🔬", unit: t("adv.u.of_employed"), unit_pl: t("adv.u.of_employed"), format: "pct", scale: "linear",
      domain: robust(lv.rows.map((r) => r.v.science_share)), ramp: SCIENCE_RAMP, higher_is: "neutral", source: "pl_gus_praca",
      description: desc, description_pl: desc,
      values,
    };
  });
}

const LENS_GROUP = { people: "people", prosperity: "prosperity", economy: "prosperity", knowledge: "knowledge", life: "life", hazards: "hazards", land: "land", military: "people" };
const LENS_FORMAT = { zl: "pln", money: "pln", signed: "pct", km2: "int", mw: "int", lq: "float", ratio: "float", count: "int" };

export function fieldLens(data, levelId, key) {
  return memo(data, `field-${levelId}-${key}`, () => {
    const lv = data.levels[levelId];
    const f = lv.field(key);
    const n = data.app.w.grid.size;
    const values = new Array(n).fill(null);
    for (let i = 0; i < n; i++) { const r = lv.rowAtCell(i); const v = r?.v[key]; if (fin(v)) values[i] = v; }
    const vals = lv.rows.map((r) => r.v[key]);
    const signed = f.format === "signed";
    return {
      id: `adv-field-${levelId}-${key}`, group: LENS_GROUP[f.group] || "people", name: f.label, name_pl: f.label,
      icon: "layers", emoji: "🗺️", unit: f.unit || "", unit_pl: f.unit || "", format: LENS_FORMAT[f.format] || f.format, scale: "linear",
      domain: signed ? symDomain(vals) : robust(vals), ramp: signed ? GROWTH_RAMP : f.higher_is === "bad" ? RAMPS.heat : SCIENCE_RAMP,
      higher_is: f.higher_is || "neutral", source: f.source || "", description: f.description || "", description_pl: f.description || "",
      values,
    };
  });
}
