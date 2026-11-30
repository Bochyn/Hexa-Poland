import { lang, t } from "../../i18n.js";
import { hasText } from "./texts.js";
import { esc, pct, dec } from "../../format.js";
import { compact, field, fieldStrict } from "./fmt.js";
import { icon } from "../../ui/icon.js";
import { dataText, industryName } from "../../ui/tx.js";
import { hasIcon } from "../../icons.js";
import { SLATE } from "../../palette.js";

const FALLBACK = {
  campus: ["y-science", "🎓"], commercial_hub: ["i-finance", "💰"], industrial_zone: ["i-manufacturing", "🏭"],
  harbor: ["i-transportation", "⚓"], theater_square: ["i-arts", "🎭"], entertainment_complex: ["i-accommodation", "🎡"],
  aerodrome: ["i-transportation", "✈️"], government_plaza: ["i-public_admin", "🏛"], encampment: [null, "⛺"],
  aqueduct: ["i-utilities", "💧"],
};

const catCache = new WeakMap();
function catalog(ddata) {
  let m = catCache.get(ddata);
  if (!m) catCache.set(ddata, (m = new Map((ddata?.catalog || []).map((c) => [c.id, c]))));
  return m;
}

export function iconFor(id, cat) {
  if (cat?.icon && hasIcon(cat.icon)) return cat.icon;
  const f = FALLBACK[id]?.[0];
  return f && hasIcon(f) ? f : null;
}

const subName = (c, key, nation) => (lang() === "pl" ? c.sub_pl?.[key] : null) || c.sub?.[key] || (/^[A-S]$/.test(key) ? industryName(nation, key) : key);

const shortName = (id, c) => (hasText(`cv.dist.${id}`) ? t(`cv.dist.${id}`) : field(c, "name") || id);

export function siteLabel(d) {
  if (d.approx) return t("cv.site.approx");
  const src = d.site_source ? (hasText(`cv.site.${d.site_source}`) ? t(`cv.site.${d.site_source}`) : d.site_source) : "";
  const name = dataText(d, "site_name");
  return name && src ? `${name} · ${src}` : name || src;
}

const instCache = new WeakMap();
function installationsById(mil) {
  let m = instCache.get(mil);
  if (!m) instCache.set(mil, (m = new Map((mil?.installations || []).map((i) => [i.id, i]))));
  return m;
}

export function cityDistricts(ddata, mil, id, nation = null) {
  const cat = catalog(ddata);
  const row = ddata?.cities?.[id] || null;
  const mc = mil?.cities?.[id] || null;
  const out = [];
  for (const d of row?.districts || []) {
    const c = cat.get(d.id) || {};
    const spec = d.via === "specialty" && d.sub;
    out.push({
      ...d, name: field(c, "name") || d.id, color: c.color || SLATE, icon: iconFor(d.id, c), emoji: FALLBACK[d.id]?.[1] || "◆",
      cat: c, subName: d.sub ? subName(c, d.sub, nation) : null,
      short: spec ? subName(c, d.sub, nation) : shortName(d.id, c),
      mapLq: spec ? d.sub_lq : d.lq,
      military: d.id === "encampment" && mc?.installations?.length ? mc : null,
    });
  }
  return out;
}

export function badgeOf(ddata, id) {
  if (!ddata) return ddata;
  const row = ddata.cities?.[id];
  if (!row) return null;
  if (!row.badge) return { label: t("cv.badge.diversified"), text: t("cv.badge.diversifiedText"), color: SLATE, icon: null, district: null };
  const c = catalog(ddata).get(row.badge.district) || {};
  return {
    ...row.badge, label: field(row.badge, "label"), text: field(row.badge, "text"),
    color: c.color || SLATE, icon: iconFor(row.badge.district, c), emoji: FALLBACK[row.badge.district]?.[1],
  };
}

export function badgeHtml(m, ddata) {
  const b = badgeOf(ddata, m.city.id);
  if (!b || !b.district) return "";
  return `<span class="cv-type" style="--tc:${esc(b.color)}" title="${esc(t("cv.badge.tip", { text: b.text || b.label, year: ddata.year || "" }))}">
    <span class="cv-type-ic">${icon(b.icon, b.emoji || "◆", { size: 12 })}</span>${esc(b.label)}</span>`;
}

const ge = (lb) => (lb ? "≥" : "");

function siteMetricHtml(d) {
  if (!Number.isFinite(d.site_value)) return "";
  const yr = Number.isFinite(d.site_value_year) ? ` ${d.site_value_year}` : "";
  const src = `GUS Transport${yr}`;
  if (d.site_value_unit === "passengers") {
    return `<b>${esc(compact(d.site_value))}</b><small>${esc(t("cv.dist.siteTransport", { metric: t("tip.passengers"), year: src }))}</small>`;
  }
  if (d.site_value_unit === "t") {
    return `<b>${esc(compact(d.site_value))} ${esc(t("unit.tonnes"))}</b><small>${esc(t("cv.dist.siteTransport", { metric: t("tip.cargo"), year: src }))}</small>`;
  }
  return `<b>${esc(compact(d.site_value))}</b>`;
}

function districtCard(d, mil) {
  const c = d.cat || {};
  const lb = !!d.lower_bound;
  const desc = field(c, "description");
  const supTip = lb ? ` ${t("cv.dist.lowerBound", { n: d.suppressed })}` : "";
  const caveat = fieldStrict(c, "caveat");
  const tipParts = [desc, caveat, supTip.trim()].filter(Boolean);

  const srcName = d.site_source ? (hasText(`cv.site.${d.site_source}`) ? t(`cv.site.${d.site_source}`) : d.site_source) : "";
  const siteNm = dataText(d, "site_name");
  const where = d.approx
    ? t("cv.site.approx")
    : siteNm && srcName
      ? t("cv.dist.posSource", { name: siteNm, src: srcName })
      : siteNm ? siteLabel(d) : "";
  const subParts = [];
  if (where) subParts.push(where);
  if (d.sub && d.subName) {
    const slb = !!d.sub_lower_bound;
    subParts.push(`${d.subName}${d.sub_lq != null ? ` (${ge(slb)}${dec(d.sub_lq, 1)}× ${t("cv.nationShort")})` : ""}`);
  }
  const subtitle = subParts.length ? subParts.join(" · ") : desc;

  let metric = "";
  if (d.emp != null) {
    const pkdList = Array.isArray(c.pkd) && c.pkd.length ? c.pkd.join("+") : "";
    const empWhat = pkdList ? t("cv.dist.empPkd", { pkd: pkdList }) : t("cv.dist.empPowiat");
    const lqCls = d.lq != null && d.lq >= 1.25 ? "good" : "";
    const sharePart = d.share != null ? t("cv.dist.shareOfWorkers", { share: pct(d.share, 1) }) : "";
    const detailLine = d.lq != null
      ? `<small class="${lqCls}">${esc(ge(lb))}${esc(dec(d.lq, 1))}× ${esc(t("cv.nationShort"))}${sharePart ? ` · ${esc(sharePart)}` : ""}</small>`
      : (sharePart ? `<small>${esc(sharePart)}</small>` : "");
    metric = `<b>${esc(ge(lb))}${esc(compact(d.emp))}</b><small>${esc(empWhat)}</small>${detailLine}`;
  } else if (d.site_value != null) {
    metric = siteMetricHtml(d);
  } else if (d.military?.veterans_per_1000 != null) {
    metric = `<b>${esc(dec(d.military.veterans_per_1000, 1))}</b><small>${esc(t("cv.dist.veteransShort"))}</small>`;
  }

  let milHtml = "";
  if (d.military) {
    const mc = d.military;
    const inst = installationsById(mil);
    const names = (mc.installations || []).map((i) => field(inst.get(i) || {}, "name")).filter(Boolean);
    if (names.length) {
      milHtml = `<p class="cv-dc-inst">${names.slice(0, 4).map((n) => `<span>${esc(n)}</span>`).join("")}${
        mc.installation_count > Math.min(4, names.length) ? `<small>${esc(t("cv.dist.more", { n: mc.installation_count - Math.min(4, names.length) }))}</small>` : ""}</p>`;
    }
  }

  return `<div class="cv-dc" style="--dc:${esc(d.color)}" title="${esc(tipParts.join(" "))}">
    <div class="cv-dc-h">
      <span class="cv-dc-hex">${icon(d.icon, d.emoji, { size: 15 })}</span>
      <div class="cv-dc-t"><b>${esc(d.name)}</b>${subtitle ? `<small>${esc(subtitle)}</small>` : ""}</div>
      ${metric ? `<div class="cv-dc-v">${metric}</div>` : ""}
    </div>
    ${milHtml}
  </div>`;
}

export function districtsMethodHtml(ddata, list = []) {
  if (!ddata || !list.length) return "";
  const rule = fieldStrict(ddata.rule, "text");
  const caveats = [...new Set(list.map((d) => fieldStrict(d.cat || {}, "caveat")).filter(Boolean))];
  const parts = [];
  if (rule) parts.push(`<p><b>${esc(t("cv.tab.districts"))}:</b> ${esc(rule)} ${esc(t("cv.dist.residenceNote"))}</p>`);
  for (const cav of caveats) parts.push(`<p>${esc(cav)}</p>`);
  return parts.join("");
}

export function districtsHtml(m, ddata, mil, { inlineRule = true } = {}) {
  if (ddata === undefined) return `<p class="muted cv-note">${esc(t("cv.dist.loading"))}</p>`;
  const id = m.city.id;
  const row = ddata?.cities?.[id] || null;
  if (!row) return "";
  const list = cityDistricts(ddata, mil, id, m.nation);
  if (!list.length) return "";
  const cards = `<div class="cv-dcs">${list.map((d) => districtCard(d, mil)).join("")}</div>`;
  const rule = inlineRule ? fieldStrict(ddata.rule, "text") : "";
  const ruleBlock = rule
    ? `<details class="cv-more cv-rule"><summary>${esc(t("cv.dist.how"))}</summary><p>${esc(rule)}</p><p>${esc(t("cv.dist.residenceNote"))}</p></details>`
    : "";
  return `${cards}${ruleBlock}`;
}
