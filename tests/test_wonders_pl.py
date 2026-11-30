import json
import re
import unittest

from pipeline.build.wonders import (ORDER, collate_key, haversine_km, inside_any, markers_of, medoid, rank_by_visits,
                                    TEXTS)
from pipeline.core.paths import WEB_DATA

PROCESS_WORDS = r"\b(plan|planned|budget|stage|null)\b"

FILE = WEB_DATA / "wonders.json"
MEMORIAL_TERM_PL, MEMORIAL_TERM_EN = "miejsce pamięci", "memorial site"
FORBIDDEN = ("cud", "wonder")
MEMORIAL_KEYS = [k for k in TEXTS if k.startswith("cat.memorial") or k in ("rule.memorial", "memorial.note")]


def _forbidden_in(text):
    return [w for w in FORBIDDEN if w in text.lower()]


class HelperTest(unittest.TestCase):
    def test_polish_collation_ignores_accents_and_l_stroke(self):
        names = ["Wrocław", "Częstochowa", "Frombork", "Łódź", "Gdańsk", "Biskupin"]
        self.assertEqual(sorted(names, key=collate_key), ["Biskupin", "Częstochowa", "Frombork", "Gdańsk", "Łódź", "Wrocław"])

    def test_haversine_krakow_to_wawel_is_under_a_kilometre(self):
        self.assertLess(haversine_km(19.9372, 50.0614, 19.9355, 50.0540), 1.0)

    def test_inside_any_uses_the_given_radius(self):
        comps = [(19.9372, 50.0614)]
        self.assertTrue(inside_any(19.9355, 50.0540, comps, 2.5))
        self.assertFalse(inside_any(19.9355, 50.0540, comps, 0.5))

    def test_medoid_is_the_point_nearest_the_others_and_ties_go_to_the_lowest_ref(self):
        pts = [("c", 19.0, 50.0), ("a", 19.1, 50.0), ("b", 19.2, 50.0)]
        self.assertEqual(medoid(pts)[0], "a")
        pair = [("z-2", 16.5, 50.8), ("z-1", 16.2, 51.0)]
        self.assertEqual(medoid(pair)[0], "z-1")

    def test_unesco_rank_is_by_visits_with_nulls_last_then_whc_id(self):
        rows = [{"whc": 33, "visits": None}, {"whc": 847, "visits": 662025}, {"whc": 564, "visits": None},
                {"whc": 29, "visits": 3182246}]
        ranked = rank_by_visits(rows)
        self.assertEqual([r["whc"] for r in ranked], [29, 847, 33, 564])

    def test_one_marker_per_cell_with_all_badges_in_rule_order_and_memorial_last(self):
        entries = [
            {"id": "unesco-29", "category": "unesco", "cell": 5, "x": 1.0, "y": 2.0},
            {"id": "memorial-31", "category": "memorial", "cell": 5, "x": 1.5, "y": 2.0},
            {"id": "technical_monument-1", "category": "technical_monument", "cell": 5, "x": 1.2, "y": 2.2},
            {"id": "national_park-x", "category": "national_park", "cell": 7, "x": 3.0, "y": 4.0},
        ]
        markers = markers_of(entries)
        self.assertEqual([m["cell"] for m in markers], [7, 5])
        m5 = markers[1]
        self.assertEqual(m5["ids"], ["unesco-29", "technical_monument-1", "memorial-31"])
        self.assertEqual(m5["badges"], ["unesco", "technical_monument", "memorial"])
        self.assertEqual((m5["x"], m5["y"]), (1.0, 2.0))

    def test_rule_order_puts_the_memorial_last(self):
        self.assertEqual(ORDER[-1], "memorial")
        self.assertEqual(len(ORDER), 6)

    def test_the_polish_fixed_term_for_the_memorial_is_in_the_texts(self):
        self.assertIn("miejsce pamięci", TEXTS["memorial.note"]["pl"].lower())
        self.assertIn("memorial site", TEXTS["memorial.note"]["en"])


@unittest.skipUnless(FILE.exists(), "wonders.json not built")
class FileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(FILE.read_text())
        cls.by_id = {w["id"]: w for w in cls.doc["wonders"]}
        cls.cities = {c["id"]: c for c in json.loads((WEB_DATA / "cities.json").read_text())}

    def of(self, category):
        return [w for w in self.doc["wonders"] if w["category"] == category]

    def test_counts(self):
        d = self.doc
        self.assertEqual(len(d["wonders"]), 61)
        self.assertEqual(d["counts"]["wonders"], 60)
        self.assertEqual(d["counts"]["memorials"], 1)
        self.assertEqual(d["counts"]["markers"], len(d["markers"]))
        self.assertEqual({c: len(self.of(c)) for c in ORDER},
                         {"national_park": 15, "research_university": 10, "unesco": 17, "technical_monument": 10,
                          "monument_1994": 8, "memorial": 1})

    def test_15_parks_tatra_first_with_visits(self):
        parks = sorted(self.of("national_park"), key=lambda w: w["rank"])
        self.assertEqual(parks[0]["name"], "Tatrzański Park Narodowy")
        self.assertEqual(parks[0]["metrics"]["visits"], 5091772)
        self.assertEqual([p["rank"] for p in parks], list(range(1, 16)))
        visits = [p["metrics"]["visits"] for p in parks]
        self.assertEqual(visits, sorted(visits, reverse=True))
        self.assertTrue(all(p["outline"] and p["cells"] for p in parks))

    def test_10_universities_in_the_stated_order(self):
        unis = sorted(self.of("research_university"), key=lambda w: w["rank"])
        self.assertEqual([u["short"] for u in unis], ["UW", "UJ", "PW", "AGH", "PWr", "UAM", "PŚ", "PG", "UWr", "UMB"])
        self.assertTrue(all(u["metrics"]["currency"] == "EUR" for u in unis))
        funds = [u["metrics"]["project_funds"] for u in unis]
        self.assertEqual(funds, sorted(funds, reverse=True))
        self.assertTrue(all(isinstance(f, int) and f > 0 for f in funds))

    def test_university_rule_names_the_two_sources_that_rank_and_list_them(self):
        r = next(r for r in self.doc["rules"] if r["id"] == "research_university")
        for t in (r["text"], r["text_pl"]):
            self.assertIn("CORDIS", t)
            self.assertIn("5", t)
        self.assertIn("cordis", self.doc["sources"])

    def test_gdynia_stands_on_its_own_city_cell_not_on_sopots(self):
        self.assertEqual(self.by_id["unesco-1715"]["cell"], self.cities["2262"]["cell"])
        self.assertNotEqual(self.by_id["unesco-1715"]["cell"], self.cities["2264"]["cell"])

    def test_monuments_of_1994_are_alphabetical_by_the_displayed_name(self):
        names = [w["name"] for w in sorted(self.of("monument_1994"), key=lambda w: w["rank"])]
        self.assertEqual(names, sorted(names, key=collate_key))

    def test_18_unesco_entries_with_malbork_wieliczka_and_the_memorial_apart(self):
        unesco = self.of("unesco") + self.of("memorial")
        self.assertEqual(len(unesco), 18)
        self.assertIn("unesco-847", self.by_id)
        self.assertIn("unesco-32", self.by_id)
        self.assertEqual(len({w["metrics"]["whc_id"] for w in unesco}), 18)
        self.assertNotIn("unesco-31", self.by_id)

    def test_auschwitz_is_a_memorial_without_rank_and_outside_the_counts(self):
        m = self.by_id["memorial-31"]
        self.assertEqual((m["category"], m["rank"], m["rule"]), ("memorial", None, "memorial"))
        self.assertNotIn("visits", m["metrics"])
        self.assertEqual(self.doc["counts"]["wonders"], sum(w["category"] != "memorial" for w in self.doc["wonders"]))
        self.assertIn("memorial site", m["note"])
        self.assertIn("miejsce pamięci", m["note_pl"])
        cat = {c["id"]: c for c in self.doc["categories"]}
        self.assertIs(cat["memorial"]["wonder"], False)
        for w in self.doc["wonders"]:
            if w["category"] != "memorial":
                self.assertIsNotNone(w["rank"])

    def test_the_shipyard_is_a_technical_monument(self):
        names = [w["name"] for w in self.of("technical_monument")]
        self.assertTrue(any("Stocznia Gdańska" in n for n in names))

    def test_wawel_is_the_face_of_krakow_and_stands_in_the_krakow_hex(self):
        k = self.by_id["unesco-29"]
        self.assertEqual(k["metrics"]["face_object"], "Zamek Królewski na Wawelu")
        self.assertEqual(k["metrics"]["face_basis"], "pot")
        self.assertEqual(k["metrics"]["visits"], 3182246)
        self.assertTrue(k["curated"])
        self.assertEqual(k["cell"], self.cities["1261"]["cell"])
        self.assertEqual(sum(w["curated"] for w in self.doc["wonders"]), 1)

    def test_jasna_gora_is_in_czestochowas_hex(self):
        jg = next(w for w in self.of("monument_1994") if "Jasna Góra" in w["name"])
        self.assertEqual(jg["cell"], self.cities["2464"]["cell"])

    def test_one_marker_per_hex_listing_every_entry_once(self):
        cells = [m["cell"] for m in self.doc["markers"]]
        self.assertEqual(len(cells), len(set(cells)))
        ids = [i for m in self.doc["markers"] for i in m["ids"]]
        self.assertEqual(sorted(ids), sorted(self.by_id))
        for m in self.doc["markers"]:
            self.assertEqual(set(m["badges"]), {self.by_id[i]["category"] for i in m["ids"]})
            self.assertTrue(all(self.by_id[i]["cell"] == m["cell"] for i in m["ids"]))
        self.assertTrue(50 <= len(cells) <= 61)

    def test_texts_have_polish_siblings_and_the_file_is_small(self):
        for r in self.doc["rules"]:
            self.assertIn("text_pl", r)
        for w in self.doc["wonders"]:
            self.assertIn("note_pl", w)
        self.assertLess(len(FILE.read_bytes()), 300_000)


class PolishTextsTest(unittest.TestCase):
    def test_every_polish_text_is_filled(self):
        self.assertEqual([k for k, t in TEXTS.items() if not (t["pl"] or "").strip()], [])

    def test_english_texts_avoid_planning_words(self):
        bad = {k: re.findall(PROCESS_WORDS, t["en"], re.IGNORECASE) for k, t in TEXTS.items()}
        self.assertEqual({k: v for k, v in bad.items() if v}, {})

    def test_memorial_texts_use_the_fixed_term_and_never_cud_or_wonder(self):
        self.assertGreater(len(MEMORIAL_KEYS), 3)
        for k in MEMORIAL_KEYS:
            pl, en = TEXTS[k]["pl"] or "", TEXTS[k]["en"]
            self.assertIn(MEMORIAL_TERM_PL, pl.lower(), k)
            self.assertIn(MEMORIAL_TERM_EN, en.lower(), k)
            self.assertEqual(_forbidden_in(pl), [], k)
            self.assertEqual(_forbidden_in(en), [], k)


@unittest.skipUnless(FILE.exists(), "wonders.json not built")
class PolishFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(FILE.read_text())

    def test_every_required_pl_field_is_non_empty(self):
        for c in self.doc["categories"]:
            self.assertTrue(c["name_pl"].strip(), c["id"])
            self.assertTrue(c["description_pl"].strip(), c["id"])
        for r in self.doc["rules"]:
            self.assertTrue(r["text_pl"].strip(), r["id"])
        for w in self.doc["wonders"]:
            if w["note"]:
                self.assertTrue(w["note_pl"].strip(), w["id"])
            else:
                self.assertFalse((w.get("note_pl") or "").strip(), w["id"])

    def test_memorial_texts_are_memorial_site_only(self):
        mem = [w for w in self.doc["wonders"] if w["category"] == "memorial"]
        texts = [mem[0]["note"], mem[0]["note_pl"]]
        texts += [c[f] for c in self.doc["categories"] if c["id"] == "memorial" for f in ("name", "name_pl", "description", "description_pl")]
        texts += [r[f] for r in self.doc["rules"] if r["id"] == "memorial" for f in ("text", "text_pl")]
        for t in texts:
            self.assertEqual(_forbidden_in(t), [], t)


@unittest.skipUnless(FILE.exists(), "wonders.json not built")
class LicenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(FILE.read_text())

    def test_every_unesco_and_memorial_entry_carries_licence_and_attribution(self):
        ents = [w for w in self.doc["wonders"] if w["category"] in ("unesco", "memorial")]
        self.assertEqual(len(ents), 18)
        for w in ents:
            with self.subTest(entry=w["id"]):
                self.assertEqual(w["license"], "CC BY-SA 4.0")
                self.assertIn("whc001", w["attribution"])
                self.assertIn("CC BY-SA 4.0", w["attribution"])
                self.assertIn("whc001", w["attribution_pl"])
                self.assertIn("CC BY-SA 4.0", w["attribution_pl"])

    def test_top_level_share_alike_note_in_both_languages(self):
        self.assertIn("CC BY-SA 4.0", self.doc["share_alike"])
        self.assertIn("shared", self.doc["share_alike"])
        self.assertIn("CC BY-SA 4.0", self.doc["share_alike_pl"])
        self.assertIn("udostępnian", self.doc["share_alike_pl"])


class MemorialNoVisitsTest(unittest.TestCase):
    def test_check_fails_when_the_memorial_carries_visits(self):
        import tempfile
        from pathlib import Path
        from pipeline.build import wonders as W
        src = Path(__file__).resolve().parents[1] / "web" / "data" / "wonders.json"
        if not src.exists():
            self.skipTest("wonders.json not built")
        doc = json.loads(src.read_text())
        mem = next(w for w in doc["wonders"] if w["category"] == "memorial")
        self.assertNotIn("visits", mem["metrics"])
        mem["metrics"]["visits"] = 1
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "wonders.json").write_text(json.dumps(doc))
            self.assertTrue(any(lvl == "FAIL" and "visitor" in msg for lvl, msg in W.check(Path(d))))
