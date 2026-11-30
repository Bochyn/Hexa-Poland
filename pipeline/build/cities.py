from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from ..core.country import GRID, PROJECTION, WOJ
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web
from . import growth as G
from . import indicators as IND
from .seats import seat_role
from .yields import INDUSTRIES, SECTIONS, YIELD_SECTIONS, YIELDS, economy, split_gdp, yields_from_jobs

REQUIRES = ["_world", "world.json", "pl_towns", "pl_prg", "pl_gus_ludnosc", "pl_gus_praca", "pl_gus_place", "pl_dbw",
            "pl_fua", "pl_nsp_dojazdy", "pl_siedziby", "pl_nsp_obywatele", "pl_gospodarstwa"]
PRODUCES = ["cities.json", "nation.json", "metros.json"]

CAPITAL_POWIAT = "1465"
MAX_SHIFT_KM = 8.67
PEERS = 5
FOOTPRINT_MIN = 20
GDP_YEAR = 2024
METRO_RATIO = (0.8, 1.25)
RANK_KEYS = ["population", "gdp", "gdp_per_capita", "growth"] + [y["key"] for y in YIELDS]
ABBR = {w["fips"]: w["abbr"] for w in WOJ}
WOJ_NAME = {w["fips"]: w["name"] for w in WOJ}

CITY_RULES = {
    "cell": (
        "A city's banner hex is found from its seat point (the State Register of Geographical Names point of the seat "
        "town), and towns are placed the same way, largest banner population first. The hex under the point is kept "
        "when it is Polish land or a sea hex listed with the spits of the world map (placed 'own' or 'spit'). Any other "
        "hex (open sea, lake, foreign land) is replaced by the Polish land hex whose centre is nearest to the point "
        "(placed 'nearest land')."
    ),
    "taken": (
        f"When the hex is already held by a bigger banner, the city or town moves to the free neighbouring Polish land hex "
        f"whose centre is nearest to it, provided that centre is at most {MAX_SHIFT_KM} km from the point "
        "(placed 'neighbour'). With no such hex it shares the bigger banner's hex and is marked as sharing it "
        "(placed 'shared'); the map draws no banner for it, and the hex panel lists the cities and towns of a hex."
    ),
    "peers": f"The {PEERS} other cities (towns: towns) of the same tier closest in population by ratio, |log(p / q)|, nearest first.",
    "ranks": "1 = highest within the tier (380 cities, or the towns); no rank where there is no data. Cities are ranked on "
             "population (powiat), GDP, GDP per resident, growth and the five yields; towns on population only.",
    "unit": (
        "The unit of a city is the powiat. A city with powiat rights is itself. A land powiat is named after its seat, "
        "the town the official list gives (see the seat rule). A powiat whose seat lies outside it, a ring around a big "
        "city (poznański, krakowski, wrocławski ...), has no seat of its own: it carries the powiat's name and its banner "
        "stands at the powiat's largest town. The one powiat without any town (suwalski) uses its largest "
        "gmina, placed at the gmina's centroid. The seat is part of its city and has no town entry; the city's "
        "population is the powiat's, the seat population is the seat town's (for a town that is a whole urban gmina the "
        "GUS stock of 30.06.2026, for a town inside an urban-rural gmina its Tabl. 20 figure of 31.12.2025; towns follow "
        "the same rule). Yields and jobs count working residents by place of residence (GUS Tabl. 26, December 2025), "
        "food = section A, production = B to F, science = J + M, culture = R, gold = GDP. A section withheld by GUS "
        "has no data in jobs and so has every sum that contains it, except production (see the production rule). "
        "A city's median income is the powiat's median gross monthly wage by place of residence (GUS Tabl. 11.B, "
        "May 2026); the national median income is the row 'Polska' of the same table (7552 zl, by residence, so "
        "comparable with the powiats), not the row 'OGÓŁEM' (7550.32 zl, which also counts people who live abroad)."
    ),
    "powiat_name": (
        "The powiat name is the official name of a city's powiat in the State Boundary Register (PRG), lower case as PRG "
        "writes it ('powiat wołomiński'); a proper name, with no Polish twin. A city with powiat rights has none."
    ),
    "seat": (
        "The seat of every land powiat is the one in the official GUS list 'Wykaz powiatów i ich siedzib wg "
        "województw' (Podział administracyjny Polski 2022, stan 1.01.2022), matched to the town of the same name "
        "inside the powiat in the State Register of Geographical Names (PRNG); every city records this list as its seat "
        "source. A seat outside the powiat makes a ring (see the unit rule). No seat is chosen by the name of the powiat."
    ),
    "production": (
        "Production = working residents in sections B to F. A powiat for which GUS withheld a section of B to F "
        "gets the sum of the disclosed sections, is marked as a lower bound and lists the withheld sections. "
        "The national total and every voivodeship take production from the published national and "
        "voivodeship rows of Tabl. 26 (no section is withheld there), so a voivodeship's "
        "production can exceed the sum of its cities' production."
    ),
    "footprint": (
        f"A Polish land hex belongs to a city's footprint when at least 4 of its 7 gmina samples lie in the city's "
        f"powiat and at least {FOOTPRINT_MIN}% of its land samples are CORINE class 111 or 112 (urban fabric). The city's "
        "own banner hex is always included. A town's footprint is its own hex. Tuned so that Warszawa covers all 7 "
        "hexes it holds, the Upper Silesian cities form one continuous built-up area and a city whose seat has under "
        "20 000 people has one hex in 9 cases out of 10."
    ),
    "gdp": (
        "GDP is GUS DBW 2024 at the level of the 73 podregions, in current zloty (mln PLN x 1 000 000). The six cities that "
        "are a whole podregion (Warszawa, Kraków, Łódź, Wrocław, Poznań, Szczecin) carry their podregion's figure "
        "exactly (not an estimate). For every other powiat (an estimate, shown with ≈): the podregion's gross value "
        "added in 6 groups (A; B-E; F; G-J; K-N; O-U) "
        "is shared among its powiats by working residents in the group's sections (Tabl. 26); for groups other than "
        "A the residents are scaled by (non-farming residents + net in-commuters) / non-farming residents, net "
        "commuters from the 2021 census matrix (gmina flows summed to the powiat, flows inside it cancel); a withheld "
        "section is estimated from the powiat's total for this purpose only; the sum of a powiat's value added is "
        "scaled to the podregion's GDP (taxes on products are not in value added) and rounded so that the powiats of a "
        "podregion add up to its GDP exactly. The Tri-City (Gdańsk, Gdynia, Sopot) is one podregion and is split the "
        "same way. The national GDP is the sum of the 73 podregions (GUS's national figure differs by rounding of the "
        "podregions)."
    ),
    "growth": (
        "Growth = population at 31 December 2025 / population at 31 December 2021 - 1, GUS DBW variable 581 (population "
        "after the 2021 census) at the level of the powiat; no data when either number is missing or growth is beyond "
        "25% either way. Towns have no growth (no data). The national growth is the same ratio over the 380 powiats."
    ),
    "metro": (
        "A metropolis is the Eurostat functional urban area (FUA, LAU 2025 file) approximated by whole powiats: a powiat "
        "joins when at least half of its residents (GUS 30.06.2026, gminas joined on the first 6 digits of the TERYT code) "
        "live in gminas of the FUA, and a powiat that qualifies for two FUAs joins the one holding more of its people. The "
        "core is the member powiat of the FUA's city. The ratio is the members' population divided by the FUA gminas' "
        "population in the same stock; outside 0.8 to 1.25 it is flagged as out of range. Eurostat defines Gdańsk "
        "(PL006F, 13 gminas of its file) and Gdynia (PL053F, 6 gminas) as two functional urban areas, so the Tri-City "
        "is two metropolises here, not one: the split is Eurostat's, not ours."
    ),
}


CITY_RULES_PL = {
    "cell": (
        "Heks banera miasta wyznacza się z punktu jego siedziby (punkt miejscowości siedziby w Państwowym Rejestrze Nazw "
        "Geograficznych), a miejscowości umieszcza się tak samo, od największego banera pod względem ludności. Heks pod "
        "punktem zostaje, gdy jest polskim lądem albo morskim heksem z listy mierzei na mapie świata (rozmieszczenie "
        "'own' lub 'spit'). Każdy inny (otwarte morze, jezioro, obcy ląd) zastępowany jest polskim heksem lądowym, "
        "którego środek leży najbliżej punktu (rozmieszczenie 'nearest land')."
    ),
    "taken": (
        f"Gdy heks zajmuje większy baner, miasto albo miasteczko przenosi się do wolnego sąsiedniego polskiego heksu "
        f"lądowego, którego środek leży najbliżej, pod warunkiem że jest on oddalony od punktu nie więcej niż {MAX_SHIFT_KM} km "
        "(rozmieszczenie 'neighbour'). Bez takiego heksu dzieli heks z większym banerem i dostaje oznaczenie, że go "
        "dzieli (rozmieszczenie 'shared'); mapa nie rysuje dla niego banera, a panel heksu wylicza miasta i miasteczka "
        "w tym heksie."
    ),
    "peers": (
        f"{PEERS} innych miast tego samego poziomu (dla miasteczek: innych miasteczek), najbliższych pod względem liczby "
        "mieszkańców wg |log(p / q)|, od najbliższego."
    ),
    "ranks": "1 = najwyższa wartość w poziomie (380 miast albo miasteczka); brak rangi tam, gdzie nie ma danych. Miasta są "
             "w rankingu według liczby mieszkańców, PKB, PKB na mieszkańca, wzrostu i pięciu plonów; miasteczka tylko "
             "według liczby mieszkańców.",
    "unit": (
        "Jednostką miasta jest powiat. Miasto na prawach powiatu jest sobą. Powiat ziemski nosi nazwę swojej siedziby, "
        "czyli miejscowości podanej w urzędowym wykazie (zob. reguła siedziby). Powiat, którego siedziba leży poza nim, "
        "czyli pierścień wokół dużego miasta (poznański, krakowski, wrocławski ...), nie ma własnej siedziby: nosi nazwę "
        "powiatu, a jego baner stoi w największym miasteczku powiatu. Jedyny powiat bez miasteczka (suwalski) używa swojej "
        "największej gminy, umieszczonej w jej środku ciężkości. Siedziba jest częścią swojego miasta i nie ma osobnego "
        "wpisu miasteczka. Ludność miasta to ludność powiatu, ludność siedziby to ludność miejscowości siedziby (dla "
        "miasteczka będącego całą gminą miejską: stan GUS z 30.06.2026; dla miasteczka w gminie miejsko-wiejskiej: dane "
        "Tabl. 20 z 31.12.2025; miasteczka mają tę samą regułę). Plony i pracujący liczą pracujących według miejsca "
        "zamieszkania (GUS Tabl. 26, grudzień 2025): żywność = sekcja A, produkcja = B do F, nauka = J + M, kultura = R, "
        "złoto = PKB. Sekcja utajniona przez GUS daje brak danych w pracujących i w każdej sumie, która ją zawiera, "
        "z wyjątkiem produkcji (zob. reguła produkcji). Mediana dochodu miasta to mediana miesięcznego wynagrodzenia "
        "brutto powiatu według miejsca zamieszkania (GUS Tabl. 11.B, maj 2026); mediana dochodu kraju to wiersz 'Polska' "
        "tej samej tablicy (7552 zł, według miejsca zamieszkania, więc porównywalna z powiatami), a nie wiersz 'OGÓŁEM' "
        "(7550,32 zł, który obejmuje także osoby mieszkające za granicą)."
    ),
    "powiat_name": (
        "Nazwa powiatu to urzędowa nazwa powiatu z Państwowego Rejestru Granic (PRG), małymi literami, tak jak PRG ją "
        "zapisuje ('powiat wołomiński'); nazwa własna, bez polskiego odpowiednika. Miasto na prawach powiatu nie ma tej "
        "nazwy."
    ),
    "seat": (
        "Siedziba każdego powiatu ziemskiego to ta z urzędowego wykazu GUS 'Wykaz powiatów i ich siedzib wg województw' "
        "(Podział administracyjny Polski 2022, stan 1.01.2022), dopasowana do miejscowości o tej samej nazwie w tym "
        "powiecie w Państwowym Rejestrze Nazw Geograficznych (PRNG). Każde miasto zapisuje ten wykaz jako źródło "
        "siedziby. Siedziba poza powiatem tworzy pierścień (zob. reguła jednostki). Żadna siedziba nie jest wybierana "
        "po nazwie powiatu."
    ),
    "production": (
        "Produkcja = pracujący w sekcjach B do F. Powiat, w którym GUS utajnił sekcję z B do F, dostaje sumę jawnych "
        "sekcji, jest oznaczony jako dolna granica i wymienia utajnione sekcje. Kraj i każde województwo biorą "
        "produkcję z opublikowanych wierszy krajowego i wojewódzkich Tabl. 26 (bez utajnionych sekcji), więc produkcja "
        "województwa może być większa niż suma produkcji jego miast."
    ),
    "footprint": (
        f"Heks lądowy Polski należy do śladu miasta, gdy co najmniej 4 z jego 7 prób gminnych leżą w powiecie miasta, "
        f"a co najmniej {FOOTPRINT_MIN}% jego prób lądowych to CORINE klasy 111 lub 112 (zabudowa miejska). Własny heks "
        "banera miasta jest zawsze włączony. Śladem miasteczka jest jego własny heks. Dobrane tak, by Warszawa objęła "
        "wszystkie 7 swoich heksów, miasta Górnego Śląska tworzyły jeden ciągły obszar zabudowy, a miasto o siedzibie "
        "liczącej poniżej 20 000 mieszkańców miało jeden heks w 9 przypadkach na 10."
    ),
    "gdp": (
        "PKB to GUS DBW 2024 na poziomie 73 podregionów, w cenach bieżących, w złotych (mln zł x 1 000 000). Sześć miast, "
        "które są całym podregionem (Warszawa, Kraków, Łódź, Wrocław, Poznań, Szczecin), ma dokładnie wartość swojego "
        "podregionu (nie szacunek). Dla każdego innego powiatu (szacunek, pokazywany z ≈) dodana wartość brutto "
        "podregionu w 6 grupach (A; B-E; F; G-J; K-N; O-U) dzielona jest między jego powiaty według pracujących "
        "w sekcjach tej grupy (Tabl. 26). Dla grup innych niż A pracujący są mnożeni przez (pracujący poza rolnictwem + "
        "dojeżdżający netto) / pracujący poza rolnictwem; dojazdy netto z macierzy dojazdów spisu z 2021 (przepływy "
        "między gminami zsumowane do powiatu; przepływy wewnątrz powiatu się znoszą). Utajniona sekcja jest szacowana "
        "z sumy powiatu tylko na potrzeby tej wagi. Suma dodanej wartości powiatu jest skalowana do PKB podregionu "
        "(podatki od produktów nie są w dodanej wartości), a zaokrąglenie sprawia, że powiaty podregionu sumują się "
        "dokładnie do jego PKB. Trójmiasto (Gdańsk, Gdynia, Sopot) to jeden podregion i dzieli się tak samo. PKB kraju "
        "to suma 73 podregionów (krajowa liczba GUS różni się od niej zaokrągleniami podregionów)."
    ),
    "growth": (
        "Wzrost = ludność na 31 grudnia 2025 / ludność na 31 grudnia 2021 - 1, zmienna GUS DBW 581 (ludność po spisie "
        "z 2021) na poziomie powiatu; brak danych, gdy brakuje którejś liczby albo wzrost wychodzi poza 25% w którąkolwiek "
        "stronę. Miasteczka nie mają wzrostu (brak danych). Wzrost kraju to ten sam wskaźnik dla 380 powiatów."
    ),
    "metro": (
        "Metropolia to funkcjonalny obszar miejski (FUA, plik Eurostat LAU 2025) przybliżony przez całe powiaty: powiat "
        "wchodzi, gdy co najmniej połowa jego mieszkańców (GUS 30.06.2026; gminy łączone po pierwszych 6 cyfrach kodu "
        "TERYT) mieszka w gminach FUA, a powiat kwalifikujący się do dwóch FUA wchodzi do tej, w której mieszka więcej "
        "jego ludzi. Rdzeniem jest powiat członkowski, w którym leży miasto FUA. Wskaźnik to ludność członków podzielona "
        "przez ludność gmin FUA w tej samej serii; poza przedziałem 0,8 do 1,25 jest oznaczony jako poza zakresem. "
        "Eurostat wyznacza Gdańsk (PL006F, 13 gmin w swoim pliku) i Gdynię (PL053F, 6 gmin) jako dwa osobne "
        "funkcjonalne obszary miejskie, więc Trójmiasto to tu dwie metropolie, nie jedna: podział pochodzi z Eurostatu, "
        "nie od nas."
    ),
}

YIELDS_PL = {
    "food": {"label": "Żywność", "unit": "pracujących",
             "description": "Pracujący w rolnictwie, leśnictwie, łowiectwie i rybactwie (sekcja A), liczeni tam, gdzie "
                            "mieszkają (GUS, Tabl. 26, XII 2025, poziom powiatu)."},
    "production": {"label": "Produkcja", "unit": "pracujących",
                   "description": "Pracujący w górnictwie, przetwórstwie, energetyce, wodociągach i budownictwie (sekcje B do F), "
                                  "liczeni tam, gdzie mieszkają (GUS, Tabl. 26, XII 2025, poziom powiatu)."},
    "gold": {"label": "Złoto", "unit": "PLN",
             "description": "Produkt krajowy brutto w 2024 r., w bieżących cenach, w złotych (GUS DBW, poziom podregionu). "
                            "Dokładny dla sześciu miast, które są własnym podregionem; dla pozostałych powiatów to szacunek: "
                            "wartość dodana podregionu podzielona według pracujących w branżach, z korektą o dojazdy "
                            "(zob. reguła PKB)."},
    "science": {"label": "Nauka", "unit": "pracujących",
                "description": "Pracujący w informacji i komunikacji oraz w działalności profesjonalnej, naukowej i technicznej "
                               "(sekcje J i M), liczeni tam, gdzie mieszkają (GUS, Tabl. 26, XII 2025, poziom powiatu)."},
    "culture": {"label": "Kultura", "unit": "pracujących",
                "description": "Pracujący w kulturze, rozrywce i rekreacji (sekcja R), liczeni tam, gdzie mieszkają (GUS, "
                               "Tabl. 26, XII 2025, poziom powiatu)."},
}
INDUSTRIES_PL = {
    "A": "Rolnictwo, leśnictwo, łowiectwo i rybactwo",
    "B": "Górnictwo i wydobywanie",
    "C": "Przetwórstwo przemysłowe",
    "D": "Wytwarzanie i zaopatrywanie w energię elektryczną, gaz, parę wodną, gorącą wodę i powietrze do układów klimatyzacyjnych",
    "E": "Dostawa wody, gospodarowanie ściekami i odpadami",
    "F": "Budownictwo",
    "G": "Handel; naprawa pojazdów",
    "H": "Transport i gospodarka magazynowa",
    "I": "Zakwaterowanie i gastronomia",
    "J": "Informacja i komunikacja",
    "K": "Działalność finansowa i ubezpieczeniowa",
    "L": "Obsługa rynku nieruchomości",
    "M": "Działalność profesjonalna, naukowa i techniczna",
    "N": "Administrowanie i działalność wspierająca",
    "O": "Administracja publiczna i obrona narodowa",
    "P": "Edukacja",
    "Q": "Opieka zdrowotna i pomoc społeczna",
    "R": "Kultura, rozrywka i rekreacja",
    "S": "Pozostała działalność usługowa",
}


def _with_pl(y: dict) -> dict:
    pl = YIELDS_PL[y["key"]]
    return {**y, "label_pl": pl["label"], "description_pl": pl["description"], "unit_pl": pl["unit"]}


def _squash(name: str) -> str:
    return name.replace(" ", "")


def pick_seat(code: str, towns: list[dict], seat_name: str | None) -> tuple[dict | None, bool]:
    by_size = sorted(towns, key=lambda t: (-(t["population"] or 0), t["gmina"]))
    if code[2] in "6789":
        return (by_size[0], False) if by_size else (None, False)
    if seat_name is None:
        raise KeyError(f"powiat {code} has no seat in the official list")
    hit = [t for t in by_size if _squash(t["name"]) == _squash(seat_name)]
    if hit:
        return hit[0], False
    return (by_size[0] if by_size else None), True


def ring_centroid(rings: list) -> tuple[float, float]:
    best, best_a = None, -1.0
    for r in rings:
        a = abs(sum(r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1] for i in range(len(r) - 1))) / 2
        if a > best_a:
            best, best_a = r, a
    r = best
    a2 = sum(r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1] for i in range(len(r) - 1))
    if abs(a2) < 1e-12:
        return sum(p[0] for p in r) / len(r), sum(p[1] for p in r) / len(r)
    cx = sum((r[i][0] + r[i + 1][0]) * (r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1]) for i in range(len(r) - 1)) / (3 * a2)
    cy = sum((r[i][1] + r[i + 1][1]) * (r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1]) for i in range(len(r) - 1)) / (3 * a2)
    return cx, cy


def ring_search(grid: HexGrid, start: int, max_rings: int):
    seen = {start}
    frontier = [start]
    yield 0, start
    for ring in range(1, max_rings + 1):
        nxt = []
        for c in frontier:
            for n in grid.neighbours(c):
                if n not in seen:
                    seen.add(n)
                    nxt.append(n)
                    yield ring, n
        frontier = nxt


def nearest_land(grid: HexGrid, owner: list[int], cell: int, x: float, y: float, state: int, max_rings=8):
    found_ring = None
    best = None
    for ring, c in ring_search(grid, cell, max_rings):
        if found_ring is not None and ring > found_ring + 1:
            break
        if owner[c] < 0:
            continue
        found_ring = ring if found_ring is None else found_ring
        cx, cy = grid.center(*grid.col_row(c))
        score = (owner[c] != state, math.hypot(cx - x, cy - y))
        if best is None or score < best[0]:
            best = (score, c)
    return best[1] if best else -1


def place(towns: list[dict], owner: list[int], spits: set[int]) -> list[dict]:
    taken: set[int] = set()
    for t in towns:
        x, y = t["x_exact"], t["y_exact"]
        cell = GRID.cell_at(x, y)
        placement = "own"
        if cell < 0 or (owner[cell] < 0 and cell not in spits):
            cell, placement = nearest_land(GRID, owner, max(cell, 0), x, y, -1), "nearest_land"
        elif owner[cell] < 0:
            placement = "spit"
        if cell in taken:
            free = []
            for n in GRID.neighbours(cell):
                if owner[n] >= 0 and n not in taken:
                    cx, cy = GRID.center(*GRID.col_row(n))
                    d = math.hypot(cx - x, cy - y)
                    if d <= MAX_SHIFT_KM:
                        free.append((d, n))
            if free:
                cell, placement = min(free)[1], "neighbour"
            else:
                placement, t["shared_cell"] = "shared", True
        taken.add(cell)
        t["cell"], t["placement"] = cell, placement
    return towns


def footprints(samples: dict[int, list], urban: dict[int, float | None], threshold: float, own: dict[str, int]) -> dict[str, list[int]]:
    out = {c: {cell} for c, cell in own.items()}
    for cell, ids in samples.items():
        if not ids:
            continue
        cid, n = Counter(i for i in ids if i is not None).most_common(1)[0] if any(i is not None for i in ids) else (None, 0)
        if cid in out and n >= 4 and (urban.get(cell) or 0) >= threshold:
            out[cid].add(cell)
    return {c: sorted(v) for c, v in out.items()}


def assign_metros(gminas: dict[str, dict[str, int]], fua_gminas: list[dict]) -> dict[str, str]:
    fua_of = {g["teryt6"]: g["fua_id"] for g in fua_gminas}
    out = {}
    for powiat, gs in gminas.items():
        total = sum(gs.values())
        per = Counter()
        for g, pop in gs.items():
            if g[:6] in fua_of:
                per[fua_of[g[:6]]] += pop
        if per:
            fid, n = max(per.items(), key=lambda kv: (kv[1], kv[0]))
            if total and 2 * n >= total:
                out[powiat] = fid
    return out


def ratio_flag(ratio: float | None) -> str | None:
    return "ratio_out_of_range" if ratio is not None and not METRO_RATIO[0] <= ratio <= METRO_RATIO[1] else None


def add_ranks(cities: list[dict], keys: list[str] | None = None) -> None:
    keys = keys or RANK_KEYS

    def value(c, key):
        if key == "gdp_per_capita":
            return c["gdp"] / c["population"] if c.get("gdp") is not None and c.get("population") else None
        if key in ("population", "gdp", "growth"):
            return c.get(key)
        return (c.get("yields") or {}).get(key)

    for c in cities:
        c["ranks"] = {}
    for key in keys:
        have = [c for c in cities if value(c, key) is not None]
        have.sort(key=lambda c: -value(c, key))
        for r, c in enumerate(have, 1):
            c["ranks"][key] = r
        for c in cities:
            c["ranks"].setdefault(key, None)
    for i, c in enumerate(cities):
        lp = math.log(c["population"])
        near = sorted((abs(math.log(o["population"]) - lp), j) for j, o in enumerate(cities) if j != i)
        c["peers"] = [cities[j]["id"] for _, j in near[:PEERS]]


def _sum_or_none(vals):
    vals = list(vals)
    return None if any(v is None for v in vals) else sum(vals)


def town_population(t: dict, pop_g: dict[str, int]) -> int | None:
    return pop_g.get(t["gmina"]) if t["gmina"][6] == "1" and t["gmina"] in pop_g else t["population"]


def build() -> None:
    world = load_interim("_world")
    wjson = json.loads((WEB_DATA / "world.json").read_text())
    prg = load_interim("pl_prg")
    tpay = load_interim_payload("pl_towns")
    towns = tpay["data"]["towns"]
    lud = load_interim("pl_gus_ludnosc")
    praca = load_interim("pl_gus_praca")
    place_ = load_interim("pl_gus_place")
    dbw = load_interim("pl_dbw")
    fua = load_interim("pl_fua")
    nsp = load_interim("pl_nsp_dojazdy")
    siedz = load_interim("pl_siedziby")
    nsp_ob = load_interim("pl_nsp_obywatele")
    farm = load_interim("pl_gospodarstwa")["powiats"]
    owner = world["owner"]
    spits = {s["cell"] for s in wjson["spits"]}

    pname = {p["teryt"]: p["name"] for p in prg["powiaty"]}
    gmina_of = {g["geoid"]: g for g in prg["counties"]}
    gminas_of = defaultdict(list)
    for g in sorted(lud["gminas"]):
        gminas_of[g[:4]].append(g)
    pop_g = {g: v["population"] for g, v in lud["gminas"].items()}
    towns_of = defaultdict(list)
    for t in towns:
        towns_of[t["powiat"]].append(t)
    town_names = {_squash(t["name"]) for t in towns}
    seat_source = {"source": "pl_siedziby", "document": siedz["document"]}

    net = defaultdict(int)
    for g, v in nsp["gminas"].items():
        net[g[:4]] += (v["in"] or 0) - (v["out"] or 0)
    gdp: dict[str, int] = {}
    exact: set[str] = set()
    for p in dbw["podregions"]:
        total = dbw["gdp"]["podregion"][p["code"]]["gdp_mln_pln"] * 10**6
        pw = {c: {"jobs": praca["powiats"][c]["sections"], "total": praca["powiats"][c]["total"], "net": net[c]} for c in p["powiats"]}
        gdp.update(split_gdp(total, dbw["gva"]["podregion"][p["code"]], pw))
        if len(p["powiats"]) == 1:
            exact.add(p["powiats"][0])

    rows, ambiguous = [], []
    seat_gminas = set()
    for code in sorted(pname):
        name = pname[code]
        official = None if code[2] in "6789" else siedz["seats"][code[:2]][name]
        seat, ring = pick_seat(code, towns_of.get(code, []), official)
        if ring and _squash(official) not in town_names:
            raise ValueError(f"{code} {name}: official seat {official!r} is not a PRNG town")
        if seat is None:
            g = max(gminas_of[code], key=lambda g: pop_g[g])
            lon, lat = ring_centroid(gmina_of[g]["rings"])
            seat = {"gmina": g, "name": gmina_of[g]["name"], "lon": lon, "lat": lat, "population": pop_g[g]}
        if ring:
            ambiguous.append(f"{code} {name}: ring, seat {seat['name']}")
        seat_gminas.add(seat["gmina"])
        rights = code[2] in "6789"
        if ring:
            cname = name[0].upper() + name[1:]
        else:
            cname = seat["name"]
        powiat_name = None if rights else name
        x, y = PROJECTION(seat["lon"], seat["lat"])
        jobs = {s: praca["powiats"][code]["sections"].get(s) for s in SECTIONS}
        suppressed = [s for s in SECTIONS if jobs[s] is None]
        yld = yields_from_jobs(jobs, None)
        lower = yld["production"] is None
        if lower:
            yld["production"] = sum(jobs[k] for k in YIELD_SECTIONS["production"] if jobs[k] is not None)
        pops = dbw["population"]["powiat"].get(code)
        ser = G.series(pops)
        gr = G.rate(ser["2025"], ser["2021"]) if ser else None
        gold = gdp[code]
        unemp = praca["unemployment"].get(code)
        wage = next((p["median_wage"] for p in place_["powiats"] if p["powiat"] == code), None)
        price = (dbw["price_m2"]["powiat"].get(code) or {}).get("all")
        fips = code[:2]
        rows.append({
            "id": code, "tier": "city", "name": cname, "full": f"{cname}, {WOJ_NAME[fips].capitalize()} voivodeship", "full_pl": f"{cname}, woj. {WOJ_NAME[fips]}", "states": [ABBR[fips]],
            "capital": code == CAPITAL_POWIAT, "metro": False, "metro_id": None, "powiat_rights": rights,
            "voivodeship_seat": rights and seat_role(cname) is not None,
            "voivodeship_seat_role": seat_role(cname) if rights else None,
            "powiat_name": powiat_name,
            "seat": seat["gmina"], "seat_name": seat["name"], "seat_population": town_population(seat, pop_g),
            "population": sum(pop_g[g] for g in gminas_of[code]), "level_population": "powiat",
            "employed": praca["powiats"][code]["total"],
            "x": round(x, 1), "y": round(y, 1), "x_exact": x, "y_exact": y,
            "yields": {**yld, "gold": gold}, "jobs": jobs,
            "seat_source": seat_source, "production_lower_bound": lower, "jobs_suppressed": suppressed,
            "median_income": wage, "home_value": price,
            "unemployment": round(unemp["rate_pct"] / 100, 4) if unemp and unemp.get("rate_pct") is not None else None,
            "median_rent": None, "rent_burden": None,
            "gdp": gold, "gdp_year": GDP_YEAR, "gdp_estimated": code not in exact,
            "gdp_level": "podregion" if code in exact else "podregion_share", "gdp_by_industry": None, "gdp_undisclosed": None,
            "growth": gr, "growth_years": G.YEARS if gr is not None else None,
            "counties": list(gminas_of[code]), "pop_series": ser if gr is not None else None,
        })
    by_id = {c["id"]: c for c in rows}

    tw = []
    for t in towns:
        if t["gmina"] in seat_gminas:
            continue
        x, y = PROJECTION(t["lon"], t["lat"])
        fips = t["state_fips"]
        tw.append({
            "id": t["gmina"], "tier": "town", "name": t["name"], "full": f"{t['name']}, {WOJ_NAME[fips].capitalize()} voivodeship", "full_pl": f"{t['name']}, woj. {WOJ_NAME[fips]}",
            "states": [ABBR[fips]], "capital": False, "metro": False, "metro_id": None, "city": t["powiat"],
            "population": town_population(t, pop_g), "level_population": "town", "employed": None,
            "x": round(x, 1), "y": round(y, 1), "x_exact": x, "y_exact": y,
            "yields": None, "jobs": None, "seat_source": None, "production_lower_bound": None, "jobs_suppressed": None,
            "median_income": None, "home_value": None, "unemployment": None,
            "median_rent": None, "rent_burden": None, "gdp": None, "gdp_year": None, "gdp_estimated": None, "gdp_level": None,
            "gdp_by_industry": None, "gdp_undisclosed": None, "growth": None, "growth_years": None,
            "counties": [t["gmina"]], "pop_series": None,
        })

    gm = {p: {g: pop_g[g] for g in gs} for p, gs in gminas_of.items()}
    member_of = assign_metros(gm, fua["gminas"])
    by_fua = defaultdict(list)
    for p, f in member_of.items():
        by_fua[f].append(p)
    fua_gminas = defaultdict(list)
    g7 = defaultdict(list)
    for g in pop_g:
        g7[g[:6]].append(g)
    for fg in fua["gminas"]:
        fua_gminas[fg["fua_id"]].append(fg)
    metros = []
    for fid, members in by_fua.items():
        fg = fua_gminas[fid]
        name = fg[0]["fua_name"]
        named = [g for g in fg if g["name"] == name]
        core = None
        if named:
            c = max(named, key=lambda g: g["population"] or 0)["teryt6"][:4]
            core = c if c in members else None
        if core is None:
            core = next((p for p in members if by_id[p]["seat_name"] == name), None)
        if core is None:
            core = max(members, key=lambda p: by_id[p]["population"])
        order = [core] + sorted((p for p in members if p != core), key=lambda p: (-by_id[p]["population"], p))
        pop = sum(by_id[p]["population"] for p in order)
        fpop = sum(pop_g[g] for x in fg for g in g7.get(x["teryt6"], []))
        gdps = [by_id[p]["gdp"] for p in order]
        ratio = round(pop / fpop, 3) if fpop else None
        metros.append({"fid": fid, "name": name, "core": core, "members": order, "population": pop,
                       "gdp": _sum_or_none(gdps), "gdp_estimated": any(by_id[p]["gdp_estimated"] for p in order),
                       "fua_population": fpop, "ratio": ratio, "flag": ratio_flag(ratio)})
    metros.sort(key=lambda m: (-m["population"], m["fid"]))
    for i, m in enumerate(metros, 1):
        m["id"] = f"PL{i:03d}"
        for p in m["members"]:
            by_id[p]["metro"], by_id[p]["metro_id"] = True, m["id"]
    metro_out = [{k: m[k] for k in ("id", "name", "core", "members", "population", "gdp", "gdp_estimated",
                                    "fua_population", "ratio", "flag")} for m in metros]

    allrows = sorted([*rows, *tw], key=lambda c: (-(c.get("seat_population") or c["population"]), c["id"]))
    place(allrows, owner, spits)
    dist = []
    for c in allrows:
        cx, cy = GRID.center(*GRID.col_row(c["cell"]))
        dist.append(math.hypot(cx - c.pop("x_exact"), cy - c.pop("y_exact")))
    cp, plist = world["county_powiat"], world["powiaty"]
    samples = {}
    for cell, ids in enumerate(world["county_samples"]):
        if owner[cell] >= 0:
            samples[cell] = [plist[cp[i]] if i >= 0 else None for i in ids]
    urban = {cell: v for cell, v in enumerate(wjson["pct"]["urban_fabric"])}
    fp = footprints(samples, urban, FOOTPRINT_MIN, {c["id"]: c["cell"] for c in rows})
    for c in rows:
        c["footprint"] = fp[c["id"]]
    for c in tw:
        c["footprint"] = [c["cell"]]

    out = sorted(allrows, key=lambda c: (-c["population"], c["id"]))
    cities_only = [c for c in out if c["tier"] == "city"]
    towns_only = [c for c in out if c["tier"] == "town"]
    add_ranks(cities_only)
    add_ranks(towns_only, ["population"])
    cell_powiat = [wjson["counties"][i]["powiat"] if i >= 0 else None for i in wjson["county"]]
    work_by, out_by = IND.commuting_sums(praca, nsp)
    forest = IND.mean_share(wjson["pct"]["forest"], cell_powiat)
    built = IND.mean_share(wjson["pct"]["developed"], cell_powiat)
    IND.add_indicators(cities_only, {c["id"]: IND.city_values(c, lud, nsp_ob, work_by, out_by, farm, forest, built)
                                     for c in cities_only})

    nat_pop = lud["national"]["population"]
    assert nat_pop == sum(c["population"] for c in rows), "city populations do not add up to the national total"
    pops = dbw["population"]["powiat"]
    s21, s25 = sum(v["2021"] for v in pops.values()), sum(v["2025"] for v in pops.values())
    gdp_total = sum(v["gdp_mln_pln"] for v in dbw["gdp"]["podregion"].values()) * 10**6
    nat_jobs = dict(praca["poland"]["sections"])
    nation = {
        **economy(),
        "population": nat_pop,
        "employed": _sum_or_none(c["employed"] for c in rows),
        "jobs": nat_jobs,
        "yields": {**yields_from_jobs(nat_jobs, gdp_total), **{k: _sum_or_none(c["yields"][k] for c in rows)
                                                                for k in ("food", "science", "culture")}},
        "production_level": "published", "production_lower_bound": False,
        "median_income": place_["poland_median"],
        "gdp": gdp_total, "gdp_year": GDP_YEAR, "gdp_estimated": False,
        "growth": G.rate(s25, s21), "growth_years": G.YEARS,
        "pop_series": {"2021": s21, "2025": s25},
    }
    counts = Counter(c["placement"] for c in out)
    print(f"    {len(cities_only)} cities, {len(towns_only)} towns, {len(metro_out)} metropolises with "
          f"{sum(len(m['members']) for m in metro_out)} powiats; placement {dict(counts)}; "
          f"max seat-to-cell-centre {max(dist):.2f} km; ring powiats {len(ambiguous)}")
    for c in out:
        c.pop("x_exact", None)
    write_web("cities.json", out)
    write_web("metros.json", {
        "version": 1,
        "vintage": "GUS 30.06.2026; GUS DBW 2024; Eurostat FUA (LAU 2025)",
        "sources": ["pl_gus_ludnosc", "pl_dbw", "pl_fua"],
        "rule": CITY_RULES["metro"],
        "rule_pl": CITY_RULES_PL["metro"],
        "metros": metro_out,
    })
    write_web("nation.json", {
        "vintage": "GUS 30.06.2026; GUS Pracujący XII 2025; GUS DBW 2024-2025; PRNG 2026; Eurostat FUA 2025; CORINE 2018",
        "year": 2026,
        "population_date": lud["population_date"],
        "currency": "PLN",
        "gdp_vintage": "GUS DBW 2024",
        "nation": nation,
        "yields": [_with_pl(y) for y in YIELDS],
        "indicators": IND.INDICATORS,
        "industries": INDUSTRIES,
        "industries_pl": INDUSTRIES_PL,
        "rules": CITY_RULES,
        "rules_pl": CITY_RULES_PL,
    })


def check(web_dir: Path) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    try:
        rows = json.loads((Path(web_dir) / "cities.json").read_text())
        nat = json.loads((Path(web_dir) / "nation.json").read_text())
    except (OSError, ValueError):
        return [("NOTE", "cities.json or nation.json missing: nothing to check")]
    cities = [c for c in rows if c.get("tier") == "city"]
    towns = [c for c in rows if c.get("tier") == "town"]
    if not cities:
        return []
    ids = {c["id"] for c in cities}
    bad = [c["id"] for c in cities if not re.fullmatch(r"\d{4}", c["id"])] + [t["id"] for t in towns if not re.fullmatch(r"\d{7}", t["id"])]
    out.append(("FAIL", f"bad ids {bad[:5]}") if bad else ("PASS", f"{len(cities)} cities (4-digit powiat ids) and {len(towns)} towns (7-digit gmina ids)"))
    if len(cities) != 380:
        out.append(("FAIL", f"{len(cities)} cities, expected 380"))
    orphan = [t["id"] for t in towns if t.get("city") not in ids]
    if orphan:
        out.append(("FAIL", f"towns without a city: {orphan[:5]}"))
    pop = sum(c["population"] for c in cities)
    if nat["nation"]["population"] != pop:
        out.append(("FAIL", f"city populations add up to {pop}, nation.json says {nat['nation']['population']}"))
    else:
        out.append(("PASS", f"sum of city populations = nation population = {pop} at {nat.get('population_date')}"))
    if not {"cell", "taken", "peers", "ranks", "unit", "footprint", "gdp", "growth", "metro"} <= set(nat.get("rules", {})):
        out.append(("FAIL", "nation.json rules lacks one of cell, taken, peers, ranks, unit, footprint, gdp, growth, metro"))
    if not {"seat", "production"} <= set(nat.get("rules", {})):
        out.append(("FAIL", "nation.json rules lacks seat or production"))
    if any(not c.get("seat_source") or c.get("production_lower_bound") is None or c.get("jobs_suppressed") is None
           for c in cities):
        out.append(("FAIL", "a city lacks seat_source, production_lower_bound or jobs_suppressed"))
    if any(c["yields"]["production"] is None for c in cities) or nat["nation"]["yields"]["production"] is None:
        out.append(("FAIL", "yields.production must never be null for a city or the nation"))
    if any(c["gdp"] is None for c in cities):
        out.append(("WARN", "some cities have no GDP"))
    elif sum(c["gdp"] for c in cities) != nat["nation"]["gdp"]:
        out.append(("FAIL", "city GDPs do not add up to nation.json gdp"))
    else:
        est = sum(c["gdp_estimated"] for c in cities)
        out.append(("PASS", f"GDP of cities adds up to the nation ({est} cities flagged gdp_estimated)"))
    try:
        metros = json.loads((Path(web_dir) / "metros.json").read_text())["metros"]
    except (OSError, ValueError, KeyError):
        return out + [("FAIL", "metros.json missing or malformed")]
    by_id = {c["id"]: c for c in cities}
    errs, seen = [], Counter()
    for i, m in enumerate(metros, 1):
        if m["id"] != f"PL{i:03d}":
            errs.append(f"{m['id']} out of order")
        if not m["members"] or m["members"][0] != m["core"] or any(p not in by_id for p in m["members"]):
            errs.append(f"{m['id']} members/core")
            continue
        seen.update(m["members"])
        if m["population"] != sum(by_id[p]["population"] for p in m["members"]):
            errs.append(f"{m['id']} population")
        if m["gdp"] != (None if any(by_id[p]["gdp"] is None for p in m["members"]) else sum(by_id[p]["gdp"] for p in m["members"])):
            errs.append(f"{m['id']} gdp")
        if (m["flag"] == "ratio_out_of_range") != (m["ratio"] is not None and not METRO_RATIO[0] <= m["ratio"] <= METRO_RATIO[1]):
            errs.append(f"{m['id']} flag")
        errs += [f"{p} metro_id" for p in m["members"] if by_id[p].get("metro_id") != m["id"] or by_id[p].get("metro") is not True]
    errs += [f"{p} in two metros" for p, n in seen.items() if n > 1]
    errs += [f"{c['id']} metro without a metropolis" for c in cities if c.get("metro") and c["id"] not in seen]
    out.append(("FAIL", f"metros.json: {errs[:5]}") if errs else
               ("PASS", f"metros.json: {len(metros)} metropolises over {sum(seen.values())} powiats, members consistent with cities.json"))
    return out
