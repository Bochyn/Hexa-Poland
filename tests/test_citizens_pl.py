import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import citizens as C
from pipeline.core.paths import INTERIM, WEB_DATA

SECS = {"A": 10, "B": 1, "C": 20, "D": 1, "E": 3, "F": 10, "G": 12, "H": 5, "I": 3, "J": 2, "K": 3, "L": 2, "M": 5,
        "N": 4, "O": 6, "P": 7, "Q": 5, "R": 1, "S": 0}
WORK = {"total": 100, "sections": SECS}
EDU = {"edu_higher": 30, "edu_secondary": 35, "edu_vocational": 20, "edu_lower_primary": 12, "edu_lower_none": 3}


class LargestRemainderTest(unittest.TestCase):
    def test_sums_exactly_and_deterministic(self):
        for vals in ({"a": 1, "b": 1, "c": 1}, {"a": 0.2, "b": 0.3, "c": 99.5}, {"a": 7, "b": 0, "c": 13}):
            for n in (1, 10, 20):
                self.assertEqual(sum(C.largest_remainder(vals, n).values()), n)
        self.assertEqual(C.largest_remainder({"a": 1, "b": 1, "c": 1}, 1), {"a": 1, "b": 0, "c": 0})
        self.assertEqual(C.largest_remainder({"a": 0, "b": 0}, 10), {"a": 0, "b": 0})


class AgeTest(unittest.TestCase):
    AGE = [10, 10, 10, 20, 20, 20, 5, 5, 5, 5, 5, 5, 4, 4, 4, 3]

    def test_groups_sum_to_population(self):
        r = C.age_row([self.AGE, self.AGE])
        self.assertEqual(r["counts"], {"child": 60, "young": 120, "midlife": 60, "elder": 30})
        self.assertEqual(r["total"], sum(self.AGE) * 2)
        self.assertEqual(sum(r["figures"].values()), 10)

    def test_missing_gmina_makes_the_row_null(self):
        self.assertIsNone(C.age_row([self.AGE, None]))
        self.assertIsNone(C.age_row([]))

    def test_median_is_interpolated_and_flagged(self):
        r = C.age_row([[10] * 15 + [0]])
        self.assertEqual(r["median"], 37.5)
        self.assertTrue(r["median_estimated"])
        r = C.age_row([[0] * 15 + [10]])
        self.assertIsNone(r["median"])


class WorkEducationTest(unittest.TestCase):
    def test_sections_are_grouped(self):
        r = C.work_row(WORK)
        self.assertEqual(r["counts"], {"agriculture": 10, "industry": 25, "construction": 10, "trade_transport": 20,
                                       "knowledge": 12, "public_admin": 6, "education_health": 12, "other_services": 5})
        self.assertEqual(r["total"], 100)
        self.assertEqual(sum(r["figures"].values()), 20)
        self.assertEqual(list(r["counts"]), [g["key"] for g in C.GROUPS["work"]])
        self.assertEqual(r["lower_bound"], [])

    def test_withheld_section_makes_the_group_a_lower_bound(self):
        r = C.work_row({"total": 99, "sections": {**SECS, "B": None}})
        self.assertEqual(r["counts"]["industry"], 24)
        self.assertEqual(r["lower_bound"], ["industry"])

    def test_group_with_all_sections_withheld_makes_row_null(self):
        self.assertIsNone(C.work_row({"total": 9, "sections": {**SECS, "O": None}}))
        self.assertIsNone(C.work_row({}))
        self.assertIsNone(C.work_row(None))

    def test_education_primary_adds_two_variables(self):
        r = C.education_row(EDU)
        self.assertEqual(r["counts"]["primary"], 15)
        self.assertEqual(r["total"], 100)
        self.assertEqual(r["higher_share"], 0.3)
        self.assertNotIn("figures", r)
        self.assertIsNone(C.education_row({**EDU, "edu_higher": None}))


class OriginTest(unittest.TestCase):
    def test_other_gmina_is_the_remainder(self):
        r = C.origin_row({"origin_total": 100, "origin_since_birth": 60, "origin_abroad": 5})
        self.assertEqual(r["counts"], {"since_birth": 60, "other_gmina": 35, "abroad": 5})
        self.assertEqual(r["abroad"], 0.05)
        self.assertIsNone(C.origin_row({}))
        self.assertIsNone(C.origin_row({"origin_total": 100, "origin_since_birth": 99, "origin_abroad": 5}))


class CommuteTest(unittest.TestCase):
    def test_split_is_disjoint_and_sums_to_working_residents(self):
        r = C.commute_row(work_total=1000, out=300, to_core=120, core_applicable=True)
        self.assertEqual(r["counts"], {"own_gmina": 700, "other_gmina": 180, "metro_core": 120})
        self.assertEqual(r["total"], 1000)
        self.assertTrue(r["metro_core_applicable"])
        self.assertEqual(sum(r["figures"].values()), 10)

    def test_no_metro_means_real_zero(self):
        r = C.commute_row(1000, 300, 0, False)
        self.assertEqual(r["counts"]["metro_core"], 0)
        self.assertEqual(r["counts"]["other_gmina"], 300)
        self.assertFalse(r["metro_core_applicable"])

    def test_inconsistent_inputs_are_null(self):
        self.assertIsNone(C.commute_row(None, 300, 0, False))
        self.assertIsNone(C.commute_row(200, 300, 0, False))
        self.assertIsNone(C.commute_row(1000, 300, 400, True))
        self.assertIsNone(C.commute_row(1000, None, 0, False))

    def test_to_core_sums_flows_between_powiats_only(self):
        flows = [["1465011", "1401011", 5], ["1465011", "1465011", 9], ["1402011", "1465011", 7], ["1402021", "1465011", 3],
                 ["1402011", "1403011", 4]]
        self.assertEqual(C.flows_to_core(flows, "1402", "1465"), 10)
        self.assertEqual(C.flows_to_core(flows, "1465", "1465"), 0)


class SpecialistsTest(unittest.TestCase):
    def test_over_and_under_and_inapplicable_metro_core(self):
        nat = C.assemble(None, work=C.work_row(WORK), commute=C.commute_row(1000, 300, 120, True))
        city = C.assemble(nat, work=C.work_row({"total": 100, "sections": {**SECS, "J": 40, "K": 20, "C": 1, "B": 0, "D": 0, "E": 0}}),
                          commute=C.commute_row(1000, 300, 0, False))
        sp = city["specialists"]
        self.assertEqual(sp[0]["key"], "knowledge")
        self.assertTrue(any(s["key"] == "industry" and s["ratio"] <= C.SPECIALIST_LOW for s in sp))
        self.assertFalse(any(s["key"] == "metro_core" for s in sp))

    def test_all_rows_null_gives_null_city(self):
        self.assertIsNone(C.assemble(None))


class CheckTest(unittest.TestCase):
    def doc(self):
        nat = C.assemble(None, work=C.work_row(WORK), education=C.education_row(EDU))
        return {"version": 1, "vintage": "x", "year": 2026, "sources": list(C.SOURCES), "figures": dict(C.FIGURES),
                "rows": {n: "x" for n in C.GROUPS}, "rows_pl": {n: "" for n in C.GROUPS}, "groups": C.groups_doc(),
                "national": nat, "cities": {"1465": C.assemble(nat, work=C.work_row(WORK)), "1401": None}}

    def run_check(self, doc, cities=None):
        with tempfile.TemporaryDirectory() as tmp:
            if doc is not None:
                (Path(tmp) / "citizens.json").write_text(json.dumps(doc))
            if cities is not None:
                (Path(tmp) / "cities.json").write_text(json.dumps(cities))
            return C.check(Path(tmp))

    def test_missing_file_is_a_note(self):
        self.assertEqual([lv for lv, _ in self.run_check(None)], ["NOTE"])

    def test_valid(self):
        lines = self.run_check(self.doc(), [{"id": "1465", "tier": "city"}, {"id": "1401", "tier": "city"},
                                             {"id": "1465011", "tier": "town"}])
        self.assertFalse([m for lv, m in lines if lv == "FAIL"], lines)

    def test_violations(self):
        d = self.doc()
        d["cities"]["1465"]["work"]["figures"]["knowledge"] += 1
        self.assertTrue(any(lv == "FAIL" for lv, _ in self.run_check(d)))
        d = self.doc()
        cities = [{"id": "1465", "tier": "city"}, {"id": "9999", "tier": "city"}]
        self.assertTrue(any(lv == "FAIL" for lv, _ in self.run_check(d, cities)))
        d = self.doc()
        d["cities"]["1465"]["work"]["counts"]["industry"] = 0
        self.assertTrue(any(lv == "FAIL" for lv, _ in self.run_check(d)))


@unittest.skipUnless((WEB_DATA / "citizens.json").exists(), "run: pipeline build citizens")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((WEB_DATA / "citizens.json").read_text())

    def test_380_cities_and_age_sums_to_population(self):
        self.assertEqual(len(self.d["cities"]), 380)
        cities = {c["id"]: c for c in json.loads((WEB_DATA / "cities.json").read_text()) if c["tier"] == "city"}
        self.assertEqual(set(self.d["cities"]), set(cities))
        w = self.d["cities"]["1465"]["age"]
        self.assertEqual(w["total"], cities["1465"]["population"])
        ages = [c["age"]["total"] for c in self.d["cities"].values() if c and c["age"]]
        self.assertEqual(self.d["national"]["age"]["total"], sum(ages))

    def test_origin_filled_and_not_deferred(self):
        self.assertFalse([x for x in self.d["deferred"] if x["row"] == "origin"])
        n = sum(1 for c in self.d["cities"].values() if c and c["origin"])
        self.assertGreaterEqual(n, 350)
        o = self.d["cities"]["1465"]["origin"]
        self.assertEqual(sum(o["figures"].values()) if "figures" in o else o["total"], o["total"])
        self.assertNotIn("not fetched", self.d["groups"]["origin"][0]["lines"])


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


@unittest.skipUnless((WEB_DATA / "citizens.json").exists(), "run: pipeline build citizens")
class PlFilledTest(unittest.TestCase):
    def test_every_pl_field_is_filled(self):
        self.assertEqual(pl_gaps(json.loads((WEB_DATA / "citizens.json").read_text())), [])
