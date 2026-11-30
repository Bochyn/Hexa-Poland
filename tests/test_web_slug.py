import json
import re
import shutil
import subprocess
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { readFileSync } from "node:fs";
import { slugify, countySlug, countySlugs } from "./web/js/slug.js";
const cities = JSON.parse(readFileSync("web/data/cities.json", "utf8"));
const world = JSON.parse(readFileSync("web/data/world.json", "utf8"));
const out = {};
out.slugs = ["Wołomiński", "Łódź", "ŻAGAŃ", "Kędzierzyn-Koźle", "Jelenia Góra",
  "  Ostrów  Wielkopolski ", "Świnoujście", "Bielsko-Biała"].map(slugify);
out.countyRights = countySlug({ powiat_rights: true, name: "Gdańsk" });
out.countyLand = countySlug({ powiat_rights: false, name: "Wołomin", powiat_name: "powiat wołomiński" });
const map = countySlugs(cities, world.states);
out.mapSize = map.size;
out.map = [...map.entries()];
out.warszawa = map.get("1465");
out.gdansk = map.get("2261");
const gdansk = cities.find((c) => c.id === "2261");
out.threw = false;
try {
  countySlugs([gdansk, { ...gdansk, id: "9999" }], world.states);
} catch (e) {
  out.threw = e instanceof Error;
}
console.log(JSON.stringify(out));
"""

PL_MAP = str.maketrans({
    "ą": "a", "ć": "c", "ę": "e", "ł": "l", "ń": "n", "ó": "o", "ś": "s", "ź": "z", "ż": "z",
    "Ą": "a", "Ć": "c", "Ę": "e", "Ł": "l", "Ń": "n", "Ó": "o", "Ś": "s", "Ź": "z", "Ż": "z",
})


def py_slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.translate(PL_MAP).lower()).strip("-")


def py_base_slug(city):
    if city["powiat_rights"]:
        return py_slugify(city["name"])
    return py_slugify(city["powiat_name"].removeprefix("powiat "))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebSlugTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(
            ["node", "--input-type=module", "-e", SCRIPT],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        cls.o = json.loads(r.stdout)
        cls.cities = [c for c in json.loads((ROOT / "web/data/cities.json").read_text(encoding="utf8"))
                      if c.get("tier") == "city"]
        cls.by_id = {c["id"]: c for c in cls.cities}

    def test_slugify_polish_letters_and_separators(self):
        self.assertEqual(self.o["slugs"], [
            "wolominski", "lodz", "zagan", "kedzierzyn-kozle", "jelenia-gora",
            "ostrow-wielkopolski", "swinoujscie", "bielsko-biala",
        ])

    def test_county_slug_city_with_powiat_rights(self):
        self.assertEqual(self.o["countyRights"], "gdansk")

    def test_county_slug_land_powiat_strips_prefix(self):
        self.assertEqual(self.o["countyLand"], "wolominski")

    def test_map_has_one_entry_per_city(self):
        self.assertEqual(self.o["mapSize"], 380)
        self.assertEqual(len(self.o["map"]), 380)
        self.assertEqual(len(self.cities), 380)
        self.assertEqual({k for k, _ in self.o["map"]}, set(self.by_id))

    def test_values_are_distinct_and_well_formed(self):
        values = [v for _, v in self.o["map"]]
        self.assertEqual(len(set(values)), 380)
        for v in values:
            self.assertRegex(v, r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def test_known_ids(self):
        self.assertEqual(self.o["warszawa"], "warszawa")
        self.assertEqual(self.o["gdansk"], "gdansk")

    def test_same_named_land_powiats_get_voivodeship_suffix(self):
        brzeski_ids = [c["id"] for c in self.cities if c.get("powiat_name") == "powiat brzeski"]
        self.assertGreaterEqual(len(brzeski_ids), 2)
        mapping = dict(self.o["map"])
        self.assertEqual({mapping[i] for i in brzeski_ids}, {"brzeski-malopolskie", "brzeski-opolskie"})

    def test_unique_base_slug_has_no_suffix(self):
        groups = defaultdict(list)
        for c in self.cities:
            groups[py_base_slug(c)].append(c["id"])
        mapping = dict(self.o["map"])
        unique = [(i, base) for base, ids in groups.items() if len(ids) == 1 for i in ids]
        self.assertGreater(len(unique), 300)
        for city_id, base in unique:
            self.assertEqual(mapping[city_id], base, f"city {city_id} should map to its base slug")

    def test_duplicate_city_makes_countySlugs_throw(self):
        self.assertTrue(self.o["threw"])


if __name__ == "__main__":
    unittest.main()
