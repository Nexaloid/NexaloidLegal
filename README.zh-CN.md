# NexaloidLegal

[Nexaloid](https://github.com/Nexaloid/Nexaloid) 的法律领域词表：2,479 个带运行时分数的中文
法律术语、它们来自的受审表格，以及一个「验证不了就拒绝发布」的门禁。

Nexaloid 用通用词典切分中文。法律文本需要更多：`诉讼时效`、`取保候审`、`善意取得`、
`不正当竞争` 这类词，要么不在基础词典里，要么在最短路径决策中输给一个看起来合理的切分。
本仓库保留这些词、给它们能让分词器优先选择的分数，并逐词证明它们确实被选中。

[English](README.md) · **中文**

## 内容

| 路径 | 内容 |
|---|---|
| `data/releases/domain_dicts/legal.tsv` | 词典：`word`、`score`、`pos`，共 2,479 条 |
| `data/reviewed/` | 由评审人负责的表格：核心词、停用表、分数下限、术语基线 |
| `data/regression/legal_cases.tsv` | 16 条真实法律句子，钉住期望切分 |
| `tools/` | 词典构建、发布门禁、bundle 打包 |
| `domainkit/` | 内置的领域发布/校验工具 |

## 使用

把词典加载到基础词典旁边：

```python
from nexaloid import Tokenizer

tokenizer = Tokenizer()
tokenizer.load_userdict("data/releases/domain_dicts/legal.tsv")

text = "人民法院依法查封、扣押被执行人财产。"
print(" ".join(token.text for token in tokenizer.tokenize(text)))
# 人民法院 依法 查封 、 扣押 被执行人 财产 。
```

分数是在领域内归一化的对数频率，所以这个文件表现为**一部连贯的词典**，而不是一堆互不相干的
覆盖项。格式与核心其它地方接受的三列 TSV 一致，带注释头；核心也可以通过
`NxConfig.domain_dict_path` 加载专用的领域 trie。

## 什么样的词能入选

一个词要按顺序通过这几关：

1. **质量** —— 2 到 12 字，无空格、无 URL、无纯数字，不是机构名。
2. **领域** —— 带有法律锚点（`合同`、`诉讼`、`担保`、`取保`……），或本身是法规标题
   （`条例`、`细则`、`办法`、`规定`）。
3. **形态** —— 论文标题（`…研究`、`…手册`）、机构、律所、地方法规、句子片段一律拒绝：
   它们是**关于**法律的选题，不是法律**中**的词。
4. **增量** —— 基础词典已经能正确切分的词不带来任何信息，丢掉。
5. **组合** —— `产权登记证` 紧挨 `产权登记` 只是同一个词多一个字，长的那个去掉。

9,895 个种子候选中，2,340 个通过这些规则，7,538 个被拒绝并记录原因。另有 139 个核心词由
人工整理，种子列表里从来没有的词汇就来自这里。

## 发布门禁

四条断言，全部成立才能发布：

| 断言 | 为什么 |
|---|---|
| **术语集合冻结** —— 数量与 SHA-256 对照 `legal_baseline.json` | 词典变更不可能未经评审落地 |
| **每个术语是一个 token** —— Accurate 与 Search 两种模式、在自身跨度上 | 有分数却从不获胜的词只是装饰 |
| **基础词典无回归** | 领域词典不能破坏原本可用的切分 |
| **语料回归** —— 16 句逐字节一致 | 修一个词不能伤到另一个 |

一个词若被切成完整的词（`专利侵权` + `行为`），记为**组合式**而不算失败：信息仍在。若被切成
单字（`使用` + `权`），则是硬失败，因为那是真正的信息丢失。

当前状态：2,479 个词、0 个硬失败、0 个回归、16/16 语料用例通过。

## 构建与验证

```powershell
# 种子表不随仓库分发：指向一份 THUOCL 检出（见「来源」）
$env:NEXALOID_THUOCL_DIR = "<path>/THUOCL/data"

python tools/build_legal_dict.py --base-dict <path>/Nexaloid/data/dict/nexaloid.tsv
python tools/check_legal_release.py --nexaloid-dir <path>/Nexaloid
python tools/validate_repo.py
```

构建是确定性的：同样的输入产生逐字节一致的输出。

门禁报硬失败时，**校准分数下限**而不是手工改词典：

```powershell
python tools/check_legal_release.py --write-score-floors data/reviewed/legal_score_floors.tsv
python tools/build_legal_dict.py --base-dict <path>/Nexaloid/data/dict/nexaloid.tsv
```

CI 在没有种子表、没有核心检出的情况下检查它能检查的部分：入库的词典必须仍与受审基线一致
（`--baseline-only`）。

## 目录

```text
data/reviewed/      受审表格、分数下限、术语基线
data/releases/      词典输出（legal.tsv 入库，派生物重建）
data/regression/    句子级切分回归
tools/              构建、门禁、bundle 打包
domainkit/          内置的领域发布工具
domain.json         领域发布配置
releases/           领域发布 bundle（尚未发布）
docs/               发布流程
```

## 来源与许可

- 种子词表：[THUOCL](https://github.com/thunlp/THUOCL) 的 `THUOCL_law` —— MIT。
- 法规标题与法律术语：官方法律文件不受著作权保护。
- 受审表格、工具与本仓库：Apache-2.0，见 `LICENSE` 与 `NOTICE.md`。

许可不清的输入一律不进入这部词典，这也是它可以原样分发的原因。

## 状态

词典是第一个交付物。法律实体模型（条号、金额、期限、当事人）与自包含的领域发布 bundle 在
计划中；两者都还没有发布，本仓库不会假装它们存在。
