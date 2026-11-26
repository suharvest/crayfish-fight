# crayfish-fight v0.1.2 部署文档

给会 ssh/adb 的工程师看的独立部署文档。不依赖任何其他仓库上下文，本文档假设你没见过这个项目。

---

## 0. 简介

`crayfish-fight` 是一个跑在 **reCamera Pro（RV1126B，3 TOPS NPU）** 上的水槽螯虾行为监测应用，基于 Seeed reCamera Pro 的"扩展 API + kit"框架（方案商进程，不改固件、不重编固件）。

**功能**：逐帧检测水槽里的每只螯虾、投票判定性别，对**持续靠近的虾对**在交互 ROI 上分类 `fight`（打斗）/ `harass`（骚扰）行为。只上报事件（视频不落盘出场，除采集样本外），并按配额落盘触发图片用于再训练。

**4 个模型**（四级漏斗，检测每帧跑、性别只在新目标前 10 帧跑、单帧行为分类只在触发帧跑、8 帧时序分类只在单帧分类命中后按 `temporal_stride`/`temporal_budget` 节流跑）：

| id | 任务 | 输入 | 类别 |
|---|---|---|---|
| `crayfish_det` | 检测 | 640×640×3 uint8 | `crayfish`（单类） |
| `sex_cls` | 分类 | 128×128×3 uint8 | `female`(0) / `male`(1) |
| `behavior_cls` | 分类 | 224×224×3 uint8 | `fight`(0) / `harass`(1) / `none`(2) |
| `behavior_temporal` | 分类 | 448×448×3 uint8（8 帧拼图） | `fight`(0) / `harass`(1) / `none`(2) |

**事件语义**（状态机，不刷屏）：

- `detection` 事件：每只被检测到的虾，带 `sex`（投票结果）。
- `behavior` 事件：只在**状态变化**时出现，`phase` 取值：
  - `start`：连续 `behavior_streak`（默认 3）帧同判定，首次上报。
  - `change`：持续中的事件，行为标签发生切换（如 `fight`→`harass`）。
  - `end`：连续 `behavior_release`（默认 3）帧未再确认，事件释放。
  - 持续中的打斗**不会每帧重复上报**，只在开始/切换/结束三个时间点各出现一次。

输出走 WS `127.0.0.1:8124`，schema 见 `crayfish-fight/manifest.json` 的 `output.fields`。

---

## 0.1 v0.1.2 变更记录

### 检测器升级

`crayfish_det`（`models/det_v1_n_rawhead_int8.rknn`，manifest 文件名不变）换成 `det_v2_n`。

- 现场域验证集指标：mAP50 0.950 / P 0.914 / R 0.880。
- 训练数据新增 15% 失焦模糊增广；虚焦场景下的检出行为从"整缸合成一框"改善为"个体分框"。
- 训练数据构成：清理后的公开集 + 两批现场 v8 标注。
- `sex_cls` / `behavior_cls` 未变。fp16 版本（`det_v2_n_fp16.rknn`）放 `extras/fp16/`，不进 core 包，与 v0.1.1 做法一致。

### 新增：8 帧时序行为确认（`behavior_temporal`）

新增 `behavior_temporal` 模型，用于在单帧 `behavior_cls` 命中 fight/harass 之后，对该虾对做**序列级二次确认**。

- **输入构造**：取该虾对交互 ROI 最近 8 帧，按 2×4 网格拼成一张 448×448 图（等价于把时间维度折叠进空间维度），而不是走 3D 卷积或时序模型结构——推理侧仍是一次普通图像分类调用，NPU 侧不需要额外支持时序算子。
- **指标**：序列级验证集上异常（fight/harass 合并）召回 **0.95**，精确率 **0.90**。这是"是否存在异常交互"这一二分类口径下的数字，不是 fight 与 harass 互相区分的准确率（互混情况见第 5 节已知限制）。
- **配置组** `temporal`（`config_schema.temporal`，5 参数，均 `apply:"live"`）：

  | 参数 | 默认 | 含义 |
  |---|---|---|
  | `temporal_enabled` | true | 是否启用 8 帧时序分类器 |
  | `max_pairs` | 6 | 最多同时缓存的待确认虾对数 |
  | `temporal_stride` | 4 | 同一虾对两次时序推理之间的最小间隔帧数 |
  | `temporal_budget` | 1 | 每帧最多允许跑几次时序推理（跨所有虾对合计），用于压住 NPU 负载 |
  | `temporal_min_conf` | 0.5 | 时序分类置信度低于此值时该次推理不计入投票 |

- **模型缺失自动降级**：`models/behavior_temporal_int8.rknn` 若不存在或加载失败，app 不中止启动，`temporal_enabled` 语义上自动降级为不生效——行为事件退回纯单帧 `behavior_cls` 判定，`events[kind=behavior].temporal_verdict` / `temporal_conf` 字段保持 `null`。这是设计内的兼容路径，不是 bug；线上没看到 `temporal_verdict` 有值时先查模型文件是否在位、`device_verify.py` 是否过。
- **上板时延未实测**：`temporal_budget=1` 意味着最坏情况下每帧固定新增一次 448×448 时序推理，这是恒定负载（不随虾对数量线性增长），但 448² 输入比 `behavior_cls` 的 224² 大 4 倍，在 RV1126B 3 TOPS NPU 上的实际单帧时延**本次发布未在真机测过**，需要按第 2.2 节 `device_verify.py` 之外补一次实测（跑几分钟真实视频流，用 `ps`/自带耗时日志看单帧总处理时间有没有掉帧）才能确认默认参数在目标帧率下够不够。

---

## 1. 前置自检

部署前先确认目标设备上以下前置条件都在。**这些前提本包不负责安装**，只负责在其之上装 app。

在**部署者电脑**上（能 adb 到设备）：

```bash
# 1. 能连上设备（root，adbd 以 root 跑）
adb connect <设备IP>:5555
adb devices
# 期望：<设备IP>:5555   device
```

在设备上（`adb shell` 进去后逐条跑，或用下面的 `install.sh` 自动跑）：

```bash
# 2. 扩展 API socket 是否在（说明固件已装扩展 API）
ls -l /run/recamera/
# 期望：frame.sock  result-in.sock  probe.sock  apps.d/

# 3. rknn Python 推理运行时是否在
/userdata/rknnenv/bin/python3 -V
# 期望：正常打印版本号（如 Python 3.10.x），不是 "No such file or directory"

# 4. 共享 kit 是否装了（使 import kit 生效）
ls /userdata/local/kit
# 期望：非空目录，能看到 app.py / adapters/ / runtime/ / logic/

# 5. SDK 是否装了
ls /userdata/sdk/python/recamera_ext /userdata/sdk/lib
# 期望：两个路径都存在（recamera_ext 的 ctypes 绑定 + librecamera_ext.so*）
```

**任何一条 FAIL**，说明设备前置没装全，需要先按 `recamera_pro` 仓的 `AGENTS.md` / `docs/guide/deploy-ops.md` 把扩展 API 固件 + kit 分享包装上，再回来跑本文档。本包**不包含**这些前置的安装步骤。

---

## 2. 部署步骤

### 2.1 跑 install.sh（推荐）

```bash
cd crayfish-fight-v0.1.2
./install.sh <设备IP>
```

`install.sh` 做的事（幂等，可重跑）：

1. `adb connect <设备IP>:5555`
2. 逐项自检第 1 节的 4 条前置，任何一条 FAIL 就报告但**不中止**（方便你看到全貌），最后汇总一次 PASS/FAIL
3. 把 `crayfish-fight/` 整树 push 到 `/userdata/local/apps/crayfish-fight/`
4. **不自动启动 app**（启动是下面第 2.2 步的事，install.sh 只负责把文件放上去）

也可以手动等价操作（不用 install.sh）：

```bash
adb connect <设备IP>:5555
adb shell "mkdir -p /userdata/local/apps"
adb push crayfish-fight /userdata/local/apps/crayfish-fight
```

### 2.2 先跑 device_verify.py 逐个验证 4 个模型能否加载

**这一步不能跳过**。这批 rknn 产物是在 wsl2 上用 x86 Docker 之外的原生 venv（`rknn-toolkit2 2.3.2`）转换的，**从未在真机上做过 load/init_runtime 验证**（p5_rknn_convert.md 记录：转换完成时目标设备 `recamera-pro-test` 离线，未做真机验证）。工具链版本不匹配、算子不支持这类问题只有在设备上跑 `librknnrt` 才会暴露。

```bash
# 把 device_verify.py 推上去
adb push tools/device_verify.py /userdata/device_verify.py

# 逐个验证 4 个 int8 模型（装进 app 的那 4 个）
adb shell "cd /userdata && /userdata/rknnenv/bin/python3 device_verify.py /userdata/local/apps/crayfish-fight/models/det_v1_n_rawhead_int8.rknn"
adb shell "cd /userdata && /userdata/rknnenv/bin/python3 device_verify.py /userdata/local/apps/crayfish-fight/models/sex_cls_int8.rknn"
adb shell "cd /userdata && /userdata/rknnenv/bin/python3 device_verify.py /userdata/local/apps/crayfish-fight/models/behavior_cls_int8.rknn"
adb shell "cd /userdata && /userdata/rknnenv/bin/python3 device_verify.py /userdata/local/apps/crayfish-fight/models/behavior_temporal_int8.rknn"
```

每条命令期望的最后一行输出：

```
SUCCESS: model loaded and runtime initialized on device
```

**任何一个模型 load_rknn 或 init_runtime 返回非 0，立即停止，不要往下装 app**。常见原因（`model-onboarding.md` §9）：

| 现象 | 多半是 | 对策 |
|---|---|---|
| `load_rknn` / `init_runtime` 非 0 | 转换用的 rknn-toolkit2 版本与设备 `librknnrt`（应为 2.3.2）不一致 | 确认设备 `librknnrt` 版本，必要时用匹配的 2.3.x 重转 |
| 转换报算子不支持（转换阶段就会报，不会到这一步） | 图内后处理 / 冷门算子 | 需要重新导出 raw head |

如果需要验证 fp16 备用模型（`extras/fp16/`），同样 push 后跑 `device_verify.py`，用法一致。

### 2.3 启动 app

**启动方式**（从 `AGENTS.md` 抄的准确值，`interpreter` 由 `manifest.json` 声明为 `/userdata/rknnenv/bin/python`）：

```bash
adb shell "export PYTHONPATH=/userdata/local:/userdata/sdk/python:\$PYTHONPATH; \
export LD_LIBRARY_PATH=/oem/usr/lib:\$LD_LIBRARY_PATH; \
/userdata/rknnenv/bin/python -m kit.run /userdata/local/apps/crayfish-fight"
```

**注意**：
- `adb shell` 单条命令一退出，前台进程会被 adbd reap 掉（gotchas §2）。上面这条适合**前台验证**（连着 adb shell 别退，看它跑起来没有）。要长期跑，写脚本 `adb push` 上去后 `exec` 启动，或走应用中心 appmgr（`POST /api/appMgr/activate`）——后者由 appmgr 的 supervisor 负责注入 `LD_LIBRARY_PATH` / `PYTHONPATH` 并保活，见 `docs/guide/deploy-ops.md` §4.4，本包不含 appmgr 安装步骤。
- 相机同一时刻只能被一个进程占用。启动前确认没有其他 app（包括内建推理）在跑，见第 4 节故障排查。
- 需要 root（`adb shell` 走 5555 端口默认是 root，不是 `ssh admin`）。

### 2.4 验证输出

```bash
# WS 结果流（本机免 JWT）
adb shell "curl -s --max-time 2 -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8124/" 2>&1 || true
# 更直接：用 SDK 自带的 ws 探针，或从设备上开一个 python 客户端订阅 127.0.0.1:8124 打印收到的 json

# RTSP 看 OSD 框（同网段/局域网直连，Tailscale 链路多半不通，见第 4 节）
# rtsp://<设备IP>:554/...

# 采集落盘（触发过靠近才会有文件，刚启动可能是空的，等一段时间再查）
adb shell "ls -la /userdata/crayfish/"
adb shell "find /userdata/crayfish -type f | head -20"
```

预期看到：
- WS `:8124` 每帧一条 payload，含 `results[]`（每只虾的 box/cls/score/track_id/sex）与 `events[]`（`kind=detection` 每只虾、`kind=behavior` 只在状态变化时出现）。
- RTSP 画面上虾身有框（`render.boxes.color_by: sex`，按性别着色）。
- 有虾对靠近超过滑窗阈值后，`/userdata/crayfish/<YYYY-MM-DD>/` 下出现 `HHMMSS_mmm_t<a>-<b>_{frame.jpg,roi.jpg,.json}` 文件。

---

## 3. 参数调优

全部在 `crayfish-fight/manifest.json` 的 `config_schema` 里，通过 appmgr 的 `POST /api/appMgr/config {id, config:{...}}` 改（或直接改设备上 `/userdata/local/appdata/crayfish-fight/config.json` 再发 SIGHUP）。除 `capture_dir` / `capture_full_frame_px`（`apply:"restart"`，改了要重启进程）外，其余全是 `apply:"live"`（SIGHUP 热更，不重启、不丢 track、不丢性别票、不关掉进行中的行为事件）。

| 参数 | 默认 | 含义 | 什么时候调 |
|---|---|---|---|
| `conf` | 0.35 | 检测置信度阈值 | 现场域偏移大时先降（宁多勿漏，靠后两级过滤误检） |
| `iou` | 0.45 | NMS IoU 阈值 | 虾叠压场景框分裂就降；出现低置信重叠框可从 0.40 起试，但过低会把真贴近的两只虾框错并，影响靠近触发——建议先调到 0.40 观察一天再动，不要一步降到 0.30 |
| `max_animals` | 8 | 每帧最多跟踪的虾数 | 按缸内实际数量设 |
| `track_max_lost` | 30 | 跟踪丢失容忍帧数 | 太大：长时间遮挡后 id 被接到另一只身上，性别票被污染；太小：一次叠压就换 id，性别要重投 |
| `sex_vote_frames` | 10 | 每条新 track 跑几帧性别分类 | 加大更稳但更贵 |
| `sex_min_conf` | 0.65 | 计票所需最低置信度，低于此值该帧记 unknown | 现场分不清性别时宁可 unknown |
| `sex_crop_pad` | 0.1 | 性别裁剪外扩比例 | 一般不用调 |
| `proximity_k` | 1.2 | **靠近判定的主旋钮**：中心距 < k × 平均框对角线才算靠近 | 调大触发多（也更容易误触发）；调小漏触发 |
| `proximity_window` | 8 | 滑窗长度（帧） | 与 `proximity_hits` 配合，见下 |
| `proximity_hits` | 5 | 滑窗内需靠近的帧数（5-of-8，不是连续 5 帧） | 漏检一帧不清零，接近过程中掉一帧不会取消触发 |
| `roi_pad` | 0.15 | 交互 ROI 外扩比例 | 举起的螯足常在体框之外；调太大 ROI 被背景水稀释 |
| `behavior_streak` | 3 | 上报所需连续同判定帧数 | 分类器 top1 仅 0.788，1 帧不算证据，不建议调小 |
| `behavior_release` | 3 | 释放所需连续未确认帧数（迟滞） | 短暂分开的一次打斗算一次，不算多次；不建议调小 |
| `behavior_min_conf` | 0.5 | 行为置信度下限，低于此值该帧不算确认 | 误报多就调高 |
| `temporal_enabled` | true | 是否启用 8 帧时序确认 | 模型缺失/加载失败时语义自动降级为不生效，无需手动关 |
| `max_pairs` | 6 | 最多同时缓存待确认的虾对数 | 缸内虾对多、误报多时可调大；受限于内存与逐帧遍历耗时 |
| `temporal_stride` | 4 | 同一虾对两次时序推理的最小间隔帧数 | 调小更快确认但更贵 |
| `temporal_budget` | 1 | 每帧最多允许跑几次时序推理（跨所有虾对） | **上板前必测**：默认值是否够用取决于实测的 448² 单帧时延，见 §0.1 |
| `temporal_min_conf` | 0.5 | 时序分类置信度低于此值该次推理不计入投票 | 误报多可调高 |
| `capture_enabled` | true | 是否保存触发样本 | 不需要再训练数据可关 |
| `capture_mode` | trigger | 采集策略：`trigger`=所有触发都采（标注原因）；`alarm_gated`=只采 alarm/suspect | 见下方"采集策略"说明 |
| `suspect_conf` | 0.30 | `capture_reason=suspect` 判定阈值：状态机未确认但本帧原始判定 fight/harass 且置信度 ≥ 此值 | 想让 suspect 更严格就调高 |
| `capture_per_minute` | 6 | 每分钟最多落盘次数 | 长时间打斗会想每次推理都存图，靠这个压住 |
| `capture_per_day` | 2000 | 每天最多落盘次数 | 防止无人值守把 eMMC 写满 |
| `capture_dir`（`apply:"restart"`） | `/userdata/crayfish` | 落盘目录 | 一般不用调 |
| `capture_full_frame_px`（`apply:"restart"`） | 1280 | 落盘整帧边长（像素） | 存储紧张可调小 |

调参建议次序：先 `conf` 让检测出框 → 再 `proximity_k` 让该触发的触发（看落盘量）→ 最后 `behavior_streak` / `behavior_min_conf` 压误报。

### 3.1 采集策略

每条落盘的 sidecar json 都带 `capture_reason`：`alarm`（状态机已确认事件）/ `suspect`（未确认，但本帧原始判定 fight/harass 且置信度 ≥ `suspect_conf`）/ `plain`（普通靠近触发，含 `none` 判定）。

**默认 `capture_mode="trigger"`**：所有靠近触发都落盘，不按分类结果过滤——当前行为分类器召回还低（小样本 val），按 alarm/suspect 做闸门会把大量真实打斗帧连同 `none` 一起挡在落盘之外，`capture_reason` 只做事后标注，不做在线过滤。配额紧张时 `plain` 先让路：最近一分钟配额用量达到 50% 后，本分钟新的 `plain` 触发不再落盘，把余量留给 `alarm`/`suspect`；`alarm`/`suspect` 只受配额硬上限约束。

`capture_mode="alarm_gated"` 留作以后行为分类器召回达标后切换：同样的判定逻辑，但 `plain` 触发直接跳过，落盘完全收窄到行为正例（`alarm`/`suspect`）。

---

## 4. 故障排查

| 现象 | 原因 / 处理 |
|---|---|
| app / 装/跑失败，权限拒绝 | 扩展应用必须以 **root** 运行（`/dev/video` `/dev/mpi` 全 root 属主）。用 `adb`（5555，root）而不是 `ssh admin`（无 sudo）。 |
| 启动后立刻退出或相机报错 | **同一时刻只能一个进程占用相机**。确认没有内建推理或其他 app 在跑：关内建推理 `POST https://127.0.0.1/cgi-bin/entry.cgi/model/inference {"iEnable":0}`（走 443），或通过 appmgr `activate` 做单活切换，不要手动并行起第二个占相机的进程。 |
| 想用脚本兜底"进程挂了自动重拉" | **禁止 `while true; do <app>; sleep 1; done`**。一旦控制脚本卡死，会触发 fork 风暴，耗尽 pid/内存，表现为 **ping 通但 SSH/adb/HTTP 全无响应**，只能物理断电重启。保活应该用 appmgr 的 supervisor，或设备自身 SysVinit（`adb reboot` 干净拉起）。 |
| 要杀掉进程 | 不要用 `killall <name>`（精确匹配进程名，漏杀带后缀的变体）。一律 `for p in $(pgrep -f <关键字>); do kill $p; done`，kill 后 `sleep 3` 再起新实例，等 VPSS/VI 资源释放。 |
| dmesg 出现 `fifo overflow` / `Oops` / `Unable to handle kernel paging request` | 内核 VPSS 驱动 bug，遇到立即 kill app + `adb reboot`，不要继续排查。预防：确保同一时刻只有一个进程用相机。 |
| RTSP / OSD 上看不到框，但坐标看着没问题 | 先怀疑坐标单位，不是画图逻辑：OSD 只认**归一化 `[0,1]`** 坐标，传像素值会被 clamp 成 1px（肉眼不可见）的框。本 app 内部用像素 xyxy，`OfficialResultSink` 负责按 `frame.w/h` 归一化后再注入——如果自己另外写了注入代码，检查有没有漏做这一步归一化。 |
| WS 收不到数据 / 数据不对 | 确认监听的是 `127.0.0.1:8124`（`manifest.json` 声明的端口），本机连接免 JWT；跨机访问要走 nginx 反代（JWT 门），不能直连。 |
| 落盘目录一直是空的 | 需要真的有虾对满足靠近条件才会触发；先确认 `proximity_k` / `proximity_window` / `proximity_hits` 没被调得过严；也检查 `capture_enabled` 是否为 true、`capture_per_minute`/`capture_per_day` 配额有没有被打满。 |
| 大文件推送很慢或中途断 | 设备如果走 Tailscale（100.x），链路延迟 35-82ms，大文件传输不稳定；优先用局域网同网段直连（<1-4ms）。本包总大小见 `MANIFEST.txt`，正常局域网内几十 MB 级别几秒可传完。 |
| adb shell 里执行复杂命令报 `syntax error unexpected "("` | busybox `sh` 不支持复杂引号嵌套。把命令写成脚本文件 `adb push` 上去再 `adb shell "sh script.sh"` 执行，不要在一行 `adb shell "sh -c \"...$(...)...\""` 里嵌套。 |

---

## 5. 已知限制

1. **叠压场景检测框分裂**：`harass`（一只骑在另一只背上）是检测器最难的构图，容易把两只合成一框或切成两框。合成一框时该对根本进不了"靠近触发"这一级；这类样本只能靠落盘回收后重训检测器解决，不是调参能解决的。v0.1.2 的 `det_v2_n` 改善了虚焦场景下的整缸合并问题（15% 失焦模糊增广），但**严重虚焦下贴近多只仍可能并框**，治本办法是调整镜头对焦，不是模型或调参能完全解决的。
2. **行为分类器是小样本基线，`fight` 类样本少**：top1 准确率 0.788 来自小样本混合域验证集，不是现场验收数字。`fight` / `harass` 容易混淆，侧拍透视重叠也容易被误判成 `harass`。**当前建议把 `fight` + `harass` 合并当作"需要关注"的报警看待，不单独依赖标签区分严重程度**，直到有现场数据重训。
3. **性别只投一次**：`sex_vote_frames`（默认 10）帧后 settle，之后不再更新。若一条 track 前 10 帧恰好都是背对镜头，这只虾整段都会是 `unknown`（或错判）。track 断掉重新生成新 id 会重新投票。`sex_min_conf` 默认 0.65，可调，侧视角下建议保持较高阈值、宁可判 `unknown`。
4. **rknn 产物未经过真机验证**：本包的 4 个 int8 模型（含新增 `behavior_temporal`）是在开发机上转换生成，转换完成时目标设备离线，从未做过设备端 `load_rknn`/`init_runtime` 验证。**这是本文档第 2.2 步存在的原因，不可跳过**。`behavior_temporal` 的 448² 输入单帧时延同样未在真机测过，见 §0.1。
5. **落盘的"整帧"不是原始分辨率**：整帧是按 `capture_full_frame_px`（默认 1280）取的全 FOV 方图，边缘可能有灰边填充，不是相机原生分辨率。
6. **fight / harass 细类仍会互混，8 帧时序也不解决这一点**：`behavior_temporal` 的 0.95/0.90 是"异常（fight+harass 合并）vs none"这一二分类口径下的序列级指标，不是 fight 与 harass 两个细类互相区分的准确率。侧拍透视重叠等场景下 fight 与 harass 仍容易被互判。报警口径与第 2 条一致：**把 fight + harass 当作合并的"异常/需要关注"事件看待，不单独依赖标签区分严重程度**，`events[kind=behavior].label` 与 `temporal_verdict` 的细类标签仅供参考，不作为报警分级依据。

---

## 6. 回滚

停进程 + 删安装目录即可干净卸载，不留残留（本包不涉及固件/rkipc/appmgr 改动）：

```bash
adb connect <设备IP>:5555
# 找到并停掉进程（不要用 killall，见第 4 节）
adb shell "for p in \$(pgrep -f 'kit.run.*crayfish-fight'); do kill \$p; done"
sleep 3
# 删安装目录
adb shell "rm -rf /userdata/local/apps/crayfish-fight"
# 若走过 appmgr 安装，改用其卸载接口，会连带清理 appmgr 记录的状态：
# POST /api/appMgr/uninstall {"id":"crayfish-fight"}
```

采集落盘目录 `/userdata/crayfish/` 不会被上面的操作删除（业务数据，与安装目录分开），需要清理数据请单独确认后手动删除。
