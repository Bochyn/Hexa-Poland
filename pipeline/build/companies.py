from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web

REQUIRES = ["pl_mf_cit", "pl_mf_wl", "pl_krs_pkd", "pl_gus_podmioty", "cities.json"]
PRODUCES = ["companies.json"]

NAME = "companies.json"
YEAR = 2025
SOURCES = ["pl_mf_cit", "pl_mf_wl", "pl_krs_pkd"]
SIZE_SOURCE = "pl_gus_podmioty"
SECTIONS = tuple("ABCDEFGHIJKLMNOPQRS")

SIZE_BANDS: list[dict] = [
    {"id": "0_9", "label": "0–9", "label_pl": "0–9"},
    {"id": "10_49", "label": "10–49", "label_pl": "10–49"},
    {"id": "50_249", "label": "50–249", "label_pl": "50–249"},
    {"id": "250_999", "label": "250–999", "label_pl": "250–999"},
    {"id": "1000_plus", "label": "1,000+", "label_pl": "1000+"},
]

SIZE_RULE = (
    "Counts of entities entered in the REGON register by declared employment size class at their registered seat "
    "(GUS BDL P2315, 2025). REGON includes sole proprietorships and inactive entries and does not equal active "
    "workplaces or actual head count."
)
SIZE_RULE_PL = (
    "Liczba podmiotów wpisanych do rejestru REGON według deklarowanej klasy wielkości w siedzibie rejestrowej "
    "(GUS BDL P2315, 2025). REGON obejmuje jednoosobowe działalności i podmioty nieaktywne i nie oznacza liczby "
    "czynnych zakładów ani faktycznego zatrudnienia."
)

_SECTION_RANGES: tuple[tuple[str, int, int], ...] = (
    ("A", 1, 3),
    ("B", 5, 9),
    ("C", 10, 33),
    ("D", 35, 35),
    ("E", 36, 39),
    ("F", 41, 43),
    ("G", 45, 47),
    ("H", 49, 53),
    ("I", 55, 56),
    ("J", 58, 63),
    ("K", 64, 66),
    ("L", 68, 68),
    ("M", 69, 75),
    ("N", 77, 82),
    ("O", 84, 84),
    ("P", 85, 85),
    ("Q", 86, 88),
    ("R", 90, 93),
    ("S", 94, 96),
)

DIVISION_TO_SECTION: dict[str, str] = {
    f"{n:02d}": sec
    for sec, lo, hi in _SECTION_RANGES
    for n in range(lo, hi + 1)
}

NOTE = (
    "Head counts are not published by any public register; listed are CIT taxpayers above EUR 50m revenue "
    "with a registered seat in this powiat (not necessarily where employees work), by nationwide company revenue."
)
NOTE_PL = (
    "Żaden rejestr publiczny nie publikuje liczby pracowników firm w powiecie; wymieniono podatników CIT o przychodach "
    "powyżej 50 mln euro z siedzibą w tym powiecie (niekoniecznie miejscem pracy), według łącznego przychodu firmy."
)

RULES: list[dict] = [
    {
        "id": "scope",
        "source_id": "pl_mf_cit",
        "text": "No public register publishes how many people a named company employs in a given powiat. Instead, each "
        "industry lists the largest individual CIT taxpayers above the Ministry of Finance EUR 50 million revenue "
        "threshold (tax year 2025, state of 1 August 2026), ordered by revenue (the first three of each section shown, the rest on request). "
        "Companies below the threshold are absent.",
        "text_pl": "Żaden rejestr publiczny nie publikuje liczby osób zatrudnionych przez konkretną firmę w powiecie. "
        "Zamiast tego przy każdej branży pokazano największych indywidualnych podatników CIT powyżej progu 50 mln euro "
        "przychodu z wykazu Ministerstwa Finansów (rok podatkowy 2025, stan na 1 sierpnia 2026), uszeregowanych według "
        "przychodu (pierwsze trzy w sekcji widać od razu, resztę po kliknięciu). Firm poniżej tego progu nie ma na liście.",
    },
    {
        "id": "seat",
        "source_id": "pl_mf_wl",
        "text": "Each taxpayer is assigned to the powiat of its registered seat in the Ministry of Finance VAT white "
        "list (state of 27 November 2026). A company's registered seat need not be where its factories, shops or "
        "employees actually work.",
        "text_pl": "Każdy podatnik jest przypisany do powiatu swojej siedziby rejestrowej z wykazu podatników VAT "
        "Ministerstwa Finansów (stan na 27 listopada 2026). Siedziba rejestrowa firmy nie musi być miejscem, w którym "
        "działają jej zakłady, sklepy ani w którym pracują jej pracownicy.",
    },
    {
        "id": "pkd",
        "source_id": "pl_krs_pkd",
        "text": "The industry comes from the company's predominant activity (PKD) in the National Court Register Open "
        "API (OdpisAktualny, register of entrepreneurs rejestr=P). The extract carries no PKD edition field; during "
        "the 2025-2026 transition period both PKD 2007 and PKD 2025 codes appear in KRS. Each two-digit division "
        "01-96 is mapped to the 19 PKD 2007 sections A-S used by GUS employment statistics (PKD 2025 split section "
        "J into J and K and shifted the later section letters by one, but kept the divisions). One activity changed "
        "its division between the editions and is put back: development of building projects, 41.10 in PKD 2007, "
        "is 68.12 in PKD 2025, and both stand under construction (F). Companies without a KRS number, without a predominant PKD in rejestr=P, or "
        "outside divisions 01-96 are counted apart in unclassified.",
        "text_pl": "Branża pochodzi z przeważającego przedmiotu działalności (PKD) w Otwartym API Krajowego Rejestru "
        "Sądowego (OdpisAktualny, rejestr przedsiębiorców rejestr=P). Odpis nie zawiera pola z edycją klasyfikacji; w "
        "okresie przejściowym 2025-2026 w KRS występują jednocześnie kody PKD 2007 i PKD 2025. Każdy dwucyfrowy "
        "dział 01-96 jest przypisany do jednej z 19 sekcji PKD 2007 A-S używanych w statystyce pracujących GUS (PKD "
        "2025 rozdzieliło sekcję J na J i K i przesunęło kolejne litery sekcji o jedną, ale działy zostawiło). Jedna "
        "działalność zmieniła dział między edycjami i wraca na swoje miejsce: realizacja projektów budowlanych, 41.10 "
        "w PKD 2007, ma w PKD 2025 kod 68.12, a obie stoją w budownictwie (F). Firmy bez numeru KRS, bez przeważającego PKD w rejestrze P albo spoza "
        "działów 01-96 są liczone osobno jako niesklasyfikowane.",
    },
    {
        "id": "groups",
        "source_id": "pl_mf_cit",
        "text": "Tax capital groups (PGK, 117 rows in the Ministry's separate file) and partnerships flagged as "
        "carrying a natural person's surname are left out, because groups combine several companies under one return "
        "and have no single seat or PKD activity.",
        "text_pl": "Podatkowe grupy kapitałowe (PGK, 117 pozycji w osobnym pliku ministerstwa) oraz spółki osobowe "
        "oznaczone jako zawierające nazwisko osoby fizycznej są pominięte, ponieważ grupy łączą wiele spółek w jednym "
        "zeznaniu i nie mają jednej siedziby ani jednego kodu PKD.",
    },
    {
        "id": "revenue",
        "source_id": "pl_mf_cit",
        "text": "Revenue and tax due are the whole company's nationwide figures in whole PLN (not revenue earned inside "
        "the powiat). Where a taxpayer filed two short tax-year returns for 2025 under the same NIP, their amounts are "
        "summed once. A missing figure is left empty, never written as 0.",
        "text_pl": "Przychód i podatek należny to ogólnopolskie kwoty całej firmy w pełnych złotych (nie przychód "
        "wypracowany w tym powiecie). Gdy podatnik złożył w 2025 roku dwa zeznania za skrócone lata podatkowe pod tym "
        "samym numerem NIP, kwoty są sumowane raz. Brakująca wartość zostaje pusta, nigdy nie jest zapisywana jako 0.",
    },
]


MOVED_2025: dict[str, str] = {"68.12": "F"}


def section_of(pkd: str | None, division: str | None) -> str | None:
    code = pkd.strip() if isinstance(pkd, str) else ""
    for prefix, sec in MOVED_2025.items():
        if code.startswith(prefix):
            return sec
    return division_to_section(division)


def division_to_section(division: str | None) -> str | None:
    if not isinstance(division, str):
        return None
    s = division.strip()
    if re.fullmatch(r"\d", s):
        s = "0" + s
    return DIVISION_TO_SECTION.get(s)


def _valid_krs(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"\d{10}", value.strip()))


def _valid_nip(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"\d{10}", value))


def _is_number(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def aggregate_taxpayers(rows: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for row in rows:
        if row.get("person_name"):
            continue
        nip = row.get("nip")
        if not _valid_nip(nip):
            continue
        cur = out.get(nip)
        if cur is None:
            cur = {"nip": nip, "name": row["name"], "revenue": None, "tax_due": None}
            out[nip] = cur
        for field in ("revenue", "tax_due"):
            val = row.get(field)
            if _is_number(val):
                cur[field] = (cur[field] or 0.0) + float(val)
    for cur in out.values():
        for field in ("revenue", "tax_due"):
            if cur[field] is not None:
                cur[field] = round(cur[field])
    return out


def build_doc(
    powiat_ids: list[str],
    taxpayers: list[dict],
    entities: dict[str, dict],
    pkd_entries: dict[str, dict],
    podmioty: dict | None = None,
) -> dict:
    powiat_list = sorted(set(powiat_ids))
    powiat_set = set(powiat_list)
    by_nip = aggregate_taxpayers(taxpayers)

    by_city_sec: dict[str, dict[str, list[dict]]] = {pid: {} for pid in powiat_list}
    unclassified_by_city: dict[str, int] = {pid: 0 for pid in powiat_list}

    placed = classified = no_krs = no_pkd = outside_sections = 0

    for nip in sorted(by_nip):
        tp = by_nip[nip]
        ent = entities.get(nip)
        pid = ent.get("teryt_powiat") if isinstance(ent, dict) else None
        if pid not in powiat_set:
            continue
        placed += 1
        if not _valid_krs(ent.get("krs")):
            no_krs += 1
            unclassified_by_city[pid] += 1
            continue
        pkd_row = pkd_entries.get(nip)
        if not isinstance(pkd_row, dict) or not pkd_row.get("pkd"):
            no_pkd += 1
            unclassified_by_city[pid] += 1
            continue
        sec = section_of(pkd_row.get("pkd"), pkd_row.get("division"))
        if sec is None:
            outside_sections += 1
            unclassified_by_city[pid] += 1
            continue
        classified += 1
        by_city_sec[pid].setdefault(sec, []).append({
            "nip": nip,
            "name": tp["name"],
            "pkd": pkd_row["pkd"],
            "revenue": tp["revenue"],
            "tax_due": tp["tax_due"],
        })

    band_ids = [b["id"] for b in SIZE_BANDS]
    pod_powiats = (podmioty or {}).get("powiats") if isinstance(podmioty, dict) else None

    cities: dict[str, dict] = {}
    powiats_with_any = 0
    powiats_with_manufacturing = 0

    for pid in powiat_list:
        sec_map: dict[str, dict] = {}
        for sec in SECTIONS:
            rows = by_city_sec[pid].get(sec)
            if not rows:
                continue
            rows.sort(key=lambda r: (
                r["revenue"] is None,
                -(r["revenue"] or 0),
                r["tax_due"] is None,
                -(r["tax_due"] or 0),
                r["nip"],
            ))
            sec_map[sec] = {"n": len(rows), "top": rows}
        if sec_map:
            powiats_with_any += 1
        if "C" in sec_map:
            powiats_with_manufacturing += 1
        city_entry: dict = {
            "sections": sec_map,
            "unclassified": unclassified_by_city[pid],
        }
        if pod_powiats is not None:
            raw_sz = pod_powiats.get(pid) or {}
            city_entry["sizes"] = {b: raw_sz.get(b) for b in band_ids}
        cities[pid] = city_entry

    unclassified = no_krs + no_pkd + outside_sections
    sources = list(SOURCES)
    rules = list(RULES)
    doc: dict = {
        "version": 1,
        "year": YEAR,
        "sources": sources,
        "note": NOTE,
        "note_pl": NOTE_PL,
        "rules": rules,
        "counts": {
            "taxpayers": len(by_nip),
            "placed": placed,
            "classified": classified,
            "unclassified": unclassified,
            "no_krs": no_krs,
            "no_pkd": no_pkd,
            "outside_sections": outside_sections,
            "powiats_with_any": powiats_with_any,
            "powiats_with_manufacturing": powiats_with_manufacturing,
        },
        "cities": cities,
    }
    if pod_powiats is not None:
        sources.append(SIZE_SOURCE)
        rules.append({
            "id": "size_classes",
            "source_id": SIZE_SOURCE,
            "text": SIZE_RULE,
            "text_pl": SIZE_RULE_PL,
        })
        doc["size_classes"] = {
            "year": podmioty.get("year", YEAR),
            "source": SIZE_SOURCE,
            "bands": SIZE_BANDS,
            "rule": SIZE_RULE,
            "rule_pl": SIZE_RULE_PL,
        }
    return doc


def build() -> None:
    cities_raw = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    powiat_ids = [c["id"] for c in cities_raw if c.get("tier") == "city"]
    taxpayers = load_interim("pl_mf_cit")["taxpayers"]
    entities = load_interim("pl_mf_wl")["entities"]
    pkd_entries = load_interim("pl_krs_pkd")["entries"]
    podmioty = load_interim("pl_gus_podmioty")
    doc = build_doc(powiat_ids, taxpayers, entities, pkd_entries, podmioty=podmioty)
    write_web(NAME, doc)


def _check_bilingual(problems: list[str], label: str, en: object, pl: object) -> None:
    if not isinstance(en, str) or not en.strip():
        problems.append(f"{label}: missing English text")
    if not isinstance(pl, str) or not pl.strip():
        problems.append(f"{label}: missing Polish text")
    if isinstance(en, str) and isinstance(pl, str) and en.strip() and en.strip() == pl.strip():
        problems.append(f"{label}: Polish text identical to English")


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / NAME
    if not path.exists():
        return [("NOTE", f"{NAME} not built (run: build companies)")]

    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        return [("FAIL", f"{NAME}: expected a JSON object")]

    req = ("version", "year", "sources", "note", "note_pl", "rules", "counts", "cities")
    missing_keys = [k for k in req if k not in doc]
    if missing_keys:
        return [("FAIL", f"{NAME}: lacks keys {missing_keys}")]

    problems: list[str] = []
    if doc["version"] != 1:
        problems.append(f"unexpected version {doc['version']!r}")
    if not isinstance(doc["year"], int) or isinstance(doc["year"], bool):
        problems.append(f"year must be int, got {doc['year']!r}")

    _check_bilingual(problems, "note", doc["note"], doc["note_pl"])

    known_sources: set[str] | None = None
    spath = web_dir / "sources.json"
    if spath.exists():
        known_sources = {s["id"] for s in json.loads(spath.read_text(encoding="utf-8")) if isinstance(s, dict) and "id" in s}

    sources = doc["sources"]
    if not isinstance(sources, list) or not sources or not all(isinstance(s, str) and s.strip() for s in sources):
        problems.append("sources must be a non-empty list of source ids")
    elif known_sources is not None:
        unknown = [s for s in sources if s not in known_sources]
        if unknown:
            problems.append(f"unknown source ids not in sources.json: {unknown}")

    rules = doc["rules"]
    if not isinstance(rules, list) or not rules:
        problems.append("rules must be a non-empty list")
    else:
        seen_ids: set[str] = set()
        for r in rules:
            if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not r["id"].strip():
                problems.append(f"malformed rule {r!r}")
                continue
            if r["id"] in seen_ids:
                problems.append(f"duplicate rule id {r['id']!r}")
            seen_ids.add(r["id"])
            _check_bilingual(problems, f"rule {r['id']}", r.get("text"), r.get("text_pl"))

    band_ids: list[str] | None = None
    sc = doc.get("size_classes")
    if sc is not None:
        if not isinstance(sc, dict):
            problems.append("size_classes must be an object")
        else:
            if not isinstance(sc.get("year"), int) or isinstance(sc.get("year"), bool):
                problems.append("size_classes.year must be int")
            if not isinstance(sc.get("source"), str) or not sc["source"].strip():
                problems.append("size_classes.source missing")
            elif known_sources is not None and sc["source"] not in known_sources:
                problems.append(f"size_classes.source {sc['source']!r} not in sources.json")
            _check_bilingual(problems, "size_classes.rule", sc.get("rule"), sc.get("rule_pl"))
            bands = sc.get("bands")
            if not isinstance(bands, list) or len(bands) != len(SIZE_BANDS):
                problems.append(f"size_classes.bands must have {len(SIZE_BANDS)} entries")
            else:
                band_ids = []
                for b in bands:
                    if not isinstance(b, dict) or not b.get("id") or not b.get("label") or not b.get("label_pl"):
                        problems.append(f"malformed size_classes band {b!r}")
                    else:
                        band_ids.append(b["id"])

    cities = doc["cities"]
    if not isinstance(cities, dict):
        problems.append("cities must be an object")
    else:
        cpath = web_dir / "cities.json"
        if cpath.exists():
            want = {c["id"] for c in json.loads(cpath.read_text(encoding="utf-8")) if c.get("tier") == "city"}
            have = set(cities)
            if want - have:
                problems.append(f"{len(want - have)} powiats of cities.json missing")
            if have - want:
                problems.append(f"{len(have - want)} unknown powiat ids not in cities.json")

        sec_set = set(SECTIONS)
        total_classified = 0
        total_unclassified = 0
        any_count = 0
        mfg_count = 0

        for pid, entry in cities.items():
            if not re.fullmatch(r"\d{4}", pid):
                problems.append(f"invalid powiat id {pid!r}")
                continue
            if not isinstance(entry, dict) or "sections" not in entry or "unclassified" not in entry:
                problems.append(f"powiat {pid}: malformed entry")
                continue
            unc = entry["unclassified"]
            if not isinstance(unc, int) or isinstance(unc, bool) or unc < 0:
                problems.append(f"powiat {pid}: unclassified must be non-negative int")
            else:
                total_unclassified += unc
            secs = entry["sections"]
            if not isinstance(secs, dict):
                problems.append(f"powiat {pid}: sections must be object")
                continue
            if secs:
                any_count += 1
            if "C" in secs:
                mfg_count += 1
            for sec, box in secs.items():
                if sec not in sec_set:
                    problems.append(f"powiat {pid}: unknown section {sec!r}")
                    continue
                if not isinstance(box, dict) or not isinstance(box.get("n"), int) or isinstance(box.get("n"), bool) or box["n"] < 1:
                    problems.append(f"powiat {pid} section {sec}: invalid count n")
                    continue
                total_classified += box["n"]
                top = box.get("top")
                if not isinstance(top, list) or len(top) != box["n"]:
                    problems.append(f"powiat {pid} section {sec}: top length mismatch (n={box['n']}, len={len(top) if isinstance(top, list) else type(top).__name__})")
                    continue
                prev_key = None
                for co in top:
                    if not isinstance(co, dict):
                        problems.append(f"powiat {pid} section {sec}: company is not object")
                        continue
                    if not _valid_nip(co.get("nip")):
                        problems.append(f"powiat {pid} section {sec}: bad nip {co.get('nip')!r}")
                    if not isinstance(co.get("name"), str) or not co["name"].strip():
                        problems.append(f"powiat {pid} section {sec}: empty name")
                    if not isinstance(co.get("pkd"), str) or not co["pkd"].strip():
                        problems.append(f"powiat {pid} section {sec}: empty pkd")
                    for fld in ("revenue", "tax_due"):
                        v = co.get(fld)
                        if v is not None and not _is_number(v):
                            problems.append(f"powiat {pid} section {sec}: {fld} must be number or null")
                    sort_key = (co.get("revenue") is None, -(co.get("revenue") or 0))
                    if prev_key is not None and sort_key < prev_key:
                        problems.append(f"powiat {pid} section {sec}: top is not sorted by revenue descending")
                    prev_key = sort_key
            if band_ids is not None:
                sz = entry.get("sizes")
                if not isinstance(sz, dict) or set(sz) != set(band_ids):
                    problems.append(f"powiat {pid}: sizes keys mismatch")
                else:
                    for b, v in sz.items():
                        if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 0):
                            problems.append(f"powiat {pid}: sizes.{b} must be non-negative int or null")

        counts = doc["counts"]
        if not isinstance(counts, dict):
            problems.append("counts must be object")
        else:
            if counts.get("classified") != total_classified:
                problems.append(f"counts.classified ({counts.get('classified')}) != sum of sections ({total_classified})")
            if counts.get("unclassified") != total_unclassified:
                problems.append(f"counts.unclassified ({counts.get('unclassified')}) != sum of cities ({total_unclassified})")
            if counts.get("classified", 0) + counts.get("unclassified", 0) != counts.get("placed"):
                problems.append("counts: classified + unclassified != placed")
            if counts.get("no_krs", 0) + counts.get("no_pkd", 0) + counts.get("outside_sections", 0) != counts.get("unclassified"):
                problems.append("counts: no_krs + no_pkd + outside_sections != unclassified")
            if counts.get("powiats_with_any") != any_count:
                problems.append(f"counts.powiats_with_any ({counts.get('powiats_with_any')}) != {any_count}")
            if counts.get("powiats_with_manufacturing") != mfg_count:
                problems.append(f"counts.powiats_with_manufacturing ({counts.get('powiats_with_manufacturing')}) != {mfg_count}")

    if problems:
        return [("FAIL", f"{NAME}: {len(problems)} problems, e.g. {problems[:3]}")]
    c = doc["counts"]
    sz_note = f", REGON size classes ({sc['year']})" if isinstance(sc, dict) and "year" in sc else ""
    return [(
        "PASS",
        f"{NAME}: {c['classified']} companies across {c['powiats_with_any']}/{len(doc['cities'])} powiats "
        f"(manufacturing in {c['powiats_with_manufacturing']}), {c['unclassified']} unclassified{sz_note}",
    )]
