import re
import struct
import sys
import tempfile
import zlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
sys.path.insert(0, str(WEB / "dev" / "brand"))
import favicons


def decoded_png(data):
    pos, ihdr, idat = 8, None, b""
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            ihdr = body
        elif kind == b"IDAT":
            idat += body
        pos += 12 + n
    return ihdr, zlib.decompress(idat)


class BrandFaviconTests(unittest.TestCase):
    def test_committed_icons_match_generator(self):
        with tempfile.TemporaryDirectory() as tmp:
            favicons.main(tmp)
            for name in ("favicon.svg", "favicon-16.png", "favicon-32.png", "apple-touch-icon.png"):
                made, kept = (Path(tmp) / name).read_bytes(), (WEB / name).read_bytes()
                if name.endswith(".png"):
                    made, kept = decoded_png(made), decoded_png(kept)
                self.assertEqual(made, kept, name)

    def test_png_sizes(self):
        for name, size in (("favicon-16.png", 16), ("favicon-32.png", 32), ("apple-touch-icon.png", 180)):
            data = (WEB / name).read_bytes()
            self.assertEqual(struct.unpack(">II", data[16:24]), (size, size), name)

    def test_index_links_icons(self):
        html = (WEB / "index.html").read_text(encoding="utf8")
        for href in ("favicon.svg", "favicon-32.png", "favicon-16.png", "apple-touch-icon.png"):
            self.assertIn('href="%s"' % href, html)
            self.assertTrue((WEB / href).is_file(), href)
        self.assertIn('<meta name="author"', html)
        self.assertNotIn("data:image", html)

    def test_brand_variables_defined(self):
        css = (WEB / "css" / "style.css").read_text(encoding="utf8")
        html = (WEB / "index.html").read_text(encoding="utf8")
        root = re.search(r":root\s*{(.*?)\n}", css, re.S).group(1)
        defined = set(re.findall(r"(--brand-[\w-]+)\s*:", root))
        used = set(re.findall(r"var\((--brand-[\w-]+)", css + html))
        self.assertTrue(used)
        self.assertEqual(used - defined, set())


if __name__ == "__main__":
    unittest.main()
