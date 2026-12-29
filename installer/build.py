#!/usr/bin/env python3
"""Sestaví instalátor.

    python3 installer/build.py vpk    build/installer/cestina-vita.vpk, potřebuje VitaSDK s libvita2d
    python3 installer/build.py host   build/installer/host.exe pro tools/test_installer.py, potřebuje gcc

Očekává:
    vendor/sqlite-amalgamation-3550000/  https://sqlite.org/2026/sqlite-amalgamation-3550000.zip
    vendor/zlib-1.4/                     https://zlib.net/zlib-1.4.tar.gz (jen pro host)
    VITASDK                              proměnná prostředí, jinak vendor/vitasdk
"""
import os
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import names_inject  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace(os.sep, "/")
SRC = ROOT + "/installer"
OUT = ROOT + "/build/installer"
SQLITE = ROOT + "/vendor/sqlite-amalgamation-3550000"
ZLIB = ROOT + "/vendor/zlib-1.4"
TITLE_ID, VERSION, TITLE = "VCZE00001", "01.02", "Čeština pro PS Vita"
SQLITE_FLAGS = ("-DSQLITE_OS_OTHER=1 -DSQLITE_THREADSAFE=0 -DSQLITE_TEMP_STORE=3 -DSQLITE_DEFAULT_MEMSTATUS=0 "
                "-DSQLITE_OMIT_LOAD_EXTENSION -DSQLITE_OMIT_WAL -DSQLITE_OMIT_SHARED_CACHE "
                "-DSQLITE_OMIT_DEPRECATED -DSQLITE_DQS=0").split()
LOGIC = ["core.c", "appdb.c", "install.c"]
WARN = ["-std=gnu99", "-Wall", "-Wextra", "-Werror"]


def run(*args):
    subprocess.run(args, check=True)


def pack():
    run(sys.executable, ROOT + "/tools/build_pack.py", ROOT + "/translations", OUT + "/preklad.bin", ROOT + "/original/3.60")


def compile_all(cc, jobs, directory):
    os.makedirs(directory, exist_ok=True)

    def one(job):
        src, flags = job
        obj = "%s/%s.o" % (directory, os.path.basename(src))
        run(cc, *flags, "-c", src, "-o", obj)
        return obj
    with ThreadPoolExecutor(6) as pool:
        return list(pool.map(one, jobs))


def set_title(path):
    """Název zapíšeme sami v UTF-8, vita-mksfoex na Windows dostane argumenty v místním kódování."""
    with open(path, "rb") as f:
        buf = bytearray(f.read())
    data = TITLE.encode("utf-8") + b"\0"
    done = 0
    for key, pos, start, max_len in names_inject.sfo_entries(bytes(buf)):
        if key in ("TITLE", "STITLE"):
            assert len(data) <= max_len, (key, max_len)
            buf[start:start + max_len] = data.ljust(max_len, b"\0")
            struct.pack_into("<I", buf, pos + 4, len(data))
            done += 1
    assert done == 2
    with open(path, "wb") as f:
        f.write(buf)


def host():
    pack()
    include = ["-I" + ZLIB, "-I" + SQLITE]
    jobs = [("%s/src/%s" % (SRC, n), WARN + ["-O1", "-g"] + include) for n in LOGIC]
    jobs += [("%s/test/%s" % (SRC, n), WARN + ["-O1", "-g"] + include) for n in ("host.c", "io_host.c")]
    jobs += [("%s/%s.c" % (ZLIB, n), ["-O2"]) for n in
             "adler32 crc32 compress uncompr deflate inflate inftrees inffast trees zutil".split()]
    jobs.append((SQLITE + "/sqlite3.c", ["-O1"] + SQLITE_FLAGS))
    run("gcc", *compile_all("gcc", jobs, OUT + "/obj-host"), "-o", OUT + "/host.exe")


def vpk():
    sdk = os.environ.get("VITASDK", ROOT + "/vendor/vitasdk").replace(os.sep, "/")
    exe = ".exe" if os.name == "nt" else ""

    def tool(name):
        return "%s/bin/%s%s" % (sdk, name, exe)
    pack()
    jobs = [("%s/src/%s" % (SRC, n), WARN + ["-O2", "-I" + SQLITE]) for n in LOGIC + ["io_vita.c", "main.c"]]
    jobs.append((SQLITE + "/sqlite3.c", ["-O2"] + SQLITE_FLAGS))
    objects = compile_all(tool("arm-vita-eabi-gcc"), jobs, OUT + "/obj-vita")
    libs = ("vita2d freetype bz2 png16 jpeg z m c SceGxm_stub SceDisplay_stub SceCtrl_stub ScePvf_stub ScePgf_stub "
            "SceSysmodule_stub SceCommonDialog_stub SceAppMgr_stub SceAppUtil_stub ScePower_stub SceShellSvc_stub").split()
    elf, velf, eboot, sfo = (OUT + "/" + n for n in ("app.elf", "app.velf", "eboot.bin", "param.sfo"))
    run(tool("arm-vita-eabi-gcc"), "-Wl,-q", *objects, "-Wl,--start-group", *["-l" + n for n in libs],
        "-Wl,--end-group", "-o", elf)
    run(tool("vita-elf-create"), elf, velf)
    # bez -s vznikne „unsafe“ eboot: potřebuje číst vs0: a zapisovat do ur0:
    run(tool("vita-make-fself"), "-c", velf, eboot)
    run(tool("vita-mksfoex"), "-s", "APP_VER=" + VERSION, "-s", "TITLE_ID=" + TITLE_ID, "-s", "STITLE=" + "x" * 51, "x", sfo)
    set_title(sfo)
    art = SRC + "/sce_sys/"
    files = {OUT + "/preklad.bin": "preklad.bin", SRC + "/plugin/vshPatch.skprx": "vshPatch.skprx",
             SRC + "/plugin/LICENSE.vshPatch": "LICENSE.vshPatch", SRC + "/flag.rgba": "flag.rgba"}
    for name in ("icon0.png", "livearea/contents/bg.png", "livearea/contents/startup.png", "livearea/contents/template.xml"):
        files[art + name] = "sce_sys/" + name
    args = [a for src, dst in files.items() for a in ("-a", "%s=%s" % (os.path.relpath(src).replace(os.sep, "/"), dst))]
    run(tool("vita-pack-vpk"), "-s", sfo, "-b", eboot, *args, OUT + "/cestina-vita.vpk")
    print(OUT + "/cestina-vita.vpk", os.path.getsize(OUT + "/cestina-vita.vpk"), "bajtů")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("vpk", "host"):
        sys.exit(__doc__)
    os.makedirs(OUT, exist_ok=True)
    {"vpk": vpk, "host": host}[sys.argv[1]]()
