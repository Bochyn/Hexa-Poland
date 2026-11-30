import { registerDict, lang } from "../../i18n.js";
import PL from "../../i18n/advisors-pl.js";
import EN from "../../i18n/advisors-en.js";

registerDict("pl", PL);
registerDict("en", EN);

export const hasText = (key) => key in (lang() === "pl" ? PL : EN);
