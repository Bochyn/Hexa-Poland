from __future__ import annotations

import math

from .geo import MapProjection
from .hexgrid import HexGrid

GRID = HexGrid(radius=5.0, cols=94, rows=106)

ALBERS = {"lat1": 50.0, "lat2": 54.0, "lat0": 52.0, "lon0": 19.3}

PROJECTION = MapProjection(
    min_x=-362.1605080494154,
    max_y=350.29959308834714,
    margin_x=6 * math.sqrt(3) * 5.0,
    margin_y=6 * 7.5,
    **ALBERS,
)

BBOX = (13.0, 48.4, 25.2, 55.5)

WOJ = [
    {"fips": f, "abbr": a, "name": n}
    for f, a, n in (
        ("02", "DS", "dolnośląskie"),
        ("04", "KP", "kujawsko-pomorskie"),
        ("06", "LU", "lubelskie"),
        ("08", "LB", "lubuskie"),
        ("10", "LD", "łódzkie"),
        ("12", "MA", "małopolskie"),
        ("14", "MZ", "mazowieckie"),
        ("16", "OP", "opolskie"),
        ("18", "PK", "podkarpackie"),
        ("20", "PD", "podlaskie"),
        ("22", "PM", "pomorskie"),
        ("24", "SL", "śląskie"),
        ("26", "SK", "świętokrzyskie"),
        ("28", "WN", "warmińsko-mazurskie"),
        ("30", "WP", "wielkopolskie"),
        ("32", "ZP", "zachodniopomorskie"),
    )
]
