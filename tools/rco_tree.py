#!/usr/bin/env python3
"""Vypíše strom elementů RCO souboru, případně řetězce jedné jazykové tabulky.

    python3 tools/rco_tree.py <soubor.rco> [max řádků]        # strom
    python3 tools/rco_tree.py <soubor.rco> --locale en-gb     # řetězce jednoho jazyka
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cxml  # noqa: E402


def tree(path, limit):
    rco = cxml.load(path)
    print("%s verze %#x, %d bajtů" % (rco.magic.decode(), rco.version, len(rco.buf)))
    for name in cxml.TABLES:
        print("  tabulka %-6s offset %7d velikost %7d" % (name, rco.off(name), rco.size(name)))
    for count, (depth, element) in enumerate(rco.walk()):
        if count >= limit:
            print("...")
            break
        parts = []
        for key, (atype, a, b) in element["attrs"].items():
            if atype == cxml.T_FILE:
                parts.append("%s=<soubor offset %d, %d B>" % (key, a, b))
            else:
                parts.append("%s=%r" % (key, rco.attr(element, key)))
        print("  " * depth + "<%s %s>" % (element["name"], " ".join(parts)))


def locale(path, wanted):
    for locale_id, _, rcsf in cxml.locales(cxml.load(path)):
        if locale_id == wanted:
            for string_id, text in cxml.strings(rcsf):
                print("%s | %s" % (string_id, text.replace("\n", "\\n")))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if "--locale" in sys.argv:
        locale(sys.argv[1], sys.argv[sys.argv.index("--locale") + 1])
    else:
        tree(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 60)
