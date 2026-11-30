from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web

SOURCES = ("pl_gus_praca", "pl_nsp_obywatele", "pl_gus_ludnosc", "pl_nsp_dojazdy")
REQUIRES = [*SOURCES, "cities.json", "metros.json"]
PRODUCES = ["citizens.json"]

FIGURES = {"work": 20, "age": 10, "commute": 10}
SPECIALIST_HIGH = 1.5
SPECIALIST_LOW = 0.67
MIN_SHARE = 0.01
MAX_HIGH, MAX_LOW = 4, 2
AGE_BOUNDS = [("child", 0, 3), ("young", 3, 6), ("midlife", 6, 12), ("elder", 12, 16)]

TEXTS = {
    "row.work": {"en": "Working residents by sector of employment", "pl": "Pracujący według sekcji PKD"},
    "row.age": {"en": "Residents by age", "pl": "Mieszkańcy według wieku"},
    "row.commute": {"en": "Working residents by where they work", "pl": "Pracujący według miejsca pracy"},
    "row.education": {"en": "Residents 13+ by education", "pl": "Mieszkańcy 13+ według wykształcenia"},
    "row.origin": {"en": "Residents by origin", "pl": "Mieszkańcy według pochodzenia"},
    "work.agriculture": {"en": "Agriculture, forestry and fishing", "pl": "Rolnictwo, leśnictwo i rybactwo"},
    "work.industry": {"en": "Industry: mining, manufacturing, energy and water",
                      "pl": "Przemysł: górnictwo, przetwórstwo, energetyka i woda"},
    "work.construction": {"en": "Construction", "pl": "Budownictwo"},
    "work.trade_transport": {"en": "Trade, transport and hospitality", "pl": "Handel, transport i gastronomia"},
    "work.knowledge": {"en": "Information, finance, real estate and professional services",
                       "pl": "Informacja, finanse, nieruchomości i usługi profesjonalne"},
    "work.public_admin": {"en": "Public administration and defence", "pl": "Administracja publiczna i obrona narodowa"},
    "work.education_health": {"en": "Education, health and social care", "pl": "Edukacja, zdrowie i pomoc społeczna"},
    "work.other_services": {"en": "Administrative support, culture and other services",
                            "pl": "Wsparcie administracyjne, kultura i pozostałe usługi"},
    "age.child": {"en": "Children (0 to 14)", "pl": "Dzieci (0–14 lat)"},
    "age.young": {"en": "Young adults (15 to 29)", "pl": "Młodzi dorośli (15–29 lat)"},
    "age.midlife": {"en": "Middle-aged (30 to 59)", "pl": "W średnim wieku (30–59 lat)"},
    "age.elder": {"en": "Seniors (60 and over)", "pl": "Seniorzy (60 lat i więcej)"},
    "commute.own_gmina": {"en": "Works in own gmina or has no fixed workplace",
                          "pl": "Pracuje w swojej gminie albo nie ma stałego miejsca pracy"},
    "commute.other_gmina": {"en": "Commutes to another gmina", "pl": "Dojeżdża do innej gminy"},
    "commute.metro_core": {"en": "Commutes to the core city of the metropolis",
                           "pl": "Dojeżdża do miasta centralnego metropolii"},
    "education.primary": {"en": "Primary or less", "pl": "Podstawowe lub niższe"},
    "education.basic_vocational": {"en": "Basic vocational", "pl": "Zasadnicze zawodowe"},
    "education.secondary": {"en": "Secondary and post-secondary", "pl": "Średnie i policealne"},
    "education.higher": {"en": "Higher education", "pl": "Wyższe"},
    "origin.since_birth": {"en": "Living here since birth", "pl": "Mieszka tutaj od urodzenia"},
    "origin.other_gmina": {"en": "Moved in from another gmina", "pl": "Przeprowadził się z innej gminy"},
    "origin.abroad": {"en": "Born abroad", "pl": "Urodzeni za granicą"},
    "rule.text": {
        "en": "Figures are rounded with the largest-remainder method so each row adds up exactly. A specialist is a "
              "category whose share is at least 1.5 times or at most 0.67 times the national share (categories under 1% "
              "both here and nationally are skipped); up to 4 over- and 2 under-represented are listed. Data are for "
              "the whole powiat (a city with powiat rights is one). Rows have different dates: work is GUS Tabl. 26 "
              "at 31.12.2025, age is GUS at 30.06.2026, commuting, education and origin are the 2021 census. Work "
              "groups the 19 PKD sections of working residents (by residence): agriculture = A; industry = B, C, D, E; "
              "construction = F; trade, transport and hospitality = G, H, I; information, finance, real estate and "
              "professional services = J, K, L, M; public administration = O; education, health and social care = P, "
              "Q; administrative support, culture and other services = N, R, S. Where GUS withholds a section the "
              "group is a lower bound and is marked as such. Commuting: working residents are the sum of the "
              "gminas' working residents (Tabl. 29, 2025); those leaving their gmina come from the 2021 census commuting "
              "matrix, and the rest are counted as working in their own gmina (this includes people with no fixed "
              "workplace). The two dates differ, so the split is approximate. Flows to the metropolis core cover only "
              "flows of 3 or more people, so that group is a lower bound. A city outside a metropolis, or the core "
              "itself, has no core group. Age median is interpolated from 5-year groups. Origin: "
              "'since birth' is BDL P4463 (published per gmina) and 'born abroad' is BDL P4299, both summed from the "
              "gminas of the powiat; 'moved in from another gmina' is the NSP 2021 residents of the powiat minus these "
              "two, so it also holds people with an unknown period of residence and those born in Poland who moved from "
              "another gmina. It has no data where any gmina of the powiat has a withheld value. Origin is not a count of "
              "foreigners: people born abroad include returning Poles.",
        "pl": "Wartości zaokrąglono metodą największej reszty, tak aby każdy wiersz sumował się dokładnie. Specjalizacja to "
              "kategoria, której udział jest co najmniej 1,5 razy większy albo co najwyżej 0,67 razy mniejszy od udziału "
              "krajowego (kategorie poniżej 1% zarówno tutaj, jak i w kraju są pomijane); wymieniono do 4 nadreprezentowanych "
              "i do 2 niedoreprezentowanych. Dane dotyczą całego powiatu (miasto na prawach powiatu to jeden powiat). Wiersze "
              "mają różne daty: pracujący to GUS Tabl. 26 na 31.12.2025, wiek to GUS na 30.06.2026, dojazdy, wykształcenie "
              "i pochodzenie to Narodowy Spis Powszechny 2021. Pracujący są podzieleni na 19 sekcji PKD (według miejsca "
              "zamieszkania): rolnictwo = A; przemysł = B, C, D, E; budownictwo = F; handel, transport i gastronomia = G, H, I; "
              "informacja, finanse, nieruchomości i usługi profesjonalne = J, K, L, M; administracja publiczna = O; edukacja, "
              "zdrowie i pomoc społeczna = P, Q; wsparcie administracyjne, kultura i pozostałe usługi = N, R, S. Gdy GUS "
              "ukrywa sekcję, grupa jest dolną granicą i jest tak oznaczona. Dojazdy: pracujący to suma "
              "pracujących mieszkańców gmin (Tabl. 29, 2025); wyjeżdżający z gminy pochodzą z macierzy dojazdów spisu 2021, "
              "a reszta jest liczona jako pracująca we własnej gminie (w tym osoby bez stałego miejsca pracy). Obie daty się "
              "różnią, więc podział jest przybliżony. Przepływy do miasta centralnego metropolii obejmują tylko przepływy co "
              "najmniej 3 osób, więc ta grupa jest dolną granicą. Miasto spoza metropolii albo samo miasto centralne nie ma "
              "grupy dojazdów do centrum. Mediana wieku jest interpolowana z 5-letnich grup. Pochodzenie: "
              "„od urodzenia” to BDL P4463 (publikowane na poziomie gmin), a „urodzeni za granicą” to BDL P4299; oba "
              "zsumowano z gmin powiatu. „Przeprowadził się z innej gminy” to mieszkańcy powiatu według NSP 2021 minus te "
              "dwie grupy, więc obejmuje też osoby z nieustalonym okresem zamieszkania. Nie ma danych, gdy GUS ukrywa "
              "wartość w którejkolwiek gminie powiatu. Urodzeni za granicą to nie to samo co cudzoziemcy: są wśród nich "
              "także powracający Polacy."},
}

GROUPS = {
    "work": [
        ("agriculture", "c-farmer", "PKD A"),
        ("industry", "c-maker", "PKD B + C + D + E"),
        ("construction", "c-builder", "PKD F"),
        ("trade_transport", "c-service", "PKD G + H + I"),
        ("knowledge", "c-scholar", "PKD J + K + L + M"),
        ("public_admin", "c-executive", "PKD O"),
        ("education_health", "c-healer", "PKD P + Q"),
        ("other_services", "c-clerk", "PKD N + R + S"),
    ],
    "age": [
        ("child", "c-child", "GUS Ludność 30.06.2026 age groups 0-4, 5-9, 10-14"),
        ("young", "c-young", "age groups 15-19, 20-24, 25-29"),
        ("midlife", "c-midlife", "age groups 30-34 to 55-59"),
        ("elder", "c-elder", "age groups 60-64 to 75+"),
    ],
    "commute": [
        ("own_gmina", "c-home", "working residents (Tabl. 29) minus leavers (NSP 2021 matrix, Wyjeżdżający)"),
        ("other_gmina", "c-commuter", "NSP 2021 matrix: leavers minus flows to the core"),
        ("metro_core", "c-transit", "NSP 2021 matrix: flows to the core powiat of the metropolis"),
    ],
    "education": [
        ("primary", "c-edu0", "BDL P4314 variables 1671154 + 1671155"),
        ("basic_vocational", "c-edu1", "BDL P4314 variable 1671153"),
        ("secondary", "c-edu2", "BDL P4314 variable 1671150"),
        ("higher", "c-edu3", "BDL P4314 variable 1671149"),
    ],
    "origin": [
        ("since_birth", "c-local", "BDL P4463 variable 1734737 (gmina level, summed to the powiat)"),
        ("other_gmina", "c-newcomer", "NSP 2021 residents minus since_birth minus abroad"),
        ("abroad", "c-immigrant", "BDL P4299 variable 1654830 (gmina level, summed to the powiat)"),
    ],
}
GROUPS = {n: [{"key": k, "icon": ic, "lines": ln} for k, ic, ln in gs] for n, gs in GROUPS.items()}
KEYS = {n: [g["key"] for g in gs] for n, gs in GROUPS.items()}
WORK_SECTIONS = {"agriculture": "A", "industry": "BCDE", "construction": "F", "trade_transport": "GHI",
                 "knowledge": "JKLM", "public_admin": "O", "education_health": "PQ", "other_services": "NRS"}


def text(key: str, lang: str) -> str:
    return TEXTS[key]["en"] if lang == "en" else (TEXTS[key]["pl"] or "")


def largest_remainder(values: dict[str, float], n: int) -> dict[str, int]:
    keys = list(values)
    vals = [max(0.0, float(values[k] or 0)) for k in keys]
    total = sum(vals)
    if total <= 0 or n <= 0:
        return {k: 0 for k in keys}
    quotas = [v * n / total for v in vals]
    base = [math.floor(q) for q in quotas]
    order = sorted(range(len(keys)), key=lambda i: (-(quotas[i] - base[i]), -vals[i], i))
    for i in order[: n - sum(base)]:
        base[i] += 1
    return dict(zip(keys, base))


def _row(name: str, counts: dict[str, int]) -> dict | None:
    total = sum(counts.values())
    if total <= 0:
        return None
    out = {"total": total, "counts": dict(counts), "shares": {k: round(v / total, 3) for k, v in counts.items()}}
    if name in FIGURES:
        out["figures"] = largest_remainder(counts, FIGURES[name])
    return out


def _median(age5: list[int]) -> float | None:
    half, run = sum(age5) / 2, 0
    for i, n in enumerate(age5[:-1]):
        if n and run + n >= half:
            return round(i * 5 + 5 * (half - run) / n, 1)
        run += n
    return None


def age_row(age5_by_gmina: list[list[int] | None]) -> dict | None:
    if not age5_by_gmina or any(a is None or len(a) != 16 for a in age5_by_gmina):
        return None
    s = [sum(a[i] for a in age5_by_gmina) for i in range(16)]
    r = _row("age", {k: sum(s[a:b]) for k, a, b in AGE_BOUNDS})
    if r:
        r["median"] = _median(s)
        r["median_estimated"] = True
    return r


def work_row(rec: dict | None) -> dict | None:
    secs = (rec or {}).get("sections")
    if not secs:
        return None
    counts, lower = {}, []
    for key, letters in WORK_SECTIONS.items():
        vals = [secs.get(c) for c in letters]
        if all(v is None for v in vals):
            return None
        counts[key] = sum(v for v in vals if v is not None)
        if any(v is None for v in vals):
            lower.append(key)
    r = _row("work", counts)
    if r:
        r["lower_bound"] = lower
    return r


def education_row(rec: dict | None) -> dict | None:
    rec = rec or {}
    f = ["edu_lower_primary", "edu_lower_none", "edu_vocational", "edu_secondary", "edu_higher"]
    if any(rec.get(k) is None for k in f):
        return None
    r = _row("education", {"primary": rec["edu_lower_primary"] + rec["edu_lower_none"],
                           "basic_vocational": rec["edu_vocational"], "secondary": rec["edu_secondary"],
                           "higher": rec["edu_higher"]})
    if r:
        r["higher_share"] = r["shares"]["higher"]
    return r


def origin_row(rec: dict | None) -> dict | None:
    rec = rec or {}
    t, b, a = rec.get("origin_total"), rec.get("origin_since_birth"), rec.get("origin_abroad")
    if t is None or b is None or a is None or b + a > t:
        return None
    r = _row("origin", {"since_birth": b, "other_gmina": t - b - a, "abroad": a})
    if r:
        r["since_birth"], r["abroad"] = r["shares"]["since_birth"], r["shares"]["abroad"]
    return r


def commute_row(work_total: int | None, out: int | None, to_core: int, core_applicable: bool) -> dict | None:
    if work_total is None or out is None or out > work_total or to_core > out:
        return None
    r = _row("commute", {"own_gmina": work_total - out, "other_gmina": out - to_core, "metro_core": to_core})
    if r:
        r["metro_core_applicable"] = core_applicable
        r["metro_core_lower_bound"] = core_applicable
    return r


def pair_sums(flows: list) -> dict[tuple[str, str], int]:
    pairs: dict[tuple[str, str], int] = defaultdict(int)
    for a, b, n in flows:
        if a[:4] != b[:4]:
            pairs[(a[:4], b[:4])] += n
    return pairs


def flows_to_core(flows: list, powiat: str, core: str) -> int:
    return 0 if powiat == core else pair_sums(flows).get((powiat, core), 0)


def specialists(rows: dict, nat: dict) -> list[dict]:
    hi, lo = [], []
    for name in GROUPS:
        a, b = rows.get(name), nat.get(name)
        if not a or not b:
            continue
        for k, n in a["counts"].items():
            if k == "metro_core" and not a.get("metro_core_applicable", True):
                continue
            s, ns = n / a["total"], b["counts"][k] / b["total"]
            if not ns or (s < MIN_SHARE and ns < MIN_SHARE):
                continue
            item = {"row": name, "key": k, "share": round(s, 3), "national": round(ns, 3), "ratio": round(s / ns, 2)}
            if item["ratio"] >= SPECIALIST_HIGH:
                hi.append(item)
            elif item["ratio"] <= SPECIALIST_LOW:
                lo.append(item)
    hi.sort(key=lambda x: -x["ratio"])
    lo.sort(key=lambda x: x["ratio"])
    return hi[:MAX_HIGH] + lo[:MAX_LOW]


def assemble(nat: dict | None, **rows: dict | None) -> dict | None:
    parts = {name: rows.get(name) for name in GROUPS}
    if all(v is None for v in parts.values()):
        return None
    parts["specialists"] = specialists(parts, nat) if nat else []
    return parts


def national_rows(city_rows: list[dict | None], all_age5: list) -> dict | None:
    sums = {n: defaultdict(int) for n in GROUPS}
    for r in city_rows:
        for n in GROUPS:
            if r and r[n]:
                for k, v in r[n]["counts"].items():
                    sums[n][k] += v
    rows = {n: (_row(n, {k: sums[n][k] for k in KEYS[n]}) if sums[n] else None) for n in GROUPS}
    if rows["age"]:
        rows["age"]["median"] = age_row(all_age5)["median"] if all_age5 else None
        rows["age"]["median_estimated"] = True
    if rows["commute"]:
        rows["commute"]["metro_core_applicable"] = True
        rows["commute"]["metro_core_lower_bound"] = True
    if rows["education"]:
        rows["education"]["higher_share"] = rows["education"]["shares"]["higher"]
    if rows["origin"]:
        rows["origin"]["since_birth"], rows["origin"]["abroad"] = (rows["origin"]["shares"][k] for k in ("since_birth", "abroad"))
    return assemble(None, **rows)


def groups_doc() -> dict:
    return {n: [{**g, "label": text(f"{n}.{g['key']}", "en"), "label_pl": text(f"{n}.{g['key']}", "pl")} for g in gs]
            for n, gs in GROUPS.items()}


def build() -> None:
    lud = load_interim("pl_gus_ludnosc")
    nsp = load_interim("pl_nsp_obywatele")
    praca = load_interim("pl_gus_praca")
    doj = load_interim("pl_nsp_dojazdy")
    cities = [c for c in json.loads((WEB_DATA / "cities.json").read_text()) if c["tier"] == "city"]
    metros = json.loads((WEB_DATA / "metros.json").read_text())["metros"]
    core_of = {mid: m["core"] for m in metros for mid in m["members"]}

    age5: dict[str, list] = defaultdict(list)
    for g, rec in lud["gminas"].items():
        age5[g[:4]].append(rec.get("age5"))
    out_by_powiat: dict[str, int] = defaultdict(int)
    for g, rec in doj["gminas"].items():
        out_by_powiat[g[:4]] += rec["out"]
    pairs = pair_sums(doj["flows"])
    working: dict[str, list] = defaultdict(list)
    for g, rec in praca["gminas"].items():
        working[g[:4]].append(rec.get("working"))

    rows: dict[str, dict | None] = {}
    for c in cities:
        pid = c["id"]
        rec = nsp["powiats"].get(pid)
        core = core_of.get(pid)
        applicable = core is not None and core != pid
        work = work_row(praca["powiats"].get(pid))
        w = working.get(pid)
        w_total = sum(w) if w and None not in w else None
        rows[pid] = {
            "work": work, "age": age_row(age5.get(pid, [])), "education": education_row(rec), "origin": origin_row(rec),
            "commute": commute_row(w_total, out_by_powiat.get(pid),
                                   pairs.get((pid, core), 0) if applicable else 0, applicable),
        }
    nat = national_rows(list(rows.values()), [a for pid in rows for a in age5.get(pid, [])])
    deferred = [{"row": n, "reason": "bdl_variables_not_fetched"} for n in ("education", "origin")
                if all(r[n] is None for r in rows.values())]
    doc = {
        "version": 1,
        "vintage": "GUS NSP 2021; GUS 30.06.2026",
        "year": 2026,
        "sources": list(SOURCES),
        "figures": dict(FIGURES),
        "rows": {n: text(f"row.{n}", "en") for n in GROUPS},
        "rows_pl": {n: text(f"row.{n}", "pl") for n in GROUPS},
        "groups": groups_doc(),
        "rule": {
            "specialist_high": SPECIALIST_HIGH, "specialist_low": SPECIALIST_LOW, "min_share": MIN_SHARE,
            "max_high": MAX_HIGH, "max_low": MAX_LOW,
            "text": text("rule.text", "en"), "text_pl": text("rule.text", "pl"),
        },
        "deferred": deferred,
        "national": nat,
        "cities": {pid: assemble(nat, **r) for pid, r in rows.items()},
    }
    write_web("citizens.json", doc)


def _check_row(cid: str, r: dict, bad) -> None:
    for name in GROUPS:
        if name not in r:
            bad(f"{cid}: missing row {name!r}")
            continue
        v = r[name]
        if v is None:
            continue
        keys = KEYS[name]
        if list(v.get("counts", {})) != keys or list(v.get("shares", {})) != keys:
            bad(f"{cid}: {name} categories differ from groups")
            continue
        if any(x is None or x < 0 for x in v["counts"].values()):
            bad(f"{cid}: {name} has negative or null counts")
        if sum(v["counts"].values()) != v["total"]:
            bad(f"{cid}: {name} counts sum {sum(v['counts'].values())} != total {v['total']}")
        if name in FIGURES:
            f = v.get("figures") or {}
            if list(f) != keys or sum(f.values()) != FIGURES[name]:
                bad(f"{cid}: {name} figures must cover every category and sum to {FIGURES[name]}")


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    p = web_dir / "citizens.json"
    if not p.exists():
        return [("NOTE", "citizens.json: missing (optional, skipped)")]
    out: list[tuple[str, str]] = []
    bad = lambda m: out.append(("FAIL", f"citizens.json: {m}"))
    try:
        doc = json.loads(p.read_text())
    except ValueError as exc:
        return [("FAIL", f"citizens.json: invalid JSON ({exc})")]
    if not isinstance(doc, dict):
        return [("FAIL", "citizens.json: top level is not an object")]
    for k in ("version", "vintage", "year", "sources", "figures", "rows", "rows_pl", "groups", "national", "cities"):
        if k not in doc:
            bad(f"missing key {k!r}")
    if out:
        return out
    sp = web_dir / "sources.json"
    if sp.exists() and isinstance(doc["sources"], list):
        try:
            known = {x.get("id") for x in json.loads(sp.read_text()) if isinstance(x, dict)}
        except (ValueError, AttributeError):
            known = None
        if known is not None and set(doc["sources"]) - known:
            out.append(("WARN", f"citizens.json: sources missing from sources.json: {sorted(set(doc['sources']) - known)}"))
    if doc["version"] != 1:
        bad(f"version {doc['version']!r} != 1")
    if doc["figures"] != FIGURES:
        bad(f"figures {doc['figures']} != {FIGURES}")
    if list(doc["rows"]) != list(GROUPS) or list(doc["rows_pl"]) != list(GROUPS):
        bad("rows and rows_pl must list the five rows in order")
    for name, keys in KEYS.items():
        got = [g.get("key") for g in doc["groups"].get(name, [])]
        if got != keys:
            bad(f"groups.{name} keys {got} differ from the contract")
        for g in doc["groups"].get(name, []):
            if not g.get("label") or not g.get("lines") or "label_pl" not in g:
                bad(f"groups.{name}.{g.get('key')}: label, label_pl and lines are required")
    if isinstance(doc["national"], dict):
        _check_row("national", doc["national"], bad)
    else:
        out.append(("NOTE", "citizens.json: national row is null (no city has any row)"))
    cities = doc["cities"] if isinstance(doc["cities"], dict) else {}
    cp = web_dir / "cities.json"
    if cp.exists():
        try:
            ids = {c.get("id") for c in json.loads(cp.read_text()) if isinstance(c, dict) and c.get("tier") == "city"}
        except (ValueError, TypeError, AttributeError):
            ids = None
        if ids is not None:
            if ids - set(cities):
                bad(f"{len(ids - set(cities))} cities.json city ids missing, e.g. {sorted(ids - set(cities))[:3]}")
            if set(cities) - ids:
                bad(f"{len(set(cities) - ids)} ids that are not cities.json cities")
    n_null = 0
    row_null = {name: 0 for name in GROUPS}
    for cid, r in cities.items():
        if r is None:
            n_null += 1
            continue
        _check_row(cid, r, bad)
        for name in GROUPS:
            if r.get(name) is None:
                row_null[name] += 1
    if any(lv == "FAIL" for lv, _ in out[:50]):
        return out[:50]
    out.append(("PASS", f"citizens.json: {len(cities)} cities, {n_null} with no row at all"))
    out.append(("NOTE", "citizens.json: cities with a null row: " + ", ".join(f"{k} {v}" for k, v in row_null.items())))
    empty = sum(1 for v in doc["rows_pl"].values() if not v)
    if empty:
        out.append(("NOTE", f"citizens.json: Polish texts not yet written ({empty} of 5 rows_pl empty)"))
    return out
