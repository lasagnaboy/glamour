"""Command-line entry point: ``glamour-pipeline [fetch|build|all]``."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .build import Builder
from .config import Config
from .fetch import fetch_all

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "pipeline.yaml"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="glamour-pipeline", description="Build glamour's static data from Perseus sources.")
    parser.add_argument("command", choices=["fetch", "build", "all"], help="fetch sources, build JSON, or both")
    parser.add_argument("-c", "--config", type=Path, default=DEFAULT_CONFIG, help="pipeline YAML (default: %(default)s)")
    parser.add_argument("--end-year", type=int, help="override the corpus cutoff year (negative = BC)")
    parser.add_argument("--start-year", type=int, help="override the corpus start year (negative = BC)")
    parser.add_argument("--wordlist", type=Path, help="override the wordlist file")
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

    if args.command in ("fetch", "all"):
        commits = fetch_all(cfg)
        for name, sha in commits.items():
            print(f"{name}: {sha}")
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


if __name__ == "__main__":
    sys.exit(main())
