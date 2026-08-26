#!/usr/bin/env python3
"""时序行为分类可行性验证（拼帧法，零架构改动）。

思路：行为是运动，单帧分不开 fight/harass/对峙。把同一事件的连续 8 帧 ROI
裁剪拼成 2x4 collage（448x896 -> resize 448²），当作一张图喂 yolo11n-cls。
模型若能利用帧间变化（姿态序列），事件级指标应高于单帧 v5。

用法：
  uv run --no-project --with ultralytics python scripts/temporal_proto.py \
      --jsonl data/site_batch2_v8.jsonl data/site_full_v8.jsonl \
      --frames data/raw/site_batch2_1080 data/raw/site_1080 \
      --out data/cls_behavior_v2/temporal_v1 [--train]

步骤：
 1) 从 jsonl 读每帧 pairs（v8 标签），按 session+shot 连续段聚事件（gap>10 断开）
 2) 事件内滑窗取 8 帧（步长 4；不足 8 帧的事件重复末帧补齐）
 3) 每帧取该事件主对的 union_box（事件内取并集框，保证 ROI 稳定），裁剪+15% margin
 4) 8 帧 resize 224² 拼 2x4 collage -> 448x896 -> pad 成方形存盘
 5) 标签 = 事件行为多数票（fight/harass）；none 序列从无行为时段等量采样
 6) 事件级 train/val 划分（val = 指定 session 的全部事件），yolo11n-cls 训练+评估
"""
import argparse, json, os, re, glob, random, shutil
from collections import defaultdict
from PIL import Image

def load_pairs(jsonl_paths):
    frames = {}
    for jp in jsonl_paths:
        for line in open(jp):
            d = json.loads(line)
            img = os.path.basename(d.get('image', ''))
            r = d.get('result') or {}
            if not isinstance(r, dict):
                continue
            m = re.match(r'recamera_(\d+_\d+)_shot_(\d+)_', img)
            if not m:
                continue
            sess, shot = m.group(1), int(m.group(2))
            labs, boxes = [], []
            for p in (r.get('pairs') or []):
                b = p.get('behavior')
                ub = p.get('union_box')
                if b in ('fight', 'harass') and ub:
                    labs.append(b); boxes.append(ub)
            frames[(sess, shot)] = {'img': img, 'labs': labs, 'boxes': boxes,
                                    'crayfish': r.get('crayfish') or []}
    return frames

def cluster_events(frames, gap=10):
    pos = sorted([k for k, v in frames.items() if v['labs']])
    events, cur = [], []
    for k in pos:
        if cur and (k[0] != cur[-1][0] or k[1] - cur[-1][1] > gap):
            events.append(cur); cur = []
        cur.append(k)
    if cur:
        events.append(cur)
    return events

def event_label(frames, ev):
    votes = [l for k in ev for l in frames[k]['labs']]
    return max(('fight', 'harass'), key=votes.count)

def union_box(frames, ev):
    bs = [b for k in ev for b in frames[k]['boxes']]
    return [min(b[0] for b in bs), min(b[1] for b in bs),
            max(b[2] for b in bs), max(b[3] for b in bs)]

def crop(imgpath, ub, size=224):
    im = Image.open(imgpath).convert('RGB'); W, H = im.size
    x1, y1, x2, y2 = [v / 1000 for v in ub]
    mx, my = (x2 - x1) * 0.15, (y2 - y1) * 0.15
    c = im.crop((max(0, int((x1 - mx) * W)), max(0, int((y1 - my) * H)),
                 min(W, int((x2 + mx) * W)), min(H, int((y2 + my) * H))))
    # letterbox 到方形，保持宽高比（否则宽条 ROI 被拉成细竖条，虾不可辨）
    w, h = c.size
    s = max(w, h)
    sq = Image.new('RGB', (s, s), (114, 114, 114))
    sq.paste(c, ((s - w) // 2, (s - h) // 2))
    return sq.resize((size, size))

def collage(crops, size=224):
    g = Image.new('RGB', (4 * size, 2 * size))
    for i, c in enumerate(crops[:8]):
        g.paste(c, ((i % 4) * size, (i // 4) * size))
    return g.resize((448, 448))

def frame_path(frames_dirs, img):
    for d in frames_dirs:
        p = os.path.join(d, img)
        if os.path.exists(p):
            return p
    return None

def seq_windows(ev, n=8, stride=4):
    """事件帧列表 -> 滑窗；不足 n 则重复末帧。"""
    shots = ev
    if len(shots) < n:
        shots = shots + [shots[-1]] * (n - len(shots))
    return [shots[i:i + n] for i in range(0, max(1, len(shots) - n + 1), stride)]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--jsonl', nargs='+', required=True)
    ap.add_argument('--frames', nargs='+', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--val-sessions', nargs='+', default=['20260823_170109', '20260824_160516'])
    ap.add_argument('--train', action='store_true')
    a = ap.parse_args()

    frames = load_pairs(a.jsonl)
    events = cluster_events(frames)
    print(f'交互事件 {len(events)} 个')
    shutil.rmtree(a.out, ignore_errors=True)
    for sp in ('train', 'val'):
        for c in ('fight', 'harass', 'none'):
            os.makedirs(f'{a.out}/{sp}/{c}', exist_ok=True)

    counts = defaultdict(int)
    # 正例序列
    for ei, ev in enumerate(events):
        lab = event_label(frames, ev)
        sp = 'val' if ev[0][0] in a.val_sessions else 'train'
        # 事件帧按 shot 全序列（含事件内被判 none 的中间帧也取图）
        sess = ev[0][0]
        lo, hi = ev[0][1], ev[-1][1]
        span = [(sess, s) for s in range(lo, hi + 1) if (sess, s) in frames]
        for wi, win in enumerate(seq_windows(span)):
            # 并集框按窗口内有框的帧算（整事件并集在虾横穿水槽时会大到失真）
            wb = [b for k in win for b in frames[k]['boxes']]
            ub = ([min(b[0] for b in wb), min(b[1] for b in wb),
                   max(b[2] for b in wb), max(b[3] for b in wb)]
                  if wb else union_box(frames, ev))
            crops = []
            for k in win:
                p = frame_path(a.frames, frames[k]['img'])
                if p:
                    fb = frames[k]['boxes']
                    crops.append(crop(p, fb[0] if fb else ub))
            if len(crops) < 8:
                crops += [crops[-1]] * (8 - len(crops))
            collage(crops).save(f'{a.out}/{sp}/{lab}/ev{ei}_{wi}.jpg', quality=90)
            counts[(sp, lab)] += 1
    # 负例序列：无行为帧连续段
    neg = sorted([k for k, v in frames.items() if not v['labs'] and len(v['crayfish']) >= 2])
    runs, cur = [], []
    for k in neg:
        if cur and (k[0] != cur[-1][0] or k[1] - cur[-1][1] > 3):
            runs.append(cur); cur = []
        cur.append(k)
    if cur:
        runs.append(cur)
    random.seed(0)
    target = {sp: counts[(sp, 'fight')] + counts[(sp, 'harass')] for sp in ('train', 'val')}
    random.shuffle(runs)
    for ri, run in enumerate(runs):
        if len(run) < 4:
            continue
        sp = 'val' if run[0][0] in a.val_sessions else 'train'
        if counts[(sp, 'none')] >= max(8, target[sp] * 2):
            continue
        cs = [c for k in run for c in [frames[k]['crayfish']]][0]
        if len(cs) < 2:
            continue
        b0, b1 = cs[0]['box'], cs[1]['box']
        ub = [min(b0[0], b1[0]), min(b0[1], b1[1]), max(b0[2], b1[2]), max(b0[3], b1[3])]
        for wi, win in enumerate(seq_windows(run)[:2]):
            crops = [crop(frame_path(a.frames, frames[k]['img']), ub) for k in win
                     if frame_path(a.frames, frames[k]['img'])]
            if len(crops) < 8:
                crops += [crops[-1]] * (8 - len(crops))
            collage(crops).save(f'{a.out}/{sp}/none/run{ri}_{wi}.jpg', quality=90)
            counts[(sp, 'none')] += 1
    print(dict(counts))

    if a.train:
        from ultralytics import YOLO
        m = YOLO('yolo11n-cls.pt')
        m.train(data=a.out, imgsz=448, epochs=60, batch=16, device='mps',
                project='runs', name='behavior_temporal_v1', exist_ok=True)
        r = YOLO('runs/behavior_temporal_v1/weights/best.pt').val(data=a.out, imgsz=448)
        print('top1', r.top1)
        print(r.confusion_matrix.matrix)

if __name__ == '__main__':
    main()
