/* Render size: the tier that nn::oe::GetCurrentGraphicsScale answers in w0. The game multiplies its screen size by it:
   0 = x1, 1 = x0.8, 2 = x0.667. The kit always answers 1 in handheld mode, so the picture was 1536x864 stretched to 1920x1080.
   HOS_RES_TIER in the env file picks the tier (default 0, full 1080p); 1 is the old picture, no rebuild needed.
   Hooked in with lld --wrap (scripts/build.py). */
#include "hos.h"

void __real_imp__ZN2nn2oe23GetCurrentGraphicsScaleEv(Ctx *c);
void __wrap_imp__ZN2nn2oe23GetCurrentGraphicsScaleEv(Ctx *c) {
    static int tier = -1;
    __real_imp__ZN2nn2oe23GetCurrentGraphicsScaleEv(c);   /* (fills the float answer in v0) */
    if (tier < 0) {
        const char *e = getenv("HOS_RES_TIER");
        const int v = e ? atoi(e) : 0;
        tier = v >= 0 && v <= 2 ? v : 0;
        hos_log("oe: graphics scale tier %d (kit answered %d)", tier, (int)c->x[0]);
    }
    RET(tier);
}
