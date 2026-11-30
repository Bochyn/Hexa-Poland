import { icon } from "../ui/icon.js";
import { esc } from "../format.js";
import { t } from "../i18n.js";
import { REPO_URL, AUTHOR } from "../brand.js";

const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
const MOD = isMac ? "⌘" : "Ctrl";

const touchRows = () => [
  [t("help.move"), [
    [[t("help.t.drag")], t("help.pan")],
    [[t("help.t.pinch")], t("help.zoom")],
    [[t("help.k.minimap")], t("help.t.minimap")],
  ]],
  [t("help.explore"), [
    [[t("help.t.city")], t("help.t.openCity")],
    [[t("help.t.land")], t("help.openVoivodeship")],
    [[t("help.t.lensLand")], t("help.t.lensValue")],
    [[t("help.t.search")], t("help.search")],
    [[t("help.k.legend")], t("help.t.legendOpen")],
  ]],
];

const rows = () => (matchMedia("(pointer: coarse)").matches ? touchRows() : keyRows());
const keyRows = () => [
  [t("help.move"), [
    [[t("help.k.drag"), "←↑→↓", "WASD"], t("help.pan")],
    [[t("help.k.scroll"), "+", "–"], t("help.zoom")],
    [[t("help.k.double")], t("help.zoomSpot")],
    [[t("help.k.fingers")], t("help.touch")],
    [[t("help.k.minimap")], t("help.minimap")],
  ]],
  [t("help.explore"), [
    [[t("help.k.city")], t("help.openCity")],
    [[t("help.k.land")], t("help.openVoivodeship")],
    [["/", `${MOD} K`], t("help.search")],
    [["L", "Shift L"], t("help.lens")],
    [[t("help.k.legend")], t("help.legend")],
    [["R"], t("help.resources")],
  ]],
  [t("help.panels"), [
    [["?"], t("help.this")],
    [["Esc"], t("help.esc")],
  ]],
];

export function initHelp() {
  const modal = document.getElementById("help");
  if (!modal) return { open() {}, close() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".help-card");
  let restore = null;
  card.innerHTML = `
    <button class="icon-btn help-close" data-close aria-label="${esc(t("help.close"))}">${icon("close", "✕", { size: 13 })}</button>
    <div class="help-brand">${document.querySelector("#topbar .brand-mark")?.outerHTML || ""}<div><div class="help-name">${esc(t("app.name"))}</div><div class="help-tagline">${esc(t("app.tagline"))}</div></div></div>
    <h2 id="help-title">${icon("help", "?", { size: 22 })}<span>${esc(t("help.title"))}</span></h2>
    <div class="help-cols">${rows().map(([title, list]) => `
      <section><h3>${esc(title)}</h3>${list.map(([keys, what]) => `
        <div class="help-row"><span class="keys">${keys.map((k) => `<kbd>${esc(k)}</kbd>`).join("")}</span><span>${esc(what)}</span></div>`).join("")}
      </section>`).join("")}</div>
    <p class="help-foot">${t("help.trace", { almanac: `<b>${esc(t("topbar.almanac"))}</b>` })}
      ${esc(t("help.code"))} <a href="${esc(REPO_URL)}" target="_blank" rel="noopener">${esc(REPO_URL.replace(/^https?:\/\//, ""))}</a> (${esc(t("help.license"))})</p>
    <p class="help-foot help-legal">${esc(t("legal.footer"))}</p>
    <p class="help-foot help-by">${esc(t("app.byline"))} <a href="${esc(AUTHOR.url)}" target="_blank" rel="noopener">${esc(AUTHOR.name)}</a>${AUTHOR.profiles.map((p) => ` · <a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.name)}</a>`).join("")}</p>`;

  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  modal.addEventListener("click", (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  });
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href]")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open() {
      if (!modal.hidden) return;
      restore = document.activeElement;
      modal.hidden = false;
      card.querySelector("[data-close]").focus();
    },
    close,
    toggle() { modal.hidden ? this.open() : close(); },
    get isOpen() { return !modal.hidden; },
  };
}
