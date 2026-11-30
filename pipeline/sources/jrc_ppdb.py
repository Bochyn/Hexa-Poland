from __future__ import annotations

import csv
import io
import zipfile

from ..core.source import Source, SourceInfo

URL = "https://zenodo.org/api/records/3574566/files/JRC-PPDB-OPEN.ver1.0.zip/content"
FILE = "JRC-PPDB-OPEN.ver1.0.zip"
MEMBER = "JRC_OPEN_UNITS.csv"


def read_units(rows) -> list[dict]:
    out = []
    for r in rows:
        if r.get("country") != "Poland":
            continue
        try:
            mw, lat, lon = float(r["capacity_g"]), float(r["lat"]), float(r["lon"])
        except (ValueError, KeyError, TypeError):
            continue
        out.append({"plant": r["name_p"].strip(), "unit": r["name_g"].strip(), "mw": mw, "type": r["type_g"],
                    "status": r["status_g"], "lat": lat, "lon": lon, "year": r.get("year_commissioned") or None})
    return out


class JrcPpdb(Source):
    info = SourceInfo(
        id="jrc_ppdb",
        title="JRC Open Power Plants Database",
        publisher="European Commission, Joint Research Centre",
        homepage="https://zenodo.org/records/3574566",
        license="CC BY 4.0",
        description="Generating units of the European power plants with fuel type, net capacity and coordinates "
        "(version 1.0, December 2019); the Polish units are used.",
        used_for=["Thermal, hydro and pumped-storage plants on the resources layer"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        with zipfile.ZipFile(self.raw_dir / FILE) as zf:
            text = io.TextIOWrapper(zf.open(MEMBER), encoding="utf-8-sig")
            units = read_units(csv.DictReader(text))
        return {
            "vintage": "JRC-PPDB-OPEN v1.0, 2019-12-13",
            "units": units,
            "rules": ["Polish units (country 'Poland') with numeric capacity_g (MW) and lat/lon; one row per generating "
                      "unit, grouped into plants by name_p in the resources builder. Status and fuel as in the database "
                      "(2019): no later closures or openings."],
            "_files": [FILE],
        }
