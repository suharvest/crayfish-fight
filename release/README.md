# Release Packages / 发布包索引

<p>
  <a href="../README.md">Project README (EN)</a> · <a href="../README_zh.md">项目说明 (中文)</a> · <a href="DEPLOY.md">Deployment Guide / 部署文档 (v0.1.2)</a>
</p>

This directory contains ready-to-deploy on-device packages for **reCamera Pro (RV1126B, 3 TOPS NPU)** so you can run the trained crayfish detection, sex classification, and fighting/harassment prediction models locally without setting up a training environment.

本目录存放面向 **reCamera Pro（RV1126B，3 TOPS NPU）** 的端侧即用部署包，解压推送到设备即可在本地运行龙虾检测、性别分类与打斗/骚扰行为预测模型。

---

## Recommended Package / 推荐下载

- **`crayfish-fight-v0.1.2-core.tar.gz`** (`7.0 MB`, MD5: `dc56a2e844fc77a3bedde425e6f446c6`)
  - **Contains / 内容**: `det_v2_n` (int8 RKNN), `sex_cls` (int8 RKNN), `behavior_cls` (int8 RKNN), `behavior_temporal` 8-frame collage model (int8 RKNN), on-device `crayfish-fight` app, `install.sh`, `tools/device_verify.py`, and `DEPLOY.md`.
  - **Quick deploy / 快速部署**:
    ```bash
    tar -xzf crayfish-fight-v0.1.2-core.tar.gz
    cd crayfish-fight-v0.1.2
    ./install.sh <DEVICE_IP>
    ```
  - Full prerequisites, model verification (`device_verify.py`), parameter tuning, and troubleshooting: see **[`DEPLOY.md`](DEPLOY.md)**.

---

## Package Inventory / 文件清单

| File | Size | MD5 | Status | Contents |
|---|---|---|---|---|
| `crayfish-fight-v0.1.2-core.tar.gz` | `7.0 MB` | `dc56a2e844fc77a3bedde425e6f446c6` | **Latest (Recommended)** | 4 int8 RKNN models (`det_v2_n` + `sex_cls` + `behavior_cls` + 8-frame `behavior_temporal`) + app + `install.sh` + `device_verify.py` + `DEPLOY.md` |
| `crayfish-fight-v0.1.1-core.tar.gz` | `5.6 MB` | `f7f4f5f97e32e1cb151528f2208e3070` | Superseded | 3 int8 RKNN models (`det_v1_n` + `sex_cls` + `behavior_cls`) + app (no 8-frame temporal model) |
| `crayfish-fight-v0.1.0-core.tar.gz` | `5.6 MB` | `42c8d7e5323c0d9c178b1d8f65d4877f` | Superseded | Initial 3-model int8 release |
| `crayfish-fight-v0.1.0-extras.tar.gz` | `36 MB` | `b07427e1e3f293f0c302a25162a84c13` | Optional / Archive | FP16 backup RKNN models + alternative `yolo11s` detector |
| `crayfish-share-20260826.zip` | `9.2 MB` | `412d9fdf1026efd12b57af44663e7699` | Share bundle | Project docs (`docs/*.md`), sample visuals, and `crayfish-fight-v0.1.2-core.tar.gz` |
| [`DEPLOY.md`](DEPLOY.md) | — | — | **Current (`v0.1.2`)** | Standalone ADB deployment, verification, tuning, and troubleshooting guide (Chinese) |
