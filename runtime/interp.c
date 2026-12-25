














#include "ppc.h"
#include "modules.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

unsigned long long g_interp_budget; int g_interp_over;
unsigned long long g_interp_insns, g_interp_calls, g_interp_lr_jumps, g_interp_inline_calls, g_interp_inline_rets;
static unsigned interp_entries[16], n_entries;
static int trace = -1;
static int inline_call;
void call_indirect(Ctx *c, u32 addr);
void ppc_trap(Ctx *c, u32 pc);
void ppc_sc(Ctx *c, u32 pc);
void ppc_rfi(Ctx *c);
void ppc_tlbie(Ctx *c, u32 ea);
void mmu_flush_all(void);
void ppc_dcbi(Ctx *c, u32 ea);
void ppc_icbi(Ctx *c, u32 ea);
void ppc_fprf(Ctx *c, double d, int single);

static inline u32 mask32(int mb, int me) {
    u32 m = mb <= me ? (0xFFFFFFFFu >> mb) & (0xFFFFFFFFu << (31 - me)) : (0xFFFFFFFFu >> mb) | (0xFFFFFFFFu << (31 - me));
    return m;
}
static inline int cond_ok(Ctx *c, int bo, int bi) {
    int ok = 1;
    if (!(bo & 4)) { c->ctr--; ok = (bo & 2) ? c->ctr == 0 : c->ctr != 0; }
    if (!(bo & 16)) ok = ok && (((bo & 8) != 0) == (CRB(bi) != 0));
    return ok;
}


int interp_step(Ctx *c, u32 pc, u32 w, u32 *npc);



static int g_iring_on = -1; static u32 g_iring[256], g_iring_r1[256], g_iring_fp[256], g_iring_fb[256]; static unsigned g_iring_n;
static void iring_dump(Ctx *c) {
    if (g_iring_on <= 0) return;
    fprintf(stderr, "[interp] last instructions (INTERP_RING):\n");
    for (unsigned i = g_iring_n > 256 ? g_iring_n - 256 : 0; i < g_iring_n; i++) {
        u32 a = g_iring[i & 255]; fprintf(stderr, "  %08x %08x r1 %08x fp %08x fb %08x\n", a, rd32(a), g_iring_r1[i & 255], g_iring_fp[i & 255], g_iring_fb[i & 255]);
    }
    fprintf(stderr, "[interp] regs: lr %08x ctr %08x", c->lr, c->ctr);
    for (int r = 0; r < 32; r++) fprintf(stderr, "%s r%d %08x", r % 8 ? "" : "\n ", r, c->r[r]);
    fputc('\n', stderr);
}








static int n64_jump(Ctx *c, u32 *pc) {
    static int on = -1; static unsigned long long n;
    if (on < 0) on = getenv("N64_JR") && atoi(getenv("N64_JR"));
    if (!on) return 0;
    u32 pf = rd32(c->r[3] + 0xB44);
    if (!ram_hi(c->r[3]) || !ram_hi(pf)) return 0;
    if (!n++) {
        fprintf(stderr, "[n64] return to N64 address %08x sent through the emulator's jump helper (N64_JR)\n", *pc);
        if (getenv("N64_JR_DEBUG")) {
            u32 cpu = c->r[3], idx = rd8(cpu + 0xF64 + (*pc >> 16)), dev = rd32(cpu + 0xB64 + 4 * idx);
            fprintf(stderr, "[n64]   page %04x -> device %u at %08x: type %d object %08x offset %08x phys %08x-%08x\n",
                    *pc >> 16, idx, dev, (int)rd32(dev), rd32(dev + 4), rd32(dev + 8), rd32(dev + 0x2C), rd32(dev + 0x30));
            { u32 ram = rd32(rd32(0x80137B00u) + 0x2C); fprintf(stderr, "[n64]   RAM buffer %08x size %08x\n", rd32(ram + 4), rd32(ram + 8)); }
            for (u32 pg = 0x7000; pg < 0x7004; pg++) { u32 ix = rd8(cpu + 0xF64 + pg), dv = rd32(cpu + 0xB64 + 4 * ix);
                fprintf(stderr, "[n64]   page %04x: device %u offset %08x\n", pg, ix, rd32(dv + 8)); }
        }
    }
    c->r[5] = *pc; *pc = pf;
    return 1;
}
u32 (*rjit_find(u32 pc))(Ctx *);

typedef struct { u32 pc; unsigned epoch; u32 (*fn)(Ctx *); } RjCacheE;
extern RjCacheE g_rjc[65536];
extern unsigned g_code_epoch;
static inline u32 (*rjit_fast(u32 pc))(Ctx *) {
    RjCacheE *e = &g_rjc[(pc >> 2) * 2654435761u >> 16 & 65535];
    if (e->pc == pc && e->epoch == g_code_epoch) return e->fn;
    return rjit_find(pc);
}
u32 g_rj_ret; int g_rj_odd;





u32 g_rj_icall;



u32 rjit_blr(Ctx *c, u32 pc) {
    u32 t = c->lr, canon = 0;
    if (t == g_rj_ret || guest_func_start(t, &canon)) return pc;
    g_interp_lr_jumps++;
    { u32 r = g_rj_ret, k = g_rj_icall; g_rj_icall = 0; IRQCHK(); g_rj_ret = r; g_rj_icall = k; }
    g_rj_odd = 1;
    return t | 1;
}




void interp_call(Ctx *c, u32 pc);
int interp_cheat_call(u32 pc, u32 stack, unsigned budget) {
    static Ctx cx;
    extern int g_rjv_dry;
    memset(&cx, 0, sizeof cx);
    cx.r[1] = stack; cx.lr = stack + 8;
    int dry = g_rjv_dry; unsigned long long polls = g_polls, target = g_poll_target;
    g_rjv_dry = 1; g_poll_target = ~0ull;
    g_interp_over = 0; g_interp_budget = g_interp_insns + budget;
    interp_call(&cx, pc);
    g_interp_budget = 0;
    g_rjv_dry = dry; g_polls = polls; g_poll_target = target;
    return !g_interp_over;
}
void interp_ring_crash(void) { extern Ctx *g_ctx; if (g_ctx) iring_dump(g_ctx); }
void interp_call_ret(Ctx *c, u32 pc, u32 ret_);
int g_interp_cont;
void interp_call(Ctx *c, u32 pc) { interp_call_ret(c, pc, c->lr); }



static u32 g_land_lo, g_land_len;
extern u32 g_uw_pc; extern unsigned long long g_uw_caught;
void interp_land(Ctx *c, u32 pc, u32 lo, u32 len) { g_land_lo = lo; g_land_len = len; interp_call_ret(c, pc, pc); }
void interp_call_ret(Ctx *c, u32 pc, u32 ret_) {
    const u32 land_lo = g_land_lo, land_len = g_land_len;
    g_land_lo = g_land_len = 0;
    { extern int vec_dsi_rfi(u32 t) __attribute__((weak)); if (vec_dsi_rfi) vec_dsi_rfi(pc); }
    if (g_iring_on < 0) g_iring_on = getenv("INTERP_RING") && atoi(getenv("INTERP_RING"));
    g_interp_calls++;
    if (trace < 0) trace = getenv("INTERP_TRACE") ? atoi(getenv("INTERP_TRACE")) : 0;
    int known = 0;
    for (unsigned i = 0; i < n_entries; i++) known |= interp_entries[i] == pc;
    if (!known && !land_len && n_entries < 16 && pc - 0x80002800u >= 0x800u) {
        interp_entries[n_entries++] = pc;
        fprintf(stderr, "[interp] code with no translation at %08x (lr %08x): run by the interpreter (code the game made "
                "at run time, e.g. from its data files)\n", pc, c->lr);
    }
    u32 entry = pc, lo = pc, hi = pc;
    unsigned long long n0 = g_interp_insns;
    const u32 ret = ret_;
    void learn_note(u32, u32, u32, unsigned long long);
    int bstart = 1;




    extern int g_interp_cont;
    int odd = ret_ == pc || g_interp_cont || land_len;




    u32 iret[32]; unsigned n_iret = 0;
    g_interp_cont = 0;
    for (;;) {
        if (bstart && pc - 0x80002800u < 0x800u) bstart = 0;

        if (bstart && land_len) bstart = 0;
        if (bstart) {
            bstart = 0;


            u32 (*rf)(Ctx *) = rjit_fast(pc);
            if (rf) {


                g_rj_ret = ret;

                extern int g_rjv_want; u32 rjit_verify_run(Ctx *, u32, u32 (*)(Ctx *));
                u32 e = __builtin_expect(g_rjv_want, 0) ? rjit_verify_run(c, pc, rf) : rf(c);
                if (g_rj_icall) { iret[n_iret++ & 31] = g_rj_icall; g_rj_icall = 0; g_interp_inline_calls++; }
                while ((e & 1) && !g_uw_pc) {
                    u32 np = e & ~1u, (*nf)(Ctx *) = rjit_fast(np);
                    if (!nf) break;
                    g_rj_ret = ret;
                    e = __builtin_expect(g_rjv_want, 0) ? rjit_verify_run(c, np, nf) : nf(c);
                    if (g_rj_icall) { iret[n_iret++ & 31] = g_rj_icall; g_rj_icall = 0; g_interp_inline_calls++; }
                }
                if (__builtin_expect(g_uw_pc != 0, 0)) return;
                if (g_rj_odd) { g_rj_odd = 0; odd = 1; }
                if (e & 1) { pc = e & ~1u; bstart = 1; continue; }
                pc = e;
                goto step;
            }
            JitBlock *b = jit_find(pc);
            if (b) {
                u32 e = b->fn(c), k = (e - pc) / 4;
                if (__builtin_expect(g_uw_pc != 0, 0)) return;
                g_jit_runs++; g_jit_insns += k; g_interp_insns += k;
                if (e - 4 > hi && k) hi = e - 4;
                pc = e;
            } else jit_hot(pc);
        }
    step:
        if (__builtin_expect(pc < 0x80000000u, 0) && n64_jump(c, &pc)) continue;
        u32 w = rd32(pc), npc = pc + 4;
        if (__builtin_expect(g_iring_on > 0, 0)) { void *ctx_current_fiber(void); g_iring_fp[g_iring_n & 255] = (u32)(uintptr_t)__builtin_frame_address(0); g_iring_fb[g_iring_n & 255] = (u32)(uintptr_t)ctx_current_fiber(); g_iring_r1[g_iring_n & 255] = c->r[1]; g_iring[g_iring_n++ & 255] = pc;
            static u32 wa = 1, wv; if (wa == 1) { const char *we = getenv("INTERP_WATCH"); wa = we ? (u32)strtoul(we, 0, 16) : 0; if (wa) wv = rd32(wa); }
            if (wa) { u32 nv = rd32(wa); if (nv != wv) { static int nw; extern unsigned int g_vi_fields; static unsigned wfrom = ~0u; if (wfrom == ~0u) wfrom = getenv("INTERP_WATCH_FROM") ? (unsigned)atoi(getenv("INTERP_WATCH_FROM")) : 0; if (g_vi_fields >= wfrom && nw++ < 40) { fprintf(stderr, "[interp] VI %u watch %08x: %08x -> %08x before %08x (prev pc %08x %08x, lr %08x r1 %08x)\n", g_vi_fields, wa, wv, nv, pc, g_iring[(g_iring_n - 2) & 255], rd32(g_iring[(g_iring_n - 2) & 255]), c->lr, c->r[1]); } wv = nv; } } }
        if (trace > 0) { trace--; fprintf(stderr, "[interp] %08x %08x r1 %08x r3 %08x\n", pc, w, c->r[1], c->r[3]); }
        g_interp_insns++;
        if (__builtin_expect(g_interp_budget != 0, 0) && g_interp_insns >= g_interp_budget) { g_interp_budget = 0; g_interp_over = 1; return; }
        if (pc < lo) lo = pc;
        if (pc > hi) hi = pc;
        int ret_step = interp_step(c, pc, w, &npc);
        if (__builtin_expect(g_uw_pc != 0, 0)) {
            if (!land_len || g_uw_pc - land_lo >= land_len) return;
            pc = g_uw_pc; g_uw_pc = 0; g_uw_caught++; inline_call = 0; n_iret = 0;
            continue;
        }
        if (ret_step) {





            u32 t = c->lr, canon = 0, st;
            if (t != ret && n_iret) {
                unsigned k = n_iret, lim = n_iret > 32 ? n_iret - 32 : 0;
                while (k > lim && iret[(k - 1) & 31] != t) k--;
                if (k > lim) {
                    if (!odd) learn_note(entry, lo, hi, g_interp_insns - n0);
                    n_iret = k - 1;
                    odd = 1;
                    entry = lo = hi = t; n0 = g_interp_insns;
                    g_interp_inline_rets++;
                    pc = t; bstart = 1;
                    IRQCHK();
                    continue;
                }
            }
            st = t != ret ? guest_func_start(t, &canon) : 1;
            if (t != ret && !st) {



                odd = 1;
                entry = lo = hi = t; n0 = g_interp_insns;
                g_interp_lr_jumps++;
                pc = t; bstart = 1;
                IRQCHK();
                continue;
            }
            if (!odd) learn_note(entry, lo, hi, g_interp_insns - n0);
            if (t != ret && st == canon) {
                GuestFn f = lookup_function(t);
                if (f) { g_interp_lr_jumps++; f(c); return; }
            }
            return;
        }
        if (inline_call) {
            inline_call = 0;
            iret[n_iret++ & 31] = pc + 4;
            if (!odd) learn_note(entry, lo, hi, g_interp_insns - n0);
            entry = lo = hi = npc; n0 = g_interp_insns;
            g_interp_inline_calls++;
            bstart = 1;
            IRQCHK();
        } else if (npc <= pc) IRQCHK();
        if (npc != pc + 4) bstart = 1;
        pc = npc;
    }
}


u32 g_uw_pc;
unsigned long long g_uw_thrown, g_uw_caught, g_uw_lost;
void rt_uw_throw(Ctx *c) {
    if (g_uw_pc) { if (g_uw_lost++ < 4) fprintf(stderr, "[recomp] C++ exception: the catch block at %08x was never reached (another throw came first)\n", g_uw_pc); }
    g_uw_pc = c->lr; g_uw_thrown++;
}
void rt_uw_at(Ctx *c, u32 lo, u32 len) {
    if (g_uw_pc - lo >= len) return;
    u32 t = g_uw_pc; g_uw_pc = 0;
    if (g_uw_caught++ < 3)
        fprintf(stderr, "[recomp] C++ exception caught: the catch block at %08x (function %08x) and the rest of that function run in the interpreter\n", t, lo);
    interp_land(c, t, lo, len);
}
void rt_uw_stats(void) {
    if (g_uw_thrown) fprintf(stderr, "[stats] C++ exceptions: %llu thrown, %llu caught by a translated function (its catch block interpreted), %llu lost\n", g_uw_thrown, g_uw_caught, g_uw_lost);
}

static int jump_to(Ctx *c, u32 t, u32 *npc) {
    GuestFn f = lookup_function(t);
    if (f) { f(c); return 1; }
    *npc = t;
    return 0;
}




static void call_to(Ctx *c, u32 t, u32 ret, u32 *npc) {
    c->lr = ret;
    GuestFn f = lookup_function(t);
    if (f) f(c); else { *npc = t; inline_call = 1; }
}

#define RA0(ra) ((ra) ? R(ra) : 0u)
#define SIMM ((u32)(s32)(s16)(w & 0xFFFF))
#define UIMM (w & 0xFFFF)

int interp_step(Ctx *c, u32 pc, u32 w, u32 *npc) {
    int op = w >> 26, rd = (w >> 21) & 31, ra = (w >> 16) & 31, rb = (w >> 11) & 31, rc = w & 1;
    u32 t, ea; u64 tt; double d0, d1;
    switch (op) {
    case 3: if (ppc_trap_cond(rd, R(ra), SIMM)) ppc_trap(c, pc); return 0;
    case 7: R(rd) = (u32)((s32)R(ra) * (s32)SIMM); return 0;
    case 8: tt = (u64)(u32)~R(ra) + SIMM + 1; R(rd) = (u32)tt; c->xer_ca = (u32)(tt >> 32); return 0;
    case 10: CMPU(rd >> 2, R(ra), UIMM); return 0;
    case 11: CMPS(rd >> 2, (s32)R(ra), (s32)SIMM); return 0;
    case 12: case 13: t = R(ra); R(rd) = t + SIMM; c->xer_ca = R(rd) < t; if (op == 13) SETCR0(R(rd)); return 0;
    case 14: R(rd) = RA0(ra) + SIMM; return 0;
    case 15: R(rd) = RA0(ra) + (UIMM << 16); return 0;
    case 16: {
        u32 tg = (w & 2) ? (u32)(s32)(s16)(w & 0xFFFC) : pc + (u32)(s32)(s16)(w & 0xFFFC);
        int ok = cond_ok(c, rd, ra);
        if (w & 1) { if (ok) { if (tg == pc + 4) c->lr = pc + 4; else call_to(c, tg, pc + 4, npc); } return 0; }
        if (ok) *npc = tg;
        return 0;
    }
    case 17: ppc_sc(c, pc); return 0;
    case 18: {
        u32 d = w & 0x03FFFFFC; if (d & 0x02000000) d |= 0xFC000000;
        u32 tg = (w & 2) ? d : pc + d;
        if (w & 1) { call_to(c, tg, pc + 4, npc); return 0; }
        return jump_to(c, tg, npc);
    }
    case 19: {
        int xo = (w >> 1) & 0x3FF;
        if (xo == 16) {
            if (!cond_ok(c, rd, ra)) return 0;
            if (w & 1) { t = c->lr; call_to(c, t, pc + 4, npc); return 0; }
            return 1;
        }
        if (xo == 528) {
            if (!cond_ok(c, rd | 4, ra)) return 0;
            if (w & 1) { call_to(c, c->ctr, pc + 4, npc); return 0; }
            return jump_to(c, c->ctr, npc);
        }
        if (xo == 0) { c->cr[rd >> 2] = c->cr[ra >> 2]; return 0; }
        int a = CRB(ra), b = CRB(rb), v;
        switch (xo) {
        case 257: v = a & b; break;   case 129: v = a & !b; break;   case 289: v = !(a ^ b); break;
        case 225: v = !(a & b); break; case 33: v = !(a | b); break;  case 449: v = a | b; break;
        case 417: v = a | !b; break;  case 193: v = a ^ b; break;
        case 150: return 0;
        case 50: { extern int vec_dsi_rfi(u32 t) __attribute__((weak)); ppc_rfi(c); if (vec_dsi_rfi) vec_dsi_rfi(c->spr[26]);
                   return jump_to(c, c->spr[26] | 0x80000000u, npc); }
        default: goto bad;
        }
        SETCRB(rd, v & 1);
        return 0;
    }
    case 20: { u32 m = mask32((w >> 6) & 31, (w >> 1) & 31); R(ra) = (ROTL(R(rd), rb) & m) | (R(ra) & ~m); if (rc) SETCR0(R(ra)); return 0; }
    case 21: R(ra) = ROTL(R(rd), rb) & mask32((w >> 6) & 31, (w >> 1) & 31); if (rc) SETCR0(R(ra)); return 0;
    case 23: R(ra) = ROTL(R(rd), R(rb) & 31) & mask32((w >> 6) & 31, (w >> 1) & 31); if (rc) SETCR0(R(ra)); return 0;
    case 24: R(ra) = R(rd) | UIMM; return 0;
    case 25: R(ra) = R(rd) | (UIMM << 16); return 0;
    case 26: R(ra) = R(rd) ^ UIMM; return 0;
    case 27: R(ra) = R(rd) ^ (UIMM << 16); return 0;
    case 28: R(ra) = R(rd) & UIMM; SETCR0(R(ra)); return 0;
    case 29: R(ra) = R(rd) & (UIMM << 16); SETCR0(R(ra)); return 0;
    case 31: {
        int xo = (w >> 1) & 0x3FF, xo9 = (w >> 1) & 0x1FF, oe = (w >> 10) & 1;
        u32 A = R(ra), B = R(rb), S = R(rd);
        #define CR0D() do { if (rc) SETCR0(R(rd)); } while (0)
        switch (xo9) {
        case 266: t = A + B; if (oe) SETOV((s64)(s32)A + (s32)B); R(rd) = t; CR0D(); return 0;
        case 40: t = B - A; if (oe) SETOV((s64)(s32)B - (s32)A); R(rd) = t; CR0D(); return 0;
        case 10: if (oe) SETOV((s64)(s32)A + (s32)B); tt = (u64)A + B; R(rd) = (u32)tt; c->xer_ca = (u32)(tt >> 32); CR0D(); return 0;
        case 8: if (oe) SETOV((s64)(s32)~A + (s32)B + 1); tt = (u64)(u32)~A + B + 1; R(rd) = (u32)tt; c->xer_ca = (u32)(tt >> 32); CR0D(); return 0;
        case 138: if (oe) SETOV((s64)(s32)A + (s32)B + c->xer_ca); tt = (u64)A + B + c->xer_ca; R(rd) = (u32)tt; c->xer_ca = (u32)(tt >> 32); CR0D(); return 0;
        case 136: if (oe) SETOV((s64)(s32)~A + (s32)B + c->xer_ca); tt = (u64)(u32)~A + B + c->xer_ca; R(rd) = (u32)tt; c->xer_ca = (u32)(tt >> 32); CR0D(); return 0;
        case 202: if (oe) SETOV((s64)(s32)A + c->xer_ca); tt = (u64)A + c->xer_ca; R(rd) = (u32)tt; c->xer_ca = (u32)(tt >> 32); CR0D(); return 0;
        case 200: if (oe) SETOV((s64)(s32)~A + c->xer_ca); tt = (u64)(u32)~A + c->xer_ca; R(rd) = (u32)tt; c->xer_ca = (u32)(tt >> 32); CR0D(); return 0;
        case 234: if (oe) SETOV((s64)(s32)A + c->xer_ca - 1); tt = (u64)A + c->xer_ca + 0xFFFFFFFFull; R(rd) = (u32)tt; c->xer_ca = (u32)(tt >> 32); CR0D(); return 0;
        case 232: if (oe) SETOV((s64)(s32)~A + c->xer_ca - 1); tt = (u64)(u32)~A + c->xer_ca + 0xFFFFFFFFull; R(rd) = (u32)tt; c->xer_ca = (u32)(tt >> 32); CR0D(); return 0;
        case 104: t = (u32)-(s32)A; if (oe) SETOV(-(s64)(s32)A); R(rd) = t; CR0D(); return 0;
        case 235: tt = (u64)((s64)(s32)A * (s32)B); if (oe) SETOV((s64)tt); R(rd) = (u32)tt; CR0D(); return 0;
        case 75: R(rd) = (u32)(((s64)(s32)A * (s32)B) >> 32); CR0D(); return 0;
        case 11: R(rd) = (u32)(((u64)A * B) >> 32); CR0D(); return 0;
        case 491: if (oe) { c->xer_ov = (B == 0 || (A == 0x80000000u && B == 0xFFFFFFFFu)); c->xer_so |= c->xer_ov; } R(rd) = ppc_divw(A, B); CR0D(); return 0;
        case 459: if (oe) { c->xer_ov = (B == 0); c->xer_so |= c->xer_ov; } R(rd) = B ? A / B : 0; CR0D(); return 0;
        }
        #define CR0A() do { if (rc) SETCR0(R(ra)); } while (0)
        switch (xo) {
        case 0: CMPS(rd >> 2, (s32)A, (s32)B); return 0;
        case 32: CMPU(rd >> 2, A, B); return 0;
        case 4: if (ppc_trap_cond(rd, A, B)) ppc_trap(c, pc); return 0;
        case 28: R(ra) = S & B; CR0A(); return 0;
        case 60: R(ra) = S & ~B; CR0A(); return 0;
        case 444: R(ra) = S | B; CR0A(); return 0;
        case 412: R(ra) = S | ~B; CR0A(); return 0;
        case 316: R(ra) = S ^ B; CR0A(); return 0;
        case 476: R(ra) = ~(S & B); CR0A(); return 0;
        case 124: R(ra) = ~(S | B); CR0A(); return 0;
        case 284: R(ra) = ~(S ^ B); CR0A(); return 0;
        case 24: R(ra) = (B & 0x20) ? 0 : (S << (B & 31)); CR0A(); return 0;
        case 536: R(ra) = (B & 0x20) ? 0 : (S >> (B & 31)); CR0A(); return 0;
        case 26: R(ra) = S ? (u32)__builtin_clz(S) : 32; CR0A(); return 0;
        case 954: R(ra) = (u32)(s32)(s8)S; CR0A(); return 0;
        case 922: R(ra) = (u32)(s32)(s16)S; CR0A(); return 0;
        case 792: R(ra) = ppc_sraw(c, S, B); CR0A(); return 0;
        case 824:
            if (rb == 0) { R(ra) = S; c->xer_ca = 0; }
            else { t = S; R(ra) = (u32)((s32)t >> rb); c->xer_ca = ((s32)t < 0) && (t & ((1u << rb) - 1)); }
            CR0A(); return 0;
        }
        ea = RA0(ra) + B;
        u32 eau = A + B;
        switch (xo) {
        case 23: R(rd) = rd32(ea); return 0;
        case 87: R(rd) = rd8(ea); return 0;
        case 279: R(rd) = rd16(ea); return 0;
        case 343: R(rd) = (u32)(s32)(s16)rd16(ea); return 0;
        case 534: R(rd) = rd32le(ea); return 0;
        case 790: R(rd) = rd16le(ea); return 0;
        case 55: R(rd) = rd32(eau); R(ra) = eau; return 0;
        case 119: R(rd) = rd8(eau); R(ra) = eau; return 0;
        case 311: R(rd) = rd16(eau); R(ra) = eau; return 0;
        case 375: R(rd) = (u32)(s32)(s16)rd16(eau); R(ra) = eau; return 0;
        case 151: wr32(ea, S); return 0;
        case 215: wr8(ea, S); return 0;
        case 407: wr16(ea, S); return 0;
        case 662: wr32le(ea, S); return 0;
        case 918: wr16le(ea, S); return 0;
        case 183: wr32(eau, S); R(ra) = eau; return 0;
        case 247: wr8(eau, S); R(ra) = eau; return 0;
        case 439: wr16(eau, S); R(ra) = eau; return 0;
        case 535: F(rd) = P1(rd) = RDF32(ea); return 0;
        case 567: F(rd) = P1(rd) = RDF32(eau); R(ra) = eau; return 0;
        case 599: F(rd) = RDF64(ea); return 0;
        case 631: F(rd) = RDF64(eau); R(ra) = eau; return 0;
        case 663: WRF32(ea, F(rd)); return 0;
        case 695: WRF32(eau, F(rd)); R(ra) = eau; return 0;
        case 727: WRF64(ea, F(rd)); return 0;
        case 759: WRF64(eau, F(rd)); R(ra) = eau; return 0;
        case 983: wr32(ea, (u32)FBITS(rd)); return 0;
        case 20: c->reserve = 1; c->reserve_addr = ea; R(rd) = rd32(ea); return 0;
        case 150: if (c->reserve && c->reserve_addr == ea) { wr32(ea, S); c->cr[0] = 2 | c->xer_so; } else c->cr[0] = c->xer_so;
                  c->reserve = 0; return 0;
        case 597: ppc_lswi(c, RA0(ra), rd, rb ? rb : 32); return 0;
        case 725: ppc_stswi(c, RA0(ra), rd, rb ? rb : 32); return 0;
        case 533: ppc_lswx(c, ea, rd); return 0;
        case 661: ppc_stswx(c, ea, rd); return 0;
        case 1014: mem_zero32(ea); return 0;
        case 306: ppc_tlbie(c, B); return 0;
        case 54: case 86: case 246: case 278: case 598: case 854: case 566: return 0;
        case 470: ppc_dcbi(c, ea); return 0;
        case 982: ppc_icbi(c, ea); return 0;
        }
        int spr = ra | (rb << 5);
        switch (xo) {
        case 339: R(rd) = spr == 8 ? c->lr : spr == 9 ? c->ctr : spr == 1 ? ppc_get_xer(c) : ppc_mfspr(c, spr); return 0;
        case 467: if (spr == 8) c->lr = S; else if (spr == 9) c->ctr = S; else if (spr == 1) ppc_set_xer(c, S); else ppc_mtspr(c, spr, S); return 0;
        case 371: R(rd) = ppc_mftb(c, spr); return 0;
        case 19: R(rd) = ppc_get_cr(c); return 0;
        case 144: ppc_set_cr(c, S, (w >> 12) & 0xFF); return 0;
        case 83: R(rd) = c->msr; return 0;
        case 146: ppc_mtmsr(c, S); return 0;
        case 595: R(rd) = c->sr[ra & 15]; return 0;
        case 659: R(rd) = c->sr[B >> 28]; return 0;
        case 210: c->sr[ra & 15] = S; mmu_flush_all(); return 0;
        case 242: c->sr[B >> 28] = S; mmu_flush_all(); return 0;
        case 512: c->cr[rd >> 2] = (u8)((c->xer_so << 3) | (c->xer_ov << 2) | (c->xer_ca << 1)); c->xer_so = c->xer_ov = c->xer_ca = 0; return 0;
        }
        goto bad;
    }
    case 32: R(rd) = rd32(RA0(ra) + SIMM); return 0;
    case 33: ea = R(ra) + SIMM; R(rd) = rd32(ea); R(ra) = ea; return 0;
    case 34: R(rd) = rd8(RA0(ra) + SIMM); return 0;
    case 35: ea = R(ra) + SIMM; R(rd) = rd8(ea); R(ra) = ea; return 0;
    case 36: wr32(RA0(ra) + SIMM, R(rd)); return 0;
    case 37: ea = R(ra) + SIMM; wr32(ea, R(rd)); R(ra) = ea; return 0;
    case 38: wr8(RA0(ra) + SIMM, R(rd)); return 0;
    case 39: ea = R(ra) + SIMM; wr8(ea, R(rd)); R(ra) = ea; return 0;
    case 40: R(rd) = rd16(RA0(ra) + SIMM); return 0;
    case 41: ea = R(ra) + SIMM; R(rd) = rd16(ea); R(ra) = ea; return 0;
    case 42: R(rd) = (u32)(s32)(s16)rd16(RA0(ra) + SIMM); return 0;
    case 43: ea = R(ra) + SIMM; R(rd) = (u32)(s32)(s16)rd16(ea); R(ra) = ea; return 0;
    case 44: wr16(RA0(ra) + SIMM, R(rd)); return 0;
    case 45: ea = R(ra) + SIMM; wr16(ea, R(rd)); R(ra) = ea; return 0;
    case 46: ea = RA0(ra) + SIMM; for (int r = rd; r < 32; r++) R(r) = rd32(ea + 4 * (r - rd)); return 0;
    case 47: ea = RA0(ra) + SIMM; for (int r = rd; r < 32; r++) wr32(ea + 4 * (r - rd), R(r)); return 0;
    case 48: F(rd) = P1(rd) = RDF32(RA0(ra) + SIMM); return 0;
    case 49: ea = RA0(ra) + SIMM; F(rd) = P1(rd) = RDF32(ea); R(ra) = ea; return 0;
    case 50: F(rd) = RDF64(RA0(ra) + SIMM); return 0;
    case 51: ea = RA0(ra) + SIMM; F(rd) = RDF64(ea); R(ra) = ea; return 0;
    case 52: WRF32(RA0(ra) + SIMM, F(rd)); return 0;
    case 53: ea = RA0(ra) + SIMM; WRF32(ea, F(rd)); R(ra) = ea; return 0;
    case 54: WRF64(RA0(ra) + SIMM, F(rd)); return 0;
    case 55: ea = RA0(ra) + SIMM; WRF64(ea, F(rd)); R(ra) = ea; return 0;
    case 56: case 57: case 60: case 61: {
        u32 d = (u32)(s32)((s32)(w << 20) >> 20); int W = (w >> 15) & 1, I = (w >> 12) & 7;
        ea = RA0(ra) + d;
        if (op < 60) psq_load(c, ea, rd, W, I); else psq_store(c, ea, rd, W, I);
        if (op & 1) R(ra) = ea;
        return 0;
    }
    case 59: {
        int frc = (w >> 6) & 31, xo = (w >> 1) & 31;
        double a = F(ra), b = F(rb), cc = ppc_f25(F(frc)), v;
        switch (xo) {
        case 18: v = a / b; break; case 20: v = a - b; break; case 21: v = a + b; break; case 22: v = sqrt(b); break;
        case 24: v = ppc_fres(b); break; case 25: v = a * cc; break; case 28: v = fma(a, cc, -b); break;
        case 29: v = fma(a, cc, b); break; case 30: v = -fma(a, cc, -b); break; case 31: v = -fma(a, cc, b); break;
        default: goto bad;
        }
        F(rd) = P1(rd) = RNDS(v);
        if (rc) ppc_fcr1(c);
        return 0;
    }
    case 63: {
        int frc = (w >> 6) & 31, xo5 = (w >> 1) & 31, xo = (w >> 1) & 0x3FF;
        double a = F(ra), b = F(rb), cc = F(frc);
        switch (xo5) {
        case 18: F(rd) = a / b; goto r1; case 20: F(rd) = a - b; goto r1; case 21: F(rd) = a + b; goto r1;
        case 22: F(rd) = sqrt(b); goto r1; case 23: F(rd) = (a >= 0.0) ? cc : b; goto r1; case 25: F(rd) = a * cc; goto r1;
        case 26: F(rd) = ppc_frsqrte(b); goto r1; case 28: F(rd) = fma(a, cc, -b); goto r1; case 29: F(rd) = fma(a, cc, b); goto r1;
        case 30: F(rd) = -fma(a, cc, -b); goto r1; case 31: F(rd) = -fma(a, cc, b); goto r1; case 24: F(rd) = 1.0 / b; goto r1;
        }
        switch (xo) {
        case 0: case 32: FCMP(c, rd >> 2, a, b); return 0;
        case 12: F(rd) = P1(rd) = RNDS(b); goto r1;
        case 14: t = (u32)ppc_fctiw(c, b, 0); SETFBITS(rd, 0xFFF8000000000000ull | ((!t && signbit(b)) ? 0x100000000ull : 0) | t); goto r1;
        case 15: t = (u32)ppc_fctiw(c, b, 1); SETFBITS(rd, 0xFFF8000000000000ull | ((!t && signbit(b)) ? 0x100000000ull : 0) | t); goto r1;
        case 40: F(rd) = -b; goto r1;
        case 72: F(rd) = b; goto r1;
        case 136: F(rd) = -fabs(b); goto r1;
        case 264: F(rd) = fabs(b); goto r1;
        case 583: SETFBITS(rd, 0xFFF8000000000000ull | (u64)c->fpscr); goto r1;
        case 711: ppc_mtfsf(c, (w >> 17) & 0xFF, (u32)FBITS(rb)); return 0;
        case 70: c->fpscr &= ~(0x80000000u >> rd); return 0;
        case 38: c->fpscr |= (0x80000000u >> rd); return 0;
        case 134: { int sh = 28 - 4 * (rd >> 2); c->fpscr = (c->fpscr & ~(0xFu << sh)) | (((w >> 12) & 15u) << sh); return 0; }
        case 64: { int sh = 28 - 4 * (ra >> 2); c->cr[rd >> 2] = (c->fpscr >> sh) & 0xF; c->fpscr &= ~(0x9FF80700u & (0xFu << sh)); return 0; }
        }
        goto bad;
    r1:
        if (rc) ppc_fcr1(c);
        return 0;
    }
    case 4: {
        int frc = (w >> 6) & 31, xo5 = (w >> 1) & 31, xo6 = (w >> 1) & 63, xo = (w >> 1) & 0x3FF;
        double a0 = F(ra), a1 = P1(ra), b0 = F(rb), b1 = P1(rb), c0 = F(frc), c1 = P1(frc);
        double m0 = ppc_f25(c0), m1 = ppc_f25(c1);
        int rnd = 1;
        switch (xo5) {
        case 10: d0 = a0 + b1; d1 = c1; goto pair;
        case 11: d0 = c0; d1 = a0 + b1; goto pair;
        case 12: d0 = a0 * m0; d1 = a1 * m0; goto pair;
        case 13: d0 = a0 * m1; d1 = a1 * m1; goto pair;
        case 14: d0 = fma(a0, m0, b0); d1 = fma(a1, m0, b1); goto pair;
        case 15: d0 = fma(a0, m1, b0); d1 = fma(a1, m1, b1); goto pair;
        case 18: d0 = a0 / b0; d1 = a1 / b1; goto pair;
        case 20: d0 = a0 - b0; d1 = a1 - b1; goto pair;
        case 21: d0 = a0 + b0; d1 = a1 + b1; goto pair;
        case 23: d0 = (a0 >= 0.0) ? c0 : b0; d1 = (a1 >= 0.0) ? c1 : b1; rnd = 0; goto pair;
        case 24: d0 = ppc_fres(b0); d1 = ppc_fres(b1); goto pair;
        case 25: d0 = a0 * m0; d1 = a1 * m1; goto pair;
        case 26: d0 = ppc_frsqrte(b0); d1 = ppc_frsqrte(b1); goto pair;
        case 28: d0 = fma(a0, m0, -b0); d1 = fma(a1, m1, -b1); goto pair;
        case 29: d0 = fma(a0, m0, b0); d1 = fma(a1, m1, b1); goto pair;
        case 30: d0 = -fma(a0, m0, -b0); d1 = -fma(a1, m1, -b1); goto pair;
        case 31: d0 = -fma(a0, m0, b0); d1 = -fma(a1, m1, b1); goto pair;
        }
        if (xo6 == 6 || xo6 == 7 || xo6 == 38 || xo6 == 39) {
            int W = (w >> 10) & 1, I = (w >> 7) & 7, upd = xo6 >= 38;
            ea = (upd ? R(ra) : RA0(ra)) + R(rb);
            if (xo6 == 6 || xo6 == 38) psq_load(c, ea, rd, W, I); else psq_store(c, ea, rd, W, I);
            if (upd) R(ra) = ea;
            return 0;
        }
        rnd = 0;
        switch (xo) {
        case 40: d0 = -b0; d1 = -b1; goto pair;
        case 72: d0 = b0; d1 = b1; goto pair;
        case 136: d0 = -fabs(b0); d1 = -fabs(b1); goto pair;
        case 264: d0 = fabs(b0); d1 = fabs(b1); goto pair;
        case 528: d0 = a0; d1 = b0; goto pair;
        case 560: d0 = a0; d1 = b1; goto pair;
        case 592: d0 = a1; d1 = b0; goto pair;
        case 624: d0 = a1; d1 = b1; goto pair;
        case 0: case 32: FCMP(c, rd >> 2, a0, b0); return 0;
        case 64: case 96: FCMP(c, rd >> 2, a1, b1); return 0;
        case 1014: mem_zero32(RA0(ra) + R(rb)); return 0;
        }
        goto bad;
    pair:
        if (rnd) { d0 = RNDS(d0); d1 = RNDS(d1); }
        F(rd) = d0; P1(rd) = d1;
        if (rc) ppc_fcr1(c);
        return 0;
    }
    }
bad:
    fprintf(stderr, "[interp] instruction %08x at %08x is not supported by the interpreter (lr %08x)\n", w, pc, c->lr);
    iring_dump(c);
    abort();
}

void interp_stats(void) {
    { void jit_stats(void); jit_stats(); }
    { void rjit_stats(void); rjit_stats(); }
    { void learn_write(void); learn_write(); }
    if (g_interp_calls)
        fprintf(stderr, "[stats] interpreter: %llu calls into code with no translation, %llu instructions interpreted, %u entry point(s)%s\n",
                g_interp_calls, g_interp_insns, n_entries, g_interp_lr_jumps ? ", jumps through LR" : "");
    if (g_interp_lr_jumps) fprintf(stderr, "[stats] interpreter: %llu blr jump(s) through a changed LR (not returns)\n", g_interp_lr_jumps);
    if (g_interp_inline_rets) fprintf(stderr, "[stats] interpreter: %llu return(s) of calls it followed, continued in the same loop (02 #441)\n", g_interp_inline_rets);
}
