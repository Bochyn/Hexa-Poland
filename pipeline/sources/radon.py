from __future__ import annotations

import json
import re
import urllib.parse

from ..core.geo import puwg92_to_lonlat
from ..core.source import Source, SourceInfo

INSTITUTIONS = "https://radon.nauka.gov.pl/opendata/polon/institutions"
GEOCODER = "https://services.gugik.gov.pl/uug/"
PAGE = 100
MAX_PAGES = 20

SPECIAL = ("Muzycz", "Medyczn", "Filmow", "Policji", "Marynarki", "Sztuk", "Teatraln", "Wychowania Fizycznego", "Morsk",
           "Wojsk", "Lotnicz", "Artystycz", "Pożarnicz", "Obrony", "Straży", "Pedagogiki Specjalnej", "Muzyczn")

RULE = (
    "RAD-on has no enrolment, so the city's main university is chosen by a rule, not measured: among its active public "
    "universities (RAD-on kind 'Uczelnia publiczna', status 'Działająca') a general university ('Uniwersytet' without a "
    "subject word such as economic, agricultural or medical) comes first, then a technical university ('Politechnika', "
    "'Akademia Górniczo-Hutnicza'), then a subject university (economic, agricultural, pedagogical, maritime), then any "
    "other non-specialised school, then specialised ones (music, art, medicine, uniformed); the oldest of the same class "
    "wins. The head-office address is geocoded with the GUGiK address service: exact number first, then the first "
    "number of a range, then a house up to 2 numbers away (flagged `approx`); no hit means no coordinates. Separately, `academic` "
    "lists every active institution of RAD-on university type 'akademicka' (not the vocational 'zawodowa'), of any ownership, "
    "by the city of its head office."
)


def is_candidate(inst: dict) -> bool:
    return inst.get("iKindName") == "Uczelnia publiczna" and inst.get("status") == "Działająca" and bool(inst.get("city"))


SUBJECT = ("Ekonomiczn", "Przyrodnicz", "Rolnicz", "Pedagogicz", "Technologiczn", "Morski", "Komisji Edukacji", "Humanistyczn")


def rank_key(inst: dict) -> tuple:
    name = inst.get("name") or ""
    if any(s in name for s in SPECIAL):
        cls = 4
    elif name.startswith("Politechnika") or "Górniczo-Hutnicza" in name:
        cls = 1
    elif name.startswith("Uniwersytet"):
        cls = 2 if any(s in name for s in SUBJECT) else 0
    else:
        cls = 3
    return cls, inst.get("iStartDT") or "9999", name


def is_academic(inst: dict) -> bool:
    return inst.get("uTypeName") == "akademicka" and inst.get("status") == "Działająca" and bool(inst.get("city"))


def academic_by_city(institutions: list[dict]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for i in institutions:
        if is_academic(i):
            out.setdefault(i["city"], []).append(i["name"])
    return {city: sorted(names) for city, names in sorted(out.items())}


def best_by_city(institutions: list[dict]) -> dict[str, dict]:
    groups: dict[str, list[dict]] = {}
    for i in institutions:
        if is_candidate(i):
            groups.setdefault(i["city"], []).append(i)
    return {city: {**min(rows, key=rank_key), "candidates": len(rows)} for city, rows in groups.items()}


def queries(inst: dict) -> list[str]:
    city, street, no = inst["city"], (inst.get("street") or "").strip(), (inst.get("bNumber") or "").replace(" ", "")
    plain = street[4:] if street.lower().startswith("ul. ") else street
    out = [f"{city}, {plain} {no}".strip()]
    if plain != street:
        out.append(f"{city}, {street} {no}".strip())
    return out


def nearby(inst: dict) -> list[str]:
    street, no = (inst.get("street") or "").strip(), (inst.get("bNumber") or "").replace(" ", "")
    plain = street[4:] if street.lower().startswith("ul. ") else street
    m = re.match(r"\d+", no)
    if not m:
        return []
    n = int(m.group())
    nums = ([n] if no != str(n) else []) + [k for d in (1, -1, 2, -2) if (k := n + d) >= 1]
    return [f"{inst['city']}, {plain} {k}" for k in nums]


def parse_reply(reply: dict):
    hits = [h for h in (reply.get("results") or {}).values() if h.get("x") and h.get("y")]
    if not hits:
        return None
    h = max(hits, key=lambda r: float(r.get("accuracy") or 0))
    lon, lat = puwg92_to_lonlat(float(h["x"]), float(h["y"]))
    return round(lon, 5), round(lat, 5), round(float(h.get("accuracy") or 0), 3), h.get("teryt")


def safe_name(value) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]", "_", str(value))
    return name.replace("..", "_.") or "_"


class Radon(Source):
    info = SourceInfo(
        id="radon",
        title="RAD-on institutions (POL-on) and the GUGiK address geocoder",
        publisher="Ministry of Science and Higher Education (OPI PIB, RAD-on); Head Office of Geodesy and Cartography (GUGiK)",
        homepage="https://radon.nauka.gov.pl/",
        license="Open data of the Polish public administration (RAD-on terms not published; GUGiK services free)",
        description="Active public universities with their head-office addresses, and the coordinates of each city's main "
                    "one from the GUGiK address service (EPSG:2180).",
        used_for=["Campus district sites"],
    )

    def _page(self, n: int, token: str | None, force: bool):
        q = {"resultNumbers": PAGE, **({"token": token} if token else {})}
        path = self.download(f"{INSTITUTIONS}?{urllib.parse.urlencode(q)}", f"institutions/page{n:02d}.json", force=force)
        return json.loads(path.read_text(encoding="utf-8"))

    def _institutions(self, force=False) -> tuple[list[dict], list[str]]:
        rows, files, token = [], [], None
        for n in range(MAX_PAGES):
            page = self._page(n, token, force)
            files.append(f"institutions/page{n:02d}.json")
            rows += page["results"]
            token = page["pagination"].get("token")
            if len(page["results"]) < PAGE or len(rows) >= page["pagination"].get("maxCount", 0) or not token:
                break
        return rows, files

    def _geocode(self, inst: dict, force: bool):
        rel = None
        for k, text in enumerate([*queries(inst), *nearby(inst)]):
            rel = f"geocode/{safe_name(inst['institutionUuid'])}_{k}.json"
            url = f"{GEOCODER}?{urllib.parse.urlencode({'request': 'GetAddress', 'address': text})}"
            hit = parse_reply(json.loads(self.download(url, rel, force=force).read_text(encoding="utf-8")))
            if hit:
                return rel, text, hit, k >= len(queries(inst))
        return rel, None, None, False

    def fetch(self, force=False):
        rows, _ = self._institutions(force)
        for inst in best_by_city(rows).values():
            self._geocode(inst, force)

    def process(self):
        rows, files = self._institutions()
        out = {}
        for city, inst in sorted(best_by_city(rows).items()):
            rel, text, hit, approx = self._geocode(inst, False)
            files.append(rel)
            lon, lat, acc, teryt = hit or (None, None, None, None)
            out[city] = {
                "name": inst["name"], "city": city, "street": inst.get("street"), "number": inst.get("bNumber"),
                "postal": inst.get("postalCd"), "started": inst.get("iStartDT"), "type": inst.get("uTypeName"), "candidates": inst["candidates"],
                "query": text, "approx": approx if hit else None, "lon": lon, "lat": lat, "accuracy": acc, "teryt": teryt,
            }
        return {
            "vintage": f"RAD-on POL-on institutions ({len(rows)} records); GUGiK address geocoder",
            "_files": files, "rule": RULE, "institutions_total": len(rows),
            "public_active": sum(is_candidate(i) for i in rows), "universities": out,
            "academic": academic_by_city(rows),
        }
