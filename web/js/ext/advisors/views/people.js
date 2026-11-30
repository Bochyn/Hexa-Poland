import { esc, fin, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { pct, int, signedPct, count3, fmtShort, fmtValue } from "../core/fmt.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, mapPicker, frameBtn, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { growthLens } from "../core/lenses.js";
import { t } from "../../../i18n.js";
import { levelName } from "../../../ui/tx.js";

export const FIELDS = ["population", "growth", "density", "median_age", "foreign_born"];
const CITY_MIN = 50000;

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const { states, cities } = data.levels;
  const yrs = n.growth_years || [];
  const gminas = app.data.counties?.rows?.length;

  el.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.ppl.residents"), value: count3(n.population), sub: data.nation.population_date || "" },
    { label: t("adv.ppl.growth", { years: yrs.join("–") }), value: signedPct(n.growth, 2), sub: t("adv.ppl.growth_sub") },
    { label: t("adv.ppl.powiats"), value: int(cities.rows.length), sub: gminas ? t("adv.ppl.gminas", { n: int(gminas), k: gminas }) : "" },
  ]));

  let gLevel = "cities";
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  const lensOpt = (value, label, id) => ({ value, label, lens: () => id });
  const picker = mapPicker(ctx, mapRow, {
    value: "growth",
    options: [
      { value: "growth", label: t("adv.f.growth"), lens: () => growthLens(data, gLevel) },
      lensOpt("density", t("adv.f.density"), "density"), lensOpt("age", t("adv.f.median_age"), "age"), lensOpt("foreign_born", t("adv.f.foreign_born"), "foreign_born"),
      { value: "terrain", label: t("adv.terrain"), lens: () => null },
    ],
  });

  const gBody = section(el, { title: t("adv.ppl.growth_title"), note: t("adv.ppl.growth_note", { years: yrs.join("–"), min: count3(CITY_MIN) }) });
  const gHost = document.createElement("div");
  segmented(gBody, { label: t("adv.areas"), value: gLevel, options: [{ value: "cities", label: t("adv.level.cities") }, { value: "states", label: t("adv.level.states") }], onChange: (v) => { gLevel = v; drawGrowth(); if (picker.value === "growth") picker.refresh(); } });
  gBody.appendChild(gHost);
  function drawGrowth() {
    gHost.innerHTML = "";
    const lv = data.levels[gLevel];
    const min = gLevel === "cities" ? CITY_MIN : 0;
    const fast = topBy(lv.rows, (r) => r.v.growth, { n: 8, min });
    const slow = topBy(lv.rows, (r) => r.v.growth, { n: 8, min, asc: true });
    const max = Math.max(...[...fast, ...slow].map((x) => Math.abs(x.v)));
    const mk = (list) => list.map((x) => ({ key: x.r.key, label: x.r.name, sub: gLevel === "cities" ? x.r.sub : "", value: x.v, text: signedPct(x.v), tone: x.v >= 0 ? "good" : "bad", row: x.r }));
    const opts = {
      diverging: true, max,
      onHover: (r) => link.hover(r ? rowsHighlight(lv, [r.row]) : null),
      onClick: (r) => lv.focus(r.row),
    };
    gHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(t("adv.ppl.fastest"))}</h4>`);
    barList(gHost, { ...opts, rows: mk(fast), ariaLabel: t("adv.ppl.fastest") });
    gHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(slow.every((x) => x.v < 0) ? t("adv.ppl.shrinking") : t("adv.ppl.slowest"))}</h4>`);
    barList(gHost, { ...opts, rows: mk(slow), ariaLabel: t("adv.ppl.slowest") });
  }
  drawGrowth();

  const dBody = section(el, { title: t("adv.ppl.dens_title"), note: t("adv.ppl.dens_note") });
  const dCtl = document.createElement("div");
  dCtl.className = "adv-row";
  dBody.appendChild(dCtl);
  let weighted = false, pinnedBin = null;
  segmented(dCtl, { label: t("adv.count"), value: "cities", options: [{ value: "cities", label: t("adv.level.cities") }, { value: "people", label: t("adv.u.people") }], onChange: (v) => { weighted = v === "people"; drawHist(); } });
  const dLens = document.createElement("button");
  dLens.type = "button";
  dLens.className = "adv-mini";
  dLens.textContent = t("adv.ppl.colour_density");
  dLens.addEventListener("click", () => picker.set("density"));
  dCtl.appendChild(dLens);
  const histHost = document.createElement("div");
  dBody.appendChild(histHost);
  const binInfo = document.createElement("div");
  binInfo.className = "adv-brushinfo";
  dBody.appendChild(binInfo);
  let hist = null;
  const natDensity = n.population / cities.rows.reduce((a, r) => a + (r.v.land_km2 || 0), 0);
  const byKey = cities.byKey;
  function drawHist() {
    histHost.innerHTML = "";
    const vals = cities.rows.map((r) => ({ key: r.key, v: r.v.density, w: r.v.population }));
    hist = histogram(histHost, {
      values: vals, log: true, bins: 30, domain: [10, 8000], weighted, height: 130,
      fmt: (v) => fmtShort("float", v), unitLabel: t("adv.ppl.powiats_unit"), weightFmt: (w) => t("adv.eco.people", { n: count3(w) }),
      label: t("adv.ppl.dens_hist"),
      colorOf: (_, k) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.heat })(k),
      markers: [{ v: natDensity, label: t("adv.ppl.avg") }],
      onHover: (bin) => link.hover(bin ? rowsHighlight(cities, bin.keys.map((k) => byKey.get(k)), { dim: true }) : null),
      onClick: (bin) => {
        pinnedBin = pinnedBin === bin.i ? null : bin.i;
        const rows = pinnedBin != null ? bin.keys.map((k) => byKey.get(k)) : [];
        link.base(rows.length ? rowsHighlight(cities, rows, { dim: true }) : null, { frame: rows.length > 1 });
        binInfo.innerHTML = rows.length ? `${esc(t("adv.ppl.bin_info", { n: int(rows.length), from: fmtShort("float", bin.x0), to: fmtShort("float", bin.x1), pop: count3(rows.reduce((a, r) => a + (r.v.population || 0), 0)) }))} ${frameBtn()}<button type="button" class="adv-mini" data-clear>${esc(t("adv.clear"))}</button>` : "";
      },
    });
  }
  binInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { pinnedBin = null; link.base(null); binInfo.innerHTML = ""; } });
  drawHist();

  const aBody = section(el, { title: t("adv.ppl.age_title"), note: t("adv.ppl.age_note") });
  const aCtl = document.createElement("div");
  aCtl.className = "adv-row";
  aBody.appendChild(aCtl);
  aCtl.innerHTML = `<span class="adv-note">${esc(t("adv.colour_map_by"))}</span><button type="button" class="adv-mini" data-map="age">${esc(t("adv.f.median_age").toLowerCase())}</button><button type="button" class="adv-mini" data-map="foreign_born">${esc(t("adv.f.foreign_born").toLowerCase())}</button>`;
  aCtl.addEventListener("click", (e) => { const v = e.target.closest("[data-map]")?.dataset.map; if (v) picker.set(v); });
  const dDom = robustDomain(cities.rows.map((r) => r.v.density), 0.02, true) || [20, 2000];
  const dColor = colorScale({ type: "seq", domain: dDom, log: true, ramp: RAMPS.heat });
  const bigKeys = topBy(cities.rows, (r) => r.v.population, { n: 6 }).map((x) => x.r.key);
  const medAge = medianOf(cities.rows, "median_age");
  const scatter = createScatter(aBody, {
    height: 310,
    points: cities.rows.map((r) => ({ key: r.key, x: r.v.median_age, y: r.v.foreign_born, s: r.v.population, c: r.v.density, label: r.name, sub: r.sub, row: r })),
    x: { label: t("adv.f.median_age"), fmt: (v) => String(+v.toFixed(0)) },
    y: { label: t("adv.f.foreign_born"), fmt: (v) => fmtShort("pct", v) },
    size: { label: t("adv.f.population"), fmt: count3, max: 14, min: 1.4 },
    color: (c) => dColor(c), colorLabel: t("adv.f.density"), colorFmt: (v) => `${fmtValue("float", v)} /km²`,
    labels: bigKeys,
    refX: fin(medAge) ? [{ v: medAge, label: t("adv.ppl.median_powiat") }] : [],
    onHover: (p) => link.hover(p ? rowsHighlight(cities, [p.row]) : null),
    onClick: (p) => cities.focus(p.row),
    onBrush: (set) => {
      const sel = set ? cities.rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(cities, sel, { dim: true }) : null, { frame: sel.length > 1 });
      selInfo.innerHTML = sel.length ? selSummary(sel) : "";
    },
  });
  aBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.heat, domain: dDom, log: true, fmt: (v) => fmtShort("float", v), label: t("adv.u.per_km2") }));
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  aBody.appendChild(selInfo);
  function selSummary(sel) {
    const pop = sel.reduce((a, r) => a + (r.v.population || 0), 0);
    const top = [...sel].sort((a, b) => (b.v.population || 0) - (a.v.population || 0)).slice(0, 5);
    return `${esc(t("adv.ppl.sel_info", { n: int(sel.length), pop: count3(pop), share: pct(pop / n.population) }))}<br><span class="sub">${esc(t("adv.ppl.largest"))}: ${top.map((r) => esc(r.name)).join(" · ")}</span> ${frameBtn()}<button type="button" class="adv-mini" data-clear>${esc(t("adv.clear"))}</button>`;
  }
  selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { scatter.setSelected(null); link.base(null); selInfo.innerHTML = ""; } });

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["pl_gus_ludnosc", "pl_nsp", "pl_gus_place"], [
    t("adv.ppl.care1"),
    t("adv.ppl.care2"),
    t("adv.ppl.care3", { level: levelName("gmina") }),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? cities.rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      hist?.setHot(r ? hist.binOf(r.v.density)?.i ?? null : null);
    },
    onEscape() {
      if (scatter.selected || pinnedBin != null) {
        scatter.setSelected(null); pinnedBin = null; link.base(null); selInfo.innerHTML = ""; binInfo.innerHTML = "";
        return true;
      }
      return false;
    },
  };
}

function medianOf(rows, k) {
  const s = rows.map((r) => r.v[k]).filter(fin).sort((a, b) => a - b);
  return s.length ? s[Math.floor(s.length / 2)] : null;
}
