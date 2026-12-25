# Technical notes

What went wrong while bringing the game up, why, and what fixed it. All addresses are for game version 1.1.1.
"Confirmed" means it was checked by playing on a PS5 (firmware 13.60) and in the log.

## How it fits together

1. `scripts/build.py` takes the program files (exefs) out of your dump. The rest of the game is read from the dump on the PS5.
2. The translator in ps5-kit (Longshot's lifter) turns the ARM code into C: about 257,000 functions.
3. Clang compiles that C for the PS5 and links it with the kit's runtime and Vulkan renderer. The program loads as about 658 MB and has to stay under 720 MB.
4. `src/runtime/*_hle.c` replaces or wraps functions the kit lacks or gets wrong for this game. The hooks use lld's `--wrap`, listed in `scripts/build.py`.
5. `scripts/kit_patches.py` patches copies of two of the kit's renderer objects. The kit itself is never changed.

## Fixed

| Symptom | Cause | Fix |
|---|---|---|
| Crash while building a font | The kit has no Switch 2 system font | `font_hle.c` |
| Hang in the opening | The game waits for audio effects to become removable, and the kit never said yes | `audio_hle.c` |
| Ink and other sounds silent | Released sound buses kept their handle, so the game never acquired them again | `audio_hle.c` |
| App closes after character creation | The SDK aborts because there is no word filter service | `ngc_hle.c` |
| Large shapes and stripes over the sky | One depth shader, `5471940d0782b57d`, draws broken geometry | Shader skipped through `skip.txt` |
| Player always "in enemy ink" | Wrong pixel counts, see below | `RX_VK_OCC_QUERIES=2` and `kit_patches.py` |
| Opening took over a minute | One log line per shader, about 4 ms each, on the game's own thread | `log_hle.c` |
| Floor missing in the hub after the gear menu, menu lag | The renderer listed at most 8,192 memory pools; the game passes 9,150 | `kit_patches.py` |
| Blurry handheld picture | The kit always reported a 0.8 graphics scale | `res_hle.c` |
| White 3D when docked | The game's DLSS network is not translated | `ndsr_hle.c` takes the game's own path without it |
| No gyro | Three empty functions in the kit | `gyro_hle.c` |

### Ink

The game counts drawn pixels to know whose ink is under the player. The renderer took three shortcuts that are harmless in other games:

1. It wrote a made-up 4096 before the real count was known.
2. It dropped a finished answer if the same address had been asked again.
3. It wrote a placeholder of 16 x draws, not 0, for every report.

All three are patched. The third only for counter type 1: the game also uses reports of type 16 to clear its light switches, and without that write every 3D scene is black.

### Docked mode

Docked, the game asks for 2160 lines and lets a neural network enlarge a 1440 line picture. `ndsr_hle.c` clears the game's own `EnableNdsr` setting, so the 3D is drawn at the full size instead.

## Open

- **Yellow wreck.** One far piece flips between the same two poses exactly every 5 frames. Guess, not proven: far objects are updated only every few frames, and each update picks the other of two stored poses.
- **The skipped shader.** Why shader `5471940d0782b57d` gets bad vertices is not known. The object it draws is missing.
- **Reverb slots.** The kit has 16 and never gives them back. When they run out the sound plays without reverb.
- **Long sessions.** No memory growth in the sessions logged. The longest, 24 minutes, was an older build; the 4K setting was logged for only 2 minutes.
- **Later levels.** Unknown. A missing import or an untranslated jump would show up as a stop with a line in the log.

## Tools for debugging

- `skip.txt`: put a shader ID on a line to stop drawing it. The file is read again while the game runs, so you can search for a bad shader without a restart.
- `/data/splatoon/depth.txt`: a digit from 0 to 3 changes the depth test live (`depth_hle.c`).
- `exitwatch:` lines in the log say who asked the app to close (`exit_hle.c`).
- `audiowait:` lines list the audio channels every 30 seconds (`watch_hle.c`).
- `pools:` lines count the GPU memory pools (`pool_hle.c`).
- `HOS_LOG_SHADERS=1` brings back the slow shader messages. `HOS_NDSR=1` brings back the game's DLSS path.
- `save_hle.c`: saves and settings go to `/data/splatoon/user`. The PS5 stores replace the whole app folder on an update.
- `src/store/` is the small app for the PS5 stores, without game code. `scripts/store_zip.py` builds and packages it, `scripts/store_screen.py` draws its pictures. The zip must never hold a game build or anything from `title-local/`.
- Raise `VERSION` and `contentVersion` (`title/sce_sys/param.json`) together for each release: the stores compare `contentVersion`.
