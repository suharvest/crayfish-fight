#!/usr/bin/env python3
"""Build sex classification dataset: data/cls/sex/{train,val}/{male,female,unknown}.

Sources
  site      runs/vlm/site_full.jsonl   (crop per crayfish[], box 0-1000, 10% expand)
  sideview  runs/vlm/sideview_v6.jsonl (same schema)
  aquatest  data/yolo/aquatest_body    (human GT, sex from filename)

val: site session 170109 | sideview p2b val videos | aquatest random 15% (seed 0)
sex_conf < 0.6 or sex == unknown  ->  class "unknown"
"""
import json, os, random
from collections import Counter, defaultdict
from PIL import Image

ROOT = os.path.expanduser("~/crayfish-fight")
OUT = os.path.join(ROOT, "data/cls/sex")
VAL_SESSION = "170109"
SV_VAL = {"BV1VfsHegEpd", "Kj__FSbPM1E", "me09rFLrFBc", "kyppYeIPPdQ"}
CONF_TH = 0.6
EXPAND = 0.10
SEED = 0
stats = defaultdict(Counter)


def crop_save(im, box_px, dst, expand=EXPAND):
    W, H = im.size
    x1, y1, x2, y2 = box_px
    if x2 <= x1 or y2 <= y1:
        return False
    dw, dh = (x2 - x1) * expand / 2, (y2 - y1) * expand / 2
    x1, y1 = max(0, int(x1 - dw)), max(0, int(y1 - dh))
    x2, y2 = min(W, int(x2 + dw)), min(H, int(y2 + dh))
    if x2 - x1 < 8 or y2 - y1 < 8:
        return False
    im.crop((x1, y1, x2, y2)).convert("RGB").save(dst, quality=92)
    return True


def sv_video(name):
    return name.rsplit("_", 1)[0]


def do_jsonl(path, domain):
    for line in open(path):
        rec = json.loads(line)
        if not rec.get("ok"):
            continue
        res = rec["result"]
        if res.get("quality") in ("no_crayfish", "other"):
            continue
        rel = rec["image"]
        name = os.path.basename(rel)
        stem = name.rsplit(".", 1)[0]
        if domain == "site":
            split = "val" if name.split("_")[2] == VAL_SESSION else "train"
        else:
            split = "val" if sv_video(stem) in SV_VAL else "train"
        cray = res.get("crayfish", [])
        if not cray:
            continue
        try:
            im = Image.open(os.path.join(ROOT, rel))
            W, H = im.size
        except Exception:
            stats[domain]["img_fail"] += 1
            continue
        for i, c in enumerate(cray):
            box = c.get("box")
            if not box or len(box) != 4:
                stats[domain]["bad_box"] += 1
                continue
            sex, conf = c.get("sex", "unknown"), float(c.get("sex_conf") or 0)
            cls = sex if (sex in ("male", "female") and conf >= CONF_TH) else "unknown"
            b = [float(v) / 1000.0 for v in box]
            px = (b[0] * W, b[1] * H, b[2] * W, b[3] * H)
            dst = f"{OUT}/{split}/{cls}/{domain}_{stem}_{i}.jpg"
            if crop_save(im, px, dst):
                stats[f"{domain}/{split}"][cls] += 1
            else:
                stats[domain]["bad_box"] += 1


def do_aquatest():
    random.seed(SEED)
    d = os.path.join(ROOT, "data/yolo/aquatest_body")
    names = sorted(os.listdir(f"{d}/images"))
    for name in names:
        stem = name.rsplit(".", 1)[0]
        cls = "female" if "female" in name.lower() else "male"
        split = "val" if random.random() < 0.15 else "train"
        lp = f"{d}/labels/{stem}.txt"
        if not os.path.exists(lp):
            continue
        try:
            im = Image.open(f"{d}/images/{name}")
            W, H = im.size
        except Exception:
            continue
        for i, ln in enumerate(open(lp).read().split("\n")):
            p = ln.split()
            if len(p) < 5:
                continue
            cx, cy, w, h = [float(x) for x in p[1:5]]
            px = ((cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H)
            if crop_save(im, px, f"{OUT}/{split}/{cls}/aquatest_{stem}_{i}.jpg"):
                stats[f"aquatest/{split}"][cls] += 1


def main():
    for s in ("train", "val"):
        for c in ("male", "female", "unknown"):
            os.makedirs(f"{OUT}/{s}/{c}", exist_ok=True)
    do_jsonl(os.path.join(ROOT, "runs/vlm/site_full.jsonl"), "site")
    do_jsonl(os.path.join(ROOT, "runs/vlm/sideview_v6.jsonl"), "sideview")
    do_aquatest()
    for k in sorted(stats):
        print(k, dict(stats[k]))
    print("=== TOTALS ===")
    for s in ("train", "val"):
        tot = 0
        for c in ("male", "female", "unknown"):
            n = len(os.listdir(f"{OUT}/{s}/{c}"))
            tot += n
            print(f"{s}/{c}: {n}")
        print(f"{s} total: {tot}")


if __name__ == "__main__":
    main()
