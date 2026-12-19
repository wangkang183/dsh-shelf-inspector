# -*- coding: utf-8 -*-
"""Shared, deterministic colour-feature extraction for the snack-shelf PoC.

Feature vector (all from foreground pixels, L1-normalised proportions):
    [0:64]   Lab 4x4x4 joint histogram (illumination-robust absolute colour mix)
    [64:75]  named HSV colour-family proportions (interpretable "颜色构成")
    [75:119] 4 vertical strips x 11 colour families (spatial colour layout:
             separates e.g. a red logo band on yellow body from a plain yellow pack)
Feature vector is written to JSON-able lists so the "local small model" stays
fully inspectable and runs on CPU with numpy only.
"""
import cv2
import numpy as np

FAMILIES = [
    ("红色", "#D9362B"), ("橙色", "#F28C28"), ("黄色", "#F2D024"), ("黄绿", "#B7C93A"),
    ("绿色", "#3FA34D"), ("青色", "#2FA7A0"), ("蓝色", "#2B5FC7"), ("紫色", "#7A4FB5"),
    ("粉色", "#E27FA5"), ("白色/浅灰", "#F2F0EA"), ("黑色/深色", "#2B2B2B"),
]
FAMILY_NAMES = [f[0] for f in FAMILIES]
FAMILY_HEX = [f[1] for f in FAMILIES]


def classify_family_pixels(hsv):
    """Map HxWx3 uint8 HSV to family index 0..10 (vectorised)."""
    h, s, v = hsv[..., 0].astype(np.int32), hsv[..., 1].astype(np.int32), hsv[..., 2].astype(np.int32)
    fam = np.full(h.shape, 10, dtype=np.int32)  # default dark
    fam[v < 55] = 10
    light_neutral = (v >= 55) & (s < 45) & (v >= 150)
    fam[light_neutral] = 9
    grey = (v >= 55) & (s < 45) & (v < 150)
    fam[grey] = 10
    colored = (s >= 45) & (v >= 55)
    # OpenCV hue 0..179
    bins = [
        (0, 8, 0), (8, 20, 1), (20, 33, 2), (33, 45, 3), (45, 85, 4), (85, 100, 5),
        (100, 130, 6), (130, 160, 7), (160, 172, 8),
    ]
    for lo, hi, idx in bins:
        fam[colored & (h >= lo) & (h < hi)] = idx
    fam[colored & ((h >= 172) | (h < 0))] = 0
    # high-light pink / red nuance
    fam[colored & (h < 8) & (v > 170) & (s < 140)] = 8
    return fam


def lab_histogram(lab, mask):
    """64-bin joint Lab histogram over mask, L1 normalised."""
    L = lab[..., 0].astype(np.int32); a = lab[..., 1].astype(np.int32); b = lab[..., 2].astype(np.int32)
    # OpenCV 8-bit Lab: L 0..255, a/b 0..255 (128 offset)
    li = np.clip(L * 4 // 256, 0, 3)
    ai = np.clip((a - 40) * 4 // 176, 0, 3)   # focus on useful a/b range [-88..88]
    bi = np.clip((b - 40) * 4 // 176, 0, 3)
    idx = (li * 16 + ai * 4 + bi)[mask]
    hist = np.bincount(idx, minlength=64).astype(np.float32)
    tot = hist.sum()
    return hist / tot if tot > 0 else hist


def family_props(hsv, mask):
    fam = classify_family_pixels(hsv)[mask]
    hist = np.bincount(fam, minlength=len(FAMILIES)).astype(np.float32)
    tot = hist.sum()
    return hist / tot if tot > 0 else hist


def extract_features(bgr, mask=None, return_parts=False):
    """Return 119-dim float32 feature; optionally return interpretable parts."""
    if mask is None:
        mask = np.ones(bgr.shape[:2], dtype=bool)
    else:
        mask = mask.astype(bool)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    lh = lab_histogram(lab, mask)
    fp = family_props(hsv, mask)
    # vertical strips over the mask's bounding box
    ys, xs = np.where(mask)
    y0, y1 = ys.min(), ys.max() + 1
    strips = []
    for k in range(4):
        ya = y0 + (y1 - y0) * k // 4
        yb = y0 + (y1 - y0) * (k + 1) // 4
        m2 = np.zeros_like(mask); m2[ya:yb, :] = mask[ya:yb, :]
        strips.append(family_props(hsv, m2) if m2.any() else np.zeros(len(FAMILIES), np.float32))
    vec = np.concatenate([lh, fp, np.concatenate(strips)]).astype(np.float32)
    if return_parts:
        return vec, {"lab_hist": lh, "family_props": fp, "strips": np.stack(strips)}
    return vec


def kmeans_colors(bgr, mask, k=6):
    px = bgr[mask].astype(np.float32)
    if len(px) > 20000:
        sel = np.random.RandomState(0).choice(len(px), 20000, replace=False)
        px = px[sel]
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    _, labels, centers = cv2.kmeans(px, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    labels = labels.ravel()
    out = []
    for i, c in enumerate(centers):
        pct = float((labels == i).mean())
        b, g, r = [int(round(float(v))) for v in c]
        out.append({"hex": "#%02X%02X%02X" % (r, g, b), "rgb": [r, g, b], "pct": round(pct * 100, 1)})
    out.sort(key=lambda d: -d["pct"])
    return out
