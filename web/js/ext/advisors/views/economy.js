import { esc, fin, ratio, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { money, pct, signedPct, count3, fmtShort } from "../core/fmt.js";
import { barList, rampLegend, sizeLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, selectBox, mapPicker, sourcesHtml, frameBtn } from "../core/view.js";
import { fieldLens } from "../core/lenses.js";
import { rowsHighlight } from "../core/data.js";
import { icon } from "../../../ui/icon.js";
import { hasIcon } from "../../../icons.js";
import { t } from "../../../i18n.js";
import { industryName, levelName } from "../../../ui/tx.js";
import { SLATE_MID, rgba } from "../../../palette.js";

export const FIELDS = ["gdp", "gdp_pc", "growth", "unemployment", "median_income", "employed"];
export const CITY_MIN = 100000;
const indIcon = (k) => (hasIcon(`i-${k}`) ? icon(`i-${k}`, "•", { size: 14 }) : "");

export function mount(ctx) {
  const { app, data, el, link, params } = ctx;
  const nation = app.data.nation;
  const n = nation.nation || {};
  const cities = data.levels.cities;
  const rows = cities.rows;
  const states = app.data.states || [];
  const sections = Object.keys(nation.industries || {});

  const topInd = sections.map((k) => [k, n.jobs?.[k]]).filter(([, v]) => fin(v)).sort((a, b) => b[1] - a[1])[0];
  el.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.eco.gdp", { year: n.gdp_year || "" }), value: money(n.gdp), sub: t("adv.eco.gdp_sub") },
    { label: t("adv.eco.per_person"), value: money(ratio(n.gdp, n.population)), sub: t("adv.eco.per_person_sub") },
    { label: t("adv.eco.top_section"), long: true, value: topInd ? industryName(nation, topInd[0]) : "–", sub: topInd ? t("adv.eco.of_employed", { share: pct(topInd[1] / n.employed) }) : "" },
  ]));

  const indBody = section(el, { title: t("adv.eco.jobs_title"), kicker: t("adv.eco.jobs_kicker"), note: t("adv.eco.jobs_note") });
  const indRows = sections.filter((k) => fin(n.jobs?.[k])).sort((a, b) => n.jobs[b] - n.jobs[a]).map((k) => ({
    key: k, label: industryName(nation, k), value: n.jobs[k], text: count3(n.jobs[k]), sub: pct(n.jobs[k] / n.employed), icon: indIcon(k),
  }));
  const indBars = barList(indBody, {
    rows: indRows, ariaLabel: t("adv.eco.jobs_title"),
    onHover: (r) => {
      if (!r) return link.hover(null);
      const top = states.map((s, i) => ({ i, v: ratio(s.jobs?.[r.key], s.employed) })).filter((x) => fin(x.v)).sort((a, b) => b.v - a.v).slice(0, 4);
      link.hover({ states: new Set(top.map((x) => x.i)), dimOthers: true });
    },
    onClick: (r) => { setIndustry(r.key); specBody.scrollIntoView({ behavior: "smooth", block: "start" }); },
  });

  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  mapPicker(ctx, mapRow, {
    value: "gdp_pc",
    options: [
      { value: "gdp_pc", label: t("adv.f.gdp_pc"), lens: () => fieldLens(data, "cities", "gdp_pc") },
      { value: "income", label: t("adv.f.median_income"), lens: () => "income" },
      { value: "unemployment", label: t("adv.f.unemployment"), lens: () => "unemployment" },
      { value: "terrain", label: t("adv.terrain"), lens: () => null },
    ],
  });

  const mapBody = section(el, { title: t("adv.eco.map_title"), note: t("adv.eco.map_note") });
  const ppDomain = robustDomain(rows.filter((r) => r.v.population >= CITY_MIN).map((r) => r.v.gdp_pc), 0.03, true) || [30000, 150000];
  const ppColor = colorScale({ type: "seq", domain: ppDomain, ramp: RAMPS.seq });
  const gMax = Math.max(...rows.map((r) => r.v.gdp || 0));
  const bubbles = ctx.bubbles("gdp", {
    rMax: 30, minR: 1.5, alpha: 0.6,
    tip: (b) => `<b>${esc(b.row.name)}</b> <span class="sub">${esc(b.row.sub)}</span><br>${esc(t("adv.eco.tip_gdp"))} <b>${money(b.row.v.gdp)}</b> · ${esc(t("adv.eco.per_person_low"))} <b>${money(b.row.v.gdp_pc)}</b><br>${esc(t("adv.eco.people", { n: count3(b.row.v.population) }))}`,
    onHover: (b) => { table.setHot(b ? b.key : null); scatter.setHot(b ? b.key : null); link.hover(b ? rowsHighlight(cities, [b.row]) : null); },
    onClick: (b) => app.selectCity(b.row.ref),
  });
  const grid = app.w.grid;
  const bubbleItems = rows.filter((r) => fin(r.v.gdp) && r.ref.cell != null).map((r) => ({ key: r.key, x: grid.cx(r.ref.cell), y: grid.cy(r.ref.cell), value: r.v.gdp, color: ppColor(r.v.gdp_pc), row: r }));
  bubbles.set(bubbleItems, { vMax: gMax });
  const showBubbles = document.createElement("label");
  showBubbles.className = "adv-check";
  showBubbles.innerHTML = `<input type="checkbox" checked> ${esc(t("adv.eco.show_circles"))}`;
  showBubbles.querySelector("input").addEventListener("change", (e) => bubbles.set(e.target.checked ? bubbleItems : [], { vMax: gMax }));
  mapBody.appendChild(showBubbles);
  mapBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.seq, domain: ppDomain, fmt: money, label: t("adv.eco.per_person") })
    + sizeLegend([1e10, 1e11, 1e12].filter((v) => v <= gMax), (v) => 30 * Math.sqrt(v / gMax), money, t("adv.eco.area_legend")));

  const lBody = section(el, { title: t("adv.eco.leaders_title"), note: t("adv.eco.leaders_note", { min: count3(CITY_MIN) }) });
  const big = rows.filter((r) => (r.v.population || 0) >= CITY_MIN);
  segmented(lBody, {
    label: t("adv.eco.rank_by"), value: "gdp",
    options: [{ value: "gdp", label: t("adv.eco.rank_gdp") }, { value: "gdp_pc", label: t("adv.eco.rank_pc") }, { value: "growth", label: t("adv.eco.rank_growth") }],
    onChange: (v) => { table.setRows(v === "gdp" ? rows : big); table.setColumns(cols, { key: v, dir: "desc" }); },
  });
  const cols = [
    { key: "name", label: levelName("powiat"), align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
    { key: "gdp", label: t("adv.f.gdp"), value: (r) => r.v.gdp, text: (r) => money(r.v.gdp), bar: { max: gMax, color: rgba(SLATE_MID, 0.35) } },
    { key: "gdp_pc", label: t("adv.eco.per_person"), value: (r) => r.v.gdp_pc, text: (r) => money(r.v.gdp_pc) },
    { key: "growth", label: t("adv.f.growth"), value: (r) => r.v.growth, text: (r) => signedPct(r.v.growth) },
  ];
  const table = createTable(lBody, {
    caption: t("adv.eco.leaders_title"), columns: cols, rows, sort: { key: "gdp", dir: "desc" }, rank: true, maxHeight: 280,
    search: t("adv.search.cities"),
    onHover: (r) => { link.hover(r ? rowsHighlight(cities, [r]) : null); bubbles.setHot(r ? r.key : null); scatter.setHot(r ? r.key : null); },
    onClick: (r) => app.selectCity(r.ref),
  });

  const specBody = section(el, { title: t("adv.eco.spec_title"), note: t("adv.eco.spec_note", { min: count3(CITY_MIN) }) });
  let industry = params.industry && sections.includes(params.industry) ? params.industry : "C";
  const indSel = selectBox(specBody, {
    label: t("adv.eco.section"), value: industry,
    options: sections.map((k) => ({ value: k, label: `${k}. ${industryName(nation, k)}` })),
    onChange: (v) => setIndustry(v),
  });
  const specInfo = document.createElement("p");
  specInfo.className = "adv-note";
  specBody.appendChild(specInfo);
  const lq = (r, k = industry) => {
    const o = r.ref;
    const us = ratio(n.jobs?.[k], n.employed);
    return us ? ratio(ratio(o.jobs?.[k], o.employed), us) : null;
  };
  const specCols = (maxLq) => [
    { key: "name", label: levelName("powiat"), align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
    { key: "share", label: t("adv.eco.share_jobs"), value: (r) => ratio(r.ref.jobs?.[industry], r.ref.employed), text: (r) => pct(ratio(r.ref.jobs?.[industry], r.ref.employed)) },
    { key: "lq", label: t("adv.eco.lq"), value: (r) => lq(r), text: (r) => (fin(lq(r)) ? `×${lq(r).toFixed(2)}` : "–"), bar: { max: maxLq, color: rgba(SLATE_MID, 0.5) } },
    { key: "workers", label: t("adv.eco.workers"), value: (r) => r.ref.jobs?.[industry], text: (r) => count3(r.ref.jobs?.[industry]) },
  ];
  const specTable = createTable(specBody, {
    caption: t("adv.eco.spec_table"), rank: true, maxHeight: 260, rows: [], columns: specCols(1), sort: { key: "lq", dir: "desc" },
    onHover: (r) => { link.hover(r ? rowsHighlight(cities, [r]) : null); scatter.setHot(r ? r.key : null); bubbles.setHot(r ? r.key : null); },
    onClick: (r) => app.selectCity(r.ref),
  });

  const scBody = section(el, { title: t("adv.eco.sc_title"), note: t("adv.eco.sc_note") });
  const scCtl = document.createElement("div");
  scCtl.className = "adv-row";
  scBody.appendChild(scCtl);
  let colorBy = "lq", allCities = false;
  selectBox(scCtl, {
    label: t("adv.colour"), value: colorBy,
    options: [{ value: "lq", label: t("adv.eco.col_lq") }, { value: "unemployment", label: t("adv.f.unemployment") }, { value: "median_income", label: t("adv.f.median_income") }, { value: "none", label: t("adv.none") }],
    onChange: (v) => { colorBy = v; drawScatter(); },
  });
  segmented(scCtl, { label: levelName("powiat"), value: "big", options: [{ value: "big", label: `${count3(CITY_MIN)}+` }, { value: "all", label: t("adv.all") }], onChange: (v) => { allCities = v === "all"; drawScatter(); } });
  const legendEl = document.createElement("div");
  const scatter = createScatter(scBody, {
    points: [], height: 300,
    x: { label: t("adv.eco.per_person"), fmt: (v) => money(v), log: true },
    y: { label: t("adv.f.growth"), fmt: (v) => fmtShort("signed", v) },
    size: { label: t("adv.f.population"), fmt: count3, max: 15, min: 2 },
    refY: [{ v: n.growth ?? 0, label: `${t("adv.eco.country")} ${signedPct(n.growth)}` }],
    onHover: (p) => { link.hover(p ? rowsHighlight(cities, [p.row]) : null); bubbles.setHot(p ? p.key : null); table.setHot(p ? p.key : null, false); },
    onClick: (p) => app.selectCity(p.row.ref),
    onBrush: (set) => {
      const sel = set ? rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(cities, sel, { dim: true }) : specHighlight(), { frame: sel.length > 1 });
      bubbles.setSelected(set);
      brushInfo.innerHTML = sel.length ? brushSummary(sel) : "";
    },
  });
  scBody.appendChild(legendEl);
  const brushInfo = document.createElement("div");
  brushInfo.className = "adv-brushinfo";
  scBody.appendChild(brushInfo);
  function brushSummary(sel) {
    const pop = sel.reduce((a, r) => a + (r.v.population || 0), 0);
    const gdp = sel.reduce((a, r) => a + (r.v.gdp || 0), 0);
    return `${esc(t("adv.eco.brush", { n: sel.length, pop: count3(pop), gdp: money(gdp), share: pct(gdp / n.gdp) }))} ${frameBtn()}<button type="button" class="adv-mini" data-clear>${esc(t("adv.clear"))}</button>`;
  }
  brushInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { scatter.setSelected(null); link.base(specHighlight()); bubbles.setSelected(null); brushInfo.innerHTML = ""; } });

  function drawScatter() {
    const list = rows.filter((r) => allCities || (r.v.population || 0) >= CITY_MIN);
    const cv = (r) => (colorBy === "lq" ? lq(r) : colorBy === "none" ? null : r.v[colorBy]);
    let color = null, legend = "";
    if (colorBy !== "none") {
      const dom = robustDomain(list.map(cv), 0.03, colorBy === "lq") || [0, 1];
      const spec = colorBy === "lq" ? { type: "seq", domain: [Math.max(0.2, dom[0]), Math.max(1.5, dom[1])], log: true, ramp: RAMPS.seq } : { type: "seq", domain: dom, ramp: colorBy === "unemployment" ? RAMPS.heat : RAMPS.seq };
      const cs = colorScale(spec);
      color = (c) => cs(c);
      const f = colorBy === "lq" ? (v) => `×${v.toFixed(1)}` : colorBy === "unemployment" ? (v) => pct(v) : money;
      legend = rampLegend({ ramp: spec.ramp, domain: spec.domain, fmt: f, log: spec.log, label: colorBy === "lq" ? t("adv.eco.spec_in", { name: industryName(nation, industry).toLowerCase() }) : t(`adv.f.${colorBy}`) });
    }
    const labels = [...list].sort((a, b) => (b.v.population || 0) - (a.v.population || 0)).slice(0, 8).map((r) => r.key);
    scatter.update({
      points: list.filter((r) => fin(r.v.gdp_pc) && fin(r.v.growth)).map((r) => ({ key: r.key, x: r.v.gdp_pc, y: r.v.growth, s: r.v.population, c: cv(r), label: r.name, sub: r.sub, row: r })),
      color, labels, colorLabel: colorBy === "none" ? null : colorBy === "lq" ? t("adv.eco.lq") : t(`adv.f.${colorBy}`),
      colorFmt: colorBy === "lq" ? (v) => `×${(+v).toFixed(2)}` : colorBy === "unemployment" ? pct : money,
    });
    legendEl.innerHTML = legend;
  }

  let specTop = [];
  const specHighlight = () => (specTop.length ? rowsHighlight(cities, specTop, { ringMax: 15 }) : null);
  function setIndustry(k) {
    industry = k;
    indSel.set(k);
    const list = big.filter((r) => fin(lq(r))).sort((a, b) => lq(b) - lq(a));
    specTop = list.slice(0, 15);
    const maxLq = Math.max(1, ...list.slice(0, 40).map((r) => lq(r)));
    specTable.setColumns(specCols(maxLq), { key: "lq", dir: "desc" });
    specTable.setRows(list);
    const us = ratio(n.jobs?.[k], n.employed);
    specInfo.innerHTML = t("adv.eco.spec_info", { share: pct(us), n: count3(n.jobs?.[k]), name: esc(industryName(nation, k).toLowerCase()) });
    if (!scatter.selected) link.base(specHighlight());
    indBars.setSelected(k);
    drawScatter();
  }
  setIndustry(industry);

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["pl_gus_praca", "pl_dbw", "pl_gus_ludnosc", "pl_fua"], [
    t("adv.eco.care1"),
    t("adv.eco.care2", { gdp: nation.gdp_vintage || "GUS DBW", pop: nation.population_date || "" }),
    t("adv.eco.care3", { n: rows.filter((r) => r.ref.gdp_estimated).length, total: rows.length }),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? cities.rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      specTable.setHot(r ? r.key : null);
    },
    onEscape() {
      if (scatter.selected) { scatter.setSelected(null); link.base(specHighlight()); bubbles.setSelected(null); brushInfo.innerHTML = ""; return true; }
      return false;
    },
  };
}
