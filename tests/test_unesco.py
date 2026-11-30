import json
import unittest

from pipeline.core.paths import INTERIM

PATH = INTERIM / "unesco.json"


@unittest.skipUnless(PATH.exists(), "unesco interim not built")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.props = {p["whc_id"]: p for p in json.loads(PATH.read_text())["data"]["properties"]}

    def test_18_properties_with_poland(self):
        self.assertEqual(len(self.props), 18)
        self.assertTrue(all("PL" in p["states"] for p in self.props.values()))

    def test_known_ids_and_components(self):
        self.assertIn("Malbork", self.props[847]["name"])
        self.assertEqual(self.props[31]["inscribed"], 1979)
        self.assertEqual(len(self.props[1053]["components"]), 6)
        self.assertEqual({c["ref"] for c in self.props[31]["components"]}, {"31-001", "31-002"})
