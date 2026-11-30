from __future__ import annotations

import csv
import json
import math
import re
import statistics
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import quote

from ..core.geo import MapProjection, Shape, ShapeIndex
from ..core.paths import INTERIM, RAW, WEB_DATA
from ..core.store import atomic_write_text, load_interim, load_interim_payload
from ..sources import pl_mf_jst
from .infrastructure import Locator
from .resources import HYDRO_MIN, JRC_CLASS, SOLAR_MIN, WIND_MIN, COAL_PLANT_MIN, GAS_PLANT_MIN, PUMPED_MIN, \
    GminaIndex, cluster_sites, load_gminas, over_threshold

REQUIRES = ["pl_prg", "pl_towns", "pl_mf_jst", "pl_mf_klasyfikacja", "infrastructure.json", "resources.json", "wonders.json", "military.json", "world.json", "ourairports",
            "gisco_ports", "jrc_ppdb", "pl_ure_oze", "idub", "nid", "unesco"]
PRODUCES = ["places.json", "places_wiki.json"]

OVERRIDES = Path(__file__).with_name("places_overrides.tsv")
OVERRIDES_HEADER = ["place_id", "qid", "reason", "checked", "date"]
QUEUE = INTERIM / "_places_queue.json"
TITLES = INTERIM / "_wiki_titles.json"
SNAP_KM = 2.0
MAX_CANDIDATES = 5
MIN_QUOTE_CHARS = 60
JRC_YEAR = 2019
URE_DATE = "2026-09-30"

MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
MONTHS_PL = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października",
             "listopada", "grudnia"]


def date_en(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{int(d)} {MONTHS_EN[int(m) - 1]} {y}"


def date_pl(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{int(d)} {MONTHS_PL[int(m) - 1]} {y}"


INCOME_YEAR = 2025
INCOME_MINING_MIN = 0.02
INCOME_TAX_CAP = 0.25
PARAGRAPHS = {"0310": ("Revenue from property tax", "Wpływy z podatku od nieruchomości"),
              "0460": ("Revenue from the extraction fee", "Wpływy z opłaty eksploatacyjnej")}


GROUPS = [("transport", "Transport", "Transport"), ("energy", "Energy", "Energetyka"), ("mining", "Mining", "Górnictwo"),
          ("nature", "Nature", "Przyroda"), ("science", "Science", "Nauka"), ("heritage", "Heritage", "Dziedzictwo"),
          ("sport", "Sport", "Sport"), ("military", "Military", "Wojsko")]
CATEGORIES = [
    ("airport", "transport", "Airport", "Lotnisko", True, "hubs"),
    ("port", "transport", "Seaport", "Port morski", True, "hubs"),
    ("coal_plant", "energy", "Coal-fired power plant", "Elektrownia węglowa", True, "resources"),
    ("gas_plant", "energy", "Gas-fired power plant", "Elektrownia gazowa", True, "resources"),
    ("hydro", "energy", "Hydroelectric plant", "Elektrownia wodna", True, "resources"),
    ("pumped_storage", "energy", "Pumped-storage plant", "Elektrownia szczytowo-pompowa", True, "resources"),
    ("wind", "energy", "Wind, gmina total", "Energetyka wiatrowa, suma gminy", False, "resources"),
    ("solar", "energy", "Solar, gmina total", "Fotowoltaika, suma gminy", False, "resources"),
    ("coal", "mining", "Hard-coal deposit", "Złoże węgla kamiennego", True, "resources"),
    ("lignite", "mining", "Lignite deposit", "Złoże węgla brunatnego", True, "resources"),
    ("copper", "mining", "Copper-ore deposit", "Złoże rud miedzi", True, "resources"),
    ("salt", "mining", "Salt deposit", "Złoże soli", True, "resources"),
    ("oil", "mining", "Crude-oil deposit", "Złoże ropy naftowej", False, "resources"),
    ("gas", "mining", "Natural-gas deposit", "Złoże gazu ziemnego", False, "resources"),
    ("national_park", "nature", "National park", "Park narodowy", True, "wonders"),
    ("research_university", "science", "Research university", "Uczelnia badawcza", True, "wonders"),
    ("unesco", "heritage", "UNESCO World Heritage property", "Obiekt Światowego Dziedzictwa UNESCO", True, "wonders"),
    ("memorial", "heritage", "Memorial site", "Miejsce pamięci", True, "wonders"),
    ("technical_monument", "heritage", "Technical monument", "Zabytek techniki", True, "wonders"),
    ("monument_1994", "heritage", "Historical Monument of 1994", "Pomnik Historii z listy 1994", True, "wonders"),
    ("landmark", "heritage", "Landmark building", "Charakterystyczny budynek", True, None),
    ("venue", "sport", "Sports venue", "Obiekt sportowy", True, None),
    ("military_airfield", "military", "Military airfield", "Lotnisko wojskowe", True, "forts"),
    ("garrison", "military", "Garrison", "Garnizon", False, "forts"),
    ("wot_unit", "military", "Territorial Defence unit", "Jednostka Obrony Terytorialnej", False, "forts"),
    ("landing_site", "military", "Landing site", "Lądowisko", False, "forts"),
    ("range", "military", "Training ground", "Poligon", False, "forts"),
]
CATEGORY = {c[0]: c for c in CATEGORIES}
MINERALS = {"coal": ("hard coal", "węgla kamiennego"), "lignite": ("lignite", "węgla brunatnego"),
            "copper": ("copper ore", "rud miedzi"), "salt": ("salt", "soli"), "oil": ("crude oil", "ropy naftowej"),
            "gas": ("natural gas", "gazu ziemnego")}
PLANTS = {"coal_plant": ("coal-fired power plant", "elektrownia węglowa"), "gas_plant": ("gas-fired power plant", "elektrownia gazowa"),
          "hydro": ("hydroelectric plant", "elektrownia wodna"), "pumped_storage": ("pumped-storage power plant", "elektrownia szczytowo-pompowa")}
PLANT_MIN = {"coal_plant": COAL_PLANT_MIN, "gas_plant": GAS_PLANT_MIN, "pumped_storage": PUMPED_MIN, "hydro": HYDRO_MIN}
JRC_SPEC = {"coal": "coal_plant", "gas": "gas_plant", "pumped": "pumped_storage", "hydro": "hydro"}
URE_MIN = {"wind": WIND_MIN, "solar": SOLAR_MIN}

MIL_CATEGORY = {"garrison": "garrison", "airfield": "military_airfield", "landing_site": "landing_site", "wot_unit": "wot_unit",
                "range": "range"}
MIL_PREFIX = {"garrison": "garrison-", "airfield": "airfield-", "landing_site": "landing-site-", "wot_unit": "wot-", "range": "range-"}

CLASS_KEYS = {"airport": ["airport"], "port": ["port"], "coal_plant": ["power_plant"], "gas_plant": ["power_plant"],
              "hydro": ["power_plant"], "pumped_storage": ["power_plant"], "coal": ["mine"], "lignite": ["mine"],
              "copper": ["mine"], "salt": ["mine"], "national_park": ["national_park"],
              "research_university": ["university"], "unesco": ["monument"], "memorial": ["monument"],
              "technical_monument": ["monument"], "monument_1994": ["monument"], "military_airfield": ["airfield"]}
RADIUS_KM = {"airport": 3.0, "port": 3.0, "coal_plant": 5.0, "gas_plant": 5.0, "hydro": 5.0, "pumped_storage": 5.0, "coal": 5.0,
             "lignite": 5.0, "copper": 5.0, "salt": 5.0, "national_park": 10.0, "research_university": 15.0, "unesco": 3.0,
             "memorial": 3.0, "technical_monument": 3.0, "monument_1994": 3.0, "military_airfield": None}
GENERIC_WORDS = {"elektrownia", "elektrocieplownia", "elektrocieplowni", "kopalnia", "port", "lotnisko", "park", "narodowy", "national",
                 "power", "station", "plant", "mine", "airport", "airfield", "uniwersytet", "university", "zespol", "wojskowe",
                 "wojskowy", "lotniczy", "base", "air", "baza", "lotnicza", "zaklad", "cieplowni", "elektrowni", "gornicza"}

TEXTS = {
    "match": ("Links come from Wikidata and are written only when certain. First by identifier (ICAO code P239 for airports, "
              "World Heritage number P757 for UNESCO properties and the memorial site, the face object for serial properties). "
              "Then by class, distance and name: the candidates of the right class within the radius (power plants and mines 5 km, "
              "monuments and ports 3 km, parks 10 km, universities 15 km), compared by name after removing diacritics, words "
              "shorter than 3 letters and generic words (power plant, mine, port, …); the link is certain only when exactly one "
              "candidate has the name. Everything else is checked by hand against the label, class, distance and article and "
              "recorded in a list kept in the repository, which wins over the rules: each decision was proposed by a language model and "
              "checked by a second model against the label, class, distance and article; a doubtful one has no link. A military airfield "
              "is matched by its name alone (the town its source names), never by Wikidata coordinates, which are not read or stored. Oil and gas "
              "areas, wind and solar sums of a gmina, garrisons, Territorial Defence units, landing sites and training grounds "
              "are not matched. Numbers from Wikidata are never used.",
              "Linki pochodzą z Wikidata i są zapisane tylko przy pewnym dopasowaniu. Najpierw po identyfikatorze (kod ICAO P239 "
              "dla lotnisk, numer Światowego Dziedzictwa P757 dla obiektów UNESCO i miejsca pamięci, dla obiektów seryjnych "
              "obiekt główny). Potem po klasie, odległości i nazwie: kandydaci właściwej klasy w promieniu (elektrownie i kopalnie "
              "5 km, zabytki i porty 3 km, parki 10 km, uczelnie 15 km), porównani po nazwie bez znaków diakrytycznych, słów "
              "krótszych niż 3 litery i słów rodzajowych (elektrownia, kopalnia, port, …); link jest pewny tylko wtedy, gdy "
              "dokładnie jeden kandydat ma tę nazwę. Resztę sprawdza się ręcznie według etykiety, klasy, odległości i artykułu "
              "i zapisuje na liście w repozytorium, która ma pierwszeństwo przed regułami: każdą decyzję zaproponował model językowy, a "
              "drugi model sprawdził ją według etykiety, klasy, odległości i artykułu; wątpliwy przypadek nie ma linku. Lotnisko "
              "wojskowe jest dopasowywane wyłącznie po nazwie (miejscowość z jego źródła), nigdy po współrzędnych Wikidata, "
              "których nie czytamy ani nie zapisujemy. Obszarów ropy i gazu, sum gminnych farm wiatrowych i słonecznych, garnizonów, jednostek Obrony "
              "Terytorialnej, lądowisk i poligonów nie dopasowujemy. Liczb z Wikidata nie używamy."),
    "gmina": ("The gmina is the PRG polygon (simplified to about 100 m) that contains the object's point, not the hex the object is drawn "
              "in; the powiat and the voivodeship are those of the gmina. A point outside every polygon (a port point on the water) "
              "takes the nearest gmina within 2 km and the distance is recorded; further away there is no gmina. The point is "
              "the publisher's coordinate (airports, ports, power plants, universities, monuments), the town named in the source "
              "(military, never the barracks), the centre of the area (mining areas, parks, training grounds) or the centre of the "
              "gmina (wind, solar and hydro localities summed per gmina).",
              "Gmina to poligon PRG (uproszczony do ok. 100 m), który zawiera punkt obiektu, a nie heks, w którym obiekt jest "
              "narysowany; powiat i województwo są tej gminy. Punkt poza wszystkimi poligonami (punkt portu na wodzie) dostaje "
              "najbliższą gminę w promieniu 2 km, a odległość jest zapisana; dalej gminy nie ma. Punkt to współrzędna "
              "wydawcy (lotniska, porty, elektrownie, uczelnie, zabytki), miejscowość z źródła (wojsko, nigdy koszary), środek "
              "obszaru (obszary górnicze, parki, poligony) albo środek gminy (wiatr, słońce i miejscowości z elektrowniami wodnymi, "
              "zsumowane według gmin)."),
    "text": ("Every sentence is a template filled from our own fields (rank, passengers, tonnes, MW, visitors, inscription year, "
             "output, area) with the year and the source of each number. Nothing in it comes from Wikipedia, Wikidata or a model. "
             "Names are not declined.",
             "Każde zdanie to szablon wypełniony naszymi polami (miejsce, pasażerowie, tony, MW, odwiedzający, rok wpisu, "
             "wydobycie, powierzchnia) z rokiem i źródłem każdej liczby. Nic w nim nie pochodzi z Wikipedii, Wikidata ani modelu. "
             "Nazw nie odmieniamy."),
    "military": ("A military object stands at the town named in its source, not at the barracks, the runway or the helipad; no troop "
                 "numbers are given. Only military airfields are matched to Wikidata, by name alone: Wikidata coordinates of "
                 "military objects are never read or stored. A training ground whose name was assigned by position has no link.",
                 "Obiekt wojskowy stoi w miejscowości wskazanej w źródle, nie przy koszarach, pasie startowym ani lądowisku; "
                 "liczebności wojsk nie podajemy. Tylko lotniska wojskowe są dopasowywane do Wikidata, wyłącznie po nazwie: "
                 "współrzędnych obiektów wojskowych z Wikidata nigdy nie czytamy ani nie zapisujemy. Poligon z nazwą nadaną "
                 "według położenia nie ma linku."),
    "power": (f"The capacity of a coal, gas, hydro or pumped-storage plant is that of JRC-PPDB-OPEN, state of {JRC_YEAR}, so it can "
              "be out of date (plants opened, closed or modernised since); the figure always carries its year. Hydro localities "
              f"and wind and solar sums come from URE Mapa OZE, state of {date_en(URE_DATE)}.",
              f"Moc elektrowni węglowej, gazowej, wodnej i szczytowo-pompowej pochodzi z JRC-PPDB-OPEN, stan na {JRC_YEAR} r., "
              "więc może być nieaktualna (od tego czasu elektrownie otwarto, zamknięto lub zmodernizowano); liczba zawsze ma swój "
              f"rok. Miejscowości z elektrowniami wodnymi oraz sumy wiatru i słońca pochodzą z URE, Mapa OZE, stan na {date_pl(URE_DATE)} r."),
    "unmatched": ("A place with candidates but no certain one is queued for a hand check and stays without a link until a hand "
                  "decision on the list settles it. A place with no candidate has no link; while no Wikidata data was read, "
                  "no place was tried.",
                  "Obiekt z kandydatami, ale bez pewnego, trafia do kolejki do ręcznego sprawdzenia i zostaje bez linku, dopóki nie "
                  "rozstrzygnie go ręczna decyzja z listy. Obiekt bez kandydata nie ma linku; dopóki nie wczytano danych Wikidata, "
                  "żadnego obiektu nie próbowano dopasować."),
}
WIKI_TEXTS = {
    "share_alike": ("The quotations in this file are first sentences of Wikipedia articles, licensed CC BY-SA 4.0. Whoever reuses them must "
                    "credit the article (the link with the revision), say if they changed the text and share it under the same licence; "
                    "the rest of the data stays under the terms of its publishers (see NOTICE.md).",
                    "Cytaty w tym pliku to pierwsze zdania artykułów Wikipedii na licencji CC BY-SA 4.0. Kto je wykorzystuje, "
                    "musi wskazać artykuł (link z wersją), napisać o zmianach w tekście i udostępnić go na tej samej licencji; "
                    "pozostałe dane zostają na warunkach swoich wydawców (zob. NOTICE.md)."),
    "rule": ("A quotation is the first sentence of the lead of the Wikipedia article of a place whose Wikidata link is certain, in the "
             "language of the article, with the revision it was read from. A text shorter than 30 characters (a stub) or from a "
             "list is not quoted, and neither is a language the article does not exist in; the card never fills a gap with the other language.",
             "Cytat to pierwsze zdanie wstępu artykułu Wikipedii obiektu z pewnym linkiem Wikidata, w języku artykułu, z wersją, z "
             "której go odczytano. Tekstu krótszego niż 30 znaków (zalążek) ani z listy nie cytujemy, tak samo języka, w którym artykułu "
             "nie ma; karta nigdy nie uzupełnia braku drugim językiem."),
}


NBSP = "\u00a0"


def group_en(n: int) -> str:
    return f"{n:,}"


def group_pl(n: int) -> str:
    return f"{n:,}".replace(",", NBSP)


def dec_en(v: float, d: int = 1) -> str:
    return f"{v:,.{d}f}"


def dec_pl(v: float, d: int = 1) -> str:
    return f"{v:,.{d}f}".replace(",", NBSP).replace(".", ",")


def mw_en(v: float) -> str:
    return group_en(int(v)) if float(v).is_integer() else dec_en(v)


def mw_pl(v: float) -> str:
    return group_pl(int(v)) if float(v).is_integer() else dec_pl(v)


def big_en(v: float, unit: str = "") -> str:
    s = f"{dec_en(v / 1e6)} million" if v >= 1e6 else group_en(round(v))
    return f"{s} {unit}".strip()


def big_pl(v: float, unit: str = "") -> str:
    s = f"{dec_pl(v / 1e6)} mln" if v >= 1e6 else group_pl(round(v))
    return f"{s} {unit}".strip()


def ordinal(n: int) -> str:
    if n % 100 in (11, 12, 13):
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def plural_pl(n: int, one: str, few: str, many: str) -> str:
    if n == 1:
        return one
    return few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many


def fig(key: str, label: str, label_pl: str, value, unit, year, source: str, estimated: bool = False) -> dict:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return {"key": key, "label": label, "label_pl": label_pl, "value": value, "unit": unit, "year": year, "source": source,
            "estimated": estimated}


def power_figure(f: dict) -> dict:
    if f["power"] == "jrc":
        return fig("capacity_mw", "Capacity", "Moc", f["mw"], "MW", JRC_YEAR, "jrc_ppdb")
    return fig("capacity_mw", "Capacity", "Moc", f["mw"], "MW", int(URE_DATE[:4]), "pl_ure_oze")


def where_en(f: dict) -> str:
    if f["place_kind"] == "gmina":
        return f"the centre of gmina {f['place']}"
    if f["place_approx"]:
        return f"the town of {f['place']}, which the site belongs to"
    return f"the town of {f['place']}"


def where_pl(f: dict) -> str:
    if f["place_kind"] == "gmina":
        return f"środek gminy {f['place']}"
    if f["place_approx"]:
        return f"miejscowość {f['place']}, do której należy obiekt"
    return f"miejscowość {f['place']}"


def describe(p: dict) -> tuple[str, str, list[dict]]:
    c, f, name = p["category"], p["facts"], p["name"]
    if c == "airport":
        pax, y = f["passengers"], f["year"]
        en = f"{name} ranks {ordinal(f['rank'])} among Poland's {f['n']} civil airports by passengers, with {big_en(pax)} passengers in {y} (GUS)."
        pl = (f"{name}: {f['rank']}. miejsce wśród {f['n']} lotnisk cywilnych w Polsce pod względem liczby pasażerów "
              f"({big_pl(pax)} w {y} r., GUS).")
        figs = [fig("passengers", "Passengers", "Pasażerowie", pax, None, y, "pl_gus_transport")]
        if f["cargo_t"] is not None:
            en += f" Cargo: {group_en(f['cargo_t'])} t."
            pl += f" Ładunki: {group_pl(f['cargo_t'])} t."
            figs.append(fig("cargo_t", "Cargo", "Ładunki", f["cargo_t"], "t", y, "pl_gus_transport"))
        return en, pl, figs
    if c == "port":
        t, y = f["tons"], f["year"]
        en = (f"{name} ranks {ordinal(f['rank'])} among Poland's {f['n']} seaports handling at least 100 thousand tonnes, "
              f"with {big_en(t)} tonnes in {y} (GUS).")
        pl = (f"{name}: {f['rank']}. miejsce wśród {f['n']} portów morskich o przeładunku co najmniej 100 tys. ton, "
              f"{big_pl(t)} ton w {y} r. (GUS).")
        return en, pl, [fig("tons", "Cargo handled", "Przeładunek", t, "t", y, "pl_gus_transport")]
    if c in PLANTS:
        kind_en, kind_pl = PLANTS[c]
        pf = power_figure(f)
        if f["power"] == "jrc":
            u, yrs = f["units"], f["years"]
            lbl = f"JRC-PPDB-OPEN, state of {pf['year']}"
            lbl_pl = f"JRC-PPDB-OPEN, stan na {pf['year']} r."
            en = f"{name} is a {kind_en} of {mw_en(pf['value'])} MW ({lbl}), {u} {'unit' if u == 1 else 'units'}"
            pl = (f"{name}: {kind_pl} o mocy {mw_pl(pf['value'])} MW ({lbl_pl}), "
                  f"{u} {plural_pl(u, 'agregat', 'agregaty', 'agregatów')}")
            if yrs:
                a, b = yrs
                en += " commissioned " + (f"in {a}" if a == b else f"{a}-{b}")
                pl += ", " + (f"{'oddany' if u == 1 else 'oddane'} w {a} r." if a == b else f"oddane w latach {a}-{b}")
            en += "."
            pl += "" if pl.endswith(".") else "."
            figs = [pf, fig("units", "Generating units", "Agregaty", u, None, pf["year"], "jrc_ppdb")]
            return en, pl, figs
        en = (f"{name}: hydro installations in gmina {f['gmina']} totalling {mw_en(pf['value'])} MW "
              f"(URE Mapa OZE, as of {date_en(URE_DATE)}).")
        pl = (f"{name}: instalacje wodne w gminie {f['gmina']} o łącznej mocy {mw_pl(pf['value'])} MW "
              f"(URE, Mapa OZE, stan na {date_pl(URE_DATE)} r.).")
        return en, pl, [pf]
    if c in ("wind", "solar"):
        pf, n = power_figure(f), f["installations"]
        what_en, what_pl = ("Wind farms", "Farmy wiatrowe") if c == "wind" else ("Solar farms", "Farmy fotowoltaiczne")
        en = (f"{what_en} in gmina {f['gmina']}: {mw_en(pf['value'])} MW in {n} {'installation' if n == 1 else 'installations'}, "
              f"a total for the gmina (URE Mapa OZE, as of {date_en(URE_DATE)}). The point on the map is the centre of the gmina.")
        pl = (f"{what_pl} w gminie {f['gmina']}: {mw_pl(pf['value'])} MW w {n} {'instalacji' if n == 1 else 'instalacjach'}, "
              f"suma dla gminy (URE, Mapa OZE, stan na {date_pl(URE_DATE)} r.). Punkt na mapie to środek gminy.")
        return en, pl, [pf, fig("installations", "Installations", "Instalacje", n, None, pf["year"], "pl_ure_oze")]
    if c in MINERALS:
        m_en, m_pl = MINERALS[c]
        en = f"{m_en.capitalize()} deposit; active mining areas of {dec_en(f['area'])} km² in total (PIG-PIB, MIDAS)."
        pl = f"Złoże {m_pl}; aktywne obszary górnicze o łącznej powierzchni {dec_pl(f['area'])} km² (PIG-PIB, MIDAS)."
        figs = [fig("area_km2", "Mining area", "Obszar górniczy", f["area"], "km²", None, "pl_midas")]
        if f["output"] == 0:
            en += f" Output in {f['output_year']}: below the rounding of the Bilans, printed as 0 (PIG-PIB, Bilans zasobów)."
            pl += f" Wydobycie w {f['output_year']} r.: poniżej progu zaokrąglenia w Bilansie, wykazane jako 0 (PIG-PIB, Bilans zasobów)."
        elif f["output"] is not None:
            val, unit = (f["output"], "t") if f["output_unit"] == "t" else (f["output"] * 1000, "m³")
            en += f" Output in {f['output_year']}: {big_en(val, unit)} (PIG-PIB, Bilans zasobów)."
            pl += f" Wydobycie w {f['output_year']} r.: {big_pl(val, unit)} (PIG-PIB, Bilans zasobów)."
            figs.append(fig("output", "Output", "Wydobycie", val, unit, f["output_year"], "pl_bilans"))
        return en, pl, figs
    if c == "national_park":
        v, y, est = f["visits"], f["year"], f["estimated"]
        en = (f"Ranks {ordinal(f['rank'])} among the {f['n']} most visited national parks, with "
              f"{'an estimated ' if est else ''}{big_en(v)} visitors in {y} (GUS). Area: {dec_en(f['area'])} km².")
        pl = (f"{f['rank']}. miejsce wśród {f['n']} najczęściej odwiedzanych parków narodowych: "
              f"{'szacunkowo ' if est else ''}{big_pl(v)} odwiedzających w {y} r. (GUS). Powierzchnia: {dec_pl(f['area'])} km².")
        return en, pl, [fig("visits", "Visitors", "Odwiedzający", v, None, y, "pl_parki", est),
                        fig("area_km2", "Area", "Powierzchnia", f["area"], "km²", None, "pl_parki")]
    if c == "research_university":
        v, y = f["funds"], f["year"]
        en = (f"{name} is one of the {f['n']} research universities of the second IDUB round and ranks {ordinal(f['rank'])} by "
              f"Horizon Europe funds: EUR {dec_en(v / 1e6)} million of net EU contribution (CORDIS).")
        pl = (f"{name}: {f['rank']}. miejsce wśród {f['n']} uczelni badawczych drugiej edycji IDUB pod względem środków z "
              f"programu Horyzont Europa: {dec_pl(v / 1e6)} mln EUR wkładu netto UE (CORDIS).")
        return en, pl, [fig("project_funds", "Horizon Europe funds", "Horyzont Europa", v, "EUR", y, "cordis")]
    if c in ("unesco", "memorial"):
        i = f["inscribed"]
        if c == "memorial":
            return (f"Memorial site inscribed on the UNESCO World Heritage List in {i}. It is not ranked and has no visitor count here.",
                    f"Miejsce pamięci wpisane na Listę Światowego Dziedzictwa UNESCO w {i} r. Nie jest rankingowane i nie "
                    f"ma tu liczby odwiedzających.", [])
        en = f"UNESCO World Heritage property, inscribed in {i}."
        pl = f"Obiekt Światowego Dziedzictwa UNESCO, wpisany na listę w {i} r."
        figs = []
        if f["visits"] is not None:
            en += f" Visitors in {f['visits_year']} ({f['face_object']}): {big_en(f['visits'])} (POT)."
            pl += f" Frekwencja w {f['visits_year']} r. ({f['face_object']}): {big_pl(f['visits'])} osób (POT)."
            figs.append(fig("visits", "Visitors", "Odwiedzający", f["visits"], None, f["visits_year"], "pot_frekwencja"))
        return en, pl, figs
    if c in ("technical_monument", "monument_1994"):
        d = f["entered"]
        if c == "technical_monument":
            en = f"Historical Monument (Pomnik Historii) of the technical monument class, entered on {date_en(d)} (NID)."
            pl = f"Pomnik Historii z klasy zabytków techniki, wpisany {date_pl(d)} r. (NID)."
        else:
            en = f"One of the Historical Monuments (Pomniki Historii) of the first list, entered on {date_en(d)} (NID)."
            pl = f"Jeden z Pomników Historii z pierwszej listy, wpisany {date_pl(d)} r. (NID)."
        if f["ehl_year"]:
            en += f" It also holds the European Heritage Label, awarded in {f['ehl_year']}."
            pl += f" Ma też Znak Dziedzictwa Europejskiego, przyznany w {f['ehl_year']} r."
        return en, pl, []
    return describe_military(p)


def describe_military(p: dict) -> tuple[str, str, list[dict]]:
    c, f, name = p["category"], p["facts"], p["name"]
    if c == "range":
        en = f"Training ground of {dec_en(f['area'])} km² from the BDOO layer of the topographic objects database."
        pl = f"Poligon o powierzchni {dec_pl(f['area'])} km² z warstwy BDOO bazy obiektów topograficznych."
        if f["name_assigned"]:
            en += " Its name is assigned by position and needs confirming."
            pl += " Nazwa jest nadana według położenia i wymaga potwierdzenia."
        return en, pl, [fig("area_km2", "Area", "Powierzchnia", f["area"], "km²", None, "pl_bdoo_kupw")]
    w_en, w_pl = where_en(f), where_pl(f)
    if c == "garrison":
        return (f"Military garrison {name} from the Minister of National Defence's list (Dz.U. 2025 item 934). The point is {w_en}, "
                f"not the barracks.",
                f"Garnizon {name} z wykazu Ministra Obrony Narodowej (Dz.U. 2025 poz. 934). Punkt na mapie to {w_pl}, nie koszary.", [])
    if c == "military_airfield":
        return (f"Military airfield {name} from the Ministry of National Defence register of airfields and landing sites. The point is "
                f"{w_en}, not the runway.",
                f"Lotnisko wojskowe {name} z rejestru lotnisk i lądowisk Ministerstwa Obrony Narodowej. Punkt na mapie to {w_pl}, "
                f"nie pas startowy.", [])
    if c == "landing_site":
        return (f"Landing site {name} from the Ministry of National Defence register of airfields and landing sites. The point is "
                f"{w_en}, not the site itself.",
                f"Lądowisko {name} z rejestru lotnisk i lądowisk Ministerstwa Obrony Narodowej. Punkt na mapie to {w_pl}, "
                f"nie samo lądowisko.", [])
    return (f"Territorial Defence unit {name} from the Ministry of National Defence list. The point is {w_en}, not the barracks.",
            f"Jednostka Wojsk Obrony Terytorialnej: {name}, z listy Ministerstwa Obrony Narodowej. Punkt na mapie to {w_pl}, "
            f"nie koszary.", [])


class Gminas:
    def __init__(self, counties: list[dict], states: list[dict] | None = None):
        self.counties = counties
        self.by_geoid = {c["geoid"]: c for c in counties}
        self.shapes = [Shape([[tuple(p) for p in r] for r in c["rings"]]) for c in counties]
        self.index = ShapeIndex(self.shapes, cell_km=0.5)
        self.abbr = {s["fips"]: s["abbr"] for s in (states or [])}

    def locate(self, lon: float, lat: float) -> tuple[dict | None, float | None]:
        k = self.index.locate(lon, lat)
        if k >= 0:
            return self.counties[k], None
        best, best_d = None, SNAP_KM
        pad = SNAP_KM / 111.0 * 1.5
        for c, s in zip(self.counties, self.shapes):
            x0, y0, x1, y1 = s.bbox
            if not (x0 - pad <= lon <= x1 + pad and y0 - pad <= lat <= y1 + pad):
                continue
            for ring in s.rings:
                d = ring_distance_km(ring, lon, lat)
                if d < best_d:
                    best, best_d = c, d
        return (best, round(best_d, 3)) if best else (None, None)


def _words(s: str | None) -> list[str]:
    s = unicodedata.normalize("NFKD", (s or "").casefold().replace("ł", "l"))
    return re.findall(r"[a-z0-9]+", "".join(c for c in s if not unicodedata.combining(c)))


BIG_TOWN = 15000


def big_town_index(towns: list[dict] | None) -> dict[tuple, list[dict]]:
    by = defaultdict(list)
    for t in towns or []:
        by[tuple(_words(t["name"]))].append(t)
    return {k: v for k, v in by.items() if any((t.get("population") or 0) >= BIG_TOWN for t in v)}


def town_in_club_name(index: dict, label: str | None) -> list[dict]:
    w = _words(strip_qualifier(label or ""))
    return next((index[tuple(w[-n:])] for n in (2, 1) if len(w) >= n and tuple(w[-n:]) in index), [])


def ring_distance_km(ring, lon: float, lat: float) -> float:
    kx, ky = 111.32 * math.cos(math.radians(lat)), 111.2
    best = math.inf
    px, py = lon * kx, lat * ky
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        ax, ay, bx, by = x0 * kx, y0 * ky, x1 * kx, y1 * ky
        dx, dy = bx - ax, by - ay
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(px - ax - t * dx, py - ay - t * dy))
    return best


def read_gmina_income(path=None) -> dict[str, dict]:
    path = path or RAW / "pl_mf_jst" / pl_mf_jst.INCOME[0]
    units = pl_mf_jst.Units()

    def row(r):
        kind = pl_mf_jst.classify(r["GT"], r["PT"], r["GK"])
        if kind not in ("gmina", "city"):
            return
        a = units.acc[pl_mf_jst._unit(r)][r["WERSJA"]]
        par = r["PAR"] + r["PAR4"]
        a.setdefault("income", 0)
        pl_mf_jst._add(a, "income", r["R4"])
        if par == "0310":
            pl_mf_jst._add(a, "property_tax", r["R4"])
        elif par == "0460":
            pl_mf_jst._add(a, "mining_fee", r["R4"])

    pl_mf_jst._scan(path, pl_mf_jst.INCOME[1], ["WK", "PK", "GK", "GT", "PT", "WERSJA", "PAR", "PAR4", "R4"], row)
    out = {}
    for (wk, pk, gk, gt, pt), a in units.latest().items():
        out[wk + pk + (gk if gk != "00" else "01")] = {k: a.get(k) for k in ("income", "property_tax", "mining_fee")}
    return out


def income_shares(unit: dict) -> tuple[float | None, float | None]:
    inc = unit.get("income")
    if not inc or inc <= 0:
        return None, None
    return tuple(None if unit.get(k) is None or unit[k] < 0 else unit[k] / inc for k in ("property_tax", "mining_fee"))


def income_block(units: dict[str, dict], counties: list[dict], with_place: set[str]) -> tuple[dict, dict]:
    by6 = {c["geoid"][:6]: c for c in counties}
    shares = {k: income_shares(u) for k, u in units.items() if k in by6}
    med_tax = statistics.median(t for t, _ in shares.values() if t is not None)
    fees = [f for _, f in shares.values() if f is not None]
    med_fee = statistics.median(fees) if fees else None
    receiving = [f for _, f in shares.values() if f is not None and f > 0]
    med_recv = statistics.median(receiving) if receiving else None
    th_tax = min(2 * med_tax, INCOME_TAX_CAP)
    gminas = {}
    for g in sorted(with_place):
        c = by6.get(g[:6])
        u = units.get(g[:6])
        if c is None or u is None or not u.get("income"):
            continue
        t, f = shares[g[:6]]
        zl = lambda v: None if v is None else round(v / 100)
        gminas[c["geoid"]] = {
            "name": c["name"], "powiat": c["powiat"], "revenue": zl(u["income"]), "property_tax": zl(u["property_tax"]),
            "mining_fee": zl(u["mining_fee"]), "property_tax_share": None if t is None else round(t, 4),
            "mining_fee_share": None if f is None else round(f, 4),
            "show_property_tax": t is not None and t >= th_tax, "show_mining_fee": f is not None and f >= INCOME_MINING_MIN}
    info = {"year": INCOME_YEAR, "sources": ["pl_mf_jst", "pl_mf_klasyfikacja"], "count": len(shares),
            "median_property_tax_share": round(med_tax, 4), "median_mining_fee_share": None if med_fee is None else round(med_fee, 4),
            "mining_fee_with_figure": len(fees), "mining_fee_gminas": len(receiving),
            "median_mining_fee_share_receiving": None if med_recv is None else round(med_recv, 4),
            "thresholds": {"property_tax_share": round(th_tax, 4), "mining_fee_share": INCOME_MINING_MIN},
            "paragraphs": {k: {"name": en, "name_pl": pl} for k, (en, pl) in PARAGRAPHS.items()}}
    return gminas, info


def income_rules(info: dict) -> tuple[str, str]:
    med = f"{info['median_property_tax_share'] * 100:.1f}"
    th = f"{info['thresholds']['property_tax_share'] * 100:.1f}"
    n = info["count"]
    rec = f"{(info['median_mining_fee_share_receiving'] or 0) * 100:.2f}"
    med_fee = f"{(info['median_mining_fee_share'] or 0) * 100:.2f}"
    en = (f"Revenue is the sum of column R4 (executed income) of the Ministry of Finance report Rb-27S for {INCOME_YEAR}, over all rows "
          f"of the unit's latest report version; a city with powiat rights reports once for gmina and powiat together. The two shares are "
          f"paragraph 0310 ({PARAGRAPHS['0310'][0].lower()}, in the classification \u201e{PARAGRAPHS['0310'][1]}\u201d) and paragraph 0460 "
          f"({PARAGRAPHS['0460'][0].lower()}, \u201e{PARAGRAPHS['0460'][1]}\u201d) divided by that revenue. The "
          f"median property-tax share over all {n} gminas and cities with powiat rights is {med}%. The property-tax "
          f"share is shown from {th}% (twice the median, at most 25%) and the extraction-fee share from 2%; below that the card says "
          f"nothing. A unit with no row for a paragraph, or with a negative amount, has no share and is left out of that paragraph's median. "
          f"For comparison the card shows the median over all {n} for the property tax, and for the extraction fee the median over "
          f"the {info['mining_fee_gminas']} gminas that receive it ({rec}%); the other {n - info['mining_fee_gminas']} have no row, a zero or a "
          f"negative amount for the paragraph. The median over all {info['mining_fee_with_figure']} gminas with a figure is {med_fee}%. "
          f"The Ministry does not publish who pays the tax or the fee. The card only puts two facts side by side, the share and "
          f"the objects in the gmina, and does not say that one causes the other. Where a paragraph is negative for the year (refunds "
          f"above receipts), its amount is shown as published, its share is left empty and never shown.")
    pl = (f"Dochody to suma kolumny R4 (dochody wykonane) sprawozdania Rb-27S Ministerstwa Finansów za {INCOME_YEAR} r. po wszystkich "
          f"wierszach najnowszej wersji sprawozdania jednostki; miasto na prawach powiatu składa jedno sprawozdanie za gminę i powiat. "
          f"Dwa udziały to paragraf 0310 ({PARAGRAPHS['0310'][1]}) i paragraf 0460 ({PARAGRAPHS['0460'][1]}) podzielone przez te "
          f"dochody. Mediana udziału podatku od nieruchomości we wszystkich {n} gminach i miastach na prawach powiatu to "
          f"{med.replace('.', ',')}%. Udział podatku od nieruchomości pokazujemy od {th.replace('.', ',')}% (dwukrotność mediany, "
          f"najwyżej 25%), a udział opłaty eksploatacyjnej od 2%; poniżej karta nic o tym nie mówi. Dla porównania karta pokazuje medianę po wszystkich {n} gminach dla podatku od "
          f"nieruchomości, a dla opłaty eksploatacyjnej medianę po {info['mining_fee_gminas']} gminach, które ją otrzymują "
          f"({rec.replace('.', ',')}%); pozostałe {n - info['mining_fee_gminas']} nie mają wiersza dla paragrafu albo mają zero lub kwotę "
          f"ujemną. Mediana po wszystkich {info['mining_fee_with_figure']} gminach z liczbą to {med_fee.replace('.', ',')}%. Jednostka bez wiersza dla paragrafu albo z kwotą ujemną nie ma udziału i nie wchodzi do mediany tego paragrafu. "
          f"Ministerstwo nie publikuje, kto "
          f"płaci podatek ani opłatę. Karta zestawia tylko dwa fakty, udział i obiekty w gminie, i nie twierdzi, że jeden wynika z drugiego. Gdy paragraf jest w danym roku ujemny (zwroty "
          f"większe niż wpływy), jego kwota jest podana jak w sprawozdaniu, a udział zostaje pusty i nigdy nie jest pokazywany.")
    return en, pl


LANDMARK_SLOTS = 3
LANDMARK_MIN_KM = 0.3
WONDER_CATEGORIES = ("unesco", "technical_monument", "monument_1994")

LANDMARK_EXCLUDED_CLASSES = {"Q39614", "Q846659", "Q1241568", "Q22698", "Q22746", "Q79007", "Q486972", "Q15284", "Q3558970", "Q627236",
                             "Q12284", "Q4989906", "Q5003624", "Q860861", "Q1081138"}
LANDMARK_EXCLUDED_LABEL = re.compile(r"^(park|arboretum|aleja|ulica|plac|ogród)\b|\b(cmentarz\w*|kanał\w*|pomnik\w*|więzieni\w*|"
                                     r"osiedl\w*|pole bitwy|kolonia robotnicza|kolej|kolejka|tunel|śluza|podziemia|słup\w*)\b", re.I)
LANDMARK_STATION_CLASSES = {"Q55488", "Q1339195", "Q55678"}
LANDMARK_STATION_WORD = re.compile(r"\b(stacja|stacji|dworzec|dworca|przystanek|kolejow\w*)\b", re.I)
LANDMARK_SETTLEMENT_LEAD = re.compile(r"^[^–—]{1,140}\s[–—]\s+(wieś|miasto|osada|miejscowość|osiedle|dzielnica|gmina|część|uzdrowisko)\b", re.I)
LANDMARK_SAME_NAME_KM = 3.0
LANDMARK_MEMORIAL_CLASSES = {"Q153813", "Q328468", "Q152081", "Q210272"}
LANDMARK_MEMORIAL_LABEL = re.compile(
    r"\b(obóz|obozu|KL|Stalag|Oflag|Auschwitz|Majdanek|Treblinka|Sobibór|Bełżec|Stutthof|Chełmno|Gross-Rosen|Judenrampe|"
    r"Martyrologii|Męczeństwa|Miejsce Pamięci|Dom Kaźni|grób zbiorowy|mogiła zbiorowa|mogiły)\b", re.I)

LANDMARK_RULE = (
    "Candidates are Wikidata items that carry a number in the register of immovable monuments (the number comes from Wikidata, "
    "property P3424), have an article in the Polish "
    "Wikipedia and a coordinate in Poland. In each powiat the wonders come first (UNESCO properties, technical monuments and the 1994 "
    "Historical Monuments; the memorial site is not a landmark), then the candidates by the number of language editions of their "
    "article, descending, a tie by the length of the Polish article, descending; at most three entries per powiat in all. A candidate "
    "with the item of a wonder, or within 300 m of one, is skipped. The gmina and powiat are those of the polygon that contains the "
    "coordinate. Cemeteries, parks, streets, squares, settlements and workers' estates, canals, monuments and memorials (columns, "
    "mounds, statues), battlefields, prisons, railway lines, tunnels, locks, underground workings and road markers are not buildings and are left out (by Wikidata class and by words of the Polish "
    "name: cemetery, canal, monument, prison, estate, battlefield anywhere, park, avenue, street, square at the start); a railway "
    "station named only by its town is left out too, and so is an item whose article begins by calling it a village or a town. "
    "An item that is already a place of this file (a wonder, an airport, a port, a park, a plant: the same Wikidata item, the same "
    "name within 3 km) is not listed again, in any powiat. Memorial and martyrdom sites are not listed as landmarks: the memorial site itself and "
    "anything within 300 m of it, concentration, extermination, forced-labour and prisoner-of-war camps, museums of martyrdom, mass "
    "graves and war cemeteries are left out (by Wikidata class and by words in the name). The quotation follows the rules of every other place. Limit: the search for candidates "
    "could not ask for a Polish article, so items that have a Polish article but no English label are missing (about 7% of "
    "those found); the three are the best among the candidates read, not among all.",
    "Kandydaci to obiekty Wikidata z numerem w rejestrze zabytków nieruchomych (numer z Wikidata, właściwość P3424), z artykułem "
    "w polskiej Wikipedii i "
    "współrzędną w Polsce. W każdym powiecie najpierw idą cuda (obiekty UNESCO, zabytki techniki i Pomniki Historii z 1994 r.; "
    "miejsce pamięci nie jest charakterystycznym budynkiem), potem kandydaci według liczby wersji językowych artykułu malejąco, "
    "remis rozstrzyga długość polskiego artykułu malejąco; najwyżej trzy pozycje na powiat łącznie. Kandydat o tym samym obiekcie "
    "Wikidata co cud albo w odległości do 300 m od cudu jest pomijany. Gmina i powiat to te z poligonu, który zawiera współrzędną. "
    "Cmentarze, parki, ulice, place, miejscowości i osiedla robotnicze, kanały, pomniki (kolumny, kopce, figury), pola bitew, więzienia, linie kolejowe, tunele, śluzy, wyrobiska podziemne i słupy drogowe "
    "nie są budynkami i są pominięte (według klasy Wikidata i słów polskiej nazwy: cmentarz, kanał, pomnik, więzienie, osiedle, "
    "pole bitwy, kolej, tunel, śluza, podziemia, słup w dowolnym miejscu, park, aleja, ulica, plac na początku); pominięta jest też stacja kolejowa nazwana samą "
    "miejscowością i obiekt, którego artykuł zaczyna się od nazwania go wsią lub miastem. Obiekt, który jest już miejscem w tym "
    "pliku (cud, lotnisko, port, park, elektrownia: ten sam obiekt Wikidata albo ta sama nazwa w promieniu 3 km), nie jest "
    "podawany drugi raz, w żadnym powiecie. Miejsca pamięci i martyrologii nie są podawane jako charakterystyczne budynki: pomijamy samo miejsce pamięci i "
    "wszystko w promieniu 300 m od niego, obozy koncentracyjne, zagłady, pracy przymusowej i jenieckie, muzea martyrologii, "
    "groby zbiorowe i cmentarze wojenne (według klasy Wikidata i słów w nazwie). Cytat podlega tym samym regułom co każde miejsce. Ograniczenie: wyszukiwanie kandydatów nie mogło zapytać o polski "
    "artykuł, więc brakuje obiektów, które mają polski artykuł, ale nie mają angielskiej etykiety (ok. 7% znalezionych); "
    "trzy pozycje to najlepsze spośród przeczytanych kandydatów, nie spośród wszystkich.")


def select_landmarks(candidates: list[dict], wonders: list[dict], gminas: "Gminas", lengths: dict[str, int],
                     stats: Counter | None = None, memorials: list[dict] | None = None, known: list[dict] | None = None,
                     leads: dict | None = None) -> dict[str, list[tuple[dict, dict]]]:
    memorials, known, leads = memorials or [], known or [], leads or {}
    taken = {w["links"]["qid"] for w in wonders + memorials + known if w["links"]["qid"]}
    taken |= {q for m in memorials for q in m.get("qids", ())}
    per_powiat = Counter(w["powiat"] for w in wonders if w["powiat"] and w["category"] in WONDER_CATEGORIES)
    ranked = sorted(candidates, key=lambda c: (-(c.get("sitelinks") or 0), -(lengths.get(c.get("plwiki")) or 0), c["qid"]))
    out: dict[str, list] = defaultdict(list)
    for c in ranked:
        if not (c.get("plwiki") and c.get("p3424") and c.get("lon") is not None) or c["qid"] in taken:
            continue
        if (set(c.get("p31") or ()) & LANDMARK_MEMORIAL_CLASSES or LANDMARK_MEMORIAL_LABEL.search(c.get("label_pl") or "")
                or any(haversine_km(c["lon"], c["lat"], m["lon"], m["lat"]) <= LANDMARK_MIN_KM for m in memorials)):
            if stats is not None:
                stats["memorial"] += 1
            continue
        label = c.get("label_pl") or ""
        p31 = set(c.get("p31") or ())
        lead = (leads.get(c.get("plwiki")) or {}).get("first_sentence") or ""
        if (p31 & LANDMARK_EXCLUDED_CLASSES or LANDMARK_EXCLUDED_LABEL.search(label)
                or p31 & LANDMARK_STATION_CLASSES and not LANDMARK_STATION_WORD.search(label)
                or LANDMARK_SETTLEMENT_LEAD.match(lead)):
            if stats is not None:
                stats["not_a_building"] += 1
            continue
        if any(k.get("lon") is not None and haversine_km(c["lon"], c["lat"], k["lon"], k["lat"]) <= LANDMARK_SAME_NAME_KM
               and name_rank(k.get("names") or [], c) == 2 for k in known):
            if stats is not None:
                stats["same_as_a_place"] += 1
            continue
        if any(w["lon"] is not None and haversine_km(c["lon"], c["lat"], w["lon"], w["lat"]) <= LANDMARK_MIN_KM for w in wonders):
            continue
        g, _ = gminas.locate(c["lon"], c["lat"])
        if g is not None and c.get("powiat") and c["powiat"] != g["powiat"] and stats is not None:
            stats["powiat_differs"] += 1
        if g is None or per_powiat[g["powiat"]] + len(out.get(g["powiat"], ())) >= LANDMARK_SLOTS:
            continue
        out[g["powiat"]].append((c, g))
    return dict(out)


def register_number(p3424) -> str:
    first = p3424 if isinstance(p3424, str) else p3424[0]
    return re.split(r"\s+z\s+", first.strip(), maxsplit=1)[0]


def landmark_place(c: dict, g: dict, loc: "Locator", state_of: dict) -> dict | None:
    at = loc.place(c["lon"], c["lat"])
    if at is None:
        return None
    num = register_number(c["p3424"])
    name = c.get("label_pl") or c.get("label_en") or c["plwiki"]
    name = name[:1].upper() + name[1:]
    return {"id": f"landmark:{c['qid']}", "category": "landmark", "layer": None, "ref": c["qid"], "name": name,
            "x": at["x"], "y": at["y"], "cell": at["cell"], "gmina": g["geoid"], "gmina_name": g["name"], "powiat": g["powiat"],
            "city": g["powiat"], "state": state_of.get(g["state_fips"], at["state"]), "point": "exact",
            "text": f"Listed in the Polish register of immovable monuments (no. {num}), gmina {g['name']}.",
            "text_pl": f"Zabytek wpisany do rejestru zabytków nieruchomych (nr {num}), gmina {g['name']}.",
            "figures": [], "links": {"qid": c["qid"], "wiki_pl": c["plwiki"], "wiki_en": c.get("enwiki"), "website": None},
            "match": result("id:P3424", c["qid"], None, ("Found by its number in the register of immovable monuments (Wikidata P3424).",
                                                          "Znaleziony po numerze w rejestrze zabytków nieruchomych (Wikidata P3424)."))}


def load_landmark_candidates() -> list[dict] | None:
    try:
        data = load_interim("wikidata_landmarks")
    except FileNotFoundError:
        return None
    if isinstance(data, dict):
        data = data.get("items") or data.get("landmarks") or []
    return [normal_candidate(c) for c in data]


def normal_candidate(c: dict) -> dict:
    return {"qid": c["qid"], "label_pl": c.get("label_pl"), "label_en": c.get("label_en"), "lon": c.get("lon"), "lat": c.get("lat"),
            "plwiki": c.get("plwiki"), "enwiki": c.get("enwiki"), "sitelinks": c.get("sitelinks") or 0,
            "p3424": c.get("p3424"), "p31": c.get("p31") or [], "powiat": c.get("powiat")}


LEAGUE_OVERRIDES = Path(__file__).with_name("places_league_overrides.tsv")
LEAGUE_OVERRIDES_HEADER = ["league_id", "club_name", "qid", "reason", "checked", "date"]
LEAGUE_QUEUE = INTERIM / "_league_queue.json"
CLUB_ROWS = 3
LEAGUE_NOTES_PL = {"The page heading still reads 'sezon 2025/2026'.": "Nagłówek strony nadal głosi „sezon 2025/2026”.",
                   "Speedway is a calendar-year league: the club list on the page is the season 2027.":
                       "Żużel gra w roku kalendarzowym: lista klubów na stronie dotyczy sezonu 2027."}
SPORTS = {"football": ("football", "piłka nożna"), "volleyball": ("volleyball", "siatkówka"), "basketball": ("basketball", "koszykówka"),
          "handball": ("handball", "piłka ręczna"), "speedway": ("speedway", "żużel"), "ice_hockey": ("ice hockey", "hokej"),
          "other": ("other sport", "inny sport")}
CLUB_EXCLUDED_LABEL = re.compile(r"\b(II|III|IV|rezerwy|rezerw|U-?\d{2}|juniorzy|juniorów|młodzieżow\w*|reprezentacja|kadra|"
                                 r"national|reserves?|youth)\b", re.I)
CLUB_EXCLUDED_CLASSES: set[str] = {"Q135408445"}
CLUB_GENERIC = {"klub", "sportowy", "sportowa", "sportowe", "spolka", "akcyjna", "sekcja", "pilkarski", "pilkarska", "siatkarski",
                "koszykarski", "hokejowy", "zuzlowy", "druzyna", "zespol", "stowarzyszenie", "towarzystwo", "gks", "kks", "mks", "uks",
                "tks", "wks", "bks", "rks", "aks", "mosir", "football", "club", "team", "women", "kobiet"}

CLUB_RULE = (
    "Candidates are the clubs of Wikidata (football, volleyball, basketball, handball, speedway, ice hockey and multi-sport clubs) "
    "whose home ground (P115) has a coordinate in Poland. Left out: a dissolved club (P576), a national team, a reserve or youth team "
    "(found by the Wikidata class and by words of the name such as II, rezerwy, U-19, juniorzy), a club with no venue point and a venue "
    "outside Poland. A club whose only home venue in Wikidata is dissolved is left out too (so a club that plays on a rebuilt "
    "ground that Wikidata does not list stays in the queue). When a club's name ends with the name of a town of 15,000 inhabitants or "
    "more (Warta Sieradz, AZS UWM Olsztyn) and the venue's point lies more than 25 km from that town, the point is taken as wrong "
    "and the row is dropped and queued with the reason; a smaller place, or a name in the middle of the club's name, is not "
    "trusted, because a village of the same name may be meant. A trailing qualifier in brackets such as (hokej na lodzie) is not part of the club's name. A volleyball, "
    "basketball or handball team whose venue is called a stadium (not a hall or an ice stadium) is shown with no sport. In a powiat the clubs of a top league come first, by the capacity of their venue, largest first; then the others "
    "by capacity; a venue with no capacity comes last; at most three rows, one per club and venue (a multi-sport club with two "
    "sections is two rows, clubs that share a venue share one card). A top league is one of the six lists of the organisers for the "
    "season 2026/27 (Ekstraklasa, PlusLiga, ORLEN Basket Liga, Superliga, PGE Ekstraliga, TAURON Hokej Liga): their club names are "
    "matched to Wikidata clubs by normalised name, the town of the venue's gmina and the sport, which must all agree; a doubtful "
    "match is decided by a list kept in the repository, each decision proposed by a language model and checked by a second one. "
    "League matches by name and town were completed by a file of overrides, each proposed by a language model and checked by a second "
    "one. A club that Wikidata files only as a generic sports club gets the sport of the league it is matched to, unless its name or article title carries another sport's word (TŻ, żużel, "
    "KPR, hokej…): then it has that sport and cannot take another league's. The speedway list is "
    "the season 2027 (a calendar-year league) and the page of the Superliga still has the heading 2025/26; each league carries such "
    "a note. The capacity is the one Wikidata number shown, with its year when Wikidata gives one and its source named. The order follows "
    "league and capacity only: it does not say that a club is the biggest, the best or the most popular, and no table or statistics "
    "of a league are used.",
    "Kandydaci to kluby z Wikidata (piłka nożna, siatkówka, koszykówka, piłka ręczna, żużel, hokej i kluby wielosekcyjne), których "
    "obiekt domowy (P115) ma współrzędną w Polsce. Pomijamy: klub rozwiązany (P576), reprezentację, drużynę rezerw lub juniorów "
    "(po klasie Wikidata i po słowach w nazwie, np. II, rezerwy, U-19, juniorzy), klub bez punktu obiektu i obiekt poza Polską. "
    "Pomijamy też klub, którego jedyny obiekt domowy w Wikidata jest rozwiązany (klub grający na przebudowanym "
    "obiekcie, którego Wikidata nie podaje, zostaje w kolejce). Gdy nazwa klubu kończy się nazwą miasta od 15 tys. mieszkańców "
    "(Warta Sieradz, AZS UWM Olsztyn), a punkt obiektu leży dalej niż 25 km od tego miasta, punkt uznajemy za błędny, a wiersz "
    "odrzucamy i zapisujemy w kolejce z powodem; mniejszej miejscowości ani nazwy w środku nazwy klubu nie ufamy, bo może chodzić o "
    "wieś o tej samej nazwie. Końcowy kwalifikator w nawiasie, np. (hokej na lodzie), nie należy do nazwy klubu. Drużyna siatkówki, koszykówki lub "
    "piłki ręcznej z obiektem nazwanym stadionem (a nie halą ani stadionem lodowym) jest pokazywana bez sportu. "
    "W powiecie najpierw idą kluby najwyższej ligi, według pojemności ich obiektu, od największej; potem pozostałe według "
    "pojemności; obiekt bez pojemności jest na końcu; najwyżej trzy wiersze, po jednym na klub i obiekt (klub wielosekcyjny z dwiema "
    "sekcjami to dwa wiersze, kluby z jednego obiektu mają jedną kartę). Najwyższa liga to jedna z sześciu list organizatorów na "
    "sezon 2026/27 (Ekstraklasa, PlusLiga, ORLEN Basket Liga, Superliga, PGE Ekstraliga, TAURON Hokej Liga): nazwy ich klubów są "
    "dopasowane do klubów Wikidata po znormalizowanej nazwie, mieście gminy obiektu i sporcie, które muszą się zgadzać; wątpliwe "
    "dopasowanie rozstrzyga lista w repozytorium, każda decyzja zaproponowana przez model językowy i sprawdzona przez drugi. "
    "Dopasowania do lig po nazwie i mieście uzupełnia plik nadpisań, każde zaproponowane przez model językowy i sprawdzone przez "
    "drugi. Klub, który Wikidata prowadzi tylko jako ogólny klub sportowy, dostaje sport ligi, do której go dopasowano, chyba że jego nazwa lub tytuł artykułu niesie słowo innego sportu "
    "(TŻ, żużel, KPR, hokej…): wtedy ma ten sport i nie może wejść do innej ligi. Lista "
    "żużlowa dotyczy sezonu 2027 (liga gra w roku kalendarzowym), a strona Superligi nadal ma nagłówek 2025/26; każda liga ma "
    "taką adnotację. Pojemność to jedyna liczba z Wikidata pokazywana na karcie, z rokiem, gdy Wikidata go podaje, i z nazwanym źródłem. "
    "Kolejność wynika tylko z ligi i pojemności: nie mówi, że klub jest największy, najlepszy ani najpopularniejszy; tabel ani "
    "statystyk lig nie używamy.")


SPORT_MARKERS = {
    "football": re.compile(r"piłka nożna|piłkar|football|\bFC\b", re.I),
    "volleyball": re.compile(r"piłka siatkowa|siatków|siatkar|volleyball", re.I),
    "basketball": re.compile(r"koszyk|basketball", re.I),
    "handball": re.compile(r"piłka ręczna|szczypiorn|handball|\bKPR\b", re.I),
    "ice_hockey": re.compile(r"hokej|hockey", re.I),
    "speedway": re.compile(r"żużel|żużlow|speedway|\bTŻ\b|\bKŻ\b", re.I)}
INDOOR_SPORTS = {"volleyball", "basketball", "handball"}
FAR_FROM_TOWN_KM = 25.0


def strip_qualifier(name: str) -> str:
    return re.sub(r"\s*\([^)]*\)\s*$", "", name).strip() or name


def marked_sport(c: dict) -> str | None:
    text = " ".join(str(c.get(k) or "") for k in ("label_pl", "label_en", "plwiki", "enwiki"))
    hit = [sp for sp, rx in SPORT_MARKERS.items() if rx.search(text)]
    return hit[0] if len(hit) == 1 else None


def club_tokens(s: str | None) -> set[str]:
    return tokens(strip_qualifier(s) if s else s) - CLUB_GENERIC


def club_sport(raw) -> str:
    s = str(raw or "").lower().replace(" ", "_").replace("-", "_")
    return s if s in SPORTS else "other"


def club_name(c: dict) -> str:
    return c.get("label_pl") or c.get("label_en") or c.get("plwiki") or c["qid"]


def capacity_of(v: dict) -> tuple[int | None, int | None]:
    rows = [r for r in v.get("p1083") or [] if isinstance(r.get("value"), (int, float)) and r["value"] > 0]
    if not rows:
        return None, None
    best = max(rows, key=lambda r: (r.get("year") is not None, r.get("year") or 0))
    return int(best["value"]), best.get("year")


def opened_year(v: dict) -> int | None:
    m = re.match(r"^\+?(\d{4})", str(v.get("p1619") or ""))
    return int(m.group(1)) if m else None


def valid_clubs(data: dict, gminas: "Gminas", stats: Counter | None = None,
                dropped: list | None = None, towns: list[dict] | None = None) -> tuple[list[dict], dict[str, dict]]:
    stats = stats if stats is not None else Counter()
    big_towns = big_town_index(towns)
    venues = {}
    for v in data.get("venues", []):
        if v.get("lon") is None or v.get("lat") is None or v.get("p576"):
            stats["venue_without_point_or_dissolved"] += 1
            continue
        g, _ = gminas.locate(v["lon"], v["lat"])
        if g is None:
            stats["venue_outside_poland"] += 1
            continue
        cap, year = capacity_of(v)
        venues[v["qid"]] = {"qid": v["qid"], "name": club_name(v), "lon": v["lon"], "lat": v["lat"], "gmina": g, "capacity": cap,
                            "year": year, "opened": opened_year(v), "v": v}
    clubs = []
    for c in data.get("clubs", []):
        name = club_name(c)
        if c.get("p576"):
            stats["dissolved"] += 1
        elif (c.get("p17") or "Q36") != "Q36" and "Q36" not in (c["p17"] if isinstance(c["p17"], list) else [c["p17"]]):
            stats["not_polish"] += 1
        elif c.get("reserve_hint") or CLUB_EXCLUDED_LABEL.search(name) or set(c.get("p31") or ()) & CLUB_EXCLUDED_CLASSES:
            stats["reserve_youth_or_national"] += 1
        else:
            home = next((q for q in c.get("p115") or [] if q in venues), None)
            if home is None:
                stats["no_venue_point"] += 1
                continue
            v = venues[home]
            named = town_in_club_name(big_towns, c.get("label_pl") or c.get("label_en"))
            if named:
                km = min(haversine_km(v["lon"], v["lat"], t["lon"], t["lat"]) for t in named)
                if km > FAR_FROM_TOWN_KM:
                    stats["venue_far_from_named_town"] += 1
                    if dropped is not None:
                        dropped.append({"club": c["qid"], "name": name, "venue": v["name"], "gmina": v["gmina"]["name"],
                                        "reason": f"the venue point is {km:.0f} km from {named[0]['name']}, the town the name ends with"})
                    continue
            sport = club_sport(c.get("sport"))
            if sport == "other":
                sport = marked_sport(c) or "other"
            if sport in INDOOR_SPORTS and re.search(r"stadion", v["name"], re.I) and not re.search(r"hal[ai]|arena|zimow|lodow", v["name"], re.I):
                stats["sport_conflicts_with_venue"] += 1
                sport = "other"
            clubs.append({"qid": c["qid"], "name": strip_qualifier(name), "label": name, "sport": sport, "venue": home, "c": c,
                          "league": None, "top_league": False})
    return clubs, venues


def match_leagues(leagues: list[dict], clubs: list[dict], venues: dict, overrides: dict) -> tuple[list[dict], list[dict]]:
    by_qid = {c["qid"]: c for c in clubs}
    out, queue = [], []
    for lg in leagues:
        matched = 0
        taken: set[str] = set()
        for lc in lg["clubs"]:
            key = (lg["id"], lc["name"])
            if key in overrides:
                qid = overrides[key]["qid"]
                hit = by_qid.get(qid) if qid else None
                cands = []
                if qid is not None and hit is None:
                    queue.append({"league": lg["id"], "club": lc["name"], "town": lc.get("town"), "sport": lg["sport"],
                                  "reason": f"the override names {qid}, which is not one of our valid clubs", "candidates": []})
            else:
                hit, cands = league_candidate(lg, lc, clubs, venues)
            if hit is not None and hit["qid"] not in taken:
                taken.add(hit["qid"])
                hit["league"], hit["top_league"] = lg["id"], True
                if hit["sport"] == "other":
                    hit["sport"] = club_sport(lg["sport"])
                matched += 1
            elif hit is None and key not in overrides:
                queue.append({"league": lg["id"], "club": lc["name"], "town": lc.get("town"), "sport": lg["sport"],
                              "candidates": [{"qid": c["qid"], "name": c["name"], "sport": c["sport"], "venue": venues[c["venue"]]["name"],
                                              "gmina": venues[c["venue"]]["gmina"]["name"]} for c in cands[:MAX_CANDIDATES]]})
        row = {"id": lg["id"], "name": lg["name"], "sport": club_sport(lg["sport"]), "season": lg["season"],
               "source": lg.get("source", "pl_leagues"), "count": len(lg["clubs"]), "matched": matched}
        if lg.get("note"):
            row["note"], row["note_pl"] = lg["note"], LEAGUE_NOTES_PL.get(lg["note"], lg["note"])
        out.append(row)
    return out, queue


def league_candidate(lg: dict, lc: dict, clubs: list[dict], venues: dict) -> tuple[dict | None, list[dict]]:
    want, town = club_tokens(lc["name"]), tokens(lc.get("town"))
    sport = club_sport(lg["sport"])
    exact, partial, near = [], [], []
    for c in clubs:
        if c["sport"] not in (sport, "other"):
            continue
        if c["sport"] == "other" and (marked_sport(c["c"]) or sport) != sport:
            continue
        v = venues[c["venue"]]
        here = tokens(v["gmina"]["name"]) | club_tokens(v["name"]) | tokens(c["name"])
        if town and not town & here:
            continue
        theirs = [club_tokens(c["c"].get("label_pl")), club_tokens(c["c"].get("label_en"))]
        if want and any(want == t for t in theirs):
            exact.append(c)
        elif want and any(t and (want <= t or t <= want) for t in theirs):
            partial.append(c)
        else:
            near.append(c)
    for tier in (exact, partial):
        if len(tier) == 1:
            return tier[0], []
        if len(tier) > 1:
            return None, tier
    return None, near[:MAX_CANDIDATES]


def read_league_overrides(path: Path = LEAGUE_OVERRIDES) -> dict[tuple[str, str], dict]:
    if not path.exists():
        return {}
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    if not lines:
        return {}
    if lines[0].split("\t") != LEAGUE_OVERRIDES_HEADER:
        raise ValueError(f"{path.name}: the header must be {LEAGUE_OVERRIDES_HEADER}")
    out = {}
    for row in csv.reader(lines[1:], delimiter="\t"):
        if len(row) != len(LEAGUE_OVERRIDES_HEADER):
            raise ValueError(f"{path.name}: a row needs {len(LEAGUE_OVERRIDES_HEADER)} tab-separated fields: {row}")
        league, name, qid, reason, checked, day = (v.strip() for v in row)
        if qid != "none" and not re.fullmatch(r"Q\d+", qid):
            raise ValueError(f"{path.name}: {league} {name}: the QID is `Q<digits>` or `none`, not {qid!r}")
        out[(league, name)] = {"qid": None if qid == "none" else qid, "reason": reason, "checked": checked, "date": day}
    return out


def club_rows(clubs: list[dict], venues: dict) -> dict[str, list[dict]]:
    by_powiat: dict[str, list[dict]] = defaultdict(list)
    for c in clubs:
        by_powiat[venues[c["venue"]]["gmina"]["powiat"]].append(c)

    def key(c):
        cap = venues[c["venue"]]["capacity"]
        return (not c["top_league"], cap is None, -(cap or 0), c["name"], c["qid"])
    return {p: [{"club": c["qid"], "venue": f"venue:{c['venue']}"} for c in sorted(cs, key=key)[:CLUB_ROWS]]
            for p, cs in sorted(by_powiat.items())}


def venue_place(v: dict, clubs: list[dict], leagues: dict[str, dict], loc: "Locator", state_of: dict) -> dict | None:
    at = loc.place(v["lon"], v["lat"])
    if at is None:
        return None
    g, raw = v["gmina"], v["v"]
    name = v["name"][:1].upper() + v["name"][1:]
    text = f"Sports venue, gmina {g['name']}."
    text_pl = f"Obiekt sportowy, gmina {g['name']}."
    figures = []
    if v["capacity"]:
        yr_en = f", {v['year']}" if v["year"] else ""
        yr_pl = f", {v['year']} r." if v["year"] else ""
        text += f" Capacity {group_en(v['capacity'])} (Wikidata{yr_en})."
        text_pl += f" Pojemność {group_pl(v['capacity'])} (Wikidane{yr_pl})."
        figures.append(fig("capacity", "Capacity (Wikidata)", "Pojemność (Wikidane)", v["capacity"], None, v["year"], "wikidata"))
    if v["opened"]:
        text += f" Opened in {v['opened']}."
        text_pl += f" Otwarty w {v['opened']} r."
    return {"id": f"venue:{v['qid']}", "category": "venue", "layer": None, "ref": v["qid"], "name": name,
            "x": at["x"], "y": at["y"], "cell": at["cell"], "gmina": g["geoid"], "gmina_name": g["name"], "powiat": g["powiat"],
            "city": g["powiat"], "state": state_of.get(g["state_fips"], at["state"]), "point": "exact", "text": text, "text_pl": text_pl,
            "opened": v["opened"], "figures": figures,
            "clubs": [{"qid": c["qid"], "name": c["name"], "sport": c["sport"], "league": c["league"], "top_league": c["top_league"]}
                      for c in clubs],
            "links": {"qid": v["qid"], "wiki_pl": raw.get("plwiki"), "wiki_en": raw.get("enwiki"),
                      "website": website([{**r, "language": r.get("language") or r.get("lang")} for r in raw.get("p856") or []])},
            "match": result("id:P115", v["qid"], None, ("Found as the home ground of a club (Wikidata P115).",
                                                         "Znaleziony jako obiekt domowy klubu (Wikidata P115)."))}


def add_clubs(places: list[dict], gminas: "Gminas", loc: "Locator", data: dict | None = None,
              leagues_data: list[dict] | None = None, overrides: dict | None = None, towns: list[dict] | None = None) -> tuple[dict, list] | None:
    real = data is None
    if data is None:
        try:
            data = load_interim("wikidata_clubs")
        except FileNotFoundError:
            return None
    if leagues_data is None:
        try:
            leagues_data = load_interim("pl_leagues")["leagues"]
        except FileNotFoundError:
            leagues_data = []
    stats = Counter()
    dropped: list[dict] = []
    clubs, venues = valid_clubs(data, gminas, stats, dropped, towns)
    leagues, queue = match_leagues(leagues_data, clubs, venues, read_league_overrides() if overrides is None else overrides)
    rows = club_rows(clubs, venues)
    chosen = {r["club"] for rs in rows.values() for r in rs}
    by_venue: dict[str, list[dict]] = defaultdict(list)
    for c in clubs:
        by_venue[c["venue"]].append(c)
    lg_by_id = {lg["id"]: lg for lg in leagues}
    shown = {r["venue"].split(":", 1)[1] for rs in rows.values() for r in rs}
    for q in sorted(shown):
        mine = sorted(by_venue[q], key=lambda c: (not c["top_league"], c["name"]))
        rec = venue_place(venues[q], mine, lg_by_id, loc, gminas.abbr)
        if rec:
            places.append(rec)
    places[:] = order(places)
    if real:
        atomic_write_text(LEAGUE_QUEUE, json.dumps({"made": date.today().isoformat(), "queue": queue, "dropped": dropped},
                                                     ensure_ascii=False, indent=1))
    print(f"    clubs: {len(clubs)} valid of {len(data.get('clubs', []))} ({dict(stats)}); {len(shown)} venues; "
          f"{sum(len(v) for v in rows.values())} rows in {len(rows)} powiats; league matches "
          + ", ".join(f"{lg['id']} {lg['matched']}/{lg['count']}" for lg in leagues) + f"; {len(queue)} queued")
    return rows, leagues


def check_clubs(doc: dict) -> list[tuple[str, str]]:
    if "clubs" not in doc:
        return [("NOTE", "places.json: no clubs yet (no wikidata_clubs interim was read)")]
    by = {p["id"]: p for p in doc["places"]}
    leagues = {lg["id"]: lg for lg in doc.get("leagues", [])}
    bad = []
    for k in ("id", "name", "sport", "season", "source", "count", "matched"):
        bad += [f"league lacks {k}" for lg in leagues.values() if k not in lg]
    for powiat, rows in doc["clubs"].items():
        if not 1 <= len(rows) <= CLUB_ROWS:
            bad.append(f"{powiat}: {len(rows)} rows")
        seen = set()
        for r in rows:
            v = by.get(r["venue"])
            if v is None or v["category"] != "venue" or v["powiat"] != powiat:
                bad.append(f"{powiat}: venue {r['venue']}")
                continue
            club = next((c for c in v["clubs"] if c["qid"] == r["club"]), None)
            if club is None:
                bad.append(f"{powiat}: club {r['club']} is not on {r['venue']}")
            elif club["sport"] not in SPORTS or club["league"] not in (None, *leagues):
                bad.append(f"{powiat}: club {r['club']} sport or league")
            seen.add((r["club"], r["venue"]))
        if len(seen) != len(rows):
            bad.append(f"{powiat}: a row twice")
        def sortkey(r):
            v = by.get(r["venue"], {})
            club = next((c for c in v.get("clubs", []) if c["qid"] == r["club"]), {})
            cap = next((f["value"] for f in v.get("figures", []) if f["key"] == "capacity"), None)
            return (not club.get("top_league"), cap is None, -(cap or 0))
        keys = [sortkey(r) for r in rows]
        if keys != sorted(keys):
            bad.append(f"{powiat}: rows out of order")
    for p in doc["places"]:
        if p["category"] == "venue" and not any(r["venue"] == p["id"] for rows in doc["clubs"].values() for r in rows):
            bad.append(f"{p['id']} is in no club row")
    if not (doc["rules"].get("clubs") and doc["rules_pl"].get("clubs")):
        bad.append("rules.clubs")
    n = sum(1 for p in doc["places"] if p["category"] == "venue")
    return [("FAIL", f"places.json clubs: {len(bad)} problems, e.g. {bad[:3]}")] if bad else \
           [("PASS", f"places.json clubs: {sum(len(v) for v in doc['clubs'].values())} club rows at {n} venues in {len(doc['clubs'])} powiats, "
                     + ", ".join(f"{lg['id']} {lg['matched']}/{lg['count']}" for lg in leagues.values()))]


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.casefold().replace("ł", "l"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def short_ref(ref: str, prefix: str) -> str:
    return ref[len(prefix):] if ref.startswith(prefix) else ref


def unique_id(base: str, seen: Counter) -> str:
    seen[base] += 1
    return base if seen[base] == 1 else f"{base}-{seen[base]}"


def base_place(category: str, ref, short: str, it: dict, **kw) -> dict:
    return {"id": f"{category}:{short}", "category": category, "layer": CATEGORY[category][5], "ref": ref,
            "name": it["name"], "x": it["x"], "y": it["y"], "cell": it["cell"], "state": it["state"], "lon": None, "lat": None,
            "gmina_geoid": None, "point": "exact", "facts": {}, "m": {}, **kw}


def collect_transport(infra: dict, oa: dict, gisco: dict) -> list[dict]:
    out = []
    airports = infra["airports"]
    by_icao = {a["icao"]: a for a in oa["airports"].values()}
    for i, a in enumerate(airports, 1):
        p = base_place("airport", a["id"], a["id"], a, point="exact")
        o = by_icao.get(a["id"])
        if o:
            p["lon"], p["lat"] = o["lon"], o["lat"]
        p["facts"] = {"rank": i, "n": len(airports), "passengers": a["passengers"], "cargo_t": a["cargo_t"], "year": a["year"]}
        p["m"] = {"icao": a["id"], "names": [a["name"], a["city_name"]]}
        out.append(p)
    for pt in infra["ports"]:
        p = base_place("port", pt["id"], pt["id"], pt)
        g = gisco["ports"].get(pt["name"])
        if g:
            p["lon"], p["lat"] = g["lon"], g["lat"]
        p["facts"] = {"rank": pt["rank"], "n": len(infra["ports"]), "tons": pt["tons"], "year": pt["year"]}
        p["m"] = {"names": [pt["name"]]}
        out.append(p)
    return out


def jrc_sites(units: list[dict]) -> dict:
    by_class = defaultdict(list)
    for u in units:
        if u["status"] == "COMMISSIONED" and (c := JRC_CLASS.get(u["type"])):
            by_class[c].append(u)
    out = {}
    for c, category in JRC_SPEC.items():
        for s in cluster_sites(by_class[c]):
            if s["mw"] >= PLANT_MIN[category]:
                out[(category, s["name"], round(s["mw"], 1))] = s
    return out


def ure_sums(ure: dict, index: GminaIndex, names: dict) -> tuple[dict, dict]:
    parts = {"wind": [], "solar": []}
    count = defaultdict(int)
    for g in ure["gminas"]:
        geoid = index.find(g["woj"], g["powiat"], g["gmina"])
        if geoid is not None:
            parts[g["type"]].append((geoid, g["mw"]))
            count[(g["type"], geoid)] += g["n"]
    farms, dup_farms, dup_hydro = {}, set(), set()
    for t, rows in parts.items():
        for geoid, mw in over_threshold(rows, URE_MIN[t]).items():
            key = (t, names[geoid], round(mw, 1))
            if key in farms:
                dup_farms.add(key)
            farms[key] = {"geoid": geoid, "n": count[(t, geoid)]}
    hydro = {}
    for h in ure["hydro"]:
        geoid = index.find(h["woj"], h["powiat"], h["gmina"]) if h["mw"] >= HYDRO_MIN else None
        if geoid is not None:
            key = (h["place"], round(h["mw"], 1))
            if key in hydro:
                dup_hydro.add(key)
            hydro[key] = {"geoid": geoid}
    for key in dup_farms:
        farms.pop(key)
    for key in dup_hydro:
        hydro.pop(key)
    return farms, hydro


def collect_resources(res: dict, sites: dict, farms: dict, hydro: dict, names: dict, proj: MapProjection) -> tuple[list[dict], list[str]]:
    out, seen, loose = [], Counter(), []
    for i, it in enumerate(res["items"]):
        t = it["type"]
        if t in ("wind", "solar"):
            gname = it["name"].split("gmina ", 1)[1]
            farm = farms.get((t, gname, it["value"]))
            if farm is None:
                loose.append(it["name"])
                continue
            p = base_place(t, i, farm["geoid"], it, point="gmina_centre")
            p["gmina_geoid"] = farm["geoid"]
            p["facts"] = {"power": "ure", "mw": it["value"], "gmina": gname, "installations": farm["n"]}
            p["name_pl"] = it["name_pl"]
            out.append(p)
            continue
        short = unique_id(f"{t}:{slug(it['name'])}", seen).split(":", 1)[1]
        p = base_place(t, i, short, it)
        if t in PLANTS:
            site = sites.get((t, it["name"], it["value"]))
            h = hydro.get((it["name"], it["value"])) if t == "hydro" else None
            if site:
                p["lon"], p["lat"] = site["lon"], site["lat"]
                p["facts"] = {"power": "jrc", "mw": it["value"], "units": site["units"], "years": site["years"]}
            elif h:
                p["gmina_geoid"], p["point"] = h["geoid"], "gmina_centre"
                p["facts"] = {"power": "ure", "mw": it["value"], "gmina": names[h["geoid"]]}
            else:
                loose.append(it["name"])
                p["lon"], p["lat"] = proj.inverse(it["x"], it["y"])
                p["facts"] = {"power": "jrc", "mw": it["value"], "units": 1, "years": None}
            p["m"] = {"names": [it["name"]]}
        else:
            p["lon"], p["lat"] = proj.inverse(it["x"], it["y"])
            p["point"] = "area"
            p["facts"] = {"area": it["value"], "output": it.get("output"), "output_unit": it.get("output_unit"),
                          "output_year": it.get("output_year")}
            p["m"] = {"names": [it["name"]]}
        out.append(p)
    return out, loose


def collect_wonders(won: dict, idub: dict, nid: dict, unesco: dict, proj: MapProjection) -> list[dict]:
    uni = {u["id"]: u for u in idub["universities"]}
    monuments = {m["id"]: m for m in nid["monuments"]}
    whc = {p["whc_id"]: p for p in unesco["properties"]}
    counts = Counter(w["category"] for w in won["wonders"])
    out = []
    for w in won["wonders"]:
        c, wid, mt = w["category"], w["id"], w["metrics"]
        p = base_place(c, wid, short_ref(wid, c + "-"), w, point="exact")
        p["lon"], p["lat"] = proj.inverse(w["x"], w["y"])
        p["m"] = {"names": [w["name"], w["short"]]}
        if c == "national_park":
            p["point"] = "area"
            p["facts"] = {"rank": w["rank"], "n": counts[c], "visits": mt["visits"], "year": mt["year"], "estimated": mt["visits_estimated"],
                          "area": mt["area_km2"]}
        elif c == "research_university":
            u = uni[wid.split("-", 1)[1]]
            p["lon"], p["lat"] = u["lon"], u["lat"]
            p["facts"] = {"rank": w["rank"], "n": counts[c], "funds": mt["project_funds"], "year": mt["year"]}
            p["m"]["names"] = [w["name"], w["short"], u["ministry_name"]]
        elif c in ("unesco", "memorial"):
            n = mt["whc_id"]
            p["facts"] = {"inscribed": mt.get("inscribed") or whc[n]["inscribed"], "visits": mt.get("visits"),
                          "visits_year": mt.get("visits_year"), "face_object": mt.get("face_object")}
            p["m"] = {"whc": str(n), "names": [w["name"], w["short"]] + ([mt["face_object"]] if mt.get("face_object") else [])}
        else:
            m = monuments[mt["nid_id"]]
            p["lon"], p["lat"] = m["lon"], m["lat"]
            p["facts"] = {"entered": mt["entered"], "ehl_year": mt["ehl_year"]}
            p["m"]["names"] = [w["name"], m["name"]]
        out.append(p)
    return out


def collect_military(mil: dict, proj: MapProjection) -> list[dict]:
    out, seen = [], Counter()
    for it in mil["installations"]:
        k = it["kind"]
        c = MIL_CATEGORY[k]
        p = base_place(c, it["id"], unique_id(f"{c}:{short_ref(it['id'], MIL_PREFIX[k])}", seen).split(":", 1)[1], it,
                       point="area" if k == "range" else "town")
        p["lon"], p["lat"] = proj.inverse(it["x"], it["y"])
        if k == "range":
            p["name"], p["name_pl"] = (it["name"], None) if it["name"] else ("Training ground", "Poligon")
            p["facts"] = {"area": it["area_km2"], "name_assigned": it["name_assigned"]}
            p["note"] = (it["name_note"], it["name_note_pl"]) if it["name_assigned"] else None
        else:
            p["facts"] = {"place": it["place"], "place_kind": it["place_kind"], "place_approx": it["place_approx"]}
        p["m"] = {"names": [it["name"]] if it["name"] else [], "assigned": bool(it.get("name_assigned"))}
        out.append(p)
    return out


def tokens(s: str | None) -> set[str]:
    if not s:
        return set()
    s = unicodedata.normalize("NFKD", s.casefold().replace("ł", "l"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return {t for t in re.findall(r"[a-z0-9]+", s) if len(t) >= 3 and t not in GENERIC_WORDS}


def name_matches(ours: list[str], cand: dict) -> bool:
    theirs = [tokens(cand.get("label_pl")), tokens(cand.get("label_en"))]
    return any(t and any(t <= c for c in theirs) for t in map(tokens, ours))


def name_rank(ours: list[str], cand: dict) -> int:
    theirs = [tokens(cand.get("label_pl")), tokens(cand.get("label_en"))]
    best = 0
    for t in map(tokens, ours):
        if t:
            best = max(best, *(2 if t == c else 1 if t <= c else 0 for c in theirs))
    return best


def haversine_km(lon1, lat1, lon2, lat2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def website(p856: list[dict] | None) -> str | None:
    rows = [r for r in (p856 or []) if r.get("rank") != "deprecated" and re.match(r"^https?://", r.get("url") or "")]
    rows.sort(key=lambda r: (r.get("rank") != "preferred", r.get("language") is not None, len(r["url"]), r["url"]))
    return rows[0]["url"] if rows else None


def normal_item(it: dict) -> dict:
    return {"qid": it["qid"], "label_pl": it.get("label_pl"), "label_en": it.get("label_en"),
            "description": it.get("desc_pl") or it.get("desc_en"), "class": it.get("p31") or [],
            "lon": it.get("lon"), "lat": it.get("lat"), "plwiki": it.get("plwiki"), "enwiki": it.get("enwiki"),
            "p856": [{"url": r["url"], "rank": r.get("rank"), "language": r.get("lang") or r.get("language")}
                     for r in it.get("p856") or []]}


def merge_leads(wp: dict) -> dict:
    out = {}
    for lang, leads in wp.get("leads", {}).items():
        full, moved = wp.get(lang) or {}, (wp.get("redirects") or {}).get(lang) or {}
        out[lang] = {}
        for t, lead in leads.items():
            rec = full.get(t) or {}
            to = moved.get(t) or rec.get("title")
            out[lang][t] = {**lead, "cut": rec.get("first_sentence_cut"), "length": rec.get("length"), "disambiguation": bool(rec.get("disambiguation")),
                            "redirect": to if to and to != t else None}
    return out


def stamp(label: str, payload: dict) -> str | None:
    v = payload.get("vintage") or ((payload.get("processed") or "")[:10] and f"{label}, {payload['processed'][:10]}")
    return v or None


class Wiki:
    def __init__(self, classes: dict, ids: dict, leads: dict, vintage: str | None = None, wiki_vintage: str | None = None):
        self.classes, self.ids, self.leads = classes, ids, leads
        self.vintage, self.wiki_vintage = vintage, wiki_vintage
        self.items = {c["qid"]: c for cands in classes.values() for c in cands}
        self.lengths: dict[str, int] = {}

    def qids_for(self, prop: str, code: str) -> list[str]:
        v = self.ids.get(prop, {}).get(code)
        return [v] if isinstance(v, str) else list(v or [])

    @classmethod
    def from_interims(cls) -> "Wiki | None":
        try:
            wd = load_interim_payload("wikidata")
        except FileNotFoundError:
            return None
        try:
            wp = load_interim_payload("wikipedia")
        except FileNotFoundError:
            wp = {"data": {"leads": {}}, "processed": None, "vintage": None}
        data = wd["data"]
        classes = {k: [normal_item(i) for i in rows] for k, rows in data.get("classes", {}).items()}
        wiki = cls(classes, data.get("ids", {}), merge_leads(wp["data"]), stamp("Wikidata", wd),
                   stamp("Wikipedia", wp) if wp["data"].get("leads") else None)
        wiki.lengths = {t: n for t, n in (wp["data"].get("lengths") or {}).get("pl", {}).items() if n}
        for qid, it in data.get("items", {}).items():
            wiki.items.setdefault(qid, normal_item(it))
        return wiki

    def candidates(self, category: str) -> list[dict]:
        seen, out = set(), []
        for key in CLASS_KEYS.get(category, []):
            for c in self.classes.get(key, []):
                if c["qid"] not in seen:
                    seen.add(c["qid"])
                    out.append(c)
        return out


def read_overrides(path: Path = OVERRIDES) -> dict[str, dict]:
    if not path.exists():
        return {}
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    if not lines:
        return {}
    if lines[0].split("\t") != OVERRIDES_HEADER:
        raise ValueError(f"{path.name}: the header must be {OVERRIDES_HEADER}")
    out = {}
    for row in csv.reader(lines[1:], delimiter="\t"):
        if len(row) != len(OVERRIDES_HEADER):
            raise ValueError(f"{path.name}: a row needs {len(OVERRIDES_HEADER)} tab-separated fields: {row}")
        pid, qid, reason, checked, day = (v.strip() for v in row)
        if qid != "none" and not re.fullmatch(r"Q\d+", qid):
            raise ValueError(f"{path.name}: {pid}: the QID is `Q<digits>` or `none`, not {qid!r}")
        if pid in out:
            raise ValueError(f"{path.name}: {pid} appears twice")
        out[pid] = {"qid": None if qid == "none" else qid, "reason": reason, "checked": checked, "date": day}
    return out


NOTES = {
    "id:P239": ("Matched by the ICAO code (Wikidata P239).", "Dopasowane po kodzie ICAO (Wikidata P239)."),
    "id:P757": ("Matched by the UNESCO World Heritage number (Wikidata P757).",
                "Dopasowane po numerze Światowego Dziedzictwa UNESCO (Wikidata P757)."),
    "name": ("One Wikidata item of the right class with the same name, {d} km from the point.",
             "Jeden obiekt Wikidata właściwej klasy o tej samej nazwie, {d} km od punktu."),
    "name_only": ("Matched by name alone; Wikidata coordinates are not used for military objects.",
                  "Dopasowane tylko po nazwie; współrzędnych z Wikidata nie używamy dla obiektów wojskowych."),
    "override": ("Proposed by a language model, checked by a second model and recorded in the overrides file.",
                 "Zaproponowane przez model językowy, sprawdzone przez drugi model i zapisane w pliku nadpisań."),
    "override_none": ("Proposed by a language model and checked by a second model: no Wikidata item fits.",
                      "Zaproponowane przez model językowy i sprawdzone przez drugi model: żaden obiekt Wikidata nie pasuje."),
    "queued": ("Candidates exist but none is certain, so there is no link.", "Są kandydaci, ale żaden nie jest pewny, więc bez linku."),
    "nothing": ("No Wikidata item of this class near the point.", "Brak obiektu Wikidata tej klasy w pobliżu punktu."),
}


def result(method: str, qid=None, distance=None, note=None) -> dict:
    return {"method": method, "qid": qid, "distance_km": distance, "note": note[0] if note else None, "note_pl": note[1] if note else None}


def candidate_rows(p: dict, wiki: Wiki) -> list[dict]:
    c, military = p["category"], p["category"] == "military_airfield"
    radius = RADIUS_KM.get(c)
    rows = []
    for cand in wiki.candidates(c):
        d = None
        if military:
            if not name_matches(p["m"].get("names", []), cand):
                continue
        elif radius is not None and p["lon"] is not None and cand.get("lon") is not None:
            d = haversine_km(p["lon"], p["lat"], cand["lon"], cand["lat"])
            if d > radius:
                continue
        else:
            continue
        row = {"qid": cand["qid"], "label_pl": cand.get("label_pl"), "label_en": cand.get("label_en"),
               "description": cand.get("description"), "class": cand.get("class"),
               "distance_km": round(d, 2) if d is not None else None, "name_match": name_matches(p["m"].get("names", []), cand)}
        lead = wiki.leads.get("pl", {}).get(cand.get("plwiki") or "") or wiki.leads.get("en", {}).get(cand.get("enwiki") or "")
        if lead:
            row["first_sentence"] = lead.get("first_sentence")
        rows.append(row)
    rows.sort(key=lambda r: (not r["name_match"], r["distance_km"] if r["distance_km"] is not None else 0, r["qid"]))
    return rows[:MAX_CANDIDATES]


def match_place(p: dict, wiki: Wiki | None, overrides: dict) -> tuple[dict, list[dict]]:
    pid, c = p["id"], p["category"]
    ov = overrides.get(pid)
    if ov is not None:
        if p["m"].get("assigned"):
            raise ValueError(f"{pid}: a training ground whose name was assigned by position never has a link")
        return (result("override", ov["qid"], None, NOTES["override"]) if ov["qid"]
                else result("none", None, None, NOTES["override_none"])), []
    if not CATEGORY[c][4] or p["m"].get("assigned"):
        return result("not_attempted"), []
    if wiki is None:
        return result("not_attempted"), []
    for prop, key, method in (("P239", p["m"].get("icao"), "id:P239"), ("P757", p["m"].get("whc"), "id:P757")):
        qids = wiki.qids_for(prop, key) if key else []
        if len(qids) == 1:
            return result(method, qids[0], None, NOTES[method]), []
        if qids:
            rows = [{"qid": q, "label_pl": wiki.items[q].get("label_pl"), "label_en": wiki.items[q].get("label_en"),
                     "description": wiki.items[q].get("description"), "class": wiki.items[q].get("class"), "distance_km": None,
                     "name_match": True} for q in qids[:MAX_CANDIDATES] if q in wiki.items]
            return result("none", None, None, NOTES["queued"]), rows
    military = c == "military_airfield"
    radius = RADIUS_KM.get(c)
    hits = []
    for cand in wiki.candidates(c):
        rank = name_rank(p["m"].get("names", []), cand)
        if not rank:
            continue
        if military:
            hits.append((rank, cand, None))
        elif radius is not None and p["lon"] is not None and cand.get("lon") is not None:
            d = haversine_km(p["lon"], p["lat"], cand["lon"], cand["lat"])
            if d <= radius:
                hits.append((rank, cand, d))
    exact = [h for h in hits if h[0] == 2]
    hits = [(c_, d_) for _, c_, d_ in (exact if len(exact) == 1 else hits)]
    if len(hits) == 1:
        cand, d = hits[0]
        if military:
            return result("class_name_distance", cand["qid"], None, NOTES["name_only"]), []
        return result("class_name_distance", cand["qid"], round(d, 2),
                      (NOTES["name"][0].format(d=dec_en(d)), NOTES["name"][1].format(d=dec_pl(d)))), []
    rows = candidate_rows(p, wiki)
    return (result("none", None, None, NOTES["queued"]), rows) if rows else (result("none", None, None, NOTES["nothing"]), [])


def links_of(qid: str | None, wiki: Wiki | None) -> dict:
    cand = wiki.items.get(qid) if wiki and qid else None
    return {"qid": qid, "wiki_pl": cand.get("plwiki") if cand else None, "wiki_en": cand.get("enwiki") if cand else None,
            "website": website(cand.get("p856")) if cand else None}


NO_LINKS = {"qid": None, "wiki_pl": None, "wiki_en": None, "website": None}


def quote_text(lang: str, title: str, lead: dict | None) -> tuple[dict | None, str | None]:
    if not lead or not (lead.get("first_sentence") or "").strip():
        return None, "no lead text"
    text = " ".join(lead["first_sentence"].split())
    if len(text) < MIN_QUOTE_CHARS:
        return None, "stub"
    if re.match(r"^(Lista|List of|Seznam)\b", title):
        return None, "list"
    if lead.get("cut") == "paragraph":
        return None, "paragraph"
    if lead.get("disambiguation"):
        return None, "disambiguation"
    if lead.get("redirect"):
        return None, "redirect"
    revid = lead["revid"]
    url = f"https://{lang}.wikipedia.org/w/index.php?title={quote(title.replace(' ', '_'), safe='')}&oldid={revid}"
    return {"title": title, "oldid": revid, "text": text, "url": url}, None


REJECT_NOTES = {"title": ("is about something else (its title shares no word with the name)", "dotyczy czegoś innego (tytuł nie ma wspólnego słowa z nazwą)"),
                "paragraph": ("is a whole paragraph", "to cały akapit"), "disambiguation": ("is a disambiguation page", "jest stroną ujednoznaczniającą"),
                "redirect": ("is a redirect to another article, which a person has to check", "jest przekierowaniem do innego artykułu, który trzeba sprawdzić"),
                "stub": ("is a stub", "jest zalążkiem"), "list": ("is a list", "jest listą"),
                "no lead text": ("was not available", "jest niedostępne")}


def candidate_rows_for(qid: str, wiki: Wiki) -> list[dict]:
    c = wiki.items.get(qid) or {}
    lead = wiki.leads.get("pl", {}).get(c.get("plwiki") or "") or {}
    return [{"qid": qid, "label_pl": c.get("label_pl"), "label_en": c.get("label_en"), "description": c.get("description"),
             "class": c.get("class"), "distance_km": None, "name_match": True, "first_sentence": lead.get("first_sentence")}]


def build_quotes(places: list[dict], wiki: Wiki | None, queue: list[dict] | None = None) -> dict:
    quotes = {}
    for p in places:
        m, links = p["match"], p["links"]
        if wiki is None or not links["qid"] or m["method"] in ("none", "not_attempted"):
            continue
        entry = {}
        for lang, title in (("pl", links["wiki_pl"]), ("en", links["wiki_en"])):
            if not title:
                continue
            q, why = quote_text(lang, title, wiki.leads.get(lang, {}).get(title))
            item = wiki.items.get(links["qid"]) or {}
            if (m["method"] == "class_name_distance" or m["method"] == "override" and p["category"] != "military_airfield") and not (
                    tokens(title) & (tokens(p["name"]) | tokens(item.get("label_pl")) | tokens(item.get("label_en")))):
                q, why = None, "title"
            if why in ("redirect", "title"):
                links[f"wiki_{lang}"] = None
                if queue is not None and m["method"] != "override":
                    queue.append({"place_id": p["id"], "name": p["name"], "category": p["category"], "gmina_name": p["gmina_name"],
                                  "text": p["text"], "reason": f"{lang} article {title!r} " + ("redirects to " + repr(wiki.leads[lang][title]["redirect"]) if why == "redirect"
                                                                         else "shares no word with the name"), "candidates": candidate_rows_for(p["links"]["qid"], wiki)})
            if q:
                entry[lang] = q
            elif wiki.leads.get(lang):
                en, pl = REJECT_NOTES[why]
                m["note"] = f"{m['note'] or ''} No {lang.upper()} quotation: the article's first sentence {en}.".strip()
                m["note_pl"] = f"{m['note_pl'] or ''} Brak cytatu {lang.upper()}: pierwsze zdanie artykułu {pl}.".strip()
        if entry:
            quotes[p["id"]] = entry
    return quotes


def source_ids(places: list[dict], linked: bool) -> list[str]:
    ids = {"pl_prg"} | {POINT_SOURCE[p["category"]] for p in places} | {f["source"] for p in places for f in p["figures"]}
    return sorted(ids | ({"wikidata"} if linked else set()))


POINT_SOURCE = {"airport": "ourairports", "port": "gisco_ports", "coal_plant": "jrc_ppdb", "gas_plant": "jrc_ppdb", "hydro": "pl_ure_oze",
                "pumped_storage": "jrc_ppdb", "wind": "pl_ure_oze", "solar": "pl_ure_oze", "coal": "pl_midas", "lignite": "pl_midas",
                "copper": "pl_midas", "salt": "pl_midas", "oil": "pl_midas", "gas": "pl_midas", "national_park": "pl_parki",
                "research_university": "idub", "unesco": "unesco", "memorial": "unesco", "technical_monument": "nid",
                "monument_1994": "nid", "garrison": "pl_mon_garrisons", "military_airfield": "mon_dane", "landing_site": "mon_dane",
                "wot_unit": "mon_dane", "range": "pl_bdoo_kupw", "landmark": "wikidata", "venue": "wikidata"}


def finish(raw: list[dict], gminas: Gminas, wiki: Wiki | None, overrides: dict) -> tuple[list[dict], list[dict], dict]:
    known = {p["id"] for p in raw}
    stale = sorted(set(overrides) - known)
    if stale:
        raise ValueError(f"places_overrides.tsv names places that do not exist: {stale[:5]}")
    out, queue = [], []
    stats = Counter()
    for p in raw:
        snap = None
        if p["gmina_geoid"]:
            g = gminas.by_geoid[p["gmina_geoid"]]
        elif p["lon"] is not None:
            g, snap = gminas.locate(p["lon"], p["lat"])
        else:
            g = None
        text, text_pl, figures = describe(p)
        res, cands = match_place(p, wiki, overrides)
        if p.get("note"):
            res["note"], res["note_pl"] = p["note"]
        links = links_of(res["qid"], wiki) if res["method"] in ("override", "class_name_distance") or res["method"].startswith("id:") \
            else dict(NO_LINKS)
        rec = {"id": p["id"], "category": p["category"], "layer": p["layer"], "ref": p["ref"], "name": p["name"]}
        if p.get("name_pl"):
            rec["name_pl"] = p["name_pl"]
        state = gminas.abbr.get(g["state_fips"], p["state"]) if g else p["state"]
        rec.update({"x": p["x"], "y": p["y"], "cell": p["cell"], "gmina": g["geoid"] if g else None,
                    "gmina_name": g["name"] if g else None, "powiat": g["powiat"] if g else None,
                    "city": g["powiat"] if g else None, "state": state, "point": p["point"]})
        if snap is not None:
            rec["gmina_snap_km"] = snap
            stats["snapped"] += 1
        if g is None:
            stats["no_gmina"] += 1
        elif state != p["state"]:
            stats["state_differs"] += 1
        rec.update({"text": text, "text_pl": text_pl, "figures": figures, "links": links, "match": res})
        out.append(rec)
        if cands:
            queue.append({"place_id": p["id"], "name": p["name"], "category": p["category"], "gmina_name": rec["gmina_name"],
                          "text": text, "candidates": cands})
        stats[res["method"].split(":")[0]] += 1
    return out, queue, stats


def add_landmarks(places: list[dict], raw: list[dict], gminas: "Gminas", wiki: Wiki | None, loc: "Locator") -> dict | None:
    cands = load_landmark_candidates()
    if cands is None:
        return None
    point = {p["id"]: (p["lon"], p["lat"]) for p in raw}
    wonders = [{**p, "lon": point[p["id"]][0], "lat": point[p["id"]][1]} for p in places if p["category"] in WONDER_CATEGORIES]
    lengths = {**{t: r.get("length") for t, r in (wiki.leads.get("pl", {}) if wiki else {}).items()}, **(wiki.lengths if wiki else {})}
    state_of = gminas.abbr
    stats = Counter()
    memorials = [{**p, "lon": point[p["id"]][0], "lat": point[p["id"]][1],
                  "qids": wiki.qids_for("P757", str(p["ref"]).split("-")[-1]) if wiki else []} for p in places if p["category"] == "memorial"]
    kinds = WONDER_CATEGORIES + ("airport", "port", "research_university", "national_park", "coal_plant", "gas_plant", "hydro",
                                 "pumped_storage")
    raw_by = {p["id"]: p for p in raw}
    known = [{"links": p["links"], "lon": point[p["id"]][0], "lat": point[p["id"]][1], "names": raw_by[p["id"]]["m"].get("names", [])}
             for p in places if p["category"] in kinds]
    chosen = select_landmarks(cands, wonders, gminas, lengths, stats, memorials, known, wiki.leads.get("pl", {}) if wiki else {})
    print(f"    landmarks: {len(cands)} candidates, {stats['not_a_building']} not buildings, {stats['memorial']} memorial or martyrdom, {stats['same_as_a_place']} already a place, "
          f"{stats['powiat_differs']} with a powiat other than the PRG one, {sum(len(v) for v in chosen.values())} chosen")
    ids: dict[str, list[str]] = defaultdict(list)
    for w in wonders:
        if w["powiat"]:
            ids[w["powiat"]].append(w["id"])
    for powiat, rows in chosen.items():
        for c, g in rows:
            rec = landmark_place(c, g, loc, state_of)
            if rec:
                places.append(rec)
                ids[powiat].append(rec["id"])
    places[:] = order(places)
    return {k: v[:LANDMARK_SLOTS] for k, v in sorted(ids.items())}


def category_rows(places: list[dict]) -> list[dict]:
    n = Counter(p["category"] for p in places)
    return [{"id": i, "group": g, "name": en, "name_pl": pl, "linked": linked, "count": n[i]} for i, g, en, pl, linked, _ in CATEGORIES]


def order(places: list[dict]) -> list[dict]:
    rank = {c[0]: i for i, c in enumerate(CATEGORIES)}
    return sorted(places, key=lambda p: rank[p["category"]])


def make_doc(places: list[dict], wiki: Wiki | None, income: tuple[dict, dict] | None = None,
             landmarks: dict[str, list[str]] | None = None, clubs: tuple[dict, list] | None = None) -> dict:
    doc = {
        "version": 1,
        "vintage": {"links": wiki.vintage if wiki else None,
                    "power": f"JRC-PPDB-OPEN {JRC_YEAR}; URE Mapa OZE {date_pl(URE_DATE)}"},
        "sources": source_ids(places, wiki is not None),
        "rules": {k: v[0] for k, v in TEXTS.items()}, "rules_pl": {k: v[1] for k, v in TEXTS.items()},
        "groups": [{"id": i, "name": en, "name_pl": pl} for i, en, pl in GROUPS],
        "categories": category_rows(places),
        "places": places,
    }
    if landmarks is not None:
        doc["rules"]["landmarks"], doc["rules_pl"]["landmarks"] = LANDMARK_RULE
        doc["landmarks"] = landmarks
    if clubs is not None:
        rows, leagues = clubs
        doc["rules"]["clubs"], doc["rules_pl"]["clubs"] = CLUB_RULE
        doc["leagues"], doc["clubs"] = leagues, rows
        doc["sources"] = sorted(set(doc["sources"]) | {lg["source"] for lg in leagues})
    if income:
        gminas, info = income
        doc["sources"] = sorted(set(doc["sources"]) | set(info["sources"]))
        doc["rules"]["gmina_income"], doc["rules_pl"]["gmina_income"] = income_rules(info)
        doc["gmina_income"], doc["gminas"] = info, gminas
    return doc


def make_wiki_doc(quotes: dict, wiki: Wiki | None) -> dict:
    return {
        "version": 1, "vintage": wiki.wiki_vintage if wiki else None, "sources": ["wikipedia"],
        "license": "CC BY-SA 4.0", "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "share_alike": WIKI_TEXTS["share_alike"][0], "share_alike_pl": WIKI_TEXTS["share_alike"][1],
        "authors": "authors: the article's contributors", "authors_pl": "autorzy: współtwórcy artykułu",
        "rule": WIKI_TEXTS["rule"][0], "rule_pl": WIKI_TEXTS["rule"][1], "quotes": quotes,
    }


def write_json(name: str, doc: dict) -> None:
    text = json.dumps(doc, separators=(",", ":"), allow_nan=False, ensure_ascii=False)
    atomic_write_text(WEB_DATA / name, text)
    print(f"    → web/data/{name} ({len(text.encode('utf-8')) / 1e3:.0f} kB)")


def build() -> None:
    world = json.loads((WEB_DATA / "world.json").read_text())
    proj = MapProjection(**world["projection"])
    prg = load_interim("pl_prg")
    gminas = Gminas(prg["counties"], world["states"])
    names = {c["geoid"]: c["name"] for c in prg["counties"]}
    index, _ = load_gminas()
    web = {n: json.loads((WEB_DATA / f"{n}.json").read_text()) for n in ("infrastructure", "resources", "wonders", "military")}
    farms, hydro = ure_sums(load_interim("pl_ure_oze"), index, names)
    res_places, loose = collect_resources(web["resources"], jrc_sites(load_interim("jrc_ppdb")["units"]), farms, hydro, names, proj)
    raw = (collect_transport(web["infrastructure"], load_interim("ourairports"), load_interim("gisco_ports"))
           + res_places
           + collect_wonders(web["wonders"], load_interim("idub"), load_interim("nid"), load_interim("unesco"), proj)
           + collect_military(web["military"], proj))
    raw = order(raw)
    wiki = Wiki.from_interims()
    places, queue, stats = finish(raw, gminas, wiki, read_overrides())
    landmarks = add_landmarks(places, raw, gminas, wiki, Locator(world))
    clubs = add_clubs(places, gminas, Locator(world), towns=load_interim("pl_towns")["towns"])
    quotes = build_quotes(places, wiki, queue)
    income = None
    if (RAW / "pl_mf_jst" / pl_mf_jst.INCOME[0]).exists():
        income = income_block(read_gmina_income(), prg["counties"], {p["gmina"] for p in places if p["gmina"]})
    else:
        print("    ! rb27s_2025.zip is not in data/raw/pl_mf_jst: no gmina income block")
    write_json("places.json", make_doc(places, wiki, income, landmarks, clubs))
    write_json("places_wiki.json", make_wiki_doc(quotes, wiki))
    if wiki is not None:
        titles = {lang: sorted({p["links"][f"wiki_{lang}"] for p in places if p["links"][f"wiki_{lang}"]}) for lang in ("pl", "en")}
        atomic_write_text(TITLES, json.dumps(titles, ensure_ascii=False, indent=1))
        gone = {lang: [t for t in titles[lang] if t not in wiki.leads.get(lang, {})] for lang in titles}
        if any(gone.values()):
            print(f"    ! titles missing from the wikipedia interim (pl {len(gone['pl'])}, en {len(gone['en'])}): "
                  f"{(gone['pl'] + gone['en'])[:4]}")
    atomic_write_text(QUEUE, json.dumps({"made": date.today().isoformat(), "places": queue}, ensure_ascii=False, indent=1))
    print(f"    {len(places)} places; gmina: {stats['no_gmina']} without, {stats['snapped']} snapped; state differs from the layer: "
          f"{stats['state_differs']}")
    print("    links: " + ", ".join(f"{k} {v}" for k, v in sorted(stats.items()) if k in ("id", "class_name_distance", "override", "none", "not_attempted"))
          + f"; queued {len(queue)}; quotations {len(quotes)}")
    if loose:
        print(f"    ! {len(loose)} resource items without a point source (inverted from map km): {loose[:5]}")


def check_landmarks(doc: dict) -> list[tuple[str, str]]:
    if "landmarks" not in doc:
        return [("NOTE", "places.json: no landmarks yet (no wikidata_landmarks interim was read)")]
    by = {p["id"]: p for p in doc["places"]}
    bad = []
    for powiat, ids in doc["landmarks"].items():
        if not 1 <= len(ids) <= LANDMARK_SLOTS:
            bad.append(f"{powiat}: {len(ids)} entries")
        kinds = [by[i]["category"] == "landmark" if i in by else None for i in ids]
        if None in kinds or kinds != sorted(kinds):
            bad.append(f"{powiat}: unknown id or a landmark before a wonder")
        for i in ids:
            if i in by and (by[i]["powiat"] != powiat or by[i]["category"] not in WONDER_CATEGORIES + ("landmark",)):
                bad.append(f"{i} in powiat {powiat}")
    for p in doc["places"]:
        if p["category"] == "landmark" and p["id"] not in doc["landmarks"].get(p["powiat"], []):
            bad.append(f"{p['id']} is in no landmarks list")
    if "landmarks" not in doc["rules"] or not doc["rules_pl"].get("landmarks"):
        bad.append("rules.landmarks")
    n = sum(1 for p in doc["places"] if p["category"] == "landmark")
    return [("FAIL", f"places.json landmarks: {len(bad)} problems, e.g. {bad[:3]}")] if bad else \
           [("PASS", f"places.json landmarks: {n} landmark buildings, {len(doc['landmarks'])} powiats")]


def check_income(doc: dict) -> list[tuple[str, str]]:
    if "gminas" not in doc and "gmina_income" not in doc:
        return [("NOTE", "places.json: no gmina income block yet")]
    bad = []
    info, gminas = doc.get("gmina_income"), doc.get("gminas")
    if not isinstance(info, dict) or not isinstance(gminas, dict):
        return [("FAIL", "places.json: gmina_income and gminas go together")]
    th = info["thresholds"]
    for k in ("year", "sources", "count", "median_property_tax_share", "median_mining_fee_share", "paragraphs"):
        if k not in info:
            bad.append(f"gmina_income lacks {k}")
    for k, v in info.get("paragraphs", {}).items():
        if not (v.get("name") and v.get("name_pl")):
            bad.append(f"paragraph {k} lacks a name")
    for k in ("gmina_income",):
        if not (doc["rules"].get(k, "").strip() and doc["rules_pl"].get(k, "").strip()):
            bad.append(f"rules.{k} lacks text or rules_pl")
    for g, v in gminas.items():
        if not re.fullmatch(r"\d{7}", g) or v["powiat"] != g[:4]:
            bad.append(f"gminas.{g}: key")
        for key, flag, limit in (("property_tax_share", "show_property_tax", th["property_tax_share"]),
                                 ("mining_fee_share", "show_mining_fee", th["mining_fee_share"])):
            sh = v[key]
            if sh is not None and not 0 <= sh <= 1:
                bad.append(f"gminas.{g}.{key} {sh}")
            if bool(v[flag]) != (sh is not None and sh >= limit):
                bad.append(f"gminas.{g}.{flag} does not follow the threshold")
        if not v["revenue"] or v["revenue"] <= 0:
            bad.append(f"gminas.{g}: revenue")
    have = {p["gmina"] for p in doc["places"] if p["gmina"]}
    if have - set(gminas):
        bad.append(f"{len(have - set(gminas))} gminas with a place have no income entry")
    if bad:
        return [("FAIL", f"places.json gmina income: {len(bad)} problems, e.g. {bad[:3]}")]
    return [("PASS", f"places.json gmina income: {len(gminas)} gminas, median property-tax share {info['median_property_tax_share']:.1%}, "
                     f"shown {sum(v['show_property_tax'] for v in gminas.values())} (tax) and "
                     f"{sum(v['show_mining_fee'] for v in gminas.values())} (fee)")]


GENERATED_NAME = re.compile(r"^(Wind farms|Solar farms|Training ground)\b")


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / "places.json"
    if not path.exists():
        return [("NOTE", "places.json not built (run: build places --deps)")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    for k in ("version", "vintage", "sources", "rules", "rules_pl", "groups", "categories", "places"):
        if k not in doc:
            out.append(("FAIL", f"places.json lacks '{k}'"))
    if out:
        return out
    bad: list[str] = []

    def need(ok, what):
        if not ok:
            bad.append(what)

    def filled(v):
        return isinstance(v, str) and bool(v.strip())

    for k, v in doc["rules"].items():
        need(filled(v) and filled(doc["rules_pl"].get(k)), f"rules.{k} lacks text or rules_pl")
    need(set(doc["rules"]) == set(doc["rules_pl"]), "rules and rules_pl have different keys")
    groups = {g["id"] for g in doc["groups"]}
    for g in doc["groups"]:
        need(filled(g.get("name")) and filled(g.get("name_pl")), f"group {g.get('id')} lacks name_pl")
    cats = {c["id"]: c for c in doc["categories"]}
    for c in doc["categories"]:
        need(c["group"] in groups and filled(c.get("name")) and filled(c.get("name_pl")) and isinstance(c.get("linked"), bool),
             f"category {c['id']}")
    world = None
    if (web_dir / "world.json").exists():
        world = json.loads((web_dir / "world.json").read_text())
    size = world["grid"]["cols"] * world["grid"]["rows"] if world else None
    ids = [p["id"] for p in doc["places"]]
    need(len(set(ids)) == len(ids), f"{len(ids) - len(set(ids))} duplicate ids")
    per = Counter()
    linked = Counter()
    for p in doc["places"]:
        pid = p.get("id", "?")
        per[p["category"]] += 1
        need(p["category"] in cats and (p.get("layer") in ("hubs", "resources", "wonders", "forts")
                                      or p["category"] in ("landmark", "venue") and p.get("layer") is None), f"{pid}: category or layer")
        need(pid.startswith(p["category"] + ":"), f"{pid}: id does not start with its category")
        need(filled(p.get("name")) and ("name_pl" not in p or filled(p["name_pl"])), f"{pid}: name")
        need(not GENERATED_NAME.match(p.get("name") or "") or filled(p.get("name_pl")), f"{pid}: generated name without name_pl")
        need(filled(p.get("text")) and filled(p.get("text_pl")), f"{pid}: text or text_pl")
        need(p.get("gmina") is None or re.fullmatch(r"\d{7}", p["gmina"] or ""), f"{pid}: gmina {p.get('gmina')!r}")
        need((p.get("gmina") is None) == (p.get("powiat") is None) == (p.get("gmina_name") is None) == (p.get("city") is None),
             f"{pid}: gmina, gmina_name, powiat and city are null together")
        need(p.get("powiat") is None or (p["powiat"] == p["gmina"][:4] and p["city"] == p["powiat"]), f"{pid}: powiat is not the gmina's")
        need(p.get("point") in ("exact", "town", "area", "gmina_centre"), f"{pid}: point")
        need(isinstance(p.get("cell"), int) and (size is None or 0 <= p["cell"] < size), f"{pid}: cell")
        need("—" not in p.get("text", "") + p.get("text_pl", ""), f"{pid}: em dash in a text")
        for f in p["figures"]:
            need(filled(f.get("label")) and filled(f.get("label_pl")) and isinstance(f.get("value"), (int, float))
                 and not isinstance(f["value"], bool), f"{pid}: figure {f.get('key')}")
            need(f.get("source") in doc["sources"], f"{pid}: figure source {f.get('source')} not in sources")
        m, ln = p["match"], p["links"]
        need(m["method"] in ("id:P239", "id:P757", "id:P3424", "id:P115", "class_name_distance", "override", "none", "not_attempted"), f"{pid}: method")
        if m["method"] in ("none", "not_attempted"):
            need(not any(ln.values()), f"{pid}: links on a place with method {m['method']}")
        elif m["method"] != "override":
            need(ln["qid"] is not None, f"{pid}: method {m['method']} without a QID")
        need(not m["note"] or filled(m["note_pl"]), f"{pid}: match.note without note_pl")
        need(ln["website"] is None or re.match(r"^https?://", ln["website"]), f"{pid}: website")
        need(not (p["category"] == "military_airfield" and "lon" in p), f"{pid}: coordinates in a military place")
        if ln["qid"]:
            linked[p["category"]] += 1
    n_cat = sum(c["count"] for c in doc["categories"])
    need(n_cat == len(doc["places"]) and all(per[c] == cats[c]["count"] for c in cats), "category counts do not match the places")
    if bad:
        out.append(("FAIL", f"places.json: {len(bad)} problems, e.g. {bad[:3]}"))
    else:
        out.append(("PASS", f"places.json: {len(doc['places'])} places in {len([c for c in per if per[c]])} categories, "
                            f"{sum(1 for p in doc['places'] if p['gmina'])} with a gmina, ids unique"))
    out += check_income(doc)
    out += check_landmarks(doc)
    out += check_clubs(doc)
    wiki = None
    if (web_dir / "places_wiki.json").exists():
        wiki = json.loads((web_dir / "places_wiki.json").read_text(encoding="utf-8"))
        wprob = []
        for k in ("version", "vintage", "sources", "license", "license_url", "share_alike", "share_alike_pl", "authors", "authors_pl",
                  "rule", "rule_pl", "quotes"):
            if k not in wiki:
                wprob.append(f"lacks '{k}'")
        if not wprob:
            by = {p["id"]: p for p in doc["places"]}
            for pid, q in wiki["quotes"].items():
                if pid not in by or not by[pid]["links"]["qid"]:
                    wprob.append(f"{pid}: a quotation without a certain link")
                for lang, e in q.items():
                    if lang not in ("pl", "en") or not (filled(e.get("text")) and filled(e.get("title")) and "oldid=" in e.get("url", "")
                                                        and e.get("url", "").startswith(f"https://{lang}.wikipedia.org/")):
                        wprob.append(f"{pid}.{lang}: quotation shape")
        out.append(("FAIL", f"places_wiki.json: {len(wprob)} problems, e.g. {wprob[:3]}") if wprob else
                   ("PASS", f"places_wiki.json: {len(wiki['quotes'])} places quoted, {wiki['license']}"))
    else:
        out.append(("NOTE", "places_wiki.json not built"))
    if doc["vintage"].get("links") is None:
        out.append(("NOTE", "places.json: no Wikidata links yet (no wikidata interim was read)"))
    else:
        quoted = Counter()
        if wiki:
            by = {p["id"]: p["category"] for p in doc["places"]}
            for pid in wiki["quotes"]:
                quoted[by.get(pid)] += 1
        for cid, c in cats.items():
            if c["count"] and c["linked"]:
                out.append(("PASS", f"places.json {cid}: {linked[cid]}/{c['count']} linked, {quoted[cid]} quoted"))
    return out
