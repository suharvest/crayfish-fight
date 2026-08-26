# P4 设备端 app 实现（crayfish-fight kit app）

日期：2026-08-24。范围：只写代码与脚本，**未上真机、未跑 RKNN 转换**。

落地位置：`/Users/harvest/project/recamera/recamera_pro/apps/crayfish-fight/`（公开仓，作为一个 kit app）。ONNX 产物在本项目 `export/`。

---

## 1. 文件清单

recamera_pro（新增，已提交，未 push）：

| 文件 | 行数 | 内容 |
|---|---|---|
| `apps/crayfish-fight/app.py` | 358 | 每帧流水线：pre / det / tracker / 性别 / 靠近 / 行为 / 落盘 / emit |
| `apps/crayfish-fight/logic.py` | 462 | 跨帧逻辑，纯 Python（无 numpy/kit/rknn）：`SexVoter` `ProximityWindow` `BehaviorStateMachine` `CaptureQuota` + 触发几何 |
| `apps/crayfish-fight/manifest.json` | 160 | 3 模型声明、5 组 config_schema、detection+behavior 两组 output.fields、`render.boxes.color_by=sex` |
| `apps/crayfish-fight/tests/test_logic.py` | 284 | 29 个 pytest 用例 |
| `apps/crayfish-fight/tools/export_onnx.py` | 170 | Mac 上导出 4 个 ONNX |
| `apps/crayfish-fight/tools/convert_rknn.sh` | 183 | x86 Docker 内 ONNX→RKNN（**未执行**） |
| `apps/crayfish-fight/README.md` | 188 | 中文：架构图、模型指标、部署、调参、限制 |
| `apps/crayfish-fight/models/README.md` | — | 未入库（`.gitignore:14` 忽略 `apps/*/models/`），仅本地说明产物命名 |

本项目（未纳入 git，本仓非 git 仓库）：`export/{det_v1_n,det_v1_s,sex_cls,behavior_cls}.onnx` + `export/export_summary.json`。

**未改动任何现有文件**：`git status` 里的 14 个 ` M` 条目全部来自并发会话，本次没有触碰（见 EVIDENCE §3）。

---

## 2. 关键设计点

### 2.1 类序从权重读出，不靠约定

`YOLO(best.pt).names` 实测：

- `runs/sex_cls/best.pt` → `{0: 'female', 1: 'male'}`
- `runs/behavior_cls/best.pt` → `{0: 'fight', 1: 'harass', 2: 'none'}`
- 两个检测器 → `{0: 'crayfish'}`

写死进 `logic.py` 的 `SEX_LABELS` / `BEHAVIOR_LABELS` 与 `manifest.json` 的 `models[].classes`，`export_onnx.py` 每次导出会把类序打印并写进 `export_summary.json`。**换模型必须同步这三处**，错位不会报错。

### 2.2 `model_frame` 用 `hw-roi`，不是任务书写的 `hw-direct`

任务书与 PLAN §1.1 写的是 `hw-direct`。实际读 `kit/app.py:1159 crop_roi_hw` 与 `apps/face-analysis/app.py` 后改成 `hw-roi`，理由是硬约束不是偏好：

- 级 A（性别）和级 3（行为）都要对**相机原始帧**做 per-object crop；
- `hw-direct` 模式下 frame 不带 `roi_cropper`，且 `frame.data` 存的是 letterbox，`crop_roi_hw` 会退化成对 letterbox 做 numpy 裁剪 —— **裁到的是错的像素区域**（`kit/app.py:1191` 的注释明确说明这一点）；
- `hw-roi` 让 ROI 直接走 RGA 读 dma-buf，正是 face-analysis 二级模型的做法。

单模型 app（yolo-detector）才适用 `hw-direct`。

### 2.3 坐标契约

内部一律**原图像素 xyxy**（`kit.runtime.postprocess.detect` 的输出空间），`emit()` 的 `OfficialResultSink` 按 `frame.w/h` 归一化到 `[0,1]` 再注入 OSD（`kit/adapters/result_sink.py:228`）。所以 app 侧传像素、manifest 里 `"coord": "pixel_xyxy"`，与 yolo-detector / retail-vision 一致；app 内唯一显式归一化的地方是采集 json 的 `union_box_norm`，让落盘记录与分辨率无关。

### 2.4 漏斗的成本结构

检测每帧 1 次；性别分类只在每条新 track 的前 `sex_vote_frames`（默认 10）帧各 1 次，settle 后永不再跑；行为分类只在触发帧、每对 1 次。级 2 是纯算术（IoU + 中心距 vs 平均框对角线），零推理。

### 2.5 逻辑与流水线分离

跨帧判定全部在 `logic.py`，不 import numpy / kit / rknn，因此能在 Mac 上完整单测；`app.py` 只回答"这一帧要做什么"。这是把 29 个用例跑在无设备环境的前提。

### 2.6 三个容易做错、这里没做错的地方

1. **按 track 而非按检测下标归属**：性别票、靠近滑窗、行为状态机全部以 `track_id` 为键（face-analysis 曾因按下标缓存把一个人的情绪发给另一个人）。
2. **滑窗是 5-of-8 不是 5 连续**：漏检一帧不清零，接近过程中掉一帧不会取消触发。
3. **落盘不按分类结果过滤**：被判 `none` 的触发要么是真负例（透视重叠——`none` 类最缺的难例），要么是漏判，两者都是再训练要的样本。

### 2.7 热更新

除 `capture_dir` / `capture_full_frame_px`（`apply:"restart"`）外全部 `apply:"live"`。`on_params_changed` 把派生对象**就地改**而不重建，SIGHUP 不会丢 track 身份、不会丢已累计的性别票、不会关掉进行中的行为事件。

---

## 3. export 实跑结果

Mac 上实跑通过（`uv run --with ultralytics --with onnx --with onnxslim`）。检测器切 raw head 得 6 个输出（3×box `[1,64,H,W]` + 3×cls `[1,1,H,W]`，nc=1），DFL/NMS 留给设备侧 `kit.runtime.postprocess.detect`；两个分类器整图导出，输出 `[1,2]` / `[1,3]`。全部 **IR 7 / opset 12 / 静态 batch 1**。

| 产物 | 大小 | 输入 | 输出 |
|---|---|---|---|
| `det_v1_n.onnx` | 10.4 MB | `images [1,3,640,640]` | 6 raw head |
| `det_v1_s.onnx` | 37.7 MB | `images [1,3,640,640]` | 6 raw head |
| `sex_cls.onnx` | 6.2 MB | `images [1,3,128,128]` | `output0 [1,2]` |
| `behavior_cls.onnx` | 6.2 MB | `images [1,3,224,224]` | `output0 [1,3]` |

原始 `inspect_onnx.py` 输出见 EVIDENCE §1。

## 4. 转换脚本（未执行）

`tools/convert_rknn.sh` 在 x86 Docker（rknn-toolkit2 2.3.x，须与设备 librknnrt 2.3.2 同 minor）内跑。三份校准集按各自输入分布取，脚本头部写了取图命令：

- 检测器：spark `~/crayfish-fight/data/site/site_1080/` **步长抽样** 300 张（不是 `head -300`——该集是 4 个连续时段 1 fps，前 300 张是同一光照条件）；
- 性别：`data/sex/sex/train` 展平抽 300 张（已是 app 的 crop 几何）；
- 行为：`data/behavior/behavior/train` 展平抽 300 张。

展平是必须的：`convert.py` 的 dataset builder 用 `Path(dataset_dir).iterdir()`，不递归。

脚本带预检（rknn 可导入、ONNX 存在、校准图数量），支持 `QUANT=fp16` 先打通链路、`MODELS=...` 只转子集。归一化（/255）烘进 rknn，设备端喂 raw uint8，app 里没有再除 255。

## 5. pytest

29 passed。覆盖：触发几何（尺度无关、边界严格 `<`、union+clip）、性别投票（多数票 / 低置信记 unknown / settle 后不再改 / unknown 输平票 / drop 释放）、滑窗（N 中 M、容忍漏帧、分开后衰减、pair 遗忘、drop_track）、行为状态机（连续确认才起、单帧噪声不释放、迟滞释放、fight↔harass 切换、超时关闭、`none` 永不触发、duration 计算）、配额（分钟滚动窗、日配额跨天重置、0 值禁用）。

写测试过程中改掉了实现里的一处真 bug：`SexVoter._recompute` 原写法在 "2 female vs 2 unknown" 时返回 unknown，与"unknown 只在严格最大时才胜出"的设计不符，已改成 unknown 输平票（真正的 female/male 平票才回 unknown）。

顺带跑了仓内 `apps/test_manifest_schema.py`：14 passed / 63 subtests，唯一失败项是 `intrusion-detection.status_interval`（并发会话的 app，与本次无关）。

## 6. git commit

均在 `recamera_pro` 仓，**未 push**，无 Co-Authored-By 尾注：

```
d9d277f docs(crayfish-fight): README（架构、模型指标、部署、调参、限制）
206ac31 feat(crayfish-fight): app 本体与 manifest
0393e4f feat(crayfish-fight): 跨帧业务逻辑（纯 Python）+ 单测
e90cff8 feat(crayfish-fight): 模型导出与 RKNN 转换脚本
```

## 7. 下一步

1. 在 x86 Docker 内跑 `convert_rknn.sh`（先 `QUANT=fp16` 打通，再 int8）；
2. 设备上 `device_verify.py` 逐个验证加载；
3. 三个 `.rknn` 放进 `apps/crayfish-fight/models/` → `market/packaging/build.py` 打包 → 装包激活；
4. WS `:8124` 看 `detection` / `behavior` 事件，按 README §4 的次序调 `conf` → `proximity_k` → `behavior_streak`。

---

# EVIDENCE

## §1 inspect_onnx 原始输出

```
########## det_v1_n
===  export/det_v1_n.onnx
 IR 7  opset [12]
  IN  images [1, 3, 640, 640]
  OUT /model.23/cv2.0/cv2.0.2/Conv_output_0 [1, 64, 80, 80]
  OUT /model.23/cv2.1/cv2.1.2/Conv_output_0 [1, 64, 40, 40]
  OUT /model.23/cv2.2/cv2.2.2/Conv_output_0 [1, 64, 20, 20]
  OUT /model.23/cv3.0/cv3.0.2/Conv_output_0 [1, 1, 80, 80]
  OUT /model.23/cv3.1/cv3.1.2/Conv_output_0 [1, 1, 40, 40]
  OUT /model.23/cv3.2/cv3.2.2/Conv_output_0 [1, 1, 20, 20]
  nodes: 296
########## det_v1_s
===  export/det_v1_s.onnx
 IR 7  opset [12]
  IN  images [1, 3, 640, 640]
  OUT /model.23/cv2.0/cv2.0.2/Conv_output_0 [1, 64, 80, 80]
  OUT /model.23/cv2.1/cv2.1.2/Conv_output_0 [1, 64, 40, 40]
  OUT /model.23/cv2.2/cv2.2.2/Conv_output_0 [1, 64, 20, 20]
  OUT /model.23/cv3.0/cv3.0.2/Conv_output_0 [1, 1, 80, 80]
  OUT /model.23/cv3.1/cv3.1.2/Conv_output_0 [1, 1, 40, 40]
  OUT /model.23/cv3.2/cv3.2.2/Conv_output_0 [1, 1, 20, 20]
  nodes: 296
########## sex_cls
===  export/sex_cls.onnx
 IR 7  opset [12]
  IN  images [1, 3, 128, 128]
  OUT output0 [1, 2]
  nodes: 144
########## behavior_cls
===  export/behavior_cls.onnx
 IR 7  opset [12]
  IN  images [1, 3, 224, 224]
  OUT output0 [1, 3]
  nodes: 144
```

类序（export 脚本原始打印）：

```
[export] det_v1_n: classes={0: 'crayfish'}
[export] det_v1_s: classes={0: 'crayfish'}
[export] sex_cls: classes={0: 'female', 1: 'male'}
[export] behavior_cls: classes={0: 'fight', 1: 'harass', 2: 'none'}
```

产物 listing：

```
$ ls -la export/
-rw-r--r--@ 1 harvest  staff   6165896 Aug 24 07:20 behavior_cls.onnx
-rw-r--r--@ 1 harvest  staff  10410099 Aug 24 07:20 det_v1_n.onnx
-rw-r--r--@ 1 harvest  staff  37733695 Aug 24 07:20 det_v1_s.onnx
-rw-r--r--@ 1 harvest  staff      2717 Aug 24 07:20 export_summary.json
-rw-r--r--@ 1 harvest  staff   6160750 Aug 24 07:20 sex_cls.onnx
```

## §2 pytest 原始输出

```
$ cd /Users/harvest/project/recamera/recamera_pro
$ uv run --with pytest --python 3.11 pytest apps/crayfish-fight/tests/ -q
.............................                                            [100%]
29 passed in 0.01s
```

仓内 manifest 规范测试（唯一失败来自并发会话的 intrusion-detection）：

```
$ uv run --with pytest --with numpy --python 3.11 pytest apps/test_manifest_schema.py -q
E       - ['intrusion-detection.status_interval']
E       + [] : ['intrusion-detection.status_interval']
apps/test_manifest_schema.py:139: AssertionError
=========================== short test summary info ============================
FAILED apps/test_manifest_schema.py::IntegerSemanticsTests::test_no_other_integer_looking_number_key_slipped_in
1 failed, 14 passed, 63 subtests passed in 0.43s
```

## §3 git log / git status

```
$ git log --oneline -5
d9d277f docs(crayfish-fight): README（架构、模型指标、部署、调参、限制）
206ac31 feat(crayfish-fight): app 本体与 manifest
0393e4f feat(crayfish-fight): 跨帧业务逻辑（纯 Python）+ 单测
e90cff8 feat(crayfish-fight): 模型导出与 RKNN 转换脚本
125cdc9 docs(runtime): 更正 ctypes 后端的存在理由

$ git ls-files apps/crayfish-fight
apps/crayfish-fight/README.md
apps/crayfish-fight/app.py
apps/crayfish-fight/logic.py
apps/crayfish-fight/manifest.json
apps/crayfish-fight/tests/test_logic.py
apps/crayfish-fight/tools/convert_rknn.sh
apps/crayfish-fight/tools/export_onnx.py

$ git status --porcelain | head -20
 M apps/face-analysis/app.py
 M apps/face-analysis/manifest.json
 M kit/__init__.py
 M kit/events.py
 M kit/logic/tracker.py
 M kit/runtime/postprocess/classify.py
 M kit/tests/test_face_shape_equivalence.py
 M market/appmgr/installer.py
 M market/appmgr/server.py
 M market/catalog/catalog.json
 M market/catalog/gen_catalog.py
 M release/build-release.sh
 M release/pkg/MANIFEST.txt
 M release/pkg/README.md
?? apps/intrusion-detection/
?? docs/guide/face-attribute-accuracy.md
?? kit/logic/attributes.py
?? kit/runtime/engine.py.bak-pre-ctypes
?? market/appmgr/kitversion.py
?? market/appmgr/tests/test_kitversion.py
```

上面 14 个 ` M` 与其余 `??` 均为并发会话遗留，本次未触碰；`apps/crayfish-fight/` 已全部入库故不再出现在 untracked 列表中。`apps/crayfish-fight/models/` 被 `.gitignore:14 apps/*/models/` 忽略（预期行为，rknn 产物不入库）。
