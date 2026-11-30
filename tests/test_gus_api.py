import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from pipeline.core import fetch, gus_api


class FakeSource:
    id = "fake"

    def __init__(self, responder):
        self.responder = responder
        self.calls = []

    def download(self, url, rel_path, *, force=False, headers=None, expect_binary=False):
        dest = fetch.RAW / self.id / rel_path
        if dest.exists() and not force:
            return dest
        self.calls.append((url, headers))
        body = self.responder(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(body))
        return dest


def http_error(code, headers=None):
    return urllib.error.HTTPError("u", code, "x", headers or {}, io.BytesIO(b""))


class GusApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {k: v for k, v in os.environ.items() if k not in ("BDL_BUDGET", "GUS_BDL_KEY")}
        for p in (mock.patch.object(fetch, "RAW", Path(self.tmp.name)), mock.patch.dict(os.environ, env, clear=True)):
            p.start()
            self.addCleanup(p.stop)

    def _calls(self):
        return json.loads((Path(self.tmp.name) / ".bdl_calls.json").read_text())["calls"]

    def test_dbw_pages_until_short_page(self):
        def responder(url):
            page = int(url.split("numer-strony=")[1].split("&")[0])
            return {"data": [{"n": page * 5000 + i} for i in range(5000 if page == 0 else 3)]}

        src = FakeSource(responder)
        rows = gus_api.dbw_rows(src, 307, 485, 2025)
        self.assertEqual(len(rows), 5003)
        self.assertEqual(len(src.calls), 2)
        self.assertIn("id-zmienna=307&id-przekroj=485&id-rok=2025&id-okres=282&ile-na-stronie=5000&numer-strony=0", src.calls[0][0])
        self.assertTrue(src.calls[0][0].startswith("https://api-dbw.stat.gov.pl/api/variable/variable-data-section?"))
        self.assertEqual(len(gus_api.dbw_rows(src, 307, 485, 2025)), 5003)
        self.assertEqual(len(src.calls), 2)

    def test_dbw_exact_full_page_asks_for_next(self):
        src = FakeSource(lambda url: {"data": [{}] * 5000 if "numer-strony=0" in url else []})
        self.assertEqual(len(gus_api.dbw_rows(src, 1, 2, 2020)), 5000)
        self.assertEqual(len(src.calls), 2)

    def _bdl_responder(self, total):
        def responder(url):
            page = int(url.split("page=")[-1].split("&")[0])
            n = max(0, min(100, total - page * 100))
            return {"totalRecords": total, "page": page, "pageSize": 100, "results": [{"id": str(page * 100 + i)} for i in range(n)]}

        return responder

    def test_bdl_pages_counts_calls_and_sends_key(self):
        os.environ["GUS_BDL_KEY"] = "secret-key"
        src = FakeSource(self._bdl_responder(250))
        rows = gus_api.bdl_rows(src, 72305, 6, 2025)
        self.assertEqual(len(rows), 250)
        self.assertEqual(self._calls(), 3)
        url, headers = src.calls[0]
        self.assertTrue(url.startswith("https://bdl.stat.gov.pl/api/v1/data/by-variable/72305?"))
        for part in ("unit-level=6", "year=2025", "page-size=100", "page=0", "format=json"):
            self.assertIn(part, url)
        self.assertEqual(headers, {"X-ClientId": "secret-key"})
        self.assertNotIn("secret-key", url)

    def test_bdl_no_key_no_header_and_cache_hits_are_not_counted(self):
        src = FakeSource(self._bdl_responder(150))
        gus_api.bdl_rows(src, 1, 6, 2021)
        self.assertIsNone(src.calls[0][1])
        self.assertEqual(self._calls(), 2)
        gus_api.bdl_rows(src, 1, 6, 2021)
        self.assertEqual(self._calls(), 2)
        self.assertEqual(len(src.calls), 2)

    def test_budget_is_hard_and_env_can_raise_it_to_300(self):
        self.assertEqual(gus_api.budget(), 120)
        os.environ["BDL_BUDGET"] = "250"
        self.assertEqual(gus_api.budget(), 250)
        os.environ["BDL_BUDGET"] = "9999"
        self.assertEqual(gus_api.budget(), 300)
        os.environ["BDL_BUDGET"] = "5"
        src = FakeSource(self._bdl_responder(1000))
        with self.assertRaises(gus_api.BdlBudgetExceeded):
            gus_api.bdl_rows(src, 1, 6, 2021)
        self.assertEqual(len(src.calls), 5)
        self.assertEqual(self._calls(), 5)

    def test_429_raises_with_retry_after_and_stops_further_calls(self):
        def responder(url):
            raise http_error(429, {"Retry-After": "31141 sek"})

        src = FakeSource(responder)
        with self.assertRaises(gus_api.BdlRateLimited) as cm:
            gus_api.bdl_rows(src, 1, 6, 2021)
        self.assertEqual(cm.exception.retry_after, 31141)
        self.assertEqual(self._calls(), 1)
        with self.assertRaises(gus_api.BdlRateLimited):
            gus_api.bdl_rows(src, 2, 6, 2021)
        self.assertEqual(len(src.calls), 1)

    def test_other_http_errors_pass_through(self):
        def responder(url):
            raise http_error(404)

        with self.assertRaises(urllib.error.HTTPError):
            gus_api.bdl_rows(FakeSource(responder), 1, 6, 2021)


if __name__ == "__main__":
    unittest.main()
