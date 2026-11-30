import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { mkdtempSync, mkdirSync, readFileSync, writeFileSync, rmSync, existsSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve, extname, dirname, sep } from "node:path";
import { fileURLToPath } from "node:url";
import net from "node:net";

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
const WEB = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const arg = (name, dflt) => { const i = process.argv.indexOf(`--${name}`); return i < 0 ? dflt : (process.argv[i + 1]?.startsWith("--") || process.argv[i + 1] == null ? true : process.argv[i + 1]); };
const PORT = Number(arg("port", 8766));
const OUT = resolve(arg("out", "out/trailer"));
const LANGS = arg("lang", "both") === "both" ? ["en", "pl"] : [arg("lang")];
const STILLS = typeof arg("stills", false) === "string" ? arg("stills").split(",").map(Number) : null;
const ALL_FRAMES = arg("frames", false) === true;
const SOUND = arg("sound", "1") !== "0";
mkdirSync(OUT, { recursive: true });

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".css": "text/css", ".png": "image/png", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
const server = createServer((req, res) => {
  const path = decodeURIComponent(new URL(req.url, "http://x").pathname);
  const file = resolve(WEB, "." + (path.endsWith("/") ? path + "index.html" : path));
  if ((file !== WEB && !file.startsWith(WEB + sep)) || !existsSync(file) || !statSync(file).isFile()) { res.writeHead(404).end("not found"); return; }
  res.writeHead(200, { "content-type": TYPES[extname(file)] || "application/octet-stream" }).end(readFileSync(file));
});
await new Promise((r) => server.listen(PORT, "127.0.0.1", r));

const freePort = () => new Promise((res, rej) => {
  const s = net.createServer();
  s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(p)); });
  s.on("error", rej);
});

const profile = mkdtempSync(join(tmpdir(), "trailer-chrome-"));
const cdpPort = await freePort();
const chrome = spawn(CHROME, [
  "--headless=new", `--remote-debugging-port=${cdpPort}`, `--user-data-dir=${profile}`, "--window-size=1920,1080",
  "--hide-scrollbars", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--force-device-scale-factor=1",
  "--autoplay-policy=no-user-gesture-required", "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
  "--disable-backgrounding-occluded-windows", "about:blank",
], { stdio: "ignore" });

const log = { port: PORT, runs: [] };
let exitCode = 0;
try {
  let targets;
  for (let i = 0; i < 100; i++) {
    try { targets = await (await fetch(`http://127.0.0.1:${cdpPort}/json/list`)).json(); if (targets.some((t) => t.type === "page")) break; } catch {}
    await sleep(100);
  }
  const page = targets?.find((t) => t.type === "page");
  if (!page) throw new Error("Chrome did not start");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error("ws")); });
  let id = 0, cur = null;
  const pending = new Map();
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.id && pending.has(d.id)) { const { res, rej } = pending.get(d.id); pending.delete(d.id); d.error ? rej(new Error(d.error.message)) : res(d.result); return; }
    if (!cur) return;
    if (d.method === "Runtime.consoleAPICalled" && ["error", "warning"].includes(d.params.type)) cur.console.push(`${d.params.type}: ${d.params.args.map((a) => a.value ?? a.description ?? "").join(" ")}`);
    else if (d.method === "Runtime.exceptionThrown") cur.exceptions.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
    else if (d.method === "Log.entryAdded" && ["error", "warning"].includes(d.params.entry.level)) cur.console.push(`${d.params.entry.level}: ${d.params.entry.text} ${d.params.entry.url || ""}`);
    else if (d.method === "Network.requestWillBeSent") cur.requests.push(d.params.request.url);
  };
  const send = (method, params = {}) => new Promise((res, rej) => { const i = ++id; pending.set(i, { res, rej }); ws.send(JSON.stringify({ id: i, method, params })); });
  const ev = async (expr) => {
    const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  await Promise.all(["Page.enable", "Runtime.enable", "Log.enable", "Network.enable"].map((m) => send(m)));
  await send("Emulation.setDeviceMetricsOverride", { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });

  for (const lang of LANGS) {
    cur = { lang, console: [], exceptions: [], requests: [] };
    const run = { lang };
    await send("Page.navigate", { url: `http://127.0.0.1:${PORT}/dev/trailer.html?lang=${lang}` });
    for (let i = 0; ; i++) {
      const phase = await ev(`window.__trailer?.state?.phase ?? "none"`).catch(() => "none");
      if (phase === "ready") break;
      if (phase === "error") throw new Error("trailer page: " + (await ev(`window.__trailer.state.error`)));
      if (i > 600) throw new Error("trailer page did not become ready");
      await sleep(200);
    }
    run.h264 = await ev(`VideoEncoder.isConfigSupported({ codec: "avc1.640028", width: 1920, height: 1080, bitrate: 5e6, framerate: 30 }).then((s) => !!s.supported)`).catch(() => false);
    const frames = await ev(`window.__trailer.sb.frames`);
    const save = (name, dataUrl) => writeFileSync(join(OUT, name), Buffer.from(dataUrl.replace(/^data:image\/png;base64,/, ""), "base64"));

    if (STILLS) {
      for (const f of STILLS) save(`still-${lang}-${String(f).padStart(4, "0")}.png`, await ev(`window.__trailer.png(${f})`));
    } else {
      let rendered = false;
      if (!ALL_FRAMES && run.h264) {
        const t0 = Date.now();
        await ev(`window.__trailer.render({ sound: ${SOUND} }).then(() => { window.__done = true; }, (e) => { window.__done = String(e); }); true`);
        for (;;) {
          await sleep(2000);
          const st = await ev(`({ done: window.__done ?? null, ...window.__trailer.state })`);
          if (st.done) { if (st.done !== true) throw new Error("render failed: " + st.done); break; }
          if (st.frame && st.frame % 120 < 24) process.stdout.write(`\r${lang}: frame ${st.frame}/${st.frames}   `);
        }
        run.ms = Date.now() - t0;
        const size = await ev(`window.__trailer.blob.size`);
        const chunks = [];
        for (let off = 0; off < size; off += 1 << 20) chunks.push(Buffer.from(await ev(`window.__trailer.bytes(${off}, ${1 << 20})`), "base64"));
        const file = join(OUT, `trailer-${lang}.mp4`);
        writeFileSync(file, Buffer.concat(chunks));
        run.bytes = size;
        run.state = await ev(`window.__trailer.state`);
        rendered = true;
        console.log(`\n${lang}: ${file} ${(size / 1e6).toFixed(1)} MB in ${(run.ms / 1000).toFixed(0)} s`);
      }
      if (!rendered) {
        const dir = join(OUT, `frames-${lang}`);
        mkdirSync(dir, { recursive: true });
        for (let f = 0; f < frames; f++) save(join(`frames-${lang}`, `${String(f).padStart(4, "0")}.png`), await ev(`window.__trailer.png(${f})`));
        run.framesDir = dir;
        console.log(`${lang}: ${frames} PNG frames in ${dir} (H.264 encoder in the browser: ${run.h264})`);
      }
    }
    const foreign = cur.requests.filter((u) => { try { const x = new URL(u); return !/^(data|blob|about):$/.test(x.protocol) && x.hostname !== "127.0.0.1"; } catch { return false; } });
    run.spots = await ev("window.__trailer.spots");
    run.console = cur.console; run.exceptions = cur.exceptions; run.requests = cur.requests.length; run.foreign = foreign;
    if (cur.exceptions.length) exitCode = 1;
    log.runs.push(run);
    cur = null;
  }
  writeFileSync(join(OUT, "render-log.json"), JSON.stringify(log, null, 2));
  console.log(JSON.stringify(log.runs.map((r) => ({ lang: r.lang, h264: r.h264, ms: r.ms, bytes: r.bytes, console: r.console?.length, exceptions: r.exceptions?.length, foreign: r.foreign?.length })), null, 1));
  ws.close();
} catch (e) {
  console.error(e);
  exitCode = 1;
} finally {
  chrome.kill("SIGKILL");
  server.close();
  await sleep(200);
  try { rmSync(profile, { recursive: true, force: true }); } catch {}
}
process.exit(exitCode);
