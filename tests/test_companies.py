from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import companies as B
from pipeline.core.paths import WEB_DATA
from pipeline.sources import pl_gus_podmioty as POD
from pipeline.sources import pl_krs_pkd as SRC

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests/fixtures/krs_extract_min.json"


class KrsParseTest(unittest.TestCase):
    def test_parses_fixture_predominant_pkd(self):
        doc = json.loads(FIX.read_text(encoding="utf-8"))
        got = SRC.parse_extract(doc)
        self.assertEqual(got, {
            "pkd": "26.30.Z",
            "division": "26",
            "description": "PRODUKCJA SPRZĘTU (TELE)KOMUNIKACYJNEGO",
        })

    def test_parses_pkd_2025_and_dict_unwrapped_item(self):
        doc = {
            "odpis": {
                "dane": {
                    "dzial3": {
                        "przedmiotDzialalnosci": {
                            "przedmiotPrzewazajacejDzialalnosci": {
                                "kodDzial": "68",
                                "kodKlasa": "12",
                                "kodPodklasa": "a",
                                "opis": "  REALIZACJA   PROJEKTÓW  ",
                            }
                        }
                    }
                }
            }
        }
        got = SRC.parse_extract(doc)
        self.assertEqual(got, {"pkd": "68.12.A", "division": "68", "description": "REALIZACJA PROJEKTÓW"})

    def test_handles_missing_or_malformed_extract(self):
        self.assertIsNone(SRC.parse_extract(None))
        self.assertIsNone(SRC.parse_extract({}))
        self.assertIsNone(SRC.parse_extract({"odpis": {"dane": {"dzial3": {"przedmiotDzialalnosci": {"przedmiotPrzewazajacejDzialalnosci": []}}}}}))
        self.assertIsNone(SRC.parse_extract({"odpis": {"dane": {"dzial3": {"przedmiotDzialalnosci": {"przedmiotPrzewazajacejDzialalnosci": [{"kodDzial": "XX"}]}}}}}))

    def test_select_targets_filters_and_orders_by_revenue(self):
        taxpayers = [
            {"nip": "1111111111", "name": "Small", "revenue": 100.0, "person_name": False},
            {"nip": "2222222222", "name": "Big", "revenue": 500.0, "person_name": False},
            {"nip": "2222222222", "name": "Big", "revenue": 200.0, "person_name": False},
            {"nip": "3333333333", "name": "Person sp.j.", "revenue": 900.0, "person_name": True},
            {"nip": "4444444444", "name": "No KRS", "revenue": 800.0, "person_name": False},
            {"nip": "5555555555", "name": "Unplaced", "revenue": 700.0, "person_name": False},
            {"nip": "6666666666", "name": "NullRev", "revenue": None, "person_name": False},
        ]
        entities = {
            "1111111111": {"teryt_powiat": "1465", "krs": "0000000001"},
            "2222222222": {"teryt_powiat": "1465", "krs": "0000000002"},
            "3333333333": {"teryt_powiat": "1465", "krs": "0000000003"},
            "4444444444": {"teryt_powiat": "1465", "krs": None},
            "5555555555": {"teryt_powiat": None, "krs": "0000000005"},
            "6666666666": {"teryt_powiat": "1465", "krs": "0000000006"},
        }
        self.assertEqual(
            SRC.select_targets(taxpayers, entities),
            [("2222222222", "0000000002"), ("1111111111", "0000000001"), ("6666666666", "0000000006")],
        )


class DivisionMapTest(unittest.TestCase):
    def test_all_19_sections_covered(self):
        self.assertEqual(set(B.DIVISION_TO_SECTION.values()), set("ABCDEFGHIJKLMNOPQRS"))

    def test_sample_divisions_across_editions(self):
        cases = {
            "01": "A", "03": "A",
            "05": "B", "09": "B",
            "10": "C", "26": "C", "33": "C",
            "35": "D",
            "36": "E", "39": "E",
            "41": "F", "43": "F",
            "45": "G", "46": "G", "47": "G",
            "49": "H", "53": "H",
            "55": "I", "56": "I",
            "58": "J", "61": "J", "62": "J", "63": "J",
            "64": "K", "66": "K",
            "68": "L",
            "69": "M", "75": "M",
            "77": "N", "82": "N",
            "84": "O",
            "85": "P",
            "86": "Q", "88": "Q",
            "90": "R", "93": "R",
            "94": "S", "96": "S",
        }
        for div, sec in cases.items():
            self.assertEqual(B.division_to_section(div), sec, div)

    def test_a_code_that_changed_its_division_in_pkd_2025_goes_where_the_old_one_stands(self):
        self.assertEqual(B.section_of("68.12.A", "68"), "F")
        self.assertEqual(B.section_of("68.12.B", "68"), "F")
        self.assertEqual(B.section_of("41.10.Z", "41"), "F")
        self.assertEqual(B.section_of("68.20.Z", "68"), "L")
        self.assertEqual(B.section_of("68.10.Z", "68"), "L")
        self.assertEqual(B.section_of(None, "62"), "J")
        self.assertIsNone(B.section_of("99.00.Z", "99"))

    def test_unassigned_and_t_u_divisions_return_none(self):
        for bad in ("00", "04", "34", "40", "44", "48", "54", "57", "67", "76", "83", "89", "97", "98", "99", "", None):
            self.assertIsNone(B.division_to_section(bad), repr(bad))


class BuilderAndCheckTest(unittest.TestCase):
    def _sample_doc(self):
        powiats = ["1465", "0201"]
        taxpayers = [
            {"nip": "1000000001", "name": "CO 1", "revenue": 100.4, "tax_due": 10.0, "person_name": False},
            {"nip": "1000000002", "name": "CO 2", "revenue": 600.6, "tax_due": 60.0, "person_name": False},
            {"nip": "1000000003", "name": "CO 3", "revenue": 300.0, "tax_due": 0.0, "person_name": False},
            {"nip": "1000000004", "name": "CO 4", "revenue": 400.0, "tax_due": None, "person_name": False},
            {"nip": "1000000005", "name": "CO 5", "revenue": 500.0, "tax_due": 50.0, "person_name": False},
            {"nip": "1000000006", "name": "CO 6", "revenue": None, "tax_due": None, "person_name": False},
            {"nip": "1000000001", "name": "CO 1", "revenue": 150.0, "tax_due": 5.0, "person_name": False},
            {"nip": "2000000001", "name": "NO KRS", "revenue": 900.0, "tax_due": 9.0, "person_name": False},
            {"nip": "2000000002", "name": "NO PKD", "revenue": 800.0, "tax_due": 8.0, "person_name": False},
            {"nip": "2000000003", "name": "DIV 98", "revenue": 700.0, "tax_due": 7.0, "person_name": False},
            {"nip": "3000000001", "name": "Kowalski sp.j.", "revenue": 999.0, "tax_due": 1.0, "person_name": True},
            {"nip": "3000000002", "name": "Abroad", "revenue": 999.0, "tax_due": 1.0, "person_name": False},
        ]
        entities = {
            f"100000000{i}": {"teryt_powiat": "1465", "krs": f"000000000{i}"} for i in range(1, 7)
        }
        entities.update({
            "2000000001": {"teryt_powiat": "1465", "krs": None},
            "2000000002": {"teryt_powiat": "1465", "krs": "0000000022"},
            "2000000003": {"teryt_powiat": "0201", "krs": "0000000023"},
            "3000000002": {"teryt_powiat": None, "krs": "0000000032"},
        })
        pkd = {
            f"100000000{i}": {"pkd": "26.30.Z", "division": "26", "description": "MFG"} for i in range(1, 7)
        }
        pkd["2000000003"] = {"pkd": "98.10.Z", "division": "98", "description": "HOUSEHOLD"}
        podmioty = {
            "year": 2025,
            "powiats": {
                "1465": {"0_9": 1000, "10_49": 200, "50_249": 30, "250_999": 5, "1000_plus": 2},
                "0201": {"0_9": 500, "10_49": 20, "50_249": 4, "250_999": 0, "1000_plus": None},
            },
        }
        return B.build_doc(powiats, taxpayers, entities, pkd, podmioty=podmioty)

    def test_build_doc_sorts_keeps_every_company_sums_and_counts_unclassified(self):
        doc = self._sample_doc()
        c_box = doc["cities"]["1465"]["sections"]["C"]
        self.assertEqual(c_box["n"], 6)
        self.assertEqual(len(c_box["top"]), 6)
        self.assertEqual(
            [(r["nip"], r["revenue"], r["tax_due"]) for r in c_box["top"]],
            [
                ("1000000002", 601, 60),
                ("1000000005", 500, 50),
                ("1000000004", 400, None),
                ("1000000003", 300, 0),
                ("1000000001", 250, 15),
                ("1000000006", None, None),
            ],
        )
        self.assertEqual(doc["cities"]["1465"]["unclassified"], 2)
        self.assertEqual(doc["cities"]["0201"]["sections"], {})
        self.assertEqual(doc["cities"]["0201"]["unclassified"], 1)
        self.assertEqual(doc["cities"]["0201"]["sizes"]["250_999"], 0)
        self.assertIsNone(doc["cities"]["0201"]["sizes"]["1000_plus"])
        self.assertEqual(doc["size_classes"]["source"], "pl_gus_podmioty")
        self.assertEqual(doc["counts"], {
            "taxpayers": 10,
            "placed": 9,
            "classified": 6,
            "unclassified": 3,
            "no_krs": 1,
            "no_pkd": 1,
            "outside_sections": 1,
            "powiats_with_any": 1,
            "powiats_with_manufacturing": 1,
        })

    def test_check_reports_note_when_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = B.check(Path(tmp))
            self.assertEqual(len(res), 1)
            self.assertEqual(res[0][0], "NOTE")

    def test_check_passes_valid_and_catches_mutations(self):
        doc = self._sample_doc()
        cities = [{"id": "1465", "tier": "city"}, {"id": "0201", "tier": "city"}, {"id": "1465011", "tier": "town"}]
        sources = [{"id": s} for s in B.SOURCES + [B.SIZE_SOURCE]]

        def run(mutated):
            with tempfile.TemporaryDirectory() as tmp:
                d = Path(tmp)
                (d / "cities.json").write_text(json.dumps(cities), encoding="utf-8")
                (d / "sources.json").write_text(json.dumps(sources), encoding="utf-8")
                (d / "companies.json").write_text(json.dumps(mutated), encoding="utf-8")
                return B.check(d)

        res = run(doc)
        self.assertTrue(all(lvl == "PASS" for lvl, _ in res), res)

        mutations = {
            "missing_pl_note": lambda x: x.__setitem__("note_pl", ""),
            "same_pl_note": lambda x: x.__setitem__("note_pl", x["note"]),
            "missing_powiat": lambda x: x["cities"].pop("0201"),
            "unknown_section": lambda x: x["cities"]["0201"]["sections"].__setitem__("Z", {"n": 1, "top": [doc["cities"]["1465"]["sections"]["C"]["top"][0]]}),
            "unsorted_top": lambda x: x["cities"]["1465"]["sections"]["C"]["top"].reverse(),
            "truncated_top": lambda x: x["cities"]["1465"]["sections"]["C"]["top"].pop(),
            "bad_counts": lambda x: x["counts"].__setitem__("classified", 999),
            "unknown_source": lambda x: x["sources"].append("no_such_source"),
            "bad_size_band": lambda x: x["cities"]["1465"]["sizes"].pop("1000_plus"),
            "negative_size": lambda x: x["cities"]["1465"]["sizes"].__setitem__("0_9", -1),
        }
        for name, fn in mutations.items():
            with self.subTest(mutation=name):
                m = copy.deepcopy(doc)
                fn(m)
                out = run(m)
                self.assertTrue(any(lvl == "FAIL" for lvl, _ in out), f"{name}: expected FAIL, got {out}")


class PodmiotyParseTest(unittest.TestCase):
    def test_parses_powiat_rows_preserving_zero_and_null(self):
        rows = [
            {"id": "071412865000", "values": [{"year": "2025", "val": 219}]},
            {"id": "071427019000", "values": [{"year": "2025", "val": 0}]},
            {"id": "010210101000", "values": []},
            {"id": "071400000000", "values": [{"year": "2025", "val": 999}]},
        ]
        self.assertEqual(POD.parse_band_rows(rows), {"1465": 219, "1419": 0, "0201": None})


@unittest.skipUnless((WEB_DATA / "companies.json").exists(), "run: pipeline build companies")
class BuiltCompaniesDataTest(unittest.TestCase):
    def test_built_companies_json_passes_check(self):
        res = B.check(WEB_DATA)
        self.assertTrue(all(lvl == "PASS" for lvl, _ in res), res)


if __name__ == "__main__":
    unittest.main()
