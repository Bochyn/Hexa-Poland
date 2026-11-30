import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { setLang } from "./web/js/i18n.js";
import * as finMod from "./web/js/ui/finance.js";
import PL from "./web/js/i18n/finance-pl.js";
import EN from "./web/js/i18n/finance-en.js";
import { readFileSync } from "node:fs";
const { financeViewHtml, financeScopeShort, financeMethodHtml, financeTeaserHtml, cleanCompanyName, logoSrc } = finMod;
const rd = (f) => JSON.parse(readFileSync(`web/data/${f}.json`, "utf8"));
const fin = rd("finance"), sources = rd("sources");
const out = {
  keysPl: Object.keys(PL),
  keysEn: Object.keys(EN),
  exports: Object.keys(finMod).sort(),
};
const inc = JSON.parse(JSON.stringify(fin));
inc.cit.progress.complete = false;
const view = {}, method = {}, scope = {};
for (const lang of ["pl", "en"]) {
  setLang(lang);
  view[lang] = {
    w: financeViewHtml("1465", inc, { sources }),
    m: financeViewHtml("0213", inc, { sources }),
    none: financeViewHtml("9999", inc, { sources }),
  };
  method[lang] = {
    w: financeMethodHtml("1465", inc, { sources }),
    m: financeMethodHtml("0213", inc, { sources }),
  };
  scope[lang] = {
    w: financeScopeShort("1465", inc),
    m: financeScopeShort("0213", inc),
  };
}
out.view = view;
out.method = method;
out.scope = scope;

setLang("en");
const fx = JSON.parse(JSON.stringify(fin));
fx.cit.progress.complete = true;
fx.cities["1465"].cit.companies = [
  { nip: "1111111111", name: "ALFA <S.A.>", tax_due: 2447016375, state: true },
  { nip: "2222222222", name: "Beta", tax_due: 100000000, state: false },
  { nip: "3333333333", name: "Gamma", tax_due: 5, state: false },
];
const logos = {
  notice: { text: "Logos are trademarks of their owners." },
  logos: {
    "1111111111": { file: "logos/1111111111.svg", page_url: "https://example.org/p" },
    "2222222222": { file: "https://evil.example/x.png", page_url: "https://example.org/q" },
    "3333333333": { file: "logos/../../etc/passwd", page_url: "javascript:alert(1)" },
  },
};
out.full = financeViewHtml("1465", fx, { sources, logos });
const withCredit = (extra) => financeViewHtml("1465", fx, { sources, logos: { ...logos, logos: { "1111111111": { ...logos.logos["1111111111"], ...extra } } } }).match(/title="([^"]*)"><img/)?.[1] ?? null;
out.logoTitles = [withCredit({ license: "CC BY-SA 4.0", author: "A. <b>Autor</b>" }), withCredit({ license: "Public domain", author: "B" }), withCredit({})];
out.fullMethod = financeMethodHtml("1465", fx, { sources });
out.fullNoLogos = financeViewHtml("1465", fx, {});
out.empty = financeViewHtml("0213", fx, { sources });
fx.cities["1465"].cit = { companies: [], complete: true };
out.zero = financeViewHtml("1465", fx, { sources });
out.safe = [
  "logos/1234567890.svg", "logos/1234567890.png", "logos/12345.svg", "logos/1234567890.svg.exe",
  "//x/logos/1234567890.svg", "https://a/b.png", "logos/1234567890.gif", null,
].map(logoSrc);
out.clean = [
  "'BANK POLSKA KASA OPIEKI' SPÓŁKA AKCYJNA",
  "ERSTE BANK POLSKA SPÓŁKA AKCYJNA",
  "MBANK SPÓŁKA AKCYJNA",
  "ING BANK ŚLĄSKI SPÓŁKA AKCYJNA",
  "LIDL SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ SPÓŁKA KOMANDYTOWA",
  "JTI POLSKA SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ",
  "GALERIA JANA PAWŁA II SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ",
  "'PILKINGTON AUTOMOTIVE POLAND' SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ.",
  "Beta",
].map((n) => cleanCompanyName(n));

const allNames = [];
const allTeasers = [];
setLang("pl");
for (const [cid, c] of Object.entries(fin.cities || {})) {
  const cos = c?.cit?.companies || [];
  for (const co of cos) {
    allNames.push([co.name, cleanCompanyName(co.name)]);
  }
  if (cos.length) {
    allTeasers.push([cid, cos[0].name, cleanCompanyName(cos[0].name, { stripForm: true }), financeTeaserHtml(cid, fin)]);
  }
}
out.allNames = allNames;
out.allTeasers = allTeasers;

const zeroCid = Object.entries(fin.cities || {}).find(([, c]) => c?.cit && Array.isArray(c.cit.companies) && c.cit.companies.length === 0)?.[0] || null;
out.zeroCid = zeroCid;
setLang("pl");
out.realViewW = financeViewHtml("1465", fin, { sources, logos });
out.realZeroPl = zeroCid ? financeViewHtml(zeroCid, fin, { sources }) : "";
out.teaserWPl = financeTeaserHtml("1465", fin);
out.teaserLwPl = financeTeaserHtml("0212", fin);
setLang("en");
out.teaserWEn = financeTeaserHtml("1465", fin);
out.teaserLwEn = financeTeaserHtml("0212", fin);
console.log(JSON.stringify(out));
"""


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


@unittest.skipUnless(shutil.which("node"), "node not installed")
class FinanceSection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        cls.o = json.loads(r.stdout)
        cls.fin = json.loads((ROOT / "web/data/finance.json").read_text("utf-8"))

    def test_dictionaries_have_the_same_keys(self):
        self.assertEqual(sorted(self.o["keysPl"]), sorted(self.o["keysEn"]))
        self.assertTrue(all(k.startswith("fin.") for k in self.o["keysPl"]))

    def test_dead_exports_are_removed(self):
        for dead in ("financeHtml", "financeSection", "mountFinance"):
            self.assertNotIn(dead, self.o["exports"])

    def test_no_regex_lookbehind_in_web_js(self):
        hits = []
        for path in sorted((ROOT / "web/js").rglob("*.js")):
            src = path.read_text(encoding="utf-8")
            for no, line in enumerate(src.splitlines(), 1):
                if "(?<=" in line or "(?<!" in line:
                    hits.append(f"{path.relative_to(ROOT)}:{no}")
        self.assertEqual(hits, [])

    def test_warsaw_polish(self):
        h = self.o["view"]["pl"]["w"]
        tx = text(h)
        for s in ("Dochody", "Wydatki", "Zadłużenie", "inwestycje: 10,8%", "mld zł",
                  "14 986 zł/os.", "#4 z 380", "#62 z 380", "#362 z 380",
                  "Miejsca wyżej według wartości na mieszkańca (1 = najwyższa z 380).",
                  "Miejsce inwestycji według udziału w wydatkach (1 = najwyższy z 380).",
                  "Największe obszary wydatków"):
            self.assertIn(s, tx)
        self.assertIn("Oświata i wychowanie", tx)
        self.assertIn("32,3%", tx)
        self.assertIn("Źródło:", text(self.o["method"]["pl"]["w"]))

    def test_milicz_english_and_starostwo(self):
        h = self.o["view"]["en"]["m"]
        tx = text(h)
        for s in ("Income", "Spending", "Debt", "PLN 11,248", "#221 of 380",
                  "Ranks above by amount per resident (1 = highest of 380).",
                  "Investment rank by share of spending (1 = highest of 380).",
                  "Education", "PLN 394m",
                  "Starostwo (powiat alone): income PLN 117m, spending PLN 118m, debt PLN 20m"):
            self.assertIn(s, tx)
        self.assertNotIn("Beta", tx)

    def test_starostwo_only_for_land_powiats(self):
        self.assertNotIn("Sam powiat (starostwo)", text(self.o["view"]["pl"]["w"]))
        self.assertIn("Sam powiat (starostwo)", text(self.o["view"]["pl"]["m"]))
        self.assertNotIn("powiat + gminy", self.o["scope"]["pl"]["w"])
        self.assertIn("powiat + gminy", self.o["scope"]["pl"]["m"])
        self.assertEqual(self.o["view"]["pl"]["none"], "")

    def test_no_company_section_while_incomplete(self):
        for lang in ("pl", "en"):
            for k in ("w", "m"):
                h = self.o["view"][lang][k]
                self.assertNotIn("cv-cit-list", h)
                self.assertNotIn("cv-cit-cap", h)
                self.assertNotIn(self.fin["cit"]["caption"], h)
                self.assertNotIn("ERSTE BANK", h)
        self.assertNotIn(self.fin["rules"][-1]["text"][:40], self.o["method"]["en"]["w"])

    def test_company_section_when_complete(self):
        h = self.o["full"]
        self.assertIn("cv-cit-cap", h)
        self.assertIn(self.fin["cit"]["caption"], text(h))
        self.assertLess(h.index("cv-cit-cap"), h.index("cv-cit-list"))
        self.assertIn("ALFA &lt;S.A.&gt;", h)
        self.assertNotIn("<S.A.>", h)
        self.assertEqual(h.count('class="fin-state"'), 1)
        self.assertIn(self.fin["cit"]["state_label"], h)
        self.assertIn("PLN 2.4bn", h)
        self.assertIn(self.fin["rules"][-1]["text"][:40], self.o["fullMethod"])
        self.assertIn(self.fin["cit"]["zero"], text(self.o["zero"]))
        self.assertIn(self.fin["cit"]["empty"], text(self.o["empty"]))
        if self.o["zeroCid"]:
            self.assertIn(self.fin["cit"]["zero_pl"], text(self.o["realZeroPl"]))

    def test_logo_only_for_a_safe_own_path(self):
        h = self.o["full"]
        self.assertEqual(h.count("<img"), 1)
        self.assertIn('src="data/logos/1111111111.svg"', h)
        self.assertIn('href="https://example.org/p" target="_blank" rel="noopener"', h)
        self.assertNotIn("evil.example", h)
        self.assertNotIn("passwd", h)
        self.assertNotIn("javascript:", h)
        self.assertIn("Logos are trademarks", h)
        self.assertNotIn("<img", self.o["fullNoLogos"])
        credit, public, bare = self.o["logoTitles"]
        self.assertIn("Wikimedia Commons, A. &lt;b&gt;Autor&lt;/b&gt;, CC BY-SA 4.0", credit)
        self.assertRegex(credit, r"plik zmieniony|file changed")
        self.assertEqual(public, bare)
        self.assertNotIn("Commons", bare)
        self.assertNotIn("Logos are trademarks", self.o["fullNoLogos"])
        self.assertEqual(self.o["safe"], ["data/logos/1234567890.svg", "data/logos/1234567890.png"] + [""] * 6)

    def test_every_real_logo_file_is_accepted(self):
        path = ROOT / "web/data/logos.json"
        if not path.exists():
            self.skipTest("web/data/logos.json is not built yet")
        logos = json.loads(path.read_text("utf-8"))["logos"]
        for nip, row in logos.items():
            self.assertRegex(row["file"], r"^logos/[0-9]{10}\.(svg|png)$", nip)

    def test_logo_has_a_fixed_frame(self):
        rule = re.search(r"\.fin-logo\s*\{([^}]*)\}", (ROOT / "web/css/finance.css").read_text("utf-8")).group(1)
        self.assertRegex(rule, r"(^|;)\s*width:\s*56px")
        self.assertRegex(rule, r"(^|;)\s*height:\s*28px")
        self.assertIn("object-fit: contain", rule)
        self.assertNotIn("background", rule)

    def test_source_links_go_to_the_publisher(self):
        h = self.o["method"]["en"]["w"]
        src = {s["id"]: s for s in json.loads((ROOT / "web/data/sources.json").read_text("utf-8"))}
        jst = src["pl_mf_jst"]["homepage"]
        self.assertIn(f'href="{jst}" target="_blank" rel="noopener"', h)
        self.assertNotIn("<a ", re.sub(r'<a [^>]*rel="noopener"[^>]*>', "", h).replace("</a>", ""))

    def test_clean_company_name_preserves_casing_and_shortens_legal_forms(self):
        self.assertEqual(self.o["clean"], [
            "'BANK POLSKA KASA OPIEKI' S.A.",
            "ERSTE BANK POLSKA S.A.",
            "MBANK S.A.",
            "ING BANK ŚLĄSKI S.A.",
            "LIDL sp. z o.o. sp.k.",
            "JTI POLSKA sp. z o.o.",
            "GALERIA JANA PAWŁA II sp. z o.o.",
            "'PILKINGTON AUTOMOTIVE POLAND' sp. z o.o.",
            "Beta",
        ])

    def test_clean_company_name_on_every_real_company_in_finance_json(self):
        self.assertGreater(len(self.o["allNames"]), 500)
        leftovers = []
        double_dots = []
        saw_jti = False
        for raw, cleaned in self.o["allNames"]:
            if re.search(r"ograniczon[ąa]\s+odpowiedzialno[śs]ci[ąa]", cleaned, re.IGNORECASE):
                leftovers.append((raw, cleaned))
            if ".." in cleaned:
                double_dots.append((raw, cleaned))
            if "JTI POLSKA" in raw:
                saw_jti = True
                self.assertTrue(cleaned.startswith("JTI POLSKA"), (raw, cleaned))
        self.assertEqual(leftovers, [])
        self.assertEqual(double_dots, [])
        self.assertTrue(saw_jti)

    def test_no_teaser_in_finance_json_keeps_a_legal_form(self):
        self.assertGreater(len(self.o["allTeasers"]), 300)
        form = re.compile(
            r"(?:^|[^\w])(?:sp\.?\s*z\s*o\.?\s*o\.?|sp[óo]łk[aą]\s+(?:z\s+ograniczon|akcyjn|komandytow|jawn)"
            r"|prosta\s+sp[óo]łk[aą]\s+akcyjn|s\.?\s*k\.?\s*a\.?|p\.?\s*s\.?\s*a\.?|s\.?\s*a\.?|sp\.?\s*[kj]\.?)(?!\w)",
            re.IGNORECASE,
        )
        bad = []
        by_cid = {}
        for cid, raw, stripped, teaser_html in self.o["allTeasers"]:
            by_cid[cid] = stripped
            if form.search(stripped) or ".." in stripped or form.search(text(teaser_html)):
                bad.append((cid, raw, stripped))
        self.assertEqual(bad, [])
        self.assertEqual(by_cid["2609"], "'PILKINGTON AUTOMOTIVE POLAND'")
        self.assertEqual(by_cid["0609"], "STANCHEM PRZEDSIĘBIORSTWO CHEMICZNE")
        self.assertEqual(by_cid["0223"], "'AB'")
        self.assertEqual(by_cid["1212"], '"VELVET CARE"')
        self.assertEqual(by_cid["1602"], '"GALMET"')
        self.assertEqual(by_cid["2013"], "KOMPANIA DYSTRYBUCYJNA TEDI")

    def test_finance_view_uses_true_scale_bars_and_teaser(self):
        v = self.o["realViewW"]
        self.assertIn("cv-fin-trio", v)
        self.assertIn('style="width:32.3%"', v)
        self.assertNotIn('style="width:100.0%"', v)
        self.assertIn("ERSTE BANK POLSKA S.A.", v)
        self.assertIn("ERSTE BANK POLSKA SPÓŁKA AKCYJNA", v)
        self.assertIn("Największy CIT: ERSTE BANK POLSKA", text(self.o["teaserWPl"]))
        self.assertIn("Top CIT: ERSTE BANK POLSKA", text(self.o["teaserWEn"]))
        self.assertIn("12 121 zł/os.", text(self.o["teaserLwPl"]))
        self.assertIn("z 380", text(self.o["teaserLwPl"]))
        self.assertIn("of 380", text(self.o["teaserLwEn"]))


LOADER = """
import { mountFinanceTeaser } from "./web/js/ui/finance.js";
import { readFileSync } from "node:fs";
const fin = JSON.parse(readFileSync("web/data/finance.json", "utf8"));
const fetchCalls = [];
globalThis.fetch = async (url) => {
  fetchCalls.push(url);
  if (fetchCalls.length === 1) return { ok: false, json: async () => null };
  if (fetchCalls.length === 2) throw new Error("offline");
  return { ok: true, json: async () => fin };
};
const mkPanel = () => {
  const sec = { hidden: false };
  const slot = { dataset: { finTeaser: "1465" }, isConnected: true, innerHTML: "", closest: () => sec };
  return { slot, sec, querySelector: (sel) => (sel === "[data-fin-teaser]" ? slot : null) };
};
let sharedCalls = 0;
const pShared = mkPanel();
await mountFinanceTeaser(pShared, async (name) => { sharedCalls++; return name === "finance" ? fin : null; });
const res = [];
for (let i = 0; i < 3; i++) {
  const p = mkPanel();
  await mountFinanceTeaser(p);
  res.push({ filled: p.slot.innerHTML.length > 0, hidden: p.sec.hidden });
}
console.log(JSON.stringify({
  sharedFilled: pShared.slot.innerHTML.length > 0,
  sharedHidden: pShared.sec.hidden,
  sharedCalls,
  res,
  fetchCalls: fetchCalls.length,
}));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class FinanceLoader(unittest.TestCase):
    def test_shared_loader_avoids_duplicate_fetch_and_fallback_retries(self):
        r = subprocess.run(["node", "--input-type=module", "-e", LOADER], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        self.assertTrue(o["sharedFilled"])
        self.assertFalse(o["sharedHidden"])
        self.assertEqual(o["sharedCalls"], 1)
        self.assertEqual([x["filled"] for x in o["res"]], [False, False, True])
        self.assertEqual(o["fetchCalls"], 3)
        self.assertTrue(o["res"][0]["hidden"])
        self.assertFalse(o["res"][2]["hidden"])


if __name__ == "__main__":
    unittest.main()
