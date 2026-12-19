# -*- coding: utf-8 -*-
"""Build a labelled contact sheet from manifest thumbnails, for visual triage."""
import sys, os, json, ssl, urllib.request, io, time
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "outputs")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
CTX = ssl._create_unverified_context()
FONT = r"C:\Windows\Fonts\msyh.ttc"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://www.bing.com/"})
    with urllib.request.urlopen(req, timeout=25, context=CTX) as r:
        return r.read()


def main(key, start=0, end=None, cols=6, cell=190):
    mf = os.path.join(RAW, key, "manifest.json")
    m = json.load(open(mf, encoding="utf-8"))
    end = len(m) if end is None else min(end, len(m))
    items = list(range(start, end))
    font = ImageFont.truetype(FONT, 16)
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell, rows * cell), "white")
    dr = ImageDraw.Draw(sheet)
    tdir = os.path.join(RAW, key, "thumbs"); os.makedirs(tdir, exist_ok=True)
    from concurrent.futures import ThreadPoolExecutor
    def fetch(i):
        tp = os.path.join(tdir, f"{i:03d}.jpg")
        if not os.path.exists(tp):
            try:
                open(tp, "wb").write(get(m[i]["turl"]))
            except Exception as e:
                print("thumb fail", i, repr(e))
        return tp
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(fetch, items))
    for n, i in enumerate(items):
        it = m[i]
        x, y = (n % cols) * cell, (n // cols) * cell
        tp = os.path.join(tdir, f"{i:03d}.jpg")
        try:
            im = Image.open(tp).convert("RGB")
            im.thumbnail((cell - 8, cell - 30))
            sheet.paste(im, (x + (cell - im.width) // 2, y + 24 + (cell - 30 - im.height) // 2))
        except Exception as e:
            dr.text((x + 4, y + 60), "load fail", fill="red", font=font)
        dr.rectangle([x, y, x + cell - 1, y + 22], fill="#222")
        dr.text((x + 4, y + 1), f"{i}", fill="white", font=font)
    os.makedirs(OUT, exist_ok=True)
    fp = os.path.join(OUT, f"candidates_{key}_{start}_{end}.jpg")
    sheet.save(fp, quality=82)
    print(fp, sheet.size)


if __name__ == "__main__":
    key = sys.argv[1]; start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    end = int(sys.argv[3]) if len(sys.argv) > 3 else None
    cols = int(sys.argv[4]) if len(sys.argv) > 4 else 6
    main(key, start, end, cols)
