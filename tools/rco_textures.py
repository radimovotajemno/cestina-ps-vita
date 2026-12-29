"""Výměna obrázků GIM v RCO souboru (popisky kláves v vsh/shell/ime_plugin.rco).

GIM, který umíme přečíst i sestavit: 8 bitů na pixel s paletou RGBA, bez přeskládání (order 0), jedna úroveň.
Data se v RCO přidávají na konec tabulky souborů, původní zůstávají na místě.
"""
import base64
import json
import struct
import zlib

import cxml
from rco_inject import align16, set_attr, set_table


def textures(rco):
    """{id: (element, rozbalený GIM)}"""
    out = {}
    for _, e in rco.walk():
        if e["name"] == "texture":
            data = rco.attr(e, "src")
            out[rco.attr(e, "id")] = e, zlib.decompress(data) if rco.attr(e, "compress") == "on" else data
    return out


def parse(gim):
    """(šířka, výška, indexy po řádcích, paleta jako 4bajtové položky, offset obrazu, offset palety)"""
    if gim[:12] != b"MIG.00.1PSP\0":
        raise ValueError("není GIM")
    image = 0x30   # bloky 2 (0x10) a 3 (0x20) jsou jen obaly
    kind, _, size, nxt, head = struct.unpack_from("<HHIII", gim, image)
    fmt, order, w, h, bpp, align = struct.unpack_from("<6H", gim, image + head + 4)
    pixels, end = struct.unpack_from("<2I", gim, image + head + 0x1C)
    if (kind, fmt, order, bpp, align) != (4, 5, 0, 8, 16) or end - pixels != align16(w) * h:
        raise ValueError("nepodporovaný GIM %r" % ((kind, fmt, order, bpp, align, w, h),))
    palette = image + nxt
    pkind, _, _, _, phead = struct.unpack_from("<HHIII", gim, palette)
    pfmt, _, count = struct.unpack_from("<3H", gim, palette + phead + 4)
    ppix, = struct.unpack_from("<I", gim, palette + phead + 0x1C)
    if (pkind, pfmt) != (5, 3):
        raise ValueError("nepodporovaná paleta %r" % ((pkind, pfmt),))
    start = image + head + pixels
    rows = [gim[start + y * align16(w):start + y * align16(w) + w] for y in range(h)]
    pstart = palette + phead + ppix
    return w, h, rows, [gim[pstart + i * 4:pstart + i * 4 + 4] for i in range(count)], image, palette


def build(w, h, pixels, palette):
    """Celý GIM: pixels jsou indexy po řádcích (w * h bajtů), palette 256 * 4 bajty RGBA."""
    assert len(pixels) == w * h and len(palette) == 1024

    def block(level, fmt, w, h, bpp, align, data):
        head = struct.pack("<2H8H2H5I4H4I", 0x30, 0, fmt, 0, w, h, bpp, align, 1, 2, 0, 0,
                           0x30, 0x40, 0x40 + len(data), 0, 0x00010000 | level, 3, 1, 0x40, 0, 0, 0, 0, 0)
        return head[:0x40] + data
    image = block(1, 5, w, h, 8, 16, b"".join(pixels[y * w:y * w + w].ljust(align16(w), b"\0") for y in range(h)))
    colors = block(2, 3, 256, 1, 32, 16, palette)
    body = b"".join(struct.pack("<HHIII", kind, 0, len(d) + 16, len(d) + 16, 16) + d for kind, d in ((4, image), (5, colors)))
    return (b"MIG.00.1PSP\0\0\0\0\0" + struct.pack("<HHIII", 2, 0, len(body) + 32, 16, 16)
            + struct.pack("<HHIII", 3, 0, len(body) + 16, 16, 16) + body)


def labels(path):
    """Popisky z translations/klavesnice.json: [(id, otisk, velikost GIM, zabalený GIM)]"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    palette = b"".join(bytes((255, 255, 255, a)) for a in range(256))
    out = []
    for r in data["obrazky"]:
        gim = build(r["sirka"], r["vyska"], zlib.decompress(base64.b64decode(r["alfa"])), palette)
        out.append((r["id"], int(r["otisk"], 16), len(gim), zlib.compress(gim, 9)))
    return data["file"], out


def replace(buf, fresh):
    """Vrátí RCO s vyměněnými obrázky {id: (velikost, zabalený GIM)}."""
    rco = cxml.Cxml(buf)
    found = textures(rco)
    file_off, file_size = rco.tables["file"]
    if file_off + file_size != len(buf):
        raise ValueError("tabulka file není na konci souboru")
    out = bytearray(buf)
    for tid, (size, packed) in fresh.items():
        start = align16(file_size)
        out += bytes(start - file_size) + packed
        set_attr(out, rco, found[tid][0], "src", start, len(packed))
        set_attr(out, rco, found[tid][0], "origsize", size)
        file_size = start + len(packed)
    set_table(out, "file", file_off, file_size)
    return bytes(out)
