from __future__ import annotations

import json
import re
import shutil
import urllib.error
from datetime import date
from pathlib import Path

from ..core import fetch as fetch_core
from ..core.paths import RAW
from ..core.source import Source, SourceInfo
from ..core.store import atomic_write_text, load_interim

KRS_API = "https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/{krs}?rejestr=P&format=json"
HOMEPAGE = "https://prs.ms.gov.pl/krs/open-api"
TIMEOUT = 30
MAX_CONSECUTIVE_TRANSIENT = 15
STATUS_FLUSH_EVERY = 50

RULES = [
    "Source: National Court Register (Krajowy Rejestr Sądowy) Open API, current extract (OdpisAktualny) from the "
    "register of entrepreneurs (rejestr=P), fetched one company at a time with the pipeline's default client name.",
    "Targets: taxpayers from pl_mf_cit (excluding tax capital groups and rows flagged as natural-person partnerships) "
    "that pl_mf_wl placed in a powiat and that carry a 10-digit KRS number.",
    "Predominant activity is read from odpis.dane.dzial3.przedmiotDzialalnosci.przedmiotPrzewazajacejDzialalnosci[0] "
    "(kodDzial, kodKlasa, kodPodklasa, opis). The extract carries no PKD edition field; during the 2025-2026 transition "
    "period both PKD 2007 and PKD 2025 codes appear in KRS.",
    "Permanent refusals (HTTP 404, e.g. public hospitals registered in the register of associations rejestr=S rather "
    "than rejestr=P) are remembered in status.json and not re-requested. HTTP 429 stops the fetch.",
]


class RateLimitError(RuntimeError):
    pass


def valid_krs(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    s = value.strip()
    return s if re.fullmatch(r"\d{10}", s) else None


def parse_extract(doc: object) -> dict | None:
    if not isinstance(doc, dict):
        return None
    dz3 = ((doc.get("odpis") or {}).get("dane") or {}).get("dzial3")
    if not isinstance(dz3, dict):
        return None
    pd = dz3.get("przedmiotDzialalnosci")
    if not isinstance(pd, dict):
        return None
    przew = pd.get("przedmiotPrzewazajacejDzialalnosci")
    if isinstance(przew, list):
        item = przew[0] if przew else None
    elif isinstance(przew, dict):
        item = przew
    else:
        item = None
    if not isinstance(item, dict):
        return None

    raw_div = str(item.get("kodDzial") or "").strip()
    if re.fullmatch(r"\d", raw_div):
        raw_div = "0" + raw_div
    if not re.fullmatch(r"\d{2}", raw_div):
        return None

    klasa = str(item.get("kodKlasa") or "").strip()
    podklasa = str(item.get("kodPodklasa") or "").strip().upper()
    if klasa and podklasa:
        pkd = f"{raw_div}.{klasa}.{podklasa}"
    elif klasa:
        pkd = f"{raw_div}.{klasa}"
    else:
        pkd = raw_div

    opis = item.get("opis")
    description = re.sub(r"\s+", " ", opis).strip() if isinstance(opis, str) and opis.strip() else None
    return {"pkd": pkd, "division": raw_div, "description": description}


def select_targets(taxpayers: list[dict], entities: dict[str, dict]) -> list[tuple[str, str]]:
    rev_by_nip: dict[str, float | None] = {}
    for row in taxpayers:
        if row.get("person_name"):
            continue
        nip = row.get("nip")
        if not nip:
            continue
        rev = row.get("revenue")
        if nip not in rev_by_nip:
            rev_by_nip[nip] = rev
        elif rev is not None:
            rev_by_nip[nip] = (rev_by_nip[nip] or 0) + rev

    picked: list[tuple[bool, float, str, str]] = []
    for nip, rev in rev_by_nip.items():
        ent = entities.get(nip)
        if not ent or not ent.get("teryt_powiat"):
            continue
        krs = valid_krs(ent.get("krs"))
        if not krs:
            continue
        picked.append((rev is None, -(rev or 0.0), nip, krs))
    picked.sort()
    return [(nip, krs) for _, _, nip, krs in picked]


class PlKrsPkd(Source):
    info = SourceInfo(
        id="pl_krs_pkd",
        title="National Court Register (KRS): predominant activity (PKD) of large CIT taxpayers",
        publisher="Ministerstwo Sprawiedliwości (Krajowy Rejestr Sądowy, Open API)",
        homepage=HOMEPAGE,
        license="Public sector information, reuse free of charge (KRS Open API, Ministry of Justice)",
        description="Current extract (OdpisAktualny, register of entrepreneurs) from the National Court Register "
        "Open API for each large CIT taxpayer with a KRS number placed in a powiat: predominant PKD activity code, "
        "division and description.",
        used_for=["Powiat panel: largest companies by industry in the Work section"],
        attribution="Source: Ministerstwo Sprawiedliwości, Krajowy Rejestr Sądowy (Otwarte API KRS). "
        "Processed by Hexa Poland.",
    )

    @property
    def _status_path(self) -> Path:
        return self.raw_dir / "status.json"

    def _load_status(self) -> dict:
        p = self._status_path
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    def _save_status(self, status: dict) -> None:
        atomic_write_text(self._status_path, json.dumps(status, indent=1, sort_keys=True))

    def _targets(self) -> list[tuple[str, str]]:
        taxpayers = load_interim("pl_mf_cit")["taxpayers"]
        entities = load_interim("pl_mf_wl")["entities"]
        return select_targets(taxpayers, entities)

    def _seed_from_cit_logos(self, krs_list: list[str]) -> int:
        other_dir = RAW / "pl_cit_logos"
        other_manifest_path = other_dir / "manifest.json"
        if not (other_dir / "krs").exists() or not other_manifest_path.exists():
            return 0
        other_manifest = json.loads(other_manifest_path.read_text(encoding="utf-8"))
        manifest = fetch_core.read_manifest(self.id)
        copied = 0
        for krs in krs_list:
            rel = f"krs/{krs}.json"
            dest = self.raw_dir / rel
            if dest.exists():
                continue
            src = other_dir / rel
            meta = other_manifest.get(rel)
            if not src.exists() or src.stat().st_size == 0 or not meta:
                continue
            if meta.get("url") != KRS_API.format(krs=krs):
                continue
            try:
                json.loads(src.read_text(encoding="utf-8"))
            except ValueError:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            manifest[rel] = dict(meta)
            copied += 1
        if copied:
            atomic_write_text(fetch_core.manifest_path(self.id), json.dumps(manifest, indent=2, sort_keys=True))
        return copied

    def fetch(self, force: bool = False) -> None:
        targets = self._targets()
        krs_list = list(dict.fromkeys(krs for _, krs in targets))
        seeded = 0 if (force or self.offline) else self._seed_from_cit_logos(krs_list)
        if seeded:
            print(f"    pl_krs_pkd: seeded {seeded} cached extracts from pl_cit_logos", flush=True)

        status = self._load_status()
        dirty = 0
        cached = fetched = refused = skipped_refused = 0
        consec_transient = 0
        today = date.today().isoformat()

        try:
            for idx, krs in enumerate(krs_list, 1):
                rel = f"krs/{krs}.json"
                dest = self.raw_dir / rel
                if dest.exists() and not force:
                    cached += 1
                    continue
                st = status.get(rel)
                if st and not force and not st.get("transient"):
                    skipped_refused += 1
                    continue
                url = KRS_API.format(krs=krs)
                if self.offline:
                    raise fetch_core.OfflineError(f"--offline: {self.id}/{rel} is not cached ({url})")
                try:
                    fetch_core.download(self.id, url, rel, timeout=TIMEOUT, force=force)
                    fetched += 1
                    consec_transient = 0
                    if rel in status:
                        del status[rel]
                        dirty += 1
                except urllib.error.HTTPError as exc:
                    code = exc.code
                    retry_after = (getattr(exc, "headers", None) or {}).get("Retry-After")
                    exc.close()
                    if code == 429:
                        status[rel] = {"url": url, "reason": f"HTTP 429 (Retry-After: {retry_after})", "code": 429,
                                       "transient": True, "date": today}
                        dirty += 1
                        raise RateLimitError(
                            f"pl_krs_pkd: HTTP 429 at {idx}/{len(krs_list)} ({krs}, Retry-After={retry_after}); stopping"
                        ) from None
                    transient = code >= 500
                    status[rel] = {"url": url, "reason": f"HTTP {code}", "code": code, "transient": transient, "date": today}
                    dirty += 1
                    refused += 1
                    if transient:
                        consec_transient += 1
                        if consec_transient >= MAX_CONSECUTIVE_TRANSIENT:
                            raise RuntimeError(
                                f"pl_krs_pkd: {consec_transient} consecutive transient errors (last HTTP {code}); stopping"
                            ) from None
                    else:
                        consec_transient = 0
                except (urllib.error.URLError, OSError, ValueError, TimeoutError) as exc:
                    status[rel] = {"url": url, "reason": f"unreachable ({type(exc).__name__})", "code": None,
                                   "transient": True, "date": today}
                    dirty += 1
                    refused += 1
                    consec_transient += 1
                    if consec_transient >= MAX_CONSECUTIVE_TRANSIENT:
                        raise RuntimeError(
                            f"pl_krs_pkd: {consec_transient} consecutive transport errors (last {type(exc).__name__}); stopping"
                        ) from None

                if dirty >= STATUS_FLUSH_EVERY:
                    self._save_status(status)
                    dirty = 0
                if idx % 100 == 0:
                    print(
                        f"    pl_krs_pkd: {idx}/{len(krs_list)} "
                        f"(cached {cached}, fetched {fetched}, refused {refused}, prev_refused {skipped_refused})",
                        flush=True,
                    )
        finally:
            if dirty:
                self._save_status(status)

        print(
            f"    pl_krs_pkd: done {len(krs_list)} KRS "
            f"(cached {cached}, fetched {fetched}, refused {refused}, prev_refused {skipped_refused})",
            flush=True,
        )

    def process(self) -> dict:
        targets = self._targets()
        status = self._load_status()
        entries: dict[str, dict] = {}
        used_files: set[str] = set()
        counts = {
            "targets": len(targets),
            "parsed": 0,
            "missing_file": 0,
            "refused_404": 0,
            "refused_other": 0,
            "empty_extract": 0,
            "no_predominant": 0,
        }
        for nip, krs in targets:
            rel = f"krs/{krs}.json"
            path = self.raw_dir / rel
            if not path.exists():
                st = status.get(rel)
                if st and st.get("code") == 404:
                    counts["refused_404"] += 1
                elif st:
                    counts["refused_other"] += 1
                else:
                    counts["missing_file"] += 1
                continue
            used_files.add(rel)
            raw_text = path.read_text(encoding="utf-8", errors="replace").strip()
            if not raw_text:
                counts["empty_extract"] += 1
                continue
            try:
                doc = json.loads(raw_text)
            except ValueError:
                counts["empty_extract"] += 1
                continue
            parsed = parse_extract(doc)
            if parsed is None:
                counts["no_predominant"] += 1
                continue
            entries[nip] = parsed
            counts["parsed"] += 1

        return {
            "vintage": f"KRS Otwarte API (OdpisAktualny, rejestr P), {date.today().isoformat()}",
            "rules": RULES,
            "entries": entries,
            "counts": counts,
            "_files": sorted(used_files),
        }
