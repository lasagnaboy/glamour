"""Fetch open source data (Perseus LSJ and canonical-greekLit) into the local cache.

Uses shallow, sparse git clones so only the needed directories are downloaded.
Each source records the commit it was built from in the output manifest.
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from .config import Config, SourceSpec

log = logging.getLogger(__name__)


def _git(*args: str, cwd: Path | None = None) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return result.stdout.strip()


def fetch_source(spec: SourceSpec, dest: Path) -> str:
    """Clone or update ``spec`` into ``dest``; return the checked-out commit SHA."""
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        log.info("cloning %s (sparse: %s)", spec.repo, spec.path)
        _git("clone", "--depth", "1", "--filter=blob:none", "--sparse", "--no-checkout", spec.repo, str(dest))
        _git("sparse-checkout", "set", spec.path, cwd=dest)
    log.info("fetching %s @ %s", spec.repo, spec.ref)
    _git("fetch", "--depth", "1", "origin", spec.ref, cwd=dest)
    _git("checkout", "--force", "FETCH_HEAD", cwd=dest)
    return _git("rev-parse", "HEAD", cwd=dest)


def source_commit(dest: Path) -> str | None:
    try:
        return _git("rev-parse", "HEAD", cwd=dest)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def fetch_all(cfg: Config) -> dict[str, str]:
    return {
        "lsj": fetch_source(cfg.lsj, cfg.cache_dir / "lexica"),
        "corpus": fetch_source(cfg.corpus, cfg.cache_dir / "canonical-greekLit"),
    }
