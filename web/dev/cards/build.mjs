import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import net from "node:net";
import { countySlugs } from "../../js/slug.js";
import { countyPath } from "./site.mjs";

function findChrome() {
  if (process.env.CHROME) return process.env.CHROME;
  for (const p of [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ]) {
    if (existsSync(p)) return p;
  }
  return "google-chrome";
}
const CHROME = findChrome();
const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function args(argv) {
  const o = {};
  for (let i = 0; i < argv.length; i++) {
    if (!argv[i].startsWith("--")) continue;
    const k = argv[i].slice(2);
    o[k] = k === "skip-cards" ? true : argv[++i];
  }
  return o;
}
const opt = args(process.argv.slice(2));
if (!opt.out) {
  console.error("usage: node web/dev/cards/build.mjs --out dist [--port 8773] [--serve-url URL] [--only id,id] [--skip-cards]");
  process.exit(2);
}
const outDir = resolve(opt.out);
const only = opt.only ? opt.only.split(",").map((s) => s.trim()).filter(Boolean) : null;
const port = Number(opt.port || 8773);
const siteUrl = opt["serve-url"] || `http://127.0.0.1:${port}/`;

const freePort = () => new Promise((res, rej) => {
  const s = net.createServer();
  s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(p)); });
  s.on("error", rej);
});

const dirSize = (d) => {
  let files = 0, bytes = 0;
  for (const e of readdirSync(d, { withFileTypes: true })) {
    const p = join(d, e.name);
    if (e.isDirectory()) { const r = dirSize(p); files += r.files; bytes += r.bytes; } else { files++; bytes += statSync(p).size; }
  }
  return { files, bytes };
};

const t0 = Date.now();
let server = null, chrome = null, profile = null, failed = [];
try {
  if (!opt["serve-url"]) {
    if (await fetch(siteUrl).then(() => true, () => false)) throw new Error(`port ${port} already answers; free it or pass --serve-url`);
    let spawnError = null;
    server = spawn("uv", ["run", "--frozen", "python", "-m", "pipeline", "serve", "--port", String(port)], { cwd: ROOT, stdio: "ignore" });
    server.on("error", (e) => { spawnError = e; });
    let up = false;
    for (let i = 0; i < 100 && !spawnError; i++) { try { if ((await fetch(siteUrl)).ok) { up = true; break; } } catch {} await sleep(100); }
    if (spawnError || !up) throw new Error(`preview server did not start: ${spawnError?.message ?? "timeout"}`);
  }
  profile = mkdtempSync(join(tmpdir(), "cards-chrome-"));
  const dbg = await freePort();
  chrome = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${dbg}`, `--user-data-dir=${profile}`, "--window-size=1600,1000",
    "--hide-scrollbars", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--force-device-scale-factor=1", "about:blank"], { stdio: "ignore" });
  let chromeError = null;
  chrome.on("error", (e) => { chromeError = e; });
  let targets;
  for (let i = 0; i < 100 && !chromeError; i++) {
    try { targets = await (await fetch(`http://127.0.0.1:${dbg}/json/list`)).json(); if (targets.some((t) => t.type === "page")) break; } catch {}
    await sleep(100);
  }
  const page = targets?.find((t) => t.type === "page");
  if (!page) throw new Error(`Chrome did not start${chromeError ? ": " + chromeError.message : ""}`);
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error("websocket")); });
  let seq = 0;
  const errors = [];
  const pending = new Map();
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.method === "Runtime.exceptionThrown") errors.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
    if (d.method === "Runtime.consoleAPICalled" && d.params.type === "error") errors.push(d.params.args.map((a) => a.value ?? a.description ?? "").join(" "));
    if (d.method === "Log.entryAdded" && d.params.entry.level === "error") errors.push(d.params.entry.text + " " + (d.params.entry.url || ""));
    if (d.method === "Network.loadingFailed") errors.push("net: " + d.params.errorText);
    if (d.id && pending.has(d.id)) { const { res, rej } = pending.get(d.id); pending.delete(d.id); d.error ? rej(new Error(d.error.message)) : res(d.result); }
  };
  const send = (method, params = {}) => new Promise((res, rej) => { const i = ++seq; pending.set(i, { res, rej }); ws.send(JSON.stringify({ id: i, method, params })); });
  const evaluate = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  const waitFor = async (expr, ms) => {
    const s = Date.now();
    while (Date.now() - s < ms) { if (await evaluate(expr).catch(() => false)) return; await sleep(200); }
    const state = await evaluate("JSON.stringify({href: location.href, ready: document.readyState, app: typeof window.__app, loading: document.getElementById('loading')?.textContent?.slice(0, 120)})").catch((e) => String(e));
    throw new Error(`timeout: ${expr} ${state} ${errors.slice(0, 5).join(" | ")}`);
  };

  await send("Runtime.enable");
  await send("Page.enable");
  await send("Log.enable");
  await send("Network.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false });
  for (let attempt = 1; ; attempt++) {
    errors.length = 0;
    await send("Page.navigate", { url: "about:blank" });
    await sleep(150);
    await send("Page.navigate", { url: `${siteUrl}?lang=pl` });
    try { await waitFor("!!window.__app && !!window.__app.data && !!window.__app.w", 25000); break; } catch (e) { if (attempt >= 4) throw e; console.warn(`page load attempt ${attempt} failed, retrying`); }
  }
  await evaluate("document.fonts.ready.then(() => true)");

  await evaluate(`(async () => {
    const m = await import("./js/app/share.js");
    const i = await import("./js/i18n.js");
    window.__card = async (id, l) => { i.setLang(l); return m.renderCard(id, { w: 1200, h: 630, type: "jpeg", as: "dataurl" }); };
    window.__home = (l) => { i.setLang(l); return m.renderHomeCard({ type: "jpeg", as: "dataurl" }); };
    window.__ids = m.countyIds(window.__app.data.cities);
    return true;
  })()`);
  const all = await evaluate("window.__ids");
  const ids = opt["skip-cards"] ? [] : only || all;
  if (!only && all.length !== 380) console.warn(`warning: expected 380 powiats, found ${all.length}`);
  const read = (n) => JSON.parse(readFileSync(join(ROOT, "web/data", n), "utf8"));
  const slugs = countySlugs(read("cities.json"), read("world.json").states);
  console.log(`rendering ${ids.length} cards x 2 languages from ${siteUrl}`);

  const save = (file, dataUrl) => {
    if (!dataUrl?.startsWith("data:image/jpeg;base64,")) throw new Error("no image");
    const bytes = Buffer.from(dataUrl.slice(23), "base64");
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, bytes);
    return bytes.length;
  };
  const jpegs = [];
  for (const l of ["pl", "en"]) {
    for (const id of ids) {
      try {
        const slug = slugs.get(id);
        if (!slug) throw new Error("unknown powiat id");
        jpegs.push(save(join(outDir, countyPath(l, slug), "card.jpg"), await evaluate(`window.__card(${JSON.stringify(id)}, ${JSON.stringify(l)})`)));
      } catch (e) {
        failed.push(`${l}:${id}`);
        console.error(`FAIL ${l} ${id}: ${e.message}`);
      }
    }
  }
  if (jpegs.length) {
    const sum = jpegs.reduce((a, b) => a + b, 0);
    console.log(`card JPEGs: ${jpegs.length}, total ${(sum / 1048576).toFixed(1)} MB, mean ${Math.round(sum / jpegs.length / 1024)} kB, max ${Math.round(Math.max(...jpegs) / 1024)} kB`);
  }
  for (const l of ["pl", "en"]) {
    try {
      console.log(`og-${l}.jpg ${Math.round(save(join(outDir, `og-${l}.jpg`), await evaluate(`window.__home(${JSON.stringify(l)})`)) / 1024)} kB`);
    } catch (e) { failed.push(`og-${l}`); console.error(`FAIL og-${l}: ${e.message}`); }
  }
  ws.close();
} catch (e) {
  console.error(e);
  failed.push("(setup)");
} finally {
  chrome?.kill("SIGKILL");
  server?.kill("SIGTERM");
  await sleep(300);
  if (profile) try { rmSync(profile, { recursive: true, force: true }); } catch {}
}
const secs = ((Date.now() - t0) / 1000).toFixed(1);
let stat = { files: 0, bytes: 0 };
try { stat = dirSize(outDir); } catch {}
console.log(`done in ${secs} s: ${stat.files} files, ${(stat.bytes / 1048576).toFixed(1)} MB in ${opt.out}, failed ${failed.length}${failed.length ? " [" + failed.join(",") + "]" : ""}`);
process.exit(failed.length ? 1 : 0);
