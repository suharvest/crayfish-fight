# p11 · 时序行为分类集成进 crayfish-fight app

日期：2026-08-25
改动仓库：`/Users/harvest/project/recamera/recamera_pro`（app 目录 `apps/crayfish-fight/`）
提交：`94c80cf`（logic + tests）、`40ad36b`（app + manifest + README）；未 push，未改动其它 app

---

## 1. 做了什么

把 PLAN §3.3 验证过的**拼帧时序分类**接成 app 的第 4 级，与现有单帧行为分类器协同：

- **单帧 `behavior_cls`** 保留为**即时粗筛**——触发帧立即出判定，供 `capture_reason=suspect` 标注与状态机快路径。
- **时序 `behavior_temporal`** 作为**确认**——攒够 8 帧才判，一票顶两票进同一个 `BehaviorStateMachine`。

依据：单帧模型 `fight` 召回最高 1/14，时序模型序列级异常二分类 recall 0.95 / precision 0.905（PLAN §3.3 temporal_v3）。

## 2. 类序实测（写进 manifest 之前）

```
$ uv run --no-project --with ultralytics python -c "
from ultralytics import YOLO
m = YOLO('runs/behavior_temporal_v3/weights/best.pt')
print('NAMES:', m.names)"
NAMES: {0: 'fight', 1: 'harass', 2: 'none'}
ARGS imgsz: 448
```

与单帧 `BEHAVIOR_LABELS` 完全一致，故 `logic.TEMPORAL_LABELS = list(BEHAVIOR_LABELS)`，manifest `models[].classes = ["fight","harass","none"]`，输入 `[1,448,448,3]`。

## 3. 设计与实现

### 3.1 `logic.py`（纯 Python，仍不 import numpy/kit/rknn）

| 新增 | 职责 | 关键决策 |
|---|---|---|
| `collage_slots()` / `collage_canvas_size()` | 2×4 → 896×448 网格的目标矩形 | 抽成**纯算术**单独单测：网格错了图仍然"看起来正常"，但对模型就是另一张图，不会报错 |
| `PairFrameBuffer` | 每对 8 张 224² crop 的 ring buffer | 每对 1.15 MB，是全 app 唯一跨帧持有像素的地方。`max_pairs`（默认 6，约 7 MB）封顶；超限**按靠近持续时长降序保留**，平票按 key 淘汰（确定性） |
| `TemporalScheduler` | 每帧最多 `budget` 次，同一对间隔 ≥ `stride` 帧 | **最久未跑优先**（没跑过的排最前），避免最小 track id 长期占住模型 |
| `BehaviorStateMachine.update(..., weight=1)` | 加权投票 | 时序 weight=2、单帧 weight=1；**释放侧不加权** |

### 3.2 拼图规范一致性（与 `scripts/temporal_proto.py:collage()`）

`app.py:_collage()` 按 `collage_slots()` 拷像素到 896×448 灰 114 画布，再做 896→448 的**精确 2:1 水平列对均值**。

实测对照（8 张随机噪声 crop）：

```
canvas shape mine/proto: (448, 896, 3) (448, 896, 3)
PRE-RESIZE LAYOUT IDENTICAL: True
```

降采样一步训练用的是 PIL BICUBIC，本实现用列对均值。在**真实拼图**（`data/cls_behavior_v2/temporal_v3/val/fight/*.jpg`）上实测差异：

```
['fight', 'ev63_0.jpg'] mean 0.1  p99 1 max 5
['fight', 'ev64_0.jpg'] mean 0.11 p99 1 max 6
['fight', 'ev64_1.jpg'] mean 0.11 p99 1 max 6
['fight', 'ev66_0.jpg'] mean 0.09 p99 1 max 4
['fight', 'ev66_1.jpg'] mean 0.1  p99 1 max 4
['fight', 'sv0_0.jpg']  mean 0.43 p99 5 max 15
worst mean abs diff on real imagery: 0.43 /255
```

平均绝对差 0.1–0.43/255，远在 int8 量化台阶之内。选列对均值而非 cv2 的理由：不依赖 cv2、没有插值核可选错、设备与主机结果逐位一致。

### 3.3 投票权重的实际效果（默认 `behavior_streak=3`）

| 证据组合 | 累计 streak | 上报 |
|---|---|---|
| 单帧 ×2 | 2 | 否 |
| 单帧 ×3 | 3 | 是 |
| 单帧 ×1 + 时序 ×1 | 3 | 是 |
| 时序 ×2 | 4 | 是 |

- 单帧路径保持原响应速度（3 帧起报），时序两次确认即可独立起报。
- **释放不加权**：一次时序 `none` 只花 1 个 miss，`behavior_release` 仍按判定次数计。
- 置信度 < `temporal_min_conf` 时时序**弃权**（不投票也不计 miss），不投 `none`——不确定的序列读数不该扣单帧路径正在确认的事件。

### 3.4 `app.py` 流水线改动

- 级 3 裁的那张 224² ROI **顺手** push 进 buffer，无额外 RGA 裁剪开销。
- 新增 5b（时序）与 5c（落盘）两段；落盘挪到时序之后，sidecar json 才能带上当帧最新的时序判定。
- 清理路径：track 死亡 → `drop_track`；虾对掉出触发集 → `retain()` 立即释放（不等状态机迟滞结束）；`temporal_enabled` 运行时关掉 → 当场清空缓冲。
- `models/behavior_temporal_int8.rknn` 缺失 → 告警一次后永久降级到单帧路径，app 不会起不来（模型句柄惰性解析，因为注册表在 `start()` 才填充）。

### 3.5 上报字段

`behavior` 事件与落盘 json 均新增 `temporal_verdict` / `temporal_conf`，为该对**最近一次**序列判定（受 stride/budget 影响，不一定来自当帧）。该对还没被看过时为 `null`——"序列模型说 none" 与 "序列模型还没看" 可区分。

### 3.6 `manifest.json`

- `models[]` 新增 `behavior_temporal`（`models/behavior_temporal_int8.rknn`, classify, `[1,448,448,3]`, int8, fight/harass/none）
- `config_schema` 新增 `temporal` 组，5 个 key 全部 `apply:"live"`：`temporal_enabled`(true) / `max_pairs`(6) / `temporal_stride`(4) / `temporal_budget`(1) / `temporal_min_conf`(0.5)
- `output.fields` 新增 `behavior_temporal_verdict` / `behavior_temporal_conf`
- **`version` 未改**（0.1.1），留给打包者

## 4. 算力论证：为什么几十对虾也压不垮

448² yolo11n-cls 单次约 **13 GFLOPs**（≈ 224² 单帧的 4 倍）。成本被两个独立闸门钉成常数：

1. `temporal_budget`（默认 1）：**每帧最多 1 次**，与就绪虾对数量无关。8 只虾 = 28 对，30 对与 2 对花同样的钱——这一条就把新增负载变成常数项。
2. `temporal_stride`（默认 4）：同一对两次推理至少隔 4 帧。@12 fps 约每 0.33 s 一个新判定，而缓冲的 8 帧覆盖约 0.66 s，相邻判定窗口重叠一半，事件不会从两窗之间漏掉。

内存：`max_pairs`(6) × 1.15 MB ≈ **7 MB** 封顶。

## 5. 遗留 / 需核实

1. **`behavior_temporal` 的 rknn 尚未转换**。`best.pt` 已训练，但 ONNX 导出与 448² int8 量化未做，`models/behavior_temporal_int8.rknn` 不存在。**校准集要用拼图而不是单帧 ROI**。
2. **未上真机**：13 GFLOPs / 次在 RV1126B 上的实际耗时未测，`temporal_budget=1` 是否会挤掉检测的帧率需实测。
3. **fight/harass 互混未解决**（PLAN §3.3）：temporal_v3 val 上 fight 召回 4/9，漏的都判成 harass、无一漏成 none。异常二分类可用，两级告警需现场复核。
4. **首次判定有 0.66 s 延迟**（@12 fps 需先攒 8 个触发帧）。

---

## EVIDENCE

### E1. pytest 原始输出（37 → 61，现有全部未破坏）

```
$ cd /Users/harvest/project/recamera/recamera_pro && uv run pytest apps/crayfish-fight/tests/ -q
.............................................................            [100%]
61 passed in 0.02s
```

新增 24 个测试覆盖：拼图几何（画布 896×448 / 阅读顺序 / 8 张纯色图逐格位置断言 / 无缝无重叠全覆盖 / 类序）、`PairFrameBuffer`（满 8 才 ready、ring 保留最新 8、按持续时长降序淘汰、平票确定性、`retain()`、`drop_track()`）、`TemporalScheduler`（预算上限、轮转不饿死、stride 拦截、**空帧也推进帧计数**、budget=0、budget>1、`drop_track()`）、加权投票（时序×2 独立起报、单帧×2 不起报、混合凑 streak、换 label 按自身权重重置、**释放侧不加权**、weight<1 钳到 1）。

### E2. 类序实测原始输出

```
$ uv run --no-project --with ultralytics python -c "
from ultralytics import YOLO
m = YOLO('runs/behavior_temporal_v3/weights/best.pt')
print('NAMES:', m.names)
print('ARGS imgsz:', m.ckpt.get('train_args',{}).get('imgsz'))"
NAMES: {0: 'fight', 1: 'harass', 2: 'none'}
ARGS imgsz: 448
```

### E3. manifest 结构校验 + 默认值与 app.py 交叉核对

```
JSON OK; models: ['crayfish_det', 'sex_cls', 'behavior_cls', 'behavior_temporal']
groups: ['detection', 'sex', 'proximity', 'behavior', 'temporal', 'capture']
version (unchanged): 0.1.1
```

26 个 config_schema key 与 app.py 类属性 fallback 逐一比对，全部 `OK`（无 MISS、无值不一致），含新增 5 个：

```
OK   temporal_enabled = True | app: True
OK   max_pairs = 6 | app: 6
OK   temporal_stride = 4 | app: 4
OK   temporal_budget = 1 | app: 1
OK   temporal_min_conf = 0.5 | app: 0.5
```

### E4. 拼图与 temporal_proto 一致性（见 §3.2 完整输出）

```
PRE-RESIZE LAYOUT IDENTICAL: True
worst mean abs diff on real imagery: 0.43 /255
```

### E5. git log / status 尾部

```
$ git log --oneline -3
40ad36b crayfish-fight: wire the temporal classifier in as stage D
94c80cf crayfish-fight: temporal collage geometry, pair buffer and scheduler in logic.py
ee7c5f7 chore(crayfish-fight): bump manifest version to 0.1.1 for capture-reason release

$ git status --short apps/crayfish-fight/
(空 —— app 目录全部已提交，未 push)
```

提交前 `apps/crayfish-fight/` 工作区干净（仓库其它目录有本任务无关的既有改动，未触碰）。改动文件 5 个：`logic.py`、`app.py`、`manifest.json`、`README.md`、`tests/test_logic.py`。
