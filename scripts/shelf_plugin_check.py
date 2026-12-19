# -*- coding: utf-8 -*-
"""One-image entry point used by the DSH `shelf-inspector` plugin.

    python scripts/shelf_plugin_check.py --image <photo> --out-dir <dir>
        [--planogram <planogram.json>] [--expected "skuA,skuB,..."]
        [--min-conf 0.55]

Writes <out-dir>/annotated.jpg and <out-dir>/result.json, appends a compact
record to logs/plugin_runs.jsonl.  Exit code 0 = analysed (possibly with
warnings); non-zero = invalid input / cannot analyse (message on stderr).
"""
import os, sys, json, time, argparse, datetime, traceback
from collections import Counter
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
os.chdir(ROOT)

import auto_detect as AD
from detect_shelf import imread, load_model

FONT = r"C:\Windows\Fonts\msyh.ttc"
FONTB = r"C:\Windows\Fonts\msyhbd.ttc"
TINY = {"lays_original": "原味", "lays_cucumber": "黄瓜", "oreo_original": "奥利奥", "xiangbala_egg": "卤蛋"}
COL = {"正确": (32, 132, 72), "错放": (196, 48, 38), "未检出": (205, 122, 16), "未评估": (70, 104, 134)}
REVIEW_THRESHOLD = 0.85  # recognised SKU below this confidence is still decided, but flagged for review


def font(sz, bold=False):
    return ImageFont.truetype(FONTB if bold and os.path.exists(FONTB) else FONT, sz)


def res_path(p):
    p = str(p).strip()
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(ROOT, p))


def _fscore(v):
    """Compact score for chip labels: 1 decimal for confident calls, 2 below 0.9."""
    return f"{v:.2f}" if v < 0.9 else f"{v:.1f}"


def annotate(bgr, rows, out_path, title, subtitle):
    H, W = bgr.shape[:2]; hdr = 74
    canvas = Image.new("RGB", (W, H + hdr), "#1F2D25")
    canvas.paste(Image.fromarray(bgr[..., ::-1]).convert("RGB"), (0, hdr))
    d = ImageDraw.Draw(canvas)
    ts = 27 if W >= 1000 else 22; ss = 15 if W >= 1000 else 12; fs = 15 if W >= 1000 else 12
    d.text((18, 7), title, font=font(ts, True), fill="#F2EAD8")
    d.text((19, 47), subtitle, font=font(ss), fill="#B9C5B6")
    f = font(fs, True)
    # pass 1: boxes; pass 2: labels (so a later box never overdraws an earlier label)
    geo = []
    for r in rows:
        s = r["slot"]; j = r["judgment"]; color = COL.get(j, COL["未评估"])
        if s["pred"] is None:
            bt, bb = s["band_box"]; Hb = bb - bt; w = int(Hb * 0.68); h = Hb - 8
            x = int(max(0, min(W - w, s["cx"] - w / 2))); y = bt + 4
        else:
            x, y, w, h = s["box"]
        y += hdr
        geo.append((s, j, color, x, y, w, h))
        d.rectangle([x, y, x + w, y + h], outline=color, width=2 if j == "正确" else 3)
    for s, j, color, x, y, w, h in geo:
        sc = _fscore(s["score"])
        if j == "正确":
            label = f"{TINY.get(s['pred'], '')} {sc}"          # no tick: keeps chips compact
        elif j == "错放":
            label = f"错放→{TINY.get(s['pred'], '')} {sc}"
        elif j == "未检出":
            label = "未检出"
        else:
            label = f"{TINY.get(s['pred'], '?')} {sc}"
        tw = d.textlength(label, font=f); th = fs + 5
        lx = max(1, min(W - int(tw) - 7, x + 1)); ly = y + 2
        d.rectangle([lx, ly, lx + tw + 6, ly + th], fill=color)
        d.text((lx + 3, ly + 1), label, font=f, fill="white")
    canvas.save(out_path, quality=92)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--planogram", default=None)
    ap.add_argument("--expected", default=None, help="comma separated sku ids, one per detected layer")
    ap.add_argument("--min-conf", type=float, default=0.55)
    a = ap.parse_args()

    img_path = res_path(a.image)
    if not os.path.isfile(img_path):
        print(f"图片不存在：{img_path}", file=sys.stderr); sys.exit(2)
    ext = os.path.splitext(img_path)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".bmp"):
        print(f"不支持的图片格式：{ext}（支持 jpg/jpeg/png/webp/bmp）", file=sys.stderr); sys.exit(2)
    bgr = imread(img_path)
    if bgr is None:
        print(f"图片无法解码：{img_path}", file=sys.stderr); sys.exit(2)
    H, W = bgr.shape[:2]
    min_conf = float(max(0.05, min(0.99, a.min_conf)))
    out_dir = res_path(a.out_dir); os.makedirs(out_dir, exist_ok=True)

    cfg = json.load(open(os.path.join(ROOT, "config", "skus.json"), encoding="utf-8"))
    valid_ids = [s["id"] for s in cfg["skus"]]
    model = load_model()
    if [c for c in model["classes"] if c != "other"] != valid_ids:
        print("模型类别与 config/skus.json 不一致：请先调用 shelf_retrain 重新训练。", file=sys.stderr); sys.exit(3)

    t0 = time.time()
    slots, log = AD.auto_detect(bgr, model, verbose=False, min_conf=min_conf)
    bands = log["bands"]
    warnings = []
    layout_reasons = []
    if len(bands) < 2:
        layout_reasons.append("层线检测只得到 1 个层带，可能是斜拍、遮挡、鱼眼畸变或非正面货架")
        warnings.append("层线检测只得到 1 个层带，可能是斜拍、遮挡或非正面货架；结果可能不可靠，建议人工复核或换正面照片。")
    if (log.get("n_est") or 0) < 2:
        layout_reasons.append("排面节距估计异常（每层格数 < 2）")
    if not slots:
        warnings.append("未检测到任何排面。")
    layout_reliable = len(layout_reasons) == 0

    # ---- expectation source -------------------------------------------------
    eval_mode, plan_name, exp_rows = "recognition_only", None, None
    if a.planogram:
        pp = res_path(a.planogram)
        if not os.path.isfile(pp):
            print(f"planogram 文件不存在：{pp}", file=sys.stderr); sys.exit(2)
        plan = json.load(open(pp, encoding="utf-8"))
        rows_ = plan.get("rows") or []
        if len(rows_) != len(bands):
            print(f"planogram 不匹配：该文件有 {len(rows_)} 层，但图片中自动检测到 {len(bands)} 个层带。"
                  f"可改用 expected 逐层给出期望（每层一个 SKU），或换用层数一致的 planogram。", file=sys.stderr); sys.exit(2)
        plan_name = plan.get("shelf_id") or plan.get("name") or os.path.basename(pp)
        exp_rows = rows_; eval_mode = "planogram"
        dcols = Counter(s["band"] for s in slots)
        for bi, row in enumerate(rows_):
            ns = len(row.get("slots") or [])
            if dcols.get(bi, 0) != ns:
                warnings.append(f"第 {bi+1} 层：planogram 有 {ns} 格，自动识别到 {dcols.get(bi, 0)} 个排面；按列号对齐，可能错位。")
    elif a.expected:
        parts = [x.strip() for x in a.expected.split(",") if x.strip()]
        bad = [x for x in parts if x not in valid_ids]
        if bad:
            print(f"expected 中出现未注册的 SKU：{bad}；可选：{valid_ids}", file=sys.stderr); sys.exit(2)
        if len(parts) != len(bands):
            print(f"expected 给了 {len(parts)} 层，但图片中自动检测到 {len(bands)} 个层带。"
                  f"expected 必须按检测到的层从上到下逐一列出（每层一个 SKU）；同层多个 SKU 请改用 planogram。"
                  f"若检测到的层数本身不对（斜拍、遮挡或非货架图），建议换正面整齐的照片或人工复核。", file=sys.stderr); sys.exit(2)
        exp_rows = [{"row": f"L{i+1}", "slots": [{"sku": parts[i]} for _ in range(12)]} for i in range(len(bands))]
        eval_mode = "expected"

    def expected_for(bi, col):
        if eval_mode == "planogram":
            row = exp_rows[bi]; ss = row.get("slots") or []
            return ss[col - 1].get("sku") if 1 <= col <= len(ss) else None
        if eval_mode == "expected":
            return exp_rows[bi]["slots"][0]["sku"]
        return None

    rows = []
    for s in slots:
        sid = f"L{s['band']+1}-{s['col']:02d}"
        exp = expected_for(s["band"], s["col"])
        pred = s["pred"]
        if eval_mode == "recognition_only":
            j = "未评估"
        elif pred is None:
            j = "未检出"
        elif pred == exp:
            j = "正确"
        else:
            j = "错放"
        rows.append({"slot": s, "judgment": j, "expected": exp, "slot_id": sid,
                     "pred": pred, "score": round(float(s["score"]), 4)})
    if eval_mode == "recognition_only":
        warnings.append("未提供 planogram 或 expected：本次只做 SKU 识别，不判定位置正确性。")

    jc = Counter(r["judgment"] for r in rows)
    layers = []
    for bi, (bt, bb) in enumerate(bands):
        rr = [r for r in rows if r["slot"]["band"] == bi]
        layers.append({"band": bi + 1, "top": bt, "bottom": bb, "detected": len(rr),
                       "expected": sorted({r["expected"] for r in rr}) if eval_mode != "recognition_only" else None,
                       "predictions": dict(Counter((r["pred"] or "未检出") for r in rr))})
    slot_out = []
    for r in rows:
        s = r["slot"]
        slot_out.append({"slot": r["slot_id"], "band": s["band"] + 1, "col": s["col"], "cx": s["cx"],
                         "box": s["box"], "predicted": r["pred"], "predicted_name": AD.SHORT.get(r["pred"], "未检出/未知") if r["pred"] else "未检出/未知",
                         "score": r["score"], "expected": r["expected"], "judgment": r["judgment"]})
    anomalies = [{"slot": r["slot_id"], "expected": r["expected"], "predicted": r["pred"], "score": r["score"], "judgment": r["judgment"]}
                 for r in rows if r["judgment"] in ("错放", "未检出")]
    mean_conf = round(sum(r["score"] for r in rows) / len(rows), 4) if rows else 0.0
    low_conf = sorted([r for r in rows if r["pred"] is not None and r["score"] < REVIEW_THRESHOLD], key=lambda r: r["score"])
    low_conf_out = [{"slot": r["slot_id"], "expected": r["expected"], "predicted": r["pred"], "score": r["score"], "judgment": r["judgment"]} for r in low_conf]

    # ---- annotated image -----------------------------------------------------
    stem = os.path.splitext(os.path.basename(img_path))[0]
    ann_path = os.path.join(out_dir, "annotated.jpg")
    title = f"货架识别 · {stem}"
    if eval_mode == "recognition_only":
        sub = f"识别 {len(rows)} 个排面｜未提供期望陈列，仅输出识别结果｜min_conf={min_conf}"
    else:
        sub = (f"{'planogram ' + str(plan_name) if eval_mode == 'planogram' else '按层期望'}｜"
               f"{len(rows)} 个排面：正确 {jc.get('正确', 0)} · 错放 {jc.get('错放', 0)} · 未检出 {jc.get('未检出', 0)}")
    annotate(bgr, rows, ann_path, title, sub)

    result = {
        "status": "ok",
        "image": {"path": img_path, "width": W, "height": H},
        "reliability": {"layout_reliable": layout_reliable, "reasons": layout_reasons},
        "evaluation": {"mode": eval_mode, "planogram": plan_name, "shelf_id": (exp_rows and plan_name) if eval_mode == "planogram" else None},
        "layout": {"bands": bands, "pitch": log.get("pitch_est"), "span": log.get("span"), "n_per_band": log.get("n_est"),
                   "nms": "pitch-grid (auto_detect v0.2)", "seconds": log.get("seconds")},
        "summary": {"detected_slots": len(rows), "judgments": dict(jc), "mean_confidence": mean_conf,
                    "position_evaluated": eval_mode != "recognition_only",
                    "incorrect_slots": anomalies, "layers": layers, "min_confidence": min_conf,
                    "review_threshold": REVIEW_THRESHOLD, "low_confidence_slots": low_conf_out},
        "slots": slot_out,
        "warnings": warnings,
        "artifacts": {"annotated_image": ann_path, "result_json": os.path.join(out_dir, "result.json")},
    }
    rp = os.path.join(out_dir, "result.json")
    json.dump(result, open(rp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    with open(os.path.join(ROOT, "logs", "plugin_runs.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": stamp, "tool": "shelf_check", "image": img_path, "out_dir": out_dir,
                            "evaluation_mode": eval_mode, "planogram": plan_name, "detected_slots": len(rows),
                            "judgments": dict(jc), "mean_confidence": mean_conf, "bands": bands,
                            "pitch": log.get("pitch_est"), "seconds": round(time.time() - t0, 2),
                            "layout_reliable": layout_reliable, "warnings": warnings}, ensure_ascii=False) + "\n")
    print(rp)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"shelf_plugin_check 内部错误：{type(e).__name__}: {e}\n{traceback.format_exc()}", file=sys.stderr)
        sys.exit(4)
