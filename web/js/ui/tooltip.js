import { esc, int, popShort, compact } from "../format.js";
import { lang, plural, t } from "../i18n.js";
import { formatLensValue, lensLevelNote, lensName } from "./lenses.js";
import { glyph } from "./icon.js";
import { FOREIGN } from "../world.js";
import { dataText, voivodeshipName } from "./tx.js";
import { powiatLabel } from "./infoPanel.js";
import { cellCountry } from "../render/neighbours.js";
import { shownPopulation } from "../country.js";

const el = () => document.getElementById("tooltip");

const entry = (table, id) => table.find((x) => x.id === id);
const terrainName = (kind, e) => (e ? dataText(e, "name", `terrain.${kind}.${e.key ?? e.id}`) : null);
const resName = (type) => dataText(type, "name", `res.${type.id}`);

const peopleOf = shownPopulation;

export function showCellTooltip(mx, my, w, i, lens, showResources = true) {
  const raw = w.raw;
  const lines = [];
  const here = w.citiesByCell?.get(i) || (w.cityByCell.get(i) ? [w.cityByCell.get(i)] : []);
  for (const c of here.slice(0, 4)) lines.push(`<b>${esc(c.name)}</b> <span class="muted">· ${popShort(peopleOf(c))} ${esc(t("tip.people"))}</span>`);
  if (here.length > 4) lines.push(`<span class="muted">${esc(t("tip.more", { n: here.length - 4 }))}</span>`);

  const wt = w.water[i];
  if (wt) {
    const depth = raw.elev[i] < 0 ? ` <span class="muted">· ${esc(t("tip.deep", { d: int(-raw.elev[i]) }))}</span>` : "";
    lines.push(`<b>${esc(terrainName("water", entry(w.tables.water, wt)) || t("tip.water"))}</b>${depth}`);
  } else {
    const cover = w.cover[i] > 0 ? terrainName("cover", entry(w.tables.cover, w.cover[i])) : null;
    const relief = w.relief[i] > 0 ? terrainName("relief", entry(w.tables.relief, w.relief[i])) : null;
    const terrain = [cover, relief].filter(Boolean).join(" · ") || (relief ?? t("tip.land"));
    lines.push(`<b>${esc(terrain)}</b> <span class="muted">· ${int(raw.elev[i])} m</span>`);
  }
  const o = raw.owner[i];
  if (o >= 0) {
    const gmina = raw.county[i] >= 0 ? raw.counties[raw.county[i]].name : "";
    const voivodeship = voivodeshipName(raw.states[o].name);
    lines.push(esc(gmina ? t("tip.place", { gmina, voivodeship }) : t("panel.voivodeship.short", { name: voivodeship })));
    if (lens) lines.push(`${glyph(lens, 13)} ${esc(lensName(lens))}: <b>${esc(formatLensValue(lens, lens.values[i]))}</b>${lensLevelNote(lens)}`);
  } else if (o === FOREIGN) {
    const c = cellCountry(w, i);
    lines.push(`<span class="muted">${esc(c ? (lang() === "pl" && c.name_pl) || c.name : t("tip.foreign"))}</span>`);
  }
  const res = showResources && w.resources?.byCell.get(i);
  if (res) {
    for (const it of res.slice(0, 4)) {
      const ty = w.resources.typeById.get(it.type);
      const tn = resName(ty);
      const num = it.value == null ? "" : Math.abs(it.value) < 1e6 ? int(it.value) : compact(it.value);
      const val = num ? ` · ${num}${dataText(ty, "unit") ? " " + esc(dataText(ty, "unit")) : ""}` : "";
      const nm = dataText(it, "name");
      const kind = nm && nm !== tn ? ` <span class="muted">· ${esc(tn)}${val}</span>` : `<span class="muted">${val}</span>`;
      lines.push(`<span style="color:${esc(ty.color || "var(--text)")}">${glyph(ty, 13)}</span> ${esc(nm || tn)}${kind}`);
    }
    if (res.length > 4) lines.push(`<span class="muted">${esc(t("tip.more", { n: res.length - 4 }))}</span>`);
  }
  if (here.length > 1) lines.push(`<span class="muted">${esc(t("tip.openCell", { n: here.length, cities: plural(here.length, [t("cell.city.one"), t("cell.city.few"), t("cell.city.many")]) }))}</span>`);
  else if (here.length) lines.push(`<span class="muted">${esc(t("tip.openCity"))}</span>`);
  else if (o >= 0) lines.push(`<span class="muted">${esc(t("tip.openVoivodeship", { name: voivodeshipName(raw.states[o].name) }))}</span>`);
  show(mx, my, lines.join("<br>"));
}

export function showHtmlTooltip(mx, my, content) {
  if (content == null || content === "") return hideTooltip();
  const html = typeof content === "string" ? content : esc(content.text ?? "");
  show(mx, my, html);
}

export function showCityTooltip(mx, my, city) {
  const powiat = powiatLabel(city);
  const line = powiat !== city.name ? `<br><span class="muted">${esc(powiat)}</span>` : "";
  show(mx, my, `<b>${esc(dataText(city, "full") || city.name)}</b>${line}<br><span class="muted">${esc(t("tip.openCity"))}</span>`);
}

let lastTipEl = null, lastHtml = null, lastW = 0, lastH = 0;

function show(mx, my, html) {
  const tip = el();
  const contentChanged = tip !== lastTipEl || html !== lastHtml;
  const needMeasure = contentChanged || tip.hidden || !lastW || !lastH;
  if (needMeasure) {
    if (contentChanged) tip.innerHTML = html;
    tip.hidden = false;
    const r = tip.getBoundingClientRect();
    lastTipEl = tip;
    lastHtml = html;
    lastW = r.width;
    lastH = r.height;
  }
  let left = mx + 16, top = my + 16;
  const body = document.body;
  if (!body || body.classList.contains("panel-open") || body.classList.contains("dock-open")) {
    for (const p of document.querySelectorAll("#city-panel:not([hidden]), .app-dock:not([hidden])")) {
      const b = p.getBoundingClientRect();
      if (left >= b.right || left + lastW <= b.left || top >= b.bottom || top + lastH <= b.top) continue;
      if (b.width > window.innerWidth * 0.6) top = b.top - lastH - 8;
      else left = mx < b.left ? b.left - lastW - 8 : b.right + 8;
    }
  }
  tip.style.left = Math.max(4, Math.min(window.innerWidth - lastW - 8, left)) + "px";
  tip.style.top = Math.max(4, Math.min(window.innerHeight - lastH - 8, top)) + "px";
}

export function hideTooltip() {
  lastHtml = null;
  el().hidden = true;
}
