import { esc, compact, dec, int } from "../../format.js";
import { t } from "../../i18n.js";
import { dataText, tOr } from "../../ui/tx.js";
import { lt } from "./texts.js";
import { isMemorial } from "./data.js";

const muted = (s) => `<span class="muted">${s}</span>`;
const num = (n) => (n == null || !Number.isFinite(n) ? "–" : compact(n));
const woj = (m, abbr) => (abbr ? m.w.raw.states.find((s) => s.abbr === abbr)?.name || abbr : "");

export const tips = {
  port(p, m) {
    const lines = [
      `<b>${esc(p.name)}</b> ${muted(esc([tOr(`tip.port.${p.type}`, t("tip.port.port")), woj(m, p.state)].filter(Boolean).join(", ")))}`,
    ];
    if (p.rank != null || p.tons != null) {
      lines.push(`${p.rank != null ? `#${esc(p.rank)} ${esc(t("tip.byTonnage"))}` : ""}${p.rank != null && p.tons != null ? " · " : ""}${
        p.tons != null ? `<b>${num(p.tons)}</b> ${esc(t("unit.tonnes"))}${p.year ? ` (${esc(p.year)})` : ""}` : ""}`);
    }
    lines.push(muted(esc(t("tip.port.note"))));
    return lines.join("<br>");
  },
  airport(a, m) {
    const place = [a.city, woj(m, a.state)].filter(Boolean).join(", ");
    const lines = [`<b>${esc(a.id)} · ${esc(a.name)}</b> ${place ? muted(esc(place)) : ""}`];
    if (a.hub) {
      const inf = m.data.infrastructure;
      lines.push(esc(dataText({ n: inf?.hubs?.[a.hub] ?? a.hub, n_pl: inf?.hubs_pl?.[a.hub] }, "n", `tip.hub.${a.hub}`)));
    }
    if (a.passengers != null) lines.push(`<b>${num(a.passengers)}</b> ${esc(t("tip.passengers"))}${a.year ? ` (${esc(a.year)})` : ""}`);
    if (a.cargo_t != null) lines.push(`${esc(t("tip.cargo"))}: ${num(a.cargo_t)} ${esc(t("unit.tonnes"))}`);
    lines.push(muted(esc(t("tip.airport.note"))));
    return lines.join("<br>");
  },
  fort(f, m) {
    const mil = m.data.military || {};
    const kind = mil.kinds?.find((k) => k.id === f.kind);
    const kindName = kind ? dataText(kind, "name") : "";
    const unit = f.unit_type ? lt(`lay.fort.unit.${f.unit_type}`) : "";
    const lines = [
      `<b>${esc(f.name || f.place || kindName)}</b> ${muted(esc(woj(m, f.state)))}`,
      [esc(kindName), unit && esc(unit)].filter(Boolean).join(" · "),
    ];
    if (f.place && f.place !== f.name) lines.push(esc(lt("lay.fort.place", { place: f.place })));
    const city = mil.cities?.[f.city];
    if (city?.tier && (f.kind === "garrison" || f.kind === "airfield")) {
      lines.push(`${esc(lt(`lay.encampment.${city.tier}`))}${city.veterans_per_1000 != null ? ` · ${esc(lt("lay.fort.veterans", { n: dec(city.veterans_per_1000, 2) }))}` : ""}`);
    }
    lines.push(muted(esc(f.place_approx ? lt("lay.fort.approx") : lt("lay.fort.town"))));
    return lines.join("<br>");
  },
  range(r, m) {
    const mil = m.data.military || {};
    const kind = mil.kinds?.find((k) => k.id === "range");
    const lines = [
      `<b>${esc(r.name || lt("lay.range.unnamed"))}</b> ${muted(esc(woj(m, r.state)))}`,
      [esc(kind ? dataText(kind, "name") : ""), r.area_km2 != null && esc(lt("lay.area", { n: int(r.area_km2) }))].filter(Boolean).join(" · "),
    ];
    if (r.name_assigned) lines.push(muted(esc(dataText(r, "name_note") || lt("lay.range.assigned"))));
    return lines.join("<br>");
  },
  wonder(x, m) {
    const d = m.data.wonders || {};
    const cat = d.categories?.find((c) => c.id === x.category);
    const rule = d.rules?.find((r) => r.id === x.rule);
    const mt = x.metrics || {};
    const lines = [`<b>${esc(x.name)}</b> ${muted(esc(woj(m, x.state)))}`];
    const label = isMemorial(x) ? lt("lay.wonder.memorial") : cat ? dataText(cat, "name") : "";
    lines.push([esc(label), x.rank != null && esc(lt("lay.wonder.rank", { n: x.rank }))].filter(Boolean).join(" · "));
    const note = dataText(x, "note");
    if (note) lines.push(muted(esc(note)));
    if (mt.visits != null && !isMemorial(x)) {
      const yr = mt.year ?? mt.visits_year;
      lines.push(`${esc(lt("lay.wonder.visits", { n: num(mt.visits), year: yr ?? "–" }))}${mt.visits_estimated ? ` · ${esc(lt("lay.wonder.estimated"))}` : ""}`);
    }
    if (mt.area_km2 != null) lines.push(esc(lt("lay.wonder.area", { n: dec(mt.area_km2, 1) })));
    if (mt.project_funds != null) lines.push(esc(lt("lay.wonder.funds", { n: dec(mt.project_funds / 1e6, 1) })));
    if (x.curated) lines.push(muted(esc(lt("lay.wonder.curated"))));
    const text = rule ? dataText(rule, "text") : "";
    if (text) lines.push(muted(esc(firstSentence(text))));
    return lines.join("<br>");
  },
};

const firstSentence = (s) => {
  const m = /^.{20,}?[.!?](?=\s|$)/.exec(s);
  return m ? m[0] : s;
};
