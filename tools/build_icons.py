"""生成两个应用加到手机主屏幕时用的图标。

越南语起步：绿底白字「越」，放在 icons/；Tiếng Trung đi làm：蓝底白字「中」，放在 tieng-trung/icons/。
底色铺满整张图、字放在中间六成以内：苹果会自己切圆角，安卓会切成圆形或别的形状（maskable），字都不会被切掉。
颜色和两个应用的主色一致。改了颜色或字以后重新运行：python3 tools/build_icons.py（需要 Pillow 和 Noto Sans CJK 字体）。
"""
import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"   # 第 3 个字形（index=2）是简体中文
APPS = [("icons", "vi", "#0d6b57", "越"), ("tieng-trung/icons", "zh", "#2a4a9c", "中")]
SIZES = [180, 192, 512]

def icon(size, bg, glyph):
    big = size * 4   # 先画大图再缩小，边缘更平滑
    im = Image.new("RGB", (big, big), bg)
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT, int(big * 0.52), index=2)
    l, t, r, b = d.textbbox((0, 0), glyph, font=f)
    d.text(((big - (r - l)) / 2 - l, (big - (b - t)) / 2 - t), glyph, font=f, fill="#ffffff")
    return im.resize((size, size), Image.LANCZOS)

for folder, key, bg, glyph in APPS:
    out = os.path.join(ROOT, folder)
    os.makedirs(out, exist_ok=True)
    for s in SIZES:
        p = os.path.join(out, f"{key}-{s}.png")
        icon(s, bg, glyph).save(p, optimize=True)
        print(p, os.path.getsize(p), "bytes")
