import { createModel } from "./model.js";
import { makeLayers } from "./layers.js";
import { tips } from "./tips.js";
import { createRoadLayer } from "../../render/roads.js";
import { openRoadPanel, closeRoadPanel } from "../../ui/roadPanel.js";
import { installPlaceCard } from "../../ui/placeCard.js";
import { t } from "../../i18n.js";
import "./texts.js";

const TOGGLES = [
  { id: "roads", icon: "t-road", def: true, file: "roads", layers: ["roads", "road-plates"] },
  { id: "hubs", icon: "d-harbor", def: true, file: "infrastructure", layers: ["hubs"] },
  { id: "military", icon: "m-army", def: true, file: "military", layers: ["forts", "restricted", "plates"] },
  { id: "wonders", icon: "w-landmark", def: true, file: "wonders", layers: ["wonders", "protected", "plates"] },
];
const FILES = ["roads", "infrastructure", "military", "wonders"];

export async function install(app) {
  const model = createModel(app.w);
  const on = Object.fromEntries(TOGGLES.map((tg) => [tg.id, tg.def]));
  const layers = makeLayers(model, on, { tips, app });
  const placeCard = installPlaceCard(app);
  app.placeCard = placeCard;
  for (const l of layers) {
    if (l.id !== "hubs" && l.id !== "forts" && l.id !== "wonders") continue;
    l.click = (item, ev) => placeCard.openForItem(l.id, item, ev);
  }
  for (const l of layers) app.registerStaticLayer(l);
  const roadLayer = createRoadLayer(app, {
    visible: () => on.roads,
    onOpen: (id) => { const road = roadLayer.road(id); if (road) openRoadPanel(app, road); },
  });
  app.on("mapclick", (ev) => {
    closeRoadPanel();
    if (app.mode) return false;
    if (ev.resource && placeCard.usable && placeCard.openForResource(ev.resource, ev)) return true;
    placeCard.close();
    return false;
  });
  app.on("escape", () => closeRoadPanel() || placeCard.close());
  let dwell = 0;
  app.on("hover", (h) => {
    clearTimeout(dwell);
    if (h?.resource || h?.layer === "hubs" || h?.layer === "forts" || h?.layer === "wonders") dwell = setTimeout(() => placeCard.prefetch(), 150);
  });
  document.getElementById("map")?.addEventListener("pointerdown", (e) => {
    if (e.pointerType !== "touch" || placeCard.ready) return;
    const hit = app.hitLayer?.(e.clientX, e.clientY);
    if (app.hitResource?.(e.clientX, e.clientY) || (hit && ["hubs", "forts", "wonders"].includes(hit.layer))) placeCard.prefetch();
  }, { passive: true });
  app.on("mode", (m) => { if (!m?.name) placeCard.close(); });

  await Promise.all(FILES.map(async (name) => {
    let data = app.data[name];
    if (data === undefined) {
      try {
        data = await app.loadData(name);
      } catch (err) {
        console.warn(`map layers: ${name} failed to load`, err);
        data = null;
      }
    }
    model.setData(name, data);
  }));
  app.requestDraw();

  for (const tg of TOGGLES) {
    if (!app.data[tg.file] || (tg.has && !tg.has(app.data[tg.file]))) continue;
    app.ui.addMapToggle({
      id: tg.id, label: t(`layers.${tg.id}`), icon: tg.icon, title: t(`layers.${tg.id}.tip`), default: tg.def,
      get: () => on[tg.id],
      set: (v) => {
        on[tg.id] = !!v;
        app.requestDraw();
      },
    });
  }

  app.mapArt = { model, on, layers, roadLayer };
}
