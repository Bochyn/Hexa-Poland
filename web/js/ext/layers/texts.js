import { registerDict, lang, t } from "../../i18n.js";
import PL from "../../i18n/layers-pl.js";
import EN from "../../i18n/layers-en.js";

registerDict("pl", PL);
registerDict("en", EN);

export const lt = (key, vars, fallback = "") => (key in (lang() === "pl" ? PL : EN) ? t(key, vars) : fallback);
