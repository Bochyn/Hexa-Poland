import { esc, fin } from "../core/util.js";
import { mw, mwFor, int, count3, fmtValue } from "../core/fmt.js";
import { barList, shareBar, stackedBars, sizeLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, chips, sourcesHtml } from "../core/view.js";
import { frameBox, focusPoint } from "../core/frame.js";
import { glyph } from "../../../ui/icon.js";
import { t } from "../../../i18n.js";
import { dataText } from "../../../ui/tx.js";

export const FIELDS = ["energy_mw", "population"];
const GROUPS = [
  { id: "thermal", types: ["coal_plant", "gas_plant"] },
  { id: "water", types: ["hydro", "pumped_storage"] },
  { id: "renew", types: ["wind", "solar"] },
  { id: "mines", types: ["coal", "lignite", "copper", "salt"] },
  { id: "plays", types: ["oil", "gas"] },
];

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const res = app.data.resources;
  if (!res) {
    el.innerHTML = `<p class="adv-empty pad">${esc(t("adv.ene.no_data"))}</p>`;
    return {};
  }
  const types = res.types;
  const typeById = new Map(types.map((x) => [x.id, x]));
  const tName = (id) => dataText(typeById.get(id) || {}, "name") || id;
  const items = res.items.map((it, i) => ({ ...it, name: dataText(it, "name"), idx: i, key: String(i) }));
  const nat = res.summary?.national || {};
  const isMW = (id) => typeById.get(id)?.unit === "MW";
  const mwTypes = types.filter((x) => x.unit === "MW");
  const states = app.data.states || [];
  const stateIdx = new Map(states.map((s, i) => [s.abbr, i]));
  const listed = new Set(GROUPS.flatMap((g) => g.types));
  const groups = GROUPS.map((g) => ({ ...g, label: t(`adv.ene.g.${g.id}`), types: g.types.filter((x) => typeById.has(x)) })).filter((g) => g.types.length);
  const extra = types.filter((x) => !listed.has(x.id)).map((x) => x.id);
  if (extra.length) groups.push({ id: "other", label: t("adv.ene.g.other"), types: extra });

  const st = { on: new Set(types.map((x) => x.id)), min: 0, state: null };
  ctx.setShowResources(true);

  const totalMW = mwTypes.reduce((a, x) => a + (nat[x.id]?.value || 0), 0);
  const sites = mwTypes.reduce((a, x) => a + (nat[x.id]?.count || 0), 0);
  const mineAreas = groups.find((g) => g.id === "mines")?.types.reduce((a, x) => a + (nat[x]?.count || 0), 0) || 0;
  const top = el.appendChild(document.createElement("div"));
  top.innerHTML = tiles([
    { label: t("adv.ene.mapped_power"), value: mw(totalMW), sub: t("adv.ene.sites", { n: int(sites) }) },
    { label: t("adv.ene.mines"), value: int(mineAreas), sub: t("adv.ene.mines_sub") },
    { label: t("adv.ene.hydrocarbons"), value: int((nat.oil?.count || 0) + (nat.gas?.count || 0)), sub: t("adv.ene.hydrocarbons_sub") },
  ]) + `<p class="adv-callout">${esc(dataText(res.summary || {}, "note") || t("adv.ene.note_default"))}</p>`;

  const mixBody = section(el, { title: t("adv.ene.mix_title"), kicker: t("adv.ene.mix_kicker"), note: t("adv.ene.mix_note") });
  const mwNat = mwFor(mwTypes.map((x) => nat[x.id]?.value));
  const mixParts = mwTypes.map((x) => ({ key: x.id, label: tName(x.id), value: nat[x.id]?.value || 0, color: x.color, text: mwNat(nat[x.id]?.value), icon: glyph(x, 14) })).sort((a, b) => b.value - a.value);
  const mixHover = (p) => {
    if (!p) { link.hover(null); bubbles.setSelected(null); return; }
    const set = new Set(visible().filter((it) => it.type === p.key).map((it) => it.idx));
    link.hover({ resources: set, dimOthers: true });
    bubbles.setSelected(new Set(visible().filter((it) => it.type === p.key).map((it) => it.key)));
  };
  const solo = (typeId) => {
    const only = st.on.size === 1 && st.on.has(typeId);
    st.on = only ? new Set(types.map((x) => x.id)) : new Set([typeId]);
    typeChips.set(st.on);
    apply();
  };
  shareBar(mixBody, { parts: mixParts, legend: false, onHover: mixHover, onClick: (p) => solo(p.key) });
  const mixBars = barList(mixBody, {
    rows: mixParts.map((p) => ({ ...p, sub: t("adv.ene.sites", { n: int(nat[p.key]?.count || 0) }) })),
    onHover: mixHover, onClick: (p) => solo(p.key), ariaLabel: t("adv.ene.mix_title"),
  });

  const fBody = section(el, { title: t("adv.ene.filter_title"), note: t("adv.ene.filter_note") });
  const typeChips = chips(fBody, {
    label: t("adv.ene.types"),
    items: groups.flatMap((g) => g.types.map((id) => {
      const ty = typeById.get(id);
      return { key: id, label: tName(id), color: ty.color, icon: glyph(ty, 13), count: nat[id]?.count ?? null };
    })),
    onChange: (on) => { st.on = on; apply(); },
  });
  const quick = document.createElement("div");
  quick.className = "adv-row";
  quick.innerHTML = groups.map((g) => `<button type="button" class="adv-mini" data-g="${g.id}">${esc(g.label)}</button>`).join("") +
    `<button type="button" class="adv-mini" data-g="all">${esc(t("adv.all"))}</button><button type="button" class="adv-mini" data-g="none">${esc(t("adv.none"))}</button>`;
  fBody.appendChild(quick);
  quick.addEventListener("click", (e) => {
    const g = e.target.closest("[data-g]")?.dataset.g;
    if (!g) return;
    st.on = g === "all" ? new Set(types.map((x) => x.id)) : g === "none" ? new Set() : new Set(groups.find((x) => x.id === g).types);
    typeChips.set(st.on);
    apply();
  });
  const slider = document.createElement("div");
  slider.className = "adv-slider";
  slider.innerHTML = `<label><span>${esc(t("adv.ene.min_size"))}</span><input type="range" min="0" max="1500" step="50" value="0" aria-label="${esc(t("adv.ene.min_aria"))}"><b>${esc(t("adv.ene.any_size"))}</b></label>
    <p class="adv-note adv-min-note" hidden>${esc(t("adv.ene.min_note"))}</p>`;
  fBody.appendChild(slider);
  const range = slider.querySelector("input");
  range.addEventListener("input", () => {
    st.min = +range.value;
    slider.querySelector("b").textContent = st.min ? `≥ ${int(st.min)} MW` : t("adv.ene.any_size");
    slider.querySelector(".adv-min-note").hidden = !st.min;
    apply();
  });
  const stateChip = document.createElement("div");
  stateChip.className = "adv-row adv-filterbar";
  fBody.appendChild(stateChip);
  stateChip.addEventListener("click", (e) => { if (e.target.closest("[data-clear-state]")) setState(null); });
  const legendBox = document.createElement("div");
  fBody.appendChild(legendBox);

  const tBody = section(el, { title: t("adv.ene.sites_title"), note: t("adv.ene.sites_note") });
  const sizeSort = (r) => (isMW(r.type) && fin(r.value) ? r.value : null);
  const stName = (abbr) => data.levels.states.byKey.get(abbr)?.name || abbr || "–";
  const table = createTable(tBody, {
    caption: t("adv.ene.sites_title"),
    search: t("adv.ene.search"),
    searchText: (r) => `${r.name} ${stName(r.state)} ${dataText(r, "detail")} ${tName(r.type)}`,
    rank: true,
    columns: [
      { key: "name", label: t("adv.ene.site"), align: "l", width: "minmax(0,1.6fr)", value: (r) => r.name, html: (r) => `<span class="ic">${glyph(typeById.get(r.type), 13)}</span>${esc(r.name)}` },
      { key: "type", label: t("adv.ene.type"), align: "l", width: "minmax(0,1fr)", value: (r) => tName(r.type), text: (r) => tName(r.type) },
      { key: "state", label: t("adv.ene.state"), align: "l", width: "minmax(0,.9fr)", hideBelow: 420, value: (r) => stName(r.state), text: (r) => stName(r.state) },
      { key: "value", label: t("adv.ene.size"), width: "minmax(0,.95fr)", value: sizeSort, text: (r) => sizeText(r), title: t("adv.ene.size_tip") },
    ],
    rows: [],
    sort: { key: "value", dir: "desc" },
    maxHeight: 300,
    onHover: (r) => {
      link.hover(r ? { resources: new Set([r.idx]), dimOthers: true, label: r.name } : null);
      bubbles.setHot(r ? r.key : null);
    },
    onClick: (r) => flyTo(r),
  });
  function sizeText(r) {
    const ty = typeById.get(r.type);
    if (!fin(r.value)) return "–";
    if (ty?.unit === "MW") return mw(r.value);
    if (/km/.test(ty?.unit || "")) return `${count3(r.value)} km²`;
    return fmtValue("float", r.value);
  }
  function flyTo(r) {
    focusPoint(app, r.x, r.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2)));
  }

  const sBody = section(el, { title: t("adv.ene.by_state"), note: t("adv.ene.by_state_note") });
  const mwState = mwFor(states.map((s) => s.energy?.total));
  const stateRows = states
    .map((s, i) => ({ key: s.abbr, label: s.name, idx: i, parts: s.energy?.by_type || {}, total: s.energy?.total || 0, text: mwState(s.energy?.total) }))
    .filter((r) => r.total > 0)
    .sort((a, b) => b.total - a.total);
  const stacks = stackedBars(sBody, {
    rows: stateRows, keys: mwTypes.map((x) => ({ key: x.id, label: tName(x.id), color: x.color })), fmt: (v) => mwState(v),
    ariaLabel: t("adv.ene.by_state"),
    onHover: (x) => {
      if (!x) return link.hover(null);
      const sIdx = x.row.idx;
      const set = x.part ? new Set(items.filter((it) => it.state === x.row.key && it.type === x.part).map((it) => it.idx)) : undefined;
      link.hover({ states: new Set([sIdx]), resources: set, dimOthers: true, label: x.part ? `${x.row.label}: ${tName(x.part)}` : x.row.label });
    },
    onClick: (x) => setState(st.state === x.row.key ? null : x.row.key, true),
  });
  const noPower = states.filter((s) => !(s.energy?.total > 0)).map((s) => s.name);
  if (noPower.length) sBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.ene.no_power", { list: noPower.join(", ") }))}</p>`);

  const eBody = section(el, { title: t("adv.ene.symbols"), note: t("adv.ene.symbols_note") });
  eBody.innerHTML = groups.map((g) => `<h4 class="adv-h4">${esc(g.label)}</h4>${g.types.map((id) => {
    const ty = typeById.get(id);
    const s = nat[id] || {};
    const src = data.source(ty.source);
    const unitName = dataText(ty, "unit");
    const total = fin(s.value) ? (ty.unit === "MW" ? mwNat(s.value) : `${count3(s.value)} ${unitName}`) : ty.unit === "km²" ? t("adv.ene.not_additive") : "";
    return `<div class="adv-explain" style="--cc:${esc(ty.color)}"><span class="ic">${glyph(ty, 22)}</span><div>
      <b>${esc(tName(id))}</b> <span class="sub">${esc(t("adv.ene.mapped", { n: int(s.count || 0) }))}${total ? ` · ${esc(total)}` : ""} · ${esc(t("adv.ene.measured_in", { unit: unitName }))}</span>
      <p>${esc(dataText(ty, "description"))}</p><span class="src">${esc(t("adv.ene.source"))}: ${esc(src ? dataText(src, "title") : ty.source)}</span></div></div>`;
  }).join("")}`).join("");

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["pl_ure_oze", "jrc_ppdb", "pl_midas"], [t("adv.ene.care1"), t("adv.ene.care2"), t("adv.ene.care3")]));

  const bubbles = ctx.bubbles("sites", {
    rMax: 24,
    tip: (b) => {
      const it = b.it;
      return `<b>${esc(it.name)}</b><br>${esc(tName(it.type))} · <b>${esc(mw(it.value))}</b>${it.state ? ` · ${esc(stName(it.state))}` : ""}${it.detail ? `<br><span class="sub">${esc(dataText(it, "detail"))}</span>` : ""}`;
    },
    onHover: (b) => table.setHot(b ? b.key : null),
    onClick: (b) => { table.setHot(b.key); flyTo(b.it); },
  });

  function visible() {
    return items.filter((it) => st.on.has(it.type) && (!st.min || (isMW(it.type) && fin(it.value) && it.value >= st.min)) && (!st.state || it.state === st.state));
  }

  function setState(abbr, fly = false) {
    st.state = abbr;
    stacks.setSelected(abbr);
    apply();
    if (abbr && fly) {
      const b = app.highlightBounds({ states: new Set([stateIdx.get(abbr)]) });
      if (b) frameBox(app, b, { pad: 30, maxScale: 2.6 });
    }
  }

  function apply() {
    const typesOn = st.min ? new Set([...st.on].filter(isMW)) : st.on;
    const all = typesOn.size === types.length && !st.min;
    ctx.setResourceFilter(all ? null : { types: new Set(typesOn), minValue: st.min || undefined });
    const vis = visible();
    table.setRows(vis);
    const mwVis = vis.filter((it) => isMW(it.type) && fin(it.value));
    const vMax = Math.max(1, ...items.filter((it) => isMW(it.type) && fin(it.value)).map((it) => it.value));
    bubbles.set(mwVis.map((it) => ({ key: it.key, x: it.x, y: it.y, value: it.value, color: typeById.get(it.type).color, it })), { vMax });
    const sIdx = st.state ? stateIdx.get(st.state) : null;
    link.base({ dimOthers: true, states: sIdx != null ? new Set([sIdx]) : undefined });
    stateChip.innerHTML = st.state
      ? `<span class="adv-fchip">${esc(t("adv.ene.state_chip", { name: states[sIdx]?.name || st.state, n: int(vis.length) }))}<button type="button" data-clear-state aria-label="${esc(t("adv.clear"))}">✕</button></span>`
      : "";
    const r = (v) => 24 * Math.sqrt(v / vMax);
    legendBox.innerHTML = sizeLegend([100, 500, 2000].filter((v) => v <= vMax * 1.2), r, (v) => `${int(v)} MW`, t("adv.ene.legend"));
    mixBars.setSelected(st.on.size === 1 ? [...st.on][0] : null);
  }
  apply();

  return {
    onMapHover(h) {
      if (h.resource) {
        const it = items[res.items.indexOf(h.resource)];
        if (it) table.setHot(it.key);
      }
    },
    onEscape() {
      if (st.state) { setState(null); return true; }
      return false;
    },
    destroy() {},
  };
}
