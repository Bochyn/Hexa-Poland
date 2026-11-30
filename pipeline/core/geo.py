from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from collections import defaultdict
from typing import IO, Iterable, Iterator

R_EARTH_KM = 6371.0088


class Albers:
    def __init__(self, lat1=None, lat2=None, lat0=None, lon0=None):
        from . import country

        d = country.ALBERS
        lat1, lat2, lat0, lon0 = (d[k] if v is None else v for k, v in zip(("lat1", "lat2", "lat0", "lon0"), (lat1, lat2, lat0, lon0)))
        p1, p2, p0 = map(math.radians, (lat1, lat2, lat0))
        self.params = {"lat1": lat1, "lat2": lat2, "lat0": lat0, "lon0": lon0}
        self.lon0 = math.radians(lon0)
        self.n = (math.sin(p1) + math.sin(p2)) / 2
        self.c = math.cos(p1) ** 2 + 2 * self.n * math.sin(p1)
        self.rho0 = R_EARTH_KM * math.sqrt(self.c - 2 * self.n * math.sin(p0)) / self.n

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        rho = R_EARTH_KM * math.sqrt(self.c - 2 * self.n * math.sin(math.radians(lat))) / self.n
        theta = self.n * (math.radians(lon) - self.lon0)
        return rho * math.sin(theta), self.rho0 - rho * math.cos(theta)

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        dy = self.rho0 - y
        rho = math.hypot(x, dy)
        theta = math.atan2(x, dy)
        s = (self.c - (rho * self.n / R_EARTH_KM) ** 2) / (2 * self.n)
        return math.degrees(self.lon0 + theta / self.n), math.degrees(math.asin(max(-1.0, min(1.0, s))))


class AlbersEllipsoid:
    def __init__(self, lat1=29.5, lat2=45.5, lat0=23.0, lon0=-96.0, a=6378137.0, inv_f=298.257222101):
        f = 1 / inv_f
        self.a = a
        self.e2 = f * (2 - f)
        self.e = math.sqrt(self.e2)
        self.lon0 = math.radians(lon0)
        p1, p2, p0 = map(math.radians, (lat1, lat2, lat0))
        m1, m2 = self._m(p1), self._m(p2)
        q1, q2, q0 = self._q(p1), self._q(p2), self._q(p0)
        self.n = (m1 * m1 - m2 * m2) / (q2 - q1)
        self.c = m1 * m1 + self.n * q1
        self.rho0 = a * math.sqrt(self.c - self.n * q0) / self.n

    def _m(self, phi: float) -> float:
        s = math.sin(phi)
        return math.cos(phi) / math.sqrt(1 - self.e2 * s * s)

    def _q(self, phi: float) -> float:
        s, e = math.sin(phi), self.e
        return (1 - self.e2) * (s / (1 - self.e2 * s * s) - math.log((1 - e * s) / (1 + e * s)) / (2 * e))

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        rho = self.a * math.sqrt(self.c - self.n * self._q(math.radians(lat))) / self.n
        theta = self.n * (math.radians(lon) - self.lon0)
        return rho * math.sin(theta), self.rho0 - rho * math.cos(theta)


class MapProjection:
    def __init__(self, min_x, max_y, margin_x=None, margin_y=None, lat1=None, lat2=None, lat0=None, lon0=None, *, margin=None):
        if margin_x is None:
            margin_x = margin
        if margin_x is None:
            raise TypeError("MapProjection needs margin_x (or the legacy margin)")
        self.min_x, self.max_y = min_x, max_y
        self.margin_x = margin_x
        self.margin_y = margin_x if margin_y is None else margin_y
        self._albers = Albers(lat1, lat2, lat0, lon0)
        self.lat1, self.lat2 = self._albers.params["lat1"], self._albers.params["lat2"]
        self.lat0, self.lon0 = self._albers.params["lat0"], self._albers.params["lon0"]

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        x, y = self._albers(lon, lat)
        return x - self.min_x + self.margin_x, self.max_y - y + self.margin_y

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        return self._albers.inverse(x + self.min_x - self.margin_x, self.max_y + self.margin_y - y)

    def to_dict(self) -> dict:
        return {
            "min_x": self.min_x, "max_y": self.max_y, "margin_x": self.margin_x, "margin_y": self.margin_y,
            "lat1": self.lat1, "lat2": self.lat2, "lat0": self.lat0, "lon0": self.lon0,
        }


_PA, _PINV_F = 6378137.0, 298.257222101
_PK0, _PLON0, _PFE, _PFN = 0.9993, math.radians(19.0), 500000.0, -5300000.0
_pf = 1 / _PINV_F
_pn = _pf / (2 - _pf)
_pe = math.sqrt(_pf * (2 - _pf))
_PAA = _PA / (1 + _pn) * (1 + _pn**2 / 4 + _pn**4 / 64)
_PALPHA = (_pn / 2 - 2 * _pn**2 / 3 + 5 * _pn**3 / 16, 13 * _pn**2 / 48 - 3 * _pn**3 / 5, 61 * _pn**3 / 240)
_PBETA = (_pn / 2 - 2 * _pn**2 / 3 + 37 * _pn**3 / 96, _pn**2 / 48 + _pn**3 / 15, 17 * _pn**3 / 480)


def lonlat_to_puwg92(lon: float, lat: float) -> tuple[float, float]:
    phi, lam = math.radians(lat), math.radians(lon) - _PLON0
    t = math.sinh(math.atanh(math.sin(phi)) - _pe * math.atanh(_pe * math.sin(phi)))
    xi = math.atan2(t, math.cos(lam))
    eta = math.atanh(math.sin(lam) / math.sqrt(1 + t * t))
    x, y = eta, xi
    for j, a in enumerate(_PALPHA, 1):
        y += a * math.sin(2 * j * xi) * math.cosh(2 * j * eta)
        x += a * math.cos(2 * j * xi) * math.sinh(2 * j * eta)
    return _PFE + _PK0 * _PAA * x, _PFN + _PK0 * _PAA * y


def puwg92_to_lonlat(x: float, y: float) -> tuple[float, float]:
    xi = (y - _PFN) / (_PK0 * _PAA)
    eta = (x - _PFE) / (_PK0 * _PAA)
    xi1, eta1 = xi, eta
    for j, b in enumerate(_PBETA, 1):
        xi1 -= b * math.sin(2 * j * xi) * math.cosh(2 * j * eta)
        eta1 -= b * math.cos(2 * j * xi) * math.sinh(2 * j * eta)
    chi = math.asin(math.sin(xi1) / math.cosh(eta1))
    phi = chi
    for _ in range(6):
        phi = math.asin(math.tanh(math.atanh(math.sin(chi)) + _pe * math.atanh(_pe * math.sin(phi))))
    lam = _PLON0 + math.atan2(math.sinh(eta1), math.cos(xi1))
    return math.degrees(lam), math.degrees(phi)


def ring_contains(ring: list[tuple[float, float]], x: float, y: float) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


class Shape:
    def __init__(self, rings: Iterable[list[tuple[float, float]]]):
        self.rings = [r for r in rings if len(r) >= 3]
        xs = [p[0] for r in self.rings for p in r] or [0]
        ys = [p[1] for r in self.rings for p in r] or [0]
        self.bbox = (min(xs), min(ys), max(xs), max(ys))

    def contains(self, x: float, y: float) -> bool:
        x0, y0, x1, y1 = self.bbox
        if x < x0 or x > x1 or y < y0 or y > y1:
            return False
        inside = False
        for r in self.rings:
            if ring_contains(r, x, y):
                inside = not inside
        return inside


class ShapeIndex:
    def __init__(self, shapes: list[Shape], cell_km: float = 100.0):
        self.shapes = shapes
        self.cell = cell_km
        self.buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
        for k, s in enumerate(shapes):
            x0, y0, x1, y1 = s.bbox
            for gx in range(int(x0 // cell_km), int(x1 // cell_km) + 1):
                for gy in range(int(y0 // cell_km), int(y1 // cell_km) + 1):
                    self.buckets[(gx, gy)].append(k)

    def locate(self, x: float, y: float) -> int:
        for k in self.buckets.get((int(x // self.cell), int(y // self.cell)), ()):
            if self.shapes[k].contains(x, y):
                return k
        return -1


KML_NS = "{http://www.opengis.net/kml/2.2}"


def read_kml_placemarks(fileobj: IO[bytes]) -> Iterator[tuple[dict, list[list[tuple[float, float]]]]]:
    for _, el in ET.iterparse(fileobj):
        if el.tag != KML_NS + "Placemark":
            continue
        props = {sd.get("name"): (sd.text or "") for sd in el.iter(KML_NS + "SimpleData")}
        rings = []
        for coords in el.iter(KML_NS + "coordinates"):
            pts = []
            for tok in (coords.text or "").split():
                lon, lat = tok.split(",")[:2]
                pts.append((round(float(lon), 5), round(float(lat), 5)))
            rings.append(pts)
        yield props, rings
        el.clear()


def geojson_rings(geom: dict) -> list[list[tuple[float, float]]]:
    t, c = geom["type"], geom["coordinates"]
    polys = [c] if t == "Polygon" else c if t == "MultiPolygon" else []
    return [[(round(x, 5), round(y, 5)) for x, y, *_ in ring] for poly in polys for ring in poly]


def geojson_lines(geom: dict) -> list[list[tuple[float, float]]]:
    t, c = geom["type"], geom["coordinates"]
    lines = [c] if t == "LineString" else c if t == "MultiLineString" else []
    return [[(round(x, 5), round(y, 5)) for x, y, *_ in line] for line in lines]


def load_geojson(path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["features"]


def bbox_intersects(points: Iterable[tuple[float, float]], bbox: tuple[float, float, float, float]) -> bool:
    x0, y0, x1, y1 = bbox
    return any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in points)
