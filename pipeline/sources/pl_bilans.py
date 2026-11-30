from __future__ import annotations

import hashlib
import re

from ..core import fetch
from ..core.pdf_text import extract
from ..core.source import Source, SourceInfo

URL = "https://www.pgi.gov.pl/surowce/publikacje/bilans-2025/file.html"
FILE = "bilans_2025.pdf"
YEAR = 2025
TOLERANCE = 0.005

TABLES = {
    "coal": ("9.5", 8, "thousand t", 1000.0, "t"),
    "lignite": ("8.3", 8, "thousand t", 1000.0, "t"),
    "copper": ("11.2", 8, "thousand t of ore", 1000.0, "t"),
    "salt": ("22.2", 8, "thousand t", 1000.0, "t"),
    "oil": ("7.3", 5, "thousand t", 1000.0, "t"),
    "gas": ("4.3", 5, "million m3", 1000.0, "thousand m3"),
}

_NUM = re.compile(r"-|\d+(?:\.\d+)?")
_FLAG_LINE = re.compile(r"^[\s,]*[PpGRK](?:[\s,]+[GRK])*[\s,]*$")
_LP = re.compile(r"^\s*(\d(?: ?\d){0,2})\s*(?:\s{2,}(.*))?$")


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _num(tok: str):
    t = tok.replace(" ", "")
    return t if _NUM.fullmatch(t) else None


def _row(lp: int, text: str, n: int) -> dict | None:
    toks = [t.strip() for t in re.split(r"\s{2,}", text) if t.strip()]
    for i, t in enumerate(toks):
        if re.fullmatch(r"[A-Z]", t) and i > 0:
            run = []
            for u in toks[i + 1:]:
                v = _num(u)
                if v is None:
                    break
                run.append(v)
            if n <= len(run) <= n + 3:
                last = run[-1]
                return {"lp": lp, "name": " ".join(toks[:i]), "status": t,
                        "output": None if last == "-" else float(last)}
    return None


def parse_rows(lines: list[str], n: int) -> list[dict]:
    records: list[tuple[int, list[str]]] = []
    prev = 0
    for line in lines:
        m = _LP.match(line)
        if m and (int(m.group(1).replace(" ", "")) in (prev + 1, 1)) and (m.group(2) is None or re.search(r"[A-Za-z]", m.group(2))):
            prev = int(m.group(1).replace(" ", ""))
            records.append((prev, [m.group(2) or ""]))
        elif records and not _FLAG_LINE.match(line):
            records[-1][1].append(line)
    rows = []
    for lp, parts in records:
        r = _row(lp, "  ".join(parts), n)
        if r:
            rows.append(r)
    return rows


def match_key(index: dict[str, float | None], key: str):
    if key in index:
        return True, index[key]
    pre = [k for k in index if len(k) >= 5 and key.startswith(k)]
    return (True, index[pre[0]]) if len(pre) == 1 else (False, None)


class PlBilans(Source):
    info = SourceInfo(
        id="pl_bilans",
        title="Bilans zasobów złóż kopalin w Polsce 2025 (mineral deposit balance)",
        publisher="PIG-PIB (Państwowy Instytut Geologiczny)",
        homepage="https://www.pgi.gov.pl/surowce/bilans-zasobow-zloz-kopalin.html",
        license="CC BY 4.0",
        description="Annual balance of mineral deposits in Poland as of 31.12.2025; production (wydobycie) in 2025 per deposit "
        "for hard coal, lignite, copper ore, rock salt, crude oil and natural gas, read from the PDF text layer. "
        "The dane.gov.pl listing only links to the publisher's page, so the PDF is downloaded by hand from that page.",
        used_for=["Output of deposits on the resources layer"],
    )

    def fetch(self, force: bool = False) -> None:
        path = self.raw_dir / FILE
        if not path.exists():
            print(f"    ! {FILE} is not in {self.raw_dir}: download it by hand from {URL} and save it under that name")
            return
        want = fetch.read_manifest(self.id).get(FILE, {}).get("sha256")
        have = hashlib.sha256(path.read_bytes()).hexdigest()
        if want and want != have:
            raise RuntimeError(f"{path} does not match the checksum in the manifest ({have} vs {want})")

    def process(self) -> dict:
        if not (self.raw_dir / FILE).exists():
            return {"vintage": "PIG-PIB Bilans zasobów złóż kopalin, file not downloaded", "available": False,
                    "minerals": {}, "rules": [f"{FILE} was not downloaded, so no deposit output is read."], "_files": []}
        pages = extract(self.raw_dir / FILE)
        out, notes = {}, []
        for mineral, (table, n, unit, factor, unit_out) in TABLES.items():
            out[mineral] = _mineral(pages, mineral, table, n, unit, factor, unit_out)
            if out[mineral].get("skipped"):
                notes.append(f"{mineral}: {out[mineral]['skipped']}")
        return {
            "vintage": "PIG-PIB Bilans zasobów złóż kopalin, stan na 31.12.2025",
            "available": True,
            "minerals": out,
            "rules": [f"Output (wydobycie) {YEAR} per deposit from the Bilans deposit lists (tables "
                      + ", ".join(f"{t[0]} {m}" for m, t in TABLES.items())
                      + f"). Accepted only when the parsed deposits add up to the national total printed in the Bilans "
                      f"(within {TOLERANCE:.1%}); a mineral that fails is skipped.", *notes],
            "_files": [FILE],
        }


def _table_lines(pages: list[str], table: str) -> list[str]:
    a, b = table.split(".")
    title = re.compile(r"Tabela\s*" + a + r"\s*\.\s*" + b + r"\b")
    first = next(i for i, t in enumerate(pages) if title.search(t))
    lines: list[str] = []
    for i in range(first, len(pages)):
        ls = pages[i].split("\n")
        if i == first:
            ls = ls[next(k for k, l in enumerate(ls) if title.search(l)) + 1:]
        elif re.search(r"Tabela\s*\d+\s*\.\s*\d+", pages[i]):
            break
        head = [k for k, l in enumerate(ls[:30]) if l.strip() == "D"]
        lines += ls[head[0] + 1:] if head else ls
    return lines


def _published_total(pages: list[str], mineral: str, lines: list[str]):
    if mineral in ("gas", "oil"):
        pat = (r"Wydobycie ropy naftowej i kondensatu \(w tys\. t\).*?OGÓŁEM\s+(\d[\d ]*\.\d+)" if mineral == "oil"
               else r"Wydobycie gazu ziemnego.*?OGÓŁEM\s+(\d[\d ]*\.\d+)")
        m = re.search(pat, "\n".join(pages), re.S)
        return float(m.group(1).replace(" ", "")) if m else None
    head = r"ZO\s*Ż\s*A\s+" if mineral == "copper" else r"OG\S*EM\s+"
    m = re.search(head + r"((?:(?:\d[\d ]*|-)\s{2,}){7})(\d[\d ]*)", "\n".join(lines))
    return float(m.group(2).replace(" ", "")) if m else None


def _mineral(pages, mineral, table, n, unit, factor, unit_out) -> dict:
    lines = _table_lines(pages, table)
    rows = parse_rows(lines, n)
    published = _published_total(pages, mineral, lines)
    parsed = sum(r["output"] or 0.0 for r in rows)
    res = {"table": table, "year": YEAR, "unit_published": unit, "unit": unit_out, "rows": len(rows),
           "published_total": None if published is None else round(published * factor, 3),
           "parsed_total": round(parsed * factor, 3)}
    if published is None or abs(parsed - published) > published * TOLERANCE:
        return {**res, "skipped": f"parsed deposits add up to {parsed:g} {unit}, the printed national total is "
                                  f"{published if published is not None else 'not found'}: the rows are not read reliably"}
    seen: dict[str, int] = {}
    for r in rows:
        seen[norm(r["name"])] = seen.get(norm(r["name"]), 0) + 1
    res["deposits"] = [{"name": r["name"], "output": None if r["output"] is None else round(r["output"] * factor, 3)}
                       for r in rows if seen[norm(r["name"])] == 1]
    res["ambiguous_names"] = sorted(k for k, c in seen.items() if c > 1)
    return res
