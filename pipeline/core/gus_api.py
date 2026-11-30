from __future__ import annotations

import json
import os
import re
import time
import urllib.error

from . import fetch
from .store import atomic_write_text

DBW_URL = "https://api-dbw.stat.gov.pl/api/variable/variable-data-section"
BDL_URL = "https://bdl.stat.gov.pl/api/v1/data/by-variable"
DBW_PAGE = 5000
BDL_PAGE = 100
BDL_BUDGET = 120
BDL_BUDGET_MAX = 300


class BdlBudgetExceeded(RuntimeError):
    pass


class BdlRateLimited(RuntimeError):
    def __init__(self, retry_after: int | None):
        super().__init__(f"BDL answered 429 (Retry-After: {retry_after} s)")
        self.retry_after = retry_after


def budget() -> int:
    try:
        wanted = int(os.environ.get("BDL_BUDGET", BDL_BUDGET))
    except ValueError:
        wanted = BDL_BUDGET
    return max(0, min(wanted, BDL_BUDGET_MAX))


def _counter_path():
    return fetch.RAW / ".bdl_calls.json"


def _read_counter() -> dict:
    p = _counter_path()
    return json.loads(p.read_text()) if p.exists() else {"calls": 0}


def _write_counter(state: dict) -> None:
    _counter_path().parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(_counter_path(), json.dumps(state, indent=2, sort_keys=True))


def _json(path) -> dict:
    return json.loads(path.read_text())


def dbw_rows(source, variable: int, section: int, year: int, period: int = 282) -> list[dict]:
    rows: list[dict] = []
    page = 0
    while True:
        url = (
            f"{DBW_URL}?id-zmienna={variable}&id-przekroj={section}&id-rok={year}&id-okres={period}"
            f"&ile-na-stronie={DBW_PAGE}&numer-strony={page}&lang=pl"
        )
        chunk = _json(source.download(url, f"dbw/{variable}_{section}_{year}_{period}_p{page}.json")).get("data") or []
        rows += chunk
        if len(chunk) < DBW_PAGE:
            return rows
        page += 1


def _bdl_page(source, url: str, rel: str) -> dict:
    cached = (fetch.RAW / source.id / rel).exists()
    key = os.environ.get("GUS_BDL_KEY")
    if not cached:
        state = _read_counter()
        if state.get("blocked_until", 0) > time.time():
            raise BdlRateLimited(int(state["blocked_until"] - time.time()))
        if state["calls"] >= budget():
            raise BdlBudgetExceeded(f"BDL budget of {budget()} calls used up")
        state["calls"] += 1
        _write_counter(state)
    try:
        return _json(source.download(url, rel, headers={"X-ClientId": key} if key else None))
    except urllib.error.HTTPError as exc:
        if exc.code != 429:
            raise
        m = re.match(r"\s*(\d+)", exc.headers.get("Retry-After") or "")
        retry = int(m.group(1)) if m else None
        state = _read_counter()
        state["blocked_until"] = time.time() + (retry if retry is not None else 3600)
        _write_counter(state)
        exc.close()
        raise BdlRateLimited(retry) from exc


def bdl_rows(source, var_id: int, unit_level: int, year: int) -> list[dict]:
    rows: list[dict] = []
    page = 0
    while True:
        url = (
            f"{BDL_URL}/{var_id}?unit-level={unit_level}&year={year}&page-size={BDL_PAGE}&page={page}&format=json"
        )
        data = _bdl_page(source, url, f"bdl/{var_id}_L{unit_level}_{year}_p{page}.json")
        rows += data.get("results") or []
        if (page + 1) * BDL_PAGE >= int(data.get("totalRecords") or 0):
            return rows
        page += 1
