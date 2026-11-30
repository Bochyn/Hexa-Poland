import { esc, int, money, pct } from "../format.js";
import { t, lang, registerDict } from "../i18n.js";
import { findSource, sourceLink } from "./sourceLink.js";
import PL from "../i18n/finance-pl.js";
import EN from "../i18n/finance-en.js";

registerDict("pl", PL);
registerDict("en", EN);

const NONE = "–";
const LOGO_PATH = /^logos\/[0-9]{10}\.(svg|png)$/;
const txt = (o, k) => (lang() === "pl" && o?.[`${k}_pl`]) || o?.[k] || "";
const num = (v) => typeof v === "number" && Number.isFinite(v);
const pln = (v) => (num(v) ? (lang() === "pl" ? `${int(v)} zł` : `PLN ${int(v)}`) : NONE);
const mon = (v) => (num(v) ? money(v) : NONE);

export const logoSrc = (file) => (typeof file === "string" && LOGO_PATH.test(file) ? `data/${file}` : "");

const LEGAL_FORMS = [
  [/(^|[^\p{L}\p{N}])SPÓŁKA\s+Z\s+OGRANICZONĄ\s+ODPOWIEDZIALNO[ŚS]CI[ĄA]\s+SPÓŁKA\s+KOMANDYTOWA\.?(?![\p{L}\p{N}])/giu, "$1sp. z o.o. sp.k."],
  [/(^|[^\p{L}\p{N}])SPÓŁKA\s+Z\s+OGRANICZONĄ\s+ODPOWIEDZIALNO[ŚS]CI[ĄA]\.?(?![\p{L}\p{N}])/giu, "$1sp. z o.o."],
  [/(^|[^\p{L}\p{N}])PROSTA\s+SPÓŁKA\s+AKCYJNA\.?(?![\p{L}\p{N}])/giu, "$1P.S.A."],
  [/(^|[^\p{L}\p{N}])SPÓŁKA\s+KOMANDYTOWO[- ]AKCYJNA\.?(?![\p{L}\p{N}])/giu, "$1S.K.A."],
  [/(^|[^\p{L}\p{N}])SPÓŁKA\s+AKCYJNA\.?(?![\p{L}\p{N}])/giu, "$1S.A."],
  [/(^|[^\p{L}\p{N}])SPÓŁKA\s+KOMANDYTOWA\.?(?![\p{L}\p{N}])/giu, "$1sp.k."],
  [/(^|[^\p{L}\p{N}])SPÓŁKA\s+JAWNA\.?(?![\p{L}\p{N}])/giu, "$1sp.j."],
];
const ANY_LEGAL_FORM = /(^|[^\p{L}\p{N}])(?:sp\.\s*z\s*o\.o\.(?:\s*sp\.\s*k\.)?|S\.K\.A\.|P\.S\.A\.|S\.A\.|sp\.\s*[kj]\.)\.?(?![\p{L}\p{N}])/giu;

export function cleanCompanyName(raw, { stripForm = false } = {}) {
  let s = String(raw || "").trim().replace(/\s+/g, " ");
  if (!s) return "";
  for (const [re, short] of LEGAL_FORMS) {
    s = s.replace(re, short);
  }
  if (stripForm) {
    for (let prev = ""; prev !== s; ) {
      prev = s;
      s = s.replace(ANY_LEGAL_FORM, "$1");
    }
    s = s.replace(/\s+(['"”»])/gu, "$1").replace(/(['"„«])\s+/gu, "$1");
  }
  return s.replace(/\s+/g, " ").trim();
}

function logoTitle(co, lg) {
  const credit = [lg.author, lg.license].filter((v) => typeof v === "string" && v.trim()).join(", ");
  return credit && /^CC /.test(lg.license || "") ? t("fin.cit.logoCredit", { name: co.name, credit }) : t("fin.cit.logoPage", { name: co.name });
}

function logoHtml(co, logos, onShown) {
  const lg = logos?.logos?.[co.nip];
  const src = lg ? logoSrc(lg.file) : "";
  const page = lg && typeof lg.page_url === "string" && /^https?:\/\/[^\s]+$/.test(lg.page_url) ? lg.page_url : "";
  if (!src) return "";
  onShown();
  let img = `<img class="fin-logo" src="${esc(src)}" alt="" loading="lazy" width="56" height="28">`;
  if (page) img = `<a href="${esc(page)}" target="_blank" rel="noopener" title="${esc(logoTitle(co, lg))}">${img}</a>`;
  return img;
}

function rules(list, sources) {
  return list.map((r) => {
    const s = r.source_id ? findSource(sources, r.source_id) : null;
    const src = s ? `<span class="fin-rsrc">${esc(t("fin.ruleSource", { src: "\u0001" })).replace("\u0001", () => sourceLink(s, txt(s, "title") || s.id))}</span>` : "";
    return `<li><span>${esc(txt(r, "text"))}</span> ${src}</li>`;
  }).join("");
}

export function financeViewHtml(id, fin, ctx = {}) {
  const c = fin?.cities?.[id];
  if (!c?.total) return "";
  const n = fin.national?.n_powiaty || 380;
  const tot = c.total, pc = tot.per_capita || {}, rk = tot.rank || {};
  const perShort = t("fin.perCapShort");
  const trioBox = (label, totalVal, pcVal, rankVal) => {
    const pcLine = num(pcVal) ? `<small>${esc(`${pln(pcVal)}/${perShort}`)}</small>` : "";
    const rkLine = num(rankVal) ? `<small class="cv-fin-rk">${esc(t("fin.rank", { r: int(rankVal), n }))}</small>` : "";
    return `<div class="cv-fin-box" title="${esc(num(rankVal) ? t("fin.rankTip") : "")}">
      <span>${esc(label)}</span><b>${esc(mon(totalVal))}</b>
      ${pcLine}${rkLine}
    </div>`;
  };

  const parts = [
    `<div class="cv-fin-trio">
      ${trioBox(t("fin.income"), tot.income, pc.income, rk.income)}
      ${trioBox(t("fin.spending"), tot.spending, pc.spending, rk.spending)}
      ${trioBox(t("fin.debt"), tot.debt, pc.debt, rk.debt)}
    </div>`,
    `<p class="muted cv-note cv-fin-ranknote">${esc(t("fin.rankScale", { n }))}</p>`,
  ];

  const divs = (c.divisions || []).slice(0, 3);
  if (divs.length) {
    const hasCapRank = num(tot.capital_share) && num(rk.capital_share);
    const capMeta = num(tot.capital_share)
      ? `${esc(t("fin.capitalShort"))}: <b>${esc(pct(tot.capital_share, 1))}</b>${hasCapRank ? ` (${esc(t("fin.rank", { r: int(rk.capital_share), n }))})` : ""}`
      : "";
    const capNote = hasCapRank ? `<p class="muted cv-note cv-fin-ranknote">${esc(t("fin.capitalRankNote", { n }))}</p>` : "";
    const rows = divs.map((d, i) => {
      const name = txt(fin.divisions?.[d.code], "name") || d.code;
      const w = num(d.share) ? Math.max(0, Math.min(100, d.share * 100)) : 0;
      return `<div class="cv-sp-row">
        <div class="cv-sp-top"><span class="cv-sp-name">${esc(name)}</span><span class="cv-sp-val"><b>${esc(num(d.share) ? pct(d.share, 1) : NONE)}</b><small>${esc(mon(d.amount))}</small></span></div>
        <div class="cv-sp-bar${i === 0 ? " top" : ""}"><i style="width:${w.toFixed(1)}%"></i></div>
      </div>`;
    }).join("");
    parts.push(`<div class="cv-card">
      <div class="cv-card-top"><span class="cv-card-title">${esc(t("fin.topDivisions"))}</span>${capMeta ? `<span class="cv-card-meta">${capMeta}</span>` : ""}</div>
      <div class="cv-sp-list">${rows}</div>
      ${capNote}
    </div>`);
  }

  const complete = fin.cit?.progress?.complete === true;
  if (complete) {
    const caption = txt(fin.cit, "caption");
    const capHtml = caption ? `<p class="muted cv-note cv-cit-cap">${esc(caption)}</p>` : "";
    let body = "";
    if (c.cit == null) {
      body = `<p class="muted cv-note">${esc(txt(fin.cit, "empty"))}</p>`;
    } else if (!c.cit.companies?.length) {
      body = `<p class="muted cv-note">${esc(txt(fin.cit, "zero"))}</p>`;
    } else {
      let shown = false;
      const rows = c.cit.companies.slice(0, 3).map((co) => {
        const img = logoHtml(co, ctx.logos, () => { shown = true; });
        const mark = co.state ? `<span class="fin-state">${esc(txt(fin.cit, "state_label") || t("fin.cit.state"))}</span>` : "";
        const clean = cleanCompanyName(co.name);
        return `<div class="cv-cit-row" title="${esc(co.name)}">
          <span class="fin-logo-box">${img}</span>
          <span class="fin-co"><span class="cv-cit-name">${esc(clean)}</span>${mark}</span>
          <b class="cv-cit-val">${esc(mon(co.tax_due))}</b>
        </div>`;
      }).join("");
      const notice = shown && ctx.logos?.notice ? `<p class="muted fin-notice">${esc(txt(ctx.logos.notice, "text"))}</p>` : "";
      body = `<div class="cv-cit-list">${rows}</div>${notice}`;
    }
    parts.push(`<div class="cv-card">
      <div class="cv-card-top"><span class="cv-card-title">${esc(t("fin.cit.heading"))}</span></div>
      ${capHtml}${body}
    </div>`);
  }

  if (c.county) {
    parts.push(`<p class="muted cv-note">${esc(t("fin.county", { income: mon(c.county.income), spending: mon(c.county.spending), debt: mon(c.county.debt) }))}</p>`);
  }
  return parts.join("");
}

export function financeScopeShort(id, fin) {
  const c = fin?.cities?.[id];
  if (!c?.total) return "";
  return t(c.city ? "fin.scopeShortCity" : "fin.scopeShort", { year: fin.year });
}

export function financeMethodHtml(id, fin, ctx = {}) {
  const c = fin?.cities?.[id];
  if (!c?.total) return "";
  const complete = fin.cit?.progress?.complete === true;
  const list = (fin.rules || []).filter((r) => !String(r.id).startsWith("cit_") || complete);
  if (!list.length) return "";
  return `<p><b>${esc(t("fin.title"))} (${esc(fin.year)}):</b></p><ul class="cv-method-list">${rules(list, ctx.sources)}</ul>`;
}

export function financeTeaserHtml(id, fin) {
  const c = fin?.cities?.[id];
  if (!c?.total) return "";
  const n = fin.national?.n_powiaty || 380;
  const tot = c.total, pc = tot.per_capita || {}, rk = tot.rank || {};
  const complete = fin.cit?.progress?.complete === true;
  const topCo = complete ? c.cit?.companies?.[0] : null;
  let right = "";
  if (topCo) {
    right = t("fin.cit.topOne", { name: cleanCompanyName(topCo.name, { stripForm: true }) });
  } else {
    const bits = [];
    if (num(pc.income)) bits.push(`${pln(pc.income)}/${t("fin.perCapShort")}`);
    if (num(rk.income)) bits.push(t("fin.rank", { r: int(rk.income), n }));
    right = bits.join(" · ");
  }
  return `<div class="fin-teaser">
    <span class="fin-teaser-l">${esc(t("fin.teaser", { year: fin.year }))}: <b>${esc(mon(tot.income))}</b></span>
    ${right ? `<span class="fin-teaser-r">${esc(right)}</span>` : ""}
  </div>`;
}

const loads = new Map();
function fallbackLoad(name) {
  if (!loads.has(name)) {
    loads.set(name, fetch(`data/${name}.json`).then((r) => {
      if (r.ok) return r.json();
      loads.delete(name);
      return null;
    }).catch(() => {
      loads.delete(name);
      return null;
    }));
  }
  return loads.get(name);
}

export async function mountFinanceTeaser(panel, loadData = null) {
  const slot = panel.querySelector("[data-fin-teaser]");
  if (!slot) return;
  const sec = slot.closest("section");
  if (sec) sec.hidden = true;
  const id = slot.dataset.finTeaser;
  const fin = await Promise.resolve(loadData ? loadData("finance") : fallbackLoad("finance")).catch(() => null);
  if (!slot.isConnected || !fin?.cities?.[id]) return;
  const html = financeTeaserHtml(id, fin);
  if (!html) return;
  slot.innerHTML = html;
  if (sec) sec.hidden = false;
}
