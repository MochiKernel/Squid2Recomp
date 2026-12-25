/* A live switch for debugging outdoor glitches. The game draws the scene twice: a depth pass (LESS, writes depth), then a
   colour pass that only passes where the depth is EXACTLY equal (EQUAL). Where the two passes disagree, pixels are left out
   and the old frame shows. The renderer calls Vulkan through the global pointers vkx::*, so we swap those; the kit is not changed.
   The mode is read from DEPTH_FILE every 300 ms:
     0 (or no file) = as the game has it
     1 = EQUAL becomes LEQUAL
     2 = EQUAL becomes ALWAYS (diagnostic: shows all the colour pass draws, front/back order will be wrong)
     3 = depth pass off, the colour pass uses LEQUAL and writes depth itself (shadows go too: they also use LESS) */
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>

#include "hos.h"

#define DEPTH_FILE "/data/splatoon/depth.txt"

enum { NEVER = 0, LESS = 1, EQUAL = 2, LEQUAL = 3, ALWAYS = 7 }; /* VkCompareOp */

typedef void (*set_u32)(void *cb, uint32_t v);
extern set_u32 _ZN3vkx22vkCmdSetDepthCompareOpE;
extern set_u32 _ZN3vkx24vkCmdSetDepthWriteEnableE;

static set_u32 real_op, real_write;
static int mode;

/* The renderer only sends state when it changes, so remember what it asked for in the current command buffer. */
static __thread struct { void *cb; uint32_t op, write; } last;

static void track(void *cb) {
    if (last.cb == cb) return;
    last.cb = cb;
    last.op = ALWAYS;
    last.write = 0;
}

static void my_write(void *cb, uint32_t on) {
    track(cb);
    last.write = on;
    real_write(cb, on || (__atomic_load_n(&mode, __ATOMIC_RELAXED) == 3 && last.op == EQUAL));
}

static void my_op(void *cb, uint32_t op) {
    const int m = __atomic_load_n(&mode, __ATOMIC_RELAXED);
    track(cb);
    const uint32_t before = last.op;
    last.op = op;
    if (m == 3 && (op == EQUAL || before == EQUAL)) real_write(cb, op == EQUAL ? 1 : last.write);
    if (op == EQUAL && m) op = m == 2 ? ALWAYS : LEQUAL;
    else if (op == LESS && m == 3) op = NEVER;
    real_op(cb, op);
}

/* The pointers are filled in when the device is made, and may be filled again, so hook them whenever they are not ours. */
static void hook(set_u32 *slot, set_u32 mine, set_u32 *real, const char *name) {
    const set_u32 now = __atomic_load_n(slot, __ATOMIC_ACQUIRE);
    if (!now || now == mine) return;
    __atomic_store_n(real, now, __ATOMIC_RELEASE);
    __atomic_store_n(slot, mine, __ATOMIC_RELEASE);
    hos_log("depthswitch: %s hooked", name);
}

static void *poll_mode(void *arg) {
    (void)arg;
    for (;;) {
        /* write first: my_op needs real_write */
        hook(&_ZN3vkx24vkCmdSetDepthWriteEnableE, my_write, &real_write, "write");
        if (real_write) hook(&_ZN3vkx22vkCmdSetDepthCompareOpE, my_op, &real_op, "compare");
        int m = 0;
        FILE *f = fopen(DEPTH_FILE, "r");
        if (f) {
            const int c = fgetc(f);
            if (c >= '0' && c <= '3') m = c - '0';
            fclose(f);
        }
        if (m != __atomic_load_n(&mode, __ATOMIC_RELAXED)) {
            __atomic_store_n(&mode, m, __ATOMIC_RELAXED);
            hos_log("depthswitch: mode %d", m);
        }
        usleep(300000);
    }
    return NULL;
}

void depth_switch_start(void) {
    pthread_t t;
    if (!pthread_create(&t, NULL, poll_mode, NULL)) pthread_detach(t);
}
