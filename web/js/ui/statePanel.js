import { css } from "../color.js";
import { esc } from "../format.js";
import { t } from "../i18n.js";
import { yieldGrid, amenities, industries, gdpRow, popLine, growthSpan, showPanel, cityRows, isTown } from "./infoPanel.js";

export function openStatePanel(idx, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation || {};
  const geo = w.raw.states[idx] || {};
  let st = ctx.states?.[idx];
  if (st && geo.fips && st.fips && st.fips !== geo.fips) st = ctx.states.find((s) => s.fips === geo.fips);
  st = st || { ...geo };
  const name = st.name || geo.name || "";
  const abbr = st.abbr || geo.abbr || "";
  const count = ctx.states?.length || w.raw.states.length;

  const inState = (ctx.cities || []).filter((c) => (c.states || []).includes(abbr));
  const cities = inState.filter((c) => !isTown(c)).slice(0, 8);
  const cityList = cities.length ? cityRows(cities) : "";

  const hasEcon = st.population != null || (st.yields && Object.values(st.yields).some((v) => v != null));
  const yields = yieldGrid(nation, st.yields, st.ranks, count);
  const stats = amenities(st, n) + gdpRow(st);
  const jobs = industries(st, nation, 8);
  showPanel({
    kind: "state",
    stripe: css(w.stateColor[idx] || [190, 190, 190]),
    title: name,
    sub: `${esc(abbr)}${geo.fips ? ` · ${esc(t("panel.teryt", { code: geo.fips }))}` : ""}`,
    headExtra: hasEcon ? popLine(st, growthSpan(st, n)) : "",
    sections: [
      yields && { title: esc(t("panel.yieldsRank")), html: `<div class="yield-grid">${yields}</div>` },
      stats && { title: esc(t("panel.wellbeing")), html: stats },
      jobs && { title: esc(t("panel.jobsTop")), html: jobs },
      { title: esc(t("panel.biggestCities")), html: cityList || `<p class="muted">${esc(t("panel.noCities"))}</p>` },
      !hasEcon && { title: esc(t("panel.data")), html: `<p class="muted">${esc(t("panel.noVoivodeshipStats"))}</p>` },
    ],
    foot: `${esc(t("panel.source", { source: nation.vintage || "" }))}${nation.gdp_vintage && st.gdp != null ? ` ${esc(t("panel.sourceGdp", { source: nation.gdp_vintage }))}` : ""}${
      yields ? ` ${esc(t("panel.ranksNote", { n: count }))}` : ""}`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-city]").forEach((b) => {
        b.onclick = () => {
          const c = ctx.cities.find((x) => x.id === b.dataset.city);
          if (c) ctx.onCity(c);
        };
      });
    },
  });
}
