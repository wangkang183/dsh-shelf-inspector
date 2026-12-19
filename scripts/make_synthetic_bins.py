# -*- coding: utf-8 -*-
"""Compose photo-like shelf C: 4 layers x 3 compartments, each holding a PILE
of many units of one SKU. Two scenes: all-correct and anomaly (whole piles
misplaced / empty bins). Exact ground truth is exported for validation.
"""
import os, json, math
import numpy as np
import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

W, H = 1500, 1000
X0, X1 = 96, 1416
BIN_W = (X1 - X0) / 3.0
ROW_Y0 = 58
ROW_PITCH = 222
SHELF_H = 178
PLANK_H = 18
STRIP_H = 14
PLAN = json.load(open("config/planogram_bins.json", encoding="utf-8"))

ANOMALY = {
    "L1-C1": "lays_cucumber",   # 期望乐事原味 → 整堆黄瓜味（错放）
    "L3-C2": "xiangbala_egg",   # 期望乐事原味 → 整堆卤蛋（错放）
    "L2-C3": None,              # 期望乐事原味 → 空隔间（缺货/未检出）
    "L4-C1": None,              # 期望奥利奥原味 → 空隔间（缺货/未检出）
}

_CUT = {}


def cut(sku):
    if sku not in _CUT:
        im = cv2.imdecode(np.fromfile(f"data/refs/{sku}/cutout.png", dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        _CUT[sku] = im
    return _CUT[sku]


def rot_alpha(im, angle):
    h, w = im.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(M[0, 0]), abs(M[0, 1])
    nw, nh = int(h * sin + w * cos) + 4, int(h * cos + w * sin) + 4
    M[0, 2] += nw / 2 - w / 2; M[1, 2] += nh / 2 - h / 2
    return cv2.warpAffine(im, M, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


def paste(canvas, im, x, y):
    x = int(round(x)); y = int(round(y))
    h, w = im.shape[:2]; Hc, Wc = canvas.shape[:2]
    x0, y0 = max(0, x), max(0, y); x1, y1 = min(Wc, x + w), min(Hc, y + h)
    if x1 <= x0 or y1 <= y0: return
    sub = im[y0 - y:y1 - y, x0 - x:x1 - x]
    a = sub[..., 3:4].astype(np.float32) / 255.0
    reg = canvas[y0:y1, x0:x1].astype(np.float32)
    canvas[y0:y1, x0:x1] = (reg * (1 - a) + sub[..., :3].astype(np.float32) * a).astype(np.uint8)


def jitter_pack(im, rng):
    rgb = im[..., :3].astype(np.float32)
    gain = np.array([rng.uniform(0.93, 1.06), rng.uniform(0.94, 1.05), rng.uniform(0.86, 1.10)], np.float32)
    rgb = np.clip(rgb * gain[None, None, :] * rng.uniform(0.90, 1.06), 0, 255)
    im[..., :3] = rgb.astype(np.uint8)
    return im


def place_pile(canvas, sku, bx, rt, rng):
    """Fill one compartment with 9-13 overlapping units jittered / stacked."""
    bin_w = int(BIN_W); top = rt; avail_h = SHELF_H - 4
    placed = []
    if sku in ("lays_original", "lays_cucumber"):
        src = cut(sku); asp = src.shape[1] / src.shape[0]
        # back row (4 slightly smaller), front row (3 bigger) -> 7 visible bags
        for row, (cy_frac, n, hh) in enumerate([(0.33, 4, 0.745), (0.65, 3, 0.83)]):
            hgt = int(avail_h * hh); wid = int(hgt * asp)
            span = bin_w - wid - 18
            for c in range(n):
                x = bx + 9 + span * ((c + 0.5) / n) + (0 if row else 4) + rng.uniform(-4, 4)
                y = top + avail_h * cy_frac - hgt / 2 + rng.uniform(-3, 3)
                im = rot_alpha(cv2.resize(src, (wid, hgt), interpolation=cv2.INTER_AREA), rng.uniform(-5, 5))
                im = jitter_pack(im, rng)
                paste(canvas, im, x - (im.shape[1] - wid) / 2, y - (im.shape[0] - hgt) / 2)
                placed.append((x, y, wid, hgt))
    elif sku == "oreo_original":
        src = cut(sku); asp = src.shape[1] / src.shape[0]
        cols = 3
        wid = int(bin_w * 0.285); hgt = int(wid / asp)
        rows = 4
        for r in range(rows):
            for c in range(cols):
                x = bx + 8 + (bin_w - 16 - wid * cols) / 2 + c * wid + rng.uniform(-3, 3)
                y = top + 4 + r * (avail_h - hgt - 2) / (rows - 1) + rng.uniform(-2, 2)
                im = rot_alpha(cv2.resize(src, (wid, hgt), interpolation=cv2.INTER_AREA), rng.uniform(-2.5, 2.5))
                im = jitter_pack(im, rng)
                paste(canvas, im, x, y)
                placed.append((x, y, wid, hgt))
    else:  # xiangbala_egg: small gold-top black pouches, 3 rows x 4 = 12 overlapping
        src = cut(sku); asp = src.shape[1] / src.shape[0]
        rows = 3; cols = 4
        wid = int(bin_w * 0.205); hgt = int(wid / asp)
        for r in range(rows):
            for c in range(cols):
                x = bx + 4 + (bin_w - 8 - wid * cols) / 2 + c * wid + (0 if r % 2 else 14) + rng.uniform(-3, 3) - 6
                y = top + 2 + r * (avail_h - hgt + 26) / (rows - 1) + rng.uniform(-3, 3)
                im = rot_alpha(cv2.resize(src, (wid, hgt), interpolation=cv2.INTER_AREA), rng.uniform(-4, 4))
                im = jitter_pack(im, rng)
                paste(canvas, im, x, y)
                placed.append((x, y, wid, hgt))
    return placed


def compose(anomaly, seed=0):
    rng = np.random.RandomState(seed)
    img = np.zeros((H, W, 3), np.uint8)
    top = np.array([237, 229, 211], np.float32); bot = np.array([214, 202, 178], np.float32)
    ramp = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    img[:] = (top[None, None, :] * (1 - ramp) + bot[None, None, :] * ramp).astype(np.uint8)
    img = np.clip(img.astype(np.float32) + rng.normal(0, 2.0, img.shape), 0, 255).astype(np.uint8)
    cv2.rectangle(img, (X0 - 14, 44), (X1 + 14, ROW_Y0 + 4 * ROW_PITCH + 6), (238, 230, 214), -1)
    for px in (70, X1 + 14):
        cv2.rectangle(img, (px, 44), (px + 16, ROW_Y0 + 4 * ROW_PITCH + 22), (90, 120, 152), -1)
        cv2.rectangle(img, (px + 3, 44), (px + 6, ROW_Y0 + 4 * ROW_PITCH + 22), (128, 156, 186), -1)
    cv2.rectangle(img, (70, 20), (X1 + 30, 46), (58, 74, 56), -1)
    cv2.putText(img, "SNACK SHELF  C  -  compartment pile test scene (synthetic composite)", (84, 39), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (232, 236, 218), 1, cv2.LINE_AA)

    for ri, row in enumerate(PLAN["rows"]):
        rt = ROW_Y0 + ri * ROW_PITCH
        board_top = rt + SHELF_H
        # empty bins show a matte back panel slightly darker than shelf back
        for ci, comp in enumerate(row["compartments"]):
            bx = int(X0 + ci * BIN_W)
            actual = anomaly.get(comp["id"], comp["sku"]) if anomaly is not None else comp["sku"]
            # soft shadow / bin mat
            cv2.rectangle(img, (bx + 6, rt + 4), (bx + int(BIN_W) - 6, board_top - 2), (233, 223, 203), -1)
            if actual is not None:
                placed = place_pile(img, actual, bx + 4, rt, rng)
                # contact shadow under pile
            else:
                # empty compartment: subtle diagonal mat line, no products
                cv2.line(img, (bx + 24, board_top - 16), (bx + int(BIN_W) - 24, rt + 24), (202, 191, 169), 2)
        # vertical dividers + frame boards are drawn on top of pile edges
        for ci in range(1, 3):
            dx = int(X0 + ci * BIN_W)
            cv2.rectangle(img, (dx - 5, rt + 1), (dx + 5, board_top), (72, 67, 60), -1)
            cv2.rectangle(img, (dx - 5, rt + 1), (dx - 2, board_top), (136, 128, 116), -1)
        cv2.rectangle(img, (X0 - 6, board_top), (X1 + 6, board_top + 8), (155, 175, 196), -1)
        cv2.rectangle(img, (X0 - 6, board_top + 8), (X1 + 6, board_top + PLANK_H), (92, 122, 152), -1)
        cv2.rectangle(img, (X0 - 6, board_top + PLANK_H), (X1 + 6, board_top + PLANK_H + STRIP_H), (224, 228, 219), -1)
        for ci in range(3):
            bx = int(X0 + ci * BIN_W)
            cv2.putText(img, comp_id(ri, ci), (bx + 26, board_top + PLANK_H + 10), cv2.FONT_HERSHEY_SIMPLEX, 0.32, (96, 92, 82), 1, cv2.LINE_AA)
            cv2.line(img, (bx + 120, board_top + PLANK_H + 3), (bx + 205, board_top + PLANK_H + 3), (160, 156, 146), 1)
    # vignette + slight blur + downscale + noise (distant camera feel)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rr = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
    img = np.clip(img.astype(np.float32) * (1.0 - 0.07 * rr[..., None]), 0, 255).astype(np.uint8)
    img = cv2.GaussianBlur(img, (0, 0), 0.65)
    img = cv2.resize(img, (1125, 750), interpolation=cv2.INTER_AREA)
    img = np.clip(img.astype(np.float32) + rng.normal(0, 2.5, img.shape), 0, 255).astype(np.uint8)
    return img


_CN = "零一二三四五六七八九"


def comp_id(ri, ci):
    return f"{PLAN['rows'][ri]['row']}-C{ci+1}"


def main():
    os.makedirs("data/synthetic", exist_ok=True)
    fx, fy = 1125 / W, 750 / H
    for name, amap, seed in [("bins_correct", None, 101), ("bins_anomaly", ANOMALY, 211)]:
        img = compose(amap, seed=seed)
        path = f"data/synthetic/{name}.jpg"
        cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 84])[1].tofile(path)
        gt = {"image": path, "synthetic": True, "shelf_id": "C", "kind": "compartments", "size_wh": [1125, 750],
              "rows": [], "compartments": []}
        for ri, row in enumerate(PLAN["rows"]):
            rt = ROW_Y0 + ri * ROW_PITCH; board_top = rt + SHELF_H
            gt["rows"].append({"row": row["row"], "label": row["label"], "band": [int(rt * fy), int(board_top * fy)]})
            for ci, comp in enumerate(row["compartments"]):
                act = amap.get(comp["id"], comp["sku"]) if amap is not None else comp["sku"]
                bx = X0 + ci * BIN_W
                gt["compartments"].append({
                    "id": comp["id"], "row_index": ri, "col": ci + 1, "expected": comp["sku"], "actual": act,
                    "bin_box": [int((bx + 8) * fx), int((rt + 4) * fy), int((BIN_W - 16) * fx), int((SHELF_H - 6) * fy)],
                })
        json.dump(gt, open(f"data/synthetic/{name}_gt.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("saved", path, img.shape, "compartments", len(gt["compartments"]),
              "empty", sum(1 for c in gt["compartments"] if c["actual"] is None))


if __name__ == "__main__":
    main()
