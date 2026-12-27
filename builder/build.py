#!/usr/bin/env python3
"""Builder engine: from one .nup file to a folder ready for the PS5, in a single command.

    python3 builder/build.py <dump.nup>          build everything (finished steps are not repeated)
    python3 builder/build.py --check <dump.nup>  check only, nothing is written

Uses plain Python only (stdlib). The UI (builder/app.py) runs the same command and reads the "@@" lines:
    @@step <n> <total> <name>   @@progress <done> <total>   @@check {json}   @@done <folder>   @@error <text>
All output stays in work/ and dist/ (both ignored by Git): it is derived from the game, do not share it."""
import argparse
import fcntl
import hashlib
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK, DIST = os.path.join(ROOT, "work"), os.path.join(ROOT, "dist")
KIT_URL = "https://github.com/Cloudiny/dkb-ps5-recomp/releases/download/ps5-kit-v1/ps5-kit-v1.tar.zst"
KIT_SHA256 = "57f1c2a98b915eae28435387452bb91979a6b14847ffc9cc42a94903a4596081"
MAC, LINUX = sys.platform == "darwin", sys.platform == "linux"
WSL = LINUX and "microsoft" in platform.release().lower()   # Linux inside Windows
LLVM = os.environ.get("LLVM_BIN") or ("/opt/homebrew/opt/llvm@18/bin" if MAC else "/usr/lib/llvm-18/bin")
BUNDLED = os.environ.get("RAIDERS_PYTHON")   # set by the AppImage: a Python that already has PACKAGES
PACKAGES = ["numpy", "capstone", "lz4", "zstandard"]   # needed by the kit's translator
GAME, VERSION = 0x0400380020056000, 131072   # Splatoon Raiders, 1.1.1
TITLE_ID = "PPSA99302"
NEED_GB = 5
STEPS = ["Checking your computer", "Getting the build tools", "Reading your game", "Translating the game",
         "Compiling", "Linking and packaging", "Preparing the PS5 folder"]


class Stop(Exception):
    pass


def say(text):
    print(text, flush=True)


def step(n):
    say("@@step %d %d %s" % (n, len(STEPS), STEPS[n - 1]))


def run(args, **more):
    """Run one command and pass its lines to the log. scripts/build.py tells the step; the kit's own step lines are left out."""
    proc = subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", **more)
    last = ""
    for line in proc.stdout:
        line = line.rstrip("\n")
        if line.startswith("@@stage "):
            step(int(line.split()[1]))
        elif line.startswith("@@") and not line.startswith("@@progress"):
            pass
        else:
            say(line)
            last = line.strip() or last
    if proc.wait():
        raise Stop("%s failed: %s" % (os.path.basename(next((x for x in args if x.endswith((".py", ".sh"))), args[0])), last[:300]))


# --- checks -----------------------------------------------------------------------------------------------------------
def kit_dir():
    for d in (os.environ.get("PS5_KIT"), os.path.expanduser("~/ps5-kit"), os.path.join(ROOT, "ps5-kit")):
        if d and os.path.exists(os.path.join(d, "kit", "kit.json")):
            return d
    return None


def find_python():
    """The AppImage's Python or Homebrew's: the one that comes with macOS (3.9) is too old for the translator's packages."""
    if BUNDLED:
        return BUNDLED
    for p in ("/opt/homebrew/bin/python3", shutil.which("python3")):
        if p and os.path.exists(p):
            v = subprocess.run([p, "-c", "import sys; print(*sys.version_info[:2])"], capture_output=True, text=True).stdout.split()
            if len(v) == 2 and (int(v[0]), int(v[1])) >= (3, 11):
                return p
    return None


def read_titles(path):
    """{title id: version}; only the .nup header is read. Format: kit/src/nx2/nup.py."""
    with open(path, "rb") as f:
        head = f.read(0xb0)
        if len(head) < 0xb0 or head[:4] != b"NUP\x01":
            raise Stop("This is not a .nup file")
        size = struct.unpack_from("<Q", head, 0x40)[0]
        if size and os.fstat(f.fileno()).st_size < size:
            raise Stop("This .nup file is incomplete. Copy or dump it again")
        count = struct.unpack_from("<I", head, 0x84)[0]
        if count > 64:
            raise Stop("This .nup file could not be read")
        table = f.read(0x40 * count)
    titles = {}
    for i in range(count):
        tid, _, _, _, version = struct.unpack_from("<QIIII", table, 0x40 * i)
        titles[tid] = version
    return titles


def check(nup):
    """List of {name, ok, note, fix}. ok None = missing, but the builder gets it by itself."""
    items = []

    def add(name, ok, note, fix=""):
        items.append({"name": name, "ok": ok, "note": note, "fix": fix})

    llvm = all(os.path.exists(os.path.join(LLVM, t)) for t in ("clang", "ld.lld", "llvm-nm", "llvm-readelf", "llvm-objcopy"))
    if LINUX:
        pc = platform.machine() == "x86_64"
        add("64-bit PC", pc, "Ready (experimental)" if pc else "Only x86-64 computers are supported on Linux")
        # WSL gets half of the computer's memory unless the user changes it
        memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
        add("Memory", memory >= 3.5, "%.0f GB%s" % (memory, "" if memory >= 3.5 else ". The build needs at least 4 GB"
                                                   + (". Raise it in the .wslconfig file on Windows" if WSL else "")))
        missing = [n for n, ok in (("clang-18 lld-18 llvm-18", llvm), ("python3-venv", find_python()), ("zstd", shutil.which("zstd"))) if not ok]
        if not BUNDLED:
            add("Packages", not missing, "Installed" if not missing else "Missing: " + ", ".join(missing),
                "sudo apt install " + " ".join(missing) if missing else "")
        elif not llvm:
            add("Build tools", False, "This AppImage is damaged. Download it again")
    else:
        mac = MAC and platform.machine() == "arm64"
        add("Apple Silicon Mac", mac, "Ready" if mac else "Only Apple Silicon Macs and x86-64 Linux are supported")
        xcode = subprocess.run(["xcode-select", "-p"], capture_output=True).returncode == 0 if MAC else False
        add("Xcode Command Line Tools", xcode, "Installed" if xcode else "Not installed", "" if xcode else "xcode-select --install")
        missing = [n for n, ok in (("llvm@18", llvm), ("python", find_python()),
                                   ("zstd", shutil.which("zstd") or os.path.exists("/opt/homebrew/bin/zstd"))) if not ok]
        add("Homebrew packages", not missing, "Installed" if not missing else "Missing: " + ", ".join(missing),
            "brew install " + " ".join(missing) if missing else "")
    add("ps5-kit", True if kit_dir() else None, "Found" if kit_dir() else "Will be downloaded (about 130 MB)")
    free = shutil.disk_usage(ROOT).free / 1e9
    # a folder that was built before reuses its own space
    built = os.path.exists(os.path.join(WORK, "out", TITLE_ID, "eboot.bin"))
    need = 2 if built else NEED_GB
    add("Free disk space", free >= need, "%.1f GB free, %d GB needed" % (free, need))
    if nup:
        try:
            titles = read_titles(nup)
            if GAME not in titles:
                add("Game file", False, "This is not Splatoon Raiders")
            elif titles[GAME] != VERSION:
                add("Game file", False, "Only version 1.1.1 is supported")
            else:
                add("Game file", True, "Splatoon Raiders 1.1.1")
        except Stop as error:
            add("Game file", False, str(error))
        except OSError as error:
            add("Game file", False, "Could not read the file: %s" % error.strerror)
    return items


# --- steps ------------------------------------------------------------------------------------------------------------
def get_kit():
    if kit_dir():
        return kit_dir()
    target = os.path.join(ROOT, "ps5-kit")
    os.makedirs(target, exist_ok=True)
    packed = os.path.join(target, "ps5-kit-v1.tar.zst")
    say("downloading ps5-kit")
    digest = hashlib.sha256()
    with urllib.request.urlopen(KIT_URL, timeout=60) as r, open(packed + ".part", "wb") as f:
        total, got, told = int(r.headers.get("Content-Length") or 0), 0, -1
        for block in iter(lambda: r.read(1 << 20), b""):
            f.write(block)
            digest.update(block)
            got += len(block)
            if total and got * 100 // total != told:
                told = got * 100 // total
                say("@@progress %d 100" % told)
    if digest.hexdigest() != KIT_SHA256:
        os.remove(packed + ".part")
        raise Stop("The ps5-kit download is damaged. Try again")
    os.replace(packed + ".part", packed)
    # our own pipe: macOS tar's --use-compress-program does not pass -d to zstd
    unzstd = subprocess.Popen([shutil.which("zstd") or "/opt/homebrew/bin/zstd", "-dc", packed], stdout=subprocess.PIPE)
    untar = subprocess.run(["tar", "-xf", "-", "-C", target], stdin=unzstd.stdout)
    unzstd.stdout.close()
    if unzstd.wait() or untar.returncode:
        raise Stop("ps5-kit could not be unpacked")
    os.remove(packed)
    return target


def get_tools(python):
    if BUNDLED:
        return BUNDLED
    venv = os.path.join(ROOT, "tools", "venv", "bin", "python")
    probe = "import " + ", ".join(PACKAGES)
    if not os.path.exists(venv):
        run([python, "-m", "venv", os.path.join(ROOT, "tools", "venv")])
    if subprocess.run([venv, "-I", "-c", probe], capture_output=True).returncode:
        run([venv, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:"] + PACKAGES)
    if not LINUX and not os.path.exists(os.path.join(ROOT, "tools", "bin", "ps5-native-tool")):   # Linux: it comes with the kit
        run(["bash", os.path.join(ROOT, "scripts", "get-native-tool.sh")])
    return venv


def clone(source, target):
    """APFS clone (takes no space) when possible, otherwise a normal copy."""
    shutil.rmtree(target, ignore_errors=True)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if subprocess.run(["cp", "-cR", source, target], capture_output=True).returncode:
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(source, target)


def build(nup):
    step(1)
    os.makedirs(WORK, exist_ok=True)
    only = open(os.path.join(WORK, "builder.lock"), "w")   # released when this process ends
    try:
        fcntl.flock(only, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise Stop("Another build is already running")
    items = check(nup)
    say("@@check " + json.dumps(items))
    bad = [i for i in items if i["ok"] is False]
    if bad:
        raise Stop("%s: %s" % (bad[0]["name"], bad[0]["note"]) + (". Run: " + bad[0]["fix"] if bad[0]["fix"] else ""))

    step(2)
    if MAC:
        os.environ["PATH"] = "/opt/homebrew/bin:" + os.environ.get("PATH", "")
    kit = get_kit()
    python = get_tools(find_python())
    # scripts/build.py does steps 3 to 6: read, translate, compile, link and package
    env = dict(os.environ, PS5_KIT=kit, RAIDERS_PYTHON=python, LLVM_BIN=LLVM, RAIDERS_WORK=WORK)
    env.pop("PS5_NATIVE_TOOL", None)
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    run([python, "-u", "-B", os.path.join(ROOT, "scripts", "build.py"), nup, "--jobs", str(min(8, os.cpu_count() or 4)),
         "--memory", str(max(4, int(memory * 0.63)))], env=env)

    step(7)
    leftover = os.path.join(WORK, "eboot.elf.new")
    if os.path.exists(leftover):
        os.remove(leftover)
    clone(os.path.join(WORK, "out", TITLE_ID), os.path.join(DIST, "data", "homebrew", TITLE_ID))
    clone(os.path.join(WORK, "out", "splatoon"), os.path.join(DIST, "data", "splatoon"))
    with open(os.path.join(DIST, "READ ME FIRST.txt"), "w", encoding="utf-8") as f:
        f.write("Copy the contents of the \"data\" folder into /data on the PS5 (merge, do not replace).\n"
                "Then copy your game file to:\n    /data/splatoon/%s\n\n"
                "These files are made from your own game. Do not share or upload them.\n" % os.path.basename(nup))
    say("@@done " + DIST)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description="Build Squid2Recomp from your own .nup dump")
    a.add_argument("nup")
    a.add_argument("--check", action="store_true", help="check only, build nothing")
    a = a.parse_args()
    try:
        if a.check:
            found = check(os.path.abspath(a.nup))
            say("@@check " + json.dumps(found))
            for i in found:
                say("%-28s %s%s" % (i["name"], i["note"], "   -> " + i["fix"] if i["fix"] else ""))
            sys.exit(any(i["ok"] is False for i in found))
        build(os.path.abspath(a.nup))
    except Stop as error:
        say("@@error %s" % re.sub(r"\s+", " ", str(error)))
        sys.exit(1)
    except OSError as error:
        full = error.errno == 28
        say("@@error %s" % ("The disk is full. Free some space and try again" if full else error))
        sys.exit(1)
