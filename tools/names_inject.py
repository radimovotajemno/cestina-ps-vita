#!/usr/bin/env python3
"""Zapíše české názvy aplikací do param.sfo a texty do LiveArea šablon template.xml.

    python3 tools/names_inject.py <složka s originály> <JSON s názvy> <výstupní složka>

V param.sfo mění jen pole TITLE_18 a STITLE_18 (hodnotu a její délku), v template.xml
jen texty <str> uvnitř položek <liveitem> s <lang>en-gb</lang>. Po zápisu sám ověří,
že se nic jiného nezměnilo. Šablony bez položky en-gb a param.sfo bez pole TITLE_18
se přeskočí.
"""
import glob
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from appdb_titles import fnv1a_bytes  # noqa: E402

KEYS = ("TITLE_18", "STITLE_18")
ITEM = re.compile(rb"<liveitem>.*?</liveitem>", re.S)
LANG = re.compile(rb"<lang>\s*en-gb\s*</lang>")
STR = re.compile(rb"(<str\b[^>]*>)(.*?)(</str>)", re.S)


def sfo_entries(buf):
    magic, _, key_off, data_off, count = struct.unpack_from("<4sIIII", buf, 0)
    if magic != b"\0PSF":
        raise ValueError("není param.sfo")
    for i in range(count):
        pos = 20 + i * 16
        k_off, _, _, max_len, d_off = struct.unpack_from("<HHIII", buf, pos)
        start = key_off + k_off
        yield bytes(buf[start:buf.index(b"\0", start)]).decode(), pos, data_off + d_off, max_len


def inject_sfo(original, names):
    out = bytearray(original)
    allowed = set()
    done = 0
    for key, pos, start, max_len in sfo_entries(original):
        if key not in KEYS or key not in names:
            continue
        data = names[key].encode("utf-8") + b"\0"
        if len(data) > max_len:
            raise ValueError("%s: %r má %d bajtů, limit je %d" % (key, names[key], len(data), max_len))
        out[start:start + max_len] = data.ljust(max_len, b"\0")
        struct.pack_into("<I", out, pos + 4, len(data))
        allowed |= set(range(start, start + max_len)) | set(range(pos + 4, pos + 8))
        done += 1
    assert len(out) == len(original)
    assert all(i in allowed for i in range(len(out)) if out[i] != original[i])
    return bytes(out), done


def inject_template(original, texts):
    done = 0

    def replace_str(match):
        nonlocal done
        text = match.group(2).decode("utf-8")
        cs = texts.get(text) or texts.get("%08x" % fnv1a_bytes(match.group(2)))  # klíč je text, nebo jeho otisk
        if not cs:
            raise ValueError("chybí překlad textu šablony: %r" % text)
        done += 1
        return match.group(1) + cs.encode("utf-8") + match.group(3)

    def replace_item(match):
        item = match.group(0)
        return STR.sub(replace_str, item) if LANG.search(item) else item

    def rest(buf):
        return ITEM.sub(lambda m: STR.sub(rb"\1\3", m.group(0)) if LANG.search(m.group(0)) else m.group(0), buf)

    out = ITEM.sub(replace_item, original)
    assert rest(out) == rest(original)
    return out, done


def main(src_root, names_path, out_root):
    if os.path.realpath(src_root) == os.path.realpath(out_root):
        sys.exit("výstupní složka nesmí být složka s originály")
    with open(names_path, encoding="utf-8") as f:
        names = json.load(f)
    written = 0
    for path in sorted(glob.glob(os.path.join(src_root, "**", "*"), recursive=True)):
        base = os.path.basename(path)
        if base not in ("param.sfo", "template.xml"):
            continue
        rel = os.path.relpath(path, src_root)
        with open(path, "rb") as f:
            original = f.read()
        if base == "param.sfo":
            app = rel.replace(os.sep, "/").split("/")[1]
            title = names["apps"].get(app)
            result, done = inject_sfo(original, dict(zip(KEYS, title))) if title else (original, 0)
        else:
            result, done = inject_template(original, names["livearea"])
        if not done:
            print("beze změny: " + rel)
            continue
        out_path = os.path.join(out_root, rel)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "wb") as f:
            f.write(result)
        written += 1
    print("hotovo: %d souborů" % written)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
