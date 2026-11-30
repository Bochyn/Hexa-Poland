import { esc, fin, el as mk } from "../core/util.js";
import { int, count3, pct, fmtValue, txt } from "../core/fmt.js";
import { stackedBars, sizeLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { barList } from "../core/charts.js";
import { section, tiles, chips, mapPicker, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight, extendData, powiatOf } from "../core/data.js";
import { frameBox, focusPoint } from "../core/frame.js";
import { t } from "../../../i18n.js";
import { dataText } from "../../../ui/tx.js";
import { RED, muted } from "../../../palette.js";

export const FIELDS = ["veterans", "installations", "veterans_n"];
const KIND_COLOR = { garrison: muted("#5f7d3a"), wot_unit: muted("#8a8f3a"), airfield: muted("#4a86b8"), landing_site: muted("#7aa8c8"), range: RED };
const AREA_CAP = 3000;
const DOT = 70;
const TIER_ORDER = { fortress: 0, garrison: 1 };

export async function mount(ctx) {
  const { app, data, el, link } = ctx;
  await extendData(data, ["military"]);
  const mil = app.data.military;
  if (!mil) {
    el.innerHTML = `<p class="adv-empty pad">${esc(t("adv.mil.no_data"))}</p>`;
    return {};
  }
  const { states: stLevel, cities } = data.levels;
  const kinds = (mil.kinds || []).map((k) => ({ ...k, label: dataText(k, "name"), color: KIND_COLOR[k.id] || "#9a9aa8" }));
  const kindById = new Map(kinds.map((k) => [k.id, k]));
  const gminaName = new Map((app.data.counties?.rows || []).map((r) => [r[0], r[1]]));
  const insts = (mil.installations || []).map((it, i) => ({
    ...it, key: it.id || String(i), powiat: powiatOf(it),
    name: it.name || t("adv.mil.unnamed", { kind: kindById.get(it.kind)?.label || "", gmina: gminaName.get(it.county) || "" }),
  }));
  const instCells = (it) => (it.cells && it.cells.length ? it.cells : it.cell != null ? [it.cell] : []);
  const cellInst = new Map();
  for (const it of insts) for (const c of it.cells || []) if (!cellInst.has(c)) cellInst.set(c, it);
  const st = { kinds: new Set(kinds.map((k) => k.id)), state: null };
  const vint = mil.vintage || {};

  const nKind = (id) => insts.filter((i) => i.kind === id).length;
  const rangeArea = insts.filter((i) => i.kind === "range").reduce((a, i) => a + (i.area_km2 || 0), 0);
  const vets = Object.values(mil.cities || {}).reduce((a, c) => a + (c.veterans || 0), 0);
  el.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.mil.garrisons"), value: int(nKind("garrison")), sub: t("adv.mil.garrisons_sub", { n: int(nKind("wot_unit")), k: nKind("wot_unit") }), color: KIND_COLOR.garrison },
    { label: t("adv.mil.ranges"), value: int(nKind("range")), sub: t("adv.mil.ranges_sub", { area: count3(rangeArea) }), color: KIND_COLOR.range },
    { label: t("adv.mil.veterans"), value: count3(vets), sub: t("adv.mil.veterans_sub") },
  ]) + `<p class="adv-callout">${esc(txt(mil, "caveats"))}</p>`);

  const mapRow = mk("div", "adv-sec adv-mapsec");
  el.appendChild(mapRow);
  mapPicker(ctx, mapRow, {
    value: "veterans",
    options: [
      { value: "veterans", label: t("adv.f.veterans"), lens: () => "veterans" },
      { value: "terrain", label: t("adv.terrain"), lens: () => null },
    ],
  });

  const iBody = section(el, { title: t("adv.mil.inst_title"), kicker: t("adv.mil.kicker"), note: t("adv.mil.inst_note", { cap: int(AREA_CAP) }) });
  const counts = new Map();
  for (const it of insts) counts.set(it.kind, (counts.get(it.kind) || 0) + 1);
  const kindChips = chips(iBody, {
    label: t("adv.mil.kinds"),
    items: kinds.filter((k) => counts.get(k.id)).map((k) => ({ key: k.id, label: k.label, color: k.color, count: counts.get(k.id) })),
    onChange: (on) => { st.kinds = on; apply(); },
  });
  const stateChip = mk("div", "adv-row adv-filterbar");
  iBody.appendChild(stateChip);
  stateChip.addEventListener("click", (e) => { if (e.target.closest("[data-clear-state]")) setState(null); });
  const legend = mk("div");
  legend.innerHTML = sizeLegend([100, 1000, AREA_CAP], (v) => 14 * Math.sqrt(v / AREA_CAP), (v) => `${int(v)} km²`, t("adv.mil.legend"));
  iBody.appendChild(legend);
  const instTable = createTable(iBody, {
    caption: t("adv.mil.inst_title"), search: t("adv.mil.search"), rank: true, maxHeight: 280,
    searchText: (r) => `${r.name} ${r.place || ""} ${r.state} ${kindById.get(r.kind)?.label || ""}`,
    columns: [
      { key: "name", label: t("adv.mil.site"), align: "l", width: "minmax(0,1.7fr)", value: (r) => r.name, html: (r) => `<i class="dot" style="background:${esc(kindById.get(r.kind)?.color || "#999")}"></i>${esc(r.name)}${r.place && r.place !== r.name ? ` <span class="sub">${esc(r.place)}</span>` : ""}` },
      { key: "kind", label: t("adv.mil.kind"), align: "l", width: "minmax(0,1fr)", hideBelow: 400, value: (r) => kindById.get(r.kind)?.label, text: (r) => kindById.get(r.kind)?.label || r.kind },
      { key: "state", label: t("adv.mil.state"), align: "l", width: "40px", value: (r) => r.state, text: (r) => r.state || "–" },
      { key: "area", label: t("adv.mil.area"), width: "minmax(0,.8fr)", value: (r) => r.area_km2, text: (r) => (fin(r.area_km2) ? `${count3(r.area_km2)} km²` : "–"), title: t("adv.mil.area_tip") },
    ],
    rows: [], sort: { key: "area", dir: "desc" },
    onHover: (r) => {
      link.hover(r ? { cells: new Set(instCells(r)), label: r.name } : null);
      bubbles.setHot(r ? r.key : null);
    },
    onClick: (r) => flyTo(r),
  });
  function flyTo(r) {
    if (r.cells && r.cells.length > 2) {
      const b = app.highlightBounds({ cells: new Set(r.cells) });
      if (b) return frameBox(app, b, { pad: 60, maxScale: 3 });
    }
    focusPoint(app, r.x, r.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3)));
  }

  const sBody = section(el, { title: t("adv.mil.by_state"), note: t("adv.mil.by_state_note") });
  const byState = new Map();
  for (const it of insts) {
    if (!it.state) continue;
    if (!byState.has(it.state)) byState.set(it.state, {});
    const o = byState.get(it.state);
    o[it.kind] = (o[it.kind] || 0) + 1;
  }
  const stackRows = [...byState].map(([abbr, parts]) => {
    const row = stLevel.byKey.get(abbr);
    const total = Object.values(parts).reduce((a, b) => a + b, 0);
    return { key: abbr, label: row?.name || abbr, idx: row?.ref, parts, total, text: int(total) };
  }).sort((a, b) => b.total - a.total);
  const stacks = stackedBars(sBody, {
    rows: stackRows, keys: kinds.map((k) => ({ key: k.id, label: k.label, color: k.color })), fmt: (v) => int(v), ariaLabel: t("adv.mil.by_state"),
    onHover: (x) => {
      if (!x) return link.hover(null);
      link.hover({ states: new Set([x.row.idx]), dimOthers: true, label: x.row.label });
    },
    onClick: (x) => setState(st.state === x.row.key ? null : x.row.key, true),
  });

  const gBody = section(el, { title: t("adv.mil.cities_title"), note: esc(txt(mil, "rule")) });
  const enc = (mil.encampments || []).map((e) => ({ ...e, key: e.city, row: cities.byKey.get(e.city) })).filter((e) => e.row);
  const encTable = createTable(gBody, {
    caption: t("adv.mil.cities_title"), rank: true, maxHeight: 280, search: t("adv.search.cities"), searchText: (r) => r.row.name,
    columns: [
      { key: "name", label: t("adv.level.city"), align: "l", width: "minmax(0,1.5fr)", value: (r) => r.row.name, html: (r) => `${esc(r.row.name)} <span class="sub">${esc(r.row.sub)}</span>` },
      { key: "tier", label: t("adv.mil.tier"), align: "l", width: "minmax(0,.9fr)", value: (r) => TIER_ORDER[r.tier], text: (r) => (r.tier === "fortress" ? t("adv.mil.fortress") : t("adv.mil.garrison")) },
      { key: "veterans", label: t("adv.f.veterans"), value: (r) => r.veterans_per_1000, text: (r) => fmtValue("float", r.veterans_per_1000), title: t("adv.fd.veterans") },
      { key: "n", label: t("adv.mil.sites"), width: "46px", value: (r) => r.installation_count, text: (r) => int(r.installation_count) },
    ],
    rows: enc, sort: { key: "tier", dir: "asc" },
    onHover: (r) => link.hover(r ? rowsHighlight(cities, [r.row]) : null),
    onClick: (r) => cities.focus(r.row),
  });

  const vBody = section(el, { title: t("adv.mil.vet_title"), note: t("adv.mil.vet_note", { min: count3(50000) }) });
  const top = topBy(cities.rows, (r) => r.v.veterans, { n: 12, min: 50000 });
  barList(vBody, {
    rows: top.map((x) => ({ key: x.r.key, label: x.r.name, sub: x.r.sub, value: x.v, text: fmtValue("float", x.v), row: x.r })), rank: true, ariaLabel: t("adv.mil.vet_title"),
    onHover: (r) => link.hover(r ? rowsHighlight(cities, [r.row]) : null), onClick: (r) => cities.focus(r.row),
  });
  vBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.mil.vet_share", { share: pct(vets / data.nat.population, 2) }))}</p>`);

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["pl_mon_garrisons", "mon_dane", "pl_bdoo", "pl_mon_weterani"], [
    t("adv.mil.care1"), t("adv.mil.care2"), t("adv.mil.care3"),
  ]));

  const bubbles = ctx.bubbles("bases", {
    rMax: 18, minR: 2.8, alpha: 0.5,
    tip: (b) => {
      const it = b.it;
      return `<b>${esc(it.name)}</b><br>${esc(kindById.get(it.kind)?.label || "")}${fin(it.area_km2) ? ` · <b>${count3(it.area_km2)} km²</b>` : ""}${it.place && it.place !== it.name ? `<br><span class="sub">${esc(it.place)}</span>` : ""}`;
    },
    onHover: (b) => instTable.setHot(b ? b.key : null),
    onClick: (b) => { instTable.setHot(b.key); flyTo(b.it); },
  });
  const visible = () => insts.filter((it) => st.kinds.has(it.kind) && (!st.state || it.state === st.state));
  function setState(abbr, fly = false) {
    st.state = abbr;
    stacks.setSelected(abbr);
    apply();
    if (abbr && fly) {
      const b = app.highlightBounds({ states: new Set([stLevel.byKey.get(abbr)?.ref]) });
      if (b) frameBox(app, b, { pad: 30, maxScale: 2.6 });
    }
  }
  function apply() {
    const vis = visible();
    instTable.setRows(vis);
    bubbles.set(vis.map((it) => ({ key: it.key, x: it.x, y: it.y, value: fin(it.area_km2) ? Math.min(AREA_CAP, Math.max(DOT, it.area_km2)) : DOT, color: kindById.get(it.kind)?.color || "#999", it })), { vMax: AREA_CAP });
    const row = st.state ? stLevel.byKey.get(st.state) : null;
    link.base({ dimOthers: true, states: row ? new Set([row.ref]) : undefined });
    stateChip.innerHTML = row ? `<span class="adv-fchip">${esc(t("adv.mil.state_chip", { name: row.name, n: int(vis.length) }))}<button type="button" data-clear-state aria-label="${esc(t("adv.clear"))}">✕</button></span>` : "";
  }
  apply();

  return {
    onMapHover(h) {
      const it = h.cell >= 0 ? cellInst.get(h.cell) : null;
      if (it) instTable.setHot(it.key);
    },
    onEscape() {
      if (st.state) { setState(null); return true; }
      return false;
    },
  };
}
