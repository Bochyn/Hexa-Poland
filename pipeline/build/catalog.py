import hashlib
import re

from ..core.fetch import read_manifest
from ..core.store import load_interim_payload, write_web
from ..sources import SOURCES

REQUIRES: list[str] = []
PRODUCES = ["sources.json"]
RUN_LAST = True

SOURCE_OVERRIDES_EN: dict[str, dict] = {
    "pl_clc": {
        "attribution": "The CORINE Land Cover 2018 project in Poland was carried out by the Institute of Geodesy and "
        "Cartography and financed from European Union funds. The project results were obtained from the website of the "
        "Chief Inspectorate of Environmental Protection (GIOŚ), clc.gios.gov.pl. The data have been processed for the map.",
    },
    "pl_dbw": {"title": "GUS knowledge base (Dziedzinowa Baza Wiedzy, DBW)"},
    "gisco_ports": {
        "description": "European port points of 2013 (GISCO); only the seven Polish seaports of GUS Transport are kept, "
        "for their coordinates.",
    },
    "nid": {
        "description": "Components of the Historical Monuments of Poland with class of monument, date of entry, location "
        "and coordinates.",
    },
    "pl_midas": {
        "description": "Polygons of mining areas (obszary górnicze) with status 'aktualny' (current) whose minerals include "
        "hard coal, lignite, copper ore, salt, crude oil or natural gas, as WGS84 GeoJSON from the PIG ArcGIS service.",
    },
    "pl_prg": {"title": "State Boundary Register (Państwowy Rejestr Granic): voivodeships, powiats, gminas, inland sea waters"},
    "pl_towns": {"title": "Localities (miejscowości) and population of towns"},
    "unesco": {
        "description": "Properties inscribed on the World Heritage List with Poland among their states: inscription "
        "year, category, registered point and serial components.",
        "attribution": "UNESCO World Heritage Centre, World Heritage List (whc001), CC BY-SA 4.0. The data that "
        "the wonders layer takes from this list (names, inscription years, categories and positions of the UNESCO entries "
        "and the memorial site) are shared under the same licence, CC BY-SA 4.0 (share-alike).",
    },
}

SOURCE_TEXTS_PL: dict[str, dict] = {
    "eurostat_rago": {
        "title_pl": "Transport towarów koleją między regionami NUTS-2 (tran_r_rago)",
        "description_pl": "Tony towarów przewiezionych koleją między polskimi regionami NUTS-2, według regionu załadunku "
        "i rozładunku, 2020 (najnowszy rok z danymi regionalnymi). Wiele komórek objętych jest tajemnicą statystyczną.",
        "license_pl": "CC BY 4.0",
        "used_for_pl": ["Szlaki handlowe: warstwa przewozów towarowych koleją między regionami"],
        "attribution_pl": "Źródło: Eurostat, tran_r_rago.",
    },
    "gdos_mezoregiony": {
        "title_pl": "Mezoregiony Polski (GDOŚ)",
        "description_pl": "Obrysy, kody i nazwy mezoregionów fizycznogeograficznych Polski (warstwa GDOS:Mezoregiony usługi WFS GDOŚ).",
        "license_pl": "Dane otwarte administracji publicznej (GDOŚ w opisie usługi: bez opłat i bez ograniczeń dostępu)",
        "used_for_pl": ["Nazwane regiony: etykiety na mapie i region każdego heksa"],
    },
    "pl_gospodarstwa": {
        "title_pl": "Średnia wielkość gospodarstwa rolnego wg powiatów (Powszechny Spis Rolny 2020)",
        "description_pl": "Średnia powierzchnia użytków rolnych przypadająca na jedno gospodarstwo rolne (ha, BDL P4138, "
        "zmienna 1633208) w powiatach, według siedziby gospodarstwa, Powszechny Spis Rolny 2020.",
        "license_pl": "CC BY 4.0",
        "used_for_pl": ["Tabela gmin: średnia wielkość gospodarstwa"],
    },
    "pl_bilans": {
        "title_pl": "Bilans zasobów złóż kopalin w Polsce 2025",
        "description_pl": "Roczny bilans zasobów złóż kopalin w Polsce wg stanu na 31.12.2025 (PIG-PIB): wydobycie w 2025 r. "
        "na złoże dla węgla kamiennego, brunatnego, rud miedzi, soli kamiennej, ropy naftowej i gazu ziemnego. Wpis na dane.gov.pl odsyła tylko do strony wydawcy, "
        "więc plik PDF pobiera się ręcznie z tej strony.",
        "license_pl": "CC BY 4.0",
        "used_for_pl": ["Surowce: wydobycie ze złóż"],
    },
    "gddkia_gpr": {
        "title_pl": "Generalny Pomiar Ruchu 2025 (drogi krajowe)",
        "description_pl": "Średni roczny dobowy ruch (SDRR) według klas pojazdów na 2 416 odcinkach dróg krajowych, "
        "wraz z liniami odcinków. Pojazdy ciężkie to ciężarówki z przyczepą i bez przyczepy.",
        "license_pl": "Informacja sektora publicznego (ustawa o ponownym wykorzystywaniu informacji sektora publicznego, "
        "ISAP 2011 Nr 204 poz. 1195)",
        "used_for_pl": ["Szlaki handlowe: pojazdy ciężkie na dobę między sąsiednimi miastami"],
    },
    "gisco_ports": {
        "title_pl": "Porty GISCO 2013",
        "description_pl": "Europejskie punkty portów z 2013 r. (GISCO); zachowano tylko siedem polskich portów morskich z GUS "
        "Transport, dla ich współrzędnych.",
        "license_pl": "Zasady ponownego użycia Eurostat/GISCO (wolne użycie z podaniem źródła)",
        "used_for_pl": ["Położenie portów morskich na mapie"],
    },
    "imgw_warnings": {
        "title_pl": "Archiwum ostrzeżeń hydrologicznych IMGW",
        "description_pl": "Miesięczne archiwum ostrzeżeń hydrologicznych wydawanych przez IMGW, jeden plik ZIP z plikami "
        "TXT (UTF-8) na miesiąc.",
        "license_pl": "CC BY 4.0",
        "used_for_pl": ["Katastrofy (ostrzeżenia trzeciego stopnia na województwo)"],
    },
    "jrc_ppdb": {
        "title_pl": "JRC Open Power Plants Database",
        "description_pl": "Jednostki wytwórcze europejskich elektrowni z rodzajem paliwa, mocą netto i współrzędnymi "
        "(wersja 1.0, grudzień 2019); użyto jednostek polskich.",
        "license_pl": "CC BY 4.0",
        "used_for_pl": ["Elektrownie cieplne, wodne i szczytowo-pompowe na warstwie zasobów"],
    },
    "natural_earth": {
        "title_pl": "Natural Earth 1:50m (kraje, jeziora, rzeki)",
        "description_pl": "Kraje Europy stykające się z obszarem pobierania danych (Niemcy, Czechy, Słowacja, Austria, "
        "Węgry, Ukraina, Białoruś, Litwa, Rosja, Dania, Szwecja; bez Polski), pokazane zamglone, oraz duże jeziora "
        "i główne rzeki z tego samego obszaru. Pliki są przypisane do wydania natural-earth-vector v5.1.2.",
        "license_pl": "Domena publiczna",
        "used_for_pl": ["Obce terytorium (europejscy sąsiedzi, pokazane zamglone)", "Jeziora w obszarze",
                        "Główne rzeki w obszarze"],
    },
    "ourairports": {
        "title_pl": "Lista lotnisk OurAirports",
        "description_pl": "Lista lotnisk na świecie; zachowano tylko 15 polskich lotnisk z GUS Transport, dla ich "
        "współrzędnych.",
        "license_pl": "Domena publiczna (dedykacja danych OurAirports)",
        "used_for_pl": ["Położenie lotnisk na mapie"],
    },
    "pl_bdoo": {
        "title_pl": "BDOO 2026: rzeki, jeziora, drogi krajowe i kolej",
        "description_pl": "Baza Danych Obiektów Ogólnogeograficznych (1:250 000), 16 pakietów wojewódzkich; warstwy "
        "OT_SWRS_L (rzeki), OT_PTWP_A (wielokąty wód powierzchniowych), OT_SKDR_L (drogi) i OT_SKTR_L (kolej).",
        "license_pl": "Dowolne użycie (dane otwarte GUGiK); podać źródło: GUGiK",
        "used_for_pl": ["Mapa: rzeki i jeziora", "Nazwy rzek i jezior", "Drogi i kolej na mapie heksów", "Gładkie linie dróg i kolei z ich długością"],
    },
    "pl_clc": {
        "title_pl": "CORINE Land Cover 2018 (CLC18_PL)",
        "description_pl": "Poligony pokrycia terenu Polski (150 510 poligonów, 44-klasowa nomenklatura CORINE, najmniejsza "
        "jednostka 25 ha) oraz ok. 1 km za granicą, odczytane stronami z usługi ArcGIS GIOŚ i zrasteryzowane do siatki "
        "0,0025 stopnia długości i szerokości geograficznej. Udziały pokrycia i biom każdego heksa pochodzą z pikseli "
        "wewnątrz niego.",
        "license_pl": "Dowolne użycie; podać źródło: IGiK / GIOŚ / Unia Europejska (CORINE Land Cover 2018, "
        "clc.gios.gov.pl) i zaznaczyć, że dane zostały przetworzone",
        "used_for_pl": ["Pokrycie terenu heksów (biomy)", "Udział lasów, gruntów ornych i terenów zabudowanych"],
        "attribution_pl": "Projekt Corine Land Cover 2018 w Polsce został zrealizowany przez Instytut Geodezji i "
        "Kartografii i sfinansowany ze środków Unii Europejskiej. Wyniki projektu zostały pozyskane ze strony "
        "internetowej Głównego Inspektoratu Ochrony Środowiska clc.gios.gov.pl. Dane zostały przetworzone na potrzeby "
        "mapy.",
    },
    "pl_dbw": {
        "title_pl": "GUS Dziedzinowa Baza Wiedzy (DBW)",
        "description_pl": "Mediana ceny mieszkania za m² (powiat), PKB i PWD (podregion), mediana wieku (gmina), pomoc "
        "społeczna (powiat), ludność (powiat, opcjonalnie gmina), zgony według przyczyn (powiat), średnia długość życia "
        "(podregion).",
        "license_pl": "CC BY 4.0",
        "used_for_pl": ["Wartość mieszkań", "PKB", "Mediana wieku", "Ubóstwo", "Wzrost", "Udogodnienia"],
    },
    "pl_etopo": {
        "title_pl": "ETOPO 2022, rzeźba terenu 15 sekund łuku (NOAA, przez ERDDAP)",
        "description_pl": "Wysokość terenu lądowego i głębokość morza dla obszaru pobierania danych, co 30 sekund łuku "
        "(ok. 0,9 km na 0,6 km w Polsce). Wysokość i chropowatość każdego heksa pochodzą z tych próbek.",
        "license_pl": "Domena publiczna (praca rządu USA)",
        "used_for_pl": ["Wysokość każdego heksa", "Rzeźba terenu (wzgórza, góry)", "Głębokość morza (Bałtyk)"],
    },
    "pl_fua": {
        "title_pl": "Obszary funkcjonalne miast (FUA) według gmin",
        "description_pl": "55 polskich obszarów funkcjonalnych miast (miasto i gminy, z których 15% lub więcej mieszkańców "
        "dojeżdża do miasta), wraz z ludnością każdej gminy członkowskiej (2024).",
        "license_pl": "Ponowne użycie Eurostat; CC BY 4.0",
        "used_for_pl": ["Obszar funkcjonalny każdej gminy", "Ludność metropolii"],
    },
    "pl_gus_ludnosc": {
        "title_pl": "Ludność i struktura Polski, 30 czerwca 2026",
        "description_pl": "Mieszkańcy każdej gminy na dzień 30.06.2026 (Tabl. 11), grupy wieku co 5 lat w gminach "
        "(Tabl. 12), wynik ogółem dla Polski (Tabl. 1) i powierzchnia gmin (Tabl. 19 z publikacji o powierzchni "
        "i ludności).",
        "license_pl": "GUS, CC BY 4.0",
        "used_for_pl": ["Ludność gmin i gęstość zaludnienia", "Struktura wieku mieszkańców"],
    },
    "pl_gus_place": {
        "title_pl": "Mediana wynagrodzeń brutto według miejsca zamieszkania (GUS)",
        "description_pl": "Mediana miesięcznego wynagrodzenia brutto pracowników według miejsca zamieszkania, maj 2026: "
        "gmina (Tabl. 13.B) i powiat (Tabl. 11.B), wraz z wartością dla Polski.",
        "license_pl": "CC BY 4.0",
        "used_for_pl": ["Mediana wynagrodzeń według gminy", "Mediana wynagrodzeń według powiatu"],
    },
    "pl_gus_praca": {
        "title_pl": "Pracujący według sekcji PKD i bezrobocie rejestrowane",
        "description_pl": "Osoby pracujące w gospodarce narodowej według miejsca zamieszkania, grudzień 2025: 19 sekcji "
        "PKD na powiat (Tabl. 26), suma na gminę (Tabl. 29), trzy sektory na gminę (Tabl. 3); bezrobocie rejestrowane "
        "na powiat, październik 2026.",
        "license_pl": "GUS, CC BY 4.0",
        "used_for_pl": ["Plony miast (zatrudnienie według sekcji)", "Soczewka bezrobocia", "Dzielnice"],
    },
    "pl_gus_transport": {
        "title_pl": "Lotniska i porty morskie, 2025",
        "description_pl": "Pasażerowie i ładunki 15 polskich lotnisk (Tabl. 110, 111) oraz ładunki portów morskich "
        "(Tabl. 137), rok 2025.",
        "license_pl": "GUS, CC BY 4.0",
        "used_for_pl": ["Lotniska i porty na warstwie infrastruktury"],
    },
    "pl_midas": {
        "title_pl": "MIDAS: aktywne obszary górnicze",
        "description_pl": "Poligony obszarów górniczych o statusie „aktualny”, których kopaliny to węgiel kamienny, węgiel "
        "brunatny, rudy miedzi, sól, ropa naftowa lub gaz ziemny; jako GeoJSON WGS84 z usługi ArcGIS PIG.",
        "license_pl": "CC BY 4.0",
        "used_for_pl": ["Miejsca wydobycia na warstwie zasobów"],
    },
    "pl_mon_weterani": {
        "title_pl": "Weterani według powiatów",
        "description_pl": "Weterani i weterani ranni (posiadacze statusu) według powiatów, kwartalnie.",
        "license_pl": "CC0",
        "used_for_pl": ["Soczewka weteranów"],
    },
    "pl_nsp": {
        "title_pl": "NSP 2021 według gmin: kraj urodzenia, wykształcenie, właściciele mieszkań",
        "description_pl": "Mieszkańcy urodzeni za granicą (BDL P4299) i mieszkańcy w wieku 13 lat i więcej z wykształceniem "
        "wyższym (BDL P4318), spis z 31.03.2021, według gmin.",
        "license_pl": "GUS, CC BY 4.0",
        "used_for_pl": ["Soczewka urodzonych za granicą", "Soczewka wykształcenia"],
    },
    "pl_nsp_dojazdy": {
        "title_pl": "Dojazdy do pracy, NSP 2021 (macierz przepływów)",
        "description_pl": "Pracujący według gminy zamieszkania i gminy pracy (przepływy co najmniej 3 osób) oraz sumy "
        "wyjeżdżających i przyjeżdżających dojeżdżających dla każdej jednostki.",
        "license_pl": "GUS, CC BY 4.0",
        "used_for_pl": ["Soczewka dojazdów", "Obszary metropolitalne", "Wiersze dojazdów w danych o mieszkańcach"],
    },
    "pl_nsp_obywatele": {
        "title_pl": "NSP 2021 według powiatów: grupy zawodowe i wykształcenie",
        "description_pl": "Mieszkańcy w wieku 13 lat i więcej według poziomu wykształcenia (BDL P4314) w powiatach oraz "
        "pochodzenie (zamieszkanie od urodzenia, BDL P4463, zsumowane z gmin), spis z 31.03.2021.",
        "license_pl": "GUS, CC BY 4.0",
        "used_for_pl": ["Wiersze mieszkańców: wykształcenie, pochodzenie"],
    },
    "pl_lesistosc": {
        "title_pl": "Lesistość według województw (GUS BDL)",
        "description_pl": "Lesistość (udział powierzchni leśnej w powierzchni ogólnej, BDL P1591) w każdym "
        "województwie w 2025 roku.",
        "license_pl": "GUS, CC BY 4.0",
        "used_for_pl": ["Test dokładności: udział lasów według województw"],
    },
    "pl_nsp_wyznania": {
        "title_pl": "Wyznanie religijne według gmin, NSP 2021",
        "description_pl": "Ludność każdej gminy według zadeklarowanego wyznania (Tabl. 7): rzymskokatolickie, inne "
        "wyznania, brak wyznania, odmowa odpowiedzi, nieustalone.",
        "license_pl": "GUS, CC BY 4.0",
        "used_for_pl": ["Soczewki wyznania i tradycji"],
    },
    "pl_prg": {
        "title_pl": "Państwowy Rejestr Granic (województwa, powiaty, gminy, wody morskie wewnętrzne)",
        "description_pl": "Granice administracyjne z usługi OGC API Features Państwowego Rejestru Granic oraz poligony "
        "polskich wód morskich wewnętrznych (zalewów).",
        "license_pl": "Dowolne użycie (dane otwarte GUGiK); podać źródło: GUGiK",
        "used_for_pl": ["Mapa: ląd i woda", "Granice województw", "Wyszukiwanie gmin i powiatów dla soczewek"],
    },
    "pl_psp": {
        "title_pl": "Interwencje PSP według gmin (tabl. 27)",
        "description_pl": "Interwencje straży pożarnej według gmin i kategorii, 2024 i 2025 (statystyki SWD PSP, tabl. 27).",
        "license_pl": "CC BY 4.0",
        "used_for_pl": ["Soczewka zagrożeń (interwencje pogodowe)"],
    },
    "pl_siedziby": {
        "title_pl": "Siedziby powiatów",
        "description_pl": "Oficjalna lista 314 powiatów i miast, które są ich siedzibami, stan na 1 stycznia 2022 (314 "
        "powiatów ziemskich i 66 miast na prawach powiatu, bez zmian od tego czasu).",
        "license_pl": "Informacja publiczna (GUS, z podaniem źródła)",
        "used_for_pl": ["Banery miast (siedziba każdego powiatu)"],
    },
    "pl_towns": {
        "title_pl": "Miejscowości (miasta) i ludność miast",
        "description_pl": "Wszystkie 1 026 miast z współrzędnymi, gminą, powiatem i ludnością ogółem. Położenie z PRNG, "
        "ludność z GUS Tabl. 20 połączona po kodzie gminy.",
        "license_pl": "Dane otwarte (PRNG); GUS, CC BY 4.0",
        "used_for_pl": ["Położenie miast", "Ludność miast", "Powiat z prawami miasta"],
    },
    "pl_ure_oze": {
        "title_pl": "Mapa OZE URE (instalacje odnawialnych źródeł energii)",
        "description_pl": "Koncesjonowane instalacje OZE z miejscowością, gminą, powiatem, województwem, mocą elektryczną "
        "(MW) i typem, stan na 30.09.2026; nie uwzględniono mikroinstalacji i morskich farm wiatrowych.",
        "license_pl": "Informacja sektora publicznego (ustawa o otwartych danych)",
        "used_for_pl": ["Farmy wiatrowe i słoneczne oraz elektrownie wodne na warstwie zasobów"],
    },
    "radon": {
        "title_pl": "Instytucje RAD-on (POL-on) i geokoder adresów GUGiK",
        "description_pl": "Aktywne publiczne uczelnie z adresami siedzib głównych oraz współrzędne głównej siedziby każdego "
        "miasta z usługi adresowej GUGiK (EPSG:2180).",
        "license_pl": "Dane otwarte administracji publicznej (warunki RAD-on nie są opublikowane; usługi GUGiK bezpłatne)",
        "used_for_pl": ["Lokalizacje dzielnic kampusowych"],
    },
    "idub": {
        "title_pl": "Uczelnie badawcze (IDUB, druga edycja)",
        "description_pl": "Komunikat ministerstwa o wyniku drugiego konkursu „Inicjatywa Doskonałości – Uczelnia Badawcza” "
        "(5 listopada 2026 r.) z dziesięcioma laureatami oraz współrzędne ich siedzib z usługi adresowej GUGiK.",
        "license_pl": "Dane otwarte administracji publicznej",
        "used_for_pl": ["Cuda: uczelnie badawcze"],
    },
    "cordis": {
        "title_pl": "Projekty Horyzontu Europa (CORDIS)",
        "description_pl": "Otwarta tabela uczestników projektów Horyzontu Europa z CORDIS (organization.csv): wkład netto UE "
        "z każdego udziału, zsumowany dla dziesięciu uczelni badawczych po numerze PIC.",
        "license_pl": "CC BY 4.0",
        "used_for_pl": ["Cuda: ranking uczelni badawczych"],
        "attribution_pl": "Dane projektów Horyzontu Europa: Komisja Europejska, CORDIS (CC BY 4.0).",
    },
    "mon_dane": {
        "title_pl": "Lotniska wojskowe, lądowiska i jednostki WOT",
        "description_pl": "Rejestr lotnisk wojskowych i lądowisk (decyzje Ministra Obrony Narodowej) oraz brygady i bataliony "
        "Wojsk Obrony Terytorialnej wraz z adresami.",
        "license_pl": "CC0",
        "used_for_pl": ["Warstwa wojskowa: lotniska, lądowiska, jednostki WOT"],
    },
    "nid": {
        "title_pl": "Rejestr pomników historii (NID)",
        "description_pl": "Elementy Pomników Historii Polski z klasą pomnika, datą wpisu, "
        "miejscem i współrzędnymi.",
        "license_pl": "Dane otwarte administracji publicznej (NID)",
        "used_for_pl": ["Cuda: zabytki techniki i lista Pomników Historii z 1994 roku"],
    },
    "pl_bdoo_kupw": {
        "title_pl": "BDOO 2026: poligony wojskowe",
        "description_pl": "Warstwa OT_KUPW_A (poligon wojskowy) Bazy Danych Obiektów Topograficznych, z pakietów 16 województw "
        "pobranych przez źródło pl_bdoo.",
        "license_pl": "Bezpłatne do dowolnego użytku (dane otwarte GUGiK); wymagane podanie: GUGiK",
        "used_for_pl": ["Warstwa wojskowa: poligony"],
    },
    "pl_mon_garrisons": {
        "title_pl": "Garnizony Sił Zbrojnych RP",
        "description_pl": "108 garnizonów wraz z siedzibą dowódcy, z załącznika do rozporządzenia z 3 lipca 2025 roku.",
        "license_pl": "Akt prawny (informacja publiczna)",
        "used_for_pl": ["Warstwa wojskowa: garnizony"],
    },
    "pl_parki": {
        "title_pl": "Parki narodowe: odwiedzający i obrysy",
        "description_pl": "Odwiedzający 23 parki narodowe w 2024 roku (tablica 9(175) GUS, część to zaokrąglone szacunki "
        "dyrekcji parków) oraz obrysy parków z usługi WFS GDOŚ.",
        "license_pl": "GUS: ponowne użycie z podaniem źródła; GDOŚ: dane otwarte administracji publicznej",
        "used_for_pl": ["Cuda: parki narodowe"],
        "attribution_pl": "Źródło: Główny Urząd Statystyczny (GUS), Ochrona środowiska 2025.",
    },
    "pot_frekwencja": {
        "title_pl": "Frekwencja w atrakcjach turystycznych w 2024 roku",
        "description_pl": "Raport PDF z liczbą odwiedzających muzea i obiekty w 2024 roku (dane muzeów pochodzą z GUS).",
        "license_pl": "Publiczny raport instytucji państwowej; licencja nie jest podana",
        "used_for_pl": ["Cuda: najczęściej odwiedzany obiekt z obiektu UNESCO"],
    },
    "unesco": {
        "title_pl": "Lista światowego dziedzictwa UNESCO (whc001)",
        "description_pl": "Obiekty wpisane na Listę Światowego Dziedzictwa, z Polską wśród państw-stron: rok wpisu, kategoria, "
        "punkt położenia i komponenty seryjne.",
        "license_pl": "CC BY-SA 4.0",
        "used_for_pl": ["Cuda: obiekty UNESCO i miejsce pamięci Auschwitz-Birkenau"],
        "attribution_pl": "Centrum Światowego Dziedzictwa UNESCO, Lista światowego dziedzictwa (whc001), CC BY-SA 4.0. "
        "Dane, które warstwa cudów bierze z tej listy (nazwy, lata wpisu, kategorie i położenia obiektów UNESCO oraz miejsca "
        "pamięci), są udostępniane na tej samej licencji, CC BY-SA 4.0 (share-alike).",
    },
    "pl_mf_jst": {
        "title_pl": "Budżety jednostek samorządu terytorialnego 2025",
        "description_pl": "Roczne sprawozdania budżetowe za 2025 rok gmin, miast na prawach powiatu i powiatów: dochody "
        "(Rb-27S), wydatki (Rb-28S) i zadłużenie (Rb-Z), zsumowane na powiat.",
        "license_pl": "Informacja publiczna (Ministerstwo Finansów, z podaniem źródła)",
        "used_for_pl": ["Budżety powiatów (dochody, wydatki, inwestycje, zadłużenie, transfery)"],
    },
    "pl_mf_cit": {
        "title_pl": "Indywidualne dane podatników CIT, rok podatkowy 2025",
        "description_pl": "Przychody, dochód i podatek należny podatników CIT z przychodami powyżej 50 mln euro oraz "
        "podatkowych grup kapitałowych, z zeznań za 2025 rok (stan na 1 sierpnia 2026).",
        "license_pl": "Informacja sektora publicznego, ponowne wykorzystanie bezpłatne; podać Ministerstwo Finansów jako "
        "źródło i zaznaczyć, że dane zostały przetworzone",
        "used_for_pl": ["Panel powiatu: największe firmy z siedzibą w powiecie według podatku CIT"],
        "attribution_pl": "Źródło: Ministerstwo Finansów (MF), Indywidualne dane podatników CIT, rok podatkowy 2025, stan "
        "na 1 sierpnia 2026. Dane przetworzone przez Hexa Poland.",
    },
    "pl_mf_wl": {
        "title_pl": "Wykaz podatników VAT (biała lista): siedziby podatników CIT",
        "description_pl": "Siedziba zarejestrowana każdego dużego podatnika CIT (stan na 27 listopada 2026) z wykazu "
        "podatników VAT Ministerstwa Finansów, przypisana do powiatu i gminy po nazwie miejscowości albo przez usługę "
        "adresową GUGiK.",
        "license_pl": "Informacja sektora publicznego, ponowne wykorzystanie bezpłatne; podać Ministerstwo Finansów jako "
        "źródło i zaznaczyć, że dane zostały przetworzone",
        "used_for_pl": ["Panel powiatu: siedziby największych podatników CIT"],
        "attribution_pl": "Źródło: Ministerstwo Finansów (MF), Wykaz podatników VAT (API), stan na 27 listopada 2026; "
        "adresy przypisane przez usługę adresową GUGiK. Dane przetworzone przez Hexa Poland.",
    },
    "pl_sp_spolki": {
        "title_pl": "Spółki z udziałem Skarbu Państwa",
        "description_pl": "Wykaz spółek, w których Skarb Państwa posiada akcje lub udziały bezpośrednio, z numerem NIP, "
        "statusem i udziałem Skarbu Państwa w kapitale.",
        "license_pl": "CC BY 4.0",
        "used_for_pl": ["Panel powiatu: znacznik spółek z bezpośrednim udziałem Skarbu Państwa"],
        "attribution_pl": "Źródło: Prokuratoria Generalna Rzeczypospolitej Polskiej, Wykaz spółek z udziałem Skarbu "
        "Państwa (dane.gov.pl, CC BY 4.0).",
    },
    "pl_mf_klasyfikacja": {
        "title_pl": "Klasyfikacja budżetowa: działy",
        "description_pl": "Urzędowe nazwy działów klasyfikacji budżetowej z załącznika 2 do rozporządzenia Ministra "
        "Finansów w sprawie szczegółowej klasyfikacji dochodów, wydatków, przychodów i rozchodów (tekst jednolity z 17 "
        "stycznia 2022; późniejsze zmiany do 2025 roku dotyczą rozdziałów, nie nazw działów).",
        "license_pl": "Informacja publiczna (akt prawny, Dz.U. 2022 poz. 513; akty prawne nie są chronione prawem autorskim)",
        "used_for_pl": ["Nazwy działów wydatków w budżetach powiatów (np. 801 Oświata i wychowanie)"],
    },
    "wikidata": {
        "title_pl": "Wikidata (powiązane obiekty naszych miejsc)",
        "description_pl": "Obiekty znalezione po kodzie ICAO, numerze Światowego Dziedzictwa UNESCO, klasie w Polsce albo numerze "
        "rejestru zabytków: etykieta, opis, klasy, współrzędne (nie dla lotnisk wojskowych), tytuły artykułów Wikipedii, liczba "
        "wersji językowych i oficjalna strona. Czytane przez interfejs action API (wyszukiwanie i wbgetentities) serwisu "
        "wikidata.org; usługa zapytań SPARQL nie jest używana. Służy tylko do łączenia miejsc z artykułami i stronami; żadne liczby "
        "z niej nie są brane.",
        "license_pl": "CC0 1.0",
        "used_for_pl": ["Miejsca: linki do Wikipedii i oficjalnych stron lotnisk, portów, parków, uczelni, obiektów UNESCO, "
        "elektrowni, kopalń i zabytków"],
        "attribution_pl": "Wikidata, CC0 1.0 (dedykacja domeny publicznej).",
    },
    "wikipedia": {
        "title_pl": "Wstępy artykułów Wikipedii (polskiej i angielskiej)",
        "description_pl": "Pierwsze zdanie wstępu polskiego i angielskiego artykułu Wikipedii o każdym miejscu z pewnym powiązaniem "
        "w Wikidata, z tytułem, wersją, z której zostało przeczytane, i linkiem do tej wersji.",
        "license_pl": "CC BY-SA 4.0",
        "used_for_pl": ["Miejsca: cytat „Z Wikipedii” na karcie obiektu"],
        "attribution_pl": "Cytaty: Wikipedia, tekst na licencji CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/); "
        "każdy cytat podaje artykuł i link do wersji, z której pochodzi; autorzy: współtwórcy artykułu.",
    },
    "pl_leagues": {
        "title_pl": "Kluby sześciu najwyższych lig męskich, sezon 2026/27",
        "description_pl": "Nazwy klubów najwyższej ligi męskiej w piłce nożnej, siatkówce, koszykówce, piłce ręcznej, żużlu i hokeju "
        "na lodzie w sezonie 2026/27 oraz miejscowość, pod którą lista klubów organizatora ligi je podaje. Tylko nazwy, bez "
        "statystyk i tabel.",
        "license_pl": "Fakty (nazwy klubów) odczytane z publicznych list klubów organizatorów lig; zawartość baz danych nie jest "
        "przejmowana",
        "used_for_pl": ["Miejsca: liga klubu"],
    },
    "pl_club_logos": {
        "title_pl": "Logotypy klubów sportowych (Wikimedia Commons i strony klubów)",
        "description_pl": "Logo każdego klubu z zakładki Miejsca powiatu: plik z Wikimedia Commons wskazany przez obraz logo elementu "
        "klubu w Wikidata, a gdy go nie ma, logo wskazane przez stronę główną oficjalnej strony klubu (z poszanowaniem robots.txt).",
        "license_pl": "Logotypy są znakami towarowymi klubów i nie są objęte licencją MIT tego projektu; każdy plik z Commons ma własną "
        "licencję, a licencja i autor są zapisane przy każdym logo w danych; karta łączy każde logo z jego stroną źródłową; dane "
        "Wikidata są na licencji CC0; logo ze strony klubu służy wyłącznie do oznaczenia tego klubu i jest usuwane na prośbę właściciela",
        "used_for_pl": ["Miejsca: logo obok każdego klubu powiatu i na karcie jego obiektu"],
        "attribution_pl": "Logotypy są znakami towarowymi klubów. Logotypy z Commons: Wikimedia Commons, każdy na licencji zapisanej "
        "przy pliku; dane o klubach: Wikidata (CC0).",
    },
    "pl_cit_logos": {
        "title_pl": "Logotypy największych podatników CIT (Wikimedia Commons i strony firm)",
        "description_pl": "Logo każdej firmy wymienionej obok kwoty CIT: plik z Wikimedia Commons powiązany z elementem "
        "firmy w Wikidata (dopasowanie po NIP lub numerze KRS), a gdy go nie ma, logo wskazane przez stronę główną firmy "
        "(z poszanowaniem robots.txt).",
        "license_pl": "Logotypy są znakami towarowymi ich właścicieli i nie są objęte licencją MIT tego projektu; każdy plik "
        "z Commons ma własną licencję, a licencja i autor są zapisane przy każdym logo w danych; panel łączy każde logo z jego stroną źródłową; dane Wikidata są na licencji CC0; logo ze strony "
        "firmy służy wyłącznie do oznaczenia tej firmy i jest usuwane na prośbę właściciela",
        "used_for_pl": ["Panel powiatu: logo obok każdej z największych firm według CIT"],
        "attribution_pl": "Logotypy są znakami towarowymi ich właścicieli. Logotypy z Commons: Wikimedia Commons, każdy na "
        "licencji zapisanej przy pliku; dane o firmach: Wikidata (CC0).",
    },
    "pl_krs_pkd": {
        "title_pl": "Krajowy Rejestr Sądowy (KRS): przeważające PKD dużych podatników CIT",
        "description_pl": "Odpis aktualny z rejestru przedsiębiorców Otwartego API KRS dla każdego dużego podatnika CIT "
        "z numerem KRS przypisanego do powiatu: kod, dział i opis przeważającej działalności PKD.",
        "license_pl": "Informacja sektora publicznego, ponowne wykorzystanie bezpłatne (Otwarte API KRS, Ministerstwo Sprawiedliwości)",
        "used_for_pl": ["Panel powiatu: największe firmy w branżach w sekcji Praca"],
        "attribution_pl": "Źródło: Ministerstwo Sprawiedliwości, Krajowy Rejestr Sądowy (Otwarte API KRS). "
        "Dane przetworzone przez Hexa Poland.",
    },
    "pl_gus_podmioty": {
        "title_pl": "Podmioty REGON według klas wielkości w powiatach (GUS BDL P2315)",
        "description_pl": "Liczba podmiotów wpisanych do rejestru REGON według deklarowanej klasy wielkości "
        "(0–9, 10–49, 50–249, 250–999, 1000 i więcej; BDL P2315) w powiatach, 2025.",
        "license_pl": "GUS, CC BY 4.0",
        "used_for_pl": ["Panel powiatu: podmioty REGON według klas wielkości w sekcji Praca"],
    },
}


PUBLISHER_PL: dict[str, str] = {
    "cordis": "Komisja Europejska, Urząd Publikacji (CORDIS)",
    "eurostat_rago": "Komisja Europejska, Eurostat",
    "gddkia_gpr": "Generalna Dyrekcja Dróg Krajowych i Autostrad",
    "gdos_mezoregiony": "Generalna Dyrekcja Ochrony Środowiska",
    "gisco_ports": "Komisja Europejska, Eurostat (GISCO)",
    "idub": "Ministerstwo Nauki i Szkolnictwa Wyższego (gov.pl); Główny Urząd Geodezji i Kartografii",
    "imgw_warnings": "Instytut Meteorologii i Gospodarki Wodnej",
    "jrc_ppdb": "Komisja Europejska, Wspólne Centrum Badawcze",
    "mon_dane": "Ministerstwo Obrony Narodowej",
    "natural_earth": "Natural Earth",
    "nid": "Narodowy Instytut Dziedzictwa",
    "ourairports": "OurAirports (David Megginson)",
    "pl_bdoo": "Główny Urząd Geodezji i Kartografii",
    "pl_bdoo_kupw": "Główny Urząd Geodezji i Kartografii",
    "pl_bilans": "Państwowy Instytut Geologiczny, Państwowy Instytut Badawczy",
    "pl_clc": "Główny Inspektorat Ochrony Środowiska; Instytut Geodezji i Kartografii",
    "pl_dbw": "Główny Urząd Statystyczny",
    "pl_etopo": "Amerykańskie Narodowe Centra Informacji o Środowisku (NOAA NCEI)",
    "pl_fua": "Komisja Europejska, Eurostat",
    "pl_gospodarstwa": "Główny Urząd Statystyczny",
    "pl_gus_ludnosc": "Główny Urząd Statystyczny",
    "pl_gus_place": "Główny Urząd Statystyczny",
    "pl_gus_praca": "Główny Urząd Statystyczny",
    "pl_gus_transport": "Główny Urząd Statystyczny",
    "pl_lesistosc": "Główny Urząd Statystyczny",
    "pl_midas": "Państwowy Instytut Geologiczny, Państwowy Instytut Badawczy",
    "pl_mon_garrisons": "Minister Obrony Narodowej",
    "pl_mf_cit": "Ministerstwo Finansów",
    "pl_mf_jst": "Ministerstwo Finansów",
    "pl_mf_wl": "Ministerstwo Finansów, Krajowa Administracja Skarbowa; Główny Urząd Geodezji i Kartografii",
    "pl_sp_spolki": "Prokuratoria Generalna Rzeczypospolitej Polskiej (dane.gov.pl)",
    "pl_mf_klasyfikacja": "Minister Finansów (Dziennik Ustaw)",
    "pl_mon_weterani": "Ministerstwo Obrony Narodowej",
    "pl_nsp": "Główny Urząd Statystyczny",
    "pl_nsp_dojazdy": "Główny Urząd Statystyczny",
    "pl_nsp_obywatele": "Główny Urząd Statystyczny",
    "pl_nsp_wyznania": "Główny Urząd Statystyczny",
    "pl_parki": "Główny Urząd Statystyczny; Generalna Dyrekcja Ochrony Środowiska",
    "pl_prg": "Główny Urząd Geodezji i Kartografii",
    "pl_psp": "Komenda Główna Państwowej Straży Pożarnej",
    "pl_siedziby": "Główny Urząd Statystyczny",
    "pl_towns": "Główny Urząd Geodezji i Kartografii; Główny Urząd Statystyczny",
    "pl_ure_oze": "Urząd Regulacji Energetyki",
    "pot_frekwencja": "Polska Organizacja Turystyczna",
    "radon": "Ministerstwo Nauki i Szkolnictwa Wyższego (OPI PIB, RAD-on); Główny Urząd Geodezji i Kartografii",
    "unesco": "Centrum Światowego Dziedzictwa UNESCO",
    "pl_leagues": "Ekstraklasa, PlusLiga, PLK, ORLEN Superliga, PGE Ekstraliga, PZHL",
    "wikidata": "Fundacja Wikimedia",
    "wikipedia": "Fundacja Wikimedia",
    "pl_cit_logos": "Wikimedia Foundation (Wikidata, Wikimedia Commons); strony internetowe firm; rejestr KRS (Ministerstwo Sprawiedliwości)",
    "pl_club_logos": "Wikimedia Foundation (Wikidata, Wikimedia Commons); strony internetowe klubów",
    "pl_krs_pkd": "Ministerstwo Sprawiedliwości (Krajowy Rejestr Sądowy, Otwarte API)",
    "pl_gus_podmioty": "Główny Urząd Statystyczny",
}

def _texts(s) -> dict:
    pl = SOURCE_TEXTS_PL.get(s.id, {})
    info = s.info
    used = info.used_for or []
    return {
        "publisher_pl": PUBLISHER_PL.get(s.id, ""),
        "title_pl": pl.get("title_pl", ""),
        "description_pl": pl.get("description_pl", ""),
        "license_pl": pl.get("license_pl", ""),
        "used_for_pl": pl.get("used_for_pl", [""] * len(used)),
        "attribution_pl": pl.get("attribution_pl", "" if info.attribution is not None else None),
    }


COLLAPSE_FROM = 5
FILES_RULE = ("Five or more requests to the same web address are cited once: the address, the number of files, the first and last "
              "retrieval date, their total size and a SHA-256 digest of their digests. Every request is listed in the pipeline's raw manifest.")
FILES_RULE_PL = ("Pięć lub więcej zapytań pod ten sam adres internetowy jest podanych razem: adres, liczba plików, data pierwszego "
                 "i ostatniego pobrania, łączny rozmiar i skrót SHA-256 ich skrótów. Każde zapytanie jest w manifeście danych surowych potoku.")


def service_of(url: str) -> str:
    return re.sub(r"/\d{9,}$", "/{id}", url.split("?", 1)[0])


def collapse_files(files: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for f in files:
        groups.setdefault(service_of(f["url"]), []).append(f)
    out = [f for rows in groups.values() if len(rows) < COLLAPSE_FROM for f in rows]
    for url, rows in sorted(groups.items()):
        if len(rows) < COLLAPSE_FROM:
            continue
        digest = hashlib.sha256("".join(r["sha256"] for r in sorted(rows, key=lambda r: r["file"])).encode()).hexdigest()
        dates = sorted(r["retrieved"] for r in rows)
        out.append({"file": f"{len(rows)} requests", "url": url, "retrieved": dates[0], "retrieved_to": dates[-1], "count": len(rows),
                    "sha256": digest, "bytes": sum(r["bytes"] for r in rows)})
    return sorted(out, key=lambda f: (f["url"], f["file"]))


def build() -> None:
    out = []
    for s in SOURCES:
        try:
            payload = load_interim_payload(s.id)
        except FileNotFoundError:
            payload = {}
        manifest = read_manifest(s.id)
        if not manifest:
            continue
        used = payload.get("files")
        names = sorted(manifest) if used is None else [f for f in sorted(used) if f in manifest]
        if used is not None and len(names) < len(used):
            print(f"    ! {s.id}: {len(used) - len(names)} used file(s) missing from manifest")
        files = [
            {"file": name, "url": m["url"], "retrieved": m["retrieved"], "sha256": m["sha256"], "bytes": m["bytes"]}
            for name in names
            for m in [manifest[name]]
        ]
        collapsed = collapse_files(files)
        extra = {}
        if len(collapsed) < len(files):
            files, extra = collapsed, {"files_rule": FILES_RULE, "files_rule_pl": FILES_RULE_PL}
        vintage = payload.get("vintage")
        info = {**s.info.to_dict(), **SOURCE_OVERRIDES_EN.get(s.id, {})}
        out.append({**info, **_texts(s), "vintage": vintage, "files": files, **extra})
    write_web("sources.json", out)
