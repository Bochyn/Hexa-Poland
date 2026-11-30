import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import club_logos as B
from pipeline.build import logos as L
from pipeline.core.paths import WEB_DATA
from pipeline.sources import pl_club_logos as S


def claim(value, rank="normal", **qualifiers):
    return {"mainsnak": {"datavalue": {"value": value}}, "rank": rank, "qualifiers": qualifiers}


class ItemTests(unittest.TestCase):
    def test_the_logo_is_a_live_statement_preferred_rank_first_then_an_svg(self):
        item = {"claims": {"P154": [claim("Old crest.png", P582=[{}]), claim("Crest.png"), claim("Crest.svg"),
                                    claim("Wrong.svg", rank="deprecated"), claim("Chosen.png", rank="preferred")]}}
        self.assertEqual(S.item_logos(item), ["Chosen.png", "Crest.svg", "Crest.png"])
        self.assertEqual(S.item_logos({"claims": {}}), [])

    def test_websites_drop_deprecated_ended_and_non_http_values(self):
        item = {"claims": {"P856": [claim("https://www.klub.example/aktualnosci"), claim("http://klub.example"),
                                    claim("ftp://klub.example"), claim("https://stary.example/", rank="deprecated"),
                                    claim("https://dawny.example/", P582=[{}]), claim("https://oficjalna.example/", rank="preferred")]}}
        self.assertEqual(S.item_sites(item), ["https://oficjalna.example/", "http://klub.example", "https://www.klub.example/aktualnosci"])

    def test_the_request_asks_for_claims_only(self):
        url = S.entities_url(["Q1", "Q2"])
        self.assertIn("action=wbgetentities", url)
        self.assertIn("props=claims", url)
        self.assertIn("ids=Q1%7CQ2", url)


class OwnSiteTests(unittest.TestCase):
    def test_the_title_has_to_hold_every_word_of_the_name(self):
        self.assertTrue(S.title_names("<title>JKH GKS Jastrzębie – oficjalna strona</title>", "GKS Jastrzębie"))
        self.assertTrue(S.title_names("<TITLE>\n Aluron CMC Warta Zawiercie </TITLE>", "Warta Zawiercie"))
        self.assertFalse(S.title_names("<title>Kasyno bez depozytu 2026</title>", "GKS Jastrzębie"))
        self.assertFalse(S.title_names("<title>Jastrzębie-Zdrój: portal miasta</title>", "GKS Jastrzębie"))
        self.assertFalse(S.title_names("<p>no title</p>", "GKS Jastrzębie"))
        self.assertFalse(S.title_names("<title>KS II</title>", "KS II"))

    def test_a_named_file_has_to_be_on_the_home_page(self):
        page = '<img src="/img/herb.png"><a href="/">start</a><img src="/media/herb%20klubu.png">'
        self.assertTrue(S.refers_to(page, "https://klub.example/img/herb.png"))
        self.assertTrue(S.refers_to(page, "https://klub.example/media/herb%20klubu.png"))
        self.assertFalse(S.refers_to(page, "https://klub.example/img/inny.png"))
        self.assertFalse(S.refers_to(page, "https://klub.example/"))

    def test_a_site_that_names_the_club_only_in_its_title_is_accepted_and_one_that_does_not_is_left_unverified(self):
        entry = {"origin": "website", "file": "websites/jkh.example/a.png", "site_match": None, "doubt": "name"}
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "websites" / "jkh.example"
            home.mkdir(parents=True)
            src = S.PlClubLogos()
            with mock.patch.object(S.PlClubLogos, "raw_dir", Path(tmp)), mock.patch.object(src, "_website", lambda site, name: (dict(entry), "")):
                (home / "index.html").write_text("<title>JKH GKS Jastrzębie</title>", encoding="utf-8")
                got, _ = src._club_site("https://jkh.example/", "GKS Jastrzębie")
                self.assertEqual(got["site_match"], "title")
                self.assertNotIn("doubt", got)
                (home / "index.html").write_text("<title>Domena na sprzedaż</title>", encoding="utf-8")
                got, _ = src._club_site("https://jkh.example/", "GKS Jastrzębie")
                self.assertIsNone(got["site_match"])
        self.assertIsNone(S.PlClubLogos()._identified("https://jkh.example/", "<p>NIP 1234567890</p>", None, None))


class CommonsCacheTests(unittest.TestCase):
    def test_each_file_description_has_its_own_cached_request(self):
        src = S.PlClubLogos()
        src._files, src._online = set(), False
        asked = []

        def get(url, rel, **kw):
            asked.append((url, rel))
            return None, {"reason": "not fetched yet", "code": None}
        with mock.patch.object(src, "_get", get):
            src._commons(["Herb B.png", "Herb A.png", "Herb A.png"])
            first = dict(asked)
            asked.clear()
            src._commons(["Herb A.png"])
        self.assertEqual(len(first), 2)
        self.assertTrue(all(url.count("File%3A") == 1 for url in first))
        self.assertEqual(len(set(first.values())), 2)
        (url, rel), = asked
        self.assertEqual(first[url], rel)
        self.assertTrue(rel.startswith("commons_info/"))


class ManualListTests(unittest.TestCase):
    CODES = B.REASONS

    def test_rows_are_read_by_wikidata_id(self):
        doc = {"choices": [{"qid": "Q1", "site": "https://klub.example/", "logo": "https://klub.example/herb.png", "why": "x"},
                           {"qid": "Q2", "commons": "Herb.png", "why": "x"}],
               "rejections": [{"qid": "Q3", "code": "not_club", "reason": "a sponsor", "reason_pl": "sponsor"}]}
        got = S.read_manual(doc, self.CODES)
        self.assertEqual(set(got["choices"]), {"Q1", "Q2"})
        self.assertEqual(got["rejections"]["Q3"]["code"], "not_club")

    def test_a_bad_row_refuses_the_whole_list(self):
        ok = {"qid": "Q1", "site": "https://klub.example/", "why": "x"}
        for bad in ({**ok, "qid": "1"}, {**ok, "site": "http://klub.example/"}, {**ok, "site": "https://10.0.0.1/"}, {**ok, "why": " "},
                    {**ok, "commons": "Herb.png"}, {"qid": "Q1", "commons": "Herb.png", "logo": "https://klub.example/h.png", "why": "x"},
                    {**ok, "logo": "ftp://klub.example/h.png"}):
            with self.assertRaises(ValueError, msg=bad):
                S.read_manual({"choices": [bad]}, self.CODES)
        with self.assertRaises(ValueError):
            S.read_manual({"choices": [ok, dict(ok)]}, self.CODES)
        with self.assertRaises(ValueError):
            S.read_manual({"choices": [ok], "rejections": [{"qid": "Q1", "code": "photo", "reason": "a", "reason_pl": "b"}]}, self.CODES)
        with self.assertRaises(ValueError):
            S.read_manual({"rejections": [{"qid": "Q2", "code": "no_such_code", "reason": "a", "reason_pl": "b"}]}, self.CODES)
        with self.assertRaises(ValueError):
            S.read_manual({"rejections": [{"qid": "Q2", "code": "photo", "reason": "a"}]}, self.CODES)

    def test_the_list_in_the_repository_is_valid_and_names_listed_clubs_only(self):
        manual = S.load_manual()
        listed = set(B.listed_clubs(json.loads((WEB_DATA / "places.json").read_text())))
        self.assertLessEqual(set(manual["choices"]) | set(manual["rejections"]), listed)


class BuildTests(unittest.TestCase):
    def _entry(self, **kw):
        return {"origin": "website", "file": "a.png", "source_url": "https://klub.example/herb.png", "page_url": "https://klub.example/",
                "license": None, "author": None, "kind": "header-img", "name_match": True, "site_match": "name", **kw}

    def _build(self, entries, results):
        places = {"clubs": {"1001": [{"club": q, "venue": "venue:Q9"} for q in entries]}}
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            (web / "places.json").write_text(json.dumps(places))
            (web / "pl_club_logos").mkdir()
            for name in results:
                (web / "pl_club_logos" / name).write_bytes(name.encode())
            seen = {}

            def process(path, **kw):
                seen[path.name] = kw
                return results[path.name]
            write = lambda name, doc: (web / name).write_text(json.dumps(doc))
            with mock.patch.multiple(L, WEB_DATA=web, process_file=process), \
                    mock.patch.multiple(B, WEB_DATA=web, RAW=web, load_interim=lambda _id: {"entries": entries, "names": {q: "Klub" for q in entries}}, write_web=write):
                B.build()
                doc = json.loads((web / "club_logos.json").read_text())
                return doc, seen, B.check(web), sorted(p.name for p in (web / "club_logos").iterdir())

    def test_every_listed_club_ends_in_logos_or_missing_with_a_reason(self):
        png = L.rgba_png(4, 4, bytes([200, 0, 0, 255]) * 16)
        entries = {
            "Q1": self._entry(),
            "Q2": self._entry(file="b.png", site_match=None),
            "Q3": {"origin": None, "code": "not_club", "reason": "Klub: a sponsor", "reason_pl": "Klub: sponsor"},
            "Q4": {"origin": None, "reason": "no Wikidata logo and no website known"},
            "Q5": self._entry(file="c.png", origin="commons", license="CC0", author="A", page_url="https://commons.wikimedia.org/wiki/File:C.png",
                              chosen="manual", relation="own"),
            "Q6": self._entry(file="d.jpg", source_url="https://inny.example/foto.jpg", page_url="https://inny.example/"),
        }
        doc, seen, checks, files = self._build(entries, {"a.png": ("png", png, "", ""), "c.png": ("png", png + b"x", "", ""),
                                                         "d.jpg": (None, None, "photo", "a photograph, not a logo")})
        self.assertEqual(set(doc["logos"]), {"Q1", "Q5"})
        self.assertEqual(doc["logos"]["Q1"]["file"], "club_logos/Q1.png")
        self.assertEqual(doc["logos"]["Q5"]["chosen"], "manual")
        self.assertEqual({q: m["code"] for q, m in doc["missing"].items()},
                         {"Q2": "site_unverified", "Q3": "not_club", "Q4": "no_source", "Q6": "photo"})
        self.assertEqual(doc["missing"]["Q3"]["reason_pl"], "Klub: sponsor")
        self.assertNotIn("b.png", seen)
        self.assertEqual(seen["a.png"]["box"], (B.BOX, B.BOX))
        self.assertEqual(seen["a.png"]["photo"], B.PHOTO_COLOURS)
        self.assertEqual(files, ["Q1.png", "Q5.png"])
        self.assertEqual((doc["max_px"], doc["max_h"]), (B.BOX, B.BOX))
        for code in {m["code"] for m in doc["missing"].values()}:
            self.assertTrue(doc["reasons"][code]["text"] and doc["reasons"][code]["text_pl"])
        for rule in doc["rules"]:
            self.assertTrue(rule["text"].strip() and rule["text_pl"].strip(), rule["id"])
        self.assertEqual([r["id"] for r in doc["rules"]], ["sources", "matching", "choice", "site", "manual", "skips", "processing", "counts"])
        self.assertIn("6 clubs: 1 logos from Wikimedia Commons, 1 from club websites, 4 without a logo", doc["rules"][-1]["text"])
        self.assertEqual([lvl for lvl, _ in checks], ["PASS"])

    def test_the_same_file_on_the_sites_of_two_clubs_is_nobodys_logo(self):
        png = L.rgba_png(4, 4, bytes([0, 0, 200, 255]) * 16)
        entries = {"Q1": self._entry(), "Q2": self._entry(page_url="https://drugi.example/", source_url="https://drugi.example/herb.png")}
        doc, _, _, files = self._build(entries, {"a.png": ("png", png, "", "")})
        self.assertEqual(doc["logos"], {})
        self.assertEqual({m["code"] for m in doc["missing"].values()}, {"generic_shared"})
        self.assertIn("unrelated clubs", doc["missing"]["Q1"]["reason"])
        self.assertEqual(files, [])

    def test_check_fails_on_a_club_that_is_not_covered_and_on_a_stray_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            (web / "club_logos").mkdir()
            (web / "club_logos" / "Q9.png").write_bytes(b"x")
            (web / "places.json").write_text(json.dumps({"clubs": {"1001": [{"club": "Q1", "venue": "venue:Q9"}]}}))
            doc = {"version": 1, "max_bytes": 100, "max_px": 108, "max_h": 108, "rules": [{"id": "a", "text": "a", "text_pl": "a"}],
                   "reasons": {}, "notice": {"text": "n", "text_pl": "n"}, "logos": {}, "missing": {}}
            (web / "club_logos.json").write_text(json.dumps(doc))
            (level, text), = B.check(web)
            self.assertEqual(level, "FAIL")
            self.assertIn("2 problems", text)
            (web / "club_logos.json").unlink()
            self.assertEqual(B.check(web)[0][0], "NOTE")


class BuiltFileTests(unittest.TestCase):
    def test_the_built_file_covers_every_club_and_passes_its_check(self):
        path = WEB_DATA / "club_logos.json"
        if not path.exists():
            self.skipTest("club_logos.json not built")
        doc = json.loads(path.read_text())
        self.assertEqual([lvl for lvl, _ in B.check(WEB_DATA)], ["PASS"])
        self.assertTrue(all(e["page_url"].startswith("https://") and e["source_url"].startswith("https://") for e in doc["logos"].values()))
        self.assertTrue(all(e["license"] for e in doc["logos"].values() if e["origin"] == "commons"))


if __name__ == "__main__":
    unittest.main()
