> **已重标注，以下为有效版本。** 本文件此前版本基于 vLLM 服务异常期间产出的标注（166 帧中 163 帧 JSON 解析失败，仅 3 条有效），结论不可用，已整体作废重写。重标注在 vLLM 重启后重跑，`site_batch2.jsonl` 166/166 全部解析成功；重启前的失败结果保留在 `site_batch2.failed.jsonl`，不再使用。

# P7 · site_batch2 VLM 标注结果分析

数据源：spark `~/crayfish-fight/runs/vlm/site_batch2.jsonl`（166 行，全部 `ok=true` 且 `result` 为合法 JSON）。图片：spark `~/crayfish-fight/data/site/site_batch2_1080/`，两个 session：`20260824_160516`（39 张）、`20260824_163940`（127 张）。文件名格式 `recamera_<日期>_<session>_shot_<四位序号>_<hhmmss>_<微秒>.jpg`。

schema：`result.crayfish[]{box(0-1000 xyxy), sex, sex_conf, size}`、`result.pairs[]{a, b, behavior, behavior_conf, union_box}`、`result.quality`。

## 0. 上一轮失败与重标经过

上一轮跑批（prompt=v7, `--no-think`, max_tokens=2048, concurrency=32）时本地 vLLM 服务状态异常，模型输出为未收敛的自由文本思维链而非 JSON，166 帧中 163 帧（98.2%）解析失败，仅 3 条可用，结论不可信。vLLM 重启后用相同 prompt/参数重新跑批，产出 `site_batch2.jsonl`：166/166 行 `ok=true` 且 `result` 均为合法 JSON，本文基于这份重标注数据。

## 1. 统计

### 1.1 基本情况

```
total rows: 166
ok+result rows: 166
fail rows: 0
```

166 帧全部解析成功。

### 1.2 每 session 分布

```
session 160516: 39 frames
session 163940: 127 frames
```

### 1.3 性别分布（按 crayfish 实例计数，共 378 只次）

```
sex:  {'male': 282, 'female': 96}
size: {'large': 251, 'small': 79, 'medium': 48}
sex_conf: n=378 min=0.40 p25=0.80 p50=0.80 p75=0.90 max=0.95
```

分 session：

```
session 160516: {'male': 74,  'female': 16}
session 163940: {'male': 208, 'female': 80}
```

两个 session 男女比例接近（160516: 82.2%/17.8%，163940: 72.2%/27.8%）。

### 1.4 行为分布（按 pairs 实例计数，共 203 对次）

```
behavior: {'none': 190, 'fight': 10, 'harass': 3}
behavior_conf: n=203 min=0.10 p25=0.90 p50=0.90 p75=0.90 max=0.95
```

分 session：

```
session 160516: {'none': 48,  'fight': 1}
session 163940: {'none': 142, 'fight': 9, 'harass': 3}
```

fight/harass 帧集中在 session `163940`。

### 1.5 quality 分布

```
quality: {'ok': 166}
```

166 帧全部 `quality=ok`，无 `no_crayfish` 或其他标记；`crayfish[]` 为空的帧数为 0。

## 2. 事件切分（核心产出）

命中 fight 或 harass 的帧共 **13 帧**（原始 pairs 计数 fight=10、harass=3，帧数 13 是因为部分帧同一帧内有多对 pairs 命中不同行为，去重后按帧统计）。

两种口径分别聚类：

**口径 A：按 session+shot 序号，间隔 > 10 断开**

```
session=160516 shots=9-9   n_frames=1 time=161808-161808        behaviors={'fight': 1}            avg_conf=0.75
session=163940 shots=10-11 n_frames=2 time=165946-165947        behaviors={'fight': 2}            avg_conf=0.78
session=163940 shots=23-24 n_frames=2 time=165345-165348        behaviors={'harass': 2}           avg_conf=0.90
session=163940 shots=36-46 n_frames=3 time=172936-173752        behaviors={'fight': 2,'harass': 1} avg_conf=0.80
session=163940 shots=61-65 n_frames=5 time=174017-174022        behaviors={'fight': 5}            avg_conf=0.82
```

共 **5 个事件**：纯 fight 事件 3 个、纯 harass 事件 1 个、混合事件 1 个（shots 36-46 跨度较大，中间既有 fight 也有 harass 帧，按 shot 序号间隔 ≤10 被并入同一事件）。

**口径 B：按文件名 hhmmss 时间差，> 60s 断开（同 session 内按时间排序）**

```
session=160516 shots=9-9   n_frames=1 time=161808-161808 behaviors={'fight': 1}   avg_conf=0.75
session=163940 shots=23-24 n_frames=2 time=165345-165348 behaviors={'harass': 2}  avg_conf=0.90
session=163940 shots=10-11 n_frames=2 time=165946-165947 behaviors={'fight': 2}   avg_conf=0.78
session=163940 shots=46-46 n_frames=1 time=172936-172936 behaviors={'harass': 1}  avg_conf=0.85
session=163940 shots=36-37 n_frames=2 time=173751-173752 behaviors={'fight': 2}   avg_conf=0.78
session=163940 shots=61-65 n_frames=5 time=174017-174022 behaviors={'fight': 5}   avg_conf=0.82
```

共 **6 个事件**：纯 fight 事件 4 个、纯 harass 事件 2 个、混合事件 0 个。

**两口径差异**：口径 A 把 shots 36-46（时间上横跨 172936→173752，约 8 分钟）当作一个事件，因为 shot 序号间隔（36→37→46，最大间隔 9）没超过阈值 10；口径 B 按真实时间差（172936 到 173751 相隔约 8 分钟，超过 60s 阈值）把它拆成两个独立事件（harass @172936 单帧、fight @173751-173752 两帧）。说明这两只小龙虾在该 session 里可能拍摄间隔不均匀（非连续快门），shot 序号连续不代表时间连续，**时间口径（B）更贴近真实事件边界**。

**结论：独立 fight 事件数 = 4，harass 事件数 = 2**（以口径 B 为准；口径 A 会把其中一组 fight+harass 合并计为 1 个混合事件，使总事件数少算 1）。

## 3. 结构校验

```
box_issues: 0
pair_idx_issues: 0
```

166 帧、378 个 crayfish box、203 对 pairs（含 union_box）逐一校验：box 均在 [0,1000] 范围内且 x1<x2、y1<y2；pairs 的 a/b 索引均在对应帧 crayfish 列表范围内；union_box 同样范围合法、顺序正确。无异常行。

## 4. 可视化

用 `scripts/vis_batch2.py`（复用上一轮分析者所写脚本，按性别着色画 crayfish 框：蓝=male、粉=female；pairs 按行为着色画 union_box：红=fight/harass、黄=none）：

- fight/harass 全部帧：13 张（`FLAG_*.jpg`）
- none 随机 10 张（`NONE_*.jpg`），从 153 条无 fight/harass 命中的已解析帧中按 seed=42 随机抽样

共 23 张图，已用 rsync 覆盖回传到 Mac `docs/vis/batch2_labeled/`（`--delete`，清空旧的失败版本可视化图）。

## EVIDENCE

### 统计原始输出（`scripts/stats_batch2.py`，spark 上执行）

```
total rows: 166
ok+result rows: 166
fail rows: 0

=== session distribution ===
  session 160516: 39 frames
  session 163940: 127 frames

=== structural validation ===
box_issues: 0
pair_idx_issues: 0

=== sex distribution (per crayfish instance) ===
 sex: {'male': 282, 'female': 96}
 size: {'large': 251, 'small': 79, 'medium': 48}
 sex_conf n=378 min=0.40 p25=0.80 p50=0.80 p75=0.90 max=0.95

=== per-session sex distribution ===
  session 160516: {'male': 74, 'female': 16}
  session 163940: {'male': 208, 'female': 80}

=== behavior distribution (per pair instance) ===
 behavior: {'none': 190, 'fight': 10, 'harass': 3}
 behavior_conf n=203 min=0.10 p25=0.90 p50=0.90 p75=0.90 max=0.95

=== per-session behavior distribution ===
  session 160516: {'none': 48, 'fight': 1}
  session 163940: {'none': 142, 'fight': 9, 'harass': 3}

=== quality distribution ===
 quality: {'ok': 166}

=== frames with 0 crayfish detected ===
 count=0 []
```

### 事件切分原始输出（两口径）

```
########## EVENT CLUSTERING (fight/harass) ##########
total flagged frames (fight or harass in pairs): 13

--- Method A: shot-number gap>10 clustering ---
  session=160516 shots=9-9 n_frames=1 time=161808-161808 behaviors={'fight': 1} avg_conf=0.75
  session=163940 shots=10-11 n_frames=2 time=165946-165947 behaviors={'fight': 2} avg_conf=0.78
  session=163940 shots=23-24 n_frames=2 time=165345-165348 behaviors={'harass': 2} avg_conf=0.90
  session=163940 shots=36-46 n_frames=3 time=172936-173752 behaviors={'fight': 2, 'harass': 1} avg_conf=0.80
  session=163940 shots=61-65 n_frames=5 time=174017-174022 behaviors={'fight': 5} avg_conf=0.82

Method A total events=5  (note: an event may contain both fight&harass frames)
pure-fight events=3 pure-harass events=1 mixed events=1

--- Method B: time-gap (hhmmss diff)>60s clustering (within session, sorted by time) ---
  session=160516 shots=9-9 n_frames=1 time=161808-161808 behaviors={'fight': 1} avg_conf=0.75
  session=163940 shots=23-24 n_frames=2 time=165345-165348 behaviors={'harass': 2} avg_conf=0.90
  session=163940 shots=10-11 n_frames=2 time=165946-165947 behaviors={'fight': 2} avg_conf=0.78
  session=163940 shots=46-46 n_frames=1 time=172936-172936 behaviors={'harass': 1} avg_conf=0.85
  session=163940 shots=36-37 n_frames=2 time=173751-173752 behaviors={'fight': 2} avg_conf=0.78
  session=163940 shots=61-65 n_frames=5 time=174017-174022 behaviors={'fight': 5} avg_conf=0.82

Method B total events=6
pure-fight events=4 pure-harass events=2 mixed events=0
```

### 校验输出

```
box_issues: 0
pair_idx_issues: 0
```

### 可视化脚本输出

```
flagged fight/harass frames: 13
none-sample pool size=153 (parsed-none available=153), sampled=10
done, wrote 23 files to /home/harvest/crayfish-fight/docs/vis/batch2_labeled
```

### 回传文件列表（Mac `docs/vis/batch2_labeled/`，rsync --delete，共 23 个文件）

```
FLAG_recamera_20260824_160516_shot_0009_161808_019943.jpg
FLAG_recamera_20260824_163940_shot_0010_165946_909799.jpg
FLAG_recamera_20260824_163940_shot_0011_165947_923184.jpg
FLAG_recamera_20260824_163940_shot_0023_165345_114922.jpg
FLAG_recamera_20260824_163940_shot_0024_165348_309184.jpg
FLAG_recamera_20260824_163940_shot_0036_173751_382516.jpg
FLAG_recamera_20260824_163940_shot_0037_173752_710519.jpg
FLAG_recamera_20260824_163940_shot_0046_172936_628440.jpg
FLAG_recamera_20260824_163940_shot_0061_174017_531864.jpg
FLAG_recamera_20260824_163940_shot_0062_174019_276353.jpg
FLAG_recamera_20260824_163940_shot_0063_174020_813448.jpg
FLAG_recamera_20260824_163940_shot_0064_174021_749275.jpg
FLAG_recamera_20260824_163940_shot_0065_174022_372749.jpg
NONE_recamera_20260824_160516_shot_0002_161336_775532.jpg
NONE_recamera_20260824_160516_shot_0003_161337_371233.jpg
NONE_recamera_20260824_160516_shot_0004_160903_599055.jpg
NONE_recamera_20260824_160516_shot_0014_161834_025179.jpg
NONE_recamera_20260824_160516_shot_0017_161902_433968.jpg
NONE_recamera_20260824_163940_shot_0013_164956_335556.jpg
NONE_recamera_20260824_163940_shot_0014_164956_936314.jpg
NONE_recamera_20260824_163940_shot_0017_165001_179039.jpg
NONE_recamera_20260824_163940_shot_0054_174007_916633.jpg
NONE_recamera_20260824_163940_shot_0068_174027_250670.jpg
```

（3 张 `NONE_*` 为覆盖前旧文件名，rsync 已删除：`shot_0005_161428_496438`、`shot_0013_162204_108629`、`shot_0014_162205_429258`，属正常随机抽样波动，非异常。）
