import json
import unittest

from pipeline.build.disasters import PSP_TYPES, national, psp_rows
from pipeline.core.paths import WEB_DATA
from pipeline.sources.pl_psp import WEATHER

FILE = WEB_DATA / "disasters.json"
TYPE_IDS = [t[0] for t in PSP_TYPES]


class TypesTest(unittest.TestCase):
    def test_weather_flags_are_the_four_categories_the_source_sums(self):
        self.assertEqual(sorted(t[1] for t in PSP_TYPES if t[3]), sorted(WEATHER))

    def test_every_psp_category_is_mapped_once(self):
        self.assertEqual(len({t[1] for t in PSP_TYPES}), 14)


class RowsTest(unittest.TestCase):
    def cell(self, **over):
        values = {t[1]: 0 for t in PSP_TYPES}
        values.update({"OGÓŁEM": 10, **over})
        return values

    def test_weather_is_the_sum_of_the_flagged_types(self):
        rows = psp_rows({"0201011": {"2024": self.cell(**{"Przybory wód": 715, "Opady deszczu": 5})}}, ["0201011"])
        r = rows[0]
        self.assertEqual(r[0:2], ["0201011", 2024])
        self.assertEqual(r[TYPE_IDS.index("water") + 3], 715)
        self.assertEqual(r[-1], 720)

    def test_weather_is_null_when_a_weather_type_is_null(self):
        values = self.cell()
        values["Silne wiatry"] = None
        r = psp_rows({"0201011": {"2024": values}}, ["0201011"])[0]
        self.assertIsNone(r[-1])
        self.assertEqual(r[TYPE_IDS.index("road") + 3], 0)

    def test_gmina_absent_from_a_year_is_null_not_zero(self):
        rows = psp_rows({"0201011": {"2024": self.cell(), "2025": None}}, ["0201011"])
        self.assertEqual(rows[1][1], 2025)
        self.assertTrue(all(v is None for v in rows[1][2:]))

    def test_gmina_not_in_world_fails(self):
        with self.assertRaises(ValueError):
            psp_rows({"9999999": {"2024": self.cell(), "2025": self.cell()}}, ["0201011"])

    def test_national_skips_null_cells_and_counts_reporting_gminas(self):
        rows = psp_rows({"0201011": {"2024": self.cell(**{"Przybory wód": 3}), "2025": None},
                         "0201022": {"2024": self.cell(**{"Przybory wód": 4}), "2025": self.cell()}},
                        ["0201011", "0201022"])
        nat = national(rows)
        self.assertEqual(nat["2024"]["gminas"], 2)
        self.assertEqual(nat["2024"]["by_type"]["water"], 7)
        self.assertEqual(nat["2025"]["gminas"], 1)


@unittest.skipUnless(FILE.exists(), "run: pipeline build disasters")
class FileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(FILE.read_text())
        cols = cls.doc["psp"]["counties"]["columns"]
        cls.rows = {(r[0], r[1]): r for r in cls.doc["psp"]["counties"]["rows"]}
        cls.cols = cols

    def test_bielsko_biala_2024_rising_water_is_715(self):
        r = self.rows[("2461011", 2024)]
        self.assertEqual(r[self.cols.index("water")], 715)

    def test_one_row_per_gmina_and_year(self):
        geoids = {g for g, _ in self.rows}
        self.assertEqual(len(self.rows), 2 * len(geoids))

    def test_imgw_2024_flood_in_dolnoslaskie_and_opolskie(self):
        states = self.doc["imgw"]["states"]
        self.assertGreater(states["02"]["2024"]["total"], 0)
        self.assertGreater(states["16"]["2024"]["total"], 0)


def pl_gaps(node, path="$"):
    gaps = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k.endswith("_pl"):
                items = v.values() if isinstance(v, dict) else v if isinstance(v, list) else [v]
                if any(not isinstance(x, str) or not x.strip() for x in items):
                    gaps.append(f"{path}.{k}")
            else:
                gaps += pl_gaps(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            gaps += pl_gaps(v, f"{path}[{i}]")
    return gaps


@unittest.skipUnless((WEB_DATA / "disasters.json").exists(), "run: pipeline build disasters")
class PlFilledTest(unittest.TestCase):
    def test_every_pl_field_is_filled(self):
        self.assertEqual(pl_gaps(json.loads((WEB_DATA / "disasters.json").read_text())), [])
