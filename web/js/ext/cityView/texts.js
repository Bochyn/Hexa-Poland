import { lang, registerDict } from "../../i18n.js";
import PL from "../../i18n/city-pl.js";
import EN from "../../i18n/city-en.js";

registerDict("pl", PL);
registerDict("en", EN);

export const hasText = (key) => key in (lang() === "pl" ? PL : EN);
