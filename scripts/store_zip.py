"""Build the small store app (src/store) and package it as <title ID>.zip, the format the PS5 stores install.

    python3 scripts/store_zip.py [--test]

Needs LLVM 18, ps5-kit (PS5_KIT, or ~/ps5-kit) and ps5-native-tool (builder/build.py sets them up).
The zip never holds game code, and nothing from title-local/. --test makes a copy with its own title ID and name, so it can be
tried on a console that already has the game.
"""
import argparse
import hashlib
import glob
import json
import os
import struct
import subprocess
import sys
import zipfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.environ.get("PS5_KIT") or os.path.expanduser("~/ps5-kit")
TEST_ID = "PPSA99332"
LLVM = os.environ.get("LLVM_BIN") or next(d for d in ("/opt/homebrew/opt/llvm@18/bin", "/usr/lib/llvm-18/bin") if os.path.isdir(d))


def rgba(path):
    """The pixels of an 8-bit RGB PNG, as red, green, blue, 255."""
    with open(path, "rb") as f:
        data = f.read()
    at, packed = 8, b""
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + size]
        if kind == b"IHDR":
            width, height, depth, color, _, _, interlace = struct.unpack(">IIBBBBB", body)
            if (depth, color, interlace) != (8, 2, 0):
                raise SystemExit("%s: has to be a plain 8-bit RGB PNG" % path)
        elif kind == b"IDAT":
            packed += body
        at += size + 12
    raw, stride = zlib.decompress(packed), width * 3
    before, out = bytearray(stride), bytearray(b"\xff" * (width * height * 4))
    for y in range(height):
        mode, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride) if mode else ():
            left, up, corner = (line[i - 3], before[i], before[i - 3]) if i > 2 else (0, before[i], 0)
            if mode == 1:
                guess = left
            elif mode == 2:
                guess = up
            elif mode == 3:
                guess = (left + up) // 2
            else:
                p = left + up - corner
                a, b, c = abs(p - left), abs(p - up), abs(p - corner)
                guess = left if a <= b and a <= c else up if b <= c else corner
            line[i] = (line[i] + guess) & 255
        for channel in range(3):
            out[y * width * 4 + channel:(y + 1) * width * 4:4] = line[channel::3]
        before = line
    return bytes(out)


args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
args.add_argument("--test", action="store_true", help="use the title ID %s" % TEST_ID)
args = args.parse_args()


def build():
    """Compile and link src/store in the way the kit links a game, without any of its objects. Returns the eboot.bin."""
    kit, out = os.path.join(KIT, "kit"), os.path.join(ROOT, "work", "store")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(kit, "kit.json")) as f:
        info = json.load(f)
    place = lambda flags: [a.replace("{kit}", kit) for a in flags]
    objects = []
    for source in sorted(glob.glob(os.path.join(ROOT, "src", "store", "*.c"))):
        objects.append(os.path.join(out, os.path.basename(source)[:-2] + ".o"))
        subprocess.run([os.path.join(LLVM, "clang")] + place(info["target_flags"]) + ["-march=znver2", "-std=c17", "-O2", "-Wall",
                       "-Wextra", "-Werror", "-c", source, "-o", objects[-1]], check=True)
    sdk = os.path.join(kit, "sdk", "target", "lib")
    libs = [os.path.join(sdk, n) for n in ("libc++.a", "libc++abi.a", "libunwind.a", "libps5platform.a")]
    elf, native = os.path.join(out, "store.elf"), os.path.join(ROOT, "tools", "bin", "ps5-native-tool")
    if sys.platform == "linux":
        native = os.path.join(KIT, "tools", "bin", "ps5-native-tool")
    native = os.environ.get("PS5_NATIVE_TOOL") or native
    subprocess.run([os.path.join(LLVM, "ld.lld"), "-m", "elf_x86_64", "-pie", "--eh-frame-hdr", "-z", "max-page-size=0x4000", "-mllvm",
                    "-emulated-tls"] + place(info["link"]["script"]) + ["-L", sdk] + place(info["link"]["flags"]) +
                   ["--version-script", os.path.join(kit, "link", "native", "app-symbols.map"), "--exclude-libs=ALL", "--gc-sections",
                    "-e", "_start", "-o", elf, os.path.join(kit, "obj", "app_crt.o")] + objects + ["--start-group"] + libs +
                   [os.path.join(kit, "lib", "libclang_rt.builtins-x86_64.a"), "--end-group", "--as-needed"] +
                   sorted(glob.glob(os.path.join(sdk, "*.so"))) + ["--hash-style=gnu"], check=True)
    middle, eboot = os.path.join(out, "eboot.elf"), os.path.join(out, "eboot.bin")
    subprocess.run([native, "link", "--in", elf, "--out", middle, "--stub-dir", sdk, "--module-sdk", "0x02000009",
                    "--companion-sdk", "0x08050001", "--file-name", "eboot.elf"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([native, "self", "--sign", "--in", middle, "--out", eboot, "--magic", "0x1D3D154F"], check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run([native, "self", "--inspect", "--file", eboot], check=True)
    return read(eboot)


def read(*path):
    with open(os.path.join(*path), "rb") as f:
        return f.read()


param = json.loads(read(ROOT, "title", "sce_sys", "param.json"))
if args.test:
    old = param["titleId"]
    param = json.loads(json.dumps(param).replace(old, TEST_ID).replace(old[4:], TEST_ID[4:]))
    param["localizedParameters"]["en-US"]["titleName"] = "Squid2Recomp store test"
title = param["titleId"]
picture = read(ROOT, "title", "sce_sys", "pic0.dds")
files = {"eboot.bin": build(),
         "sce_module/libc.prx": read(KIT, "kit", "title", "sce_module", "libc.prx"),
         "sce_sys/param.json": (json.dumps(param, indent=2) + "\n").encode(),
         "sce_sys/icon0.png": read(ROOT, "title", "sce_sys", "icon0.png"),
         "sce_sys/pic0.dds": picture, "sce_sys/pic1.dds": picture, "LICENSE": read(ROOT, "LICENSE")}
for name in ("screen", "found", "missing"):
    files[name + ".raw"] = rgba(os.path.join(ROOT, "store", name + ".png"))
if len(files["eboot.bin"]) > 4 << 20:
    raise SystemExit("STOP: this eboot.bin is far too large for the store app. Is it a game build?")

target = os.path.join(ROOT, "dist", "store", title + ".zip")
os.makedirs(os.path.dirname(target), exist_ok=True)
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for name in sorted(files):
        entry = zipfile.ZipInfo("%s/%s" % (title, name), (2026, 1, 1, 0, 0, 0))   # same input, same zip
        entry.compress_type, entry.external_attr = zipfile.ZIP_DEFLATED, 0o100755 << 16
        z.writestr(entry, files[name], compresslevel=9)
print("%s  %.1f MB  sha256 %s" % (target, os.path.getsize(target) / 1e6, hashlib.sha256(read(target)).hexdigest()))
