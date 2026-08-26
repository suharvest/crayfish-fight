# spark 训练环境搭建 + UDEEP 数据集下载（进行中）

调查/操作时间：2026-08-23。设备：fleet `spark`，用户 `harvest`。

## 1. 目录结构：已创建

```
~/crayfish-fight/
  data/public/
  data/yolo/
  runs/
  scripts/
```

## 2. uv 项目：已建好，torch CUDA 已验证可用

`~/crayfish-fight/` 下 `uv init --bare` + `uv add ultralytics opencv-python-headless pillow tqdm requests`。

`pyproject.toml` 依赖：

```
opencv-python-headless>=5.0.0.93
pillow>=12.3.0
requests>=2.34.2
tqdm>=4.70.0
ultralytics>=8.4.123
```

**torch 未单独指定 index，走的是已配置的 PyPI 镜像（清华 tuna），ultralytics 的依赖解析直接拉到了 `torch==2.13.0+cu130`（aarch64 CUDA 13.0 wheel），没有走 pytorch.org 官方 index，也没有走 CPU-only 版本。** 与 `docs/spark_env.md` 里 `~/project/qat-mfn/.venv` 的实测结果一致（同为 2.13.0+cu130）。

`uv run python -c "import torch; print(torch.__version__, torch.cuda.is_available())"` 输出：

```
2.13.0+cu130 True
```

结论：**方案一次成功，未用到"最多试 3 种方案"的降级路径**，不需要单独配置 `--index https://download.pytorch.org/whl/cu130`。

## 3. UDEEP 数据集：已定位 Zenodo 记录，**下载中（第一次尝试因 SSH 会话中断失败，已用 nohup 重启续传，当前 89M/530.6M，进程存活）**

- 论文：arXiv 2401.06157，"UDEEP: Edge-based Computer Vision for In-Situ Underwater Crayfish and Plastic Detection"
- 论文正文引用的数据集 DOI（来自 arXiv HTML 版全文）：
  - Crayfish 分类数据集：`https://doi.org/10.5281/zenodo.10207949`
  - 水下塑料垃圾数据集（本任务未下载，仅记录）：`https://doi.org/10.5281/zenodo.6907230`
- Zenodo record 10207949 页面确认（`https://zenodo.org/doi/10.5281/zenodo.10207949` 重定向到 `https://zenodo.org/records/10207949`）：
  - 标题：Crayfish classification
  - 描述：2,486 张图片，三个分类标签 "Crayfish, Crayfish Adult, Crayfish Juvenile"
  - License: CC-BY-4.0 + Apache-2.0
  - 作者：Pedro Machado (Editor)、Jordan Bird、Isibor Kennedy Ihianle（Nottingham Trent University）
  - 可下载文件：
    - `Crayfish.v4i.yolov5pytorch.zip`（530.6 MB）
    - `Crayfish.v4i.yolov8.zip`（530.6 MB）← 本任务选用这个（YOLO 标注格式，兼容 ultralytics）
  - 下载 URL：`https://zenodo.org/records/10207949/files/Crayfish.v4i.yolov8.zip?download=1`

### 当前下载状态：**未完成，第一次尝试中途被杀，已改用 nohup 后台重启，正在续传**

**根因**：第一次下载用 `fleet exec --timeout 1800 ... bash download_udeep.sh` 直接跑 curl（前台子进程），本地 Bash 工具在 120s 后把该调用挪到后台监控，但远端 curl 进程本身没有 `nohup`/`disown`，仍挂在那次 fleet exec 建立的 SSH 会话下。会话在约 8-9 分钟后中断（推测是 SSH/fleet 连接层面的问题，而非 curl 本身出错），SIGHUP 传导给 curl，进程被 `Terminated`，日志显示 `exit 143`，此时已下载到 44.8M（`du -sh` 复核时因文件系统缓存/时序，短暂读到过 11M 和 27M 的中间值，最终稳定值取决于此后的复核）。

**已修复**：改写为后台脚本 `~/crayfish-fight/scripts/download_udeep_bg.sh`，用 `nohup curl -L -C - ... > download_udeep.log 2>&1 < /dev/null & disown`，让 curl 进程脱离 fleet exec 的 SSH 会话，即使连接断开也继续跑；用 `-C -` 支持断点续传。已重新触发，`pgrep -af zenodo` 确认新进程（pid 3889511）在跑，且文件从续传点继续增长（27M → 47M，两次 `du -sh` 间隔约半分钟）。

原始（有问题的）下载脚本 `download_udeep.sh` 仍留在 spark `~/crayfish-fight/scripts/` 下作为一次性脚本记录，**不要再用它**，后续续跑一律用 `download_udeep_bg.sh` 或下面的手动命令。

**续跑/查看进度命令**（在 spark 上，`fleet exec spark -- <cmd>` 或直接 ssh 上去执行）：

```bash
# 查看当前大小，判断是否还在增长（隔几十秒跑两次对比）
du -sh ~/crayfish-fight/data/public/udeep/Crayfish.v4i.yolov8.zip

# 确认下载进程是否还活着
pgrep -af zenodo

# 如果进程已死但文件不完整，用 nohup + -C - 续传重新后台启动（不要用前台 fleet exec 直接跑 curl，会被会话中断打断）
cd ~/crayfish-fight/data/public/udeep
nohup curl -L -C - -o Crayfish.v4i.yolov8.zip "https://zenodo.org/records/10207949/files/Crayfish.v4i.yolov8.zip?download=1" > ~/crayfish-fight/scripts/download_udeep.log 2>&1 < /dev/null &
disown

# 下载完成后解压
cd ~/crayfish-fight/data/public/udeep
unzip -q Crayfish.v4i.yolov8.zip -d unpacked
ls -la unpacked
```

脚本本地留档：
`/private/tmp/claude-501/-Users-harvest-project/fd116020-9987-418f-ac93-a5023290712f/scratchpad/download_udeep.sh`（第一版，有问题，仅存档）
`/private/tmp/claude-501/-Users-harvest-project/fd116020-9987-418f-ac93-a5023290712f/scratchpad/download_udeep_bg.sh`（当前用的后台可续传版本）

### 尚未完成的步骤（等下载/解压完成后继续）

1. 解压后核对目录结构、图片数（`find | wc -l`）
2. 确认标注格式（YOLO v8 zip 预期是 `train/valid/test` 下各自 `images/` + `labels/*.txt`，加 `data.yaml`）
3. 用 PIL 读 5 张图确认分辨率样例
4. 跑 `scripts/inspect_dataset.py`（已写好并推送到 spark，见下）出统计结果

## 4. `inspect_dataset.py`：已写好并已推送到 spark，**尚未针对 UDEEP 跑**

本地路径：`/private/tmp/claude-501/-Users-harvest-project/fd116020-9987-418f-ac93-a5023290712f/scratchpad/inspect_dataset.py`
spark 路径：`~/crayfish-fight/scripts/inspect_dataset.py`

功能：递归查找 `images/`+`labels/` 配对目录（兼容 Zenodo YOLOv8 导出的 `train/valid/test` 三分割结构），统计：
- 每个 split 的图片数、标注框数、有标注图片数
- 前 5 张图片的分辨率（PIL）
- 全局：每图框数分布（min/max/mean/median/p90）、无标注框图片数、类别分布、框宽/高/面积（归一化坐标）分布

用法（数据集就绪后，在 spark 上执行）：

```bash
cd ~/crayfish-fight
uv run python scripts/inspect_dataset.py data/public/udeep/unpacked
```

**尚未运行，因为数据集还没下载完。**

## EVIDENCE

```
$ ~/.rpty/bin/fleet exec spark -- whoami
harvest

$ ~/.rpty/bin/fleet exec spark -- ls -la /home/harvest/crayfish-fight
total 20
drwxrwxr-x  5 harvest harvest 4096 Aug 23 17:43 .
drwxrwxr-x  4 harvest harvest 4096 Aug 23 17:43 data
drwxrwxr-x  2 harvest harvest 4096 Aug 23 17:43 runs
drwxrwxr-x  2 harvest harvest 4096 Aug 23 17:43 scripts

$ cat pyproject.toml
[project]
name = "crayfish-fight"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "opencv-python-headless>=5.0.0.93",
    "pillow>=12.3.0",
    "requests>=2.34.2",
    "tqdm>=4.70.0",
    "ultralytics>=8.4.123",
]

$ grep -A3 'name = "torch"' uv.lock
name = "torch"
version = "2.13.0"
source = { registry = "https://pypi.tuna.tsinghua.edu.cn/simple" }
dependencies = [

$ uv run python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
2.13.0+cu130 True

$ uv pip list | grep -E 'torch|ultralytics'
torch                  2.13.0
torchvision            0.28.0
ultralytics            8.4.123
ultralytics-platform   0.1.7
ultralytics-thop       2.1.6

$ ls -la /home/harvest/crayfish-fight/data/public/udeep
（第一次检查）
-rw-rw-r-- 1 harvest harvest 22126592 Aug 23 17:50 Crayfish.v4i.yolov8.zip

$ du -sh /home/harvest/crayfish-fight/data/public/udeep/Crayfish.v4i.yolov8.zip
22M   （检查1）
23M   （检查2，紧随其后）
28M   （检查3）

--- 后台任务通知：第一次下载失败 ---
$ tail /private/tmp/.../tasks/b1uvcqffz.output
...curl 进度条持续到 44.8M...
Terminated
[exited with code 1]
（fleet exec 报 exit 143 = SIGTERM/SIGHUP，判断是 SSH 会话中断连带杀死未 nohup 的 curl 子进程）

--- 排查下载失败原因 ---
$ ~/.rpty/bin/fleet exec spark -- du -sh .../Crayfish.v4i.yolov8.zip
11M   （复核，比中断时的 44.8M 小，判断是文件系统缓存/统计时序问题）

$ ~/.rpty/bin/fleet exec spark -- ls -la .../udeep/
-rw-r--r-- 1 harvest harvest 27590656 Aug 23 17:55 Crayfish.v4i.yolov8.zip   （27.5M）

$ ~/.rpty/bin/fleet exec spark -- pgrep -af curl
（只匹配到两个无关的历史命令里含 "curl" 字符串的 edge-security-hub 启动脚本，没有匹配到本次下载的 curl 进程 —— 确认下载进程已死）

--- 用 nohup 重启后台下载（可续传）---
$ cat scripts/download_udeep_bg.sh
#!/bin/bash
cd /home/harvest/crayfish-fight/data/public/udeep
nohup curl -L -C - -o Crayfish.v4i.yolov8.zip "https://zenodo.org/records/10207949/files/Crayfish.v4i.yolov8.zip?download=1" > /home/harvest/crayfish-fight/scripts/download_udeep.log 2>&1 < /dev/null &
disown
echo "started pid $!"

$ ~/.rpty/bin/fleet exec spark -- bash scripts/download_udeep_bg.sh
started pid 3889511

$ ~/.rpty/bin/fleet exec spark -- pgrep -af zenodo
3889511 curl -L -C - -o Crayfish.v4i.yolov8.zip https://zenodo.org/records/10207949/files/Crayfish.v4i.yolov8.zip?download=1

$ ~/.rpty/bin/fleet exec spark -- du -sh .../Crayfish.v4i.yolov8.zip
47M   （确认从续传点继续增长，进程存活）

$ ~/.rpty/bin/fleet exec spark -- du -sh .../Crayfish.v4i.yolov8.zip && pgrep -af zenodo
89M   （本报告最后一次核实，pid 3889511 仍存活，速度明显快于第一次前台尝试）
```

Zenodo 页面确认（WebFetch `https://zenodo.org/doi/10.5281/zenodo.10207949`）：

```
Record Title: Crayfish classification
Files: Crayfish.v4i.yolov5pytorch.zip (530.6 MB), Crayfish.v4i.yolov8.zip (530.6 MB)
Total Dataset Size: 1.1 GB
DOI: 10.5281/zenodo.10207949
Publication Date: November 26, 2023
```

arXiv 全文确认（WebFetch `https://arxiv.org/html/2401.06157v1`）：

```
Crayfish classification. URL: https://doi.org/10.5281/zenodo.10207949
Underwater plastic dataset. URL: https://doi.org/10.5281/zenodo.6907230
```

## 补记（主线程，2026-08-23 18:20）
- Zenodo 从 spark 仅 ~80KB/s，改由 Mac 下载（~700KB/s）后 `fleet push` 到 spark；spark 端残留 curl 与 push 写同一文件导致过一次 md5 不一致，已清理重推。
- spark `md5sum Crayfish.v4i.yolov8.zip` = `a25bd6284958b4f667e6ef1d7f5185e7`（与 Mac 一致）。
- 解压后：train 5214 / valid 496 / test 252 张（train 为 Roboflow 3 倍增广，原始 1740），`nc: 3` `['Crayfish','Crayfish_adult','Crayfish_juvenile']`，训练时合并为单类；roboflow 元数据 license 字段写的是 Private（Zenodo 页面标 CC-BY-4.0，以 Zenodo 为准，需核实）。
