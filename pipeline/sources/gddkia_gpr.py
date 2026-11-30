from __future__ import annotations

import io
import math
import struct
import zipfile

from ..core.geo import puwg92_to_lonlat
from ..core.source import Source, SourceInfo
from ..core.xlsx import Book, num

XLSX_URL = "https://www.gov.pl/attachment/28194e66-2fb2-4dd7-becf-fedcf2b26908"
SHP_URL = "https://www.gov.pl/attachment/7f8ca805-e384-4802-bf10-d36538e6ef84"
XLSX = "gpr2025_sdrr.xlsx"
SHP_ZIP = "gpr2025_shp.zip"
YEAR = 2025
MIN_VERTEX_M = 400.0

COLS = {"nr": "A", "road": "B", "len_km": "F", "name": "G", "sdrr": "I", "van": "M", "lorry": "N", "artic": "O", "bus": "P"}


def parse_sections(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        nr = str(r.get(COLS["nr"], "")).strip().split(".")[0]
        if not (nr.isdigit() and len(nr) == 5):
            continue
        sdrr, lorry, artic = (num(r.get(COLS[k])) for k in ("sdrr", "lorry", "artic"))
        length = num(r.get(COLS["len_km"]))
        if sdrr is None or length is None:
            continue
        hgv = None if lorry is None or artic is None else int(round(lorry + artic))
        out.append({"nr": nr, "road": str(r.get(COLS["road"], "")).strip(), "name": str(r.get(COLS["name"], "")).strip(),
                    "len_km": round(float(length), 3), "sdrr": int(round(sdrr)), "hgv": hgv})
    return out


def read_shp(data: bytes) -> list[list[list[tuple[float, float]]]]:
    pos, out = 100, []
    while pos < len(data):
        _, clen = struct.unpack(">ii", data[pos:pos + 8])
        rec = data[pos + 8:pos + 8 + clen * 2]
        pos += 8 + clen * 2
        if struct.unpack("<i", rec[:4])[0] == 0:
            out.append([])
            continue
        nparts, npts = struct.unpack("<ii", rec[36:44])
        starts = struct.unpack(f"<{nparts}i", rec[44:44 + 4 * nparts]) + (npts,)
        base = 44 + 4 * nparts
        xy = struct.unpack(f"<{2 * npts}d", rec[base:base + 16 * npts])
        out.append([[(xy[2 * i], xy[2 * i + 1]) for i in range(starts[k], starts[k + 1])] for k in range(nparts)])
    return out


def read_dbf(data: bytes, encoding: str = "cp1250") -> list[dict]:
    nrec, hlen, rlen = struct.unpack("<IHH", data[4:12])
    fields, p = [], 32
    while data[p] != 0x0D:
        fields.append((data[p:p + 11].split(b"\x00")[0].decode("ascii"), data[p + 16]))
        p += 32
    rows = []
    for i in range(nrec):
        rec = data[hlen + i * rlen:hlen + (i + 1) * rlen]
        q, row = 1, {}
        for name, flen in fields:
            row[name] = rec[q:q + flen].decode(encoding, "replace").strip()
            q += flen
        row["_deleted"] = rec[:1] == b"*"
        rows.append(row)
    return rows


def thin(pts: list[tuple[float, float]], min_m: float = MIN_VERTEX_M) -> list[tuple[float, float]]:
    out = [pts[0]]
    for p in pts[1:-1]:
        if math.dist(p, out[-1]) >= min_m:
            out.append(p)
    if len(pts) > 1:
        out.append(pts[-1])
    return out


def section_lines(parts: list[list[tuple[float, float]]]) -> list[list[list[float]]]:
    lines = []
    for part in parts:
        if len(part) < 2:
            continue
        lines.append([[round(lon, 5), round(lat, 5)] for lon, lat in (puwg92_to_lonlat(x, y) for x, y in thin(part))])
    return lines


class GddkiaGpr(Source):
    info = SourceInfo(
        id="gddkia_gpr",
        title="General Traffic Measurement 2025 (national roads)",
        publisher="GDDKiA (Generalna Dyrekcja Dróg Krajowych i Autostrad)",
        homepage="https://www.gov.pl/web/gddkia/generalny-pomiar-ruchu",
        license="Public sector information (Polish re-use law, ISAP 2011 Nr 204 poz. 1195)",
        description="Average annual daily traffic (SDRR) by vehicle class on 2,416 sections of national roads, "
        "with the section lines. Heavy vehicles = lorries with and without trailer.",
        used_for=["Trade routes: heavy vehicles per day between neighbouring cities"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(XLSX_URL, XLSX, force=force, expect_binary=True)
        self.download(SHP_URL, SHP_ZIP, force=force, expect_binary=True)

    def process(self) -> dict:
        book = Book(self.raw_dir / XLSX)
        secs = {}
        for name in book.sheet_names():
            for s in parse_sections(book.rows(name)):
                secs.setdefault(s["nr"], s)
        with zipfile.ZipFile(self.raw_dir / SHP_ZIP) as zf:
            names = zf.namelist()
            shp = next(n for n in names if n.lower().endswith(".shp"))
            dbf = next(n for n in names if n.lower().endswith(".dbf"))
            shapes, attrs = read_shp(zf.read(shp)), read_dbf(zf.read(dbf))
        if len(shapes) != len(attrs):
            raise ValueError(f"GPR shapefile: {len(shapes)} shapes but {len(attrs)} attribute rows")
        out, no_line = [], 0
        lines = {}
        for parts, a in zip(shapes, attrs):
            nr = a.get("NR2025", "").split(".")[0]
            if nr in secs and not a["_deleted"] and parts:
                lines[nr] = section_lines(parts)
        for nr, s in sorted(secs.items()):
            if nr in lines and lines[nr]:
                out.append({**s, "lines": lines[nr]})
            else:
                no_line += 1
        return {
            "vintage": f"GDDKiA GPR {YEAR}",
            "year": YEAR,
            "sections": out,
            "sections_in_workbook": len(secs),
            "sections_without_line": no_line,
            "rule": "hgv = lorries without trailer + lorries with trailer, vehicles per day (SDRR, annual mean); "
            "hgv is null when either count is missing, never 0. Sections join workbook to shapefile on NR2025. "
            "Lines are thinned to one vertex per 400 m.",
            "_files": [XLSX, SHP_ZIP],
        }
