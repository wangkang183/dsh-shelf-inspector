# -*- coding: utf-8 -*-
"""V2 shelf check: COMPARTMENT-PILE recognition (the real snack-store layout).

A shelf is 4 layers x 3 compartments. Each compartment holds a heap of MANY
units of ONE SKU (e.g. many 乡巴佬 egg packs piled together, many chip bags piled
together). We never split individual packs. Instead:
  1. detect shelf layers / bands
  2. detect the vertical divider boards across layers -> compartment boundaries
  3. crop each compartment interior (pile ROI)
  4. aggregate its colour-composition feature -> pile classifier -> dominant SKU
  5. compare with config/planogram_bins.json -> 正确 / 错放 / 未检出

Usage: python scripts/shelf_bin_check.py --image <photo> --out-dir <dir>
           [--planogram config/planogram_bins.json] [--min-conf 0.55]
Writes <out-dir>/annotated.jpg + result.json; appends logs/plugin_runs.jsonl.
"""
import os, sys, json, time, argparse, datetime, traceback
from collections import Counter
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
os.chdir(ROOT)

from detect_shelf import imread, load_model, predict, detect_layers
from colorfeatures import extract_features

FONT = r"C:\Windows\Fonts\msyh.ttc"; FONTB = r"C:\Windows\Fonts\msyhbd.ttc"
TINY = {"lays_original": "原味", "lays_cucumber": "黄瓜", "oreo_original": "奥利奥", "xiangbala_egg": "卤蛋"}
LONG = {"lays_original": "乐事原味", "lays_cucumber": "乐事黄瓜味", "oreo_original": "奥利奥原味", "xiangbala_egg": "乡巴佬卤蛋"}
COL = {"正确": (32, 132, 72), "错放": (196, 48, 38), "未检出": (205, 122, 16)}
REVIEW_THRESHOLD = 0.85
PILE_MODEL = "models/pile_clf.npz"


def font(sz, bold=False):
    return ImageFont.truetype(FONTB if bold and os.path.exists(FONTB) else FONT, sz)


def _fscore(v):
    return f"{v:.2f}" if v < 0.9 else f"{v:.1f}"


def find_dividers(gray, bands, n_comp):
    """Vertical divider boards are the columns with the most consistent long
    vertical edges across all shelf layers. Returns (dividers, strengths, fallback)."""
    H, W = gray.shape[:2]
    if n_comp <= 1:
        return [], [], False
    mean_prof = np.zeros(W, np.float32)
    for bt, bb in bands:
        Hb = bb - bt
        if Hb < 20: continue
        edges = cv2.Canny(gray[bt:bb], 40, 100).astype(np.float32) / 255.0
        prof = edges.sum(axis=0) / Hb
        mean_prof += np.convolve(prof, np.ones(5) / 5.0, mode="same") / len(bands)
    cand = [(float(mean_prof[x]), x) for x in range(int(W * 0.07), int(W * 0.93))
            if mean_prof[x] >= mean_prof[x - 12:x + 13].max()]
    cand.sort(reverse=True)
    sel = []; mind = max(40, int(W / (n_comp * 2.0)))
    for v, x in cand:
        if all(abs(x - sx) >= mind for _, sx in sel): sel.append((v, x))
        if len(sel) >= n_comp - 1: break
    sel = sel[:n_comp - 1]; sel.sort(key=lambda t: t[1])
    if len(sel) < n_comp - 1 or any(v < 0.12 for v, _ in sel):
        return [], [round(v, 3) for v, _ in sel], True
    return [x for _, x in sel], [round(v, 3) for v, _ in sel], False


def horizontal_span(hsv):
    W = hsv.shape[1]
    cov = ((hsv[..., 1] > 55) & (hsv[..., 2] > 50)).mean(axis=0)
    sm = np.convolve(cov, np.ones(15) / 15.0, mode="same")
    xs = np.where(sm > 0.12)[0]
    if xs.size == 0: return 0, W - 1
    return int(xs.min()), int(xs.max())


def annotate(bgr, rows, out_path, title, subtitle):
    H, W = bgr.shape[:2]; hdr = 74
    canvas = Image.new("RGB", (W, H + hdr), "#1F2D25")
    canvas.paste(Image.fromarray(bgr[..., ::-1]).convert("RGB"), (0, hdr))
    d = ImageDraw.Draw(canvas)
    ts = 25 if W >= 1000 else 21; ss = 14 if W >= 1000 else 12; fs = 15 if W >= 1000 else 12
    d.text((18, 8), title, font=font(ts, True), fill="#F2EAD8")
    d.text((19, 47), subtitle, font=font(ss), fill="#B9C5B6")
    f = font(fs, True)
    for r in rows:
        x, y, w, h = r["box"]; y += hdr; j = r["judgment"]; color = COL.get(j, (90, 90, 90))
        d.rectangle([x, y, x + w, y + h], outline=color, width=2 if j == "正确" else 4)
    for r in rows:
        x, y, w, h = r["box"]; y += hdr; j = r["judgment"]; color = COL.get(j, (90, 90, 90))
        sid = r["slot"]
        if j == "正确":
            label = f"{sid} · {TINY.get(r['predicted'], '')} {_fscore(r['score'])}"
        elif j == "错放":
            label = f"{sid} · 错放→{TINY.get(r['predicted'], '')} {_fscore(r['score'])}"
        else:
            label = f"{sid} · 未检出"
        tw = d.textlength(label, font=f); th = fs + 6
        lx = max(2, min(W - int(tw) - 10, x + 3)); ly = y + 3
        d.rectangle([lx, ly, lx + tw + 7, ly + th], fill=color)
        d.text((lx + 3, ly + 1), label, font=f, fill="white")
    canvas.save(out_path, quality=92)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--planogram", default="config/planogram_bins.json")
    ap.add_argument("--min-conf", type=float, default=0.55)
    a = ap.parse_args()

    img_path = a.image if os.path.isabs(a.image) else os.path.join(ROOT, a.image)
    if not os.path.isfile(img_path): print(f"图片不存在：{img_path}", file=sys.stderr); sys.exit(2)
    bgr = imread(img_path)
    if bgr is None: print(f"图片无法解码：{img_path}", file=sys.stderr); sys.exit(2)
    H, W = bgr.shape[:2]
    min_conf = float(max(0.05, min(0.99, a.min_conf)))
    a.out_dir = a.out_dir if os.path.isabs(a.out_dir) else os.path.join(ROOT, a.out_dir)
    os.makedirs(a.out_dir, exist_ok=True)

    pp = a.planogram if os.path.isabs(a.planogram) else os.path.join(ROOT, a.planogram)
    if not os.path.isfile(pp): print(f"planogram 文件不存在：{pp}", file=sys.stderr); sys.exit(2)
    plan = json.load(open(pp, encoding="utf-8"))
    rows_plan = plan.get("rows") or []
    n_comp = int(plan.get("grid", {}).get("compartments_per_row") or len(rows_plan[0].get("compartments", []))) if rows_plan else 0
    if n_comp < 1 or any(len(r.get("compartments", [])) != n_comp for r in rows_plan):
        print("planogram 必须是均匀分格（每层 compartments 数量相同，使用 grid.compartments_per_row）。", file=sys.stderr); sys.exit(2)

    model = load_model(PILE_MODEL)
    classes = list(model["classes"]); other_idx = classes.index("other") if "other" in classes else len(classes) - 1
    valid_ids = [c for c in classes if c != "other"]
    for r in rows_plan:
        for c in r.get("compartments", []):
            if c.get("sku") not in valid_ids:
                print(f"planogram 中的 SKU {c.get('sku')} 不在堆头模型类别中：{valid_ids}", file=sys.stderr); sys.exit(2)

    t0 = time.time()
    bands = detect_layers(bgr)
    warnings = []; reasons = []
    if len(bands) < 2:
        reasons.append("层线检测只得到 1 个层带，可能是斜拍/遮挡/非正面货架")
        warnings.append("层线检测只得到 1 个层带，可能是斜拍、遮挡或非正面货架；结果可能不可靠。")
    if len(bands) != len(rows_plan):
        print(f"planogram 与图片层数不匹配：planogram「{plan.get('shelf_id', '?')}」有 {len(rows_plan)} 层，"
              f"但图片自动检测到 {len(bands)} 个层带。请换成层数一致的 planogram / 正面、整齐的货架照片。", file=sys.stderr); sys.exit(2)

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    dividers, strengths, fallback = find_dividers(gray, bands, n_comp)
    if fallback:
        # equal-width fallback over the saturated-colour span
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV); xL, xR = horizontal_span(hsv)
        pitch = (xR - xL) / float(n_comp)
        boundaries = [xL + k * pitch for k in range(n_comp + 1)]
        reasons.append("分隔板检测不足，已退化为等宽网格")
        warnings.append("未能可靠检测到竖直分隔板，已退化为等宽网格；隔间边界可能偏移，请人工复核。")
    else:
        if n_comp == 1:
            hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV); xL, xR = horizontal_span(hsv); boundaries = [xL, xR]; pitch = xR - xL
        elif len(dividers) >= 2:
            pitch = (dividers[-1] - dividers[0]) / float(len(dividers) - 1)
            boundaries = [dividers[0] - pitch] + dividers + [dividers[-1] + pitch]
        else:
            hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV); xL, xR = horizontal_span(hsv)
            boundaries = [xL, dividers[0], xR]; pitch = (xR - xL) / 2.0
    boundaries = [int(max(0, min(W, round(b))) ) for b in boundaries]
    layout_reliable = len(reasons) == 0

    slots = []
    for bi, (bt, bb) in enumerate(bands):
        Hb = bb - bt
        # trim shelf-strip pixels; detected bands can include part of the top plank
        y0 = bt + int(Hb * 0.09); y1 = bb - int(Hb * 0.05)
        row_plan = rows_plan[bi]
        for ci, comp in enumerate(row_plan.get("compartments", [])):
            bx0, bx1 = boundaries[ci], boundaries[ci + 1]
            x0 = int(bx0 + max(4, pitch * 0.025)); x1 = int(bx1 - max(4, pitch * 0.025))
            x0 = max(0, x0); x1 = min(W, x1); y0c = max(0, y0); y1c = min(H, y1)
            if x1 - x0 < 8 or y1c - y0c < 8:
                print(f"隔间 {comp.get('id')} 的裁剪区域无效", file=sys.stderr); sys.exit(4)
            crop = bgr[y0c:y1c, x0:x1]
            pv = predict(model, extract_features(crop)[None])[0]
            target_scores = pv[:other_idx] if other_idx == len(pv) - 1 else pv[:other_idx]
            ci_best = int(np.argmax(target_scores)); tscore = float(target_scores[ci_best]); oprob = float(pv[other_idx])
            pred = classes[ci_best] if (tscore >= min_conf and tscore >= oprob) else None
            exp = comp.get("sku"); cid = comp.get("id") or f"L{bi+1}-C{ci+1}"
            if pred is None: j = "未检出"
            elif pred == exp: j = "正确"
            else: j = "错放"
            slots.append({"slot": cid, "band": bi + 1, "col": ci + 1, "box": [x0, y0c, x1 - x0, y1c - y0c],
                          "predicted": pred, "predicted_name": LONG.get(pred, "未检出/未知") if pred else "未检出/未知",
                          "score": round(tscore, 4), "other_prob": round(oprob, 4), "expected": exp,
                          "expected_name": LONG.get(exp, exp), "judgment": j})
    jc = Counter(s["judgment"] for s in slots)
    scores = [s["score"] for s in slots]
    low_conf = sorted([s for s in slots if s["predicted"] is not None and s["score"] < REVIEW_THRESHOLD], key=lambda s: s["score"])
    anomalies = [{"slot": s["slot"], "expected": s["expected"], "predicted": s["predicted"], "score": s["score"], "judgment": s["judgment"]}
                 for s in slots if s["judgment"] in ("错放", "未检出")]
    layers = []
    for bi in range(len(bands)):
        rr = [s for s in slots if s["band"] == bi + 1]
        layers.append({"band": bi + 1, "detected": len(rr), "predictions": dict(Counter((s["predicted"] or "未检出") for s in rr))})
    mean_conf = round(float(sum(scores) / max(1, len(scores))), 4)

    title = f"货架识别 · 分格堆叠区 · {os.path.basename(img_path)}"
    subtitle = (f"planogram「{plan.get('shelf_id', '?')} · {plan.get('name', '')}」｜{len(bands)} 层 × {n_comp} 隔间 = {len(slots)} 个隔间｜"
                f"正确 {jc.get('正确', 0)} · 错放 {jc.get('错放', 0)} · 未检出 {jc.get('未检出', 0)}｜识别单位=隔间（堆），不切分单件")
    ann_path = os.path.join(a.out_dir, "annotated.jpg")
    annotate(bgr, slots, ann_path, title, subtitle)

    result = {
        "status": "ok", "mode": "compartment-pile-v1",
        "image": {"path": img_path, "width": W, "height": H},
        "model": {"path": PILE_MODEL, "val_accuracy": None},
        "evaluation": {"mode": "planogram_bins", "planogram": plan.get("shelf_id") or plan.get("name"), "planogram_path": pp, "grid": [len(bands), n_comp]},
        "reliability": {"layout_reliable": layout_reliable, "reasons": reasons},
        "layout": {"bands": bands, "pitch": round(float(pitch), 1), "dividers": dividers, "divider_edges": strengths,
                   "boundaries": boundaries, "columns": n_comp, "mode": "compartment-pile", "seconds": round(time.time() - t0, 2)},
        "summary": {"detected_slots": len(slots), "judgments": dict(jc), "mean_confidence": mean_conf,
                    "position_evaluated": True, "incorrect_slots": anomalies, "layers": layers,
                    "min_confidence": min_conf, "review_threshold": REVIEW_THRESHOLD,
                    "low_confidence_slots": [{"slot": s["slot"], "expected": s["expected"], "predicted": s["predicted"], "score": s["score"], "judgment": s["judgment"]} for s in low_conf]},
        "slots": slots, "warnings": warnings,
        "artifacts": {"annotated_image": ann_path, "result_json": os.path.join(a.out_dir, "result.json")},
    }
    rp = os.path.join(a.out_dir, "result.json")
    json.dump(result, open(rp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    with open(os.path.join(ROOT, "logs", "plugin_runs.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": datetime.datetime.now().isoformat(timespec="seconds"), "tool": "shelf_check", "mode": "compartment-pile-v1",
                            "image": img_path, "out_dir": a.out_dir, "planogram": plan.get("shelf_id") or plan.get("name"),
                            "detected_slots": len(slots), "judgments": dict(jc), "mean_confidence": mean_conf,
                            "bands": [[int(b), int(e)] for b, e in bands], "dividers": dividers, "columns": n_comp,
                            "layout_reliable": layout_reliable, "warnings": warnings, "seconds": round(time.time() - t0, 2)}, ensure_ascii=False) + "\n")
    print(rp)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"shelf_bin_check 内部错误：{type(e).__name__}: {e}\n{traceback.format_exc()}", file=sys.stderr)
        sys.exit(4)
