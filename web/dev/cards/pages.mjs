import { mkdirSync, readFileSync, readdirSync, writeFileSync, copyFileSync, existsSync } from "node:fs";
import { join, resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import PL from "../../js/i18n/pl.js";
import EN from "../../js/i18n/en.js";
import { buildContext, countyPage, voivodeships, indexSources } from "./county.mjs";
import { countySlugs } from "../../js/slug.js";
import { CHROME } from "./texts.mjs";
import { countyHtml, indexHtml, homeIndexHtml, homeEnHtml, shareStubHtml, sitemapXml, robotsTxt, countyPath, indexPath } from "./site.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(HERE, "../../..");
const LANGS = ["pl", "en"];
const DICT = { pl: PL, en: EN };

const write = (file, text) => { mkdirSync(dirname(file), { recursive: true }); writeFileSync(file, text); };
const readJson = (root, name, optional = false) => {
  const f = join(root, "web/data", name);
  if (optional && !existsSync(f)) return null;
  return JSON.parse(readFileSync(f, "utf8"));
};

const INLINE_SCRIPT = /<script\b(?![^>]*\bsrc=)(?![^>]*type="application\/ld\+json")[^>]*>/i;
const STYLE_TAG = /<style\b/i;

function htmlFiles(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((d) => {
    const p = join(dir, d.name);
    return d.isDirectory() ? htmlFiles(p) : d.name.endsWith(".html") ? [p] : [];
  });
}

export function writePages({ base, out, root = ROOT }) {
  const b = base.endsWith("/") ? base : base + "/";
  const raw = {
    cities: readJson(root, "cities.json"), nation: readJson(root, "nation.json"), world: readJson(root, "world.json"),
    finance: readJson(root, "finance.json"), sources: readJson(root, "sources.json"), logos: readJson(root, "logos.json", true),
  };
  const sources = Array.isArray(raw.sources) ? raw.sources : raw.sources.sources ?? raw.sources;
  const slugs = countySlugs(raw.cities, raw.world.states);
  const ctx = buildContext({ ...raw, sources, slugs });
  const counts = { counties: { pl: 0, en: 0 }, stubs: 0 };
  const entries = [{ pl: "", en: "en/" }, { pl: indexPath("pl"), en: indexPath("en") }];

  for (const c of ctx.list) {
    const slug = slugs.get(c.id);
    if (!/^[a-z0-9-]+$/.test(slug) || !/^[A-Za-z0-9_-]+$/.test(c.id)) throw new Error(`bad slug or id for ${c.id}: ${slug}`);
    for (const lang of LANGS) {
      const model = countyPage(c.id, ctx, lang);
      write(join(out, countyPath(lang, slug), "index.html"), countyHtml(model, { base: b, t: CHROME[lang], other: { slug } }));
      counts.counties[lang]++;
    }
    entries.push({ pl: countyPath("pl", slug), en: countyPath("en", slug) });
    const pl = countyPage(c.id, ctx, "pl");
    write(join(out, "p", c.id, "index.html"), shareStubHtml({ id: c.id, slug, base: b, t: CHROME.pl, name: pl.name, description: pl.description }));
    counts.stubs++;
  }
  for (const lang of LANGS) {
    write(join(out, indexPath(lang), "index.html"), indexHtml({ lang, base: b, t: CHROME[lang], voivodeships: voivodeships(ctx, lang), sources: indexSources(ctx, lang) }));
  }
  write(join(out, "index.html"), homeIndexHtml(readFileSync(join(root, "web/index.html"), "utf8"), { base: b, t: CHROME.pl, description: PL["app.description"] }));
  write(join(out, "en", "index.html"), homeEnHtml({ base: b, t: CHROME.en, description: EN["app.description"], pageTitle: EN["app.pageTitle"], voivodeships: voivodeships(ctx, "en") }));
  write(join(out, "sitemap.xml"), sitemapXml({ base: b, entries }));
  write(join(out, "robots.txt"), robotsTxt(b));
  for (const f of ["site.css", "r.js"]) { mkdirSync(join(out, "site"), { recursive: true }); copyFileSync(join(HERE, f), join(out, "site", f)); }

  for (const lang of LANGS) if (counts.counties[lang] !== 380) throw new Error(`expected 380 county pages in ${lang}, wrote ${counts.counties[lang]}`);
  for (const f of htmlFiles(out)) {
    const text = readFileSync(f, "utf8");
    if (INLINE_SCRIPT.test(text)) throw new Error(`inline script in ${f}`);
    if (STYLE_TAG.test(text)) throw new Error(`<style> tag in ${f}`);
  }
  return counts;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const o = {};
  const a = process.argv.slice(2);
  for (let i = 0; i < a.length; i += 2) o[a[i].replace(/^--/, "")] = a[i + 1];
  if (!/^https?:\/\/.+/.test(o.base || "") || !o.out) {
    console.error("usage: node web/dev/cards/pages.mjs --base https://example.org/ --out dist");
    process.exit(2);
  }
  const t0 = Date.now();
  try {
    const c = writePages({ base: o.base, out: resolve(o.out) });
    console.log(`pages: ${c.counties.pl} PL + ${c.counties.en} EN county pages, ${c.stubs} share stubs, index/home pages, sitemap, robots in ${((Date.now() - t0) / 1000).toFixed(1)} s`);
  } catch (e) {
    console.error(e);
    process.exit(1);
  }
}
