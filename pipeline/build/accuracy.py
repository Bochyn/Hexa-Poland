from __future__ import annotations

import json
from pathlib import Path

from .. import check as checks
from ..core.paths import INTERIM, WEB_DATA
from ..core.store import write_web

REQUIRES = ["world.json", "cities.json", "counties.json", "states.json", "nation.json", "infrastructure.json", "wonders.json",
            "districts.json", "resources.json", "military.json", "pl_towns", "pl_gus_ludnosc", "pl_gus_praca", "pl_dbw",
            "pl_lesistosc"]
PRODUCES = ["accuracy.json"]
RUN_LAST = True

ISSUES_URL = "https://github.com/Bochyn/Hexa-Poland/issues"
WEB_FILES = ["world.json", "cities.json", "counties.json", "states.json", "nation.json", "infrastructure.json", "wonders.json",
             "districts.json", "resources.json", "military.json"]

REVIEW = {
    "date": "2026-11-28", "checked": 320, "ok": 306, "wrong": 1, "wrong_fixed": 1, "unverifiable": 13, "unverifiable_fixed": 4,
    "unverifiable_remaining": {"corine_shares": 6, "trade_lengths": 3}, "recomputation_differences": 0,
    "seats": {"checked": 380, "mismatches": 0, "ring_powiats_differ_by_rule": 45},
}

TEXTS = {
    "complete_units.name": {"en": "Complete units", "pl": "Komplet jednostek"},
    "complete_units.description": {
        "en": "Counts the voivodeships, powiats and gminas in the map data and lists the gminas that own no hex. A hex belongs "
              "to the gmina that holds its centre, so a gmina can end up with none.",
        "pl": "Liczy województwa, powiaty i gminy w danych mapy i wylicza gminy bez własnego heksa. Heks należy do gminy, "
              "w której leży jego środek, więc gmina może nie mieć żadnego."},
    "complete_units.threshold": {"en": "16 voivodeships, 380 powiats, 2,479 gminas; gminas without a hex listed with the reason",
                                 "pl": "16 województw, 380 powiatów, 2 479 gmin; gminy bez heksa wypisane z powodem"},
    "reason.no_hex_small": {"en": "Smaller than one hex; every hex it touches is held by a bigger gmina.",
                            "pl": "Mniejsza niż jeden heks; każdy heks, którego dotyka, należy do większej gminy."},
    "reason.no_hex_held": {"en": "Larger than one hex, but the centre of each hex inside it is held by a neighbouring gmina.",
                           "pl": "Większa niż heks, ale środek każdego heksa w jej granicach przypada sąsiedniej gminie."},
    "reason.no_hex_unknown": {"en": "Area unknown; no hex of its own.", "pl": "Powierzchnia nieznana; brak własnego heksa."},
    "town_positions.name": {"en": "Position of towns", "pl": "Położenie miast"},
    "town_positions.description": {
        "en": "Each of the 1,026 towns (coordinates from the State Register of Geographical Names, PRNG) has a banner whose hex "
              "centre lies close to the town's point.",
        "pl": "Każde z 1 026 miast (współrzędne z Państwowego Rejestru Nazw Geograficznych, PRNG) ma baner w heksie, "
              "którego środek leży blisko punktu miasta."},
    "town_positions.threshold": {"en": "At most 8.7 km from the PRNG point (one hex width)",
                                 "pl": "Najwyżej 8,7 km od punktu PRNG (szerokość jednego heksa)"},
    "banner_powiat.name": {"en": "Banner in the right powiat", "pl": "Baner w heksie swojego powiatu"},
    "banner_powiat.description": {
        "en": "The hex with a town's banner should belong to a gmina of the town's own powiat. A border hex belongs to the gmina "
              "that holds its centre, which can lie in the next powiat.",
        "pl": "Heks z banerem miasta powinien należeć do gminy z powiatu tego miasta. Heks na granicy należy do gminy, "
              "w której leży jego środek, a ta może być w sąsiednim powiecie."},
    "banner_powiat.threshold": {"en": "Every banner in its own powiat; border hexes listed",
                                "pl": "Każdy baner w swoim powiecie; heksy graniczne wypisane"},
    "reason.other_powiat": {"en": "Border hex: it belongs to the gmina that holds its centre, in the neighbouring powiat.",
                            "pl": "Heks graniczny: należy do gminy, w której leży jego środek, w sąsiednim powiecie."},
    "control_sums.name": {"en": "Control sums", "pl": "Sumy kontrolne"},
    "control_sums.description": {
        "en": "The population of the gminas, the working residents of the powiats and the GDP of the podregions are added up and "
              "compared with the national figure published by GUS.",
        "pl": "Ludność gmin, pracujący w powiatach i PKB podregionów są sumowane i porównywane z liczbą dla kraju "
              "opublikowaną przez GUS."},
    "control_sums.threshold": {"en": "Equal to the published national figure; GDP within a 5 mln PLN rounding tolerance",
                               "pl": "Równe liczbie dla kraju; PKB w granicach 5 mln zł zaokrąglenia"},
    "reason.sum_rounding": {
        "en": "Rounding in the source: GUS publishes national GDP of 3,669,531 mln PLN and its 73 podregions add up to "
              "3,669,529 mln, a difference of 2 mln PLN.",
        "pl": "Zaokrąglenie w źródle: GUS podaje PKB kraju 3 669 531 mln zł, a 73 podregiony dają razem 3 669 529 mln, "
              "czyli różnica 2 mln zł."},
    "sum.gmina population = Poland": {"en": "gmina population = Poland", "pl": "ludność gmin = Polska"},
    "sum.working residents, sum of 380 powiats": {"en": "working residents, sum of 380 powiats", "pl": "pracujący, suma 380 powiatów"},
    "sum.working residents, GUS powiat rows": {"en": "working residents, GUS powiat rows", "pl": "pracujący, wiersze powiatów z GUS"},
    "sum.GDP of 73 podregions, mln PLN": {"en": "GDP of 73 podregions, mln PLN", "pl": "PKB 73 podregionów, mln zł"},
    "sum.GDP of 380 powiats, mln PLN": {"en": "GDP of 380 powiats, mln PLN", "pl": "PKB 380 powiatów, mln zł"},
    "forest_share.name": {"en": "Forest share", "pl": "Lesistość"},
    "forest_share.description": {
        "en": "The mean CORINE forest share of each voivodeship's hexes against the GUS forest cover (Local Data Bank, variable "
              "194828, 2025). Counted directly on the CORINE 2018 raster over the PRG polygons, forest (311-313) is within 0.6 "
              "points of the hex mean in every voivodeship, so hex sampling does not explain the surplus; water in the GUS "
              "total area explains 0.3 to 1.9 points of it, and 2.6 to 3.5 points in LB, MA, PK, PM and ZP stay unexplained.",
        "pl": "Średni udział lasów CORINE w heksach każdego województwa porównany z lesistością z GUS (Bank Danych "
              "Lokalnych, zmienna 194828, 2025). Policzone wprost na rastrze CORINE 2018 w poligonach PRG, las (311-313) "
              "różni się od średniej z heksów o najwyżej 0,6 punktu w każdym województwie, więc próbkowanie heksami nie "
              "tłumaczy nadwyżki; woda w powierzchni ogólnej GUS tłumaczy z niej 0,3 do 1,9 punktu, a 2,6 do 3,5 punktu "
              "w LB, MA, PK, PM i ZP pozostaje niewyjaśnione."},
    "forest_share.threshold": {"en": "Within 3 percentage points of GUS in each voivodeship; the exceptions are listed",
                               "pl": "W granicach 3 punktów procentowych od GUS w każdym województwie; wyjątki wypisane"},
    "forest_share.definition_note": {
        "en": "The definitions differ. CORINE sees land cover: what grows on the ground. GUS counts forest land from the land "
              "register, as a share of the administrative area. A gap of a few points is therefore expected.",
        "pl": "Definicje się różnią. CORINE widzi pokrycie terenu, czyli to, co rośnie na ziemi. GUS liczy grunty leśne "
              "z ewidencji gruntów, jako udział w powierzchni administracyjnej. Różnica kilku punktów jest więc oczekiwana."},
    "reason.forest_definition": {
        "en": "Above the 3 point tolerance: CORINE land cover and the GUS land register count forest differently. The "
              "measured components are in the test description.",
        "pl": "Powyżej tolerancji 3 punktów: pokrycie terenu CORINE i ewidencja gruntów GUS inaczej liczą las. "
              "Zmierzone składniki są w opisie testu."},
    "named_places.name": {"en": "Named places", "pl": "Wybrane miejsca"},
    "named_places.description": {
        "en": "Places a visitor knows, written as assertions on the map data: spits with water on both sides, lagoons, a "
              "lake, peaks, rivers and motorways through cities, banners, landmarks, ports, mines and a training range.",
        "pl": "Miejsca, które odwiedzający zna, zapisane jako asercje na danych mapy: mierzeje z wodą po obu stronach, "
              "zalewy, jezioro, szczyty, rzeki i autostrady przez miasta, banery, zabytki, porty, kopalnie i poligon."},
    "named_places.threshold": {"en": "Every place holds", "pl": "Każde miejsce się zgadza"},
    "reason.place_gap": {"en": "Known gap in the data; see the place's detail.", "pl": "Znana luka w danych; zobacz szczegół miejsca."},
    "withheld_production.name": {"en": "Withheld production figures", "pl": "Utajnione dane o produkcji"},
    "withheld_production.description": {
        "en": "GUS withholds some sections of B to F (mining, manufacturing, energy, water supply, construction) for a few "
              "powiats. Their production is the sum of the sections GUS discloses, so it is a lower bound.",
        "pl": "GUS utajnia niektóre sekcje B do F (górnictwo, przetwórstwo, energetyka, wodociągi, budownictwo) w kilku "
              "powiatach. Ich produkcja to suma ujawnionych sekcji, więc jest dolnym ograniczeniem."},
    "withheld_production.threshold": {"en": "Each such powiat is listed and shown as a lower bound",
                                      "pl": "Każdy taki powiat jest wypisany i pokazany jako dolne ograniczenie"},
    "reason.withheld_sections": {"en": "GUS withheld at least one section of B to F; the figure is a lower bound.",
                                 "pl": "GUS utajnił co najmniej jedną sekcję B do F; liczba jest dolnym ograniczeniem."},
    "estimated_gdp.name": {"en": "Estimated GDP", "pl": "Szacowany PKB"},
    "estimated_gdp.description": {
        "en": "GUS publishes GDP for 73 podregions. Six cities are a whole podregion and carry its figure exactly; every other "
              "powiat gets a share of its podregion, marked as an estimate.",
        "pl": "GUS podaje PKB dla 73 podregionów. Sześć miast to cały podregion i ma jego liczbę dokładnie; każdy inny "
              "powiat dostaje udział w swoim podregionie, oznaczony jako szacunek."},
    "estimated_gdp.threshold": {"en": "Exact only for the six city podregions; every other powiat is an estimate by the rule",
                                "pl": "Dokładny tylko w sześciu podregionach-miastach; każdy inny powiat to szacunek wg reguły"},
    "independent_review.name": {"en": "Independent review", "pl": "Niezależna recenzja"},
    "independent_review.description": {
        "en": "A fresh reviewer, independent of the authors, compared 20 values from each of the 16 data files with the "
              "sources (320 in all) and recomputed whole data sets. This is a static summary of the review of 28 November "
              "2026; the check does not recompute it. 306 values were right, 1 was wrong and is fixed (trade loops), 13 could "
              "not be verified, 4 of them fixed since from the ministry file and CORDIS.",
        "pl": "Świeży recenzent, niezależny od autorów, porównał ze źródłami po 20 wartości z każdego z 16 plików danych "
              "(razem 320) i przeliczył całe zbiory. To stałe podsumowanie recenzji z 28 listopada 2026; sprawdzenie "
              "go nie przelicza. 306 wartości było dobrych, 1 błędna (pętle szlaków) jest poprawiona, 13 nie dało się "
              "zweryfikować, w tym 4 poprawione od tego czasu z pliku ministerstwa i CORDIS."},
    "independent_review.threshold": {"en": "No wrong value left open; full recomputations without differences",
                                     "pl": "Brak otwartych błędnych wartości; pełne przeliczenia bez różnic"},
    "item.corine_shares": {"en": "CORINE land-cover shares (6 values)", "pl": "Udziały pokrycia terenu CORINE (6 wartości)"},
    "reason.corine_shares": {"en": "No independent source to compare with; they can only be recomputed from the same raster.",
                             "pl": "Brak niezależnego źródła do porównania; można je tylko przeliczyć z tego samego rastra."},
    "item.trade_lengths": {"en": "Road corridor lengths (3 values)", "pl": "Długości korytarzy drogowych (3 wartości)"},
    "reason.trade_lengths": {"en": "No published figure to compare with.", "pl": "Brak opublikowanej liczby do porównania."},
    "item.seats": {"en": "45 ring powiats", "pl": "45 powiatów ziemskich wokół miast"},
    "reason.seats": {"en": "Their seat differs from the GUS list by the seat rule (nation rules); the other 335 of 380 match, 0 mismatches.",
                     "pl": "Ich siedziba różni się od listy GUS przez regułę siedziby (reguły kraju); pozostałe 335 z 380 się "
                           "zgadza, 0 niezgodności."},
}


def _t(key: str) -> tuple[str, str]:
    t = TEXTS.get(key)
    return (t["en"], t["pl"] or "") if t else ("", "")


def _exception(e: dict) -> dict:
    en, pl = _t(f"reason.{e['reason']}")
    out = {"item": e["item"], "reason": en, "reason_pl": pl}
    if "value" in e:
        out["value"] = e["value"]
    return out


def _texted(t: dict) -> dict:
    name, name_pl = _t(f"{t['id']}.name")
    desc, desc_pl = _t(f"{t['id']}.description")
    thr, thr_pl = _t(f"{t['id']}.threshold")
    values = dict(t["values"])
    if t["id"] == "control_sums":
        values["sums"] = [{**s, "name": _t(f"sum.{s['name']}")[0] or s["name"], "name_pl": _t(f"sum.{s['name']}")[1]}
                          for s in values["sums"]]
    if t["id"] == "forest_share":
        values["definition_note"], values["definition_note_pl"] = _t("forest_share.definition_note")
    return {"id": t["id"], "name": name, "name_pl": name_pl, "description": desc, "description_pl": desc_pl,
            "threshold": thr, "threshold_pl": thr_pl, "result": t["result"], "checked": t["checked"],
            "exceptions": [_exception(e) for e in t["exceptions"]], "values": values}


def _review() -> dict:
    ex = [{"item": f"item.{k}", "reason": k} for k in ("corine_shares", "trade_lengths", "seats")]
    exceptions = []
    for e in ex:
        item, item_pl = _t(e["item"])
        reason, reason_pl = _t(f"reason.{e['reason']}")
        exceptions.append({"item": item, "item_pl": item_pl, "reason": reason, "reason_pl": reason_pl})
    name, name_pl = _t("independent_review.name")
    desc, desc_pl = _t("independent_review.description")
    thr, thr_pl = _t("independent_review.threshold")
    return {"id": "independent_review", "name": name, "name_pl": name_pl, "description": desc, "description_pl": desc_pl,
            "threshold": thr, "threshold_pl": thr_pl, "result": "pass_with_exceptions", "checked": REVIEW["checked"],
            "exceptions": exceptions, "values": {**REVIEW, "static": True}}


def build_doc(docs: dict, interim_dir: Path) -> dict:
    tests = [_texted(t) for t in checks.accuracy_tests(docs, interim_dir)]
    return {"version": 1, "generated_from": "pipeline check", "issues_url": ISSUES_URL, "tests": [*tests, _review()]}


def load_docs(web_dir: Path) -> dict:
    docs = {}
    for name in WEB_FILES:
        try:
            docs[name] = json.loads((Path(web_dir) / name).read_text())
        except (OSError, ValueError):
            pass
    return docs


def build() -> None:
    docs = load_docs(WEB_DATA)
    missing = [n for n in ("world.json", "cities.json") if n not in docs]
    if missing:
        raise FileNotFoundError(f"accuracy needs {', '.join(missing)} in web/data: run the builders first")
    doc = build_doc(docs, INTERIM)
    for t in doc["tests"]:
        print(f"    {t['id']:20} {t['result']:22} checked {t['checked']}, {len(t['exceptions'])} exceptions")
    write_web("accuracy.json", doc)


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "accuracy.json"
    if not path.exists():
        return [("NOTE", "accuracy.json not built (run: uv run --frozen python -m pipeline build accuracy --offline)")]
    doc = json.loads(path.read_text())
    out: list[tuple[str, str]] = []
    for k in ("version", "generated_from", "issues_url", "tests"):
        if k not in doc:
            out.append(("FAIL", f"accuracy.json: missing key {k!r}"))
    if out:
        return out
    ids, bad = set(), []
    for t in doc["tests"]:
        if t.get("id") in ids:
            bad.append(f"duplicate id {t.get('id')}")
        ids.add(t.get("id"))
        if t.get("result") not in checks.RESULT_LEVEL:
            bad.append(f"{t.get('id')}: unknown result {t.get('result')!r}")
        for k in ("name", "description", "threshold", "exceptions", "values", "checked"):
            if k not in t:
                bad.append(f"{t.get('id')}: missing {k}")
        for e in t.get("exceptions", []):
            if not {"item", "reason", "reason_pl"} <= set(e):
                bad.append(f"{t.get('id')}: exception without item, reason and reason_pl")
                break
    out += [("FAIL", f"accuracy.json: {b}") for b in bad]
    failing = [t["id"] for t in doc["tests"] if t.get("result") == "fail"]
    if failing:
        out.append(("FAIL", f"accuracy.json: tests failing: {', '.join(failing)}"))
    if not out:
        n = sum(len(t["exceptions"]) for t in doc["tests"])
        out.append(("PASS", f"accuracy.json: {len(doc['tests'])} tests, none failing, {n} listed exceptions"))
    return out
