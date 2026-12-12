# glamour-pipeline

Builds glamour's static JSON from the Perseus Digital Library's LSJ and canonical-greekLit.

```sh
pip install -e '.[dev]'
glamour-pipeline all      # fetch sources into .cache/ and build into ../web/public/data
glamour-pipeline build    # rebuild from cached sources
glamour-pipeline inscriptions   # look up Attic inscriptions in AIO, then commit data/aio.json
pytest
```

Configuration lives in `config/`. See the project README for details.

`inscriptions` is the only step that calls Attic Inscriptions Online and the BBAW IG concordance. It is incremental:
references already in `data/aio.json` are skipped (use `--refresh` to redo them), references AIO doesn't have are
stored as `null`, and references that fail on a network error are left out so the next run retries them. It exits
non-zero if any failed. `all` and the Pages deploy don't run it; they read the committed `data/aio.json`.
