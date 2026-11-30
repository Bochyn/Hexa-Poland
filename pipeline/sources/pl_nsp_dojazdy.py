from __future__ import annotations

from collections import defaultdict

from ..core import teryt
from ..core.source import Source, SourceInfo
from ..core.xlsx import Book, num

URL = (
    "https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/"
    "6536/9/2/1/macierz_przeplywow_ludnosci_zwiazanych_z_zatrudnieniem.xlsx"
)
FILE = "macierz.xlsx"
CENSUS_DATE = "2021-03-31"


def gmina_of(code: str) -> str:
    code = teryt.valid_gmina(code)
    return code[:6] + "3" if code[6] in "45" else code


def aggregate(flows: list[tuple[str, str, int]], out_all: dict, in_all: dict) -> dict:
    pair: dict[tuple[str, str], int] = defaultdict(int)
    internal: dict[str, int] = defaultdict(int)
    for a, b, n in flows:
        ga, gb = gmina_of(a), gmina_of(b)
        if ga == gb:
            internal[ga] += n
        else:
            pair[(ga, gb)] += n
    out, inn = defaultdict(int), defaultdict(int)
    for u, n in out_all.items():
        out[gmina_of(u)] += n
    for u, n in in_all.items():
        inn[gmina_of(u)] += n
    gminas = {}
    for g in sorted(set(out) | set(inn)):
        i = internal.get(g, 0)
        gminas[g] = {"out": out.get(g, 0) - i, "in": inn.get(g, 0) - i, "internal": i}
    return {"gminas": gminas, "flows": [[a, b, n] for (a, b), n in sorted(pair.items())]}


class PlNspDojazdy(Source):
    info = SourceInfo(
        id="pl_nsp_dojazdy",
        title="Commuting to work, NSP 2021 (flow matrix)",
        publisher="GUS (Główny Urząd Statystyczny)",
        homepage="https://stat.gov.pl/spisy-powszechne/nsp-2021/",
        license="GUS, CC BY 4.0",
        description="Employees by gmina of residence and gmina of work (flows of 3 or more people), "
        "plus totals of outgoing and incoming commuters per unit.",
        used_for=["Commute lens", "Metropolitan areas", "Citizens commute rows"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        book = Book(self.raw_dir / FILE)
        flows = [
            (r["A"], r["C"], num(r["E"]))
            for r in book.rows("Macierz przepływów")
            if len(r.get("A", "")) == 7 and r["A"].isdigit()
        ]
        out_all = {r["A"]: num(r["C"]) for r in book.rows("Wyjeżdżający z gmin") if len(r.get("A", "")) == 7}
        in_all = {r["A"]: num(r["C"]) for r in book.rows("Przyjeżdżający do gmin") if len(r.get("A", "")) == 7}
        agg = aggregate(flows, out_all, in_all)
        for g in agg["gminas"].values():
            g["employees_resident"] = None
        return {
            "vintage": "NSP 2021, stan 31.03.2021",
            "census_date": CENSUS_DATE,
            "unit_flows_total": sum(n for _, _, n in flows),
            "commuters_total": sum(out_all.values()),
            **agg,
            "rules": [
                "Source: matrix of employment-related flows, residence gmina -> work gmina; GUS omits flows "
                "of fewer than 3 people, so `flows` is a lower bound. `out` and `in` come from the "
                "'Wyjeżdżający' / 'Przyjeżdżający' sheets and include those small flows.",
                "Urban-rural gminas are two units in the matrix (town type 4, rural part type 5); they are "
                "merged into the gmina (type 3). Commuters between the two parts are `internal`, not in out or in "
                "(counted from the matrix, so flows under 3 people stay in out and in).",
                "Gmina codes are those of March 2021 (2,477 gminas). 72 differ from the 2026 codes of pl_gus_ludnosc "
                "(mostly rural type 2 that became urban-rural type 3 after a town was created) and two gminas "
                "created later are absent: join on the first 6 digits.",
                "employees_resident is null: the workbook has no count of employees living in a gmina. "
                "Use pl_gus_praca (working residents, Tabl. 29) for a denominator.",
            ],
            "_files": [FILE],
        }
