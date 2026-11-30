import json
import math
import time

from ..core import country, teryt
from ..core.geo import geojson_rings
from ..core.source import Source, SourceInfo

BASE = "https://ogcapi.geoportal.gov.pl/res/ims/maps/PRG/apiFeatures/collections"
PAGE = 100
PAUSE_S = 0.3
MIN_SEGMENT_M = 100.0

LAYERS = {"GranicaWojewodztwa": 16, "GranicaPowiatu": 380, "GranicaGminy": 2479, "MorskieWodyWewnetrzne": 9}


def simplify(ring, min_m=MIN_SEGMENT_M):
    kx = 111_320 * math.cos(math.radians(ring[0][1]))
    ky = 111_200
    out = [ring[0]]
    for p in ring[1:-1]:
        if math.hypot((p[0] - out[-1][0]) * kx, (p[1] - out[-1][1]) * ky) >= min_m:
            out.append(p)
    out.append(ring[-1])
    return out if len(out) >= 4 else None


def simplified_rings(geom):
    rings = geojson_rings(geom)
    kept = [r for r in (simplify(r) for r in rings if len(r) >= 4) if r]
    if not kept:
        kept = [max(rings, key=len)]
    return kept


class PlPrg(Source):
    info = SourceInfo(
        id="pl_prg",
        title="Państwowy Rejestr Granic (voivodeships, powiats, gminas, inland sea waters)",
        publisher="Główny Urząd Geodezji i Kartografii (GUGiK)",
        homepage="https://www.geoportal.gov.pl/pl/dane/panstwowy-rejestr-granic-prg/",
        license="Free for any use (GUGiK open data); credit GUGiK",
        description="Administrative boundaries from the OGC API Features service of the State Boundary Register, plus the polygons of Polish inland sea waters (lagoons).",
        used_for=["Map: land vs. water", "Voivodeship borders", "Gmina and powiat lookup for lenses"],
    )

    def _pages(self, layer):
        n, offset = LAYERS[layer], 0
        while offset < n:
            yield f"{layer}_{offset:05d}.json", f"{BASE}/{layer}/items?limit={PAGE}&offset={offset}&f=json"
            offset += PAGE

    def fetch(self, force=False):
        for layer in LAYERS:
            for rel, url in self._pages(layer):
                cached = (self.raw_dir / rel).exists() and not force
                self.download(url, rel, force=force)
                if not cached:
                    time.sleep(PAUSE_S)

    def _features(self, layer):
        for rel, _ in self._pages(layer):
            with open(self.raw_dir / rel, encoding="utf-8") as f:
                yield from json.load(f)["features"]

    def _unique(self, layer):
        out = {}
        for ft in self._features(layer):
            kod = ft["properties"]["kod"]
            assert kod not in out, f"{layer}: duplicate kod {kod}"
            out[kod] = ft
        assert len(out) == LAYERS[layer], f"{layer}: {len(out)} units, expected {LAYERS[layer]}"
        return out

    def process(self):
        woj = self._unique("GranicaWojewodztwa")
        states = [
            {"fips": w["fips"], "abbr": w["abbr"], "name": w["name"], "rings": simplified_rings(woj[w["fips"]]["geometry"])}
            for w in country.WOJ
        ]
        assert set(woj) == {w["fips"] for w in country.WOJ}

        powiaty = [
            {
                "teryt": kod,
                "name": ft["properties"]["nazwaJednostki"],
                "state_fips": kod[:2],
                "rings": simplified_rings(ft["geometry"]),
            }
            for kod, ft in sorted(self._unique("GranicaPowiatu").items())
        ]
        pow_codes = {p["teryt"] for p in powiaty}

        counties = []
        for kod, ft in sorted(self._unique("GranicaGminy").items()):
            assert kod[6] in "123", f"PRG gmina {kod} has type digit {kod[6]}"
            assert teryt.powiat_of(kod) in pow_codes, f"gmina {kod} has no powiat"
            counties.append(
                {
                    "geoid": kod,
                    "name": ft["properties"]["nazwaJednostki"],
                    "state_fips": teryt.woj_of(kod),
                    "powiat": teryt.powiat_of(kod),
                    "type": teryt.gmina_type(kod),
                    "rings": simplified_rings(ft["geometry"]),
                }
            )

        waters = [r for ft in self._features("MorskieWodyWewnetrzne") for r in simplified_rings(ft["geometry"])]
        return {
            "vintage": "PRG, OGC API Features, retrieved " + time.strftime("%Y-%m-%d"),
            "_files": [rel for layer in LAYERS for rel, _ in self._pages(layer)],
            "simplification": f"Per ring, vertices closer than {MIN_SEGMENT_M:g} m to the last kept vertex are dropped; the closing point is kept; rings left with fewer than 4 points are dropped (a unit left with none keeps its largest ring unsimplified).",
            "inland_waters_rule": "All 9 features of the PRG collection MorskieWodyWewnetrzne (Polish internal marine waters, incl. the Vistula and Szczecin Lagoons), rings only, no names.",
            "states": states,
            "counties": counties,
            "powiaty": powiaty,
            "inland_waters": waters,
        }
