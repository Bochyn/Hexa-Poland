from __future__ import annotations

import struct
from typing import BinaryIO, Iterator

CHUNK_RECORDS = 4096


def read_header(f: BinaryIO) -> tuple[int, int, list[tuple[str, str, int, int]]]:
    head = f.read(32)
    if len(head) < 32:
        raise ValueError("not a DBF: header shorter than 32 bytes")
    count, header_len, record_len = struct.unpack("<IHH", head[4:12])
    raw = f.read(header_len - 32)
    cols = []
    for pos in range(0, len(raw), 32):
        d = raw[pos : pos + 32]
        if not d or d[0] == 0x0D:
            break
        cols.append((d[:11].split(b"\0")[0].decode("ascii"), chr(d[11]), d[16], d[17]))
    return count, record_len, cols


def _num(s: bytes) -> float | None:
    s = s.strip()
    if not s or s.startswith(b"*"):
        return None
    return float(s)


def records(f: BinaryIO, want: list[str] | None = None, encoding: str = "cp1250") -> Iterator[dict]:
    count, rec_len, cols = read_header(f)
    names = [c[0] for c in cols]
    missing = [w for w in (want or []) if w not in names]
    if missing:
        raise KeyError(f"columns not in the DBF: {missing}")
    picked = []
    pos = 1
    for name, typ, length, _ in cols:
        if want is None or name in want:
            picked.append((name, typ, pos, pos + length))
        pos += length
    if pos != rec_len:
        raise ValueError(f"DBF record length {rec_len} does not match its fields ({pos})")
    left = count
    while left > 0:
        buf = f.read(min(left, CHUNK_RECORDS) * rec_len)
        n = len(buf) // rec_len
        if n == 0:
            raise ValueError(f"DBF ends early: {left} records missing")
        for i in range(n):
            base = i * rec_len
            if buf[base] == 0x2A:
                continue
            row = {}
            for name, typ, a, b in picked:
                raw = buf[base + a : base + b]
                if typ in "NF":
                    row[name] = _num(raw)
                elif typ == "L":
                    row[name] = {b"T": True, b"Y": True, b"F": False, b"N": False}.get(raw.strip().upper())
                elif typ == "D":
                    row[name] = raw.decode("ascii").strip() or None
                else:
                    row[name] = raw.decode(encoding, "replace").strip()
            yield row
        left -= n
