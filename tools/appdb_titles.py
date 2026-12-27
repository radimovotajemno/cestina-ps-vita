"""Přepíše názvy aplikací v kopii ur0:shell/db/app.db na české.

Mění jen TITLE_18 a STITLE_18 v tbl_appinfo a title v tbl_appinfo_icon.
Použití: python tools/appdb_titles.py <app.db> <nazvy.json> <vystup.db>
"""
import json
import shutil
import sqlite3
import sys
from pathlib import Path


def fnv1a_bytes(data):
    h = 0x811C9DC5
    for b in data:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


def fnv1a(text):
    return fnv1a_bytes(text.encode())


def dump(path):
    c = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro&immutable=1", uri=True)
    out = {}
    for (t,) in c.execute("select name from sqlite_master where type='table'").fetchall():
        cur = c.execute(f"select rowid,* from {t}")
        cols = [d[0] for d in cur.description][1:]
        for row in cur:
            for k, v in zip(cols, row[1:]):
                out[t, row[0], k] = v
    schema = c.execute("select * from sqlite_master").fetchall()
    ok = c.execute("pragma integrity_check").fetchall() == [("ok",)]
    c.close()
    return out, schema, ok


def main(src, names, out):
    apps = json.loads(Path(names).read_text(encoding="utf-8"))["apps"]
    shutil.copyfile(src, out)
    c = sqlite3.connect(out)
    allowed = {}
    for tid, (title, stitle) in apps.items():
        for key, new in ((fnv1a("TITLE_18"), title), (fnv1a("STITLE_18"), stitle)):
            row = c.execute("select rowid from tbl_appinfo where titleId=? and key=?", (tid, key)).fetchone()
            if row:
                allowed["tbl_appinfo", row[0], "val"] = new
                c.execute("update tbl_appinfo set val=? where rowid=?", (new, row[0]))
            else:
                print("v tbl_appinfo chybí", tid, hex(key))
        for (rid,) in c.execute("select rowid from tbl_appinfo_icon where titleId=?", (tid,)).fetchall():
            allowed["tbl_appinfo_icon", rid, "title"] = stitle
            c.execute("update tbl_appinfo_icon set title=? where rowid=?", (stitle, rid))
    c.commit()
    c.close()

    a, schema_a, _ = dump(src)
    b, schema_b, ok = dump(out)
    assert ok and schema_a == schema_b and a.keys() == b.keys()
    for k in a:
        assert b[k] == allowed.get(k, a[k]), k
    for k in allowed:
        if a[k] != b[k]:
            print(k[0], k[1], repr(a[k]), "->", repr(b[k]))
    print("OK, změněno buněk:", sum(a[k] != b[k] for k in a))


if __name__ == "__main__":
    main(*sys.argv[1:4])
