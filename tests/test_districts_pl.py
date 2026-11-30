import json
import re
import unittest

from pipeline.build import districts as dist
from pipeline.core.country import GRID, PROJECTION
from pipeline.core.paths import INTERIM, WEB_DATA
from pipeline.core.store import load_interim

PROCESS_WORDS = r"\b(plan|planned|budget|stage|null)\b"

SECTIONS = "ABCDEFGHIJKLMNOPQRS"
NAT = {"total": 1_000_000, "sections": {s: 50_000 for s in SECTIONS} | {"J": 30_000, "D": 5_000, "E": 10_000}}


def jobs(**kw):
    return {s: kw.get(s, 0) for s in SECTIONS}


class EnglishTextsTest(unittest.TestCase):
    def test_english_texts_say_no_planning_or_null_words(self):
        pattern = re.compile(PROCESS_WORDS, re.IGNORECASE)
        self.assertEqual([k for k, v in dist.TEXTS.items() if pattern.search(v["en"])], [])


class SumsTest(unittest.TestCase):
    def test_withheld_sections_add_nothing_and_are_counted(self):
        emp, sup = dist.sums([jobs(J=100) | {"M": None}], "JM")
        self.assertEqual((emp, sup), (100, 1))

    def test_no_disclosed_section_is_none_not_zero(self):
        self.assertEqual(dist.sums([{"J": None, "M": None}], "JM"), (None, 2))

    def test_members_add_up(self):
        self.assertEqual(dist.sums([jobs(J=5), jobs(J=7) | {"M": None}], "JM"), (12, 1))


class EvaluateTest(unittest.TestCase):
    def test_broad_district_needs_lq_and_jobs(self):
        j = jobs(K=3000, G=20000)
        ids = {d["id"]: d for d in dist.evaluate([j], 23000, NAT)}
        self.assertEqual(ids["commercial_hub"]["via"], "broad")
        self.assertAlmostEqual(ids["commercial_hub"]["lq"], (3000 / 23000) / 0.05, places=2)
        self.assertNotIn("theater_square", ids)

    def test_a_small_city_passes_on_one_percent_of_its_jobs_but_not_below(self):
        nat = {"total": 1_000_000, "sections": {**NAT["sections"], "R": 5000}}
        self.assertIn("theater_square", {d["id"] for d in dist.evaluate([jobs(R=120, G=9880)], 10000, nat)})
        self.assertNotIn("theater_square", {d["id"] for d in dist.evaluate([jobs(R=90, G=9910)], 10000, nat)})

    def test_specialty_makes_a_district_when_the_sum_is_diluted(self):
        j = jobs(J=6000, M=0, G=10000)
        got = {d["id"]: d for d in dist.evaluate([j], 100000, NAT)}
        self.assertNotIn("campus", {k for k, d in got.items() if d["via"] == "specialty"})
        j = jobs(J=6000)
        nat = {"total": 1_000_000, "sections": {**NAT["sections"], "J": 6000}}
        got = {d["id"]: d for d in dist.evaluate([j], 100000, nat)}
        self.assertEqual(got["campus"]["sub"], "J")
        self.assertGreaterEqual(got["campus"]["sub_lq"], 3)

    def test_lower_bound_when_a_section_is_withheld(self):
        j = jobs(D=3000, G=1000) | {"E": None}
        d = {x["id"]: x for x in dist.evaluate([j], 10000, NAT)}["aqueduct"]
        self.assertEqual((d["suppressed"], d["lower_bound"]), (1, True))

    def test_strongest_first_and_at_most_five(self):
        j = jobs(K=2000, R=2000, I=2000, O=2000, J=2000, M=2000, C=2000, D=2000)
        out = dist.evaluate([j], 16000 + 1000, NAT)
        self.assertEqual(len(out), 5)
        self.assertEqual([d["strength"] for d in out], sorted((d["strength"] for d in out), reverse=True))

    def test_no_district_for_harbor_aerodrome_encampment(self):
        out = dist.evaluate([jobs(H=9000)], 10000, NAT)
        self.assertEqual(out, [])


class BadgeTest(unittest.TestCase):
    def test_extreme_district_beats_the_strongest(self):
        a = {"id": "commercial_hub", "lq": 2.0, "share": 0.3, "strength": 5000}
        b = {"id": "aqueduct", "lq": 8.0, "share": 0.05, "strength": 900}
        self.assertEqual(dist.badge_district([a, b])["id"], "aqueduct")
        self.assertEqual(dist.badge_district([a])["id"], "commercial_hub")
        self.assertIsNone(dist.badge_district([]))


class Clc121Test(unittest.TestCase):
    def test_share_is_measured_per_hex_from_the_raster(self):
        lon0, lat0, d = 20.5, 52.6, 0.0025
        n = 160
        legend = {"c": 121, "a": 111}
        rows = ["".join("c" if j < n // 2 else "a" for j in range(n)) for _ in range(n)]
        clc = {"lon0": lon0, "lat0": lat0, "dlon": d, "dlat": d, "cols": n, "rows": rows, "legend": legend, "nodata": "."}
        x, y = PROJECTION(20.7, 52.4)
        west = GRID.cell_at(*PROJECTION(20.55, 52.4))
        east = GRID.cell_at(*PROJECTION(20.85, 52.4))
        got = dist.clc_121_shares(clc, GRID, PROJECTION, [west, east])
        self.assertGreater(got[west], 0.9)
        self.assertLess(got[east], 0.1)

    def test_a_hex_outside_the_raster_has_no_share(self):
        clc = {"lon0": 20.0, "lat0": 52.0, "dlon": 0.0025, "dlat": 0.0025, "cols": 4, "rows": ["cccc"] * 4, "legend": {"c": 121}, "nodata": "."}
        cell = GRID.cell_at(*PROJECTION(15.0, 50.0))
        self.assertIsNone(dist.clc_121_shares(clc, GRID, PROJECTION, [cell])[cell])


class SiteTest(unittest.TestCase):
    def test_water_next_to_cell(self):
        water = [0] * GRID.size
        water[GRID.neighbours(500)[2]] = 1
        self.assertTrue(dist.next_to_water(GRID, water, 500))
        self.assertFalse(dist.next_to_water(GRID, water, 3000))


SQUARE = lambda a, b, c, d: [[a, b], [c, b], [c, d], [a, d], [a, b]]


class PowiatIndexTest(unittest.TestCase):
    def test_a_ring_powiat_hole_leaves_the_point_to_the_city_inside(self):
        idx = dist.PowiatIndex([
            {"teryt": "3021", "rings": [SQUARE(0, 0, 10, 10), SQUARE(4, 4, 6, 6)]},
            {"teryt": "3064", "rings": [SQUARE(4, 4, 6, 6)]},
        ])
        self.assertEqual(idx.at(5, 5), "3064")
        self.assertEqual(idx.at(1, 1), "3021")
        self.assertIsNone(idx.at(20, 20))


class SeatsTest(unittest.TestCase):
    def test_eighteen_seats_each_with_a_named_legal_basis(self):
        self.assertEqual(len(dist.SEATS), 18)
        for name in ("Bydgoszcz", "Gorzów Wielkopolski", "Toruń", "Zielona Góra", "Kraków", "Warszawa"):
            self.assertIn(name, dist.SEATS)
        self.assertEqual(dist.SEATS["Bydgoszcz"], ("voivode",))
        self.assertEqual(dist.SEATS["Toruń"], ("marshal",))
        self.assertEqual(dist.SEATS["Gorzów Wielkopolski"], ("voivode",))
        self.assertEqual(dist.SEATS["Zielona Góra"], ("marshal",))
        for roles in dist.SEATS.values():
            for role in roles:
                self.assertIn("ustawa", dist.SEAT_BASIS[role].lower())
        self.assertEqual(sum("voivode" in r for r in dist.SEATS.values()), 16)
        self.assertEqual(sum("marshal" in r for r in dist.SEATS.values()), 16)


class SiteSourceNamesTest(unittest.TestCase):
    def test_every_site_source_code_has_both_names(self):
        for code in dist.SITE_SOURCES:
            self.assertTrue(dist.TEXTS[f"site_source.{code}"]["en"], code)
            self.assertTrue(dist.TEXTS[f"site_source.{code}"]["pl"], code)
        self.assertEqual(dist.site_source_name("radon"),
                         ("RAD-on, register of universities", "RAD-on, rejestr uczelni"))


class AcademicTest(unittest.TestCase):
    def test_a_city_has_an_academic_university_only_in_the_powiat_of_its_seat(self):
        cities = [{"id": "0463", "seat_name": "Toruń", "seat": "0463011"}, {"id": "1465", "seat_name": "Warszawa", "seat": "1465011"},
                  {"id": "1470", "seat_name": "Wołomin", "seat": "1472011"}]
        got = dist.academic_by_powiat(cities, {"Toruń": ["Uniwersytet Mikołaja Kopernika w Toruniu"], "Wołomin": ["Szkoła"]})
        self.assertEqual(got, {"0463": ["Uniwersytet Mikołaja Kopernika w Toruniu"]})


class GateTest(unittest.TestCase):
    ind = {"id": "industrial_zone", "lq": 0.8, "via": "specialty", "sub": "B", "sub_lq": 4.0}

    def test_a_weak_industrial_zone_needs_a_mine_in_the_powiat(self):
        self.assertIsNone(dist.industrial_gate(self.ind, mines=0))
        self.assertEqual(dist.industrial_gate(self.ind, mines=1), "register")

    def test_a_broad_industrial_zone_passes_without_a_mine(self):
        self.assertEqual(dist.industrial_gate({**self.ind, "via": "broad", "lq": 1.9, "sub": "C"}, mines=0), "gus")

    def test_a_specialty_in_manufacturing_alone_is_not_a_zone(self):
        self.assertIsNone(dist.industrial_gate({**self.ind, "sub": "C"}, mines=3))


BUILT = WEB_DATA / "districts.json"


@unittest.skipUnless(BUILT.exists() and (WEB_DATA / "cities.json").exists(), "run: pipeline build districts")
class BuiltTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(BUILT.read_text())
        cls.cities = {c["id"]: c for c in json.loads((WEB_DATA / "cities.json").read_text())}
        cls.infra = json.loads((WEB_DATA / "infrastructure.json").read_text())

    def entry(self, city, did):
        return next((e for e in self.d["cities"][city]["districts"] if e["id"] == did), None)

    def test_catalog_has_the_ten_ids_and_the_military_rule(self):
        self.assertEqual([c["id"] for c in self.d["catalog"]], dist.IDS)
        cat = next(c for c in self.d["catalog"] if c["id"] == "encampment")
        self.assertIn("The site shown is the first garrison", cat["site_rule"])
        self.assertNotIn("military layer", cat["site_rule"])
        self.assertTrue(cat["name_pl"] and cat["site_rule_pl"])

    def test_encampment_districts_stand_on_the_military_site(self):
        mil = json.loads((WEB_DATA / "military.json").read_text())
        sites = {i["id"]: i for i in mil["installations"]}
        got = {cid: e for cid, c in self.d["cities"].items() for e in c["districts"] if e["id"] == "encampment"}
        self.assertEqual(set(got), {e["city"] for e in mil["encampments"]})
        for e in mil["encampments"]:
            d = got[e["city"]]
            self.assertEqual((d["cell"], d["basis"], d["site_source"]), (sites[e["site"]]["cell"], "rejestr", e["site_source"]))
            badge = self.d["cities"][e["city"]]["badge"]
            if e["tier"] == "fortress":
                self.assertEqual((badge["label"], badge["label_pl"]), ("Fortress", "Twierdza"))

    def test_no_motor_city_and_no_plant_list(self):
        self.assertFalse(hasattr(dist, "PLANTS"))
        for c in self.d["cities"].values():
            self.assertNotEqual((c["badge"] or {}).get("label"), "Motor city")
            self.assertTrue(all(e["site_source"] != "plant_list" for e in c["districts"]))

    def test_380_cities_and_no_towns(self):
        ids = {k for k, c in self.cities.items() if c["tier"] == "city"}
        self.assertEqual(set(self.d["cities"]), ids)
        self.assertIsNone(self.d["counties"])

    def test_warsaw_aerodrome_stands_on_the_airport_cell(self):
        epwa = next(a for a in self.infra["airports"] if a["id"] == "EPWA")
        e = self.entry("1465", "aerodrome")
        self.assertEqual((e["cell"], e["basis"], e["site_source"]), (epwa["cell"], "rejestr", "ourairports"))
        self.assertIsNone(e["lq"])
        self.assertEqual(e["site_value"], epwa["passengers"])

    def test_gdansk_harbor_is_on_or_next_to_a_water_hex(self):
        e = self.entry("2261", "harbor")
        self.assertEqual(e["cell"], next(p for p in self.infra["ports"] if p["id"] == "gdansk")["cell"])
        world = json.loads((WEB_DATA / "world.json").read_text())
        self.assertTrue(dist.next_to_water(GRID, world["water"], e["cell"]))

    def test_krakow_campus_is_on_a_university_hex(self):
        u = json.loads((INTERIM / "radon.json").read_text())["data"]["universities"]["Kraków"]
        want = GRID.cell_at(*PROJECTION(u["lon"], u["lat"]))
        e = self.entry("1261", "campus")
        self.assertEqual((e["cell"], e["site_source"]), (want, "radon"))
        self.assertIn("Jagielloński", e["site_name"])

    def test_every_entry_has_a_cell_and_a_site_source(self):
        for cid, row in self.d["cities"].items():
            for e in row["districts"]:
                self.assertTrue(0 <= e["cell"] < GRID.size, (cid, e["id"]))
                self.assertIn(e["site_source"], dist.SITE_SOURCES, (cid, e["id"]))
                self.assertIn(e["basis"], ("gus", "rejestr"))
                if e["basis"] == "gus":
                    self.assertIsNotNone(e["lq"], (cid, e["id"]))

    def test_capital_badge_and_warsaw_metro(self):
        self.assertEqual(self.d["cities"]["1465"]["badge"]["label"], "Capital city")
        m = self.d["metros"]["PL001"]
        self.assertGreater(m["emp"], self.d["cities"]["1465"]["emp"])

    def city(self, name, rights=None):
        rows = [c for c in self.cities.values() if c["tier"] == "city" and c["name"] == name
                and (rights is None or c["powiat_rights"] == rights)]
        self.assertEqual(len(rows), 1, name)
        return rows[0]["id"]

    def test_every_seat_has_a_pinned_government_plaza_on_the_centre_hex(self):
        for name in dist.SEATS:
            c = self.city(name, True)
            e = self.entry(c, "government_plaza")
            self.assertIsNotNone(e, name)
            self.assertEqual((e["basis"], e["cell"], e["site_source"]), ("rejestr", self.cities[c]["cell"], "centre"), name)
        for name in ("Kraków", "Wrocław", "Łódź", "Poznań", "Gdańsk", "Bydgoszcz", "Katowice", "Toruń"):
            self.assertIsNotNone(self.entry(self.city(name, True), "government_plaza"), name)
        self.assertEqual(self.d["cities"]["1465"]["badge"]["label"], "Capital city")

    def test_only_seats_have_a_government_plaza(self):
        seats = {self.city(n, True) for n in dist.SEATS}
        got = {cid for cid, row in self.d["cities"].items() if any(e["id"] == "government_plaza" for e in row["districts"])}
        self.assertEqual(got, seats)

    def test_each_airport_stands_in_exactly_one_city_the_powiat_of_its_point(self):
        by_city = {}
        for cid, row in self.d["cities"].items():
            for e in row["districts"]:
                if e["id"] == "aerodrome":
                    by_city.setdefault(e["site_name"], []).append(cid)
        for name, cities in by_city.items():
            self.assertEqual(len(cities), 1, (name, cities))
        self.assertEqual(by_city["Poznań Ławica"], ["3064"])
        self.assertEqual(by_city["Wrocław Strachowice"], ["0264"])
        self.assertEqual(by_city["Kraków Balice"], ["1206"])
        idx = dist.PowiatIndex(load_interim("pl_prg")["powiaty"])
        for a in self.infra["airports"]:
            if a["name"] in by_city:
                point = idx.at(*PROJECTION.inverse(a["x"], a["y"]))
                self.assertIn(by_city[a["name"]][0], (point, a["city"]), a["name"])
        self.assertEqual(len(by_city["Gdańsk Rębiechowo"]), 1)

    def test_centre_districts_and_their_badges_only_in_cities_with_powiat_rights(self):
        centre = ("commercial_hub", "theater_square", "entertainment_complex")
        rights = {cid for cid, c in self.cities.items() if c["tier"] == "city" and c["powiat_rights"]}
        self.assertEqual(len(rights), 66)
        for cid, row in self.d["cities"].items():
            if cid in rights:
                continue
            self.assertEqual([e["id"] for e in row["districts"] if e["id"] in centre], [], cid)
            self.assertNotIn((row["badge"] or {}).get("district"), centre, cid)
        self.assertTrue(any(e["id"] in centre for cid in rights for e in self.d["cities"][cid]["districts"]))

    def test_campus_follows_an_academic_university_of_the_register(self):
        for name in ("Szczecin", "Toruń", "Olsztyn", "Bydgoszcz", "Kielce", "Białystok", "Częstochowa"):
            e = self.entry(self.city(name), "campus")
            self.assertIsNotNone(e, name)
            self.assertEqual((e["basis"], e["via"]), ("rejestr", "register"), name)
        for name in ("Wołomin", "Piaseczno", "Pruszków", "Wieliczka"):
            self.assertIsNone(self.entry(self.city(name), "campus"), name)
        for cid, row in self.d["cities"].items():
            if self.entry(cid, "campus") is None:
                self.assertNotEqual((row["badge"] or {}).get("district"), "campus", cid)

    def test_no_district_site_outside_the_powiat_of_its_object(self):
        idx = dist.PowiatIndex(load_interim("pl_prg")["powiaty"])
        res = json.loads((WEB_DATA / "resources.json").read_text())["items"]
        for cid, row in self.d["cities"].items():
            for e in row["districts"]:
                if e["site_source"] == "resources":
                    it = next(i for i in res if i["name"] == e["site_name"] and i["cell"] == e["cell"])
                    point = idx.at(*PROJECTION.inverse(it["x"], it["y"]))
                    self.assertIn(cid, (point, it["city"]), (cid, e["id"], e["site_name"]))
        kat = self.entry("2469", "industrial_zone")
        self.assertEqual((kat["basis"], kat["lq"], kat["site_source"]), ("rejestr", None, "resources"))

    def test_a_weak_industrial_zone_is_a_register_object_never_a_below_threshold_quotient(self):
        for cid, row in self.d["cities"].items():
            e = next((x for x in row["districts"] if x["id"] == "industrial_zone"), None)
            if e and e["basis"] == "gus":
                self.assertGreaterEqual(e["lq"], dist.MIN_LQ, cid)
            if e and e["basis"] == "rejestr":
                self.assertEqual(e["site_source"], "resources", cid)

    def test_aqueduct_only_with_a_power_plant_or_dam_in_the_powiat(self):
        idx = dist.PowiatIndex(load_interim("pl_prg")["powiaty"])
        res = json.loads((WEB_DATA / "resources.json").read_text())["items"]
        kinds = dist.DAM_TYPES + dist.PLANT_TYPES
        have = {c for i in res if i["type"] in kinds for c in (idx.at(*PROJECTION.inverse(i["x"], i["y"])), i["city"])}
        for cid, row in self.d["cities"].items():
            e = next((x for x in row["districts"] if x["id"] == "aqueduct"), None)
            if e:
                self.assertEqual(e["site_source"], "resources", cid)
                self.assertIn(cid, have, cid)
            if (row["badge"] or {}).get("district") == "aqueduct":
                self.assertIsNotNone(e, cid)

    def test_a_mining_town_has_a_mine_in_its_powiat(self):
        idx = dist.PowiatIndex(load_interim("pl_prg")["powiaty"])
        res = json.loads((WEB_DATA / "resources.json").read_text())["items"]
        mined = {c for i in res if i["type"] in dist.MINE_TYPES for c in (idx.at(*PROJECTION.inverse(i["x"], i["y"])), i["city"])}
        towns = [cid for cid, row in self.d["cities"].items() if (row["badge"] or {}).get("label") == "Mining town"]
        self.assertTrue(towns)
        for cid in towns:
            self.assertIn(cid, mined, cid)

    def test_port_and_airport_figures_carry_the_year_of_their_infrastructure_item(self):
        years = {("t", p["cell"]): p["year"] for p in self.infra["ports"]}
        years |= {("passengers", a["cell"]): a["year"] for a in self.infra["airports"]}
        seen = 0
        for scope in ("cities", "metros"):
            for key, row in self.d[scope].items():
                for e in row["districts"]:
                    if "site_value_unit" in e:
                        seen += 1
                        self.assertEqual(e.get("site_value_year"), years[(e["site_value_unit"], e["cell"])], (key, e["id"]))
        self.assertGreater(seen, 0)

    def test_every_district_names_its_site_source(self):
        names = {}
        for scope in ("cities", "metros"):
            for key, row in self.d[scope].items():
                for e in row["districts"]:
                    self.assertTrue(e["site_source_name"].strip(), (key, e["id"]))
                    self.assertTrue(e["site_source_name_pl"].strip(), (key, e["id"]))
                    names.setdefault(e["site_source"], set()).add((e["site_source_name"], e["site_source_name_pl"]))
        for src, v in names.items():
            self.assertEqual(len(v), 1, src)
        self.assertEqual(names["radon"], {("RAD-on, register of universities", "RAD-on, rejestr uczelni")})
        self.assertEqual(names["centre"], {("city centre hex", "heks centrum miasta")})

    def test_every_required_pl_field_is_non_empty(self):
        missing = []

        def need(where, base, pl):
            if base and not str(pl or "").strip():
                missing.append(where)

        rule = self.d["rule"]
        need("rule.text", rule["text"], rule["text_pl"])
        need("rule.site_note", rule["site_note"], rule["site_note_pl"])
        for c in self.d["catalog"]:
            cid = c["id"]
            for k in ("name", "description", "caveat", "site_rule"):
                need(f"{cid}.{k}", c[k], c[k + "_pl"])
            for s, text in c["sub"].items():
                need(f"{cid}.sub.{s}", text, c["sub_pl"].get(s))
            need(f"{cid}.badge.label", c["badge"]["label"], c["badge"]["label_pl"])
            for s, text in c["badge"]["labels"].items():
                need(f"{cid}.badge.labels.{s}", text, c["badge"]["labels_pl"].get(s))
        for scope in ("cities", "metros"):
            for key, row in self.d[scope].items():
                b = row.get("badge")
                if b:
                    need(f"{scope}.{key}.badge.label", b["label"], b["label_pl"])
                    need(f"{scope}.{key}.badge.text", b["text"], b["text_pl"])
        self.assertEqual(missing, [])
