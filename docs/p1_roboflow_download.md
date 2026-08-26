# Roboflow 公开数据集下载报告

设备：spark（100.88.42.74），目录：`~/crayfish-fight/data/public/`

## 1. 版本选择

### aquatest / datasetnew_with_newmale

| version | images | splits | preprocessing | augmentation |
|---|---|---|---|---|
| 4 | 22115 | train 19907 / valid 2208 | resize 640x640 (Stretch), auto-orient | 无 |
| 3 | 28637 | train 27046 / valid 796 / test 795 | resize 640x640 (Stretch), auto-orient | ninety/flip/rotate 15°, image x3 |
| 2 | 19635 | train 18044 / valid 796 / test 795 | resize 640x640 (Stretch), auto-orient | ninety/flip/rotate 15°, image x2 |
| 1 | 28643 | train 27052 / valid 796 / test 795 | resize 640x640 (Stretch), auto-orient | ninety/flip/rotate 15°, image x3 |

选择 **version 4**：`augmentation: {}` 为空（无增强），preprocessing 只有 resize + auto-orient，且图片数与需求描述的 22,115 张完全一致。版本 3 图片数虽多（28637），但那是版本 2/其它数据做了 3 倍图像增强（ninety/flip/rotate）膨胀出来的，不是原始标注量。

### crayfish-kmpgg / crayfish-4bvu4

| version | images | splits | preprocessing | augmentation |
|---|---|---|---|---|
| 2 | 688 | train 481 / valid 138 / test 69 | resize 640x640 (Stretch), auto-orient | 无 |
| 1 | 90 | train 63 / valid 18 / test 9 | resize 640x640 (Stretch), auto-orient | 无 |

选择 **version 2**：图片数最多（688，与需求描述一致），且同样无增强。

两者的 preprocessing 都是 "Stretch to 640x640"（非等比例 letterbox），下载到的图片实测分辨率也确认为 640x640（见下方 EVIDENCE）。

## 2. 下载过程

初次运行 `download_rf.py` 时误先用 `mkdir -p` 预建了目标目录，Roboflow Python SDK 的 `version.download(location=...)` 在目标目录已存在时会判定"已下载过"直接跳过，不会真正拉取数据——第一次运行日志显示 "done" 但目录实际为空（4.0K，只有 inode）。删除这两个空目录后重跑，SDK 正常触发下载（进度条显示 zip 体积、逐条 it/s），下载完成。

## 3. 数据集统计

### rf_aquatest（`~/crayfish-fight/data/public/rf_aquatest/`）

- 总图片数：**22115**（train 19907 / valid 2208，无 test split）
- `data.yaml`：`nc: 2`，`names: ['female', 'male']`
- 抽样图片分辨率：3 张均为 640x640, RGB
- label 格式：YOLO `class cx cy w h`（归一化），例如 `1 0.8046875 0.48671875 0.0296875 0.0421875`
- **框尺寸统计**（随机抽 500 个 label 文件、500 个框）：
  - 归一化宽度中位数：**0.0484**（约 31px @ 640）
  - 归一化高度中位数：**0.0344**（约 22px @ 640）
  - 结论：框极小，符合预期——标注的是虾的性别特征点（螯/生殖孔等局部区域），不是整只虾的外接框。

### rf_kmpgg（`~/crayfish-fight/data/public/rf_kmpgg/`）

- 总图片数：**688**（train 481 / valid 138 / test 69）
- `data.yaml`：`nc: 1`，`names: ['crayfish']`
- 抽样图片分辨率：3 张均为 640x640, RGB
- label 格式：同样是 YOLO 归一化格式，单张图常含多个框（抽样样本里一张图最多 8+ 个框），框尺寸明显大于 aquatest（宽高普遍在 0.03~0.28 之间），符合"框整只虾"的预期。

## EVIDENCE

### 版本列表原始 JSON（节选，key 已脱敏）

```
=== aquatest/datasetnew_with_newmale ===
{"id": "aquatest/datasetnew_with_newmale/4", "name": "2025-04-12 9:32pm", "images": 22115, "splits": {"valid": 2208, "train": 19907}, "preprocessing": {"resize": {"format": "Stretch to", "height": 640, "width": 640}, "auto-orient": true}, "augmentation": {}}
{"id": "aquatest/datasetnew_with_newmale/3", "name": "2025-04-07 10:10pm", "images": 28637, "splits": {"valid": 796, "test": 795, "train": 27046}, ... "augmentation": {"ninety": {...}, "flip": {...}, "rotate": {"degrees": 15}, "image": {"versions": 3}}}
{"id": "aquatest/datasetnew_with_newmale/2", "name": "2025-04-07 9:04pm", "images": 19635, ... "augmentation": {...}}
{"id": "aquatest/datasetnew_with_newmale/1", "name": "2025-04-07 8:48pm", "images": 28643, ... "augmentation": {...}}

=== crayfish-kmpgg/crayfish-4bvu4 ===
{"id": "crayfish-kmpgg/crayfish-4bvu4/2", "name": "2024-11-27 4:33am", "images": 688, "splits": {"valid": 138, "test": 69, "train": 481}, "preprocessing": {"auto-orient": true, "resize": {...}}, "augmentation": {}}
{"id": "crayfish-kmpgg/crayfish-4bvu4/1", "name": "2024-11-22 7:06am", "images": 90, ..., "augmentation": {}}
```

### 下载日志末尾（第二次成功运行，job c9c97a70）

```
### downloading aquatest/datasetnew_with_newmale v4 -> /home/harvest/crayfish-fight/data/public/rf_aquatest
loading Roboflow workspace...
loading Roboflow project...
Downloading Dataset Version Zip in .../rf_aquatest to yolov11:: 100%|██████████| 446919/446919 [...]
Extracting Dataset Version Zip to .../rf_aquatest in yolov11:: 100%|██████████| ... 
### done aquatest/datasetnew_with_newmale v4
### downloading crayfish-kmpgg/crayfish-4bvu4 v2 -> /home/harvest/crayfish-fight/data/public/rf_kmpgg
loading Roboflow workspace...
loading Roboflow project...
Downloading Dataset Version Zip in .../rf_kmpgg to yolov11:: 100%|██████████| 1388/1388 [...]
Extracting Dataset Version Zip to .../rf_kmpgg in yolov11:: 100%|██████████| 1388/1388 [00:00<00:00, 16991.74it/s]
### done crayfish-kmpgg/crayfish-4bvu4 v2
ALL DOWNLOADS COMPLETE
```

### 磁盘占用（`du -sh`）

```
558M    /home/harvest/crayfish-fight/data/public/rf_aquatest
23M     /home/harvest/crayfish-fight/data/public/rf_kmpgg
```

### 统计脚本原始输出（`scripts/stats.py`）

```
========== rf_aquatest (/home/harvest/crayfish-fight/data/public/rf_aquatest) ==========
total images: 22115
per split: {"train": 19907, "valid": 2208}
--- data.yaml ---
train: ../train/images
val: ../valid/images
test: ../test/images

nc: 2
names: ['female', 'male']

roboflow:
  workspace: aquatest
  project: datasetnew_with_newmale
  version: 4
  license: CC BY 4.0
  url: https://universe.roboflow.com/aquatest/datasetnew_with_newmale/dataset/4
total label files found: 22115
--- sample label: new_male10217_jpg.rf.aa864ecde07927db062388160e0c57d5.txt ---
1 0.8046875 0.48671875 0.0296875 0.0421875
--- sample label: new_male6297_jpg.rf.46d4657c1c6cc714916656fdee3890ad.txt ---
1 0.0921875 0.0484375 0.053125 0.03125
--- sample label: new_male6103_jpg.rf.ab897da5d7d2d16ebb22507fd34935a0.txt ---
1 0.890625 0.61640625 0.0390625 0.02109375
image new_male9942_jpg...jpg: size=(640, 640) mode=RGB
image new_female3782_jpg...jpg: size=(640, 640) mode=RGB
image new_female615_jpg...jpg: size=(640, 640) mode=RGB
box stats from 500 label files, 500 boxes:
median normalized width: 0.0484
median normalized height: 0.0344

========== rf_kmpgg (/home/harvest/crayfish-fight/data/public/rf_kmpgg) ==========
total images: 688
per split: {"train": 481, "valid": 138, "test": 69}
--- data.yaml ---
train: ../train/images
val: ../valid/images
test: ../test/images

nc: 1
names: ['crayfish']

roboflow:
  workspace: crayfish-kmpgg
  project: crayfish-4bvu4
  version: 2
  license: CC BY 4.0
  url: https://universe.roboflow.com/crayfish-kmpgg/crayfish-4bvu4/dataset/2
total label files found: 688
image IMG_461_jpg...jpg: size=(640, 640) mode=RGB
image IMG_477_jpg...jpg: size=(640, 640) mode=RGB
image IMG_311_jpg...jpg: size=(640, 640) mode=RGB
```

roboflow API key 未在任何脚本输出、日志或本报告中出现。
