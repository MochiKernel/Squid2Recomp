/* Clean-up functions of thread storage slots (nn::os::AllocateTlsSlot's second argument).

   When a thread ends, the console calls them, slot by slot, each with the thread's value still in its slot. The kit forgets them.
   The physics engine has a fixed number of thread entries and gets one back only this way: each new area starts threads that take
   an entry, and after enough areas the list was empty and the game crashed (thread PlacementMgr, f_83a56a20).

   The order is the SDK's own (nn::os::detail::TlsManager::InvokeTlsDestructors): a clean-up function is called even if the value
   is 0, and it runs before the SDK's thread exit hook. The kit calls that hook through a64_icall, which is where we come in.
   Hooked in with lld --wrap (scripts/build.py). */
#include "hos.h"

extern const uint64_t hos_thread_exit_hook; /* gen/hos_image.c: where the game keeps the hook's address */

static volatile uint64_t cleanup[HOS_TLS_SLOTS];

void __real_imp__ZN2nn2os15AllocateTlsSlotEPNS0_7TlsSlotEPFvmE(Ctx *c);
void __wrap_imp__ZN2nn2os15AllocateTlsSlotEPNS0_7TlsSlotEPFvmE(Ctx *c) {
    const uint64_t slot = c->x[0], fn = c->x[1];
    __real_imp__ZN2nn2os15AllocateTlsSlotEPNS0_7TlsSlotEPFvmE(c);
    if ((uint32_t)c->x[0]) return;
    const uint32_t i = G32(slot);
    if (i < HOS_TLS_SLOTS) cleanup[i] = fn;
    if (fn) hos_log("threads: storage slot %u is cleaned up by %#llx", i, (unsigned long long)fn);
}

void __real_imp__ZN2nn2os11FreeTlsSlotENS0_7TlsSlotE(Ctx *c);
void __wrap_imp__ZN2nn2os11FreeTlsSlotENS0_7TlsSlotE(Ctx *c) {
    const uint32_t i = (uint32_t)c->x[0];
    if (i < HOS_TLS_SLOTS) cleanup[i] = 0;
    __real_imp__ZN2nn2os11FreeTlsSlotENS0_7TlsSlotE(c);
}

void __real_a64_icall(Ctx *c, uint64_t target);
void __wrap_a64_icall(Ctx *c, uint64_t target) {
    if (hos_thread_exit_hook && target && target == G64(hos_thread_exit_hook)) {
        static volatile int ended;
        const uint64_t x0 = c->x[0];
        uint64_t *slots = hos_tls_slots((HosThread *)c->thread);
        int cleaned = 0;
        for (int i = 0; i < HOS_TLS_SLOTS; i++) {
            const uint64_t fn = cleanup[i];
            if (fn) {
                cleaned += slots[i] != 0;
                c->x[0] = slots[i];
                __real_a64_icall(c, fn);
            }
            slots[i] = 0;
        }
        const int n = __atomic_add_fetch(&ended, 1, __ATOMIC_RELAXED);
        if (cleaned) hos_log("threads: %d ended so far, this one gave back %d slots", n, cleaned);
        c->x[0] = x0;
    }
    __real_a64_icall(c, target);
}
