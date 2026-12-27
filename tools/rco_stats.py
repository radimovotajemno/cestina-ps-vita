#!/usr/bin/env python3
"""Objem textu v RCO souborech: řetězce, slova, normostrany (NS = 1 800 znaků).

    python3 tools/rco_stats.py <složka s RCO> [jazyk]      # výchozí jazyk: en
    python3 tools/rco_stats.py <složka s RCO> en --files   # navíc rozpis po souborech
"""
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cxml  # noqa: E402

GROUPS = (
    ("1 shell a společné prvky", ("vsh/shell", "vsh/common", "data/external/common")),
    ("2 Nastavení", ("app/NPXS10015",)),
    ("3 společné dialogy", ("data/external/cdlg",)),
    ("4 správa herních dat", ("vsh/game", "vsh/import_savedata", "vsh/online_storage")),
    ("5 úvodní nastavení", ("vsh/initialsetup",)),
)
OTHER = "6 vestavěné aplikace"


def group_of(rel):
    for name, prefixes in GROUPS:
        if rel.startswith(prefixes):
            return name
    return OTHER


def main(root, locale, per_file):
    groups = collections.defaultdict(lambda: [0, 0, 0, 0])  # soubory, řetězce, slova, znaky
    unique = set()
    rows = []
    for directory, _, names in sorted(os.walk(root)):
        for name in sorted(names):
            if not name.endswith(".rco"):
                continue
            path = os.path.join(directory, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            texts = [t for _, t in cxml.locale_strings(path).get(locale, []) if t.strip()]
            words = sum(len(t.split()) for t in texts)
            chars = sum(len(t) for t in texts)
            g = groups[group_of(rel)]
            g[0] += 1; g[1] += len(texts); g[2] += words; g[3] += chars
            unique.update(texts)
            rows.append((rel, len(texts), words, chars))
    print("%-28s %8s %9s %8s %6s" % ("část (jazyk %s)" % locale, "souborů", "řetězců", "slov", "NS"))
    total = [0, 0, 0, 0]
    for name in sorted(groups):
        g = groups[name]
        print("%-28s %8d %9d %8d %6.0f" % (name, g[0], g[1], g[2], g[3] / 1800))
        total = [a + b for a, b in zip(total, g)]
    print("%-28s %8d %9d %8d %6.0f" % ("CELKEM", total[0], total[1], total[2], total[3] / 1800))
    print("unikátních řetězců: %d, slov v nich %d, NS %.0f" % (
        len(unique), sum(len(t.split()) for t in unique), sum(len(t) for t in unique) / 1800))
    if per_file:
        print()
        for rel, n, words, chars in sorted(rows, key=lambda r: -r[3]):
            print("%-64s %5d %6d %5.1f" % (rel, n, words, chars / 1800))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    main(args[0], args[1] if len(args) > 1 else "en", "--files" in sys.argv)
