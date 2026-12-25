


















#include "ppc.h"
#include "modules.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

unsigned long long g_jit_runs, g_jit_insns, g_jit_stale;
static int jit_on = -1, jit_hot_n = -1;

#define JB_N 65536u
static JitBlock *jb[JB_N];
static unsigned njb;

static inline unsigned jh(u32 pc) { return (pc >> 2) * 2654435761u >> 16 & (JB_N - 1); }

void jit_register(JitBlock *b) {
    if (njb >= JB_N / 2) return;
    unsigned h = jh(b->pc);
    while (jb[h]) {
        JitBlock *o = jb[h];
        if (o->pc == b->pc) {
            b->next = o->next; o->next = b; return;
        }
        h = (h + 1) & (JB_N - 1);
    }
    jb[h] = b; njb++;
}

static int enabled(void) {
    if (jit_on < 0) { const char *e = getenv("JIT"); jit_on = !(e && atoi(e) == 0); }
    return jit_on;
}


JitBlock *jit_find(u32 pc) {
    if (!njb || !enabled()) return NULL;
    unsigned h = jh(pc);
    for (JitBlock *b; (b = jb[h]); h = (h + 1) & (JB_N - 1)) {
        if (b->pc != pc) continue;
        for (; b; b = b->next) {
            if (b->epoch != g_code_epoch) {
                u32 k = 0;
                while (k < b->n && rd32(pc + 4 * k) == b->words[k]) k++;
                b->ok = k == b->n; b->epoch = g_code_epoch;
                if (!b->ok) g_jit_stale++;
            }
            if (b->ok) return b;
        }
        return NULL;
    }
    return NULL;
}


#define HOT_N 65536u
static struct { u32 pc; u32 n; } hot[HOT_N];
void learn_block(u32 pc, const u32 *w, u32 n);


static int ends_block(u32 w) {
    u32 op = w >> 26, xo = (w >> 1) & 0x3FF;
    if (op >= 16 && op <= 19) return 1;
    if (op == 3 || (op == 31 && (xo == 4 || xo == 146 || xo == 83))) return 1;
    return w == 0;
}
static int learn_blocks = -1;
void jit_hot(u32 pc) {


    if (learn_blocks < 0) { const char *e = getenv("JIT_LEARN"); learn_blocks = e && atoi(e) != 0; }
    if (!learn_blocks || !enabled()) return;
    if (jit_hot_n < 0) { const char *e = getenv("JIT_HOT"); jit_hot_n = e ? atoi(e) : 32; if (jit_hot_n < 1) jit_hot_n = 1; }
    unsigned h = (pc >> 2) & (HOT_N - 1);
    if (hot[h].pc != pc) { hot[h].pc = pc; hot[h].n = 0; }
    if (++hot[h].n != (u32)jit_hot_n) return;
    u32 w[128], n = 0;
    while (n < 128) { u32 x = rd32(pc + 4 * n); if (ends_block(x)) break; w[n++] = x; }
    if (n >= 2) learn_block(pc, w, n);
}

void jit_stats(void) {
    if (g_jit_runs || njb)
        fprintf(stderr, "[stats] run-time code blocks: %u translated, %llu runs (%llu instructions), %llu found changed\n",
                njb, g_jit_runs, g_jit_insns, g_jit_stale);
}
