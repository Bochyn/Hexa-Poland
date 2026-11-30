import math
import struct
import sys
import zlib
from pathlib import Path

NV = (0x20, 0x30, 0x3C, 255)
SL = (0x6B, 0x8A, 0x92, 255)
WH = (255, 255, 255, 255)
RD = (0xC8, 0x35, 0x2F, 255)
BG = (0xED, 0xED, 0xED, 255)
HEX = {c: "#%02X%02X%02X" % c[:3] for c in (NV, SL, WH, RD)}

R = 78.45
STROKE = 8.17
S3 = math.sqrt(3) / 2
CENTRES = [(256.0, 256.0), (410.63, 256.0), (333.31, 389.95), (178.69, 389.95),
           (101.37, 256.0), (178.69, 121.59), (333.31, 121.59)]


def hex_points(cx, cy, r=R):
    w = r * S3
    return [(cx, cy - r), (cx + w, cy - r / 2), (cx + w, cy + r / 2), (cx, cy + r), (cx - w, cy + r / 2), (cx - w, cy - r / 2)]


def flag_halves(cx, cy, r=R):
    p = hex_points(cx, cy, r)
    w = r * S3
    return [p[0], p[1], (cx + w, cy), (cx - w, cy), p[5]], [(cx - w, cy), (cx + w, cy), p[2], p[3], p[4]]


def pts(points):
    return " ".join("%.2f,%.2f" % p for p in points)


def svg():
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">']
    sw = 'stroke-width="%.2f" stroke-linejoin="round"' % STROKE
    for i, (cx, cy) in enumerate(CENTRES[:6]):
        c = HEX[NV if i == 0 else SL]
        out.append('<polygon points="%s" fill="%s" stroke="%s" %s/>' % (pts(hex_points(cx, cy)), c, c, sw))
    cx, cy = CENTRES[6]
    up, low = flag_halves(cx, cy)
    out.append('<polygon points="%s" fill="%s"/>' % (pts(up), HEX[WH]))
    out.append('<polygon points="%s" fill="%s"/>' % (pts(low), HEX[RD]))
    out.append('<polygon points="%s" fill="none" stroke="%s" %s/>' % (pts(hex_points(cx, cy)), HEX[NV], sw))
    out.append("</svg>")
    return "".join(out) + "\n"


def tuned(size):
    if size == 16:
        w, h, dy, outline = 4, 5, 0, False
        middle, top, bottom = [(1, 5), (6, 5), (11, 5)], [(3, 0), (9, 0)], [(3, 10), (9, 10)]
        widths = [2, 4, 4, 4, 2]
    else:
        w, h, dy, outline = 8, 10, 2, True
        middle, top, bottom = [(2, 9), (12, 9), (22, 9)], [(7, 0), (17, 0)], [(7, 18), (17, 18)]
        widths = [2, 6, 8, 8, 8, 8, 8, 8, 6, 2]
    cell = {(x, y) for y, n in enumerate(widths) for x in range((w - n) // 2, (w - n) // 2 + n)}
    grid = {}

    def put(origin, colour):
        for x, y in cell:
            grid[(origin[0] + x, origin[1] + y + dy)] = colour

    for i, origin in enumerate(middle):
        put(origin, NV if i == 1 else SL)
    for origin in bottom:
        put(origin, SL)
    put(top[0], SL)
    fx, fy = top[1]
    for x, y in cell:
        colour = WH if y + .5 < h / 2 else RD
        edge = [(x + a, y + b) not in cell for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        if (outline and any(edge)) or (size == 16 and y < 2 and (edge[0] or edge[1] or edge[3])):
            colour = NV
        grid[(fx + x, fy + y + dy)] = colour
    return grid


def png_bytes(size, pixel, alpha):
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            c = pixel(x, y)
            row += bytes(c if alpha else c[:3])
        rows.append(bytes(row))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6 if alpha else 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
            + chunk(b"IEND", b""))


def inside(poly, x, y):
    sign = None
    for i, (x1, y1) in enumerate(poly):
        x2, y2 = poly[(i + 1) % len(poly)]
        c = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
        if abs(c) < 1e-9:
            continue
        if sign is None:
            sign = c > 0
        elif sign != (c > 0):
            return False
    return True


def edge_distance(poly, x, y):
    best = 1e9
    for i, (x1, y1) in enumerate(poly):
        x2, y2 = poly[(i + 1) % len(poly)]
        dx, dy = x2 - x1, y2 - y1
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
    return best


def apple_icon(size=180, cluster=124, samples=4):
    xs = [p[0] for c in CENTRES for p in hex_points(*c)]
    ys = [p[1] for c in CENTRES for p in hex_points(*c)]
    x0, x1, y0, y1 = min(xs) - STROKE / 2, max(xs) + STROKE / 2, min(ys) - STROKE / 2, max(ys) + STROKE / 2
    k = cluster / (x1 - x0)
    ox, oy = (size - k * (x1 - x0)) / 2 - k * x0, (size - k * (y1 - y0)) / 2 - k * y0

    def tr(points):
        return [(ox + k * px, oy + k * py) for px, py in points]

    half = k * STROKE / 2
    layers = []
    for i, c in enumerate(CENTRES[:6]):
        col = NV if i == 0 else SL
        layers.append((tr(hex_points(*c)), col, col))
    up, low = flag_halves(*CENTRES[6])
    flag = tr(hex_points(*CENTRES[6]))
    layers += [(tr(up), WH, None), (tr(low), RD, None), (flag, None, NV)]

    def sample(x, y):
        colour = BG
        for poly, fill, line in layers:
            if fill and inside(poly, x, y):
                colour = fill
            if line and edge_distance(poly, x, y) <= half:
                colour = line
        return colour

    def pixel(px, py):
        acc = [0, 0, 0]
        for sy in range(samples):
            for sx in range(samples):
                c = sample(px + (sx + .5) / samples, py + (sy + .5) / samples)
                for j in range(3):
                    acc[j] += c[j]
        n = samples * samples
        return tuple(int(round(v / n)) for v in acc) + (255,)

    return png_bytes(size, pixel, alpha=False)


def build():
    files = {"favicon.svg": svg().encode()}
    for size in (16, 32):
        grid = tuned(size)
        files["favicon-%d.png" % size] = png_bytes(size, lambda x, y, g=grid: g.get((x, y), (0, 0, 0, 0)), alpha=True)
    files["apple-touch-icon.png"] = apple_icon()
    return files


def main(out_dir=None):
    out = Path(out_dir) if out_dir else Path(__file__).resolve().parents[2]
    out.mkdir(parents=True, exist_ok=True)
    for name, data in build().items():
        (out / name).write_bytes(data)
        print("wrote", out / name)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
