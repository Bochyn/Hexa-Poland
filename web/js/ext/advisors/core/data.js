import "../texts.js";
import { fin, ratio } from "./util.js";
import { powiatLabel } from "../../../ui/infoPanel.js";
import { t } from "../../../i18n.js";
import { muted } from "../../../palette.js";
import { dataText, yieldName, yieldUnit, yieldDesc, levelName, industryName } from "../../../ui/tx.js";

export const LENS_OF = {
  density: "density", income: "income", home_value: "home", poverty: "poverty", median_age: "age", foreign_born: "foreign_born",
  bachelors: "bachelors", sewerage: "sewerage", commute: "commute", homeownership: "homeownership", unemployment: "unemployment",
  forest: "forest", crop: "farmland", developed: "developed", faith: "faith", faith_tradition: "faith_tradition",
  amenities: "amenities", disasters: "disasters", veterans: "veterans",
};
const ROLLUP = ["income", "home_value", "poverty", "median_age", "foreign_born", "bachelors", "sewerage", "commute", "homeownership", "unemployment", "faith", "amenities", "disasters", "veterans"];
const LAND_ROLL = ["forest", "crop", "pasture", "developed"];
export const LAND_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"];
export const landLabel = (k) => t(`adv.land.${k}`);
export const LAND_COLOR = {
  forest: muted("#3f7a3a"), crop: muted("#d2c457"), pasture: muted("#93b852"), grass: muted("#b9b06a"), shrub: muted("#a89a80"), wetland: muted("#4f9a86"), developed: muted("#8c8c9e"),
};
const GROUP_OF = {
  population: "people", density: "people", median_age: "people", foreign_born: "people", growth: "people", veterans: "people", faith: "people", faith_tradition: "people",
  income: "prosperity", median_income: "prosperity", home_value: "prosperity", m2_per_wage: "prosperity", poverty: "prosperity", homeownership: "prosperity", unemployment: "prosperity",
  gdp: "economy", gdp_pc: "economy", employed: "economy",
  bachelors: "knowledge", science_share: "knowledge", sewerage: "life", commute: "life", amenities: "life", disasters: "hazards",
  forest: "land", crop: "land", pasture: "land", developed: "land", land_km2: "land", energy_mw: "energy",
  name: "name", state: "name", metro: "name",
};

export function buildData(app) {
  const { cities: allCities = [], states = [], nation = {}, counties: gminaTable, resources, sources = [] } = app.data;
  const w = app.w;
  const owner = w.raw.owner;
  const countyOf = w.raw.county || [];
  const worldGminas = w.raw.counties || [];
  const n = w.grid.size;
  const nat = nation.nation || {};
  const cities = allCities.filter((c) => c.tier === "city");
  const stateAbbr = states.map((s) => s.abbr);

  const powiatCells = new Map();
  const stateCells = new Map();
  for (let i = 0; i < n; i++) {
    const o = owner[i];
    if (o >= 0) { if (!stateCells.has(o)) stateCells.set(o, []); stateCells.get(o).push(i); }
    const g = countyOf[i];
    const pid = g >= 0 ? worldGminas[g]?.powiat : null;
    if (pid) { if (!powiatCells.has(pid)) powiatCells.set(pid, []); powiatCells.get(pid).push(i); }
  }
  const footprintCity = new Map();
  for (let k = cities.length - 1; k >= 0; k--) for (const c of cities[k].footprint || []) footprintCity.set(c, cities[k]);
  for (const c of cities) if (c.cell != null) footprintCity.set(c.cell, c);

  const srcById = new Map(sources.map((s) => [s.id, s]));

  const F = (key, format, o = {}) => ({
    key, label: o.label ?? t(`adv.f.${key}`), format, unit: o.unit ?? null, higher_is: o.higher_is || "neutral", source: o.source || "",
    description: o.description ?? (o.desc === false ? "" : t(`adv.fd.${key}`)), lens: o.lens || LENS_OF[key] || null,
    group: o.group || GROUP_OF[key] || "other", derived: !!o.derived, dataLevel: o.dataLevel || null, year: o.year || null,
  });
  const fmtOf = (f) => (f === "pln" ? "zl" : f);
  const roll = (k) => {
    const f = gminaTable?.fields?.find((x) => x.key === k);
    if (!f) return null;
    const lvl = f.level || "gmina";
    return F(k, fmtOf(f.format), {
      label: LAND_ROLL.includes(k) ? landLabel(k) : dataText(f, "label"), unit: dataText(f, "unit"), higher_is: f.higher_is, source: f.source || "", year: f.year, dataLevel: lvl, derived: true,
      description: `${dataText(f, "description")} ${t("adv.rollup", { level: levelName(lvl) })}`.trim(),
    });
  };
  const yieldFields = (nation.yields || []).filter((y) => y.key !== "gold").map((y) => F(`y_${y.key}`, "int", {
    label: yieldName(y), unit: yieldUnit(y), description: yieldDesc(y), group: "economy", source: "pl_gus_praca", dataLevel: "powiat",
  }));
  const common = () => [
    F("population", "int", { unit: t("adv.u.people"), source: "pl_gus_ludnosc", dataLevel: "powiat" }),
    F("growth", "signed", { unit: t("adv.u.change"), source: "pl_gus_ludnosc", dataLevel: "powiat", description: t("adv.fd.growth", { years: (nat.growth_years || []).join("–") }) }),
    F("gdp", "money", { unit: t("adv.u.pln_year"), higher_is: "neutral", source: "pl_dbw", dataLevel: "podregion", description: t("adv.fd.gdp", { vintage: nation.gdp_vintage || "" }) }),
    F("gdp_pc", "money", { unit: t("adv.u.pln_per_resident"), higher_is: "good", source: "pl_dbw", derived: true, dataLevel: "podregion" }),
    F("median_income", "zl", { unit: t("adv.u.pln_month"), higher_is: "good", source: "pl_gus_place", dataLevel: "powiat", lens: "income" }),
    F("home_value", "zl", { unit: t("adv.u.pln_m2"), source: "pl_gus_place", dataLevel: "powiat", lens: "home" }),
    F("m2_per_wage", "float", { unit: t("adv.u.m2"), higher_is: "good", derived: true }),
    F("unemployment", "pct", { unit: t("adv.u.registered"), higher_is: "bad", source: "pl_gus_praca", dataLevel: "powiat", lens: "unemployment" }),
    F("employed", "int", { unit: t("adv.u.employed"), source: "pl_gus_praca", dataLevel: "powiat" }),
    F("science_share", "pct", { unit: t("adv.u.of_employed"), derived: true, source: "pl_gus_praca", dataLevel: "powiat" }),
    ...yieldFields,
  ];
  const rolledFields = () => ROLLUP.filter((k) => !["income", "home_value", "unemployment"].includes(k)).concat(LAND_ROLL).map(roll).filter(Boolean);
  const extra = () => [
    F("density", "float", { unit: t("adv.u.per_km2"), derived: true, dataLevel: "gmina", source: "pl_gus_ludnosc" }),
    F("land_km2", "km2", { unit: "km²", derived: true, dataLevel: "gmina", source: "pl_gus_ludnosc" }),
    F("faith_tradition", "text", { source: "pl_nsp_wyznania", dataLevel: "gmina", derived: true }),
    F("energy_mw", "mw", { unit: t("adv.u.mw"), source: "pl_ure_oze", description: t("adv.fd.energy_mw") }),
  ];

  const col = gminaTable ? Object.fromEntries(gminaTable.columns.map((k, j) => [k, j])) : {};
  const byPowiat = new Map();
  if (gminaTable) for (const r of gminaTable.rows) { const p = r[col.powiat]; if (!byPowiat.has(p)) byPowiat.set(p, []); byPowiat.get(p).push(r); }
  const wmean = (list, get, wt) => {
    let s = 0, d = 0;
    for (const x of list) { const v = get(x), q = wt(x); if (fin(v) && fin(q) && q > 0) { s += v * q; d += q; } }
    return d > 0 ? s / d : null;
  };
  const rollGminas = (rows) => {
    const out = {};
    const pop = (r) => r[col.population], land = (r) => r[col.land_km2];
    const popSum = rows.reduce((a, r) => a + (pop(r) || 0), 0), landSum = rows.reduce((a, r) => a + (land(r) || 0), 0);
    out.land_km2 = landSum || null;
    out.density = landSum > 0 ? popSum / landSum : null;
    for (const k of ROLLUP) out[k] = wmean(rows, (r) => r[col[k]], pop);
    for (const k of LAND_ROLL) out[k] = wmean(rows, (r) => r[col[k]], land);
    const tally = new Map();
    for (const r of rows) { const c = r[col.faith_tradition]; if (c != null && fin(pop(r))) tally.set(c, (tally.get(c) || 0) + pop(r)); }
    out.faith_tradition = [...tally].sort((a, b) => b[1] - a[1])[0]?.[0] ?? null;
    return out;
  };
  const tradName = new Map((app.lensById?.get("faith_tradition")?.categories || []).map((c) => [c.id, dataText(c, "name")]));

  const items = resources?.items || [];
  const typeById = new Map((resources?.types || []).map((x) => [x.id, x]));
  const mwByCity = new Map();
  for (const it of items) {
    if (typeById.get(it.type)?.unit !== "MW" || !fin(it.value) || !it.city) continue;
    mwByCity.set(it.city, (mwByCity.get(it.city) || 0) + it.value);
  }
  const metroName = new Map(((app.data.metros?.metros) || []).map((m) => [m.id, m.name]));

  const econ = (o) => ({
    population: o.population ?? null, growth: o.growth ?? null, gdp: o.gdp ?? null, gdp_pc: ratio(o.gdp, o.population),
    median_income: o.median_income ?? null, home_value: o.home_value ?? null, m2_per_wage: ratio(o.median_income, o.home_value),
    unemployment: o.unemployment ?? null, employed: o.employed ?? null,
    science_share: ratio(o.yields?.science, o.employed),
    ...Object.fromEntries((nation.yields || []).filter((y) => y.key !== "gold").map((y) => [`y_${y.key}`, o.yields?.[y.key] ?? null])),
  });

  const stateName = (o) => states[stateAbbr.indexOf(o.states?.[0])]?.name || "";
  const cityRows = cities.map((c) => {
    const g = rollGminas(byPowiat.get(c.id) || []);
    const v = { name: c.name, state: stateName(c), metro: metroName.get(c.metro_id) || null, ...g, ...econ(c), energy_mw: mwByCity.get(c.id) ?? 0 };
    for (const k of ["median_income", "home_value", "unemployment"]) if (!fin(v[k]) && fin(g[k === "median_income" ? "income" : k])) v[k] = g[k === "median_income" ? "income" : k];
    if (v.faith_tradition != null) v.faith_tradition = tradName.get(v.faith_tradition) || v.faith_tradition;
    return { key: c.id, name: powiatLabel(c), seat: c.name, sub: stateName(c), level: "cities", ref: c, v };
  });
  const cellsOfCity = (r) => powiatCells.get(r.key) || (r.ref.footprint?.length ? r.ref.footprint : r.ref.cell != null ? [r.ref.cell] : []);
  const cityByKey = new Map(cityRows.map((r) => [r.key, r]));
  const cityFields = [
    F("name", "text", { label: t("adv.f.city_name"), desc: false }), F("state", "text", { desc: false }), F("metro", "text", { source: "pl_fua", derived: true }),
    ...common(), ...extra(), ...rolledFields(),
  ];
  const citiesLevel = makeLevel({
    id: "cities", label: t("adv.level.cities"), noun: t("adv.noun.city"),
    rows: cityRows, fields: cityFields,
    highlight: (rows, o = {}) => {
      const cells = new Set();
      for (const r of rows) for (const c of cellsOfCity(r)) cells.add(c);
      return { cells, cities: rows.length <= (o.ringMax ?? 30) ? new Set(rows.map((r) => r.key)) : undefined };
    },
    rowAtCell: (cell) => {
      const g = countyOf[cell];
      const p = g >= 0 ? worldGminas[g]?.powiat : null;
      return (p && cityByKey.get(p)) || (footprintCity.get(cell) ? cityByKey.get(footprintCity.get(cell).id) || null : null);
    },
    focus: (row) => app.selectCity(row.ref, { fly: true }),
    cellsOf: cellsOfCity,
  });

  const stateRows = states.map((s, idx) => {
    const mine = cityRows.filter((r) => r.ref.states?.[0] === s.abbr);
    const popOf = (r) => r.v.population;
    const v = { name: s.name, state: s.name, ...econ(s) };
    for (const k of ROLLUP) v[k] = wmean(mine, (r) => r.v[k], popOf);
    if (!fin(v.median_income)) v.median_income = wmean(mine, (r) => r.v.median_income, popOf);
    if (!fin(v.home_value)) v.home_value = wmean(mine, (r) => r.v.home_value, popOf);
    if (!fin(v.unemployment)) v.unemployment = wmean(mine, (r) => r.v.unemployment, popOf);
    v.m2_per_wage = ratio(v.median_income, v.home_value);
    v.land_km2 = mine.reduce((a, r) => a + (r.v.land_km2 || 0), 0) || null;
    v.density = ratio(v.population, v.land_km2);
    for (const k of LAND_ROLL) v[k] = wmean(mine, (r) => r.v[k], (r) => r.v.land_km2);
    for (const k of LAND_KEYS) v[`land_${k}`] = s.land?.[k] ?? null;
    v.energy_mw = s.energy ? s.energy.total : null;
    return { key: s.abbr, name: s.name, sub: "", level: "states", ref: idx, v };
  });
  const landFields = LAND_KEYS.map((k) => F(`land_${k}`, "pct", { label: landLabel(k), unit: t("adv.u.land_share"), source: "pl_clc", group: "land", dataLevel: "hex", lens: k === "forest" ? "forest" : k === "developed" ? "developed" : k === "crop" ? "farmland" : null, description: t("adv.fd.land_cover", { name: landLabel(k).toLowerCase() }) }));
  const statesLevel = makeLevel({
    id: "states", label: t("adv.level.states"), noun: t("adv.noun.state"),
    rows: stateRows,
    fields: [F("name", "text", { label: t("adv.f.state_name"), desc: false }), ...common(), ...extra(), ...rolledFields().filter((f) => !LAND_ROLL.includes(f.key)), ...landFields],
    highlight: (rows) => ({ states: new Set(rows.map((r) => r.ref)) }),
    rowAtCell: (cell) => (owner[cell] >= 0 ? stateRows[owner[cell]] || null : null),
    focus: (row) => app.selectState(row.ref, { fly: true }),
    cellsOf: (row) => stateCells.get(row.ref) || [],
  });

  return {
    app, nation, nat, vintage: nation.vintage || "", gdpVintage: nation.gdp_vintage || "",
    levels: { cities: citiesLevel, states: statesLevel },
    stateCells, powiatCells, footprintCity,
    items, typeById, wmean,
    source: (id) => srcById.get(id) || null,
  };
}

function makeLevel(def) {
  const fieldByKey = new Map(def.fields.map((f) => [f.key, f]));
  const byKey = new Map(def.rows.map((r) => [r.key, r]));
  return {
    ...def,
    byKey,
    field: (k) => fieldByKey.get(k) || null,
    value: (row, k) => row.v[k] ?? null,
    numericFields: () => def.fields.filter((f) => f.format !== "text"),
    addFields(list) {
      for (const f of list) {
        if (fieldByKey.has(f.key)) continue;
        def.fields.push(f);
        fieldByKey.set(f.key, f);
      }
    },
  };
}

const X = (key, format, o = {}) => ({
  key, label: t(`adv.f.${key}`), format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "",
  description: t(`adv.fd.${key}`), lens: o.lens || null, group: o.group || "other", derived: !!o.derived, dataLevel: o.dataLevel || "powiat", year: null,
});

export async function extendData(data, names) {
  const app = data.app;
  const files = Object.fromEntries(await Promise.all(names.map(async (nm) => [nm, await app.loadData(nm).catch(() => null)])));
  data.extended ??= new Set();
  for (const nm of names) {
    if (data.extended.has(nm) || !files[nm]) continue;
    data.extended.add(nm);
    try {
      if (nm === "military") extendMilitary(data, files[nm]);
      if (nm === "districts") extendDistricts(data, files[nm]);
      if (nm === "citizens") extendCitizens(data, files[nm]);
      if (nm === "wonders") extendWonders(data, files[nm]);
      if (nm === "infrastructure") extendInfra(data, files[nm]);
    } catch (err) {
      console.error(`advisors: could not add the ${nm} columns`, err);
    }
  }
  return files;
}

export const powiatOf = (it) => (it.county ? String(it.county).slice(0, 4) : null);

function extendMilitary(data, mil) {
  const { cities, states } = data.levels;
  const count = new Map(), byState = new Map();
  for (const it of mil.installations || []) {
    const p = powiatOf(it);
    if (p) count.set(p, (count.get(p) || 0) + 1);
    if (it.state) byState.set(it.state, (byState.get(it.state) || 0) + 1);
  }
  cities.addFields([
    X("installations", "int", { group: "military", source: "pl_mon_garrisons", unit: t("adv.u.sites") }),
    X("encampment", "text", { group: "military", source: "pl_mon_garrisons" }),
    X("veterans_n", "int", { group: "military", source: "pl_mon_weterani", unit: t("adv.u.people") }),
  ]);
  for (const r of cities.rows) {
    const c = mil.cities?.[r.key];
    r.v.installations = count.get(r.key) || 0;
    r.v.encampment = c?.tier === "fortress" ? t("adv.mil.fortress") : c?.tier === "garrison" ? t("adv.mil.garrison") : null;
    r.v.veterans_n = c?.veterans ?? null;
  }
  states.addFields([X("installations", "int", { group: "military", source: "pl_mon_garrisons", unit: t("adv.u.sites"), dataLevel: "voivodeship" })]);
  for (const r of states.rows) r.v.installations = byState.get(r.key) || 0;
}

function extendDistricts(data, d) {
  const { cities } = data.levels;
  const cat = new Map((d.catalog || []).map((c) => [c.id, c]));
  cities.addFields([
    X("city_type", "text", { group: "districts", source: "pl_gus_praca" }),
    X("districts", "text", { group: "districts", source: "pl_gus_praca" }),
    X("n_districts", "int", { group: "districts", source: "pl_gus_praca" }),
    X("top_industry", "text", { group: "districts", source: "pl_gus_praca" }),
    X("top_lq", "lq", { group: "districts", source: "pl_gus_praca", unit: t("adv.u.lq") }),
  ]);
  for (const r of cities.rows) {
    const c = d.cities?.[r.key];
    const top = c?.top?.[0];
    const badge = c?.badge ? dataText(c.badge, "label") : null;
    Object.assign(r.v, {
      city_type: badge,
      districts: c ? (c.districts || []).map((x) => dataText(cat.get(x.id) || {}, "name") || x.id).join(", ") || null : null,
      n_districts: c ? (c.districts || []).length : null,
      top_industry: top ? `${industryName(data.nation, top.pkd)}${top.lower_bound ? " ≥" : ""}` : null,
      top_lq: top?.lq ?? null,
    });
  }
}

const CZ = [["work", "industry"], ["work", "agriculture"], ["work", "knowledge"], ["work", "public_admin"], ["age", "child"], ["age", "elder"], ["education", "higher"], ["commute", "other_gmina"]];
function extendCitizens(data, cz) {
  const { cities } = data.levels;
  cities.addFields([
    ...CZ.map(([row, key]) => X(`cz_${key}`, "pct", { group: `cz_${row}`, source: "pl_nsp_obywatele", dataLevel: "powiat", unit: t("adv.u.share") })),
    X("cz_median_age", "years", { group: "cz_age", source: "pl_nsp", dataLevel: "powiat", unit: t("adv.u.years") }),
  ]);
  for (const r of cities.rows) {
    const c = cz.cities?.[r.key];
    for (const [row, key] of CZ) r.v[`cz_${key}`] = c?.[row]?.shares?.[key] ?? null;
    r.v.cz_median_age = c?.age?.median ?? null;
  }
}

function extendWonders(data, wd) {
  const { cities } = data.levels;
  const cnt = new Map();
  for (const x of wd.wonders || []) if (x.city && x.category !== "memorial") cnt.set(x.city, (cnt.get(x.city) || 0) + 1);
  cities.addFields([X("wonders_n", "int", { group: "culture", source: "pl_parki" })]);
  for (const r of cities.rows) r.v.wonders_n = cnt.get(r.key) || 0;
}

function extendInfra(data, inf) {
  const { cities } = data.levels;
  const port = new Map(), air = new Map();
  for (const p of inf.ports || []) if (p.city) port.set(p.city, (port.get(p.city) || 0) + (p.tons || 0));
  for (const a of inf.airports || []) if (a.city) air.set(a.city, (air.get(a.city) || 0) + (a.passengers || 0));
  cities.addFields([
    X("port_t", "int", { group: "trade", source: "pl_gus_transport", unit: t("adv.u.tons") }),
    X("air_pax", "int", { group: "trade", source: "pl_gus_transport", unit: t("adv.u.people") }),
  ]);
  for (const r of cities.rows) { r.v.port_t = port.get(r.key) ?? null; r.v.air_pax = air.get(r.key) ?? null; }
}

export function rowsHighlight(level, rows, opts = {}) {
  if (!level || !rows || !rows.length) return null;
  const one = rows.length === 1 ? rows[0] : null;
  const label = opts.label ?? (one ? (one.sub ? `${one.name}, ${one.sub}` : one.name) : "");
  return { ...level.highlight(rows, opts), dimOthers: !!opts.dim, color: opts.color, label };
}
