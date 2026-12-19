# -*- coding: utf-8 -*-
"""Step 4: run the whole automatic pipeline on 3 scenes and score it.

Scenes
  real_lays_shelf          real web shelf photo (3 layers, Lay's yellow/green) -> perception check
  synthetic_correct        photo-composite of the planogram, all 32 slots correct -> rule check
  synthetic_anomaly        same layout with 2 swapped facings + 2 empty slots   -> rule check
Outputs
  outputs/*_annotated.jpg, outputs/validation.json, logs/validation_log.jsonl
"""
import os, sys, json, time, datetime
from collections import Counter
from PIL import Image, ImageDraw, ImageFont
import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auto_detect as AD
from detect_shelf import imread, load_model
from colorfeatures import FAMILY_NAMES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

SHORT = AD.SHORT
COL = {
    "正确": (32, 132, 72), "错放": (196, 48, 38), "缺货": (205, 122, 16),
    "待复核": (96, 96, 96),
}
FONT = r"C:\Windows\Fonts\msyh.ttc"; FONTB = r"C:\Windows\Fonts\msyhbd.ttc"


def font(sz, bold=False):
    return ImageFont.truetype(FONTB if bold and os.path.exists(FONTB) else FONT, sz)


def draw_annotated(bgr, rows, out_path, title, subtitle):
    H, W = bgr.shape[:2]
    hdr = 74
    canvas = Image.new("RGB", (W, H + hdr), "#1F2D25")
    canvas.paste(Image.fromarray(bgr[..., ::-1]).convert("RGB"), (0, hdr))
    d = ImageDraw.Draw(canvas)
    tsize = 27 if W >= 1000 else 22
    ssize = 15 if W >= 1000 else 12
    d.text((18, 7), title, font=font(tsize, True), fill="#F2EAD8")
    d.text((19, 47), subtitle, font=font(ssize), fill="#B9C5B6")
    fs = 13 if W < 900 else 16
    f = font(fs, True)
    tiny = {"lays_original": "原味", "lays_cucumber": "黄瓜", "oreo_original": "奥利奥", "xiangbala_egg": "卤蛋"}
    for r in rows:
        s = r["slot"]; j = r["judgment"]; color = COL.get(j, COL["待复核"])
        if s["pred"] is None:
            # draw the whole slot cell so an empty facing is easy to inspect
            bt, bb = s["band_box"]; Hb = bb - bt; w = int(Hb * 0.68); h = Hb - 8
            x = int(max(0, min(W - w, s["cx"] - w / 2))); y = bt + 4
        else:
            x, y, w, h = s["box"]
        y += hdr
        d.rectangle([x, y, x + w, y + h], outline=color, width=2 if j == "正确" else 4)
        if j == "正确":
            label = f"√ {tiny.get(s['pred'], '')} {s['score']:.2f}"
        elif j == "错放":
            label = f"错放→{tiny.get(s['pred'], '')} {s['score']:.2f}"
        elif j == "缺货":
            label = "缺货·未检出"
        else:
            label = "? 待复核" if s["pred"] is None else f"? {tiny.get(s['pred'], '')} {s['score']:.2f}"
        tw = d.textlength(label, font=f); th = fs + 6
        lx = max(1, min(W - int(tw) - 10, x + 1)); ly = y + 2
        if lx + tw + 10 > W: lx = W - int(tw) - 10
        d.rectangle([lx, ly, lx + tw + 8, ly + th], fill=color)
        d.text((lx + 4, ly + 1), label, font=f, fill="white")
    canvas.save(out_path, quality=92)
    return canvas


def build_gt_rows(slots, gt):
    gtmap = {g["slot"]: g for g in gt["slots"]}
    rows = []
    for s in slots:
        sid = "L%d-%02d" % (s["band"] + 1, s["col"])
        g = gtmap.get(sid)
        if g is None:
            continue
        pred = s["pred"]; act = g["actual"]; exp = g["expected"]
        if act is None:
            judgment = "缺货" if pred is None else "待复核"   # empty slot detected vs not
        elif pred is None:
            judgment = "待复核"
        elif pred == act:
            judgment = "正确" if act == exp else "错放"
        else:
            judgment = "待复核"
        rows.append({"slot_id": sid, "slot": s, "gt": g, "pred": pred, "judgment": judgment,
                     "is_anomaly": act != exp,
                     "anomaly_caught": (act != exp) and ((act is None and judgment == "缺货") or (act is not None and judgment == "错放"))})
    return rows, gtmap


def eval_synthetic(tag, img_path, gt_path, out_path, title, subtitle):
    model = load_model(); bgr = imread(img_path)
    slots, log = AD.auto_detect(bgr, model, verbose=False)
    gt = json.load(open(gt_path, encoding="utf-8"))
    rows, gtmap = build_gt_rows(slots, gt)
    covered = {r["slot_id"] for r in rows}
    missing = sorted(set(gtmap) - covered)
    occupied = [r for r in rows if r["gt"]["actual"] is not None]
    cls_ok = sum(1 for r in occupied if r["pred"] == r["gt"]["actual"])
    jc = Counter(r["judgment"] for r in rows)
    anomalies = [r for r in rows if r["is_anomaly"] or (r["gt"]["actual"] != r["gt"]["expected"])]
    anomalies_all = [g for g in gt["slots"] if g["actual"] != g["expected"]]
    out_rows = []
    for r in rows:
        out_rows.append({"slot": r["slot_id"], "expected": r["gt"]["expected"], "actual": r["gt"]["actual"],
                         "pred": r["pred"], "score": r["slot"]["score"], "probs": r["slot"]["probs"],
                         "box": r["slot"]["box"], "judgment": r["judgment"], "caught": r["anomaly_caught"]})
    draw_annotated(bgr, rows, out_path, title, subtitle)
    summary = {"tag": tag, "image": img_path, "mode": "automatic (layers -> pitch/grid -> per-cell classifier)",
               "slots_total_gt": len(gtmap), "slots_detected": len(slots), "slots_missing": missing,
               "occupied_gt": len(occupied), "classification_correct": cls_ok,
               "classification_accuracy": round(cls_ok / max(1, len(occupied)), 4),
               "judgments": dict(jc),
               "anomalies_gt": len(anomalies_all), "anomalies_caught": sum(1 for g in anomalies_all if any(r["slot_id"] == g["slot"] and r["anomaly_caught"] for r in rows)),
               "false_alarm_slots": [r["slot_id"] for r in rows if not r["is_anomaly"] and r["judgment"] not in ("正确",)],
               "anomaly_slots": [r["slot_id"] for r in rows if r["is_anomaly"]],
               "rows": out_rows, "layout_log": {k: log[k] for k in ("bands", "pitch_est", "span", "n_est", "seconds")}}
    return summary, log


def eval_real():
    model = load_model(); img_path = "data/raw/shelf_target/012.jpg"; bgr = imread(img_path)
    slots, log = AD.auto_detect(bgr, model, verbose=False)
    # What the photo shows, layer by layer (visually verified):
    #   top layer: Lay's yellow (USA classic original) ; middle layer: same ; bottom: Lay's green cucumber
    expect = ["lays_original", "lays_original", "lays_cucumber"]
    rows = []
    for s in slots:
        exp = expect[s["band"]] if s["band"] < len(expect) else None
        ok = (s["pred"] == exp)
        judgment = "正确" if ok else ("待复核" if s["pred"] is None else "错放")
        rows.append({"slot": s, "judgment": judgment, "expected": exp, "slot_id": "R%d-%02d" % (s["band"] + 1, s["col"])})
    title = "真实电商/资讯货架图 · 自动识别验证（乐事薯片实拍，750×500）"
    sub = "上两层为乐事原味（黄袋），底层为乐事黄瓜味（绿袋）｜自动层线→节距→网格→分类，逐排面结果"
    draw_annotated(bgr, rows, "outputs/real_shelf_012_annotated.jpg", title, sub)
    out_rows = []
    for r in rows:
        s = r["slot"]
        out_rows.append({"slot": r["slot_id"], "expected": r["expected"], "pred": s["pred"],
                         "score": s["score"], "probs": s["probs"], "box": s["box"],
                         "cx": s["cx"], "band_box": s["band_box"], "judgment": r["judgment"]})
    jc = Counter(r["judgment"] for r in rows)
    summary = {"tag": "real_lays_shelf", "image": img_path, "mode": "automatic (layers -> pitch/grid -> per-cell classifier)",
               "slots_detected": len(slots), "expected_per_band": expect,
               "judgments": dict(jc), "mean_score": round(sum(s["score"] for s in slots) / max(1, len(slots)), 4),
               "detected_per_band": dict(Counter(s["band"] for s in slots)),
               "rows": out_rows, "layout_log": {k: log[k] for k in ("bands", "pitch_est", "span", "n_est", "seconds")}}
    return summary, log


def main():
    t0 = time.time()
    os.makedirs("logs", exist_ok=True); os.makedirs("outputs", exist_ok=True)
    out = {}
    out["real_lays_shelf"], l1 = eval_real()
    print("real:", out["real_lays_shelf"]["judgments"], "slots", out["real_lays_shelf"]["slots_detected"], "mean", out["real_lays_shelf"]["mean_score"])
    out["synthetic_correct"], l2 = eval_synthetic(
        "synthetic_correct", "data/synthetic/synthetic_correct.jpg", "data/synthetic/synthetic_correct_gt.json",
        "outputs/synthetic_correct_annotated.jpg",
        "标准陈列场景（合成货架，真值已知）：32 个排面全部正确",
        "自动识别 + 对照 planogram 判定｜√ 正确 · 错放 · 缺货 · ? 待复核")
    print("synthetic_correct:", out["synthetic_correct"]["judgments"], "acc", out["synthetic_correct"]["classification_accuracy"])
    out["synthetic_anomaly"], l3 = eval_synthetic(
        "synthetic_anomaly", "data/synthetic/synthetic_anomaly.jpg", "data/synthetic/synthetic_anomaly_gt.json",
        "outputs/synthetic_anomaly_annotated.jpg",
        "异常陈列场景（合成货架，真值已知）：2 错放 + 2 缺货，检验位置判定",
        "自动识别 + 对照 planogram：L1-02 与 L1-06 串味错放，L2-04 与 L4-08 缺货")
    print("synthetic_anomaly:", out["synthetic_anomaly"]["judgments"], "caught", out["synthetic_anomaly"]["anomalies_caught"], "/", out["synthetic_anomaly"]["anomalies_gt"])
    # JSONL per-slot log
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    with open("logs/validation_log.jsonl", "w", encoding="utf-8") as f:
        f.write(json.dumps({"event": "run_start", "ts": stamp, "model": "models/sku_clf.npz", "pipeline": "auto_detect v0.2"}, ensure_ascii=False) + "\n")
        for tag in ("real_lays_shelf", "synthetic_correct", "synthetic_anomaly"):
            s = out[tag]
            for r in s["rows"]:
                f.write(json.dumps({"event": "slot_decision", "ts": stamp, "scene": tag, **{k: r.get(k) for k in ("slot", "expected", "actual", "pred", "score", "judgment", "caught")}}, ensure_ascii=False) + "\n")
            f.write(json.dumps({"event": "scene_summary", "ts": stamp, "scene": tag, "judgments": s["judgments"], "layout": s["layout_log"]}, ensure_ascii=False) + "\n")
    out["meta"] = {"finished": stamp, "seconds": round(time.time() - t0, 1), "model": "models/sku_clf.npz"}
    json.dump(out, open("outputs/validation.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("done in", out["meta"]["seconds"], "s")


if __name__ == "__main__":
    main()
