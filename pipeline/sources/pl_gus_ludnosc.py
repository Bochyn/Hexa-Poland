from __future__ import annotations

import io
import re
import zipfile

from ..core import teryt
from ..core.source import Source, SourceInfo
from ..core.xlsx import Book, XlsBook, num

BASE = "https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/"
ZIP_URL = BASE + "5468/6/41/1/ludnosc_stan_i_struktura_30.06.2026.zip"
ZIP_FILE = "ludnosc_stan_i_struktura_30.06.2026.zip"
AREA_URL = BASE + "5468/7/23/1/powierzchnia_i_ludnosc_w_przekroju_terytorialnym_2026_2.xlsx"
AREA_FILE = "powierzchnia_i_ludnosc_2026.xlsx"
POPULATION_DATE = "2026-06-30"

AGE_GROUPS = [f"{a}-{a + 4}" for a in range(0, 75, 5)] + ["75+"]
_BAND = re.compile(r"(\d+)\s*-\s*(\d+)$")
_OPEN = re.compile(r"(75|80|85)\s+i\s+więcej")
_CODE = re.compile(r"\d{7}")
_AREA_CODE = re.compile(r"(\d{6}) ([123])")


def gmina_rows(rows: list[dict], col: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        code = r.get("B", "")
        if _CODE.fullmatch(code) and code[6] in "123":
            out[teryt.valid_gmina(code)] = int(r[col])
    return out


def age_blocks(rows: list[dict]) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    cur: list[int] | None = None
    for r in rows:
        code = r.get("B", "")
        if _CODE.fullmatch(code):
            cur = out.setdefault(code, [0] * 16) if code[6] in "123" else None
            continue
        if cur is None:
            continue
        a = re.sub(r"\s+", " ", r.get("A", ""))
        m = _BAND.match(a.replace(" - ", "-").replace(" -", "-").replace("- ", "-"))
        o = _OPEN.match(a)
        if m and int(m.group(2)) - int(m.group(1)) == 4:
            cur[min(int(m.group(1)) // 5, 15)] += int(r["C"])
        elif o:
            cur[min(int(o.group(1)) // 5, 15)] += int(r["C"])
    return out


def area_km2(rows: list[dict]) -> dict[str, float]:
    out = {}
    for r in rows:
        m = _AREA_CODE.fullmatch(r.get("A", ""))
        if m:
            out[teryt.valid_gmina(m.group(1) + m.group(2))] = round(int(r["C"]) / 100, 2)
    return out


class PlGusLudnosc(Source):
    info = SourceInfo(
        id="pl_gus_ludnosc",
        title="Population and structure of Poland, 30 June 2026",
        publisher="GUS (Główny Urząd Statystyczny)",
        homepage="https://stat.gov.pl/obszary-tematyczne/ludnosc/ludnosc/",
        license="GUS, CC BY 4.0",
        description="Residents of every gmina on 30.06.2026 (Tabl. 11), 5-year age groups per gmina "
        "(Tabl. 12), national total (Tabl. 1) and gmina area (Tabl. 19 of the area and population publication).",
        used_for=["Gmina population and density", "Age structure of citizens"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(ZIP_URL, ZIP_FILE, force=force, expect_binary=True)
        self.download(AREA_URL, AREA_FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        with zipfile.ZipFile(self.raw_dir / ZIP_FILE) as zf:
            pop = gmina_rows(Book(io.BytesIO(zf.read("tabela11.xlsx"))).rows("tabela11"), "C")
            nat = XlsBook(zf.read("tabela01.xls"))
            national = next(
                int(r["B"]) for r in nat.rows("Tabl. 1") if r.get("A", "").replace(" ", "").upper().startswith("POLSKA")
            )
            ages = XlsBook(zf.read("tabela12.xls"))
            age5: dict[str, list[int]] = {}
            for sheet in ages.sheet_names():
                age5.update(age_blocks(ages.rows(sheet)))
        area = area_km2(Book(self.raw_dir / AREA_FILE).rows("Tabl. 19"))
        bad_age = [g for g, v in age5.items() if len(v) != 16 or sum(v) != pop.get(g)]
        if bad_age:
            raise ValueError(f"age groups do not add up to the gmina population: {bad_age[:5]}")
        gminas = {
            g: {"population": pop[g], "area_km2": area.get(g), "age5": age5.get(g)} for g in sorted(pop)
        }
        return {
            "vintage": "GUS Ludność. Stan i struktura 30.06.2026; powierzchnia z publikacji 2026",
            "population_date": POPULATION_DATE,
            "national": {"population": national, "date": POPULATION_DATE, "gmina_sum": sum(pop.values())},
            "age_groups": AGE_GROUPS,
            "gminas": gminas,
            "rules": [
                "Gminas are TERYT 7 rows of Tabl. 11 with type digit 1, 2 or 3 (2,479). City districts "
                "(type 8 and 9) are skipped: their residents are already in the city gmina.",
                "age5 lists residents by 5-year groups (75+ is one group: small gminas are not split further) in the order of age_groups (0-4 ... 70-74, 75+) and "
                "always adds up to the gmina population (checked while processing).",
                "National total is the 'P O L S K A' row of Tabl. 1; it equals the sum over gminas.",
                "area_km2 is Tabl. 19 'w ha' / 100 (2026 publication; reference date not printed, "
                "normally 1 January). null where a gmina is not in that table.",
            ],
            "_files": [ZIP_FILE, AREA_FILE],
        }
