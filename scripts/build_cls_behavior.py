#!/usr/bin/env python3
"""Build behavior classification dataset: data/cls/behavior/{train,val}/{fight,harass,none}.

ROI = pairs[].union_box (0-1000) expanded 15%.
fight/harass kept when behavior_conf >= 0.5; none subsampled to ~3x (fight+harass) per split.

Event grouping (no event may straddle train/val):
  site      = session + run of consecutive shots with < 10 s gap
  sideview  = video id
val = all site events of session 170109
    + last quarter (by time) of the fight-bearing events of session 164535
    + the 4 p2b val videos of sideview
"""
import json, math, os, random
from collections import Counter, defaultdict
from PIL import Image

ROOT = os.path.expanduser("~/crayfish-fight")
OUT = os.path.join(ROOT, "data/cls/behavior")
VAL_SESSION = "170109"
FIGHT_TAIL_SESSION = "164535"
SV_VAL = {"BV1VfsHegEpd", "Kj__FSbPM1E", "me09rFLrFBc", "kyppYeIPPdQ"}
CONF_TH = 0.5
EXPAND = 0.15
GAP_S = 10
NONE_RATIO = 3
SEED = 0


def hhmmss(s):
    return int(s[:2]) * 3600 + int(s[2:4]) * 60 + int(s[4:6])


def load(path):
    out = []
    for line in open(path):
        r = json.loads(line)
        if r.get("ok") and r["result"].get("quality") not in ("no_crayfish", "other"):
            out.append(r)
    return out


def crop_save(im, box_px, dst):
    W, H = im.size
    x1, y1, x2, y2 = box_px
    if x2 <= x1 or y2 <= y1:
        return False
    dw, dh = (x2 - x1) * EXPAND / 2, (y2 - y1) * EXPAND / 2
    x1, y1 = max(0, int(x1 - dw)), max(0, int(y1 - dh))
    x2, y2 = min(W, int(x2 + dw)), min(H, int(y2 + dh))
    if x2 - x1 < 16 or y2 - y1 < 16:
        return False
    im.crop((x1, y1, x2, y2)).convert("RGB").save(dst, quality=92)
    return True


def main():
    random.seed(SEED)
    for s in ("train", "val"):
        for c in ("fight", "harass", "none"):
            os.makedirs(f"{OUT}/{s}/{c}", exist_ok=True)

    site = load(os.path.join(ROOT, "runs/vlm/site_full.jsonl"))
    sview = load(os.path.join(ROOT, "runs/vlm/sideview_v6.jsonl"))

    # --- site fight events ---
    # frames are 1 fps and continuous, so "gap > 10 s over all frames" would make each
    # session a single event.  Events are therefore defined over *fight-labelled frames*:
    # a maximal run of fight frames whose consecutive gap is <= GAP_S seconds.
    def meta(r):
        p = os.path.basename(r["image"]).split("_")
        return p[2], hhmmss(p[5])

    fight_frames = defaultdict(list)
    for r in site:
        for pr in r["result"].get("pairs", []):
            if pr.get("behavior") == "fight" and float(pr.get("behavior_conf") or 0) >= CONF_TH:
                s, t = meta(r)
                fight_frames[s].append(t)
                break
    events = defaultdict(list)          # session -> [(t_start, t_end)]
    for s, ts in fight_frames.items():
        ts = sorted(set(ts))
        st = prev = ts[0]
        for t in ts[1:]:
            if t - prev > GAP_S:
                events[s].append((st, prev))
                st = t
            prev = t
        events[s].append((st, prev))
    print("[events] fight events per session:",
          {s: len(v) for s, v in events.items()})
    for s in sorted(events):
        print(f"[events]   {s}: {events[s]}")

    tail = events.get(FIGHT_TAIL_SESSION, [])
    n_tail = math.ceil(len(tail) / 4) if tail else 0
    val_tail = tail[-n_tail:] if n_tail else []
    print(f"[events] {FIGHT_TAIL_SESSION} fight events={len(tail)} -> val tail "
          f"(last {n_tail}): {val_tail}")

    def site_split(img):
        p = os.path.basename(img).split("_")
        s, t = p[2], hhmmss(p[5])
        if s == VAL_SESSION:
            return "val"
        if s == FIGHT_TAIL_SESSION:
            for a, b in val_tail:
                if a - GAP_S <= t <= b + GAP_S:
                    return "val"
        return "train"

    rois = []  # (split, cls, image_rel, union_box, tag)
    for r in site:
        img = r["image"]
        sp = site_split(img)
        for j, pr in enumerate(r["result"].get("pairs", [])):
            b = pr.get("behavior")
            conf = float(pr.get("behavior_conf") or 0)
            if b in ("fight", "harass"):
                if conf < CONF_TH:
                    continue
                cls = b
            else:
                cls = "none"
            rois.append((sp, cls, img, pr.get("union_box"), f"site_{os.path.basename(img).rsplit('.',1)[0]}_{j}"))
    for r in sview:
        img = r["image"]
        stem = os.path.basename(img).rsplit(".", 1)[0]
        sp = "val" if stem.rsplit("_", 1)[0] in SV_VAL else "train"
        for j, pr in enumerate(r["result"].get("pairs", [])):
            b = pr.get("behavior")
            conf = float(pr.get("behavior_conf") or 0)
            if b in ("fight", "harass"):
                if conf < CONF_TH:
                    continue
                cls = b
            else:
                cls = "none"
            rois.append((sp, cls, img, pr.get("union_box"), f"sv_{stem}_{j}"))

    raw = Counter((sp, cls, "site" if t.startswith("site_") else "sideview") for sp, cls, _, _, t in rois)
    print("[raw pairs]", dict(raw))

    # subsample none per split
    keep = []
    for sp in ("train", "val"):
        pos = [x for x in rois if x[0] == sp and x[1] != "none"]
        neg = [x for x in rois if x[0] == sp and x[1] == "none"]
        random.shuffle(neg)
        n = min(len(neg), NONE_RATIO * len(pos))
        print(f"[sample] {sp}: pos={len(pos)} none_pool={len(neg)} none_keep={n}")
        keep += pos + neg[:n]

    stats = Counter()
    for sp, cls, img, ub, tag in keep:
        if not ub or len(ub) != 4:
            stats["no_union_box"] += 1
            continue
        try:
            im = Image.open(os.path.join(ROOT, img))
            W, H = im.size
        except Exception:
            stats["img_fail"] += 1
            continue
        px = (ub[0] / 1000 * W, ub[1] / 1000 * H, ub[2] / 1000 * W, ub[3] / 1000 * H)
        if crop_save(im, px, f"{OUT}/{sp}/{cls}/{tag}.jpg"):
            dom = "site" if tag.startswith("site_") else "sideview"
            stats[f"{sp}/{cls}/{dom}"] += 1
        else:
            stats["bad_box"] += 1
    for k in sorted(stats):
        print(k, stats[k])
    print("=== TOTALS ===")
    for s in ("train", "val"):
        for c in ("fight", "harass", "none"):
            print(f"{s}/{c}: {len(os.listdir(f'{OUT}/{s}/{c}'))}")


if __name__ == "__main__":
    main()
