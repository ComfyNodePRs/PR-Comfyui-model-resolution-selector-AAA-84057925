"""Generate icon.png (400x400) and banner.png (21:9) for the ComfyUI Registry.

Run with a Python that has Pillow, e.g.:
    X:\\ComfyUI-aki-v3\\python\\python.exe tools/make_assets.py
"""

from __future__ import annotations

import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BG_TOP = (27, 30, 38)
BG_BOTTOM = (13, 15, 20)
FRAME_WIDE = (127, 209, 255)
FRAME_SQUARE = (255, 255, 255)
FRAME_TALL = (255, 207, 102)
MUTED = (138, 148, 166)
DIM = (110, 120, 140)
TEXT = (238, 242, 248)

FONT_BOLD = r"C:\Windows\Fonts\arialbd.ttf"
FONT_REG = r"C:\Windows\Fonts\arial.ttf"


def gradient(size, top, bottom):
    w, h = size
    img = Image.new("RGB", (1, h))
    px = img.load()
    for y in range(h):
        t = y / max(h - 1, 1)
        px[0, y] = tuple(round(a + (b - a) * t) for a, b in zip(top, bottom))
    return img.resize((w, h), Image.BILINEAR)


def frames(draw, cx, cy, unit, width, gap, ladder=0.0):
    """Draw 16:9, 1:1 and 9:16 outlines side by side, centred on (cx, cy).

    ``ladder`` > 0 draws descending size bars under each frame (1 unit = px).
    """
    wide = (round(unit * 1.35), round(unit * 0.76))
    square = (round(unit * 0.86), round(unit * 0.86))
    tall = (round(unit * 0.6), round(unit * 1.06))

    total = wide[0] + gap + square[0] + gap + tall[0]
    x = cx - total / 2
    for (w, h), colour in ((wide, FRAME_WIDE), (square, FRAME_SQUARE), (tall, FRAME_TALL)):
        y = cy - h / 2
        draw.rounded_rectangle(
            [x, y, x + w, y + h], radius=max(3, round(unit * 0.06)), outline=colour, width=width
        )
        if ladder:
            thick = max(3, round(unit * 0.075))
            base_y = y + h + round(unit * 0.16)
            for i in range(3):
                tw = w * (0.30 + 0.16 * i)
                ty = base_y + i * (thick + max(3, round(unit * 0.08)))
                draw.rounded_rectangle(
                    [x + (w - tw) / 2, ty, x + (w + tw) / 2, ty + thick], radius=thick / 2, fill=colour
                )
        x += w + gap


def make_icon(path, size=400):
    bg = gradient((size, size), BG_TOP, BG_BOTTOM).convert("RGBA")
    inner = Image.new("L", (size, size), 0)
    ImageDraw.Draw(inner).rounded_rectangle([0, 0, size - 1, size - 1], radius=size // 5, fill=255)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    img.paste(bg, (0, 0), inner)

    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([2, 2, size - 3, size - 3], radius=size // 5, outline=(70, 78, 96, 255), width=3)
    frames(draw, size / 2, size * 0.44, size * 0.285, width=max(4, size // 60), gap=size * 0.055, ladder=1.0)
    img.save(path, optimize=True)
    return path


def make_banner(path, size=(1260, 540)):
    w, h = size
    img = gradient(size, (24, 27, 35), (10, 12, 16)).convert("RGBA")
    draw = ImageDraw.Draw(img)
    frames(draw, w * 0.20, h * 0.46, h * 0.20, width=6, gap=h * 0.045)

    bold = ImageFont.truetype(FONT_BOLD, 60)
    reg = ImageFont.truetype(FONT_REG, 27)
    small = ImageFont.truetype(FONT_REG, 23)

    x = w * 0.39
    draw.text((x, h * 0.26), "Model Resolution", font=bold, fill=TEXT)
    draw.text((x, h * 0.26 + 66), "Selector", font=bold, fill=FRAME_WIDE)
    draw.text((x, h * 0.60), "aspect ratio  \u2192  model family  \u2192  resolution", font=reg, fill=MUTED)
    draw.text(
        (x, h * 0.70),
        "436 sizes, each traced to an official bucket or model budget",
        font=reg,
        fill=MUTED,
    )
    draw.text(
        (x, h * 0.82),
        "SD1.5 \u00b7 SDXL \u00b7 Qwen-Image \u00b7 Krea-2 \u00b7 FLUX.2 \u00b7 FLUX.3 \u00b7 MOSS",
        font=small,
        fill=DIM,
    )
    img.convert("RGB").save(path, optimize=True)
    return path


if __name__ == "__main__":
    icon = make_icon(os.path.join(ROOT, "icon.png"))
    banner = make_banner(os.path.join(ROOT, "banner.png"))
    for p in (icon, banner):
        with Image.open(p) as im:
            print(f"{os.path.basename(p)}: {im.size[0]}x{im.size[1]} {im.mode} {os.path.getsize(p)} bytes")
