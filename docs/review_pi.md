# 螯虾数据/训练流水线 数据质量审核报告

审核人：独立审核（pi 会话） · 范围：只读，未修改任何文件 · 日期：2026-08

---

## 1. VLM 标注文件解析（runs/vlm/site_full.jsonl, runs/vlm/sideview_v6.jsonl）

### 1.1 总体

| 文件 | 行数 | 解析失败 | ok=false | crayfish 总数 | pairs 总数 |
|---|---|---|---|---|---|
| site_full.jsonl | 2022 | 0 | 0 | 5063 | 2903 |
| sideview_v6.jsonl | 2519 | 0（JSON 均合法，2 行 result=None） | 2 | 4371 | 1696 |

- **site_full.jsonl：全部通过。** 0 个框越界、0 个 x1<x2/y1<y2 违反、0 个 pairs 索引越界、0 个置信度异常。
- **sideview_v6.jsonl：39 个 `crayfish[i].box = null`**（39 个不同文件，见 1.4）；2 行 `ok=false` 且 `result=None`（raw 字段里有合法 JSON 文本，疑似模型输出解析失败）；pairs 索引与置信度均合法。

### 1.2 取值合法性

- sex ∈ {male, female, unknown}，无非法值。site_full：male 3421 / female 1619 / unknown 23；sideview_v6：male 2976 / female 1326 / unknown 30。
- behavior ∈ {none, harass, fight}，无非法值。site_full：none 2787 / harass 23 / fight 93；sideview_v6：none 1585 / harass 65 / fight 46。
- result 无多余键（只有 crayfish/pairs/quality）。

### 1.3 置信度分位数

| 分布 | p0 | p25 | p50 | p75 | p90 | p99 | p100 |
|---|---|---|---|---|---|---|---|
| site_full sex_conf (n=5063) | 0.30 | 0.75 | 0.80 | 0.90 | 0.90 | 0.95 | 0.95 |
| site_full behavior_conf (n=2903) | 0.10 | 0.90 | 0.90 | 0.90 | 0.90 | 0.90 | 0.95 |
| sideview_v6 sex_conf (n=4332) | 0.30 | 0.80 | 0.80 | 0.90 | 0.90 | 0.95 | 0.95 |
| sideview_v6 behavior_conf (n=1696) | 0.10 | 0.90 | 0.90 | 0.90 | 0.90 | 0.90 | 0.95 |

置信度呈离散台阶（0.3–0.95），低尾（p0=0.1 behavior_conf / 0.3 sex_conf）样本量小，可在阈值过滤时参考。

### 1.4 异常行清单（sideview_v6.jsonl）

**box=null（行号 / 文件 / 索引）：**
`_lw7Ke-zxpI`：529[4]、537[2]、530[4]、543[2]、542[2]、623[2]（6 个）
`k5AbGpVael0`：13[5]、161[4]、194[5]、166[7]、22[4]、306[5]、162[5]、20[4]、304[3]、195[4]、482[3]、165[9]、59[6]、483[2]、85[4]、61[6]、69[6]（17 个）
`mTcV6F6pmyg`：172[3]、169[3]、142[5]、173[3]、149[4]、170[3]、157[2]、158[3]、256[3]、260[3]、176[5]、148[2]、261[3]、407[2]、422[2]、147[6]（16 个）

集中在 3 个 YouTube 视频，推测是这些画面里 VLM 对部分个体只给了 sex 没给框（这些条目 sex_conf 0.5–0.9 不等）。

**ok=false / result=None（2 行）：** 行 1933 `k5AbGpVael0_21.jpg`、行 2094 `me09rFLrFBc_394.jpg`，raw 中有合法 JSON 前缀，属解析失败而非模型未返回。

---

## 2. 泄漏检查

### 2.1 behavior：同 session 跨 train/val（确认泄漏）

文件名解析出 3 个 train session（163913 / 164535 / 171301）和 2 个 val session（164535 / 170109）。**`recamera_20260823_164535` 同时出现在 train（263 帧，shot 2–895）和 val（22 帧，shot 639–743），shot 区间互相交错。**

逐帧最近邻距离（shot 序号差，约等于秒数）：

| val 帧（类别） | 最近 train 帧（类别） | shot 距离 |
|---|---|---|
| shot_0639 (none) | shot_0638 (none) | **1** |
| shot_0743 (none) | shot_0751 (none) | 8 |
| shot_0740 (none) | shot_0751 (none) | 11 |
| shot_0739 (none) | shot_0751 (none) | 12 |
| shot_0738 (fight) | shot_0751 (none) | 13 |
| 其余 16 帧 | — | 15–29 |

- 严格的"fight 连续段跨 split"未发生：train fight 段为 168–177 / 202–299 / 316 / 423–441 / 505 / 555，val fight 为 649、719–738，互不重叠（最近间隔 94 shot）。
- 但 **val none@639 与 train none@638 仅差 1 秒，是事实上的近似重复帧跨 split**；val 的 fight@719–738 段的前后背景帧（693、751）都在 train。val 指标会偏乐观。
- sideview（`sv_` 前缀，train 291 / val 52 帧）：train 16 个视频 id、val 4 个，**交集为 0，无泄漏**。

### 2.2 sex 数据集附加检查（超出任务单，顺带验证）

- site session：train 3 个、val 1 个（170109），**无共享 session**。
- sideview 视频 id：train 22 个、val 4 个，**交集为 0**。

---

## 3. sex 数据集计数与 aquatest 前缀

### 3.1 计数核对

| 目录 | 实际 | 报告数字 | 结果 |
|---|---|---|---|
| train/male | 6357 | 6357 | ✅ |
| train/female | 3874 | 3874 | ✅ |
| val/male | 1091 | 1091 | ✅ |
| val/female | 565 | 565 | ✅ |
| train/unknown | 79 | 未报告 | ⚠️ 多出 |
| val/unknown | 8 | 未报告 | ⚠️ 多出 |

四类数字全部吻合；但存在报告未提及的 `unknown` 类（87 张），需确认训练脚本是三分类还是把它排除了。

### 3.2 aquatest 前缀一致性

- 抽 20 个 aquatest 文件 + 全量扫描 2614 个：**真实性别不一致 0 个**。
- 命名有 4 种模式（`new_maleN` 1088、`new_femaleN` 858、`female_N` 501、`New_female_N` 167），前缀中的性别 token 与所在目录全部一致。

---

## 4. YOLO 检测数据集（data/yolo/v1）

- `data.yaml`：`nc: 1, names: ['crayfish']`，train/val 相对路径正确。
- 图片/标签：train 5630/5630、val 1935/1935，**一一对应，无缺失、无孤儿**。
- **空标签（负样本）：train 825（14.7%）、val 498（25.7%）**。val 负样本占比明显高于 train，评估 mAP 时需注意。
- 抽 30 个标签文件（93 框）：全部合法（class=0、5 列、坐标 0–1、w/h>0）。
- 全量扫描 7565 个标签、18978 个框：**0 违规**。

---

## 5. 结论（按严重度排序）

1. **【高】behavior 数据 train/val 泄漏**：session `recamera_20260823_164535` 被按帧切分到两侧，val none@639 与 train none@638 仅差 1 秒，22 个 val 帧的最近 train 帧距离均 ≤29 shot。行为分类的 val 指标不可信。
   - **修复**：按 session（或按打斗事件段）整体划分 train/val——把 val 的 164535 帧全部并入 train，从 val-only 的 170109 或新采集 session 补 val；至少保证同 session 不跨 split。
2. **【中】sideview_v6.jsonl 39 条 box=null + 2 条 result=None**：集中在 `_lw7Ke-zxpI` / `k5AbGpVael0` / `mTcV6F6pmyg` 三个视频。
   - **修复**：下游生成 crop/标签时显式过滤 `box is None` 的个体（确认 scripts/ 里已有此过滤，没有则补）；2 条 result=None 可对 raw 字段做一次补救解析或重跑这 2 张图。
3. **【低】sex 的 unknown 类（79/8）未在报告数字中体现**：确认训练配置是否将其作为第三类或排除，并在文档中写明。
4. **【提示】YOLO val 负样本占比 25.7% vs train 14.7%**：分布不均，建议说明原因或重新分层。
5. **通过项**：site_full.jsonl 零异常；sex/sideview 的视频 id 与 site session 均无跨 split；aquatest 前缀 0 不一致；YOLO 标签格式全量合法。

---

## 附：关键命令与输出摘要

```bash
# 1. JSONL 校验（逐行 json.loads，框范围/顺序、pairs 索引、取值集合、置信度分位数）
uv run python <validate_jsonl.py>
# site_full: lines=2022 ok_false=0 bad_json=0 crayfish=5063 pairs=2903 box_issues=0 pair_issues=0 conf_issues=0
# sideview_v6: lines=2519 ok_false=2 crayfish=4371 pairs=1696 box_issues=39(全部 box=None) pair_issues=0
# sex_conf p50=0.80 p99=0.95；behavior_conf p25-p90 均=0.90

# 2. behavior 泄漏：解析 site_(session)_shot_(N)，train/val 各建 (session,shot) 集合
# exact (src,session,shot) 碰撞 = 0；共享 session = recamera_20260823_164535
#   train shots 2-895 (n=263) vs val shots 639-743 (n=22) -> OVERLAP
# val none@639 <-> train none@638 dist=1（逐帧最近邻表见 §2.1）
# train fight 段: (168,177)(202,299)(316)(423,441)(505)(555)；val fight: (649)(719,738) 不重叠
# sideview sv_ 视频 id: train 16 个 ∩ val 4 个 = ∅；sex sideview: train 22 ∩ val 4 = ∅

# 3. sex 计数
ls data/cls/sex/train/male | wc -l   # 6357 ✅ / female 3874 ✅ / val 1091 ✅ 565 ✅ / unknown 79、8（未报告）
# aquatest 前缀：2614 个全扫，性别 token 与目录不一致 = 0

# 4. YOLO
cat data/yolo/v1/data.yaml   # nc:1 names:['crayfish']
# train images/labels 5630/5630，val 1935/1935，comm -3 无差异
# 空标签: train 825 (14.7%)，val 498 (25.7%)
# 30 抽样 93 框 0 违规；全量 7565 文件 18978 框 bad=0
```
