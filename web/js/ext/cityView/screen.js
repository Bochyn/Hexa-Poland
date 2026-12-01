import "./texts.js";
import { t, plural } from "../../i18n.js";
import { esc, int, pct, dec } from "../../format.js";
import { compact, field, money, peopleCount, popShort, zl } from "./fmt.js";
import { icon, glyph } from "../../ui/icon.js";
import { growOnce } from "../../ui/motion.js";
import { css } from "../../color.js";
import { isCapital } from "../../world.js";
import { voivodeshipName } from "../../ui/tx.js";
import { sparkline, bar, divergingBar } from "./charts.js";
import { popSeries, rankCount, resourceValue } from "./model.js";
import { citizensHtml, citizensMethodHtml, mountCitizens } from "./citizens.js";
import { badgeHtml, cityDistricts, districtsHtml, districtsMethodHtml } from "./districts.js";
import { metroHtml, metroModel } from "./metro.js";
import { placesHtml } from "./places.js";
import { financeViewHtml, financeScopeShort, financeMethodHtml } from "../../ui/finance.js";
import { sectionCompaniesHtml, companiesNoteHtml, companiesMethodHtml, noCompanies, sizeClassesHtml, showMoreCompanies } from "../../ui/companies.js";
import { powiatLabel, powiatNote, powiatBenchmarks, WORKFORCE_BAR_MAX } from "../../ui/infoPanel.js";

const TABS = [
  ["overview", "cv.tab.overview"],
  ["citizens", "cv.tab.citizens"],
  ["workforce", "cv.tab.workforce"],
  ["finance", "cv.tab.finance"],
  ["districts", "cv.tab.districts"],
  ["places", "cv.tab.places"],
  ["resources", "cv.tab.resources"],
  ["compare", "cv.tab.compare"],
];

const signed = (g, d = 1) => (g == null ? "–" : `${g >= 0 ? "+" : "−"}${dec(Math.abs(g * 100), d)}%`);
const rankCache = new WeakMap();
function countOf(cities, key, tier = "city") {
  if (!Array.isArray(cities)) return 0;
  let m = rankCache.get(cities);
  if (!m) rankCache.set(cities, (m = new Map()));
  const k = `${tier}|${key}`;
  if (!m.has(k)) m.set(k, rankCount(cities, key, tier));
  return m.get(k);
}

export function peerShortName(c) {
  const full = powiatLabel(c);
  if (!full || c?.powiat_rights) return full;
  const stripped = full.replace(/^Powiat\s+/i, "");
  if (stripped === full || !stripped) return full;
  return stripped.charAt(0).toLocaleUpperCase("pl") + stripped.slice(1);
}

export function header(m) {
  const c = m.city, n = m.nation?.nation || {};
  const cities = m.cityList || [];
  const col = css(m.stateRGB);
  const chips = (m.states || []).map((s) => {
    const label = s.index >= 0 ? t("panel.voivodeship.short", { name: voivodeshipName(s.name) }) : s.abbr;
    return s.index >= 0
      ? `<button class="chip" data-state="${s.index}" title="${esc(t("cv.openVoivodeship", { name: voivodeshipName(s.name) }))}">${esc(label)}</button>`
      : `<span class="chip">${esc(label)}</span>`;
  }).join("");

  const g = Number.isFinite(c.growth) ? c.growth : null;
  const yrs = Array.isArray(c.growth_years) ? c.growth_years : null;
  const natGrowth = Number.isFinite(n.growth) ? ` · ${t("cv.nationShort")} ${signed(n.growth)}` : "";
  const growth = g == null ? "" : `<span class="cv-hero-s" title="${esc(t("cv.growth.tip", { period: yrs ? `${yrs[0]}–${yrs[1]}` : t("growth.recent"), nat: signed(n.growth) }))}">
    <span class="${g >= 0 ? "good" : "bad"}">${g >= 0 ? "▲" : "▼"} ${esc(dec(Math.abs(g * 100), 1))}%</span>${yrs ? ` ${esc(t("growth.since", { year: yrs[0] }))}` : ""}${esc(natGrowth)}</span>`;

  const perCap = c.gdp != null && c.population ? c.gdp / c.population : null;
  const natPerCap = n.gdp && n.population ? n.gdp / n.population : null;
  const gdpShare = c.gdp != null && n.gdp ? c.gdp / n.gdp : null;
  const r = c.ranks || {};
  const nPop = countOf(cities, "population");
  const nGdp = countOf(cities, "gdp");

  const subBits = [];
  if (!c.powiat_rights && c.seat_name && powiatLabel(c) !== c.seat_name) {
    const seatPopText = c.seat_population != null && c.seat_population !== c.population
      ? ` (${int(c.seat_population)} ${t("tip.people")})` : "";
    subBits.push(`${powiatNote(c)}${seatPopText}`);
  }
  const gminaN = (c.counties || []).length;
  if (!c.powiat_rights && gminaN > 1) {
    subBits.push(t("cv.gminas.count", { n: gminaN }));
  }

  const nGdpPc = countOf(cities, "gdp_per_capita");
  const popRank = r.population != null
    ? `<span class="cv-hero-rank" title="${esc(t("cv.rank.tip", { label: t("cv.rank.population"), r: r.population, n: nPop }))}">#${esc(r.population)}${nPop ? ` ${esc(t("cv.of", { n: nPop }))}` : ""}</span>`
    : "";
  const gdpRank = r.gdp === 1 && nGdp
    ? `<span class="cv-hero-rank" title="${esc(t("cv.rank.tip", { label: t("yield.gdp"), r: r.gdp, n: nGdp }))}">#${esc(r.gdp)} ${esc(t("cv.of", { n: nGdp }))}</span>`
    : r.gdp_per_capita != null
      ? `<span class="cv-hero-rank" title="${esc(t("cv.rank.tip", { label: t("cv.rank.gdpPerCapita"), r: r.gdp_per_capita, n: nGdpPc }))}">#${esc(r.gdp_per_capita)}${nGdpPc ? ` ${esc(t("cv.of", { n: nGdpPc }))}` : ""} / ${esc(t("cv.perPersonShort"))}</span>`
      : "";
  const gdpSub = perCap != null
    ? `<span class="cv-hero-s">${esc(money(perCap))} / ${esc(t("cv.perPersonShort"))}${
      gdpShare != null && gdpShare >= 0.01
        ? ` · ${esc(pct(gdpShare, 1))} ${esc(t("cv.nationShort"))}`
        : natPerCap ? ` · ${esc(t("cv.nationShort"))} ${esc(money(natPerCap))}` : ""}</span>`
    : "";

  const initialHidden = new Set(["citizens", "finance", "districts"]);
  if (!m.inds?.length) initialHidden.add("workforce");
  if (!m.sites?.length) initialHidden.add("resources");

  return `
  <div class="sheet-grip cv-grip" aria-hidden="true"></div>
  <div class="cv-close-pin">
    <button type="button" class="cv-close" data-close aria-label="${esc(t("cv.close.label"))}" title="${esc(t("cv.close.tip"))}">
      ${icon("close", "✕", { size: 13 })}<kbd class="cv-close-kbd" aria-hidden="true">Esc</kbd>
    </button>
  </div>
  <header class="cv-head" style="--sc:${col}">
    <div class="cv-meta">
      <span class="cv-kind">${esc(t(c.powiat_rights ? "cv.kind.rights" : "cv.kind.land"))}</span>
      ${chips}
    </div>
    <h2 class="cv-name" tabindex="-1">${isCapital(c) ? `<span class="cv-cap" title="${esc(t("cv.capital"))}">★</span> ` : ""}${esc(powiatLabel(c))}</h2>
    <div class="cv-subrow">
      ${subBits.length ? `<span class="cv-sub-txt">${esc(subBits.join(" · "))}</span>` : ""}
      <span class="cv-typeslot" data-ctype></span>
      <span class="cv-metroslot" data-metro></span>
      <button type="button" class="chip cv-cardbtn" data-card title="${esc(t("card.button.tip"))}">${esc(t("card.button"))}</button>
    </div>
    <div class="cv-headline">
      <div class="cv-hero">
        <div class="cv-hero-k"><span>${esc(t("cv.population"))}</span>${popRank}</div>
        <b class="cv-hero-v">${int(c.population)}</b>
        ${growth}
      </div>
      ${c.gdp != null ? `<div class="cv-hero">
        <div class="cv-hero-k"><span>${esc(t("yield.gdp"))}${c.gdp_year ? ` (${esc(c.gdp_year)})` : ""}</span>${gdpRank}</div>
        <b class="cv-hero-v" title="${esc(c.gdp_estimated ? t("cv.gdp.estimated") : "")}">${c.gdp_estimated ? "≈ " : ""}${esc(money(c.gdp))}</b>
        ${gdpSub}
      </div>` : ""}
    </div>
  </header>
  <nav class="cv-tabs" aria-label="${esc(t("cv.tabs.label"))}">
    <div class="cv-tabs-rail">
      ${TABS.map(([id, key]) => `<button type="button" data-tab="${id}"${initialHidden.has(id) ? " hidden" : ""}><span>${esc(t(key))}</span></button>`).join("")}
    </div>
  </nav>`;
}

export function metroLine(city, metros) {
  const mt = city.metro_id && metros?.metros?.find((x) => x.id === city.metro_id);
  if (!mt) return "";
  const key = mt.flag ? "cv.metro.pillApprox" : "cv.metro.pill";
  const tip = mt.flag
    ? t("cv.metro.approx", { pop: compact(mt.population), ratio: dec(mt.ratio, 2), fua: compact(mt.fua_population) })
    : t("cv.metro.tip", { n: mt.members.length });
  return `<span class="cv-metro-pill" title="${esc(tip)}">${esc(t(key, { pop: popShort(mt.population), n: mt.members.length }))}</span>`;
}

function kpiTile(label, value, sub, rank = null, count = 0, tip = "", year = null) {
  const rk = rank != null ? `<span class="cv-kpi-rk">#${esc(int(rank))}${count ? ` ${esc(t("cv.of", { n: count }))}` : ""}</span>` : "";
  return `<div class="cv-kpi"${tip ? ` title="${esc(tip)}"` : ""}>
    <div class="cv-kpi-l"><span>${esc(label)}${year != null ? ` (${esc(year)})` : ""}</span>${rk}</div>
    <div class="cv-kpi-v">${value}</div>
    ${sub ? `<div class="cv-kpi-c">${sub}</div>` : ""}
  </div>`;
}

function overview(m) {
  const c = m.city, n = m.nation?.nation || {};
  const yearOf = (id) => (m.nation?.indicators || []).find((x) => x.id === id)?.year ?? null;
  const bench = powiatBenchmarks(m.cityList);
  const tiles = [];

  if (c.employed != null && c.population > 0) {
    const share = c.employed / c.population;
    const natShare = n.employed != null && n.population > 0 ? n.employed / n.population : null;
    const sub = `${esc(peopleCount(c.employed))}${natShare != null ? ` · ${esc(t("cv.nationShort"))} ${esc(pct(natShare, 0))}` : ""}`;
    tiles.push(kpiTile(t("cv.stat.employed"), esc(pct(share, 0)), sub));
  }

  if (c.unemployment != null) {
    const rk = bench.unemployment?.rankOf(c.unemployment) ?? null;
    const cnt = bench.unemployment?.count || 0;
    const ref = n.unemployment ?? bench.unemployment?.median ?? null;
    const refIsNat = n.unemployment != null;
    let sub = "";
    if (ref != null && ref > 0) {
      const ratio = c.unemployment / ref;
      const qual = ratio <= 0.45 ? `<span class="good">${esc(t("cv.kpi.veryLow"))}</span>`
        : ratio <= 0.85 ? `<span class="good">${esc(t("cv.kpi.below"))}</span>`
          : ratio >= 1.15 ? `<span class="bad">${esc(t("cv.kpi.above"))}</span>`
            : "";
      const refLbl = refIsNat ? `${t("cv.nationShort")} ${pct(ref, 1)}` : t("cv.kpi.medPowiat", { v: pct(ref, 1) });
      sub = qual ? `${qual} · ${esc(refLbl)}` : esc(refLbl);
    }
    tiles.push(kpiTile(t("stat.unemployment"), esc(pct(c.unemployment, 1)), sub, rk, cnt,
      rk != null ? t("cv.kpi.unempRankTip", { r: rk, n: cnt }) : "", yearOf("unemployment")));
  }

  if (c.median_income != null) {
    const rk = bench.median_income?.rankOf(c.median_income) ?? null;
    const cnt = bench.median_income?.count || 0;
    let sub = "";
    if (n.median_income != null && n.median_income > 0) {
      const diff = c.median_income / n.median_income - 1;
      const cls = Math.abs(diff) < 0.03 ? "" : diff > 0 ? "good" : "bad";
      sub = esc(t("cv.vsNationFull", { diff: "\u0001", v: zl(n.median_income) }))
        .replace("\u0001", () => `<span class="${cls}">${esc(signed(diff, 0))}</span>`);
    }
    tiles.push(kpiTile(t("cv.kpi.wage"), esc(zl(c.median_income)), sub, rk, cnt,
      rk != null ? t("cv.rank.tip", { label: t("stat.income"), r: rk, n: cnt }) : "", yearOf("median_wage")));
  }

  if (c.home_value != null) {
    const rk = bench.home_value?.rankOf(c.home_value) ?? null;
    const cnt = bench.home_value?.count || 0;
    const ref = n.home_value ?? bench.home_value?.median ?? null;
    const refIsNat = n.home_value != null;
    let sub = "";
    if (ref != null && ref > 0) {
      const ratio = c.home_value / ref;
      if (refIsNat) {
        sub = `${esc(t("cv.nationShort"))} ${esc(zl(ref))}`;
      } else if (ratio >= 1.5) {
        sub = esc(t("cv.kpi.timesMed", { x: dec(ratio, 1), v: zl(ref) }));
      } else {
        sub = esc(t("cv.kpi.medPowiat", { v: zl(ref) }));
      }
    }
    tiles.push(kpiTile(t("cv.kpi.flatPrice"), esc(zl(c.home_value)), sub, rk, cnt,
      rk != null ? t("cv.rank.tip", { label: t("stat.home"), r: rk, n: cnt }) : "", yearOf("price_m2")));
  }

  const series = popSeries(c);
  const spark = series.length >= 3 ? (() => {
    const ch = series.at(-1).value / series[0].value - 1;
    return `<div class="cv-card">
      <div class="cv-card-top"><span class="cv-card-title">${esc(t("cv.population"))} ${esc(series[0].year)}–${esc(series.at(-1).year)}</span>
        <span class="${ch >= 0 ? "good" : "bad"}">${esc(signed(ch))}</span></div>
      ${sparkline(series, { fmt: (v) => popShort(v), title: t("cv.spark.title", { name: powiatLabel(c) }) })}
    </div>`;
  })() : "";

  const nBench = bench.median_income?.count || bench.unemployment?.count || bench.home_value?.count || countOf(m.cityList, "population");
  const rankNote = tiles.length && nBench ? `<p class="muted cv-note cv-kpi-ranknote">${esc(t("cv.kpi.rankNote", { n: nBench }))}</p>` : "";
  return `
  <section class="cv-sec" id="cv-overview" data-sec="overview" aria-label="${esc(t("cv.tab.overview"))}">
    ${tiles.length ? `<div class="cv-kpis">${tiles.join("")}</div>${rankNote}` : ""}
    ${spark}
  </section>`;
}

function citizensSection() {
  return `
  <section class="cv-sec" id="cv-citizens" data-sec="citizens" aria-labelledby="cv-h-citizens" hidden>
    <h3 id="cv-h-citizens">${esc(t("cv.tab.citizens"))}</h3>
    <div class="cv-citizens" data-citizens></div>
  </section>`;
}

const WF_VISIBLE = 6;
function workforceRow(d) {
  const isSpec = d.lq != null && d.lq >= 1.35 && d.share >= 0.03;
  const w = Math.max(0, Math.min(100, (d.share / WORKFORCE_BAR_MAX) * 100));
  const rightSub = isSpec
    ? `<span class="cv-wf-spec">${esc(t("cv.work.specAvg", { x: dec(d.lq, 1) }))}</span>`
    : `<span>${esc(t("cv.nationShort"))} ${esc(pct(d.natShare, 1))}</span>`;
  return `<div class="cv-wf-row" title="${esc(d.label)}: ${esc(t("cv.work.tip", { n: int(d.jobs), share: pct(d.share, 1), nat: pct(d.natShare, 1) }))}">
    <div class="cv-wf-top">
      <span class="cv-wf-name">${esc(d.short)}</span>
      <span class="cv-wf-pct">${esc(pct(d.share, 1))}</span>
    </div>
    <div class="cv-wf-bar${isSpec ? " spec" : ""}"><i style="width:${w.toFixed(1)}%"></i></div>
    <div class="cv-wf-sub"><span>${esc(peopleCount(d.jobs))}</span>${rightSub}</div>
    <div class="cv-wf-co" data-wf-co="${esc(d.key)}" hidden></div>
  </div>`;
}

function workforce(m) {
  if (!m.inds?.length) return "";
  const top = m.inds.slice(0, WF_VISIBLE).map((d) => workforceRow(d)).join("");
  const rest = m.inds.slice(WF_VISIBLE);
  const extra = rest.length ? `
    <div class="cv-wf-extra" data-wf-extra hidden>${rest.map((d) => workforceRow(d)).join("")}</div>
    <button type="button" class="cv-expand-btn" data-wf-toggle data-more="${esc(t("cv.work.showMore", { n: rest.length }))}" data-less="${esc(t("cv.work.showLess"))}" aria-expanded="false">${esc(t("cv.work.showMore", { n: rest.length }))}</button>` : "";
  return `
  <section class="cv-sec" id="cv-workforce" data-sec="workforce" aria-labelledby="cv-h-workforce">
    <h3 id="cv-h-workforce">${esc(t("cv.tab.workforce"))} <small>${esc(t("cv.work.sub", { n: int(m.city.employed) }))}</small></h3>
    <div class="cv-card">
      <div class="cv-wf-list">${top}${extra}</div>
      <p class="muted cv-note cv-wf-scale">${esc(t("cv.work.scale", { max: "50%" }))}</p>
      <div data-wf-note></div>
      <div data-wf-sizes></div>
    </div>
  </section>`;
}

function gdpIndsHtml(m) {
  const gi = m.gdpInds || [];
  if (!gi.length) return "";
  const maxShare = Math.max(...gi.map((d) => Math.max(d.share, d.natShare)), 0.01);
  const row = (d) => `<div class="cv-ind" title="${esc(d.label)}: ${esc(money(d.value))} (${esc(t("cv.gdp.indTip", { share: pct(d.share), nat: pct(d.natShare) }))})">
    <span class="cv-ind-n">${esc(d.short)}</span>
    <span class="cv-ind-v">${esc(money(d.value))} <small>${esc(pct(d.share, 0))}</small></span>
    ${bar(d.share / maxShare, d.lq != null && d.lq >= 1.25 ? "var(--good)" : "var(--accent)", d.natShare / maxShare)}
  </div>`;
  return `<div class="cv-card">
    <div class="cv-card-top"><span class="cv-card-title">${esc(t("cv.gdp.byIndustry"))}</span><span class="cv-card-meta">${esc(t("cv.gdp.tick"))}</span></div>
    <div class="cv-inds">${gi.slice(0, 6).map(row).join("")}</div>
  </div>`;
}

function financeSectionHost(m) {
  const hasGdpInds = !!(m.gdpInds && m.gdpInds.length);
  return `
  <section class="cv-sec" id="cv-finance" data-sec="finance" aria-labelledby="cv-h-finance"${hasGdpInds ? "" : " hidden"}>
    <h3 id="cv-h-finance">${esc(t("cv.tab.finance"))} <small data-fin-scope></small></h3>
    <div class="cv-fin-wrap" data-finance></div>
    ${gdpIndsHtml(m)}
  </section>`;
}

function districtsSection() {
  return `
  <section class="cv-sec" id="cv-districts" data-sec="districts" aria-labelledby="cv-h-districts" hidden>
    <h3 id="cv-h-districts">${esc(t("cv.dist.heading"))} <small data-dist-count></small></h3>
    <div data-districts></div>
  </section>`;
}

function metroHost(m) {
  if (!m.city.metro_id) return "";
  return `<div class="cv-sec cv-metro-sec" id="cv-metro" data-sec="metro" data-metroblock hidden></div>`;
}

function placesSection() {
  return `
  <section class="cv-sec" id="cv-places" data-sec="places" aria-labelledby="cv-h-places">
    <h3 id="cv-h-places">${esc(t("cv.places.title"))}</h3>
    <div data-places><p class="muted cv-note">${esc(t("cv.places.loading"))}</p></div>
  </section>`;
}

function resources(m) {
  if (!m.sites?.length) return "";
  const list = m.sites.map((s, k) => {
    const ty = s.type;
    const val = resourceValue(s.item, ty, compact);
    const tname = ty ? field(ty, "name") : s.item.type;
    const detail = field(s.item, "detail");
    return `<button type="button" class="cv-site" data-site="${k}" title="${esc(t("cv.site.fly", { name: field(s.item, "name") }))}">
      <span class="cv-med" style="--bg:${esc(ty?.color || "var(--slate-deep)")}">${glyph(ty, 15)}</span>
      <span class="cv-site-t"><b>${esc(field(s.item, "name"))}</b><small>${esc(tname)}${s.item.state ? ` · ${esc(s.item.state)}` : ""}</small>
        ${detail ? `<small class="cv-site-d">${esc(detail)}</small>` : ""}</span>
      <span class="cv-site-v">${esc(val)}<i aria-hidden="true">›</i></span>
    </button>`;
  }).join("");
  const mw = m.sites.filter((s) => s.type?.unit === "MW").reduce((a, s) => a + (s.item.value || 0), 0);
  const word = plural(m.sites.length, [t("cv.site.one"), t("cv.site.few"), t("cv.site.many")]);
  const cap = mw ? ` · ${t("cv.res.capacity", { cap: mw >= 1000 ? `${dec(mw / 1000, 1)} GW` : `${Math.round(mw)} MW` })}` : "";
  return `
  <section class="cv-sec" id="cv-resources" data-sec="resources" aria-labelledby="cv-h-resources">
    <h3 id="cv-h-resources">${esc(t("cv.tab.resources"))} <small>${esc(t("cv.res.count", { n: m.sites.length, word }))}${esc(cap)}</small></h3>
    <div class="cv-sites">${list}</div>
    <p class="muted cv-note">${esc(t("cv.res.note"))}</p>
  </section>`;
}

export function gminasTable(m, data) {
  const c = m.city;
  if (!data || !Array.isArray(data.rows)) return `<p class="muted cv-note">${esc(t("cv.gminas.none"))}</p>`;
  const col = Object.fromEntries(data.columns.map((k, j) => [k, j]));
  const want = new Set(c.counties || []);
  const rows = data.rows.filter((r) => want.has(r[col.geoid])).sort((a, b) => (b[col.population] || 0) - (a[col.population] || 0));
  if (!rows.length) return `<p class="muted cv-note">${esc(t("cv.gminas.empty"))}</p>`;
  const show = rows.slice(0, 8);
  return `<div class="cv-card cv-gm-card">
    <div class="cv-ctable" role="table" aria-label="${esc(t("cv.gminas.title"))}">
      <div class="cv-cr cv-cr-h" role="row"><span role="columnheader">${esc(t("cv.gminas.colName"))}</span><span role="columnheader">${esc(t("cv.gminas.colPeople"))}</span><span role="columnheader">${esc(t("cv.gminas.colDensity"))}</span><span role="columnheader">${esc(t("cv.gminas.colIncome"))}</span></div>
      ${show.map((r, i) => `<div class="cv-cr" role="row">
        <span role="cell" class="cv-cn">${i === 0 ? `<b>${esc(r[col.name])}</b>` : esc(r[col.name])}</span>
        <span role="cell">${esc(compact(r[col.population]))}</span><span role="cell">${r[col.density] != null ? esc(int(r[col.density])) : "–"}</span>
        <span role="cell">${r[col.income] != null ? esc(zl(r[col.income])) : "–"}</span></div>`).join("")}
    </div>
    ${rows.length > show.length ? `<p class="muted cv-note">${esc(t("cv.gminas.more", { n: rows.length - show.length }))}</p>` : ""}
    <p class="cv-note">${esc(t("cv.gminas.note", { vintage: data.vintage || "" }))}</p>
  </div>`;
}

const COMPARE = {
  size: [
    ["cv.cmp.population", (c) => c.population, (v) => popShort(v), "text"],
    ["cv.cmp.gdpPerPerson", (c) => (c.gdp != null && c.population ? c.gdp / c.population : null), money, "text"],
    ["cv.cmp.income", (c) => c.median_income, zl, "text"],
    ["cv.cmp.growth", (c) => (Number.isFinite(c.growth) ? c.growth : null), (v) => signed(v), "div"],
  ],
  work: [
    ["cv.cmp.home", (c) => c.home_value, zl, "bar"],
    ["cv.cmp.jobless", (c) => c.unemployment, (v) => pct(v), "bar"],
    ["cv.cmp.employed", (c) => (c.employed != null && c.population ? c.employed / c.population : null), (v) => pct(v, 0), "bar"],
    ["cv.cmp.production", (c) => (c.yields?.production != null && c.employed ? c.yields.production / c.employed : null), (v) => pct(v, 0), "bar"],
  ],
};

export function compareTable(m, set = "size") {
  const rows = [m.city, ...(m.peers || [])];
  const cols = COMPARE[set] || COMPARE.size;
  const maxAbs = cols.map(([, f]) => Math.max(...rows.map((c) => Math.abs(f(c) ?? 0)), 0.0001));
  return `<div class="cv-card cv-cmp-card"><div class="cv-cmp" role="table" aria-label="${esc(t("cv.cmp.label", { name: powiatLabel(m.city) }))}">
    <div class="cv-cmp-r cv-cmp-h" role="row"><span role="columnheader">${esc(t("cv.cmp.city"))}</span>${cols.map(([key]) => `<span role="columnheader">${esc(t(key))}</span>`).join("")}</div>
    ${rows.map((c, k) => {
      const short = peerShortName(c);
      const full = powiatLabel(c);
      const st = (c.states || []).join("–");
      return `<div class="cv-cmp-r${k === 0 ? " me" : ""}" role="row">
        <span role="cell" class="cv-cmp-nm">${k === 0 ? `<b class="cv-cmp-n" title="${esc(full)}">${esc(short)}</b>` : `<button type="button" class="cv-cmp-n" data-peer="${esc(c.id)}" title="${esc(t("cv.cmp.open", { name: full }))}">${esc(short)}</button>`}${st ? `<small>${esc(st)}</small>` : ""}</span>
        ${cols.map(([, f, fmt, mode], j) => {
          const v = f(c);
          if (mode === "div") {
            const cls = v == null ? "" : v >= 0 ? "good" : "bad";
            return `<span role="cell" class="cv-div-cell"><em class="${cls}">${v == null ? "–" : esc(fmt(v))}</em>${divergingBar(v, maxAbs[j])}</span>`;
          }
          if (mode === "bar") {
            const col = k === 0 ? "var(--navy)" : "var(--slate-mid)";
            return `<span role="cell"><em>${v == null ? "–" : esc(fmt(v))}</em>${bar(v == null ? 0 : Math.abs(v) / maxAbs[j], col)}</span>`;
          }
          return `<span role="cell"><em>${v == null ? "–" : esc(fmt(v))}</em></span>`;
        }).join("")}
      </div>`;
    }).join("")}
  </div></div>`;
}

function compareSection(m) {
  const gminaN = (m.city.counties || []).length;
  const showGminas = gminaN > 1;
  return `
  <section class="cv-sec" id="cv-compare" data-sec="compare" aria-labelledby="cv-h-compare">
    ${showGminas ? `<h3 class="cv-subsec-h">${esc(t("cv.gminas.title"))} <small>${int(gminaN)}</small></h3>
      <div class="cv-gminas" data-gminas><p class="muted cv-note">${esc(t("cv.gminas.loading"))}</p></div>` : ""}
    <div class="cv-cmp-head">
      <h3 id="cv-h-compare">${esc(t("cv.cmp.heading"))} <small>${esc(t("cv.cmp.byPop"))}</small></h3>
      <div class="cv-seg" role="group" aria-label="${esc(t("cv.cmp.metrics"))}">
        <button type="button" data-set="size" aria-pressed="true">${esc(t("cv.cmp.setSize"))}</button>
        <button type="button" data-set="work" aria-pressed="false">${esc(t("cv.cmp.setWork"))}</button>
      </div>
    </div>
    <div data-compare>${compareTable(m, "size")}</div>
  </section>`;
}

function footer(m) {
  const nat = m.nation || {};
  const sup = m.city.jobs_suppressed || [];
  return `<div class="cv-foot">
    <details class="cv-method">
      <summary>${esc(t("cv.method.summary"))}</summary>
      <div class="cv-method-body">
        <p>${esc(t(nat.gdp_vintage ? "cv.foot" : "cv.footNoGdp", { vintage: nat.vintage || "", gdp: nat.gdp_vintage || "", n: countOf(m.cityList, "population") }))}${m.city.gdp_estimated ? ` ${esc(t("cv.econ.estimated"))}` : ""}</p>
        ${sup.length ? `<p>${esc(t("cv.work.suppressed", { sections: sup.join(", ") }))}</p>` : ""}
        <div data-method-cz></div>
        <div data-method-co></div>
        <div data-method-fin></div>
        <div data-method-dist></div>
        <p><a href="#" data-pedia>${esc(t("panel.almanac"))} ›</a></p>
      </div>
    </details>
  </div>`;
}

function stickyOffset(el) {
  const nav = el?.querySelector?.(".cv-tabs");
  const grip = el?.querySelector?.(".cv-grip");
  return (grip?.offsetHeight || 0) + (nav?.offsetHeight || 0);
}

export function goToSection(el, id) {
  const target = id === "economy" ? "finance" : id;
  const sec = el?.querySelector(`[data-sec="${target}"]`);
  if (!sec) return false;
  const align = () => {
    if (sec.hidden) return;
    if (target === "metro") {
      const det = sec.querySelector("details");
      if (det) det.open = true;
    }
    el.scrollTop = Math.max(0, sec.offsetTop - stickyOffset(el) - 4);
    el.onscroll?.();
  };
  align();
  let ro = null, mo = null;
  const stop = () => {
    ro?.disconnect();
    ro = null;
    mo?.disconnect();
    mo = null;
    for (const ev of ["wheel", "touchstart", "keydown", "pointerdown"]) el.removeEventListener(ev, stop);
  };
  for (const ev of ["wheel", "touchstart", "keydown", "pointerdown"]) el.addEventListener(ev, stop, { passive: true });
  if (typeof ResizeObserver === "function") {
    ro = new ResizeObserver(() => { if (sec.isConnected) align(); else stop(); });
    for (const c of el.children) ro.observe(c);
  }
  if (typeof MutationObserver === "function" && sec.hidden) {
    mo = new MutationObserver(() => { if (!sec.isConnected) stop(); else if (!sec.hidden) align(); });
    mo.observe(sec, { attributes: true, attributeFilter: ["hidden"] });
  }
  setTimeout(stop, 4000);
  return true;
}

export function render(el, m, h) {
  el.classList.add("cv-dock");
  growOnce(el, 2000);
  el.style.setProperty("--sc", css(m.stateRGB));
  el.innerHTML = header(m) + overview(m) + citizensSection() + workforce(m) + financeSectionHost(m)
    + districtsSection() + metroHost(m) + placesSection() + resources(m) + compareSection(m) + footer(m);
  el.scrollTop = 0;
  el.querySelectorAll("[data-tab]").forEach((b) => { if (!el.querySelector(`[data-sec="${b.dataset.tab}"]`)) b.remove(); });

  el.querySelector("[data-close]").onclick = () => h.onClose();
  el.querySelector("[data-card]").onclick = () => h.onCard?.();
  el.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => h.onState(+b.dataset.state)));
  el.querySelector("[data-pedia]").onclick = (e) => { e.preventDefault(); h.onPedia(); };

  const wfToggle = el.querySelector("[data-wf-toggle]");
  const wfExtra = el.querySelector("[data-wf-extra]");
  if (wfToggle && wfExtra) {
    wfToggle.onclick = () => {
      const open = wfExtra.hidden;
      wfExtra.hidden = !open;
      wfToggle.setAttribute("aria-expanded", String(open));
      wfToggle.textContent = open ? wfToggle.dataset.less : wfToggle.dataset.more;
    };
  }

  el.querySelectorAll("[data-site]").forEach((b) => {
    const s = m.sites[+b.dataset.site];
    b.onclick = () => h.onSite(s);
    b.onmouseenter = b.onfocus = () => h.onSiteHover(s);
    b.onmouseleave = b.onblur = () => h.onSiteHover(null);
  });

  const cmp = el.querySelector("[data-compare]");
  el.querySelectorAll("[data-set]").forEach((b) => (b.onclick = () => {
    el.querySelectorAll("[data-set]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    cmp.innerHTML = compareTable(m, b.dataset.set);
  }));
  cmp.addEventListener("click", (e) => {
    const b = e.target.closest("[data-peer]");
    if (b) h.onPeer(b.dataset.peer);
  });

  const nav = el.querySelector(".cv-tabs");
  const rail = nav?.querySelector(".cv-tabs-rail");
  const syncRailFade = () => {
    if (!rail) return;
    rail.classList.toggle("has-left", rail.scrollLeft > 2);
    rail.classList.toggle("has-right", rail.scrollLeft + rail.clientWidth < rail.scrollWidth - 2);
  };
  if (rail) {
    rail.addEventListener("scroll", syncRailFade, { passive: true });
    rail.addEventListener("wheel", (e) => {
      if (Math.abs(e.deltaY) > Math.abs(e.deltaX) && rail.scrollWidth > rail.clientWidth) {
        rail.scrollLeft += e.deltaY;
        e.preventDefault();
      }
    }, { passive: false });
  }
  let tabPairs = null;
  const live = () => (tabPairs ??= [...el.querySelectorAll("[data-tab]")]
    .map((b) => ({ b, s: el.querySelector(`[data-sec="${b.dataset.tab}"]`) }))
    .filter((x) => x.s && !x.s.hidden));
  let reaim = 0;
  let chosen = null;
  const stopReaim = () => { clearTimeout(reaim); chosen = null; };
  for (const type of ["pointerdown", "wheel", "keydown"]) el.addEventListener(type, stopReaim, { passive: true });
  el.querySelectorAll("[data-tab]").forEach((b) => (b.onclick = () => {
    const s = el.querySelector(`[data-sec="${b.dataset.tab}"]`);
    if (!s || s.hidden) return;
    chosen = b.dataset.tab;
    runSpy();
    const top = () => Math.max(0, s.offsetTop - stickyOffset(el) - 4);
    el.scrollTo({ top: top(), behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    clearTimeout(reaim);
    reaim = setTimeout(() => { if (s.isConnected && Math.abs(el.scrollTop - top()) > 8) el.scrollTo({ top: top(), behavior: "auto" }); }, 700);
  }));
  const runSpy = () => {
    const items = live();
    if (!items.length) { syncRailFade(); return; }
    const elTop = el.getBoundingClientRect().top;
    const threshold = stickyOffset(el) + 28;
    let k = 0;
    items.forEach((x, j) => {
      const rel = x.s.getBoundingClientRect().top - elTop;
      if (rel <= threshold) k = j;
    });
    if (el.scrollTop > 0 && el.scrollTop + el.clientHeight >= el.scrollHeight - 4) k = items.length - 1;
    const pressed = chosen ? items.findIndex((x) => x.b.dataset.tab === chosen) : -1;
    if (pressed >= 0) k = pressed;
    items.forEach((x, j) => x.b.classList.toggle("on", j === k));
    const active = items[k]?.b;
    if (rail && active && rail.scrollWidth > rail.clientWidth) {
      const left = active.offsetLeft;
      const right = left + active.offsetWidth;
      if (left < rail.scrollLeft + 20) rail.scrollLeft = Math.max(0, left - 20);
      else if (right > rail.scrollLeft + rail.clientWidth - 24) rail.scrollLeft = right - rail.clientWidth + 24;
    }
    syncRailFade();
  };
  let spyRaf = 0;
  const spy = () => { tabPairs = null; runSpy(); };
  el.onscroll = () => {
    if (spyRaf) return;
    if (typeof requestAnimationFrame === "function") spyRaf = requestAnimationFrame(() => { spyRaf = 0; runSpy(); });
    else runSpy();
  };
  spy();

  const czSec = el.querySelector("[data-sec=citizens]");
  const czTab = el.querySelector("[data-tab=citizens]");
  const czHost = el.querySelector("[data-citizens]");
  const czMethod = el.querySelector("[data-method-cz]");
  const showCitizens = (data) => {
    if (!czHost.isConnected) return;
    const html = citizensHtml(m, data ?? null, { inlineRule: false });
    czHost.innerHTML = html;
    czSec.hidden = !html;
    if (czTab) czTab.hidden = !html;
    if (czMethod) czMethod.innerHTML = html ? citizensMethodHtml(data) : "";
    if (html) mountCitizens(czHost, m, data);
    spy();
  };
  Promise.resolve(h.loadData?.("citizens")).then(showCitizens, () => showCitizens(null));

  const coHosts = [...el.querySelectorAll("[data-wf-co]")];
  const coNote = el.querySelector("[data-wf-note]");
  const coSizes = el.querySelector("[data-wf-sizes]");
  const coMethod = el.querySelector("[data-method-co]");
  if (coHosts.length) Promise.resolve(h.loadData?.("companies")).then(async (file) => {
    if (!file?.cities?.[m.city.id] || !coHosts[0].isConnected) return;
    const [logos, srcLoaded] = await Promise.all([
      Promise.resolve(h.loadData?.("logos")).catch(() => null),
      m.sources ? m.sources : Promise.resolve(h.loadData?.("sources")).catch(() => []),
    ]);
    if (!coHosts[0].isConnected) return;
    const sources = Array.isArray(srcLoaded) ? srcLoaded : [];
    for (const host of coHosts) {
      const html = sectionCompaniesHtml(file, m.city.id, host.dataset.wfCo, logos);
      host.innerHTML = html;
      host.hidden = !html;
      host.onclick = (e) => {
        const more = e.target.closest("[data-co-more]");
        if (more) showMoreCompanies(more.closest(".co-sec"));
      };
    }
    if (coNote) coNote.innerHTML = companiesNoteHtml(file, sources, { none: noCompanies(file, m.city.id) });
    if (coSizes) coSizes.innerHTML = sizeClassesHtml(file, m.city.id, sources);
    if (coMethod) coMethod.innerHTML = companiesMethodHtml(file, sources);
  }, () => {});

  const finSec = el.querySelector("[data-sec=finance]");
  const finTab = el.querySelector("[data-tab=finance]");
  const finHost = el.querySelector("[data-finance]");
  const finScope = el.querySelector("[data-fin-scope]");
  const finMethod = el.querySelector("[data-method-fin]");
  Promise.resolve(h.loadData?.("finance")).then(async (fin) => {
    if (!finHost.isConnected || !fin?.cities?.[m.city.id]) return;
    const complete = fin.cit?.progress?.complete === true;
    const [logos, srcLoaded] = await Promise.all([
      complete ? Promise.resolve(h.loadData?.("logos")).catch(() => null) : null,
      m.sources ? m.sources : Promise.resolve(h.loadData?.("sources")).catch(() => []),
    ]);
    if (!finHost.isConnected) return;
    const sources = Array.isArray(srcLoaded) ? srcLoaded : [];
    const html = financeViewHtml(m.city.id, fin, { sources, logos });
    if (!html) return;
    finHost.innerHTML = html;
    if (finScope) finScope.textContent = financeScopeShort(m.city.id, fin);
    if (finMethod) finMethod.innerHTML = financeMethodHtml(m.city.id, fin, { sources });
    finSec.hidden = false;
    if (finTab) finTab.hidden = false;
    spy();
  }, () => {});

  const dSec = el.querySelector("[data-sec=districts]");
  const dHost = el.querySelector("[data-districts]");
  const dTab = el.querySelector("[data-tab=districts]");
  const dCount = el.querySelector("[data-dist-count]");
  const dMethod = el.querySelector("[data-method-dist]");
  const typeSlot = el.querySelector("[data-ctype]");
  const showDistricts = (dd, mil) => {
    if (!dHost.isConnected) return;
    const list = dd ? cityDistricts(dd, mil, m.city.id, m.nation) : [];
    const html = districtsHtml(m, dd ?? null, mil ?? null, { inlineRule: false });
    dHost.innerHTML = html;
    dSec.hidden = !html;
    if (dTab) dTab.hidden = !html;
    if (dCount) dCount.textContent = list.length ? t("cv.dist.onMapCount", { n: list.length }) : "";
    if (dMethod) dMethod.innerHTML = html ? districtsMethodHtml(dd, list) : "";
    typeSlot.innerHTML = dd ? badgeHtml(m, dd) : "";
    h.onDistricts?.(list);
    spy();
  };
  Promise.all([h.loadData?.("districts"), Promise.resolve(h.loadData?.("military")).catch(() => null)])
    .then(([dd, mil]) => showDistricts(dd, mil), () => showDistricts(null, null));

  const metroSlot = el.querySelector("[data-metro]");
  if (m.city.metro_id) {
    const mHost = el.querySelector("[data-metroblock]");
    const byId = new Map((m.cityList || []).map((c) => [c.id, c]));
    Promise.all([h.loadData?.("metros"), Promise.resolve(h.loadData?.("districts")).catch(() => null)]).then(([data, dd]) => {
      if (!metroSlot.isConnected) return;
      metroSlot.innerHTML = metroLine(m.city, data);
      const html = metroHtml(metroModel(m.city, data, dd, byId), m.nation);
      if (mHost) {
        mHost.innerHTML = html;
        mHost.hidden = !html;
      }
      spy();
    }, () => {});
    mHost?.addEventListener("click", (e) => {
      const b = e.target.closest("[data-peer]");
      if (b) h.onPeer(b.dataset.peer);
    });
  }

  const pSec = el.querySelector("[data-sec=places]");
  const pHost = el.querySelector("[data-places]");
  const pTab = el.querySelector("[data-tab=places]");
  let placesAsked = false;
  const loadPlaces = () => {
    if (placesAsked) return;
    placesAsked = true;
    Promise.all([h.loadData?.("places"), Promise.resolve(h.loadData?.("club_logos")).catch(() => null)]).then(([file, logos]) => {
      if (!pHost.isConnected) return;
      const { html, places, gminaPlaces } = placesHtml(file, m.city.id, m.sources || h.sources, logos);
      if (!html) { pSec.hidden = true; if (pTab) pTab.hidden = true; spy(); return; }
      pHost.innerHTML = html;
      pHost.onclick = (e) => {
        const b = e.target.closest("[data-place]");
        if (b) return h.onPlace?.(places[+b.dataset.place]);
        const g = e.target.closest("[data-gmina]");
        if (g) h.onPlace?.(gminaPlaces[+g.dataset.gmina]);
      };
      spy();
    }, () => { pSec.hidden = true; if (pTab) pTab.hidden = true; spy(); });
  };
  pTab?.addEventListener("click", loadPlaces);
  if (typeof IntersectionObserver === "function") {
    const io = new IntersectionObserver((es) => { if (es.some((x) => x.isIntersecting)) { io.disconnect(); loadPlaces(); } }, { root: el });
    io.observe(pSec);
  } else loadPlaces();

  const gHost = el.querySelector("[data-gminas]");
  if (gHost) {
    Promise.resolve(h.loadCounties()).then((data) => {
      if (gHost.isConnected) gHost.innerHTML = gminasTable(m, data);
    }, () => { if (gHost.isConnected) gHost.innerHTML = `<p class="muted cv-note">${esc(t("cv.gminas.none"))}</p>`; });
  }
}
