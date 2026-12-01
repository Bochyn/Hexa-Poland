import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "web" / "data"

SCRIPT = """
import { readFileSync } from "node:fs";
import { buildContext, countyPage, voivodeships } from "./web/dev/cards/county.mjs";
import { NAMES, PATTERNS, CHROME, locative } from "./web/dev/cards/texts.mjs";
import { countySlugs } from "./web/js/slug.js";
const j = (f) => JSON.parse(readFileSync(`web/data/${f}.json`, "utf8"));
const cities = j("cities"), nation = j("nation"), world = j("world");
const slugs = countySlugs(cities, world.states);
const ctx = buildContext({ cities, nation, world, finance: j("finance"), logos: null, sources: j("sources"), slugs });
const ids = cities.filter((c) => c.tier === "city").map((c) => c.id);
const out = { pages: { pl: {}, en: {} }, names: Object.keys(NAMES).map((k) => [k, !!NAMES[k].pl, !!NAMES[k].en]), chrome: [Object.keys(CHROME.pl), Object.keys(CHROME.en)] };
for (const l of ["pl", "en"]) for (const id of ids) out.pages[l][id] = countyPage(id, ctx, l);
out.voiv = voivodeships(ctx, "pl");
out.loc = world.states.map((s) => [s.name, locative(s.name)]);
out.patterns = Object.fromEntries(["title", "description"].map((k) => [k, Object.fromEntries(["pl", "en"].map((l) => [l, PATTERNS[k][l].length]))]));
const fin = j("finance");
out.slugs = Object.fromEntries(slugs);
const withProgress = (complete) => buildContext({ cities, nation, world, finance: { ...fin, cit: { ...fin.cit, progress: { ...fin.cit.progress, complete } } }, logos: null, sources: j("sources"), slugs });
out.citDone = Object.fromEntries(ids.map((id) => [id, countyPage(id, withProgress(true), "pl").cit]));
out.citDoneEn = countyPage("1465", withProgress(true), "en").cit;
out.sz = cities.find((c) => c.powiat_name === "powiat szamotulski").id;
const sample = out.pages.pl["2261"];
out.alt = ["title", "description"].map((k) => [0, 1, 2].map((i) => PATTERNS[k].pl[i](sample)));
out.altEn = ["title", "description"].map((k) => [0, 1, 2].map((i) => PATTERNS[k].en[i](out.pages.en["2261"])));
out.unknown = countyPage("nope", ctx, "pl");
console.log(JSON.stringify(out));
"""

OFFS = [[(1, 0), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1)], [(1, 0), (1, 1), (0, 1), (-1, 0), (0, -1), (1, -1)]]


def nbr(cols, rows, i, d):
    c, r = i % cols, i // cols
    dc, dr = OFFS[r & 1][d]
    nc, nr = c + dc, r + dr
    return -1 if nc < 0 or nr < 0 or nc >= cols or nr >= rows else nr * cols + nc


def fmt_int(n):
    return f"{n:,}".replace(",", " ")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebCountyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)
        def load(name):
            with open(DATA / f"{name}.json", encoding="utf-8") as f:
                return json.load(f)

        cls.cities = {c["id"]: c for c in load("cities") if c["tier"] == "city"}
        cls.nation = load("nation")
        cls.finance = load("finance")
        cls.world = load("world")

    def test_380_pages_per_language(self):
        for lang in ("pl", "en"):
            self.assertEqual(len(self.o["pages"][lang]), 380)
            for id_, p in self.o["pages"][lang].items():
                self.assertEqual(p["id"], id_)
                self.assertEqual(p["lang"], lang)
                self.assertEqual(p["slug"], self.o["slugs"][id_])
                self.assertEqual(p["mapHash"], "#city=" + id_)
        self.assertIsNone(self.o["unknown"])

    def test_no_broken_text(self):
        for lang in ("pl", "en"):
            for id_, p in self.o["pages"][lang].items():
                s = json.dumps(p, ensure_ascii=False)
                texts = []

                def walk(v):
                    if isinstance(v, str):
                        texts.append(v)
                    elif isinstance(v, list):
                        for x in v:
                            walk(x)
                    elif isinstance(v, dict):
                        for x in v.values():
                            walk(x)

                walk(p)
                for t in texts:
                    for bad in ("undefined", "null", "NaN", "[object"):
                        self.assertNotIn(bad, t, f"{lang} {id_}: {t[:80]}")
                self.assertNotIn("undefined", s)
                self.assertNotIn("NaN", s)

    def test_population_and_finance_match_the_data(self):
        for id_ in ("1465", "2261", "0201", "2009", "1801"):
            if id_ not in self.cities:
                continue
            c = self.cities[id_]
            p = self.o["pages"]["pl"][id_]
            e = self.o["pages"]["en"][id_]
            pop = p["facts"][0]
            self.assertEqual(pop["id"], "population")
            self.assertEqual(pop["text"], fmt_int(c["population"]))
            self.assertEqual(pop["rank"], c["ranks"]["population"])
            self.assertEqual(pop["of"], 380)
            self.assertEqual(e["facts"][0]["text"], f"{c['population']:,}")
            fin = self.finance["cities"][id_]
            inc = fin["total"]["income"]
            row = next(r for r in p["finance"]["rows"] if r["id"] == "income")
            if inc >= 1e9:
                self.assertEqual(row["text"], f"{inc / 1e9:.2f}".replace(".", ",") + " mld zł")
                self.assertEqual(next(r for r in e["finance"]["rows"] if r["id"] == "income")["text"], f"PLN {inc / 1e9:.2f} bn")
            self.assertEqual(row["rank"], fin["total"]["rank"]["income"])
            self.assertEqual(row["perCapita"], fmt_int(fin["total"]["per_capita"]["income"]) + " zł")
            if not self.finance["cit"]["progress"]["complete"]:
                self.assertIsNone(p["cit"])
                self.assertIsNone(e["cit"])
            done = self.o["citDone"][id_]
            names = [x["name"] for x in (fin["cit"] or {"companies": []})["companies"]][:3]
            self.assertEqual([x["name"] for x in done["companies"]], names)
            if not names:
                self.assertTrue(done["empty"])
            self.assertTrue(done["rules"])
            self.assertIsNone(done["companies"][0]["logo"] if names else None)

    def test_kinds_and_names(self):
        p = self.o["pages"]["pl"]["2261"]
        self.assertEqual((p["name"], p["kind"], p["official"], p["voivodeship"], p["voivodeshipSlug"]), ("Gdańsk", "rights", None, "pomorskie", "pomorskie"))
        for id_, c in self.cities.items():
            q = self.o["pages"]["pl"][id_]
            if c["powiat_rights"]:
                self.assertEqual(q["name"], c["name"])
            else:
                base = c["powiat_name"][0].upper() + c["powiat_name"][1:]
                self.assertEqual(q["baseName"], base)
                self.assertIn(q["name"], (base, f"{base} ({q['voivodeship']})"))
                self.assertEqual(q["official"], c["powiat_name"])
        self.assertEqual(self.o["pages"]["pl"]["1465"]["name"], "Warszawa")

    def test_gdansk_neighbours_follow_the_hex_rule(self):
        w = self.world
        cols, rows = w["grid"]["cols"], w["grid"]["rows"]
        owner = {}
        for cell, ci in enumerate(w["county"]):
            if ci >= 0:
                owner[cell] = w["counties"][ci]["powiat"]
        mine = [cell for cell, p in owner.items() if p == "2261"] or [self.cities["2261"]["cell"]]
        expect = {owner[n] for cell in mine for d in range(6) if (n := nbr(cols, rows, cell, d)) >= 0 and n in owner} - {"2261"}
        got = {n["id"] for n in self.o["pages"]["pl"]["2261"]["neighbours"]}
        self.assertTrue(expect, "Gdańsk has hex neighbours")
        self.assertTrue(expect <= got)
        self.assertNotIn("2261", got)
        for lang in ("pl", "en"):
            for id_, p in self.o["pages"][lang].items():
                self.assertNotIn(id_, [n["id"] for n in p["neighbours"]])
                self.assertTrue(p["neighbours"] or id_ == "3263", id_)

    def test_every_indicator_has_a_name(self):
        have = {k: (a, b) for k, a, b in self.o["names"]}
        for ind in self.nation["indicators"]:
            self.assertEqual(have.get(ind["id"]), (True, True), ind["id"])

    def test_cit_rules_when_complete(self):
        rules = {r["id"]: r for r in self.finance["rules"]}
        want = [rules[k]["text_pl"] for k in ("cit_scope", "cit_groups", "cit_persons")]
        self.assertEqual(self.o["citDone"]["1465"]["rules"], want)
        self.assertEqual(self.o["citDoneEn"]["rules"], [rules[k]["text"] for k in ("cit_scope", "cit_groups", "cit_persons")])

    def test_ambiguous_names_are_told_apart(self):
        base_count = {}
        for c in self.cities.values():
            if not c["powiat_rights"]:
                base_count[c["powiat_name"]] = base_count.get(c["powiat_name"], 0) + 1
        dup = {n for n, k in base_count.items() if k > 1}
        self.assertGreaterEqual(len(dup), 5)
        for lang in ("pl", "en"):
            for id_, p in self.o["pages"][lang].items():
                c = self.cities[id_]
                if not c["powiat_rights"] and c["powiat_name"] in dup:
                    self.assertTrue(p["name"].endswith(f" ({p['voivodeship'].split(' ')[0].lower()})") or p["name"].endswith(")"), p["name"])
                    self.assertIn(p["baseName"] + " (", p["name"])
                else:
                    self.assertEqual(p["name"], p["baseName"])
            self.assertEqual(len({p["title"] for p in self.o["pages"][lang].values()}), 380, lang)
            self.assertEqual(len({p["name"] for p in self.o["pages"][lang].values()}), 380, lang)

    def test_zero_growth_is_no_top_place(self):
        p = self.o["pages"]["pl"][self.o["sz"]]
        s = json.dumps({k: v for k, v in p.items() if k not in ("neighbours",)}, ensure_ascii=False)
        self.assertNotIn("-0,0", s)
        self.assertNotIn("−0,0", s)
        self.assertNotIn("najszybszy wzrost", " ".join(p["lead"]))
        growth = next(f for f in p["facts"] if f["id"] == "growth")
        self.assertRegex(growth["text"], r"^[0-9\-−]")
        for lang in ("pl", "en"):
            for q in self.o["pages"][lang].values():
                for f in q["facts"]:
                    self.assertNotRegex(f["text"], r"[-−]0([.,]0+)?%?$", (q["id"], f["id"]))

    def test_lead_wording_and_own_counts(self):
        for q in self.o["pages"]["pl"].values():
            self.assertFalse(any(s.startswith("Najlepsze") for s in q["lead"]))
        self.assertTrue(any(s.startswith("Wysokie miejsca w rankingach 380 powiatów") for q in self.o["pages"]["pl"].values() for s in q["lead"]))
        self.assertTrue(any(s.startswith("Top rankings among 380 counties") for q in self.o["pages"]["en"].values() for s in q["lead"]))
        self.assertTrue(any(f["id"] == "forest_share" and f["of"] == 369 for q in self.o["pages"]["pl"].values() for f in q["facts"]))

    def test_voivodeship_in_english_and_finance_of(self):
        e = self.o["pages"]["en"]["2261"]
        self.assertEqual(e["voivodeship"], "Pomorskie Voivodeship")
        self.assertEqual(e["voivodeshipSlug"], "pomorskie")
        self.assertTrue(all(r["of"] == 380 for r in e["finance"]["rows"]))
        self.assertTrue(e["finance"]["ranksNote"].startswith("Ranks run 1 to 380"))
        self.assertEqual(self.o["voiv"][0]["slug"], "dolnoslaskie")

    def test_titles_and_descriptions(self):
        titles = [p["title"] for p in self.o["pages"]["pl"].values()]
        print("max PL title length:", max(map(len, titles)))
        self.assertLessEqual(max(map(len, titles)), 70)
        self.assertEqual(self.o["pages"]["pl"]["1465"]["title"], "Warszawa: ludność, płace, budżet i ranking | Hexa Poland")
        self.assertEqual(self.o["pages"]["en"]["2261"]["title"], "Gdańsk: population, wages, budget and rank | Hexa Poland")
        for lang in ("pl", "en"):
            for p in self.o["pages"][lang].values():
                self.assertLessEqual(len(p["title"]), 70)
                self.assertTrue(p["title"].endswith("| Hexa Poland"))
                self.assertTrue(100 <= len(p["description"]) <= 160, (p["id"], len(p["description"])))
        self.assertEqual(self.o["patterns"], {"title": {"pl": 3, "en": 3}, "description": {"pl": 3, "en": 3}})
        for group in self.o["alt"] + self.o["altEn"]:
            self.assertEqual(len(set(group)), 3)

    def test_lead(self):
        for lang in ("pl", "en"):
            for id_, p in self.o["pages"][lang].items():
                self.assertTrue(3 <= len(p["lead"]) <= 6, (lang, id_, p["lead"]))
                for s in p["lead"]:
                    self.assertTrue(s.endswith("."), (id_, s))
        self.assertIn("województwie mazowieckim", self.o["pages"]["pl"]["1465"]["lead"][0])

    def test_a_powiat_with_no_seat_of_its_own_names_its_largest_town(self):
        pl, en = self.o["pages"]["pl"], self.o["pages"]["en"]
        self.assertIn("jego największym miastem jest Skawina.", pl["1206"]["lead"][0])
        self.assertIn("największe miasto: Skawina", pl["1206"]["description"])
        self.assertIn("its largest town is Skawina.", en["1206"]["lead"][0])
        self.assertIn("largest town: Skawina", en["1206"]["description"])
        self.assertIn("jego największą gminą jest gmina wiejska Suwałki.", pl["2012"]["lead"][0])
        self.assertIn("największa gmina: Suwałki", pl["2012"]["description"])
        self.assertIn("its largest gmina is the rural gmina of Suwałki.", en["2012"]["lead"][0])
        self.assertIn("jego siedzibą jest Wieliczka.", pl["1219"]["lead"][0])
        self.assertIn("siedziba: Wieliczka", pl["1219"]["description"])
        ring = [i for i, c in self.cities.items() if not c["powiat_rights"] and c["name"] != c["seat_name"]]
        self.assertEqual(len(ring), 45)
        kinds = {"seat": 0, "largest": 0, "gmina": 0}
        for lang in ("pl", "en"):
            for i, p in self.o["pages"][lang].items():
                kinds[p["seatKind"]] += lang == "pl"
                self.assertEqual(p["seatKind"] != "seat", i in ring, (lang, i))
                if i in ring:
                    self.assertNotRegex(p["lead"][0] + p["description"], r"siedzib|[Ss]eat", (lang, i))
        self.assertEqual(kinds, {"seat": 335, "largest": 44, "gmina": 1})

    def test_voivodeship_locative(self):
        want = {
            "dolnośląskie": "dolnośląskim", "kujawsko-pomorskie": "kujawsko-pomorskim", "lubelskie": "lubelskim", "lubuskie": "lubuskim",
            "łódzkie": "łódzkim", "małopolskie": "małopolskim", "mazowieckie": "mazowieckim", "opolskie": "opolskim", "podkarpackie": "podkarpackim",
            "podlaskie": "podlaskim", "pomorskie": "pomorskim", "śląskie": "śląskim", "świętokrzyskie": "świętokrzyskim",
            "warmińsko-mazurskie": "warmińsko-mazurskim", "wielkopolskie": "wielkopolskim", "zachodniopomorskie": "zachodniopomorskim",
        }
        self.assertEqual(dict(self.o["loc"]), want)

    def test_index_and_chrome(self):
        v = self.o["voiv"]
        self.assertEqual(len(v), 16)
        self.assertEqual(sum(len(g["counties"]) for g in v), 380)
        self.assertEqual([g["name"] for g in v], sorted((g["name"] for g in v), key=lambda s: s.replace("ł", "l￿").replace("ś", "s￿").replace("ą", "a￿")))
        self.assertEqual(v[0]["name"], "dolnośląskie")
        self.assertEqual(self.o["chrome"][0], self.o["chrome"][1])
        for key in ("siteName", "tagline", "home", "privacy", "index", "indexTitle", "indexDescription", "indexLead", "openMap", "facts", "rank", "budget", "companies",
                    "neighbours", "sources", "voivodeship", "seat", "largest", "gmina", "cityRights", "otherLang", "author", "license", "cardAlt", "estimated", "year", "share", "perResident"):
            self.assertIn(key, self.o["chrome"][0])

    def test_estimates_carry_the_sign(self):
        p = self.o["pages"]["pl"]["2261"]
        gdp = next(f for f in p["facts"] if f["id"] == "gdp")
        self.assertTrue(gdp["estimated"])
        self.assertTrue(gdp["text"].startswith("≈"))


if __name__ == "__main__":
    unittest.main()
