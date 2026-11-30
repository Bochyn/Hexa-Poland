from __future__ import annotations

GMINA_TYPES = {
    "1": "urban",
    "2": "rural",
    "3": "urban_rural",
    "4": "part",
    "5": "part",
    "8": "part",
    "9": "part",
}


def _digits(value: object, length: int) -> str:
    if not isinstance(value, str) or len(value) != length:
        raise ValueError(f"expected {length} ASCII digits, got {value!r}")
    if not value.isascii() or not value.isdigit():
        raise ValueError(f"expected {length} ASCII digits, got {value!r}")
    return value


def valid_gmina(code: object) -> str:
    code = _digits(code, 7)
    if code[6] not in GMINA_TYPES:
        raise ValueError(f"invalid gmina type digit: {code[6]!r}")
    return code


def woj_of(code: object) -> str:
    return valid_gmina(code)[:2]


def powiat_of(code: object) -> str:
    return valid_gmina(code)[:4]


def gmina_type(code: object) -> str:
    return GMINA_TYPES[valid_gmina(code)[6]]


def is_city_powiat(powiat: object) -> bool:
    return _digits(powiat, 4)[2] in "6789"
