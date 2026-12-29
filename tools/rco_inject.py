#!/usr/bin/env python3
"""Zapíše české překlady do tabulky en-gb v RCO souborech.

    python3 tools/rco_inject.py <složka s originály> <složka s JSON> <výstupní složka>

Pro každý .rco, který má v JSON složce aspoň jeden vyplněný překlad "cs", vznikne
upravená kopie ve výstupní složce. Originály se nemění. Řetězec bez překladu si
nechá původní text z en-gb.

Mění se jen tabulka en-gb. Nový blok se přidá na konec tabulky souborů, původní
zůstane na místě, takže nevadí, když ho sdílí jiný jazyk (docs/format-rco.md).

Aplikace čtou společné texty (Zrušit, Odstranit...) z common_resource.rco mimo vshPatch,
takže by zůstaly anglicky. Proto se přidají přímo do tabulek jejich souborů, tam mají přednost.
"""
import json
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cxml  # noqa: E402

TARGET = "en-gb"
COMMON = "data/external/common/common_resource.rco"


def needs_common(rel):
    """Shell vidí přeložený společný soubor i přes vshPatch, ostatní procesy ne."""
    return rel != COMMON and not rel.startswith("vsh/shell/")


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


def add_strings(data, strings):
    """Přidá na konec tabulky řetězců ta {id: text}, která v ní ještě nejsou. Vrací bytes."""
    rcsf = cxml.Cxml(data)
    tables = {n: bytearray(data[rcsf.off(n):rcsf.off(n) + rcsf.size(n)]) for n in cxml.TABLES}
    tree, ids, wstr = tables["tree"], tables["idhash"], tables["wstr"]
    present = {string_id for string_id, _ in cxml.strings(rcsf)}
    last = rcsf.element(0)["last"]
    pattern = tree[last:last + 28 + 2 * 16]
    for string_id, text in sorted(strings.items()):
        if string_id in present:
            continue
        pos, element, raw = len(tree), bytearray(pattern), text.encode("utf-16-le")
        struct.pack_into("<2i", element, 12, last, -1)  # předchozí a další sourozenec
        for i in range(2):
            at = 28 + 16 * i
            if rcsf.cstr(struct.unpack_from("<i", element, at)[0]) == "src":
                struct.pack_into("<2i", element, at + 8, len(wstr) // 2, len(raw))
            else:
                struct.pack_into("<i", element, at + 8, len(ids))
        struct.pack_into("<i", tree, last + 16, pos)
        struct.pack_into("<i", tree, 24, pos)  # poslední potomek kořene
        tree += element
        ids += struct.pack("<iI", pos, int(string_id, 16))
        wstr += raw + b"\0\0"
        last = pos
    out = bytearray(data[:80])
    for name in cxml.TABLES:
        set_table(out, name, len(out), len(tables[name]))
        out += tables[name]
        out += bytes(align16(len(out)) - len(out))
    return bytes(out)


def inject(rco, translations, locale_id=TARGET, common=None):
    """Vrátí bytes celého RCO s přeloženou tabulkou locale_id a doplněnými společnými texty."""
    file_off, file_size = rco.tables["file"]
    if file_off + file_size != len(rco.buf):
        raise ValueError("tabulka file není na konci souboru")
    found = [(e, table) for lid, e, table in cxml.locales(rco) if lid == locale_id]
    if len(found) != 1:
        raise ValueError("čekám právě jednu tabulku %s, je jich %d" % (locale_id, len(found)))
    element, table = found[0]
    data = build_rcsf(table, translations)
    if common:
        data = add_strings(data, common)
    packed = zlib.compress(data, 9)
    out = bytearray(rco.buf)
    start = align16(file_size)
    out += bytes(start - file_size) + packed
    set_attr(out, rco, element, "src", start, len(packed))
    set_attr(out, rco, element, "origsize", len(data))
    set_table(out, "file", file_off, start + len(packed))
    return bytes(out)


def common_strings(src_root, json_root):
    """Přeložené společné texty {id: text}, jen ty, které se od originálu liší."""
    path = os.path.join(json_root, COMMON + ".json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        cs = {s["id"]: s["cs"] for s in json.load(f)["strings"] if s.get("cs")}
    originals = cxml.locale_strings(os.path.join(src_root, COMMON))[TARGET]
    return {i: cs[i] for i, text in originals if cs.get(i, text) != text}


def main(src_root, json_root, out_root):
    if os.path.realpath(src_root) == os.path.realpath(out_root):
        sys.exit("výstupní složka nesmí být složka s originály")
    common = common_strings(src_root, json_root)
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
            result = inject(cxml.load(os.path.join(src_root, rel)), translations,
                            common=common if needs_common(rel.replace(os.sep, "/")) else None)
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
