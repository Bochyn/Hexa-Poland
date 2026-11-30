from __future__ import annotations

import json
from pathlib import Path

from ..core.store import load_interim, load_interim_payload, write_web
from ..sources.imgw import PHENOMENA, YEARS as IMGW_YEARS

REQUIRES = ["_world", "pl_psp", "imgw_warnings"]
PRODUCES = ["disasters.json"]
PSP_YEARS = ("2024", "2025")

PSP_TYPES = [
    ("wind", "Silne wiatry", "Strong winds", True),
    ("rain", "Opady deszczu", "Rainfall", True),
    ("snow", "Opady śniegu", "Snowfall", True),
    ("water", "Przybory wód", "Rising water", True),
    ("chemical", "Chemiczne", "Chemical threats", False),
    ("ecological", "Ekologiczne", "Ecological threats", False),
    ("radiological", "Radiologiczne", "Radiological threats", False),
    ("building", "Budowlane", "Building hazards", False),
    ("utilities", "Infrastruktury komunalnej", "Municipal infrastructure", False),
    ("road", "W transporcie drogowym", "Road transport", False),
    ("rail", "W transporcie kolejowym", "Rail transport", False),
    ("air", "W transporcie lotniczym", "Air transport", False),
    ("water_areas", "Na obszarach wodnych", "On water areas", False),
    ("medical", "Medyczne", "Medical", False),
]
TYPE_IDS = [t[0] for t in PSP_TYPES]
IMGW_TYPES = [("alarm_rise", "River rise above alarm levels")]

TEXTS = {
    "psp.unit_label": {"en": "fire-service interventions", "pl": "interwencje PSP"},
    "psp.rule": {"en": "Interventions of the State Fire Service (KG PSP, SWD PSP statistics, table 27) per gmina and year, "
                       "2024 and 2025, by category as published. The weather total sums the four weather categories (strong winds, "
                       "rainfall, snowfall, rising water). These are callouts, not damage. A gmina missing from a year's file "
                       "has no data for that year, never 0. National figures sum the gminas that report the year.",
                 "pl": "Interwencje Państwowej Straży Pożarnej (KG PSP, statystyka SWD PSP, Tabl. 27) w gminach w latach "
                       "2024 i 2025, według kategorii, tak jak są opublikowane. Suma pogodowa dodaje cztery kategorie pogodowe "
                       "(silne wiatry, opady deszczu, opady śniegu, przybory wód). To liczba interwencji, nie szkody. Gmina, której "
                       "nie ma w pliku danego roku, nie ma danych za ten rok, nigdy 0. Sumy krajowe dodają gminy, które podały "
                       "dany rok."},
    "imgw.unit_label": {"en": "degree-3 warnings issued", "pl": "ostrzeżenia hydrologiczne 3. stopnia"},
    "imgw.rule": {"en": "Degree-3 (highest of three) hydrological warnings issued by IMGW, counted per new warning bulletin "
                        "in the year of issue. Change and cancellation bulletins are not counted, so a warning first issued "
                        "at degree 2 and raised to 3 later is missed. A warning counts once for each voivodeship its area "
                        "names. 0 means the monthly archive for that year is complete and holds no such warning for that "
                        "voivodeship.",
                  "pl": "Ostrzeżenia hydrologiczne 3. stopnia (najwyższego z trzech) wydane przez IMGW, liczone za każdy nowy "
                        "komunikat w roku wydania. Komunikaty o zmianie i odwołaniu nie są liczone, więc ostrzeżenie wydane "
                        "najpierw w stopniu 2 i podniesione później do 3 nie jest ujęte. Ostrzeżenie liczy się raz dla każdego "
                        "województwa, które wymienia jego obszar. Wartość 0 oznacza, że miesięczne archiwum za ten rok jest "
                        "kompletne i nie ma w nim takiego ostrzeżenia dla tego województwa."},
    "imgw.type.alarm_rise": {"en": "River rise above alarm levels",
                             "pl": "Wzrost rzek powyżej stanów alarmowych"},
    "psp.type.wind": {"en": "Strong winds", "pl": "Silne wiatry"},
    "psp.type.rain": {"en": "Rainfall", "pl": "Opady deszczu"},
    "psp.type.snow": {"en": "Snowfall", "pl": "Opady śniegu"},
    "psp.type.water": {"en": "Rising water", "pl": "Przybory wód"},
    "psp.type.chemical": {"en": "Chemical threats", "pl": "Zagrożenia chemiczne"},
    "psp.type.ecological": {"en": "Ecological threats", "pl": "Zagrożenia ekologiczne"},
    "psp.type.radiological": {"en": "Radiological threats", "pl": "Zagrożenia radiologiczne"},
    "psp.type.building": {"en": "Building hazards", "pl": "Zagrożenia budowlane"},
    "psp.type.utilities": {"en": "Municipal infrastructure", "pl": "Infrastruktura komunalna"},
    "psp.type.road": {"en": "Road transport", "pl": "Transport drogowy"},
    "psp.type.rail": {"en": "Rail transport", "pl": "Transport kolejowy"},
    "psp.type.air": {"en": "Air transport", "pl": "Transport lotniczy"},
    "psp.type.water_areas": {"en": "On water areas", "pl": "Na obszarach wodnych"},
    "psp.type.medical": {"en": "Medical", "pl": "Zagrożenia medyczne"},
}


def _t(key: str) -> tuple[str, str]:
    entry = TEXTS[key]
    return entry["en"], entry["pl"]


def psp_rows(gminas: dict, counties: list[str]) -> list[list]:
    unknown = set(gminas) - set(counties)
    if unknown:
        raise ValueError(f"PSP gminas not in world.json: {sorted(unknown)[:5]}")
    label = {tid: cat for tid, cat, _, _ in PSP_TYPES}
    weather_ids = [tid for tid, _, _, w in PSP_TYPES if w]
    rows = []
    for g in counties:
        for y in PSP_YEARS:
            cell = gminas.get(g, {}).get(y)
            if cell is None:
                rows.append([g, int(y), *([None] * (len(TYPE_IDS) + 2))])
                continue
            vals = [cell.get(label[tid]) for tid in TYPE_IDS]
            weather = [cell.get(label[tid]) for tid in weather_ids]
            rows.append([g, int(y), cell.get("OGÓŁEM"), *vals, None if None in weather else sum(weather)])
    return rows


def national(rows: list[list]) -> dict:
    out = {}
    for y in PSP_YEARS:
        reporting = [r for r in rows if r[1] == int(y) and r[2] is not None]
        out[y] = {
            "gminas": len(reporting),
            "total": sum(r[2] for r in reporting),
            "by_type": {tid: sum(r[3 + i] for r in reporting if r[3 + i] is not None) for i, tid in enumerate(TYPE_IDS)},
        }
    return out


def build() -> None:
    world = load_interim("_world")
    counties = world["counties"]
    psp_payload = load_interim_payload("pl_psp")
    psp = psp_payload["data"]
    imgw_payload = load_interim_payload("imgw_warnings")
    imgw = imgw_payload["data"]

    known = {cat for _, cat, _, _ in PSP_TYPES} | {"OGÓŁEM"}
    unmapped = [c for c in psp["categories"] if c not in known]
    if unmapped:
        raise ValueError(f"PSP categories without a type: {unmapped}")

    rows = psp_rows(psp["gminas"], counties)
    cols = ["geoid", "year", "total", *TYPE_IDS, "weather"]
    pl_label = {pid: label for label, pid in PHENOMENA.items()}
    imgw_states = {}
    for fips in sorted(imgw["counts"][str(IMGW_YEARS[0])]):
        imgw_states[fips] = {}
        for y in imgw["counts"]:
            by = imgw["counts"][y][fips]
            imgw_states[fips][y] = {"total": sum(by.values()), "by_type": dict(by)}

    unit_en, unit_pl = _t("psp.unit_label")
    rule_en, rule_pl = _t("psp.rule")
    iu_en, iu_pl = _t("imgw.unit_label")
    ir_en, ir_pl = _t("imgw.rule")
    write_web("disasters.json", {
        "version": 1,
        "sources": ["pl_psp", "imgw_warnings"],
        "vintage": {"psp": psp_payload["vintage"], "imgw": imgw_payload["vintage"]},
        "psp": {
            "years": [int(y) for y in PSP_YEARS], "unit": "interventions",
            "unit_label": unit_en, "unit_label_pl": unit_pl,
            "rule": rule_en, "rule_pl": rule_pl,
            "types": [{"id": tid, "name": _t(f"psp.type.{tid}")[0], "name_pl": _t(f"psp.type.{tid}")[1],
                       "psp_label": cat, "weather": w} for tid, cat, _, w in PSP_TYPES],
            "counties": {"columns": cols, "rows": rows},
            "national": national(rows),
        },
        "imgw": {
            "years": list(IMGW_YEARS), "level": 3, "unit": "warnings",
            "unit_label": iu_en, "unit_label_pl": iu_pl,
            "rule": ir_en, "rule_pl": ir_pl,
            "types": [{"id": pid, "name": _t(f"imgw.type.{pid}")[0], "name_pl": _t(f"imgw.type.{pid}")[1],
                       "imgw_label": pl_label[pid]} for pid, _ in IMGW_TYPES],
            "states": imgw_states,
        },
    })
    hit = sum(1 for r in rows if r[2] and r[1] == 2024)
    print(f"    {len(rows)} rows; {hit} gminas report 2024; IMGW degree-3 warnings 2024: "
          f"{sum(v['2024']['total'] for v in imgw_states.values())}")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "disasters.json"
    if not path.exists():
        return [("NOTE", "disasters.json not built (run: uv run --frozen python -m pipeline build disasters --deps)")]
    out = []
    fail = lambda m: out.append(("FAIL", f"disasters.json: {m}"))
    doc = json.loads(path.read_text())
    for k in ("version", "vintage", "sources", "psp", "imgw"):
        if k not in doc:
            fail(f"missing key {k!r}")
    if out:
        return out
    psp, imgw = doc["psp"], doc["imgw"]
    ids = [t["id"] for t in psp["types"]]
    if psp["counties"]["columns"] != ["geoid", "year", "total", *ids, "weather"]:
        fail("psp.counties.columns do not match the types")
        return out
    rows = psp["counties"]["rows"]
    try:
        geoids = [c.get("geoid") if isinstance(c, dict) else c for c in json.loads((Path(web_dir) / "world.json").read_text())["counties"]]
    except (OSError, ValueError, KeyError):
        geoids = None
    if geoids is not None and [r[0] for r in rows[::2]] != geoids:
        fail("psp rows are not one per world.json county and year, in counties order")
    bad = []
    weather_ids = [t["id"] for t in psp["types"] if t["weather"]]
    for r in rows:
        vals = dict(zip(psp["counties"]["columns"], r))
        if len(r) != len(vals) or any(vals[t] is None for t in weather_ids) != (vals["weather"] is None):
            bad.append(r[:2])
        elif vals["weather"] is not None and vals["weather"] != sum(vals[t] for t in weather_ids):
            bad.append(r[:2])
    if bad:
        fail(f"{len(bad)} psp rows whose weather is not the sum of its weather types (e.g. {bad[:3]})")
    else:
        out.append(("PASS", f"psp: {len(rows)} rows (gmina x year), {sum(1 for r in rows if r[2] is not None)} reporting"))
    if not imgw.get("states") or len(imgw["states"]) != 16:
        fail("imgw.states must hold the 16 voivodeships")
    else:
        out.append(("PASS", f"imgw: 16 voivodeships x {len(imgw['years'])} years, "
                            f"{sum(v['total'] for s in imgw['states'].values() for v in s.values())} degree-3 warnings"))
    return out
