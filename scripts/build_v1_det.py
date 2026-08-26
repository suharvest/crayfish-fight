#!/usr/bin/env python3
"""Build det dataset v1 = site (VLM v7 boxes) + stratified external subset from v05.

val = site session 170109 (whole) + all of v05 val.
train = other 3 site sessions + sideview(all v05 train) + even fill from aquatest/kmpgg/udeep
        (external train total <= 2 x site train) + all 713 background negatives.
"""
import json, os, random, shutil, sys
from collections import Counter, defaultdict

ROOT = os.path.expanduser("~/crayfish-fight")
OUT = os.path.join(ROOT, "data/yolo/v1")
SITE_JSONL = os.path.join(ROOT, "runs/vlm/site_full.jsonl")
V05 = os.path.join(ROOT, "data/yolo/v05")
VAL_SESSION = "170109"
SEED = 0


def src_of(name):
    if name.startswith("neg_"):
        return "neg"
    if name.startswith("sv_"):
        return "sideview"
    if name.startswith("v0_"):
        return "v0_" + name.split("_")[1]
    return "other"


def main():
    random.seed(SEED)
    for split in ("train", "val"):
        for sub in ("images", "labels"):
            os.makedirs(f"{OUT}/{split}/{sub}", exist_ok=True)

    stats = defaultdict(Counter)
    dropped = Counter()

    # ---- site ----
    n_site_train = 0
    for line in open(SITE_JSONL):
        rec = json.loads(line)
        if not rec.get("ok"):
            dropped["parse_fail"] += 1
            continue
        res = rec["result"]
        if res.get("quality") != "ok":
            dropped["quality_" + str(res.get("quality"))] += 1
            continue
        img = os.path.join(ROOT, rec["image"])
        name = os.path.basename(img)
        session = name.split("_")[2]
        split = "val" if session == VAL_SESSION else "train"
        lines = []
        for c in res.get("crayfish", []):
            x1, y1, x2, y2 = [v / 1000.0 for v in c["box"]]
            x1, x2 = sorted((max(0.0, x1), min(1.0, x2)))
            y1, y2 = sorted((max(0.0, y1), min(1.0, y2)))
            w, h = x2 - x1, y2 - y1
            if w <= 0.002 or h <= 0.002:
                dropped["degenerate_box"] += 1
                continue
            lines.append(f"0 {(x1+x2)/2:.6f} {(y1+y2)/2:.6f} {w:.6f} {h:.6f}")
        dst_img = f"{OUT}/{split}/images/site_{name}"
        if not os.path.exists(dst_img):
            os.symlink(img, dst_img)
        open(f"{OUT}/{split}/labels/site_{name.rsplit('.',1)[0]}.txt", "w").write(
            "\n".join(lines) + ("\n" if lines else ""))
        stats[split]["site_" + session] += 1
        stats[split]["_boxes_site"] += len(lines)
        if split == "train":
            n_site_train += 1

    # ---- external from v05 ----
    by_src = defaultdict(list)
    for name in sorted(os.listdir(f"{V05}/train/images")):
        by_src[src_of(name)].append(name)

    quota = 2 * n_site_train
    chosen = []
    sv = by_src["sideview"]
    chosen += sv
    remain = max(0, quota - len(sv))
    pools = {k: sorted(v) for k, v in by_src.items() if k.startswith("v0_")}
    for v in pools.values():
        random.shuffle(v)
    # even fill round-robin
    picked = {k: 0 for k in pools}
    while remain > 0 and any(picked[k] < len(pools[k]) for k in pools):
        for k in sorted(pools):
            if remain <= 0:
                break
            if picked[k] < len(pools[k]):
                chosen.append(pools[k][picked[k]])
                picked[k] += 1
                remain -= 1
    chosen += by_src["neg"]  # all backgrounds

    for name in chosen:
        stem = name.rsplit(".", 1)[0]
        src = f"{V05}/train/images/{name}"
        dst = f"{OUT}/train/images/{name}"
        if not os.path.exists(dst):
            os.symlink(os.path.realpath(src), dst)
        shutil.copyfile(f"{V05}/train/labels/{stem}.txt", f"{OUT}/train/labels/{stem}.txt")
        stats["train"][src_of(name)] += 1

    for name in sorted(os.listdir(f"{V05}/val/images")):
        stem = name.rsplit(".", 1)[0]
        dst = f"{OUT}/val/images/{name}"
        if not os.path.exists(dst):
            os.symlink(os.path.realpath(f"{V05}/val/images/{name}"), dst)
        shutil.copyfile(f"{V05}/val/labels/{stem}.txt", f"{OUT}/val/labels/{stem}.txt")
        stats["val"][src_of(name)] += 1

    open(f"{OUT}/data.yaml", "w").write(
        "train: train/images\nval: val/images\nnc: 1\nnames: ['crayfish']\n")

    print("dropped:", dict(dropped))
    print("site train images:", n_site_train, "external quota:", quota)
    for split in ("train", "val"):
        print(f"== {split} total={len(os.listdir(f'{OUT}/{split}/images'))}")
        for k, v in sorted(stats[split].items()):
            print(f"   {k}: {v}")


if __name__ == "__main__":
    main()
