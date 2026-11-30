from __future__ import annotations

import struct
import zlib
from pathlib import Path

SIGNATURE = b"\x89PNG\r\n\x1a\n"

_MODES = {"L": (0, 1), "LA": (4, 2)}
_COLOUR_TO_MODE = {colour: mode for mode, (colour, _) in _MODES.items()}


def _chunk(kind: bytes, body: bytes) -> bytes:
    return (
        struct.pack(">I", len(body))
        + kind
        + body
        + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    )


def write_png(path, width: int, height: int, rows, mode: str) -> None:
    if mode not in _MODES:
        raise ValueError(f"unknown mode {mode!r}, expected 'L' or 'LA'")
    colour_type, channels = _MODES[mode]
    if len(rows) != height:
        raise ValueError(f"expected {height} rows, got {len(rows)}")
    stride = width * channels
    for i, row in enumerate(rows):
        if len(row) != stride:
            raise ValueError(f"row {i} has {len(row)} bytes, expected {stride}")

    raw = b"".join(b"\x00" + bytes(row) for row in rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, colour_type, 0, 0, 0)
    blob = (
        SIGNATURE
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw, 9))
        + _chunk(b"IEND", b"")
    )
    Path(path).write_bytes(blob)


def read_png(path):
    data = Path(path).read_bytes()
    if data[:8] != SIGNATURE:
        raise ValueError("not a PNG file (bad signature)")

    pos = 8
    ihdr = None
    idat: list[bytes] = []
    while True:
        if pos + 8 > len(data):
            raise ValueError("truncated PNG chunk header")
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        kind = data[pos + 4 : pos + 8]
        start, end = pos + 8, pos + 8 + length
        if end + 4 > len(data):
            raise ValueError(f"truncated {kind!r} chunk")
        body = data[start:end]
        (crc,) = struct.unpack(">I", data[end : end + 4])
        if crc != zlib.crc32(kind + body) & 0xFFFFFFFF:
            raise ValueError(f"bad CRC on {kind!r} chunk")
        pos = end + 4
        if kind == b"IHDR":
            ihdr = body
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break

    if ihdr is None or len(ihdr) != 13:
        raise ValueError("missing or malformed IHDR")
    width, height, depth, colour_type, compression, filter_method, interlace = (
        struct.unpack(">IIBBBBB", ihdr)
    )
    if (depth, compression, filter_method, interlace) != (8, 0, 0, 0):
        raise ValueError("only 8-bit, non-interlaced PNGs are supported")
    mode = _COLOUR_TO_MODE.get(colour_type)
    if mode is None:
        raise ValueError(f"unsupported colour type {colour_type}")
    if not idat:
        raise ValueError("no IDAT chunk")

    raw = zlib.decompress(b"".join(idat))
    stride = width * _MODES[mode][1]
    if len(raw) != height * (stride + 1):
        raise ValueError("unexpected amount of image data")

    rows = []
    for y in range(height):
        off = y * (stride + 1)
        if raw[off] != 0:
            raise ValueError(f"unsupported filter type {raw[off]} on row {y}")
        rows.append(raw[off + 1 : off + 1 + stride])
    return width, height, mode, rows
