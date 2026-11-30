import unittest
from collections import Counter

from pipeline.build import places

SQ = [[10.0, 50.0], [10.2, 50.0], [10.2, 50.2], [10.0, 50.2], [10.0, 50.0]]
SQ2 = [[10.2, 50.0], [10.4, 50.0], [10.4, 50.2], [10.2, 50.2], [10.2, 50.0]]


def gminas():
    cs = [{"geoid": "0101011", "name": "Alfa", "state_fips": "01", "powiat": "0101", "type": "urban", "rings": [SQ]},
          {"geoid": "0102011", "name": "Beta", "state_fips": "01", "powiat": "0102", "type": "urban", "rings": [SQ2]}]
    return places.Gminas(cs, [{"fips": "01", "abbr": "XX"}])


def cand(qid, lon, lat, sitelinks, plwiki=None, p3424="1"):
    return {"qid": qid, "label_pl": qid, "label_en": None, "lon": lon, "lat": lat, "plwiki": plwiki or f"T{qid}",
            "enwiki": None, "sitelinks": sitelinks, "p3424": p3424, "p31": []}


def wonder(category, qid, lon, lat, powiat="0101"):
    return {"id": f"{category}:{qid}", "category": category, "powiat": powiat, "links": {"qid": qid}, "lon": lon, "lat": lat}


class SelectionTest(unittest.TestCase):
    def pick(self, cands, wonders=(), lengths=None):
        got = places.select_landmarks(cands, list(wonders), gminas(), lengths or {})
        return {p: [c["qid"] for c, _ in rows] for p, rows in got.items()}

    def test_most_sitelinks_first_then_article_length_and_three_slots(self):
        cs = [cand("Q1", 10.05, 50.05, 5), cand("Q2", 10.06, 50.06, 20), cand("Q3", 10.07, 50.07, 20),
              cand("Q4", 10.08, 50.08, 9), cand("Q5", 10.09, 50.09, 1)]
        lengths = {"TQ2": 100, "TQ3": 900}
        self.assertEqual(self.pick(cs, lengths=lengths), {"0101": ["Q3", "Q2", "Q4"]})

    def test_wonders_take_slots_first(self):
        cs = [cand("Q1", 10.05, 50.05, 5), cand("Q2", 10.06, 50.06, 20), cand("Q3", 10.07, 50.07, 7)]
        w = [wonder("unesco", "Q100", 10.15, 50.15), wonder("technical_monument", "Q101", 10.16, 50.16)]
        self.assertEqual(self.pick(cs, w), {"0101": ["Q2"]})
        w.append(wonder("monument_1994", "Q102", 10.17, 50.17))
        self.assertEqual(self.pick(cs, w), {})

    def test_the_memorial_site_does_not_take_a_slot(self):
        cs = [cand("Q1", 10.05, 50.05, 5)]
        self.assertEqual(self.pick(cs, [wonder("memorial", "Q100", 10.15, 50.15)] * 3), {"0101": ["Q1"]})

    def test_a_wonder_item_or_a_candidate_within_300_m_of_a_wonder_is_skipped(self):
        cs = [cand("Q100", 10.05, 50.05, 99), cand("Q2", 10.1002, 50.1, 50), cand("Q3", 10.105, 50.1, 5)]
        w = [wonder("unesco", "Q100", 10.1, 50.1)]
        self.assertEqual(self.pick(cs, w), {"0101": ["Q3"]})

    def test_candidates_without_article_number_or_polish_ground_are_left_out(self):
        cs = [dict(cand("Q1", 10.05, 50.05, 5), plwiki=None), dict(cand("Q2", 10.06, 50.06, 5), p3424=None),
              cand("Q3", 12.0, 50.05, 5), cand("Q4", 10.3, 50.1, 2)]
        self.assertEqual(self.pick(cs), {"0102": ["Q4"]})

    def test_slots_are_counted_per_powiat(self):
        cs = [cand(f"Q{i}", 10.05 + i * 0.01, 50.05, 10 - i) for i in range(4)] + [cand("Q9", 10.3, 50.1, 1)]
        got = self.pick(cs)
        self.assertEqual((len(got["0101"]), got["0102"]), (3, ["Q9"]))


class ExclusionTest(unittest.TestCase):
    def test_cemeteries_parks_streets_and_settlements_are_not_buildings(self):
        cs = [dict(cand("Q1", 10.05, 50.05, 50), label_pl="Cmentarz żydowski w Alfie"),
              dict(cand("Q2", 10.06, 50.06, 40), p31=["Q22698"], label_pl="Zdrój"),
              dict(cand("Q3", 10.07, 50.07, 30), p31=["Q79007"], label_pl="Krakowskie Przedmieście"),
              dict(cand("Q4", 10.08, 50.08, 20), p31=["Q486972"], label_pl="Osada"),
              dict(cand("Q5", 10.09, 50.09, 10), p31=["Q16970"], label_pl="Kościół w Alfie"),
              dict(cand("Q6", 10.10, 50.10, 5), label_pl="Parkowa willa")]
        stats = Counter()
        got = places.select_landmarks(cs, [], gminas(), {}, stats)
        self.assertEqual([c["qid"] for c, _ in got["0101"]], ["Q5", "Q6"])
        self.assertEqual(stats["not_a_building"], 4)

    def test_the_rule_states_the_coverage_limit_and_the_exclusions(self):
        en, pl = places.LANDMARK_RULE
        self.assertIn("no English label", en)
        self.assertIn("Cemeteries, parks, streets", en)
        self.assertIn("angielskiej etykiety", pl)
        self.assertIn("Cmentarze, parki", pl)


class MemorialTest(unittest.TestCase):
    def pick(self, cands, memorials):
        stats = Counter()
        got = places.select_landmarks(cands, [], gminas(), {}, stats, memorials)
        return [c["qid"] for rows in got.values() for c, _ in rows], stats

    def test_the_memorial_its_other_items_camps_and_anything_near_it_are_never_landmarks(self):
        memorial = {"links": {"qid": "Q7341"}, "qids": ["Q819729"], "lon": 10.10, "lat": 50.10}
        cs = [cand("Q7341", 10.3, 50.1, 99, p3424="A-1"),
              cand("Q819729", 10.31, 50.1, 98),
              dict(cand("Q50", 10.32, 50.1, 90), p31=["Q153813"], label_pl="Filia"),
              dict(cand("Q51", 10.33, 50.1, 80), label_pl="Obóz pracy przymusowej w Alfie"),
              dict(cand("Q52", 10.34, 50.1, 70), label_pl="Cmentarz wojenny nr 5"),
              cand("Q53", 10.1002, 50.1, 60),
              cand("Q54", 10.35, 50.1, 5)]
        got, stats = self.pick(cs, [memorial])
        self.assertEqual(got, ["Q54"])
        self.assertEqual(stats["memorial"], 3)

    def test_register_number_drops_the_date(self):
        self.assertEqual(places.register_number("A-714/95 z 1995-08-02"), "A-714/95")
        self.assertEqual(places.register_number(["452", "A/5494/452 z 1990-01-01"]), "452")
        self.assertEqual(places.register_number("103/07"), "103/07")

    def test_the_text_has_no_date_and_no_polish_connector_in_english(self):
        class Loc:
            def place(self, lon, lat):
                return {"x": 1.0, "y": 2.0, "cell": 7, "state": "XX"}
        rec = places.landmark_place(cand("Q5", 10.05, 50.05, 5, p3424=["A-714/95 z 1995-08-02"]), gminas().counties[0], Loc(), {})
        self.assertNotIn(" z ", rec["text"])
        self.assertNotRegex(rec["text"] + rec["text_pl"], r"\d{4}-\d\d-\d\d")
        self.assertIn("(nr A-714/95)", rec["text_pl"])
        self.assertNotIn("this file", rec["text"])

    def test_the_rule_says_memorial_and_martyrdom_sites_are_not_listed(self):
        en, pl = places.LANDMARK_RULE
        self.assertIn("Memorial and martyrdom sites are not listed as landmarks", en)
        self.assertIn("Miejsca pamięci i martyrologii nie są podawane jako charakterystyczne budynki", pl)
        self.assertIn("comes from Wikidata", en)


class NotABuildingTest(unittest.TestCase):
    def picked(self, cands, known=(), leads=None):
        got = places.select_landmarks(cands, [], gminas(), {}, Counter(), [], list(known), leads)
        return [c["qid"] for rows in got.values() for c, _ in rows]

    def test_towns_stations_canals_battlefields_monuments_prisons_and_estates(self):
        bad = [dict(cand("Q1", 10.05, 50.05, 9), label_pl="Kleszczele", p31=["Q1339195", "Q55488"]),
               dict(cand("Q2", 10.05, 50.05, 9), label_pl="Iwanowice", p31=["Q3558970"]),
               dict(cand("Q3", 10.05, 50.05, 9), label_pl="Kanał Bydgoski", p31=["Q12284"]),
               dict(cand("Q4", 10.05, 50.05, 9), label_pl="Grunwald – Pole Bitwy", p31=["Q1081138"]),
               dict(cand("Q5", 10.05, 50.05, 9), label_pl="Pomnik Powstańców Śląskich", p31=["Q4989906"]),
               dict(cand("Q6", 10.05, 50.05, 9), label_pl="Zespół więzienia, Siedlce", p31=["Q1497375"]),
               dict(cand("Q7", 10.05, 50.05, 9), label_pl="osiedle robotnicze Piaski", p31=["Q627236"]),
               dict(cand("Q8", 10.05, 50.05, 9), label_pl="Zespół cmentarza rzym.-kat. w Ciechanowie"),
               dict(cand("Q9", 10.05, 50.05, 9), label_pl="Koszalińska Kolej Wąskotorowa"),
               dict(cand("Q10", 10.05, 50.05, 9), label_pl="Lew śpiący (Bytom)", p31=["Q860861"]),
               dict(cand("Q11", 10.05, 50.05, 9), label_pl="Mogielnica"),
               dict(cand("Q12", 10.05, 50.05, 9), label_pl="Świeradów-Zdrój", p31=["Q55678"])]
        leads = {"TQ11": {"first_sentence": "Mogielnica – miasto w województwie mazowieckim, siedziba gminy."}}
        self.assertEqual(self.picked(bad, leads=leads), [])
        ok = [dict(cand("Q20", 10.05, 50.05, 9), label_pl="Stacja kolejowa w Żelaźnie", p31=["Q55488"]),
              dict(cand("Q21", 10.05, 50.05, 8), label_pl="Rynek 3 w Radkowie")]
        self.assertEqual(self.picked(ok), ["Q20", "Q21"])

    def test_an_item_that_is_already_a_place_is_not_listed_again_in_any_powiat(self):
        known = [{"links": {"qid": "Q5637"}, "lon": 10.3, "lat": 50.1, "names": []},
                 {"links": {"qid": None}, "lon": 10.05, "lat": 50.05, "names": ["Kopalnia Soli Wieliczka"]},
                 {"links": {"qid": None}, "lon": 10.30, "lat": 50.10, "names": ["Wrocław Strachowice"]}]
        cs = [dict(cand("Q5637", 10.05, 50.05, 99), label_pl="Dom"),
              dict(cand("Q454019", 10.06, 50.06, 98), label_pl="Kopalnia soli Wieliczka"),
              dict(cand("Q1107152", 10.31, 50.1, 97), label_pl="Port lotniczy Wrocław-Strachowice"),
              dict(cand("Q99", 10.07, 50.07, 5), label_pl="Dwór w Alfie")]
        self.assertEqual(self.picked(cs, known), ["Q99"])

    def test_the_named_cases_are_not_in_the_built_file(self):
        import json
        from pipeline.core.paths import WEB_DATA
        path = WEB_DATA / "places.json"
        if not path.exists():
            self.skipTest("places.json not built")
        doc = json.loads(path.read_text(encoding="utf-8"))
        landmarks = [p for p in doc["places"] if p["category"] == "landmark"]
        ids = {p["id"] for p in landmarks}
        for q in ("Q454019", "Q5637", "Q1107152", "Q6100645", "Q9281142", "Q30074275", "Q2724219", "Q2507227", "Q2154224",
                  "Q122175422", "Q740222", "Q7514824", "Q30069356", "Q7341"):
            self.assertNotIn(f"landmark:{q}", ids)
        for p in landmarks:
            self.assertFalse(p["name"][:1].islower(), p["name"])

    def test_a_lowercase_label_gets_a_capital(self):
        class Loc:
            def place(self, lon, lat):
                return {"x": 1.0, "y": 2.0, "cell": 7, "state": "XX"}
        rec = places.landmark_place(dict(cand("Q5", 10.05, 50.05, 5), label_pl="zamek w Oświęcimiu"), gminas().counties[0], Loc(), {})
        self.assertEqual(rec["name"], "Zamek w Oświęcimiu")


class RecordTest(unittest.TestCase):
    def test_record_shape(self):
        class Loc:
            def place(self, lon, lat):
                return {"x": 1.0, "y": 2.0, "cell": 7, "state": "XX"}
        c = cand("Q5", 10.05, 50.05, 5)
        g = gminas().counties[0]
        rec = places.landmark_place(c, g, Loc(), {"01": "XX"})
        self.assertEqual((rec["id"], rec["layer"], rec["ref"], rec["gmina"], rec["powiat"], rec["match"]["method"]),
                         ("landmark:Q5", None, "Q5", "0101011", "0101", "id:P3424"))
        self.assertEqual(rec["text_pl"], "Zabytek wpisany do rejestru zabytków nieruchomych (nr 1), gmina Alfa.")
        self.assertEqual(rec["text"], "Listed in the Polish register of immovable monuments (no. 1), gmina Alfa.")
        self.assertEqual(rec["links"]["wiki_pl"], "TQ5")

    def test_candidates_are_read_from_a_list_or_a_dict(self):
        item = {"qid": "Q1", "lon": 1, "lat": 2, "plwiki": "A", "sitelinks": 3, "p3424": "9"}
        self.assertEqual(places.normal_candidate(item)["sitelinks"], 3)


if __name__ == "__main__":
    unittest.main()
