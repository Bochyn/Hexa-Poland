import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import check
from pipeline.core.country import PROJECTION

YIELDS = {"food": 10, "production": 20, "gold": 3.5e9, "science": 5, "culture": None}
ECON = {"population": 1000, "employed": 500, "yields": YIELDS, "jobs": {"A": 10, "B": None},
        "median_income": 6000, "median_rent": None, "home_value": 9000, "unemployment": 0.05, "rent_burden": None,
        "gdp": 3.5e9, "gdp_year": 2024, "gdp_estimated": True, "gdp_level": "podregion_share", "growth": 0.031,
        "growth_years": [2021, 2025]}
COLS = ["geoid", "name", "state", "powiat", "city", "type", "population", "land_km2", "density", "income",
        "home_value", "poverty", "median_age", "foreign_born", "bachelors", "sewerage", "commute", "homeownership",
        "unemployment", "forest", "crop", "pasture", "developed", "faith", "faith_tradition", "amenities",
        "disasters", "veterans", "cell"]
TEXT = {"geoid", "name", "state", "powiat", "city", "type", "faith_tradition"}


RELIEF = {"file": "relief.png", "width": 240, "height": 120, "km_per_px": 0.5, "x0": 0, "y0": 0, "azimuth": 315,
          "altitude": 45, "z_factor": 2, "source": "ETOPO"}


def fixture_country():
    return mock.patch.dict(check.EXPECTED, {"radius": 25.0, "cols": 3, "rows": 2, "states": 2, "counties": 2})


def grey_alpha_png(width, height, colour_type=4):
    import struct
    import zlib

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, colour_type, 0, 0, 0))
            + chunk(b"IEND", b""))


def spit_ring():
    from pipeline.core.hexgrid import HexGrid

    cx, cy = HexGrid(25.0, 3, 2).center(*HexGrid(25.0, 3, 2).col_row(2))
    return [cx, cy, cx + 4, cy, cx, cy + 2, cx, cy]


def dataset():
    owner = [0, 0, -1, 0, 0, -2]
    world = {
        "version": 2, "grid": {"radius": 25.0, "cols": 3, "rows": 2}, "width": 120.0, "height": 60.0, "margin": 0,
        "owner": owner, "county": [0, 0, -1, 1, 1, -1], "elev": [10, 20, -50, 30, 40, 100],
        "water": [0, 0, 1, 0, 0, 0], "relief": [0, 1, 0, 0, 2, 1], "cover": [1, 7, 0, 9, 5, 0],
        "pct": {k: [50 if k == "forest" and o >= 0 else 0 for o in owner] for k in check.PCT_KEYS + ["urban_fabric"]},
        "tables": {
            "water": [{"id": i, "name": n} for i, n in enumerate(["Land", "Ocean", "Coast", "Lake"])],
            "relief": [{"id": i, "name": n} for i, n in enumerate(["Flat", "Hills", "Mountains", "Peaks"])],
            "cover": [{"id": 0, "key": "none", "name": "None"}]
            + [{"id": i, "key": k, "name": k, "color": "#123456"} for i, k in enumerate(check.COVER_KEYS) if i],
        },
        "states": [{"fips": "01", "abbr": "AL", "name": "Alabama"}, {"fips": "02", "abbr": "AK", "name": "Alaska"}],
        "counties": [{"geoid": "0101011", "name": "A County", "powiat": "0101", "type": "rural"},
                     {"geoid": "0101021", "name": "B County", "powiat": "0101", "type": "urban"}],
        "rivers": [{"name": "Big", "rank": 1, "pts": [1.0, 1.0, 50.0, 30.0]}],
        "projection": PROJECTION.to_dict(),
        "lakes": [{"name": "Pond", "area_km2": 3.0, "pts": [1.0, 1.0, 4.0, 1.0, 4.0, 4.0, 1.0, 1.0]}],
        "spits": [{"cell": 2, "land_share": 0.05, "rings": [spit_ring()]}],
        "relief_image": None,
    }
    city_ranks = {"population": 1, "gdp": 1, "gdp_per_capita": 2, "growth": 1,
                  **{k: (None if v is None else 1) for k, v in YIELDS.items()}}
    city = {"tier": "city", "powiat_rights": True, "level_population": "powiat", "seat_name": "Seat", "seat_population": 800}
    town_nulls = {k: None for k in ("employed", "jobs", "yields", "median_income", "median_rent", "home_value", "unemployment",
                                    "rent_burden", "gdp", "gdp_year", "growth", "growth_years", "pop_series")}
    cities = [
        {"id": "0101", "name": "Big", "full": "Big, AL", "states": ["AL"], "metro": True, "metro_id": "PL001", "capital": True,
         "x": 1.0, "y": 1.0, "cell": 0, **ECON, **city, "seat": "0101011", "counties": ["0101011"], "footprint": [0, 1],
         "pop_series": {"2021": 995, "2025": 1020}, "ranks": city_ranks, "peers": ["0102"]},
        {"id": "0102", "name": "Small", "full": "Small, AL", "states": ["AL"], "metro": False, "metro_id": None, "capital": False,
         "x": 40.0, "y": 40.0, "cell": 4, **ECON, **city, "seat": "0102011", "population": 10, "counties": ["0102011"],
         "footprint": [3, 4], "pop_series": None,
         "ranks": {k: (None if v is None else (1 if k == "gdp_per_capita" else 2)) for k, v in city_ranks.items()},
         "peers": ["0101"]},
        {"id": "0101021", "tier": "town", "name": "Tiny", "full": "Tiny, AL", "states": ["AL"], "metro": False, "metro_id": None,
         "capital": False, "city": "0101", "level_population": "town", "x": 20.0, "y": 20.0, "cell": 1, "population": 5,
         **town_nulls, "counties": ["0101021"], "footprint": [1], "ranks": {"population": 1}, "peers": []},
    ]
    cities[1]["growth"], cities[1]["growth_years"] = None, None
    cities[1]["ranks"]["growth"] = None
    ranks = {k: (None if v is None else 1) for k, v in YIELDS.items()}
    small = {k: (None if v is None else v / 2) for k, v in YIELDS.items()}
    land = {k: (0.5 if k == "forest" else 0.0) for k in check.PCT_KEYS}
    energy = {"unit": "MW", "total": 100, "by_type": {"wind": 100}, "sites": {"wind": 1}, "note": "mapped sites only"}
    states = [{"fips": "01", "abbr": "AL", "name": "Alabama", **ECON, "ranks": ranks,
               "label": {"x": 10, "y": 10, "angle": 0, "size": 12}, "land": land, "energy": energy},
              {"fips": "02", "abbr": "AK", "name": "Alaska", **ECON, "yields": small,
               "ranks": {k: (None if v is None else 2) for k, v in ranks.items()}, "land": None,
               "energy": {**energy, "total": 0, "by_type": {"wind": 0}, "sites": {"wind": 0}}}]
    nation = {"vintage": "GUS 2026", "year": 2026, "population_date": "2026-06-30", "currency": "PLN", "gdp_vintage": None,
              "nation": ECON, "industries": {"A": "Agriculture"},
              "yields": [{"key": k, "icon": f"y-{k}", "emoji": "*", "label": k, "color": "#7fbf3f",
                          "unit": "PLN" if k == "gold" else "workers", "description": "d"} for k in check.YIELD_KEYS]}
    metros = {"version": 1, "vintage": "v", "sources": [], "rule": "r",
              "metros": [{"id": "PL001", "name": "Big", "core": "0101", "members": ["0101"], "population": 1000, "gdp": 3.5e9,
                          "gdp_estimated": True, "fua_population": 1000, "ratio": 1.0, "flag": None}]}
    lenses = {"vintage": "CORINE 2018", "groups": [{"id": "people", "name": "People"}],
              "lenses": [{"id": "density", "group": "people", "name": "Population", "icon": "l-people", "emoji": "*",
                          "unit": "people / km²", "format": "float", "scale": "log", "domain": [1, 2000],
                          "ramp": ["#000000", "#ffffff"], "higher_is": "neutral", "source": "pl_gus_ludnosc", "description": "d",
                          "year": 2026, "level": "gmina", "note": None, "values": [4.0, 4.0, None, 8.0, 8.0, None]}],
              "deferred": [{"id": "sewerage", "reason": "no gmina data"}]}
    sources = [{"id": "pl_gus_ludnosc", "title": "GUS", "publisher": "GUS", "homepage": "h", "license": "open",
                "attribution": None, "description": "d", "used_for": ["lenses"], "vintage": "2026",
                "files": [{"file": "a", "url": "u", "retrieved": "t", "sha256": "s", "bytes": 1}]}]
    resources = {"types": [{"id": "wind", "name": "Wind", "category": "energy", "class": "bonus", "emoji": "*", "icon": "r-n", "color": "#e8d44d",
                            "unit": "MW", "description": "≥ 1 MW", "source": "pl_gus_ludnosc"}],
                 "items": [{"type": "wind", "name": "P", "x": 5.0, "y": 5.0, "cell": 0, "value": 100, "detail": "",
                            "state": "AL", "cbsa": "0101"}],
                 "summary": {"note": "mapped sites only", "national": {"wind": {"count": 1, "value": 100, "unit": "MW"}},
                             "states": {"AL": {"wind": {"count": 1, "value": 100, "unit": "MW"}}}}}
    units = {"geoid": "text", "land_km2": "km2", "income": "pln", "home_value": "pln", "median_age": "years", "density": "float",
             "population": "int", "cell": "int", "poverty": "float"}
    county_fields = [{"key": k, "label": k, "format": "text" if k in TEXT else units.get(k, "pct"), "unit": None,
                      "higher_is": "neutral", "source": "pl_gus_ludnosc", "description": "d", "year": 2026,
                      "level": "gmina", "estimated": False} for k in COLS]

    def row(**kw):
        return [kw.get(k) for k in COLS]

    counties = {"vintage": "GUS 2026", "fields": county_fields, "columns": list(COLS),
                "rows": [row(geoid="0101011", name="A", state="AL", powiat="0101", city="0101", type="rural", population=1000,
                             land_km2=100.0, density=10.0, commute=0.12, cell=0),
                         row(geoid="0101021", name="B", state="AL", powiat="0101", city="0101", type="urban", population=2000,
                             land_km2=50.0, density=40.0, cell=3)]}
    interim = {}
    docs = {"world.json": world, "cities.json": cities, "metros.json": metros, "states.json": states, "nation.json": nation,
            "lenses.json": lenses, "sources.json": sources, "resources.json": resources, "counties.json": counties}
    for name, doc in docs.items():
        fill_pl(name, doc)
    return docs, interim


def fill_pl(name, doc):
    def pl(v):
        return [pl(x) for x in v] if isinstance(v, list) else {k: pl(x) for k, x in v.items()} if isinstance(v, dict) else f"pl {v}"

    for path in check.PL_PATHS.get(name, []):
        for _, parent, field, _ in check.pl_targets(doc, path):
            if parent.get(field) not in (None, "", [], {}):
                parent[field + "_pl"] = pl(parent[field])


class CheckTest(unittest.TestCase):
    def run_check(self, web, interim, files=None):
        with tempfile.TemporaryDirectory() as tmp:
            wd, idir = Path(tmp) / "web", Path(tmp) / "interim"
            wd.mkdir()
            idir.mkdir()
            for name, blob in (files or {}).items():
                (wd / name).write_bytes(blob)
            for name, doc in web.items():
                if doc is not None:
                    (wd / name).write_text(json.dumps(doc))
            for name, doc in interim.items():
                (idir / f"{name}.json").write_text(json.dumps(doc))
            with fixture_country():
                return check.run(wd, idir, quiet=True, builder_checks_=[])

    def levels(self, rep, level):
        return [m for lv, m in rep.lines if lv == level]

    def test_clean_dataset_passes(self):
        rep = self.run_check(*dataset())
        self.assertEqual(self.levels(rep, "FAIL"), [])
        self.assertEqual(self.levels(rep, "WARN"), [])

    def test_missing_optional_is_a_note(self):
        web, interim = dataset()
        web["resources.json"] = None
        web["counties.json"] = None
        for s in web["states.json"]:
            s["energy"] = None
        rep = self.run_check(web, interim)
        self.assertFalse(rep.failed)
        notes = " | ".join(self.levels(rep, "NOTE"))
        self.assertIn("resources.json", notes)
        self.assertIn("counties.json", notes)

    def test_oil_summary_value_is_null(self):
        web, interim = dataset()
        res = web["resources.json"]
        res["types"].append({**res["types"][0], "id": "oil", "unit": "km² play area"})
        res["items"].append({**res["items"][0], "type": "oil", "value": 5000})
        res["summary"]["national"]["oil"] = {"count": 1, "value": None, "unit": "km² play area"}
        res["summary"]["states"]["AL"]["oil"] = {"count": 1, "value": None, "unit": "km² play area"}
        self.assertFalse(self.run_check(web, interim).failed)
        res["summary"]["national"]["oil"]["value"] = 5000
        self.assertFalse(self.run_check(web, interim).failed)
        res["summary"]["national"]["oil"]["value"] = 4000
        self.assertTrue(self.run_check(web, interim).failed)

    def test_missing_required_fails(self):
        web, interim = dataset()
        web["states.json"] = None
        self.assertTrue(self.run_check(web, interim).failed)

    def test_v1_world_fails(self):
        web, interim = dataset()
        del web["world.json"]["version"]
        rep = self.run_check(web, interim)
        self.assertTrue(any("version" in m for m in self.levels(rep, "FAIL")))

    def test_contract_violations(self):
        cases = {
            "lens value on water": lambda w: w["lenses.json"]["lenses"][0]["values"].__setitem__(2, 5.0),
            "lens wrong length": lambda w: w["lenses.json"]["lenses"][0]["values"].pop(),
            "owner out of range": lambda w: w["world.json"]["owner"].__setitem__(0, 7),
            "relief on water": lambda w: w["world.json"]["relief"].__setitem__(2, 2),
            "pct over 100": lambda w: w["world.json"]["pct"]["crop"].__setitem__(0, 90),
            "cities unsorted": lambda w: w["cities.json"].reverse(),
            "duplicate city id": lambda w: w["cities.json"][1].__setitem__("id", "0101"),
            "bad yield key": lambda w: w["cities.json"][0].__setitem__("yields", {"food": 1}),
            "unemployment as percent": lambda w: w["states.json"][0].__setitem__("unemployment", 5.0),
            "state order": lambda w: w["states.json"].reverse(),
            "bad resource type": lambda w: w["resources.json"]["items"][0].__setitem__("type", "unicorn"),
            "sources without sha": lambda w: w["sources.json"][0]["files"][0].pop("sha256"),
            "rank too big": lambda w: w["states.json"][0]["ranks"].__setitem__("food", 9),
            "string population": lambda w: w["nation.json"]["nation"].__setitem__("population", "1000"),
            "water above sea level": lambda w: w["world.json"]["elev"].__setitem__(2, 500),
            "state missing econ fields": lambda w: [w["states.json"][0].pop(k) for k in ("gdp", "median_income", "unemployment")],
            "ranks missing yield keys": lambda w: w["states.json"][0].__setitem__("ranks", {"food": 1}),
            "ranks not a permutation": lambda w: w["states.json"][1]["ranks"].__setitem__("food", 1),
            "ranks against yield order": lambda w: (w["states.json"][0]["ranks"].__setitem__("gold", 2),
                                                   w["states.json"][1]["ranks"].__setitem__("gold", 1)),
            "rank on null yield": lambda w: w["states.json"][0]["ranks"].__setitem__("culture", 1),
            "nation missing econ fields": lambda w: [w["nation.json"]["nation"].pop(k) for k in ("population", "gdp", "median_income")],
            "pct lens as percent": lambda w: w["lenses.json"]["lenses"].append(
                {**w["lenses.json"]["lenses"][0], "id": "share", "format": "pct", "scale": "linear",
                 "values": [50.0, 20.0, None, 10.0, 5.0, None]}),
            "city in unknown state": lambda w: w["cities.json"][0].__setitem__("states", ["ZZ"]),
            "metro not a bool": lambda w: w["cities.json"][0].__setitem__("metro", "yes"),
            "capital not a bool": lambda w: w["cities.json"][1].__setitem__("capital", 0),
            "projection differs from the country": lambda w: w["world.json"]["projection"].__setitem__("lon0", 10.0),
            "projection key missing": lambda w: w["world.json"]["projection"].pop("margin_y"),
            "wrong grid size": lambda w: w["world.json"]["grid"].__setitem__("cols", 4),
            "gmina count": lambda w: w["world.json"]["counties"].pop(),
            "gmina without powiat": lambda w: w["world.json"]["counties"][0].pop("powiat"),
            "lake with two points": lambda w: w["world.json"]["lakes"][0].__setitem__("pts", [1.0, 1.0, 2.0, 2.0]),
            "spit outside the grid": lambda w: w["world.json"]["spits"][0].__setitem__("cell", 6),
            "spit share over 1": lambda w: w["world.json"]["spits"][0].__setitem__("land_share", 1.5),
            "river rank not int": lambda w: w["world.json"]["rivers"][0].__setitem__("rank", "x"),
            "pct on non-Polish cell": lambda w: w["world.json"]["pct"]["forest"].__setitem__(5, 30),
            "growth over 25%": lambda w: w["cities.json"][0].__setitem__("growth", 0.4),
            "growth as percent": lambda w: w["states.json"][0].__setitem__("growth", 3.1),
            "growth_years reversed": lambda w: w["cities.json"][0].__setitem__("growth_years", [2025, 2021]),
            "growth without years": lambda w: w["nation.json"]["nation"].__setitem__("growth_years", None),
            "city missing growth": lambda w: w["cities.json"][1].pop("growth"),
            "state growth null within a window": lambda w: w["states.json"][0].__setitem__("growth", None),
            "nation growth null within a window": lambda w: w["nation.json"]["nation"].__setitem__("growth", None),
            "growth windows differ": lambda w: w["cities.json"][1].__setitem__("growth_years", [2020, 2025]),
            "footprint without own cell": lambda w: w["cities.json"][0].__setitem__("footprint", [1]),
            "footprint unsorted": lambda w: w["cities.json"][0].__setitem__("footprint", [1, 0]),
            "footprint on foreign land": lambda w: w["cities.json"][0].__setitem__("footprint", [0, 5]),
            "city missing footprint": lambda w: w["cities.json"][0].pop("footprint"),
            "county geoid not a string": lambda w: w["cities.json"][0].__setitem__("counties", [1001]),
            "pop_series negative": lambda w: w["cities.json"][0]["pop_series"].__setitem__("2021", -5),
            "pop_series bad year": lambda w: w["cities.json"][0]["pop_series"].__setitem__("y2", 5),
            "peer is self": lambda w: w["cities.json"][0].__setitem__("peers", ["0101"]),
            "unknown peer": lambda w: w["cities.json"][0].__setitem__("peers", ["9999"]),
            "city ranks missing key": lambda w: w["cities.json"][0]["ranks"].pop("gdp_per_capita"),
            "city ranks against value": lambda w: (w["cities.json"][0]["ranks"].__setitem__("gdp_per_capita", 1),
                                                   w["cities.json"][1]["ranks"].__setitem__("gdp_per_capita", 2)),
            "city rank on null yield": lambda w: w["cities.json"][0]["ranks"].__setitem__("culture", 1),
            "land as percent": lambda w: w["states.json"][0]["land"].__setitem__("forest", 50),
            "land missing key": lambda w: w["states.json"][0]["land"].pop("crop"),
            "energy total wrong": lambda w: w["states.json"][0]["energy"].__setitem__("total", 999),
            "energy without note": lambda w: w["states.json"][0]["energy"].pop("note"),
            "energy sites disagree": lambda w: w["states.json"][0]["energy"]["sites"].__setitem__("wind", 0),
            "resource unknown state": lambda w: w["resources.json"]["items"][0].__setitem__("state", "ZZ"),
            "resource class unknown": lambda w: w["resources.json"]["types"][0].__setitem__("class", "rare"),
            "resource unknown cbsa": lambda w: w["resources.json"]["items"][0].__setitem__("cbsa", "9999"),
            "resource missing cbsa": lambda w: w["resources.json"]["items"][0].pop("cbsa"),
            "summary missing": lambda w: w["resources.json"].pop("summary"),
            "summary count off": lambda w: w["resources.json"]["summary"]["national"]["wind"].__setitem__("count", 2),
            "summary value off": lambda w: w["resources.json"]["summary"]["states"]["AL"]["wind"].__setitem__("value", 5),
            "summary missing state": lambda w: w["resources.json"]["summary"].__setitem__("states", {}),
            "county columns vs fields": lambda w: w["counties.json"]["columns"].reverse(),
            "county row too short": lambda w: w["counties.json"]["rows"][0].pop(),
            "county pct as percent": lambda w: w["counties.json"]["rows"][0].__setitem__(COLS.index("commute"), 12.0),
            "county unknown city": lambda w: w["counties.json"]["rows"][1].__setitem__(COLS.index("city"), "9999"),
            "county order": lambda w: w["counties.json"]["rows"].reverse(),
            "county bad format": lambda w: w["counties.json"]["fields"][3].__setitem__("format", "weird"),
            "city id with 7 digits": lambda w: w["cities.json"][0].__setitem__("id", "0101011"),
            "town id with 4 digits": lambda w: w["cities.json"][2].__setitem__("id", "0103"),
            "unknown tier": lambda w: w["cities.json"][2].__setitem__("tier", "village"),
            "town with yields": lambda w: w["cities.json"][2].__setitem__("yields", dict(YIELDS)),
            "town without a city": lambda w: w["cities.json"][2].__setitem__("city", "9999"),
            "town in a metropolis": lambda w: w["cities.json"][2].__setitem__("metro_id", "PL001"),
            "town footprint": lambda w: w["cities.json"][2].__setitem__("footprint", [1, 4]),
            "city without seat": lambda w: w["cities.json"][0].pop("seat"),
            "city level_population": lambda w: w["cities.json"][0].__setitem__("level_population", "town"),
            "metro true without metro_id": lambda w: w["cities.json"][0].__setitem__("metro_id", None),
            "metro_id of no metropolis": lambda w: w["cities.json"][1].update(metro=True, metro_id="PL009"),
            "gdp_level exact but estimated": lambda w: w["cities.json"][0].__setitem__("gdp_level", "podregion"),
            "metros member unknown": lambda w: w["metros.json"]["metros"][0].__setitem__("members", ["0101", "9999"]),
            "metros core not first": lambda w: w["metros.json"]["metros"][0].__setitem__("core", "0102"),
            "metros flag vs ratio": lambda w: w["metros.json"]["metros"][0].__setitem__("ratio", 1.4),
            "metros id": lambda w: w["metros.json"]["metros"][0].__setitem__("id", "M1"),
            "peer of another tier": lambda w: w["cities.json"][0].__setitem__("peers", ["0101021"]),
            "nation currency": lambda w: w["nation.json"].__setitem__("currency", "USD"),
            "nation population_date": lambda w: w["nation.json"].pop("population_date"),
            "yield unit usd": lambda w: w["nation.json"]["yields"][2].__setitem__("unit", "usd"),
            "state fips length": lambda w: w["states.json"][0].__setitem__("fips", "1"),
            "urban_fabric above developed": lambda w: w["world.json"]["pct"]["urban_fabric"].__setitem__(0, 10),
            "urban_fabric missing": lambda w: w["world.json"]["pct"].pop("urban_fabric"),
            "spit without rings": lambda w: w["world.json"]["spits"][0].pop("rings"),
            "spit ring not closed": lambda w: w["world.json"]["spits"][0]["rings"][0].__setitem__(-1, 1.0),
            "spit ring outside its hex": lambda w: w["world.json"]["spits"][0].__setitem__("rings", [[0, 0, 1, 0, 0, 1, 0, 0]]),
            "spit ring too small": lambda w: w["world.json"]["spits"][0].__setitem__(
                "rings", [[w["world.json"]["spits"][0]["rings"][0][0] + d for d in (0, 0, 0.3, 0, 0, 0.3, 0, 0)]]),
            "relief image file missing": lambda w: w["world.json"].__setitem__("relief_image", RELIEF),
            "lens without level": lambda w: w["lenses.json"]["lenses"][0].pop("level"),
            "lens bad level": lambda w: w["lenses.json"]["lenses"][0].__setitem__("level", "county"),
            "powiat lens without note": lambda w: w["lenses.json"]["lenses"][0].update(level="powiat", note=None),
            "usd lens format": lambda w: w["lenses.json"]["lenses"][0].__setitem__("format", "usd"),
            "deferred without reason": lambda w: w["lenses.json"]["deferred"][0].pop("reason"),
            "lens built and deferred": lambda w: w["lenses.json"]["deferred"].append({"id": "density", "reason": "x"}),
            "county column city missing": lambda w: (w["counties.json"]["columns"].remove("city"), w["counties.json"]["fields"].pop(4),
                                                    [r.pop(4) for r in w["counties.json"]["rows"]]),
            "county field without level": lambda w: w["counties.json"]["fields"][3].pop("level"),
            "county field estimated not bool": lambda w: w["counties.json"]["fields"][3].__setitem__("estimated", "no"),
            "county powiat not a prefix": lambda w: w["counties.json"]["rows"][0].__setitem__(COLS.index("powiat"), "0202"),
            "county type": lambda w: w["counties.json"]["rows"][0].__setitem__(COLS.index("type"), "city"),
            "county unknown state": lambda w: w["counties.json"]["rows"][0].__setitem__(COLS.index("state"), "ZZ"),
            "county city is a town": lambda w: w["counties.json"]["rows"][0].__setitem__(COLS.index("city"), "0101021"),
            "source without license": lambda w: w["sources.json"][0].__setitem__("license", ""),
            "source without attribution key": lambda w: w["sources.json"][0].pop("attribution"),
            "resource cbsa is a town": lambda w: w["resources.json"]["items"][0].__setitem__("cbsa", "0101021"),
        }
        for label, mutate in cases.items():
            web, interim = dataset()
            web = copy.deepcopy(web)
            mutate(web)
            with self.subTest(label):
                self.assertTrue(self.run_check(web, interim).failed, label)

    def test_towns_and_growth_window_are_fine(self):
        web, interim = dataset()
        self.assertIsNone(web["cities.json"][2]["yields"])
        self.assertEqual((web["nation.json"]["year"], web["cities.json"][0]["growth_years"]), (2026, [2021, 2025]))
        rep = self.run_check(web, interim)
        self.assertEqual(self.levels(rep, "FAIL"), [])
        self.assertTrue(any("1 cities" not in m and "2 cities and 1 towns" in m for m in self.levels(rep, "PASS")))

    def test_relief_image(self):
        web, interim = dataset()
        web["world.json"]["relief_image"] = RELIEF
        ok = self.run_check(web, interim, {"relief.png": grey_alpha_png(240, 120)})
        self.assertEqual(self.levels(ok, "FAIL"), [])
        for label, blob in (("wrong size", grey_alpha_png(100, 100)), ("colour type", grey_alpha_png(240, 120, 6)),
                            ("not a PNG", b"nope")):
            with self.subTest(label):
                self.assertTrue(self.run_check(web, interim, {"relief.png": blob}).failed)

    def test_oil_without_values_is_null(self):
        web, interim = dataset()
        res = web["resources.json"]
        res["types"].append({**res["types"][0], "id": "coal", "unit": "km²"})
        res["items"].append({**res["items"][0], "type": "coal", "value": None})
        res["summary"]["national"]["coal"] = {"count": 1, "value": None, "unit": "km²"}
        res["summary"]["states"]["AL"]["coal"] = {"count": 1, "value": None, "unit": "km²"}
        self.assertFalse(self.run_check(web, interim).failed)
        res["summary"]["national"]["coal"]["value"] = 0
        self.assertTrue(self.run_check(web, interim).failed)

    def test_null_growth_is_fine(self):
        web, interim = dataset()
        web["cities.json"][1] = {**web["cities.json"][1], "growth": None}
        web["cities.json"][1]["ranks"] = {**web["cities.json"][1]["ranks"], "growth": None}
        web["states.json"][1] = {**web["states.json"][1], "growth": None, "growth_years": None}
        rep = self.run_check(web, interim)
        self.assertFalse(rep.failed)
        self.assertTrue(any("cities growth 2021→2025: 1 of 2" in m for m in self.levels(rep, "NOTE")))
        self.assertTrue(any(m.startswith("growth: one window 2021→2025") for m in self.levels(rep, "PASS")))

    def test_quality_warnings(self):
        web, interim = dataset()
        web["cities.json"][1]["cell"] = 0
        web["cities.json"][1]["footprint"] = [0, 3, 4]
        web["world.json"]["rivers"].append({"name": "Lost", "rank": 5, "pts": [-500.0, -500.0, -400.0, -450.0]})
        web["cities.json"][0]["yields"] = {**YIELDS, "food": 0}
        web["cities.json"][0]["ranks"] = {**web["cities.json"][0]["ranks"], "food": 2}
        web["cities.json"][1]["ranks"] = {**web["cities.json"][1]["ranks"], "food": 1}
        rep = self.run_check(web, interim)
        warns = " | ".join(self.levels(rep, "WARN"))
        self.assertFalse(rep.failed)
        for text in ("more than one city", "outside the map", "exactly 0"):
            self.assertIn(text, warns)

    def test_city_on_a_spit_is_fine(self):
        web, interim = dataset()
        web["cities.json"][1]["cell"] = 2
        web["cities.json"][1]["footprint"] = [2, 3, 4]
        rep = self.run_check(web, interim)
        self.assertEqual(self.levels(rep, "FAIL"), [])
        self.assertTrue(any("on spit cells: 1" in m for m in self.levels(rep, "NOTE")))

    def test_shared_cell_flag(self):
        web, interim = dataset()
        web["cities.json"][1]["cell"] = 0
        web["cities.json"][1]["footprint"] = [0, 3, 4]
        web["cities.json"][1]["shared_cell"] = True
        rep = self.run_check(web, interim)
        self.assertEqual(self.levels(rep, "WARN"), [])
        self.assertTrue(any("shared_cell: 1" in m for m in self.levels(rep, "NOTE")))

    def test_city_on_foreign_land_and_null_lens_share(self):
        web, interim = dataset()
        web["cities.json"][1]["cell"] = 5
        web["cities.json"][1]["footprint"] = [3, 4, 5]
        web["lenses.json"]["lenses"][0]["values"][3] = None
        rep = self.run_check(web, interim)
        warns = " | ".join(self.levels(rep, "WARN"))
        self.assertIn("neither Polish land nor spits: 1", warns)
        self.assertIn("lens density: 25.0%", warns)


if __name__ == "__main__":
    unittest.main()


class PolishTextsTest(unittest.TestCase):
    def fails(self, name, doc):
        r = check.Report(quiet=True)
        check.check_texts(r, name, doc)
        return [m for lv, m in r.lines if lv == "FAIL"]

    def test_every_listed_path_is_checked_on_a_tiny_fixture(self):
        docs = {
            "lenses.json": {"groups": [{"name": "People"}], "lenses": [{"name": "Density", "unit": "km2", "description": "d",
                            "note": None, "categories": [{"name": "A", "description": "x"}]}], "deferred": [{"reason": "r"}]},
            "nation.json": {"yields": [{"label": "Food", "description": "d", "unit": "workers"}], "industries": {"A": "Agri"},
                            "rules": {"cell": "c"}},
            "sources.json": [{"title": "T", "description": "d", "license": "l", "used_for": ["a", "b"], "attribution": None}],
            "regions.json": {"rule": "Every region with at least 8 cells gets a label."},
            "resources.json": {"summary": {"note": "n", "output_rule": "Output is per deposit."}},
            "districts.json": {"rule": {"text": "t", "site_note": "n"}, "catalog": [{"name": "N", "description": "d", "caveat": "c",
                               "site_rule": "s", "sub": {"J": "x"}, "badge": {"label": "L", "labels": {"J": "y"}}}],
                               "cities": {"1": {"badge": {"label": "L", "text": "T"}}}, "metros": {"PL001": {"badge": None}}},
        }
        for name, doc in docs.items():
            self.assertEqual(self.fails(name, doc) != [], True, name)
            fill_pl(name, doc)
            self.assertEqual(self.fails(name, doc), [], name)

    def test_missing_empty_and_blank_fail(self):
        doc = {"rule": "Rule"}
        self.assertEqual(len(self.fails("metros.json", doc)), 1)
        doc["rule_pl"] = "   "
        self.assertEqual(len(self.fails("metros.json", doc)), 1)
        doc["rule_pl"] = "Reguła"
        self.assertEqual(self.fails("metros.json", doc), [])

    def test_empty_base_with_a_polish_text_fails(self):
        self.assertEqual(len(self.fails("metros.json", {"rule": "", "rule_pl": "Reguła"})), 1)
        self.assertEqual(self.fails("metros.json", {"rule": None, "rule_pl": None}), [])
        self.assertEqual(self.fails("metros.json", {"rule": ""}), [])

    def test_list_and_map_shapes(self):
        src = lambda used, pl: [{"title": "T", "title_pl": "T", "description": "d", "description_pl": "d", "license": "l",
                                 "license_pl": "l", "attribution": None, "used_for": used, "used_for_pl": pl}]
        self.assertEqual(self.fails("sources.json", src(["a", "b"], ["x", "y"])), [])
        self.assertEqual(len(self.fails("sources.json", src(["a", "b"], ["x"]))), 1)
        self.assertEqual(len(self.fails("sources.json", src(["a", "b"], ["x", ""]))), 1)
        self.assertEqual(len(self.fails("sources.json", src(["a"], None))), 1)
        nat = lambda ind, pl: {"industries": ind, "industries_pl": pl}
        self.assertEqual(self.fails("nation.json", nat({"A": "a", "B": "b"}, {"A": "x", "B": "y"})), [])
        self.assertEqual(len(self.fails("nation.json", nat({"A": "a", "B": "b"}, {"A": "x"}))), 1)
        self.assertEqual(len(self.fails("nation.json", nat({"A": "a"}, {"A": "x", "B": "y"}))), 1)
        self.assertEqual(len(self.fails("nation.json", nat({"A": "a"}, {"A": ""}))), 1)

    def test_nested_paths_and_null_containers(self):
        self.assertEqual(self.fails("states.json", [{"energy": None}, {"energy": {"note": "n", "note_pl": "n"}}]), [])
        self.assertEqual(len(self.fails("states.json", [{"energy": {"note": "n"}}, {"energy": {"note": "m"}}])), 1)
        doc = {"cities": {"1": {"badge": {"label": "L", "label_pl": "", "text": "T", "text_pl": "t"}}, "2": {"badge": None}}}
        self.assertEqual(len(self.fails("districts.json", doc)), 1)

    def test_run_reports_it_and_a_clean_dataset_passes(self):
        web, interim = dataset()
        rep = CheckTest().run_check(web, interim)
        self.assertEqual([m for lv, m in rep.lines if lv == "FAIL"], [])
        del web["lenses.json"]["lenses"][0]["description_pl"]
        rep = CheckTest().run_check(web, interim)
        self.assertTrue(any("lenses.json" in m and "_pl" in m for lv, m in rep.lines if lv == "FAIL"))

    def test_accuracy_json_texts_are_enforced(self):
        doc = {"tests": [{"name": "N", "description": "d", "threshold": "t",
                          "exceptions": [{"item": "x", "reason": "r"}],
                          "values": {"definition_note": "n", "sums": [{"name": "s"}], "places": [{"name": "p"}]}}]}
        self.assertEqual(len(self.fails("accuracy.json", doc)), 7)
        fill_pl("accuracy.json", doc)
        self.assertEqual(self.fails("accuracy.json", doc), [])
