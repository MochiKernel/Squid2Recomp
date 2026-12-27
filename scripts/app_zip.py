#!/usr/bin/env python3
"""Make the app that people install: the runtime without any game code, as dist/release/PPSA99302.zip.

    python3 scripts/app_zip.py [--test]

The game's code comes from Mochi Builder on the player's own PS5 (https://github.com/MochiKernel/MochiBuilder). This needs a finished
scripts/build.py on this computer, because the names that connect the two parts are read from its objects, and MochiBuilder beside this
folder (or MOCHI_BUILDER) with its Builder built. --test makes a second app, PPSA99335, with saves of its own.

work/split keeps what is made on the way. One file there, game_code.so, is made from the game: it is only linked to learn its names, and
deleted again. The zip is checked: nothing of the game may be in it.
"""
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from settings import settings  # noqa: E402

BUILDER = os.path.abspath(os.environ.get("MOCHI_BUILDER") or os.path.join(ROOT, "..", "MochiBuilder"))
KIT = os.path.join(os.environ.get("PS5_KIT") or os.path.expanduser("~/ps5-kit"), "kit")
LLVM = os.environ.get("LLVM_BIN") or next(d for d in ("/opt/homebrew/opt/llvm@18/bin", "/usr/lib/llvm-18/bin") if os.path.isdir(d))
NATIVE = os.environ.get("PS5_NATIVE_TOOL") or os.path.join(ROOT, "tools", "bin", "ps5-native-tool")
ZSTD = os.environ.get("ZSTD") or "/opt/homebrew/opt/zstd"
SKIP_SHADERS = ["5471940d0782b57d"]   # as in scripts/build.py
TEST = "--test" in sys.argv
TITLE_ID, DATA = ("PPSA99335", "/data/splatoon-test") if TEST else ("PPSA99302", "/data/splatoon")
WORK, SPLIT = os.path.join(ROOT, "work"), os.path.join(ROOT, "work", "split")
os.makedirs(SPLIT, exist_ok=True)
at = lambda name: os.path.join(SPLIT, name)
tool = lambda name: os.path.join(LLVM, name)


def run(*command):
    r = subprocess.run(command, capture_output=True, text=True)
    if r.returncode:
        sys.exit("STOP: %s\n%s" % (" ".join(command)[:200], (r.stdout + r.stderr)[-4000:]))
    return r.stdout


def response(name, arguments):
    with open(at(name), "w") as f:
        f.writelines('"%s"\n' % a.replace("\\", "\\\\").replace('"', '\\"') for a in arguments)
    return "@" + at(name)


with open(os.path.join(KIT, "kit.json")) as f:
    info = json.load(f)
place = lambda a: a.replace("{kit}", KIT).replace("{rt64}", os.path.join(WORK, "rt64")).replace("{gen}", os.path.join(WORK, "lift", "sa", "gen"))
target, game_flags = [place(a) for a in info["target_flags"]], [place(a) for a in info["target_flags"] + info["game_flags"]]

# ---- 1. The finished link, taken apart: the game's objects and the runtime's
with open(os.path.join(WORK, "link", "link.rsp")) as f:
    link = [line.rstrip("\n")[1:-1] for line in f]
of_game = lambda a: "/work/obj/" in a
game = [a for a in link if of_game(a)]
host = [a for a in link if a.endswith(".o") and not of_game(a)]
wraps = [a for a in link if a.startswith("--wrap=f_")]


def names(path):
    given, wanted = set(), set()
    for line in run(tool("llvm-nm"), path).splitlines():
        part = line.split()
        if len(part) >= 2 and len(part[-2]) == 1:
            (wanted if part[-2] in "Uwv" else given if part[-2].isupper() else set()).add(part[-1])
    return given, wanted


with concurrent.futures.ThreadPoolExecutor(8) as pool:
    in_game, in_host = list(pool.map(names, game)), list(pool.map(names, host))
game_has = set().union(*(g for g, _ in in_game))
host_has, host_wants = (set().union(*(n[i] for n in in_host)) for i in (0, 1))
host_wants |= {n[7:] for n in host_wants if n.startswith("__real_")}
to_host = sorted((host_wants & game_has) - host_has - {"a64_dirty"})
weak = sorted((game_has & host_has) - set(to_host))   # weak in the game's a64_rt.c: the runtime's own win

# ---- 2. What Mochi Builder needs: a64_rt.c without the page marks, which are in the runtime, and how to link game_code.so
with open(os.path.join(WORK, "rt64", "a64_rt.c")) as f:
    text, count = re.subn(r"^uint8_t a64_dirty\[A64_DIRTY_PAGES\];.*$", "", f.read(), flags=re.M)
if count != 1:
    sys.exit("STOP: a64_rt.c is not as it was")
with open(at("a64_rt.c"), "w") as f:
    f.write(text)
run(tool("clang"), *game_flags, "-c", at("a64_rt.c"), "-o", at("a64_rt.o"))
game = sorted(at("a64_rt.o") if os.path.basename(a) == "game_a64_rt.o" else a for a in game)
with open(at("game.map"), "w") as f:
    f.write("{\n    global:\n%s    local: *;\n};\n" % "".join("        %s;\n" % n for n in to_host + weak))
run(tool("ld.lld"), response("game.rsp", [
    "-m", "elf_x86_64", "-shared", "-z", "max-page-size=0x4000", "-z", "norelro", "-T", os.path.join(ROOT, "src", "split", "game.ld"),
    "--version-script", at("game.map"), "--hash-style=sysv", "--gc-sections", "--strip-debug", "--build-id=none", "-z", "undefs"] + wraps +
    ["-o", at("game_code.so")] + game))
from_host = sorted({line.split()[-1] for line in run(tool("llvm-nm"), "-D", "--undefined-only", at("game_code.so")).splitlines()} | set(weak))
os.remove(at("game_code.so"))
print("the game takes %d names from the runtime and gives %d" % (len(from_host), len(to_host)))

# ---- 3. The table that connects them
function, size = {}, {}
for path in game:
    if re.search(r"hos_image|a64_rt", path):
        for line in run(tool("llvm-readelf"), "-sW", path).splitlines():
            part = line.split()
            if len(part) == 8 and part[7] in to_host:
                function[part[7]], size[part[7]] = part[3] == "FUNC", int(part[2], 0)
function.update({n: True for n in to_host if n.startswith("f_")})
if set(function) != set(to_host):
    sys.exit("STOP: what are %s?" % sorted(set(to_host) - set(function)))
room = {n: max(size.get(n, 0), 256 if n in ("hos_module_init", "hos_module_name", "hos_main_build_id") else 8) for n in to_host}
with open(at("link_table.s"), "w") as f:
    w = f.write
    w('.section .rodata.names,"a",@progbits\n')
    for i, n in enumerate(from_host):
        w('.Le%d: .asciz "%s"\n' % (i, n))
    for i, n in enumerate(to_host):
        w('.Li%d: .asciz "%s"\n' % (i, n))
    w('.section .data.rel.ro.game,"aw",@progbits\n.balign 16\n.globl game_exports\ngame_exports:\n')
    for i, n in enumerate(from_host):
        w("    .quad .Le%d, %s\n" % (i, n))
    w(".globl game_imports\ngame_imports:\n")
    for i, n in enumerate(to_host):
        w("    .quad .Li%d, %s\n    .long %d, %d\n" % (i, "slot_" + n if function[n] else n, 8 if function[n] else room[n], function[n]))
    w('.section .rodata.counts,"a",@progbits\n.balign 4\n.globl game_export_count\ngame_export_count: .long %d\n' % len(from_host))
    w(".globl game_import_count\ngame_import_count: .long %d\n" % len(to_host))
    for n in to_host:
        if function[n]:
            w('.section .bss.slot_%s,"aw",@nobits\n.balign 8\nslot_%s: .zero 8\n' % (n, n))
            w('.section .text.%s,"ax",@progbits\n.balign 16\n.globl %s\n.type %s,@function\n%s: jmpq *slot_%s(%%rip)\n' % ((n,) * 5))
        else:
            w('.section .bss.%s,"aw",@nobits\n.balign 16\n.globl %s\n.type %s,@object\n%s: .zero %d\n' % (n, n, n, n, room[n]))
    w('.section .bss.a64_dirty,"aw",@nobits\n.balign 64\n.globl a64_dirty\n.type a64_dirty,@object\na64_dirty: .zero %d\n' % (1 << 27))
run(tool("clang"), "-target", "x86_64-sie-ps5", "-c", at("link_table.s"), "-o", at("link_table.o"))

# ---- 4. The runtime with the loader
objects = [at("link_table.o")]
ours = [os.path.join(ROOT, "src", "split", n) for n in ("game_loader.c", "game_loader_ps5.c", "game_files_ps5.c")]
theirs = [os.path.join(BUILDER, *n) for n in (("builder", "nup.c"), ("app", "ui.c"), ("app", "draw.c"), ("app", "screen.c"))]
for source in ours + theirs:
    objects.append(at(os.path.basename(source)[:-2] + ".o"))
    run(tool("clang"), *target, "-march=znver2", "-O2", "-Wall", "-Wextra", "-Werror", "-ffunction-sections", "-fdata-sections",
        '-DDATA_DIR="%s"' % DATA, '-DTITLE_ID="%s"' % TITLE_ID, "-iquote", os.path.join(BUILDER, "app"), "-iquote", os.path.join(BUILDER, "builder"),
        "-I", os.path.join(ZSTD, "include"), "-c", source, "-o", objects[-1])
run(tool("clang"), *game_flags, "-O2", "-I" + os.path.join(KIT, "src", "host"), '-DDATA_DIR="%s"' % DATA, "-c",
    os.path.join(ROOT, "src", "runtime", "save_hle.c"), "-o", at("save_hle.o"))
new = [a for a in link if not of_game(a) and not a.startswith(("-Map=", "--wrap=f_"))]
new[new.index("-o") + 1] = at("runtime.elf")
new = [at("save_hle.o") if a.endswith("/save_hle.o") else a for a in new]
first = next(i for i, a in enumerate(new) if a.endswith(".a"))
run(tool("ld.lld"), response("runtime.rsp", ["--wrap=main", "--strip-debug"] + wraps + new[:first] + objects + new[first:]))
with open(os.path.join(KIT, "link", "exported.txt")) as f:
    exported = set(f.read().split())
missing = {line.split()[-1].split("@")[0] for line in run(tool("llvm-nm"), "-D", "--undefined-only", at("runtime.elf")).splitlines()} - exported
if missing:
    sys.exit("STOP: no module of the PS5 has " + " ".join(sorted(missing)[:30]))

# ---- 5. The app
app = os.path.join(ROOT, "dist", "release", TITLE_ID)
shutil.rmtree(app, ignore_errors=True)
shutil.copytree(os.path.join(KIT, "title"), app, ignore=shutil.ignore_patterns(".*"))
run(NATIVE, "link", "--in", at("runtime.elf"), "--out", at("eboot.elf"), "--stub-dir", os.path.join(KIT, "sdk", "target", "lib"),
    "--stub", os.path.join(KIT, "lib", "stubs", "libSceAgc.so"), "--stub", os.path.join(KIT, "lib", "stubs", "libSceAgcDriver.so"),
    "--module-sdk", "0x02000009", "--companion-sdk", "0x08050001", "--file-name", "eboot.elf")
run(NATIVE, "self", "--sign", "--in", at("eboot.elf"), "--out", os.path.join(app, "eboot.bin"), "--magic", "0x1D3D154F")
os.remove(at("eboot.elf"))
with open(os.path.join(ROOT, "title", "sce_sys", "param.json")) as f:
    param = json.load(f)
if TEST:
    param.update(titleId=TITLE_ID, conceptId=TITLE_ID[4:], contentId="UP9000-%s_00-SQUIDTWORECOMP00" % TITLE_ID)
    param["localizedParameters"]["en-US"]["titleName"] = "Squid2Recomp test"
with open(os.path.join(app, "sce_sys", "param.json"), "w") as f:
    json.dump(param, f, indent=2)
own = lambda name: os.path.join(ROOT, "title", name)
for source, to in ((own("sce_sys/icon0.png"), "sce_sys/icon0.png"), (own("sce_sys/pic0.dds"), "sce_sys/pic0.dds"), (own("sce_sys/pic0.dds"), "sce_sys/pic1.dds"),
                   (own("font.ttf"), "font.ttf"), (own("font-LICENSE.txt"), "font-LICENSE.txt"), (os.path.join(ROOT, "LICENSE"), "LICENSE"),
                   (os.path.join(BUILDER, "app", "font", "Montserrat-OFL.txt"), "font.raw-LICENSE.txt"), (os.path.join(KIT, "NOTICE.md"), "NOTICE-ps5-kit.md")):
    shutil.copyfile(source, os.path.join(app, to))
run(sys.executable, os.path.join(BUILDER, "app", "font.py"), os.path.join(app, "font.raw"))
with open(os.path.join(app, "README.txt"), "w") as f:
    f.write("Squid2Recomp by MochiKernel, GPL-3.0. Source and credits: https://github.com/MochiKernel/Squid2Recomp\n"
            "This app holds no game code and no game files. Mochi Builder makes the game's code from your own copy, on your PS5.\n")
with open(os.path.join(app, "skip.txt"), "w") as f:
    f.write("\n".join(SKIP_SHADERS) + "\n")
sys.path.insert(0, os.path.join(BUILDER, "builder"))
import port  # noqa: E402
port.recipe("splatoon-raiders", ROOT, SPLIT, os.path.join(app, "mochi"))
profile = os.path.join(WORK, "out", "PPSA99302", "longshot_env.txt")
with open(profile) as f, open(os.path.join(app, "hookshot_test_env.txt"), "w") as to:
    to.write(settings(f.read(), "/app0/skip.txt"))
shutil.copyfile(profile, os.path.join(app, "longshot_env.txt"))

# ---- 6. Nothing of the game may be in it, and the same input gives the same zip
files = sorted(os.path.relpath(os.path.join(d, n), app) for d, _, found in os.walk(app) for n in found)
if any(re.search(r"\.nup$|game_code|image\.bin|\.o$|/code_\d", n) for n in files) or os.path.getsize(os.path.join(app, "eboot.bin")) > 60 << 20:
    sys.exit("STOP: something of the game is in the app")
archive = app + ".zip"
with zipfile.ZipFile(archive, "w") as z:
    for name in files:
        entry = zipfile.ZipInfo("%s/%s" % (TITLE_ID, name), (2026, 1, 1, 0, 0, 0))
        entry.compress_type, entry.external_attr = zipfile.ZIP_DEFLATED, 0o100755 << 16
        with open(os.path.join(app, name), "rb") as f:
            data = f.read()
        if os.path.expanduser("~").encode() in data:
            sys.exit("STOP: a folder of this computer is in " + name)
        z.writestr(entry, data, compresslevel=9)
with open(archive, "rb") as f:
    print("%s: %d files, %.1f MB, SHA-256 %s" % (archive, len(files), os.path.getsize(archive) / 1e6, hashlib.sha256(f.read()).hexdigest()))
