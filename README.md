# NexaloidLegal

Legal-domain vocabulary for [Nexaloid](https://github.com/Nexaloid/Nexaloid): 2,479 Chinese legal
terms with runtime scores, the reviewed tables they come from, and the gate that refuses a release
it cannot verify.

**English** · [中文](README.zh-CN.md)

Nexaloid segments Chinese text with a general-purpose dictionary. Legal text needs more. Terms such
as `诉讼时效`, `取保候审`, `善意取得` and `不正当竞争` either do not exist in the base dictionary or
lose the shortest-path decision to a plausible split. This repository keeps those terms, gives them
scores that make the tokenizer prefer them, and proves per term that they survive.

## What is here

| Path | Contents |
|---|---|
| `data/releases/domain_dicts/legal.tsv` | the dictionary: `word`, `score`, `pos` — 2,479 terms |
| `data/reviewed/` | the tables a reviewer owns: core terms, stop list, score floors, term baseline |
| `data/regression/legal_cases.tsv` | 16 real legal sentences pinned to their expected segmentation |
| `tools/` | dictionary build, release gate, bundle packaging |
| `domainkit/` | vendored domain release/validation tooling |

## Use it

Load the dictionary next to the base one:

```python
from nexaloid import Tokenizer

tokenizer = Tokenizer()
tokenizer.load_userdict("data/releases/domain_dicts/legal.tsv")

text = "人民法院依法查封、扣押被执行人财产。"
print(" ".join(token.text for token in tokenizer.tokenize(text)))
# 人民法院 依法 查封 、 扣押 被执行人 财产 。
```

Scores are log frequencies normalised inside the domain, so the file behaves as one coherent
dictionary rather than a pile of unrelated overrides. The format is the same three-column TSV the
core accepts everywhere else, with a commented header; the core also loads a dedicated domain trie
through `NxConfig.domain_dict_path`.

## What makes a term eligible

A term has to earn its place, in this order:

1. **Quality** — 2 to 12 characters, no spaces, no URLs, no bare numbers, not an organisation name.
2. **Domain** — it carries a legal anchor (`合同`, `诉讼`, `担保`, `取保`, …) or it is a statute
   title (`条例`, `细则`, `办法`, `规定`).
3. **Shape** — paper titles (`…研究`, `…手册`), institutions, law firms, local statutes and sentence
   fragments are rejected: they are topics *about* law, not words *in* law.
4. **Increment** — a term the base dictionary already segments contributes nothing and is dropped.
5. **Composition** — `产权登记证` next to `产权登记` is the same word plus one character, so the
   longer form goes.

Of 9,895 seed candidates, 2,340 survive these rules and 7,538 are rejected with a recorded reason.
A further 139 core terms are curated by hand, which is where the dictionary gets vocabulary the
seed list never had.

## The release gate

Four assertions, all of which must hold before a release:

| Assertion | Why |
|---|---|
| **Term set is frozen** — count and SHA-256 against `legal_baseline.json` | a dictionary change cannot land unreviewed |
| **Every term is one token** — Accurate and Search, at its own span | a scored term that never wins is decoration |
| **No base-dictionary regressions** | the domain dictionary must not break what already worked |
| **Corpus regression** — 16 sentences byte-identical | fixing one term must not damage another |

A term that splits into whole words (`专利侵权` + `行为`) is reported as *compositional* and does not
fail: the information is still there. A term that splits into single characters (`使用` + `权`) is a
hard failure, because that is real information loss.

Current state: 2,479 terms, 0 hard failures, 0 regressions, 16/16 corpus cases.

## Build and verify

```powershell
# The seed list is not vendored: point at a THUOCL checkout (see Sources).
$env:NEXALOID_THUOCL_DIR = "<path>/THUOCL/data"

python tools/build_legal_dict.py --base-dict <path>/Nexaloid/data/dict/nexaloid.tsv
python tools/check_legal_release.py --nexaloid-dir <path>/Nexaloid
python tools/validate_repo.py
```

The build is deterministic: the same inputs produce byte-identical output.

When the gate reports a hard failure, calibrate the score floor rather than editing the
dictionary by hand:

```powershell
python tools/check_legal_release.py --write-score-floors data/reviewed/legal_score_floors.tsv
python tools/build_legal_dict.py --base-dict <path>/Nexaloid/data/dict/nexaloid.tsv
```

CI checks what it can without the seed list or a core checkout: the committed dictionary must
still match its reviewed baseline (`--baseline-only`).

## Layout

```text
data/reviewed/      reviewed tables, score floors, term baseline
data/releases/      dictionary output (legal.tsv tracked, derivatives rebuilt)
data/regression/    sentence-level segmentation regression
tools/              build, gate, bundle packaging
domainkit/          vendored domain release tooling
domain.json         domain release configuration
releases/           published domain release bundles (v2026.12.10)
docs/               release process
```

## Sources and licensing

- Seed word list: [THUOCL](https://github.com/thunlp/THUOCL) `THUOCL_law` — MIT.
- Statute titles and legal terms: official legal documents are not subject to copyright.
- Reviewed tables, tooling and this repository: Apache-2.0, see `LICENSE` and `NOTICE.md`.

No input with an unclear licence is part of this dictionary, which is why it can be distributed
as-is.

## Status

The dictionary and the entity bundle `v2026.12.10` are the shipped deliverables.
`tools/build_legal_entity_data.py` derives weak spans (defendants, places, organisations,
statute references) from the **official CAIL2018 release** (`exercise_contest/data_test.json`,
8,000 judgments), the generic BMES trainer produces a perceptron, and
`tools/check_legal_entity_quality.py` gates it. Measured on the frozen holdout: decoder
P 0.756 / R 0.719 / F1 0.737; runtime through the entity plugin at margin 35:
P 0.718 / R 0.454 / F1 0.557.

The earlier internal-corpus pilot scored slightly higher (decoder F1 0.764, runtime 0.584),
but its corpus could not be redistributed. The official release is MIT-licensed at the
repository level and its facts come from public court judgments, so it can ship with the
citation in `NOTICE.md`. The labels are still rule-derived and not human-reviewed: the
bundle is a weak-label release, and its README says so.
