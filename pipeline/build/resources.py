from __future__ import annotations

import math
import re
from collections import defaultdict
from pathlib import Path

from ..core.country import WOJ
from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from ..sources.pl_bilans import match_key, norm
from ..sources.pl_midas import ring_centroid

REQUIRES = ["_world", "pl_prg", "pl_midas", "pl_bilans", "pl_ure_oze", "jrc_ppdb"]
PRODUCES = ["resources.json"]

COAL_PLANT_MIN, GAS_PLANT_MIN, PUMPED_MIN, HYDRO_MIN = 200, 200, 100, 20
WIND_MIN, SOLAR_MIN = 50, 50
SITE_KM = 3.0
LAND_RINGS = 3

MINING = ("coal", "lignite", "copper", "salt", "oil", "gas")
TEXTS = {
    "output_rule": {
        "en": "The output is the deposit's production in 2025, in tonnes (thousand m3 for gas), from the "
              "PIG-PIB Bilans zasobów złóż kopalin w Polsce as of 31 Dec 2025 (thousand t and million m3 as published, "
              "multiplied by 1000). A deposit is matched to its Bilans row by name (MIDAS, deposit name) after dropping every "
              "non-ASCII letter on both sides, because the PDF text layer loses some Polish letters. A mineral is read only "
              "when its deposit rows add up to the national total the Bilans prints, and no number is typed by hand. "
              "Output, unit and year have no data for a deposit without a Bilans row, with an ambiguous name, "
              "with no extraction recorded ('-'), or of a mineral that was not read reliably. Not read: {skipped}.",
        "pl": "Wydobycie to produkcja złoża w 2025 r., w tonach (tys. m3 dla gazu), z Bilansu "
              "zasobów złóż kopalin w Polsce PIG-PIB wg stanu na 31 XII 2025 (tys. t i mln m3 jak w publikacji, pomnożone przez "
              "1000). Złoże jest dopasowane do wiersza Bilansu po nazwie (MIDAS, nazwa złoża) po odrzuceniu z obu stron "
              "wszystkich liter spoza ASCII, bo warstwa tekstowa PDF gubi część polskich liter. Kopalina jest czytana tylko "
              "wtedy, gdy wiersze jej złóż sumują się do krajowej sumy drukowanej w Bilansie; żadna liczba nie jest wpisana "
              "ręcznie. Wydobycie, jednostka i rok nie mają danych dla złoża bez wiersza w Bilansie, o niejednoznacznej "
              "nazwie, bez zapisanego wydobycia ('-') albo kopaliny, której nie udało się wiarygodnie odczytać. "
              "Nieodczytane: {skipped}.",
    },
    "none": {"en": "none", "pl": "brak"},
    "class_rule": {
        "en": "Design classification of our own resource types, not data from a publisher (after the strategy-game resource "
              "classes): strategic = fuels and the power plants that burn them (hard coal, lignite, oil, gas, coal and gas "
              "plants); luxury = salt, the one mineral kept for trade and prestige; bonus = everything else, the "
              "other mineral (copper ore) and the water, wind and solar plants that give a tile a flat bonus.",
        "pl": "Klasyfikacja projektowa naszych własnych typów zasobów, nie dane wydawcy (wzorowana na klasach zasobów w "
              "grach strategicznych): strategiczne = paliwa i elektrownie, które je spalają (węgiel kamienny, węgiel brunatny, "
              "ropa, gaz, elektrownie węglowe i gazowe); luksusowe = sól, jedyna kopalina trzymana dla handlu i prestiżu; "
              "bonusowe = cała reszta, czyli pozostała kopalina (rudy miedzi) oraz elektrownie wodne, wiatrowe i słoneczne, "
              "które dają polu stały bonus.",
    },
}
CLASS = {"coal": "strategic", "lignite": "strategic", "oil": "strategic", "gas": "strategic", "coal_plant": "strategic",
         "gas_plant": "strategic", "salt": "luxury", "copper": "bonus", "hydro": "bonus", "pumped_storage": "bonus",
         "wind": "bonus", "solar": "bonus"}

MINERAL = {"coal": "hard coal", "lignite": "lignite", "copper": "copper ore", "salt": "salt", "oil": "crude oil",
           "gas": "natural gas"}
JRC_CLASS = {"Fossil Hard coal": "coal", "Fossil Brown coal/Lignite": "coal", "Fossil Coal-derived gas": "coal",
             "Fossil Gas": "gas", "Hydro Pumped Storage": "pumped", "Hydro Run-of-river and poundage": "hydro"}
AREAS_RULE = ("Active mining areas (MIDAS, status 'aktualny') of the same deposit are one item; its point is the "
              "area-weighted centre of the areas and its size is their total area in km² (the deposit's 2025 output "
              "is shown as its output). An area whose centre is not on Polish land (Baltic gas fields) is left out.")


def _plural(n: int, one: str, few: str, many: str) -> str:
    if n == 1:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def _t(id, name, name_pl, category, emoji, color, unit, description, description_pl, source):
    return {"id": id, "name": name, "name_pl": name_pl, "category": category, "class": CLASS[id], "emoji": emoji, "icon": f"r-{id}",
            "color": color, "unit": unit, "unit_pl": unit, "description": description, "description_pl": description_pl,
            "source": source}


AREAS_RULE_PL = ("Aktywne obszary górnicze (MIDAS, status „aktualny”) tego samego złoża tworzą jeden obiekt; jego punkt to "
                 "środek ważony powierzchnią, a jego wielkość to suma ich powierzchni w km² (wydobycie złoża w 2025 r. jest podane jako jego wydobycie). Obszar, którego środek nie leży na lądzie polskim (złoża gazu na Bałtyku), jest pomijany.")

TYPES = [
    _t("coal", "Hard coal", "Węgiel kamienny", "mineral", "⛏️", "#3b3b3b", "km²",
       f"Active hard-coal mining areas. {AREAS_RULE}", f"Aktywne obszary górnictwa węgla kamiennego. {AREAS_RULE_PL}", "pl_midas"),
    _t("lignite", "Lignite", "Węgiel brunatny", "mineral", "🟤", "#6b4a2b", "km²",
       f"Active lignite (brown coal) mining areas. {AREAS_RULE}", f"Aktywne obszary górnictwa węgla brunatnego (lignitu). {AREAS_RULE_PL}", "pl_midas"),
    _t("copper", "Copper ore", "Rudy miedzi", "mineral", "🥉", "#b87333", "km²",
       f"Active copper-ore mining areas (the KGHM basin). {AREAS_RULE}", f"Aktywne obszary górnictwa rud miedzi (zagłębie KGHM). {AREAS_RULE_PL}", "pl_midas"),
    _t("salt", "Salt", "Sól", "mineral", "🧂", "#d8d4c8", "km²",
       f"Active rock-salt, potash-salt and brine mining areas. {AREAS_RULE}",
       f"Aktywne obszary górnictwa soli kamiennej, soli potasowej i solanek. {AREAS_RULE_PL}", "pl_midas"),
    _t("oil", "Crude oil", "Ropa naftowa", "mineral", "🛢️", "#3a2f2a", "km²",
       f"Active crude-oil mining areas. {AREAS_RULE}", f"Aktywne obszary górnictwa ropy naftowej. {AREAS_RULE_PL}", "pl_midas"),
    _t("gas", "Natural gas", "Gaz ziemny", "mineral", "🔥", "#8fb3c9", "km²",
       f"Active natural-gas mining areas (coal-bed methane is left out). {AREAS_RULE}",
       f"Aktywne obszary górnictwa gazu ziemnego (metan z pokładów węgla pominięty). {AREAS_RULE_PL}", "pl_midas"),
    _t("coal_plant", "Coal and lignite power plant", "Elektrownia węglowa", "energy", "🏭", "#5a5a5a", "MW",
       f"Sites with at least {COAL_PLANT_MIN} MW of hard-coal, lignite and coal-derived-gas units in service. Units "
       f"less than {SITE_KM:g} km apart form one site (Kozienice 1 and 2); the figure shown is the site's net capacity. JRC-PPDB-OPEN "
       "v1.0 is from 2019: later closures and openings are not in it, and PSE data (which misses 12 of its 42 plants "
       "in the JRC list) is not used.",
       f"Zespoły o mocy co najmniej {COAL_PLANT_MIN} MW jednostek węglowych, brunatnowęglowych i na gaz z węgla, w eksploatacji. "
       f"Jednostki oddalone od siebie o mniej niż {SITE_KM:g} km tworzą jeden zespół (Kozienice 1 i 2); pokazana liczba to moc netto "
       "zespołu. JRC-PPDB-OPEN v1.0 pochodzi z 2019 r.: późniejsze wyłączenia i uruchomienia nie są w nim ujęte, a danych "
       "PSE (które pomija 12 z 42 elektrowni z listy JRC) nie używa się.", "jrc_ppdb"),
    _t("gas_plant", "Gas power plant", "Elektrownia gazowa", "energy", "⚡", "#f08a24", "MW",
       f"Sites with at least {GAS_PLANT_MIN} MW of natural-gas units in service (JRC-PPDB-OPEN, 2019). Same site rule "
       "as coal plants; oil-fired and biomass units are not shown.",
       f"Zespoły o mocy co najmniej {GAS_PLANT_MIN} MW jednostek na gaz ziemny, w eksploatacji (JRC-PPDB-OPEN, 2019). Ta sama "
       "reguła zespołu co dla elektrowni węglowych; jednostki olejowe i na biomasę nie są pokazywane.", "jrc_ppdb"),
    _t("hydro", "Hydro plant", "Elektrownia wodna", "energy", "💧", "#3fa7d6", "MW",
       f"Hydro plants of at least {HYDRO_MIN} MW: JRC run-of-river plants and URE hydro installations summed per locality "
       "(Mapa OZE, 30.09.2026), the second counted only where JRC has no hydro or pumped-storage site in the same hex.",
       f"Elektrownie wodne o mocy co najmniej {HYDRO_MIN} MW: przepływowe z JRC oraz instalacje wodne z URE zsumowane według "
       "miejscowości (Mapa OZE, 30.09.2026); te drugie liczone tylko tam, gdzie JRC nie ma elektrowni wodnej ani "
       "szczytowo-pompowej w tym samym heksie.", "jrc_ppdb"),
    _t("pumped_storage", "Pumped-storage plant", "Elektrownia szczytowo-pompowa", "energy", "🔄", "#2f7fb8", "MW",
       f"Pumped-storage sites of at least {PUMPED_MIN} MW (JRC-PPDB-OPEN, 2019).",
       f"Zespoły szczytowo-pompowe o mocy co najmniej {PUMPED_MIN} MW (JRC-PPDB-OPEN, 2019).", "jrc_ppdb"),
    _t("wind", "Wind farms", "Farma wiatrowa", "energy", "🌬️", "#9fd8cb", "MW",
       f"Wind installations summed per gmina, shown where a gmina totals at least {WIND_MIN} MW (URE Mapa OZE, "
       "30.09.2026; no offshore wind). The point is the gmina's representative hex.",
       f"Instalacje wiatrowe zsumowane według gmin, pokazywane tam, gdzie gmina ma łącznie co najmniej {WIND_MIN} MW (URE "
       "Mapa OZE, 30.09.2026; bez morskich farm wiatrowych). Punkt to heks reprezentatywny gminy.", "pl_ure_oze"),
    _t("solar", "Solar farms", "Farma słoneczna", "energy", "☀️", "#ffc93c", "MW",
       f"Solar installations summed per gmina, shown where a gmina totals at least {SOLAR_MIN} MW (URE Mapa OZE, "
       "30.09.2026; micro-installations are not included). The point is the gmina's representative hex.",
       f"Instalacje fotowoltaiczne zsumowane według gmin, pokazywane tam, gdzie gmina ma łącznie co najmniej {SOLAR_MIN} MW "
       "(URE Mapa OZE, 30.09.2026; mikroinstalacje nie są wliczane). Punkt to heks reprezentatywny gminy.", "pl_ure_oze"),
]
TYPE_IDS = [t["id"] for t in TYPES]
RANK = {t: i for i, t in enumerate(TYPE_IDS)}

NOT_ADDITIVE = {"oil", "gas"}
SUMMARY_NOTE = ("Totals of the mapped sites only: each type has a size threshold (see its description), so these are "
                "not a voivodeship's or the nation's full capacity or output. Oil and gas areas are counted but their "
                "area is not summed.")
SUMMARY_NOTE_PL = ("Sumy tylko z naniesionych obiektów: każdy typ ma próg wielkości (patrz jego opis), więc to nie jest pełna "
                   "moc ani produkcja województwa czy kraju. Obszary ropy i gazu są liczone, ale ich powierzchni się nie sumuje.")


def attach_output(items: list[dict], bilans: dict) -> list[str]:
    index = {m: {norm(d["name"]): d["output"] for d in v.get("deposits", [])} for m, v in bilans.items()}
    for it in items:
        if it["type"] not in MINING:
            continue
        found, out = match_key(index.get(it["type"], {}), norm(it["name"]))
        ok = found and out is not None
        v = bilans.get(it["type"], {})
        it["output"], it["output_unit"], it["output_year"] = (out, v["unit"], v["year"]) if ok else (None, None, None)
    return [m for m in MINING if bilans.get(m, {}).get("skipped") or m not in bilans]


def summarize(items: list[dict], types: list[dict]) -> dict:
    def blank(t):
        return {"count": 0, "value": None if t["id"] in NOT_ADDITIVE else 0, "unit": t["unit"]}

    by_id = {t["id"]: t for t in types}
    national = {t["id"]: blank(t) for t in types}
    states: dict[str, dict] = {}
    for it in items:
        t = by_id[it["type"]]
        rows = [national[t["id"]]]
        if it["state"]:
            rows.append(states.setdefault(it["state"], {}).setdefault(t["id"], blank(t)))
        for row in rows:
            row["count"] += 1
            if row["value"] is not None and it["value"] is not None:
                row["value"] += it["value"]
    for row in [*national.values(), *(r for st in states.values() for r in st.values())]:
        if row["value"] is not None:
            row["value"] = round(row["value"])
    return {"note": SUMMARY_NOTE, "note_pl": SUMMARY_NOTE_PL, "national": national, "states": dict(sorted(states.items()))}


_SUFFIX = re.compile(r"\s+[–-]\s+(.*)$")
KIND = {"gmina wiejska": {"rural"}, "gmina miejska": {"urban"}, "gm. m.-w.": {"urban_rural"},
        "miasto": {"urban_rural"}, "obszar wiejski": {"urban_rural"}}


def _norm(s: str) -> str:
    return " ".join(s.lower().replace("m.st.", "").replace("m. ", "").replace("powiat ", "").split())


class GminaIndex:
    def __init__(self, gminas: list[dict]):
        self.by = defaultdict(list)
        for g in gminas:
            self.by[(g["woj"], _norm(g["powiat"]), _norm(g["name"]))].append(g)

    def find(self, woj: str, powiat: str, gmina: str) -> str | None:
        name, kind = gmina, None
        if gmina.startswith("M. "):
            name, kind = gmina[3:], {"urban"}
        elif m := _SUFFIX.search(gmina):
            name, kind = gmina[:m.start()], KIND.get(m.group(1))
        cands = self.by.get((woj, _norm(powiat), _norm(name)), [])
        if kind and len(cands) > 1:
            cands = [g for g in cands if g["type"] in kind] or cands
        return cands[0]["geoid"] if cands else None


def over_threshold(parts: list[tuple[str, float]], minimum: float) -> dict[str, float]:
    total = defaultdict(float)
    for geoid, mw in parts:
        total[geoid] += mw
    return {g: round(mw, 3) for g, mw in total.items() if mw >= minimum}


def _km(a, b) -> float:
    return math.hypot((a["lat"] - b["lat"]) * 111.2, (a["lon"] - b["lon"]) * 111.2 * math.cos(math.radians(a["lat"])))


def cluster_sites(units: list[dict]) -> list[dict]:
    groups: list[list[dict]] = []
    for u in sorted(units, key=lambda u: -u["mw"]):
        near = [g for g in groups if any(_km(u, v) <= SITE_KM for v in g)]
        merged = [u] + [v for g in near for v in g]
        groups = [g for g in groups if g not in near] + [merged]
    sites = []
    for g in groups:
        mw = sum(u["mw"] for u in g)
        plants = {}
        for u in g:
            plants[u["plant"]] = plants.get(u["plant"], 0) + u["mw"]
        lead = max(plants, key=plants.get)
        name = re.sub(r"\s+\d+$", "", lead) if len(plants) > 1 else lead
        years = sorted(int(u["year"]) for u in g if u.get("year") and str(u["year"]).isdigit())
        sites.append({"name": name, "mw": mw, "lat": sum(u["lat"] * u["mw"] for u in g) / mw,
                      "lon": sum(u["lon"] * u["mw"] for u in g) / mw, "units": len(g),
                      "years": [years[0], years[-1]] if years else None, "plants": sorted(plants)})
    return sites


class Placer:
    def __init__(self, world: dict):
        self.proj = MapProjection(**world["projection"])
        self.grid = HexGrid(**world["grid"])
        self.owner, self.county = world["owner"], world["county"]
        self.geoids = world["counties"]
        self.geoid_index = {g: i for i, g in enumerate(self.geoids)}
        self.cells_of = defaultdict(list)
        for c, k in enumerate(self.county):
            if k >= 0 and self.owner[c] >= 0:
                self.cells_of[k].append(c)
        self.abbr = {w["fips"]: w["abbr"] for w in WOJ}

    def land(self, cell: int) -> bool:
        return cell >= 0 and self.owner[cell] >= 0 and self.county[cell] >= 0

    def nearest_land(self, x, y, rings=LAND_RINGS) -> int:
        cell = self.grid.cell_at(x, y)
        if cell < 0:
            return -1
        if self.land(cell):
            return cell
        seen, frontier = {cell}, [cell]
        for _ in range(rings):
            ring = []
            for c in frontier:
                for n in self.grid.neighbours(c):
                    if n not in seen:
                        seen.add(n)
                        ring.append(n)
            land = [n for n in ring if self.land(n)]
            if land:
                return min(land, key=lambda n: self._d2(n, x, y))
            frontier = ring
        return -1

    def _d2(self, cell, x, y) -> float:
        cx, cy = self.grid.center(*self.grid.col_row(cell))
        return (cx - x) ** 2 + (cy - y) ** 2

    def gmina_cell(self, geoid: str, centroid_xy: tuple[float, float]) -> int:
        x, y = centroid_xy
        own = self.cells_of.get(self.geoid_index[geoid])
        if own:
            return min(own, key=lambda c: self._d2(c, x, y))
        return self.nearest_land(x, y, rings=6)

    def where(self, cell: int) -> tuple[str, str]:
        geoid = self.geoids[self.county[cell]]
        return self.abbr[geoid[:2]], geoid[:4]


def _item(type_id, name, cell, x, y, value, detail, detail_pl, place: Placer, name_pl=None):
    state, powiat = place.where(cell)
    if place.grid.cell_at(x, y) != cell:
        x, y = place.grid.center(*place.grid.col_row(cell))
    item = {"type": type_id, "name": name, "x": round(x, 1), "y": round(y, 1), "cell": cell,
            "value": round(value, 1), "detail": detail, "detail_pl": detail_pl, "state": state, "city": powiat,
            "cbsa": powiat}
    if name_pl:
        item["name_pl"] = name_pl
    return item


def mining_items(areas: list[dict], place: Placer, dropped: list[str]) -> list[dict]:
    groups = defaultdict(list)
    for a in areas:
        for t in a["types"]:
            groups[(t, a["deposit"] or a["name"])].append(a)
    items = []
    for (t, deposit), g in groups.items():
        area = sum(a["area_km2"] for a in g)
        lon = sum(a["lon"] * (a["area_km2"] or 1 / len(g)) for a in g) / (area or 1)
        lat = sum(a["lat"] * (a["area_km2"] or 1 / len(g)) for a in g) / (area or 1)
        x, y = place.proj(lon, lat)
        cell = place.grid.cell_at(x, y)
        if not place.land(cell):
            dropped.append(f"{t} {deposit}")
            continue
        names = ", ".join(sorted({a["name"] for a in g if a["name"]}))
        others = sorted({m.strip().capitalize() for a in g for m in (a["minerals"] or "").split(",")
                         if m.strip() and not any(k in m for k in ("WĘGL", "RUDY", "SOLE", "SOLANKA", "ROPY", "GAZ"))})
        detail = (f"{len(g)} mining area{'s' if len(g) > 1 else ''} ({names}), {area:.1f} km², PIG-PIB MIDAS"
                  + (f"; also {', '.join(others[:3])}" if others else ""))
        n = len(g)
        detail_pl = (f"{n} {_plural(n, 'obszar górniczy', 'obszary górnicze', 'obszarów górniczych')} ({names}), "
                     f"{area:.1f}".replace(".", ",") + " km², PIG-PIB MIDAS" + (f"; także {', '.join(others[:3])}" if others else ""))
        items.append(_item(t, deposit, cell, x, y, area, detail, detail_pl, place))
    return items


def thermal_items(units: list[dict], place: Placer) -> list[dict]:
    by_class = defaultdict(list)
    for u in units:
        if u["status"] == "COMMISSIONED" and (c := JRC_CLASS.get(u["type"])):
            by_class[c].append(u)
    spec = {"coal": ("coal_plant", COAL_PLANT_MIN), "gas": ("gas_plant", GAS_PLANT_MIN),
            "pumped": ("pumped_storage", PUMPED_MIN), "hydro": ("hydro", HYDRO_MIN)}
    items = []
    for c, (type_id, minimum) in spec.items():
        for s in cluster_sites(by_class[c]):
            if s["mw"] < minimum:
                continue
            x, y = place.proj(s["lon"], s["lat"])
            cell = place.nearest_land(x, y)
            if cell < 0:
                continue
            yrs = f", commissioned {s['years'][0]}" + (f"-{s['years'][1]}" if s["years"][1] != s["years"][0] else "") if s["years"] else ""
            detail = f"{s['units']} unit{'s' if s['units'] > 1 else ''}{yrs}; JRC-PPDB-OPEN 2019"
            yrs_pl = ""
            if s["years"]:
                a, b = s["years"]
                yrs_pl = f", oddane w {a}" if a == b else f", oddane w latach {a}-{b}"
            units = s["units"]
            detail_pl = f"{units} {_plural(units, 'agregat', 'agregaty', 'agregatów')}{yrs_pl}; JRC-PPDB-OPEN 2019"
            items.append(_item(type_id, s["name"], cell, x, y, s["mw"], detail, detail_pl, place))
    return items


def load_gminas() -> tuple[GminaIndex, dict]:
    prg = load_interim("pl_prg")
    pw = {p["teryt"]: p["name"] for p in prg["powiaty"]}
    wn = {w["fips"]: w["name"] for w in WOJ}
    gm = [{"geoid": c["geoid"], "name": c["name"], "powiat": pw[c["powiat"]], "woj": wn[c["state_fips"]], "type": c["type"]}
          for c in prg["counties"]]
    centroids = {}
    for c in prg["counties"]:
        sx = sy = sa = 0.0
        for ring in c["rings"]:
            x, y, a = ring_centroid(ring)
            sx, sy, sa = sx + x * abs(a), sy + y * abs(a), sa + abs(a)
        centroids[c["geoid"]] = (sx / sa, sy / sa) if sa else (c["rings"][0][0][0], c["rings"][0][0][1])
    return GminaIndex(gm), centroids


def ure_items(ure: dict, place: Placer, index: GminaIndex, centroids: dict, unmatched: list[str],
              taken: set[int]) -> list[dict]:
    parts = {"wind": [], "solar": []}
    info = defaultdict(lambda: {"n": 0, "places": []})
    for g in ure["gminas"]:
        geoid = index.find(g["woj"], g["powiat"], g["gmina"])
        if geoid is None:
            unmatched.append(f"{g['type']} {g['woj']}/{g['powiat']}/{g['gmina']} {g['mw']} MW")
            continue
        parts[g["type"]].append((geoid, g["mw"]))
        i = info[(g["type"], geoid)]
        i["n"] += g["n"]
        i["places"] += g["places"]
    items = []
    minimum = {"wind": WIND_MIN, "solar": SOLAR_MIN}
    gname = {c["geoid"]: c for c in load_interim("pl_prg")["counties"]}
    for t in ("wind", "solar"):
        for geoid, mw in over_threshold(parts[t], minimum[t]).items():
            lon, lat = centroids[geoid]
            cell = place.gmina_cell(geoid, place.proj(lon, lat))
            if cell < 0:
                unmatched.append(f"{t} {geoid} has no land cell")
                continue
            cx, cy = place.grid.center(*place.grid.col_row(cell))
            i = info[(t, geoid)]
            places = "; ".join(dict.fromkeys(i["places"]))[:90]
            detail = (f"{i['n']} installation{'s' if i['n'] > 1 else ''} in gmina {gname[geoid]['name']}, "
                      f"e.g. {places}; URE Mapa OZE 30.09.2026")
            n = i["n"]
            detail_pl = (f"{n} {_plural(n, 'instalacja', 'instalacje', 'instalacji')} w gminie {gname[geoid]['name']}, "
                         f"np. {places}; URE Mapa OZE 30.09.2026")
            pl_name = ("Farmy wiatrowe" if t == "wind" else "Farmy fotowoltaiczne") + f", gmina {gname[geoid]['name']}"
            items.append(_item(t, f"{t.capitalize()} farms, gmina {gname[geoid]['name']}", cell, cx, cy, mw, detail, detail_pl, place,
                               pl_name))
    return items


def hydro_items(ure: dict, place: Placer, index: GminaIndex, centroids: dict, taken: set[int],
                unmatched: list[str]) -> list[dict]:
    gname = {c["geoid"]: c["name"] for c in load_interim("pl_prg")["counties"]}
    items = []
    for h in ure["hydro"]:
        if h["mw"] < HYDRO_MIN:
            continue
        geoid = index.find(h["woj"], h["powiat"], h["gmina"])
        if geoid is None:
            unmatched.append(f"hydro {h['woj']}/{h['powiat']}/{h['gmina']} {h['place']} {h['mw']} MW")
            continue
        cell = place.gmina_cell(geoid, place.proj(*centroids[geoid]))
        if cell < 0 or cell in taken or any(n in taken for n in place.grid.neighbours(cell)):
            continue
        cx, cy = place.grid.center(*place.grid.col_row(cell))
        items.append(_item("hydro", h["place"], cell, cx, cy, h["mw"],
                           f"Hydro installations in {h['place']}, gmina {gname[geoid]}; URE Mapa OZE 30.09.2026",
                           f"Instalacje wodne w {h['place']}, gmina {gname[geoid]}; URE Mapa OZE 30.09.2026", place))
    return items


def build() -> None:
    place = Placer(load_interim("_world"))
    index, centroids = load_gminas()
    unmatched, dropped = [], []
    items = thermal_items(load_interim("jrc_ppdb")["units"], place)
    taken = {it["cell"] for it in items if it["type"] in ("hydro", "pumped_storage")}
    ure = load_interim("pl_ure_oze")
    items += hydro_items(ure, place, index, centroids, taken, unmatched)
    items += mining_items(load_interim("pl_midas")["areas"], place, dropped)
    items += ure_items(ure, place, index, centroids, unmatched, taken)
    items.sort(key=lambda it: (RANK[it["type"]], -(it["value"] or 0), it["name"]))
    not_read = attach_output(items, load_interim("pl_bilans")["minerals"])
    summary = summarize(items, TYPES)
    names = ", ".join(not_read)
    summary["output_rule"] = TEXTS["output_rule"]["en"].format(skipped=names or TEXTS["none"]["en"])
    summary["output_rule_pl"] = TEXTS["output_rule"]["pl"].format(skipped=names or TEXTS["none"]["pl"])
    write_web("resources.json", {"class_rule": TEXTS["class_rule"]["en"], "class_rule_pl": TEXTS["class_rule"]["pl"],
                                 "types": TYPES, "items": items, "summary": summary})
    got = defaultdict(int)
    for it in items:
        if it["type"] in MINING and it["output"] is not None:
            got[it["type"]] += 1
    print("    output matched: " + ", ".join(f"{t} {got[t]}/{sum(1 for i in items if i['type'] == t)}" for t in MINING)
          + (f"; not read: {names}" if names else ""))
    counts = defaultdict(lambda: [0, 0.0])
    for it in items:
        counts[it["type"]][0] += 1
        counts[it["type"]][1] += it["value"]
    print("    " + ", ".join(f"{t} {counts[t][0]} ({counts[t][1]:,.0f})" for t in TYPE_IDS))
    if dropped:
        print(f"    {len(dropped)} mining groups off Polish land left out: {dropped[:6]}")
    if unmatched:
        print(f"    ! {len(unmatched)} URE rows without a gmina: {unmatched[:5]}")


def check(web_dir: Path) -> list[tuple[str, str]]:
    import json
    out = []
    try:
        res = json.loads((Path(web_dir) / "resources.json").read_text())
        world = json.loads((Path(web_dir) / "world.json").read_text())
    except (OSError, ValueError):
        return [("NOTE", "resources.json or world.json missing: nothing to check")]
    ids = [t["id"] for t in res["types"]]
    if not {"lignite", "copper", "salt"} & set(ids):
        return []
    if set(ids) != set(TYPE_IDS):
        out.append(("FAIL", f"types {sorted(set(TYPE_IDS) - set(ids))} missing"))
    per = defaultdict(int)
    bad = 0
    floor = {"wind": WIND_MIN, "solar": SOLAR_MIN, "coal_plant": COAL_PLANT_MIN, "gas_plant": GAS_PLANT_MIN,
             "pumped_storage": PUMPED_MIN, "hydro": HYDRO_MIN}
    for it in res["items"]:
        per[it["type"]] += 1
        c = it["cell"]
        ok = (0 <= c < len(world["owner"]) and world["owner"][c] >= 0 and world["county"][c] >= 0
              and world["states"][world["owner"][c]]["abbr"] == it["state"]
              and world["counties"][world["county"][c]]["powiat"] == it["cbsa"]
              and (it["type"] not in floor or (it["value"] or 0) >= floor[it["type"]]))
        bad += not ok
    out.append(("FAIL", f"{bad} items off Polish land, with a wrong state/powiat or below their threshold") if bad else
               ("PASS", f"{len(res['items'])} items on Polish land, thresholds kept ({', '.join(f'{t} {n}' for t, n in per.items())})"))
    unnamed = [it["name"] for it in res["items"] if re.match(r"^(Wind|Solar) farms\b", it["name"]) and not it.get("name_pl")]
    if unnamed:
        out.append(("FAIL", f"{len(unnamed)} generated item names without name_pl, e.g. {unnamed[:2]}"))
    empty = [t for t in TYPE_IDS if not per[t]]
    if empty:
        out.append(("WARN", f"no items for {empty}"))
    return out
