# -*- coding: utf-8 -*-
"""Draw the snack-store shelf planogram (示意货架图) and export planogram.json.

Layout: shelf A, 4 layers x 8 facings (slots), front view.
  L1 黄金视线层 : lays_original x4 | lays_cucumber x4
  L2 顺手层     : lays_original x4 | lays_cucumber x4
  L3 饼干层     : oreo_original x8
  L4 底层       : lays_original x4 | lays_cucumber x4
"""
import os, json, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
W, H = 1880, 1140
FONT = r"C:\Windows\Fonts\msyh.ttc"
FONTB = r"C:\Windows\Fonts\msyhbd.ttc"
_fc = {}
def F(size, bold=False):
    key = (size, bold)
    if key not in _fc:
        p = FONTB if (bold and os.path.exists(FONTB)) else FONT
        _fc[key] = ImageFont.truetype(p, size)
    return _fc[key]

ROWS = [
    ("L1", "黄金视线层", [("lays_original", 4), ("lays_cucumber", 4)]),
    ("L2", "顺手层", [("lays_original", 4), ("lays_cucumber", 4)]),
    ("L3", "饼干层", [("oreo_original", 8)]),
    ("L4", "底层", [("lays_original", 4), ("lays_cucumber", 4)]),
]
SKU_STYLE = {
    "lays_original": {"cn": "乐事原味", "en": "LAY'S ORIGINAL", "spec": "70g", "top": (255, 219, 46), "bot": (241, 190, 8), "flavor": "美国经典原味", "text": (120, 78, 0)},
    "lays_cucumber": {"cn": "乐事黄瓜味", "en": "LAY'S CUCUMBER", "spec": "70g", "top": (150, 205, 104), "bot": (82, 160, 70), "flavor": "清爽黄瓜味", "text": (20, 82, 22)},
    "oreo_original": {"cn": "奥利奥原味", "en": "OREO ORIGINAL", "spec": "97g", "top": (46, 106, 205), "bot": (12, 52, 130)},
}

# geometry
LEFT_LABEL_X = 62
FRAME_L = 150
FRAME_R = 1364
IN_L = 166
IN_R = 1348
SLOT_W = (IN_R - IN_L) / 8.0
ROW_TOP0 = 186
ROW_H = 196
PROD_H = 158
SHELF_BOTTOM = ROW_TOP0 + 4 * ROW_H - 4


def vertical_gradient(size, top, bot):
    w, h = size
    t = np.linspace(0, 1, h)[:, None, None]
    arr = (np.array(top)[None, None, :] * (1 - t) + np.array(bot)[None, None, :] * t)
    arr = np.repeat(arr, w, axis=1).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def bag_image(w, h, style, sku, rng):
    """A stylised but colour-faithful crisp bag."""
    pad = 4
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # silhouette mask: rounded bag + serrated seals
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([2, 8, w - 3, h - 9], radius=int(w * 0.14), fill=255)
    for yy in (0, h - 12):
        pts = [(2, yy + 6)]
        for k in range(0, w - 4, 8):
            pts += [(2 + k + 4, yy), (2 + k + 8, yy + 6)]
        pts += [(w - 3, yy + 6), (w - 3, yy + 12), (2, yy + 12)]
        md.polygon(pts, fill=255)
    grad = vertical_gradient((w, h), style["top"], style["bot"]).convert("RGBA")
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img, "RGBA")
    # glossy highlight
    hl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    hd.ellipse([w * 0.10, h * 0.06, w * 0.55, h * 0.60], fill=(255, 255, 255, 38))
    hl = hl.filter(ImageFilter.GaussianBlur(7))
    img = Image.alpha_composite(img, Image.composite(hl, Image.new("RGBA", (w, h), (0, 0, 0, 0)), mask))
    d = ImageDraw.Draw(img, "RGBA")
    # Lay's roundel
    cx, cy = w * 0.5, h * 0.37
    ry = w * 0.235
    d.ellipse([cx - ry, cy - ry, cx + ry, cy + ry], fill=(255, 214, 40), outline=(255, 255, 255), width=2)
    bw, bh = w * 0.62, w * 0.27
    d.rounded_rectangle([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], radius=int(bh * 0.45), fill=(215, 28, 30))
    f1 = F(max(11, int(w * 0.155)), True)
    t1 = "Lay's"
    tw = d.textlength(t1, font=f1)
    d.text((cx - tw / 2 - w * 0.085, cy - bh * 0.52), t1, font=f1, fill="white")
    f2 = F(max(10, int(w * 0.12)), True)
    t2 = "乐事"
    d.text((cx + w * 0.02, cy - bh * 0.45), t2, font=f2, fill="white")
    # flavour line
    f3 = F(max(10, int(w * 0.105)), True)
    t3 = style["flavor"]
    tw = d.textlength(t3, font=f3)
    d.text((cx - tw / 2, cy + ry * 0.72), t3, font=f3, fill=style["text"])
    # bottom corner illustrations
    if sku == "lays_original":
        for (ex, ey, rx, ry_, rot) in [(0.24, 0.77, 0.17, 0.10, 0), (0.78, 0.76, 0.16, 0.10, 0), (0.5, 0.86, 0.14, 0.08, 0)]:
            box = [w * (ex - rx), h * (ey - ry_), w * (ex + rx), h * (ey + ry_)]
            d.ellipse(box, fill=(246, 226, 158), outline=(214, 176, 90), width=2)
            d.arc([box[0] + 5, box[1] + 4, box[2] - 5, box[3] - 4], 200, 330, fill=(255, 245, 210), width=2)
    elif sku == "lays_cucumber":
        for (ex, ey, r) in [(0.24, 0.77, 0.135), (0.78, 0.78, 0.12), (0.5, 0.87, 0.10)]:
            rr = w * r
            d.ellipse([w * ex - rr, h * ey - rr, w * ex + rr, h * ey + rr], fill=(142, 199, 92), outline=(70, 132, 52), width=2)
            d.ellipse([w * ex - rr * 0.62, h * ey - rr * 0.62, w * ex + rr * 0.62, h * ey + rr * 0.62], fill=(205, 231, 166))
    else:
        # Oreo box front: cookies + milk splash
        # splash
        d.ellipse([w * 0.47, h * 0.52, w * 0.95, h * 0.96], fill=(246, 249, 252, 235))
        for (ex, ey, r) in [(0.30, 0.68, 0.20), (0.62, 0.75, 0.17)]:
            rr = w * r
            d.ellipse([w * ex - rr, h * ey - rr * 0.78, w * ex + rr, h * ey + rr * 0.78], fill=(250, 250, 250), outline=(210, 214, 220), width=2)
            d.ellipse([w * ex - rr * 0.80, h * ey - rr * 0.62, w * ex + rr * 0.80, h * ey + rr * 0.62], fill=(38, 30, 27))
            for ang in range(0, 360, 45):
                px = w * ex + math.cos(math.radians(ang)) * rr * 0.52
                py = h * ey + math.sin(math.radians(ang)) * rr * 0.40
                d.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(70, 58, 50))
            d.ellipse([w * ex - rr * 0.20, h * ey - rr * 0.16, w * ex + rr * 0.20, h * ey + rr * 0.16], fill=(38, 30, 27))
            d.text((w * ex - 11, h * ey - 8), "OREO", font=F(max(8, int(w * 0.075)), True), fill=(240, 240, 240))
    # seal lines
    d.line([(4, 10), (w - 4, 10)], fill=(255, 255, 255, 80), width=1)
    return img


def box_image(w, h, style):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    # top face (lighter) and front face
    top_h = int(h * 0.16)
    d.rectangle([0, 0, w - 1, h - 1], fill=style["bot"])
    d.rectangle([0, 0, w - 1, top_h], fill=style["top"])
    d.line([(0, top_h), (w - 1, top_h)], fill=(90, 140, 225), width=2)
    grad = vertical_gradient((w, h - top_h), style["top"], style["bot"]).convert("RGBA")
    img.paste(grad, (0, top_h))
    d = ImageDraw.Draw(img, "RGBA")
    # text
    d.text((int(w * 0.07), int(h * 0.20)), "OREO", font=F(max(12, int(h * 0.20)), True), fill=(255, 255, 255))
    d.text((int(w * 0.07), int(h * 0.45)), "奥利奥", font=F(max(13, int(h * 0.24)), True), fill=(255, 255, 255), stroke_width=2, stroke_fill=(17, 55, 130))
    d.text((int(w * 0.075), int(h * 0.80)), "经典原味 97g", font=F(max(9, int(h * 0.105)), True), fill=(225, 238, 255))
    # cookie
    cx, cy, r = w * 0.79, h * 0.55, h * 0.29
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(245, 247, 250))
    d.ellipse([cx - r * 0.84, cy - r * 0.84, cx + r * 0.84, cy + r * 0.84], fill=(38, 30, 27))
    for ang in range(0, 360, 45):
        px = cx + math.cos(math.radians(ang)) * r * 0.55
        py = cy + math.sin(math.radians(ang)) * r * 0.55
        d.ellipse([px - 2.2, py - 2.2, px + 2.2, py + 2.2], fill=(95, 80, 70))
    d.ellipse([cx - r * 0.22, cy - r * 0.22, cx + r * 0.22, cy + r * 0.22], fill=(38, 30, 27))
    d.text((cx - r * 0.30, cy - r * 0.16), "OREO", font=F(max(7, int(r * 0.30)), True), fill=(235, 235, 235))
    # edge shading
    d.rectangle([0, 0, w - 1, h - 1], outline=(8, 34, 90), width=2)
    return img


def main():
    rng = np.random.RandomState(7)
    img = Image.new("RGB", (W, H), "#F4EFE4")
    d = ImageDraw.Draw(img)
    # paper texture: subtle horizontal lines
    for y in range(0, H, 6):
        d.line([(0, y), (W, y)], fill=(238, 232, 220), width=1)
    # header
    d.text((62, 34), "零食专卖店 · 货架陈列示意图", font=F(46, True), fill="#1E2B22")
    d.text((64, 98), "货架 A ｜ 4 层 × 8 排面 ｜ 正面视角 · 相对位置示意（非真实尺寸）｜ 每格 = 1 个排面 facing", font=F(21), fill="#736B5D")
    d.rounded_rectangle([1400, 46, 1818, 92], radius=23, fill="#1E3A2C")
    d.text((1422, 56), "PLANOGRAM · 标准陈列图 v1", font=F(19, True), fill="#F3EAD7")

    # shelf back board
    d.rectangle([FRAME_L, 160, FRAME_R, SHELF_BOTTOM + 18], fill="#E9DCC3")
    # interior back (slightly lighter than frame)
    d.rectangle([IN_L - 2, 168, IN_R + 2, SHELF_BOTTOM], fill="#F3EAD8")
    # side pillars
    for px in (FRAME_L, FRAME_R - 16):
        d.rectangle([px, 158, px + 16, SHELF_BOTTOM + 18], fill="#8B5E3B")
        d.rectangle([px + 3, 158, px + 6, SHELF_BOTTOM + 18], fill="#A97B52")

    plan = {}
    for ri, (rid, rlabel, segments) in enumerate(ROWS):
        rt = ROW_TOP0 + ri * ROW_H
        # soft shadow behind products
        d.rectangle([IN_L, rt + 8, IN_R, rt + PROD_H - 4], fill="#EFE4CF")
        # row label on the left
        d.text((LEFT_LABEL_X, rt + 42), rid, font=F(34, True), fill="#2A3B2E")
        d.text((LEFT_LABEL_X, rt + 88), rlabel, font=F(15), fill="#7A6F5C")
        # slots
        k = 0
        for sku, n in segments:
            for j in range(n):
                x = IN_L + k * SLOT_W
                cx = x + SLOT_W / 2
                if sku == "oreo_original":
                    bw_, bh_ = int(SLOT_W * 0.86), int(PROD_H * 0.60)
                    im = box_image(bw_, bh_, SKU_STYLE[sku])
                    # stacked spare boxes behind (simple offset rectangles)
                    d.rounded_rectangle([cx - bw_ / 2 + 5, rt + PROD_H - bh_ - 8, cx + bw_ / 2 + 5, rt + PROD_H - 8], radius=4, fill="#0C2F77")
                    ytop = rt + PROD_H - bh_ - 2
                else:
                    bw_ = int(SLOT_W * 0.76); bh_ = int(PROD_H * 0.96)
                    im = bag_image(bw_, bh_, SKU_STYLE[sku], sku, rng)
                    ytop = rt + PROD_H - bh_ - 2
                # shadow
                sh = Image.new("RGBA", (bw_ + 14, 16), (0, 0, 0, 0))
                ImageDraw.Draw(sh).ellipse([2, 2, bw_ + 12, 14], fill=(40, 30, 15, 70))
                sh = sh.filter(ImageFilter.GaussianBlur(3))
                img.paste(sh, (int(cx - bw_ / 2 - 7), int(ytop + bh_ - 8)), sh)
                img.paste(im, (int(cx - bw_ / 2), int(ytop)), im)
                # slot id small
                sid = f"{rid}-{k + 1:02d}"
                d.text((x + SLOT_W / 2 - 19, rt + PROD_H + 4), sid, font=F(13), fill="#6C6252")
                plan.setdefault(rid, []).append({"slot": sid, "sku": sku})
                k += 1
        # plank and price strip
        d.rectangle([IN_L - 2, rt + PROD_H, IN_R + 2, rt + PROD_H + 6], fill="#D7C2A0")
        d.rectangle([IN_L - 2, rt + PROD_H + 6, IN_R + 2, rt + PROD_H + 16], fill="#B58B5A")
        d.rectangle([IN_L - 2, rt + PROD_H + 16, IN_R + 2, rt + PROD_H + 24], fill="#8B6A45")
        # price tags (white labels) on strip every slot
        for j in range(8):
            xx = IN_L + j * SLOT_W
            d.rounded_rectangle([xx + 10, rt + PROD_H + 4, xx + SLOT_W - 12, rt + PROD_H + 18], radius=3, fill="#FFFDF4", outline="#D6CDBB")
    # base
    d.rectangle([FRAME_L - 6, SHELF_BOTTOM + 14, FRAME_R + 6, SHELF_BOTTOM + 34], fill="#6F4A2C")
    d.rectangle([FRAME_L - 6, SHELF_BOTTOM + 14, FRAME_R + 6, SHELF_BOTTOM + 20], fill="#9B724A")
    # floor shadow
    shadow = Image.new("RGBA", (W, 60), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse([FRAME_L, 8, FRAME_R, 48], fill=(60, 40, 20, 50))
    shadow = shadow.filter(ImageFilter.GaussianBlur(10))
    img.paste(shadow, (0, SHELF_BOTTOM + 30), shadow)

    # ---------------- right legend panel ----------------
    px0, py0, px1, py1 = 1392, 160, 1840, 1004
    d.rounded_rectangle([px0, py0, px1, py1], radius=24, fill="#FFFDF7", outline="#DED3BE", width=2)
    d.text((px0 + 26, py0 + 24), "SKU 图例（3 个精准 SKU）", font=F(25, True), fill="#1E2B22")
    d.text((px0 + 27, py0 + 62), "颜色为包装主色示意，非品牌官方素材", font=F(15), fill="#8E8474")
    entries = [
        ("lays_original", "乐事原味", "乐事薯片 美国经典原味 · 70g", "亮黄袋 · 黄色占 84%，红 logo 5%"),
        ("lays_cucumber", "乐事黄瓜味", "乐事薯片 清爽黄瓜味 · 70g", "浅绿袋 · 绿+黄绿占 68%，黄色 18%"),
        ("oreo_original", "奥利奥原味", "奥利奥夹心饼干 经典原味 · 97g 盒", "深蓝盒 · 蓝 47% + 黑白 51%"),
    ]
    yy = py0 + 102
    for sku, cn, full, feat in entries:
        st = SKU_STYLE[sku]
        if sku == "oreo_original":
            d.rounded_rectangle([px0 + 26, yy + 6, px0 + 86, yy + 54], radius=6, fill=st["top"], outline=st["bot"], width=3)
            d.ellipse([px0 + 42, yy + 16, px0 + 70, yy + 44], fill="#26201C")
        else:
            d.rounded_rectangle([px0 + 26, yy + 2, px0 + 86, yy + 58], radius=12, fill=st["top"], outline=st["bot"], width=2)
            d.ellipse([px0 + 42, yy + 16, px0 + 70, yy + 44], fill=(214, 30, 30))
        d.text((px0 + 102, yy + 1), cn + "  ·  " + sku, font=F(20, True), fill="#22301F")
        d.text((px0 + 102, yy + 31), full, font=F(14), fill="#5F574A")
        d.text((px0 + 102, yy + 53), feat, font=F(14), fill="#8A5A1C")
        yy += 88
    # divider
    d.line([(px0 + 26, yy + 4), (px1 - 26, yy + 4)], fill="#E6DBC6", width=2)
    yy += 22
    d.text((px0 + 26, yy), "陈列规则（planogram）", font=F(23, True), fill="#1E2B22")
    yy += 42
    rules = [
        ("L1 / L2 / L4", "左 4 格 = 乐事原味；右 4 格 = 乐事黄瓜味"),
        ("L3", "整层 8 格 = 奥利奥原味（饼干层）"),
        ("排面", "每个编号格 = 1 个 facing，编号 L层-格"),
        ("位置判定", "实际 SKU ≠ 期望 → 错放串位"),
        ("", "格子空缺 → 缺货；置信度过低 → 未知"),
    ]
    for k, v in rules:
        if k:
            d.text((px0 + 26, yy), k, font=F(16, True), fill="#2E5B3F")
            d.text((px0 + 122, yy), v, font=F(16), fill="#3B362D")
        else:
            d.text((px0 + 122, yy), v, font=F(16), fill="#3B362D")
        yy += 34
    # mini color key
    yy += 12
    d.text((px0 + 26, yy), "色卡（Lab 特征统计结果）", font=F(17, True), fill="#1E2B22")
    yy += 30
    for sku, prof_path in [("lays_original", None), ("lays_cucumber", None), ("oreo_original", None)]:
        pass
    d.rounded_rectangle([px0 + 26, yy, px0 + 48, yy + 20], radius=4, fill="#FFD726"); d.text((px0 + 56, yy - 1), "黄 84%", font=F(15), fill="#463F33")
    d.rounded_rectangle([px0 + 142, yy, px0 + 164, yy + 20], radius=4, fill="#8CC25C"); d.text((px0 + 172, yy - 1), "绿/黄绿 68%", font=F(15), fill="#463F33")
    d.rounded_rectangle([px0 + 306, yy, px0 + 328, yy + 20], radius=4, fill="#2053B8"); d.text((px0 + 336, yy - 1), "蓝 47%", font=F(15), fill="#463F33")

    os.makedirs("outputs", exist_ok=True); os.makedirs("config", exist_ok=True)
    img.save("outputs/shelf_plan.png")
    # planogram json
    plan_rows = []
    for rid, rlabel, _ in ROWS:
        plan_rows.append({"row": rid, "label": rlabel, "slots": plan[rid]})
    planogram = {"shelf_id": "A", "name": "零食专卖店货架A", "view": "front", "rows": plan_rows,
                 "sku_order": [s["id"] for s in json.load(open("config/skus.json", encoding="utf-8"))["skus"]],
                 "notes": "每个 slot 是一个 facing；相对位置示意，非真实尺寸。L3 为奥利奥原味整层。"}
    json.dump(planogram, open("config/planogram.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved outputs/shelf_plan.png", img.size, "slots:", sum(len(r["slots"]) for r in plan_rows))


if __name__ == "__main__":
    main()
