/* Docked picture without the game's DLSS.

   Docked, the game draws its 3D at 1440 lines and has a neural network (its ResolutionSetting's EnableNdsr) enlarge it to 2160.
   The network is not translated here and the 3D came out white. The game's own path without it, the one handheld uses, is taken
   by clearing its copy of EnableNdsr; the network then never runs. The docked sizes are lowered at the same place.

   The game's graphics settings object (g):
     +0x784 docked output lines, +0x788 handheld ones; +0x78c docked 3D lines, +0x790 handheld ones; +0x7b4 EnableNdsr
   f_810b94a0 (g, ..) sets up a view and decides on the network; f_810b9870 (g + 0x6d8) runs every frame.

   HOS_NDSR=1 leaves everything as the game has it. HOS_DOCKED_LINES (default 1440) is the most lines docked draws and shows.
   Handheld is not touched. Hooked in with lld --wrap (scripts/build.py). */
#include "hos.h"

static void settings(uint64_t g) {
    static int keep = -1, lines, told;
    if (keep < 0) {
        const char *k = getenv("HOS_NDSR"), *l = getenv("HOS_DOCKED_LINES");
        lines = l ? atoi(l) : 1440;
        if (lines < 720 || lines > 2160) lines = 1440;
        keep = k && atoi(k) != 0;
    }
    uint8_t *p = GP(g);
    int32_t *size = (int32_t *)(p + 0x784);   /* docked, handheld output; docked, handheld 3D */
    if (!told) {
        told = 1;
        hos_log("ndsr: the game's sizes: docked %d (3D %d), handheld %d (3D %d); EnableNdsr %d, input %d; %s, docked lines at most %d",
                size[0], size[2], size[1], size[3], p[0x7b4], *(int32_t *)(p + 0x7b8), keep ? "left as they are" : "network off", lines);
    }
    if (keep) return;
    p[0x7b4] = 0;
    if (size[0] > lines) size[0] = lines;
    if (size[2] > lines) size[2] = lines;
}

void __real_f_810b94a0(Ctx *c);
void __wrap_f_810b94a0(Ctx *c) { settings(c->x[0]); __real_f_810b94a0(c); }
void __real_f_810b9870(Ctx *c);
void __wrap_f_810b9870(Ctx *c) { settings(c->x[0] - 0x6d8); __real_f_810b9870(c); }
