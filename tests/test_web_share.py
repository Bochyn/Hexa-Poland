import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { readFileSync } from "node:fs";
import { setLang } from "./web/js/i18n.js";
import { cardFactsHtml, countyCardInfo, countyCells, topRanks, shareUrl, shareText, countyIds, fitJpeg, renderCard, renderCardPng, ordinal, commonSize, RANK_INDICATORS, RANK_MAX_PLACE, SOURCE_IDS } from "./web/js/app/share.js";
import { parseHash, formatHash } from "./web/js/app/urlstate.js";
import PL from "./web/js/i18n/share-pl.js";
import EN from "./web/js/i18n/share-en.js";
const read = (n) => JSON.parse(readFileSync(`web/data/${n}.json`, "utf8"));
const cities = read("cities"), nation = read("nation"), metros = read("metros"), world = read("world");
const districts = read("districts");
const data = { cities, nation, metros, world, districts };
const out = { dpl: PL, den: EN, cards: {}, hash: {} };
setLang("pl");
for (const id of ["1465", "1217", "1434", "2262", "1821", "2215021", "9999"]) {
  const c = countyCardInfo(id, data);
  out.cards[id] = c && { ...c, cells: c.cells.length, cellList: undefined };
}
out.unknownCard = ["any text up to 80 chars", "<script>", "1465 ", "999999"].map((id) => countyCardInfo(id, data));
out.facts = cardFactsHtml(countyCardInfo("1465", data));
out.factsEscaped = cardFactsHtml({ ...countyCardInfo("1217", data), voivodeship: "<b>x</b>" });
out.cards.nocells = countyCardInfo("1465", { cities, nation });
out.cards.nocells = { cells: out.cards.nocells.cells.length, name: out.cards.nocells.name };
setLang("en");
const en = countyCardInfo("1465", data);
out.en = { sub: en.voivodeship, labels: en.stats.map((s) => s.label) };
out.cells = countyCells(world, "1217").length;
out.enNames = {};
for (const id of ["1434", "1465"]) { const c = countyCardInfo(id, data); out.enNames[id] = { name: c.name, seat: c.seatLine, kind: c.kindLine }; }
setLang("pl");
out.plLines = {};
for (const id of ["1434", "1465"]) { const c = countyCardInfo(id, data); out.plLines[id] = { name: c.name, seat: c.seatLine, kind: c.kindLine }; }
out.top = {};
const tier = cities.filter((c) => c.tier === "city");
const ind = nation.indicators;
for (const id of ["1465", "1217", "1434", "2262", "1821", "1216", "1816"]) out.top[id] = topRanks(tier.find((c) => c.id === id), ind, 380);
out.topAgain = topRanks(tier.find((c) => c.id === "1434"), [...ind], 380);
out.synth = topRanks({ indicator_ranks: { a: 2, b: 2, c: 1, d: null, e: 5 }, indicator_flags: { b: "estimated", c: "lower_bound" } },
  [{ id: "a", estimated: false }, { id: "b", estimated: "city" }, { id: "c", estimated: false }, { id: "d", estimated: false }, { id: "e", estimated: true }], 380);
out.synthNone = topRanks({ indicator_ranks: { a: 71, b: 60, c: 90 } }, [{ id: "a" }, { id: "b" }, { id: "c" }], 380);
out.synthSkip = topRanks({ powiat_rights: true, indicator_ranks: { a: 1, b: 2, c: 3 } },
  [{ id: "a", comparable: false }, { id: "b", not_comparable_between: ["city_with_powiat_rights", "land_powiat"] }, { id: "c", comparable: true, not_comparable_between: null }], 380);
out.synthNoFlag = topRanks({ indicator_ranks: { b: 1, e: 2 }, indicator_flags: {} }, [{ id: "b", estimated: "city" }, { id: "e", estimated: true }], 380);
out.allTop = Object.fromEntries(tier.map((c) => [c.id, topRanks(c, ind, 380).map((r) => r.key)]));
out.ordinals = Object.fromEntries([1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 101, 111, 380].map((n) => [n, ordinal(n, "en")]));
out.ordinalPl = ordinal(3, "pl");
out.rankIndicators = RANK_INDICATORS;
out.comparableIds = ind.filter((i) => i.comparable !== false && !i.not_comparable_between).map((i) => i.id);
out.rankMax = RANK_MAX_PLACE;
out.sourceIds = SOURCE_IDS;
out.vintage = countyCardInfo("1465", data).vintage;
out.indicatorIds = ind.map((i) => i.id);
out.labels = Object.fromEntries(ind.map((i) => [i.id, [i.label_pl, i.label]]));
setLang("en");
out.enLines = {};
for (const id of ["1465", "1217", "1434", "1216"]) out.enLines[id] = countyCardInfo(id, data).ranks.map((r) => r.line);
setLang("pl");
out.ids = countyIds(cities);
out.url = {
  site: shareUrl("1434", "x", { siteUrl: "example.org/atlas/", origin: "http://h", pathname: "/p/" }),
  siteNoSlash: shareUrl("1434", "linkedin", { siteUrl: "https://example.org/atlas", origin: "http://h", pathname: "/p/" }),
  local: shareUrl("1434", "copy", { siteUrl: "", origin: "http://127.0.0.1:8766", pathname: "/" }),
};
out.text = shareText(countyCardInfo("1434", data), "https://x.pl/#card=1434&src=share");
out.hash.parsed = parseHash("#city=2262&card=2262&lens=forest");
out.hash.formatted = formatHash({ city: "2262", card: "2262", lens: "forest" });
out.hash.cardOnly = formatHash({ card: "1465" });
out.hash.none = parseHash("#city=1").card;
const ps = parseHash("#card=1465&src=share");
out.hash.src = { card: ps.card, src: ps.src };
out.hash.srcFormatted = formatHash(ps);
out.hash.almanac = [parseHash("#almanac=privacy").almanac, parseHash("#city=1").almanac, formatHash(parseHash("#almanac=privacy&lens=forest"))];
const sizes = { 0.86: 400000, 0.8: 330000, 0.74: 270000, 0.68: 240000, 0.62: 200000, 0.5: 150000 };
const calls = [];
const enc = async (q) => { calls.push(q); return { size: sizes[q.toFixed(2).replace(/0$/, "")] ?? Math.round(q * 460000) }; };
const fitted = await fitJpeg(enc, { quality: 0.86, maxBytes: 250000 });
out.fit = { q: fitted.quality, size: fitted.blob.size, calls: calls.length };
const small = await fitJpeg(async () => ({ size: 100 }), { quality: 0.86, maxBytes: 250000 });
out.fitSmall = small.quality;
const huge = await fitJpeg(async () => ({ size: 9e6 }), { quality: 0.86, maxBytes: 250000, min: 0.5 });
out.fitHuge = huge.quality;
out.renderApi = { card: typeof renderCard, png: renderCard === renderCardPng || typeof renderCardPng };
const wd = (x, px) => x.length * px * 0.5;
out.commonSize = ["a long ranking line of text", "short", "a middle line"].map((x, _, all) => commonSize(wd, all, 300, 25, 15)).concat([commonSize(wd, ["short"], 300, 25, 15)]);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebShareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT,
                           capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)
        cls.nation = json.loads((ROOT / "web/data/nation.json").read_text())
        cls.cities = {c["id"]: c for c in json.loads((ROOT / "web/data/cities.json").read_text())}

    def test_dictionaries_match_and_are_filled(self):
        pl, en = self.o["dpl"], self.o["den"]
        self.assertTrue(pl)
        self.assertEqual(set(pl) ^ set(en), set())
        for d in (pl, en):
            for k, v in d.items():
                self.assertTrue(isinstance(v, str) and v.strip(), k)
                self.assertNotIn("$", v, k)

    def test_a_made_up_card_id_finds_no_powiat(self):
        self.assertEqual(self.o["unknownCard"], [None, None, None, None])
        self.assertIsNone(self.o["cards"]["9999"])

    def test_card_facts_read_as_text(self):
        facts, card = self.o["facts"], self.o["cards"]["1465"]
        self.assertIn("miasto na prawach powiatu", facts)
        self.assertRegex(facts, r"<h3>Najlepsze miejsca wśród 380 powiatów</h3>")
        self.assertEqual(facts.count("<li>"), len(card["ranks"]))
        for stat in card["stats"]:
            self.assertIn(f"<dt>{stat['label']}</dt>", facts)
            self.assertIn(f"<b>{stat['value']}</b>", facts)
        self.assertNotIn("<b>x</b>", self.o["factsEscaped"])

    def test_cards_match_cities_json(self):
        for cid, name, voiv in (("1465", "Warszawa", "woj. mazowieckie"), ("1217", "Powiat tatrzański", "woj. małopolskie"),
                                ("1434", "Powiat wołomiński", "woj. mazowieckie"), ("2262", "Gdynia", "woj. pomorskie"),
                                ("1821", "Powiat leski", "woj. podkarpackie")):
            card, c = self.o["cards"][cid], self.cities[cid]
            self.assertEqual(card["name"], name)
            self.assertEqual(card["voivodeship"], voiv)
            self.assertEqual(card["population"], c["population"])
            self.assertEqual(card["gdp"], c["gdp"])
            self.assertEqual(card["gdpEstimated"], c["gdp_estimated"])
            self.assertEqual(card["medianIncome"], c["median_income"])
            self.assertEqual(card["unemployment"], c["unemployment"])
            self.assertEqual({y["key"]: y["value"] for y in card["yields"]}, c["yields"], cid)
            self.assertEqual([y["key"] for y in card["yields"]], ["food", "production", "gold", "science", "culture"])
            self.assertTrue(all(y["text"] and y["color"] for y in card["yields"]), cid)
            self.assertTrue(4 <= len(card["stats"]) <= 6, cid)

    def test_official_names_and_seat(self):
        self.assertEqual(self.o["plLines"]["1434"], {"name": "Powiat wołomiński", "seat": "siedziba: Wołomin", "kind": None})
        self.assertEqual(self.o["plLines"]["1465"], {"name": "Warszawa", "seat": None, "kind": "miasto na prawach powiatu"})
        self.assertEqual(self.o["enNames"]["1434"], {"name": "Powiat wołomiński", "seat": "seat: Wołomin", "kind": None})
        self.assertEqual(self.o["enNames"]["1465"], {"name": "Warszawa", "seat": None, "kind": "city with powiat rights"})

    def test_badge_comes_from_districts(self):
        self.assertEqual(self.o["cards"]["1465"]["badge"], "Stolica kraju")
        self.assertIn("badge", self.o["cards"]["1217"])

    def test_estimated_gdp_is_marked(self):
        gdp = lambda cid: next(s for s in self.o["cards"][cid]["stats"] if s["key"] == "gdp")
        self.assertTrue(gdp("2262")["value"].startswith("≈"))
        self.assertFalse(gdp("1465")["value"].startswith("≈"))

    def test_levels_caption_the_numbers(self):
        for s in self.o["cards"]["1465"]["stats"]:
            self.assertTrue(s["caption"], s["key"])

    def test_metro(self):
        self.assertEqual(self.o["cards"]["1465"]["metro"]["name"], "Warszawa")
        self.assertIsNone(self.o["cards"]["1217"]["metro"])

    NOT_ABSOLUTE = ("population", "gdp", "production", "science", "culture", "food", "gold")

    def test_top_ranks_only_comparable_and_within_the_limit(self):
        ids = self.o["comparableIds"]
        self.assertEqual(self.o["rankMax"], 50)
        self.assertNotIn("commute_out", ids)
        for cid, top in self.o["top"].items():
            c = self.cities[cid]
            self.assertTrue(1 <= len(top) <= 3, cid)
            self.assertEqual([r["pos"] for r in top], sorted(r["pos"] for r in top), cid)
            self.assertEqual(len({r["key"] for r in top}), len(top), cid)
            for r in top:
                self.assertIn(r["key"], ids)
                self.assertNotIn(r["key"], self.NOT_ABSOLUTE)
                self.assertEqual(r["pos"], c["indicator_ranks"][r["key"]], (cid, r["key"]))
                self.assertEqual(r["n"], 380)
            allr = sorted((v, ids.index(k), k) for k, v in c["indicator_ranks"].items() if v is not None and k in ids)
            near = [x for x in allr if x[0] <= 50]
            want = near[:3] if near else allr[:1]
            self.assertEqual([r["key"] for r in top], [k for _, _, k in want], cid)

    def test_no_card_place_comes_from_an_incomparable_indicator(self):
        bad = {i["id"] for i in self.nation["indicators"] if i.get("comparable") is False or i.get("not_comparable_between")}
        self.assertIn("commute_out", bad)
        self.assertEqual(len(self.o["allTop"]), 380)
        for cid, keys in self.o["allTop"].items():
            self.assertFalse(set(keys) & bad, cid)
        ok = [i for i in self.nation["indicators"] if i.get("comparable") is not False and not i.get("not_comparable_between")]
        self.assertEqual(len(self.o["rankIndicators"]), len(ok))

    def test_card_lines_by_place(self):
        self.assertEqual([r["pos"] for r in self.o["top"]["1217"]], [1, 2])
        self.assertNotIn("71.", "".join(self.o["enLines"]["1217"]))
        self.assertEqual(len(self.o["top"]["1216"]), 1)
        self.assertGreater(self.o["top"]["1216"][0]["pos"], 50)
        self.assertEqual(len(self.o["top"]["1816"]), 2)
        self.assertEqual(len(self.o["cards"]["1217"]["ranks"]), 2)

    def test_top_ranks_skip_incomparable_and_keep_the_best_when_none_is_near(self):
        self.assertEqual([(r["key"], r["pos"]) for r in self.o["synthNone"]], [("b", 60)])
        self.assertEqual([r["key"] for r in self.o["synthSkip"]], ["c"])

    def test_top_ranks_do_not_depend_on_data_order_and_skip_missing(self):
        self.assertEqual(self.o["top"]["1434"], self.o["topAgain"])
        syn = self.o["synth"]
        self.assertEqual([(r["key"], r["pos"]) for r in syn], [("c", 1), ("a", 2), ("b", 2)])
        self.assertEqual([r["flag"] for r in syn], ["lower_bound", None, "estimated"])
        self.assertEqual([(r["key"], r["flag"]) for r in self.o["synthNoFlag"]], [("b", None), ("e", "estimated")])

    def test_ordinals(self):
        o = self.o["ordinals"]
        self.assertEqual([o[k] for k in ("1", "2", "3", "4", "11", "12", "13", "21", "22", "23", "101", "111", "380")],
                         ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "23rd", "101st", "111th", "380th"])
        self.assertEqual(self.o["ordinalPl"], "3.")

    def test_card_ranks_are_the_top_ranks_with_text(self):
        for cid in ("1465", "1217", "1434"):
            card = self.o["cards"][cid]
            self.assertEqual([(r["key"], r["pos"]) for r in card["ranks"]], [(r["key"], r["pos"]) for r in self.o["top"][cid]])
            for r in card["ranks"]:
                self.assertRegex(r["line"], r"^\d+\. w Polsce: \S")
                self.assertIn(self.o["labels"][r["key"]][0], r["line"])
            for line, r in zip(self.o["enLines"][cid], card["ranks"]):
                self.assertRegex(line, r"^\d+(st|nd|rd|th) in Poland: \S")
                self.assertIn(self.o["labels"][r["key"]][1], line)

    def test_rank_indicators_list_matches_the_data(self):
        self.assertEqual(self.o["rankIndicators"], self.o["comparableIds"])

    def test_footer_sources_exist_in_sources_json(self):
        have = {x["id"] for x in json.loads((ROOT / "web/data/sources.json").read_text())}
        self.assertTrue(set(self.o["sourceIds"]) <= have)
        names = self.o["dpl"]["card.sourceNames"]
        for part in ("GUGiK", "CORINE", "ETOPO", "Natural Earth"):
            self.assertIn(part, names)
            self.assertIn(part, self.o["den"]["card.sourceNames"])
        self.assertNotIn("Eurostat", names)
        self.assertTrue(self.o["vintage"].startswith("GUS"))

    def test_unused_find_kind_powiat_is_gone(self):
        self.assertNotIn("find.kind.powiat", self.o["dpl"])
        self.assertNotIn("find.kind.powiat", self.o["den"])

    def test_county_ids(self):
        self.assertEqual(len(self.o["ids"]), 380)
        self.assertEqual(len(set(self.o["ids"])), 380)

    def test_share_url_and_text(self):
        self.assertEqual(self.o["url"]["site"], "https://example.org/atlas/p/1434/?src=x")
        self.assertEqual(self.o["url"]["siteNoSlash"], "https://example.org/atlas/p/1434/?src=linkedin")
        self.assertEqual(self.o["url"]["local"], "http://127.0.0.1:8766/#card=1434&src=copy")
        self.assertTrue(self.o["text"].startswith("Mój powiat na mapie Hexa Poland: Powiat wołomiński, "))
        self.assertTrue(self.o["text"].endswith("Znajdź swój: https://x.pl/#card=1434&src=share"))

    def test_rank_rule_is_written_down(self):
        for d in (self.o["dpl"], self.o["den"]):
            self.assertIn("card.rankRule", d)
            self.assertGreater(len(d["card.rankRule"]), 80)
            self.assertIn("{n", d["card.rankRule"])
            self.assertIn("{k", d["card.rankRule"])
            self.assertIn("{m", d["card.rankRule"])
            self.assertNotIn("380", d["card.rankRule"])

    def test_town_gives_the_card_of_its_powiat(self):
        card = self.o["cards"]["2215021"]
        self.assertEqual(card["id"], self.cities["2215021"]["city"])
        self.assertEqual(card["name"].lower(), (self.cities[card["id"]].get("powiat_name") or self.cities[card["id"]]["name"]).lower())

    def test_unknown_id_is_null_and_cells_optional(self):
        self.assertIsNone(self.o["cards"]["9999"])
        self.assertEqual(self.o["cards"]["nocells"]["cells"], 0)
        self.assertGreater(self.o["cards"]["1217"]["cells"], 0)
        self.assertGreaterEqual(self.o["cards"]["1217"]["cells"], self.o["cells"])

    def test_english_card(self):
        self.assertEqual(self.o["en"]["sub"], "Mazowieckie voivodeship")
        self.assertIn("Median gross wage/mo", self.o["en"]["labels"])

    def test_jpeg_quality_drops_until_the_card_fits(self):
        f = self.o["fit"]
        self.assertLessEqual(f["size"], 250000)
        self.assertLess(f["q"], 0.86)
        self.assertGreaterEqual(f["q"], 0.5)
        self.assertEqual(self.o["fitSmall"], 0.86)
        self.assertEqual(self.o["fitHuge"], 0.5)

    def test_render_card_is_the_one_entry_point(self):
        self.assertEqual(self.o["renderApi"]["card"], "function")
        self.assertEqual(self.o["renderApi"]["png"], "function")

    def test_ranking_rows_share_one_font_size(self):
        a, b, c, alone = self.o["commonSize"]
        self.assertEqual(a, b)
        self.assertEqual(b, c)
        self.assertLess(a, 25)
        self.assertEqual(alone, 25)

    def test_footer_uses_the_site_logo_not_the_flag_emblem(self):
        src = (ROOT / "web/js/app/share.js").read_text(encoding="utf8")
        self.assertNotIn("hexMark", src)
        self.assertEqual(src.count("brandMark(ctx"), 4)
        snap = (ROOT / "web/js/render/snapshot.js").read_text(encoding="utf8")
        self.assertNotIn("0.64", snap)

    def test_hash_carries_card(self):
        h = self.o["hash"]
        self.assertEqual(h["parsed"]["card"], "2262")
        self.assertEqual(h["parsed"]["city"], "2262")
        self.assertEqual(h["formatted"], "#lens=forest&city=2262&card=2262")
        self.assertEqual(h["cardOnly"], "#card=1465")
        self.assertEqual(h["src"], {"card": "1465", "src": "share"})
        self.assertEqual(h["srcFormatted"], "#card=1465")
        self.assertIsNone(h["none"])

    def test_hash_reads_the_almanac_page_and_never_writes_it(self):
        self.assertEqual(self.o["hash"]["almanac"], ["privacy", None, "#lens=forest"])


if __name__ == "__main__":
    unittest.main()


def _lum(hex_):
    c = [int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _contrast(a, b):
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ArcticNavyCardTests(unittest.TestCase):
    def test_card_inks_are_legible(self):
        r = subprocess.run(["node", "--input-type=module", "-e",
                            'import { CARD_INK } from "./web/js/app/share.js"; console.log(JSON.stringify(CARD_INK));'],
                           cwd=ROOT, capture_output=True, text=True, check=True)
        c = json.loads(r.stdout)
        for ink in ("ink", "accent", "dim"):
            self.assertGreaterEqual(_contrast(c[ink], c["panel"]), 4.5, f"{ink} on the panel")
        for ink in ("footerInk", "footerDim"):
            self.assertGreaterEqual(_contrast(c[ink], c["footer"]), 4.5, f"{ink} on the footer")
        self.assertGreater(_lum(c["panel"]), 0.7)

    def test_no_old_look_left(self):
        old = re.compile(r"#(c9a45c|ecd08e|f3e6c4|b9ab88|d8cba8|0d2a47|0c1a2f|153a58|24364a|111a25|e1bd6a|131e2a|f8f0d8|e6dcc0|9fa79a|efe4c6|0d2a47)|201,\s?164,\s?92|236,\s?208,\s?142|parchment|pergamin|sepia|cartouche|kartusz|FURNITURE|(?-i:\bGOLD\b)", re.I)
        for p in ("web/js/app/share.js", "web/js/render/snapshot.js", "web/dev/cards/site.mjs", "web/dev/cards/build.mjs",
                  "web/js/i18n/share-pl.js", "web/js/i18n/share-en.js"):
            self.assertIsNone(old.search((ROOT / p).read_text(encoding="utf8")), p)
