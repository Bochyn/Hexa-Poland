from __future__ import annotations

import struct
import zipfile

from ..core.source import Source, SourceInfo

URL = "https://ec.europa.eu/eurostat/cache/GISCO/geodatafiles/PORT_2013_SH.zip"
FILE = "PORT_2013_SH.zip"
GUS_IDS = {"Gdańsk": "PLGDN", "Gdynia": "PLGDY", "Szczecin": "PLSZZ", "Świnoujście": "PLSWI", "Police": "PLPLC",
           "Darłowo": "PLDAR", "Kołobrzeg": "PLKOL"}


def read_dbf(data: bytes, encoding="latin-1") -> list[dict]:
    nrec, hlen, rlen = struct.unpack("<IHH", data[4:12])
    fields, p = [], 32
    while data[p] != 0x0D:
        fields.append((data[p:p + 11].split(b"\x00")[0].decode("ascii"), data[p + 16]))
        p += 32
    rows = []
    for r in range(nrec):
        rec, q, row = data[hlen + r * rlen:hlen + (r + 1) * rlen], 1, {}
        for name, n in fields:
            row[name] = rec[q:q + n].decode(encoding, "replace").strip()
            q += n
        rows.append(row)
    return rows


def read_points(data: bytes) -> list[tuple[float, float]]:
    out, p = [], 100
    while p + 8 <= len(data):
        _, words = struct.unpack(">ii", data[p:p + 8])
        out.append(struct.unpack("<dd", data[p + 12:p + 28]))
        p += 8 + words * 2
    return out


class GiscoPorts(Source):
    info = SourceInfo(
        id="gisco_ports",
        title="GISCO ports 2013",
        publisher="Eurostat GISCO",
        homepage="https://ec.europa.eu/eurostat/web/gisco/geodata/transport-networks",
        license="Eurostat/GISCO reuse policy (free reuse with attribution)",
        description="European port points (PORT_2013); only the seven Polish seaports of GUS Transport are kept, for their coordinates.",
        used_for=["Seaport positions on the map"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        with zipfile.ZipFile(self.raw_dir / FILE) as z:
            data = lambda n: z.read(f"PORT_2013_SH/Data/{n}")
            names = {r["PORT_ID"]: r["PORT_NAME"] for r in read_dbf(data("PORT_AT_2013.dbf"))}
            ids = [r["PORT_ID"] for r in read_dbf(data("PORT_PT_2013.dbf"))]
            pts = dict(zip(ids, read_points(data("PORT_PT_2013.shp"))))
        ports = {}
        for gus, pid in GUS_IDS.items():
            ports[gus] = None if pid not in pts else {
                "port_id": pid, "gisco_name": names.get(pid), "lon": round(pts[pid][0], 5), "lat": round(pts[pid][1], 5)}
        return {
            "vintage": "GISCO PORT_2013",
            "_files": [FILE],
            "rule": "GUS seaport -> GISCO PORT_ID (UN/LOCODE) by a fixed table; coordinates are the GISCO port points (PORT_PT_2013.shp, joined by PORT_ID).",
            "ports": ports,
        }
