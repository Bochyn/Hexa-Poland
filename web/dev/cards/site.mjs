import { AUTHOR, REPO_URL, STORY_URL } from "../../js/brand.js";

export const escapeHtml = (s) =>
  String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
const e = escapeHtml;

export const countyPath = (lang, slug) => `${lang === "en" ? "en/" : ""}powiat/${slug}/`;
export const indexPath = (lang) => (lang === "en" ? "en/counties/" : "powiaty/");
export const homePath = (lang) => (lang === "en" ? "en/" : "");

export function rel(fromPath, toPath) {
  const from = fromPath.split("/").filter(Boolean);
  const to = toPath.split("/").filter(Boolean);
  const isDir = toPath === "" || toPath.endsWith("/");
  const dirs = isDir ? to.length : to.length - 1;
  let c = 0;
  while (c < from.length && c < dirs && from[c] === to[c]) c++;
  const out = "../".repeat(from.length - c) + to.slice(c).join("/") + (isDir && to.length > c ? "/" : "");
  return out || "./";
}

const withSlash = (b) => (b.endsWith("/") ? b : b + "/");
const abs = (base, path) => withSlash(base) + path;
const otherLang = (lang) => (lang === "en" ? "pl" : "en");
const LOCALE = { pl: "pl_PL", en: "en_GB" };
const safeUrl = (u) => (/^https?:\/\//i.test(String(u || "")) ? String(u) : "#");
const safeRel = (p) => (/^[\w][\w./-]*$/.test(String(p || "")) && !String(p).includes("..") ? String(p) : null);
const ld = (obj) => `<script type="application/ld+json">${JSON.stringify(obj).replace(/</g, "\\u003c")}</script>`;

const PERSON = { "@type": "Person", "@id": `${AUTHOR.url}/#person`, name: AUTHOR.name, url: AUTHOR.url, jobTitle: `${AUTHOR.role} ${AUTHOR.studio}` };
const website = (base, t) => ({ "@type": "WebSite", "@id": abs(base, "") + "#website", name: t.siteName, url: abs(base, "") });
const appHref = (from, lang, hash = "") => rel(from, "") + (lang === "en" ? "?lang=en" : "") + hash;

const icons = (from) => `<meta name="author" content="${e(AUTHOR.name)}">
<meta name="theme-color" content="#20303C">
<link rel="icon" href="${e(rel(from, "favicon.svg"))}" type="image/svg+xml">
<link rel="icon" href="${e(rel(from, "favicon-32.png"))}" type="image/png" sizes="32x32">
<link rel="icon" href="${e(rel(from, "favicon-16.png"))}" type="image/png" sizes="16x16">
<link rel="apple-touch-icon" href="${e(rel(from, "apple-touch-icon.png"))}">
<link rel="stylesheet" href="${e(rel(from, "site/site.css"))}">`;

const alternates = (base, own, pl, en) => `<link rel="canonical" href="${e(abs(base, own))}">
<link rel="alternate" hreflang="pl" href="${e(abs(base, pl))}">
<link rel="alternate" hreflang="en" href="${e(abs(base, en))}">
<link rel="alternate" hreflang="x-default" href="${e(abs(base, pl))}">`;

const imageTags = (url, alt) => `<meta property="og:image" content="${e(url)}">
<meta property="og:image:type" content="image/jpeg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="${e(alt)}">
<meta name="twitter:image" content="${e(url)}">`;

const social = ({ lang, base, own, title, description, siteName, image }) => `<meta property="og:type" content="website">
<meta property="og:locale" content="${LOCALE[lang]}">
<meta property="og:locale:alternate" content="${LOCALE[otherLang(lang)]}">
<meta property="og:site_name" content="${e(siteName)}">
<meta property="og:title" content="${e(title)}">
<meta property="og:description" content="${e(description)}">
<meta property="og:url" content="${e(abs(base, own))}">
${imageTags(image.url, image.alt)}
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="${e(title)}">
<meta name="twitter:description" content="${e(description)}">`;

const doc = (lang, head, body) => `<!doctype html>
<html lang="${lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
${head}
</head>
<body>
${body}
</body>
</html>
`;

const header = ({ lang, from, t, switchHref }) => `<header class="hd"><div>
<a class="brand" href="${e(rel(from, homePath(lang)))}"><img src="${e(rel(from, "favicon.svg"))}" width="28" height="28" alt="">${e(t.siteName)}</a>
<a class="ix" href="${e(rel(from, indexPath(lang)))}">${e(t.index)}</a>
<a class="lang" href="${e(switchHref)}" hreflang="${otherLang(lang)}" lang="${otherLang(lang)}">${e(t.otherLang)}</a>
</div></header>`;

const footer = ({ lang, from, t, switchHref }) => `<footer class="ft"><div class="wrap">
<p>${e(t.author)} <a href="${e(AUTHOR.url)}" rel="noopener">${e(AUTHOR.name)}</a>${AUTHOR.profiles.map((p) => ` · <a href="${e(p.url)}" rel="noopener">${e(p.name)}</a>`).join("")}</p>
<p>${e(t.license)}</p>
<nav><a href="${e(rel(from, homePath(lang)))}">${e(t.home)}</a> <a href="${e(rel(from, indexPath(lang)))}">${e(t.index)}</a> <a href="${e(appHref(from, lang, "#almanac=privacy"))}">${e(t.privacy)}</a> <a href="${e(REPO_URL)}" rel="noopener">GitHub</a> <a href="${e(switchHref)}" hreflang="${otherLang(lang)}" lang="${otherLang(lang)}">${e(t.otherLang)}</a></nav>
</div></footer>`;

const crumbs = (items) => `<nav class="crumbs" aria-label="breadcrumb"><ol>${items
  .map(([name, href], i) => `<li>${href && i < items.length - 1 ? `<a href="${e(href)}">${e(name)}</a>` : `<span${i === items.length - 1 ? ' aria-current="page"' : ""}>${e(name)}</span>`}</li>`)
  .join("")}</ol></nav>`;

const breadcrumbLd = (base, items) => ({
  "@type": "BreadcrumbList",
  itemListElement: items.map(([name, path], i) => ({ "@type": "ListItem", position: i + 1, name, item: abs(base, path) })),
});

const pct = (share, lang) => {
  const v = (Math.round(Number(share) * 1000) / 10).toFixed(1);
  return (lang === "pl" ? v.replace(".", ",") : v) + "%";
};

const sourceLink = (s) => `<a href="${e(safeUrl(s.url))}" target="_blank" rel="noopener">${e(s.name)}</a>`;

function noteDetails(note) {
  const cut = note.indexOf(". ") + 1 || 140;
  return `<details class="note"><summary>${e(note.slice(0, cut))}</summary>${e(note.slice(cut).trim())}</details>`;
}

function factHtml(f, t) {
  const val = e(f.text ?? "");
  const v = f.estimated && !String(f.text ?? "").startsWith("≈") ? `<span class="est" title="${e(t.estimated)}">≈&nbsp;${val}</span>` : val;
  const meta = [
    f.year ? `<span title="${e(t.year)}">${e(f.year)}</span>` : "",
    f.rank ? `<span class="pill" title="${e(t.rank)}">${e(f.rank)} / ${e(f.of)}</span>` : "",
  ].join("");
  return `<div class="fact"><dt>${e(f.label)}</dt><dd><span class="v">${v}</span>${f.unit ? `<span class="u">${e(f.unit)}</span>` : ""}${meta ? `<span class="m">${meta}</span>` : ""}${f.lowerNote ? `<small class="note">${e(f.lowerNote)}</small>` : ""}${!f.note ? "" : f.note.length > 220 ? noteDetails(f.note) : `<small class="note">${e(f.note)}</small>`}</dd></div>`;
}

function financeHtml(fin, lang, t) {
  const rows = fin.rows.map((r) => `<li><span class="l">${e(r.label)}</span><span class="r">${e(r.text)}</span>${r.perCapita != null || r.rank ? `<small>${r.perCapita != null ? `${e(r.perCapita)} ${e(t.perResident)}` : ""}</small><small class="r">${r.rank ? `${e(r.rank)}/${e(r.of ?? "")}`.replace(/\/$/, "") : ""}</small>` : ""}</li>`).join("");
  const divs = (fin.divisions || []).map((d) => `<li><span class="l">${e(d.name)} <small>${e(d.code)}</small></span><span class="r">${e(d.text)} <small>${e(pct(d.share, lang))}</small></span><span class="bar" role="presentation"><i style="width:${Math.max(1, Math.min(100, Math.round(Number(d.share) * 1000) / 10))}%"></i></span></li>`).join("");
  return `<section aria-labelledby="h-budget"><h2 id="h-budget">${e(t.budget)}${fin.year ? ` ${e(fin.year)}` : ""}</h2>
${fin.caption ? `<p class="sec-note" style="margin:0 2px 10px">${e(fin.caption)}</p>` : ""}<ul class="rows glass">${rows}</ul>
${divs ? `<ul class="rows glass" style="margin-top:12px" aria-label="${e(t.share)}">${divs}</ul>` : ""}
${fin.note ? `<p class="sec-note">${e(fin.note)}</p>` : ""}${fin.ranksNote ? `<p class="sec-note">${e(fin.ranksNote)}</p>` : ""}</section>`;
}

function citHtml(cit, t, root) {
  const items = (cit.companies || []).map((c) => {
    const src = safeRel(c.logo?.src);
    const lg = c.logo && src
      ? `<span class="lg"><img src="${e(root + src)}" width="56" height="56" loading="lazy" alt="${e(c.logo.alt || c.name)}"></span>`
      : `<span class="lg" aria-hidden="true">${e([...String(c.name)][0] || "")}</span>`;
    const credit = c.logo ? [c.logo.author, c.logo.license].filter(Boolean).map(String).join(", ") : "";
    const page = c.logo?.pageUrl || c.logo?.sourceUrl;
    const source = c.logo && (credit || page) ? `<small>${page ? `<a href="${e(safeUrl(page))}" rel="noopener">${e(credit || new URL(safeUrl(page), "http://x").hostname)}</a>` : e(credit)}</small>` : "";
    return `<li class="co">${lg}<div><b>${e(c.name)}</b><span>${e(c.text)}</span>${c.stateLabel ? ` <span class="pill st">${e(c.stateLabel)}</span>` : ""}${source}</div></li>`;
  }).join("");
  return `<section aria-labelledby="h-co"><h2 id="h-co">${e(t.companies)}</h2>
${cit.caption ? `<p class="sec-note" style="margin:0 2px 10px">${e(cit.caption)}</p>` : ""}${items ? `<ul class="cos">${items}</ul>` : cit.empty ? `<p class="glass" style="padding:14px 16px;margin:0">${e(cit.empty)}</p>` : ""}
${cit.note ? `<p class="sec-note">${e(cit.note)}</p>` : ""}${cit.rules?.length ? `<details class="note"><summary>${e(t.citRules)}</summary>${cit.rules.map((x) => `<p>${e(x)}</p>`).join("")}</details>` : ""}</section>`;
}

export function countyHtml(model, { base, t, other }) {
  const lang = model.lang, from = countyPath(lang, model.slug), o = otherLang(lang);
  const otherPath = countyPath(o, other?.slug ?? model.slug);
  const own = from;
  const pl = lang === "pl" ? from : otherPath, en = lang === "en" ? from : otherPath;
  const switchHref = rel(from, otherPath);
  const idx = indexPath(lang);
  const idxHref = rel(from, idx);
  const vSlug = model.voivodeshipSlug;
  const imageUrl = abs(base, from + "card.jpg");
  const alt = `${t.cardAlt}: ${model.name}`;
  const mapHref = appHref(from, lang, model.mapHash || "");
  const trail = [[t.siteName, homePath(lang)], [t.index, idx], [model.voivodeship, `${idx}#${vSlug}`], [model.name, from]];
  const crumbItems = [[t.siteName, rel(from, homePath(lang))], [t.index, idxHref], [model.voivodeship, `${idxHref}#${vSlug}`], [model.name, ""]];
  const graph = [
    {
      "@type": "WebPage", "@id": abs(base, own) + "#page", url: abs(base, own), name: model.title, description: model.description, inLanguage: lang,
      isPartOf: website(base, t), author: PERSON,
      primaryImageOfPage: { "@type": "ImageObject", url: imageUrl }, about: { "@id": abs(base, own) + "#area" },
      breadcrumb: { "@id": abs(base, own) + "#breadcrumb" },
    },
    {
      "@type": "AdministrativeArea", "@id": abs(base, own) + "#area", name: model.name,
      ...(model.official && model.official.toLocaleLowerCase("pl") !== model.name.toLocaleLowerCase("pl") ? { alternateName: model.official } : {}),
      containedInPlace: { "@type": "AdministrativeArea", name: model.voivodeship, containedInPlace: { "@type": "Country", name: lang === "pl" ? "Polska" : "Poland" } },
      image: imageUrl, url: abs(base, own),
    },
    { ...breadcrumbLd(base, trail), "@id": abs(base, own) + "#breadcrumb" },
  ];
  const head = `<title>${e(model.title)}</title>
<meta name="description" content="${e(model.description)}">
${alternates(base, own, pl, en)}
${icons(from)}
${social({ lang, base, own, title: model.title, description: model.description, siteName: t.siteName, image: { url: imageUrl, alt } })}
${ld({ "@context": "https://schema.org", "@graph": graph })}`;
  const sub = `${e(model.voivodeship)} · ${model.kind === "rights" ? e(t.cityRights) : `${e(t[model.seatKind ?? "seat"])}: ${e(model.seat)}`}`;
  const facts = model.facts?.length ? `<section aria-labelledby="h-facts"><h2 id="h-facts">${e(t.facts)}</h2><dl class="facts">${model.facts.map((f) => factHtml(f, t)).join("")}</dl></section>` : "";
  const nb = model.neighbours?.length
    ? `<section aria-labelledby="h-nb"><h2 id="h-nb">${e(t.neighbours)}</h2><ul class="chips">${model.neighbours.map((n) => `<li><a href="${e(rel(from, countyPath(lang, n.slug)))}">${e(n.name)}</a></li>`).join("")}</ul>${model.neighboursRule ? `<p class="sec-note">${e(model.neighboursRule)}</p>` : ""}</section>`
    : "";
  const src = model.sources?.length
    ? `<section aria-labelledby="h-src"><h2 id="h-src">${e(t.sources)}</h2><ul class="src">${model.sources.map((s) => `<li>${sourceLink(s)}</li>`).join("")}</ul></section>`
    : "";
  const body = `${header({ lang, from, t, switchHref })}
<main class="wrap">
${crumbs(crumbItems)}
<h1>${e(model.name)}</h1>
<p class="sub">${sub}</p>
<figure class="hero"><img src="card.jpg" width="1200" height="630" alt="${e(alt)}"><a class="cta" href="${e(mapHref)}" data-county="${e(model.id)}">${e(t.openMap)} →</a></figure>
<div class="lead">${(model.lead || []).map((p) => `<p>${e(p)}</p>`).join("")}</div>
${facts}
${model.finance ? financeHtml(model.finance, lang, t) : ""}
${model.cit ? citHtml(model.cit, t, rel(from, "")) : ""}
${nb}
${src}
</main>
${footer({ lang, from, t, switchHref })}`;
  return doc(lang, head, body);
}

export function indexHtml({ lang, base, t, voivodeships, sources = [] }) {
  const from = indexPath(lang), o = otherLang(lang);
  const switchHref = rel(from, indexPath(o));
  const image = { url: abs(base, `og-${lang}.jpg`), alt: `${t.siteName}: ${t.tagline}` };
  const trail = [[t.siteName, homePath(lang)], [t.index, from]];
  const head = `<title>${e(t.indexTitle)}</title>
<meta name="description" content="${e(t.indexDescription)}">
${alternates(base, from, indexPath("pl"), indexPath("en"))}
${icons(from)}
${social({ lang, base, own: from, title: t.indexTitle, description: t.indexDescription, siteName: t.siteName, image })}
${ld({
    "@context": "https://schema.org",
    "@graph": [
      { "@type": "CollectionPage", url: abs(base, from), name: t.indexTitle, description: t.indexDescription, inLanguage: lang,
        isPartOf: website(base, t), author: PERSON },
      breadcrumbLd(base, trail),
    ],
  })}`;
  const sections = voivodeships.map((v) => `<section aria-labelledby="v-${e(v.slug)}"><h2 id="${e(v.slug)}"><span id="v-${e(v.slug)}">${e(v.name)}</span></h2>
<ul class="vgrid">${v.counties.map((c) => `<li><a class="tile" href="${e(rel(from, countyPath(lang, c.slug)))}">${e(c.name)}${c.kind === "rights" ? `<small>${e(t.cityRights)}</small>` : ""}</a></li>`).join("")}</ul></section>`).join("\n");
  const body = `${header({ lang, from, t, switchHref })}
<main class="wrap">
${crumbs([[t.siteName, rel(from, homePath(lang))], [t.index, ""]])}
<h1>${e(t.indexTitle.replace(/\s*\|\s*[^|]*$/, ""))}</h1>
<p class="sub">${e(t.indexLead)}</p>
<nav aria-label="${e(t.voivodeship)}"><ul class="chips jump">${voivodeships.map((v) => `<li><a href="#${e(v.slug)}">${e(v.name)}</a></li>`).join("")}</ul></nav>
${sections}
${sources.length ? `<section aria-labelledby="h-src"><h2 id="h-src">${e(t.indexSources ?? t.sources)}</h2><ul class="src">${sources.map((s) => `<li>${sourceLink(s)}</li>`).join("")}</ul></section>` : ""}
</main>
${footer({ lang, from, t, switchHref })}`;
  return doc(lang, head, body);
}

export function homeHeadBlock({ lang, base, t, description }) {
  const own = homePath(lang);
  const image = { url: abs(base, `og-${lang}.jpg`), alt: `${t.siteName}: ${t.tagline}` };
  return `${alternates(base, own, "", "en/")}
<meta property="og:url" content="${e(abs(base, own))}">
${imageTags(image.url, image.alt)}
${ld({
    "@context": "https://schema.org", ...website(base, t), inLanguage: lang, description,
    author: PERSON, publisher: PERSON,
    ...(STORY_URL[lang] ? { subjectOf: { "@type": "CreativeWork", name: t.siteName, url: STORY_URL[lang] } } : {}),
  })}`;
}

export function homeIndexHtml(src, { base = "", t, description }) {
  if (!base) return src;
  const block = homeHeadBlock({ lang: "pl", base, t, description }).split("\n").map((l) => "  " + l).join("\n") + "\n  ";
  const card = '<meta name="twitter:card" content="summary">', sheet = '<link rel="stylesheet"';
  if (!src.includes(card) || !src.includes(sheet)) throw new Error("web/index.html: the twitter:card meta or the first stylesheet link is missing");
  return src.replace(card, '<meta name="twitter:card" content="summary_large_image">').replace(sheet, () => block + sheet);
}

export function homeEnHtml({ base, t, description, pageTitle, voivodeships = [] }) {
  const from = "en/";
  const app = appHref(from, "en");
  const switchHref = rel(from, "");
  const idx = rel(from, indexPath("en"));
  const head = `<title>${e(pageTitle)}</title>
<meta name="description" content="${e(description)}">
${icons(from)}
${homeHeadBlock({ lang: "en", base, t, description })}
<meta property="og:type" content="website">
<meta property="og:locale" content="${LOCALE.en}">
<meta property="og:locale:alternate" content="${LOCALE.pl}">
<meta property="og:site_name" content="${e(t.siteName)}">
<meta property="og:title" content="${e(pageTitle)}">
<meta property="og:description" content="${e(description)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="${e(pageTitle)}">
<meta name="twitter:description" content="${e(description)}">`;
  const body = `${header({ lang: "en", from, t, switchHref })}
<main class="wrap">
<h1 style="margin-top:36px">${e(pageTitle)}</h1>
<p class="sub">${e(description)}</p>
<p><a class="cta big" href="${e(app)}">${e(t.openMap)} →</a></p>
<h2>${e(t.index)}</h2>
<p><a href="${e(idx)}">${e(t.indexTitle.replace(/\s*\|\s*[^|]*$/, ""))}</a></p>
${voivodeships.length ? `<nav aria-label="${e(t.voivodeship)}"><ul class="chips jump">${voivodeships.map((v) => `<li><a href="${e(idx + "#" + v.slug)}">${e(v.name)}</a></li>`).join("")}</ul></nav>` : ""}
</main>
${footer({ lang: "en", from, t, switchHref })}`;
  return doc("en", head, body);
}

export function shareStubHtml({ id, slug, base, t, name, description }) {
  const from = `p/${id}/`;
  const county = countyPath("pl", slug);
  const title = `${name} · ${t.siteName}`;
  const image = { url: abs(base, county + "card.jpg"), alt: `${t.cardAlt}: ${name}` };
  const target = `${rel(from, "")}#card=${encodeURIComponent(id)}&src=og`;
  const head = `<title>${e(title)}</title>
<meta name="description" content="${e(description)}">
<meta name="robots" content="noindex">
<link rel="canonical" href="${e(abs(base, county))}">
${icons(from)}
${social({ lang: "pl", base, own: county, title, description, siteName: t.siteName, image })}
<meta http-equiv="refresh" content="0;url=${e(target)}">
<script src="${e(rel(from, "site/r.js"))}" defer></script>`;
  const body = `<main class="wrap" style="padding-top:32px">
<h1>${e(name)}</h1>
<p class="sub">${e(description)}</p>
<p><a class="cta" href="${e(target)}">${e(t.openMap)} →</a></p>
<p><a href="${e(rel(from, county))}">${e(name)}</a></p>
</main>`;
  return doc("pl", head, body);
}

const xml = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&apos;");

export function sitemapXml({ base, entries }) {
  const links = (x) => ["pl", "en", "x-default"].map((h) => `    <xhtml:link rel="alternate" hreflang="${h}" href="${xml(abs(base, h === "en" ? x.en : x.pl))}"/>`).join("\n");
  const urls = entries.flatMap((x) => [x.pl, x.en].map((p) => `  <url>\n    <loc>${xml(abs(base, p))}</loc>\n${links(x)}\n  </url>`));
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n${urls.join("\n")}\n</urlset>\n`;
}

export const robotsTxt = (base) => `User-agent: *\nAllow: /\n\nSitemap: ${abs(base, "sitemap.xml")}\n`;
