import {
  titleCard, endCard, caption, blurBehind, captionHeight, chip, lensLegend, cityPanel, caravans, routeGlow, pulseRing, vignette, darken,
  win, smooth, easeInOut, easeOut, lerp, clamp01,
} from "./overlays.js";
import { captions, SHOTS, DURATION, short, dec, group } from "./captions.js";
import { fadeOf, activeShots } from "./timing.js";
import { pickSpot, pathRects, plateRects } from "./placement.js";
import { badgeOf, cityDistricts } from "../../js/ext/cityView/districts.js";
import { countyCardInfo, composeCountyCard, CARD_W, CARD_H } from "../../js/app/share.js";

export { fadeOf, activeShots };
export const FPS = 30;
export const W = 1920, H = 1080;
const FADE = 0.45;

const WORDS = {
  pl: {
    roads: "Drogi i koleje", hubs: "Porty i lotniska", military: "Garnizony i poligony", wonders: "Cuda Polski",
    wondersSub: "Parki, UNESCO, pomniki historii, uczelnie badawcze",
    workers: "pracujących", people: "ludność", gdp: "PKB", wage: "mediana wynagrodzeń", citizens: "MIESZKAŃCY · PRACUJĄCY", districts: "DZIELNICE",
    oneIn: (n) => `1 na ${n} pracujących`, lq: (x, lead) => `${x}× średniej krajowej w zatrudnieniu${lead ? ` · ${lead}` : ""}`, poland: "Polska",
  },
  en: {
    roads: "Roads and rail", hubs: "Ports and airports", military: "Garrisons and training grounds", wonders: "Wonders of Poland",
    wondersSub: "Parks, UNESCO, historic monuments, research universities",
    workers: "workers", people: "people", gdp: "GDP", wage: "median wage", citizens: "CITIZENS · WORKFORCE", districts: "DISTRICTS",
    oneIn: (n) => `1 in ${n} workers`, lq: (x, lead) => `${x}× the Polish share of jobs${lead ? ` · led by ${lead}` : ""}`, poland: "Poland",
  },
};
const stripParen = (s) => String(s || "").replace(/\s*\(.*?\)\s*/g, " ").replace(/\s+/g, " ").trim();
const firstPart = (s) => String(s || "").split(/[,(]/)[0].trim();

function camAt(a, b, k) {
  return { x: lerp(a.x, b.x, k), y: lerp(a.y, b.y, k), rpx: Math.exp(lerp(Math.log(a.rpx), Math.log(b.rpx), k)) };
}
function camZoom(a, b, k) {
  const rpx = Math.exp(lerp(Math.log(a.rpx), Math.log(b.rpx), k));
  const u = Math.abs(1 / b.rpx - 1 / a.rpx) < 1e-9 ? k : (1 / rpx - 1 / a.rpx) / (1 / b.rpx - 1 / a.rpx);
  return { x: lerp(a.x, b.x, u), y: lerp(a.y, b.y, u), rpx };
}
function camFly(a, b, k, h = 4) {
  const c = camAt(a, b, k);
  return { ...c, rpx: c.rpx / (1 + h * Math.sin(Math.PI * k)) };
}
const smoother = (k) => { k = clamp01(k); return k * k * k * (k * (6 * k - 15) + 10); };
const glide = (k) => 0.35 * clamp01(k) + 0.65 * smooth(k);
const easeOutQ = (k) => 1 - (1 - clamp01(k) ** 1.3) ** 4;

function gatherFacts(stage) {
  const { data, w } = stage;
  const g = w.grid;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let i = 0; i < g.size; i++) {
    if (w.raw.owner[i] < 0) continue;
    const x = g.cx(i), y = g.cy(i);
    x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
  }
  const land = { x0, y0, x1, y1, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2 };
  const css = { w: W / stage.dpr, h: H / stage.dpr };
  const homeRpx = Math.min((css.w * 0.94) / (x1 - x0 + 2 * g.R), (css.h * 0.9) / (y1 - y0 + 2 * g.R)) * g.R;
  const src = new Map(data.sources.map((s) => [s.id, s]));
  const city = (id) => data.cities.find((c) => c.id === id);
  return { land, homeRpx, src, city, css };
}

function colourReveal(ctx, W, H, cx, cy, radius, soft = 420) {
  const g = ctx.createRadialGradient(cx, cy, Math.max(0, radius - soft), cx, cy, radius + soft);
  g.addColorStop(0, "rgba(128,128,128,0)");
  g.addColorStop(1, "rgba(128,128,128,1)");
  ctx.save();
  ctx.globalCompositeOperation = "saturation";
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, H);
  ctx.globalCompositeOperation = "multiply";
  const p = ctx.createRadialGradient(cx, cy, Math.max(0, radius - soft), cx, cy, radius + soft);
  p.addColorStop(0, "rgba(255,255,255,0)");
  p.addColorStop(1, "rgba(226,208,166,1)");
  ctx.fillStyle = p;
  ctx.fillRect(0, 0, W, H);
  ctx.restore();
}

function captionSpots(ctx, c) {
  const spot = (id, side, x, w) => {
    const h = captionHeight(ctx, c, w);
    return { id, side, x, w, h, y: side === "top" ? 50 : side === "mid" ? Math.round((H - h) / 2) : H - 62 - h };
  };
  return [
    spot("bottom", "bottom", 96, W - 192), spot("top", "top", 96, W - 192),
    spot("bottom-right", "bottom", 700, W - 796), spot("top-right", "top", 700, W - 796),
    spot("bottom-left", "bottom", 96, 1150), spot("top-left", "top", 96, 1150),
    spot("bottom-far-right", "bottom", 1150, W - 1246), spot("top-far-right", "top", 1150, W - 1246),
    spot("bottom-far-left", "bottom", 96, 760), spot("top-far-left", "top", 96, 760),
    spot("mid-right", "mid", 1150, W - 1246), spot("mid-left", "mid", 96, 760), spot("mid", "mid", 560, 800),
  ];
}

function chooseSpot(stage, shot, c, times, { routes = [], reserved = [] } = {}) {
  const SS = 2, dpr = stage.dpr;
  const cv = document.createElement("canvas");
  cv.width = W * SS; cv.height = H * SS;
  const ctx2 = cv.getContext("2d");
  const spots = captionSpots(ctx2, c);
  let recs = [], pending = null;
  const roundRect = ctx2.roundRect.bind(ctx2), fill = ctx2.fill.bind(ctx2);
  ctx2.roundRect = (x, y, w, h, ...r) => {
    const m = ctx2.getTransform();
    pending = { x: x * m.a + m.e, y: y * m.d + m.f, w: w * m.a, h: h * m.d };
    return roundRect(x, y, w, h, ...r);
  };
  ctx2.fill = (...a) => { if (pending) recs.push({ ...pending, fill: ctx2.fillStyle }); pending = null; return fill(...a); };
  const samples = times.map((t) => {
    const obstacles = [...reserved];
    let frame = null;
    recs = [];
    for (const l of shot.render(t)) {
      if (l.view.banners === false) { frame ??= stage.render(cv, { ...l.view, dpr: dpr * SS }); continue; }
      const cam = stage.render(cv, { ...l.view, dpr: dpr * SS });
      frame ??= cam;
      for (const h of stage.lastHits) obstacles.push({ x: h.x * dpr - 12, y: h.y * dpr - 12, w: h.w * dpr + 24, h: h.h * dpr + 24 });
    }
    obstacles.push(...plateRects(recs, SS));
    const kx = W / frame.w, ky = H / frame.h;
    for (const r of routes) {
      const pts = [];
      for (let k = 0; k < r.pts.length; k += 2) pts.push(((r.pts[k] - frame.x) * frame.scale + frame.w / 2) * kx, ((r.pts[k + 1] - frame.y) * frame.scale + frame.h / 2) * ky);
      obstacles.push(...pathRects(pts, 44, 30));
    }
    return obstacles;
  });
  delete ctx2.roundRect; delete ctx2.fill;
  return pickSpot(spots, samples);
}

export function buildStoryboard(stage, lang = "pl") {
  const { data } = stage;
  const pl = lang === "pl";
  const Wd = WORDS[pl ? "pl" : "en"];
  const cap = captions({ ...data, world: data.world }, lang);
  const C = Object.fromEntries(cap.shots.map((s) => [s.id, s]));
  const F = gatherFacts(stage);
  const { land, homeRpx, src } = F;
  const shots = [];
  const shot = (s) => { shots.push(s); return s; };
  const WIDE = { banners: false, resources: false, labels: false };
  const when = Object.fromEntries(SHOTS.map((s) => [s.id, s]));
  const T = (id) => when[id].t0;
  const cfg = { title: C.title.title, subtitle: C.title.sub };
  const capOf = (c) => ({ kicker: c.kicker, title: c.title, sub: c.sub, source: c.source });

  const warsaw = F.city(C.warszawa.cityId);
  shot({
    id: "title", t0: 0, t1: T("tatry") + 0.2,
    render: (t) => [{ view: { ...camAt({ x: land.cx, y: land.cy, rpx: homeRpx * 0.98 }, { x: land.cx + 10, y: land.cy - 5, rpx: homeRpx * 1.1 }, t / 3.3), ...WIDE } }],
    overlay(ctx, t, frame) {
      const [cx, cy] = frame.toScreen(land.cx, land.cy - 20);
      colourReveal(ctx, W, H, cx, cy, easeInOut((t - 0.1) / 2.3) * 1500);
      darken(ctx, W, H, 0.42);
      vignette(ctx, W, H, 0.85);
      titleCard(ctx, W, H, cfg, win(t, -0.5, T("tatry") + 0.15, 0.9, 0.4), clamp01((t + 0.4) / 1.6));
    },
  });

  const tatra = data.wonders.wonders.find((x) => x.id === "national_park-tatrzanski") || { x: 460, y: 700 };
  const TAT_T = T("warszawa") - T("tatry");
  shot({
    id: "tatry", t0: T("tatry"), trans: "dip", t1: T("warszawa"),
    render: (t) => [{ view: camAt({ x: tatra.x - 14, y: tatra.y - 12, rpx: 44 }, { x: tatra.x - 6, y: tatra.y - 9, rpx: 54 }, glide(t / (TAT_T + 0.2))) }],
    overlay(ctx, t) {
      caption(ctx, W, H, capOf(C.tatry), win(t, 0.45, TAT_T + 0.05, 0.45, 0.3), clamp01((t - 0.45) / 0.6));
    },
  });

  const WAW_T = T("lenses") - T("warszawa");
  const wEnd = { x: warsaw.x - 36, y: warsaw.y + 4, rpx: 66 };
  const WAW_DRIFT = -9;
  const wCam = (t) => { const c = camAt({ x: warsaw.x + 40, y: warsaw.y + 55, rpx: 30 }, wEnd, smooth(t / WAW_T)); return { ...c, x: c.x + WAW_DRIFT * (t - WAW_T) }; };
  shot({
    id: "warszawa", t0: T("warszawa"), trans: "punch", t1: T("lenses"),
    render: (t) => [{ view: wCam(t) }],
    overlay(ctx, t, frame) {
      const a = win(t, 1.0, WAW_T - 0.05, 0.5, 0.4);
      const [sx, sy] = frame.toScreen(warsaw.x, warsaw.y);
      pulseRing(ctx, sx, sy, frame.cam.scale * stage.R * 1.5 * 2.2, a, t);
      caption(ctx, W, H, capOf(C.warszawa), a, clamp01((t - 1.0) / 0.6));
    },
  });

  const LENSES = ["income", "bachelors", "density"].map((id) => stage.lensById.get(id)).filter(Boolean);
  const lensFmt = stage.formatLensTick;
  const lensName = (l) => (pl ? l.name_pl || l.name : l.name);
  const lensUnit = (l) => (pl ? l.unit_pl || l.unit : l.unit);
  const legendOf = (l) => ({ name: lensName(l), unit: lensUnit(l), icon: l.icon, ramp: l.ramp, lo: lensFmt(l, 0, 0), hi: lensFmt(l, 1, 4) });
  const LENS_T = T("layers") - T("lenses"), ZO = 1.0, LD = (LENS_T - ZO) / LENSES.length, LK = 0.4;
  const lensA = { x: land.cx - 40, y: land.cy + 10, rpx: homeRpx * 1.04 };
  const lensB = { x: land.cx + 40, y: land.cy, rpx: homeRpx * 1.14 };
  const lensCam = (t) => {
    if (t >= ZO) return camAt(lensA, lensB, clamp01((t - ZO) / (LENS_T - ZO)));
    const c = camZoom(wEnd, lensA, smooth(t / ZO));
    return { ...c, x: c.x + WAW_DRIFT * t * (1 - smooth(t / ZO)) };
  };
  const lensAt = (t) => {
    const u = Math.max(0, t - ZO);
    const i = Math.min(LENSES.length - 1, Math.floor(u / LD));
    const k = i < LENSES.length - 1 ? smooth((u - (i + 1) * LD + LK) / LK) : 0;
    return { i, k };
  };
  shot({
    id: "lenses", t0: T("lenses"), trans: "cut", t1: T("layers"),
    cues: LENSES.map((l, i) => (i === 0 ? 0.1 : ZO + i * LD - LK / 2)),
    render(t) {
      const cam = lensCam(t);
      if (t < ZO) {
        return [
          { view: { ...cam } },
          { view: { ...cam, lens: LENSES[0].id, ...WIDE }, alpha: smooth((t - 0.1) / (ZO - 0.2)) },
        ];
      }
      const { i, k } = lensAt(t);
      const out = [{ view: { ...cam, lens: LENSES[i].id, ...WIDE } }];
      if (k > 0) out.push({ view: { ...cam, lens: LENSES[i + 1].id, ...WIDE }, alpha: k });
      return out;
    },
    overlay(ctx, t) {
      vignette(ctx, W, H, 0.5 * smooth(t / ZO));
      const { i, k } = lensAt(t);
      const whole = win(t, 0.55, LENS_T - 0.05, 0.4, 0.3);
      lensLegend(ctx, W, H, legendOf(LENSES[i]), whole, k > 0 ? legendOf(LENSES[i + 1]) : null, k);
      const cur = LENSES[k > 0.5 ? i + 1 : i];
      const s = src.get(cur.source);
      caption(ctx, W, H, { ...capOf(C.lenses), source: `${lensName(cur)}: ${s ? String(s.vintage || s.title).split(/[;(,]/)[0].trim() : cur.source}` }, whole, clamp01((t - 0.55) / 0.6));
    },
  });

  const gdansk = data.infrastructure.ports.find((p) => p.id === "gdansk") || { x: 372, y: 132 };
  const LAY_T = T("city") - T("layers"), ZI = 1.0;
  const infra = data.infrastructure, mil = data.military;
  const STAGES = [
    { at: 1.05, on: { roads: true, rail: true }, chip: { icon: "t-road", label: Wd.roads, sub: firstPart(stripParen(infra.vintage.roads)) } },
    { at: 1.75, on: { hubs: true }, chip: { icon: "d-harbor", label: Wd.hubs, sub: firstPart(infra.vintage.ports) } },
    { at: 2.45, on: { military: true }, chip: { icon: "m-army", label: Wd.military, sub: firstPart(stripParen(mil.vintage.garrisons)) } },
    { at: 3.15, on: { wonders: true }, chip: { icon: "w-landmark", label: Wd.wonders, sub: Wd.wondersSub } },
  ];
  const layersAt = (n) => Object.assign({}, ...STAGES.slice(0, n).map((s) => s.on));
  const gbA = { x: gdansk.x - 14, y: gdansk.y - 28, rpx: 46 };
  const gbB = { x: gdansk.x - 4, y: gdansk.y - 34, rpx: 54 };
  const lensV = { x: (lensB.x - lensA.x) / (LENS_T - ZO), y: (lensB.y - lensA.y) / (LENS_T - ZO) };
  const layCam = (t) => {
    if (t >= ZI) return camAt(gbA, gbB, glide((t - ZI) / (LAY_T - ZI + 0.35)));
    const c = camZoom(lensB, gbA, smooth(t / ZI)), d = t * (1 - smooth(t / ZI));
    return { ...c, x: c.x + lensV.x * d, y: c.y + lensV.y * d };
  };
  const layersShot = shot({
    id: "layers", t0: T("layers"), trans: "cut", t1: T("city"),
    cues: STAGES.map((s) => s.at + 0.1),
    render(t) {
      const cam = layCam(t);
      if (t < ZI) {
        return [
          { view: { ...cam } },
          { view: { ...cam, lens: LENSES[LENSES.length - 1].id, ...WIDE }, alpha: 1 - smooth((t - 0.15) / (ZI - 0.3)) },
        ];
      }
      let n = 0;
      while (n < STAGES.length && t >= STAGES[n].at + 0.45) n++;
      const out = [{ view: { ...cam, layers: layersAt(n) } }];
      if (n < STAGES.length && t > STAGES[n].at) out.push({ view: { ...cam, layers: layersAt(n + 1) }, alpha: smooth((t - STAGES[n].at) / 0.45) });
      return out;
    },
    overlay(ctx, t) {
      vignette(ctx, W, H, 0.5 * (1 - smooth(t / (ZI * 0.8))));
      let y = 70;
      for (const s of STAGES) {
        const a = win(t, s.at, LAY_T - 0.1, 0.4, 0.3);
        if (a > 0) chip(ctx, 80 - (1 - smooth((t - s.at) / 0.4)) * 40, y, s.chip, a, { size: 0.9 });
        y += 86;
      }
      caption(ctx, W, H, capOf(C.layers), win(t, STAGES[0].at + 0.3, LAY_T - 0.05, 0.5, 0.3), clamp01((t - 1.3) / 0.6), W - 192, layersShot.spot);
    },
    prepare() {
      const times = Array.from({ length: 9 }, (_, i) => 1.3 + (i * (LAY_T - 1.35)) / 8);
      const picked = chooseSpot(stage, layersShot, capOf(C.layers), times, { reserved: [{ x: 60, y: 50, w: 420, h: 60 + 86 * STAGES.length }] });
      layersShot.spot = picked.spot; layersShot.cover = picked.cover;
    },
  });

  const CITY_T = T("corridors") - T("city"), FLY = 1.7;
  const layEnd = layCam(LAY_T);
  const cardOnMap = pl;
  const focus = F.city(pl ? C.city.powiatId : C.city.cityId) || warsaw;
  let cityShot;
  if (!cardOnMap) {
    const cv = stage.cityView(focus.id);
    const bb = cv.model.bbox;
    const cit = data.citizens.cities[focus.id];
    const work = data.citizens.groups.work;
    const figs = (fig) => work.flatMap((g) => Array(fig[g.key] || 0).fill(g.icon));
    const specKey = C.city.specKey;
    const specIcon = specKey ? work.find((g) => g.key === specKey).icon : null;
    const share = specKey ? cit.work.shares[specKey] : 0, natShare = specKey ? data.citizens.national.work.shares[specKey] : 0;
    const badge = badgeOf(data.districts, focus.id);
    const dists = cityDistricts(data.districts, data.military, focus.id).slice(0, 2);
    const lqLine = (d) => {
      if (d.lq == null) return d.subName || "";
      const lead = d.subName ? d.subName.charAt(0).toLowerCase() + d.subName.slice(1) : "";
      return Wd.lq(`${d.lower_bound ? "≥" : ""}${dec(d.lq, 1, pl)}`, lead);
    };
    const panel = {
      name: focus.name, full: (pl ? focus.full_pl : focus.full) || focus.full,
      badge: badge && badge.district ? { label: badge.label, color: badge.color, icon: badge.icon } : null,
      stats: [[short(focus.population, pl), Wd.people], [short(focus.gdp, pl), `${Wd.gdp} ${focus.gdp_year}, ${pl ? "zł" : "PLN"}`], [group(focus.median_income, pl ? " " : ","), `${Wd.wage}, ${pl ? "zł" : "PLN"}`]],
      highlight: specKey ? `${pl ? "Wyróżnione: " : "Glowing: "}${String(pl ? work.find((g) => g.key === specKey).label_pl : work.find((g) => g.key === specKey).label).split(":")[0].toLowerCase()}` : "",
      rows: [
        { label: focus.name, figs: figs(cit.work.figures), hi: specIcon, ratio: specKey ? Wd.oneIn(Math.round(1 / share)) : "" },
        { label: Wd.poland, figs: figs(data.citizens.national.work.figures), hi: specIcon, ratio: specKey ? Wd.oneIn(Math.round(1 / natShare)) : "" },
      ],
      districts: dists.map((d) => ({ icon: d.icon, name: d.name, line: lqLine(d) })),
      source: `GUS ${String(data.citizens.vintage).split(";")[0].replace(/^GUS /, "")} · ${data.districts.vintage || ""}`.trim(),
      labels: { citizens: Wd.citizens, districts: Wd.districts },
    };
    const mapW = (W - 820 - 56) / stage.dpr;
    const fitRpx = Math.min((mapW * 0.8) / (bb.x1 - bb.x0), (F.css.h * 0.7) / (bb.y1 - bb.y0)) * stage.R;
    const cityCam = (rpx) => {
      const s = rpx / stage.R;
      const cx = (bb.x0 + bb.x1) / 2, cy = (bb.y0 + bb.y1) / 2;
      return { x: cx + (F.css.w / 2 - mapW / 2) / s, y: cy + 10 / s, rpx };
    };
    const cA = cityCam(fitRpx * 0.95), cB = cityCam(fitRpx * 1.07);
    cityShot = {
      cues: [FLY - 0.6, 1.3],
      render(t) {
        const cam = t < FLY ? camFly(layEnd, cA, smoother(t / FLY), 4) : camAt(cA, cB, ((u) => 0.5 * u + 0.5 * u * u)(clamp01((t - FLY) / (CITY_T - FLY))));
        const on = smooth((t - (FLY - 0.6)) / 0.6);
        const cityAnimMs = Math.max(0, t - (FLY - 0.6)) * 1000;
        if (on >= 1) return [{ view: { ...cam, city: focus.id, cityAnimMs } }];
        const out = [{ view: { ...cam, layers: layersAt(STAGES.length) } }];
        const noNames = smooth(t / 0.35);
        if (noNames < 1) out.push({ view: { ...cam, labels: false, layers: layersAt(STAGES.length) }, alpha: noNames });
        else out[0].view.labels = false;
        const plain = smooth((t - 0.1) / 0.6);
        if (plain > 0) out.push({ view: { ...cam, labels: false }, alpha: plain });
        if (on > 0) out.push({ view: { ...cam, city: focus.id, cityAnimMs }, alpha: on });
        return out;
      },
      overlay(ctx, t) {
        cityPanel(ctx, W, H, panel, win(t, 1.3, CITY_T + 0.3, 0.3, 0.4), clamp01((t - 1.3) / 0.7), t - 0.8);
        caption(ctx, W, H, capOf(C.city), win(t, 1.5, CITY_T + 0.3, 0.4, 0.4), clamp01((t - 1.5) / 0.6), 900);
      },
    };
  } else {
    const cardInfo = countyCardInfo(focus.id, { cities: data.cities, nation: data.nation, metros: data.metros, districts: data.districts, world: data.world });
    let cardCv = null;
    const prepare = () => {
      cardCv = composeCountyCard(cardInfo, { w: stage.w, nation: data.nation, app: stage.app, state: stage.app.state }, { w: CARD_W, h: CARD_H });
    };
    const pA = { x: focus.x - 6, y: focus.y - 8, rpx: 40 };
    const pB = { x: focus.x - 2, y: focus.y - 5, rpx: 46 };
    const CARD_AT = 1.9, CARD_IN = 0.95;
    cityShot = {
      prepare, cues: [CARD_AT - 0.2, 1.3 + 1.0],
      render(t) {
        const cam = t < FLY ? camFly(layEnd, pA, smoother(t / FLY), 4) : camAt(pA, pB, clamp01((t - FLY) / (CITY_T - FLY)));
        const plain = smooth(t / 0.5);
        const out = [{ view: { ...cam, layers: layersAt(STAGES.length), labels: false } }];
        if (plain > 0) out.push({ view: { ...cam, labels: t < 0.5 ? false : undefined }, alpha: plain });
        return out;
      },
      overlay(ctx, t, frame) {
        darken(ctx, W, H, 0.5 * smooth((t - CARD_AT + 0.3) / 0.9));
        const k = easeOut((t - CARD_AT) / CARD_IN);
        if (k > 0 && cardCv) {
          const fw = 1130, fh = fw * CARD_H / CARD_W;
          const fx = W - fw - 70, fy = (H - fh) / 2 - 20;
          const [ox, oy] = frame.toScreen(focus.x, focus.y);
          const s = lerp(0.1, 1, k);
          const w = fw * s, h = fh * s;
          const cx = lerp(ox, fx + fw / 2, k), cy = lerp(oy, fy + fh / 2, k);
          ctx.save();
          ctx.globalAlpha = smooth(k * 3);
          ctx.shadowColor = "rgba(0,0,0,.7)";
          ctx.shadowBlur = 40 * k;
          ctx.drawImage(cardCv, cx - w / 2, cy - h / 2, w, h);
          ctx.shadowBlur = 0;
          ctx.lineWidth = 2.5;
          ctx.strokeStyle = "#c9a45c";
          ctx.strokeRect(cx - w / 2, cy - h / 2, w, h);
          ctx.restore();
        }
        caption(ctx, W, H, capOf(C.city), win(t, 1.0, CITY_T + 0.3, 0.4, 0.4), clamp01((t - 1.0) / 0.6), 760);
      },
    };
  }
  shot({ id: "city", t0: T("city"), trans: "cut", t1: T("corridors"), ...cityShot });

  const routes = stage.model.routes;
  const rt = (id) => routes.find((r) => r.route.id === id);
  const glowIds = C.corridors.corridors;
  const a4 = rt(glowIds[0]);
  const mid = (r) => { if (!r) return { x: land.cx, y: land.cy }; const i = Math.floor(r.pts.length / 4) * 2; return { x: r.pts[i], y: r.pts[i + 1] }; };
  const COR_T = T("end") - T("corridors");
  const COR_CAP = 1.05;
  const a4m = mid(a4);
  const trA = { x: a4m.x - 20, y: a4m.y + 10, rpx: 36 };
  const endB = { x: land.cx + 5, y: land.cy + 5, rpx: homeRpx * 0.98 };
  const corCam = (t) => {
    const k = easeOutQ(t / (DURATION - T("corridors"))), z = camZoom(trA, endB, k), l = camAt(trA, endB, k);
    return { x: (z.x + l.x) / 2, y: (z.y + l.y) / 2, rpx: z.rpx };
  };
  const corShot = shot({
    id: "corridors", t0: T("corridors"), trans: "punch", t1: T("end"),
    render(t) {
      const cam = corCam(t);
      return [
        { view: { ...cam, resources: false } },
        { view: { ...cam, resources: false, layers: { trade: true } }, alpha: smooth((t - 0.1) / 0.4) },
        { view: { ...cam, ...WIDE, layers: { trade: true } }, alpha: smooth((t - 0.6) / 0.45) },
      ];
    },
    overlay(ctx, t, frame) {
      caravans(ctx, routes, frame.toScreen, t, smooth((t - 0.4) / 0.5), 1.3);
      glowIds.forEach((id, i) => routeGlow(ctx, rt(id), frame.toScreen, t + i * 0.4, win(t, 0.25 + i * 0.35, COR_T, 0.4, 0.4), 7));
      caption(ctx, W, H, capOf(C.corridors), win(t, COR_CAP, COR_T - 0.05, 0.45, 0.3), clamp01((t - COR_CAP) / 0.6), W - 192, corShot.spot);
    },
    prepare() {
      const times = Array.from({ length: 9 }, (_, i) => COR_CAP + (i * (COR_T - COR_CAP - 0.05)) / 8);
      const picked = chooseSpot(stage, corShot, capOf(C.corridors), times, { routes: glowIds.map(rt).filter(Boolean) });
      corShot.spot = picked.spot; corShot.cover = picked.cover;
    },
  });

  shot({
    id: "end", t0: T("end"), trans: "cut", t1: DURATION,
    render(t) {
      const cam = corCam(COR_T + t);
      return [
        { view: { ...cam, ...WIDE } },
        { view: { ...cam, ...WIDE, layers: { trade: true } }, alpha: 1 - 0.6 * smooth(t / 0.9) },
      ];
    },
    overlay(ctx, t, frame) {
      caravans(ctx, routes, frame.toScreen, t + COR_T, 1 - 0.7 * smooth(t / 0.7), 1.3);
      blurBehind(ctx, W, H, 14, smooth(t / 0.5));
      darken(ctx, W, H, 0.55 * smooth(t / 0.5));
      vignette(ctx, W, H, 0.9 * smooth(t / 0.5));
      endCard(ctx, W, H, { title: C.end.name, subtitle: C.end.title, url: C.end.url }, { facts: C.end.sub, fallback: "" },
        smooth((t - 0.1) / 0.5), clamp01((t - 0.15) / 0.6));
    },
  });

  const sb = { shots, duration: DURATION, fps: FPS, frames: Math.round(DURATION * FPS), fade: FADE, lang, captions: cap };
  sb.prepare = () => shots.forEach((s) => s.prepare?.());
  sb.spots = () => Object.fromEntries(shots.filter((s) => s.spot).map((s) => [s.id, { spot: s.spot.id, cover: s.cover }]));
  return sb;
}
