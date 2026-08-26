# crayfish-fight — 螯虾打斗行为识别

侧拍水槽场景下，用 reCamera Pro（RV1126B，3 TOPS NPU）端侧跑通"检测 → 跟踪 → 靠近触发 → 行为判定"的螯虾打斗/骚扰事件识别，视频不出场，只回传事件截图与元数据。

## 系统架构（设备端 4 级流水线）

```
摄像头帧 (1080p, ~10-15fps)
   │
   ▼ [级 1] 检测   YOLO11n（单类 crayfish，int8 rknn）→ bbox
   │                接 ByteTrack 风格 tracker 给 track_id
   ▼ [级 2] 靠近触发（零成本规则）
   │                两只虾中心距 < k×体长 或 IoU>0，持续 ≥N 帧 → 触发
   │                截两框并集 +20% margin 为交互 ROI，同时是数据采集点
   ▼ [级 3] 单帧粗筛   ROI 分类（fight/harass/none，224² int8），在线快速判定
   ▼ [级 4] 时序确认   behavior_temporal：事件内 8 帧 ROI 拼图（448² int8）
                        二次判定，异常事件 recall/precision 显著优于单帧
   → 事件上报：时间戳、ROI 截图、track_id、行为判定、性别（独立单只 crop 分类器）
```

性别分类器与检测/行为链路并行，对每只虾的新 track 投票一次（male/female/unknown），不参与触发判定。

## 最终成果

| 模型 | 任务 | 指标 | 说明 |
|---|---|---|---|
| `det_v2_n`（yolo11n, 640²） | 虾检测 | **现场域 val mAP50 0.950**（P 0.914 / R 0.880） | 部署选定版本；15% 失焦模糊增广改善虚焦场景分框 |
| `sex_cls`（yolo11n-cls, 128²） | 性别分类 | **top1 0.820** | male/female + 部署阈值出 unknown |
| `behavior_cls`（yolo11n-cls, 224²） | 单帧行为粗筛 | 异常二分类 recall 0.675-0.775 / precision 0.816-0.90（多版本，见 PLAN §3.0） | 在线级 3，触发快速判定；fight/harass 细分不稳定，粗筛用 |
| `behavior_temporal`（448² 8帧拼图） | 时序行为确认 | **异常二分类 recall 0.95 / precision 0.905**（temporal_v3） | 级 4 二次确认，是行为分类主线；fight/harass 互混，报警按合并异常口径处理 |

**部署包**：`release/crayfish-fight-v0.1.2-core.tar.gz`，md5 `dc56a2e844fc77a3bedde425e6f446c6`（7.0 MB，含 4 个 int8 rknn + app 代码 + DEPLOY.md，未做真机联调——见遗留事项）。

数字来源：`docs/PLAN.md` §3.0 / §3.0b / §3.3，`docs/p6_release.md` §7。

## 目录导览

| 目录 | 内容 |
|---|---|
| `docs/` | 方案总纲、各阶段调研/训练报告、标注审计、资源清单 |
| `data/samples/` | 用户给的参考图 |
| `data/labels/` | 各版本标注结果 jsonl/json（site/sideview/gold19/事件等，历次迭代产物，见下文"数据归位说明"） |
| `data/labeled/` | VLM + 人工标注最终结果（YOLO 格式） |
| `data/raw/` | 设备/现场采集原始数据（不入 git，含大文件，见"磁盘占用"） |
| `data/transfer/` | 训练用打包数据集（yolo_v1/v2_det.tgz 等，不入 git） |
| `data/cls_behavior_v2/` | 行为分类训练集（session 级重切版本） |
| `data/videos/`、`data/samples/` | 参考视频/图片 |
| `scripts/` | 训练/采集/标注/时序原型脚本 |
| `export/` | 训练权重导出的 ONNX + rknn（`export/rknn/`）+ 导出汇总 |
| `runs/` | 各模型各版本训练输出（ultralytics 标准结构） |
| `release/` | 历次发布包（v0.1.0/0.1.1/0.1.2）+ DEPLOY.md + tar 包 |

## docs 阅读顺序

1. **`PLAN.md`** — 总纲：系统架构、数据飞轮、分阶段计划、训练结果汇总（§3.0/3.0b/3.3）、客户标注标准（§3.2）、待定事项
   （`PROJECT_STORY.md` 是同一时期整理的复盘叙述文档，按时间线记录做了什么/错了什么/怎么修，与 PLAN.md 互补，建议一并读）
2. `p1_spark_setup.md` — Spark 训练环境搭建 + UDEEP 数据集下载
3. `p1_roboflow_download.md` — Roboflow 公开数据集（aquatest/kmpgg）下载
4. `p1b_dedup_vlm.md` — 公开数据集去重 + VLM 抽检 + 提示词迭代
5. `p1c_v0_train.md` — aquatest 补标 + v0 检测器训练（公开数据域，现场不可用）
6. `p2a_sideview_frames.md` — 公开侧拍/俯拍打斗视频抽帧 + VLM 预标（sideview_v1）
7. `p2b_v05_train.md` — v0.5 数据集组装 + 续训（epoch 30 中断，partial 结果）
8. `p3a_site_labeling.md` — 现场侧拍数据准备与 VLM 预标
9. `p3b_cls_train.md` — 检测 v1 / 性别分类 / 行为分类三数据集构建
10. `p4_app_impl.md` — 设备端 app 实现（recamera_pro 仓 crayfish-fight kit app）
11. `p5_rknn_convert.md` — RKNN 转换（曾阻塞于磁盘空间，已解决过程见文档）
12. `p6_release.md` — 发布打包全过程（v0.1.0 → v0.1.1 → v0.1.2），含最终包 EVIDENCE
13. `p7_batch2_labeling.md` — 第二批现场数据 VLM 标注结果分析
14. `p9_box_audit.md` — 检测训练集 GT 框质量审计
15. `p10_det_v2.md` — 检测训练集 v2：坏框清理 + 现场重标 + batch2 并入
16. `p11_temporal_app.md` — 时序行为分类集成进 crayfish-fight app
17. `p12_folder_tidy.md` — 本次目录整理记录

之后按需查：
- `label_audit.md` — 行为正例标签人工审计（213 个正例逐张过）
- `vlm_prompt_log.md` — VLM 整体框标注提示词迭代记录
- `RESOURCES.md` — 数据/模型资产总表

其余（`dataset_survey.md`、`spark_env.md`、`fleet_exec_fix.md`、`fleet_install.md`、`video_sources.md`、`review_pi*.md`）是调研/工具类支撑文档，随查随用。

## 数据流水线复现

大致顺序：① 下载公开数据集（`scripts/` 里的下载/去重脚本，对应 `p1_roboflow_download.md`/`p1b_dedup_vlm.md`）→ ② 用 `scripts/build_v1_det.py` 组装检测训练集，`scripts/build_cls_sex.py`/`build_cls_behavior.py` 组装分类训练集 → ③ 训练在 vast.ai 4090 上跑（`scripts/vast_train_det.sh`），检测/分类分别对应 `p1c_v0_train.md`/`p10_det_v2.md`（检测）与 `p3b_cls_train.md`（分类）→ ④ 时序行为模型走 `scripts/temporal_proto.py`（8 帧 ROI 拼图方案，对应 PLAN §3.3）→ ⑤ 权重导出 ONNX（`export/`）→ RKNN int8（`export/rknn/`，转换环境与坑见 `p5_rknn_convert.md`）→ ⑥ 打包发布（`p6_release.md`）。VLM 标注全程跑在 Spark（`~/crayfish-fight/`，Qwen3.5-35B-A3B-FP8 vLLM 服务，`http://spark:8000/v1`），标注脚本与 prompt 版本见 `vlm_prompt_log.md`。

数据归位说明：本次整理把 `data/` 根目录下散落的 `site_batch2*.jsonl`、`site_full*.jsonl`、`sideview_v6.jsonl`、`gold19_*.jsonl`、`*_events.json`、`v8_newpos_sample.json` 统一移入 `data/labels/`；`docs/` 内文档保留原始相对路径引用不改（文档是历史记录），实际文件位置以 `data/labels/` 为准。

## 磁盘占用与可清理项

| 目录/文件 | 大小 | 说明 |
|---|---|---|
| `data/raw/` | 5.2G | 现场/设备采集原始数据，含 `site_1080.tgz`（945M） |
| `data/transfer/` | 3.9G | 训练打包集，含 `yolo_v2_det.tgz`（1.7G）、`yolo_v1_det.tgz`（1.6G）——**可删/可归档 Spark**（训练集可从 `data/labels/` + 脚本重新组装） |
| `data/cls_behavior_v2/` | 468M | 行为分类训练集（session 级重切） |
| `runs/` | 232M | 各版本训练产物（含大量 checkpoint），非最终权重的中间 epoch 可清 |
| `export/` | 146M | ONNX + rknn 导出产物，体积小，建议保留 |
| `release/` | 260M | 三个历史发布包（v0.1.0 完整含 extras 53M、v0.1.1 53M、v0.1.2 59M），**旧版 v0.1.0/v0.1.1 目录及其 extras 包可归档 Spark**，仅保留最终 `v0.1.2` 与其 core 包 |
| `data/raw/site_1080.tgz`（945M）、`data/transfer/yolo_v1_det.tgz`（1.6G）、`data/transfer/yolo_v2_det.tgz`（1.7G） | — | 单文件 >500MB，**标注为可删/可归档 Spark**：均为可从标注 jsonl + 原始现场图/公开数据重新打包的中间产物 |

以上均为**列清单，未删除任何文件**，是否清理/归档待确认。

## 遗留事项

1. **设备端 448² 时延未实测**：`behavior_temporal` 输入 448²，`temporal_budget` 等参数默认值下的真机单帧时延尚未在 reCamera Pro 上跑通（设备此前处于离线状态，见 `p6_release.md` 下一步）。
2. **现场补录不同个体打斗**：`fight` 类独立事件数不足（历次训练仅 7 个左右独立事件），单帧/时序模型的 fight 细分泛化仍弱，需要现场补录更多形态差异明显的对攻事件。
3. **fight/harass 细分**：时序模型异常二分类（fight+harass 合并）表现良好（recall 0.95/precision 0.90），但两类互混本质未解决，当前部署按合并异常口径报警，不单独依赖细类标签分级。

## 分享轻量包

`release/crayfish-share-20260826.zip` — 面向同事的精简分享包，内容：`README.md`（本文件）+ `docs/` 下全部 `.md` 文档 + `docs/vis/` 每类代表图（≤20 张）+ `release/crayfish-fight-v0.1.2-core.tar.gz`（部署核心包）。不含大体积训练数据/中间产物，完整数据见上文各目录。
