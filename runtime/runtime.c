
#include "ppc.h"
#include "pollfast.h"
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

u8 *g_mem;
u8 g_lockedcache[0x4000];

int g_trace_mmio = 1;





static void call_indirect_ret(Ctx *c, u32 addr, u32 ret, int rest) {
    if (__builtin_expect(g_resume, 0)) { u32 resume_next_addr(u32 a); addr = resume_next_addr(addr); }
    GuestFn fn = lookup_function(addr);
    if (!fn && ram_hi(addr) | ((addr >> 28) < 8u && &g_mmu_on && g_mmu_on)) {
        static int interp_on = -1;
        if (interp_on < 0) { const char *e = getenv("INTERP"); interp_on = !(e && atoi(e) == 0); }
        if (interp_on) {
            void interp_call_ret(Ctx *c, u32 pc, u32 ret_);
            if (rest) { extern int g_interp_cont; g_interp_cont = 1; }
            interp_call_ret(c, addr, ret);
            return;
        }
    }
    if (!fn) {
        fprintf(stderr, "[recomp] indirect call to unknown address %08x (lr=%08x)\n", addr, c->lr);
        { void rel_explain_miss(u32 addr); rel_explain_miss(addr); }
        abort();
    }
    fn(c);
}
void call_indirect(Ctx *c, u32 addr) { call_indirect_ret(c, addr, c->lr, 0); }



void ppc_jump_in(Ctx *c, u32 addr, u32 lo, u32 len, u32 lr_in) {
    if (addr - lo < len) call_indirect_ret(c, addr, lr_in, 1);
    else call_indirect(c, addr);
}


void ppc_unimpl(Ctx *c, u32 pc, u32 insn) {
    fprintf(stderr, "[recomp] untranslated instruction %08x at %08x (lr=%08x)\n", insn, pc, c->lr);
    abort();
}





void ppc_fell_off(Ctx *c, u32 pc) {
    static int said;
    if (said++ < 4)
        fprintf(stderr, "[recomp] ran past the end of its translation at %08x: the interpreter continues there\n", pc);
    void interp_call(Ctx *, u32);
    extern int g_interp_cont; g_interp_cont = 1;
    interp_call(c, pc);
}


void ppc_fell_off_ret(Ctx *c, u32 pc, u32 ret) {
    static int said;
    if (said++ < 4)
        fprintf(stderr, "[recomp] ran past the end of its translation at %08x: the interpreter continues there (returns to %08x)\n", pc, ret);
    void interp_call_ret(Ctx *, u32, u32);
    extern int g_interp_cont; g_interp_cont = 1;
    interp_call_ret(c, pc, ret);
}
void ppc_trap(Ctx *c, u32 pc) {
    fprintf(stderr, "[recomp] trap at %08x (lr=%08x)\n", pc, c->lr);
    abort();
}
void ppc_sc(Ctx *c, u32 pc) {

    (void)c; (void)pc;
}
void ppc_rfi(Ctx *c) {
    c->msr = (c->msr & ~0x87C0FF73u) | (c->spr[27] & 0x87C0FF73u);
}

void ppc_rfi_jump(Ctx *c) {
    ppc_rfi(c);
    u32 t = c->spr[26];
    if (!(t & 0x80000000u)) t |= 0x80000000u;
    { extern int vec_dsi_rfi(u32 t) __attribute__((weak)); if (vec_dsi_rfi) vec_dsi_rfi(t); }
    call_indirect(c, t);
}
void ppc_dcbi(Ctx *c, u32 ea) { (void)c; (void)ea; }
void rt_code_changed(void);
void ppc_icbi(Ctx *c, u32 ea) { (void)c; (void)ea; rt_code_changed(); }
void stat_fault(u32 addr);
static u32 rt_sdr1;
void mem_fault(u32 addr, int size, int write) {
    stat_fault(addr);


    { static int efb_said, vm_said;
      if ((addr & 0xFF000000u) == 0xC8000000u && !efb_said++)
          fprintf(stderr, "[unimpl] EFB access by the CPU: the game %s the screen directly at %08x (peek/poke) - not emulated: "
                  "reads give 0, writes are lost (not emulated; reported once)\n", write ? "wrote to" : "read", addr);
      if (rt_sdr1 && !(addr & 0x80000000u) && (addr >> 28) >= 8u && !vm_said++)
          fprintf(stderr, "[unimpl] virtual memory (MMU): the game uses page tables and accessed virtual address %08x - "
                  "not emulated (not emulated; reported once)\n", addr); }


    static unsigned long long nfault;
    nfault++;
    if (nfault <= 20) {


        char from[200] = ""; extern Ctx *g_ctx;
        if (g_ctx) {
            int o = snprintf(from, sizeof from, " (lr %08x", g_ctx->lr);
            u32 sp = g_ctx->r[1];
            for (int k = 0; k < 8 && sp > 0x80000000u && sp < 0x817ffff8u && o < (int)sizeof from - 16; k++) {
                o += snprintf(from + o, sizeof from - o, " <- %08x", rd32(sp + 4)); sp = rd32(sp);
            }
            snprintf(from + o, sizeof from - o, ")");
        }
        fprintf(stderr, "[recomp] bad %s%d at %08x%s%s\n", write ? "write" : "read", size * 8, addr, from,
                nfault == 20 ? " (further bad accesses are counted; totals in [stats])" : "");
        if (nfault == 1 && g_ctx) {
            char rg[32 * 16]; int o = 0;
            for (int k = 0; k < 32; k++) o += snprintf(rg + o, sizeof rg - o, " r%d %08x", k, g_ctx->r[k]);
            fprintf(stderr, "[recomp] registers at the first bad access:%s\n", rg);
            { const char *fd = getenv("FAULT_DUMP");
              if (fd && *fd) { FILE *f = fopen(fd, "wb"); if (f) { fwrite(g_mem, 1, 0x01800000u, f); fclose(f); fprintf(stderr, "[recomp] memory at the first bad access written to %s\n", fd); } } }
        }
    }
    else if (!(nfault & (nfault - 1)))
        fprintf(stderr, "[recomp] %llu bad memory accesses so far (latest: %s%d at %08x)\n", nfault, write ? "write" : "read",
                size * 8, addr);
    static int fault_abort = -1;
    if (fault_abort < 0) fault_abort = getenv("FAULT_ABORT") != NULL;
    if (fault_abort) abort();
}


u32 ppc_get_cr(Ctx *c) {
    u32 v = 0;
    for (int i = 0; i < 8; i++) v |= (u32)(c->cr[i] & 0xF) << (28 - 4 * i);
    return v;
}
void ppc_set_cr(Ctx *c, u32 v, u32 crm) {
    for (int i = 0; i < 8; i++)
        if (crm & (0x80 >> i)) c->cr[i] = (v >> (28 - 4 * i)) & 0xF;
}
u32 ppc_get_xer(Ctx *c) {
    return (c->xer_so << 31) | (c->xer_ov << 30) | (c->xer_ca << 29) | (c->xer_bc & 0x7F);
}
void ppc_set_xer(Ctx *c, u32 v) {
    c->xer_so = v >> 31; c->xer_ov = (v >> 30) & 1; c->xer_ca = (v >> 29) & 1; c->xer_bc = v & 0x7F;
}




int g_turbo = -1;
static u64 turbo_raw0, turbo_tick0;




#define TB_HZ 40500000ull
#ifdef _WIN32
__declspec(dllimport) int __stdcall QueryPerformanceCounter(long long *c);
__declspec(dllimport) int __stdcall QueryPerformanceFrequency(long long *f);
static u64 qpc_ticks(void) {
    static u64 freq;
    long long c = 0;
    if (!freq) { long long f = 0; QueryPerformanceFrequency(&f); freq = f > 0 ? (u64)f : 1; }
    QueryPerformanceCounter(&c);
    u64 v = (u64)c;
    return (v / freq) * TB_HZ + (v % freq) * TB_HZ / freq;
}
#endif
u64 tb_from_ns(u64 ns) { return ns * 81 / 2000; }
static int fast_clock = -1;
static u64 os_ticks(void) {
#ifdef _WIN32
    if (fast_clock) return qpc_ticks();
#endif
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return tb_from_ns((u64)ts.tv_sec * 1000000000ull + ts.tv_nsec);
}







#if defined(__x86_64__) || defined(__i386__)
#include <cpuid.h>
static int tsc_invariant(void) {
    unsigned a, b, c, d;
    if (!__get_cpuid(0x80000000u, &a, &b, &c, &d) || a < 0x80000007u) return 0;
    __cpuid(0x80000007u, a, b, c, d);
    return (d >> 8) & 1;
}
typedef struct { u64 tsc_a, os_a, last, cyc_per_anchor; double tick_per_cyc; int ok; } TscClk;
static __thread TscClk tscc;
static u64 tsc_ticks(void) {
    TscClk *t = &tscc;
    u64 now = pf_cycles();
    if (!t->ok) {
        u64 o0 = 0, c0 = 0, o1 = 0, c1 = 0;
        for (int k = 0; k < 8; k++) {
            u64 a = pf_cycles(); o0 = os_ticks(); u64 b = pf_cycles(); c0 = a + (b - a) / 2; u64 w0 = b - a;
            do o1 = os_ticks(); while (o1 - o0 < 40500);
            a = pf_cycles(); o1 = os_ticks(); b = pf_cycles(); c1 = a + (b - a) / 2;
            if (w0 < 5000 && b - a < 5000) break;
        }
        t->tick_per_cyc = c1 > c0 ? (double)(o1 - o0) / (double)(c1 - c0) : 0;
        if (t->tick_per_cyc <= 0) { t->ok = -1; return o1; }
        t->cyc_per_anchor = (u64)(81000.0 / t->tick_per_cyc);
        t->tsc_a = c1; t->os_a = o1; t->last = o1; t->ok = 1;
        return o1;
    }
    if (t->ok < 0) return os_ticks();
    u64 dc = now - t->tsc_a;
    if (dc >= t->cyc_per_anchor) {
        u64 c1 = pf_cycles(), o = os_ticks(), c2 = pf_cycles(), c = c1 + (c2 - c1) / 2;
        if ((double)(c2 - c1) * t->tick_per_cyc > 41) goto interp;
        if (c > t->tsc_a && o > t->os_a) {
            double r = (double)(o - t->os_a) / (double)(c - t->tsc_a);
            if (r > t->tick_per_cyc * 0.5 && r < t->tick_per_cyc * 2) t->tick_per_cyc = t->tick_per_cyc * 0.9 + r * 0.1;
        }
        t->tsc_a = c; t->os_a = o;
        t->cyc_per_anchor = (u64)(81000.0 / t->tick_per_cyc);
        if (o > t->last) t->last = o;
        return t->last;
    }
interp:;
    u64 v = t->os_a + (u64)((double)dc * t->tick_per_cyc);
    if (v < t->last) v = t->last;
    return t->last = v;
}
#else
static int tsc_invariant(void) { return 0; }
static u64 tsc_ticks(void) { return os_ticks(); }
#endif
static u64 raw_ticks(void) {
    if (__builtin_expect(fast_clock < 0, 0)) {
        const char *e = getenv("FAST_CLOCK"); fast_clock = !(e && atoi(e) == 0);
        if (e && atoi(e) == 2) {
            if (tsc_invariant()) { fast_clock = 2; }
            if (fast_clock == 2) fprintf(stderr, "[clock] FAST_CLOCK=2: the game clock reads the CPU time-stamp counter (anchored to the OS clock every 2 ms)\n");
            else fprintf(stderr, "[clock] FAST_CLOCK=2 asked for, but this CPU has no invariant time-stamp counter - the normal clock is used\n");
        }
    }
    if (fast_clock == 2) return tsc_ticks();
    return os_ticks();
}









static int el_on = -1; static double el_rate; static u64 el_debt, el_max, el_last;
unsigned long long g_clock_paused_ticks, g_clock_dropped_ticks, g_clock_excess_held_ticks;
static void elastic_init(void) {
    const char *e = getenv("CLOCK_ELASTIC"), *r = getenv("CLOCK_CATCHUP"), *m = getenv("CLOCK_DEBT_MAX");
    el_on = !e || atoi(e) != 0;
    el_rate = r ? atof(r) / 100.0 : 0.25; if (el_rate < 0.01) el_rate = 0.01; if (el_rate > 1) el_rate = 1;
    el_max = (u64)((m ? atof(m) : 200.0) * 40500.0);
}
static u64 elastic_raw(void) {
    u64 r = raw_ticks();
    if (el_on < 0) elastic_init();
    if (!el_on) return r;
    if (el_debt && el_last && r > el_last) {
        u64 rep = (u64)((double)(r - el_last) * el_rate);
        el_debt -= rep < el_debt ? rep : el_debt;
    }
    el_last = r;
    return r - el_debt;
}
static void elastic_stall(u64 dur) {
    if (el_on < 0) elastic_init();
    if (!el_on) return;
    elastic_raw();
    el_debt += dur; g_clock_paused_ticks += dur;
    if (el_debt > el_max) {





        static int jump = -1; if (jump < 0) { const char *e = getenv("CLOCK_JUMP"); jump = e && atoi(e) != 0; }




        u64 ex = el_debt - el_max, hit = dur > el_max ? dur - el_max : 0; el_debt = el_max;
        if (hit > ex) hit = ex;
        if (jump) hit = 0;
        turbo_raw0 += hit; g_clock_excess_held_ticks += hit; g_clock_dropped_ticks += ex - hit;
    }
}
static u64 hold_raw0, hold_el0; static int hold_depth;
static u64 host_ticks(void) {
    if (g_turbo < 0) { const char *e = getenv("TURBO"); g_turbo = (e && atoi(e) > 1) ? atoi(e) : 1; turbo_raw0 = elastic_raw(); turbo_tick0 = turbo_raw0; }
    u64 rr_ticks(u64 real);


    u64 er = hold_depth ? hold_el0 : elastic_raw();
    return rr_ticks(turbo_tick0 + (er - turbo_raw0) * (u64)g_turbo);
}
void set_turbo(int t) {
    if (t < 1) t = 1;
    u64 now = host_ticks();
    turbo_raw0 = elastic_raw(); turbo_tick0 = now; g_turbo = t;
}
static u64 tb_offset;
u64 *rt_tb_offset_ptr(void) { return &tb_offset; }



static void clock_jitter(void) {
    static int every = -1, us; static unsigned long long n;
    if (every < 0) { const char *e = getenv("TEST_CLOCK_JITTER"); every = 0; if (e && sscanf(e, "%d:%d", &every, &us) != 2) every = 0; }
    if (every > 0 && ++n % (unsigned)every == 0) { struct timespec ts = {us / 1000000, (us % 1000000) * 1000L}; nanosleep(&ts, 0); }
}
unsigned long long g_pf_checks, g_pf_ticks, g_pf_clk_chk, g_pf_clk_mftb, g_pf_clk_other, g_pf_cyc_chk, g_pf_cyc_mftb;
int g_pf_in_chk;

void pf_perf_note(char *out, int max, double dt) {
    static unsigned long long c0, t0, k0, m0, o0, cy0, cm0;
    static double ghz;
    if (!ghz) {
        struct timespec a, b; clock_gettime(CLOCK_MONOTONIC, &a); unsigned long long x = pf_cycles();
        struct timespec d = {0, 20000000}; nanosleep(&d, 0);
        clock_gettime(CLOCK_MONOTONIC, &b); unsigned long long y = pf_cycles();
        double s = (b.tv_sec - a.tv_sec) + (b.tv_nsec - a.tv_nsec) * 1e-9;
        ghz = y > x && s > 0 ? (double)(y - x) / s / 1e9 : 1;
    }
    if (dt <= 0) dt = 1;
    snprintf(out, max, " | poll: %.0f checks/s (ticker %.0f/s), clock reads/s: in checks %.0f, mftb %.0f, other %.0f;"
             " us/s: checks %.0f, mftb %.0f",
             (g_pf_checks - c0) / dt, (g_pf_ticks - t0) / dt, (g_pf_clk_chk - k0) / dt, (g_pf_clk_mftb - m0) / dt,
             (g_pf_clk_other - o0) / dt, (g_pf_cyc_chk - cy0) / ghz / 1e3 / dt, (g_pf_cyc_mftb - cm0) / ghz / 1e3 / dt);
    c0 = g_pf_checks; t0 = g_pf_ticks; k0 = g_pf_clk_chk; m0 = g_pf_clk_mftb; o0 = g_pf_clk_other; cy0 = g_pf_cyc_chk;
    cm0 = g_pf_cyc_mftb;
}
u64 host_tb(void) { clock_jitter(); if (g_pf_in_chk) g_pf_clk_chk++; else g_pf_clk_other++; return host_ticks() + tb_offset; }


unsigned long long g_clock_held_ticks, g_clock_holds;
static int hold_menu;
static void clock_hold(int on, int menu) {
    if (on) { if (hold_depth == 0) { hold_el0 = elastic_raw(); hold_raw0 = raw_ticks(); hold_menu = 0; } hold_menu |= menu;
              hold_depth++; return; }
    if (hold_depth <= 0 || --hold_depth) return;
    u64 rn = raw_ticks(), d = rn > hold_raw0 ? rn - hold_raw0 : 0;
    turbo_raw0 += d; if (el_last) el_last += d;
    if (hold_menu) { g_clock_held_ticks += d; g_clock_holds++; }
}
void host_clock_hold(int on) { clock_hold(on, 1); }
void host_clock_hold_gpu(int on) { clock_hold(on, 0); }
#ifdef _WIN32
__declspec(dllimport) void __stdcall Sleep(unsigned long ms);
#endif

void host_menu_test_pause(unsigned field) {
    static int f = -2; static double ms;
    if (f == -2) { const char *e = getenv("MENU_TEST_PAUSE"); f = -1; if (e && sscanf(e, "%d:%lf", &f, &ms) != 2) f = -1; }
    if (f < 0 || field != (unsigned)f) return;
    u64 tb0 = host_tb();
    host_clock_hold(1);
#ifdef _WIN32
    Sleep((unsigned long)ms);
#else
    struct timespec ts = {(time_t)(ms / 1000), (long)((ms - (time_t)(ms / 1000) * 1000) * 1e6)};
    nanosleep(&ts, 0);
#endif
    host_clock_hold(0);
    fprintf(stderr, "[menu] test pause: %.0f ms at VI field %u (game clock held); the game's clock advanced %.1f ms\n", ms, field,
            (double)(host_tb() - tb0) / 40500.0);
}




#ifdef _WIN32
__declspec(dllimport) void __stdcall Sleep(unsigned long ms);
#endif
double g_host_stall_s; unsigned long long g_host_stalls;
static u64 stall_raw0; static int stall_depth;
void host_stall_begin(void) { if (stall_depth++ == 0) stall_raw0 = raw_ticks(); }
void host_stall_end(void) {
    if (--stall_depth == 0) {
        u64 rn = raw_ticks(), dur = rn > stall_raw0 ? rn - stall_raw0 : 0;
        g_host_stall_s += (double)dur / 40500000.0; g_host_stalls++;
        if (!hold_depth) elastic_stall(dur);

    }
    if (stall_depth < 0) stall_depth = 0;
}




PF_HOOK_DECL(g_pf_hook_stall);
void host_stall_inject(void) {
    static int on = -1; static double period, len, jit, from, secs; static u64 next, t0; static unsigned rnd = 12345;
    if (on < 0) {
        const char *e = getenv("STALL"); on = 0;
        if (e && sscanf(e, "%lf:%lf:%lf:%lf:%lf", &period, &len, &jit, &from, &secs) >= 2 && period > 0 && len > 0) {
            on = 1; if (jit < 0) jit = 0;
            fprintf(stderr, "[stall] injecting %.1f ms stalls every %.0f ms (+0..%.0f ms jitter) into the game thread", len, period, jit);
            if (from > 0) fprintf(stderr, ", from second %.0f of the run%s", from, secs > 0 ? " for a while" : "");
            fputc('\n', stderr);
        }
    }
    if (!on) { PF_HOOK_CLEAR(g_pf_hook_stall); return; }
    u64 now = raw_ticks();



    if (!t0) t0 = now;
    if (from > 0) { double t = (double)(now - t0) / 40500000.0; if (t < from || (secs > 0 && t > from + secs)) { next = 0; return; } }
    if (!next) next = now + (u64)(period * 40500);
    if (now < next) return;
    rnd = rnd * 1103515245u + 12345u;
    double ms = len + (jit > 0 ? (double)((rnd >> 8) % 1000) / 1000.0 * jit : 0);
    host_stall_begin();
#ifdef _WIN32
    Sleep((unsigned long)(ms + 0.5));
#else
    struct timespec ts = {(time_t)(ms / 1000), (long)((ms - (time_t)(ms / 1000) * 1000) * 1e6)};
    nanosleep(&ts, 0);
#endif
    host_stall_end();
    next = raw_ticks() + (u64)(period * 40500);
}
void dec_write(u32 v); u32 dec_read(void); void ppc_check_irq(Ctx *c);
extern volatile int g_irq_check;
Ctx *g_ctx;
static u64 tb_last;


u64 rt_tb_last(void) { return tb_last; }
u32 ppc_mftb(Ctx *c, int spr) {
    (void)c;
    int pf_smp = (g_pf_clk_mftb++ & 63) == 0;
    unsigned long long pf_t0 = pf_smp ? pf_cycles() : 0;
    u64 tb = host_ticks() + tb_offset;
    tb_last = tb;
    if (pf_smp) g_pf_cyc_mftb += (pf_cycles() - pf_t0) * 64;
    return spr == 269 ? (u32)(tb >> 32) : (u32)tb;
}
u32 ppc_mfspr(Ctx *c, int spr) {
    switch (spr) {
    case 268: case 284: return ppc_mftb(c, 268);
    case 269: case 285: return ppc_mftb(c, 269);
    case 22: return dec_read();
    default: return c->spr[spr & 1023];
    }
}
void ppc_mtspr(Ctx *c, int spr, u32 v) {
    switch (spr) {
    case 284: tb_offset = (tb_offset & ~0xFFFFFFFFull) + ((u64)v - (host_ticks() & 0xFFFFFFFF)); break;
    case 285: break;
    case 22: dec_write(v); break;
    case 921: { void gx_gather_reset(void); gx_gather_reset(); } break;
    case 25:
        if (v && !rt_sdr1) fprintf(stderr, "[mmu] page tables on (SDR1 = %08x): addresses below 0x80000000 (past main RAM) are translated "
                                   "through the game's own page table and page-fault handler (virtual memory, v1.66)\n", v);
        rt_sdr1 = v; c->spr[25] = v;
        { void mmu_set_sdr1(u32 v); mmu_set_sdr1(v); }
        break;
    case 528: case 530: case 532: case 534: case 536: case 538: case 540: case 542: {
        static int said;
        u32 bepi = v & 0xF0000000u;
        if ((v & 3) && bepi != 0x80000000u && bepi != 0xC0000000u && bepi != 0x90000000u && bepi != 0xD0000000u &&
            bepi != 0xE0000000u && !said++)
            fprintf(stderr, "[hwon] address translation (BAT): the game maps memory at %08x (%s %d) - matters only if it accesses "
                    "it (switched on, not emulated - no effect so far; reported once)\n", bepi, spr < 536 ? "IBAT" : "DBAT",
                    (spr - (spr < 536 ? 528 : 536)) / 2);
        c->spr[spr & 1023] = v; break;
    }
    case 923:
        if (v & 2) {
            u32 dmau = c->spr[922];
            u32 mem = dmau & ~31u, lc = v & ~31u;
            u32 len = (((dmau & 0x1F) << 2) | ((v >> 2) & 3));
            if (len == 0) len = 128;
            len *= 32;
            for (u32 i = 0; i < len; i += 4) {


                if (v & 0x10) wr32(lc + i, rd32(mem + i));
                else wr32(mem + i, rd32(lc + i));
            }
            v &= ~2u;
        }
        break;
    }
    c->spr[spr & 1023] = v;
}
volatile u32 g_irq_pc;
void ppc_mtmsr_at(Ctx *c, u32 v, u32 pc) {
    if (__builtin_expect(g_resume == 2, 0)) { void resume_irq_park(Ctx *c); resume_irq_park(c); return; }
    g_irq_pc = pc; ppc_mtmsr(c, v); g_irq_pc = 0; }
void ppc_mtmsr(Ctx *c, u32 v) {
    u32 old = c->msr;
    c->msr = v;
    if ((v & 0x8000) && !(old & 0x8000)) { extern int g_rr_direct; g_rr_direct = 1; ppc_check_irq(c); }
}
void ppc_mtfsf(Ctx *c, u32 fm, u32 v) {
    u32 m = 0;
    for (int i = 0; i < 8; i++) if (fm & (0x80 >> i)) m |= 0xFu << (28 - 4 * i);
    c->fpscr = (c->fpscr & ~m) | (v & m);
    ppc_fpscr_sync(c);
}
void ppc_fcr1(Ctx *c) { c->cr[1] = (c->fpscr >> 28) & 0xF; }

s32 ppc_fctiw(Ctx *c, double d, int trunc) {
    if (d != d) return (s32)0x80000000;
    if (d >= 2147483647.0) return 0x7FFFFFFF;
    if (d <= -2147483648.0) return (s32)0x80000000;
    if (trunc) return (s32)d;
    switch (c->fpscr & 3) {
    case 0: return (s32)nearbyint(d);
    case 1: return (s32)d;
    case 2: return (s32)ceil(d);
    default: return (s32)floor(d);
    }
}




static double pow2tab[256]; static int pow2_ready;
static inline double pow2i(int n) {
    if (!pow2_ready) { for (int i = 0; i < 256; i++) pow2tab[i] = ldexp(1.0, i - 128); pow2_ready = 1; }
    return (n >= -128 && n < 128) ? pow2tab[n + 128] : ldexp(1.0, n);
}
static double dequant(u32 raw, int type, int scale) {
    double s = pow2i(-scale);
    switch (type) {
    case 4: return (u8)raw * s;
    case 5: return (u16)raw * s;
    case 6: return (s8)raw * s;
    case 7: return (s16)raw * s;
    default: return f32_from_bits(raw);
    }
}
static u32 quant(double v, int type, int scale) {
    if (type == 0) return f32_bits_ftz(v);
    double x = v * pow2i(scale);
    double lo = 0, hi = 0;
    switch (type) {
    case 4: lo = 0; hi = 255; break;
    case 5: lo = 0; hi = 65535; break;
    case 6: lo = -128; hi = 127; break;
    case 7: lo = -32768; hi = 32767; break;
    default: return f32_bits_ftz(v);
    }
    if (x < lo) x = lo;
    if (x > hi) x = hi;
    return (u32)(s32)x;
}
static int sext6(u32 v) { return (int)((v & 0x3F) ^ 0x20) - 0x20; }

int g_f32_fast = 1;
int g_psq_fast = 1;
static void psq_load_v190d(Ctx *c, u32 ea, int fd, int w, int i) {
    u32 gqr = c->spr[912 + i];
    int type = (gqr >> 16) & 7, scale = sext6(gqr >> 24);
    int sz = (type == 4 || type == 6) ? 1 : (type == 5 || type == 7) ? 2 : 4;
    u32 r0 = sz == 1 ? rd8(ea) : sz == 2 ? rd16(ea) : rd32(ea);
    c->f[fd] = dequant(r0, type, scale);
    if (w) c->ps1[fd] = 1.0;
    else {
        u32 r1 = sz == 1 ? rd8(ea + 1) : sz == 2 ? rd16(ea + 2) : rd32(ea + 4);
        c->ps1[fd] = dequant(r1, type, scale);
    }
}
static void psq_store_v190d(Ctx *c, u32 ea, int fs, int w, int i) {
    u32 gqr = c->spr[912 + i];
    int type = gqr & 7, scale = sext6(gqr >> 8);
    int sz = (type == 4 || type == 6) ? 1 : (type == 5 || type == 7) ? 2 : 4;
    u32 v0 = quant(c->f[fs], type, scale);
    if (sz == 1) wr8(ea, v0); else if (sz == 2) wr16(ea, v0); else wr32(ea, v0);
    if (!w) {
        u32 v1 = quant(c->ps1[fs], type, scale);
        if (sz == 1) wr8(ea + 1, v1); else if (sz == 2) wr16(ea + 2, v1); else wr32(ea + 4, v1);
    }
}





static inline __attribute__((always_inline)) double pq_pow2(int n) { u64 b = (u64)(1023 + n) << 52; double d; memcpy(&d, &b, 8); return d; }
void psq_load_slow(Ctx *c, u32 ea, int fd, int w, int i) {
    if (!g_psq_fast) { psq_load_v190d(c, ea, fd, w, i); return; }
    u32 gqr = c->spr[912 + i];
    int type = (gqr >> 16) & 7;
    double s = pq_pow2(-sext6(gqr >> 24));
    switch (type) {
    case 4: c->f[fd] = (u8)rd8(ea) * s; c->ps1[fd] = w ? 1.0 : (u8)rd8(ea + 1) * s; return;
    case 5: c->f[fd] = (u16)rd16(ea) * s; c->ps1[fd] = w ? 1.0 : (u16)rd16(ea + 2) * s; return;
    case 6: c->f[fd] = (s8)rd8(ea) * s; c->ps1[fd] = w ? 1.0 : (s8)rd8(ea + 1) * s; return;
    case 7: c->f[fd] = (s16)rd16(ea) * s; c->ps1[fd] = w ? 1.0 : (s16)rd16(ea + 2) * s; return;
    default: c->f[fd] = f32_from_bits(rd32(ea)); c->ps1[fd] = w ? 1.0 : f32_from_bits(rd32(ea + 4)); return;
    }
}
static inline __attribute__((always_inline)) u32 pq_q(double v, double m, double lo, double hi) {
    double x = v * m;
    if (x < lo) x = lo;
    if (x > hi) x = hi;
    return (u32)(s32)x;
}
void psq_store_slow(Ctx *c, u32 ea, int fs, int w, int i) {
    if (!g_psq_fast) { psq_store_v190d(c, ea, fs, w, i); return; }
    u32 gqr = c->spr[912 + i];
    int type = gqr & 7;
    double m = pq_pow2(sext6(gqr >> 8));
    switch (type) {
    case 4: wr8(ea, pq_q(c->f[fs], m, 0, 255)); if (!w) wr8(ea + 1, pq_q(c->ps1[fs], m, 0, 255)); return;
    case 5: wr16(ea, pq_q(c->f[fs], m, 0, 65535)); if (!w) wr16(ea + 2, pq_q(c->ps1[fs], m, 0, 65535)); return;
    case 6: wr8(ea, pq_q(c->f[fs], m, -128, 127)); if (!w) wr8(ea + 1, pq_q(c->ps1[fs], m, -128, 127)); return;
    case 7: wr16(ea, pq_q(c->f[fs], m, -32768, 32767)); if (!w) wr16(ea + 2, pq_q(c->ps1[fs], m, -32768, 32767)); return;
    default: wr32(ea, f32_bits_ftz(c->f[fs])); if (!w) wr32(ea + 4, f32_bits_ftz(c->ps1[fs])); return;
    }
}


void ppc_lswi(Ctx *c, u32 ea, int rd, int n) {
    int r = rd - 1, i = 0;
    while (n > 0) {
        if (i == 0) { r = (r + 1) & 31; c->r[r] = 0; }
        c->r[r] |= rd8(ea) << (24 - i);
        i = (i + 8) & 31; ea++; n--;
    }
}
void ppc_stswi(Ctx *c, u32 ea, int rs, int n) {
    int r = rs - 1, i = 0;
    while (n > 0) {
        if (i == 0) r = (r + 1) & 31;
        wr8(ea, (c->r[r] >> (24 - i)) & 0xFF);
        i = (i + 8) & 31; ea++; n--;
    }
}
void ppc_lswx(Ctx *c, u32 ea, int rd) { ppc_lswi(c, ea, rd, c->xer_bc & 0x7F); }
void ppc_stswx(Ctx *c, u32 ea, int rs) { ppc_stswi(c, ea, rs, c->xer_bc & 0x7F); }
void hle_Nop(Ctx *c) { (void)c; }





void rt_state_save(StBuf *b) {
    u64 T_save = host_tb(); SB_VAR(b, T_save);
    SB_VAR(b, g_lockedcache);
    Ctx *c = g_ctx; sb_put(b, "ctx.sr", c->sr, sizeof c->sr); sb_put(b, "ctx.spr", c->spr, sizeof c->spr);
    sb_put(b, "ctx.msr", &c->msr, sizeof c->msr);
}
void rt_state_load(StRead *r) {
    Ctx *c = g_ctx;
    SR_VAR(r, g_lockedcache);
    sr_get(r, "ctx.sr", c->sr, sizeof c->sr); sr_get(r, "ctx.spr", c->spr, sizeof c->spr); sr_get(r, "ctx.msr", &c->msr, sizeof c->msr);
    rt_sdr1 = c->spr[25];
    { void mmu_set_sdr1(u32 v); mmu_set_sdr1(rt_sdr1); }
    u64 T_save;
    if (SR_VAR(r, T_save)) {
        if (el_on > 0) { elastic_raw(); u64 d = el_debt; el_debt = 0; turbo_raw0 += d; if (hold_depth) hold_el0 += d; }
        tb_offset = T_save - host_ticks();
    }
}
