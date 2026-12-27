#!/usr/bin/env python3
"""Zapíše české překlady do tabulky en-gb v RCO souborech.

    python3 tools/rco_inject.py <složka s originály> <složka s JSON> <výstupní složka>

Pro každý .rco, který má v JSON složce aspoň jeden vyplněný překlad "cs", vznikne
upravená kopie ve výstupní složce. Originály se nemění. Řetězec bez překladu si
nechá původní text z en-gb.

Mění se jen tabulka en-gb. Nový blok se přidá na konec tabulky souborů, původní
zůstane na místě, takže nevadí, když ho sdílí jiný jazyk (docs/format-rco.md).
"""
import json
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cxml  # noqa: E402

TARGET = "en-gb"


def align16(n):
    return (n + 15) & ~15


def set_table(buf, name, offset, size):
    struct.pack_into("<2I", buf, 8 + 8 * cxml.TABLES.index(name), offset, size)


def set_attr(buf, c, element, key, a, b=None):
    """Přepíše hodnotu existujícího atributu, typ a název nechá být."""
    base = c.off("tree") + element["off"]
    nattr = struct.unpack_from("<i", c.buf, base + 4)[0]
    for i in range(nattr):
        pos = base + 28 + i * 16
        if c.cstr(struct.unpack_from("<i", c.buf, pos)[0]) == key:
            struct.pack_into("<i", buf, pos + 8, a)
            if b is not None:
                struct.pack_into("<i", buf, pos + 12, b)
            return
    raise KeyError(key)


def build_rcsf(rcsf, translations):
    """Sestaví tabulku řetězců znovu s překlady {id: text}. Vrací bytes.

    Případný zbytek zdrojového XML za poslední tabulkou se nepřenáší.
    """
    after = cxml.TABLES[cxml.TABLES.index("wstr") + 1:]
    if any(rcsf.size(name) for name in after):
        raise ValueError("tabulka řetězců má za wstr další data, s tím zápis nepočítá")
    out = bytearray(rcsf.buf[:rcsf.off("wstr")])
    wstr = bytearray()
    offsets = {}
    unknown = set(translations)
    for _, element in rcsf.walk():
        if element["name"] != "string":
            continue
        string_id = rcsf.attr(element, "id")
        unknown.discard(string_id)
        if string_id in translations:
            text = translations[string_id]
            if "\0" in text:
                raise ValueError("řetězec %s obsahuje znak NUL" % string_id)
            data = text.encode("utf-16-le")
        else:
            _, a, b = element["attrs"]["src"]
            start = rcsf.off("wstr") + a * 2
            data = rcsf.buf[start:start + b]
        if data not in offsets:
            offsets[data] = len(wstr) // 2
            wstr += data + b"\0\0"
        set_attr(out, rcsf, element, "src", offsets[data], len(data))
    if unknown:
        raise ValueError("ID, která v tabulce nejsou: " + ", ".join(sorted(unknown)))
    set_table(out, "wstr", len(out), len(wstr))
    out += wstr
    out += bytes(align16(len(out)) - len(out))
    for name in after:
        set_table(out, name, len(out), 0)
    return bytes(out)


def inject(rco, translations, locale_id=TARGET):
    """Vrátí bytes celého RCO s přeloženou tabulkou locale_id."""
    file_off, file_size = rco.tables["file"]
    if file_off + file_size != len(rco.buf):
        raise ValueError("tabulka file není na konci souboru")
    found = [(e, table) for lid, e, table in cxml.locales(rco) if lid == locale_id]
    if len(found) != 1:
        raise ValueError("čekám právě jednu tabulku %s, je jich %d" % (locale_id, len(found)))
    element, table = found[0]
    data = build_rcsf(table, translations)
    packed = zlib.compress(data, 9)
    out = bytearray(rco.buf)
    start = align16(file_size)
    out += bytes(start - file_size) + packed
    set_attr(out, rco, element, "src", start, len(packed))
    set_attr(out, rco, element, "origsize", len(data))
    set_table(out, "file", file_off, start + len(packed))
    return bytes(out)


def main(src_root, json_root, out_root):
    if os.path.realpath(src_root) == os.path.realpath(out_root):
        sys.exit("výstupní složka nesmí být složka s originály")
    files = total = 0
    for directory, _, names in sorted(os.walk(json_root)):
        for name in sorted(names):
            if not name.endswith(".rco.json"):
                continue
            path = os.path.join(directory, name)
            rel = os.path.relpath(path, json_root)[:-len(".json")]
            with open(path, encoding="utf-8") as f:
                translations = {s["id"]: s["cs"] for s in json.load(f)["strings"] if s.get("cs")}
            if not translations:
                continue
            result = inject(cxml.load(os.path.join(src_root, rel)), translations)
            out_path = os.path.join(out_root, rel)
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            with open(out_path, "wb") as f:
                f.write(result)
            files += 1
            total += len(translations)
    print("hotovo: %d souborů, %d přeložených řetězců" % (files, total))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
