from __future__ import annotations

import json
import re
import urllib.parse
from html import unescape

from ..core.geo import puwg92_to_lonlat
from ..core.source import Source, SourceInfo

PAGE_URL = "https://www.gov.pl/web/nauka/poznalismy-laureatow-ii-edycji-programu-inicjatywa-doskonalosci--uczelnia-badawcza"
PAGE_FILE = "idub_laureaci.html"
GEOCODER = "https://services.gugik.gov.pl/uug/"

UNIVERSITIES = [
    ("uw", "Uniwersytet Warszawski", "Uniwersytet Warszawski", "UW", "Warszawa, Krakowskie Przedmieście 26"),
    ("uj", "Uniwersytet Jagielloński w Krakowie", "Uniwersytet Jagielloński", "UJ", "Kraków, Gołębia 24"),
    ("pw", "Politechnika Warszawska", "Politechnika Warszawska", "PW", "Warszawa, Plac Politechniki 1"),
    ("agh", "Akademia Górniczo-Hutnicza im. Stanisława Staszica w Krakowie", "Akademia Górniczo-Hutnicza", "AGH",
     "Kraków, Mickiewicza 30"),
    ("pwr", "Politechnika Wrocławska", "Politechnika Wrocławska", "PWr", "Wrocław, Wyspiańskiego 27"),
    ("uam", "Uniwersytet im. Adama Mickiewicza w Poznaniu", "Uniwersytet im. Adama Mickiewicza", "UAM",
     "Poznań, Wieniawskiego 1"),
    ("ps", "Politechnika Śląska", "Politechnika Śląska", "PŚ", "Gliwice, Akademicka 2"),
    ("pg", "Politechnika Gdańska", "Politechnika Gdańska", "PG", "Gdańsk, Gabriela Narutowicza 11/12"),
    ("uwr", "Uniwersytet Wrocławski", "Uniwersytet Wrocławski", "UWr", "Wrocław, plac Uniwersytecki 1"),
    ("umb", "Uniwersytet Medyczny w Białymstoku", "Uniwersytet Medyczny w Białymstoku", "UMB", "Białystok, Kilińskiego 1"),
]


def _text(html: str) -> str:
    html = re.sub(r"(?s)<(script|style).*?</\1>", "", html)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html)).replace("\xa0", " ")).strip()


def parse_announcement(html: str) -> dict:
    text = _text(html)
    m = re.search(r"Laureatami II edycji[^:]*zostały:(.*?)Wartość dofinansowania", text)
    d = re.search(r"Powrót [^.]*?(\d{2})\.(\d{2})\.(\d{4})", text)
    if not m or not d:
        raise ValueError("laureate list or date not found in the announcement")
    names = [n.strip(" .") for n in m.group(1).split(",")]
    return {"date": f"{d.group(3)}-{d.group(2)}-{d.group(1)}", "names": [n for n in names if n]}


def parse_reply(reply: dict):
    hits = [h for h in (reply.get("results") or {}).values() if h.get("x") and h.get("y")]
    if not hits:
        return None
    h = max(hits, key=lambda r: float(r.get("accuracy") or 0))
    lon, lat = puwg92_to_lonlat(float(h["x"]), float(h["y"]))
    return round(lon, 5), round(lat, 5), round(float(h.get("accuracy") or 0), 3)


def queries(address: str) -> list[str]:
    m = re.match(r"(.*?)(\d+)(?:/\d+)?$", address)
    if not m:
        return [address]
    n = int(m.group(2))
    return [address] + [f"{m.group(1)}{k}" for d in (1, -1, 2, -2) if (k := n + d) >= 1]


class Idub(Source):
    info = SourceInfo(
        id="idub",
        title="Research universities (IDUB, second edition)",
        publisher="Ministry of Science and Higher Education (gov.pl); Head Office of Geodesy and Cartography (GUGiK)",
        homepage=PAGE_URL,
        license="Open data of the Polish public administration",
        description="The ministry's announcement of the result of the second 'Excellence Initiative - Research "
                    "University' competition (5 Nov 2026), with the ten laureates, and the GUGiK address-service "
                    "coordinates of their head offices.",
        used_for=["Wonders: research universities"],
    )

    def _geocode(self, uid: str, address: str, force: bool):
        files = []
        for k, text in enumerate(queries(address)):
            rel = f"geocode/{uid}_{k}.json"
            url = f"{GEOCODER}?{urllib.parse.urlencode({'request': 'GetAddress', 'address': text})}"
            files.append(rel)
            hit = parse_reply(json.loads(self.download(url, rel, force=force).read_text(encoding="utf-8")))
            if hit:
                return files, text, hit
        return files, None, None

    def fetch(self, force: bool = False) -> None:
        self.download(PAGE_URL, PAGE_FILE, force=force)
        for uid, _, _, _, address in UNIVERSITIES:
            self._geocode(uid, address, force)

    def process(self) -> dict:
        page = parse_announcement((self.raw_dir / PAGE_FILE).read_text(encoding="utf-8", errors="replace"))
        known = {u[1] for u in UNIVERSITIES}
        if set(page["names"]) != known or len(page["names"]) != len(UNIVERSITIES):
            raise ValueError(f"announcement names {sorted(set(page['names']) ^ known)} differ from the table")
        out, files = [], [PAGE_FILE]
        for uid, ministry_name, name, short, address in UNIVERSITIES:
            used, text, hit = self._geocode(uid, address, False)
            files += used
            out.append({"id": uid, "name": name, "ministry_name": ministry_name, "short": short, "address": address,
                        "query": text, "approx": None if text is None else text != address,
                        "lon": hit[0] if hit else None, "lat": hit[1] if hit else None,
                        "accuracy": hit[2] if hit else None})
        return {"vintage": f"IDUB II result announced {page['date']}; GUGiK address service",
                "announced": page["date"], "universities": out, "_files": files}
