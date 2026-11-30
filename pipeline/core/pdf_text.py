from __future__ import annotations

import re
import zlib

def _inflate(b):
    try:
        return zlib.decompress(b)
    except zlib.error:
        try:
            return zlib.decompressobj().decompress(b)
        except zlib.error:
            return b""

class PDF:
    def __init__(self, data):
        self.data = data
        self.objs = {}
        self._scan()
        self._objstms()

    def _scan(self):
        for m in re.finditer(rb"(\d+)\s+(\d+)\s+obj\b", self.data):
            num = int(m.group(1)); start = m.end()
            end = self.data.find(b"endobj", start)
            if end < 0:
                continue
            body = self.data[start:end]
            s = body.find(b"stream")
            stream = None
            if s >= 0 and (body[s + 6:s + 8] == b"\r\n" or body[s + 6:s + 7] == b"\n"):
                head = body[:s]
                off = s + (8 if body[s + 6:s + 8] == b"\r\n" else 7)
                lm = re.search(rb"/Length\s+(\d+)(?!\s+\d+\s+R)", head)
                if lm:
                    ln = int(lm.group(1))
                    raw = self.data[start + off:start + off + ln]
                else:
                    e = self.data.find(b"endstream", start + off)
                    raw = self.data[start + off:e]
                stream = raw
                body = head
            self.objs[num] = (body, stream)

    def stream(self, num):
        d, s = self.objs.get(num, (b"", None))
        if s is None:
            return b""
        if b"FlateDecode" in d:
            return _inflate(s)
        return s

    def _objstms(self):
        for num, (d, s) in list(self.objs.items()):
            if s is not None and b"/ObjStm" in d:
                data = self.stream(num)
                n = int(re.search(rb"/N\s+(\d+)", d).group(1)); first = int(re.search(rb"/First\s+(\d+)", d).group(1))
                nums = data[:first].split()
                for i in range(n):
                    on = int(nums[2 * i]); off = int(nums[2 * i + 1])
                    nxt = int(nums[2 * i + 3]) if i + 1 < n else len(data) - first
                    if on not in self.objs or self.objs[on][0] == b"":
                        self.objs[on] = (data[first + off:first + nxt], None)

    def resolve(self, b):
        m = re.fullmatch(rb"\s*(\d+)\s+\d+\s+R\s*", b)
        return self.objs.get(int(m.group(1)), (b"", None))[0] if m else b

def _dict_value(d, key):
    m = re.search(rb"/" + key + rb"(?![A-Za-z])\s*", d)
    if not m:
        return None
    i = m.end()
    if d[i:i + 2] == b"<<":
        depth = 0; j = i
        while j < len(d):
            if d[j:j + 2] == b"<<": depth += 1; j += 2; continue
            if d[j:j + 2] == b">>":
                depth -= 1; j += 2
                if depth == 0: return d[i:j]
                continue
            j += 1
        return d[i:]
    if d[i:i + 1] == b"[":
        return d[i:d.find(b"]", i) + 1]
    r = re.match(rb"\d+\s+\d+\s+R", d[i:])
    return r.group(0) if r else None

def parse_cmap(b):
    m = {}
    for blk in re.findall(rb"beginbfchar(.*?)endbfchar", b, re.S):
        for a, u in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
            m[int(a, 16)] = bytes.fromhex(u.decode()).decode("utf-16-be", "replace")
    for blk in re.findall(rb"beginbfrange(.*?)endbfrange", b, re.S):
        for a, z, rest in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]+>)", blk):
            a, z = int(a, 16), int(z, 16)
            if rest.startswith(b"["):
                for k, u in enumerate(re.findall(rb"<([0-9A-Fa-f]+)>", rest)):
                    m[a + k] = bytes.fromhex(u.decode()).decode("utf-16-be", "replace")
            else:
                base = bytes.fromhex(rest[1:-1].decode())
                val = int.from_bytes(base, "big")
                for k in range(z - a + 1):
                    v = val + k
                    m[a + k] = v.to_bytes(len(base), "big").decode("utf-16-be", "replace")
    two = bool(re.search(rb"begincodespacerange\s*<[0-9A-Fa-f]{4}>", b))
    return m, two

_TOK = re.compile(rb"\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]*>|\[|\]|/[^\s/\[\]()<>]+|[-+]?\d*\.?\d+|[A-Za-z'\"*]+")

def _unescape(s):
    out = bytearray(); i = 0
    while i < len(s):
        c = s[i]
        if c == 0x5C and i + 1 < len(s):
            n = s[i + 1]
            if n in b"nrtbf":
                out.append({ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}[n]); i += 2
            elif 48 <= n <= 55:
                j = i + 1; o = b""
                while j < len(s) and len(o) < 3 and 48 <= s[j] <= 55:
                    o += bytes([s[j]]); j += 1
                out.append(int(o, 8) & 255); i = j
            elif n in (10, 13):
                i += 2
            else:
                out.append(n); i += 2
        else:
            out.append(c); i += 1
    return bytes(out)

def page_text(pdf, page_dict):
    res = _dict_value(page_dict, rb"Resources")
    res = pdf.resolve(res) if res else b""
    fonts_d = _dict_value(res, rb"Font")
    fonts_d = pdf.resolve(fonts_d) if fonts_d else b""
    fonts = {}
    for name, ref in re.findall(rb"/([^\s/<>\[\]]+)\s+(\d+)\s+\d+\s+R", fonts_d):
        fd = pdf.objs.get(int(ref), (b"", None))[0]
        tu = re.search(rb"/ToUnicode\s+(\d+)\s+\d+\s+R", fd)
        cmap, two = parse_cmap(pdf.stream(int(tu.group(1)))) if tu else ({}, False)
        if b"/Type0" in fd: two = True
        fonts[name] = (cmap, two)
    cont = _dict_value(page_dict, rb"Contents") or b""
    data = b"\n".join(pdf.stream(int(n)) for n in re.findall(rb"(\d+)\s+\d+\s+R", cont))
    out = []; cur = ({}, False); stack = []; last_y = None

    def dec(tok):
        if tok.startswith(b"("):
            raw = _unescape(tok[1:-1])
        else:
            h = re.sub(rb"\s", b"", tok[1:-1])
            if len(h) % 2: h += b"0"
            raw = bytes.fromhex(h.decode())
        cmap, two = cur
        if two:
            codes = [int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw) - 1, 2)]
        else:
            codes = list(raw)
        return "".join(cmap.get(c, chr(c) if not cmap and 32 <= c < 127 else "") for c in codes)

    in_arr = False; arr = []
    for m in _TOK.finditer(data):
        t = m.group(0)
        if t == b"[":
            in_arr = True; arr = []; continue
        if t == b"]":
            in_arr = False; stack.append(("arr", arr)); continue
        if in_arr:
            if t[:1] in b"(<" :
                arr.append(dec(t))
            else:
                try:
                    if float(t) < -180: arr.append(" ")
                except ValueError:
                    pass
            continue
        c0 = t[:1]
        if c0 in b"(<":
            stack.append(("str", dec(t))); continue
        if c0 == b"/":
            stack.append(("name", t[1:])); continue
        if re.fullmatch(rb"[-+]?\d*\.?\d+", t):
            stack.append(("num", float(t))); continue
        op = t
        if op == b"Tf":
            names = [v for k, v in stack if k == "name"]
            if names: cur = fonts.get(names[-1], ({}, False))
        elif op in (b"Tj", b"'", b'"'):
            s = [v for k, v in stack if k == "str"]
            if op != b"Tj": out.append("\n")
            if s: out.append(s[-1])
        elif op == b"TJ":
            a = [v for k, v in stack if k == "arr"]
            if a: out.append("".join(a[-1]))
        elif op in (b"Td", b"TD"):
            nums = [v for k, v in stack if k == "num"]
            if len(nums) >= 2 and abs(nums[-1]) > 0.01: out.append("\n")
            elif len(nums) >= 2 and nums[-2] > 1.0: out.append(" ")
        elif op == b"Tm":
            nums = [v for k, v in stack if k == "num"]
            if len(nums) >= 6:
                y = nums[-1]
                out.append("\n" if last_y is None or abs(y - last_y) > 0.5 else " ")
                last_y = y
        elif op == b"T*":
            out.append("\n")
        elif op == b"ET":
            pass
        stack = []
    return "".join(out)

def pages(pdf):
    root = None
    for num, (d, s) in pdf.objs.items():
        if re.search(rb"/Type\s*/Catalog", d):
            root = d; break
    order = []
    def walk(ref_bytes):
        d = pdf.resolve(ref_bytes)
        if re.search(rb"/Type\s*/Pages", d):
            kids = _dict_value(d, rb"Kids") or b""
            for n in re.findall(rb"(\d+)\s+\d+\s+R", kids):
                walk(n + b" 0 R")
        elif re.search(rb"/Type\s*/Page\b", d):
            order.append(d)
    if root:
        pr = _dict_value(root, rb"Pages")
        if pr: walk(pr)
    if not order:
        order = [d for num, (d, s) in sorted(pdf.objs.items()) if re.search(rb"/Type\s*/Page\b", d)]
    return order

def extract(path):
    with open(path, "rb") as f:
        pdf = PDF(f.read())
    return [page_text(pdf, p) for p in pages(pdf)]
