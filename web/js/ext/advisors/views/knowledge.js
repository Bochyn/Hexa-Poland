import { esc, fin, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { pct, int, count3, compact, fmtShort } from "../core/fmt.js";
import { barList, rampLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, mapPicker, sourcesHtml, topBy, frameBtn } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { scienceLens } from "../core/lenses.js";
import { t } from "../../../i18n.js";
import { dataText, yieldName, yieldDesc } from "../../../ui/tx.js";
import { SLATE_MID, rgba } from "../../../palette.js";

export const FIELDS = ["bachelors", "science_share", "median_income", "population"];
const BIG = 50000;

export async function mount(ctx) {
  const { app, data, el, link } = ctx;
  const { cities } = data.levels;
  const wonders = await app.loadData("wonders").catch(() => null);
  const n = data.nat;
  const sci = (data.nation.yields || []).find((y) => y.key === "science");
  const uni = (wonders?.wonders || []).filter((w) => w.category === "research_university");
  const natDegree = data.wmean(cities.rows, (r) => r.v.bachelors, (r) => r.v.population);
  const natSci = fin(n.yields?.science) && n.employed ? n.yields.science / n.employed : null;

  el.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.kno.degrees"), value: pct(natDegree), sub: t("adv.kno.degrees_sub") },
    { label: t("adv.kno.science"), value: pct(natSci), sub: t("adv.kno.science_sub", { n: count3(n.yields?.science) }) },
    { label: t("adv.kno.unis"), value: uni.length ? int(uni.length) : "–", sub: t("adv.kno.unis_sub") },
  ]));

  const picker = mapPicker(ctx, (() => { const d = document.createElement("div"); d.className = "adv-sec adv-mapsec"; el.appendChild(d); return d; })(), {
    value: "bachelors",
    options: [
      { value: "bachelors", label: t("adv.f.bachelors"), lens: () => "bachelors" },
      { value: "science", label: t("adv.f.science_share"), lens: () => scienceLens(data) },
      { value: "income", label: t("adv.f.median_income"), lens: () => "income" },
    ],
  });

  const dBody = section(el, { title: t("adv.kno.deg_title"), note: t("adv.kno.deg_note", { min: count3(BIG) }) });
  const top = topBy(cities.rows, (r) => r.v.bachelors, { n: 12, min: BIG });
  barList(dBody, {
    rows: top.map((x) => ({ key: x.r.key, label: x.r.name, sub: x.r.sub, value: x.v, text: pct(x.v), row: x.r })), rank: true, ariaLabel: t("adv.kno.deg_title"),
    onHover: (r) => link.hover(r ? rowsHighlight(cities, [r.row]) : null), onClick: (r) => cities.focus(r.row),
  });

  const sBody = section(el, { title: t("adv.kno.sc_title"), note: t("adv.kno.sc_note") });
  const dom = robustDomain(cities.rows.map((r) => r.v.science_share), 0.03) || [0.02, 0.15];
  const sc = colorScale({ type: "seq", domain: dom, ramp: RAMPS.seq });
  const big = topBy(cities.rows, (r) => r.v.population, { n: 6 }).map((x) => x.r.key);
  const info = document.createElement("div");
  info.className = "adv-brushinfo";
  const scatter = createScatter(sBody, {
    height: 310,
    points: cities.rows.map((r) => ({ key: r.key, x: r.v.median_income, y: r.v.bachelors, s: r.v.population, c: r.v.science_share, label: r.name, sub: r.sub, row: r })),
    x: { label: t("adv.f.median_income"), fmt: (v) => fmtShort("zl", v) },
    y: { label: t("adv.f.bachelors"), fmt: (v) => fmtShort("pct", v) },
    size: { label: t("adv.f.population"), fmt: count3, max: 14, min: 1.4 },
    color: (c) => sc(c), colorLabel: t("adv.f.science_share"), colorFmt: (v) => pct(v),
    labels: big,
    onHover: (p) => link.hover(p ? rowsHighlight(cities, [p.row]) : null),
    onClick: (p) => cities.focus(p.row),
    onBrush: (set) => {
      const sel = set ? cities.rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(cities, sel, { dim: true }) : null, { frame: sel.length > 1 });
      info.innerHTML = sel.length ? `${esc(t("adv.kno.sel", { n: int(sel.length), pop: count3(sel.reduce((a, r) => a + (r.v.population || 0), 0)) }))} ${frameBtn()}<button type="button" class="adv-mini" data-clear>${esc(t("adv.clear"))}</button>` : "";
    },
  });
  sBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.seq, domain: dom, fmt: (v) => pct(v), label: t("adv.f.science_share") }));
  sBody.appendChild(info);
  info.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { scatter.setSelected(null); link.base(null); info.innerHTML = ""; } });

  const wBody = section(el, { title: yieldName(sci || { key: "science" }), note: `${esc(sci ? yieldDesc(sci) : "")} ${esc(t("adv.kno.sci_note"))}` });
  const sTop = topBy(cities.rows, (r) => r.v.science_share, { n: 10, min: BIG });
  barList(wBody, {
    rows: sTop.map((x) => ({ key: x.r.key, label: x.r.name, sub: x.r.sub, value: x.v, text: pct(x.v), row: x.r })), rank: true, ariaLabel: t("adv.f.science_share"),
    onHover: (r) => link.hover(r ? rowsHighlight(cities, [r.row]) : null), onClick: (r) => cities.focus(r.row),
  });

  let table = null;
  if (uni.length) {
    const uBody = section(el, { title: t("adv.kno.uni_title"), note: dataText(wonders.rules?.find((r) => r.category === "research_university") || {}, "text") });
    const rows = uni.map((w) => ({ key: w.id, name: dataText(w, "name") || w.name, w, city: cities.byKey.get(w.city) }));
    table = createTable(uBody, {
      caption: t("adv.kno.uni_title"), rank: true, rows, sort: { key: "funds", dir: "desc" }, maxHeight: 300,
      columns: [
        { key: "name", label: t("adv.kno.uni"), align: "l", width: "minmax(0,1.8fr)", value: (r) => r.w.short || r.name, html: (r) => `${esc(r.w.short || r.name)} <span class="sub">${esc(r.city?.name || "")}</span>`, tip: (r) => r.name },
        { key: "funds", label: t("adv.kno.funds"), value: (r) => r.w.metrics?.project_funds, text: (r) => (fin(r.w.metrics?.project_funds) ? `${compact(r.w.metrics.project_funds)} ${r.w.metrics.currency || "EUR"}` : "–"), bar: { max: 7e7, color: rgba(SLATE_MID, 0.4) }, title: t("adv.kno.funds_tip") },
      ],
      onHover: (r) => link.hover(r?.city ? { ...rowsHighlight(cities, [r.city]), label: r.name } : null),
      onClick: (r) => (r.city ? cities.focus(r.city) : null),
    });
  }

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["pl_nsp", "pl_gus_praca", "pl_gus_place", "idub"], [
    t("adv.kno.care1"), t("adv.kno.care2"), t("adv.kno.care3"),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? cities.rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
    },
    onEscape() {
      if (scatter.selected) { scatter.setSelected(null); link.base(null); info.innerHTML = ""; return true; }
      return false;
    },
  };
}
