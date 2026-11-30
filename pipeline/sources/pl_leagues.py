from __future__ import annotations

import json
import re
import time
import urllib.error
from html.parser import HTMLParser

from ..core import fetch as fetch_core
from ..core.source import Source, SourceInfo
from ..core.store import atomic_write_text

SEASON = "2026/27"
PAUSE = 2.0
FAILURES = "failures.json"
SPEEDWAY_TEAM = "https://ekstraliga.pl/se/druzyny/{id}/{year}/kadra"
BOT_MARKERS = ("cf-chl", "just a moment", "captcha", "attention required", "enable javascript", "access denied", "ddos-guard")

LEAGUES = [
    ("ekstraklasa", "Ekstraklasa", "football", "https://ekstraklasa.org/kluby/", "ekstraklasa.html"),
    ("plusliga", "PlusLiga", "volleyball", "https://www.plusliga.pl/teams/tour/53.html", "plusliga.html"),
    ("plk", "ORLEN Basket Liga", "basketball", "https://plk.pl/druzyny", "plk.html"),
    ("superliga", "ORLEN Superliga", "handball", "https://orlen-superliga.pl/kluby/", "superliga.html"),
    ("ekstraliga", "PGE Ekstraliga", "speedway", "https://ekstraliga.pl/", "speedway.html"),
    ("hokej", "TAURON Hokej Liga", "ice_hockey", "https://polskihokej.eu/terminarz?i_sezon=0&i_phase=&league_id=1&tab=tabela", "hockey.html"),
]

RULE = (
    "Clubs of the six top men's leagues for the season 2026/27, copied by name from the club list each league publishes (the town only "
    "where that page prints it). No statistics, tables, results or squads are read. A league whose page could not be read is listed "
    "under 'missing' and left out."
)
RULE_PL = (
    "Kluby sześciu najwyższych męskich lig w sezonie 2026/27, przepisane z nazwy z listy klubów, którą publikuje każda liga (miasto "
    "tylko tam, gdzie strona je podaje). Nie czytamy statystyk, tabel, wyników ani kadr. Liga, której strony nie udało się odczytać, "
    "jest w polu 'missing' i pominięta."
)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _town(address: str) -> str | None:
    parts = [p.strip() for p in address.split(",")]
    town = re.sub(r"^\d\d-\d{3}\s+", "", parts[-1]) if len(parts) > 1 else ""
    return town or None


class _PlusLiga(HTMLParser):
    def __init__(self):
        super().__init__()
        self.clubs: list[dict] = []
        self._box = self._h4 = self._addr = False
        self._name: list[str] = []
        self._address: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "article" and "team-box" in (dict(attrs).get("class") or "").split():
            self._box, self._name, self._address = True, [], []
            self.clubs.append({"name": "", "town": None})
        elif self._box and tag == "h4":
            self._h4 = True
        elif self._box and tag == "div" and self.clubs[-1]["name"] and not self._address and not self._addr:
            self._addr = True
        elif self._addr and tag in ("br", "a"):
            self._addr = False

    def handle_endtag(self, tag):
        if tag == "h4" and self._h4:
            self._h4 = False
            self.clubs[-1]["name"] = _clean("".join(self._name))
        elif tag == "article":
            self._box = self._addr = False

    def handle_data(self, data):
        if self._h4:
            self._name.append(data)
        elif self._addr:
            self._address.append(data)
            self.clubs[-1]["town"] = _town(_clean("".join(self._address)))


def parse_plusliga(page: str) -> list[dict]:
    p = _PlusLiga()
    p.feed(page)
    return [c for c in p.clubs if c["name"]]


def parse_ekstraklasa(page: str) -> list[dict]:
    chunks = re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', page)
    flight = "".join(json.loads(c) for c in chunks)
    at = flight.find('"clubs":[')
    if at < 0:
        return []
    clubs, _ = json.JSONDecoder().raw_decode(flight, at + len('"clubs":'))
    out = []
    for c in clubs:
        code = _clean(c.get("location_plus_code") or "")
        out.append({"name": _clean(c["title"]), "town": code.split(" ", 1)[1] if " " in code else None})
    return out


class _Links(HTMLParser):
    def __init__(self, href_re: str):
        super().__init__()
        self._re = re.compile(href_re)
        self._open: str | None = None
        self.found: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a":
            m = self._re.search(a.get("href") or "")
            self._open = m.group(1) if m else None
        elif tag == "img" and self._open and a.get("alt"):
            self.found.setdefault(self._open, _clean(a["alt"]))
            self._open = None

    def handle_endtag(self, tag):
        if tag == "a":
            self._open = None


def parse_plk(page: str) -> list[dict]:
    p = _Links(r"^/druzyny/(\d+)/[a-z0-9-]+$")
    p.feed(page)
    return [{"name": n, "town": None} for n in p.found.values()]


def parse_hokej(page: str) -> list[dict]:
    p = _Links(r"/club/(\d+)$")
    p.feed(page)
    return [{"name": n, "town": None} for n in p.found.values()]


class _H3(HTMLParser):
    def __init__(self):
        super().__init__()
        self.names: list[str] = []
        self._in = False
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        self._in, self._buf = tag == "h3", []

    def handle_endtag(self, tag):
        if tag == "h3" and self._in:
            self.names.append(_clean("".join(self._buf)))
        self._in = False

    def handle_data(self, data):
        if self._in:
            self._buf.append(data)


def parse_superliga(page: str) -> list[dict]:
    p = _H3()
    p.feed(page)
    return [{"name": n, "town": None} for n in p.names if n and "{{" not in n]


def speedway_teams(page: str) -> list[tuple[str, str]]:
    links = set(re.findall(r'href="/se/druzyny/(\d+)/(\d{4})/kadra"', page))
    newest = max((y for _, y in links), default=None)
    return sorted(((t, y) for t, y in links if y == newest), key=lambda t: int(t[0]))


def parse_speedway_team(page: str) -> str | None:
    m = re.search(r'<meta property="og:title" content="([^"]+)"', page)
    return _clean(m.group(1).replace("&amp;", "&")) if m else None


def blocked(page: str) -> bool:
    low = page.lower()
    return any(m in low for m in BOT_MARKERS)


PARSERS = {"ekstraklasa": parse_ekstraklasa, "plusliga": parse_plusliga, "plk": parse_plk, "superliga": parse_superliga, "hokej": parse_hokej}


class PlLeagues(Source):
    info = SourceInfo(
        id="pl_leagues",
        title="Clubs of the six top men's leagues, 2026/27",
        publisher="Ekstraklasa, PlusLiga, PLK, ORLEN Superliga, PGE Ekstraliga, PZHL",
        homepage="https://ekstraklasa.org/kluby/",
        license="Facts (club names) read from the leagues' public club lists; no database content is reused",
        description="The names of the clubs in the top men's league of football, volleyball, basketball, handball, speedway and "
                    "ice hockey in the season 2026/27, and the town where the league's club list prints it.",
        used_for=["Places: league of a club"],
    )

    def _pause(self, rel_path: str, last: list[float]) -> None:
        if not (self.raw_dir / rel_path).exists() and (wait := last[0] + PAUSE - time.monotonic()) > 0:
            time.sleep(wait)

    def fetch(self, force: bool = False) -> None:
        failures: dict[str, str] = {}
        last = [0.0]

        def get(url: str, rel: str) -> str:
            self._pause(rel, last)
            try:
                return self.download(url, rel, force=force).read_text(encoding="utf-8", errors="replace")
            finally:
                last[0] = time.monotonic()

        for lid, _name, _sport, url, rel in LEAGUES:
            try:
                page = get(url, rel)
                if lid == "ekstraliga":
                    for tid, year in speedway_teams(page):
                        get(SPEEDWAY_TEAM.format(id=tid, year=year), f"speedway_team_{tid}.html")
            except (urllib.error.URLError, OSError) as exc:
                failures[lid] = f"the page could not be downloaded ({exc})"
                print(f"    ! {lid}: {exc}")
        atomic_write_text(self.raw_dir / FAILURES, json.dumps(failures, indent=2, sort_keys=True))

    def _clubs(self, lid: str, rel: str) -> tuple[list[dict], str | None, str | None]:
        page = (self.raw_dir / rel).read_text(encoding="utf-8", errors="replace")
        note = None
        if lid == "ekstraliga":
            teams = speedway_teams(page)
            names = [parse_speedway_team((self.raw_dir / f"speedway_team_{tid}.html").read_text(encoding="utf-8", errors="replace"))
                     for tid, _ in teams]
            clubs = [{"name": n, "town": None} for n in names if n]
            years = sorted({y for _, y in teams})
            note = f"Speedway is a calendar-year league: the club list on the page is the season {', '.join(years)}."
        else:
            clubs = PARSERS[lid](page)
            if lid == "superliga" and (m := re.search(r"[Kk]luby sezon (\d{4}/\d{4})", page)):
                if m.group(1) != "2026/2027":
                    note = f"The page heading still reads 'sezon {m.group(1)}'."
        if not clubs:
            return [], ("a challenge page was served instead of the club list" if blocked(page)
                        else "the page holds no club names (a shell that needs JavaScript, or a changed layout)"), None
        return clubs, None, note

    def process(self) -> dict:
        manifest = fetch_core.read_manifest(self.id)
        try:
            failed = json.loads((self.raw_dir / FAILURES).read_text(encoding="utf-8"))
        except FileNotFoundError:
            failed = {}
        leagues, missing, files = [], [], []
        for lid, name, sport, url, rel in LEAGUES:
            if lid in failed:
                missing.append({"id": lid, "reason": failed[lid]})
                continue
            clubs, reason, note = self._clubs(lid, rel)
            if reason:
                missing.append({"id": lid, "reason": reason})
                continue
            seen, unique = set(), []
            for c in clubs:
                if c["name"] not in seen:
                    seen.add(c["name"])
                    unique.append(c)
            entry = {"id": lid, "name": name, "sport": sport, "season": SEASON, "url": url,
                     "retrieved": manifest[rel]["retrieved"], "clubs": unique}
            if note:
                entry["note"] = note
            leagues.append(entry)
            files.append(rel)
            if lid == "ekstraliga":
                files += sorted(p.name for p in self.raw_dir.glob("speedway_team_*.html"))
        return {"vintage": f"club lists of the season {SEASON}", "leagues": leagues, "missing": missing,
                "rule": RULE, "rule_pl": RULE_PL, "_files": files}
