import { t as tDefault, lang as langDefault, registerDict } from "../i18n.js";
import { int as intDefault, dec as decDefault, esc } from "../format.js";
import { ROADS } from "../palette.js";
import { showPanel, hidePanel, powiatLabel } from "./infoPanel.js";
import { findSource, tSource } from "./sourceLink.js";
import PL from "../i18n/roads-pl.js";
import EN from "../i18n/roads-en.js";

registerDict("pl", PL);
registerDict("en", EN);

const COLLAPSE_AFTER = 8;
const VINTAGE_SOURCE = { roads: "pl_bdoo", traffic: "gddkia_gpr" };
const vintageSource = (ctx, file, part) => (file.sources?.includes(VINTAGE_SOURCE[part]) ? findSource(ctx.sources, VINTAGE_SOURCE[part]) : null);

export function renderRoadPanel(road, ctx = {}) {
  const t = ctx.t || tDefault, pl = (ctx.lang ? ctx.lang() : langDefault()) === "pl";
  const int = ctx.int || intDefault, dec = ctx.dec || decDefault, file = ctx.file || {};
  const txt = (o, k) => (pl && o?.[`${k}_pl`]) || o?.[k] || "";
  const row = (label, value, wide = false) => `<div class="road-row"><span class="road-label">${esc(label)}</span> <b class="road-value${wide ? " road-wide" : ""}">${value}</b></div>`;
  const isRail = road.kind === "rail" || road.tier != null;

  const head = isRail
    ? t("roads.rail.line", { n: road.line })
    : road.label || road.number || road.id;
  const kindName = isRail
    ? txt((file.rail_tiers || []).find((x) => x.id === road.tier), "name")
    : txt((file.classes || []).find((x) => x.id === road.class), "name");
  const header = ctx.bare ? "" : `<header class="road-head"><span class="road-plate road-plate-${esc(road.class || "rail")}">${esc(head)}</span> <span class="road-class">${esc(kindName)}</span></header>`;
  const out = [`<div class="road-panel">${header}`];

  out.push(row(t("roads.length"), esc(t("roads.km", { n: dec(road.length_km, 1) }))));
  if (isRail) {
    out.push(row(t("roads.rail.tier"), esc(kindName)));
    if (road.tracks_max != null) out.push(row(t("roads.rail.tracks"), esc(int(road.tracks_max))));
    if (road.electrified != null) out.push(row(t("roads.rail.electrified"), esc(t(road.electrified ? "roads.yes" : "roads.no"))));
  }

  const ids = road.powiaty || [];
  if (ids.length) {
    const name = (id) => esc(ctx.powiatName?.(id) ?? id);
    const shown = ids.slice(0, COLLAPSE_AFTER).map(name).join(", ");
    const rest = ids.slice(COLLAPSE_AFTER);
    const more = rest.length
      ? `, <details class="road-more"><summary>${esc(t("roads.more", { n: rest.length }))}</summary>${rest.map(name).join(", ")}</details>`
      : "";
    out.push(`<div class="road-row"><span class="road-label">${esc(t("roads.powiaty"))} (${esc(t("roads.powiatCount", { n: ids.length }))})</span> <span class="road-value road-wide">${shown}${more}</span></div>`);
  }

  const tr = road.traffic;
  out.push(`<section class="road-traffic"><h4>${esc(t("roads.traffic.title"))}</h4>`);
  if (tr) {
    out.push(row(t("roads.traffic.sdrr"), esc(int(tr.sdrr))));
    out.push(row(t("roads.traffic.hgv"), esc(int(tr.hgv))));
    if (tr.sdrr_peak != null) {
      const at = tr.peak_section?.name ? ` <span class="road-note">(${esc(tr.peak_section.name)})</span>` : "";
      out.push(row(t("roads.traffic.peak"), esc(int(tr.sdrr_peak)) + at, !!at));
    }
    if (tr.sections != null) out.push(`<div class="road-note">${esc(t("roads.traffic.sections", { n: tr.sections, km: dec(tr.measured_km, 1) }))}</div>`);
    if (file.vintage?.traffic) out.push(`<div class="road-note">${tSource(t, "roads.traffic.source", "src", file.vintage.traffic, vintageSource(ctx, file, "traffic"))}</div>`);
  } else {
    out.push(`<div class="road-note">${esc(txt(file, "traffic_rule") || t("roads.traffic.none"))}</div>`);
  }
  out.push("</section>");

  const c = road.corridor;
  if (c) {
    out.push(`<section class="road-corridor"><h4>${esc(t("roads.corridor.title"))}</h4>`);
    out.push(row(t("roads.corridor.rank"), `#${esc(int(c.rank))}`));
    out.push(row(t("roads.corridor.mean"), esc(int(c.value))));
    out.push(row(t("roads.corridor.peak"), esc(int(c.value_peak))));
    out.push(row(t("roads.corridor.work"), esc(int(c.work))));
    out.push("</section>");
  }
  out.push("</div>");
  return out.join("");
}

const STRIPE = { motorway: ROADS.motorway, expressway: ROADS.expressway, national: ROADS.national, regional: ROADS.voivodeship };

export function openRoadPanel(app, road) {
  const t = tDefault, d = app.data;
  const file = { ...d.roads, ...(road.class === "regional" ? d.roads_regional : null) };
  const powiatName = (id) => { const c = app.cityById.get(String(id)); return c ? powiatLabel(c) : id; };
  const ctx = { file, powiatName, sources: d.sources };
  const isRail = road.kind === "rail" || road.tier != null;
  const kinds = isRail ? file.rail_tiers : file.classes;
  const kind = (kinds || []).find((x) => x.id === (isRail ? road.tier : road.class));
  const pl = langDefault() === "pl";
  showPanel({
    kind: "road",
    kindLabel: (pl && kind?.name_pl) || kind?.name || t("roads.details"),
    stripe: isRail ? ROADS.rail : STRIPE[road.class] || ROADS.national,
    title: isRail ? t("roads.rail.line", { n: road.line }) : road.label || road.number || road.id,
    sections: [{ title: esc(t("roads.details")), html: renderRoadPanel(road, { ...ctx, bare: true }) }],
    foot: tSource(t, "roads.source", "src", (pl && file.vintage_pl?.roads) || file.vintage?.roads || "", vintageSource(ctx, file, "roads")),
    onClose: hidePanel,
    onPedia: () => app.pedia.open(),
  });
}

export const roadPanelOpen = () => document.getElementById("city-panel")?.dataset.kind === "road";
export const closeRoadPanel = () => { if (!roadPanelOpen()) return false; hidePanel(); return true; };
