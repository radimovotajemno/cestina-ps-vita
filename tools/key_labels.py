#!/usr/bin/env python3
"""Nakreslí české popisky kláves do translations/klavesnice.json. Potřebuje pillow.

    python3 tools/key_labels.py <složka s originály> [náhled.png]

Popisky na klávesnici jsou obrázky ve vsh/shell/ime_plugin.rco (docs/format-rco.md). Mění se
anglické a německé (QWERTZ), ostatní jazyky zůstávají. "otisk" je FNV-1a původního uloženého
obrázku, podle něj instalátor pozná, co má vyměnit. "alfa" je krytí bílých pixelů po řádcích.
"""
import base64
import json
import os
import sys
import zlib

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cxml  # noqa: E402
import rco_textures  # noqa: E402
from appdb_titles import fnv1a_bytes  # noqa: E402

FILE = "vsh/shell/ime_plugin.rco"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "translations", "klavesnice.json")
FONT = os.path.join(os.environ.get("FONTS", "C:/Windows/Fonts"), "seguisb.ttf")
# (id anglického obrázku, id německého, text, velikost písma, výška obrázku)
LABELS = (("b8c4be95", "d37bb3b4", "Mezerník", 28, 34),
          ("6a368d7b", "99b15bd4", "Přejít", 24, 32),
          ("e339da03", "b155e19a", "Nový řádek", 20, 28),
          ("bef19601", "a566aa57", "Hledat", 21, 28),
          ("96fda07d", "4c685b35", "Odeslat", 21, 28))


def draw(text, size, height):
    font = ImageFont.truetype(FONT, size)
    top = -font.getbbox("H", anchor="ls")[1]           # výška velkých písmen, ty budou uprostřed
    img = Image.new("L", (round(font.getlength(text)) + 4, height), 0)
    ImageDraw.Draw(img).text((2, (height + top + 1) // 2), text, font=font, fill=255, anchor="ls")
    return img


def main(originals, preview=None):
    rco = cxml.load(os.path.join(originals, FILE))
    found = rco_textures.textures(rco)
    rows, images = [], []
    for en, de, text, size, height in LABELS:
        img = draw(text, size, height)
        images.append(img)
        for tid in (en, de):
            rows.append({"id": tid, "otisk": "%08x" % fnv1a_bytes(rco.attr(found[tid][0], "src")), "cs": text,
                         "sirka": img.width, "vyska": img.height,
                         "alfa": base64.b64encode(zlib.compress(img.tobytes(), 9)).decode()})
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"file": FILE, "obrazky": rows}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    if preview:
        view = Image.new("RGB", (640, 60), (75, 140, 20))
        x = 10
        for img in images:
            view.paste((255, 255, 255), (x, 10), img)
            x += img.width + 20
        view.save(preview)
    print("popisky: %d obrázků" % len(rows))


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    main(*sys.argv[1:])
