import "./texts.js";
import { t } from "../../i18n.js";
import { esc, int, pct, dec } from "../../format.js";
import { popShort, zl } from "./fmt.js";
import { levelName } from "../../ui/tx.js";
import { isTownEntry } from "./model.js";
import { powiatLabel } from "../../ui/infoPanel.js";

const INDICATORS = [
  ["density", "cv.town.density", (v) => `${int(v)} ${t("cv.town.perKm2")}`],
  ["median_age", "cv.town.medianAge", (v) => dec(v, 1)],
  ["income", "stat.income", zl],
  ["unemployment", "stat.unemployment", (v) => pct(v)],
  ["home_value", "stat.home", zl],
  ["commute", "cv.town.commute", (v) => pct(v, 0)],
  ["bachelors", "cv.town.higher", (v) => pct(v, 0)],
  ["foreign_born", "cv.town.foreign", (v) => pct(v, 1)],
];
const OWN = { income: "median_income", home_value: "home_value", unemployment: "unemployment" };

export function gminaRow(counties, geoid) {
  if (!counties?.rows || !geoid) return null;
  const col = Object.fromEntries(counties.columns.map((k, j) => [k, j]));
  const row = counties.rows.find((r) => r[col.geoid] === geoid);
  if (!row) return null;
  const meta = Object.fromEntries((counties.fields || []).map((f) => [f.key, f]));
  return { get: (k) => row[col[k]] ?? null, meta };
}

export function townPanel(city, cityById, counties = null) {
  const parent = isTownEntry(city) ? cityById.get(city.city) || null : null;
  const g = gminaRow(counties, city.counties?.[0] || city.id);
  const indicators = [];
  for (const [key, textKey, fmt] of INDICATORS) {
    const own = OWN[key] ? city[OWN[key]] : null;
    const v = g?.get(key) ?? own ?? null;
    if (v == null || Number.isNaN(v)) continue;
    const meta = g?.meta[key];
    indicators.push({ key, label: t(textKey), text: fmt(v), level: meta?.level || "gmina", year: meta?.year ?? null });
  }
  return {
    name: city.name, population: city.population, level: city.level_population || "town",
    city: parent ? { id: parent.id, name: parent.name, label: powiatLabel(parent), population: parent.population } : null,
    indicators, citizens: null, districts: null,
  };
}

export function townHtml(model) {
  if (!model.indicators.length) return "";
  const rows = model.indicators.map((i) => `<div class="stat-row"><span class="sl">${esc(i.label)} <small class="cv-lv">${esc(levelName(i.level))}${i.year ? ` ${esc(String(i.year))}` : ""}</small></span><span><b>${esc(i.text)}</b></span></div>`).join("");
  return `<h3>${esc(t("cv.town.title", { name: model.name }))}</h3>${rows}<p class="muted">${esc(t("panel.townNote"))}</p>`;
}

export function townLinkText(model) {
  return model.city ? t("cv.town.open", { name: model.city.label || model.city.name, pop: popShort(model.city.population) }) : "";
}
