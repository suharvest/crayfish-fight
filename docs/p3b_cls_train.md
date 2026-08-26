# P3b 三数据集构建（检测 v1 / 性别分类 / 行为分类）（2026-08-24）

按客户标准（PLAN §3.2）拆成 3 个模型的训练数据。本轮只做**数据集构建与打包**，
三个模型的训练全部改在 vast.ai 执行（spark 同时在跑 VLM 标注，不混跑训练）。

产物（spark `~/crayfish-fight/data/`）：

| 数据集 | 目录 | tgz | 大小 | md5 |
|---|---|---|---|---|
| 检测 v1 | `data/yolo/v1/` | `data/yolo_v1_det.tgz` | 1,759,599,025 B（1.64 GiB） | `f7e4df7672b840317059b462e45d4a92` |
| 性别分类 | `data/cls/sex/` | `data/cls_sex.tgz` | 459,479,968 B（438 MiB） | `72fc14bc65dde698578b19a60b8a8715` |
| 行为分类 | `data/cls/behavior/` | `data/cls_behavior.tgz` | 92,680,642 B（88 MiB） | `9132f5769e7994bedceed80175e5dd51` |

三个 tgz 均 `tar czhf`（follow 软链），内部路径相对（`v1/...`、`sex/...`、`behavior/...`）。

构建脚本：`scripts/build_v1_det.py`、`scripts/build_cls_sex.py`、`scripts/build_cls_behavior.py`。

## 1. 检测数据集 v1

单类 `crayfish`，`data.yaml` 用相对路径（`train: train/images` / `val: val/images`，
ultralytics 会按 yaml 所在目录解析），nc=1。

现场框来自 `runs/vlm/site_full.jsonl`（v7 预标，box 0-1000 → 归一化 YOLO），
`quality != ok` 的 5 张 blurry 丢弃，2022 → 2017 张。

| split | 来源 | 张数 |
|---|---|---|
| train | site 163913 | 342 |
| train | site 164535 | 893 |
| train | site 171301 | 404 |
| train | **现场小计** | **1639**（框 4170） |
| train | sideview（v05 train 全量） | 2272 |
| train | v0_aquatest | 336 |
| train | v0_kmpgg | 334（该源 v05 train 只有 334，取完） |
| train | v0_udeep | 336 |
| train | **外部小计** | **3278 = 2×1639** |
| train | 背景负样本 neg | 713 |
| train | **合计** | **5630** |
| val | site 170109 | 378（框 883） |
| val | sideview | 247 |
| val | v0_aquatest | 392 |
| val | v0_kmpgg | 117 |
| val | v0_udeep | 748 |
| val | neg | 53 |
| val | **合计** | **1935** |

外部配比规则：sideview（与现场域最近）全保留 2272 张，剩余额度 1006 在
aquatest/kmpgg/udeep 之间轮询均分（seed 0），kmpgg 池子先取尽，余量回流到另两源。
v05 的 val 子集 1557 张原样进 v1 val，用于监控外部域不退化；现场 val 用整个
session 170109，与 train 的 3 个 session 完全隔离。

全量统计（`inspect_dataset.py`）：7565 图 / 18978 框，每图框数 mean 2.51 median 1
p90 4 max 42；无框图 1323 张（713+53 负样本 + VLM 判 0 只虾的帧）；
框宽 median 0.133、高 median 0.188、面积 median 0.025。

## 2. 性别分类数据集

`data/cls/sex/{train,val}/{male,female,unknown}`，crop = 单虾框外扩 10%，jpg q92，
命名 `<域>_<原图名>_<序号>.jpg`。

规则：VLM 来源 `sex_conf ≥ 0.6` 按 sex 入类，`sex_conf < 0.6` 或 `sex=unknown` → `unknown`；
aquatest 用文件名做人工 GT（名字含 `female` → female，否则 male，覆盖 `female_*`/`new_female*`/`New_female*`）。

| 域 | split | male | female | unknown |
|---|---|---|---|---|
| site | train | 2711 | 1437 | 29 |
| site | val（170109） | 708 | 178 | 0 |
| sideview | train | 2723 | 1151 | 50 |
| sideview | val（4 个 p2b val 视频） | 218 | 147 | 8 |
| aquatest | train | 923 | 1286 | — |
| aquatest | val（随机 15%，seed 0） | 165 | 240 | — |
| **合计** | **train** | **6357** | **3874** | **79** |
| **合计** | **val** | **1091** | **565** | **8** |

train 10310 / val 1664，总 11974 个 crop。sideview 有 39 条 crayfish 记录缺 `box` 字段，已跳过。

**类别不平衡与风险**

1. `unknown` 类几乎不存在（train 79 / val 8，占 0.7%）。v7 prompt 把 unknown 收窄到 0.45%
   （见 p3a §4.2），再叠加 conf ≥ 0.6 的阈值也只捞回 87 个样本。这个类基本训不动，
   val 上 8 张也没有统计意义。建议二选一：**(a) 只训 male/female 两类，
   部署时用 softmax 最大概率 < 阈值（例如 0.7）判 unknown**；(b) 若要保留三分类，
   得先人工标一批遮挡/模糊 crop 补到 ≥ 500 张。当前 tgz 里三个目录都保留，vast 上按 (a) 训时
   删掉 `unknown/` 即可。
2. male:female ≈ 1.64:1（train 6357:3874）。现场域更偏（2711:1437 ≈ 1.9:1），
   而唯一的人工 GT 域 aquatest 反过来是 0.72:1（923:1286）。
   现场的 male 偏多**尚未经人工核实**（p3a §4.5 已列为待核实项）——如果 VLM 系统性高估 male，
   这个偏差会被分类器学进去。建议 vast 训练时加 class weights 或对 female 过采样，
   并**分域报 val 准确率**：aquatest val（人工 GT）的数字才是可信基线，
   现场 val 的数字只是"与 VLM 银标签的一致率"。
3. 域差异大：aquatest 是俯拍白底整虾、site/sideview 是侧拍水下。建议 val 指标至少拆
   site / sideview / aquatest 三档看。

## 3. 行为分类数据集

`data/cls/behavior/{train,val}/{fight,harass,none}`，ROI = `pairs[].union_box` 外扩 15%。
`fight`/`harass` 要求 `behavior_conf ≥ 0.5`；`none` 在**各自 split 内**随机下采样到
3×(fight+harass)（seed 0）。

**事件分组切分**。现场是 1 fps 连续帧，若按"任意帧间隔 > 10 s 断开"分组，
每个 session 会整个并成 1 个事件（实测确实如此），切分就退化成按 session 切。
因此事件定义在**打斗帧**上：同一 session 内被判 fight 的帧，相邻间隔 ≤ 10 s 归为一个事件。

```
163913: 3 个 fight 事件
164535: 10 个   [(60508,60517),(60542,60550),(60562,60639),(60656,60656),(60763,60781),
                 (60845,60845),(60895,60895),(60989,60989),(61059,61059),(61070,61078)]  (单位: 当日秒)
170109: 3 个
171301: 5 个
```

val = session 170109 全部 + 164535 fight 事件按时间排序后的**最后 1/4**（10 → 最后 3 个事件：
`(60989,60989)`、`(61059,61059)`、`(61070,61078)`，各向外放宽 10 s 作为帧归属窗口）
+ sideview 的 4 个 p2b val 视频（BV1VfsHegEpd / Kj__FSbPM1E / me09rFLrFBc / kyppYeIPPdQ）。
其余进 train。170109 本身有 fight（5 对），所以"备用方案"未触发；仍按要求追加了
164535 的尾段事件，val 的 fight 才不至于只有 9 个 site 样本。

裁剪前的原始对数（conf 过滤后、none 下采样前）：

| split | 域 | fight | harass | none |
|---|---|---|---|---|
| train | site | 84 | 18 | 2208 |
| train | sideview | 37 | 42 | 1459 |
| val | site | 9 | 5 | 579 |
| val | sideview | 9 | 23 | 126 |

落盘后（none 已下采样）：

| split | fight | harass | none | 合计 |
|---|---|---|---|---|
| train | 121（site 84 + sv 37） | 60（site 18 + sv 42） | 543（site 331 + sv 212） | 724 |
| val | 18（site 9 + sv 9） | 28（site 5 + sv 23） | 138（site 118 + sv 20） | 184 |

**过拟合与可信度风险（这是三个数据集里最弱的一个）**

1. **正例绝对量太小**：train 只有 121 fight + 60 harass。yolo11n-cls 在 181 张正例上
   很容易记住背景（现场固定机位，蓝底 + 玻璃反射几乎不变），学到的可能是"这块区域出现过打斗"
   而不是姿态。缓解：强增广（HSV/翻转/旋转 + 随机裁剪）、冻结 backbone 只训 head、
   或直接用更小输入（128²）降容量。
2. **val 更小**：18 fight / 28 harass。单张样本 = 5.5% / 3.6% 的准确率跳变，
   val top1 的置信区间宽到没法比较两个 checkpoint。**别拿 val top1 选模型**，
   建议看每类 recall + 人工过一遍 val 的全部 46 个正例。
3. **同一事件内的帧高度冗余**：train 的 84 个 site fight 来自 7 个事件，
   等效独立样本约 7 个。事件分组已经保证不跨 split 泄漏，但也意味着
   "train fight 121 张"的信息量远低于 121。
4. **标签是 VLM 银标签，未经人工核实**。p3a §4.3 已指出 harass 召回偏保守
   （现场全量只有 23 对 = 1%），实际叠压帧大概率更多，即 `none` 里混着未被识别的 harass。
   这会直接压低 harass 的 recall 上限。
5. **两个域的正例分布相反**：site 的正例以 fight 为主（84:18），sideview 以 harass 为主（37:42）。
   分域报指标是必须的，合并的 top1 会被 none 主导（none 占 val 75%）。

结论：这版行为分类器只能当**摸底基线**，不能作为验收依据。要交付得先做
人工标注（至少把现场 4 个 session 里全部 fight/harass 候选帧过一遍，再补采一次现场数据）。

## 4. 训练（未执行，改在 vast.ai）

spark 侧本轮不跑训练。三个模型的训练命令与结果留空，待 vast.ai 上执行后回填：

- 检测 v1：`data/yolo_v1_det.tgz`，yolo11n/s，imgsz 640
- 性别分类：`data/cls_sex.tgz`，yolo11n-cls，imgsz 128
- 行为分类：`data/cls_behavior.tgz`，yolo11n-cls，imgsz 224

（原计划中"3 张客户示例图的行为预测"依赖训好的权重，一并挪到 vast 之后。
`data/samples/site_harass_mount_01.jpg` 的手工 ROI 可直接用 p3a 里 v7 输出的 union_box
`[290,600,661,836]`（0-1000 归一化坐标），外扩 15% 后裁剪。）

## 5. 样例可视化

每个数据集每类抽 6 张 val crop（seed 0）：`docs/vis/cls_samples/sex/{male,female,unknown}/`、
`docs/vis/cls_samples/behavior/{fight,harass,none}/`（共 36 张，已回拉到 Mac）。
`sex/unknown` 只有 8 张 val，抽了 6 张，全部来自 sideview。

## EVIDENCE

### 检测 v1 构建（`scripts/build_v1_det.py` 原始输出）

```
dropped: {'quality_blurry': 5}
site train images: 1639 external quota: 3278
== train total=5630
   _boxes_site: 4170
   neg: 713
   sideview: 2272
   site_163913: 342
   site_164535: 893
   site_171301: 404
   v0_aquatest: 336
   v0_kmpgg: 334
   v0_udeep: 336
== val total=1935
   _boxes_site: 883
   neg: 53
   sideview: 247
   site_170109: 378
   v0_aquatest: 392
   v0_kmpgg: 117
   v0_udeep: 748
```

### inspect_dataset.py data/yolo/v1（原始输出）

```
=== split: train (/home/harvest/crayfish-fight/data/yolo/v1/train/images) ===
图片数: 5630
标注框数: 15025
有标注的图片数: 4805/5630

=== split: val (/home/harvest/crayfish-fight/data/yolo/v1/val/images) ===
图片数: 1935
标注框数: 3953
有标注的图片数: 1437/1935

=== 总计 ===
总图片数: 7565
总标注框数: 18978
有标注的图片数: 6242
类别分布 (class_id: count): {'0': 18978}
每图框数分布: min=0 max=42 mean=2.51 median=1.00 p90=4.00
无标注框图片数: 1323
框宽度(归一化 0-1)分布: min=0.0172 max=1.0000 mean=0.1917 median=0.1330
框高度(归一化 0-1)分布: min=0.0141 max=1.0000 mean=0.2383 median=0.1880
框面积(归一化 0-1)分布: min=0.000703 max=0.995313 mean=0.067490 median=0.025255
```

`data/yolo/v1/data.yaml`：

```
train: train/images
val: val/images
nc: 1
names: ['crayfish']
```

### 性别数据集（`scripts/build_cls_sex.py` 原始输出）

```
aquatest/train {'female': 1286, 'male': 923}
aquatest/val {'female': 240, 'male': 165}
sideview {'bad_box': 39}
sideview/train {'male': 2723, 'female': 1151, 'unknown': 50}
sideview/val {'female': 147, 'unknown': 8, 'male': 218}
site/train {'male': 2711, 'female': 1437, 'unknown': 29}
site/val {'male': 708, 'female': 178}
=== TOTALS ===
train/male: 6357
train/female: 3874
train/unknown: 79
train total: 10310
val/male: 1091
val/female: 565
val/unknown: 8
val total: 1664
```

### 行为数据集（`scripts/build_cls_behavior.py` 原始输出）

```
[events] fight events per session: {'163913': 3, '164535': 10, '170109': 3, '171301': 5}
[events]   163913: [(60116, 60116), (60273, 60273), (60289, 60291)]
[events]   164535: [(60508, 60517), (60542, 60550), (60562, 60639), (60656, 60656), (60763, 60781), (60845, 60845), (60895, 60895), (60989, 60989), (61059, 61059), (61070, 61078)]
[events]   170109: [(61308, 61308), (61345, 61345), (61484, 61488)]
[events]   171301: [(62056, 62065), (62116, 62117), (62141, 62141), (62169, 62169), (62210, 62210)]
[events] 164535 fight events=10 -> val tail (last 3): [(60989, 60989), (61059, 61059), (61070, 61078)]
[raw pairs] {('train', 'none', 'site'): 2208, ('train', 'harass', 'site'): 18, ('train', 'fight', 'site'): 84, ('val', 'none', 'site'): 579, ('val', 'fight', 'site'): 9, ('val', 'harass', 'site'): 5, ('train', 'none', 'sideview'): 1459, ('val', 'none', 'sideview'): 126, ('train', 'fight', 'sideview'): 37, ('val', 'harass', 'sideview'): 23, ('val', 'fight', 'sideview'): 9, ('train', 'harass', 'sideview'): 42}
[sample] train: pos=181 none_pool=3667 none_keep=543
[sample] val: pos=46 none_pool=705 none_keep=138
train/fight/sideview 37
train/fight/site 84
train/harass/sideview 42
train/harass/site 18
train/none/sideview 212
train/none/site 331
val/fight/sideview 9
val/fight/site 9
val/harass/sideview 23
val/harass/site 5
val/none/sideview 20
val/none/site 118
=== TOTALS ===
train/fight: 121
train/harass: 60
train/none: 543
val/fight: 18
val/harass: 28
val/none: 138
```

目录复核：

```
data/cls/sex/train/female 3874
data/cls/sex/train/male 6357
data/cls/sex/train/unknown 79
data/cls/sex/val/female 565
data/cls/sex/val/male 1091
data/cls/sex/val/unknown 8
data/cls/behavior/train/fight 121
data/cls/behavior/train/harass 60
data/cls/behavior/train/none 543
data/cls/behavior/val/fight 18
data/cls/behavior/val/harass 28
data/cls/behavior/val/none 138
```

### 打包（原始输出）

```
$ tar czhf yolo_v1_det.tgz -C yolo v1
real	0m33.053s
$ tar czhf cls_sex.tgz -C cls sex && tar czhf cls_behavior.tgz -C cls behavior
-rw-rw-r-- 1 harvest harvest   92680642 Aug 24 05:37 cls_behavior.tgz
-rw-rw-r-- 1 harvest harvest  459479968 Aug 24 05:37 cls_sex.tgz
-rw-rw-r-- 1 harvest harvest 1759599025 Aug 24 05:33 yolo_v1_det.tgz
f7e4df7672b840317059b462e45d4a92  yolo_v1_det.tgz
72fc14bc65dde698578b19a60b8a8715  cls_sex.tgz
9132f5769e7994bedceed80175e5dd51  cls_behavior.tgz
467M	/home/harvest/crayfish-fight/data/cls/sex
91M	/home/harvest/crayfish-fight/data/cls/behavior
```

### 回拉文件列表（rsync 到 Mac）

```
docs/vis/cls_samples/behavior/fight/    6
docs/vis/cls_samples/behavior/harass/   6
docs/vis/cls_samples/behavior/none/     6
docs/vis/cls_samples/sex/female/        6
docs/vis/cls_samples/sex/male/          6
docs/vis/cls_samples/sex/unknown/       6
sent 767 bytes  received 2,317,149 bytes  1,545,277.33 bytes/sec
total size is 2,313,331  speedup is 1.00
```

脚本（Mac 与 spark 同步）：

```
scripts/build_v1_det.py
scripts/build_cls_sex.py
scripts/build_cls_behavior.py
```
