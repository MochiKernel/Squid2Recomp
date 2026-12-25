/* nn::pl::GetBuiltInFontData: the Switch 2 system font. The kit does not have it, so its stub leaves the result empty and the
   game crashes while building a font. We hand out one TrueType font, /app0/font.ttf (title/font.ttf, or your own title-local/font.ttf). */
#include <stdio.h>
#include "hos.h"

static void font_data(Ctx *c) {
    static uint64_t addr, size;
    if (!addr) {
        FILE *f = fopen("/app0/font.ttf", "rb");
        long n = 0;
        if (f) {
            fseek(f, 0, SEEK_END);
            n = ftell(f);
            fseek(f, 0, SEEK_SET);
        }
        addr = hos_sys_alloc(n > 0 ? (uint64_t)n : 0x1000, 0x1000);
        if (n > 0 && fread(GP(addr), 1, (size_t)n, f) == (size_t)n) size = (uint64_t)n;
        if (f) fclose(f);
        hos_log("font: the system font is /app0/font.ttf, %llu bytes (type %u)", (unsigned long long)size, (unsigned)ARG(1));
    }
    G64(ARG(0) + 8) = addr;     /* the result: +8 address, +16 size (the game reads only these two) */
    G64(ARG(0) + 16) = size;
    RET(1);                     /* loaded */
}

HLE(_ZN2nn2pl18GetBuiltInFontDataEPNS0_20BuiltInFontDataOunceENS0_20BuiltInFontTypeOunceEb) { font_data(c); }
HLE(_ZN2nn2pl18GetBuiltInFontDataEPNS0_17BuiltInFontDataNxENS0_17BuiltInFontTypeNxEb) { font_data(c); }
