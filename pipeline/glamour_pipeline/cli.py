"""Command-line entry point: ``glamour-pipeline [fetch|inscriptions|build|all]``."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .aio import AioLookup, lookup_key
from .authors import AuthorRegistry
from .build import Builder, read_wordlist
from .config import Config
from .fetch import fetch_all
from .inscriptions import InscriptionRegistry
from .lsj import load_entries

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "pipeline.yaml"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="glamour-pipeline", description="Build glamour's static data from Perseus sources.")
    parser.add_argument("command", choices=["fetch", "inscriptions", "build", "all"],
                        help="fetch sources, look up Attic inscriptions in AIO, build JSON, or fetch + build")
    parser.add_argument("-c", "--config", type=Path, default=DEFAULT_CONFIG, help="pipeline YAML (default: %(default)s)")
    parser.add_argument("--end-year", type=int, help="override the corpus cutoff year (negative = BC)")
    parser.add_argument("--start-year", type=int, help="override the corpus start year (negative = BC)")
    parser.add_argument("--wordlist", type=Path, help="override the wordlist file")
    parser.add_argument("--all", action="store_true", help="ingest every LSJ entry (ignores the wordlist)")
    parser.add_argument("--output", type=Path, help="override the output directory")
    parser.add_argument("--refresh", action="store_true", help="inscriptions: look up references already in aio.json again")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    cfg = Config.load(args.config)
    if args.end_year is not None:
        cfg.end_year = args.end_year
    if args.start_year is not None:
        cfg.start_year = args.start_year
    if args.wordlist:
        cfg.wordlist = args.wordlist.resolve()
    if args.all:
        cfg.wordlist = None
    if args.output:
        cfg.output_dir = args.output.resolve()

    if args.command in ("fetch", "all"):
        commits = fetch_all(cfg)
        for name, sha in commits.items():
            print(f"{name}: {sha}")
    if args.command == "inscriptions":
        return _inscriptions(cfg, args.refresh)
    if args.command in ("build", "all"):
        report = Builder(cfg).run()
        print(f"words: {report.words}  senses: {report.senses}  citations: {report.citations} "
              f"(in window: {report.dated_in_window})  passages: {report.passages_resolved}/{report.passages_attempted}  "
              f"inscriptions: {report.inscriptions} ({report.inscriptions_plotted} on the timeline)")
        if report.missing_words:
            print("not found in LSJ:", ", ".join(report.missing_words))
        if report.unknown_authors:
            common = ", ".join(f"{k} ({v})" for k, v in report.unknown_authors.most_common(15))
            print(f"unresolved authors (add to authors.yaml to date them): {common}")
    return 0


def _inscriptions(cfg: Config, refresh: bool) -> int:
    """Look up the wordlist's Attic inscription citations in AIO and update aio.json."""
    inscriptions = InscriptionRegistry.load(cfg.inscriptions)
    loaded = load_entries(cfg.lsj_dir, AuthorRegistry.load(cfg.authors), read_wordlist(cfg.wordlist), inscriptions)
    keys = {key for e in loaded.entries for s in e.senses for c in s.citations
            if c.inscription and (key := lookup_key(c.inscription))}
    report = AioLookup(cfg.aio_cache, cfg.ig_concordance_cache, overrides=inscriptions.ig_i2_to_i3).run(keys, refresh=refresh)
    print(f"AIO: {report.requested} references, {report.cached} already cached, {report.found} found "
          f"({report.via_concordance} via IG I² -> IG I³), {report.not_in_aio} not in AIO, {len(report.failed)} failed")
    if report.failed:
        print("failed (network), rerun to retry:", ", ".join(report.failed))
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
