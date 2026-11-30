from __future__ import annotations

import gzip
import re

from ..core.source import Source, SourceInfo

URL = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/tran_r_rago?format=TSV&compressed=true"
FILE = "tran_r_rago.tsv.gz"
YEAR = "2020"
_NUM = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*([A-Za-z]*)\s*$")


def parse_cell(text: str) -> tuple[float | None, str]:
    t = text.strip()
    if t.startswith(":"):
        return None, t[1:].replace("@", "").strip()
    m = _NUM.match(t)
    if not m:
        raise ValueError(f"unreadable Eurostat cell {text!r}")
    return float(m.group(1)), m.group(2)


def parse_rows(lines, year: str = YEAR) -> list[dict]:
    it = iter(lines)
    head = next(it).rstrip("\n").split("\t")
    years = [h.strip() for h in head[1:]]
    if year not in years:
        raise ValueError(f"tran_r_rago has no column {year} (has {years})")
    col = years.index(year) + 1
    out = []
    for line in it:
        parts = line.rstrip("\n").split("\t")
        _freq, unit, unload, load, geo = parts[0].split(",")
        if geo != "PL" or unit != "T" or not (load.startswith("PL") and unload.startswith("PL")):
            continue
        value, flag = parse_cell(parts[col])
        out.append({"load": load, "unload": unload, "value": value, "flag": flag})
    return out


class EurostatRago(Source):
    info = SourceInfo(
        id="eurostat_rago",
        title="Rail goods transport between NUTS-2 regions (tran_r_rago)",
        publisher="Eurostat",
        homepage="https://ec.europa.eu/eurostat/databrowser/view/tran_r_rago/default/table",
        license="CC BY 4.0",
        description="Tonnes of goods moved by rail between Polish NUTS-2 regions, by region of loading and "
        "unloading, 2020 (the newest year with regional figures). Many cells are confidential.",
        used_for=["Trade routes: rail freight layer between regions"],
        attribution="Source: Eurostat, tran_r_rago.",
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        with gzip.open(self.raw_dir / FILE, "rt", encoding="utf-8") as f:
            cells = parse_rows(f)
        return {
            "vintage": f"Eurostat tran_r_rago, {YEAR}",
            "year": int(YEAR),
            "unit": "t",
            "cells": cells,
            "rule": "Cells are Polish-reported rail tonnes from the region of loading to the region of unloading. "
            "value is null when Eurostat has no figure; flag 'C' marks a confidential cell. Region 'PLXX' (unknown) "
            "is kept as published.",
            "_files": [FILE],
        }
