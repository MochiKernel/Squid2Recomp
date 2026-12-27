# Technical notes

What went wrong while bringing the game up, why, and what fixed it. All addresses are for game version 1.1.1.
"Confirmed" means it was checked by playing on a PS5 (firmware 13.60) and in the log.

## How it fits together

1. `scripts/build.py` takes the program files (exefs) out of your dump. The rest of the game is read from the dump on the PS5.
2. The translator in ps5-kit (Longshot's lifter) turns the ARM code into C: about 257,000 functions.
3. Clang compiles that C for the PS5 and links it with the kit's runtime and Vulkan renderer. The program loads as about 658 MB and has to stay under 720 MB.
4. `src/runtime/*_hle.c` replaces or wraps functions the kit lacks or gets wrong for this game. The hooks use lld's `--wrap`, listed in `scripts/build.py`.
5. `scripts/kit_patches.py` patches copies of two of the kit's renderer objects. The kit itself is never changed.

### Two parts

The released app holds only the runtime. `src/split/` is what makes that work:

- `scripts/app_zip.py` takes the link of a finished `scripts/build.py` apart. The game's objects become `game_code.so`, everything else the app's `eboot.bin`. The game takes 572 names from the runtime and gives 22; a table in the app connects them.
- `game_loader.c` loads `game_code.so`: it reads its two parts, applies the relocations by name and makes the code executable.
- `game_loader_ps5.c` gets the memory for it. On firmware 13.60, ordinary memory can be made executable with `sceKernelMprotect`. `sceKernelQueryMemoryProtection` never shows the execute bit there although the code runs, so the loader tests by running a small function.
- `game_files_ps5.c` runs before the runtime's `main`. It finds the `.nup` and the built files, or shows what is missing.
- `mochi/` in the app tells [Mochi Builder](https://github.com/MochiKernel/MochiBuilder) how to build this game. If a change alters the result, its hash and size in `builder/games/splatoon-raiders` there have to change too.

A trap: before a second thread exists, the SDK's `fileno`, `feof`, `ferror` and `getc` are macros that read into `FILE`, and the PS5's `FILE` is laid out differently. `fileno` gave a wrong number, so a `.nup` that was there counted as missing. Use `stat(path)`, or `(ferror)(file)` for the real function.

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
| Crash a few minutes into a new game at 2160 lines | The game keeps 300 MB for its render textures, sized for 1440 lines, and cannot grow it | `rtpool_hle.c`, `HOS_RT_POOL_MB=512` |
| "Longshot ran out of memory" after about 20 minutes of moving between areas | The kit keeps memory that the game gave back for the game alone. An outdoor area needs about 1.1 GB of pictures at once, and the graphics found none left | `give_back_hle.c` gives it to the console when little is free. Seen at work on a PS5 (233 MB given back), but no test was as long as 20 minutes yet |
| Crash after enough area changes (thread `PlacementMgr`) | The kit ignores the clean-up functions of thread storage slots, so ended threads never gave their physics entry back | `tls_hle.c` calls them when a thread ends |
| A button's label stays empty ("Start!") | The renderer leaves a draw out while its shader is not ready, and the game draws a label only once | `RX_VK_PIPE_WAIT_MS=2000` |
| Compute shader `048439bbb2371e35` never ran | The kit's translator refuses one instruction in it (IMAD with a negated constant) | `shader_hle.c` writes the instruction as IADD3, which the translator knows. Over the game's 10,857 shaders in the main archives, 5 more are translated and the others give the same code as before |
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
- **Sublevel 1 is far too bright.** Ground, buildings, water and enemies are nearly white; the next level is normal. Not the cause: draws left out while shaders compile, compute work left out, the untranslated shader `048439bbb2371e35`, the skipped shader `5471940d0782b57d`. In a captured frame the 3D picture is already too bright before the colour step (program `40b4fb6a7351b2ec`), which then pushes it to white. Guess, not proven: the lit objects share one texture of 13 reflection cubes (256x256, 78 layers), filled while a level loads, and this level may read a cube of a bright outdoor area. Next: the same capture in a level that looks normal. One capture needs about 500 MB, so take one per start of the game.
- **The skipped shader.** Why shader `5471940d0782b57d` gets bad vertices is not known. The object it draws is missing.
- **Reverb slots.** The kit has 16 and never gives them back. When they run out the sound plays without reverb.
- **Long sessions.** No memory growth in the sessions logged. At 2160 lines with 512 MB for the render textures, a new game ran for 34,019 frames without a crash; 57 of the last 64 measured windows were at 58 fps or more. "memory short" was logged three times in it, so longer play is worth watching.
- **Later levels.** Unknown. A missing import or an untranslated jump would show up as a stop with a line in the log.

## Tools for debugging

- `skip.txt`: put a shader ID on a line to stop drawing it. The file is read again while the game runs, so you can search for a bad shader without a restart.
- `/data/splatoon/depth.txt`: a digit from 0 to 3 changes the depth test live (`depth_hle.c`).
- `exitwatch:` lines in the log say who asked the app to close (`exit_hle.c`).
- `audiowait:` lines list the audio channels every 30 seconds (`watch_hle.c`).
- `pools:` lines count the GPU memory pools (`pool_hle.c`).
- `threads:` lines name the clean-up functions and count the threads that gave a slot back (`tls_hle.c`).
- `memory:` lines say how much went from the game's list to the graphics (`give_back_hle.c`). `memory floor:` lines are the kit's: it closes the game under 220 MB.
- The `render textures:` line gives the size of the render textures' room (`rtpool_hle.c`).
- `HOS_LOG_SHADERS=1` brings back the slow shader messages. `HOS_NDSR=1` brings back the game's DLSS path.
- `save_hle.c`: saves and settings go to `/data/splatoon/user`. The PS5 stores replace the whole app folder on an update.
- `src/store/`, `store/`, `scripts/store_zip.py` and `scripts/store_screen.py` made the small app of 0.1.1 for the PS5 stores. The app from `scripts/app_zip.py` takes its place.
- Release: `scripts/build.py`, then `scripts/app_zip.py`. The zip must never hold a game build or anything from `title-local/`: the script stops if it finds game files, and doesn't use that folder.
- Raise `VERSION` and `contentVersion` (`title/sce_sys/param.json`) together for each release: the stores compare `contentVersion`.
