/* GPU memory pools: a count in the log, nothing else.

   The renderer keeps room for a fixed number of pools (8192 in the kit, raised in scripts/kit_patches.py). When
   the gear menu took the game past it, the pools at the highest addresses fell off the list and their models were not drawn.
   These lines say how close the game comes to the new limit. Hooked in with lld --wrap (scripts/build.py). */
#include "hos.h"

int __real_hos_gpu_pools(uint64_t (*out)[2], int max);
int __wrap_hos_gpu_pools(uint64_t (*out)[2], int max) {
    static volatile int top, full;
    const int n = __real_hos_gpu_pools(out, max);
    if (n >= top + 256) top = n, hos_log("pools: %d GPU memory pools (room for %d)", n, max);
    if (n >= max && !full) full = 1, hos_log("pools: the renderer's list is FULL at %d: models will go missing", max);
    return n;
}
