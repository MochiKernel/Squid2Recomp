#!/usr/bin/env python3
"""Build the PS5 app from your own dump: extract, translate, compile, link, package.

    tools/venv/bin/python scripts/build.py /path/to/dump.nup [--jobs N] [--memory GB] [--lift]

builder/build.py runs this after it has downloaded the tools. The result is in work/out. Everything in work/ is derived from the game: keep it to yourself.
A later build reuses what has not changed; --lift translates the game again.

Other locations, as environment variables: RAIDERS_WORK (the work folder, about 5 GB), PS5_KIT (the folder with kit/ and ref/),
PS5_NATIVE_TOOL, RAIDERS_PYTHON (a Python with the translator's packages), LLVM_BIN (LLVM 18's bin folder).
The "@@stage" lines are for builder/build.py.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(root, "scripts"))
from kit_patches import patched_objects  # noqa: E402

args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
args.add_argument("dump", help="your .nup dump of Splatoon Raiders 1.1.1")
args.add_argument("--jobs", type=int, default=8, help="compiles at once (default 8)")
args.add_argument("--memory", type=float, default=10, metavar="GB", help="memory the compiles may use (default 10)")
args.add_argument("--lift", action="store_true", help="translate the game again")
args = args.parse_args()

linux = sys.platform == "linux"
kit_root = os.environ.get("PS5_KIT") or os.path.join(root, "ps5-kit")
kit = os.path.join(kit_root, "kit")
work = os.path.abspath(os.environ.get("RAIDERS_WORK") or os.path.join(root, "work"))
# on Linux the kit brings its own ps5-native-tool
native = os.environ.get("PS5_NATIVE_TOOL") or os.path.join(kit_root if linux else root, "tools", "bin", "ps5-native-tool")
python = os.environ.get("RAIDERS_PYTHON") or os.path.join(root, "tools", "venv", "bin", "python")
llvm = os.environ.get("LLVM_BIN") or ("/usr/lib/llvm-18/bin" if linux else "/opt/homebrew/opt/llvm@18/bin")
clang, lld, nm, readelf = (os.path.join(llvm, n) for n in ("clang", "ld.lld", "llvm-nm", "llvm-readelf"))
font = os.path.join(root, "title-local", "font.ttf")   # your own, if there is one
if not os.path.exists(font):
    font = os.path.join(root, "title", "font.ttf")
runtime = os.path.join(root, "src", "runtime")
exefs = os.path.join(work, "ns2", "exefs")
gen = os.path.join(work, "lift", "sa", "gen")

TITLE_ID = "PPSA99302"
BUILD_ID = "1bb843983181e7e5ddd590f6cdd217f7e007350c"   # exefs/main of 1.1.1: our hooks use its addresses
BUDGET_MB = 720   # flexibleMemorySize in param.json: the loaded program has to fit in it
SKIP_SHADERS = ["5471940d0782b57d"]   # not drawn: its broken geometry covers the outdoor sky (NOTES.md)

for path, what in ((args.dump, "the dump"), (os.path.join(kit, "kit.json"), "ps5-kit (run builder/build.py)"),
                   (native, "ps5-native-tool (run builder/build.py)"), (python, "the Python packages (run builder/build.py)"),
                   (clang, "LLVM 18"), (lld, "LLD 18"),
                   (font, "title/font.ttf")):
    if not os.path.exists(path):
        sys.exit("STOP: missing %s\n      looked for %s" % (what, path))

# ---- 1. The game's program files
print("@@stage 3", flush=True)
main = os.path.join(exefs, "main")
shutil.rmtree(os.path.join(work, "ns2"), ignore_errors=True)
subprocess.run([python, "-I", "-B", os.path.join(root, "scripts", "extract_exefs.py"), kit, args.dump,
                os.path.join(work, "ns2")], check=True)
with open(main, "rb") as f:
    build_id = f.read(0x60)[0x40:0x54].hex()
if build_id != BUILD_ID:
    sys.exit("STOP: this is another version of the game (build ID %s). Only 1.1.1 is supported" % build_id)

# ---- 2. Translate its ARM code to C
print("@@stage 4", flush=True)
# The translator writes an empty stub for each import the kit lacks. Those that src/runtime defines are dropped below.
ours = set()
for name in sorted(os.listdir(runtime)):
    with open(os.path.join(runtime, name), encoding="utf-8") as f:
        ours.update(re.findall(r"^(?:HLE|REMOVABLE|NOTHING)\((_Z\w+)\)", f.read(), re.M))
with open(os.path.join(kit, "kit.json"), "rb") as f:
    stamp = hashlib.sha256(f.read() + build_id.encode() + " ".join(sorted(ours)).encode()).hexdigest()
lifted = os.path.join(work, "lift", ".done")
done = ""
if os.path.exists(lifted):
    with open(lifted) as f:
        done = f.read()
if done == stamp and not args.lift:
    print("already translated, nothing changed", flush=True)
else:
    if os.path.exists(lifted):
        os.remove(lifted)
    source = os.path.join(work, "kit-src")   # a copy of the translator, so the kit is not changed
    shutil.rmtree(source, ignore_errors=True)
    shutil.copytree(os.path.join(kit, "src"), source)
    emit = os.path.join(source, "third_party", "a64-kit", "lift")
    if not linux:   # the kit's helper library is a Linux program: compile it for this computer
        subprocess.run([os.environ.get("CXX", "clang++"), "-std=c++20", "-O2", "-shared", "-fPIC", "-Wno-everything", "-o",
                        os.path.join(emit, "liba64emit.so"), os.path.join(emit, "a64emit.cpp")], check=True)
    os.makedirs(os.path.join(work, "lift"), exist_ok=True)
    subprocess.run([python, "-I", "-B", "-u", os.path.join(source, "nx2", "lift.py"), "--standalone", "--write",
                    "--exefs", exefs, "--work", os.path.join(work, "lift")], check=True)
    stubs = os.path.join(gen, "a64_stubs.c")
    with open(stubs, encoding="utf-8") as f:
        code = f.readlines()
    with open(stubs, "w", encoding="utf-8") as f:
        f.writelines(line for line in code
                     if not (line.startswith("void imp_") and line[len("void imp_"):].split("(")[0] in ours))
    with open(lifted, "w") as f:
        f.write(stamp)

# ---- 3. Compile and link
print("@@stage 5", flush=True)
sys.path.insert(0, os.path.join(kit_root, "ref"))
import pipeline  # noqa: E402

with open(os.path.join(kit, "kit.json")) as f:
    info = json.load(f)
info["title_id"] = TITLE_ID
info["objects"] = patched_objects(kit, info["objects"], os.path.join(work, "runtime"), readelf)

# Functions of the kit and the game that src/runtime stands in front of.
ADD_REVERB = "_ZN2nn5audio14AddI3dl2ReverbEPNS0_19AudioRendererConfigEPNS0_15I3dl2ReverbTypeEPvmPNS0_"
WRAP = {
    "watch_hle.c": ["hos_vcore_away"],
    "exit_hle.c": ["sceSystemServiceLoadExec"],
    "log_hle.c": ["hos_log"],
    "save_hle.c": ["ps5_klog_capture_stderr"],
    "pool_hle.c": ["hos_gpu_pools"],
    "ndsr_hle.c": ["f_810b94a0", "f_810b9870"],
    "res_hle.c": ["imp__ZN2nn2oe23GetCurrentGraphicsScaleEv"],
    "ngc_hle.c": ["f_854adee0", "f_854aed50", "f_854ade20", "f_854ae760"],
    "gyro_hle.c": ["hos_sdl_pad_has_sensor", "hos_sdl_pad_sensor_enable", "hos_sdl_pad_sensor"],
    "audio_hle.c": ["imp_" + s for s in (
        "_ZN2nn5audio14IsAuxRemovableEPKNS0_7AuxTypeE",
        "_ZN2nn5audio13ReleaseSubMixEPNS0_19AudioRendererConfigEPNS0_10SubMixTypeE",
        "_ZN2nn5audio15ReleaseFinalMixEPNS0_19AudioRendererConfigEPNS0_12FinalMixTypeE",
        "_ZN2nn5audio15ReleaseSplitterEPNS0_19AudioRendererConfigEPNS0_12SplitterTypeE",
        "_ZN2nn5audio9RemoveAuxEPNS0_19AudioRendererConfigEPNS0_7AuxTypeEPNS0_10SubMixTypeE",
        "_ZN2nn5audio9RemoveAuxEPNS0_19AudioRendererConfigEPNS0_7AuxTypeEPNS0_12FinalMixTypeE",
        "_ZN2nn5audio13AcquireSubMixEPNS0_19AudioRendererConfigEPNS0_10SubMixTypeEii",
        ADD_REVERB + "10SubMixTypeEi",
        ADD_REVERB + "12FinalMixTypeEi")],
}
info["link"]["flags"] = info["link"]["flags"] + ["--wrap=" + s for names in WRAP.values() for s in names]

try:
    # The kit's own -O1 is kept: the program has to stay under BUDGET_MB. Finished objects are reused.
    objects = pipeline.compile_game(kit, info, work, gen, clang, jobs=args.jobs, memory_gb=args.memory)
    place = lambda a: a.replace("{kit}", kit).replace("{rt64}", os.path.join(work, "rt64")).replace("{gen}", gen)
    flags = [place(a) for a in info["target_flags"] + info["game_flags"]]
    for name in sorted(os.listdir(runtime)):
        if name.endswith("_hle.c"):
            obj = os.path.join(work, "runtime", name[:-2] + ".o")
            subprocess.run([clang] + flags + ["-O2", "-I" + os.path.join(kit, "src", "host"), "-c",
                                              os.path.join(runtime, name), "-o", obj], check=True)
            objects.append(obj)
    print("@@stage 6", flush=True)
    elf = pipeline.link(kit, info, work, objects, lld, nm)
except pipeline.Stop as error:
    sys.exit("STOP: %s" % error)

total = 0
for line in subprocess.run([readelf, "-l", "-W", elf], capture_output=True, text=True, check=True).stdout.splitlines():
    part = line.split()
    if part and part[0] == "LOAD":
        total += int(part[5], 16)
total /= 1048576
print("the program loads as %.1f MB, the limit is %d MB" % (total, BUDGET_MB))
if total >= BUDGET_MB:
    sys.exit("STOP: the program is too large to load")

# ---- 4. Package
out = os.path.join(work, "out")
try:
    app = pipeline.title(kit, info, work, elf, native, out, "base")
except pipeline.Stop as error:
    sys.exit("STOP: %s" % error)
param = os.path.join(app, "sce_sys", "param.json")
with open(os.path.join(root, "title", "sce_sys", "param.json")) as f:
    ours = json.load(f)
own_name = os.path.join(root, "title-local", "title-name.txt")   # your own name for the tile, if you want one
if os.path.exists(own_name):
    with open(own_name, encoding="utf-8") as f:
        ours["localizedParameters"]["en-US"]["titleName"] = f.read().strip()
with open(param, encoding="utf-8") as f:
    ours["attribute3"] = json.load(f)["attribute3"]
with open(param, "w", encoding="utf-8") as f:
    json.dump(ours, f, indent=2)
# Home screen art: ours first, then whatever is in title-local/sce_sys. pic1 is the same wallpaper as pic0 unless you add one.
art = os.path.join(app, "sce_sys")
for name in ("icon0.png", "pic0.dds"):
    shutil.copyfile(os.path.join(root, "title", "sce_sys", name), os.path.join(art, name))
personal = os.path.join(root, "title-local", "sce_sys")
if os.path.isdir(personal):
    shutil.copytree(personal, art, dirs_exist_ok=True)
if not os.path.exists(os.path.join(personal, "pic1.dds")):
    shutil.copyfile(os.path.join(art, "pic0.dds"), os.path.join(art, "pic1.dds"))
shutil.copyfile(font, os.path.join(app, "font.ttf"))

# The runtime reads hookshot_test_env.txt INSTEAD of longshot_env.txt, so it holds the kit's profile and our lines.
with open(os.path.join(app, "longshot_env.txt"), encoding="utf-8") as f:
    env = f.read()
env = env.replace("RX_VK_TEX_MAX_DIM=512", "RX_VK_TEX_MAX_DIM=1024").replace("RX_VK_TEX_SKIP_MB=2\n", "RX_VK_TEX_SKIP_MB=16\n")
env += """\
HOS_PS5_NUP=/data/splatoon/%s
HOS_GAME_INTERVAL=1
# shaders that are not drawn, one ID per line; read again while the game runs
RX_VK_SKIP_FILE=/data/splatoon/skip.txt
# real pixel counts: without them the game thinks the player always stands in enemy ink
RX_VK_OCC_QUERIES=2
RX_VK_ASYNC=1
RX_VK_FRAMEGEN=0
# load each program when the game makes it; the kit can switch to loading all of them before the title, over a minute each time
RX_VK_LOAD=create
# picture: 1 = handheld mode; the display size; the most lines the 3D is drawn at (1440 is lighter)
HOS_HANDHELD=0
HOS_PS5_DISPLAY=2560x1440
HOS_DOCKED_LINES=2160
HOS_RES_TIER=0
RX_VK_UPSCALE_LOG=1
RX_VK_EXPOSURE_LOG=1
""" % os.path.basename(args.dump)
with open(os.path.join(app, "hookshot_test_env.txt"), "w", encoding="utf-8", newline="\n") as f:
    f.write(env)
data = os.path.join(out, "splatoon")
os.makedirs(data, exist_ok=True)
with open(os.path.join(data, "skip.txt"), "w", newline="\n") as f:
    f.write("\n".join(SKIP_SHADERS) + "\n")
print("done. Copy to the PS5:\n  %s  ->  /data/homebrew/%s\n  %s  ->  /data/splatoon/skip.txt\n  %s  ->  /data/splatoon/%s"
      % (app, TITLE_ID, os.path.join(data, "skip.txt"), args.dump, os.path.basename(args.dump)))
