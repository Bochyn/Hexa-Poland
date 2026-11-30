import { hasText } from "./texts.js";
import { t } from "../../i18n.js";
import { esc, int, pct, dec } from "../../format.js";
import { compact, field, fieldStrict, peopleCount, peopleWord } from "./fmt.js";
import { compareBars, donutChart, DONUT_COLORS } from "./charts.js";

const rowTitle = (id, data) => field({ v: data.rows?.[id], v_pl: data.rows_pl?.[id] }, "v") || id;
const rowNoun = (id) => (hasText(`cv.row.${id}.noun`) ? t(`cv.row.${id}.noun`) : t("cv.noun.people"));
export const catLabel = (rowId, g) => field(g, "label") || g.key;
const shortLabel = (rowId, g) => (hasText(`cv.cz.short.${rowId}.${g.key}`) ? t(`cv.cz.short.${rowId}.${g.key}`) : catLabel(rowId, g));

export function oneIn(share) {
  if (share == null || !Number.isFinite(share)) return null;
  if (share <= 0) return { text: t("cv.oneIn.none"), all: true };
  if (share < 0.001) return { text: t("cv.oneIn.fewer", { n: int(1000) }), all: false };
  if (share >= 0.3) {
    const k = Math.round(share * 10);
    return k >= 10 ? { text: t("cv.oneIn.nearlyAll"), all: true } : { text: t("cv.oneIn.of10", { k }), all: false };
  }
  return { text: t("cv.oneIn.of", { n: int(Math.round(1 / share)) }), all: false };
}

export function sentence(rowId, label, share, natShare, cityName) {
  const a = oneIn(share);
  if (!a) return "";
  const us = oneIn(natShare);
  const lc = label.charAt(0).toLowerCase() + label.slice(1);
  return t("cv.cz.say", { city: cityName, a: a.text, noun: rowNoun(rowId), label: lc }) + (us ? ` (${t("cv.nation")}: ${us.text})` : "");
}

export function rowsOf(data, row0) {
  return Object.entries(data?.groups || {})
    .filter(([id]) => id !== "work" && row0?.[id] && Number.isFinite(row0[id].total))
    .map(([id, groups]) => ({ id, groups }));
}

function rowTip(label, share, natShare, count) {
  const parts = [`${label}: ${Number.isFinite(share) ? pct(share, 1) : "–"}`];
  if (Number.isFinite(natShare)) parts.push(`${t("cv.nation")} ${pct(natShare, 1)}`);
  if (Number.isFinite(count)) parts.push(`${int(count)} ${peopleWord(count)}`);
  return parts.join(" · ");
}

function orderedGroups(id, groups) {
  if (id === "education" && groups.length >= 2 && groups[0].key === "primary" && groups.at(-1).key === "higher") {
    return [...groups].reverse();
  }
  return groups;
}

function visibleGroups(id, groups, row) {
  if (id === "commute") {
    return groups.filter((g) => !(g.key === "metro_core" && row.metro_core_applicable === false && !(row.shares?.metro_core > 0)));
  }
  return groups;
}

function barCard(id, groups, row, natRow, data, { showKey = false } = {}) {
  const ordered = orderedGroups(id, groups);
  const rows = ordered.map((g) => {
    const sh = row.shares?.[g.key];
    const natSh = natRow?.shares?.[g.key];
    const lbl = catLabel(id, g);
    const ratio = Number.isFinite(sh) && Number.isFinite(natSh) && natSh > 0 ? sh / natSh : 1;
    return {
      key: g.key,
      label: lbl,
      share: sh,
      natShare: natSh,
      highlight: ratio >= 1.25 && sh >= 0.12,
      tip: rowTip(lbl, sh, natSh, row.counts?.[g.key]),
    };
  });
  let meta = peopleCount(row.total);
  if (id === "age" && Number.isFinite(row.median)) {
    const natMed = natRow?.median;
    meta = `${t("cv.cz.medianAge", { v: dec(row.median, 1) })}${Number.isFinite(natMed) ? ` (${t("cv.nationShort")} ${dec(natMed, 1)})` : ""}`;
  }
  return `<div class="cv-card cv-cz-card" data-row="${esc(id)}">
    <div class="cv-card-top">
      <span class="cv-card-title">${esc(rowTitle(id, data))}</span>
      <span class="cv-card-meta">${esc(meta)}</span>
    </div>
    ${compareBars(rows, { showKey })}
  </div>`;
}

function donutCard(id, groups, row, natRow, data) {
  const shown = visibleGroups(id, groups, row);
  const slices = shown.map((g, i) => {
    const sh = row.shares?.[g.key];
    const natSh = natRow?.shares?.[g.key];
    const full = catLabel(id, g);
    return {
      key: g.key,
      label: shortLabel(id, g),
      share: sh,
      natShare: natSh,
      color: DONUT_COLORS[i % DONUT_COLORS.length],
      tip: rowTip(full, sh, natSh, row.counts?.[g.key]),
    };
  });
  let centerValue = "";
  let centerLabel = "";
  if (id === "commute") {
    const own = row.shares?.own_gmina;
    if (Number.isFinite(own)) {
      if (own >= 0.85) {
        centerValue = pct(own, 0);
        centerLabel = t("cv.cz.center.local");
      } else {
        centerValue = pct(Math.max(0, 1 - own), 0);
        centerLabel = t("cv.cz.center.commute");
      }
    }
  } else if (id === "origin") {
    const birth = row.shares?.since_birth;
    const other = row.shares?.other_gmina;
    if (Number.isFinite(birth) && Number.isFinite(other)) {
      if (other >= birth) {
        centerValue = pct(other, 0);
        centerLabel = t("cv.cz.center.moved");
      } else {
        centerValue = pct(birth, 0);
        centerLabel = t("cv.cz.center.birth");
      }
    }
  }
  const fullTitle = rowTitle(id, data);
  const shortTitle = hasText(`cv.cz.title.${id}`) ? t(`cv.cz.title.${id}`) : fullTitle;
  return `<div class="cv-dn-card" data-row="${esc(id)}" title="${esc(fullTitle)}">
    <span class="cv-card-title">${esc(shortTitle)}</span>
    ${donutChart(slices, { centerValue, centerLabel, ariaLabel: fullTitle })}
  </div>`;
}

export function citizensMethodHtml(data) {
  if (!data) return "";
  const rule = fieldStrict(data.rule, "text");
  const parts = [];
  if (data.vintage) parts.push(`<p><b>${esc(t("cv.tab.citizens"))}:</b> ${esc(data.vintage)}.</p>`);
  if (rule) parts.push(`<p>${esc(rule)}</p>`);
  return parts.join("");
}

export function citizensHtml(m, data, { inlineRule = true } = {}) {
  const c = m.city;
  if (data === undefined) return `<p class="muted cv-note">${esc(t("cv.cz.loading"))}</p>`;
  if (!data?.cities) return "";
  const row0 = data.cities[c.id];
  const rowList = rowsOf(data, row0);
  if (!rowList.length) return "";
  const nat = data.national || {};
  const byId = new Map(rowList.map((r) => [r.id, r]));

  const hi = data.rule?.specialist_high ?? 1.5;
  const labelFor = (rid, key) => {
    const g = data.groups?.[rid]?.find((x) => x.key === key);
    return g ? catLabel(rid, g) : null;
  };
  const standoutLabel = (rid, key) => {
    const label = labelFor(rid, key);
    return hasText(`cv.cz.standoutIn.${rid}`) ? t(`cv.cz.standoutIn.${rid}`, { label, lower: label.toLowerCase() }) : label;
  };
  const candidates = (row0.specialists || []).filter((s) => s.ratio >= hi && labelFor(s.row, s.key));
  const top = candidates.find((s) => s.row !== "work") || null;
  const standout = top ? `<div class="cv-standout" title="${esc(t("cv.cz.standoutLine", { share: pct(top.share, 1), noun: rowNoun(top.row), nat: pct(top.national, 1), x: dec(top.ratio, 1) }))}">
    <div><b>${esc(t("cv.cz.standoutShort"))}:</b> ${esc(standoutLabel(top.row, top.key))} · <strong>${esc(pct(top.share, 1))}</strong></div>
    <span>${esc(t("cv.cz.ratioAvg", { x: dec(top.ratio, 1), nat: pct(top.national, 1) }))}</span>
  </div>` : "";

  const parts = [];
  if (standout) parts.push(standout);

  const hasEdu = byId.has("education");
  const hasAge = byId.has("age");
  if (hasEdu) {
    const { groups } = byId.get("education");
    parts.push(barCard("education", groups, row0.education, nat.education, data, { showKey: true }));
  }
  if (hasAge) {
    const { groups } = byId.get("age");
    parts.push(barCard("age", groups, row0.age, nat.age, data, { showKey: !hasEdu }));
  }

  const donuts = [];
  for (const id of ["commute", "origin"]) {
    if (byId.has(id)) {
      donuts.push(donutCard(id, byId.get(id).groups, row0[id], nat[id], data));
    }
  }
  if (donuts.length) {
    parts.push(`<div class="cv-dn-pair${donuts.length === 1 ? " single" : ""}">${donuts.join("")}</div>`);
  }

  for (const { id, groups } of rowList) {
    if (id === "education" || id === "age" || id === "commute" || id === "origin") continue;
    parts.push(barCard(id, groups, row0[id], nat[id], data, { showKey: false }));
  }

  const deferred = (data.deferred || []).filter((d) => data.groups?.[d.row])
    .map((d) => `<p class="cv-cz-def" title="${esc(t("cv.cz.deferredTip"))}"><span aria-hidden="true">◌</span> ${esc(t("cv.cz.deferred", { row: rowTitle(d.row, data) }))}</p>`).join("");
  if (deferred) parts.push(deferred);

  if (inlineRule) {
    const rule = fieldStrict(data.rule, "text");
    if (rule) parts.push(`<details class="cv-more cv-rule"><summary>${esc(t("cv.cz.howSummary"))}</summary><p>${esc(rule)}</p></details>`);
  }
  return `<div class="cv-cz">${parts.join("")}</div>`;
}

export function mountCitizens() {
}
