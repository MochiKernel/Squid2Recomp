/* Memory that the game gave back, for the graphics.

   The kit keeps such memory in a list (free_units in host/ps5/win32_ps5.c) and only the game's next pages come from it. An outdoor area
   needs about 1.1 GB of large pictures at once, so after about 20 minutes of moving between areas the driver found no memory while the
   list still held some, and the kit closed the game ("ran out of memory").

   The renderer asks hos_ps5_direct_room for the free memory whenever it makes a texture or a block. If little is left, the list goes back
   to the console first. Only runs of 2 MB or more: smaller ones would only cut the free memory into pieces, and the game still uses them.
   scripts/kit_patches.py makes the kit's three variables visible here. Hooked in with lld --wrap (scripts/build.py). */
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>

#define UNIT 0x10000LL
#define SMALLEST (2LL << 20)
#define ENOUGH (1536ull << 20) /* with this much free nothing is done */
#define WORTH (64ull << 20)

extern int64_t *ps5_free_units;
extern size_t ps5_free_count;
extern pthread_mutex_t ps5_window_lock;
int sceKernelReleaseDirectMemory(int64_t start, size_t bytes);
void hos_log(const char *format, ...);

static int by_address(const void *a, const void *b) {
    const int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
    return (x > y) - (x < y);
}

static uint64_t give_back(uint64_t free_now) {
    static size_t left; /* what the last call could not use: not looked at again before the list has grown */
    uint64_t given = 0;
    int refused = 0;
    pthread_mutex_lock(&ps5_window_lock);
    const size_t count = ps5_free_count;
    if (count < left) left = count;
    if ((count - left) * (uint64_t)UNIT >= WORTH) {
        int64_t *u = ps5_free_units;
        size_t kept = 0;
        qsort(u, count, sizeof *u, by_address);
        for (size_t i = 0, n; i < count; i += n) {
            for (n = 1; i + n < count && u[i + n] == u[i] + (int64_t)n * UNIT;) n++;
            const size_t bytes = n * (size_t)UNIT;
            if (bytes >= SMALLEST) {
                const int error = sceKernelReleaseDirectMemory(u[i], bytes);
                if (!error) { given += bytes; continue; }
                refused = error;
            }
            for (size_t k = 0; k < n; k++) u[kept++] = u[i + k];
        }
        ps5_free_count = left = kept;
    }
    pthread_mutex_unlock(&ps5_window_lock);
    if (given || refused)
        hos_log("memory: %llu MB free, %llu MB that the game gave back goes to the graphics, %llu MB stays with the game%s",
                (unsigned long long)free_now >> 20, (unsigned long long)given >> 20, (unsigned long long)left * UNIT >> 20,
                refused ? " (some was refused)" : "");
    return given;
}

uint64_t __real_hos_ps5_direct_room(void);
uint64_t __wrap_hos_ps5_direct_room(void) {
    const uint64_t room = __real_hos_ps5_direct_room();
    return room < ENOUGH ? room + give_back(room) : room;
}
