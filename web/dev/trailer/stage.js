import { Camera } from "../../js/camera.js";
import { prepareWorld, applyLens } from "../../js/world.js";
import { renderToCanvas } from "../../js/render/snapshot.js";
import { OCEAN_BG } from "../../js/render/map.js";
import { createModel } from "../../js/ext/layers/model.js";
import { makeLayers } from "../../js/ext/layers/layers.js";
import { buildModel, placeDistricts } from "../../js/ext/cityView/model.js";
import { cityDistricts, badgeOf } from "../../js/ext/cityView/districts.js";
import { createMapLayer } from "../../js/ext/cityView/mapLayer.js";
import { formatLensTick } from "../../js/ui/lenses.js";

const LAYER_KEYS = ["roads", "rail", "hubs", "military", "wonders", "trade"];

async function json(base, name) {
  const r = await fetch(`${base}${name}.json`);
  if (!r.ok) throw new Error(`${name}.json: HTTP ${r.status}`);
  return r.json();
}

export async function loadStage(base = "data/") {
  const names = ["world", "cities", "nation", "lenses", "sources", "resources", "states", "infrastructure", "military",
    "wonders", "trade", "districts", "citizens"];
  const vals = await Promise.all(names.map((n) => json(base, n)));
  const data = Object.fromEntries(names.map((n, i) => [n, vals[i]]));
  const w = prepareWorld(data.world, data.cities, { resources: data.resources });
  await Promise.all([w.reliefLoad, w.extrasLoad]);
  if (!(w.reliefImage && w.regionCands && w.farmSize)) throw new Error("map extras did not load (relief image, regions, farm sizes)");
  applyLens(w, null, null);
  const cityById = new Map(data.cities.map((c) => [c.id, c]));
  const lensById = new Map(data.lenses.lenses.map((l) => [l.id, l]));

  const model = createModel(w);
  for (const n of ["infrastructure", "military", "wonders", "trade"]) model.setData(n, data[n]);
  const on = Object.fromEntries(LAYER_KEYS.map((k) => [k, false]));
  const layers = makeLayers(model, on, { app: null });

  const cityBadges = new Map();
  for (const c of data.cities) {
    const b = badgeOf(data.districts, c.id);
    if (b && b.district) cityBadges.set(c.id, { label: b.label, color: b.color });
  }

  const cam = new Camera(data.world.width, data.world.height);
  const state = {
    cities: data.cities, lens: null, band: null, hoverCell: -1, selectedCity: null, selectedState: null,
    showResources: !!w.resources, highlight: null, resourceFilter: null, cityBadges, bannerFocus: null,
  };
  const overlays = [];
  const app = {
    data: { ...data, counties: null }, w, cam, state, cityById, lensById,
    registerOverlay(o) { overlays.push(o); overlays.sort((a, b) => (a.z ?? 0) - (b.z ?? 0)); return () => {}; },
    requestDraw() {}, invalidate() {},
    staticLayers: () => layers,
  };
  const cvLayer = createMapLayer(app, {});
  const cityViews = new Map();

  function cityView(id) {
    if (cityViews.has(id)) return cityViews.get(id);
    const city = cityById.get(id);
    if (!city) throw new Error(`no city ${id}`);
    const m = buildModel(app, city);
    m.cityList = data.cities;
    m.landColor = cvLayer.landColor;
    placeDistricts(m, cityDistricts(data.districts, data.military, id));
    const highlight = {
      cells: new Set(m.footprint), resources: new Set(m.sites.map((s) => s.index)), dimOthers: true,
      color: `rgb(${m.stateRGB.map((v) => v | 0).join(",")})`,
    };
    const v = { city, model: m, highlight };
    cityViews.set(id, v);
    return v;
  }

  let curLens = null;
  const R = w.grid.R;
  const stage = {
    data, w, cityById, lensById, layers, on, app, model, formatLensTick, dpr: 1.5, R,
    cityView,
    lastHits: [],
    render(canvas, view) {
      const lens = view.lens ? lensById.get(view.lens) : null;
      if (view.lens && !lens) throw new Error(`no lens ${view.lens}`);
      if (lens !== curLens) {
        applyLens(w, lens, null);
        curLens = lens;
      }
      for (const k of LAYER_KEYS) on[k] = !!view.layers?.[k];
      const cv = view.city ? cityView(view.city) : null;
      cvLayer.set(null);
      if (cv) {
        const realNow = performance.now;
        const t0 = realNow.call(performance) - (view.cityAnimMs ?? 1e7);
        performance.now = () => t0;
        try { cvLayer.set(cv.model); } finally { performance.now = realNow; }
      }
      const st = {
        ...state, lens, showResources: view.resources !== false && !!w.resources,
        highlight: cv ? cv.highlight : null,
        selectedCity: cv ? cv.city : null,
        bannerFocus: cv ? cv.city : null,
      };
      const dpr = view.dpr ?? stage.dpr;
      const cssW = canvas.width / dpr, cssH = canvas.height / dpr;
      cam.resize(cssW, cssH);
      const scale = view.rpx / R;
      cam.scale = scale;
      cam.x = view.x;
      cam.y = view.y;
      cam.fitScale = scale;
      const ctx = canvas.getContext("2d");
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.fillStyle = OCEAN_BG;
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      const labels = w.stateLabels;
      if (view.labels === false) w.stateLabels = [];
      let res;
      try {
        res = renderToCanvas(canvas, cam, w, st, data.nation, {
          dpr, fit: "same", scale, x: view.x, y: view.y, app, banners: view.banners !== false,
          staticLayers: layers, overlays: cv ? overlays.filter((o) => o.snapshot) : [],
        });
      } finally {
        w.stateLabels = labels;
      }
      stage.lastHits = res.hits;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      return res.cam;
    },
  };
  return stage;
}
