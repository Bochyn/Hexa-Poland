import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { options, sleep, BEFORE_LOAD, AFTER_BOOT, READY, worstFrame } from "./cdp.mjs";

const o = options();
const { webkit, devices } = await import(pathToFileURL(join(o.playwright, "index.mjs")).href);
const browser = await webkit.launch({ headless: true });
const out = {};
try {
  const context = await browser.newContext({ ...devices["iPhone 15"] });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e.message).slice(0, 300)));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 300)); });
  await page.addInitScript(BEFORE_LOAD);
  const started = Date.now();
  await page.goto(o.url);
  await page.waitForFunction(READY, null, { timeout: 60000 });
  out.readyMs = Date.now() - started;
  await sleep(2500);
  await page.evaluate(AFTER_BOOT);
  out.engine = `webkit ${browser.version()}`;
  out.touch = await page.evaluate(() => matchMedia("(pointer: coarse)").matches);

  out.homeRedrawMs = await page.evaluate(async () => {
    const map = await import("/js/render/map.js");
    const app = window.__app, cam = app.cam, v = cam.view(), M = 80, s = cam.scale, m = M / s, dpr = 2;
    const vp = { x0: v.x0 - m, y0: v.y0 - m, x1: v.x1 + m, y1: v.y1 + m, s, dpr, cssW: cam.w + 2 * M, cssH: cam.h + 2 * M };
    const cv = document.createElement("canvas");
    cv.width = Math.ceil(vp.cssW * dpr);
    cv.height = Math.ceil(vp.cssH * dpr);
    const ctx = cv.getContext("2d");
    const once = () => {
      const t0 = performance.now();
      map.drawStatic(ctx, { ...vp }, app.w, {
        lens: null, showResources: app.state.showResources, resourceFilter: app.state.resourceFilter, selectedCity: null, hits: {},
        borders: app.state.borders, layers: app.staticLayers(), app,
      });
      ctx.getImageData(0, 0, 1, 1);
      return performance.now() - t0;
    };
    once();
    once();
    const runs = [once(), once(), once(), once(), once()].sort((a, b) => a - b);
    return Math.round(runs[2]);
  });

  const drag = await page.evaluate(async () => {
    const cv = document.getElementById("map"), cx = innerWidth / 2, cy = Math.round(innerHeight * 0.45);
    const fire = (type, x, y) => cv.dispatchEvent(new PointerEvent(type, {
      pointerId: 7, pointerType: "touch", isPrimary: true, clientX: x, clientY: y, bubbles: true, cancelable: true, buttons: type === "pointerup" ? 0 : 1,
    }));
    const frame = () => new Promise((r) => requestAnimationFrame(r));
    const from = performance.now(), x0 = window.__app.cam.x;
    fire("pointerdown", cx + 110, cy - 40);
    for (let i = 1; i <= 40; i++) {
      fire("pointermove", cx + 110 - 6 * i, cy - 40 + 2 * i);
      await frame();
    }
    fire("pointerup", cx - 130, cy + 40);
    for (let i = 0; i < 60; i++) await frame();
    return { from, to: performance.now(), frames: window.__frames, moved: window.__app.cam.x !== x0 };
  });
  out.dragWorstFrame = worstFrame(drag.frames, drag.from, drag.to);
  out.dragMoved = drag.moved;

  const spot = await page.evaluate(() => {
    const a = window.__app, g = a.w.grid, c = a.data.cities.find((x) => x.name === "Kraków" && x.tier === "city");
    a.flyTo(g.cx(c.cell), g.cy(c.cell), 30 / g.R, 300);
    return true;
  });
  await sleep(600);
  await page.waitForFunction(() => !window.__app.cam.moving, null, { timeout: 20000 });
  await sleep(1500);
  const target = await page.evaluate(() => {
    const a = window.__app, g = a.w.grid, cx = innerWidth / 2, cy = Math.round(innerHeight * 0.45);
    for (const c of a.data.cities) {
      if (c.tier !== "city" || c.cell == null || a.w.citiesByCell.get(c.cell)?.length !== 1) continue;
      const [x, y] = a.cam.toScreen(g.cx(c.cell), g.cy(c.cell));
      const d = Math.hypot(x - cx, y - cy);
      if (d < 70 || d > 190 || y < 150 || y > innerHeight - 200 || x < 30 || x > innerWidth - 30) continue;
      if (a.hitLayer(x, y)) continue;
      return { id: (a.hitCity(x, y) || c).id, x, y };
    }
    return null;
  });
  out.tap = { wanted: target?.id ?? null, flew: spot };
  if (target) {
    await page.touchscreen.tap(target.x, target.y);
    await sleep(600);
    await page.waitForFunction(() => !window.__app.cam.moving, null, { timeout: 20000 });
    await sleep(800);
    out.tap.selected = await page.evaluate(() => window.__app.state.selectedCity?.id ?? null);
  }
  out.errors = errors.slice(0, 10);
} finally {
  await browser.close();
}
console.log(JSON.stringify(out));
