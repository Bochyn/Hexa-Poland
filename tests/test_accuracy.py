import json
import unittest
from unittest import mock

from pipeline import check
from pipeline.build import accuracy
from pipeline.core.country import GRID
from pipeline.core.paths import INTERIM, WEB_DATA

NAMES = ["world", "cities", "counties", "infrastructure", "wonders", "districts", "resources", "military", "nation", "states"]
DOCS = {}
if (WEB_DATA / "world.json").exists():
    for n in NAMES:
        p = WEB_DATA / f"{n}.json"
        if p.exists():
            DOCS[f"{n}.json"] = json.loads(p.read_text())
REAL = check.is_polish_dataset(DOCS) if DOCS else False
REPORT = check.accuracy_report(DOCS, INTERIM) if REAL else None
FOREST_TOL_PP = 3.0
KNOWN_FOREST_EXCEPTIONS = check.KNOWN_FOREST_EXCEPTIONS
ROWS = []


def tearDownModule():
    if ROWS:
        print("\nControl sums (accuracy checks)")
        for name, ours, expected, source in ROWS:
            print(f"  {name:55} {ours:>16} {expected:>16}  {source}")


@unittest.skipUnless(REAL, "web/data of the Polish build is not present")
class AccuracyTest(unittest.TestCase):
    def test_complete_units(self):
        u = REPORT["units"]
        self.assertEqual((u["voivodeships"], u["powiats"], u["gminas"]), (16, 380, 2479))
        ROWS.append(("voivodeships / powiats / gminas", f"{u['voivodeships']}/{u['powiats']}/{u['gminas']}", "16/380/2479", "TERYT"))

    def test_gminas_without_a_hex_have_a_reason(self):
        no_hex = REPORT["no_hex"]
        self.assertTrue(no_hex and all(reason for _, _, reason in no_hex))
        small = sum(1 for _, _, r in no_hex if r.startswith("smaller"))
        ROWS.append(("gminas without a hex (smaller than a hex / larger)", f"{small}/{len(no_hex) - small}", "listed", "world.json county[]"))
        print(f"\n{len(no_hex)} gminas without their own hex, e.g. " + "; ".join(f"{g} {n}" for g, n, _ in no_hex[:5]))

    def towns(self):
        if REPORT["towns"] is None:
            self.skipTest("interim pl_towns is not cached")
        return REPORT["towns"]

    def test_every_town_has_a_banner_within_8_7_km(self):
        t = self.towns()
        self.assertEqual((t["n"], t["unmatched"]), (1026, []))
        self.assertEqual(t["far"], [])
        self.assertLessEqual(t["max_km"], check.TOWN_MAX_KM)
        ROWS.append(("towns with a banner within 8.7 km of PRNG", f"{t['n']}", "1026", f"max {t['max_km']:.2f} km"))

    def test_banner_hex_is_in_the_towns_own_powiat_with_listed_exceptions(self):
        t = self.towns()
        self.assertLessEqual(len(t["other_powiat"]), 100, t["other_powiat"][:10])
        self.assertLessEqual(len(t["other_voivodeship"]), 20, t["other_voivodeship"])
        ROWS.append(("banner hex in another powiat (exceptions)", len(t["other_powiat"]), "<= 100", "of 1026, listed in check output"))
        ROWS.append(("banner hex in another voivodeship", len(t["other_voivodeship"]), "<= 20", f"e.g. {t['other_voivodeship'][0][0]}"))

    def sums(self):
        return {name: (ours, expected, source, tol) for name, ours, expected, source, tol in REPORT["sums"]}

    def assert_sum(self, name):
        sums = self.sums()
        if name not in sums:
            self.skipTest(f"{name}: source interim is not cached")
        ours, expected, source, tol = sums[name]
        self.assertLessEqual(abs(ours - expected), tol, name)
        fmt = (lambda v: f"{v:,.0f}") if float(ours).is_integer() and float(expected).is_integer() else (lambda v: f"{v:,.1f}")
        ROWS.append((name, fmt(ours), fmt(expected), source))

    def test_gmina_population_is_poland(self):
        self.assert_sum("gmina population = Poland")
        self.assertEqual(self.sums()["gmina population = Poland"][1], check.GUS_POPULATION)

    def test_working_residents_in_powiats(self):
        self.assert_sum("working residents, sum of 380 powiats")
        self.assertEqual(self.sums()["working residents, sum of 380 powiats"][1], 15_099_918)
        self.assert_sum("working residents, GUS powiat rows")

    def test_gdp_of_podregions_is_the_country(self):
        self.assert_sum("GDP of 73 podregions, mln PLN")
        self.assert_sum("GDP of 380 powiats, mln PLN")

    def test_forest_share_of_the_country_within_3_pp_of_gus(self):
        self.assert_sum("forest share of Polish hexes, %")

    def test_forest_share_per_voivodeship_within_3_pp_of_gus(self):
        gus_file = INTERIM / "pl_lesistosc.json"
        if not gus_file.exists():
            self.skipTest("interim pl_lesistosc is not cached")
        gus = json.loads(gus_file.read_text())["data"]["voivodeships"]
        states = json.loads((WEB_DATA / "states.json").read_text())
        self.assertEqual(len(states), 16)
        diff = {s["abbr"]: s["land"]["forest"] * 100 - gus[s["fips"]] for s in states}
        out = {a for a, d in diff.items() if abs(d) > FOREST_TOL_PP}
        print("\nforest share ours - GUS, pp: " + ", ".join(f"{a} {d:+.1f}" for a, d in diff.items()))
        self.assertEqual(out, set(KNOWN_FOREST_EXCEPTIONS), {a: round(diff[a], 1) for a in out | set(KNOWN_FOREST_EXCEPTIONS)})
        ROWS.append(("voivodeships with forest share within 3 pp of GUS", f"{16 - len(out)}", "16",
                     "BDL P1591 2025; outside: " + ", ".join(f"{a} {diff[a]:+.1f}" for a in sorted(out))))

    def test_named_places(self):
        failed = {name: detail for name, ok, detail in REPORT["places"] if not ok}
        self.assertEqual(set(failed), set(check.KNOWN_PLACE_GAPS), failed)
        self.assertEqual(len(REPORT["places"]), 50)
        ROWS.append(("named places that hold", f"{len(REPORT['places']) - len(failed)}", f"{len(REPORT['places'])}", f"gaps: {', '.join(failed)}"))

    def test_each_named_place_is_listed(self):
        names = {n for n, _, _ in REPORT["places"]}
        for want in ("Hel is a spit hex with water on both sides", "Vistula Lagoon is water", "Szczecin Lagoon is water",
                     "Śniardwy is a lake hex and a named lake", "Rysy area has Polish peak hexes", "Wisła passes Kraków",
                     "Wisła passes Warszawa", "Wisła passes Toruń", "Wisła passes Gdańsk", "Odra passes Wrocław",
                     "A1 passes Gdańsk", "A2 passes Poznań", "A4 passes Kraków", "Wawel lies in the Kraków hex",
                     "Gdańsk, Gdynia and Sopot have three separate banners", "Jasna Góra lies in the Częstochowa hex",
                     "Okęcie airport sits on the airport hex"):
            self.assertIn(want, names)


class HelperTest(unittest.TestCase):
    def test_rings_grow_by_one_step(self):
        c = GRID.index(40, 40)
        self.assertEqual(check._rings(c, 0), {c})
        self.assertEqual(check._rings(c, 1), {c, *GRID.neighbours(c)})
        self.assertGreater(len(check._rings(c, 2)), len(check._rings(c, 1)))

    def test_gminas_without_hex_get_a_reason_by_area(self):
        world = {"county": [0, 0, -1], "counties": [{"geoid": "a", "name": "A"}, {"geoid": "b", "name": "B"}, {"geoid": "c", "name": "C"}]}
        counties = {"columns": ["geoid", "land_km2"], "rows": [["a", 10.0], ["b", 10.0], ["c", 200.0]]}
        out = check.gminas_without_hex(world, counties)
        self.assertEqual([g for g, _, _ in out], ["b", "c"])
        self.assertTrue(out[0][2].startswith("smaller") and out[1][2].startswith("larger"))
        self.assertIn("unknown", check.gminas_without_hex(world, None)[0][2])

    def test_forest_by_voivodeship_ignores_water_and_foreign_land(self):
        world = {"pct": {"forest": [10, 30, 90, 50]}, "owner": [0, 0, -1, -2], "states": [{"abbr": "AA"}]}
        per, nat = check.forest_by_voivodeship(world)
        self.assertEqual(per, {"AA": 20.0})
        self.assertEqual(nat, 20.0)


DOC_IDS = ["complete_units", "town_positions", "banner_powiat", "control_sums", "forest_share", "named_places",
           "withheld_production", "estimated_gdp", "independent_review"]


def level_of(report, test_id):
    lines = [lv for lv, msg in report.lines if msg.startswith(f"{test_id}: ") and not msg.startswith(f"{test_id}: exceptions:")]
    assert len(lines) == 1, (test_id, lines)
    return lines[0]


@unittest.skipUnless(REAL, "web/data of the Polish build is not present")
class ReportAgreesWithCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for n in ("infrastructure", "wonders", "districts", "resources", "military", "nation", "states"):
            p = WEB_DATA / f"{n}.json"
            if p.exists():
                DOCS.setdefault(f"{n}.json", json.loads(p.read_text()))

    def both(self, docs):
        doc = accuracy.build_doc(docs, INTERIM)
        r = check.Report(quiet=True)
        check.check_accuracy(r, WEB_DATA, INTERIM, dict(docs))
        return doc, r

    def test_every_test_has_a_matching_check_line(self):
        doc, r = self.both(DOCS)
        self.assertEqual([t["id"] for t in doc["tests"]], DOC_IDS)
        for t in doc["tests"][:-1]:
            want = "NOTE" if "skipped" in t["values"] else check.RESULT_LEVEL[t["result"]]
            self.assertEqual(level_of(r, t["id"]), want, t["id"])
        self.assertEqual(r.count("FAIL"), 0, [m for lv, m in r.lines if lv == "FAIL"])

    def test_a_broken_place_fails_in_both(self):
        docs = dict(DOCS)
        w = dict(DOCS["world.json"])
        hel = GRID.cell_at(*check.PROJECTION(18.80, 54.608))
        w["spits"] = [s for s in w["spits"] if s["cell"] != hel]
        docs["world.json"] = w
        doc, r = self.both(docs)
        places = next(t for t in doc["tests"] if t["id"] == "named_places")
        self.assertEqual(places["result"], "fail")
        self.assertEqual([p["id"] for p in places["values"]["places"] if not p["ok"]], ["hel"])
        self.assertEqual(level_of(r, "named_places"), "FAIL")

    def test_a_wrong_unit_count_breaks_the_units_in_both(self):
        with mock.patch.object(check, "EXPECTED_UNITS", (16, 380, 2478)):
            doc, r = self.both(DOCS)
        self.assertEqual(next(t for t in doc["tests"] if t["id"] == "complete_units")["result"], "fail")
        self.assertEqual(level_of(r, "complete_units"), "FAIL")

    def test_fifty_distinct_places_that_all_hold(self):
        ids = [p["id"] for p in check.PLACES]
        self.assertEqual((len(ids), len(set(ids))), (50, 50))
        self.assertTrue(all(p["name"] and p["name_pl"] for p in check.PLACES))

    def test_written_file_is_what_the_builder_makes(self):
        path = WEB_DATA / "accuracy.json"
        if not path.exists():
            self.skipTest("accuracy.json is not built")
        self.assertEqual(json.loads(path.read_text()), json.loads(json.dumps(accuracy.build_doc(DOCS, INTERIM))))

    def test_every_text_has_both_languages(self):
        doc = accuracy.build_doc(DOCS, INTERIM)
        for t in doc["tests"]:
            for k in ("name", "description", "threshold"):
                self.assertTrue(t[k] and t[k + "_pl"], (t["id"], k))
            for e in t["exceptions"]:
                self.assertTrue(e["reason"] and e["reason_pl"], (t["id"], e))
        sums = next(t for t in doc["tests"] if t["id"] == "control_sums")["values"]["sums"]
        self.assertTrue(all(s["name_pl"] for s in sums))


class JudgeTest(unittest.TestCase):
    def test_sums_pass_equal_and_flag_rounding_inside_the_tolerance(self):
        self.assertEqual(check.judge_sums([("a", 5, 5, "s", 0)]), ("pass", []))
        result, exc = check.judge_sums([("a", 5, 5, "s", 0), ("gdp", 3669529.0, 3669531.0, "s", 5)])
        self.assertEqual((result, [e["item"] for e in exc], exc[0]["value"]), ("pass_with_exceptions", ["gdp"], 2.0))
        self.assertEqual(check.judge_sums([("a", 5, 6, "s", 0)])[0], "fail")
        self.assertEqual(check.judge_sums([("gdp", 1.0, 9.0, "s", 5)])[0], "fail")

    def test_forest_known_gaps_pass_new_ones_fail_closed_ones_warn(self):
        rows = [("AA", 30.0, 29.0), ("BB", 35.0, 30.0)]
        self.assertEqual(check.judge_forest(rows, known=("BB",))[0], "pass_with_exceptions")
        self.assertEqual(check.judge_forest(rows, known=())[0], "fail")
        self.assertEqual(check.judge_forest(rows[:1], known=("BB",))[0], "warn")
        self.assertEqual(check.judge_forest(rows[:1], known=())[0], "pass")

    def test_result_to_level(self):
        self.assertEqual([check.RESULT_LEVEL[r] for r in ("pass", "pass_with_exceptions", "warn", "fail")],
                         ["PASS", "PASS", "WARN", "FAIL"])

    def test_lines_for_a_skipped_test_are_a_note(self):
        t = {"id": "town_positions", "result": "warn", "checked": None, "exceptions": [], "values": {"skipped": "pl_towns"}}
        self.assertEqual(check.accuracy_lines([t])[0][0], "NOTE")

    def test_builder_check_reports_a_missing_file_as_a_note(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(accuracy.check(tmp)[0][0], "NOTE")


if __name__ == "__main__":
    unittest.main()
