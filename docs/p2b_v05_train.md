# P2b：v0.5 数据集组装 + 续训（epoch 30 中断，partial 结果）

设备：spark（用户 harvest），项目 `~/crayfish-fight/`（uv 管理）。全程只在 `~/crayfish-fight/` 下写，未 sudo，未碰 docker/vLLM 容器，未删除任何已有数据。

**训练在 epoch 30/40 时因 spark 内存耗尽（available 一度到 420MB，load 345，SSH 无响应）被主线程于 03:10 kill**，本轮报告的是 `last.pt`（epoch 30 checkpoint）的 partial 结果，非计划中的 40 epoch 完整结果。

## 1. 数据集组装（`data/yolo/v05/`）

在 v0（train 7770 / val 1257）基础上并入 `sideview_v1`（2519 张 VLM v5 预标）与 766 张负样本背景帧，**按视频分组划分**，避免同一视频的帧同时出现在 train/val。

### val 集选定的 4 个视频

| videoid | 分组（`index.csv`） | sideview_v1 保留帧数 |
|---|---|---|
| Kj__FSbPM1E | 侧拍打斗 | 56 |
| kyppYeIPPdQ | 侧拍打斗 | 31 |
| me09rFLrFBc | 负样本 | 40 |
| BV1VfsHegEpd | 俯拍打斗 | 120 |

满足"至少 2 个侧拍打斗组、1 个负样本组，且每个被选视频 ≥30 帧"的要求。第 4 个视频额外选了俯拍打斗组（`BV1VfsHegEpd`）以增加 val 集的场景多样性。其余 22 个视频（含负样本组里的其他 8 个视频）全部进 train。

负样本背景帧按同一视频分组规则跟随划分：属于 4 个 val 视频的负样本进 val，其余进 train。

### 数据集构成

`scripts/_build_v05.py`：v0 的 train/val 图片+标签原样并入（symlink 到 v0 图片的真实路径，标签内容直接复制），`sideview_v1` 正样本与负样本按上述视频分组切分后写入。

| 来源 | train 图数 | train 框数 | val 图数 | val 框数 |
|---|---|---|---|---|
| v0（原样并入） | 7770 | 15430 | 1257 | 2680 |
| sideview_v1 正样本 | 2272 | 4102 | 247 | 390 |
| sideview_v1 负样本 | 713 | 0 | 53 | 0 |
| **合计** | **10755** | **19532** | **1557** | **3070** |

`inspect_dataset.py` 独立核实：总图 12312（10755+1557），总框 22602（19532+3070），与组装脚本统计完全一致。

data.yaml：`nc: 1, names: ['crayfish']`。

## 2. 训练（中断于 epoch 30/40）

- 内存检查：训练发起时 `free -h` available ≈10GB（<12GB 门槛）→ batch=16。
- 命令：`uv run yolo detect train model=runs/detect/runs/v0_yolo11n/weights/best.pt data=data/yolo/v05/data.yaml imgsz=640 epochs=40 batch=16 device=0 workers=4 project=runs name=v05_yolo11n exist_ok=True`（从 v0 权重续训；注意 ultralytics 实际落盘到 `runs/detect/runs/v05_yolo11n/`，与 v0 训练时同样的路径嵌套行为）。
- **03:10 spark 内存耗尽，主线程 kill 掉训练进程**，最后完整写入 `results.csv` 的是 epoch 30（`last.pt` 修改时间 02:04，与 epoch 30 行时间戳 8338.4s 吻合）。未触发计划中的 OOM-batch 减半重试逻辑——这次是系统级内存耗尽（不是训练进程本身 CUDA OOM），减 batch 未必能规避（GB10 统一内存架构，训练时同机还有其他常驻进程占用）。
- **续训命令**（未执行，供后续手动确认内存余量后再跑）：
  ```
  uv run yolo detect train resume=True model=runs/detect/runs/v05_yolo11n/weights/last.pt
  ```

### results.csv 最后 3 行（epoch 28-30，均为 partial 训练进度）

```
28,8146.91,0.93251,0.95843,1.21428,0.87437,0.80065,0.87132,0.61589,1.15284,1.1849,1.43407,0.0006635,0.0006635,0.0006635
29,8243.57,0.92823,0.94966,1.21596,0.88277,0.79469,0.87,0.61813,1.18605,1.2372,1.45524,0.000614,0.000614,0.000614
30,8338.4,0.91972,0.94193,1.21237,0.89191,0.78697,0.86695,0.61496,1.16715,1.20407,1.43596,0.0005645,0.0005645,0.0005645
```
列：epoch,time,train/box_loss,train/cls_loss,train/dfl_loss,precision,recall,mAP50,mAP50-95,val/box_loss,val/cls_loss,val/dfl_loss,lr...

epoch30 训练进度下：precision=0.892, recall=0.787, mAP50=0.867, mAP50-95=0.615（训练日志内自评，与下方独立 val 命令结果基本一致）。`results.png` 未生成——ultralytics 只在训练**正常结束**时调用画图，被 kill 时还没走到那一步，本轮无法提供。

## 3. 评估（`last.pt`，epoch30 partial，全部用 `uv run yolo detect val`）

### 整体 val（v0.5 val 集，1557 张）

```
                   all       1557       3070      0.891      0.787      0.867      0.615
```

### 分来源 val

| val 子集 | 图数 | 框数 | precision | recall | mAP50 | mAP50-95 |
|---|---|---|---|---|---|---|
| kmpgg（沿用 v0_val_src） | 117 | 1866 | 0.899 | 0.871 | 0.927 | 0.640 |
| udeep（沿用 v0_val_src） | 748 | 422 | 0.781 | 0.727 | 0.791 | 0.431 |
| aquatest_body（沿用 v0_val_src） | 392 | 392 | 0.984 | 0.985 | 0.985 | 0.952 |
| **sideview_val（新增，v0.5 last.pt）** | 300 | 390 | 0.677 | 0.415 | **0.475** | **0.277** |

### v0 vs v0.5 在侧拍/俯拍打斗域的对照（同一 `sideview_val.yaml`，300 张，390 框）

| 模型 | precision | recall | mAP50 | mAP50-95 |
|---|---|---|---|---|
| v0（`runs/detect/runs/v0_yolo11n/weights/best.pt`，未见过 sideview 域数据） | 0.509 | 0.218 | 0.211 | 0.072 |
| v0.5（`last.pt`，epoch30 partial，见过 sideview train 集） | 0.677 | 0.415 | **0.475** | **0.277** |

**mAP50 从 0.211 提升到 0.475（+0.264），mAP50-95 从 0.072 提升到 0.277（+0.205）**，是本轮训练带来的核心增益：v0 训练集里没有任何一张来自侧拍/俯拍打斗真实视频，本轮加入 sideview_v1 后同域检测能力从接近"练手都不会"提升到中等水平——即便训练只跑了 30/40 epoch。

sideview_val 300 张里仍有 53 张负样本（无虾背景帧），udeep/kmpgg/aquatest 三个 v0 来源域的指标与 v0 报告（`docs/p1c_v0_train.md`）相比基本持平或略有波动（kmpgg mAP50 0.893→0.927，aquatest 0.990→0.985，udeep 0.799→0.791），说明续训未明显破坏 v0 已学到的三个来源域能力。

## 4. 样例图预测（`data/samples/sample_001_two_crayfish_facing.jpg`，`last.pt`）

v0 在此图上此前是 **0 个检测框**（`docs/p1c_v0_train.md` E12）。v0.5（epoch30 partial）：

| conf | imgsz | 检测框数 | 置信度列表 |
|---|---|---|---|
| 0.25 | 640 | 2 | 0.618, 0.583 |
| 0.10 | 640 | 7 | 0.618, 0.583, 0.218, 0.189, 0.177, 0.137, 0.126 |
| 0.25 | 1280 | 2 | 0.730, 0.333 |
| 0.10 | 1280 | 4 | 0.730, 0.333, 0.219, 0.138 |

从 0 检出到 conf=0.25 下稳定 2 框（对应图中两只虾），是本轮加入 sideview 域数据后最直观的验证。conf=0.1/imgsz=1280 结果图（4 框，含 2 个低置信度误检）已 pull 到 `docs/vis/v05_pred/sample_001_conf10_imgsz1280.jpg`。

## 5. sideview val 抽检（8 张，conf=0.25，seed=0 随机抽样）

`sv_Kj__FSbPM1E_311`（3 框）、`sv_Kj__FSbPM1E_322`（5 框）、`sv_BV1VfsHegEpd_73`（1 框）有检出；`neg_BV1VfsHegEpd_180`（负样本，0 检出，正确）、`sv_BV1VfsHegEpd_36`、`sv_Kj__FSbPM1E_349`、`sv_kyppYeIPPdQ_58`、`sv_me09rFLrFBc_125` 无检出（后 4 张里除负样本外 3 张实际应有虾但漏检，与 epoch30 partial、recall 仅 0.415 的现状一致）。8 张图已 pull 到 `docs/vis/v05_pred/sideview_val/`，未做人工目视核实框质量，仅作留档。

## 下一步建议

1. **优先执行续训**：`uv run yolo detect train resume=True model=runs/detect/runs/v05_yolo11n/weights/last.pt` 补完 epoch 31-40，同时监控 spark 内存（本轮 OOM 是系统级 available 耗尽而非 CUDA OOM，续训前建议先确认同机没有其他大内存进程常驻，或考虑降 batch 到 8）。
2. sideview_val recall 只有 0.415，明显是当前最弱指标，8 张抽检里 3/7 正样本漏检，续训到 40 epoch 后需要重新看这个数字是否随训练收敛改善，还是需要更多 sideview 训练数据/更强的数据增强。
3. `results.png`、`confusion_matrix.png` 本轮缺失（训练未正常结束），续训完成后需要重新生成再补齐可视化。

---

## EVIDENCE

### E1. 数据集组装原始输出（`scripts/_build_v05.py` stdout，等价于 `data/meta/v05_build_stats.json`）

```json
{
  "v0_carry": {"train": 7770, "train_boxes": 15430, "val": 1257, "val_boxes": 2680},
  "sideview_v1": {
    "train": 2272, "train_boxes": 4102, "val": 247, "val_boxes": 390,
    "val_by_video": {"BV1VfsHegEpd": 120, "Kj__FSbPM1E": 56, "kyppYeIPPdQ": 31, "me09rFLrFBc": 40}
  },
  "negatives": {
    "train": 713, "val": 53,
    "val_by_video": {"BV1VfsHegEpd": 36, "kyppYeIPPdQ": 3, "me09rFLrFBc": 14}
  },
  "total": {"train": 10755, "train_boxes": 19532, "val": 1557, "val_boxes": 3070},
  "val_videos_selected": ["BV1VfsHegEpd", "Kj__FSbPM1E", "kyppYeIPPdQ", "me09rFLrFBc"]
}
```
sideview_val 独立目录（`data/yolo/sideview_val/`）total images: 300（247 正样本 + 53 负样本）。

### E2. inspect_dataset.py 独立核实（`data/yolo/v05`）

```
=== split: val ===
图片数: 1557
标注框数: 3070
有标注的图片数: 1059/1557

=== 总计 ===
总图片数: 12312
总标注框数: 22602
类别分布 (class_id: count): {'0': 22602}
每图框数分布: min=0 max=42 mean=1.84 median=1.00 p90=3.00
无标注框图片数: 2963
框宽度(归一化 0-1)分布: mean=0.2348 median=0.1630
框高度(归一化 0-1)分布: mean=0.2872 median=0.1939
框面积(归一化 0-1)分布: mean=0.098354 median=0.028905
```

### E3. free -h（训练发起前）

```
               total        used        free      shared  buff/cache   available
Mem:           121Gi       111Gi        4.6Gi       368Mi       7.0Gi        10Gi
Swap:           15Gi        15Gi       192Ki
```
available 10GB < 12GB 门槛 → batch=16。

### E4. 训练权重路径事故（第一次 detach 任务失败，已修正重启）

第一次用 `model=runs/v0_yolo11n/weights/best.pt` 提交（job e6014508）因路径不含 `detect/` 嵌套前缀报 `FileNotFoundError`：
```
FileNotFoundError: [Errno 2] No such file or directory: 'runs/v0_yolo11n/weights/best.pt'
```
`find . -name best.pt` 确认真实路径为 `./runs/detect/runs/v0_yolo11n/weights/best.pt`，改用该路径重新提交（job 09231978）后训练正常启动。

### E5. 内存耗尽 kill 后现场（主线程通知 + 本 agent 核实）

```
$ ls -la runs/detect/runs/v05_yolo11n/weights/
-rw-rw-r-- 1 harvest harvest 21259235 Aug 24 02:02 best.pt
-rw-rw-r-- 1 harvest harvest 21259363 Aug 24 02:04 last.pt

$ free -h（核实时点，已恢复）
               total        used        free      shared  buff/cache   available
Mem:           121Gi       110Gi        10Gi       371Mi       2.8Gi        11Gi
Swap:           15Gi        15Gi        10Mi
```

### E6. results.csv 最后 3 行（epoch 28-30）

见正文第 2 节，与 `/Users/harvest/project/crayfish-fight/runs/v05_yolo11n/results.csv` 一致。

### E7. 各来源 val 原始输出（`uv run yolo detect val`，均用 `last.pt`）

**整体：**
```
val: Scanning /home/harvest/crayfish-fight/data/yolo/v05/val/labels.cache... 1557 images, 498 backgrounds, 0 corrupt
                   all       1557       3070      0.891      0.787      0.867      0.615
Speed: 1.7ms preprocess, 5.7ms inference, 0.0ms loss, 6.9ms postprocess per image
```

**kmpgg：**
```
val: Scanning /home/harvest/crayfish-fight/data/yolo/v0_val_src/kmpgg/labels.cache... 117 images, 0 backgrounds, 0 corrupt
                   all        117       1866      0.899      0.871      0.927       0.64
```

**udeep：**
```
val: Scanning /home/harvest/crayfish-fight/data/yolo/v0_val_src/udeep/labels.cache... 748 images, 445 backgrounds, 0 corrupt
                   all        748        422      0.781      0.727      0.791      0.431
```

**aquatest：**
```
val: Scanning /home/harvest/crayfish-fight/data/yolo/v0_val_src/aquatest/labels.cache... 392 images, 0 backgrounds, 0 corrupt
                   all        392        392      0.984      0.985      0.985      0.952
```

**sideview_val（v0.5 last.pt）：**
```
val: New cache created: /home/harvest/crayfish-fight/data/yolo/sideview_val/labels.cache
                   all        300        390      0.677      0.415      0.475      0.277
Speed: 0.4ms preprocess, 4.0ms inference, 0.0ms loss, 0.3ms postprocess per image
```

**sideview_val（v0 best.pt，对照基线）：**
```
val: Scanning /home/harvest/crayfish-fight/data/yolo/sideview_val/labels.cache... 300 images, 53 backgrounds, 0 corrupt
                   all        300        390      0.509      0.218      0.211     0.0724
Speed: 2.6ms preprocess, 1.8ms inference, 0.0ms loss, 0.3ms postprocess per image
```

### E8. 样例图预测原始输出（`last.pt`，YOLO txt 格式 `class cx cy w h conf`）

```
conf=0.25 imgsz=640: image 1/1 ...: 480x640 2 crayfishs, 3.1ms
  0 0.772003 0.760464 0.455995 0.206571 0.617542
  0 0.27607 0.824029 0.552141 0.347087 0.5834

conf=0.10 imgsz=640: image 1/1 ...: 480x640 7 crayfishs, 3.1ms
  0 0.772003 0.760464 0.455995 0.206571 0.617542
  0 0.27607 0.824029 0.552141 0.347087 0.5834
  0 0.769092 0.826216 0.461816 0.336411 0.217722
  0 0.764481 0.927588 0.320374 0.144825 0.188639
  0 0.407947 0.745017 0.815894 0.504382 0.177368
  0 0.95165 0.220485 0.0966827 0.433485 0.137162
  0 0.550263 0.823784 0.844953 0.347638 0.125773

conf=0.25 imgsz=1280: image 1/1 ...: 960x1280 2 crayfishs, 5.7ms
  0 0.742824 0.808901 0.496804 0.310145 0.730051
  0 0.576902 0.798704 0.485416 0.34173 0.332617

conf=0.10 imgsz=1280: image 1/1 ...: 960x1280 4 crayfishs, 5.6ms
  0 0.742824 0.808901 0.496804 0.310145 0.730051
  0 0.576902 0.798704 0.485416 0.34173 0.332617
  0 0.122012 0.856932 0.243774 0.251628 0.219163
  0 0.646038 0.803897 0.470603 0.317489 0.138015
```
（v0 报告对照：v0 `best.pt` 在同一张图上 conf=0.25 是 0 个检测框，见 `docs/p1c_v0_train.md` E12。）

### E9. sideview val 8 张抽检检出情况（conf=0.25，seed=0 随机抽样）

```
image 1/8 neg_BV1VfsHegEpd_180.jpg: (no detections)   # 负样本，正确
image 2/8 sv_BV1VfsHegEpd_36.jpg:   (no detections)   # 漏检
image 3/8 sv_BV1VfsHegEpd_73.jpg:   1 crayfish
image 4/8 sv_Kj__FSbPM1E_311.jpg:   3 crayfishs
image 5/8 sv_Kj__FSbPM1E_322.jpg:   5 crayfishs
image 6/8 sv_Kj__FSbPM1E_349.jpg:   (no detections)   # 漏检
image 7/8 sv_kyppYeIPPdQ_58.jpg:    (no detections)   # 漏检
image 8/8 sv_me09rFLrFBc_125.jpg:   (no detections)   # me09rFLrFBc 是负样本组视频，需核实该帧本身是否含虾
```

### E10. Pull 回本机的文件清单

```
/Users/harvest/project/crayfish-fight/runs/v05_yolo11n/last.pt        (20MB)
/Users/harvest/project/crayfish-fight/runs/v05_yolo11n/results.csv
/Users/harvest/project/crayfish-fight/docs/vis/v05_pred/sample_001_conf10_imgsz1280.jpg
/Users/harvest/project/crayfish-fight/docs/vis/v05_pred/sideview_val/  (8 张，conf=0.25 预测框可视化)
```
`results.png`/`confusion_matrix.png` 因训练被 kill 未正常结束而缺失，未拉取。

### E11. 环境备注

本轮训练用 fleet exec detach 起后台 job，评估/预测阶段改用主线程指示的 `ssh harvest@192.168.3.42` 直连（比 `fleet exec` 更快，需要先 `export PATH=$HOME/.local/bin:$PATH` 让远端非登录 shell 找到 `uv`）。ultralytics `project=runs` 在 val/predict/train 三种模式下都会被其内置逻辑再嵌套一层 `runs/detect/runs/<name>/`，与 v0 训练时的已知行为一致，非本轮新问题。
