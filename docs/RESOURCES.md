# 数据/模型资产总表

汇总时间：2026-08-23。所有 spark 路径均相对 `~/crayfish-fight/`（`/home/harvest/crayfish-fight/`）。
数字来源标注在每项末尾（`p1_roboflow_download.md` / `p1b_dedup_vlm.md` / `p1c_v0_train.md` / `p2a_sideview_frames.md`）。

## 一、图像数据集

| 名称 | spark 路径 | 原始数量 | 去重后数量 | 标注来源 | 机位/物种/场景 | 许可 | 用途 |
|---|---|---|---|---|---|---|---|
| **rf_aquatest** | `data/public/rf_aquatest/` | 22115（train 19907 / valid 2208） | 阈值2: 2709；阈值6: 389 | GT：性别特征点小框（`nc:2, names:[female,male]`）；整体框：VLM v5 补标 | 俯拍，单只虾腹面朝上放白色方槽，Roboflow `aquatest/datasetnew_with_newmale` v4，物种未标注 | CC BY 4.0 | 检测器训练（性别点 GT 不直接用于整体框任务）*来源：p1_roboflow_download.md, p1b_dedup_vlm.md* |
| **rf_kmpgg** | `data/public/rf_kmpgg/` | 688（train 481/valid 138/test 69） | 阈值2: 451；阈值6: 139 | GT：整体框（`nc:1, names:[crayfish]`），Roboflow `crayfish-kmpgg/crayfish-4bvu4` v2 | 俯拍，密集堆叠（均 18.6 只/图，最密 41 只），物种未标注 | CC BY 4.0 | 检测器训练 + VLM 提示词迭代基准（v1-v5 回归集）*来源：p1_roboflow_download.md, p1b_dedup_vlm.md, p1c_v0_train.md* |
| **udeep** | `data/public/udeep/` | 5962 | 阈值2: 5382；阈值6: 5024 | GT：三类框（后训练时合并为单类），train/valid/test 原始划分 | 混合俯拍/水下视频抽帧，浑浊水质、光照差 | 未记录（Roboflow 下载，需补查） | 检测器训练（三个来源里域最难，v0 val mAP50-95 仅 0.448）*来源：p1b_dedup_vlm.md, p1c_v0_train.md* |
| **aquatest_body** | `data/yolo/aquatest_body/` | 2709（送检量） | 全部为去重后集合 | VLM v5 补标整体框，`count==1 & quality==ok & 面积占比∈[0.02,0.7]` 过滤 | 同 rf_aquatest 场景 | 继承 rf_aquatest CC BY 4.0 | v0 训练集组成部分，保留 2614/2709（94 张 JSON 解析失败被丢弃）*来源：p1c_v0_train.md* |
| **v0 训练集** | `data/yolo/v0/{train,val}/` | — | train 7770 图 / 15430 框；val 1257 图 / 2680 框 | 混合：rf_kmpgg GT + udeep GT（改写单类）+ aquatest_body VLM | 三个来源域混合，单类 `crayfish` | 继承各来源许可 | v0 检测器（YOLO11n）训练/验证集 *来源：p1c_v0_train.md* |
| **sideview_v1**（本轮新增） | `data/yolo/sideview_v1/{images,labels}` | 送检 7696（去重后）；原始抽帧 10939 | 保留 **2519** | VLM v5 预标注，`count>=1 & quality==ok`，逐框面积占比过滤到 [0.005,0.8] | **真实侧拍/俯拍打斗视频抽帧**（YouTube+Bilibili 28 个视频，1fps，见下方"视频来源"），本项目实际部署域最接近的数据 | 各视频原始 YouTube/Bilibili 许可，个人/研究用途，未做商用授权核实 | P2 采集 app 前置训练数据、v0.5 训练候选 *来源：p2a_sideview_frames.md* |
| **sideview_v1 负样本** | `data/meta/sideview_negatives.txt`（路径清单，非独立目录） | — | **766** | VLM 判定 `crayfish_count==0 & quality==ok` | 同 sideview_v1 来源视频 | 同上 | 纯背景负样本候选，未转 YOLO 格式（无框，需按分类/背景负例方式使用）*来源：p2a_sideview_frames.md* |

## 二、原始视频（未进入图像数据集本身，供再抽帧/复核）

| 名称 | spark 路径 | 数量 | 来源 | 分组 | 许可 | 用途 |
|---|---|---|---|---|---|---|
| **video_sources 抽帧原视频** | `data/videos/raw/*.mp4` | 28（29 条计划中 1 条下架失败：编号24 `CWegFHaiRiQ`） | YouTube（27）+ Bilibili（1），见 `data/videos/index.csv` | 侧拍打斗 7 / 俯拍打斗 3 / 负样本 18 | 各平台原始许可，个人/研究用途 | sideview_v1 的帧来源；4.1G，未入 git *来源：p2a_sideview_frames.md* |
| **抽帧全集** | `data/videos/frames/<id>/*.jpg` | 10939（1fps，单视频截断 15 分钟） | 同上 | 同上 | 同上 | pHash 去重与 VLM 标注的输入；2.2G，未入 git *来源：p2a_sideview_frames.md* |

## 三、样例图片

| 名称 | spark 路径 | 数量 | 说明 |
|---|---|---|---|
| `data/samples/` | `data/samples/sample_001_two_crayfish_facing.jpg` 等 | 少量 | 用户提供的真实部署场景参考图（水槽两只虾对峙），v0 在此图上 conf=0.25 时 **0 检出**，是"公开数据 v0 不能直接用于真实侧拍场景"的关键负面证据 *来源：p1c_v0_train.md* |

## 四、模型资产

| 名称 | spark 路径 | 结构 | 训练数据 | 关键指标 | 备注 |
|---|---|---|---|---|---|
| **v0 (best.pt)** | `runs/v0_yolo11n/best.pt`（5.2MB，已 pull 到 Mac `runs/v0_yolo11n/`） | YOLO11n, 单类 `crayfish`, 640×640, 60 epoch, batch=16 | v0 训练集（train 7770/val 1257，见上表） | 整体 val：precision 0.860 / recall 0.792 / mAP50 0.883 / mAP50-95 0.629；分来源：aquatest_body mAP50 0.99（送分题）、kmpgg 0.893、udeep 0.799（最难） | **真实部署场景样例图 0 检出**（conf=0.25），训练数据全部来自公开数据集，无真实侧拍域样本，是下一轮训练（v0.5，需混入 sideview_v1）的直接动机 *来源：p1c_v0_train.md* |

## 五、脚本清单（`scripts/`）

| 脚本 | 一句话说明 |
|---|---|
| `download_rf.py` | 下载 Roboflow 公开数据集（rf_aquatest / rf_kmpgg）指定版本到 `data/public/` |
| `download_videos.sh`（本轮新增） | 逐条下载 `video_sources.md` 清单里的 YouTube/Bilibili 视频，失败跳过不中断，产出 `data/videos/index.csv` |
| `download_udeep.sh` / `download_udeep_bg.sh` / `unzip_udeep.sh` | 下载/解压 udeep 数据集 |
| `extract_frames.py`（本轮新增） | ffmpeg 1fps 抽帧（超15分钟截断），产出 `data/videos/frames/` 与逐视频统计 |
| `dedup.py` | pHash（hash_size=8）近重复检测，union-find 分组，`--threshold` 可调，不删除/不移动原文件 |
| `prompts.py` | VLM 提示词版本库 v1-v5（整体框标注 schema） |
| `vlm_check.py` | 对图片列表批量跑本地 vLLM 视觉模型（异步并发），输出严格 JSON 标注结果 jsonl |
| `eval_vlm.py` | 用 IoU 贪心匹配评测 VLM 框 vs YOLO GT（`--no-gt` 时只统计 count/quality） |
| `vis_boxes.py` | 把 GT（绿框）与 VLM（红框）画到图上，供人工目视核对 |
| `make_samples.py` | 从数据集里随机抽样生成图片路径清单（供 VLM 抽检） |
| `inspect_dataset.py` | 独立核实 YOLO 数据集统计（图数/框数/框尺寸分布） |
| `list_versions.py` | 查询 Roboflow 项目的可用版本列表 |
| `stats.py` | 打印数据集统计（总数/split/data.yaml/label 抽样/框尺寸中位数） |
| `_build_aquatest_body.py` / `_build_v0.py` | 组装 aquatest_body / v0 训练集（软链图片 + 写 YOLO 标签） |
| `frames_to_yolo.py`（本轮新增） | 把 sideview_v1 的 VLM jsonl 转成 YOLO 单类数据集，按 quality/count/面积过滤，产出负样本清单 |

## 六、待办 / 已知缺口

1. udeep 数据集许可证未在已有报告中记录，需要回查 Roboflow 项目页补齐。
2. sideview_v1 的 VLM 框未做人工/GT 核实（`docs/vis/sideview_v1/` 40 张待看图是本轮唯一质检手段），P1b 里同一 prompt v5 是针对 aquatest 单虾白槽场景调优的，未在侧拍复杂背景场景验证过 precision/recall。
3. v0.5（混入 sideview_v1 真实域数据）训练尚未进行，是下一步关键路径（PLAN.md §3.1）。
4. sideview_v1 负样本（766 张）尚未转换为可直接用于分类器/检测器背景负例的格式。
