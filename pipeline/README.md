# glamour-pipeline

Builds glamour's static JSON from the Perseus Digital Library's LSJ and canonical-greekLit.

```sh
pip install -e '.[dev]'
glamour-pipeline all      # fetch sources into .cache/ and build into ../web/public/data
glamour-pipeline build    # rebuild from cached sources
pytest
```

Configuration lives in `config/`. See the project README for details.
