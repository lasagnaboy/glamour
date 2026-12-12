# Contributing to glamour

Thanks for helping. Useful contributions include:

- **Authors and dates.** Add LSJ abbreviations, floruits and dialects to `pipeline/config/authors.yaml`. The
  build prints the most common unresolved abbreviations.
- **Words.** Add lemmas to `pipeline/config/wordlist.txt` and check how their timelines look.
- **Parsing.** LSJ markup has many edge cases. Add a failing example to `pipeline/tests/` alongside your fix.
- **Corrections to texts or LSJ.** Send these upstream to the PerseusDL repositories. Perseus asks that
  corrections be offered back to it.

Before opening a pull request, run:

```sh
(cd pipeline && pytest)
npm run typecheck && npm test && npm run build
```

When you change the search-key rules, update both `pipeline/glamour_pipeline/greek.py` and `web/src/greek.ts`,
and add cases to `shared/search-key-cases.json`.

Code contributions are licensed under Apache 2.0. Data and `authors.yaml` changes are licensed under CC BY-SA 4.0.
