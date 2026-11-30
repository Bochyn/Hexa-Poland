import { portTier, airportTier } from "../../render/art/improvements.js";
import { prepareCellSet, prepareOutline, fortGlyph, signatureMotif } from "../../render/art/sites.js";
import { metroSpill } from "../../render/art/city.js";
import { fortTier, wonderGlyph } from "./data.js";

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

export const WONDER_MOTIF_BY_ID = {
  "national_park-tatrzanski": "peak", "national_park-karkonoski": "peak", "national_park-babiogorski": "peak", "national_park-bieszczadzki": "peak",
  "national_park-gor-stolowych": "canyon", "national_park-pieninski": "canyon", "national_park-ojcowski": "canyon",
  "national_park-wolinski": "coast", "national_park-slowinski": "desert",
  "national_park-kampinoski": "forest", "national_park-wielkopolski": "forest", "national_park-roztoczanski": "forest",
  "national_park-swietokrzyski": "forest", "national_park-poleski": "forest", "national_park-bialowieski": "forest",
  "unesco-29": "quarter", "unesco-30": "quarter", "unesco-32": "gantry", "unesco-847": "brickhall", "unesco-1424": "spire",
  "unesco-33": "forest", "unesco-564": "quarter", "unesco-835": "quarter", "unesco-905": "rotunda", "unesco-1053": "spire",
  "unesco-1054": "spire", "unesco-1127": "forest", "unesco-1133": "forest", "unesco-1165": "rotunda", "unesco-1539": "gantry",
  "unesco-1599": "mound", "unesco-1715": "quarter",
  "technical_monument-8570": "dam", "technical_monument-12288": "dam", "technical_monument-8429": "brickhall",
  "technical_monument-8451": "brickhall", "technical_monument-15183": "obelisk", "technical_monument-15227": "bridge",
  "technical_monument-15414": "obelisk", "technical_monument-15479": "gantry", "technical_monument-15484": "gantry",
  "technical_monument-15690": "gantry",
  "monument_1994-8404": "mound", "monument_1994-8445": "rotunda", "monument_1994-8452": "quarter", "monument_1994-8442": "rotunda",
  "monument_1994-8406": "rotunda", "monument_1994-8409": "quarter", "monument_1994-8413": "mound", "monument_1994-8436": "quarter",
};
const UNI_MOTIFS = ["hall", "redhall", "spire"];

export function wonderMotif(x) {
  const m = signatureMotif(x?.id, WONDER_MOTIF_BY_ID[x?.id]);
  if (m) return m;
  if (x?.category === "research_university") return UNI_MOTIFS[hashStr(x.id) % 3];
  return null;
}

const ring = (r) => [90, 30, 150, 330, 210, 270].map((deg) => [r * Math.cos((deg * Math.PI) / 180), r * Math.sin((deg * Math.PI) / 180), deg]);
const RING = ring(0.52), CITY_RING = ring(0.64);

export const SITE_RULES = {
  port: {
    minRpx: (p) => (p.rank <= 12 ? 10 : p.rank <= 50 ? 22 : 40),
    size: (tier, Rpx) => clamp(Rpx * [1.0, 0.86, 0.72][tier], 13, [66, 58, 50][tier]),
  },
  airport: {
    minRpx: (tier) => [10, 15, 22, 36, 36][tier],
    size: (tier, Rpx) => clamp(Rpx * [1.0, 0.86, 0.72, 0.62, 0.62][tier], 12, [62, 54, 46, 40, 40][tier]),
  },
  fort: {
    minRpx: (tier) => (tier === "major" ? 6 : tier === "base" ? 14 : 30),
    size: (tier, Rpx) => clamp(Rpx * (tier === "major" ? 1.15 : tier === "base" ? 0.95 : 0.75), tier === "major" ? 17 : 14, tier === "major" ? 66 : 52),
  },
  wonder: {
    minRpx: () => 2.4,
    size: (rank, Rpx) => clamp(Rpx * 1.3, rank <= 5 ? 19 : 16, 88),
  },
};

export function createModel(w) {
  const m = {
    w, version: 0, data: {},
    ports: [], airports: [], hubs: [], installations: [], ranges: [], parks: [], wonders: [],
    rangeById: new Map(),
    _vis: new Map(),
  };
  m.setData = (name, data) => {
    m.data[name] = data || null;
    if (name === "infrastructure") {
      m.ports = (data?.ports || []).filter(okCell(w)).map((p) => ({
        kind: "port", data: p, cell: p.cell, tier: portTier(p), prio: 300 + (p.rank || 999),
        minRpx: SITE_RULES.port.minRpx(p), pref: waterAngle(w, p),
      }));
      m.airports = (data?.airports || []).filter(okCell(w)).map((a, k) => {
        const tier = airportTier(a);
        return { kind: "airport", data: a, cell: a.cell, tier, prio: 400 + tier * 1000 + k, minRpx: SITE_RULES.airport.minRpx(tier), pref: towards(w, a, 30) };
      });
      m.hubs = [...m.ports, ...m.airports];
    } else if (name === "military") {
      const rows = (data?.installations || []).filter(okCell(w));
      m.installations = rows.filter((f) => f.kind !== "range").map((f, k) => {
        const tier = fortTier(f, data);
        return {
          kind: "fort", data: f, cell: f.cell, tier, fort: fortGlyph(f.kind), prio: 600 + { major: 0, base: 300, site: 600 }[tier] + k,
          minRpx: SITE_RULES.fort.minRpx(tier), pref: 150, muted: false, coastal: nearWater(w, f.cell),
        };
      });
      m.ranges = rows.filter((f) => f.kind === "range" && Array.isArray(f.cells) && f.cells.length).map((r) => ({ range: r, ...prepareCellSet(w, r.cells) }));
      m.rangeById = new Map(m.ranges.map((r) => [r.range.id, r]));
    } else if (name === "wonders") {
      m.wonders = (data?.wonders || []).filter(okCell(w)).map((x, k) => ({
        kind: "wonder", data: x, cell: x.cell, wkind: wonderGlyph(x), prio: (x.rank || 99) * 4 + k * 0.01, minRpx: SITE_RULES.wonder.minRpx(),
        pref: 90, variant: hashStr(x.id) % 3, motif: wonderMotif(x),
      }));
      m.parks = (data?.wonders || []).filter((x) => x.category === "national_park" && (x.outline?.length || x.cells?.length > 1))
        .map((x) => ({ wonder: x, ...(x.outline?.length ? prepareOutline(x.outline) : prepareCellSet(w, x.cells)) }));
    }
    place(m);
    m._vis.clear();
    m.version++;
  };
  return m;
}

const okCell = (w) => (x) => x && Number.isInteger(x.cell) && x.cell >= 0 && x.cell < w.grid.size;

function hashStr(s) {
  let h = 2166136261;
  for (const ch of String(s)) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return h >>> 0;
}

function towards(w, it, def) {
  const { grid } = w;
  if (!Number.isFinite(it.x) || !Number.isFinite(it.y)) return def;
  const dx = it.x - grid.cx(it.cell), dy = it.y - grid.cy(it.cell);
  if (Math.hypot(dx, dy) < 0.2 * grid.R) return def;
  return (Math.atan2(dy, dx) * 180) / Math.PI;
}

function waterAngle(w, p) {
  const a = towards(w, p, null);
  if (a != null) return a;
  for (let d = 0; d < 6; d++) {
    const j = w.grid.neighbour(p.cell, d);
    if (j >= 0 && w.water?.[j]) return d * 60;
  }
  return 90;
}

function nearWater(w, cell) {
  if (w.water?.[cell]) return true;
  for (let d = 0; d < 6; d++) {
    const j = w.grid.neighbour(cell, d);
    if (j >= 0 && w.water?.[j]) return true;
  }
  return false;
}

const angDist = (a, b) => {
  const d = Math.abs((((a - b) % 360) + 360) % 360);
  return Math.min(d, 360 - d);
};

const BANNER_POP = 2.5e5;
function blockedCells(w) {
  const out = new Set(w.cityByCell.keys());
  try { for (const c of metroSpill(w).keys()) out.add(c); } catch {  }
  for (const [cell, city] of w.cityByCell) {
    if (!(city.population >= BANNER_POP)) continue;
    for (const d of [4, 5]) {
      const j = w.grid.neighbour(cell, d);
      if (j >= 0) out.add(j);
    }
  }
  return out;
}

const WATER_OK = new Set(["coast", "bridge", "dam"]);
function chooseCell(m, it, blocked, load) {
  const { grid } = m.w;
  if (!blocked.has(it.cell)) return it.cell;
  const tx = Number.isFinite(it.data.x) ? it.data.x : grid.cx(it.cell);
  const ty = Number.isFinite(it.data.y) ? it.data.y : grid.cy(it.cell);
  const own = new Set(Array.isArray(it.data.cells) ? it.data.cells : []);
  const waterOk = it.kind === "port" || WATER_OK.has(it.motif);
  const ring1 = new Set();
  for (let d = 0; d < 6; d++) ring1.add(grid.neighbour(it.cell, d));
  for (const c of own) if (Math.hypot(grid.cx(c) - tx, grid.cy(c) - ty) < 2.6 * grid.R) ring1.add(c);
  const pick = (cand, extra) => {
    let best = -1, bestS = Infinity;
    for (const c of cand) {
      if (!(c >= 0) || c === it.cell || blocked.has(c)) continue;
      if (m.w.water?.[c] && !waterOk) continue;
      const sc = Math.hypot(grid.cx(c) - tx, grid.cy(c) - ty) / grid.R + extra + (load.get(c) || 0) * 0.7 - (own.has(c) ? 0.4 : 0) +
        (m.w.resources?.byCell?.get(c)?.length ? 0.3 : 0);
      if (sc < bestS) { bestS = sc; best = c; }
    }
    return best;
  };
  let best = pick(ring1, 0);
  if (best < 0) {
    const ring2 = new Set();
    for (const c of ring1) if (c >= 0) for (let d = 0; d < 6; d++) ring2.add(grid.neighbour(c, d));
    best = pick(ring2, 0.5);
  }
  return best >= 0 ? best : it.cell;
}

function place(m) {
  const { grid } = m.w;
  const R = grid.R;
  const all = [...m.wonders, ...m.installations, ...m.ports, ...m.airports].sort((a, b) => a.prio - b.prio);
  const res = m.w.resources?.byCell;
  const blocked = blockedCells(m.w);
  const load = new Map();
  for (const it of all) {
    it.drawCell = chooseCell(m, it, blocked, load);
    it.nudged = it.drawCell !== it.cell;
    load.set(it.drawCell, (load.get(it.drawCell) || 0) + 1);
  }
  const taken = new Map();
  for (const it of all) {
    const cell = it.drawCell;
    const n = load.get(cell);
    const isCity = m.w.cityByCell.has(cell);
    it.k = Math.min(isCity ? 0.72 : 1, n >= 3 ? 0.6 : n === 2 ? 0.74 : 1);
    let t = taken.get(cell);
    if (!t) taken.set(cell, (t = new Set()));
    const centreFree = !isCity && !(res && res.get(cell)?.length) && !t.has(-1);
    let slot = -1;
    if (!centreFree) {
      const pref = it.nudged ? (Math.atan2(grid.cy(it.cell) - grid.cy(cell), grid.cx(it.cell) - grid.cx(cell)) * 180) / Math.PI : it.pref ?? 90;
      let best = -1, bestD = Infinity;
      RING.forEach(([, , deg], k) => {
        if (t.has(k)) return;
        const d = angDist(deg, pref) + k * 0.01;
        if (d < bestD) { bestD = d; best = k; }
      });
      slot = best >= 0 ? best : t.size % 6;
    }
    t.add(slot);
    const [ox, oy] = slot < 0 ? [0, 0] : (isCity ? CITY_RING : RING)[slot];
    it.x = grid.cx(cell) + ox * R;
    it.y = grid.cy(cell) + oy * R;
    it.slot = slot;
  }
}

export function siteSize(it, Rpx) {
  const k = Rpx >= 16 ? it.k ?? 1 : 1;
  if (it.kind === "port") return k * SITE_RULES.port.size(it.tier, Rpx);
  if (it.kind === "airport") return k * SITE_RULES.airport.size(it.tier, Rpx);
  if (it.kind === "fort") return k * SITE_RULES.fort.size(it.tier, Rpx);
  return k * SITE_RULES.wonder.size(it.data.rank || 99, Rpx);
}

export function visibleSites(m, layerId, items, Rpx) {
  const b = Math.round(Rpx * 4) / 4;
  const key = `${layerId}|${b}`;
  let out = m._vis.get(key);
  if (out) return out;
  const s = b / m.w.grid.R;
  const cand = items.filter((it) => b >= it.minRpx).sort((p, q) => p.prio - q.prio);
  out = [];
  const kept = [];
  for (const it of cand) {
    const r = siteSize(it, b) / 2;
    const x = it.x * s, y = it.y * s;
    let ok = true;
    for (const [kx, ky, kr] of kept) {
      if ((kx - x) ** 2 + (ky - y) ** 2 < ((kr + r) * 0.62) ** 2) { ok = false; break; }
    }
    if (!ok) continue;
    kept.push([x, y, r]);
    out.push(it);
  }
  if (m._vis.size > 400) m._vis.clear();
  m._vis.set(key, out);
  return out;
}

export function hitSites(list, x, y, Rpx, grid, reach = 0) {
  const s = Rpx / grid.R;
  let best = null, bestD = Infinity;
  for (let k = list.length - 1; k >= 0; k--) {
    const it = list[k];
    const r = Math.max((siteSize(it, Rpx) / 2) * 0.85, reach) / s;
    const d = Math.hypot(it.x - x, it.y - y);
    if (d > r) continue;
    if (!reach) return it;
    if (d < bestD) { bestD = d; best = it; }
  }
  return best;
}
