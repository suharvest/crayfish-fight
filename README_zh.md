# crayfish-fight — 本地端侧龙虾分类与打斗行为预测

<p align="center">
  <a href="README.md">English</a> | <strong>简体中文</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Device-reCamera%20Pro%20(RV1126B)-0078D4" alt="Device: reCamera Pro">
  <img src="https://img.shields.io/badge/Models-YOLO11%20%C2%B7%20RKNN%20int8-10B981" alt="Models: YOLO11 RKNN int8">
  <img src="https://img.shields.io/badge/Release-v0.1.2%20(7.0%20MB)-F59E0B" alt="Release v0.1.2">
  <img src="https://img.shields.io/badge/Code-Apache%202.0-blue" alt="Code License: Apache-2.0">
  <img src="https://img.shields.io/badge/Weights%20%26%20Imagery-CC%20BY--NC%204.0-lightgrey" alt="Weights License: CC BY-NC 4.0">
</p>

**面向水槽红螯螯虾（澳洲淡水龙虾）训练的本地分类与行为预测模型，直接部署在边缘相机设备（reCamera Pro）上运行——无需云端服务器，在设备本地实时完成龙虾检测、性别分类和打斗/骚扰行为预测，视频不出场，只输出告警事件与截图。**

| 本地端侧检测（现场 `mAP50 0.950`） | 性别分类与打斗对预测 | 8 帧连续动作拼图输入（异常召回 `0.95`） |
| :---: | :---: | :---: |
| ![v2 清晰场景检测](docs/story_assets/09_v2清晰场景检测.jpg) | ![VLM 标注与性别打斗着色](docs/story_assets/03_VLM标注_性别着色与fight对框.jpg) | ![时序 8 帧拼图输入](docs/story_assets/06_时序8帧拼图输入.jpg) |

---

## 核心能力

本项目针对侧拍养殖水槽场景，训练了一套轻量化龙虾检测与行为分类模型，并打包为 7.0 MB 的端侧部署包：

- **本地设备直接运行**：全部推理在相机自带的 3 TOPS NPU（reCamera Pro / RV1126B）上完成，不依赖外接服务器；视频画面留在本地，仅上报事件截图与结构化元数据。
- **实时行为预测**：持续跟踪水槽内每只龙虾，当两只虾持续靠近时，自动触发单帧快速粗筛 + 8 帧动作确认，识别 `fight`（打斗）与 `harass`（骚扰）异常行为。
- **自动识别公母**：每出现一只新追踪的龙虾，自动截取个体画面多帧投票判定 `male`（公）/ `female`（母），不确定时输出 `unknown`。
- **自带数据回流能力**：每次触发靠近或告警时，按配额在本地保存截图与标注信息，便于后续持续微调模型。

---

## 快速部署（reCamera Pro）

下载最新部署包 [`release/crayfish-fight-v0.1.2-core.tar.gz`](release/crayfish-fight-v0.1.2-core.tar.gz)（7.0 MB，内含 4 个 int8 模型、应用代码与校验脚本），通过 ADB 推送到设备：

```bash
tar -xzf release/crayfish-fight-v0.1.2-core.tar.gz
cd crayfish-fight-v0.1.2
./install.sh <设备IP>
```

先在设备上验证模型能否正常加载，再启动应用：

```bash
adb push tools/device_verify.py /userdata/device_verify.py
adb shell "cd /userdata && /userdata/rknnenv/bin/python3 device_verify.py /userdata/local/apps/crayfish-fight/models/det_v1_n_rawhead_int8.rknn"
adb shell "export PYTHONPATH=/userdata/local:/userdata/sdk/python:\$PYTHONPATH; export LD_LIBRARY_PATH=/oem/usr/lib:\$LD_LIBRARY_PATH; /userdata/rknnenv/bin/python -m kit.run /userdata/local/apps/crayfish-fight"
```

启动后，结果通过本机 WebSocket（`127.0.0.1:8124`）输出，RTSP 画面叠加按性别着色的检测框，触发样本保存在 `/userdata/crayfish/`。
完整前置检查、4 个模型逐项验证、参数调优与排错步骤见 [`release/DEPLOY.md`](release/DEPLOY.md) 与 [`release/README.md`](release/README.md)。

---

## 训练成果与模型指标

| 模型 | 任务 | 输入尺寸 | 指标 | 说明 |
|---|---|---|---|---|
| `det_v2_n`（yolo11n） | 虾检测 | `640×640` | **现场域 val mAP50 `0.950`**（P `0.914` / R `0.880`） | 部署选定版本；15% 失焦模糊增广改善虚焦场景分框 |
| `sex_cls`（yolo11n-cls） | 性别分类 | `128×128` | **top1 `0.820`** | `male` / `female` + 部署阈值与多帧投票出 `unknown` |
| `behavior_cls`（yolo11n-cls） | 单帧行为粗筛 | `224×224` | 异常二分类 recall `0.675–0.775` / precision `0.816–0.90`（多版本，见 PLAN §3.0） | 在线级 3，触发快速判定；`fight`/`harass` 细分不稳定，粗筛用 |
| `behavior_temporal`（yolo11n-cls） | 8 帧时序行为确认 | `448×448`（2×4 拼图） | **异常二分类 recall `0.95` / precision `0.905`**（`temporal_v3`） | 级 4 二次确认，行为分类主线；`fight`/`harass` 互混，报警按合并异常口径处理 |

- **部署包**：[`release/crayfish-fight-v0.1.2-core.tar.gz`](release/crayfish-fight-v0.1.2-core.tar.gz)，MD5 `dc56a2e844fc77a3bedde425e6f446c6`（7.0 MB，含 4 个 int8 RKNN + app 代码 + `DEPLOY.md`，尚未做真机联调——见[遗留事项](#遗留事项)）。
- 数字来源：[`docs/PLAN.md`](docs/PLAN.md) §3.0 / §3.0b / §3.3、[`docs/p6_release.md`](docs/p6_release.md) §7；完整 4 天落地复盘见 [`docs/PROJECT_STORY.md`](docs/PROJECT_STORY.md)。

---

## 工作原理（设备端四级漏斗）

打斗与骚扰在时间上很稀疏，应用通过“检测 → 靠近触发 → 单帧粗筛 → 8 帧动作确认”的四级漏斗，让 3 TOPS 端侧设备在多只龙虾同框时也能稳定运行：

```mermaid
flowchart LR
    A["摄像头帧 (1080p)"] --> B["① 检测<br/>YOLO11n (640²)"]
    B --> C["② 跟踪 + 靠近触发<br/>零 NPU 算力"]
    C --> D["性别投票<br/>新目标前 10 帧 (128²)"]
    C --> E["③ 单帧行为粗筛<br/>触发时 (224²)"]
    E --> F["④ 8 帧动作确认<br/>2×4 ROI 拼图 (448²)"]
    F --> G["事件状态机<br/>只报 start/change/end"]
```

```text
摄像头帧 (1080p, ~10-15fps)
   │
   ▼ [级 1] 检测   YOLO11n（单类 crayfish，int8 rknn）→ bbox
   │                接 ByteTrack 风格 tracker 给 track_id
   ▼ [级 2] 靠近触发（零成本规则）
   │                两只虾中心距 < k×体长 或 IoU>0，持续 ≥N 帧 → 触发
   │                截两框并集 +15% margin 为交互 ROI，同时是数据采集点
   ▼ [级 3] 单帧粗筛   ROI 分类（fight/harass/none，224² int8），在线快速判定
   ▼ [级 4] 时序确认   behavior_temporal：事件内 8 帧 ROI 拼图（448² int8）
                        二次判定，异常事件 recall/precision 显著优于单帧
   → 事件上报：时间戳、ROI 截图、track_id、行为判定、性别（独立单只 crop 分类器）
```

性别分类器与检测/行为链路并行，对每只虾的新 track 投票一次（`male`/`female`/`unknown`），不参与触发判定。8 帧时序模型把连续 8 帧交互区域拼成一张 2×4 图，直接复用普通 2D 分类网络，无需 3D 卷积或特殊算子即可在端侧识别动作变化。

---

## 目录导览

| 目录 | 内容 |
|---|---|
| [`release/`](release/) | 历次发布包（`v0.1.0` / `v0.1.1` / `v0.1.2`）+ `DEPLOY.md` + `README.md` + 分享包 |
| [`export/`](export/) | 训练权重导出的 ONNX + RKNN（`export/rknn/`）+ 导出汇总 |
| [`runs/`](runs/) | 各模型各版本训练输出（Ultralytics 标准结构） |
| [`scripts/`](scripts/) | 训练/采集/标注/时序原型脚本 |
| [`docs/`](docs/) | 方案总纲、项目复盘、各阶段调研/训练报告、标注审计、资源清单 |
| `data/samples/` | 参考图 |
| `data/labels/` | 各版本标注结果 jsonl/json（`site`/`sideview`/`gold19`/事件等，见下文“数据归位说明”） |
| `data/labeled/` | VLM + 人工标注最终结果（YOLO 格式，本地训练目录） |
| `data/raw/` | 设备/现场采集原始数据（不入 git，含大文件） |
| `data/transfer/` | 训练用打包数据集（`yolo_v1/v2_det.tgz` 等，不入 git） |
| `data/cls_behavior_v2/` | 行为分类训练集（session 级重切版本，不入 git） |
| `data/videos/` | 参考视频（不入 git） |

<details>
<summary><strong>docs 阅读顺序（17 份阶段文档 + 支撑文档）</strong></summary>

1. **[`docs/PLAN.md`](docs/PLAN.md)** — 总纲：系统架构、数据飞轮、分阶段计划、训练结果汇总（§3.0/3.0b/3.3）、客户标注标准（§3.2）、待定事项
   （[`docs/PROJECT_STORY.md`](docs/PROJECT_STORY.md) 是同一时期整理的复盘叙述文档，按时间线记录做了什么/错了什么/怎么修，与 `PLAN.md` 互补，建议一并读）
2. `docs/p1_spark_setup.md` — Spark 训练环境搭建 + UDEEP 数据集下载
3. `docs/p1_roboflow_download.md` — Roboflow 公开数据集（aquatest/kmpgg）下载
4. `docs/p1b_dedup_vlm.md` — 公开数据集去重 + VLM 抽检 + 提示词迭代
5. `docs/p1c_v0_train.md` — aquatest 补标 + v0 检测器训练（公开数据域，现场不可用）
6. `docs/p2a_sideview_frames.md` — 公开侧拍/俯拍打斗视频抽帧 + VLM 预标（`sideview_v1`）
7. `docs/p2b_v05_train.md` — v0.5 数据集组装 + 续训（epoch 30 中断，partial 结果）
8. `docs/p3a_site_labeling.md` — 现场侧拍数据准备与 VLM 预标
9. `docs/p3b_cls_train.md` — 检测 v1 / 性别分类 / 行为分类三数据集构建
10. `docs/p4_app_impl.md` — 设备端 app 实现（`recamera_pro` 仓 `crayfish-fight` kit app）
11. `docs/p5_rknn_convert.md` — RKNN 转换（曾阻塞于磁盘空间，已解决过程见文档）
12. `docs/p6_release.md` — 发布打包全过程（v0.1.0 → v0.1.1 → v0.1.2），含最终包 EVIDENCE
13. `docs/p7_batch2_labeling.md` — 第二批现场数据 VLM 标注结果分析
14. `docs/p9_box_audit.md` — 检测训练集 GT 框质量审计
15. `docs/p10_det_v2.md` — 检测训练集 v2：坏框清理 + 现场重标 + batch2 并入
16. `docs/p11_temporal_app.md` — 时序行为分类集成进 `crayfish-fight` app
17. `docs/p12_folder_tidy.md` — 目录整理记录

之后按需查：
- `docs/label_audit.md` — 行为正例标签人工审计（213 个正例逐张过）
- `docs/vlm_prompt_log.md` — VLM 整体框标注提示词迭代记录
- `docs/RESOURCES.md` — 数据/模型资产总表

其余（`dataset_survey.md`、`spark_env.md`、`fleet_exec_fix.md`、`fleet_install.md`、`video_sources.md`、`review_pi*.md`）是调研/工具类支撑文档，随查随用。

</details>

---

## 数据流水线复现

大致顺序：
1. 下载公开数据集（清单见 [`DATA.md`](DATA.md)，对应 `docs/p1_roboflow_download.md` / `docs/p1b_dedup_vlm.md`）
2. 用 `scripts/build_v1_det.py` 组装检测训练集，`scripts/build_cls_sex.py` / `scripts/build_cls_behavior.py` 组装分类训练集
3. 训练在 vast.ai 4090 上运行（`scripts/vast_train_det.sh`），检测/分类分别对应 `docs/p1c_v0_train.md` / `docs/p10_det_v2.md` 与 `docs/p3b_cls_train.md`
4. 时序行为模型走 `scripts/temporal_proto.py`（8 帧 ROI 拼图方案，对应 `docs/PLAN.md` §3.3）
5. 权重导出 ONNX（`export/`）→ RKNN int8（`export/rknn/`，转换环境与踩坑见 `docs/p5_rknn_convert.md`）
6. 打包发布（`docs/p6_release.md`）

VLM 标注全程跑在 Spark（Qwen3.5-35B-A3B-FP8 vLLM 服务），标注流程见 `docs/PROJECT_STORY.md` §5。

> **数据归位说明**：目录整理时把 `data/` 根目录下散落的 `site_batch2*.jsonl`、`site_full*.jsonl`、`sideview_v6.jsonl`、`gold19_*.jsonl`、`*_events.json`、`v8_newpos_sample.json` 统一移入 `data/labels/`；`docs/` 内历史文档保留原始相对路径引用不改，实际文件位置以 `data/labels/` 为准。

---

## 遗留事项

1. **设备端 448² 时延未实测**：`behavior_temporal` 输入 448²，`temporal_budget` 等参数默认值下的真机单帧时延尚未在 reCamera Pro 上跑通（设备此前处于离线状态，见 `docs/p6_release.md`）。
2. **现场补录不同个体打斗**：`fight` 类独立事件数不足（历次训练仅 7–10 个独立事件），单帧/时序模型的 `fight` 细分泛化仍弱，需要现场补录更多形态差异明显的对攻事件。
3. **`fight`/`harass` 细分**：时序模型异常二分类（`fight`+`harass` 合并）表现良好（recall `0.95` / precision `0.905`），但两类互混本质未解决，当前部署按合并异常口径报警，不单独依赖细类标签分级。

---

## 分享轻量包与本地磁盘说明

- **分享轻量包**：[`release/crayfish-share-20260826.zip`](release/crayfish-share-20260826.zip)（9.2 MB）——面向同事的精简分享包，包含原 `README.md` + `docs/` 下全部 `.md` 文档 + `docs/vis/` 代表图 + `release/crayfish-fight-v0.1.2-core.tar.gz`。

<details>
<summary><strong>本地工作区磁盘占用与可清理项清单（不入 git 的大文件说明）</strong></summary>

| 目录/文件 | 大小 | 说明 |
|---|---|---|
| `data/raw/` | 5.2G | 现场/设备采集原始数据，含 `site_1080.tgz`（945M） |
| `data/transfer/` | 3.9G | 训练打包集，含 `yolo_v2_det.tgz`（1.7G）、`yolo_v1_det.tgz`（1.6G）——**可删/可归档 Spark**（训练集可从 `data/labels/` + 脚本重新组装） |
| `data/cls_behavior_v2/` | 468M | 行为分类训练集（session 级重切） |
| `runs/` | 232M | 各版本训练产物（含大量 checkpoint），非最终权重的中间 epoch 可清 |
| `export/` | 146M | ONNX + rknn 导出产物，体积小，建议保留 |
| `release/` | 260M | 三个历史发布包（v0.1.0 完整含 extras 53M、v0.1.1 53M、v0.1.2 59M），**旧版 v0.1.0/v0.1.1 目录及其 extras 包可归档 Spark**，仅保留最终 `v0.1.2` 与其 core 包 |
| `data/raw/site_1080.tgz`（945M）、`data/transfer/yolo_v1_det.tgz`（1.6G）、`data/transfer/yolo_v2_det.tgz`（1.7G） | — | 单文件 >500MB，**标注为可删/可归档 Spark**：均为可从标注 jsonl + 原始现场图/公开数据重新打包的中间产物 |

以上均为列清单记录，未自动删除任何本地文件。

</details>

---

## 许可协议与数据署名

- **代码与文档**：采用 [Apache-2.0](LICENSE) 协议。
- **模型权重与现场图像**（`runs/`、`export/`、`release/`、`data/samples/`、`data/labels/`、`docs/story_assets/`）：按 **CC BY-NC 4.0**（署名-非商业）提供，详见 [`NOTICE-WEIGHTS.md`](NOTICE-WEIGHTS.md)；公开数据集来源与署名见 [`DATA.md`](DATA.md)。
