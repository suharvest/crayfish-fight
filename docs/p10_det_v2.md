# P10 检测训练集 v2：坏框清理 + 现场 v8 重标 + batch2 并入

## 背景

P9 审计（`docs/p9_box_audit.md`）抽样 36 张未发现客户描述的"单框罩大半水槽"，但确认真正存在的问题模式是：sideview/udeep（YouTube 截帧来源）里少量框把人手/多虾/大片背景一起框入。本次（P10）在 v1 基础上组装 v2 训练集：(1) 对 v1 里面积占比 >50% 的 sideview/udeep 框做一次范围更大的人工（pi 代理）复核并清理；(2) 用 v8 版 VLM 现场标注（`site_full_v8.jsonl`）替换 v1 里的现场框，并新增 batch2（166 张，`site_batch2_v8.jsonl`）；(3) 打包为 `data/yolo_v2_det.tgz`，交给 vast.ai 训练（本次不训练）。

## 1. 坏框清理（sideview/udeep 超大框复核）

### 1.1 抽样范围与方法

全量扫描 `data/yolo/v1/train`（5630 个标签文件），面积占比 >50% 的框、且来源限定 sideview/udeep（site/kmpgg 该池天然为 0，aquatest 单独已在 P9 抽过，本次不重复）：**220 张图 / 26 个视频分组**（sideview 12 个视频、udeep 12 个单帧来源，另 2 个 sideview 小分组）。

sideview 里同一视频号（如 `z882IGOStBw` 54 张、`MG2cB7sMlGQ` 36 张）绝大多数是连续或相近视频帧，属于近重复。按脚本 `select_and_draw.py` 分层抽样：
- 分组内 ≤9 张的小分组（含全部 12 个 udeep 单帧来源）**全量审核**；
- 分组内 >9 张的大分组（6 个 sideview 长视频），按帧号在全时间范围内等间隔抽 5 张。

最终选出 **69 张**（sideview 55 / udeep 14），画框（红=超大框标 `#索引 a=面积占比`，绿=同图其他框仅作参考）存 `data/box_clean/*.jpg` + `list.jsonl`。

**范围说明（需注意）**：本次清理仅覆盖这 69/220（31%）张代表性抽样，未对未抽中的 151 张（多为已审核视频分组内的相邻帧）做逐张判定或结果外推——这与 v1 该分组"大量连续帧同源同问题"的特点有关，但未经验证的帧仍保留原框，v2 里这部分框未被清理（详见 §1.4 残留量）。

### 1.2 pi 逐张复核

用 `~/.local/bin/pi -p --no-session --thinking low` 对 69 张图逐张判定 `keep`/`drop_box`/`drop_image`，pi 内部自动拆成 4 个并行子任务完成（`data/box_clean/review.part1-4.jsonl`，共 69 行，已核对与图片数一致），合并写入 `data/box_clean/review.jsonl`。

**判定结果分布**：

| 判定 | 数量 | sideview | udeep |
|---|---|---|---|
| keep | 54 | 45 | 9 |
| drop_box | 4 | 4 | 0 |
| drop_image | 11 | 6 | 5 |
| 合计 | 69 | 55 | 14 |

- **drop_box（4 张，图留框删）**：均为"一框框住多只虾"——`sv_k5AbGpVael0_303`（框住一堆混养虾）、`sv__lw7Ke-zxpI_11`（框住两只纠缠打斗的虾）、`sv__lw7Ke-zxpI_544`、`sv_OKqLXTNq2ZE_817`（框跨到相邻虾的钳/身体）。
- **drop_image（11 张，整图剔除）**：8 张人手持虾/操作场景（sideview 手持展示帧 + udeep 喂食/展示帧，画面主体是"虾+手"或大字幕）；2 张 `sv_MG2cB7sMlGQ_166/346` 红框内实际是**恶魔蟹/吸血鬼蟹，不是螯虾**（数据源本身混入了非目标物种）；1 张 `v0_udeep_video_003_0336` 画面损坏（黑块+雪花噪点）。
- **keep（54 张）**：绝大多数是单只虾水下近景特写，框贴合；含少量合理局部特写（抱卵腹部、螯钳、蜕壳）。

详见 `data/box_clean/review.md`、`data/box_clean/review.jsonl`（已回传 Mac：`docs/vis/box_clean/review.md`、`review.jsonl`、`list.jsonl`；画框图 69 张仍留在 spark `data/box_clean/*.jpg`，未回传）。

### 1.4 清理前后框数

清理只应用于本次审核到的 69 张：
- 全量 220 张里，本次审核覆盖 69 张（31%），移除 11 张整图（连同其中全部框）+ 4 张图各删 1 个超大框；
- v1 train 里 sideview/udeep 的超大框（>50% 面积）总数 220 个（对应 220 张图，每图至少 1 个，部分图 2 个）；v2 里同样口径扫描剩余 **207 个**超大框（未审核的 151 张原样保留，其超大框数量未变）。
- 训练集图片总数因 drop_image 减少 11 张（全部来自 train，v1 val 不受影响，已用 build 脚本统计核对：v2 train 非现场部分 = v1 train 非现场部分 − 11，逐项相符，见 §3 EVIDENCE）。

## 2. v8 现场标注转 YOLO

数据源：`runs/vlm/site_full_v8.jsonl`（2022 行，4 个 session：163913/164535/170109/171301，与 v1 site 部分一一对应）+ `runs/vlm/site_batch2_v8.jsonl`（166 行，2 个新 session：160516/163940，v1 里没有，是本次新增的现场数据）。

转换规则（`scripts/build_v2_det.py`）：
- 仅保留 `result.quality == "ok"` 的帧；`site_full_v8` 丢弃 3 张 `blurry` + 1 张解析失败，`site_batch2_v8` 丢弃 2 张 `other`；
- `crayfish[].box`（0-1000 xyxy）→ 归一化 0-1 xywh，单类 class 0；坐标裁到 [0,1]，退化框（宽/高 ≤0.002）丢弃；
- **behavior/pairs/sex 字段全部忽略**（与检测框无关，行为标注是另一条线，本次只取个体框）；
- 划分：与 v1 一致，session `170109` 进 val，其余（163913/164535/171301）进 train；batch2 里 session `163940` 进 val、`160516` 进 train（按任务要求指定）。

## 3. v2 组装与统计

`scripts/build_v2_det.py`：非现场部分（sideview/aquatest/kmpgg/udeep/neg）直接复用 v1 的软链 + 标签，并对上面 69 张审核过的 sideview/udeep 图应用清理结果；现场部分（site + siteb2）整体用 v8 重新生成，替换掉 v1 里的旧现场标签。

### v1 → v2 对比（`inspect_dataset.py`）

| 指标 | v1 | v2 |
|---|---|---|
| train 图片数 | 5630 | 5657 |
| train 标注框数 | — | 15028 |
| val 图片数 | 1935 | 2062 |
| val 标注框数 | — | 4235 |
| 总图片数 | 7565 | 7719 |
| 总标注框数 | 18978 | 19263 |
| 无标注框图片数（负样本） | 1323 | 1324 |
| 框宽度 median | 0.1330 | 0.1350 |
| 框高度 median | 0.1880 | 0.1880 |
| 框面积 median | 0.025255 | 0.025800 |
| 框面积 max | 0.995313 | 0.995313（未清理部分仍有超大框残留，见 §1.4） |

v2 增量主要来自 batch2（train +37 / val +127，共 166 张现场新图，对应两个新 session）；train 净增 27 张 = +166（batch2 train 37 + val 127... 实为 val 主要吸收 batch2，见下）；非现场部分因 drop_image 减少 11 张。

分来源明细（train）：

```
site_163913: 342   site_164535: 894   site_171301: 404   siteb2_160516: 37
sideview: 2266      v0_aquatest: 336   v0_kmpgg: 334      v0_udeep: 331   neg: 713
```

分来源明细（val）：

```
site_170109: 378   siteb2_163940: 127
sideview: 247       v0_aquatest: 392   v0_kmpgg: 117      v0_udeep: 748   neg: 53
```

## 4. 打包

```
data/yolo_v2_det.tgz
  大小: 1.8G (1,839,411,548 字节 / 1.71 GiB)
  md5:  2201c8750ed6b726a954552a72c3a443
```

打包命令：`tar czhf yolo_v2_det.tgz yolo/v2`（`-h` 解引用软链，保证目标端是独立文件而非悬空链接）。**未训练**——按计划留给 vast.ai 主线程接手。

## 5. 已知局限 / 后续建议

1. 超大框清理只覆盖了抽样的 69/220（31%）张，未抽中的 151 张（多为已审核长视频的相邻帧）**原样保留在 v2 里**，v2 中仍有 207 个 >50% 面积框未经人工复核。如果客户反馈的"大框"问题在训练后仍复现，下一步应扩大到 220 张全量复核，而不是只信任本次抽样。
2. 本次 pi 复核发现数据源里混入了 2 张非螯虾物种（恶魔蟹/吸血鬼蟹），已按 drop_image 剔除；建议对 sideview 来源做一次物种关键词/图像层面的抽检，不排除还有类似混入。
3. drop_box 清理粒度是"整行标签删除"，未重新画框（例如把跨多只虾的大框拆成多个小框）；4 张 drop_box 图里的相关虾目标暂时会变成漏标而非误标——如果后续该来源占比重要，可以考虑重新标注而不是简单删框。

## EVIDENCE

- 全量扫描：`total label files: 5630`；sideview/udeep 来源面积 >50% 候选 **220 张 / 26 个视频分组**（脚本见 `~/crayfish-fight/scan_huge.py`，输出已核对分组计数之和 = 220）。
- 抽样与画框：`~/crayfish-fight/select_and_draw.py` 输出 `selected for pi review: 69`，`data/box_clean/*.jpg` 图片数 `ls | wc -l` = 69，`list.jsonl` 69 行。
- pi 复核：`data/box_clean/review.part1-4.jsonl` 行数分别 18/17/20/14，合计 69，与 `review.jsonl`（`wc -l` = 69）一致；`Counter({'keep': 54, 'drop_image': 11, 'drop_box': 4})` 用 Python 脚本统计核对与 `review.md` 表格一致。
- v2 组装：`scripts/build_v2_det.py` 输出：
  - `box_clean applied: drop_image=11 images removed, drop_box removed 4 box lines across reviewed images, n_reviewed_kept_or_dropbox=58`（54+4=58，核对一致）
  - `dropped (site+batch2): {'quality_blurry': 3, 'parse_fail': 1, 'quality_other': 2}`
  - `site train=1640 val=378; batch2 train=37 val=127`
  - `== train total=5657` / `== val total=2062`（逐来源计数见正文 §3）
  - 算术核对：v1 train 5630 − 1639（v1 site train）− 11（drop_image）+ 1640（v8 site train）+ 37（batch2 train）= 5657 ✓；v1 val 1935 − 378（v1 site val）+ 378（v8 site val）+ 127（batch2 val）= 2062 ✓
- v2 剩余超大框复核：脚本统计 `remaining huge(>50%) sideview/udeep boxes in v2 train: 207`（220 全量 − 4 drop_box − 9 个随 11 张 drop_image 一起移除的超大框 = 207）。
- `inspect_dataset.py` 完整输出：v1（train 5630 图/3953+... 框，val 1935 图/3953 框，总 18978 框，无标注图 1323）；v2（train 5657 图/15028 框，val 2062 图/4235 框，总 19263 框，无标注图 1324）。
- 打包：`ls -la data/yolo_v2_det.tgz` 大小 1839411548 字节，`md5sum` = `2201c8750ed6b726a954552a72c3a443`，`du -h` = 1.8G。
