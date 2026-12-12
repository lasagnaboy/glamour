"""Pipeline configuration loading."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class SourceSpec:
    repo: str
    ref: str
    path: str


@dataclass
class Config:
    base_dir: Path
    start_year: int
    end_year: int
    lsj: SourceSpec
    corpus: SourceSpec
    cache_dir: Path
    wordlist: Path | None
    authors: Path
    inscriptions: Path
    aio_cache: Path
    ig_concordance_cache: Path
    output_dir: Path
    max_citations_per_sense: int
    snippet_chars: int
    lsj_text_chars: int
    include_out_of_window: bool
    extract_corpus_passages: bool
    links: dict[str, str]

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        path = Path(path).resolve()
        base = path.parent
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))

        def p(value: str) -> Path:
            v = Path(value).expanduser()
            return v if v.is_absolute() else (base / v).resolve()

        build = raw.get("build", {})
        return cls(
            base_dir=base,
            start_year=int(raw["corpus_window"]["start_year"]),
            end_year=int(raw["corpus_window"]["end_year"]),
            lsj=SourceSpec(**raw["sources"]["lsj"]),
            corpus=SourceSpec(**raw["sources"]["corpus"]),
            cache_dir=p(raw.get("cache_dir", "../.cache")),
            wordlist=p(raw["wordlist"]),
            authors=p(raw["authors"]),
            inscriptions=p(raw.get("inscriptions", "inscriptions.yaml")),
            aio_cache=p(raw.get("aio_cache", "../data/aio.json")),
            ig_concordance_cache=p(raw.get("ig_concordance_cache", "../data/ig_concordance.json")),
            output_dir=p(raw["output_dir"]),
            max_citations_per_sense=int(build.get("max_citations_per_sense", 12)),
            snippet_chars=int(build.get("snippet_chars", 320)),
            lsj_text_chars=int(build.get("lsj_text_chars", 700)),
            include_out_of_window=bool(build.get("include_out_of_window", True)),
            extract_corpus_passages=bool(build.get("extract_corpus_passages", True)),
            links=dict(raw.get("links", {})),
        )

    def in_window(self, year: int | None) -> bool:
        return year is not None and self.start_year <= year <= self.end_year

    @property
    def lsj_dir(self) -> Path:
        return self.cache_dir / "lexica" / self.lsj.path

    @property
    def corpus_dir(self) -> Path:
        return self.cache_dir / "canonical-greekLit" / self.corpus.path
