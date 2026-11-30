import json
import unittest
from collections import Counter

from pipeline.build import cities as C
from pipeline.build import yields as Y
from pipeline.core.country import GRID
from pipeline.core.paths import INTERIM, WEB_DATA


def town(name, pop, gmina="0000011"):
    return {"name": name, "population": pop, "gmina": gmina}


class SeatRuleTest(unittest.TestCase):
    def test_city_powiat_is_its_own_seat(self):
        seat, ring = C.pick_seat("1465", [town("Warszawa", 1_866_929)], None)
        self.assertEqual((seat["name"], ring), ("Warszawa", False))

    def test_land_powiat_seat_is_the_official_one_even_if_not_the_largest(self):
        towns = [town("Sulejówek", 21000), town("Mińsk Mazowiecki", 39000), town("Halinów", 5000)]
        self.assertEqual(C.pick_seat("1412", towns, "Halinów"), (towns[2], False))
        towns = [town("Zakopane", 24000)]
        self.assertEqual(C.pick_seat("1217", towns, "Zakopane"), (towns[0], False))

    def test_a_word_split_by_the_pdf_still_matches(self):
        towns = [town("Strzelce Krajeńskie", 9000), town("Zwierzyn", 3000)]
        self.assertEqual(C.pick_seat("0806", towns, "Strzelce Krajeński e"), (towns[0], False))

    def test_seat_outside_the_powiat_makes_a_ring_at_its_largest_town(self):
        towns = [town("Swarzędz", 27000), town("Luboń", 32000), town("Mosina", 14000)]
        seat, ring = C.pick_seat("3021", towns, "Poznań")
        self.assertEqual((seat["name"], ring), ("Luboń", True))

    def test_powiat_without_a_town_has_no_seat_town(self):
        self.assertEqual(C.pick_seat("2012", [], "Suwałki"), (None, True))

    def test_a_land_powiat_must_have_an_official_seat(self):
        with self.assertRaises(KeyError):
            C.pick_seat("1412", [town("Mińsk Mazowiecki", 39000)], None)


class SeatRolesTest(unittest.TestCase):
    def test_seat_roles_come_from_the_shared_table(self):
        from pipeline.build import districts as D
        from pipeline.build.seats import SEATS, seat_role
        self.assertIs(D.SEATS, SEATS)
        self.assertEqual(len(SEATS), 18)
        self.assertEqual(seat_role("Warszawa"), "both")
        self.assertEqual(seat_role("Bydgoszcz"), "voivode")
        self.assertEqual(seat_role("Toruń"), "marshal")
        self.assertEqual(seat_role("Gorzów Wielkopolski"), "voivode")
        self.assertEqual(seat_role("Zielona Góra"), "marshal")
        self.assertIsNone(seat_role("Gdynia"))


class ApportionTest(unittest.TestCase):
    def test_sum_is_exact_and_proportional(self):
        for total, w in [(100, [1, 1, 1]), (7, [5, 0, 2]), (10**12 + 1, [3.3, 4.4, 5.5, 0.1]), (5, [0, 0])]:
            out = Y.apportion(total, w)
            self.assertEqual(sum(out), total)
            self.assertTrue(all(isinstance(x, int) and x >= 0 for x in out))
        self.assertEqual(Y.apportion(100, [1, 3]), [25, 75])
        self.assertEqual(Y.apportion(7, [5, 0, 2]), [5, 0, 2])


def powiat_econ(a, rest, net=0):
    return {"jobs": {"A": a, "C": rest, "G": rest}, "total": a + 2 * rest, "net": net}


class GdpSplitTest(unittest.TestCase):
    GVA = {"agriculture": 100.0, "industry": 300.0, "construction": 0.0, "trade_transport_ict": 600.0,
           "finance_prof": 0.0, "other_services": 0.0}

    def test_shares_follow_jobs_and_sum_to_podregion_gdp(self):
        pw = {"P1": powiat_econ(10, 100), "P2": powiat_econ(30, 100)}
        out = Y.split_gdp(2_000_000_000, self.GVA, pw)
        self.assertEqual(sum(out.values()), 2_000_000_000)
        self.assertEqual(out["P1"], round(2_000_000_000 * 475 / 1000))
        self.assertEqual(out["P2"], 2_000_000_000 - out["P1"])

    def test_net_commuters_raise_the_non_farming_share_but_not_farming(self):
        base = Y.split_gdp(10**9, self.GVA, {"P1": powiat_econ(10, 100), "P2": powiat_econ(10, 100)})
        corr = Y.split_gdp(10**9, self.GVA, {"P1": powiat_econ(10, 100, net=100), "P2": powiat_econ(10, 100, net=-100)})
        self.assertEqual(base["P1"], base["P2"])
        self.assertGreater(corr["P1"], corr["P2"])
        self.assertEqual(sum(corr.values()), 10**9)

    def test_suppressed_sections_are_filled_from_the_total_for_weights_only(self):
        pw = {"P1": {"jobs": {"A": 10, "C": None, "G": 50}, "total": 160, "net": 0}, "P2": powiat_econ(10, 50)}
        out = Y.split_gdp(10**9, self.GVA, pw)
        self.assertEqual(sum(out.values()), 10**9)
        self.assertGreater(out["P1"], out["P2"])

    def test_single_powiat_gets_everything(self):
        self.assertEqual(Y.split_gdp(538_008_000_000, self.GVA, {"1465": powiat_econ(1, 1)}), {"1465": 538_008_000_000})


class MetroRuleTest(unittest.TestCase):
    def test_powiat_joins_when_at_least_half_of_residents_live_in_fua_gminas(self):
        gminas = {"AAAA": {"AAAA011": 60, "AAAA022": 40}, "BBBB": {"BBBB011": 50, "BBBB022": 50}, "CCCC": {"CCCC011": 49, "CCCC022": 51}}
        fua = [{"teryt6": "AAAA01", "fua_id": "F1"}, {"teryt6": "BBBB01", "fua_id": "F1"}, {"teryt6": "CCCC01", "fua_id": "F1"}]
        self.assertEqual(C.assign_metros(gminas, fua), {"AAAA": "F1", "BBBB": "F1"})

    def test_a_powiat_takes_the_fua_holding_more_of_its_people(self):
        gminas = {"AAAA": {"AAAA011": 40, "AAAA022": 60}}
        fua = [{"teryt6": "AAAA01", "fua_id": "F1"}, {"teryt6": "AAAA02", "fua_id": "F2"}]
        self.assertEqual(C.assign_metros(gminas, fua), {"AAAA": "F2"})

    def test_ratio_flag(self):
        self.assertEqual(C.ratio_flag(0.79), "ratio_out_of_range")
        self.assertEqual(C.ratio_flag(1.26), "ratio_out_of_range")
        self.assertIsNone(C.ratio_flag(1.0))
        self.assertIsNone(C.ratio_flag(0.8))


class FootprintRuleTest(unittest.TestCase):
    def test_majority_and_threshold_and_own_cell(self):
        samples = {1: ["A"] * 7, 2: ["A"] * 4 + ["B"] * 3, 3: ["A"] * 3 + ["B"] * 4, 4: ["A"] * 7, 5: ["A"] * 7}
        uf = {1: 80, 2: 40, 3: 90, 4: 5, 5: 0}
        fp = C.footprints(samples, uf, threshold=30, own={"A": 5, "B": 3})
        self.assertEqual(fp["A"], [1, 2, 5])
        self.assertEqual(fp["B"], [3])
        self.assertEqual(C.footprints(samples, uf, 30, {"A": 4})["A"], [1, 2, 4])


@unittest.skipUnless((INTERIM / "pl_gus_praca.json").exists(), "interims not built")
class YieldsTest(unittest.TestCase):
    def test_yield_sums_and_nulls(self):
        jobs = {s: i + 1 for i, s in enumerate(Y.SECTIONS)}
        y = Y.yields_from_jobs(jobs, gdp=123)
        self.assertEqual((y["food"], y["production"], y["science"], y["culture"], y["gold"]),
                         (1, 2 + 3 + 4 + 5 + 6, 10 + 13, 18, 123))
        jobs["D"] = None
        self.assertIsNone(Y.yields_from_jobs(jobs, gdp=1)["production"])
        self.assertEqual(Y.yields_from_jobs(jobs, gdp=None)["gold"], None)


def _load_web(name):
    p = WEB_DATA / name
    if not p.exists():
        raise unittest.SkipTest(f"{name} not built")
    return json.loads(p.read_text())


def _interim(name):
    p = INTERIM / f"{name}.json"
    if not p.exists():
        raise unittest.SkipTest(f"{name} interim missing")
    return json.loads(p.read_text())["data"]


SIX = {"1465": "Warszawa", "1261": "Kraków", "1061": "Łódź", "0264": "Wrocław", "3064": "Poznań", "3262": "Szczecin"}


class CitiesDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = _load_web("cities.json")
        if not cls.rows or cls.rows[0].get("tier") != "city":
            raise unittest.SkipTest("cities.json is not the Polish powiat file yet")
        cls.cities = [c for c in cls.rows if c["tier"] == "city"]
        cls.towns = [c for c in cls.rows if c["tier"] == "town"]
        cls.by_id = {c["id"]: c for c in cls.cities}
        cls.lud = _interim("pl_gus_ludnosc")
        cls.praca = _interim("pl_gus_praca")
        cls.dbw = _interim("pl_dbw")
        cls.world = _load_web("world.json")

    def test_counts_and_ids(self):
        self.assertEqual(len(self.cities), 380)
        self.assertEqual(sum(c["powiat_rights"] for c in self.cities), 66)
        self.assertTrue(all(len(c["id"]) == 4 for c in self.cities))
        self.assertTrue(all(len(t["id"]) == 7 and t["city"] in self.by_id for t in self.towns))
        self.assertEqual(len({c["id"] for c in self.rows}), len(self.rows))
        pops = [c["population"] for c in self.cities]
        self.assertEqual(pops, sorted(pops, reverse=True))
        seats = {c["seat"] for c in self.cities}
        self.assertTrue(seats.isdisjoint(t["id"] for t in self.towns))
        self.assertEqual(len(self.towns) + len(seats), 1026 + 1)

    def test_population_sums_to_the_nation(self):
        nation = _load_web("nation.json")
        total = sum(c["population"] for c in self.cities)
        self.assertEqual(total, self.lud["national"]["population"])
        self.assertEqual(nation["nation"]["population"], total)
        self.assertEqual(nation["population_date"], "2026-06-30")
        self.assertEqual((nation["year"], nation["currency"]), (2026, "PLN"))
        for c in self.cities:
            self.assertEqual(c["population"], sum(self.lud["gminas"][g]["population"] for g in c["counties"]), c["id"])

    def test_the_six_podregion_cities_carry_the_official_numbers(self):
        pod = {p["powiats"][0]: p["code"] for p in self.dbw["podregions"] if len(p["powiats"]) == 1}
        for code, name in SIX.items():
            c = self.by_id[code]
            self.assertEqual(c["name"], name)
            self.assertEqual(c["population"], sum(self.lud["gminas"][g]["population"] for g in self.lud["gminas"] if g[:4] == code))
            self.assertEqual(c["employed"], self.praca["powiats"][code]["total"])
            self.assertEqual(c["gdp"], self.dbw["gdp"]["podregion"][pod[code]]["gdp_mln_pln"] * 10**6)
            self.assertIs(c["gdp_estimated"], False)
            self.assertEqual((c["gdp_level"], c["gdp_year"]), ("podregion", 2024))
        w = self.by_id["1465"]
        self.assertEqual((w["population"], w["employed"], w["gdp"]), (1_866_929, 941_200, 538_008_000_000))
        self.assertEqual(w["yields"]["gold"], w["gdp"])
        self.assertTrue(w["capital"] and sum(c["capital"] for c in self.cities) == 1)

    def test_gdp_of_cities_sums_to_each_podregion_and_the_nation(self):
        total = 0
        for p in self.dbw["podregions"]:
            want = self.dbw["gdp"]["podregion"][p["code"]]["gdp_mln_pln"] * 10**6
            got = [self.by_id[x] for x in p["powiats"]]
            self.assertEqual(sum(c["gdp"] for c in got), want, p["name"])
            exact = len(p["powiats"]) == 1
            self.assertTrue(all(c["gdp_estimated"] is not exact for c in got), p["name"])
            self.assertTrue(all(c["gdp_level"] == ("podregion" if exact else "podregion_share") for c in got))
            total += want
        nation = _load_web("nation.json")
        self.assertEqual(nation["nation"]["gdp"], total)
        self.assertEqual(sum(c["gdp"] for c in self.cities), total)

    def test_seat_lies_in_its_powiat_cell_or_shares_one(self):
        w, world = self.world, _interim("_world")
        spits = {x["cell"] for x in w["spits"]}
        for c in self.cities:
            cell = c["cell"]
            self.assertTrue(w["owner"][cell] >= 0 or cell in spits, c["id"])
            self.assertIn(cell, c["footprint"])
            if c.get("shared_cell"):
                self.assertEqual(c["placement"], "shared", c["id"])
            elif c["placement"] != "spit":
                own = {world["powiaty"][world["county_powiat"][i]] for i in world["county_samples"][cell] if i >= 0}
                self.assertIn(c["id"], own, (c["id"], c["name"], c["placement"]))
        by_cell = Counter(c["cell"] for c in self.cities if not c.get("shared_cell"))
        self.assertTrue(all(n == 1 for n in by_cell.values()))
        for c in self.cities:
            self.assertIn(c["seat"], c["counties"])
            self.assertEqual(c["seat"][:4], c["id"])

    def test_footprints(self):
        w = self.by_id["1465"]
        self.assertEqual(len(w["footprint"]), 7)
        zgm = next(m for m in _load_web("metros.json")["metros"] if m["name"] == "Katowice")
        cells = {x for p in zgm["members"] for x in self.by_id[p]["footprint"]}
        todo, seen = [next(iter(cells))], set()
        while todo:
            a = todo.pop()
            if a in seen:
                continue
            seen.add(a)
            todo += [n for n in GRID.neighbours(a) if n in cells]
        self.assertEqual(seen, cells, "the Upper Silesian cities are not one continuous built-up area")
        small = [c for c in self.cities if c["seat_population"] < 20000]
        self.assertGreaterEqual(sum(len(c["footprint"]) == 1 for c in small), 0.85 * len(small))
        for c in self.cities:
            self.assertEqual(c["footprint"], sorted(set(c["footprint"])))
            for cell in c["footprint"]:
                if cell != c["cell"]:
                    self.assertGreaterEqual(self.world["pct"]["urban_fabric"][cell], C.FOOTPRINT_MIN)

    def test_banner_population_is_the_seats(self):
        w = self.by_id["1465"]
        self.assertEqual(w["seat_population"], w["population"])
        for c in self.cities:
            self.assertTrue(c["seat_population"] and c["seat_name"], c["id"])

    def test_towns_are_plain(self):
        for t in self.towns:
            self.assertEqual(t["seat"] if "seat" in t else None, None)
            self.assertEqual(t["level_population"], "town")
            self.assertEqual(t["footprint"], [t["cell"]])
            self.assertTrue(all(t[k] is None for k in ("yields", "jobs", "gdp", "employed", "growth", "pop_series")))
            self.assertEqual(t["city"], t["id"][:4])
            self.assertEqual(list(t["ranks"]), ["population"])
        self.assertEqual(sorted(t["ranks"]["population"] for t in self.towns), list(range(1, len(self.towns) + 1)))

    def test_metros(self):
        metros = _load_web("metros.json")
        ms = metros["metros"]
        self.assertEqual(len(ms), 55)
        self.assertEqual([m["id"] for m in ms], [f"PL{i:03d}" for i in range(1, 56)])
        self.assertEqual([m["population"] for m in ms], sorted((m["population"] for m in ms), reverse=True))
        seen = []
        for m in ms:
            self.assertEqual(m["members"][0], m["core"])
            seen += m["members"]
            self.assertEqual(m["population"], sum(self.by_id[x]["population"] for x in m["members"]))
            self.assertEqual(m["flag"] == "ratio_out_of_range", not 0.8 <= m["ratio"] <= 1.25)
            for x in m["members"]:
                self.assertEqual((self.by_id[x]["metro"], self.by_id[x]["metro_id"]), (True, m["id"]))
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(sum(c["metro"] for c in self.cities), len(seen))
        self.assertEqual(self.by_id["1465"]["metro_id"], "PL001")

    def test_voivodeship_seat_keys(self):
        seats = [c for c in self.cities if c["voivodeship_seat"]]
        self.assertEqual(len(seats), 18)
        roles = Counter(c["voivodeship_seat_role"] for c in seats)
        self.assertEqual(roles, {"both": 14, "voivode": 2, "marshal": 2})
        for c in self.cities:
            if not c["voivodeship_seat"]:
                self.assertIsNone(c["voivodeship_seat_role"], c["id"])
            self.assertTrue(c["powiat_rights"] or not c["voivodeship_seat"], c["id"])
        self.assertEqual(self.by_id["1465"]["voivodeship_seat_role"], "both")
        for t in self.towns:
            self.assertNotIn("voivodeship_seat", t)
            self.assertNotIn("voivodeship_seat_role", t)

    def test_tri_city_split_is_eurostats_own(self):
        fua = _interim("pl_fua")["gminas"]
        ids = {g["fua_id"]: g["fua_name"] for g in fua if g["fua_name"] in ("Gdańsk", "Gdynia")}
        self.assertEqual(ids, {"PL006F": "Gdańsk", "PL053F": "Gdynia"})
        text = _load_web("metros.json")
        self.assertIn("Gdynia", text["rule"])
        self.assertIn("PL053F", text["rule_pl"])

    def test_ranks_and_peers_stay_inside_the_tier(self):
        self.assertEqual(sorted(c["ranks"]["population"] for c in self.cities), list(range(1, 381)))
        for c in self.cities:
            self.assertEqual(len(c["peers"]), 5)
            self.assertTrue(all(p in self.by_id and p != c["id"] for p in c["peers"]))

    def test_yields_and_jobs_follow_table_26(self):
        c = self.by_id["1465"]
        s = self.praca["powiats"]["1465"]["sections"]
        self.assertEqual(c["jobs"], {k: s[k] for k in Y.SECTIONS})
        self.assertEqual(c["yields"]["food"], s["A"])
        self.assertEqual(c["yields"]["production"], sum(s[k] for k in "BCDEF"))
        self.assertEqual((c["yields"]["science"], c["yields"]["culture"]), (s["J"] + s["M"], s["R"]))
        for pid, d in self.praca["powiats"].items():
            for sec, v in d["sections"].items():
                if v is None:
                    self.assertIsNone(self.by_id[pid]["jobs"][sec], (pid, sec))
            c = self.by_id[pid]
            self.assertEqual(c["jobs_suppressed"], [k for k, v in d["sections"].items() if v is None], pid)
            lower = any(d["sections"][k] is None for k in "BCDEF")
            self.assertEqual(c["production_lower_bound"], lower, pid)
            self.assertEqual(c["yields"]["production"], sum(d["sections"][k] or 0 for k in "BCDEF"), pid)

    def test_nation_json(self):
        n = _load_web("nation.json")
        self.assertEqual([y["key"] for y in n["yields"]], ["food", "production", "gold", "science", "culture"])
        self.assertEqual({y["key"]: y["unit"] for y in n["yields"]}["gold"], "PLN")
        self.assertEqual(set(n["rules"]),
                         {"cell", "taken", "peers", "ranks", "unit", "seat", "production", "footprint", "gdp", "growth", "metro",
                          "powiat_name"})
        pl = self.praca["poland"]
        self.assertEqual(n["nation"]["jobs"], pl["sections"])
        self.assertEqual(n["nation"]["yields"]["production"], sum(pl["sections"][k] for k in "BCDEF"))
        self.assertEqual((n["nation"]["production_level"], n["nation"]["production_lower_bound"]), ("published", False))
        self.assertEqual({c["seat_source"]["source"] for c in self.cities}, {"pl_siedziby"})
        self.assertEqual(sum(c["production_lower_bound"] for c in self.cities), 8)
        self.assertEqual(n["gdp_vintage"], "GUS DBW 2024")
        self.assertEqual(set(n["industries"]), set(Y.SECTIONS))
        self.assertIn("growth_years", n["nation"])
        self.assertEqual(n["nation"]["growth_years"], [2021, 2025])


@unittest.skipUnless((INTERIM / "pl_prg.json").exists(), "interims not built")
class PowiatNameDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prg = {p["teryt"]: p["name"] for p in json.loads((INTERIM / "pl_prg.json").read_text())["data"]["powiaty"]}
        cls.cities = _load_web("cities.json")

    def test_wolomin_and_warszawa(self):
        wolomin = next(c for c in self.cities if c["tier"] == "city" and c["name"] == "Wołomin")
        self.assertEqual(wolomin["powiat_name"], "powiat wołomiński")
        warszawa = next(c for c in self.cities if c["id"] == "1465")
        self.assertIsNone(warszawa["powiat_name"])

    def test_every_land_powiat_has_a_name_from_prg(self):
        land = [c for c in self.cities if c["tier"] == "city" and not c["powiat_rights"]]
        self.assertEqual(len(land), 314)
        for c in land:
            self.assertEqual(c["powiat_name"], self.prg[c["id"]], c["id"])

    def test_rights_cities_have_null_and_towns_have_no_key(self):
        for c in self.cities:
            self.assertNotIn("powiat_name_en", c, c["id"])
            if c["tier"] == "city":
                self.assertIn("powiat_name", c)
                self.assertEqual(c["powiat_name"] is None, c["powiat_rights"], c["id"])
            else:
                self.assertNotIn("powiat_name", c, c["id"])

    def test_names_are_unique_per_voivodeship(self):
        seen = {}
        for c in self.cities:
            if c["tier"] == "city" and not c["powiat_rights"]:
                key = (c["states"][0], c["powiat_name"])
                self.assertNotIn(key, seen, key)
                seen[key] = c["id"]


def _nonempty(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


class IndicatorRanksTest(unittest.TestCase):
    def test_desc_with_ties_and_null(self):
        from pipeline.build.indicators import competition_ranks
        got = competition_ranks({"a": 5, "b": 3, "c": 3, "d": None, "e": 1}, "desc")
        self.assertEqual(got, {"a": 1, "b": 2, "c": 2, "d": None, "e": 4})

    def test_asc_starts_with_the_lowest(self):
        from pipeline.build.indicators import competition_ranks
        got = competition_ranks({"a": 5, "b": 3, "c": 3, "e": 1}, "asc")
        self.assertEqual(got, {"e": 1, "b": 2, "c": 2, "a": 4})

    def test_a_direction_must_be_known(self):
        from pipeline.build.indicators import competition_ranks
        with self.assertRaises(ValueError):
            competition_ranks({"a": 1}, "up")


class IndicatorsDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = _load_web("cities.json")
        if not rows or rows[0].get("tier") != "city" or "indicators" not in rows[0]:
            raise unittest.SkipTest("cities.json has no indicators yet")
        cls.cities = [c for c in rows if c["tier"] == "city"]
        cls.by_id = {c["id"]: c for c in cls.cities}
        cls.defs = _load_web("nation.json")["indicators"]
        cls.ids = [d["id"] for d in cls.defs]

    def test_every_city_has_every_indicator_and_rank(self):
        self.assertEqual(len(self.cities), 380)
        for c in self.cities:
            self.assertEqual(list(c["indicators"]), self.ids, c["id"])
            self.assertEqual(list(c["indicator_ranks"]), self.ids, c["id"])
            self.assertTrue(set(c["indicator_flags"]) <= set(self.ids), c["id"])
        for c in self.cities:
            self.assertEqual(list(c["ranks"]), C.RANK_KEYS)

    def test_ranks_are_a_competition_ranking_of_the_non_null_values(self):
        for d in self.defs:
            i = d["id"]
            vals = {c["id"]: c["indicators"][i] for c in self.cities}
            sign = -1 if d["direction"] == "desc" else 1
            order = sorted((v for v in vals.values() if v is not None), key=lambda v: sign * v)
            for c in self.cities:
                v, r = vals[c["id"]], c["indicator_ranks"][i]
                if v is None:
                    self.assertIsNone(r, (i, c["id"]))
                else:
                    self.assertEqual(r, 1 + sum(1 for o in order if sign * o < sign * v), (i, c["id"]))

    def test_every_indicator_ranks_most_of_the_380(self):
        for d in self.defs:
            n = sum(1 for c in self.cities if c["indicators"][d["id"]] is not None)
            self.assertGreaterEqual(n, 360, d["id"])

    def test_warszawa_has_the_highest_median_wage(self):
        self.assertEqual(self.by_id["1465"]["indicator_ranks"]["median_wage"], 1)

    def test_unemployment_rank_one_is_the_lowest_rate(self):
        low = min(c["indicators"]["unemployment"] for c in self.cities if c["indicators"]["unemployment"] is not None)
        top = [c for c in self.cities if c["indicator_ranks"]["unemployment"] == 1]
        self.assertTrue(top and all(c["indicators"]["unemployment"] == low for c in top))

    def test_youngest_and_oldest_are_mirror_orders(self):
        young = [c for c in self.cities if c["indicators"]["median_age_youngest"] is not None]
        for c in young:
            self.assertEqual(c["indicators"]["median_age_youngest"], c["indicators"]["median_age_oldest"])
        for a, b in zip(young, young[1:]):
            ya, yb = a["indicator_ranks"]["median_age_youngest"], b["indicator_ranks"]["median_age_youngest"]
            oa, ob = a["indicator_ranks"]["median_age_oldest"], b["indicator_ranks"]["median_age_oldest"]
            self.assertEqual((ya > yb) - (ya < yb), -((oa > ob) - (oa < ob)))

    def test_flags_follow_the_estimates(self):
        for c in self.cities:
            self.assertEqual(c["indicator_flags"].get("gdp_per_capita") == "estimated", c["gdp_estimated"], c["id"])
            self.assertEqual(c["indicator_flags"].get("workers_production") == "lower_bound",
                             c["production_lower_bound"], c["id"])

    def test_definitions_are_complete_and_sourced(self):
        known = {s["id"] for s in _load_web("sources.json")}
        for d in self.defs:
            for k in ("label", "label_pl", "unit", "unit_pl", "note", "note_pl"):
                self.assertTrue(_nonempty(d[k]), (d["id"], k))
            self.assertIn(d["direction"], ("desc", "asc"))
            self.assertIn(d["level"], ("powiat", "podregion", "gmina_to_powiat", "hex"))
            self.assertIn(d["source"], known)
            self.assertIn(d["estimated"], (True, False, "city"))
            self.assertIsInstance(d["year"], int)


class PolishTextsTest(unittest.TestCase):
    def test_rule_wording_has_the_same_keys_as_english(self):
        self.assertEqual(set(C.CITY_RULES_PL), set(C.CITY_RULES))
        self.assertTrue(all(_nonempty(v) for v in C.CITY_RULES_PL.values()))
        self.assertEqual(set(C.YIELDS_PL), {y["key"] for y in Y.YIELDS})
        self.assertEqual(set(C.INDUSTRIES_PL), set(Y.INDUSTRIES))

    def test_built_files_carry_every_pl_field(self):
        for city in _load_web("cities.json"):
            self.assertTrue(_nonempty(city["full_pl"]), city["id"])
        self.assertTrue(_nonempty(_load_web("metros.json")["rule_pl"]))
        n = _load_web("nation.json")
        for y in n["yields"]:
            for field in ("label", "description", "unit"):
                self.assertTrue(_nonempty(y[field + "_pl"]), f"yields {y['key']} {field}")
        self.assertEqual(set(n["industries_pl"]), set(n["industries"]))
        self.assertTrue(all(_nonempty(v) for v in n["industries_pl"].values()))
        self.assertEqual(set(n["rules_pl"]), set(n["rules"]))
        self.assertTrue(all(_nonempty(v) for v in n["rules_pl"].values()))


if __name__ == "__main__":
    unittest.main()


class IndicatorComparabilityTest(unittest.TestCase):
    def test_commute_is_marked_not_comparable(self):
        from pipeline.build import indicators as I
        by = {d["id"]: d for d in I.INDICATORS}
        self.assertFalse(by["commute_out"]["comparable"])
        self.assertEqual(by["commute_out"]["not_comparable_between"], ["city_with_powiat_rights", "land_powiat"])
        self.assertTrue(all(d["comparable"] for i, d in by.items() if i != "commute_out"))
