"""Author registry: LSJ abbreviations and TLG ids → name, date, dialect."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Author:
    id: str
    name: str
    year: int
    dialect: str
    genre: str = ""
    abbr: tuple[str, ...] = ()
    tlg: str | None = None
    works: dict = field(default_factory=dict, compare=False, hash=False)

    @property
    def primary_abbr(self) -> str:
        return self.abbr[0] if self.abbr else self.name

    def for_work(self, *work_keys: str | None) -> "Author":
        """Apply a per-work override (keyed by LSJ abbreviation or TLG work id)."""
        for key in work_keys:
            if key and key in self.works:
                return replace(self, **self.works[key])
        return self


class AuthorRegistry:
    def __init__(self, authors: list[Author], dialects: dict[str, dict]):
        self.authors = authors
        self.dialects = dialects
        self._by_abbr: dict[str, Author] = {}
        self._by_tlg: dict[str, Author] = {}
        for a in authors:
            for ab in a.abbr:
                self._by_abbr[ab] = a
            if a.tlg:
                self._by_tlg[a.tlg] = a
        # Longest abbreviations first so "Antipho Soph." beats "Antipho".
        self._abbr_sorted = sorted(self._by_abbr, key=len, reverse=True)

    @classmethod
    def load(cls, path: Path) -> "AuthorRegistry":
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        authors = []
        for raw in data["authors"]:
            raw = dict(raw)
            raw["abbr"] = tuple(raw.get("abbr", ()))
            raw["works"] = raw.get("works") or {}
            authors.append(Author(**raw))
        return cls(authors, data.get("dialects", {}))

    def by_tlg(self, textgroup: str) -> Author | None:
        return self._by_tlg.get(textgroup)

    def by_abbr(self, text: str) -> Author | None:
        """Resolve an LSJ author string such as "Hdt.", "Pl." or "Antipho Soph."."""
        text = " ".join(text.split())
        if text in self._by_abbr:
            return self._by_abbr[text]
        for ab in self._abbr_sorted:
            if text.startswith(ab + " ") or text.startswith(ab + "."):
                return self._by_abbr[ab]
        return None

    def __len__(self) -> int:
        return len(self.authors)
