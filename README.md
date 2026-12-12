# glamour

Trace how the meanings of an Ancient Greek word appear and shift from Homer to the end of the Classical period.

Type a word in polytonic Greek (`λόγος`), unaccented Greek (`λογος`) or Latin letters (`logos`, or the stem `log-`).
glamour lays the word's senses out on a timeline (c. 900–320 BC) with one lane per literary dialect (Epic, Ionic,
Aeolic, Doric, Attic). Each point marks the author in whom a sense first appears. Select a point for cards
showing each new sense, its definition from Liddell–Scott–Jones, and the passages that attest it. Each passage
links to the Scaife Viewer and the Perseus Hopper and can be opened in a side panel.

The app is a static TypeScript front end. Its data comes from a Python pipeline that ingests open data from the
Perseus Digital Library.

## How it works

```
PerseusDL/lexica (LSJ TEI)  ──┐
PerseusDL/canonical-greekLit ─┼─►  pipeline/  ──►  web/public/data/*.json  ──►  web/ (Vite + TS)
config/authors.yaml (dates,  ─┘    (Python)        index, manifest, words/
dialects)
```

1. **Senses.** LSJ entries are split into numbered senses (I, I.2, II.b…), each with LSJ's short English glosses.
2. **Citations.** LSJ citations are resolved to authors, including the elided forms LSJ uses (`Id.`, `ib.`, bare
   passage numbers such as `3.142, 143`), and to CTS URNs where LSJ provides them.
3. **Dates and dialects.** Each author is placed by a conventional floruit and their literary dialect from
   [`pipeline/config/authors.yaml`](pipeline/config/authors.yaml). Pindar's choral lyric counts as Doric, for
   example, and the Hippocratic corpus as Ionic.
4. **Timeline.** A sense's position is its earliest dated citation inside the corpus window (default 900–320 BC).
   Senses first cited later, or only in undated sources (inscriptions, papyri, lexicographers), are listed
   separately below the timeline.
5. **Passages.** Each CTS citation is resolved against the canonical-greekLit TEI using that edition's own
   `cRefPattern` declarations, so new texts need no special handling. The passage text is stored with the word's
   inflected forms highlighted, and the Scaife link points at the canonical reference (for Plato, Stephanus
   `774b` becomes `Laws 6.774`).

This is LSJ's evidence, not a corpus-wide semantic analysis. "First attested" means "earliest passage LSJ
cites for this sense", which is usually but not always the earliest occurrence.

## Quick start

Requirements: Node 20+, Python 3.10+, git.

```sh
npm install
npm run dev            # serves web/ with the committed 26-word sample at http://localhost:5173
```

The deployed site carries all of LSJ (about 109,000 entries). The GitHub Pages workflow builds it with
`glamour-pipeline all --all`. The repository only holds the sample, because the full data comes to about
500 MB in roughly 109,000 files.

Rebuild the data (clones about 650 MB of Perseus XML into `pipeline/.cache` the first time):

```sh
cd pipeline
pip install -e '.[dev]'
glamour-pipeline all             # fetch sources + build JSON into web/public/data
glamour-pipeline build           # rebuild only, using the cached sources
glamour-pipeline inscriptions    # look up new Attic inscription citations in AIO (writes pipeline/data/aio.json)
glamour-pipeline build --end-year -300 --wordlist my-words.txt
glamour-pipeline build --all --output /tmp/glamour-data   # full LSJ, about 3 minutes; copy into dist/data to try it
pytest
```

Other scripts: `npm test` (Vitest), `npm run typecheck`, `npm run build` (static site in `dist/`).

## Configuration

[`pipeline/config/pipeline.yaml`](pipeline/config/pipeline.yaml) controls:

| Setting | Default | |
|---|---|---|
| `corpus_window` | `-900` to `-320` | Years (negative = BC) for the timeline |
| `sources.*.ref` | `master` | Pin to a commit SHA for reproducible data |
| `wordlist` | `wordlist.txt` | Lemmas to ingest. Use `λόγος 2` for a homograph, or a single `*` for all of LSJ |
| `build.max_citations_per_sense` | `12` | Earliest first, one per author before repeats |
| `build.include_out_of_window` | `true` | Keep later citations, shown collapsed on the cards |
| `links` | Scaife, Perseus, Logeion | URL templates for outbound links |

To date more authors, add them to `authors.yaml`. The build prints the most frequent unresolved abbreviations.

## Data files

`web/public/data/` holds:

- `index/<xx>.json`: the search index, split by the first two letters of the search key (`lo.json` holds
  λογ…, `qe.json` holds θε…), so a search fetches one small file. Cross-referenced forms such as νοῦς → νόος get
  their own rows.
- `manifest.json`: build time, source commits, licenses, dialects, author registry, stats
- `words/<slug>.json`: one word with its senses, citations, resolved passages, links and timeline events

The schema is typed in [`web/src/types.ts`](web/src/types.ts). Fetching goes through
[`web/src/data.ts`](web/src/data.ts), so a later API can replace the static files without changes to the UI.

Search keys fold accents, breathings, η/ε, ω/ο and final sigma, and map Latin transliterations (ph, th, ch/kh,
ps, rh, y/u, c/k) to Greek. The rules live in `pipeline/glamour_pipeline/greek.py` and `web/src/greek.ts`. Both
are tested against [`shared/search-key-cases.json`](shared/search-key-cases.json).

## Deployment

`.github/workflows/pages.yml` builds the data and the site and publishes to GitHub Pages on every push to
`main`. To turn it on, set Settings → Pages → Source to "GitHub Actions". The version shown in the bottom-right
corner is `major.minor` from `package.json`.

## Known limitations (v0.1)

- **Coverage.** All LSJ main entries are built. About 48% of LSJ's citations fall in the 900–320 BC window, and 63%
  of citations with a text reference resolve to passage text. Citations by authors not in `authors.yaml` are
  kept but undated. The build lists the most frequent ones.
- **Dates are per author, not per work.** Homer's *Odyssey* has an override (c. 725 BC). Other works by the same
  author share one date.
- **Inscriptions are dated only where LSJ dates them.** LSJ's split references (`IG 12` `(5)` `.653`) are joined
  and its old volume numbers converted (`IG 22` is IG II², `IG 12.374` is IG I² 374). Its find-place and date
  notes, e.g. "(Syros, i B.C.)", place inscriptions by dialect and century using
  [`pipeline/config/inscriptions.yaml`](pipeline/config/inscriptions.yaml). Attic inscriptions are looked up in
  [Attic Inscriptions Online](https://www.atticinscriptions.com) (CC BY-SA 3.0) by `glamour-pipeline inscriptions`,
  which writes `pipeline/data/aio.json`; the build then links each one to AIO and, where LSJ gives no date, takes
  the year from AIO. AIO's API has no date field, so only records whose title names a year ("Decrees for
  Mytilene, 369-367 BC") are dated this way. AIO does not accept IG I² numbers, so LSJ's IG I² citations are
  mapped to IG I³ through the [IG concordance](https://telota.bbaw.de/ig/konkordanz) of the Berlin-Brandenburg
  Academy (CC BY 4.0), cached in `pipeline/data/ig_concordance.json`, with gaps filled by hand under
  `ig_i2_to_i3` in `inscriptions.yaml`. Papyri are kept but not plotted.
- **Bekker and Stephanus edge cases.** Aristotle's Bekker references (`EN 1106a15`) don't map onto the Perseus
  book/chapter scheme, so those citations get a work-level Scaife link without passage text. About 75% of
  citations resolve to passage text.
- **LSJ quirks.** A few citations depend on LSJ's prose ("first in Pindar") rather than its markup, and a little
  Beta Code survives in untagged LSJ text.
- **Embedding.** The side panel embeds the Scaife Viewer in an iframe. If Scaife refuses framing, the panel
  still shows the passage and links that open it in a new tab.

## Roadmap

- Lemmatized corpus counts (Morpheus or the Perseus treebanks) to show frequency per author and period, not
  only LSJ's selection
- Search over every LSJ headword, with inflected forms resolved to their lemma
- Per-work dates and an epigraphic date source
- A JSON API alongside the static build

## Licenses

- **Code:** Apache License 2.0 ([LICENSE](LICENSE)).
- **Data:** the generated JSON in `web/public/data/` is derived from Perseus Digital Library texts and is
  distributed under **CC BY-SA** (see [DATA_LICENSE.md](DATA_LICENSE.md)). Corrections to the source texts
  should be offered back to Perseus.
- **Fonts:** GFS Didot and Noto Serif, SIL Open Font License, bundled through Fontsource.

Text provided by the Perseus Digital Library, with funding from the National Endowment for the Humanities.
Data from <https://github.com/PerseusDL/lexica> and <https://github.com/PerseusDL/canonical-greekLit>.
<http://www.perseus.tufts.edu/>
