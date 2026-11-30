import { css } from "../color.js";
import { dec, esc, int, money, pct, popShort } from "../format.js";
import { t } from "../i18n.js";
import { isCapital } from "../world.js";
import { amenities, industries, gdpRow, popLine, growthSpan, showPanel, hidePanel, isTown, powiatLabel, powiatNote, powiatBenchmarks } from "./infoPanel.js";
import { dataText, voivodeshipName, zl } from "./tx.js";
import { mountFinanceTeaser } from "./finance.js";

export function panelHead(city) {
  if (isTown(city)) {
    return { title: powiatLabel(city), sub: esc(dataText(city, "full") || "") };
  }
  if (city.powiat_rights) {
    return { title: powiatLabel(city), sub: "" };
  }
  const note = powiatNote(city);
  if (city.seat_name && city.seat_population != null && city.seat_population !== city.population) {
    return { title: powiatLabel(city), sub: esc(`${note} (${int(city.seat_population)} ${t("tip.people")})`) };
  }
  return { title: powiatLabel(city), sub: esc(note || dataText(city, "full") || "") };
}

export function stateChips(city, w, linked) {
  return (city.states || [])
    .map((abbr) => ({ abbr, i: w.raw.states.findIndex((s) => s.abbr === abbr) }))
    .map(({ abbr, i }) => {
      const name = i >= 0 ? t("panel.voivodeship.short", { name: voivodeshipName(w.raw.states[i].name) }) : abbr;
      return i >= 0 && linked
        ? `<button class="chip" data-state="${i}" title="${esc(t("panel.openVoivodeship", { name: w.raw.states[i].name }))}">${esc(name)}</button>`
        : `<span class="chip">${esc(name)}</span>`;
    })
    .join("");
}

const signedInt = (d) => `${d >= 0 ? "+" : "−"}${Math.round(Math.abs(d * 100))}%`;

function kpiCard(label, value, sub, rank = null, count = 0) {
  const rk = rank != null ? `<span class="cp-kpi-rk">#${esc(int(rank))}${count ? ` ${esc(t("cv.of", { n: count }))}` : ""}</span>` : "";
  return `<div class="cp-kpi">
    <div class="cp-kpi-l"><span>${esc(label)}</span>${rk}</div>
    <div class="cp-kpi-v">${value}</div>
    ${sub ? `<div class="cp-kpi-c">${sub}</div>` : ""}
  </div>`;
}

function quickKpiGrid(city, nation, cities) {
  const n = nation.nation || {};
  const bench = powiatBenchmarks(cities);
  const nPow = (cities || []).filter((c) => c?.tier === "city").length || 380;
  const tiles = [];

  if (city.population != null) {
    const g = Number.isFinite(city.growth) ? city.growth : null;
    const yrs = Array.isArray(city.growth_years) ? city.growth_years : null;
    const sub = g == null ? "" : `<span class="${g >= 0 ? "good" : "bad"}">${g >= 0 ? "▲" : "▼"} ${esc(dec(Math.abs(g * 100), 1))}%</span>${yrs ? ` ${esc(t("growth.since", { year: yrs[0] }))}` : ""}`;
    const popVal = city.population >= 1e6 ? popShort(city.population) : int(city.population);
    tiles.push(kpiCard(t("stat.population"), esc(popVal), sub, city.ranks?.population ?? null, nPow));
  }

  if (city.median_income != null) {
    const rk = bench.median_income?.rankOf(city.median_income) ?? null;
    let sub = "";
    if (n.median_income != null && n.median_income > 0) {
      const diff = city.median_income / n.median_income - 1;
      const cls = Math.abs(diff) < 0.03 ? "" : diff > 0 ? "good" : "bad";
      sub = esc(t("cv.vsNation", { diff: "\u0001" })).replace("\u0001", () => `<span class="${cls}">${esc(signedInt(diff))}</span>`);
    }
    tiles.push(kpiCard(t("cv.kpi.wageShort"), esc(zl(city.median_income)), sub, rk, bench.median_income?.count || 0));
  }

  if (city.unemployment != null) {
    const rk = bench.unemployment?.rankOf(city.unemployment) ?? null;
    const ref = n.unemployment ?? bench.unemployment?.median ?? null;
    const sub = ref != null
      ? esc(n.unemployment != null ? `${t("cv.nationShort")} ${pct(ref, 1)}` : t("cv.kpi.medPowiat", { v: pct(ref, 1) }))
      : "";
    tiles.push(kpiCard(t("stat.unemployment"), esc(pct(city.unemployment, 1)), sub, rk, bench.unemployment?.count || 0));
  }

  if (city.home_value != null) {
    const rk = bench.home_value?.rankOf(city.home_value) ?? null;
    const ref = n.home_value ?? bench.home_value?.median ?? null;
    const sub = ref != null
      ? esc(n.home_value != null ? `${t("cv.nationShort")} ${zl(ref)}` : t("cv.kpi.medPowiat", { v: zl(ref) }))
      : "";
    tiles.push(kpiCard(t("cv.kpi.flatPriceShort"), esc(zl(city.home_value)), sub, rk, bench.home_value?.count || 0));
  }

  if (!tiles.length) return "";
  const rankNote = `<p class="muted cp-scale-note">${esc(t("cv.kpi.rankNote", { n: nPow }))}</p>`;
  return `<div class="cp-kpis">${tiles.join("")}</div>${rankNote}`;
}

export function openCityPanel(city, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation || {};
  const town = isTown(city);
  const owner = city.cell != null ? w.raw.owner[city.cell] : -1;
  const col = css(w.stateColor[owner] || [190, 190, 190]);
  const states = stateChips(city, w, !!ctx.onState);
  const head = panelHead(city);
  const cardButton = ctx.onCard
    ? `<div class="cp-actions"><button class="btn" data-card title="${esc(t("card.button.tip"))}">${esc(t("card.button"))}</button></div>` : "";

  if (town) {
    const sameTier = (ctx.cities || []).filter((c) => isTown(c)).length;
    const rank = city.ranks?.population
      ? `<div class="cp-pop muted">${esc(t("panel.rankPop", { r: city.ranks.population, n: sameTier ? int(sameTier) : "–" }))}</div>` : "";
    const toCity = ctx.onCity && ctx.cities?.find((c) => c.id === city.city);
    const stats = amenities(city, n) + gdpRow(city);
    showPanel({
      kind: "city",
      kindLabel: t("panel.kind.town"),
      stripe: col,
      title: head.title,
      titleHtml: esc(head.title),
      sub: `${head.sub}${states ? `<div class="chips">${states}</div>` : ""}`,
      headExtra: popLine(city, growthSpan(city, n)) + rank + cardButton,
      sections: [
        stats && { title: esc(t("panel.wellbeing")), html: stats + `<p class="muted">${esc(t("panel.townNote"))}</p>` },
        toCity && { title: esc(t("panel.partOf")), html: `<div class="city-list"><button class="city-row" data-city="${esc(toCity.id)}"><span class="cr-name">${esc(powiatLabel(toCity))}</span>
          <span class="cr-pop">${popShort(toCity.population)}</span><span class="cr-go" aria-hidden="true">›</span></button></div>` },
        !stats && { title: esc(t("panel.data")), html: `<p class="muted">${esc(t("panel.onlyPopulation"))}</p>` },
      ],
      foot: esc(t("panel.source", { source: nation.vintage || "" })),
      onClose: ctx.onClose,
      onPedia: ctx.onPedia,
      wire(panel) {
        panel.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => ctx.onState(+b.dataset.state)));
        panel.querySelectorAll("[data-card]").forEach((b) => (b.onclick = () => ctx.onCard(city)));
        panel.querySelectorAll("[data-city]").forEach((b) => (b.onclick = () => ctx.onCity(toCity)));
      },
    });
    return;
  }

  const kpis = quickKpiGrid(city, nation, ctx.cities);
  const jobs = industries(city, nation, 5);
  showPanel({
    kind: "city",
    kindLabel: t(city.powiat_rights ? "cv.kind.rights" : "cv.kind.land"),
    stripe: col,
    title: head.title,
    titleHtml: `${isCapital(city) ? `<span class="cap" title="${esc(t("panel.capital"))}">★</span> ` : ""}${esc(head.title)}`,
    sub: `${head.sub}${states ? `<div class="chips">${states}</div>` : ""}`,
    headExtra: cardButton,
    sections: [
      kpis && { title: "", html: kpis },
      jobs && { title: esc(t("panel.jobsTop")), html: jobs },
      { title: "", html: `<div class="fin-teaser-slot" data-fin-teaser="${esc(city.id)}"></div>` },
      !kpis && !jobs && { title: esc(t("panel.data")), html: `<p class="muted">${esc(t("panel.onlyPopulation"))}</p>` },
    ],
    foot: esc(t("panel.source", { source: nation.vintage || "" })),
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      mountFinanceTeaser(panel, ctx.loadData);
      panel.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => ctx.onState(+b.dataset.state)));
      panel.querySelectorAll("[data-card]").forEach((b) => (b.onclick = () => ctx.onCard(city)));
    },
  });
}

export const closeCityPanel = hidePanel;
