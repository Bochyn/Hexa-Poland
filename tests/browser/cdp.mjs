import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export function options(argv = process.argv) {
  const out = {};
  for (let i = 2; i + 1 < argv.length; i += 2) out[argv[i].replace(/^--/, "")] = argv[i + 1];
  return out;
}

export async function launchChrome(path, { gpu = true } = {}) {
  const dir = mkdtempSync(join(tmpdir(), "hexa-browser-"));
  const flags = [
    "--headless=new", "--remote-debugging-port=0", `--user-data-dir=${dir}`, "--no-first-run", "--no-default-browser-check",
    "--disable-background-networking", "--disable-component-update", "--disable-sync", "--mute-audio", "--hide-scrollbars",
    "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows",
    "--window-size=600,1000", ...(gpu ? [] : ["--disable-gpu"]), "about:blank",
  ];
  const proc = spawn(path, flags, { stdio: "ignore" });
  const portFile = join(dir, "DevToolsActivePort");
  for (let i = 0; i < 400 && !existsSync(portFile); i++) await sleep(50);
  const stop = async () => {
    proc.kill("SIGTERM");
    await sleep(300);
    try { rmSync(dir, { recursive: true, force: true }); } catch {  }
  };
  if (!existsSync(portFile)) {
    await stop();
    throw new Error("Chrome did not open its debugging port");
  }
  return { port: Number(readFileSync(portFile, "utf8").split("\n")[0]), stop };
}

export async function connect(port) {
  let pages = [];
  for (let i = 0; i < 200 && !pages.length; i++) {
    try {
      pages = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).filter((t) => t.type === "page");
    } catch {  }
    if (!pages.length) await sleep(50);
  }
  if (!pages.length) throw new Error("Chrome has no page to drive");
  const ws = new WebSocket(pages[0].webSocketDebuggerUrl);
  await new Promise((open, fail) => { ws.onopen = open; ws.onerror = fail; });
  let id = 0;
  const pending = new Map();
  const errors = [];
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.id && pending.has(d.id)) {
      const { done, fail } = pending.get(d.id);
      pending.delete(d.id);
      if (d.error) fail(new Error(JSON.stringify(d.error))); else done(d.result);
      return;
    }
    if (d.method === "Runtime.exceptionThrown") errors.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
    if (d.method === "Runtime.consoleAPICalled" && d.params.type === "error") errors.push(d.params.args.map((a) => a.value ?? a.description).join(" "));
  };
  const send = (method, params = {}) => new Promise((done, fail) => {
    const i = ++id;
    pending.set(i, { done, fail });
    ws.send(JSON.stringify({ id: i, method, params }));
  });
  const run = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || JSON.stringify(r.exceptionDetails));
    return r.result.value;
  };
  return { send, run, errors, close: () => ws.close() };
}

export const BEFORE_LOAD = `
try { localStorage.setItem("pwh.finder.seen", "1"); } catch (err) {}
window.__frames = [];
(() => {
  let last = performance.now();
  const tick = (t) => {
    window.__frames.push([t, t - last]);
    if (window.__frames.length > 6000) window.__frames.shift();
    last = t;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
})();
`;

export const AFTER_BOOT = `(() => {
  const list = window.__app.perf.static, push = list.push.bind(list);
  window.__redraws = [];
  list.push = (ms) => { window.__redraws.push(performance.now()); return push(ms); };
  return true;
})()`;

export const READY = `!document.getElementById("loading") && !!window.__app && !!window.__app.w.reliefImage`;

export const between = (stamps, from, to) => stamps.filter((t) => t >= from && t < to).length;

export const worstFrame = (frames, from, to) => Math.round(Math.max(0, ...frames.filter(([t]) => t >= from && t < to).map(([, dt]) => dt)));
