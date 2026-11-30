from __future__ import annotations

import zipfile
from collections import defaultdict

from ..core import dbf
from ..core.source import Source, SourceInfo

PAGE = "https://www.gov.pl/web/finanse/bazy-danych8"
FILES = {
    "rb27s_2025.zip": "https://www.gov.pl/attachment/f98752f2-176a-4be1-910f-8aca6ffd9044",
    "rb28s_2025.zip": "https://www.gov.pl/attachment/1eb59fb5-ab95-4f0d-8d62-4ef07c1a9910",
    "rbz_2025.zip": "https://www.gov.pl/attachment/7ed5e4aa-50a5-46f7-a32e-337675319a8b",
    "opis_struktury_sprawozdan_v10_5.zip": "https://www.gov.pl/attachment/47cd8c80-0e14-41ec-8c13-0d7f21003630",
}
INCOME = ("rb27s_2025.zip", "Rb27S.dbf")
SPENDING = ("rb28s_2025.zip", "Rb28S.dbf")
DEBT = ("rbz_2025.zip", "RbZ.dbf")
TRANSFER_PARS = ("2310", "2320", "6610", "6620")
EXPECTED = {"powiat": 314, "city": 66}
TYPES = ("gmina", "city", "powiat", "voivodeship", "union")

BLOCK_KEYS = ("income", "spending", "capital_spending", "pit_share", "cit_share", "debt", "transfers_in", "transfers_out")


def classify(gt: str, pt: str, gk: str) -> str:
    if gt == "Z":
        return "union"
    if gt in ("1", "2", "3") and gk != "00":
        return "gmina"
    if gt == "0" and gk == "00":
        return {"0": "voivodeship", "1": "powiat", "2": "city"}[pt]
    raise ValueError(f"unknown unit type GT={gt!r} PT={pt!r} GK={gk!r}")


def _grosze(v: float) -> int:
    return round(v * 100)


def _add(d: dict, key, v: float | None) -> None:
    if v is not None:
        d[key] = d.get(key, 0) + _grosze(v)


def _scan(zip_path, member: str, columns: list[str], on_row) -> None:
    with zipfile.ZipFile(zip_path) as z, z.open(member) as f:
        for row in dbf.records(f, columns):
            on_row(row)


def _unit(r: dict) -> tuple:
    return (r["WK"], r["PK"], r["GK"], r["GT"], r["PT"])


class Units:
    def __init__(self):
        self.acc: dict[tuple, dict[float, dict]] = defaultdict(lambda: defaultdict(dict))
        self.by_type: dict[str, dict[str, int]] = defaultdict(dict)

    def latest(self) -> dict[tuple, dict]:
        out = {}
        for u, versions in self.acc.items():
            out[u] = versions[max(versions)]
        return out


def read_income(path) -> Units:
    units = Units()

    def row(r):
        u = _unit(r)
        kind = classify(r["GT"], r["PT"], r["GK"])
        v = r["R4"]
        _add(units.by_type[kind], "income", v)
        if kind in ("union", "voivodeship"):
            return
        a = units.acc[u][r["WERSJA"]]
        par = r["PAR"] + r["PAR4"]
        a.setdefault("income", 0)
        _add(a, "income", v)
        if par == "0010":
            _add(a, "pit_share", v)
        elif par == "0020":
            _add(a, "cit_share", v)
        if par in TRANSFER_PARS:
            _add(a, "transfers_in", v)

    _scan(path, INCOME[1], ["WK", "PK", "GK", "GT", "PT", "WERSJA", "PAR", "PAR4", "R4"], row)
    return units


def read_spending(path) -> Units:
    units = Units()

    def row(r):
        u = _unit(r)
        kind = classify(r["GT"], r["PT"], r["GK"])
        v = r["R4"]
        _add(units.by_type[kind], "spending", v)
        if kind in ("union", "voivodeship"):
            return
        a = units.acc[u][r["WERSJA"]]
        par = r["PAR"] + r["PAR4"]
        a.setdefault("spending", 0)
        _add(a, "spending", v)
        if r["PAR"][:1] == "6":
            _add(a, "capital_spending", v)
        if par in TRANSFER_PARS:
            _add(a, "transfers_out", v)
        div = a.setdefault("divisions", {})
        _add(div, r["DZIAL"], v)

    _scan(path, SPENDING[1], ["WK", "PK", "GK", "GT", "PT", "WERSJA", "DZIAL", "PAR", "PAR4", "R4"], row)
    return units


def read_debt(path) -> Units:
    units = Units()

    def row(r):
        kind = classify(r["GT"], r["PT"], r["GK"])
        if kind in ("union", "voivodeship"):
            return
        _add(units.acc[_unit(r)][r["WERSJA"]], "debt", r["E"])

    _scan(path, DEBT[1], ["WK", "PK", "GK", "GT", "PT", "WERSJA", "E"], row)
    return units


def merge(*parts: dict[tuple, dict]) -> dict[tuple, dict]:
    out: dict[tuple, dict] = defaultdict(dict)
    for part in parts:
        for u, a in part.items():
            out[u].update(a)
    return out


def _zl(g: int | None) -> float | None:
    return None if g is None else round(g / 100, 2)


def _block(a: dict | None) -> dict | None:
    if a is None:
        return None
    out = {k: _zl(a.get(k)) for k in BLOCK_KEYS}
    out["divisions"] = {k: _zl(v) for k, v in sorted(a["divisions"].items())} if a.get("divisions") else None
    return out


def _sum_blocks(accs: list[dict]) -> dict | None:
    if not accs:
        return None
    s: dict = {}
    for a in accs:
        for k in BLOCK_KEYS:
            if a.get(k) is not None:
                s[k] = s.get(k, 0) + a[k]
        for d, v in (a.get("divisions") or {}).items():
            s.setdefault("divisions", {})
            s["divisions"][d] = s["divisions"].get(d, 0) + v
    return _block(s)


def aggregate(latest: dict[tuple, dict]) -> tuple[dict, dict]:
    counties: dict[str, tuple[str, dict]] = {}
    gminas: dict[str, list[dict]] = defaultdict(list)
    for (wk, pk, gk, gt, pt), a in latest.items():
        kind = classify(gt, pt, gk)
        if kind in ("powiat", "city"):
            counties[wk + pk] = (kind, a)
        elif kind == "gmina":
            gminas[wk + pk].append(a)
    stray = set(gminas) - set(counties)
    if stray:
        raise ValueError(f"gminas in powiats that have no county unit: {sorted(stray)}")
    powiaty = {}
    for t in sorted(counties):
        kind, a = counties[t]
        powiaty[t] = {
            "county": _block(a),
            "gminas": _sum_blocks(gminas.get(t, [])),
            "city": kind == "city",
            "n_gminas": len(gminas.get(t, [])),
        }
    included = list(a for _, a in counties.values()) + [a for g in gminas.values() for a in g]
    total = _sum_blocks(included)
    return powiaty, total


class PlMfJst(Source):
    info = SourceInfo(
        id="pl_mf_jst",
        title="Budgets of local governments 2025",
        publisher="Ministerstwo Finansów (Ministry of Finance), Sprawozdania budżetowe, published on gov.pl",
        homepage=PAGE,
        license="Public information (Ministry of Finance, source cited)",
        description="Annual 2025 budget reports of gminas, cities with powiat rights and powiats: incomes (Rb-27S), "
        "expenditures (Rb-28S) and debt (Rb-Z), summed per powiat.",
        used_for=["Powiat budgets (income, spending, investment, debt, transfers)"],
    )

    def fetch(self, force: bool = False) -> None:
        for rel, url in FILES.items():
            self.download(url, rel, force=force, expect_binary=True)

    def process(self) -> dict:
        d = self.raw_dir
        inc, spe, debt = read_income(d / INCOME[0]), read_spending(d / SPENDING[0]), read_debt(d / DEBT[0])
        latest = merge(inc.latest(), spe.latest(), debt.latest())
        by_type_raw = {k: {**inc.by_type.get(k, {}), **spe.by_type.get(k, {})} for k in TYPES}
        powiaty, total = aggregate(latest)
        n_city = sum(1 for p in powiaty.values() if p["city"])
        n_powiat = len(powiaty) - n_city
        if (n_powiat, n_city) != (EXPECTED["powiat"], EXPECTED["city"]):
            raise ValueError(f"expected 314 land powiats and 66 cities with powiat rights, found {n_powiat} and {n_city}")
        gmina_keys = [u for u in latest if classify(u[3], u[4], u[2]) == "gmina"]
        by_type = {k: {m: _zl(v) for m, v in by_type_raw[k].items()} for k in TYPES}
        return {
            "vintage": "MF Sprawozdania budżetowe JST, roczne za 2025 (stan na 31.12.2025)",
            "document": "Rb-27S, Rb-28S, Rb-Z; strona: " + PAGE,
            "powiaty": powiaty,
            "national": {
                "included": total,
                "n_gminas": len(gmina_keys),
                "n_powiaty": n_powiat,
                "n_cities": n_city,
                "all_rows_by_unit_type": by_type,
            },
            "rules": [
                "Amounts are in PLN, rounded to 0.01 (sums are made in grosze). A figure for which the unit has no row "
                "is null, never 0.",
                "Unit type from the DBF columns: GT 1/2/3 with GK != 00 is a gmina; GT 0, PT 1, GK 00 a land powiat; "
                "GT 0, PT 2, GK 00 a city with powiat rights (it reports once and is kept in the 'county' block, with "
                "no 'gminas' block); GT 0, PT 0 a voivodeship; GT Z a związek. Voivodeships and związki are left out. "
                "Powiat TERYT is WK + PK.",
                "income = sum of Rb-27S column R4 (dochody wykonane, execution) over all rows; spending = sum of "
                "Rb-28S column R4 (wydatki wykonane) over all rows. Both are gross (transfers between local "
                "governments are not netted out).",
                "capital_spending = Rb-28S R4 in paragraphs 6xx (wydatki majątkowe; PAR starting with 6).",
                "pit_share = Rb-27S R4 in paragraph 0010 (share in PIT), cit_share = paragraph 0020 (share in CIT).",
                "transfers_in = Rb-27S R4 in paragraphs 2310, 2320, 6610, 6620; transfers_out = the same paragraphs in "
                "Rb-28S R4. Paragraphs 6610 and 6620 are also inside capital_spending.",
                "divisions = Rb-28S R4 summed per DZIAL (division of the budget classification), code only; the "
                "publisher's files carry no division names.",
                "debt = Rb-Z column E (total liabilities, 31.12.2025).",
                "'gminas' is the sum of the gminas of a land powiat; 'county' is the starostwo alone. When a unit "
                "has several report versions (WERSJA), the highest one is used.",
            ],
            "_files": list(FILES),
        }
