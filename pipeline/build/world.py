from __future__ import annotations

import math
import time
from array import array
from collections import Counter, defaultdict

from ..core.country import GRID, PROJECTION
from ..core.geo import ShapeIndex
from ..core.hexgrid import SQRT3
from ..core.paths import RAW, WEB_DATA
from ..core.png import write_png
from ..core.store import load_interim, save_interim, write_web
from ..sources import pl_etopo

REQUIRES = ["pl_prg", "natural_earth", "pl_etopo", "pl_clc", "pl_bdoo"]
PRODUCES = ["_world", "world.json"]

WATER, FOREIGN = -1, -2

SAMPLE_FRACTION = 0.6
MIN_POINTS = 4


LAND, OCEAN, COAST, LAKE = range(4)
COAST_DEPTH_M = -20
INLAND_BELOW_SEA = 0.10
MIN_LAKE_KM2 = 2.0
WATER_TABLE = [
    {"id": LAND, "name": "Land", "name_pl": "Ląd", "rule_pl": (
        "Co najmniej 4 z 7 punktów próbnych heksa (środek i 6 punktów na 0,6 promienia) leży w poligonie województwa (PRG) "
        "poza wodami wewnętrznymi morza (Zalew Wiślany i Szczeciński); heks należy do województwa, w którym leży ich "
        "najwięcej. Ląd zagraniczny: co najmniej 4 punkty w poligonie sąsiedniego państwa (Natural Earth 1:50m). Heks z co "
        "najmniej 4 punktami na lądzie polskim i zagranicznym razem (luka między dwoma źródłami granic) jest lądem strony "
        "z większą liczbą punktów, a przy remisie Polski. Reszta to woda. Heks z co najmniej 4 punktami w zalewach (wody "
        "wewnętrzne morza z PRG oraz zarys Zalewu Wiślanego z Natural Earth, którego wschodnia połowa należy do Rosji) to "
        "woda przybrzeżna; z co najmniej 4 punktami w jeziorze BDOO to jezioro. Oba testy idą przed testami lądu."
    ), "rule": "At least 4 of the hex's 7 sample points (centre + 6 at 0.6 of the radius) fall in a voivodeship polygon (PRG) outside the internal marine waters (the Vistula and Szczecin lagoons); the hex belongs to the voivodeship holding most of them. Foreign land: at least 4 points in a neighbouring country's polygon (Natural Earth 1:50m). A hex with at least 4 points on Polish and foreign land together (a gap between the two border sources) is land of the side with more points, Poland on a tie. Anything else is water. A hex with at least 4 points in the lagoons (the internal marine waters of the PRG, plus the Natural Earth outline of the Vistula Lagoon, whose eastern half is Russian) is coastal water; one with at least 4 points in a BDOO lake is a lake. Both tests come before the land tests."},
    {"id": OCEAN, "name": "Open sea", "name_pl": "Otwarte morze", "color": "#1d3f63", "rule_pl": "Bałtyk głębszy niż 20 m (średnia głębokość próbek ETOPO 2022 heksa poniżej poziomu morza) i nie przy heksie lądowym.", "rule": "Baltic deeper than 20 m (mean depth of the hex's ETOPO 2022 samples below sea level) and not next to a land hex."},
    {"id": COAST, "name": "Coastal water", "name_pl": "Wody przybrzeżne", "color": "#2b6790", "rule_pl": "Morze przy heksie lądowym albo płytsze niż 20 m. Zalew Wiślany i Szczeciński (wody wewnętrzne morza z PRG oraz zarys Zalewu Wiślanego z Natural Earth) są zawsze wodami przybrzeżnymi. Woda śródlądowa nigdy nie jest przybrzeżna: patrz Jezioro.", "rule": "Sea next to a land hex, or shallower than 20 m. The Vistula and Szczecin lagoons (internal marine waters of the PRG, and the Natural Earth outline of the Vistula Lagoon) are always coastal water. Inland water is never coastal: see Lake."},
    {"id": LAKE, "name": "Lake", "name_pl": "Jezioro", "color": "#3a80b0", "rule_pl": f"Co najmniej 4 z 7 punktów próbnych heksa leżą w poligonie jeziora lub zbiornika z bazy BDOO (stojąca woda o powierzchni co najmniej 1 km²). Także każdy inny heks wodny, który nie jest zalewem i ma mniej niż {INLAND_BELOW_SEA:.0%} próbek ETOPO 2022 poniżej poziomu morza (zbiorniki i jeziora poza Polską, których BDOO nie mapuje, oraz luki między zarysami granic): to woda śródlądowa, nie morze.", "rule": f"At least 4 of the hex's 7 sample points lie in a lake or reservoir polygon of the BDOO topographic database (standing water of at least 1 km²). Also any other water hex that is not a lagoon and has fewer than {INLAND_BELOW_SEA:.0%} of its ETOPO 2022 samples below sea level (reservoirs and lakes outside Poland, which BDOO does not map, and gaps between border outlines): it is inland water, not sea."},
]
WATER_NOTE_PL = (
    "Poligony województw i gmin (PRG) obejmują Zalew Wiślany i Szczeciński, więc wody wewnętrzne morza są odejmowane, "
    "zanim punkt uzna się za polski ląd. Heks, który nie przechodzi żadnego testu (na przykład 3 punkty polskie, 3 "
    "zagraniczne i 1 wodny), jest wodą. Wysokość heksa morskiego to średnia z jego próbek ETOPO 2022 poniżej poziomu "
    "morza (głębokość)."
)
WATER_NOTE = (
    "Voivodeship and gmina polygons (PRG) include the Vistula and Szczecin lagoons, so the internal marine waters are "
    "subtracted before a point counts as Polish land. A hex that fails every test (for example 3 Polish, 3 foreign "
    "and 1 water point) is water. A sea hex's elevation is the mean of its ETOPO 2022 samples below sea level (its depth)."
)

FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
HILLS_STD_M = 28
MOUNTAINS_STD_M = 110
MOUNTAINS_MEAN_M = 750
PEAKS_MAX_M = 1450
LAND_MIN_ALT_M = -5
RELIEF_TABLE = [
    {"id": FLAT, "name": "Flat", "name_pl": "Równina", "rule_pl": f"Odchylenie standardowe wysokości w heksie poniżej {HILLS_STD_M} m.", "rule": f"Elevation standard deviation inside the hex under {HILLS_STD_M} m."},
    {"id": HILLS, "name": "Hills", "name_pl": "Wzgórza", "rule_pl": f"Odchylenie standardowe wysokości {HILLS_STD_M} m lub więcej (wzgórza morenowe, wyżyny).", "rule": f"Elevation standard deviation of {HILLS_STD_M} m or more (moraine hills, uplands)."},
    {"id": MOUNTAINS, "name": "Mountains", "name_pl": "Góry", "rule_pl": f"Odchylenie standardowe wysokości {MOUNTAINS_STD_M} m lub więcej albo średnia wysokość {MOUNTAINS_MEAN_M} m lub więcej.", "rule": f"Elevation standard deviation of {MOUNTAINS_STD_M} m or more, or mean elevation of {MOUNTAINS_MEAN_M} m or more."},
    {"id": PEAKS, "name": "Peaks", "name_pl": "Szczyty", "rule_pl": f"Góry, których najwyższy punkt próbny sięga {PEAKS_MAX_M} m, powyżej granicy lasu (Tatry, Babia Góra, Pilsko, Śnieżka).", "rule": f"Mountains whose highest sample reaches {PEAKS_MAX_M:,} m, above the tree line (the Tatra, Babia Góra, Pilsko, Śnieżka)."},
]
RELIEF_NOTE_PL = (
    f"Z próbek ETOPO 2022 co 30 sekund łuku (około 0,9 km północ–południe, 0,6 km wschód–zachód; około 100 na heks) "
    f"na wysokości co najmniej {LAND_MIN_ALT_M} m, więc laguny i dno morskie się nie liczą; jeśli żadna próbka nie spełnia "
    "tego warunku, używa się wszystkich. Heksy wodne są zawsze równinne."
)
RELIEF_NOTE = (
    f"From ETOPO 2022 samples every 30 arc-seconds (about 0.9 km north-south, 0.6 km east-west; around 100 per hex) at "
    f"altitude of {LAND_MIN_ALT_M} m or more, so lagoons and sea floor don't count; all samples are used if none qualify. "
    "Water hexes are always flat."
)

URBAN_MIN_PCT = 35
COVER_PL = {
    0: ("Brak", "Woda, ląd zagraniczny albo brak punktów CORINE na lądzie."),
    1: ("Las liściasty", "Las (311+312+313) to największa grupa, a las liściasty (311) największy typ lasu."),
    2: ("Las iglasty", "Las to największa grupa, a las iglasty (312) największy typ lasu."),
    3: ("Las mieszany", "Las to największa grupa, a las mieszany (313) największy typ lasu."),
    4: ("Zarośla", "Wrzosowiska (322) i lasy oraz zarośla przejściowe (324) to największa grupa."),
    5: ("Łąki", "Murawy naturalne (321) i zieleń miejska oraz tereny sportowe (141, 142) to największa grupa."),
    6: ("Pastwiska", "Pastwiska (231) to największa grupa."),
    7: ("Grunty orne", "Grunty orne (211), sady i plantacje jagodowe (222), uprawy złożone (242) i tereny rolne z roślinnością naturalną (243) to największa grupa."),
    8: ("Mokradła", "Bagna śródlądowe (411) i torfowiska (412) to największa grupa."),
    9: ("Zabudowa", f"Tereny zabudowane (111, 112, 121, 122, 123, 124, 133) to co najmniej {URBAN_MIN_PCT}% lądu heksa, bez względu na resztę."),
    10: ("Tereny nieużytkowe", "Kopalnie, zwałowiska, piaski, skały i tereny wypalone (131, 132, 331–334) to największa grupa."),
    11: ("Lód i śnieg", "Lodowce i wieczny śnieg (335) to największa grupa (w Polsce ich nie ma)."),
}
COVER = [
    (1, "forest_deciduous", "Deciduous forest", "#4f7a35", [311], "Forest (311+312+313) is the largest group and broad-leaved forest (311) the largest forest type."),
    (2, "forest_evergreen", "Conifer forest", "#2f5a3a", [312], "Forest is the largest group and coniferous forest (312) the largest forest type."),
    (3, "forest_mixed", "Mixed forest", "#43703f", [313], "Forest is the largest group and mixed forest (313) the largest forest type."),
    (4, "scrub", "Scrub", "#9fa069", [322, 324], "Moors and heathland (322) plus transitional woodland-shrub (324) is the largest group."),
    (5, "grassland", "Grassland", "#9fb35a", [321, 141, 142], "Natural grassland (321) plus urban green and sports areas (141, 142) is the largest group."),
    (6, "pasture", "Pasture", "#8fb04e", [231], "Pastures (231) is the largest group."),
    (7, "cropland", "Cropland", "#c2b84e", [211, 222, 242, 243], "Arable land (211), orchards and berry plantations (222), complex cultivation (242) and farmland with natural vegetation (243) is the largest group."),
    (8, "wetland", "Wetland", "#4f8a6e", [411, 412], "Inland marshes (411) plus peat bogs (412) is the largest group."),
    (9, "urban", "Urban", "#8a8378", [111, 112, 121, 122, 123, 124, 133], f"Built-up land (111, 112, 121, 122, 123, 124, 133) is at least {URBAN_MIN_PCT}% of the hex's land, whatever else is there."),
    (10, "barren", "Barren", "#bfae95", [131, 132, 331, 332, 333, 334], "Mines, dumps, sand, rock and burnt areas (131, 132, 331-334) is the largest group."),
    (11, "ice", "Ice & snow", "#e8eef2", [335], "Glaciers and perpetual snow (335) is the largest group (none in Poland)."),
]
def _dec(text: str) -> str:
    return text.replace(".", ",")


COVER_NOTE_PL = (
    "Z CORINE Land Cover 2018 (najmniejsza jednostka kartowania 25 ha), próbkowane na siatce 0,5 km wewnątrz każdego polskiego "
    "heksa lądowego (około 260 punktów). Woda (511, 512, 521, 523) i piksele bez danych są pomijane; udziały liczy się z "
    "pozostałych punktów lądowych, zaokrąglonych do pełnych procent, a próg zabudowy stosuje się do zaokrąglonego udziału "
    "terenów zabudowanych. Dane kończą się około 1 km za granicą, więc heksy zagraniczne i jeziorne mają pokrycie 0 (brak)."
)
COVER_NOTE = (
    "From CORINE Land Cover 2018 (25 ha minimum mapping unit), sampled on a 0.5 km lattice inside each Polish land hex "
    "(about 260 points). Water (511, 512, 521, 523) and no-data pixels are ignored; shares are of the remaining land "
    "points, rounded to whole percent, and the urban threshold is applied to the rounded built-up share. The data stop "
    "about 1 km beyond the border, so foreign hexes and lake hexes have cover 0 (none)."
)
FOREST_ID = {311: 1, 312: 2, 313: 3}
GROUP_ID = {"scrub": 4, "grassland": 5, "pasture": 6, "cropland": 7, "wetland": 8, "barren": 10, "ice": 11}
URBAN_ID = 9
GROUPS = {
    "forest": (311, 312, 313), "scrub": (322, 324), "grassland": (321, 141, 142), "pasture": (231,),
    "cropland": (211, 222, 242, 243), "wetland": (411, 412), "barren": (131, 132, 331, 332, 333, 334), "ice": (335,),
}
URBAN_CODES = (111, 112, 121, 122, 123, 124, 133)
PCT = {
    "forest": (311, 312, 313), "crop": (211, 222, 242, 243), "pasture": (231,), "grass": (321, 141, 142),
    "shrub": (322, 324), "wetland": (411, 412), "developed": URBAN_CODES, "urban_fabric": (111, 112),
}
CLC_WATER = (511, 512, 521, 523)
CLC_STEP_KM = 0.5

SPIT_POINTS = 37
SPIT_MIN_SHARE = 0.02

RIVER_MIN_KM = 100.0
RIVER_SIMPLIFY_KM = 2.0
RIVER_RANK1 = {"1": "Odra", "2": "Wisła"}
RIVER_JOIN_GAP_KM = 30.0
RIVER_RANK2 = ("Warta", "Bug", "Narew", "San", "Pilica", "Noteć")
RIVER_NOTE_PL = (
    "Łańcuchy rzek z BDOO (OT_SWRS_L). Ranga 1: najdłuższy łańcuch Wisły (MPHP 2) i Odry (MPHP 1); do Odry doklejane są od jej dolnego końca pozostałe łańcuchy MPHP 1 (granica z Niemcami i Odra Wschodnia w okolicach Szczecina, w BDOO tylko we fragmentach), każdy do najbliższego końca, prostą nie dłuższą niż "
    f"{RIVER_JOIN_GAP_KM:g} km. Ranga 2: główne dopływy "
    f"{', '.join(RIVER_RANK2)} (ich łańcuchy co najmniej {RIVER_MIN_KM:g} km). Ranga 3: każdy inny łańcuch co najmniej "
    f"{RIVER_MIN_KM:g} km. Punkty w km mapy, przerzedzone do wierzchołków oddalonych od siebie co najmniej {_dec(f'{RIVER_SIMPLIFY_KM:g}')} km."
)
RIVER_NOTE = (
    "BDOO river chains (OT_SWRS_L). Rank 1: the longest chain of the Vistula (MPHP 2) and the Odra (MPHP 1); the other MPHP 1 chains (the border with Germany and the Odra Wschodnia near Szczecin, which BDOO holds only in pieces) are appended to the Odra from its lower end, each at the nearest of its ends by a straight line of at most "
    f"{RIVER_JOIN_GAP_KM:g} km. Rank 2: the "
    f"main tributaries {', '.join(RIVER_RANK2)} (their chains of at least {RIVER_MIN_KM:g} km). Rank 3: every other chain of "
    f"at least {RIVER_MIN_KM:g} km. Points are in map km, thinned to vertices at least {RIVER_SIMPLIFY_KM:g} km apart."
)
LAKE_NOTE_PL = (
    f"Jeziora i zbiorniki z BDOO (stojąca woda) o powierzchni co najmniej {MIN_LAKE_KM2:g} km². Zarys jeziora to zewnętrzny pierścień "
    "poligonu (jego największy zewnętrzny pierścień), zamknięty, w km mapy, przerzedzony do wierzchołków oddalonych od "
    "siebie co najmniej 0,5 km; wyspy nie są wycinane."
)
LAKE_NOTE = (
    f"BDOO lakes and reservoirs (standing water) of at least {MIN_LAKE_KM2:g} km². The lake outline is the outer ring of the polygon "
    "(its largest exterior ring), closed, in map km, thinned to vertices at least 0.5 km apart; islands are not cut out."
)
RELIEF_KM_PER_PX = 0.5
RELIEF_AZIMUTH, RELIEF_ALTITUDE, RELIEF_Z_FACTOR = 315, 45, 2
RELIEF_SOURCE = "ETOPO 2022 (15 arc-second grid)"
SPIT_STEP_KM = 0.05
SPIT_MIN_VERTEX_KM = 0.2
SPIT_MIN_RING_KM2 = 0.05
SPITS_NOTE_PL = (
    f"Heksy morskie lub zalewowe (nie jeziora), w których co najmniej {SPIT_MIN_SHARE:.0%} z {SPIT_POINTS} równomiernie "
    "rozłożonych punktów leży na lądzie polskim (poligon województwa poza wodami wewnętrznymi morza): Mierzeja Helska, "
    "Mierzeja Wiślana i podobne mierzeje (np. Kurońska) oraz wały plażowe węższe niż heks. Udział lądu to udział tych "
    "punktów; heks z mniejszym udziałem, ale przylegający do lądu albo do innej mierzei, też wchodzi, gdy pola jego zarysów "
    f"(zarysy opisane niżej) to co najmniej {SPIT_MIN_SHARE:.0%} sześciokąta (wąska szyja między punktami próbnymi); wtedy udział lądu to ten udział pola. Zarysy lądu heksa to polski ląd heksa (poligony województw bez wód wewnętrznych morza) jako zarysy w km mapy: maskę "
    f"lądu próbkuje się co {SPIT_STEP_KM * 1000:g} m, jej zewnętrzne zarysy są śledzone, przycinane do sześciokąta "
    f"(Sutherland-Hodgman) i przerzedzane do wierzchołków oddalonych od siebie co najmniej {_dec(f'{SPIT_MIN_VERTEX_KM:g}')} km; "
    f"zarysy poniżej {_dec(f'{SPIT_MIN_RING_KM2:g}')} km² są pomijane; każdy pierścień jest zamknięty."
)
SPITS_NOTE = (
    f"Sea or lagoon hexes (not lakes) where at least {SPIT_MIN_SHARE:.0%} of {SPIT_POINTS} evenly spread points fall on Polish "
    "land (voivodeship polygon outside the internal marine waters): the Hel, Vistula and Curonian-style spits and "
    "barrier beaches that are narrower than a hex. The land share is the share of those points; a hex with a smaller share "
    f"that touches land or another spit also qualifies when the area of its land outlines (described below) is at least {SPIT_MIN_SHARE:.0%} of the hexagon "
    "(a narrow neck that falls between the sample points), and its land share is that area share. The land outlines of the hex are the Polish land "
    f"of the hex (voivodeship polygons minus the internal marine waters) as outlines in map km: the land mask is sampled every "
    f"{SPIT_STEP_KM * 1000:g} m, its outer outlines are traced, clipped to the hexagon (Sutherland-Hodgman), thinned to vertices at "
    f"least {SPIT_MIN_VERTEX_KM:g} km apart; outlines under {SPIT_MIN_RING_KM2:g} km² are dropped; every ring is closed."
)


class StripShape:
    def __init__(self, rings, strip_km: float = 0.5):
        self.strip = strip_km
        self.strips: dict[int, array] = defaultdict(lambda: array("d"))
        xs, ys = [], []
        for ring in rings:
            if len(ring) < 3:
                continue
            xs.extend(p[0] for p in ring)
            ys.extend(p[1] for p in ring)
            for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
                if ay == by:
                    continue
                lo, hi = (ay, by) if ay < by else (by, ay)
                for s in range(int(lo // strip_km), int(hi // strip_km) + 1):
                    self.strips[s].extend((ax, ay, bx, by))
        self.bbox = (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 0, 0)

    def contains(self, x: float, y: float) -> bool:
        x0, y0, x1, y1 = self.bbox
        if x < x0 or x > x1 or y < y0 or y > y1:
            return False
        edges = self.strips.get(int(y // self.strip))
        if edges is None:
            return False
        inside = False
        it = iter(edges)
        for ax, ay, bx, by in zip(it, it, it, it):
            if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
                inside = not inside
        return inside


def classify_relief(mean: float, std: float, top: float) -> int:
    if std >= MOUNTAINS_STD_M or mean >= MOUNTAINS_MEAN_M:
        return PEAKS if top >= PEAKS_MAX_M else MOUNTAINS
    if std >= HILLS_STD_M:
        return HILLS
    return FLAT


def dominant_cover(counts: Counter, land: int) -> int:
    if not land:
        return 0
    if round(100 * sum(counts[c] for c in URBAN_CODES) / land) >= URBAN_MIN_PCT:
        return URBAN_ID
    best, best_n = None, 0
    for g, codes in GROUPS.items():
        n = sum(counts[c] for c in codes)
        if n > best_n:
            best, best_n = g, n
    if best is None:
        return 0
    if best == "forest":
        return FOREST_ID[max((311, 312, 313), key=lambda c: counts[c])]
    return GROUP_ID[best]


def simplify(points: list[tuple[float, float]], min_km: float) -> list[tuple[float, float]]:
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= min_km:
            out.append(p)
    out.append(points[-1])
    return out


def hex_lattice(radius: float, step: float) -> list[tuple[float, float]]:
    half_w = SQRT3 / 2 * radius
    n = int(radius // step) + 1
    out = []
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            x, y = (ix + 0.5) * step, (iy + 0.5) * step
            if abs(x) <= half_w and abs(y) <= radius - abs(x) / SQRT3:
                out.append((x, y))
    return out


def join_river(main, pieces, max_gap_km):
    gap = lambda a, b: math.hypot((a[0] - b[0]) * math.cos(math.radians((a[1] + b[1]) / 2)), a[1] - b[1]) * 111.195
    chain, left, used = list(main), dict(enumerate(pieces)), []
    while left:
        d, k, flip = min((gap(chain[-1], p[e]), k, e == -1) for k, p in left.items() for e in (0, -1))
        if d > max_gap_km:
            break
        piece = left.pop(k)
        chain += piece[::-1] if flip else piece
        used.append(k)
    return chain, used


def spit_lattice(radius: float) -> list[tuple[float, float]]:
    spacing = math.sqrt(1.5 * SQRT3 * radius**2 / (SPIT_POINTS * SQRT3 / 2))
    size = spacing / SQRT3
    return [
        (SQRT3 * size * (q + r / 2), 1.5 * size * r)
        for r in range(-3, 4)
        for q in range(-3, 4)
        if abs(q + r) <= 3
    ]


def majority(values: list, centre) -> object:
    counts = Counter(values)
    top = max(counts.values())
    tied = [v for v in counts if counts[v] == top]
    return centre if centre in tied else tied[0]


def ring_area(ring) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2


def is_inland_water(below_sea: int, samples: int) -> bool:
    return samples > 0 and below_sea < INLAND_BELOW_SEA * samples


def hex_corners(cx: float, cy: float, radius: float) -> list[tuple[float, float]]:
    return [(cx + radius * math.cos(math.radians(60 * k - 30)), cy + radius * math.sin(math.radians(60 * k - 30))) for k in range(6)]


def clip_to_hex(ring, hexagon) -> list[tuple[float, float]]:
    mx = sum(p[0] for p in hexagon) / len(hexagon)
    my = sum(p[1] for p in hexagon) / len(hexagon)
    out = list(ring)
    for a, b in zip(hexagon, hexagon[1:] + hexagon[:1]):
        ex, ey = b[0] - a[0], b[1] - a[1]
        sign = 1.0 if ex * (my - a[1]) - ey * (mx - a[0]) > 0 else -1.0

        def side(p):
            return sign * (ex * (p[1] - a[1]) - ey * (p[0] - a[0]))

        src, out = out, []
        for p, q in zip(src, src[1:] + src[:1]):
            sp, sq = side(p), side(q)
            if sp >= 0:
                out.append(p)
            if (sp >= 0) != (sq >= 0):
                t = sp / (sp - sq)
                out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
        if not out:
            return []
    return out


def inside_hex(x: float, y: float, hexagon, tol: float = 0.0) -> bool:
    mx = sum(p[0] for p in hexagon) / len(hexagon)
    my = sum(p[1] for p in hexagon) / len(hexagon)
    for a, b in zip(hexagon, hexagon[1:] + hexagon[:1]):
        ex, ey = b[0] - a[0], b[1] - a[1]
        sign = 1.0 if ex * (my - a[1]) - ey * (mx - a[0]) > 0 else -1.0
        if sign * (ex * (y - a[1]) - ey * (x - a[0])) / math.hypot(ex, ey) < -tol:
            return False
    return True


def trace_rings(mask, x0: float, y0: float, x1: float, y1: float, step: float) -> list[list[tuple[float, float]]]:
    nx, ny = math.ceil((x1 - x0) / step) + 2, math.ceil((y1 - y0) / step) + 2
    x0, y0 = x0 - step, y0 - step
    val = [
        [0 < i < nx and 0 < j < ny and bool(mask(x0 + i * step, y0 + j * step)) for i in range(nx + 1)]
        for j in range(ny + 1)
    ]
    nxt: dict[tuple[int, int], tuple[int, int]] = {}
    for j in range(ny):
        for i in range(nx):
            c = (val[j][i], val[j][i + 1], val[j + 1][i + 1], val[j + 1][i])
            if all(c) or not any(c):
                continue
            edges = ((2 * i + 1, 2 * j), (2 * i + 2, 2 * j + 1), (2 * i + 1, 2 * j + 2), (2 * i, 2 * j + 1))
            cross = [(k, c[k]) for k in range(4) if c[k] != c[(k + 1) % 4]]
            for n, (k, leaving) in enumerate(cross):
                if not leaving:
                    nxt[edges[k]] = edges[cross[(n + 1) % len(cross)][0]]
    rings, seen = [], set()
    for start in nxt:
        if start in seen:
            continue
        ring, node = [], start
        while node not in seen:
            seen.add(node)
            ring.append(node)
            node = nxt[node]
        pts = [(x0 + n[0] * step / 2, y0 + n[1] * step / 2) for n in ring]
        if len(pts) >= 3 and sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) < 0:
            rings.append(pts + pts[:1])
    return rings


def bilinear(rows, x: float, y: float) -> float:
    h, w = len(rows), len(rows[0])
    x = min(max(x, 0.0), w - 1.0)
    y = min(max(y, 0.0), h - 1.0)
    i, j = min(int(x), w - 2), min(int(y), h - 2)
    fx, fy = x - i, y - j
    top = rows[j][i] * (1 - fx) + rows[j][i + 1] * fx
    bottom = rows[j + 1][i] * (1 - fx) + rows[j + 1][i + 1] * fx
    return top * (1 - fy) + bottom * fy


def hillshade(heights, step_m: float) -> list[list[int]]:
    az, alt = math.radians(RELIEF_AZIMUTH), math.radians(RELIEF_ALTITUDE)
    lx, ly, lz = math.cos(alt) * math.sin(az), math.cos(alt) * math.cos(az), math.sin(alt)
    scale = 128 / lz
    h, w = len(heights), len(heights[0])
    out = []
    for j in range(h):
        up, down = heights[max(j - 1, 0)], heights[min(j + 1, h - 1)]
        dj = (min(j + 1, h - 1) - max(j - 1, 0)) * step_m
        row, grey = heights[j], []
        for i in range(w):
            i0, i1 = max(i - 1, 0), min(i + 1, w - 1)
            nx = -RELIEF_Z_FACTOR * (row[i1] - row[i0]) / ((i1 - i0) * step_m)
            ny = RELIEF_Z_FACTOR * (down[i] - up[i]) / dj
            shade = (nx * lx + ny * ly + lz) / math.sqrt(nx * nx + ny * ny + 1)
            grey.append(min(255, max(0, round(scale * shade))))
        out.append(grey)
    return out


def load_etopo_full() -> list[array]:
    rows: list[array] = []
    for top, bottom, name in pl_etopo._bands():
        with open(RAW / "pl_etopo" / name) as f:
            header = {}
            for _ in range(6):
                key, value = f.readline().split()
                header[key.lower()] = float(value)
            nodata = header["nodata_value"]
            for line in f:
                rows.append(array("f", (0.0 if (v := float(t)) == nodata else v for t in line.split())))
    return rows


def build_relief_image(etopo_rows, water, width_km: float, height_km: float) -> dict:
    t0 = time.time()
    px = RELIEF_KM_PER_PX
    w, h = math.ceil(width_km / px), math.ceil(height_km / px)
    n_lat_top, n_lon0 = pl_etopo.N_LAT[1], pl_etopo.N_LON[0]
    per_deg = pl_etopo.PER_DEG
    inverse = PROJECTION.inverse
    cell_at = GRID.cell_at
    n_rows, n_cols = len(etopo_rows), len(etopo_rows[0])
    heights, alpha, outside = [], [], set()
    for j in range(h):
        y = (j + 0.5) * px
        hrow, arow = [], bytearray(w)
        for i in range(w):
            x = (i + 0.5) * px
            lon, lat = inverse(x, y)
            fx, fy = lon * per_deg - 0.5 - n_lon0, n_lat_top - (lat * per_deg - 0.5)
            hrow.append(max(0.0, bilinear(etopo_rows, fx, fy)))
            if not (0 <= fx <= n_cols - 1 and 0 <= fy <= n_rows - 1):
                outside.add((i, j))
            c = cell_at(x, y)
            if c >= 0 and water[c] == LAND:
                arow[i] = 255
        heights.append(hrow)
        alpha.append(arow)
    grey = hillshade(heights, px * 1000)
    for i, j in outside:
        grey[j][i] = 128
    rows = []
    for g, a in zip(grey, alpha):
        row = bytearray(2 * w)
        row[0::2] = bytes(g)
        row[1::2] = a
        rows.append(bytes(row))
    path = WEB_DATA / "relief.png"
    write_png(path, w, h, rows, "LA")
    print(f"    relief.png {w}×{h}, {path.stat().st_size / 1e6:.2f} MB in {time.time() - t0:.0f} s")
    return {
        "file": "relief.png", "width": w, "height": h, "km_per_px": px, "x0": 0, "y0": 0,
        "azimuth": RELIEF_AZIMUTH, "altitude": RELIEF_ALTITUDE, "z_factor": RELIEF_Z_FACTOR, "source": RELIEF_SOURCE,
    }


def build() -> None:
    prg = load_interim("pl_prg")
    ne = load_interim("natural_earth")
    etopo = load_interim("pl_etopo")
    clc = load_interim("pl_clc")
    bdoo = load_interim("pl_bdoo")

    grid, proj = GRID, PROJECTION
    radius = grid.radius
    print(f"    grid {grid.cols}×{grid.rows} = {grid.size} hexes of {radius:g} km")
    states = prg["states"]
    counties = sorted(prg["counties"], key=lambda c: c["geoid"])
    powiaty = sorted(p["teryt"] for p in prg["powiaty"])
    powiat_idx = {t: k for k, t in enumerate(powiaty)}

    def shape(rings):
        return StripShape([[proj(lon, lat) for lon, lat in r] for r in rings])

    state_idx = ShapeIndex([shape(s["rings"]) for s in states], cell_km=100)
    inland_idx = ShapeIndex([shape(prg["inland_waters"])], cell_km=100)
    lagoon_idx = ShapeIndex([shape(l["rings"]) for l in ne["lakes"]], cell_km=100)
    county_idx = ShapeIndex([shape(c["rings"]) for c in counties], cell_km=40)
    foreign_idx = ShapeIndex([shape(c["rings"]) for c in ne["countries"]], cell_km=100)
    lakes = [l for l in bdoo["lakes"] if l["area_km2"] >= 1.0]
    lake_idx = ShapeIndex([shape(l["rings"]) for l in lakes], cell_km=40)

    stats_all = [[0, 0.0, 0.0] for _ in range(grid.size)]
    stats_land = [[0, 0.0, 0.0] for _ in range(grid.size)]
    samples_land = [[] for _ in range(grid.size)]
    below_sea = [0] * grid.size
    below_sum = [0.0] * grid.size
    for i, row in enumerate(etopo["alt"]):
        lat = etopo["lat0"] - i * etopo["dlat"]
        for j, alt in enumerate(row):
            if alt is None:
                continue
            c = grid.cell_at(*proj(etopo["lon0"] + j * etopo["dlon"], lat))
            if c < 0:
                continue
            if alt < 0:
                below_sea[c] += 1
                below_sum[c] += alt
            for st in (stats_all[c], stats_land[c]) if alt >= LAND_MIN_ALT_M else (stats_all[c],):
                st[0] += 1
                st[1] += alt
                st[2] += alt * alt
            if alt >= LAND_MIN_ALT_M:
                samples_land[c].append(alt)

    def mean_std(st):
        n, s1, s2 = st
        if not n:
            return None, None
        m = s1 / n
        return m, math.sqrt(max(0.0, s2 / n - m * m))

    offsets = [(0.0, 0.0)] + [
        (SAMPLE_FRACTION * radius * math.cos(math.radians(60 * k - 30)), SAMPLE_FRACTION * radius * math.sin(math.radians(60 * k - 30)))
        for k in range(6)
    ]
    owner = [WATER] * grid.size
    water = [OCEAN] * grid.size
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        n_lagoon = n_lake = 0
        pl, n_foreign, centre = [], 0, -1
        for k, (dx, dy) in enumerate(offsets):
            x, y = cx + dx, cy + dy
            in_pl_waters = inland_idx.locate(x, y) >= 0
            lagoon = in_pl_waters or lagoon_idx.locate(x, y) >= 0
            n_lagoon += lagoon
            n_lake += lake_idx.locate(x, y) >= 0
            s = -1 if in_pl_waters else state_idx.locate(x, y)
            if s >= 0:
                pl.append(s)
                if k == 0:
                    centre = s
            elif foreign_idx.locate(x, y) >= 0:
                n_foreign += 1
        if n_lagoon >= MIN_POINTS:
            water[i] = COAST
        elif n_lake >= MIN_POINTS:
            water[i] = LAKE
        elif len(pl) >= MIN_POINTS:
            owner[i], water[i] = majority(pl, centre), LAND
        elif n_foreign >= MIN_POINTS:
            owner[i], water[i] = FOREIGN, LAND
        elif len(pl) + n_foreign >= MIN_POINTS:
            owner[i], water[i] = (majority(pl, centre), LAND) if len(pl) >= n_foreign else (FOREIGN, LAND)

    county = [-1] * grid.size
    county_samples: list[list[int]] = [[] for _ in range(grid.size)]
    for i in range(grid.size):
        if owner[i] >= 0:
            cx, cy = grid.center(*grid.col_row(i))
            county_samples[i] = [county_idx.locate(cx + dx, cy + dy) for dx, dy in offsets]
    borrowed = 0
    for i in range(grid.size):
        smp = county_samples[i]
        if smp and max(smp) < 0:
            nb = [k for j in grid.neighbours(i) if owner[j] == owner[i] for k in county_samples[j] if k >= 0]
            if nb:
                smp[0] = Counter(nb).most_common(1)[0][0]
                borrowed += 1
    county_state = [c["state_fips"] for c in counties]
    off_state = 0
    for i, smp in enumerate(county_samples):
        valid = [k for k in smp if k >= 0]
        if not valid:
            continue
        same = [k for k in valid if county_state[k] == states[owner[i]]["fips"]]
        pool = same or valid
        county[i] = smp[0] if smp[0] in pool else Counter(pool).most_common(1)[0][0]
        off_state += not same
    print(f"    {borrowed} Polish hexes borrowed a neighbour's gmina; {off_state} have no gmina in their own voivodeship")

    inland_water = [i for i in range(grid.size) if water[i] == OCEAN and is_inland_water(below_sea[i], stats_all[i][0])]
    for i in inland_water:
        water[i] = LAKE
    print(f"    {len(inland_water)} inland water hexes outside the lake test got the lake class")

    elev = [0] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0] * grid.size
    no_elev = 0
    for i in range(grid.size):
        if water[i] == LAND:
            m, sd = mean_std(stats_land[i])
            if m is None:
                m, sd = mean_std(stats_all[i])
                m = None if m is None else max(m, 0.0)
            if m is None:
                no_elev += 1
                continue
            elev[i] = round(m)
            top = max(samples_land[i]) if samples_land[i] else m
            relief[i] = classify_relief(max(m, 0.0), sd, top)
            elev_max[i] = max(0, round(top))
        else:
            m, _ = mean_std(stats_all[i])
            if m is None:
                no_elev += 1
                elev[i] = -4000
            elif water[i] != LAKE and below_sea[i]:
                elev[i] = round(below_sum[i] / below_sea[i])
            else:
                elev[i] = min(round(m), 0)
    for i in range(grid.size):
        if water[i] == OCEAN:
            near_land = any(water[j] == LAND for j in grid.neighbours(i))
            water[i] = COAST if near_land or elev[i] > COAST_DEPTH_M else OCEAN
    print(f"    {no_elev} hexes without elevation samples")

    lattice37 = spit_lattice(radius)

    def spit_rings(i):
        cx, cy = grid.center(*grid.col_row(i))
        hexagon = hex_corners(cx, cy, radius)
        half_w = SQRT3 / 2 * radius
        land = lambda x, y: inland_idx.locate(x, y) < 0 and state_idx.locate(x, y) >= 0
        out = []
        for ring in trace_rings(land, cx - half_w - 0.3, cy - radius - 0.3, cx + half_w + 0.3, cy + radius + 0.3, SPIT_STEP_KM):
            clipped = clip_to_hex(ring[:-1], hexagon)
            if len(clipped) < 3 or ring_area(clipped) < SPIT_MIN_RING_KM2:
                continue
            pts = simplify(clipped + clipped[:1], SPIT_MIN_VERTEX_KM)
            if len(pts) > 4 and math.dist(pts[-2], pts[0]) < SPIT_MIN_VERTEX_KM:
                del pts[-2]
            if len(pts) >= 4 and ring_area(pts[:-1]) >= SPIT_MIN_RING_KM2:
                out.append([round(v, 3) for p in pts for v in p])
        return out

    spits, thin_candidates = [], []
    for i in range(grid.size):
        if water[i] not in (OCEAN, COAST):
            continue
        cx, cy = grid.center(*grid.col_row(i))
        on_land = 0
        for dx, dy in lattice37:
            x, y = cx + dx, cy + dy
            on_land += inland_idx.locate(x, y) < 0 and state_idx.locate(x, y) >= 0
        share = on_land / len(lattice37)
        if share >= SPIT_MIN_SHARE:
            spits.append({"cell": i, "land_share": round(share, 3), "rings": spit_rings(i)})
        else:
            thin_candidates.append(i)
    held = {sp["cell"] for sp in spits}
    hex_area = 1.5 * SQRT3 * radius**2
    for i in thin_candidates:
        if not any(water[j] == LAND or j in held for j in grid.neighbours(i)):
            continue
        rings = spit_rings(i)
        area = sum(ring_area(list(zip(r[0:-2:2], r[1:-2:2]))) for r in rings)
        if area / hex_area >= SPIT_MIN_SHARE:
            spits.append({"cell": i, "land_share": round(area / hex_area, 3), "rings": rings})
    spits.sort(key=lambda sp: sp["cell"])
    print(f"    {len(spits)} spit hexes, {sum(len(sp['rings']) for sp in spits)} rings")

    rows, legend = clc["rows"], clc["legend"]
    lon0, lat0, dlon, dlat = clc["lon0"], clc["lat0"], clc["dlon"], clc["dlat"]
    ncols, nrows = clc["cols"], len(rows)
    lattice = hex_lattice(radius, CLC_STEP_KM)
    cover = [0] * grid.size
    pct = {k: [0] * grid.size for k in PCT}
    no_cover = 0
    polish_points = polish_nodata = 0
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        chars: Counter = Counter()
        for ox, oy in lattice:
            lon, lat = proj.inverse(cx + ox, cy + oy)
            c, r = math.floor((lon - lon0) / dlon), math.floor((lat0 - lat) / dlat)
            ch = rows[r][c] if 0 <= c < ncols and 0 <= r < nrows else clc["nodata"]
            if ch != clc["nodata"]:
                chars[ch] += 1
            if inland_idx.locate(cx + ox, cy + oy) < 0 and state_idx.locate(cx + ox, cy + oy) >= 0:
                polish_points += 1
                polish_nodata += ch == clc["nodata"]
        counts = Counter({legend[ch]: n for ch, n in chars.items() if ch in legend})
        land = sum(n for code, n in counts.items() if code not in CLC_WATER)
        cover[i] = dominant_cover(counts, land)
        if not land:
            no_cover += 1
            continue
        for k, codes in PCT.items():
            pct[k][i] = round(100 * sum(counts[c] for c in codes) / land)
    nodata_pct = 100 * polish_nodata / polish_points
    print(f"    {len(lattice)} CORINE points per hex; {no_cover} Polish hexes without land-cover samples; {nodata_pct:.2f}% of Polish land points have no class")
    cover_note_pl = (
        COVER_NOTE_PL + f" {_dec(f'{nodata_pct:.2f}')}% z {polish_points} punktów siatki na lądzie polskim trafia na piksel bez klasy. "
        "Przed naprawą rastra ten udział wynosił 1,8%: usługa GIOŚ upraszcza każdy poligon osobno (0,001 stopnia), co zostawia "
        "między sąsiadami paski o szerokości 1–2 pikseli, a przygotowanie danych CORINE je teraz zamyka (patrz wpis CORINE w źródłach). Co zostało, leży poza "
        "danymi, które kończą się około 1 km za granicą; takie punkty są pomijane jak woda."
    )
    cover_note = (
        COVER_NOTE + f" {nodata_pct:.2f}% of the {polish_points:,} lattice points on Polish land fall on a pixel with no class. "
        "That share was 1.8% before the raster was repaired: the GIOŚ service simplifies every polygon separately "
        "(0.001 degrees), which leaves 1-2 pixel slivers between neighbours, and the CORINE preparation now closes them (see the CORINE entry in the sources). "
        "What is left lies beyond the data, which stop about 1 km outside the border; such points are ignored like water."
    )

    def km(coords):
        return sum(math.hypot((a[0] - b[0]) * math.cos(math.radians((a[1] + b[1]) / 2)), a[1] - b[1]) for a, b in zip(coords, coords[1:])) * 111.195

    main_chain: dict[str, int] = {}
    chains = []
    for k, r in enumerate(bdoo["rivers"]):
        length = km(r["coords"])
        chains.append((length, r))
        mphp = r["mphp"]
        if mphp in RIVER_RANK1 and r["name"] == RIVER_RANK1[mphp] and (mphp not in main_chain or length > chains[main_chain[mphp]][0]):
            main_chain[mphp] = k
    odra = main_chain.get("1")
    joined_odra = None
    if odra is not None:
        others = [k for k, (_, r) in enumerate(chains) if r["mphp"] == "1" and k != odra and r["coords"]]
        joined_odra, used = join_river(chains[odra][1]["coords"], [chains[k][1]["coords"] for k in others], RIVER_JOIN_GAP_KM)
        gone = {others[u] for u in used}
        chains = [c for k, c in enumerate(chains) if k not in gone]
        main_chain = {m: k - sum(g < k for g in gone) for m, k in main_chain.items()}
    rank1 = set(main_chain.values())
    rivers = []
    for k, (length, r) in enumerate(chains):
        if k in rank1:
            rank = 1
        elif length >= RIVER_MIN_KM:
            rank = 2 if r["name"] in RIVER_RANK2 else 3
        else:
            continue
        coords = joined_odra if joined_odra is not None and k == main_chain.get("1") else r["coords"]
        pts = simplify([proj(lon, lat) for lon, lat in coords], RIVER_SIMPLIFY_KM)
        if len(pts) >= 2:
            rivers.append({"name": r["name"], "rank": rank, "pts": [round(v, 1) for p in pts for v in p]})
    rivers.sort(key=lambda r: (r["rank"], -len(r["pts"])))

    lake_out = []
    for l in lakes:
        if l["area_km2"] < MIN_LAKE_KM2:
            continue
        ring = max(([proj(lon, lat) for lon, lat in r] for r in l["rings"]), key=ring_area)
        pts = simplify(ring, 0.5)
        lake_out.append({"name": l["name"], "area_km2": round(l["area_km2"], 1), "pts": [round(v, 1) for p in pts for v in p]})
    lake_out.sort(key=lambda l: -l["area_km2"])
    print(f"    {len(rivers)} river chains, {len(lake_out)} lakes of at least {MIN_LAKE_KM2:g} km²")

    cover_table = [{"id": 0, "key": "none", "name": "None", "name_pl": COVER_PL[0][0], "rule": "Water, foreign land, or no CORINE land points.", "rule_pl": COVER_PL[0][1]}] + [
        {"id": cid, "key": key, "name": name, "name_pl": COVER_PL[cid][0], "color": color, "clc": codes, "rule": rule, "rule_pl": COVER_PL[cid][1]}
        for cid, key, name, color, codes, rule in COVER
    ]
    tables = {
        "water": WATER_TABLE,
        "relief": RELIEF_TABLE,
        "cover": cover_table,
        "notes": {"water": WATER_NOTE, "relief": RELIEF_NOTE, "cover": cover_note, "rivers": RIVER_NOTE, "lakes": LAKE_NOTE, "spits": SPITS_NOTE},
        "notes_pl": {"water": WATER_NOTE_PL, "relief": RELIEF_NOTE_PL, "cover": cover_note_pl, "rivers": RIVER_NOTE_PL, "lakes": LAKE_NOTE_PL, "spits": SPITS_NOTE_PL},
    }
    width = (grid.cols + 0.5) * SQRT3 * radius
    height = (grid.rows - 1) * 1.5 * radius + 2 * radius
    relief_image = build_relief_image(load_etopo_full(), water, round(width, 1), round(height, 1))
    write_web(
        "world.json",
        {
            "version": 2,
            "grid": grid.to_dict(),
            "width": round(width, 1),
            "height": round(height, 1),
            "margin": proj.margin_x,
            "projection": proj.to_dict(),
            "owner": owner,
            "county": county,
            "elev": elev,
            "elev_max": elev_max,
            "water": water,
            "relief": relief,
            "cover": cover,
            "pct": pct,
            "tables": tables,
            "states": [{"fips": s["fips"], "abbr": s["abbr"], "name": s["name"]} for s in states],
            "counties": [{"geoid": c["geoid"], "name": c["name"], "powiat": c["powiat"], "type": c["type"]} for c in counties],
            "rivers": rivers,
            "lakes": lake_out,
            "spits": spits,
            "relief_image": relief_image,
        },
    )
    save_interim(
        "_world",
        {
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "owner": owner,
            "county": county,
            "county_samples": county_samples,
            "states": [s["fips"] for s in states],
            "counties": [c["geoid"] for c in counties],
            "powiaty": powiaty,
            "county_powiat": [powiat_idx[c["powiat"]] for c in counties],
            "water": water,
            "cover": cover,
            "pct": pct,
            "clc_nodata": {"samples": polish_points, "nodata": polish_nodata},
        },
    )
