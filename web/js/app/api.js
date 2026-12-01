import { parseHash, formatHash } from "./urlstate.js";
import { icon } from "../ui/icon.js";
import { afterLeave } from "../ui/motion.js";
import { attachSheet, resetSheet } from "../ui/sheet.js";
import { hasIcon } from "../icons.js";
import { esc } from "../format.js";
import { t } from "../i18n.js";

export function createEmitter() {
  const handlers = new Map();
  const on = (name, fn) => {
    if (!handlers.has(name)) handlers.set(name, []);
    handlers.get(name).push(fn);
    return () => off(name, fn);
  };
  const off = (name, fn) => {
    const list = handlers.get(name);
    if (!list) return;
    const k = list.indexOf(fn);
    if (k >= 0) list.splice(k, 1);
  };
  const emit = (name, payload) => {
    const list = handlers.get(name);
    if (!list || !list.length) return false;
    for (const fn of [...list]) {
      try {
        if (fn(payload) === true) return true;
      } catch (err) {
        console.error(`app "${name}" handler failed`, err);
      }
    }
    return false;
  };
  const has = (name) => !!handlers.get(name)?.length;
  return { on, off, emit, has };
}

const CORE_KEYS = new Set(["lens", "city", "state", "at"]);
const DEBOUNCE_MS = 350;

export function createHashState(opts) {
  const extras = new Map();
  let timer = 0;
  let lastWritten = location.hash;
  let applying = false;

  const params = (hash) => new URLSearchParams(String(hash || "").replace(/^#/, ""));
  const readExtras = () => {
    const out = [];
    for (const [key, h] of extras) {
      let v = null;
      try {
        v = h.get();
      } catch (err) {
        console.error(`hash key "${key}" get() failed`, err);
      }
      if (v != null && v !== "") out.push([key, String(v)]);
    }
    return out;
  };
  const format = (core, ex) => {
    const base = formatHash(core);
    const tail = ex.map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`).join("&");
    if (!tail) return base;
    return base ? `${base}&${tail}` : `#${tail}`;
  };
  const sig = (core, ex) => `${core.lens || ""}|${core.city || ""}|${core.state || ""}|${ex.map((e) => e.join("=")).join("&")}`;
  const hashSig = (hash) => {
    const p = params(hash);
    const ex = [...extras.keys()].filter((k) => p.get(k)).map((k) => [k, p.get(k)]);
    return sig(parseHash(hash), ex);
  };
  let entrySig = hashSig(location.hash);

  function write(force = false) {
    timer = 0;
    if (applying) return;
    if (!force && opts.busy?.()) return schedule();
    const core = opts.read();
    const ex = readExtras();
    const hash = format(core, ex);
    if (hash === location.hash || (!hash && !location.hash)) {
      lastWritten = location.hash;
      return;
    }
    const url = location.pathname + location.search + (hash || "");
    const s = sig(core, ex);
    try {
      if (s !== entrySig) history.pushState(null, "", url);
      else history.replaceState(null, "", url);
    } catch {
    }
    entrySig = s;
    lastWritten = location.hash;
  }

  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(() => write(), DEBOUNCE_MS);
  }

  function setExtra(key, h, value) {
    try {
      h.set(value);
    } catch (err) {
      console.error(`hash key "${key}" set() failed`, err);
    }
  }

  function applyCurrent(initial = false) {
    const p = params(location.hash);
    applying = true;
    try {
      opts.apply(parseHash(location.hash), { initial });
      for (const [key, h] of extras) setExtra(key, h, p.get(key));
    } finally {
      applying = false;
    }
    entrySig = hashSig(location.hash);
    lastWritten = location.hash;
  }

  const onNav = () => {
    if (location.hash === lastWritten) return;
    clearTimeout(timer);
    applyCurrent(false);
  };
  window.addEventListener("popstate", onNav);
  window.addEventListener("hashchange", onNav);

  function register(key, h) {
    if (CORE_KEYS.has(key)) throw new Error(`hash key "${key}" is reserved`);
    if (!h || typeof h.get !== "function" || typeof h.set !== "function") throw new Error("hash.register needs {get, set}");
    extras.set(key, h);
    const v = params(location.hash).get(key);
    if (v != null) {
      queueMicrotask(() => {
        if (extras.get(key) !== h) return;
        applying = true;
        try {
          setExtra(key, h, v);
        } finally {
          applying = false;
        }
        entrySig = hashSig(location.hash);
      });
    }
    return () => {
      if (extras.get(key) === h) extras.delete(key);
    };
  }

  return {
    schedule,
    soon() {
      clearTimeout(timer);
      timer = setTimeout(() => write(), 0);
    },
    applyCurrent,
    register,
    flush() {
      clearTimeout(timer);
      write(true);
    },
    value: (key) => params(location.hash).get(key),
  };
}

export function createModes(app) {
  const modes = new Map();
  let current = null, params = null;
  function registerMode(name, def) {
    if (!name || !def || typeof def.enter !== "function") throw new Error("registerMode(name, {enter, exit})");
    modes.set(name, def);
    return () => {
      if (current === name) setMode(null);
      modes.delete(name);
    };
  }
  function setMode(name, p = {}) {
    if (name != null && !modes.has(name)) {
      console.warn(`unknown mode "${name}"`);
      return false;
    }
    const prev = current;
    if (prev) {
      try {
        modes.get(prev)?.exit?.();
      } catch (err) {
        console.error(`mode "${prev}" exit() failed`, err);
      }
    }
    current = name ?? null;
    params = name ? p || {} : null;
    if (current) {
      try {
        modes.get(current).enter(params);
      } catch (err) {
        console.error(`mode "${current}" enter() failed`, err);
      }
    }
    app.emit("mode", { name: current, prev, params });
    (app.hash?.soon || app.hash?.update)?.();
    app.requestDraw?.();
    return true;
  }
  function escape() {
    if (!current) return false;
    const def = modes.get(current);
    let keep = false;
    try {
      keep = def?.onEscape?.() === true;
    } catch (err) {
      console.error(`mode "${current}" onEscape() failed`, err);
    }
    if (!keep) setMode(null);
    return true;
  }
  return {
    registerMode,
    setMode,
    escape,
    get mode() { return current; },
    get modeParams() { return params; },
    hasMode: (name) => modes.has(name),
  };
}

export function createUi(app, { toast, onLayout }) {
  const docks = { left: null, right: null };
  const dockClose = { left: null, right: null };
  const widths = { left: 0, right: 0 };
  const isPhone = () => matchMedia("(max-width: 700px)").matches;

  const open = { left: false, right: false };
  function layout() {
    let changed = false;
    for (const side of ["left", "right"]) {
      const el = docks[side];
      const isOpen = !!(el && !el.hidden);
      const wpx = isOpen && !isPhone() ? el.offsetWidth : 0;
      if (wpx !== widths[side] || isOpen !== open[side]) changed = true;
      widths[side] = wpx;
      open[side] = isOpen;
    }
    if (changed) {
      for (const side of ["left", "right"]) {
        document.body.style.setProperty(`--dock-${side}`, `${widths[side] ? widths[side] + 8 : 0}px`);
      }
      document.body.classList.toggle("dock-open", !!(open.left || open.right));
      onLayout?.();
    }
  }
  const ro = typeof ResizeObserver === "function" ? new ResizeObserver(() => layout()) : null;

  function dock(side = "left", { width = 380, label = "", onClose = null } = {}) {
    if (side !== "left" && side !== "right") throw new Error('dock side must be "left" or "right"');
    let el = docks[side];
    const wasHidden = !el || el.hidden;
    if (!el) {
      el = document.createElement("aside");
      el.id = `app-dock-${side}`;
      el.className = `panel app-dock app-dock-${side}`;
      el.dataset.side = side;
      el.setAttribute("role", "region");
      document.body.appendChild(el);
      docks[side] = el;
      attachSheet(el, {
        onClose: () => (dockClose[side] ? dockClose[side]() : (app.mode ? app.setMode(null) : undock(side))),
      });
      ro?.observe(el);
    }
    dockClose[side] = onClose;
    if (label) el.setAttribute("aria-label", label);
    el.style.setProperty("--dock-w", `${Math.max(200, Math.round(width))}px`);
    el.hidden = false;
    if (wasHidden) resetSheet(el);
    layout();
    return el;
  }

  function undock(side) {
    const el = docks[side];
    if (!el || el.hidden) return;
    el.hidden = true;
    dockClose[side] = null;
    resetSheet(el);
    afterLeave(el, () => { el.innerHTML = ""; });
    layout();
  }

  function addTopButton({ id, icon: ic, label = "", onClick, title = "" } = {}) {
    const host = document.querySelector("#topbar .tb-buttons");
    if (!host) return null;
    if (id) document.getElementById(id)?.remove();
    const b = document.createElement("button");
    if (id) b.id = id;
    b.type = "button";
    b.className = "btn btn-ext" + (label ? "" : " btn-icon");
    if (title) b.title = title;
    b.setAttribute("aria-label", title || label || id || t("ui.button"));
    const glyph = ic ? (hasIcon(ic) ? icon(ic, "•", { size: 15 }) : `<span class="emoji" aria-hidden="true">${esc(ic)}</span>`) : "";
    b.innerHTML = `${glyph}${label ? `<span class="lbl">${esc(label)}</span>` : ""}`;
    if (onClick) b.addEventListener("click", (e) => onClick(e, b));
    const firstBuiltIn = host.querySelector("#btn-share") || host.firstChild;
    host.insertBefore(b, firstBuiltIn);
    document.body.classList.add("tb-ext");
    return b;
  }

  addEventListener("resize", layout);
  return {
    dock,
    undock,
    dockWidth: (side) => widths[side] || 0,
    isDockOpen: (side) => !!(docks[side] && !docks[side].hidden),
    addTopButton,
    toast,
    _layout: layout,
  };
}

export function createMapToggles({ dock, after, area, hash, onChange }) {
  const toggles = new Map();
  let btn = null, pop = null, restoreFocus = null;
  let wanted = null;

  const isOn = (t) => {
    try { return !!t.get(); } catch (err) { console.error(`map toggle "${t.id}" get() failed`, err); return false; }
  };
  const setOn = (t, on) => {
    if (isOn(t) === !!on) return;
    try { t.set(!!on); } catch (err) { console.error(`map toggle "${t.id}" set() failed`, err); }
  };
  const glyph = (ic, size) => (ic ? (hasIcon(ic) ? icon(ic, "•", { size }) : `<span class="emoji" aria-hidden="true">${esc(ic)}</span>`) : "");

  const pending = () => (wanted ? [...wanted].filter((id) => id !== "none" && !toggles.has(id)) : []);
  function hashGet() {
    const list = [...toggles.values()];
    const waiting = pending();
    if (!waiting.length && list.every((t) => isOn(t) === t.def)) return wanted && !list.length ? [...wanted].join(",") : null;
    const on = [...list.filter(isOn).map((t) => t.id), ...waiting];
    return on.length ? on.join(",") : "none";
  }
  const parse = (v) => new Set(String(v).split(",").map((s) => s.trim()).filter(Boolean));
  function hashSet(v) {
    wanted = v == null ? null : parse(v);
    for (const t of toggles.values()) setOn(t, wanted ? wanted.has(t.id) : t.def);
    render();
    onChange?.();
  }
  const syncWanted = () => {
    if (wanted) wanted = new Set([...[...toggles.values()].filter(isOn).map((t) => t.id), ...pending()]);
  };
  hash.register("layers", { get: hashGet, set: hashSet });

  function ensureDom() {
    if (btn) return;
    btn = document.createElement("button");
    btn.id = "btn-maplayers";
    btn.type = "button";
    btn.className = "lens-btn res-toggle map-layers-btn";
    btn.setAttribute("aria-haspopup", "true");
    btn.setAttribute("aria-expanded", "false");
    btn.setAttribute("aria-controls", "map-layers-pop");
    btn.title = t("layers.tip");
    dock.insertBefore(btn, after && after.parentNode === dock ? after.nextSibling : dock.firstChild);
    pop = document.createElement("div");
    pop.id = "map-layers-pop";
    pop.className = "panel map-layers-pop";
    pop.hidden = true;
    pop.setAttribute("role", "menu");
    pop.setAttribute("aria-label", t("layers.title"));
    (area || document.body).insertBefore(pop, (area || document.body).firstChild);
    btn.onclick = () => (pop.hidden ? open() : close());
    pop.onclick = (e) => {
      const row = e.target.closest("[data-toggle]");
      if (!row) return;
      const t = toggles.get(row.dataset.toggle);
      if (!t) return;
      setOn(t, !isOn(t));
      syncWanted();
      render();
      onChange?.();
      hash.update();
    };
    pop.addEventListener("keydown", (e) => {
      const rows = [...pop.querySelectorAll("[data-toggle]")];
      const k = rows.indexOf(document.activeElement);
      const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (step && k >= 0) {
        e.preventDefault();
        rows[(k + step + rows.length) % rows.length].focus();
      }
    });
    document.addEventListener("pointerdown", (e) => {
      if (!pop.hidden && !pop.contains(e.target) && !btn.contains(e.target)) close(false);
    });
  }

  function render() {
    if (!btn) return;
    const list = [...toggles.values()];
    btn.hidden = !list.length;
    const nOn = list.filter(isOn).length;
    btn.classList.toggle("active", nOn > 0);
    btn.setAttribute("aria-label", t("layers.label", { on: nOn, n: list.length }));
    btn.innerHTML = `${glyph("terrain", 15)}<span>${esc(t("layers.short"))}</span>${nOn ? `<b class="ml-count">${nOn}</b>` : ""}`;
    if (pop.hidden) return;
    pop.innerHTML = `<div class="ml-head">${esc(t("layers.title"))}</div>` + list.map((tg) => {
      const on = isOn(tg);
      return `<button type="button" class="ml-row${on ? " on" : ""}" role="menuitemcheckbox" aria-checked="${on}" data-toggle="${esc(tg.id)}"
        ${tg.title ? `title="${esc(tg.title)}"` : ""}><span class="ml-ic">${glyph(tg.icon, 16)}</span><span class="ml-lbl">${esc(tg.label)}</span>
        <span class="ml-switch" aria-hidden="true"></span></button>`;
    }).join("");
  }

  function open() {
    if (!pop) return;
    restoreFocus = document.activeElement;
    pop.hidden = false;
    btn.setAttribute("aria-expanded", "true");
    render();
    pop.querySelector("[data-toggle]")?.focus();
  }
  function close(restore = true) {
    if (!pop || pop.hidden) return false;
    pop.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    if (restore) (restoreFocus && document.contains(restoreFocus) ? restoreFocus : btn).focus();
    return true;
  }

  function add({ id, label, icon: ic = "", get, set, title = "", default: def } = {}) {
    if (!id || typeof get !== "function" || typeof set !== "function") throw new Error("addMapToggle({id, label, icon, get, set})");
    const t = { id: String(id), label: label || String(id), icon: ic, title, get, set, def: false };
    t.def = def === undefined ? isOn(t) : !!def;
    toggles.set(t.id, t);
    ensureDom();
    if (wanted) {
      setOn(t, wanted.has(t.id));
      onChange?.();
    }
    render();
    return () => {
      if (toggles.get(t.id) !== t) return;
      toggles.delete(t.id);
      render();
      hash.update();
    };
  }

  function setToggle(id, on) {
    const t = toggles.get(String(id));
    if (!t) return false;
    setOn(t, !!on);
    syncWanted();
    render();
    onChange?.();
    hash.update();
    return true;
  }

  return {
    add,
    set: setToggle,
    list: () => [...toggles.values()].map((t) => ({ id: t.id, label: t.label, on: isOn(t) })),
    close,
    get isOpen() { return !!pop && !pop.hidden; },
    refresh: render,
  };
}
