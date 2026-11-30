import io
import unittest
import zipfile

import struct

from pipeline.core.xlsx import Book, _col_letters, _rk, _sst, num

WB = (
    '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
    '<sheets><sheet name="Tabl. 1" sheetId="1" r:id="rId1"/></sheets></workbook>'
)
RELS = (
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Target="/xl/worksheets/sheet1.xml"/></Relationships>'
)
SST = (
    '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    "<si><t>0201011</t></si><si><t>Bolesławiec</t></si></sst>"
)
SHEET = (
    '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
    '<row r="3"><c r="A3" t="s"><v>0</v></c><c r="B3" t="s"><v>1</v></c><c r="C3"><v>12</v></c>'
    '<c r="D3" t="inlineStr"><is><t> x </t></is></c><c r="E3"/></row>'
    '<row r="4"><c r="AA4"><v>5</v></c></row></sheetData></worksheet>'
)


def make_book() -> io.BytesIO:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", WB)
        z.writestr("xl/_rels/workbook.xml.rels", RELS)
        z.writestr("xl/sharedStrings.xml", SST)
        z.writestr("xl/worksheets/sheet1.xml", SHEET)
    buf.seek(0)
    return buf


class BookTest(unittest.TestCase):
    def test_rows_keep_text_codes_and_skip_empty_cells(self):
        book = Book(make_book())
        self.assertEqual(book.sheet_names(), ["Tabl. 1"])
        rows = book.rows("Tabl. 1")
        self.assertEqual(rows[0], {"_r": 3, "A": "0201011", "B": "Bolesławiec", "C": "12", "D": "x"})
        self.assertEqual(rows[1], {"_r": 4, "AA": "5"})

    def test_unknown_sheet_names_the_available_ones(self):
        with self.assertRaisesRegex(KeyError, "Tabl. 1"):
            Book(make_book()).rows("nope")


class NumTest(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(num("12"), 12)
        self.assertEqual(num("1 234,5"), 1234.5)
        self.assertEqual(num("3.0"), 3.0)

    def test_suppressed_and_missing_are_none_not_zero(self):
        for v in (None, "", "x", "-", "…", "abc"):
            self.assertIsNone(num(v))
        self.assertEqual(num("0"), 0)


class BiffTest(unittest.TestCase):
    def test_rk_integer_and_hundredths(self):
        self.assertEqual(_rk((100 << 2) | 2), 100.0)
        self.assertAlmostEqual(_rk((12345 << 2) | 3), 123.45)

    def test_column_letters(self):
        self.assertEqual([_col_letters(i) for i in (0, 25, 26, 27, 701)], ["A", "Z", "AA", "AB", "ZZ"])

    def test_shared_string_split_over_a_continue_record(self):
        first = struct.pack("<II", 1, 1) + struct.pack("<HB", 6, 0) + b"abc"
        second = b"\x00" + b"def"
        self.assertEqual(_sst([first, second]), ["abcdef"])


if __name__ == "__main__":
    unittest.main()
