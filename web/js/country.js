const RAD = Math.PI / 180;
const RE = 6371.0088;

export const POLAND_PROJECTION = Object.freeze({
  lat1: 50, lat2: 54, lat0: 52, lon0: 19.3,
  min_x: -362.1605080494154, max_y: 350.29959308834714, margin_x: 51.96152422706632, margin_y: 45,
});

export function resolveProjection(p) {
  const out = { ...POLAND_PROJECTION };
  if (p && typeof p === "object") {
    for (const k of Object.keys(out)) if (Number.isFinite(p[k])) out[k] = p[k];
    if (Number.isFinite(p.margin)) {
      if (!Number.isFinite(p.margin_x)) out.margin_x = p.margin;
      if (!Number.isFinite(p.margin_y)) out.margin_y = p.margin;
    }
  }
  return out;
}

export const albersN = (proj) => (Math.sin(proj.lat1 * RAD) + Math.sin(proj.lat2 * RAD)) / 2;

export function makeInverse(proj) {
  const p1 = proj.lat1 * RAD, p2 = proj.lat2 * RAD, p0 = proj.lat0 * RAD;
  const n = (Math.sin(p1) + Math.sin(p2)) / 2;
  const c = Math.cos(p1) ** 2 + 2 * n * Math.sin(p1);
  const rho0 = (RE * Math.sqrt(c - 2 * n * Math.sin(p0))) / n;
  return (gx, gy) => {
    const X = gx + proj.min_x - proj.margin_x, Y = proj.max_y + proj.margin_y - gy;
    const dy = rho0 - Y, rho = Math.hypot(X, dy);
    const s = (c - ((rho * n) / RE) ** 2) / (2 * n);
    return [proj.lon0 + Math.atan2(X, dy) / n / RAD, Math.asin(Math.max(-1, Math.min(1, s))) / RAD];
  };
}

export function makeForward(proj) {
  const p1 = proj.lat1 * RAD, p2 = proj.lat2 * RAD, p0 = proj.lat0 * RAD;
  const n = (Math.sin(p1) + Math.sin(p2)) / 2;
  const c = Math.cos(p1) ** 2 + 2 * n * Math.sin(p1);
  const rho0 = (RE * Math.sqrt(c - 2 * n * Math.sin(p0))) / n;
  return (lon, lat) => {
    const rho = (RE * Math.sqrt(c - 2 * n * Math.sin(lat * RAD))) / n, th = n * (lon - proj.lon0) * RAD;
    return [rho * Math.sin(th) - proj.min_x + proj.margin_x, proj.max_y + proj.margin_y - (rho0 - rho * Math.cos(th))];
  };
}

export const NATIONAL_BANNERS = 12;
const BANNER_RANKS = [[5, 6], [8, NATIONAL_BANNERS], [14, 35], [24, 80], [40, 160], [70, 300]];

export const namedAfterPowiat = (city) => !!city && city.tier === "city" && !city.powiat_rights && !!city.seat_name && city.name !== city.seat_name;

export const seatKind = (city) => (!namedAfterPowiat(city) ? "seat" : String(city.seat ?? "").endsWith("2") ? "gmina" : "largest");

export const shownPopulation = (city) => (namedAfterPowiat(city) ? city.population : city.seat_population ?? city.population);

export const popRank = (city) => (city.ranks ?? city.of?.ranks)?.population ?? 1;

export function bannerRankLimit(Rpx) {
  for (const [below, n] of BANNER_RANKS) if (Rpx < below) return n;
  return Infinity;
}

export function bannerPopFloor(sortedCities, Rpx) {
  const n = bannerRankLimit(Rpx);
  if (n >= sortedCities.length) return 0;
  return sortedCities[n - 1].population;
}
