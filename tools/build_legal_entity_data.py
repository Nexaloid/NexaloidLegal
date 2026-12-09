#!/usr/bin/env python3
"""Turn the CAIL2018 judgment facts into a legal entity dataset.

The corpus is the public 2018 "法研杯" criminal-judgment set: each row carries a `fact`
paragraph and metadata (defendant names, charges, statutes, fine). The facts are real
court text, but the only spans the metadata gives directly are names and article numbers;
everything else is recovered with conservative rules.

This is an **internal research** dataset: the corpus is not redistributed, and the
resulting model ships as an internal-use artifact, the way the finance entity model does.
The labels are weak (rule-derived), so the gate thresholds are pilot thresholds, not a
claim of human-annotated quality.

    $env:NEXALOID_CAIL_DIR = "G:/WordHub/MNBVC/20221224/baidu.20221224.6.法律文书"
    python tools/build_legal_entity_data.py --limit 8000
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "tasks" / "entity_legal"
SOURCE_NAME = "CAIL2018 criminal judgments (official release, exercise_contest/data_test.json)"
SOURCE_LICENSE = "public court judgments; CAIL2018 repository is MIT, cite the CAIL2018 papers"

# The generic trainer's schema: dates and amounts are rule territory, not learned entities.
ENTITY_TYPES = ("PER", "LOC", "ORG", "LAW")
TYPE_PRIORITY = {"LAW": 0, "PER": 1, "ORG": 2, "LOC": 3}

SENTENCE_RE = re.compile(r"[^。！？；\n]+[。！？；]?")
LAW_RE = re.compile(
    r"《[^》]{1,40}》第[一二三四五六七八九十百千零〇0-9]+条(?:第[一二三四五六七八九十百]+款)?"
    r"|第[一二三四五六七八九十百千零〇0-9]+条(?:第[一二三四五六七八九十百]+款)?"
)
PERSON_RE = re.compile(
    r"(?:被告人|被害人|罪犯|嫌疑人|上诉人|原审被告人|附带民事诉讼原告人|证人)"
    r"([\u4e00-\u9fa5]{1,2}某(?:某)?)"
)
ORG_RE = re.compile(
    r"[\u4e00-\u9fa5A-Za-z0-9]{2,12}"
    r"(?:股份有限公司|有限责任公司|有限公司|公司|卫生院|医院|人民法院|人民检察院|"
    r"公安局|派出所|分局|学校|大学|委员会|银行|信用社|事务所|鉴定中心)"
)
LOC_RE = re.compile(r"[\u4e00-\u9fa5]{2,8}(?:省|市|县|区|镇|乡|村)")
LOC_STOP = {"本市", "该市", "当地", "现场", "上述", "某市", "某县", "某区", "某镇", "某村"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def split_sentences(text: str) -> list[tuple[str, int]]:
    """Sentence text and its offset in the fact paragraph."""
    sentences = []
    for match in SENTENCE_RE.finditer(text):
        raw = match.group(0)
        stripped = raw.strip()
        if len(stripped) < 6:
            continue
        offset = match.start() + raw.index(stripped[0])
        sentences.append((stripped, offset))
    return sentences


def find_all(pattern: re.Pattern[str], text: str) -> list[tuple[int, int]]:
    return [(match.start(), match.end()) for match in pattern.finditer(text)]


def person_spans(text: str, names: list[str]) -> list[tuple[int, int]]:
    spans = set()
    for match in PERSON_RE.finditer(text):
        spans.add((match.start(1), match.end(1)))
    for name in names:
        if not name or len(name) > 4:
            continue
        start = text.find(name)
        while start != -1:
            spans.add((start, start + len(name)))
            start = text.find(name, start + 1)
    return sorted(spans)


def org_spans(text: str) -> list[tuple[int, int]]:
    spans = []
    for start, end in find_all(ORG_RE, text):
        # A rule match that starts inside a longer Chinese word is usually a fragment.
        if start > 0 and "\u4e00" <= text[start - 1] <= "\u9fff":
            prefix = text[max(0, start - 2):start]
            if not any(char in "在到于从对与和及被将把向为" for char in prefix):
                continue
        spans.append((start, end))
    return spans


def loc_spans(text: str) -> list[tuple[int, int]]:
    spans = []
    for start, end in find_all(LOC_RE, text):
        surface = text[start:end]
        if surface in LOC_STOP:
            continue
        if start > 0 and "\u4e00" <= text[start - 1] <= "\u9fff" and text[start - 1] not in "在到于从对与和及被将把向为赴至":
            continue
        spans.append((start, end))
    return spans


def resolve(spans: list[tuple[int, int, str]]) -> list[list[int | str]]:
    """Longest non-overlapping span at each start, then drop anything that overlaps it."""
    ordered = sorted(spans, key=lambda item: (item[0], -(item[1] - item[0]), TYPE_PRIORITY[item[2]]))
    kept: list[tuple[int, int, str]] = []
    cursor = 0
    for start, end, kind in ordered:
        if start < cursor:
            continue
        kept.append((start, end, kind))
        cursor = end
    return [[start, end, kind] for start, end, kind in kept]


def label_sentence(text: str, names: list[str]) -> list[list[int | str]]:
    spans: list[tuple[int, int, str]] = []
    for start, end in find_all(LAW_RE, text):
        spans.append((start, end, "LAW"))
    for start, end in person_spans(text, names):
        spans.append((start, end, "PER"))
    for start, end in org_spans(text):
        spans.append((start, end, "ORG"))
    for start, end in loc_spans(text):
        spans.append((start, end, "LOC"))
    return resolve(spans)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--source",
        type=Path,
        default=Path(os.environ["NEXALOID_CAIL_DIR"]) / "data_test.json"
        if os.environ.get("NEXALOID_CAIL_DIR")
        else None,
        help="data_test.json from the CAIL corpus (or set NEXALOID_CAIL_DIR)",
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--limit", type=int, default=8000, help="documents to read, 0 means all")
    parser.add_argument("--train-percent", type=int, default=80)
    parser.add_argument("--dev-percent", type=int, default=10)
    args = parser.parse_args()
    if args.source is None or not args.source.is_file():
        raise SystemExit("pass --source or set NEXALOID_CAIL_DIR to the CAIL corpus directory")

    splits: dict[str, list[dict]] = {"train": [], "dev": [], "test": []}
    type_counts: Counter[str] = Counter()
    sentence_count = 0
    docs = 0
    with args.source.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            if args.limit and docs >= args.limit:
                break
            row = json.loads(line)
            fact = row.get("fact")
            if not isinstance(fact, str) or len(fact) < 20:
                continue
            docs += 1
            meta = row.get("meta") or {}
            names = [str(name) for name in meta.get("criminals") or []]
            bucket = int(hashlib.sha256(f"doc{docs}".encode()).hexdigest(), 16) % 100
            split = (
                "train"
                if bucket < args.train_percent
                else "dev"
                if bucket < args.train_percent + args.dev_percent
                else "test"
            )
            for text, _offset in split_sentences(fact):
                spans = label_sentence(text, names)
                if not spans:
                    continue
                sentence_count += 1
                for _start, _end, kind in spans:
                    type_counts[kind] += 1
                splits[split].append({"group_id": f"doc{docs}", "text": text, "spans": spans})

    if not splits["train"]:
        raise SystemExit("no labelled sentences were produced")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in splits.items():
        with (args.out_dir / f"{split}.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    # The frozen holdout is the test split, so the gate and the trainer cannot disagree.
    (args.out_dir / "holdout_frozen.jsonl").write_text(
        (args.out_dir / "test.jsonl").read_text(encoding="utf-8"), encoding="utf-8"
    )

    manifest = {
        "task": "legal entity boundary (weak labels)",
        "source": SOURCE_NAME,
        "license": SOURCE_LICENSE,
        "source_sha256": sha256(args.source),
        "documents": docs,
        "sentences": sentence_count,
        "splits": {name: len(rows) for name, rows in splits.items()},
        "entities": dict(sorted(type_counts.items())),
        "entity_types": list(ENTITY_TYPES),
        "labeling": "rule-derived: defendant names, organisation and place suffixes, statute/article references",
    }
    (args.out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({key: manifest[key] for key in ("documents", "sentences", "splits", "entities")},
                     ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
