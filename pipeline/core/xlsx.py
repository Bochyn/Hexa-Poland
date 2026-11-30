from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile

M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
P = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_COL = re.compile(r"[A-Z]+")


class Book:
    def __init__(self, source):
        self.zf = zipfile.ZipFile(source)
        self._shared: list[str] | None = None
        wb = ET.fromstring(self.zf.read("xl/workbook.xml"))
        rels = ET.fromstring(self.zf.read("xl/_rels/workbook.xml.rels"))
        target = {r.get("Id"): r.get("Target") for r in rels.findall(P + "Relationship")}
        self._paths: dict[str, str] = {}
        for s in wb.find(M + "sheets"):
            t = target[s.get(R + "id")].lstrip("/")
            self._paths[s.get("name")] = t if t.startswith("xl/") else "xl/" + t

    def sheet_names(self) -> list[str]:
        return list(self._paths)

    def shared(self) -> list[str]:
        if self._shared is None:
            self._shared = []
            if "xl/sharedStrings.xml" in self.zf.namelist():
                root = ET.fromstring(self.zf.read("xl/sharedStrings.xml"))
                self._shared = ["".join(t.text or "" for t in si.iter(M + "t")) for si in root.findall(M + "si")]
        return self._shared

    def rows(self, name: str) -> list[dict]:
        if name not in self._paths:
            raise KeyError(f"sheet {name!r} not in workbook (have: {', '.join(self._paths)})")
        shared = self.shared()
        out = []
        with self.zf.open(self._paths[name]) as f:
            for _, el in ET.iterparse(f, events=("end",)):
                if el.tag != M + "row":
                    continue
                d: dict = {}
                for c in el.findall(M + "c"):
                    v = c.find(M + "v")
                    t = c.get("t")
                    if t == "s" and v is not None:
                        val = shared[int(v.text)]
                    elif t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter(M + "t"))
                    elif v is not None:
                        val = v.text
                    else:
                        continue
                    val = val.strip()
                    if val:
                        d[_COL.match(c.get("r")).group()] = val
                if d:
                    d["_r"] = int(el.get("r") or 0)
                    out.append(d)
                el.clear()
        return out


def num(value, *, suppressed: tuple[str, ...] = ("x", "X", "-", "–", "…", ".", "#")) -> int | float | None:
    if value is None:
        return None
    s = str(value).strip().replace(" ", "").replace(" ", "").replace(",", ".")
    if s in suppressed or s == "":
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    return int(f) if f == int(f) and "." not in s else f


import struct


def _col_letters(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _ole_stream(data: bytes, wanted: tuple[str, ...] = ("Workbook", "Book")) -> bytes:
    if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ValueError("not an OLE2 compound file")
    shift = struct.unpack_from("<H", data, 30)[0]
    ssz = 1 << shift
    mshift = struct.unpack_from("<H", data, 32)[0]
    _n_fat, dir_start, _trans, mini_cutoff, minifat_start, _n_minifat, difat_start, n_difat = struct.unpack_from(
        "<IIIIIIII", data, 44
    )

    def sector(i: int) -> bytes:
        o = (i + 1) * ssz
        return data[o:o + ssz]

    difat = list(struct.unpack_from("<109I", data, 76))
    s = difat_start
    for _ in range(n_difat):
        sec = struct.unpack(f"<{ssz // 4}I", sector(s))
        difat += sec[:-1]
        s = sec[-1]
    fat: list[int] = []
    for f in difat:
        if f < 0xFFFFFFFA:
            fat += struct.unpack(f"<{ssz // 4}I", sector(f))

    def chain(start: int) -> bytes:
        out, i, seen = [], start, 0
        while i < 0xFFFFFFFA:
            out.append(sector(i))
            i = fat[i]
            seen += 1
            if seen > len(fat):
                raise ValueError("cyclic FAT chain")
        return b"".join(out)

    directory = chain(dir_start)
    entries = []
    for p in range(0, len(directory), 128):
        e = directory[p:p + 128]
        nlen = struct.unpack_from("<H", e, 64)[0]
        name = e[:max(nlen - 2, 0)].decode("utf-16-le")
        typ = e[66]
        start, size = struct.unpack_from("<IQ", e, 116)[0], struct.unpack_from("<Q", e, 120)[0]
        entries.append((name, typ, start, size))
    root = next(e for e in entries if e[1] == 5)
    for name, typ, start, size in entries:
        if typ == 2 and name in wanted:
            if size >= mini_cutoff:
                return chain(start)[:size]
            mini = chain(root[2])
            minifat = struct.unpack(f"<{len(chain(minifat_start)) // 4}I", chain(minifat_start))
            msz = 1 << mshift
            out, i = [], start
            while i < 0xFFFFFFFA:
                out.append(mini[i * msz:(i + 1) * msz])
                i = minifat[i]
            return b"".join(out)[:size]
    raise ValueError("no Workbook stream")


def _records(stream: bytes, pos: int = 0):
    n = len(stream)
    while pos + 4 <= n:
        rid, ln = struct.unpack_from("<HH", stream, pos)
        yield rid, stream[pos + 4:pos + 4 + ln], pos
        pos += 4 + ln


def _rk(v: int) -> float:
    if v & 2:
        x = float(v >> 2 if not v & 0x80000000 else (v >> 2) - (1 << 30))
    else:
        x = struct.unpack("<d", struct.pack("<Q", (v & 0xFFFFFFFC) << 32))[0]
    return x / 100 if v & 1 else x


def _fmt(x: float) -> str:
    return str(int(x)) if x == int(x) else repr(x)


def _sst(parts: list[bytes]) -> list[str]:
    data = parts[0]
    total, uniq = struct.unpack_from("<II", data, 0)
    bounds = []
    acc = 0
    for p in parts:
        acc += len(p)
        bounds.append(acc)
    blob = b"".join(parts)
    pos = 8
    out: list[str] = []

    def boundary(p: int) -> int | None:
        for b in bounds:
            if p < b:
                return b
        return None

    for _ in range(uniq):
        cch, flags = struct.unpack_from("<HB", blob, pos)
        pos += 3
        rich = flags & 8
        ext = flags & 4
        runs = ext_len = 0
        if rich:
            runs = struct.unpack_from("<H", blob, pos)[0]
            pos += 2
        if ext:
            ext_len = struct.unpack_from("<I", blob, pos)[0]
            pos += 4
        wide = flags & 1
        chars: list[str] = []
        left = cch
        while left:
            b = boundary(pos)
            avail = (b - pos) // (2 if wide else 1)
            take = min(left, avail)
            raw = blob[pos:pos + take * (2 if wide else 1)]
            chars.append(raw.decode("utf-16-le") if wide else raw.decode("latin-1"))
            pos += len(raw)
            left -= take
            if left:
                wide = blob[pos] & 1
                pos += 1
        pos += 4 * runs + ext_len
        out.append("".join(chars))
    return out


class XlsBook:
    def __init__(self, source):
        data = source if isinstance(source, bytes) else (
            open(source, "rb").read() if isinstance(source, (str, bytes.__class__)) or hasattr(source, "__fspath__")
            else source.read()
        )
        self.stream = _ole_stream(data)
        self._sheets: dict[str, int] = {}
        self._shared: list[str] = []
        parts: list[bytes] | None = None
        depth = 0
        for rid, body, _ in _records(self.stream):
            if rid == 0x809:
                depth += 1
                if depth > 1:
                    break
            elif rid == 0x85:
                off = struct.unpack_from("<I", body, 0)[0]
                nch, fl = body[6], body[7]
                name = body[8:8 + nch * (2 if fl & 1 else 1)].decode("utf-16-le" if fl & 1 else "latin-1")
                self._sheets[name] = off
            elif rid == 0xFC:
                parts = [body]
            elif rid == 0x3C and parts is not None:
                parts.append(body)
            elif parts is not None:
                self._shared = _sst(parts)
                parts = None
        if parts is not None:
            self._shared = _sst(parts)

    def sheet_names(self) -> list[str]:
        return list(self._sheets)

    def rows(self, name: str) -> list[dict]:
        if name not in self._sheets:
            raise KeyError(f"sheet {name!r} not in workbook (have: {', '.join(self._sheets)})")
        cells: dict[int, dict] = {}
        first = True
        for rid, b, _ in _records(self.stream, self._sheets[name]):
            if rid == 0x809:
                if not first:
                    break
                first = False
            elif rid == 0x0A:
                break
            elif rid == 0xFD:
                r, c, _x, i = struct.unpack_from("<HHHI", b, 0)
                cells.setdefault(r, {})[c] = self._shared[i]
            elif rid == 0x203:
                r, c, _x, v = struct.unpack_from("<HHHd", b, 0)
                cells.setdefault(r, {})[c] = _fmt(v)
            elif rid == 0x27E:
                r, c, _x, v = struct.unpack_from("<HHHI", b, 0)
                cells.setdefault(r, {})[c] = _fmt(_rk(v))
            elif rid == 0xBD:
                r, c0 = struct.unpack_from("<HH", b, 0)
                for k in range((len(b) - 6) // 6):
                    v = struct.unpack_from("<I", b, 4 + 6 * k + 2)[0]
                    cells.setdefault(r, {})[c0 + k] = _fmt(_rk(v))
            elif rid == 0x204:
                r, c, _x, n = struct.unpack_from("<HHHH", b, 0)
                fl = b[8]
                cells.setdefault(r, {})[c] = b[9:9 + n * (2 if fl & 1 else 1)].decode(
                    "utf-16-le" if fl & 1 else "latin-1"
                )
            elif rid == 0x06:
                r, c, _x = struct.unpack_from("<HHH", b, 0)
                if b[12:14] != b"\xff\xff":
                    cells.setdefault(r, {})[c] = _fmt(struct.unpack_from("<d", b, 6)[0])
        out = []
        for r in sorted(cells):
            d = {_col_letters(c): v.strip() for c, v in sorted(cells[r].items()) if v.strip()}
            if d:
                d["_r"] = r + 1
                out.append(d)
        return out
