# Sources and licences

`data/releases/domain_dicts/legal.tsv` is generated from the inputs below.

## Seed word list

`THUOCL_law` from [THUOCL](https://github.com/thunlp/THUOCL) (THUNLP). MIT licensed. The list is
not vendored here; the build reads it from a checkout named by `--thuocl-root` or
`NEXALOID_THUOCL_DIR`.

## Statute titles and legal terms

Official legal documents — laws, regulations, judicial interpretations — are not subject to
copyright. This repository includes statute *titles* and short legal *terms*, never long excerpts
of statute text.

## Reviewed tables

| File | Terms |
|---|---|
| `data/reviewed/legal_core_terms.tsv` | Apache-2.0 |
| `data/reviewed/legal_extra_terms.tsv` | Apache-2.0 |
| `data/reviewed/legal_term_stoplist.tsv` | Apache-2.0 |
| `data/reviewed/legal_score_floors.tsv` | Apache-2.0 |
| `data/regression/legal_cases.tsv` | Apache-2.0 |

## What is distributed

The dictionary is derived from the inputs above and carries their terms. If you redistribute the
dictionary, keep this notice with it.
