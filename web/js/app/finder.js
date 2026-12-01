import { esc } from "../format.js";
import { t } from "../i18n.js";
import { dataText, powiatName } from "../ui/tx.js";
import { namedAfterPowiat, seatKind } from "../country.js";
import { leaveMs, rememberFocus } from "../ui/motion.js";
import { norm, rank } from "./search.js";
import { emitAction, noteSource } from "./actions.js";

const FLAG = "pwh.finder.seen";
const MAX = 6;

export function shouldShowFinder({ seen, hash }) {
  if (seen) return false;
  const p = new URLSearchParams(String(hash || "").replace(/^#/, ""));
  return !(p.get("city") || p.get("card") || p.get("at") || p.get("state") || p.get("almanac"));
}

export function finderEntries(cities) {
  const list = cities || [];
  const byId = new Map(list.map((c) => [c.id, c]));
  const out = [];
  for (const c of list) {
    const city = c.tier === "town" ? byId.get(c.city) : c;
    if (!city) continue;
    out.push({
      id: city.id, n: norm(c.name), full: norm(`${city.powiat_name || ""} ${city.seat_name || ""} ${dataText(c, "full")}`),
      pop: c.population || 0, town: c.tier === "town" ? c.name : null, city,
    });
  }
  return out;
}

export function findPowiat(entries, q, max = MAX) {
  const seen = new Set();
  const out = [];
  for (const e of rank(entries, q, 60)) {
    if (seen.has(e.id)) continue;
    seen.add(e.id);
    const c = e.city;
    const official = powiatName(c);
    const voiv = dataText(c, "full").split(", ").slice(1).join(", ");
    const title = c.powiat_rights ? c.name : official || c.name;
    out.push({
      id: c.id,
      label: e.town ? `${e.town}` : title,
      sub: [e.town ? title : c.powiat_rights ? t("find.kind.rights") : namedAfterPowiat(c) ? t(seatKind(c) === "gmina" ? "card.gmina" : "card.largest", { name: c.seat_name }) : c.seat_name && c.seat_name !== title ? c.seat_name : "", voiv].filter(Boolean).join(" · "),
    });
    if (out.length >= max) break;
  }
  return out;
}

export function padTopForBoard(areaTop, areaBottom, boardBottom, gap = 8) {
  const pad = Math.max(0, boardBottom - areaTop) + gap;
  return areaBottom - areaTop - pad >= 0.4 * (areaBottom - areaTop) ? pad : null;
}

function landBox(w) {
  const g = w?.grid, own = w?.raw?.owner;
  if (!g || !own) return null;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let i = 0; i < g.size; i++) {
    if (!(own[i] >= 0)) continue;
    x0 = Math.min(x0, g.cx(i)); x1 = Math.max(x1, g.cx(i)); y0 = Math.min(y0, g.cy(i)); y1 = Math.max(y1, g.cy(i));
  }
  return Number.isFinite(x0) ? [x0 - g.R, y0 - g.R, x1 + g.R, y1 + g.R] : null;
}

const readFlag = () => { try { return localStorage.getItem(FLAG) === "1"; } catch { return false; } };
const writeFlag = () => { try { localStorage.setItem(FLAG, "1"); } catch {  } };

export function initFinder(app, hash = location.hash) {
  if (!shouldShowFinder({ seen: readFlag(), hash })) return null;
  const entries = finderEntries(app.data?.cities);
  const back = document.createElement("div");
  back.className = "finder-back";
  back.innerHTML = `<div class="finder" role="dialog" aria-modal="true" aria-labelledby="finder-title">
    <button class="finder-x" type="button" aria-label="${esc(t("find.close"))}">×</button>
    <h2 id="finder-title">${esc(t("find.title"))}</h2>
    <p>${esc(t("find.lead"))}</p>
    <input class="finder-in" type="search" autocomplete="off" autocapitalize="off" spellcheck="false" role="combobox" aria-expanded="false"
      aria-controls="finder-list" aria-label="${esc(t("find.label"))}" placeholder="${esc(t("find.placeholder"))}">
    <div class="finder-list" id="finder-list" role="listbox" hidden></div>
    <div class="finder-empty" role="status"></div></div>`;
  const giveFocusBack = rememberFocus();
  document.body.appendChild(back);
  const input = back.querySelector(".finder-in"), list = back.querySelector(".finder-list"), empty = back.querySelector(".finder-empty");
  let hits = [], sel = -1, typed = false;

  const phone = matchMedia("(max-width: 700px)").matches;
  let reframed = false;
  if (phone && app.fitBounds && app.visibleArea) {
    const box = landBox(app.w), a = app.visibleArea();
    const pad = box && padTopForBoard(a.y0, a.y1, back.querySelector(".finder").getBoundingClientRect().bottom);
    if (pad != null) { app.fitBounds(...box, { padTop: pad, padLeft: 12, padRight: 12, padBottom: 12, ms: 1 }); reframed = true; }
  }

  const close = (picked = false) => {
    if (!back.isConnected || back.classList.contains("leaving")) return;
    writeFlag();
    emitAction("finder", { used: typed ? "yes" : "no", picked: picked ? "yes" : "no" });
    giveFocusBack();
    back.classList.add("leaving");
    setTimeout(() => back.remove(), leaveMs() + 60);
    if (reframed && !picked) app.home?.();
    document.removeEventListener("keydown", onKey, true);
  };
  const pick = (i) => {
    const h = hits[i];
    if (!h) return;
    close(true);
    noteSource("finder");
    location.hash = `#card=${encodeURIComponent(h.id)}`;
  };
  const render = () => {
    const q = input.value.trim();
    hits = findPowiat(entries, q);
    sel = hits.length ? 0 : -1;
    input.setAttribute("aria-expanded", String(!!hits.length));
    list.innerHTML = hits.length
      ? hits.map((h, i) => `<div class="finder-item${i === sel ? " sel" : ""}" role="option" id="finder-opt-${i}" aria-selected="${i === sel}" data-i="${i}"><b>${esc(h.label)}</b><span>${esc(h.sub)}</span></div>`).join("")
      : "";
    empty.textContent = q && !hits.length ? t(/powiat/i.test(q) ? "find.empty" : "find.none") : "";
    list.hidden = !hits.length;
    point();
  };
  const point = () => (sel >= 0 ? input.setAttribute("aria-activedescendant", `finder-opt-${sel}`) : input.removeAttribute("aria-activedescendant"));
  const mark = () => {
    list.querySelectorAll(".finder-item").forEach((el, i) => {
      el.classList.toggle("sel", i === sel);
      el.setAttribute("aria-selected", String(i === sel));
    });
    point();
  };
  function onKey(e) {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); }
    if (e.key !== "Tab") return;
    const stops = [...back.querySelectorAll("input, button, a[href]")].filter((el) => !el.hidden && !el.disabled);
    const first = stops[0], last = stops[stops.length - 1], at = document.activeElement;
    if (!first) return;
    if (!back.contains(at) || (!e.shiftKey && at === last)) { e.preventDefault(); first.focus(); }
    else if (e.shiftKey && at === first) { e.preventDefault(); last.focus(); }
  }
  document.addEventListener("keydown", onKey, true);
  input.addEventListener("input", () => { typed = true; render(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (hits.length) { sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + hits.length) % hits.length; mark(); }
    } else if (e.key === "Enter") {
      e.preventDefault();
      pick(Math.max(0, sel));
    }
  });
  list.addEventListener("click", (e) => {
    const it = e.target.closest(".finder-item");
    if (it) pick(+it.dataset.i);
  });
  back.querySelector(".finder-x").addEventListener("click", () => close());
  back.addEventListener("pointerdown", (e) => { if (e.target === back) close(); });
  if (!matchMedia("(pointer: coarse)").matches) input.focus();
  return { close };
}
