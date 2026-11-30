from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import MapProjection, Shape
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from ..core.paths import WEB_DATA
from .infrastructure import Locator

REQUIRES = ["pl_mon_garrisons", "mon_dane", "pl_bdoo_kupw", "pl_mon_weterani", "pl_towns", "pl_prg", "ourairports", "world.json", "cities.json"]
PRODUCES = ["military.json"]

MIN_RANGE_KM2 = 10.0
NAME_MAX_KM = 30.0
MIN_PER_1000 = 2.0
ALT_MIN_VETERANS, ALT_PER_1000 = 300, 0.8
FORTRESS_PER_1000 = 5.0
MAX_CITY_INSTALLATIONS = 8
KIND_ORDER = ["garrison", "airfield", "range", "landing_site", "wot_unit"]
KIND_SOURCE = {"garrison": "pl_mon_garrisons", "airfield": "mon_dane", "landing_site": "mon_dane", "wot_unit": "mon_dane",
               "range": "pl_bdoo_kupw"}
SITE_SOURCE = {"garrison": "mon_garrison", "airfield": "mon_airfield", "range": "bdoo_range"}

PLACE_ALIASES = {
    "Mińsk": "Mińsk Mazowiecki", "Janów": "Mińsk Mazowiecki", "Warszawa-Wesoła": "Warszawa", "Wesoła": "Warszawa",
    "Nieżychowice": "Chojnice", "Oleszno": "Drawsko Pomorskie", "Glewice": "Goleniów",
    "Słomczyn": "Grójec", "Komorowo": "Ostrów Mazowiecka", "Kaźmierów": "Sochaczew", "Rozewie": "Władysławowo",
    "Siemirowice": "Lębork", "Lipowiec": "Lipowiec Kościelny", "Mrzeżyno": "Trzebiatów", "Wędrzyn": "Sulęcin",
    "Zegrze": "Serock", "Zegrze Południowe": "Serock",
    "10.WSzKzP SP ZOZ w Bydgoszczy": "Bydgoszcz", "4.WSzKzP SP ZOZ we Wrocławiu": "Wrocław", "108.SzWzP SP ZOZ w Ełku": "Ełk",
    "Szaserów": "Warszawa", "105.SzWzP SP ZOZ w Żarach": "Żary", "Oksywie": "Gdynia", "Port": "Świnoujście",
    "ORP „Kontradmirał X.Czernicki”": "Świnoujście", "ORP „Generał Kazimierz Pułaski”": "Gdynia",
    "ORP „Generał Tadeusz Kościuszko”": "Gdynia", "Wrocław-Strachowice": "Wrocław", "Poznań-Krzesiny": "Poznań",
    "Ziemsko": "Drawsko Pomorskie", "Jaworze": "Drawsko Pomorskie", "Wicko Morskie": "Ustka",
    "MEDAVAC Nowa Dęba – Poligon": "Nowa Dęba", "MAZIARNIA Nowa Dęba – Poligon": "Nowa Dęba", "DOL Wielbark": "Wielbark",
    "Dąbrowa-Moczydły": "Szepietowo", "Bezwola": "Komarówka Podlaska", "Książenice": "Grodzisk Mazowiecki",
    "Oświecim": "Oświęcim", "Wola Rzędzińska": "Tarnów", "Dolaszewo": "Piła",
    "Bydgodzcz": "Bydgoszcz", "Kraków-Rząska": "Kraków", "Hajnówka, Nieznany Bór": "Hajnówka",
}

PLACE_POINT_ICAO = {"Kraków-Balice": "EPKK"}

RANGE_REFS = {"Drawsko": "Drawsko Pomorskie", "Nowa Dęba": "Nowa Dęba", "Orzysz": "Orzysz", "Żagań": "Żagań",
              "Świętoszów": (15.50, 51.40)}

TEXTS = {
    "rule": {"en": "A city gets an Encampment when two things hold. (a) Its powiat holds the seat of a garrison commander, a military "
                   "airfield, or a training ground of at least 10 km2. (b) MON counts at least 2 veterans per 1,000 residents of "
                   "the powiat, or at least 300 veterans and at least 0.8 per 1,000. It is a Fortress from 5 per 1,000, else a Garrison.",
             "pl": "Miasto dostaje obóz wojskowy, gdy spełnione są dwa warunki. (a) Jego powiat ma siedzibę dowódcy garnizonu, lotnisko wojskowe albo poligon o powierzchni co najmniej 10 km². (b) MON notuje co najmniej 2 weteranów na 1000 mieszkańców powiatu albo co najmniej 300 weteranów i co najmniej 0,8 na 1000. Od 5 na 1000 to twierdza, w pozostałych przypadkach garnizon."},
    "rules.garrisons": {"en": "The 108 garrisons of the annex to the regulation of the Minister of National Defence (Dz.U. 2025 poz. 934), "
                              "placed at the town of the commander's seat; where the seat is a village the garrison town or the "
                              "named town is used instead. Troop numbers are not published and show no data.", "pl": "108 garnizonów z załącznika do rozporządzenia Ministra Obrony Narodowej (Dz.U. 2025 poz. 934), umieszczonych w miejscowości siedziby dowódcy; gdy siedziba jest wsią, zamiast niej używana jest miejscowość garnizonu lub wskazana nazwa miejscowości. Liczebność wojsk nie jest publikowana i pozostaje bez danych."},
    "rules.airfields": {"en": "Every row of the MON register of military airfields and landing sites. The register gives no coordinates: "
                              "each is placed at the town or gmina named in it, and hospital helipads, ships and villages at the town "
                              "they belong to (marked as approximate).", "pl": "Każdy wiersz rejestru MON lotnisk wojskowych i lądowisk. Rejestr nie podaje współrzędnych: każde miejsce umieszczono w miejscowości lub gminie wpisanej w rejestrze, a lądowiska przy szpitalach, okręty i wsie w miejscowości, do której należą (oznaczone jako przybliżone)."},
    "rules.ranges": {"en": "Every training ground polygon of at least 10 km2 in the BDOO layer OT_KUPW_A, with the hexes whose centre it "
                           "covers (the hex at its centre when it covers none). Areas are planar km2 in EPSG:2180.", "pl": "Każdy obszar poligonu o powierzchni co najmniej 10 km² z warstwy BDOO OT_KUPW_A, wraz z heksami, których środek leży w jego obrębie (gdy żadnego, heks w jego środku). Powierzchnie płaskie, w km² w EPSG:2180."},
    "rules.wot": {"en": "One unit per Territorial Defence Force brigade command and battalion in the MON list, placed at the listed "
                        "place. Commands, schools and training centres are left out. MON lists the 203rd Border Defence Battalion twice "
                        "(under two brigades); both rows are kept.", "pl": "Jedna jednostka na każde dowództwo brygady WOT i batalion z listy MON, umieszczona w podanej miejscowości. Dowództwa, szkoły i ośrodki szkolenia są pominięte. MON wymienia 203. batalion dwa razy (pod dwiema brygadami); obie pozycje zostają."},
    "rules.veterans": {"en": "Veterans and wounded veterans registered in the powiat (MON statistics, 30 September 2026), per 1,000 residents "
                             "of the powiat. These are status holders, not serving soldiers.", "pl": "Weterani i weterani z uszczerbkiem na zdrowiu zarejestrowani w powiecie (statystyki MON, stan na 30 września 2026), na 1000 mieszkańców powiatu. To osoby ze statusem weterana, nie żołnierze w służbie czynnej."},
    "rules.names": {"en": "BDOO gives training grounds no names. A polygon takes the name of the nearest of five reference places "
                          "(Drawsko Pomorskie, Nowa Dęba, Orzysz, Żagań, Świętoszów) when its centre lies within 30 km of it; "
                          "every other polygon stays unnamed. Assigned names are flagged and should be confirmed.", "pl": "BDOO nie nadaje nazw poligonom. Obszar otrzymuje nazwę najbliższego spośród pięciu miejsc odniesienia (Drawsko Pomorskie, Nowa Dęba, Orzysz, Żagań, Świętoszów), gdy jego środek leży w odległości do 30 km od tego miejsca; pozostałe obszary pozostają bez nazwy. Nadane nazwy są oznaczone i wymagają potwierdzenia."},
    "rules.encampment": {"en": "Cities are the 380 powiats. A garrison, airfield or landing site counts in the powiat of its place; a "
                               "training ground counts in every powiat whose hexes it covers; landing sites and WOT units do not "
                               "qualify a city by themselves, but both count in the city's installations and their number. A place with a known point "
                               "(Kraków-Balice) counts in the powiat of the gmina that holds the point. The site shown is the first garrison, else airfield, else training "
                               "ground of the powiat.", "pl": "Jednostką są 380 powiatów. Garnizon, lotnisko lub lądowisko liczy się w powiecie swojego miejsca; poligon liczy się w każdym powiecie, który obejmuje swoimi heksami; lądowiska i jednostki WOT same nie kwalifikują miasta, ale wliczają się do obiektów miasta i ich liczby. Miejsce o znanym położeniu (Kraków-Balice) liczy się w powiecie gminy, w której leży ten punkt. Pokazywane miejsce to pierwszy garnizon, a gdy go brak, pierwsze lotnisko, a potem pierwszy poligon powiatu."},
    "caveats": {"en": "Military data here is public and partial. Positions are those of towns, not of barracks. No troop numbers or "
                      "spending by region are published, so none are shown. Veterans are status holders, not serving soldiers.", "pl": "Dane wojskowe są tu publiczne i niepełne. Położenia to miejscowości, nie koszary. Liczebność wojsk ani wydatki regionalne nie są publikowane, więc nie są pokazywane. Weterani to osoby ze statusem weterana, nie żołnierze w służbie czynnej."},
    "name_note": {"en": "Name assigned by position (BDOO has none): the polygon lies nearest to this reference place. Confirm on a map "
                        "before relying on it.", "pl": "Nazwa nadana według położenia (BDOO nie ma nazw): obszar leży najbliżej tego miejsca odniesienia. Przed użyciem sprawdź na mapie."},
    "veterans.unit_label": {"en": "veterans per 1,000 residents", "pl": "weterani na 1000 mieszkańców"},
    "kind.garrison": {"en": "Garrison", "pl": "Garnizon"},
    "kind.airfield": {"en": "Military airfield", "pl": "Lotnisko wojskowe"},
    "kind.landing_site": {"en": "Landing site", "pl": "Lądowisko"},
    "kind.range": {"en": "Training ground", "pl": "Poligon"},
    "kind.wot_unit": {"en": "Territorial Defence unit", "pl": "Jednostka Wojsk Obrony Terytorialnej (WOT)"},
    "component.land": {"en": "Land Forces", "pl": "Wojska Lądowe"},
    "component.air": {"en": "Air Force", "pl": "Siły Powietrzne"},
    "component.navy": {"en": "Navy", "pl": "Marynarka Wojenna"},
    "component.special": {"en": "Special Forces", "pl": "Wojska Specjalne"},
    "component.wot": {"en": "Territorial Defence Force", "pl": "Wojska Obrony Terytorialnej (WOT)"},
    "component.other": {"en": "Other", "pl": "Inne"},
}


def tx(key: str) -> str:
    return TEXTS[key]["en"]


def tp(key: str) -> str:
    return TEXTS[key]["pl"] or ""


_ASCII = str.maketrans({"ą": "a", "ć": "c", "ę": "e", "ł": "l", "ń": "n", "ó": "o", "ś": "s", "ź": "z", "ż": "z"})


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower().translate(_ASCII)).strip("-")


def encampment_tier(veterans, population, has_site: bool):
    if not has_site or veterans is None or not population:
        return None
    per = veterans / population * 1000
    if per >= MIN_PER_1000 or (veterans >= ALT_MIN_VETERANS and per >= ALT_PER_1000):
        return "fortress" if per >= FORTRESS_PER_1000 else "garrison"
    return None


class Places:
    def __init__(self, towns: list[dict], gminas: list[dict], aliases: dict[str, str],
                 points: dict[str, tuple[float, float]] | None = None, gmina_shapes: list[tuple[Shape, dict]] | None = None):
        self.aliases = aliases
        self.points, self.gmina_shapes = points or {}, gmina_shapes or []
        self.towns: dict[str, dict] = {}
        for t in towns:
            if t["name"] not in self.towns or t["population"] > self.towns[t["name"]]["population"]:
                self.towns[t["name"]] = t
        by_name = defaultdict(list)
        for g in gminas:
            by_name[g["name"]].append(g)
        self.gminas = {n: g[0] for n, g in by_name.items() if len(g) == 1}

    def at_point(self, name: str) -> dict | None:
        lon, lat = self.points[name]
        for shape, g in self.gmina_shapes:
            if shape.contains(lon, lat):
                return {"place": name, "kind": "point", "lon": lon, "lat": lat, "county": g["geoid"], "powiat": g["powiat"]}
        return None

    def resolve(self, name: str) -> dict | None:
        if name in self.points:
            return self.at_point(name)
        used = self.aliases.get(name, name)
        t = self.towns.get(used)
        if t:
            return {"place": used, "kind": "town", "lon": t["lon"], "lat": t["lat"], "county": t["gmina"], "powiat": t["powiat"]}
        g = self.gminas.get(used)
        if g:
            return {"place": used, "kind": "gmina", "lon": g["lon"], "lat": g["lat"], "county": g["geoid"], "powiat": g["powiat"]}
        if used != name:
            return self.resolve(used) if used in self.aliases else None
        return None


def gmina_centres(prg: dict) -> list[dict]:
    out = []
    for c in prg["counties"]:
        ring = max(c["rings"], key=len)
        out.append({"geoid": c["geoid"], "name": c["name"], "powiat": c["powiat"],
                    "lon": round(sum(p[0] for p in ring) / len(ring), 5), "lat": round(sum(p[1] for p in ring) / len(ring), 5)})
    return out


def gmina_shapes(prg: dict) -> list[tuple[Shape, dict]]:
    return [(Shape([[tuple(p) for p in ring] for ring in c["rings"]]), c) for c in prg["counties"]]


def km_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    dx = (a[0] - b[0]) * 111.32 * math.cos(math.radians((a[1] + b[1]) / 2))
    return math.hypot(dx, (a[1] - b[1]) * 110.57)


def name_ranges(polys: list[dict], refs: dict[str, tuple[float, float]]) -> dict[str, tuple[str, float]]:
    pairs = sorted((km_between((p["lon"], p["lat"]), pos), p["id"], name) for p in polys for name, pos in refs.items())
    out, used = {}, set()
    for km, pid, name in pairs:
        if km <= NAME_MAX_KM and pid not in out and name not in used:
            out[pid] = (name, round(km, 1))
            used.add(name)
    return out


def range_cells(grid: HexGrid, owner: list[int], rings_xy: list[list[tuple[float, float]]]) -> list[int]:
    shape = Shape(rings_xy)
    xs = [p[0] for r in rings_xy for p in r]
    ys = [p[1] for r in rings_xy for p in r]
    pad = grid.radius * 2
    out = []
    for cell in range(grid.size):
        if owner[cell] < 0:
            continue
        cx, cy = grid.center(*grid.col_row(cell))
        if min(xs) - pad <= cx <= max(xs) + pad and min(ys) - pad <= cy <= max(ys) + pad and shape.contains(cx, cy):
            out.append(cell)
    return out


def _installation(loc: Locator, world: dict, base: dict, res: dict, approx: bool) -> dict:
    x, y = loc.proj(res["lon"], res["lat"])
    cell = loc.land_cell(x, y)
    if cell < 0:
        raise ValueError(f"{base['id']}: {res['place']} is not on the map")
    county_ids = {c["geoid"] for c in world["counties"]}
    return {**base, "place": res["place"], "place_kind": res["kind"], "place_approx": approx,
            "x": round(x, 1), "y": round(y, 1), "cell": cell,
            "county": res["county"] if res["county"] in county_ids else None, "city": res["powiat"],
            "state": loc.abbrs[loc.owner[cell]]}


def _place(places: Places, names: list[str], what: str) -> tuple[dict, bool]:
    for i, n in enumerate(names):
        r = places.resolve(n)
        if r:
            return r, i > 0 or n in places.aliases
    raise ValueError(f"{what}: none of {names} is a town or a gmina")


def build_installations(world, loc, places, garrisons, dane, kupw):
    out, seen = [], Counter()

    def uid(prefix, name):
        base = f"{prefix}-{slug(name)}".rstrip("-")
        seen[base] += 1
        return base if seen[base] == 1 else f"{base}-{seen[base]}"

    def row(**kw):
        return {"id": kw.pop("id"), "kind": kw.pop("kind"), "name": kw.pop("name"), "component": kw.pop("component", None),
                "unit_type": kw.pop("unit_type", None), "area_km2": None, "cells": None, "troops": None,
                "name_assigned": False, "name_note": None, "name_note_pl": None, "source": kw.pop("source")}

    for g in garrisons:
        res, approx = _place(places, [g["seat"], g["name"]], f"garrison {g['name']}")
        out.append(_installation(loc, world, row(id=uid("garrison", g["name"]), kind="garrison", name=g["name"], source=KIND_SOURCE["garrison"]), res, approx))
    for a in dane["airfields"]:
        res, approx = _place(places, [a["name"]], f"{a['kind']} {a['name']}")
        out.append(_installation(loc, world, row(id=uid(a["kind"].replace("_", "-"), a["name"]), kind=a["kind"], name=a["name"], source=KIND_SOURCE[a["kind"]]), res, approx))
    for u in dane["wot"]:
        res, approx = _place(places, [u["place"]], f"WOT {u['name']}")
        ident = uid(f"wot-{u['unit_type']}-{u['number']}", u["place"] if u["unit_type"] == "battalion" else "")
        out.append(_installation(loc, world, row(id=ident, kind="wot_unit", name=u["name"], component="wot", unit_type=u["unit_type"],
                                                 source=KIND_SOURCE["wot_unit"]), res, approx))
    polys = [r for r in kupw["ranges"] if r["area_km2"] >= MIN_RANGE_KM2]
    refs = {}
    for name, ref in RANGE_REFS.items():
        if isinstance(ref, str):
            r = places.resolve(ref)
            refs[name] = (r["lon"], r["lat"])
        else:
            refs[name] = ref
    named = name_ranges(polys, refs)
    for p in polys:
        rings_xy = [[loc.proj(lo, la) for lo, la in ring] for ring in p["rings"]]
        cells = range_cells(loc.grid, loc.owner, rings_xy)
        x, y = loc.proj(p["lon"], p["lat"])
        centre = loc.land_cell(x, y)
        if not cells:
            cells = [centre] if centre >= 0 else []
        if not cells:
            raise ValueError(f"range {p['id']} covers no Polish land")
        ci = loc.county[centre] if centre >= 0 else -1
        county = loc.counties[ci] if ci >= 0 else None
        name = named.get(p["id"], (None,))[0]
        base = row(id=f"range-{slug(p['id'])[-8:]}", kind="range", name=name, source=KIND_SOURCE["range"])
        base.update({"area_km2": round(p["area_km2"], 1), "cells": cells, "name_assigned": name is not None,
                     "name_note": tx("name_note") if name else None, "name_note_pl": tp("name_note") if name else None})
        cell = centre if centre >= 0 else cells[0]
        pw = Counter(loc.counties[loc.county[c]]["powiat"] for c in cells if loc.county[c] >= 0)
        base.update({"x": round(x, 1), "y": round(y, 1), "cell": cell, "county": county["geoid"] if county else None,
                     "city": county["powiat"] if county else None, "state": loc.abbrs[loc.owner[cell]],
                     "powiats": sorted(pw)})
        out.append(base)
    order = {k: i for i, k in enumerate(["garrison", "airfield", "landing_site", "wot_unit", "range"])}
    out.sort(key=lambda i: (order[i["kind"]], -(i["area_km2"] or 0), i["name"] or "~", i["id"]))
    return out


def build_cities(installations, cities, vets):
    by_city = defaultdict(list)
    for i in installations:
        for pw in (i["powiats"] if i["kind"] == "range" else [i["city"]]):
            by_city[pw].append(i)
    out, camps = {}, []
    for c in cities:
        if c["tier"] != "city":
            continue
        cid = c["id"]
        v = vets.get(cid)
        objs = sorted(by_city.get(cid, []), key=lambda i: (KIND_ORDER.index(i["kind"]), -(i["area_km2"] or 0), i["name"] or "~", i["id"]))
        if not objs and v is None:
            continue
        per = round(v / c["population"] * 1000, 2) if v is not None and c.get("population") else None
        site = next((i for k in ("garrison", "airfield", "range") for i in objs if i["kind"] == k), None)
        tier = encampment_tier(v, c.get("population"), site is not None)
        out[cid] = {"veterans": v, "veterans_per_1000": per, "tier": tier, "installations": [i["id"] for i in objs[:MAX_CITY_INSTALLATIONS]],
                    "installation_count": len(objs)}
        if tier:
            camps.append({"city": cid, "tier": tier, "veterans": v, "veterans_per_1000": per, "site": site["id"],
                          "site_source": SITE_SOURCE[site["kind"]], "installation_count": len(objs)})
    camps.sort(key=lambda e: (-e["veterans_per_1000"], e["city"]))
    return out, camps


def build() -> None:
    world = json.loads((WEB_DATA / "world.json").read_text())
    cities = json.loads((WEB_DATA / "cities.json").read_text())
    loc = Locator(world)
    prg = load_interim("pl_prg")
    airports = {a["icao"]: (a["lon"], a["lat"]) for a in load_interim_payload("ourairports")["data"]["airports"].values()}
    points = {name: airports[icao] for name, icao in PLACE_POINT_ICAO.items()}
    places = Places(load_interim("pl_towns")["towns"], gmina_centres(prg), PLACE_ALIASES, points, gmina_shapes(prg))
    gar_p, dane_p = load_interim_payload("pl_mon_garrisons"), load_interim_payload("mon_dane")
    kupw_p, vet_p = load_interim_payload("pl_bdoo_kupw"), load_interim_payload("pl_mon_weterani")
    inst = build_installations(world, loc, places, gar_p["data"]["garrisons"], dane_p["data"], kupw_p["data"])
    vets = {r["teryt"]: r["total"] for r in vet_p["data"]["powiaty"]}
    by_city, camps = build_cities(inst, cities, vets)
    for i in inst:
        i.pop("powiats", None)

    def text_map(prefix):
        keys = [k for k in TEXTS if k.startswith(prefix + ".")]
        return {k.split(".", 1)[1]: tx(k) for k in keys}, {k.split(".", 1)[1]: tp(k) for k in keys}

    rules, rules_pl = text_map("rules")
    kinds = [{"id": k, "name": tx(f"kind.{k}"), "name_pl": tp(f"kind.{k}")} for k in ("garrison", "airfield", "landing_site", "range", "wot_unit")]
    comps = [{"id": k, "name": tx(f"component.{k}"), "name_pl": tp(f"component.{k}")} for k in ("land", "air", "navy", "special", "wot", "other")]
    doc = {
        "version": 1,
        "vintage": {"garrisons": gar_p["vintage"], "airfields": dane_p["vintage"], "ranges": kupw_p["vintage"],
                    "wot": dane_p["vintage"], "veterans": vet_p["vintage"]},
        "sources": ["pl_mon_garrisons", "mon_dane", "pl_bdoo_kupw", "pl_mon_weterani"],
        "rule": tx("rule"), "rule_pl": tp("rule"),
        "rules": rules, "rules_pl": rules_pl,
        "caveats": tx("caveats"), "caveats_pl": tp("caveats"),
        "kinds": kinds, "components": comps,
        "installations": inst,
        "cities": by_city,
        "encampments": camps,
        "veterans": {"year": int(vet_p["data"]["date"][:4]), "level": "powiat", "total": vet_p["data"]["total"],
                     "unit_label": tx("veterans.unit_label"), "unit_label_pl": tp("veterans.unit_label")},
        "states": None,
        "national": None,
    }
    write_web("military.json", doc)
    kinds_n = Counter(i["kind"] for i in inst)
    print(f"    installations: {dict(kinds_n)}; named ranges: {[i['name'] for i in inst if i['kind'] == 'range' and i['name']]}; "
          f"cities: {len(by_city)}, encampments: {Counter(e['tier'] for e in camps)}")


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "military.json"
    if not path.exists():
        return [("NOTE", "military.json not built (run: build military --deps)")]
    doc = json.loads(path.read_text())
    out = []
    for k in ("version", "vintage", "sources", "rule", "rules", "caveats", "kinds", "components", "installations", "cities", "encampments", "veterans"):
        if k not in doc:
            out.append(("FAIL", f"military.json lacks '{k}'"))
    if out:
        return out
    if doc["version"] != 1:
        out.append(("FAIL", f"military.json version {doc['version']!r} (expected 1)"))
    inst = doc["installations"]
    counts = Counter(i.get("kind") for i in inst)
    if counts["garrison"] != 108:
        out.append(("FAIL", f"military.json has {counts['garrison']} garrisons (the regulation lists 108)"))
    ids = [i.get("id") for i in inst]
    if len(ids) != len(set(ids)):
        out.append(("FAIL", "military.json: duplicate installation ids"))
    if any(i.get("troops") is not None for i in inst):
        out.append(("FAIL", "military.json: troops must stay null (nobody publishes them)"))
    kinds = {k["id"] for k in doc["kinds"]}
    if {i.get("kind") for i in inst} - kinds:
        out.append(("FAIL", "military.json: an installation kind is missing from kinds[]"))
    if any(r.get("name_assigned") and not r.get("name_note") for r in inst):
        out.append(("FAIL", "military.json: an assigned range name has no name_note"))
    wpath, cpath = Path(web_dir) / "world.json", Path(web_dir) / "cities.json"
    world = json.loads(wpath.read_text()) if wpath.exists() else None
    if not world or "grid" not in world:
        return out + [("NOTE", "military.json: world.json unavailable, cell checks skipped")]
    owner, n = world["owner"], HexGrid(**world["grid"]).size
    county_ids = {c["geoid"] for c in world["counties"]}
    city_ids = {c["id"] for c in json.loads(cpath.read_text()) if c.get("tier") == "city"} if cpath.exists() else set()
    bad = []
    for i in inst:
        cells = [i.get("cell")] + list(i.get("cells") or [])
        if any(not isinstance(c, int) or not 0 <= c < n or owner[c] < 0 for c in cells):
            bad.append(f"{i.get('id')}: a cell is not Polish land")
        if i.get("county") is not None and i["county"] not in county_ids:
            bad.append(f"{i.get('id')}: unknown county {i['county']}")
        if city_ids and i.get("city") is not None and i["city"] not in city_ids:
            bad.append(f"{i.get('id')}: city {i['city']} is no city")
        if i.get("kind") == "range" and (not i.get("cells") or not (i.get("area_km2") or 0) >= MIN_RANGE_KM2):
            bad.append(f"{i.get('id')}: range without cells or under {MIN_RANGE_KM2:g} km2")
    if bad:
        out.append(("FAIL", f"military.json installations: {len(bad)} problems, e.g. {bad[:3]}"))
    else:
        out.append(("PASS", f"military.json: {len(inst)} installations {dict(counts)}"))
    id_set = set(ids)
    probs = []
    for cid, c in doc["cities"].items():
        if city_ids and cid not in city_ids:
            probs.append(f"{cid} is no city")
        if any(x not in id_set for x in c["installations"]):
            probs.append(f"{cid}: unknown installation")
    for e in doc["encampments"]:
        if e["site"] not in id_set or e["city"] not in doc["cities"] or doc["cities"][e["city"]]["tier"] != e["tier"]:
            probs.append(f"encampment {e['city']} does not match cities[]")
    if probs:
        out.append(("FAIL", f"military.json cities/encampments: {len(probs)} problems, e.g. {probs[:3]}"))
    else:
        out.append(("PASS", f"military.json: {len(doc['cities'])} cities, {len(doc['encampments'])} encampments "
                            f"{dict(Counter(e['tier'] for e in doc['encampments']))}"))
    size = path.stat().st_size
    if size > 300_000:
        out.append(("WARN", f"military.json is {size / 1e3:.0f} kB (eager files should stay under ~300 kB)"))
    return out
