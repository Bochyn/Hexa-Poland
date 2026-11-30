from __future__ import annotations

import csv
import io
import zipfile

from ..core.source import Source, SourceInfo

URL = "https://cordis.europa.eu/data/cordis-HORIZONprojects-csv.zip"
FILE = "cordis-HORIZONprojects-csv.zip"
MEMBER = "organization.csv"

PIC = {
    "uw": "999572294", "uj": "999642716", "pw": "999884052", "agh": "999844573", "pwr": "999845931",
    "uam": "999886865", "ps": "999899087", "pg": "999588784", "uwr": "999845155", "umb": "944702304",
}


def sum_rows(rows, pics: dict[str, str]) -> dict[str, dict]:
    by_pic = {p: u for u, p in pics.items()}
    out = {u: {"pic": p, "name": None, "participations": 0, "projects": set(), "net_ec_eur": 0.0} for u, p in pics.items()}
    for r in rows:
        u = by_pic.get(r["organisationID"])
        if u is None:
            continue
        o = out[u]
        o["name"] = r["name"]
        o["participations"] += 1
        o["projects"].add(r["projectID"])
        o["net_ec_eur"] += float(r["netEcContribution"] or 0)
    return {u: {**o, "projects": len(o["projects"]), "net_ec_eur": round(o["net_ec_eur"], 2)} for u, o in out.items()}


class Cordis(Source):
    info = SourceInfo(
        id="cordis",
        title="CORDIS Horizon Europe projects",
        publisher="European Commission, Publications Office (CORDIS)",
        homepage="https://cordis.europa.eu/data/cordis-HORIZONprojects-csv.zip",
        license="CC BY 4.0",
        description="The CORDIS open-data table of Horizon Europe project participants (organization.csv): the net EU "
                    "contribution of every participation, summed here for the ten research universities by their PIC.",
        used_for=["Wonders: ranking of the research universities"],
        attribution="Horizon Europe project data: European Commission, CORDIS (CC BY 4.0).",
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        csv.field_size_limit(10**9)
        with zipfile.ZipFile(self.raw_dir / FILE) as z:
            info = z.getinfo(MEMBER)
            dated = "%04d-%02d-%02d" % info.date_time[:3]
            with z.open(MEMBER) as f:
                rows = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8", newline=""), delimiter=";")
                sums = sum_rows(rows, PIC)
        return {"vintage": f"CORDIS Horizon Europe snapshot of {dated}", "snapshot": dated, "_files": [FILE],
                "rule": "Net EC contribution (netEcContribution, EUR) summed over every row of organization.csv whose "
                        "organisationID equals the university's PIC, all Horizon Europe projects whatever their status.",
                "universities": sums}
