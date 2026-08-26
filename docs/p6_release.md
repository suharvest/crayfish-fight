# P6 发布打包 — crayfish-fight v0.1.0

日期：2026-08-24。范围：把 app + rknn 模型组成可交给第三方部署的发布包 + 独立中文部署文档。**未上真机**（`recamera-pro-test` 离线，见 p5）。不改动 `recamera_pro` 仓任何文件（app 目录是拷贝进 release，不动原件）。

---

## 1. 一致性核对结果

`recamera_pro/apps/crayfish-fight/manifest.json` 的 `models[]` 与 `/Users/harvest/project/crayfish-fight/export/rknn/` 实际产物比对：

| manifest 声明 | 实际 rknn 文件 | 一致？ |
|---|---|---|
| `models/det_v1_n_rawhead_int8.rknn` | `det_v1_n_int8.rknn` | **不一致**（文件名差 `_rawhead`）→ 复制重命名为 manifest 期望的名字，manifest 未改动 |
| `models/sex_cls_int8.rknn` | `sex_cls_int8.rknn` | 一致 |
| `models/behavior_cls_int8.rknn` | `behavior_cls_int8.rknn` | 一致 |

`interpreter`（`/userdata/rknnenv/bin/python`）、三个模型的 `input`（`[1,640,640,3]` / `[1,128,128,3]` / `[1,224,224,3]`）、`classes` 顺序（`crayfish`；`female,male`；`fight,harass,none`）与 `apps/crayfish-fight/README.md` §2 模型清单表逐项核对一致，未发现其他偏差。

`det_v1_n_int8.rknn` 是 README 中标注的主力检测器（yolo11n，mAP50 0.864）；`det_v1_s_int8.rknn`（yolo11s，mAP50 0.889，README 标"备选"）manifest 未声明使用，本次归入 `extras/alt-detector/`，不进 app 主目录。

---

## 2. 包内容清单

`/Users/harvest/project/crayfish-fight/release/crayfish-fight-v0.1.0/`：

```
crayfish-fight-v0.1.0/
├── DEPLOY.md                          中文部署文档（顶层另有一份同名拷贝在 release/）
├── MANIFEST.txt                       每个文件的 md5 + 大小
├── install.sh                         部署者电脑上跑：adb connect/push + 4 项前置自检
├── crayfish-fight/                    app 目录整树（README.md/app.py/logic.py/manifest.json/tests/tools + models/ 3 个 int8）
│   └── models/
│       ├── det_v1_n_rawhead_int8.rknn （= det_v1_n_int8.rknn 重命名，manifest 期望名）
│       ├── sex_cls_int8.rknn
│       └── behavior_cls_int8.rknn
├── extras/
│   ├── fp16/                          4 个 fp16 备用（det_v1_n / det_v1_s / sex_cls / behavior_cls）
│   └── alt-detector/                  det_v1_s_int8.rknn（备选检测器，manifest 未声明使用，供对比/替换用）
└── tools/
    └── device_verify.py               从 recamera_pro/models/convert/ 拷贝，未改动
```

`release/crayfish-fight-v0.1.0.tar.gz`：`tar czf ... -C release crayfish-fight-v0.1.0` 打包上述目录。

---

## 3. DEPLOY.md 覆盖内容

自包含中文文档，假设读者没见过本项目：

1. 简介（功能、3 模型表、事件语义 start/change/end）
2. 前置自检（4 条：三 socket / rknnenv python / kit / SDK，逐条给命令 + 预期输出）
3. 部署步骤：`install.sh <ip>`（不自动启动）→ **§2.2 device_verify.py 逐个验证 3 个 int8 模型**（明确标注"这批 rknn 产物从未做过真机验证，不可跳过"，并给出常见卡点表）→ 启动命令（`/userdata/rknnenv/bin/python -m kit.run /userdata/local/apps/crayfish-fight`，`PYTHONPATH=/userdata/local:/userdata/sdk/python`，`LD_LIBRARY_PATH=/oem/usr/lib`，抄自 `AGENTS.md`）→ 验证输出（WS 8124 / RTSP OSD / `/userdata/crayfish/<date>/` 落盘）
4. 参数调优表：`config_schema` 全部 15 个键，含义/默认/调整时机
5. 故障排查：8 条，摘自 gotchas-recamera-pro.md（root 权限、单进程占相机、禁 while-true、pgrep -f 杀进程、坐标归一化 clamp 坑、fifo overflow、WS JWT、Tailscale 传输）
6. 已知限制：5 条（叠压框分裂、行为分类器小样本+fight/harass 建议合并报警、性别只投一次、**rknn 未经真机验证**、落盘整帧非原生分辨率）
7. 回滚：停进程（`pgrep -f` 方式，非 `killall`）+ 删安装目录

---

# EVIDENCE

## §1 manifest 与 rknn 文件对照

```
manifest.json models[]:
  crayfish_det -> models/det_v1_n_rawhead_int8.rknn   input=[1,640,640,3]  classes=["crayfish"]
  sex_cls      -> models/sex_cls_int8.rknn             input=[1,128,128,3] classes=["female","male"]
  behavior_cls -> models/behavior_cls_int8.rknn        input=[1,224,224,3] classes=["fight","harass","none"]

export/rknn/ 实际文件（ls -la）:
  behavior_cls_fp16.rknn   3888113
  behavior_cls_int8.rknn   2493886   <- 匹配 manifest 声明名
  det_v1_n_fp16.rknn       6678838
  det_v1_n_int8.rknn       4262289   <- 内容用于 det_v1_n_rawhead_int8.rknn（复制重命名）
  det_v1_s_fp16.rknn      20529142
  det_v1_s_int8.rknn      11249809  <- 备选，manifest 未声明，归入 extras/alt-detector/
  sex_cls_fp16.rknn        3791601
  sex_cls_int8.rknn        2403646   <- 匹配 manifest 声明名
```

## §2 release 目录 tree（find 输出）

```
crayfish-fight-v0.1.0/DEPLOY.md
crayfish-fight-v0.1.0/MANIFEST.txt
crayfish-fight-v0.1.0/crayfish-fight/README.md
crayfish-fight-v0.1.0/crayfish-fight/app.py
crayfish-fight-v0.1.0/crayfish-fight/logic.py
crayfish-fight-v0.1.0/crayfish-fight/manifest.json
crayfish-fight-v0.1.0/crayfish-fight/models/README.md
crayfish-fight-v0.1.0/crayfish-fight/models/behavior_cls_int8.rknn
crayfish-fight-v0.1.0/crayfish-fight/models/det_v1_n_rawhead_int8.rknn
crayfish-fight-v0.1.0/crayfish-fight/models/sex_cls_int8.rknn
crayfish-fight-v0.1.0/crayfish-fight/tests/test_logic.py
crayfish-fight-v0.1.0/crayfish-fight/tools/convert_rknn.sh
crayfish-fight-v0.1.0/crayfish-fight/tools/export_onnx.py
crayfish-fight-v0.1.0/extras/alt-detector/det_v1_s_int8.rknn
crayfish-fight-v0.1.0/extras/fp16/behavior_cls_fp16.rknn
crayfish-fight-v0.1.0/extras/fp16/det_v1_n_fp16.rknn
crayfish-fight-v0.1.0/extras/fp16/det_v1_s_fp16.rknn
crayfish-fight-v0.1.0/extras/fp16/sex_cls_fp16.rknn
crayfish-fight-v0.1.0/install.sh
crayfish-fight-v0.1.0/tools/device_verify.py
```

## §3 MANIFEST.txt（md5 + 大小，与 p5_rknn_convert.md §4/§11 记录的 wsl/Mac 端 md5 逐项一致）

```
7d4f3278ce7f00451cc4f2537f76e36d       15787  DEPLOY.md
c211ee31af8c702f21c34f538baa2afa       11788  crayfish-fight/README.md
f9c58d635bce1519c60ee7c3bad3b69f       17236  crayfish-fight/app.py
e66edfc67e08058425e8a8e2c9b163b5       18500  crayfish-fight/logic.py
48a2e21aa524599f5f5ce0eb30f2b053       10820  crayfish-fight/manifest.json
dd8403890a14d6ab150d23f2aec22238         789  crayfish-fight/models/README.md
14898768624a9d66c70fb7717bcf7d01     2493886  crayfish-fight/models/behavior_cls_int8.rknn
8f76a1d330a6c97aca1968ab9d780e8b     4262289  crayfish-fight/models/det_v1_n_rawhead_int8.rknn
baa35e53007de6fb7593c2f5d93d8e3d     2403646  crayfish-fight/models/sex_cls_int8.rknn
94521ec5134042605321f0942753be06       10300  crayfish-fight/tests/test_logic.py
a8eb64a359b3107712a2e436b9a666b5        8237  crayfish-fight/tools/convert_rknn.sh
53a6e877b1e8990238990889b14a4136        6975  crayfish-fight/tools/export_onnx.py
8eb089cdee8d6c482b96228c48d04d92    11249809  extras/alt-detector/det_v1_s_int8.rknn
276d402feae2a3e9415e5ad479ecd0c0     3888113  extras/fp16/behavior_cls_fp16.rknn
5babbff7c6c74fe3b658f059085bb44c     6678838  extras/fp16/det_v1_n_fp16.rknn
ff6e528eb6f4420231258bf094dd58f4    20529142  extras/fp16/det_v1_s_fp16.rknn
46afff1312edca44997f1478cc23548b     3791601  extras/fp16/sex_cls_fp16.rknn
9a67ae0f1f1986bfe2547b44e5347ab4        3410  install.sh
354e735be8a022a26ad65e85f46f3892         848  tools/device_verify.py
```

## §4 tar 大小 / md5

```
$ tar czf crayfish-fight-v0.1.0.tar.gz -C release crayfish-fight-v0.1.0
$ ls -la crayfish-fight-v0.1.0.tar.gz
-rw-r--r--  1 harvest  staff  43302621 Aug 24 08:16 crayfish-fight-v0.1.0.tar.gz    # 43,302,621 bytes ≈ 41.3 MiB
$ md5 -q crayfish-fight-v0.1.0.tar.gz
dd258a82761a27679a8461ff43f90bc1
```

## §5 install.sh 语法检查

```
$ sh -n crayfish-fight-v0.1.0/install.sh
syntax OK
```
（未做真机联调——设备离线，见 p5_rknn_convert.md）。

---

## §6 v0.1.1 — 采集标注 capture_reason（alarm/suspect/plain）

日期：2026-08-24。需求变更：客户想按行为正例高效采集，最初拟定"靠近触发 AND 行为报警/疑似"才落盘，评审后**改为不引入采集闸门**——当前行为分类器召回还低，按结果过滤会把真实打斗帧连同 `none` 一起挡在落盘之外。最终方案：**默认落盘行为不变（每次靠近触发都存，配额允许的话）**，只是给每条落盘样本打上 `capture_reason` 标注，供离线按类别配平/加权；新增 `capture_mode` 开关为将来切换到"只采正例"留好路径，但默认不启用。

### 变更内容

- `logic.py` 新增 `CaptureDecider`（`alarm` / `suspect` / `plain` 三态判定 + `capture_mode` 开关）与 `CaptureQuota.minute_fraction()`（配额压力探测，供 `plain` 让路判断用）。
- `app.py` 接线：级 3 每次触发调 `CaptureDecider.decide()` 打标签，`_capture()` 落盘 sidecar json 新增 `capture_reason` 字段；新增 config `suspect_conf`（默认 0.30）、`capture_mode`（默认 `trigger`）。
- `manifest.json` `config_schema` 的 `capture` 分组新增 `capture_mode`（enum，`trigger`/`alarm_gated`）与 `suspect_conf`（number，0.05–0.9），版本号 `0.1.0` → `0.1.1`。
- `README.md` 采集落盘一节补充 `capture_reason` 三态定义、默认策略的理由（分类器召回低，不做在线过滤）、配额让路规则（`alarm`>`suspect`>`plain`，`plain` 在配额用量 ≥50% 时让路）、`alarm_gated` 预留用途。
- `tests/test_logic.py` 新增 8 个用例：`CaptureQuota.minute_fraction`（用量占比、禁用时读 1.0）+ `CaptureDecider`（alarm 恒采不受配额压力影响、suspect 阈值判定、`trigger` 模式默认采 plain 且配额过半让路、`alarm_gated` 模式跳过 plain、非法 mode 回退 trigger）。29 → 37 个测试全绿。

### git（`recamera_pro` 仓，未 push）

两个 commit，功能与版本号拆开：

- `4e53556` feat(crayfish-fight): tag capture reason (alarm/suspect/plain), add capture_mode
- `ee7c5f7` chore(crayfish-fight): bump manifest version to 0.1.1 for capture-reason release

### 发布包重建

`release/crayfish-fight-v0.1.0/` 复制为 `release/crayfish-fight-v0.1.1/`，同步 `crayfish-fight/{app.py,logic.py,manifest.json,README.md,tests/test_logic.py}` 与顶层 `DEPLOY.md`（标题、install.sh 示例路径、参数表新增两行、新增"采集策略"小节说明两种模式），重新生成 `MANIFEST.txt`，重新打 core 包（`extras/` 与旧 `v0.1.0` 系列产物均未改动）：

```
$ ls -la crayfish-fight-v0.1.1-core.tar.gz
-rw-r--r--  1 harvest  staff  5778273 Aug 24 09:40 crayfish-fight-v0.1.1-core.tar.gz   # 5,778,273 bytes ≈ 5.51 MiB
$ md5 crayfish-fight-v0.1.1-core.tar.gz
MD5 (crayfish-fight-v0.1.1-core.tar.gz) = f7f4f5f97e32e1cb151528f2208e3070
```

对比 `crayfish-fight-v0.1.0-core.tar.gz`（5,774,220 bytes）：只多了文档正文与两个 config 项，大小差 4KB 量级，符合预期（模型文件未变）。

### EVIDENCE

pytest 原始输出（`recamera_pro` 源 + 发布包内副本各跑一次，结果一致）：

```
$ cd /Users/harvest/project/recamera/recamera_pro && uv run --with pytest pytest apps/crayfish-fight/tests/ -q
.....................................                                    [100%]
37 passed in 0.01s

$ cd release/crayfish-fight-v0.1.1/crayfish-fight && uv run --with pytest pytest tests/ -q
.....................................                                    [100%]
37 passed in 0.03s
```

`git show --stat`：

```
commit 4e5355684241faebda9e40e3936d85f56f2f8441
 apps/crayfish-fight/README.md           | 20 ++++++--
 apps/crayfish-fight/app.py              | 50 +++++++++++++-----
 apps/crayfish-fight/logic.py            | 90 +++++++++++++++++++++++++++++++++
 apps/crayfish-fight/manifest.json       |  2 +
 apps/crayfish-fight/tests/test_logic.py | 78 ++++++++++++++++++++++++++--
 5 files changed, 219 insertions(+), 21 deletions(-)

commit ee7c5f762c487ffa4c187fa1c4ff2db15f6a8b23
 apps/crayfish-fight/manifest.json | 2 +-
 1 file changed, 1 insertion(+), 1 deletion(-)
```

未做真机联调（沿用 §5 的结论，设备离线状态未变）。

---

## §7 v0.1.2（最终版）— 检测器升级 det_v2_n + 8 帧时序行为确认

日期：2026-08-25。本节记录 v0.1.2 完整变更，分两批完成：第一批只换检测器权重和文档（见上一版本历史）；第二批（本次）叠加时序行为模型，同步 app 代码，重打最终包。

### 变更内容

**检测器（第一批，未变）**：

- 检测器 `crayfish_det` 权重从 `det_v1_n` 换成 `det_v2_n`，manifest 声明的文件名 `models/det_v1_n_rawhead_int8.rknn` 不变（内容覆盖）。
- 现场域验证集指标：mAP50 0.950 / P 0.914 / R 0.880。训练数据新增 15% 失焦模糊增广，虚焦场景下检出行为从"整缸合成一框"改善为"个体分框"。训练数据构成：清理后的公开集 + 两批现场 v8 标注。
- fp16 版本 `det_v2_n_fp16.rknn` 放 `extras/fp16/`，不进 core 包。

**时序行为确认（第二批，本次新增）**：

- 新增第 4 个模型 `behavior_temporal`（`models/behavior_temporal_int8.rknn`，input `[1,448,448,3]` int8，classes `fight/harass/none`），源文件 `export/rknn/behavior_temporal_int8.rknn`，md5 `039a2dce21cdb9bd9e344413b43396c1`。fp16 版本 `behavior_temporal_fp16.rknn` 放 `extras/fp16/`。
- 从 `recamera_pro/apps/crayfish-fight/` 同步最新 `app.py`/`logic.py`/`manifest.json`/`README.md`/`tests/`，覆盖包内对应文件（`models/` 目录不动，模型单独复制）——这一批带来 `behavior_temporal` 模型声明、`temporal` 配置组（5 参数：`temporal_enabled`/`max_pairs`/`temporal_stride`/`temporal_budget`/`temporal_min_conf`）、输出 schema 新增 `behavior_temporal_verdict`/`behavior_temporal_conf` 字段。
- `manifest.json` `version` 字段 `0.1.1` → `0.1.2`（仓库里是 0.1.1，发布包统一定为 0.1.2）；`sex_cls_int8.rknn`/`behavior_cls_int8.rknn`/`det_v1_n_rawhead_int8.rknn`(=det_v2_n) 三个模型内容不变。
- `DEPLOY.md`：模型表由 3 行扩到 4 行，"§0.1 v0.1.2 变更记录"新增"新增：8 帧时序行为确认"小节（8 帧拼图 448² 输入构造、序列级异常 recall 0.95/precision 0.90、5 参数配置表、模型缺失自动降级为纯单帧判定、448² 上板时延未实测的提示），§2.2 `device_verify.py` 补第 4 个模型的验证命令，§3 调参表补 5 个 `temporal_*` 参数行，§5 已知限制新增第 6 条（fight/harass 细类仍互混，报警按 fight+harass 合并的异常口径处理，不单独依赖细类标签分级）。

### 发布包重建

`release/crayfish-fight-v0.1.2/` 就地更新（未复制新目录）：同步 app 代码 → 改 `manifest.json` version → 拷贝 `behavior_temporal_int8.rknn`（含 fp16 到 `extras/fp16/`）→ 包内跑 pytest → 重生成 `MANIFEST.txt` → 重打 core 包。

```
$ uv run --no-project --with pytest pytest crayfish-fight/tests/ -q
.............................................................            [100%]
61 passed in 0.06s

$ ls -la crayfish-fight-v0.1.2-core.tar.gz
-rw-r--r--  1 harvest  staff  7332740 Aug 25 13:04 crayfish-fight-v0.1.2-core.tar.gz   # 7,332,740 bytes ≈ 6.99 MiB
$ md5 crayfish-fight-v0.1.2-core.tar.gz
MD5 (crayfish-fight-v0.1.2-core.tar.gz) = dc56a2e844fc77a3bedde425e6f446c6
```

比第一批的 core 包（5,776,917 bytes）大约 1.48 MB，符合预期（新增 `behavior_temporal_int8.rknn` 约 2.42 MB，同时 app.py/logic.py/manifest.json/README.md/tests 文本因同步仓库最新版而增大若干 KB）。

### EVIDENCE

包内模型 md5 全表（`MANIFEST.txt` 摘录）：

```
039a2dce21cdb9bd9e344413b43396c1  2,542,142 bytes  crayfish-fight/models/behavior_temporal_int8.rknn   # 新增
14898768624a9d66c70fb7717bcf7d01  2,493,886 bytes  crayfish-fight/models/behavior_cls_int8.rknn         # 未变
574de3a5bdc76521b159c7109f78566f  4,260,817 bytes  crayfish-fight/models/det_v1_n_rawhead_int8.rknn     # 未变（=det_v2_n）
baa35e53007de6fb7593c2f5d93d8e3d  2,403,646 bytes  crayfish-fight/models/sex_cls_int8.rknn              # 未变
850726b99ffe14e76bf74a3eb53ded5a  3,942,001 bytes  extras/fp16/behavior_temporal_fp16.rknn              # 新增
```

`export/rknn/behavior_temporal_int8.rknn` 源文件 md5 与包内一致：`039a2dce21cdb9bd9e344413b43396c1`（`md5` 命令实测，与任务给定值逐字符一致）。

manifest.json 模型清单（`json.load` 读出的 `models[].file`）：

```
['models/det_v1_n_rawhead_int8.rknn', 'models/sex_cls_int8.rknn', 'models/behavior_cls_int8.rknn', 'models/behavior_temporal_int8.rknn']
```

version 字段：仓库 `recamera_pro/apps/crayfish-fight/manifest.json` 读出 `0.1.1`，写入包内后为 `0.1.2`。

包内 pytest（cwd=`release/crayfish-fight-v0.1.2/`，`uv run --no-project --with pytest pytest crayfish-fight/tests/ -q`）：`61 passed in 0.06s`，全绿，无需改 `PYTHONPATH`（`tests/test_logic.py` 自带 `sys.path.insert` 相对定位 `logic.py`）。

tar 包 md5：`dc56a2e844fc77a3bedde425e6f446c6`；`tar tzf` 确认未打入 `extras/`（只含 `DEPLOY.md`/`MANIFEST.txt`/`crayfish-fight/`/`install.sh`/`tools/`，`grep -c extras` 输出 `0`）。

`release/crayfish-fight-v0.1.2/` tree 摘要：

```
crayfish-fight-v0.1.2/
├── DEPLOY.md
├── MANIFEST.txt
├── crayfish-fight/
│   ├── README.md, app.py, logic.py, manifest.json（同步自仓库最新，version=0.1.2）
│   ├── models/{README.md, det_v1_n_rawhead_int8.rknn(=det_v2_n), sex_cls_int8.rknn, behavior_cls_int8.rknn, behavior_temporal_int8.rknn}
│   ├── tests/test_logic.py（同步自仓库最新，61 用例）
│   └── tools/{convert_rknn.sh, export_onnx.py}
├── extras/
│   ├── alt-detector/det_v1_s_int8.rknn
│   └── fp16/{behavior_cls_fp16.rknn, behavior_temporal_fp16.rknn, det_v1_s_fp16.rknn, det_v2_n_fp16.rknn, sex_cls_fp16.rknn}
├── install.sh
└── tools/device_verify.py
```

未做真机联调（沿用 §5/§6 的结论，设备离线状态未变）；`v0.1.1` 目录本次未触碰。

---

## 下一步（不在本次授权范围内）

1. `recamera-pro-test` 上线后，第一件事是跑 `DEPLOY.md` §2.2 的 `device_verify.py`，确认 4 个 int8 rknn（含新增 `behavior_temporal`）能在真机 `librknnrt` 上 load/init_runtime，并补一次 `temporal_budget=1` 默认参数下的真机单帧时延实测（448² 输入，见 DEPLOY.md §0.1）。
2. 通过后按 §2.3/§2.4 启动、验证 WS 输出与落盘，再决定是否走应用中心 appmgr 正式安装（本包只做最小 adb push，不含 appmgr 打包）。
