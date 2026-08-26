# P12 目录整理（面向分享）

日期：2026-08-26。范围：把项目整理成方便分享给同事的形态。**只整理不删数据**——本次未删除任何文件，只做移动归位、新增 README 与本报告、打一个分享用轻量 zip。

## 1. 做了什么

1. 写顶层 `README.md`：一句话简介 + 设备端四级流水线架构图（文字版）+ 最终成果表（4 模型指标）+ 部署包路径/md5 + 目录导览表 + docs 阅读顺序 + 数据流水线复现说明 + 磁盘占用与可清理项 + 遗留事项 + 分享包说明。
2. 归位散件：`data/` 根目录下 11 个散落 jsonl/json 移入新建的 `data/labels/`。
3. 大文件清单：列出 `data/raw`、`data/transfer`、`data/cls_behavior_v2`、`runs`、`export`、`release` 的 `du -sh`，以及 3 个单文件 >500MB 的产物，写入 README「磁盘占用与可清理项」小节，标注 `data/transfer/*.tgz`、`data/raw/site_1080.tgz` 为可删/可归档 Spark，均只列不删。
4. 打分享轻量包 `release/crayfish-share-20260826.zip`。
5. 本报告。

未做：未删除任何文件；未改动 `docs/` 内既有文档对旧路径的引用（文档是历史记录，README 里加了一行"数据归位说明"指向新位置）；未触碰 `release/crayfish-fight-v0.1.0`/`v0.1.1`/`v0.1.2` 目录内容本身。

## 2. 移动清单（data/ 根目录 → data/labels/）

```
gold19_v8.jsonl
gold19_v8a.jsonl
gold19_v8b.jsonl
sideview_v6.jsonl
site_batch2.jsonl
site_batch2_v8.jsonl
site_full.jsonl
site_full_v8.jsonl
sv_events.json
v8_events.json
v8_newpos_sample.json
```

`data/` 根目录移动后只保留目录：`cls_behavior_v2/`、`labeled/`、`labels/`（新）、`raw/`、`samples/`、`transfer/`、`videos/`。

## 3. 意外发现：docs/PROJECT_STORY.md

整理过程中（本次 session 内）`docs/PROJECT_STORY.md` 出现在目录里，整理开始时的初始 `find` 快照（见下方 EVIDENCE）里没有这份文件，说明它是在本次整理过程中由本 session 之外的活动写入的（并非本次整理任务产出）。内容是项目复盘叙述文档，与 `PLAN.md` 互补。已发现后补做：在 README 阅读顺序里加一行说明，并追加进分享 zip，避免遗漏一份关键文档。

## 4. 分享包内容与大小

`release/crayfish-share-20260826.zip`，**13.7 MB**（<40MB 预算）：

- `README.md`（本次新写）
- `docs/` 下全部 35 个 `.md` 文件（含 `PLAN.md`、`PROJECT_STORY.md`、全部 p1-p11 报告、`label_audit.md`、`vlm_prompt_log.md`、`RESOURCES.md` 及其余调研文档）
- `docs/vis/` 19 个子目录各 1 张代表图（≤20 张约束内，逐类别各选 1 张，覆盖 aquatest/aquatest_v4/aquatest_v5/batch2_labeled/box_audit/cls_samples 下 6 个行为+性别子类/kmpgg/sideview_v1/site_full_samples/site_v6/udeep/v05_pred(含 sideview_val)/v0_pred/box_clean，共 19 张）
- `release/crayfish-fight-v0.1.2-core.tar.gz`（7.0 MB，md5 `dc56a2e844fc77a3bedde425e6f446c6`，与源文件一致）

共 76 个文件。

## EVIDENCE

### 整理前 `find -maxdepth 2` 快照（节选，data/ 部分）

```
./data/.DS_Store
./data/cls_behavior_v2
./data/gold19_v8.jsonl
./data/gold19_v8a.jsonl
./data/gold19_v8b.jsonl
./data/labeled
./data/raw
./data/samples
./data/sideview_v6.jsonl
./data/site_batch2.jsonl
./data/site_batch2_v8.jsonl
./data/site_full.jsonl
./data/site_full_v8.jsonl
./data/sv_events.json
./data/transfer
./data/v8_events.json
./data/v8_newpos_sample.json
./data/videos
```
（当时快照未见 `docs/PROJECT_STORY.md`，对照第 3 节。）

### 整理后 `find -maxdepth 2`（data/ 部分）

```
./data/.DS_Store
./data/cls_behavior_v2
./data/labeled
./data/labels
./data/raw
./data/samples
./data/transfer
./data/videos
```

`data/labels/` 内容（`ls -la`）：

```
gold19_v8.jsonl        11732 bytes
gold19_v8a.jsonl       11228 bytes
gold19_v8b.jsonl       11453 bytes
sideview_v6.jsonl    1083000 bytes
site_batch2.jsonl      99593 bytes
site_batch2_v8.jsonl   98964 bytes
site_full.jsonl      1303595 bytes
site_full_v8.jsonl   1326860 bytes
sv_events.json           422 bytes
v8_events.json          6929 bytes
v8_newpos_sample.json   1120 bytes
```

### du -sh（磁盘占用小节数据来源）

```
5.2G  data/raw
3.9G  data/transfer
468M  data/cls_behavior_v2
232M  runs
146M  export
260M  release
3.8M  data/labels
```

单文件 >500MB：

```
945M  data/raw/site_1080.tgz
1.7G  data/transfer/yolo_v2_det.tgz
1.6G  data/transfer/yolo_v1_det.tgz
```

release/ 各版本目录大小：

```
59M  release/crayfish-fight-v0.1.2
53M  release/crayfish-fight-v0.1.1
53M  release/crayfish-fight-v0.1.0
7.0M release/crayfish-fight-v0.1.2-core.tar.gz
```

### md5 校验

```
$ md5 release/crayfish-fight-v0.1.2-core.tar.gz
MD5 (release/crayfish-fight-v0.1.2-core.tar.gz) = dc56a2e844fc77a3bedde425e6f446c6
```
与 `p6_release.md` §7 记录值、README 里写的值一致。

### 分享 zip 清单（`unzip -l` 摘要）

```
$ unzip -l release/crayfish-share-20260826.zip
75/76 files listed, total 13,873,790 bytes（含目录条目）
顶层：README.md
release/crayfish-fight-v0.1.2-core.tar.gz          7,332,740
docs/*.md × 35（含 PLAN.md、PROJECT_STORY.md、p1_*.md ... p11_*.md、
                label_audit.md、vlm_prompt_log.md、RESOURCES.md、
                dataset_survey.md、spark_env.md、fleet_*.md、
                video_sources.md、review_pi*.md）
docs/vis/<19 个子目录>/<1 张代表图> × 19
```

```
$ du -sh release/crayfish-share-20260826.zip
13M  release/crayfish-share-20260826.zip
```

（<40MB 预算达成，主要体积来自 core tar 包 7.0MB + 19 张代表图约 5.9MB + 35 份 md 文档约 0.4MB。）
