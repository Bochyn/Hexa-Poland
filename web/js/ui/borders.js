import { esc } from "../format.js";
import { t } from "../i18n.js";
import { icon } from "./icon.js";

export const BORDER_LEVELS = ["voivodeship", "powiat"];
export const parseBorders = (v) => (v === "powiat" ? "powiat" : "voivodeship");

export function initBordersSwitch({ dock, before, area, hash, get, set }) {
  const btn = document.createElement("button");
  btn.id = "btn-borders";
  btn.type = "button";
  btn.className = "lens-btn lens-more borders-btn";
  btn.setAttribute("aria-haspopup", "menu");
  btn.setAttribute("aria-expanded", "false");
  btn.setAttribute("aria-controls", "borders-pop");
  dock.insertBefore(btn, before && before.parentNode === dock ? before : null);
  const pop = document.createElement("div");
  pop.id = "borders-pop";
  pop.className = "panel map-layers-pop borders-pop";
  pop.hidden = true;
  pop.setAttribute("role", "menu");
  area.insertBefore(pop, area.firstChild);
  let restoreFocus = null;

  const name = (level) => (level === "powiat" ? t("borders.powiat") : t("borders.voivodeship"));
  function render() {
    const level = get();
    btn.classList.toggle("active", level === "powiat");
    btn.title = t("borders.tip");
    btn.setAttribute("aria-label", t("borders.label", { name: name(level) }));
    btn.innerHTML = `${icon("borders", "▦", { size: 15 })}<span><span class="bd-prefix">${esc(t("borders.short"))}: </span>${esc(name(level))}</span><span class="caret" aria-hidden="true">▾</span>`;
    pop.setAttribute("aria-label", t("borders.title"));
    pop.innerHTML = `<div class="ml-head">${esc(t("borders.title"))}</div>` + BORDER_LEVELS.map((l) =>
      `<button type="button" class="ml-row bd-row${l === level ? " on" : ""}" role="menuitemradio" aria-checked="${l === level}" data-level="${l}">
        <span class="ml-lbl">${esc(name(l))}</span><span class="bd-dot" aria-hidden="true"></span></button>`).join("");
  }

  function open() {
    restoreFocus = document.activeElement;
    pop.hidden = false;
    btn.setAttribute("aria-expanded", "true");
    render();
    (pop.querySelector(".on") || pop.querySelector("[data-level]")).focus();
  }
  function close(restore = true) {
    if (pop.hidden) return false;
    pop.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    if (restore) (restoreFocus && document.contains(restoreFocus) ? restoreFocus : btn).focus();
    return true;
  }

  btn.onclick = () => (pop.hidden ? open() : close());
  pop.onclick = (e) => {
    const row = e.target.closest("[data-level]");
    if (!row) return;
    set(parseBorders(row.dataset.level));
    render();
    hash.update();
    close();
  };
  pop.addEventListener("keydown", (e) => {
    const rows = [...pop.querySelectorAll("[data-level]")];
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    const k = rows.indexOf(document.activeElement);
    if (step && k >= 0) {
      e.preventDefault();
      rows[(k + step + rows.length) % rows.length].focus();
    }
  });
  document.addEventListener("pointerdown", (e) => {
    if (!pop.hidden && !pop.contains(e.target) && !btn.contains(e.target)) close(false);
  });

  hash.register("borders", {
    get: () => (get() === "powiat" ? "powiat" : null),
    set: (v) => { set(parseBorders(v)); render(); },
  });
  render();
  return { get isOpen() { return !pop.hidden; }, close, refresh: render };
}
