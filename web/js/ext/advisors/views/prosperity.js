import { esc, fin, colorScale, RAMPS } from "../core/util.js";
import { pct, int, zl, count3, fmtShort, fmtValue } from "../core/fmt.js";
import { dec } from "../../../format.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, mapPicker, sourcesHtml, topBy, frameBtn } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { t } from "../../../i18n.js";

export const FIELDS = ["median_income", "home_value", "m2_per_wage", "poverty", "unemployment", "homeownership"];
const BIG = 50000;

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const { states, cities } = data.levels;
  const popOf = (r) => r.v.population;
  const nat = (k) => data.wmean(cities.rows, (r) => r.v[k], popOf);
  const natWage = data.nat.median_income ?? nat("median_income");
  const natHome = nat("home_value");

  el.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.pro.wage"), value: zl(natWage), sub: t("adv.pro.wage_sub") },
    { label: t("adv.pro.home"), value: zl(natHome), sub: t("adv.pro.home_sub", { m2: fmtValue("float", natWage / natHome) }) },
    { label: t("adv.f.unemployment"), value: pct(nat("unemployment")), sub: t("adv.pro.unemp_sub") },
  ]));

  const picker = mapPicker(ctx, (() => { const d = document.createElement("div"); d.className = "adv-sec adv-mapsec"; el.appendChild(d); return d; })(), {
    value: "income",
    options: [
      { value: "income", label: t("adv.f.median_income"), lens: () => "income" },
      { value: "home", label: t("adv.f.home_value"), lens: () => "home" },
      { value: "poverty", label: t("adv.f.poverty"), lens: () => "poverty" },
      { value: "unemployment", label: t("adv.f.unemployment"), lens: () => "unemployment" },
      { value: "homeownership", label: t("adv.f.homeownership"), lens: () => "homeownership" },
    ],
  });

  const aBody = section(el, { title: t("adv.pro.afford"), note: t("adv.pro.afford_note") });
  const aCtl = document.createElement("div");
  aCtl.className = "adv-row";
  aBody.appendChild(aCtl);
  let level = "cities";
  segmented(aCtl, { label: t("adv.areas"), value: level, options: [{ value: "cities", label: t("adv.level.cities") }, { value: "states", label: t("adv.level.states") }], onChange: (v) => { level = v; drawAfford(); } });
  const infoBox = document.createElement("div");
  infoBox.className = "adv-brushinfo";
  const scatter = createScatter(aBody, {
    height: 320, points: [],
    onHover: (p) => link.hover(p ? rowsHighlight(data.levels[level], [p.row]) : null),
    onClick: (p) => data.levels[level].focus(p.row),
    onBrush: (set) => {
      const lv = data.levels[level];
      const sel = set ? lv.rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(lv, sel, { dim: true }) : null, { frame: sel.length > 1 });
      infoBox.innerHTML = sel.length ? `${esc(t("adv.pro.sel", { n: int(sel.length), pop: count3(sel.reduce((a, r) => a + (r.v.population || 0), 0)) }))} ${frameBtn()}<button type="button" class="adv-mini" data-clear>${esc(t("adv.clear"))}</button>` : "";
    },
  });
  aBody.appendChild(infoBox);
  infoBox.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { scatter.setSelected(null); link.base(null); infoBox.innerHTML = ""; } });
  function drawAfford() {
    const lv = data.levels[level];
    const list = lv.rows.filter((r) => fin(r.v.median_income) && fin(r.v.home_value));
    const big = [...list].sort((a, b) => (b.v.population || 0) - (a.v.population || 0)).slice(0, level === "states" ? 6 : 6).map((r) => r.key);
    const cs = colorScale({ type: "seq", domain: [0.4, 1.8], ramp: RAMPS.heat });
    scatter.update({
      points: list.map((r) => ({ key: r.key, x: r.v.median_income, y: r.v.home_value, s: r.v.population, c: r.v.home_value / r.v.median_income, label: r.name, sub: r.sub, row: r })),
      x: { label: t("adv.f.median_income"), fmt: (v) => fmtShort("zl", v) },
      y: { label: t("adv.f.home_value"), fmt: (v) => fmtShort("zl", v) },
      size: { label: t("adv.f.population"), fmt: count3, max: level === "states" ? 15 : 12, min: 1.8 },
      refLines: [0.75, 1, 1.5, 2].map((k) => ({ k, label: t("adv.pro.ref_line", { n: dec(1 / k, k === 1 ? 0 : 1) }) })),
      color: (c) => cs(c), colorLabel: t("adv.pro.price_to_wage"), colorFmt: (v) => `×${(+v).toFixed(2)}`,
      labels: big,
    });
  }
  aBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.heat, domain: [0.4, 1.8], fmt: (v) => `×${v.toFixed(1)}`, label: t("adv.pro.price_to_wage") }));
  drawAfford();

  const pBody = section(el, { title: t("adv.pro.pov_title"), note: t("adv.pro.pov_note") });
  const pInfo = document.createElement("div");
  pInfo.className = "adv-brushinfo";
  const hist = histogram(pBody, {
    values: cities.rows.map((r) => ({ key: r.key, v: r.v.poverty, w: r.v.population })), bins: 24, height: 120,
    fmt: (v) => fmtShort("float", v), unitLabel: t("adv.ppl.powiats_unit"), weightFmt: (w) => t("adv.eco.people", { n: count3(w) }),
    label: t("adv.pro.pov_title"), colorOf: (_, k) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.heat })(k),
    onHover: (bin) => link.hover(bin ? rowsHighlight(cities, bin.keys.map((k) => cities.byKey.get(k)), { dim: true }) : null),
    onClick: (bin) => {
      const rows = bin.keys.map((k) => cities.byKey.get(k));
      link.base(rowsHighlight(cities, rows, { dim: true }), { frame: rows.length > 1 });
      pInfo.innerHTML = `${esc(t("adv.pro.bin_info", { n: int(rows.length), from: fmtShort("float", bin.x0), to: fmtShort("float", bin.x1) }))} ${frameBtn()}<button type="button" class="adv-mini" data-clear>${esc(t("adv.clear"))}</button>`;
    },
  });
  pBody.appendChild(pInfo);
  pInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { link.base(null); pInfo.innerHTML = ""; } });

  const uBody = section(el, { title: t("adv.pro.un_title"), note: t("adv.pro.un_note", { min: count3(BIG) }) });
  const hi = topBy(cities.rows, (r) => r.v.unemployment, { n: 8, min: BIG });
  const lo = topBy(cities.rows, (r) => r.v.unemployment, { n: 8, min: BIG, asc: true });
  const mk = (list, tone) => list.map((x) => ({ key: x.r.key, label: x.r.name, sub: x.r.sub, value: x.v, text: pct(x.v), tone, row: x.r }));
  const bo = (label) => ({
    max: Math.max(...[...hi, ...lo].map((x) => x.v)), ariaLabel: label,
    onHover: (r) => link.hover(r ? rowsHighlight(cities, [r.row]) : null), onClick: (r) => cities.focus(r.row),
  });
  uBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(t("adv.pro.un_high"))}</h4>`);
  barList(uBody, { ...bo(t("adv.pro.un_high")), rows: mk(hi, "bad") });
  uBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(t("adv.pro.un_low"))}</h4>`);
  barList(uBody, { ...bo(t("adv.pro.un_low")), rows: mk(lo, "good") });

  const sBody = section(el, { title: t("adv.pro.states_title"), note: t("adv.pro.states_note") });
  createTable(sBody, {
    caption: t("adv.pro.states_title"), rank: true, rows: states.rows, sort: { key: "median_income", dir: "desc" }, maxHeight: 340,
    columns: [
      { key: "name", label: t("adv.f.state_name"), align: "l", width: "minmax(0,1.5fr)", value: (r) => r.name, text: (r) => r.name },
      { key: "median_income", label: t("adv.f.median_income"), short: esc(t("adv.pro.s_wage")), value: (r) => r.v.median_income, text: (r) => zl(r.v.median_income) },
      { key: "home_value", label: t("adv.f.home_value"), short: esc(t("adv.pro.s_home")), value: (r) => r.v.home_value, text: (r) => zl(r.v.home_value) },
      { key: "m2_per_wage", label: t("adv.f.m2_per_wage"), short: "m²", value: (r) => r.v.m2_per_wage, text: (r) => fmtValue("float", r.v.m2_per_wage), title: t("adv.fd.m2_per_wage") },
      { key: "unemployment", label: t("adv.f.unemployment"), short: esc(t("adv.pro.s_unemp")), value: (r) => r.v.unemployment, text: (r) => pct(r.v.unemployment) },
      { key: "homeownership", label: t("adv.f.homeownership"), short: esc(t("adv.pro.s_own")), value: (r) => r.v.homeownership, text: (r) => pct(r.v.homeownership) },
    ],
    onHover: (r) => link.hover(r ? rowsHighlight(states, [r]) : null),
    onClick: (r) => states.focus(r),
  });

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["pl_gus_place", "pl_gus_praca", "pl_nsp"], [
    t("adv.pro.care1"), t("adv.pro.care2"), t("adv.pro.care3"),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? data.levels[level].rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      const c = h.cell >= 0 ? cities.rowAtCell(h.cell) : null;
      hist.setHot(c ? hist.binOf(c.v.poverty)?.i ?? null : null);
    },
    onEscape() {
      if (scatter.selected) { scatter.setSelected(null); link.base(null); infoBox.innerHTML = ""; return true; }
      return false;
    },
  };
}
