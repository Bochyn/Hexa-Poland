import { esc, fin, el as mk, colorScale } from "../core/util.js";
import { int, compact, count3, fmtValue, txt } from "../core/fmt.js";
import { barList, shareBar, histogram } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, segmented, mapPicker, sourcesHtml } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { frameBox, focusPoint } from "../core/frame.js";
import { t } from "../../../i18n.js";
import { dataText, levelName } from "../../../ui/tx.js";
import { SERIES, SLATE_MID, lensRamp, muted, rgba } from "../../../palette.js";

export const FIELDS = ["faith", "amenities", "disasters"];
const CAT_COLOR = { national_park: muted("#6aa84f"), research_university: muted("#4a86d6"), unesco: muted("#9a7bc9"), technical_monument: muted("#d98a2b"), monument_1994: muted("#c25b9a"), memorial: muted("#8b8b98") };
const BIG = 50000;

export async function mount(ctx) {
  const { app, data, el, link } = ctx;
  const disastersP = app.loadData("disasters").catch(() => null);
  const won = await app.loadData("wonders");
  const { states: stLevel, cities } = data.levels;
  const lensFaith = app.lensById?.get("faith"), lensTrad = app.lensById?.get("faith_tradition");
  const lensAmen = app.lensById?.get("amenities"), lensDis = app.lensById?.get("disasters");
  const cats = new Map((won?.categories || []).map((c) => [c.id, c]));
  const catName = (id) => dataText(cats.get(id) || {}, "name") || id;

  const all = (won?.wonders || []).map((w) => ({ ...w, key: w.id }));
  const wonders = all.filter((w) => w.category !== "memorial");
  const memorials = all.filter((w) => w.category === "memorial");
  const parkVisits = wonders.filter((w) => w.category === "national_park").reduce((a, w) => a + (w.metrics?.visits || 0), 0);
  const tileEl = mk("div");
  el.appendChild(tileEl);
  const drawTiles = (dis) => {
    const total = dis?.psp?.national?.[String(dis.psp.years?.at(-1))]?.total;
    tileEl.innerHTML = tiles([
      { label: t("adv.cul.wonders"), value: int(wonders.length), sub: t("adv.cul.wonders_sub", { parks: wonders.filter((w) => w.category === "national_park").length, unesco: wonders.filter((w) => w.category === "unesco").length }) },
      { label: t("adv.cul.park_visits"), value: count3(parkVisits), sub: t("adv.cul.park_visits_sub", { year: wonders.find((w) => w.category === "national_park")?.metrics?.year || "" }) },
      { label: t("adv.cul.interventions"), value: fin(total) ? count3(total) : "–", sub: dis ? t("adv.cul.interventions_sub", { year: dis.psp.years?.at(-1) }) : t("adv.loading_short") },
    ]);
  };
  drawTiles(null);

  const mapRow = mk("div", "adv-sec adv-mapsec");
  el.appendChild(mapRow);
  const picker = mapPicker(ctx, mapRow, {
    value: "terrain",
    options: [
      { value: "terrain", label: t("adv.terrain"), lens: () => null },
      ...(lensFaith ? [{ value: "faith", label: t("adv.f.faith"), lens: () => "faith" }] : []),
      ...(lensTrad ? [{ value: "trad", label: t("adv.cul.minority"), lens: () => "faith_tradition" }] : []),
      ...(lensAmen ? [{ value: "amen", label: t("adv.f.amenities"), lens: () => "amenities" }] : []),
      ...(lensDis ? [{ value: "dis", label: t("adv.f.disasters"), lens: () => "disasters" }] : []),
    ],
  });

  const metricText = (w) => {
    const m = w.metrics || {};
    if (w.category === "national_park") return fin(m.visits) ? t("adv.cul.visits", { n: compact(m.visits) }) : "–";
    if (w.category === "research_university") return fin(m.project_funds) ? `${compact(m.project_funds)} ${m.currency || "EUR"}` : "–";
    if (w.category === "unesco") return m.inscribed ? t("adv.cul.inscribed", { year: m.inscribed }) : "–";
    return m.entered ? t("adv.cul.entered", { year: String(m.entered).slice(0, 4) }) : "–";
  };
  const metricVal = (w) => (w.category === "national_park" ? w.metrics?.visits : w.category === "research_university" ? w.metrics?.project_funds : w.category === "unesco" ? w.metrics?.visits : null);
  let wonderBars = [];
  const bubbles = ctx.bubbles("wonders", {
    rMax: 9, minR: 9, alpha: 0.28,
    tip: (b) => `<b>${esc(dataText(b.it, "name") || b.it.name)}</b><br>${esc(catName(b.it.category))}${b.it.rank ? ` #${esc(b.it.rank)}` : ""} · ${esc(metricText(b.it))}${b.it.curated ? `<br><span class="sub">${esc(t("adv.cul.curated"))}</span>` : ""}`,
    onHover: (b) => { for (const w of wonderBars) w.setHot(b ? b.key : null); },
    onClick: (b) => flyTo(b.it),
  });
  if (won && wonders.length) {
    const wBody = section(el, { title: t("adv.cul.wonders_title"), kicker: t("adv.cul.wonders_kicker"), note: t("adv.cul.wonders_note") });
    let kind = "all";
    segmented(wBody, {
      label: t("adv.cul.kind"), value: kind, wrap: true,
      options: [{ value: "all", label: t("adv.all") }, ...(won.categories || []).filter((c) => c.wonder && wonders.some((w) => w.category === c.id)).map((c) => ({ value: c.id, label: dataText(c, "name") }))],
      onChange: (v) => { kind = v; drawWonders(); },
    });
    const wHost = mk("div");
    wBody.appendChild(wHost);
    function drawWonders() {
      wHost.innerHTML = "";
      wonderBars = [];
      const vis = wonders.filter((w) => kind === "all" || w.category === kind);
      for (const rule of won.rules || []) {
        const list = vis.filter((w) => w.category === rule.category);
        if (!list.length) continue;
        wHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(catName(rule.category))}</h4><p class="adv-note adv-rule">${esc(txt(rule, "text"))}</p>`);
        const host = mk("div");
        wHost.appendChild(host);
        wonderBars.push(barList(host, {
          rank: true, compact: true, ariaLabel: catName(rule.category),
          rows: list.map((w) => ({ key: w.key, label: w.short || dataText(w, "name"), full: dataText(w, "name"), sub: stLevel.byKey.get(w.state)?.name || "", value: metricVal(w), text: metricText(w), color: CAT_COLOR[w.category] })),
          onHover: (r) => {
            const w = r ? wonders.find((x) => x.key === r.key) : null;
            link.hover(w ? { cells: new Set(w.cells && w.cells.length ? w.cells : w.cell != null ? [w.cell] : []), label: w.short || w.name } : null);
            bubbles.setHot(w ? w.key : null);
          },
          onClick: (r) => flyTo(wonders.find((x) => x.key === r.key)),
        }));
      }
      bubbles.set(vis.filter((w) => fin(w.x) && fin(w.y)).map((w) => ({ key: w.key, x: w.x, y: w.y, value: 1, color: CAT_COLOR[w.category] || "#ccc", it: w })), { vMax: 1 });
    }
    drawWonders();
    if (memorials.length) {
      wBody.insertAdjacentHTML("beforeend", `<p class="adv-note adv-memorial"><i class="dot" style="background:${CAT_COLOR.memorial}"></i> ${esc(t("adv.cul.memorial", { name: memorials.map((m) => m.name).join(", ") }))}</p>`);
    }
  } else el.insertAdjacentHTML("beforeend", `<p class="adv-empty pad">${esc(t("adv.cul.no_wonders"))}</p>`);
  function flyTo(w) {
    if (!w) return;
    if (w.cells && w.cells.length > 2) {
      const b = app.highlightBounds({ cells: new Set(w.cells) });
      if (b) return frameBox(app, b, { pad: 60, maxScale: 3 });
    }
    focusPoint(app, w.x, w.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2)));
  }

  const fBody = section(el, { title: t("adv.cul.faith_title"), kicker: t("adv.cul.faith_kicker") });
  if (lensTrad) {
    fBody.insertAdjacentHTML("beforeend", `<p class="adv-callout adv-caveat">${esc(txt(lensTrad, "note"))}</p>`);
    const tradCats = lensTrad.categories || [];
    const nameOf = (c) => dataText(c, "name");
    const popBy = new Map();
    for (const r of cities.rows) {
      const c = tradCats.find((x) => nameOf(x) === r.v.faith_tradition);
      if (c && fin(r.v.population)) popBy.set(c.id, (popBy.get(c.id) || 0) + r.v.population);
    }
    fBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(t("adv.cul.minority_title"))}</h4>`);
    const tradRows = (id) => cities.rows.filter((r) => { const c = tradCats.find((x) => nameOf(x) === r.v.faith_tradition); return c && c.id === id; });
    shareBar(fBody, {
      parts: tradCats.map((c) => ({ key: c.id, label: nameOf(c), value: popBy.get(c.id) || 0, color: c.color, text: t("adv.eco.people", { n: count3(popBy.get(c.id) || 0) }) })),
      onHover: (p) => link.hover(p ? rowsHighlight(cities, tradRows(p.key), { dim: true, label: p.label }) : null),
      onClick: () => picker.set("trad"),
    });
    fBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.cul.minority_note"))}</p>`);
  }
  let order = "most";
  const sRow = mk("div", "adv-row");
  fBody.appendChild(sRow);
  sRow.insertAdjacentHTML("beforeend", `<span class="adv-note" style="margin:0">${esc(t("adv.cul.catholic_title"))}</span>`);
  segmented(sRow, { label: t("adv.order"), value: order, options: [{ value: "most", label: t("adv.most") }, { value: "fewest", label: t("adv.fewest") }], onChange: (v) => { order = v; drawFaith(); } });
  const sHost = mk("div");
  fBody.appendChild(sHost);
  const fColor = colorScale({ type: "seq", domain: [60, 100], ramp: lensFaith ? lensRamp(lensFaith) : undefined });
  function drawFaith() {
    sHost.innerHTML = "";
    const list = stLevel.rows.filter((r) => fin(r.v.faith)).sort((a, b) => (order === "most" ? b.v.faith - a.v.faith : a.v.faith - b.v.faith)).slice(0, 8);
    barList(sHost, {
      rank: true, compact: true, max: 100, ariaLabel: t("adv.cul.catholic_title"),
      rows: list.map((r) => ({ key: r.key, label: r.name, value: Math.min(100, r.v.faith), text: fmtValue("float", r.v.faith), color: fColor(r.v.faith) })),
      onHover: (x) => link.hover(x ? rowsHighlight(stLevel, [stLevel.byKey.get(x.key)], { dim: true }) : null),
      onClick: (x) => { picker.set("faith"); stLevel.focus(stLevel.byKey.get(x.key)); },
    });
  }
  drawFaith();
  fBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.cul.faith_note", { level: levelName("gmina") }))}</p>`);

  let amenHist = null, amenTable = null;
  if (lensAmen) {
    const aBody = section(el, { title: t("adv.cul.life_title"), kicker: t("adv.cul.life_kicker") });
    aBody.insertAdjacentHTML("beforeend", `<p class="adv-callout adv-caveat">${esc(txt(lensAmen, "note"))}</p><p class="adv-note">${esc(dataText(lensAmen, "description"))}</p>`);
    const rows = cities.rows.filter((r) => fin(r.v.amenities));
    const aColor = colorScale({ type: "seq", domain: lensAmen.domain || [95, 105], ramp: lensRamp(lensAmen) });
    amenHist = histogram(aBody, {
      values: rows.map((r) => ({ key: r.key, v: r.v.amenities })), bins: 24,
      fmt: (v) => v.toFixed(0), unitLabel: t("adv.ppl.powiats_unit"), label: t("adv.cul.life_hist"),
      colorOf: (v) => aColor(v), markers: [{ v: 100, label: t("adv.cul.avg_region") }],
      onHover: (bin) => link.hover(bin ? rowsHighlight(cities, bin.keys.map((k) => cities.byKey.get(k)), { dim: true }) : null),
    });
    amenTable = createTable(aBody, {
      caption: t("adv.cul.life_title"), rank: true, maxHeight: 240, search: t("adv.search.cities"),
      rows: rows.filter((r) => (r.v.population || 0) >= BIG),
      columns: [
        { key: "name", label: t("adv.level.city"), align: "l", width: "minmax(0,1.6fr)", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
        { key: "amenities", label: t("adv.cul.index"), value: (r) => r.v.amenities, text: (r) => r.v.amenities.toFixed(1), bar: { max: 115, color: rgba(SLATE_MID, 0.35) } },
        { key: "median_age", label: t("adv.f.median_age"), value: (r) => r.v.median_age, text: (r) => fmtValue("float", r.v.median_age), hideBelow: 400 },
      ],
      sort: { key: "amenities", dir: "desc" },
      onHover: (r) => link.hover(r ? rowsHighlight(cities, [r]) : null),
      onClick: (r) => cities.focus(r),
    });
    aBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.cul.life_note", { min: count3(BIG) }))}</p>`);
  }

  const dSec = section(el, { title: t("adv.cul.dis_title"), kicker: t("adv.cul.dis_kicker") });
  dSec.innerHTML = `<p class="adv-loading">${esc(t("adv.cul.dis_loading"))}</p>`;
  let disTable = null;
  disastersP.then((dis) => {
    if (!dis || !dSec.isConnected) { if (dSec.isConnected) dSec.innerHTML = `<p class="adv-empty">${esc(t("adv.cul.no_disasters"))}</p>`; return; }
    drawTiles(dis);
    const yr = String(dis.psp.years.at(-1));
    dSec.innerHTML = "";
    dSec.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(txt(dis.psp, "rule"))}</p>`);
    const types = (dis.psp.types || []).filter((x) => x.id !== "weather");
    const by = dis.psp.national?.[yr]?.by_type || {};
    const palette = SERIES;
    dSec.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(t("adv.cul.dis_types", { year: yr }))}</h4>`);
    shareBar(dSec, { parts: types.map((x, i) => ({ key: x.id, label: dataText(x, "name"), value: by[x.id] || 0, color: palette[i % palette.length], text: count3(by[x.id] || 0) })).filter((p) => p.value > 0).sort((a, b) => b.value - a.value) });
    const fl = stLevel.rows.map((r) => ({ r, n: dis.imgw?.states?.[app.data.states[r.ref]?.fips]?.[`${dis.imgw.years.at(-1)}`]?.total })).filter((x) => fin(x.n));
    if (fl.length) {
      dSec.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(t("adv.cul.floods", { year: dis.imgw.years.at(-1) }))}</h4><p class="adv-note">${esc(txt(dis.imgw, "rule"))}</p>`);
      barList(dSec, {
        compact: true, ariaLabel: t("adv.cul.floods", { year: dis.imgw.years.at(-1) }),
        rows: fl.sort((a, b) => b.n - a.n).map((x) => ({ key: x.r.key, label: x.r.name, value: x.n, text: int(x.n) })),
        onHover: (x) => link.hover(x ? rowsHighlight(stLevel, [stLevel.byKey.get(x.key)], { dim: true }) : null),
        onClick: (x) => stLevel.focus(stLevel.byKey.get(x.key)),
      });
    }
    dSec.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(t("adv.cul.dis_powiats"))}</h4><p class="adv-note">${esc(t("adv.fd.disasters"))}</p>`);
    disTable = createTable(dSec, {
      caption: t("adv.cul.dis_powiats"), rank: true, maxHeight: 240, search: t("adv.search.cities"),
      rows: cities.rows.filter((r) => fin(r.v.disasters)),
      columns: [
        { key: "name", label: t("adv.level.city"), align: "l", width: "minmax(0,1.6fr)", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
        { key: "disasters", label: t("adv.f.disasters"), value: (r) => r.v.disasters, text: (r) => fmtValue("float", r.v.disasters), bar: { max: 30, color: rgba(SLATE_MID, 0.35) } },
        { key: "population", label: t("adv.f.population"), value: (r) => r.v.population, text: (r) => count3(r.v.population), hideBelow: 400 },
      ],
      sort: { key: "disasters", dir: "desc" },
      onHover: (r) => link.hover(r ? rowsHighlight(cities, [r]) : null),
      onClick: (r) => cities.focus(r),
    });
  });

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["pl_parki", "unesco", "nid", "idub", "pl_nsp_wyznania", "pl_gus_ludnosc", "pl_psp", "imgw_warnings"], [
    t("adv.cul.care1"), t("adv.cul.care2"), t("adv.cul.care3"),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? cities.rowAtCell(h.cell) : null;
      amenTable?.setHot(r ? r.key : null);
      disTable?.setHot(r ? r.key : null);
      amenHist?.setHot(r && fin(r.v.amenities) ? amenHist.binOf(r.v.amenities)?.i ?? null : null);
    },
  };
}
