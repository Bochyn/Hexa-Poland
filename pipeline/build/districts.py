from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.country import GRID, PROJECTION
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web
from ..sources.radon import rank_key as university_rank
from .seats import SEAT_BASIS, SEATS
from .world import CLC_STEP_KM, hex_lattice

REQUIRES = ["pl_gus_praca", "radon", "pl_prg", "pl_clc", "_world", "cities.json", "metros.json", "infrastructure.json", "resources.json", "military.json"]
PRODUCES = ["districts.json"]

MIN_LQ = 1.25
MIN_JOBS = 1000
MIN_SHARE = 0.01
SPECIALTY_LQ = 3.0
SPECIALTY_JOBS = 5000
SPECIALTY_SHARE = 0.005
MAX_PER_CITY = 5
TOP_SECTIONS = 6
BADGE_LQ = 6.0
BADGE_SHARE = 0.03
BADGE_PORT_TONS = 10_000_000
CLC_INDUSTRIAL = 121
BORDER_DEG = 0.002
MINE_TYPES = ("coal", "lignite", "copper", "salt")
DAM_TYPES = ("hydro", "pumped_storage")
PLANT_TYPES = ("coal_plant", "gas_plant")
SITE_SOURCES = ["radon", "clc_121", "gus_transport", "ourairports", "resources", "mon_garrison", "mon_airfield",
                "bdoo_range", "centre"]
SECTIONS = "ABCDEFGHIJKLMNOPQRS"

CENTRE_TESTED = ("commercial_hub", "theater_square", "entertainment_complex")
ENCAMPMENT_RULE = (
    "Cities are the 380 powiats. A garrison, airfield or landing site counts in the powiat of its place; a training "
    "ground counts in every powiat whose hexes it covers; landing sites and WOT units do not qualify a city by themselves, but both count in "
    "its installations. A place with a known point (Kraków-Balice) counts in the powiat of the gmina that holds the point. "
    "The site shown is the first garrison, else airfield, else training ground of the powiat. A city qualifies when its "
    "powiat holds such a site and MON counts at least 2 veterans per 1,000 residents (or at least 300 and at least 0.8 per "
    "1,000); from 5 per 1,000 it is a Fortress, else a Garrison.")
ENCAMPMENT_RULE_PL = (
    "Miasto to powiat. Garnizon, lotnisko lub lądowisko liczy się w powiecie swojej miejscowości, poligon w każdym powiecie, "
    "który pokrywa; lądowiska i jednostki WOT same nie kwalifikują miasta, ale wliczają się do jego obiektów. Miejsce o znanym "
    "położeniu (Kraków-Balice) liczy się w powiecie gminy, w której leży ten punkt. Pokazane miejsce to pierwszy garnizon, potem lotnisko, potem poligon powiatu. Miasto się kwalifikuje, "
    "gdy MON liczy co najmniej 2 weteranów na 1000 mieszkańców (albo 300 i 0,8 na 1000); od 5 na 1000 to Twierdza, "
    "w przeciwnym razie Garnizon.")

TEXTS = {
    "site_source.radon": {"en": "RAD-on, register of universities", "pl": "RAD-on, rejestr uczelni"},
    "site_source.clc_121": {"en": "CORINE Land Cover 2018, industrial and commercial units", "pl": "CORINE Land Cover 2018, tereny przemysłowe i handlowe"},
    "site_source.gus_transport": {"en": "GUS Transport 2025, seaports", "pl": "GUS Transport 2025, porty morskie"},
    "site_source.ourairports": {"en": "OurAirports, airport register", "pl": "OurAirports, rejestr lotnisk"},
    "site_source.resources": {"en": "resources layer (mines, power plants, dams)", "pl": "warstwa surowców (kopalnie, elektrownie, zapory)"},
    "site_source.mon_garrison": {"en": "Ministry of National Defence, garrisons", "pl": "Ministerstwo Obrony Narodowej, garnizony"},
    "site_source.mon_airfield": {"en": "Ministry of National Defence, airfields", "pl": "Ministerstwo Obrony Narodowej, lotniska wojskowe"},
    "site_source.bdoo_range": {"en": "BDOO, military training grounds", "pl": "BDOO, poligony wojskowe"},
    "site_source.centre": {"en": "city centre hex", "pl": "heks centrum miasta"},
    "rule.text": {"en": (
        "A district appears when the working residents in its PKD sections have a location quotient (the city's share of "
        "jobs in them divided by Poland's share) of at least 1.25 and number at least 1,000 or 1% of the city's jobs, or "
        "when one of its listed sections has a quotient of at least 3 with at least 5,000 jobs or 0.5% of the city's jobs "
        "(and never under 1,000). Districts are ranked by the jobs they hold above the national norm (jobs minus jobs "
        "divided by the quotient); at most 5 per city, register districts first. A metropolis adds up its member cities. "
        "Jobs are counted where people live (GUS, December 2025); the section is the employer's main activity, so "
        "residence stands for workplace. In a land powiat that measures commuters, who work in the neighbouring big city: "
        "so Financial centre, Theater square and Entertainment complex, which stand on the centre hex, are tested only in "
        "the 66 cities with powiat rights. Industrial zone needs a quotient of at least 1.25, or a mine of the powiat as a "
        "register object; a weak speciality alone is not enough. Aqueduct & dam needs a power plant or dam in the powiat. "
        "A section GUS withheld is left out of the sum and the value is a lower bound. "
        "Harbor, Aerodrome, Campus, Encampment and Government plaza have no quotient test: they exist because the port, "
        "airport, academic university, garrison or seat of government exists. Campus: a city has one when an academic "
        "university of the RAD-on register (type 'akademicka', not a vocational school) has its seat in the powiat; the "
        "quotient of sections J and M is shown for information. Government plaza stands in the 18 cities that seat a "
        "voivode (" + SEAT_BASIS["voivode"] + ") or a marshal (" + SEAT_BASIS["marshal"] + "), the capital among them. "
        "An airport stands in the one powiat that holds its point, never in a neighbour. The city type names the "
        "strongest district, or a district with a quotient of at least 6 and 3% of the city's jobs, or a port of at least "
        "10 million tonnes; the capital is always the Capital city."), "pl": (
        "Dzielnica pojawia się, gdy pracujący w jej sekcjach PKD mają iloraz lokalizacji (udział miasta w pracujących w tych "
        "sekcjach podzielony przez udział Polski) co najmniej 1,25 i liczą co najmniej 1000 osób albo 1% pracujących w "
        "mieście. Może też pojawić się, gdy jedna z wymienionych sekcji ma iloraz co najmniej 3 i co najmniej 5000 "
        "pracujących albo 0,5% pracujących w mieście (nigdy poniżej 1000). Dzielnice porządkuje liczba pracujących ponad "
        "normę krajową (pracujący minus pracujący podzieleni przez iloraz); najwyżej 5 na miasto, najpierw dzielnice z "
        "rejestru. Metropolia sumuje swoje miasta składowe. Pracujących liczymy tam, gdzie mieszkają (GUS, grudzień 2025); "
        "sekcja to główna działalność pracodawcy, więc miejsce zamieszkania zastępuje miejsce pracy. W powiecie ziemskim "
        "mierzy to dojeżdżających do pracy w sąsiednim wielkim mieście: dlatego Centrum finansowe, Plac teatralny i Kompleks "
        "rozrywkowy, które stoją na heksie centrum, sprawdza się tylko w 66 miastach na prawach powiatu. Strefa przemysłowa "
        "wymaga ilorazu co najmniej 1,25 albo kopalni w powiecie jako obiektu z rejestru; sama słaba specjalizacja nie "
        "wystarcza. Akwedukt i zapora wymagają elektrowni albo zapory w powiecie. "
        "Sekcja, której GUS nie podał, nie wchodzi do sumy, a wartość jest dolną granicą. "
        "Port, Lotnisko, Kampus, Obóz wojskowy i Plac rządowy nie mają testu ilorazu: istnieją, bo istnieje port, lotnisko, "
        "uczelnia akademicka, garnizon albo siedziba władz. Kampus: miasto go ma, gdy uczelnia akademicka z rejestru RAD-on "
        "(typ „akademicka”, nie szkoła zawodowa) ma siedzibę w powiecie; iloraz sekcji J i M podajemy informacyjnie. "
        "Plac rządowy stoi w 18 miastach będących siedzibą wojewody (" + SEAT_BASIS["voivode"] + ") albo marszałka ("
        + SEAT_BASIS["marshal"] + "), w tym w stolicy. Lotnisko stoi w jednym powiecie, który zawiera jego punkt, nigdy w "
        "sąsiednim. Typ miasta nazywa najsilniejszą dzielnicę albo dzielnicę z ilorazem co najmniej 6 i udziałem co najmniej "
        "3% pracujących w mieście, albo port o przeładunku co najmniej 10 mln ton; stolica ma zawsze typ Stolica kraju.")},
    "rule.site_note": {"en": (
        "Each district stands on the hex of its object, and the object lies in the city's own powiat. Campus: the "
        "head-office address of the city's main university when it is an academic one (RAD-on, geocoded by the GUGiK address "
        "service; RAD-on has no enrolment, so the main university is picked by the university rule below, not "
        "measured), else the city centre. Harbor and Aerodrome: the coordinates of the port or airport in "
        "the infrastructure layer (tonnes and passengers: GUS Transport 2025); an airport stands in the powiat that holds its "
        "point (OurAirports). Industrial zone: a coal, lignite, copper or salt mine of the powiat when mining "
        "is the district's strongest section, else the hex of the city's footprint with the largest CORINE 2018 class 121 "
        "(industrial and commercial units) share. Aqueduct & dam: the largest hydro or pumped-storage plant of the powiat, "
        "else its largest thermal plant (from the resources layer; each placed in the powiat that holds its point). Government plaza "
        "and every other district: the city's centre hex. Encampment: the "
        "hex of the site the military layer chose for the city. No list of car or van assembly plants is used, so "
        "there is no Motor city type (GUS has no PKD division 29 for most powiats)."), "pl": (
        "Każda dzielnica stoi na heksie swojego obiektu, a obiekt leży w powiecie miasta. Kampus: adres główny najważniejszej "
        "uczelni miasta, gdy jest akademicka (RAD-on, geokodowany przez usługę adresową GUGiK; RAD-on nie podaje liczby "
        "studentów, więc główną uczelnię wybiera reguła uczelni podana niżej, a nie pomiar), w przeciwnym razie centrum miasta. "
        "Port i Lotnisko: współrzędne portu albo lotniska z warstwy infrastruktury (tony i pasażerowie: GUS Transport 2025); "
        "lotnisko stoi w powiecie, który zawiera jego punkt (OurAirports). Strefa przemysłowa: kopalnia węgla, węgla "
        "brunatnego, miedzi albo soli w powiecie, gdy górnictwo to najsilniejsza sekcja dzielnicy; w przeciwnym razie heks "
        "śladu miasta z największym udziałem klasy 121 CORINE 2018 (jednostki przemysłowe i handlowe). Akwedukt i zapora: "
        "największa elektrownia wodna albo szczytowo-pompowa w powiecie, w przeciwnym razie największa elektrownia cieplna "
        "(z warstwy zasobów; każda w powiecie, który zawiera jej punkt). Plac rządowy i pozostałe dzielnice: heks centrum "
        "miasta. Obóz wojskowy: miejsce, które warstwa wojskowa wybrała dla miasta. Lista fabryk samochodów i dostawczaków "
        "nie jest używana, więc nie ma typu Miasto motoryzacyjne (GUS nie ma działu PKD 29 dla większości powiatów).")},
    "badge.lq": {"en": "{name}: {ge}{lq:.1f}× the national share of working residents", "pl": "{name}: {ge}{lq:.1f}× krajowego udziału pracujących mieszkańców"},
    "badge.capital_label": {"en": "Capital city", "pl": "Stolica kraju"},
    "badge.port_label": {"en": "Port city", "pl": "Miasto portowe"},
    "badge.capital": {"en": "Seat of the national government", "pl": "Siedziba rządu i władz centralnych"},
    "badge.port": {"en": "Port of {site}: {mt:.1f} million tonnes handled in {year}", "pl": "Port: {site}, przeładunek {mt:.1f} mln ton w {year} roku"},
    "badge.fortress": {"en": "Fortress: {site} (MON register), {vet:.1f} veterans per 1,000 residents of the powiat", "pl": "Twierdza: {site} (rejestr MON), {vet:.1f} weteranów na 1000 mieszkańców powiatu"},
    "campus.name": {"en": "Campus", "pl": "Kampus"},
    "campus.description": {"en": 'A city with an academic university of the RAD-on register; science and technology: information and communication, and professional, scientific and technical activities.', "pl": 'Miasto z uczelnią akademicką z rejestru RAD-on; nauka i technologia: informacja i komunikacja oraz działalność profesjonalna, naukowa i techniczna.'},
    "campus.caveat": {"en": 'Pinned to the university, not tested by jobs. The quotient of the two sections is shown for information; students and patents are not in it.', "pl": 'Przypięty do uczelni, bez testu zatrudnienia. Iloraz tych dwóch sekcji podajemy informacyjnie; studenci i patenty w nim nie występują.'},
    "campus.site_rule": {"en": "The head-office address of the city's main university when it is an academic one (RAD-on, geocoded by GUGiK); the city centre otherwise.", "pl": 'Adres główny najważniejszej uczelni miasta, gdy jest akademicka (RAD-on, geokodowany przez GUGiK); w przeciwnym razie centrum miasta.'},
    "campus.badge": {"en": "Knowledge city", "pl": "Miasto wiedzy"},
    "campus.sub.J": {"en": "Information and communication", "pl": "Informacja i komunikacja"},
    "campus.sub.M": {"en": "Professional, scientific and technical", "pl": "Działalność profesjonalna, naukowa i techniczna"},
    "campus.label.J": {"en": "Tech city", "pl": "Miasto technologii"},
    "campus.label.M": {"en": "Research city", "pl": "Miasto badań"},
    "commercial_hub.name": {"en": "Financial centre", "pl": "Centrum finansowe"},
    "commercial_hub.description": {"en": "Finance and insurance: banks, brokers, insurers.", "pl": "Działalność finansowa i ubezpieczeniowa: banki, domy maklerskie, ubezpieczyciele."},
    "commercial_hub.caveat": {"en": 'Tested only in cities with powiat rights: in a land powiat jobs counted at home measure commuters to the big city.', "pl": 'Sprawdzany tylko w miastach na prawach powiatu: w powiecie ziemskim pracujący liczeni w domu to dojeżdżający do wielkiego miasta.'},
    "commercial_hub.site_rule": {"en": "The city's centre hex.", "pl": "Heks centrum miasta."},
    "commercial_hub.badge": {"en": "Finance city", "pl": "Miasto finansów"},
    "industrial_zone.name": {"en": "Industrial zone", "pl": "Strefa przemysłowa"},
    "industrial_zone.description": {"en": "Manufacturing plus mining and quarrying.", "pl": "Przetwórstwo przemysłowe oraz górnictwo i wydobywanie."},
    "industrial_zone.caveat": {"en": "Jobs are counted at the workers' homes, so a plant's town can show fewer jobs than it has. Without a quotient of 1.25 the zone needs a mine of the powiat.", "pl": 'Pracujący liczeni są tam, gdzie mieszkają, więc miasto zakładu może pokazać mniej pracujących, niż ma zakład. Bez ilorazu 1,25 strefa wymaga kopalni w powiecie.'},
    "industrial_zone.site_rule": {"en": "A mine of the powiat when mining is the strongest section, else the footprint hex with "
                                        "the largest CORINE 121 share.", "pl": "Kopalnia powiatu, gdy górnictwo jest najsilniejszą sekcją; w przeciwnym razie heks śladu miasta z największym udziałem CORINE 121."},
    "industrial_zone.badge": {"en": "Factory town", "pl": "Miasto fabryk"},
    "industrial_zone.sub.C": {"en": "Manufacturing", "pl": "Przetwórstwo przemysłowe"},
    "industrial_zone.sub.B": {"en": "Mining and quarrying", "pl": "Górnictwo i wydobywanie"},
    "industrial_zone.label.C": {"en": "Factory town", "pl": "Miasto fabryk"},
    "industrial_zone.label.B": {"en": "Mining town", "pl": "Miasto górnicze"},
    "harbor.name": {"en": "Harbor", "pl": "Port"},
    "harbor.description": {"en": "A seaport handling at least 100 thousand tonnes a year (GUS Transport 2025).", "pl": "Port morski o przeładunku co najmniej 100 tys. ton rocznie (GUS Transport 2025)."},
    "harbor.caveat": {"en": "Pinned to the port, not tested by jobs: PKD section H mixes all transport.", "pl": "Przypięty do portu, bez testu zatrudnienia: sekcja H obejmuje cały transport."},
    "harbor.site_rule": {"en": "The port's coordinates; its tonnes are the site value.", "pl": "Współrzędne portu; jego tony są wartością miejsca."},
    "harbor.badge": {"en": "Port city", "pl": "Miasto portowe"},
    "theater_square.name": {"en": "Theater square", "pl": "Plac teatralny"},
    "theater_square.description": {"en": "Culture, entertainment and recreation: theatres, museums, sport.", "pl": "Działalność związana z kulturą, rozrywką i rekreacją: teatry, muzea, sport."},
    "theater_square.caveat": {"en": 'Tested only in cities with powiat rights: in a land powiat jobs counted at home measure commuters to the big city.', "pl": 'Sprawdzany tylko w miastach na prawach powiatu: w powiecie ziemskim pracujący liczeni w domu to dojeżdżający do wielkiego miasta.'},
    "theater_square.site_rule": {"en": "The city's centre hex.", "pl": "Heks centrum miasta."},
    "theater_square.badge": {"en": "Arts city", "pl": "Miasto sztuki"},
    "entertainment_complex.name": {"en": "Entertainment complex", "pl": "Kompleks rozrywkowy"},
    "entertainment_complex.description": {"en": "Accommodation and food service: hotels, restaurants, resorts.", "pl": "Zakwaterowanie i gastronomia: hotele, restauracje, ośrodki wypoczynkowe."},
    "entertainment_complex.caveat": {"en": 'Tested only in cities with powiat rights; tourist nights are not in the quotient.', "pl": 'Sprawdzany tylko w miastach na prawach powiatu; noclegi turystów nie wchodzą do ilorazu.'},
    "entertainment_complex.site_rule": {"en": "The city's centre hex.", "pl": "Heks centrum miasta."},
    "entertainment_complex.badge": {"en": "Resort city", "pl": "Miasto kurortowe"},
    "aerodrome.name": {"en": "Aerodrome", "pl": "Lotnisko"},
    "aerodrome.description": {"en": "A civil airport of GUS Transport 2025.", "pl": "Cywilny port lotniczy z GUS Transport 2025."},
    "aerodrome.caveat": {"en": 'Pinned to the airport, not tested by jobs; the airport stands only in the powiat that holds it.', "pl": 'Przypięty do lotniska, bez testu zatrudnienia; lotnisko stoi tylko w powiecie, który je zawiera.'},
    "aerodrome.site_rule": {"en": "The airport's coordinates (OurAirports); its passengers are the site value.", "pl": "Współrzędne lotniska (OurAirports); jego pasażerowie są wartością miejsca."},
    "aerodrome.badge": {"en": "Air hub", "pl": "Węzeł lotniczy"},
    "government_plaza.name": {"en": "Government plaza", "pl": "Plac rządowy"},
    "government_plaza.description": {"en": 'Public administration and national defence offices: the seat of a voivode or a marshal.', "pl": 'Administracja publiczna i obrona narodowa: urzędy, siedziba wojewody albo marszałka.'},
    "government_plaza.caveat": {"en": 'Pinned to the 18 seats of a voivode or a marshal (ustawa o wojewodzie i administracji rządowej w województwie; ustawa o samorządzie województwa), not tested by jobs.', "pl": 'Przypięty do 18 siedzib wojewody albo marszałka (ustawa o wojewodzie i administracji rządowej w województwie; ustawa o samorządzie województwa), bez testu zatrudnienia.'},
    "government_plaza.site_rule": {"en": "The city's centre hex.", "pl": "Heks centrum miasta."},
    "government_plaza.badge": {"en": "Government town", "pl": "Miasto rządowe"},
    "encampment.name": {"en": "Encampment", "pl": "Obóz wojskowy"},
    "encampment.description": {"en": "A garrison, military airfield or training ground.", "pl": "Garnizon, lotnisko wojskowe albo poligon."},
    "encampment.caveat": {"en": "Pinned to the site, not tested by jobs; troop numbers are not published.",
                          "pl": "Przypięty do miejsca, bez testu zatrudnienia; liczebność wojsk nie jest jawna."},
    "encampment.site_rule": {"en": ENCAMPMENT_RULE, "pl": ENCAMPMENT_RULE_PL},
    "encampment.badge": {"en": "Military town", "pl": "Miasto wojskowe"},
    "encampment.fortress": {"en": "Fortress", "pl": "Twierdza"},
    "aqueduct.name": {"en": "Aqueduct & dam", "pl": "Akwedukt i zapora"},
    "aqueduct.description": {"en": "Electricity, gas, steam and air conditioning supply, and water supply, sewerage and waste.", "pl": "Wytwarzanie i zaopatrywanie w energię elektryczną, gaz, parę wodną, gorącą wodę i powietrze do układów klimatyzacyjnych oraz dostawa wody, gospodarowanie ściekami i odpadami."},
    "aqueduct.site_rule": {"en": 'The largest hydro or pumped-storage plant of the powiat, else its largest thermal plant; without one the city has none.', "pl": 'Największa elektrownia wodna albo szczytowo-pompowa w powiecie, w przeciwnym razie największa elektrownia cieplna; bez niej miasto nie ma tej dzielnicy.'},
    "aqueduct.badge": {"en": "Utility town", "pl": "Miasto infrastruktury"},
    "aqueduct.sub.D": {"en": "Electricity, gas, steam and air conditioning supply", "pl": "Wytwarzanie i zaopatrywanie w energię elektryczną, gaz, parę wodną, gorącą wodę i powietrze do układów klimatyzacyjnych"},
    "aqueduct.sub.E": {"en": "Water, sewerage, waste", "pl": "Dostawa wody; gospodarowanie ściekami i odpadami; rekultywacja"},
    "aqueduct.label.D": {"en": "Power town", "pl": "Miasto energetyczne"},
    "aqueduct.label.E": {"en": "Waterworks town", "pl": "Miasto wodociągów"},
}


UNIVERSITY_RULE = (
    "RAD-on has no enrolment, so the city's main university is chosen by a rule, not measured: among its active public "
    "universities (RAD-on kind 'Uczelnia publiczna', status 'Działająca') a general university ('Uniwersytet' without a "
    "subject word such as economic, agricultural or medical) comes first, then a technical university ('Politechnika', "
    "'Akademia Górniczo-Hutnicza'), then a subject university (economic, agricultural, pedagogical, maritime), then any "
    "other non-specialised school, then specialised ones (music, art, medicine, uniformed); the oldest of the same class "
    "wins. The head-office address is geocoded with the GUGiK address service: exact number first, then the first number "
    "of a range, then a house up to 2 numbers away (marked as approximate); no hit means no coordinates. Separately, the "
    "list of academic institutions holds every active institution of RAD-on university type 'akademicka' (not the "
    "vocational 'zawodowa'), of any ownership, by the city of its head office.",
    "RAD-on nie podaje liczby studentów, więc główną uczelnię miasta wybiera reguła, a nie pomiar: wśród aktywnych "
    "uczelni publicznych (RAD-on: rodzaj 'Uczelnia publiczna', status 'Działająca') pierwszeństwo ma uniwersytet ogólny "
    "('Uniwersytet' bez słowa o profilu, takiego jak ekonomiczny, rolniczy czy medyczny), potem uczelnia techniczna "
    "('Politechnika', 'Akademia Górniczo-Hutnicza'), potem uczelnia przedmiotowa (ekonomiczna, rolnicza, pedagogiczna, "
    "morska), potem inna uczelnia niewyspecjalizowana, na końcu wyspecjalizowane (muzyczne, artystyczne, medyczne, "
    "mundurowe); z tej samej klasy wygrywa najstarsza. Adres siedziby jest geokodowany usługą adresową GUGiK: najpierw "
    "dokładny numer, potem pierwszy numer z zakresu, potem dom oddalony o najwyżej 2 numery (oznaczony jako "
    "przybliżony); brak trafienia oznacza brak współrzędnych. Osobno lista uczelni akademickich zawiera każdą aktywną "
    "instytucję o typie RAD-on 'akademicka' (nie zawodowa), o dowolnej formie własności, według miasta jej siedziby.",
)


def tx(key: str, pl_kw: dict | None = None, **kw) -> tuple[str, str]:
    e = TEXTS[key]
    pl = {k: _PlNum(v) if isinstance(v, float) else v for k, v in {**kw, **(pl_kw or {})}.items()}
    return e["en"].format(**kw), (e["pl"] or "").format(**pl)


class _PlNum(float):
    def __format__(self, spec: str) -> str:
        return format(float(self), spec).replace(",", " ").replace(".", ",")


DEFS = [
    ("campus", "#4a7bd0", "JM", "JM"),
    ("commercial_hub", "#d0a23a", "K", ""),
    ("industrial_zone", "#c2643a", "CB", "CB"),
    ("harbor", "#2f8fb0", "", ""),
    ("theater_square", "#a15bc4", "R", ""),
    ("entertainment_complex", "#d0508a", "I", ""),
    ("aerodrome", "#6a8fb8", "", ""),
    ("government_plaza", "#8a9a5b", "O", ""),
    ("encampment", "#8a4a3a", "", ""),
    ("aqueduct", "#3aa0a0", "DE", "DE"),
]
IDS = [d[0] for d in DEFS]
PKD = {d[0]: list(d[2]) for d in DEFS}
SUBS = {d[0]: list(d[3]) for d in DEFS}
REGISTER_ONLY = ("harbor", "aerodrome", "encampment")


def site_source_name(code: str) -> tuple[str, str]:
    return tx(f"site_source.{code}")


def _opt(key: str) -> tuple[str | None, str | None]:
    return tx(key) if key in TEXTS else (None, None)


def make_catalog() -> list[dict]:
    out = []
    for did, color, _, _ in DEFS:
        sub = {s: tx(f"{did}.sub.{s}")[0] for s in SUBS[did]}
        sub_pl = {s: tx(f"{did}.sub.{s}")[1] for s in SUBS[did]}
        labels = {s: tx(f"{did}.label.{s}")[0] for s in SUBS[did]}
        labels_pl = {s: tx(f"{did}.label.{s}")[1] for s in SUBS[did]}
        label, label_pl = tx(f"{did}.badge")
        name, name_pl = tx(f"{did}.name")
        desc, desc_pl = tx(f"{did}.description")
        cav, cav_pl = _opt(f"{did}.caveat")
        rule, rule_pl = tx(f"{did}.site_rule")
        out.append({
            "id": did, "name": name, "name_pl": name_pl, "icon": "d-" + did.replace("_", "-"), "color": color,
            "pkd": PKD[did], "sub": sub, "sub_pl": sub_pl,
            "badge": {"id": BADGE_IDS[did], "label": label, "label_pl": label_pl, "labels": labels, "labels_pl": labels_pl},
            "description": desc, "description_pl": desc_pl, "caveat": cav, "caveat_pl": cav_pl,
            "site_rule": rule, "site_rule_pl": rule_pl,
        })
    return out


BADGE_IDS = {"campus": "scientific", "commercial_hub": "commercial", "industrial_zone": "industrial", "harbor": "maritime",
             "theater_square": "cultural", "entertainment_complex": "entertainment", "aerodrome": "aviation",
             "government_plaza": "governmental", "encampment": "militaristic", "aqueduct": "utility"}


def sums(jobs_list: list[dict], letters) -> tuple[int | None, int]:
    emp = withheld = disclosed = 0
    for j in jobs_list:
        for s in letters:
            v = j.get(s)
            if v is None:
                withheld += 1
            else:
                emp += v
                disclosed += 1
    return (emp if disclosed else None), withheld


def lq(emp, total, nat_emp, nat_total):
    if emp is None or not total or not nat_emp or not nat_total:
        return None
    return (emp / total) / (nat_emp / nat_total)


def excess(emp, q) -> float:
    return emp * (1 - 1 / q) if emp and q and q > 1 else 0.0


def _r(x, nd=3):
    return None if x is None else round(x, nd)


def evaluate(jobs_list: list[dict], total: int, nat: dict, skip=(), limit: int | None = MAX_PER_CITY) -> list[dict]:
    out = []
    if not total:
        return out
    for did in IDS:
        if did in skip or not PKD[did]:
            continue
        emp, withheld = sums(jobs_list, PKD[did])
        if emp is None:
            continue
        nat_emp = sum(nat["sections"][s] for s in PKD[did])
        dlq = lq(emp, total, nat_emp, nat["total"])
        share = emp / total
        broad = dlq is not None and dlq >= MIN_LQ and (emp >= MIN_JOBS or share >= MIN_SHARE)
        subs = []
        if len(PKD[did]) > 1:
            for s in SUBS[did]:
                semp, _ = sums(jobs_list, s)
                if semp is None or semp < MIN_JOBS:
                    continue
                slq = lq(semp, total, nat["sections"][s], nat["total"])
                if slq is not None and slq > 1:
                    subs.append((s, slq, semp, excess(semp, slq), sums(jobs_list, s)[1] > 0))
        special = [x for x in subs if x[1] >= SPECIALTY_LQ and (x[2] >= SPECIALTY_JOBS or x[2] >= SPECIALTY_SHARE * total)]
        best = max(special or subs, key=lambda x: x[3], default=None)
        if not (broad or special):
            continue
        strength = max(excess(emp, dlq) if broad else 0, best[3] if special else 0)
        out.append({
            "id": did, "basis": "gus", "lq": _r(dlq, 2), "emp": emp, "share": _r(share, 4),
            "sub": best[0] if best else None, "sub_lq": _r(best[1], 2) if best else None,
            "sub_emp": best[2] if best else None, "sub_lower_bound": bool(best[4]) if best else None,
            "via": "broad" if broad else "specialty", "strength": round(strength),
            "suppressed": withheld, "lower_bound": withheld > 0,
        })
    out.sort(key=lambda r: -r["strength"])
    return out if limit is None else out[:limit]


def badge_district(dists: list[dict]) -> dict | None:
    if not dists:
        return None
    extreme = [d for d in dists if d["lq"] is not None and d["lq"] >= BADGE_LQ and (d["share"] or 0) >= BADGE_SHARE]
    return max(extreme, key=lambda d: d["strength"]) if extreme else dists[0]


def top_sections(jobs_list: list[dict], total: int, nat: dict, names: dict) -> list[dict]:
    rows = []
    for s in SECTIONS:
        emp, withheld = sums(jobs_list, s)
        if emp is None or emp < MIN_JOBS:
            continue
        q = lq(emp, total, nat["sections"][s], nat["total"])
        if q is not None:
            rows.append({"pkd": s, "emp": emp, "lq": _r(q, 2), "suppressed": withheld, "lower_bound": withheld > 0})
    rows.sort(key=lambda r: -r["lq"])
    return rows[:TOP_SECTIONS]


def clc_121_shares(clc: dict, grid, proj, cells) -> dict:
    rows, legend = clc["rows"], clc["legend"]
    lon0, lat0, dlon, dlat = clc["lon0"], clc["lat0"], clc["dlon"], clc["dlat"]
    ncols, nrows = clc["cols"], len(rows)
    lattice = hex_lattice(grid.radius, CLC_STEP_KM)
    out = {}
    for cell in cells:
        cx, cy = grid.center(*grid.col_row(cell))
        n = hit = 0
        for ox, oy in lattice:
            lon, lat = proj.inverse(cx + ox, cy + oy)
            c, r = math.floor((lon - lon0) / dlon), math.floor((lat0 - lat) / dlat)
            if 0 <= c < ncols and 0 <= r < nrows:
                ch = rows[r][c]
                if ch in legend:
                    n += 1
                    hit += legend[ch] == CLC_INDUSTRIAL
        out[cell] = hit / n if n else None
    return out


def next_to_water(grid, water, cell: int) -> bool:
    return any(water[c] > 0 for c in [cell, *grid.neighbours(cell)])


def _in_ring(lon: float, lat: float, ring: list) -> bool:
    inside, j = False, len(ring) - 1
    for i, (xi, yi) in enumerate(ring):
        xj, yj = ring[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


class PowiatIndex:
    def __init__(self, powiaty: list[dict]):
        self.items = []
        for p in powiaty:
            pts = [pt for r in p["rings"] for pt in r]
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            box = (min(xs), min(ys), max(xs), max(ys))
            self.items.append((p["teryt"], p["rings"], box, (box[2] - box[0]) * (box[3] - box[1])))

    def at(self, lon: float, lat: float) -> str | None:
        best = None
        for teryt, rings, (x0, y0, x1, y1), area in self.items:
            if x0 <= lon <= x1 and y0 <= lat <= y1 and (best is None or area < best[0]):
                if sum(_in_ring(lon, lat, r) for r in rings) % 2:
                    best = (area, teryt)
        return best[1] if best else None


def academic_by_powiat(cities: list[dict], academic: dict[str, list[str]]) -> dict[str, list[str]]:
    out = {}
    for c in cities:
        names = academic.get(c["seat_name"])
        if names and str(c.get("seat", "")).startswith(c["id"]):
            out[c["id"]] = names
    return out


def industrial_gate(d: dict, mines: int) -> str | None:
    if d["via"] == "broad":
        return "gus"
    return "register" if d.get("sub") == "B" and mines > 0 else None


class Context:
    def __init__(self):
        self.cities = [c for c in json.loads((WEB_DATA / "cities.json").read_text()) if c["tier"] == "city"]
        self.by_id = {c["id"]: c for c in self.cities}
        metros = json.loads((WEB_DATA / "metros.json").read_text())["metros"]
        self.metros = {m["id"]: m for m in metros}
        infra = json.loads((WEB_DATA / "infrastructure.json").read_text())
        res = json.loads((WEB_DATA / "resources.json").read_text())
        world = load_interim("_world")
        self.water = world["water"]
        radon = load_interim("radon")
        self.universities = radon["universities"]
        self.prg = PowiatIndex(load_interim("pl_prg")["powiaty"])
        self.academic = academic_by_powiat(self.cities, radon["academic"])
        praca = load_interim("pl_gus_praca")
        self.nat = {"total": praca["poland"]["total"], "sections": praca["poland"]["sections"]}
        self.ports: dict[str, list] = {}
        for p in infra["ports"]:
            self.ports.setdefault(p["city"], []).append(p)
        self.airports: dict[str, list] = {}
        for a in infra["airports"]:
            self.airports.setdefault(self.powiat_of(a), []).append(a)
        mil = json.loads((WEB_DATA / "military.json").read_text())
        sites = {i["id"]: i for i in mil["installations"]}
        self.encampments: dict[str, dict] = {}
        for e in mil["encampments"]:
            self.encampments[e["city"]] = {**e, "installation": sites[e["site"]]}
        self.items: dict[str, list] = {}
        for it in res["items"]:
            self.items.setdefault(self.powiat_of(it), []).append(it)
        cells = {c for city in self.cities for c in (city.get("footprint") or [city["cell"]])}
        self.clc = clc_121_shares(load_interim("pl_clc"), GRID, PROJECTION, sorted(cells))
        self.seat_ids = {c["id"] for c in self.cities if c.get("powiat_rights") and c["name"] in SEATS} | {
            c["id"] for c in self.cities if c.get("capital")}

    def powiat_of(self, obj: dict) -> str:
        lon, lat = PROJECTION.inverse(obj["x"], obj["y"])
        here = self.prg.at(lon, lat)
        near = {self.prg.at(lon + dx, lat + dy) for dx in (-BORDER_DEG, 0, BORDER_DEG) for dy in (-BORDER_DEG, 0, BORDER_DEG)}
        return obj["city"] if obj["city"] in near else here or obj["city"]


def centre(core: dict) -> dict:
    return {"cell": core["cell"], "site_source": "centre", "site_name": None, "site_value": None}


def campus_site(ctx: Context, members: list[dict], core: dict) -> dict:
    best = None
    ids = {m["id"] for m in members}
    for m in members:
        u = ctx.universities.get(m["seat_name"])
        if not u or u["lon"] is None or u.get("type") != "akademicka" or not str(m.get("seat", "")).startswith(m["id"]):
            continue
        if (u.get("teryt") and u["teryt"][:4] != m["id"]) or ctx.prg.at(u["lon"], u["lat"]) not in ids:
            continue
        key = university_rank({"name": u["name"], "iStartDT": u["started"]})
        if best is None or key < best[0]:
            best = (key, u)
    if best is None:
        return centre(core)
    u = best[1]
    cell = GRID.cell_at(*PROJECTION(u["lon"], u["lat"]))
    if cell < 0:
        return centre(core)
    return {"cell": cell, "site_source": "radon", "site_name": u["name"], "site_value": None}


def industrial_site(ctx: Context, members: list[dict], core: dict, sub: str | None) -> dict:
    ids = {m["id"] for m in members}
    if sub == "B":
        mines = [it for i in ids for it in ctx.items.get(i, []) if it["type"] in MINE_TYPES]
        if mines:
            m = max(mines, key=lambda it: it["value"] or 0)
            return {"cell": m["cell"], "site_source": "resources", "site_name": m["name"], "site_value": m["value"]}
    cells = [c for m in members for c in (m.get("footprint") or [m["cell"]])]
    best = max(cells, key=lambda c: (ctx.clc.get(c) or 0), default=None)
    if best is None or not ctx.clc.get(best):
        return centre(core)
    return {"cell": best, "site_source": "clc_121", "site_name": None, "site_value": round(ctx.clc[best], 3)}


def aqueduct_site(ctx: Context, members: list[dict]) -> dict | None:
    items = [it for m in members for it in ctx.items.get(m["id"], [])]
    for kinds in (DAM_TYPES, PLANT_TYPES):
        plants = [it for it in items if it["type"] in kinds]
        if plants:
            p = max(plants, key=lambda it: it["value"] or 0)
            return {"cell": p["cell"], "site_source": "resources", "site_name": p["name"], "site_value": p["value"]}
    return None


def register_entry(did: str, site: dict, extra: dict | None = None) -> dict:
    return {"id": did, "basis": "rejestr", "lq": None, "emp": None, "share": None, "sub": None, "sub_lq": None,
            "sub_emp": None, "sub_lower_bound": None, "via": "register", "strength": None, "suppressed": 0,
            "lower_bound": False, **(extra or {}), **site}


def label_for(best: dict) -> str:
    cat = next(c for c in CATALOG if c["id"] == best["id"])["badge"]
    if best.get("sub") and (best.get("sub_lq") or 0) >= SPECIALTY_LQ and best["sub"] in cat["labels"]:
        return cat["labels"][best["sub"]], cat["labels_pl"][best["sub"]]
    return cat["label"], cat["label_pl"]


def make_badge(ctx: Context, members: list[dict], gus: list[dict], pinned: dict, capital: bool) -> dict | None:
    def build(id_, label, label_pl, district, basis, key, **kw):
        text, text_pl = tx(key, **kw)
        return {"id": id_, "label": label, "label_pl": label_pl, "district": district, "basis": basis, "text": text, "text_pl": text_pl}

    if capital:
        label, label_pl = tx("badge.capital_label")
        return build("governmental", label, label_pl, "government_plaza", "rejestr", "badge.capital")
    port = pinned.get("harbor")
    if port and (port["site_value"] or 0) >= BADGE_PORT_TONS:
        label, label_pl = tx("badge.port_label")
        return build("maritime", label, label_pl, "harbor", "rejestr", "badge.port",
                     site=port["site_name"], mt=port["site_value"] / 1e6, year=2025)
    camp = pinned.get("encampment")
    if camp and camp["tier"] == "fortress":
        label, label_pl = tx("encampment.fortress")
        return build("militaristic", label, label_pl, "encampment", "rejestr", "badge.fortress",
                     site=camp["site_name"], vet=camp["veterans_per_1000"])
    best = badge_district(gus)
    if best is None:
        return None
    label, label_pl = label_for(best)
    sub = best["sub"] if best.get("sub") and (best.get("sub_lq") or 0) >= SPECIALTY_LQ else None
    name, name_pl = tx(f"{best['id']}.sub.{sub}") if sub else tx(f"{best['id']}.name")
    use = best["sub_lq"] if sub else best["lq"]
    lower = best["sub_lower_bound"] if sub else best["lower_bound"]
    return build(BADGE_IDS[best["id"]], label, label_pl, best["id"], "gus", "badge.lq", pl_kw={"name": name_pl},
                 name=name, ge="≥" if lower else "", lq=use)


def build_group(ctx: Context, members: list[dict], core: dict) -> dict:
    total = sum(m["employed"] for m in members)
    jobs_list = [m["jobs"] for m in members]
    ids = {m["id"] for m in members}
    capital = any(m.get("capital") for m in members)
    pinned: dict[str, dict] = {}
    ports = [p for i in ids for p in ctx.ports.get(i, [])]
    if ports:
        p = max(ports, key=lambda p: p["tons"] or 0)
        pinned["harbor"] = register_entry("harbor", {"cell": p["cell"], "site_source": "gus_transport", "site_name": p["name"],
                                                     "site_value": p["tons"], "site_value_unit": "t",
                                                     "site_value_year": p.get("year")})
    airports = {a["id"]: a for i in ids for a in ctx.airports.get(i, [])}
    if airports:
        a = max(airports.values(), key=lambda a: a["passengers"] or 0)
        pinned["aerodrome"] = register_entry("aerodrome", {"cell": a["cell"], "site_source": "ourairports", "site_name": a["name"],
                                                           "site_value": a["passengers"], "site_value_unit": "passengers",
                                                           "site_value_year": a.get("year")})
    camps = [ctx.encampments[i] for i in sorted(ids) if i in ctx.encampments]
    if camps:
        e = max(camps, key=lambda e: (e["tier"] == "fortress", e["veterans_per_1000"]))
        inst = e["installation"]
        pinned["encampment"] = register_entry("encampment", {
            "cell": inst["cell"], "site_source": e["site_source"], "site_name": inst["name"], "site_value": None,
            "site_id": e["site"], "tier": e["tier"], "veterans_per_1000": e["veterans_per_1000"]})
    if capital or core["id"] in ctx.seat_ids:
        emp, withheld = sums(jobs_list, "O")
        pinned["government_plaza"] = register_entry("government_plaza", centre(core), {
            "emp": emp, "share": _r(emp / total, 4) if emp is not None else None, "suppressed": withheld, "lower_bound": withheld > 0})
    skip = ("government_plaza",) + (() if core.get("powiat_rights") else CENTRE_TESTED)
    gus = evaluate(jobs_list, total, ctx.nat, skip=skip, limit=None)
    cands = []

    campus = next((d for d in gus if d["id"] == "campus"), None)
    gus = [d for d in gus if d["id"] != "campus"]
    if any(i in ctx.academic for i in ids):
        emp, withheld = sums(jobs_list, PKD["campus"])
        dlq = lq(emp, total, sum(ctx.nat["sections"][x] for x in PKD["campus"]), ctx.nat["total"])
        pinned["campus"] = register_entry("campus", campus_site(ctx, members, core), {
            "lq": _r(dlq, 2), "emp": emp, "share": _r(emp / total, 4) if emp is not None else None,
            "suppressed": withheld, "lower_bound": withheld > 0})
        if campus:
            cands.append(campus)

    zone = next((d for d in gus if d["id"] == "industrial_zone"), None)
    mines = 0
    if zone:
        mines = sum(it["type"] in MINE_TYPES for i in ids for it in ctx.items.get(i, []))
        gate = industrial_gate(zone, mines)
        if gate != "gus":
            gus.remove(zone)
        if gate == "register":
            keys = ("emp", "share", "sub", "sub_lq", "sub_emp", "sub_lower_bound", "suppressed", "lower_bound")
            pinned["industrial_zone"] = register_entry("industrial_zone", industrial_site(ctx, members, core, "B"),
                                                       {k: zone[k] for k in keys})
            cands.append(zone)
    aqueduct = next((d for d in gus if d["id"] == "aqueduct"), None)
    if aqueduct and aqueduct_site(ctx, members) is None:
        gus.remove(aqueduct)

    gus = [d for d in gus if d["id"] not in pinned]
    keep = gus[:max(0, MAX_PER_CITY - len(pinned))]
    for d in keep:
        d.update(site_for(ctx, d, members, core))
    entries = keep + [pinned[k] for k in IDS if k in pinned]
    cands = sorted(cands + keep, key=lambda d: -d["strength"])
    if zone and not mines:
        cands = [{**d, "sub": None, "sub_lq": None} if d is zone and d["sub"] == "B" else d for d in cands]
    badge = make_badge(ctx, members, cands, pinned, capital)
    return {"emp": total, "top": top_sections(jobs_list, total, ctx.nat, {}), "districts": entries, "badge": badge}


def site_for(ctx: Context, d: dict, members: list[dict], core: dict) -> dict:
    did = d["id"]
    if did == "campus":
        return campus_site(ctx, members, core)
    if did == "industrial_zone":
        return industrial_site(ctx, members, core, d["sub"])
    if did == "aqueduct":
        return aqueduct_site(ctx, members)
    return centre(core)


CATALOG = make_catalog()


def build() -> None:
    ctx = Context()
    praca = load_interim_payload("pl_gus_praca")
    cities = {c["id"]: build_group(ctx, [c], c) for c in ctx.cities}
    metros = {}
    for mid, m in ctx.metros.items():
        members = [ctx.by_id[i] for i in m["members"] if i in ctx.by_id]
        metros[mid] = {"core": m["core"], "members": [c["id"] for c in members], **build_group(ctx, members, ctx.by_id[m["core"]])}
    for group in (cities, metros):
        for row in group.values():
            for d in row["districts"]:
                d["site_source_name"], d["site_source_name_pl"] = site_source_name(d["site_source"])
    rule_text = tx("rule.text")
    site_note = tx("rule.site_note")
    doc = {
        "version": 1,
        "vintage": f"{praca['vintage'].split(';')[0]}; RAD-on and GUGiK geocoder; GUS Transport 2025; CORINE 2018",
        "year": 2025,
        "sources": ["pl_gus_praca", "radon", "pl_gus_transport", "ourairports", "gisco_ports", "pl_clc", "pl_midas", "jrc_ppdb"],
        "rule": {"min_lq": MIN_LQ, "min_jobs": MIN_JOBS, "min_share": MIN_SHARE, "specialty_lq": SPECIALTY_LQ,
                 "specialty_jobs": SPECIALTY_JOBS, "specialty_share": SPECIALTY_SHARE, "max_per_city": MAX_PER_CITY,
                 "badge_lq": BADGE_LQ, "badge_share": BADGE_SHARE, "badge_port_tons": BADGE_PORT_TONS,
                 "text": rule_text[0], "text_pl": rule_text[1], "site_note": site_note[0], "site_note_pl": site_note[1],
                 "university_rule": UNIVERSITY_RULE[0], "university_rule_pl": UNIVERSITY_RULE[1]},
        "catalog": CATALOG,
        "national": {"emp": ctx.nat["total"], "sections": ctx.nat["sections"]},
        "cities": cities,
        "metros": metros,
        "counties": None,
    }
    write_web("districts.json", doc)
    n = sum(len(c["districts"]) for c in cities.values())
    print(f"    {len(cities)} cities with {n} districts, {len(metros)} metropolises")


def check(web_dir) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    p = web_dir / "districts.json"
    if not p.exists():
        return [("NOTE", "districts.json: missing (optional, skipped)")]
    out: list[tuple[str, str]] = []
    bad = lambda m: out.append(("FAIL", f"districts.json: {m}"))
    try:
        doc = json.loads(p.read_text())
    except ValueError as exc:
        return [("FAIL", f"districts.json: invalid JSON ({exc})")]
    if not isinstance(doc, dict):
        return [("FAIL", "districts.json: top level is not an object")]
    for k in ("version", "vintage", "year", "sources", "rule", "catalog", "national", "cities", "counties"):
        if k not in doc:
            bad(f"missing key {k!r}")
    if out:
        return out
    if doc["version"] != 1:
        bad(f"version {doc['version']!r} != 1")
    if not isinstance(doc["rule"], dict) or not isinstance(doc["rule"].get("text"), str) or not isinstance(doc["rule"].get("site_note"), str):
        bad("rule.text and rule.site_note must be strings")
    if doc["counties"] is not None:
        bad("counties must be null for Poland")
    cat = doc["catalog"]
    if [d.get("id") for d in cat] != IDS:
        bad(f"catalog ids {[d.get('id') for d in cat]} != {IDS}")
    for d in cat:
        for k in ("name", "name_pl", "icon", "color", "pkd", "sub", "sub_pl", "badge", "description", "description_pl", "caveat",
                  "caveat_pl", "site_rule", "site_rule_pl"):
            if k not in d:
                bad(f"catalog {d.get('id')}: missing {k!r}")
    if out:
        return out
    cities_path = web_dir / "cities.json"
    cities = doc["cities"]
    capitals = set()
    if cities_path.exists():
        rows = [c for c in json.loads(cities_path.read_text()) if c.get("tier") == "city"]
        ids = {c["id"] for c in rows}
        capitals = {c["id"] for c in rows if c.get("capital")}
        if set(cities) != ids:
            bad(f"city ids differ from cities.json: {len(ids - set(cities))} missing, {len(set(cities) - ids)} extra")
    world = web_dir / "world.json"
    owner = json.loads(world.read_text())["owner"] if world.exists() else None
    counts = {i: 0 for i in IDS}
    n_badge = n_lower = 0
    for cid, row in cities.items():
        dl = row.get("districts")
        if not isinstance(dl, list) or len(dl) > MAX_PER_CITY:
            bad(f"city {cid}: districts must be a list of at most {MAX_PER_CITY}")
            continue
        if not isinstance(row.get("emp"), int) or row["emp"] <= 0:
            bad(f"city {cid}: emp must be a positive integer")
        seen = set()
        for d in dl:
            did = d.get("id")
            if did not in counts or did in seen:
                bad(f"city {cid}: district {did!r} unknown or repeated")
                continue
            seen.add(did)
            counts[did] += 1
            if d.get("basis") not in ("gus", "rejestr"):
                bad(f"city {cid}: district {did} has basis {d.get('basis')!r}")
            if d.get("basis") == "gus" and d.get("lq") is None:
                bad(f"city {cid}: district {did}: a quotient district needs lq")
            if d.get("basis") == "rejestr" and d.get("lq") is not None and did != "campus":
                bad(f"city {cid}: district {did}: lq is null for register districts (the campus shows it for information)")
            if d.get("site_source") not in SITE_SOURCES:
                bad(f"city {cid}: district {did} site_source {d.get('site_source')!r}")
            cell = d.get("cell")
            if not isinstance(cell, int) or not 0 <= cell < GRID.size:
                bad(f"city {cid}: district {did} cell {cell!r}")
            elif owner is not None and owner[cell] == -2:
                bad(f"city {cid}: district {did} stands on foreign land")
            if d.get("lower_bound") != (d.get("suppressed", 0) > 0):
                bad(f"city {cid}: district {did} lower_bound disagrees with suppressed")
            n_lower += bool(d.get("lower_bound"))
            if d.get("basis") == "gus" and (d.get("emp") is None or d["emp"] <= 0):
                bad(f"city {cid}: district {did} without jobs")
            if did == "aqueduct" and d.get("site_source") != "resources":
                bad(f"city {cid}: aqueduct without a plant or dam")
        b = row.get("badge")
        if b:
            n_badge += 1
            if b.get("district") not in seen:
                bad(f"city {cid}: badge names {b.get('district')!r}, not one of its districts")
            if b.get("label") == "Capital city" and cid not in capitals:
                bad(f"city {cid}: Capital city only for the capital")
        if not isinstance(row.get("top"), list):
            bad(f"city {cid}: top must be a list")
    if any(lv == "FAIL" for lv, _ in out):
        return out
    empty = sum(1 for d in cat if not d["name_pl"])
    if empty:
        out.append(("NOTE", f"districts.json: Polish texts not yet written ({empty} of {len(cat)} catalog names_pl empty)"))
    out.append(("PASS", f"districts.json: {len(cities)} cities, {n_badge} with a city type, {len(doc.get('metros') or {})} metropolises"))
    out.append(("NOTE", "districts.json: cities per district: " + ", ".join(f"{k} {v}" for k, v in counts.items())))
    out.append(("NOTE", f"districts.json: {n_lower} city districts are lower bounds (withheld sections left out)"))
    return out
