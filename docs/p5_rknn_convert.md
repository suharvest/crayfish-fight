# P5 RKNN 转换 — 阻塞，未完成

日期：2026-08-24。范围：ONNX → RKNN 转换。**未完成，卡在 wsl2-local 磁盘空间**。已完成的部分：探测转换环境、本地准备好三组校准集。

---

## 1. 结论（先说阻塞点）

`wsl2-local`（100.73.210.80，Tailscale，`fleet status` 确认 online）磁盘 **956G/1007G 已用，仅剩 464M**（`use_pct: 100%`）。这不是本次任务造成的——第一次探测（任务开始时）已是 702M 剩余，本次 push 约 193MB（onnx 50MB + 三份校准集 tgz 共 181MB）后残留仅 464M，且**推送的文件在目标目录里全部消失**（`~/crayfish-rknn-convert/{export,calib/*}` 均为空目录），`fleet push` 报的 "verify: OK md5" 与实际不符——判断是磁盘写满导致落盘/展开阶段静默失败，push 工具的校验环节没覆盖到这一步。

按任务书 STOP 条款：磁盘不足以安全跑转换（build 阶段本身还要写临时文件与产物），且清理磁盘不在本次授权范围内（共享机器，可能删掉别人的产物——`~/` 下有大量他人未清理的模型转换遗留：`matcha-*`、`moss-*`、`hailo_ai_sw_suite`、`jetson-orin-sim` 等），**在此停止，未执行任何转换**。

---

## 2. 已探测到的环境（供下一步复用）

### 2.1 没有现成 Docker rknn 镜像/容器
`docker images` / `docker ps -a` 全量输出里没有任何 rknn 相关镜像或容器（现有镜像是 hailo/jetson/cross-rs/mysql/redis 等，与本任务无关）。**未拉取新镜像**（遵守约束）。

### 2.2 有能用的原生 venv：`~/matcha-data/rknn-venv`
- `rknn-toolkit2==2.3.0`（不是 2.3.2，但同属 2.3.x 系列；设备端 `librknnrt 2.3.2`，按 model-onboarding.md §0 的"minor 版本一致"要求，2.3.0 与 2.3.2 是否兼容**需核实**——转换本身大概率能跑，但如果 §9 提到的"版本不匹配导致 load 失败"命中，需要在真正有磁盘空间时换 2.3.2）
- `torch==2.4.0`、`numpy==1.26.4`
- `from rknn.api import RKNN` 在此 venv 下 import 成功（`OK venv ?`，`__version__` 属性为空但导入无异常）

### 2.3 用户全局 `.local` site-packages 里也有 rknn-toolkit2 2.3.2，但**当前环境损坏**
```
pip3 show rknn-toolkit2 → Version: 2.3.2
python3 -c "from rknn.api import RKNN"
  ImportError: /home/harve/.local/lib/python3.12/site-packages/torch/lib/libtorch_cuda.so:
  undefined symbol: ncclCommWindowDeregister
```
torch 与 CUDA/NCCL 版本不匹配（Python 3.12.3, WSL2, x86_64）。修复需要重装 torch，**磁盘空间不够，没有尝试**。

**结论**：转换应该走 `~/matcha-data/rknn-venv`（2.3.0，能 import），不是 docker，也不是全局 `.local` 环境。

---

## 3. 已在 Mac 本地完成：三组校准集（seed=0，可复用）

按任务书 §输入 从各自源目录随机抽样，已验证张数：

| 校准集 | 源 | 张数 | 打包大小 |
|---|---|---|---|
| det（检测） | `data/raw/site_1080/*.jpg`（2022 张池） | 300 | 141M（tgz 147MB） |
| sex（性别） | `data/transfer/cls_sex.tgz` 内 `sex/train/{male,female}/*.jpg`（10310 张池，含类名前缀防重名） | 300 | 12M（tgz 11.3MB） |
| behavior（行为） | `data/cls_behavior_v2/behavior_v3/train/{fight,harass,none}/*.jpg`（715 张池，三类合并，含类名前缀） | 300 | 30M（tgz 29.8MB） |

抽样代码：Python `random.seed(0)` + `random.sample`，一次性脚本（未入库，在 scratchpad）。tgz 现在只在 Mac 本地 scratchpad：
```
/private/tmp/claude-501/-Users-harvest-project/fd116020-9987-418f-ac93-a5023290712f/scratchpad/
  calib_det_300.tgz calib_sex_300.tgz calib_behavior_300.tgz
  onnx_push/{det_v1_n,det_v1_s,sex_cls,behavior_cls}.onnx + convert.py
```
**这些 scratchpad 文件是临时目录，会话结束可能被清理**——下一次跑转换前建议重新抽样或让执行体确认 scratchpad 仍在，避免误用一份可能已消失的文件。

推送验证：`fleet push wsl2-local` 三次全部报告 "verify: OK"，但目标目录事后核查为空（磁盘写满导致的静默失败，见 §1）。**没有任何文件成功落在 wsl2-local 上**，`~/crayfish-rknn-convert/` 目录结构本身仍在（export/calib/det/sex/behavior/out 均为空）。

---

## 4. 未执行的步骤（阻塞后中止）

- ONNX/校准集实际落盘到 wsl2-local
- `convert.py` 转换（det_v1_n/s 用 `--yolo-head detect --quant int8 --dataset-dir <det校准> --dataset-count 300`；sex_cls/behavior_cls 用 `--yolo-head none --quant int8` + 各自校准集；mean/std 用 convert.py 默认 `0/255`，即归一化烘进 rknn，设备端喂 raw uint8——与 `apps/crayfish-fight/tools/convert_rknn.sh` 注释一致，本次未改動任何 mean/std）
- 产物拉回 Mac `/Users/harvest/project/crayfish-fight/export/rknn/`
- 真机验证（`recamera-pro-test`，100.158.145.29）——**完全没有触碰**，包括没有 ping/SSH，因为上游转换没有产物可推

---

## 5. 建议的下一步（不在本次授权范围内，留给下一位执行体/用户决策）

1. **磁盘**：需要用户判断 wsl2-local 上哪些遗留产物（`matcha-*` 系列、`moss-*`、`hailo_ai_sw_suite_2025-04:1` 34.5GB 镜像等）可以清理，腾出至少 1-2GB（ONNX+校准集 ~250MB + rknn build 临时文件 + int8/fp16 两套产物）。不建议本次执行体代为清理——高价值遗留数据多，误删风险大。
2. 腾出空间后，直接复用 `~/matcha-data/rknn-venv/bin/python3` 跑 `convert.py`（不需要 Docker，因为 WSL2 本身就是 x86_64 Linux），如果 2.3.0 vs 2.3.2 在真机 `device_verify.py` 那步暴露版本不匹配，再考虑修复全局 `.local` 环境里损坏的 torch，或换用 2.3.0 对应的 librknnrt（如果设备允许降级，一般不建议）。
3. 校准集可直接复用 §3 的 seed=0 抽样（如 scratchpad 已被清理，重新用同一段代码 + seed=0 可复现同一批文件名）。

---

---

# 追加：wsl 清理与转换（2026-08-24）

## 结论

磁盘清理完成，转换完成（8/8 产物），**真机验证未执行**（`recamera-pro-test` 100.158.145.29 离线，`fleet status` 与直接 ping 均确认）。

## 1. 磁盘清理

按任务书边界，a/b 两步已把可用空间从 464M 拉到 **43G**（远超 8G 停止阈值），未触碰 c（`~/.cache`）、未触碰用户遗留产物（`matcha-*`/`moss-*`）。

- `docker builder prune -f`：回收 40.74MB build cache
- `docker image prune -f`：dangling 镜像 0 回收
- `docker rmi hailo_ai_sw_suite_2025-04:1`（34.5GB，无容器引用，直接删）
- `jetson-orin-sim:r36.4-trt10.3`（14.1GB）：有一个 exited 容器 `jetson-orin-sim`（2 个月前退出），先 `docker rm` 再 `docker rmi`
- df：464M → 502M（builder/image prune 后）→ **46G**（删两个大镜像后）→ 转换过程中降到 **43G**（venv+torch+onnx 依赖约 3G）

无 running 容器被触碰；c/d 步未执行（空间已达标，未清理 `~/.cache` 或列 matcha/moss 清单）。

## 2. 转换环境

原计划 `~/crayfish-rknn/` 下 uv 建 python3.10 venv 装 rknn-toolkit2==2.3.2——**成功**，不需要回退到 2.3.0。

踩坑与修复（均已解决，供复用）：

1. **`~/.config/uv/uv.toml` 里有 `extra-index-url = ["https://pypi.org/simple"]`**，而 wsl2-local 的 Clash 代理（127.0.0.1:7890）当时不可达（`curl -x http://127.0.0.1:7890` → Connection refused），导致任何 tuna 镜像上"resolve 时机不对"的包（如 rknn-toolkit2 本身、numpy 具体版本）都会尝试穿透到 pypi.org 直接连接失败。修复：`uv pip install --no-config --index-url https://pypi.tuna.tsinghua.edu.cn/simple ...` 绕开该用户级配置；rknn-toolkit2 wheel 干脆直接从 tuna simple index 页面解析 href 下载后本地 `uv pip install <local .whl>`。
2. **setuptools 84.0.0（uv 默认装的最新版）已移除 `pkg_resources`**（2025-11-30 deprecation 计划提前生效），rknn-toolkit2 2.3.2 内部仍 `import pkg_resources` → 装 `setuptools<81`（落到 80.10.2）解决。
3. **rknn-toolkit2 2.3.2 要求 `onnx>=1.16.1` 但不兼容 onnx 1.22（`AttributeError: module 'onnx' has no attribute 'mapping'`，onnx 1.16+ 已弃用/移除该模块）**，需要显式钉 `onnx==1.16.1`（用 wheel 元数据 Requires-Dist 反查得到下限版本，实测该版本可用）。

验证：`.venv/bin/python -c "from rknn.api import RKNN; import rknn; print('OK', ...)"` → `OK ?`（`__version__` 属性为空是 rknn-toolkit2 本身行为，非异常）。

## 3. 推送与校准集踩坑

- Mac→wsl 用 `rsync -e "ssh -p 22222"` 直连（4 个 onnx + convert.py + 3 个校准集 tgz，共 ~245MB），55MB/s，未走 `fleet transfer`（Mac 不是 fleet 节点间传输，直接 rsync 更简单，且此前 `fleet push` 在磁盘写满时静默丢文件——这次先确保空间再传，传后立即 `ls -la` + `du -sh` 核对每个文件大小与源一致，全部匹配）。
- **踩坑：macOS `tar czf` 打包时带了 AppleDouble 资源叉文件（`._<filename>.jpg`）**，与真实同名 jpg 一一对应，解压后每个校准集从 300 张变成 600 个条目（`._foo.jpg` 对 `ls` 隐藏但 `Path.iterdir()` 不隐藏，被 `convert.py` 的 `build_dataset_file` 一并收入 dataset.txt，量化阶段读到这些"图片"时 `cv2.imread` 失败报 "invalid image"）。修复：`find calib_* -name "._*" -delete`。这是 macOS→Linux 传文件的通用坑，后续如果还要在 Mac 上打包校准集/数据集，应改用 `tar --no-mac-metadata` 或 `COPYFILE_DISABLE=1 tar czf ...` 从源头避免。
- **另一踩坑**：`convert.py --dataset-dir` 传相对路径时，RKNN 内部量化器把 dataset.txt 里的相对图片路径按 **dataset.txt 所在目录**（`out/`）而非运行时 cwd 解析，导致找不到文件（报错路径变成 `out/calib_det/xxx.jpg`）。修复：`--dataset-dir` 一律传绝对路径（`$(pwd)/calib_det`）。这是 convert.py 脚本本身的行为，不是 rknn-toolkit2 的坑，值得记入脚本注释或后续修一下 `build_dataset_file` 使其内部转绝对路径。

## 4. 转换结果（8/8，全部 rv1126b + int8 w8a8 或 fp16）

| 产物 | 大小 | md5（wsl 与 Mac 端一致） |
|---|---|---|
| det_v1_n_int8.rknn | 4,262,289 | 8f76a1d330a6c97aca1968ab9d780e8b |
| det_v1_n_fp16.rknn | 6,678,838 | 5babbff7c6c74fe3b658f059085bb44c |
| det_v1_s_int8.rknn | 11,249,809 | 8eb089cdee8d6c482b96228c48d04d92 |
| det_v1_s_fp16.rknn | 20,529,142 | ff6e528eb6f4420231258bf094dd58f4 |
| sex_cls_int8.rknn | 2,403,646 | baa35e53007de6fb7593c2f5d93d8e3d |
| sex_cls_fp16.rknn | 3,791,601 | 46afff1312edca44997f1478cc23548b |
| behavior_cls_int8.rknn | 2,493,886 | 14898768624a9d66c70fb7717bcf7d01 |
| behavior_cls_fp16.rknn | 3,888,113 | 276d402feae2a3e9415e5ad479ecd0c0 |

det_v1_n/s 用 `--yolo-head detect`（提取 6 路 raw head，与 `apps/crayfish-fight/tools/convert_rknn.sh` 约定一致）+ `--dataset-dir calib_det`；sex_cls/behavior_cls 用 `--yolo-head none` 各自校准集；mean/std 全部用脚本默认 `0/255`（归一化烘进 rknn，设备端喂 raw uint8），未改动。产物已拉回 `/Users/harvest/project/crayfish-fight/export/rknn/`，md5 与 wsl 端一致（见上表）。

## 5. 真机验证：未执行

`~/.rpty/bin/fleet status --json recamera-pro-test` → `"online": false`；`ping -c 2 100.158.145.29` → 100% packet loss。按任务书"不在线跳过并注明"，本次**没有**做 push/`device_verify.py`/`adb connect` 等任何真机操作。产物的功能正确性（能否在真机 `librknnrt 2.3.2` 上 load/init_runtime）**未验证**，下一步设备上线后需要单独跑一次 §8 gotchas 流程补上。

---

# EVIDENCE

## §1 docker 探测（全量，无 grep 过滤）
```
$ fleet exec wsl2-local -- docker images
IMAGE                                                         ID             DISK USAGE   CONTENT SIZE   EXTRA
arm64v8/ubuntu:22.04                                          8760bd110657        109MB         29.6MB
cross-custom-gmgr:aarch64-unknown-linux-gnu-5bc09-pre-build   42ee162946ba       3.04GB          780MB
ghcr.io/cross-rs/aarch64-unknown-linux-gnu:0.2.5              7f8308a8734d       1.74GB          406MB
ghcr.io/cross-rs/aarch64-unknown-linux-gnu:main               86fb5b55fbad       2.97GB          756MB
ghcr.nju.edu.cn/cross-rs/aarch64-unknown-linux-gnu:0.2.5      7f8308a8734d       1.74GB          406MB
ghcr.nju.edu.cn/cross-rs/aarch64-unknown-linux-gnu:main       86fb5b55fbad       2.97GB          756MB
hailo_ai_sw_suite_2025-04:1                                   0a889f96e27f       34.5GB         17.1GB
jetson-orin-sim:r36.4-trt10.3                                 79ebcf06747c       14.1GB         5.02GB   U
multiarch/qemu-user-static:latest                             fe60359c92e8        384MB         78.8MB
mysql:8.0                                                     64756cc92f70       1.08GB          247MB   U
nvcr.io/nvidia/tensorrt:24.12-py3                             611db29a3f61       14.8GB         5.51GB
redis:7-alpine                                                8b81dd37ff02       61.2MB         17.7MB   U

$ fleet exec wsl2-local -- docker ps -a
CONTAINER ID   IMAGE                           STATUS                      NAMES
b6a9bf84be45   jetson-orin-sim:r36.4-trt10.3   Exited (255) 2 months ago   jetson-orin-sim
3c0381d8343c   redis:7-alpine                  Exited (255) 4 months ago   smartbin-redis
7058ed9a442a   mysql:8.0                       Exited (255) 4 months ago   smartbin-mysql
```
无 rknn 相关镜像/容器。

## §2 原生 rknn-toolkit2（`.local`，损坏）
```
$ pip3 show rknn-toolkit2
Name: rknn-toolkit2
Version: 2.3.2
Location: /home/harve/.local/lib/python3.12/site-packages

$ python3 -c "from rknn.api import RKNN"
ImportError: /home/harve/.local/lib/python3.12/site-packages/torch/lib/libtorch_cuda.so:
undefined symbol: ncclCommWindowDeregister
```

## §3 可用 venv（`~/matcha-data/rknn-venv`）
```
$ ~/matcha-data/rknn-venv/bin/python3 -c "from rknn.api import RKNN; import rknn; print('OK venv', rknn.__version__)"
OK venv ?

$ ~/matcha-data/rknn-venv/bin/pip freeze | grep -Ei 'rknn|torch|numpy'
numpy==1.26.4
rknn-toolkit2==2.3.0
torch==2.4.0
```

## §4 磁盘（阻塞证据，两次采样）
```
# 任务开始时（探测阶段）
$ fleet exec wsl2-local -- df -h ~
/dev/sdc       1007G  955G  702M 100% /

# push 193MB 后（fleet status --json wsl2-local）
{
  "disk": {"total": "1007G", "used": "956G", "avail": "464M", "use_pct": "100%"}
}
```

## §5 push "成功" 但目标为空（fleet push 校验失效的证据）
```
$ fleet push wsl2-local .../onnx_push/ ~/crayfish-rknn-convert/export/
  stream: 50.3MB compressed
  verify: OK (md5: 514c98738f5d49757a3d1938ae503d8b)

$ fleet push wsl2-local .../calib_det_300.tgz ~/crayfish-rknn-convert/calib_det_300.tgz
  (140.1MB) verify: OK (md5: 764f9909de378df9249d8c1368f8281d)
# ...sex 11.3MB、behavior 29.8MB 同样 verify OK

# 随后核查：
$ fleet exec wsl2-local -- "ls -la ~/crayfish-rknn-convert/export/ ~/crayfish-rknn-convert/calib/det ..."
（全部只有 . 和 .. ，无文件）

$ fleet exec wsl2-local -- "find ~ -maxdepth 2 -iname 'calib_*300.tgz'"
（无输出）
```

## §6 校准集抽样验证（Mac 本地）
```
$ python3 -c "..." # seed(0)
det pool 2022  → det copied 300
behavior pool 715 → behavior copied 300
sex train pool 10310 → sex copied 300

$ du -sh calib/{det,sex,behavior}
141M  calib/det
 12M  calib/sex
 30M  calib/behavior
```

## §7 真机验证
未执行——上游 ONNX/校准集未成功落盘到转换环境，没有可转换、可验证的产物。`recamera-pro-test` (100.158.145.29) 本次**未做任何操作**（没有 ping、没有 SSH）。

---

## §8 清理前后 df/docker df（2026-08-24 追加）

```
# 基线
$ fleet exec wsl2-local -- df -h /
/dev/sdc       1007G  956G  464M 100% /
$ fleet exec wsl2-local -- docker system df
Images          10        3         69.83GB   51.51GB (73%)
Containers      3         0         57.34kB   57.34kB (100%)
Local Volumes   3         3         231.1MB   0B (0%)
Build Cache     57        0         1.297GB   40.74MB

# builder+image prune 后
Total reclaimed (builder): 40.74MB
Total reclaimed (image prune, dangling): 0B
$ df -h / → 1007G  956G  502M 100% /

# 删两个大镜像后
$ docker rmi hailo_ai_sw_suite_2025-04:1
Untagged: hailo_ai_sw_suite_2025-04:1
Deleted: sha256:0a889f96e27faa6349ebc69688552de7ae5b47d4540101770af7edc2a5de5471
$ docker rm jetson-orin-sim && docker rmi jetson-orin-sim:r36.4-trt10.3
jetson-orin-sim
Untagged: jetson-orin-sim:r36.4-trt10.3
Deleted: sha256:79ebcf06747c72b5b0162b750fe96abeae4fd44e76f6ebd6573a6b128622b92a

$ df -h / → 1007G  910G   46G  96% /
$ docker system df
Images          8         2         21.27GB   17.11GB (80%)
Containers      2         0         45.06kB   45.06kB (100%)
Local Volumes   3         2         231.1MB   16.02MB (6%)
Build Cache     45        0         1.256GB   0B
```
被删镜像清单：`hailo_ai_sw_suite_2025-04:1`（34.5GB，无容器引用）、`jetson-orin-sim:r36.4-trt10.3`（14.1GB，先删 exited 容器 `jetson-orin-sim` 再删镜像）。c/d 步（`~/.cache` 清理、matcha/moss 清单）未执行——空间已达 46G，超过 8G 停止阈值。

## §9 rknn-toolkit2 2.3.2 import 验证

```
$ ~/crayfish-rknn/.venv/bin/python -c "from rknn.api import RKNN; import rknn; print('OK', rknn.__version__ if hasattr(rknn,'__version__') else '?')"
OK ?
$ ~/crayfish-rknn/.venv/bin/pip show rknn-toolkit2 onnx setuptools
rknn-toolkit2  2.3.2
onnx           1.16.1   (钉版本，2.3.2 要求 >=1.16.1 但与 1.22 不兼容)
setuptools     80.10.2  (钉 <81，84.x 移除了 pkg_resources)
```

## §10 每模型转换日志尾部（8/8 全部成功）

```
[done] out/det_v1_n_int8.rknn size=4262289 bytes
[done] out/det_v1_s_int8.rknn size=11249809 bytes（日志尾部为 RKNNMemStatisticsPass，export 行在滚动输出中部，用 ls 交叉验证产物存在）
[done] out/sex_cls_int8.rknn（Total Weight Memory Size: 1727.31KB）
[done] out/behavior_cls_int8.rknn（Total Weight Memory Size: 1811.31KB）
[done] out/det_v1_n_fp16.rknn（Total Weight Memory Size: 5242.88KB）
[done] out/det_v1_s_fp16.rknn（Total Weight Memory Size: 18598.9KB）
[done] out/sex_cls_fp16.rknn（Total Weight Memory Size: 3137.12KB）
[done] out/behavior_cls_fp16.rknn（Total Weight Memory Size: 3222.12KB）

$ ls -la ~/crayfish-rknn/push/out/*.rknn
-rw-rw-r-- 1 harve harve  3888113 behavior_cls_fp16.rknn
-rw-rw-r-- 1 harve harve  2493886 behavior_cls_int8.rknn
-rw-rw-r-- 1 harve harve  6678838 det_v1_n_fp16.rknn
-rw-rw-r-- 1 harve harve  4262289 det_v1_n_int8.rknn
-rw-rw-r-- 1 harve harve 20529142 det_v1_s_fp16.rknn
-rw-rw-r-- 1 harve harve 11249809 det_v1_s_int8.rknn
-rw-rw-r-- 1 harve harve  3791601 sex_cls_fp16.rknn
-rw-rw-r-- 1 harve harve  2403646 sex_cls_int8.rknn
```

## §11 md5 清单（wsl 与 Mac 端一致）

```
276d402feae2a3e9415e5ad479ecd0c0  behavior_cls_fp16.rknn
14898768624a9d66c70fb7717bcf7d01  behavior_cls_int8.rknn
5babbff7c6c74fe3b658f059085bb44c  det_v1_n_fp16.rknn
8f76a1d330a6c97aca1968ab9d780e8b  det_v1_n_int8.rknn
ff6e528eb6f4420231258bf094dd58f4  det_v1_s_fp16.rknn
8eb089cdee8d6c482b96228c48d04d92  det_v1_s_int8.rknn
46afff1312edca44997f1478cc23548b  sex_cls_fp16.rknn
baa35e53007de6fb7593c2f5d93d8e3d  sex_cls_int8.rknn
```
（wsl 端 `md5sum` 与 Mac 端 `md5` 逐个比对，8/8 一致）

## §12 真机 device_verify 原始输出

未执行。

```
$ ~/.rpty/bin/fleet status --json recamera-pro-test
[{"name":"recamera-pro-test","host":"100.158.145.29","online":false,"tags":["recamera-pro"],
  "description":"Temporary RV1126B validation target","gateway":null,"wsl_distro":null}]

$ ping -c 2 100.158.145.29
PING 100.158.145.29 (100.158.145.29): 56 data bytes
Request timeout for icmp_seq 0
--- 100.158.145.29 ping statistics ---
2 packets transmitted, 0 packets received, 100.0% packet loss
```
按任务书"不在线跳过并注明"处理，未做 adb connect / push / device_verify.py。

---

## §13 det_v2_n 增量转换（2026-08-25）

复用上轮已建好的 wsl2-local 转换环境（`~/crayfish-rknn/.venv`，rknn-toolkit2==2.3.2），只增量转换新的 `det_v2_n.onnx`（YOLO11n raw-head，6 输出，输入 [1,3,640,640]），不动已有的 det_v1_n/det_v1_s/sex_cls/behavior_cls 产物。

### push 源模型
```
$ fleet push wsl2-local /Users/harvest/project/crayfish-fight/export/det_v2_n.onnx /home/harve/crayfish-rknn/push/det_v2_n.onnx
/Users/harvest/project/crayfish-fight/export/det_v2_n.onnx -> wsl2-local:/home/harve/crayfish-rknn/push/det_v2_n.onnx (9.9MB)
  verify: OK (md5: 25201dd317cec29b9b88a75eb0cec976)
```
注：`fleet push` 目标路径用 `~` 会被误解析成 Mac 本地路径拼接（报 `/Users/harvest/crayfish-rknn/...` 不存在），必须写远端绝对路径 `/home/harve/...`。

### 转换命令（后台跑，避免 fleet exec 长任务 socket 超时）
```bash
cd /home/harve/crayfish-rknn/push && source /home/harve/crayfish-rknn/.venv/bin/activate
nohup python convert.py --onnx det_v2_n.onnx --out out/det_v2_n_int8.rknn \
  --platform rv1126b --yolo-head detect --quant int8 \
  --dataset-dir /home/harve/crayfish-rknn/push/calib_det --dataset-count 300 \
  > int8_log.txt 2>&1 &

nohup python convert.py --onnx det_v2_n.onnx --out out/det_v2_n_fp16.rknn \
  --platform rv1126b --yolo-head detect --quant fp16 \
  > fp16_log.txt 2>&1 &
```
坑：`fleet exec` 对长跑命令（约 2 分钟以上）会报 `Timed out waiting on socket` 并显示设备 unreachable，但设备侧进程实际仍在正常跑（`ps aux` 可见 PID，日志持续写入）——用 `nohup ... & disown` 起后台任务，再轮询 `ps`/日志判断完成，不要被这个假超时误导去重启 WSL。

### yolo-head 解析（两次转换日志一致）
```
[yolo-head] mode=detect input(s)=['images'] -> 6 raw heads:
    .../cv2.0/cv2.0.2/Conv_output_0  [1, 64, 80, 80]
    .../cv2.1/cv2.1.2/Conv_output_0  [1, 64, 40, 40]
    .../cv2.2/cv2.2.2/Conv_output_0  [1, 64, 20, 20]
    .../cv3.0/cv3.0.2/Conv_output_0  [1, 1, 80, 80]
    .../cv3.1/cv3.1.2/Conv_output_0  [1, 1, 40, 40]
    .../cv3.2/cv3.2.2/Conv_output_0  [1, 1, 20, 20]
```

### 转换日志尾部
```
int8: I rknn building done.
[export_rknn] out/det_v2_n_int8.rknn
[done] out/det_v2_n_int8.rknn size=4260817 bytes
（RKNN Total Weight Memory Size: 2862KB）

fp16: I rknn building done.
[export_rknn] out/det_v2_n_fp16.rknn
[done] out/det_v2_n_fp16.rknn size=6678838 bytes
（RKNN Total Weight Memory Size: 5242.88KB）
```

### 产物拉回与 md5 对照（wsl md5sum vs Mac md5，两端一致）
```
574de3a5bdc76521b159c7109f78566f  det_v2_n_int8.rknn  (4,260,817 bytes)
55329884d67cbc82c57b349bf0e601b4  det_v2_n_fp16.rknn  (6,678,838 bytes)
```
落盘：`/Users/harvest/project/crayfish-fight/export/rknn/det_v2_n_int8.rknn`、`det_v2_n_fp16.rknn`，`fleet pull` 自带 verify: OK。

### 既有产物核查（未被覆盖）
```
$ fleet exec wsl2-local -- "ls -la .../out/*.rknn"
det_v1_n_fp16/int8、det_v1_s_fp16/int8、sex_cls_fp16/int8、behavior_cls_fp16/int8
时间戳均为 Aug 24 08:04-08:07（上轮），本轮只新增 det_v2_n_int8.rknn (12:44)、det_v2_n_fp16.rknn (12:47)
```

### 未做
真机（recamera-pro-test）验证未执行——任务范围限定为转换+拉回，未要求本轮验证；calib_det 校准集复用上轮已落盘的 300 张，未重新采样。

---

## §14 behavior_temporal 增量转换（2026-08-25）

复用同一 wsl2-local 转换环境（`~/crayfish-rknn/.venv`，rknn-toolkit2==2.3.2），转换 `behavior_temporal.onnx`（yolo11n-cls，输入 `[1,3,448,448]`，输出 `[1,3]`），不动已有 det_v1/det_v2/sex_cls/behavior_cls 产物。

### push 源模型与校准集
```
$ fleet push wsl2-local .../export/behavior_temporal.onnx /home/harve/crayfish-rknn/push/behavior_temporal.onnx
  (5.9MB) verify: OK (md5: 0142d8b0d245fe54f8286df9a991ac41)
$ fleet push wsl2-local .../export/calib_temporal_300.tgz /home/harve/crayfish-rknn/push/calib_temporal_300.tgz
  (3.3MB) verify: OK (md5: f3e30c13e3871cd713a30fe80f77483e)
```

### 解压校准集 + 清 `._*`
```
$ fleet exec wsl2-local -- "cd .../push && mkdir -p calib_temporal && tar xzf calib_temporal_300.tgz -C calib_temporal && find calib_temporal -name '._*' -delete && find calib_temporal -type f | wc -l"
130
```
校准集是 448² 拼图域图片（非普通照片），共 130 张，按任务要求全量用于校准（`--dataset-count 130`）。

### 转换命令（后台跑）
```bash
cd /home/harve/crayfish-rknn/push && source /home/harve/crayfish-rknn/.venv/bin/activate
nohup python convert.py --onnx behavior_temporal.onnx --out out/behavior_temporal_int8.rknn \
  --platform rv1126b --yolo-head none --quant int8 \
  --dataset-dir /home/harve/crayfish-rknn/push/calib_temporal --dataset-count 130 \
  > int8_temporal_log.txt 2>&1 & disown

nohup python convert.py --onnx behavior_temporal.onnx --out out/behavior_temporal_fp16.rknn \
  --platform rv1126b --yolo-head none --quant fp16 \
  > fp16_temporal_log.txt 2>&1 & disown
```
`--yolo-head none`：分类模型，输入 ONNX 原样转换，不做 YOLO head 拆分。`mean`/`std` 用 convert.py 默认值 `0,0,0` / `255,255,255`，与上轮 sex_cls / behavior_cls 一致（输入按 0-1 归一化直接烘进 RKNN）。两个任务均在约 15-20 秒内完成，未触发 `fleet exec` 假超时。

### 转换日志尾部
```
int8: I rknn building done.
[export_rknn] out/behavior_temporal_int8.rknn
[done] out/behavior_temporal_int8.rknn size=2542142 bytes
（RKNN Total Weight Memory Size: 1830.31KB, Total Internal Memory Size: 2156KB）

fp16: I rknn building done.
[export_rknn] out/behavior_temporal_fp16.rknn
[done] out/behavior_temporal_fp16.rknn size=3942001 bytes
（RKNN Total Weight Memory Size: 3237.62KB, Total Internal Memory Size: 5880KB）
```

### 产物拉回与 md5 对照（wsl md5sum vs Mac md5，两端一致）
```
$ fleet exec wsl2-local -- "md5sum .../out/behavior_temporal_int8.rknn .../out/behavior_temporal_fp16.rknn"
039a2dce21cdb9bd9e344413b43396c1  behavior_temporal_int8.rknn  (2,542,142 bytes)
850726b99ffe14e76bf74a3eb53ded5a  behavior_temporal_fp16.rknn (3,942,001 bytes)

$ md5 /Users/harvest/project/crayfish-fight/export/rknn/behavior_temporal_{int8,fp16}.rknn
MD5 (behavior_temporal_int8.rknn) = 039a2dce21cdb9bd9e344413b43396c1
MD5 (behavior_temporal_fp16.rknn) = 850726b99ffe14e76bf74a3eb53ded5a
```
两端 md5 一致；`fleet pull` 自带 verify: OK。落盘：`/Users/harvest/project/crayfish-fight/export/rknn/behavior_temporal_int8.rknn`、`behavior_temporal_fp16.rknn`。

### 未做
真机（recamera-pro-test）验证未执行——任务范围限定为转换+拉回；未与 sex_cls/behavior_cls（帧级）做精度对比，也未做拼图排列一致性抽样核对。
