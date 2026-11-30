from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import fetch
from .paths import RAW


@dataclass(frozen=True)
class SourceInfo:
    id: str
    title: str
    publisher: str
    homepage: str
    license: str
    description: str
    used_for: list[str] = field(default_factory=list)
    attribution: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class Source:
    info: SourceInfo

    @property
    def id(self) -> str:
        return self.info.id

    @property
    def raw_dir(self) -> Path:
        return RAW / self.id

    @property
    def offline(self) -> bool:
        return fetch.OFFLINE

    def download(
        self, url: str, rel_path: str, *, force: bool = False, headers: dict | None = None, expect_binary: bool = False
    ) -> Path:
        return fetch.download(self.id, url, rel_path, force=force, headers=headers, expect_binary=expect_binary)

    def download_prefix(self, url: str, rel_path: str, prefix: str, *, header_start: str = "", force: bool = False) -> Path:
        return fetch.download_prefix(self.id, url, rel_path, prefix, header_start=header_start, force=force)

    def discard(self, rel_path: str) -> None:
        fetch.discard(self.id, rel_path)

    def fetch(self, force: bool = False) -> None:
        raise NotImplementedError

    def process(self) -> dict:
        raise NotImplementedError
