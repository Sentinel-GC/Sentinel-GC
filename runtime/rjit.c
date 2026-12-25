




















#include "ppc.h"
#include "modules.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "third_party/tcc/libtcc.h"

int interp_step(Ctx *c, u32 pc, u32 w, u32 *npc);
extern unsigned g_code_epoch;
unsigned long long g_rj_compiled, g_rj_failed, g_rj_runs, g_rj_stale, g_rj_checkw, g_rj_words, g_rj_xbytes, g_rj_xregions;
static double g_rj_ctime;
#include <time.h>
static double now_s(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec * 1e-9; }

typedef u32 (*RjFn)(Ctx *);
typedef struct RjRegion {
    u32 pc, n;
    u32 *words;
    unsigned epoch;
    RjFn fn;
    TCCState *s;
    unsigned pending, hits;
    unsigned verified;
    struct RjRegion *next;
} RjRegion;

#define RJ_N 65536u
static long rjv_max = -1, rjv_done, rjv_bad, rjv_skip, rjv_clock, rjv_fail;
static RjRegion *rj[RJ_N];
static u16 hot[RJ_N];
static int rj_on = -1, rj_hot = 64, rj_max = 512, rj_stats, rj_batch = 64;
static RjRegion *queue[1024]; static int nq;
static inline unsigned rh(u32 pc) { return (pc >> 2) * 2654435761u >> 16 & (RJ_N - 1); }


extern u32 g_rj_ret;
static void rj_irqchk2(Ctx *c);
static void rj_irqchk(Ctx *c) { rj_irqchk2(c); }
static int rj_cond(Ctx *c, int bo, int bi) {
    int ok = 1;
    if (!(bo & 4)) { c->ctr--; ok = (bo & 2) ? c->ctr == 0 : c->ctr != 0; }
    if (!(bo & 16)) ok = ok && (((bo & 8) != 0) == (CRB(bi) != 0));
    return ok;
}
int g_rj_trace;
static void rj_exec(Ctx *c, u32 pc, u32 w) { u32 npc = pc + 4; interp_step(c, pc, w, &npc); if (g_rj_trace) { unsigned long long hsh = 0; for (int k = 0; k < 32; k++) { unsigned long long u, v; memcpy(&u, &c->f[k], 8); memcpy(&v, &c->ps1[k], 8); hsh = hsh * 31 + u * 7 + v; } printf("X %08x fh %016llx r17 %08x\n", pc, hsh, c->r[17]); } }

extern u32 g_rj_icall;
static int rj_call(Ctx *c, u32 tg, u32 ret) {
    c->lr = ret;
    GuestFn f = lookup_function(tg);
    if (f) { u32 r = g_rj_ret; f(c); g_rj_ret = r; return 1; }
    g_rj_icall = ret;
    return 0;
}
u32 rjit_blr(Ctx *c, u32 pc);









static void rj_irqchk2(Ctx *c) { u32 r = g_rj_ret, k = g_rj_icall; g_rj_icall = 0; IRQCHK(); g_rj_ret = r; g_rj_icall = k; }
typedef struct { u32 pc; unsigned epoch; RjFn fn; } RjCacheE;
RjCacheE g_rjc[65536];
static u64 rj_s2d(u32 b) { return f64_bits(f32_from_bits(b)); }
static u32 rj_d2s(u64 b) { return f32_bits(f64_from_bits(b)); }
static u64 rj_rd64(u32 a) { return rd64(a); }
static void rj_wr64(u32 a, u64 v) { wr64(a, v); }
static u32 rj_rd32(u32 a) { return rd32(a); }
static u32 rj_rd16(u32 a) { return rd16(a); }
static u32 rj_rd8(u32 a) { return rd8(a); }
static void rj_wr32(u32 a, u32 v) { wr32(a, v); }
static void rj_wr16(u32 a, u32 v) { wr16(a, v); }
static void rj_wr8(u32 a, u32 v) { wr8(a, v); }






static char prelude[4096];
static void make_prelude(void) {
    extern u8 *g_mem;
    snprintf(prelude, sizeof prelude,
    "typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32; typedef unsigned long long u64;\n"
    "typedef signed char s8; typedef short s16; typedef int s32; typedef long long s64;\n"
    "typedef struct Ctx { u32 r[32]; double f[32]; double ps1[32]; u8 cr[8]; u32 lr, ctr; u32 xer_so, xer_ov, xer_ca, xer_bc;\n"
    "  u32 fpscr, msr; u32 sr[16]; u32 spr[1024]; u32 reserve, reserve_addr; } Ctx;\n"
    "#define MEM ((u8 *)0x%llxULL)\n"
    "#define rj_irqchk ((void (*)(Ctx *))0x%llxULL)\n"
    "#define rj_blr ((u32 (*)(Ctx *, u32))0x%llxULL)\n"
    "#define rj_cond ((int (*)(Ctx *, int, int))0x%llxULL)\n"
    "#define rj_exec ((void (*)(Ctx *, u32, u32))0x%llxULL)\n"
    "#define rj_call ((int (*)(Ctx *, u32, u32))0x%llxULL)\n"
    "#define rj_rd32 ((u32 (*)(u32))0x%llxULL)\n"
    "#define rj_rd16 ((u32 (*)(u32))0x%llxULL)\n"
    "#define rj_rd8 ((u32 (*)(u32))0x%llxULL)\n"
    "#define rj_wr32 ((void (*)(u32, u32))0x%llxULL)\n"
    "#define rj_wr16 ((void (*)(u32, u32))0x%llxULL)\n"
    "#define rj_wr8 ((void (*)(u32, u32))0x%llxULL)\n"
    "#define R(n) c->r[n]\n"
    "#define CRB(bi) ((c->cr[(bi) >> 2] >> (3 - ((bi) & 3))) & 1)\n"
    "#define SETCR0(v) (c->cr[0] = (u8)(((s32)(v) < 0 ? 8 : (s32)(v) > 0 ? 4 : 2) | (c->xer_so & 1)))\n"
    "#define CMPS(f, a, b) (c->cr[f] = (u8)(((s32)(a) < (s32)(b) ? 8 : (s32)(a) > (s32)(b) ? 4 : 2) | (c->xer_so & 1)))\n"
    "#define CMPU(f, a, b) (c->cr[f] = (u8)(((u32)(a) < (u32)(b) ? 8 : (u32)(a) > (u32)(b) ? 4 : 2) | (c->xer_so & 1)))\n"
    "#define ROTL(x, n) (((u32)(x) << ((n) & 31)) | ((u32)(x) >> ((32 - ((n) & 31)) & 31)))\n"
    "#define RAMQ(a) ((((a) >> 24) & 0x3E) == 0 && (((a) >> 24) & 0xC0) != 0x40)\n"
    "#define RAMQ4(a) (((a) & 0x3E000003) == 0 && (((a) >> 30) != 1))\n"
    "#define BSW(v) ({ u32 _v = (v); __asm__(\"bswap %%0\" : \"+r\"(_v)); _v; })\n"
    "#define RD32(x) ({ u32 _a = (x); RAMQ4(_a) ? BSW(*(u32 *)(MEM + (_a & 0x01FFFFFF))) : rj_rd32(_a); })\n"
    "#define RD16(x) ({ u32 _a = (x); u32 _r; if (RAMQ(_a) && !(_a & 1)) { u8 *_p = MEM + (_a & 0x01FFFFFF); _r = (u32)_p[0] << 8 | _p[1]; } else _r = rj_rd16(_a); _r; })\n"
    "#define RD8(x) ({ u32 _a = (x); RAMQ(_a) ? (u32)MEM[_a & 0x01FFFFFF] : rj_rd8(_a); })\n"
    "#define WR32(x, y) do { u32 _a = (x), _w = (y); if (RAMQ4(_a)) *(u32 *)(MEM + (_a & 0x01FFFFFF)) = BSW(_w); else rj_wr32(_a, _w); } while (0)\n"
    "#define WR16(x, y) do { u32 _a = (x), _w = (y); if (RAMQ(_a) && !(_a & 1)) { u8 *_p = MEM + (_a & 0x01FFFFFF); _p[0] = (u8)(_w >> 8); _p[1] = (u8)_w; } else rj_wr16(_a, _w); } while (0)\n"
    "#define WR8(x, y) do { u32 _a = (x), _w = (y); if (RAMQ(_a)) MEM[_a & 0x01FFFFFF] = (u8)_w; else rj_wr8(_a, _w); } while (0)\n",
    (unsigned long long)(uintptr_t)g_mem, (unsigned long long)(uintptr_t)rj_irqchk2, (unsigned long long)(uintptr_t)rjit_blr, (unsigned long long)(uintptr_t)rj_cond,
    (unsigned long long)(uintptr_t)rj_exec, (unsigned long long)(uintptr_t)rj_call, (unsigned long long)(uintptr_t)rj_rd32,
    (unsigned long long)(uintptr_t)rj_rd16, (unsigned long long)(uintptr_t)rj_rd8, (unsigned long long)(uintptr_t)rj_wr32,
    (unsigned long long)(uintptr_t)rj_wr16, (unsigned long long)(uintptr_t)rj_wr8);
}

static u32 mask32(int mb, int me) {
    return mb <= me ? (0xFFFFFFFFu >> mb) & (0xFFFFFFFFu << (31 - me)) : (0xFFFFFFFFu >> mb) | (0xFFFFFFFFu << (31 - me));
}


typedef struct { char *p; size_t n, cap; } Buf;
static void bput(Buf *b, const char *fmt, ...) __attribute__((format(printf, 2, 3)));
#include <stdarg.h>
static void bput(Buf *b, const char *fmt, ...) {
    va_list ap;
    for (;;) {
        va_start(ap, fmt);
        int k = vsnprintf(b->p + b->n, b->cap - b->n, fmt, ap);
        va_end(ap);
        if (k >= 0 && b->n + (size_t)k < b->cap) { b->n += (size_t)k; return; }
        b->cap = b->cap * 2 + 4096; b->p = realloc(b->p, b->cap);
    }
}


enum { K_PLAIN, K_BRANCH, K_EXIT, K_BLR };
static int is_ram_code(u32 a) { u32 hi = a >> 24; return hi == 0x80 || hi == 0x81; }
static int kind_of(u32 w) {
    int op = w >> 26;
    if (op == 16 || op == 18) return K_BRANCH;
    if (op == 17) return K_EXIT;
    if (op == 3) return K_EXIT;
    if (op == 19) {
        int xo = (w >> 1) & 0x3FF;
        if (xo == 16 && ((w >> 21) & 20) == 20 && !(w & 1)) return K_BLR;
        if (xo == 16 || xo == 528 || xo == 50) return K_EXIT;
        if (xo == 150 || xo == 0) return K_PLAIN;
        return K_PLAIN;
    }
    if (op == 31) {
        int xo = (w >> 1) & 0x3FF;
        if (xo == 4) return K_EXIT;
        if (xo == 982 || xo == 86 || xo == 54 || xo == 470) return K_EXIT;
        if (xo == 146 || xo == 178 || xo == 210 || xo == 242 || xo == 595 || xo == 659) return K_EXIT;
    }
    if (op == 0 || op == 1 || op == 2 || op == 5 || op == 6 || op == 9 || op == 22 || op == 30 || op == 58 || op == 62)
        return K_EXIT;
    return K_PLAIN;
}


static int emit_insn(Buf *b, u32 pc, u32 w) {
    int op = w >> 26, rd = (w >> 21) & 31, ra = (w >> 16) & 31, rb = (w >> 11) & 31, rc = w & 1;
    u32 si = (u32)(s32)(s16)(w & 0xFFFF), ui = w & 0xFFFF;
    char A[24]; if (ra) snprintf(A, sizeof A, "R(%d)", ra); else snprintf(A, sizeof A, "0u");
    switch (op) {
    case 14: bput(b, "R(%d) = %s + 0x%xu;", rd, A, si); return 1;
    case 15: bput(b, "R(%d) = %s + 0x%xu;", rd, A, ui << 16); return 1;
    case 24: bput(b, "R(%d) = R(%d) | 0x%xu;", ra, rd, ui); return 1;
    case 25: bput(b, "R(%d) = R(%d) | 0x%xu;", ra, rd, ui << 16); return 1;
    case 26: bput(b, "R(%d) = R(%d) ^ 0x%xu;", ra, rd, ui); return 1;
    case 27: bput(b, "R(%d) = R(%d) ^ 0x%xu;", ra, rd, ui << 16); return 1;
    case 28: bput(b, "R(%d) = R(%d) & 0x%xu; SETCR0(R(%d));", ra, rd, ui, ra); return 1;
    case 29: bput(b, "R(%d) = R(%d) & 0x%xu; SETCR0(R(%d));", ra, rd, ui << 16, ra); return 1;
    case 7: bput(b, "R(%d) = (u32)((s32)R(%d) * (s32)0x%xu);", rd, ra, si); return 1;
    case 10: bput(b, "CMPU(%d, R(%d), 0x%xu);", rd >> 2, ra, ui); return 1;
    case 11: bput(b, "CMPS(%d, (s32)R(%d), (s32)0x%xu);", rd >> 2, ra, si); return 1;
    case 12: bput(b, "{ u32 t = R(%d); R(%d) = t + 0x%xu; c->xer_ca = R(%d) < t; }", ra, rd, si, rd); return 1;
    case 13: bput(b, "{ u32 t = R(%d); R(%d) = t + 0x%xu; c->xer_ca = R(%d) < t; SETCR0(R(%d)); }", ra, rd, si, rd, rd); return 1;
    case 21: bput(b, "R(%d) = ROTL(R(%d), %d) & 0x%xu;", ra, rd, rb, mask32((w >> 6) & 31, (w >> 1) & 31)); if (rc) bput(b, " SETCR0(R(%d));", ra); return 1;
    case 20: { u32 m = mask32((w >> 6) & 31, (w >> 1) & 31); bput(b, "R(%d) = (ROTL(R(%d), %d) & 0x%xu) | (R(%d) & 0x%xu);", ra, rd, rb, m, ra, ~m); if (rc) bput(b, " SETCR0(R(%d));", ra); return 1; }
    case 32: bput(b, "R(%d) = RD32(%s + 0x%xu);", rd, A, si); return 1;
    case 34: bput(b, "R(%d) = RD8(%s + 0x%xu);", rd, A, si); return 1;
    case 40: bput(b, "R(%d) = RD16(%s + 0x%xu);", rd, A, si); return 1;
    case 42: bput(b, "R(%d) = (u32)(s32)(s16)RD16(%s + 0x%xu);", rd, A, si); return 1;
    case 36: bput(b, "WR32(%s + 0x%xu, R(%d));", A, si, rd); return 1;
    case 38: bput(b, "WR8(%s + 0x%xu, R(%d));", A, si, rd); return 1;
    case 44: bput(b, "WR16(%s + 0x%xu, R(%d));", A, si, rd); return 1;
    case 33: if (!ra || ra == rd) return 0; bput(b, "{ u32 e = R(%d) + 0x%xu; R(%d) = RD32(e); R(%d) = e; }", ra, si, rd, ra); return 1;
    case 37: if (!ra) return 0; bput(b, "{ u32 e = R(%d) + 0x%xu; WR32(e, R(%d)); R(%d) = e; }", ra, si, rd, ra); return 1;
    case 31: {
        int xo = (w >> 1) & 0x3FF, oe = (w >> 10) & 1;
        char Bx[24]; snprintf(Bx, sizeof Bx, "R(%d)", rb);
        switch (xo) {
        case 266: if (oe) return 0; bput(b, "R(%d) = R(%d) + R(%d);", rd, ra, rb); if (rc) bput(b, " SETCR0(R(%d));", rd); return 1;
        case 40: if (oe) return 0; bput(b, "R(%d) = R(%d) - R(%d);", rd, rb, ra); if (rc) bput(b, " SETCR0(R(%d));", rd); return 1;
        case 104: if (oe) return 0; bput(b, "R(%d) = (u32)-(s32)R(%d);", rd, ra); if (rc) bput(b, " SETCR0(R(%d));", rd); return 1;
        case 235: if (oe) return 0; bput(b, "R(%d) = (u32)((s32)R(%d) * (s32)R(%d));", rd, ra, rb); if (rc) bput(b, " SETCR0(R(%d));", rd); return 1;
        case 11: bput(b, "R(%d) = (u32)(((u64)R(%d) * R(%d)) >> 32);", rd, ra, rb); if (rc) bput(b, " SETCR0(R(%d));", rd); return 1;
        case 75: bput(b, "R(%d) = (u32)(((s64)(s32)R(%d) * (s32)R(%d)) >> 32);", rd, ra, rb); if (rc) bput(b, " SETCR0(R(%d));", rd); return 1;
        case 0: bput(b, "CMPS(%d, (s32)R(%d), (s32)R(%d));", rd >> 2, ra, rb); return 1;
        case 32: bput(b, "CMPU(%d, R(%d), R(%d));", rd >> 2, ra, rb); return 1;
        case 28: bput(b, "R(%d) = R(%d) & R(%d);", ra, rd, rb); break;
        case 60: bput(b, "R(%d) = R(%d) & ~R(%d);", ra, rd, rb); break;
        case 444: bput(b, "R(%d) = R(%d) | R(%d);", ra, rd, rb); break;
        case 412: bput(b, "R(%d) = R(%d) | ~R(%d);", ra, rd, rb); break;
        case 316: bput(b, "R(%d) = R(%d) ^ R(%d);", ra, rd, rb); break;
        case 124: bput(b, "R(%d) = ~(R(%d) | R(%d));", ra, rd, rb); break;
        case 476: bput(b, "R(%d) = ~(R(%d) & R(%d));", ra, rd, rb); break;
        case 284: bput(b, "R(%d) = ~(R(%d) ^ R(%d));", ra, rd, rb); break;
        case 24: bput(b, "{ u32 s = R(%d) & 63; R(%d) = (s & 0x20) ? 0 : (R(%d) << s); }", rb, ra, rd); break;
        case 536: bput(b, "{ u32 s = R(%d) & 63; R(%d) = (s & 0x20) ? 0 : (R(%d) >> s); }", rb, ra, rd); break;
        case 954: bput(b, "R(%d) = (u32)(s32)(s8)R(%d);", ra, rd); break;
        case 922: bput(b, "R(%d) = (u32)(s32)(s16)R(%d);", ra, rd); break;
        case 824:
            if (rb == 0) bput(b, "R(%d) = R(%d); c->xer_ca = 0;", ra, rd);
            else bput(b, "{ u32 t = R(%d); R(%d) = (u32)((s32)t >> %d); c->xer_ca = ((s32)t < 0) && (t & 0x%xu); }", rd, ra, rb, (1u << rb) - 1);
            break;
        case 23: bput(b, "R(%d) = RD32(%s + %s);", rd, A, Bx); return 1;
        case 87: bput(b, "R(%d) = RD8(%s + %s);", rd, A, Bx); return 1;
        case 279: bput(b, "R(%d) = RD16(%s + %s);", rd, A, Bx); return 1;
        case 343: bput(b, "R(%d) = (u32)(s32)(s16)RD16(%s + %s);", rd, A, Bx); return 1;
        case 151: bput(b, "WR32(%s + %s, R(%d));", A, Bx, rd); return 1;
        case 215: bput(b, "WR8(%s + %s, R(%d));", A, Bx, rd); return 1;
        case 407: bput(b, "WR16(%s + %s, R(%d));", A, Bx, rd); return 1;
        case 339: { int spr = ((w >> 16) & 31) | (((w >> 11) & 31) << 5);
            if (spr == 8) { bput(b, "R(%d) = c->lr;", rd); return 1; }
            if (spr == 9) { bput(b, "R(%d) = c->ctr;", rd); return 1; }
            return 0; }
        case 467: { int spr = ((w >> 16) & 31) | (((w >> 11) & 31) << 5);
            if (spr == 8) { bput(b, "c->lr = R(%d);", rd); return 1; }
            if (spr == 9) { bput(b, "c->ctr = R(%d);", rd); return 1; }
            return 0; }
        default: return 0;
        }
        if (rc) bput(b, " SETCR0(R(%d));", ra);
        return 1;
    }
    }
    return 0;
}


static u32 gen_region(Buf *bp, u32 pc, u32 *scan) {
    Buf b = *bp;
    u32 n = 0, w; int at_exit = 0;
    while (n < (u32)rj_max) {
        w = rd32(pc + 4 * n);
        if (kind_of(w) == K_EXIT) { at_exit = 1; break; }
        if (((w >> 26) == 18 && !(w & 1)) || kind_of(w) == K_BLR) {
            n++;
            break;
        }
        n++;
    }
    *scan = n + at_exit;
    if (n < 3) return 0;
    u32 end = pc + 4 * n;
    bput(&b, "u32 rj_%08x(Ctx *c) {\n", pc);
    for (u32 i = 0; i < n; i++) {
        u32 a = pc + 4 * i; w = rd32(a);
        int op = w >> 26;
        bput(&b, "L%u: ", i);
        if (op == 18) {
            u32 d = w & 0x03FFFFFC; if (d & 0x02000000) d |= 0xFC000000;
            u32 tg = (w & 2) ? d : a + d;
            if (w & 1) {
                bput(&b, "if (!rj_call(c, 0x%xu, 0x%xu)) { rj_irqchk(c); return 0x%xu; }\n", tg, a + 4, tg | 1);
            } else if (lookup_function(tg)) {
                bput(&b, "return 0x%xu;\n", a);
            } else if (tg >= pc && tg < end) {
                if (tg <= a) bput(&b, "rj_irqchk(c); ");
                bput(&b, "goto L%u;\n", (tg - pc) / 4);
            } else {
                if (tg <= a) bput(&b, "rj_irqchk(c); ");
                bput(&b, "return 0x%xu;\n", tg | 1);
            }
            continue;
        }
        if (kind_of(w) == K_BLR) { bput(&b, "return rj_blr(c, 0x%xu);\n", a); continue; }
        if (op == 16) {
            int bo = (w >> 21) & 31, bi = (w >> 16) & 31;
            u32 tg = (w & 2) ? (u32)(s32)(s16)(w & 0xFFFC) : a + (u32)(s32)(s16)(w & 0xFFFC);
            char cond[64];
            if ((bo & 4) && (bo & 16)) snprintf(cond, sizeof cond, "1");
            else if (bo & 4) snprintf(cond, sizeof cond, "(CRB(%d) == %d)", bi, (bo & 8) ? 1 : 0);
            else snprintf(cond, sizeof cond, "rj_cond(c, %d, %d)", bo, bi);
            if (w & 1) {
                if (tg == a + 4) bput(&b, "if (%s) c->lr = 0x%xu;\n", cond, a + 4);
                else bput(&b, "if (%s) { if (!rj_call(c, 0x%xu, 0x%xu)) { rj_irqchk(c); return 0x%xu; } }\n", cond, tg, a + 4, tg | 1);
            } else if (tg >= pc && tg < end) {
                bput(&b, "if (%s) { %sgoto L%u; }\n", cond, tg <= a ? "rj_irqchk(c); " : "", (tg - pc) / 4);
            } else {
                bput(&b, "if (%s) { %sreturn 0x%xu; }\n", cond, tg <= a ? "rj_irqchk(c); " : "", tg | 1);
            }
            continue;
        }
        static int noinl = -1; if (noinl < 0) noinl = getenv("RJIT_NOINLINE") != NULL;
        if (noinl || !emit_insn(&b, a, w)) bput(&b, "rj_exec(c, 0x%xu, 0x%xu);", a, w);
        bput(&b, "\n");
    }

    bput(&b, "return 0x%xu;\n}\n", at_exit ? end : end | 1);
    *bp = b;
    return n;
}

static void snapshot(RjRegion *r, u32 n) {
    free(r->words);
    r->n = n; r->epoch = g_code_epoch; r->words = malloc(4 * (n ? n : 1));
    for (u32 i = 0; i < n; i++) r->words[i] = rd32(r->pc + 4 * i);
}

#include "rjit_x64.inc"
static int rj_backend = -1;


static void flush(void) {
    if (!nq) return;
#ifdef RJ_X64
    if (rj_backend < 0) { const char *e = getenv("RJIT_BACKEND"); rj_backend = !(e && !strcmp(e, "tcc")); }
    if (rj_backend) {
        double t0 = now_s();
        static FILE *mf; static int mo = -1;
        if (mo < 0) { const char *e = getenv("RJIT_MAP"); mo = e != NULL; if (e) mf = fopen(e, "w"); }
        for (int i = 0; i < nq; i++) {
            RjRegion *r = queue[i];
            if (!r->pending) continue;
            r->pending = 0;
            u32 nw = 0, scan = 0;
            r->fn = x64_region(r->pc, &nw, &scan);
            snapshot(r, r->fn ? nw : (scan ? scan : 1));
            if (r->fn) { g_rj_compiled++; g_rj_xregions++; g_rj_words += nw; if (mf) fprintf(mf, "%llx %08x %u\n", (unsigned long long)(uintptr_t)r->fn, r->pc, nw); }
        }
        if (mf) fflush(mf);
        nq = 0;
        g_rj_ctime += now_s() - t0;
        return;
    }
#endif
    if (!prelude[0]) make_prelude();
    double t0 = now_s();
    Buf b = {0};
    bput(&b, "%s\n", prelude);
    u32 ns[1024];
    int any = 0;
    for (int i = 0; i < nq; i++) {
        u32 scan; ns[i] = gen_region(&b, queue[i]->pc, &scan);
        if (!ns[i]) { snapshot(queue[i], scan ? scan : 1); queue[i]->pending = 0; }
        else any = 1;
    }
    TCCState *s = NULL;
    if (any) {
        s = tcc_new();
        tcc_set_output_type(s, TCC_OUTPUT_MEMORY);
        tcc_set_options(s, "-nostdlib");
        if (tcc_compile_string(s, b.p) != 0 || tcc_relocate(s) != 0) {
            g_rj_failed += nq;
            static int said; if (!said++) fprintf(stderr, "[rjit] could not compile a batch of %d regions from %08x (first failure; the interpreter runs them)\n", nq, queue[0]->pc);
            tcc_delete(s); s = NULL;
        }
    }
    static FILE *mf; static int mo = -1;
    if (mo < 0) { const char *e = getenv("RJIT_MAP"); mo = e != NULL; if (e) mf = fopen(e, "w"); }
    for (int i = 0; i < nq; i++) {
        RjRegion *r = queue[i];
        if (!r->pending) continue;
        r->pending = 0;
        char name[16]; snprintf(name, sizeof name, "rj_%08x", r->pc);
        r->fn = s ? (RjFn)tcc_get_symbol(s, name) : NULL;
        snapshot(r, ns[i]);
        if (r->fn) { g_rj_compiled++; g_rj_words += ns[i]; r->s = s; if (mf) fprintf(mf, "%llx %08x %u\n", (unsigned long long)(uintptr_t)r->fn, r->pc, ns[i]); }
    }
    if (mf) fflush(mf);
    if (getenv("RJIT_DUMP")) { static int nd; if (nd++ < 1) fprintf(stderr, "[rjit] batch:\n%s\n", b.p + strlen(prelude)); }
    free(b.p);
    nq = 0;
    g_rj_ctime += now_s() - t0;
}

static int enabled(void) {
    if (rj_on < 0) {
        const char *e = getenv("RJIT"); rj_on = !(e && atoi(e) == 0);
        if (getenv("INTERP_RING") || getenv("INTERP_TRACE")) rj_on = 0;
        if (getenv("RJIT_HOT")) rj_hot = atoi(getenv("RJIT_HOT"));
        { int rjit_verify_on(void); rjit_verify_on(); }
        if (getenv("RJIT_MAX")) rj_max = atoi(getenv("RJIT_MAX"));
        if (rj_max < 8) rj_max = 8;
        if (rj_max > 4096) rj_max = 4096;
        rj_stats = getenv("RJIT_STATS") != NULL;
        if (getenv("RJIT_BATCH")) rj_batch = atoi(getenv("RJIT_BATCH"));
        if (rj_batch < 1) rj_batch = 1;
        if (rj_batch > 1024) rj_batch = 1024;
    }
    return rj_on;
}

static int still_valid(RjRegion *r) {
    if (r->epoch == g_code_epoch) return 1;
    g_rj_checkw += r->n;
    for (u32 i = 0; i < r->n; i++) if (rd32(r->pc + 4 * i) != r->words[i]) return 0;
    r->epoch = g_code_epoch;
    return 1;
}


RjFn rjit_find(u32 pc) {
    if (!enabled()) return NULL;
    unsigned h = rh(pc);
    for (RjRegion **pp = &rj[h], *r; (r = *pp); pp = &r->next) {
        if (r->pc != pc) continue;
        if (r->pending) {
            if (++r->hits < (unsigned)rj_hot * 4) return NULL;
            flush();
            if (!r->fn) return NULL;
        }
        if (still_valid(r)) {
            if (r->fn) g_rj_runs++;
            RjCacheE *ce = &g_rjc[h]; ce->pc = pc; ce->epoch = g_code_epoch; ce->fn = r->fn;
            return r->fn;
        }
        *pp = r->next; g_rj_stale++;
        break;
    }
    if (++hot[h] < rj_hot) return NULL;
    hot[h] = 0;
    if (!is_ram_code(pc)) return NULL;
    RjRegion *r = calloc(1, sizeof *r);
    r->pc = pc; r->pending = 1;
    r->next = rj[h]; rj[h] = r;
    queue[nq++] = r;
    if (nq >= rj_batch) flush();
    return r->pending ? NULL : r->fn;
}

void rjit_stats(void) {
#ifdef RJ_X64
    if (g_rj_fbstat > 0) {
        for (int k = 0; k < 12; k++) {
            int best = -1; for (int i = 0; i < 4096; i++) if (g_rj_fb[i] && (best < 0 || g_rj_fb[i] > g_rj_fb[best])) best = i;
            if (best < 0) break;
            if (best < 64) fprintf(stderr, "[rjit] left to the interpreter: op %d x %u\n", best, g_rj_fb[best]);
            else fprintf(stderr, "[rjit] left to the interpreter: op %d xo %d x %u\n", (int[]){31, 19, 63, 4, 59}[(best - 64) >> 10 & 7], (best - 64) & 0x3FF, g_rj_fb[best]);
            g_rj_fb[best] = 0;
        }
    }
#endif
    if (rjv_max > 0)
        fprintf(stderr, "[rjit] verify: %ld regions checked against the interpreter, %ld differ, %ld not checkable (hardware / slow %ld, clock %ld, check run crashed %ld)\n", rjv_done, rjv_bad, rjv_skip, rjv_skip - rjv_clock - rjv_fail, rjv_clock, rjv_fail);
    if (rj_on > 0 && (rj_stats || g_rj_compiled))
        fprintf(stderr, "[rjit] run-time translation: %llu regions compiled (%llu failed, %llu dropped after code changes), %llu native runs; %.1f s compiling (%llu words), %llu words re-checked after code changes; %s (%llu KB of x86)\n",
                g_rj_compiled, g_rj_failed, g_rj_stale, g_rj_runs, g_rj_ctime, g_rj_words, g_rj_checkw,
                g_rj_xregions ? "x86-64 code generator" : "TinyCC", g_rj_xbytes >> 10);
}










extern int g_rjv_dry, g_rjv_hw;
int g_rjv_want;
static u8 *rjv_snap, *rjv_mem;
int rjit_verify_on(void) {
    if (rjv_max < 0) {
        const char *e = getenv("RJIT_VERIFY"); rjv_max = e && *e ? (atoi(e) > 1 ? atoi(e) : (atoi(e) == 1 ? 400 : 0)) : 0;
#ifdef _WIN32
        if (rjv_max > 0) fprintf(stderr, "[rjit] verify: not available on Windows (it checks in a forked copy of the process)\n");
        rjv_max = 0;
#endif
    }
    return g_rjv_want = rjv_max > 0 && rjv_done + rjv_skip < rjv_max;
}
static int rjv_feq(double a, double b) { return !memcmp(&a, &b, 8) || (a != a && b != b); }
static int rjv_timing(u32 pc, u32 n) {
    for (u32 i = 0; i < n; i++) {
        u32 w = rd32(pc + 4 * i), xo = (w >> 1) & 0x3FF, spr = ((w >> 16) & 31) | ((w >> 6) & 0x3E0);
        if (w >> 26 == 31 && (xo == 371 || ((xo == 339 || xo == 467) && (spr == 268 || spr == 269 || spr == 22 || spr == 284 || spr == 285)))) return 1;
    }
    return 0;
}
#ifndef _WIN32
#include <unistd.h>
#include <signal.h>
#include <sys/wait.h>
#include <fcntl.h>
#include "childguard.h"
static int rjv_errfd = -1;
#include <time.h>

static void rjv_child(Ctx *c, u32 pc, RjFn f, u32 nw) {
    extern u8 *g_mem;
    extern unsigned long long g_poll_target;
    Ctx a = *c; a.msr &= ~0x8000u;
    memcpy(rjv_snap, g_mem, 0x02000000);
    g_rjv_dry = 1; g_rjv_hw = 0; g_poll_target = ~0ull;
    g_gxw.ok = 0;
    *c = a;
    u32 e = f(c);
    Ctx rc = *c; int hw = g_rjv_hw;
    memcpy(rjv_mem, g_mem, 0x02000000);
    memcpy(g_mem, rjv_snap, 0x02000000);
    *c = a; g_rjv_hw = 0;
    u32 q = pc, stop = e & ~1u; long steps = 0;
    while (q != stop && steps++ < 2000000) { u32 npc = q + 4; interp_step(c, q, rd32(q), &npc); q = npc; }
    if (hw || g_rjv_hw) _exit(2);
    char why[600]; int n = snprintf(why, sizeof why, "[rjit] VERIFY MISMATCH: region %08x..%08x (%u words) differs from the interpreter (region/interpreter):", pc, pc + 4 * nw, nw), n0 = n;
    if (q != stop) n += snprintf(why + n, sizeof why - n, " interpreter never reached the exit %08x", stop);
    for (int i = 0; i < 32 && n < 400; i++) if (rc.r[i] != c->r[i]) n += snprintf(why + n, sizeof why - n, " r%d %08x/%08x", i, rc.r[i], c->r[i]);
    for (int i = 0; i < 32 && n < 400; i++) if (!rjv_feq(rc.f[i], c->f[i]) || !rjv_feq(rc.ps1[i], c->ps1[i])) n += snprintf(why + n, sizeof why - n, " f%d", i);
    for (int i = 0; i < 8 && n < 400; i++) if (rc.cr[i] != c->cr[i]) n += snprintf(why + n, sizeof why - n, " cr%d %x/%x", i, rc.cr[i], c->cr[i]);
    if (rc.lr != c->lr && n < 400) n += snprintf(why + n, sizeof why - n, " lr %08x/%08x", rc.lr, c->lr);
    if (rc.ctr != c->ctr && n < 400) n += snprintf(why + n, sizeof why - n, " ctr %08x/%08x", rc.ctr, c->ctr);
    if ((rc.xer_ca != c->xer_ca || rc.xer_so != c->xer_so || rc.xer_ov != c->xer_ov) && n < 400) n += snprintf(why + n, sizeof why - n, " xer");
    if (rc.fpscr != c->fpscr && n < 400) n += snprintf(why + n, sizeof why - n, " fpscr %08x/%08x", rc.fpscr, c->fpscr);
    if (memcmp(rjv_mem, g_mem, 0x02000000))
        for (u32 i = 0; i < 0x02000000; i += 4) if (memcmp(rjv_mem + i, g_mem + i, 4)) { if (n < 400) n += snprintf(why + n, sizeof why - n, " RAM %08x", 0x80000000u | i); break; }
    if (n == n0) _exit(0);
    n += snprintf(why + n, sizeof why - n, "\n[rjit]   words:");
    for (u32 i = 0; i < nw && i < 24 && n < 560; i++) n += snprintf(why + n, sizeof why - n, " %08x", rd32(pc + 4 * i));
    n += snprintf(why + n, sizeof why - n, "\n");
    if (rjv_bad < 20 && write(rjv_errfd >= 0 ? rjv_errfd : 2, why, (size_t)n) < 0) {   }
    _exit(1);
}
#endif
u32 rjit_verify_run(Ctx *c, u32 pc, RjFn f) {
    RjRegion *r = NULL;
    for (RjRegion *q = rj[rh(pc)]; q; q = q->next) if (q->pc == pc && q->fn == f) { r = q; break; }
    if (!r || r->verified || !rjit_verify_on()) return f(c);
#ifndef _WIN32
    if (rjv_timing(pc, r->n)) { r->verified = 2; rjv_skip++; rjv_clock++; return f(c); }
    if (!rjv_snap) { rjv_snap = malloc(0x02000000); rjv_mem = malloc(0x02000000); if (!rjv_snap || !rjv_mem) { rjv_max = 0; g_rjv_want = 0; return f(c); } }
    fflush(stderr);
    pid_t self = getpid();
    pid_t pid = fork();
    if (pid == 0) {

        rt_child_guard(self, 5);
        int null = open("/dev/null", O_WRONLY); rjv_errfd = dup(2); if (null >= 0) dup2(null, 2);
        signal(SIGSEGV, SIG_DFL); signal(SIGABRT, SIG_DFL); signal(SIGBUS, SIG_DFL); signal(SIGILL, SIG_DFL); signal(SIGFPE, SIG_DFL);
        rjv_child(c, pc, f, r->n); _exit(2);
    }
    int st = -1;
    if (pid > 0) {
        for (int t = 0; t < 3000; t++) {
            pid_t w = waitpid(pid, &st, WNOHANG);
            if (w == pid) break;
            struct timespec ts = {0, 1000000}; nanosleep(&ts, NULL);
            if (t == 2999) { kill(pid, SIGKILL); waitpid(pid, &st, 0); st = -1; }
        }
    }
    int code = st >= 0 && WIFEXITED(st) ? WEXITSTATUS(st) : 3;
    r->verified = code >= 2 ? 2 : 1;
    if (code >= 2) rjv_skip++; else rjv_done++;
    if (code == 1) rjv_bad++;
    if (code == 3 || code > 3) rjv_fail++;
#endif
    return f(c);
}



RjFn rjit_compile_now(u32 pc) {
    if (!enabled()) return NULL;
    unsigned h = rh(pc);
    RjRegion *r = calloc(1, sizeof *r);
    r->pc = pc; r->pending = 1;
    r->next = rj[h]; rj[h] = r;
    queue[nq++] = r;
    flush();
    return r->fn;
}
