import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "web/css/style.css").read_text(encoding="utf-8")
CITY_CSS = (ROOT / "web/css/cityview.css").read_text(encoding="utf-8")

LAND = (0xFA, 0xFA, 0xFA)
SEA = (0x20, 0x30, 0x3C)
GROUND = (0xED, 0xED, 0xED)
BACKGROUNDS = {"land": LAND, "sea": SEA}

COLOR = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\([^)]*\)")


def strip_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def root_vars(css):
    css = strip_comments(css)
    blocks = re.findall(r"^:root\s*\{(.*?)^\}", css, flags=re.S | re.M)
    assert blocks, "a top-level :root block exists"
    return {k: v.strip() for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", blocks[0])}


def parse_color(text):
    m = COLOR.search(text)
    if not m:
        raise ValueError(f"no colour in {text!r}")
    c = m.group(0)
    if c.startswith("#") and len(c) == 4:
        c = "#" + "".join(ch * 2 for ch in c[1:])
    if c.startswith("#"):
        return (int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16), 1.0)
    nums = [float(n) for n in re.findall(r"[\d.]+", c)]
    return (nums[0], nums[1], nums[2], nums[3] if len(nums) > 3 else 1.0)


def fill_colors(text):
    return [parse_color(m.group(0)) for m in COLOR.finditer(text)]


def thinnest(text):
    return min(fill_colors(text), key=lambda c: c[3])


def rule(css, selector):
    m = re.search(r"(?:^|[}\s])" + re.escape(selector) + r"\s*\{([^{}]*)\}", strip_comments(css))
    if not m:
        raise AssertionError(f"no rule {selector}")
    return m.group(1)


def mix(fg, pct, bg):
    return tuple(pct / 100 * a + (1 - pct / 100) * b for a, b in zip(fg[:3], bg[:3]))


def over(fg, bg):
    r, g, b, a = fg
    return tuple(a * f + (1 - a) * k for f, k in zip((r, g, b), bg[:3]))


def luminance(rgb):
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class GlassContrast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vars = root_vars(CSS)

    def test_helpers(self):
        self.assertAlmostEqual(contrast((255, 255, 255), (0, 0, 0)), 21, places=3)
        self.assertLess(contrast((120, 120, 120), (140, 140, 140)), 1.5)
        self.assertEqual(thinnest("linear-gradient(180deg, rgb(255 255 255 / .8), rgb(246 246 246 / .5))")[3], .5)

    def test_one_glass_only(self):
        for p in (ROOT / "web/css").glob("*.css"):
            self.assertNotIn("data-glass", p.read_text(encoding="utf-8"), p)
        self.assertEqual(len(re.findall(r"--glass-fill:", strip_comments(CSS))), 1)
        self.assertEqual(thinnest(self.vars["--glass-fill"])[3], .64)

    def test_text_on_glass(self):
        wanted = (("--text", 4.5), ("--text-muted", 4.5), ("--accent-strong", 4.5), ("--good", 4.5), ("--bad", 4.5),
                  ("--accent", 3.0), ("--danger", 3.0))
        fill = thinnest(self.vars["--glass-fill"])
        for bg_name, bg in BACKGROUNDS.items():
            glass = over(fill, bg)
            for name, need in wanted:
                with self.subTest(over=bg_name, color=name):
                    ratio = contrast(parse_color(self.vars[name]), glass)
                    self.assertGreaterEqual(ratio, need, f"{name} on the glass over {bg_name}: {ratio:.2f}")

    def test_text_on_solid_surfaces(self):
        d = self.vars
        lens = parse_color(d["--lens"])
        self.assertEqual(lens[3], 1.0, "--lens is opaque")
        self.assertGreaterEqual(contrast(parse_color(d["--lens-text"]), lens), 4.5, f"lens text")
        accent = parse_color(d["--accent"])
        self.assertGreaterEqual(contrast(parse_color(d["--on-accent"]), accent), 4.5, f"text on accent")
        for bg_name, bg in BACKGROUNDS.items():
            for name in ("--text", "--text-muted", "--accent-strong"):
                with self.subTest(over=bg_name, color=name, on="legal strip"):
                    legal = over(parse_color(d["--legal-fill"]), bg)
                    self.assertGreaterEqual(contrast(parse_color(d[name]), legal), 4.5)
                    strong = over(parse_color(d["--glass-fill-strong"]), bg)
                    self.assertGreaterEqual(contrast(parse_color(d[name]), strong), 4.5)

    def test_top_bar_chip_text(self):
        css = strip_comments(CSS)
        self.assertRegex(rule(css, ".yield"), r"color:\s*var\(--text\)")
        self.assertRegex(rule(css, ".yield::before"), r"background:\s*var\(--chip-hover\)")
        self.assertRegex(rule(css, ".yield:hover::before"), r"background:\s*var\(--lens\)")
        self.assertRegex(rule(css, ".yield:hover, .yield.open"), r"color:\s*var\(--lens-text\)")
        d = self.vars
        for bg_name, bg in BACKGROUNDS.items():
            glass = over(thinnest(d["--glass-fill"]), bg)
            resting = over(parse_color(d["--chip-hover"]), glass)
            for name in ("--text", "--text-muted", "--accent-strong"):
                with self.subTest(over=bg_name, color=name):
                    self.assertGreaterEqual(contrast(parse_color(d[name]), resting), 4.5, f"chip text {name}, over {bg_name}")
            with self.subTest(over=bg_name, color="hover"):
                self.assertGreaterEqual(contrast(parse_color(d["--lens-text"]), parse_color(d["--lens"])), 4.5)

    def test_yield_chips_are_neutral(self):
        js = (ROOT / "web/js/ui/topbar.js").read_text(encoding="utf-8")
        self.assertNotIn("--yc", js)
        self.assertNotRegex(js, r"style=\"color:")
        self.assertNotIn("--yc", rule(CSS, ".yield"))

    def test_text_on_chips_and_legend(self):
        css = strip_comments(CSS)
        self.assertRegex(rule(css, ".legend .desc"), r"color:\s*var\(--text-muted\)")
        d = self.vars
        for bg_name, bg in BACKGROUNDS.items():
            glass = over(thinnest(d["--glass-fill"]), bg)
            for chip in ("--chip", "--chip-hover"):
                filled = over(parse_color(d[chip]), glass)
                for name in ("--text", "--text-muted", "--accent-strong"):
                    with self.subTest(over=bg_name, chip=chip, color=name):
                        self.assertGreaterEqual(contrast(parse_color(d[name]), filled), 4.5, f"{name} on {chip}")

    def test_city_view_white_text(self):
        import json
        white = parse_color(self.vars["--white"])
        navy = parse_color(self.vars["--navy"])
        districts = json.loads((ROOT / "web/data/districts.json").read_text(encoding="utf-8"))

        def colours(o):
            if isinstance(o, dict):
                for k, val in o.items():
                    if k == "color":
                        yield parse_color(val)
                    else:
                        yield from colours(val)
            elif isinstance(o, list):
                for val in o:
                    yield from colours(val)

        types = list(colours(districts)) + [parse_color(self.vars["--slate"])]
        for sel, var, colors, need in ((".cv-type", "--tc", types, 4.5), (".cv-dc-hex", "--dc", types, 3.0)):
            bg_decl = re.search(r"background:\s*color-mix\(in srgb,\s*var\(" + var + r"\)\s*([\d.]+)%,\s*var\(--navy\)\)", rule(CITY_CSS, sel))
            self.assertIsNotNone(bg_decl, f"{sel} background is a mix of {var} and navy")
            pct = float(bg_decl.group(1))
            for c in colors:
                with self.subTest(selector=sel, colour=c):
                    self.assertGreaterEqual(contrast(white, mix(c, pct, navy)), need, f"{sel}: white on {pct}% {c}")
        self.assertRegex(rule(CITY_CSS, ".cv-type"), r"color:\s*var\(--white\)")
        self.assertRegex(rule(CITY_CSS, ".cv-dc-hex"), r"color:\s*var\(--on-accent\)")
        self.assertNotRegex(strip_comments(CITY_CSS), r"color:\s*#fff\b")

    def test_footer_text_over_the_map(self):
        css = strip_comments(CSS)
        phone = re.search(r"@media \(max-width: 700px\) \{ \.legal \{([^}]*)\}", css).group(1)
        self.assertNotRegex(phone, r"background")
        base = rule(css, ".legal")
        self.assertRegex(base, r"background:\s*var\(--legal-fill\)")
        self.assertRegex(base, r"color:\s*var\(--text\)")
        self.assertRegex(rule(css, ".legal a"), r"color:\s*var\(--accent-strong\)")
        d = self.vars
        for bg_name, bg in {**BACKGROUNDS, "ground": GROUND}.items():
            legal = over(parse_color(d["--legal-fill"]), bg)
            for name in ("--text", "--accent-strong"):
                with self.subTest(over=bg_name, color=name):
                    self.assertGreaterEqual(contrast(parse_color(d[name]), legal), 4.5)

    def test_footer_is_readable(self):
        css = strip_comments(CSS)
        rule = re.search(r"^\.legal\s*\{([^}]*)\}", css, flags=re.M).group(1)
        size = float(re.search(r"font:\s*(?:\w+\s+)?([\d.]+)px", rule).group(1))
        self.assertGreaterEqual(size, 11)
        phone = re.search(r"@media \(max-width: 700px\) \{ \.legal \{([^}]*)\}", css).group(1)
        self.assertGreaterEqual(float(re.search(r"font-size:\s*([\d.]+)px", phone).group(1)), 11)

    def test_reduced_transparency_has_no_blur(self):
        css = strip_comments(CSS)
        m = re.search(r"@media \(prefers-reduced-transparency: reduce\)\s*\{(.*?)\n\}", css, flags=re.S)
        self.assertIsNotNone(m, "a prefers-reduced-transparency block exists")
        body = m.group(1)
        self.assertIn("var(--glass-fill-strong)", body)
        self.assertRegex(body, r"(?<!-webkit-)backdrop-filter:\s*none")
        self.assertRegex(body, r"-webkit-backdrop-filter:\s*none")
        self.assertIn(".panel", body.split("{")[0])
        self.assertIn("#topbar", body.split("{")[0])

    def test_no_switcher_and_no_old_look(self):
        for p in (ROOT / "web/js").rglob("*.js"):
            self.assertNotIn("dataset.glass", p.read_text(encoding="utf-8"), p)
        self.assertNotRegex(CSS, r"--(gold|brass|navy-top|navy-bot|ink)\b")
        self.assertNotRegex(CSS, r"(?i)#(efe4c6|c9a45c|ecd08e)")


if __name__ == "__main__":
    unittest.main()
