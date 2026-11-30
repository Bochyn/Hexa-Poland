from __future__ import annotations

import hashlib
import html as html_lib
import json
import re
import ssl
import struct
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.robotparser import RobotFileParser

from ..core import fetch as fetch_core
from ..core.paths import WEB_DATA
from ..core.source import Source, SourceInfo
from ..core.store import atomic_write_text, load_interim

SPARQL = "https://query.wikidata.org/sparql"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
KRS_API = "https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/{krs}?rejestr=P&format=json"
P_NIP, P_KRS, P_LOGO, P_SITE, P_END = "P13728", "P12228", "P154", "P856", "P582"
P_COUNTRY, POLAND = "P17", "Q36"
ENTITY = "https://www.wikidata.org/wiki/Special:EntityData/{qid}.json"
MANUAL = Path(__file__).with_name("pl_cit_logos_manual.json")
BUCKETS = 12
COMMONS_BATCH = 40
COMMONS_PAUSE = 4
TIMEOUT = 30
MAX_CANDIDATES = 4
MAX_IMAGE_BYTES = 3_000_000
COMMONS_MIMES = {"image/svg+xml": "svg", "image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp"}
THUMB_PX = 512
MIN_ICON_PX = 64
WEBSITE_REFUSALS = (403, 429, 503)
DEFAULT_RETRY_AFTER = 600
BLOCKED_KEY = "_blocked"
BOT_MARKERS = ("cf-chl", "just a moment", "_incapsula_resource", "incapsula", "captcha", "attention required",
               "enable javascript", "access denied", "pardon our interruption", "ddos-guard", "sucuri", "request unsuccessful")
INSTITUTION_TOKENS = frozenset((
    "nfosigw", "nfosiw", "fundusze", "fundusz", "funduszy", "dofinansowanie", "dofinansowano", "dofinansowania", "feng", "kpo", "poir", "pois", "popw",
    "efrr", "efs", "rpo", "ue", "eu", "unia", "unii", "europejska", "europejskie", "europejskiej", "europejski", "unijne", "parp", "ncbr", "bgk",
    "rzeczpospolita", "krajowe", "krajowy", "cofounded", "cofinanced", "funded", "funding", "eit", "ncn", "arimr", "wfosigw", "nfz", "gov"))
INSTITUTION_PARTS = ("nfosigw", "fundusze", "dofinans", "rzeczpospolit", "europejsk", "cofund", "co-found", "cofinanc")
GENERIC_URL_PARTS = ("/wp-includes/", "/wp-admin/", "s.w.org", "wixstatic.com/ficons", "shopifycloud", "/cdn/shop/files/favicon", "static.parastorage.com",
                     "/templates/system/", "/misc/favicon", "/core/misc/", "joomla", "drupal.org", "wsimg.com")
NAME_STOP = frozenset(("sp", "spolka", "spolki", "akcyjna", "ograniczona", "odpowiedzialnoscia", "komandytowa", "komandytowo", "jawna", "polska",
                       "polska", "poland", "group", "grupa", "holding", "oddzial", "limited", "the", "and", "kapitalowa", "zoo", "sa", "sk", "spj"))
LOGO_BAD_WORDS = ("partner", "client", "sponsor", "certyfik", "award", "facebook", "linkedin", "twitter", "youtube",
                  "instagram", "footer", "payment")
PLUGIN_TOKENS = frozenset(("addons", "addon", "plugins", "plugin", "gdpr", "rodo", "cmp", "onetrust", "cookiebot"))
PLUGIN_PREFIXES = ("cookie", "consent")
NOT_A_LOGO = frozenset(("flag", "flags", "lang", "language", "icon", "ico", "arrow", "search", "cart", "menu", "hero", "banner", "slider", "slide", "photo"))
HEADER_KINDS = ("header-img", "header-css", "jsonld-logo")
ALTERNATE_KINDS = HEADER_KINDS + ("logo-img",)
MAX_ALTERNATES = 2
VERIFY_PAGES = 2
VERIFY_LINKS = (("kontakt", "contact"), ("polityka-prywatnosci", "polityka prywatnosci", "privacy"), ("o-nas", "o nas", "about"))

RULE_TEXTS = {
    "sources": (
        "Logos are looked up only for the companies listed in the powiat panel as the largest CIT taxpayers, in this order: (a) Wikidata and Wikimedia Commons, "
        "(b) the company's own website. The first source that gives a usable file wins.",
        "Logotypy są szukane wyłącznie dla firm z list największych podatników CIT w panelu powiatu, w tej kolejności: (a) Wikidata i Wikimedia Commons, "
        "(b) strona internetowa firmy. Wygrywa pierwsze źródło, które daje użyteczny plik."),
    "matching": (
        "A company is matched to a Wikidata item by identifier only, never by name: the NIP (property P13728) or the KRS number "
        "(P12228, taken from the VAT white list). The logo is the item's logo image (P154) without an end date; the licence "
        "and the author are read from the Commons file description. The company website is Wikidata's official website (P856) or, "
        "when there is none, the address in the KRS register.",
        "Firma jest łączona z elementem Wikidata wyłącznie po identyfikatorze, nigdy po nazwie: NIP (właściwość P13728) lub numer "
        "KRS (P12228, z białej listy VAT). Logo to obraz logo elementu (P154) bez daty zakończenia; licencja i autor pochodzą z "
        "opisu pliku w Commons. Stroną firmy jest oficjalna strona z Wikidata (P856) albo, gdy jej nie ma, adres z rejestru KRS."),
    "sanitising": (
        "An SVG is rewritten without scripts, foreignObject, animation, event attributes, editor metadata, and links that are not a "
        "#fragment or an embedded PNG, JPEG, GIF or WebP image; @font-face blocks are cut out. Any style (a style element, a style "
        "attribute or a presentation attribute) that contains a backslash, image-set, @import, @namespace, //, javascript:, vbscript:, expression() or a "
        "url() that is not a #fragment is removed whole. A file with entities, with a DOCTYPE with an internal subset, or nested deeper than 64 levels is "
        "refused. A bitmap is scaled to a PNG with a transparent background; a bitmap under 48 px on the long side is refused.",
        "SVG jest przepisywany bez skryptów, foreignObject, animacji, atrybutów zdarzeń, metadanych edytorów i odnośników, które nie są "
        "#fragmentem ani osadzonym obrazem PNG, JPEG, GIF lub WebP; bloki @font-face są wycinane. Każdy styl (element style, atrybut "
        "style lub atrybut prezentacji) zawierający ukośnik wsteczny, image-set, @import, @namespace, //, javascript:, vbscript:, expression() albo url() niebędące "
        "#fragmentem jest usuwany w całości. Plik z encjami, z DOCTYPE z częścią wewnętrzną lub zagnieżdżony głębiej niż 64 poziomy jest "
        "odrzucany. Obraz rastrowy jest skalowany do PNG z przezroczystym tłem; raster poniżej 48 px dłuższego boku jest odrzucany."),
    "manual": (
        "A short list kept by hand names the logo of some companies. The logo is the mark the company itself uses in the header of its own website (a site "
        "that shows the company's NIP or KRS number); when the company has no own site or its robots.txt keeps us out, it is the logo of its group, from "
        "Wikimedia Commons through a Wikidata item; a logo of a product brand is never used. Such a logo is marked as chosen by hand and as the company's own or "
        "its group's. The list bypasses no other rule: robots.txt, bot protection and the sanitiser apply, and a file comes only from Commons or from "
        "the company's own site. A Wikidata item is accepted only with a label, the country Poland for an own logo, and an official website of the "
        "company or the group (an item without one needs a label that shares a word with the company's name, or names the group).",
        "Krótka lista prowadzona ręcznie wskazuje logo niektórych firm. Logo to znak, którego sama firma używa w nagłówku własnej strony "
        "(strony, która pokazuje NIP lub numer KRS firmy); gdy firma nie ma własnej strony albo jej robots.txt nas nie wpuszcza, jest to logo jej grupy, "
        "z Wikimedia Commons przez element Wikidata; logo marki produktowej nigdy nie jest używane. Takie logo jest oznaczone jako wybrane ręcznie "
        "oraz jako własne firmy albo jej grupy. Lista nie omija żadnej innej zasady: obowiązują robots.txt, ochrona przed botami i sanityzacja, a plik pochodzi "
        "tylko z Commons albo z własnej strony firmy. Element Wikidata jest przyjmowany tylko z etykietą, z krajem Polska dla logo własnego i z oficjalną "
        "stroną firmy lub grupy (element bez niej wymaga etykiety mającej wspólne słowo z nazwą firmy albo nazywającej grupę)."),
    "skips": (
        "A website is read only when its robots.txt allows it. A site that answers with a bot challenge or an access refusal "
        "(HTTP 403, 429, 503), or whose home page names no logo, gives no logo: the company keeps its name only. The client "
        "always introduces itself with its own name. A refusal from a website (403, 429, 503) is remembered and not asked again; "
        "the download client itself may retry a 5xx answer up to 3 times within one run. An image that is byte-identical on the sites of different companies "
        "(a generic icon) is dropped.",
        "Strona jest czytana tylko wtedy, gdy pozwala na to jej robots.txt. Serwis, który odpowiada ochroną przed botami albo "
        "odmową dostępu (HTTP 403, 429, 503) albo którego strona główna nie wskazuje logo, nie daje logo: firma zostaje tylko "
        "z nazwą. Klient zawsze przedstawia się własną nazwą. Odmowa ze strony firmy (403, 429, 503) jest zapamiętywana i nie "
        "jest powtarzana; sam klient pobierania może w jednym przebiegu ponowić odpowiedź 5xx do 3 razy. Obraz identyczny bajt w bajt na stronach różnych firm "
        "(ogólna ikona) jest odrzucany."),
}


class PlCitLogos(Source):
    info = SourceInfo(
        id="pl_cit_logos",
        title="Company logos for the largest CIT taxpayers (Wikimedia Commons and company websites)",
        publisher="Wikimedia Foundation (Wikidata, Wikimedia Commons); the companies' own websites; KRS register (Ministry of Justice)",
        homepage="https://commons.wikimedia.org/",
        license="Logos are trademarks of their owners and are not covered by this project's MIT licence; each Commons file keeps "
        "its own licence, and the licence and author are recorded with each logo in the data; the panel links each logo to its source page; Wikidata data is CC0; a logo taken from a company website is used "
        "only to name that company, and is removed on the owner's request",
        description="The logo of each company listed next to a CIT figure: the Wikimedia Commons file linked from the "
        "company's Wikidata item (matched by NIP or KRS number), else the logo named by the company's own home page "
        "(robots.txt respected).",
        used_for=["Powiat panel: the logo next to each of the largest CIT taxpayers"],
        attribution="Logos are trademarks of their owners. Commons logos: Wikimedia Commons, each under the licence recorded for the file; "
        "company data: Wikidata (CC0).",
    )

    _noun = "companies"
    _online = False
    _force = False
    _status_cache: dict | None = None
    _status_dirty = False
    _robots_cache: dict | None = None
    _dead_hosts: set | None = None

    @property
    def _status_path(self) -> Path:
        return self.raw_dir / "status.json"

    def _status(self) -> dict:
        if self._status_cache is None:
            p = self._status_path
            self._status_cache = json.loads(p.read_text()) if p.exists() else {}
            for rel, st in self._status_cache.items():
                if st.get("code") == 503 and rel.startswith("websites/"):
                    st["transient"] = False
        return self._status_cache

    def _blocked_until(self, host: str) -> float:
        return float(self._status().get(BLOCKED_KEY, {}).get(host, 0))

    def _block(self, host: str, exc: urllib.error.HTTPError) -> None:
        value = str((getattr(exc, "headers", None) or {}).get("Retry-After") or "").strip()
        wait = DEFAULT_RETRY_AFTER
        try:
            wait = int(value) if value.isdigit() else (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds() if value else wait
        except (TypeError, ValueError):
            pass
        self._status().setdefault(BLOCKED_KEY, {})[host] = time.time() + max(wait, 0)
        self._status_dirty = True

    def _remember(self, rel: str, url: str, reason: str, code: int | None, transient: bool) -> None:
        self._status()[rel] = {"url": url, "reason": reason, "code": code, "transient": transient, "date": date.today().isoformat()}
        self._status_dirty = True

    def _save_status(self) -> None:
        if self._status_dirty and self._status_cache is not None:
            atomic_write_text(self._status_path, json.dumps(self._status_cache, indent=1, sort_keys=True))
            self._status_dirty = False

    def _get(self, url: str, rel: str, *, binary: bool = False) -> tuple[Path | None, dict | None]:
        dest = self.raw_dir / rel
        if dest.exists() and not self._force:
            return dest, None
        st = self._status().get(rel)
        if st and not self._force and not (st["transient"] and self._online):
            return None, st
        if not self._online:
            return None, {"reason": "not fetched yet", "code": None}
        host = urllib.parse.urlsplit(url).netloc
        if host in (self._dead_hosts or ()):
            return None, {"reason": "the site refused us earlier in this run", "code": None}
        until = self._blocked_until(host)
        if until > time.time():
            return None, {"reason": "rate limited until " + datetime.fromtimestamp(until, timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "code": 429}
        try:
            return fetch_core.download(self.id, url, rel, timeout=TIMEOUT, expect_binary=binary, force=self._force), None
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
            refusal = rel.startswith("websites/") and code in WEBSITE_REFUSALS
            if refusal:
                self._dead_hosts = (self._dead_hosts or set()) | {host}
            elif code in (429, 503) and not rel.startswith("websites/"):
                self._block(host, exc)
            self._remember(rel, url, f"HTTP {code}", code, (code >= 500 or code == 429) and not refusal)
        except fetch_core.UnexpectedContentError:
            self._remember(rel, url, "an HTML page instead of an image", None, False)
        except (urllib.error.URLError, OSError, ValueError, TimeoutError) as exc:
            if isinstance(getattr(exc, "reason", None), ssl.SSLCertVerificationError):
                self._remember(rel, url, "TLS certificate not valid for the host", None, False)
            else:
                self._remember(rel, url, f"unreachable ({type(exc).__name__})", None, True)
        return None, self._status()[rel]

    def companies(self) -> dict[str, dict]:
        doc = json.loads((WEB_DATA / "finance.json").read_text())
        ents = {}
        try:
            ents = load_interim("pl_mf_wl")["entities"]
        except FileNotFoundError:
            pass
        out: dict[str, dict] = {}
        for e in (doc.get("cities") or {}).values():
            for c in ((e or {}).get("cit") or {}).get("companies", []):
                krs = (ents.get(c["nip"]) or {}).get("krs")
                out[c["nip"]] = {"name": c["name"], "krs": krs if krs and re.fullmatch(r"\d{10}", krs) else None}
        return dict(sorted(out.items()))

    def _wikidata(self, companies: dict[str, dict]) -> dict[str, dict]:
        by_bucket: dict[int, dict] = {}
        for nip, c in companies.items():
            by_bucket.setdefault(int(nip) % BUCKETS, {})[nip] = c
        found: dict[str, dict] = {}
        for b, group in sorted(by_bucket.items()):
            url = sparql_url(group)
            rel = f"wikidata/b{b:02d}-{hashlib.sha1(url.encode()).hexdigest()[:8]}.json"
            path, why = self._get(url, rel)
            if not path:
                print(f"    Wikidata bucket {b}: {why['reason']}")
                continue
            try:
                reply = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                self.discard(rel)
                continue
            self._files.add(rel)
            found.update(parse_wikidata(reply, group))
        return found

    def _commons(self, names: list[str]) -> dict[str, dict]:
        info: dict[str, dict] = {}
        names = sorted(set(names))
        for i in range(0, len(names), COMMONS_BATCH):
            url = commons_url(names[i:i + COMMONS_BATCH])
            rel = f"commons_info/{hashlib.sha1(url.encode()).hexdigest()[:10]}.json"
            path, why = self._get(url, rel)
            if not path:
                print(f"    Commons file descriptions: {why['reason']}")
                continue
            info.update(parse_commons(json.loads(path.read_text(encoding="utf-8"))))
            self._files.add(rel)
        return info

    def _commons_entry(self, name: str, info: dict[str, dict], item: str) -> tuple[dict | None, str]:
        meta = info.get(name)
        if not meta:
            return None, "Commons file description not found"
        ext = COMMONS_MIMES.get(meta["mime"])
        if not ext:
            return None, f"Commons file is {meta['mime']}"
        if not meta["license"]:
            return None, "Commons file has no licence metadata"
        url = meta["url"] if ext == "svg" or (meta["width"] or 0) <= THUMB_PX else meta["thumburl"] or meta["url"]
        rel = f"commons/{hashlib.sha1(name.encode()).hexdigest()[:12]}.{ext}"
        if self._online and not (self.raw_dir / rel).exists() and self._blocked_until(urllib.parse.urlsplit(url).netloc) <= time.time():
            time.sleep(COMMONS_PAUSE)
        path, why = self._get(url, rel, binary=True)
        if not path:
            return None, f"Commons file: {why['reason']}"
        self._files.add(rel)
        return {"origin": "commons", "file": rel, "source_url": url, "page_url": meta["page"], "license": meta["license"],
                "author": meta["author"], "item": item}, ""

    def _robots(self, host: str) -> tuple[RobotFileParser | None, str]:
        if self._robots_cache is None:
            self._robots_cache = {}
        if host in self._robots_cache:
            return self._robots_cache[host]
        rel = f"websites/{host}/robots.txt"
        path, why = self._get(f"https://{host}/robots.txt", rel)
        if path:
            res = (parse_robots(path.read_text(encoding="utf-8", errors="replace")), "")
        elif why["code"] in (401, 403):
            res = (parse_robots("User-agent: *\nDisallow: /\n"), "")
        elif why["code"] in (404, 410):
            res = (parse_robots(""), "")
        else:
            res = (None, f"robots.txt unavailable ({why['reason']})")
        self._robots_cache[host] = res
        return res

    def _allowed(self, url: str) -> tuple[bool, str]:
        host = urllib.parse.urlsplit(url).netloc
        rp, why = self._robots(host)
        if rp is None:
            return False, why
        return (True, "") if rp.can_fetch(fetch_core.USER_AGENT, url) else (False, "robots.txt disallows")

    def _candidate(self, cand: dict, host: str) -> tuple[str | None, str]:
        if not https_host(urllib.parse.urlsplit(cand["url"])):
            return None, "logo address is not a public https host"
        if generic_url(cand["url"]):
            return None, "generic icon of a CMS or hosting service"
        ok, why = self._allowed(cand["url"])
        if not ok:
            return None, why
        ext = Path(urllib.parse.urlsplit(cand["url"]).path).suffix.lower().lstrip(".")
        rel = f"websites/{host}/{hashlib.sha1(cand['url'].encode()).hexdigest()[:12]}.{ext if ext in ('svg', 'png', 'jpg', 'jpeg', 'gif', 'ico', 'webp') else 'img'}"
        img, fail = self._get(cand["url"], rel, binary=True)
        if not img:
            return None, f"logo file: {fail['reason']}"
        if img.stat().st_size > MAX_IMAGE_BYTES or not sniff(img.read_bytes()[:4096]):
            return None, "logo file is not a usable image"
        self._files.add(rel)
        return rel, ""

    def _identified(self, site: str, html: str, nip: str | None, krs: str | None) -> str | None:
        found = identifier_found(html, nip, krs)
        if found:
            return found
        host = urllib.parse.urlsplit(site).netloc
        for url in verify_links(html, site)[:VERIFY_PAGES]:
            ok, _ = self._allowed(url)
            path, _ = self._get(url, f"websites/{host}/v-{hashlib.sha1(url.encode()).hexdigest()[:12]}.html") if ok else (None, None)
            if path:
                self._files.add(f"websites/{host}/v-{hashlib.sha1(url.encode()).hexdigest()[:12]}.html")
                found = identifier_found(path.read_text(encoding="utf-8", errors="replace"), nip, krs)
                if found:
                    return found
        return None

    def _website(self, site: str, name: str, nip: str | None = None, krs: str | None = None, *, strict: bool = False) -> tuple[dict | None, str]:
        host = urllib.parse.urlsplit(site).netloc
        ok, why = self._allowed(site)
        if not ok:
            return None, why
        path, fail = self._get(site, f"websites/{host}/index.html")
        if not path:
            code = fail["code"]
            if code in (403, 429, 503):
                return None, f"bot protection or access refused (HTTP {code})"
            return None, f"home page: {fail['reason']}"
        html = path.read_text(encoding="utf-8", errors="replace")
        banners: list[dict] = []
        cands = pick_logos(html, site, name, banners)
        if not cands:
            if banners:
                return None, f"institution logo or funding banner only (the home page names {len(banners)}, e.g. \"{banners[0]['word']}\")"
            low = html[:30000].lower()
            if any(m in low for m in BOT_MARKERS):
                return None, "bot protection or access refused (challenge page)"
            return None, "the home page names no logo"
        refused = ""
        for i, cand in enumerate(cands[:MAX_CANDIDATES]):
            rel, refused = self._candidate(cand, host)
            if not rel:
                continue
            entry = {"origin": "website", "file": rel, "source_url": cand["url"], "page_url": site, "license": None, "author": None,
                     "kind": cand["kind"], "name_match": cand["name_match"]}
            if cand.get("doubt"):
                entry["doubt"] = cand["doubt"]
            entry["site_match"] = "name" if not strict and related_to_name(name, site, cand["url"]) else self._identified(site, html, nip, krs)
            if entry["site_match"] in ("nip", "krs"):
                entry.pop("doubt", None)
            entry["alternates"] = []
            for alt in cands[i + 1:]:
                if len(entry["alternates"]) >= MAX_ALTERNATES or cand["kind"] not in ALTERNATE_KINDS:
                    break
                alt_rel, _ = self._candidate(alt, host) if alt["kind"] in ALTERNATE_KINDS else (None, "")
                if alt_rel:
                    entry["alternates"].append({"file": alt_rel, "source_url": alt["url"], "kind": alt["kind"], "name_match": alt["name_match"]})
            return entry, ""
        return None, refused or "the home page names no logo"

    def _krs_site(self, krs: str | None) -> str | None:
        if not krs:
            return None
        path, _ = self._get(KRS_API.format(krs=krs), f"krs/{krs}.json")
        if not path:
            return None
        try:
            addr = json.loads(path.read_text(encoding="utf-8"))["odpis"]["dane"]["dzial1"]["siedzibaIAdres"]
        except (ValueError, KeyError, TypeError):
            return None
        return normalize_site(addr.get("adresStronyInternetowej"))

    def _manual_site(self, row: dict, c: dict) -> tuple[dict | None, str, str]:
        site = normalize_site(row["site"])
        if not site:
            return None, "unreachable", "the site is not a public https address"
        entry, why = self._website(site, c["name"], row["nip"], c["krs"], strict=True)
        if not entry:
            return None, "", f"website: {why}"
        if not entry["site_match"]:
            return None, "site_unverified", "website: the company's NIP or KRS number is not on the home page or on the contact, privacy policy and about pages"
        return entry, "", ""

    def _manual_wikidata(self, row: dict, c: dict) -> tuple[dict | None, str, str]:
        qid = row["wikidata"]
        rel = f"wikidata/item-{qid}.json"
        path, fail = self._get(ENTITY.format(qid=qid), rel)
        if not path:
            return None, "no_source", f"Wikidata item {qid}: {fail['reason']}"
        try:
            reply = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            self.discard(rel)
            return None, "no_source", f"Wikidata item {qid}: not JSON"
        self._files.add(rel)
        logo, why = judge_item(reply, qid, c["name"], row["relation"], row["why"])
        if not logo:
            return None, "no_source", f"Wikidata item {qid}: {why}"
        entry, why = self._commons_entry(logo, self._commons([logo]), qid)
        return (entry, "", "") if entry else (None, "no_source", f"Wikidata item {qid}: {why}")

    def _manual(self, manual: dict, nip: str, c: dict) -> dict | None:
        if nip in manual["rejections"]:
            r = manual["rejections"][nip]
            return {"origin": None, "code": r["code"], "reason": r["reason"], "reason_pl": r["reason_pl"]}
        row = manual["choices"].get(nip)
        if not row:
            return None
        entry, code, why = (self._manual_wikidata if "wikidata" in row else self._manual_site)(row, c)
        if not entry:
            print(f"    manual choice for {nip} {c['name']} REFUSED: {why}")
            return {"origin": None, "reason": f"manual choice refused: {why}", **({"code": code} if code else {})}
        return {**entry, "chosen": "manual", "relation": row["relation"]}

    def _walk(self) -> dict[str, dict]:
        self._files: set[str] = set()
        companies = self.companies()
        wd = self._wikidata(companies)
        info = self._commons([w["logos"][0] for w in wd.values() if w["logos"]])
        entries: dict[str, dict] = {}
        manual = load_manual()
        for i, (nip, c) in enumerate(companies.items(), 1):
            if (done := self._manual(manual, nip, c)) is not None:
                entries[nip] = done
                continue
            w = wd.get(nip) or {"item": None, "logos": [], "sites": []}
            entry, reasons = None, []
            if w["logos"]:
                entry, r = self._commons_entry(w["logos"][0], info, w["item"])
                if not entry:
                    reasons.append("Commons: " + r)
            if not entry:
                sites = [s for s in dict.fromkeys(normalize_site(x) for x in w["sites"][:2]) if s]
                for site in sites:
                    entry, r = self._website(site, c["name"], nip, c["krs"])
                    if entry:
                        break
                    reasons.append("website: " + r)
                if not entry and (krs_site := self._krs_site(c["krs"])) and krs_site not in sites:
                    entry, r = self._website(krs_site, c["name"], nip, c["krs"])
                    if not entry:
                        reasons.append("website: " + r)
                if not entry and not any(x.startswith("website") for x in reasons):
                    reasons.append("no Wikidata logo and no website known")
            entries[nip] = entry or {"origin": None, "reason": "; ".join(dict.fromkeys(reasons))}
            if self._online and i % 50 == 0:
                print(f"    {i} of {len(companies)} companies done")
        self._names = {n: c["name"] for n, c in companies.items()}
        return entries

    def fetch(self, force: bool = False) -> None:
        self._online, self._force = not self.offline, force
        self._status_cache = self._robots_cache = self._dead_hosts = None
        self._status_dirty = False
        try:
            entries = self._walk()
        finally:
            self._save_status()
        got = sum(1 for e in entries.values() if e["origin"])
        print(f"    {self.id}: {got} logos for {len(entries)} {self._noun}")

    def process(self) -> dict:
        self._online, self._force = False, False
        self._status_cache = self._robots_cache = self._dead_hosts = None
        entries = self._walk()
        return {
            "vintage": "Wikidata, Wikimedia Commons and company websites, " + date.today().isoformat(),
            "companies": len(entries),
            "names": self._names,
            "entries": entries,
            "_files": sorted(f for e in entries.values() if e["origin"] for f in (e["file"],)) + sorted(f for f in self._files if f.startswith(("wikidata/", "commons_info/"))),
        }


def read_manual(doc: dict, codes) -> dict:
    out: dict = {"choices": {}, "rejections": {}}
    seen: set[str] = set()

    def need(ok, what: str, row) -> None:
        if not ok:
            raise ValueError(f"manual list: {what}: {row}")

    for row in doc.get("choices") or []:
        nip = row.get("nip")
        need(isinstance(nip, str) and re.fullmatch(r"\d{10}", nip) and nip not in seen, "a choice needs a unique 10-digit nip", row)
        need(("wikidata" in row) != ("site" in row), "a choice names a wikidata item or a site, not both", row)
        need(re.fullmatch(r"Q\d+", row.get("wikidata", "Q1")), "wikidata must be a Q number", row)
        need("wikidata" in row or (normalize_site(row["site"]) or "").startswith("https://"), "site must be a public https address", row)
        need(row.get("relation") in ("own", "group"), "relation is own or group", row)
        need(isinstance(row.get("why"), str) and row["why"].strip(), "why is one line of evidence", row)
        seen.add(nip)
        out["choices"][nip] = row
    for row in doc.get("rejections") or []:
        nip = row.get("nip")
        need(isinstance(nip, str) and re.fullmatch(r"\d{10}", nip) and nip not in seen, "a rejection needs a unique 10-digit nip", row)
        need(row.get("code") in codes, "code is a key of the reasons", row)
        need(all(isinstance(row.get(k), str) and row[k].strip() for k in ("reason", "reason_pl")), "reason and reason_pl are texts", row)
        seen.add(nip)
        out["rejections"][nip] = row
    return out


def load_manual() -> dict:
    from ..build.logos import REASONS

    return read_manual(json.loads(MANUAL.read_text(encoding="utf-8")), REASONS)


def judge_item(reply: dict, qid: str, name: str, relation: str, why: str) -> tuple[str | None, str]:
    ent = (reply.get("entities") or {}).get(qid) or {}
    claims = ent.get("claims") or {}
    labels = {k: v.get("value") for k, v in (ent.get("labels") or {}).items() if v.get("value")}
    label = labels.get("en") or labels.get("pl") or next(iter(labels.values()), None)
    if not label:
        return None, "it has no label"

    def live(prop: str) -> list:
        return [(st.get("mainsnak") or {}).get("datavalue", {}).get("value") for st in claims.get(prop, [])
                if st.get("rank") != "deprecated" and not (st.get("qualifiers") or {}).get(P_END)]

    if relation == "own" and POLAND not in [v.get("id") for v in live(P_COUNTRY) if isinstance(v, dict)]:
        return None, f"country is not Poland (needed for an own logo; label \"{label}\")"
    sites = [normalize_site(v) for v in live(P_SITE) if isinstance(v, str)]
    cited = {registered_domain("https://" + d) for d in re.findall(r"(?<![\w.-])(?:[a-z0-9-]+\.)+[a-z]{2,}(?![\w-])", why.lower())}
    if any(sites):
        if not {registered_domain(x) for x in sites if x} & cited:
            return None, f"its official website ({', '.join(x for x in sites if x)}) is not a site cited in the row"
    else:
        need = name_tokens(name) if relation == "own" else set(tokens(why))
        if not ({t for t in tokens(label) if len(t) >= 3 and t not in NAME_STOP} & need):
            return None, f"no official website, and the label \"{label}\" does not " + ("share a word with the company's name" if relation == "own" else "appear in the row's why")
    files = [(st.get("rank") != "preferred", not v.lower().endswith(".svg"), v) for st in claims.get(P_LOGO, [])
             if isinstance(v := (st.get("mainsnak") or {}).get("datavalue", {}).get("value"), str)
             and st.get("rank") != "deprecated" and not (st.get("qualifiers") or {}).get(P_END)]
    if not files:
        return None, "it has no logo (P154)"
    return min(files)[2], ""


def sparql(group: dict[str, dict]) -> str:
    nips = " ".join(f'"{n}"' for n in sorted(group))
    krs = " ".join(f'"{c["krs"]}"' for _, c in sorted(group.items()) if c.get("krs"))
    parts = [f'{{ VALUES ?key {{ {nips} }} ?i wdt:{P_NIP} ?key . BIND("nip" AS ?kind) }}']
    if krs:
        parts.append(f'{{ VALUES ?key {{ {krs} }} ?i wdt:{P_KRS} ?key . BIND("krs" AS ?kind) }}')
    return (
        "SELECT ?kind ?key ?i ?logo ?rank ?end ?site WHERE { "
        + " UNION ".join(parts)
        + f" OPTIONAL {{ ?i p:{P_LOGO} ?st . ?st ps:{P_LOGO} ?logo . ?st wikibase:rank ?rank . OPTIONAL {{ ?st pq:{P_END} ?end }} }}"
        + f" OPTIONAL {{ ?i wdt:{P_SITE} ?site }} }}"
    )


def sparql_url(group: dict[str, dict]) -> str:
    return f"{SPARQL}?{urllib.parse.urlencode({'format': 'json', 'query': sparql(group)})}"


def parse_wikidata(reply: dict, group: dict[str, dict]) -> dict[str, dict]:
    krs_to_nip = {c["krs"]: n for n, c in group.items() if c.get("krs")}
    out: dict[str, dict] = {}
    for row in (reply.get("results") or {}).get("bindings") or []:
        v = {k: x.get("value") for k, x in row.items()}
        nip = v["key"] if v.get("kind") == "nip" else krs_to_nip.get(v.get("key"))
        if nip not in group:
            continue
        w = out.setdefault(nip, {"item": None, "by_nip": False, "cands": {}, "sites": []})
        item = (v.get("i") or "").rsplit("/", 1)[-1]
        if v["kind"] == "nip" and not w["by_nip"]:
            w["item"], w["by_nip"] = item, True
        elif w["item"] is None:
            w["item"] = item
        if v.get("site") and v["site"] not in w["sites"]:
            w["sites"].append(v["site"])
        logo = v.get("logo") or ""
        if "Special:FilePath/" in logo and not v.get("end") and not (v.get("rank") or "").endswith("DeprecatedRank"):
            name = urllib.parse.unquote(logo.split("Special:FilePath/", 1)[1]).replace("_", " ")
            preferred = (v.get("rank") or "").endswith("PreferredRank")
            w["cands"][name] = (not preferred, not name.lower().endswith(".svg"), name)
    return {n: {"item": w["item"], "logos": [k for k, _ in sorted(w["cands"].items(), key=lambda kv: kv[1])],
                "sites": sorted(w["sites"])} for n, w in out.items()}


def commons_url(names: list[str]) -> str:
    q = {"action": "query", "format": "json", "formatversion": "2", "redirects": "1", "prop": "imageinfo",
         "iiprop": "url|mime|size|extmetadata", "iiurlwidth": str(THUMB_PX),
         "iiextmetadatafilter": "LicenseShortName|Artist|LicenseUrl", "titles": "|".join("File:" + n for n in names)}
    return f"{COMMONS_API}?{urllib.parse.urlencode(q)}"


_TAGS = re.compile(r"<[^>]*>")


def plain(html_text: str | None) -> str | None:
    if not html_text:
        return None
    t = re.sub(r"\s+", " ", html_lib.unescape(_TAGS.sub(" ", html_text))).strip()
    return t[:200] or None


def parse_commons(reply: dict) -> dict[str, dict]:
    q = reply.get("query") or {}
    alias: dict[str, str] = {}
    for key in ("normalized", "redirects"):
        for m in q.get(key) or []:
            alias[m["from"]] = m["to"]

    def final(title: str) -> str:
        for _ in range(4):
            if title not in alias:
                break
            title = alias[title]
        return title

    pages = {p["title"]: p for p in q.get("pages") or [] if p.get("imageinfo")}
    out: dict[str, dict] = {}
    origin = {t: t for t in pages}
    for frm in alias:
        if final(frm) in pages:
            origin[frm] = final(frm)
    for title, target in origin.items():
        ii = pages[target]["imageinfo"][0]
        md = ii.get("extmetadata") or {}
        out[title.removeprefix("File:")] = {
            "url": ii.get("url"), "thumburl": ii.get("thumburl"), "width": ii.get("width"), "mime": ii.get("mime"),
            "page": ii.get("descriptionurl"),
            "license": plain((md.get("LicenseShortName") or {}).get("value")),
            "author": plain((md.get("Artist") or {}).get("value")),
        }
    return out


def dns_host(host: str | None) -> bool:
    h = host or ""
    return bool(re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", h)) and bool(re.search(r"[a-z]", h.rsplit(".", 1)[1]))


def https_host(u: urllib.parse.SplitResult) -> str | None:
    try:
        port = u.port
    except ValueError:
        return None
    host = (u.hostname or "").lower()
    return host if dns_host(host) and port in (None, 443) and u.username is None else None


def normalize_site(raw: str | None) -> str | None:
    s = re.split(r"[\s,;]", (raw or "").strip())[0] if (raw or "").strip() else ""
    if not s or "@" in s:
        return None
    if not re.match(r"^[a-z][a-z0-9+.-]*://", s, re.I):
        s = "https://" + s.lstrip("/")
    u = urllib.parse.urlsplit(s)
    host = https_host(u)
    if u.scheme.lower() not in ("http", "https") or not host:
        return None
    return f"https://{host}/"


def parse_robots(text: str) -> RobotFileParser:
    rp = RobotFileParser()
    rp.parse(text.splitlines())
    rp.modified()
    return rp


class _Page(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.base: str | None = None
        self.links: list[dict] = []
        self.metas: dict[str, str] = {}
        self.imgs: list[tuple[dict, bool, str, str, bool]] = []
        self.anchors: list[tuple[str, str]] = []
        self.ld: list[str] = []
        self.styles: list[str] = []
        self._raw: str | None = None
        self._anchor: list | None = None
        self.stack: list[tuple[str, bool, bool, str, str]] = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "base" and a.get("href") and self.base is None:
            self.base = a["href"]
        elif tag == "link":
            self.links.append(a)
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key and "content" in a:
                self.metas.setdefault(key, a["content"])
        elif tag == "img":
            head = any(h for _, h, _, _, _ in self.stack) and not any(f for _, _, f, _, _ in self.stack)
            foot = any(f for _, _, f, _, _ in self.stack)
            around = " ".join(c for _, _, _, c, _ in self.stack[-3:])
            href = next((h for t, _, _, _, h in reversed(self.stack) if t == "a" and h), "")
            self.imgs.append((a, head, around, href, foot))
        elif tag == "style" or (tag == "script" and "ld+json" in a.get("type", "").lower()):
            self._raw = "style" if tag == "style" else "ld"
            (self.styles if tag == "style" else self.ld).append("")
        if tag == "a":
            self._anchor = [a.get("href", ""), ""]
        if tag not in self.VOID:
            ident = f"{a.get('class', '')} {a.get('id', '')}".lower()
            self.stack.append((tag, tag in ("header", "nav") or any(w in ident for w in ("header", "navbar", "masthead", "topbar")),
                               tag == "footer" or "footer" in ident, ident + (" " + a.get("href", "") if tag == "a" else ""),
                               a.get("href", "") if tag == "a" else ""))

    def handle_data(self, data):
        if self._raw == "style":
            self.styles[-1] += data
        elif self._raw == "ld":
            self.ld[-1] += data
        if self._anchor is not None:
            self._anchor[1] += data

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self._raw = None
        if tag == "a" and self._anchor is not None:
            self.anchors.append((self._anchor[0], " ".join(self._anchor[1].split())))
            self._anchor = None
        if tag in self.VOID:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


SECOND_LEVEL = frozenset((
    "com.pl", "org.pl", "net.pl", "biz.pl", "info.pl", "edu.pl", "gov.pl", "mil.pl", "med.pl", "sklep.pl", "shop.pl", "waw.pl", "gda.pl",
    "gdynia.pl", "krakow.pl", "wroc.pl", "wroclaw.pl", "poznan.pl", "lodz.pl", "katowice.pl", "lublin.pl", "szczecin.pl", "bydgoszcz.pl",
    "torun.pl", "rzeszow.pl", "bialystok.pl", "olsztyn.pl", "opole.pl", "kielce.pl", "gliwice.pl", "gorlice.pl", "zgora.pl", "slupsk.pl",
    "elblag.pl", "plock.pl", "radom.pl", "sopot.pl", "tarnow.pl", "zakopane.pl", "mazowsze.pl", "pomorze.pl", "slask.pl", "malopolska.pl",
    "co.uk", "org.uk", "com.de", "com.au", "co.jp", "com.br", "com.cn", "com.tr", "com.ua", "com.ru", "co.at", "or.at", "co.nz"))


def registered_domain(url: str) -> str:
    labels = (urllib.parse.urlsplit(url).hostname or "").split(".")
    n = 3 if len(labels) >= 3 and ".".join(labels[-2:]) in SECOND_LEVEL else 2
    return ".".join(labels[-n:])


def fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", (text or "").lower().replace("ł", "l"))
    return "".join(ch for ch in t if not unicodedata.combining(ch))


def tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", fold(urllib.parse.unquote(urllib.parse.unquote(text or "")))) if t]


def name_tokens(name: str | None) -> set[str]:
    return {t for t in tokens(name or "") if len(t) >= 3 and t not in NAME_STOP and not t.isdigit()}


def institution_hit(text: str, name: str | None = None) -> str | None:
    own = name_tokens(name)
    toks = tokens(text)
    for t in toks:
        if t in own:
            continue
        if t in INSTITUTION_TOKENS or any(part in t for part in INSTITUTION_PARTS):
            return t
    joined = "".join(toks)
    return next((part for part in INSTITUTION_PARTS if part in joined and not any(part in o for o in own)), None)


def file_text(url: str) -> str:
    u = urllib.parse.urlsplit(url)
    inner = urllib.parse.parse_qs(u.query).get("url") or urllib.parse.parse_qs(u.query).get("src") or []
    return " ".join([u.path.rsplit("/", 1)[-1]] + [i.rsplit("/", 1)[-1] for i in inner])


def generic_url(url: str) -> str | None:
    low = url.lower()
    return next((p for p in GENERIC_URL_PARTS if p in low), None)


def _abs(base: str, ref: str | None) -> str | None:
    ref = (ref or "").strip()
    if not ref or ref.startswith(("data:", "javascript:", "#")):
        return None
    u = urllib.parse.urlsplit(urllib.parse.urljoin(base, ref))
    host = https_host(u)
    if u.scheme not in ("http", "https") or not host:
        return None
    return urllib.parse.urlunsplit(("https", host, urllib.parse.quote(u.path, safe="/%:@!$&'()*+,;=~-._"), u.query, ""))


def _max_size(sizes: str) -> int:
    nums = [int(x) for x in re.findall(r"(\d+)\s*[xX]\s*\d+", sizes or "")]
    return max(nums) if nums else 0


def related_to_name(name: str | None, site: str, logo_url: str) -> bool:
    own = name_tokens(name)
    label = fold(registered_domain(site).split(".")[0])
    flat = "".join(re.split(r"[^a-z0-9]+", fold(name or "")))
    initials = "".join(t[0] for t in tokens(name or "") if t not in NAME_STOP and not t.isdigit())
    parts = [label] + label.split("-")
    return bool(own & set(tokens(file_text(logo_url)))) or any(
        len(x) >= 3 and (x in flat or x == initials or any(t in x for t in own if len(t) >= 4)) for x in parts)


def identifier_found(html: str, nip: str | None, krs: str | None) -> str | None:
    text = html_lib.unescape(_TAGS.sub(" ", html))
    if nip and re.search(r"(?<!\d)" + r"[-\s.]?".join(nip) + r"(?!\d)", text):
        return "nip"
    if krs and re.search(rf"(?<!\d){krs}(?!\d)|krs\D{{0,30}}0*{krs.lstrip('0')}(?!\d)", text, re.I):
        return "krs"
    return None


def verify_links(html: str, site: str) -> list[str]:
    p = _Page()
    try:
        p.feed(html)
        p.close()
    except Exception:
        pass
    out: list[str] = []
    for keys in VERIFY_LINKS:
        for href, text in p.anchors:
            u = _abs(site, href)
            if not u or registered_domain(u) != registered_domain(site) or urllib.parse.urlsplit(u).path in ("", "/") or u in out:
                continue
            hay = " ".join(re.split(r"[^a-z0-9]+", fold(text + " " + urllib.parse.unquote(urllib.parse.urlsplit(u).path)))).strip()
            if any(f" {k.replace('-', ' ')} " in f" {hay} " for k in keys) and len(out) < VERIFY_PAGES:
                out.append(urllib.parse.urlunsplit(urllib.parse.urlsplit(u)._replace(fragment="")))
                break
    return out


def plugin_hit(*texts: str) -> str | None:
    for t in tokens(" ".join(texts)):
        if t in PLUGIN_TOKENS or t.startswith(PLUGIN_PREFIXES):
            return t
    return None


def bad_word(text: str) -> bool:
    return any(w in text for w in LOGO_BAD_WORDS if w != "client") or any(t.startswith("client") for t in tokens(text))


def _json_logos(blocks: list[str]) -> list[str]:
    nodes: list[dict] = []

    def walk(x):
        todo = [x]
        while todo:
            x = todo.pop()
            if isinstance(x, dict):
                nodes.append(x)
                todo.extend(x.values())
            elif isinstance(x, list):
                todo.extend(x)

    for b in blocks:
        try:
            walk(json.loads(b))
        except (ValueError, RecursionError):
            pass
    by_id = {n["@id"]: n for n in nodes if isinstance(n.get("@id"), str) and (n.get("url") or n.get("contentUrl"))}
    out = []
    for n in nodes:
        for v in (n["logo"] if isinstance(n.get("logo"), list) else [n.get("logo")]):
            if isinstance(v, dict) and set(v) == {"@id"}:
                v = by_id.get(v["@id"], v)
            if isinstance(v, dict):
                v = v.get("contentUrl") or v.get("url")
            if isinstance(v, str) and v not in out:
                out.append(v)
    return out


CSS_RULE = re.compile(r"([^{}@]+)\{([^{}]*)\}")
CSS_BG_URL = re.compile(r"background(?:-image)?\s*:[^;}]*?url\(\s*['\"]?([^'\")\s]+)", re.I)


def _css_logos(styles: list[str]) -> list[tuple[str, str]]:
    out = []
    for css in styles:
        for sel, body in CSS_RULE.findall(css):
            low = sel.lower()
            m = CSS_BG_URL.search(body)
            if m and "footer" not in low and any(w in low for w in ("header", "masthead", "navbar", "topbar", "site-title", "site-logo", "custom-logo")) \
                    and any(w in low for w in ("logo", "title", "brand")):
                out.append((m.group(1), " ".join(low.split())))
    return out


def is_home_link(base: str, href: str) -> bool:
    if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
        return False
    u = urllib.parse.urlsplit(urllib.parse.urljoin(base, href))
    if registered_domain(u.geturl()) != registered_domain(base):
        return False
    return u.path in ("", "/")


def names_foreign_brand(page_url: str, name: str | None, text: str) -> bool:
    label = fold(registered_domain(page_url).split(".")[0])
    flat = "".join(re.split(r"[^a-z0-9]+", fold(name or "")))
    if len(label) < 4 or label in flat or any(t in label for t in name_tokens(name)):
        return False
    return label in "".join(re.split(r"[^a-z0-9]+", fold(urllib.parse.unquote(text or ""))))


def pick_logos(html: str, page_url: str, name: str | None = None, rejected: list | None = None) -> list[dict]:
    p = _Page()
    try:
        p.feed(html)
        p.close()
    except Exception:
        pass
    base = _abs(page_url, p.base) or page_url
    own = name_tokens(name)
    out: list[dict] = []
    foreign: set[str] = set()

    def add(ref, kind, alt="", where=""):
        u = _abs(base, ref)
        if not u or any(u == o["url"] for o in out) or any(u == r["url"] for r in (rejected or [])):
            return
        if plugin_hit(urllib.parse.urlsplit(u).path, urllib.parse.urlsplit(u).query, where):
            return
        word = institution_hit(" ".join((file_text(u), alt)), name)
        if word:
            if rejected is not None:
                rejected.append({"url": u, "word": word})
            return
        out.append({"url": u, "kind": kind, "name_match": bool(own & set(tokens(file_text(u) + " " + alt)))})
        if names_foreign_brand(page_url, name, file_text(u) + " " + alt):
            foreign.add(u)

    heads, homes = [], []
    for a, in_head, around, href, _ in p.imgs:
        src = a.get("src", "")
        if src.startswith("data:") or not src:
            src = a.get("data-src") or a.get("data-lazy-src") or ""
        text = " ".join(a.get(k, "") for k in ("src", "data-src", "alt", "class", "id")).lower()
        if in_head and src and not bad_word(text):
            if "logo" in text:
                heads.append((src, " ".join((a.get("alt", ""), a.get("class", ""), a.get("id", ""), around)), around))
            elif is_home_link(base, href) and not set(tokens(text)) & NOT_A_LOGO:
                homes.append((src, " ".join((a.get("alt", ""), a.get("class", ""), a.get("id", ""), around)), around))
    heads = heads or homes[:2]
    heads.sort(key=lambda h: (not bool(own & set(tokens(file_text(h[0]) + " " + h[1]))), not urllib.parse.urlsplit(h[0]).path.lower().endswith(".svg")))
    for s, ctx, around in heads:
        add(s, "header-img", ctx, around)
    for ref, sel in _css_logos(p.styles):
        if not bad_word(sel):
            add(ref, "header-css", sel, sel)
    for ref in _json_logos(p.ld):
        name_part = file_text(ref).lower()
        if ("logo" in name_part or own & set(tokens(name_part))) and not name_part.startswith("cropped-") and "favicon" not in name_part:
            add(ref, "jsonld-logo")
    shown = bool(out)

    def rels(a):
        return (a.get("rel") or "").lower().split()

    if not shown:
        touch = [a for a in p.links if any(r.startswith("apple-touch-icon") for r in rels(a)) and a.get("href")]
        for a in sorted(touch, key=lambda a: -_max_size(a.get("sizes", ""))):
            add(a["href"], "apple-touch-icon")
        icons = []
        for a in p.links:
            if "icon" in rels(a) or "shortcut" in rels(a):
                href = a.get("href", "")
                svg = href.lower().split("?")[0].endswith(".svg") or "svg" in a.get("type", "").lower()
                if href and (svg or _max_size(a.get("sizes", "")) >= MIN_ICON_PX):
                    icons.append((not svg, -_max_size(a.get("sizes", "")), href))
        for _, _, href in sorted(icons):
            add(href, "icon")
    og = p.metas.get("og:image") or p.metas.get("og:image:url")
    if og and "logo" in urllib.parse.urlsplit(og).path.rsplit("/", 1)[-1].lower():
        add(og, "og-image")
    for a, in_head, around, href, foot in p.imgs:
        src = a.get("src", "")
        if src.startswith("data:") or not src:
            src = a.get("data-src") or a.get("data-lazy-src") or ""
        text = " ".join(a.get(k, "") for k in ("src", "data-src", "alt", "class", "id")).lower()
        if src and not foot and "logo" in text and not bad_word(text):
            ctx = " ".join((a.get("alt", ""), a.get("class", ""), a.get("id", ""), around))
            if shown or own & set(tokens(file_text(src) + " " + ctx)):
                add(src, "logo-img", ctx, around)
    if out and out[0]["url"] in foreign:
        other = next((i for i, c in enumerate(out) if c["name_match"] and c["url"] not in foreign), None)
        if other is not None:
            out.insert(0, out.pop(other))
        else:
            out[0]["doubt"] = "name"
    return out


def sniff(head: bytes) -> str | None:
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head[:4] == b"GIF8":
        return "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[:4] == b"\x00\x00\x01\x00":
        return "ico"
    low = head.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if (low.startswith((b"<?xml", b"<svg", b"<!doctype svg")) or b"<svg" in low[:2048]) and b"<html" not in low[:2048]:
        return "svg"
    return None


def image_size(data: bytes, kind: str) -> tuple[int, int] | None:
    try:
        if kind == "png":
            return struct.unpack(">II", data[16:24])
        if kind == "gif":
            return struct.unpack("<HH", data[6:10])
        if kind == "ico":
            n = struct.unpack("<H", data[4:6])[0]
            dims = [((data[6 + 16 * i] or 256), (data[7 + 16 * i] or 256)) for i in range(n)]
            return max(dims, key=lambda d: d[0] * d[1]) if dims else None
        if kind == "webp":
            tag = data[12:16]
            if tag == b"VP8 ":
                return struct.unpack("<HH", data[26:30])[0] & 0x3FFF, struct.unpack("<HH", data[26:30])[1] & 0x3FFF
            if tag == b"VP8L":
                bits = struct.unpack("<I", data[21:25])[0]
                return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
            if tag == b"VP8X":
                return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
        if kind == "jpeg":
            i = 2
            while i + 9 <= len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                m = data[i + 1]
                if m in (0xFF, 0x01) or 0xD0 <= m <= 0xD8:
                    i += 1 if m == 0xFF else 2
                    continue
                if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return w, h
                i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    except (struct.error, IndexError):
        return None
    return None
