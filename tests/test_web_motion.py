import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS_FILES = sorted((ROOT / "web/css").glob("*.css"))
RAW_TIME = re.compile(r"(?<![\w.-])\d*\.?\d+m?s\b")
LAYOUT = {"width", "height", "top", "left", "right", "bottom", "inset", "margin", "padding", "max-width", "max-height",
          "min-width", "min-height", "gap", "flex-basis", "font-size", "all"}
ANIM_DECL = re.compile(r"(?<![\w-])((?:transition|animation)(?:-[\w-]+)?)\s*:\s*([^;{}]+)")
TOKEN_DECL = re.compile(r"(?<![\w-])(--[\w-]+)\s*:\s*([^;{}]+)")


def strip_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def all_css():
    return {p.name: strip_comments(p.read_text(encoding="utf-8")) for p in CSS_FILES}


def block(css, header):
    i = css.index(header)
    j = css.index("{", i)
    depth, k = 0, j
    while True:
        depth += css[k] == "{"
        depth -= css[k] == "}"
        if depth == 0:
            return css[j + 1:k]
        k += 1


def root_tokens(css):
    return {k: v.strip() for k, v in TOKEN_DECL.findall(block(css, ":root"))}


def declarations(files):
    for name, css in files.items():
        css = re.sub(r"@keyframes\s+[\w-]+\s*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css)
        for prop, val in ANIM_DECL.findall(css):
            yield name, prop, re.sub(r"\s*!important$", "", val.strip())


def transition_properties(value, tokens):
    value = re.sub(r"var\((--tr-[\w-]+)\)", lambda m: tokens[m.group(1)], value)
    names = []
    for part in re.split(r",(?![^(]*\))", value):
        word = part.strip().split()[0] if part.strip() else ""
        if word and word not in {"none"}:
            names.append(word)
    return names


class MotionTokens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = all_css()
        cls.tokens = root_tokens(cls.files["style.css"])

    def test_tokens_exist(self):
        t = self.tokens
        ms = {k: float(re.fullmatch(r"([\d.]+)ms", t[k]).group(1)) for k in ("--dur-fast", "--dur-mid", "--dur-slow")}
        self.assertTrue(100 <= ms["--dur-fast"] <= 160, ms)
        self.assertTrue(200 <= ms["--dur-mid"] <= 280, ms)
        self.assertTrue(400 <= ms["--dur-slow"] <= 600, ms)
        self.assertLess(ms["--dur-fast"], ms["--dur-mid"])
        self.assertLess(ms["--dur-mid"], ms["--dur-slow"])
        for k in ("--ease-out", "--ease-in-out", "--ease-spring"):
            self.assertRegex(t[k], r"^cubic-bezier\(([-\d.]+,\s*){3}[-\d.]+\)$", k)

    def test_everything_uses_the_tokens(self):
        seen = 0
        for name, prop, val in declarations(self.files):
            seen += 1
            self.assertIsNone(RAW_TIME.search(val), f"{name}: {prop}: {val}")
            if prop in ("transition", "animation") and val not in ("none", "inherit", "initial"):
                self.assertTrue("var(--dur-" in val or val.startswith("var(--tr-"), f"{name}: {prop}: {val}")
        self.assertGreater(seen, 20)
        for k, v in self.tokens.items():
            if k.startswith("--tr-"):
                self.assertIsNone(RAW_TIME.search(v), k)
        for name, css in self.files.items():
            body = css.replace(block(css, ":root"), "") if ":root" in css and name == "style.css" else css
            reduced = block(body, "@media (prefers-reduced-motion: reduce)") if "prefers-reduced-motion" in body else ""
            for m in re.finditer(r"--dur-\w+\s*:\s*([^;]+);", body.replace(reduced, "")):
                self.fail(f"{name}: duration token set outside :root and the reduced-motion block: {m.group(0)}")

    def test_keyframes_exist(self):
        css = "\n".join(self.files.values())
        defined = set(re.findall(r"@keyframes\s+([\w-]+)", css))
        for name, prop, val in declarations(self.files):
            if prop in ("animation", "animation-name") and val != "none":
                first = re.sub(r"var\([^)]*\)", "", val).split()[0]
                self.assertIn(first, defined, f"{name}: {val}")

    def test_no_layout_properties_are_animated(self):
        for name, prop, val in declarations(self.files):
            if prop == "transition":
                names = transition_properties(val, self.tokens)
            elif prop == "transition-property":
                names = [n.strip() for n in val.split(",")]
            else:
                continue
            for n in names:
                self.assertNotIn(n, LAYOUT, f"{name}: {prop}: {val}")
        for name, css in self.files.items():
            for body in re.findall(r"@keyframes\s+[\w-]+\s*\{((?:[^{}]*\{[^{}]*\})*)\}", css):
                for prop in re.findall(r"([\w-]+)\s*:", body):
                    self.assertNotIn(prop, LAYOUT, f"{name}: keyframes animate {prop}")

    def test_reduced_motion_is_instant(self):
        css = self.files["motion.css"]
        body = block(css, "@media (prefers-reduced-motion: reduce)")
        for k in ("--dur-fast", "--dur-mid", "--dur-slow"):
            self.assertRegex(body, rf"{k}:\s*0ms")
        self.assertRegex(body, r"animation:\s*none\s*!important")
        self.assertRegex(body, r"transition:\s*none\s*!important")

    def test_a_hidden_panel_is_invisible_and_unclickable(self):
        css = self.files["motion.css"]
        self.assertIn("allow-discrete", css)
        self.assertIn("@starting-style", css)
        hidden = re.search(r"\)\[hidden\]\s*\{([^}]*)\}", css)
        self.assertIsNotNone(hidden)
        self.assertRegex(hidden.group(1), r"opacity:\s*0")
        self.assertRegex(hidden.group(1), r"pointer-events:\s*none")
        self.assertRegex(hidden.group(1), r"display:\s*none(?!\s*!important)")
        generic = re.search(r"\[hidden\]:not\(:is\(([^)]*)\)\)\s*\{\s*display:\s*none\s*!important", self.files["style.css"])
        self.assertIsNotNone(generic)
        for sel in ("#city-panel", "#lens-picker", "#legend", "#search-results", "#share-pop", "#yield-report", "#toast",
                    ".map-layers-pop", ".app-dock", ".modal", ".cv-maplegend"):
            self.assertIn(sel, generic.group(1))

    def test_press_is_a_small_scale(self):
        css = self.files["motion.css"]
        self.assertRegex(css, r"--press:\s*\.9[6-9]\d*")
        self.assertRegex(css, r":active:not\(:disabled\)\s*\{\s*scale:\s*var\(--press")


if __name__ == "__main__":
    unittest.main()
