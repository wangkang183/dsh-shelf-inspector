# -*- coding: utf-8 -*-
"""Compose a photo-like whole shelf image from the real pack cutouts according
to config/planogram.json, plus an "anomaly" variant, both with exact GT.

This is the controlled test bed for the position-check rules (正确/错放/缺货):
geometry is known, so we can compute exact per-slot accuracy.  The real web
shelf photo remains the harder, uncontrolled qualitative test.
"""
import os, json, math
import numpy as np
import cv2
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

W, H = 1500, 1000
X0, X1 = 96, 1416          # interior left/right of shelf
SLOT_W = (X1 - X0) / 8.0
ROW_Y0 = 58
ROW_PITCH = 222
SHELF_H = 178              # product area height
PLANK_H = 18
STRIP_H = 14
PROD_BOTTOM_OFFSET = SHELF_H  # shelf board top relative to row start

ANOMALY = {
    "L1-02": "lays_cucumber",   # expected lays_original -> 错放
    "L1-06": "lays_original",   # expected lays_cucumber -> 错放
    "L2-04": None,              # 缺货
    "L4-08": None,              # 缺货
}
XBL_ANOMALY = {
    "L1-02": "lays_original",   # expected xiangbala_egg -> 错放（薯片占了卤蛋位）
    "L1-07": None,              # expected xiangbala_egg -> 缺货
    "L2-05": "xiangbala_egg",   # expected lays_cucumber -> 错放（卤蛋占了黄瓜味位）
    "L4-01": None,              # expected xiangbala_egg -> 缺货
}


def load_rgba(sku):
    return cv2.imdecode(np.fromfile(f"data/refs/{sku}/cutout.png", dtype=np.uint8), cv2.IMREAD_UNCHANGED)


def rot_alpha(im, angle):
    h, w = im.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(M[0, 0]), abs(M[0, 1])
    nw, nh = int(h * sin + w * cos) + 4, int(h * cos + w * sin) + 4
    M[0, 2] += nw / 2 - w / 2; M[1, 2] += nh / 2 - h / 2
    return cv2.warpAffine(im, M, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


def paste(canvas, im, x, y):
    h, w = im.shape[:2]; Hc, Wc = canvas.shape[:2]
    x0, y0 = max(0, x), max(0, y); x1, y1 = min(Wc, x + w), min(Hc, y + h)
    if x1 <= x0 or y1 <= y0: return
    sub = im[y0 - y:y1 - y, x0 - x:x1 - x]
    a = sub[..., 3:4].astype(np.float32) / 255.0
    reg = canvas[y0:y1, x0:x1].astype(np.float32)
    canvas[y0:y1, x0:x1] = (reg * (1 - a) + sub[..., :3].astype(np.float32) * a).astype(np.uint8)


def compose(actual_map, seed=0, plan_path="config/planogram.json"):
    rng = np.random.RandomState(seed)
    # back wall
    img = np.zeros((H, W, 3), np.uint8)
    top = np.array([237, 229, 211], np.float32); bot = np.array([214, 202, 178], np.float32)
    ramp = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    img[:] = (top[None, None, :] * (1 - ramp) + bot[None, None, :] * ramp).astype(np.uint8)
    img = np.clip(img.astype(np.float32) + rng.normal(0, 2.0, img.shape), 0, 255).astype(np.uint8)
    # shelf back panel + pillars
    cv2.rectangle(img, (X0 - 14, 44), (X1 + 14, ROW_Y0 + 4 * ROW_PITCH + 6), (238, 230, 214), -1)
    for px in (70, X1 + 14):
        cv2.rectangle(img, (px, 44), (px + 16, ROW_Y0 + 4 * ROW_PITCH + 22), (90, 120, 152), -1)   # BGR wood brown
        cv2.rectangle(img, (px + 3, 44), (px + 6, ROW_Y0 + 4 * ROW_PITCH + 22), (128, 156, 186), -1)
    plan = json.load(open(plan_path, encoding="utf-8"))
    sku_ids = sorted({sl["sku"] for row in plan["rows"] for sl in row["slots"]})
    # wall header plate
    cv2.rectangle(img, (70, 20), (X1 + 30, 46), (58, 74, 56), -1)
    cv2.putText(img, f"SNACK SHELF  {plan.get('shelf_id', 'A')}  -  planogram test scene (synthetic composite)", (84, 39), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (232, 236, 218), 1, cv2.LINE_AA)
    cut = {k: load_rgba(k) for k in sku_ids}
    gt = {"image": None, "shelf_id": plan.get("shelf_id", "A"), "rows": [], "slots": []}
    for ri, row in enumerate(plan["rows"]):
        rt = ROW_Y0 + ri * ROW_PITCH
        board_top = rt + SHELF_H
        # shelf board + price strip + little price labels
        cv2.rectangle(img, (X0 - 6, board_top), (X1 + 6, board_top + 8), (155, 175, 196), -1)
        cv2.rectangle(img, (X0 - 6, board_top + 8), (X1 + 6, board_top + PLANK_H), (92, 122, 152), -1)
        cv2.rectangle(img, (X0 - 6, board_top + PLANK_H), (X1 + 6, board_top + PLANK_H + STRIP_H), (224, 228, 219), -1)
        cv2.line(img, (X0, board_top + PLANK_H + STRIP_H), (X1, board_top + PLANK_H + STRIP_H), (170, 170, 160), 1)
        for c in range(8):
            x = int(X0 + c * SLOT_W)
            cv2.rectangle(img, (x + 24, board_top + PLANK_H + 2), (x + 86, board_top + PLANK_H + 11), (252, 250, 244), -1)
            cv2.putText(img, f"{row['row']}-{c+1:02d}", (x + 28, board_top + PLANK_H + 10), cv2.FONT_HERSHEY_SIMPLEX, 0.28, (110, 105, 92), 1, cv2.LINE_AA)
        gt["rows"].append({"row": row["row"], "top": rt, "bottom": rt + SHELF_H})
        for ci, slot in enumerate(row["slots"]):
            sid = slot["slot"]; exp = slot["sku"]
            act = actual_map.get(sid, exp) if actual_map is not None else exp
            sx0 = X0 + ci * SLOT_W; scx = sx0 + SLOT_W / 2
            if act is not None:
                rgba = cut[act]
                # jitter per instance
                if act == "oreo_original":
                    tw = int(SLOT_W * rng.uniform(0.86, 0.94)); th = int(tw * rgba.shape[0] / rgba.shape[1])
                else:
                    th = int(SHELF_H * rng.uniform(0.90, 0.97)); tw = int(th * rgba.shape[1] / rgba.shape[0])
                sm = cv2.resize(rgba, (tw, th), interpolation=cv2.INTER_AREA)
                sm = rot_alpha(sm, rng.uniform(-2.0, 2.0))
                # mild brightness / colour cast jitter per facing
                rgb = sm[..., :3].astype(np.float32)
                gain = np.array([rng.uniform(0.95, 1.05), rng.uniform(0.95, 1.04), rng.uniform(0.93, 1.05)], np.float32)
                rgb = np.clip(rgb * gain[None, None, :] * rng.uniform(0.95, 1.05), 0, 255)
                sm[..., :3] = rgb.astype(np.uint8)
                px = int(scx - sm.shape[1] / 2 + rng.uniform(-4, 4))
                py = int(board_top - sm.shape[0] - rng.uniform(0, 4))
                # contact shadow
                sh = np.zeros((16, sm.shape[1] + 10, 3), np.uint8)
                cv2.ellipse(sh, (sh.shape[1] // 2, 8), (sh.shape[1] // 2 - 3, 6), 0, 0, 360, (40, 45, 55), -1)
                sh = cv2.GaussianBlur(sh, (0, 0), 4)
                reg = img[py + sm.shape[0] - 8:py + sm.shape[0] + 8, px - 5:px - 5 + sh.shape[1]].astype(np.float32)
                if reg.shape[:2] == sh.shape[:2]: img[py + sm.shape[0] - 8:py + sm.shape[0] + 8, px - 5:px - 5 + sh.shape[1]] = np.clip(reg - sh.astype(np.float32), 0, 255).astype(np.uint8)
                paste(img, sm, px, py)
                box = [int(px), int(py), int(sm.shape[1]), int(sm.shape[0])]
            else:
                # empty slot: darker back panel + a small "缺货" placeholder is NOT drawn (test must stay fair)
                cv2.rectangle(img, (int(sx0 + 14), rt + 30), (int(sx0 + SLOT_W - 14), board_top - 6), (222, 212, 194), -1)
                cv2.line(img, (int(sx0 + 14), rt + 30), (int(sx0 + SLOT_W - 14), board_top - 6), (205, 194, 175), 1)
                box = None
            gt["slots"].append({"slot": sid, "row": row["row"], "col": ci + 1, "expected": exp, "actual": act, "box": box})
    # vignette + blur + downscale + jpeg compression to mimic a distant camera
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rr = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
    img = np.clip(img.astype(np.float32) * (1.0 - 0.10 * rr[..., None]), 0, 255).astype(np.uint8)
    img = cv2.GaussianBlur(img, (0, 0), 0.7)
    img = cv2.resize(img, (1125, 750), interpolation=cv2.INTER_AREA)
    img = np.clip(img.astype(np.float32) + rng.normal(0, 3.0, img.shape), 0, 255).astype(np.uint8)
    return img


def main():
    os.makedirs("data/synthetic", exist_ok=True)
    scenes = [
        ("synthetic_correct", "config/planogram.json", None, 11),
        ("synthetic_anomaly", "config/planogram.json", ANOMALY, 23),
        ("synthetic_xbl_correct", "config/planogram_xbl.json", None, 31),
        ("synthetic_xbl_anomaly", "config/planogram_xbl.json", XBL_ANOMALY, 47),
    ]
    for name, plan_path, amap, seed in scenes:
        plan = json.load(open(plan_path, encoding="utf-8"))
        img = compose(amap, seed=seed, plan_path=plan_path)
        path = f"data/synthetic/{name}.jpg"
        cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tofile(path)
        # downscale factor to map GT boxes
        fx, fy = 1125 / W, 750 / H
        gt = {"image": path, "synthetic": True, "size_wh": [1125, 750], "slots": []}
        for ri, row in enumerate(plan["rows"]):
            for ci, slot in enumerate(row["slots"]):
                sid = slot["slot"]; exp = slot["sku"]; act = amap.get(sid, exp) if amap is not None else exp
                # same box geometry as compose(): use produced box if present, else approximate slot box
                sx0 = X0 + ci * SLOT_W; scx = sx0 + SLOT_W / 2
                rt = ROW_Y0 + ri * ROW_PITCH; board_top = rt + SHELF_H
                if act is not None:
                    # approximate nominal box (actual per-instance pixels are inside compose seed; use nominal for matching)
                    if act == "oreo_original":
                        tw = int(SLOT_W * 0.90); th = int(tw * load_rgba(act).shape[0] / load_rgba(act).shape[1])
                    else:
                        th = int(SHELF_H * 0.94); tw = int(th * load_rgba(act).shape[1] / load_rgba(act).shape[0])
                    bx = int((scx - tw / 2) * fx); by = int((board_top - th - 2) * fy); bw = int(tw * fx); bh = int(th * fy)
                else:
                    bx = by = bw = bh = None
                gt["slots"].append({"slot": sid, "row": plan["rows"][ri]["row"], "row_index": ri, "col": ci + 1,
                                    "expected": exp, "actual": act, "gt_box": None if bx is None else [bx, by, bw, bh],
                                    "gt_center": None if bx is None else [bx + bw // 2, by + bh // 2],
                                    "cell_box": [int(sx0 * fx), int(rt * fy), int(SLOT_W * fx), int(SHELF_H * fy + PLANK_H + STRIP_H)],
                                    "row_band": [int(rt * fy), int((rt + SHELF_H) * fy)]})
        json.dump(gt, open(f"data/synthetic/{name}_gt.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("saved", path, img.shape, "slots", len(gt["slots"]), "empty", sum(1 for s in gt["slots"] if s["actual"] is None))


if __name__ == "__main__":
    main()
