# -*- coding: utf-8 -*-
"""Step 2 of the PoC: "pretrain" a tiny SKU classifier from the 3 reference packs.

Only 3 clean pack shots exist, so we synthesise shelf-like samples from them:
downscale, slight rotate/stretch, shelf-coloured background, colour-temperature /
brightness jitter, blur, noise and a shelf-lip occlusion.  An extra "other"
class is made by hue-shifting / desaturating the packs so that non-target
packages can be rejected as 非目标 instead of forced into one of the 3 SKUs.

Model: 119 -> 48 -> 4 MLP, pure numpy, saved as models/sku_clf.npz.
"""
import os, sys, json, time
import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from colorfeatures import extract_features

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
N_PER_CLASS = 420
SEED = 42


def class_names(skus):
    """Class index order follows config/skus.json, with `other` last."""
    return [s["id"] for s in skus] + ["other"]

BG_PALETTE = [
    ((236, 226, 205), 0.30),  # shelf back cream
    ((210, 180, 140), 0.16),  # wood
    ((176, 178, 176), 0.14),  # metal
    ((248, 246, 240), 0.10),  # white
    ((70, 58, 46), 0.05),     # dark shadow
    ((230, 150, 60), 0.05),   # neighbour warm colours...
    ((210, 80, 80), 0.05),
    ((120, 170, 90), 0.05),
    ((90, 120, 200), 0.05),
    ((220, 120, 160), 0.05),
]


def sample_bg(rng, h, w):
    cols = [c for c, p in BG_PALETTE]; ps = np.array([p for c, p in BG_PALETTE]); ps = ps / ps.sum()
    base = np.array(cols[rng.choice(len(cols), p=ps)], dtype=np.float32)
    top = base * rng.uniform(0.90, 1.10) + rng.normal(0, 4, 3)
    bot = base * rng.uniform(0.82, 1.05) + rng.normal(0, 4, 3)
    t = np.linspace(0, 1, h)[:, None, None]
    arr = top[None, None, :] * (1 - t) + bot[None, None, :] * t
    arr = np.repeat(arr, w, axis=1)
    arr += rng.normal(0, 3.5, (h, w, 3))
    return np.clip(arr, 0, 255).astype(np.uint8)


def paste_rgba(canvas, rgba, x, y):
    h, w = rgba.shape[:2]
    H, W = canvas.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0: return canvas
    sub = rgba[y0 - y:y1 - y, x0 - x:x1 - x]
    a = sub[..., 3:4].astype(np.float32) / 255.0
    region = canvas[y0:y1, x0:x1].astype(np.float32)
    region = region * (1 - a) + sub[..., :3].astype(np.float32) * a
    canvas[y0:y1, x0:x1] = region.astype(np.uint8)
    return canvas


def augment_target(rgba, rng, hmin, hmax):
    H, W = rgba.shape[:2]
    h_new = int(rng.uniform(hmin, hmax))
    s = h_new / H
    w_new = max(8, int(W * s * rng.uniform(0.92, 1.08)))
    h_new = max(8, int(h_new * rng.uniform(0.94, 1.06)))
    interp = cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR
    small = cv2.resize(rgba, (w_new, h_new), interpolation=interp)
    # slight rotation
    ang = rng.uniform(-3.5, 3.5)
    M = cv2.getRotationMatrix2D((w_new / 2, h_new / 2), ang, 1.0)
    cos, sin = abs(M[0, 0]), abs(M[0, 1])
    nw, nh = int(h_new * sin + w_new * cos) + 6, int(h_new * cos + w_new * sin) + 6
    M[0, 2] += nw / 2 - w_new / 2; M[1, 2] += nh / 2 - h_new / 2
    rot = cv2.warpAffine(small, M, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    ml = int(nw * rng.uniform(0.05, 0.22)); mr = int(nw * rng.uniform(0.05, 0.22))
    mt = int(nh * rng.uniform(0.02, 0.14)); mb = int(nh * rng.uniform(0.04, 0.20))
    Wc, Hc = min(330, nw + ml + mr), min(330, nh + mt + mb)
    canvas = sample_bg(rng, Hc, Wc)
    x = max(0, min(Wc - nw, ml)); y = max(0, min(Hc - nh, mt))
    canvas = paste_rgba(canvas, rot, x, y)
    # shelf lip / wire occlusion at the bottom
    if rng.rand() < 0.45:
        lip_h = int(Hc * rng.uniform(0.025, 0.09))
        col = [(120, 118, 112), (170, 166, 158), (205, 197, 182), (70, 62, 52)][rng.randint(4)]
        y0 = Hc - lip_h - rng.randint(0, max(1, int(Hc * 0.03)))
        overlay = canvas.copy()
        cv2.rectangle(overlay, (0, y0), (Wc, y0 + lip_h), col, -1)
        if rng.rand() < 0.5:
            cv2.line(overlay, (0, max(0, y0 - rng.randint(2, 6))), (Wc, max(0, y0 - rng.randint(2, 6))), (90, 90, 92), 2)
        alpha = rng.uniform(0.6, 0.95)
        canvas = cv2.addWeighted(overlay, alpha, canvas, 1 - alpha, 0)
    # top-lit shading (store downlights leave the lower bag darker)
    if rng.rand() < 0.55:
        shade = rng.uniform(0.66, 0.94)
        ramp = np.linspace(1.0, shade, Hc, dtype=np.float32)[:, None, None]
        canvas = np.clip(canvas.astype(np.float32) * ramp, 0, 255).astype(np.uint8)
    # red / gold promo stickers or shelf-talkers on the upper part of the bag
    if rng.rand() < 0.40:
        overlay = canvas.copy()
        for _ in range(rng.randint(1, 3)):
            x0 = int(Wc * rng.uniform(0.12, 0.62)); y0 = int(Hc * rng.uniform(0.0, 0.32))
            ww = int(Wc * rng.uniform(0.18, 0.42)); hh = int(Hc * rng.uniform(0.05, 0.15))
            col = [(30, 25, 215), (20, 185, 250), (20, 205, 255), (30, 30, 200)][rng.randint(4)]
            pts = np.array([[x0, y0 + hh // 3], [x0 + ww // 2, y0], [x0 + ww, y0 + hh // 4], [x0 + ww, y0 + hh], [x0 + ww // 3, y0 + hh * 9 // 10]])
            cv2.fillPoly(overlay, [pts], col)
        a2 = rng.uniform(0.55, 0.9)
        canvas = cv2.addWeighted(overlay, a2, canvas, 1 - a2, 0)
    return canvas


def augment_other(rgba, rng, hmin, hmax):
    """Hue-rotated / desaturated / low-saturation versions of the packs."""
    canvas = augment_target(rgba, rng, hmin, hmax)
    hsv = cv2.cvtColor(canvas, cv2.COLOR_BGR2HSV).astype(np.int32)
    mode = rng.rand()
    if mode < 0.72:
        # move the pack's dominant hue to the red/orange/purple arc (0-15 or
        # 140-180).  We deliberately do NOT use arbitrary +/- hue shifts: those
        # collide with the yellow/green/blue ranges of the 3 target SKUs and
        # teach the model to reject genuine dark-green cucumber packs.
        colored = hsv[..., 1] > 70
        med = float(np.median(hsv[..., 0][colored])) if colored.any() else 30.0
        anchor = float(rng.choice([165, 172, 150]))
        shift = (anchor - med) % 180
        hsv[..., 0] = (hsv[..., 0] + int(round(shift))) % 180
        hsv[..., 1] = np.clip(hsv[..., 1] * rng.uniform(0.8, 1.2), 0, 255)
    elif mode < 0.88:
        hsv[..., 1] = np.clip(hsv[..., 1] * rng.uniform(0.05, 0.4), 0, 255)
    else:
        # plain coloured texture patch (no pack)
        H, W = canvas.shape[:2]
        col = np.array([[90, 60, 180], [60, 90, 200], [160, 70, 90], [70, 150, 150], [190, 190, 190], [50, 50, 50]])[rng.randint(6)]
        canvas = np.full((H, W, 3), col, np.uint8)
        canvas = cv2.GaussianBlur(canvas, (0, 0), 6)
        canvas = np.clip(canvas.astype(np.float32) + rng.normal(0, 8, canvas.shape), 0, 255).astype(np.uint8)
    return cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR)


def colour_jitter(canvas, rng):
    x = canvas.astype(np.float32)
    # per-channel gain (warm/cool cast) then brightness / contrast
    gains = np.array([rng.uniform(0.93, 1.07), rng.uniform(0.95, 1.05), rng.uniform(0.93, 1.07)], np.float32)
    x = x * gains[None, None, :]
    x = (x - 128) * rng.uniform(0.86, 1.14) + 128
    x = x * rng.uniform(0.74, 1.22)
    # saturation jitter
    gray = cv2.cvtColor(np.clip(x, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
    sat = rng.uniform(0.78, 1.22)
    x = gray[..., None] + (x - gray[..., None]) * sat
    # small hue shift
    hsv = cv2.cvtColor(np.clip(x, 0, 255).astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.int32)
    hsv[..., 0] = (hsv[..., 0] + int(rng.uniform(-3, 3))) % 180
    x = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
    # blur + noise
    sigma = rng.uniform(0.25, 1.5)
    if sigma > 0.3:
        x = cv2.GaussianBlur(x, (0, 0), sigma)
    x = x + rng.normal(0, rng.uniform(1.0, 4.5), x.shape)
    return np.clip(x, 0, 255).astype(np.uint8)


def build_dataset(skus):
    rng = np.random.RandomState(SEED)
    X, y = [], []
    for ci, sku in enumerate(skus):
        rgba = cv2.imdecode(np.fromfile(f"data/refs/{sku['id']}/cutout.png", dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        H, W = rgba.shape[:2]
        hmin, hmax = (60, 110) if sku["id"] == "oreo_original" else (110, 220)
        for k in range(N_PER_CLASS):
            cv = augment_target(rgba, rng, hmin, hmax)
            cv = colour_jitter(cv, rng)
            X.append(extract_features(cv)); y.append(ci)
        print("generated", sku["id"], N_PER_CLASS, "samples")
    # other class from all registered reference packs
    rng2 = np.random.RandomState(SEED + 1)
    per = N_PER_CLASS // len(skus) + 1
    other_idx = len(skus)
    for sku in skus:
        rgba = cv2.imdecode(np.fromfile(f"data/refs/{sku['id']}/cutout.png", dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        hmin, hmax = (60, 110) if sku["id"] == "oreo_original" else (110, 220)
        for k in range(per):
            if len(y) >= (len(skus) + 1) * N_PER_CLASS: break
            cv = augment_other(rgba, rng2, hmin, hmax)
            cv = colour_jitter(cv, rng2)
            X.append(extract_features(cv)); y.append(other_idx)
    return np.stack(X).astype(np.float32), np.array(y, dtype=np.int64)


class MLP:
    def __init__(self, din, dh, ncls, seed=0):
        rng = np.random.RandomState(seed)
        self.W1 = (rng.randn(din, dh) * np.sqrt(2.0 / din) * 0.35).astype(np.float32); self.b1 = np.zeros(dh, np.float32)
        self.W2 = (rng.randn(dh, ncls) * np.sqrt(2.0 / dh) * 0.35).astype(np.float32); self.b2 = np.zeros(ncls, np.float32)
        self.m = [np.zeros_like(p) for p in self.params()]; self.v = [np.zeros_like(p) for p in self.params()]; self.t = 0

    def params(self): return [self.W1, self.b1, self.W2, self.b2]

    def forward(self, X):
        z1 = X @ self.W1 + self.b1; h = np.maximum(z1, 0)
        logits = h @ self.W2 + self.b2
        e = np.exp(logits - logits.max(axis=1, keepdims=True)); p = e / e.sum(axis=1, keepdims=True)
        return z1, h, logits, p

    def step(self, X, y, lr=0.003, wd=1e-4):
        z1, h, logits, p = self.forward(X)
        n = len(X)
        dlog = p.copy(); dlog[np.arange(n), y] -= 1; dlog /= n
        gW2 = h.T @ dlog + wd * self.W2; gb2 = dlog.sum(0)
        dh = dlog @ self.W2.T; dz1 = dh * (z1 > 0)
        gW1 = X.T @ dz1 + wd * self.W1; gb1 = dz1.sum(0)
        grads = [gW1, gb1, gW2, gb2]
        self.t += 1
        for i, (P, G) in enumerate(zip(self.params(), grads)):
            self.m[i] = 0.9 * self.m[i] + 0.1 * G; self.v[i] = 0.999 * self.v[i] + 0.001 * (G * G)
            mh = self.m[i] / (1 - 0.9 ** self.t); vh = self.v[i] / (1 - 0.999 ** self.t)
            P -= lr * mh / (np.sqrt(vh) + 1e-8)
        return float(-np.log(p[np.arange(n), y] + 1e-9).mean())

    def predict(self, X):
        return self.forward(X)[3]


def main():
    t0 = time.time()
    cfg = json.load(open("config/skus.json", encoding="utf-8"))
    skus = cfg["skus"]
    classes = class_names(skus)
    X, y = build_dataset(skus)
    print("dataset", X.shape, np.bincount(y), "classes", classes)
    # stratified split
    rng = np.random.RandomState(7); tr, va = [], []
    for c in range(len(classes)):
        idx = np.where(y == c)[0]; rng.shuffle(idx); cut = int(len(idx) * 0.8)
        tr += list(idx[:cut]); va += list(idx[cut:])
    tr = np.array(tr); va = np.array(va); rng.shuffle(tr)
    model = MLP(X.shape[1], 48, len(classes), seed=1)
    bs = 64; epochs = 80
    for ep in range(epochs):
        rng.shuffle(tr); loss = 0
        for s in range(0, len(tr), bs):
            loss += model.step(X[tr[s:s + bs]], y[tr[s:s + bs]], lr=0.004 * (0.5 ** (ep / 50)))
        if ep % 10 == 0 or ep == epochs - 1:
            pv = model.predict(X[va]); acc = (pv.argmax(1) == y[va]).mean()
            print(f"epoch {ep:3d} loss {loss / max(1, len(tr)//bs):.3f} val_acc {acc:.3f}")
    pv = model.predict(X[va]).argmax(1)
    cm = np.zeros((len(classes), len(classes)), np.int64)
    for a, b in zip(y[va], pv): cm[a, b] += 1
    acc = float((pv == y[va]).mean())
    os.makedirs("models", exist_ok=True)
    np.savez("models/sku_clf.npz", W1=model.W1, b1=model.b1, W2=model.W2, b2=model.b2,
             classes=np.array(classes), feature_dim=X.shape[1], seed=SEED)
    metrics = {"train_size": int(len(tr)), "val_size": int(len(va)), "epochs": epochs,
               "val_accuracy": acc, "classes": classes,
               "confusion_matrix": cm.tolist(), "feature_dim": int(X.shape[1]),
               "note": "验证集为同一批参考图的合成增广变体，只说明合成域可分性，不代表真实货架准确率",
               "seconds": round(time.time() - t0, 1)}
    json.dump(metrics, open("models/train_metrics.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # save a compact sample sheet of augmentations for the report
    save_aug_examples(skus)
    print("saved models/sku_clf.npz val_acc", round(acc, 4), "confusion:\n", cm)


def save_aug_examples(skus):
    rng = np.random.RandomState(123)
    tiles = []
    for sku in skus:
        rgba = cv2.imdecode(np.fromfile(f"data/refs/{sku['id']}/cutout.png", dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        hmin, hmax = (60, 110) if sku["id"] == "oreo_original" else (110, 220)
        for k in range(3):
            cv = colour_jitter(augment_target(rgba, rng, hmin, hmax), rng)
            tiles.append(cv)
    cv2.imencode(".jpg", make_grid(tiles, cols=len(skus), cell=260), [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tofile("outputs/aug_examples.jpg")


def make_grid(imgs, cols=3, cell=260):
    rows = (len(imgs) + cols - 1) // cols
    grid = np.full((rows * cell, cols * cell, 3), 245, np.uint8)
    for i, im in enumerate(imgs):
        h, w = im.shape[:2]; s = min((cell - 14) / w, (cell - 14) / h)
        t = cv2.resize(im, (int(w * s), int(h * s)))
        r, c = divmod(i, cols); y = r * cell + (cell - t.shape[0]) // 2; x = c * cell + (cell - t.shape[1]) // 2
        grid[y:y + t.shape[0], x:x + t.shape[1]] = t
    return grid


if __name__ == "__main__":
    main()
