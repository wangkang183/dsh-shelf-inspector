# -*- coding: utf-8 -*-
"""Step 1 of the PoC: turn each SKU photo into a clean cutout + colour profile.

Outputs
  data/refs/<sku>/cutout.png     RGBA cutout (transparent background)
  data/refs/<sku>/ref_crop.png   RGB crop on white
  data/refs/<sku>/profile.json   sizes, colour-family proportions, k-means colours
  outputs/features_skus.png      human-readable feature profile card (all registered SKUs)
  logs/preprocess.json           machine-readable log
"""
import os, sys, json, time
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from colorfeatures import extract_features, FAMILIES, FAMILY_NAMES, FAMILY_HEX, kmeans_colors

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)


def imread(path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def make_mask(bgr):
    mn = bgr.min(axis=2).astype(np.int32); mx = bgr.max(axis=2).astype(np.int32)
    near_white = (mn >= 236) & ((mx - mn) <= 22)
    fg = (~near_white).astype(np.uint8) * 255
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    contours, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        raise RuntimeError("no foreground contour")
    c = max(contours, key=cv2.contourArea)
    mask = np.zeros(bgr.shape[:2], np.uint8)
    cv2.drawContours(mask, [c], -1, 255, -1)
    # fill tiny holes
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    return mask.astype(bool)


def font(size, bold=False):
    for p in ([r"C:\Windows\Fonts\msyhbd.ttc"] if bold else []) + [r"C:\Windows\Fonts\msyh.ttc"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def draw_profile_card(skus, profiles, refs, out_path):
    n = len(skus)
    card_w = 492 if n <= 3 else 455
    gap = 18 if n > 3 else 22
    W = 88 + n * card_w + (n - 1) * gap
    H = 860
    img = Image.new("RGB", (W, H), "#F6F1E7")
    d = ImageDraw.Draw(img)
    d.text((44, 30), f"{n} 款 SKU 的包装颜色构成画像", font=font(38, True), fill="#1F2A24")
    d.text((46, 86), "数据预处理 · 前景分割后的像素颜色占比（非人工描述，全部由参考图统计得到）", font=font(19), fill="#6B6459")
    card_h = 670
    x0, y0 = 44, 132
    for i, s in enumerate(skus):
        x = x0 + i * (card_w + gap); y = y0
        d.rounded_rectangle([x, y, x + card_w, y + card_h], radius=22, fill="#FFFDF8", outline="#E3D9C6", width=2)
        # cutout
        im = Image.open(refs[s["id"]]).convert("RGBA")
        im.thumbnail((card_w - 110, 280))
        img.paste(im, (x + (card_w - im.width) // 2, y + 22 + (280 - im.height) // 2), im)
        # name
        d.text((x + 26, y + 304), s["short"], font=font(30 if card_w >= 490 else 26, True), fill="#1F2A24")
        d.text((x + 26, y + 348), f'{s["spec"]} · {s["category"]} · {s["id"]}', font=font(15 if card_w < 490 else 17), fill="#8A8172")
        prof = profiles[s["id"]]
        # stacked family bar
        bx, by, bw, bh = x + 26, y + 412, card_w - 52, 26
        d.text((bx, by - 30), "主色占比（HSV 色系归类）", font=font(18, True), fill="#3A3A33")
        fp = prof["family_pct"]
        cx = bx
        for name, hexv, pct in sorted(zip(FAMILY_NAMES, FAMILY_HEX, fp), key=lambda t: -t[2]):
            if pct <= 0: continue
            if cx >= bx + bw: break
            w = max(1, min(int(round(bw * pct / 100.0)), bx + bw - cx))
            d.rectangle([cx, by, cx + w, by + bh], fill=hexv)
            cx += w
        d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=6, outline="#D9D1C2", width=1)
        # list top 5 families
        items = sorted(zip(FAMILY_NAMES, FAMILY_HEX, fp), key=lambda t: -t[2])[:5]
        for j, (name, hexv, pct) in enumerate(items):
            col = j % 2; row = j // 2
            lx = bx + col * (bw // 2); ly = by + 44 + row * 34
            d.rounded_rectangle([lx, ly + 4, lx + 22, ly + 26], radius=5, fill=hexv)
            d.text((lx + 30, ly), f"{name}  {pct:.1f}%", font=font(18), fill="#33332C")
        # kmeans colours
        ky = y + 566
        d.text((bx, ky - 4), "K-means 主色团（像素占比）", font=font(16, True), fill="#6B6459")
        kx = bx
        kstep = 70 if bw >= 430 else 63
        for c in prof["kmeans_colors"][:6]:
            d.rounded_rectangle([kx, ky + 26, kx + 54, ky + 56], radius=8, fill=c["hex"], outline="#CCCCCC")
            d.text((kx + 4, ky + 58), f'{c["pct"]:.0f}%', font=font(15), fill="#4A463D")
            kx += kstep
    img.save(out_path, quality=92)


def main():
    t0 = time.time()
    cfg = json.load(open("config/skus.json", encoding="utf-8"))
    skus = cfg["skus"]
    os.makedirs("data/refs", exist_ok=True); os.makedirs("outputs", exist_ok=True)
    profiles, refs, log = {}, {}, {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "items": []}
    for s in skus:
        bgr = imread(s["ref_raw"])
        mask = make_mask(bgr)
        ys, xs = np.where(mask)
        pad = 6
        y0, y1 = max(0, ys.min() - pad), min(bgr.shape[0], ys.max() + 1 + pad)
        x0, x1 = max(0, xs.min() - pad), min(bgr.shape[1], xs.max() + 1 + pad)
        crop = bgr[y0:y1, x0:x1].copy(); cm = mask[y0:y1, x0:x1].copy()
        d = f"data/refs/{s['id']}"; os.makedirs(d, exist_ok=True)
        rgba = np.dstack([crop[..., ::-1], (cm * 255).astype(np.uint8)])
        Image.fromarray(rgba, "RGBA").save(f"{d}/cutout.png")
        onwhite = crop.copy(); onwhite[~cm] = 255
        Image.fromarray(onwhite[..., ::-1]).save(f"{d}/ref_crop.png")
        refs[s["id"]] = f"{d}/cutout.png"
        vec, parts = extract_features(crop, cm, return_parts=True)
        prof = {
            "id": s["id"], "name": s["name"], "spec": s["spec"],
            "ref_raw": s["ref_raw"], "crop_size_wh": [int(crop.shape[1]), int(crop.shape[0])],
            "aspect_wh": round(float(crop.shape[1] / crop.shape[0]), 3),
            "foreground_ratio_in_crop": round(float(cm.mean()), 4),
            "family_pct": [round(float(v) * 100, 1) for v in parts["family_props"]],
            "strip_family_pct": [[round(float(v) * 100, 1) for v in row] for row in parts["strips"]],
            "kmeans_colors": kmeans_colors(crop, cm, k=6),
            "feature_dim": int(vec.shape[0]),
            "source": s.get("ref_source", {}),
        }
        json.dump(prof, open(f"{d}/profile.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        profiles[s["id"]] = prof
        log["items"].append({"sku": s["id"], "ref_raw": s["ref_raw"], "crop": prof["crop_size_wh"],
                             "aspect": prof["aspect_wh"], "family_pct_top3": sorted(zip(FAMILY_NAMES, prof["family_pct"]), key=lambda t: -t[1])[:3]})
        print(s["id"], "crop", prof["crop_size_wh"], "aspect", prof["aspect_wh"])
        print("   top families:", [(n, p) for n, p in sorted(zip(FAMILY_NAMES, prof["family_pct"]), key=lambda t: -t[1])[:5]])
        print("   kmeans:", [(c["hex"], c["pct"]) for c in prof["kmeans_colors"]])
    np.savez("data/refs/ref_features.npz", ids=np.array([s["id"] for s in skus]),
             X=np.stack([extract_features(imread(profiles[s["id"]]["ref_raw"]), make_mask(imread(profiles[s["id"]]["ref_raw"]))) for s in skus]))
    draw_profile_card(skus, profiles, refs, "outputs/features_skus.png")
    log["seconds"] = round(time.time() - t0, 2)
    json.dump(log, open("logs/preprocess.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("done in", log["seconds"], "s")


if __name__ == "__main__":
    main()
