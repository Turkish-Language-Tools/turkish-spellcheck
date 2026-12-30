# Turkish Spellcheck

Turkish Hunspell spellcheck dictionary (`tr_TR.aff`, `tr_TR.dic`) built deterministically on top of [`tdd-ai/hunspell-tr`](https://github.com/tdd-ai/hunspell-tr), with TDK 2023+ alignment, circumflex support, acronyms, apostrophe suffixes, typo guards, and supplementary Zemberek lexicons.

## Layout

```text
.
├── tr_TR.aff                # Built Hunspell affix file
├── tr_TR.dic                # Built Hunspell dictionary file
├── README_tr_TR.txt         # Dictionary credits & license notice
├── data/                    # Curated word banks, REP/TDK sync rules, proper nouns
├── tools/                   # Deterministic builder, tests, benchmark, Zemberek importer
├── upstream/hunspell-tr/    # Unmodified tdd-ai/hunspell-tr snapshot
├── Makefile
└── LICENSE.md               # MPL-2.0
```

## Build & Test

```sh
make build   # Rebuild tr_TR.aff and tr_TR.dic from upstream/hunspell-tr + data/
make test    # Run structural and linguistic regression tests
make bench   # Audit dictionaries and run trspell-10 benchmark (if hunspell CLI is installed)
```

> **Note:** `data/tdk_sync.tsv` is the canonical single source of truth for post-2023 TDK forms shared with `turkish-thesaurus`. Keep both repositories in sync whenever updating TDK entries.

### Institutions

`data/tr_institutions.tsv` lists Turkish public bodies, courts, universities, state companies, municipal utilities, development agencies, professional chambers, unions, parties, federations, media and associations (including Northern Cyprus) with their abbreviations. Closed or renamed bodies are marked `former`. To add one, add a line and run `make test`; the builder puts the words of the name and the abbreviations in the dictionary.

## Reporting problems

Please report problems in the [extension repository](https://github.com/Turkish-Language-Tools/libreoffice-turkish-extension/issues/new/choose), which collects reports for all components.

## Licensing

- Place and language names (`data/tr_places.tsv`): Unicode CLDR `tr` locale (**Unicode License v3**, see [data/LICENSE-unicode.txt](data/LICENSE-unicode.txt)), Wikidata labels (**CC0**) and curated additions.
- Institution names and abbreviations (`data/tr_institutions.tsv`): compiled by hand; abbreviations were compared with Turkish Wikipedia articles where one exists.
- This repository, its build scripts, and `tr_TR.aff` / `tr_TR.dic` (derived from `tdd-ai/hunspell-tr`): **Mozilla Public License v2.0 (MPL-2.0)** — see [LICENSE.md](LICENSE.md).
- Supplementary Zemberek word banks (`data/tr_circumflex_zemberek.tsv`, `data/tr_zemberek_core.tsv`, `data/tr_zemberek_proper.txt`) extracted from [`ahmetaa/zemberek-nlp`](https://github.com/ahmetaa/zemberek-nlp): **Apache License 2.0**.
