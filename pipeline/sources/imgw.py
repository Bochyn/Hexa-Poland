from __future__ import annotations

import re
import zipfile
from collections.abc import Iterable

from ..core.store import load_interim
from ..core.source import Source, SourceInfo

URL = "https://danepubliczne.imgw.pl/data/arch/ost_hydro/{year}/{month:02d}.zip"
YEARS = (2024, 2025)
PHENOMENA = {"wezbranie z przekroczeniem stanów alarmowych": "alarm_rise"}
KINDS = {"Ostrzeżenie hydrologiczne Nr": "new", "Zmiana ostrzeżenia Nr": "change", "Odwołanie ostrzeżenia Nr": "cancel"}
LABEL = re.compile(r"^\S[^:]{0,60}:")


def _field(lines: list[str], label: str) -> str | None:
    return next((line.split(":", 1)[1].strip() for line in lines if line.startswith(label + ":")), None)


def parse_bulletin(text: str) -> dict | None:
    if text.startswith("<?xml"):
        m = re.search(r'degree="(-?\d+)"', text)
        if m is None or m.group(1) != "3":
            return None
        raise ValueError("XML bulletin of degree 3: its format is not handled yet")
    lines = [line.rstrip() for line in text.splitlines()]
    issued = _field(lines, "Data i godzina wydania")
    date = re.match(r"\d{2}\.\d{2}\.(\d{4})", issued or "")
    if date is None:
        raise ValueError(f"bulletin without an issue date: {lines[:3]}")
    title = next((line for line in lines if any(line.startswith(t) for t in KINDS)), None)
    if title is None:
        raise ValueError(f"bulletin with an unknown title: {lines[:6]}")
    kind = next(v for k, v in KINDS.items() if title.startswith(k))
    start = next(i for i, line in enumerate(lines) if line.startswith("Obszar:"))
    block = [lines[start][len("Obszar:"):]]
    for line in lines[start + 1:]:
        if LABEL.match(line):
            break
        block.append(line)
    m = re.search(r"\(([^()]*)\)\s*$", " ".join(s.strip() for s in block))
    if m is None:
        raise ValueError(f"area without a voivodeship list: {title}")
    degree = _field(lines, "Stopień")
    return {
        "year": int(date.group(1)),
        "kind": kind,
        "degree": int(degree) if degree is not None and degree.isdigit() else None,
        "phenomenon": _field(lines, "Zjawisko"),
        "states": [s.strip().lower() for s in m.group(1).split(",")],
    }


def tally(bulletins: Iterable[str], fips_by_name: dict[str, str]) -> dict[int, dict[str, dict[str, int]]]:
    out = {y: {f: {pid: 0 for pid in PHENOMENA.values()} for f in fips_by_name.values()} for y in YEARS}
    for text in bulletins:
        b = parse_bulletin(text)
        if b is None or b["kind"] != "new" or b["degree"] != 3 or b["year"] not in YEARS:
            continue
        pid = PHENOMENA.get(b["phenomenon"])
        if pid is None:
            raise ValueError(f"degree-3 phenomenon not in PHENOMENA: {b['phenomenon']!r}")
        for name in b["states"]:
            if name not in fips_by_name:
                raise ValueError(f"unknown voivodeship {name!r} in a degree-3 bulletin")
            out[b["year"]][fips_by_name[name]][pid] += 1
    return out


class ImgwWarnings(Source):
    info = SourceInfo(
        id="imgw_warnings",
        title="IMGW hydrological warnings archive",
        publisher="Instytut Meteorologii i Gospodarki Wodnej (danepubliczne.imgw.pl)",
        homepage="https://danepubliczne.imgw.pl",
        license="CC BY 4.0",
        description="Monthly archive of hydrological warnings issued by IMGW, one ZIP of UTF-8 TXT per month.",
        used_for=["Disasters (degree-3 warnings per voivodeship)"],
    )

    def fetch(self, force: bool = False) -> None:
        for year in YEARS:
            for month in range(1, 13):
                self.download(URL.format(year=year, month=month), f"{year}/{month:02d}.zip", force=force, expect_binary=True)

    def _bulletins(self) -> Iterable[str]:
        for year in YEARS:
            for month in range(1, 13):
                with zipfile.ZipFile(self.raw_dir / f"{year}/{month:02d}.zip") as z:
                    for name in z.namelist():
                        yield z.read(name).decode("utf-8")

    def process(self) -> dict:
        voivodeships = load_interim("pl_prg")["states"]
        fips_by_name = {s["name"].lower(): s["fips"] for s in voivodeships}
        counts = tally(self._bulletins(), fips_by_name)
        return {
            "vintage": f"IMGW hydrological warnings archive, {YEARS[0]} and {YEARS[-1]}, monthly ZIP files",
            "years": list(YEARS),
            "counts": {str(y): counts[y] for y in YEARS},
            "rules": [
                "Counted: bulletins titled 'Ostrzeżenie hydrologiczne Nr' (new warnings) with Stopień 3, by the year of the issue date.",
                "Not counted: 'Zmiana ostrzeżenia' (changes) and 'Odwołanie ostrzeżenia' (cancellations). A warning first issued at "
                "degree 2 and raised to 3 by a change is therefore not counted.",
                "A warning counts once for each voivodeship named in the parentheses at the end of its 'Obszar' list.",
                "XML bulletins (July 2024 only, degree 1 or -1) are not degree 3 and are skipped.",
            ],
            "_files": [f"{y}/{m:02d}.zip" for y in YEARS for m in range(1, 13)],
        }
