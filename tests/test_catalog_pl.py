import json
import unittest

from pipeline.build.catalog import SOURCE_TEXTS_PL
from pipeline.core.paths import WEB_DATA
from pipeline.sources import BY_ID, SOURCES

FILE = WEB_DATA / "sources.json"


class TextsTest(unittest.TestCase):
    def test_pl_clc_attribution_is_the_gios_wording_verbatim(self):
        self.assertEqual(SOURCE_TEXTS_PL["pl_clc"]["attribution_pl"], BY_ID["pl_clc"].info.attribution)

    def test_unesco_source_is_cc_by_sa_as_the_source_info_says(self):
        self.assertEqual(BY_ID["unesco"].info.license, "CC BY-SA 4.0")

    def test_every_registered_source_has_polish_title_and_description(self):
        missing = [s.id for s in SOURCES if not SOURCE_TEXTS_PL.get(s.id, {}).get("title_pl")
                   or not SOURCE_TEXTS_PL[s.id].get("description_pl")]
        self.assertEqual(missing, [])

    def test_every_registered_source_has_a_polish_publisher(self):
        from pipeline.build.catalog import PUBLISHER_PL
        self.assertEqual([s.id for s in SOURCES if not PUBLISHER_PL.get(s.id, "").strip()], [])
        self.assertEqual(PUBLISHER_PL["pl_gus_ludnosc"], "Główny Urząd Statystyczny")
        self.assertEqual(PUBLISHER_PL["pl_fua"], "Komisja Europejska, Eurostat")


@unittest.skipUnless(FILE.exists(), "run: pipeline build catalog --offline")
class DataTest(unittest.TestCase):
    def test_every_source_has_non_empty_title_pl_and_description_pl(self):
        rows = json.loads(FILE.read_text(encoding="utf-8"))
        self.assertTrue(rows)
        for row in rows:
            with self.subTest(source=row["id"]):
                self.assertTrue(row["title_pl"].strip())
                self.assertTrue(row["description_pl"].strip())

    def test_every_source_has_publisher_pl(self):
        for row in json.loads(FILE.read_text(encoding="utf-8")):
            with self.subTest(source=row["id"]):
                self.assertTrue(row["publisher_pl"].strip())

    def test_unesco_source_is_cc_by_sa_and_says_the_shared_fields_stay_share_alike(self):
        rows = {r["id"]: r for r in json.loads(FILE.read_text(encoding="utf-8"))}
        row = rows["unesco"]
        self.assertEqual(row["license"], "CC BY-SA 4.0")
        self.assertEqual(row["license_pl"], "CC BY-SA 4.0")
        self.assertIn("share-alike", row["attribution"])
        self.assertIn("udostępnian", row["attribution_pl"])
        self.assertIn("CC BY-SA 4.0", row["attribution_pl"])


if __name__ == "__main__":
    unittest.main()
