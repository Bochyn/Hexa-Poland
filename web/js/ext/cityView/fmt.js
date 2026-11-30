import { lang, plural, t } from "../../i18n.js";
import { compact, money } from "../../format.js";
import { isPln } from "../../ui/tx.js";
export { compact, money, popShort } from "../../format.js";
export { zl } from "../../ui/tx.js";

export const peopleWord = (n) => plural(Math.round(n), [t("cv.cz.person"), t("cv.cz.fewPeople"), t("cv.cz.people")]);
export function peopleCount(n) {
  const s = compact(n);
  return `${s} ${/^[\d\s\u00a0]+$/.test(s) ? peopleWord(n) : t("cv.cz.people")}`;
}

export const yieldValue = (y, v) => (isPln(y.unit) ? money(v) : compact(v));

export const field = (o, key) => (lang() === "pl" && o?.[`${key}_pl`]) || o?.[key] || "";

export const fieldStrict = (o, key) => (lang() === "pl" ? o?.[`${key}_pl`] || "" : o?.[key] || "");
