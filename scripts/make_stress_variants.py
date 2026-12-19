# -*- coding: utf-8 -*-
"""Controlled stress variants of the real Lay's shelf photo 012.jpg.

Covers three camera-condition axes with known ground truth (same layout as the
clean photo: top two layers = lays_original, bottom layer = lays_cucumber):
  far      : downscale (simulates larger camera distance -> fewer px per facing)
  blur     : Gaussian defocus/motion blur increasing sigma
  barrel   : radial lens distortion (fisheye-like barrel bowing of shelf lines)
  combined : barrel + downscale + blur + JPEG compression (harsh camera)
"""
import os, json, math
import numpy as np
import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
SRC = "data/raw/shelf_target/012.jpg"
OUT = "data/stress/derived"
EXPECTED = ["lays_original", "lays_original", "lays_cucumber"]


def imread(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def imwrite(p, img, quality=95):
    ext = os.path.splitext(p)[1].lower()
    params = [cv2.IMWRITE_JPEG_QUALITY, quality] if ext in (".jpg", ".jpeg") else []
    ok, buf = cv2.imencode(ext, img, params)
    if not ok: raise RuntimeError("encode failed " + p)
    buf.tofile(p)


def barrel(img, k1, k2=0.0):
    h, w = img.shape[:2]
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    f = 0.5 * math.sqrt(w * w + h * h)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xs - cx) / f; dy = (ys - cy) / f
    r2 = dx * dx + dy * dy
    factor = 1.0 + k1 * r2 + k2 * r2 * r2
    mapx = cx + dx * factor * f; mapy = cy + dy * factor * f
    return cv2.remap(img, mapx.astype(np.float32), mapy.astype(np.float32), cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REPLICATE)


def resize_w(img, width):
    h, w = img.shape[:2]
    return cv2.resize(img, (width, int(round(h * width / w))), interpolation=cv2.INTER_AREA)


def gauss(img, sigma):
    return cv2.GaussianBlur(img, (0, 0), sigma)


def add_noise(img, sigma, seed=0):
    rng = np.random.RandomState(seed)
    return np.clip(img.astype(np.float32) + rng.normal(0, sigma, img.shape), 0, 255).astype(np.uint8)


def main():
    os.makedirs(OUT, exist_ok=True)
    base = imread(SRC)
    variants = []

    def save(name, img, family, param, quality=93):
        fp = os.path.join(OUT, name + (".jpg" if family in ("far", "combined") else ".png"))
        imwrite(fp, img, quality)
        # measure effective resolution (px per facing) from the known pitch: 114 px on 750px width
        h, w = img.shape[:2]
        variants.append({"name": name, "path": fp, "family": family, "param": param,
                         "size_wh": [int(w), int(h)], "expected": EXPECTED})

    # 0 clean baseline copy (not recomputed)
    save("clean_750", base, "baseline", "original")
    # far: downscale only (camera farther -> fewer pixels per facing)
    for w in (500, 375, 250, 188, 150):
        save(f"far_w{w}", resize_w(base, w), "far", f"width={w}px")
    # blur: increasing Gaussian sigma at original size
    for s in (1.5, 2.5, 4.0, 6.0):
        save(f"blur_s{s}", gauss(base, s), "blur", f"gaussian sigma={s}px (750x500)")
    # barrel distortion (negative k1 -> barrel/fisheye-like); mild JPEG not used (PNG)
    for k in (0.15, 0.25, 0.35, 0.45):
        save(f"barrel_k{k}", barrel(base, -k), "barrel", f"radial k1=-{k}")
    # combined harsh conditions
    c1 = resize_w(barrel(base, -0.25), 375)
    c1 = gauss(c1, 1.7)
    save("combined_mid", c1, "combined", "barrel k1=-0.25 + width 375px + sigma 1.7 + jpeg q60", quality=60)
    c2 = resize_w(barrel(base, -0.35), 250)
    c2 = gauss(c2, 1.6)
    c2 = add_noise(c2, 4.0)
    save("combined_hard", c2, "combined", "barrel k1=-0.35 + width 250px + sigma 1.6 + noise 4 + jpeg q45", quality=45)

    json.dump({"source": SRC, "expected_per_layer": EXPECTED,
               "note": "由真实乐事货架实拍 012.jpg 经受控变换生成，用于量化远距/模糊/镜头畸变对同一识别流水线的影响；ground truth 与干净图相同（3 层：原味、原味、黄瓜味）。",
               "variants": variants}, open(os.path.join(OUT, "variants.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("variants:", len(variants))


if __name__ == "__main__":
    main()
