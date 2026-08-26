# 螯虾打斗行为识别 — 总体方案

状态：v0.1 草案（2026-08-23）。待 `dataset_survey.md` / `spark_env.md` 两份调查回填后更新。

## 0. 对象与场景

- 样本图 `data/samples/sample_001_two_crayfish_facing.jpg`：两只螯虾在蓝底水槽中正面相对、螯足交叠。形态特征（大螯外侧红色斑、体色橄榄绿带斑纹、额剑短）与 **红螯螯虾 Cherax quadricarinatus（澳洲淡水龙虾）** 一致（需核实：由用户确认品种）。
- 场景：室内水槽，蓝色底板，背景为格子刻度板，固定机位、俯/侧视。光照稳定，水面有折射与反光。
- 终端：**reCamera Pro（RV1126B，3 TOPS NPU，双核 A7）**，**视频不出场**，只回传事件/截图。fleet 名 `recamera-pro-test`（100.158.145.29）。
- 开发基座：`/Users/harvest/project/recamera/recamera_pro`（公开仓，SDK + kit + apps），本项目作为一个 kit app 落地：`apps/crayfish-fight/`。

## 1. 系统架构（设备端 3 级漏斗）

```
摄像头帧 (e.g. 1080p@10-15fps)
   │
   ▼ [级 1] 虾检测  YOLO11n/s（单类 "crayfish"，后续可加 "claw" 子类）
   │        输出 bbox + 置信度；接 ByteTrack 给 track_id
   │
   ▼ [级 2] 靠近触发（规则，零成本）
   │        对每一对 track：中心距 < k × 平均体长（k≈1.0-1.2）或 IoU>0
   │        且持续 ≥ N 帧（N≈5, 约 0.5s）→ 触发
   │        截取两框的并集 + 20% margin → "交互区域 ROI"
   │
   ▼ [级 3] 打斗分类
            v1：单帧/多帧 ROI 图像分类（fight / non-fight），YOLO11-cls 或 MobileNetV3
            v2：时序分类（ROI 序列 8-16 帧，TSM / 3D-CNN / 轨迹特征+GBDT）
            → 事件上报：时间戳、ROI 截图、两只虾 track_id、持续时长
```

**侧拍特有难点（用户提示 2026-08-23）**：侧拍下两只虾前后错开、实际相距很远，但在画面里重叠/相邻，级 2 会误触发。分类器必须把这种「视角造成的看起来在一起」判为非打斗。对策：
- 分类标签设计成 3 类：`fight` / `together_no_fight`（真的靠近但不打）/ `apparent_overlap`（前后错位、仅视觉重叠），后两类合并为负例但分开采样，保证负例里有足够多的透视重叠样本；
- 时序线索：打斗有相向运动、螯足举起/接触、体位急变；透视重叠的两只虾各自运动独立——v2 时序分类器用 8-16 帧 ROI 序列 + 两条轨迹的相对速度特征；
- 深度线索：侧拍中离镜头近的虾框更大、更靠画面下方；两框尺寸比 / 底边 y 差作为辅助特征进规则与分类器；
- VLM 标注 prompt 里显式要求区分「接触/对峙」与「只是前后重叠」。

设计理由：
- 打斗在时间上稀疏，大部分帧无需跑分类器；级 2 把分类计算量压低 1-2 个数量级。
- 级 2 触发的 ROI 同时是**数据采集点**——无论分类结果如何都按配额落盘，回传后用于标注与再训练。
- 分类器看的是裁剪后的 ROI 而非整帧，分辨率利用率高，样本也更容易从公开数据/VLM 标注中凑齐。

### 1.1 reCamera Pro 上的落地形态（来自 recamera_pro AGENTS.md / model-onboarding.md / kit/）

| 环节 | 做法 | 依据 |
|---|---|---|
| 取帧 | `kit.app.App` + `self.frames()`，`model_frame="hw-direct"`（RGA 硬件 letterbox） | `apps/yolo-detector/app.py` |
| 检测模型 | YOLO11n/YOLOv8n **raw-head ONNX**（DFL/NMS 图外）→ `models/convert/convert.py --platform rv1126b --quant int8 --dataset-dir <现场校准图>`，rknn-toolkit2 2.3.x（x86 Docker；与设备 librknnrt 2.3.2 必须同版本） | `docs/guide/model-onboarding.md` |
| 后处理 | `kit.runtime.postprocess.detect.postprocess` 复用 | 同上 |
| 跟踪 | `kit.logic.tracker`（IoU + 中心距两段匹配，坐标归一化）直接复用，`assumed_fps` 按实际帧率改 | `kit/logic/tracker.py` |
| 靠近触发 | 在 `on_results`/`run()` 里对 track 两两算归一化中心距 + IoU，滑窗计数；参数走 `manifest.config_schema`（`apply:"live"`） | `kit/logic/geometry.py` |
| 分类模型 | 第二个 `.rknn`（YOLO11n-cls / MobileNetV3，输入 224²，int8），`manifest.models[]` 多模型级联；`kit.runtime.postprocess.classify` | model-onboarding §6-7 |
| 采集落盘 | 触发时把整帧（NV12→JPEG）+ ROI crop + json 写到 `/userdata/crayfish/<date>/`，配额限速（例如每分钟 ≤ N 张、每天 ≤ 2k）；定期从 Spark 侧 `fleet pull` 或设备侧 rsync 回传 | — |
| 上报 | `self.emit(events)` → kit output sink（ws/MQTT）；OSD 注入坐标归一化 [0,1] | AGENTS.md 核心约定 |

设备端算力预算（需实测）：yolov8n int8 640² 在 RV1126B 上已有 `yolo-detector` app 跑通；分类器 224² 只在触发时跑，每秒最多几次。帧率按 10-15 fps 规划。

已知坑（`device-gotchas/gotchas-recamera-pro.md`）：禁止 while-true 重拉进程；同一时刻只能一个进程开相机；扩展 app 需 root（adb）；letterbox padding 需三通道 0x727272。

## 2. 数据飞轮（核心流程）

```
① 公开数据集（通用虾/螯虾 bbox）──► 训练检测器 v0 ──► 部署到设备
                                                          │
                       ┌──────────────────────────────────┘
                       ▼
② 设备采集：级2 触发的整帧 + ROI + 元数据（按时段/配额落盘，定期 rsync 回 Spark）
                       │
                       ▼
③ Spark 上 Qwen3.5-35B-A3B-FP8（VL，vLLM 容器 spark-vllm-annotate，http://spark:8000/v1）批量预标注；已实测 8 并发，上限待压测；提示词模板见 spark `~/models/DEPLOY_NOTES.md`
     a. 检测：对整帧输出虾 bbox（grounding）→ 与 v0 预测融合/人工抽检
     b. 分类：对 ROI 给 fight / non-fight / unsure + 理由 → 银标签
     c. 人工抽检 5-10%，校正 prompt 与阈值
                       │
                       ▼
④ 再训练：检测器 v1（现场域数据）+ 分类器 v1 ──► 部署 ──► 回到 ②
```

### 2.1 数据质量：去重 + 抽检 + 提示词小步迭代（用户要求 2026-08-23）

- **去重**：先用感知哈希（pHash/dHash，汉明距 ≤ 6 视为近重复）在每个数据集内和跨数据集去重；UDEEP / Roboflow 里大量是视频连续帧（文件名 `video_003_1267`），同一视频按时间步抽稀。这一步不需要 VLM。
- **抽检**：每个数据集随机抽样送 Qwen3.5-VL，检查：图里有没有虾 / 几只 / 图像质量（模糊、过曝、无关图）/ 现有标注框是否对（对已有整体框的集，把框画在图上让 VLM 判 对/错/漏）。
- **提示词迭代顺序**：先 50 张/集 → 人看结果 + 与已有 GT 算 IoU / 召回 → 改 prompt → 再 50 张 → 指标稳定后 500 张 → 全量（aquatest 22k 的整体框补标也走这条路）。每版 prompt 与指标记 `docs/vlm_prompt_log.md`。

关于用 VLM 做检测标注的已知限制（需在 ③a 实测后定）：
- Qwen-VL 系列的 grounding 对小目标/密集目标的框精度通常低于专用检测器；方案是 **v0 检测器出框 + VLM 只做"这个框里是不是虾 / 漏了几只"的校验**，而不是让 VLM 从零画框。
- 分类标注更适合 VLM：给 ROI + 两三张 few-shot 例图 + 明确定义（螯足接触/举螯对峙/追逐/翻转 = fight），输出 JSON。

## 3. 分阶段计划

| 阶段 | 内容 | 产出 | 依赖 |
|---|---|---|---|
| P0 调研（完成） | 开源数据集清单；Spark 环境与 Qwen3.5 服务参数 | `dataset_survey.md`, `spark_env.md` | — |
| P1a 环境+数据（完成） | Spark `~/crayfish-fight/` uv+ultralytics；UDEEP 5962 / rf_aquatest 22115 / rf_kmpgg 688 已落盘 | `p1_spark_setup.md`, `p1_roboflow_download.md` | — |
| P1b 去重+VLM 抽检（完成） | pHash thr2：aquatest 22115→2709、kmpgg→451、udeep→5382；prompt v1-v5，kmpgg 50 张最佳 F1 0.85 / mIoU 0.82；VLM 并发 32 最优 2.26 img/s | `p1b_dedup_vlm.md`, `vlm_prompt_log.md` | — |
| P1c v0 训练（完成） | aquatest 2614 张 VLM 整体框 + kmpgg + udeep → train 7770/val 1257；yolo11n 60ep mAP50 0.883（aquatest 0.99 / kmpgg 0.89 / udeep 0.80）；**样本侧拍图 conf 0.25 下 0 框、conf 0.03 才出 1 框 0.05**；YOLO-World 零样本 "crayfish" 同样 0 框 | `p1c_v0_train.md`, `runs/v0_yolo11n/best.pt` | — |
| P2 采集 app | `recamera_pro/apps/crayfish-fight/`：检测 v0（rknn）+ tracker + 靠近触发 + 落盘；先在 Mac 上用公开视频抽帧跑通逻辑（ONNX/pt），再转 rknn 上板 | app + manifest | P1 |
| P3 现场采集 | 设备部署，跑 3-7 天，目标 ≥ 5k 整帧 + ≥ 2k ROI | `data/raw/<date>/` | P2 + 设备 |
| P4 VLM 标注 | Qwen3.5-VL 并发标注脚本 + 抽检报告 | `data/labeled/`, `scripts/vlm_label.py` | P0, P3 |
| P5 再训练 | 检测器 v1 + 分类器 v1；raw-head ONNX → RKNN int8（现场图校准）→ `device_verify.py` | 权重 + `.rknn` + 评估 | P4 |
| P6 闭环 | 分类器上设备，事件上报；继续采集难例 | — | P5 |

在 P3 之前可以先做的：用公开视频（鱼缸里螯虾打斗）抽帧，跑通 P2 + P4 整条链路，不用等现场设备。

### 3.0 v1 训练结果（2026-08-24，vast.ai 4090，总费用 ~$1.75）

| 模型 | 数据 | 指标（混合域 val） | 权重 |
|---|---|---|---|
| det_v1_n（yolo11n, 640²） | train 5630（现场 1639+外部 3278+负 713），val 1935 | mAP50 0.864 / 50-95 0.636 | `runs/det_v1_n/best.pt` |
| det_v1_s（yolo11s, 640²） | 同上 | mAP50 0.889 / 50-95 0.669 | `runs/det_v1_s/best.pt` |
| sex_cls（yolo11n-cls, 128²，male/female 两类+部署阈值出 unknown） | train 10310 / val 1656 | top1 0.820 | `runs/sex_cls/best.pt` |
| behavior_cls（yolo11n-cls, 224²，fight/harass/none） | train 724 / val 184 | ~~top1 0.788~~ 泄漏（pi 审核发现），弃用 | `runs/behavior_cls/best.pt` |
| behavior_cls_v2（session 级重切后重训，2026-08-24） | train 746 / val 162（val=170109+4 视频，零泄漏） | top1 0.852，但**分类别：none 118/125 对，harass 20/26 对，fight 0/14 对**——fight 不泛化（训练只有 7 个独立事件），需现场补录不同个体打斗后重训 | `runs/behavior_cls_v2/weights/best.pt` |
| behavior_cls_v3（人工审计清除 31 张错标后重训，2026-08-24，审计见 `docs/label_audit.md`） | train 715 / val 162 | top1 0.840：none 115/125、harass 20/26、**fight 1/14**——清错标未改变 fight 泛化瓶颈，确认为独立事件数不足（7 个），唯一解法是现场补录 | `runs/behavior_cls_v3/weights/best.pt` |
| behavior_cls_v5（双模投票清洗：none 移出 56、加人工裁决正例 12；见 label_audit.md 第二轮） | train 723 / val 162（val 未清洗） | top1 0.840；fight 1/14、harass 20/26、none 115/122；**异常二分类 recall 0.775 / precision 0.816**（v4 为 0.675/0.90——清洗换来召回 +10pt、精度 -8pt） | `runs/behavior_cls_v5/weights/best.pt` |
| behavior_cls_v4（+batch2：新增 4 个 fight 事件 9 帧、2 个 harass 事件 3 帧、none 40，2026-08-24；epoch 32/40 外部中断，best.pt 有效） | train 767 / val 162（val 不变） | top1 0.858；fight 仍 0/14（7→harass 7→none）。**二分类口径（fight∪harass=异常 vs none）：recall 0.675 / precision 0.90**——部署按异常报警口径可用；细分 fight 需要更多形态差异明显的对攻事件（举螯对冲、快速冲撞），当前新增事件与 harass 形态过近 | `runs/behavior_cls_v4/weights/best.pt` |

现场验收抽查：样本侧拍图 conf 0.25 双虾检出（0.89/0.50）；客户 harass 示例图叠压对被拆成多框（已知缺陷）。n/s 上板实测帧率后定部署版本。

### 3.0b det v2 训练结果（2026-08-25，vast 4090 ~$0.8）

数据：v1 清理（pi 复核 69 张，drop 11 图 4 框）+ v8 现场标注 + batch2 并入 + 15% 失焦模糊增广（848 张）。train 6505（含增广）/ val 2062。

| 模型 | 混合 val mAP50/50-95 | **现场域 val（505 张）** | 客户虚焦截图 |
|---|---|---|---|
| det_v2_n（部署选定） | 0.874 / — | **mAP50 0.950 / P 0.914 / R 0.880** | 1 巨框 → 3 框（左侧糊团仍并框） |
| det_v2_s（留档） | 0.889 / — | 0.944 / 0.913 / 0.878 | 3 框且置信更高、左团拆开 |

结论：现场域 n≈s，部署用 n；模糊增广对虚焦场景有效；治本仍是现场调对焦。

### 3.1 P1c 结论与 P2/P3 前置（2026-08-23）

公开俯拍/水下数据训出的 v0 在现场侧拍图上**不可用**（域差距：侧视、玻璃反光、水面折射、蓝底、前后遮挡）。采集 app（P2）若直接用 v0 做触发，基本触发不了。调整：
1. **真实侧拍数据是当前唯一关键路径**：优先要现场已有的任何视频/照片（手机拍的也行，哪怕几分钟）；其次从 `video_sources.md` 的侧拍视频抽帧。
2. 侧拍帧的框用 Qwen3.5（prompt v5）预标 + 人工抽检（单虾/双虾场景 VLM 在 aquatest 上 2614/2709 可用），与 v0 数据混合训 **v0.5**，再上设备做 P2/P3 采集。
3. P2 采集 app 在 v0.5 之前先按"低阈值 + 运动触发"落盘（conf 0.05 + 帧差），宁多勿漏，回传后靠 VLM 筛。

## 3.2 客户标注标准（2026-08-23 微信 pmd_李大宇，截图 `docs/customer_chat_*.jpg`，样例 `data/samples/site_*.jpg`）

**行为（对级别，框住参与的两只虾）**
| 标签 | 客户定义 | 视觉特征 |
|---|---|---|
| `fight` 斗争行为 | 两只虾对攻 | 头对头、螯足举起/交锁、身体相向 |
| `harass` 骚扰行为 | 一只虾骑到另一只背上 | 上下叠压、一只的身体覆盖另一只的背甲 |
| （略）退缩行为 | 持续太短，不标 | — |
| `none` | 没有明显行为时只标检测框 | 含：各自活动、只是靠近、透视前后重叠 |

**检测（每只虾一个框 + 性别）**
| 标签 | 客户定义 |
|---|---|
| `male` 公虾 | 体型较大，有红边大钳子 |
| `female` 母虾 | 体型和钳子较小 |
| `unknown` | 视角不清分不出（允许） |

**模型拆分（设备端 3 个轻模型）**
1. 检测器：单类 `crayfish`（全部数据可用，含无性别标签的外部数据）；
2. 性别分类器：单只 crop → male / female / unknown（训练数据：aquatest 2614 张自带性别 GT（文件名 female_/male_）+ 现场 crop VLM 标 + 人工抽检）；只在新 track 出现后前 N 帧投票一次，之后沿用；
3. 行为分类器：级 2 触发的双虾 ROI → fight / harass / none；`none` 里刻意保留"透视重叠/只是靠近"的样本。
上报：框 + 性别 + 行为事件（含 ROI 截图）。不采用 3 类检测器的原因：外部数据没有性别标签，混入"unknown"会把性别可辨的样本也拉向 unknown。

**现场数据**：`~/Downloads/screenshots.zip` → `data/raw/site_screenshots/`（2022 张 4K，1 张/秒，4 个时段 163913/164535/170109/171301，2026-08-23）。缩到 1080p 推 Spark；pHash 去重；与外部数据配比训练（现场 : 外部 ≈ 1 : 1~2，外部按来源分层，val 含现场按时段分组）。

### 3.3 时序分类可行性验证（2026-08-25，任务 2 预验证）

拼帧法原型（`scripts/temporal_proto.py`：事件内 8 帧 ROI 序列拼 2×4 collage 448²，yolo11n-cls 零架构改动）。v7 标签干跑数据（train 80 序列 / val 17 序列，val=170109+160516 事件级隔离）：
- **fight 召回 3/4、harass 2/2**（单帧模型 fight 至多 1/14）——时序信号显著有效，假设成立
- none 7/11（4 个误报成 harass）；样本极小仅作方向性结论
- 正式验证待 v8 重标数据落地后重跑（p8）
- **正式验证（2026-08-25，temporal_v2）**：v8a 事件候选 67 个经主线程逐事件裁决（成立 38 / 边界弃用 16 / 误判 8；v8a 帧级精度仅 ~25-50%，只当候选发现器）。数据 train 125 / val 55 序列（val=170109+batch2 两 session 事件级隔离）。结果：**top1 0.855；异常二分类（序列级）recall 35/36=0.972 / precision 0.897**；harass 30/31；fight 单类 2/5（val 仅 3 事件）。**时序路线确立为行为分类主线**，单帧模型退为在线触发的粗筛。
- temporal_v3（+公开视频 7 个事件，Kj 缠斗 2 个 fight 进 val）：val fight 9/harass 31/none 19 窗口；fight 召回 4/9 且 **0 个漏成 none**（漏的都判成 harass）；异常二分类 recall 0.95 / precision 0.905——与 v2 持平，fight/harass 互混仍是缠斗本质模糊。
- v8a prompt 结论：金标 12/15 过关但全量泛化时 harass 泛滥 25 倍（"贴近静止"连续帧），frame 级自动标注到此为止；后续行为标注一律事件级（VLM 出候选段 → 人工事件裁决，67 事件成本 ≈ 10 分钟）。

## 4. 待定事项

1. ~~边缘设备型号~~ → **reCamera Pro（RV1126B）已定**。待核实：rknn-toolkit2 2.3.x 的 x86 Docker 在哪台机器上（wsl2-local？）。
2. ~~机位~~ → **侧拍（同样本图）已确认**。影响：(a) 公开数据集几乎全是俯拍，侧拍域差距大，v0 在现场的召回要靠 P3 采集 + v1 补；(b) 侧拍有前后遮挡与透视，"靠近"判据先用归一化中心距 + IoU>0（两框相交），不做透视校正；(c) 虾靠近时框大量重叠，tracker 的 IoU 匹配易 ID 互换——打斗判定按"这一对"而非按 ID 个体做。
3. **打斗的定义边界**：对峙（举螯不接触）算不算？需要用户给 5-10 个正例/反例描述，写进 VLM prompt。
4. 虾的品种确认（影响公开数据集选择权重）。

## 5. 目录约定

```
crayfish-fight/
  data/samples/    用户给的参考图
  data/public/     下载的公开数据集（不入 git）
  data/raw/        设备采集（不入 git）
  data/labeled/    VLM + 人工标注结果（YOLO 格式 + jsonl）
  docs/            方案、调研、评估报告
  scripts/         训练 / 采集 / 标注脚本
```
