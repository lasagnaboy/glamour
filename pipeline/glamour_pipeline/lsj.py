"""Parse Perseus LSJ TEI (P4) entries into senses and citations.

LSJ entries are ``<entryFree>`` elements whose ``<sense>`` children are flat
siblings carrying a ``level`` attribute; the hierarchy (I → 1 → b) is rebuilt
from those levels. Citations are ``<bibl>`` elements, often with a CTS URN in
``@n``. LSJ elides repeated authors and works ("Id.", "ib.", bare passage
numbers), so citation context is carried forward in document order.
"""

from __future__ import annotations

import copy
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator

from lxml import etree

from .authors import Author, AuthorRegistry
from .greek import beta_to_greek
from .inscriptions import InscriptionInfo, InscriptionRegistry

log = logging.getLogger(__name__)

_GREEK_TAGS = {"foreign", "quote", "orth", "gen"}
# Inscriptions, papyri and similar documentary corpora cited by title alone.
_DOCUMENTARY_RE = re.compile(
    r"^(IG|SIG|CIG|OGI|GDI|SEG|IGRom|Schwyzer|Michel|Inscr|Tab\.|Mon\.Anc|Supp\.Epigr|Berl\.Sitzb"
    r"|BGU|SB|UPZ|PSI|PCair|PFlor|PGiss|PHib|PLond|PMag|POxy|PPetr|PTeb|PLips|PRyl|PAmh|PGen|Ostr|Wilcken)"
)
_ROMAN = re.compile(r"^[IVX]+$")
_URN_RE = re.compile(r"^urn:cts:greekLit:(tlg\d{4})\.(tlg\d{3})(?:\.([\w-]+))?(?::(.+))?$")


@dataclass
class RawCitation:
    lsj_ref: str                    # as printed in LSJ, e.g. "Hdt. 3.142"
    author_abbr: str | None
    author: Author | None
    title: str | None               # LSJ work abbreviation, e.g. "Lg."
    scope: str | None               # LSJ passage, e.g. "774b"
    textgroup: str | None = None    # tlg0016
    work: str | None = None         # tlg001
    version: str | None = None      # perseus-grc1
    passage: list[str] = field(default_factory=list)
    quote: str | None = None        # Greek quoted by LSJ (Unicode)
    quote_gloss: str | None = None  # LSJ's translation of the quote, if any
    inscription: InscriptionInfo | None = None

    @property
    def work_urn(self) -> str | None:
        if self.textgroup and self.work:
            return f"urn:cts:greekLit:{self.textgroup}.{self.work}"
        return None


@dataclass
class Sense:
    id: str
    label: str            # LSJ numbering for this sense alone, e.g. "b"
    path: list[str]       # full numbering, e.g. ["I", "1", "b"]
    level: int
    glosses: list[str]
    text: str             # rendered LSJ text (Greek in Unicode)
    citations: list[RawCitation]

    @property
    def path_label(self) -> str:
        return ".".join(self.path)


@dataclass
class Entry:
    key: str              # LSJ Beta Code key, e.g. "lo/gos"
    lemma: str            # Unicode, e.g. "λόγος"
    homograph: int | None
    entry_id: str
    head_text: str        # text before the first sense (etymology, forms)
    senses: list[Sense]
    head_citations: list[RawCitation]


# ---------------------------------------------------------------------------
# Rendering


def _clean(text: str) -> str:
    text = " ".join(text.split())
    return re.sub(r"\s+([,.;:)\]])", r"\1", text)


def render(el: etree._Element, greek: bool = False) -> str:
    """Render an element's text, converting Beta Code inside Greek-language elements."""
    is_greek = greek or (el.tag in _GREEK_TAGS and el.get("lang") == "greek")
    parts: list[str] = []
    if el.text:
        parts.append(beta_to_greek(el.text) if is_greek else el.text)
    for child in el:
        if child.tag == "sense":
            continue  # senses are rendered separately
        parts.append(render(child, is_greek and child.get("lang") != "la"))
        if child.tail:
            parts.append(beta_to_greek(child.tail) if is_greek else child.tail)
    return "".join(parts)


def _gloss(tr: etree._Element) -> str:
    return _clean("".join(tr.itertext())).strip(" ,;:")


# ---------------------------------------------------------------------------
# Citations


class _CitationContext:
    """Carries the most recent author / work / passage forward through an entry."""

    def __init__(self, registry: AuthorRegistry, inscriptions: InscriptionRegistry | None = None):
        self.registry = registry
        self.inscriptions = inscriptions or InscriptionRegistry({}, {})
        self.consumed: set[etree._Element] = set()
        self.doc_volume: str | None = None
        self.author: Author | None = None
        self.author_abbr: str | None = None
        self.title: str | None = None
        self.textgroup: str | None = None
        self.work: str | None = None
        self.last_passage: dict[str, list[str]] = {}
        self.unknown_authors: dict[str, int] = {}

    def read(self, bibl: etree._Element) -> RawCitation:
        author_el = bibl.find("author")
        title_el = bibl.find("title")
        scope_el = bibl.find("biblScope")
        author_txt = _clean("".join(author_el.itertext())) if author_el is not None else None
        title = _clean("".join(title_el.itertext())) if title_el is not None else None
        scope = _clean("".join(scope_el.itertext())) if scope_el is not None else None

        textgroup = work = version = None
        passage: list[str] = []
        m = _URN_RE.match(bibl.get("n") or "")
        if m:
            textgroup, work, version, pas = m.groups()
            if pas:
                passage = [p for p in re.split(r"[:.]", pas) if p]

        # Resolve the author. An explicit LSJ abbreviation wins over the URN, because
        # LSJ often cites a fragment (e.g. "Pi. Fr. 133") by the work that preserves it.
        explicit = bool(author_txt) and author_txt not in ("Id.", "id.")
        documentary = not explicit and bool(title) and bool(_DOCUMENTARY_RE.match(title))
        author: Author | None = None
        if explicit:
            author = self.registry.by_abbr(author_txt)
            if author is None and not textgroup:
                self.unknown_authors[author_txt] = self.unknown_authors.get(author_txt, 0) + 1
        if author is None and textgroup and not (title or "").startswith("Fr."):
            author = self.registry.by_tlg(textgroup)
        continuation = not explicit and not title
        if explicit:
            self.author_abbr = author_txt
            self.title = None
        elif documentary:
            author_txt = None
            self.author_abbr = None
        else:
            if author is None:
                author = self.author
            elif self.author is not None and author.id != self.author.id:
                self.author_abbr = author.primary_abbr  # URN says the author changed
            author_txt = self.author_abbr
        if title:
            self.title = title
        elif not explicit:
            title = self.title

        # Carry passage prefixes for elided references ("3.142, 143" → 3.143).
        work_key = f"{textgroup}.{work}" if textgroup else f"{author_txt}|{title}"
        if not passage and scope:
            passage = [p for p in re.split(r"[.:]", scope.replace(" ", "")) if p]
        passage = [re.sub(r"\(.*?\)", "", p) for p in passage]
        passage = [p for p in passage if p]
        prev = self.last_passage.get(work_key)
        if continuation and prev and passage and len(passage) < len(prev):
            passage = prev[: len(prev) - len(passage)] + passage
        if passage:
            self.last_passage[work_key] = passage

        if author is not None:
            author = author.for_work(title, work)
        if explicit or documentary or author is not None:
            self.author = author
        self.textgroup, self.work = textgroup, work

        inscription = None
        doc_title = title if (title and _DOCUMENTARY_RE.match(title)) else None
        if doc_title and not explicit and not textgroup:
            full_scope, place, date_text = self._absorb(bibl, scope or "")
            first = full_scope.split(".")[0]
            if not documentary and doc_title == "IG" and self.doc_volume and full_scope and "(" not in first:
                # Continuation such as "IG 22.1132.6, 1028.28": reuse the volume.
                full_scope = f"{self.doc_volume}.{full_scope}"
            inscription = self.inscriptions.describe(doc_title, full_scope, place, date_text)
            if documentary:
                self.doc_volume = inscription.volume
            scope = full_scope
            author = None
            self.author = None
        elif explicit or textgroup:
            self.doc_volume = None

        ref = " ".join(x for x in (author_txt, title, scope) if x)
        return RawCitation(
            lsj_ref=ref, author_abbr=author_txt, author=author, title=title, scope=scope,
            textgroup=textgroup, work=work, version=version, passage=passage, inscription=inscription,
        )

    def _absorb(self, bibl: etree._Element, scope: str) -> tuple[str, str | None, str | None]:
        """Join LSJ's split references ("IG 12", "(5)", ".653.56") and read a trailing "(Place, date)"."""
        last = bibl
        while True:
            between = (last.tail or "").strip()
            nxt = last.getnext()
            if (nxt is None or nxt.tag != "bibl" or nxt.find("author") is not None or nxt.find("title") is not None
                    or nxt.get("n") or not re.fullmatch(r"[().]*", between) or len(between) > 3):
                break
            part = "".join(nxt.findtext("biblScope") or "").strip()
            if not part:
                break
            scope += between + part
            self.consumed.add(nxt)
            last = nxt
        scope = re.sub(r"\)\.?(?=\d)", ").", scope)

        # Collect the parenthetical right after the reference: "(Syros, i B.C.)".
        parts: list[str] = []
        place = date = None
        tail = last.tail or ""
        rest = re.sub(r"^[).]*", "", tail.lstrip())
        if rest.startswith("("):
            text = rest[1:]
            node = last.getnext()
            while ")" not in text and node is not None and node.tag in ("date", "placeName", "abbr", "foreign", "lbl"):
                inner = "".join(node.itertext())
                if node.tag == "date":
                    date = inner
                elif node.tag == "placeName":
                    place = inner
                else:
                    parts.append(inner)
                text += "\x00" + (node.tail or "")
                node = node.getnext()
            inside = text.split(")", 1)[0]
            parts.extend(p for p in re.split(r"[,\x00]", inside) if p.strip())
            for p in parts:
                p = p.strip()
                if date is None and re.search(r"\b(B\.\s?C|A\.\s?D)\.", p):
                    date = p
                elif place is None and re.fullmatch(r"[A-Z][\w.]+(?: [A-Z][\w.]+)?", p):
                    place = p
        return scope, place, date


def _quote_for(bibl: etree._Element) -> tuple[str | None, str | None]:
    """Find the Greek LSJ quotes for this citation, and any translation following it."""
    parent = bibl.getparent()
    if parent is not None and parent.tag == "cit":
        q = parent.find("quote")
        if q is not None:
            return _clean(render(q)), None
    prev = bibl.getprevious()
    if prev is not None and prev.tag == "foreign" and prev.get("lang") == "greek":
        between = (prev.tail or "").strip()
        if len(between) <= 3 or between in ("ib.", "Id."):
            return _clean(render(prev)), None
        # "φίλος λόγος a kind word, Il. 1.1" : gloss sits between quote and bibl
        if len(between) < 60 and not re.search(r"[;:]", between):
            return _clean(render(prev)), between.strip(" ,")
    return None, None


# ---------------------------------------------------------------------------
# Entries


def _sense_path(stack: list[tuple[int, str]], level: int, label: str) -> list[str]:
    while stack and stack[-1][0] >= level:
        stack.pop()
    stack.append((level, label))
    return [lab for _, lab in stack]


def parse_entry(el: etree._Element, registry: AuthorRegistry, inscriptions: InscriptionRegistry | None = None) -> tuple[Entry, dict[str, int]]:
    key = el.get("key") or ""
    m = re.match(r"^(.*?)(\d+)?$", key)
    base_key, hom = m.group(1), m.group(2)
    lemma = beta_to_greek(base_key)

    ctx = _CitationContext(registry, inscriptions)
    senses: list[Sense] = []
    head_cits: list[RawCitation] = []
    stack: list[tuple[int, str]] = []

    head = etree.Element("head")
    head.text = el.text
    for child in el:
        if child.tag == "sense":
            break
        head.append(_shallow_copy(child))
    head_text = _clean(render(head))

    # Walk the whole entry in document order so citation context carries across senses.
    sense_by_el: dict[etree._Element, Sense] = {}
    for node in el.iter("sense", "bibl"):
        if node.tag == "sense":
            level = int(node.get("level") or 1)
            label = node.get("n") or str(len(senses) + 1)
            path = _sense_path(stack, level, label)
            sense = Sense(
                id=node.get("id") or f"{el.get('id')}.{len(senses)}",
                label=label, path=path, level=level,
                glosses=_dedupe(g for g in (_gloss(tr) for tr in node.findall("tr")) if len(g) > 2 and not g.endswith("!")),
                text=_clean(render(node)),
                citations=[],
            )
            senses.append(sense)
            sense_by_el[node] = sense
            continue
        if node in ctx.consumed:
            continue
        cit = ctx.read(node)
        cit.quote, cit.quote_gloss = _quote_for(node)
        owner = next((sense_by_el[a] for a in node.iterancestors("sense") if a in sense_by_el), None)
        (owner.citations if owner else head_cits).append(cit)

    # LSJ labels the only top-level division "A" when there is no "B"; show it as "I".
    if senses and senses[0].label == "A" and not any(x.label == "B" and x.level == senses[0].level for x in senses):
        for x in senses:
            if x.path and x.path[0] == "A":
                rest = x.path[1:]
                # "A … II … III": roman numerals under A are its siblings, not children.
                x.path = rest if rest and _ROMAN.match(rest[0]) else ["I"] + rest

    for unknown, n in ctx.unknown_authors.items():
        log.debug("%s: unknown author abbreviation %r (%d)", key, unknown, n)

    return Entry(
        key=base_key, lemma=lemma, homograph=int(hom) if hom else None, entry_id=el.get("id") or key,
        head_text=head_text, senses=senses, head_citations=head_cits,
    ), ctx.unknown_authors


def _dedupe(items: Iterable[str]) -> list[str]:
    seen: list[str] = []
    for item in items:
        if item.lower() not in (x.lower() for x in seen):
            seen.append(item)
    return seen


def _shallow_copy(el: etree._Element) -> etree._Element:
    return copy.deepcopy(el)  # deepcopy keeps the tail text


def iter_entries(lsj_dir: Path) -> Iterator[etree._Element]:
    files = sorted(lsj_dir.glob("grc.lsj.perseus-eng*.xml"), key=lambda p: int(re.search(r"eng(\d+)", p.name).group(1)))
    if not files:
        raise FileNotFoundError(f"no LSJ files found in {lsj_dir}; run `glamour-pipeline fetch` first")
    for path in files:
        for _, el in etree.iterparse(str(path), tag="entryFree", load_dtd=False, resolve_entities=False, recover=True, huge_tree=True):
            yield el
            # Free memory for processed entries.
            el.clear(keep_tail=True)
            while el.getprevious() is not None:
                del el.getparent()[0]


def wanted_lemma_key(lemma: str) -> str:
    return unicodedata.normalize("NFC", lemma.strip())


_XREF_RE = re.compile(r"\bv\.\s+([a-z/\\=()|+*']+)(\d)?")


@dataclass
class LoadResult:
    entries: list[Entry]
    unknown_authors: dict[str, int]
    aliases: dict[tuple[str, int | None], list[str]]   # target (lemma, hom) -> cross-referenced forms
    homographs: dict[str, list[int | None]]            # lemma -> homograph numbers seen in LSJ


def _lemma_hom(key: str) -> tuple[str, int | None]:
    m = re.match(r"^(.*?)(\d+)?$", key)
    return beta_to_greek(m.group(1)), (int(m.group(2)) if m.group(2) else None)


def _xref_target(el: etree._Element) -> tuple[str, int | None] | None:
    """Detect stub entries such as "νοῦς, ὁ, v. νόος." and return the target."""
    if el.find(".//tr") is not None or el.find(".//bibl") is not None:
        return None
    text = " ".join("".join(el.itertext()).split())
    if len(text) > 160:
        return None
    m = _XREF_RE.search(text)
    if not m or m.start() > 50:
        return None
    return beta_to_greek(m.group(1)), (int(m.group(2)) if m.group(2) else None)


def load_entries(lsj_dir: Path, registry: AuthorRegistry, wanted: Iterable[tuple[str, int | None]] | None,
                 inscriptions: InscriptionRegistry | None = None) -> LoadResult:
    """Parse the LSJ entries named in ``wanted`` (lemma, homograph); ``None`` parses all.

    Stub entries that only point elsewhere ("νοῦς … v. νόος") are followed, and
    every stub pointing at a parsed entry is returned as a search alias for it.
    """
    want = None if wanted is None else {(wanted_lemma_key(l), h) for l, h in wanted}
    entries: list[Entry] = []
    unknown: dict[str, int] = {}
    xrefs: dict[tuple[str, int | None], tuple[str, int | None]] = {}
    homographs: dict[str, list[int | None]] = {}

    def matches(lh: tuple[str, int | None], targets: set) -> bool:
        lemma, hom = lh
        return lh in targets or (hom == 1 and (lemma, None) in targets)

    def parse(el: etree._Element) -> None:
        entry, unk = parse_entry(el, registry, inscriptions)
        for k, v in unk.items():
            unknown[k] = unknown.get(k, 0) + v
        entries.append(entry)

    for el in iter_entries(lsj_dir):
        if el.get("type") not in (None, "main"):
            continue
        lh = _lemma_hom(el.get("key") or "")
        homographs.setdefault(lh[0], []).append(lh[1])
        target = _xref_target(el)
        if target:
            xrefs[lh] = target
            if want is None or matches(lh, want):
                continue  # stubs become search aliases of their target, not entries
        if want is None or matches(lh, want):
            parse(el)

    # Follow stubs named in the wordlist whose targets were not parsed yet.
    parsed = {(e.lemma, e.homograph) for e in entries}
    if want is not None:
        follow = {xrefs[w] for w in xrefs if matches(w, want)} - parsed
        follow = {t for t in follow if not any(p[0] == t[0] for p in parsed)}
        if follow:
            for el in iter_entries(lsj_dir):
                if el.get("type") in (None, "main") and matches(_lemma_hom(el.get("key") or ""), follow):
                    parse(el)
            parsed = {(e.lemma, e.homograph) for e in entries}

    by_lemma: dict[str, list[tuple[str, int | None]]] = {}
    for p in parsed:
        by_lemma.setdefault(p[0], []).append(p)
    aliases: dict[tuple[str, int | None], list[str]] = {}
    for (alias, _), (tl, th) in xrefs.items():
        for p in by_lemma.get(tl, ()):
            if th is None or p[1] == th or (th == 1 and p[1] is None):
                aliases.setdefault(p, []).append(alias)
    return LoadResult(entries, unknown, aliases, homographs)
