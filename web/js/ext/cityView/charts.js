import "./texts.js";
import { esc, pct } from "../../format.js";
import { t } from "../../i18n.js";

let uid = 0;

export const DONUT_COLORS = ["var(--navy)", "var(--slate-mid)", "var(--brand-flag-red)", "var(--slate-light)"];

export function sparkline(series, { fmt, color = "var(--accent-strong)", height = 92, title = "" } = {}) {
  if (series.length < 2) return `<p class="muted cv-note">${esc(t("cv.chart.noSeries"))}</p>`;
  const W = 400, H = height, padL = 6, padR = 6, padT = 22, padB = 20;
  const vals = series.map((p) => p.value);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const span = hi - lo || hi * 0.01 || 1;
  lo -= span * 0.12;
  hi += span * 0.12;
  const X = (k) => padL + (k / (series.length - 1)) * (W - padL - padR);
  const Y = (v) => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
  const pts = series.map((p, k) => [X(k), Y(p.value)]);
  const line = pts.map(([x, y], k) => `${k ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join("");
  const area = `${line}L${pts.at(-1)[0].toFixed(1)} ${H - padB}L${pts[0][0].toFixed(1)} ${H - padB}Z`;
  const id = `cvg${++uid}`;
  const first = series[0], last = series.at(-1);
  const up = last.value >= first.value;
  const lineCol = up ? color : "var(--danger)";
  const dots = pts.map(([x, y], k) =>
    `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${k === pts.length - 1 ? 4 : 2.6}" fill="${k === pts.length - 1 ? lineCol : "var(--glass-fill-strong)"}" stroke="${lineCol}" stroke-width="1.6"><title>${esc(series[k].year)}: ${esc(fmt(series[k].value))}</title></circle>`).join("");
  const years = series.map((p, k) =>
    `<text x="${X(k).toFixed(1)}" y="${H - 5}" text-anchor="${k === 0 ? "start" : k === series.length - 1 ? "end" : "middle"}" class="cv-ax">${esc(p.year)}</text>`).join("");
  const grid = [0.25, 0.5, 0.75].map((f) => {
    const y = (padT + f * (H - padT - padB)).toFixed(1);
    return `<line x1="${padL}" x2="${W - padR}" y1="${y}" y2="${y}" class="cv-grid"/>`;
  }).join("");
  return `<svg class="cv-spark" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(title)}">
    <defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1">
      <stop offset="0" stop-color="${lineCol}" stop-opacity=".42"/><stop offset="1" stop-color="${lineCol}" stop-opacity="0"/>
    </linearGradient></defs>
    ${grid}
    <path d="${area}" fill="url(#${id})"/>
    <path d="${line}" fill="none" stroke="${lineCol}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>
    ${dots}
    <text x="${pts[0][0].toFixed(1)}" y="${(pts[0][1] - 9).toFixed(1)}" class="cv-lab" text-anchor="start">${esc(fmt(first.value))}</text>
    <text x="${pts.at(-1)[0].toFixed(1)}" y="${(pts.at(-1)[1] - 10).toFixed(1)}" class="cv-lab cv-lab-hi" text-anchor="end">${esc(fmt(last.value))}</text>
    ${years}
  </svg>`;
}

export function bar(frac, color, tick = null) {
  const f = Math.max(0, Math.min(1, frac || 0));
  return `<div class="cv-bar"><i style="width:${(f * 100).toFixed(1)}%;background:${color}"></i>${
    tick != null ? `<b style="left:${(Math.max(0, Math.min(1, tick)) * 100).toFixed(1)}%" title="${esc(t("cv.nationShare"))}"></b>` : ""}</div>`;
}

export function shareScale(rows, floor = 0.5) {
  let raw = 0;
  for (const r of rows) {
    if (Number.isFinite(r.share)) raw = Math.max(raw, r.share);
    if (Number.isFinite(r.natShare)) raw = Math.max(raw, r.natShare);
  }
  const stepped = Math.ceil(Math.max(raw, floor) * 20) / 20;
  return Math.min(1, Math.max(0.25, stepped));
}

export function compareBars(rows, { scaleMax = null, showKey = false } = {}) {
  if (!rows.length) return "";
  const max = scaleMax && scaleMax > 0 ? scaleMax : shareScale(rows);
  const natShort = t("cv.nationShort");
  const hasNat = rows.some((r) => Number.isFinite(r.natShare));
  const body = rows.map((r) => {
    const sh = Number.isFinite(r.share) ? r.share : null;
    const nat = Number.isFinite(r.natShare) ? r.natShare : null;
    const w = sh != null ? Math.max(0, Math.min(100, (sh / max) * 100)) : 0;
    const tick = nat != null ? Math.max(0, Math.min(100, (nat / max) * 100)) : null;
    return `<div class="cv-hb-row" data-k="${esc(r.key)}"${r.tip ? ` title="${esc(r.tip)}"` : ""}>
      <div class="cv-hb-top">
        <span class="cv-hb-name">${esc(r.label)}</span>
        <span class="cv-hb-vals"><b>${sh != null ? esc(pct(sh, 0)) : "–"}</b>${nat != null ? `<small>${esc(natShort)} ${esc(pct(nat, 0))}</small>` : ""}</span>
      </div>
      <div class="cv-hb-track">
        <div class="cv-hb-fill${r.highlight ? " hi" : ""}" style="width:${w.toFixed(1)}%"></div>
        ${tick != null ? `<div class="cv-hb-tick" style="left:${tick.toFixed(1)}%" title="${esc(t("cv.nation"))}: ${esc(pct(nat, 1))}"></div>` : ""}
      </div>
    </div>`;
  }).join("");
  const key = showKey && hasNat
    ? `<div class="cv-tick-key"><i></i>${esc(t("cv.chart.tickKey", { max: pct(max, 0) }))}</div>` : "";
  return `<div class="cv-hb-list">${body}</div>${key}`;
}

export function donutChart(slices, { centerValue = "", centerLabel = "", ariaLabel = "", size = 82 } = {}) {
  const R = 31, CX = 42, CY = 42, SW = 11;
  const C = 2 * Math.PI * R;
  const total = slices.reduce((a, s) => a + (Number.isFinite(s.share) && s.share > 0 ? s.share : 0), 0);
  let offset = 0;
  const arcs = total > 0 ? slices.map((s, i) => {
    const val = Number.isFinite(s.share) && s.share > 0 ? s.share : 0;
    if (!(val > 0)) return "";
    const len = (val / total) * C;
    const col = s.color || DONUT_COLORS[i % DONUT_COLORS.length];
    const el = `<circle cx="${CX}" cy="${CY}" r="${R}" fill="none" stroke="${esc(col)}" stroke-width="${SW}" stroke-dasharray="${len.toFixed(2)} ${C.toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}" transform="rotate(-90 ${CX} ${CY})"><title>${esc(s.tip || `${s.label}: ${pct(s.share, 1)}`)}</title></circle>`;
    offset += len;
    return el;
  }).join("") : `<circle cx="${CX}" cy="${CY}" r="${R}" fill="none" stroke="var(--track)" stroke-width="${SW}"/>`;
  const natShort = t("cv.nationShort");
  const rows = slices.map((s, i) => {
    const col = s.color || DONUT_COLORS[i % DONUT_COLORS.length];
    const sh = Number.isFinite(s.share) ? pct(s.share, 0) : "–";
    const nat = Number.isFinite(s.natShare) ? ` <small>${esc(natShort)} ${esc(pct(s.natShare, 0))}</small>` : "";
    return `<div class="cv-dn-row" data-k="${esc(s.key)}"${s.tip ? ` title="${esc(s.tip)}"` : ""}>
      <span class="cv-dn-lbl"><i class="cv-dn-dot" style="background:${esc(col)}"></i><span>${esc(s.label)}</span></span>
      <span class="cv-dn-val">${esc(sh)}${nat}</span>
    </div>`;
  }).join("");
  return `<svg class="cv-dn-svg" width="${size}" height="${size}" viewBox="0 0 84 84" role="img" aria-label="${esc(ariaLabel)}">
    ${arcs}
    ${centerValue ? `<text x="${CX}" y="${centerLabel ? 40 : 46}" text-anchor="middle" class="cv-dn-v">${esc(centerValue)}</text>` : ""}
    ${centerLabel ? `<text x="${CX}" y="52" text-anchor="middle" class="cv-dn-l">${esc(centerLabel)}</text>` : ""}
  </svg>
  <div class="cv-dn-rows">${rows}</div>`;
}

export function divergingBar(v, maxAbs) {
  if (!Number.isFinite(v) || !(maxAbs > 0)) return `<span class="cv-div-track" aria-hidden="true"></span>`;
  const w = Math.max(0, Math.min(50, (Math.abs(v) / maxAbs) * 50));
  const cls = v >= 0 ? "pos" : "neg";
  return `<span class="cv-div-track" aria-hidden="true"><i class="cv-div-bar ${cls}" style="width:${w.toFixed(1)}%"></i></span>`;
}
