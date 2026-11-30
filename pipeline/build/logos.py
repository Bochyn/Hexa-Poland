from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import signal
import struct
import subprocess
import tempfile
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

from ..core.paths import RAW, WEB_DATA
from ..core.store import load_interim, write_web
from ..sources.pl_cit_logos import RULE_TEXTS, file_text, generic_url, image_size, institution_hit, registered_domain, sniff

REQUIRES = ["pl_cit_logos", "finance.json"]
PRODUCES = ["logos.json"]

MAX_BYTES = 49152
BOX_W, BOX_H = 168, 84
MAX_PX = BOX_W
MIN_PX = 48
TINY_PX = 64
EMPTY_SHARE = 0.01
GLYPH_DOMINANT = 0.9
GLYPH_FILL = 0.6
FAVICON_KINDS = ("icon", "apple-touch-icon")
PHOTO_COLOURS = 300
PHOTO_JPEG_COLOURS = 150
LIGHT_MIN = 200
LIGHT_ONLY = 0.85
SVG_LOSS_INK = 0.05
SVG_LOSS_EDGE = 4
BG_WHITE = 235
BG_OPAQUE = 250
BG_INK = 250
BG_LOSS = 0.5
CHROME_TIMEOUT = 90
MAX_DEPTH = 64
BAD_RENDER_SHARE = 0.5


def _find_chrome() -> Path:
    env = os.environ.get("CHROME")
    if env:
        return Path(env)
    mac = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if mac.exists():
        return mac
    for name in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return mac


CHROME = _find_chrome()
NOTICE = ("Logos are trademarks of their owners, are not covered by the MIT licence of this project, and are removed on the owner's request.",
          "Logotypy są znakami towarowymi ich właścicieli, nie są objęte licencją MIT tego projektu i są usuwane na prośbę właściciela.")

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
XML_NS = "http://www.w3.org/XML/1998/namespace"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)

DROP_TAGS = {"script", "foreignObject", "metadata", "animate", "set", "animateMotion", "animateTransform", "iframe",
             "object", "embed", "audio", "video", "canvas", "handler", "listener"}
TEXT_TAGS = {"text", "tspan", "textPath", "style", "title", "desc"}
DATA_IMAGE = re.compile(r"^data:image/(png|jpe?g|gif|webp);base64,[A-Za-z0-9+/=\s]*$", re.I)
URL_CALL = re.compile(r"url\(", re.I)
LOCAL_URL = re.compile(r"url\(\s*(['\"]?)#[^\s'\")]+\1\s*\)", re.I)
CSS_REFUSED = re.compile(r"\\|image-set|@import|@namespace|//", re.I)
FONT_FACE = re.compile(r"@font-face\s*\{[^}]*\}", re.I)
SIMPLE_DOCTYPE = re.compile(r"<!DOCTYPE\s+svg(\s+PUBLIC\s+\"[^\"<>\[\]]*\"(\s+\"[^\"<>\[\]]*\")?)?\s*>", re.I)
EMAIL_LIKE = re.compile(rb"[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
BAD_VALUE = re.compile(r"javascript:|vbscript:|expression\s*\(|data:text", re.I)


def css_refused(css: str) -> bool:
    return bool(CSS_REFUSED.search(css) or BAD_VALUE.search(css) or len(URL_CALL.findall(css)) != len(LOCAL_URL.findall(css)))


def clean_css(css: str) -> str:
    css = FONT_FACE.sub("", css)
    return "" if css_refused(css) else css


def _local(name: str) -> tuple[str, str]:
    if name.startswith("{"):
        ns, _, local = name[1:].partition("}")
        return ns, local
    return "", name


def _num(v: str | None) -> float | None:
    m = re.fullmatch(r"\s*([0-9]*\.?[0-9]+)\s*(px)?\s*", v or "")
    return float(m.group(1)) if m else None


def _box_num(v: str) -> float | None:
    m = re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", v)
    return float(v) if m and math.isfinite(float(v)) else None


def _clean_element(root: ET.Element) -> None:
    todo = [(root, 1)]
    while todo:
        el, depth = todo.pop()
        if depth > MAX_DEPTH:
            raise ValueError("SVG is nested too deeply")
        for child in list(el):
            ns, local = _local(child.tag)
            if ns != SVG_NS or local in DROP_TAGS:
                el.remove(child)
            else:
                todo.append((child, depth + 1))
        _clean_attributes(el)


def _clean_attributes(el: ET.Element) -> None:
    attrs = {}
    for name, value in el.attrib.items():
        ns, local = _local(name)
        if ns not in ("", XLINK_NS, XML_NS) or local.lower().startswith("on"):
            continue
        if ns == XML_NS and local != "space":
            continue
        value = re.sub(r"\s+", " ", value).strip()
        if local == "href":
            if not (value.startswith("#") or DATA_IMAGE.match(value)):
                continue
        elif local == "style":
            value = clean_css(value)
            if not value:
                continue
        elif css_refused(value):
            continue
        attrs[name] = value
    el.attrib.clear()
    el.attrib.update(attrs)
    _, local = _local(el.tag)
    if local == "style":
        el.text = clean_css(el.text or "")
    if local not in TEXT_TAGS:
        el.text = el.text if (el.text or "").strip() else None
    el.tail = el.tail if (el.tail or "").strip() else None


def sanitize_svg(data: bytes) -> tuple[str | None, str]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, "SVG is not UTF-8"
    text = SIMPLE_DOCTYPE.sub("", text, count=1)
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.I):
        return None, "SVG has a DOCTYPE with an internal subset, or an entity"
    try:
        root = ET.fromstring(text)
    except (ET.ParseError, RecursionError):
        return None, "SVG does not parse"
    if _local(root.tag) != (SVG_NS, "svg"):
        return None, "not an SVG document"
    try:
        _clean_element(root)
    except (ValueError, RecursionError) as exc:
        return None, str(exc) if isinstance(exc, ValueError) else "SVG is nested too deeply"
    root.tail = None
    box = (root.get("viewBox") or "").replace(",", " ").split()
    nums = [_box_num(b) for b in box]
    if len(box) == 4 and all(n is not None for n in nums) and nums[2] > 0 and nums[3] > 0:
        root.set("viewBox", " ".join(box))
    else:
        root.attrib.pop("viewBox", None)
        w, h = _num(root.get("width")), _num(root.get("height"))
        if not w or not h:
            return None, "SVG has no viewBox and no width and height"
        root.set("viewBox", f"0 0 {w:g} {h:g}")
    for k in ("width", "height"):
        if root.get(k) is not None and _num(root.get(k)) is None:
            del root.attrib[k]
    try:
        return ET.tostring(root, encoding="unicode"), ""
    except RecursionError:
        return None, "SVG is nested too deeply"


def svg_problems(text: str) -> list[str]:
    out = []
    if re.search(r"<\s*script", text, re.I):
        out.append("contains <script")
    if re.search(r"\son[a-z]+\s*=", text, re.I):
        out.append("contains an event attribute")
    if re.search(r"https?://", re.sub(r"""xmlns(:\w+)?\s*=\s*("[^"]*"|'[^']*')""", "", text), re.I):
        out.append("references http(s)")
    if re.search(r"<\s*foreignObject|<!\s*(DOCTYPE|ENTITY)", text, re.I):
        out.append("contains foreignObject, DOCTYPE or ENTITY")
    if re.search(r"image-set|@import|@namespace", text, re.I) or len(URL_CALL.findall(text)) != len(LOCAL_URL.findall(text)):
        out.append("contains image-set, @import, @namespace or a url() that is not a #fragment")
    styles = re.findall(r"<\s*style\b[^>]*>(.*?)<\s*/\s*style\s*>", text, re.I | re.S) + \
        [a[1:-1] for a in re.findall(r"""\bstyle\s*=\s*("[^"]*"|'[^']*')""", text, re.I)]
    if any("//" in c for c in styles):
        out.append("contains // (a protocol-relative address) in a style")
    if any("\\" in c for c in styles) or any("\\" in a[1:-1] for a in re.findall(r"""=\s*("[^"]*"|'[^']*')""", text)):
        out.append("contains a backslash (a CSS escape) in a style or an attribute")
    if re.search(r"""\b(xlink:)?href\s*=\s*["'](?!#|data:image/(png|jpe?g|gif|webp);base64,)""", text, re.I):
        out.append("contains a link that is not a #fragment or an embedded image")
    return out


def png_pixels(data: bytes) -> tuple[int, int, bytes] | None:
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    pos, idat, w, h, ctype, depth = 8, [], 0, 0, 0, 0
    while pos + 8 <= len(data):
        n, kind = int.from_bytes(data[pos:pos + 4], "big"), data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            w, h, depth, ctype = int.from_bytes(body[:4], "big"), int.from_bytes(body[4:8], "big"), body[8], body[9]
        elif kind == b"IDAT":
            idat.append(body)
        pos += 12 + n
    if depth != 8 or ctype not in (2, 6):
        return None
    bpp = 4 if ctype == 6 else 3
    raw, stride = zlib.decompress(b"".join(idat)), w * bpp
    prev, out = bytearray(stride), bytearray()
    for y in range(h):
        f, row = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = row[i - bpp] if i >= bpp else 0
            b, c = prev[i], (prev[i - bpp] if i >= bpp else 0)
            if f == 1:
                row[i] = (row[i] + a) & 255
            elif f == 2:
                row[i] = (row[i] + b) & 255
            elif f == 3:
                row[i] = (row[i] + ((a + b) >> 1)) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                row[i] = (row[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = row
        out += row if bpp == 4 else bytearray(b for j in range(0, stride, 3) for b in (*row[j:j + 3], 255))
    return w, h, bytes(out)


def rgba_png(w: int, h: int, rgba: bytes | bytearray) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(rgba[y * w * 4:(y + 1) * w * 4]) for y in range(h))
    for level in (9, 8, 7, 6, 5):
        idat = zlib.compress(raw, level)
        if not EMAIL_LIKE.search(idat):
            break
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", idat) + chunk(b"IEND", b""))


def _light(px) -> bool:
    return px[3] >= BG_OPAQUE and min(px[0], px[1], px[2]) >= BG_WHITE


def remove_light_background(png: bytes) -> tuple[bytes, float]:
    px = png_pixels(png)
    if px is None:
        return png, 0.0
    w, h, rgba = px
    rgba = bytearray(rgba)
    at = lambda i: rgba[4 * i:4 * i + 4]
    if not all(_light(at(i)) for i in (0, w - 1, (h - 1) * w, h * w - 1)):
        return rgba_png(w, h, rgba), 0.0
    ink0 = sum(1 for i in range(w * h) if rgba[4 * i + 3] >= 16 and min(rgba[4 * i:4 * i + 3]) < BG_INK)
    seen = bytearray(w * h)
    stack = [i for i in range(w * h) if (i % w in (0, w - 1) or i < w or i >= (h - 1) * w) and _light(at(i))]
    for i in stack:
        seen[i] = 1
    fill = []
    while stack:
        i = stack.pop()
        fill.append(i)
        x = i % w
        for j in ((i - 1) if x else -1, (i + 1) if x < w - 1 else -1, i - w, i + w):
            if 0 <= j < w * h and not seen[j] and _light(at(j)):
                seen[j] = 1
                stack.append(j)
    for i in fill:
        v = min(rgba[4 * i:4 * i + 3])
        if v == 255:
            rgba[4 * i:4 * i + 4] = b"\x00\x00\x00\x00"
            continue
        x, y = i % w, i // w
        ink = None
        for r in (1, 2):
            near = [(abs(dx) + abs(dy), j) for dy in range(-r, r + 1) for dx in range(-r, r + 1)
                    if 0 <= x + dx < w and 0 <= y + dy < h and (j := (y + dy) * w + x + dx) != i and not seen[j] and rgba[4 * j + 3] >= 16]
            if near:
                ink = min(near)[1]
                break
        if ink is None:
            alpha, colour = round(255 * max(0.0, min(1.0, (255 - v) / (255 - BG_WHITE)))), None
        else:
            m = min(rgba[4 * ink:4 * ink + 3])
            alpha, colour = round(255 * max(0.0, min(1.0, (255 - v) / max(255 - m, 255 - BG_WHITE)))), rgba[4 * ink:4 * ink + 3]
        if colour is not None:
            rgba[4 * i:4 * i + 3] = colour
        elif alpha:
            a = alpha / 255
            for k in range(3):
                rgba[4 * i + k] = max(0, min(255, round((rgba[4 * i + k] - 255 * (1 - a)) / a)))
        rgba[4 * i + 3] = alpha
    ink1 = sum(1 for i in range(w * h) if rgba[4 * i + 3] >= 16 and min(rgba[4 * i:4 * i + 3]) < BG_WHITE)
    return rgba_png(w, h, rgba), (1 - ink1 / ink0) if ink0 else 0.0


def _components(mask: bytearray, w: int, h: int) -> list[int]:
    seen, sizes = bytearray(w * h), []
    for start in range(w * h):
        if not mask[start] or seen[start]:
            continue
        seen[start], stack, n = 1, [start], 0
        while stack:
            i = stack.pop()
            n += 1
            x = i % w
            for j in ((i - 1) if x else -1, (i + 1) if x < w - 1 else -1, i - w, i + w):
                if 0 <= j < w * h and mask[j] and not seen[j]:
                    seen[j] = 1
                    stack.append(j)
        sizes.append(n)
    return sizes


def png_stats(data: bytes) -> dict | None:
    px = png_pixels(data)
    if px is None:
        return None
    w, h, rgba = px
    ink = marks = 0
    weight = light_weight = 0
    colours: set = set()
    mark_colours: dict = {}
    mask = bytearray(w * h)
    x0 = y0 = 10 ** 9
    x1 = y1 = -1
    for n, i in enumerate(range(0, len(rgba), 4)):
        r, g, b, a = rgba[i:i + 4]
        if a < 16:
            continue
        ink += 1
        white = min(r, g, b) >= 235
        weight += a
        if min(r, g, b) >= LIGHT_MIN:
            light_weight += a
        q = (r >> 4, g >> 4, b >> 4)
        colours.add(q)
        if not white:
            marks += 1
            mask[n] = 1
            x0, x1, y0, y1 = min(x0, n % w), max(x1, n % w), min(y0, n // w), max(y1, n // w)
            mark_colours[q] = mark_colours.get(q, 0) + 1
    sizes = [z for z in _components(mask, w, h) if z * 100 >= marks] if marks else []
    return {"ink": ink / (w * h), "marks": marks / (w * h), "light": light_weight / weight if weight else 0.0, "colours": len(colours),
            "shapes": len(sizes), "dominant": max(mark_colours.values()) / marks if marks else 0.0,
            "fill": marks / ((x1 - x0 + 1) * (y1 - y0 + 1)) if marks else 0.0}


def png_has_ink(data: bytes) -> bool:
    st = png_stats(data)
    return True if st is None else st["ink"] > 0


class ChromeError(RuntimeError):
    pass


def chrome_png(src: Path, w: int, h: int) -> bytes:
    if not CHROME.exists():
        raise RuntimeError(f"Google Chrome not found at {CHROME}: it scales the bitmap logos")
    kind = sniff(src.read_bytes()[:4096])
    name = "in." + {"jpeg": "jpg"}.get(kind, kind or "img")
    with tempfile.TemporaryDirectory(prefix="logos-") as tmp:
        d = Path(tmp)
        shutil.copyfile(src, d / name)
        (d / "p.html").write_text(
            "<!doctype html><meta charset=utf-8><style>html,body{margin:0;background:transparent;overflow:hidden}"
            f"img{{display:block;width:{w}px;height:{h}px;object-fit:contain}}</style><img src=\"{name}\">")
        out = d / "out.png"
        proc = subprocess.Popen(
            [str(CHROME), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--proxy-server=127.0.0.1:9", f"--user-data-dir={d / 'profile'}",
             f"--screenshot={out}", f"--window-size={w},{h}", "--default-background-color=00000000", (d / "p.html").as_uri()],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True)
        try:
            _, err = proc.communicate(timeout=CHROME_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise ChromeError(f"Chrome did not finish in {CHROME_TIMEOUT} s") from None
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            proc.wait()
            if proc.stderr:
                proc.stderr.close()
        png = out.read_bytes() if out.exists() else b""
        if not png.startswith(b"\x89PNG"):
            tail = (err or b"").decode("utf-8", "replace").strip()[-200:]
            raise ChromeError(f"Chrome exited with {proc.returncode} and wrote no PNG: {tail}")
        return png


def svg_box(svg: str, box: tuple[int, int] = (BOX_W, BOX_H)) -> tuple[int, int]:
    m = re.search(r'viewBox="\s*[-+\d.eE]+\s+[-+\d.eE]+\s+([-+\d.eE]+)\s+([-+\d.eE]+)', svg)
    vw, vh = (float(m.group(1)), float(m.group(2))) if m else (1.0, 1.0)
    s = min(box[0] / vw, box[1] / vh)
    return max(1, min(box[0], round(vw * s))), max(1, min(box[1], round(vh * s)))


def ink_summary(png: bytes) -> tuple[int, tuple[int, int, int, int] | None]:
    px = png_pixels(png)
    if px is None:
        return 0, None
    w, _, rgba = px
    n, x0, y0, x1, y1 = 0, 10 ** 9, 10 ** 9, -1, -1
    for i in range(3, len(rgba), 4):
        if rgba[i] >= 16:
            k = i // 4
            n, x0, x1, y0, y1 = n + 1, min(x0, k % w), max(x1, k % w), min(y0, k // w), max(y1, k // w)
    return n, ((x0, y0, x1, y1) if n else None)


def ink_lost(original: bytes, rewritten: bytes) -> str:
    n0, box0 = ink_summary(original)
    n1, box1 = ink_summary(rewritten)
    if not n0 or box0 is None:
        return ""
    if box1 is None or abs(n1 - n0) > SVG_LOSS_INK * n0 or any(abs(a - b) > SVG_LOSS_EDGE for a, b in zip(box0, box1)):
        return f"the rewritten SVG draws {n1} pixels in box {box1}, the original {n0} in box {box0}"
    return ""


def render_problem(png: bytes, jpeg: bool, favicon: bool = False, photo: int = PHOTO_COLOURS) -> tuple[str, str]:
    st = png_stats(png)
    if st is None:
        return ("", "") if png else ("empty", "renders blank")
    if st["ink"] == 0:
        return "empty", "renders blank"
    if st["ink"] < 0.95 and st["light"] >= LIGHT_ONLY:
        return "near_white", "near-white only, invisible on a light background"
    if st["marks"] < EMPTY_SHARE:
        return "empty", f"almost empty (marks on {st['marks'] * 100:.2f} % of the pixels)"
    if st["ink"] >= 0.95 and st["colours"] <= 1:
        return "empty", "one flat colour"
    if st["colours"] >= photo or (jpeg and st["ink"] >= 0.95 and st["colours"] >= PHOTO_JPEG_COLOURS):
        return "photo", "a photograph, not a logo"
    if favicon and st["shapes"] == 1 and st["dominant"] >= GLYPH_DOMINANT and st["fill"] < GLYPH_FILL:
        return "generic_letter", "a favicon that is one shape in one colour (a letter)"
    return "", ""


def finish_render(png: bytes, jpeg: bool, favicon: bool, photo: int = PHOTO_COLOURS) -> tuple[bytes | None, str, str]:
    code, why = render_problem(png, jpeg, favicon, photo)
    if code:
        return None, code, why
    png, lost = remove_light_background(png)
    if lost > BG_LOSS:
        return None, "bg_loss", f"{lost * 100:.0f} % of the drawing is as light as the white background"
    code, why = render_problem(png, False, favicon, photo)
    if code:
        return None, code, why
    if len(png) > MAX_BYTES:
        return None, "too_big", "over the size limit"
    return png, "", ""


def process_file(path: Path, *, website: bool = False, favicon: bool = False, box: tuple[int, int] = (BOX_W, BOX_H),
                 photo: int = PHOTO_COLOURS) -> tuple[str | None, bytes | None, str, str]:
    data = path.read_bytes()
    kind = sniff(data[:4096])
    if kind is None:
        return None, None, "bad_image", "not a supported image"
    if kind == "svg":
        svg, why = sanitize_svg(data)
        if svg is None:
            return None, None, "bad_svg", why
        out = svg.encode("utf-8")
        if len(out) > MAX_BYTES:
            return None, None, "too_big", "over the size limit"
        with tempfile.TemporaryDirectory(prefix="logos-svg-") as tmp:
            p = Path(tmp) / "x.svg"
            p.write_bytes(out)
            w, h = svg_box(svg, box)
            png = chrome_png(p, w, h)
            code, why = render_problem(png, False, favicon, photo)
            if code:
                return None, None, code, why
            try:
                lost = ink_lost(chrome_png(path, w, h), png)
            except ChromeError:
                lost = ""
            if lost:
                return None, None, "svg_loss", lost
        jpeg = False
    else:
        dims = image_size(data, kind)
        if not dims or min(dims) < 1:
            return None, None, "bad_image", "image size unreadable"
        if website and max(dims) < TINY_PX:
            return None, None, "generic_tiny", f"a tiny favicon ({dims[0]}x{dims[1]} px)"
        if max(dims) < MIN_PX:
            return None, None, "too_small", f"too small ({dims[0]}x{dims[1]} px)"
        s = min(1.0, box[0] / dims[0], box[1] / dims[1])
        png = chrome_png(path, max(1, round(dims[0] * s)), max(1, round(dims[1] * s)))
        jpeg = kind == "jpeg"
    png, code, why = finish_render(png, jpeg, favicon, photo)
    return ("png", png, "", "") if png else (None, None, code, why)


REASONS: dict[str, tuple[str, str]] = {
    "not_fetched": ("not looked up yet", "jeszcze nie sprawdzone"),
    "no_source": ("no Commons logo and no website known", "brak logo w Commons i brak znanej strony"),
    "robots": ("robots.txt disallows or is unavailable", "robots.txt zabrania albo jest niedostępny"),
    "bot_protection": ("bot protection or access refused", "ochrona przed botami lub odmowa dostępu"),
    "no_logo_named": ("the home page names no logo", "strona główna nie wskazuje logo"),
    "unreachable": ("website or logo file not reachable", "strona lub plik logo niedostępny"),
    "institution": ("only an institution logo or a funding banner", "tylko logo instytucji lub baner dofinansowania"),
    "empty": ("blank, almost empty or one flat colour", "pusty, prawie pusty lub jednokolorowy"),
    "generic_letter": ("a favicon that is a single letter", "ikona strony będąca pojedynczą literą"),
    "generic_cms": ("a default icon of a CMS or hosting service", "domyślna ikona systemu CMS lub hostingu"),
    "generic_tiny": ("a tiny favicon", "malutka ikona strony"),
    "generic_shared": ("the same file on the sites of unrelated companies", "ten sam plik na stronach niezwiązanych firm"),
    "svg_loss": ("the SVG lost part of its drawing when made safe", "SVG stracił część rysunku przy zabezpieczaniu"),
    "site_unverified": ("the website does not show the company's NIP or KRS number", "strona nie pokazuje NIP ani KRS firmy"),
    "bg_loss": ("most of the drawing is as light as the white background", "większość rysunku jest tak jasna jak białe tło"),
    "near_white": ("near-white only, invisible on a light background", "tylko prawie białe, niewidoczne na jasnym tle"),
    "photo": ("a photograph, not a logo", "zdjęcie, nie logo"),
    "too_big": ("over the size limit", "ponad limitem rozmiaru"),
    "too_small": ("bitmap too small", "zbyt mały raster"),
    "bad_svg": ("unsafe or unreadable SVG", "niebezpieczny lub nieczytelny SVG"),
    "bad_image": ("not a usable image", "plik nie jest użytecznym obrazem"),
    "render_failed": ("the logo could not be drawn", "nie udało się narysować logo"),
}
REASON_ORDER = list(REASONS)

SOURCE_REASONS = [
    ("not fetched yet", "not_fetched"),
    ("institution logo or funding banner", "institution"),
    ("generic icon of a cms", "generic_cms"),
    ("robots.txt", "robots"),
    ("bot protection", "bot_protection"),
    ("names no logo", "no_logo_named"),
    ("no wikidata logo and no website", "no_source"),
    ("", "unreachable"),
]


def source_code(reason: str) -> str:
    low = reason.lower()
    return next(code for pat, code in SOURCE_REASONS if pat in low)


def counts_rule(logos: dict, missing: dict) -> dict:
    com = sum(1 for v in logos.values() if v["origin"] == "commons")
    web = len(logos) - com
    by: dict[str, int] = {}
    for r in missing.values():
        by[r["code"]] = by.get(r["code"], 0) + 1
    order = sorted(by, key=lambda c: (-by[c], REASON_ORDER.index(c)))
    en = "; ".join(f"{REASONS[c][0]} {by[c]}" for c in order)
    pl = "; ".join(f"{REASONS[c][1]} {by[c]}" for c in order)
    n = len(logos) + len(missing)
    return {"id": "counts",
            "text": f"{n} companies: {com} logos from Wikimedia Commons, {web} from company websites, {len(missing)} without a logo"
                    + (f" ({en})." if en else "."),
            "text_pl": f"{n} firm: {com} logotypów z Wikimedia Commons, {web} ze stron firm, {len(missing)} bez logo"
                       + (f" ({pl})." if pl else ".")}


def _previous_logos(name: str = "logos.json") -> set[str]:
    try:
        return set(json.loads((WEB_DATA / name).read_text())["logos"])
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def listed_nips(finance: dict) -> list[str]:
    return sorted({c["nip"] for e in finance["cities"].values() for c in ((e or {}).get("cit") or {}).get("companies", [])})


def shared_files(files: dict[str, tuple[str, str]]) -> set[str]:
    by_hash: dict[str, dict[str, set[str]]] = {}
    for nip, (h, page) in files.items():
        by_hash.setdefault(h, {}).setdefault(registered_domain(page), set()).add(nip)
    return {n for sites in by_hash.values() if len(sites) > 1 for ns in sites.values() for n in ns}


def rules_texts() -> list[dict]:
    return [
        {"id": "institution",
         "text": "An image that names an institution or a funding programme is not the company's logo and is dropped: a file name, alt text, class "
                 "or surrounding link with a word such as NFOŚiGW, Fundusze Europejskie, Unia Europejska, UE, PARP, NCBR, BGK, KPO, POIR, "
                 "EFRR, dofinansowanie or Rzeczpospolita Polska (a word of the company's own name is exempt). Among the remaining images, one whose "
                 "file name or alt text holds a word of the company's name comes first. A company whose page names only such images has no logo.",
         "text_pl": "Obraz, który nazywa instytucję lub program dofinansowania, nie jest logo firmy i jest odrzucany: nazwa pliku, tekst "
                    "alternatywny, klasa lub otaczający odnośnik ze słowem takim jak NFOŚiGW, Fundusze Europejskie, Unia Europejska, UE, PARP, "
                    "NCBR, BGK, KPO, POIR, EFRR, dofinansowanie czy Rzeczpospolita Polska (słowo z nazwy samej firmy nie liczy się). Wśród "
                    "pozostałych obrazów pierwszy jest ten, którego nazwa pliku lub tekst alternatywny zawiera słowo z nazwy firmy. Firma, "
                    "której strona wskazuje tylko takie obrazy, nie ma logo."},
        {"id": "empty",
         "text": f"A logo is drawn to fit {BOX_W} x {BOX_H} px. It is dropped when it renders blank, when fewer than {EMPTY_SHARE * 100:g} % of its pixels carry a mark "
                 "(a pixel that is neither transparent nor near-white), or when it is a single flat colour over the whole image.",
         "text_pl": f"Logo jest rysowane tak, by zmieściło się w {BOX_W} x {BOX_H} px. Jest odrzucane, gdy rysuje się jako puste, gdy mniej niż {EMPTY_SHARE * 100:g} % jego pikseli niesie znak "
                    "(piksel ani przezroczysty, ani prawie biały) albo gdy jest jednym płaskim kolorem na całym obrazie."},
        {"id": "generic",
         "text": f"A generic image is not a logo and is dropped: a favicon that is a single letter (one shape in one colour that does not fill its "
                 f"box), a default icon of a CMS or hosting service, a bitmap under {TINY_PX} px from a company website, and a file that is "
                 "byte-identical on the sites of unrelated companies (all of them lose it; companies sharing one site keep it).",
         "text_pl": "Obraz ogólny nie jest logo i jest odrzucany: ikona strony będąca pojedynczą literą (jeden kształt w jednym kolorze, który nie "
                    "wypełnia swojego pola), domyślna ikona systemu CMS lub hostingu, raster poniżej "
                    f"{TINY_PX} px ze strony firmy oraz plik identyczny bajt w bajt na stronach niezwiązanych firm (tracą go wszystkie; firmy "
                    "dzielące jedną stronę zachowują go)."},
        {"id": "limits",
         "text": f"A file is a PNG of at most {MAX_BYTES} bytes that fits {BOX_W} x {BOX_H} px (three times the 56 x 28 px frame of the panel); a file over the limit is dropped. "
                 "A logo whose ink is almost only white on a transparent background (it would vanish on a light background; faint edges and shadows "
                 "count by their opacity) is replaced by another logo of the same page when there is one, else dropped; an image with so "
                 f"many colours that it is a photograph is dropped too. An SVG is drawn before and after it is made safe; when the two differ by more than {SVG_LOSS_INK * 100:g} % "
                 f"of the ink or by more than {SVG_LOSS_EDGE} px at the edges of the drawing, the logo is dropped.",
         "text_pl": f"Plik jest PNG o rozmiarze najwyżej {MAX_BYTES} bajtów, mieszczącym się w {BOX_W} x {BOX_H} px (trzykrotność ramki 56 x 28 px w panelu); plik ponad limit jest odrzucany. "
                    "Logo prawie wyłącznie białe na przezroczystym tle (znikłoby na jasnym tle; blade krawędzie i cienie liczą się według swojej "
                    "nieprzezroczystości) jest zastępowane innym logo tej samej strony, jeśli takie jest, a w przeciwnym razie odrzucane; odrzucany jest też obraz o tylu "
                    f"kolorach, że jest zdjęciem. SVG jest rysowany przed zabezpieczeniem i po nim; gdy oba rysunki różnią się o więcej niż {SVG_LOSS_INK * 100:g} % "
                    f"tuszu albo o więcej niż {SVG_LOSS_EDGE} px na krawędziach rysunku, logo jest odrzucane."},
        {"id": "background",
         "text": "Every logo is a PNG with a transparent background. A white background that touches the border of the image is made transparent "
                 "(the edges are softened so no white fringe is left). A coloured or dark background stays: it is part of the mark. White inside "
                 f"the mark stays. A logo that loses more than {BG_LOSS * 100:.0f} % of its drawing to this, because the drawing is as light as the "
                 "background, is dropped.",
         "text_pl": "Każde logo jest plikiem PNG z przezroczystym tłem. Białe tło dotykające brzegu obrazu jest usuwane (krawędzie są wygładzone, "
                    "więc nie zostaje biała obwódka). Kolorowe lub ciemne tło zostaje: jest częścią znaku. Biel wewnątrz znaku zostaje. Logo, które "
                    f"traci przez to ponad {BG_LOSS * 100:.0f} % rysunku, bo rysunek jest tak jasny jak tło, jest odrzucane."},
        {"id": "choice",
         "text": "On a company's home page the logo shown in its header comes first (an image in the header that says logo or links to the home page, "
                 "the background image of the header's logo, the logo the page declares about itself). The icon of the site (favicon, touch icon, "
                 "site icon) is used only when the page shows no logo of its own. Images of plugins, add-ons and cookie or consent banners are never used. "
                 "When the image names the brand the site is named after and that brand is not the company's, another logo that names the company "
                 "is used if the page has one; otherwise the image is kept and marked as doubtful.",
         "text_pl": "Na stronie głównej firmy pierwsze jest logo pokazane w jej nagłówku (obraz w nagłówku, który mówi logo albo prowadzi na stronę główną, "
                    "obraz tła logo w nagłówku, logo, które strona deklaruje o sobie). Ikona strony (favicon, ikona dotykowa, ikona witryny) "
                    "jest używana tylko wtedy, gdy strona nie pokazuje własnego logo. Obrazy wtyczek, dodatków i banerów cookies lub zgód nigdy nie są używane. "
                    "Gdy obraz nazywa markę, od której nazwana jest strona, a marka ta nie jest marką firmy, używane jest inne logo nazywające firmę, "
                    "jeśli strona je ma; w przeciwnym razie obraz zostaje i jest oznaczony jako wątpliwy."},
        {"id": "site",
         "text": "A logo from a website is kept only when the site is the company's own. It is when the address of the site or the name of the logo file holds "
                 "a word of the company's name. When neither does, the company's NIP or KRS number has to be written on the home page or on at most two "
                 "pages it links to (contact, privacy policy, about); otherwise the logo is dropped.",
         "text_pl": "Logo ze strony internetowej zostaje tylko wtedy, gdy strona należy do firmy. Należy, gdy adres strony albo nazwa pliku logo zawiera "
                    "słowo z nazwy firmy. Gdy żadne nie zawiera, NIP lub numer KRS firmy musi być zapisany na stronie głównej albo na najwyżej dwóch stronach, "
                    "do których ona prowadzi (kontakt, polityka prywatności, o nas); w przeciwnym razie logo jest odrzucane."},
    ]


UNVERIFIED = ("website: neither the domain nor the file name holds a word of the company's name, and the NIP or "
              "KRS number is not on the home page or the contact, privacy policy and about pages")


def render_logos(ids: list[str], entries: dict, names: dict, raw: Path, *, unverified: str = UNVERIFIED,
                 box: tuple[int, int] = (BOX_W, BOX_H), photo: int = PHOTO_COLOURS) -> tuple[dict, dict, dict, set]:
    done: dict[str, tuple[str, bytes]] = {}
    chosen: dict[str, dict] = {}
    missing: dict[str, dict] = {}
    render_failed: set[str] = set()

    def refuse(key: str, code: str, detail: str) -> None:
        missing[key] = {"code": code, "reason": detail}

    def attempt(key: str, c: dict, web: bool) -> tuple[str | None, bytes | None, str, str]:
        word = institution_hit(file_text(c["source_url"]), names.get(key)) if web else None
        if word:
            return None, None, "institution", f'the image names an institution or a funding programme ("{word}")'
        if web and (part := generic_url(c["source_url"])):
            return None, None, "generic_cms", f"a default icon of a CMS or hosting service ({part})"
        try:
            return process_file(raw / c["file"], website=web, favicon=web and c.get("kind") in FAVICON_KINDS and not c.get("name_match"), box=box, photo=photo)
        except ChromeError as exc:
            render_failed.add(key)
            return None, None, "render_failed", f"Chrome gave no picture ({exc})"
        except (RecursionError, ValueError, OSError, struct.error, zlib.error) as exc:
            return None, None, "bad_image", f"the file could not be processed ({type(exc).__name__})"

    for key in ids:
        e = entries.get(key)
        if e is None:
            refuse(key, "not_fetched", "not fetched yet")
        elif not e.get("origin"):
            refuse(key, e.get("code") or source_code(e["reason"]), e["reason"])
            if e.get("reason_pl"):
                missing[key]["reason_pl"] = e["reason_pl"]
        else:
            web = e["origin"] == "website"
            if web and "site_match" in e and e["site_match"] is None:
                refuse(key, "site_unverified", unverified)
                continue
            tries = [e] + [{**e, **alt, "doubt": None} for alt in (e.get("alternates") or [])]
            ext, data, code, why = attempt(key, tries[0], web)
            used = tries[0]
            for alt in tries[1:] if code == "near_white" else []:
                got = attempt(key, alt, web)
                if got[1] is not None:
                    (ext, data, code, why), used = got, alt
                    break
            if data is None:
                where = "Commons" if e["origin"] == "commons" else "website"
                refuse(key, code, f"{where}: {why}" if code in ("institution", "generic_cms") else f"{where}: logo refused: {why}")
            else:
                done[key] = (ext, data)
                chosen[key] = used
    return done, chosen, missing, render_failed


def stop_on_broken_chrome(render_failed: set[str], name: str) -> None:
    previous = _previous_logos(name)
    lost = render_failed & previous
    if previous and len(lost) > BAD_RENDER_SHARE * len(previous):
        raise RuntimeError(f"{len(lost)} of the {len(previous)} logos accepted before did not render in this run (Chrome is broken?): "
                           f"web/data/{name.removesuffix('.json')} and {name} are left as they were")


def drop_shared(done: dict, chosen: dict, entries: dict, missing: dict, raw: Path, reason: str) -> None:
    web = [k for k in done if entries[k]["origin"] == "website"]
    shared = shared_files({k: (hashlib.sha256((raw / chosen[k]["file"]).read_bytes()).hexdigest(), entries[k]["page_url"]) for k in web})
    shared |= shared_files({k: (hashlib.sha256(done[k][1]).hexdigest(), entries[k]["page_url"]) for k in web})
    for key in sorted(shared):
        del done[key]
        missing[key] = {"code": "generic_shared", "reason": reason}


def write_logos(folder: str, done: dict, chosen: dict) -> dict[str, dict]:
    out_dir = WEB_DATA / folder
    out_dir.mkdir(exist_ok=True)
    logos: dict[str, dict] = {}
    keep: set[str] = set()
    for key, (ext, data) in done.items():
        e = chosen[key]
        (out_dir / f"{key}.{ext}").write_bytes(data)
        keep.add(f"{key}.{ext}")
        logos[key] = {"file": f"{folder}/{key}.{ext}", "origin": e["origin"], "source_url": e["source_url"],
                      "page_url": e["page_url"], "license": e["license"], "author": e["author"]}
        if e.get("doubt"):
            logos[key]["doubt"] = e["doubt"]
        if e.get("chosen"):
            logos[key]["chosen"], logos[key]["relation"] = e["chosen"], e["relation"]
    for f in out_dir.iterdir():
        if f.is_file() and f.name not in keep:
            f.unlink()
    return logos


def build() -> None:
    finance = json.loads((WEB_DATA / "finance.json").read_text())
    interim = load_interim("pl_cit_logos")
    entries = interim["entries"]
    raw = RAW / "pl_cit_logos"
    done, chosen, missing, render_failed = render_logos(listed_nips(finance), entries, interim["names"], raw)
    stop_on_broken_chrome(render_failed, "logos.json")
    drop_shared(done, chosen, entries, missing, raw, "website: the same file on the sites of unrelated companies")
    logos = write_logos("logos", done, chosen)
    rules = [{"id": k, "text": en, "text_pl": pl} for k, (en, pl) in RULE_TEXTS.items()]
    rules[3:3] = rules_texts()
    rules.append(counts_rule(logos, missing))
    write_web("logos.json", {
        "version": 3, "max_bytes": MAX_BYTES, "max_px": MAX_PX, "max_h": BOX_H, "rules": rules,
        "reasons": {c: {"text": en, "text_pl": pl} for c, (en, pl) in REASONS.items()},
        "notice": {"text": NOTICE[0], "text_pl": NOTICE[1]},
        "logos": dict(sorted(logos.items())), "missing": dict(sorted(missing.items())),
    })


def file_problems(doc: dict, web_dir: Path, folder: str) -> list[str]:
    maxb, maxpx = doc["max_bytes"], doc["max_px"]
    maxh = doc.get("max_h", maxpx // 2)
    problems = []
    for key, e in doc["logos"].items():
        f = web_dir / e["file"]
        if not f.is_file():
            problems.append(f"{key}: {e['file']} missing")
            continue
        data = f.read_bytes()
        if len(data) > maxb:
            problems.append(f"{key}: {len(data)} bytes, over {maxb}")
        dims = image_size(data, "png") if f.suffix == ".png" and data.startswith(b"\x89PNG") else None
        if not dims or dims[0] > maxpx or dims[1] > maxh:
            problems.append(f"{key}: {e['file']} is not a PNG that fits {maxpx} x {maxh} px")
        elif len(data) < 26 or data[25] != 6:
            problems.append(f"{key}: PNG has no alpha channel")
        if e["origin"] not in ("commons", "website"):
            problems.append(f"{key}: origin {e['origin']!r}")
        if e["origin"] == "commons" and not e["license"]:
            problems.append(f"{key}: a Commons logo without a licence")
    bad_codes = sorted({m.get("code") for m in doc["missing"].values() if m.get("code") not in doc["reasons"] or not m.get("reason")} - {None}) \
        or [n for n, m in doc["missing"].items() if not m.get("code")]
    if bad_codes:
        problems.append(f"missing entries without a known reason code or text: {bad_codes[:3]}")
    if any(not (r.get("text") or "").strip() or not (r.get("text_pl") or "").strip() for r in doc["reasons"].values()):
        problems.append("a reason code lacks text or text_pl")
    both = set(doc["logos"]) & set(doc["missing"])
    if both:
        problems.append(f"in logos and missing: {sorted(both)[:3]}")
    listed = {e["file"].removeprefix(folder + "/") for e in doc["logos"].values()}
    stray = sorted(f.name for f in (web_dir / folder).iterdir() if f.is_file() and f.name not in listed) if (web_dir / folder).is_dir() else []
    if stray:
        problems.append(f"{len(stray)} files in {folder}/ not listed, e.g. {stray[:3]}")
    return problems


def shape_problems(doc: dict, name: str) -> list[tuple[str, str]]:
    out = [("FAIL", f"{name} lacks '{k}'") for k in ("version", "max_bytes", "max_px", "rules", "reasons", "notice", "logos", "missing") if k not in doc]
    if out:
        return out
    bad_rules = [r.get("id") for r in doc["rules"] if not (r.get("text") or "").strip() or not (r.get("text_pl") or "").strip()]
    if bad_rules or not doc["rules"]:
        out.append(("FAIL", f"{name} rules without text or text_pl: {bad_rules or 'no rules'}"))
    if not (doc["notice"].get("text") or "").strip() or not (doc["notice"].get("text_pl") or "").strip():
        out.append(("FAIL", f"{name} notice lacks text or text_pl"))
    return out


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / "logos.json"
    if not path.exists():
        return [("NOTE", "logos.json not built (run: build logos --deps)")]
    doc = json.loads(path.read_text())
    out = shape_problems(doc, "logos.json")
    if any("lacks '" in msg for _, msg in out):
        return out
    problems = file_problems(doc, web_dir, "logos")
    fpath = web_dir / "finance.json"
    if fpath.exists():
        want = set(listed_nips(json.loads(fpath.read_text())))
        have = set(doc["logos"]) | set(doc["missing"])
        if want - have:
            problems.append(f"{len(want - have)} companies of finance.json are in neither logos nor missing")
        if have - want:
            problems.append(f"{len(have - want)} entries are not companies of finance.json")
    if problems:
        out.append(("FAIL", f"logos.json: {len(problems)} problems, e.g. {problems[:3]}"))
    else:
        total = sum((web_dir / e["file"]).stat().st_size for e in doc["logos"].values())
        out.append(("PASS", f"logos.json: {len(doc['logos'])} logos ({total / 1e3:.0f} kB), {len(doc['missing'])} companies without one"))
    return out
