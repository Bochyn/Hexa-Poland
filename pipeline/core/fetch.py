from __future__ import annotations

import hashlib
import http.client
import fcntl
import itertools
import json
import os
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .paths import RAW
from .store import atomic_write_text

USER_AGENT = "hexa-poland/0.1 (open data pipeline)"
OFFLINE = False
RETRIES = 3
BACKOFF = 2.0
HOST_GAP = 0.3


class OfflineError(RuntimeError):
    pass


class UnexpectedContentError(RuntimeError):
    pass


_SSL_CONTEXT: ssl.SSLContext | None = None

_MAC_KEYCHAINS = ("/System/Library/Keychains/SystemRootCertificates.keychain", "/Library/Keychains/System.keychain")


def ssl_context() -> ssl.SSLContext:
    global _SSL_CONTEXT
    if _SSL_CONTEXT is None:
        cafile = os.environ.get("SSL_CERT_FILE")
        ctx = ssl.create_default_context(cafile=cafile if cafile and os.path.exists(cafile) else None)
        if not cafile and sys.platform == "darwin":
            for keychain in _MAC_KEYCHAINS:
                try:
                    pem = subprocess.run(
                        ["security", "find-certificate", "-a", "-p", keychain], capture_output=True, text=True, timeout=60
                    ).stdout
                    if pem.strip():
                        ctx.load_verify_locations(cadata=pem)
                except (OSError, subprocess.SubprocessError, ssl.SSLError):
                    pass
        _SSL_CONTEXT = ctx
    return _SSL_CONTEXT


@contextmanager
def host_slot(url: str):
    host = urllib.parse.urlsplit(url).netloc.replace(":", "_").replace("/", "_") or "unknown"
    lock_dir = RAW / ".locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock_dir / f"{host}.lock", os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            last = float(os.pread(fd, 64, 0) or 0)
        except ValueError:
            last = 0.0
        if (wait := last + HOST_GAP - time.time()) > 0:
            time.sleep(min(wait, HOST_GAP))
        try:
            yield
        finally:
            os.ftruncate(fd, 0)
            os.pwrite(fd, repr(time.time()).encode(), 0)
    finally:
        os.close(fd)


class _HttpsOnlyRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        if urllib.parse.urlsplit(target).scheme != "https":
            raise urllib.error.URLError(f"refused redirect from {req.full_url} to non-https {target}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _urlopen(req, timeout):
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl_context()), _HttpsOnlyRedirects)
    return opener.open(req, timeout=timeout)


def _raw_path(source_id: str, rel_path: str) -> Path:
    root = RAW / source_id
    dest = root / rel_path
    if not dest.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"{source_id}: {rel_path!r} leaves the raw folder {root}")
    return dest


def _request(url: str, method: str = "GET", headers: dict | None = None) -> urllib.request.Request:
    return urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT, **(headers or {})})


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500
    return isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException))


def url_exists(url: str, timeout: int = 30) -> bool:
    if OFFLINE:
        raise OfflineError(f"--offline: cannot check {url}")
    for method, headers in (("HEAD", None), ("GET", {"Range": "bytes=0-0"})):
        try:
            with host_slot(url), _urlopen(_request(url, method, headers), timeout=timeout) as r:
                if r.status in (200, 206):
                    return True
        except urllib.error.HTTPError as exc:
            exc.close()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
    return False


def manifest_path(source_id: str) -> Path:
    return RAW / source_id / "manifest.json"


def read_manifest(source_id: str) -> dict:
    p = manifest_path(source_id)
    return json.loads(p.read_text()) if p.exists() else {}


def _fetch_to(url: str, tmp: Path, timeout: int, headers: dict | None, expect_binary: bool) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with _urlopen(_request(url, headers=headers), timeout=timeout) as resp:
        ctype = (resp.headers.get("Content-Type") or "").lower()
        length = resp.headers.get("Content-Length")
        identity = not resp.headers.get("Content-Encoding")
        if expect_binary and ctype.startswith("text/html"):
            raise UnexpectedContentError(f"{url} returned an HTML page (Content-Type {ctype!r}), not a data file")
        with open(tmp, "wb") as out:
            while chunk := resp.read(1 << 20):
                out.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    if length and identity and length.strip().isdigit() and size != int(length):
        raise ConnectionError(f"short read: got {size} of {length} bytes from {url}")
    return digest.hexdigest(), size


def _download_with(
    source_id: str, url: str, rel_path: str, attempt: Callable[[Path], tuple[str, int]], *,
    force: bool, note: str = "", extra: dict | None = None,
) -> Path:
    dest = _raw_path(source_id, rel_path)
    if dest.exists() and not force:
        return dest
    if OFFLINE:
        raise OfflineError(f"--offline: {source_id}/{rel_path} is not cached ({url})")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    print(f"    ↓ {url}{note}")
    for n in range(1, RETRIES + 1):
        try:
            with host_slot(url):
                sha, size = attempt(tmp)
            break
        except BaseException as exc:
            tmp.unlink(missing_ok=True)
            if n == RETRIES or not _retryable(exc):
                raise
            if isinstance(exc, urllib.error.HTTPError):
                exc.close()
            wait = BACKOFF * 2 ** (n - 1)
            print(f"      attempt {n} failed ({exc}); retrying in {wait:g}s")
            time.sleep(wait)
    tmp.replace(dest)

    manifest = read_manifest(source_id)
    manifest[rel_path] = {
        "url": url,
        "sha256": sha,
        "bytes": size,
        "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **(extra or {}),
    }
    atomic_write_text(manifest_path(source_id), json.dumps(manifest, indent=2, sort_keys=True))
    print(f"      {size / 1e6:.1f} MB")
    return dest


def download(
    source_id: str,
    url: str,
    rel_path: str,
    *,
    force: bool = False,
    timeout: int = 600,
    headers: dict | None = None,
    expect_binary: bool = False,
) -> Path:
    return _download_with(
        source_id, url, rel_path, lambda tmp: _fetch_to(url, tmp, timeout, headers, expect_binary), force=force
    )


def _stream_prefix(url: str, tmp: Path, prefix: bytes, header_start: bytes, timeout: int) -> tuple[str, int, int]:
    digest, size, rows, inside, past_block, received = hashlib.sha256(), 0, 0, False, False, 0
    with _urlopen(_request(url), timeout=timeout) as resp, open(tmp, "wb") as out:
        length = resp.headers.get("Content-Length")
        identity = not resp.headers.get("Content-Encoding")
        header = resp.readline()
        received += len(header)
        if not header.startswith(header_start):
            raise UnexpectedContentError(f"{url}: unexpected first line {header[:80]!r} (wanted {header_start!r}…)")
        for line in itertools.chain([header], iter(resp.readline, b"")):
            if line is not header:
                received += len(line)
            is_match = line.startswith(prefix)
            if inside and not is_match:
                past_block = True
                break
            inside = inside or is_match
            rows += is_match
            out.write(line)
            digest.update(line)
            size += len(line)
    if not past_block:
        if length and identity and length.strip().isdigit() and received != int(length):
            raise ConnectionError(f"short read: stream ended after {received} of {length} bytes from {url}")
    if not rows:
        raise UnexpectedContentError(f"{url}: no rows starting with {prefix!r}")
    return digest.hexdigest(), size, rows


def download_prefix(
    source_id: str,
    url: str,
    rel_path: str,
    prefix: str,
    *,
    header_start: str = "",
    force: bool = False,
    timeout: int = 600,
) -> Path:
    extra: dict = {}

    def attempt(tmp: Path) -> tuple[str, int]:
        sha, size, rows = _stream_prefix(url, tmp, prefix.encode(), header_start.encode(), timeout)
        extra["partial"] = f"header + rows up to the end of the {prefix} block ({rows} rows)"
        return sha, size

    return _download_with(
        source_id, url, rel_path, attempt, force=force, note=f" (rows {prefix}* only)", extra=extra
    )


def discard(source_id: str, rel_path: str) -> None:
    _raw_path(source_id, rel_path).unlink(missing_ok=True)
    manifest = read_manifest(source_id)
    if manifest.pop(rel_path, None) is not None:
        atomic_write_text(manifest_path(source_id), json.dumps(manifest, indent=2, sort_keys=True))
