#!/usr/bin/env python3
"""Sestaví datový balík překladu pro instalátor.

    python3 tools/build_pack.py <složka s JSON> <výstup preklad.bin> [<složka s originály>]

Umí dva formáty JSON:
- s otisky ("otisk", "crc32"): originály nejsou potřeba
- s původními texty z rco_extract.py: otisky se spočítají z originálů

V balíku jsou jen české texty, ID řetězců a otisky (FNV-1a) původních textů. Žádný
text ani soubor Sony v něm není. Formát čte installer/src/core.c, čísla jsou little-endian:

    "CZP2", u32 počet souborů, u32 počet textů šablon
    soubor: u8 typ (0 rco, 1 param.sfo, 2 template.xml), u8 délka cesty, cesta, u32 CRC32 originálu
        rco: u32 počet, pak u32 id, u32 otisk originálu, u16 délka v bajtech, UTF-16LE (seřazené podle id)
        param.sfo: u8 délka + TITLE_18, u8 délka + STITLE_18 (UTF-8)
    text šablony: u32 otisk originálu, u16 délka, UTF-8
    popisky kláves: u8 délka cesty, cesta, u32 počet, pak u32 id, u32 otisk původních uložených dat,
        u16 délka, u32 velikost po rozbalení + GIM zabalený zlibem
    u32 CRC32 všeho předchozího
"""
import json
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cxml  # noqa: E402
import names_inject  # noqa: E402
import rco_textures  # noqa: E402
from appdb_titles import fnv1a_bytes  # noqa: E402


def load_json(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return json.load(f)


def walk(root):
    for directory, _, names in os.walk(root):
        for name in names:
            path = os.path.join(directory, name)
            yield os.path.relpath(path, root).replace(os.sep, "/"), path


def from_originals(src_root, json_root):
    """Překlad ve tvaru s otisky: ({cesta rco: obsah JSON}, obsah nazvy.json)."""
    names = load_json(json_root, "nazvy.json")
    rcos, others = {}, {}
    for rel, path in sorted(walk(src_root)):
        with open(path, "rb") as f:
            original = f.read()
        crc = "%08x" % zlib.crc32(original)
        base = rel.split("/")[-1]
        if base.endswith(".rco"):
            if not os.path.exists(os.path.join(json_root, rel + ".json")):
                continue
            cs = {s["id"]: s["cs"] for s in load_json(json_root, rel + ".json")["strings"] if s.get("cs")}
            table = [t for lid, _, t in cxml.locales(cxml.Cxml(original)) if lid == "en-gb"][0]
            rows = [{"id": i, "otisk": "%08x" % fnv1a_bytes(text.encode("utf-16-le")), "cs": cs[i]}
                    for i, text in cxml.strings(table) if cs.get(i) and cs[i] != text]
            if rows:
                rcos[rel] = {"file": rel, "crc32": crc, "strings": rows}
        elif base == "param.sfo":
            title = names["apps"].get(rel.split("/")[1])
            # název stejný jako v originálu (Party) není co měnit
            if title and names_inject.inject_sfo(original, dict(zip(names_inject.KEYS, title)))[0] != original:
                others[rel] = crc
        elif base == "template.xml" and names_inject.inject_template(original, names["livearea"])[1]:
            others[rel] = crc
    livearea = {"%08x" % fnv1a_bytes(en.encode("utf-8")): cs for en, cs in names["livearea"].items()}
    return rcos, {"apps": names["apps"], "livearea": livearea, "crc32": others}


def from_hashes(json_root):
    rcos = {rel[:-5]: load_json(path) for rel, path in walk(json_root) if rel.endswith(".rco.json")}
    return rcos, load_json(json_root, "nazvy.json")


def text8(text):
    data = text.encode("utf-8")
    return struct.pack("<B", len(data)) + data


def build(rcos, names, labels):
    entries = []
    for rel in sorted(list(rcos) + list(names["crc32"])):
        crc = rcos[rel]["crc32"] if rel in rcos else names["crc32"][rel]
        kind = 0 if rel in rcos else 1 if rel.endswith(".sfo") else 2
        entry = struct.pack("<B", kind) + text8(rel) + struct.pack("<I", int(crc, 16))
        if kind == 0:
            rows = sorted((int(s["id"], 16), int(s["otisk"], 16), s["cs"].encode("utf-16-le"))
                          for s in rcos[rel]["strings"] if s["cs"])
            entry += struct.pack("<I", len(rows)) + b"".join(struct.pack("<IIH", i, h, len(d)) + d for i, h, d in rows)
        elif kind == 1:
            entry += b"".join(text8(t) for t in names["apps"][rel.split("/")[1]])
        entries.append(entry)
    out = b"CZP2" + struct.pack("<II", len(entries), len(names["livearea"])) + b"".join(entries)
    for otisk, cs in names["livearea"].items():
        data = cs.encode("utf-8")
        out += struct.pack("<IH", int(otisk, 16), len(data)) + data
    path, images = labels
    out += text8(path) + struct.pack("<I", len(images))
    for tid, otisk, size, packed in images:
        out += struct.pack("<IIHI", int(tid, 16), otisk, len(packed) + 4, size) + packed
    return out + struct.pack("<I", zlib.crc32(out)), len(entries)


def main(json_root, out_path, src_root=None):
    if "crc32" in load_json(json_root, "nazvy.json"):
        rcos, names = from_hashes(json_root)
    elif src_root:
        rcos, names = from_originals(src_root, json_root)
    else:
        sys.exit("JSON nemá otisky, je potřeba i složka s originály")
    out, count = build(rcos, names, rco_textures.labels(os.path.join(json_root, "klavesnice.json")))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(out)
    print("balík: %d souborů, %d bajtů" % (count, len(out)))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    main(*sys.argv[1:])
