import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { norm, rank } from "./web/js/app/search.js";
const mk = (name, pop, extra = {}) => ({ kind: "city", name, n: norm(name), full: norm(name), pop, ...extra });
const entries = [mk("Łódź", 670000), mk("Bielsko-Biała", 170000), mk("Zgierz", 55000), mk("Lublin", 330000),
  mk("Zielona Góra", 140000), { kind: "state", name: "łódzkie", n: norm("łódzkie"), full: "ld", abbr: "ld", pop: 2400000 }];
const names = (q) => rank(entries, q).map((e) => e.name);
console.log(JSON.stringify({
  norm: [norm("Łódź"), norm("ŻÓŁĆ gęślą jaźń"), norm("Bielsko-Biała"), norm("  Zgierz ")],
  lodz: names("lodz"), bb: names("bielsko biala"), zg: names("zgierz"), zg2: names("zg"), none: names("xyz"),
  gora: names("gora"),
}));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT,
                           capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)

    def test_norm_folds_polish_letters(self):
        self.assertEqual(self.o["norm"], ["lodz", "zolc gesla jazn", "bielsko biala", "zgierz"])

    def test_ranking(self):
        o = self.o
        self.assertEqual(o["lodz"][0], "Łódź")
        self.assertIn("łódzkie", o["lodz"])
        self.assertEqual(o["bb"], ["Bielsko-Biała"])
        self.assertEqual(o["zg"], ["Zgierz"])
        self.assertEqual(o["zg2"][0], "Zgierz")
        self.assertEqual(o["none"], [])
        self.assertEqual(o["gora"], ["Zielona Góra"])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SearchKindTests(unittest.TestCase):
    SCRIPT = """
import { readFileSync } from "node:fs";
import { setLang } from "./web/js/i18n.js";
import "./web/js/main-dicts.js";
import { cityEntry, rank } from "./web/js/app/search.js";
const cities = JSON.parse(readFileSync("web/data/cities.json", "utf8"));
const by = (name) => cities.find((c) => c.name === name);
const row = (name) => { const e = cityEntry(by(name)); return [e.label, e.sub, e.pop]; };
const entries = cities.map(cityEntry);
const out = {};
setLang("pl");
out.pl = ["Wieliczka", "Kraków", "Powiat krakowski", "Rumia"].map(row);
out.found = rank(cities.map(cityEntry), "powiat wielicki").map((e) => e.label);
setLang("en");
out.en = ["Wieliczka", "Kraków", "Powiat krakowski", "Rumia"].map(row);
console.log(JSON.stringify(out));
"""

    def test_rows_name_the_powiat_and_the_voivodeship(self):
        script = self.SCRIPT.replace('import "./web/js/main-dicts.js";\n', "")
        r = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        cities = {c["name"]: c for c in json.loads((ROOT / "web/data/cities.json").read_text(encoding="utf-8"))}
        self.assertEqual(o["pl"], [
            ["Wieliczka", "powiat wielicki, woj. małopolskie", cities["Wieliczka"]["seat_population"]],
            ["Kraków", "miasto, woj. małopolskie", cities["Kraków"]["population"]],
            ["Powiat krakowski", "powiat, woj. małopolskie", cities["Powiat krakowski"]["population"]],
            ["Rumia", "miasto, woj. pomorskie", cities["Rumia"]["population"]],
        ])
        self.assertEqual([r[1] for r in o["en"]], ["powiat wielicki, Małopolskie voivodeship", "city, Małopolskie voivodeship",
                                                   "powiat, Małopolskie voivodeship", "town, Pomorskie voivodeship"])
        self.assertEqual(o["found"][0], "Wieliczka")
        self.assertLess(cities["Wieliczka"]["seat_population"], cities["Wieliczka"]["population"])

    def test_powiat_entries_are_named_after_the_powiat(self):
        cities = json.loads((ROOT / "web/data/cities.json").read_text(encoding="utf-8"))
        named = [c for c in cities if c.get("powiat_name") and c["name"].lower() == c["powiat_name"].lower()]
        self.assertTrue(named and all(c["name"].startswith("Powiat ") for c in named))
        self.assertFalse(any(c["name"].startswith("Powiat ") for c in cities if c not in named))


if __name__ == "__main__":
    unittest.main()
