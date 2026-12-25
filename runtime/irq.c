







#include "ppc.h"
#include "pollfast.h"
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmsystem.h>
#endif
#include <time.h>
#include <unistd.h>

volatile int g_irq_check;
volatile unsigned g_irq_taken;
unsigned long long g_irq_rechecks;
u32 g_pi_cause = 0x10000;
u32 g_pi_mask;
static u64 dec_deadline = ~0ull;
int g_trace_irq = 0;

void ctx_save_regs(Ctx *c, u32 ctx, u32 srr0, u32 srr1);
void ctx_load_regs(Ctx *c, u32 ctx);
void ctx_bind_current(u32 ctx, jmp_buf *jb);
void ctx_unbind(u32 ctx);
u64 host_tb(void);
void vi_tick(void);
void stat_irq(int exc, u32 bits);

#ifndef _WIN32
#define FIFOEV_WEAK __attribute__((weak))
#else
#define FIFOEV_WEAK
#endif
void gx_fifo_ev(char kind, u32 a, u32 b) FIFOEV_WEAK;

extern void bb_int(u32 cause) __attribute__((weak));
void pi_raise(u32 bits) { if (!(g_pi_cause & bits) && bb_int) bb_int(bits); g_pi_cause |= bits; g_irq_check = 1; }
void pi_clear(u32 bits) { g_pi_cause &= ~bits; }

void dec_write(u32 v) {
    if ((s32)v < 0) dec_deadline = 0;
    else dec_deadline = host_tb() + v;
    g_irq_check = 1;
}
u32 dec_read(void) {
    if (dec_deadline == ~0ull) return 0x7FFFFFFF;
    u64 now = host_tb();
    return (u32)(dec_deadline - now);
}




#include "hangclock.h"
static u64 hang_off_since;
void irq_reboot(void) { g_pi_mask = 0; g_pi_cause &= 0x10000; dec_deadline = ~0ull; hang_off_since = 0; g_irq_check = 1; }
static void deliver(Ctx *c, int exc) {
    u32 ctx = rd32(0x800000D4);
    if (!ctx) { if (g_trace_irq) fprintf(stderr, "[irq] no current context\n"); return; }
    g_irq_taken++;
    jmp_buf jb;
    ctx_save_regs(c, ctx, 0x80000000u | (exc << 8), c->msr);
    wr16(ctx + 0x1A2, rd16(ctx + 0x1A2) | 2);
    { extern volatile u32 g_irq_pc; void ctx_bind_current_at(u32 ctx, jmp_buf *jb, u32 ipc);
      ctx_bind_current_at(ctx, &jb, g_irq_pc); }
    if (setjmp(jb)) {

        ctx_unbind(ctx);
        return;
    }
    u32 handler = rd32(0x80003000u + 4 * exc);
    if (g_trace_irq) fprintf(stderr, "[irq] exception %d -> handler %08x ctx %08x cause %08x mask %08x\n",
                             exc, handler, ctx, g_pi_cause, g_pi_mask);
    stat_irq(exc, g_pi_cause & g_pi_mask);
    if (gx_fifo_ev) gx_fifo_ev('I', (u32)exc, g_pi_cause & g_pi_mask);
    c->msr &= ~0x8000u;
    c->r[3] = exc;
    c->r[4] = ctx;
    call_indirect(c, handler);

    ctx_load_regs(c, ctx);
    ctx_unbind(ctx);
}

















#define IRQ_CHAIN_MAX 16
unsigned long long g_irq_chained;
int irq_chain_on(void);
static void deliver_chain(Ctx *c, u32 pend, u32 ipc) {
    extern volatile u32 g_irq_pc;
    for (int n = 0; n < IRQ_CHAIN_MAX; n++) {
        u32 now = g_pi_cause & g_pi_mask & 0xFFFF;
        if (!now || now == pend || !(c->msr & 0x8000) || !irq_chain_on()) return;
        pend = now; g_irq_chained++;
        g_irq_pc = ipc;
        deliver(c, 4);
    }
}






static int ram_str(u32 a, char *out, int max);
int guest_str(u32 a, char *out, int max) { return ram_str(a, out, max); }
static int ram_str(u32 a, char *out, int max) {
    if (a < 0x80000000u || a >= 0x817FFFF0u) return 0;
    int n = 0;
    for (; n < max - 1; n++) {
        u8 ch = (u8)rd8(a + n);
        if (!ch) break;
        if (ch == '\n' || ch == '\t') ch = ' ';
        if (ch < 32 || ch > 126) return 0;
        out[n] = (char)ch;
    }
    out[n] = 0;
    return n >= 4 ? n : 0;
}
static void hang_report(Ctx *c, double secs) {
    fprintf(stderr, "[hang] the game has kept interrupts disabled for %.0f s with an interrupt pending (PI cause %05x mask %05x) - "
            "it stopped on purpose (OSPanic / assert / PPCHalt) or is deadlocked\n", secs, g_pi_cause, g_pi_mask);
    fprintf(stderr, "[hang] r1 %08x lr %08x r3 %08x r4 %08x r5 %08x r6 %08x\n", R(1), c->lr, R(3), R(4), R(5), R(6));
    { extern char g_game_gave_up[];
      if (g_game_gave_up[0]) fprintf(stderr, "[hang] the game gave up before this: %s\n", g_game_gave_up); }
    {
        char chain[400]; int n = snprintf(chain, sizeof chain, "[hang] call chain (newest first): %08x", c->lr);
        u32 f = R(1);
        for (int d = 0; d < 12 && f >= 0x80000000u && f < 0x817FFFF8u; d++) {
            u32 nf = rd32(f), lr = nf >= 0x80000000u && nf < 0x817FFFF8u ? rd32(nf + 4) : 0;
            if (!lr || nf <= f) break;
            n += snprintf(chain + n, sizeof chain - n, " <- %08x", lr);
            f = nf;
            if (n > (int)sizeof chain - 16) break;
        }
        fprintf(stderr, "%s   (return addresses: f_<addr> in the generated code contains them)\n", chain);
    }
    char b[160];
    int shown = 0;
    for (int i = 3; i <= 10; i++)
        if (ram_str(R(i), b, sizeof b)) { fprintf(stderr, "[hang] r%d -> \"%s\"\n", i, b); shown++; }
    u32 seen[24]; int ns = 0;
    for (u32 o = 0; o < 0x1000 && shown < 24; o += 4) {
        u32 a = R(1) + o;
        if (a < 0x80000000u || a >= 0x817FFFFCu) break;
        u32 p = rd32(a);
        int dup = 0; for (int k = 0; k < ns; k++) dup |= seen[k] == p;
        if (dup || !ram_str(p, b, sizeof b)) continue;
        if (ns < 24) seen[ns++] = p;
        fprintf(stderr, "[hang] stack+%03x -> \"%s\"\n", o, b); shown++;
    }
    for (u32 o = 0; o < 0x400 && shown < 32; o += 4) {
        u32 a = R(1) + o;
        if (a >= 0x817FFFF0u) break;
        u8 c0 = (u8)rd8(a), prev = o ? (u8)rd8(a - 1) : 0;
        if (c0 < 33 || c0 > 126 || (prev >= 32 && prev <= 126)) continue;
        int n = ram_str(a, b, sizeof b);
        if (n >= 5) { fprintf(stderr, "[hang] in stack+%03x: \"%s\"\n", o, b); shown++; o += (u32)n & ~3u; }
    }
    if (!shown) fprintf(stderr, "[hang] no text found in registers or on the stack\n");
}









static int idle_on = -1, idle_waiting;
static pthread_mutex_t idle_mx = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t idle_cv = PTHREAD_COND_INITIALIZER;
unsigned long long g_idle_rests; double g_idle_rest_s;
void irq_idle_wake(void) {
    if (!idle_waiting) return;
    pthread_mutex_lock(&idle_mx); pthread_cond_signal(&idle_cv); pthread_mutex_unlock(&idle_mx);
}
static void idle_rest(void) {
    if (idle_on < 0) {
        const char *e = getenv("IDLE_SLEEP"); idle_on = e && atoi(e) > 0;
        if (idle_on) fprintf(stderr, "[idle] CPU heat saver on: the game thread sleeps while the game is idle\n");
    }
    if (!idle_on || rd32(0x800000E4u) != 0 || g_irq_check) return;
    struct timespec t0, dl; clock_gettime(CLOCK_REALTIME, &t0);
    dl = t0; dl.tv_nsec += 1000000;
    if (dl.tv_nsec >= 1000000000L) { dl.tv_sec++; dl.tv_nsec -= 1000000000L; }
    pthread_mutex_lock(&idle_mx);
    idle_waiting = 1;
    if (!g_irq_check) pthread_cond_timedwait(&idle_cv, &idle_mx, &dl);
    idle_waiting = 0;
    pthread_mutex_unlock(&idle_mx);
    struct timespec t1; clock_gettime(CLOCK_REALTIME, &t1);
    g_idle_rests++; g_idle_rest_s += (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9;
}







int g_idle_skip;
unsigned long long g_idle_skips; double g_idle_skip_s;
static int idle_skip_init_done;
void idle_skip_init(void) {
    if (idle_skip_init_done) return;
    idle_skip_init_done = 1;
    const char *e = getenv("IDLE_SLEEP");
    g_idle_skip = e && atoi(e) >= 2;
    if (g_idle_skip) fprintf(stderr, "[idle] idle-skip on: the game's own wait loops wait for the next tick instead of spinning\n");
}
void idle_spin(u32 pc) {
    static u32 last_pc; static unsigned n;
    extern int g_rr_mode;
    if (pc != last_pc) { last_pc = pc; n = 0; return; }
    if (++n < 64 || g_irq_check || g_rr_mode == 2) return;
    n = 0;
    struct timespec t0, dl; clock_gettime(CLOCK_REALTIME, &t0);
    dl = t0; dl.tv_nsec += 1000000;
    if (dl.tv_nsec >= 1000000000L) { dl.tv_sec++; dl.tv_nsec -= 1000000000L; }
    pthread_mutex_lock(&idle_mx);
    idle_waiting = 1;
    if (!g_irq_check) pthread_cond_timedwait(&idle_cv, &idle_mx, &dl);
    idle_waiting = 0;
    pthread_mutex_unlock(&idle_mx);
    struct timespec t1; clock_gettime(CLOCK_REALTIME, &t1);
    g_idle_skips++; g_idle_skip_s += (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9;
}





int g_rjv_dry;
void ppc_check_irq(Ctx *c) {
    if (__builtin_expect(g_rjv_dry, 0)) return;
    if (__builtin_expect(g_resume == 2, 0)) { void resume_irq_park(Ctx *c); resume_irq_park(c); return; }
    g_irq_check = 0;

    int pf_smp = (g_pf_checks++ & 63) == 0; g_pf_in_chk = 1; unsigned long long pf_t0 = pf_smp ? pf_cycles() : 0;

    if (!g_poll_fast || g_pf_hook_probe) { void state_probe(Ctx *c); state_probe(c); }
    if (!g_poll_fast || g_pf_hook_state) { void state_poll(Ctx *c); state_poll(c); }
    extern int g_rr_direct, g_rr_mode; int direct = g_rr_direct;
    { void rr_irq(void); rr_irq(); }
    {

        void gx_pe_deliver(int n); int rr_pe_take(void);
        if (g_rr_mode == 2) { int n = direct ? 0 : rr_pe_take(); if (n) gx_pe_deliver(n); }
        else if (!direct) gx_pe_deliver(-1);
    }

    { int pf_once_mode(int rr_mode); g_pf_once = pf_once_mode(g_rr_mode); }
    vi_tick();
    int once = g_pf_once; g_pf_once = 0;
    g_pf_in_chk = 0; if (pf_smp) g_pf_cyc_chk += (pf_cycles() - pf_t0) * 64;
    if (!(c->msr & 0x8000)) {
        static int reported, limit = -1;
        if (limit < 0) { const char *e = getenv("HANG_SECS"); limit = e ? atoi(e) : 3; }
        if (!(g_pi_cause & g_pi_mask & 0xFFFF)) { hang_off_since = 0; return; }
        u64 now = once ? g_pf_now : host_tb();
        if (hang_due(&hang_off_since, now, (u64)limit * 40500000ull) && !reported) {
            reported = 1;
            hang_report(c, (double)(now - hang_off_since) / 40500000.0);
        }
        return;
    }
    hang_off_since = 0;
    u32 pend = g_pi_cause & g_pi_mask & 0xFFFF;
    extern volatile u32 g_irq_pc; u32 ipc = g_irq_pc;
    if (pend) { deliver(c, 4); deliver_chain(c, pend, ipc); return; }
    if (dec_deadline != ~0ull && (once ? g_pf_now : host_tb()) >= dec_deadline) {
        dec_deadline = ~0ull;
        deliver(c, 8);
        deliver_chain(c, 0, ipc);
        return;
    }
    if (!direct && g_rr_mode != 2) idle_rest();
}




volatile unsigned long long g_idle_samples, g_all_samples;
volatile int g_in_render;
extern int g_rr_mode;


#define TICK() do { if (g_rr_mode != 2) { g_irq_check = 1; g_pf_ticks++; irq_idle_wake(); } } while (0)
static inline void idle_sample(void) { g_all_samples++; if (rd32(0x800000E4u) == 0 && !g_in_render) g_idle_samples++; }

static void *ticker(void *arg) {
    (void)arg;
#ifdef _WIN32

    timeBeginPeriod(1);



    {
        const char *tu = getenv("TICKER_US"); int us = tu && atoi(tu) > 0 ? atoi(tu) : 250;
        HANDLE ht = us < 1000 ? CreateWaitableTimerExW(NULL, NULL, 0x00000002  ,
                                                       0x1F0003  ) : NULL;
        if (ht) {
            fprintf(stderr, "[irq] interrupt timer: high resolution, every %d us\n", us);
            for (;;) {
                LARGE_INTEGER due; due.QuadPart = -(LONGLONG)us * 10;
                if (!SetWaitableTimer(ht, &due, 0, NULL, NULL, FALSE)) break;
                WaitForSingleObject(ht, INFINITE);
                TICK(); idle_sample();
            }
            CloseHandle(ht);
        }
        fprintf(stderr, "[irq] interrupt timer: Sleep(1) (1-2 ms; no high-resolution timer on this Windows)\n");
    }
    for (;;) { Sleep(1); TICK(); idle_sample(); }
#else

    const char *tu = getenv("TICKER_US"); int us = tu && atoi(tu) > 0 ? atoi(tu) : 250;
    for (;;) { usleep(us); TICK(); idle_sample(); }
#endif
    return 0;
}
static void ticker_start(void) { pthread_t t; pthread_create(&t, 0, ticker, 0); }
void irq_init(void) {
    idle_skip_init();
    { const char *e = getenv("POLL_FAST"); g_poll_fast = !(e && atoi(e) == 0);
      if (!g_poll_fast) fprintf(stderr, "[irq] POLL_FAST=0: interrupt checks take the v1.90b path (every unit reads the clock)\n"); }
    { extern int g_psq_fast; const char *e = getenv("PSQ_FAST"); g_psq_fast = !(e && atoi(e) == 0);
      if (!g_psq_fast) fprintf(stderr, "[irq] PSQ_FAST=0: psq_l / psq_st take the v1.90d helpers\n"); }
    { extern int g_f32_fast; const char *e = getenv("F32_FAST"); g_f32_fast = !(e && atoi(e) == 0);
      if (!g_f32_fast) fprintf(stderr, "[irq] F32_FAST=0: every single -> double conversion takes the exact bit algorithm\n"); }
    { const char *e = getenv("GX_STORE_FAST");
      if (e && atoi(e) == 0) fprintf(stderr, "[irq] GX_STORE_FAST=0: gather-pipe writes from the slow store path go host_ptr -> mmio_write (v1.90d)\n"); }
    extern int g_rr_mode; extern void (*rr_live_start)(void);
    rr_live_start = ticker_start;
    if (g_rr_mode == 2) return;
    ticker_start();
}


void irq_state_save(StBuf *b) { SB_VAR(b, g_pi_cause); SB_VAR(b, g_pi_mask); SB_VAR(b, dec_deadline); }
void irq_state_load(StRead *r) { SR_VAR(r, g_pi_cause); SR_VAR(r, g_pi_mask); SR_VAR(r, dec_deadline); g_irq_check = 1; }
