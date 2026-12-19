# -*- coding: utf-8 -*-
"""Validation of the 4th SKU: 乡巴佬卤蛋（金顶黑袋单枚真空装）.

Two levels:
  1. classifier level on REAL web photos (no shelf geometry):
       - same-design held-out photos / crops (expected xiangbala_egg)
       - whole-image 030 scene, tight crops a-d
       - same-name DIFFERENT packaging variants (expected other for precise SKU)
  2. whole-shelf level on controlled synthetic planogram B scenes (shelf_check results)
     + regression of the previous 3-SKU scenes.

Writes outputs/xbl_validation.json and outputs/xbl_roi_results.jpg.
"""
import os, json, sys, datetime
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
os.chdir(ROOT)

from colorfeatures import extract_features, FAMILY_NAMES
from detect_shelf import load_model, predict, imread

THR = 0.55
COL_OK = (32, 132, 72); COL_BAD = (196, 48, 38); COL_LOW = (205, 122, 16); COL_INFO = (70, 104, 134)
FONT = r"C:\Windows\Fonts\msyh.ttc"; FONTB = r"C:\Windows\Fonts\msyhbd.ttc"


def font(sz, bold=False):
    return ImageFont.truetype(FONTB if bold and os.path.exists(FONTB) else FONT, sz)


def classify(model, bgr):
    pv = predict(model, extract_features(bgr)[None])[0]
    order = np.argsort(-pv)
    cls = model["classes"]
    top = cls[int(order[0])]; score = float(pv[int(order[0])])
    accepted = (top != "other" and score >= THR)
    return {"top": top, "score": round(score, 4), "accepted": bool(accepted),
            "pred": top if accepted else None,
            "top3": [{"class": cls[int(i)], "prob": round(float(pv[int(i)]), 4)} for i in order[:3]]}


def main():
    model = load_model(); cls = model["classes"]
    out = {"generated": datetime.datetime.now().isoformat(timespec="seconds"), "threshold": THR,
           "classes": cls, "model_val_accuracy": json.load(open("models/train_metrics.json", encoding="utf-8"))["val_accuracy"]}

    # ---- A. same-design held-out photos / crops (real web photos) -----------
    im53 = imread("data/raw/xbl_gold/053.jpg")
    im30 = imread("data/raw/xbl_shelf2/030.jpg")
    crops = [
        ("xbl_gold053_tight", im53[58:399, 56:385], "xbl_gold/053.jpg 单包白底→紧裁", "xiangbala_egg"),
        ("xbl_030_a", im30[540:800, 60:310], "xbl_shelf2/030.jpg ROI a（左上金色区为主）", "xiangbala_egg"),
        ("xbl_030_b", im30[420:700, 230:480], "xbl_shelf2/030.jpg ROI b（金色区为主）", "xiangbala_egg"),
        ("xbl_030_c", im30[500:790, 480:730], "xbl_shelf2/030.jpg ROI c（含蛋窗/黑底）", "xiangbala_egg"),
        ("xbl_030_d", im30[560:840, 300:590], "xbl_shelf2/030.jpg ROI d（多包重叠）", "xiangbala_egg"),
        ("xbl_030_full", im30, "xbl_shelf2/030.jpg 整图（多包+文字贴片）", "xiangbala_egg"),
    ]
    same_design = []
    os.makedirs("data/xbl_tests", exist_ok=True)
    for cid, img, desc, expected in crops:
        res = classify(model, img)
        ok = (res["pred"] == expected)
        entry = {"id": cid, "desc": desc, "expected": expected, **res, "correct": ok, "size_wh": [int(img.shape[1]), int(img.shape[0])]}
        same_design.append(entry)
        if cid != "xbl_030_full":
            cv2.imencode(".png", img)[1].tofile(f"data/xbl_tests/{cid}.png")
    out["same_design"] = same_design

    # ---- B. same-name different packaging variants (expected other) ----------
    variants = [
        ("xbl_shelf2/018.jpg", "黑袋白字/黄边：京叶 XiangBaLao 单包手持", "data/raw/xbl_shelf2/018.jpg"),
        ("xbl_shelf2/071.jpg", "箱内黑色『乡巴佬』袋堆叠（另一版式）", "data/raw/xbl_shelf2/071.jpg"),
        ("xbl_shelf2/133.jpg", "黑袋红色 XiangBaLao 堆叠", "data/raw/xbl_shelf2/133.jpg"),
        ("xbl_shelf3/034.jpg", "经典红黑『香卤蛋』袋 + 卤蛋碗", "data/raw/xbl_shelf3/034.jpg"),
        ("xbl_gold/051.jpg", "黑/蓝白字 XiangBaLao 整箱堆叠", "data/raw/xbl_gold/051.jpg"),
        ("xbl_gold/043.jpg", "蓝黑包装袋堆叠", "data/raw/xbl_gold/043.jpg"),
        ("xbl_gold/052.jpg", "曹记背面/单包深色", "data/raw/xbl_gold/052.jpg"),
        ("xbl_ref/000.jpg", "经典红黑『香卤蛋』+ 卤蛋碗", "data/raw/xbl_ref/000.jpg"),
        ("xbl_ref/001.jpg", "黑袋『京叶 XiangBaLao』多包 + 卤蛋", "data/raw/xbl_ref/001.jpg"),
    ]
    other_tests = []
    for vid, desc, path in variants:
        img = imread(path)
        res = classify(model, img)
        # expected "other" (not this precise gold-top/black SKU). "correct rejection" if accepted is False.
        # record what top class is; if accepted sku != xiangbala, note it is a different target-SKU false positive
        entry = {"id": os.path.basename(os.path.dirname(path)) + "/" + os.path.basename(path), "desc": desc,
                 "expected": "other (非本 SKU)", **res,
                 "correct_rejection": (not res["accepted"]),
                 "false_positive_as": res["pred"] if res["accepted"] else None}
        other_tests.append(entry)
    out["other_design_variants"] = other_tests

    # ---- C. reference / feature summary --------------------------------------
    ref = classify(model, imread("data/raw/xbl_shelf2/051.jpg"))
    prof = json.load(open("data/refs/xiangbala_egg/profile.json", encoding="utf-8"))
    out["reference"] = {"image": "data/raw/xbl_shelf2/051.jpg", "in_sample_pred": ref,
                        "family_pct": {n: p for n, p in zip(FAMILY_NAMES, prof["family_pct"]) if p >= 0.5},
                        "crop_wh": prof["crop_size_wh"], "aspect": prof["aspect_wh"]}

    # ---- D. synthetic shelf B (plugin entry results) -------------------------
    syn = {}
    for t in ("xbl_synthetic_correct", "xbl_synthetic_anomaly"):
        r = json.load(open(f"outputs/plugin_runs/{t}/result.json", encoding="utf-8"))
        s = r["summary"]
        syn[t] = {"detected_slots": s["detected_slots"], "judgments": s["judgments"], "mean_confidence": s["mean_confidence"],
                  "layers": [{"band": x["band"], "detected": x["detected"], "predictions": x["predictions"]} for x in s["layers"]],
                  "incorrect_slots": s["incorrect_slots"], "layout_reliable": r["reliability"]["layout_reliable"]}
    out["synthetic_shelf_B"] = syn

    # ---- E. regression of previous 3-SKU scenes under the 5-class model -----
    v = json.load(open("outputs/validation.json", encoding="utf-8"))
    out["regression_previous_scenes"] = {
        "real_lays_shelf_012": {"judgments": v["real_lays_shelf"]["judgments"], "mean_score": v["real_lays_shelf"].get("mean_score")},
        "synthetic_correct": {"judgments": v["synthetic_correct"]["judgments"], "accuracy": v["synthetic_correct"]["classification_accuracy"]},
        "synthetic_anomaly": {"judgments": v["synthetic_anomaly"]["judgments"], "anomalies_caught": v["synthetic_anomaly"]["anomalies_caught"], "anomalies_gt": v["synthetic_anomaly"]["anomalies_gt"]},
    }

    # ---- summary counts -------------------------------------------------------
    sd = same_design[:5]  # tight crops only (exclude whole image 030)
    summary = {
        "same_design_tight_crops": {"n": len(sd), "correct_accepted": sum(1 for e in sd if e["correct"] and e["accepted"]),
                                    "top1_equals_xbl": sum(1 for e in sd if e["top"] == "xiangbala_egg"),
                                    "wrong_lays_original": sum(1 for e in sd if e["accepted"] and e["top"] == "lays_original"),
                                    "low_conf_below_thr": sum(1 for e in sd if e["top"] == "xiangbala_egg" and e["score"] < THR)},
        "whole_scene_030": next(e["top"] for e in same_design if e["id"] == "xbl_030_full"),
        "other_variants": {"n": len(other_tests), "correct_rejection": sum(1 for e in other_tests if e["correct_rejection"]),
                           "false_positives": sum(1 for e in other_tests if not e["correct_rejection"]),
                           "fp_as_xiangbala": sum(1 for e in other_tests if e["false_positive_as"] == "xiangbala_egg"),
                           "fp_as_other_sku": sum(1 for e in other_tests if e["false_positive_as"] not in (None, "xiangbala_egg"))},
    }
    out["summary"] = summary
    json.dump(out, open("outputs/xbl_validation.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # ---- labelled montage -----------------------------------------------------
    crop_boxes = {"xbl_gold053_tight": None, "xbl_030_a": (60, 540, 250, 260), "xbl_030_b": (230, 420, 250, 280),
                  "xbl_030_c": (480, 500, 250, 290), "xbl_030_d": (300, 560, 290, 280), "xbl_030_full": None}
    tiles = []
    for e in same_design:
        cid = e["id"]
        if cid == "xbl_gold053_tight": img = im53[58:399, 56:385]
        elif cid == "xbl_030_full": img = im30
        else:
            x, y, w, h = crop_boxes[cid]; img = im30[y:y + h, x:x + w]
        tiles.append((cid, e["desc"], e["expected"], e["top"], e["score"], e["accepted"], e["correct"], img))
    for e in other_tests:
        path = next(p for vid, d, p in variants if os.path.basename(os.path.dirname(p)) + "/" + os.path.basename(p) == e["id"])
        img = imread(path)
        tiles.append((e["id"], e["desc"], "other(非本SKU)", e["top"], e["score"], e["accepted"], e["correct_rejection"], img))

    cellw, cellh, cols = 300, 290, 5
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cellw, rows * cellh + 78), "#F6F1E7")
    d = ImageDraw.Draw(sheet)
    d.text((16, 10), "乡巴佬卤蛋（金顶黑袋单款）验证 · 五分类模型在真实公开素材上的逐图/逐 ROI 结果", font=font(26, True), fill="#1F2A24")
    d.text((17, 48), "绿=正确；红=误判为其他 SKU；橙=置信度 <0.55 未达判定阈值；蓝=正确拒识。坐标见 outputs/xbl_validation.json。判定阈值 0.55。", font=font(15), fill="#6B6459")
    ybase = 78
    for n, (cid, desc, exp, top, sc, acc, ok, img) in enumerate(tiles):
        cx = (n % cols) * cellw; cy = ybase + (n // cols) * cellh
        pil = Image.fromarray(img[..., ::-1]).convert("RGB"); pil.thumbnail((cellw - 12, 196))
        sheet.paste(pil, (cx + (cellw - pil.width) // 2, cy + 6 + (196 - pil.height) // 2))
        if exp == "other(非本SKU)":
            color = COL_INFO if ok else COL_BAD
            status = "√正确拒识" if ok else ("×误判 " + top)
        elif ok: color = COL_OK; status = "√ " + ("卤蛋" if top == "xiangbala_egg" else top)
        elif top == "xiangbala_egg" and sc < THR: color = COL_LOW; status = "低置信 " + top
        else: color = COL_BAD; status = "× " + top
        d.rectangle([cx + 5, cy + 208, cx + cellw - 6, cy + 236], fill=color)
        d.text((cx + 9, cy + 211), f"{status} {sc:.2f}", font=font(16, True), fill="white")
        d.text((cx + 8, cy + 241), cid + " · 期望 " + ("卤蛋" if exp == "xiangbala_egg" else "other"), font=font(13), fill="#3A352C")
        d.text((cx + 8, cy + 260), desc[:30], font=font(12), fill="#7A6F5C")
    sheet.save("outputs/xbl_roi_results.jpg", quality=90)

    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("saved outputs/xbl_validation.json, outputs/xbl_roi_results.jpg")


if __name__ == "__main__":
    main()
