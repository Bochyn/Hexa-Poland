from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.parse

from ..core import fetch as fetch_core
from ..core.paths import INTERIM, RAW
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from .wikidata import RETRY_CODES, RETRY_MAX, WAIT_LIMIT, retry_after

BATCH = 20
LENGTH_BATCH = 50
TOP = 5
PAUSE_SECONDS = 1.5
MAX_TITLES = 1500
LANGS = ("pl", "en")
TITLES_FILE = INTERIM / "_wiki_titles.json"

RULE = ("The first sentence is the introduction up to the first full stop, question mark or exclamation mark that is followed by a "
        "space and a capital letter, a digit or an opening quote, with these exceptions: the stop belongs to a known abbreviation "
        "(m.in., ok., r., w., ur., zm., im., św., tzw., np., St., Mr., e.g., ca., …), to a single-letter initial, or to a number of "
        "one or two digits (an ordinal such as '1.'); and nothing ends inside an open parenthesis. When no such stop exists in the "
        "first paragraph, the whole first paragraph is used and marked so. The text is kept verbatim: pronunciations and other "
        "parentheses are not removed. Where in doubt the sentence is longer, never shorter.")
RULE_PL = ("Pierwsze zdanie to wstęp do pierwszej kropki, znaku zapytania albo wykrzyknika, po którym stoi spacja i wielka litera, "
           "cyfra albo cudzysłów otwierający, z wyjątkami: kropka należy do znanego skrótu (m.in., ok., r., w., ur., zm., im., "
           "św., tzw., np., St., Mr., e.g., ca., …), do inicjału z jedną literą albo do liczby jedno- lub dwucyfrowej (np. „1.”); "
           "wewnątrz otwartego nawiasu zdanie nie kończy się. Gdy w pierwszym akapicie nie ma takiej kropki, bierzemy cały pierwszy "
           "akapit i oznaczamy to. Tekst zostaje dosłowny: wymowy i inne nawiasy nie są usuwane. W razie wątpliwości zdanie jest "
           "dłuższe, nigdy krótsze.")

LANDMARK_TOP_RULE = ("Landmarks: the five of each powiat with the most Wikipedia language editions; a tie goes to the longer Polish "
                     "article (byte length, prop=info), then to the lower QID. `lengths` holds the lengths read for the candidates whose "
                     "rank a tie could change; `landmark_top` lists the QIDs of the five per powiat.")

ABBREVIATIONS = frozenset("""
m.in ok r w ur zm im św tzw np itd itp tj tzn tys mln mld zł ul al pl os godz tel faks ks ww wg wzgl zob por ob poz nr pt red wyd
prof dr hab mgr inż lek gen płk kpt mjr ppor por bp abp kard o.o s.a sp sp.j s.k z o.o dz.u pn n.e p.n.e cz t s str rys ryc woj pow gm
min max śr p.p.m n.p.m ang łac niem fr hiszp ros ukr
st mr mrs ms dr jr sr vs etc e.g i.e ca c approx no nos inc ltd co corp mt ft gen col lt sgt capt rev hon gov sen rep u.s u.k u.s.a
a.m p.m b d fl vol pp ed eds est al approx dept univ ave blvd rd
""".split())
_OPENERS = "\"'„“«(["
_CLOSERS = "\")]»”'’"
_SENTENCE_START = re.compile(r"[^\W_]", re.UNICODE)


def _ends_at(text: str, i: int) -> bool:
    c = text[i]
    j = i + 1
    while j < len(text) and text[j] in _CLOSERS:
        j += 1
    if j >= len(text):
        return True
    if text[j] not in " \t\n":
        return False
    k = j
    while k < len(text) and text[k] in " \t\n":
        k += 1
    while k < len(text) and text[k] in _OPENERS:
        k += 1
    if k >= len(text):
        return True
    nxt = text[k]
    if not (nxt.isupper() or nxt.isdigit()):
        return False
    if c in "!?":
        return True
    word = text[:i].split()[-1] if text[:i].split() else ""
    word = word.lstrip(_OPENERS).rstrip(_CLOSERS)
    if word.isdigit() and len(word) <= 2:
        return False
    if len(word) == 1 and word.isalpha() and word.isupper():
        return False
    if word.lower() in ABBREVIATIONS:
        return False
    if re.fullmatch(r"(?:\w\.)+\w", word, re.UNICODE) and len(word) <= 6:
        return False
    return True


def first_sentence(text: str) -> tuple[str, str]:
    para = next((p.strip() for p in (text or "").split("\n") if p.strip()), "")
    depth = 0
    for i, ch in enumerate(para):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif ch in ".!?" and depth == 0 and _ends_at(para, i):
            j = i + 1
            while j < len(para) and para[j] in _CLOSERS:
                j += 1
            return para[:j].strip(), "sentence"
    return para, "paragraph"


def batches(titles: list[str], size: int = BATCH) -> list[list[str]]:
    clean = sorted({t for t in titles if t and "|" not in t})
    return [clean[i:i + size] for i in range(0, len(clean), size)]


def api_url(lang: str, chunk: list[str]) -> str:
    q = {"action": "query", "format": "json", "formatversion": "2", "redirects": "1", "titles": "|".join(chunk),
         "prop": "extracts|info|pageprops|revisions", "exintro": "1", "explaintext": "1", "exlimit": str(BATCH),
         "ppprop": "wikibase_item|disambiguation", "rvprop": "ids|timestamp"}
    return f"https://{lang}.wikipedia.org/w/api.php?{urllib.parse.urlencode(q)}"


def parse_reply(reply: dict) -> tuple[dict[str, dict], dict[str, str]]:
    query = reply.get("query") or {}
    hop = {}
    for key in ("normalized", "redirects"):
        for m in query.get(key) or []:
            hop[m["from"]] = m["to"]
    pages = {p["title"]: p for p in query.get("pages") or []}
    asked = sorted(set(pages) | set(hop))
    records, moved = {}, {}
    for title in asked:
        end, seen = title, set()
        while end in hop and end not in seen:
            seen.add(end)
            end = hop[end]
        page = pages.get(end)
        if page is None:
            continue
        if end != title:
            moved[title] = end
        if page.get("missing"):
            records[title] = {"title": end, "missing": True}
            continue
        rev = (page.get("revisions") or [{}])[0]
        text = (page.get("extract") or "").strip()
        sentence, cut = first_sentence(text)
        props = page.get("pageprops") or {}
        records[title] = {
            "title": end, "pageid": page.get("pageid"), "revid": rev.get("revid") or page.get("lastrevid"),
            "timestamp": rev.get("timestamp"), "wikibase_item": props.get("wikibase_item"), "length": page.get("length"),
            "disambiguation": "disambiguation" in props, "extract": text, "first_sentence": sentence, "first_sentence_cut": cut,
        }
    return records, moved


def length_url(chunk: list[str]) -> str:
    q = {"action": "query", "format": "json", "formatversion": "2", "redirects": "1", "titles": "|".join(chunk), "prop": "info"}
    return f"https://pl.wikipedia.org/w/api.php?{urllib.parse.urlencode(q)}"


def parse_lengths(reply: dict) -> dict[str, int]:
    query = reply.get("query") or {}
    hop = {m["from"]: m["to"] for key in ("normalized", "redirects") for m in query.get(key) or []}
    pages = {p["title"]: p.get("length") for p in query.get("pages") or [] if not p.get("missing")}
    out = {}
    for title in sorted(set(pages) | set(hop)):
        end, seen = title, set()
        while end in hop and end not in seen:
            seen.add(end)
            end = hop[end]
        if pages.get(end) is not None:
            out[title] = pages[end]
    return out


def top_by_powiat(items: list[dict], lengths: dict[str, int], top: int = TOP) -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = {}
    for it in items:
        by.setdefault(it["powiat"], []).append(it)
    return {pw: sorted(rows, key=lambda r: (-r["sitelinks"], -lengths.get(r["plwiki"], -1), int(r["qid"][1:])))[:top]
            for pw, rows in sorted(by.items())}


class Wikipedia(Source):
    info = SourceInfo(
        id="wikipedia",
        title="Wikipedia introductions (Polish and English)",
        publisher="Wikimedia Foundation",
        homepage="https://www.wikipedia.org/",
        license="CC BY-SA 4.0",
        description="The first sentence of the introduction of the Polish and English Wikipedia article of each place that has "
                    "a certain Wikidata link, with the title, the revision it was read from and a link to that revision.",
        used_for=["Places: the 'From Wikipedia' quotation on object cards"],
        attribution="Quotations: Wikipedia, text under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/); each "
                    "quotation names the article and links to the revision it was taken from; authors: the article's contributors.",
    )

    def __init__(self) -> None:
        self._sleep = time.sleep
        self._files: set[str] = set()

    def landmarks(self) -> list[dict]:
        try:
            return load_interim("wikidata_landmarks")["items"]
        except FileNotFoundError:
            return []

    def lengths(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for path in sorted(self.raw_dir.glob("q-len-*.json"), key=lambda p: p.stat().st_mtime):
            try:
                out.update(parse_lengths(json.loads(path.read_text(encoding="utf-8"))))
            except ValueError:
                continue
            self._files.add(path.name)
        return out

    def landmark_top(self) -> dict[str, list[dict]]:
        return top_by_powiat(self.landmarks(), self.lengths())

    def venues(self) -> list[dict]:
        try:
            return load_interim("wikidata_clubs")["venues"]
        except FileNotFoundError:
            return []

    def titles(self) -> dict[str, list[str]]:
        base = self._base_titles()
        extra = [r for rows in self.landmark_top().values() for r in rows] + self.venues()
        return {lang: sorted(set(base[lang]) | {r[f"{lang}wiki"] for r in extra if r.get(f"{lang}wiki")}) for lang in LANGS}

    def _base_titles(self) -> dict[str, list[str]]:
        if TITLES_FILE.exists():
            wanted = json.loads(TITLES_FILE.read_text(encoding="utf-8"))
            return {lang: sorted(set(wanted.get(lang) or []))[:MAX_TITLES] for lang in LANGS}
        wd = load_interim("wikidata")
        pool = {it["qid"]: it for rows in wd["classes"].values() for it in rows}
        pool.update(wd["items"])
        return {lang: sorted({it[f"{lang}wiki"] for it in pool.values() if it.get(f"{lang}wiki")})[:MAX_TITLES] for lang in LANGS}

    def _cached(self, lang: str) -> dict[str, tuple[dict, dict]]:
        out: dict[str, tuple[dict, dict]] = {}
        files = sorted(self.raw_dir.glob(f"q-{lang}-*.json"), key=lambda p: p.stat().st_mtime)
        for path in files:
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                continue
            records, moved = parse_reply(doc)
            for t, rec in records.items():
                out[t] = (rec, {t: moved[t]} if t in moved else {})
            self._files.add(path.name)
        return out

    def _download(self, url: str, rel: str) -> None:
        old, fetch_core.RETRIES = fetch_core.RETRIES, 1
        try:
            for attempt in range(RETRY_MAX + 1):
                try:
                    fetch_core.download(self.id, url, rel, timeout=60)
                    break
                except urllib.error.HTTPError as exc:
                    wait, code = retry_after(exc.headers), exc.code
                    exc.close()
                    if code not in RETRY_CODES or attempt == RETRY_MAX or wait > WAIT_LIMIT:
                        raise
                    print(f"    HTTP {code} from Wikipedia; waiting {wait} s (retry {attempt + 1} of {RETRY_MAX})", flush=True)
                    self._sleep(wait)
        finally:
            fetch_core.RETRIES = old
        reply = json.loads((self.raw_dir / rel).read_text(encoding="utf-8"))
        if "error" in reply:
            self.discard(rel)
            raise RuntimeError(f"wikipedia.org: {reply['error']}")

    def _request(self, lang: str, chunk: list[str]) -> None:
        url = api_url(lang, chunk)
        self._download(url, f"q-{lang}-{hashlib.sha1(url.encode()).hexdigest()[:10]}.json")

    def _request_lengths(self, chunk: list[str]) -> None:
        url = length_url(chunk)
        rel = f"q-len-pl-{hashlib.sha1(url.encode()).hexdigest()[:10]}.json"
        self._download(url, rel)

    def fetch_lengths(self) -> None:
        want = sorted({r["plwiki"] for r in self.landmarks() if r["tie"]})
        have = self.lengths()
        todo = [t for t in want if t not in have]
        chunks = batches(todo, LENGTH_BATCH)
        print(f"    landmark lengths: {len(want)} titles, {len(want) - len(todo)} cached, {len(chunks)} requests", flush=True)
        for n, chunk in enumerate(chunks):
            if n and not self.offline:
                self._sleep(PAUSE_SECONDS)
            self._request_lengths(chunk)

    def fetch(self, force: bool = False) -> None:
        self.fetch_lengths()
        for lang, titles in self.titles().items():
            known = {} if force else self._cached(lang)
            todo = [t for t in titles if t not in known]
            chunks = batches(todo)
            print(f"    {lang}: {len(titles)} titles, {len(titles) - len(todo)} cached, {len(chunks)} requests")
            for n, chunk in enumerate(chunks):
                if n and not self.offline:
                    self._sleep(PAUSE_SECONDS)
                self._request(lang, chunk)

    def process(self) -> dict:
        out: dict = {"vintage": f"Wikipedia, retrieved {time.strftime('%Y-%m-%d')}", "rule": RULE, "rule_pl": RULE_PL,
                     "redirects": {}, "leads": {}}
        for lang, titles in self.titles().items():
            cached = self._cached(lang)
            recs = {t: cached[t][0] for t in titles if t in cached}
            out[lang] = dict(sorted(recs.items()))
            out["redirects"][lang] = {t: cached[t][1][t] for t in sorted(recs) if t in cached[t][1]}
            out["leads"][lang] = {t: {"revid": r["revid"], "first_sentence": r["first_sentence"]}
                                  for t, r in sorted(recs.items()) if not r.get("missing") and r.get("revid") and r["first_sentence"]}
        lengths = self.lengths()
        out["lengths"] = {"pl": {t: n for t, n in sorted(lengths.items()) if t in {r["plwiki"] for r in self.landmarks()}}}
        for lang in LANGS:
            for t, lead in out["leads"][lang].items():
                if out[lang][t].get("length") is not None:
                    lead["length"] = out[lang][t]["length"]
        out["landmark_top"] = {pw: [r["qid"] for r in rows] for pw, rows in self.landmark_top().items()}
        out["landmark_rule"] = LANDMARK_TOP_RULE
        out["_files"] = sorted(self._files)
        return out
