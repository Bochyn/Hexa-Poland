import { esc, int, money } from "../format.js";
import { t, lang, registerDict } from "../i18n.js";
import { cleanCompanyName, logoSrc } from "./finance.js";
import { findSource, sourceLink } from "./sourceLink.js";
import PL from "../i18n/companies-pl.js";
import EN from "../i18n/companies-en.js";

registerDict("pl", PL);
registerDict("en", EN);

const NONE = "–";
const FIRST_SHOWN = 3;
const MORE_STEP = 20;
const txt = (o, k) => (lang() === "pl" && o?.[`${k}_pl`]) || o?.[k] || "";
const num = (v) => typeof v === "number" && Number.isFinite(v);
const revText = (v) => (num(v) ? money(v) : NONE);

function safePageUrl(u) {
  return typeof u === "string" && /^https?:\/\/[^\s]+$/.test(u) ? u : "";
}

function logoHtml(co, logos) {
  const lg = logos?.logos?.[co.nip];
  const src = lg ? logoSrc(lg.file) : "";
  if (!src) return "";
  const img = `<img class="co-logo" src="${esc(src)}" alt="" loading="lazy" width="36" height="18">`;
  const page = safePageUrl(lg.page_url);
  return page
    ? `<a class="co-logo-link" href="${esc(page)}" target="_blank" rel="noopener" title="${esc(t("co.logoPage", { name: co.name }))}">${img}</a>`
    : img;
}

export function sectionCompanies(file, cityId, section) {
  if (!file?.cities || !cityId || !section) return null;
  const box = file.cities[cityId]?.sections?.[section];
  if (!box || !num(box.n) || box.n < 1 || !Array.isArray(box.top) || !box.top.length) return null;
  return { n: box.n, top: box.top };
}

export function sectionCompaniesHtml(file, cityId, section, logos = null) {
  const box = sectionCompanies(file, cityId, section);
  if (!box) return "";
  const lead = cleanCompanyName(box.top[0].name, { stripForm: true }) || cleanCompanyName(box.top[0].name);
  const sumLabel = box.n === 1 ? t("co.summaryOne") : t("co.summaryMany", { n: int(box.n) });

  const rowLogos = box.top.map((co) => logoHtml(co, logos));
  const anyLogo = rowLogos.some(Boolean);
  const items = box.top.map((co, i) => {
    const clean = cleanCompanyName(co.name);
    const tip = co.pkd ? `${co.name} (PKD ${co.pkd})` : co.name;
    const logoCol = anyLogo ? `<span class="co-logo-box">${rowLogos[i]}</span>` : "";
    return `<li class="co-row${anyLogo ? " has-logo" : ""}"${i < FIRST_SHOWN ? "" : " hidden"} title="${esc(tip)}">${logoCol}<span class="co-name">${esc(clean)}</span><b class="co-rev" aria-label="${esc(t("co.revLabel"))}">${esc(revText(co.revenue))}</b></li>`;
  }).join("");

  const rest = box.top.length - FIRST_SHOWN;
  const moreHtml = rest > 0 ? `<button type="button" class="btn co-more" data-co-more>${esc(t("co.showMore", { n: int(rest) }))}</button>` : "";
  const notice = anyLogo && logos?.notice ? `<p class="muted co-notice">${esc(txt(logos.notice, "text"))}</p>` : "";

  return `<details class="co-sec" open><summary class="co-sum"><span class="co-sum-lbl">${esc(sumLabel)}:</span> <span class="co-sum-lead">${esc(lead)}</span></summary><ul class="co-list">${items}</ul>${moreHtml}${notice}</details>`;
}

export function showMoreCompanies(sec, step = MORE_STEP) {
  const hidden = [...sec.querySelectorAll(".co-row[hidden]")];
  hidden.slice(0, step).forEach((row) => { row.hidden = false; });
  const left = Math.max(0, hidden.length - step);
  const btn = sec.querySelector("[data-co-more]");
  if (btn && left) btn.textContent = t("co.showMore", { n: int(left) });
  else if (btn) {
    if (btn.ownerDocument?.activeElement === btn) sec.querySelector(".co-sum")?.focus();
    btn.remove();
  }
  return left;
}

export function companiesNoteHtml(file, sources = null, { none = false } = {}) {
  const note = txt(file, "note");
  if (!note) return "";
  const ids = Array.isArray(file?.sources) ? file.sources.filter((id) => id !== file?.size_classes?.source) : [];
  const links = ids
    .map((id) => findSource(sources, id))
    .filter(Boolean)
    .map((s) => sourceLink(s, txt(s, "title") || s.id));
  const MARK = "\u0001";
  const srcHtml = links.length
    ? ` <span class="co-sources">${esc(t("co.sources", { list: MARK })).replace(MARK, () => links.join(", "))}</span>`
    : "";
  const lead = none ? `<b class="co-none">${esc(t("co.none"))}</b> ` : "";
  return `<p class="muted cv-note co-note">${lead}${esc(note)}${srcHtml}</p>`;
}

export function noCompanies(file, cityId) {
  const c = file?.cities?.[cityId];
  return !!c && !(c.unclassified > 0) && !Object.values(c.sections || {}).some((box) => num(box?.n) && box.n > 0);
}

export function companiesMethodHtml(file, sources = null) {
  const list = Array.isArray(file?.rules) ? file.rules.filter((r) => txt(r, "text")) : [];
  if (!list.length) return "";
  const MARK = "\u0001";
  const items = list.map((r) => {
    const s = r.source_id ? findSource(sources, r.source_id) : null;
    const src = s ? ` <span class="co-sources">${esc(t("co.sizesSource", { src: MARK })).replace(MARK, () => sourceLink(s, txt(s, "title") || s.id))}</span>` : "";
    return `<li><span>${esc(txt(r, "text"))}</span>${src}</li>`;
  }).join("");
  const year = num(file.year) ? String(Math.trunc(file.year)) : NONE;
  return `<p><b>${esc(t("co.methodTitle", { year }))}:</b></p><ul class="cv-method-list">${items}</ul>`;
}

export function sizeClassesHtml(file, cityId, sources = null) {
  const sc = file?.size_classes;
  const sz = file?.cities?.[cityId]?.sizes;
  if (!sc || !Array.isArray(sc.bands) || !sc.bands.length || !sz || typeof sz !== "object") return "";

  const cells = sc.bands.map((b) => {
    const label = txt(b, "label") || b.id;
    const val = sz[b.id];
    const shown = num(val) ? int(val) : NONE;
    return `<div class="co-sz-cell"><span class="co-sz-band">${esc(label)}</span><b class="co-sz-val">${esc(shown)}</b></div>`;
  }).join("");

  const yr = num(sc.year) ? String(Math.trunc(sc.year)) : NONE;
  const heading = t("co.sizesHeading", { year: yr });
  const rule = txt(sc, "rule");
  const srcObj = sc.source ? findSource(sources, sc.source) : null;
  const MARK = "\u0001";
  const srcHtml = srcObj
    ? ` <span class="co-sources">${esc(t("co.sizesSource", { src: MARK })).replace(MARK, () => sourceLink(srcObj, txt(srcObj, "title") || srcObj.id))}</span>`
    : "";
  const ruleHtml = rule || srcHtml ? `<p class="muted cv-note co-sz-note">${esc(rule)}${srcHtml}</p>` : "";

  return `<div class="co-sz"><div class="co-sz-head"><span class="co-sz-title">${esc(heading)}</span><span class="co-sz-unit">${esc(t("co.sizesUnit"))}</span></div><div class="co-sz-grid">${cells}</div>${ruleHtml}</div>`;
}
