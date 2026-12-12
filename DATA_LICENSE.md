# Data license

The JSON files in `web/public/data/` (and any data the pipeline produces) are adapted from:

- **A Greek-English Lexicon** (Liddell, Scott, Jones), machine-readable text from the Perseus Digital Library,
  <https://github.com/PerseusDL/lexica>, licensed CC BY-SA 3.0.
- **canonical-greekLit**, TEI XML Greek texts from the Perseus Digital Library,
  <https://github.com/PerseusDL/canonical-greekLit>, licensed CC BY-SA 4.0.
- **Attic Inscriptions Online**, titles, links and dates of Attic inscriptions,
  <https://www.atticinscriptions.com>, licensed CC BY-SA 3.0.
- **Inscriptiones Graecae, IG-Konkordanz**, Berlin-Brandenburgische Akademie der Wissenschaften, used to map
  IG I² numbers to IG I³, <https://telota.bbaw.de/ig/konkordanz>, licensed CC BY 4.0.

Text provided by the Perseus Digital Library, with funding from the National Endowment for the Humanities.
<http://www.perseus.tufts.edu/>

The derived data is distributed under the **Creative Commons Attribution-ShareAlike 4.0 International License**
(<https://creativecommons.org/licenses/by-sa/4.0/>), which is compatible with all of these sources. Every build records
the exact source commits in `manifest.json`.

Perseus asks that corrections to its texts be offered back to it: open an issue or pull request on the relevant
PerseusDL repository.

The author dates and dialect assignments in `pipeline/config/authors.yaml` are the project's own and are
distributed under the same terms.

The application code is separately licensed under the Apache License 2.0 (see `LICENSE`).
