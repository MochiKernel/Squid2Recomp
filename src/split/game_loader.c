/* The loader itself, without anything of the platform. game_code.so has two PT_LOAD parts (game.ld): text, then data. */
#include "game_loader.h"
#include <fcntl.h>
#include <string.h>
#include <unistd.h>

typedef struct { uint8_t ident[16]; uint16_t type, machine; uint32_t version; uint64_t entry, phoff, shoff; uint32_t flags; uint16_t ehsize, phentsize, phnum, shentsize, shnum, shstrndx; } Header;
typedef struct { uint32_t type, flags; uint64_t offset, address, physical, file_size, memory_size, align; } Segment;
typedef struct { uint32_t name; uint8_t info, other; uint16_t section; uint64_t value, size; } Symbol;
typedef struct { uint64_t offset, info; int64_t addend; } Relocation;

uint8_t *game_base;
size_t game_bytes;

static int read_all(int fd, void *to, size_t bytes, uint64_t offset) {
    uint8_t *p = to;
    while (bytes) {
        const ssize_t n = pread(fd, p, bytes > (8u << 20) ? (8u << 20) : bytes, (off_t)offset);
        if (n <= 0) return -1;
        p += n, bytes -= (size_t)n, offset += (uint64_t)n;
    }
    return 0;
}

static void *find_export(const char *name) {
    uint32_t lo = 0, hi = game_export_count;
    while (lo < hi) {
        const uint32_t mid = (lo + hi) / 2;
        const int c = strcmp(name, game_exports[mid].name);
        if (!c) return game_exports[mid].address;
        if (c < 0) hi = mid; else lo = mid + 1;
    }
    return NULL;
}

int game_load(const char *path) {
    const int fd = open(path, O_RDONLY);
    if (fd < 0) return game_log("cannot open %s", path), -1;
    Header h;
    Segment seg[8], *load[2] = {0}, *dynamic = NULL;
    int loads = 0, result = -2;
    if (read_all(fd, &h, sizeof h, 0) || memcmp(h.ident, "\177ELF\2\1", 6) || h.type != 3 || h.machine != 62 ||
        h.phentsize != sizeof(Segment) || h.phnum > 8 || read_all(fd, seg, h.phnum * sizeof *seg, h.phoff)) {
        game_log("%s is not a game code file", path);
        goto out;
    }
    for (int i = 0; i < h.phnum; i++) {
        if (seg[i].type == 1) { if (loads < 2) load[loads] = &seg[i]; loads++; }
        if (seg[i].type == 2) dynamic = &seg[i];
    }
    if (loads != 2 || !dynamic || load[0]->address || load[0]->flags != 5 || load[1]->flags != 6 ||
        load[0]->memory_size > load[1]->address || load[1]->file_size > load[1]->memory_size ||
        dynamic->address < load[1]->address || dynamic->address + dynamic->file_size > load[1]->address + load[1]->file_size) {
        game_log("%s has an unexpected layout", path);
        goto out;
    }
    const size_t text = load[1]->address, data = (load[1]->memory_size + 0x3FFF) & ~(size_t)0x3FFF;
    GameMemory m = {0};
    result = -3;
    if (game_memory_reserve(&m, text, data)) { game_log("no memory for %zu + %zu MB", text >> 20, data >> 20); goto out; }
    result = -4;
    if (read_all(fd, m.write, load[0]->file_size, load[0]->offset) || read_all(fd, m.run + text, load[1]->file_size, load[1]->offset)) {
        game_log("%s could not be read whole", path);
        goto out;
    }
    uint64_t tag[64] = {0};
    for (const uint64_t *d = (const uint64_t *)(m.run + dynamic->address); d[0]; d += 2) if (d[0] < 64) tag[d[0]] = d[1];
    const Symbol *symbols = (const Symbol *)(m.run + tag[6]);
    const char *names = (const char *)(m.run + tag[5]);
    uint32_t missing = 0;
    result = -5;
    /* DT_RELA/DT_RELASZ, then DT_JMPREL/DT_PLTRELSZ */
    const uint64_t tables[2][2] = {{tag[7], tag[8]}, {tag[23], tag[2]}};
    for (int t = 0; t < 2; t++) {
        const Relocation *r = (const Relocation *)(m.run + tables[t][0]), *end = r + tables[t][1] / sizeof *r;
        for (; r < end; r++) {
            const uint32_t kind = (uint32_t)r->info;
            if (r->offset < text || r->offset + 8 > text + data) { game_log("a relocation is outside the data"); goto out; }
            uint64_t value;
            if (kind == 8) value = (uint64_t)m.run + (uint64_t)r->addend;   /* RELATIVE */
            else if (kind == 1 || kind == 6 || kind == 7) {                 /* 64, GLOB_DAT, JUMP_SLOT */
                const Symbol *s = &symbols[r->info >> 32];
                uint8_t *a = find_export(names + s->name);                  /* the runtime's own comes before the game's weak one */
                if (!a && s->section) a = m.run + s->value;
                if (!a) { if (missing++ < 20) game_log("the runtime lacks %s", names + s->name); continue; }
                value = (uint64_t)a + (kind == 1 ? (uint64_t)r->addend : 0);
            } else { game_log("relocation type %u is not known", kind); goto out; }
            memcpy(m.run + r->offset, &value, 8);
        }
    }
    if (missing) { game_log("%u symbols are missing: this game code needs another runtime", missing); goto out; }
    if (game_memory_finish(&m, text)) { game_log("the code cannot be made executable"); goto out; }
    /* what the runtime takes from the game */
    const uint32_t symbol_count = ((const uint32_t *)(m.run + tag[4]))[1];   /* DT_HASH: nchain */
    for (uint32_t i = 0; i < game_import_count; i++) {
        const GameImport *want = &game_imports[i];
        const Symbol *s = NULL;
        for (uint32_t k = 1; k < symbol_count && !s; k++)
            if (symbols[k].section && !strcmp(names + symbols[k].name, want->name)) s = &symbols[k];
        if (!s) { game_log("the game code lacks %s", want->name); goto out; }
        if (want->is_function) *(void **)want->address = m.run + s->value;
        else if (s->size > want->size) { game_log("%s is too large (%llu)", want->name, (unsigned long long)s->size); goto out; }
        else memcpy(want->address, m.run + s->value, s->size);
    }
    game_base = m.run, game_bytes = text + data;
    game_log("game code at %p: %zu MB of code, %zu MB of data, %llu relocations", (void *)m.run, text >> 20, data >> 20,
             (unsigned long long)((tag[8] + tag[2]) / sizeof(Relocation)));
    result = 0;
out:
    close(fd);
    return result;
}
