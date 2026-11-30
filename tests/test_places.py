import copy
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import places
from pipeline.core.paths import INTERIM, WEB_DATA

SQUARE_A = [[10.0, 50.0], [10.1, 50.0], [10.1, 50.1], [10.0, 50.1], [10.0, 50.0]]
SQUARE_B = [[10.1, 50.0], [10.2, 50.0], [10.2, 50.1], [10.1, 50.1], [10.1, 50.0]]


def synthetic_gminas():
    counties = [{"geoid": "0101011", "name": "Alfa", "state_fips": "01", "powiat": "0101", "type": "urban", "rings": [SQUARE_A]},
                {"geoid": "0101022", "name": "Beta", "state_fips": "01", "powiat": "0101", "type": "rural", "rings": [SQUARE_B]}]
    return places.Gminas(counties, [{"fips": "01", "abbr": "XX"}])


def cand(qid, pl, en=None, lon=None, lat=None, plwiki=None, enwiki=None, p856=None, klass="Q0"):
    return {"qid": qid, "label_pl": pl, "label_en": en or pl, "description": "d", "class": klass, "lon": lon, "lat": lat,
            "plwiki": plwiki, "enwiki": enwiki, "p856": p856 or []}


def place(category="coal_plant", name="Bełchatów", lon=19.315, lat=51.266, m=None):
    p = places.base_place(category, 0, places.slug(name), {"name": name, "x": 1.0, "y": 2.0, "cell": 3, "state": "XX"})
    p.update(lon=lon, lat=lat, m=m or {"names": [name]})
    if category == "coal_plant":
        p["facts"] = {"power": "jrc", "mw": 100.0, "units": 1, "years": None}
    return p


def wiki(classes=None, ids=None, leads=None):
    return places.Wiki(classes or {}, ids or {}, leads or {}, "2026-11-29", "2026-11-29")


class GminaLookupTest(unittest.TestCase):
    def test_point_inside_takes_the_polygon_not_the_neighbour(self):
        g = synthetic_gminas()
        a, snap = g.locate(10.05, 50.05)
        b, _ = g.locate(10.15, 50.05)
        self.assertEqual((a["name"], snap, b["name"]), ("Alfa", None, "Beta"))

    def test_point_just_outside_snaps_to_the_nearest_gmina_within_two_km(self):
        g = synthetic_gminas()
        near, snap = g.locate(9.995, 50.05)
        self.assertEqual(near["name"], "Alfa")
        self.assertTrue(0.3 < snap < 0.45)

    def test_point_far_from_every_gmina_has_none(self):
        self.assertEqual(synthetic_gminas().locate(11.0, 50.05), (None, None))


@unittest.skipUnless((INTERIM / "pl_prg.json").exists() and (INTERIM / "jrc_ppdb.json").exists(), "PRG and JRC interims not present")
class PlantGminaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pipeline.core.store import load_interim
        prg = load_interim("pl_prg")
        cls.gminas = places.Gminas(prg["counties"])
        cls.sites = {k[1]: s for k, s in places.jrc_sites(load_interim("jrc_ppdb")["units"]).items()}

    def gmina_of(self, name):
        s = self.sites[name]
        g, snap = self.gminas.locate(s["lon"], s["lat"])
        self.assertIsNone(snap, f"{name} should lie inside a gmina polygon")
        return g

    def test_belchatow_is_in_gmina_kleszczow(self):
        g = self.gmina_of("Bełchatów")
        self.assertEqual((g["name"], g["powiat"]), ("Kleszczów", "1001"))

    def test_jaworzno_is_in_jaworzno_not_imielin(self):
        self.assertEqual(self.gmina_of("Jaworzno")["name"], "Jaworzno")

    def test_dolna_odra_is_in_gryfino_not_widuchowa(self):
        self.assertEqual(self.gmina_of("Dolna Odra")["name"], "Gryfino")


@unittest.skipUnless((WEB_DATA / "places.json").exists(), "places.json not built")
class BuiltPlacesTest(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((WEB_DATA / "places.json").read_text(encoding="utf-8"))
        self.by_id = {p["id"]: p for p in self.doc["places"]}

    def test_the_three_plants_in_the_built_file(self):
        want = {"coal_plant:belchatow": ("Kleszczów", "1001"), "coal_plant:jaworzno": ("Jaworzno", "2468"),
                "coal_plant:dolna-odra": ("Gryfino", "3206")}
        for pid, (gmina, powiat) in want.items():
            p = self.by_id[pid]
            self.assertEqual((p["gmina_name"], p["powiat"], p["city"], p["point"]), (gmina, powiat, powiat, "exact"), pid)

    def test_every_layer_object_has_a_place(self):
        inf = json.loads((WEB_DATA / "infrastructure.json").read_text())
        res = json.loads((WEB_DATA / "resources.json").read_text())
        won = json.loads((WEB_DATA / "wonders.json").read_text())
        mil = json.loads((WEB_DATA / "military.json").read_text())
        n = len(inf["airports"]) + len(inf["ports"]) + len(res["items"]) + len(won["wonders"]) + len(mil["installations"])
        n += sum(1 for p in self.doc["places"] if p["category"] in ("landmark", "venue"))
        self.assertEqual(len(self.doc["places"]), n)

    def test_builder_check_passes_on_the_built_files(self):
        levels = [lv for lv, _ in places.check(WEB_DATA)]
        self.assertNotIn("FAIL", levels)
        self.assertIn("PASS", levels)


class MatcherTest(unittest.TestCase):
    def test_airport_is_matched_by_icao_first(self):
        p = place("airport", "Warszawa Chopin", m={"icao": "EPWA", "names": ["Warszawa Chopin"]})
        w = wiki(ids={"P239": {"EPWA": "Q1"}}, classes={"airport": [cand("Q1", "Port lotniczy Warszawa-Okęcie", plwiki="Port")]})
        res, queue = places.match_place(p, w, {})
        self.assertEqual((res["method"], res["qid"], queue), ("id:P239", "Q1", []))

    def test_unesco_is_matched_by_whc_number(self):
        p = place("unesco", "Kraków", m={"whc": "29", "names": ["Kraków"]})
        res, _ = places.match_place(p, wiki(ids={"P757": {"29": "Q9"}}), {})
        self.assertEqual((res["method"], res["qid"]), ("id:P757", "Q9"))

    def test_one_candidate_with_the_name_inside_the_radius_is_certain(self):
        p = place()
        w = wiki(classes={"power_plant": [
            cand("Q1", "Elektrownia Bełchatów", lon=19.33, lat=51.27),
            cand("Q2", "Elektrownia Opole", lon=19.32, lat=51.27),
            cand("Q3", "Elektrownia Bełchatów", lon=21.0, lat=52.0)]})
        res, queue = places.match_place(p, w, {})
        self.assertEqual((res["method"], res["qid"], queue), ("class_name_distance", "Q1", []))
        self.assertTrue(0.5 < res["distance_km"] < 1.5)

    def test_two_candidates_with_the_name_go_to_the_queue(self):
        p = place(name="Kraków Łęg", lon=19.99, lat=50.04)
        w = wiki(classes={"power_plant": [cand("Q1", "Elektrownia Kraków Łęg", lon=19.99, lat=50.04),
                                            cand("Q2", "Kraków Łęg", lon=19.995, lat=50.04), cand("Q3", "Inna", lon=19.99, lat=50.05)]})
        res, queue = places.match_place(p, w, {})
        self.assertEqual((res["method"], res["qid"]), ("none", None))
        self.assertEqual(sorted(c["qid"] for c in queue), ["Q1", "Q2", "Q3"])
        self.assertTrue(queue[0]["name_match"])
        self.assertLessEqual(len(queue), places.MAX_CANDIDATES)

    def test_a_candidate_with_a_different_name_is_never_a_link(self):
        w = wiki(classes={"power_plant": [cand("Q5", "Elektrownia Kozienice", lon=19.315, lat=51.266)]})
        res, queue = places.match_place(place(), w, {})
        self.assertEqual((res["method"], [c["qid"] for c in queue]), ("none", ["Q5"]))

    def test_queue_is_capped_at_five_candidates(self):
        many = [cand(f"Q{i}", f"Inna {i}", lon=19.315, lat=51.266 + i * 0.001) for i in range(9)]
        _, queue = places.match_place(place(), wiki(classes={"power_plant": many}), {})
        self.assertEqual(len(queue), 5)

    def test_no_candidate_means_none_without_queue(self):
        res, queue = places.match_place(place(), wiki(classes={"power_plant": []}), {})
        self.assertEqual((res["method"], queue), ("none", []))

    def test_without_wikidata_every_place_is_not_attempted(self):
        res, queue = places.match_place(place(), None, {})
        self.assertEqual((res["method"], res["qid"], queue), ("not_attempted", None, []))

    def test_military_airfield_is_matched_by_name_alone_and_coordinates_are_never_used(self):
        p = place("military_airfield", "Łask", lon=19.18, lat=51.55, m={"names": ["Łask"]})
        far = cand("Q7", "32 Baza Lotnictwa Taktycznego Łask", lon=0.0, lat=0.0)
        near_other = cand("Q8", "Lotnisko Mińsk", lon=19.18, lat=51.55)
        res, queue = places.match_place(p, wiki(classes={"airfield": [far, near_other]}), {})
        self.assertEqual((res["method"], res["qid"], res["distance_km"]), ("class_name_distance", "Q7", None))
        self.assertEqual(queue, [])

    def test_military_queue_rows_carry_no_coordinates(self):
        p = place("military_airfield", "Łask", m={"names": ["Łask"]})
        w = wiki(classes={"airfield": [cand("Q7", "Łask A", lon=1.0, lat=2.0), cand("Q8", "Łask B", lon=3.0, lat=4.0)]})
        res, queue = places.match_place(p, w, {})
        self.assertEqual(res["method"], "none")
        self.assertEqual(len(queue), 2)
        self.assertTrue(all(c["distance_km"] is None and "lon" not in c and "lat" not in c for c in queue))

    def test_unmatched_categories_are_not_attempted_even_with_candidates(self):
        w = wiki(classes={"power_plant": [cand("Q1", "Garnizon Bartoszyce", lon=21.0, lat=54.0)]})
        for cat in ("garrison", "wot_unit", "landing_site", "range", "oil", "gas", "wind", "solar"):
            res, queue = places.match_place(place(cat, "Bartoszyce", lon=21.0, lat=54.0), w, {})
            self.assertEqual((res["method"], queue), ("not_attempted", []), cat)

    def test_range_with_an_assigned_name_is_never_linked_not_even_by_override(self):
        p = place("range", "Drawsko", m={"names": ["Drawsko"], "assigned": True})
        self.assertEqual(places.match_place(p, wiki(), {})[0]["method"], "not_attempted")
        with self.assertRaises(ValueError):
            places.match_place(p, wiki(), {p["id"]: {"qid": "Q1", "reason": "x", "checked": "one model", "date": "2026-11-29"}})

    def test_normalised_names(self):
        self.assertEqual(places.tokens("Elektrownia Łaziska Górne"), {"laziska", "gorne"})
        self.assertEqual(places.tokens("Port Gdańsk"), {"gdansk"})
        self.assertEqual(places.tokens("EC Żerań"), {"zeran"})
        self.assertEqual(places.tokens(None), set())


class InterimShapeTest(unittest.TestCase):
    ITEM = {"qid": "Q1", "label_pl": "Port lotniczy", "label_en": "Airport", "desc_pl": None, "desc_en": "an airport", "p31": ["Q62447"],
            "lon": 20.9, "lat": 52.1, "plwiki": "Port", "enwiki": None, "sitelinks": 9,
            "p856": [{"url": "https://example.pl/", "rank": "normal", "lang": None}]}

    def load(self, wd, wp=None):
        docs = {"wikidata": wd, "wikipedia": wp}

        def fake(name):
            if docs[name] is None:
                raise FileNotFoundError(name)
            return docs[name]
        with mock.patch.object(places, "load_interim_payload", fake):
            return places.Wiki.from_interims()

    def test_no_wikidata_interim_means_no_wiki(self):
        self.assertIsNone(self.load(None))

    def test_items_are_normalised_and_the_vintage_is_the_interims_own(self):
        w = self.load({"vintage": "Wikidata, retrieved 2026-11-29", "processed": "x",
                       "data": {"classes": {"airport": [self.ITEM]}, "items": {"Q1": self.ITEM, "Q2": dict(self.ITEM, qid="Q2")},
                                "ids": {"P239": {"EPWA": ["Q1"]}}}})
        c = w.candidates("airport")[0]
        self.assertEqual((c["description"], c["class"], c["p856"][0]["language"]), ("an airport", ["Q62447"], None))
        self.assertEqual((w.vintage, w.wiki_vintage, sorted(w.items)), ("Wikidata, retrieved 2026-11-29", None, ["Q1", "Q2"]))
        res, _ = places.match_place(place("airport", "Warszawa Chopin", m={"icao": "EPWA", "names": []}), w, {})
        self.assertEqual((res["method"], res["qid"]), ("id:P239", "Q1"))
        self.assertEqual(places.links_of("Q1", w)["website"], "https://example.pl/")

    def test_a_code_claimed_by_two_items_is_queued_not_linked(self):
        w = self.load({"vintage": None, "processed": "2026-11-29T10:00:00+00:00",
                       "data": {"classes": {}, "items": {"Q1": self.ITEM, "Q2": dict(self.ITEM, qid="Q2")},
                                "ids": {"P239": {"EPWA": ["Q1", "Q2"]}}}},
                      {"vintage": "Wikipedia, retrieved 2026-11-29", "processed": "x", "data": {"leads": {"pl": {"Port": {"revid": 1, "first_sentence": "Zdanie."}}}}})
        self.assertEqual(w.vintage, "Wikidata, 2026-11-29")
        self.assertEqual(w.wiki_vintage, "Wikipedia, retrieved 2026-11-29")
        res, queue = places.match_place(place("airport", "Warszawa Chopin", m={"icao": "EPWA", "names": []}), w, {})
        self.assertEqual((res["method"], res["qid"], [c["qid"] for c in queue]), ("none", None, ["Q1", "Q2"]))


class TierTest(unittest.TestCase):
    def test_one_exact_name_beats_a_partial_one_but_two_exact_names_are_queued(self):
        p = place("port", "Gdańsk", lon=18.66, lat=54.38)
        near = dict(lon=18.665, lat=54.383)
        w = wiki(classes={"port": [cand("Q1", "Port Gdańsk", **near), cand("Q2", None, "Gdansk Ferry Port", lon=18.659, lat=54.351)]})
        self.assertEqual(places.match_place(p, w, {})[0]["qid"], "Q1")
        w = wiki(classes={"port": [cand("Q1", "Port Gdańsk", **near), cand("Q3", "Gdańsk", **near)]})
        self.assertEqual(places.match_place(p, w, {})[0]["method"], "none")
        w = wiki(classes={"port": [cand("Q2", None, "Gdansk Ferry Port", lon=18.659, lat=54.351), cand("Q4", "Gdańsk Północny", **near)]})
        w.classes["port"][0]["lat"] = 54.37
        self.assertEqual(places.match_place(p, w, {})[0]["method"], "none")

    def test_a_redirect_to_another_article_is_unlinked_and_queued(self):
        sentence = "Elektrownia Kozienice to elektrownia cieplna opalana węglem, należąca do spółki Enea."
        w = wiki(classes={"power_plant": [cand("Q1", "Elektrownia Bełchatów", lon=19.315, lat=51.266, plwiki="Elektrownia Bełchatów")]},
                 leads={"pl": {"Elektrownia Bełchatów": {"revid": 1, "first_sentence": sentence, "redirect": "Enea Wytwarzanie"}}})
        out, _, _ = places.finish([place()], synthetic_gminas(), w, {})
        queue = []
        self.assertEqual(places.build_quotes(out, w, queue), {})
        self.assertIsNone(out[0]["links"]["wiki_pl"])
        self.assertEqual((len(queue), queue[0]["candidates"][0]["qid"]), (1, "Q1"))

    def test_an_override_keeps_its_link_but_loses_a_quote_from_another_subject(self):
        sentence = "Enea Wytwarzanie sp. z o.o. to druga co do wielkości spółka energetyczna w Polsce."
        w = wiki(classes={"power_plant": [cand("Q1", "Elektrownia Kozienice", plwiki="Enea Wytwarzanie")]},
                 leads={"pl": {"Enea Wytwarzanie": {"revid": 1, "first_sentence": sentence}}})
        raw = place(name="Kozienice")
        ov = {raw["id"]: {"qid": "Q1", "reason": "r", "checked": "two models", "date": "2026-11-29"}}
        out, _, _ = places.finish([raw], synthetic_gminas(), w, ov)
        queue = []
        self.assertEqual(places.build_quotes(out, w, queue), {})
        self.assertEqual((out[0]["match"]["method"], out[0]["links"]["qid"], out[0]["links"]["wiki_pl"], queue), ("override", "Q1", None, []))
        mil = place("military_airfield", "Łask", m={"names": ["Łask"]})
        mil["facts"] = {"place": "Łask", "place_kind": "town", "place_approx": False}
        w2 = wiki(classes={"airfield": [cand("Q2", "32 Baza Lotnicza", plwiki="32 Baza Lotnicza")]},
                  leads={"pl": {"32 Baza Lotnicza": {"revid": 2, "first_sentence": sentence}}})
        ov2 = {mil["id"]: {"qid": "Q2", "reason": "r", "checked": "two models", "date": "2026-11-29"}}
        out2, _, _ = places.finish([mil], synthetic_gminas(), w2, ov2)
        self.assertEqual(list(places.build_quotes(out2, w2)), [mil["id"]])

    def test_military_ids_do_not_collide_across_kinds(self):
        def inst(i, kind):
            return {"id": i, "kind": kind, "name": "Łask", "x": 1.0, "y": 2.0, "cell": 3, "state": "LD", "place": "Łask",
                    "place_kind": "town", "place_approx": False, "area_km2": None, "name_assigned": False,
                    "name_note": None, "name_note_pl": None}
        proj = mock.Mock()
        proj.inverse.return_value = (19.1, 51.5)
        got = places.collect_military({"installations": [inst("garrison-lask", "garrison"), inst("airfield-lask", "airfield")]}, proj)
        self.assertEqual([p["id"] for p in got], ["garrison:lask", "military_airfield:lask"])


class OverrideTest(unittest.TestCase):
    def write(self, text):
        d = tempfile.mkdtemp()
        path = Path(d) / "o.tsv"
        path.write_text(text, encoding="utf-8")
        return path

    def test_reads_rows_and_none(self):
        path = self.write("place_id\tqid\treason\tchecked\tdate\ncoal_plant:kozienice\tQ42\tthe plant, not the company\topus\t2026-11-29\n"
                          "port:gdansk\tnone\tstub article\tone model\t2026-11-29\n")
        got = places.read_overrides(path)
        self.assertEqual(got["coal_plant:kozienice"]["qid"], "Q42")
        self.assertIsNone(got["port:gdansk"]["qid"])

    def test_a_bad_header_or_qid_is_an_error(self):
        with self.assertRaises(ValueError):
            places.read_overrides(self.write("id\tqid\n"))
        with self.assertRaises(ValueError):
            places.read_overrides(self.write("place_id\tqid\treason\tchecked\tdate\nx:y\tQabc\tr\tc\td\n"))

    def test_the_repository_file_parses(self):
        places.read_overrides()

    def test_an_override_wins_over_the_rules(self):
        p = place()
        rules_qid = cand("Q1", "Elektrownia Bełchatów", lon=19.315, lat=51.266, plwiki="Elektrownia Bełchatów")
        right = cand("Q2", "Inna nazwa", plwiki="Pewna", p856=[{"url": "https://example.pl/", "rank": "normal", "language": None}])
        w = wiki(classes={"power_plant": [rules_qid, right]})
        self.assertEqual(places.match_place(p, w, {})[0]["qid"], "Q1")
        ov = {p["id"]: {"qid": "Q2", "reason": "r", "checked": "one model", "date": "2026-11-29"}}
        res, _ = places.match_place(p, w, ov)
        self.assertEqual((res["method"], res["qid"]), ("override", "Q2"))
        self.assertEqual(places.links_of("Q2", w), {"qid": "Q2", "wiki_pl": "Pewna", "wiki_en": None, "website": "https://example.pl/"})
        none = {p["id"]: {"qid": None, "reason": "r", "checked": "one model", "date": "2026-11-29"}}
        res, _ = places.match_place(p, w, none)
        self.assertEqual((res["method"], res["qid"]), ("none", None))

    def test_an_override_for_an_unknown_place_fails_the_build(self):
        with self.assertRaises(ValueError):
            places.finish([place()], synthetic_gminas(), None, {"coal_plant:nie-ma": {"qid": None}})


class WebsiteRuleTest(unittest.TestCase):
    def test_preferred_then_no_language_then_shortest_http_only(self):
        rows = [{"url": "https://example.pl/pl/", "rank": "normal", "language": "pl"},
                {"url": "https://example.pl/", "rank": "normal", "language": None},
                {"url": "https://a.pl/", "rank": "deprecated", "language": None},
                {"url": "ftp://x.pl/", "rank": "preferred", "language": None},
                {"url": "https://example.pl/english/", "rank": "normal", "language": None}]
        self.assertEqual(places.website(rows), "https://example.pl/")
        rows.append({"url": "https://main.example.pl/start", "rank": "preferred", "language": "en"})
        self.assertEqual(places.website(rows), "https://main.example.pl/start")
        self.assertIsNone(places.website([{"url": "ftp://x/", "rank": "normal", "language": None}]))
        self.assertIsNone(places.website(None))


class TextTest(unittest.TestCase):
    def raw(self, category, facts, name, **kw):
        p = place(category, name, **kw)
        p["facts"] = facts
        return p

    def test_airport_text_in_both_languages(self):
        p = self.raw("airport", {"rank": 1, "n": 15, "passengers": 24088535, "cargo_t": 146016, "year": 2025}, "Warszawa Chopin")
        en, pl, figs = places.describe(p)
        self.assertEqual(en, "Warszawa Chopin ranks 1st among Poland's 15 civil airports by passengers, with 24.1 million passengers "
                             "in 2025 (GUS). Cargo: 146,016 t.")
        self.assertEqual(pl, "Warszawa Chopin: 1. miejsce wśród 15 lotnisk cywilnych w Polsce pod względem liczby pasażerów "
                             "(24,1 mln w 2025 r., GUS). Ładunki: 146\u00a0016 t.")
        self.assertEqual([(f["key"], f["value"], f["unit"], f["year"], f["source"]) for f in figs],
                         [("passengers", 24088535, None, 2025, "pl_gus_transport"), ("cargo_t", 146016, "t", 2025, "pl_gus_transport")])

    def test_power_plant_text_shows_the_year_and_the_source(self):
        p = self.raw("coal_plant", {"power": "jrc", "mw": 5472.0, "units": 13, "years": [1981, 2011]}, "Bełchatów")
        en, pl, figs = places.describe(p)
        self.assertEqual(en, "Bełchatów is a coal-fired power plant of 5,472 MW (JRC-PPDB-OPEN, state of 2019), 13 units commissioned 1981-2011.")
        self.assertEqual(pl, "Bełchatów: elektrownia węglowa o mocy 5\u00a0472 MW (JRC-PPDB-OPEN, stan na 2019 r.), 13 agregatów, "
                             "oddane w latach 1981-2011.")
        self.assertEqual((figs[0]["key"], figs[0]["value"], figs[0]["unit"], figs[0]["year"], figs[0]["source"]),
                         ("capacity_mw", 5472, "MW", 2019, "jrc_ppdb"))

    def test_a_published_zero_output_is_not_shown_as_zero_tonnes(self):
        facts = {"area": 5.0, "output": 0.0, "output_unit": "t", "output_year": 2025}
        en, pl, figs = places.describe(self.raw("oil", facts, "Buk"))
        self.assertIn("below the rounding", en)
        self.assertIn("poniżej progu zaokrąglenia", pl)
        self.assertNotIn("0 t", en + pl)
        self.assertEqual([f["key"] for f in figs], ["area_km2"])

    def test_override_notes_name_the_models(self):
        for note in places.NOTES["override"] + places.NOTES["override_none"]:
            self.assertTrue("model" in note)
            self.assertNotIn("ręcznie", note)

    def test_polish_unit_and_installation_forms(self):
        for u, word in ((1, "agregat"), (2, "agregaty"), (5, "agregatów"), (12, "agregatów"), (22, "agregaty")):
            p = self.raw("hydro", {"power": "jrc", "mw": 168.0, "units": u, "years": [1969, 1969]}, "Włocławek")
            self.assertIn(f"{u} {word}", places.describe(p)[1])
        one = self.raw("wind", {"power": "ure", "mw": 144.9, "gmina": "Biały Bór", "installations": 1}, "x")
        many = self.raw("wind", {"power": "ure", "mw": 258.4, "gmina": "Darłowo", "installations": 28}, "x")
        self.assertIn("w 1 instalacji", places.describe(one)[1])
        self.assertIn("w 28 instalacjach", places.describe(many)[1])
        self.assertIn("in 1 installation,", places.describe(one)[0])

    def test_no_text_has_an_em_dash_or_a_leftover_placeholder(self):
        if not (WEB_DATA / "places.json").exists():
            self.skipTest("places.json not built")
        for p in json.loads((WEB_DATA / "places.json").read_text(encoding="utf-8"))["places"]:
            for t in (p["text"], p["text_pl"]):
                self.assertNotIn("—", t)
                self.assertNotRegex(t, r"[{}]|\bNone\b|\bnan\b")


class PolishTest(unittest.TestCase):
    ENGLISH = re.compile(r"\b(farms|Farms|Training ground|Power plant|power plant|Airport|passengers|installations|ranks|Capacity|"
                         r"Output|Visitors|units|among|Cargo|Wind|Solar|total|centre)\b")

    def test_numbers_use_the_separators_of_the_interface(self):
        p = TextTest.raw(None, "coal_plant", {"power": "jrc", "mw": 5472.0, "units": 13, "years": [1981, 2011]}, "Bełchatów")
        en, pl, _ = places.describe(p)
        self.assertIn("5,472 MW", en)
        self.assertIn("5\u00a0472 MW", pl)
        self.assertIn('"\u00a0"', (Path(__file__).resolve().parent.parent / "web/js/format.js").read_text(encoding="utf-8"))
        self.assertEqual(places.dec_pl(1234.5), "1\u00a0234,5")

    def test_a_generated_name_without_name_pl_fails_the_check(self):
        raw = place("coal_plant", "Beta", lon=10.15, lat=50.05)
        out, _, _ = places.finish([raw], synthetic_gminas(), None, {})
        out[0]["name"] = "Solar farms, gmina Beta"
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "places.json").write_text(json.dumps(places.make_doc(out, None)), encoding="utf-8")
            self.assertTrue(any(lv == "FAIL" and "name_pl" in m for lv, m in places.check(Path(d))))
            out[0]["name_pl"] = "Farmy fotowoltaiczne, gmina Beta"
            (Path(d) / "places.json").write_text(json.dumps(places.make_doc(out, None)), encoding="utf-8")
            self.assertFalse(any(lv == "FAIL" for lv, _ in places.check(Path(d))))

    @unittest.skipUnless((WEB_DATA / "places.json").exists(), "places.json not built")
    def test_no_english_in_any_polish_field(self):
        doc = json.loads((WEB_DATA / "places.json").read_text(encoding="utf-8"))
        texts = list(doc["rules_pl"].values()) + [c["name_pl"] for c in doc["categories"]] + [g["name_pl"] for g in doc["groups"]]
        for p in doc["places"]:
            texts += [p["text_pl"], p.get("name_pl") or "", p["match"]["note_pl"] or ""] + [f["label_pl"] for f in p["figures"]]
            if "name_pl" not in p:
                self.assertFalse(places.GENERATED_NAME.match(p["name"]), p["id"])
        bad = [t for t in texts if self.ENGLISH.search(t)]
        self.assertEqual(bad[:3], [])


class QuoteTest(unittest.TestCase):
    def test_quote_has_title_oldid_and_a_url_naming_the_revision(self):
        q, why = places.quote_text("pl", "Port lotniczy Warszawa-Okęcie",
                                   {"revid": 123, "first_sentence": "Port lotniczy Warszawa-Okęcie, największe lotnisko cywilne położone w Warszawie."})
        self.assertIsNone(why)
        self.assertEqual(q["oldid"], 123)
        self.assertEqual(q["url"], "https://pl.wikipedia.org/w/index.php?title=Port_lotniczy_Warszawa-Ok%C4%99cie&oldid=123")

    def test_stub_list_and_empty_are_not_quoted(self):
        self.assertEqual(places.quote_text("pl", "Port Gdańsk", {"revid": 1, "first_sentence": "Port w Gdańsku."})[1], "stub")
        long = "To jest wystarczająco długie zdanie o porcie, które samo w sobie nie jest skrótem."
        self.assertEqual(places.quote_text("pl", "Port", {"revid": 1, "first_sentence": long, "cut": "paragraph"})[1], "paragraph")
        self.assertEqual(places.quote_text("pl", "Port", {"revid": 1, "first_sentence": long, "redirect": "Spółka"})[1], "redirect")
        self.assertIsNone(places.quote_text("pl", "Port", {"revid": 1, "first_sentence": long, "cut": "sentence"})[1])
        self.assertEqual(places.quote_text("en", "List of ports", {"revid": 1, "first_sentence": "This is a long enough sentence for a list of the ports of Poland and others."})[1], "list")
        self.assertEqual(places.quote_text("pl", "X", None)[1], "no lead text")

    def test_only_certain_links_are_quoted_and_a_missing_language_stays_missing(self):
        sentence = "Elektrownia Bełchatów jest największą elektrownią w Polsce, spalającą węgiel brunatny."
        w = wiki(classes={"power_plant": [cand("Q1", "Elektrownia Bełchatów", lon=19.315, lat=51.266, plwiki="Elektrownia Bełchatów")]},
                 leads={"pl": {"Elektrownia Bełchatów": {"revid": 7, "first_sentence": sentence}}})
        out, _, _ = places.finish([place()], synthetic_gminas(), w, {})
        quotes = places.build_quotes(out, w)
        self.assertEqual(list(quotes), ["coal_plant:belchatow"])
        self.assertEqual(list(quotes["coal_plant:belchatow"]), ["pl"])
        self.assertEqual(quotes["coal_plant:belchatow"]["pl"]["text"], sentence)
        w2 = wiki(classes={"power_plant": [cand("Q1", "Elektrownia Kozienice", lon=19.315, lat=51.266, plwiki="K")]},
                  leads={"pl": {"K": {"revid": 1, "first_sentence": sentence}}})
        out2, queue, _ = places.finish([place()], synthetic_gminas(), w2, {})
        self.assertEqual((places.build_quotes(out2, w2), len(queue)), ({}, 1))

    def test_a_rejected_text_leaves_the_reason_in_the_note(self):
        w = wiki(classes={"power_plant": [cand("Q1", "Elektrownia Bełchatów", lon=19.315, lat=51.266, plwiki="Elektrownia Bełchatów")]},
                 leads={"pl": {"Elektrownia Bełchatów": {"revid": 7, "first_sentence": "Krótko."}}})
        out, _, _ = places.finish([place()], synthetic_gminas(), w, {})
        self.assertEqual(places.build_quotes(out, w), {})
        self.assertIn("stub", out[0]["match"]["note"])
        self.assertIn("zalążkiem", out[0]["match"]["note_pl"])


class FinishAndCheckTest(unittest.TestCase):
    def setUp(self):
        self.raw = [self.airport(), self.plant()]
        self.out, _, self.stats = places.finish(self.raw, synthetic_gminas(), None, {})

    def airport(self):
        p = place("airport", "Alfa Port", lon=10.05, lat=50.05, m={"icao": "EPXX", "names": ["Alfa Port"]})
        p["facts"] = {"rank": 1, "n": 1, "passengers": 5000, "cargo_t": None, "year": 2025}
        return p

    def plant(self):
        p = place("coal_plant", "Beta", lon=10.15, lat=50.05)
        p["facts"] = {"power": "jrc", "mw": 300.0, "units": 1, "years": None}
        return p

    def test_gmina_powiat_state_and_links_are_filled(self):
        a, b = self.out
        self.assertEqual((a["gmina"], a["gmina_name"], a["powiat"], a["city"], a["state"]), ("0101011", "Alfa", "0101", "0101", "XX"))
        self.assertEqual((b["gmina"], b["gmina_name"]), ("0101022", "Beta"))
        self.assertEqual(a["links"], places.NO_LINKS)
        self.assertEqual(a["match"]["method"], "not_attempted")

    def test_synthetic_doc_passes_the_check_and_a_missing_polish_text_fails(self):
        doc = places.make_doc(self.out, None)
        with tempfile.TemporaryDirectory() as d:
            web = Path(d)
            (web / "places.json").write_text(json.dumps(doc), encoding="utf-8")
            (web / "places_wiki.json").write_text(json.dumps(places.make_wiki_doc({}, None)), encoding="utf-8")
            lines = places.check(web)
            self.assertEqual([lv for lv, _ in lines if lv == "FAIL"], [], lines)
            self.assertTrue(any(lv == "NOTE" and "no Wikidata links" in m for lv, m in lines))
            bad = copy.deepcopy(doc)
            bad["places"][0]["text_pl"] = " "
            (web / "places.json").write_text(json.dumps(bad), encoding="utf-8")
            self.assertTrue(any(lv == "FAIL" and "text_pl" in m for lv, m in places.check(web)))
            bad = copy.deepcopy(doc)
            bad["places"][1]["id"] = bad["places"][0]["id"]
            (web / "places.json").write_text(json.dumps(bad), encoding="utf-8")
            self.assertTrue(any(lv == "FAIL" and "duplicate" in m for lv, m in places.check(web)))

    def test_check_notes_a_missing_file(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(places.check(Path(d))[0][0], "NOTE")

    def test_coverage_lines_when_links_exist(self):
        w = wiki(ids={"P239": {"EPXX": "Q1"}}, classes={"airport": [cand("Q1", "Alfa", plwiki="Alfa")]},
                 leads={"pl": {"Alfa": {"revid": 3, "first_sentence": "Alfa to port lotniczy w województwie testowym, obsługujący połączenia krajowe i zagraniczne."}}})
        out, _, _ = places.finish([self.airport()], synthetic_gminas(), w, {})
        quotes = places.build_quotes(out, w)
        with tempfile.TemporaryDirectory() as d:
            web = Path(d)
            (web / "places.json").write_text(json.dumps(places.make_doc(out, w)), encoding="utf-8")
            (web / "places_wiki.json").write_text(json.dumps(places.make_wiki_doc(quotes, w)), encoding="utf-8")
            lines = places.check(web)
        self.assertEqual([lv for lv, _ in lines if lv == "FAIL"], [], lines)
        self.assertIn(("PASS", "places.json airport: 1/1 linked, 1 quoted"), lines)


if __name__ == "__main__":
    unittest.main()
