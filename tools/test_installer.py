#!/usr/bin/env python3
"""Testy instalátoru na simulované konzoli (installer/test/).

    python3 tools/test_installer.py <originály> <složka s JSON> <host.exe> <preklad.bin> [app.db config.txt] [--cast=1/4]

app.db a config.txt jsou volitelné zálohy ze skutečné konzole. Bez nich se databáze nezkouší
a config se použije ukázkový. --cast pustí jen část testů, části jsou nezávislé a můžou běžet naráz.
"""
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import appdb_titles  # noqa: E402
import cxml  # noqa: E402
import names_inject  # noqa: E402
import rco_inject  # noqa: E402
import rco_textures  # noqa: E402

PLUGIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "installer", "plugin", "vshPatch.skprx")
LINE = b"ur0:tai/vshPatch.skprx"
SAMPLE = b"*main\nur0:tai/henkaku.suprx\n*KERNEL\nur0:tai/nonpdrm.skprx\n\n*NPXS10015\nur0:tai/henkaku.suprx\n"


def read(*parts):
    with open(os.path.join(*parts), "rb") as f:
        return f.read()


def write(data, *parts):
    path = os.path.join(*parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def tree(root):
    return {os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/"): read(d, n)
            for d, _, names in os.walk(root) for n in names}


class Tests:
    def __init__(self, originals, json_root, host, pack, appdb=None, config=None):
        self.originals, self.host, self.pack = originals, os.path.abspath(host), os.path.abspath(pack)
        self.json_root = json_root
        self.config = read(config) if config else SAMPLE
        self.appdb = appdb
        self.tmp = tempfile.mkdtemp(prefix="vita-test-")
        self.names = os.path.join(json_root, "nazvy.json")
        self.python = os.path.join(self.tmp, "python")
        with redirect_stdout(io.StringIO()):
            rco_inject.main(originals, json_root, self.python)
            names_inject.main(originals, self.names, self.python)
            if appdb:
                appdb_titles.main(appdb, self.names, os.path.join(self.tmp, "cz.db"))
        self.expected = tree(self.python)
        self.labels_path, labels = rco_textures.labels(os.path.join(json_root, "klavesnice.json"))
        self.labels = {tid: (size, packed) for tid, _, size, packed in labels}
        self.expected[self.labels_path] = rco_textures.replace(self.expected[self.labels_path], self.labels)
        self.db_en = appdb_titles.dump(appdb) if appdb else None
        self.db_cz = appdb_titles.dump(os.path.join(self.tmp, "cz.db")) if appdb else None

    # --- pomůcky

    def console(self, name, config=None):
        root = os.path.join(self.tmp, name)
        shutil.copytree(self.originals, os.path.join(root, "vs0"))
        os.makedirs(os.path.join(root, "ux0"))
        write(self.config if config is None else config, root, "ur0/tai/config.txt")
        if self.appdb:
            write(read(self.appdb), root, "ur0/shell/db/app.db")
        return root

    def run(self, root, *args, code=None):
        p = subprocess.run([self.host, root, self.pack, PLUGIN, *args], capture_output=True, timeout=60)
        out = p.stdout.decode("utf-8", "replace")
        if code is None:
            assert p.returncode in (0, 1), "pád %d: %s %s" % (p.returncode, out, p.stderr.decode("utf-8", "replace"))
            return json.loads(out)
        assert p.returncode == code, (p.returncode, code, out)

    def check_rco(self, rel, got):
        want, orig = self.expected[rel], read(self.originals, rel)
        a, b = cxml.Cxml(got), cxml.Cxml(want)
        ta, tb = ({lid: (e, t.buf) for lid, e, t in cxml.locales(x)} for x in (a, b))
        assert {k: v[1] for k, v in ta.items()} == {k: v[1] for k, v in tb.items()}, rel
        # mimo hlavičku a atributy en-gb (a vyměněných popisků) je původní soubor beze změny
        changed = [ta["en-gb"][0]]
        if rel == self.labels_path:
            pictures, wanted = rco_textures.textures(a), rco_textures.textures(b)
            assert {i: g for i, (_, g) in pictures.items()} == {i: g for i, (_, g) in wanted.items()}, rel
            changed += [pictures[i][0] for i in self.labels]
        rest, before = bytearray(got[80:len(orig)]), bytearray(orig[80:])
        for element in changed:
            at, size = a.off("tree") + element["off"] - 80, 28 + 16 * len(element["attrs"])
            rest[at:at + size] = before[at:at + size] = bytes(size)
        assert rest == before, rel
        assert got[:12 + 8 * 8] == orig[:12 + 8 * 8], rel

    def check_installed(self, root, extra=()):
        got = tree(os.path.join(root, "ux0/vshPatch"))
        same = {"app/NPXS10001/sce_sys/param.sfo"}  # Party se nepřekládá, instalátor ho nezapisuje
        assert set(got) - set(extra) - same == set(self.expected) - same, set(got) ^ set(self.expected)
        for rel, data in got.items():
            if rel in extra or rel in same:
                continue
            if rel.endswith(".rco"):
                self.check_rco(rel, data)
            else:
                assert data == self.expected[rel], rel
        config = read(root, "ur0/tai/config.txt")
        assert config.count(LINE) == 1 and read(root, "ur0/tai/vshPatch.skprx") == read(PLUGIN)
        assert sorted(l for l in config.splitlines() if l != LINE) == sorted(self.config.splitlines())
        assert not [p for p in tree(root) if p.endswith((".cztmp", ".new"))]
        self.check_db(root, self.db_cz)

    def check_db(self, root, want):
        if self.appdb:
            got = appdb_titles.dump(os.path.join(root, "ur0/shell/db/app.db"))
            assert got[0] == want[0] and got[1] == want[1] and got[2]

    def check_vs0(self, root):
        assert tree(os.path.join(root, "vs0")) == tree(self.originals)

    # --- testy

    def test_cista_instalace_opakovani_a_odebrani(self):
        root = self.console("cista")
        r = self.run(root, "install")
        assert (r["ret"], r["files"], r["known"], r["failed"], r["missing"], r["untranslated"]) == (0, 140, 140, 0, 0, 0), r
        assert r["plugin"] == 1 and r["titles"] == (1 if self.appdb else -1), r
        self.check_installed(root)
        before = tree(root)
        r = self.run(root, "install", "overlay")
        assert (r["files"], r["known"], r["foreign"], r["plugin"]) == (140, 140, 0, 0), r
        assert tree(root) == before
        r = self.run(root, "uninstall", "overlay")
        assert (r["ret"], r["files"]) == (0, 140), r
        assert not os.path.exists(os.path.join(root, "ux0/vshPatch"))
        assert read(root, "ur0/tai/config.txt") == self.config
        assert not os.path.exists(os.path.join(root, "ur0/tai/vshPatch.skprx"))
        self.check_db(root, self.db_en)
        self.check_vs0(root)

    def test_konzole_s_prekladem_nahranym_pres_ftp(self):
        root = self.console("ftp")
        for rel, data in self.expected.items():
            write(data, root, "ux0/vshPatch", rel)
        write(read(PLUGIN), root, "ur0/tai/vshPatch.skprx")
        config = self.config.replace(b"*KERNEL\n", b"*KERNEL\n" + LINE + b"\n", 1)
        write(config, root, "ur0/tai/config.txt")
        r = self.run(root, "install", "overlay")
        assert (r["ret"], r["files"], r["known"], r["foreign"], r["plugin"]) == (0, 140, 140, 0, 0), r
        assert read(root, "ur0/tai/config.txt") == config
        self.check_installed(root)

    def test_cizi_upravy_se_vrati(self):
        root = self.console("cizi")
        rel = "vsh/shell/shell.rco" if "vsh/shell/shell.rco" in self.expected else next(p for p in self.expected if p.endswith(".rco"))
        foreign = {rel: read(self.originals, rel) + b"cizi", "vsh/jine/soubor.bin": b"jiny mod"}
        for path, data in foreign.items():
            write(data, root, "ux0/vshPatch", path)
        r = self.run(root, "install", "overlay")
        assert (r["ret"], r["files"], r["foreign"]) == (0, 140, 1), r
        self.check_installed(root, extra=("vsh/jine/soubor.bin",))
        self.run(root, "install", "overlay")
        r = self.run(root, "uninstall", "overlay")
        assert r["ret"] == 0 and r["foreign"] == 1, r
        assert tree(os.path.join(root, "ux0/vshPatch")) == foreign
        assert LINE in read(root, "ur0/tai/config.txt")  # plugin potřebují ostatní úpravy

    def crash(self, n):
        root = self.console("pad%d" % n)
        self.run(root, "install", "die=%d" % n, code=42)
        config = read(root, "ur0/tai/config.txt")
        lines = config.splitlines(True)
        assert config == self.config or [l for l in lines if l.strip() != LINE] == self.config.splitlines(True), "poškozený config (%d)" % n
        if self.appdb and n == self.db_write:
            return  # přerušený zápis databáze: systém si ji sestaví znovu, záloha existuje
        r = self.run(root, "install", "overlay")
        assert r["ret"] == 0 and r["files"] == 140, r
        self.check_installed(root)

    db_write = 145  # 140 souborů, plugin, značka, záloha configu, nový config, záloha db, db

    def test_vypadek_proudu(self):
        for n in (0, 1, 77, 139, 140, 141, 142, 143) + ((144, 145) if self.appdb else ()):
            self.crash(n)

    def test_preruseni_po_zapisu_pred_uklidem(self):
        root = self.console("uklid")
        rels = [p for p in self.expected if p.endswith(".rco")][:3]
        write(self.expected[rels[0]], root, "ux0/vshPatch", rels[0] + ".cztmp")            # chybí hlavní
        write(self.expected[rels[1]], root, "ux0/vshPatch", rels[1] + ".cztmp")
        write(self.expected[rels[1]][:5000], root, "ux0/vshPatch", rels[1])               # neúplný hlavní
        write(self.config, root, "ur0/tai/config.txt.cestina.new")
        os.remove(os.path.join(root, "ur0/tai/config.txt"))
        assert self.run(root, "install", "overlay")["ret"] == 0
        self.check_installed(root)

    def test_plna_karta(self):
        for n in (0, 60, 140, 142, 143):
            root = self.console("plno%d" % n)
            for rel, data in self.expected.items():
                write(data, root, "ux0/vshPatch", rel)
            r = self.run(root, "install", "overlay", "fail=%d" % n)
            assert r["ret"] == -1 and r["error"], r
            assert read(root, "ur0/tai/config.txt") == self.config
            got = tree(os.path.join(root, "ux0/vshPatch"))
            assert set(got) == set(self.expected)
            for rel in got:
                if rel.endswith(".rco"):
                    self.check_rco(rel, got[rel])
        if self.appdb:
            root = self.console("plno-db")
            r = self.run(root, "install", "fail=144")
            assert r["ret"] == 0 and r["titles"] == -1, r
            self.check_db(root, self.db_en)

    def test_jiny_firmware(self):
        root = self.console("jiny")
        rel = "app/NPXS10015/system_settings_plugin.rco"
        rco = cxml.load(os.path.join(self.originals, rel))
        table = [t for lid, _, t in cxml.locales(rco) if lid == "en-gb"][0]
        translated = {i for (i, a), (_, b) in zip(cxml.strings(table), cxml.locale_strings(
            os.path.join(self.python, rel))["en-gb"]) if a != b}
        changed = dict.fromkeys(sorted(translated)[:7], "Changed by newer firmware")
        write(rco_inject.inject(rco, changed), root, "vs0", rel)
        gone = "app/NPXS10072/email_plugin.rco"
        os.remove(os.path.join(root, "vs0", gone))
        r = self.run(root, "install")
        assert (r["ret"], r["files"], r["known"], r["missing"], r["untranslated"]) == (0, 139, 138, 1, 7), r
        got = dict(cxml.locale_strings(os.path.join(root, "ux0/vshPatch", rel))["en-gb"])
        assert all(got[i] == t for i, t in changed.items())

    def test_uz_prelozene_vs0(self):
        root = self.console("prelozene")
        for rel, data in self.expected.items():
            write(data, root, "vs0", rel)
        r = self.run(root, "install")
        assert r["ret"] == -1 and r["error"] and read(root, "ur0/tai/config.txt") == self.config, r

    def test_popisky_klaves_na_jinem_firmwaru(self):
        """Obrázek, který neznáme, zůstane původní, ostatní popisky se vymění."""
        root = self.console("popisky")
        rel, other = self.labels_path, sorted(self.labels)[0]
        orig = read(self.originals, rel)
        size, packed = self.labels[sorted(self.labels)[1]]
        write(rco_textures.replace(orig, {other: (size, packed)}), root, "vs0", rel)
        assert self.run(root, "install")["ret"] == 0
        got = rco_textures.textures(cxml.load(os.path.join(root, "ux0/vshPatch", rel)))
        for tid, (size, packed) in self.labels.items():
            want = zlib.decompress(self.labels[sorted(self.labels)[1]][1] if tid == other else packed)
            assert got[tid][1] == want, tid

    def test_spolecne_texty_v_aplikacich(self):
        """Aplikace čtou common_resource.rco mimo vshPatch, texty proto musí mít u sebe."""
        root = self.console("spolecne")
        assert self.run(root, "install")["ret"] == 0
        want = {"072ac741": "Vybrat", "f1811d32": "Odstranit", "632b6733": "Čekejte prosím...", "adcd9adf": "Zrušit"}
        seen = 0
        for rel, data in tree(os.path.join(root, "ux0/vshPatch")).items():
            if not rel.endswith(".rco"):
                continue
            for lid, _, table in cxml.locales(cxml.Cxml(data)):
                got = cxml.strings(table)
                before = cxml.locale_strings(os.path.join(self.originals, rel))[lid] if lid == "en-gb" else None
                if lid != "en-gb":
                    continue
                assert len({i for i, _ in got}) == len(got), "dvojí id v " + rel
                assert [i for i, _ in got[:len(before)]] == [i for i, _ in before], rel
                # odkazy mezi elementy a tabulka id musí sedět
                kids = list(table.children(table.element(0)))
                assert [e["prev"] for e in kids] == [-1] + [e["off"] for e in kids[:-1]], rel
                assert table.element(0)["last"] == kids[-1]["off"] and all(e["parent"] == 0 for e in kids), rel
                for e in kids:
                    at = table.off("idhash") + e["attrs"]["id"][1]
                    assert int.from_bytes(table.buf[at:at + 4], "little") == e["off"], rel
                if rel.startswith("vsh/shell/"):
                    assert len(got) == len(before), rel
                    continue
                texts = dict(got)
                assert all(i in texts and texts[i] != dict(before).get(i, "") for i in want), rel
                if rel == "app/NPXS10015/theme_settings_plugin.rco":
                    assert {i: texts[i] for i in want} == want, texts
                seen += 1
        assert seen > 80, seen

    def test_aktualizace_ze_starsi_verze(self):
        """Soubory z 1.0 a 1.1 (bez společných textů) jsou naše, ne cizí úprava."""
        root = self.console("aktualizace")
        old = os.path.join(self.tmp, "stara")
        for rel in self.expected:
            if rel.endswith(".rco"):
                with open(os.path.join(self.json_root, rel + ".json"), encoding="utf-8") as f:
                    cs = {s["id"]: s["cs"] for s in json.load(f)["strings"] if s.get("cs")}
                write(rco_inject.inject(cxml.load(os.path.join(self.originals, rel)), cs), old, rel)
        files = tree(old)
        assert files["app/NPXS10015/theme_settings_plugin.rco"] != self.expected["app/NPXS10015/theme_settings_plugin.rco"]
        for rel, data in files.items():
            write(data, root, "ux0/vshPatch", rel)
        r = self.run(root, "install", "overlay")
        assert (r["ret"], r["files"], r["foreign"]) == (0, 140, 0), r
        self.check_installed(root)

    def test_verze_systemu(self):
        """Verze se čte z hlavičky SELF, vadný nebo chybějící soubor nesmí vadit."""
        def module(version, info=0x80, size=0x100):
            data = bytearray(size)
            data[:4] = b"SCE\0"
            data[0x38:0x40] = info.to_bytes(8, "little")
            if info + 0x18 <= size:
                data[info + 0x10:info + 0x18] = version.to_bytes(8, "little")
            return bytes(data)
        cases = ((module(0x36500000000), "3.65"), (module(0x36000000000), "3.60"), (module(0x37400000000), "3.74"),
                 (module(0), "?"), (module(0x3AB00000000), "?"), (module(0x36500000000, info=0xF0), "?"),
                 (module(0x36500000000, info=2 ** 64 - 8), "?"), (b"SCE\0", "?"), (b"", "?"), (b"x" * 256, "?"), (None, "?"))
        for i, (data, want) in enumerate(cases):
            root = os.path.join(self.tmp, "verze%d" % i)
            os.makedirs(root)
            if data is not None:
                write(data, root, "vs0/sys/external/libpgf.suprx")
            p = subprocess.run([self.host, root, self.pack, PLUGIN, "version"], capture_output=True, timeout=60)
            assert (p.returncode, p.stdout.decode().strip()) == (0, want), (i, want, p.stdout)

    def test_ruzne_configy(self):
        cases = {
            b"": b"*KERNEL\n" + LINE + b"\n",
            b"*main\r\na\r\n": b"*main\r\na\r\n*KERNEL\r\n" + LINE + b"\r\n",
            b"*KERNEL": b"*KERNEL\n" + LINE,
            b"*KERNEL\r\nx.skprx\r\n*main\r\n": b"*KERNEL\r\nx.skprx\r\n" + LINE + b"\r\n*main\r\n",
            b"*kernel\n#ur0:tai/vshPatch.skprx\n": b"*kernel\n" + LINE + b"\n#ur0:tai/vshPatch.skprx\n",
            b"*KERNEL\nux0:tai/VSHPATCH.skprx\n": b"*KERNEL\nux0:tai/VSHPATCH.skprx\n",
        }
        for i, (before, after) in enumerate(cases.items()):
            root = self.console("config%d" % i, before)
            assert self.run(root, "install")["ret"] == 0
            assert read(root, "ur0/tai/config.txt") == after, (before, read(root, "ur0/tai/config.txt"))
        root = self.console("config-ux0")
        write(SAMPLE, root, "ux0/tai/config.txt")
        assert self.run(root, "install")["ret"] == 0
        assert LINE in read(root, "ux0/tai/config.txt") and read(root, "ur0/tai/config.txt") == self.config

    def test_poskozene_soubory(self):
        rng = random.Random(360)
        for n in range(12):
            root = self.console("fuzz%d" % n)
            for rel, data in tree(os.path.join(root, "vs0")).items():
                data = bytearray(data)
                if n % 4 == 3:
                    data = data[:rng.randrange(len(data))]
                else:  # hlavička a strom, kde jsou všechny offsety
                    limit = min(len(data), 80 if n % 4 == 0 else 20000)
                    for _ in range(rng.choice((1, 3, 10))):
                        data[rng.randrange(limit)] = rng.choice((0, 1, 0x7F, 0x80, 0xFF, rng.randrange(256)))
                write(bytes(data), root, "vs0", rel)
            self.run(root, "install")

    def test_vadny_balik(self):
        data = bytearray(read(self.pack))
        data[len(data) // 2] ^= 1
        bad = os.path.join(self.tmp, "vadny.bin")
        write(bytes(data), bad)
        p = subprocess.run([self.host, self.tmp, bad, PLUGIN, "install"], capture_output=True)
        assert p.returncode == 3

    def test_balik_nema_texty_sony(self):
        """Žádný delší anglický originál se v balíku nesmí objevit."""
        pack, found = read(self.pack), []
        for rel in self.expected:
            if rel.endswith(".rco"):
                want = dict(cxml.locale_strings(os.path.join(self.python, rel))["en-gb"])
                for i, text in cxml.locale_strings(os.path.join(self.originals, rel))["en-gb"]:
                    if len(text) > 25 and text != want[i] and text.encode("utf-16-le") in pack:
                        found.append(text)
        assert not found, found[:5]


def main(args):
    part, parts = 1, 1
    if args[-1].startswith("--cast="):
        part, parts = map(int, args.pop()[7:].split("/"))
        assert 1 <= part <= parts
    tests = Tests(*args)
    failed = 0
    try:
        with ThreadPoolExecutor(4) as pool:
            names = [n for n in dir(tests) if n.startswith("test_")][part - 1::parts]
            jobs = [(n, pool.submit(getattr(tests, n))) for n in names]
            for name, job in jobs:
                try:
                    job.result()
                    print("ok   ", name)
                except Exception as e:
                    failed += 1
                    print("CHYBA", name, type(e).__name__, str(e)[:600])
    finally:
        shutil.rmtree(tests.tmp, ignore_errors=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    if len([a for a in sys.argv if not a.startswith("--cast=")]) not in (5, 7):
        sys.exit(__doc__)
    main(sys.argv[1:])
