import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { t, plural, setLang, lang, registerDict } from "./web/js/i18n.js";
import PL from "./web/js/i18n/pl.js";
import EN from "./web/js/i18n/en.js";
const out = { dpl: PL, den: EN };
setLang("pl");
out.lang = lang();
out.sub = t("topbar.turn", { year: 2025 });
out.plural = [1, 2, 5, 12, 14, 22, 25, 112].map((n) => plural(n, ["miasto", "miasta", "miast"]));
out.missing = t("no.such.key");
registerDict("pl", { "extra.k": "dodatkowy {x}", "inl.k": "{n} {n|powiat|powiaty|powiatów}, {c} {k|pole|pola|pól}" });
out.inline = [1, 2, 5, 22].map((n) => t("inl.k", { n, c: "x", k: n }));
registerDict("en", { "inl.k": "{n} {n|powiat|powiats}" });
out.extra = t("extra.k", { x: 1 });
setLang("en");
out.en = t("topbar.turn", { year: 2025 });
out.inlineEn = [1, 2].map((n) => t("inl.k", { n }));
out.enPlural = [1, 2, 5].map((n) => plural(n, ["city", "cities", "cities"]));
console.log(JSON.stringify(out));
"""

BANNED = re.compile(r"Civilization|\bCiv\b|Civilopedia|Firaxis|Sid Meier|\$")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebI18nTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT,
                           capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)

    def test_dictionaries_match_and_are_filled(self):
        pl, en = self.o["dpl"], self.o["den"]
        self.assertEqual(set(pl) - set(en), set())
        self.assertEqual(set(en) - set(pl), set())
        for d in (pl, en):
            for k, v in d.items():
                self.assertTrue(isinstance(v, str) and v.strip(), k)

    def test_required_keys(self):
        for k in ("topbar.turn", "topbar.noData", "topbar.openReport", "search.kind.voivodeship",
                  "search.kind.city", "search.kind.town", "lang.switch", "search.placeholder"):
            self.assertIn(k, self.o["dpl"])

    def test_substitution_and_plural(self):
        self.assertEqual(self.o["sub"], "Tura 2025")
        self.assertEqual(self.o["en"], "Turn 2025")
        self.assertEqual(self.o["plural"], ["miasto", "miasta", "miast", "miast", "miast", "miasta", "miast", "miast"])
        self.assertEqual(self.o["enPlural"], ["city", "cities", "cities"])
        self.assertEqual(self.o["extra"], "dodatkowy 1")

    def test_inline_plural_in_dictionary_text(self):
        self.assertEqual(self.o["inline"], ["1 powiat, x pole", "2 powiaty, x pola", "5 powiatów, x pól", "22 powiaty, x pola"])
        self.assertEqual(self.o["inlineEn"], ["1 powiat", "2 powiats"])

    def test_polish_counts_do_not_hide_a_noun_without_plural(self):
        invariant = {"km", "km²", "m²", "mln", "na", "z", "szt", "więcej", "osób", "pracujących", "odwiedzających",
                     "odwiedzin", "mieszkańców", "miast", "województw", "korytarzy"}
        bad = []
        for f in sorted((ROOT / "web/js/i18n").glob("*pl.js")):
            for no, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                for m in re.finditer(r"\{[nk]\} ([^\s{.,;:)\"]+)", line):
                    if m.group(1) not in invariant:
                        bad.append(f"{f.name}:{no}: {m.group(0)}")
        self.assertEqual(bad, [])

    def test_missing_key_returns_key(self):
        self.assertEqual(self.o["missing"], "no.such.key")

    def test_index_html_keys_exist(self):
        html = (ROOT / "web/index.html").read_text()
        keys = set(re.findall(r'data-i18n="([^"]+)"', html))
        for spec in re.findall(r'data-i18n-attr="([^"]+)"', html):
            keys |= {p.split(":")[1] for p in spec.split(";") if p}
        self.assertTrue(keys)
        for k in keys:
            self.assertIn(k, self.o["dpl"], k)
            self.assertIn(k, self.o["den"], k)

    DYNAMIC_PREFIXES = ("level.", "lens.level.", "tip.port.")

    def test_no_unused_keys(self):
        src = (ROOT / "web/index.html").read_text()
        for path in (ROOT / "web").rglob("*.js"):
            if path.parent.name == "i18n":
                continue
            src += path.read_text()
        unused = [k for k in self.o["dpl"]
                  if not k.startswith(self.DYNAMIC_PREFIXES) and not re.search(r"(?<![\w.])" + re.escape(k) + r"(?![\w])", src)]
        self.assertEqual(unused, [])

    def test_no_banned_words(self):
        for name in ("dpl", "den"):
            for k, v in self.o[name].items():
                if k == "legal.footer":
                    continue
                self.assertIsNone(BANNED.search(v), f"{name}:{k}")


DICT_SCRIPT = """
import { readdirSync } from "node:fs";
const out = { pl: {}, en: {} };
for (const f of readdirSync("./web/js/i18n")) {
  const m = f.match(/^(.*?)-?(pl|en)\\.js$/);
  if (!m) continue;
  const mod = await import("./web/js/i18n/" + f);
  if (mod.default && typeof mod.default === "object") Object.assign(out[m[2]], mod.default);
}
console.log(JSON.stringify(out));
"""

T_CALL = re.compile(r'\b(?:t|tOr)\("([a-z0-9_.]+)"')
BANNED_LITERAL = re.compile(r"\b[Cc]ount(?:y|ies)\b|\bCBSA\b|\bACS\b|\bCensus\b|\bU\.S\.|\$")
DATA_FILE_NAMES = {"counties"}

C2_FILES = [
    "web/js/main.js", "web/js/ui/tooltip.js", "web/js/ui/cityPanel.js", "web/js/ui/statePanel.js", "web/js/ui/infoPanel.js",
    "web/js/ui/lenses.js", "web/js/ui/yieldReport.js", "web/js/ui/topbar.js", "web/js/ui/icon.js", "web/js/ui/tx.js",
    "web/js/app/share.js", "web/js/app/help.js", "web/js/app/api.js", "web/js/app/urlstate.js",
    "web/js/render/snapshot.js", "web/js/render/overlays.js", "web/js/ext/index.js",
]


def string_literals(src):
    out, i, n = [], 0, len(src)
    stack = []
    depth = 0
    prev = ""
    while i < n:
        c = src[i]
        two = src[i:i + 2]
        if two == "//":
            i = src.find("\n", i)
            i = n if i < 0 else i
        elif two == "/*":
            i = src.find("*/", i + 2)
            i = n if i < 0 else i + 2
        elif c in "'\"":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            out.append(src[i + 1:j])
            i, prev = j + 1, c
        elif c == "`" or (c == "}" and stack and stack[-1] == depth):
            if c == "}":
                stack.pop()
                depth -= 1
            j, buf = i + 1, []
            while j < n and src[j] != "`":
                if src[j] == "\\":
                    buf.append(src[j:j + 2])
                    j += 2
                elif src[j:j + 2] == "${":
                    break
                else:
                    buf.append(src[j])
                    j += 1
            out.append("".join(buf))
            if src[j:j + 2] == "${":
                depth += 1
                stack.append(depth)
                i = j + 2
            else:
                i = j + 1
            prev = "`"
        elif c == "/" and prev in "(,=:[!&|?{};" + "":
            j, cls = i + 1, False
            while j < n and (src[j] != "/" or cls):
                if src[j] == "\\":
                    j += 1
                elif src[j] == "[":
                    cls = True
                elif src[j] == "]":
                    cls = False
                j += 1
            i, prev = j + 1, ")"
        else:
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            if not c.isspace():
                prev = c
            i += 1
    return out


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebTextCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", DICT_SCRIPT], cwd=ROOT,
                           capture_output=True, text=True, check=True)
        cls.dicts = json.loads(r.stdout)

    def test_every_used_key_exists_in_both_languages(self):
        used = {}
        for path in sorted((ROOT / "web/js").rglob("*.js")):
            if "/i18n/" in path.as_posix() or "/dev/" in path.as_posix():
                continue
            for k in T_CALL.findall(path.read_text()):
                used.setdefault(k, path.name)
        self.assertGreater(len(used), 50)
        for k, f in used.items():
            for lang in ("pl", "en"):
                self.assertIn(k, self.dicts[lang], f"{k} (used in {f}) missing in {lang}")

    def test_scanner_finds_literals_not_comments(self):
        lits = string_literals("""// county in a comment\nconst a = "x" + `y ${f("z")} w`; const r = /["']/g; /* U.S. */""")
        self.assertEqual(lits, ["x", "y ", "z", " w"])

    def test_no_american_wording_in_literals(self):
        for rel in C2_FILES + [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "web/js/ext/layers").glob("*.js"))]:
            path = ROOT / rel
            self.assertTrue(path.exists(), rel)
            for lit in string_literals(path.read_text()):
                if lit in DATA_FILE_NAMES:
                    continue
                self.assertIsNone(BANNED_LITERAL.search(lit), f"{rel}: {lit[:80]!r}")

    def test_no_american_wording_in_dictionaries(self):
        for lang, d in self.dicts.items():
            for k, v in d.items():
                if k == "app.description":
                    v = re.sub(r"\bcount(?:y|ies)\b", "", v)
                if k == "legal.countiesHref":
                    continue
                self.assertIsNone(BANNED_LITERAL.search(v), f"{lang}:{k}")

    def test_footer_text_is_exact_and_names_only_there(self):
        pl = self.dicts["pl"]["legal.footer"]
        en = self.dicts["en"]["legal.footer"]
        self.assertEqual(pl, "Niezależny, niekomercyjny atlas danych. Inspirowany turowymi grami strategicznymi 4X; cała grafika i kod są oryginalne. "
                             "Projekt nie jest powiązany z Take-Two Interactive, 2K ani Firaxis Games.")
        self.assertEqual(en, "Independent, non-commercial data atlas. Inspired by turn-based 4X strategy games; all art and code are original. "
                             "Not affiliated with or endorsed by Take-Two Interactive, 2K or Firaxis Games.")
        for lang, d in self.dicts.items():
            for k, v in d.items():
                if k != "legal.footer":
                    self.assertNotRegex(v, r"Take-Two|Firaxis|\b2K\b", f"{lang}:{k}")

    def test_city_panel_hides_empty_sections(self):
        r = subprocess.run(["node", "--input-type=module", "-e", PANEL_SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        o = json.loads(r.stdout)
        self.assertEqual(o["emptyStats"], "")
        self.assertIn("Bezrobocie", o["filled"])
        self.assertNotIn("czynsz", o["filled"].lower())
        self.assertIn("Polska", o["filled"])
        self.assertEqual(o["emptyIndustries"], "")


PANEL_SCRIPT = """
import { setLang } from "./web/js/i18n.js";
setLang("pl");
const { amenities, industries } = await import("./web/js/ui/infoPanel.js");
const n = { unemployment: 0.05, median_income: 8000, home_value: 12000 };
const empty = { unemployment: null, median_income: null, home_value: null, median_rent: null, rent_burden: null };
const filled = { unemployment: 0.03, median_income: 10007, home_value: 15449, median_rent: null, rent_burden: null };
console.log(JSON.stringify({
  emptyStats: amenities(empty, n),
  filled: amenities(filled, n),
  emptyIndustries: industries({ jobs: { A: null }, employed: null }, { nation: { jobs: {} }, industries: {} }),
}));
"""


if __name__ == "__main__":
    unittest.main()
