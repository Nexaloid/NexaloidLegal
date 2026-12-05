"""Build the shipped legal domain dictionary from reviewed sources.

The dictionary answers one question: which legal terms does the base dictionary not
already handle, and what score makes the tokenizer prefer them?

Sources, in precedence order:

- ``data/reviewed/legal_core_terms.tsv`` — curated core vocabulary. Each row carries an
  absolute score, so a reviewer decides the value directly. A word already present in the
  base dictionary keeps the base score, which makes the entry a no-op at runtime and
  purely a statement that the term belongs to this domain.
- ``data/reviewed/legal_extra_terms.tsv`` — optional reviewed corpus additions, same
  format, used when a term is mined from real text rather than a published word list.
- ``THUOCL_law.txt`` — the MIT-licensed seed list. Only terms that pass the quality and
  domain filters *and* are absent from the base dictionary are kept: a word the base
  dictionary already segments contributes nothing, and adding it only muddies the
  provenance of the shipped terms.

Scores for mined terms are a normalised log frequency over the kept set (the same
formulation the finance domain uses), so a term's score is comparable inside the domain.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_THUOCL_ROOT = (
    Path(os.environ["NEXALOID_THUOCL_DIR"]) if os.environ.get("NEXALOID_THUOCL_DIR") else None
)
DEFAULT_BASE_DICT = ROOT.parent / "Nexaloid" / "data" / "dict" / "nexaloid.tsv"
DEFAULT_CORE_TERMS = ROOT / "data" / "reviewed" / "legal_core_terms.tsv"
DEFAULT_EXTRA_TERMS = ROOT / "data" / "reviewed" / "legal_extra_terms.tsv"
DEFAULT_STOPLIST = ROOT / "data" / "reviewed" / "legal_term_stoplist.tsv"
DEFAULT_FLOORS = ROOT / "data" / "reviewed" / "legal_score_floors.tsv"
DEFAULT_OUT = ROOT / "data" / "releases" / "domain_dicts" / "legal.tsv"

MAX_WORD_CHARS = 12

# A candidate must mention one of these to count as legal vocabulary. Anchors are
# deliberately multi-character: a bare "法" would admit 办法/方法/想法, and a bare "权"
# would admit 权限/主权.
LEGAL_ANCHORS = (
    "法律", "法规", "法条", "法院", "法官", "检察", "诉讼", "裁定", "判决", "仲裁",
    "合同", "协议", "条款", "违约", "侵权", "赔偿", "责任", "义务", "权利", "物权",
    "债权", "担保", "抵押", "质押", "留置", "遗嘱", "继承", "婚姻", "离婚", "抚养",
    "收养", "监护", "劳动", "工伤", "租赁", "买卖", "借贷", "借款", "破产", "清算",
    "合伙", "股权", "专利", "商标", "著作权", "知识产权", "不正当竞争", "反垄断",
    "行政", "许可", "复议", "处罚", "罚款", "拘留", "逮捕", "侦查", "罪名", "缓刑",
    "假释", "减刑", "取保", "防卫", "避险", "不可抗力", "缔约", "履约", "撤销",
    "登记", "备案", "起诉", "上诉", "申诉", "抗诉", "被告", "原告", "辩护", "代理",
    "证据", "公证", "保全", "管辖", "时效", "庭审", "举证", "质证", "送达", "立案",
    "撤诉", "调解", "和解", "查封", "扣押", "冻结", "拍卖", "变卖", "抵销", "代位",
    "善意取得", "相邻", "共有", "连带", "追偿", "定金", "违约金", "判决书", "裁定书",
    "起诉状", "答辩", "刑法", "民法", "宪法", "条例", "细则", "司法解释", "立法",
    "执法", "司法", "守法", "违法", "合法", "法庭", "律师", "当事人", "法医", "鉴定",
    "继承权", "居住权", "宅基地", "土地承包", "征收", "征用", "补偿", "抚恤", "社保",
    "保险金", "遗产", "遗赠", "收养关系", "亲权", "探视", "彩礼", "夫妻", "婚前",
)

# Statute titles end this way. 条例/细则/司法解释 are unambiguous; 办法/规定/通则 only
# count for titles of four characters or more, minus the general words listed below.
STATUTE_SUFFIXES = ("条例", "细则", "司法解释", "通则", "法典")
TITLE_SUFFIXES = ("办法", "规定")
GENERIC_LAW_STOP = {
    "办法", "方法", "想法", "看法", "做法", "说法", "语法", "算法", "手法", "合法",
    "违法", "守法", "司法", "立法", "执法", "用法", "法则", "法令", "法例",
}
NON_TERM_SUFFIXES = ("大学", "学院", "日报", "时报", "网站")
META_PHRASES = ("专业术语", "常用词汇", "词汇大全", "名词解释")
# Fragments of sentences that a word list recorded as if they were terms. A tokenizer
# that merges 不履行合同 or 有权委托辩护人 into one token damages ordinary prose.
PHRASE_PREFIXES = (
    "不履行", "不具有", "不承担", "不负", "未履行", "未按期", "有权", "无权",
    "应当", "必须", "可以", "不得", "严禁", "一切",
)
LAW_FIRM_SUFFIX = "律师事务所"
TITLE_MARKERS = (
    "论纲", "手册", "常识", "汇编", "诠释", "辞解", "教程", "问答", "大全", "全书",
    "指南", "范本",
)
CONJUNCTION_MARKERS = ("与", "及")
# A seed list records both "产权登记" and "产权登记证". When the shorter form is itself a
# known term, the longer one is the same word plus a suffix character, and forcing it to
# stay whole damages ordinary prose.
SUFFIX_CHARS = set("权证罪费人局学性法")
PLACE_MARKERS = ("市", "省", "区", "县")
PLACE_PREFIX = re.compile(r"^[\u4e00-\u9fff]{2,4}(市|省|区|县)")
# Institutional and bibliographic names. A word list of legal *topics* collects these,
# but a tokenizer should not learn a paper title or an organisation as one word.
PROPER_NAME_SUFFIXES = (
    "研究", "研究会", "研究所", "研究室", "委员会", "协会", "学会", "中心", "章程",
    "出版社", "编辑部", "网", "课题组",
)
PROPER_NAME_PREFIXES = ("中国", "中华", "全国", "中华人民共和")
PROPER_NAME_MARKERS = ("中华人民共和国",)
ALLOWED_PUNCTUATION = set("·《》()（）-")

# Proves the pipeline end to end: these must survive every filter and reach the output.
REQUIRED_TERMS = {
    "法院", "合同", "诉讼时效", "取保候审", "著作权", "劳动合同", "行政处罚",
    "不正当竞争", "善意取得", "数罪并罚",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_word(raw: str) -> str:
    return unicodedata.normalize("NFKC", raw).strip()


def quality_reason(word: str) -> str | None:
    if len(word) < 2:
        return "too_short"
    if len(word) > MAX_WORD_CHARS:
        return "too_long"
    if any(char.isspace() for char in word):
        return "has_space"
    if word.isdigit():
        return "numeric"
    if re.search(r"https?://|www\.", word, re.IGNORECASE):
        return "url"
    if word.endswith(NON_TERM_SUFFIXES):
        return "non_term_entity"
    if any(phrase in word for phrase in META_PHRASES):
        return "meta_label"
    for char in word:
        if unicodedata.category(char)[0] in {"L", "N"} or char in ALLOWED_PUNCTUATION:
            continue
        return "invalid_character"
    return None


def domain_reason(word: str) -> str | None:
    if any(anchor in word for anchor in LEGAL_ANCHORS):
        return None
    if word.endswith(STATUTE_SUFFIXES):
        return None
    if word.endswith(TITLE_SUFFIXES) and len(word) >= 4 and word not in GENERIC_LAW_STOP:
        return None
    return "low_domain_confidence"


def shape_reason(word: str) -> str | None:
    """Reject proper nouns and sentence fragments that a word list recorded as terms."""
    if word.endswith(LAW_FIRM_SUFFIX) and word != LAW_FIRM_SUFFIX:
        return "law_firm_name"
    if word.endswith(PROPER_NAME_SUFFIXES):
        return "proper_name"
    if word.startswith(PROPER_NAME_PREFIXES) or any(marker in word for marker in PROPER_NAME_MARKERS):
        return "proper_name"
    if any(marker in word for marker in TITLE_MARKERS):
        return "title_or_phrase"
    # 与/及 join two topics in a title; a real compound such as 赠与 keeps it at index 1.
    for marker in CONJUNCTION_MARKERS:
        if marker in word and word.index(marker) >= 2:
            return "title_or_phrase"
    if word.endswith((*STATUTE_SUFFIXES, *TITLE_SUFFIXES)):
        if PLACE_PREFIX.match(word) or any(marker in word for marker in PLACE_MARKERS):
            return "local_statute"
    if word.startswith(PHRASE_PREFIXES):
        return "phrase_not_term"
    return None


def pos_for(word: str) -> str:
    return "nx" if any(char.isascii() and char.isalnum() for char in word) else "n"


def load_base(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise FileNotFoundError(
            f"base dictionary not found: {path}\n"
            "Point --base-dict at a Nexaloid checkout's data/dict/nexaloid.tsv, or run "
            "tools/stage_assets.py there first."
        )
    base: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 2:
            base[parts[0]] = parts[1]
    return base


def load_reviewed(path: Path, label: str) -> list[tuple[str, float, str, str]]:
    if not path.is_file():
        return []
    rows: list[tuple[str, float, str, str]] = []
    seen: set[str] = set()
    lines = path.read_text(encoding="utf-8").splitlines()
    header: list[str] | None = None
    for line in lines:
        if not line.strip():
            continue
        if line.startswith("#"):
            # The header is a comment line so the table stays readable in a plain editor.
            candidate = line.lstrip("#").strip().split("\t")
            if candidate and candidate[0] == "word":
                header = candidate
            continue
        fields = line.split("\t")
        if header is None:
            raise ValueError(f"invalid {label} table {path}: header must be '# word\\tscore\\tpos\\tnote'")
        if len(fields) < 2:
            raise ValueError(f"invalid {label} row: {line!r}")
        word = normalize_word(fields[0])
        score = float(fields[1])
        if not word or not math.isfinite(score):
            raise ValueError(f"invalid {label} row: {line!r}")
        if word in seen:
            raise ValueError(f"duplicate {label} term: {word}")
        seen.add(word)
        pos = fields[2].strip() if len(fields) > 2 else ""
        note = fields[3].strip() if len(fields) > 3 else ""
        rows.append((word, score, pos or pos_for(word), note))
    return rows


def load_stoplist(path: Path) -> dict[str, str]:
    """Explicit per-term vetoes from review: a term the seed list offered but we reject."""
    if not path.is_file():
        return {}
    stop: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        word = normalize_word(fields[0])
        if not word:
            continue
        stop[word] = fields[1].strip() if len(fields) > 1 else "reviewed_out"
    return stop


def load_floors(path: Path) -> dict[str, float]:
    """Absolute score floors produced by the release gate's calibration mode."""
    if not path.is_file():
        return {}
    floors: dict[str, float] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        word = normalize_word(fields[0])
        score = float(fields[1])
        if not word or not math.isfinite(score) or word in floors:
            raise ValueError(f"invalid legal score floor: {line!r}")
        floors[word] = score
    return floors


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the legal domain dictionary.")
    parser.add_argument(
        "--thuocl-root",
        type=Path,
        default=DEFAULT_THUOCL_ROOT,
        help="THUOCL data directory containing THUOCL_law.txt (or set NEXALOID_THUOCL_DIR)",
    )
    parser.add_argument("--base-dict", type=Path, default=DEFAULT_BASE_DICT)
    parser.add_argument("--core-terms", type=Path, default=DEFAULT_CORE_TERMS)
    parser.add_argument("--extra-terms", type=Path, default=DEFAULT_EXTRA_TERMS)
    parser.add_argument("--stoplist", type=Path, default=DEFAULT_STOPLIST)
    parser.add_argument("--score-floors", type=Path, default=DEFAULT_FLOORS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    assert args.core_terms.is_file(), f"core term table missing: {args.core_terms}"
    if args.thuocl_root is None:
        raise SystemExit(
            "the seed list is not vendored: pass --thuocl-root <THUOCL/data> "
            "or set NEXALOID_THUOCL_DIR"
        )
    source = args.thuocl_root / "THUOCL_law.txt"
    if not source.is_file():
        raise SystemExit(f"THUOCL_law.txt not found under {args.thuocl_root}")
    thuocl_rows: dict[str, int] = {}
    for raw in source.read_text(encoding="utf-8").splitlines():
        parts = raw.split()
        if len(parts) < 2:
            continue
        word = normalize_word(parts[0])
        try:
            frequency = int(parts[1])
        except ValueError:
            continue
        if word and frequency > 0:
            thuocl_rows[word] = max(frequency, thuocl_rows.get(word, 0))

    base = load_base(args.base_dict)
    core_rows = load_reviewed(args.core_terms, "core term")
    extra_rows = load_reviewed(args.extra_terms, "extra term")
    stoplist = load_stoplist(args.stoplist)

    kept: dict[str, tuple[float, str, str, str]] = {}
    rejected: list[tuple[str, str, int]] = []
    reasons: Counter[str] = Counter()
    weights: dict[str, int] = {}

    # Core terms are authoritative: their score is absolute and they ignore the
    # base-dictionary redundancy rule, because the point is the declaration.
    for word, score, pos, note in core_rows:
        kept[word] = (score, pos, "core", note)

    for word, score, pos, note in extra_rows:
        if word in kept:
            raise ValueError(f"extra term duplicates a core term: {word}")
        kept[word] = (score, pos, "extra", note)

    candidates: dict[str, int] = {}
    for word, frequency in sorted(thuocl_rows.items()):
        if word in kept:
            continue
        if word in stoplist:
            reasons[stoplist[word]] += 1
            rejected.append((word, stoplist[word], frequency))
            continue
        reason = quality_reason(word) or domain_reason(word) or shape_reason(word)
        if reason is None and word in base:
            reason = "redundant_with_base_dictionary"
        if reason:
            reasons[reason] += 1
            rejected.append((word, reason, frequency))
            continue
        candidates[word] = frequency

    # Second pass: a longer form of a word we already know is a fragment of that word.
    known = set(base) | set(kept) | set(candidates)
    for word, frequency in candidates.items():
        if len(word) >= 4 and word[-1] in SUFFIX_CHARS and word[:-1] in known:
            reasons["compositional_duplicate"] += 1
            rejected.append((word, "compositional_duplicate", frequency))
            continue
        kept[word] = (0.0, pos_for(word), "thuocl:law", "")
        weights[word] = frequency

    total_weight = sum(weights.values())
    if total_weight <= 0:
        raise AssertionError("legal dictionary has no scoring weight")
    log_total = math.log(total_weight)
    for word, weight in weights.items():
        score, pos, provenance, note = kept[word]
        kept[word] = (math.log(weight) - log_total, pos, provenance, note)

    floors = load_floors(args.score_floors)
    unknown = floors.keys() - kept.keys()
    if unknown:
        raise AssertionError(f"score floors reference missing legal terms: {sorted(unknown)}")
    if floors:
        kept = {
            word: (max(score, floors.get(word, -math.inf)), pos, provenance, note)
            for word, (score, pos, provenance, note) in kept.items()
        }

    if any(not math.isfinite(score) for score, _, _, _ in kept.values()):
        raise AssertionError("domain scores must be finite")
    missing = REQUIRED_TERMS - kept.keys()
    if missing:
        raise AssertionError(f"legal probes missing: {sorted(missing)}")
    if any(len(word) > MAX_WORD_CHARS for word in kept):
        raise AssertionError("word longer than the limit passed filtering")
    if any(word.endswith(NON_TERM_SUFFIXES) for word in kept):
        raise AssertionError("non-term entity passed filtering")

    out = args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    audit = out.with_name(f"{out.stem}.audit.tsv")
    rejects = out.with_name(f"{out.stem}.rejects.tsv")
    manifest = out.with_name(f"{out.stem}.manifest.json")

    with out.open("w", encoding="utf-8", newline="\n") as file:
        file.write("# word\tscore\tpos\n")
        for word in sorted(kept):
            score, pos, _, _ = kept[word]
            file.write(f"{word}\t{score:.8f}\t{pos}\n")

    with audit.open("w", encoding="utf-8", newline="\n") as file:
        file.write("word\tscore\tpos\tprovenance\tin_base_dictionary\tweight\tnote\n")
        for word in sorted(kept):
            score, pos, provenance, note = kept[word]
            file.write(
                f"{word}\t{score:.8f}\t{pos}\t{provenance}\t"
                f"{'yes' if word in base else 'no'}\t{weights.get(word, 0)}\t{note}\n"
            )

    with rejects.open("w", encoding="utf-8", newline="\n") as file:
        file.write("word\treason\tweight\n")
        for word, reason, weight in sorted(rejected):
            file.write(f"{word}\t{reason}\t{weight}\n")

    source_files = [
        path
        for path in (source, args.base_dict, args.core_terms, args.extra_terms, args.score_floors)
        if path.is_file()
    ]
    manifest_data = {
        "version": 1,
        "domain": "legal",
        "distribution": "public",
        "license": {
            "thuocl_law": "MIT",
            "statute_text": "official legal texts are not subject to copyright",
            "reviewed_tables": "Apache-2.0",
        },
        "inputs": [
            {
                "path": str(path),
                "sha256": sha256(path),
                "role": (
                    "base-dictionary"
                    if path == args.base_dict
                    else "seed-word-list"
                    if path == source
                    else "reviewed"
                ),
            }
            for path in source_files
        ],
        "counts": {
            "thuocl_rows": len(thuocl_rows),
            "core_terms": len(core_rows),
            "extra_terms": len(extra_rows),
            "kept": len(kept),
            "rejected": len(rejected),
            "rejection_reasons": dict(sorted(reasons.items())),
            "total_scoring_weight": total_weight,
            "score_floors": len(floors),
        },
        "selection": {
            "policy": "legal anchor or statute title, and not already covered by the base dictionary",
            "max_word_chars": MAX_WORD_CHARS,
            "anchors": len(LEGAL_ANCHORS),
            "provenance": {
                "core": sum(1 for _, (_, _, origin, _) in kept.items() if origin == "core"),
                "extra": sum(1 for _, (_, _, origin, _) in kept.items() if origin == "extra"),
                "thuocl:law": sum(1 for _, (_, _, origin, _) in kept.items() if origin == "thuocl:law"),
            },
        },
        "scoring": {
            "mined": "normalised log frequency over the kept set",
            "reviewed": "absolute score taken from the reviewed table",
        },
        "outputs": {
            "dictionary": {"path": str(out), "sha256": sha256(out)},
            "audit": {"path": str(audit), "sha256": sha256(audit)},
            "rejects": {"path": str(rejects), "sha256": sha256(rejects)},
        },
    }
    manifest.write_text(json.dumps(manifest_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"thuocl_rows\t{len(thuocl_rows)}")
    print(f"kept\t{len(kept)}")
    print(f"rejected\t{len(rejected)}")
    print("reasons\t" + json.dumps(dict(sorted(reasons.items())), ensure_ascii=False))
    print(f"out\t{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
