/* Memory for the game code on the PS5. Firmwares differ in what they let a title run, so several ways are tried on one small piece first,
   and the first that works holds the game. What decides is a test function that is run with crashes caught: the kernel's own answer about
   the memory's protection is only logged, as on 13.60 it is not certain that it can be trusted.
   DATA_DIR/method.txt with a digit (0 and up, the order in `ways`) uses only that way. */
#include "game_loader.h"
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef DATA_DIR
#define DATA_DIR "/data/splatoon"
#endif
#define GAME_LOG_PATH DATA_DIR "/loader.log"

int sceKernelJitCreateSharedMemory(const char *name, size_t bytes, int max_protection, int *fd);
int sceKernelJitCreateAliasOfSharedMemory(int fd, int max_protection, int *alias);
int sceKernelReserveVirtualRange(void **address, size_t bytes, int flags, size_t align);
int sceKernelMapNamedFlexibleMemory(void **address, size_t bytes, int protection, int flags, const char *name);
int sceKernelAllocateMainDirectMemory(size_t bytes, size_t align, int type, int64_t *physical);
int sceKernelReleaseDirectMemory(int64_t physical, size_t bytes);
int sceKernelMapDirectMemory(void **address, size_t bytes, int protection, int flags, int64_t physical, size_t align);
int sceKernelEnableDmemAliasing(void);
int sceKernelMprotect(const void *address, size_t bytes, int protection);
int sceKernelQueryMemoryProtection(void *address, void **start, void **end, uint32_t *protection);
int sceKernelAvailableFlexibleMemorySize(size_t *bytes);
int sceKernelDebugOutText(int channel, const char *text);

enum { STEP = 16 << 20, FIXED = 0x10 };

void game_log(const char *format, ...) {
    char line[512];
    va_list args;
    va_start(args, format);
    int n = snprintf(line, sizeof line, "[game code] ");
    n += vsnprintf(line + n, sizeof line - (size_t)n - 1, format, args);
    va_end(args);
    if (n > (int)sizeof line - 2) n = (int)sizeof line - 2;
    line[n++] = '\n', line[n] = 0;
    sceKernelDebugOutText(0, line);
    const int fd = open(GAME_LOG_PATH, O_WRONLY | O_CREAT | O_APPEND, 0666);
    if (fd >= 0) { (void)!write(fd, line, (size_t)n); close(fd); }
}

/* What the kernel says about the memory, for the log. */
static void log_protection(uint8_t *at) {
    void *start = NULL, *end = NULL;
    uint32_t protection = 0;
    const int rc = sceKernelQueryMemoryProtection(at, &start, &end, &protection);
    game_log("  the kernel reports protection %#x (rc %#x)", protection, (unsigned)rc);
}

enum { RW = PROT_READ | PROT_WRITE, RX = PROT_READ | PROT_EXEC, RWX = RW | PROT_EXEC };
static int make_executable(uint8_t *run, size_t bytes, int protection) {
    const int rc = sceKernelMprotect(run, bytes, protection);
    if (rc) game_log("  mprotect says %#x", (unsigned)rc);
    return !rc;
}

/* Calls a function and returns its answer, or -signal if it crashed. */
static void *back[5];
static volatile int caught;
static void on_crash(int signal) { caught = signal; __builtin_longjmp(back, 1); }
static __attribute__((noinline)) int call_guarded(int (*function)(void)) {
    static const int signals[] = {SIGSEGV, SIGBUS, SIGILL};
    struct sigaction ours, before[3];
    memset(&ours, 0, sizeof ours);
    ours.sa_handler = on_crash;
    ours.sa_flags = SA_NODEFER;
    for (int i = 0; i < 3; i++) sigaction(signals[i], &ours, &before[i]);
    volatile int result;
    if (!__builtin_setjmp(back)) result = function();
    else result = -caught;
    for (int i = 0; i < 3; i++) sigaction(signals[i], &before[i], NULL);
    return result;
}

/* Each way has a "get" (memory at `run`, written through the returned address; NULL if refused) and the protection it needs once written (0: it has it already). */
static uint8_t *get_flexible(uint8_t *run, uint8_t *write, size_t bytes) {
    (void)write;
    void *at = run;
    const int rc = sceKernelMapNamedFlexibleMemory(&at, bytes, RW, FIXED, "game code");
    if (rc) game_log("  map says %#x", (unsigned)rc);
    return rc ? NULL : run;
}
static uint8_t *get_jit(uint8_t *run, uint8_t *write, size_t bytes) {
    int fd = -1, alias = -1, ok = 0;
    int rc = sceKernelJitCreateSharedMemory("game code", bytes, RW | PROT_EXEC, &fd);
    if (!rc) rc = sceKernelJitCreateAliasOfSharedMemory(fd, RW, &alias);
    if (rc) game_log("  create says %#x", (unsigned)rc);
    else {
        void *a = mmap(run, bytes, RX, MAP_SHARED | MAP_FIXED, fd, 0), *b = mmap(write, bytes, RW, MAP_SHARED | MAP_FIXED, alias, 0);
        ok = a == run && b == write;
        if (!ok) game_log("  mapped at %p and %p", a, b);
    }
    if (alias >= 0) close(alias);
    if (fd >= 0) close(fd);
    return ok ? write : NULL;
}
static int64_t taken[64];
static int taken_count;
static uint8_t *direct(uint8_t *run, uint8_t *write, size_t bytes) {
    for (size_t at = 0; at < bytes; at += STEP) {
        const size_t n = bytes - at < STEP ? bytes - at : STEP;
        int64_t physical = -1;
        void *a = run + at, *b = write ? write + at : NULL;
        int rc = sceKernelAllocateMainDirectMemory(n, 0x4000, 12, &physical);
        if (!rc && taken_count < 64) taken[taken_count++] = physical;
        if (!rc) rc = sceKernelMapDirectMemory(&a, n, write ? PROT_READ : RW, FIXED, physical, 0x4000);
        if (!rc && write) rc = sceKernelMapDirectMemory(&b, n, RW, FIXED, physical, 0x4000);
        if (rc) return game_log("  map says %#x at %zu MB", (unsigned)rc, at >> 20), NULL;
        if (write && !make_executable(a, n, RX)) return NULL;
    }
    return write ? write : run;
}
static uint8_t *get_direct(uint8_t *run, uint8_t *write, size_t bytes) { (void)write; return direct(run, NULL, bytes); }
static uint8_t *get_twice(uint8_t *run, uint8_t *write, size_t bytes) { sceKernelEnableDmemAliasing(); return direct(run, write, bytes); }
static void give_back(size_t bytes) {
    for (int i = 0; i < taken_count; i++) {
        const size_t left = bytes - (size_t)i * STEP;
        sceKernelReleaseDirectMemory(taken[i], left < STEP ? left : STEP);   /* unmaps it too */
    }
    taken_count = 0;
}

static const struct { const char *name; uint8_t *(*get)(uint8_t *, uint8_t *, size_t); int later; } ways[] = {
    {"flexible memory", get_flexible, RX}, {"direct memory", get_direct, RX}, {"JIT memory", get_jit, 0}, {"direct memory, mapped twice", get_twice, 0},
    {"flexible memory, still writable", get_flexible, RWX}, {"direct memory, still writable", get_direct, RWX}};
enum { WAYS = sizeof ways / sizeof *ways, PIECE = 0x10000 };
static int way = -1;

static int works(int i, uint8_t *run, uint8_t *write) {
    static const uint8_t code[] = {0xB8, 42, 0, 0, 0, 0xC3};   /* return 42 */
    game_log("trying %s", ways[i].name);
    uint8_t *w = ways[i].get(run, write, PIECE);
    if (w) memcpy(w, code, sizeof code);
    int ok = w && (!ways[i].later || make_executable(run, PIECE, ways[i].later));
    if (ok) {
        log_protection(run);
        const int answer = call_guarded((int (*)(void))run);
        ok = answer == 42;
        if (!ok) game_log("  the test function gave %d", answer);
    }
    game_log("  %s", ok ? "works" : "does not work");
    give_back(PIECE);
    return ok;
}

int game_memory_reserve(GameMemory *m, size_t text_bytes, size_t data_bytes) {
    size_t free_bytes = 0;
    sceKernelAvailableFlexibleMemorySize(&free_bytes);
    game_log("runtime at %p, %zu MB of flexible memory free", (void *)&game_memory_reserve, free_bytes >> 20);
    /* Within 2 GB of the runtime if possible: a64_lookup only remembers the runtime's own functions when they are that near. */
    void *run = (void *)(((uintptr_t)&game_memory_reserve + (768u << 20)) & ~(uintptr_t)0x1FFFFF), *write = NULL, *trial = NULL;
    int rc = sceKernelReserveVirtualRange(&run, text_bytes + data_bytes, 0, 0x200000);
    if (!rc) rc = sceKernelReserveVirtualRange(&write, text_bytes, 0, 0x200000);
    if (!rc) rc = sceKernelReserveVirtualRange(&trial, WAYS * 2 * 0x200000, 0, 0x200000);
    if (rc) return game_log("no address space, %#x", (unsigned)rc), -1;
    const int64_t away = (intptr_t)run - (intptr_t)&game_memory_reserve;
    if (away > 0x60000000 || away < -0x60000000) game_log("note: the game code is %lld MB from the runtime: calls to it are slower", (long long)(away >> 20));
    void *data = (uint8_t *)run + text_bytes;
    rc = sceKernelMapNamedFlexibleMemory(&data, data_bytes, RW, FIXED, "game data");
    if (rc) return game_log("no memory for the game's data, %#x", (unsigned)rc), -1;
    char only = 0;
    const int fd = open(DATA_DIR "/method.txt", O_RDONLY);
    if (fd >= 0) { if (read(fd, &only, 1) != 1) only = 0; close(fd); }
    int good[WAYS] = {0};
    for (int i = 0; i < WAYS; i++) if (only < '0' || only >= '0' + WAYS || only == '0' + i)
        good[i] = works(i, (uint8_t *)trial + (size_t)i * 0x400000, (uint8_t *)trial + (size_t)i * 0x400000 + 0x200000);
    for (int i = 0; i < WAYS; i++) {
        if (!good[i]) continue;
        game_log("the game code goes in %s", ways[i].name);
        uint8_t *w = ways[i].get(run, write, text_bytes);
        if (w) { way = i, m->run = run, m->write = w; return 0; }
        give_back(text_bytes);
    }
    return -1;
}

int game_memory_finish(GameMemory *m, size_t text_bytes) {
    if (ways[way].later && !make_executable(m->run, text_bytes, ways[way].later)) return -1;
    if (m->write != m->run) munmap(m->write, text_bytes);
    log_protection(m->run);
    return 0;
}
