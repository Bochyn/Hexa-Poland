import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { readFileSync } from "node:fs";
import PL from "./web/js/i18n/layers-pl.js";
import EN from "./web/js/i18n/layers-en.js";
import { installationKind, fortTier, isMemorial, wonderGlyph, wonderCounts, resourceClasses } from "./web/js/ext/layers/data.js";
import { resourceClass, RESOURCE_CLASSES } from "./web/js/icons.js";
import { setLang } from "./web/js/i18n.js";
import "./web/js/ext/layers/texts.js";
import { tips } from "./web/js/ext/layers/tips.js";
const d = (n) => JSON.parse(readFileSync(`./web/data/${n}.json`, "utf8"));
const mil = d("military"), won = d("wonders"), res = d("resources");
const out = {};
out.dict = { pl: Object.keys(PL).sort(), en: Object.keys(EN).sort(),
  emptyPl: Object.entries(PL).filter(([, v]) => !String(v).trim()).map(([k]) => k),
  emptyEn: Object.entries(EN).filter(([, v]) => !String(v).trim()).map(([k]) => k) };
out.kinds = Object.fromEntries(["garrison", "airfield", "landing_site", "wot_unit", "range"].map((k) => [k, mil.installations.filter((i) => installationKind(i) === k).length]));
out.kindsNull = mil.installations.filter((i) => !installationKind(i)).length;
out.tiers = [...new Set(mil.installations.map((i) => fortTier(i, mil)))].sort();
const ausch = won.wonders.find((x) => x.name === "Auschwitz-Birkenau");
out.ausch = { memorial: isMemorial(ausch), glyph: wonderGlyph(ausch), category: ausch.category };
out.counts = wonderCounts(won);
out.glyphs = [...new Set(won.wonders.map(wonderGlyph))].sort();
out.memorialGlyphs = won.wonders.filter((x) => wonderGlyph(x) === "memorial").length;
const cls = resourceClasses(res);
out.classes = [...cls.values()].sort();
out.typeCount = res.types.length;
out.allTyped = res.items.every((it) => ["bonus", "luxury", "strategic"].includes(cls.get(it.type)));
out.classSet = [...new Set(cls.values())].sort();
out.fieldWins = resourceClass({ id: "coal", class: "luxury" });
out.styles = [...RESOURCE_CLASSES].sort();
const tipFor = (id, lang) => {
  setLang(lang);
  const x = won.wonders.find((w) => w.id === id);
  return tips.wonder(x, { w: { raw: { states: [] } }, data: { wonders: won } });
};
out.tip = { pl: tipFor("memorial-31", "pl"), en: tipFor("memorial-31", "en"), park: tipFor("national_park-tatrzanski", "pl") };
console.log(JSON.stringify(out));
"""

FILES = [
    "web/js/ext/layers/data.js", "web/js/ext/layers/index.js", "web/js/ext/layers/layers.js", "web/js/ext/layers/model.js",
    "web/js/ext/layers/tips.js", "web/js/ext/layers/texts.js", "web/js/render/roads.js", "web/js/ui/roadPanel.js",
    "web/js/i18n/layers-pl.js", "web/js/i18n/layers-en.js", "web/js/render/art/sites.js", "web/js/icons.js",
]
BANNED = re.compile(r"\b(county|counties|CBSA|FAF|tons?|million dollars|dollars?)\b", re.I)


def literals(src):
    out, i, n = [], 0, len(src)

    def template(i):
        buf = []
        while i < n and src[i] != "`":
            if src[i] == "\\":
                i += 2
            elif src.startswith("${", i):
                depth, i = 1, i + 2
                while i < n and depth:
                    c = src[i]
                    if c == "`":
                        _, i = template(i + 1)
                        continue
                    if c in "\"'":
                        j = i + 1
                        while j < n and src[j] != c:
                            j += 2 if src[j] == "\\" else 1
                        i = j
                    depth += (c == "{") - (c == "}")
                    i += 1
            else:
                buf.append(src[i])
                i += 1
        return "".join(buf), i + 1

    while i < n:
        c = src[i]
        if src.startswith("//", i):
            i = src.find("\n", i) if "\n" in src[i:] else n
        elif src.startswith("/*", i):
            i = src.find("*/", i) + 2
        elif c == "`":
            text, i = template(i + 1)
            out.append(text)
        elif c in "\"'":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            out.append(src[i + 1:j])
            i = j + 1
        elif c == "/" and re.search(r"[(,=:\[!&|?{};]\s*$", src[max(0, i - 6):i]):
            j = i + 1
            while j < n and src[j] != "/" and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            i = j + 1
        else:
            i += 1
    return out


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebLayersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)

    def test_dictionaries_match_and_are_filled(self):
        d = self.o["dict"]
        self.assertEqual(d["pl"], d["en"])
        self.assertGreater(len(d["pl"]), 20)
        self.assertEqual((d["emptyPl"], d["emptyEn"]), ([], []))

    def test_military_kinds_cover_every_installation(self):
        o = self.o
        self.assertEqual(o["kindsNull"], 0)
        self.assertEqual(o["kinds"], {"garrison": 108, "airfield": 18, "landing_site": 17, "wot_unit": 85, "range": 12})
        self.assertTrue(set(o["tiers"]) <= {"major", "base", "site"})

    def test_auschwitz_is_a_memorial_and_not_a_wonder(self):
        o = self.o
        self.assertEqual(o["ausch"], {"memorial": True, "glyph": "memorial", "category": "memorial"})
        self.assertEqual(o["memorialGlyphs"], 1)
        self.assertEqual(o["counts"], {"wonders": 60, "memorials": 1, "markers": 52})
        self.assertEqual(o["glyphs"], ["landmark", "memorial", "natural", "university"])

    def test_memorial_tooltip_has_no_visitor_count(self):
        t = self.o["tip"]
        self.assertNotRegex(t["pl"], r"(?i)odwiedz")
        self.assertNotRegex(t["en"], r"(?i)visit")
        self.assertIn("Miejsce pamięci", t["pl"])
        self.assertIn("Memorial site", t["en"])
        self.assertIn("km²", t["park"])

    def test_every_resource_gets_one_of_three_classes(self):
        o = self.o
        self.assertTrue(o["allTyped"])
        self.assertEqual(o["classSet"], ["bonus", "luxury", "strategic"])
        self.assertEqual(o["styles"], ["bonus", "luxury", "strategic"])
        self.assertEqual(o["fieldWins"], "luxury")

    def test_no_american_words_in_literals(self):
        for rel in FILES:
            p = ROOT / rel
            self.assertTrue(p.exists(), rel)
            for lit in literals(p.read_text(encoding="utf-8")):
                self.assertIsNone(BANNED.search(lit), f"{rel}: {lit[:80]}")
                if rel.startswith("web/js/ext/layers") or "layers-" in rel:
                    self.assertNotIn("$", lit, f"{rel}: {lit[:80]}")


if __name__ == "__main__":
    unittest.main()
