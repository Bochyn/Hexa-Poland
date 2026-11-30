from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.parse

from ..core import fetch as fetch_core
from ..core.paths import WEB_DATA
from ..core.source import Source, SourceInfo
from ..core.store import save_interim

API = "https://www.wikidata.org/w/api.php"
PAUSE_SECONDS = 1.5
RETRY_DEFAULT = 60
RETRY_MAX = 3
RETRY_CODES = (429, 502, 503, 504)
WAIT_LIMIT = 1800
TIMEOUT = 75
PAGE = 50
SEARCH_PAGE = 500
SEARCH_DEPTH = 10000
POLAND = "Q36"
MILITARY = "Q695850"

CLASSES: list[tuple[str, str]] = (
    [("power_plant", q) for q in ("Q159719", "Q6558431", "Q2944640", "Q200297", "Q1601458", "Q15911738", "Q339353")]
    + [("mine", q) for q in ("Q959309", "Q901497", "Q10564300", "Q40551", "Q820477")]
    + [("port", q) for q in ("Q44782", "Q15310171")] + [("national_park", "Q46169"), ("national_park", "Q1317754")]
    + [("university", q) for q in ("Q3918", "Q875538", "Q845392")] + [("airfield", MILITARY)]
)
NAME_FILTER = {"Q46169": '"Park Narodowy"'}
BBOX_KEYS = {"national_park"}
POLAND_BBOX = (14.0, 48.9, 24.3, 54.95)
MONUMENT = ("monument", "P1435", "Q15981101")
LANGUAGES = {"Q809": "pl", "Q1860": "en", "Q188": "de", "Q150": "fr", "Q1321": "es", "Q652": "it", "Q7737": "ru", "Q9056": "cs",
             "Q8798": "uk", "Q9027": "sv", "Q7411": "nl"}

LANDMARK_QUERIES = {
    "desc": "haswbstatement:P3424 haswbstatement:P625 haslabel:en hasdescription:pl",
    "nodesc": "haswbstatement:P3424 haswbstatement:P625 haslabel:en -hasdescription:pl",
}
TIE_CAP = 40
TOP = 5
LANDMARK_RULE = ("Landmarks (D6): Wikidata items with a heritage register number (P3424), a point (P625) and an English label, "
                 "that have a Polish Wikipedia article and whose point lies in a powiat of the PRG. They are ranked in each powiat by "
                 "the number of Wikipedia language editions (sitelinks), then by the length of the Polish article. Items without an "
                 "English label are not read (the search cannot ask for a Polish article); in the sample about 7 % of the items "
                 "with a Polish article lack one, mostly articles with few language editions.")

WEBSITE_RULE = ("Official website (P856): values of deprecated rank and values that are not http(s) addresses are dropped; of the "
                "rest the preferred rank wins, then a value without a language qualifier, then the shortest address.")


def website_choice(p856: list[dict]) -> str | None:
    rank_order = {"preferred": 0, "normal": 1}
    ok = [e for e in p856 if e.get("rank") in rank_order and re.match(r"https?://", e.get("url") or "")]
    if not ok:
        return None
    ok.sort(key=lambda e: (rank_order[e["rank"]], bool(e.get("lang")), len(e["url"]), e["url"]))
    return ok[0]["url"]


def retry_after(headers) -> int:
    raw = (headers.get("Retry-After") if headers else None) or ""
    return int(raw) if raw.strip().isdigit() else RETRY_DEFAULT


def api_url(**params) -> str:
    return f"{API}?{urllib.parse.urlencode({'format': 'json', 'formatversion': '2', **params})}"


def _claims(entity: dict, prop: str) -> list[dict]:
    return (entity.get("claims") or {}).get(prop) or []


def _value(claim: dict):
    return ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")


def in_poland(item: dict) -> bool:
    if item["lon"] is None:
        return "Polsce" in (item["desc_pl"] or "")
    w, s, e, n = POLAND_BBOX
    return w <= item["lon"] <= e and s <= item["lat"] <= n


def parse_entity(entity: dict) -> dict:
    labels, descs, links = entity.get("labels") or {}, entity.get("descriptions") or {}, entity.get("sitelinks") or {}
    p31 = sorted({v["id"] for c in _claims(entity, "P31") if isinstance(v := _value(c), dict) and "id" in v})
    lon = lat = None
    if MILITARY not in p31:
        for c in _claims(entity, "P625"):
            v = _value(c)
            if isinstance(v, dict) and "latitude" in v:
                lon, lat = round(v["longitude"], 6), round(v["latitude"], 6)
                break
    p856 = []
    for c in _claims(entity, "P856"):
        url = _value(c)
        if not isinstance(url, str):
            continue
        lang_ids = [x["datavalue"]["value"]["id"] for x in ((c.get("qualifiers") or {}).get("P407") or []) if x.get("datavalue")]
        entry = {"url": url, "rank": c.get("rank") or "normal", "lang": LANGUAGES.get(lang_ids[0], lang_ids[0]) if lang_ids else None}
        if entry not in p856:
            p856.append(entry)
    codes = {p: sorted({v for c in _claims(entity, p) if isinstance(v := _value(c), str)}) for p in ("P239", "P757", "P3424")}
    item = {
        "qid": entity["id"], "label_pl": (labels.get("pl") or {}).get("value"), "label_en": (labels.get("en") or {}).get("value"),
        "desc_pl": (descs.get("pl") or {}).get("value"), "desc_en": (descs.get("en") or {}).get("value"), "p31": p31,
        "lon": lon, "lat": lat, "plwiki": (links.get("plwiki") or {}).get("title"), "enwiki": (links.get("enwiki") or {}).get("title"),
        "sitelinks": len(links), "p856": sorted(p856, key=lambda e: (e["url"], e["lang"] or "")), "codes": codes,
    }
    item["website"] = website_choice(item["p856"])
    return item


def _time_year(value) -> int | None:
    m = re.match(r"[+-](\d{4})", (value or {}).get("time", "") if isinstance(value, dict) else "")
    return int(m[1]) if m else None


def _time(value) -> str | None:
    if not isinstance(value, dict) or not value.get("time"):
        return None
    m = re.match(r"[+-](\d{4})-(\d\d)-(\d\d)", value["time"])
    if not m:
        return None
    precision = value.get("precision", 11)
    return m[1] if precision <= 9 else f"{m[1]}-{m[2]}" if precision == 10 else f"{m[1]}-{m[2]}-{m[3]}"


def _ids(entity: dict, prop: str) -> list[str]:
    return sorted({v["id"] for c in _claims(entity, prop) if isinstance(v := _value(c), dict) and "id" in v})


def parse_venue(entity: dict) -> dict:
    base = parse_entity(entity)
    capacity = []
    for c in _claims(entity, "P1083"):
        v = _value(c)
        if c.get("rank") == "deprecated" or not isinstance(v, dict) or "amount" not in v:
            continue
        year = next((_time_year(q["datavalue"]["value"]) for q in (c.get("qualifiers") or {}).get("P585", []) if q.get("datavalue")), None)
        capacity.append({"value": int(float(v["amount"])), "year": year, "rank": c.get("rank") or "normal"})
    capacity.sort(key=lambda x: (x["year"] is None, -(x["year"] or 0), -x["value"]))
    dates = lambda prop: sorted(d for c in _claims(entity, prop) if (d := _time(_value(c))))
    return {"qid": base["qid"], "label_pl": base["label_pl"], "label_en": base["label_en"], "lon": base["lon"], "lat": base["lat"],
            "p1083": capacity, "p1619": (dates("P1619") or [None])[0], "p576": (dates("P576") or [None])[0],
            "plwiki": base["plwiki"], "enwiki": base["enwiki"], "p856": base["p856"], "website": base["website"],
            "sitelinks": base["sitelinks"]}


SPORT_BY_P31: dict[str, str] = {
    "Q476028": "football",
    "Q51481377": "football",
    "Q28140340": "football",
    "Q103229495": "football",
    "Q13393265": "basketball",
    "Q15720476": "volleyball",
    "Q117819822": "volleyball",
    "Q108395614": "volleyball",
    "Q10517054": "handball",
    "Q4498974": "ice_hockey",
    "Q139861976": "speedway",
    "Q13580678": "multi_sport",
    "Q847017": "sports_club",
    "Q12973014": "sports_club",
    "Q20639856": "sports_club",
}
RESERVE_HINT = re.compile(r"\b(rezerw\w*|juniorów|młodzież\w*|akademia|U-?\d{2}|II|III|B)\b|\(m\)|junior|reserve|youth|academy", re.I)
CLUB_QUERY = "haswbstatement:P115 haswbstatement:P17=Q36"
CLUB_RULE = ("Clubs are the Wikidata items with a home venue (P115) and the country Poland (P17) whose class (P31) is one of: association "
             "football club (also women's and men's teams), basketball team, volleyball team or club, handball team, ice hockey team, "
             "speedway club, multi-sports club, or a sports club, sports team or professional sports team (sport not stated). "
             "Events, seasons, national teams and every other class are left out, as are clubs none of whose venues has a point. "
             "Dissolved clubs (P576) stay in the file with their end date and reserve or youth sides are only flagged "
             "(`reserve_hint`, from the label): the places builder decides. Venues are the P115 targets: point (P625), "
             "capacity (P1083) with the year of its P585 qualifier, opening (P1619), end (P576), websites and sitelinks.")
CLUB_RULE_PL = ("Kluby to obiekty Wikidata z domowym obiektem (P115) i krajem Polska (P17), których klasa (P31) to: klub piłkarski "
                "(także drużyna żeńska i męska), drużyna koszykówki, siatkówki (drużyna lub klub), piłki ręcznej, hokeja na lodzie, "
                "klub żużlowy, klub wielosekcyjny albo klub sportowy, drużyna sportowa lub zawodowa drużyna sportowa (dyscyplina "
                "niepodana). Wydarzenia, sezony, reprezentacje i wszystkie inne klasy są pominięte, tak jak kluby, których żaden obiekt "
                "nie ma punktu. Kluby rozwiązane (P576) zostają w pliku z datą końca, a rezerwy i juniorów tylko oznaczamy "
                "(`reserve_hint`, z etykiety): decyduje budowniczy miejsc. Obiekty to cele P115: punkt (P625), pojemność (P1083) z "
                "rokiem z kwalifikatora P585, otwarcie (P1619), zakończenie (P576), strony internetowe i artykuły.")


def parse_club(entity: dict) -> dict:
    base = parse_entity(entity)
    end = [d for c in _claims(entity, "P576") if (d := _time(_value(c)))]
    return {"qid": base["qid"], "label_pl": base["label_pl"], "label_en": base["label_en"], "p31": base["p31"],
            "sport": next((SPORT_BY_P31[q] for q in base["p31"] if q in SPORT_BY_P31), None), "p115": _ids(entity, "P115"),
            "p576": sorted(end)[0] if end else None, "p17": _ids(entity, "P17"), "p118": _ids(entity, "P118"),
            "reserve_hint": bool(RESERVE_HINT.search(base["label_pl"] or base["label_en"] or "")),
            "plwiki": base["plwiki"], "enwiki": base["enwiki"], "sitelinks": base["sitelinks"]}


class Wikidata(Source):
    info = SourceInfo(
        id="wikidata",
        title="Wikidata (linked items of our places)",
        publisher="Wikimedia Foundation",
        homepage="https://www.wikidata.org/",
        license="CC0 1.0",
        description="Items found by ICAO code, UNESCO World Heritage number, class within Poland or heritage register number: "
                    "label, description, classes, coordinates (not for military airbases), Wikipedia article titles, sitelink count "
                    "and official website. Read through the action API of wikidata.org (search and wbgetentities); the SPARQL query "
                    "service is not used. Used only to link places to their articles and websites; no figures are taken from it.",
        used_for=["Places: links to Wikipedia and official websites for airports, ports, parks, universities, UNESCO sites, "
                  "power plants, mines and monuments"],
        attribution="Wikidata, CC0 1.0 (public domain dedication).",
    )

    def __init__(self) -> None:
        self._files: set[str] = set()
        self._sleep = time.sleep

    def get(self, name: str, url: str) -> dict:
        for attempt in range(RETRY_MAX + 1):
            reply = self._get(name, url)
            code = str((reply.get("error") or {}).get("code", ""))
            if not code:
                return reply
            self.discard(f"q-{name}-{hashlib.sha1(url.encode()).hexdigest()[:10]}.json")
            if not code.endswith(("too-busy-error", "ratelimited")) or attempt == RETRY_MAX:
                raise RuntimeError(f"wikidata.org: {reply['error']}")
            print(f"    wikidata.org says {code}; waiting {RETRY_DEFAULT} s (retry {attempt + 1} of {RETRY_MAX})", flush=True)
            self._sleep(RETRY_DEFAULT)

    def _get(self, name: str, url: str) -> dict:
        rel = f"q-{name}-{hashlib.sha1(url.encode()).hexdigest()[:10]}.json"
        path = self.raw_dir / rel
        self._files.add(rel)
        if not path.exists():
            old, fetch_core.RETRIES = fetch_core.RETRIES, 1
            try:
                for attempt in range(RETRY_MAX + 1):
                    if not self.offline:
                        self._sleep(PAUSE_SECONDS)
                    try:
                        fetch_core.download(self.id, url, rel, timeout=TIMEOUT)
                        break
                    except urllib.error.HTTPError as exc:
                        wait, code = retry_after(exc.headers), exc.code
                        exc.close()
                        if code not in RETRY_CODES or attempt == RETRY_MAX or wait > WAIT_LIMIT:
                            raise
                        print(f"    HTTP {code} from Wikidata; waiting {wait} s (retry {attempt + 1} of {RETRY_MAX})", flush=True)
                        self._sleep(wait)
            finally:
                fetch_core.RETRIES = old
        try:
            reply = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            self.discard(rel)
            raise
        return reply

    def search(self, query: str, *, limit: int = PAGE, sort: str | None = None, until: int | None = None) -> tuple[list[str], int]:
        qids: list[str] = []
        offset = 0
        while True:
            extra = {"srsort": sort} if sort else {}
            reply = self.get("search", api_url(action="query", list="search", srsearch=query, srnamespace="0", srlimit=str(limit),
                                               srprop="", sroffset=str(offset), **extra))
            qids += [h["title"] for h in reply["query"]["search"]]
            total = reply["query"]["searchinfo"]["totalhits"]
            offset = (reply.get("continue") or {}).get("sroffset")
            if offset is None or (until is not None and offset >= until):
                return qids, total

    def search_all(self, query: str) -> tuple[set[str], int]:
        first, total = self.search(query, limit=SEARCH_PAGE, until=1)
        if total <= SEARCH_DEPTH:
            return set(self.search(query, limit=SEARCH_PAGE)[0]), total
        half = total // 2 + SEARCH_PAGE
        found = set(self.search(query, limit=SEARCH_PAGE, sort="create_timestamp_asc", until=half)[0])
        return found | set(self.search(query, limit=SEARCH_PAGE, sort="create_timestamp_desc", until=half)[0]), total

    def our_ids(self) -> dict[str, list[str]]:
        infra = json.loads((WEB_DATA / "infrastructure.json").read_text(encoding="utf-8"))
        wonders = json.loads((WEB_DATA / "wonders.json").read_text(encoding="utf-8"))
        whc = sorted({w["id"].split("-", 1)[1] for w in wonders["wonders"] if w["category"] in ("unesco", "memorial")}, key=int)
        return {"P239": sorted(a["id"] for a in infra["airports"]), "P757": whc}

    def searches(self) -> list[tuple[str, str]]:
        out = [(f"id:{prop}:{code}", f"haswbstatement:{prop}={code}") for prop, codes in self.our_ids().items() for code in codes]
        out += [(f"class:{key}:{q}", f"haswbstatement:P31={q} " + (NAME_FILTER.get(q) or f"haswbstatement:P17={POLAND}"))
                for key, q in CLASSES]
        key, prop, q = MONUMENT
        return out + [(f"class:{key}:{prop}", f"haswbstatement:{prop}={q}")]

    def found(self) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
        ids: dict[str, list[str]] = {}
        classes: dict[str, set[str]] = {}
        for kind, text in self.searches():
            hits = self.search(text)[0]
            _, a, b = kind.split(":", 2)
            if kind.startswith("id:"):
                ids[f"{a}:{b}"] = hits
            else:
                classes.setdefault(a, set()).update(hits)
        return ids, {k: sorted(v, key=lambda q: int(q[1:])) for k, v in classes.items()}

    def raw_entities(self, qids: list[str], props: str = "labels|descriptions|claims|sitelinks") -> dict[str, dict]:
        out: dict[str, dict] = {}
        for i in range(0, len(qids), PAGE):
            reply = self.get("entities", api_url(action="wbgetentities", ids="|".join(qids[i:i + PAGE]), props=props, languages="pl|en"))
            for entity in (reply.get("entities") or {}).values():
                if "missing" not in entity and entity.get("id"):
                    out[entity["id"]] = entity
        return out

    def entities(self, qids: list[str], props: str = "labels|descriptions|claims|sitelinks") -> dict[str, dict]:
        return {q: parse_entity(e) for q, e in self.raw_entities(qids, props).items()}

    @staticmethod
    def wanted(ids: dict[str, list[str]], classes: dict[str, list[str]]) -> list[str]:
        return sorted({q for v in ids.values() for q in v} | {q for v in classes.values() for q in v}, key=lambda q: int(q[1:]))

    def landmark_qids(self) -> tuple[list[str], dict[str, int]]:
        found: set[str] = set()
        totals: dict[str, int] = {}
        for name, query in LANDMARK_QUERIES.items():
            hits, totals[name] = self.search_all(query)
            found |= hits
        return sorted(found, key=lambda q: int(q[1:])), totals

    def landmarks(self) -> dict:
        from ..core.geo import Shape, ShapeIndex
        from ..core.store import load_interim

        qids, totals = self.landmark_qids()
        counties = load_interim("pl_prg")["counties"]
        index = ShapeIndex([Shape([[tuple(p) for p in r] for r in c["rings"]]) for c in counties], cell_km=0.5)
        rows = []
        for it in self.entities(qids, props="labels|claims|sitelinks").values():
            if not (it["plwiki"] and it["lon"] is not None and it["codes"]["P3424"]):
                continue
            k = index.locate(it["lon"], it["lat"])
            if k < 0:
                continue
            rows.append({"qid": it["qid"], "label_pl": it["label_pl"], "label_en": it["label_en"], "lon": it["lon"], "lat": it["lat"],
                         "plwiki": it["plwiki"], "enwiki": it["enwiki"], "sitelinks": it["sitelinks"], "p3424": it["codes"]["P3424"],
                         "p31": it["p31"], "powiat": counties[k]["geoid"][:4], "tie": False})
        by_powiat: dict[str, list[dict]] = {}
        for r in rows:
            by_powiat.setdefault(r["powiat"], []).append(r)
        for group in by_powiat.values():
            group.sort(key=lambda r: (-r["sitelinks"], r["qid"]))
            cutoff = group[min(TOP, len(group)) - 1]["sitelinks"]
            for r in [r for r in group if r["sitelinks"] >= cutoff][:TIE_CAP]:
                r["tie"] = True
        rows.sort(key=lambda r: (r["powiat"], -r["sitelinks"], r["qid"]))
        return {"items": rows, "totals": totals, "rule": LANDMARK_RULE}

    def club_docs(self) -> tuple[dict[str, dict], dict[str, dict], dict[str, str]]:
        hits, _ = self.search_all(CLUB_QUERY)
        raw = self.raw_entities(sorted(hits, key=lambda q: int(q[1:])), props="labels|claims|sitelinks")
        clubs = {q: parse_club(e) for q, e in raw.items()}
        venue_ids = sorted({v for c in clubs.values() for v in c["p115"]}, key=lambda q: int(q[1:]))
        venues = {q: parse_venue(e) for q, e in self.raw_entities(venue_ids, props="labels|claims|sitelinks").items()}
        p31 = sorted({q for c in clubs.values() for q in c["p31"]}, key=lambda q: int(q[1:]))
        labels = {q: (e.get("labels", {}).get("en") or e.get("labels", {}).get("pl") or {}).get("value", "")
                  for q, e in self.raw_entities(p31, props="labels").items()}
        return clubs, venues, labels

    def clubs(self) -> dict:
        clubs, venues, labels = self.club_docs()
        kept, skipped = [], {"no sport class": 0, "no venue with a point": 0}
        for c in sorted(clubs.values(), key=lambda c: int(c["qid"][1:])):
            if not c["sport"]:
                skipped["no sport class"] += 1
            elif not any(venues.get(v, {}).get("lon") is not None for v in c["p115"]):
                skipped["no venue with a point"] += 1
            else:
                kept.append(c)
        used = {v for c in kept for v in c["p115"]}
        table = {q: {"label": labels[q], "sport": SPORT_BY_P31.get(q), "clubs": sum(q in c["p31"] for c in clubs.values())} for q in labels}
        return {"clubs": kept, "venues": [v for q, v in sorted(venues.items(), key=lambda kv: int(kv[0][1:])) if q in used],
                "p31_labels": dict(sorted(table.items(), key=lambda kv: -kv[1]["clubs"])), "skipped": skipped,
                "found": {"hits": len(clubs), "venues": len(venues)}, "rule": CLUB_RULE, "rule_pl": CLUB_RULE_PL}

    def fetch(self, force: bool = False) -> None:
        ids, classes = self.found()
        wanted = self.wanted(ids, classes)
        print(f"    {len(ids)} identifiers, {sum(map(len, classes.values()))} class hits, {len(wanted)} items")
        self.entities(wanted)
        qids, totals = self.landmark_qids()
        print(f"    landmarks: {totals} hits, {len(qids)} items", flush=True)
        self.entities(qids, props="labels|claims|sitelinks")
        self.club_docs()

    def process(self) -> dict:
        ids, classes = self.found()
        items = self.entities(self.wanted(ids, classes))
        table: dict[str, dict] = {}
        for key, hits in ids.items():
            prop, code = key.split(":", 1)
            real = [q for q in hits if q in items and code in items[q]["codes"][prop]]
            table.setdefault(prop, {})[code] = sorted(real, key=lambda q: (-items[q]["sitelinks"], q))
        for it in items.values():
            it.pop("codes")
        by_class = {k: sorted((items[q] for q in v if q in items and (k not in BBOX_KEYS or in_poland(items[q]))),
                              key=lambda it: (-it["sitelinks"], it["qid"])) for k, v in sorted(classes.items())}
        kept = {it["qid"] for rows in by_class.values() for it in rows} | {q for t in table.values() for v in t.values() for q in v}
        items = {q: it for q, it in items.items() if q in kept}
        save_interim("wikidata_clubs", self.clubs(), vintage=f"Wikidata, retrieved {time.strftime('%Y-%m-%d')}")
        save_interim("wikidata_landmarks", self.landmarks(), vintage=f"Wikidata, retrieved {time.strftime('%Y-%m-%d')}")
        return {"vintage": f"Wikidata, retrieved {time.strftime('%Y-%m-%d')}", "ids": table, "classes": by_class, "items": items,
                "website_rule": WEBSITE_RULE, "_files": sorted(self._files)}
