import tempfile
import unittest
from pathlib import Path

from pipeline.core import png


class PngTest(unittest.TestCase):
    def roundtrip(self, mode, rows, w, h):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.png"
            png.write_png(p, w, h, rows, mode)
            self.assertEqual(p.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            return png.read_png(p)

    def test_grey(self):
        rows = [bytes([0, 128, 255]), bytes([1, 2, 3])]
        self.assertEqual(self.roundtrip("L", rows, 3, 2), (3, 2, "L", rows))

    def test_grey_alpha(self):
        rows = [bytes([10, 255, 20, 0])]
        self.assertEqual(self.roundtrip("LA", rows, 2, 1), (2, 1, "LA", rows))

    def test_bad_row_length(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(ValueError):
            png.write_png(Path(d) / "t.png", 3, 1, [bytes([1, 2])], "L")


if __name__ == "__main__":
    unittest.main()
