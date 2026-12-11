# -*- coding: utf-8 -*-
"""生成 LoopCut 应用图标（无边框赛博音乐风格）。

用法:  python res/make_icon.py            # 写出 res/app.ico 与 res/icon_preview.png
视觉语言与 app.py 保持一致：
  底色 BG #07080E / PANEL #0D1018，霓虹 CYAN #25E8FF、MAGENTA #FF2D95、VIOLET #8A5CFF
  主体 = 旋转循环环（带箭头）+ 环内频谱条（中间洋红主柱）
小尺寸（16/24）自动改用加粗环 + 3 根频谱条，保证任务栏/标题栏可辨识。
"""
import math
import os

from PIL import Image, ImageDraw, ImageFilter

CYAN = (0x25, 0xE8, 0xFF)
MAGENTA = (0xFF, 0x2D, 0x95)
VIOLET = (0x8A, 0x5C, 0xFF)
BG_TOP = (0x10, 0x14, 0x22)
BG_BOT = (0x05, 0x06, 0x0B)
EDGE = (0x2C, 0x36, 0x50)

SIZES = [16, 24, 32, 48, 64, 128, 256]


def _lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _tile(S, small):
    """圆角底板：纵向渐变 + 中心微亮 + 霓虹描边。"""
    tile = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    px = grad.load()
    for y in range(S):
        c = _lerp(BG_TOP, BG_BOT, y / max(S - 1, 1))
        for x in range(S):
            px[x, y] = c + (255,)
    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)
    pad = 0 if not small else 0
    rad = int(S * (0.22 if not small else 0.20))
    md.rounded_rectangle([pad, pad, S - 1 - pad, S - 1 - pad], radius=rad, fill=255)
    tile.paste(grad, (0, 0), mask)

    # 中心径向提亮，营造霓虹环境光
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    r = S * 0.34
    gd.ellipse([S / 2 - r, S / 2 - r, S / 2 + r, S / 2 + r], fill=(0x1B, 0x24, 0x40, 150))
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.10))
    tile.alpha_composite(Image.composite(glow, Image.new("RGBA", (S, S), (0, 0, 0, 0)), mask))

    # 描边：小尺寸用纯暗线，大尺寸用青→紫渐变细边
    stroke = max(1, int(round(S * (0.012 if not small else 0.0625))))
    if small:
        d = ImageDraw.Draw(tile)
        d.rounded_rectangle([stroke // 2, stroke // 2, S - 1 - stroke // 2, S - 1 - stroke // 2],
                            radius=rad, outline=EDGE + (255,), width=stroke)
    else:
        line = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ld = ImageDraw.Draw(line)
        steps = 96
        for i in range(steps):
            t0 = i / steps
            t1 = (i + 1) / steps
            col = _lerp(CYAN, VIOLET, (t0 + t1) / 2) if (t0 + t1) / 2 < 0.5 else _lerp(VIOLET, MAGENTA, (t0 + t1) / 2 - 0.5)
            y0, y1 = int(t0 * S), int(t1 * S) + 1
            ld.rectangle([0, y0, S, y1], fill=col + (170,))
        edge_mask = Image.new("L", (S, S), 0)
        em = ImageDraw.Draw(edge_mask)
        em.rounded_rectangle([stroke // 2, stroke // 2, S - 1 - stroke // 2, S - 1 - stroke // 2],
                             radius=rad, outline=255, width=stroke)
        tile.alpha_composite(Image.composite(line, Image.new("RGBA", (S, S), (0, 0, 0, 0)), edge_mask))
    return tile


def _ring(S, small):
    """循环环：250° 圆弧 + 端点箭头。"""
    cx = cy = S / 2.0
    r = S * (0.32 if small else 0.305)
    w = S * (0.115 if small else 0.082)
    start, extent = 20, 250          # 缺口在右上，箭头在 12 点方向顺时针
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.arc([cx - r, cy - r, cx + r, cy + r], start, start + extent, fill=CYAN + (255,), width=int(round(w)))
    for ang in (start, start + extent):       # 圆头端点
        a = math.radians(ang)
        ex, ey = cx + r * math.cos(a), cy + r * math.sin(a)
        d.ellipse([ex - w / 2, ey - w / 2, ex + w / 2, ey + w / 2], fill=CYAN + (255,))
    # 箭头（沿切线方向）
    a = math.radians(start + extent)
    px_, py_ = cx + r * math.cos(a), cy + r * math.sin(a)
    tx, ty = -math.sin(a), math.cos(a)       # 顺时针切线
    nx, ny = math.cos(a), math.sin(a)        # 径向
    L = w * (1.25 if small else 1.45)
    HW = w * (0.92 if small else 0.98)
    tip = (px_ + tx * L, py_ + ty * L)
    b1 = (px_ + nx * HW, py_ + ny * HW)
    b2 = (px_ - nx * HW, py_ - ny * HW)
    d.polygon([tip, b1, b2], fill=CYAN + (255,))
    return layer


def _bars(S, small, size=256):
    """环内频谱条：16/24 用单根洋红主柱，32 用 3 根，>=48 用 5 根。"""
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx = cy = S / 2.0
    if size <= 24:
        n, bw, gap = 1, S * 0.17, 0.0
        heights = [0.40]
        colors = [MAGENTA]
    elif size <= 32:
        n, bw, gap = 3, S * 0.085, S * 0.050
        heights = [0.22, 0.38, 0.25]
        colors = [CYAN, MAGENTA, CYAN]
    else:
        n, bw, gap = 5, S * 0.046, S * 0.030
        heights = [0.15, 0.26, 0.37, 0.23, 0.14]
        colors = [CYAN, VIOLET, MAGENTA, VIOLET, CYAN]
    total = n * bw + (n - 1) * gap
    x0 = cx - total / 2.0
    for i in range(n):
        x = x0 + i * (bw + gap)
        h = heights[i] * S
        d.rounded_rectangle([x, cy - h / 2, x + bw, cy + h / 2],
                            radius=bw / 2, fill=colors[i] + (255,))
    return layer


def render(size, base=1024):
    small = size <= 24
    S = max(base, size * 8)
    img = _tile(S, small)

    ring = _ring(S, small)
    bars = _bars(S, small, size)

    if not small:
        # 外发光：环与频谱各自模糊后叠加
        g1 = ring.filter(ImageFilter.GaussianBlur(S * 0.045))
        g2 = bars.filter(ImageFilter.GaussianBlur(S * 0.035))
        for g, alpha in ((g1, 0.55), (g2, 0.45)):
            a = g.getchannel("A").point(lambda v, k=alpha: int(v * k))
            g.putalpha(a)
            img.alpha_composite(g)

    img.alpha_composite(ring)
    img.alpha_composite(bars)
    return img.resize((size, size), Image.LANCZOS)


def _dib(img):
    """RGBA -> ICO 用的 32bpp BMP DIB（BITMAPINFOHEADER + BGRA + AND 掩码）。"""
    import struct
    w, h = img.size
    px = img.load()
    hdr = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, w * h * 4, 0, 0, 0, 0)
    body = bytearray()
    for y in range(h - 1, -1, -1):           # DIB 自下而上
        for x in range(w):
            r, g, b, a = px[x, y]
            body += bytes((b, g, r, a))
    mask_row = ((w + 31) // 32) * 4
    mask = bytearray()
    for y in range(h - 1, -1, -1):
        bits = bytearray(mask_row)
        for x in range(w):
            if px[x, y][3] == 0:
                bits[x // 8] |= 0x80 >> (x % 8)
        mask += bits
    return hdr + bytes(body) + bytes(mask)


def _write_ico(path, imgs):
    """手写 ICO 容器：每个尺寸独立一张图（256 用 PNG，其余用 BMP DIB）。"""
    import io
    import struct
    entries, blobs, offset = [], [], 6 + 16 * len(imgs)
    for im in imgs:
        w, h = im.size
        if w >= 256:
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            data = buf.getvalue()
        else:
            data = _dib(im)
        entries.append(struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(data), offset))
        blobs.append(data)
        offset += len(data)
    with open(path, "wb") as f:
        f.write(struct.pack("<HHH", 0, 1, len(imgs)))
        for e in entries:
            f.write(e)
        for b in blobs:
            f.write(b)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    imgs = [render(s) for s in SIZES]
    _write_ico(os.path.join(here, "app.ico"), imgs)

    # 预览图：上排 120px 放大（深/浅底），下排真实像素（NEAREST 放大便于检查）
    cell, pad = 152, 26
    W = pad * 2 + cell * len(SIZES)
    H = pad + 120 + 24 + 96 + pad
    sheet = Image.new("RGBA", (W, H * 2), (0x07, 0x08, 0x0E, 255))
    d = ImageDraw.Draw(sheet)
    d.rectangle([0, H, W, H * 2], fill=(0xF2, 0xF4, 0xF8, 255))
    for oy in (0, H):
        for i, (sz, im) in enumerate(zip(SIZES, imgs)):
            cx = pad + i * cell + cell // 2
            sheet.alpha_composite(im.resize((120, 120), Image.LANCZOS), (cx - 60, oy + pad))
            k = max(1, 96 // sz)
            px = im if k == 1 and sz <= 96 else im.resize((sz * k, sz * k), Image.NEAREST)
            if px.width > 96:
                px = im.resize((96, 96), Image.LANCZOS)
            sheet.alpha_composite(px, (cx - px.width // 2, oy + pad + 120 + 24))
            d.text((cx - 12, oy + pad + 120 + 24 + px.height + 6),
                   "%dpx" % sz, fill=(0x8A, 0x93, 0xA8, 255))
    sheet.convert("RGB").save(os.path.join(here, "icon_preview.png"))
    print("wrote app.ico", SIZES)


if __name__ == "__main__":
    main()
