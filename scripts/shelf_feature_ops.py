# -*- coding: utf-8 -*-
"""Feature registration + real-image validation helpers for the shelf-inspector UI.

Subcommands:
  info  --image <path>
        -> JSON: 119-d colour feature + interpretable colour families for ONE image
  seed  --store <entries.json> --dir <dir> [--force]
        -> create the built-in 4 SKU feature entries (single product image +
           single compartment image from the labelled bins_correct scene)
  validate --image <path> --store <entries.json>
        -> JSON: pile-classifier probability/confidence for the uploaded image +
           similarity matches against the saved feature entries
All inference is local CPU (numpy / OpenCV); uploads are never sent anywhere.
"""
import os, sys, json, argparse, datetime, time, hashlib
import numpy as np
import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
os.chdir(ROOT)
from colorfeatures import extract_features, FAMILY_NAMES, FAMILY_HEX
from detect_shelf import load_model, predict

SHORT = {"lays_original": "乐事原味", "lays_cucumber": "乐事黄瓜味", "oreo_original": "奥利奥原味", "xiangbala_egg": "乡巴佬卤蛋", "other": "其他 / 未识别"}
HEX = {"lays_original": "#F2D024", "lays_cucumber": "#6FB34A", "oreo_original": "#2254A8", "xiangbala_egg": "#B58A3A", "other": "#8C8C8C"}
BG = (247, 245, 240)


def imread_any(path):
    """Read an image (Unicode safe). Returns (BGR uint8, mask bool|None)."""
    data = np.fromfile(path, dtype=np.uint8)
    im = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    if im is None: raise ValueError("图片无法解码")
    mask = None
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    elif im.shape[2] == 4:
        a = im[..., 3].astype(np.float32) / 255.0
        m = a > 0.08
        if int(m.sum()) > 0.03 * m.size:
            bg = np.array([BG[2], BG[1], BG[0]], np.float32)  # RGB->BGR
            rgb = im[..., :3].astype(np.float32)
            out = rgb * a[..., None] + bg[None, None, :] * (1 - a[..., None])
            im = out.astype(np.uint8); mask = m
        else:
            im = im[..., :3].copy()
    return im, mask


def save_display_jpg(im, path, max_side=460):
    h, w = im.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1.0: im = cv2.resize(im, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tofile(path)


def auto_subject_mask(bgr):
    """Heuristic foreground mask for opaque uploads: pixels differing from the
    border/background median in Lab space. Returns None when unsafe."""
    h, w = bgr.shape[:2]
    if h < 16 or w < 16: return None
    strip = max(2, int(min(h, w) * 0.05))
    try:
        border = np.concatenate([bgr[:strip].reshape(-1, 3), bgr[-strip:].reshape(-1, 3), bgr[:, :strip].reshape(-1, 3), bgr[:, -strip:].reshape(-1, 3)])
        bg = np.median(cv2.cvtColor(border.reshape(-1, 1, 3), cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32), axis=0)
        lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
        diff = np.linalg.norm(lab - bg[None, None, :], axis=2)
        m = (diff > 24).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        frac = float(m.mean())
        if frac < 0.06 or frac > 0.97: return None
        return m.astype(bool)
    except Exception:
        return None


def feature_info_from_image(bgr, mask=None):
    h, w = bgr.shape[:2]
    if mask is None:
        mask = auto_subject_mask(bgr)
    mask2 = np.ones((h, w), bool) if mask is None else mask.astype(bool)
    if mask2.sum() < 16: mask2 = np.ones((h, w), bool)
    vec, parts = extract_features(bgr, mask2, return_parts=True)
    fp = (parts["family_props"] * 100.0).astype(float)
    families = [{"name": FAMILY_NAMES[i], "hex": FAMILY_HEX[i], "pct": round(float(fp[i]), 1)} for i in range(len(FAMILY_NAMES))]
    top = sorted(range(len(FAMILY_NAMES)), key=lambda i: -fp[i])[:4]
    top_colors = [{"name": FAMILY_NAMES[i], "hex": FAMILY_HEX[i], "pct": round(float(fp[i]), 1)} for i in top if fp[i] >= 0.5]
    if not top_colors: top_colors = [{"name": FAMILY_NAMES[i], "hex": FAMILY_HEX[i], "pct": round(float(fp[i]), 1)} for i in top[:2]]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    mean_bgr = bgr[mask2].mean(axis=0)
    return {
        "width": w, "height": h, "dominant": FAMILY_NAMES[int(np.argmax(fp))],
        "families": families, "top_colors": top_colors,
        "mean_rgb": [int(round(float(mean_bgr[2]))), int(round(float(mean_bgr[1]))), int(round(float(mean_bgr[0])))],
        "brightness": round(float(hsv[..., 2][mask2].mean()), 1),
        "saturation": round(float(hsv[..., 1][mask2].mean()), 1),
        "feature_dim": int(len(vec)), "vec": [round(float(x), 6) for x in vec],
        "source_pixels": int(mask2.sum()),
    }


def feature_info(path):
    bgr, mask = imread_any(path)
    info = feature_info_from_image(bgr, mask)
    return info


def cosine_pct(a, b):
    a = np.asarray(a, np.float32); b = np.asarray(b, np.float32)
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na <= 1e-9 or nb <= 1e-9: return 0.0
    return round(max(0.0, min(1.0, float(np.dot(a, b) / (na * nb)))) * 100.0, 1)


def consistency_pct(p, s):
    fp = {x["name"]: x["pct"] for x in p["families"]}; fs = {x["name"]: x["pct"] for x in s["families"]}
    overlap = sum(min(fp.get(k, 0), fs.get(k, 0)) for k in FAMILY_NAMES)
    return round(float(overlap), 1)


def cmd_info(a):
    print(json.dumps({"ok": True, **feature_info(a.image)}, ensure_ascii=False))


def cmd_seed(a):
    store_p = os.path.abspath(a.store); dir_p = os.path.abspath(a.dir)
    if os.path.exists(store_p) and not a.force:
        print(json.dumps({"ok": True, "skipped": True, "store": store_p}, ensure_ascii=False)); return
    os.makedirs(dir_p, exist_ok=True)
    cfg = json.load(open(os.path.join(ROOT, "config/skus.json"), encoding="utf-8"))
    gt = json.load(open(os.path.join(ROOT, "data/synthetic/bins_correct_gt.json"), encoding="utf-8"))
    scene = imread_any(os.path.join(ROOT, "data/synthetic/bins_correct.jpg"))[0]
    entries = []
    for s in cfg["skus"]:
        sid = s["id"]
        # product reference: alpha cutout composited on light background
        cut_p = os.path.join(ROOT, "data/refs", sid, "cutout.png")
        cut, cmask = imread_any(cut_p)
        cut_disp = cut.copy()
        p_file = f"builtin_{sid}_product.jpg"; s_file = f"builtin_{sid}_slot.jpg"
        save_display_jpg(cut_disp, os.path.join(dir_p, p_file))
        p_info = feature_info_from_image(cut, cmask)
        # slot reference: one labelled compartment pile from bins_correct
        comp = next((c for c in gt["compartments"] if c["actual"] == sid and c["expected"] == sid), None)
        if comp is None: raise RuntimeError("no compartment for " + sid)
        x, y, w, h = comp["bin_box"]; inset_x = 4; inset_y = 2
        crop = scene[y + inset_y:y + h - inset_y, x + inset_x:x + w - inset_x].copy()
        save_display_jpg(crop, os.path.join(dir_p, s_file), max_side=520)
        s_info = feature_info_from_image(crop, None)
        entries.append({
            "id": "builtin_" + sid, "name": s.get("short") or SHORT.get(sid, sid), "sku": sid, "source": "builtin",
            "created_at": "2026-12-17 15:55:00", "product_file": p_file, "slot_file": s_file,
            "product": p_info, "slot": s_info, "consistency": consistency_pct(p_info, s_info),
        })
    store = {"version": 1, "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "entries": entries}
    with open(store_p, "w", encoding="utf-8") as f: json.dump(store, f, ensure_ascii=False, indent=1)
    print(json.dumps({"ok": True, "seeded": len(entries), "store": store_p}, ensure_ascii=False))


def cmd_validate(a):
    t0 = time.time()
    bgr, mask = imread_any(a.image)
    vec = extract_features(bgr, mask).astype(np.float32)
    model = load_model("models/pile_clf.npz"); classes = list(model["classes"])
    pv = predict(model, vec[None])[0]
    probs = [{"sku": classes[i], "name": SHORT.get(classes[i], classes[i]), "hex": HEX.get(classes[i], "#8C8C8C"), "pct": round(float(pv[i]) * 100.0, 2)} for i in range(len(classes))]
    probs.sort(key=lambda x: -x["pct"])
    top = probs[0]
    matches = []
    try:
        store = json.load(open(a.store, encoding="utf-8"))
        for e in store.get("entries", []):
            sim_slot = cosine_pct(vec, e["slot"]["vec"]); sim_prod = cosine_pct(vec, e["product"]["vec"])
            sim = max(sim_slot, sim_prod)
            matches.append({"entry_id": e["id"], "name": e["name"], "similarity": sim,
                            "slot_similarity": sim_slot, "product_similarity": sim_prod})
        matches.sort(key=lambda x: -x["similarity"])
    except Exception:
        matches = []
    h, w = bgr.shape[:2]
    info = feature_info_from_image(bgr, mask)
    result = {
        "ok": True, "image": {"width": w, "height": h, "sha256": hashlib.sha256(open(a.image, "rb").read()).hexdigest()[:16]},
        "predicted": top["sku"], "predicted_name": top["name"], "confidence": top["pct"], "confidence_pct": top["pct"],
        "is_other": top["sku"] == "other", "needs_review": bool(top["pct"] < 85.0 or top["sku"] == "other"),
        "probabilities": probs, "matches": matches[:6],
        "feature": {"dominant": info["dominant"], "top_colors": info["top_colors"]},
        "latency_ms": int((time.time() - t0) * 1000),
    }
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    try:
        with open(os.path.join(ROOT, "logs", "feature_validations.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": datetime.datetime.now().isoformat(timespec="seconds"), "predicted": top["sku"], "confidence": top["pct"], "source_image": os.path.basename(a.image), "matches_top": matches[:1]}, ensure_ascii=False) + "\n")
    except Exception:
        pass
    print(json.dumps(result, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info"); p.add_argument("--image", required=True); p.set_defaults(fn=cmd_info)
    p = sub.add_parser("seed"); p.add_argument("--store", required=True); p.add_argument("--dir", required=True); p.add_argument("--force", action="store_true"); p.set_defaults(fn=cmd_seed)
    p = sub.add_parser("validate"); p.add_argument("--image", required=True); p.add_argument("--store", required=True); p.set_defaults(fn=cmd_validate)
    a = ap.parse_args(); a.fn(a)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}, ensure_ascii=False)); sys.exit(1)
