# -*- coding: utf-8 -*-
"""生成应用图标（icon.icns / icon.ico / icon.png）。

    python build/make_icons.py

来源：Microsoft Rewards 官网 rewards-icon-96.png。
使用本地 assets/rewards-logo.png，构建时无需联网，两个平台使用同一图标。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.abspath(os.path.join(HERE, '..', 'assets'))
SIZE = 1024
BLUE_TOP = (47, 111, 237)
BLUE_BOTTOM = (24, 68, 168)
WHITE = (255, 255, 255)


def _rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new('L', (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def _font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        '/System/Library/Fonts/SFNSRounded.ttf',
        '/System/Library/Fonts/SFNS.ttf',
        '/System/Library/Fonts/Helvetica.ttc',
        'C:/Windows/Fonts/segoeuib.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def build_base() -> Image.Image:
    """从随工程保存的 Microsoft Rewards 官网图标生成各平台资源。"""
    source = os.path.join(ASSETS, 'rewards-logo.png')
    with Image.open(source) as image:
        return image.convert('RGBA').resize((SIZE, SIZE), Image.LANCZOS)


def write_icns(base: Image.Image) -> str:
    iconset = os.path.join(ASSETS, 'icon.iconset')
    shutil.rmtree(iconset, ignore_errors=True)
    os.makedirs(iconset, exist_ok=True)

    specs = [
        (16, 'icon_16x16.png'), (32, 'icon_16x16@2x.png'),
        (32, 'icon_32x32.png'), (64, 'icon_32x32@2x.png'),
        (128, 'icon_128x128.png'), (256, 'icon_128x128@2x.png'),
        (256, 'icon_256x256.png'), (512, 'icon_256x256@2x.png'),
        (512, 'icon_512x512.png'), (1024, 'icon_512x512@2x.png'),
    ]
    for size, name in specs:
        base.resize((size, size), Image.LANCZOS).save(os.path.join(iconset, name))

    out = os.path.join(ASSETS, 'icon.icns')
    if sys.platform == 'darwin' and shutil.which('iconutil'):
        subprocess.run(['iconutil', '-c', 'icns', iconset, '-o', out], check=True)
        shutil.rmtree(iconset, ignore_errors=True)
        return out

    # 非 mac 平台：退化成 PNG，PyInstaller 在 Windows 上不用 icns
    base.resize((256, 256), Image.LANCZOS).save(out.replace('.icns', '_fallback.png'))
    return ''


def write_ico(base: Image.Image) -> str:
    out = os.path.join(ASSETS, 'icon.ico')
    base.save(out, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    return out


def main() -> int:
    os.makedirs(ASSETS, exist_ok=True)
    base = build_base()
    png = os.path.join(ASSETS, 'icon.png')
    base.save(png)
    icns = write_icns(base)
    ico = write_ico(base)
    print('PNG :', png)
    print('ICNS:', icns or '(跳过，非 macOS)')
    print('ICO :', ico)
    return 0


if __name__ == '__main__':
    sys.exit(main())
