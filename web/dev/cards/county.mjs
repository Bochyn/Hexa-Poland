import { makeGrid } from "../../js/hex.js";
import { NAMES, T, PATTERNS, ordEn } from "./texts.mjs";
import { slugify, countySlug } from "../../js/slug.js";
import { seatKind } from "../../js/country.js";

export { PATTERNS };

const LOCALE = { pl: "pl-PL", en: "en-GB" };
const SKIP_INDICATORS = new Set(["median_age_youngest"]);
const LEAD_PRIORITY = ["median_wage", "price_m2", "higher_education", "growth", "unemployment", "density", "workers_science"];
const nfCache = new Map();
function nf(lang, digits) {
  const key = lang + digits;
  if (!nfCache.has(key)) nfCache.set(key, new Intl.NumberFormat(LOCALE[lang], { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: "always" }));
  return nfCache.get(key);
}
const ok = (v) => typeof v === "number" && Number.isFinite(v);
const num = (lang, v, digits = 0) => nf(lang, digits).format(v).replace(/^[-\u2212](0(?:[.,]0+)?)$/, "$1");
const cap = (s) => s.charAt(0).toLocaleUpperCase("pl") + s.slice(1);
const NBSP = " ";

export function money(v, lang) {
  if (!ok(v)) return null;
  const u = T[lang].money, a = Math.abs(v);
  let n, unit;
  if (a >= 1e9) [n, unit] = [num(lang, v / 1e9, 2), u.bn];
  else if (a >= 1e6) [n, unit] = [num(lang, v / 1e6, 1), u.mn];
  else if (a >= 1e3) [n, unit] = [num(lang, v / 1e3, 0), u.k];
  else [n, unit] = [num(lang, v, 0), u.one];
  return lang === "pl" ? `${n}${NBSP}${unit}` : `PLN ${n}${unit ? " " + unit : ""}`;
}
const zl = (v, lang) => (ok(v) ? (lang === "pl" ? `${num(lang, v)}${NBSP}zł` : `PLN ${num(lang, v)}`) : null);
const percent = (v, lang, d = 1) => (ok(v) ? `${num(lang, v * 100, d)}%` : null);

function formatValue(format, v, lang) {
  if (!ok(v)) return null;
  if (format === "pct") return percent(v, lang);
  if (format === "pln") return zl(Math.round(v), lang);
  if (format === "float" || format === "years") return num(lang, v, 1);
  return num(lang, v, 0);
}

const ordinal = (lang, r) => (lang === "pl" ? `${r}.` : ordEn(r));

export function buildContext(raw) {
  if (raw._built) return raw;
  const { cities, nation, world, finance } = raw;
  const list = cities.filter((c) => c.tier === "city");
  const byId = new Map(cities.map((c) => [c.id, c]));
  const indicators = nation.indicators || [];
  const of = {};
  for (const ind of indicators) of[ind.id] = list.filter((c) => ok(c.indicators?.[ind.id])).length;
  const stateByAbbr = new Map(world.states.map((s) => [s.abbr, s.name]));

  const grid = makeGrid(world.grid);
  const powiatOfCell = new Array(grid.size).fill(null);
  const cells = new Map(list.map((c) => [c.id, []]));
  world.county.forEach((ci, cell) => {
    const p = ci >= 0 ? world.counties[ci]?.powiat : null;
    if (p && cells.has(p)) { powiatOfCell[cell] = p; cells.get(p).push(cell); }
  });
  const fallback = new Set();
  for (const c of list) {
    if (cells.get(c.id).length) continue;
    fallback.add(c.id);
    cells.set(c.id, [...new Set([c.cell, ...(c.footprint || [])].filter((x) => Number.isInteger(x)))]);
  }
  const nb = new Map(list.map((c) => [c.id, new Set()]));
  const link = (a, b) => { if (a && b && a !== b && nb.has(a) && nb.has(b)) { nb.get(a).add(b); nb.get(b).add(a); } };
  for (const c of list) {
    for (const cell of cells.get(c.id)) {
      if (fallback.has(c.id)) link(c.id, powiatOfCell[cell]);
      for (let d = 0; d < 6; d++) {
        const n = grid.neighbour(cell, d);
        if (n >= 0) link(c.id, powiatOfCell[n]);
      }
    }
  }
  const collator = new Intl.Collator("pl");
  const neighbourIds = new Map([...nb].map(([id, set]) => [id, [...set].sort((a, b) => collator.compare(baseName(byId.get(a)), baseName(byId.get(b))))]));

  return { ...raw, _built: true, list, byId, indicators, of, stateByAbbr, neighbourIds, nCities: list.length, collator, indicatorById: new Map(indicators.map((i) => [i.id, i])) };
}

function baseName(c) {
  return c.powiat_rights || !c.powiat_name ? c.name : cap(c.powiat_name);
}

function displayName(c, ctx) {
  const slug = ctx?.slugs?.get(c.id);
  const raw = ctx?.stateByAbbr?.get(c.states?.[0]);
  return slug && raw && slug !== countySlug(c) ? `${baseName(c)} (${raw})` : baseName(c);
}

const voivodeshipOf = (ctx, c) => ctx.stateByAbbr.get(c.states?.[0]) ?? null;

function buildFacts(c, ctx, lang) {
  const t = T[lang], n = ctx.nCities, nation = ctx.nation;
  const facts = [];
  if (ok(c.population)) {
    facts.push({ id: "population", label: t.populationLabel, text: num(lang, c.population), unit: t.populationUnit, year: nation.year ?? null,
      rank: c.ranks?.population ?? null, of: n, estimated: false, note: null, rankBasis: null });
  }
  if (ok(c.gdp)) {
    const est = c.gdp_estimated === true;
    facts.push({ id: "gdp", label: t.gdpLabel, text: (est ? "≈ " : "") + money(c.gdp, lang), unit: null, year: c.gdp_year ?? null,
      rank: c.ranks?.gdp ?? null, of: n, estimated: est, note: est ? (lang === "pl" ? nation.rules_pl?.gdp : nation.rules?.gdp) ?? null : null, rankBasis: null });
  }
  const kind = c.powiat_rights ? "city_with_powiat_rights" : "land_powiat";
  for (const ind of ctx.indicators) {
    if (SKIP_INDICATORS.has(ind.id) || ind.comparable === false || ind.not_comparable_between?.includes(kind)) continue;
    const v = c.indicators?.[ind.id];
    if (!ok(v)) continue;
    const flag = c.indicator_flags?.[ind.id] || (ind.estimated === true ? "estimated" : null);
    let text = formatValue(ind.format, v, lang);
    if (text == null) continue;
    if (flag === "estimated") text = "≈ " + text;
    else if (flag === "lower_bound") text = "≥ " + text;
    const unitRaw = (lang === "pl" ? ind.unit_pl ?? ind.unit : ind.unit) ?? null;
    const unit = unitRaw && ind.format === "pln" ? unitRaw.replace(/^(zł|PLN)\s*/, "") || null : unitRaw;
    const note = ind.id === "median_age_oldest" ? t.medianAgeNote : (lang === "pl" ? ind.note_pl ?? ind.note : ind.note) ?? null;
    facts.push({ id: ind.id, label: NAMES[ind.id]?.[lang] ?? ind.id, text, unit, year: ind.year ?? null,
      rank: Number.isInteger(c.indicator_ranks?.[ind.id]) ? c.indicator_ranks[ind.id] : null, of: ctx.of[ind.id] ?? n,
      estimated: flag === "estimated", note, value: v, direction: ind.direction ?? null,
      lowerNote: flag === "lower_bound" ? t.lowerBound : null,
      rankBasis: (lang === "pl" ? ind.label_pl ?? ind.label : ind.label) ?? null });
  }
  return facts;
}

function neighbourSentence(c, ctx, lang, ids) {
  for (const key of LEAD_PRIORITY) {
    const ind = ctx.indicatorById.get(key);
    const mine = c.indicators?.[key];
    if (!ind || !ok(mine) || ind.comparable === false || (ind.estimated === true) || c.indicator_flags?.[key]) continue;
    const others = ids.map((i) => ctx.byId.get(i).indicators?.[key]).filter(ok);
    if (!others.length) continue;
    if (ind.direction !== "asc" && mine <= 0) continue;
    const best = ind.direction === "asc" ? others.every((v) => mine < v) : others.every((v) => mine > v);
    if (!best) continue;
    const label = (lang === "pl" ? ind.label_pl : ind.label) ?? null;
    const value = formatValue(ind.format, mine, lang);
    if (label && value) return T[lang].neighbourBest(ids.length, label, value);
  }
  return null;
}

function buildLead(c, ctx, lang, model) {
  const t = T[lang], n = ctx.nCities;
  const name = model.name, voiv = model.voivodeship;
  const lead = [];
  if (voiv) lead.push(c.powiat_rights ? t.whereRights(name, voiv) : c.seat_name ? t.where(name, voiv, c.seat_name, seatKind(c)) : null);
  const pop = model.facts.find((f) => f.id === "population");
  if (pop && pop.rank) lead.push(t.people(pop.text, t.rankOrd(pop.rank), n));
  else if (pop) lead.push(lang === "pl" ? `Mieszka tu ${pop.text} osób.` : `${pop.text} people live here.`);

  const ranked = model.facts.filter((f) => f.rank && ctx.indicatorById.has(f.id));
  const top = [...ranked].sort((a, b) => a.rank - b.rank);
  const isHigh = (f) => ctx.indicatorById.get(f.id).direction !== "asc" ? !(f.value <= 0) : true;
  const near = top.filter((f) => f.rank <= 50 && isHigh(f)).slice(0, 3);
  if (near.length) {
    lead.push(t.top(near.map((f) => t.topItem(t.rankOrd(f.rank), f.rankBasis, f.estimated, f.of !== n ? f.of : null)), n));
  }
  const lows = ranked.filter((f) => f.rank > f.of - 10).sort((a, b) => (b.rank - b.of) - (a.rank - a.of));
  if (lows.length) {
    const f = lows[0], high = ctx.indicatorById.get(f.id).direction === "asc";
    lead.push((f.estimated ? t.lowEst : t.low)(f.label, t.rankOrd(f.rank), f.of, high));
  }
  const nbs = neighbourSentence(c, ctx, lang, ctx.neighbourIds.get(c.id) || []);
  if (nbs) lead.push(nbs);
  const inc = model.finance?.rows.find((r) => r.id === "income");
  if (inc && inc.perCapita && inc.rank) {
    lead.push((c.powiat_rights ? t.budgetLineRights : t.budgetLine)(model.finance.year, inc.text, inc.perCapita, t.rankOrd(inc.rank), n));
  }
  return lead.filter(Boolean);
}

function buildFinance(c, ctx, lang) {
  const f = ctx.finance, row = f?.cities?.[c.id];
  const total = row?.total;
  if (!total) return null;
  const t = T[lang], pc = total.per_capita || {}, rk = total.rank || {};
  const rows = [];
  for (const id of ["income", "spending", "debt"]) {
    if (!ok(total[id])) continue;
    rows.push({ id, label: t.rows[id], text: money(total[id], lang), perCapita: zl(pc[id], lang), rank: rk[id] ?? null, of: ctx.nCities });
  }
  if (ok(total.capital_share)) rows.push({ id: "capital_share", label: t.rows.capital_share, text: percent(total.capital_share, lang), perCapita: null, rank: rk.capital_share ?? null, of: ctx.nCities });
  if (!rows.length) return null;
  const divisions = (row.divisions || []).slice(0, 3).filter((d) => ok(d.amount)).map((d) => {
    const dv = f.divisions?.[d.code];
    return { code: d.code, name: (lang === "pl" ? dv?.name_pl : dv?.name) ?? dv?.name ?? d.code, text: money(d.amount, lang), share: d.share };
  });
  const ruleText = (id) => { const r = f.rules?.find((x) => x.id === id); return (lang === "pl" ? r?.text_pl : r?.text) ?? null; };
  return { year: f.year, caption: t.financeCaption(f.year, !!c.powiat_rights), rows, divisions, note: ruleText("per_capita"), ranksNote: ruleText("ranks") };
}

function buildCit(c, ctx, lang) {
  const f = ctx.finance, row = f?.cities?.[c.id];
  if (!row || !f.cit || f.cit.progress?.complete === false) return null;
  const cit = f.cit, t = T[lang], pl = lang === "pl";
  const pick = (k) => (pl ? cit[k + "_pl"] : cit[k]) ?? cit[k] ?? null;
  const rules = ["cit_scope", "cit_groups", "cit_persons"].map((id) => { const r = f.rules?.find((x) => x.id === id); return (pl ? r?.text_pl : r?.text) ?? null; }).filter(Boolean);
  const caption = pick("caption"), note = t.citNote;
  if (!row.cit) return { caption, note, rules, companies: [], empty: pick("empty") };
  const companies = (row.cit.companies || []).slice(0, 3).filter((x) => x.name && ok(x.tax_due)).map((x) => {
    const lg = ctx.logos?.logos?.[x.nip];
    return { name: x.name, text: money(x.tax_due, lang), state: !!x.state, stateLabel: x.state ? pick("state_label") : null,
      logo: lg ? { src: "data/" + lg.file, alt: x.name, sourceUrl: lg.source_url ?? null, pageUrl: lg.page_url ?? null, license: lg.license ?? null, author: lg.author ?? null } : null };
  });
  return { caption, note, rules, companies, empty: companies.length ? null : pick("zero") };
}

export function indexSources(rawCtx, lang) {
  const ctx = buildContext(rawCtx);
  return sourceList(["pl_gus_ludnosc", "pl_prg"], ctx, lang);
}

function sourceList(ids, ctx, lang) {
  const byId = new Map((ctx.sources || []).map((s) => [s.id, s]));
  return [...new Set(ids)].filter((id) => byId.has(id)).map((id) => {
    const s = byId.get(id);
    return { id, name: (lang === "pl" ? s.title_pl : null) ?? s.title ?? id, url: s.homepage ?? null };
  });
}

function buildSources(model, ctx, lang) {
  const ids = ["pl_gus_ludnosc", "pl_prg"];
  if (model.facts.some((f) => f.id === "gdp")) ids.push("pl_dbw");
  for (const f of model.facts) { const s = ctx.indicatorById.get(f.id)?.source; if (s) ids.push(s); }
  if (model.finance || model.cit) ids.push(...(ctx.finance?.sources || []));
  return sourceList(ids, ctx, lang);
}

export function countyPage(id, rawCtx, lang) {
  const ctx = buildContext(rawCtx);
  const c = ctx.byId.get(String(id));
  if (!c || c.tier !== "city") return null;
  const rawVoiv = voivodeshipOf(ctx, c);
  const voivodeship = rawVoiv ? T[lang].voivName(rawVoiv) : null;
  const model = {
    id: c.id, lang, slug: ctx.slugs?.get(c.id) ?? c.id, name: displayName(c, ctx), baseName: baseName(c), official: c.powiat_name ?? null,
    kind: c.powiat_rights ? "rights" : "powiat", seat: c.seat_name ?? null, seatKind: seatKind(c),
    voivodeship, voivodeshipSlug: rawVoiv ? slugify(rawVoiv) : null,
    title: "", description: "", lead: [], facts: buildFacts(c, ctx, lang),
    neighbours: (ctx.neighbourIds.get(c.id) || []).map((i) => ({ id: i, slug: ctx.slugs?.get(i) ?? i, name: displayName(ctx.byId.get(i), ctx) })),
    neighboursRule: T[lang].neighboursRule,
    finance: buildFinance(c, ctx, lang), cit: buildCit(c, ctx, lang), sources: [], mapHash: `#city=${c.id}`,
  };
  model.title = PATTERNS.title[lang][0](model);
  model.description = PATTERNS.description[lang][0](model);
  model.lead = buildLead(c, ctx, lang, model);
  model.sources = buildSources(model, ctx, lang);
  return model;
}

export function voivodeships(rawCtx, lang) {
  const ctx = buildContext(rawCtx);
  const groups = ctx.world.states.map((s) => ({ abbr: s.abbr, name: T[lang].voivName(s.name), raw: s.name, slug: slugify(s.name), counties: [] }));
  const byAbbr = new Map(groups.map((g) => [g.abbr, g]));
  for (const c of ctx.list) {
    byAbbr.get(c.states?.[0])?.counties.push({ id: c.id, slug: ctx.slugs?.get(c.id) ?? c.id, name: baseName(c), kind: c.powiat_rights ? "rights" : "powiat", population: c.population ?? null });
  }
  for (const g of groups) g.counties.sort((a, b) => ctx.collator.compare(a.name, b.name));
  return groups.sort((a, b) => ctx.collator.compare(a.raw, b.raw));
}
