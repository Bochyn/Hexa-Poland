import { launchChrome, connect, options, sleep, BEFORE_LOAD, AFTER_BOOT, READY, between, worstFrame } from "./cdp.mjs";

const o = options();
const cpu = Number(o.cpu || 1), gpu = o.gpu !== "off";
const W = 390, H = 844, cx = W / 2, cy = Math.round(H * 0.45);
const AGENT = "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36";
const chrome = await launchChrome(o.chrome, { gpu });
const out = { cpu, gpu };
let page = null;
try {
  page = await connect(chrome.port);
  const { send, run } = page;
  await send("Page.enable");
  await send("Runtime.enable");
  await send("Network.enable");
  await send("Network.setCacheDisabled", { cacheDisabled: true });
  await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 3, mobile: true });
  await send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
  await send("Emulation.setUserAgentOverride", { userAgent: AGENT });
  await send("Emulation.setCPUThrottlingRate", { rate: cpu });
  await send("Page.addScriptToEvaluateOnNewDocument", { source: BEFORE_LOAD });
  const started = Date.now();
  await send("Page.navigate", { url: o.url });
  let ready = false;
  for (let i = 0; i < 1200 && !ready; i++) {
    ready = await run(READY).catch(() => false);
    if (!ready) await sleep(50);
  }
  if (!ready) throw new Error("the map did not start");
  out.readyMs = Date.now() - started;
  await sleep(2500);
  await run(AFTER_BOOT);
  out.touch = await run(`matchMedia("(pointer: coarse)").matches`);

  const now = () => run("performance.now()");
  const touch = (type, points) => send("Input.dispatchTouchEvent", {
    type, touchPoints: points.map(([x, y], id) => ({ x: Math.round(x), y: Math.round(y), id, radiusX: 8, radiusY: 8, force: 1 })),
  });
  const still = async () => {
    for (let i = 0; i < 300; i++) {
      if (!(await run("window.__app.cam.moving"))) return;
      await sleep(50);
    }
  };
  const flyTo = async (name, rpx) => {
    await run(`(() => {
      const a = window.__app, g = a.w.grid, c = a.data.cities.find((x) => x.name === ${JSON.stringify(name)} && x.tier === "city");
      a.flyTo(g.cx(c.cell), g.cy(c.cell), ${rpx} / g.R, 300);
      return true;
    })()`);
    await sleep(200);
    await still();
    await sleep(1600);
  };
  const count = async (from, to) => {
    const [stamps, frames] = await run("[window.__redraws, window.__frames]");
    return { redraws: between(stamps, from, to), worst: worstFrame(frames, from, to) };
  };

  await flyTo("Kraków", 30);
  const drag0 = await now();
  await touch("touchStart", [[cx + 110, cy - 40]]);
  for (let i = 1; i <= 30; i++) {
    await touch("touchMove", [[cx + 110 - 8 * i, cy - 40 + 3 * i]]);
    await sleep(16);
  }
  const drag1 = await now();
  await touch("touchEnd", []);
  await sleep(1800);
  const drag2 = await now();
  const dragMoving = await count(drag0, drag1), dragAfter = await count(drag1, drag2);
  out.drag = { redrawsMoving: dragMoving.redraws, worstFrameMoving: dragMoving.worst, redrawsAfter: dragAfter.redraws };

  const pinch0 = await now();
  await touch("touchStart", [[cx - 130, cy], [cx + 130, cy]]);
  for (let i = 1; i <= 30; i++) {
    const d = 130 - 3 * i;
    await touch("touchMove", [[cx - d, cy], [cx + d, cy]]);
    await sleep(16);
  }
  const pinch1 = await now();
  await touch("touchEnd", []);
  await sleep(1800);
  const pinch2 = await now();
  const pinchMoving = await count(pinch0, pinch1), pinchAfter = await count(pinch1, pinch2);
  out.pinch = { redrawsMoving: pinchMoving.redraws, worstFrameMoving: pinchMoving.worst, redrawsAfter: pinchAfter.redraws };

  await flyTo("Kraków", 30);
  const spot = await run(`(() => {
    const a = window.__app, g = a.w.grid;
    for (const c of a.data.cities) {
      if (c.tier !== "city" || c.cell == null || a.w.citiesByCell.get(c.cell)?.length !== 1) continue;
      const [x, y] = a.cam.toScreen(g.cx(c.cell), g.cy(c.cell));
      const d = Math.hypot(x - ${cx}, y - ${cy});
      if (d < 70 || d > 190 || y < 150 || y > 560 || x < 30 || x > ${W - 30}) continue;
      if (a.hitLayer(x, y)) continue;
      return { id: (a.hitCity(x, y) || c).id, x, y };
    }
    return null;
  })()`);
  out.tap = { wanted: spot?.id ?? null };
  if (spot) {
    const tap0 = await now();
    await touch("touchStart", [[spot.x, spot.y]]);
    await sleep(40);
    await touch("touchEnd", []);
    await sleep(300);
    await still();
    const tap1 = await now();
    await sleep(1800);
    const tap2 = await now();
    const flying = await count(tap0, tap1), landed = await count(tap1, tap2);
    Object.assign(out.tap, {
      selected: await run("window.__app.state.selectedCity?.id ?? null"),
      panel: await run(`!document.getElementById("city-panel").hidden`),
      redrawsFlying: flying.redraws, worstFrameFlying: flying.worst, redrawsAfter: landed.redraws,
    });
  }

  await run(`(window.__app.setMode("city", { id: window.__app.state.selectedCity?.id || window.__app.data.cities.find((x) => x.tier === "city").id }), true)`);
  await sleep(600);
  await still();
  await sleep(1200);
  out.view = { mode: await run("window.__app.mode ?? null"), dock: await run(`!!document.querySelector(".app-dock:not([hidden])")`) };
  await run(`(window.__app.setMode(null), true)`);
  await sleep(500);
  await still();
  await sleep(1200);
  out.view.closedTo = await run("window.__app.mode ?? null");

  const far = (name) => run(`(() => {
    const a = window.__app, g = a.w.grid, c = a.data.cities.find((x) => x.name === ${JSON.stringify(name)} && x.tier === "city");
    a.flyTo(g.cx(c.cell), g.cy(c.cell), 30 / g.R, 300);
    return true;
  })()`);

  await flyTo("Kraków", 30);
  await far("Gdańsk");
  await sleep(350);
  const rest0 = await now();
  await touch("touchStart", [[cx, cy]]);
  await sleep(1100);
  const rest1 = await now();
  await touch("touchEnd", []);
  await sleep(1200);
  out.rest = { redrawsResting: (await count(rest0, rest1)).redraws, stopped: !(await run("window.__app.cam.moving")) };

  const finger = (moves, before = "") => run(`(async () => {
    const cv = document.getElementById("map"), moves = ${JSON.stringify(moves)}, pace = window.__app.perf.pace;
    const fire = (type, [x, y]) => cv.dispatchEvent(new PointerEvent(type, {
      pointerId: 9, pointerType: "touch", isPrimary: true, clientX: x, clientY: y, bubbles: true, cancelable: true, buttons: type === "pointerup" ? 0 : 1,
    }));
    const frame = () => new Promise((r) => requestAnimationFrame(r));
    ${before}
    const quickBefore = !pace.slow;
    fire("pointerdown", moves[0]);
    fire("pointermove", moves[1]);
    const from = performance.now();
    for (const spot of moves.slice(2)) {
      await frame();
      fire("pointermove", spot);
    }
    await frame();
    const to = performance.now(), slowAfter = pace.slow;
    fire("pointerup", moves[moves.length - 1]);
    return { quickBefore, slowAfter, redraws: window.__redraws.filter((t) => t >= from && t < to).length };
  })()`);

  await flyTo("Kraków", 30);
  await far("Gdańsk");
  await sleep(350);
  const trembling = [[cx, cy], [cx + 40, cy]];
  for (let i = 0; i < 70; i++) trembling.push([cx + 40 + (i % 2 ? 1 : -1), cy]);
  const tremble = await finger(trembling);
  await sleep(1200);
  out.tremble = { redrawsResting: tremble.redraws, stopped: !(await run("window.__app.cam.moving")) };

  await flyTo("Kraków", 30);
  const leaps = await finger([[340, 300], [205, 300], [70, 300], [205, 300], [340, 300], [205, 300], [70, 300]], "pace.note(1); pace.note(1); pace.note(1);");
  await sleep(1800);
  out.mistaken = { quickBefore: leaps.quickBefore, redrawsMoving: leaps.redraws, slowAfter: leaps.slowAfter };

  await flyTo("Kraków", 30);
  await far("Gdańsk");
  await sleep(150);
  const lens0 = await now();
  await run(`(window.__app.setLens(window.__app.data.lenses.lenses[0].id), true)`);
  await sleep(100);
  await still();
  const landed = await now();
  await sleep(1500);
  const first = (await run("window.__redraws")).find((t) => t >= lens0);
  out.lens = {
    on: await run("window.__app.state.lens?.id ?? null"),
    redrawAfterMs: first == null ? null : Math.round(first - lens0), landedAfterMs: Math.round(landed - lens0),
  };

  out.staticMs = Math.round(await run(`(() => { const a = [...window.__app.perf.static].sort((x, y) => x - y); return a.length ? a[Math.floor(a.length / 2)] : 0; })()`));
  out.pace = Math.round(await run("window.__app.perf.pace.cost"));
  out.slow = await run("window.__app.perf.pace.slow");
  out.errors = page.errors.slice(0, 10);
} finally {
  page?.close();
  await chrome.stop();
}
console.log(JSON.stringify(out));
