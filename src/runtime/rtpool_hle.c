/* A larger room for the render textures.

   The game sets aside 300 MB for them, which fits 3D drawn at 1440 lines, and gives it no heap to grow from. At 2160 lines a new
   game filled it after about five minutes: f_832c5fe0 then handed out an empty texture and the game crashed.

   f_832c5120 (manager, settings) makes the room; settings + 8 is its size in bytes. HOS_RT_POOL_MB raises it and never lowers it.
   These addresses are for game version 1.1.1 only. Hooked in with lld --wrap (scripts/build.py). */
#include "hos.h"

void __real_f_832c5120(Ctx *c);
void __wrap_f_832c5120(Ctx *c) {
    uint64_t *size = (uint64_t *)GP(c->x[1] + 8);
    const char *e = getenv("HOS_RT_POOL_MB");
    const int mb = e ? atoi(e) : 0;
    const uint64_t game = *size, want = mb > 0 ? (uint64_t)mb << 20 : 0;
    if (want > game) *size = want;
    hos_log("render textures: room for %llu MB (the game's own: %llu MB)", (unsigned long long)*size >> 20,
            (unsigned long long)game >> 20);
    __real_f_832c5120(c);
}
