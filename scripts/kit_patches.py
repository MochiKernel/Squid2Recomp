"""Patches for three object files of ps5-kit-v1. The kit is not changed: the patched COPIES go in work/runtime.

Each patch is (section, offset, old bytes, new bytes). If the old bytes are not there the kit is another version: we stop.
"""
import os
import re
import subprocess

NOP = b"\x90"

# The ink counts (occlusion queries). Raiders counts pixels to know whose ink the player stands on, and three shortcuts in the
# renderer gave it wrong answers: the player was always "in enemy ink". See NOTES.md, "Ink".
REPLAY = [
    # occ_visible_ahead writes a made-up 4096 before the real count is known: return at once (push rbp -> ret)
    (".text._ZN5mkwvk12_GLOBAL__N_117occ_visible_aheadEPKmiiPKh", 0x0, "554889e5", "c34889e5"),
    # occ_collect dropped a finished answer when the same address had been asked again: write them all, in order
    (".text._ZN5mkwvk12_GLOBAL__N_115begin_recordingEm", 0x574,
     "4489f1488b8568ffffffc1e106493b440f080f851401000048c1eb0448b8157c4a7fb979379e480fafd848c1eb3289d8c1e0"
     "04480345c0488b38493b7d000f85e8000000488b45c04489f1c1e304c1e106488b441808493b440f380f85cb000000",
     "488b45c048c1eb0448b9157c4a7fb979379e480fafd948c1eb32c1e3044801d8488b38493b7d000f85ff000000eb32"),
    # every report first wrote a placeholder (16 x draws, not 0). For counter type 1 (ink) write only the timestamp. The other
    # types must stay: the game clears its light switches with type 16, and without that every 3D scene is black
    (".text._ZN5mkwvk12_GLOBAL__N_16replayERP17VkCommandBuffer_TRNS_8NvnStateEPKhS7_", 0x3AFC,
     "490fbae7207313498d7e08ba08000000488db424f8000000eb10488db424f0000000ba100000004c89f7",
     "4c89f7488db424f0000000ba100000004183ff017407490fbae720730d4883c7084883c608d1ea909090"),
]

# The renderer has room for 8192 GPU memory pools. Raiders goes past that in the gear menu: the highest addresses fell off the
# list and the pier's floor was not drawn.
MEMORY = [
    # the two lists the pools are read into: 8192 -> 32768 (mov esi, imm32)
    (".text._ZN5mkwvk11memory_syncEv", 0xA61, "be00200000", "be00800000"),
    (".text._ZN5mkwvk12_GLOBAL__N_126refresh_pool_ranges_lockedEv", 0x624, "be00200000", "be00800000"),
    # take_capture: past 8192 page shadows it walks all of them at every capture to free old ones -> 16384 (cmp rcx, imm32)
    (".text._ZN5mkwvk12take_captureENSt3__110unique_ptrINS_12_GLOBAL__N_17CaptureENS0_14default_deleteIS3_EEEEmm", 0x1E93,
     "4881f901200000", "4881f901400000"),
]

PATCHES = {"vk_vk_vk_replay.o": REPLAY, "vk_vk_vk_memory.o": MEMORY}

# Private variables that src/runtime/give_back_hle.c needs, under names of their own.
SHOWN = {"host_ps5_win32_ps5.o": {"free_units": "ps5_free_units", "free_count": "ps5_free_count", "window_lock": "ps5_window_lock"}}

# Weak functions that a file of src/runtime replaces and still calls: the kit's own gets this second name.
SECOND_NAMES = {"vk_vk_vk_shader.o": {"_ZN6Shader6Ampere19LowerToMaxwellRulesENSt3__14spanIKNS0_11InstructionELm18446744073709551615EEE": "kit_lower_rules"}}


def patched_objects(kit, names, out, readelf, objcopy):
    """The kit's object list, with the patched ones replaced by the path of their patched copy."""
    missing = [n for n in list(PATCHES) + list(SHOWN) + list(SECOND_NAMES) if names.count(n) != 1]
    if missing:
        raise SystemExit("STOP: %s is not in the kit's object list" % ", ".join(missing))
    return [patch(kit, n, out, readelf) if n in PATCHES else show(kit, n, out, readelf, objcopy) if n in SHOWN
            else second_name(kit, n, out, readelf, objcopy) if n in SECOND_NAMES else n for n in names]


def second_name(kit, name, out, readelf, objcopy):
    source, target = os.path.join(kit, "obj", name), os.path.join(out, name)
    symbols = [line.split() for line in subprocess.run([readelf, "-sW", source], capture_output=True, text=True, check=True).stdout.splitlines()]
    options = []
    for old, new in SECOND_NAMES[name].items():
        found = [s for s in symbols if len(s) == 8 and s[7] == old and s[3] == "FUNC" and s[4] == "WEAK" and int(s[1], 16) == 0]
        if len(found) != 1:
            raise SystemExit("STOP: %s is not the one from ps5-kit-v1: %s is not there" % (name, old))
        options.append("--add-symbol=%s=.text.%s:0,global,function" % (new, old))   # the function has a section of its own
    os.makedirs(out, exist_ok=True)
    subprocess.run([objcopy] + options + [source, target], check=True)
    return target


def show(kit, name, out, readelf, objcopy):
    source, target = os.path.join(kit, "obj", name), os.path.join(out, name)
    symbols = [line.split() for line in subprocess.run([readelf, "-sW", source], capture_output=True, text=True, check=True).stdout.splitlines()]
    options = []
    for old, new in SHOWN[name].items():
        if sum(len(s) == 8 and s[7] == old and s[4] == "LOCAL" for s in symbols) != 1:
            raise SystemExit("STOP: %s is not the one from ps5-kit-v1: %s is not there" % (name, old))
        options += ["--globalize-symbol=" + old, "--redefine-sym=%s=%s" % (old, new)]
    os.makedirs(out, exist_ok=True)
    subprocess.run([objcopy] + options + [source, target], check=True)
    return target


def patch(kit, name, out, readelf):
    source = os.path.join(kit, "obj", name)
    sections = subprocess.run([readelf, "-SW", source], capture_output=True, text=True, check=True).stdout
    with open(source, "rb") as f:
        data = bytearray(f.read())
    for section, offset, old, new in PATCHES[name]:
        found = re.search(r"\s" + re.escape(section) + r"\s+PROGBITS\s+[0-9a-f]+\s+([0-9a-f]+)", sections)
        at = int(found.group(1), 16) + offset if found else 0
        old, new = bytes.fromhex(old), bytes.fromhex(new)
        if not found or data[at:at + len(old)] != old:
            raise SystemExit("STOP: %s is not the one from ps5-kit-v1, the patch for %s does not fit" % (name, section))
        data[at:at + len(old)] = new.ljust(len(old), NOP)
    os.makedirs(out, exist_ok=True)
    target = os.path.join(out, name)
    with open(target, "wb") as f:
        f.write(data)
    return target
