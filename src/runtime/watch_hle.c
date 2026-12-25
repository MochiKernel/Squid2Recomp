/* Diagnostic. The game once hung in the function at main+0x3593f60, which removes every audio channel except FinalMix and waits
   for each to be released. Every 30 seconds this reads that list from the game's memory (read only) to show which channel is
   still held. Hooked in with lld --wrap (scripts/build.py) only to start this thread. */
#include <pthread.h>
#include <stdio.h>
#include <unistd.h>

#include "hos.h"

int __real_hos_vcore_away(void);
void depth_switch_start(void); /* depth_hle.c */

#define AUDIO_ROOT 0x84e35838ull /* global pointer to the game's audio system (main 1.1.1) */

static int ok(uint64_t a, uint64_t n) { return a >= 0x80000000ull && hos_guest_range(a, n); }
static uint64_t q(uint64_t a) { return ok(a, 8) ? G64(a) : 0; }

static void dump(void) {
    const uint64_t sys = q(AUDIO_ROOT), owner = sys ? q(sys + 88) : 0;
    if (!ok(owner, 80)) {
        hos_log("audiowait: not there yet (sys %llx owner %llx)", (unsigned long long)sys, (unsigned long long)owner);
        return;
    }
    const int off = (int)G32(owner + 28);
    int n = 0;
    hos_log("audiowait: ---- owner %llx off %d, waiting for release %u", (unsigned long long)owner, off,
            ok(sys + 536, 4) ? (unsigned)G32(sys + 536) : 0u);
    for (uint64_t link = q(owner + 16); link && link != owner + 8 && n < 48; link = q(link + 8), n++) {
        const uint64_t node = link - off, fn = q(q(node) + 16);
        /* fn = "add/sub x0, x0, #imm; ret": from the node to the effect; its byte +8 = still attached */
        const uint32_t in = ok(fn, 4) ? (uint32_t)G32(fn) : 0;
        uint64_t fx = 0;
        if ((in & 0xffc003ff) == 0x91000000) fx = node + ((in >> 10) & 0xfff);
        if ((in & 0xffc003ff) == 0xd1000000) fx = node - ((in >> 10) & 0xfff);
        char name[33] = "-";
        if (ok(node + 20, 32)) snprintf(name, sizeof name, "%.32s", (const char *)GP(node + 20));
        hos_log("audiowait: %d %s | effect %llx vt %llx | attached %d | +12 %x", n, name, (unsigned long long)fx,
                (unsigned long long)q(fx), ok(fx + 8, 8) ? (int)(G32(fx + 8) & 1) : -1,
                ok(fx + 8, 8) ? (unsigned)G32(fx + 12) : 0u);
    }
}

static void *watch(void *arg) {
    (void)arg;
    for (;;) {
        sleep(30);
        dump();
    }
    return NULL;
}

static void start(void) {
    pthread_t t;
    depth_switch_start();
    if (!pthread_create(&t, NULL, watch, NULL)) pthread_detach(t);
}

int __wrap_hos_vcore_away(void) {
    static pthread_once_t once = PTHREAD_ONCE_INIT;
    pthread_once(&once, start);
    return __real_hos_vcore_away();
}
