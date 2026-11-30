import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "web" / "data"
ORIGINAL_SCORE_COMMIT = "efd8916"

SCRIPT = """
import { readFileSync } from "node:fs";
import { captions, SHOTS, siteAddress } from "./web/dev/trailer/captions.js";
import { SITE_URL } from "./web/js/config.js";
import * as score from "./web/dev/trailer/score.js";
const names = ["nation", "cities", "lenses", "infrastructure", "military", "wonders", "trade", "sources", "world", "citizens", "districts"];
const data = Object.fromEntries(names.map((n) => [n, JSON.parse(readFileSync(`web/data/${n}.json`, "utf8"))]));
const out = { pl: captions(data, "pl"), en: captions(data, "en"), shots: SHOTS };
const pl = await import("./web/dev/trailer/placement.js");
const spots = [{ id: "bottom", x: 0, y: 700, w: 1000, h: 300 }, { id: "top", x: 0, y: 0, w: 1000, h: 300 }, { id: "right", x: 1000, y: 700, w: 900, h: 300 }];
const banner = { x: 100, y: 800, w: 300, h: 80 };
const route = pl.pathRects([0, 750, 600, 950], 40, 30);
out.place = {
  empty: pl.pickSpot(spots, [[]]).spot.id,
  banner: pl.pickSpot(spots, [[banner]]).spot.id,
  route: pl.pickSpot(spots, [route]).spot.id,
  allCovered: pl.pickSpot(spots, [[banner], [{ x: 0, y: 0, w: 1000, h: 60 }]]).spot.id,
  cover: pl.pickSpot(spots, [[banner]]).cover,
  overlap: [pl.overlap(spots[0], banner), pl.overlap(spots[2], banner)],
  pathCount: route.length,
  plate: pl.pickSpot(spots, [[{ x: 100, y: 800, w: 120, h: 40 }]]).spot.id,
  plateBare: pl.pickSpot(spots, [[]]).spot.id,
  plates: pl.plateRects([{ x: 10, y: 20, w: 60, h: 16, fill: "rgba(34, 24, 12, 0.92)" }, { x: 0, y: 0, w: 5, h: 5, fill: "#fff" }], 2, 4),
};
out.address = {
  plain: siteAddress("example.org/hexa-poland"), https: siteAddress("https://example.org/hexa-poland"),
  slash: siteAddress("HTTP://example.org/hexa-poland/ "), empty: siteAddress(""), config: siteAddress(SITE_URL),
};
out.score = { key: score.KEY, bpm: score.BPM, motif: score.MOTIF, progression: score.PROGRESSION };
console.log(JSON.stringify(out));
"""

ORIG_MOTIF = re.compile(r"export const MOTIF = \[([^\]]+)\]")


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebTrailerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.o = json.loads(r.stdout)

    def text(self, lang, shot):
        c = self.o[lang]["shots"][shot]
        return " | ".join(str(c.get(k) or "") for k in ("kicker", "title", "sub", "source"))

    def test_eight_shots_sum_to_32_seconds_in_both_languages(self):
        for lang in ("pl", "en"):
            shots = self.o[lang]["shots"]
            self.assertEqual(len(shots), 8)
            self.assertEqual([s["id"] for s in shots], [s["id"] for s in self.o["shots"]])
            self.assertAlmostEqual(sum(s["t1"] - s["t0"] for s in shots), 32.0, places=6)
            self.assertEqual(shots[0]["t0"], 0)
            for a, b in zip(shots, shots[1:]):
                self.assertEqual(a["t1"], b["t0"])
            for s in shots:
                self.assertTrue(s["title"], f"{lang} {s['id']} has no title")
        self.assertEqual(self.o["pl"]["duration"], 32)

    def test_every_shot_has_its_own_text_in_pl_and_en(self):
        for i in range(8):
            self.assertNotEqual(self.text("pl", i), self.text("en", i), f"shot {i} is not translated")

    def test_numbers_come_from_the_data(self):
        cities = {c["id"]: c for c in load("cities.json")}
        waw = cities["1465"]
        self.assertEqual(waw["name"], "Warszawa")
        gdp_bn = round(waw["gdp"] / 1e9)
        self.assertIn(f"{gdp_bn} mld zł", self.text("pl", 2))
        self.assertIn(f"PLN {gdp_bn} bn", self.text("en", 2))
        self.assertIn(f"{waw['population'] / 1e6:.2f}".replace(".", ","), self.text("pl", 2))
        self.assertIn(f"{waw['population'] / 1e6:.2f}", self.text("en", 2))
        self.assertNotIn("≈", self.text("pl", 2))

        lenses = len(load("lenses.json")["lenses"])
        gminas = len(load("world.json")["counties"])
        self.assertIn(f"{lenses} soczewek", self.text("pl", 3))
        self.assertIn(f"{lenses} lenses", self.text("en", 3))
        self.assertIn(f"{gminas:,}".replace(",", " "), self.text("pl", 3))
        self.assertIn(f"{gminas:,}", self.text("en", 3))

        infra, mil, won = load("infrastructure.json"), load("military.json"), load("wonders.json")
        garrisons = sum(1 for i in mil["installations"] if i["kind"] == "garrison")
        for lang, words in (("pl", ("portów", "lotnisk", "garnizonów", "cudów")), ("en", ("ports", "airports", "garrisons", "wonders"))):
            t = self.text(lang, 4)
            for n, w in zip((len(infra["ports"]), len(infra["airports"]), garrisons, sum(1 for w in won["wonders"] if w["category"] != "memorial")), words):
                self.assertIn(f"{n} {w}", t)

    def test_corridors_read_the_trade_file(self):
        corr = {c["id"]: c for c in load("trade.json")["corridors"]}
        a4, a2 = corr["A4"]["value"], corr["A2"]["value"]
        k = lambda v: f"{v / 1000:.1f}"
        self.assertIn("A4", self.text("pl", 6))
        self.assertIn(k(a4).replace(".", ",") + " tys.", self.text("pl", 6))
        self.assertIn(k(a2).replace(".", ",") + " tys.", self.text("pl", 6))
        self.assertIn(f"A4: {k(a4)}k", self.text("en", 6))
        self.assertIn(f"A2: {k(a2)}k", self.text("en", 6))
        self.assertIn("pojazdów ciężkich", self.text("pl", 6))

    def test_closing_card_counts_the_sources_and_prints_the_address(self):
        n = len(load("sources.json"))
        pl, en = self.o["pl"]["shots"][7], self.o["en"]["shots"][7]
        few = n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14)
        self.assertIn(f"{n} źródła publiczne." if few else f"{n} źródeł publicznych.", pl["title"])
        self.assertIn("Każda liczba ma podane źródło.", pl["title"] + pl["sub"])
        self.assertIn(f"{n} public sources", en["title"])
        self.assertIn("Every number has a stated source.", en["title"] + en["sub"])
        self.assertEqual(pl["name"], "Hexa Poland")
        self.assertEqual(en["name"], "Hexa Poland")
        site = re.search(r'SITE_URL = "([^"]*)"', (ROOT / "web/js/config.js").read_text())[1]
        self.assertEqual(pl["url"], re.sub(r"^https?://", "", site).rstrip("/"))

    def test_caption_spot_avoids_banners_and_routes(self):
        p = self.o["place"]
        self.assertEqual(p["empty"], "bottom")
        self.assertEqual(p["banner"], "top")
        self.assertEqual(p["route"], "top")
        self.assertEqual(p["overlap"], [300 * 80, 0])
        self.assertEqual(p["cover"], 0)
        self.assertGreater(p["pathCount"], 10)
        self.assertEqual(p["allCovered"], "right")

    def test_caption_spot_avoids_road_plates(self):
        p = self.o["place"]
        self.assertEqual(p["plateBare"], "bottom")
        self.assertEqual(p["plate"], "top")
        self.assertEqual(p["plates"], [{"x": 1, "y": 6, "w": 38, "h": 16}])

    def test_closing_card_address_has_no_scheme(self):
        for url in (self.o["address"]["plain"], self.o["address"]["https"], self.o["address"]["slash"]):
            self.assertEqual(url, "example.org/hexa-poland")
        self.assertEqual(self.o["address"]["empty"], "")
        self.assertEqual(self.o["address"]["config"], self.o["pl"]["shots"][7]["url"])

    def test_the_sixth_shot_differs_by_language(self):
        pl, en = self.o["pl"]["shots"][5], self.o["en"]["shots"][5]
        self.assertEqual(pl["variant"], "card")
        self.assertEqual(en["variant"], "cityview")
        self.assertIn("Znajdź swój powiat", pl["title"])
        self.assertRegex(en["title"], r"^1 in \d+ workers in ")
        self.assertIn("380", pl["sub"])

    def test_no_game_vocabulary(self):
        blob = json.dumps(self.o["pl"]) + json.dumps(self.o["en"])
        for word in ("Civilization", "Civ ", "Firaxis", "Sid Meier", "Civilopedia", "2K"):
            self.assertNotIn(word, blob)

    def test_score_differs_from_the_original(self):
        s = self.o["score"]
        self.assertEqual(s["key"], {"tonic": "A", "mode": "minor"})
        self.assertGreaterEqual(len(s["progression"]), 6)
        self.assertGreater(s["bpm"], 0)
        self.assertNotEqual(s["motif"], [69, 74, 76, 81, 78])
        steps = lambda m: [b - a for a, b in zip(m, m[1:])]
        self.assertNotEqual(steps(s["motif"]), steps([69, 74, 76, 81, 78]))
        git = shutil.which("git")
        if git and subprocess.run([git, "cat-file", "-e", ORIGINAL_SCORE_COMMIT], cwd=ROOT, capture_output=True).returncode == 0:
            old = subprocess.run([git, "show", f"{ORIGINAL_SCORE_COMMIT}:web/dev/trailer/score.js"], cwd=ROOT, capture_output=True, text=True).stdout
            m = ORIG_MOTIF.search(old)
            self.assertIsNotNone(m)
            orig = [int(x) for x in m[1].split(",")]
            self.assertNotEqual(s["motif"], orig)
            self.assertNotEqual({x % 12 for x in s["motif"]}, {x % 12 for x in orig})


if __name__ == "__main__":
    unittest.main()
