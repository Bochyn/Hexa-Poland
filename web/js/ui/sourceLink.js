import { esc } from "../format.js";

export function sourceHref(src) {
  const u = typeof src?.homepage === "string" ? src.homepage.trim() : "";
  if (!u || /\s/.test(u)) return "";
  try {
    const p = new URL(u);
    return p.protocol === "https:" || p.protocol === "http:" ? p.href : "";
  } catch { return ""; }
}

export function sourceLink(src, text) {
  const href = sourceHref(src);
  const id = typeof src?.id === "string" && src.id ? ` data-src="${esc(src.id)}"` : "";
  return href ? `<a class="src-link"${id} href="${esc(href)}" target="_blank" rel="noopener">${esc(text)}</a>` : esc(text);
}

export const findSource = (list, id) => (Array.isArray(list) ? list.find((s) => s.id === id) : null) || null;

export function tSource(tr, key, name, text, src, vars = {}) {
  const MARK = "\u0001";
  return esc(tr(key, { ...vars, [name]: MARK })).replace(MARK, () => sourceLink(src, text));
}
