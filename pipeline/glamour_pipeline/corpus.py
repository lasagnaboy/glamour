"""Resolve CTS passages against PerseusDL/canonical-greekLit TEI editions.

Each edition declares its citation scheme with ``cRefPattern`` elements whose
``replacementPattern`` is an XPath template (``…/tei:div[@n='$1']//tei:l[@n='$2']``).
We evaluate those templates generically to index every citable node, so new
texts need no per-author code. Plato's Stephanus sub-sections (``774b``) are
milestones inside page divisions and are handled as a special case.
"""

from __future__ import annotations

import logging
import re
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from lxml import etree

from .greek import monotonic

log = logging.getLogger(__name__)

TEI = "http://www.tei-c.org/ns/1.0"
NS = {"tei": TEI, "ti": "http://chs.harvard.edu/xmlns/cts"}
_SKIP_TAGS = {f"{{{TEI}}}note", f"{{{TEI}}}head", f"{{{TEI}}}bibl", f"{{{TEI}}}speaker"}
_STEP_SPLIT = re.compile(r"(//|/)")
_BIND = re.compile(r"\[@n='\$(\d+)'\]")
_STEPHANUS = re.compile(r"^(\d+)([a-e])$")


@dataclass
class Passage:
    urn: str          # canonical URN including version and passage
    ref: str          # canonical passage reference, e.g. "6.774"
    text: str         # plain text of the passage (or Stephanus sub-section)
    edition: str      # e.g. "perseus-grc2"


@dataclass
class _Level:
    template: str
    depth: int


class Edition:
    def __init__(self, path: Path):
        self.path = path
        self.version = path.stem.split(".")[-1]
        self.tree = etree.parse(str(path), etree.XMLParser(recover=True, huge_tree=True, remove_comments=True))
        self.levels = self._levels()
        self._index: dict[tuple[str, ...], etree._Element] | None = None
        self._by_last: dict[str, list[tuple[str, ...]]] = {}

    def _levels(self) -> list[_Level]:
        levels = []
        for pat in self.tree.iterfind(".//tei:refsDecl/tei:cRefPattern", NS):
            rp = pat.get("replacementPattern") or ""
            m = re.match(r"#xpath\((.*)\)$", rp.strip())
            if m:
                levels.append(_Level(m.group(1), len(_BIND.findall(m.group(1)))))
        return sorted(levels, key=lambda lv: lv.depth, reverse=True)

    @property
    def depth(self) -> int:
        return self.levels[0].depth if self.levels else 0

    def _enumerate(self, level: _Level) -> list[tuple[tuple[str, ...], etree._Element]]:
        parts = [p for p in _STEP_SPLIT.split(level.template) if p]
        frontier: list[tuple[object, tuple[str, ...]]] = [(self.tree, ())]
        axis = "/"
        first = True
        for part in parts:
            if part in ("/", "//"):
                axis = part
                continue
            bound = bool(_BIND.search(part))
            step = _BIND.sub("[@n]", part)
            nxt: list[tuple[object, tuple[str, ...]]] = []
            for node, binds in frontier:
                if first:
                    expr = axis + step
                else:
                    expr = ("descendant::" if axis == "//" else "") + step
                for m in node.xpath(expr, namespaces=NS):
                    nxt.append((m, binds + ((m.get("n") or "",) if bound else ())))
            frontier = nxt
            first = False
        return [(binds, node) for node, binds in frontier]

    def index(self) -> dict[tuple[str, ...], etree._Element]:
        if self._index is None:
            self._index = {}
            for level in self.levels:
                for ref, node in self._enumerate(level):
                    self._index.setdefault(ref, node)
                    if ref and len(ref) == self.depth:
                        self._by_last.setdefault(ref[-1], []).append(ref)
        return self._index

    def find(self, passage: list[str]) -> tuple[tuple[str, ...], etree._Element, str | None] | None:
        """Locate ``passage``; returns (canonical ref, node, stephanus sub-section letter)."""
        idx = self.index()
        ref = tuple(passage)
        if ref in idx:
            return ref, idx[ref], None
        # Stephanus "774b" → page div "774" (+ milestone "774b"), any book.
        sub = None
        if passage and (m := _STEPHANUS.match(passage[-1])):
            sub = passage[-1]
            ref = tuple(passage[:-1]) + (m.group(1),)
            if ref in idx:
                return ref, idx[ref], sub
        # LSJ often omits the outer level (book of the Laws/Republic); match on the tail.
        cands = [r for r in self._by_last.get(ref[-1] if ref else "", []) if r[-len(ref):] == ref and len(r) == self.depth]
        if len(cands) == 1:
            return cands[0], idx[cands[0]], sub
        return None


def _edition_rank(path: Path) -> tuple[int, str]:
    m = re.search(r"grc(\d+)$", path.stem)
    return (int(m.group(1)) if m else 0, path.stem)


def _node_text(node: etree._Element, milestone: str | None = None) -> str:
    """Plain text of ``node``; if ``milestone`` is given, only the span after that milestone."""
    parts: list[str] = []
    collecting = milestone is None

    def walk(el: etree._Element) -> bool:
        nonlocal collecting
        if el.tag in _SKIP_TAGS:
            return True
        if milestone and el.tag == f"{{{TEI}}}milestone" and el.get("unit") == "section":
            if el.get("n") == milestone:
                collecting = True
            elif collecting:
                return False  # reached the next sub-section
        if collecting and el.text and el.tag not in _SKIP_TAGS:
            parts.append(el.text)
        for child in el:
            if not walk(child):
                return False
            if collecting and child.tail:
                parts.append(child.tail)
        if el.tag == f"{{{TEI}}}l":
            parts.append(" / ")
        return True

    walk(node)
    text = " ".join("".join(parts).split())
    return text.strip(" /")


class Corpus:
    """Lazy access to canonical-greekLit editions with a small parsed-file cache."""

    def __init__(self, data_dir: Path, cache_size: int = 24):
        self.data_dir = data_dir
        self._cache: OrderedDict[Path, Edition] = OrderedDict()
        self._cache_size = cache_size

    def _edition_path(self, textgroup: str, work: str, version: str | None) -> Path | None:
        work_dir = self.data_dir / textgroup / work
        if not work_dir.is_dir():
            return None
        cands = sorted(work_dir.glob(f"{textgroup}.{work}.*grc*.xml"), key=_edition_rank)
        # Prefer the newest CTS-compliant Greek edition: Scaife shows those, and
        # "…-grc1" files are often legacy, non-CTS encodings. LSJ's own version
        # (usually grc1) is only a fallback.
        if cands and not cands[-1].stem.endswith("grc1"):
            return cands[-1]
        if version:
            exact = [c for c in cands if c.stem.endswith(version)]
            if exact:
                return exact[0]
        return cands[-1] if cands else None

    def edition_urn(self, textgroup: str, work: str) -> str | None:
        """Versioned URN of the edition Scaife should show, or None if Perseus lacks the work."""
        path = self._edition_path(textgroup, work, None)
        if path is None or path.stem.endswith("grc1"):
            return None
        return f"urn:cts:greekLit:{path.stem}"

    def edition(self, textgroup: str, work: str, version: str | None = None) -> Edition | None:
        path = self._edition_path(textgroup, work, version)
        if path is None:
            return None
        if path in self._cache:
            self._cache.move_to_end(path)
            return self._cache[path]
        try:
            ed = Edition(path)
        except etree.XMLSyntaxError as exc:  # pragma: no cover - defensive
            log.warning("cannot parse %s: %s", path, exc)
            return None
        self._cache[path] = ed
        if len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return ed

    def drop(self, textgroup: str, work: str) -> None:
        """Release a parsed edition (used by batch resolution to bound memory)."""
        for path in [p for p in self._cache if p.parent == self.data_dir / textgroup / work]:
            del self._cache[path]

    @lru_cache(maxsize=4096)
    def work_title(self, textgroup: str, work: str) -> str | None:
        meta = self.data_dir / textgroup / work / "__cts__.xml"
        if not meta.exists():
            return None
        tree = etree.parse(str(meta))
        for lang in ("eng", "lat", None):
            for el in tree.iterfind(".//ti:title", NS):
                if lang is None or el.get("{http://www.w3.org/XML/1998/namespace}lang") == lang:
                    if el.text and el.text.strip():
                        return " ".join(el.text.split())
        return None

    def resolve(self, textgroup: str, work: str, version: str | None, passage: list[str]) -> Passage | None:
        if not passage:
            return None
        ed = self.edition(textgroup, work, version)
        if ed is None or not ed.levels:
            return None
        found = ed.find(passage)
        if found is None:
            return None
        ref, node, sub = found
        text = _node_text(node, sub) if sub else _node_text(node)
        if sub and not text:
            text = _node_text(node)
        ref_str = ".".join(ref)
        return Passage(
            urn=f"urn:cts:greekLit:{textgroup}.{work}.{ed.version}:{ref_str}",
            ref=ref_str + (sub[-1] if sub else ""), text=text, edition=ed.version,
        )


def snippet(text: str, lemma: str, max_chars: int) -> tuple[str, list[list[int]]]:
    """Cut ``text`` to ``max_chars`` around the first form of ``lemma``; return (snippet, highlight spans)."""
    key = monotonic(lemma)
    stem = key[: max(3, len(key) - 2)] if len(key) > 3 else key
    spans: list[list[int]] = []
    for m in re.finditer(r"[\ẁ-ͯἀ-῿]+", text):
        if monotonic(m.group()).startswith(stem):
            spans.append([m.start(), m.end()])
    if len(text) <= max_chars:
        return text, spans
    center = spans[0][0] if spans else 0
    start = max(0, center - max_chars // 3)
    # Snap to word boundaries.
    if start:
        sp = text.find(" ", start)
        start = sp + 1 if 0 <= sp < center else start
    end = min(len(text), start + max_chars)
    if end < len(text):
        sp = text.rfind(" ", start, end)
        end = sp if sp > center else end
    out = ("… " if start else "") + text[start:end].strip() + (" …" if end < len(text) else "")
    shift = (2 if start else 0) - start
    kept = [[a + shift, b + shift] for a, b in spans if a >= start and b <= end]
    return out, kept
