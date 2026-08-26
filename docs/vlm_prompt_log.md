# VLM 整体框标注提示词迭代记录

模型：`Qwen3.5-35B-A3B-FP8`（vLLM OpenAI 兼容端点，spark `http://127.0.0.1:8000/v1`）
参数：`temperature=0`，`max_tokens=2048`，`chat_template_kwargs={"enable_thinking": false}`，每请求 1 张图（base64 data URL）
评测集：`data/meta/kmpgg_s50.txt`（rf_kmpgg 全 688 张中 seed=0 随机抽 50 张，含 train/valid/test）
匹配规则：VLM 框与 YOLO GT 框按 IoU 降序贪心匹配，阈值 0.5

输出 schema（三版一致）：

```
{"crayfish_count": <int>, "boxes": [[x1,y1,x2,y2], ...], "quality": "ok|blurry|overexposed|no_crayfish|other", "notes": "<short string>"}
```

## 指标汇总（rf_kmpgg 50 张）

| 版本 | precision | recall | F1 | mean IoU (matched) | count 完全一致率 | 解析成功 |
|---|---|---|---|---|---|---|
| v1 | 0.8260 | 0.8624 | 0.8438 | 0.8160 | 0.22 | 50/50 |
| v2 | 0.8412 | 0.8656 | 0.8532 | 0.8148 | 0.14 | 50/50 |
| v3 | 0.8472 | 0.8409 | 0.8440 | 0.8153 | 0.26 | 50/50 |
| v4 | 0.8610 | 0.8194 | 0.8397 | 0.8175 | 0.12 | 49/50 |
| v5 | 0.8756 | 0.8398 | 0.8573 | 0.8182 | 0.18 | 50/50 |

v4/v5 是 P1c 轮为解决 aquatest 上"框把触须也框进去"问题新增的版本，详见下面 `v4`/`v5` 小节。
v4 相对 v2 recall 掉 4.6pt（超出 ≤0.02 的可接受范围），v5 掉 2.6pt（仍略超阈值但 F1/precision/mIoU 均为五版最高）。
按任务约定"最多到 v5"，最终选定 **v5** 作为 aquatest 补标使用的提示词。

最佳版：**v2**（F1 与 recall 均最高）。三版 mean IoU 都稳定在 0.815，定位精度不是提示词能继续推动的部分。
recall 未达 0.9 门槛，因此没有扩到 rf_kmpgg 全量 688 张，分析见 `docs/p1b_dedup_vlm.md`。

## v1（基线）

改动点：只给最基本的框定义（螯足到尾扇）、0-1000 坐标系说明、严格 JSON 要求。

原文见 `scripts/prompts.py::V1`（spark 上）。

结果：P 0.826 / R 0.862 / mIoU 0.816。所有 50 张都解析成功，quality 全为 `ok`。
误差观察（`data/vis/kmpgg_v1/`）：

- 密集堆叠区域倾向把一只虾拆成两个框，或给出比 GT 明显宽松的框（IoU 落到 0.5 以下算 FP+FN 双罚）。
- 部分图 VLM 框比 GT 更全（GT 本身漏标），例如 `IMG_50`：GT=37，画面里可数出的虾明显多于 37，VLM 给 61。
- `IMG_750` 中 GT 框存在整体偏移（绿框与虾体错位），VLM 红框反而贴合。

## v2

在 v1 基础上增加：

- 明确"贴紧"要求：四条边必须贴到该个体最外侧可见部位，不留安全边距，宁小勿大。
- 排除细触须、步足末端、拖曳的须。
- 禁止把相邻/重叠的两只并成一个框，允许框之间大面积重叠。
- 负例清单（水、阴影、倒影、管道、网、饲料、石头、水草、手、尺、标签、槽壁）。
- 说明拍摄条件：隔水俯拍浅色槽衬，虾呈深色长条；旁边的影子/倒影不是第二只。
- `crayfish_count` 必须等于 `len(boxes)`；扫描全画面含四角。

结果：P 0.841（+1.5pt）/ R 0.866（+0.3pt）/ mIoU 0.815（持平）。FP 从 169 降到 152，FN 从 128 降到 125。
count 完全一致率反而从 0.22 掉到 0.14——密集图上的计数本来就是 GT 与 VLM 都不可靠的量。

## v3

在 v2 基础上增加：

- 图像尺寸与数量先验（640x640，单图 0-30 只）。
- 3x3 网格系统性扫描的显式指令。
- 坐标顺序 `[left, top, right, bottom]` 与 y 向下的重复强调、clamp 到 [0,1000]。
- 无虾时 `crayfish_count=0, boxes=[], quality="no_crayfish"`。

结果：P 0.847（+0.6pt）/ R 0.841（-2.5pt）/ mIoU 0.815（持平）/ count 一致率 0.26。
模型变保守：预测框总数从 v2 的 940 降到 923，FP 从 152 降到 141，但 FN 从 125 涨到 148。F1 与 v2 持平（0.844 vs 0.853），
recall 是本项目更关心的指标（漏检的虾无法进入后续跟踪与打斗判定），因此**不采用 v3，最佳版定为 v2**。

## v4（P1c 新增：排除触须）

背景：主线程看图确认，v2 在 aquatest 上把**触须**也框进去了，导致框几乎占满整图
（示例 `New_male3474`：虾在左上角，框却到右下角）。v4 在 v2 基础上把"排除触须"这一条
从一句带过改成单独强调段落：

- 明确"body"的定义只包含头胸甲、双螯、步足、腹部、尾扇，触须永不算入。
- 触须常常比身体本身还长，可以指向任何方向；无论伸多远都要"当作不存在"来画框。
- 框看起来"太小"是正常的——只要是因为切掉了触须。
- 加了一句 sanity check：单虾贴身框通常明显小于整图（<60% 宽高），如果框接近满图，
  提示模型自查是不是把触须也框进去了。

结果（kmpgg 50 张，对比 v2）：P 0.861（+2.0pt）/ R 0.819（**-4.6pt**，超出 ≤0.02 的可接受范围）/
F1 0.840（-1.4pt）/ mIoU 0.818（+0.3pt）。解析成功 49/50（1 张 JSON 解析失败）。
recall 明显下降：模型对"排除触须"矫枉过正，在密集堆叠场景把一些真实虾体也漏检了。

aquatest 50 张框面积中位数：v2 0.325 → v4 0.239，**降幅 26.5%**，未达到任务要求的 ≥30% 门槛，
因此按计划继续迭代 v5。

## v5（P1c：先描述身体范围 + 硬性尺寸约束）

在 v4 基础上改写为两步式指令：

1. Step 1（隐式）：先分别识别"身体五要素"（头胸甲、双螯、步足、腹部、尾扇）与"触须"，
   触须明确排除在 body 之外。
2. Step 2：只围绕 Step 1 的 body 画框，允许触须视觉上伸出框外。
3. 硬性尺寸约束：单虾贴身背景图，框宽高应 ≤ 图像宽高的 60%，除非虾本体（不含触须）
   确实占比这么大；若初步估计的框超过这个比例，视为把触须或背景框进去了，要收缩。

结果（kmpgg 50 张，对比 v2）：P 0.876（**+3.4pt，五版最高**）/ R 0.840（-2.6pt，仍超 0.02 阈值但
好于 v4）/ F1 0.857（**+0.4pt，五版最高**）/ mIoU 0.818（+0.3pt）。解析成功 50/50。

aquatest 50 张框面积中位数：v2 0.325 → v5 0.241，降幅 25.8%，仍未达 30% 门槛（且比 v4 的
26.5% 略差）。按任务约定"最多到 v5"，在此停止迭代。

### v4/v5 决策

v4 在 kmpgg 上 recall 掉幅最大（-4.6pt），v5 的 F1/precision/mIoU 是五版最高、recall 掉幅
最小（-2.6pt）。两版在 aquatest 面积压缩上几乎打平（26.5% vs 25.8%，都没达标）。
综合两个数据集的表现，**最终选定 v5** 作为 P1c 任务 2（aquatest 整体框补标）使用的提示词。

面积中位数没能压到 30% 以下的可能原因（未验证，留待后续）：v2 的框本身已经不小（中位数
0.325 = 图像面积的近 1/3），aquatest 虾体在 640x640 图中确实占比不小，即便完全排除触须，
身体本身（螯足充分展开时）仍可能覆盖图像相当大比例；"包住触须"未必是面积中位数偏高的
唯一原因。

12 张 v4 / v5 目视对比见 `docs/vis/aquatest_v4/` 与 `docs/vis/aquatest_v5/`（本机）。

## 三版原文

三版完整原文见 spark 上 `~/crayfish-fight/scripts/prompts.py`（`V1` / `V2` / `V3`）。

### V1

```
You are annotating an aquaculture image for a crayfish detection dataset.

Task: find every crayfish in the image and give one axis-aligned bounding box per crayfish.

Rules:
- Each box must cover the WHOLE crayfish body: from the tip of the claws (chelae) to the end of the tail fan, including antennae only if they are clearly part of the animal outline.
- Coordinates are integers in a 0-1000 normalized image coordinate system: x1,y1 = top-left, x2,y2 = bottom-right, x grows to the right, y grows downward. x2>x1, y2>y1.
- boxes must have exactly crayfish_count entries.
- quality: "ok" normal image; "blurry" out of focus / motion blur; "overexposed" blown highlights; "no_crayfish" no crayfish visible; "other" anything else.

Output STRICT JSON only, no markdown fence, no explanation:
{"crayfish_count": <int>, "boxes": [[x1,y1,x2,y2], ...], "quality": "ok|blurry|overexposed|no_crayfish|other", "notes": "<short string>"}
```

### V2（最佳）

```
You are a precise object-detection annotator for an aquaculture (crayfish / freshwater
lobster) dataset. The photo is a top-down view of a tank, tray or pond floor.

Goal: output ONE tight bounding box for EVERY individual crayfish visible.

Box definition (important):
- The box is the tight axis-aligned rectangle around the ENTIRE animal: both claws (chelae)
  fully extended, the cephalothorax, the abdomen and the tail fan (telson/uropods).
- Do NOT include the thin antennae, the thin walking legs' tips, or the trailing feelers.
- Make every box TIGHT: each of the four edges must touch the outermost visible part of THAT
  animal. No safety margin, no padding. A slightly too small box is better than a loose one.
- Do NOT merge two touching or overlapping crayfish into one box. If animals overlap or
  are piled up, still give one box per animal, boxes are allowed to overlap heavily.
- Do NOT box: water, shadows, reflections, pipes, nets, feed pellets, stones, plants, hands,
  rulers, labels, tank walls, or empty tray cells.
- Include partially visible crayfish cut by the image border (box only the visible part).
- Include crayfish that are partially occluded or partly under water, if the body is recognizable.
- Many photos are shot through water onto a light tank liner: animals appear as dark elongated
  shapes. Their shadow or reflection next to them is NOT a second animal.

Counting:
- crayfish_count MUST equal len(boxes). Count carefully; scan the whole frame including corners.

Coordinate system:
- Integers 0-1000 on both axes, independent of the real pixel size.
- x1,y1 = top-left corner, x2,y2 = bottom-right corner. x grows right, y grows DOWN.
- Always x1<x2 and y1<y2. Clamp to [0,1000].

quality: "ok" | "blurry" | "overexposed" | "no_crayfish" | "other".
notes: at most 15 words, e.g. "many overlapping animals" or "murky water".

Answer with STRICT JSON on a single line, nothing else (no markdown, no code fence):
{"crayfish_count": <int>, "boxes": [[x1,y1,x2,y2], ...], "quality": "ok|blurry|overexposed|no_crayfish|other", "notes": "<short string>"}
```

### V3

```
You are a precise object-detection annotator for an aquaculture (crayfish / crawfish /
freshwater lobster) dataset. Images are 640x640 top-down photos of tanks, trays, sorting
tables or pond floors. A single image may contain from 0 to about 30 crayfish.

Produce ONE tight bounding box per individual crayfish.

What the box must cover:
- The full animal outline: both claws (chelae) as they are actually posed, the head/carapace,
  the abdomen and the tail fan. If a claw is stretched sideways, the box gets wider.
- Exclude the long thin antennae.
- A tight box: no large empty margin, but do not cut off claws or tail.

Multiple animals:
- One box per animal, never one box for a cluster. Overlapping boxes are expected and correct
  when animals lie on top of each other.
- Work systematically: mentally split the image into a 3x3 grid and check every cell,
  including the four corners and the image borders.

Do not box: water, shadows, reflections, dead debris, feed, stones, plants, nets, tubes,
hands, tools, rulers, text overlays, tray dividers, or the tank itself.
Partially visible animals at the image edge: box the visible part.
If there is no crayfish at all: crayfish_count=0, boxes=[], quality="no_crayfish".

Coordinate system (read carefully):
- Integers in 0-1000 on BOTH axes (0 = left/top edge, 1000 = right/bottom edge).
- Order is [x1, y1, x2, y2] = [left, top, right, bottom]; x grows right, y grows DOWN.
- Always x1<x2, y1<y2, all values clamped to [0,1000].
- crayfish_count MUST equal the number of entries in boxes.

quality: "ok" | "blurry" | "overexposed" | "no_crayfish" | "other".
notes: at most 15 words.

Reply with STRICT JSON on one line and nothing else (no markdown fence, no commentary):
{"crayfish_count": <int>, "boxes": [[x1,y1,x2,y2], ...], "quality": "ok|blurry|overexposed|no_crayfish|other", "notes": "<short string>"}
```

## 最佳版 v2 在其它域上的表现

| 数据集 | 说明 | precision | recall | mean IoU | count 一致率 |
|---|---|---|---|---|---|
| rf_aquatest 50 | 无整体框 GT，只评 count/quality | — | — | — | 预测 50/50 全为 1 只，quality 全 ok |
| udeep valid 50 | 水下视频帧，GT 三类合并 | 0.4844 | 0.8857 | 0.7673 | 0.76 |

udeep 上 recall 与 kmpgg 相当但 precision 只有 0.48：浑浊水下帧里模型在石头/水草/阴影上多框。
详细分析见 `docs/p1b_dedup_vlm.md`。

---

# 现场侧拍多任务提示词 v6 / v7（P3a，2026-08-24）

任务与前面五版不同：**一次请求同时输出「每只虾整体框 + 性别」「对级行为」「图像质量」**，
schema 换成：

```
{"crayfish":[{"box":[x1,y1,x2,y2],"sex":"male|female|unknown","sex_conf":0-1,"size":"large|medium|small"}],
 "pairs":[{"a":i,"b":j,"behavior":"fight|harass|none","behavior_conf":0-1,"union_box":[...],"reason":"..."}],
 "quality":"ok|blurry|no_crayfish|other"}
```

坐标仍为 0-1000 归一化；`pairs` 只列框相交或中心距 < 一个体长的对。
原文见 spark `~/crayfish-fight/scripts/prompts_site.py`（`V6` / `V7`），通过
`PROMPTS.update(SITE_PROMPTS)` 挂进 `scripts/prompts.py`。

评测集：`data/meta/site_s60.txt` = 现场 4 个 session 各 15 张（seed 0）+ 3 张客户示例 = 63 张。
参数与前几版一致（temperature=0，enable_thinking=false，每请求 1 张 1080p 图）。

## 指标汇总（63 张）

| 版本 | 解析成功 | 性别 male/female/unknown | 行为 pairs fight/harass/none | quality | 3 张客户示例判定 |
|---|---|---|---|---|---|
| v6 | 63/63 | 49 / **0** / 99 | 4 / **0** / 75 | ok 63 | fight ✅、harass ❌（判成 none）、nofight 行为 ✅ 但性别全 unknown ❌ |
| v7 | 63/63 | 108 / 44 / 1 | 2 / 4 / 72 | ok 62, blurry 1 | fight ✅、harass ✅、nofight ✅（female+male+male，行为 none） |

**最佳版：v7**，用于全量预标。

## v6（首版多任务）

写入内容：客户的 fight / harass / none 定义、"只是靠近或前后透视重叠不接触 = none"、
"框不含触须"、"性别分不清就 unknown 不要猜"、pairs 只列近邻对、union_box 必给。

63 张结果与问题：

1. **`female` 一次都没出现**（male 49 / unknown 99）。"分不清就 unknown 不要猜"这句被过度执行，
   连正面清晰、螯足可见的个体也给 unknown（sex_conf 0.1-0.3）。客户 nofight 示例里明确画了
   两红（male）一绿（female），v6 三只全 unknown。
2. **harass 漏判**：客户 harass 示例（一只骑在另一只背上）被判成 `none`，
   reason 写的是 "perspective overlap, bodies not oriented toward each other, no contact"——
   提示词里"前后透视重叠 = none"这条把**真实叠压**也吸收进去了。
3. fight 示例判对（behavior_conf 0.9，union_box 与客户红框基本重合）。
4. 框本身位置基本可用，但偶有把玻璃反射里的"鬼影"当成个体、或框略微偏大。

## v7（修 3 处）

在 v6 基础上改动：

- **加场景先验**：说明这是固定机位隔玻璃侧拍，**画面上半部分是实验室房间在玻璃上的反射**
  （网格板、灯、货架、冰箱都是反射，那里永远没有虾），虾只出现在下半部分蓝色槽底附近；
  玻璃上的鬼影是反射不是第二只。
- **性别改成"组内相对比较"**：male = 本图中体型较大、螯足粗长（常有红/橙边）；
  female = 明显更小、螯足更细小；`unknown` 收窄为"确实看不到身体或螯足（被遮、只露边角、
  严重模糊、正对镜头背向）"，并明确写"清晰完整可见时给 unknown 是错误答案，宁可给
  best guess + 低 sex_conf"。
- **harass 提到最前面先判，并补侧视线索**：两具身体上下叠置、上面那只的腿压在下面那只背甲上、
  两条体轴呈 T/X 交叉、上面那只被托离槽底；并加一句
  "有身体接触的上下叠置就是 harass，不是透视重叠"；
  同时把透视重叠规则限定为"仅在无身体接触且无上下叠置时适用"。

结果：3 张客户示例全部与客户标签一致——

| 示例 | 客户标签 | v7 输出 |
|---|---|---|
| `site_fight_facing_01_annot.jpg` | fight（红框对级框） | 2 只 male，pair fight conf 0.8，union_box [432,560,856,856]，与客户红框基本重合 |
| `site_harass_mount_01.jpg` | harass | 3 只（female/female/male），pair(1,2) harass conf 0.9，reason "large male mounted on top of the smaller female's back" |
| `site_nofight_sex_boxes_annot.jpg` | 两 male 一 female，无行为 | female(0.6, small) + male(0.9, large) + male(0.8, large)，唯一 pair 行为 none conf 0.9 |

60 张现场帧上：性别 male 108 / female 44 / unknown 1；行为 pairs none 72 / harass 4 / fight 2；
quality ok 62 / blurry 1；解析 63/63。每图虾数分布 1:1, 2:39, 3:19, 4:3, 5:1。

**v7 的残留风险**：`unknown` 从 99 掉到 1，可能矫枉过正——被前面个体遮挡的虾现在也会被强行
给 male/female。后续人工抽检时应重点核对 sex_conf < 0.5 的样本。按任务约定停在 v7，未做 v8。

可视化（63 张，male 红 / female 绿 / unknown 灰，fight 橙 / harass 紫 union 框）：
`docs/vis/site_v6/`（当前内容为 v7 结果）。

---

# v8 / v8a / v8b（P8，2026-08-25）：修行为召回

背景：`docs/label_audit.md` 第二轮审计确认 v7 两个缺陷——(1)「透视前后重叠=none」把角落堆叠、
贴壁压覆的真 harass 压成 none；(2) 行为召回整体不足（batch2 真实交互帧 ≥25，v7 只报 13）。

## 金标验收集（19 张，batch2）

主线程人工裁决标签：fight 正例 12 张、harass 正例 3 张、负例 4 张
（远距逼近 / 对峙有隙 / 举螯有隙 / 单只独处）。清单见 `runs/vlm/gold19.json`（spark）。
判定口径两个：
- **exact**：预测帧级标签与金标同类；
- **loose**：金标为正例时，只要预测出 fight 或 harass 任一即算命中。
  依据 `label_audit.md` 的结论「缠斗过程中压制帧在 fight/harass 之间连续过渡，部署侧建议合并为
  异常行为报警」，loose 是与下游用途一致的口径。
过关线：正例 loose ≥ 11/15 且负例 0 误报。

## 三版改动与结果

| 版本 | 正例 exact | 正例 loose | 负例误报 | 解析 |
|---|---|---|---|---|
| v8  | 4/15 | 7/15  | 0/4 | 19/19 |
| v8a | 4/15 | **12/15** | 1/4 | 19/19 |
| v8b | 6/15 | 12/15 | 2/4 | 19/19 |

### v8（按任务要求的三条改动）
1. harass 段改写为「上下叠压优先」：列出五条侧视证据（体轴高低、上者腿压下者背甲、T/X 交叉、
   上者被抬离槽底、同深度下遮住对方背部），并显式写明**角落堆叠、贴壁压覆、单帧静态都算 harass**，
   透视重叠仅在「深度分离且完全无身体接触」时才降级为 none。
2. fight 加**接触要求**：头对头 + 至少一条接触证据（螯相接/交锁/压在对方身体上/头身冲撞）；
   举螯相向但有可见空隙 = none。
3. 新增人为干预规则：画面内出现人手/手臂/手套/网兜/抄网/夹子等工具在操作虾 →
   `quality="other"` 且所有 pair 一律 `none`。

结果：负例干净（0 误报），但 **12 张 fight 正例里 8 张被判 none**，reason 全是
"no contact or stacking observed"。第 2 条矫枉过正——1080p 侧拍下模型分辨不出螯尖是否真的接触，
被要求「必须看到接触」就一律退回 none。

### v8a（把 fight 从「接触判据」改成「间距判据」）
- fight 判据改为按**最近身体部位的间距**衡量，单位是「大个体的一个螯长」：
  间距≈0（螯相接/交锁/交叉/图像上重叠）→ fight；间距 < 一个螯长且双方朝向对方 → fight，
  并明确写「不需要分辨接触的最后一毫米，该距离 + 相互朝向就是 fight」；
  间距明显 > 一个螯长（中间有开阔水/槽底）→ none（对峙/示威）；相距 > 一个体长 → none。
- 决策顺序显式化：先 harass → 再 fight → 否则 none；加一句「本水槽就是为拍攻击行为架的机位，
  交互很常见，不要出于保守默认 none」。
- 检测段加「叠压对易被读成一坨」的提醒：先数头、螯对、尾扇，发现两套就输出两个重叠框。

结果：loose 7→12（达线），但负例 `160516_shot_0016`（举螯有隙）被判 harass，
reason 说「animal 2 stacked on top of animal 3」——harass 段放得太松。

### v8b（收紧 harass + 调换决策顺序）
- harass 删掉「同深度遮住对方背部」这条，改为**硬性要求上者明显更高**：腿/身被下者托住，
  或身体轮廓压在对方轮廓上且脚离开槽底；两只都站在槽底同高度、只是轮廓相交 → 不是 harass。
- 决策顺序改成 fight 优先：双方头/螯互指且间距 < 一个螯长 → fight（图像上重叠也不改判），
  否则才看是否被抬起 → harass。

结果：exact 4→6（fight/harass 混淆减少），loose 仍 12/15，但**负例误报 1→2**
（`160516_shot_0016` 仍误判 harass，`163940_shot_0050` 远距逼近也被判 harass）。
收紧 harass 定义反而让模型换了套说辞继续报 harass，净效果比 v8a 差。

## 结论

三版用尽仍未同时满足「loose ≥ 11/15 且负例 0 误报」。**选 v8a 作为全量重标版本**：
它是三版中唯一达到召回线且负例误报最少（1/4）的一版。

**未过关项与残留风险**（需主线程人工复核）：
- v8a 在负例 `160516_shot_0016_161901_630505`（举螯有隙）上误报 harass。按此 1/4 的比例，
  全量 v8 新增阳性帧里可能有一定比例的假阳，因此 P8 报告要求对新增阳性帧抽 20 张画框回传目检。
- v8a 的 exact 只有 4/15：12 张 fight 金标里 7 张被判成 harass。细类不可信，
  **下游只应使用「fight ∪ harass = 异常行为」这一合并口径**，与 `label_audit.md` 的建议一致。
- `163940_shot_0037_172237_197334`（harass 金标）三版都只检出 1 只虾 → `pairs=[]`，
  必然漏判。紧贴叠压时两只被读成一坨是**检测层**问题，提示词层面（已加「数头/螯/尾扇」提醒）
  没能修掉。

三版原文见 spark `~/crayfish-fight/scripts/prompts_site.py`（`V8` / `V8A` / `V8B`），
`PROMPTS` 键为 `v8` / `v8a` / `v8b`。
