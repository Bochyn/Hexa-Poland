import io
import struct
import unittest
import zipfile

from pipeline.core import dbf


def make_dbf(cols, rows, deleted=()):
    rec_len = 1 + sum(c[2] for c in cols)
    header_len = 32 + 32 * len(cols) + 1
    out = bytearray(struct.pack("<BBBBIHH20x", 3, 26, 3, 18, len(rows), header_len, rec_len))
    for name, typ, length, dec in cols:
        out += name.encode().ljust(11, b"\0") + typ.encode() + b"\0" * 4 + bytes([length, dec]) + b"\0" * 14
    out += b"\r"
    for i, row in enumerate(rows):
        out += b"*" if i in deleted else b" "
        for (name, typ, length, dec), v in zip(cols, row):
            if typ == "N":
                s = b"" if v is None else f"{v:.{dec}f}".encode()
                out += s.rjust(length)
            else:
                out += ("" if v is None else v).encode("cp1250").ljust(length)
    return bytes(out) + b"\x1a"


COLS = [("NAME", "C", 10, 0), ("AMT", "N", 12, 2), ("DAY", "D", 8, 0)]
ROWS = [["Łódź", 1234.5, "20260131"], ["Kraków", -7.25, "20251231"], ["gone", 1.0, "20250101"], ["blank", None, None]]


class ReadTest(unittest.TestCase):
    def test_header(self):
        count, rec_len, cols = dbf.read_header(io.BytesIO(make_dbf(COLS, ROWS)))
        self.assertEqual((count, rec_len), (4, 31))
        self.assertEqual(cols, [("NAME", "C", 10, 0), ("AMT", "N", 12, 2), ("DAY", "D", 8, 0)])

    def test_values_decoded_and_deleted_rows_skipped(self):
        got = list(dbf.records(io.BytesIO(make_dbf(COLS, ROWS, deleted={2}))))
        self.assertEqual([r["NAME"] for r in got], ["Łódź", "Kraków", "blank"])
        self.assertEqual(got[0], {"NAME": "Łódź", "AMT": 1234.5, "DAY": "20260131"})
        self.assertEqual(got[1]["AMT"], -7.25)
        self.assertEqual(got[2], {"NAME": "blank", "AMT": None, "DAY": None})

    def test_want_limits_columns_and_unknown_column_raises(self):
        data = make_dbf(COLS, ROWS)
        self.assertEqual(list(dbf.records(io.BytesIO(data), ["AMT"]))[0], {"AMT": 1234.5})
        with self.assertRaises(KeyError):
            list(dbf.records(io.BytesIO(data), ["NOPE"]))

    def test_streams_from_a_zip_member_across_chunks(self):
        rows = [[f"r{i}", float(i), "20260101"] for i in range(dbf.CHUNK_RECORDS * 2 + 5)]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("T.dbf", make_dbf(COLS, rows))
        with zipfile.ZipFile(buf) as z, z.open("T.dbf") as f:
            got = list(dbf.records(f, ["AMT"]))
        self.assertEqual(len(got), len(rows))
        self.assertEqual(got[-1]["AMT"], float(len(rows) - 1))

    def test_truncated_file_raises(self):
        data = make_dbf(COLS, ROWS)[:-40]
        with self.assertRaises(ValueError):
            list(dbf.records(io.BytesIO(data)))


if __name__ == "__main__":
    unittest.main()
