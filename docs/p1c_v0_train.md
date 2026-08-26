# P1c：aquatest 补标 + v0 检测器训练

设备：spark（用户 harvest），项目 `~/crayfish-fight/`（uv 管理）。模型端点 `http://127.0.0.1:8000/v1`，`Qwen3.5-35B-A3B-FP8`。
全程只在 `~/crayfish-fight/` 下写，未删除任何原始数据，未 sudo，未碰 docker/vLLM 容器。

## 1. prompt v4 / v5：排除触须

背景：主线程看图确认，v2 提示词在 aquatest 上把**触须**也框进去了，框几乎占满整图（`New_male3474`：虾在左上角，框却到右下角）。

- **v4**：把"排除触须"从 v2 里一句带过的规则，改写成单独强调段落——明确 body 只含头胸甲/双螯/步足/腹部/尾扇，触须再长也当不存在；加一句 sanity check："单虾贴身框通常 <60% 图像宽高，框太大要自查"。
- **v5**：在 v4 基础上改成两步式指令（先分别识别 body 五要素与触须，再只围绕 body 画框），并把 60% 尺寸约束写成硬性规则而不是提示。

### kmpgg_s50 回归（对比 v2，验收标准 recall/IoU 变化 ≤0.02）

| 版本 | precision | recall | F1 | mean IoU | Δrecall vs v2 |
|---|---|---|---|---|---|
| v2（基线） | 0.8412 | 0.8656 | 0.8532 | 0.8148 | — |
| v4 | 0.8610 | 0.8194 | 0.8397 | 0.8175 | **-0.0462**（超阈值） |
| v5 | 0.8756 | 0.8398 | 0.8573 | 0.8182 | -0.0258（仍超阈值，但 F1/P/mIoU 五版最高） |

两版在 kmpgg 上 recall 都跌破 ≤0.02 的验收线（模型对"排除触须"矫枉过正，在密集堆叠场景漏检变多）。v5 的跌幅更小、且 precision/F1/mIoU 是 v1-v5 五版里最高的。

### aquatest_s50 框面积占比（验收标准：中位数比 v2 降 ≥30%）

| 版本 | 面积中位数 | 相对 v2 降幅 |
|---|---|---|
| v2 | 0.3250 | — |
| v4 | 0.2391 | 26.5%（未达标） |
| v5 | 0.2414 | 25.8%（未达标，比 v4 略差） |

两版都没压到 30% 的门槛。按任务约定"最多到 v5"，在此停止迭代，未再尝试 v6。
可能原因（未验证，留待后续）：aquatest 虾体本身在 640x640 图里占比就不小，即便完全排除触须，螯足充分展开时身体本体仍可能覆盖较大画面比例——"框住触须"未必是面积中位数偏高的唯一来源。

### 决策

综合 kmpgg 回归（v5 掉幅更小、F1 反而提升）与 aquatest 面积压缩（v4/v5 打平），**最终选定 v5** 作为任务 2 aquatest 整体框补标使用的提示词。

12 张目视对比：`docs/vis/aquatest_v4/`、`docs/vis/aquatest_v5/`（各 12 张，本机）。
提示词原文与更完整的分析已同步到 `docs/vlm_prompt_log.md`。

## 2. aquatest 整体框补标（thr2 keep 集，2709 张）

### 并发对比（用户中途追加需求：32 vs 64，各跑 200 张）

| 并发 | 张数 | 墙钟 | 吞吐 | 失败数 |
|---|---|---|---|---|
| 32 | 200 | 88.7s | **2.255 img/s** | 0 |
| 64 | 200 | 92.5s | 2.163 img/s | 0 |

两档都是 0 失败，conc=32 更快，选定 conc=32 跑全量（conc=64 因单次请求更长反而没有线性提速，猜测是 vLLM 端已接近吞吐上限，与本机同时跑的 ASR/TTS worker 共享 GPU 也有影响，未深挖）。

### 全量补标（v5 提示词，conc=32，复用前 200 张结果）

- 送检：2709 张（thr2 阈值下 aquatest 去重后 keep 集全量）
- 剩余 2509 张实际预测耗时 1178.2s，吞吐 2.130 img/s，**2509/2509 全部解析成功，0 失败**
- 过滤规则：`crayfish_count==1` 且 `quality=="ok"` 且框面积占比 ∈ [0.02, 0.7]

| 淘汰原因 | 数量 |
|---|---|
| JSON 解析失败 | 94 |
| count ≠ 1 | 0 |
| quality ≠ ok | 0 |
| 面积占比 < 0.02 | 0 |
| 面积占比 > 0.7 | 1 |
| **保留** | **2614** |

写入 `data/yolo/aquatest_body/{images,labels}`（images 软链原图，labels 单类 YOLO 格式，class 0）。

## 3. v0 训练集组装

`data/yolo/v0/{train,val}/{images,labels}`，单类 `nc=1 names=['crayfish']`，图片全部软链原图，标签新写（udeep 三类合并改写为 0）。

划分规则：
- **rf_kmpgg**（thr2 keep，451 张）：按组划分——`ezgif-frame-*`（58 张）全部进 val；`IMG_*`（393 张）按 seed=0 随机 85/15 进 train/val。
- **udeep**（未去重，用原始 train/valid/test 划分）：train/ → train；valid/+test/ → val；三类标签改写为 0。
- **aquatest_body**（2614 张，任务 2 产物）：seed=0 随机 85/15。

### 数据集统计（`inspect_dataset.py` 独立核实）

| 来源 | train 图数 | train 框数 | val 图数 | val 框数 |
|---|---|---|---|---|
| rf_kmpgg | 334 | 6000 | 117 | 1866 |
| udeep | 5214 | 7208 | 748(496 valid+252 test) | 422 |
| aquatest_body | 2222 | 2222 | 392 | 392 |
| **合计** | **7770** | 15430 | **1257** | 2680 |

`inspect_dataset.py` 汇总：总图 9027，总框 18110（train 15430 + val 2680，与组装脚本统计完全一致）；有标注图片数 6830/9027（udeep 里有 2197 张无虾负样本，符合原始数据集组成）。框面积中位数 0.0198（受 udeep/kmpgg 多目标小框拉低）。

## 4. v0 训练（YOLO11n，60 epoch）

- 内存检查：`free -h` available ≈ 10GB（<12GB 门槛）→ **batch=16**。GB10 为统一内存架构，`nvidia-smi` 不支持显存查询（`[N/A]`），当时同机还跑着 vLLM（~60GB）与 ASR/TTS worker，系统总内存 127GB 已用 111-119GB。
- 权重下载：`yolo11n.pt` 直接通过 ultralytics 内置逻辑从 GitHub release 下载成功（5.3MB，0.7s），未需要 HF 镜像兜底。
- 训练命令：`uv run yolo detect train model=yolo11n.pt data=data/yolo/v0/data.yaml imgsz=640 epochs=60 batch=16 device=0 workers=4 project=runs name=v0_yolo11n exist_ok=True`
  - 注：ultralytics 实际落盘路径为 `runs/detect/runs/v0_yolo11n/`（`project=runs` 被 ultralytics 默认的 `runs/detect/` 前缀再嵌套了一层，非预期但不影响结果）。
- 无 OOM，全程 batch=16 一次跑完 60 epoch，未触发降 batch 重试逻辑。单 epoch 约 64s，总耗时约 64 分钟。

### 训练结果（results.csv 最后一行，epoch 60/60）

train/box_loss=0.813，train/cls_loss=0.854，train/dfl_loss=1.201，
**precision=0.861，recall=0.793，mAP50=0.883，mAP50-95=0.629**。

### 验证结果

| 验证集 | 图数 | 实例数 | precision | recall | mAP50 | mAP50-95 |
|---|---|---|---|---|---|---|
| 整体 val | 1257 | 2680 | 0.860 | 0.792 | 0.883 | 0.629 |
| 仅 kmpgg val | 117 | 1866 | 0.872 | 0.806 | 0.893 | 0.598 |
| 仅 udeep val | 748 | 422 | 0.796 | 0.723 | 0.799 | 0.448 |
| 仅 aquatest_body val | 392 | 392 | 0.984 | 0.985 | 0.990 | 0.960 |

读法：aquatest_body（VLM 补标的单虾白槽腹面场景）几乎是模型的"送分题"（mAP50 0.99），udeep（浑浊水下视频帧）是最难的子集（mAP50-95 只有 0.448），kmpgg（密集堆叠俯拍）居中。三个来源域差异明显，整体指标被 aquatest 的高占比拉高，不能代表真实部署场景（水槽 2 只虾、俯拍/侧拍）的表现。

### 真实场景样例预测

用 best.pt 对 `data/samples/sample_001_two_crayfish_facing.jpg`（水槽两只虾对峙照）跑 `yolo predict conf=0.25 save=True`：

**结果：0 个检测框**（conf=0.25 阈值下无任何输出）。

这与三个训练来源域都不是完全同域的预期一致——v0 训练数据里没有真正来自本项目部署水槽的样本，training/val 全部来自公开数据集（白槽单虾腹面、密集堆叠俯拍、浑浊水下视频帧）。**v0 在真实部署场景上的效果未经验证，样例预测为空提示存在明显域差距，下一轮需要真实设备采集的帧参与训练或至少做域适应验证。**

## 下一步建议

1. v0 对真实部署场景（水槽 2 只虾对峙）零检出，是本轮最值得关注的负面结果——训练数据全部来自公开数据集，没有一张来自实际部署环境，需要尽快采集真实帧标注一小批加入训练/验证。
2. udeep 子集 mAP50-95 只有 0.448，是三个来源里最弱的，值得针对性看漏检/误检样例（`runs/detect/runs/v0_val_udeep/` 下的 val_batch*_pred.jpg，未在本轮拉回本机）。
3. aquatest 补标里 94/2709（3.5%）JSON 解析失败，与 kmpgg v5 抽检里 0/50 解析失败率不完全一致，可以后续针对失败样本单独重试一遍再补进训练集，目前这批被直接丢弃。
4. v4/v5 都未能把 aquatest 框面积压到 30% 降幅以下，说明"排除触须"这条指令本身可能已经生效但触及模型能力上限；如果后续还要继续压缩框的宽松度，需要换一种验收方式（比如人工标一小批 GT 框直接算 IoU，而不是只看面积占比这个代理指标）。

---

## EVIDENCE

### E1. v4 kmpgg_s50 eval 原始输出

```json
{
  "tag": "kmpgg_s50_v4",
  "images": 50,
  "parsed_ok": 49,
  "quality_dist": {"ok": 49, "PARSE_FAIL": 1},
  "TP": 762, "FP": 123, "FN": 168,
  "precision": 0.861, "recall": 0.8194, "f1": 0.8397,
  "mean_iou_matched": 0.8175, "count_exact_acc": 0.12, "count_evaluated": 50
}
```

### E2. v5 kmpgg_s50 eval 原始输出

```json
{
  "tag": "kmpgg_s50_v5",
  "images": 50,
  "parsed_ok": 50,
  "quality_dist": {"ok": 50},
  "TP": 781, "FP": 111, "FN": 149,
  "precision": 0.8756, "recall": 0.8398, "f1": 0.8573,
  "mean_iou_matched": 0.8182, "count_exact_acc": 0.18, "count_evaluated": 50
}
```

### E3. aquatest 面积占比统计（v2/v4/v5，均 n=50）

```
v2: {"n_images": 50, "n_with_box": 50, "median_area_ratio": 0.324967, "p25": 0.22286575, "p75": 0.400059}
v4: {"n_images": 50, "n_with_box": 50, "median_area_ratio": 0.239092, "p25": 0.1901115, "p75": 0.3073665}
v5: {"n_images": 50, "n_with_box": 48, "median_area_ratio": 0.241380, "p25": 0.1922895, "p75": 0.291621}
```

### E4. 并发对比原始输出（200 张，aquatest thr2 keep 集前 200 张，prompt v5）

```
=== THROUGHPUT prompt=v5 n=200 conc=32 wall=88.7s rate=2.255 img/s parsed_ok=200/200 ===
=== THROUGHPUT prompt=v5 n=200 conc=64 wall=92.5s rate=2.163 img/s parsed_ok=200/200 ===
aquatest_conc32 total 200 ok 200 fail 0
aquatest_conc64 total 200 ok 200 fail 0
```

### E5. 全量补标吞吐（剩余 2509 张，conc32）

```
=== THROUGHPUT prompt=v5 n=2509 conc=32 wall=1178.2s rate=2.130 img/s parsed_ok=2509/2509 ===
2709 runs/vlm/aquatest_full.jsonl   # 200(conc测试复用) + 2509(本次) = 2709
```

### E6. aquatest_body 过滤统计原始输出

```json
{
  "total_sent": 2709,
  "parse_fail": 94,
  "count_ne_1": 0,
  "quality_ne_ok": 0,
  "area_too_small": 0,
  "area_too_large": 1,
  "no_box": 0,
  "kept": 2614
}
```

### E7. v0 数据集组装统计原始输出

```json
{
  "kmpgg": {"thr2_keep_total": 451, "ezgif_frames": 58, "img_group_total": 393,
            "train": 334, "train_boxes": 6000, "val": 117, "val_boxes": 1866},
  "udeep": {"train": 5214, "train_boxes": 7208, "val": 748, "val_boxes": 422,
            "val_from_valid": 496, "val_from_test": 252},
  "aquatest_body": {"total": 2614, "train": 2222, "train_boxes": 2222, "val": 392, "val_boxes": 392},
  "total": {"train": 7770, "val": 1257}
}
```

### E8. inspect_dataset.py 独立核实（v0 数据集）

```
=== split: train ===
图片数: 7770  标注框数: 15430  有标注的图片数: 6018/7770
=== split: val ===
图片数: 1257  标注框数: 2680  有标注的图片数: 812/1257
=== 总计 ===
总图片数: 9027  总标注框数: 18110  有标注的图片数: 6830
类别分布: {'0': 18110}
每图框数分布: min=0 max=42 mean=2.01 median=1.00 p90=3.00  无标注框图片数: 2197
框宽度分布: mean=0.2193 median=0.1422
框高度分布: mean=0.2703 median=0.1766
框面积分布: mean=0.088566 median=0.019845
```

### E9. free -h / GPU 检查（训练前）

```
$ free -h
total        used        free      shared  buff/cache   available
Mem:           121Gi       111Gi       2.9Gi       369Mi       8.6Gi        10Gi
Swap:           15Gi        12Gi       3.3Gi

$ nvidia-smi --query-gpu=memory.total,memory.used,memory.free --format=csv
memory.total [MiB], memory.used [MiB], memory.free [MiB]
[N/A], [N/A], [N/A]        # GB10 统一内存架构，不支持这个查询
```
available 10GB < 12GB 门槛 → batch=16。

### E10. 训练 results.csv 最后 3 行（epoch 58-60）

```
epoch,time,train/box_loss,train/cls_loss,train/dfl_loss,metrics/precision(B),metrics/recall(B),metrics/mAP50(B),metrics/mAP50-95(B),val/box_loss,val/cls_loss,val/dfl_loss,lr/pg0,lr/pg1,lr/pg2
58,3724.9,0.81814,0.864,1.20145,0.86886,0.78118,0.8813,0.62481,1.0731,0.83063,1.34377,0.000119,0.000119,0.000119
59,3788.03,0.82043,0.86087,1.20866,0.8651,0.78806,0.88448,0.62882,1.06363,0.8217,1.3416,8.6e-05,8.6e-05,8.6e-05
60,3850.88,0.81279,0.85363,1.20124,0.86087,0.79254,0.8825,0.62894,1.05718,0.82415,1.33617,5.3e-05,5.3e-05,5.3e-05
```

### E11. 各来源 val 原始输出

**整体：**
```
val: Scanning /home/harvest/crayfish-fight/data/yolo/v0/val/labels.cache... 1257 images, 445 backgrounds, 0 corrupt
                   all       1257       2680       0.86      0.792      0.883      0.629
Speed: 1.1ms preprocess, 5.0ms inference, 0.0ms loss, 0.3ms postprocess per image
```

**kmpgg：**
```
val: Scanning .../v0_val_src/kmpgg/labels... 117 images, 0 backgrounds, 0 corrupt
                   all        117       1866      0.872      0.806      0.893      0.598
```

**udeep：**
```
val: Scanning .../v0_val_src/udeep/labels... 748 images, 445 backgrounds, 0 corrupt
                   all        748        422      0.796      0.723      0.799      0.448
Speed: 0.7ms preprocess, 3.7ms inference, 0.0ms loss, 0.2ms postprocess per image
```

**aquatest_body：**
```
                   all        392        392      0.984      0.985       0.99       0.96
```

### E12. 样例预测原始输出

```
image 1/1 /home/harvest/crayfish-fight/data/samples/sample_001_two_crayfish_facing.jpg: 480x640 (no detections), 3.2ms
Speed: 27.5ms preprocess, 3.2ms inference, 0.4ms postprocess per image at shape (1, 3, 480, 640)
Results saved to /home/harvest/crayfish-fight/runs/detect/runs/v0_pred
```

### E13. Pull 回本机的文件清单

```
/Users/harvest/project/crayfish-fight/docs/vis/aquatest_v4/*.jpg   (12 张)
/Users/harvest/project/crayfish-fight/docs/vis/aquatest_v5/*.jpg   (12 张)
/Users/harvest/project/crayfish-fight/docs/vis/v0_pred/sample_001_two_crayfish_facing.jpg
/Users/harvest/project/crayfish-fight/runs/v0_yolo11n/results.png
/Users/harvest/project/crayfish-fight/runs/v0_yolo11n/confusion_matrix.png
/Users/harvest/project/crayfish-fight/runs/v0_yolo11n/results.csv
/Users/harvest/project/crayfish-fight/runs/v0_yolo11n/best.pt        (5.2MB)
```

### E14. 环境备注

fleet exec 对含分号/管道/复杂重定向的 inline 命令有静默损坏问题（返回内容与前一次或与 `ls ~` 混杂），本轮全程改用"本地写脚本 → `fleet push` → `fleet exec bash <script>`"模式规避；长任务改用 `fleet exec --detach` 起 job + 轮询 `fleet log`，而非 `nohup ... &`（后者在 exec 会话结束时被杀，不会真正后台化）。
