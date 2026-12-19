# -*- coding: utf-8 -*-
"""Train the compartment-pile classifier (v2 approach).

Each training sample is a wide bin-like canvas filled with MANY overlapping
copies of one SKU (piles/heaps), matching the real "one compartment = one SKU
pile" layout. Uses the same 119-dim colour features and MLP as the facing model.
Saves models/pile_clf.npz + models/pile_train_metrics.json.
"""
import os, sys, json, time
import numpy as np
import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
os.chdir(ROOT)
from colorfeatures import extract_features
from train_model import MLP, colour_jitter, class_names, sample_bg
from make_synthetic_bins import cut, rot_alpha, paste, jitter_pack

N_PER_CLASS = 500
SEED = 77


def make_pile_canvas(sku, rng):
    Wc = int(rng.uniform(270, 360)); Hc = int(rng.uniform(108, 155))
    canvas = sample_bg(rng, Hc, Wc)
    im = cut(sku); asp = im.shape[1] / im.shape[0]
    if sku in ("lays_original", "lays_cucumber"):
        for row, (cy, n, hf) in enumerate([(0.36, 4, 0.68), (0.66, 3, 0.80)]):
            hgt = int(Hc * hf * rng.uniform(0.92, 1.08)); wid = int(hgt * asp * rng.uniform(0.94, 1.06))
            hgt = max(20, hgt); wid = max(15, wid)
            span = Wc - wid + 8
            for c in range(n):
                x = -4 + span * ((c + rng.uniform(0.1, 0.9)) / n) + rng.uniform(-5, 5)
                y = Hc * cy - hgt / 2 + rng.uniform(-Hc * 0.04, Hc * 0.04)
                p = rot_alpha(cv2.resize(im, (wid, hgt), interpolation=cv2.INTER_AREA), rng.uniform(-6, 6))
                p = jitter_pack(p, rng)
                paste(canvas, p, x, y)
    elif sku == "oreo_original":
        rows = int(rng.randint(3, 5)); cols = 3
        wid = int(Wc * rng.uniform(0.26, 0.33)); hgt = max(12, int(wid / asp))
        for r in range(rows):
            for c in range(cols):
                x = (Wc - wid * cols) / 2 + c * wid + rng.uniform(-4, 4)
                y = 2 + r * (Hc - hgt - 2) / max(1, rows - 1) + rng.uniform(-2, 2)
                p = rot_alpha(cv2.resize(im, (wid, hgt), interpolation=cv2.INTER_AREA), rng.uniform(-3, 3))
                p = jitter_pack(p, rng)
                paste(canvas, p, x, y)
    else:  # xiangbala_egg
        rows = int(rng.randint(3, 4)); cols = int(rng.randint(3, 5))
        wid = int(Wc * rng.uniform(0.17, 0.24)); hgt = max(18, int(wid / asp))
        for r in range(rows):
            for c in range(cols):
                x = (Wc - wid * cols) / 2 + c * wid + rng.uniform(-4, 4)
                y = 1 + r * (Hc - hgt + 10) / max(1, rows - 1) + rng.uniform(-3, 3)
                p = rot_alpha(cv2.resize(im, (wid, hgt), interpolation=cv2.INTER_AREA), rng.uniform(-5, 5))
                p = jitter_pack(p, rng)
                paste(canvas, p, x, y)
    return canvas


def make_other_canvas(rng, skus):
    Wc = int(rng.uniform(270, 360)); Hc = int(rng.uniform(108, 155))
    mode = rng.rand()
    canvas = sample_bg(rng, Hc, Wc)
    if mode < 0.34:
        # empty bin / shelf background with slight horizontal shading only
        if rng.rand() < 0.4:
            col = int(rng.uniform(200, 236))
            cv2.rectangle(canvas, (0, Hc - int(Hc * 0.10)), (Wc, Hc), (col, col - 12, col - 30), -1)
        return canvas
    if mode < 0.60:
        # mixed pile of two different SKUs -> should be rejected as "other / 待复核"
        for sku in rng.choice(skus, size=2, replace=False):
            for _ in range(3):
                im = cut(sku); asp = im.shape[1] / im.shape[0]
                hgt = int(Hc * rng.uniform(0.55, 0.85)); wid = int(hgt * asp)
                p = rot_alpha(cv2.resize(im, (wid, hgt), interpolation=cv2.INTER_AREA), rng.uniform(-5, 5))
                p = jitter_pack(p, rng)
                paste(canvas, p, rng.uniform(-10, Wc - wid * 0.4), rng.uniform(0, Hc - hgt * 0.5))
        return canvas
    # unknown packaging: hue-shifted / desaturated single packs piles
    src_sku = skus[rng.randint(len(skus))]
    im = cut(src_sku).copy()
    hsv = cv2.cvtColor(im[..., :3], cv2.COLOR_BGR2HSV).astype(np.int32)
    colored = hsv[..., 1] > 70
    med = float(np.median(hsv[..., 0][colored])) if colored.any() else 30.0
    if rng.rand() < 0.75:
        anchor = float(rng.choice([165, 150, 172]))
        hsv[..., 0] = (hsv[..., 0] + int(round((anchor - med) % 180))) % 180
    else:
        hsv[..., 1] = np.clip(hsv[..., 1] * rng.uniform(0.05, 0.35), 0, 255)
    im[..., :3] = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR)
    asp = im.shape[1] / im.shape[0]
    for _ in range(rng.randint(4, 8)):
        hgt = int(Hc * rng.uniform(0.45, 0.8)); wid = int(hgt * asp)
        p = rot_alpha(cv2.resize(im, (wid, hgt), interpolation=cv2.INTER_AREA), rng.uniform(-6, 6))
        p = jitter_pack(p, rng)
        paste(canvas, p, rng.uniform(-10, Wc - wid * 0.5), rng.uniform(0, Hc - hgt * 0.5))
    return canvas


def main():
    t0 = time.time()
    cfg = json.load(open("config/skus.json", encoding="utf-8"))
    skus = [s["id"] for s in cfg["skus"]]
    classes = class_names([{"id": s} for s in skus])
    rng = np.random.RandomState(SEED)
    X, y = [], []
    for ci, sid in enumerate(skus):
        for k in range(N_PER_CLASS):
            cv = colour_jitter(make_pile_canvas(sid, rng), rng)
            X.append(extract_features(cv)); y.append(ci)
        print("pile samples", sid, N_PER_CLASS)
    other_idx = len(skus)
    for k in range(N_PER_CLASS):
        cv = colour_jitter(make_other_canvas(rng, skus), rng)
        X.append(extract_features(cv)); y.append(other_idx)
    X = np.stack(X).astype(np.float32); y = np.array(y, dtype=np.int64)
    print("dataset", X.shape, np.bincount(y), classes)
    rng2 = np.random.RandomState(7); tr, va = [], []
    for c in range(len(classes)):
        idx = np.where(y == c)[0]; rng2.shuffle(idx); cut_ = int(len(idx) * 0.8)
        tr += list(idx[:cut_]); va += list(idx[cut_:])
    tr = np.array(tr); va = np.array(va); rng2.shuffle(tr)
    model = MLP(X.shape[1], 48, len(classes), seed=3)
    bs = 64; epochs = 80
    for ep in range(epochs):
        rng2.shuffle(tr); loss = 0
        for s in range(0, len(tr), bs):
            loss += model.step(X[tr[s:s + bs]], y[tr[s:s + bs]], lr=0.004 * (0.5 ** (ep / 50)))
        if ep % 20 == 0 or ep == epochs - 1:
            print(f"epoch {ep:3d} loss {loss / max(1, len(tr)//bs):.3f} val_acc {(model.predict(X[va]).argmax(1) == y[va]).mean():.3f}")
    pv = model.predict(X[va]).argmax(1)
    cm = np.zeros((len(classes), len(classes)), np.int64)
    for a, b in zip(y[va], pv): cm[a, b] += 1
    acc = float((pv == y[va]).mean())
    os.makedirs("models", exist_ok=True)
    np.savez("models/pile_clf.npz", W1=model.W1, b1=model.b1, W2=model.W2, b2=model.b2,
             classes=np.array(classes), feature_dim=X.shape[1], seed=SEED)
    metrics = {"train_size": int(len(tr)), "val_size": int(len(va)), "epochs": epochs,
               "val_accuracy": acc, "classes": classes, "confusion_matrix": cm.tolist(),
               "feature_dim": int(X.shape[1]), "n_per_class": N_PER_CLASS,
               "note": "验证集为参考抠图合成的多件堆叠变体；other 含空隔间、混放、换色难负样本。只说明合成域可分，不代表真实门店准确率。",
               "seconds": round(time.time() - t0, 1)}
    json.dump(metrics, open("models/pile_train_metrics.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved models/pile_clf.npz val_acc", round(acc, 4), "confusion:\n", cm)


if __name__ == "__main__":
    main()
