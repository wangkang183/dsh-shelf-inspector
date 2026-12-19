# -*- coding: utf-8 -*-
"""Draw the v2 shelf plan: compartments (bins) filled with PILES of many units.

Shelf C: 4 layers x 3 compartments = 12 bins. Each bin is one SKU pile (many
packs stacked together). The recognition unit is the compartment, not a
single pack / facing. Exports outputs/shelf_plan_bins.png.
"""
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
os.chdir(ROOT)
from draw_shelf import bag_image, box_image, vertical_gradient, F, SKU_STYLE

W, H = 1900, 1160
FRAME_L, FRAME_R = 150, 1364
IN_L, IN_R = 166, 1348
ROW_TOP0, ROW_H, PROD_H = 186, 200, 160
BIN_W = (IN_R - IN_L) / 3.0
SHELF_BOTTOM = ROW_TOP0 + 4 * ROW_H - 4
PLAN = json.load(open("config/planogram_bins.json", encoding="utf-8"))
NAMES = {"lays_original": "乐事原味", "lays_cucumber": "乐事黄瓜味", "oreo_original": "奥利奥原味", "xiangbala_egg": "乡巴佬卤蛋"}
SHORT = {"lays_original": "原味", "lays_cucumber": "黄瓜味", "oreo_original": "奥利奥", "xiangbala_egg": "卤蛋"}
HEX = {"lays_original": "#F2D024", "lays_cucumber": "#6FB34A", "oreo_original": "#1F4FA8", "xiangbala_egg": "#B58A3A"}


def rot_pack(pack, angle):
    return pack.rotate(angle, expand=True, resample=Image.BICUBIC)


def egg_pack(w, h):
    """Stylised gold-top / black pouch with a brown egg seen through the window."""
    base = Image.new("RGB", (w, h), (27, 25, 23))
    top_h = int(h * 0.40)
    bd = ImageDraw.Draw(base)
    for yy in range(top_h):
        t = yy / max(1, top_h - 1)
        bd.line([(0, yy), (w, yy)], fill=(int(214 - 28 * t), int(190 - 32 * t), int(108 - 30 * t)))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([2, 2, w - 3, h - 3], radius=int(w * 0.16), fill=255)
    im = base.convert("RGBA"); im.putalpha(mask)
    d = ImageDraw.Draw(im, "RGBA")
    d.line([(3, top_h), (w - 3, top_h)], fill=(255, 236, 170, 170), width=2)
    # gold serrated top edge
    for x in range(4, w - 4, max(5, w // 14)):
        d.line([(x, 2), (x + 2, 7)], fill=(255, 240, 184, 170), width=1)
    # calligraphy 「乡巴佬」
    fs = max(10, int(w * 0.30))
    d.text((w * 0.5, h * 0.20), "乡巴佬", font=F(fs, True), fill=(26, 22, 18), anchor="mm")
    # egg window
    cx, cy, rx, ry = w * 0.5, h * 0.68, w * 0.28, h * 0.205
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(143, 97, 62), outline=(94, 60, 36), width=2)
    d.ellipse([cx - rx * 0.72, cy - ry * 0.74, cx - rx * 0.10, cy - ry * 0.10], fill=(190, 143, 104))
    d.ellipse([cx - rx * 0.35, cy - ry * 0.32, cx - rx * 0.12, cy - ry * 0.18], fill=(214, 177, 142))
    # tiny red seal
    d.ellipse([w * 0.76, h * 0.49, w * 0.88, h * 0.53], fill=(178, 36, 36))
    d.rounded_rectangle([2, 2, w - 3, h - 3], radius=int(w * 0.16), outline=(70, 58, 40), width=2)
    return im


def pile_for(sku, bin_w, bin_h, rng):
    """Returns [(x, y, pack_image)] positioned for a bin of size bin_w x bin_h."""
    out = []
    if sku in ("lays_original", "lays_cucumber"):
        st = SKU_STYLE[sku]
        pw, ph = int(bin_w * 0.25), int(bin_h * 0.74)
        for row, (yy, scale) in enumerate([(0.04, 0.92), (0.27, 1.0)]):
            cols = 3 if row == 1 else 4
            for c in range(cols):
                w = int(pw * scale); h = int(ph * scale)
                im = rot_pack(bag_image(w, h, st, sku, rng), rng.uniform(-4, 4))
                x = (bin_w - w) / 2 + (c - (cols - 1) / 2) * (bin_w * (0.225 if row else 0.235)) + rng.uniform(-3, 3)
                y = bin_h * yy + rng.uniform(-2, 2)
                out.append((int(x), int(y), im))
    elif sku == "oreo_original":
        st = SKU_STYLE[sku]
        bw, bh = int(bin_w * 0.295), int(bin_h * 0.36)
        for row, yy in enumerate([0.06, 0.34, 0.62]):
            for c in range(3):
                im = rot_pack(box_image(bw, bh, st), rng.uniform(-2.5, 2.5))
                x = (bin_w - bw) / 2 + (c - 1) * (bin_w * 0.30) + rng.uniform(-2, 2)
                y = bin_h * yy + rng.uniform(-1, 1)
                out.append((int(x), int(y), im))
    else:  # xiangbala_egg
        pw, ph = int(bin_w * 0.235), int(bin_h * 0.62)
        for row, (yy, cols) in enumerate([(0.04, 4), (0.28, 4), (0.52, 3)]):
            for c in range(cols):
                im = rot_pack(egg_pack(pw, ph), rng.uniform(-3.5, 3.5))
                x = (bin_w - pw) / 2 + (c - (cols - 1) / 2) * (bin_w * 0.245) + rng.uniform(-3, 3)
                y = bin_h * yy + rng.uniform(-2, 2)
                out.append((int(x), int(y), im))
    return out


def main():
    rng = np.random.RandomState(2026)
    img = Image.new("RGB", (W, H), "#F4EFE4")
    d = ImageDraw.Draw(img)
    for y in range(0, H, 6):
        d.line([(0, y), (W, y)], fill=(238, 232, 220), width=1)
    d.text((62, 30), "零食专卖店 · 分格堆叠货架示意图", font=F(46, True), fill="#1E2B22")
    d.text((64, 94), "货架 C ｜ 4 层 × 3 隔间 = 12 个堆位 ｜ 每个隔间堆放多件同一种 SKU（堆头/叠放）｜ 识别单位 = 隔间，不是单件包装", font=F(20), fill="#736B5D")
    d.rounded_rectangle([1400, 42, 1838, 88], radius=23, fill="#1E3A2C")
    d.text((1422, 52), "PLANOGRAM · 分格堆叠版 v2", font=F(19, True), fill="#F3EAD7")

    d.rectangle([FRAME_L, 160, FRAME_R, SHELF_BOTTOM + 18], fill="#E9DCC3")
    d.rectangle([IN_L - 2, 168, IN_R + 2, SHELF_BOTTOM], fill="#F3EAD8")
    for px in (FRAME_L, FRAME_R - 16):
        d.rectangle([px, 158, px + 16, SHELF_BOTTOM + 18], fill="#8B5E3B")
        d.rectangle([px + 3, 158, px + 6, SHELF_BOTTOM + 18], fill="#A97B52")

    for ri, row in enumerate(PLAN["rows"]):
        rt = ROW_TOP0 + ri * ROW_H
        board_top = rt + PROD_H
        d.rectangle([IN_L, rt + 6, IN_R, board_top], fill="#EFE4CF")
        d.text((62, rt + 38), row["row"], font=F(34, True), fill="#2A3B2E")
        d.text((62, rt + 84), row["label"], font=F(15), fill="#7A6F5C")
        for ci, comp in enumerate(row["compartments"]):
            bx = IN_L + ci * BIN_W
            # soft bin shadow / inner mat
            d.rounded_rectangle([bx + 8, rt + 10, bx + BIN_W - 8, board_top - 2], radius=8, fill="#E9DDC4")
            pile = pile_for(comp["sku"], BIN_W - 18, PROD_H - 14, rng)
            # contact shadow under pile
            d.ellipse([bx + 28, board_top - 26, bx + BIN_W - 28, board_top + 4], fill="#CFC0A2")
            for (px, py, im) in pile:
                img.paste(im, (int(bx + 9 + px), int(rt + 6 + py)), im)
            # id badge
            d.rounded_rectangle([bx + 12, rt + 10, bx + 86, rt + 34], radius=8, fill="#1F3B2E")
            d.text((bx + 20, rt + 12), comp["id"], font=F(14, True), fill="#F4ECD8")
            # bottom label
            label = NAMES[comp["sku"]] + " · 堆头"
            tw = d.textlength(label, font=F(15, True))
            d.rounded_rectangle([bx + BIN_W / 2 - tw / 2 - 10, rt + PROD_H - 30, bx + BIN_W / 2 + tw / 2 + 10, rt + PROD_H - 4], radius=11, fill="#FFFDF4", outline="#C9BDA6")
            d.text((bx + BIN_W / 2 - tw / 2, rt + PROD_H - 28), label, font=F(15, True), fill="#2B2B22")
            # acrylic-like divider at the right edge of every bin except maybe last handled with frame
            if ci < 2:
                dx = int(IN_L + (ci + 1) * BIN_W)
                d.rectangle([dx - 4, rt + 2, dx + 4, board_top + 16], fill="#8B7A63")
                d.rectangle([dx - 4, rt + 2, dx - 1, board_top + 16], fill="#CDBFA7")
        # plank, price strip
        d.rectangle([IN_L - 2, board_top, IN_R + 2, board_top + 6], fill="#D7C2A0")
        d.rectangle([IN_L - 2, board_top + 6, IN_R + 2, board_top + 16], fill="#B58B5A")
        d.rectangle([IN_L - 2, board_top + 16, IN_R + 2, board_top + 24], fill="#8B6A45")

    d.rectangle([FRAME_L - 6, SHELF_BOTTOM + 14, FRAME_R + 6, SHELF_BOTTOM + 34], fill="#6F4A2C")
    d.rectangle([FRAME_L - 6, SHELF_BOTTOM + 14, FRAME_R + 6, SHELF_BOTTOM + 20], fill="#9B724A")

    # ---------- right legend ----------
    px0, py0, px1, py1 = 1400, 120, 1846, 1010
    d.rounded_rectangle([px0, py0, px1, py1], radius=24, fill="#FFFDF7", outline="#DED3BE", width=2)
    d.text((px0 + 24, py0 + 20), "识别口径：以「隔间（堆）」为单位", font=F(23, True), fill="#1E2B22")
    d.text((px0 + 24, py0 + 54), "一个分隔里堆着多件同款商品，不切分单件", font=F(15), fill="#8E8474")
    y = py0 + 92
    # four SKUs
    for sku in ("lays_original", "lays_cucumber", "oreo_original", "xiangbala_egg"):
        hexv = HEX[sku]
        d.rounded_rectangle([px0 + 24, y + 2, px0 + 56, y + 34], radius=8, fill=hexv, outline="#BEB39C")
        d.text((px0 + 68, y - 1), NAMES[sku], font=F(19, True), fill="#22301F")
        d.text((px0 + 68, y + 24), sku, font=F(13), fill="#8A8172")
        y += 58
    d.line([(px0 + 24, y + 4), (px1 - 24, y + 4)], fill="#E6DBC6", width=2)
    y += 20
    d.text((px0 + 24, y), "怎么判定", font=F(22, True), fill="#1E2B22"); y += 38
    rules = [
        ("识别范围", "每个隔间内部（不含分隔板/层板）"),
        ("特征", "隔间内多件商品像素汇总的颜色构成"),
        ("正确", "隔间主导 SKU = 该隔间期望 SKU"),
        ("错放", "整堆是另一种已注册 SKU"),
        ("缺货 / 待复核", "空隔间，或置信度不足/混放"),
        ("数量", "图为示意，多件叠放不表示精确件数"),
    ]
    for k, v in rules:
        d.text((px0 + 24, y), k, font=F(15, True), fill="#2E5B3F")
        d.text((px0 + 126, y), v, font=F(15), fill="#3B362D")
        y += 31
    y += 6
    d.line([(px0 + 24, y), (px1 - 24, y)], fill="#E6DBC6", width=2); y += 16
    d.text((px0 + 24, y), "本图陈列（12 个隔间）", font=F(20, True), fill="#1E2B22"); y += 32
    for row in PLAN["rows"]:
        txt = row["row"] + "：" + " ｜ ".join(c["id"].split("-")[1] + " " + SHORT[c["sku"]] for c in row["compartments"])
        d.text((px0 + 24, y), txt, font=F(14), fill="#3B362D"); y += 26
    d.text((px0 + 24, y + 4), "机读：config/planogram_bins.json", font=F(13), fill="#8A8172")

    os.makedirs("outputs", exist_ok=True)
    img.save("outputs/shelf_plan_bins.png")
    print("saved outputs/shelf_plan_bins.png", img.size)


if __name__ == "__main__":
    main()
