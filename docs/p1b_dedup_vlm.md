# P1b：公开数据集去重 + VLM 抽检与提示词迭代

设备：spark（用户 harvest），项目 `~/crayfish-fight/`（uv 管理）。
本轮新增依赖：`imagehash 4.3.2`、`openai 3.3.1`（连带 scipy / pywavelets / pydantic）。
新增脚本（均在 `~/crayfish-fight/scripts/`）：`dedup.py`、`make_samples.py`、`prompts.py`、`vlm_check.py`、`eval_vlm.py`、`vis_boxes.py`。
**全程未删除、未移动任何图片。**

## A. pHash 去重统计

方法：`imagehash.phash(hash_size=8)`（64 bit），numpy 打包做全对全汉明距，`dist ≤ threshold` 建边后并查集连通分量成组，组内按路径排序第一张 `keep=true`。
纳入 3 个数据集：`rf_aquatest`(22115) / `rf_kmpgg`(688) / `udeep`(5962)，共 28765 张，pHash 全部计算成功（0 失败）。

### 阈值 6（任务指定）

| 数据集 | 总数 | 组数 | 含≥2 张的组 | 冗余图片数 | 去重后剩余 | 冗余率 |
|---|---|---|---|---|---|---|
| rf_aquatest | 22115 | 389 | 236 | 21726 | **389** | 98.2% |
| rf_kmpgg | 688 | 139 | 79 | 549 | **139** | 79.8% |
| udeep | 5962 | 5024 | 225 | 938 | **5024** | 15.7% |
| 跨集 | — | 0 个跨集组 | — | 0 | — | — |

### 阈值 2（对照，用于判断上表是否被"链式合并"放大）

| 数据集 | 总数 | 组数 | 去重后剩余 | 冗余率 |
|---|---|---|---|---|
| rf_aquatest | 22115 | 2709 | **2709** | 87.8% |
| rf_kmpgg | 688 | 451 | **451** | 34.4% |
| udeep | 5962 | 5382 | **5382** | 9.7% |
| 跨集 | — | 0 个跨集组 | — | — |

### 读法与结论

- **rf_aquatest 的 22115 张实际信息量极低**。阈值 6 下只剩 389 组，阈值 2 下也只剩 2709 组。这个集是"单只螯虾腹面朝上放在白色方槽里俯拍"的固定机位序列，同一只虾的连拍帧之间 pHash 差异本来就小。即便按最严的阈值 2 算，也有 87.8% 是近重复。**把它当 22k 张独立样本用于训练检测器会严重高估数据量**，实际可用的独立场景在 2.7k 量级以内，且全部是白槽单虾腹面视角，与最终部署场景（蓝底水槽、俯/侧拍、多只）域差距大。
- **rf_kmpgg 688 张里也有大量连续帧**（`ezgif-frame-XXX` 命名即从 gif/视频抽帧）。阈值 2 下剩 451 张（34.4% 冗余），阈值 6 下剩 139 张。做 train/val 划分时必须**按组划分而不是按图随机划分**，否则同一视频的帧会同时出现在训练和验证集，验证指标虚高。
- **udeep 冗余最低**（阈值 6 下 15.7%，阈值 2 下 9.7%），说明它的抽帧步长较大，是三者里最"值钱"的。注意 udeep train 含 3 倍增广，增广帧之间 pHash 差异被旋转/翻转拉开，pHash 抓不到——**几何增广造成的重复需要靠文件名前缀（同一 `.rf.` 前的原图名）而不是 pHash 来识别**，这一点本轮没做。
- **跨数据集重复为 0**（两个阈值下都是 0 组），三个集来源互不重叠，可以直接合并。
- 阈值 6 的连通分量存在传递链式合并（A~B、B~C 但 A 与 C 距离 >6 也会并成一组），所以阈值 6 的"组数"是去重强度的下界。建议**实际去重用阈值 2**，阈值 6 只作为"这个集有多同质"的指标。

产物：`data/meta/rf_aquatest_dedup.json` / `rf_kmpgg_dedup.json` / `udeep_dedup.json`（每张图 `path` / `hash` / `group` / `keep`），汇总 `data/meta/dedup_summary.json`（阈值 6）、`data/meta/thr2/dedup_summary.json`（阈值 2）、`data/meta/dedup_summary_2ds.json`（udeep 解压前的两集版本）。

## B. VLM 抽检与提示词迭代

模型 `Qwen3.5-35B-A3B-FP8`，`temperature=0`，`max_tokens=2048`，每请求 1 张图（base64 data URL），
`chat_template_kwargs={"enable_thinking": false}` 关闭思维链（实测比默认略快且 JSON 更干净）。
输出 schema：`{"crayfish_count", "boxes"(0-1000 归一化整体框), "quality", "notes"}`。
评测：VLM 框与 YOLO GT 框按 IoU 降序贪心匹配，阈值 0.5。

三版提示词原文与逐版改动记录在 `docs/vlm_prompt_log.md`。

### rf_kmpgg 50 张（seed=0，`data/meta/kmpgg_s50.txt`，含 train/valid/test）

| 版本 | precision | recall | F1 | mean IoU (matched) | count 完全一致率 | TP/FP/FN | JSON 解析 |
|---|---|---|---|---|---|---|---|
| v1 | 0.8260 | 0.8624 | 0.8438 | 0.8160 | 0.22 | 802/169/128 | 50/50 |
| **v2** | **0.8412** | **0.8656** | **0.8532** | 0.8148 | 0.14 | 805/152/125 | 50/50 |
| v3 | 0.8472 | 0.8409 | 0.8440 | 0.8153 | 0.26 | 782/141/148 | 50/50 |

- v1→v2 的改动（贴紧要求、排除触须、禁止合并重叠个体、负例清单、隔水拍摄的影子/倒影提示）把 FP 从 169 降到 152，precision +1.5pt，recall 基本不动。
- v2→v3 再加"3x3 网格系统扫描 + 尺寸/数量先验 + 坐标顺序重复强调"后，模型变保守：预测总数从 940 降到 923，precision 再 +0.6pt，但 recall 掉 2.5pt，F1 与 v2 持平。
- 三版的 mean IoU 都稳定在 0.815，**框的定位精度不是提示词能再推动的部分**。
- 选 **v2 为最佳版**（F1 与 recall 均最高）。

**未达到扩全量的门槛**：任务约定 recall ≥ 0.9 且 mean IoU ≥ 0.7 才跑 688 全量。mean IoU 0.815 达标，recall 0.866 不达标，因此**停在 50 张，没有跑全量 688**。

原因分析（看 `data/vis/kmpgg_v1|v2|v3/` 的画框图，绿=GT 红=VLM）：

1. **GT 本身有明显噪声，构成 recall 的天花板。** `IMG_750`（GT=16）里多个绿框与虾体整体错位（框在空水面上），红框反而贴合虾；这类 GT 框不可能被任何正确预测匹配上，直接计入 FN + FP。`IMG_50`（GT=37）画面里可数出的虾明显多于 37，v1 给出 61 个框，多出的相当一部分是 GT 漏标的真虾——被当成 FP 罚了。
2. **密集堆叠是主要失效模式。** 50 张的 GT 平均每图 18.6 只，最密的到 41 只。虾体交叠成堆时，VLM 会把一只拆成两框或把两只并成一框，IoU 卡在 0.5 附近来回跳。worst-10 全部是 GT ≥ 15 的密集图。
3. **计数不可靠。** count 完全一致率最高才 0.26，密集图上 VLM 与 GT 都不可信，`crayfish_count` 不适合作为质量指标。

这与 PLAN §2.1 的预判一致：**不要让 VLM 从零画框做密集场景的检测标注**。可行路径是 v0 检测器出框、VLM 只做"框里是不是虾 / 漏没漏"的校验；或者只把 VLM 用于稀疏场景（本项目的实际部署场景是水槽里 2 只虾，属于稀疏，见下面 udeep 的结果）。

### rf_aquatest 50 张（seed=0，`data/meta/aquatest_s50.txt`）

该集没有整体框 GT（只有性别特征点的小框），只评 count 与 quality：

- `crayfish_count`：**50/50 全部为 1**，与"每图单只"的预期完全一致。
- `quality`：**50/50 全部 `ok`**，没有模糊/过曝/无虾。
- JSON 解析 50/50。
- 目视 `docs/vis/aquatest/`（12 张）：红框（VLM 整体框）稳定包住虾体、双螯与尾扇，个别图把伸展的螯尖切掉一点；绿框（GT）是躯干中部的小框，确认 aquatest 标的是**腹面性别特征区**（虾是腹面朝上摆在白色方槽里俯拍，不是背面）。

结论：**aquatest 的整体框可以用 VLM 直接补标**，这个场景对 VLM 是最简单的一档（单只、高对比、背景干净）。但结合 A 节的去重结果，值得补标的只有去重后的几百到 2.7k 张。

### udeep valid 50 张（seed=0，`data/meta/udeep_valid_s50.txt`，第二域验证）

用最佳版 v2，GT 三类合并为单类 crayfish：

| 指标 | 值 |
|---|---|
| precision | 0.4844 |
| recall | 0.8857 |
| F1 | 0.6263 |
| mean IoU (matched) | 0.7673 |
| count 完全一致率 | 0.76 |
| TP/FP/FN | 31/33/4 |
| quality 分布 | ok 18 / blurry 18 / no_crayfish 7 / other 7 |

- **recall 0.886 与 kmpgg 接近，mean IoU 0.767 也过关**，但 precision 只有 0.48：50 张里 GT 总共才 35 个框，VLM 给了 64 个。
- FP 集中在两类图上：(a) `video_003_*` 的浑浊水下帧，VLM 在石头/水草/阴影上多框出 4-12 个"虾"（worst-10 前 5 名全是这类）；(b) 若干 GT 为空的 YouTube 抽帧（讲解镜头、手持镜头），VLM 仍给 1 个框。
- 反过来 FN 只有 4 个，说明**漏检不是问题，误检才是**。
- quality 字段在这个域上开始起作用：36% 判 blurry、14% 判 no_crayfish，与"水下视频帧质量参差"相符，可以直接用 `quality != ok` 做一道筛图。

### 吞吐

| 任务 | 并发 | 张数 | 墙钟 | 吞吐 |
|---|---|---|---|---|
| kmpgg 50，prompt v2 | 8 | 50 | 129.8s | 0.385 img/s |
| kmpgg 50，prompt v3 | 8 | 50 | 125.6s | 0.398 img/s |
| aquatest 50，prompt v2 | 8 | 50 | 25.9s | 1.933 img/s |
| udeep valid 50，prompt v2 | 16 | 50 | 29.4s | 1.701 img/s |

并发 16 跑通、无失败、无重试。吞吐差异主要来自**输出 token 数**而不是并发度：kmpgg 每图要输出 10-40 个框，aquatest 只输出 1 个框，快 5 倍。按 kmpgg 这种密集图算，688 张全量约需 30 分钟（并发 8）；按 aquatest 这种单虾图算，去重后 2709 张约需 25 分钟。

### 下一步建议

1. 去重按阈值 2 的 `keep` 字段落地，并**按 group 而不是按图**做 train/val 划分。
2. aquatest：用 v2 提示词给去重后的图批量补整体框，人工抽检 5%，作为 YOLO 单类检测器的一部分训练数据（但注意它的域是白槽腹面单虾）。
3. kmpgg / udeep：不要用 VLM 从零画框。改成 PLAN §2.1 的校验模式——先用 aquatest + udeep GT 训一个 v0 检测器，再让 VLM 判"这个框对不对 / 这图还漏了几只"。
4. udeep 的 3 倍几何增广重复需要用文件名（`.rf.` 前的原图名）识别，pHash 抓不到，另开一步。
5. 本项目实际场景（水槽 2 只虾）密度远低于 kmpgg，VLM 直接画框在这个密度上大概率可用——等设备端采到真实帧后，在真实帧上重跑一次这套评测再定。

---

## EVIDENCE

### A1. 去重汇总原始输出（阈值 6，3 个数据集）

```
$ cat /home/harvest/crayfish-fight/data/meta/dedup_summary.json
{
  "threshold": 6,
  "datasets": {
    "rf_aquatest": {
      "total": 22115,
      "hash_failed": 0,
      "groups_total": 389,
      "dup_groups": 236,
      "dup_images": 21726,
      "kept_after_dedup": 389
    },
    "rf_kmpgg": {
      "total": 688,
      "hash_failed": 0,
      "groups_total": 139,
      "dup_groups": 79,
      "dup_images": 549,
      "kept_after_dedup": 139
    },
    "udeep": {
      "total": 5962,
      "hash_failed": 0,
      "groups_total": 5024,
      "dup_groups": 225,
      "dup_images": 938,
      "kept_after_dedup": 5024
    }
  },
  "cross": {
    "cross_dataset_groups": 0,
    "images_in_cross_groups": 0
  }
}
```

### A2. 去重汇总原始输出（阈值 2 对照）

```
$ cat /home/harvest/crayfish-fight/data/meta/thr2/dedup_summary.json
{
  "threshold": 2,
  "datasets": {
    "rf_aquatest": {"total": 22115, "hash_failed": 0, "groups_total": 2709, "dup_groups": 1860, "dup_images": 19406, "kept_after_dedup": 2709},
    "rf_kmpgg":    {"total": 688,   "hash_failed": 0, "groups_total": 451,  "dup_groups": 102,  "dup_images": 237,   "kept_after_dedup": 451},
    "udeep":       {"total": 5962,  "hash_failed": 0, "groups_total": 5382, "dup_groups": 204,  "dup_images": 580,   "kept_after_dedup": 5382}
  },
  "cross": {"cross_dataset_groups": 0, "images_in_cross_groups": 0}
}
```

### A3. 抽样列表生成原始输出

```
total=688   selected=50  -> data/meta/kmpgg_s50.txt
total=22115 selected=50  -> data/meta/aquatest_s50.txt
total=688   selected=688 -> data/meta/kmpgg_all.txt
total=496   selected=50  -> data/meta/udeep_valid_s50.txt
```

### B1. prompt v1 eval 原始输出（rf_kmpgg 50）

```
{
  "tag": "kmpgg_s50_v1",
  "jsonl": "runs/vlm/kmpgg_s50_v1.jsonl",
  "images": 50,
  "parsed_ok": 50,
  "quality_dist": {"ok": 50},
  "pred_count_hist": {"9":3,"10":2,"11":5,"12":2,"13":2,"14":3,"15":7,"18":2,"19":2,"20":4,"21":1,"23":6,"24":4,"28":3,"29":2,"42":2},
  "mean_pred_count": 18.68,
  "iou_thr": 0.5,
  "TP": 802,
  "FP": 169,
  "FN": 128,
  "precision": 0.826,
  "recall": 0.8624,
  "f1": 0.8438,
  "mean_iou_matched": 0.816,
  "count_exact_acc": 0.22,
  "count_evaluated": 50
}
--- worst 10 images ---
{"image": "data/public/rf_kmpgg/valid/images/IMG_50_jpg.rf.5c30bed4e7ecda366f166fda0632757b.jpg", "n_pred": 61, "n_gt": 37, "matched": 30}
{"image": "data/public/rf_kmpgg/train/images/IMG_519_jpg.rf.a436c3d7c30e3ada2e1493a32384563f.jpg", "n_pred": 29, "n_gt": 27, "matched": 14}
{"image": "data/public/rf_kmpgg/valid/images/IMG_39_jpg.rf.878b7e83d38e769316d730292c62edf9.jpg", "n_pred": 41, "n_gt": 41, "matched": 30}
{"image": "data/public/rf_kmpgg/train/images/IMG_750_jpg.rf.a78135423fb51769e0c344c45c2c5d9c.jpg", "n_pred": 15, "n_gt": 16, "matched": 9}
{"image": "data/public/rf_kmpgg/train/images/IMG_199_jpg.rf.e6fc4460d450f2cc3b3f6dc2767a73af.jpg", "n_pred": 23, "n_gt": 21, "matched": 17}
{"image": "data/public/rf_kmpgg/train/images/IMG_64_jpg.rf.1fc5567236d2ea91fdf4db3ae77d67a5.jpg", "n_pred": 21, "n_gt": 17, "matched": 15}
{"image": "data/public/rf_kmpgg/train/images/IMG_509_jpg.rf.ada03d1d85da5c8b63b6521b368366f8.jpg", "n_pred": 28, "n_gt": 29, "matched": 23}
{"image": "data/public/rf_kmpgg/valid/images/ezgif-frame-043_jpg.rf.f6cd9127aa1fad139265529f98783a50.jpg", "n_pred": 12, "n_gt": 15, "matched": 9}
{"image": "data/public/rf_kmpgg/train/images/IMG_284_jpg.rf.01469f6134f8f88dfbc42a80789b6917.jpg", "n_pred": 20, "n_gt": 17, "matched": 15}
{"image": "data/public/rf_kmpgg/train/images/IMG_458_jpg.rf.0a8ac6a0f5dc171e8c75cf739b789a76.jpg", "n_pred": 29, "n_gt": 33, "matched": 28}
wrote 50 images to data/vis/kmpgg_v1
```

### B2. prompt v2 eval 原始输出（rf_kmpgg 50）

```
=== EVAL v2 ===
{
  "tag": "kmpgg_s50_v2",
  "jsonl": "runs/vlm/kmpgg_s50_v2.jsonl",
  "images": 50,
  "parsed_ok": 50,
  "quality_dist": {"ok": 50},
  "pred_count_hist": {"8":1,"10":3,"11":6,"12":2,"13":2,"14":4,"15":6,"17":1,"19":2,"20":3,"21":1,"22":1,"23":6,"24":5,"28":4,"32":1,"38":1,"42":1},
  "mean_pred_count": 18.8,
  "iou_thr": 0.5,
  "TP": 805,
  "FP": 152,
  "FN": 125,
  "precision": 0.8412,
  "recall": 0.8656,
  "f1": 0.8532,
  "mean_iou_matched": 0.8148,
  "count_exact_acc": 0.14,
  "count_evaluated": 50
}
--- worst 10 images ---
{"image": "data/public/rf_kmpgg/valid/images/IMG_50_jpg.rf.5c30bed4e7ecda366f166fda0632757b.jpg", "n_pred": 43, "n_gt": 37, "matched": 27}
{"image": "data/public/rf_kmpgg/valid/images/IMG_39_jpg.rf.878b7e83d38e769316d730292c62edf9.jpg", "n_pred": 38, "n_gt": 41, "matched": 30}
{"image": "data/public/rf_kmpgg/train/images/IMG_64_jpg.rf.1fc5567236d2ea91fdf4db3ae77d67a5.jpg", "n_pred": 23, "n_gt": 17, "matched": 15}
{"image": "data/public/rf_kmpgg/train/images/IMG_519_jpg.rf.a436c3d7c30e3ada2e1493a32384563f.jpg", "n_pred": 28, "n_gt": 27, "matched": 21}
{"image": "data/public/rf_kmpgg/train/images/IMG_750_jpg.rf.a78135423fb51769e0c344c45c2c5d9c.jpg", "n_pred": 15, "n_gt": 16, "matched": 9}
{"image": "data/public/rf_kmpgg/test/images/IMG_503_jpg.rf.018c579e2ecd56fcc96ae26a44fae556.jpg", "n_pred": 28, "n_gt": 31, "matched": 25}
{"image": "data/public/rf_kmpgg/train/images/IMG_509_jpg.rf.ada03d1d85da5c8b63b6521b368366f8.jpg", "n_pred": 28, "n_gt": 29, "matched": 23}
{"image": "data/public/rf_kmpgg/valid/images/ezgif-frame-043_jpg.rf.f6cd9127aa1fad139265529f98783a50.jpg", "n_pred": 12, "n_gt": 15, "matched": 9}
{"image": "data/public/rf_kmpgg/valid/images/IMG_449_jpg.rf.a88ba61d6768d259b3fc35861f492871.jpg", "n_pred": 32, "n_gt": 28, "matched": 26}
{"image": "data/public/rf_kmpgg/train/images/IMG_284_jpg.rf.01469f6134f8f88dfbc42a80789b6917.jpg", "n_pred": 20, "n_gt": 17, "matched": 15}
wrote 50 images to data/vis/kmpgg_v2
```

### B3. prompt v3 eval 原始输出（rf_kmpgg 50）

```
{
  "tag": "kmpgg_s50_v3",
  "pred_count_hist": {"9":2,"10":3,"11":5,"12":1,"13":2,"14":5,"15":5,"17":1,"18":1,"19":3,"20":2,"21":2,"22":2,"23":4,"24":8,"26":1,"28":1,"30":2},
  "mean_pred_count": 18.04,
  "iou_thr": 0.5,
  "TP": 782,
  "FP": 141,
  "FN": 148,
  "precision": 0.8472,
  "recall": 0.8409,
  "f1": 0.844,
  "mean_iou_matched": 0.8153,
  "count_exact_acc": 0.26,
  "count_evaluated": 50
}
--- worst 10 images ---
{"image": "data/public/rf_kmpgg/valid/images/IMG_39_jpg.rf.878b7e83d38e769316d730292c62edf9.jpg", "n_pred": 31, "n_gt": 41, "matched": 22}
{"image": "data/public/rf_kmpgg/valid/images/IMG_50_jpg.rf.5c30bed4e7ecda366f166fda0632757b.jpg", "n_pred": 32, "n_gt": 37, "matched": 24}
{"image": "data/public/rf_kmpgg/train/images/IMG_64_jpg.rf.1fc5567236d2ea91fdf4db3ae77d67a5.jpg", "n_pred": 21, "n_gt": 17, "matched": 12}
{"image": "data/public/rf_kmpgg/train/images/IMG_509_jpg.rf.ada03d1d85da5c8b63b6521b368366f8.jpg", "n_pred": 24, "n_gt": 29, "matched": 21}
{"image": "data/public/rf_kmpgg/train/images/IMG_750_jpg.rf.a78135423fb51769e0c344c45c2c5d9c.jpg", "n_pred": 15, "n_gt": 16, "matched": 9}
{"image": "data/public/rf_kmpgg/valid/images/IMG_449_jpg.rf.a88ba61d6768d259b3fc35861f492871.jpg", "n_pred": 24, "n_gt": 28, "matched": 21}
{"image": "data/public/rf_kmpgg/test/images/IMG_503_jpg.rf.018c579e2ecd56fcc96ae26a44fae556.jpg", "n_pred": 28, "n_gt": 31, "matched": 25}
{"image": "data/public/rf_kmpgg/train/images/IMG_519_jpg.rf.a436c3d7c30e3ada2e1493a32384563f.jpg", "n_pred": 26, "n_gt": 27, "matched": 21}
{"image": "data/public/rf_kmpgg/valid/images/IMG_188_jpg.rf.93f9e13a4b7d349bc2847acbf8f072f8.jpg", "n_pred": 24, "n_gt": 22, "matched": 18}
{"image": "data/public/rf_kmpgg/valid/images/ezgif-frame-043_jpg.rf.f6cd9127aa1fad139265529f98783a50.jpg", "n_pred": 13, "n_gt": 15, "matched": 9}
wrote 50 images to data/vis/kmpgg_v3
```

### B4. 最佳版 v2 在 rf_aquatest 50 与 udeep valid 50 的原始输出

```
### AQUATEST 50 (best=v2)
=== THROUGHPUT prompt=v2 n=50 conc=8 wall=25.9s rate=1.933 img/s parsed_ok=50/50 ===
{
  "tag": "aquatest_s50_v2",
  "jsonl": "runs/vlm/aquatest_s50_v2.jsonl",
  "images": 50,
  "parsed_ok": 50,
  "quality_dist": {"ok": 50},
  "pred_count_hist": {"1": 50},
  "mean_pred_count": 1.0
}
wrote 50 images to data/vis/aquatest_best

### UDEEP valid 50 (best=v2)
=== THROUGHPUT prompt=v2 n=50 conc=16 wall=29.4s rate=1.701 img/s parsed_ok=50/50 ===
{
  "tag": "udeep_valid_s50_v2",
  "jsonl": "runs/vlm/udeep_valid_s50_v2.jsonl",
  "images": 50,
  "parsed_ok": 50,
  "quality_dist": {"ok": 18, "other": 7, "blurry": 18, "no_crayfish": 7},
  "pred_count_hist": {"0":21,"1":22,"2":1,"3":1,"4":1,"5":1,"6":1,"10":1,"12":1},
  "mean_pred_count": 1.28,
  "iou_thr": 0.5,
  "TP": 31,
  "FP": 33,
  "FN": 4,
  "precision": 0.4844,
  "recall": 0.8857,
  "f1": 0.6263,
  "mean_iou_matched": 0.7673,
  "count_exact_acc": 0.76,
  "count_evaluated": 50
}
--- worst 10 images ---
{"image": "data/public/udeep/valid/images/video_003_0276_png.rf.96133bd7cc5c820f653971719fa494c9.jpg", "n_pred": 10, "n_gt": 1, "matched": 1}
{"image": "data/public/udeep/valid/images/video_003_0140_png.rf.962871840b292d6400dd9d902d765619.jpg", "n_pred": 12, "n_gt": 3, "matched": 3}
{"image": "data/public/udeep/valid/images/video_003_0196_png.rf.4eccb9958d29788563a0261bd3f8a352.jpg", "n_pred": 5, "n_gt": 2, "matched": 2}
{"image": "data/public/udeep/valid/images/video_003_1129_png.rf.95f360981c8a0f7d9aad08353b5db890.jpg", "n_pred": 4, "n_gt": 1, "matched": 1}
{"image": "data/public/udeep/valid/images/video_003_0017_png.rf.91de0db677c2939a51cee2f8fec60b2a.jpg", "n_pred": 6, "n_gt": 4, "matched": 4}
{"image": "data/public/udeep/valid/images/Catching-Signal-Crayfish-The-Banana-Test_mp4-386_jpg.rf.d3574a6192bb476a23024f593a5c7e1b.jpg", "n_pred": 1, "n_gt": 0, "matched": 0}
{"image": "data/public/udeep/valid/images/How-to-Catch-Crayfish-UK-Crayfishing-_mp4-124_jpg.rf.b22c89c7dca2a50683ab926070928074.jpg", "n_pred": 1, "n_gt": 0, "matched": 0}
{"image": "data/public/udeep/valid/images/How-to-Catch-Crayfish-UK-Crayfishing-_mp4-17_jpg.rf.a8f784d823eecc5e0708a67d11818a5e.jpg", "n_pred": 1, "n_gt": 0, "matched": 0}
{"image": "data/public/udeep/valid/images/Science-Short-What-is-a-Crayfish_mp4-263_jpg.rf.8e03d33392b708ffcfde95cf6e8d9d89.jpg", "n_pred": 0, "n_gt": 1, "matched": 0}
{"image": "data/public/udeep/valid/images/Signal-Crayfish-has-become-a-plague-in-Britain_mp4-194_jpg.rf.755c6e13af46852358142528d57769eb.jpg", "n_pred": 0, "n_gt": 1, "matched": 0}
wrote 50 images to data/vis/udeep_best
```

### B5. 吞吐原始输出

```
=== THROUGHPUT prompt=v2 n=50 conc=8  wall=129.8s rate=0.385 img/s parsed_ok=50/50 ===   (rf_kmpgg)
=== THROUGHPUT prompt=v3 n=50 conc=8  wall=125.6s rate=0.398 img/s parsed_ok=50/50 ===   (rf_kmpgg)
=== THROUGHPUT prompt=v2 n=50 conc=8  wall=25.9s  rate=1.933 img/s parsed_ok=50/50 ===   (rf_aquatest)
=== THROUGHPUT prompt=v2 n=50 conc=16 wall=29.4s  rate=1.701 img/s parsed_ok=50/50 ===   (udeep valid)
```

跑批前的内存水位（spark，vLLM 已占大头，未开训练）：

```
              total        used        free      shared  buff/cache   available
Mem:          121Gi       108Gi       2.8Gi       404Mi        12Gi        13Gi
Swap:          15Gi        15Gi       4.1Mi
```

vLLM 端点确认：

```
$ curl -s http://127.0.0.1:8000/v1/models
{"object":"list","data":[{"id":"Qwen3.5-35B-A3B-FP8","object":"model","created":1787479866,"owned_by":"vllm","root":"/models/Qwen3.5-35B-A3B-FP8","max_model_len":16384, ...}]}
```

### B6. 拉回 Mac 的可视化文件列表

`docs/vis/kmpgg/`（rf_kmpgg，prompt v2，绿=GT 红=VLM，12 张）：

```
IMG_140_jpg.rf.594ff5222d2534aaa8553d2ad5b1072b.jpg
IMG_188_jpg.rf.93f9e13a4b7d349bc2847acbf8f072f8.jpg
IMG_230_jpg.rf.41706395728ec707c2d042cbc7a9eff4.jpg
IMG_316_jpg.rf.7689bf845928d48b9644bdb26bf90e40.jpg
IMG_39_jpg.rf.878b7e83d38e769316d730292c62edf9.jpg
IMG_445_jpg.rf.9ebf47ca4c417ef99f4d73ead6e4b88f.jpg
IMG_509_jpg.rf.ada03d1d85da5c8b63b6521b368366f8.jpg
IMG_64_jpg.rf.1fc5567236d2ea91fdf4db3ae77d67a5.jpg
IMG_750_jpg.rf.a78135423fb51769e0c344c45c2c5d9c.jpg
ezgif-frame-001_jpg.rf.c0e72e4b868bc6e0c034961de39e63b5.jpg
ezgif-frame-028_jpg.rf.208308f94e00b6e87f66e1ed04049439.jpg
ezgif-frame-046_jpg.rf.4f0a3c058b6bced183c75c8286a2e34b.jpg
```

`docs/vis/aquatest/`（rf_aquatest，prompt v2，绿=性别点 GT 红=VLM 整体框，12 张）：

```
female_1192_jpg.rf.3631938df3b4c35e939ccbb90c1a8cfd.jpg
female_3054_jpg.rf.9b14e720dddebc85d4de2425bfaeda7d.jpg
female_3326_jpg.rf.58c75273204b361461d2bc0905a290b5.jpg
female_5166_jpg.rf.8943da26de6f17e7b328632754b57579.jpg
new_female2610_jpg.rf.79fa29e89ecb2eefbda19d8c0a341927.jpg
new_female4010_jpg.rf.ad4ca5c4d24d972bdb2bdc59e1120526.jpg
new_male10177_jpg.rf.dd3dee2b192dd387a2cf6f4d599c33e3.jpg
new_male1301_jpg.rf.02a1050ff3ca317b5c61313058191adf.jpg
new_male3474_jpg.rf.c03e9b36f6f3fec2df79d65820e3a2cf.jpg
new_male5356_jpg.rf.087608bd8634cd2a85d26a6a9ed90a6d.jpg
new_male647_jpg.rf.a15ccac4f9b1a7ac49f32dd5fbebf450.jpg
new_male7938_jpg.rf.50787e6654fe94a7efef43a2f9d1c151.jpg
```

`docs/vis/udeep/`（udeep valid，prompt v2，12 张，额外产出）：

```
Catching-Signal-Crayfish-The-Banana-Test_mp4-241_jpg.rf.dfa70cfe1ecad2357543dfefb85d158d.jpg
Catching-Signal-Crayfish-The-Banana-Test_mp4-398_jpg.rf.1742c31119797cb6aba3c419785a444b.jpg
How-to-Catch-Crayfish-UK-Crayfishing-_mp4-104_jpg.rf.47c3d4eb77e932524c839e53344e845c.jpg
How-to-Catch-Crayfish-UK-Crayfishing-_mp4-42_jpg.rf.c5f676b7823a1d1c7ff6fb5404e746f4.jpg
How-to-identify-Signal-Crayfish_mp4-174_jpg.rf.8bc26983dc8287b26fa32970623ca586.jpg
How-to-identify-Signal-Crayfish_mp4-69_jpg.rf.84850495f62a16f571ae1386d844fd23.jpg
Incredible-Footage-of-a-Moulting-Crayfish_mp4-34_jpg.rf.14514aa4996e273596491a06fe7d02b9.jpg
Science-Short-What-is-a-Crayfish_mp4-263_jpg.rf.8e03d33392b708ffcfde95cf6e8d9d89.jpg
Signal-Crayfish-in-the-River-Trent_mp4-56_jpg.rf.45c2d5100087690ceed408ff1d60d322.jpg
Underwater-River-Crawfish-Footage_mp4-24_jpg.rf.ed0a705f91873ac190d19be33ba28c8c.jpg
video_001_0039_png.rf.4725fb8037e3e6826c48cc4719c4478d.jpg
video_003_0140_png.rf.962871840b292d6400dd9d902d765619.jpg
```

spark 上完整的 50 张/集 可视化在 `~/crayfish-fight/data/vis/{kmpgg_v1,kmpgg_v2,kmpgg_v3,aquatest_best,udeep_best}/`。
