export const ACTIONS = {
  "powiat-open": ["id", "name", "from"], "powiat-time": ["id", "span"], lens: ["id"], borders: ["level"],
  "city-view": ["id"], "powiat-card": ["id"], share: ["channel"], language: ["to"], almanac: ["page"],
  source: ["id"], search: ["picked"], finder: ["used", "picked"],
};
const YN = ["yes", "no"];
export const VALUES = {
  from: ["map", "search", "finder", "link", "nav", "other"], span: ["<10s", "10-30s", "30s-2m", ">2m"],
  channel: ["copy", "image", "download", "card-copy", "x", "linkedin", "native"], picked: YN, used: YN,
  level: ["voivodeship", "powiat"], to: ["pl", "en"],
};

export function timeSpan(ms) {
  return ms < 10000 ? "<10s" : ms < 30000 ? "10-30s" : ms < 120000 ? "30s-2m" : ">2m";
}

function clean(key, v) {
  if (VALUES[key]) return VALUES[key].includes(v) ? v : undefined;
  if (typeof v === "number" && key === "id" && Number.isFinite(v)) v = String(v);
  if (typeof v !== "string") return undefined;
  v = v.trim();
  return v.length >= 1 && v.length <= 80 ? v : undefined;
}

export function checkAction(name, data = {}) {
  const keys = Object.hasOwn(ACTIONS, name) ? ACTIONS[name] : null;
  if (!keys || !data || typeof data !== "object") return null;
  const out = {};
  for (const k of Object.keys(data)) {
    const v = keys.includes(k) ? clean(k, data[k]) : undefined;
    if (v === undefined) return null;
    out[k] = v;
  }
  return { name, data: out };
}

let emit = null;
let early = [];

export function emitAction(name, data) {
  const a = checkAction(name, data);
  if (a && emit) emit("action", a);
  else if (a && early.length < 20) early.push(a);
  return a;
}

let pending = null;
export function noteSource(from, { weak = false } = {}) {
  if (weak && pending && Date.now() - pending.t < 1000) return;
  pending = { from, t: Date.now() };
}

export function installActions(app, doc = document, win = globalThis) {
  if (emit) return;
  emit = app.emit;
  let open = null;
  const close = () => {
    if (open) emitAction("powiat-time", { id: open.id, span: timeSpan(Date.now() - open.start) });
    open = null;
  };
  app.on("select", (sel) => {
    const city = sel?.kind === "city" ? sel.city : null;
    if (city && open && String(city.id) === open.id) return;
    close();
    if (!city) return;
    open = { id: String(city.id), start: Date.now() };
    emitAction("powiat-open", { id: city.id, name: city.name, from: pending && Date.now() - pending.t < 1000 ? pending.from : "other" });
    pending = null;
  });
  app.on("lens", (lens) => emitAction("lens", { id: lens?.id || "terrain" }));
  app.on("mode", (m) => { if (m?.name === "city" && m.params?.id != null) emitAction("city-view", { id: m.params.id }); });
  doc.getElementById("btn-lang")?.addEventListener("click", () =>
    emitAction("language", { to: doc.documentElement.lang === "pl" ? "en" : "pl" }));
  doc.addEventListener("click", (e) => {
    const a = e.target?.closest?.("a.src-link[data-src]");
    if (a) emitAction("source", { id: a.dataset.src });
  }, true);
  doc.addEventListener("visibilitychange", () => { if (doc.visibilityState === "hidden") close(); });
  win.addEventListener?.("pagehide", close);
  win.dispatchEvent?.(new CustomEvent("app:ready", { detail: app }));
  for (const a of early) emit("action", a);
  early = [];
}
