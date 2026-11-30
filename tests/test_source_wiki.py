import email.message
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from pipeline.sources import wikidata as WD
from pipeline.sources import wikipedia as WP


def claim(value, rank="normal", **qualifiers):
    out = {"mainsnak": {"datavalue": {"value": value}}, "rank": rank}
    if qualifiers:
        out["qualifiers"] = {p: [{"datavalue": {"value": {"id": q}}}] for p, q in qualifiers.items()}
    return out


ENTITY = {
    "id": "Q9252500",
    "labels": {"pl": {"value": "Elektrownia Opole"}, "en": {"value": "Opole Power Station"}},
    "descriptions": {"pl": {"value": "elektrownia w Polsce"}},
    "sitelinks": {"plwiki": {"title": "Elektrownia Opole"}, "dewiki": {"title": "Kraftwerk Opole"}},
    "claims": {
        "P31": [claim({"id": "Q159719"}), claim({"id": "Q134447"}), claim({"id": "Q159719"})],
        "P625": [claim({"latitude": 50.7525, "longitude": 17.8802})],
        "P856": [claim("https://pge.example/opole/en", P407="Q1860"), claim("https://pge.example/opole", rank="preferred"),
                 claim("https://old.example", rank="deprecated")],
        "P239": [claim("EPOP")],
    },
}


class ParseEntityTest(unittest.TestCase):
    def test_entity_becomes_one_item(self):
        it = WD.parse_entity(ENTITY)
        self.assertEqual((it["label_pl"], it["label_en"], it["desc_pl"], it["desc_en"]),
                         ("Elektrownia Opole", "Opole Power Station", "elektrownia w Polsce", None))
        self.assertEqual(it["p31"], ["Q134447", "Q159719"])
        self.assertEqual((it["lon"], it["lat"]), (17.8802, 50.7525))
        self.assertEqual((it["plwiki"], it["enwiki"], it["sitelinks"]), ("Elektrownia Opole", None, 2))
        self.assertEqual([(e["rank"], e["lang"]) for e in it["p856"]],
                         [("deprecated", None), ("preferred", None), ("normal", "en")])
        self.assertEqual(it["website"], "https://pge.example/opole")
        self.assertEqual(it["codes"]["P239"], ["EPOP"])

    def test_military_airbases_never_keep_coordinates(self):
        ent = {**ENTITY, "claims": {**ENTITY["claims"], "P31": [claim({"id": WD.MILITARY})]}}
        it = WD.parse_entity(ent)
        self.assertEqual((it["lon"], it["lat"]), (None, None))
        self.assertEqual(it["label_pl"], "Elektrownia Opole")

    def test_missing_facts_stay_empty(self):
        it = WD.parse_entity({"id": "Q1"})
        self.assertEqual((it["label_pl"], it["p31"], it["p856"], it["sitelinks"], it["website"]), (None, [], [], 0, None))

    def test_no_property_path_is_searched(self):
        searches = [text for _, text in WD.Wikidata().searches()]
        self.assertTrue(all("P279" not in t and "*" not in t for t in searches))
        self.assertIn("haswbstatement:P1435=Q15981101", searches)


class WebsiteChoiceTest(unittest.TestCase):
    def test_preferred_rank_beats_everything(self):
        rows = [{"url": "https://a.example/", "rank": "normal", "lang": None},
                {"url": "https://long.example/pl/strona", "rank": "preferred", "lang": "pl"}]
        self.assertEqual(WD.website_choice(rows), "https://long.example/pl/strona")

    def test_then_no_language_qualifier_then_shortest(self):
        rows = [{"url": "https://x.example/en", "rank": "normal", "lang": "en"},
                {"url": "https://x.example/zzzz", "rank": "normal", "lang": None},
                {"url": "https://x.example/aa", "rank": "normal", "lang": None}]
        self.assertEqual(WD.website_choice(rows), "https://x.example/aa")

    def test_deprecated_and_non_http_values_are_dropped(self):
        rows = [{"url": "https://old.example", "rank": "deprecated", "lang": None},
                {"url": "ftp://files.example", "rank": "normal", "lang": None}]
        self.assertIsNone(WD.website_choice(rows))


def http_error(code, retry=None):
    h = email.message.Message()
    if retry is not None:
        h["Retry-After"] = str(retry)
    return urllib.error.HTTPError("https://query.wikidata.org/sparql", code, "x", h, None)


class QueryHandlingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        tmp = Path(self.tmp.name)

        class Tmp(WD.Wikidata):
            raw_dir = tmp

        self.src = Tmp()
        self.sleeps = []
        self.src._sleep = self.sleeps.append
        self.src.discard = lambda rel: (tmp / rel).unlink(missing_ok=True)

    def run_get(self, outcomes):
        calls = []

        def fake(source_id, url, rel, **kw):
            calls.append(kw.get("timeout"))
            out = outcomes[len(calls) - 1]
            if isinstance(out, Exception):
                raise out
            (Path(self.tmp.name) / rel).write_text(json.dumps(out))

        with mock.patch.object(WD.fetch_core, "download", side_effect=fake):
            return calls, self.src.get("t", "https://example.org/api")

    def test_429_waits_retry_after_then_succeeds(self):
        calls, reply = self.run_get([http_error(429, 120), {"ok": 1}])
        self.assertEqual(len(calls), 2)
        self.assertIn(120, self.sleeps)
        self.assertEqual(reply, {"ok": 1})

    def test_missing_retry_after_means_60_seconds(self):
        self.run_get([http_error(503), {"ok": 1}])
        self.assertIn(60, self.sleeps)

    def test_search_too_busy_error_waits_and_asks_again(self):
        calls, reply = self.run_get([{"error": {"code": "cirrussearch-too-busy-error"}}, {"ok": 1}])
        self.assertEqual((len(calls), reply), (2, {"ok": 1}))
        self.assertIn(WD.RETRY_DEFAULT, self.sleeps)

    def test_other_api_errors_raise(self):
        with self.assertRaises(RuntimeError):
            self.run_get([{"error": {"code": "badvalue"}}])

    def test_every_request_is_preceded_by_a_pause(self):
        self.run_get([{"ok": 1}])
        self.assertEqual(self.sleeps, [WD.PAUSE_SECONDS])

    def test_gives_up_after_three_retries(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.run_get([http_error(429, 1)] * 4)
        self.assertEqual(self.sleeps.count(1), 3)

    def test_other_errors_are_not_retried(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.run_get([http_error(400)])
        self.assertNotIn(60, self.sleeps)

    def test_cached_reply_makes_no_request_and_no_pause(self):
        self.run_get([{"ok": 1}])
        self.sleeps.clear()
        with mock.patch.object(WD.fetch_core, "download", side_effect=AssertionError("network")):
            self.assertEqual(self.src.get("t", "https://example.org/api"), {"ok": 1})
        self.assertEqual(self.sleeps, [])

    def test_search_follows_continue_offsets(self):
        info = {"searchinfo": {"totalhits": 3}}
        pages = [{"query": {**info, "search": [{"title": "Q1"}, {"title": "Q2"}]}, "continue": {"sroffset": 50}},
                 {"query": {**info, "search": [{"title": "Q3"}]}}]
        seen = []
        self.src.get = lambda name, url: (seen.append(url), pages[len(seen) - 1])[1]
        self.assertEqual(self.src.search("haswbstatement:P31=Q1"), (["Q1", "Q2", "Q3"], 3))
        self.assertIn("sroffset=50", seen[1])

    def test_a_result_over_10000_hits_is_read_from_both_ends(self):
        calls = []

        def fake(query, *, limit, sort=None, until=None):
            calls.append((sort, until))
            return ({None: ["Q1"], "create_timestamp_asc": ["Q1", "Q2"], "create_timestamp_desc": ["Q3", "Q2"]}[sort], 12510)

        self.src.search = fake
        found, total = self.src.search_all("q")
        self.assertEqual((sorted(found), total), (["Q1", "Q2", "Q3"], 12510))
        self.assertEqual([c[0] for c in calls], [None, "create_timestamp_asc", "create_timestamp_desc"])
        self.assertTrue(all(c[1] is None or c[1] < WD.SEARCH_DEPTH for c in calls))

    def test_retry_after_parser(self):
        self.assertEqual(WD.retry_after(http_error(429, 17).headers), 17)
        self.assertEqual(WD.retry_after(http_error(429).headers), WD.RETRY_DEFAULT)
        self.assertEqual(WD.retry_after(None), WD.RETRY_DEFAULT)


PAGES = {"query": {
    "normalized": [{"from": "elektrownia opole", "to": "Elektrownia opole"}],
    "redirects": [{"from": "Elektrownia Kozienice", "to": "Enea Wytwarzanie"}],
    "pages": [
        {"pageid": 5, "title": "Enea Wytwarzanie", "extract": "Enea Wytwarzanie sp. z o.o. – spółka.\nDruga linia.", "length": 100,
         "pageprops": {"wikibase_item": "Q1"}, "revisions": [{"revid": 77, "timestamp": "2026-01-01T00:00:00Z"}]},
        {"title": "Brak", "missing": True},
    ]}}


class WikipediaParseTest(unittest.TestCase):
    def test_redirect_and_missing_page(self):
        records, moved = WP.parse_reply(PAGES)
        self.assertEqual(moved, {"Elektrownia Kozienice": "Enea Wytwarzanie"})
        rec = records["Elektrownia Kozienice"]
        self.assertEqual((rec["title"], rec["revid"], rec["wikibase_item"]), ("Enea Wytwarzanie", 77, "Q1"))
        self.assertEqual(rec["first_sentence"], "Enea Wytwarzanie sp. z o.o. – spółka.")
        self.assertTrue(records["Brak"]["missing"])

    def test_twenty_titles_per_request(self):
        titles = [f"T{n:03d}" for n in range(45)] + ["T001", "Z|bar"]
        chunks = WP.batches(titles)
        self.assertEqual([len(c) for c in chunks], [20, 20, 5])
        url = WP.api_url("pl", chunks[0])
        self.assertIn("exlimit=20", url)
        self.assertIn("exintro=1", url)
        self.assertIn("redirects=1", url)

    def test_only_titles_without_a_cached_reply_are_requested(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            (tmp / "q-pl-aaaa.json").write_text(json.dumps(PAGES))

            class Tmp(WP.Wikipedia):
                raw_dir = tmp

            src = Tmp()
            src._sleep = lambda s: None
            src.landmarks = lambda: []
            src.titles = lambda: {"pl": ["Elektrownia Kozienice", "Enea Wytwarzanie", "Nowy tytuł"], "en": []}
            asked = []
            src._request = lambda lang, chunk: asked.append((lang, chunk))
            src.fetch()
            self.assertEqual(asked, [("pl", ["Nowy tytuł"])])


def time_claim(year, precision=9):
    return {"mainsnak": {"datavalue": {"value": {"time": f"+{year}-00-00T00:00:00Z", "precision": precision}}}, "rank": "normal"}


class ClubTest(unittest.TestCase):
    def test_venue_capacity_with_year_newest_first_and_opening(self):
        cap = lambda n, year=None, rank="normal": {**claim({"amount": f"+{n}", "unit": "1"}, rank=rank), **(
            {"qualifiers": {"P585": [{"datavalue": {"value": {"time": f"+{year}-00-00T00:00:00Z", "precision": 9}}}]}} if year else {})}
        ent = {"id": "Q5", "labels": {"pl": {"value": "Stadion"}}, "claims": {
            "P1083": [cap(10000), cap(15000, 2020), cap(12000, 2012), cap(1, rank="deprecated")], "P1619": [time_claim(1965)],
            "P625": [claim({"latitude": 50.0, "longitude": 19.0})]}}
        v = WD.parse_venue(ent)
        self.assertEqual([(c["value"], c["year"]) for c in v["p1083"]], [(15000, 2020), (12000, 2012), (10000, None)])
        self.assertEqual((v["p1619"], v["lon"], v["lat"]), ("1965", 19.0, 50.0))

    def test_club_sport_comes_from_the_class_table_and_events_have_none(self):
        ent = lambda q: {"id": "Q1", "labels": {"pl": {"value": "Klub"}}, "claims": {
            "P31": [claim({"id": q})], "P115": [claim({"id": "Q5"})], "P576": [time_claim(2015, 9)], "P17": [claim({"id": "Q36"})]}}
        self.assertEqual(WD.parse_club(ent("Q15720476"))["sport"], "volleyball")
        self.assertEqual(WD.parse_club(ent("Q476028"))["sport"], "football")
        self.assertIsNone(WD.parse_club(ent("Q57733494"))["sport"])
        self.assertIsNone(WD.parse_club(ent("Q135408445"))["sport"])
        self.assertEqual(WD.parse_club(ent("Q476028"))["p576"], "2015")

    def test_reserve_and_youth_sides_are_flagged(self):
        flag = lambda label: WD.parse_club({"id": "Q1", "labels": {"pl": {"value": label}}})["reserve_hint"]
        self.assertTrue(flag("Lech Poznań II"))
        self.assertTrue(flag("Legia Warszawa (rezerwy)"))
        self.assertFalse(flag("Lech Poznań"))


class CollapseFilesTest(unittest.TestCase):
    def test_requests_of_one_service_become_one_entry(self):
        from pipeline.build.catalog import collapse_files
        rows = [{"file": f"q-{n}.json", "url": f"https://www.wikidata.org/w/api.php?ids=Q{n}", "retrieved": f"2026-11-29T1{n}:00:00+00:00",
                 "sha256": str(n) * 64, "bytes": 10 * n} for n in (1, 2, 3, 4, 5)]
        rows.append({"file": "x.json", "url": "https://pl.wikipedia.org/w/api.php?a=1", "retrieved": "2026-11-28T00:00:00+00:00",
                     "sha256": "a" * 64, "bytes": 5})
        out = collapse_files(rows)
        self.assertEqual([(e["url"], e["count"] if "count" in e else 1, e["bytes"]) for e in out],
                         [("https://pl.wikipedia.org/w/api.php?a=1", 1, 5), ("https://www.wikidata.org/w/api.php", 5, 150)])
        self.assertEqual((out[1]["retrieved"], out[1]["retrieved_to"]), ("2026-11-29T11:00:00+00:00", "2026-11-29T15:00:00+00:00"))
        self.assertTrue({"file", "url", "retrieved", "sha256", "bytes"} <= out[1].keys())
        self.assertEqual(collapse_files(list(reversed(rows)))[1]["sha256"], out[1]["sha256"])

    def test_a_register_that_takes_the_record_number_in_the_path_is_one_service(self):
        from pipeline.build.catalog import collapse_files
        rows = [{"file": f"krs/{n:010d}.json", "url": f"https://api.example/krs/OdpisAktualny/{n:010d}?rejestr=P&format=json",
                 "retrieved": f"2026-11-30T18:0{n}:00+00:00", "sha256": str(n) * 64, "bytes": 100} for n in (1, 2, 3, 4, 5, 6)]
        rows.append({"file": "list.xlsx", "url": "https://api.example/files/2025", "retrieved": "2026-11-30T17:00:00+00:00",
                     "sha256": "b" * 64, "bytes": 7})
        out = collapse_files(rows)
        self.assertEqual([(e["url"], e.get("count", 1), e["bytes"]) for e in out],
                         [("https://api.example/files/2025", 1, 7), ("https://api.example/krs/OdpisAktualny/{id}", 6, 600)])
        self.assertEqual(out[1]["file"], "6 requests")
        bdl = [{"file": f"bdl/{v}_p{p}.json", "url": f"https://bdl.example/api/v1/data/by-variable/{v}?page={p}",
                "retrieved": "2026-11-30T19:00:00+00:00", "sha256": "c" * 64, "bytes": 1} for v in (58898, 58899) for p in range(5)]
        self.assertEqual([e["url"] for e in collapse_files(bdl)],
                         ["https://bdl.example/api/v1/data/by-variable/58898", "https://bdl.example/api/v1/data/by-variable/58899"])

    def test_a_few_requests_stay_listed(self):
        from pipeline.build.catalog import COLLAPSE_FROM, collapse_files
        rows = [{"file": f"f{n}", "url": f"https://x.example/a?n={n}", "retrieved": "2026-11-29T00:00:00+00:00", "sha256": "0" * 64,
                 "bytes": 1} for n in range(COLLAPSE_FROM - 1)]
        self.assertEqual(len(collapse_files(rows)), COLLAPSE_FROM - 1)


class LandmarkRankTest(unittest.TestCase):
    def item(self, qid, powiat, sitelinks, title):
        return {"qid": qid, "powiat": powiat, "sitelinks": sitelinks, "plwiki": title}

    def test_sitelinks_then_longer_article_then_qid(self):
        items = [self.item("Q3", "1001", 5, "C"), self.item("Q2", "1001", 5, "B"), self.item("Q1", "1001", 9, "A"),
                 self.item("Q9", "1002", 1, "Z")]
        top = WP.top_by_powiat(items, {"B": 900, "C": 100, "A": 1, "Z": 5}, top=2)
        self.assertEqual([r["qid"] for r in top["1001"]], ["Q1", "Q2"])
        self.assertEqual([r["qid"] for r in top["1002"]], ["Q9"])

    def test_unknown_length_ranks_after_known_at_equal_sitelinks(self):
        items = [self.item("Q1", "1001", 2, "A"), self.item("Q2", "1001", 2, "B")]
        self.assertEqual([r["qid"] for r in WP.top_by_powiat(items, {"B": 10})["1001"]], ["Q2", "Q1"])

    def test_lengths_follow_redirects(self):
        reply = {"query": {"redirects": [{"from": "Stara", "to": "Nowa"}],
                           "pages": [{"title": "Nowa", "length": 1234}, {"title": "Brak", "missing": True}]}}
        self.assertEqual(WP.parse_lengths(reply), {"Nowa": 1234, "Stara": 1234})
        self.assertIn("prop=info", WP.length_url(["A"]))
        self.assertNotIn("extracts", WP.length_url(["A"]))


class FirstSentenceTest(unittest.TestCase):
    def cut(self, text):
        return WP.first_sentence(text)[0]

    def test_abbreviations_do_not_end_a_sentence(self):
        self.assertEqual(self.cut("Zbudowana m.in. z cegły, ok. 1900 r. Była wtedy największa. Potem upadła."),
                         "Zbudowana m.in. z cegły, ok. 1900 r. Była wtedy największa.")
        self.assertEqual(self.cut("Kościół św. Marii Panny, tzw. Mariacki, stoi przy ul. Długiej w Gdańsku. Ma wieżę."),
                         "Kościół św. Marii Panny, tzw. Mariacki, stoi przy ul. Długiej w Gdańsku.")
        self.assertEqual(self.cut("Uczelnia im. Adama Mickiewicza, np. w Poznaniu, jest duża. Druga."),
                         "Uczelnia im. Adama Mickiewicza, np. w Poznaniu, jest duża.")

    def test_initials_and_english_abbreviations(self):
        self.assertEqual(self.cut("Zaprojektował ją J. K. Kowalski. Otwarto ją w 1950."), "Zaprojektował ją J. K. Kowalski.")
        self.assertEqual(self.cut("The St. Mary's Church (e.g. the old one) is in Dr. Smith Street. It is big."),
                         "The St. Mary's Church (e.g. the old one) is in Dr. Smith Street.")

    def test_dates_numbers_and_company_forms(self):
        self.assertEqual(self.cut("Spółka Energa Sp. z o.o. ma 3,5 mln zł kapitału. Siedziba w Gdańsku."),
                         "Spółka Energa Sp. z o.o. ma 3,5 mln zł kapitału.")
        self.assertEqual(self.cut("Powstała 1. września 1939 roku. Potem upadła."), "Powstała 1. września 1939 roku.")
        self.assertEqual(self.cut("Capacity is 3.5 GW. It opened in 1990."), "Capacity is 3.5 GW.")

    def test_nothing_ends_inside_parentheses_and_closers_stay(self):
        self.assertEqual(self.cut("Port (ang. Port. Gdańsk) leży nad morzem. Drugie."),
                         "Port (ang. Port. Gdańsk) leży nad morzem.")
        self.assertEqual(self.cut("Powiedział: „To jest dom.” Potem wyszedł."), "Powiedział: „To jest dom.”")

    def test_lower_case_after_a_stop_continues_the_sentence(self):
        self.assertEqual(self.cut("Zespół pałacowy w Nieborowie nad rzeką Rawką. oraz park. Dalej."),
                         "Zespół pałacowy w Nieborowie nad rzeką Rawką. oraz park.")

    def test_question_and_exclamation_end_it(self):
        self.assertEqual(self.cut("Czy to Polska? Tak."), "Czy to Polska?")

    def test_no_stop_gives_the_paragraph_and_says_so(self):
        self.assertEqual(WP.first_sentence("Brak kropki w tym akapicie\nDruga linia."), ("Brak kropki w tym akapicie", "paragraph"))
        self.assertEqual(WP.first_sentence(""), ("", "paragraph"))

    def test_text_is_kept_verbatim_including_pronunciation(self):
        s = "Łódź (wym. [wut͡ɕ]) – miasto w Polsce. Kolejne."
        self.assertEqual(self.cut(s), "Łódź (wym. [wut͡ɕ]) – miasto w Polsce.")


if __name__ == "__main__":
    unittest.main()
