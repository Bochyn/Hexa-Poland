from __future__ import annotations

import json
from pathlib import Path

from ..core.store import load_interim, write_web
from .lenses import COUNTY_LENSES, DEFERRED_REASONS, REQUIRES as LENS_REQUIRES, county_table, lens_meta

REQUIRES = list(LENS_REQUIRES) + ["pl_gospodarstwa"]
PRODUCES = ["counties.json"]

COLUMNS = ["geoid", "name", "state", "powiat", "city", "type", "population", "land_km2", "density", "income", "home_value",
           "poverty", "median_age", "foreign_born", "bachelors", "sewerage", "commute", "homeownership", "unemployment",
           "forest", "crop", "pasture", "developed", "faith", "faith_tradition", "amenities", "disasters", "veterans",
           "farm_size", "cell"]
LENS_OF = {meta["column"]: lid for lid, meta in COUNTY_LENSES.items()}
ESTIMATED = {"commute", "amenities"}
LAND = {
    "forest": ("Forest", "Share of the gmina's land that is forest (CORINE 311-313).",
               "Lasy", "Udział lądu gminy zajęty przez las (CORINE 311–313)."),
    "crop": ("Cropland", "Share of the gmina's land that is arable land, orchards and complex cultivation "
             "(CORINE 211, 222, 242, 243).", "Grunty orne",
             "Udział lądu gminy zajęty przez grunty orne, sady i uprawy złożone (CORINE 211, 222, 242, 243)."),
    "pasture": ("Pasture", "Share of the gmina's land that is pasture (CORINE 231).", "Pastwiska",
                "Udział lądu gminy zajęty przez pastwiska (CORINE 231)."),
    "developed": ("Built-up", "Share of the gmina's land that is built-up land (CORINE 111, 112, 121-124, 133).",
                  "Zabudowa", "Udział lądu gminy zajęty przez zabudowę (CORINE 111, 112, 121–124, 133)."),
}
LAND_NOTE = (" Mean of the hex shares over the gmina's sample points (a hex counts once per sample of the gmina in it); "
             "no data for a gmina that no sample hits.")
LAND_NOTE_PL = (" Średnia udziałów heksów po próbkach punktowych gminy (heks liczy się raz za każdą próbkę gminy w nim); "
                "brak danych dla gminy, której żadna próbka nie trafia.")


def _f(key, label, fmt, unit, higher_is, source, year, level, description, pl, estimated=False):
    label_pl, unit_pl, description_pl = pl
    return {"key": key, "label": label, "label_pl": label_pl, "format": fmt, "unit": unit, "unit_pl": unit_pl,
            "higher_is": higher_is, "source": source, "year": year, "level": level, "estimated": estimated,
            "description": description, "description_pl": description_pl}


def fields(t: dict) -> list[dict]:
    base = {
        "geoid": _f("geoid", "TERYT", "text", None, "neutral", "pl_prg", 2026, "gmina",
                    "7-digit TERYT code of the gmina (PRG, 2026).",
                    ("TERYT", None, "7-cyfrowy kod TERYT gminy (PRG, 2026).")),
        "name": _f("name", "Gmina", "text", None, "neutral", "pl_prg", 2026, "gmina", "Gmina name (PRG).",
                   ("Gmina", None, "Nazwa gminy (PRG).")),
        "state": _f("state", "Voivodeship", "text", None, "neutral", "pl_prg", 2026, "gmina",
                    "Voivodeship abbreviation.", ("Województwo", None, "Skrót nazwy województwa.")),
        "powiat": _f("powiat", "Powiat", "text", None, "neutral", "pl_prg", 2026, "gmina",
                     "4-digit TERYT code of the powiat.", ("Powiat", None, "4-cyfrowy kod TERYT powiatu.")),
        "city": _f("city", "City", "text", None, "neutral", "pl_prg", 2026, "gmina",
                   "Code of the city (the powiat) the gmina belongs to: its 4-digit powiat code; always set.",
                   ("Miasto", None, "Kod miasta (powiatu), do którego należy gmina: jej 4-cyfrowy "
                    "kod powiatu; zawsze podany.")),
        "type": _f("type", "Type", "text", None, "neutral", "pl_prg", 2026, "gmina", "Urban, rural or urban-rural (mixed) gmina.",
                   ("Typ", None, "Gmina miejska, wiejska albo miejsko-wiejska.")),
        "population": _f("population", "Population", "int", "people", "neutral", "pl_gus_ludnosc", 2026, "gmina",
                         "Residents on 30 June 2026 (GUS, Ludność. Stan i struktura, Tabl. 11); the sum over gminas is the national total.",
                         ("Ludność", "osób", "Mieszkańcy 30 czerwca 2026 (GUS, Ludność. Stan i struktura, tabl. 11); suma po "
                          "gminach to wynik kraju.")),
        "land_km2": _f("land_km2", "Area", "km2", "km²", "neutral", "pl_gus_ludnosc", 2026, "gmina",
                       "Area of the gmina, km² (GUS Tabl. 19, 2026 publication); the whole gmina including water.",
                       ("Powierzchnia", "km²", "Powierzchnia gminy w km² (GUS, tabl. 19, publikacja 2026); cała gmina, "
                        "łącznie z wodami.")),
        "cell": _f("cell", "Map hex", "int", None, "neutral", "pl_prg", 2026, "gmina",
                   "A representative Polish land hex: the one nearest the gmina's centre (PRG outline), in its own "
                   "voivodeship where possible, so a gmina smaller than a hex can still be found.",
                   ("Heks na mapie", None, "Reprezentatywny heks lądu w Polsce: najbliższy środkowi gminy (zarys PRG), w jej "
                    "województwie, gdy to możliwe; dzięki temu gmina mniejsza od heksa też się znajdzie."), True),
    }
    out = []
    for col in COLUMNS:
        if col in base:
            out.append(base[col])
        elif col in LAND:
            label, desc, label_pl, desc_pl = LAND[col]
            out.append(_f(col, label, "pct", "share of land", "neutral", "pl_clc", 2018, "hex",
                          desc + LAND_NOTE, (label_pl, "udział powierzchni", desc_pl + LAND_NOTE_PL), True))
        elif col == "density":
            m = lens_meta("density", t)
            out.append(_f(col, "Density", "float", m["unit"], "neutral", m["source"], m["year"], "gmina",
                          "Residents per km² of the gmina's area: population ÷ area (GUS).",
                          ("Gęstość", m["unit_pl"], "Mieszkańcy na km² powierzchni gminy: ludność ÷ powierzchnia (GUS).")))
        elif col == "farm_size":
            out.append(_f(col, "Farm size", "float", "ha", "neutral", "pl_gospodarstwa", 2020, "powiat",
                          "Average agricultural land per agricultural holding, ha: agricultural land of all holdings "
                          "÷ number of holdings, from the Agricultural Census 2020 (GUS BDL P4138, as published). "
                          "Powiat value repeated for every gmina of the powiat.",
                          ("Wielkość gospodarstwa", "ha", "Średnia powierzchnia użytków rolnych przypadająca na jedno "
                           "gospodarstwo rolne, w ha: użytki rolne wszystkich gospodarstw ÷ liczba gospodarstw, Powszechny "
                           "Spis Rolny 2020 (GUS BDL P4138, wartość opublikowana). Wartość powiatu powtórzona dla każdej "
                           "gminy powiatu.")))
        elif col == "faith_tradition":
            out.append(_f(col, "Largest minority", "text", None, "neutral", "pl_nsp_wyznania", 2021, "gmina",
                          "Category of the largest religious minority with at least 1% of residents (Orthodox, "
                          "Lutheran, Greek Catholic, Jehovah's Witnesses, other Christian, other), or none; no data where the census "
                          "has no answers. Roman Catholics are not a category. Grouping rule in the lens description.",
                          ("Największa mniejszość", None,
                           "Kategoria największej mniejszości wyznaniowej z co najmniej 1% mieszkańców "
                           "(prawosławni, luteranie, grekokatolicy, świadkowie Jehowy, inni chrześcijanie, inni) albo brak "
                           "mniejszości; brak danych, gdy spis nie ma odpowiedzi. Katolicy nie są kategorią. Zasada "
                           "grupowania jest w opisie wskaźnika.")))
        elif col == "sewerage" and not t["flags"]["has_sewerage"]:
            out.append(_f(col, "Sewerage", "pct", "share of residents using sewerage", "good", "pl_nsp", 2024, "gmina",
                          DEFERRED_REASONS["sewerage"][0] + " Until then there is no data in any row.",
                          ("Kanalizacja", "udział mieszkańców korzystających z kanalizacji",
                           DEFERRED_REASONS["sewerage"][1] + " Do tego czasu brak danych we wszystkich wierszach.")))
        else:
            m = lens_meta(LENS_OF[col], t)
            out.append(_f(col, m["name"], m["format"], m["unit"], m["higher_is"], m["source"], m["year"], m["level"],
                          m["description"] + " Note: " + m["note"],
                          (m["name_pl"], m["unit_pl"], m["description_pl"] + " Uwaga: " + m["note_pl"]),
                          col in ESTIMATED or (col == "bachelors" and t["flags"]["bachelors_estimated"])))
    return out


def build() -> None:
    t = county_table()
    cols = t["cols"]
    cols["geoid"] = t["geoids"]
    farm = load_interim("pl_gospodarstwa")["powiats"]
    cols["farm_size"] = [round(farm[p], 1) if farm.get(p) is not None else None for p in cols["powiat"]]
    fs = fields(t)
    rows = [[cols[c][k] for c in COLUMNS] for k in range(len(t["geoids"]))]
    write_web("counties.json", {"vintage": "GUS 2021-2026; CORINE 2018", "fields": fs, "columns": COLUMNS, "rows": rows})
    total = sum(r[COLUMNS.index("population")] or 0 for r in rows)
    nulls = {c: sum(r[i] is None for r in rows) for i, c in enumerate(COLUMNS)}
    print(f"    {len(rows)} gminas, population {total:,} (GUS national {t['national_population']:,}); "
          f"nulls: " + ", ".join(f"{c} {n}" for c, n in nulls.items() if n))


def check(web_dir) -> list[tuple[str, str]]:
    web = Path(web_dir)
    path = web / "counties.json"
    if not path.exists():
        return [("NOTE", "counties.json missing (pipeline.check reports it)")]
    doc = json.loads(path.read_text())
    out = []
    cols, rows = doc.get("columns"), doc.get("rows") or []
    if "city" not in (cols or []) and "cbsa" in (cols or []):
        return [("NOTE", "counties.json has a `cbsa` column: pre-contract shape, gmina-table checks skipped")]
    if cols != COLUMNS:
        return [("FAIL", f"columns differ from the contract: {cols}")]
    if [f.get("key") for f in doc.get("fields", [])] != cols:
        out.append(("FAIL", "fields[].key must equal columns, in order"))
    for f in doc.get("fields", []):
        lacking = [k for k in ("source", "year", "level", "estimated", "description") if f.get(k) is None]
        lacking += [k + "_pl" for k in ("label", "description") if not str(f.get(k + "_pl") or "").strip()]
        if f.get("unit") and not str(f.get("unit_pl") or "").strip():
            lacking.append("unit_pl")
        if lacking:
            out.append(("FAIL", f"field {f.get('key')}: missing {lacking}"))
    rec = [dict(zip(cols, r)) for r in rows]
    if len(rec) != 2479 or len({r["geoid"] for r in rec}) != 2479:
        out.append(("FAIL", f"expected 2479 unique gminas, got {len(rec)} rows / {len({r['geoid'] for r in rec})} geoids"))
    if any(r["city"] != r["powiat"] or not r["city"] or not r["geoid"].startswith(r["powiat"]) for r in rec):
        out.append(("FAIL", "city must be the gmina's 4-digit powiat id"))
    world = web / "world.json"
    if world.exists():
        want = [c.get("geoid") for c in json.loads(world.read_text()).get("counties", [])]
        if want and want != [r["geoid"] for r in rec]:
            out.append(("FAIL", "rows must be world.json counties, in the same order"))
    from ..core.paths import INTERIM
    lud = INTERIM / "pl_gus_ludnosc.json"
    if lud.exists():
        national = json.loads(lud.read_text())["data"]["national"]["population"]
        total = sum(r["population"] or 0 for r in rec)
        out.append(("PASS" if total == national else "FAIL", f"population sums to {total:,}; GUS national total {national:,}"))
    warsaw = next((r for r in rec if r["geoid"] == "1465011"), None)
    if warsaw and not (warsaw["density"] and warsaw["density"] > 3000):
        out.append(("FAIL", f"Warszawa density {warsaw['density']} is not above 3000"))
    nulls = ", ".join(f"{c} {sum(r[c] is None for r in rec)}" for c in cols if any(r[c] is None for r in rec))
    out.append(("PASS", f"counties.json: {len(rec)} gminas; null counts: {nulls or 'none'}"))
    return out
