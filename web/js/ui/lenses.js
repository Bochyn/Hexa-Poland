import { compact, dec, esc, int, money, pct } from "../format.js";
import { lang, plural, t } from "../i18n.js";
import { lensScale } from "../world.js";
import { rampColor, rampHexStops, parseHex } from "../color.js";
import { NAVY, lensRamp, rgba } from "../palette.js";
import { icon, glyph } from "./icon.js";
import { afterLeave, growOnce } from "./motion.js";
import { dataText, isPln, tOr } from "./tx.js";
import { sourceLink } from "./sourceLink.js";

export { glyph };

export const lensName = (l) => (l.id == null ? t("lens.terrain") : dataText(l, "name") || l.id);
export const lensUnit = (l) => dataText(l, "unit");
const lensDesc = (l) => dataText(l, "description") || lensUnit(l);
export const groupName = (g) => dataText(g, "name") || g.id;
const levelText = (l) => (l.level && l.level !== "hex" ? tOr(`lens.level.${l.level}`, "") + (l.year ? ` (${l.year})` : "") : l.year ? String(l.year) : "");
export const lensLevelNote = (l) => (levelText(l) ? ` <span class="muted">· ${esc(levelText(l))}</span>` : "");
const catName = (l, k) => dataText(l.categories?.[k], "name");
export function lensAreaCells(raw, lens, cell) {
  const cells = new Set([cell]);
  const gmina = raw.counties[raw.county[cell]];
  const same = !gmina ? null : lens.level === "gmina" ? (i) => raw.county[i] === raw.county[cell]
    : lens.level === "powiat" ? (i) => raw.counties[raw.county[i]]?.powiat === gmina.powiat : null;
  if (same) for (let i = 0; i < raw.county.length; i++) if (raw.county[i] >= 0 && same(i)) cells.add(i);
  return cells;
}
const isDensity = (l) => /^(people|osób|mieszk)/i.test(l.unit || "");
const loc = (s) => (lang() === "pl" ? s.replace(".", ",") : s);

const intish = (v) =>
  Number.isInteger(v) || Math.abs(v) >= 10 ? compact(v) : Math.abs(v) < 1 ? loc(String(+v.toPrecision(1))) : dec(v, 1);

export function formatLensValue(lens, v) {
  const none = t("topbar.noData");
  if (v == null || !Number.isFinite(v)) return none;
  const unit = lensUnit(lens);
  switch (lens.format) {
    case "category": return lens.categories?.[Math.round(v)] ? catName(lens, Math.round(v)) : none;
    case "pln": return money(v);
    case "pct": return pct(v, v < 0.1 ? 1 : 0);
    case "int": return intish(v) + (isDensity(lens) ? " /km²" : unit ? " " + unit : "");
    case "minutes": return dec(v, 0) + " min";
    case "years": return dec(v, 1) + " " + t("unit.years");
    case "float": return (v < 10 ? dec(v, 1) : compact(v)) + (unit ? " " + unit : "");
  }
  if (isPln(lens.unit)) return money(v);
  return (v < 10 ? dec(v, 1) : compact(v)) + (isDensity(lens) ? " /km²" : "");
}

export function formatLensTick(lens, t, k = -1, last = 4) {
  const raw = lensValueAt(lens, t);
  const v = lens.format === "int" && Number.isFinite(raw) ? Math.round(raw) : raw;
  const short = (lens.format === "int" || lens.format === "float") && lens.unit && lensUnit(lens).length > 4
    && !(lens.format === "int" && isDensity(lens)) ? { ...lens, unit: null, unit_pl: null, id: null } : lens;
  let s = formatLensValue(short, v);
  const zero = Number.isFinite(v) && Math.abs(v) < 1e-9;
  if (zero) s = s.replace(/^0[.,]0+(?!\d)/, "0");
  if (k === 0 && !zero) s = "≤ " + s;
  else if (k === last) s = "≥ " + s;
  return s;
}

export const keyDigits = (lens, bins) => (lens.format !== "pct" ? null : bins.some((b) => b.t0 != null && lensValueAt(lens, b.t0) < 0.1) ? 1 : 0);

export function legendBins(lens, n = 6) {
  const stops = lensRamp(lens).map(parseHex);
  const hex = (c) => "#" + c.map((x) => Math.round(x).toString(16).padStart(2, "0")).join("");
  if (lens.format === "category" && Array.isArray(lens.categories)) {
    const m = lens.categories.length;
    return lens.categories.map((c, k) => ({
      k, color: lensRamp(lens)[k] || "#888888",
      band: m < 2 ? [-Infinity, Infinity] : [k === 0 ? -Infinity : (k - 0.5) / (m - 1), k === m - 1 ? Infinity : (k + 0.5) / (m - 1)],
    }));
  }
  n = Math.max(5, Math.min(7, n));
  return Array.from({ length: n }, (_, i) => {
    const t0 = i / n, t1 = (i + 1) / n;
    return {
      t0, t1, lo: lensValueAt(lens, t0), hi: lensValueAt(lens, t1), color: hex(rampColor(stops, (t0 + t1) / 2)),
      band: [i === 0 ? -Infinity : t0, i === n - 1 ? Infinity : t1],
    };
  });
}

export function lensValueAt(lens, t) {
  const [d0, d1] = lens.domain;
  if (lens.scale === "log") return Math.exp(Math.log(d0) + t * (Math.log(d1) - Math.log(d0)));
  return d0 + t * (d1 - d0);
}

const TERRAIN = { id: null, icon: "terrain", emoji: "🗺️" };
const RECENT_KEY = "pwh.recentLenses";
const COMPACT_LEGEND = "(max-width: 700px), (max-height: 500px)";
const DEFAULT_RECENT = ["density", "income", "bachelors"];
const BINS = 40;
const HOVER_HALF = 0.08;
const QUANT = 80;

const loadRecent = () => {
  try {
    const v = JSON.parse(localStorage.getItem(RECENT_KEY) || "null");
    return Array.isArray(v) ? v.filter((x) => typeof x === "string") : null;
  } catch {
    return null;
  }
};
const saveRecent = (ids) => {
  try { localStorage.setItem(RECENT_KEY, JSON.stringify(ids)); } catch {  }
};

export function initLensDock(opts) {
  const { lenses: lensFile, w } = opts;
  const lenses = lensFile?.lenses || [];
  const sources = opts.sources || [];
  const byId = new Map(lenses.map((l) => [l.id, l]));
  const quick = document.getElementById("lens-quick");
  const moreBtn = document.getElementById("btn-lenses");
  const picker = document.getElementById("lens-picker");
  const legend = document.getElementById("legend");
  let active = null;
  let band = null;
  let recent = (loadRecent() || DEFAULT_RECENT).filter((id) => byId.has(id));
  for (const l of lenses) if (recent.length < 3 && !recent.includes(l.id)) recent.push(l.id);
  recent = recent.slice(0, 3);
  let restoreFocus = null;
  const histCache = new Map();

  const rampStops = (l) => (l.format === "category"
    ? lensRamp(l).map((c, k, a) => `${esc(c)} ${(k / a.length) * 100}% ${((k + 1) / a.length) * 100}%`).join(",")
    : rampHexStops(lensRamp(l)).map(esc).join(","));
  const isActive = (l) => (l.id ?? null) === (active?.id ?? null);
  const quickBtn = (l) =>
    `<button class="lens-btn ${isActive(l) ? "active" : ""}" data-id="${esc(l.id ?? "")}" aria-pressed="${isActive(l)}" aria-label="${esc(lensName(l))}"
      title="${esc(l.id ? t("lens.tip", { name: lensName(l) }) : t("lens.terrainTip"))}">${glyph(l, 15)}<span>${esc(lensName(l))}</span></button>`;

  function renderQuick() {
    const row = [TERRAIN, ...recent.map((id) => byId.get(id)).filter(Boolean)];
    quick.innerHTML = row.map(quickBtn).join("");
    const inRow = !active || recent.includes(active.id);
    moreBtn.classList.toggle("active", !inRow);
    moreBtn.innerHTML = `${icon("layers", "▤", { size: 15 })}<span>${inRow ? esc(t("lens.more")) : esc(lensName(active))}</span><span class="caret" aria-hidden="true">▾</span>`;
    moreBtn.title = t("lens.allTip");
    moreBtn.setAttribute("aria-label", inRow ? t("lens.more") : `${t("lens.more")}: ${lensName(active)}`);
    moreBtn.hidden = !lenses.length;
  }

  function renderPicker() {
    const groups = [...(lensFile?.groups || [])];
    const known = new Set(groups.map((g) => g.id));
    if (lenses.some((l) => !known.has(l.group))) groups.push({ id: "__other", name: t("lens.otherGroup") });
    const tile = (l) => `<button class="lp-tile ${isActive(l) ? "active" : ""}" data-id="${esc(l.id ?? "")}" aria-pressed="${isActive(l)}"
        title="${esc(l.id ? lensDesc(l) : lensName(l))}">
        <span class="lp-ic">${glyph(l, 20)}</span><span class="lp-nm">${esc(lensName(l))}</span>
        ${l.ramp ? `<i class="lp-ramp" style="background:linear-gradient(90deg, ${rampStops(l)})"></i>` : `<i class="lp-ramp terrain"></i>`}
      </button>`;
    const sec = (g, items) => !items.length ? "" : `<section class="lp-group"><h4>${icon(g.icon || `g-${g.id}`, "", { size: 14 })}${esc(g.name)}</h4>
        <div class="lp-tiles">${items.map(tile).join("")}</div></section>`;
    picker.innerHTML = `<div class="lp-head"><span>${esc(t("lens.choose"))}</span><button class="icon-btn lp-close" aria-label="${esc(t("lens.closePicker"))}">${icon("close", "✕", { size: 12 })}</button></div>
      <div class="lp-body">
      ${sec({ id: "base", name: t("lens.baseMap"), icon: "terrain" }, [TERRAIN])}
      ${groups.map((g) => sec({ ...g, name: groupName(g) }, lenses.filter((l) => (g.id === "__other" ? !known.has(l.group) : l.group === g.id)))).join("")}
      </div>`;
  }

  function pick(id, fromPicker) {
    const lens = id ? byId.get(id) || null : null;
    if (lens && fromPicker && !recent.includes(lens.id)) {
      recent = [lens.id, ...recent].slice(0, 3);
      saveRecent(recent);
    }
    opts.onPick(lens);
  }

  quick.onclick = (e) => {
    const b = e.target.closest("button[data-id]");
    if (b) pick(b.dataset.id, false);
  };
  picker.onclick = (e) => {
    if (e.target.closest(".lp-close")) return closePicker();
    const b = e.target.closest("button[data-id]");
    if (!b) return;
    pick(b.dataset.id, true);
    closePicker();
  };
  moreBtn.onclick = () => (picker.hidden ? openPicker() : closePicker());
  document.addEventListener("pointerdown", (e) => {
    if (!picker.hidden && !picker.contains(e.target) && !moreBtn.contains(e.target)) closePicker(false);
  });
  picker.addEventListener("keydown", (e) => {
    const tiles = [...picker.querySelectorAll(".lp-tile")];
    const i = tiles.indexOf(document.activeElement);
    if (i < 0) return;
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (step) {
      e.preventDefault();
      tiles[(i + step + tiles.length) % tiles.length].focus();
    }
  });

  function openPicker() {
    renderPicker();
    restoreFocus = document.activeElement;
    picker.hidden = false;
    legend.classList.add("behind");
    moreBtn.setAttribute("aria-expanded", "true");
    (picker.querySelector(".lp-tile.active") || picker.querySelector(".lp-tile"))?.focus();
  }
  function closePicker(restore = true) {
    if (picker.hidden) return;
    picker.hidden = true;
    legend.classList.remove("behind");
    moreBtn.setAttribute("aria-expanded", "false");
    if (restore && restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    else if (restore) moreBtn.focus();
  }

  function histogram(lens) {
    if (histCache.has(lens.id)) return histCache.get(lens.id);
    const counts = new Array(BINS).fill(0);
    const t = lensScale(lens);
    const owner = w.raw.owner;
    let n = 0;
    for (let i = 0; i < lens.values.length; i++) {
      const v = lens.values[i];
      if (v == null || owner[i] < 0) continue;
      const tv = t(v);
      if (!Number.isFinite(tv)) continue;
      counts[Math.max(0, Math.min(BINS - 1, Math.floor(tv * BINS)))]++;
      n++;
    }
    const h = { counts, n, max: Math.max(1, ...counts) };
    histCache.set(lens.id, h);
    return h;
  }

  function sourceLine(lens) {
    const src = sources.find((s) => s.id === lens.source);
    const title = src ? dataText(src, "title") : "";
    const name = src ? src.publisher && title.length > 44 ? src.publisher : title : lens.source;
    const when = lens.year != null ? String(lens.year).replace("-", "–") : src?.vintage || lensFile?.vintage || "";
    return [sourceLink(src, name), esc(when === name ? "" : when)].filter(Boolean).join(" · ");
  }

  const isCategorical = (l) => l?.format === "category" && Array.isArray(l.categories) && l.categories.length > 0;
  const keyCounts = (l, bins) => {
    const key = `key:${l.id}`;
    if (histCache.has(key)) return histCache.get(key);
    const counts = new Array(bins.length).fill(0);
    const owner = w.raw.owner;
    const sc = lensScale(l);
    const cat = isCategorical(l);
    for (let i = 0; i < l.values.length; i++) {
      const v = l.values[i];
      if (v == null || owner[i] < 0) continue;
      const k = cat ? Math.round(v) : bins.findIndex((b) => sc(v) < b.t1);
      const j = cat ? k : k < 0 ? bins.length - 1 : k;
      if (j >= 0 && j < counts.length) counts[j]++;
    }
    histCache.set(key, counts);
    return counts;
  };
  const keyLabel = (l, b, i, n, digits = null) => {
    if (b.k != null) return catName(l, b.k);
    const tick = (at) => (digits == null ? formatLensTick(l, at) : pct(lensValueAt(l, at), digits));
    const lo = tick(b.t0), hi = tick(b.t1);
    return i === 0 ? "≤ " + hi : i === n - 1 ? "≥ " + lo : `${lo} – ${hi}`;
  };
  const noteHtml = (l) => {
    const note = dataText(l, "note");
    return note ? `<div class="lg-note">${esc(note)}</div>` : "";
  };
  const overlaps = (p, q) => !!p && !!q && p[0] < q[1] && q[0] < p[1];

  const strip = document.createElement("div");
  strip.id = "lens-strip";
  strip.className = "panel lens-strip";
  strip.hidden = true;
  strip.setAttribute("role", "status");
  document.body.append(strip);
  function renderStrip(l) {
    strip.hidden = !l;
    if (!l) return afterLeave(strip, () => { strip.innerHTML = ""; });
    strip.innerHTML = `<span class="lg-ic">${glyph(l, 18)}</span><b class="ls-name">${esc(lensName(l))}</b>${levelText(l) ? `<span class="ls-lv">${esc(levelText(l))}</span>` : ""}
      <button class="icon-btn lg-close" aria-label="${esc(t("lens.off"))}" title="${esc(t("lens.offTip"))}">${icon("close", "✕", { size: 11 })}</button>`;
    strip.querySelector(".lg-close").onclick = () => opts.onPick(null);
  }

  const readout = document.createElement("div");
  readout.id = "lens-readout";
  readout.className = "panel lens-readout";
  readout.hidden = true;
  readout.setAttribute("role", "status");
  document.body.append(readout);
  let readoutOff = null;
  function showReadout(info) {
    const off = readoutOff;
    readoutOff = null;
    off?.();
    readout.hidden = !info || !active;
    if (readout.hidden) { readout.innerHTML = ""; return; }
    readoutOff = info.onClose || null;
    readout.innerHTML = `<div class="lr-text"><b class="lr-place">${esc(info.place)}</b>
      <span class="lr-value">${glyph(active, 13)} ${esc(lensName(active))}: <b>${esc(formatLensValue(active, info.value))}</b>${lensLevelNote(active)}</span></div>
      <button class="icon-btn lg-close" aria-label="${esc(t("lens.readout.close"))}">${icon("close", "✕", { size: 11 })}</button>
      <div class="lr-go">${info.actions.map((a, i) => `<button type="button" class="chip" data-go="${i}">${esc(a.label)} ›</button>`).join("")}</div>`;
    readout.querySelector(".lg-close").onclick = () => showReadout(null);
    readout.querySelectorAll("[data-go]").forEach((b) => (b.onclick = () => {
      const a = info.actions[+b.dataset.go];
      showReadout(null);
      a.run();
    }));
  }

  let legendExpanded = false;
  let descOpen = false;
  let keyBins = [];
  function renderLegend() {
    renderStrip(active);
    if (!active) {
      legend.hidden = true;
      delete legend.dataset.lens;
      afterLeave(legend, () => { legend.innerHTML = ""; });
      return;
    }
    const l = active;
    const cat = isCategorical(l);
    keyBins = legendBins(l);
    const counts = keyCounts(l, keyBins);
    const digits = keyDigits(l, keyBins);
    const rows = keyBins.map((b, i) => {
      const label = keyLabel(l, b, i, keyBins.length, digits);
      const tip = `${label} (${int(counts[i])} ${plural(counts[i], [t("lens.hex.one"), t("lens.hex.few"), t("lens.hex.many")])})`;
      return `<button type="button" class="lg-row" data-i="${i}" aria-pressed="false" title="${esc(tip)}"><i class="kx" style="background:${esc(b.color)}"></i><span class="kl">${esc(label)}</span></button>`;
    }).join("");
    const hib = l.higher_is === "good" ? `<span class="hib good">▲ ${esc(t("lens.higherBetter"))}</span>`
      : l.higher_is === "bad" ? `<span class="hib bad">▲ ${esc(t("lens.higherWorse"))}</span>` : "";
    const unit = !cat && l.unit ? lensUnit(l) : "";
    legend.hidden = false;
    legend.innerHTML = `
      <div class="lg-head"><span class="title">${esc(t("lens.key"))}</span>
        <button class="icon-btn lg-more" aria-expanded="${legendExpanded}" aria-label="${esc(t("lens.legendMore"))}" title="${esc(t("lens.details"))}">${legendExpanded ? "−" : "+"}</button></div>
      ${unit ? `<div class="lg-unit">${esc(unit)}</div>` : ""}
      <div class="desc${descOpen ? " open" : ""}" title="${esc(t("lens.descMore"))}">${esc(lensDesc(l))}</div>
      ${noteHtml(l)}
      ${cat ? "" : `<div class="lg-scale" role="slider" tabindex="0" aria-label="${esc(t("lens.sliderLabel", { name: lensName(l) }))}"
        aria-valuemin="0" aria-valuemax="100" aria-valuenow="50">
        <canvas class="lg-hist" aria-hidden="true"></canvas><div class="band-mark" hidden></div>
      </div>`}
      <div class="lg-keys${cat ? " cat" : ""}" role="group" aria-label="${esc(t("lens.catsLabel", { name: lensName(l) }))}">${rows}</div>
      <div class="lg-meta">${hib}<span class="src">${[cat ? esc(levelText(l)) : "", sourceLine(l)].filter(Boolean).join(" · ")}</span></div>
      <div class="lg-hint" aria-live="polite">${esc(t(cat ? "lens.catHint" : matchMedia("(pointer: coarse)").matches ? "lens.scaleHintTouch" : "lens.scaleHint"))}</div>`;
    legend.classList.toggle("expanded", legendExpanded);
    if (legend.dataset.lens !== String(l.id)) { legend.dataset.lens = String(l.id); growOnce(legend); }
    legend.querySelector(".lg-more").onclick = () => {
      legendExpanded = !legendExpanded;
      renderLegend();
    };
    legend.onclick = (e) => {
      if (e.target.closest(".desc")) { descOpen = !descOpen; e.target.closest(".desc").classList.toggle("open", descOpen); return; }
      if (legendExpanded || e.target.closest(".lg-row, .lg-more") || !matchMedia(COMPACT_LEGEND).matches) return;
      legendExpanded = true;
      renderLegend();
    };
    legend.querySelector(".lg-keys").onclick = (e) => {
      const b = e.target.closest(".lg-row");
      if (!b) return;
      const nb = keyBins[+b.dataset.i].band;
      setBand(same(nb, band) ? null : nb);
    };
    const sc = legend.querySelector(".lg-scale");
    if (sc) wireScale(sc);
    drawHist();
  }

  function drawHist() {
    const cv = legend.querySelector(".lg-hist");
    if (!cv || !active) return;
    const dpr = window.devicePixelRatio || 1;
    const cssW = cv.clientWidth || 256, cssH = cv.clientHeight || 38;
    if (cv.width !== Math.round(cssW * dpr)) cv.width = Math.round(cssW * dpr);
    if (cv.height !== Math.round(cssH * dpr)) cv.height = Math.round(cssH * dpr);
    const ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (!active.ramp) return;
    ctx.clearRect(0, 0, cssW, cssH);
    const h = histogram(active);
    const stops = lensRamp(active).map(parseHex);
    const bw = cssW / BINS;
    for (let b = 0; b < BINS; b++) {
      const c = h.counts[b];
      if (!c) continue;
      const tc = (b + 0.5) / BINS;
      const hh = Math.max(1.5, Math.sqrt(c / h.max) * (cssH - 2));
      const inBand = !band || (tc >= band[0] && tc <= band[1]);
      const [r, g, bl] = rampColor(stops, tc);
      ctx.fillStyle = `rgba(${r | 0},${g | 0},${bl | 0},${inBand ? 1 : 0.22})`;
      ctx.fillRect(b * bw + 0.5, cssH - hh, Math.max(1, bw - 1), hh);
    }
    ctx.fillStyle = rgba(NAVY, 0.25);
    ctx.fillRect(0, cssH - 1, cssW, 1);
  }

  function showBand() {
    if (!active) return;
    const mark = legend.querySelector(".band-mark");
    const hint = legend.querySelector(".lg-hint");
    const scale = legend.querySelector(".lg-scale");
    const cat = isCategorical(active);
    let picked = -1;
    legend.querySelectorAll(".lg-row").forEach((b) => {
      const bb = keyBins[+b.dataset.i].band;
      const on = !!band && (same(bb, band) || (!cat && overlaps(bb, band)));
      if (same(bb, band)) picked = +b.dataset.i;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", String(on));
    });
    legend.querySelector(".lg-keys")?.classList.toggle("filtered", !!band);
    if (!band) {
      if (mark) mark.hidden = true;
      if (hint) {
        hint.textContent = t(cat ? "lens.catHint" : "lens.scaleHint");
        hint.classList.remove("on");
      }
    } else if (cat) {
      if (hint) {
        hint.textContent = picked >= 0 ? t("lens.showingOnly", { what: catName(active, keyBins[picked].k) }) : t("lens.catHint");
        hint.classList.toggle("on", picked >= 0);
      }
    } else {
      const a = Math.max(0, band[0]), b = Math.min(1, band[1]);
      if (mark) {
        mark.hidden = false;
        mark.style.left = a * 100 + "%";
        mark.style.width = Math.max(0.5, (b - a) * 100) + "%";
      }
      const lo = band[0] <= 0 ? "≤ " + formatLensValue(active, lensValueAt(active, b)) : null;
      const hi = band[1] >= 1 ? "≥ " + formatLensValue(active, lensValueAt(active, a)) : null;
      const txt = band[0] <= 0 && band[1] >= 1 ? t("lens.allValues")
        : lo || hi || `${formatLensValue(active, lensValueAt(active, a))} – ${formatLensValue(active, lensValueAt(active, b))}`;
      hint.textContent = t("lens.showingOnly", { what: txt });
      hint.classList.add("on");
      scale?.setAttribute("aria-valuenow", String(Math.round(((a + b) / 2) * 100)));
    }
    drawHist();
  }

  function normBand(t0, t1) {
    let a = Math.min(t0, t1), b = Math.max(t0, t1);
    a = Math.round(a * QUANT) / QUANT;
    b = Math.round(b * QUANT) / QUANT;
    if (b - a < 1 / QUANT) b = a + 1 / QUANT;
    return [a <= 0 ? -Infinity : a, b >= 1 ? Infinity : b];
  }
  const same = (p, q) => (p === q) || (p && q && p[0] === q[0] && p[1] === q[1]);
  function setBand(b) {
    if (same(b, band)) return;
    band = b;
    showBand();
    opts.onBand(b);
  }

  function wireScale(el) {
    let dragFrom = null;
    let center = 0.5;
    const tAt = (e) => {
      const r = el.getBoundingClientRect();
      return Math.max(0, Math.min(1, (e.clientX - r.left) / Math.max(1, r.width)));
    };
    el.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      el.setPointerCapture(e.pointerId);
      dragFrom = tAt(e);
      setBand(normBand(dragFrom - HOVER_HALF / 2, dragFrom + HOVER_HALF / 2));
    });
    el.addEventListener("pointermove", (e) => {
      const t = tAt(e);
      center = t;
      if (dragFrom != null) {
        if (Math.abs(t - dragFrom) > 0.01) setBand(normBand(dragFrom, t));
      } else if (e.pointerType === "mouse") {
        let a = t - HOVER_HALF, b = t + HOVER_HALF;
        if (b > 0.96) b = 1;
        if (a < 0.04) a = 0;
        setBand(normBand(a, b));
      }
    });
    const end = (e) => {
      if (dragFrom == null) return;
      const wasTap = Math.abs(tAt(e) - dragFrom) <= 0.01;
      dragFrom = null;
      if (e.pointerType !== "mouse" && wasTap) setBand(null);
    };
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", () => (dragFrom = null));
    el.addEventListener("pointerleave", (e) => {
      if (e.pointerType === "mouse" && dragFrom == null) setBand(null);
    });
    el.addEventListener("keydown", (e) => {
      const step = { ArrowRight: 0.05, ArrowUp: 0.05, ArrowLeft: -0.05, ArrowDown: -0.05 }[e.key];
      if (step) {
        e.preventDefault();
        center = Math.max(0, Math.min(1, center + step));
        setBand(normBand(center - HOVER_HALF, center + HOVER_HALF));
      } else if (e.key === "Escape" && band) {
        e.stopPropagation();
        setBand(null);
      }
    });
    el.addEventListener("blur", () => band && dragFrom == null && setBand(null));
  }

  window.addEventListener("resize", () => drawHist());

  return {
    readout: showReadout,
    render(lens, b = null) {
      if (lens !== active) showReadout(null);
      active = lens;
      band = b;
      renderQuick();
      if (!picker.hidden) renderPicker();
      renderLegend();
      showBand();
    },
    remember(id) {
      if (!byId.has(id) || recent.includes(id)) return;
      recent = [id, ...recent].slice(0, 3);
      saveRecent(recent);
      renderQuick();
    },
    openPicker,
    closePicker,
    clearBand() { setBand(null); },
    get pickerOpen() { return !picker.hidden; },
    get band() { return band; },
  };
}
