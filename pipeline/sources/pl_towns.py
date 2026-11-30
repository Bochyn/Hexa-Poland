from __future__ import annotations

import re
import struct
import xml.etree.ElementTree as ET
import zipfile

from ..core import teryt
from ..core.source import Source, SourceInfo

PRNG_URL = "https://opendata.geoportal.gov.pl/prng/PRNG_MIEJSCOWOSCI_SHP.zip"
PRNG_FILE = "PRNG_MIEJSCOWOSCI_SHP.zip"
GUS_URL = (
    "https://stat.gov.pl/download/gfx/portalinformacyjny/pl/defaultaktualnosci/5468/7/23/1/"
    "powierzchnia_i_ludnosc_w_przekroju_terytorialnym_2026_2.xlsx"
)
GUS_FILE = "powierzchnia_i_ludnosc_2026.xlsx"
GUS_SHEET = "Tabl. 20"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PNS = "{http://schemas.openxmlformats.org/package/2006/relationships}"

POPULATION_DATE = "2025-12-31"

DMS = re.compile(r'(\d+)°(\d+)\'(\d+)"\s+(\d+)°(\d+)\'(\d+)"')
GUS_TOWN = re.compile(r"(\d{6}) ([1-9])")


def dms_to_lonlat(text: str) -> tuple[float, float]:
    m = DMS.fullmatch(text.strip())
    if not m:
        raise ValueError(f"not a DMS coordinate pair: {text!r}")
    lat_d, lat_m, lat_s, lon_d, lon_m, lon_s = (int(v) for v in m.groups())
    lat = lat_d + lat_m / 60 + lat_s / 3600
    lon = lon_d + lon_m / 60 + lon_s / 3600
    return lon, lat


def gus_gmina(text: str) -> str:
    code, kind = text.split()
    if kind == "4":
        kind = "3"
    return teryt.valid_gmina(code + kind)


def _prng_towns(zf: zipfile.ZipFile):
    name = next(n for n in zf.namelist() if n.lower().endswith(".dbf"))
    with zf.open(name) as f:
        head = f.read(32)
        _, _, _, _, nrec, hlen, rlen = struct.unpack("<BBBBIHH", head[:12])
        desc = f.read(hlen - 32)
        pos, off, p = {}, 1, 0
        while desc[p] != 0x0D:
            field = desc[p:p + 11].split(b"\x00")[0].decode("ascii")
            length = desc[p + 16]
            pos[field] = (off, length)
            off += length
            p += 32

        def get(rec: bytes, field: str) -> str:
            o, n = pos[field]
            return rec[o:o + n].decode("utf-8", "replace").strip()

        for _ in range(nrec):
            rec = f.read(rlen)
            if rec[:1] == b"*":
                continue
            if get(rec, "rodzaj") == "miasto":
                yield {k: get(rec, k) for k in ("nazwaGlown", "idZewnetrz", "idGminy", "wspGeograf")}


def _gus_sheet_path(zf: zipfile.ZipFile, sheet: str) -> str:
    wb = ET.parse(zf.open("xl/workbook.xml")).getroot()
    rels = ET.parse(zf.open("xl/_rels/workbook.xml.rels")).getroot()
    target_by_id = {r.get("Id"): r.get("Target") for r in rels.findall(PNS + "Relationship")}
    for s in wb.find(NS + "sheets"):
        if s.get("name") == sheet:
            return "xl/" + target_by_id[s.get(RNS + "id")].lstrip("/").replace("xl/", "")
    raise ValueError(f"sheet {sheet!r} not in workbook")


def _gus_population(zf: zipfile.ZipFile) -> dict[str, int]:
    shared = []
    if "xl/sharedStrings.xml" in zf.namelist():
        root = ET.parse(zf.open("xl/sharedStrings.xml")).getroot()
        shared = ["".join(t.text or "" for t in si.iter(NS + "t")) for si in root.findall(NS + "si")]

    out: dict[str, int] = {}
    for _, el in ET.iterparse(zf.open(_gus_sheet_path(zf, GUS_SHEET))):
        if el.tag != NS + "row":
            continue
        cells = {}
        for c in el.findall(NS + "c"):
            col = re.sub(r"\d", "", c.get("r"))
            v = c.find(NS + "v")
            if c.get("t") == "s" and v is not None:
                cells[col] = shared[int(v.text)]
            elif c.get("t") == "inlineStr":
                cells[col] = "".join(t.text or "" for t in c.iter(NS + "t"))
            elif v is not None:
                cells[col] = v.text
        el.clear()
        m = GUS_TOWN.fullmatch(cells.get("A", ""))
        if not m:
            continue
        code = gus_gmina(f"{m.group(1)} {m.group(2)}")
        if code in out:
            raise ValueError(f"duplicate town code in Tabl. 20: {code}")
        out[code] = int(cells["F"])
    return out


class PlTowns(Source):
    info = SourceInfo(
        id="pl_towns",
        title="Miejscowości (miasta) and population of towns",
        publisher="GUGiK (PRNG); GUS (Tabl. 20)",
        homepage="https://emuia.gov.pl/prng; https://stat.gov.pl",
        license="Open data (PRNG); GUS, CC BY 4.0",
        description="All 1,026 towns with coordinates, gmina, powiat and total population. "
        "Positions from PRNG, population from GUS Tabl. 20 joined on the gmina code.",
        used_for=["Town positions", "Town population", "Powiat with city rights"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(PRNG_URL, PRNG_FILE, force=force, expect_binary=True)
        self.download(GUS_URL, GUS_FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        with zipfile.ZipFile(self.raw_dir / PRNG_FILE) as zf:
            prng = list(_prng_towns(zf))
        with zipfile.ZipFile(self.raw_dir / GUS_FILE) as zf:
            population = _gus_population(zf)

        towns = []
        for r in sorted(prng, key=lambda r: r["idZewnetrz"]):
            gmina = teryt.valid_gmina(r["idGminy"])
            lon, lat = dms_to_lonlat(r["wspGeograf"])
            pop = population.get(gmina)
            towns.append(
                {
                    "simc": r["idZewnetrz"],
                    "name": r["nazwaGlown"],
                    "gmina": gmina,
                    "powiat": teryt.powiat_of(gmina),
                    "state_fips": teryt.woj_of(gmina),
                    "lon": round(lon, 5),
                    "lat": round(lat, 5),
                    "population": pop,
                    "population_date": POPULATION_DATE if pop is not None else None,
                    "powiat_rights": teryt.is_city_powiat(teryt.powiat_of(gmina)),
                }
            )
        matched = sum(t["population"] is not None for t in towns)
        return {
            "vintage": "PRNG Miejscowości (2026); GUS Tabl. 20 (2026)",
            "towns": towns,
            "rules": [
                "Towns are PRNG records with rodzaj = miasto (1,026). Coordinates are wspGeograf "
                "(DMS, lat then lon) converted to decimal degrees, 5 decimals.",
                "gmina is PRNG idGminy (TERYT 7). PRNG uses type 1 or 3 for every town; GUS writes type 4 "
                "for a town in an urban-rural gmina and it is converted to 3 before joining.",
                "powiat = first 4 digits of gmina; state_fips = first 2 digits; powiat_rights is true when "
                "the powiat's third digit is 6-9 (city with powiat rights).",
                f"population is GUS Tabl. 20 'ogółem', joined on the gmina code: {matched} of {len(towns)} towns "
                "matched. null where the code is not in the table; never 0.",
                f"population_date {POPULATION_DATE} is not printed in Tabl. 20; it is the usual reference date "
                "of GUS population figures (unverified for this table).",
            ],
            "_files": [PRNG_FILE, GUS_FILE],
        }
