from __future__ import annotations

MAX_GROWTH = 0.25
YEARS = [2021, 2025]


def rate(latest: float | None, earlier: float | None) -> float | None:
    if not latest or not earlier:
        return None
    g = latest / earlier - 1
    return round(g, 4) if abs(g) <= MAX_GROWTH else None


def series(rec: dict | None) -> dict | None:
    if not rec or any(rec.get(str(y)) is None for y in YEARS):
        return None
    return {str(y): rec[str(y)] for y in YEARS}
