import { drawIcon, hasIcon } from "../icons.js";
import { icon } from "../ui/icon.js";
import { lensName } from "../ui/lenses.js";
import { compact, esc, int, money, pct } from "../format.js";
import { lang, registerDict, t } from "../i18n.js";
import { dataText, isPln, levelName, powiatName, yieldName, zl } from "../ui/tx.js";
import { Camera } from "../camera.js";
import { powiatCells, renderCellsFrame, renderToCanvas } from "../render/snapshot.js";
import { SITE_URL } from "../config.js";
import { seatKind } from "../country.js";
import { emitAction } from "./actions.js";
import { countySlugs, slugify } from "../slug.js";
import { NAVY, GROUND, WHITE, SLATE, SLATE_DEEP, SLATE_MID, SLATE_LIGHT, RED, rgba, lensRamp } from "../palette.js";
import { rampHexStops } from "../color.js";
import PL from "../i18n/share-pl.js";
import EN from "../i18n/share-en.js";

registerDict("pl", PL);
registerDict("en", EN);

export function siteLabel() {
  if (SITE_URL) return SITE_URL;
  const SITE_FALLBACK = t("app.name");
  try {
    const { hostname, host, pathname } = location;
    const local = !hostname || /^(localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0)$/.test(hostname) || /\.(localhost|test|local)$/.test(hostname);
    if (local || !/^https?:$/.test(location.protocol)) return SITE_FALLBACK;
    const path = pathname.replace(/\/index\.html?$/, "/").replace(/\/$/, "");
    return (host.replace(/^www\./, "") + path).slice(0, 60);
  } catch {
    return SITE_FALLBACK;
  }
}

export const IMG_W = 1600;
export const IMG_H = 900;
export const CAPTION_H = 118;
const SERIF = '"Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif';
const SANS = '-apple-system, "Segoe UI", system-ui, sans-serif';
const credit = () => t("share.credit", { sources: "GUGiK, GUS, GIOŚ/IGiK, NOAA ETOPO, Natural Earth" });

async function copyText(text) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {  }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  } catch {
    return false;
  }
}

function spaced(ctx, px) {
  if ("letterSpacing" in ctx) ctx.letterSpacing = px + "px";
}

export function composeImage(info, { height = IMG_H } = {}) {
  const imgH = Math.max(CAPTION_H + 100, Math.round(height));
  const cv = document.createElement("canvas");
  cv.width = IMG_W;
  cv.height = imgH;
  const ctx = cv.getContext("2d");
  const mapH = imgH - CAPTION_H;

  ctx.fillStyle = NAVY;
  ctx.fillRect(0, 0, IMG_W, mapH);
  const map = document.createElement("canvas");
  map.width = IMG_W;
  map.height = mapH;
  let ok = false;
  try {
    ok = info.renderMap(map, IMG_W, mapH);
  } catch (err) {
    console.warn("share: map render failed", err);
  }
  if (ok) ctx.drawImage(map, 0, 0);

  const y0 = mapH;
  ctx.fillStyle = NAVY;
  ctx.fillRect(0, y0, IMG_W, CAPTION_H);
  ctx.fillStyle = SLATE_MID;
  ctx.fillRect(0, y0, IMG_W, 3);
  const cy = y0 + CAPTION_H / 2 + 3;

  brandMark(ctx, 28, cy, 56);

  ctx.textBaseline = "alphabetic";
  ctx.fillStyle = GROUND;
  ctx.font = `bold 36px ${SERIF}`;
  spaced(ctx, 5);
  ctx.fillText(t("app.name").toUpperCase(), 130, cy + 2);
  spaced(ctx, 0);
  ctx.fillStyle = SLATE_LIGHT;
  ctx.font = `italic 17px ${SERIF}`;
  ctx.fillText(t("app.tagline"), 132, cy + 28);

  const mx = 640;
  const lens = info.lens;
  const iconOk = (id) => id && hasIcon(id);
  const lensIcon = lens ? (iconOk(lens.icon) ? lens.icon : null) : "terrain";
  if (lensIcon) drawIcon(ctx, lensIcon, mx + 20, cy - 16, 40, { shadow: true });
  ctx.fillStyle = GROUND;
  ctx.font = `24px ${SERIF}`;
  spaced(ctx, 1.5);
  ctx.fillText((lens ? t("share.lens", { name: lensName(lens) }) : t("lens.terrain")).toUpperCase(), mx + 50, cy - 8);
  spaced(ctx, 0);
  const ramp = lensRamp(lens);
  if (ramp?.length) {
    const rx = mx + 50, ry = cy + 4, rw = 330, rh = 12;
    const rg = ctx.createLinearGradient(rx, 0, rx + rw, 0);
    const stops = lens.format === "category" ? ramp : rampHexStops(ramp);
    stops.forEach((c, i) => rg.addColorStop(i / (stops.length - 1), c));
    ctx.fillStyle = SLATE_LIGHT;
    ctx.fillRect(rx - 1, ry - 1, rw + 2, rh + 2);
    ctx.fillStyle = rg;
    ctx.fillRect(rx, ry, rw, rh);
    ctx.font = `14px ${SANS}`;
    ctx.fillStyle = GROUND;
    ctx.textAlign = "left";
    ctx.fillText("≤ " + info.formatValue(lens, 0), rx, ry + rh + 18);
    ctx.textAlign = "right";
    ctx.fillText("≥ " + info.formatValue(lens, 1), rx + rw, ry + rh + 18);
    ctx.textAlign = "left";
  } else {
    ctx.font = `15px ${SANS}`;
    ctx.fillStyle = SLATE_LIGHT;
    ctx.fillText(t("share.terrainCaption"), mx + 50, cy + 16);
  }

  const rx = IMG_W - 44;
  ctx.textAlign = "right";
  const sel = info.selection;
  if (sel?.name) {
    ctx.font = `13px ${SANS}`;
    ctx.fillStyle = SLATE_LIGHT;
    spaced(ctx, 2);
    ctx.fillText(t(sel.kind === "state" ? "panel.kind.state" : "panel.kind.city").toUpperCase(), rx, cy - 30);
    spaced(ctx, 0);
    ctx.font = `bold 24px ${SERIF}`;
    ctx.fillStyle = WHITE;
    ctx.fillText(fit(ctx, sel.name, 460), rx, cy - 6);
  }
  ctx.font = `14px ${SANS}`;
  ctx.fillStyle = SLATE_LIGHT;
  ctx.fillText(credit(), rx, cy + 20);
  ctx.font = `bold 17px ${SERIF}`;
  ctx.fillStyle = GROUND;
  spaced(ctx, 1);
  ctx.fillText(siteLabel(), rx, cy + 42);
  spaced(ctx, 0);
  ctx.textAlign = "left";

  ctx.strokeStyle = NAVY;
  ctx.lineWidth = 2;
  ctx.strokeRect(1, 1, IMG_W - 2, imgH - 2);
  return cv;
}

function fit(ctx, text, maxW) {
  if (ctx.measureText(text).width <= maxW) return text;
  let t = text;
  while (t.length > 3 && ctx.measureText(t + "…").width > maxW) t = t.slice(0, -1);
  return t + "…";
}

const BRAND = {
  box: [115.57, 110.5], stroke: 2.08, hex: SLATE_DEEP, center: NAVY, white: WHITE, red: RED, edge: NAVY,
  centre: "57.78,35.31 75.10,45.31 75.10,65.31 57.78,75.31 40.46,65.31 40.46,45.31",
  hexes: ["97.20,35.31 114.53,45.31 114.53,65.31 97.20,75.31 79.88,65.31 79.88,45.31", "77.49,69.46 94.81,79.46 94.81,99.46 77.49,109.46 60.17,99.46 60.17,79.46",
    "38.07,69.46 55.39,79.46 55.39,99.46 38.07,109.46 20.75,99.46 20.75,79.46", "18.36,35.31 35.68,45.31 35.68,65.31 18.36,75.31 1.04,65.31 1.04,45.31",
    "38.07,1.04 55.39,11.04 55.39,31.04 38.07,41.04 20.75,31.04 20.75,11.04"],
  flagWhite: "77.49,1.04 94.81,11.04 94.81,21.04 60.17,21.04 60.17,11.04",
  flagRed: "60.17,21.04 94.81,21.04 94.81,31.04 77.49,41.04 60.17,31.04",
  flagEdge: "77.49,1.04 94.81,11.04 94.81,31.04 77.49,41.04 60.17,31.04 60.17,11.04",
};

function brandPath(ctx, pts) {
  ctx.beginPath();
  pts.split(" ").forEach((p, i) => { const [x, y] = p.split(",").map(Number); ctx[i ? "lineTo" : "moveTo"](x, y); });
  ctx.closePath();
}

function brandMark(ctx, x, cy, h) {
  const pad = Math.round(h * 0.16), s = h / BRAND.box[1], w = BRAND.box[0] * s;
  ctx.save();
  ctx.fillStyle = GROUND;
  ctx.beginPath();
  ctx.roundRect(x, cy - h / 2 - pad, w + 2 * pad, h + 2 * pad, pad * 1.4);
  ctx.fill();
  ctx.translate(x + pad, cy - h / 2);
  ctx.scale(s, s);
  ctx.lineJoin = "round";
  ctx.lineWidth = BRAND.stroke;
  const solid = (pts, c) => { brandPath(ctx, pts); ctx.fillStyle = ctx.strokeStyle = c; ctx.fill(); ctx.stroke(); };
  solid(BRAND.centre, BRAND.center);
  for (const h6 of BRAND.hexes) solid(h6, BRAND.hex);
  brandPath(ctx, BRAND.flagWhite); ctx.fillStyle = BRAND.white; ctx.fill();
  brandPath(ctx, BRAND.flagRed); ctx.fillStyle = BRAND.red; ctx.fill();
  brandPath(ctx, BRAND.flagEdge); ctx.strokeStyle = BRAND.edge; ctx.stroke();
  ctx.restore();
  return w + 2 * pad;
}

export function initShare(opts) {
  const btn = opts.button;
  const pop = document.getElementById("share-pop");
  if (!btn || !pop) return { close() {}, get isOpen() { return false; } };
  let restore = null;

  pop.innerHTML = `
    <div class="sp-title">${esc(t("share.title"))}</div>
    <button class="sp-item" data-act="card" hidden>${icon("people", "▣", { size: 16 })}<span>${esc(t("card.button"))}</span></button>
    <button class="sp-item" data-act="copy">${icon("share", "🔗", { size: 16 })}<span>${esc(t("share.copy"))}</span></button>
    <button class="sp-item" data-act="image">${icon("terrain", "🖼️", { size: 16 })}<span>${esc(t("share.image"))} <span class="muted">1600×900 PNG</span></span></button>
    <div class="sp-status" role="status" aria-live="polite"></div>
    <input class="sp-url" type="text" readonly hidden aria-label="${esc(t("share.urlLabel"))}">`;
  const status = pop.querySelector(".sp-status");
  const urlBox = pop.querySelector(".sp-url");

  function position() {
    const r = btn.getBoundingClientRect();
    const w = pop.offsetWidth || 250;
    pop.style.top = r.bottom + 8 + "px";
    pop.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, r.right - w)) + "px";
  }
  function open() {
    restore = document.activeElement;
    status.textContent = "";
    urlBox.hidden = true;
    pop.querySelector('[data-act="card"]').hidden = !opts.cardCity?.();
    pop.hidden = false;
    btn.setAttribute("aria-expanded", "true");
    position();
    pop.querySelector(".sp-item:not([hidden])")?.focus();
  }
  function close(restoreFocus = true) {
    if (pop.hidden) return;
    pop.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    if (restoreFocus && restore && document.contains(restore)) restore.focus();
  }
  btn.addEventListener("click", () => (pop.hidden ? open() : close()));
  document.addEventListener("pointerdown", (e) => {
    if (!pop.hidden && !pop.contains(e.target) && !btn.contains(e.target)) close(false);
  });
  window.addEventListener("resize", () => !pop.hidden && position());

  pop.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-act]");
    if (!b) return;
    if (b.dataset.act === "card") {
      const city = opts.cardCity?.();
      close(false);
      if (city) opts.onCard?.(city);
    } else if (b.dataset.act === "copy") {
      emitAction("share", { channel: "copy" });
      opts.beforeCopy?.();
      const link = location.href;
      if (await copyText(link)) {
        status.textContent = t("share.copied");
        opts.onToast?.(t("share.copiedToast"));
      } else {
        status.textContent = t("share.copyManual");
        urlBox.hidden = false;
        urlBox.value = link;
        urlBox.focus();
        urlBox.select();
      }
    } else if (b.dataset.act === "image") {
      emitAction("share", { channel: "image" });
      status.textContent = t("share.drawing");
      await new Promise((r) => setTimeout(r, 30));
      try {
        const cv = composeImage(opts.getInfo());
        const blob = await new Promise((r) => cv.toBlob(r, "image/png"));
        if (!blob) throw new Error("toBlob failed");
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = opts.fileName();
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 4000);
        status.textContent = t("share.saved", { name: a.download });
      } catch (err) {
        console.warn(err);
        status.textContent = t("share.failed");
      }
    }
  });

  return {
    open,
    close,
    get isOpen() { return !pop.hidden; },
  };
}

export { powiatCells as countyCells };
export const CARD_W = 1600;
export const CARD_H = 900;
const FOOT_H = 64;
const MAP_W = 940;
const SERIF_CARD = '"Crimson Pro", Palatino, "Palatino Linotype", "Book Antiqua", Georgia, serif';
const SANS_CARD = '"Source Sans 3", -apple-system, "Segoe UI", system-ui, sans-serif';

export const RANK_INDICATORS = ["median_wage", "price_m2", "gdp_per_capita", "unemployment", "median_age_youngest", "median_age_oldest", "higher_education", "workers_science", "workers_culture", "workers_production", "workers_food", "forest_share", "built_up_share", "farm_size", "growth", "density"];

export function ordinal(n, l = lang()) {
  if (l === "pl") return `${n}.`;
  const m = n % 100, d = n % 10;
  return n + (m >= 11 && m <= 13 ? "th" : d === 1 ? "st" : d === 2 ? "nd" : d === 3 ? "rd" : "th");
}

export const RANK_LINES = 3;
export const RANK_MAX_PLACE = 50;

export function topRanks(city, indicators, n = 380) {
  const kind = city?.powiat_rights ? "city_with_powiat_rights" : "land_powiat";
  const found = [];
  (indicators || []).forEach((ind, order) => {
    if (ind.comparable === false || ind.not_comparable_between?.includes(kind)) return;
    const pos = city?.indicator_ranks?.[ind.id];
    if (!Number.isFinite(pos)) return;
    const value = city?.indicators?.[ind.id];
    if (ind.direction === "desc" && Number.isFinite(value) && value <= 0) return;
    const flag = city.indicator_flags?.[ind.id] || (ind.estimated === true ? "estimated" : null);
    found.push({ key: ind.id, pos, n, flag, order });
  });
  found.sort((a, b) => a.pos - b.pos || a.order - b.order);
  const near = found.filter((r) => r.pos <= RANK_MAX_PLACE);
  return (near.length ? near.slice(0, RANK_LINES) : found.slice(0, 1)).map(({ order, ...r }) => r);
}

export const countyIds = (cities) => (cities || []).filter((c) => c.tier === "city").map((c) => c.id);

const slugsOf = new WeakMap();
function slugFor(data, id) {
  const states = data.world?.states ?? data.w?.raw?.states;
  const list = data.cities;
  if (!states || !list) return null;
  if (!slugsOf.has(list)) slugsOf.set(list, countySlugs(list, states));
  return slugsOf.get(list).get(id) ?? null;
}

const byId = new WeakMap();
function cityIndex(data) {
  if (data.cityById instanceof Map) return data.cityById;
  const list = data.cities || [];
  if (!byId.has(list)) byId.set(list, new Map(list.map((c) => [c.id, c])));
  return byId.get(list);
}

export function countyCardInfo(cityId, data) {
  const idx = cityIndex(data);
  let c = idx.get(String(cityId));
  if (c?.tier === "town" && c.city) c = idx.get(c.city);
  if (!c) return null;
  const rights = !!c.powiat_rights;
  const full = dataText(c, "full") || c.name;
  const cut = full.indexOf(", ");
  const voivodeship = cut >= 0 ? full.slice(cut + 2) : full;
  const official = powiatName(c);

  const stats = [];
  const add = (key, label, value, caption) => stats.push({ key, label, value, caption });
  if (c.population != null) add("pop", rights ? t("stat.population") : t("card.pop.powiat"), int(c.population), levelName(c.level_population || "powiat"));
  if (c.gdp != null) {
    const level = c.gdp_level === "podregion_share" ? t("card.level.podregionShare") : levelName("podregion");
    add("gdp", t("yield.gdp"), (c.gdp_estimated ? "≈ " : "") + money(c.gdp), c.gdp_year ? `${level}, ${c.gdp_year}` : level);
  }
  if (c.median_income != null) add("income", t("stat.income"), zl(c.median_income), levelName("powiat"));
  if (c.unemployment != null) add("unemployment", t("stat.unemployment"), pct(c.unemployment), levelName("powiat"));

  const yields = (data.nation?.yields || []).map((y) => {
    const value = c.yields?.[y.key] ?? null;
    const text = value == null ? "–" : (y.key === "gold" && c.gdp_estimated ? "≈ " : "") + (isPln(y.unit) ? money(value) : compact(value));
    return { key: y.key, label: yieldName(y), value, text, color: y.color, icon: y.icon };
  });

  const indicators = data.nation?.indicators || [];
  const nCities = [...idx.values()].filter((x) => x.tier === "city").length;
  const ranks = topRanks(c, indicators, nCities).map((r) => {
    const phrase = dataText(indicators.find((i) => i.id === r.key), "label");
    const label = r.flag ? t(`card.rankFlag.${r.flag}`, { label: phrase }) : phrase;
    const ord = ordinal(r.pos);
    return { ...r, label, ord, line: t("card.rankLine", { ord, label }) };
  });

  const list = Array.isArray(data.metros) ? data.metros : data.metros?.metros || [];
  const m = c.metro_id ? list.find((x) => x.id === c.metro_id) : null;
  const metro = m ? { id: m.id, name: dataText(m, "name"), population: m.population, n: m.members?.length ?? null } : null;
  const b = data.districts?.cities?.[c.id]?.badge;

  const world = data.world ?? data.w?.raw ?? null;
  return {
    id: c.id, slug: slugFor(data, c.id), name: !rights && official ? official : c.name, kind: rights ? "rights" : "powiat",
    seatLine: !rights && c.seat_name ? t({ seat: "card.seat", largest: "card.largest", gmina: "card.gmina" }[seatKind(c)], { name: c.seat_name }) : null,
    kindLine: rights ? t("card.kind.rights") : null,
    full, voivodeship, capital: !!c.capital, badge: b ? dataText(b, "label") || null : null,
    population: c.population, gdp: c.gdp, gdpEstimated: c.gdp_estimated,
    medianIncome: c.median_income, unemployment: c.unemployment,
    yields, ranks, stats, metro,
    cells: world ? [...new Set([...powiatCells(world, c.id), ...(c.footprint || [])])].sort((a, b) => a - b) : [], seatCell: c.cell ?? null,
    vintage: String(data.nation?.vintage || "").split(";")[0].trim(),
  };
}

export function cardFactsHtml(info) {
  const kind = [info.kindLine || info.seatLine, info.voivodeship].filter(Boolean).join(" · ");
  const ranks = info.ranks.length ? `<h3>${esc(t("card.rankHead", { n: info.ranks[0].n ?? 380 }))}</h3>
    <ol class="cc-ranks">${info.ranks.map((r) => `<li><b>${esc(r.ord)}</b> ${esc(t("card.rankIn", { label: r.label }))}</li>`).join("")}</ol>` : "";
  const stats = info.stats.map((s) => `<div><dt>${esc(s.label)}</dt><dd><b>${esc(s.value)}</b> <small>${esc(s.caption)}</small></dd></div>`).join("");
  return `<p class="cc-kind">${esc(kind)}</p>${ranks}<dl class="cc-stats">${stats}</dl>`;
}

export async function ensureFonts() {
  if (typeof document === "undefined" || !document.fonts) return;
  const sample = "Ąąćęłńóśźż ĄĆĘŁŃÓŚŹŻ 0123456789 ≈";
  try {
    await Promise.all(['600 64px "Crimson Pro"', '700 40px "Crimson Pro"', 'italic 400 20px "Crimson Pro"', '400 18px "Source Sans 3"', '600 18px "Source Sans 3"', '700 18px "Source Sans 3"']
      .map((f) => document.fonts.load(f, sample)));
    await document.fonts.ready;
  } catch {  }
}

export function commonSize(width, texts, maxW, size, min) {
  let px = size;
  while (px > min && texts.some((x) => width(x, px) > maxW)) px -= 1;
  return px;
}

function shrink(ctx, text, maxW, size, weight, family, min = 14) {
  let px = size;
  ctx.font = `${weight} ${px}px ${family}`;
  while (px > min && ctx.measureText(text).width > maxW) { px -= 1; ctx.font = `${weight} ${px}px ${family}`; }
  return fit(ctx, text, maxW);
}

export const SOURCE_IDS = ["pl_prg", "pl_clc", "pl_etopo", "natural_earth", "pl_gus_ludnosc"];

export const CARD_INK = { panel: GROUND, ink: NAVY, accent: SLATE_DEEP, dim: SLATE, footer: NAVY, footerInk: GROUND, footerDim: SLATE_LIGHT };
const { ink: INK, accent: ACCENT, dim: DIM } = CARD_INK;

export function composeCountyCard(info, deps, size = {}) {
  const outW = Math.round(size.w || CARD_W), outH = Math.round(size.h || CARD_H);
  const k = outW / CARD_W;
  const H = outH / k;
  const cv = document.createElement("canvas");
  cv.width = outW;
  cv.height = outH;
  const ctx = cv.getContext("2d");
  ctx.scale(k, k);
  const mapH = H - FOOT_H;
  ctx.fillStyle = NAVY;
  ctx.fillRect(0, 0, CARD_W, H);

  const map = document.createElement("canvas");
  map.width = Math.round(MAP_W * k);
  map.height = Math.round(mapH * k);
  let ok = false;
  try {
    renderCellsFrame(map, deps.w, deps.nation, info.cells, { state: deps.state, app: deps.app, marker: { cell: info.seatCell } });
    ok = true;
  } catch (err) {
    console.warn("card: map render failed", err);
  }
  if (ok) ctx.drawImage(map, 0, 0, MAP_W, mapH);
  else {
    ctx.fillStyle = CARD_INK.footerDim;
    ctx.font = `italic 22px ${SERIF_CARD}`;
    ctx.fillText(t("card.noMap"), 40, 60);
  }

  const px = MAP_W, pw = CARD_W - MAP_W;
  ctx.fillStyle = CARD_INK.panel;
  ctx.fillRect(px, 0, pw, mapH);
  ctx.fillStyle = NAVY;
  ctx.fillRect(px, 0, 3, mapH);

  const x0 = px + 44, x1 = CARD_W - 44, tw = x1 - x0;
  const slack = Math.max(0, mapH - 752) / 3;
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  ctx.fillStyle = ACCENT;
  ctx.font = `600 18px ${SANS_CARD}`;
  spaced(ctx, 3);
  ctx.fillText(fit(ctx, (info.capital ? `${info.voivodeship} · ${t("panel.capital")}` : info.voivodeship).toUpperCase(), tw), x0, 58);
  spaced(ctx, 0);
  ctx.fillStyle = INK;
  ctx.fillText(shrink(ctx, info.name, tw, 70, 600, SERIF_CARD, 36), x0, 130);
  ctx.fillStyle = DIM;
  ctx.font = `400 25px ${SANS_CARD}`;
  const sub = info.seatLine || info.kindLine;
  if (sub) ctx.fillText(fit(ctx, sub, tw), x0, 168);
  if (info.badge) {
    ctx.font = `600 19px ${SANS_CARD}`;
    const bw = Math.min(tw, ctx.measureText(info.badge).width + 34);
    ctx.fillStyle = rgba(SLATE_DEEP, 0.1);
    ctx.strokeStyle = ACCENT;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.roundRect(x0, 184, bw, 34, 17);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = INK;
    ctx.fillText(fit(ctx, info.badge, bw - 30), x0 + 17, 207);
  }
  const rule = ctx.createLinearGradient(x0, 0, x1, 0);
  rule.addColorStop(0, NAVY);
  rule.addColorStop(1, rgba(NAVY, 0));
  ctx.fillStyle = rule;
  ctx.fillRect(x0, 236 + slack / 2, tw, 2);

  const colW = tw / 5, yy = 252 + slack / 2;
  info.yields.forEach((y, i) => {
    const cx = x0 + colW * (i + 0.5);
    drawIcon(ctx, y.icon, cx, yy + 22, 40, { shadow: true });
    ctx.textAlign = "center";
    ctx.fillStyle = INK;
    ctx.fillText(shrink(ctx, y.text, colW - 6, 24, 700, SANS_CARD, 14), cx, yy + 70);
    ctx.fillStyle = DIM;
    ctx.fillText(shrink(ctx, y.label, colW - 4, 17, 400, SANS_CARD, 12), cx, yy + 92);
  });
  ctx.textAlign = "left";
  let y = yy + 104;
  if (info.gdpEstimated) {
    ctx.fillStyle = DIM;
    ctx.font = `italic 400 16px ${SERIF_CARD}`;
    ctx.fillText(fit(ctx, "≈ " + t("stat.gdpEstimated"), tw), x0, y + 12);
  }

  y += 42 + slack;
  ctx.fillStyle = ACCENT;
  ctx.font = `600 16px ${SANS_CARD}`;
  spaced(ctx, 2.5);
  ctx.fillText(fit(ctx, t("card.rankHead", { n: info.ranks[0]?.n ?? 380 }).toUpperCase(), tw), x0, y);
  spaced(ctx, 0);
  y += 10;
  const rankTexts = info.ranks.map((r) => t("card.rankIn", { label: r.label }));
  const rankPx = commonSize((x, px) => { ctx.font = `400 ${px}px ${SANS_CARD}`; return ctx.measureText(x).width; }, rankTexts, tw - 108, 25, 15);
  info.ranks.forEach((r, i) => {
    const ry = y + i * 54;
    ctx.fillStyle = rgba(NAVY, 0.16);
    ctx.fillRect(x0, ry, tw, 1);
    ctx.textAlign = "right";
    ctx.fillStyle = ACCENT;
    ctx.font = `700 44px ${SERIF_CARD}`;
    ctx.fillText(shrink(ctx, r.ord, 84, 44, 700, SERIF_CARD, 26), x0 + 92, ry + 42);
    ctx.textAlign = "left";
    ctx.fillStyle = INK;
    ctx.font = `400 ${rankPx}px ${SANS_CARD}`;
    ctx.fillText(fit(ctx, rankTexts[i], tw - 108), x0 + 108, ry + 36);
  });
  y += info.ranks.length * 54 + 14 + slack;

  const row = ["pop", "income", "unemployment"].map((key) => info.stats.find((s) => s.key === key)).filter(Boolean);
  ctx.fillStyle = rgba(NAVY, 0.16);
  ctx.fillRect(x0, y - 8, tw, 1);
  const cw = tw / Math.max(1, row.length);
  row.forEach((s, i) => {
    const cx = x0 + cw * i;
    ctx.fillStyle = DIM;
    ctx.font = `600 16px ${SANS_CARD}`;
    ctx.fillText(shrink(ctx, s.label, cw - 12, 16, 600, SANS_CARD, 12), cx, y + 22);
    ctx.fillStyle = INK;
    ctx.fillText(shrink(ctx, s.value, cw - 12, 32, 600, SERIF_CARD, 18), cx, y + 60);
    ctx.fillStyle = DIM;
    ctx.font = `italic 400 15px ${SERIF_CARD}`;
    ctx.fillText(fit(ctx, s.caption, cw - 12), cx, y + 82);
  });

  const fy = mapH;
  ctx.fillStyle = CARD_INK.footer;
  ctx.fillRect(0, fy, CARD_W, FOOT_H);
  ctx.fillStyle = SLATE_MID;
  ctx.fillRect(0, fy, CARD_W, 3);
  const cy = fy + FOOT_H / 2 + 2;
  const bw = brandMark(ctx, 28, cy, 36);
  ctx.fillStyle = CARD_INK.footerInk;
  ctx.font = `600 26px ${SERIF_CARD}`;
  spaced(ctx, 4);
  ctx.fillText(t("app.name").toUpperCase(), 28 + bw + 18, cy + 8);
  spaced(ctx, 0);
  ctx.textAlign = "right";
  const addr = SITE_URL.replace(/^https?:\/\//, "").replace(/\/$/, "");
  let rx = CARD_W - 40;
  if (addr) {
    ctx.fillStyle = CARD_INK.footerInk;
    ctx.font = `600 20px ${SERIF_CARD}`;
    spaced(ctx, 1);
    ctx.fillText(addr, rx, cy + 7);
    spaced(ctx, 0);
    rx -= ctx.measureText(addr).width + 36;
  }
  ctx.fillStyle = CARD_INK.footerDim;
  ctx.font = `400 16px ${SANS_CARD}`;
  const sources = [info.vintage, t("card.sourceNames")].filter(Boolean).join(", ");
  ctx.fillText(fit(ctx, t("card.sources", { sources }), rx - 520), rx, cy + 5);
  ctx.textAlign = "left";

  ctx.strokeStyle = NAVY;
  ctx.lineWidth = 2;
  ctx.strokeRect(1, 1, CARD_W - 2, H - 2);
  return cv;
}

export function shareUrl(id, src, { siteUrl = SITE_URL, origin = location.origin, pathname = location.pathname, slug = null, language = lang() } = {}) {
  const q = encodeURIComponent(src);
  if (siteUrl) {
    const site = (/^https?:\/\//.test(siteUrl) ? siteUrl : "https://" + siteUrl).replace(/#.*$/, "").replace(/\/?$/, "/");
    if (slug) return `${site}${language === "en" ? "en/" : ""}powiat/${slug}/?src=${q}`;
    return `${site}p/${encodeURIComponent(id)}/?src=${q}`;
  }
  return `${(origin + pathname).replace(/#.*$/, "")}#card=${encodeURIComponent(id)}&src=${q}`;
}

export function shareLead(info) {
  const rank = info.ranks[0]?.line;
  return rank ? t("card.shareLead", { name: info.name, rank }) : t("card.shareLeadNoRank", { name: info.name });
}
export const shareText = (info, url) => `${shareLead(info)} ${url}`;

const mapLoads = (app) => Promise.all([app.w?.reliefLoad, app.w?.extrasLoad].filter(Boolean));

async function cardData(app) {
  const [metros, districts] = await Promise.all(["metros", "districts"].map((n) => Promise.resolve(app.loadData?.(n)).catch(() => null)));
  return { cities: app.data.cities, nation: app.data.nation, metros, districts, world: app.w.raw };
}

export const JPEG_MAX_BYTES = 250000;
export const JPEG_QUALITY = 0.86;

export async function fitJpeg(encode, { quality = JPEG_QUALITY, maxBytes = JPEG_MAX_BYTES, min = 0.5, step = 0.04 } = {}) {
  let q = quality, blob = await encode(q);
  while (blob.size > maxBytes && q - step >= min - 1e-9) {
    q = Math.max(min, +(q - step).toFixed(3));
    blob = await encode(q);
  }
  return { blob, quality: q };
}

const toDataUrl = (blob) => new Promise((res, rej) => {
  const r = new FileReader();
  r.onload = () => res(r.result);
  r.onerror = () => rej(r.error);
  r.readAsDataURL(blob);
});

async function canvasImage(cv, opts) {
  const as = opts.as === "dataurl" ? "dataurl" : "blob";
  let blob;
  if (opts.type === "jpeg") {
    const encode = (q) => new Promise((r) => cv.toBlob(r, "image/jpeg", q));
    ({ blob } = await fitJpeg(encode, { quality: opts.quality ?? JPEG_QUALITY, maxBytes: opts.maxBytes === 0 ? Infinity : opts.maxBytes ?? JPEG_MAX_BYTES }));
  } else blob = await new Promise((r) => cv.toBlob(r, "image/png"));
  return as === "dataurl" ? toDataUrl(blob) : blob;
}

export async function renderCard(cityId, opts = {}, app = globalThis.__app) {
  await ensureFonts();
  await mapLoads(app);
  const info = countyCardInfo(cityId, await cardData(app));
  if (!info) return null;
  const cv = composeCountyCard(info, { w: app.w, nation: app.data.nation, app, state: app.state }, { w: opts.w || 1200, h: opts.h || 630 });
  return canvasImage(cv, opts);
}

export const renderCardPng = (cityId, opts = {}, app) => renderCard(cityId, { ...opts, type: "png" }, app);

export async function renderHomeCard(opts = {}, app = globalThis.__app) {
  await ensureFonts();
  await mapLoads(app);
  const W = opts.w || 1200, H = opts.h || 630, PW = Math.round(W * 0.4);
  const cv = document.createElement("canvas");
  cv.width = W;
  cv.height = H;
  const ctx = cv.getContext("2d");
  ctx.fillStyle = NAVY;
  ctx.fillRect(0, 0, W, H);
  const raw = app.w.raw;
  const map = document.createElement("canvas");
  map.width = W;
  map.height = H;
  const s = Math.min((W - PW) / raw.width, H / raw.height) * 0.97;
  const state = { ...app.state, lens: null, showResources: false, resourceFilter: null, selectedCity: null, selectedState: null, selectedCell: null, highlight: null, hoverCell: -1 };
  const cam = new Camera(raw.width, raw.height);
  cam.resize(map.width, map.height);
  renderToCanvas(map, cam, app.w, state, app.data.nation, { banners: opts.banners ?? false, overlay: false, dpr: 1, scale: s, x: -30 + W / 2 / s, y: raw.height / 2, app });
  ctx.drawImage(map, 0, 0);

  ctx.save();
  ctx.translate(W - PW, 0);
  ctx.fillStyle = NAVY;
  ctx.fillRect(0, 0, PW, H);
  ctx.fillStyle = SLATE_MID;
  ctx.fillRect(0, 0, 3, H);
  const x0 = 44, tw = PW - 44 - 40;
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  brandMark(ctx, x0, 96, 52);
  ctx.fillStyle = GROUND;
  const title = t("app.name");
  const words = title.split(" ");
  const lines = words.length > 1 ? [words[0], words.slice(1).join(" ")] : [title];
  lines.forEach((ln, i) => { ctx.fillText(shrink(ctx, ln, tw, 76, 600, SERIF_CARD, 40), x0, 218 + i * 78); });
  const ruleY = 218 + (lines.length - 1) * 78 + 34;
  const rule = ctx.createLinearGradient(x0, 0, x0 + tw, 0);
  rule.addColorStop(0, SLATE_LIGHT);
  rule.addColorStop(1, rgba(SLATE_LIGHT, 0));
  ctx.fillStyle = rule;
  ctx.fillRect(x0, ruleY, tw, 2);
  ctx.fillStyle = SLATE_LIGHT;
  ctx.font = `400 27px ${SANS_CARD}`;
  let y = ruleY + 46;
  let line = "";
  for (const word of t("app.tagline").split(" ")) {
    const next = line ? line + " " + word : word;
    if (ctx.measureText(next).width > tw && line) { ctx.fillText(line, x0, y); y += 38; line = word; } else line = next;
  }
  if (line) ctx.fillText(line, x0, y);
  ctx.restore();
  ctx.strokeStyle = NAVY;
  ctx.lineWidth = 2;
  ctx.strokeRect(1, 1, W - 2, H - 2);
  return canvasImage(cv, opts);
}

const slug = slugify;

export async function openCountyCard(app, cityOrId) {
  const id = typeof cityOrId === "object" ? cityOrId?.id : cityOrId;
  if (!id || document.querySelector(".cc-back")) return null;
  const restore = document.activeElement;
  const back = document.createElement("div");
  back.className = "cc-back";
  const canShareApi = typeof navigator !== "undefined" && typeof navigator.share === "function";
  const canView = () => typeof app?.cityView?.open === "function" && !(app.mode === "city" && app.cityView.city?.id === id);
  back.innerHTML = `<div class="cc-box" role="dialog" aria-modal="true" aria-labelledby="cc-title">
    <div class="cc-head"><b id="cc-title"></b><button type="button" class="btn cc-view" data-act="view"${canView() ? "" : " hidden"}>${esc(t("card.openView"))}</button><button type="button" class="btn cc-close" data-act="close" aria-label="${esc(t("card.close"))} (Esc)" title="${esc(t("card.close"))} (Esc)">${icon("close", "✕", { size: 13 })}<span>${esc(t("card.close"))}</span><kbd aria-hidden="true">Esc</kbd></button></div>
    <div class="cc-facts"></div>
    <div class="cc-img"></div>
    <div class="cc-bar">
      <textarea class="cc-text" rows="3" readonly hidden aria-label="${esc(t("card.shareLabel"))}"></textarea>
      <button class="btn" data-act="download">${esc(t("card.download"))}</button>
      <button class="btn" data-act="copy">${esc(t("card.copy"))}</button>
      <button class="btn" data-act="x">${esc(t("card.shareX"))}</button>
      <button class="btn" data-act="linkedin">${esc(t("card.shareLinkedIn"))}</button>
      ${canShareApi ? `<button class="btn" data-act="native">${esc(t("card.shareNative"))}</button>` : ""}
      <span class="cc-status" role="status" aria-live="polite">${esc(t("card.drawing"))}</span></div></div>`;
  document.body.appendChild(back);
  const status = back.querySelector(".cc-status"), box = back.querySelector(".cc-text");
  const viewBtn = back.querySelector(".cc-view");
  const showView = () => { viewBtn.hidden = !canView(); };
  app?.on?.("extensions", showView);
  const close = () => {
    back.remove();
    app?.off?.("extensions", showView);
    document.removeEventListener("keydown", onKey, true);
    if (restore && document.contains(restore)) restore.focus?.();
  };
  const onKey = (e) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); }
    if (e.key !== "Tab") return;
    const f = [...back.querySelectorAll("button, a[href], textarea")].filter((x) => x.offsetParent);
    const first = f[0], last = f[f.length - 1], at = document.activeElement;
    if (!first) return;
    if (e.shiftKey ? at === first || !back.contains(at) : at === last || !back.contains(at)) { e.preventDefault(); (e.shiftKey ? last : first).focus(); }
  };
  document.addEventListener("keydown", onKey, true);
  back.addEventListener("pointerdown", (e) => { if (e.target === back) close(); });
  back.querySelector('[data-act="close"]').focus();

  let canvas = null, info = null, pngBlob = null;
  const fileName = () => `hexa-poland-powiat-${slug(info.name)}.png`;
  const png = async () => {
    const blob = pngBlob || (await new Promise((r) => canvas.toBlob(r, "image/png")));
    if (!blob) throw new Error("toBlob failed");
    return blob;
  };
  const openWindow = (u) => window.open(u, "_blank", "noopener,noreferrer");
  back.addEventListener("click", async (e) => {
    const act = e.target.closest("[data-act]")?.dataset.act;
    if (act === "close") close();
    else if (act === "view" && canView()) { close(); app.cityView.open(app.cityById?.get(id) || id); }
    else if (!info) return;
    else if (act === "copy") {
      emitAction("share", { channel: "card-copy" });
      box.value = shareText(info, shareUrl(info.id, "copy", { slug: info.slug }));
      box.hidden = false;
      if (await copyText(box.value)) status.textContent = t("card.copied");
      else { status.textContent = t("card.copyManual"); box.focus(); }
      box.select();
    } else if (act === "x") {
      emitAction("share", { channel: "x" });
      status.textContent = "";
      openWindow(`https://twitter.com/intent/tweet?text=${encodeURIComponent(shareLead(info))}&url=${encodeURIComponent(shareUrl(info.id, "x", { slug: info.slug }))}`);
    } else if (act === "linkedin") {
      emitAction("share", { channel: "linkedin" });
      status.textContent = "";
      openWindow(`https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(shareUrl(info.id, "linkedin", { slug: info.slug }))}`);
    } else if (act === "native" && canvas) {
      emitAction("share", { channel: "native" });
      try {
        const url = shareUrl(info.id, "share", { slug: info.slug });
        const data = { title: info.name, text: shareLead(info), url };
        const file = new File([pngBlob || (await png())], fileName(), { type: "image/png" });
        if (navigator.canShare?.({ files: [file] })) { data.files = [file]; data.text = shareText(info, url); delete data.url; }
        await navigator.share(data);
      } catch (err) {
        if (err?.name !== "AbortError") { console.warn(err); status.textContent = t("card.failed"); }
      }
    } else if (act === "download" && canvas) {
      emitAction("share", { channel: "download" });
      try {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(await png());
        a.download = fileName();
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 4000);
        status.textContent = t("card.saved", { name: a.download });
      } catch (err) {
        console.warn(err);
        status.textContent = t("card.failed");
      }
    }
  });
  try {
    await ensureFonts();
    await mapLoads(app);
    info = countyCardInfo(id, await cardData(app));
    if (!info) {
      status.textContent = t("card.noData");
      back.querySelectorAll('[data-act]:not([data-act="close"])').forEach((b) => { b.hidden = true; });
      return { close };
    }
    emitAction("powiat-card", { id });
    canvas = composeCountyCard(info, { w: app.w, nation: app.data.nation, app, state: app.state });
    back.querySelector(".cc-head b").textContent = t("card.dialog", { name: info.name });
    back.querySelector(".cc-facts").innerHTML = cardFactsHtml(info);
    back.querySelector(".cc-img").appendChild(canvas);
    status.textContent = "";
    if (canShareApi) pngBlob = await new Promise((r) => canvas.toBlob(r, "image/png"));
  } catch (err) {
    console.warn(err);
    status.textContent = t("card.failed");
    return { close };
  }
  return { close, canvas, info };
}
