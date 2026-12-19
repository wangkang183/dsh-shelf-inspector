# -*- coding: utf-8 -*-
"""Automatic v0.2 layout + recognition (no manual centres):

  1. detect_layers(): long horizontal shelf edges -> product bands
  2. facing pitch: autocorrelation of the per-column colour profile inside bands
  3. shelf horizontal span: columns with saturated target-like colour coverage
  4. grid offset: search shift maximising mean target-class confidence
  5. per-cell classification: multi-window search around each cell centre
"""
import os, sys, json, time
import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from colorfeatures import extract_features, FAMILY_NAMES
from detect_shelf import imread, load_model, predict, detect_layers

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
SHORT = {"lays_original": "乐事原味", "lays_cucumber": "乐事黄瓜味", "oreo_original": "奥利奥原味", "xiangbala_egg": "乡巴佬卤蛋"}


def shape_priors(model):
    """Derive on-shelf window shape priors from the reference profiles.

    Every non-other class votes only through its own shape family:
      * ref aspect > 1.25 -> boxed product, on-shelf window aspect 2.05, bottom-aligned
      * otherwise          -> pouch/pack, window aspect = reference cutout aspect, top-aligned
    Classes with (nearly) the same aspect, e.g. the two Lay's pouches, share one prior.
    Adding a new SKU to config/skus.json + retraining is enough; no class indices are hard-coded here.
    """
    priors = []
    for ci, cid in enumerate(model["classes"]):
        if cid == "other":
            continue
        try:
            prof = json.load(open(os.path.join("data", "refs", cid, "profile.json"), encoding="utf-8"))
            ref_asp = float(prof["aspect_wh"])
        except Exception:
            ref_asp = 0.685
        if ref_asp > 1.25:
            asp, kind = 2.05, "box"
        else:
            asp, kind = round(ref_asp, 3), "pouch"
        for pr in priors:
            if pr["kind"] == kind and abs(pr["aspect"] - asp) <= 0.06:
                pr["classes"].append(ci)
                break
        else:
            priors.append({"aspect": asp, "classes": [ci], "kind": kind})
    return priors


def column_profile_pitch(bgr, bands):
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    W = bgr.shape[1]; lags = []
    for (bt, bb) in bands:
        sub = lab[bt:bb]; prof = sub.mean(axis=0)
        prof = (prof - prof.mean(0)) / (prof.std(0) + 1e-6)
        best = (-1e9, 0)
        for lag in range(int((bb - bt) * 0.5), min(W - 10, int((bb - bt) * 1.08))):
            v = float(np.mean(prof[:-lag] * prof[lag:]))
            if v > best[0]: best = (v, lag)
        lags.append(best[1])
    return float(np.median(lags)), lags


def horizontal_span(bgr):
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.int32)
    cov = ((hsv[..., 1] > 70) & (hsv[..., 2] > 60)).mean(axis=0)
    sm = np.convolve(cov, np.ones(15) / 15.0, mode="same")
    xs = np.where(sm > 0.12)[0]
    if xs.size == 0:
        # grayscale / night-vision frames have no saturated colour pixels at all;
        # fall back to the full width instead of crashing on an empty reduction.
        return 0, int(bgr.shape[1] - 1)
    return int(xs.min()), int(xs.max())


def resolve_box(bgr, x0, y0, w, h):
    """Near the frame border a window is shifted inward (not truncated) so its
    aspect/colour mix is not distorted."""
    H, W = bgr.shape[:2]
    w = int(min(w, W)); h = int(min(h, H))
    x0 = int(max(0, min(W - w, round(x0)))); y0 = int(max(0, min(H - h, round(y0))))
    return x0, y0, w, h


def window_feature(bgr, x0, y0, w, h):
    H, W = bgr.shape[:2]
    x0, y0, w, h = resolve_box(bgr, x0, y0, w, h)
    if w < 12 or h < 12: return None
    return extract_features(bgr[y0:y0 + h, x0:x0 + w])


def quick_score(model, bgr, cx, band, priors=None):
    """Fast target-class confidence at one candidate cell centre (for grid shift search)."""
    priors = priors or shape_priors(model)
    bt, bb = band; Hb = bb - bt
    feats, votes = [], []
    for pr in priors:
        if pr["kind"] == "pouch":
            h = int(Hb * 0.93); w = int(h * pr["aspect"])
            y0 = bt + Hb * 0.02; h = min(int(bb - 4 - y0), h)
            f = window_feature(bgr, cx - w / 2, y0, w, h)
        else:
            h = int(Hb * 0.36); w = int(h * pr["aspect"])
            f = window_feature(bgr, cx - w / 2, bb - h - Hb * 0.06, w, h)
        if f is not None:
            feats.append(f); votes.append((pr, len(feats) - 1))
    if not feats:
        return 0.0, -1, 1.0
    P = predict(model, np.stack(feats))
    best = (0.0, -1, 1.0)
    for pr, row in votes:
        sub = P[row, pr["classes"]]
        j = int(sub.argmax()); sc = float(sub[j])
        if sc > best[0]:
            best = (sc, int(pr["classes"][j]), float(P[row, model["classes"].index("other")]) if "other" in model["classes"] else 0.0)
    return best


def search_best(model, bgr, cx, band, priors=None):
    """Return best (class index, score, prob vector, box) around cell centre cx."""
    priors = priors or shape_priors(model)
    H, W = bgr.shape[:2]; bt, bb = band; Hb = bb - bt
    other_idx = model["classes"].index("other") if "other" in model["classes"] else len(model["classes"]) - 1
    ncls = len(model["classes"])
    feats, boxes, groups = [], [], []
    for pr in priors:
        kind = pr["kind"]; asp = pr["aspect"]
        hfs = (0.80, 0.88, 0.95) if kind == "pouch" else (0.40, 0.48, 0.56)
        yoffs = (0.02, 0.06) if kind == "pouch" else (0.03, 0.09, 0.16)
        start = len(feats)
        for hf in hfs:
            h = int(Hb * hf); w = int(h * asp)
            for dx in (-0.07, 0.0, 0.07):
                for yo in yoffs:
                    x0 = cx - w / 2 + dx * w
                    y0 = (bt + Hb * yo) if kind == "pouch" else (bb - h - Hb * yo)
                    bx0, by0, bw, bh = resolve_box(bgr, x0, y0, w, h)
                    if bw < 12 or bh < 12: continue
                    feats.append(extract_features(bgr[by0:by0 + bh, bx0:bx0 + bw]))
                    boxes.append((kind, pr["classes"], bx0, by0, bw, bh))
        groups.append({"kind": kind, "classes": pr["classes"], "start": start, "end": len(feats)})
    if not feats:
        p = [0.0] * ncls; p[other_idx] = 1.0
        return other_idx, 0.0, p, (0, 0, 0, 0)
    P = predict(model, np.stack(feats))
    best = (-1.0, -1, None)   # score, window row, class index
    for g in groups:
        if g["end"] <= g["start"]: continue
        sub = P[g["start"]:g["end"]][:, g["classes"]]
        flat = int(sub.argmax()); row_local, cls_local = divmod(flat, len(g["classes"]))
        score = float(sub[row_local, cls_local]); row = g["start"] + row_local
        if score > best[0]:
            best = (score, row, int(g["classes"][cls_local]))
    if best[1] < 0:
        p = [0.0] * ncls; p[other_idx] = 1.0
        return other_idx, 0.0, p, (0, 0, 0, 0)
    score, row, ci = best
    box = boxes[row]
    return ci, score, [float(v) for v in P[row]], (box[2], box[3], box[4], box[5])


def auto_detect(bgr, model, verbose=True, min_conf=0.55):
    H, W = bgr.shape[:2]
    t0 = time.time()
    classes = list(model["classes"]); other_idx = classes.index("other") if "other" in classes else len(classes) - 1
    priors = shape_priors(model)
    bands = detect_layers(bgr)
    pitch_est, lags = column_profile_pitch(bgr, bands)
    xL, xR = horizontal_span(bgr)
    n = int(round((xR - xL) / pitch_est)); n = max(1, min(12, n))
    log = {"bands": bands, "band_pitch_lags": lags, "pitch_est": round(pitch_est, 1),
           "span": [xL, xR], "n_est": n, "cells": []}
    slots = []
    for bi, (bt, bb) in enumerate(bands):
        Hb = bb - bt
        shifts = np.linspace(-0.25 * pitch_est, 0.45 * pitch_est, 15)
        best_shift, best_val = 0.0, -1.0
        # Prefer shifts where all n inferred facings fall inside the frame; only
        # if no shift achieves that, allow one edge facing to fall outside.
        # This stops a shift that averages over fewer (easier) cells from winning.
        for min_keep in (n, max(1, n - 1)):
            for sh in shifts:
                centers = [xL + sh + pitch_est / 2.0 + k * pitch_est for k in range(n)]
                inb = [c for c in centers if 0 <= c <= W]
                if len(inb) < min_keep: continue
                vals = []
                for c in inb:
                    s, _, _ = quick_score(model, bgr, c, (bt, bb), priors); vals.append(s)
                val = float(np.mean(vals))
                if val > best_val: best_val, best_shift = val, float(sh)
            if best_val >= 0: break
        centers = [xL + best_shift + pitch_est / 2.0 + k * pitch_est for k in range(n)]
        for k, c in enumerate(centers):
            # edge facings may be partially cut by the frame; windows get clipped
            if c < -0.05 * pitch_est or c > W + 0.05 * pitch_est: continue
            ci, sc, p, box = search_best(model, bgr, int(round(c)), (bt, bb), priors)
            if sc <= 0.0: continue  # window completely outside the frame
            sku = classes[ci] if (sc >= min_conf and ci != other_idx) else None
            slot = {"band": bi, "col": k + 1, "cx": int(round(c)), "band_box": [bt, bb], "box": list(box),
                    "pred": sku, "short": SHORT.get(sku, "未知/非目标"), "score": round(sc, 4),
                    "probs": [round(v, 3) for v in p], "shift": round(best_shift, 1)}
            slots.append(slot); log["cells"].append(slot)
            if verbose:
                print(f"  band{bi} col{k+1} cx={int(c)} -> {str(sku):14s} score={sc:.2f} box={box}")
    log["seconds"] = round(time.time() - t0, 2); log["slots"] = slots
    return slots, log


def draw_grid_result(bgr, slots, path, judgments=None):
    img = bgr.copy(); H, W = img.shape[:2]
    colors = {"lays_original": (20, 190, 255), "lays_cucumber": (60, 190, 70), "oreo_original": (220, 120, 30), "xiangbala_egg": (60, 120, 210)}
    for s in slots:
        x, y, w, h = s["box"]; col = colors.get(s["pred"], (120, 120, 120))
        cv2.rectangle(img, (x, y), (x + w, y + h), col, 2)
        j = (judgments or {}).get(s.get("slot") or "")
        label = f'{s.get("short", SHORT.get(s["pred"], "未知"))} {s["score"]:.2f}'
        if j: label = j["tag"] + " " + label
        fs = 0.36 if W < 900 else 0.46
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, fs, 1)
        y0 = max(0, y - th - 6); x0 = min(max(0, x), W - tw - 8)
        cv2.rectangle(img, (x0, y0), (x0 + tw + 6, y0 + th + 6), col, -1)
        cv2.putText(img, label, (x0 + 3, y0 + th + 2), cv2.FONT_HERSHEY_SIMPLEX, fs, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tofile(path)
    return img


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--image", required=True); ap.add_argument("--tag", required=True)
    a = ap.parse_args()
    im = imread(a.image); model = load_model()
    slots, log = auto_detect(im, model)
    os.makedirs("outputs", exist_ok=True)
    draw_grid_result(im, slots, f"outputs/{a.tag}_grid_detected.jpg")
    json.dump(log, open(f"outputs/{a.tag}_grid.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("total", len(slots), "seconds", log["seconds"], "pitch", log["pitch_est"], "n", log["n_est"])
