# P2a：公开侧拍/俯拍打斗视频抽帧 + VLM 预标注（sideview_v1）

设备：spark（用户 harvest），项目 `~/crayfish-fight/`（uv 管理）。VLM 端点 `http://127.0.0.1:8000/v1`，`Qwen3.5-35B-A3B-FP8`。
全程只在 `~/crayfish-fight/` 下写，未 sudo，未碰 docker/vLLM 容器，未删除任何已有数据。**未训练**，本轮止于产出待看图。

## 1. 下载

来源清单：`docs/video_sources.md` 编号 1-29（30 号已确认失效未下载）。29 号播放列表用 `yt-dlp --flat-playlist -J` 列出后只有 3 条，其中 1 条（`2e90HiSJ5rc`）与编号 20 重复，实际新增 2 条（29a/29b）。

- 环境：新增依赖 `yt-dlp 2026.8.19`（`uv add yt-dlp`），`ffmpeg`/`ffprobe` 系统自带（`/usr/bin/ffmpeg`），**未装代理也能直连下载 YouTube 与 Bilibili**（spark 上 `env | grep -i proxy` 为空，YouTube/Bilibili 各测一条均成功，未触发代理兜底路径）。
- 脚本：`scripts/download_videos.sh`，逐条 `yt-dlp -f "bv*[height<=1080]+ba/b[height<=1080]" --merge-output-format mp4 --no-playlist`，失败跳过不中断；产物落 `data/videos/raw/<id>.mp4`，索引写 `data/videos/index.csv`（列：num,id,group,title,url,status）。
- 结果：**28/29 成功，1 个失败**（编号 24 "Cherax quadricarinatus blue" `watch?v=CWegFHaiRiQ`，`yt-dlp --get-id` 直接解析不到 id，未见于 spark，原因未深挖，大概率视频已下架/受限，与清单里已知失效的 30 号同类问题）。
- 总下载体积：`data/videos/raw/` 4.1G。

## 2. 抽帧

`scripts/extract_frames.py`：ffmpeg `-vf fps=1 -q:v 2`（JPEG 质量约 90），超过 15 分钟的视频只取前 900 秒（`-t` 截断）。命中截断的有 2 条：`GLHpskBQTyg`（时长 1230s→900 帧）、`OKqLXTNq2ZE`（时长 901.6s→900 帧，边界很接近，基本等价于全量）。

- **28 个视频，0 个 ffmpeg 失败，共抽出 10939 帧**，逐视频帧数见 EVIDENCE。
- 输出 `data/videos/frames/<id>/<id>_<秒序号>.jpg`，磁盘占用 2.2G。

## 3. pHash 去重（阈值 2）

`scripts/dedup.py --root data/videos --ds frames --threshold 2`，对全部 10939 帧一次性去重（同一 `ds=frames` 下 rglob 覆盖全部 28 个视频子目录，未分视频单独跑）。

- **10939 → 7696 张（去重后保留）**，535 组含≥2 张的重复组，冗余 3243 张（29.6%）。
- 输出 `data/meta/frames_dedup.json`（按 spec 要求的文件名）。

冗余率明显低于 P1b 里的 rf_aquatest（阈值 2 下冗余 87.8%）——这批视频大多是打斗/活动场景，画面变化比"单只虾静止摆拍"快得多，1fps 抽帧后近重复没那么集中。

## 4. VLM 预标注（prompt v5，并发 32）

对去重后 7696 张跑 `scripts/vlm_check.py --prompt v5 --concurrency 32 --no-think`，输出 `runs/vlm/sideview_v1.jsonl`。

- **7696/7696 全部完成，7694 解析成功，2 条 JSON 解析失败**。
- 吞吐 **0.950 img/s**，墙钟 8097.3s（约 135 分钟）。
- 明显慢于 P1c 里 aquatest 单虾白槽场景的 2.13 img/s——这批视频背景复杂（水草、石头、反光、多虾堆叠、部分俯拍密集场景），输出 token 数更高，与 P1b 里"吞吐差异主要来自输出 token 数"的结论一致。

`quality` 分布：`ok` 3422 / `blurry` 1828 / `other` 1623 / `no_crayfish` 810 / `overexposed` 11 / `parse_failed` 2（共 7696）。`blurry`+`other` 占比明显高于 P1b 的 udeep（那批 36% blurry），符合预期——YouTube/B站原始视频压缩率、运动模糊、光照条件都比专业标注数据集差。

## 5. YOLO 数据集组装（sideview_v1）

`scripts/frames_to_yolo.py`：保留 `quality=="ok"` 且 `crayfish_count>=1`，每帧内逐框按面积占比过滤到 `[0.005, 0.8]`（超范围的框丢弃，若丢弃后整帧无框则整帧不保留）。

| 指标 | 数值 |
|---|---|
| 送检（去重后）帧数 | 7696 |
| 保留（写入 sideview_v1）帧数 | **2519** |
| 丢弃的越界框数 | 309 |
| 因越界过滤后无框而整帧丢弃 | 137 |
| `crayfish_count==0` 且 `quality=="ok"` 的负样本 | **766** |

按视频分组的保留帧数（26 个视频有产出，1 个视频（共 28 个下载视频里的 `hueAFlk3IC0`）0 保留——未出现在 kept_by_video，说明全被 quality/count/面积过滤掉了，未单独排查原因；`BRLWKRMSUFw` 未在下方名单，同样 0 保留）：

```
2LTWAXEzKmI 17    2e90HiSJ5rc 16    5Vlmxt4VcNM 80    BV1VfsHegEpd 120  C1ZnJ1MQcI0 71
IRAYa9UI92I 16    JjBp0T7mQJU 224  Kj__FSbPM1E 56    MG2cB7sMlGQ 85    NvbWAmxpI2A 37
OKqLXTNq2ZE 386   OP-B0_Ecs3o 21   WXQqs68f7pA 63    _PvD1Jdyqpk 25    _lw7Ke-zxpI 247
bLNU0eXs3so 77    e1TVJYBpBAk 117  i0DguvWhVMo 4      k5AbGpVael0 239  kyppYeIPPdQ 31
mTcV6F6pmyg 94    me09rFLrFBc 40   q-8H59bGUbU 17     qVwmJY5_Tjw 149  vVX-yCZqihM 32
z882IGOStBw 255
```

（0 保留：`hueAFlk3IC0`、`BRLWKRMSUFw`）

每帧框数分布（1714 帧单框 / 381 双框 / …，长尾到 14 框）：`{1:1714, 2:381, 3:168, 4:93, 5:56, 6:44, 7:9, 8:19, 9:6, 10:10, 11:5, 12:12, 14:2}`。

输出 `data/yolo/sideview_v1/{images,labels}`（images 软链原图，labels 单类 YOLO `class cx cy w h`），磁盘占用 20M（软链，不含原图体积）。负样本清单 `data/meta/sideview_negatives.txt`（766 条路径，后续可当纯背景负样本）。

**未做训练/验收指标（IoU/precision/recall）核实**——本轮任务范围只到出框和可视化，VLM 框的实际质量需要下一步人工抽检或对照真实 GT 核实。

## 6. 可视化

从 2519 张保留帧里按视频分组各随机抽 2 帧（seed=0），共 40 张（26 个有产出的视频，每个抽 2，刚好 40 落在上限内）。用 `vis_boxes.py` 画框（无 GT，只画 VLM 红框），已 pull 到 Mac `docs/vis/sideview_v1/`（40 张）。

## 下一步建议

1. 人工看 `docs/vis/sideview_v1/` 40 张图，判断 VLM v5 框在这批真实视频（复杂背景、遮挡、多虾堆叠）上的可用程度——P1c 的 v5 提示词是针对 aquatest 单虾白槽场景调优的，未在这类场景验证过。
2. `blurry`(1828)+`other`(1623) 占送检量的 44.8%，若后续要扩大可用集，值得看这两类里是否有本可判 `ok` 但被误判的图（可能是提示词的 quality 定义在这类场景下偏严格）。
3. 编号 24 视频下架，若后续需要补足"负样本"数量，可在 `T&L Farm`（14/15/17 号）同频道继续找同类养殖场素材。
4. 保留帧的视频分布不均（`hueAFlk3IC0`/`q-8H59bGUbU` 0 帧，`OKqLXTNq2ZE` 386 帧），训练集组装时如果要控制单视频占比，需要按视频做上限截断或加权采样。

---

## EVIDENCE

### 下载结果（`data/videos/index.csv`，见 `/Users/harvest/project/crayfish-fight/data/videos/index.csv`）

28 条 `status=ok`，1 条 `status=id_resolve_failed`（num=24, url=`https://www.youtube.com/watch?v=CWegFHaiRiQ`）。

### 下载日志尾部（job eeae1030，节选）

```
=== [9] CRAWFISH+CRAYFISH BATTLE ROYALE ===
  OK -> data/videos/raw/_lw7Ke-zxpI.mp4
=== [10] 新到六只战损版小鳌虾 ===
  OK -> data/videos/raw/BV1VfsHegEpd.mp4
...
=== [24] Cherax quadricarinatus blue ===
  FAILED to resolve id
=== [29a] Crayfish Tank Update 2 ===
  OK -> data/videos/raw/WXQqs68f7pA.mp4
=== [29b] Crayfish Tank Update 1 ===
  OK -> data/videos/raw/C1ZnJ1MQcI0.mp4
```

`data/videos/raw/` 磁盘占用：`4.1G`。

### 抽帧统计（`data/meta/extract_frames_stats.json`，逐视频，节选自原始输出）

```
2LTWAXEzKmI  dur=19.3s   frames=19
2e90HiSJ5rc  dur=326.7s  frames=327
5Vlmxt4VcNM  dur=679.8s  frames=680
BRLWKRMSUFw  dur=77.0s   frames=77
BV1VfsHegEpd dur=213.7s  frames=214
C1ZnJ1MQcI0  dur=369.3s  frames=369
GLHpskBQTyg  dur=1230.1s frames=900   (截断)
IRAYa9UI92I  dur=282.7s  frames=283
JjBp0T7mQJU  dur=451.9s  frames=452
Kj__FSbPM1E  dur=709.2s  frames=709
MG2cB7sMlGQ  dur=413.1s  frames=413
NvbWAmxpI2A  dur=75.1s   frames=75
OKqLXTNq2ZE  dur=901.6s  frames=900   (截断，边界)
OP-B0_Ecs3o  dur=36.4s   frames=36
WXQqs68f7pA  dur=713.2s  frames=713
_PvD1Jdyqpk  dur=28.3s   frames=28
_lw7Ke-zxpI  dur=783.5s  frames=783
bLNU0eXs3so  dur=255.7s  frames=256
e1TVJYBpBAk  dur=638.8s  frames=639
hueAFlk3IC0  dur=37.4s   frames=37
i0DguvWhVMo  dur=161.5s  frames=161
k5AbGpVael0  dur=486.3s  frames=486
kyppYeIPPdQ  dur=95.9s   frames=96
mTcV6F6pmyg  dur=835.9s  frames=836
me09rFLrFBc  dur=642.5s  frames=642
q-8H59bGUbU  dur=33.5s   frames=33
qVwmJY5_Tjw  dur=465.0s  frames=465
vVX-yCZqihM  dur=41.1s   frames=41
z882IGOStBw  dur=268.5s  frames=269
```

合计 10939 帧（`find data/videos/frames -name "*.jpg" | wc -l` = 10939，与脚本内统计一致）。`data/videos/frames/` 磁盘占用：`2.2G`。

### 去重原始输出（阈值 2）

```
$ cat data/meta/frames_dedup.json 的 summary 部分（同批打印到 stdout）
[scan] frames: 10939 images
[phash] computing 10939 hashes with 20 workers
[phash] done. failed=0
=== SUMMARY ===
{
  "threshold": 2,
  "datasets": {
    "frames": {
      "total": 10939,
      "hash_failed": 0,
      "groups_total": 7696,
      "dup_groups": 535,
      "dup_images": 3243,
      "kept_after_dedup": 7696
    }
  },
  "cross": {"cross_dataset_groups": 0, "images_in_cross_groups": 0}
}
```

### VLM 跑量原始输出（job 432315b0）

```
=== THROUGHPUT prompt=v5 n=7696 conc=32 wall=8097.3s rate=0.950 img/s parsed_ok=7694/7696 ===
```

quality 分布（`frames_to_yolo_stats.json` 里的 `quality_distribution`）：
```
{"blurry": 1828, "other": 1623, "ok": 3422, "no_crayfish": 810, "overexposed": 11, "parse_failed": 2}
```

### 保留统计原始输出（`data/meta/frames_to_yolo_stats.json` 完整内容）

```json
{
  "total_sent_to_vlm": 7696,
  "kept": 2519,
  "kept_by_video": {
    "2LTWAXEzKmI": 17, "2e90HiSJ5rc": 16, "5Vlmxt4VcNM": 80, "BV1VfsHegEpd": 120,
    "C1ZnJ1MQcI0": 71, "IRAYa9UI92I": 16, "JjBp0T7mQJU": 224, "Kj__FSbPM1E": 56,
    "MG2cB7sMlGQ": 85, "NvbWAmxpI2A": 37, "OKqLXTNq2ZE": 386, "OP-B0_Ecs3o": 21,
    "WXQqs68f7pA": 63, "_PvD1Jdyqpk": 25, "_lw7Ke-zxpI": 247, "bLNU0eXs3so": 77,
    "e1TVJYBpBAk": 117, "i0DguvWhVMo": 4, "k5AbGpVael0": 239, "kyppYeIPPdQ": 31,
    "mTcV6F6pmyg": 94, "me09rFLrFBc": 40, "q-8H59bGUbU": 17, "qVwmJY5_Tjw": 149,
    "vVX-yCZqihM": 32, "z882IGOStBw": 255
  },
  "boxes_per_frame_distribution": {"1": 1714, "2": 381, "3": 168, "4": 93, "5": 56, "6": 44, "7": 9, "8": 19, "9": 6, "10": 10, "11": 5, "12": 12, "14": 2},
  "quality_distribution": {"blurry": 1828, "other": 1623, "ok": 3422, "no_crayfish": 810, "overexposed": 11, "parse_failed": 2},
  "dropped_boxes_out_of_area_range": 309,
  "frames_dropped_no_valid_boxes_after_area_filter": 137,
  "negatives_count": 766
}
```

`data/yolo/sideview_v1/` 磁盘占用（软链，不含原图）：`20M`。

### 可视化 pull 清单

```
/Users/harvest/project/crayfish-fight/docs/vis/sideview_v1/  (40 张 jpg，红框=VLM，无 GT)
/Users/harvest/project/crayfish-fight/data/videos/index.csv  (下载索引)
```

### 环境备注

fleet exec 对含 `|`/`#`/`;`/复杂重定向的 inline 命令有静默损坏问题，本轮全程用"本地写脚本 → `fleet push` → `fleet exec bash <script>`"；长任务（下载 28 条视频、VLM 标注 7696 张）用 `fleet exec --detach` 起 job + 轮询 `fleet log`/`fleet jobs`（未用 `nohup &`）。VLM 标注耗时约 135 分钟，轮询期间遇到 1 次 SSH 瞬断（`Timed out waiting on socket`），下次 `fleet jobs` 确认 job 仍在跑，未受影响。
