<p align="center">
  <img src=".github/assets/squid2recomp.jpg" alt="Squid2Recomp: static recompilation" width="100%">
</p>

# Squid2Recomp

A static recompilation project that runs the Nintendo Switch 2 game *Splatoon Raiders* on a jailbroken PS5, from your own copy of the game.

> **Status: playable, but not finished.** I tested the opening, character creation, the hub, the gear menu and the story up to the third location on one PS5, without a crash there. I have not played the game to the end and may not, so the code is open for anyone who wants to take it further.
>
> Only game version **1.1.1** works. The build stops if it finds another one.

> **This is not a piracy project.** It contains no game, no game files and no keys, and it never will. **Please do not ask for game dumps, `.nup`/`.nsp`/`.xci` files, download links, or where to find version 1.1.1, in issues, comments or messages. Such requests will be ignored.** You need your own legally obtained copy of the game, dumped from your own console. If you cannot dump version 1.1.1 yourself, this project cannot run for you, and that is not something I can fix.

**You don't need a computer to build it.** The PS5 makes the game's code itself, from your own dump, in about 22 minutes. **[Download](https://github.com/MochiKernel/Squid2Recomp/releases)** the app, then follow [Install](#install).

## No game files here

This repository holds only my own code, scripts and artwork, plus a free font. It does **not** contain the game, its code, its assets, keys, or a ready-to-run game. Please do not ask for them, and do not ask where to get a dump or a particular game version. Nobody here will share or point to one.

You bring your own dump, and your own console builds from it. Everything the build makes (`game_code.so`, `image.bin`, and the `eboot.bin` of a build on a computer) is derived from the game: **keep it to yourself and do not upload it.**

This is an unofficial fan project. It is not affiliated with or endorsed by Nintendo or Sony.

## What works

- 3D drawn at 3840x2160, close to 60 fps in the areas tested. The picture was shown on a 1440p screen; a 4K screen is untested
- Ink, swimming, enemy ink damage and sound
- DualSense gyro aiming
- Loading: about 15 seconds for the large scenes

## Known issues

- One piece of a yellow wreck, far out at sea, flickers between two positions
- Sublevel 1 is far too bright: the ground, buildings and enemies look nearly white. It can be played, and the next level looks normal
- One outdoor object is left out on purpose, because its broken shape covers the sky (shader `5471940d0782b57d`, see [NOTES.md](NOTES.md))
- Reverb can go missing after many scene changes
- Buttons are shown with Nintendo names, see [Buttons](#buttons)
- Online play was not tried
- Anything after the third location is untested

## Install

You need a jailbroken PS5 (tested on firmware 13.60 with ShadowMountPlus), your own decrypted `.nup` dump of game version **1.1.1**, and about 2 GB of free space besides the dump.

1. Download `PPSA99302.zip` (the game's app) from the [Releases page](https://github.com/MochiKernel/Squid2Recomp/releases) and [`PPSA99436.zip`](https://github.com/MochiKernel/MochiBuilder/releases/download/v0.1.0-beta/PPSA99436.zip) (**Mochi Builder**).
2. Unzip both and copy the two folders to `/data/homebrew/` on the PS5.
3. Copy your `.nup` file to `/data/mochi/`. If an earlier version left it in `/data/splatoon/`, it can stay there.
4. Open **Mochi Builder**, choose the game with up and down on the D-pad, and press ✕. It takes about 22 minutes. Keep the app open until it is finished.
5. Close Mochi Builder and open **Squid2Recomp**.

If something is missing, the game's app says what it is. Keep the `.nup` file: the game reads its pictures, sounds and levels from it.

An update of the game's app needs a new build only when the part that is built has changed. Mochi Builder shows "Built already" if there is nothing to do.

If the tile was installed before without a wallpaper, the console may keep the old look: delete the tile, restart the PS5, jailbreak again and let it install once more.

## Buttons

The game shows the Switch's names:

| Shown | On the DualSense |
|---|---|
| A | ○ |
| B | ✕ |
| X | △ |
| Y | □ |
| L, R | L1, R1 |
| ZL, ZR | L2, R2 |
| + | Options |
| − | Press the touch pad (the game asks for it in cutscenes) |

## Saves

Saves and settings are in `/data/splatoon/user` on the PS5, outside the game's folder, so updating or removing the game does not touch them.

## Building on a computer instead

You don't need this to play. It makes the game as one large program, as the first releases did.

You need:

- Your own decrypted `.nup` dump of game version **1.1.1**
- An **Apple Silicon Mac** with about **5 GB of free space**, not counting the dump. It was built on one with 16 GB of memory

1. Download **Source code (zip)** from the [Releases page](https://github.com/MochiKernel/Squid2Recomp/releases), unzip it and open `Squid2Recomp.command`. A page opens in your browser. It runs only on your Mac and nothing is uploaded.
2. Choose your `.nup` file. The page lists anything that is missing and the command that installs it.
3. Press **Build**. The first build took between 25 minutes and an hour on a 10-core Mac; later builds reuse what has not changed.
4. Press **Open folder** and follow the steps on the page to copy the result to your PS5.

If macOS will not open the file, right-click it and choose **Open**.

### Linux and Windows (experimental)

There is also an AppImage that brings every tool it needs, with the [0.1.1 release](https://github.com/MochiKernel/Squid2Recomp/releases/tag/v0.1.1-beta). It builds that version, without the fixes that came later.

**This is experimental because I do not have a PC to test on.** GitHub Actions checks that the tools run on Ubuntu, Debian, Fedora, Arch and Windows, but I have not done a full game build on Linux or Windows.

**If it works for you, please [open an issue](https://github.com/MochiKernel/Squid2Recomp/issues) to confirm it.** Tell me your system, how long the build took, and whether the game starts on your PS5. If it does not work, tell me that too.

It needs a 64-bit PC, about 5 GB of free space, and Linux from 2024 or later (Ubuntu 24.04, Debian 13, Fedora 40, or newer). It keeps its files in `~/Squid2Recomp-builder`.

- **Linux:** make `Squid2Recomp-x86_64.AppImage` executable and open it. If it does not start, run it with `--appimage-extract-and-run`.
- **Windows:** install WSL once with `wsl --install -d Ubuntu-24.04` in an administrator PowerShell, then restart. Put `Squid2Recomp.bat` next to the AppImage and double-click it. Keep the PC from going to sleep during the build.

If something fails, run it with `--selftest` and include the output in your bug report.

### What the Mac builder uses

The builder needs these [Homebrew](https://brew.sh) packages:

```bash
brew install llvm@18 python zstd
```

It also downloads [ps5-kit](https://github.com/Cloudiny/dkb-ps5-recomp/releases/tag/ps5-kit-v1), the source of ps5-native-tool, and a few Python packages. To use a kit you already have, put it in `~/ps5-kit` or set `PS5_KIT`.

Prefer the terminal? This does the same thing:

```bash
python3 builder/build.py /path/to/dump.nup
```

### Your own artwork and font

Put your own `icon0.png` (512x512), `pic0.dds` or `snd0.at9` in `title-local/sce_sys/`. `scripts/title_art.py` makes the first two from ordinary pictures.

The game asks the console for its system font, which the PS5 does not have, so the build includes [M PLUS Rounded 1c](title/font.ttf). To use another TrueType font, put it at `title-local/font.ttf`.

Git ignores `title-local/`.

## Settings

Edit `hookshot_test_env.txt` in the app's folder while the game is closed.

| Line | Meaning |
|---|---|
| `HOS_DOCKED_LINES=2160` | Lines the 3D is drawn at. `1440` is lighter |
| `HOS_RT_POOL_MB=512` | Memory for the render textures. Without it a new game can crash at 2160 lines |
| `HOS_PS5_DISPLAY=2560x1440` | Size of the picture sent to the screen |
| `HOS_HANDHELD=0` | `1` runs the game in handheld mode at 1920x1080 |

## Taking it further

[NOTES.md](NOTES.md) explains each problem found so far, its cause and its fix, and what is still open. Forks and pull requests are welcome. This is a spare-time project, so replies can be slow.

Please test your change on a real console before you open a pull request, and say what you tried.

For a bug report, say what you were doing, your console and its firmware, and attach the kernel log (port 3232 if your setup runs a klog server). Never attach game files, keys, saves or build output.

## Credits

This project stands on other people's work:

- [ps5-kit](https://github.com/Cloudiny/dkb-ps5-recomp) by Cloudiny (GPL-3.0): the ready-made kit this project builds with
- [dread-ps5](https://github.com/ayanemran/dread-ps5) by ayanemran (GPL-3.0): the first to compile a game inside a PS5 app, which showed that it can be done
- [Mochi Builder](https://github.com/MochiKernel/MochiBuilder), my own: builds the game's code on the console, and has the screens of the game's app
- Longshot by MagicBeanDev, and its PS5 ports PS5_Longshot and PS5_Hookshot (GPL-3.0): the translator, runtime and renderer inside the kit
- [PS5_Vulkan](https://github.com/mihawk-99/PS5_Vulkan) by mihawk-99 (GPL-3.0-or-later): Vulkan on the PS5 and ps5-native-tool, plus PS5_MihawkGen
- Eden and suyu (GPL-3.0): the shader recompiler and texture decoders
- [M PLUS Rounded 1c](https://fonts.google.com/specimen/M+PLUS+Rounded+1c), the font ([SIL Open Font License 1.1](title/font-LICENSE.txt))
- Mesa RADV, ps5-payload-sdk, PS5SX2's port of lsfg-vk, Dear ImGui, sirit, FFmpeg, dav1d, libopus, zstd and LLVM

The kit's `NOTICE.md` lists every part and its licence.

For Windows and Linux, see [SPR Recomp](https://github.com/Elie-0066/SPR-Recomp-Project) and [sr-recomp](https://github.com/TropicalFrog3/sr-recomp). They are separate projects.

## License

[GPL-3.0](LICENSE). This covers my code only, not the game. The font has [its own licence](title/font-LICENSE.txt). *Splatoon* and related names belong to Nintendo.
