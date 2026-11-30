import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATH = re.compile(r"^[A-Za-z_$][\w$]*(?:\??\.[A-Za-z_$][\w$]*|\[\d+\])*$")
FIELDS = {"year", "gdp_year", "rank"}
ALLOWED: dict[str, str] = {
    "web/js/ui/yieldReport.js:r.rank": "rank is the loop index + 1, a number made in the same file",
    "web/js/ext/cityView/charts.js:p.year": "year of a series built from numeric data; file belongs to another wave, escape it when next touched",
}


def risky(expr):
    return bool(PATH.match(expr)) and re.split(r"[.\]]", expr)[-1] in FIELDS


def scan(src):
    def skip_string(i, q):
        i += 1
        while i < len(src) and src[i] != q:
            i += 2 if src[i] == "\\" else 1
        return i + 1

    def skip_comment(i):
        if src.startswith("//", i):
            j = src.find("\n", i)
            return len(src) if j < 0 else j
        return src.find("*/", i) + 2

    def template(i):
        lits, items = [], []
        i += 1
        while i < len(src) and src[i] != "`":
            if src[i] == "\\":
                lits.append(src[i:i + 2]); i += 2
            elif src.startswith("${", i):
                end, inner = code(i + 2)
                expr = src[i + 2:end].strip()
                if risky(expr):
                    items.append((src.count("\n", 0, i) + 1, expr, False))
                items.extend(inner)
                i = end + 1
            else:
                lits.append(src[i]); i += 1
        html = "<" in "".join(lits)
        return i + 1, [(ln, e, h or html) for ln, e, h in items]

    def code(i):
        depth, items = 0, []
        while i < len(src):
            c = src[i]
            if c in "'\"":
                i = skip_string(i, c)
            elif c == "`":
                i, sub = template(i); items.extend(sub)
            elif src.startswith("//", i) or src.startswith("/*", i):
                i = skip_comment(i)
            elif c == "{":
                depth += 1; i += 1
            elif c == "}":
                if depth == 0:
                    return i, items
                depth -= 1; i += 1
            else:
                i += 1
        return i, items

    out, pos = [], 0
    while pos < len(src):
        c = src[pos]
        if c == "`":
            pos, items = template(pos)
            out.extend((ln, e) for ln, e, h in items if h)
        elif c in "'\"":
            pos = skip_string(pos, c)
        elif src.startswith("//", pos) or src.startswith("/*", pos):
            pos = skip_comment(pos)
        else:
            pos += 1
    return out


class WebEscapeTests(unittest.TestCase):
    def test_scanner_finds_the_known_bad_shapes(self):
        bad = 'x = `<span>${o.gdp_year ? ` (${o.gdp_year})` : ""}</span> <b>${year}</b> #${b.it.rank} ${esc(a)} ${int(n)} ${c.id}`;'
        self.assertEqual([e for _, e in scan(bad)], ["o.gdp_year", "year", "b.it.rank"])

    def test_no_raw_data_fields_in_html_templates(self):
        found = []
        for f in sorted((ROOT / "web" / "js").rglob("*.js")):
            rel = f.relative_to(ROOT).as_posix()
            for ln, expr in scan(f.read_text(encoding="utf-8")):
                if f"{rel}:{expr}" not in ALLOWED:
                    found.append(f"{rel}:{ln}  ${{{expr}}}")
        self.assertEqual(found, [], "wrap in esc() (or a number format) or add to ALLOWED with a reason:\n" + "\n".join(found))


if __name__ == "__main__":
    unittest.main()
