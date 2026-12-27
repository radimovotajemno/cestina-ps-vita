#!/usr/bin/env python3
"""Zjistí, které znaky se vyskytují v jazykových tabulkách RCO souborů.

    python3 tools/charscan.py <složka s RCO> [--chars ěščř] [--skip en-gb,ru]

Výchozí znaky jsou česká písmena s diakritikou. Slouží jako nepřímý důkaz, co
systémový font umí: znak, který Sony používá v některém jazyce, ve fontu je.
Znak, který se nikde nevyskytuje, je potřeba ověřit na konzoli.
"""
import argparse
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cxml  # noqa: E402

CZECH = "áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("root", help="složka s RCO soubory")
    parser.add_argument("--chars", default=CZECH, help="hledané znaky")
    parser.add_argument("--skip", default="", help="jazyky, které se přeskočí, oddělené čárkou")
    args = parser.parse_args()
    skip = set(filter(None, args.skip.split(",")))

    seen = collections.defaultdict(collections.Counter)
    for directory, _, names in os.walk(args.root):
        for name in names:
            if not name.endswith(".rco"):
                continue
            for locale_id, table in cxml.locale_strings(os.path.join(directory, name)).items():
                if locale_id in skip:
                    continue
                for _, text in table:
                    for ch in text:
                        if ch in args.chars:
                            seen[ch][locale_id] += 1
    for ch in args.chars:
        if ch in seen:
            print("%s U+%04X  %s" % (ch, ord(ch), dict(seen[ch].most_common(5))))
    print("nenalezeno:", " ".join(ch for ch in args.chars if ch not in seen) or "nic")


if __name__ == "__main__":
    main()
