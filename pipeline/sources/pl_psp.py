from __future__ import annotations

import json

from ..core import teryt, xlsx
from ..core.paths import INTERIM
from ..core.source import Source, SourceInfo

FILES = {
    "2024": ("https://api.dane.gov.pl/resources/64753/file", "psp_2024.xlsx"),
    "2025": ("https://api.dane.gov.pl/resources/1355290/file", "psp_2025.xlsx"),
}
WEATHER = ("Silne wiatry", "Opady deszczu", "Opady śniegu", "Przybory wód")
TEXT_COLUMNS = ("A", "B", "C", "D")


def read_rows(book: xlsx.Book) -> list[dict]:
    rows = book.rows(book.sheet_names()[0])
    header = {col: text for col, text in rows[0].items() if col != "_r" and col not in TEXT_COLUMNS}
    return [
        {"code": r["A"], "name": r.get("D", ""), "counts": {name: xlsx.num(r.get(col)) for col, name in header.items()}}
        for r in rows[1:]
    ]


def assign_rows(rows: list[dict], gminas: list[dict]) -> dict[str, dict]:
    by6 = {g["geoid"][:6]: g["geoid"] for g in gminas}
    by_name: dict[tuple[str, str], list[str]] = {}
    for g in gminas:
        by_name.setdefault((g["powiat"], g["name"]), []).append(g["geoid"])
    repeated = {c for c in (r["code"] for r in rows) if sum(x["code"] == c for x in rows) > 1}
    out: dict[str, dict] = {}
    for r in rows:
        code = r["code"]
        if code in repeated:
            hits = by_name.get((code[:4], r["name"]), [])
            if len(hits) != 1:
                raise ValueError(f"repeated code {code} ({r['name']!r}) not resolvable by name: {hits}")
            geoid = hits[0]
        elif code in by6:
            geoid = by6[code]
        elif teryt.is_city_powiat(code[:4]) and code[:4] + "01" in by6:
            geoid = by6[code[:4] + "01"]
        else:
            raise ValueError(f"unmatched PSP code {code} ({r['name']!r})")
        acc = out.setdefault(geoid, {})
        for k, v in r["counts"].items():
            if v is None:
                acc.setdefault(k, None)
            else:
                acc[k] = (acc.get(k) or 0) + v
    return out


class PlPsp(Source):
    info = SourceInfo(
        id="pl_psp",
        title="PSP interventions by gmina (table 27)",
        publisher="Komenda Główna Państwowej Straży Pożarnej (dane.gov.pl)",
        homepage="https://dane.gov.pl",
        license="CC BY 4.0",
        description="Fire brigade interventions per gmina and category, 2024 and 2025 (SWD PSP statistics, table 27).",
        used_for=["Hazards lens (weather interventions)"],
    )

    def fetch(self, force: bool = False) -> None:
        for url, name in FILES.values():
            self.download(url, name, force=force, expect_binary=True)

    def process(self) -> dict:
        prg = json.loads((INTERIM / "pl_prg.json").read_text())["data"]["counties"]
        gminas = [{"geoid": g["geoid"], "name": g["name"], "powiat": g["powiat"]} for g in prg]
        result: dict[str, dict] = {g["geoid"]: {} for g in gminas}
        categories: list[str] = []
        for year, (_, name) in FILES.items():
            rows = read_rows(xlsx.Book(self.raw_dir / name))
            categories = list(rows[0]["counts"])
            by_gmina = assign_rows(rows, gminas)
            for geoid in result:
                counts = by_gmina.get(geoid)
                if counts is not None:
                    counts = {**counts, "weather": sum(counts[c] for c in WEATHER) if all(counts[c] is not None for c in WEATHER) else None}
                result[geoid][year] = counts
        return {
            "vintage": "KG PSP SWD statistics, table 27, 2024 and 2025",
            "categories": categories,
            "gminas": result,
            "rules": [
                "Source rows carry a 6-digit TERYT without the type digit; it is matched to the 7-digit PRG gmina code (unique per 6 digits).",
                "2024 lists city districts (Warszawa 19 rows, Wrocław 6, Łódź 6, Kraków 5, ...) under their own codes; "
                "they are summed into the city gmina (powiat code + '01').",
                "Two 2024 rows repeat a code of another gmina (060303 Chełm/Sawin, 200209 Grabówka/Supraśl); "
                "they are assigned by gmina name within the powiat.",
                "weather = Silne wiatry + Opady deszczu + Opady śniegu + Przybory wód. Counts are interventions as published.",
                "A gmina absent from a year's file (Szczawa 1207132 in 2025) is null for that year, never 0.",
            ],
            "_files": [n for _, n in FILES.values()],
        }
