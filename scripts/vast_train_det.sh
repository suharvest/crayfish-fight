#!/usr/bin/env bash
# vast.ai 上训练螯虾检测器（YOLO11）。在 Mac 上运行；数据从 spark 直接 rsync 到实例。
# 用法：
#   scripts/vast_train_det.sh search                 # 列出候选 4090 实例
#   scripts/vast_train_det.sh create <offer_id>      # 创建实例（镜像+磁盘）
#   scripts/vast_train_det.sh probe <instance_id>    # 测网络连通性（github/hf/spark）
#   scripts/vast_train_det.sh push <instance_id> <spark_tarball_path>   # 从 spark 推数据到实例
#   scripts/vast_train_det.sh train <instance_id> <data_yaml_rel> [model] [epochs]
#   scripts/vast_train_det.sh pull <instance_id> <remote_run_dir> <local_dir>
#   scripts/vast_train_det.sh destroy <instance_id>
# 依赖：~/.local/bin/vastai 已登录；spark 局域网 192.168.3.42 免密 ssh。
set -euo pipefail
VAST=~/.local/bin/vastai
SPARK=harvest@192.168.3.42
IMAGE="pytorch/pytorch:2.5.1-cuda12.4-cudnn9-devel"
DISK=80

cmd=${1:-}; shift || true
sshinfo() { $VAST ssh-url "$1" 2>/dev/null; }   # ssh://root@host:port
sshcmd() { local url; url=$(sshinfo "$1"); local hp=${url#ssh://root@}; echo "ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 -p ${hp##*:} root@${hp%%:*}"; }

case "$cmd" in
  search)
    $VAST search offers 'gpu_name=RTX_4090 num_gpus=1 reliability>0.98 inet_down>500 inet_up>200 disk_space>80 rentable=true cuda_vers>=12.4' -o 'dph' | head -15 ;;
  create)
    $VAST create instance "$1" --image "$IMAGE" --disk $DISK --ssh --direct \
      --onstart-cmd 'pip install -q uv && uv pip install --system ultralytics==8.3.* && mkdir -p /workspace/data /workspace/runs' ;;
  probe)
    S=$(sshcmd "$1"); $S 'nvidia-smi --query-gpu=name,memory.total --format=csv,noheader; timeout 10 curl -sI https://github.com | head -1; timeout 10 curl -sI https://huggingface.co | head -1; python -c "import ultralytics,torch;print(ultralytics.__version__, torch.cuda.is_available())"' ;;
  push)
    # $2 = spark 上的 tarball 绝对路径；从 spark 直接推到实例（spark 需能出网）
    url=$(sshinfo "$1"); hp=${url#ssh://root@}; H=${hp%%:*}; P=${hp##*:}
    ssh $SPARK "rsync -P -e 'ssh -o StrictHostKeyChecking=no -p $P' $2 root@$H:/workspace/data/ && echo PUSH_OK"
    S=$(sshcmd "$1"); $S "cd /workspace/data && tar xzf $(basename "$2") && ls" ;;
  train)
    S=$(sshcmd "$1"); data=$2; model=${3:-yolo11n.pt}; ep=${4:-80}
    $S "cd /workspace && nohup yolo detect train model=$model data=/workspace/data/$data imgsz=640 epochs=$ep batch=64 device=0 workers=8 project=/workspace/runs name=$(basename $model .pt)_e$ep exist_ok=True > /workspace/runs/train_$(basename $model .pt).log 2>&1 < /dev/null & echo STARTED" ;;
  log)
    S=$(sshcmd "$1"); $S "tail -3 /workspace/runs/*/results.csv 2>/dev/null; tail -2 /workspace/runs/train_*.log" ;;
  pull)
    url=$(sshinfo "$1"); hp=${url#ssh://root@}; H=${hp%%:*}; P=${hp##*:}
    mkdir -p "$3"; rsync -P -e "ssh -o StrictHostKeyChecking=no -p $P" root@$H:"$2"/ "$3"/ ;;
  destroy)
    $VAST destroy instance "$1" ;;
  *) sed -n 2,12p "$0" ;;
esac
