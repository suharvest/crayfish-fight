# 虾/螯虾打斗行为识别 — 开源数据集调查

调查日期：2026-08-23。方式：WebSearch + 部分 WebFetch（Roboflow Universe 页面对自动化 fetch 返回 403，数据来自搜索结果摘要，标注"未核实原始页面，来自搜索片段"）。

## 1. 目标检测数据集（带 bbox 标注）

### 1.1 Roboflow Universe

| 名称 | URL | 图片数量 | 标注格式 | 许可证 | 类别/场景 | 备注 |
|---|---|---|---|---|---|---|
| DataSetNew_with_newMale | https://universe.roboflow.com/aquatest/datasetnew_with_newmale | 22,115 | Roboflow 导出（YOLO 系列可选） | 未核实（搜索片段未给出） | 2 类：female / male；未确认物种和场景 | 目前搜到的最大规模虾类检测集，需登录 Roboflow 核实物种是小龙虾/对虾 |
| Crayfish (crayfish-kmpgg) | https://universe.roboflow.com/crayfish-kmpgg/crayfish-4bvu4/model/2 | 约 688 | YOLO | 未核实 | 单类 crayfish，YOLOv11 训练 | mAP 97.4% / Precision 94.9% / Recall 96.5%（搜索片段给出的模型指标） |
| Crayfish Detection (hku-ndiax) | https://universe.roboflow.com/hku-ndiax/crayfish-detection-aig0g/model/1 | 77 | Roboflow 3.0 Object Detection (Fast) | 未核实 | 单类 crayfish | 图片量很小（77张），mAP 99.5%（小样本过拟合风险高） |
| shrimp（zxc735988） | https://universe.roboflow.com/zxc735988-gmail-com/shrimp-5wdh9 | 305 | YOLO | 未核实 | shrimp | — |
| shrimp-konvey | https://universe.roboflow.com/my-detection/shrimp-konvey | 66 | YOLO | 未核实 | shrimp，含预训练模型 | 样本量很小 |
| Shrimp Object Detection（Shrimpdetection） | https://universe.roboflow.com/shrimpdetection-bhnrv/shrimp-6rya2 | 4,697 | YOLO 多格式 | 未核实 | shrimp，含预训练模型/API | 目前搜到较大的通用虾检测集之一 |
| Dwarf-Shrimp Detection Dataset | https://universe.roboflow.com/dee-dee-b9kev/dwarf-shrimp-detection-dataset | 11,573 | 实例分割（Instance Segmentation） | 未核实 | 水族箱观赏虾（dwarf shrimp hobbyist），非螯虾 | 场景是水族箱活体，但物种是观赏小虾非本项目目标物种 |
| AACTV（crawfish） | https://universe.roboflow.com/aatcv/aactv | 1,639 | YOLO | CC BY 4.0 | crawfish（小龙虾同义词），2022-06 发布 | 许可证明确，可直接商用/科研 |
| Lobster（Lobsterposture） | https://universe.roboflow.com/lobsterposture/lobster-bjxvf | 50 | YOLO | 未核实 | lobster | 样本极少 |
| Lobster（Lobster） | https://universe.roboflow.com/lobster/lobster-wp6qq | 250 | YOLO | 未核实 | lobster | — |
| Prawn（KARTIK） | https://universe.roboflow.com/kartik-rvdpb/prawn-m3ymv | 未知（搜索未给出具体数字） | YOLO | 未核实 | prawn，2023-09 发布 | — |
| Prawn Detection | https://universe.roboflow.com/prawn-detection/prawn-detection | 未知 | YOLO | 未核实 | prawn | — |

说明：Roboflow Universe 页面对本次调查环境（WebFetch）返回 HTTP 403（Cloudflare 拦截），以上数量/许可证来自 Google 搜索摘要缓存，**建议后续用登录浏览器或 Roboflow API（`roboflow` pip 包 + API key）逐个核实**，尤其是许可证字段和物种/场景（水族箱 vs 砧板/市场）。

### 1.2 Kaggle

| 名称 | URL | 内容 | 备注 |
|---|---|---|---|
| Shrimp Disease Image Dataset for Detection Models | https://www.kaggle.com/datasets/pritamroy24mcb1016/shrimp-disease-image-dataset-for-detection-models | 疾病分类，非打斗行为 | 与本项目目标（检测+打斗分类）关联度低 |
| Shrimp Measurement Dataset | https://www.kaggle.com/datasets/dimtribejav/shrimp-measurement-dataset | 体长测量 | 场景为砧板/测量台，非活体游动 |
| Multimodal Shrimp Drying Quality Dataset | https://www.kaggle.com/datasets/programmer3/multimodal-shrimp-drying-quality-dataset | 干制品质量 | 与目标无关 |

Kaggle 上没有搜到与螯虾/小龙虾打斗行为直接相关的数据集。

### 1.3 HuggingFace Datasets

未搜到专门的虾/螯虾检测或打斗数据集。相关但不匹配的结果：
- `Saon110/bd-fish-disease-dataset`（含部分虾病害图像，非检测框）
- `lerobot/aloha_mobile_shrimp`（机器人操作演示数据，非生物行为）
- Planktonzilla（浮游生物，非目标物种）

结论：HuggingFace 上暂无可直接复用的虾/螯虾检测或打斗数据集。

### 1.4 Zenodo

| 名称 | URL | 图片数量 | 场景 | 备注 |
|---|---|---|---|---|
| UDEEP 水下小龙虾数据集（论文 arXiv 2401.06157，代号 crayfish dataset） | 论文：https://arxiv.org/abs/2401.06157 ；数据集托管在 Zenodo（论文引用 [37]，本次搜索未拿到具体 Zenodo record URL，需从论文参考文献或 GitHub `https://github.com/denomon/CognitiveEdgeDeviceForRTEMonitoring` 跳转确认） | 2,486（训练 1,740 / 测试 249 / 验证 497） | **真实水下环境**拍摄，含遮挡/覆藏杂物的小龙虾 | 目前唯一确认"真实水下场景"的公开小龙虾检测集，规模适中；论文同时发布配套塑料垃圾检测集（1,220 图，不需要） |

### 1.5 Mendeley Data / Figshare

搜到的均为对虾（Litopenaeus vannamei / Tiger Shrimp）疾病分类数据集，非检测框、非打斗行为：

| 名称 | URL | 数量 | 场景 |
|---|---|---|---|
| A Litopenaeus vannamei shrimp dataset for biomass estimation | https://data.mendeley.com/datasets/h8tcn6ykky/2 | 5,507 张图，170 尾虾 | 容器内拍摄，用于生物量估计，非打斗 |
| ShrimpDiseaseImageBD | https://data.mendeley.com/datasets/jhrtdj9txm/3 | 1,149（Healthy 403 / BG 198 / WSSV 328 / BG_WSSV 220） | 病害分类，静态摆拍 |
| TigerShrimpBD | https://data.mendeley.com/datasets/9dj4sk5d55/1 | 3,574 | 病害分类，静态摆拍 |

这些与"活体水中打斗"场景不符，仅可用作虾体形态/负样本补充。

### 1.6 IEEE DataPort

| 名称 | URL | 数量 | 备注 |
|---|---|---|---|
| ShrimpView | https://ieee-dataport.org/documents/shrimpview-versatile-dataset-shrimp-detection-and-recognition | 10,000 样本（含 11 项属性标注：物种、生长阶段、环境、颜色、大小、朝向、背景、光照、分辨率、分组、栖息地） | 需 IEEE DataPort 订阅才能下载；WebFetch 确认**不含视频，无打斗行为标注**，仅为静态图像+CSV属性，部分为数据增强合成 |

## 2. 行为 / 打斗相关数据集与论文

**未找到任何公开发布"甲壳类打斗/攻击行为"标注数据集（图像或视频）可直接下载使用。** 相关论文均为方法学研究，部分使用了姿态估计工具但未公开原始视频数据：

| 论文 | URL | 方法 | 数据情况 |
|---|---|---|---|
| Utilizing deep learning to analyze circadian rhythms, color preferences, and agonistic behaviors among color variants of freshwater crayfish | https://link.springer.com/article/10.1007/s10452-025-10197-8 | UMATracker / Idtracker.ai / DeepLabCut，对 *P. clarkii*（小龙虾）分析 | 论文分析打斗时长等指标，未见公开原始视频/标注数据集链接 |
| Comparative Analysis of Agonistic Behavior in Four Crayfish Species | https://academic.oup.com/jcb/article-pdf/20/1/54/10336841/jcb0054.pdf | 行为学人工观察，非深度学习 | 无数据集 |
| A Machine Learning Framework Integrating DeepLabCut and SimBA for Quantifying Aggressive Behavior in Swimming Crab Portunus trituberculatus | https://www.mdpi.com/2076-2615/16/10/1555 | DeepLabCut 姿态 + SimBA 行为分类器，物种为梭子蟹（非虾） | 方法可直接迁移到虾打斗分类任务，但数据本身未见开放下载确认（需读全文核实） |
| Observation of Agonistic Behavior in Pacific White Shrimp (L. vannamei) and Transcriptome Analysis | https://pmc.ncbi.nlm.nih.gov/articles/PMC11171402/ | 行为观察 + 转录组学，非计算机视觉 | 无图像/视频数据集 |
| Real-time AI-augmented visual object detection in aquaculture (YOLOv5, redclaw crayfish *Cherax quadricarinatus*) | https://ijirss.com/index.php/ijirss/article/view/10194 （PDF: http://www.ijirss.com/index.php/ijirss/article/download/10194/2369/17357 ） | YOLOv5s，检测蜕壳/未蜕壳的红螯螯虾幼体 | **1,200 张标注图**，2×2 实验设计（molted/non-molted × 露天/覆盖池塘），F1 0.85–0.93。**是目前唯一确认物种为 Cherax quadricarinatus 的检测数据集**，但论文未标注是否公开下载，仅描述数据集构建过程，需联系作者或查全文附录确认开放性 |

结论：打斗/攻击行为方向没有可直接下载的标注数据集，只能：(a) 自建视频数据后用 SimBA / DeepLabCut 类框架做半自动打斗事件标注；(b) 参考上述论文的行为学定义（如"最长打斗时长""对峙-钳夹-追逐"序列）设计标注规范。

## 3. 视频来源（用于抽帧自建数据集）

### 关键词建议

- 中文：`红螯螯虾 打架`、`澳洲淡水龙虾 打斗`、`小龙虾 打架 缸`、`小龙虾 互相攻击`、`克氏原螯虾 争斗`、`虾 打架 水族箱`
- 英文：`crayfish fighting tank`、`crayfish aggression aquarium`、`Cherax quadricarinatus fighting`、`redclaw crayfish fight`、`dwarf crayfish fight`

### 已找到的具体链接

| 平台 | 标题 | URL | 备注 |
|---|---|---|---|
| YouTube | Dwarf Crayfish Fight (Shorts) | https://www.youtube.com/shorts/OP-B0_Ecs3o | 2022-05，矮螯虾打斗，短视频 |
| YouTube | Aquarium Fish Fighting!! (播放列表) | https://www.youtube.com/playlist?list=PLvLLaRDn3VYK73icBtsVoeR7QxgokQDeW | 综合鱼缸打斗合集，需人工筛选是否含虾 |
| YouTube | The Crayfish Aquarium - Tank 26 | https://www.youtube.com/watch?v=X9LmJMyhs38 | 2025-07，螯虾缸日常，未确认是否有打斗镜头 |
| Bilibili | 小龙虾遇到水蛭会怎么样？大战一触即发……@油兔不二字幕组 | https://www.bilibili.com/s/video/BV1Be411s7y1 | 小龙虾对水蛭而非虾虾互斗，场景/画质可参考但对象不完全匹配 |
| Bilibili 搜索页 | 关键词"小龙虾养殖技术视频" | https://search.bilibili.com/all?keyword=%E5%B0%8F%E9%BE%99%E8%99%BE%E5%85%BB%E6%AE%96%E6%8A%80%E6%9C%AF%E8%A7%86%E9%A2%91 | 养殖类视频合集，部分可能含个体冲突镜头，需人工过滤 |

未找到专门以"红螯螯虾（Cherax quadricarinatus）互相打斗"为主题、可直接确认内容的视频链接；建议后续用 `crayfish fight`、`红螯螯虾 打架`、`克氏原螯虾 争斗` 等关键词在 YouTube/Bilibili 上人工二次筛选，本次调查只能给出关键词方向和少量候选链接，未逐个打开视频验证画面内容（受工具限制，WebSearch 不能播放视频）。

## 4. 预训练模型

| 名称 | URL | 指标 | 备注 |
|---|---|---|---|
| Crayfish Object Detection Model (crayfish-kmpgg) | https://universe.roboflow.com/crayfish-kmpgg/crayfish-4bvu4/model/2 | YOLOv11，mAP 97.4% / Precision 94.9% / Recall 96.5% | 可直接用 Roboflow Hosted API 或导出权重，但训练集仅约 688 张，泛化性存疑，需在自己场景数据上验证 |
| Crayfish Detection Model (hku-ndiax) | https://universe.roboflow.com/hku-ndiax/crayfish-detection-aig0g/model/1 | Roboflow 3.0 Object Detection (Fast)，77 张训练，mAP 99.5% / Precision 99.4% / Recall 100% | 样本量极小（77 张），指标虽高但大概率过拟合，仅作为起点权重、不建议直接用于生产 |
| Shrimp Object Detection Model (Shrimpdetection) | https://universe.roboflow.com/shrimpdetection-bhnrv/shrimp-6rya2 | 未取得具体指标 | 4,697 张训练集，含预训练模型 + API |
| lobster detection (AI) | https://universe.roboflow.com/ai-lkxnu/lobster-detection-npzbv/model/1 | 未取得具体指标 | 适用性低（物种差异大） |

未发现任何"虾类打斗/非打斗二分类"现成预训练模型——这部分必须自建。

## 5. 推荐优先使用的数据集（第一版检测模型）

1. **UDEEP 水下小龙虾数据集**（arXiv 2401.06157，2,486 张，真实水下场景，训练/测试/验证已划分）——目前调查到的唯一确认为真实水下环境拍摄的螯虾检测集，场景与本项目（水中活体）最接近。
2. **AACTV crawfish（Roboflow, 1,639 张，CC BY 4.0）**——许可证明确可用，可与 UDEEP 数据混合训练提升场景多样性。
3. **Shrimpdetection（Roboflow, 4,697 张）+ 红螯螯虾 YOLOv5 论文数据集（1,200 张，需联系作者确认开放性）**——前者补充通用虾类形态样本量，后者是唯一确认物种为 Cherax quadricarinatus 的数据来源，若能拿到需优先并入。

以上均不含"打架/非打架"标注，第二阶段的打斗分类数据必须依靠第 3 节的视频线索自行抽帧、人工标注正负样本。

---

## EVIDENCE（本次调查访问过的 URL 与关键数字来源）

- https://universe.roboflow.com/aquatest/datasetnew_with_newmale — 搜索摘要给出 22,115 张图，2 类（female/male）；WebFetch 直连返回 403，未能核实原始页面
- https://universe.roboflow.com/crayfish-kmpgg/crayfish-4bvu4/model/2 — 搜索摘要给出约 688 张，mAP 97.4%/Precision 94.9%/Recall 96.5%；WebFetch 403
- https://universe.roboflow.com/hku-ndiax/crayfish-detection-aig0g/model/1 — 搜索摘要给出 77 张训练图，mAP 99.5%/Precision 99.4%/Recall 100%（2023-07-09 训练）；WebFetch 403
- https://universe.roboflow.com/aatcv/aactv — 搜索摘要给出 1,639 张 crawfish 图，CC BY 4.0，2022-06 发布
- https://universe.roboflow.com/shrimpdetection-bhnrv/shrimp-6rya2 — 搜索摘要给出 4,697 张
- https://universe.roboflow.com/dee-dee-b9kev/dwarf-shrimp-detection-dataset — 搜索摘要给出 11,573 张，实例分割
- https://universe.roboflow.com/zxc735988-gmail-com/shrimp-5wdh9 — 305 张
- https://universe.roboflow.com/my-detection/shrimp-konvey — 66 张
- https://universe.roboflow.com/lobsterposture/lobster-bjxvf — 50 张
- https://universe.roboflow.com/lobster/lobster-wp6qq — 250 张
- https://ieee-dataport.org/documents/shrimpview-versatile-dataset-shrimp-detection-and-recognition — WebFetch 成功读取原页面：10,000 样本，11 项属性标注，无视频，含合成增强数据，需订阅下载
- https://arxiv.org/abs/2401.06157（UDEEP） — 搜索摘要给出 crayfish 数据集 2,486 张（训练1,740/测试249/验证497），plastic 数据集 1,220 张，均托管 Zenodo（未取得具体 record 编号）
- https://ijirss.com/index.php/ijirss/article/view/10194 — 搜索摘要给出红螯螯虾（Cherax quadricarinatus）幼体 1,200 张标注图，YOLOv5s，F1 0.85–0.93
- https://www.nature.com/articles/s41598-025-11201-9 — YOLOv11n-DHBC 螯虾部位分割论文，mAP 96.8%/96.0%，未取得具体图片数量
- https://data.mendeley.com/datasets/h8tcn6ykky/2 — Litopenaeus vannamei 生物量数据集，5,507 张图，170 尾虾
- https://data.mendeley.com/datasets/jhrtdj9txm/3 — ShrimpDiseaseImageBD，1,149 张（403/198/328/220 四类）
- https://data.mendeley.com/datasets/9dj4sk5d55/1 — TigerShrimpBD，3,574 张
- https://www.youtube.com/shorts/OP-B0_Ecs3o — Dwarf Crayfish Fight 短视频（搜索确认存在，未打开播放核实内容）
- https://www.bilibili.com/s/video/BV1Be411s7y1 — 小龙虾遇水蛭视频（搜索确认存在，未打开播放核实内容）

**未核实事项（标注为假设，需后续验证）：**
- 所有 Roboflow Universe 数据集的许可证字段（本次因 403 无法直接读取页面，全部来自搜索摘要，摘要通常不含许可证）
- Roboflow 数据集中虾的具体物种（是否为红螯螯虾/小龙虾/普通对虾）
- UDEEP 数据集在 Zenodo 上的具体 record URL（论文引用未展开）
- 红螯螯虾 YOLOv5 论文（ijirss 10194）数据集是否公开可下载
- YouTube/Bilibili 候选视频中是否真的包含"虾对虾打斗"画面（仅按标题/关键词匹配，未逐条播放确认）

## 6. 浏览器人工核实（2026-08-23，Roboflow 登录态下查看）

| 数据集 | URL | 图片数 | 许可 | 核实内容 | 可用性判断 |
|---|---|---|---|---|---|
| DataSetNew_with_newMale (aquatest) | https://universe.roboflow.com/aquatest/datasetnew_with_newmale | 22,115 | CC BY 4.0 | 预览图为**单只红螯螯虾（Cherax quadricarinatus，螯足蓝色带红斑）**，白色方槽俯拍；标注框只框生殖孔等性别特征点（小框），类 female/male，**不是整体框** | 同物种、同水槽俯拍场景的 22k 张图片源；整体框需自动补标（单只/图，v0 检测器或 VLM 易标） |
| Crayfish (crayfish-kmpgg) | https://universe.roboflow.com/crayfish-kmpgg/crayfish-4bvu4 | 688 | CC BY 4.0 | 俯拍养殖槽，多只螯虾/图，整体框，单类 crayfish；附 YOLOv11n 模型 mAP50 97.4% | 直接可用 |
| AACTV | https://universe.roboflow.com/aatcv/aactv | 1,639 | CC BY 4.0 | 红外/低照度灰度图，目标模糊 | 场景差异大，不用 |
| Roboflow 搜索 "crayfish" 其它候选（未逐个点开） | Crayfish YOLOv10 1.12k（keypoint，含框）；CrayIoT 1.55k；Crayfish Segmentation 1.61k；CrayfishLabels 1k；crayfish detection (Pauls) 739；CrayfishGender 2.41k；craycray 2 1.05k | — | 未核实 | — | 候选补充源 |

Roboflow 导出需要账号 API key（本机 secrets 中没有）。
