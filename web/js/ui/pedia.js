import { resolveTables } from "../terrain.js";
import { esc, int, dec, compact, money, pct } from "../format.js";
import { t, lang, plural, registerDict } from "../i18n.js";
import PL from "../i18n/pedia-pl.js";
import EN from "../i18n/pedia-en.js";
import SHARE_PL from "../i18n/share-pl.js";
import SHARE_EN from "../i18n/share-en.js";
import { tOr, dataText, isPln, signedPct, zl, yieldName, yieldDesc, yieldUnit, industryName } from "./tx.js";
import { sourceHref, sourceLink, findSource, tSource } from "./sourceLink.js";
import { parseHex, luminance, rampHexStops } from "../color.js";
import { lensRamp } from "../palette.js";
import { icon, glyph } from "./icon.js";
import { emitAction } from "../app/actions.js";
import { STORY_URL } from "../brand.js";
import { RANK_INDICATORS, RANK_MAX_PLACE, RANK_LINES } from "../app/share.js";

registerDict("pl", PL);
registerDict("en", EN);

export const PAGE_IDS = ["map", "division", "Yields", "lenses", "terrain", "resources", "Sources", "accuracy", "privacy"];
const RANK_RULE_KEY = "card.rankRule";
registerDict("pl", SHARE_PL);
registerDict("en", SHARE_EN);
const rankRule = (n) => (RANK_RULE_KEY in (lang() === "pl" ? SHARE_PL : SHARE_EN) ? t(RANK_RULE_KEY, { n, k: RANK_INDICATORS.length, m: RANK_MAX_PLACE, l: RANK_LINES }) : "");
const isHttps = (u) => typeof u === "string" && u.startsWith("https://");
const ALIAS = { "About this map": "map", States: "division", Lenses: "lenses", Terrain: "terrain", Resources: "resources" };
export const resolvePage = (name) => (PAGE_IDS.includes(name) ? name : ALIAS[name] || "map");
export const almanacPage = (name) => PAGE_IDS.find((id) => id.toLowerCase() === String(name ?? "").toLowerCase()) || null;

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" };
const PAGE_ICON = { map: ["pedia", "📖"], division: ["layers", "▤"], Yields: ["y-production", "⚙️"], lenses: ["layers", "▤"], terrain: ["terrain", "🗺️"], resources: ["resources", "⛏️"], Sources: ["pedia", "📖"], accuracy: ["pedia", "📖"], privacy: ["help", "🔒"] };
const CATEGORY = ["energy", "mineral", "agri"];
const inkOn = (hex) => {
  try { return /^#[0-9a-f]{6}$/i.test(hex || "") && luminance(parseHex(hex)) > 0.4 ? "#1c1710" : "#f8f0d8"; } catch { return "#f8f0d8"; }
};

const nf = (x) => dec(x, Number.isInteger(x) ? 0 : 1);
const hasOwn = (key) => key in (lang() === "pl" ? PL : EN);
const plural3 = (key, n) => plural(n, t(key).split("|"));
const p = (key, vars, cls = "") => `<p${cls ? ` class="${cls}"` : ""}>${esc(t(key, vars))}</p>`;
const h4 = (key, vars) => `<h4>${esc(t(key, vars))}</h4>`;
const noData = () => `<span class="muted">${esc(t("pedia.noData"))}</span>`;
const NUM_TH = /\.(nation|count|pop|powiats|members|hexes|hexesAll|share|tons|passengers|cargo|sites|total|ours|expected|tolerance|gus|diff)$/;
const thCell = (k) => `<th${NUM_TH.test(k) ? ' class="num"' : ""}>${esc(t(k))}</th>`;
const th = (...keys) => `<tr>${keys.map(thCell).join("")}</tr>`;
const num = (v, f = int) => (v == null ? noData() : esc(f(v)));
const count = (arr, pick, keep = () => true) => {
  const m = new Map();
  arr.forEach((x, i) => { if (keep(i)) m.set(pick(x, i), (m.get(pick(x, i)) || 0) + 1); });
  return m;
};

function fmtDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
  if (!m) return "";
  if (lang() === "pl") return `${m[3]}.${m[2]}.${m[1]}`;
  return new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}

export function buildPages(data) {
  const srcName = (id) => { const s = data.sources?.find((x) => x.id === id); return (s && dataText(s, "title")) || id || ""; };
  const srcLink = (id) => sourceLink(findSource(data.sources, id), srcName(id));
  const h2 = (id, key) => `<h2>${icon(PAGE_ICON[id][0], PAGE_ICON[id][1], { size: 24 })}<span>${esc(t(key))}</span></h2>`;

  const map = () => {
    const w = data.world, g = w.grid, pr = w.projection || {};
    const land = w.owner.filter((o) => o >= 0).length;
    const foreign = w.owner.reduce((n, o, i) => n + (o < 0 && w.water?.[i] === 0 ? 1 : 0), 0);
    const spits = w.spits?.length || 0;
    const story = STORY_URL[lang()] || STORY_URL.en;
    return `
      ${h2("map", "pedia.map.title")}
      ${p("pedia.map.lead")}
      ${story ? `<p>${sourceLink({ homepage: story }, t("pedia.map.story"))}</p>` : ""}
      ${h4("pedia.map.grid.h")}
      ${p("pedia.map.grid.p", {
        lat1: nf(pr.lat1), lat2: nf(pr.lat2), lat0: nf(pr.lat0), lon0: nf(pr.lon0), cols: g.cols, rows: g.rows,
        radius: nf(g.radius), across: dec(g.radius * Math.sqrt(3), 1), area: int(1.5 * Math.sqrt(3) * g.radius ** 2), total: int(g.cols * g.rows), land: int(land),
      })}
      ${h4("pedia.map.owner.h")}
      ${p("pedia.map.owner.p")}
      ${spits ? h4("pedia.map.spits.h") + p("pedia.map.spits.p", { n: int(spits), hexes: plural3("pedia.map.spits.forms", spits) }) : ""}
      ${foreign ? h4("pedia.map.context.h") + p("pedia.map.context.p", { foreign: int(foreign) }) : ""}
      ${h4("pedia.map.controls.h")}
      ${p("pedia.map.controls.p1")}
      ${p("pedia.map.controls.p2")}
      ${h4("pedia.map.legal.h")}
      <p class="muted">${esc(t("legal.footer"))}</p>`;
  };

  const division = () => {
    const w = data.world, cities = data.cities, metros = data.metros?.metros;
    const gminas = w.counties || [];
    const types = count(gminas, (c) => c.type);
    const powiats = new Set(gminas.map((c) => c.powiat)).size;
    const cityRows = cities?.filter((c) => c.tier === "city") || [];
    const towns = cities?.filter((c) => c.tier === "town").length || 0;
    const rights = cityRows.filter((c) => c.powiat_rights).length;
    const row = (name, n, what) => `<tr><td class="nm"><b>${esc(name)}</b></td><td class="num">${esc(int(n))}</td><td>${esc(what)}</td></tr>`;
    const flagged = metros?.filter((m) => m.flag).length || 0;
    const members = metros?.reduce((n, m) => n + m.members.length, 0) || 0;
    const metroPop = metros?.reduce((n, m) => n + m.population, 0) || 0;
    const top = [...(metros || [])].sort((a, b) => b.population - a.population).slice(0, 8);
    const states = data.states?.length && cityRows.length ? data.states : null;
    return `
      ${h2("division", "pedia.division.title")}
      ${p("pedia.division.lead", { pop: int(data.nation.nation.population), date: fmtDate(data.nation.population_date) })}
      <table>${th("pedia.division.th.level", "pedia.division.th.count", "pedia.division.th.what")}
        ${row(t("pedia.division.voiv"), w.states.length, t("pedia.division.voiv.what"))}
        ${row(t("pedia.division.powiat"), powiats, cityRows.length ? t("pedia.division.powiat.what", { rights: int(rights), land: int(cityRows.length - rights) }) : "")}
        ${row(t("pedia.division.gmina"), gminas.length, t("pedia.division.gmina.what", { urban: int(types.get("urban") || 0), mixed: int(types.get("urban_rural") || 0), rural: int(types.get("rural") || 0) }))}
        ${cities ? row(t("pedia.division.town"), cities.length, t("pedia.division.town.what", { cities: int(cityRows.length), towns: int(towns) })) : ""}
        ${metros ? row(t("pedia.division.metro"), metros.length, t("pedia.division.metro.what", { members: int(members), pop: int(metroPop) })) : ""}
      </table>
      ${flagged ? p("pedia.division.metroFlag", { n: int(flagged), metros: plural3("pedia.division.metroFlag.forms", flagged) }, "muted") : ""}
      ${h4("pedia.division.which.h")}
      ${p("pedia.division.which.p")}
      ${h4("pedia.division.shared.h")}
      ${p("pedia.division.shared.p")}
      ${rankRule(cityRows.length) ? `${h4("pedia.division.rank.h")}<p>${esc(rankRule(cityRows.length))}</p>` : ""}
      ${states ? `${h4("pedia.division.states.h")}<table>${th("pedia.division.th.name", "pedia.division.th.pop", "pedia.division.th.powiats")}
        ${states.map((s) => `<tr><td class="nm"><b>${esc(s.name)}</b></td><td class="num">${esc(int(s.population))}</td><td class="num">${esc(int(cityRows.filter((c) => c.states?.includes(s.abbr)).length))}</td></tr>`).join("")}</table>` : ""}
      ${top.length ? `${h4("pedia.division.metros.h")}<table>${th("pedia.division.th.metro", "pedia.division.th.pop", "pedia.division.th.members")}
        ${top.map((m) => `<tr><td class="nm"><b>${esc(m.name)}</b></td><td class="num">${esc(int(m.population))}</td><td class="num">${esc(int(m.members.length))}</td></tr>`).join("")}</table>` : ""}`;
  };

  const yields = () => {
    const n = data.nation, nat = n.nation;
    const empties = n.yields.filter((y) => nat.yields?.[y.key] == null);
    const withheld = data.cities?.filter((c) => c.tier === "city" && c.production_lower_bound === true).length || 0;
    const unitName = (y) => (isPln(y.unit) ? t("pedia.yields.unit.pln") : y.unit === "workers" ? t("pedia.yields.unit.workers") : yieldUnit(y));
    const report = (y) => ((y.key === "gold" ? nat.gdp ?? nat.yields?.gold : nat.yields?.[y.key]) == null ? ""
      : `<br><button type="button" class="chip" data-report-key="${esc(y.key)}" aria-label="${esc(t("pedia.yields.reportFor", { name: yieldName(y) }))}">${esc(t("pedia.yields.report"))}</button>`);
    const growth = nat.growth_years?.length === 2 && nat.growth != null
      ? `<tr><td>${esc(t("pedia.yields.country.growth", { from: nat.growth_years[0], to: nat.growth_years[1] }))}</td><td class="num">${esc(signedPct(nat.growth))}</td></tr>` : "";
    return `
      ${h2("Yields", "pedia.yields.title")}
      ${p("pedia.yields.lead")}
      <table>${th("pedia.yields.th.yield", "pedia.yields.th.unit", "pedia.yields.th.nation")}
        ${n.yields.map((y) => `<tr><td><span style="color:${esc(y.color)}">${glyph(y, 22)}</span> <b>${esc(yieldName(y))}</b><br>
          <span class="muted">${esc(yieldDesc(y))}</span>${report(y)}</td><td>${esc(unitName(y))}</td>
          <td class="num" style="white-space:nowrap">${nat.yields?.[y.key] == null ? noData() : esc(isPln(y.unit) ? money(nat.yields[y.key]) : compact(nat.yields[y.key]))}</td></tr>`).join("")}</table>
      ${h4("pedia.yields.empty.h")}
      ${p("pedia.yields.empty.p")}
      ${empties.map((y) => p("pedia.yields.empty.generic", { name: yieldName(y) }, "muted")).join("")}
      ${withheld ? p("pedia.yields.bound", { n: int(withheld), k: withheld }, "muted") : ""}
      ${h4("pedia.yields.gdp.h")}
      ${p("pedia.yields.gdp.p", { year: String(nat.gdp_year || n.year || "") })}
      ${h4("pedia.yields.country.h")}
      <table>
        <tr><td>${esc(t("pedia.yields.country.pop"))}</td><td class="num">${num(nat.population)}</td></tr>
        <tr><td>${esc(t("pedia.yields.country.employed"))}</td><td class="num">${num(nat.employed)}</td></tr>
        <tr><td>${esc(t("pedia.yields.country.wage"))}</td><td class="num">${nat.median_income == null ? noData() : esc(t("pedia.yields.country.wageUnit", { value: zl(nat.median_income) }))}</td></tr>
        <tr><td>${esc(t("pedia.yields.country.gdp", { year: String(nat.gdp_year || "") }))}</td><td class="num">${num(nat.gdp, money)}</td></tr>
        ${growth}
      </table>
      ${h4("pedia.yields.jobs.h")}
      <table>${th("pedia.yields.jobs.th.section", "pedia.yields.jobs.th.name", "pedia.yields.jobs.th.count")}
        ${Object.keys(n.industries || {}).map((k) => `<tr><td class="nm"><b>${esc(k)}</b></td><td>${esc(industryName(n, k))}</td><td class="num">${num(nat.jobs?.[k])}</td></tr>`).join("")}</table>`;
  };

  const lenses = () => {
    const L = data.lenses;
    const groups = L.groups?.length ? L.groups : [{ id: null, name: "" }];
    return `
      ${h2("lenses", "pedia.lenses.title")}
      ${p("pedia.lenses.lead")}
      ${groups.map((g) => {
        const ls = L.lenses.filter((l) => !g.id || l.group === g.id);
        if (!ls.length) return "";
        return `${g.id ? `<h3 class="grp">${icon(`g-${g.id}`, "", { size: 16 })} ${esc(dataText(g, "name", `lens.group.${g.id}`))}</h3>` : ""}${ls.map((l) => `
          <div class="lens-entry"><div class="le-ic">${glyph(l, 26)}</div><div>
          <h4>${esc(dataText(l, "name", `lens.${l.id}`))}</h4>
          <p>${esc(dataText(l, "description", `lens.${l.id}.desc`))}<br>
          <i class="le-ramp" style="background:linear-gradient(90deg, ${((l.format === "category" ? lensRamp(l) : rampHexStops(lensRamp(l))) || []).map(esc).join(",")})"></i>
          <span class="muted">${esc(dataText(l, "unit", `lens.${l.id}.unit`))}${
            l.higher_is === "good" ? " · " + esc(t("lens.higherBetter")) : l.higher_is === "bad" ? " · " + esc(t("lens.higherWorse")) : ""}<br>
          ${esc(t("pedia.lenses.level"))}: ${esc(tOr(`lens.level.${l.level}`, l.level || "–"))} · ${esc(t("pedia.lenses.year"))}: ${esc(String(l.year ?? "–"))} ·
          ${esc(t("pedia.lenses.source"))}: ${srcLink(l.source)}</span></p></div></div>`).join("")}`;
      }).join("")}
      ${L.deferred?.length ? `${h4("pedia.lenses.deferred.h")}${p("pedia.lenses.deferred.p")}
        <ul>${L.deferred.map((d) => `<li>${esc(hasOwn(`pedia.deferred.${d.id}`) ? t(`pedia.deferred.${d.id}`) : d.id)}</li>`).join("")}</ul>` : ""}`;
  };

  const terrain = () => {
    const w = data.world, tb = resolveTables(w.tables);
    const inPl = (i) => w.owner[i] >= 0;
    const landN = w.owner.filter((o) => o >= 0).length;
    const cover = w.cover ? count(w.cover, (c) => c, inPl) : new Map();
    const relief = w.relief ? count(w.relief, (c) => c, inPl) : new Map();
    const water = w.water ? count(w.water, (c) => c) : new Map();
    const sw = (x) => (x.color ? `<span class="swatch" style="background:${esc(x.color)}"></span>` : "");
    const ri = w.relief_image;
    return `
      ${h2("terrain", "pedia.terrain.title")}
      ${p("pedia.terrain.lead")}
      <h4>${icon("l-forest", "🌲", { size: 16 })} ${esc(t("pedia.terrain.cover.h"))}</h4>
      ${p("pedia.terrain.cover.p")}
      <table>${th("pedia.terrain.th.class", "pedia.terrain.th.hexes", "pedia.terrain.th.share", "pedia.terrain.th.clc")}
        ${tb.cover.filter((x) => x.id > 0).map((x) => `<tr><td class="nm">${sw(x)}${COVER_ICON[x.key] ? icon(COVER_ICON[x.key], "", { size: 15 }) + " " : ""}<b>${esc(dataText(x, "name", `terrain.cover.${x.key}`))}</b></td>
          <td class="num">${esc(int(cover.get(x.id) || 0))}</td><td class="num">${esc(pct((cover.get(x.id) || 0) / (landN || 1)))}</td>
          <td class="muted">${esc((x.clc || []).join(", "))}</td></tr>`).join("")}</table>
      ${h4("pedia.terrain.relief.h")}
      ${ri ? p("pedia.terrain.relief.p", { azimuth: String(ri.azimuth), altitude: String(ri.altitude), z: String(ri.z_factor), width: String(ri.width), height: String(ri.height), km: dec(ri.km_per_px, 1) }) : ""}
      <table>${th("pedia.terrain.th.class", "pedia.terrain.th.hexes", "pedia.terrain.th.what")}
        ${tb.relief.map((x) => `<tr><td class="nm"><b>${esc(dataText(x, "name", `terrain.relief.${x.id}`))}</b></td><td class="num">${esc(int(relief.get(x.id) || 0))}</td><td>${esc(t(`pedia.terrain.relief.${x.id}`))}</td></tr>`).join("")}</table>
      <p class="muted">${esc(t("pedia.terrain.relief.cap"))}</p>
      <h4>${icon("r-hydro", "💧", { size: 16 })} ${esc(t("pedia.terrain.water.h"))}</h4>
      ${p("pedia.terrain.water.p", { rivers: int(w.rivers?.length || 0), lakes: int(w.lakes?.length || 0) })}
      <table>${th("pedia.terrain.th.class", "pedia.terrain.th.hexesAll", "pedia.terrain.th.what")}
        ${tb.water.filter((x) => x.id > 0).map((x) => `<tr><td class="nm">${sw(x)}<b>${esc(dataText(x, "name", `terrain.water.${x.id}`))}</b></td><td class="num">${esc(int(water.get(x.id) || 0))}</td><td>${esc(t(`pedia.terrain.water.${x.id}`))}</td></tr>`).join("")}</table>
      <p class="muted">${esc(t("pedia.terrain.water.cap"))}</p>`;
  };

  const infra = () => {
    const f = data.infrastructure;
    if (!f) return p("pedia.infra.none", null, "muted");
    const cls = (arr, ids) => Object.fromEntries(ids.map((id, i) => [id, int(arr.filter((x) => x[2] === i).length)]));
    const road = cls(f.roads || [], (f.road_classes || []).map((c) => c.id));
    const rail = cls(f.rail || [], (f.rail_tiers || []).map((c) => c.id));
    const ports = [...(f.ports || [])].sort((a, b) => b.tons - a.tons);
    const airports = [...(f.airports || [])].sort((a, b) => b.passengers - a.passengers);
    return `
      ${h4("pedia.infra.h")}
      ${p("pedia.infra.roads", { motorway: road.motorway ?? "–", expressway: road.expressway ?? "–", national: road.national ?? "–" })}
      ${p("pedia.infra.rail", { main: rail.main ?? "–", secondary: rail.secondary ?? "–" })}
      ${ports.length ? `<h4>${esc(t("pedia.infra.ports.h"))}</h4>${p("pedia.infra.ports.p", { year: String(ports[0].year) })}
        <table>${th("pedia.infra.th.name", "pedia.infra.th.tons")}${ports.map((x) => `<tr><td class="nm"><b>${esc(x.name)}</b></td><td class="num">${esc(compact(x.tons))} ${esc(t("pedia.infra.unit.t"))}</td></tr>`).join("")}</table>` : ""}
      ${airports.length ? `<h4>${esc(t("pedia.infra.airports.h"))}</h4>${p("pedia.infra.airports.p", { year: String(airports[0].year) })}
        <table>${th("pedia.infra.th.name", "pedia.infra.th.hub", "pedia.infra.th.passengers", "pedia.infra.th.cargo")}${airports.map((x) => `<tr><td class="nm"><b>${esc(x.name)}</b></td>
          <td>${esc(x.hub)}${hasOwn(`pedia.infra.hub.${x.hub}`) ? ` <span class="muted">${esc(t(`pedia.infra.hub.${x.hub}`))}</span>` : ""}</td>
          <td class="num">${esc(compact(x.passengers))}</td><td class="num">${x.cargo_t == null ? noData() : esc(compact(x.cargo_t) + " " + t("pedia.infra.unit.t"))}</td></tr>`).join("")}</table>` : ""}`;
  };

  const resources = () => {
    const r = data.resources;
    if (!r?.types?.length) return `${h2("resources", "pedia.resources.title")}${p("pedia.resources.none", null, "muted")}${infra()}`;
    const sites = count(r.items || [], (it) => it.type);
    const cats = [...new Set(r.types.map((x) => x.category || "other"))].sort((a, b) => (CATEGORY.indexOf(a) + 9) % 9 - (CATEGORY.indexOf(b) + 9) % 9);
    return `
      ${h2("resources", "pedia.resources.title")}
      ${p("pedia.resources.lead")}
      ${cats.map((c) => `<h4>${esc(hasOwn(`pedia.cat.${c}`) ? t(`pedia.cat.${c}`) : c)}</h4><table class="res-table">
        <tr><th></th>${["type", "what", "sites", "total"].map((k) => thCell(`pedia.resources.th.${k}`)).join("")}</tr>
        ${r.types.filter((x) => (x.category || "other") === c).map((x) => {
          const tot = r.summary?.national?.[x.id];
          return `<tr>
          <td class="ic"><span class="res-ic" style="background:${esc(x.color || "#24384f")};color:${inkOn(x.color)}">${glyph(x, 20)}</span></td>
          <td class="nm"><b>${esc(dataText(x, "name", `res.${x.id}`))}</b></td>
          <td>${esc(dataText(x, "description", `pedia.res.${x.id}`))}<br>
            <span class="muted">${tSource(t, "pedia.resources.source", "source", srcName(x.source), findSource(data.sources, x.source))} · ${esc(t("pedia.resources.value", { unit: dataText(x, "unit") }))}</span></td>
          <td class="num">${esc(int(sites.get(x.id) || 0))}</td>
          <td class="num" style="white-space:nowrap">${tot?.value == null ? "–" : esc(int(tot.value) + " " + (dataText(tot, "unit") || dataText(x, "unit")))}</td></tr>`;
        }).join("")}</table>`).join("")}
      ${p("pedia.resources.note", null, "muted")}
      ${infra()}`;
  };

  const sources = () => {
    const list = data.sources || [];
    if (!list.length) return `${h2("Sources", "pedia.sources.title")}${p("pedia.sources.none", null, "muted")}`;
    const english = lang() === "pl" && list.some((s) => s.description && !/[ąćęłńóśźż]/i.test(s.description));
    return `
      ${h2("Sources", "pedia.sources.title")}
      ${p("pedia.sources.lead")}
      ${english ? p("pedia.sources.original", null, "muted") : ""}
      ${list.map((s) => {
        const files = s.files || [];
        const bytes = files.reduce((n, f) => n + (f.bytes || 0), 0);
        const nFiles = files.reduce((n, f) => n + (f.count || 1), 0);
        const nApi = files.reduce((n, f) => n + (f.count || 0), 0);
        const day = (d) => String(d || "").slice(0, 10);
        const when = (f) => (f.retrieved_to && day(f.retrieved_to) !== day(f.retrieved) ? `${day(f.retrieved)} – ${day(f.retrieved_to)}` : day(f.retrieved));
        const filesRule = files.some((f) => f.count) ? dataText(s, "files_rule") : "";
        return `
        <h4>${esc(s.title)}</h4>
        <p>${esc(s.description || "")}<br>
        <span class="muted">${esc(t("pedia.sources.publisher"))}: ${esc(s.publisher || "–")} · ${esc(t("pedia.sources.license"))}: ${esc(s.license || "–")}${
          s.vintage ? ` · ${esc(t("pedia.sources.vintage"))}: ${esc(s.vintage)}` : ""}${
          sourceHref(s) ? ` · ${sourceLink(s, t("pedia.sources.homepage"))}` : ""}</span></p>
        ${s.attribution ? `<p class="muted"><b>${esc(t("pedia.sources.attribution"))}:</b> ${esc(s.attribution)}</p>` : ""}
        ${files.length ? `<details><summary class="muted">${esc((nApi ? t("pedia.sources.items", { n: nFiles, nf: int(nFiles), api: nApi, af: int(nApi), size: dec(bytes / 1e6, 1) + " MB" }) : t("pedia.sources.files", { n: int(nFiles), files: plural3("pedia.sources.files.forms", nFiles), size: dec(bytes / 1e6, 1) + " MB" })))}</summary>
          ${filesRule ? `<p class="muted">${esc(filesRule)}</p>` : ""}<table>${th("pedia.sources.th.file", "pedia.sources.th.retrieved")}${files.map((f) => `<tr><td><code>${esc(f.url || f.file)}</code>${f.count ? ` <span class="muted">×${esc(int(f.count))} ${esc(t("pedia.sources.api", { n: f.count }))}</span>` : ""}</td><td class="muted" style="white-space:nowrap">${esc(when(f))}<br>${esc(dec((f.bytes || 0) / 1e6, 1))} MB</td></tr>`).join("")}</table></details>` : ""}`;
      }).join("")}`;
  };

  const RESULT = ["pass", "pass_with_exceptions", "warn", "fail"];
  const ACC_SUMS = ["max_km", "threshold_km", "unmatched", "farther", "in_own_powiat"];
  const accuracy = () => {
    const a = data.accuracy;
    if (!a?.tests?.length) return `${h2("accuracy", "pedia.accuracy.title")}${p("pedia.accuracy.none", null, "muted")}`;
    const ok = (r) => `<b class="acc-r acc-${esc(r)}">· ${esc(RESULT.includes(r) ? t(`pedia.accuracy.result.${r}`) : r)}</b>`;
    const lineOf = (k, v) => `<tr><td>${esc(t(`pedia.accuracy.val.${k}`))}</td><td class="num">${esc(typeof v === "number" ? nf(v) : String(v))}</td></tr>`;
    const extra = (x) => {
      const v = x.values || {};
      if (x.id === "control_sums" && v.sums?.length) {
        return `<table>${th("pedia.accuracy.th.sum", "pedia.accuracy.th.ours", "pedia.accuracy.th.expected", "pedia.accuracy.th.tolerance")}${v.sums.map((s) => `<tr>
          <td>${esc(dataText(s, "name"))}<br><span class="muted">${esc(s.source)}</span></td><td class="num">${esc(int(s.ours))}</td><td class="num">${esc(int(s.expected))}</td><td class="num">${esc(nf(s.tolerance))}</td></tr>`).join("")}</table>`;
      }
      if (x.id === "forest_share" && v.voivodeships?.length) {
        return `${p("pedia.accuracy.forest.lead", { tol: nf(v.tolerance_pp), ours: nf(v.country), gus: nf(v.country_gus) })}
          <table>${th("pedia.accuracy.th.voiv", "pedia.accuracy.th.ours", "pedia.accuracy.th.gus", "pedia.accuracy.th.diff")}${v.voivodeships.map((s) => `<tr><td class="nm"><b>${esc(s.abbr)}</b></td>
          <td class="num">${esc(nf(s.ours_pct))}%</td><td class="num">${esc(nf(s.gus_pct))}%</td><td class="num">${esc(nf(s.diff_pp))}</td></tr>`).join("")}</table>
          <p class="muted">${esc(dataText(v, "definition_note"))}</p>`;
      }
      if (x.id === "named_places" && v.places?.length) {
        const good = v.places.filter((q) => q.ok).length;
        return `<details><summary class="muted">${esc(t("pedia.accuracy.places", { ok: int(good), n: int(v.places.length) }))}</summary>
          <table>${v.places.map((q) => `<tr><td>${esc(q.ok ? "✓" : "✗")}</td><td>${esc(dataText(q, "name"))}</td></tr>`).join("")}</table></details>`;
      }
      if (x.id === "estimated_gdp") return `<table>${lineOf("estimated", v.estimated)}${lineOf("exact", v.exact)}</table>${v.exact_names?.length ? `<p class="muted">${esc(v.exact_names.join(", "))}</p>` : ""}<p class="muted">${esc(dataText(v, "rule"))}</p>`;
      if (x.id === "independent_review") {
        const keys = ["checked", "ok", "wrong", "wrong_fixed", "unverifiable", "unverifiable_fixed"].filter((k) => v[k] != null);
        return `<table>${keys.map((k) => lineOf(k, v[k])).join("")}</table>${v.date ? `<p class="muted">${esc(fmtDate(v.date))}</p>` : ""}`;
      }
      const rows = ACC_SUMS.filter((k) => v[k] != null).map((k) => lineOf(k, v[k]));
      if (x.id === "complete_units") rows.push(...["voivodeships", "powiats", "gminas"].map((k) => lineOf(k, v[k])));
      if (x.id === "withheld_production" && v.count != null) rows.push(lineOf("count", v.count));
      return rows.length ? `<table>${rows.join("")}</table>` : "";
    };
    const excs = (x) => (x.exceptions?.length
      ? `<details><summary class="muted">${esc(t("pedia.accuracy.exceptions", { n: int(x.exceptions.length), forms: plural3("pedia.accuracy.exceptions.forms", x.exceptions.length) }))}</summary>
        <table>${x.exceptions.map((e) => `<tr><td class="nm">${esc(dataText(e, "item"))}</td><td>${esc(dataText(e, "reason"))}${e.value != null ? ` <span class="muted">(${esc(nf(e.value))})</span>` : ""}</td></tr>`).join("")}</table></details>`
      : `<p class="muted">${esc(t("pedia.accuracy.noExceptions"))}</p>`);
    return `
      ${h2("accuracy", "pedia.accuracy.title")}
      ${p("pedia.accuracy.lead", { n: int(a.tests.length) })}
      <p class="muted">${esc(t("pedia.accuracy.version", { version: String(a.version) }))}</p>
      ${a.tests.map((x, i) => `<div class="acc-test" data-test="${esc(x.id)}">
        <h4>${esc(`${i + 1}. ${dataText(x, "name")}`)} ${ok(x.result)}</h4>
        <p>${esc(dataText(x, "description"))}</p>
        <p class="muted">${esc(t("pedia.accuracy.threshold"))}: ${esc(dataText(x, "threshold"))}${x.checked != null ? ` · ${esc(t("pedia.accuracy.checked", { n: int(x.checked) }))}` : ` · ${esc(t("pedia.accuracy.notChecked"))}`}</p>
        ${extra(x)}${excs(x)}</div>`).join("")}
      ${h4("pedia.accuracy.report.h")}
      <p>${esc(t("pedia.accuracy.report.p"))} ${isHttps(a.issues_url) ? `<a href="${esc(a.issues_url)}" target="_blank" rel="noopener">${esc(a.issues_url)}</a>` : ""}</p>`;
  };

  const privacy = () => {
    if (data.site === undefined) return h2("privacy", "pedia.privacy.title");
    const own = data.site?.privacy;
    const body = own && Array.isArray(own.sections)
      ? `<p>${esc(dataText(own, "lead"))}</p>${own.sections.map((x) => `<h4>${esc(dataText(x, "title"))}</h4><p>${esc(dataText(x, "text"))}</p>`).join("")}`
      : `${p("pedia.privacy.off.lead")}${h4("pedia.privacy.local.h")}${p("pedia.privacy.local.p")}`;
    return `
      ${h2("privacy", "pedia.privacy.title")}
      ${body}`;
  };

  return { map, division, Yields: yields, lenses, terrain, resources, Sources: sources, accuracy, privacy };
}

export function initPedia(data) {
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  const pages = buildPages(data);
  let restoreFocus = null;
  let current = "map";

  let extras = null;
  const loadExtras = () => (extras ??= Promise.all(["cities", "metros", "infrastructure", "accuracy", "site"].map((name) =>
    fetch(`data/${name}.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((v) => { if (!data[name]) data[name] = v || (name === "site" ? null : data[name]); }))));

  const render = (name, top) => {
    body.innerHTML = pages[name]();
    if (top) body.scrollTop = 0;
  };
  const show = (name) => {
    current = resolvePage(name);
    emitAction("almanac", { page: current });
    render(current, true);
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === current;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
    const first = !extras;
    loadExtras().then(() => { if (first && !modal.hidden) render(current, false); });
  };
  nav.innerHTML = `<div class="hd">${esc(t("topbar.almanac"))}</div>` + PAGE_IDS.map((id) => `<button data-page="${esc(id)}">${esc(t(`pedia.nav.${id}`))}</button>`).join("");
  nav.onclick = (e) => {
    const b = e.target.closest("button[data-page]");
    if (b) show(b.dataset.page);
  };
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    restoreFocus = null;
  };
  modal.onclick = (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) return close();
    const r = e.target.closest("[data-report-key]");
    if (r && typeof data.onReport === "function") { close(); data.onReport(r.dataset.reportKey); }
  };
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href], summary, [tabindex]:not([tabindex='-1'])")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open(page = "map") {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    get isOpen() {
      return !modal.hidden;
    },
  };
}
