import unittest

from pipeline.core.paths import RAW
from pipeline.sources import pl_sp_spolki as S


def res(i, date):
    return {"id": str(i), "attributes": {"data_date": date, "download_url": f"https://x/{i}"}}


class ParseTest(unittest.TestCase):
    def test_newest_resource_by_data_date_not_by_order(self):
        got = S.newest({"data": [res(1, "2025-12-31"), res(3, "2026-09-30"), res(2, "2026-06-30")]})
        self.assertEqual((got["id"], got["data_date"]), ("3", "2026-09-30"))

    def test_nip_digits_dedupe_and_skips(self):
        rows = [
            {"A": "Lp.", "B": "NIP", "C": "Nazwa Spółki"},
            {"B": "899-232-12-94", "C": "AMW INVEST Sp. z o.o.", "E": "aktywna", "F": "100"},
            {"B": "8992321294", "C": "second row, other organ", "F": "50"},
            {"B": "brak", "C": "No NIP"},
        ]
        got = S.parse(rows)
        self.assertEqual(got, [{"nip": "8992321294", "name": "AMW INVEST Sp. z o.o.", "status": "aktywna", "share_pct": 100}])


@unittest.skipUnless((RAW / "pl_sp_spolki" / S.LISTING).exists(), "needs the cached list")
class DataTest(unittest.TestCase):
    def test_real_list(self):
        out = S.PlSpSpolki().process()
        self.assertGreater(len(out["companies"]), 300)
        self.assertTrue(all(len(c["nip"]) == 10 for c in out["companies"]))


if __name__ == "__main__":
    unittest.main()
