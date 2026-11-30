import { compact, dec, esc, int, money, pct } from "../format.js";
import { lang, plural, t } from "../i18n.js";
import { hasIcon } from "../icons.js";
import { icon, glyph } from "./icon.js";
import { afterLeave, growOnce } from "./motion.js";
import { DISTRICT_ICON, industryIconKey, isTown, powiatLabel } from "./infoPanel.js";
import { industryName, isPln, signedPct, tOr, voivodeshipName, yieldDesc, yieldName, zl } from "./tx.js";
import { lensName, lensUnit } from "./lenses.js";

export const METRO_MIN = 250000;
export const BIG_METRO_MIN = 500000;
const TOP = 8;
const LENS_FOR = { population: "density", gold: "income", food: "farmland", unemployment: "unemployment" };

const fin = Number.isFinite;
const ratio = (a, b) => (fin(a) && fin(b) && b > 0 ? a / b : null);
export { signedPct };

const SUFFIX = { pl: [[1e12, " bln"], [1e9, " mld"], [1e6, " mln"], [1e4, " tys."]], en: [[1e12, "tn"], [1e9, "bn"], [1e6, "m"], [1e4, "k"]] };
export function count3(n) {
  if (!fin(n)) return "–";
  const a = Math.abs(n);
  for (const [d, u] of SUFFIX[lang()]) {
    if (a < d) continue;
    const div = d === 1e4 ? 1e3 : d;
    return dec(n / div, a / div >= 100 ? 0 : a / div >= 10 ? 1 : 2) + u;
  }
  return int(n);
}

export function fmtStat(def, v) {
  if (!fin(v)) return "–";
  if (isPln(def.unit)) return money(v);
  if (def.unit === "rate") return pct(v);
  return compact(v);
}

export function statDefs(nation) {
  const n = nation?.nation || {};
  const yields = (nation?.yields || []).map((y) => ({
    key: y.key,
    label: yieldName(y),
    name: y.key === "gold" ? `${yieldName(y)} (${t("yield.gdp")})` : yieldName(y),
    color: y.color,
    yield: y,
    unit: y.unit,
    description: yieldDesc(y),
    source: y.key === "gold" ? nation.gdp_vintage || nation.vintage || "" : nation.vintage || "",
    value: y.key === "gold" ? n.gdp ?? n.yields?.gold ?? null : n.yields?.[y.key] ?? null,
  }));
  return [
    {
      key: "population", label: t("stat.population"), name: t("stat.population"), color: "#586B71", iconId: "pop", emoji: "👥", unit: "people",
      description: t("stat.population.desc"), source: nation?.vintage || "", value: n.population ?? null,
    },
    ...yields,
    {
      key: "unemployment", label: t("stat.unemployment"), name: t("stat.unemploymentRate"), color: "#586B71", iconId: "unemployment", emoji: "😐",
      unit: "rate", description: t("stat.unemployment.desc"), source: nation?.vintage || "", value: n.unemployment ?? null,
    },
  ];
}

const industryLabel = (nation, k) => {
  const full = industryName(nation, k);
  return { label: full.replace(/\s*\(.*\)\s*$/, ""), full };
};
const industryIcon = (k) => (hasIcon(`i-${industryIconKey(k)}`) ? `i-${industryIconKey(k)}` : null);

function areas(states, cities) {
  const st = (Array.isArray(states) ? states : [])
    .map((o, i) => (o ? { kind: "state", ref: i, name: o.name || o.abbr || "?", sub: o.abbr || "", o } : null))
    .filter(Boolean);
  const nameOf = new Map((Array.isArray(states) ? states : []).filter(Boolean).map((o) => [o.abbr, o.name]));
  const list = (Array.isArray(cities) ? cities : [])
    .filter((c) => c && !isTown(c))
    .map((c) => ({ kind: "city", ref: c.id, name: powiatLabel(c), sub: (c.states || []).map((a) => voivodeshipName(nameOf.get(a)) || a).join("–"), o: c }));
  return { st, cities: list };
}

function rank(list, valueOf, { asc = false, min = 0, fmt = count3, exact = int, subOf = null } = {}) {
  return list
    .filter((r) => !min || (r.o.population ?? 0) >= min)
    .map((r) => ({ r, v: valueOf(r.o) }))
    .filter((x) => fin(x.v))
    .sort((a, b) => (asc ? a.v - b.v : b.v - a.v))
    .slice(0, TOP)
    .map(({ r, v }, i) => ({ rank: i + 1, kind: r.kind, ref: r.ref, name: r.name, sub: subOf ? subOf(r.o) : r.sub, value: v, text: fmt(v), exact: exact ? exact(v) : "" }));
}

function sorted(list, valueOf, min = 0) {
  return list
    .filter((r) => !min || (r.o.population ?? 0) >= min)
    .map((r) => ({ r, v: valueOf(r.o) }))
    .filter((x) => fin(x.v))
    .sort((a, b) => b.v - a.v);
}

export function buildReport(key, { nation, states, cities, lenses } = {}) {
  const def = statDefs(nation).find((d) => d.key === key);
  if (!def) return null;
  const n = nation.nation || {};
  const { st, cities: cs } = areas(states, cities);
  const fmt = (v) => fmtStat(def, v);
  const rep = {
    key, def, total: def.value, totalText: fmt(def.value), context: [], definition: def.description, source: def.source,
    breakdown: null, boards: { note: "", modes: [] }, lens: null,
  };
  const lensId = LENS_FOR[key];
  const lens = lensId && Array.isArray(lenses) ? lenses.find((l) => l.id === lensId) : null;
  if (lens) rep.lens = { id: lens.id, name: lensName(lens), unit: lensUnit(lens) };

  if (key === "population") reportPopulation(rep, n, st, cs);
  else if (key === "unemployment") reportUnemployment(rep, n, st, cs);
  else if (isPln(def.unit)) reportGold(rep, nation, n, st, cs);
  else reportJobs(rep, def, nation, n, st, cs);
  return rep;
}

function reportPopulation(rep, n, st, cs) {
  const yrs = Array.isArray(n.growth_years) && n.growth_years.length === 2 ? n.growth_years : null;
  const since = yrs ? ` ${t("growth.since", { year: yrs[0] })}` : "";
  if (fin(n.growth)) rep.context.push(`${signedPct(n.growth)}${since} (GUS)`);
  const emp = ratio(n.employed, n.population);
  if (emp != null) rep.context.push(t("report.employed", { n: compact(n.employed), share: pct(emp) }));

  const g = (o) => o.growth;
  const row = (x) => ({
    label: x.r.name, sub: x.r.kind === "city" ? x.r.sub : "", value: x.v, text: signedPct(x.v), tone: x.v >= 0 ? "good" : "bad",
  });
  const groups = [];
  if (fin(n.growth)) groups.push({ rows: [{ label: t("panel.poland"), value: n.growth, text: signedPct(n.growth), tone: n.growth >= 0 ? "good" : "bad", strong: true }] });
  const extremes = (list, what) => {
    if (list.length < 2) return;
    const k = Math.min(3, Math.floor(list.length / 2));
    const top = list.slice(0, k), bottom = list.slice(-k).reverse();
    groups.push({ title: top.every((x) => x.v < 0) ? t("report.leastShrinking", { what }) : t("report.fastest", { what }), rows: top.map(row) });
    groups.push({ title: bottom.every((x) => x.v < 0) ? t("report.shrinking", { what }) : t("report.slowest", { what }), rows: bottom.map(row) });
  };
  extremes(sorted(st, g), t("report.what.voivodeships"));
  extremes(sorted(cs, g, METRO_MIN), t("report.what.cities", { min: compact(METRO_MIN) }));
  if (groups.length) rep.breakdown = { title: yrs ? t("report.change", { period: `${yrs[0]}–${yrs[1]}` }) : t("report.changeShort"), note: "", groups };

  rep.boards.modes = [
    { id: "abs", label: t("report.largest"), states: rank(st, (o) => o.population), cities: rank(cs, (o) => o.population) },
    {
      id: "rel", label: t("report.fastestGrowing"), hint: t("report.growthHint", { since, min: compact(METRO_MIN) }),
      states: rank(st, g, { fmt: signedPct, exact: (v) => signedPct(v, 2) }), cities: rank(cs, g, { fmt: signedPct, exact: (v) => signedPct(v, 2), min: METRO_MIN }),
    },
  ];
}

function reportUnemployment(rep, n, st, cs) {
  const u = (o) => o.unemployment;
  if (fin(n.unemployment) && n.unemployment > 0) rep.context.push(t("report.oneIn", { n: int(Math.round(1 / n.unemployment)) }));
  const ss = sorted(st, u);
  if (ss.length >= 2) rep.context.push(t("report.range", { lo: pct(ss.at(-1).v), hi: pct(ss[0].v) }));

  const tone = (v) => (!fin(n.unemployment) || Math.abs(v / n.unemployment - 1) < 0.03 ? null : v > n.unemployment ? "bad" : "good");
  const row = (label, x) => ({ label: `${label}: ${x.r.name}`, sub: x.r.kind === "city" ? x.r.sub : "", value: x.v, text: pct(x.v), tone: tone(x.v) });
  const spread = (list) => (list.length >= 3 ? [row(t("report.highest"), list[0]), row(t("report.median"), list[Math.floor(list.length / 2)]), row(t("report.lowest"), list.at(-1))] : []);
  const groups = [];
  if (fin(n.unemployment)) groups.push({ rows: [{ label: t("panel.poland"), value: n.unemployment, text: pct(n.unemployment), strong: true }] });
  const sRows = spread(ss), mRows = spread(sorted(cs, u, BIG_METRO_MIN));
  if (sRows.length) groups.push({ title: t("report.voivodeships"), rows: sRows });
  if (mRows.length) groups.push({ title: t("report.bigCities", { min: compact(BIG_METRO_MIN) }), rows: mRows });
  if (groups.length) rep.breakdown = { title: t("report.spread"), note: "", groups };

  const hint = t("report.citiesOf", { min: compact(BIG_METRO_MIN) });
  const o = { fmt: pct, exact: (v) => pct(v, 2) };
  rep.boards.modes = [
    { id: "abs", label: t("report.highestMode"), hint, states: rank(st, u, o), cities: rank(cs, u, { ...o, min: BIG_METRO_MIN }) },
    { id: "rel", label: t("report.lowestMode"), hint, states: rank(st, u, { ...o, asc: true }), cities: rank(cs, u, { ...o, asc: true, min: BIG_METRO_MIN }) },
  ];
}

function reportGold(rep, nation, n, st, cs) {
  const gdp = (o) => o.gdp ?? o.yields?.gold ?? null;
  const pp = ratio(rep.total, n.population);
  const popYear = fin(nation.year) ? nation.year : null;
  const years = n.gdp_year && popYear && n.gdp_year !== popYear ? t("report.gdpYears", { gdp: n.gdp_year, pop: popYear }) : t("report.gdpPerResident");
  if (pp != null) rep.context.push(t("report.perPerson", { v: money(pp), years }));
  if (n.gdp_year) rep.context.push(t("report.year", { year: n.gdp_year }));

  const perPerson = (o) => ratio(gdp(o), o.population);
  rep.boards.modes = [
    { id: "abs", label: t("report.largestGdp"), states: rank(st, gdp, { fmt: money, exact: zl }), cities: rank(cs, gdp, { fmt: money, exact: zl }) },
    {
      id: "rel", label: t("report.perPersonMode"), hint: t("report.gdpHint", { years, min: compact(METRO_MIN) }),
      states: rank(st, perPerson, { fmt: money, exact: zl }), cities: rank(cs, perPerson, { fmt: money, exact: zl, min: METRO_MIN }),
    },
  ];
}

function reportJobs(rep, def, nation, n, st, cs) {
  const key = def.key;
  const nShare = ratio(rep.total, n.employed);
  if (nShare != null) rep.context.push(t("report.ofEmployed", { share: pct(nShare), n: compact(n.employed) }));
  const per1k = ratio(rep.total, n.population);
  if (per1k != null) rep.context.push(t("report.per1000", { n: int(Math.round(per1k * 1000)) }));

  const inds = Array.isArray(def.yield?.industries) ? def.yield.industries : [];
  const rows = inds
    .map((k) => {
      const v = n.jobs?.[k];
      if (!fin(v)) return null;
      const { label, full } = industryLabel(nation, k);
      const s = ratio(v, n.employed);
      const ik = industryIconKey(k);
      return { label, full, iconId: industryIcon(k), emoji: DISTRICT_ICON[ik] || "•", value: v, text: compact(v), sub: s != null ? t("report.ofJobs", { share: pct(s) }) : "" };
    })
    .filter(Boolean)
    .sort((a, b) => b.value - a.value);
  if (rows.length) rep.breakdown = { title: t("report.workersByIndustry"), note: t("report.workersNote"), groups: [{ rows }] };

  const y = (o) => o.yields?.[key];
  const lq = (o) => (nShare ? ratio(ratio(y(o), o.employed), nShare) : null);
  const shareSub = (o) => {
    const s = ratio(y(o), o.employed);
    return s != null ? t("report.ofJobs", { share: pct(s) }) : "";
  };
  const fmtLq = (v) => `×${dec(v, 2)}`;
  const exactLq = (v) => `×${dec(v, 3)}`;
  rep.boards.modes = [
    { id: "abs", label: t("report.mostWorkers"), states: rank(st, y), cities: rank(cs, y) },
    {
      id: "rel", label: t("report.specialisation"),
      hint: t("report.lqHint", { what: def.label.toLowerCase(), share: pct(nShare), min: compact(METRO_MIN) }),
      states: rank(st, lq, { fmt: fmtLq, exact: exactLq, subOf: shareSub }), cities: rank(cs, lq, { fmt: fmtLq, exact: exactLq, subOf: shareSub, min: METRO_MIN }),
    },
  ];
}

const defIcon = (def, size) => (def.yield ? glyph(def.yield, size) : icon(def.iconId, def.emoji, { size }));

function barsHtml(bd, expanded) {
  const all = bd.groups.flatMap((g) => g.rows);
  const max = Math.max(0, ...all.map((r) => Math.abs(r.value)));
  let shown = 0;
  const limit = bd.collapseAfter && !expanded ? bd.collapseAfter : Infinity;
  const groups = bd.groups
    .map((g) => {
      const rows = g.rows
        .filter(() => shown++ < limit)
        .map((r) => {
          const w = max > 0 ? (Math.abs(r.value) / max) * 100 : 0;
          const ic = r.iconId || r.emoji ? `<span class="yr-bic" aria-hidden="true">${icon(r.iconId, r.emoji, { size: 15 })}</span>` : "";
          const tip = [r.full || r.label, r.sub, r.text].filter(Boolean).join(" · ");
          return `<div class="yr-bar${r.strong ? " strong" : ""}${ic ? "" : " noic"}" title="${esc(tip)}">
            ${ic}<span class="yr-bl">${esc(r.label)}${r.sub ? ` <span class="muted">${esc(r.sub)}</span>` : ""}</span>
            <span class="yr-bv${r.tone ? " " + r.tone : ""}">${esc(r.text)}</span>
            <span class="yr-track"><i class="${r.tone || ""}" style="width:${w.toFixed(1)}%"></i></span></div>`;
        })
        .join("");
      if (!rows) return "";
      return `${g.title ? `<h4>${esc(g.title)}</h4>` : ""}${rows}`;
    })
    .join("");
  const more = bd.collapseAfter && all.length > bd.collapseAfter
    ? `<button class="yr-more" data-more aria-expanded="${expanded}">${esc(expanded ? t("report.showFewer") : t("report.showAll", { n: all.length }))}</button>` : "";
  return groups + more;
}

function boardHtml(rows) {
  if (!rows?.length) return `<p class="muted yr-empty">${esc(t("topbar.noData"))}.</p>`;
  const max = Math.max(0, ...rows.map((r) => Math.abs(r.value)));
  return `<ol class="yr-list">${rows
    .map((r) => {
      const w = max > 0 ? (Math.abs(r.value) / max) * 100 : 0;
      const tip = t("report.open", { name: r.name }) + (r.exact && r.exact !== r.text ? ` (${r.exact})` : "");
      return `<li><button class="yr-row" data-kind="${r.kind}" data-ref="${esc(r.ref)}" title="${esc(tip)}">
        <span class="yr-rk">${r.rank}</span>
        <span class="yr-nm">${esc(r.name)}${r.sub ? ` <span class="muted">${esc(r.sub)}</span>` : ""}</span>
        <span class="yr-v">${esc(r.text)}</span>
        <span class="yr-track"><i style="width:${w.toFixed(1)}%"></i></span></button></li>`;
    })
    .join("")}</ol>`;
}

export function initYieldReports(opts) {
  const bar = document.getElementById("yields");
  const pop = document.getElementById("yield-report");
  const none = { open() {}, close() {}, toggle() {}, get isOpen() { return false; }, build: () => null };
  if (!bar || !pop) return none;
  const data = { nation: opts.nation, states: opts.states, cities: opts.cities, lenses: opts.lenses };
  const cityById = new Map((opts.cities || []).map((c) => [String(c.id), c]));
  const cache = new Map();
  const build = (key) => {
    if (!cache.has(key)) cache.set(key, buildReport(key, data));
    return cache.get(key);
  };
  let current = null;
  let tab = opts.states?.length ? "states" : "cities";
  let mode = "abs";
  let expanded = false;

  const buttons = () => [...bar.querySelectorAll("[data-report]")];
  const isMobile = () => matchMedia("(max-width: 700px)").matches;

  function position() {
    if (!current) return;
    const top = document.getElementById("topbar")?.getBoundingClientRect().bottom ?? 40;
    pop.style.top = Math.round(top) + (isMobile() ? 0 : 6) + "px";
    if (isMobile()) {
      pop.style.left = "";
      return;
    }
    const r = current.btn.getBoundingClientRect();
    const w = pop.offsetWidth || 440;
    const left = Math.max(8, Math.min(innerWidth - w - 8, r.left - 14));
    pop.style.left = Math.round(left) + "px";
  }

  function render() {
    const { rep } = current;
    const def = rep.def;
    const modes = rep.boards.modes;
    if (!modes.some((m) => m.id === mode)) mode = modes[0]?.id || "abs";
    const m = modes.find((x) => x.id === mode);
    const hasStates = modes.some((x) => x.states.length), hasCities = modes.some((x) => x.cities.length);
    if (tab === "states" && !hasStates && hasCities) tab = "cities";
    pop.style.setProperty("--yc", def.color || "var(--accent)");
    pop.innerHTML = `
      <div class="yr-head">
        <span class="yr-ic">${defIcon(def, 26)}</span>
        <div class="yr-titles"><div class="yr-kind">${esc(t("report.kind"))}</div><h2 id="yr-title">${esc(def.name)}</h2></div>
        <button class="icon-btn yr-close" aria-label="${esc(t("report.closeLabel"))}" title="${esc(t("panel.close"))}">${icon("close", "✕", { size: 12 })}</button>
      </div>
      <div class="yr-total"><b>${esc(rep.totalText)}</b>
        ${rep.context.length ? `<ul class="yr-ctx">${rep.context.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>` : ""}</div>
      ${rep.definition ? `<p class="yr-def">${esc(rep.definition)}</p>` : ""}
      ${rep.source ? `<div class="yr-src">${esc(t("panel.source", { source: rep.source }))}</div>` : ""}
      ${rep.breakdown ? `<section class="yr-sec"><h3>${esc(rep.breakdown.title)}</h3>
        ${rep.breakdown.note ? `<p class="yr-note">${esc(rep.breakdown.note)}</p>` : ""}
        <div class="yr-bars">${barsHtml(rep.breakdown, expanded)}</div></section>` : ""}
      ${modes.length ? `<section class="yr-sec"><h3>${esc(t("report.leaderboards"))}</h3>
        <div class="yr-controls">
          <div class="yr-tabs" role="tablist" aria-label="${esc(t("report.areas"))}">
            <button role="tab" id="yr-tab-states" data-tab="states" aria-controls="yr-board" aria-selected="${tab === "states"}" tabindex="${tab === "states" ? 0 : -1}" ${hasStates ? "" : "disabled"}>${esc(t("report.voivodeships"))}</button>
            <button role="tab" id="yr-tab-cities" data-tab="cities" aria-controls="yr-board" aria-selected="${tab === "cities"}" tabindex="${tab === "cities" ? 0 : -1}" ${hasCities ? "" : "disabled"}>${esc(t("report.cities"))}</button>
          </div>
          ${modes.length > 1 ? `<div class="yr-modes" role="group" aria-label="${esc(t("report.ranking"))}">${modes
            .map((x) => `<button data-mode="${x.id}" aria-pressed="${x.id === mode}">${esc(x.label)}</button>`).join("")}</div>` : ""}
        </div>
        <p class="yr-note yr-hint">${esc(hintText(m))}</p>
        <div id="yr-board" role="tabpanel" aria-labelledby="yr-tab-${tab}">${boardHtml(m?.[tab])}</div></section>` : ""}
      ${rep.lens ? `<div class="yr-foot"><p class="yr-note yr-lens-note">${esc(t("report.relatedNote", { what: rep.lens.unit || rep.lens.name }))}</p>
        <button class="btn yr-lens" data-lens="${esc(rep.lens.id)}">${icon("layers", "🗺️", { size: 14 })}${esc(t("report.relatedMap", { name: rep.lens.name }))}</button></div>` : ""}`;
  }

  const hintText = (m) => m?.hint || "";

  function renderBoard() {
    const m = current.rep.boards.modes.find((x) => x.id === mode);
    pop.querySelectorAll("[data-tab]").forEach((b) => {
      const on = b.dataset.tab === tab;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    pop.querySelectorAll("[data-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
    const hint = pop.querySelector(".yr-hint");
    if (hint) hint.textContent = hintText(m);
    const board = pop.querySelector("#yr-board");
    if (board) {
      board.setAttribute("aria-labelledby", `yr-tab-${tab}`);
      board.innerHTML = boardHtml(m?.[tab]);
    }
  }

  function open(key, btn) {
    const rep = build(key);
    if (!rep) return;
    if (current && current.btn !== btn) current.btn.setAttribute("aria-expanded", "false");
    if (!current || current.key !== key) {
      expanded = false;
      mode = "abs";
    }
    current = { key, btn, rep };
    for (const b of buttons()) b.classList.toggle("open", b === btn);
    btn.setAttribute("aria-expanded", "true");
    pop.setAttribute("aria-labelledby", "yr-title");
    render();
    pop.hidden = false;
    growOnce(pop);
    pop.scrollTop = 0;
    position();
    btn.scrollIntoView?.({ block: "nearest", inline: "nearest" });
    pop.focus({ preventScroll: true });
  }

  function close(restoreFocus = true) {
    if (!current) return;
    const { btn } = current;
    btn.setAttribute("aria-expanded", "false");
    btn.classList.remove("open");
    current = null;
    pop.hidden = true;
    afterLeave(pop, () => { pop.innerHTML = ""; });
    if (restoreFocus && document.contains(btn)) btn.focus();
  }

  bar.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-report]");
    if (!btn) return;
    if (current?.btn === btn) close();
    else open(btn.dataset.report, btn);
  });

  pop.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b || !current) return;
    if (b.classList.contains("yr-close")) return close();
    if (b.dataset.tab) {
      tab = b.dataset.tab;
      return renderBoard();
    }
    if (b.dataset.mode) {
      mode = b.dataset.mode;
      return renderBoard();
    }
    if (b.hasAttribute("data-more")) {
      expanded = !expanded;
      const bars = pop.querySelector(".yr-bars");
      if (bars) bars.innerHTML = barsHtml(current.rep.breakdown, expanded);
      pop.querySelector("[data-more]")?.focus();
      return;
    }
    if (b.dataset.lens) {
      const id = b.dataset.lens;
      close();
      return opts.onLens?.(id);
    }
    if (b.dataset.kind === "state") {
      close(false);
      return opts.onState?.(Number(b.dataset.ref));
    }
    if (b.dataset.kind === "city") {
      const city = cityById.get(b.dataset.ref);
      if (!city) return close();
      close(false);
      return opts.onCity?.(city);
    }
  });

  const FOCUSABLE = "button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";
  const visible = (el) => el.getClientRects().length > 0 && !el.closest("[hidden]");
  pop.addEventListener("keydown", (e) => {
    if (e.key !== "Tab" || e.altKey || e.ctrlKey || e.metaKey || !current) return;
    const inside = [...pop.querySelectorAll(FOCUSABLE)].filter(visible);
    const first = inside[0], last = inside.at(-1);
    if (e.shiftKey && (e.target === pop || e.target === first)) {
      e.preventDefault();
      current.btn.focus();
    } else if (!e.shiftKey && (e.target === last || !inside.length)) {
      const all = [...document.querySelectorAll(FOCUSABLE)].filter((el) => visible(el) && !pop.contains(el));
      const next = all[all.indexOf(current.btn) + 1];
      e.preventDefault();
      close(!next);
      next?.focus();
    }
  });
  bar.addEventListener("keydown", (e) => {
    if (e.key !== "Tab" || e.shiftKey || e.altKey || e.ctrlKey || e.metaKey || !current || e.target !== current.btn) return;
    const first = [...pop.querySelectorAll(FOCUSABLE)].find(visible);
    if (!first) return;
    e.preventDefault();
    first.focus();
  });
  document.addEventListener("focusin", (e) => {
    if (current && !pop.contains(e.target) && e.target !== current.btn) close(false);
  });

  pop.addEventListener("keydown", (e) => {
    const tabEl = e.target.closest?.("[role=tab]");
    if (!tabEl || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
    const tabs = [...pop.querySelectorAll("[role=tab]:not([disabled])")];
    let i = tabs.indexOf(tabEl);
    if (i < 0 || tabs.length < 2) return;
    i = e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : (i + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
    e.preventDefault();
    tab = tabs[i].dataset.tab;
    renderBoard();
    tabs[i].focus();
  });

  document.addEventListener("pointerdown", (e) => {
    if (current && !pop.contains(e.target) && !e.target.closest?.("[data-report]")) close(false);
  });
  window.addEventListener("resize", position);
  bar.addEventListener("scroll", position, { passive: true });
  document.getElementById("topbar")?.addEventListener("scroll", position, { passive: true });

  return {
    open(key) {
      const btn = buttons().find((b) => b.dataset.report === key);
      if (btn) open(key, btn);
    },
    close,
    toggle(key) {
      if (current?.key === key) close();
      else this.open(key);
    },
    build,
    get isOpen() { return !!current; },
    get key() { return current?.key ?? null; },
  };
}
