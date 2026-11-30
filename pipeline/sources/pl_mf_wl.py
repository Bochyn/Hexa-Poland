from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import urllib.error
import urllib.parse
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from ..core import fetch as fetch_core
from ..core.source import Source, SourceInfo
from ..core.store import atomic_write_text, load_interim
from .idub import GEOCODER

API = "https://wl-api.mf.gov.pl/api/search/nips"
DOC_PAGE = "https://www.gov.pl/web/kas/api-wykazu-podatnikow-vat"
PAGES = {"api_wykaz.html": DOC_PAGE}
DATE_PARAM = "2026-11-27"
BATCH_SIZE = 30
LIMIT_PER_DAY = 100
USABLE_PER_DAY = 95
RETRY_ATTEMPTS = 3
SEED_DATE, SEED_USED = "2026-11-28", 11
QUOTA_FILE = "quota.json"
LIMIT_STATUSES = (403, 429)

RULES = [
    "Source: the Ministry of Finance VAT taxpayer register (API Wykazu podatników VAT, search by NIP). The register "
    "answers at most 100 search requests a day of at most 30 NIPs; this source books only 95 of them a day (a safety "
    "margin for retries it cannot see) and counts a request that failed after retries as 3; the batches are fetched "
    "over several days.",
    "NIPs come from pl_mf_cit (CIT taxpayers above EUR 50 million). Rows with person_name = true are never sent. "
    "Invalid NIPs (failed checksum) and repeated NIPs are dropped. Order: tax_due > 0 first, descending by tax_due, "
    "then the others; ties by NIP. Batches are 30 NIPs in that order, the batch number is the file name, so a rerun "
    "continues where the cache ends. Results are as of the fixed query date " + DATE_PARAM + ".",
    "Address: residenceAddress (the seat of a company) when present, else workingAddress (the place of business); "
    "address_kind says which one. A NIP the register does not know is listed in not_found.",
    "TERYT mapping, step 1 (name): the address is split into postal code and the place after it, the register's "
    "post town. If that name matches exactly one town of pl_towns (and the address does not name another locality in "
    "front of the street), the town's powiat and gmina are taken (method 'name'). An ambiguous name never resolves "
    "by name. Limit: a village whose post town is a town of the same name only is placed in that town.",
    "Step 2 (geocoder): the other addresses are looked up one at a time in the GUGiK address service (the same one "
    "as the IDUB source); the gmina of the hit with the address's postal code is taken (method 'geocoder'; a reply that disagrees on the gmina stays unresolved). Unresolved addresses "
    "have null codes and a reason.",
    "Step 3 (rules added after the first run; counts are in the entities' methods): an address without a Polish "
    "postal code whose last part is not a Polish town is a seat outside Poland and stays out (reason 'seat outside "
    "Poland'). An address the geocoder has no address point for is looked up again by the place alone; when every "
    "place of that name in the GUGiK service lies in one gmina, that gmina is taken (method 'geocoder_place'); a "
    "name found in several gminas stays unplaced.",
]


def warsaw_today() -> str:
    return datetime.now(ZoneInfo("Europe/Warsaw")).date().isoformat()


def read_quota(path: Path, today: str) -> dict:
    if path.exists():
        q = json.loads(path.read_text())
        if q.get("date") == today:
            return {"date": today, "used": int(q["used"])}
        return {"date": today, "used": 0}
    return {"date": today, "used": SEED_USED if today == SEED_DATE else 0}


def write_quota(path: Path, q: dict) -> None:
    atomic_write_text(path, json.dumps(q))


def requests_left(q: dict) -> int:
    return max(0, USABLE_PER_DAY - q["used"])


def nip_valid(nip: str) -> bool:
    if not re.fullmatch(r"\d{10}", nip):
        return False
    s = sum(int(c) * w for c, w in zip(nip, (6, 5, 7, 2, 3, 4, 5, 6, 7))) % 11
    return s != 10 and s == int(nip[9])


def ordered_nips(taxpayers: list[dict]) -> list[str]:
    rows = [t for t in taxpayers if not t.get("person_name") and nip_valid(t["nip"])]
    rows.sort(key=lambda t: (not (t.get("tax_due") or 0) > 0, -(t.get("tax_due") or 0), t["nip"]))
    out, seen = [], set()
    for t in rows:
        if t["nip"] not in seen:
            seen.add(t["nip"])
            out.append(t["nip"])
    return out


def batches(nips: list[str]) -> list[list[str]]:
    return [nips[i:i + BATCH_SIZE] for i in range(0, len(nips), BATCH_SIZE)]


def batch_file(i: int) -> str:
    return f"batches/{i:04d}.json"


def batch_url(nips: list[str]) -> str:
    return f"{API}/{','.join(nips)}?{urllib.parse.urlencode({'date': DATE_PARAM})}"


_POSTAL = re.compile(r"\b\d{2}-\d{3}\b")
_STREET = re.compile(r"^(?:ul|al|pl|os|aleja|plac|osiedle|rondo|skwer|bulwar)\b\.?", re.I)


def parse_address(text: str | None) -> dict | None:
    if not text:
        return None
    ms = list(_POSTAL.finditer(text))
    if not ms:
        return None
    m = ms[-1]
    city = text[m.end():].strip(" ,")
    head = text[:m.start()].strip(" ,")
    if not city:
        return None
    first = head.split(",")[0].strip() if "," in head else ""
    locality = None
    if first and not re.search(r"\d", first) and not _STREET.match(first) and norm(first) != norm(city):
        locality = first
    return {"postal": m.group(0), "city": city, "locality": locality, "head": head}


def norm(name: str) -> str:
    name = unicodedata.normalize("NFC", name).casefold()
    return re.sub(r"\s+", " ", re.sub(r"\s*-\s*", "-", name)).strip()


def town_index(towns: list[dict]) -> dict[str, list[dict]]:
    idx: dict[str, list[dict]] = {}
    for t in towns:
        idx.setdefault(norm(t["name"]), []).append(t)
    return idx


def match_town(addr: dict, idx: dict[str, list[dict]]) -> dict | None:
    if addr["locality"]:
        return None
    hits = idx.get(norm(addr["city"]), [])
    return hits[0] if len(hits) == 1 else None


def geocode_query(addr: dict) -> str:
    head = re.sub(r"\s+(?:B/N|BN|-)$", "", addr["head"], flags=re.I)
    head = re.sub(r"(\d+[A-Za-z]?)\s*/\s*\S+", r"\1", head)
    first = head.split(",")[0].strip()
    if "," in head and not re.search(r"\d", first) and not _STREET.match(first):
        return head
    if norm(head).startswith(norm(addr["city"])):
        return head
    return f"{addr['city']}, {head}" if head else addr["city"]


def pick_teryt(reply, postal: str) -> tuple[str | None, str | None]:
    hits = [h for h in ((reply or {}).get("results") or {}).values() if h.get("teryt")]
    if not hits:
        return None, "geocoder found no point"
    same = [h for h in hits if h.get("code") == postal]
    pool = same or hits
    codes = {h["teryt"] for h in pool}
    if len(codes) == 1:
        return codes.pop(), None
    return None, "geocoder hits are in several gminas" if not same else "geocoder hits with the postal code are in several gminas"


def locality_query(addr: dict) -> str:
    return addr["locality"] or addr["city"]


def pick_locality(reply, name: str) -> tuple[str | None, str | None]:
    hits = [h for h in ((reply or {}).get("results") or {}).values()
            if h.get("teryt") and norm(h.get("city") or "") == norm(name)]
    if not hits:
        return None, "geocoder found no point"
    codes = {h["teryt"] for h in hits}
    if len(codes) == 1:
        return codes.pop(), None
    return None, "place name exists in several gminas"


def foreign_seat(text: str | None, idx: dict[str, list[dict]]) -> bool:
    if not text or _POSTAL.search(text):
        return False
    last = " ".join(w for w in text.rsplit(",", 1)[-1].split() if not re.search(r"\d", w) and w != "-")
    return norm(last) not in idx


def needs_place_query(reply) -> bool:
    return reply is not None and not (reply.get("results") if isinstance(reply, dict) else None)


def geocode_file(query: str) -> str:
    return f"geocode/{hashlib.sha1(query.encode()).hexdigest()[:16]}.json"


def geocode_url(query: str) -> str:
    return f"{GEOCODER}?{urllib.parse.urlencode({'request': 'GetAddress', 'address': query})}"


def seat_address(subject: dict) -> tuple[str | None, str | None]:
    for key, kind in (("residenceAddress", "residence"), ("workingAddress", "working")):
        if subject.get(key):
            return subject[key], kind
    return None, None


def _cached(source: Source, rel: str) -> dict | None:
    p = source.raw_dir / rel
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return {}


def _subjects(reply: dict) -> list[dict]:
    entries = ((reply or {}).get("result") or {}).get("entries") or []
    return [s for e in entries for s in e.get("subjects") or []]


class PlMfWl(Source):
    info = SourceInfo(
        id="pl_mf_wl",
        title="VAT taxpayer register (white list): registered seats of CIT taxpayers",
        publisher="Ministerstwo Finansów (MF), Krajowa Administracja Skarbowa; GUGiK address service for geocoding",
        homepage=DOC_PAGE,
        license="Public sector information, reuse free of charge; cite MF as the source and say that the data was processed",
        description="Registered seat of each large CIT taxpayer (state of 27 November 2026) from the Ministry of "
        "Finance VAT taxpayer register, placed in a powiat and gmina by place name or by the GUGiK address service.",
        used_for=["Powiat panel: the registered seats of the largest CIT taxpayers"],
        attribution="Source: Ministerstwo Finansów (MF), Wykaz podatników VAT (API), state of 27 November 2026; "
        "addresses placed with the GUGiK address service. Processed by Hexa Poland.",
    )

    def _taxpayers(self) -> list[dict]:
        return load_interim("pl_mf_cit")["taxpayers"]

    def _state(self) -> tuple[list[list[str]], Path]:
        return batches(ordered_nips(self._taxpayers())), self.raw_dir / QUOTA_FILE

    def fetch(self, force: bool = False) -> None:
        if self.offline:
            return
        for rel, url in PAGES.items():
            self.download(url, rel, force=force)
        bs, qpath = self._state()
        quota = read_quota(qpath, warsaw_today())
        done = 0
        for i, nips in enumerate(bs):
            rel = batch_file(i)
            if (_cached(self, rel) or {}).get("result"):
                done += 1
                continue
            today = warsaw_today()
            if quota["date"] != today:
                quota = read_quota(qpath, today)
            if requests_left(quota) == 0:
                break
            existed = (self.raw_dir / rel).exists()
            quota["used"] += 1
            write_quota(qpath, quota)
            try:
                self.download(batch_url(nips), rel, force=force or existed)
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", "replace")[:300]
                exc.close()
                if exc.code in LIMIT_STATUSES or re.search(r"limit", body, re.I):
                    quota["used"] = LIMIT_PER_DAY
                    write_quota(qpath, quota)
                    if not existed:
                        self.discard(rel)
                    print(f"    the register answered HTTP {exc.code} ({body!r}): daily limit reached, stopping")
                    break
                self._book_retries(quota, qpath)
                raise
            except Exception:
                self._book_retries(quota, qpath)
                raise
            reply = _cached(self, rel)
            if not (reply or {}).get("result"):
                if not existed:
                    self.discard(rel)
                msg = json.dumps(reply, ensure_ascii=False)[:300]
                if re.search(r"limit", msg, re.I):
                    quota["used"] = LIMIT_PER_DAY
                    write_quota(qpath, quota)
                    print(f"    the register reported a limit ({msg}), stopping")
                    break
                raise ValueError(f"pl_mf_wl: batch {i} has no result: {msg}")
            done += 1
        print(f"    pl_mf_wl: {done} of {len(bs)} batches done, {len(bs) - done} remain, "
              f"{requests_left(quota)} requests left today ({quota['date']})")
        self._geocode_pending()

    @staticmethod
    def _book_retries(quota: dict, qpath: Path) -> None:
        quota["used"] = min(LIMIT_PER_DAY, quota["used"] + RETRY_ATTEMPTS - 1)
        write_quota(qpath, quota)

    def _subjects_by_nip(self) -> dict[str, dict]:
        bs, _ = self._state()
        out: dict[str, dict] = {}
        for i in range(len(bs)):
            for s in _subjects(_cached(self, batch_file(i))):
                if s.get("nip"):
                    out[s["nip"]] = s
        return out

    def _geocode_pending(self) -> None:
        idx = town_index(load_interim("pl_towns")["towns"])
        todo = []
        for s in self._subjects_by_nip().values():
            addr = parse_address(seat_address(s)[0])
            if addr and not match_town(addr, idx):
                todo.append(geocode_query(addr))
        todo = [q for q in dict.fromkeys(todo) if not (self.raw_dir / geocode_file(q)).exists()]
        self._geocode(todo)
        todo = []
        for s in self._subjects_by_nip().values():
            addr = parse_address(seat_address(s)[0])
            if addr and not match_town(addr, idx) and needs_place_query(_cached(self, geocode_file(geocode_query(addr)))):
                todo.append(locality_query(addr))
        self._geocode([q for q in dict.fromkeys(todo) if not (self.raw_dir / geocode_file(q)).exists()])

    def _geocode(self, todo: list[str]) -> None:
        if todo:
            print(f"    pl_mf_wl: geocoding {len(todo)} addresses, one at a time")
        for q in todo:
            try:
                self.download(geocode_url(q), geocode_file(q))
            except (urllib.error.URLError, OSError, ValueError) as exc:
                print(f"      geocoder failed for one address ({exc}), skipped")

    def process(self) -> dict:
        taxpayers = {t["nip"]: t for t in self._taxpayers()}
        bs, qpath = self._state()
        idx = idx_towns = town_index(load_interim("pl_towns")["towns"])
        gmina6 = {c["geoid"][:6]: c for c in load_interim("pl_prg")["counties"]}
        entities, not_found, files = {}, [], []
        batches_done = 0
        geocode_pending = 0
        for i, nips in enumerate(bs):
            reply = _cached(self, batch_file(i))
            if not reply:
                continue
            batches_done += 1
            files.append(batch_file(i))
            got = {s["nip"]: s for s in _subjects(reply) if s.get("nip")}
            not_found += [n for n in nips if n not in got]
            for nip, s in got.items():
                address, kind = seat_address(s)
                e = {"name": s.get("name"), "tax_due": taxpayers.get(nip, {}).get("tax_due"),
                     "status_vat": s.get("statusVat"), "krs": s.get("krs"), "regon": s.get("regon"),
                     "address": address, "address_kind": kind,
                     "teryt_powiat": None, "teryt_gmina": None, "method": None, "reason": None}
                addr = parse_address(address)
                if not addr:
                    e["reason"] = ("no address" if not address else
                                   "seat outside Poland" if foreign_seat(address, idx_towns) else
                                   "no postal code in the address")
                elif (town := match_town(addr, idx)):
                    e.update(teryt_powiat=town["powiat"], teryt_gmina=town["gmina"], method="name")
                else:
                    rel = geocode_file(geocode_query(addr))
                    reply_g = _cached(self, rel)
                    if reply_g is None:
                        geocode_pending += 1
                        continue
                    else:
                        files.append(rel)
                        t6, reason = pick_teryt(reply_g, addr["postal"])
                        method = "geocoder"
                        if not t6 and needs_place_query(reply_g):
                            rel_p = geocode_file(locality_query(addr))
                            reply_p = _cached(self, rel_p)
                            if reply_p is None:
                                geocode_pending += 1
                                continue
                            files.append(rel_p)
                            t6, reason = pick_locality(reply_p, locality_query(addr))
                            method = "geocoder_place"
                        g = gmina6.get(t6) if t6 else None
                        if t6 and not g:
                            reason = f"geocoded gmina {t6} is not in pl_prg"
                        if g:
                            e.update(teryt_powiat=g["powiat"], teryt_gmina=g["geoid"], method=method)
                        else:
                            e["reason"] = reason
                entities[nip] = e
        nips_total = sum(len(b) for b in bs)
        left = requests_left(read_quota(qpath, warsaw_today()))
        return {
            "vintage": f"MF VAT taxpayer register, query date {DATE_PARAM}",
            "rules": RULES,
            "date_param": DATE_PARAM,
            "progress": {
                "batches_total": len(bs), "batches_done": batches_done,
                "nips_total": nips_total, "nips_done": sum(len(b) for i, b in enumerate(bs) if _cached(self, batch_file(i))) - geocode_pending,
                "geocode_pending": geocode_pending,
                "requests_left_today": left, "remaining_order": "tax_due desc, positive first",
            },
            "entities": entities,
            "not_found": not_found,
            "_files": sorted(set(files)),
        }
