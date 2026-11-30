import PL from "./i18n/pl.js";
import EN from "./i18n/en.js";

const dicts = { pl: { ...PL }, en: { ...EN } };
const KEY = "pwh.lang";
const warned = new Set();
let current = null;

const norm = (c) => (/^pl/i.test(String(c || "")) ? "pl" : /^en/i.test(String(c || "")) ? "en" : null);

function detect() {
  let q = null;
  try { q = norm(new URLSearchParams(globalThis.location?.search || "").get("lang")); } catch {}
  if (q) return q;
  try { const s = norm(globalThis.localStorage?.getItem(KEY)); if (s) return s; } catch {}
  return /^pl/i.test(globalThis.navigator?.language || "") ? "pl" : "en";
}

export function lang() {
  return (current ??= detect());
}

export function setLang(code) {
  current = norm(code) || "en";
  try { globalThis.localStorage?.setItem(KEY, current); } catch {}
  return current;
}

export function registerDict(l, obj) {
  Object.assign((dicts[l] ??= {}), obj);
}

export function t(key, vars) {
  let s = dicts[lang()]?.[key];
  if (s == null) {
    if (!warned.has(key)) { warned.add(key); console.warn(`i18n: missing key "${key}" (${lang()})`); }
    return key;
  }
  if (!vars) return s;
  return s.replace(/\{(\w+)(?:\|([^{}]*))?\}/g, (m, k, forms) => {
    if (vars[k] == null) return m;
    return forms ? plural(Number(vars[k]), forms.split("|")) : String(vars[k]);
  });
}

export function plural(n, forms) {
  const a = Math.abs(Math.trunc(n));
  let i;
  if (lang() === "pl") i = a === 1 ? 0 : a % 10 >= 2 && a % 10 <= 4 && (a % 100 < 12 || a % 100 > 14) ? 1 : 2;
  else i = a === 1 ? 0 : 1;
  return forms[i] ?? forms[forms.length - 1];
}

export function applyDom(root = document) {
  document.documentElement.lang = lang();
  root.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  root.querySelectorAll("[data-i18n-attr]").forEach((el) => {
    for (const part of el.dataset.i18nAttr.split(";")) {
      const [attr, key] = part.split(":");
      if (attr && key) el.setAttribute(attr.trim(), t(key.trim()));
    }
  });
}

export function initLangToggle() {
  applyDom();
  document.getElementById("btn-lang")?.addEventListener("click", () => {
    const next = lang() === "pl" ? "en" : "pl";
    setLang(next);
    const u = new URL(location.href);
    u.searchParams.set("lang", next);
    location.assign(u);
  });
}
