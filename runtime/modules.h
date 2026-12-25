
#pragma once
#include "ppc.h"
typedef struct { u32 addr; GuestFn fn; } FnEnt;



typedef struct { u32 canon, size; int exec; } RelSec;
typedef struct { u32 id; unsigned nsec; const RelSec *sec; u32 *rb; int linked; int slot; } RelInfo;
typedef struct GuestModule {
    const char *name, *file;
    const FnEnt *funcs; unsigned nfuncs;
    u32 entry, code_lo, code_hi;
    const u32 *samp_addr, *samp_val; unsigned nsamp;

    struct GuestModule *next;
    int resident; unsigned gen;
    RelInfo *rel;
    int exact;

} GuestModule;
void rt_register_module(GuestModule *m);


typedef struct JitBlock {
    u32 pc, n; const u32 *words; u32 (*fn)(Ctx *c);
    u32 epoch; int ok; struct JitBlock *next;
} JitBlock;
void jit_register(JitBlock *b);
JitBlock *jit_find(u32 pc);
void jit_hot(u32 pc);
extern u32 g_code_epoch;
extern unsigned long long g_jit_runs, g_jit_insns;
u32 rel_addr(u32 id, int sec, u32 add);
u32 guest_func_start(u32 addr, u32 *canon);
u32 guest_code_addr(u32 canon);
