from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
from datetime import date
from pathlib import Path

from ..core import fetch as fetch_core
from ..core.paths import WEB_DATA
from ..core.source import SourceInfo
from .pl_cit_logos import P_END, P_LOGO, P_SITE, PlCitLogos, commons_url, fold, normalize_site, parse_commons, related_to_name, tokens

WD_API = "https://www.wikidata.org/w/api.php"
MANUAL = Path(__file__).with_name("pl_club_logos_manual.json")
ENTITY_BATCH = 50
MAX_SITES = 2
COMMONS_INFO_PAUSE = 4.0
NAME_WORD = 3

RULE_TEXTS = {
    "sources": (
        "Logos are looked up only for the clubs listed in the Places tab of a powiat, in this order: (a) Wikidata and Wikimedia Commons, "
        "(b) the club's own website. The first source that gives a usable file wins. The pages of the leagues are not used.",
        "Logotypy są szukane wyłącznie dla klubów z zakładki Miejsca powiatu, w tej kolejności: (a) Wikidata i Wikimedia Commons, "
        "(b) własna strona internetowa klubu. Wygrywa pierwsze źródło, które daje użyteczny plik. Strony lig nie są używane."),
    "matching": (
        "A club is its Wikidata item (the one the list of clubs is built from); nothing is matched by name. The logo is the item's logo "
        "image (P154) without an end date and not of deprecated rank; the licence and the author are read from the Commons file "
        "description. The club's website is the item's official website (P856), not of deprecated rank and without an end date; at "
        "most two are tried.",
        "Klub to jego element Wikidata (ten, z którego powstaje lista klubów); nic nie jest dopasowywane po nazwie. Logo to obraz logo "
        "elementu (P154) bez daty zakończenia i nie o randze „przestarzałe”; licencja i autor pochodzą z opisu pliku w Commons. Stroną "
        "klubu jest oficjalna strona elementu (P856), nie o randze „przestarzałe” i bez daty zakończenia; sprawdzane są najwyżej dwie."),
    "site": (
        "A logo from a website is kept only when the site is the club's own. It is when the address of the site or the name of the logo "
        "file holds a word of the club's name, or when the title of the home page holds every word of that name (words of three letters "
        "or more). An address in Wikidata that now belongs to someone else fails this and gives no logo.",
        "Logo ze strony internetowej zostaje tylko wtedy, gdy strona należy do klubu. Należy, gdy adres strony albo nazwa pliku logo "
        "zawiera słowo z nazwy klubu albo gdy tytuł strony głównej zawiera każde słowo tej nazwy (słowa od trzech liter). Adres "
        "z Wikidata, który dziś należy do kogoś innego, nie spełnia tego warunku i nie daje logo."),
    "manual": (
        "A short list kept by hand names the logo of some clubs: the file on the club's own website when its home page shows several "
        "marks, or a file of Wikimedia Commons that the club's article on Polish Wikipedia shows as its crest. It also refuses the "
        "logo of a club when the file found shows something else (a sponsor, a league, another club, a photograph). Such a logo is "
        "marked as chosen by hand. The list bypasses no other rule: the site has to be the club's own by the rule above, a named file "
        "has to be one the home page of that site itself refers to, a Commons file needs its licence, and robots.txt, bot protection "
        "and the processing apply.",
        "Krótka lista prowadzona ręcznie wskazuje logo niektórych klubów: plik na własnej stronie klubu, gdy jej strona główna "
        "pokazuje kilka znaków, albo plik z Wikimedia Commons, który artykuł klubu w polskiej Wikipedii pokazuje jako herb. Odrzuca "
        "też logo klubu, gdy znaleziony plik pokazuje coś innego (sponsora, ligę, inny klub, zdjęcie). Takie logo jest oznaczone jako "
        "wybrane ręcznie. Lista nie omija żadnej innej zasady: strona musi należeć do klubu według zasady powyżej, wskazany plik musi "
        "być tym, do którego odwołuje się sama strona główna, plik z Commons musi mieć licencję, a robots.txt, ochrona przed botami "
        "i przetwarzanie obowiązują."),
    "skips": (
        "A website is read only when its robots.txt allows it. A site that answers with a bot challenge or an access refusal "
        "(HTTP 403, 429, 503), that cannot be reached over https, or whose home page names no logo, gives no logo: the club keeps its "
        "name only. The client always introduces itself with its own name. A refusal from a website is remembered and not asked again. "
        "An image that is byte-identical on the sites of unrelated clubs (a generic icon) is dropped.",
        "Strona jest czytana tylko wtedy, gdy pozwala na to jej robots.txt. Serwis, który odpowiada ochroną przed botami albo odmową "
        "dostępu (HTTP 403, 429, 503), który nie działa przez https albo którego strona główna nie wskazuje logo, nie daje logo: klub "
        "zostaje tylko z nazwą. Klient zawsze przedstawia się własną nazwą. Odmowa ze strony klubu jest zapamiętywana i nie jest "
        "powtarzana. Obraz identyczny bajt w bajt na stronach niezwiązanych klubów (ogólna ikona) jest odrzucany."),
}


def entities_url(qids: list[str]) -> str:
    q = {"action": "wbgetentities", "format": "json", "formatversion": "2", "props": "claims", "ids": "|".join(qids)}
    return f"{WD_API}?{urllib.parse.urlencode(q)}"


def _statements(entity: dict, prop: str) -> list[tuple[bool, object]]:
    out = []
    for c in (entity.get("claims") or {}).get(prop) or []:
        value = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if value is None or c.get("rank") == "deprecated" or P_END in (c.get("qualifiers") or {}):
            continue
        out.append((c.get("rank") != "preferred", value))
    return out


def item_logos(entity: dict) -> list[str]:
    rows = [(rank, not v.lower().endswith(".svg"), v) for rank, v in _statements(entity, P_LOGO) if isinstance(v, str)]
    return [v for _, _, v in sorted(rows)]


def item_sites(entity: dict) -> list[str]:
    rows = [(rank, len(v), v) for rank, v in _statements(entity, P_SITE) if isinstance(v, str) and re.match(r"^https?://", v)]
    return list(dict.fromkeys(v for _, _, v in sorted(rows)))


def page_title(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


def title_names(html: str, name: str | None) -> bool:
    words = {t for t in tokens(name or "") if len(t) >= NAME_WORD and not t.isdigit()}
    return bool(words) and words <= set(tokens(fold(page_title(html))))


def read_manual(doc: dict, codes) -> dict:
    out: dict = {"choices": {}, "rejections": {}}
    seen: set[str] = set()

    def need(ok, what: str, row) -> None:
        if not ok:
            raise ValueError(f"manual list: {what}: {row}")

    def public(address) -> bool:
        return isinstance(address, str) and address.startswith("https://") and bool(normalize_site(address))

    for kind in ("choices", "rejections"):
        for row in doc.get(kind) or []:
            qid = row.get("qid")
            need(isinstance(qid, str) and re.fullmatch(r"Q\d+", qid) and qid not in seen, "a row needs a unique Wikidata id", row)
            if kind == "choices":
                need(("site" in row) != ("commons" in row), "a choice names a site or a Commons file, not both", row)
                need("commons" in row or public(row["site"]), "site must be a public https address", row)
                need("commons" not in row or (isinstance(row["commons"], str) and row["commons"].strip() and "logo" not in row),
                     "commons is a file name, and has no logo beside it", row)
                need("logo" not in row or public(row["logo"]), "logo must be a public https address", row)
                need(isinstance(row.get("why"), str) and row["why"].strip(), "why is one line of evidence", row)
            else:
                need(row.get("code") in codes, "code is a key of the reasons", row)
                need(all(isinstance(row.get(k), str) and row[k].strip() for k in ("reason", "reason_pl")), "reason and reason_pl are texts", row)
            seen.add(qid)
            out[kind][qid] = row
    return out


def load_manual() -> dict:
    from ..build.club_logos import REASONS

    return read_manual(json.loads(MANUAL.read_text(encoding="utf-8")), REASONS)


def refers_to(html: str, address: str) -> bool:
    path = urllib.parse.urlsplit(address).path
    return len(path) > 1 and (path in html or urllib.parse.unquote(path) in html)


class PlClubLogos(PlCitLogos):
    info = SourceInfo(
        id="pl_club_logos",
        title="Logos of sports clubs (Wikimedia Commons and club websites)",
        publisher="Wikimedia Foundation (Wikidata, Wikimedia Commons); the clubs' own websites",
        homepage="https://commons.wikimedia.org/",
        license="Logos are trademarks of the clubs and are not covered by this project's MIT licence; each Commons file keeps its own "
        "licence, and the licence and author are recorded with each logo in the data; the card links each logo to its source page; "
        "Wikidata data is CC0; a logo taken from a club's website is used only to name that club, and is removed on the owner's request",
        description="The logo of each club listed in the Places tab of a powiat: the Wikimedia Commons file named by the logo statement "
        "of the club's Wikidata item, else the logo named by the home page of the club's official website (robots.txt respected).",
        used_for=["Places: the logo next to each club of a powiat and on the card of its venue"],
        attribution="Logos are trademarks of the clubs. Commons logos: Wikimedia Commons, each under the licence recorded for the file; "
        "club data: Wikidata (CC0).",
    )
    _noun = "clubs"

    def clubs(self) -> dict[str, dict]:
        doc = json.loads((WEB_DATA / "places.json").read_text())
        names = {c["qid"]: c["name"] for p in doc.get("places") or [] for c in p.get("clubs") or []}
        out = {r["club"]: {"name": names.get(r["club"]) or ""} for rows in (doc.get("clubs") or {}).values() for r in rows}
        return dict(sorted(out.items(), key=lambda kv: int(kv[0][1:])))

    def _entities(self, qids: list[str]) -> dict[str, dict]:
        found: dict[str, dict] = {}
        for i in range(0, len(qids), ENTITY_BATCH):
            url = entities_url(qids[i:i + ENTITY_BATCH])
            rel = f"wikidata/e-{hashlib.sha1(url.encode()).hexdigest()[:10]}.json"
            path, why = self._get(url, rel)
            if not path:
                print(f"    Wikidata items {i + 1} to {i + len(qids[i:i + ENTITY_BATCH])}: {why['reason']}")
                continue
            try:
                reply = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                self.discard(rel)
                continue
            self._files.add(rel)
            found.update({q: e for q, e in (reply.get("entities") or {}).items() if "missing" not in e})
        return found

    def _commons(self, names: list[str]) -> dict[str, dict]:
        info: dict[str, dict] = {}
        for name in sorted(set(names)):
            url = commons_url([name])
            rel = f"commons_info/{hashlib.sha1(name.encode()).hexdigest()[:12]}.json"
            if self._online and not (self.raw_dir / rel).exists():
                time.sleep(COMMONS_INFO_PAUSE)
            path, why = self._get(url, rel)
            if not path:
                print(f"    Commons file description of {name}: {why['reason']}")
                continue
            info.update(parse_commons(json.loads(path.read_text(encoding="utf-8"))))
            self._files.add(rel)
        return info

    def _identified(self, site: str, html: str, nip: str | None, krs: str | None) -> str | None:
        return None

    def _club_site(self, site: str, name: str) -> tuple[dict | None, str]:
        entry, why = self._website(site, name)
        if entry and not entry["site_match"]:
            home = self.raw_dir / f"websites/{urllib.parse.urlsplit(site).netloc}/index.html"
            if title_names(home.read_text(encoding="utf-8", errors="replace"), name):
                entry["site_match"] = "title"
                entry.pop("doubt", None)
        return entry, why

    def _named_logo(self, site: str, logo: str, name: str) -> tuple[dict | None, str]:
        host = urllib.parse.urlsplit(site).netloc
        ok, why = self._allowed(site)
        if not ok:
            return None, why
        path, fail = self._get(site, f"websites/{host}/index.html")
        if not path:
            return None, f"home page: {fail['reason']}"
        html = path.read_text(encoding="utf-8", errors="replace")
        if not refers_to(html, logo):
            return None, "the home page does not refer to the named file"
        rel, why = self._candidate({"url": logo}, host)
        if not rel:
            return None, why
        match = "name" if related_to_name(name, site, logo) else "title" if title_names(html, name) else None
        return {"origin": "website", "file": rel, "source_url": logo, "page_url": site, "license": None, "author": None,
                "kind": "manual", "name_match": True, "site_match": match, "alternates": []}, ""

    def _manual(self, manual: dict, qid: str, name: str, info: dict[str, dict]) -> dict | None:
        if qid in manual["rejections"]:
            r = manual["rejections"][qid]
            return {"origin": None, "code": r["code"], "reason": r["reason"], "reason_pl": r["reason_pl"]}
        row = manual["choices"].get(qid)
        if not row:
            return None
        if "commons" in row:
            entry, why = self._commons_entry(row["commons"], info, qid)
            why = "Commons: " + why
        else:
            site = normalize_site(row["site"])
            entry, why = self._named_logo(site, row["logo"], name) if "logo" in row else self._club_site(site, name)
            why = "website: " + why
        if not entry:
            print(f"    manual choice for {qid} {name} REFUSED: {why}")
            return {"origin": None, "reason": f"manual choice refused: {why}"}
        return {**entry, "chosen": "manual", "relation": "own"}

    def _walk(self) -> dict[str, dict]:
        self._files: set[str] = set()
        clubs = self.clubs()
        items = self._entities(list(clubs))
        logos = {q: item_logos(e) for q, e in items.items()}
        manual = load_manual()
        info = self._commons([names[0] for names in logos.values() if names]
                             + [r["commons"] for q, r in manual["choices"].items() if "commons" in r and q in clubs])
        entries: dict[str, dict] = {}
        for i, (qid, c) in enumerate(clubs.items(), 1):
            if (done := self._manual(manual, qid, c["name"], info)) is not None:
                entries[qid] = done
                continue
            if qid not in items:
                entries[qid] = {"origin": None, "reason": "not fetched yet"}
                continue
            entry, reasons = None, []
            if logos[qid]:
                entry, r = self._commons_entry(logos[qid][0], info, qid)
                if not entry:
                    reasons.append("Commons: " + r)
            if not entry:
                sites = [s for s in dict.fromkeys(normalize_site(x) for x in item_sites(items[qid])) if s][:MAX_SITES]
                for site in sites:
                    entry, r = self._club_site(site, c["name"])
                    if entry:
                        break
                    reasons.append("website: " + r)
                if not entry and not sites:
                    reasons.append("no Wikidata logo and no website known")
            entries[qid] = entry or {"origin": None, "reason": "; ".join(dict.fromkeys(reasons))}
            if self._online and i % 50 == 0:
                print(f"    {i} of {len(clubs)} clubs done", flush=True)
        self._names = {q: c["name"] for q, c in clubs.items()}
        return entries

    def fetch(self, force: bool = False) -> None:
        old, fetch_core.RETRIES = fetch_core.RETRIES, 1
        try:
            super().fetch(force)
        finally:
            fetch_core.RETRIES = old

    def process(self) -> dict:
        out = super().process()
        out["vintage"] = "Wikidata, Wikimedia Commons and club websites, " + date.today().isoformat()
        out["clubs"] = out.pop("companies")
        return out
