#!/usr/bin/env python3
"""Vykreslí ikonu a obrázky LiveArea do installer/sce_sys. Potřebuje pillow a numpy.

    python3 installer/art.py [náhled.png]

Vita chce PNG s paletou (8 bitů): ikona 128x128, pozadí 840x500, tlačítko spuštění 280x158.
flag.rgba je vlajka do záhlaví aplikace, 75x50 pixelů po 4 bajtech RGBA. PNG to není schválně:
vita2d_load_PNG_file na konzoli spadlo (chyba v libpng a pak neplatné free v úklidu vita2d).
Tlačítko leží uprostřed pozadí a nahoře uprostřed (do výšky asi 65) systém kreslí ikony hledání
a aktualizace, text proto patří jen dolů. Dolní část tlačítka (od výšky asi 120) kryje nápis Spustit.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sce_sys")
FONTS = os.environ.get("FONTS", "C:/Windows/Fonts")
WHITE, RED, BLUE = (np.array(c, float) for c in ((244, 246, 250), (208, 22, 30), (17, 69, 126)))
S = 3  # převzorkování kvůli hladkým hranám


def wave_flag(w, h, amp=0.05, waves=1.6, tip=0.5, dark=0.0):
    """Vlajka přes celou plochu, zvlněná a stínovaná podle sklonu látky."""
    y, x = np.mgrid[0:h * S, 0:w * S].astype(float)
    x, y = x / (w * S), y / (h * S)
    phase = 2 * np.pi * waves * (x + 0.22 * y) - 0.6
    v = y + amp * np.sin(phase) * (0.35 + 0.65 * x)
    u = x + 0.012 * np.cos(phase)
    img = np.where((v < 0.5)[..., None], WHITE, RED)
    img = np.where((u < tip * (1 - np.abs(2 * v - 1)))[..., None], BLUE, img)
    light = 0.86 + 0.17 * np.cos(phase) + 0.05 * np.cos(2.3 * phase + 1)
    img = img * light[..., None] * (1 - dark)
    return Image.fromarray(np.clip(img, 0, 255).astype("uint8")).resize((w, h), Image.LANCZOS)


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def shade(img, mask, color=(9, 18, 34)):
    """Ztmaví obrázek podle masky 0..1."""
    m = Image.fromarray((np.clip(mask, 0, 1) * 255).astype("uint8"))
    return Image.composite(Image.new("RGB", img.size, color), img, m)


def label(img, xy, text, fnt, fill="white", blur=5):
    shadow = Image.new("L", img.size, 0)
    ImageDraw.Draw(shadow).text((xy[0], xy[1] + 2), text, font=fnt, fill=230, anchor="mm")
    img = Image.composite(Image.new("RGB", img.size, (4, 10, 22)), img, shadow.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(img).text(xy, text, font=fnt, fill=fill, anchor="mm")
    return img


def background():
    w, h = 840, 500
    img = wave_flag(w, h, amp=0.06, dark=0.12)
    y = np.repeat((np.arange(h) / h)[:, None], w, 1)
    # tmavý pruh nahoře a dole, plynule do vlajky
    top, bottom = np.clip(1 - y / 0.42, 0, 1), np.clip((y - 0.5) / 0.3, 0, 1)
    img = shade(img, 0.6 * top ** 2 * (3 - 2 * top) + 0.93 * bottom ** 2 * (3 - 2 * bottom))
    img = label(img, (w // 2, 366), "Čeština pro PS Vita", font("segoeuib.ttf", 50))
    img = label(img, (w // 2, 418), "Český překlad systému a vestavěných aplikací",
                font("segoeui.ttf", 25), (214, 224, 240))
    return label(img, (w // 2, 464), "Vytvořil radimovo_tajemno", font("seguisb.ttf", 22), (150, 190, 235))


def gate():
    w, h = 280, 158
    y, x = np.mgrid[0:h, 0:w].astype(float)
    glow = np.exp(-(((x - w / 2) / 150) ** 2 + ((y - 50) / 90) ** 2))[..., None]
    img = Image.fromarray((np.array([12., 30, 58]) * (1 - glow) + np.array([34., 92, 160]) * glow).astype("uint8"))
    small, corner = wave_flag(132, 88, amp=0.045, waves=1.2), Image.new("L", (132 * 4, 88 * 4), 0)
    ImageDraw.Draw(corner).rounded_rectangle((0, 0, 527, 351), 36, fill=255)
    corner = corner.resize((132, 88), Image.LANCZOS)
    shadow = Image.new("L", (w, h), 0)
    shadow.paste(corner, (74, 24))
    img = Image.composite(Image.new("RGB", (w, h), (4, 12, 26)), img, shadow.filter(ImageFilter.GaussianBlur(6)))
    img.paste(small, (74, 20), corner)
    ImageDraw.Draw(img).rectangle((0, 0, w - 1, h - 1), outline=(120, 160, 205))
    return img


def flag():
    w, h = 75, 50
    mask = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), 24, fill=255)
    img = wave_flag(w, h, amp=0.045, waves=1.2)
    border = Image.new("L", mask.size, 0)  # modrý klín by jinak splynul se záhlavím
    ImageDraw.Draw(border).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), 24, outline=255, width=7)
    img = Image.composite(Image.new("RGB", (w, h), (225, 233, 245)), img, border.resize((w, h), Image.LANCZOS))
    img.putalpha(mask.resize((w, h), Image.LANCZOS))
    return img


def icon():
    img = wave_flag(128, 128, amp=0.05, waves=1.1, tip=0.52)
    y, x = np.mgrid[0:128, 0:128].astype(float)
    r = np.hypot(x - 63.5, y - 63.5) / 64  # systém ikonu ořízne do kruhu
    return shade(img, 0.45 * np.clip((r - 0.78) / 0.22, 0, 1) ** 1.5)


def main():
    images = {"icon0.png": icon(), "livearea/contents/bg.png": background(), "livearea/contents/startup.png": gate()}
    for name, img in images.items():
        img.quantize(256, Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG).save(os.path.join(OUT, name), optimize=True)
    with open(os.path.join(OUT, "..", "flag.rgba"), "wb") as f:
        f.write(flag().tobytes())
    if len(sys.argv) > 1:
        a, b, c = (Image.open(os.path.join(OUT, n)).convert("RGB") for n in images)
        view = Image.new("RGB", (1010, 520), (40, 40, 40))
        view.paste(b, (10, 10))
        view.paste(c, (10 + 280, 10 + 171))
        mask = Image.new("L", (128, 128), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, 127, 127), fill=255)
        view.paste(a, (866, 180), mask)
        view.save(sys.argv[1])


if __name__ == "__main__":
    main()
