import "./texts.js";
import { t } from "../../i18n.js";
import { esc } from "../../format.js";
import { dataText } from "../../ui/tx.js";
import { placesOfPowiat, figureText, mainFigure, placeName, gminaRows, gminaLines, clubRows, clubWhat, capacityOf, clubLogoSrc, clubLogoImg, clubLogoNotice, clubLogoCredits } from "../../ui/placeCard.js";
import { findSource, sourceLink } from "../../ui/sourceLink.js";

export const placesRows = (file, cityId) => placesOfPowiat(file, cityId);

export function placesHtml(file, cityId, sources = null, logos = null) {
  if (!file || !Array.isArray(file.places)) return { html: "", places: [], gminaPlaces: [] };
  const groups = placesRows(file, cityId);
  const regular = groups.flatMap((g) => g.places);
  const clubs = clubRows(file, cityId);
  const places = [...regular, ...clubs.map((c) => c.venue)];
  if (!places.length) return { html: `<p class="muted cv-note">${esc(t("cv.places.empty"))}</p>`, places, gminaPlaces: [] };
  const gm = gminaRows(file, cityId);
  const gi = file.gmina_income || {};
  const src = findSource(sources, (gi.sources || [])[0]);
  const gminaHtml = gm.length ? `
    <h4 class="cv-h4">${esc(t("cv.places.gminaTitle"))}</h4>
    <div class="cv-places">${gm.map(({ gmina }, i) => gminaLines(file, gmina, { tax: "cv.places.gminaTax", fee: "cv.places.gminaFee" }, { name: gmina.name })
      .map((l) => `<button type="button" class="cv-place cv-gmina" data-gmina="${i}"><span class="cv-place-n"><small class="cv-place-c">${esc(l.text)}</small></span><i aria-hidden="true">›</i></button>`).join("")).join("")}</div>
    <p class="cv-note">${esc(t("cv.places.gminaNote", { year: gi.year ?? "" }))}${src ? ` ${sourceLink(src, dataText(src, "title") || src.id)}` : ""}</p>` : "";
  const second = (p) => {
    if (p.category !== "landmark") return cat(p) ? dataText(cat(p), "name") : "";
    const g = p.gmina_name;
    return g && !placeName(p).toLowerCase().includes(String(g).toLowerCase()) ? t("place.gmina", { name: g }) : "";
  };
  const cat = (p) => (file.categories || []).find((c) => c.id === p.category);
  let k = 0;
  const body = groups.map(({ group, places: list }) => `
    <h4 class="cv-h4">${esc(dataText(group, "name"))} <span class="muted">(${list.length})</span></h4>
    <div class="cv-places">${list.map((p) => {
    const fig = mainFigure(p);
    const idx = k++;
    return `<button type="button" class="cv-place" data-place="${idx}" title="${esc(t("cv.places.row", { name: placeName(p) }))}">
      <span class="cv-place-n">${esc(placeName(p))}${second(p) ? `<small class="cv-place-c">${esc(second(p))}</small>` : ""}</span>
      <span class="cv-place-v">${fig ? `<span class="cv-place-f"><b>${esc(figureText(fig))}</b><small>${esc(dataText(fig, "label"))}${fig.year != null ? ` ${esc(fig.year)}` : ""}</small></span>` : ""}<i aria-hidden="true">›</i></span></button>`;
  }).join("")}</div>`).join("");
  const framed = clubs.some(({ club }) => clubLogoSrc(logos, club.qid));
  const notice = framed ? clubLogoNotice(logos) : "";
  const credits = framed ? clubLogoCredits(logos, clubs.map((c) => c.club)) : "";
  const clubsHtml = clubs.length ? `
    <h4 class="cv-h4">${esc(t("place.clubs"))} <span class="muted">(${clubs.length})</span></h4>
    <div class="cv-places">${clubs.map(({ club, venue, league }) => {
    const idx = k++;
    const cap = capacityOf(venue);
    const what = clubWhat(club, league);
    return `<button type="button" class="cv-place cv-club" data-place="${idx}" title="${esc(t("cv.places.row", { name: placeName(venue) }))}">
      ${framed ? `<span class="club-frame">${clubLogoImg(logos, club)}</span>` : ""}<span class="cv-place-n">${esc(club.name)}${what ? `<small class="cv-place-c">${esc(what)}</small>` : ""}<small class="cv-place-c">${esc(placeName(venue))}</small></span>
      <span class="cv-place-v">${cap ? `<span class="cv-place-f"><b>${esc(figureText(cap))}</b><small>${esc(t("place.capacity"))}${cap.year != null ? ` ${esc(cap.year)}` : ""}</small></span>` : ""}<i aria-hidden="true">›</i></span></button>`;
  }).join("")}</div>${notice ? `<p class="cv-note">${esc(notice)}</p>` : ""}${credits ? `<p class="cv-note cv-credits">${credits}</p>` : ""}` : "";
  const distinct = new Set(places).size;
  return { html: `<p class="cv-lead">${esc(t("cv.places.lead", { n: distinct }))}</p>${gminaHtml}${body}${clubsHtml}<p class="cv-note">${esc(t("cv.places.note"))}</p>`, places, gminaPlaces: gm.map((x) => x.place) };
}
