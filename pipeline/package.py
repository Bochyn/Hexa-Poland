from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

from .core.paths import ROOT, WEB

DIST = ROOT / "dist"
PAGES_SCRIPT = "web/dev/cards/pages.mjs"
CARDS_SCRIPT = "web/dev/cards/build.mjs"
CARDS_PORT = "8773"

SKIP_NAMES = {"__pycache__", ".DS_Store"}
SKIP_SUFFIXES = {".pyc", ".part"}
SITE_SKIP_DIRS = {"dev"}
REQUIRED = ("index.html", "js/config.js", "data/cities.json")

MAX_FILE_BYTES = 25 * 1024 * 1024


def normalize_base_url(url: str) -> str:
    if not re.fullmatch(r"https?://[^/\s]+(/\S*)?", url or ""):
        raise SystemExit(f"--base-url must look like https://example.org/ (got {url!r})")
    return url if url.endswith("/") else url + "/"


def _replace_once(text: str, old: str, new: str, where: str) -> str:
    if old not in text:
        raise SystemExit(f"cannot set the base URL: {old!r} not found in {where}")
    return text.replace(old, new, 1)


def copy_site(web: Path, site: Path) -> int:
    n = 0
    for f in sorted(web.rglob("*")):
        rel = f.relative_to(web)
        if not f.is_file() or SKIP_NAMES & set(rel.parts) or f.suffix in SKIP_SUFFIXES or rel.parts[0] in SITE_SKIP_DIRS:
            continue
        dst = site / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)
        n += 1
    return n


def set_base_url(site: Path, base: str) -> None:
    cfg = site / "js" / "config.js"
    text = cfg.read_text()
    new, n = re.subn(r'^(export const SITE_URL = )"[^"]*";', lambda m: f'{m.group(1)}"{base}";', text, count=1, flags=re.M)
    if not n:
        raise SystemExit("cannot set the base URL: `export const SITE_URL = ...` not found in js/config.js")
    cfg.write_text(new)


CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'")

def headers_text() -> str:
    return f"""/*
  Content-Security-Policy: {CSP}
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=()
  Strict-Transport-Security: max-age=31536000

/
  Cache-Control: no-cache

/index.html
  Cache-Control: no-cache

/data/*
  Cache-Control: public, max-age=3600

/js/*
  Cache-Control: public, max-age=600

/css/*
  Cache-Control: public, max-age=600

/fonts/*
  Cache-Control: public, max-age=2592000

/site/*
  Cache-Control: public, max-age=600

/powiat/*/card.jpg
  Cache-Control: public, max-age=86400

/en/powiat/*/card.jpg
  Cache-Control: public, max-age=86400

/sitemap.xml
  Cache-Control: public, max-age=3600
"""


def check_limits(dist: Path, max_bytes: int = MAX_FILE_BYTES) -> tuple[int, int, Path | None, int, list[str]]:
    files = [f for f in dist.rglob("*") if f.is_file()]
    sizes = {f: f.stat().st_size for f in files}
    big = max(sizes, key=sizes.get) if sizes else None
    problems = [f"{f.relative_to(dist)} is {s / 1048576:.1f} MiB, the limit is {max_bytes / 1048576:.0f} MiB" for f, s in sizes.items() if s > max_bytes]
    return len(files), sum(sizes.values()), big, sizes[big] if big else 0, problems


def run_node(script: str, base: str | None, dist: Path, *extra: str) -> None:
    cmd = ["node", script, *(["--base", base] if base else []), "--out", str(dist), *extra]
    if subprocess.run(cmd, cwd=ROOT).returncode:
        raise SystemExit(f"{script} failed (see above)")


def cmd_package(base_url: str, cards: bool = True, web: Path = WEB, dist: Path = DIST, max_bytes: int = MAX_FILE_BYTES) -> None:
    base = normalize_base_url(base_url)
    missing = [p for p in REQUIRED if not (web / p).exists()]
    if missing:
        raise SystemExit(f"web/ is incomplete ({', '.join(missing)} missing): run `uv run --frozen python -m pipeline all` first")
    if dist.exists():
        shutil.rmtree(dist)
    dist.mkdir(parents=True)

    n_site = copy_site(web, dist)
    run_node(PAGES_SCRIPT, base, dist)
    if cards:
        run_node(CARDS_SCRIPT, None, dist, "--port", CARDS_PORT)
    set_base_url(dist, base)
    (dist / "data" / "site.json").write_text("{}\n")
    (dist / "_headers").write_text(headers_text())

    n, total, big, big_size, problems = check_limits(dist, max_bytes)
    print(f"dist/: {n} files ({n_site} from web/), {total / 1e6:.1f} MB, largest {big.relative_to(dist) if big else '-'} ({big_size / 1e6:.2f} MB)")
    if problems:
        print("files over the size limit:\n  " + "\n  ".join(problems), file=sys.stderr)
        raise SystemExit(1)
