# spark 设备环境摸底（用于虾图片并发标注 + YOLO 训练）

调查时间：2026-08-23。设备：fleet `spark`（tailscale `100.88.42.74`，ARM64 + NVIDIA GB10，DGX Spark 类机器），只读调查，未改动任何文件、未重启任何服务。

## 1. LLM 服务：已有现成的 Qwen3.5 VL 标注服务，直接能用

- **端点**：`http://spark:8000/v1`（容器 `spark-vllm-annotate`，宿主机 8000 → 容器 8000，OpenAI 兼容 API）
- **模型名**：`Qwen3.5-35B-A3B-FP8`（`curl http://spark:8000/v1/models` 已验证在跑，3 周未重启）
- **是否 VL**：是。模型 config.json 的 `architectures` 为 `Qwen3_5MoeForConditionalGeneration`，且含 `image_token_id`，是视觉-语言模型，请求里可以传 `image_url`（base64 data URL）
- **并发/长度参数**（来自容器启动命令，`docker inspect` 确认，未使用 `--max-num-seqs` / `--tensor-parallel-size`，均为 vLLM 默认值）：
  - `--max-model-len 16384`
  - `--gpu-memory-utilization 0.5`（GB10 128GB 统一内存与 CPU 及其他服务共享，未调高）
  - `--limit-mm-per-prompt` 未设置，默认每请求 1 张图；多图需加 `--limit-mm-per-prompt '{"image": N}'` 重启容器才能生效
- **已有的实测性能记录**（来自 `~/models/DEPLOY_NOTES.md`，268KB 1080p 帧、`max_tokens=2048`、`temperature=0`）：
  - 单请求 ~43.5s（模型走思维链，输出 token 较多）
  - 8 并发：全部 200，总耗时 69.5s（相当于串行 ~348s 的 ~5x 加速），confirmed continuous batching 生效
  - 验证脚本已存在：`/home/harvest/models/test_vllm.sh`（单请求 + 8 并发两段）
- **部署方式**（如果服务没起来，用这个重建，不要现场碰）：
  ```bash
  sudo docker run -d --name spark-vllm-annotate \
    --restart unless-stopped --gpus all --ipc=host -p 8000:8000 \
    -v /home/harvest/models/Qwen3.5-35B-A3B-FP8:/models/Qwen3.5-35B-A3B-FP8:ro \
    vllm/vllm-openai:cu130-nightly \
    --model /models/Qwen3.5-35B-A3B-FP8 \
    --served-model-name Qwen3.5-35B-A3B-FP8 \
    --max-model-len 16384 --gpu-memory-utilization 0.5
  ```
  完整记录见 `/home/harvest/models/DEPLOY_NOTES.md`（含权重下载方式、grounding 提示词模板、bbox 坐标是 0-1000 归一化需除以 1000 再乘图像宽高）。
- 同一台机器上模型目录里还有 `Qwen3.6-35B-A3B-FP8` 和 `Qwen3.6-35B-A3B-NVFP4`（已下载但未见对应运行中的容器/进程，两个对应的 vllm 容器 `spark-vllm-qwen36-fp8`、`spark-vllm-qwen36-nvfp4` 状态是 `Exited (0) 3 周前`，可按需重建）。

## 2. GPU

`nvidia-smi`（GB10，统一内存架构，无独立显存条目，Memory-Usage 显示 `Not Supported` 是正常现象）：

- 驱动 580.159.03，CUDA 13.0
- 当前占用进程：VLLM::EngineCore 59885MiB、ASR worker 3649MiB、TTS worker 7341MiB、另一 python3 进程 5056MiB
- GPU 利用率当前 0%（空闲态，无请求在跑）

**内存是主要瓶颈，不是显存**：系统总内存 124610MB（~122GB 统一内存），`free -m` 快照 used 111317MB / free 仅 4920MB。DEPLOY_NOTES 里记录的部署后水位是 available ~17Gi，但当前 free 只有 ~4.8GB，说明这段时间上面又加了别的服务（ESP-IDF 容器、mysql、frigate 等一堆容器都在跑，见下）。并发跑 vLLM 推理 + YOLO 训练同时进行前，建议先用 `free -h` 现场复核可用内存，不要直接假设有 17GB 余量。

## 3. 磁盘

`df -h` 主分区 `/dev/nvme0n1p2`：3.7T 总量，已用 575G，可用 **3.0T**（17%），空间充足。

`~` 下与本任务相关的现成目录：

- `~/models/`：`Qwen3.5-35B-A3B-FP8`、`Qwen3.6-35B-A3B-FP8`、`Qwen3.6-35B-A3B-NVFP4`、`test_ppe.jpg`、`test_vllm.sh`、`DEPLOY_NOTES.md`
- `~/ppe-data/`：已有一套 YOLO 格式的标注训练目录结构可参考——`dataset_yolo_v4/`（`images/{train,val}`、`labels/{train,val}`、`annotations/*.json`、`data.yaml`）、`dataset_yolo_v2/`、`dataset_yolo_merged/`、`collected_samples/`
- `~/best_ckpt_v4.pth`、`~/ppe_yolox_s_v4.onnx`、`~/yolox_ppe_v4.py`：已有一套 YOLOX（不是 Ultralytics YOLO）训练/导出脚本可参考套路，但目标是 PPE 检测不是虾，模型本身不能直接复用
- `~/datasets/fall-detection/`：另一个项目的数据集，与本任务无关
- **没有** `/data` 目录（不存在），也没有现成的虾/crayfish 相关数据集

## 4. Python 训练环境

- **uv 已装**：`/home/harvest/.local/bin/uv`，版本 0.11.28（aarch64）
- **HF_ENDPOINT 已正确配置**：非登录 shell 下 `echo $HF_ENDPOINT` = `https://hf-mirror.com`（镜像生效，不需要额外配置）
- **没有专门给 ultralytics 建好的 venv**，但：
  - `~/.cache/uv/` 里已经缓存了 `ultralytics`、`ultralytics-thop`、`ultralytics-platform` 的 wheel（`uv add ultralytics` 会走本地缓存，秒装，不用等下载）
  - `find ~ -maxdepth 3 -name pyvenv.cfg` 在 `~` 一层没找到（多数项目 venv 在 `~/project/*/`），扩大到 6 层后找到 9 个已有 venv，其中确认装了 torch 且 CUDA 可用的：
    - `~/project/qat-mfn/.venv`：torch 2.13.0+cu130，`torch.cuda.is_available()` → **True**（已实测）
    - `~/nemotron-asr-v010/source/.venv`：torch 2.13.0（未逐一实测 CUDA 可用性，架构同机应可用）
  - 未发现任何 venv 已装 ultralytics；也**没有**现成的 ultralytics docker 镜像（`docker images` 全列表里无匹配项，已跑的镜像多是 vllm/mysql/frigate/mediamtx/espressif/nvidia pytorch 25.12 底座）
  - `nvcr.io/nvidia/pytorch:25.12-py3` 容器（`spark-builder`）常驻在跑（`sleep infinity`），可作为训练底座容器，但需要确认里面是否已装 ultralytics（未探测，避免进容器改动）

**训练环境结论**：没有现成的"开箱即用"YOLO 训练环境，但基础设施齐全——uv + HF 镜像已配好，torch+CUDA 已在至少一个 venv 里验证可用，ultralytics 的 wheel 已在本地缓存可秒装。建议新建独立 venv（`uv venv` + `uv add ultralytics`），不要复用 `qat-mfn` 等其他项目的 venv。

## EVIDENCE

```
$ curl -s http://127.0.0.1:8000/v1/models
{"object":"list","data":[{"id":"Qwen3.5-35B-A3B-FP8", ... "max_model_len":16384, ...}]}

$ docker inspect spark-vllm-annotate --format "{{.Config.Cmd}}"
[--model /models/Qwen3.5-35B-A3B-FP8 --served-model-name Qwen3.5-35B-A3B-FP8 --max-model-len 16384 --gpu-memory-utilization 0.5]

$ cat /home/harvest/models/*/config.json | head -5   # Qwen3.5-35B-A3B-FP8
"architectures": ["Qwen3_5MoeForConditionalGeneration"],
"image_token_id": 248056,
"model_type": "qwen3_5_moe",

$ nvidia-smi (节选)
| NVIDIA-SMI 580.159.03  Driver Version: 580.159.03  CUDA Version: 13.0 |
|   0  NVIDIA GB10   ... 58C  P0  13W/N/A | Not Supported | 0% Default |
Processes: python3 5056MiB / qwen3_asr_worker 3649MiB / qwen3_tts_streaming_worker 7341MiB / VLLM::EngineCore 59885MiB

$ df -h /
/dev/nvme0n1p2  3.7T  575G  3.0T  17% /

$ fleet status --json (spark 节选)
"memory": {"total_mb": "124610", "used_mb": "111317", "free_mb": "4920"}

$ bash -c 'echo $HF_ENDPOINT'
https://hf-mirror.com

$ which uv && uv --version
/home/harvest/.local/bin/uv
uv 0.11.28 (aarch64-unknown-linux-gnu)

$ /home/harvest/project/qat-mfn/.venv/bin/python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
2.13.0+cu130 True

$ find /home/harvest -maxdepth 6 -iname 'ultralytics*'
/home/harvest/.cache/uv/wheels-v6/index/.../ultralytics
/home/harvest/.cache/uv/wheels-v6/index/.../ultralytics-thop
/home/harvest/.cache/uv/wheels-v6/index/.../ultralytics-platform
（其余为归档项目 archive/projects/2026/ultralytics--... 及 uv 缓存条目，非活跃 venv）

$ ls /home/harvest/ppe-data/dataset_yolo_v4
annotations  data.yaml  images  labels  val2017
```
