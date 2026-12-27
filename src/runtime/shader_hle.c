/* One shader instruction that the kit's translator refuses.

   The compute program 048439bbb2371e35 was never run, because its instruction "R = 0 * 0 - constant" (IMAD with a negated constant) made
   the translator give up on the whole program. The game uses it in some levels only. The translator does know IADD3, which gives the same
   number, so the instruction is written that way in a copy of the code first. Everything else goes through as it is.

   The kit's function is weak, so this one takes its place. scripts/kit_patches.py gives the kit's own a second name. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct { uint32_t w[4]; } Instruction;

#define RULES _ZN6Shader6Ampere19LowerToMaxwellRulesENSt3__14spanIKNS0_11InstructionELm18446744073709551615EEE
void *kit_lower_rules(void *result, const Instruction *code, size_t count);

/* IMAD Rd = RZ * RZ - c[bank][offset], low 32 bits, no carry in or out; any guard predicate. The guard and Rd stay. */
static int is_negated_constant(const Instruction *i) {
    return (i->w[0] & 0xff000fff) == 0xff000624 && (i->w[1] & 0xc0000000) == 0x80000000 && (i->w[2] & ~0x200u) == 0x078e00ff;
}

void *RULES(void *result, const Instruction *code, size_t count) {
    Instruction *copy = NULL;
    for (size_t k = 0; k < count; k++) {
        if (!is_negated_constant(&code[k])) continue;
        if (!copy) {
            if (!(copy = malloc(count * sizeof *copy))) break;
            memcpy(copy, code, count * sizeof *copy);
        }
        copy[k].w[0] = (code[k].w[0] & ~0xfffu) | 0xa10; /* IADD3 Rd = RZ - c[bank][offset] + RZ */
        copy[k].w[2] = 0x07ffe0ff;
    }
    kit_lower_rules(result, copy ? copy : code, count);
    free(copy);
    return result;
}
