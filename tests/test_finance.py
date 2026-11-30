import json
import random
import unittest
import zipfile
from pathlib import Path

from pipeline.build import finance as F
from pipeline.core import dbf
from pipeline.core.paths import INTERIM, RAW, WEB_DATA

FILE = WEB_DATA / "finance.json"
JST = INTERIM / "pl_mf_jst.json"
RAWDIR = RAW / "pl_mf_jst"
TRANSFER_PARS = {"2310", "2320", "6610", "6620"}


def blk(income, spending, capital, transfers_in, transfers_out, debt, divisions):
    return {"income": income, "spending": spending, "capital_spending": capital, "pit_share": 10.0, "cit_share": None,
            "debt": debt, "transfers_in": transfers_in, "transfers_out": transfers_out, "divisions": divisions}


class NettingTest(unittest.TestCase):
    def test_net_is_gross_minus_transfers_and_gross_is_the_plain_sum(self):
        county = blk(1000.10, 900.0, 100.0, 50.5, 20.0, 300.0, {"801": 400.0, "600": 500.0})
        gminas = blk(4000.0, 3800.25, 700.0, None, 70.0, 100.0, {"801": 2000.0, "750": 1800.25})
        t = F.total_of(county, gminas)
        self.assertEqual((t["income_gross"], t["spending_gross"]), (500010, 470025))
        self.assertEqual(t["income"], 500010 - 5050)
        self.assertEqual(t["spending"], 470025 - 9000)
        self.assertEqual(t["debt"], 40000)
        self.assertIsNone(t["cit_share"])
        self.assertEqual(t["divisions"]["801"], 240000)

    def test_a_city_has_no_gminas_block(self):
        t = F.total_of(blk(100.0, 90.0, 9.0, 1.0, 2.0, None, {"801": 90.0}), None)
        self.assertEqual((t["income"], t["spending"], t["debt"]), (9900, 8800, None))

    def test_top_divisions_by_amount_then_code_with_share_of_gross(self):
        top = F.top_divisions({"801": 500, "600": 500, "750": 300, "010": 100}, 1400, 3)
        self.assertEqual([d["code"] for d in top], ["600", "801", "750"])
        self.assertEqual(top[0]["share"], round(500 / 1400, 4))

    def test_rank_one_is_highest_ties_by_id_and_null_has_no_rank(self):
        r = F.rank_desc({"0201": 5, "0202": 9, "0203": 5, "0204": None})
        self.assertEqual(r, {"0202": 1, "0201": 2, "0203": 3, "0204": None})

    def test_ranks_use_the_unrounded_value_not_the_whole_pln_figure(self):
        b = lambda inc: blk(inc, 1.0, 0.5, None, None, None, {"801": 1.0})
        powiaty = {"0101": {"city": True, "county": None, "gminas": b(100000.0)},
                   "0102": {"city": True, "county": None, "gminas": b(100040.0)}}
        cities = F.build_entries(powiaty, {"0101": 100, "0102": 100})
        self.assertEqual(cities["0101"]["total"]["per_capita"]["income"], cities["0102"]["total"]["per_capita"]["income"])
        self.assertEqual((cities["0102"]["total"]["rank"]["income"], cities["0101"]["total"]["rank"]["income"]), (1, 2))

    def test_the_empty_text_does_not_claim_that_no_taxpayer_has_its_seat_here(self):
        for text in F.EMPTY:
            self.assertNotIn("has its seat", text)
            self.assertNotIn("z siedzibą w powiecie", text)

    def test_a_missing_cit_interim_file_is_a_note_not_a_silent_skip(self):
        import tempfile
        from unittest import mock
        doc = {"cit": {k + s: "x" for k in ("caption", "empty", "zero", "state_label") for s in ("", "_pl")},
               "rules": [{"id": i} for i in ("cit_source", "cit_seat", "cit_groups", "cit_persons", "cit_state",
                                             "cit_meaning", "cit_progress")], "cities": {}}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(F, "INTERIM", Path(d)):
            out = F._check_cit(doc, Path(d))
        self.assertTrue(any(lv == "NOTE" and "pl_mf_cit.json" in m for lv, m in out), out)

    def test_units_rule_says_halves_go_to_the_even_zloty(self):
        u = next(r for r in F.rules({"income": 1e9, "spending": 1e9, "transfers_in": 1e8, "transfers_out": 1e8}, "2025")
                 if r["id"] == "units")
        self.assertIn("halves to the even", u["text"])
        self.assertIn("parzystego", u["text_pl"])


@unittest.skipUnless(FILE.exists() and JST.exists(), "run: pipeline build finance")
class BuiltTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(FILE.read_text(encoding="utf-8"))
        cls.interim = json.loads(JST.read_text(encoding="utf-8"))["data"]

    def test_gross_sums_equal_the_ministry_totals_for_the_included_unit_types(self):
        rows = self.interim["national"]["all_rows_by_unit_type"]
        want_in = sum(round(rows[k]["income"] * 100) for k in ("gmina", "city", "powiat"))
        want_out = sum(round(rows[k]["spending"] * 100) for k in ("gmina", "city", "powiat"))
        got_in = got_out = 0
        for p in self.interim["powiaty"].values():
            t = F.total_of(p["county"], p["gminas"])
            got_in += t["income_gross"]
            got_out += t["spending_gross"]
        self.assertEqual((got_in, got_out), (want_in, want_out))
        cities = self.doc["cities"].values()
        self.assertLessEqual(abs(sum(c["total"]["income_gross"] for c in cities) - want_in / 100), len(self.doc["cities"]) / 2)
        self.assertLessEqual(abs(sum(c["total"]["spending_gross"] for c in cities) - want_out / 100), len(self.doc["cities"]) / 2)

    def test_380_powiats_and_unique_ranks(self):
        cities = self.doc["cities"]
        self.assertEqual(len(cities), 380)
        for f in F.RANK_FIELDS:
            ranks = sorted(c["total"]["rank"][f] for c in cities.values())
            self.assertEqual(ranks, list(range(1, 381)), f)

    def test_the_starostwo_line_is_null_for_exactly_the_66_cities(self):
        cities = self.doc["cities"]
        null = {t for t, c in cities.items() if c["county"] is None}
        self.assertEqual(len(null), 66)
        self.assertEqual(null, {t for t, c in cities.items() if c["city"]})
        self.assertIn("1465", null)

    def test_every_rule_has_both_languages_and_the_scale_is_computed(self):
        for r in self.doc["rules"]:
            self.assertTrue(r["text"].strip() and r["text_pl"].strip(), r["id"])
        netting = next(r for r in self.doc["rules"] if r["id"] == "netting")
        nat = self.doc["national"]
        self.assertIn(f"{nat['transfers_in'] / 1e9:.2f} bn", netting["text"])
        self.assertIn(f"{nat['transfers_out'] / 1e9:.2f} bn", netting["text"])

    def test_divisions_are_named_in_both_languages(self):
        self.assertTrue(self.doc["divisions"])
        for c, d in self.doc["divisions"].items():
            self.assertTrue(d["name"].strip() and d["name_pl"].strip(), c)
        used = {d["code"] for e in self.doc["cities"].values() for d in e["divisions"]}
        self.assertTrue(used <= set(self.doc["divisions"]), sorted(used - set(self.doc["divisions"])))

    def test_net_is_gross_minus_transfers_in_the_file(self):
        for t, c in self.doc["cities"].items():
            tot, p = c["total"], self.interim["powiaty"][t]
            tin = sum((b or {}).get("transfers_in") or 0 for b in (p["county"], p["gminas"]))
            self.assertLessEqual(abs(tot["income_gross"] - tot["income"] - tin), 1, t)


def _raw_budget(targets: set[str]) -> dict[str, dict]:
    out = {t: {} for t in targets}

    def scan(zipname, member, cols, on_row):
        best: dict[tuple, float] = {}
        rows = []
        with zipfile.ZipFile(RAWDIR / zipname) as z, z.open(member) as f:
            for r in dbf.records(f, cols):
                t = r["WK"] + r["PK"]
                gmina = r["GT"] in ("1", "2", "3") and r["GK"] != "00"
                county = r["GT"] == "0" and r["GK"] == "00" and r["PT"] in ("1", "2")
                if t in targets and (gmina or county):
                    u = (t, r["GK"], r["GT"], r["PT"])
                    best[u] = max(best.get(u, -1), r["WERSJA"])
                    rows.append((u, r))
        for u, r in rows:
            if r["WERSJA"] == best[u]:
                on_row(u[0], r)

    base = ["WK", "PK", "GK", "GT", "PT", "WERSJA"]
    g = lambda v: round(v * 100)

    def inc(t, r):
        o = out[t]
        o["income"] = o.get("income", 0) + g(r["R4"])
        if r["PAR"] + r["PAR4"] in TRANSFER_PARS:
            o["tin"] = o.get("tin", 0) + g(r["R4"])

    def spe(t, r):
        o = out[t]
        o["spending"] = o.get("spending", 0) + g(r["R4"])
        if r["PAR"].startswith("6"):
            o["capital"] = o.get("capital", 0) + g(r["R4"])
        if r["PAR"] + r["PAR4"] in TRANSFER_PARS:
            o["tout"] = o.get("tout", 0) + g(r["R4"])
        d = o.setdefault("div", {})
        d[r["DZIAL"]] = d.get(r["DZIAL"], 0) + g(r["R4"])

    def debt(t, r):
        out[t]["debt"] = out[t].get("debt", 0) + g(r["E"])

    scan("rb27s_2025.zip", "Rb27S.dbf", base + ["PAR", "PAR4", "R4"], inc)
    scan("rb28s_2025.zip", "Rb28S.dbf", base + ["DZIAL", "PAR", "PAR4", "R4"], spe)
    scan("rbz_2025.zip", "RbZ.dbf", base + ["E"], debt)
    return out


@unittest.skipUnless(FILE.exists() and JST.exists() and (RAWDIR / "rbz_2025.zip").exists()
                     and (RAWDIR / "rb28s_2025.zip").exists() and (RAWDIR / "rb27s_2025.zip").exists(),
                     "needs web/data/finance.json and data/raw/pl_mf_jst")
class RawRecomputationTest(unittest.TestCase):
    def test_sample_powiats_match_the_raw_reports(self):
        doc = json.loads(FILE.read_text(encoding="utf-8"))["cities"]
        rng = random.Random(20251231)
        land = sorted(t for t, c in doc.items() if not c["city"])
        cities = sorted(t for t, c in doc.items() if c["city"] and t not in ("1465", "2261"))
        targets = {"1465", "2261", *rng.sample(land, 2), rng.choice(cities)}
        raw = _raw_budget(targets)
        for t in sorted(targets):
            with self.subTest(powiat=t):
                r, tot = raw[t], doc[t]["total"]
                self.assertEqual(tot["income_gross"], round(r["income"] / 100))
                self.assertEqual(tot["income"], round((r["income"] - r.get("tin", 0)) / 100))
                self.assertEqual(tot["spending"], round((r["spending"] - r.get("tout", 0)) / 100))
                self.assertEqual(tot["debt"], round(r["debt"] / 100))
                self.assertEqual(tot["capital_share"], round(r["capital"] / r["spending"], 4))
                top = sorted(r["div"].items(), key=lambda kv: (-kv[1], kv[0]))[:3]
                self.assertEqual([(d["code"], d["amount"]) for d in doc[t]["divisions"]],
                                 [(c, round(v / 100)) for c, v in top])


def tp(nip, name, tax, person=False):
    return {"nip": nip, "name": name, "tax_due": tax, "person_name": person}


def ent(powiat):
    return {"teryt_powiat": powiat, "method": "name"}


class CompanySelectionTest(unittest.TestCase):
    ROWS = [tp("1111111111", "A", 500), tp("2222222222", "B", 400), tp("3333333333", "C", 300), tp("4444444444", "D", 200),
            tp("5555555555", "PERSON JAN", 9999, True), tp("6666666666", "Dup", 100), tp("6666666666", "Dup", 150),
            tp("7777777777", "Z", 0), tp("8888888888", "Unplaced", 800)]
    ENT = {"1111111111": ent("0201"), "2222222222": ent("0201"), "3333333333": ent("0201"), "4444444444": ent("0201"),
           "5555555555": ent("0201"), "6666666666": ent("0202"), "7777777777": ent("0203")}
    IDS = ["0201", "0202", "0203", "0204"]

    def pick(self, done=False, pending=None, ent=None):
        by = F.taxpayers_by_nip(self.ROWS)
        return F.select_companies(by, ent or self.ENT, {"2222222222"}, self.IDS, done, pending)

    def test_top_three_by_tax_without_person_names_and_with_state_mark(self):
        c = self.pick(pending=None)["0201"]["companies"]
        self.assertEqual([x["name"] for x in c], ["A", "B", "C"])
        self.assertEqual([x["state"] for x in c], [False, True, False])

    def test_a_nip_published_twice_is_summed(self):
        self.assertEqual(self.pick()["0202"]["companies"][0]["tax_due"], 250)
        self.assertEqual(F.taxpayers_by_nip(self.ROWS)["6666666666"]["tax_due"], 250)

    def test_person_name_and_unplaced_nips_are_never_listed(self):
        by = F.taxpayers_by_nip(self.ROWS)
        self.assertNotIn("5555555555", by)
        names = {x["name"] for v in self.pick().values() if v for x in v["companies"]}
        self.assertFalse(names & {"PERSON JAN", "Unplaced"})

    def test_zero_tax_gives_an_empty_list_and_nothing_placed_gives_none(self):
        r = self.pick()
        self.assertEqual(r["0203"]["companies"], [])
        self.assertIsNone(r["0204"])

    def test_complete_flag(self):
        self.assertTrue(self.pick(pending=100)["0201"]["complete"])
        self.assertFalse(self.pick(pending=300)["0201"]["complete"])
        self.assertFalse(self.pick(pending=800)["0202"]["complete"])
        self.assertTrue(self.pick(done=True, pending=800)["0202"]["complete"])
        self.assertTrue(self.pick(pending=None)["0202"]["complete"])

    def test_pending_max_ignores_answered_invalid_and_zero(self):
        by = {"5260006841": {"name": "x", "tax_due": 50}, "1234567890": {"name": "bad", "tax_due": 99},
              "7740001454": {"name": "y", "tax_due": 70}, "5261008546": {"name": "z", "tax_due": 0}}
        self.assertFalse(F.valid_nip("1234567890"))
        self.assertTrue(F.valid_nip("7740001454"))
        self.assertEqual(F.max_pending_tax(by, {"7740001454": {}}, []), 50)
        self.assertIsNone(F.max_pending_tax(by, {"7740001454": {}}, ["5260006841"]))


class AccountingTest(unittest.TestCase):
    def test_every_positive_tax_is_in_exactly_one_part(self):
        ok = ["7740001454", "5260006841", "5261008546", "5252248481"]
        rows = [tp(ok[0], "placed", 100), tp(ok[0], "placed", 50), tp(ok[1], "unplaced", 40), tp(ok[2], "pending", 30),
                tp(ok[3], "nf", 20), tp("1234567890", "bad", 10), tp("9999999999", "PERSON", 7, True), tp("5555555555", "zero", 0)]
        ents = {ok[0]: {"teryt_powiat": "0201"}, ok[1]: {"teryt_powiat": None}, "5555555555": {"teryt_powiat": "0201"}}
        a = F.cit_accounting(rows, [{"tax_due": 5}, {"tax_due": None}], ents, [ok[3]])
        self.assertEqual({k: v for k, v in a.items()}, {"placed": 150, "unplaced": 40, "not_found": 20, "invalid": 10,
                                                       "pending": 30, "persons": 7, "groups": 5, "total": 262})
        self.assertEqual(sum(v for k, v in a.items() if k != "total"), a["total"])


CIT = INTERIM / "pl_mf_cit.json"
WL = INTERIM / "pl_mf_wl.json"


@unittest.skipUnless(FILE.exists() and CIT.exists() and WL.exists(), "run: pipeline build finance")
class CompanyListBuiltTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(FILE.read_text(encoding="utf-8"))
        cls.cit = json.loads(CIT.read_text(encoding="utf-8"))["data"]

    def test_counts_add_up_to_380(self):
        c = self.doc["cities"]
        with_c = sum(1 for e in c.values() if e["cit"] and e["cit"]["companies"])
        none = sum(1 for e in c.values() if e["cit"] is None)
        zero = sum(1 for e in c.values() if e["cit"] and not e["cit"]["companies"])
        three = sum(1 for e in c.values() if e["cit"] and len(e["cit"]["companies"]) == 3 and e["cit"]["complete"])
        print(f"\npowiats with companies {with_c}, final with 3 {three}, without any {none}, zero tax only {zero}")
        self.assertEqual(with_c + none + zero, 380)
        self.assertGreater(with_c, 0)
        self.assertTrue(all(len(e["cit"]["companies"]) <= 3 for e in c.values() if e["cit"]))

    def test_no_person_names_and_names_as_published(self):
        persons = {r["nip"] for r in self.cit["taxpayers"] if r["person_name"]}
        names = {(r["nip"], r["name"]) for r in self.cit["taxpayers"]}
        for e in self.doc["cities"].values():
            for x in (e["cit"] or {"companies": []})["companies"]:
                self.assertNotIn(x["nip"], persons)
                self.assertIn((x["nip"], x["name"]), names)

    def test_listed_tax_equals_the_mf_file_for_the_nip(self):
        per = {}
        for r in self.cit["taxpayers"]:
            per[r["nip"]] = per.get(r["nip"], 0) + (r["tax_due"] or 0)
        n = 0
        for e in self.doc["cities"].values():
            for x in (e["cit"] or {"companies": []})["companies"]:
                self.assertAlmostEqual(x["tax_due"], per[x["nip"]], places=2)
                n += 1
        self.assertGreater(n, 0)

    def test_nothing_is_lost_or_counted_twice(self):
        w = json.loads(WL.read_text(encoding="utf-8"))["data"]
        a = F.cit_accounting(self.cit["taxpayers"], self.cit["groups"], w["entities"], w["not_found"])
        print("\naccounting (PLN):", {k: round(v) for k, v in a.items()})
        self.assertAlmostEqual(sum(v for k, v in a.items() if k != "total"), a["total"], delta=0.5)
        if self.doc["cit"]["progress"]["complete"]:
            self.assertEqual(a["pending"], 0)
        listed = sum(x["tax_due"] for e in self.doc["cities"].values() for x in (e["cit"] or {"companies": []})["companies"])
        self.assertLessEqual(listed, a["placed"] + 0.5)

    def test_lists_are_sorted_by_tax(self):
        for e in self.doc["cities"].values():
            t = [x["tax_due"] for x in (e["cit"] or {"companies": []})["companies"]]
            self.assertEqual(t, sorted(t, reverse=True))

    def test_captions_never_say_the_company_pays_the_powiat(self):
        b = self.doc["cit"]
        for k in ("caption", "caption_pl", "state_label", "state_label_pl"):
            self.assertTrue(b[k].strip())
            self.assertFalse(any(w in b[k].lower() for w in F.BANNED_CAPTION), k)
        self.assertIn("state budget", b["caption"])
        self.assertIn("budżetowi państwa", b["caption_pl"])

    def test_progress_and_rules_are_computed_from_the_lookup(self):
        pr = self.doc["cit"]["progress"]
        wl = json.loads(WL.read_text(encoding="utf-8"))["data"]["progress"]
        self.assertEqual((pr["batches_done"], pr["batches_total"]), (wl["batches_done"], wl["batches_total"]))
        self.assertEqual(pr["complete"], wl["batches_done"] >= wl["batches_total"])
        rules = {r["id"]: r for r in self.doc["rules"]}
        self.assertIn(str(len(self.cit["groups"])), rules["cit_groups"]["text"])
        self.assertIn(str(self.cit["counts"]["person_name"]), rules["cit_persons"]["text"])


if __name__ == "__main__":
    unittest.main()
