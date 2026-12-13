"""Assemble static JSON for the web app from LSJ entries, the author registry and the corpus."""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from .aio import lookup_key
from .authors import AuthorRegistry
from .config import Config
from .corpus import Corpus, Passage, snippet
from .fetch import source_commit
from .greek import beta_to_greek, monotonic, search_key, slugify, transliterate
from .inscriptions import InscriptionInfo, InscriptionRegistry
from .lsj import Entry, RawCitation, Sense, load_entries

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1
PLOTTED_DIALECTS = {"epic", "ionic", "aeolic", "doric", "attic"}
PASSAGE_TEXT_LIMIT = 4000   # characters of passage text kept for snippets
SUMMARY_LIMIT = 100         # characters of summary in the search index

# Index shards are named by the first two letters of the search key in ASCII,
# mirrored in web/src/greek.ts (shardName).
_SHARD_ASCII = str.maketrans("αβγδεζθικλμνξοπρστυφχψ", "abgdezqiklmncoprstufxy")


def shard_name(key: str) -> str:
    return key[:2].translate(_SHARD_ASCII) or "_"
LICENSES = {
    "lsj": "CC BY-SA 3.0 (Perseus Digital Library)",
    "corpus": "CC BY-SA 4.0 (Perseus Digital Library)",
}


def read_wordlist(path: Path) -> list[tuple[str, int | None]] | None:
    words: list[tuple[str, int | None]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if line == "*":
            return None
        m = re.match(r"^(\S+)(?:\s+(\d+))?$", line)
        if not m:
            raise ValueError(f"bad wordlist line: {line!r}")
        words.append((unicodedata.normalize("NFC", m.group(1)), int(m.group(2)) if m.group(2) else None))
    return words


@dataclass
class BuildReport:
    words: int = 0
    senses: int = 0
    citations: int = 0
    dated_in_window: int = 0
    inscriptions: int = 0
    inscriptions_plotted: int = 0
    passages_resolved: int = 0
    passages_attempted: int = 0
    unknown_authors: Counter = field(default_factory=Counter)
    missing_words: list[str] = field(default_factory=list)


class Builder:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._slugs: dict[int, str] = {}
        self._aliases: dict = {}
        self._passages: dict[tuple, Passage | None] = {}
        self.registry = AuthorRegistry.load(cfg.authors)
        self.inscriptions = InscriptionRegistry.load(cfg.inscriptions)
        self._aio: dict[str, dict | None] = (
            json.loads(cfg.aio_cache.read_text(encoding="utf-8")).get("records", {}) if cfg.aio_cache.exists() else {})
        self.corpus = Corpus(cfg.corpus_dir) if cfg.extract_corpus_passages and cfg.corpus_dir.exists() else None
        self.report = BuildReport()

    # -- links ---------------------------------------------------------------

    def _links_for(self, cit: RawCitation, resolved_urn: str | None) -> list[dict]:
        """Outbound links, only for works Perseus actually holds.

        LSJ attaches CTS URNs to many works outside the Perseus collection (lyric
        fragments, pre-Socratics, scholia), and links to those 404, so we check
        each work against the local canonical-greekLit checkout first.
        """
        if not (self.corpus and cit.textgroup and cit.work):
            return []
        edition = self.corpus.edition_urn(cit.textgroup, cit.work)
        if edition is None:
            return []
        links = []
        L = self.cfg.links
        if resolved_urn and "scaife" in L:
            links.append({"kind": "scaife", "label": "Scaife Viewer", "url": L["scaife"].format(urn=resolved_urn), "embeddable": True})
        elif "scaife_work" in L:
            links.append({"kind": "scaife", "label": "Scaife Viewer (whole work)", "url": L["scaife_work"].format(urn=edition), "embeddable": True})
        if cit.passage and "perseus_citation" in L:
            # Perseus's documented citation resolver: it looks the passage up in the
            # Hopper's own editions (LSJ's URNs name those, usually perseus-grc1) and
            # redirects to the reading page, or to the Perseus Catalog if unknown.
            version = f".{cit.version}" if cit.version else ""
            urn = f"urn:cts:greekLit:{cit.textgroup}.{cit.work}{version}:{'.'.join(cit.passage)}"
            links.append({"kind": "perseus", "label": "Perseus Hopper", "url": L["perseus_citation"].format(urn=urn), "embeddable": False})
        return links

    # -- citations -----------------------------------------------------------

    def _citation(self, cit: RawCitation, lemma: str) -> dict:
        a = cit.author
        ins = cit.inscription
        aio = self._aio_record(ins) if ins else None
        if ins and ins.year is None and aio and aio.get("year") is not None:
            ins.year = aio["year"]
            ins.date_label = aio.get("date") or ins.date_label
        year = a.year if a else (ins.year if ins else None)
        dialect = a.dialect if a else (ins.dialect if ins else None)
        in_window = self.cfg.in_window(year)
        passage = None
        resolved_urn = None
        if self.corpus and cit.textgroup and cit.work and cit.passage and (in_window or self.cfg.include_out_of_window):
            self.report.passages_attempted += 1
            p = self._passage(cit)
            if p and p.text:
                self.report.passages_resolved += 1
                text, spans = snippet(p.text, lemma, self.cfg.snippet_chars)
                passage = {"ref": p.ref, "urn": p.urn, "text": text, "highlights": spans, "edition": p.edition}
                resolved_urn = p.urn
        work_title = self.corpus.work_title(cit.textgroup, cit.work) if (self.corpus and cit.textgroup and cit.work) else None
        display_passage = passage["ref"] if passage else ".".join(cit.passage) if cit.passage else (cit.scope or "")
        if ins:
            label = ins.label + (f" ({ins.place})" if ins.place else (f" ({ins.region})" if ins.region else ""))
            display_passage = ""
        elif a:
            label = a.name + (f", {work_title}" if work_title else (f" {cit.title}" if cit.title else ""))
        else:
            label = " ".join(x for x in (cit.author_abbr, cit.title) if x) or "Unattributed"
        if display_passage:
            label += f" {display_passage}"
        return {
            "label": label.strip(),
            "lsjRef": cit.lsj_ref,
            "author": ({"id": a.id, "name": a.name, "abbr": cit.author_abbr or a.primary_abbr, "genre": a.genre} if a
                       else _inscription_author(ins) if ins else None),
            "work": {"urn": cit.work_urn, "title": work_title or cit.title} if (cit.work_urn or cit.title) else None,
            "inscription": ({**ins.to_json(), "aioTitle": aio.get("title") if aio else None} if ins else None),
            "year": year,
            "dialect": dialect,
            "inWindow": in_window,
            "plotted": in_window and dialect in PLOTTED_DIALECTS,
            "quote": cit.quote,
            "quoteGloss": cit.quote_gloss,
            "passage": passage,
            "links": self._links_for(cit, resolved_urn) + self._inscription_links(ins, aio),
        }

    def _passage(self, cit: RawCitation) -> Passage | None:
        key = (cit.textgroup, cit.work, tuple(cit.passage))
        if key in self._passages:
            return self._passages[key]
        try:
            p = self.corpus.resolve(cit.textgroup, cit.work, cit.version, cit.passage)
        except Exception as exc:  # pragma: no cover - keep the build going on odd TEI
            log.debug("resolve failed for %s %s: %s", cit.work_urn, cit.passage, exc)
            p = None
        self._passages[key] = p
        return p

    def prefetch_passages(self, entries: list[Entry]) -> None:
        """Resolve every cited passage one edition at a time, so each TEI file is parsed once."""
        if not self.corpus:
            return
        by_work: dict[tuple[str, str], set[tuple[str, ...]]] = {}
        for e in entries:
            for sense in e.senses:
                for c in sense.citations:
                    if not (c.textgroup and c.work and c.passage):
                        continue
                    year = c.author.year if c.author else None
                    if self.cfg.include_out_of_window or self.cfg.in_window(year):
                        by_work.setdefault((c.textgroup, c.work), set()).add(tuple(c.passage))
        total = sum(len(v) for v in by_work.values())
        log.info("resolving %d passages in %d works", total, len(by_work))
        done = 0
        for i, ((tg, wk), passages) in enumerate(sorted(by_work.items())):
            for pas in sorted(passages):
                try:
                    p = self.corpus.resolve(tg, wk, None, list(pas))
                except Exception as exc:  # pragma: no cover
                    log.debug("resolve failed for %s.%s %s: %s", tg, wk, pas, exc)
                    p = None
                if p and len(p.text) > PASSAGE_TEXT_LIMIT:
                    p.text = p.text[:PASSAGE_TEXT_LIMIT]
                self._passages[(tg, wk, pas)] = p
            self.corpus.drop(tg, wk)
            done += len(passages)
            if i % 100 == 0:
                log.info("  %d/%d works, %d/%d passages", i, len(by_work), done, total)

    def _aio_record(self, ins: InscriptionInfo) -> dict | None:
        key = lookup_key(ins)
        return self._aio.get(key) if key else None

    def _inscription_links(self, ins: InscriptionInfo | None, aio: dict | None) -> list[dict]:
        if not ins or not aio or "aio" not in self.cfg.links:
            return []
        code, _, number = (aio.get("via") or lookup_key(ins) or "/").partition("/")
        url = aio.get("url") or self.cfg.links["aio"].format(code=code, number=number)
        return [{"kind": "aio", "label": "Attic Inscriptions Online", "url": url, "embeddable": False}]

    @staticmethod
    def _select(cits: list[dict], limit: int) -> list[dict]:
        """Earliest first, preferring one citation per author before repeats."""
        ordered = sorted(cits, key=lambda c: (c["year"] is None, c["year"] if c["year"] is not None else 0))
        first_per_author, rest, seen = [], [], set()
        for c in ordered:
            aid = c["author"]["id"] if c["author"] else c["label"]
            (rest if aid in seen else first_per_author).append(c)
            seen.add(aid)
        chosen = (first_per_author + rest)[:limit]
        return sorted(chosen, key=lambda c: (c["year"] is None, c["year"] if c["year"] is not None else 0))

    # -- senses and words -------------------------------------------------------

    def _sense(self, sense: Sense, lemma: str) -> dict:
        cits = [self._citation(c, lemma) for c in sense.citations]
        self.report.citations += len(cits)
        for c in cits:
            if c["author"] is None and c["lsjRef"]:
                self.report.unknown_authors[c["lsjRef"].split(" ")[0]] += 1
            if c["inscription"]:
                self.report.inscriptions += 1
                self.report.inscriptions_plotted += c["plotted"]
        in_window = [c for c in cits if c["inWindow"]]
        plotted = [c for c in in_window if c["plotted"]]
        self.report.dated_in_window += len(in_window)
        first = min(plotted, key=lambda c: c["year"]) if plotted else None
        text = sense.text
        if len(text) > self.cfg.lsj_text_chars:
            cut = text.rfind(" ", 0, self.cfg.lsj_text_chars)
            text = text[: cut if cut > 0 else self.cfg.lsj_text_chars].rstrip(",;: ") + " …"
        definition = ", ".join(sense.glosses[:3]) if sense.glosses else _first_clause(sense.text)
        return {
            "id": sense.id,
            "n": ".".join(sense.path),
            "level": len(sense.path),
            "definition": definition,
            "glosses": sense.glosses,
            "lsjText": text,
            "firstAttested": {"year": first["year"], "authorId": first["author"]["id"], "dialect": first["dialect"],
                              "author": first["author"]} if first else None,
            "attestations": sorted({(c["year"], c["dialect"], c["author"]["id"]) for c in plotted}),
            "citationCount": len(cits),
            "citations": self._select(cits if self.cfg.include_out_of_window else in_window, self.cfg.max_citations_per_sense),
        }

    def word(self, entry: Entry) -> dict:
        lemma = entry.lemma
        senses = [self._sense(s, lemma) for s in entry.senses]
        for s in senses:
            s["attestations"] = [{"year": y, "dialect": d, "authorId": a} for y, d, a in s["attestations"]]
        self.report.senses += len(senses)

        # Timeline events: the moments where senses are first attested in the window.
        events: dict[tuple[int, str], dict] = {}
        for s in senses:
            fa = s["firstAttested"]
            if not fa:
                continue
            key = (fa["year"], fa["authorId"])
            ev = events.get(key)
            if ev is None:
                author = fa.pop("author")
                ev = events[key] = {
                    "id": f"{fa['authorId']}{fa['year']}".replace("-", "m"),
                    "year": fa["year"], "dialect": fa["dialect"],
                    "author": {"id": author["id"], "name": author["name"], "genre": author["genre"]},
                    "senseIds": [],
                }
            else:
                fa.pop("author", None)
            ev["senseIds"].append(s["id"])
        timeline = sorted(events.values(), key=lambda e: (e["year"], e["author"]["name"]))

        dialect_counts = Counter(a["dialect"] for s in senses for a in s["attestations"])
        glossed = [s for s in senses if s["glosses"]]
        top = [s for s in glossed if s["level"] == 1] or glossed
        summary = "; ".join(s["glosses"][0] for s in top[:4])
        slug = self._slugs.get(id(entry)) or slugify(lemma, entry.homograph)
        aliases = sorted(set(self._aliases.get((entry.lemma, entry.homograph), [])))
        L = self.cfg.links
        links = []
        if "perseus_lsj" in L:
            links.append({"kind": "lsj", "label": "LSJ at Perseus", "url": L["perseus_lsj"].format(lsj_key=quote(entry.key, safe="/()="))})
        if "logeion" in L:
            links.append({"kind": "logeion", "label": "Logeion", "url": L["logeion"].format(lemma=quote(lemma))})
        links.append({"kind": "wiktionary", "label": "Wiktionary", "url": f"https://en.wiktionary.org/wiki/{quote(lemma)}#Ancient_Greek"})
        return {
            "schema": SCHEMA_VERSION,
            "id": slug,
            "lemma": lemma,
            "homograph": entry.homograph,
            "lsjKey": entry.key,
            "lsjId": entry.entry_id,
            "translit": transliterate(lemma),
            "searchKey": search_key(lemma),
            "aliases": [{"form": a, "key": search_key(a)} for a in aliases],
            "summary": summary,
            "head": entry.head_text[:300],
            "links": links,
            "window": {"start": self.cfg.start_year, "end": self.cfg.end_year},
            "dialectCounts": dict(dialect_counts),
            "timeline": timeline,
            "senses": senses,
        }

    # -- whole build -----------------------------------------------------------

    def run(self) -> BuildReport:
        cfg = self.cfg
        wanted = read_wordlist(cfg.wordlist) if cfg.wordlist else None
        log.info("parsing LSJ (%s)", "all entries" if wanted is None else f"{len(wanted)} words")
        loaded = load_entries(cfg.lsj_dir, self.registry, wanted, self.inscriptions)
        entries = loaded.entries
        self.report.unknown_authors.update(loaded.unknown_authors)
        if wanted is not None:
            got = {(e.lemma, e.homograph) for e in entries} | {(a, None) for al in loaded.aliases.values() for a in al}
            for l, h in wanted:
                if (l, h) not in got and not (h is None and any(g[0] == l for g in got)):
                    homs = [x for x in loaded.homographs.get(l, []) if x]
                    hint = f" (LSJ has homographs {', '.join(map(str, homs))}: write e.g. \"{l} {homs[0]}\")" if homs else ""
                    self.report.missing_words.append(l + hint)

        self._slugs = unique_slugs(entries)
        self._aliases = loaded.aliases
        self.prefetch_passages(entries)

        out = cfg.output_dir
        (out / "words").mkdir(parents=True, exist_ok=True)
        for old in (out / "words").glob("*.json"):
            old.unlink()
        index_dir = out / "index"
        index_dir.mkdir(parents=True, exist_ok=True)
        for old in index_dir.glob("*.json"):
            old.unlink()
        (out / "index.json").unlink(missing_ok=True)  # pre-0.2 single-file index

        shards: dict[str, list[dict]] = {}
        for n, entry in enumerate(entries, 1):
            data = self.word(entry)
            self.report.words += 1
            _write_json(out / "words" / f"{data['id']}.json", data)
            row = {
                "id": data["id"], "lemma": data["lemma"], "homograph": data["homograph"], "translit": data["translit"],
                "key": data["searchKey"], "summary": data["summary"][:SUMMARY_LIMIT],
                "earliest": min((e["year"] for e in data["timeline"]), default=None),
            }
            shards.setdefault(shard_name(row["key"]), []).append(row)
            for alias in {a["key"] for a in data["aliases"]} - {row["key"]}:
                shards.setdefault(shard_name(alias), []).append({**row, "key": alias, "via": [a["form"] for a in data["aliases"] if a["key"] == alias][0]})
            if n % 10000 == 0 or len(entries) < 100:
                log.info("%d/%d words written (%s)", n, len(entries), data["lemma"])
        for name, rows in shards.items():
            rows.sort(key=lambda w: (w["key"], w["homograph"] or 0))
            _write_json(index_dir / f"{name}.json", {"schema": SCHEMA_VERSION, "words": rows})

        dialects = {k: v for k, v in self.registry.dialects.items()}
        authors = [{"id": a.id, "name": a.name, "year": a.year, "dialect": a.dialect, "genre": a.genre} for a in self.registry.authors]
        _write_json(out / "manifest.json", {
            "schema": SCHEMA_VERSION,
            "builtAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "appVersion": _app_version(cfg.base_dir),
            "window": {"start": cfg.start_year, "end": cfg.end_year},
            "index": {"shards": sorted(shards), "words": self.report.words},
            "dialects": dialects,
            "authors": authors,
            "sources": {
                "lsj": {"repo": cfg.lsj.repo, "commit": source_commit(cfg.cache_dir / "lexica"), "license": LICENSES["lsj"]},
                "corpus": {"repo": cfg.corpus.repo, "commit": source_commit(cfg.cache_dir / "canonical-greekLit"), "license": LICENSES["corpus"]},
            },
            "stats": {
                "words": self.report.words, "senses": self.report.senses, "citations": self.report.citations,
                "citationsInWindow": self.report.dated_in_window,
                "inscriptions": self.report.inscriptions, "inscriptionsPlotted": self.report.inscriptions_plotted,
                "passagesResolved": self.report.passages_resolved, "passagesAttempted": self.report.passages_attempted,
            },
        })
        return self.report


def unique_slugs(entries: list[Entry]) -> dict[int, str]:
    """URL slugs that are unique across the build: homograph numbers first, then -2, -3…"""
    base = Counter(slugify(e.lemma) or e.entry_id.lower() for e in entries)
    slugs: dict[int, str] = {}
    used: set[str] = set()
    for e in entries:
        b = slugify(e.lemma) or e.entry_id.lower()
        slug = slugify(e.lemma, e.homograph) if (base[b] > 1 and e.homograph) else b
        candidate, k = slug, 2
        while candidate in used:
            candidate, k = f"{slug}-{k}", k + 1
        used.add(candidate)
        slugs[id(e)] = candidate
    return slugs


def _inscription_author(ins: InscriptionInfo) -> dict:
    """Inscriptions stand in for an author on the timeline, grouped by find-place or region."""
    where = ins.place or ins.region or ins.corpus
    return {"id": "inscr-" + re.sub(r"[^a-z0-9]+", "-", where.lower()).strip("-"),
            "name": f"Inscription, {where}", "abbr": ins.corpus, "genre": "inscription"}


def _first_clause(text: str) -> str:
    m = re.match(r"^(.{0,120}?)[;:(]", text)
    return (m.group(1) if m else text[:120]).strip(" ,")


def _app_version(base: Path) -> str | None:
    for parent in (base, *base.parents):
        pkg = parent / "package.json"
        if pkg.exists():
            return json.loads(pkg.read_text(encoding="utf-8")).get("version")
    return None


def _write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
