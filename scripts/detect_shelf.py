# -*- coding: utf-8 -*-
"""Step 3 of the PoC: shelf photo -> per-facing SKU detections + event log.

Pipeline (v0, deliberately simple & explainable):
  1. horizontal long-edge detection -> shelf-strip rows -> product bands (layers)
  2. inside each band, multi-scale sliding windows (two shape priors: pouch / box)
  3. each window gets the 119-d colour feature -> 4-class MLP -> P(SKU), P(other)
  4. class-agnostic NMS -> each kept window = one facing candidate
  5. log every kept candidate + counts of low-confidence / "other" windows
"""
import os, sys, json, time, argparse, datetime
import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from colorfeatures import extract_features, FAMILY_NAMES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
CLASSES = ["lays_original", "lays_cucumber", "oreo_original", "other"]


def imread(path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def load_model(path="models/sku_clf.npz"):
    z = np.load(path, allow_pickle=False)
    return {"W1": z["W1"], "b1": z["b1"], "W2": z["W2"], "b2": z["b2"],
            "classes": [str(c) for c in z["classes"]]}


def predict(model, X):
    z1 = X @ model["W1"] + model["b1"]
    h = np.maximum(z1, 0)
    logits = h @ model["W2"] + model["b2"]
    e = np.exp(logits - logits.max(axis=1, keepdims=True))
    return e / e.sum(axis=1, keepdims=True)


def detect_layers(bgr, min_line_frac=0.18, merge_gap=38, debug=False):
    """Return product bands [(top,bottom), ...] from long horizontal shelf edges."""
    H, W = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 40, 120)
    k = max(31, (W // 12) | 1)
    hl = cv2.morphologyEx(edges, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (k, 1)))
    prof = (hl > 0).sum(axis=1).astype(np.float32)
    rows = np.where(prof > W * min_line_frac)[0]
    groups = []
    for r in rows:
        if groups and r <= groups[-1][-1] + 2: groups[-1].append(int(r))
        else: groups.append([int(r)])
    strips = []
    for g0 in groups:
        t, b = g0[0], g0[-1]
        if t < H * 0.04 or b > H * 0.96:  # image border artefacts
            continue
        if strips and t - strips[-1][1] <= merge_gap:
            strips[-1][1] = b; strips[-1][0] = min(strips[-1][0], t)
        else:
            strips.append([t, b])
    bands = []
    prev = 0
    for (t, b) in strips:
        if t - prev >= int(H * 0.10):
            bands.append((prev, t))
        prev = b
    if H - prev >= int(H * 0.10):
        bands.append((prev, H))
    if debug:
        print("  strips:", strips, "bands:", bands)
    return bands


def run_detection(bgr, model, bands=None, min_prob=0.55, nms_iou=0.40, log=None):
    H, W = bgr.shape[:2]
    if bands is None:
        bands = detect_layers(bgr)
    cands = []
    stats = {"windows": 0, "above_threshold": 0, "other_or_low": 0}
    scan_priors = [("pouch", 0.685, [0.80, 0.88, 0.96]), ("box", 2.05, [0.40, 0.50, 0.60])]
    for bi, (bt, bb) in enumerate(bands):
        Hb = bb - bt
        for pname, aspect, fracs in scan_priors:
            for hf in fracs:
                wh = int(Hb * hf); ww = int(wh * aspect)
                if wh < 24 or ww < 24 or ww > W or wh > Hb: continue
                step = max(8, ww // 9)
                ys = sorted(set([bt + int(Hb * (1 - hf) * 0.25), bt + int(Hb * (1 - hf) * 0.65)]))
                ys = [int(y) for y in ys if y + wh <= H]
                xs = list(range(0, W - ww + 1, step))
                if xs[-1] != W - ww: xs.append(W - ww)
                crops, metas = [], []
                for y in ys:
                    for x in xs:
                        crop = bgr[y:y + wh, x:x + ww]
                        crops.append(extract_features(crop)); metas.append((x, y, ww, wh))
                P = predict(model, np.stack(crops))
                stats["windows"] += len(crops)
                for (x, y, ww_, wh_), p in zip(metas, P):
                    ci = int(p.argmax()); score = float(p[ci])
                    # a window's shape prior must match the predicted product shape:
                    # pouches -> chips classes only; wide box windows -> oreo only
                    shape_ok = (pname == "box" and ci == 2) or (pname == "pouch" and ci in (0, 1))
                    if not shape_ok or score < min_prob:
                        stats["other_or_low"] += 1
                        continue
                    stats["above_threshold"] += 1
                    cands.append({"x": int(x), "y": int(y), "w": int(ww_), "h": int(wh_), "cls": ci,
                                  "sku": CLASSES[ci], "score": score, "probs": [float(v) for v in p],
                                  "band": bi})
    # class-agnostic NMS by score
    cands.sort(key=lambda c: -c["score"])
    kept = []
    for c in cands:
        ok = True
        ccx, ccy = c["x"] + c["w"] / 2.0, c["y"] + c["h"] / 2.0
        for k in kept:
            if k["band"] != c["band"]:
                continue
            kcx, kcy = k["x"] + k["w"] / 2.0, k["y"] + k["h"] / 2.0
            # radial NMS: sliding-window scores are broad plateaus, IoU alone
            # does not merge them; two facings are ~1 width apart horizontally.
            if abs(ccx - kcx) < 0.56 * min(c["w"], k["w"]) and abs(ccy - kcy) < 0.45 * min(c["h"], k["h"]):
                ok = False; break
        if ok: kept.append(c)
    kept.sort(key=lambda c: (c["band"], c["x"]))
    return kept, {"bands": bands, "stats": stats, "nms_candidates": len(cands), "kept": len(kept), "kept_dets": kept}


COLORS = {"lays_original": (20, 200, 255), "lays_cucumber": (60, 190, 90), "oreo_original": (220, 130, 40), "other": (120, 120, 120)}


def draw_result(bgr, dets, path, title=None):
    img = bgr.copy()
    for d in dets:
        x, y, w, h = d["x"], d["y"], d["w"], d["h"]
        col = COLORS.get(d["sku"], (0, 0, 255))
        cv2.rectangle(img, (x, y), (x + w, y + h), col, 2)
        label = f'{d.get("short", d["sku"])} {d["score"]:.2f}'
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.42, 1)
        y0 = max(0, y - th - 6)
        cv2.rectangle(img, (x, y0), (x + tw + 6, y0 + th + 6), col, -1)
        cv2.putText(img, label, (x + 3, y0 + th + 2), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA)
    if title:
        cv2.rectangle(img, (0, 0), (img.shape[1], 2), (0, 0, 0), -1)
    cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tofile(path)


def run(image_path, tag, outdir="outputs", min_prob=0.55):
    t0 = time.time()
    bgr = imread(image_path)
    model = load_model()
    bands = detect_layers(bgr, debug=True)
    print("bands:", bands)
    dets, info = run_detection(bgr, model, bands, min_prob=min_prob)
    print("stats:", info["stats"], "kept:", len(dets))
    for d in dets:
        print(f'  {d["sku"]:15s} score={d["score"]:.3f} box=({d["x"]},{d["y"]},{d["w"]},{d["h"]}) band={d["band"]} p={[round(v,2) for v in d["probs"]]}')
    short = {"lays_original": "乐事原味", "lays_cucumber": "乐事黄瓜味", "oreo_original": "奥利奥原味", "other": "非目标"}
    for d in dets: d["short"] = short.get(d["sku"], d["sku"])
    draw_result(bgr, dets, f"{outdir}/{tag}_detected.jpg")
    out = {"tag": tag, "image": image_path, "shape": list(bgr.shape), "bands": info["bands"], "stats": info["stats"],
           "detections": dets, "seconds": round(time.time() - t0, 2), "min_prob": min_prob,
           "model": "models/sku_clf.npz (119-d colour MLP)"}
    json.dump(out, open(f"{outdir}/{tag}_detections.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True); ap.add_argument("--tag", required=True)
    ap.add_argument("--min_prob", type=float, default=0.55)
    a = ap.parse_args()
    run(a.image, a.tag, min_prob=a.min_prob)
