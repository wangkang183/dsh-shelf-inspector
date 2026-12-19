# -*- coding: utf-8 -*-
"""Run the real plugin entry on all stress images and collect one JSON summary.

A) derived variants (data/stress/derived/variants.json): known expectations,
   quantitative degradation curve for far / blur / barrel distortion.
B) real web images (config/stress_images.json): no target-SKU ground truth;
   recognition-only mode, qualitative pass + crash/warning observations.
"""
import os, sys, json, subprocess, time, datetime, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)


def run_cli(image, out_dir, expected=None):
    args = [sys.executable, "scripts/shelf_plugin_check.py", "--image", image, "--out-dir", out_dir]
    if expected:
        args += ["--expected", ",".join(expected)]
    t0 = time.time()
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    res = None
    rp = os.path.join(out_dir, "result.json")
    if os.path.exists(rp) and os.path.getmtime(rp) >= t0 - 1:
        try: res = json.load(open(rp, encoding="utf-8"))
        except Exception: res = None
    err = (r.stderr or "").strip() or (r.stdout or "").strip()
    return r.returncode, res, err, round(time.time() - t0, 2)


def summarize_result(res, rc, err, seconds):
    row = {"ok": rc == 0 and res is not None, "rc": rc, "seconds": seconds}
    if res is None:
        row["error"] = err.splitlines()[-1][:500] if err else "no result"
        return row
    s = res["summary"]; l = res["layout"]
    scores = [sl["score"] for sl in res.get("slots", [])]
    reli = res.get("reliability", {})
    row.update({"layout_reliable": reli.get("layout_reliable"), "reliability_reasons": reli.get("reasons", []),
                "bands": l["bands"], "n_bands": len(l["bands"]), "pitch": l["pitch"], "slots": s["detected_slots"],
                "judgments": s["judgments"], "mean_conf": s["mean_confidence"],
                "min_score": round(min(scores), 4) if scores else None,
                "low_conf": len(s.get("low_confidence_slots", [])),
                "warnings": res.get("warnings", []),
                "layers": [{"band": x["band"], "detected": x["detected"], "predictions": x["predictions"]} for x in s.get("layers", [])],
                "annotated": res["artifacts"]["annotated_image"], "result_json": res["artifacts"]["result_json"]})
    if "正确" in s["judgments"] or "错放" in s["judgments"] or "未检出" in s["judgments"]:
        row["accuracy"] = round(s["judgments"].get("正确", 0) / max(1, s["detected_slots"]), 3)
    return row


def main():
    out = {"generated": datetime.datetime.now().isoformat(timespec="seconds"), "derived": [], "real": []}
    vj = json.load(open("data/stress/derived/variants.json", encoding="utf-8"))
    for v in vj["variants"]:
        od = os.path.join("outputs/stress_runs/derived", v["name"])
        rc, res, err, sec = run_cli(v["path"], od, v["expected"])
        row = {"name": v["name"], "family": v["family"], "param": v["param"], "size_wh": v["size_wh"], "path": v["path"]}
        row.update(summarize_result(res, rc, err, sec))
        out["derived"].append(row)
        print(f'[derived] {v["name"]:16s} ok={row["ok"]} bands={row.get("n_bands")} slots={row.get("slots")} judgements={row.get("judgments")} acc={row.get("accuracy")} mean={row.get("mean_conf")} {"" if row["ok"] else row.get("error","")}')
    cfg = json.load(open("config/stress_images.json", encoding="utf-8"))
    for im in cfg["images"]:
        od = os.path.join("outputs/stress_runs/real", im["tag"])
        rc, res, err, sec = run_cli(im["path"], od, None)
        row = {"tag": im["tag"], "family": im["family"], "desc": im["desc"], "path": im["path"],
               "image_size": res["image"] if res else None}
        row.update(summarize_result(res, rc, err, sec))
        out["real"].append(row)
        print(f'[real] {im["tag"]:16s} ok={row["ok"]} bands={row.get("n_bands")} pitch={row.get("pitch")} slots={row.get("slots")} preds={[(l["band"], l["predictions"]) for l in row.get("layers", [])]} mean={row.get("mean_conf")} {"" if row["ok"] else row.get("error","")}')
    out["meta"] = {"derived_source": vj["source"], "derived_expected_per_layer": vj["expected_per_layer"],
                   "derived_note": vj["note"], "real_note": cfg["note"]}
    json.dump(out, open("outputs/stress_validation.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved outputs/stress_validation.json")


if __name__ == "__main__":
    main()
