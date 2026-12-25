/* nn::ngc::ProfanityFilter (the word filter for character names). The SDK asks for the ngc:u service, which the kit does not
   have, so it aborts (svcBreak) and the app closes. We are offline: answer success, with no words masked.
   Hooked in with lld --wrap (scripts/build.py). These addresses are for game version 1.1.1 only. */
#include "hos.h"

void __wrap_f_854adee0(Ctx *c) { RET(0); }   /* Initialize(work, size) */
void __wrap_f_854aed50(Ctx *c) { (void)c; }  /* SkipAtSignCheck(mode) */
void __wrap_f_854ade20(Ctx *c) { RET(0); }   /* Finalize() */

/* MaskProfanityWordsInText(int *count, char *text, size): the text is left as it is, 0 words masked */
void __wrap_f_854ae760(Ctx *c) {
    if (ARG(1)) G32(ARG(1)) = 0;
    RET(0);
}
