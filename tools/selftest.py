#!/usr/bin/env python3
"""Ověří, že RCO soubory odpovídají tomu, co o formátu předpokládáme (docs/format-rco.md).

    python3 tools/selftest.py <složka s RCO>

Spusť na vlastních souborech z vs0 dřív, než na nich začneš cokoli stavět: jiná
verze firmwaru se může lišit. Každý řádek je jeden předpoklad a počet případů,
kdy platí / neplatí. Nenulový počet ve sloupci "neplatí" znamená, že je potřeba
upravit dokumentaci i nástroje.
"""
import collections
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cxml  # noqa: E402

ok = collections.Counter()
bad = collections.Counter()
examples = {}


informational = set()


def check(name, condition, where, info=False):
    """info=True: známá neškodná odchylka, jen se vypíše a nemění návratový kód."""
    if info:
        informational.add(name)
    if condition:
        ok[name] += 1
    else:
        bad[name] += 1
        examples.setdefault(name, where)


def tables_in_file_order(c):
    return sorted(((n, c.off(n), c.size(n)) for n in cxml.TABLES), key=lambda t: t[1])


def check_container(c, where):
    kind = c.magic.decode()
    check("verze kontejneru je 0x110", c.version == 0x110, where)
    order = tables_in_file_order(c)
    check("tabulky jdou za sebou v pořadí " + " ".join(cxml.TABLES), [n for n, _, _ in order] == list(cxml.TABLES), where)
    check("první tabulka začíná na offsetu 80", order[0][1] == 80, where)
    for (n1, o1, s1), (_, o2, _) in zip(order, order[1:]):
        check("každá tabulka začíná na násobku 16 a mezera před ní je < 16 B", o2 % 16 == 0 and 0 <= o2 - (o1 + s1) < 16, where)
    # U části japonských tabulek nechal kompilátor Sony za tabulkami zbytek zdrojového XML.
    check("%s: za poslední tabulkou nic není" % kind, order[-1][1] + order[-1][2] == len(c.buf), where, info=(kind == "RCSF"))


def check_rcsf(rcsf, where):
    check_container(rcsf, where)
    for name in ("idtab", "hash", "iarr", "farr", "file"):
        check("RCSF má prázdné tabulky idtab, hash, iarr, farr, file", rcsf.size(name) == 0, where)
    entries = {}
    for _, element in rcsf.walk():
        if element["name"] != "string":
            check("RCSF obsahuje jen <stringset> a <string>", element["name"] == "stringset", where)
            continue
        check("<string> má právě atributy src (wstring) a id (idhash)",
              {k: v[0] for k, v in element["attrs"].items()} == {"src": cxml.T_WSTRING, "id": cxml.T_IDHASH}, where)
        _, offset, length = element["attrs"]["src"]
        start = rcsf.off("wstr") + offset * 2
        check("délka řetězce je v bajtech a je sudá", length % 2 == 0, where)
        check("za řetězcem je UTF-16 NUL", rcsf.buf[start + length:start + length + 2] == b"\0\0", where)
        entries[offset] = length
        _, id_offset, _ = element["attrs"]["id"]
        back = struct.unpack_from("<i", rcsf.buf, rcsf.off("idhash") + id_offset)[0]
        check("položka idhash tabulky ukazuje zpět na svůj element", back == element["off"], where)
    ordered = sorted(entries.items())
    for (o1, l1), (o2, _) in zip(ordered, ordered[1:]):
        check("řetězce leží těsně za sebou (další offset = offset + délka/2 + 1)", o2 == o1 + l1 // 2 + 1, where)
    check("tabulka wstr = přesně součet (délka + 2) různých řetězců", sum(l + 2 for l in entries.values()) == rcsf.size("wstr"), where)


def main(root):
    files = 0
    for directory, _, names in sorted(os.walk(root)):
        for name in sorted(names):
            if not name.endswith(".rco"):
                continue
            files += 1
            path = os.path.join(directory, name)
            rel = os.path.relpath(path, root)
            rco = cxml.load(path)
            check_container(rco, rel)
            found = []
            for _, element in rco.walk():
                for key, (atype, a, _) in element["attrs"].items():
                    if atype == cxml.T_FILE:
                        check("vložené soubory začínají na násobku 16", a % 16 == 0, rel)
                if element["name"] != "locale":
                    continue
                locale_id = rco.attr(element, "id")
                found.append(locale_id)
                where = "%s [%s]" % (rel, locale_id)
                back = struct.unpack_from("<i", rco.buf, rco.off("idtab") + element["attrs"]["id"][1])[0]
                check("položka idtab tabulky ukazuje zpět na svůj element", back == element["off"], where)
                check("<locale> má compress='on'", rco.attr(element, "compress") == "on", where)
                raw = rco.attr(element, "src")
                check("data jazyka jsou zlib s hlavičkou 78 da", raw[:2] == b"\x78\xda", where)
                data = zlib.decompress(raw)
                check("origsize = velikost po rozbalení", rco.attr(element, "origsize") == len(data), where)
                check("rozbalená data jsou kontejner RCSF", data[:4] == b"RCSF", where)
                check_rcsf(cxml.Cxml(data), where)
            check("RCO má 20 jazykových tabulek včetně en-gb", len(found) == 20 and "en-gb" in found, rel)
    print("souborů: %d\n" % files)
    print("%8s %8s  předpoklad" % ("platí", "neplatí"))
    for name in sorted(set(ok) | set(bad)):
        note = ""
        if name in examples:
            note = "   <- např. " + examples[name] + (" (jen informativní)" if name in informational else "")
        print("%8d %8d  %s%s" % (ok[name], bad[name], name, note))
    failed = [name for name in bad if name not in informational]
    print("\nvýsledek: %s" % ("NESEDÍ: " + "; ".join(sorted(failed)) if failed else "všechny závazné předpoklady platí"))
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
