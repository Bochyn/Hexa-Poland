import "./texts.js";
import { t } from "../../i18n.js";
import { esc, int, dec } from "../../format.js";
import { compact, field, fieldStrict, money, popShort } from "./fmt.js";
import { industryName } from "../../ui/tx.js";
import { powiatLabel } from "../../ui/infoPanel.js";

export function metroModel(city, metros, ddata, cityById) {
  const mt = city?.metro_id && metros?.metros?.find((x) => x.id === city.metro_id);
  if (!mt) return null;
  const dm = ddata?.metros?.[mt.id] || null;
  const members = mt.members.map((id) => {
    const c = cityById?.get(id);
    return { id, name: c ? powiatLabel(c) : id, population: c?.population ?? null, core: id === mt.core };
  });
  return {
    id: mt.id, name: mt.name, core: mt.core, count: members.length, members,
    population: mt.population, gdp: mt.gdp ?? null, gdpEstimated: !!mt.gdp_estimated,
    ratio: mt.ratio ?? null, fuaPopulation: mt.fua_population ?? null, flag: mt.flag || null,
    emp: dm?.emp ?? null, badge: dm?.badge || null, top: (dm?.top || []).filter((x) => x.pkd).slice(0, 3),
    rule: fieldStrict(metros, "rule"),
  };
}

export function metroHtml(m, nation = null) {
  if (!m) return "";
  const stat = (label, value, title) => `<div class="cv-ms"${title ? ` title="${esc(title)}"` : ""}><span>${esc(label)}</span><b>${value}</b></div>`;
  const stats = [
    stat(t("cv.metro.people"), popShort(m.population)),
    stat(t("cv.metro.count"), int(m.count)),
    m.emp != null ? stat(t("cv.metro.jobs"), popShort(m.emp)) : "",
    m.gdp != null ? stat(t("cv.metro.gdp"), `${m.gdpEstimated ? "≈ " : ""}${money(m.gdp)}`, m.gdpEstimated ? t("cv.gdp.estimated") : "") : "",
  ].filter(Boolean).join("");
  const members = m.members.map((x) => `<button type="button" class="cv-mm${x.core ? " core" : ""}" data-peer="${esc(x.id)}" title="${esc(t("cv.metro.open", { name: x.name }))}">${
    esc(x.name)}${x.population != null ? ` <small>${esc(popShort(x.population))}</small>` : ""}${x.core ? ` <em>${esc(t("cv.metro.core"))}</em>` : ""}</button>`).join("");
  const badge = m.badge ? `<p class="cv-note"><b>${esc(field(m.badge, "label"))}</b>${field(m.badge, "text") ? ` · ${esc(field(m.badge, "text"))}` : ""}</p>` : "";
  const top = m.top.length ? `<p class="cv-note">${esc(t("cv.metro.top"))}: ${m.top.map((x) => `${esc(industryName(nation, x.pkd))} <small>×${dec(x.lq, 1)}</small>`).join(", ")}</p>` : "";
  const approx = m.flag
    ? `<p class="cv-note cv-metro-approx">* ${esc(t("cv.metro.approx", { pop: compact(m.population), ratio: dec(m.ratio, 2), fua: compact(m.fuaPopulation) }))}</p>` : "";
  const rule = m.rule ? `<p class="cv-note">${esc(m.rule)}</p>` : "";
  const summaryLead = t(m.flag ? "cv.metro.leadApprox" : "cv.metro.lead", { n: m.count, pop: popShort(m.population) });
  return `<details class="cv-card cv-metro-card">
    <summary class="cv-metro-sum">
      <span class="cv-metro-sum-t">${esc(t("cv.metro.title", { name: m.name }))}</span>
      <span class="cv-metro-sum-s">${esc(summaryLead)}</span>
    </summary>
    <div class="cv-metro-body">
      <div class="cv-mstats">${stats}</div>
      ${badge}
      <div class="cv-metro-subh">${esc(t("cv.metro.members"))} <small class="cv-lv">${esc(t("cv.metro.level"))}</small></div>
      <div class="cv-mms">${members}</div>
      ${top}${approx}${rule}
    </div>
  </details>`;
}
