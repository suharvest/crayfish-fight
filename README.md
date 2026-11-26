# crayfish-fight

<p align="center">
  <strong>English</strong> | <a href="README_zh.md">简体中文</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Device-reCamera%20Pro%20(RV1126B)-0078D4" alt="Device: reCamera Pro">
  <img src="https://img.shields.io/badge/Models-YOLO11%20%C2%B7%20RKNN%20int8-10B981" alt="Models: YOLO11 RKNN int8">
  <img src="https://img.shields.io/badge/Release-v0.1.2%20(7.0%20MB)-F59E0B" alt="Release v0.1.2">
  <img src="https://img.shields.io/badge/Code-Apache%202.0-blue" alt="Code License: Apache-2.0">
  <img src="https://img.shields.io/badge/Weights%20%26%20Imagery-CC%20BY--NC%204.0-lightgrey" alt="Weights License: CC BY-NC 4.0">
</p>

**A local crayfish classification and behavior prediction model that runs directly on an edge camera ([reCamera Pro](https://www.seeedstudio.com/)) — detecting each crayfish, identifying its sex, and predicting fighting or harassment events on-device with no cloud server required.**

| On-Device Detection (`0.950 mAP50`) | Sex & Fight Pair Prediction | 8-Frame Motion Input (`0.95 recall`) |
| :---: | :---: | :---: |
| ![On-device crayfish detection](docs/story_assets/09_v2清晰场景检测.jpg) | ![Sex coloring and fight pair box](docs/story_assets/03_VLM标注_性别着色与fight对框.jpg) | ![8-frame ROI collage input](docs/story_assets/06_时序8帧拼图输入.jpg) |

---

## What It Does

Built for side-view aquaculture tanks with redclaw crayfish (*Cherax quadricarinatus*), this project trains lightweight detection and classification models and packages them into a 7.0 MB on-device app:

- **Runs 100% locally on the camera** — All inference runs on the built-in 3 TOPS NPU (Rockchip RV1126B). Raw video never leaves the device; only structured alerts, metadata, and event snapshots are emitted.
- **Direct behavior prediction** — Continuously tracks each crayfish, watches pairs that stay close together, and predicts aggressive interactions (`fight` / `harass`) using both a fast single-frame classifier and an 8-frame motion classifier.
- **Per-animal sex classification** — Identifies `male` / `female` (or `unknown` when uncertain) by voting across the first few frames of each newly tracked crayfish.
- **Ready-to-deploy package + retraining loop** — Ships with pre-converted int8 RKNN models in [`release/`](release/) and automatically saves quota-limited trigger snapshots on-device for future model retraining.

---

## Quick Start (Deploy to reCamera Pro)

Download or clone this repository, extract the latest release package (`v0.1.2`, 7.0 MB, contains all 4 int8 RKNN models + app code + verification script), and push it to your reCamera Pro over ADB:

```bash
tar -xzf release/crayfish-fight-v0.1.2-core.tar.gz
cd crayfish-fight-v0.1.2
./install.sh <DEVICE_IP>
```

Before starting the app, verify that the 4 int8 models load cleanly on your device's `librknnrt`, then start the service:

```bash
adb push tools/device_verify.py /userdata/device_verify.py
adb shell "cd /userdata && /userdata/rknnenv/bin/python3 device_verify.py /userdata/local/apps/crayfish-fight/models/det_v1_n_rawhead_int8.rknn"
adb shell "export PYTHONPATH=/userdata/local:/userdata/sdk/python:\$PYTHONPATH; export LD_LIBRARY_PATH=/oem/usr/lib:\$LD_LIBRARY_PATH; /userdata/rknnenv/bin/python -m kit.run /userdata/local/apps/crayfish-fight"
```

Events stream over WebSocket (`127.0.0.1:8124`), with live OSD boxes on RTSP and trigger snapshots saved to `/userdata/crayfish/`.
For full prerequisites, all 4 model checks, parameter tuning, and troubleshooting, see [`release/DEPLOY.md`](release/DEPLOY.md) and [`release/README.md`](release/README.md).

---

## Trained Models & Results

All four models are trained on YOLO11n backbones and exported to ONNX (`export/`) and int8 RKNN (`export/rknn/`):

| Model | Task | Input | Validation Metric | Notes |
|---|---|---|---|---|
| `det_v2_n` (`yolo11n`) | Crayfish detection | `640×640` | **Site val mAP50 `0.950`** (P `0.914` / R `0.880`) | Selected for `v0.1.2`; 15% defocus blur augmentation fixes merged boxes in blurry scenes |
| `sex_cls` (`yolo11n-cls`) | Sex classification | `128×128` | **Top-1 `0.820`** | `male` / `female`, with confidence threshold + multi-frame voting outputting `unknown` |
| `behavior_cls` (`yolo11n-cls`) | Fast single-frame screening | `224×224` | Binary anomaly recall `0.675–0.775` / precision `0.816–0.90` | Stage 3 online screening when two crayfish stay close |
| `behavior_temporal` (`yolo11n-cls`) | 8-frame behavior confirmation | `448×448` (2×4 collage) | **Binary anomaly recall `0.95` / precision `0.905`** (`temporal_v3`) | Stage 4 confirmation; merges `fight` + `harass` as abnormal interaction alerts |

- **Latest release bundle**: [`release/crayfish-fight-v0.1.2-core.tar.gz`](release/crayfish-fight-v0.1.2-core.tar.gz) (`7.0 MB`, MD5 `dc56a2e844fc77a3bedde425e6f446c6`, includes all 4 int8 RKNN models + app + `DEPLOY.md`; on-device latency benchmark pending — see [Known Limitations](#known-limitations)).
- Metric sources: [`docs/PLAN.md`](docs/PLAN.md) (§3.0 / §3.0b / §3.3), [`docs/p6_release.md`](docs/p6_release.md) (§7), and the full narrative write-up in [`docs/PROJECT_STORY.md`](docs/PROJECT_STORY.md).

---

## How It Works

Because fighting and harassment happen only occasionally, the app uses a lightweight 4-stage funnel so the small on-device NPU never gets overloaded:

```mermaid
flowchart LR
    A["Camera Frame (1080p)"] --> B["1. Detect<br/>YOLO11n (640²)"]
    B --> C["2. Track & Proximity Trigger<br/>Zero NPU Cost"]
    C --> D["Sex Voting<br/>New Tracks Only (128²)"]
    C --> E["3. Fast Screening<br/>Single-Frame ROI (224²)"]
    E --> F["4. Motion Confirmation<br/>8-Frame Collage (448²)"]
    F --> G["Event State Machine<br/>Alerts + Snapshots Only"]
```

1. **Detect & Track** — Runs `det_v2_n` on every frame and assigns stable `track_id`s.
2. **Proximity Trigger (Zero NPU Cost)** — Only pairs whose centers stay within `k × body length` (or overlap) for `N` frames trigger behavior classification.
3. **Single-Frame Screening** — Crops the pair's union region (+15% margin) and runs `behavior_cls` (`fight` / `harass` / `none`) for fast response.
4. **8-Frame Motion Confirmation** — Stacks 8 consecutive pair crops into a 2×4 grid (`448×448`) and feeds it to a standard 2D `yolo11n-cls` model (`behavior_temporal`). This captures motion without 3D convolutions or unsupported NPU operators, lifting anomaly recall from `0.775` to **`0.95`**.

In parallel, `sex_cls` votes once per new track (`male` / `female` / `unknown`) without affecting behavior triggering.

---

## Repository Structure

| Path | Description |
|---|---|
| [`release/`](release/) | Versioned deployment packages (`v0.1.0` / `v0.1.1` / `v0.1.2`), `DEPLOY.md`, and share bundle |
| [`export/`](export/) | Exported ONNX models (`export/*.onnx`), RKNN int8/fp16 binaries (`export/rknn/`), and `export_summary.json` |
| [`runs/`](runs/) | Training outputs and metrics for each model version (Ultralytics layout) |
| [`scripts/`](scripts/) | Dataset assembly, training, and 8-frame temporal collage scripts |
| [`docs/`](docs/) | Architecture plan (`PLAN.md`), 4-day project story (`PROJECT_STORY.md`), phase reports (`p1`–`p12`), and visual assets |
| `data/samples/` | Reference tank imagery |
| `data/labels/` | Versioned JSONL/JSON annotations (`site`, `sideview`, `gold19`, event segments) |
| [`DATA.md`](DATA.md) | Public dataset sources and attribution list (raw public datasets are not redistributed in git) |

<details>
<summary><strong>Documentation Reading Order (docs/)</strong></summary>

1. **[`docs/PLAN.md`](docs/PLAN.md)** — Master plan: system architecture, data flywheel, phased milestones, training results (§3.0 / §3.0b / §3.3), and labeling criteria (§3.2). Read alongside **[`docs/PROJECT_STORY.md`](docs/PROJECT_STORY.md)** for the chronological engineering retrospective.
2. `docs/p1_spark_setup.md` — Training workstation setup & UDEEP dataset download
3. `docs/p1_roboflow_download.md` — Roboflow public datasets (`aquatest` / `kmpgg`)
4. `docs/p1b_dedup_vlm.md` — Deduplication, VLM spot-checks, and prompt iteration
5. `docs/p1c_v0_train.md` — `v0` detector trained on public data only (domain-gap baseline)
6. `docs/p2a_sideview_frames.md` — Side-view public fighting video frame extraction & VLM pre-labeling
7. `docs/p2b_v05_train.md` — `v0.5` dataset assembly and training
8. `docs/p3a_site_labeling.md` — On-site side-view data preparation and VLM pre-labeling
9. `docs/p3b_cls_train.md` — Detector `v1`, sex classifier, and behavior classifier dataset builds
10. `docs/p4_app_impl.md` — On-device app implementation (reCamera Pro kit app)
11. `docs/p5_rknn_convert.md` — ONNX to RKNN int8 conversion notes
12. `docs/p6_release.md` — Release packaging (`v0.1.0` → `v0.1.1` → `v0.1.2`) and verification evidence
13. `docs/p7_batch2_labeling.md` — Second on-site batch VLM labeling analysis
14. `docs/p9_box_audit.md` — Ground-truth bounding box quality audit
15. `docs/p10_det_v2.md` — Detector `v2` (bad-box cleanup + site re-labeling + batch 2 + defocus blur)
16. `docs/p11_temporal_app.md` — Integrating the 8-frame temporal classifier into the device app
17. `docs/p12_folder_tidy.md` — Repository cleanup notes

Additional references: `docs/label_audit.md` (manual audit of 213 positive behavior samples), `docs/RESOURCES.md` (data/model inventory), `docs/dataset_survey.md`, `docs/video_sources.md`.

</details>

---

## Reproducing the Training Pipeline

1. **Obtain datasets**: Download public datasets listed in [`DATA.md`](DATA.md) (see `docs/p1_roboflow_download.md` and `docs/p1b_dedup_vlm.md` for deduplication).
2. **Assemble training sets**: Build detection data with `scripts/build_v1_det.py` and classification data with `scripts/build_cls_sex.py` / `scripts/build_cls_behavior.py`.
3. **Train models**: Run detection and classification training (`scripts/vast_train_det.sh`, see `docs/p10_det_v2.md` and `docs/p3b_cls_train.md`).
4. **Build temporal model**: Generate 8-frame ROI collages with `scripts/temporal_proto.py` (see `docs/PLAN.md` §3.3).
5. **Export & convert**: Export weights to ONNX (`export/`) and convert to RKNN int8 (`export/rknn/`, see `docs/p5_rknn_convert.md`).
6. **Package**: Bundle models and app code into a deployment archive (see `docs/p6_release.md`).

> Note: Annotations previously in `data/` root (`site_batch2*.jsonl`, `site_full*.jsonl`, `sideview_v6.jsonl`, `gold19_*.jsonl`, `*_events.json`) were consolidated into `data/labels/`. Historical reports under `docs/` keep their original relative paths.

---

## Known Limitations

1. **On-device 448² latency not yet benchmarked**: `behavior_temporal` uses a `448×448` input with `temporal_budget=1` (constant max 1 inference/frame), but real-device per-frame latency on reCamera Pro still needs to be measured on live video (`docs/p6_release.md`).
2. **Limited distinct `fight` events**: Training data contains ~7–10 independent `fight` events; more diverse on-site combat footage is needed to improve generalization.
3. **`fight` vs. `harass` fine-grained overlap**: The temporal model achieves `0.95` recall / `0.905` precision for combined abnormal interaction (`fight ∪ harass` vs. `none`), but `fight` and `harass` still mix with each other. Production alerts should treat them as a unified abnormal-behavior alert until more site data is collected.

---

## License & Attribution

- **Code & Documentation**: Licensed under [Apache-2.0](LICENSE).
- **Model Weights & On-Site Imagery** (`runs/`, `export/`, `release/`, `data/samples/`, `data/labels/`, `docs/story_assets/`): Provided under **CC BY-NC 4.0** (Attribution-NonCommercial); see [`NOTICE-WEIGHTS.md`](NOTICE-WEIGHTS.md) for commercial licensing inquiries and [`DATA.md`](DATA.md) for public dataset attributions.
