# -*- coding: utf-8 -*-
"""
在无图标的纯文本仓库里重新生成 icon.ico（CI 打包前运行，需要 Pillow）。
用法: python tools/make_icon.py [输出路径，默认 icon.ico]
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

S = 512
img = Image.new('RGBA', (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle([16, 16, S - 16, S - 16], radius=96, fill=(20, 24, 33, 255),
                    outline=(246, 167, 35, 255), width=18)
d.ellipse([96, 96, S - 96, S - 96], outline=(246, 167, 35, 255), width=14)

font = None
for name in ('arialbd.ttf', 'arial.ttf', 'DejaVuSans-Bold.ttf', 'msyhbd.ttc'):
    for base in (r'C:\Windows\Fonts', '/usr/share/fonts/truetype/dejavu', '/usr/share/fonts'):
        p = os.path.join(base, name)
        if os.path.exists(p):
            try:
                font = ImageFont.truetype(p, 190)
                break
            except Exception:
                font = None
    if font:
        break
if font is None:
    font = ImageFont.load_default()

txt = 'IX'
bb = d.textbbox((0, 0), txt, font=font)
w, h = bb[2] - bb[0], bb[3] - bb[1]
d.text(((S - w) / 2 - bb[0], (S - h) / 2 - bb[1] - 6), txt, font=font, fill=(246, 167, 35, 255))

out = sys.argv[1] if len(sys.argv) > 1 else 'icon.ico'
img.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print('icon written:', out)
