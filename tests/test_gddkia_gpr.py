import json
import struct
import unittest

from pipeline.core.paths import INTERIM
from pipeline.sources import gddkia_gpr as g


def row(nr, road, length, sdrr, van, lorry, artic):
    return {"A": nr, "B": road, "F": str(length), "G": "x", "I": str(sdrr), "M": str(van), "N": str(lorry), "O": str(artic)}


class ParseTest(unittest.TestCase):
    def test_sections_need_a_five_digit_number_and_heavy_is_lorry_plus_trailer(self):
        rows = [{"A": "Numer odcinka"}, {"A": "1"}, row("70627.0", "A1", 16.019, 34933, 2331, 372, 6499), row("123", "S2", 1, 1, 1, 1, 1)]
        (s,) = g.parse_sections(rows)
        self.assertEqual((s["nr"], s["road"], s["hgv"], s["sdrr"]), ("70627", "A1", 6871, 34933))

    def test_missing_count_gives_null_not_zero(self):
        r = row("70001", "94", 2, 100, 1, 5, 0)
        del r["O"]
        self.assertIsNone(g.parse_sections([r])[0]["hgv"])


def shp_record(parts):
    pts = [p for part in parts for p in part]
    starts, n = [], 0
    for part in parts:
        starts.append(n)
        n += len(part)
    body = struct.pack("<i4d2i", 3, 0, 0, 0, 0, len(parts), len(pts)) + struct.pack(f"<{len(parts)}i", *starts)
    body += b"".join(struct.pack("<2d", *p) for p in pts)
    return struct.pack(">ii", 1, len(body) // 2) + body


class ShapeTest(unittest.TestCase):
    def test_polyline_parts_and_null_record(self):
        null = struct.pack(">ii", 2, 2) + struct.pack("<i", 0)
        data = b"\0" * 100 + shp_record([[(0, 0), (1, 1)], [(5, 5), (6, 6), (7, 7)]]) + null
        out = g.read_shp(data)
        self.assertEqual(out, [[[(0, 0), (1, 1)], [(5, 5), (6, 6), (7, 7)]], []])

    def test_dbf_reads_text_fields(self):
        head = bytearray(32)
        head[4:8] = struct.pack("<I", 1)
        hlen, rlen = 32 + 32 + 1, 1 + 8
        head[8:12] = struct.pack("<HH", hlen, rlen)
        fld = bytearray(32)
        fld[0:6] = b"NR2025"
        fld[11] = ord("C")
        fld[16] = 8
        data = bytes(head) + bytes(fld) + b"\r" + b" 70627   "
        self.assertEqual(g.read_dbf(data), [{"NR2025": "70627", "_deleted": False}])

    def test_thin_keeps_ends(self):
        pts = [(0, 0), (10, 0), (500, 0), (505, 0), (1000, 0)]
        self.assertEqual(g.thin(pts), [(0, 0), (500, 0), (1000, 0)])


@unittest.skipUnless((INTERIM / "gddkia_gpr.json").exists(), "run: pipeline fetch gddkia_gpr && process gddkia_gpr")
class DataTest(unittest.TestCase):
    def test_sections_join_to_lines(self):
        d = json.loads((INTERIM / "gddkia_gpr.json").read_text())["data"]
        self.assertGreater(len(d["sections"]), 2400)
        self.assertLessEqual(d["sections_without_line"], 5)
        self.assertTrue(all(s["lines"] and s["hgv"] is not None for s in d["sections"]))


if __name__ == "__main__":
    unittest.main()
