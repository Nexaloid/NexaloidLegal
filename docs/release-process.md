# 发行流程

当前仓库处于**里程碑 1**：词典与门禁已就绪，发行包尚未开始。下面把两段都写清楚，
免得后来者以为包已经能用。

## 里程碑 1：词典（现在可用）

```powershell
python tools\build_legal_dict.py                 # 重建 legal.tsv 与 audit/rejects/manifest
python tools\check_legal_release.py              # 门禁：词集哈希 + 整段成词 + 语料回归
```

改动词典的唯一合法路径：

1. 改 `data/reviewed/` 下的复核表（核心词、否决、分数下限），不要手改 `legal.tsv`；
2. 重建；
3. 门禁会因词集哈希变化而失败——这正是提醒你“这是一次词表变更”；
4. 确认新增/删除的词都能解释，再 `python tools\check_legal_release.py --write-baseline`；
5. 重跑门禁，全绿后提交。

分数下限的标定是同一套流程的延伸：门禁报硬失败时，用
`--write-score-floors` 生成下限，重建，再跑门禁。下限文件要进版本控制。

## 里程碑 2：发行包（未开始）

等法律实体模型有了标注集和 holdout，再按下列步骤出包：

```powershell
python tools\release.py --date 2026.12.10 --plugin build\nexaloid_plugin_entity_bmes.dll
python tools\audit_release.py --release-dir <下载目录> --date 2026.12.10
```

`release.py` 会按 `domain.json` 重建词典、跑词典门禁、导出实体产物、跑实体门禁，
任一步失败即中止。产物在 `releases/<日期>/`，自包含：词典、实体产物、各平台插件、
`release.json`、`SHA256SUMS`。

在此之前，`domain.json` 的 `entity` 段只是占位：
`tools/validate_repo.py` 会把缺失的模型文件报成 warning，发布脚本会在“实体产物未生成”处中止。

## 版本约定

- 发行目录用日期（`YYYY.MM.DD`），与核心的语义版本解耦；
- `release.json` 必须声明 `compat.core` 区间、`plugin_abi`、`artifact_format` 三项；
- 词典自带 `legal.manifest.json`，记录输入哈希、词表统计与输出哈希。
