#!/usr/bin/env python3
"""Vypíše názvy aplikací z param.sfo (pole TITLE*, STITLE*) včetně délek a limitů.

    python3 tools/sfo_titles.py <složka nebo soubor param.sfo> [číslo jazyka, výchozí 18]

Jazyk 18 = English (United Kingdom), tedy slot, který nahrazujeme. Hodnota se čte
do prvního NUL v rámci maximální délky pole, protože pole "len" nemusí sedět
(Vitohlyad ho při úpravě neaktualizoval).
"""
import os
import struct
import sys


def fields(path):
    with open(path, "rb") as f:
        buf = f.read()
    magic, _, key_off, data_off, count = struct.unpack_from("<4sIIII", buf, 0)
    if magic != b"\0PSF":
        raise ValueError("není param.sfo: %s" % path)
    out = {}
    for i in range(count):
        k_off, fmt, length, max_len, d_off = struct.unpack_from("<HHIII", buf, 20 + i * 16)
        key = buf[key_off + k_off: buf.index(b"\0", key_off + k_off)].decode()
        if fmt == 0x204:  # UTF-8 řetězec
            raw = buf[data_off + d_off: data_off + d_off + max_len]
            out[key] = (raw.split(b"\0")[0].decode("utf-8", "replace"), length, max_len)
    return out


def main(target, lang):
    paths = [target] if os.path.isfile(target) else sorted(
        os.path.join(d, n) for d, _, names in os.walk(target) for n in names if n == "param.sfo")
    keys = ("TITLE", "TITLE_%02d" % lang, "STITLE_%02d" % lang)
    for path in paths:
        f = fields(path)
        print(path)
        for key in keys:
            if key in f:
                text, length, max_len = f[key]
                used = len(text.encode("utf-8")) + 1
                note = "" if used == length else "  (pole len=%d nesedí)" % length
                print("   %-10s %3d/%3d B  %s%s" % (key, used, max_len, text, note))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 18)
