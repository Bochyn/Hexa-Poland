import { Camera, mapPixelRatio } from "./camera.js";
import { slugify } from "./slug.js";
import { prepareWorld, applyLens, stateIndex, LABEL_FONT } from "./world.js";
import * as mapRender from "./render/map.js";
import { drawBanners, stillBanners } from "./render/banners.js";
import { renderTopbar } from "./ui/topbar.js";
import { showCellTooltip, showCityTooltip, showHtmlTooltip, hideTooltip } from "./ui/tooltip.js";
import { initBordersSwitch } from "./ui/borders.js";
import { initLensDock, formatLensValue, lensName, lensValueAt, lensAreaCells } from "./ui/lenses.js";
import { openCityPanel, closeCityPanel } from "./ui/cityPanel.js";
import { openStatePanel } from "./ui/statePanel.js";
import { openCellPanel, powiatLabel, seatPop } from "./ui/infoPanel.js";
import { voivodeshipName } from "./ui/tx.js";
import { initPedia, almanacPage } from "./ui/pedia.js";
import { initYieldReports } from "./ui/yieldReport.js";
import { Minimap } from "./ui/minimap.js";
import { icon } from "./ui/icon.js";
import { initSearch } from "./app/search.js";
import { createEmitter, createHashState, createModes, createUi, createMapToggles } from "./app/api.js";
import { DOUBLE_MS, TAP_GUARD_MS, GESTURE_RENDER_MS, HOLD_PAUSE_MS, TOUCH_PLATE_PAD, tapPlan, leftTapSpot, touchReach, nearestRect, staticRenderDue, coverShare, redrawPace, redrawStopwatch, fingerRests, heldRedraw, heldWait } from "./gesture.js";
import { drawHighlight, drawOverlays, invalidateHighlight, highlightBounds } from "./render/overlays.js";
import { resourceFilterSig, layerActive, layerError, indexResourceHits, findResourceHit, Z as LAYER_Z } from "./render/map.js";
import { installExtensions } from "./ext/index.js";
import { initShare, openCountyCard, countyCells } from "./app/share.js";
import { initFinder } from "./app/finder.js";
import { installActions, noteSource, emitAction } from "./app/actions.js";
import { initHelp } from "./app/help.js";
import { t } from "./i18n.js";
import { motionMs, easeOut } from "./palette.js";
import { selectionBusy } from "./render/fade.js";

const { drawStatic, drawOverlay, OCEAN_BG } = mapRender;

async function loadJSON(name, optional = false) {
  try {
    const r = await fetch(`data/${name}.json`);
    if (!r.ok) throw new Error(`data/${name}.json: HTTP ${r.status}`);
    return await r.json();
  } catch (err) {
    if (optional) return null;
    throw err;
  }
}

const EAGER_DATA = ["roads", "infrastructure", "military", "wonders"];
const DATA_NAME = /^[a-z0-9_-]+$/;

const snapshotModule = import("./render/snapshot.js").catch(() => null);

const PANEL_W = 394;
const TOPBAR_H = 56;
const CACHE_MARGIN = matchMedia("(pointer: coarse)").matches ? 80 : 160;
const PAN_LEAD = 0.6;
const ZOOM_OUT_LEAD = 1.5;
const FONT_WAIT_MS = 1500;
const SELECT_ANIM_MS = 33;
const isMobile = () => matchMedia("(max-width: 700px)").matches;

async function main() {
  const labelFace = document.fonts?.load ? document.fonts.load(`100px ${LABEL_FONT}`, "AŁ").catch(() => null) : null;
  const [world, cities, nation, lenses, sources, resources, statesData, neighbours] = await Promise.all([
    loadJSON("world"), loadJSON("cities"), loadJSON("nation"),
    loadJSON("lenses", true), loadJSON("sources", true), loadJSON("resources", true), loadJSON("states", true),
    loadJSON("neighbours", true),
  ]);
  await Promise.race([labelFace, new Promise((r) => setTimeout(r, FONT_WAIT_MS))]);
  const lensFile = lenses && Array.isArray(lenses.lenses) ? lenses : { vintage: "", groups: [], lenses: [] };
  const w = prepareWorld(world, cities, { resources });
  w.neighbours = neighbours;
  w.citiesByCell = new Map();
  for (const c of cities) {
    if (c.cell == null) continue;
    if (!w.citiesByCell.has(c.cell)) w.citiesByCell.set(c.cell, []);
    w.citiesByCell.get(c.cell).push(c);
  }
  for (const list of w.citiesByCell.values()) list.sort((a, b) => (seatPop(b) || 0) - (seatPop(a) || 0));
  const state = {
    cities, lens: null, band: null, hoverCell: -1, selectedCity: null, selectedState: null, selectedCell: null, showResources: !!w.resources,
    highlight: null,
    resourceFilter: null,
    borders: "voivodeship",
    bannerMemo: { hold: false },
  };
  const states = Array.isArray(statesData) ? statesData : null;
  const lensById = new Map(lensFile.lenses.map((l) => [l.id, l]));
  const cityById = new Map(cities.map((c) => [c.id, c]));
  const overlays = [];
  const staticLayers = [];
  const events = createEmitter();
  const panelEl = document.getElementById("city-panel");
  const app = {};
  const modes = createModes(app);
  events.on("mode", () => hideTooltip());
  let ui = null;
  const snapshot = await snapshotModule;

  const canvas = document.getElementById("map");
  const ctx = canvas.getContext("2d");
  const cam = new Camera(world.width, world.height);
  let dpr = 1;
  let cacheDpr = 1;
  let hits = [];
  let queued = false;
  let userMoved = false;
  let booted = false;
  let gestureZoom = false;
  let dockFramed = false;
  let lastFrame = 0;
  let lastStaticAt = 0;
  let pinchRetry = 0;
  let animTimer = 0;
  let lastCamSig = "";
  let lastUrlCamSig = "";
  let lastMoveAt = 0;
  let lastBusyAt = 0;
  let pauseTimer = 0;
  let settleTimer = 0;
  let shownEpoch = 0;
  let drawnCam = "";
  let warmWanted = false;
  const pace = redrawPace();
  const stopwatch = redrawStopwatch(pace);
  const perf = { static: [], frame: [], warm: [], pace };

  const minimap = new Minimap(document.getElementById("minimap"), w, cam, (x, y) => {
    userMoved = true;
    cam.centerOn(x, y);
    requestDraw();
    url.schedule();
  });
  const pedia = initPedia({ world, nation, lenses: lensFile, sources: sources || [], w, resources, states, onReport: (key) => reports.open(key) });
  const help = initHelp();

  const cache = { cv: document.createElement("canvas"), key: null, base: null, vp: null, hits: { resources: [] }, look: null };
  let cctx = cache.cv.getContext("2d");
  const spare = { cv: null, ctx: null };
  let lensFade = null;
  const lensFadeBusy = (now = performance.now()) => !!lensFade && now - lensFade.t0 < lensFade.ms;
  const layersSig = () => staticLayers.map((l) => {
    let vis = 1, sig = "";
    try {
      vis = typeof l.visible !== "function" || l.visible() !== false ? 1 : 0;
      sig = vis && typeof l.sig === "function" ? String(l.sig() ?? "") : "";
    } catch (err) {
      layerError(l, "sig", err);
    }
    return `${l.id}:${vis}:${sig}`;
  }).join(";");
  const bordersKey = () => (state.borders === "powiat" && w.powiatEdges ? "p" : "v");
  const cacheKey = (layers = true, selection = true) =>
    `${state.lens?.id ?? "terrain"}|${state.band ? state.band.join(",") : ""}|${state.showResources ? 1 : 0}|${bordersKey()}|${dpr}|${cam.w}x${cam.h}` +
    `|${selection ? state.selectedCity?.id ?? "" : ""}|${resourceFilterSig(state.resourceFilter)}|${layers ? layersSig() : ""}`;

  function renderStatic(lead = null, view = null) {
    const t0 = performance.now();
    const look = `${state.lens?.id ?? "terrain"}|${w.reliefImage ? "relief" : ""}`;
    const fadeMs = motionMs("mid");
    if (cache.vp && cache.look !== look && fadeMs > 0 && !document.hidden) {
      if (!spare.cv) { spare.cv = document.createElement("canvas"); spare.ctx = spare.cv.getContext("2d"); }
      [cache.cv, spare.cv] = [spare.cv, cache.cv];
      [cctx, spare.ctx] = [spare.ctx, cctx];
      lensFade = { cv: spare.cv, vp: cache.vp, t0, ms: fadeMs, fresh: true };
    } else if (cache.look !== look) lensFade = null;
    cache.look = look;
    const s = view ? view.s : cam.scale;
    const v = view || cam.view();
    const m = CACHE_MARGIN / s;
    const ox = lead ? lead[0] * PAN_LEAD * m : 0, oy = lead ? lead[1] * PAN_LEAD * m : 0;
    const vp = {
      x0: v.x0 - m + ox, y0: v.y0 - m + oy, x1: v.x1 + m + ox, y1: v.y1 + m + oy, s, dpr: cacheDpr,
      cssW: cam.w + 2 * CACHE_MARGIN, cssH: cam.h + 2 * CACHE_MARGIN,
    };
    const W = Math.ceil(vp.cssW * cacheDpr), H = Math.ceil(vp.cssH * cacheDpr);
    if (cache.cv.width !== W || cache.cv.height !== H) {
      cache.cv.width = W;
      cache.cv.height = H;
    }
    const hitsOut = {};
    drawStatic(cctx, vp, w, {
      lens: state.lens, showResources: state.showResources, resourceFilter: state.resourceFilter, selectedCity: state.selectedCity, hits: hitsOut,
      borders: state.borders,
      layers: staticLayers, app,
    });
    cache.hits = indexResourceHits(w.grid, hitsOut.resources || []);
    cache.vp = vp;
    cache.key = cacheKey();
    cache.base = cacheKey(false);
    cache.loose = cacheKey(false, false);
    if (lensFade?.fresh) { lensFade.fresh = false; lensFade.t0 = performance.now(); }
    lastStaticAt = performance.now();
    record(perf.static, lastStaticAt - t0);
    timeRedraw(t0);
  }

  function timeRedraw(t0) {
    if (document.hidden) return;
    const mark = stopwatch.start(t0, shownEpoch);
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (!stopwatch.finish(mark, performance.now(), document.hidden ? -1 : shownEpoch)) return;
      if (warmWanted && !pace.slow) scheduleWarm();
      warmWanted = false;
    }));
  }

  function waitForPause(p) {
    if (fingerRests(p.restX, p.restY, p.x, p.y)) return;
    p.restX = p.x;
    p.restY = p.y;
    lastMoveAt = performance.now();
    clearTimeout(pauseTimer);
    pauseTimer = 0;
  }

  const WARM_STEPS = [1.25, 0.8];
  const WARM_STRIPS = 6;
  const warm = { cv: null, ctx: null, handle: 0, jobs: [], sig: "" };
  const idle = typeof requestIdleCallback === "function"
    ? (fn) => requestIdleCallback(fn, { timeout: 2000 })
    : (fn) => setTimeout(() => {
        const end = performance.now() + 12;
        fn({ timeRemaining: () => Math.max(0, end - performance.now()), didTimeout: false });
      }, 250);
  const cancelIdle = typeof cancelIdleCallback === "function" ? cancelIdleCallback : clearTimeout;
  const warmSig = () => `${cam.x},${cam.y},${cam.scale}|${cacheKey()}`;
  function scheduleWarm() {
    if (typeof mapRender.warmSprites !== "function") return;
    if (warm.handle) cancelIdle(warm.handle);
    warm.handle = 0;
    warm.jobs = [];
    warm.sig = warmSig();
    const v = cam.view();
    const cx = (v.x0 + v.x1) / 2, cy = (v.y0 + v.y1) / 2;
    for (const f of WARM_STEPS) {
      const s = cam.clampScale(cam.scale * f);
      if (Math.abs(s / cam.scale - 1) < 0.05) continue;
      const hw = (cam.w / 2 + CACHE_MARGIN) / s, hh = (cam.h / 2 + CACHE_MARGIN) / s;
      const y0 = cy - hh, sh = (2 * hh) / WARM_STRIPS;
      for (let k = 0; k < WARM_STRIPS; k++) {
        warm.jobs.push({ x0: cx - hw, x1: cx + hw, y0: y0 + k * sh, y1: y0 + (k + 1) * sh, s, dpr: cacheDpr });
      }
    }
    if (warm.jobs.length) warm.handle = idle(runWarm);
  }
  function runWarm(deadline) {
    warm.handle = 0;
    if (document.hidden || cam.moving || gestureZoom || warm.sig !== warmSig()) { warm.jobs = []; return; }
    if (!warm.cv) {
      warm.cv = document.createElement("canvas");
      warm.cv.width = warm.cv.height = 8;
      warm.ctx = warm.cv.getContext("2d");
    }
    do {
      const vp = warm.jobs.shift();
      try {
        const t0 = performance.now();
        mapRender.warmSprites(warm.ctx, vp, w, { lens: state.lens, selectedCity: state.selectedCity, layers: staticLayers, app });
        record(perf.warm, performance.now() - t0);
      } catch (err) {
        console.warn("sprite warm-up failed", err);
        warm.jobs = [];
      }
    } while (warm.jobs.length && deadline.timeRemaining() > 6);
    if (warm.jobs.length) warm.handle = idle(runWarm);
  }

  function zoomOutView() {
    const z = cam.zoomTarget;
    if (!z || z.scale >= cam.scale) return null;
    return cam.zoomView(cam.clampScale(cam.scale / ZOOM_OUT_LEAD));
  }

  function record(list, ms) {
    list.push(ms);
    if (list.length > 60) list.shift();
  }

  function draw(moving) {
    if (!w.colors) return;
    const t0 = performance.now();
    stopwatch.check(t0, shownEpoch);
    const v = cam.view();
    const c = cache.vp;
    const dragging = !!(drag && drag.moved);
    const settling = moving || gestureZoom || dragging;
    const sameKey = c && (settling ? cache.base === cacheKey(false) : cache.key === cacheKey());
    const covers = sameKey && v.x0 >= c.x0 && v.y0 >= c.y0 && v.x1 <= c.x1 && v.y1 <= c.y1;
    const ratio = c ? cam.scale / c.s : 1;
    const stale = !covers || (!settling && Math.abs(ratio - 1) > 1e-3) || ratio > 2;
    const touching = pointers.size > 0;
    const camNow = `${cam.x},${cam.y},${cam.scale}`;
    const busy = settling || touching || camNow !== drawnCam;
    drawnCam = camNow;
    if (busy) lastBusyAt = t0;
    const paused = touching && !moving && t0 - lastMoveAt >= HOLD_PAUSE_MS;
    const rest = t0 - Math.max(lastBusyAt, lastStaticAt);
    const hold = heldRedraw({ slow: pace.slow, busy, paused, rest, sameLook: !!c && cache.loose === cacheKey(false, false) });
    if (stale && staticRenderDue({ gesture: gestureZoom, hold, hasCache: !!c, keyMatches: sameKey || hold, now: t0, lastRender: lastStaticAt, cover: c ? coverShare(v, c) : 0, ratio })) {
      const pan = sameKey && cam.scale === c.s && !gestureZoom
        ? [v.x0 < c.x0 ? -1 : v.x1 > c.x1 ? 1 : 0, v.y0 < c.y0 ? -1 : v.y1 > c.y1 ? 1 : 0] : null;
      renderStatic(pan, pan ? null : zoomOutView());
      warmWanted = !settling;
    } else if (stale && hold) {
      const wait = heldWait({ touching, moving, rest, sinceMove: t0 - lastMoveAt });
      if (wait?.timer === "pause" && !pauseTimer) pauseTimer = setTimeout(() => { pauseTimer = 0; requestDraw(); }, wait.ms);
      if (wait?.timer === "settle" && !settleTimer) settleTimer = setTimeout(() => { settleTimer = 0; requestDraw(); }, wait.ms);
    } else if (stale && gestureZoom && t0 - lastStaticAt < GESTURE_RENDER_MS && !pinchRetry) {
      pinchRetry = setTimeout(() => { pinchRetry = 0; requestDraw(); }, GESTURE_RENDER_MS - (t0 - lastStaticAt));
    }

    const vp = cache.vp;
    const k = cam.scale / vp.s;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = OCEAN_BG;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingEnabled = true;
    if (v.x0 < vp.x0 || v.y0 < vp.y0 || v.x1 > vp.x1 || v.y1 > vp.y1) minimap.backdrop(ctx, cam);
    const [dx, dy] = cam.toScreen(vp.x0, vp.y0);
    ctx.drawImage(cache.cv, dx, dy, vp.cssW * k, vp.cssH * k);
    if (lensFade) {
      const p = (performance.now() - lensFade.t0) / lensFade.ms;
      if (p >= 1) { spare.cv.width = spare.cv.height = 0; lensFade = null; }
      else {
        const f = lensFade, fk = cam.scale / f.vp.s, [fx, fy] = cam.toScreen(f.vp.x0, f.vp.y0);
        ctx.globalAlpha = 1 - easeOut(p);
        ctx.drawImage(f.cv, fx, fy, f.vp.cssW * fk, f.vp.cssH * fk);
        ctx.globalAlpha = 1;
      }
    }

    const s = cam.scale;
    ctx.setTransform(dpr * s, 0, 0, dpr * s, dpr * (cam.w / 2 - cam.x * s), dpr * (cam.h / 2 - cam.y * s));
    drawOverlay(ctx, cam, w, state);
    if (state.highlight) drawHighlight(ctx, cam, w, state, { resourceHits: cache.hits.resources, resourceMap: cache.hits.resourceMap, items: resources?.items, cityById });
    if (overlays.length) drawOverlays(ctx, cam, overlays, app, { dpr, zMax: 100 });
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    hits = drawBanners(ctx, cam, w, state, nation.yields, nation);
    if (overlays.length) drawOverlays(ctx, cam, overlays, app, { dpr, zMin: 100 });
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    minimap.draw();
    record(perf.frame, performance.now() - t0);
  }

  function frame(now) {
    queued = false;
    const dt = lastFrame ? (now - lastFrame) / 1000 : 1 / 60;
    const moving = cam.step(dt);
    draw(moving);
    lastFrame = moving ? now : 0;
    const camSig = `${cam.x},${cam.y},${cam.scale}`;
    if (camSig !== lastCamSig) {
      lastCamSig = camSig;
      emitCamera();
    }
    const f = cam.flight;
    const urlCamSig = f ? `f${f.x1},${f.y1},${f.s1}` : camSig;
    if (urlCamSig !== lastUrlCamSig) {
      lastUrlCamSig = urlCamSig;
      url.schedule();
    }
    if (moving || lensFadeBusy(now) || selectionBusy(now)) requestDraw();
    else if (selectionAnimates() && !document.hidden && !animTimer) {
      animTimer = setTimeout(() => { animTimer = 0; requestDraw(); }, SELECT_ANIM_MS);
    }
  }
  function selectionAnimates() {
    if (typeof mapRender.isAnimating === "function") return !!mapRender.isAnimating(state);
    return state.selectedState != null && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  }
  function requestDraw() {
    if (!queued) {
      queued = true;
      requestAnimationFrame(frame);
    }
  }

  const HOME_M = 190;
  const HOME_PAD_X = 92;
  const HOME_PAD_Y = 26;
  const landBox = (() => {
    const g = w.grid, own = w.raw.owner;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (let i = 0; i < g.size; i++) {
      if (!(own[i] >= 0)) continue;
      const x = g.cx(i), y = g.cy(i);
      if (x < x0) x0 = x;
      if (x > x1) x1 = x;
      if (y < y0) y0 = y;
      if (y > y1) y1 = y;
    }
    if (!Number.isFinite(x0)) return { x0: HOME_M, y0: HOME_M, x1: world.width - HOME_M, y1: world.height - HOME_M };
    return { x0: x0 - g.R, y0: y0 - g.R, x1: x1 + g.R, y1: y1 + g.R };
  })();
  const isPortraitPhone = () => cam.w <= 700 && cam.h > cam.w * 1.15;
  const PORTRAIT_ZOOM = 1;
  const fitIn = (a, padFrac = 0.1) => {
    const padX = Math.min(HOME_PAD_X, (a.x1 - a.x0) * padFrac);
    const s = Math.min((a.x1 - a.x0 - 2 * padX) / (landBox.x1 - landBox.x0), (a.y1 - a.y0 - 2 * HOME_PAD_Y) / (landBox.y1 - landBox.y0));
    return s > 0 && Number.isFinite(s) ? s : cam.scale || 1;
  };
  const fitScale = () => fitIn(visibleArea(false, false));
  function updateMinScale(fs = fitScale()) {
    const base = fs * (isPortraitPhone() ? 0.9 : 0.6);
    const d = dockState();
    const docked = d.open ? fitIn(visibleArea(false, d), 0.08) * 0.9 : Infinity;
    cam.minScale = Math.min(base, docked);
  }
  function homeView() {
    const fs = fitScale();
    const s = isPortraitPhone() ? fs * PORTRAIT_ZOOM : fs;
    const a = visibleArea(false, false);
    const cx = (landBox.x0 + landBox.x1) / 2, cy = (landBox.y0 + landBox.y1) / 2;
    return { x: cx - ((a.x0 + a.x1) / 2 - cam.w / 2) / s, y: cy - ((a.y0 + a.y1) / 2 - cam.h / 2) / s, s, fs };
  }
  function home() {
    if (!(cam.w > 160 && cam.h > 160)) return false;
    const h = homeView();
    cam.stop();
    cam.scale = h.s;
    cam.fitScale = h.fs;
    updateMinScale(h.fs);
    cam.x = h.x;
    cam.y = h.y;
    return true;
  }

  function resize() {
    const cw = Math.max(1, innerWidth), ch = Math.max(1, innerHeight);
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    cacheDpr = mapPixelRatio(window.devicePixelRatio, cw, ch);
    canvas.width = Math.round(cw * dpr);
    canvas.height = Math.round(ch * dpr);
    cam.resize(cw, ch);
    if (!userMoved || !(cam.scale > 0)) home();
    else updateMinScale();
    requestDraw();
    events.emit("resize", { w: cam.w, h: cam.h, dpr });
  }

  function moved() {
    userMoved = true;
    dockFramed = false;
    hideTooltip();
    url.schedule();
  }

  const panelShown = () => !!panelEl && !panelEl.hidden;
  const NO_DOCKS = { l: 0, r: 0, open: false };
  const dockState = () => (ui
    ? { l: ui.dockWidth("left") || 0, r: ui.dockWidth("right") || 0, open: !!(ui.isDockOpen("left") || ui.isDockOpen("right")) }
    : NO_DOCKS);

  let lastDocks = NO_DOCKS;
  function onDocksChanged() {
    const prevD = lastDocks, now = dockState();
    lastDocks = now;
    if (prevD.l === now.l && prevD.r === now.r && prevD.open === now.open) return;
    updateMinScale();
    if (cam.moving || !(cam.w > 160 && cam.h > 160) || !(cam.scale > 0)) return;
    const panel = panelShown();
    const a = visibleArea(panel, now);
    const acx = (a.x0 + a.x1) / 2, acy = (a.y0 + a.y1) / 2;
    if (!userMoved || dockFramed) {
      if (now.open) {
        const h = homeView();
        const fit = fitIn(a, 0.08);
        const s = cam.clampScale(Math.min(h.s, fit));
        const cx = (landBox.x0 + landBox.x1) / 2, cy = (landBox.y0 + landBox.y1) / 2;
        cam.flyTo(cx - (acx - cam.w / 2) / s, cy - (acy - cam.h / 2) / s, s, 450);
        userMoved = true;
        dockFramed = true;
      } else if (dockFramed) {
        const h = homeView();
        cam.flyTo(h.x, h.y, h.s, 450);
        userMoved = false;
        dockFramed = false;
      }
    } else {
      const p = visibleArea(panel, prevD);
      const [wx, wy] = cam.toWorld((p.x0 + p.x1) / 2, (p.y0 + p.y1) / 2);
      const s = cam.scale;
      cam.flyTo(wx - (acx - cam.w / 2) / s, wy - (acy - cam.h / 2) / s, s, 350);
    }
    requestDraw();
  }
  function visibleArea(panelOpen = panelShown(), docks = true) {
    const d = docks === true ? dockState() : docks || NO_DOCKS;
    if (isMobile()) {
      const sheet = panelOpen || d.open;
      return { x0: 0, y0: TOPBAR_H, x1: cam.w, y1: sheet ? cam.h * 0.45 : cam.h - 56 };
    }
    const dl = d.l, dr = d.r;
    const x1 = cam.w - dr - (panelOpen && cam.w > 760 ? PANEL_W : 0);
    return { x0: Math.min(dl, x1 - 100), y0: TOPBAR_H, x1, y1: cam.h };
  }

  function flyToVisible(x, y, s, ms = 750) {
    updateMinScale();
    s = cam.clampScale(s);
    hideTooltip();
    const a = visibleArea();
    const vx = (a.x0 + a.x1) / 2, vy = (a.y0 + a.y1) / 2;
    cam.flyTo(x - (vx - cam.w / 2) / s, y - (vy - cam.h / 2) / s, s, ms);
    userMoved = true;
    dockFramed = false;
    requestDraw();
  }

  function focusCity(city) {
    const s = Math.min(cam.maxScale, Math.max(cam.scale, 0.8));
    flyToVisible(w.grid.cx(city.cell), w.grid.cy(city.cell), s);
  }

  const stateBoxes = new Map();
  function stateBox(idx) {
    if (stateBoxes.has(idx)) return stateBoxes.get(idx);
    const g = w.grid;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (let i = 0; i < g.size; i++) {
      if (w.raw.owner[i] !== idx) continue;
      const x = g.cx(i), y = g.cy(i);
      if (x < x0) x0 = x;
      if (x > x1) x1 = x;
      if (y < y0) y0 = y;
      if (y > y1) y1 = y;
    }
    const box = Number.isFinite(x0) ? { x0: x0 - g.R, y0: y0 - g.R, x1: x1 + g.R, y1: y1 + g.R } : null;
    stateBoxes.set(idx, box);
    return box;
  }

  function fitBounds(x0, y0, x1, y1, { padLeft = 24, padRight = 24, padTop = 24, padBottom = 24, maxScale = cam.maxScale, ms = 750 } = {}) {
    hideTooltip();
    updateMinScale();
    const a = visibleArea();
    const ax0 = a.x0 + padLeft, ax1 = a.x1 - padRight, ay0 = a.y0 + padTop, ay1 = a.y1 - padBottom;
    const bw = Math.max(1e-6, x1 - x0), bh = Math.max(1e-6, y1 - y0);
    let s = Math.min(Math.max(20, ax1 - ax0) / bw, Math.max(20, ay1 - ay0) / bh);
    s = cam.clampScale(Math.min(maxScale, s));
    const vx = (ax0 + ax1) / 2, vy = (ay0 + ay1) / 2;
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    cam.flyTo(cx - (vx - cam.w / 2) / s, cy - (vy - cam.h / 2) / s, s, ms);
    userMoved = true;
    dockFramed = false;
    requestDraw();
    return s;
  }

  function frameCounty(city) {
    const g = w.grid, cells = countyCells(w.raw, isTownCity(city) || city.id);
    if (!cells.length) return focusCity(city);
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const i of cells) {
      x0 = Math.min(x0, g.cx(i) - g.R); x1 = Math.max(x1, g.cx(i) + g.R);
      y0 = Math.min(y0, g.cy(i) - g.R); y1 = Math.max(y1, g.cy(i) + g.R);
    }
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, hw = Math.max((x1 - x0) / 2, 25), hh = Math.max((y1 - y0) / 2, 25);
    fitBounds(cx - hw, cy - hh, cx + hw, cy + hh, { padTop: 48, maxScale: 6, ms: 650 });
  }
  const isTownCity = (c) => (c.tier === "town" ? c.city : null);

  function focusState(idx) {
    const b = stateBox(idx);
    if (!b) return;
    const a = visibleArea(true);
    const pad = 36;
    const s = Math.min((a.x1 - a.x0 - 2 * pad) / (b.x1 - b.x0), (a.y1 - a.y0 - 2 * pad) / (b.y1 - b.y0));
    flyToVisible((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2, Math.min(2.2, Math.max(fitScale(), s * 0.85)));
  }

  const dock = initLensDock({
    lenses: lensFile, sources: sources || [], w,
    onPick: (lens) => setLens(lens),
    onBand: (band) => setBand(band),
  });

  let minimapQueued = false;
  const rebuildMinimap = () => {
    if (minimapQueued) return;
    minimapQueued = true;
    requestAnimationFrame(() => { minimapQueued = false; minimap.rebuild(); });
  };

  function setLens(lens) {
    const changed = lens !== state.lens;
    state.lens = lens;
    state.band = null;
    applyLens(w, lens, null);
    dock.render(lens, null);
    rebuildMinimap();
    describeCanvas();
    requestDraw();
    url.schedule();
    if (changed) events.emit("lens", lens);
  }

  function setBand(band) {
    if (!state.lens) return;
    state.band = band;
    applyLens(w, state.lens, band);
    rebuildMinimap();
    requestDraw();
  }

  const announceEl = document.getElementById("announce");
  const announce = (text) => {
    announceEl.textContent = "";
    setTimeout(() => (announceEl.textContent = text), 30);
  };
  const stateName = (idx) => states?.[idx]?.name || w.raw.states[idx]?.name || t("panel.kind.state");

  function describeCanvas() {
    const parts = [t("map.label"), state.lens ? t("a11y.lens", { name: lensName(state.lens) }) : t("a11y.terrain")];
    if (state.selectedCity) parts.push(t("a11y.selected", { name: state.selectedCity.name }));
    else if (state.selectedState != null) parts.push(t("a11y.selected", { name: stateName(state.selectedState) }));
    else if (state.selectedCell != null) parts.push(t("a11y.cellSelected"));
    canvas.setAttribute("aria-label", parts.join(", "));
  }

  const panelCtx = () => ({
    w, nation, states, cities, loadData,
    onClose: () => clearSelection(),
    onPedia: () => pedia.open("Yields"),
    onState: (idx) => selectState(idx, { fly: true }),
    onCity: (city) => selectCity(city, { fly: true }),
    onCard: (city) => openCountyCard(app, city),
  });

  function selectCity(city, { fly = true } = {}) {
    if (!city) return clearSelection();
    state.selectedCity = city;
    state.selectedState = null;
    state.selectedCell = null;
    app.panels.city(city, panelCtx());
    if (fly && city.cell != null) focusCity(city);
    announce(`${t("a11y.selected", { name: city.name })} ${city.full || ""}`);
    afterSelect();
  }

  function selectCell(cell, list) {
    state.selectedCity = null;
    state.selectedState = null;
    state.selectedCell = cell;
    openCellPanel({ ...panelCtx(), cell, list });
    announce(t("a11y.cellSelected"));
    afterSelect();
  }

  function selectState(idx, { fly = false } = {}) {
    if (idx == null || !w.raw.states[idx]) return clearSelection();
    state.selectedCity = null;
    state.selectedState = idx;
    state.selectedCell = null;
    app.panels.state(idx, panelCtx());
    if (fly) focusState(idx);
    announce(t("a11y.selected", { name: stateName(idx) }));
    afterSelect();
  }

  function clearSelection() {
    const had = state.selectedCity || state.selectedState != null || state.selectedCell != null;
    const seen = had && isMobile() && panelShown() ? visibleArea(true) : null;
    state.selectedCity = null;
    state.selectedState = null;
    state.selectedCell = null;
    app.panels.close();
    if (had) announce(t("a11y.closed"));
    afterSelect();
    if (seen) queueMicrotask(() => {
      if (panelShown() || dockState().open || cam.moving) return;
      const now = visibleArea(false, false), s = cam.scale;
      const [wx, wy] = cam.toWorld((seen.x0 + seen.x1) / 2, (seen.y0 + seen.y1) / 2);
      cam.flyTo(wx - ((now.x0 + now.x1) / 2 - cam.w / 2) / s, wy - ((now.y0 + now.y1) / 2 - cam.h / 2) / s, s, 350);
      requestDraw();
    });
  }

  function lensReadout(cell) {
    const raw = w.raw, lens = state.lens, owner = raw.owner[cell], gmina = raw.counties[raw.county[cell]] || null;
    const powiat = gmina ? cityById.get(gmina.powiat) || null : null;
    const voivodeship = t("panel.voivodeship.short", { name: voivodeshipName(raw.states[owner].name) });
    const mark = { cells: lensAreaCells(raw, lens, cell) };
    dock.readout({
      place: gmina ? t("tip.place", { gmina: gmina.name, voivodeship: voivodeshipName(raw.states[owner].name) }) : voivodeship,
      value: lens.values[cell],
      actions: [
        ...(powiat ? [{ label: powiatLabel(powiat), run: () => { noteSource("map"); selectCity(powiat, { fly: true }); } }] : []),
        { label: voivodeship, run: () => selectState(owner, { fly: true }) },
      ],
      onClose: () => { if (state.highlight === mark) { state.highlight = null; requestDraw(); } },
    });
    state.highlight = mark;
    requestDraw();
  }

  let lastSelSig = "";
  function afterSelect() {
    hideTooltip();
    if (state.selectedCity || state.selectedState != null || state.selectedCell != null) dock.readout(null);
    describeCanvas();
    requestDraw();
    url.schedule();
    const sig = state.selectedCity ? `c${state.selectedCity.id}` : state.selectedState != null ? `s${state.selectedState}` : state.selectedCell != null ? `x${state.selectedCell}` : "";
    if (sig !== lastSelSig) {
      lastSelSig = sig;
      events.emit("select", state.selectedCity ? { kind: "city", city: state.selectedCity }
        : state.selectedState != null ? { kind: "state", index: state.selectedState, state: states?.[state.selectedState] ?? null, info: w.raw.states[state.selectedState] }
          : null);
    }
  }

  function stateFromHash(ref) {
    const t = String(ref ?? "").trim();
    if (!t) return -1;
    if (/^\d{1,2}$/.test(t)) return stateIndex(w, t.padStart(2, "0"));
    const k = stateIndex(w, t.toUpperCase());
    if (k >= 0) return k;
    const name = t.toLowerCase().replace(/[_+]/g, " ");
    return w.raw.states.findIndex((st, i) => (states?.[i]?.name || st.name || "").toLowerCase() === name);
  }
  let stateHashRef = null;
  const url = createHashState({
    busy: () => cam.moving && !cam.flight && !held.size,
    read() {
      const sel = state.selectedCity ? { city: state.selectedCity.id }
        : state.selectedState != null ? {
          state: stateHashRef && stateHashRef.idx === state.selectedState ? stateHashRef.raw : w.raw.states[state.selectedState]?.fips,
        } : {};
      return {
        lens: state.lens?.id || null,
        ...sel,
        at: userMoved ? (cam.flight ? [cam.flight.x1, cam.flight.y1, Math.log2(cam.flight.s1 / fitScale())]
          : [cam.x, cam.y, Math.log2(cam.scale / fitScale())]) : null,
      };
    },
    apply(p, { initial }) {
      const lens = p.lens ? lensById.get(p.lens) || null : null;
      if (lens !== state.lens || state.band) setLens(lens);
      if (lens) dock.remember(lens.id);
      const city = p.city || p.card ? cities.find((c) => c.id === (p.city || p.card)) : null;
      const sIdx = p.state ? stateFromHash(p.state) : -1;
      stateHashRef = sIdx >= 0 ? { idx: sIdx, raw: p.state } : null;
      if (city) {
        if (city !== state.selectedCity) {
          noteSource(initial ? "link" : "nav", { weak: true });
          selectCity(city, { fly: false });
          if (!p.at) frameCounty(city);
        }
        if (p.card) openCountyCard(app, city);
      } else if (sIdx >= 0) {
        if (sIdx !== state.selectedState) selectState(sIdx, { fly: !p.at });
      } else if (state.selectedCity || state.selectedState != null) clearSelection();
      if (p.card && !city) openCountyCard(app, p.card);
      if (p.at) {
        const [x, y, z] = p.at;
        const s = cam.clampScale(fitScale() * 2 ** z);
        if (initial) {
          cam.stop();
          cam.x = x;
          cam.y = y;
          cam.scale = s;
          cam.clamp();
        } else cam.flyTo(x, y, s, 650);
        userMoved = true;
      } else if (!initial && !city && sIdx < 0) {
        const h = homeView();
        cam.flyTo(h.x, h.y, h.s, 650);
        userMoved = false;
      }
      const page = almanacPage(p.almanac);
      if (page) {
        pedia.open(page);
        url.soon();
      }
      requestDraw();
    },
  });

  const setBtn = (id, html) => {
    const b = document.getElementById(id);
    if (b) b.innerHTML = html;
    return b;
  };
  setBtn("btn-share", `${icon("share", "🔗", { size: 15 })}<span class="lbl">${t("topbar.share")}</span>`);
  setBtn("btn-help", icon("help", "?", { size: 15 }));
  setBtn("btn-pedia", `${icon("pedia", "📖", { size: 16 })}<span class="lbl">${t("topbar.almanac")}</span>`);
  const searchIc = document.querySelector(".search-ic");
  if (searchIc) searchIc.innerHTML = icon("search", "🔍", { size: 14 });
  document.querySelector(".search-kbd")?.setAttribute("title", t("search.kbdTip"));

  const search = initSearch({
    cities,
    states: w.raw.states.map((s, i) => ({ name: states?.[i]?.name || s.name, abbr: s.abbr, population: states?.[i]?.population })),
    onPick(r) {
      if (r.kind === "city") { noteSource("search"); selectCity(r.city, { fly: true }); }
      else selectState(r.index, { fly: true });
    },
  });

  const toastEl = document.getElementById("toast");
  let toastTimer = 0;
  const toast = (msg) => {
    toastEl.textContent = msg;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (toastEl.hidden = true), 1800);
  };
  ui = createUi(app, {
    toast,
    onLayout: () => { onDocksChanged(); requestDraw(); events.emit("resize", { w: cam.w, h: cam.h, dpr, docks: true }); },
  });

  function renderShareMap(target, W, H) {
    const a = visibleArea();
    const [cx, cy] = cam.toWorld((a.x0 + a.x1) / 2, (a.y0 + a.y1) / 2);
    const vw = (a.x1 - a.x0) / cam.scale, vh = (a.y1 - a.y0) / cam.scale;
    const k = Math.min(2, Math.max(1, W / Math.max(1, a.x1 - a.x0)));
    const cssW = W / k, cssH = H / k;
    const snap = new Camera(world.width, world.height);
    snap.resize(cssW, cssH);
    snap.minScale = 1e-6;
    snap.maxScale = 1e6;
    const sContain = Math.min(cssW / vw, cssH / vh), sCover = Math.max(cssW / vw, cssH / vh);
    const sNoFog = Math.min(cssW / (world.width * 1.2), (cssH - 16) / (landBox.y1 - landBox.y0));
    snap.scale = Math.min(sCover, Math.max(sContain, sNoFog));
    const fw = cssW / snap.scale, fh = cssH / snap.scale;
    const inside = (c, f, W) => {
      const m = f * 0.1;
      return f >= W + 2 * m ? W / 2 : Math.min(W - f / 2 + m, Math.max(f / 2 - m, c));
    };
    snap.x = inside(cx, fw, world.width);
    snap.y = inside(cy - 14 / snap.scale, fh, world.height);
    const shot = { ...stillBanners(state, cssW), hoverCell: -1 };
    const c = target.getContext("2d");
    c.fillStyle = OCEAN_BG;
    c.fillRect(0, 0, W, H);
    const s = snap.scale;
    if (typeof snapshot?.renderToCanvas === "function") {
      snapshot.renderToCanvas(target, snap, w, shot, nation, {
        banners: false, dpr: k, scale: s, x: snap.x, y: snap.y, app, overlays: overlays.filter((o) => o.snapshot && (o.z ?? 0) < 100),
        staticLayers: staticLayers.filter((l) => l.snapshot !== false),
      });
    } else {
      const v = snap.view();
      drawStatic(c, { x0: v.x0, y0: v.y0, x1: v.x1, y1: v.y1, s, dpr: k, cssW, cssH }, w, {
        lens: state.lens, showResources: state.showResources, layers: staticLayers.filter((l) => l.snapshot !== false), app, snapshot: true,
      });
      c.setTransform(k * s, 0, 0, k * s, k * (cssW / 2 - snap.x * s), k * (cssH / 2 - snap.y * s));
      drawOverlay(c, snap, w, shot, 0);
    }
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.setTransform(k, 0, 0, k, 0, 0);
    drawBanners(c, snap, w, shot, nation.yields, nation);
    c.setTransform(1, 0, 0, 1, 0, 0);
    return true;
  }

  const shareInfo = () => ({
    renderMap: renderShareMap,
    lens: state.lens,
    formatValue: (lens, t) => formatLensValue(lens, lensValueAt(lens, t)),
    selection: state.selectedCity ? { kind: "city", name: state.selectedCity.name }
      : state.selectedState != null ? { kind: "state", name: stateName(state.selectedState) } : null,
  });
  const slug = slugify;
  const share = initShare({
    button: document.getElementById("btn-share"),
    getInfo: shareInfo,
    cardCity: () => (state.selectedCity && state.selectedCity.tier === "city" ? state.selectedCity : null),
    onCard: (city) => openCountyCard(app, city),
    beforeCopy: () => url.flush(),
    fileName: () => {
      const sel = shareInfo().selection;
      return `hexa-poland-${state.lens?.id || "terrain"}${sel ? "-" + slug(sel.name) : ""}.png`;
    },
    onToast: toast,
  });

  function focusPanel() {
    const p = document.getElementById("city-panel");
    if (!p || p.hidden) return;
    if (!p.hasAttribute("tabindex")) p.tabIndex = -1;
    p.focus({ preventScroll: true });
  }

  const reports = initYieldReports({
    nation, states, cities, lenses: lensFile.lenses,
    onState: (idx) => { selectState(idx, { fly: true }); focusPanel(); },
    onCity: (city) => { selectCity(city, { fly: true }); focusPanel(); },
    onLens: (id) => {
      const lens = lensById.get(id);
      if (!lens) return;
      if (lens !== state.lens) setLens(lens);
      dock.remember(lens.id);
    },
  });

  document.getElementById("btn-help").onclick = () => help.toggle();
  document.getElementById("btn-pedia").onclick = () => pedia.open();
  document.getElementById("legal-privacy")?.addEventListener("click", (e) => { e.preventDefault(); pedia.open("privacy"); });

  const resBtn = document.getElementById("btn-res");
  if (resBtn) {
    resBtn.hidden = !w.resources;
    resBtn.innerHTML = `${icon("resources", "⛏️", { size: 15 })}<span>${t("res.button")}</span>`;
    const sync = () => {
      resBtn.classList.toggle("active", state.showResources);
      resBtn.setAttribute("aria-pressed", String(state.showResources));
    };
    resBtn.onclick = () => {
      state.showResources = !state.showResources;
      sync();
      requestDraw();
    };
    sync();
  }
  const mmBtn = document.getElementById("btn-minimap");
  if (mmBtn) {
    mmBtn.innerHTML = icon("terrain", "🗺️", { size: 18 });
    mmBtn.onclick = () => {
      const on = !document.body.classList.contains("minimap-on");
      document.body.classList.toggle("minimap-on", on);
      mmBtn.setAttribute("aria-pressed", String(on));
      mmBtn.setAttribute("aria-label", t(on ? "minimap.hide" : "minimap.show"));
      minimap.draw();
    };
  }

  const mapToggles = createMapToggles({
    dock: document.getElementById("lens-dock"), after: resBtn, area: document.getElementById("lens-area"),
    hash: { register: url.register, update: url.schedule, value: url.value },
    onChange: () => requestDraw(),
  });
  const bordersSwitch = initBordersSwitch({
    dock: document.getElementById("lens-dock"), before: document.getElementById("btn-lenses"), area: document.getElementById("lens-area"),
    hash: { register: url.register, update: url.schedule },
    get: () => state.borders,
    set: (level) => { if (level !== state.borders) emitAction("borders", { level }); state.borders = level; requestDraw(); },
  });
  ui.addMapToggle = mapToggles.add;
  ui.mapToggles = mapToggles.list;
  ui.setMapToggle = mapToggles.set;

  const hitCity = (mx, my, pad = 0) => nearestRect(hits, mx, my, pad)?.city;
  const cellAt = (mx, my) => w.grid.cellAt(...cam.toWorld(mx, my));
  function hitResource(mx, my, reach = 0) {
    if (!state.showResources || !cache.vp) return null;
    return findResourceHit(w.grid, cache.hits, cam, cache.vp.s, mx, my, reach);
  }
  function hitLayer(mx, my, reach = 0) {
    if (!staticLayers.length) return null;
    const Rpx = w.grid.R * cam.scale;
    let xy = null;
    for (let k = staticLayers.length - 1; k >= 0; k--) {
      const l = staticLayers[k];
      if (typeof l.hit !== "function" || !layerActive(l, Rpx)) continue;
      xy ??= cam.toWorld(mx, my);
      let item = null;
      try {
        item = l.hit(xy[0], xy[1], Rpx, reach);
      } catch (err) {
        layerError(l, "hit", err);
      }
      if (item != null) return { layer: l, item };
    }
    return null;
  }
  let lastHover = { cell: -1, city: null, resource: null, layer: null, item: null };
  function emitHover(cell, city, resource, x = null, y = null, lh = null) {
    const layer = lh?.layer.id ?? null, item = lh?.item ?? null;
    if (cell === lastHover.cell && city === lastHover.city && resource === lastHover.resource && layer === lastHover.layer && item === lastHover.item) return;
    lastHover = { cell, city, resource, x, y, layer, item };
    events.emit("hover", lastHover);
  }
  let camEmitAt = 0, camTimer = 0;
  function emitCamera() {
    const now = performance.now();
    const fire = () => {
      camEmitAt = performance.now();
      camTimer = 0;
      events.emit("camera", { x: cam.x, y: cam.y, scale: cam.scale, Rpx: w.grid.R * cam.scale, moving: cam.moving });
    };
    if (now - camEmitAt >= 100) {
      clearTimeout(camTimer);
      fire();
    } else if (!camTimer) camTimer = setTimeout(fire, 100 - (now - camEmitAt));
    if (!cam.moving) {
      clearTimeout(camTimer);
      camTimer = setTimeout(fire, 120);
    }
  }
  const pointers = new Map();
  let drag = null;
  let pinch = null;
  let lastTap = null;
  let pendingTap = 0;
  let tapGuardUntil = 0;
  window.addEventListener("click", (e) => {
    if (e.target !== canvas && performance.now() < tapGuardUntil) { e.preventDefault(); e.stopPropagation(); }
  }, true);

  function hover(mx, my) {
    const city = hitCity(mx, my);
    const cell = cellAt(mx, my);
    if (cell !== state.hoverCell) {
      state.hoverCell = cell;
      requestDraw();
    }
    const lh = city ? null : hitLayer(mx, my);
    const resource = hitResource(mx, my);
    canvas.classList.toggle("clickable", !!(city || resource || (lh && typeof lh.layer.click === "function")));
    let tip = null;
    if (lh && typeof lh.layer.tooltip === "function") {
      try {
        tip = lh.layer.tooltip(lh.item);
      } catch (err) {
        layerError(lh.layer, "tooltip", err);
      }
    }
    if (city) showCityTooltip(mx, my, city);
    else if (tip != null && tip !== "") showHtmlTooltip(mx, my, tip);
    else if (cell >= 0) showCellTooltip(mx, my, w, cell, state.lens, state.showResources);
    else hideTooltip();
    if (events.has("hover")) emitHover(cell, city || w.cityByCell.get(cell) || null, resource, mx, my, lh);
  }

  canvas.addEventListener("pointerdown", (e) => {
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY, restX: e.clientX, restY: e.clientY });
    try { canvas.setPointerCapture(e.pointerId); } catch {  }
    lastMoveAt = performance.now();
    cam.stop();
    syncHold();
    if (pointers.size === 1) drag = { x0: e.clientX, y0: e.clientY, moved: false };
    else if (pointers.size === 2) {
      drag = { moved: true };
      const [a, b] = [...pointers.values()];
      pinch = { dist: Math.hypot(a.x - b.x, a.y - b.y), cx: (a.x + b.x) / 2, cy: (a.y + b.y) / 2 };
      hideTooltip();
    }
  });
  canvas.addEventListener("pointermove", (e) => {
    const p = pointers.get(e.pointerId);
    if (!p) {
      if (e.pointerType === "mouse") hover(e.clientX, e.clientY);
      return;
    }
    const dx = e.clientX - p.x, dy = e.clientY - p.y;
    p.x = e.clientX;
    p.y = e.clientY;
    if (pinch && pointers.size >= 2) {
      const [a, b] = [...pointers.values()];
      const dist = Math.hypot(a.x - b.x, a.y - b.y), cx = (a.x + b.x) / 2, cy = (a.y + b.y) / 2;
      if (pinch.dist > 0 && dist > 0) cam.zoomAt(cx, cy, dist / pinch.dist);
      gestureZoom = true;
      cam.panBy(cx - pinch.cx, cy - pinch.cy);
      pinch = { dist, cx, cy };
      moved();
      waitForPause(p);
      requestDraw();
      return;
    }
    if (drag) {
      const start = !drag.moved && leftTapSpot(drag.x0, drag.y0, p.x, p.y, e.pointerType);
      if (start) drag.moved = true;
      if (drag.moved) {
        canvas.classList.add("dragging");
        if (start) cam.panBy(p.x - drag.x0, p.y - drag.y0); else cam.panBy(dx, dy);
        moved();
        waitForPause(p);
        requestDraw();
      }
    }
  });
  canvas.addEventListener("pointerup", (e) => {
    pointers.delete(e.pointerId);
    if (pointers.size < 2) pinch = null;
    if (gestureZoom && pointers.size < 2) { gestureZoom = false; requestDraw(); }
    if (pointers.size > 0) return;
    syncHold();
    canvas.classList.remove("dragging");
    const wasTap = drag && !drag.moved;
    const wasDrag = drag && drag.moved;
    drag = null;
    if (!wasTap) {
      if (wasDrag) requestDraw();
      return;
    }
    const mx = e.clientX, my = e.clientY;
    const tap = { t: performance.now(), x: mx, y: my };
    const plan = tapPlan(lastTap, tap, e.pointerType);
    if (plan === "skip") { lastTap = null; return; }
    if (plan === "zoom") {
      clearTimeout(pendingTap);
      lastTap = null;
      cam.zoomBy(mx, my, 2);
      moved();
      requestDraw();
      return;
    }
    lastTap = tap;
    const cell = cellAt(mx, my);
    let banner = hitCity(mx, my);
    let lh = banner ? null : hitLayer(mx, my);
    let resource = hitResource(mx, my);
    const reach = e.pointerType === "touch" && !banner && !lh && !resource && !w.cityByCell.get(cell) ? touchReach(w.grid.R * cam.scale) : 0;
    if (reach) {
      banner = hitCity(mx, my, TOUCH_PLATE_PAD);
      lh = banner || state.lens ? null : hitLayer(mx, my, reach);
      resource = banner || lh || state.lens ? null : hitResource(mx, my, reach);
    }
    const city = banner || w.cityByCell.get(cell);
    const cellList = !banner && cell >= 0 ? w.citiesByCell.get(cell) : null;
    const owner = cell >= 0 ? w.raw.owner[cell] : -1;
    clearTimeout(pendingTap);
    const act = () => {
      const ev = {
        cell, city: (cellList?.length > 1 ? null : city) || null, resource, state: owner >= 0 ? owner : null, x: mx, y: my, pointerType: e.pointerType,
        layer: lh?.layer.id ?? null, item: lh?.item ?? null,
      };
      const layerClick = () => {
        if (!lh || typeof lh.layer.click !== "function") return false;
        try {
          if (lh.layer.clearsSelection && (state.selectedCity || state.selectedState != null || state.selectedCell != null)) clearSelection();
          return lh.layer.click(lh.item, ev) === true;
        } catch (err) {
          layerError(lh.layer, "click", err);
          return false;
        }
      };
      if (!modes.mode && layerClick()) return;
      if (events.emit("mapclick", ev)) return;
      if (modes.mode && layerClick()) return;
      if (cellList?.length > 1) selectCell(cell, cellList);
      else if (city) { noteSource("map"); selectCity(city); }
      else if (owner >= 0) {
        const nothing = !state.selectedCity && state.selectedState == null && state.selectedCell == null;
        if (state.lens && nothing && e.pointerType !== "mouse") lensReadout(cell);
        else if (owner !== state.selectedState) selectState(owner, { fly: isMobile() });
      } else if (state.selectedCity || state.selectedState != null || state.selectedCell != null) clearSelection();
      else dock.readout(null);
    };
    if (plan === "now") { act(); tapGuardUntil = performance.now() + TAP_GUARD_MS; }
    else pendingTap = setTimeout(act, DOUBLE_MS);
    hideTooltip();
  });
  const dropPointer = (e) => {
    if (!pointers.delete(e.pointerId)) return;
    pinch = null;
    if (gestureZoom) { gestureZoom = false; requestDraw(); }
    drag = null;
    syncHold();
    canvas.classList.remove("dragging");
  };
  canvas.addEventListener("pointercancel", dropPointer);
  canvas.addEventListener("lostpointercapture", dropPointer);
  function syncHold() {
    const hold = pointers.size > 0 || held.size > 0;
    if (state.bannerMemo.hold === hold) return;
    state.bannerMemo.hold = hold;
    if (!hold) requestDraw();
  }
  canvas.addEventListener("pointerleave", () => {
    if (pointers.size) return;
    state.hoverCell = -1;
    hideTooltip();
    requestDraw();
    if (events.has("hover")) emitHover(-1, null, null);
  });
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    const delta = e.deltaMode === 1 ? e.deltaY * 30 : e.deltaMode === 2 ? e.deltaY * 400 : e.deltaY;
    cam.zoomBy(e.clientX, e.clientY, Math.exp(-Math.max(-300, Math.min(300, delta)) * 0.0022));
    moved();
    requestDraw();
  }, { passive: false });
  canvas.addEventListener("dblclick", (e) => e.preventDefault());

  const PAN_SPEED = 750;
  const PAN_KEYS = {
    ArrowLeft: [-1, 0], a: [-1, 0], ArrowRight: [1, 0], d: [1, 0], ArrowUp: [0, -1], w: [0, -1], ArrowDown: [0, 1], s: [0, 1],
  };
  const held = new Set();
  const updatePan = () => {
    syncHold();
    let x = 0, y = 0;
    for (const k of held) { x += PAN_KEYS[k][0]; y += PAN_KEYS[k][1]; }
    cam.pan.x = Math.sign(x) * PAN_SPEED;
    cam.pan.y = Math.sign(y) * PAN_SPEED;
    if (x || y) { moved(); requestDraw(); }
  };
  const typing = (t) => t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable);
  const ownsArrows = (t) => t && t !== document.body && (t.getAttribute?.("role") === "slider" || t.closest?.("#lens-picker, #share-pop, #yield-report"));

  function escape() {
    if (help.isOpen) return help.close();
    if (search.isOpen) return search.close();
    if (share.isOpen) return share.close();
    if (reports.isOpen) return reports.close();
    if (dock.pickerOpen) return dock.closePicker();
    if (mapToggles.isOpen) return mapToggles.close();
    if (bordersSwitch.isOpen) return bordersSwitch.close();
    if (pedia.isOpen) return pedia.close();
    if (app.placeCard?.close()) return;
    if (modes.escape()) return;
    if (events.emit("escape", {})) return;
    if (state.selectedCity || state.selectedState != null || state.selectedCell != null) return clearSelection();
  }

  window.addEventListener("keydown", (e) => {
    if (e.defaultPrevented || !booted) return;
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if ((e.metaKey || e.ctrlKey) && !e.altKey && k === "k") {
      e.preventDefault();
      if (!help.isOpen && !pedia.isOpen) search.focus();
      return;
    }
    if (k === "Escape") { escape(); return; }
    if (e.metaKey || e.ctrlKey || e.altKey || typing(e.target)) return;
    if (document.querySelector(".cc-back, .finder-back:not(.leaving)")) return;
    if (k === "?") { e.preventDefault(); help.toggle(); return; }
    if (help.isOpen || pedia.isOpen) return;
    if (k === "/") {
      e.preventDefault();
      search.focus();
    } else if (PAN_KEYS[k] && !(k.startsWith("Arrow") && ownsArrows(e.target))) {
      e.preventDefault();
      held.add(k);
      updatePan();
    } else if (k === "+" || k === "=") { cam.zoomBy(cam.w / 2, cam.h / 2, 1.5); moved(); requestDraw(); }
    else if (k === "-" || k === "_") { cam.zoomBy(cam.w / 2, cam.h / 2, 1 / 1.5); moved(); requestDraw(); }
    else if (k === "l") {
      const all = [null, ...lensFile.lenses];
      const step = e.shiftKey ? -1 : 1;
      setLens(all[(all.indexOf(state.lens) + step + all.length) % all.length]);
    } else if (k === "r" && w.resources) resBtn?.click();
  });
  window.addEventListener("keyup", (e) => {
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (held.delete(k)) updatePan();
  });
  window.addEventListener("blur", () => { held.clear(); updatePan(); });
  const legal = document.getElementById("legal");
  if (legal && typeof ResizeObserver === "function") {
    new ResizeObserver(() => document.documentElement.style.setProperty("--legal-h", `${legal.offsetHeight}px`)).observe(legal);
  }
  window.addEventListener("resize", resize);
  window.addEventListener("map:fonts", () => { if (booted) requestDraw(); });
  document.addEventListener("visibilitychange", () => {
    shownEpoch++;
    if (document.hidden) return;
    if (Math.min(window.devicePixelRatio || 1, 2) !== dpr || Math.max(1, innerWidth) !== cam.w || Math.max(1, innerHeight) !== cam.h) resize();
    else requestDraw();
  });

  const dataLoads = new Map();
  function loadData(name) {
    if (!DATA_NAME.test(String(name))) return Promise.reject(new Error(`loadData: bad name "${name}"`));
    if (!dataLoads.has(name)) {
      dataLoads.set(name, loadJSON(name, true).then((d) => {
        app.data[name] = d ?? null;
        events.emit("data", { name, data: app.data[name] });
        return app.data[name];
      }));
    }
    return dataLoads.get(name);
  }
  function registerStaticLayer(l) {
    if (!l || !l.id || typeof l.draw !== "function") throw new Error("registerStaticLayer({id, z, draw(ctx, vp, w, o)})");
    const k = staticLayers.findIndex((x) => x.id === l.id);
    if (k >= 0) staticLayers.splice(k, 1);
    staticLayers.push(l);
    staticLayers.sort((a, b) => (a.z ?? 0) - (b.z ?? 0));
    cache.key = null;
    scheduleWarm();
    requestDraw();
    return () => unregisterStaticLayer(l);
  }
  function unregisterStaticLayer(idOrLayer) {
    const k = staticLayers.findIndex((x) => x === idOrLayer || x.id === idOrLayer);
    if (k < 0) return false;
    staticLayers.splice(k, 1);
    cache.key = null;
    requestDraw();
    return true;
  }
  Object.assign(app, {
    data: { world, cities, states, nation, lenses: lensFile, resources, sources: sources || [], counties: null },
    loadData,
    loadCounties: () => loadData("counties"),
    w, cam, state, cityById, lensById,
    requestDraw,
    invalidate() { cache.key = null; invalidateHighlight(); requestDraw(); },
    registerOverlay(o) {
      if (!o || typeof o.draw !== "function") throw new Error("registerOverlay({id, z, space, draw})");
      const k = overlays.findIndex((x) => x.id === o.id && o.id != null);
      if (k >= 0) overlays.splice(k, 1);
      overlays.push(o);
      overlays.sort((a, b) => (a.z ?? 0) - (b.z ?? 0));
      requestDraw();
      return () => app.unregisterOverlay(o.id ?? o);
    },
    unregisterOverlay(idOrOverlay) {
      const k = overlays.findIndex((x) => x === idOrOverlay || x.id === idOrOverlay);
      if (k >= 0) overlays.splice(k, 1);
      requestDraw();
    },
    registerStaticLayer,
    unregisterStaticLayer,
    staticLayers: () => [...staticLayers],
    layerZ: LAYER_Z,
    hitLayer: (mx, my) => {
      const h = hitLayer(mx, my);
      return h ? { layer: h.layer.id, item: h.item } : null;
    },
    setHighlight(h) { state.highlight = h || null; requestDraw(); },
    highlightBounds: (h = state.highlight) => highlightBounds(w, h),
    setResourceFilter(f) { state.resourceFilter = f || null; requestDraw(); },
    setShowResources(on) {
      if (!!on !== state.showResources && w.resources) resBtn?.click();
    },
    selectCity(city, { fly = true } = {}) {
      if (typeof city === "string") city = cityById.get(city) || null;
      return city ? selectCity(city, { fly }) : clearSelection();
    },
    selectState(ref, { fly = true } = {}) {
      const idx = stateIndex(w, ref);
      return idx >= 0 ? selectState(idx, { fly }) : clearSelection();
    },
    clearSelection,
    setLens(ref) {
      const lens = ref == null ? null : typeof ref === "string" ? lensById.get(ref) || null : ref;
      if (lens !== state.lens) setLens(lens);
      if (lens && !modes.mode) dock.remember(lens.id);
    },
    setBand,
    flyTo(x, y, scale = cam.scale, ms = 750) { flyToVisible(x, y, scale, ms); },
    fitBounds,
    home() { const h = homeView(); cam.flyTo(h.x, h.y, h.s, 750); userMoved = false; requestDraw(); },
    visibleArea: () => visibleArea(),
    isMobile,
    cellAt,
    hitResource,
    hitCity: (mx, my) => hitCity(mx, my) || null,
    on: events.on, off: events.off, emit: events.emit,
    registerMode: modes.registerMode,
    setMode: modes.setMode,
    hasMode: modes.hasMode,
    hash: { register: url.register, update: url.schedule, soon: url.soon, flush: url.flush, value: url.value },
    ui,
    panels: { city: openCityPanel, state: openStatePanel, close: closeCityPanel, element: panelEl },
    search, share, help, lensDock: dock, reports, pedia, minimap, shareInfo, url, perf,
    stats() {
      const avg = (a) => (a.length ? a.reduce((p, q) => p + q, 0) / a.length : 0);
      return { staticAvg: avg(perf.static), staticLast: perf.static.at(-1), frameAvg: avg(perf.frame), frameLast: perf.frame.at(-1) };
    },
  });
  Object.defineProperties(app, {
    mode: { get: () => modes.mode, enumerable: true },
    modeParams: { get: () => modes.modeParams, enumerable: true },
  });
  window.__app = app;

  renderTopbar(nation);
  resize();
  setLens(null);
  dock.render(null, null);
  const startHash = location.hash;
  installActions(app);
  url.applyCurrent(true);
  booted = true;
  const dropLoading = () => document.getElementById("loading")?.remove();
  requestAnimationFrame(() => requestAnimationFrame(dropLoading));
  setTimeout(dropLoading, 1500);
  initFinder(app, startHash);
  let eagerKicked = false;
  const kickEager = () => { if (!eagerKicked) { eagerKicked = true; EAGER_DATA.forEach((n) => loadData(n)); } };
  requestAnimationFrame(() => setTimeout(kickEager, 0));
  setTimeout(kickEager, 400);
  installExtensions(app);
}

main().catch((err) => {
  console.error(err);
  const el = document.getElementById("loading");
  if (!el) return;
  el.classList.add("error");
  el.textContent = t("app.error", { message: err.message });
});
