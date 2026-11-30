import math
import time

from ..core.country import BBOX
from ..core.source import Source, SourceInfo

BASE = "https://oceanwatch.pifsc.noaa.gov/erddap/griddap/ETOPO_2022_v1_15s.esriAscii"
PER_DEG = 240
STRIDE = 2
ROWS_PER_BAND = 240
PAUSE_S = 0.3


def _native_range(lo, hi):
    return math.ceil(lo * PER_DEG - 0.5), math.floor(hi * PER_DEG - 0.5)


def _centre(n):
    return (n + 0.5) / PER_DEG


N_LAT = _native_range(BBOX[1], BBOX[3])
N_LON = _native_range(BBOX[0], BBOX[2])


def _bands():
    out = []
    top = N_LAT[1]
    while top >= N_LAT[0]:
        bottom = max(N_LAT[0], top - ROWS_PER_BAND + 1)
        out.append((top, bottom, f"etopo2022_15s_n{bottom}-{top}_n{N_LON[0]}-{N_LON[1]}.esriAscii"))
        top = bottom - 1
    return out


def _url(top, bottom):
    lat = f"%5B({_centre(bottom):.8f}):1:({_centre(top):.8f})%5D"
    lon = f"%5B({_centre(N_LON[0]):.8f}):1:({_centre(N_LON[1]):.8f})%5D"
    return f"{BASE}?z{lat}{lon}"


RULES = (
    "alt[i][j] is the elevation in metres (negative = below sea level) at lat = lat0 - i*dlat and "
    "lon = lon0 + j*dlon. Row 0 is the northernmost row, column 0 the westernmost. dlat and dlon are positive "
    "and mean one step south and one step east. Samples are ETOPO 2022 15-arc-second cell centres, taking every "
    "2nd sample in both directions (30 arc-seconds); nothing is interpolated. Values are rounded to whole metres. "
    "null = no data (the ERDDAP nodata value); a missing sample is never stored as 0."
)


def _read_band(path, top, bottom):
    with open(path) as f:
        header = {}
        for _ in range(6):
            key, value = f.readline().split()
            header[key.lower()] = value
        nrows = top - bottom + 1
        if int(header["ncols"]) != N_LON[1] - N_LON[0] + 1 or int(header["nrows"]) != nrows:
            raise ValueError(f"{path.name}: header size does not match the window")
        if abs(float(header["cellsize"]) - 1 / PER_DEG) > 1e-9:
            raise ValueError(f"{path.name}: cellsize is not 15 arc-seconds")
        if abs(float(header["yllcenter"]) - _centre(bottom)) > 1e-6:
            raise ValueError(f"{path.name}: south edge does not match the band")
        nodata = float(header["nodata_value"])
        rows = []
        for i, line in enumerate(f):
            n = top - i
            if (N_LAT[1] - n) % STRIDE:
                continue
            rows.append([_round(v, nodata) for v in line.split()[::STRIDE]])
        if i + 1 != nrows:
            raise ValueError(f"{path.name}: expected {nrows} rows, got {i + 1}")
    return rows


def _round(text, nodata):
    v = float(text)
    if v == nodata or math.isnan(v):
        return None
    return round(v)


class PlEtopo(Source):
    info = SourceInfo(
        id="pl_etopo",
        title="ETOPO 2022 15 arc-second relief (NOAA, via ERDDAP)",
        publisher="NOAA National Centers for Environmental Information, served by NOAA PIFSC ERDDAP",
        homepage="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        license="Public domain (U.S. Government work)",
        description="Land elevation and sea depth for the download window, every 30 arc-seconds (about 0.9 km by 0.6 km "
        "in Poland). Each hex's height and roughness come from these samples.",
        used_for=["Elevation of each hex", "Relief (hills, mountains)", "Sea depth (Baltic)"],
    )

    def fetch(self, force=False):
        for top, bottom, name in _bands():
            cached = (self.raw_dir / name).exists() and not force
            self.download(_url(top, bottom), name, force=force, expect_binary=True)
            if not cached:
                time.sleep(PAUSE_S)

    def process(self):
        alt = []
        for top, bottom, name in _bands():
            alt.extend(_read_band(self.raw_dir / name, top, bottom))
        return {
            "vintage": "ETOPO 2022 v1, 15 arc-second, every 2nd sample (30 arc-second)",
            "_files": [name for _, _, name in _bands()],
            "rules": RULES,
            "lat0": _centre(N_LAT[1]),
            "lon0": _centre(N_LON[0]),
            "dlat": STRIDE / PER_DEG,
            "dlon": STRIDE / PER_DEG,
            "nrows": len(alt),
            "ncols": len(alt[0]),
            "alt": alt,
        }
