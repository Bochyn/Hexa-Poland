import { esc } from "../format.js";
import { t } from "../i18n.js";
import { icon, glyph } from "./icon.js";
import { statDefs, fmtStat } from "./yieldReport.js";

export const barStats = (nation) => statDefs(nation).filter((d) => Number.isFinite(d.value));

export function renderTopbar(nation) {
  const items = barStats(nation).map((d) => {
    const ic = d.yield ? glyph(d.yield, 17) : icon(d.iconId, d.emoji, { size: 17 });
    const value = fmtStat(d, d.value);
    const tip = `${d.name}: ${d.description} ${t("topbar.clickReport")}`;
    return `<button type="button" class="yield" data-report="${esc(d.key)}" aria-expanded="false" aria-haspopup="dialog" aria-controls="yield-report"
      title="${esc(tip)}" aria-label="${esc(d.name)}: ${esc(value.replace(/\.$/, ""))}. ${esc(t("topbar.openReport"))}">
      <span class="ico">${ic}</span><span class="val">${esc(value)}</span><span class="caret" aria-hidden="true"></span></button>`;
  });
  const el = document.getElementById("yields");
  el.innerHTML = items.join("");
  const check = () => el.classList.toggle("clipped", el.scrollWidth > el.clientWidth + 1);
  if (typeof ResizeObserver === "function") new ResizeObserver(check).observe(el);
  check();
  watchBarOverflow(document.getElementById("topbar"));
  watchBarOverflow(document.getElementById("lens-quick"));
  watchWrapped(el);
  watchWrapped(document.getElementById("lens-quick"));
  document.getElementById("turn").innerHTML = `<span class="turn-main">${t("topbar.turn", { year: `<b>${esc(nation.year ?? "")}</b>` })}</span>${nation.vintage ? `<span class="turn-sub" title="${esc(nation.vintage)}">${esc(nation.vintage)}</span>` : ""}`;
}

function watchWrapped(row) {
  if (!row || row.dataset.wrapWatch) return;
  row.dataset.wrapWatch = "1";
  const update = () => {
    const top = row.firstElementChild?.offsetTop ?? 0;
    for (const child of row.children) child.classList.toggle("wrapped", child.offsetTop > top + 2);
  };
  if (typeof ResizeObserver === "function") new ResizeObserver(update).observe(row);
  if (typeof MutationObserver === "function") new MutationObserver(update).observe(row, { childList: true });
  addEventListener("resize", update);
  update();
}

function watchBarOverflow(bar) {
  if (!bar || bar.dataset.overflowWatch) return;
  bar.dataset.overflowWatch = "1";
  let raf = 0;
  const update = () => {
    raf = 0;
    const max = bar.scrollWidth - bar.clientWidth;
    bar.classList.toggle("more-l", max > 1 && bar.scrollLeft > 1);
    bar.classList.toggle("more-r", max > 1 && bar.scrollLeft < max - 1);
  };
  const queue = () => { if (!raf) raf = requestAnimationFrame(update); };
  bar.addEventListener("scroll", queue, { passive: true });
  addEventListener("resize", queue);
  if (typeof ResizeObserver === "function") {
    const ro = new ResizeObserver(queue);
    ro.observe(bar);
    for (const child of bar.children) ro.observe(child);
  }
  if (typeof MutationObserver === "function") new MutationObserver(queue).observe(bar, { childList: true, subtree: true });
  queue();
}
