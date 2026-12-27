#!/usr/bin/env python3
"""Zkontroluje vyplněné překlady v JSON souborech.

    python3 tools/check_translations.py <složka s JSON> [<složka s originály>]

Originály jsou potřeba, když v JSON nejsou původní texty, ale jen jejich otisky.

Chyby (návratový kód 1): jiné zástupné znaky (%1, %s...), jiný počet zalomení
řádku nebo hranatých závorek než v en-gb, mezery navíc na okrajích.
Upozornění: krátký text (do 30 znaků), který je výrazně delší než originál.
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cxml  # noqa: E402

PLACEHOLDER = re.compile(r"%(?:\d+|[a-zA-Z])")


def problems(en, cs):
    if sorted(PLACEHOLDER.findall(en)) != sorted(PLACEHOLDER.findall(cs)):
        yield "zástupné znaky"
    if en.count("\n") != cs.count("\n"):
        yield "počet zalomení řádku"
    if (en.count("["), en.count("]")) != (cs.count("["), cs.count("]")):
        yield "hranaté závorky"
    if cs != cs.strip() and en == en.strip():
        yield "mezera na okraji"


def main(root, originals=None):
    done = total = errors = 0
    longer = collections.OrderedDict()
    for directory, _, names in sorted(os.walk(root)):
        for name in sorted(names):
            if not name.endswith(".rco.json"):
                continue
            path = os.path.join(directory, name)
            with open(path, encoding="utf-8") as f:
                rows = json.load(f)["strings"]
            english = {}
            if originals:
                rco = os.path.join(originals, os.path.relpath(path, root)[:-len(".json")])
                english = dict(cxml.locale_strings(rco)["en-gb"])
            elif rows and "en-gb" not in rows[0]:
                sys.exit("v JSON nejsou původní texty, přidej složku s originály")
            for row in rows:
                en, cs = english.get(row["id"], row.get("en-gb", "")), row["cs"]
                total += bool(en)
                if not cs:
                    continue
                done += 1
                for problem in problems(en, cs):
                    errors += 1
                    print("CHYBA %s %s: %s\n   %r\n   %r" % (os.path.relpath(path, root), row["id"], problem, en, cs))
                if len(en) <= 30 and len(cs) > max(len(en) * 1.6, len(en) + 8):
                    longer[(en, cs)] = None
    for en, cs in longer:
        print("delší: %d -> %d  %r -> %r" % (len(en), len(cs), en, cs))
    print("přeloženo %d z %d řetězců, chyb: %d, výrazně delších krátkých textů: %d" % (done, total, errors, len(longer)))
    return 1 if errors else 0


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
