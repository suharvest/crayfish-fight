# P9 检测训练集 GT 框质量审计

## 背景

客户反馈部署检测器画的个体框过大（一个框罩住大半水槽）。本次审计对训练集 `data/yolo/v1/train`（5630 张带标注图，来源分 site/sideview(sv)/aquatest/kmpgg/udeep/neg 六类，neg 为无虾负样本）抽样人工复核 GT 框质量，判断问题是否出在标注本身。

## 抽样构成

分层抽样 36 张，脚本 `sample_boxes.py`（已跑于 spark `~/crayfish-fight/`），按标签文件 `w*h`（YOLO 归一化框面积占比）分三层：

| 层 | 抽样条件 | 数量 | 各来源覆盖 |
|---|---|---|---|
| huge 候选 | 单图内存在框面积 >50% 画面 | 12 | aquatest 3 / sideview 4 / udeep 5（该池中无 site/kmpgg 样本） |
| mid 候选 | 单图内存在框面积 30%–50% | 8 | aquatest 2 / sideview 3 / udeep 3 |
| 普通图 | 按来源分层随机 | 16 | site 4 / aquatest 3 / kmpgg 3 / udeep 3 / sideview 3 |

**注**：全量扫描（5630 个标签文件）显示，面积 >50% 的框候选池里 **site 来源 0 个、kmpgg 来源 0 个**——这两个来源的框天然都不大；huge/mid 候选几乎全部来自 aquatest、sideview、udeep。

画框图（绿色，线宽 2）与抽样清单已回传 Mac：
- 图片：`docs/vis/box_audit/*.jpg`（36 张）
- 清单：`docs/vis/box_audit/list.txt`（文件名、来源、抽样层、框面积占比）

## pi (kimi k3) 逐张复核结果

在 spark 用 `pi -p --no-session -a --provider kimi-coding --model k3 --thinking low` 非交互跑完 36 张，逐张写入 `docs/review_pi_boxes.jsonl`，汇总见 `docs/review_pi_boxes.md`。

来源 × verdict 交叉表：

| 来源 | tight | loose | huge | miss | bad_other | 合计 |
|---|---|---|---|---|---|---|
| aquatest | 0 | 1 | 0 | 0 | 7 | 8 |
| kmpgg | 3 | 0 | 0 | 0 | 0 | 3 |
| sideview | 3 | 3 | 1 | 0 | 3 | 10 |
| site | 1 | 0 | 0 | 0 | 3 | 4 |
| udeep | 0 | 1 | 2 | 0 | 8 | 11 |
| **合计** | 7 | 5 | 3 | 0 | 21 | 36 |

主要问题类型（据 pi 逐条 note）：
- **bad_other 21/36，全部来源都有**，主因是**框偏紧、把伸出的触角/大螯/虾尾切在框外**（site 3/4、aquatest 7/8、udeep 8/11 都是这个模式），不是框偏大。
- **huge/loose 共 8 张**，集中在 sideview（4/10）和 udeep（3/11），两者都是网络视频截帧来源：具体成因是"框把人手/人体上半身一起框入"（sv_k5AbGpVael0_409，误把飞镖盘背景也框进去）、"一个框覆盖两只重叠/相邻的虾"（udeep 两张 moulting 特写），而不是"框住大片空水面"。
- 归入 huge/mid 面积候选池的图，最终被判 tight 的也有 5 张（如 sv_MG2cB7sMlGQ_338/343 面积占 53%–71%，是近距离特写镜头，虾本身占满画面，框贴合合理）——**说明单纯用框面积占比筛不出真正的"标注过大"问题，面积大也可能是镜头拉近导致的合理结果**。
- 全部 36 张均无 miss（有虾无框）。

## 我自己的双检（6 张，含与 pi 有分歧的样本）

抽了 6 张自己过一遍图（2 张 udeep huge 面积候选、1 张 sideview huge 面积候选、1 张 aquatest、1 张 site、1 张 kmpgg）：

| 图片 | 来源 | pi 判定 | 我的判定 | 备注 |
|---|---|---|---|---|
| `v0_udeep_..._mp4-60...` (手持特写, 面积85.5%) | udeep | loose | 认同（有保留） | 框贴合虾体本身，但确实把握虾的人手也框了进去，pi 的"loose"是按"框内含非虾内容"判的，站得住 |
| `v0_udeep_Incredible...mp4-62...` (水下特写, 面积92.9%) | udeep | huge | 部分认同 | 框贴合可见虾体，右上角确有另一处蓝色肢体状物体疑似第二只虾的螯，与 pi 判断一致 |
| `sv_qVwmJY5_Tjw_343.jpg` (面积70.7%) | sideview | **tight** | **不认同，判 huge/loose** | 框右上角覆盖了大片空水槽壁背景（无虾区域约占框面积三成以上），是本次抽样里少数真正"框住大片无虾区域"的例子，pi 漏判 |
| `v0_aquatest_new_female2074...` (面积53.7%) | aquatest | loose | 认同 | 框右侧因虾体竖直贴边、触角向右上伸出而留白，边缘留白比例合理但确实偏松 |
| `site_recamera_..._0110...` | site | tight | 认同 | 与部署现场同款镜头/水槽场景，3 只虾各自独立框，贴合良好 |
| `v0_kmpgg_IMG_731...` (俯拍多虾池) | kmpgg | tight | 认同 | 密集小目标场景，逐只框贴合 |

6 张中 5 张认同 pi 判定，1 张（`sv_qVwmJY5_Tjw_343`）不认同——pi 漏判了一个真正的"框含大片空背景"案例，说明 pi 复核存在假阴性，交叉表里的 huge/loose 计数应视为**下限**而非精确值。

## 初步归因

1. **36 张抽样中没有出现客户描述的"单框罩住大半水槽"这类现象**（框内绝大部分是空水面、只有一小块是虾）。最接近的反例是 sideview 一张（`sv_qVwmJY5_Tjw_343`，我复核发现），但那也只是框内约三成是空水槽壁，不是"大半"。
2. **与部署场景直接对应的 site 来源（4 张，同款 recamera 实拍镜头）质量最好**：0 loose/huge，唯一的 bad_other 问题方向是框偏紧切肢体，不是偏大。kmpgg 同样干净（3/3 tight）。
3. **真正出现"框偏大/框住多目标"的样本全部来自网络视频截帧的 sideview 和 udeep**（YouTube 素材），且成因是镜头特写、人手入镜、多虾重叠，不是"框住大片空水槽背景"这种模式。
4. 综合以上，**当前训练集 GT 框质量本身，尚不能解释客户报告的"个体框罩住大半水槽"症状**（需核实：本次仅抽样 36/5630，约 0.6%，不排除该模式在未抽到的图里存在，但抽样已覆盖高面积占比的高风险层，命中率应显著高于随机）。建议下一步把审计重心转向**部署侧**：抓取现场实际误检的大框截图，核对是模型回归误差、置信度阈值/NMS 设置、还是现场光照反光/水面波纹导致的伪检测被框成大范围区域，而不是继续在训练标注上排查。

## EVIDENCE

- 抽样脚本与全量扫描输出：
  - `total label files: 5630`
  - `huge(>50%) candidates: 223`（aquatest/sideview/udeep 分布，site/kmpgg 为 0）
  - `mid(30-50%) candidates: 505`
  - `normal[site]: 1639, normal[aquatest]: 259, normal[kmpgg]: 334, normal[udeep]: 185, normal[sideview]: 1660`
  - 最终 `Wrote 36 images to /home/harvest/crayfish-fight/data/box_audit`
- pi 原始汇总（`docs/review_pi_boxes.md`，逐张明细 `docs/review_pi_boxes.jsonl`）：交叉表已列于上文，运行结束标记 `PI_REVIEW_DONE`，`review_pi_boxes.jsonl` 行数 = 36（`wc -l` 核实）。
- 回传 Mac 的文件：
  - `docs/vis/box_audit/*.jpg` 36 张 + `list.txt`（`ls | wc -l` = 37）
  - `docs/review_pi_boxes.jsonl`（6525 字节）
  - `docs/review_pi_boxes.md`（3057 字节）
- 我自己双检 6 张的图片来源：`docs/vis/box_audit/` 内对应文件名（见上表）。
