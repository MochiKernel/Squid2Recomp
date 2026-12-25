/* nn::audio: the "remove effect" and "can it be removed yet?" functions the kit does not have. Its stubs leave the answer
   unset (x0 stays a pointer, bit 0 = 0), so the game believes the effect can never be removed and waits forever. */
#include "hos.h"

#define REMOVABLE(sym) HLE(sym) { RET(1); }
/* The kit has no structure for these effects (no Add either), so there is nothing to remove. */
#define NOTHING(sym) HLE(sym) { (void)c; }

REMOVABLE(_ZN2nn5audio16IsDelayRemovableEPKNS0_9DelayTypeE)
REMOVABLE(_ZN2nn5audio18IsCaptureRemovableEPKNS0_11CaptureTypeE)
REMOVABLE(_ZN2nn5audio21IsCompressorRemovableEPKNS0_14CompressorTypeE)

NOTHING(_ZN2nn5audio11RemoveDelayEPNS0_19AudioRendererConfigEPNS0_9DelayTypeEPNS0_12FinalMixTypeE)
NOTHING(_ZN2nn5audio11RemoveDelayEPNS0_19AudioRendererConfigEPNS0_9DelayTypeEPNS0_10SubMixTypeE)
NOTHING(_ZN2nn5audio12RemoveReverbEPNS0_19AudioRendererConfigEPNS0_10ReverbTypeEPNS0_12FinalMixTypeE)
NOTHING(_ZN2nn5audio12RemoveReverbEPNS0_19AudioRendererConfigEPNS0_10ReverbTypeEPNS0_10SubMixTypeE)
NOTHING(_ZN2nn5audio13RemoveCaptureEPNS0_19AudioRendererConfigEPNS0_11CaptureTypeEPNS0_12FinalMixTypeE)
NOTHING(_ZN2nn5audio13RemoveCaptureEPNS0_19AudioRendererConfigEPNS0_11CaptureTypeEPNS0_10SubMixTypeE)
NOTHING(_ZN2nn5audio16RemoveCompressorEPNS0_19AudioRendererConfigEPNS0_14CompressorTypeEPNS0_12FinalMixTypeE)
NOTHING(_ZN2nn5audio16RemoveCompressorEPNS0_19AudioRendererConfigEPNS0_14CompressorTypeEPNS0_10SubMixTypeE)
NOTHING(_ZN2nn5audio17RemoveBufferMixerEPNS0_19AudioRendererConfigEPNS0_15BufferMixerTypeEPNS0_12FinalMixTypeE)
NOTHING(_ZN2nn5audio17RemoveBufferMixerEPNS0_19AudioRendererConfigEPNS0_15BufferMixerTypeEPNS0_10SubMixTypeE)
NOTHING(_ZN2nn5audio18RemoveBiquadFilterEPNS0_19AudioRendererConfigEPNS0_16BiquadFilterTypeEPNS0_12FinalMixTypeE)
NOTHING(_ZN2nn5audio18RemoveBiquadFilterEPNS0_19AudioRendererConfigEPNS0_16BiquadFilterTypeEPNS0_10SubMixTypeE)
NOTHING(_ZN2nn5audio18RemoveLightLimiterEPNS0_19AudioRendererConfigEPNS0_16LightLimiterTypeEPNS0_12FinalMixTypeE)
NOTHING(_ZN2nn5audio18RemoveLightLimiterEPNS0_19AudioRendererConfigEPNS0_16LightLimiterTypeEPNS0_10SubMixTypeE)
NOTHING(_ZN2nn5audio24RemoveCircularBufferSinkEPNS0_19AudioRendererConfigEPNS0_22CircularBufferSinkTypeEPNS0_12FinalMixTypeE)

/* I3DL2 reverb: the kit can add one but not remove it. At least switch it off (its slot in the kit is not given back). */
void imp__ZN2nn5audio21SetI3dl2ReverbEnabledEPNS0_15I3dl2ReverbTypeEb(Ctx *c);
static void remove_i3dl2(Ctx *c) {
    static int logged;
    if (logged < 20 && ++logged) hos_log("audiofx: RemoveI3dl2Reverb %llx", (unsigned long long)ARG(1));
    const uint64_t obj = c->x[1];
    c->x[0] = obj;
    c->x[1] = 0;
    imp__ZN2nn5audio21SetI3dl2ReverbEnabledEPNS0_15I3dl2ReverbTypeEb(c);
    G64(obj) = 0;   /* like the SDK: the object is empty again, so the game adds it back next time */
}
HLE(_ZN2nn5audio17RemoveI3dl2ReverbEPNS0_19AudioRendererConfigEPNS0_15I3dl2ReverbTypeEPNS0_12FinalMixTypeE) { remove_i3dl2(c); }
HLE(_ZN2nn5audio17RemoveI3dl2ReverbEPNS0_19AudioRendererConfigEPNS0_15I3dl2ReverbTypeEPNS0_10SubMixTypeE) { remove_i3dl2(c); }

/* Aux: the kit answers "removable" only after its audio thread has handled the disable command. For other effects it says
   yes at once, so Aux does the same (disable and remove are handled in order). Hooked in with lld --wrap (scripts/build.py). */
void __real_imp__ZN2nn5audio14IsAuxRemovableEPKNS0_7AuxTypeE(Ctx *c);
void __wrap_imp__ZN2nn5audio14IsAuxRemovableEPKNS0_7AuxTypeE(Ctx *c) {
    static int logged;
    const unsigned long long aux = ARG(0);
    __real_imp__ZN2nn5audio14IsAuxRemovableEPKNS0_7AuxTypeE(c);
    if (logged < 30 && ++logged) hos_log("audiofx: IsAuxRemovable %llx kit=%d, answered 1", aux, (int)(c->x[0] & 1));
    RET(1);
}


/* The SDK empties the object when it is released. The kit does not, so the game thinks the sound bus / splitter / Aux still
   exists (it checks the pointer in the object) and never acquires it again: every sound on that bus goes silent. */
#define RELEASE(sym, label) \
    void __real_imp_##sym(Ctx *c); \
    void __wrap_imp_##sym(Ctx *c) { \
        static int logged; \
        const uint64_t obj = ARG(1); \
        if (logged < 20 && ++logged) hos_log("audiofx: " label " %llx", (unsigned long long)obj); \
        __real_imp_##sym(c); \
        if (obj) G64(obj) = 0; \
    }
RELEASE(_ZN2nn5audio13ReleaseSubMixEPNS0_19AudioRendererConfigEPNS0_10SubMixTypeE, "ReleaseSubMix")
RELEASE(_ZN2nn5audio15ReleaseFinalMixEPNS0_19AudioRendererConfigEPNS0_12FinalMixTypeE, "ReleaseFinalMix")
RELEASE(_ZN2nn5audio15ReleaseSplitterEPNS0_19AudioRendererConfigEPNS0_12SplitterTypeE, "ReleaseSplitter")
RELEASE(_ZN2nn5audio9RemoveAuxEPNS0_19AudioRendererConfigEPNS0_7AuxTypeEPNS0_10SubMixTypeE, "RemoveAux")
RELEASE(_ZN2nn5audio9RemoveAuxEPNS0_19AudioRendererConfigEPNS0_7AuxTypeEPNS0_12FinalMixTypeE, "RemoveAux")

void __real_imp__ZN2nn5audio13AcquireSubMixEPNS0_19AudioRendererConfigEPNS0_10SubMixTypeEii(Ctx *c);
void __wrap_imp__ZN2nn5audio13AcquireSubMixEPNS0_19AudioRendererConfigEPNS0_10SubMixTypeEii(Ctx *c) {
    static int logged;
    const uint64_t obj = ARG(1);
    __real_imp__ZN2nn5audio13AcquireSubMixEPNS0_19AudioRendererConfigEPNS0_10SubMixTypeEii(c);
    if (logged < 40 && ++logged) hos_log("audiofx: AcquireSubMix %llx -> %d", (unsigned long long)obj, (int)(c->x[0] & 1));
}

/* The kit never gives reverb slots back (there are 16). When they run out, answer success without the reverb: no abort. */
#define ADD_REVERB(sym) \
    void __real_imp_##sym(Ctx *c); \
    void __wrap_imp_##sym(Ctx *c) { \
        static int logged; \
        __real_imp_##sym(c); \
        if (c->x[0]) { \
            if (logged < 10 && ++logged) hos_log("audiofx: no reverb slot left, going on without it"); \
            RET(0); \
        } \
    }
ADD_REVERB(_ZN2nn5audio14AddI3dl2ReverbEPNS0_19AudioRendererConfigEPNS0_15I3dl2ReverbTypeEPvmPNS0_10SubMixTypeEi)
ADD_REVERB(_ZN2nn5audio14AddI3dl2ReverbEPNS0_19AudioRendererConfigEPNS0_15I3dl2ReverbTypeEPvmPNS0_12FinalMixTypeEi)
