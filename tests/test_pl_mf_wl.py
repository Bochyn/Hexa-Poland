import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from pipeline.sources import pl_mf_wl as wl


def _nip(base9: str) -> str:
    s = sum(int(c) * w for c, w in zip(base9, (6, 5, 7, 2, 3, 4, 5, 6, 7))) % 11
    return base9 + str(s)


TOWNS = [
    {"name": "Płock", "gmina": "1462011", "powiat": "1462"},
    {"name": "Bielsko-Biała", "gmina": "2461011", "powiat": "2461"},
    {"name": "Kędzierzyn-Koźle", "gmina": "1606053", "powiat": "1606"},
    {"name": "Warszawa", "gmina": "1465011", "powiat": "1465"},
    {"name": "Brzeziny", "gmina": "1001011", "powiat": "1001"},
    {"name": "Brzeziny", "gmina": "1002011", "powiat": "1002"},
]


class Nips(unittest.TestCase):
    def test_checksum(self):
        self.assertTrue(wl.nip_valid("7740001454"))
        self.assertFalse(wl.nip_valid("7740001455"))
        self.assertFalse(wl.nip_valid("774000145"))

    def test_order_skips_person_names_and_is_stable(self):
        a, b, c, d, e = (_nip(f"12345678{k}") for k in range(5))
        rows = [
            {"nip": a, "tax_due": 0},
            {"nip": b, "tax_due": 10},
            {"nip": c, "tax_due": 500},
            {"nip": d, "tax_due": 9999, "person_name": True},
            {"nip": b, "tax_due": 10},
            {"nip": "1234567890", "tax_due": 1e9},
            {"nip": e, "tax_due": None},
        ]
        order = wl.ordered_nips(rows)
        self.assertEqual(order, [c, b] + sorted([a, e]))
        self.assertEqual(order, wl.ordered_nips(list(reversed(rows))))

    def test_batches(self):
        nips = [str(i) for i in range(65)]
        bs = wl.batches(nips)
        self.assertEqual([len(b) for b in bs], [30, 30, 5])
        self.assertEqual(wl.batch_file(7), "batches/0007.json")
        self.assertEqual(wl.batch_url(["1", "2"]), f"{wl.API}/1,2?date={wl.DATE_PARAM}")


class Quota(unittest.TestCase):
    def test_seed_only_on_seed_date(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "q.json"
            self.assertEqual(wl.read_quota(p, wl.SEED_DATE)["used"], wl.SEED_USED)
            self.assertEqual(wl.read_quota(p, "2026-11-29")["used"], 0)

    def test_limit_and_reset(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "q.json"
            wl.write_quota(p, {"date": "2026-11-29", "used": wl.LIMIT_PER_DAY})
            q = wl.read_quota(p, "2026-11-29")
            self.assertEqual(wl.requests_left(q), 0)
            self.assertEqual(wl.requests_left(wl.read_quota(p, "2026-11-30")), wl.USABLE_PER_DAY)
            wl.write_quota(p, {"date": "2026-11-29", "used": wl.USABLE_PER_DAY})
            self.assertEqual(wl.requests_left(wl.read_quota(p, "2026-11-29")), 0)


class Addresses(unittest.TestCase):
    def check(self, text, postal, city, locality=None):
        a = wl.parse_address(text)
        self.assertEqual((a["postal"], a["city"], a["locality"]), (postal, city, locality), text)

    def test_parse(self):
        self.check("CHEMIKÓW 7, 09-411 PŁOCK", "09-411", "PŁOCK")
        self.check("UL. MARSZAŁKOWSKA 12/3, 00-001 WARSZAWA", "00-001", "WARSZAWA")
        self.check("AL. JEROZOLIMSKIE 100 LOK. 5, 00-807 WARSZAWA", "00-807", "WARSZAWA")
        self.check("PLEWISKA, UL. POZNAŃSKA 1, 62-064 PLEWISKA", "62-064", "PLEWISKA")
        self.check("KAJETANY, UL. POLNA 5, 05-830 NADARZYN", "05-830", "NADARZYN", "KAJETANY")
        self.check("UL. 3 MAJA 4, 43-300 BIELSKO-BIAŁA", "43-300", "BIELSKO-BIAŁA")
        self.check("PLAC GRUNWALDZKI 1 43-300 KĘDZIERZYN-KOŹLE", "43-300", "KĘDZIERZYN-KOŹLE")
        self.assertIsNone(wl.parse_address("BRAK ADRESU"))
        self.assertIsNone(wl.parse_address(None))

    def test_match_by_name(self):
        idx = wl.town_index(TOWNS)
        m = lambda t: wl.match_town(wl.parse_address(t), idx)
        self.assertEqual(m("CHEMIKÓW 7, 09-411 PŁOCK")["powiat"], "1462")
        self.assertEqual(m("UL. X 1, 43-300 BIELSKO - BIAŁA")["gmina"], "2461011")
        self.assertEqual(m("UL. X 1, 47-200 KĘDZIERZYN-KOŹLE")["powiat"], "1606")
        self.assertEqual(m("UL. X 12/3, 00-001 WARSZAWA")["powiat"], "1465")

    def test_ambiguous_or_unknown_name_does_not_resolve(self):
        idx = wl.town_index(TOWNS)
        self.assertIsNone(wl.match_town(wl.parse_address("UL. X 1, 95-060 BRZEZINY"), idx))
        self.assertIsNone(wl.match_town(wl.parse_address("PLEWISKA, UL. X 1, 62-064 PLEWISKA"), idx))
        self.assertIsNone(wl.match_town(wl.parse_address("KAJETANY, UL. X 1, 09-411 PŁOCK"), idx))

    def test_geocode_query(self):
        q = lambda t: wl.geocode_query(wl.parse_address(t))
        self.assertEqual(q("CHEMIKÓW 7, 09-411 PŁOCK"), "PŁOCK, CHEMIKÓW 7")
        self.assertEqual(q("UL. SOKOŁOWSKA 32/4, 05-806 SOKOŁÓW"), "SOKOŁÓW, UL. SOKOŁOWSKA 32")
        self.assertEqual(q("UL. WYZWOLENIA 34/36, 05-080 DOPIEWO"), "DOPIEWO, UL. WYZWOLENIA 34")
        self.assertEqual(q("ZAKRZEWO 32, 84-223 ZAKRZEWO"), "ZAKRZEWO 32")
        self.assertEqual(q("KAJETANY, UL. POLNA 5, 05-830 NADARZYN"), "KAJETANY, UL. POLNA 5")
        self.assertEqual(q("WĘDKOWY B/N, 05-080 WĘDKOWY"), "WĘDKOWY")

    def test_pick_teryt(self):
        hit = lambda teryt, code: {"teryt": teryt, "code": code}
        r = lambda *h: {"results": {str(i): x for i, x in enumerate(h)}}
        self.assertEqual(wl.pick_teryt(r(hit("142104", "05-806")), "05-806"), ("142104", None))
        self.assertEqual(wl.pick_teryt(r(hit("221506", "84-223"), hit("022002", "55-110")), "84-223"), ("221506", None))
        self.assertIsNone(wl.pick_teryt(r(hit("221506", "84-223"), hit("022002", "55-110")), "99-999")[0])
        self.assertIsNone(wl.pick_teryt({"results": None}, "05-806")[0])

    def test_pick_locality(self):
        c = lambda city, teryt: {"city": city, "teryt": teryt}
        r = lambda *h: {"results": {str(i): x for i, x in enumerate(h)}}
        self.assertEqual(wl.pick_locality(r(c("Duchnice", "143206")), "DUCHNICE"), ("143206", None))
        self.assertEqual(wl.pick_locality(r(c("Duchnice", "143206"), c("Duchnice", "143206")), "Duchnice"), ("143206", None))
        self.assertIsNone(wl.pick_locality(r(c("Kłoda", "1"), c("Kłoda", "2")), "Kłoda")[0])
        self.assertEqual(wl.pick_locality(r(c("Kłoda", "1"), c("Kłodawa", "2")), "Kłoda"), ("1", None))
        self.assertIsNone(wl.pick_locality({"results": None}, "Kłoda")[0])

    def test_place_query_only_for_an_empty_reply(self):
        self.assertTrue(wl.needs_place_query({"results": None}))
        self.assertTrue(wl.needs_place_query({}))
        self.assertFalse(wl.needs_place_query(None))
        self.assertFalse(wl.needs_place_query({"results": {"1": {"teryt": "1"}}}))
        addr = wl.parse_address("OŻAROWSKA 40/42, 05-850 DUCHNICE")
        self.assertEqual(wl.locality_query(addr), "DUCHNICE")

    def test_foreign_seat(self):
        idx = wl.town_index(TOWNS)
        for a in ("AVENUE KLÉBER 38, 75116 PARYŻ", "SATAMARADANKATU 5, FI-00020 HELSINKI", "BOULEVARD ROYAL 55, L-2449 LUXEMBOURG",
                  "DA VINCILAAN 1, 1930 ZAVENTEM", "INTERNATIONAL AIRPORT TERMINAL 2 P.O. BOX/353, DUBAI"):
            self.assertTrue(wl.foreign_seat(a, idx), a)
        self.assertFalse(wl.foreign_seat("UL. DŁUGA 5, 09-400 PŁOCK", idx))
        self.assertFalse(wl.foreign_seat("UL. DŁUGA 5, PŁOCK", idx))
        self.assertFalse(wl.foreign_seat(None, idx))

    def test_seat_address_prefers_residence(self):
        self.assertEqual(wl.seat_address({"residenceAddress": "A", "workingAddress": "B"}), ("A", "residence"))
        self.assertEqual(wl.seat_address({"residenceAddress": None, "workingAddress": "B"}), ("B", "working"))
        self.assertEqual(wl.seat_address({}), (None, None))

    def test_reply_shape(self):
        reply = {"result": {"entries": [{"subjects": [{"nip": "1"}]}, {"subjects": []}, {"subjects": [{"nip": "2"}]}]}}
        self.assertEqual([s["nip"] for s in wl._subjects(reply)], ["1", "2"])


def _nips(n: int) -> list[str]:
    out, k = [], 0
    while len(out) < n:
        k += 1
        base = f"{k:09d}"
        s = sum(int(c) * w for c, w in zip(base, (6, 5, 7, 2, 3, 4, 5, 6, 7))) % 11
        if s != 10:
            out.append(base + str(s))
    return out


GOOD = json.dumps({"result": {"entries": []}})


class FetchQuota(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raw = Path(self._tmp.name)
        (self.raw / "batches").mkdir()
        self.src = wl.PlMfWl()
        self.rows = [{"nip": n, "tax_due": 1000 - i} for i, n in enumerate(_nips(30 * 8))]
        self.requested: list[str] = []
        self.today = ["2026-11-29"]
        self.qpath = self.raw / wl.QUOTA_FILE
        self.script = {}
        self.discarded: list[str] = []
        self.seen: list[dict] = []
        for target, new in (
            (mock.patch.object(wl.PlMfWl, "raw_dir", new=property(lambda s: self.raw)), None),
            (mock.patch.object(wl.PlMfWl, "offline", new=property(lambda s: False)), None),
            (mock.patch.object(wl.PlMfWl, "_taxpayers", lambda s: self.rows), None),
            (mock.patch.object(wl.PlMfWl, "download", self._download), None),
            (mock.patch.object(wl.PlMfWl, "discard", lambda s, rel: self._discard(rel)), None),
            (mock.patch.object(wl.PlMfWl, "_geocode_pending", lambda s: None), None),
            (mock.patch.object(wl, "warsaw_today", lambda: self.today[0]), None),
        ):
            target.start()
            self.addCleanup(target.stop)

    def _discard(self, rel):
        self.discarded.append(rel)
        (self.raw / rel).unlink(missing_ok=True)

    def _download(self, url, rel, *, force=False, **kw):
        if rel == "api_wykaz.html":
            return self.raw / rel
        self.seen.append(self.quota())
        self.requested.append(rel)
        out = self.script.get(len(self.requested), GOOD)
        if isinstance(out, Exception):
            raise out
        (self.raw / rel).write_text(out)
        return self.raw / rel

    def quota(self):
        return json.loads(self.qpath.read_text())

    def run_fetch(self, **kw):
        with mock.patch("builtins.print"):
            self.src.fetch(**kw)

    def http(self, code, body=""):
        return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(body.encode()))

    def test_stops_at_usable_and_resumes_from_cache(self):
        wl.write_quota(self.qpath, {"date": "2026-11-29", "used": 90})
        self.run_fetch()
        self.assertEqual(len(self.requested), wl.USABLE_PER_DAY - 90)
        self.assertEqual([q["used"] for q in self.seen], [91, 92, 93, 94, 95])
        self.assertEqual(self.quota()["used"], wl.USABLE_PER_DAY)
        self.today[0] = "2026-11-30"
        first = list(self.requested)
        self.run_fetch()
        self.assertEqual(len(self.requested), len(first) + 3)
        self.assertEqual(self.requested[len(first):], [wl.batch_file(i) for i in range(5, 8)])

    def test_limit_status_sets_limit_and_stops_without_raising(self):
        wl.write_quota(self.qpath, {"date": "2026-11-29", "used": 0})
        self.script = {2: self.http(429)}
        self.run_fetch()
        self.assertEqual(self.requested, [wl.batch_file(0), wl.batch_file(1)])
        self.assertEqual(self.quota()["used"], wl.LIMIT_PER_DAY)
        self.assertEqual(self.discarded, [wl.batch_file(1)])

    def test_limit_in_body_stops_too(self):
        wl.write_quota(self.qpath, {"date": "2026-11-29", "used": 0})
        self.script = {1: self.http(500, "Przekroczono limit zapytan")}
        self.run_fetch()
        self.assertEqual(self.quota()["used"], wl.LIMIT_PER_DAY)

    def test_failed_download_books_retries(self):
        wl.write_quota(self.qpath, {"date": "2026-11-29", "used": 0})
        self.script = {1: urllib.error.URLError("timeout")}
        with self.assertRaises(urllib.error.URLError):
            self.run_fetch()
        self.assertEqual(self.quota()["used"], wl.RETRY_ATTEMPTS)

    def test_discard_spares_a_good_file_under_force(self):
        wl.write_quota(self.qpath, {"date": "2026-11-29", "used": 0})
        bad = self.raw / wl.batch_file(0)
        bad.write_text("{}")
        self.script = {1: self.http(429)}
        self.run_fetch(force=True)
        self.assertEqual(self.discarded, [])
        self.assertTrue(bad.exists())

    def test_force_skips_valid_batches(self):
        wl.write_quota(self.qpath, {"date": "2026-11-29", "used": 0})
        (self.raw / wl.batch_file(0)).write_text(GOOD)
        self.run_fetch(force=True)
        self.assertNotIn(wl.batch_file(0), self.requested)
        self.assertEqual((self.raw / wl.batch_file(0)).read_text(), GOOD)

    def test_midnight_starts_a_new_count(self):
        wl.write_quota(self.qpath, {"date": "2026-11-29", "used": wl.USABLE_PER_DAY - 1})
        orig = self._download

        def crossing(url, rel, **kw):
            out = orig(url, rel, **kw)
            if rel.startswith("batches/"):
                self.today[0] = "2026-11-30"
            return out

        with mock.patch.object(wl.PlMfWl, "download", lambda s, url, rel, **kw: crossing(url, rel, **kw)):
            self.run_fetch()
        self.assertEqual(len(self.requested), 8)
        self.assertEqual([(q["date"], q["used"]) for q in self.seen],
                         [("2026-11-29", 95)] + [("2026-11-30", k) for k in range(1, 8)])
        self.assertEqual(self.quota()["date"], "2026-11-30")


class ProcessPending(unittest.TestCase):
    def test_unfetched_geocode_is_pending_not_done(self):
        nips = _nips(2)
        taxpayers = [{"nip": n, "tax_due": 10} for n in nips]
        reply = {"result": {"entries": [{"subjects": [
            {"nip": nips[0], "name": "A", "residenceAddress": "UL. X 1, 09-411 PŁOCK"},
            {"nip": nips[1], "name": "B", "residenceAddress": "UL. X 1, 99-999 NIGDZIE"}]}]}}
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d)
            (raw / "batches").mkdir()
            (raw / wl.batch_file(0)).write_text(json.dumps(reply))
            interim = {"pl_towns": {"towns": TOWNS}, "pl_prg": {"counties": []}}
            with mock.patch.object(wl.PlMfWl, "raw_dir", new=property(lambda s: raw)), \
                    mock.patch.object(wl.PlMfWl, "_taxpayers", lambda s: taxpayers), \
                    mock.patch.object(wl, "load_interim", lambda n: interim[n]):
                out = wl.PlMfWl().process()
        self.assertEqual(list(out["entities"]), [nips[0]])
        self.assertEqual(out["progress"]["geocode_pending"], 1)
        self.assertEqual(out["progress"]["nips_done"], 1)
        self.assertEqual(out["progress"]["nips_total"], 2)
        self.assertNotIn(nips[1], out["not_found"])

    def test_process_new_rules(self):
        nips = _nips(4)
        taxpayers = [{"nip": n, "tax_due": 10} for n in nips]
        addrs = ["AVENUE KLÉBER 38, 75116 PARYŻ", "UL. X 1, 05-850 DUCHNICE",
                 "UL. X 1, 67-300 WIECHLICE", "UL. X 3, PŁOCK"]
        reply = {"result": {"entries": [{"subjects": [
            {"nip": n, "name": "A", "residenceAddress": a} for n, a in zip(nips, addrs)]}]}}
        place = lambda *g: {"results": {str(i): {"city": c, "teryt": t} for i, (c, t) in enumerate(g)}}
        geo = {"DUCHNICE, UL. X 1": {"results": None}, "DUCHNICE": place(("Duchnice", "143206")),
               "WIECHLICE, UL. X 1": {"results": None},
               "WIECHLICE": place(("Wiechlice", "081007"), ("Wiechlice", "999999"))}
        prg = {"counties": [{"geoid": "1432063", "powiat": "1432"}]}
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d)
            (raw / "batches").mkdir()
            (raw / "geocode").mkdir()
            (raw / wl.batch_file(0)).write_text(json.dumps(reply))
            for q, r in geo.items():
                (raw / wl.geocode_file(q)).write_text(json.dumps(r))
            interim = {"pl_towns": {"towns": TOWNS}, "pl_prg": prg}
            with mock.patch.object(wl.PlMfWl, "raw_dir", new=property(lambda s: raw)), \
                    mock.patch.object(wl.PlMfWl, "_taxpayers", lambda s: taxpayers), \
                    mock.patch.object(wl, "load_interim", lambda n: interim[n]):
                e = wl.PlMfWl().process()["entities"]
        self.assertEqual(e[nips[0]]["reason"], "seat outside Poland")
        self.assertEqual((e[nips[1]]["method"], e[nips[1]]["teryt_gmina"]), ("geocoder_place", "1432063"))
        self.assertEqual(e[nips[2]]["reason"], "place name exists in several gminas")
        self.assertEqual(e[nips[3]]["reason"], "no postal code in the address")


if __name__ == "__main__":
    unittest.main()
