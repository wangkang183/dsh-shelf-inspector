# -*- coding: utf-8 -*-
"""Record the real DSH window while a demo script drives the actual UI.

Screen capture uses Pillow ImageGrab; captions / highlight rectangles / pointer
are drawn from outputs/demo/control.json. Frames are piped to ffmpeg (H.264 mp4).
The recorded UI is NOT simulated: only real screen pixels are used.
"""
import os, sys, time, json, argparse, subprocess, traceback
from PIL import Image, ImageDraw, ImageFont, ImageGrab
import imageio_ffmpeg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = r"C:\Windows\Fonts\msyh.ttc"
FONTB = r"C:\Windows\Fonts\msyhbd.ttc"
BAR_H = 77


def font(sz, bold=False):
    return ImageFont.truetype(FONTB if bold else FONT, sz)


def draw_arrow(d, x, y, scale=1.0):
    # simple white mouse pointer with dark outline
    pts = [(0, 0), (0, 26), (6.5, 20), (11, 31), (16, 29), (11.5, 18), (20, 18)]
    pts = [(int(x + px * scale), int(y + py * scale)) for px, py in pts]
    d.polygon(pts, fill=(255, 255, 255, 250), outline=(24, 34, 52, 255))


def draw_overlay(base, ctrl, elapsed):
    W, H = base.size
    hl = ctrl.get("highlight")
    pt = ctrl.get("pointer")
    if hl:
        x, y, w, h = [int(round(float(v))) for v in hl]
        pad = 6
        box = [max(-20, x - pad), max(-20, y - pad), min(W + 20, x + w + pad), min(H + 20, y + h + pad)]
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        # gentle pulsing glow + crisp yellow outline
        pulse = 0.5 + 0.5 * (0.5 + 0.5 * __import__("math").sin(elapsed * 4.2))
        od.rounded_rectangle(box, radius=10, fill=(255, 208, 92, int(14 + 10 * pulse)), outline=(255, 203, 82, 245), width=4)
        # corner ticks for visibility
        x0, y0, x1, y1 = box
        L = 16
        for (cx, cy, dx, dy) in [(x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)]:
            od.line([(cx, cy), (cx + dx * L, cy)], fill=(255, 230, 150, 255), width=4)
            od.line([(cx, cy), (cx, cy + dy * L)], fill=(255, 230, 150, 255), width=4)
        base.paste(Image.alpha_composite(base.convert("RGBA"), ov).convert("RGB"), (0, 0))
    if pt:
        px, py = [int(round(float(v))) for v in pt]
        ov2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d2 = ImageDraw.Draw(ov2)
        # click ring + white pointer
        r = 13 + int(3 * (0.5 + 0.5 * __import__("math").sin(elapsed * 7)))
        d2.ellipse([px - r, py - r, px + r, py + r], outline=(255, 208, 92, 200), width=3)
        draw_arrow(d2, px, py, 1.0)
        base.paste(Image.alpha_composite(base.convert("RGBA"), ov2).convert("RGB"), (0, 0))


def draw_caption(canvas, ctrl, elapsed):
    W, H = canvas.size
    d = ImageDraw.Draw(canvas)
    top = H - BAR_H
    # bottom bar gradient-ish solid navy with top accent line
    d.rectangle([0, top, W, H], fill="#122038")
    d.rectangle([0, top, W, top + 3], fill="#1677ff")
    # subtle decorative circles on the right
    d.ellipse([W - 62, top + 16, W + 4, top + 82], fill="#172b49")
    d.ellipse([W - 120, top - 20, W - 64, top + 36], fill="#172b49")
    x = 24
    step = str(ctrl.get("step") or "").strip()
    total = str(ctrl.get("total") or "").strip()
    if step:
        txt = f"STEP {step}" + (f" / {total}" if total else "")
        fstep = font(14, True)
        tw = d.textlength(txt, font=fstep)
        d.rounded_rectangle([x, top + 22, x + tw + 22, top + 53], radius=8, fill="#1677ff")
        d.text((x + 11, top + 28), txt, font=fstep, fill="#ffffff")
        x += tw + 36
    caption = str(ctrl.get("caption") or "")
    fcap = font(21, True)
    # shrink caption if it doesn't fit before the right label
    right_label = "货架陈列识别 · 真实界面录屏"
    fright = font(13)
    max_w = W - 24 - d.textlength(right_label, font=fright) - 32 - x
    while d.textlength(caption, font=fcap) > max_w and fcap.size > 14:
        fcap = font(fcap.size - 1, True)
    d.text((x, top + 23), caption, font=fcap, fill="#ffffff")
    # right label
    rw = d.textlength(right_label, font=fright)
    d.text((W - 24 - rw, top + 31), right_label, font=fright, fill="#9db6d6")
    # tiny animated recording dot
    a = 160 + int(80 * (0.5 + 0.5 * __import__("math").sin(elapsed * 5)))
    d.ellipse([W - 24 - rw - 20, top + 34, W - 24 - rw - 8, top + 46], fill=(255, 77, 79, a))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "outputs/demo/raw_demo.mp4"))
    ap.add_argument("--control", default=os.path.join(ROOT, "outputs/demo/control.json"))
    ap.add_argument("--bbox", default="882,363,1282,821")
    ap.add_argument("--fps", type=int, default=12)
    ap.add_argument("--max-seconds", type=float, default=210)
    a = ap.parse_args()
    bx, by, bw, bh = [int(v) for v in a.bbox.split(",")]
    bbox = (bx, by, bx + bw, by + bh)
    W, H = bw, bh + BAR_H
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ff, "-hide_banner", "-loglevel", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(a.fps), "-i", "-",
           "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", a.out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    start = time.time(); nxt = start; frames = 0; last_ctrl = {"caption": "准备中…", "step": ""}
    info_path = os.path.join(os.path.dirname(a.out), "record_info.json")
    reason = "max-seconds"
    try:
        while True:
            now = time.time()
            if now - start >= a.max_seconds:
                reason = "max-seconds"; break
            try:
                ctrl = json.load(open(a.control, encoding="utf-8"))
                last_ctrl = ctrl
            except Exception:
                ctrl = last_ctrl
            if ctrl.get("stop"):
                reason = "stop"; break
            im = ImageGrab.grab(bbox=bbox, all_screens=True).convert("RGB")
            elapsed = time.time() - start
            draw_overlay(im, ctrl, elapsed)
            canvas = Image.new("RGB", (W, H), "#122038")
            canvas.paste(im, (0, 0))
            draw_caption(canvas, ctrl, elapsed)
            try:
                proc.stdin.write(canvas.tobytes())
                proc.stdin.flush()
            except Exception as e:
                reason = "pipe-closed: " + str(e); break
            frames += 1
            nxt += 1.0 / a.fps
            delay = nxt - time.time()
            if delay > 0: time.sleep(delay)
            else: nxt = time.time()
    except Exception:
        reason = "exception: " + traceback.format_exc()[-500:]
    finally:
        try: proc.stdin.close()
        except Exception: pass
        try: proc.wait(timeout=30)
        except Exception: proc.kill()
        err = b""
        try: err = proc.stderr.read()
        except Exception: pass
        dur = time.time() - start
        info = {"out": a.out, "frames": frames, "seconds": round(dur, 2), "fps": a.fps, "size": [W, H], "reason": reason, "ffmpeg_rc": proc.returncode, "ffmpeg_err": err.decode("utf-8", "ignore")[-800:], "bytes": os.path.getsize(a.out) if os.path.exists(a.out) else 0}
        json.dump(info, open(info_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main()
