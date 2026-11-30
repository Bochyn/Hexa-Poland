import { prepareWorld, applyLens } from "../js/world.js";
import { resolveTables, COVER } from "../js/terrain.js";
import { STATE_PALETTE } from "../js/color.js";
import { drawStatic } from "../js/render/map.js";
import { drawCityTile, cityTileVisible, cityIsDot, cityClass } from "../js/render/art/city.js";
import { lodFor } from "../js/render/art/lod.js";
import { drawIcon, ICON_IDS, ALIASES } from "../js/icons.js";
import { drawBanners } from "../js/render/banners.js";
import { drawPort, drawAirport } from "../js/render/art/improvements.js";
import { drawFort, drawWonder, drawPlaque, WONDER_MOTIFS, MOTIF_LABELS, SIGNATURE_MOTIFS } from "../js/render/art/sites.js";
import { drawCitizen, citizenSVG, CITIZEN_KINDS, CITIZEN_ROWS } from "../js/render/art/people.js";
import { createModel, SITE_RULES } from "../js/ext/layers/model.js";
import { makeLayers } from "../js/ext/layers/layers.js";

const R = 25;
const TIERS = [8, 14, 28, 60];
const DPR = Math.min(2, window.devicePixelRatio || 1);
const opts = { outline: false, lodLabels: true };
const LABEL = "600 11px -apple-system, system-ui, sans-serif";
const SERIF = '12px "Palatino Linotype", Palatino, Georgia, serif';
const inkColor = () => getComputedStyle(document.body).getPropertyValue("--ink").trim() || "#efe4c6";
const dimColor = () => getComputedStyle(document.body).getPropertyValue("--ink-dim").trim() || "#b9ab88";

function makeCanvas(host, cssW, cssH) {
  const cv = document.createElement("canvas");
  cv.width = Math.ceil(cssW * DPR);
  cv.height = Math.ceil(cssH * DPR);
  cv.style.width = `${cssW}px`;
  cv.style.height = `${cssH}px`;
  const wrap = document.createElement("div");
  wrap.className = "scroll";
  wrap.appendChild(cv);
  host.appendChild(wrap);
  const ctx = cv.getContext("2d");
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  return ctx;
}

function section(id, title, text) {
  const s = document.createElement("section");
  s.id = id;
  s.innerHTML = `<h2>${title}</h2>${text ? `<p>${text}</p>` : ""}`;
  document.getElementById("gallery").appendChild(s);
  return s;
}

function tierBlock(host, title, note = "") {
  const d = document.createElement("div");
  d.className = "tier";
  d.innerHTML = `<h3>${title}${note ? `<span class="muted">${note}</span>` : ""}</h3>`;
  host.appendChild(d);
  return d;
}

const tierName = (Rpx) => `${lodFor(Rpx)} · R ${Rpx}px`;

function text(ctx, str, x, y, { font = LABEL, color = inkColor(), align = "center", base = "middle" } = {}) {
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  ctx.font = font;
  ctx.fillStyle = color;
  ctx.textAlign = align;
  ctx.textBaseline = base;
  ctx.fillText(str, x, y);
}

function worldAt(ctx, px, py, wx, wy, s) {
  ctx.setTransform(DPR * s, 0, 0, DPR * s, DPR * (px - wx * s), DPR * (py - wy * s));
}

function synthWorld(cols, rows, cell, { rivers = [], states = 2 } = {}) {
  const n = cols * rows;
  const W = Math.sqrt(3) * R, H = 1.5 * R;
  const keys = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"];
  const world = {
    version: 2, grid: { radius: R, cols, rows }, width: cols * W + W / 2, height: (rows - 1) * H + 2 * R, margin: 0,
    owner: new Array(n), county: new Array(n).fill(-1), elev: new Array(n), water: new Array(n), relief: new Array(n),
    cover: new Array(n), pct: Object.fromEntries(keys.map((k) => [k, new Array(n).fill(0)])),
    tables: resolveTables(null),
    states: [{ fips: "02", abbr: "DS", name: "dolnośląskie" }, { fips: "14", abbr: "MZ", name: "mazowieckie" }].slice(0, states),
    counties: [], rivers,
  };
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const i = r * cols + c;
      const d = cell(c, r);
      world.owner[i] = d.owner ?? 0;
      world.water[i] = d.water ?? 0;
      world.relief[i] = d.water ? 0 : d.relief ?? 0;
      world.cover[i] = d.water ? 0 : d.cover ?? 0;
      world.elev[i] = d.elev ?? 200;
      for (const [k, v] of Object.entries(d.pct || {})) world.pct[k][i] = v;
    }
  }
  return world;
}

function sceneWorld() {
  const cols = 26, rows = 16;
  const cityCells = new Map([[11 * cols + 8, 5.2e6], [8 * cols + 14, 3.1e5], [12 * cols + 19, 6.3e6], [4 * cols + 9, 7e4]]);
  const lake = new Set([6 * cols + 10, 6 * cols + 11, 7 * cols + 10, 5 * cols + 11]);
  const urban = new Set([10 * cols + 8, 11 * cols + 7, 11 * cols + 9, 12 * cols + 8, 12 * cols + 7, 11 * cols + 19, 12 * cols + 20]);
  const world = synthWorld(cols, rows, (c, r) => {
    const i = r * cols + c;
    if (c <= 3) return { owner: -1, water: 1, elev: -3600 + c * 900 };
    if (c === 4 || (c === 5 && (r < 4 || r > 13))) return { owner: -1, water: 2, elev: -60 };
    if (r <= 1) return { owner: -2, cover: 0, relief: c > 20 ? 2 : 0, elev: c > 20 ? 1800 : 300 };
    if (lake.has(i)) return { owner: 0, water: 3, elev: -20 };
    const owner = c < 16 ? 0 : 1;
    const base = { owner, relief: 0, elev: 200 + c * 40 };
    if (urban.has(i)) return { ...base, cover: COVER.URBAN, pct: { developed: 70, grass: 20 } };
    if (cityCells.has(i)) return { ...base, cover: COVER.URBAN, pct: { developed: 80 } };
    if (c <= 6) return { ...base, cover: COVER.WETLAND, pct: { wetland: 70, forest: 20 } };
    if (c <= 8) return { ...base, cover: COVER.CROP, pct: { crop: 80 } };
    if (c === 9) return { ...base, cover: COVER.PASTURE, pct: { pasture: 70, forest: 20 } };
    if (c <= 11) return { ...base, cover: r % 3 ? COVER.DECIDUOUS : COVER.MIXED, pct: { forest: 85 } };
    if (c <= 13) return { ...base, cover: COVER.GRASS, pct: { grass: 80 } };
    if (c <= 15) return { ...base, cover: COVER.SCRUB, pct: { shrub: 80 }, elev: 900 };
    if (c <= 17) return { ...base, cover: r % 4 ? COVER.SCRUB : COVER.BARREN, pct: { shrub: 50 }, relief: r % 2, elev: 1200 };
    if (c <= 21) return { ...base, cover: COVER.EVERGREEN, pct: { forest: 85 }, relief: c >= 20 ? 1 : 0, elev: 1400 + (c - 18) * 200 };
    if (c <= 23) return { ...base, cover: COVER.EVERGREEN, pct: { forest: 50 }, relief: 2, elev: 2300 };
    return { ...base, cover: r < 8 ? COVER.ICE : COVER.BARREN, relief: 3, elev: 3400 };
  });
  const g = { W: Math.sqrt(3) * R, H: 1.5 * R };
  const at = (c, r) => [g.W * (c + 0.5 * (r & 1)), g.H * r];
  world.rivers = [
    { name: "Wisła", rank: 2, pts: [...at(22.6, 2), ...at(20, 4.2), ...at(17, 5.6), ...at(14, 6.4), ...at(11.5, 6.4)] },
    { name: "Warta", rank: 3, pts: [...at(10, 7.4), ...at(8.4, 8.8), ...at(6.5, 9.4), ...at(4.6, 9.8)] },
    { name: "Bóbr", rank: 6, pts: [...at(16.4, 12.6), ...at(14, 11), ...at(13, 8.6)] },
  ];
  const cities = [...cityCells].map(([cell, population], k) => ({
    id: `9000${k}`, name: ["Gdańsk", "Łódź", "Warszawa", "Sosnowiec"][k], cell, population, capital: k === 2,
  }));
  const w = prepareWorld(world, cities);
  applyLens(w, null);
  return w;
}

function renderScene() {
  const sec = section("scene", "Landscape",
    "A synthetic map drawn by <code>render/map.js drawStatic()</code> exactly as the app draws the real one: ocean, coast, a lake, " +
    "rivers, two states with their border bands, foreign land in the north, urban fringe and four cities (one is the capital). " +
    "Edge fog is off.");
  const w = sceneWorld();
  const W = w.raw.width, H = w.raw.height;
  for (const Rpx of TIERS) {
    const s = Rpx / R;
    const crop = Rpx >= 44 ? { x0: W * 0.18, y0: H * 0.18, x1: W * 0.68, y1: H * 0.92 } : { x0: 0, y0: 0, x1: W, y1: H };
    const cssW = Math.ceil((crop.x1 - crop.x0) * s), cssH = Math.ceil((crop.y1 - crop.y0) * s);
    const ctx = makeCanvas(tierBlock(sec, tierName(Rpx), Rpx >= 44 ? "centre crop" : ""), cssW, cssH);
    drawStatic(ctx, { ...crop, s, dpr: DPR, cssW, cssH }, w, { lens: null, showResources: false, edgeFog: false, labels: true });
    if (opts.outline) {
      ctx.setTransform(DPR * s, 0, 0, DPR * s, -crop.x0 * DPR * s, -crop.y0 * DPR * s);
      ctx.beginPath();
      for (let i = 0; i < w.grid.size; i++) {
        const x = w.grid.cx(i), y = w.grid.cy(i);
        ctx.moveTo(x + w.grid.corners[0][0], y + w.grid.corners[0][1]);
        for (let k = 1; k < 6; k++) ctx.lineTo(x + w.grid.corners[k][0], y + w.grid.corners[k][1]);
        ctx.closePath();
      }
      ctx.strokeStyle = "rgba(255,240,200,.35)";
      ctx.lineWidth = 1 / s;
      ctx.stroke();
    }
  }
}

function renderCities() {
  const sec = section("cities", "City tiles",
    "<code>render/art/city.js drawCityTile()</code> on a grassland hex, by population, plus the national capital. " +
    "At small zoom a city is a dot (<code>cityIsDot</code>) or hidden (<code>cityTileVisible</code>).");
  const pops = [8e4, 2.5e5, 8e5, 3e6, 2e7];
  const specs = pops.map((p, k) => ({ id: `c${k}`, name: `${p}`, population: p, capital: false, label: `${cityClass(p).id} · ${fmtPop(p)}` }));
  specs.push({ id: "cap", name: "Warszawa", population: 6.3e6, capital: true, label: "Warszawa (6,3 mln)" });
  const grass = "rgb(150,170,92)";
  for (const Rpx of TIERS) {
    const s = Rpx / R;
    const colW = Math.max(Math.sqrt(3) * Rpx + 40, 110), rowH = Math.max(2 * Rpx + 34, 60);
    const cssW = colW * specs.length + 10, cssH = rowH + 26;
    const ctx = makeCanvas(tierBlock(sec, tierName(Rpx)), cssW, cssH);
    specs.forEach((city, k) => {
      const px = colW * (k + 0.5), py = 22 + rowH / 2;
      text(ctx, city.label, px, 10, { color: dimColor() });
      worldAt(ctx, px, py, 0, 0, s);
      ctx.beginPath();
      for (let j = 0; j < 6; j++) {
        const a = ((60 * j - 30) * Math.PI) / 180;
        const x = R * Math.cos(a), y = R * Math.sin(a);
        j ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
      }
      ctx.closePath();
      ctx.fillStyle = grass;
      ctx.fill();
      ctx.strokeStyle = opts.outline ? "rgba(255,240,200,.5)" : "rgba(0,0,0,.2)";
      ctx.lineWidth = 1 / s;
      ctx.stroke();
      if (!cityTileVisible(city, Rpx)) {
        text(ctx, "hidden", px, py, { color: "rgba(30,20,10,.7)" });
        return;
      }
      worldAt(ctx, px, py, 0, 0, s);
      drawCityTile(ctx, city, 0, 0, R, { Rpx, s, lod: lodFor(Rpx), stateColor: STATE_PALETTE[k % STATE_PALETTE.length], seed: 1000 + k * 37 });
      if (opts.lodLabels) text(ctx, cityIsDot(city, Rpx) ? "dot" : "tile", px, py + rowH / 2 - 2, { color: dimColor(), font: "10px -apple-system, system-ui, sans-serif" });
    });
  }
}

const fmtPop = (p) => (p >= 1e6 ? `${p / 1e6}M` : `${p / 1e3}K`);

function renderIcons() {
  const ids = ICON_IDS.filter((id) => !(id in ALIASES)).sort();
  const sec = section("icons", `Icons (${ids.length})`,
    "Every icon in <code>icons.js</code> as drawn on the map by <code>drawIcon()</code>: medallions at 14, 20 and 32 px, then the bare glyph at 32 px. " +
    "Aliases are left out.");
  const cellW = 150, cellH = 64, perRow = Math.max(1, Math.floor((Math.min(window.innerWidth, 1800) - 60) / cellW));
  const rows = Math.ceil(ids.length / perRow);
  const ctx = makeCanvas(sec, cellW * perRow + 10, rows * cellH + 10);
  ids.forEach((id, k) => {
    const x = (k % perRow) * cellW + 8, y = Math.floor(k / perRow) * cellH + 6;
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    let cx = x + 10;
    for (const size of [14, 20, 32]) {
      drawIcon(ctx, id, cx, y + 22, size);
      cx += size + 8;
    }
    drawIcon(ctx, id, cx + 12, y + 22, 32, { medallion: false, color: "#f8f0d8" });
    text(ctx, id, x + cellW / 2 - 8, y + 50, { color: dimColor(), font: "10.5px ui-monospace, Menlo, monospace" });
  });
  const pipIds = ["r-nuclear", "r-wind", "r-solar", "r-coal_mine", "r-oil"].filter((id) => ICON_IDS.includes(id));
  if (pipIds.length) {
    const c2 = makeCanvas(tierBlock(sec, "value pips (1–5) at 24 px"), 5 * 44 * pipIds.length / 2 + 40, 6 + 40 * Math.ceil(pipIds.length / 2));
    c2.setTransform(DPR, 0, 0, DPR, 0, 0);
    pipIds.forEach((id, k) => {
      for (let p = 1; p <= 5; p++) drawIcon(c2, id, 24 + ((k % 2) * 5 + p - 1) * 44, 24 + Math.floor(k / 2) * 40, 24, { pips: p });
    });
  }
}

async function renderBanners() {
  const sec = section("banners", "City banners",
    "<code>render/banners.js drawBanners()</code> with real cities: short and long names, with and without a growth figure, " +
    "the capital and a selected city; first as seen zoomed out (name plate), then zoomed in (with the yield strip).");
  let cities, nation;
  try {
    [cities, nation] = await Promise.all(["cities", "nation"].map((n) => fetch(`../data/${n}.json`).then((r) => {
      if (!r.ok) throw new Error(`data/${n}.json: HTTP ${r.status}`);
      return r.json();
    })));
  } catch (err) {
    sec.insertAdjacentHTML("beforeend", `<p class="err">Could not load the data for the banners (${err.message}).</p>`);
    return;
  }
  const big = cities.filter((c) => c.population >= 1e5 && c.cell != null);
  const byLen = [...big].sort((a, b) => a.name.length - b.name.length);
  const pick = [
    { c: byLen[0], note: "short name" },
    { c: byLen[byLen.length - 1], note: "long name" },
    { c: big.find((c) => Number.isFinite(c.growth) && c.growth > 0.05) || big[3], note: "fast growth" },
    { c: big.find((c) => Number.isFinite(c.growth) && c.growth < 0) || big[5], note: "shrinking" },
    { c: { ...big[1], id: `${big[1].id}-nogrowth`, growth: null }, note: "no growth data" },
    { c: cities.find((c) => c.capital) || cities.find((c) => c.id === "47900"), note: "capital" },
    { c: big[0], note: "selected", selected: true },
  ].filter((p) => p.c);
  for (const Rpx of [6, 16, 30]) {
    const colW = Rpx > 24 ? 300 : Rpx < 8 ? 200 : 250, rowH = Rpx > 24 ? 92 : 70;
    const perRow = Math.max(1, Math.floor((Math.min(window.innerWidth, 1800) - 60) / colW));
    const rows = Math.ceil(pick.length / perRow);
    const cssW = colW * Math.min(perRow, pick.length) + 10, cssH = rows * rowH + 10;
    const ctx = makeCanvas(tierBlock(sec, Rpx > 24 ? "zoomed in (R 30px)" : Rpx < 8 ? "national view (R 6px, compact plates)" : "zoomed out (R 16px)"), cssW, cssH);
    const pos = pick.map((p, k) => [colW * ((k % perRow) + 0.5), Math.floor(k / perRow) * rowH + rowH - 18]);
    const list = pick.map((p, k) => ({ ...p.c, cell: k, population: Math.max(p.c.population, 1e5) }));
    const w = {
      grid: { R: Rpx, cx: (i) => pos[i][0], cy: (i) => pos[i][1] },
      raw: { owner: pick.map((_, k) => k % STATE_PALETTE.length) },
      stateColor: STATE_PALETTE, dim: null,
    };
    const cam = { scale: 1, w: cssW, h: cssH, toScreen: (x, y) => [x, y] };
    const selected = list.find((c, k) => pick[k].selected) || null;
    const order = [...list].sort((a, b) => b.population - a.population);
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    drawBanners(ctx, cam, w, { cities: order, selectedCity: selected }, nation.yields, nation);
    pick.forEach((p, k) => {
      text(ctx, p.note, pos[k][0], pos[k][1] + 6, { color: dimColor(), font: "10.5px -apple-system, system-ui, sans-serif" });
    });
  }
}

function sceneLayerData(w) {
  const { grid } = w;
  const cols = grid.cols;
  const at = (r, c) => r * cols + c;
  const site = (cell, o) => ({ cell, x: grid.cx(cell), y: grid.cy(cell), state: "DS", county: null, cbsa: null, ...o });
  const infrastructure = {
    ports: [
      site(at(11, 5), { id: "p1", name: "Port Gdańsk", type: "coastal", rank: 1, tons: 1.6e8, year: 2023 }),
      site(at(8, 10), { id: "p2", name: "Port Elbląg", type: "inland", rank: 30, tons: 9e6, year: 2023 }),
      site(at(6, 14), { id: "p3", name: "Port Płock", type: "inland", rank: 12, tons: 3e7, year: 2023 }),
    ],
    airports: [
      site(at(12, 9), { id: "AAA", name: "Port lotniczy Gdańsk", hub: "L", enplanements: 3e7, year: 2025 }),
      site(at(8, 15), { id: "BBB", name: "Port lotniczy Łódź", hub: "M", enplanements: 5e6, year: 2025 }),
      site(at(4, 10), { id: "CCC", name: "Lotnisko Rzeszów", hub: "N", enplanements: 4e4, year: 2025 }),
      site(at(13, 22), { id: "DDD", name: "Lotnisko Modlin", hub: null, enplanements: null, cargo_lbs: 1e9, year: 2025 }),
    ],
  };
  const inst = (cell, id, component, tier, o = {}) => site(cell, { id, name: id, component, tier, status: "act", joint: false, area_km2: 100, cells: null, ...o });
  const military = {
    components: [],
    installations: [
      inst(at(13, 12), "Fort Alfa", "army", "major"),
      inst(at(10, 5), "Naval Station Bay", "navy", "major", { joint: true }),
      inst(at(6, 18), "Baza lotnicza Beta", "air_force", "major"),
      inst(at(14, 9), "Camp Gamma", "marines", "base"),
      inst(at(9, 20), "Guard Armory", "army_guard", "site"),
      inst(at(13, 16), "Air Guard Station", "air_guard", "base"),
      inst(at(3, 15), "Reserve Center", "army_reserve", "site"),
    ],
    ranges: [{ id: "r1", name: "Poligon doświadczalny", component: "army", area_km2: 4000, state: "MZ",
      cells: [at(4, 20), at(4, 21), at(5, 20), at(5, 21), at(5, 22), at(6, 21), at(6, 22)] }],
  };
  const wonders = {
    rules: [], wonders: [
      site(at(3, 23), { id: "nps-X", name: "Park Narodowy Bieszczady", short: "Bieszczady", kind: "natural", rule: "national_park", rank: 1,
        metrics: {}, cells: [at(2, 23), at(3, 22), at(3, 23), at(4, 23), at(3, 24)] }),
      site(at(12, 19), { id: "univ-1", name: "Uniwersytet Stołeczny", short: "Uniw. Stołeczny", kind: "university", rule: "research_university", rank: 4, metrics: {} }),
      site(at(9, 12), { id: "nhl-1", name: "Stary Pomnik", short: "Stary Pomnik", kind: "landmark", rule: "landmark", rank: 2, metrics: {}, curated: true }),
    ],
  };
  return { infrastructure, military, wonders };
}

function renderLayers() {
  const sec = section("layers", "Map layers",
    "The static map layers (<code>ext/layers/layers.js</code> over <code>render/art/improvements.js</code> and " +
    "<code>render/art/sites.js</code>) on the synthetic landscape with made-up data: ports, " +
    "airports, forts by component, a restricted range (red hatching), a park with protected land and the three wonder " +
    "kinds with plaques (from R 30px). Hubs start at R 10px. Roads and rail are <code>render/roads.js</code>.");
  const w = sceneWorld();
  const model = createModel(w);
  for (const [name, data] of Object.entries(sceneLayerData(w))) model.setData(name, data);
  const on = { hubs: true, military: true, wonders: true };
  const layers = makeLayers(model, on);
  const W = w.raw.width, H = w.raw.height;
  for (const Rpx of TIERS) {
    const s = Rpx / R;
    const crop = Rpx >= 44 ? { x0: W * 0.12, y0: H * 0.3, x1: W * 0.62, y1: H * 0.98 } : { x0: 0, y0: 0, x1: W, y1: H };
    const cssW = Math.ceil((crop.x1 - crop.x0) * s), cssH = Math.ceil((crop.y1 - crop.y0) * s);
    const ctx = makeCanvas(tierBlock(sec, tierName(Rpx), Rpx >= 44 ? "centre crop" : ""), cssW, cssH);
    const T = {};
    drawStatic(ctx, { ...crop, s, dpr: DPR, cssW, cssH }, w, { lens: null, showResources: false, edgeFog: false, labels: true, layers, timings: T });
    const ms = Object.entries(T).filter(([k]) => k.startsWith("layer:")).map(([k, v]) => `${k.slice(6)} ${v.toFixed(1)}`).join(" · ");
    ctx.canvas.title = `layer ms (first paint, includes sprite painting): ${ms}`;
  }
}

function renderSites() {
  const sec = section("sites", "Sites",
    "Every site glyph at the four zoom tiers, at the size the map uses (<code>ext/layers/model.js SITE_RULES</code>): " +
    "forts by component and tier (<code>render/art/sites.js drawFort</code>; a gold ring = joint base, greyed = caretaker " +
    "status), wonders by kind and motif (each wonder's motif is set by its id; gold star = top three of its rule), ports by tonnage tier, airports by hub " +
    "class, and a plaque.");
  const grass = "rgb(150,170,92)";
  const groups = [
    { name: "Forts", items: [
      ...["army", "navy", "air", "marines"].flatMap((k) => ["major", "base"].map((t) => ({ label: `${k} ${t}`, kind: "fort", f: k, tier: t }))),
      { label: "navy inland", kind: "fort", f: "navy", tier: "base", coastal: false },
      { label: "naval air station", kind: "fort", f: "navy", tier: "major", airfield: true },
      { label: "guard site", kind: "fort", f: "guard", tier: "site" }, { label: "air guard", kind: "fort", f: "air_guard", tier: "base" },
      { label: "reserve site", kind: "fort", f: "reserve", tier: "site" }, { label: "joint", kind: "fort", f: "army", tier: "major", joint: true },
      { label: "caretaker", kind: "fort", f: "air", tier: "base", muted: true },
    ] },
    { name: "Wonders", items: [
      ...Object.entries(WONDER_MOTIFS).flatMap(([k, motifs]) =>
        motifs.filter((mo) => k !== "natural" || !["obelisk"].includes(mo)).filter((mo) => k !== "landmark" || !["dam", "obelisk"].includes(mo))
          .map((mo, j) => ({ label: MOTIF_LABELS[mo] || mo, kind: "wonder", w: k, motif: mo, rank: j === 0 ? 1 : 9 }))),
      ...Object.entries(SIGNATURE_MOTIFS).map(([id, mo]) => ({ label: MOTIF_LABELS[mo], kind: "wonder", w: id.startsWith("national") ? "natural" : "landmark", motif: mo, rank: 1 })),
    ] },
    { name: "Ports & airports", items: [
      ...[0, 1, 2].map((t) => ({ label: `port tier ${t}`, kind: "port", tier: t, type: "coastal" })),
      { label: "river port", kind: "port", tier: 2, type: "inland" },
      ...["L", "M", "S", "N", "cargo"].map((h, t) => ({ label: `airport ${h}`, kind: "airport", tier: t })),
    ] },
  ];
  for (const Rpx of TIERS) {
    const block = tierBlock(sec, tierName(Rpx));
    for (const grp of groups) {
      const colW = Math.max(Math.sqrt(3) * Rpx + 26, 84), rowH = Math.max(2.2 * Rpx + 30, 62);
      const perRow = Math.max(1, Math.floor((Math.min(window.innerWidth, 1800) - 60) / colW));
      const rows = Math.ceil(grp.items.length / perRow);
      const ctx = makeCanvas(block, colW * Math.min(perRow, grp.items.length) + 10, rows * rowH + 8);
      const s = Rpx / R;
      grp.items.forEach((it, k) => {
        const px = colW * ((k % perRow) + 0.5), py = Math.floor(k / perRow) * rowH + rowH / 2 + 2;
        worldAt(ctx, px, py, 0, 0, s);
        ctx.beginPath();
        for (let j = 0; j < 6; j++) {
          const a = ((60 * j - 30) * Math.PI) / 180;
          j ? ctx.lineTo(R * Math.cos(a), R * Math.sin(a)) : ctx.moveTo(R * Math.cos(a), R * Math.sin(a));
        }
        ctx.closePath();
        ctx.fillStyle = grass;
        ctx.fill();
        ctx.strokeStyle = "rgba(0,0,0,.2)";
        ctx.lineWidth = 1 / s;
        ctx.stroke();
        let px2 = 0;
        if (it.kind === "fort") {
          px2 = SITE_RULES.fort.size(it.tier, Rpx);
          drawFort(ctx, it.f, 0, 0, px2 / s, { tier: it.tier, joint: it.joint, muted: it.muted, coastal: it.coastal !== false, airfield: !!it.airfield });
        } else if (it.kind === "wonder") {
          px2 = SITE_RULES.wonder.size(it.rank, Rpx);
          drawWonder(ctx, it.w, 0, 0, px2 / s, { motif: it.motif, rank: it.rank });
        } else if (it.kind === "port") {
          px2 = SITE_RULES.port.size(it.tier, Rpx);
          drawPort(ctx, 0, 0, px2 / s, { tier: it.tier, type: it.type });
        } else if (it.kind === "airport") {
          px2 = SITE_RULES.airport.size(it.tier, Rpx);
          drawAirport(ctx, 0, 0, px2 / s, { tier: it.tier });
        }
        text(ctx, it.label, px, py + rowH / 2 - 7, { color: dimColor(), font: "10px -apple-system, system-ui, sans-serif" });
      });
    }
  }
  const ctx = makeCanvas(tierBlock(sec, "Plaques", "drawPlaque at scale 1 and 1.2"), 640, 60);
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  drawPlaque(ctx, "Tatrzański Park Narodowy", 110, 8, { kind: "natural" });
  drawPlaque(ctx, "Uniwersytet Jagielloński", 290, 8, { kind: "university", scale: 1.2 });
  drawPlaque(ctx, "Zamek na Wawelu", 450, 8, { kind: "landmark" });
  drawPlaque(ctx, "Twierdza Modlin", 580, 8, { kind: "fort" });
  const big = tierBlock(sec, "Signature wonders", "Wawel, Old Town, Salt mine, Malbork, Centennial Hall, Tatra tarn: 200, 110, 56, 32 and 18 px wide");
  const cx = makeCanvas(big, 6 * 250 + 10, 470);
  Object.entries(SIGNATURE_MOTIFS).forEach(([id, mo], k) => {
    const kind = id.startsWith("national") ? "natural" : "landmark", x0 = k * 250 + 125;
    drawWonder(cx, kind, x0, 160, 200, { motif: mo, rank: 9 });
    [[110, x0 - 62], [56, x0 + 22], [32, x0 + 68], [18, x0 + 98]].forEach(([w, px]) => drawWonder(cx, kind, px, 385, w, { motif: mo, rank: 9 }));
    text(cx, MOTIF_LABELS[mo], x0, 460, { color: dimColor(), font: "11px -apple-system, system-ui, sans-serif" });
  });
}

function renderCitizens() {
  const sec = section("citizens", "Citizens",
    "<code>render/art/people.js</code>: every citizen kind of citizens.json, by row, drawn by <code>drawCitizen()</code> on canvas at " +
    "16, 24, 40 and 64 px (one neutral skin tone for every figure), then five variants (hair colour and a slight clothing shade only), greyed (<code>dim</code>) and on a disk; the last line is the HTML " +
    "version (<code>citizenSVG()</code>) at 28 px.");
  for (const [row, kinds] of Object.entries(CITIZEN_ROWS)) {
    const block = tierBlock(sec, row);
    const sizes = [16, 24, 40, 64];
    const colW = 210, rowH = 86;
    const perRow = Math.max(1, Math.floor((Math.min(window.innerWidth, 1800) - 60) / colW));
    const rows = Math.ceil(kinds.length / perRow);
    const ctx = makeCanvas(block, colW * Math.min(perRow, kinds.length) + 10, rows * rowH + 6);
    kinds.forEach((kind, k) => {
      const x0 = (k % perRow) * colW + 8, y0 = Math.floor(k / perRow) * rowH + 4;
      ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
      let x = x0;
      for (const sz of sizes) {
        drawCitizen(ctx, kind, x + sz / 2, y0 + 66 - sz / 2, sz);
        x += sz + 4;
      }
      text(ctx, CITIZEN_KINDS[kind].label, x0, y0 + 76, { color: dimColor(), align: "left", font: "10.5px -apple-system, system-ui, sans-serif" });
    });
    const c2 = makeCanvas(block, kinds.length * 7 * 30 + 20, 40);
    c2.setTransform(DPR, 0, 0, DPR, 0, 0);
    kinds.forEach((kind, k) => {
      const bx = 12 + k * 7 * 30;
      for (let v = 0; v < 5; v++) drawCitizen(c2, kind, bx + v * 26, 20, 26, { variant: v });
      drawCitizen(c2, kind, bx + 5 * 26 + 4, 20, 26, { variant: 1, dim: true });
      drawCitizen(c2, kind, bx + 6 * 26 + 8, 20, 26, { variant: 2, disk: "#2c3a4a" });
    });
    const html = document.createElement("div");
    html.className = "scroll";
    html.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-top:4px";
    html.innerHTML = kinds.map((kind, k) => citizenSVG(kind, { size: 28, title: CITIZEN_KINDS[kind].label })).join("");
    block.appendChild(html);
  }
}

async function renderAll() {
  const main = document.getElementById("gallery");
  main.innerHTML = '<p class="muted" id="status">Rendering…</p>';
  const t0 = performance.now();
  const steps = [renderScene, renderCities, renderLayers, renderSites, renderCitizens, renderIcons, renderBanners];
  for (const step of steps) {
    try {
      await step();
    } catch (err) {
      console.error(err);
      main.insertAdjacentHTML("beforeend", `<p class="err">${step.name} failed: ${String(err.message || err)}</p>`);
    }
  }
  const st = document.getElementById("status");
  if (st) st.textContent = `Rendered in ${Math.round(performance.now() - t0)} ms · device pixel ratio ${DPR}. Edit render/art/*.js or icons.js and press Reload art.`;
}

const bind = (id, fn) => document.getElementById(id)?.addEventListener("change", (e) => fn(e.target.checked));
bind("opt-outline", (v) => { opts.outline = v; renderAll(); });
bind("opt-light", (v) => { document.body.classList.toggle("light", v); renderAll(); });
bind("opt-lod", (v) => { opts.lodLabels = v; renderAll(); });
document.getElementById("btn-reload")?.addEventListener("click", () => location.reload());
renderAll();
