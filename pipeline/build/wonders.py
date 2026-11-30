from __future__ import annotations

import json
import math
import unicodedata
from pathlib import Path

from ..core.geo import Shape
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from .infrastructure import Locator

REQUIRES = ["pl_parki", "nid", "unesco", "idub", "cordis", "pot_frekwencja", "pl_prg", "world.json"]
PRODUCES = ["wonders.json"]

N_PARKS, N_UNIVERSITIES = 15, 10
UNESCO_RADIUS_KM = 2.5
FIRST_LIST = "1994-09-08"
MEMORIAL_WHC = 31
UNESCO_LICENSE = "CC BY-SA 4.0"
ORDER = ["national_park", "research_university", "unesco", "technical_monument", "monument_1994", "memorial"]
SOURCE_OF = {"national_park": "pl_parki", "research_university": "idub", "unesco": "unesco",
             "technical_monument": "nid", "monument_1994": "nid", "memorial": "unesco"}

TEXTS = {
    "cat.national_park.name": {"en": "National park", "pl": "Park narodowy"},
    "cat.national_park.description": {"en": "One of the 15 national parks with the most visitors in 2024.",
                                      "pl": "Jeden z 15 parków narodowych z największą liczbą odwiedzających w 2024 r."},
    "cat.research_university.name": {"en": "Research university", "pl": "Uczelnia badawcza"},
    "cat.research_university.description": {"en": "One of the 10 universities with the research-university status "
                                                  "from 2027.",
                                            "pl": "Jedna z 10 uczelni z ustawowym statusem uczelni badawczej od 2027 r. "
                                                  "(program Inicjatywa Doskonałości – Uczelnia Badawcza)."},
    "cat.unesco.name": {"en": "UNESCO World Heritage", "pl": "Światowe Dziedzictwo UNESCO"},
    "cat.unesco.description": {"en": "A property of the UNESCO World Heritage List in Poland.",
                               "pl": "Obiekt wpisany na Listę światowego dziedzictwa UNESCO w Polsce."},
    "cat.technical_monument.name": {"en": "Technical monument", "pl": "Zabytek techniki"},
    "cat.technical_monument.description": {"en": "A Historical Monument of the class 'technical monument' that is "
                                                 "not inside a UNESCO property.",
                                           "pl": "Pomnik Historii w klasie zabytek techniki, nieleżący w granicach obiektu "
                                                 "UNESCO."},
    "cat.monument_1994.name": {"en": "Historical Monument of 1994", "pl": "Pomnik Historii z listy 1994"},
    "cat.monument_1994.description": {"en": "A Historical Monument of the first list of 8 September 1994 that is "
                                            "not inside a UNESCO property.",
                                      "pl": "Pomnik Historii z pierwszej listy Pomników Historii z 8 września 1994 r., "
                                            "nieleżący w granicach obiektu UNESCO."},
    "cat.memorial.name": {"en": "Memorial site", "pl": "Miejsce pamięci"},
    "cat.memorial.description": {"en": "A memorial site on the UNESCO list. It has no rank and is not counted in any total.",
                                 "pl": "Miejsce pamięci wpisane na Listę światowego dziedzictwa UNESCO. Nie ma rangi "
                                       "i nie wchodzi do żadnej sumy."},
    "rule.national_park": {
        "en": "The {n} national parks with the most visitors in 2024 (GUS, 'Ochrona środowiska 2025', table 9(175), "
              "tourists in thousands, times 1,000). A count given in whole thousands only is marked as estimated: "
              "GUS repeats some round estimates of the park directorates. The outline is the GDOŚ park boundary without "
              "its buffer zone (otulina), simplified to about 200 m; the hexes whose centre lies inside it are the park's "
              "hexes (protected land). Rank 1 is the most visited.",
        "pl": "{n} parków narodowych z największą liczbą odwiedzających w 2024 r. (GUS, „Ochrona środowiska 2025”, tabela "
              "9(175), turyści w tysiącach, razy 1 000). Liczba podana tylko w pełnych tysiącach jest oznaczona jako "
              "szacunek: GUS powtarza niektóre zaokrąglone szacunki dyrekcji parków. Zarys to granica parku "
              "narodowego z GDOŚ bez otuliny, uproszczona do około 200 m; heksy, których środek leży wewnątrz, to heksy "
              "parku (teren chroniony). Miejsce 1 ma największą liczbę odwiedzających."},
    "rule.research_university": {
        "en": "The {n} universities that won the second IDUB edition ('Excellence Initiative - Research University'), as "
              "named in the Ministry of Science and Higher Education's announcement of the result of 5 Nov 2026 (status for "
              "2027-2032). Rank is by Horizon Europe: the net EU contribution of every project "
              "participation of the university, summed from the CORDIS open data of 5 Nov 2026 and matched by the "
              "university's PIC, in EUR, the one amount here that is not in PLN; the larger sum ranks higher and every "
              "project counts, whatever its status. It is a rough measure of research funds, not of the university's "
              "other funding. Position: head-office address from the RAD-on register through the GUGiK address geocoder "
              "(a neighbouring house number when the exact one is missing: marked as approximate).",
        "pl": "{n} uczelni, które wygrały drugą edycję IDUB („Inicjatywa Doskonałości – Uczelnia Badawcza”), tak jak "
              "wymienia je komunikat Ministerstwa Nauki i Szkolnictwa Wyższego o wyniku konkursu z 5 listopada 2026 r. "
              "(status na lata 2027–2032). Miejsce według Horyzontu Europa: wkładu netto UE ze "
              "wszystkich udziałów uczelni w projektach, zsumowanego z otwartych danych CORDIS z 5 listopada 2026 r. i "
              "dopasowanego po numerze PIC uczelni, w EUR, jedynej kwocie tutaj niepodanej w PLN; wyższa suma daje wyższe "
              "miejsce, a liczą się wszystkie projekty, bez względu na ich status. To przybliżona miara środków na badania, "
              "a nie innego finansowania uczelni. Pozycja: adres siedziby z rejestru RAD-on przez geokoder adresów GUGiK "
              "(sąsiedni numer domu, gdy dokładnego brak: oznaczone jako przybliżone)."},
    "rule.unesco": {
        "en": "Every UNESCO World Heritage property with Poland in its states ({total} in all), except Auschwitz-Birkenau, "
              "which is the memorial site. The marker stands on the property's most visited object when the POT report "
              "'Frekwencja w atrakcjach turystycznych w 2024 r.' (PDF) lists one: Wawel Royal Castle with its branches "
              "(3.18 million) for Kraków, which has no register entry of its own, the Royal Castle for Warsaw, Wieliczka, "
              "Malbork and the tserkva in Powroźnik. This is the weak point of the rule: Wawel is admitted by attendance "
              "from one PDF, so it is marked as hand-set. Other properties stand on a registered component: for a serial "
              "property the one among its components inside Poland (checked against the voivodeship boundaries) with the "
              "lowest sum of distances to the others, ties to the lowest component reference. Rank is by the visitors of "
              "the face object, properties without a figure last, then by UNESCO number.",
        "pl": "Każdy obiekt z Listy światowego dziedzictwa UNESCO, którego państwem-stroną jest Polska ({total} w sumie), "
              "z wyjątkiem Auschwitz-Birkenau, które jest miejscem pamięci. Znacznik stoi na najczęściej odwiedzanym "
              "obiekcie danego wpisu, jeśli raport POT „Frekwencja w atrakcjach turystycznych w 2024 r.” (PDF) taki podaje: "
              "Zamek Królewski na Wawelu wraz z oddziałami (3,18 mln) dla Krakowa, który nie ma własnego wpisu w rejestrze, "
              "Zamek Królewski w Warszawie, Wieliczka, Malbork i cerkiew w Powroźniku. To słaba strona reguły: Wawel przyjęto "
              "według frekwencji z jednego PDF-u, dlatego jest oznaczony jako ustawiony ręcznie. Pozostałe obiekty stoją na "
              "zarejestrowanym elemencie: przy wpisie seryjnym ten z jego elementów leżących w Polsce (sprawdzony wobec granic "
              "województw), który ma najmniejszą sumę odległości do pozostałych; przy remisie najniższe odniesienie elementu. "
              "Miejsce według liczby odwiedzających obiekt reprezentujący, wpisy bez liczby na końcu, potem według "
              "numeru UNESCO."},
    "rule.technical_monument": {
        "en": "Every Historical Monument (Pomnik Historii) of the class 'zabytek techniki' in the NID register, except those "
              "within {km} km of a UNESCO component in Poland (Wieliczka, Bochnia, Tarnowskie Góry). Parts of one "
              "monument are one entry at the mean of its parts. Rank is by date of entry, then by name.",
        "pl": "Każdy Pomnik Historii w klasie zabytek techniki z rejestru NID, z wyjątkiem leżących w promieniu {km} km od "
              "elementu obiektu UNESCO w Polsce (Wieliczka, Bochnia, Tarnowskie Góry). Części jednego pomnika to jeden wpis "
              "w średniej ich położeń. Miejsce według daty wpisu, potem według nazwy."},
    "rule.monument_1994": {
        "en": "The Historical Monuments entered on the first list of 8 September 1994 (NID register), except those within "
              "{km} km of a UNESCO component in Poland or listed by hand as part of a UNESCO property: Warsaw's "
              "'historic town with the Royal Route', which contains the Historic Centre of Warsaw but whose register "
              "point lies {warsaw_km} km from it. Rank is alphabetical by the name shown, Polish letters in dictionary order.",
        "pl": "Pomniki Historii wpisane na pierwszą listę z 8 września 1994 r. (rejestr NID), z wyjątkiem leżących w promieniu "
              "{km} km od elementu obiektu UNESCO w Polsce lub wskazanych ręcznie jako część obiektu UNESCO: "
              "„historycznego miasta z Traktem Królewskim” w Warszawie, który zawiera Historyczne Centrum Warszawy, ale jego "
              "punkt w rejestrze leży {warsaw_km} km od niego. Miejsce według alfabetycznej wyświetlanej nazwy, polskie litery w porządku słownikowym."},
    "rule.memorial": {
        "en": "Auschwitz-Birkenau (UNESCO 31) is listed under UNESCO but is a memorial site: it has no rank and is not "
              "counted in any total.",
        "pl": "Auschwitz-Birkenau (UNESCO 31) jest na Liście światowego dziedzictwa UNESCO, ale to miejsce pamięci: nie ma "
              "rangi i nie wchodzi do żadnej sumy."},
    "memorial.note": {
        "en": "A memorial site on the UNESCO list (inscribed 1979). No rank, not counted in any total.",
        "pl": "To miejsce pamięci na Liście światowego dziedzictwa UNESCO (wpis z 1979 r.). Bez rangi, nie wchodzi do żadnej sumy."},
    "krakow.note": {"en": "Face of the Kraków entry, chosen by attendance from the POT PDF: the register has no entry for "
                          "Wawel itself. Position set by this project.",
                    "pl": "Reprezentant wpisu Kraków, wybrany według frekwencji z PDF-u POT: rejestr nie ma osobnego wpisu dla "
                          "samego Wawelu. Położenie ustawione przez ten projekt."},
    "warsaw.note": {"en": "Face of the Warsaw entry, chosen by attendance from the POT PDF. Position set by this project.",
                    "pl": "Reprezentant wpisu Warszawa, wybrany według frekwencji z PDF-u POT. Położenie ustawione przez ten projekt."},
    "estimated.note": {"en": "Visitor count given by GUS in whole thousands only: a rounded estimate.",
                       "pl": "Liczba odwiedzających podana przez GUS tylko w pełnych tysiącach: zaokrąglony szacunek."},
    "approx.note": {"en": "Position from a neighbouring house number: the exact address is not in the geocoder.",
                    "pl": "Położenie z sąsiedniego numeru domu: dokładnego adresu nie ma w geokoderze."},
    "unesco.attribution": {"en": "UNESCO World Heritage Centre, World Heritage List (whc001), CC BY-SA 4.0",
                           "pl": "Centrum Światowego Dziedzictwa UNESCO, Lista światowego dziedzictwa (whc001), CC BY-SA 4.0"},
    "share_alike": {
        "en": "Data taken from the UNESCO World Heritage List are shared under CC BY-SA 4.0, and any version built "
              "from them keeps that licence (share-alike): the names, inscription years, categories and positions of the "
              "UNESCO entries and of the memorial site. Visitor counts, ranks and the other sources are not covered by this note.",
        "pl": "Dane wzięte z Listy światowego dziedzictwa UNESCO są udostępniane na licencji CC BY-SA 4.0, a każda "
              "wersja z nich zbudowana zachowuje tę licencję (share-alike): nazwy, lata wpisu, kategorie i położenia obiektów "
              "UNESCO oraz miejsca pamięci. Liczba odwiedzających, ranga i pozostałe źródła nie są objęte tą uwagą."},
}


def text(key: str, **fmt) -> tuple[str, str]:
    t = TEXTS[key]
    return t["en"].format(**fmt), (t["pl"].format(**fmt) if t["pl"] else "")


UNESCO_NAMES = {
    29: ("Kraków", "Kraków"), 30: ("Warszawa", "Warszawa"), 31: ("Auschwitz-Birkenau", "Auschwitz-Birkenau"),
    32: ("Wieliczka i Bochnia", "Wieliczka"), 33: ("Puszcza Białowieska", "Białowieża"), 564: ("Zamość", "Zamość"),
    835: ("Toruń", "Toruń"), 847: ("Malbork", "Malbork"), 905: ("Kalwaria Zebrzydowska", "Kalwaria"),
    1053: ("Drewniane kościoły południowej Małopolski", "Drewniane kościoły"),
    1054: ("Kościoły Pokoju w Jaworze i Świdnicy", "Kościoły Pokoju"), 1127: ("Park Mużakowski", "Park Mużakowski"),
    1133: ("Karpackie lasy bukowe", "Lasy bukowe"), 1165: ("Hala Stulecia we Wrocławiu", "Hala Stulecia"),
    1424: ("Drewniane cerkwie Karpat", "Cerkwie"), 1539: ("Tarnowskie Góry", "Tarnowskie Góry"),
    1599: ("Krzemionki", "Krzemionki"), 1715: ("Gdynia", "Gdynia"),
}
NID_SHORT = {
    "15484": "Stocznia Gdańska", "8570": "Kanał Augustowski", "12288": "Kanał Elbląski", "8429": "Młyn w Dusznikach",
    "8451": "Filtry Lindleya", "15183": "Radiostacja w Gliwicach", "15227": "Most w Ozimku", "15414": "Tężnie w Ciechocinku",
    "15479": "Bóbrka", "15690": "Kopalnie w Zabrzu",
    "8406": "Jasna Góra", "8445": "Frombork", "8452": "Gdańsk", "8442": "Gniezno", "8409": "Kazimierz Dolny",
    "8404": "Biskupin", "8436": "Wrocław", "8413": "Ostrów Lednicki",
}
INSIDE_UNESCO = {"8443": 30}
EHL_YEAR = {"15484": 2014}

FACE_BY_HAND = {
    29: ("wawel_total", "Zamek Królewski na Wawelu", 19.9355, 50.0540, "krakow.note"),
    30: ("royal_castle_warsaw", "Zamek Królewski w Warszawie", 21.0146, 52.2480, "warsaw.note"),
}
FACE_BY_COMPONENT = {
    31: (None, "31-001", "Państwowe Muzeum Auschwitz-Birkenau"),
    32: ("wieliczka", "32bis-001", "Kopalnia Soli Wieliczka"),
    847: ("malbork", None, "Muzeum Zamkowe w Malborku"),
    1424: ("powroznik", "1424-009", "Cerkiew w Powroźniku"),
}


def collate_key(name: str) -> str:
    s = unicodedata.normalize("NFKD", name.casefold().replace("ł", "l"))
    return "".join(c for c in s if not unicodedata.combining(c))


def haversine_km(lon1, lat1, lon2, lat2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


def inside_any(lon, lat, points, km) -> bool:
    return any(haversine_km(lon, lat, p[0], p[1]) <= km for p in points)


def medoid(points):
    return min(points, key=lambda p: (sum(haversine_km(p[1], p[2], q[1], q[2]) for q in points), p[0]))


def rank_by_visits(rows):
    return sorted(rows, key=lambda r: (r["visits"] is None, -(r["visits"] or 0), r["whc"]))


def markers_of(entries):
    order = {c: i for i, c in enumerate(ORDER)}
    cells: dict[int, list[dict]] = {}
    for e in sorted(entries, key=lambda e: order[e["category"]]):
        cells.setdefault(e["cell"], []).append(e)
    return [{"cell": c, "x": es[0]["x"], "y": es[0]["y"], "ids": [e["id"] for e in es],
             "badges": list(dict.fromkeys(e["category"] for e in es))} for c, es in cells.items()]


def slug(name: str) -> str:
    s = collate_key(name)
    return "".join(c if c.isalnum() else "-" for c in s).strip("-")


class Places:
    def __init__(self, world: dict, prg: dict):
        self.loc = Locator(world)
        self.spits = {sp["cell"] for sp in world["spits"]}
        self.grid, self.proj = self.loc.grid, self.loc.proj
        self.poland = [Shape([[tuple(p) for p in r] for r in s["rings"]]) for s in prg["states"]]

    def in_poland(self, lon, lat) -> bool:
        return any(s.contains(lon, lat) for s in self.poland)

    def place(self, lon, lat) -> dict:
        at = self.loc.place(lon, lat)
        if at is None:
            raise ValueError(f"no Polish land hex within reach of {lon}, {lat}")
        own = self.grid.cell_at(*self.proj(lon, lat))
        if own in self.spits and self.loc.owner[own] < 0:
            at["cell"] = own
        return at

    def park(self, rings_lonlat) -> tuple[dict, list[int], list[list[list[float]]]]:
        rings = [[self.proj(lon, lat) for lon, lat in r] for r in rings_lonlat]
        shape = Shape(rings)
        big = max(rings, key=lambda r: abs(_area(r)))
        cx, cy = _centroid(big)
        if not shape.contains(cx, cy):
            cx, cy = _inside_near(shape, big, cx, cy)
        lon, lat = self.proj.inverse(cx, cy)
        at = self.place(lon, lat)
        cells = [c for c in range(self.grid.size) if shape.contains(*self.grid.center(*self.grid.col_row(c)))
                 and self.loc.owner[c] >= 0]
        if at["cell"] not in cells:
            cells.append(at["cell"])
        outline = [[[round(x, 1), round(y, 1)] for x, y in r] for r in rings]
        return at, sorted(cells), outline


def _area(ring) -> float:
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1])) / 2


def _centroid(ring) -> tuple[float, float]:
    a = _area(ring)
    if abs(a) < 1e-9:
        return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)
    cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        c = x0 * y1 - x1 * y0
        cx, cy = cx + (x0 + x1) * c, cy + (y0 + y1) * c
    return cx / (6 * a), cy / (6 * a)


def _inside_near(shape: Shape, ring, cx, cy, step=0.5):
    x0, y0, x1, y1 = shape.bbox
    best, best_d = None, float("inf")
    y = y0
    while y <= y1:
        x = x0
        while x <= x1:
            d = (x - cx) ** 2 + (y - cy) ** 2
            if d < best_d and shape.contains(x, y):
                best, best_d = (x, y), d
            x += step
        y += step
    return best or ring[0]


def parks(places: Places, data: dict) -> list[dict]:
    rows = sorted((p for p in data["parks"].items() if p[1]["visits"] is not None), key=lambda t: -t[1]["visits"])[:N_PARKS]
    out = []
    for rank, (gus, p) in enumerate(rows, 1):
        at, cells, outline = places.park(p["rings"])
        name = p["name"].replace(" z siedzibą w Zawoi", "")
        note = text("estimated.note") if p["visits_estimated"] else (None, None)
        out.append({"id": f"national_park-{slug(gus)}", "name": name, "short": gus, "category": "national_park",
                    "rule": "national_park", "source_id": "pl_parki", "rank": rank,
                    "metrics": {"visits": p["visits"], "year": 2024, "visits_estimated": p["visits_estimated"],
                                "area_km2": p["area_km2"]},
                    **at, "cells": cells, "outline": outline, "curated": False, "note": note[0], "note_pl": note[1]})
    return out


def universities(places: Places, idub: dict, cordis: dict) -> list[dict]:
    sums = cordis["universities"]
    rows = sorted(idub["universities"], key=lambda u: -sums[u["id"]]["net_ec_eur"])
    if len(rows) != N_UNIVERSITIES:
        raise ValueError(f"{len(rows)} universities, expected {N_UNIVERSITIES}")
    out = []
    for rank, u in enumerate(rows, 1):
        at = places.place(u["lon"], u["lat"])
        note = text("approx.note") if u["approx"] else (None, None)
        out.append({"id": f"research_university-{u['id']}", "name": u["name"], "short": u["short"],
                    "category": "research_university", "rule": "research_university", "source_id": "idub", "rank": rank,
                    "metrics": {"project_funds": round(sums[u["id"]]["net_ec_eur"]), "currency": "EUR", "year": 2026,
                                "students": None},
                    **at, "cells": None, "outline": None, "curated": False, "note": note[0], "note_pl": note[1]})
    return out


def unesco_entries(places: Places, props: list[dict], pot: dict) -> tuple[list[dict], list[dict]]:
    rows = []
    for p in props:
        whc = p["whc_id"]
        comps = [(c["ref"], c["lon"], c["lat"]) for c in p["components"]]
        polish = [c for c in comps if places.in_poland(c[1], c[2])] or comps
        name, short = UNESCO_NAMES[whc]
        row = {"whc": whc, "name": name, "short": short, "inscribed": p["inscribed"], "visits": None, "face_object": None,
               "face_basis": "register", "note": (None, None), "curated": False}
        if whc in FACE_BY_HAND:
            key, obj, lon, lat, note_key = FACE_BY_HAND[whc]
            row.update(lon=lon, lat=lat, face_object=obj, visits=pot[key]["visits"], face_basis="pot",
                       note=text(note_key), curated=(whc == 29))
        elif whc in FACE_BY_COMPONENT:
            key, ref, obj = FACE_BY_COMPONENT[whc]
            ref_pt = next((c for c in polish if c[0] == ref), polish[0] if ref is None else None)
            if ref_pt is None:
                raise ValueError(f"component {ref} of UNESCO {whc} not found")
            row.update(lon=ref_pt[1], lat=ref_pt[2], face_object=obj, visits=pot[key]["visits"] if key else None,
                       face_basis="pot" if key else "register")
        else:
            m = medoid(polish)
            row.update(lon=m[1], lat=m[2])
        rows.append(row)
    memorial = [r for r in rows if r["whc"] == MEMORIAL_WHC][0]
    ranked = rank_by_visits([r for r in rows if r["whc"] != MEMORIAL_WHC])
    out = []
    for rank, r in enumerate(ranked, 1):
        out.append(_unesco_entry(places, r, "unesco", rank))
    mem = _unesco_entry(places, memorial, "memorial", None)
    mem["metrics"] = {"whc_id": MEMORIAL_WHC}
    mem["note"], mem["note_pl"] = text("memorial.note")
    return out, [mem]


def _unesco_entry(places: Places, r: dict, category: str, rank) -> dict:
    at = places.place(r["lon"], r["lat"])
    attr = text("unesco.attribution")
    return {"id": f"{category}-{r['whc']}", "name": r["name"], "short": r["short"], "category": category, "rule": category,
            "source_id": "unesco", "rank": rank,
            "metrics": {"whc_id": r["whc"], "inscribed": r["inscribed"], "visits": r["visits"],
                        "visits_year": 2024 if r["visits"] is not None else None, "face_object": r["face_object"],
                        "face_basis": r["face_basis"]},
            **at, "cells": None, "outline": None, "curated": r["curated"], "note": r["note"][0], "note_pl": r["note"][1],
            "license": UNESCO_LICENSE, "attribution": attr[0], "attribution_pl": attr[1]}


def _nid_entries(places: Places, monuments: list[dict], category: str) -> list[dict]:
    out = []
    for m in monuments:
        at = places.place(m["lon"], m["lat"])
        out.append({"id": f"{category}-{m['id']}", "name": m["name"], "short": NID_SHORT[m["id"]], "category": category,
                    "rule": category, "source_id": "nid", "rank": None,
                    "metrics": {"nid_id": m["id"], "entered": m["entered"], "ehl_year": EHL_YEAR.get(m["id"])},
                    **at, "cells": None, "outline": None, "curated": False, "note": None, "note_pl": ""})
    return out


def nid_rules(places: Places, nid: dict, unesco: list[dict]):
    pts = [(c["lon"], c["lat"]) for p in unesco for c in p["components"] if places.in_poland(c["lon"], c["lat"])]
    inside = {}
    for m in nid["monuments"]:
        if m["lon"] is None:
            continue
        if inside_any(m["lon"], m["lat"], pts, UNESCO_RADIUS_KM) or m["id"] in INSIDE_UNESCO:
            inside[m["id"]] = m["name"]
    tech = [m for m in nid["monuments"] if m["class"] == "zabytek techniki" and m["id"] not in inside]
    first = [m for m in nid["monuments"] if m["entered"] == FIRST_LIST and m["id"] not in inside]
    tech.sort(key=lambda m: (m["entered"] or "9999", collate_key(m["name"])))
    first.sort(key=lambda m: collate_key(m["name"]))
    t_entries = _nid_entries(places, tech, "technical_monument")
    f_entries = _nid_entries(places, first, "monument_1994")
    for entries in (t_entries, f_entries):
        for rank, e in enumerate(entries, 1):
            e["rank"] = rank
    return t_entries, f_entries, inside


def _pl(s: str) -> str:
    return s or ""


def build() -> None:
    world = json.loads((WEB_DATA / "world.json").read_text())
    places = Places(world, load_interim("pl_prg"))
    pk, nid, unesco, idub, cordis, pot = (load_interim(n) for n in ("pl_parki", "nid", "unesco", "idub", "cordis", "pot_frekwencja"))

    e_parks = parks(places, pk)
    e_univ = universities(places, idub, cordis)
    e_unesco, e_memorial = unesco_entries(places, unesco["properties"], pot["rows"])
    e_tech, e_first, inside = nid_rules(places, nid, unesco["properties"])
    entries = e_parks + e_univ + e_unesco + e_tech + e_first + e_memorial
    for e in entries:
        e["note_pl"] = e["note_pl"] or ""
    markers = markers_of(entries)

    warsaw_km = None
    for m in nid["monuments"]:
        if m["id"] in INSIDE_UNESCO:
            c = next(c for p in unesco["properties"] if p["whc_id"] == INSIDE_UNESCO[m["id"]] for c in p["components"])
            warsaw_km = round(haversine_km(m["lon"], m["lat"], c["lon"], c["lat"]), 1)
    counts = {"national_park": len(e_parks), "research_university": len(e_univ), "unesco": len(e_unesco),
              "technical_monument": len(e_tech), "monument_1994": len(e_first), "memorial": len(e_memorial)}
    fmt = {"national_park": {"n": N_PARKS}, "research_university": {"n": N_UNIVERSITIES},
           "unesco": {"total": len(unesco["properties"])}, "technical_monument": {"km": UNESCO_RADIUS_KM},
           "monument_1994": {"km": UNESCO_RADIUS_KM, "warsaw_km": warsaw_km}, "memorial": {}}
    categories, rules = [], []
    for c in ORDER:
        name, name_pl = text(f"cat.{c}.name")
        desc, desc_pl = text(f"cat.{c}.description")
        categories.append({"id": c, "name": name, "name_pl": name_pl, "description": desc, "description_pl": desc_pl,
                           "wonder": c != "memorial"})
        t, t_pl = text(f"rule.{c}", **fmt[c])
        rules.append({"id": c, "category": c, "year": 2026 if c == "research_university" else 2024, "count": counts[c],
                      "source_id": SOURCE_OF[c], "text": t, "text_pl": t_pl})
    write_web("wonders.json", {
        "version": 1,
        "vintage": {"parks": "GUS Ochrona środowiska 2025 (visits 2024)", "boundaries": "GDOŚ WFS ParkiNarodowe",
                    "universities": f"IDUB II result announced {idub['announced']}; Horizon Europe CORDIS {cordis['snapshot']}; RAD-on addresses",
                    "unesco": "UNESCO whc001", "nid": "NID Pomniki Historii register", "visits": "POT Frekwencja 2024"},
        "sources": ["pl_parki", "idub", "cordis", "unesco", "nid", "pot_frekwencja"],
        "share_alike": text("share_alike")[0], "share_alike_pl": text("share_alike")[1],
        "categories": categories, "rules": rules,
        "counts": {"wonders": len(entries) - len(e_memorial), "memorials": len(e_memorial), "markers": len(markers)},
        "wonders": entries, "markers": markers,
    })


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "wonders.json"
    if not path.exists():
        return [("NOTE", "wonders.json not built (run: build wonders --deps)")]
    doc = json.loads(path.read_text())
    out = []
    for k in ("version", "vintage", "sources", "categories", "rules", "counts", "wonders", "markers"):
        if k not in doc:
            out.append(("FAIL", f"wonders.json lacks '{k}'"))
    if out:
        return out
    ws, ids = doc["wonders"], [w["id"] for w in doc["wonders"]]
    if len(set(ids)) != len(ids):
        out.append(("FAIL", "wonders.json: duplicate ids"))
    n_mem = sum(w["category"] == "memorial" for w in ws)
    if doc["counts"] != {"wonders": len(ws) - n_mem, "memorials": n_mem, "markers": len(doc["markers"])}:
        out.append(("FAIL", f"wonders.json: counts {doc['counts']} do not match the entries"))
    cats = {c["id"] for c in doc["categories"]}
    for w in ws:
        if w["category"] not in cats or w["rule"] != w["category"]:
            out.append(("FAIL", f"wonders.json {w['id']}: category/rule"))
        if (w["category"] == "memorial") != (w["rank"] is None):
            out.append(("FAIL", f"wonders.json {w['id']}: rank must be null exactly for the memorial"))
        if w["category"] == "memorial" and any(k.startswith("visits") for k in (w.get("metrics") or {})):
            out.append(("FAIL", f"wonders.json {w['id']}: the memorial site must carry no visitor count"))
        if "note_pl" not in w:
            out.append(("FAIL", f"wonders.json {w['id']}: no note_pl"))
        if w["x"] is None or w["y"] is None or w["cell"] is None:
            out.append(("FAIL", f"wonders.json {w['id']}: no position"))
    for r in doc["rules"]:
        if sum(w["category"] == r["category"] for w in ws) != r["count"]:
            out.append(("FAIL", f"wonders.json rule {r['id']}: count {r['count']} differs from the entries"))
        if "text_pl" not in r:
            out.append(("FAIL", f"wonders.json rule {r['id']}: no text_pl"))
    seen = [i for m in doc["markers"] for i in m["ids"]]
    if sorted(seen) != sorted(ids) or len({m["cell"] for m in doc["markers"]}) != len(doc["markers"]):
        out.append(("FAIL", "wonders.json: markers must list every entry once, one marker per hex"))
    wpath = Path(web_dir) / "world.json"
    if wpath.exists():
        world = json.loads(wpath.read_text())
        grid, owner = HexGrid(**world["grid"]), world["owner"]
        spits = {sp["cell"] for sp in world["spits"]}
        for w in ws:
            if not 0 <= w["cell"] < grid.size or (owner[w["cell"]] < 0 and w["cell"] not in spits):
                out.append(("FAIL", f"wonders.json {w['id']}: cell {w['cell']} is not Polish land or a spit hex"))
            for c in w.get("cells") or []:
                if not 0 <= c < grid.size or owner[c] < 0:
                    out.append(("FAIL", f"wonders.json {w['id']}: park cell {c} is not Polish land"))
    else:
        out.append(("NOTE", "wonders.json: world.json unavailable, cell checks skipped"))
    if not out:
        out.append(("PASS", f"wonders.json: {doc['counts']['wonders']} wonders and {doc['counts']['memorials']} memorial site "
                            f"on {doc['counts']['markers']} markers; {', '.join(f'{r['id']} {r['count']}' for r in doc['rules'])}"))
    return out
