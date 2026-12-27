#!/usr/bin/env python3
"""Testy zápisu do RCO (tools/rco_inject.py) nad skutečnými soubory.

    python3 tools/test_inject.py <složka s RCO>

Pro každý .rco:
 - sestavení každé jazykové tabulky z nezměněných textů dá původní bajty
   (bez případného zbytku zdrojového XML na konci),
 - po vložení češtiny do en-gb se vrátí přesně vložené texty,
 - bajty mimo tabulku en-gb se nezmění: v původním rozsahu souboru se smí lišit
   jen velikost tabulky file v hlavičce a atributy src a origsize u en-gb,
 - ostatní jazyky a všechny vložené soubory zůstanou stejné.
Soubory se zpracovávají souběžně, nic se nezapisuje na disk.
"""
import concurrent.futures
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cxml  # noqa: E402
import rco_inject  # noqa: E402

PANGRAM = "Příliš žluťoučký kůň úpěl ďábelské ódy ĚŠČŘŽÝÁÍÉÚŮŇŤĎ"


def files_of(rco):
    """{(offset elementu, atribut): data} pro všechny vložené soubory."""
    return {(e["off"], key): rco.attr(e, key)
            for _, e in rco.walk() for key, (t, _, _) in e["attrs"].items() if t == cxml.T_FILE}


def attr_range(rco, element, key, start, end):
    """Pozice bajtů hodnoty atributu v souboru."""
    base = rco.off("tree") + element["off"]
    for i in range(len(element["attrs"])):
        pos = base + 28 + i * 16
        if rco.cstr(struct.unpack_from("<i", rco.buf, pos)[0]) == key:
            return set(range(pos + start, pos + end))
    raise KeyError(key)


def test_file(path):
    errors = []
    tables = 0
    rco = cxml.load(path)
    target = None
    for lid, element, table in cxml.locales(rco):
        tables += 1
        last_off, last_size = table.tables["file"]
        if rco_inject.build_rcsf(table, {}) != table.buf[:last_off + last_size]:
            errors.append("[%s] tabulka z nezměněných textů se liší" % lid)
        if lid == rco_inject.TARGET:
            target = element
            original = cxml.strings(table)

    # každý třetí řetězec zůstane bez překladu, ostatní se prodlouží
    wanted = [(sid, text if i % 3 == 2 else "%s\n%s %%1 %d" % (text, PANGRAM, i))
              for i, (sid, text) in enumerate(original)]
    changes = {sid: text for i, (sid, text) in enumerate(wanted) if i % 3 != 2}
    result = rco_inject.inject(rco, changes)
    new = cxml.Cxml(result)

    if {lid: cxml.strings(t) for lid, _, t in cxml.locales(new)}[rco_inject.TARGET] != wanted:
        errors.append("zpětně přečtené texty en-gb nesedí")

    before, after = files_of(rco), files_of(new)
    if before.keys() != after.keys():
        errors.append("změnil se seznam vložených souborů")
    changed = [k for k in before if before[k] != after.get(k)]
    if changed != ([(target["off"], "src")] if changes else changed[:1]):
        errors.append("změnily se jiné vložené soubory než en-gb: %r" % changed)

    size_pos = 8 + 8 * cxml.TABLES.index("file") + 4
    allowed = set(range(size_pos, size_pos + 4))
    allowed |= attr_range(rco, target, "src", 8, 16) | attr_range(rco, target, "origsize", 8, 12)
    stray = [i for i, (a, b) in enumerate(zip(rco.buf, result)) if a != b and i not in allowed]
    if stray:
        errors.append("změna mimo en-gb na offsetu %d" % stray[0])
    return tables, len(changes), errors


def main(root):
    paths = [os.path.join(d, n) for d, _, names in os.walk(root) for n in names if n.endswith(".rco")]
    if not paths:
        sys.exit("žádné .rco v " + root)
    tables = strings = failed = 0
    with concurrent.futures.ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        for path, (t, s, errors) in zip(paths, pool.map(test_file, paths)):
            tables += t
            strings += s
            failed += bool(errors)
            for error in errors:
                print("CHYBA %s: %s" % (os.path.relpath(path, root), error))
    print("souborů: %d, tabulek: %d, vložených textů: %d, souborů s chybou: %d" % (len(paths), tables, strings, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
