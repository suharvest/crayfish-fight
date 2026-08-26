# P3a 现场侧拍数据准备与 VLM 预标（2026-08-24）

数据：`data/site/site_1080/` 2022 张 1080p（4K 原图缩放），4 个 session，1 张/秒，
固定机位隔玻璃侧拍蓝底水槽。
模型：`Qwen3.5-35B-A3B-FP8`（spark 本机 vLLM，`http://127.0.0.1:8000/v1`），
temperature=0，`enable_thinking=false`，每请求 1 张图。

## 1. 解压与去重

解压后目录里混入了 macOS 打包产生的 2022 个 `._*` AppleDouble 文件（`find`
数出 4044 个"jpg"），已删除，真实图片 2022 张。

每 session 原始张数：

| session | 原始 | pHash thr2 keep | pHash thr6 keep |
|---|---|---|---|
| 163913 | 342 | 42 | 2 |
| 164535 | 896 | 20 | 0 |
| 170109 | 379 | 36 | 0 |
| 171301 | 405 | 22 | 1 |
| **合计** | **2022** | **120** | **3** |

`data/meta/site_dedup.json` = thr2 的逐图记录（`path` / `hash` / `group` / `keep`），
汇总另存 `data/meta/site_dedup_summary_t2.json` 与 `..._t6.json`。

**pHash 去重在这份数据上不可用。** thr2 把 2022 张压成 120 张，thr6 压成 3 张
（2022 张全部落进 3 个组）。原因是场景几乎完全静态：画面上半部是实验室在玻璃上的镜面反射，
下半部是大片纯蓝槽底，虾体只占很小面积，8x8 DCT 的低频分量基本不随虾的移动改变；再加上
`dedup.py` 用 union-find 做传递闭包，连续帧一帧一帧串起来会把整个 session 并成一个组。

后续处理据此调整：**全量预标直接跑全部 2022 张**，不使用 keep 集（120 张不足以覆盖行为事件）。
真要抽稀应改用「按时间步长抽帧」或「只对前景 ROI 区域算哈希」，不要用整图 pHash。

## 2. Prompt 迭代（v6 → v7）

多任务 schema（一次请求同时出检测框 + 性别 + 对级行为 + 质量）：

```
{"crayfish":[{"box":[x1,y1,x2,y2],"sex":"male|female|unknown","sex_conf":0-1,"size":"large|medium|small"}],
 "pairs":[{"a":i,"b":j,"behavior":"fight|harass|none","behavior_conf":0-1,"union_box":[...],"reason":"..."}],
 "quality":"ok|blurry|no_crayfish|other"}
```

迭代集：4 个 session 各 15 张（seed 0）+ 3 张客户示例 = 63 张（`data/meta/site_s60.txt`）。

| 版本 | 解析成功 | male/female/unknown | fight/harass/none (pairs) | 3 张客户示例 |
|---|---|---|---|---|
| v6 | 63/63 | 49 / 0 / 99 | 4 / 0 / 75 | fight ✅、harass ❌、性别 ❌ |
| v7 | 63/63 | 108 / 44 / 1 | 2 / 4 / 72 | 全部 ✅ |

v6 的两个系统性错误：

1. **`female` 一次都没输出**。提示词里"分不清就 unknown 不要猜"被过度执行，
   连清晰完整的个体也给 unknown（sex_conf 0.1-0.3）。
2. **真实叠压被"透视重叠 = none"这条规则吸收**。客户的 harass 示例被判成 `none`，
   理由写的是 "perspective overlap, bodies not oriented toward each other, no contact"。

v7 的三处改动：加固定机位场景先验（上半部是玻璃反射的房间，那里永远没有虾）；
性别改成"在本图内做相对比较"，`unknown` 收窄到真的看不见螯足/身体的情况，
并要求"宁可给 best guess + 低 sex_conf"；harass 提到最前面先判，补侧视叠压线索
（体轴上下叠置、上面那只的腿压在下面那只背甲上、两条体轴呈 T/X），
并把透视重叠规则限定为"仅在无身体接触且无上下叠置时适用"。

细节与提示词原文见 `docs/vlm_prompt_log.md` 新增章节。

### 3 张客户示例上的判定（v7）

| 示例 | 客户标签 | v7 输出 | 是否一致 |
|---|---|---|---|
| `site_fight_facing_01_annot.jpg` | fight，图上红色对级框 | 2 只 male（0.9/0.9），pair fight conf 0.8，union_box [432,560,856,856] 与客户红框基本重合 | ✅ |
| `site_harass_mount_01.jpg` | harass（一只骑背） | 3 只（female/female/male），pair(1,2) harass conf 0.9，"large male mounted on top of the smaller female's back" | ✅ |
| `site_nofight_sex_boxes_annot.jpg` | 两红框 male + 一绿框 female，无行为 | female(0.6, small) + male(0.9, large) + male(0.8, large)，唯一 pair 行为 none conf 0.9 | ✅ |

63 张可视化（male 红 / female 绿 / unknown 灰；fight 橙 / harass 紫 union 框，`none` 不画）：
`docs/vis/site_v6/`。

## 3. 全量预标

v7，并发 32，`enable_thinking=false`。

| 数据集 | 张数 | 吞吐 | 解析成功 | 输出 |
|---|---|---|---|---|
| 现场 `data/site/site_1080` | 2022 | 0.53 img/s（1080p） | 2022/2022 | `runs/vlm/site_full.jsonl` |
| 公开侧拍 `data/yolo/sideview_v1/images` | 2519 | 0.67 img/s（640²） | 2517/2519 | `runs/vlm/sideview_v6.jsonl` |

**跑的是现场全部 2022 张，不是 dedup keep 集**（原因见 §1：keep 集只有 120 张）。
keep 集是这 2022 张的子集，需要时可用 `data/meta/site_dedup.json` 的 `keep` 字段筛出来。

### 现场 2022 张

- 性别：male 3421 / female 1619 / unknown 23（unknown 占 0.45%）
- 行为 pairs：none 2787 / fight 93 / harass 23（fight+harass 占列出对的 4.0%）
- quality：ok 2017 / blurry 5
- 每图虾数：1 只 66、2 只 946、3 只 949、4 只 48、5 只 12、6 只 1
- 解析失败 0

| session | 张数 | male | female | unknown | fight | harass | none | quality |
|---|---|---|---|---|---|---|---|---|
| 163913 | 342 | 544 | 260 | 3 | 5 | 5 | 411 | ok 342 |
| 164535 | 896 | 1548 | 870 | 19 | 76 | 10 | 1391 | ok 893 / blurry 3 |
| 170109 | 379 | 708 | 178 | 0 | 5 | 3 | 514 | ok 378 / blurry 1 |
| 171301 | 405 | 621 | 311 | 1 | 7 | 5 | 471 | ok 404 / blurry 1 |

fight 高度集中在 session 164535（76/93），且时间戳连续（shot_0251-0258、0282-0283 等），
说明是同一次打斗被逐秒拍成多帧——**做训练集时必须按事件分组切 train/val，不能逐帧随机划分**。

### 公开侧拍 2519 张

- 性别：male 3004 / female 1337 / unknown 30
- 行为 pairs：none 1585 / fight 46 / harass 65
- quality：ok 2407 / no_crayfish 71 / other 35 / blurry 4
- 每图虾数：0 只 71、1 只 1493、2 只 517、3 只 176、4 只 139，长尾到 17 只
- 解析失败 2/2519

这批一半以上是单虾帧（1493/2519），能提供成对样本的只有约 1000 张。

### 高置信样本

`runs/vlm/site_full.jsonl` 的 fight / harass 各前 20（按 `behavior_conf`）见本文 EVIDENCE 段。
现场 fight top20 集中在 164535 的 shot_0222-0283 与 171301 的 shot_0069-0182；
harass top20 分布在 4 个 session。
公开侧拍 fight top20 主要来自 `_lw7Ke-zxpI`、`OP-B0_Ecs3o`、`qVwmJY5_Tjw` 三段视频，
harass top20 主要来自 `e1TVJYBpBAk`、`OKqLXTNq2ZE`、`me09rFLrFBc`。

可视化抽样（fight 10 + harass 10 + 全对均为 none 的 10 张）：`docs/vis/site_full_samples/`（30 张）。

## 4. 发现的问题

1. **整图 pHash 去重在固定机位数据上失效**（§1）。thr2 2022→120，thr6 2022→3。
   后续要抽稀只能按时间步长，或只对下半部前景区域算哈希。
2. **v6 里"分不清就 unknown"会让模型完全不输出 `female`**。改成"图内相对比较 + 宁可低
   置信度也给判断"后 female 占比 32%（现场 1619/5063）。反过来 v7 的 `unknown` 只剩 0.45%，
   **存在把被遮挡个体强行判性别的风险**，人工抽检要优先看 `sex_conf < 0.5` 的条目。
3. **"透视前后重叠 = none"这条规则会吃掉真实的叠压（harass）**。v6 把客户的 harass 示例
   判成 none，理由原文就是 "perspective overlap"。v7 把该规则限定为"仅在无身体接触且无上下
   叠置时适用"，并把 harass 提到最前面先判，才修好。现场全量 harass 只有 23 对（1%），
   仍偏保守，实际骚扰帧数大概率多于此，**召回需要人工抽检核实**。
4. **透视重叠本身判 none 是有效的**：客户 nofight 示例里两只前后错开的虾被判 none，
   reason 明确写 "perspective overlap, different sharpness, no contact"；60 张现场样本里
   none 占 72/78 对，没有出现"靠近就报 fight"的过报。
5. **性别分布偏 male**（现场 68% male / 32% female）。样本图目视确认体型大、螯足粗的确实多，
   但 male 被高估的可能性没有排除——需要人工在 100 张上核一遍性别，再决定要不要在 prompt
   里加"female 在本槽中约占 X%"的先验。
6. **同一事件的连续帧高度冗余**（fight 93 对里 164535 占 76）。训练集划分必须按事件/时段分组。
7. 现场帧上半部是实验室在玻璃上的镜面反射，v6 偶有把反射鬼影当个体；v7 加了场景先验后，
   63 张抽样里没再看到明显的反射误检，但没有做全量统计，**需核实**。

## 后续建议

- 人工抽检 100-200 张（重点：`sex_conf<0.5` 的性别、全部 116 对 fight/harass、随机 50 对 none），
  校正后再定 v8 或直接进训练。
- 现场 + 公开侧拍合并可得 fight 139 对 / harass 88 对的银标签，作为行为分类器 v1 的正例池；
  none 负例池按"透视重叠"与"只是靠近"分开采样。
- 检测框可直接转 YOLO 单类 `crayfish` 标签（现场 5063 框 + 公开 4371 框）训 v1 检测器。

## EVIDENCE

### 解压与 AppleDouble

```
$ find site_1080 -name "*.jpg" | wc -l
4044
$ ls -la | head -5
-rwxr-xr-x 1 harvest harvest    163 Aug 24 02:20 ._.
-rw-r--r-- 1 harvest harvest    163 Aug 24 02:20 ._recamera_20260823_163913_shot_0001_163918_933454.jpg
$ find . -name "._*" -delete && ls -1 *.jpg | wc -l
2022
$ ls -1 *.jpg | sed -E "s/.*recamera_[0-9]+_([0-9]+)_shot.*/\1/" | sort | uniq -c
    342 163913
    896 164535
    379 170109
    405 171301
```

### dedup 原始输出（threshold 2）

```
[scan] site_1080: 2022 images
[phash] computing 2022 hashes with 8 workers
[phash] done. failed=0
[group] union-find ...
=== SUMMARY ===
{
  "threshold": 2,
  "datasets": {
    "site_1080": {
      "total": 2022,
      "hash_failed": 0,
      "groups_total": 120,
      "dup_groups": 21,
      "dup_images": 1902,
      "kept_after_dedup": 120
    }
  },
  "cross": {"cross_dataset_groups": 0, "images_in_cross_groups": 0}
}
```

### dedup 原始输出（threshold 6，参考）

```
=== SUMMARY ===
{
  "threshold": 6,
  "datasets": {
    "site_1080": {
      "total": 2022,
      "hash_failed": 0,
      "groups_total": 3,
      "dup_groups": 1,
      "dup_images": 2019,
      "kept_after_dedup": 3
    }
  },
  "cross": {"cross_dataset_groups": 0, "images_in_cross_groups": 0}
}
```

### 每 session keep 数

```
t2 total 2022 keep 120
   163913: 342 -> 42
   164535: 896 -> 20
   170109: 379 -> 36
   171301: 405 -> 22
t6 total 2022 keep 3
   163913: 342 -> 2
   164535: 896 -> 0
   170109: 379 -> 0
   171301: 405 -> 1
```

### 抽样列表构建

```
session 163913: pool=342 take=15
session 164535: pool=896 take=15
session 170109: pool=379 take=15
session 171301: pool=405 take=15
selected=63 -> data/meta/site_s60.txt
```

### v6 在 63 张上的统计（原始输出）

```
=== THROUGHPUT prompt=v6 n=63 conc=16 wall=132.2s rate=0.476 img/s parsed_ok=63/63 ===
total=63 parse_ok=63 parse_fail=0
sex: {'unknown': 99, 'male': 49}
behavior(pairs): {'none': 75, 'fight': 4}
quality: {'ok': 63}
crayfish_per_image: {1: 2, 2: 41, 3: 17, 4: 2, 5: 1}
-- session 163913: n=15 sex={'unknown': 21, 'male': 9} beh={'none': 14} q={'ok': 15}
-- session 164535: n=15 sex={'male': 11, 'unknown': 31} beh={'none': 21, 'fight': 2} q={'ok': 15}
-- session 170109: n=15 sex={'unknown': 26, 'male': 10} beh={'none': 20, 'fight': 1} q={'ok': 15}
-- session 171301: n=15 sex={'male': 17, 'unknown': 15} beh={'none': 17} q={'ok': 15}
-- session all(3 张客户示例): n=3 sex={'male': 2, 'unknown': 6} beh={'fight': 1, 'none': 3} q={'ok': 3}
```

v6 三张客户示例原始 JSON：

```
site_fight_facing_01_annot.jpg
{"crayfish": [{"box": [435,560,620,850], "sex": "male", "sex_conf": 0.85, "size": "medium"}, {"box": [565,580,855,855], "sex": "male", "sex_conf": 0.8, "size": "large"}], "pairs": [{"a": 0, "b": 1, "behavior": "fight", "behavior_conf": 0.9, "union_box": [435,560,855,855], "reason": "claws locked, heads facing each other"}], "quality": "ok"}

site_harass_mount_01.jpg
{"crayfish": [{"box": [207,562,315,778], "sex": "unknown", "sex_conf": 0.2, "size": "medium"}, {"box": [290,652,562,836], "sex": "unknown", "sex_conf": 0.3, "size": "medium"}, {"box": [455,600,661,808], "sex": "unknown", "sex_conf": 0.3, "size": "medium"}], "pairs": [{"a": 1, "b": 2, "behavior": "none", "behavior_conf": 0.8, "union_box": [290,600,661,836], "reason": "perspective overlap, bodies not oriented toward each other, no contact"}], "quality": "ok"}

site_nofight_sex_boxes_annot.jpg
{"crayfish": [{"box": [74,650,185,892], "sex": "unknown", "sex_conf": 0.1, "size": "small"}, {"box": [178,626,446,875], "sex": "unknown", "sex_conf": 0.3, "size": "medium"}, {"box": [790,738,996,919], "sex": "unknown", "sex_conf": 0.2, "size": "medium"}], "pairs": [{"a": 0, "b": 1, "behavior": "none", "behavior_conf": 0.9, "union_box": [74,626,446,892], "reason": "perspective overlap, different sharpness, no contact"}, {"a": 1, "b": 2, "behavior": "none", "behavior_conf": 0.9, "union_box": [178,626,996,919], "reason": "far apart, no interaction"}], "quality": "ok"}
```

### v7 在 63 张上的统计（原始输出）

```
=== THROUGHPUT prompt=v7 n=63 conc=24 wall=118.8s rate=0.530 img/s parsed_ok=63/63 ===
total=63 parse_ok=63 parse_fail=0
sex: {'male': 108, 'female': 44, 'unknown': 1}
behavior(pairs): {'none': 72, 'harass': 4, 'fight': 2}
quality: {'ok': 62, 'blurry': 1}
crayfish_per_image: {1: 1, 2: 39, 3: 19, 4: 3, 5: 1}
-- session 163913: n=15 sex={'male': 22, 'female': 10} beh={'none': 14, 'harass': 1} q={'ok': 15}
-- session 164535: n=15 sex={'male': 30, 'female': 14, 'unknown': 1} beh={'none': 22, 'fight': 1} q={'ok': 15}
-- session 170109: n=15 sex={'male': 28, 'female': 8} beh={'none': 21, 'harass': 1} q={'ok': 15}
-- session 171301: n=15 sex={'male': 23, 'female': 9} beh={'none': 14, 'harass': 1} q={'ok': 14, 'blurry': 1}
-- session all(3 张客户示例): n=3 sex={'male': 5, 'female': 3} beh={'fight': 1, 'none': 1, 'harass': 1} q={'ok': 3}
```

v7 三张客户示例原始 JSON：

```
site_fight_facing_01_annot.jpg
{"crayfish": [{"box": [432,560,620,856], "sex": "male", "sex_conf": 0.9, "size": "large"}, {"box": [565,560,856,856], "sex": "male", "sex_conf": 0.9, "size": "large"}], "pairs": [{"a": 0, "b": 1, "behavior": "fight", "behavior_conf": 0.8, "union_box": [432,560,856,856], "reason": "Two males facing each other with claws raised and locked in a fighting stance."}], "quality": "ok"}

site_nofight_sex_boxes_annot.jpg
{"crayfish": [{"box": [73,650,185,893], "sex": "female", "sex_conf": 0.6, "size": "small"}, {"box": [178,627,467,875], "sex": "male", "sex_conf": 0.9, "size": "large"}, {"box": [770,700,998,925], "sex": "male", "sex_conf": 0.8, "size": "large"}], "pairs": [{"a": 0, "b": 1, "behavior": "none", "behavior_conf": 0.9, "union_box": [73,627,467,893], "reason": "Animals near each other but no body contact or stacking."}], "quality": "ok"}

site_harass_mount_01.jpg
{"crayfish": [{"box": [207,562,315,776], "sex": "female", "sex_conf": 0.7, "size": "small"}, {"box": [290,653,562,836], "sex": "female", "sex_conf": 0.7, "size": "small"}, {"box": [455,600,661,808], "sex": "male", "sex_conf": 0.8, "size": "large"}], "pairs": [{"a": 1, "b": 2, "behavior": "harass", "behavior_conf": 0.9, "union_box": [290,600,661,836], "reason": "Large male is physically mounted on top of the smaller female's back."}], "quality": "ok"}
```

### 全量统计（原始输出）

```
===== SITE FULL STATS =====
total=2022 parse_ok=2022 parse_fail=0
sex: {'male': 3421, 'female': 1619, 'unknown': 23}
behavior(pairs): {'none': 2787, 'harass': 23, 'fight': 93}
quality: {'ok': 2017, 'blurry': 5}
crayfish_per_image: {1: 66, 2: 946, 3: 949, 4: 48, 5: 12, 6: 1}
-- session 163913: n=342 sex={'male': 544, 'female': 260, 'unknown': 3} beh={'none': 411, 'harass': 5, 'fight': 5} q={'ok': 342}
-- session 164535: n=896 sex={'male': 1548, 'female': 870, 'unknown': 19} beh={'none': 1391, 'fight': 76, 'harass': 10} q={'ok': 893, 'blurry': 3}
-- session 170109: n=379 sex={'male': 708, 'female': 178} beh={'none': 514, 'fight': 5, 'harass': 3} q={'ok': 378, 'blurry': 1}
-- session 171301: n=405 sex={'male': 621, 'female': 311, 'unknown': 1} beh={'none': 471, 'harass': 5, 'fight': 7} q={'ok': 404, 'blurry': 1}

===== SIDEVIEW STATS =====
=== THROUGHPUT prompt=v7 n=2519 conc=32 wall=3751.5s rate=0.671 img/s parsed_ok=2517/2519 ===
total=2519 parse_ok=2517 parse_fail=2
sex: {'male': 3004, 'female': 1337, 'unknown': 30}
behavior(pairs): {'none': 1585, 'fight': 46, 'harass': 65}
quality: {'ok': 2407, 'no_crayfish': 71, 'other': 35, 'blurry': 4}
crayfish_per_image: {0: 71, 1: 1493, 2: 517, 3: 176, 4: 139, 5: 61, 6: 28, 7: 10, 8: 9, 9: 4, 10: 3, 12: 4, 14: 1, 17: 1}
```

### 现场 fight top 20（conf / path / reason 截断）

```
0.9   site_1080/recamera_20260823_164535_shot_0283_165023_513089.jpg  Two large males facing head-to-head with claws raised and locked
0.9   ..._164535_shot_0282_165022_508366.jpg   Two large males facing head-to-head with claws locked in aggressive
0.9   ..._164535_shot_0258_164958_510079.jpg   Two large males facing head-to-head with claws raised and locked
0.9   ..._164535_shot_0256_164956_506156.jpg   Two large males facing head-to-head with claws raised and locked
0.9   ..._164535_shot_0254_164954_508148.jpg   Two males facing head-to-head with claws raised and locked
0.9   ..._164535_shot_0253_164953_506215.jpg   Two large males facing head-to-head with claws locked in aggression.
0.9   ..._164535_shot_0251_164951_506444.jpg   Two large males facing head-to-head with claws locked
0.9   ..._164535_shot_0224_164924_510886.jpg   Two large males facing head-to-head with claws raised and locked
0.9   ..._164535_shot_0222_164922_505869.jpg   Two large males facing head-to-head with claws locked
0.85  ..._171301_shot_0182_171609_605838.jpg   Two males facing each other with claws locked in a fighting posture.
0.85  ..._171301_shot_0154_171541_602265.jpg   Two large males facing each other with claws raised and locked
0.85  ..._171301_shot_0130_171517_603608.jpg   Two large males facing each other with claws raised
0.85  ..._171301_shot_0129_171516_623127.jpg   Two large males facing each other with claws raised
0.85  ..._171301_shot_0078_171425_625583.jpg   Two males facing each other with claws raised and locked
0.85  ..._171301_shot_0069_171416_608424.jpg   Two large males facing each other with claws raised and locked
0.85  ..._170109_shot_0190_170448_616221.jpg   Two males facing head-to-head with claws raised and locked
0.85  ..._170109_shot_0189_170447_617548.jpg   Two large males facing each other with claws raised and locked
0.85  ..._170109_shot_0186_170444_625085.jpg   Two males facing head-to-head with claws raised and locked
0.85  ..._170109_shot_0047_170225_624713.jpg   Two animals facing head-to-head with claws raised and locked
0.85  ..._164535_shot_0738_165758_522794.jpg   Two large males facing each other with claws raised and locked
```

### 现场 harass top 20

```
0.9   ..._164535_shot_0373_165153_506301.jpg   One animal is physically stacked on top of the other's back.
0.9   ..._163913_shot_0201_164238_942379.jpg   Large male is physically mounted on top of the smaller female
0.9   ..._163913_shot_0146_164143_934102.jpg   One crayfish is physically stacked on top of the other's back.
0.9   ..._163913_shot_0145_164142_931405.jpg   One crayfish is physically stacked on top of the other's back.
0.85  ..._171301_shot_0036_171343_611738.jpg   One animal is stacked on top of the other, body contact visible.
0.85  ..._171301_shot_0033_171340_619670.jpg   Smaller female body is physically stacked on top of the larger male's
0.85  ..._171301_shot_0017_171324_609878.jpg   Male is physically on top of the smaller female, stacked vertically.
0.85  ..._171301_shot_0016_171323_624234.jpg   Large male body stacked on top of smaller female body
0.85  ..._170109_shot_0318_170656_622114.jpg   Animal 3 is stacked on top of animal 2, climbing onto its back.
0.85  ..._170109_shot_0196_170454_614166.jpg   One male is physically mounted on top of the other male's back.
0.85  ..._170109_shot_0170_170428_612823.jpg   Smaller animal is physically on top of the larger animal's back
0.85  ..._164535_shot_0856_165956_510045.jpg   One crayfish is physically mounted on top of the other's back.
0.85  ..._164535_shot_0722_165742_526018.jpg   One animal is physically climbing on top of the other's back.
0.85  ..._164535_shot_0721_165741_525998.jpg   One crayfish is physically mounted on top of the other's back.
0.85  ..._164535_shot_0612_165552_506078.jpg   One crayfish is physically mounted on top of the other's back.
0.85  ..._164535_shot_0419_165239_506204.jpg   Male is mounted on top of female, bodies stacked vertically.
0.85  ..._164535_shot_0248_164948_506692.jpg   Male is mounted on top of female, bodies stacked vertically
0.85  ..._164535_shot_0179_164839_504002.jpg   Large male is climbing on top of the medium male
0.8   ..._164535_shot_0637_165617_506480.jpg   Smaller animal stacked on top of larger male's back
0.8   ..._164535_shot_0500_165400_511752.jpg   Large male is physically on top of smaller female, stacked bodies.
```

### 公开侧拍 fight / harass top 20（路径相对 `data/yolo/sideview_v1/images/`）

```
fight : OP-B0_Ecs3o_5/25/24/23/6/4, qVwmJY5_Tjw_323/322/321/320, mTcV6F6pmyg_780,
        e1TVJYBpBAk_118/117, _lw7Ke-zxpI_549/547/546/545/514/513/416
harass: Kj__FSbPM1E_325 (0.95), me09rFLrFBc_396/395, kyppYeIPPdQ_57, k5AbGpVael0_187,
        e1TVJYBpBAk_252/250/249/248/247/236/235, _lw7Ke-zxpI_529/520/391/13,
        OKqLXTNq2ZE_846/845/844, NvbWAmxpI2A_52
```

### 可视化回传（rsync 文件列表）

`docs/vis/site_v6/`（63 张，v7 结果）：4 个 session 各 15 张 + 3 张客户示例。

`docs/vis/site_full_samples/`（30 张，fight 10 + harass 10 + none 10，seed 0）：

```
recamera_20260823_163913_shot_0093_164050_956372.jpg
recamera_20260823_163913_shot_0146_164143_934102.jpg
recamera_20260823_164535_shot_0168_164828_513230.jpg
recamera_20260823_164535_shot_0179_164839_504002.jpg
recamera_20260823_164535_shot_0230_164930_506596.jpg
recamera_20260823_164535_shot_0253_164953_506215.jpg
recamera_20260823_164535_shot_0271_165011_513068.jpg
recamera_20260823_164535_shot_0282_165022_508366.jpg
recamera_20260823_164535_shot_0285_165025_511311.jpg
recamera_20260823_164535_shot_0287_165027_512256.jpg
recamera_20260823_164535_shot_0288_165028_507298.jpg
recamera_20260823_164535_shot_0299_165039_507170.jpg
recamera_20260823_164535_shot_0329_165109_507434.jpg
recamera_20260823_164535_shot_0373_165153_506301.jpg
recamera_20260823_164535_shot_0419_165239_506204.jpg
recamera_20260823_164535_shot_0424_165244_512657.jpg
recamera_20260823_164535_shot_0500_165400_511752.jpg
recamera_20260823_164535_shot_0628_165608_513557.jpg
recamera_20260823_164535_shot_0670_165650_508330.jpg
recamera_20260823_164535_shot_0706_165726_495464.jpg
recamera_20260823_164535_shot_0721_165741_525998.jpg
recamera_20260823_164535_shot_0722_165742_526018.jpg
recamera_20260823_164535_shot_0852_165952_507348.jpg
recamera_20260823_170109_shot_0002_170140_603196.jpg
recamera_20260823_170109_shot_0170_170428_612823.jpg
recamera_20260823_170109_shot_0196_170454_614166.jpg
recamera_20260823_171301_shot_0134_171521_617815.jpg
recamera_20260823_171301_shot_0179_171606_609557.jpg
recamera_20260823_171301_shot_0256_171723_594796.jpg
recamera_20260823_171301_shot_0376_171923_618258.jpg

sent 597 bytes  received 8,864,587 bytes  5,910,122.67 bytes/sec
```

### spark 侧新增/修改的文件

```
scripts/prompts_site.py       V6 / V7 原文 + SITE_PROMPTS
scripts/prompts.py            末尾追加 from prompts_site import SITE_PROMPTS; PROMPTS.update(...)
scripts/make_site_samples.py  按 session 分层抽样
scripts/vis_site.py           多任务 JSON 可视化（性别着色 + 行为 union 框）
scripts/stats_site.py         多任务 JSON 统计
scripts/run_full.sh           全量跑批入口
data/meta/site_dedup.json     thr2 逐图去重记录
data/meta/site_dedup_summary_t2.json / _t6.json
runs/vlm/site_s63_v6.jsonl / site_s63_v7.jsonl
runs/vlm/site_full.jsonl      2022 行
runs/vlm/sideview_v6.jsonl    2519 行
```

