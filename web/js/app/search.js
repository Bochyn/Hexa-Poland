import { esc, popShort } from "../format.js";
import { t } from "../i18n.js";
import { icon } from "../ui/icon.js";
import { voivodeshipName } from "../ui/tx.js";
import { shownPopulation } from "../country.js";
import { emitAction } from "./actions.js";

const FOLD = { "ł": "l", "Ł": "L", "ø": "o", "đ": "d" };
export const norm = (s) => String(s || "").replace(/[łŁøđ]/g, (c) => FOLD[c]).normalize("NFD").replace(/[̀-ͯ]/g, "")
  .toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
const MAX = 8;

function score(e, q) {
  if (e.abbr && e.abbr === q) return 0;
  if (e.n.startsWith(q)) return e.n === q ? 0 : 1;
  if ((" " + e.n).includes(" " + q)) return 2;
  if ((" " + e.full).includes(" " + q)) return 3;
  if (e.n.includes(q)) return 4;
  if (e.full.includes(q)) return 5;
  return -1;
}

export function rank(entries, q, max = MAX) {
  q = norm(q);
  if (!q) return [];
  const out = [];
  for (const e of entries) {
    const s = score(e, q);
    if (s >= 0) out.push([s, e]);
  }
  out.sort((a, b) => a[0] - b[0] || b[1].pop - a[1].pop);
  return out.slice(0, max).map((x) => x[1]);
}

export function cityEntry(c) {
  const voiv = voivodeshipName((c.full_pl || "").split(", woj. ")[1] || "");
  const land = c.tier === "city" && !c.powiat_rights && !!c.powiat_name;
  const named = land && c.name.toLowerCase() === c.powiat_name.toLowerCase();
  const kind = named ? t("search.kind.powiat") : land ? c.powiat_name : t(c.tier === "city" ? "search.kind.city" : "search.kind.town");
  return { kind: "city", city: c, name: c.name, n: norm(c.name), full: norm(`${c.full || ""} ${c.powiat_name || ""}`), pop: shownPopulation(c) || 0,
    sub: voiv ? t("search.inVoivodeship", { kind, voivodeship: voiv }) : kind, label: c.name };
}

export function initSearch(opts) {
  const input = document.getElementById("search-input");
  const box = document.getElementById("search-results");
  if (!input || !box) return { focus() {}, close() {}, get isOpen() { return false; } };
  const narrow = matchMedia("(max-width: 1120px)");
  const setPlaceholder = () => (input.placeholder = t(narrow.matches ? "search.placeholderShort" : "search.placeholder"));
  setPlaceholder();
  narrow.addEventListener?.("change", setPlaceholder);

  const entries = (opts.cities || []).map(cityEntry);
  (opts.states || []).forEach((s, index) => {
    if (!s) return;
    entries.push({ kind: "state", index, name: s.name, n: norm(s.name), full: norm(s.abbr), abbr: (s.abbr || "").toLowerCase(),
      pop: s.population || 0, sub: t("search.kind.voivodeship"), label: s.name });
  });

  let results = [];
  let sel = -1;
  let typed = false;
  const report = (picked) => {
    if (!typed) return;
    typed = false;
    emitAction("search", { picked });
  };

  const query = (q) => rank(entries, q);

  function position() {
    const r = input.getBoundingClientRect();
    const width = Math.min(Math.max(r.width, 320), window.innerWidth - 16);
    box.style.top = r.bottom + 6 + "px";
    box.style.left = Math.max(8, Math.min(window.innerWidth - width - 8, r.right - width)) + "px";
    box.style.width = width + "px";
  }

  function render() {
    if (!results.length) {
      box.innerHTML = input.value.trim() ? `<div class="sr-empty">${esc(t("search.empty", { q: input.value.trim() }))}</div>` : "";
      box.hidden = !input.value.trim();
      input.setAttribute("aria-expanded", String(!box.hidden));
      input.removeAttribute("aria-activedescendant");
      if (!box.hidden) position();
      return;
    }
    box.innerHTML = results
      .map((e, i) => `<div class="sr-item ${i === sel ? "sel" : ""}" role="option" id="sr-${i}" aria-selected="${i === sel}" data-i="${i}">
        <span class="sr-ic">${e.kind === "state" ? icon("terrain", "🗺️", { size: 16 }) : icon("pop", "🏙️", { size: 16 })}</span>
        <span class="sr-main"><b>${esc(e.label)}</b><span class="sr-sub">${esc(e.sub)}</span></span>
        <span class="sr-pop">${e.pop ? popShort(e.pop) : ""}</span></div>`)
      .join("");
    box.hidden = false;
    input.setAttribute("aria-expanded", "true");
    if (sel >= 0) input.setAttribute("aria-activedescendant", `sr-${sel}`);
    else input.removeAttribute("aria-activedescendant");
    position();
  }

  function choose(i) {
    const e = results[i];
    if (!e) return;
    report("yes");
    close();
    input.value = "";
    input.blur();
    opts.onPick(e.kind === "city" ? { kind: "city", city: e.city } : { kind: "state", index: e.index });
  }

  function close() {
    box.hidden = true;
    results = [];
    sel = -1;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  input.addEventListener("input", () => {
    typed = true;
    results = query(input.value);
    sel = results.length ? 0 : -1;
    render();
  });
  input.addEventListener("focus", () => {
    if (input.value.trim()) {
      results = query(input.value);
      sel = results.length ? 0 : -1;
      render();
    }
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!results.length) return;
      sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + results.length) % results.length;
      render();
      box.querySelector(".sel")?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (results.length) choose(Math.max(0, sel));
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      if (!box.hidden && input.value) { input.value = ""; close(); }
      else { close(); input.blur(); }
    }
  });
  input.addEventListener("blur", () => {
    report("no");
    setTimeout(() => {
      if (document.activeElement !== input) close();
    }, 150);
  });
  box.addEventListener("pointerdown", (e) => e.preventDefault());
  box.addEventListener("click", (e) => {
    const it = e.target.closest(".sr-item");
    if (it) choose(+it.dataset.i);
  });
  box.addEventListener("pointermove", (e) => {
    const it = e.target.closest(".sr-item");
    if (it && +it.dataset.i !== sel) {
      sel = +it.dataset.i;
      box.querySelectorAll(".sr-item").forEach((x, i) => {
        x.classList.toggle("sel", i === sel);
        x.setAttribute("aria-selected", String(i === sel));
      });
    }
  });
  window.addEventListener("resize", () => !box.hidden && position());

  return {
    focus() {
      input.focus();
      input.select();
    },
    close() {
      close();
      input.blur();
    },
    query,
    get isOpen() { return document.activeElement === input || !box.hidden; },
  };
}
