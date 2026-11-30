import { t, lang, registerDict } from "../i18n.js";
import { esc, int, dec, pct } from "../format.js";
import { showPanel, hidePanel, powiatLabel } from "./infoPanel.js";
import { findSource, sourceHref, sourceLink, tSource } from "./sourceLink.js";
import { dataText } from "./tx.js";
import PL from "../i18n/places-pl.js";
import EN from "../i18n/places-en.js";

registerDict("pl", PL);
registerDict("en", EN);

const MAX_FIGURES = 4;
const KEY_WORDS = /^[A-Za-z0-9_-]+$/;

export const safeHref = (u) => sourceHref({ homepage: u });

export function wikiHref(lng, title) {
  if (!KEY_WORDS.test(lng) || typeof title !== "string" || !title.trim()) return "";
  return `https://${lng}.wikipedia.org/wiki/${encodeURIComponent(title.trim().replace(/ /g, "_"))}`;
}

const wikidataHref = (qid) => (typeof qid === "string" && /^Q\d{1,12}$/.test(qid) ? `https://www.wikidata.org/wiki/${qid}` : "");

export const placeName = (p) => dataText(p, "name");

export function figureText(f) {
  const v = f?.value;
  if (typeof v !== "number" || !Number.isFinite(v)) return "";
  const n = Number.isInteger(v) || Math.abs(v) >= 1000 ? int(v) : dec(v, 1);
  const unit = dataText(f, "unit");
  return `${f.estimated ? "≈ " : ""}${n}${unit ? ` ${unit}` : ""}`;
}

export function buildIndex(file) {
  const index = new Map();
  for (const p of file?.places || []) {
    if (!p || p.ref == null) continue;
    const k = `${p.layer}:${p.ref}`;
    if (!index.has(k)) index.set(k, []);
    index.get(k).push(p);
  }
  return index;
}

export function findPlace(index, layer, ref, kind = null) {
  const list = index?.get(`${layer}:${ref}`);
  if (!list?.length) return null;
  return (kind && list.find((p) => p.category === kind)) || list[0];
}

export function placesOfPowiat(file, cityId) {
  const mine = (file?.places || []).filter((p) => p && p.category !== "venue" && p.city != null && String(p.city) === String(cityId));
  const out = [];
  const seen = new Set();
  for (const g of file?.groups || []) {
    const list = mine.filter((p) => categoryGroup(file, p) === g.id);
    for (const p of list) seen.add(p);
    if (list.length) out.push({ group: g, places: list });
  }
  const rest = mine.filter((p) => !seen.has(p));
  if (rest.length) out.push({ group: { id: "other", name: "Other", name_pl: "Inne" }, places: rest });
  return withLandmarks(file, cityId, out);
}

function withLandmarks(file, cityId, groups) {
  const ids = file?.landmarks?.[String(cityId)];
  const all = groups.flatMap((g) => g.places);
  const listed = (Array.isArray(ids) ? ids : []).map((id) => all.find((p) => p.id === id)).filter(Boolean);
  if (!listed.some((p) => p.category === "landmark")) return groups;
  const gone = new Set(listed);
  const out = groups.map((g) => ({ ...g, places: g.places.filter((p) => !gone.has(p)) })).filter((g) => g.places.length);
  const sub = { group: { id: "landmarks", name: "Landmarks", name_pl: "Charakterystyczne budynki" }, places: listed };
  const k = out.findIndex((g) => g.group.id === "heritage");
  out.splice(k < 0 ? out.length : k + 1, 0, sub);
  return out;
}

export function gminaRows(file, cityId) {
  const out = [];
  for (const [code, g] of Object.entries(file?.gminas || {})) {
    if (String(g.powiat) !== String(cityId) || !(g.show_property_tax || g.show_mining_fee)) continue;
    const place = (file.places || []).find((p) => p.gmina === code);
    if (place) out.push({ code, gmina: g, place });
  }
  return out.sort((a, b) => (b.gmina.property_tax_share || 0) - (a.gmina.property_tax_share || 0));
}

const share = (x) => pct(x, typeof x === "number" && x > 0 && x < 0.001 ? 2 : 1);

const SPORTS = new Set(["football", "volleyball", "basketball", "handball", "speedway", "ice_hockey"]);

export const sportName = (s) => t(`place.sport.${SPORTS.has(s) ? s : "other"}`);

export const clubWhat = (club, league) => [SPORTS.has(club?.sport) ? sportName(club.sport) : "", league ? league.name : ""].filter(Boolean).join(" · ");

export const leagueOf = (file, club) => (club?.league ? (file?.leagues || []).find((l) => l.id === club.league) || null : null);

export function clubRows(file, cityId) {
  const byId = new Map((file?.places || []).map((p) => [p.id, p]));
  const out = [];
  for (const r of file?.clubs?.[String(cityId)] || []) {
    const venue = byId.get(r.venue);
    const club = venue?.clubs?.find((c) => c.qid === r.club);
    if (venue && club) out.push({ club, venue, league: leagueOf(file, club) });
  }
  return out;
}

const CLUB_LOGO = /^club_logos\/Q[0-9]+\.png$/;
export const clubLogoSrc = (logos, qid) => {
  const f = logos?.logos?.[qid]?.file;
  return typeof f === "string" && CLUB_LOGO.test(f) ? `data/${f}` : "";
};
export const clubLogoImg = (logos, club) => {
  const src = clubLogoSrc(logos, club?.qid);
  return src ? `<img class="club-logo" src="${esc(src)}" alt="" loading="lazy" width="36" height="36">` : "";
};
export const clubLogoNotice = (logos) => dataText(logos?.notice, "text") || "";
export function clubLogoCredits(logos, clubs) {
  const seen = new Set();
  const parts = [];
  for (const c of clubs || []) {
    const e = logos?.logos?.[c?.qid];
    if (!e || seen.has(c.qid) || !clubLogoSrc(logos, c.qid)) continue;
    seen.add(c.qid);
    const page = safeHref(e.page_url);
    const name = page ? `<a href="${esc(page)}" target="_blank" rel="noopener">${esc(c.name)}</a>` : esc(c.name);
    const how = e.origin === "commons"
      ? ["Wikimedia Commons", e.license, creditAuthor(e.author)].filter(Boolean).join(", ")
      : t("place.clubLogoSite");
    parts.push(`${name} (${esc(how)})`);
  }
  return parts.length ? `${esc(t("place.clubLogoSources"))} ${parts.join("; ")}. ${esc(t("place.clubLogoChanged"))}` : "";
}
const creditAuthor = (a) => (typeof a === "string" && a.trim() && !/https?:|www\.|unknown author/i.test(a) ? a.trim().slice(0, 60) : "");

export const capacityOf = (venue) => (venue?.figures || []).find((f) => f.key === "capacity" && figureText(f)) || null;

export function gminaLines(file, g, textKeys = { tax: "place.gmina.tax", fee: "place.gmina.fee" }, vars = {}) {
  const gi = file?.gmina_income || {};
  const out = [];
  if (g?.show_property_tax) out.push({ key: "tax", text: t(textKeys.tax, { ...vars, share: share(g.property_tax_share), median: share(gi.median_property_tax_share) }) });
  if (g?.show_mining_fee) out.push({ key: "fee", text: t(textKeys.fee, { ...vars, share: share(g.mining_fee_share), median: share(gi.median_mining_fee_share_receiving), n: gi.mining_fee_gminas, nf: int(gi.mining_fee_gminas) }) });
  return out;
}

const categoryOf = (file, p) => (file?.categories || []).find((c) => c.id === p.category) || null;
const categoryGroup = (file, p) => categoryOf(file, p)?.group ?? null;

export const mainFigure = (p) => (p?.figures || []).find((f) => figureText(f)) || null;

const extLink = (href, text) => `<a href="${esc(href)}" target="_blank" rel="noopener">${esc(text)}</a>`;

function figuresHtml(place, ctx) {
  const opened = Number.isInteger(place.opened) ? `<div class="pc-fig"><span class="pc-fl">${esc(t("place.opened"))}</span><b class="pc-fv">${esc(place.opened)}</b></div>` : "";
  const rows = (place.figures || []).filter((f) => figureText(f)).slice(0, MAX_FIGURES).map((f) => {
    const src = findSource(ctx.sources, f.source);
    const srcName = src ? dataText(src, "title") || f.source : f.source || "";
    const yearShown = f.year != null && !(srcName && srcName.includes(String(f.year)));
    const meta = [yearShown ? esc(f.year) : "", srcName ? (src ? sourceLink(src, srcName) : esc(srcName)) : ""].filter(Boolean).join(" · ");
    return `<div class="pc-fig"><span class="pc-fl">${esc(dataText(f, "label"))}</span><b class="pc-fv">${esc(figureText(f))}</b>${meta ? `<small class="pc-fm">${meta}</small>` : ""}</div>`;
  });
  return rows.join("") + opened;
}

function clubsHtml(place, ctx) {
  if (!Array.isArray(place.clubs) || !place.clubs.length) return "";
  const framed = place.clubs.some((c) => clubLogoSrc(ctx.logos, c.qid));
  const items = place.clubs.map((c) => {
    const lg = leagueOf(ctx.file, c);
    const note = lg ? dataText(lg, "note") : "";
    const what = clubWhat(c, lg);
    const img = clubLogoImg(ctx.logos, c);
    const page = ctx.logos?.logos?.[c.qid]?.page_url;
    const link = img && typeof page === "string" && /^https?:\/\/[^\s]+$/.test(page);
    const frame = !framed ? "" : link
      ? `<a class="club-frame" href="${esc(page)}" target="_blank" rel="noopener" title="${esc(t("place.clubLogo", { name: c.name }))}">${img}</a>`
      : `<span class="club-frame">${img}</span>`;
    return `<li class="pc-club"${note ? ` title="${esc(note)}"` : ""}>${frame}<span class="pc-club-t"><b>${esc(c.name)}</b>${what ? ` <span class="pc-note">${esc(what)}</span>` : ""}${note ? `<small class="pc-note">${esc(note)}</small>` : ""}</span></li>`;
  });
  const notice = framed ? clubLogoNotice(ctx.logos) : "";
  const credits = framed ? clubLogoCredits(ctx.logos, place.clubs) : "";
  return `<ul class="pc-clubs">${items.join("")}</ul>${notice ? `<p class="pc-note">${esc(notice)}</p>` : ""}${credits ? `<p class="pc-note">${credits}</p>` : ""}`;
}

function quoteOf(place, ctx) {
  const lng = lang();
  const q = ctx.wiki?.quotes?.[place.id]?.[lng];
  if (!q || typeof q.text !== "string" || !q.text.trim()) return null;
  const href = safeHref(q.url);
  let host = "";
  try { host = new URL(href).hostname; } catch {  }
  if (!href || host !== `${lng}.wikipedia.org` || !String(q.title || "").trim()) return null;
  return { text: q.text.trim(), title: String(q.title), href };
}

function quoteHtml(place, ctx) {
  const q = quoteOf(place, ctx);
  if (!q) return "";
  const w = ctx.wiki;
  const pl = lang() === "pl";
  const licText = String(w.license || "CC BY-SA 4.0");
  const licHref = safeHref(w.license_url);
  const lic = licHref ? extLink(licHref, licText) : esc(licText);
  const authors = (pl && w.authors_pl) || w.authors || t("place.quote.authors");
  return `<blockquote class="pc-quote" lang="${esc(lang())}">${esc(q.text)}</blockquote>
    <p class="pc-attr">${esc(t("place.quote.article", { link: "\u0001" })).replace("\u0001", () => extLink(q.href, q.title))}<br>${
      esc(t("place.quote.license", { link: "\u0001" })).replace("\u0001", () => lic)} · ${esc(authors)}</p>`;
}

function linksHtml(place, ctx) {
  const l = place.links || {};
  const items = [];
  const pl = wikiHref("pl", l.wiki_pl), en = wikiHref("en", l.wiki_en);
  if (pl) items.push(extLink(pl, t("place.link.wikiPl")));
  if (en) items.push(extLink(en, t("place.link.wikiEn")));
  const site = safeHref(l.website);
  if (site) items.push(extLink(site, t("place.link.site")));
  const wd = wikidataHref(l.qid);
  if (wd) items.push(extLink(wd, t("place.link.wikidata")));
  const srcId = (place.figures || []).find((f) => f.source)?.source;
  const src = findSource(ctx.sources, srcId);
  if (src && sourceHref(src)) items.push(tSource(t, "place.link.source", "src", dataText(src, "title") || srcId, src));
  return items.length ? `<p class="pc-links">${items.join('<span class="pc-sep" aria-hidden="true"> · </span>')}</p>` : "";
}

const MAX_NEIGHBOURS = 8;

function gminaHtml(place, ctx) {
  const g = place.gmina != null ? ctx.file?.gminas?.[place.gmina] : null;
  if (!g || !(g.show_property_tax || g.show_mining_fee)) return "";
  const gi = ctx.file.gmina_income || {};
  const lines = gminaLines(ctx.file, g).map((l) => `<p class="pc-gline">${esc(l.text)}</p>`).join("");
  const src = findSource(ctx.sources, (gi.sources || [])[0]);
  const srcName = src ? dataText(src, "title") || src.id : "";
  const meta = [gi.year != null ? esc(gi.year) : "", src ? sourceLink(src, srcName) : ""].filter(Boolean).join(" · ");
  const rule = (lang() === "pl" && ctx.file.rules_pl?.gmina_income) || ctx.file.rules?.gmina_income || "";
  const others = (ctx.file.places || []).filter((p) => p.gmina === place.gmina && p.id !== place.id);
  const lowerFirst = (s) => (/^[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]/.test(s) ? s[0].toLowerCase() + s.slice(1) : s);
  const kindOf = (p) => { const c = categoryOf(ctx.file, p); return c ? lowerFirst(dataText(c, "name")) : ""; };
  const shown = others.slice(0, MAX_NEIGHBOURS).map((p) => `<button type="button" class="pc-other" data-place-id="${esc(p.id)}">${esc(placeName(p))}${kindOf(p) ? ` (${esc(kindOf(p))})` : ""}</button>`);
  const more = others.length > MAX_NEIGHBOURS ? ` <span class="pc-note">${esc(t("place.gmina.more", { n: others.length - MAX_NEIGHBOURS }))}</span>` : "";
  return `${lines}${meta ? `<p class="pc-note">${meta}</p>` : ""}${
    rule ? `<details class="pc-rule"><summary>${esc(t("place.gmina.rule"))}</summary><p class="pc-note">${esc(rule)}</p></details>` : ""}${
    shown.length ? `<p class="pc-others">${esc(t("place.gmina.others"))} ${shown.join(", ")}${more}</p>` : ""}`;
}

export function placeCardSpec(place, ctx = {}) {
  const cat = categoryOf(ctx.file, place);
  const where = [];
  if (place.gmina_name) where.push(t("place.gmina", { name: place.gmina_name }));
  const powiat = place.city != null ? ctx.powiatLabel?.(place.city) : "";
  if (powiat && powiat !== place.gmina_name) where.push(powiat);

  const figures = figuresHtml(place, ctx);
  const sentence = dataText(place, "text");
  const pointNote = ["town", "area", "gmina_centre"].includes(place.point) ? t(`place.point.${place.point}`) : "";
  const about = [sentence ? `<p class="pc-text">${esc(sentence)}</p>` : "", pointNote ? `<p class="pc-note">${esc(pointNote)}</p>` : ""].join("");
  const quote = quoteHtml(place, ctx);
  const gmina = gminaHtml(place, ctx);
  const clubs = clubsHtml(place, ctx);
  const links = linksHtml(place, ctx);
  const showPowiat = ctx.canOpenPowiat && place.city != null
    ? `<button type="button" class="pc-powiat" data-show-powiat title="${esc(t("place.showPowiat.tip", { name: powiat || place.city }))}">${esc(t("place.showPowiat"))} ›</button>` : "";

  return {
    kind: "place",
    kindLabel: (cat && dataText(cat, "name")) || t("place.kind"),
    stripe: "var(--accent-strong)",
    title: placeName(place),
    sub: where.length ? esc(where.join(" · ")) : "",
    sections: [
      figures ? { title: esc(t("place.figures")), html: `<div class="pc-figs">${figures}</div>` } : null,
      about ? { title: esc(t("place.about")), html: about } : null,
      clubs ? { title: esc(t("place.clubs")), html: clubs } : null,
      quote ? { title: esc(t("place.quote.title")), html: quote } : null,
      gmina ? { title: esc(t("place.gmina.title")), html: gmina } : null,
      links || showPowiat ? { title: esc(t("place.links")), html: links + showPowiat } : null,
    ],
  };
}

const panelEl = () => document.getElementById("city-panel");

export function installPlaceCard(app) {
  let file, wiki, logos = null, index = null, loading = null, ready = false;
  let openId = null;

  function load() {
    loading ??= Promise.all([
      app.loadData("places").catch(() => null),
      app.loadData("places_wiki").catch(() => null),
      app.loadData("club_logos").catch(() => null),
    ]).then(([f, w, l]) => {
      file = f && Array.isArray(f.places) ? f : null;
      wiki = w && w.quotes ? w : null;
      logos = l && l.logos ? l : null;
      index = file ? buildIndex(file) : null;
      ready = true;
      return file;
    });
    return loading;
  }
  const isOpen = () => panelEl()?.dataset.kind === "place" && !panelEl().hidden;
  const powiatLabelOf = (id) => {
    const c = app.cityById?.get(String(id));
    return c ? powiatLabel(c) : "";
  };

  function showPowiat(place) {
    const city = app.cityById?.get(String(place.city));
    if (!city) return;
    if (app.cityView?.open) app.cityView.open(city);
    else app.selectCity(city, { fly: true });
  }

  function open(place, opts = {}) {
    if (!place) return false;
    if (!ready) { load().then(() => open(place, opts)); return true; }
    const spec = placeCardSpec(place, {
      file, wiki, logos, sources: app.data.sources, powiatLabel: powiatLabelOf,
      canOpenPowiat: !!app.cityById?.get(String(place.city)) && !(app.mode === "city" && String(app.state?.selectedCity?.id) === String(place.city)),
    });
    if (opts.fly && Number.isFinite(place.x) && Number.isFinite(place.y)) {
      app.flyTo(place.x, place.y, Math.max(app.cam.scale, 6), 700);
    }
    openId = place.id;
    const st = app.state;
    if (!app.mode && st && (st.selectedCity || st.selectedState != null || st.selectedCell != null)) app.clearSelection();
    showPanel({
      ...spec,
      onClose: close,
      onPedia: () => app.pedia?.open?.(),
      wire(panel) {
        panel.querySelector("[data-show-powiat]")?.addEventListener("click", () => showPowiat(place));
        panel.querySelectorAll("[data-place-id]").forEach((b) => b.addEventListener("click", () => {
          open((file.places || []).find((p) => p.id === b.dataset.placeId), { fly: true });
        }));
        if (!panel.hasAttribute("tabindex")) panel.tabIndex = -1;
        panel.focus({ preventScroll: true });
      },
    });
    return true;
  }

  function close() {
    if (!isOpen()) return false;
    openId = null;
    hidePanel();
    return true;
  }

  function openFor(layer, ref, kind, fallback) {
    const go = () => {
      const place = findPlace(index, layer, ref, kind);
      return place ? open(place) : false;
    };
    if (ready) return go();
    load().then(() => { if (!go()) fallback?.(); }, () => fallback?.());
    return true;
  }
  const fallbackFor = (ev) => () => {
    if (!ev) return;
    if (ev.city) app.selectCity(ev.city);
    else if (ev.state != null) app.selectState(ev.state, { fly: app.isMobile?.() });
  };

  return {
    open, close, isOpen, load,
    get usable() { return !ready || !!index; },
    get ready() { return ready; }, prefetch: () => { load(); },
    get openId() { return openId; },
    place: (layer, ref, kind) => findPlace(index, layer, ref, kind),
    openForItem(layerId, item, ev) {
      const d = item?.data;
      if (!d || d.id == null) return false;
      if (layerId === "hubs") return openFor("hubs", d.id, item.kind, fallbackFor(ev));
      if (layerId === "forts" || layerId === "wonders") return openFor(layerId, d.id, null, fallbackFor(ev));
      return false;
    },
    openForResource(item, ev) {
      const k = app.data.resources?.items?.indexOf(item);
      return k >= 0 ? openFor("resources", k, null, fallbackFor(ev)) : false;
    },
  };
}
