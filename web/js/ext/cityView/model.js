import { dec } from "../../format.js";
import "./texts.js";
import { t } from "../../i18n.js";
import { industryName } from "../../ui/tx.js";
import { industryIconKey } from "../../ui/infoPanel.js";
import { MAP, SLATE, muted } from "../../palette.js";
import { parseHex } from "../../color.js";

export const INDUSTRY_COLOR = Object.fromEntries(Object.entries({
  A: "#4f7a2a", B: "#3f5863", C: "#496673", D: "#2a5f86", E: "#2f6f6a", F: "#45606b", G: "#4f7f8a", H: "#3d5f73", I: "#6e3a5e",
  J: "#25557e", K: "#5f7590", L: "#3c545e", M: "#2b4f8a", N: "#4b5a68", O: "#3a5a4a", P: "#2a3f7a", Q: "#7a2f2f", R: "#5b3a7e", S: "#4b4b4b",
}).map(([k, c]) => [k, muted(c)]));
const FALLBACK_COLOR = SLATE;
export const industryIcon = (k) => `i-${industryIconKey(k)}`;

export const LAND = [
  { key: "built", icon: "l-developed", cover: 9, keys: ["developed"] },
  { key: "farm", icon: "l-farmland", cover: 7, keys: ["crop", "pasture"] },
  { key: "forest", icon: "l-forest", cover: 3, keys: ["forest"] },
  { key: "open", icon: null, cover: 4, keys: ["grass", "shrub", "wetland"] },
];

const sum = (o) => Object.values(o || {}).reduce((a, v) => a + (Number.isFinite(v) ? v : 0), 0);
const HEX_AREA = (R) => (3 * Math.sqrt(3) / 2) * R * R;

export const isTownEntry = (c) => c?.tier === "town" && !!c.city;
export const cityFor = (c, cityById) => (isTownEntry(c) ? cityById.get(c.city) || null : c);

export function jobIndustries(city, nation) {
  const n = nation.nation;
  const total = city.employed || sum(city.jobs) || 1;
  const nTotal = n.employed || sum(n.jobs) || 1;
  return Object.entries(city.jobs || {})
    .filter(([, v]) => Number.isFinite(v) && v > 0)
    .map(([key, jobs]) => {
      const share = jobs / total;
      const natShare = (n.jobs?.[key] || 0) / nTotal;
      return {
        key, jobs, share, natShare, lq: natShare > 0 ? share / natShare : null,
        label: industryName(nation, key), short: t(`cv.ind.${key}`),
        color: INDUSTRY_COLOR[key] || FALLBACK_COLOR, icon: industryIcon(key),
      };
    })
    .sort((a, b) => b.jobs - a.jobs);
}

export function gdpIndustries(city, nation) {
  const g = city.gdp_by_industry;
  const ng = nation.nation.gdp_by_industry || {};
  if (!g) return [];
  const total = Number.isFinite(city.gdp) && city.gdp > 0 ? city.gdp : sum(g) || 1;
  const nTotal = Number.isFinite(nation.nation.gdp) && nation.nation.gdp > 0 ? nation.nation.gdp : sum(ng) || 1;
  return Object.entries(g)
    .filter(([, v]) => Number.isFinite(v) && v > 0)
    .map(([key, value]) => {
      const share = value / total, natShare = (ng[key] || 0) / nTotal;
      return {
        key, value, share, natShare, lq: natShare > 0 ? share / natShare : null,
        label: industryName(nation, key), short: t(`cv.ind.${key}`), color: INDUSTRY_COLOR[key] || FALLBACK_COLOR, icon: industryIcon(key),
      };
    })
    .sort((a, b) => b.value - a.value);
}

function landOf(w, cell) {
  if (!w.pct) return null;
  let best = null, tot = 0;
  for (const g of LAND) {
    const v = g.keys.reduce((a, k) => a + (w.pct[k]?.[cell] || 0), 0);
    tot += v;
    if (!best || v > best.share) best = { ...g, share: v };
  }
  if (!best || tot <= 0) return null;
  return { ...best, share: best.share / 100 };
}

export function buildModel(app, city) {
  const { w } = app;
  const { nation, cities, resources, lenses } = app.data;
  const grid = w.grid;
  const N = cities.length;
  const owner = w.raw.owner;
  const stateIdx = city.cell != null ? owner[city.cell] : -1;
  const stateRGB = w.stateColor[stateIdx] || parseHex(MAP.state);

  const footprint = (Array.isArray(city.footprint) && city.footprint.length ? city.footprint : [city.cell])
    .filter((c) => c != null && c >= 0);
  const mask = new Set(footprint);

  const items = resources?.items || [];
  const typeById = new Map((resources?.types || []).map((x) => [x.id, x]));
  const sites = [];
  items.forEach((it, index) => {
    if ((it.cbsa ?? it.city) === city.id) sites.push({ item: it, index, type: typeById.get(it.type) || null });
  });
  const catRank = { energy: 0, mineral: 1, agri: 2 };
  sites.sort((a, b) => (catRank[a.type?.category] ?? 3) - (catRank[b.type?.category] ?? 3)
    || (b.item.value ?? 0) - (a.item.value ?? 0));
  const siteCells = new Map();
  for (const s of sites) {
    if (s.item.cell == null) continue;
    if (!siteCells.has(s.item.cell)) siteCells.set(s.item.cell, []);
    siteCells.get(s.item.cell).push(s);
  }

  const density = lenses?.lenses?.find((l) => l.id === "density");
  const area = HEX_AREA(grid.R);
  const tiles = footprint.map((cell) => {
    const d = density?.values?.[cell];
    return {
      cell, x: grid.cx(cell), y: grid.cy(cell),
      residents: Number.isFinite(d) ? d * area : null,
      land: landOf(w, cell),
      isCity: cell === city.cell,
    };
  });

  const inds = jobIndustries(city, nation);
  const gdpInds = gdpIndustries(city, nation);
  const cx = grid.cx(city.cell), cy = grid.cy(city.cell);
  const R = grid.R;
  const cost = (c) => {
    const dx = grid.cx(c) - cx, dy = grid.cy(c) - cy;
    return Math.hypot(dx, dy) + (dy < -0.5 * R && dy > -3.2 * R && Math.abs(dx) < 3 * R ? 3 * R : 0);
  };
  const free = footprint
    .filter((c) => c !== city.cell && !siteCells.has(c) && !w.cityByCell.has(c))
    .sort((a, b) => cost(a) - cost(b) || a - b);

  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const c of footprint) {
    const x = grid.cx(c), y = grid.cy(c);
    x0 = Math.min(x0, x - grid.R); x1 = Math.max(x1, x + grid.R);
    y0 = Math.min(y0, y - grid.R); y1 = Math.max(y1, y + grid.R);
  }

  const peers = (city.peers || []).map((id) => app.cityById.get(id)).filter(Boolean);
  const states = (city.states || []).map((abbr) => {
    const i = w.raw.states.findIndex((s) => s.abbr === abbr);
    return { abbr, index: i, name: i >= 0 ? (app.data.states?.[i]?.name || w.raw.states[i].name) : abbr };
  });
  const residentsSum = tiles.reduce((a, x) => a + (x.residents || 0), 0);

  return {
    city, N, nation, stateIdx, hexArea: area, stateRGB, states, footprint, mask, tiles, residentsSum,
    sites, siteCells, inds, gdpInds, free, districts: [], placed: [], inCity: [],
    bbox: Number.isFinite(x0) ? { x0, y0, x1, y1 } : null,
    peers,
  };
}

export function placeDistricts(m, list) {
  const ds = (list || []).map((d) => ({ ...d, lq: d.mapLq ?? null }));
  m.districts = ds;
  m.placed = [];
  m.inCity = [];
  let k = 0;
  for (const d of ds) {
    if (d.cell != null) m.placed.push(d);
    else if (k < m.free.length) m.placed.push({ ...d, cell: m.free[k++], approx: true });
    else m.inCity.push({ ...d, approx: true });
  }
}

export function popSeries(city) {
  const s = city.pop_series;
  if (!s || typeof s !== "object") return [];
  return Object.entries(s)
    .filter(([, v]) => Number.isFinite(v))
    .map(([y, v]) => ({ year: +y, value: v }))
    .sort((a, b) => a.year - b.year);
}

export function rankCount(cities, key, tier = "city") {
  let n = 0;
  for (const c of cities) if (c.tier === tier && c.ranks?.[key] != null) n++;
  return n;
}

export function resourceValue(item, type, compact) {
  const v = item.value;
  if (!Number.isFinite(v)) return "";
  const u = type?.unit || "";
  if (u === "MW") return v >= 1000 ? `${compact(v / 1000)} GW` : `${Math.round(v)} MW`;
  if (/^(employees|workers)$/.test(u)) return `${compact(v)} ${t("cv.unit.workers")}`;
  if (/km²/.test(u)) return `${v < 10 ? dec(v, 1) : compact(v)} km²`;
  return `${compact(v)} ${u}`.trim();
}
