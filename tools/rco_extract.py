#!/usr/bin/env python3
"""Vytáhne řetězce z RCO souborů do JSON souborů k překladu.

    python3 tools/rco_extract.py <složka s RCO> <výstupní složka> [<složka s překlady>]

Pro každý .rco pod zdrojovou složkou vznikne <výstup>/<stejná cesta>.json:

    {"file": "vsh/shell/topmenu_plugin.rco",
     "strings": [{"id": "7f1c4188", "en": "...", "en-gb": "...", "cs": ""}, ...]}

Pořadí řetězců odpovídá tabulce en-gb (tu nahrazujeme). Když výstupní soubor už
existuje, hotové překlady v poli "cs" se zachovají podle id. Se třetím parametrem se
berou z jiné složky, takže jde vedle sebe vypsat originál i překlad.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cxml  # noqa: E402

TARGET = "en-gb"   # slot, který nahrazujeme
REFERENCE = "en"   # americká angličtina jako druhý zdroj


def extract(src_root, out_root, cs_root=None):
    files = strings_total = kept = 0
    for directory, _, names in sorted(os.walk(src_root)):
        for name in sorted(names):
            if not name.endswith(".rco"):
                continue
            path = os.path.join(directory, name)
            rel = os.path.relpath(path, src_root).replace(os.sep, "/")
            tables = cxml.locale_strings(path)
            if TARGET not in tables:
                print("přeskakuji (bez tabulky %s): %s" % (TARGET, rel))
                continue
            reference = dict(tables.get(REFERENCE, []))
            out_path = os.path.join(out_root, rel + ".json")
            previous = {}
            cs_path = os.path.join(cs_root or out_root, rel + ".json")
            if os.path.exists(cs_path):
                with open(cs_path, encoding="utf-8") as f:
                    previous = {s["id"]: s.get("cs", "") for s in json.load(f)["strings"]}
            rows = []
            for string_id, text in tables[TARGET]:
                cs = previous.get(string_id, "")
                kept += bool(cs)
                rows.append({"id": string_id, REFERENCE: reference.get(string_id, ""), TARGET: text, "cs": cs})
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump({"file": rel, "strings": rows}, f, ensure_ascii=False, indent=1)
                f.write("\n")
            files += 1
            strings_total += len(rows)
    print("hotovo: %d souborů, %d řetězců, zachováno %d překladů" % (files, strings_total, kept))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    extract(*sys.argv[1:])
