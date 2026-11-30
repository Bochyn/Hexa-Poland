import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import places

SQ_A = [[10.0, 50.0], [10.2, 50.0], [10.2, 50.2], [10.0, 50.2], [10.0, 50.0]]
SQ_B = [[10.2, 50.0], [10.4, 50.0], [10.4, 50.2], [10.2, 50.2], [10.2, 50.0]]


def gminas():
    cs = [{"geoid": "0101011", "name": "Bełchatów", "state_fips": "01", "powiat": "0101", "type": "urban", "rings": [SQ_A]},
          {"geoid": "0102011", "name": "Nowy Targ", "state_fips": "01", "powiat": "0102", "type": "urban", "rings": [SQ_B]}]
    return places.Gminas(cs, [{"fips": "01", "abbr": "XX"}])


def venue(qid, lon, lat, cap=None, year=None, label=None, **kw):
    return {"qid": qid, "label_pl": label or f"Hala {qid}", "label_en": None, "lon": lon, "lat": lat,
            "p1083": [] if cap is None else [{"value": cap, "year": year}], "p1619": None, "p576": None, "plwiki": None, "enwiki": None,
            "p856": [], **kw}


def club(qid, label, sport, venue_qid, **kw):
    return {"qid": qid, "label_pl": label, "label_en": None, "p31": [], "sport": sport, "p115": [venue_qid], "p576": None, "p17": "Q36",
            "p118": [], "plwiki": None, "enwiki": None, **kw}


def league(lid, sport, clubs):
    return {"id": lid, "name": lid.title(), "sport": sport, "season": "2026/27", "source": "pl_leagues", "url": "x",
            "clubs": [{"name": n, "town": t} for n, t in clubs]}


class Loc:
    def place(self, lon, lat):
        return {"x": 1.0, "y": 2.0, "cell": 7, "state": "XX"}


class ExclusionTest(unittest.TestCase):
    def test_dissolved_reserve_youth_foreign_and_pointless_clubs_are_left_out(self):
        data = {"venues": [venue("V1", 10.1, 50.1), venue("V2", 10.15, 50.1), venue("V3", 12.0, 50.1),
                           venue("V4", None, None)],
                "clubs": [club("C1", "Skra Bełchatów", "volleyball", "V1"),
                          club("C2", "Dawny Klub", "football", "V1", p576="1999-01-01"),
                          club("C3", "Lech Poznań II", "football", "V1"),
                          club("C4", "Młoda Skra U-19", "volleyball", "V1"),
                          club("C5", "Juniorzy Skry", "volleyball", "V1"),
                          club("C6", "Klub Zagraniczny", "football", "V1", p17="Q183"),
                          club("C7", "Klub bez punktu", "football", "V4"),
                          club("C8", "Klub za granicą", "football", "V3"),
                          club("C9", "Reprezentacja Polski", "football", "V2"),
                          club("C10", "Rezerwy Skry", "volleyball", "V2"),
                          club("C11", "Klub Dwa", "football", "V2")]}
        stats = places.Counter()
        clubs, venues = places.valid_clubs(data, gminas(), stats)
        self.assertEqual([c["qid"] for c in clubs], ["C1", "C11"])
        self.assertEqual(set(venues), {"V1", "V2"})
        self.assertEqual((stats["dissolved"], stats["not_polish"], stats["no_venue_point"], stats["venue_outside_poland"]), (1, 1, 2, 1))

    def test_capacity_takes_the_latest_dated_value_then_the_undated_one(self):
        v = {"p1083": [{"value": 5000, "year": 2010}, {"value": 6000, "year": 2020}, {"value": 9999, "year": None}]}
        self.assertEqual(places.capacity_of(v), (6000, 2020))
        self.assertEqual(places.capacity_of({"p1083": [{"value": 4000, "year": None}]}), (4000, None))
        self.assertEqual(places.capacity_of({"p1083": []}), (None, None))
        self.assertEqual(places.opened_year({"p1619": "+2009-05-01T00:00:00Z"}), 2009)


TOWNS = [{"name": "Sieradz", "lon": 18.7, "lat": 51.6, "population": 40000}, {"name": "Warta", "lon": 18.63, "lat": 51.7, "population": 3500},
         {"name": "Olsztyn", "lon": 20.5, "lat": 53.78, "population": 170000}, {"name": "Olsztyn", "lon": 19.3, "lat": 50.7, "population": 3000},
         {"name": "Lubań", "lon": 15.3, "lat": 51.1, "population": 21000}, {"name": "Sieniawa", "lon": 22.6, "lat": 50.2, "population": 2000},
         {"name": "Raciąż", "lon": 20.1, "lat": 52.8, "population": 4500}]


class WrongPointTest(unittest.TestCase):
    def valid(self, data):
        stats, dropped = places.Counter(), []
        clubs, _ = places.valid_clubs(data, gminas(), stats, dropped, TOWNS)
        return [c["qid"] for c in clubs], dropped

    def test_a_venue_far_from_the_big_town_the_name_ends_with_is_dropped_and_queued(self):
        data = {"venues": [venue("V1", 10.1, 50.1, 1000, label="Stadion MOSiR w Sieradzu"),
                           venue("V3", 10.15, 50.1, 900, label="Hala Sportowo-Widowiskowa w Iławie")],
                "clubs": [club("C1", "Warta Sieradz", "football", "V1"),
                          club("C3", "AZS UWM Olsztyn", "volleyball", "V3"),
                          club("C4", "Klub Bez Miejscowości", "football", "V3")]}
        kept, dropped = self.valid(data)
        self.assertNotIn("C1", kept)
        self.assertNotIn("C3", kept)
        self.assertIn("C4", kept)
        self.assertEqual([d["name"] for d in dropped], ["Warta Sieradz", "AZS UWM Olsztyn"])
        self.assertIn("km from Sieradz, the town the name ends with", dropped[0]["reason"])

    def test_small_places_and_names_in_the_middle_are_not_trusted(self):
        data = {"venues": [venue("V1", 10.1, 50.1, 800, label="Stadion Miejski w Sieniawie"), venue("V2", 10.12, 50.1, 800, label="Stadion Leśny w Raciążu"),
                           venue("V3", 10.14, 50.1, 800, label="Stadion Sportowy Wolski")],
                "clubs": [club("C1", "Sokół Sieniawa", "football", "V1"),
                          club("C2", "Rawys Raciąż", "football", "V2"),
                          club("C3", "Lubań Maniowy", "football", "V3")]}
        kept, dropped = self.valid(data)
        self.assertEqual((kept, dropped), (["C1", "C2", "C3"], []))

    def test_a_town_of_two_words_is_found_at_the_end(self):
        index = places.big_town_index([{"name": "Bielsko-Biała", "lon": 19.0, "lat": 49.8, "population": 170000}])
        self.assertEqual(len(places.town_in_club_name(index, "TS Podbeskidzie Bielsko-Biała")), 1)
        self.assertEqual(places.town_in_club_name(index, "Bielsko-Biała Stal"), [])


class ClubNameAndSportTest(unittest.TestCase):
    def test_a_trailing_qualifier_is_not_part_of_the_name_and_still_matches_the_league(self):
        self.assertEqual(places.strip_qualifier("Unia Oświęcim (hokej na lodzie)"), "Unia Oświęcim")
        self.assertEqual(places.strip_qualifier("Hala (Arena) Sportowa"), "Hala (Arena) Sportowa")
        data = {"venues": [venue("V1", 10.05, 50.05, 100)], "clubs": [club("C1", "Unia Oświęcim (hokej na lodzie)", "ice_hockey", "V1")]}
        clubs, venues = places.valid_clubs(data, gminas())
        self.assertEqual((clubs[0]["name"], clubs[0]["label"]), ("Unia Oświęcim", "Unia Oświęcim (hokej na lodzie)"))
        places.match_leagues([league("hokej", "ice_hockey", [("Unia Oświęcim", None)])], clubs, venues, {})
        self.assertEqual(clubs[0]["league"], "hokej")

    def test_a_generic_club_with_another_sports_marker_cannot_take_a_league_of_a_different_sport(self):
        data = {"venues": [venue("V1", 10.05, 50.05, 100), venue("V2", 10.06, 50.05, 100)],
                "clubs": [club("C1", "TŻ Ostrovia", "sports_club", "V1"), club("C2", "Klub Ostrovia", "sports_club", "V2")]}
        clubs, venues = places.valid_clubs(data, gminas())
        self.assertEqual([c["sport"] for c in clubs], ["speedway", "other"])
        out, queue = places.match_leagues([league("superliga", "handball", [("Rebud KPR Ostrovia", None)])], clubs, venues, {})
        self.assertEqual(clubs[0]["league"], None)
        self.assertEqual((clubs[1]["league"], clubs[1]["sport"]), ("superliga", "handball"))
        places.match_leagues([league("ekstraliga", "speedway", [("TŻ Ostrovia", None)])], clubs, venues, {})
        self.assertEqual(clubs[0]["league"], "ekstraliga")

    def test_a_volleyball_team_on_a_stadium_has_no_sport_but_an_ice_stadium_is_fine(self):
        data = {"venues": [venue("V1", 10.05, 50.05, label="Stadion KS Dalin"), venue("V2", 10.06, 50.05, label="Stadion Zimowy w Tychach"),
                           venue("V3", 10.07, 50.05, label="Hala Stadion")],
                "clubs": [club("C1", "Dalin Myślenice", "volleyball", "V1"), club("C2", "GKS Tychy", "ice_hockey", "V2"),
                          club("C3", "Siatka", "volleyball", "V3")]}
        stats = places.Counter()
        clubs, _ = places.valid_clubs(data, gminas(), stats)
        self.assertEqual([c["sport"] for c in clubs], ["other", "ice_hockey", "volleyball"])
        self.assertEqual(stats["sport_conflicts_with_venue"], 1)

    def test_the_venue_text_does_not_list_the_clubs_or_a_bracket_for_an_unknown_sport(self):
        data = {"clubs": [club("C1", "Warta", "other", "V1")], "venues": [venue("V1", 10.05, 50.05, 1600, 2019)]}
        pl = []
        places.add_clubs(pl, gminas(), Loc(), data, [], {})
        t = pl[0]
        self.assertEqual(t["text"], "Sports venue, gmina Bełchatów. Capacity 1,600 (Wikidata, 2019).")
        self.assertEqual(t["text_pl"], "Obiekt sportowy, gmina Bełchatów. Pojemność 1\u00a0600 (Wikidane, 2019 r.).")
        self.assertNotIn("Warta", t["text"] + t["text_pl"])

    def test_the_rule_states_the_new_exclusions(self):
        en, pl = places.CLUB_RULE
        self.assertIn("more than 25 km", en)
        self.assertIn("dalej niż 25 km", pl)
        self.assertIn("only home venue in Wikidata is dissolved", en)
        self.assertIn("jedyny obiekt domowy w Wikidata jest rozwiązany", pl)


class OrderTest(unittest.TestCase):
    def build(self, clubs_data, venues_data, leagues=()):
        data = {"clubs": clubs_data, "venues": venues_data}
        places_list = []
        out = places.add_clubs(places_list, gminas(), Loc(), data, list(leagues), {})
        return out, places_list

    def test_top_league_first_then_capacity_with_none_last_and_three_rows(self):
        venues = [venue("V1", 10.05, 50.05, 2000), venue("V2", 10.06, 50.05, 9000), venue("V3", 10.07, 50.05, 500),
                  venue("V4", 10.08, 50.05), venue("V5", 10.09, 50.05, 30000)]
        clubs = [club("C1", "Mały Top", "volleyball", "V1"), club("C2", "Duży Niżej", "football", "V2"),
                 club("C3", "Bardzo Mały", "football", "V3"), club("C4", "Bez Pojemności", "football", "V4"),
                 club("C5", "Gigant", "football", "V5")]
        (rows, lgs), _ = self.build(clubs, venues, [league("plusliga", "volleyball", [("Mały Top", "Bełchatów")])])
        self.assertEqual([r["club"] for r in rows["0101"]], ["C1", "C5", "C2"])
        self.assertEqual((lgs[0]["count"], lgs[0]["matched"]), (1, 1))

    def test_no_capacity_comes_last_among_equals(self):
        venues = [venue("V1", 10.05, 50.05), venue("V2", 10.06, 50.05, 100)]
        clubs = [club("C1", "A", "football", "V1"), club("C2", "B", "football", "V2")]
        (rows, _), _ = self.build(clubs, venues)
        self.assertEqual([r["club"] for r in rows["0101"]], ["C2", "C1"])

    def test_two_sections_are_two_rows_and_a_shared_venue_is_one_card(self):
        venues = [venue("V1", 10.05, 50.05, 5000, 2019, label="hala wspólna")]
        clubs = [club("C1", "KS Razem (piłka)", "football", "V1"), club("C2", "KS Razem (hokej)", "ice_hockey", "V1")]
        (rows, _), pl = self.build(clubs, venues)
        self.assertEqual(rows["0101"], [{"club": "C1", "venue": "venue:V1"}, {"club": "C2", "venue": "venue:V1"}])
        v = [p for p in pl if p["category"] == "venue"]
        self.assertEqual(len(v), 1)
        self.assertEqual([c["qid"] for c in v[0]["clubs"]], ["C1", "C2"])
        self.assertEqual(v[0]["name"], "Hala wspólna")
        self.assertEqual([(f["key"], f["value"], f["year"], f["source"]) for f in v[0]["figures"]], [("capacity", 5000, 2019, "wikidata")])
        self.assertIn("Capacity 5,000 (Wikidata, 2019)", v[0]["text"])
        self.assertIn("Pojemność 5 000 (Wikidane, 2019 r.)", v[0]["text_pl"])

    def test_a_venue_without_capacity_has_no_figure_and_the_powiat_comes_from_the_polygon(self):
        (rows, _), pl = self.build([club("C1", "Podhale", "ice_hockey", "V1")], [venue("V1", 10.3, 50.1)])
        self.assertEqual(list(rows), ["0102"])
        v = pl[0]
        self.assertEqual((v["figures"], v["gmina_name"], v["powiat"], v["layer"], v["match"]["method"]), ([], "Nowy Targ", "0102", None, "id:P115"))
        self.assertNotIn("Capacity", v["text"])

    def test_no_clubs_interim_means_no_clubs(self):
        from unittest import mock
        with mock.patch.object(places, "load_interim", side_effect=FileNotFoundError("wikidata_clubs")):
            self.assertIsNone(places.add_clubs([], gminas(), Loc()))


class LeagueMatchTest(unittest.TestCase):
    def setup(self):
        venues = {"V1": {"name": "Hala Energia", "gmina": gminas().counties[0], "capacity": 1, "qid": "V1"},
                  "V2": {"name": "Stadion", "gmina": gminas().counties[1], "capacity": 1, "qid": "V2"}}
        clubs = [{"qid": "C1", "name": "PGE Skra Bełchatów", "sport": "volleyball", "venue": "V1", "c": {"label_pl": "PGE Skra Bełchatów", "label_en": None}, "league": None, "top_league": False},
                 {"qid": "C2", "name": "Skra Bełchatów (piłka)", "sport": "football", "venue": "V1", "c": {"label_pl": "Skra Bełchatów", "label_en": None}, "league": None, "top_league": False},
                 {"qid": "C3", "name": "Podhale Nowy Targ", "sport": "ice_hockey", "venue": "V2", "c": {"label_pl": "Podhale Nowy Targ", "label_en": None}, "league": None, "top_league": False},
                 {"qid": "C4", "name": "Podhale", "sport": "ice_hockey", "venue": "V2", "c": {"label_pl": "Podhale", "label_en": None}, "league": None, "top_league": False}]
        return clubs, venues

    def test_name_town_and_sport_must_agree(self):
        clubs, venues = self.setup()
        lg = [league("plusliga", "volleyball", [("PGE GiEK Skra Bełchatów", "Bełchatów"), ("Skra", "Warszawa")])]
        out, queue = places.match_leagues(lg, clubs, venues, {})
        self.assertEqual(clubs[0]["league"], "plusliga")
        self.assertEqual(clubs[1]["league"], None)
        self.assertEqual(out[0]["matched"], 1)
        self.assertEqual([q["club"] for q in queue], ["Skra"])

    def test_one_exact_name_beats_a_partial_one_and_two_of_a_kind_are_queued(self):
        clubs, venues = self.setup()
        lg = [league("hokej", "ice_hockey", [("Podhale", "Nowy Targ")])]
        places.match_leagues(lg, clubs, venues, {})
        self.assertEqual((clubs[3]["league"], clubs[2]["league"]), ("hokej", None))
        clubs, venues = self.setup()
        clubs[3]["c"]["label_pl"] = "Podhale Nowy Targ"
        out, queue = places.match_leagues([league("hokej", "ice_hockey", [("Podhale", "Nowy Targ")])], clubs, venues, {})
        self.assertEqual((out[0]["matched"], len(queue), len(queue[0]["candidates"])), (0, 1, 2))

    def test_an_override_wins_over_the_rules_and_none_leaves_it_unmatched(self):
        clubs, venues = self.setup()
        lg = [league("plusliga", "volleyball", [("PGE GiEK Skra Bełchatów", "Bełchatów")])]
        ov = {("plusliga", "PGE GiEK Skra Bełchatów"): {"qid": None, "reason": "r", "checked": "two models", "date": "d"}}
        out, queue = places.match_leagues(lg, clubs, venues, ov)
        self.assertEqual((clubs[0]["league"], out[0]["matched"], queue), (None, 0, []))
        clubs, venues = self.setup()
        lg = [league("hokej", "ice_hockey", [("Zupełnie Inna Nazwa", "Kielce")])]
        ov = {("hokej", "Zupełnie Inna Nazwa"): {"qid": "C3", "reason": "r", "checked": "two models", "date": "d"}}
        places.match_leagues(lg, clubs, venues, ov)
        self.assertEqual(clubs[2]["league"], "hokej")
        _, queue = places.match_leagues(lg, clubs, venues, {("hokej", "Zupełnie Inna Nazwa"): {"qid": "Q999", "reason": "", "checked": "", "date": ""}})
        self.assertIn("not one of our valid clubs", queue[0]["reason"])

    def test_a_league_note_is_carried_with_a_polish_text(self):
        clubs, venues = self.setup()
        lg = dict(league("superliga", "handball", []), note="The page heading still reads 'sezon 2025/2026'.")
        out, _ = places.match_leagues([lg], clubs, venues, {})
        self.assertEqual(out[0]["note_pl"], "Nagłówek strony nadal głosi „sezon 2025/2026”.")
        self.assertNotIn("note", places.match_leagues([league("x", "handball", [])], clubs, venues, {})[0][0])

    def test_the_rule_mentions_the_overrides_the_sport_and_the_notes(self):
        en, pl = places.CLUB_RULE
        for t in (en, pl):
            self.assertIn("2027", t)
            self.assertIn("2025/26", t)
        self.assertIn("proposed by a language model and checked by a second", en)
        self.assertIn("generic sports club gets the sport of the league", en)
        self.assertIn("ogólny klub sportowy, dostaje sport ligi", pl)

    def test_the_overrides_file_parses_and_rejects_a_bad_qid(self):
        d = Path(tempfile.mkdtemp())
        (d / "o.tsv").write_text("league_id\tclub_name\tqid\treason\tchecked\tdate\nplusliga\tIndustria Kielce\tQ123\tsame club\ttwo models\t2026-11-29\n"
                                 "hokej\tKlub\tnone\tno such club\ttwo models\t2026-11-29\n", encoding="utf-8")
        got = places.read_league_overrides(d / "o.tsv")
        self.assertEqual((got[("plusliga", "Industria Kielce")]["qid"], got[("hokej", "Klub")]["qid"]), ("Q123", None))
        (d / "b.tsv").write_text("league_id\tclub_name\tqid\treason\tchecked\tdate\nx\ty\tQabc\tr\tc\td\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            places.read_league_overrides(d / "b.tsv")
        places.read_league_overrides()


class CheckTest(unittest.TestCase):
    def doc(self):
        venues = [venue("V1", 10.05, 50.05, 2000), venue("V2", 10.06, 50.05, 9000)]
        clubs = [club("C1", "Mały", "football", "V1"), club("C2", "Duży", "football", "V2")]
        pl = []
        rows, lgs = places.add_clubs(pl, gminas(), Loc(), {"clubs": clubs, "venues": venues}, [], {})
        doc = places.make_doc(pl, None, None, None, (rows, lgs))
        return doc

    def test_a_good_document_passes_and_a_wrong_order_fails(self):
        doc = self.doc()
        self.assertEqual(places.check_clubs(doc)[0][0], "PASS")
        doc["clubs"]["0101"].reverse()
        self.assertEqual(places.check_clubs(doc)[0][0], "FAIL")

    def test_more_than_three_rows_or_a_foreign_venue_fails(self):
        doc = self.doc()
        doc["clubs"]["0101"] = doc["clubs"]["0101"] * 2
        self.assertEqual(places.check_clubs(doc)[0][0], "FAIL")
        doc = self.doc()
        doc["clubs"]["0102"] = doc["clubs"].pop("0101")
        self.assertEqual(places.check_clubs(doc)[0][0], "FAIL")

    def test_without_clubs_the_check_notes_it(self):
        self.assertEqual(places.check_clubs({"places": [], "rules": {}, "rules_pl": {}})[0][0], "NOTE")

    def test_the_rule_does_not_claim_a_biggest_club(self):
        en, pl = places.CLUB_RULE
        self.assertIn("does not say that a club is the biggest", en)
        self.assertIn("nie mówi, że klub jest największy", pl)
        self.assertNotIn("—", en + pl)


if __name__ == "__main__":
    unittest.main()
