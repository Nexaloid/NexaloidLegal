# NexaloidLegal

Nexaloid 的法律领域仓库：法律词典、法律语料回归、以及（后续）法律实体模型与领域发行包。
通用能力留在 `Nexaloid` / `NexaloidData` / `NexaloidBMES`；这里只放法律专属的数据、工具和产物。

## 为什么选法律

三条筛选标准里我们先看许可证，因为金融词典就是卡在来源许可上：

| 维度 | 法律域的情况 |
|---|---|
| 许可证 | 法规、判决等具有立法/行政/司法性质的文件不受著作权保护；种子词表 THUOCL_law 是 MIT |
| 术语密度 | 大量不可拆分的术语（`诉讼时效`、`取保候审`、`善意取得`、`不正当竞争`） |
| 本体结构 | 槽位明确：主体、行为、标的、金额、期限、法条编号——“精度优先”的实体模型能落地 |
| 可度量 | 逐词整段命中 + 固定语料切分，可以写成门禁 |

## 当前状态（里程碑）

| 里程碑 | 状态 |
|---|---|
| 词典首版：种子词表筛选 + 人工复核 + 发布门禁 | **已完成**，2,509 词 |
| 领域发行包 `releases/<日期>/` | 未开始，依赖实体产物 |
| 法律实体模型（条号/金额/期限/主体） | 未开始，需要标注集 |

发行包和实体模型没做，是因为它们需要一批真实标注；在没有标注之前先做词典和门禁，
避免把“包能构建出来”当成“域能用了”。

## 词典是怎么来的

```text
THUOCL_law (MIT, 9,895 行)
  -> 质量过滤：长度 2–12、无空格/URL/纯数字、非机构名
  -> 领域过滤：必须含法律锚词，或是法规标题（条例/细则/办法/规定…）
  -> 形态过滤：剔除书名（研究/手册/汇编…）、机构名、律所名、地方性法规、句子片段
  -> 冗余过滤：基础词典已经能切的词不收（它们不产生增量）
  -> 组合过滤：`产权登记证` 这类“已知词 + 单字后缀”不收
  -> 人工复核表补核心词汇与分数
  -> data/releases/domain_dicts/legal.tsv
```

`data/reviewed/` 下的四张表是人工意见的唯一入口：

| 文件 | 作用 |
|---|---|
| `legal_core_terms.tsv` | 核心法律词表，分数是绝对值，允许覆盖基础词典 |
| `legal_extra_terms.tsv` | 从真实语料挖掘后复核补充（可选，当前为空） |
| `legal_term_stoplist.tsv` | 逐词否决，附理由 |
| `legal_score_floors.tsv` | 由门禁标定出来的分数下限，保证该词真的整段成词 |

`legal_baseline.json` 记录词集的数量与哈希。词集任何变化都会让门禁失败，
必须显式 `--write-baseline` 才放行——这是“词典改动必须被看过一次”的机制。

## 命令

```powershell
# 构建（需要 THUOCL 与一个 Nexaloid 检出）
python tools\build_legal_dict.py

# 发布门禁：逐词整段命中 + 语料回归 + 词集哈希
python tools\check_legal_release.py

# 只校验提交的词典与基线一致（CI 用，不需要核心检出）
python tools\check_legal_release.py --baseline-only

# 标定分数下限（门禁报告硬失败时）
python tools\check_legal_release.py --write-score-floors data\reviewed\legal_score_floors.tsv
python tools\build_legal_dict.py

# 校验仓库配置与发行清单
python tools\validate_repo.py
```

源路径默认读 `NEXALOID_THUOCL_DIR`，否则用 `G:\WordHub\THUOCL\data`；
基础词典默认取 `../Nexaloid/data/dict/nexaloid.tsv`。

## 门禁判什么

1. **词集冻结**：`legal_baseline.json` 的数量与 SHA-256 必须与提交的词典一致。
2. **整段成词**：每个词在 Accurate 与 Search 模式下都必须作为一个完整 token 出现。
   拆成多个词（`专利侵权/行为`）算**组合切分**，只报告不失败；拆出单字（`使用/权`）算
   **硬失败**，必须靠分数下限修好或从词表剔除。
3. **基础回退为零**：基础词典本来能切对的词，不能被域词典弄坏。
4. **语料回归**：`data/regression/legal_cases.tsv` 的 16 条法律句子必须逐字一致。

## 目录

```text
data/reviewed/        人工词表、否决表、分数下限、词集基线
data/releases/        词典产物（legal.tsv 跟踪，其余为派生物）
data/regression/      法律句子切分回归
tools/                构建、门禁、发行包装
domainkit/            本仓库固定的领域发行/校验工具（来自 NexaloidData/domainkit）
domain.json           发行配置（词典门禁已接，实体段留给里程碑 2）
releases/             领域发行包（里程碑 2）
```

## 许可证

- 种子词表 THUOCL_law：MIT
- 法规原文：不受著作权法保护
- 本仓库的复核词表与工具：Apache-2.0

与金融域的关键差别：**没有“来源许可未知”的输入**，因此词典本身可以公开发布。
