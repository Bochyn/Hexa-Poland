import { css } from "../color.js";
import { compact, dec, esc, int, money, pct, popShort } from "../format.js";
import { plural, t } from "../i18n.js";
import { seatKind, shownPopulation } from "../country.js";
import "../ext/cityView/texts.js";
import { icon, glyph } from "./icon.js";
import { afterLeave, growOnce, rememberFocus } from "./motion.js";
import { dataText, industryName, isPln, levelName, powiatName, signedPct, tOr, voivodeshipName, yieldDesc, yieldName, zl } from "./tx.js";

export const DISTRICT_ICON = {
  agriculture: "🌾", mining: "⛏️", construction: "🏗️", manufacturing: "🏭", wholesale: "📦", retail: "🛍️",
  transportation: "🚢", utilities: "⚡", information: "📡", finance: "🏦", real_estate: "🏘️", professional: "🔬",
  management: "🏢", admin: "🗂️", education: "🎓", health: "🏥", arts: "🎭", accommodation: "🍽️", other: "🔧",
  public_admin: "🏛️",
};
const PKD_ICON = {
  A: "agriculture", B: "mining", C: "manufacturing", D: "utilities", E: "utilities", F: "construction", G: "retail", H: "transportation",
  I: "accommodation", J: "information", K: "finance", L: "real_estate", M: "professional", N: "admin", O: "public_admin", P: "education",
  Q: "health", R: "arts", S: "other",
};
export const industryIconKey = (k) => PKD_ICON[k] || k;

export const isTown = (c) => c?.tier === "town" && !!c.city;

export function powiatLabel(c) {
  if (!c) return "";
  if (c.tier !== "city" || c.powiat_rights) return c.name;
  return powiatName(c) || c.name;
}

const SEAT_NOTE = { seat: "cv.powiat.seat", largest: "cv.powiat.largest", gmina: "cv.powiat.gmina" };

export function powiatNote(c) {
  if (!c || c.tier !== "city") return "";
  if (c.powiat_rights) return t("cv.powiat.rights");
  return c.seat_name && powiatLabel(c) !== c.seat_name ? t(SEAT_NOTE[seatKind(c)], { name: c.seat_name }) : "";
}

export const seatPop = shownPopulation;

const panelEl = () => document.getElementById("city-panel");
const hasAny = (o) => !!o && Object.values(o).some((v) => v != null);

export const yieldText = (y, v) => (isPln(y.unit) ? money(v) : compact(v));

export function yieldGrid(nation, yields, ranks = null, rankOf = 0) {
  if (!hasAny(yields)) return "";
  return nation.yields
    .map((y) => {
      const v = yields?.[y.key];
      const r = ranks?.[y.key];
      const name = yieldName(y);
      const label = y.key === "gold" ? t("yield.gdp") : name;
      return `<div class="yield-tile" title="${esc(name)}${y.key === "gold" ? ` (${esc(t("yield.gdp"))})` : ""}: ${esc(yieldDesc(y))}">
        <div class="ico">${glyph(y, 20)}</div>
        <div class="val">${yieldText(y, v)}</div>
        <div class="lbl">${esc(label)}</div>
        ${r ? `<div class="rank" title="${esc(t("panel.rankTip", { n: rankOf }))}">${esc(t("panel.rankOf", { r, n: rankOf }))}</div>` : ""}</div>`;
    })
    .join("");
}

export function statRow(ic, fallback, label, v, nv, fmt, higherIsGood) {
  let cmp = "";
  if (v != null && nv != null && nv !== 0) {
    const ratio = v / nv;
    const cls = Math.abs(ratio - 1) < 0.03 || higherIsGood == null ? "" : (higherIsGood ? ratio >= 1 : ratio <= 1) ? "good" : "bad";
    const arrow = Math.abs(ratio - 1) < 0.03 ? "≈" : ratio > 1 ? "▲" : "▼";
    cmp = `<span class="cmp ${cls}">${arrow} ${esc(t("panel.nation"))} ${fmt(nv)}</span>`;
  }
  return `<div class="stat-row"><span class="sl">${icon(ic, fallback, { size: 14 })}${esc(label)}</span><span><b>${fmt(v)}</b>${cmp}</span></div>`;
}

const AMENITIES = [
  ["unemployment", "unemployment", "😐", "stat.unemployment", (x) => pct(x), false],
  ["median_income", "l-income", "💵", "stat.income", zl, true],
  ["home_value", "l-home", "🏠", "stat.home", zl, null],
];

export function amenities(o, n) {
  return AMENITIES.filter(([f]) => o[f] != null)
    .map(([f, ic, em, key, fmt, good]) => statRow(ic, em, t(key), o[f], n?.[f], fmt, good))
    .join("");
}

const benchCache = new WeakMap();
function metricStats(powiats, key, desc) {
  const vals = powiats.map((c) => c[key]).filter((v) => typeof v === "number" && Number.isFinite(v));
  if (!vals.length) return null;
  vals.sort((a, b) => (desc ? b - a : a - b));
  const mid = Math.floor(vals.length / 2);
  const median = vals.length % 2 ? vals[mid] : (vals[mid - 1] + vals[mid]) / 2;
  const rankOf = (v) => {
    if (typeof v !== "number" || !Number.isFinite(v)) return null;
    let better = 0;
    for (const x of vals) if (desc ? x > v : x < v) better++;
    return better + 1;
  };
  return { median, count: vals.length, rankOf };
}

export function powiatBenchmarks(cities) {
  if (!Array.isArray(cities) || !cities.length) return { unemployment: null, median_income: null, home_value: null };
  let b = benchCache.get(cities);
  if (!b) {
    const powiats = cities.filter((c) => c?.tier === "city");
    b = {
      unemployment: metricStats(powiats, "unemployment", false),
      median_income: metricStats(powiats, "median_income", true),
      home_value: metricStats(powiats, "home_value", true),
    };
    benchCache.set(cities, b);
  }
  return b;
}

export const WORKFORCE_BAR_MAX = 0.5;

export function industries(o, nation, limit = 0) {
  const n = nation.nation || {};
  const total = o.employed || 1;
  const nTotal = n.employed || 1;
  let rows = Object.entries(o.jobs || {})
    .filter(([, v]) => v > 0)
    .sort((a, b) => b[1] - a[1]);
  if (limit) rows = rows.slice(0, limit);
  if (!rows.length) return "";
  const list = rows
    .map(([k, v]) => {
      const share = v / total;
      const nShare = (n.jobs?.[k] || 0) / nTotal;
      const lq = nShare > 0 ? share / nShare : 1;
      const spec = lq >= 1.35 && share >= 0.03;
      const x = dec(lq, 1);
      const tip = `${industryName(nation, k)}: ${compact(v)} (${pct(share, 1)} · ${t("panel.lqTip", { x })})`;
      const ik = industryIconKey(k);
      const w = Math.max(0, Math.min(100, (share / WORKFORCE_BAR_MAX) * 100));
      return `<div class="ind${spec ? " spec" : ""}" title="${esc(tip)}"><span aria-hidden="true">${icon(`i-${ik}`, DISTRICT_ICON[ik] || "•")}</span>
        <span class="ind-nm">${esc(industryName(nation, k))}</span><span class="n">${esc(pct(share, 1))}</span>
        <div class="bar"><i style="width:${w.toFixed(1)}%"></i></div></div>`;
    })
    .join("");
  return `${list}<p class="muted cp-scale-note">${esc(t("panel.jobsScale", { max: "50%" }))}</p>`;
}

export const gdpRow = (o) =>
  o.gdp != null
    ? `<div class="stat-row"${o.gdp_estimated ? ` title="${esc(t("stat.gdpEstimated"))}"` : ""}><span class="sl">${icon("y-gold", "💰", { size: 14 })}${esc(t("yield.gdp"))}${o.gdp_year ? ` (${esc(o.gdp_year)})` : ""}</span><span><b>${o.gdp_estimated ? "≈ " : ""}${money(o.gdp)}</b>${
        o.population ? `<span class="cmp">${money(o.gdp / o.population)} ${esc(t("stat.perPerson"))}</span>` : ""}</span></div>`
    : "";

const dotted = (html) => `<span style="white-space:nowrap;margin-left:6px">${html}</span>`;

export function growthSpan(o, n = null) {
  if (!Number.isFinite(o?.growth)) return "";
  const yrs = Array.isArray(o.growth_years) && o.growth_years.length === 2 ? o.growth_years : null;
  const period = yrs ? `${yrs[0]}–${yrs[1]}` : t("growth.recent");
  const nat = Number.isFinite(n?.growth) ? ` (${t("panel.nation")} ${signedPct(n.growth)})` : "";
  const tip = t("growth.tip", { period, g: signedPct(o.growth) }) + nat;
  const level = Math.round(Math.abs(o.growth) * 1000) === 0;
  const cls = level ? "" : o.growth >= 0 ? "good" : "bad";
  return dotted(`<span class="growth ${cls}" title="${esc(tip)}">${level ? esc(t("growth.flat")) : `${o.growth >= 0 ? "▲" : "▼"} ${dec(Math.abs(o.growth * 100), 1)}%`}${
    yrs ? ` <span class="since">${esc(t("growth.since", { year: yrs[0] }))}</span>` : ""}</span>`);
}

export const popLine = (o, extra = "") => {
  const lvl = o.level_population ? ` <span class="muted">(${esc(levelName(o.level_population))})</span>` : "";
  const emp = o.employed != null ? dotted(`${int(o.employed)} ${esc(t("panel.employed"))}`) : "";
  return `<div class="cp-pop">${icon("pop", "👥", { size: 16 })} <b>${int(o.population)}</b> ${esc(plural(o.population, [t("panel.person.one"), t("panel.person.few"), t("panel.person.many")]))}${lvl}${emp}${extra}</div>`;
};

export function cityRows(list, { pop = seatPop } = {}) {
  return `<div class="city-list">${list
    .map((c) => {
      const multi = (c.states || []).length > 1 ? `<span class="muted"> · ${esc(c.states.join("–"))}</span>` : "";
      return `<button class="city-row" data-city="${esc(c.id)}" title="${esc(dataText(c, "full") || c.name)}">
        <span class="cr-name">${c.capital ? "★ " : ""}${esc(c.name)}${multi}</span>
        <span class="cr-pop">${popShort(pop(c))}</span><span class="cr-go" aria-hidden="true">›</span></button>`;
    })
    .join("")}</div>`;
}

export function openCellPanel(ctx) {
  const { w, cell, list } = ctx;
  const o = w.raw.owner[cell];
  const st = o >= 0 ? w.raw.states[o] : null;
  const gm = w.raw.county[cell] >= 0 ? w.raw.counties[w.raw.county[cell]] : null;
  showPanel({
    kind: "cell",
    kindLabel: t("panel.kind.cell"),
    stripe: css(w.stateColor[o] || [190, 190, 190]),
    title: t("cell.title", { n: list.length, cities: plural(list.length, [t("cell.city.one"), t("cell.city.few"), t("cell.city.many")]) }),
    sub: esc([gm ? t("cell.gmina", { name: gm.name }) : "", st ? t("panel.voivodeship.short", { name: voivodeshipName(st.name) }) : ""].filter(Boolean).join(", ")),
    sections: [{ title: esc(t("cell.cities")), html: cityRows(list) }],
    foot: esc(t("cell.foot")),
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-city]").forEach((b) => (b.onclick = () => ctx.onCity(list.find((c) => c.id === b.dataset.city))));
    },
  });
}

export function showPanel(spec) {
  const panel = panelEl();
  panel.dataset.kind = spec.kind;
  const kindLabel = spec.kindLabel ?? t(`panel.kind.${spec.kind}`);
  panel.setAttribute("aria-label", `${kindLabel}: ${spec.title}`);
  panel.innerHTML = `
    <div class="sheet-grip" aria-hidden="true"></div>
    <div class="cp-close-pin">
      <button type="button" class="icon-btn cp-close" aria-label="${esc(t("panel.closeLabel"))}" title="${esc(t("panel.close"))}">${icon("close", "✕", { size: 13 })}</button>
    </div>
    <div class="cp-head">
      <div class="stripe" style="background:${spec.stripe}"></div>
      <div class="cp-kind">${esc(kindLabel)}</div>
      <h2 class="cp-name">${spec.titleHtml ?? esc(spec.title)}</h2>
      ${spec.sub ? `<div class="cp-full">${spec.sub}</div>` : ""}
      ${spec.headExtra || ""}
    </div>
    ${spec.sections.filter(Boolean).map((s) => `<section class="cp-section">${s.title ? `<h3>${s.title}</h3>` : ""}${s.html}</section>`).join("")}
    <div class="cp-foot">${spec.foot || ""} <a href="#" data-pedia>${esc(t("panel.almanac"))} ›</a></div>`;
  if (panel.hidden) giveFocusBack = rememberFocus();
  panel.hidden = false;
  growOnce(panel);
  panel.scrollTop = 0;
  panel.classList.remove("dragging-sheet");
  panel.style.transform = "";
  document.body.classList.add("panel-open");
  panel.querySelector(".cp-close").onclick = spec.onClose;
  panel.querySelector("[data-pedia]").onclick = (e) => {
    e.preventDefault();
    spec.onPedia?.();
  };
  spec.wire?.(panel);
}

let giveFocusBack = null;

export function hidePanel() {
  const panel = panelEl();
  const wasOpen = !panel.hidden;
  panel.hidden = true;
  if (wasOpen && panel.contains(document.activeElement)) giveFocusBack?.();
  giveFocusBack = null;
  afterLeave(panel, () => { panel.innerHTML = ""; delete panel.dataset.kind; });
  document.body.classList.remove("panel-open");
}

export function installSheetSwipe(onClose) {
  const panel = panelEl();
  let start = null;
  panel.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" || !matchMedia("(max-width: 700px)").matches) return;
    const fromHead = e.target.closest(".sheet-grip, .cp-head");
    if (!fromHead && panel.scrollTop > 0) return;
    if (e.target.closest("button, a, input")) return;
    start = { y: e.clientY, id: e.pointerId, dy: 0, head: !!fromHead };
  });
  panel.addEventListener("pointermove", (e) => {
    if (!start || e.pointerId !== start.id) return;
    start.dy = Math.max(0, e.clientY - start.y);
    if (start.dy > 6 && (start.head || panel.scrollTop <= 0)) {
      panel.classList.add("dragging-sheet");
      panel.style.transform = `translateY(${start.dy}px)`;
    }
  });
  const end = (e) => {
    if (!start || e.pointerId !== start.id) return;
    const dy = start.dy;
    start = null;
    panel.classList.remove("dragging-sheet");
    panel.style.transform = "";
    if (dy > 80) onClose();
  };
  panel.addEventListener("pointerup", end);
  panel.addEventListener("pointercancel", end);
}
