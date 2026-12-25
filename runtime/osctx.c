











#include "ppc.h"
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <sys/mman.h>
#include <ucontext.h>
#endif

#define FIBER_STACK (8u << 20)
#include "stackguard.h"
#define MAX_BIND 256

typedef struct Fiber {
#ifdef _WIN32
    LPVOID fib;
#else
    ucontext_t uc;
#endif
    jmp_buf *wake_jb;
    int id;
    int coro;
    void *stk;

    int ss_parked;
    u32 ss_sp, ss_top;
    u32 ss_entry;
    u32 ss_lr_in;
    struct Fiber *ss_creator, *ss_wait;
} Fiber;

typedef struct { u32 ctx; Fiber *f; jmp_buf *jb; u32 srr0, sp; int kind; u32 ipc; } Binding;


enum { PARK_SAVE = 1, PARK_IRQ = 2 };

static Fiber main_fiber;
static Fiber *cur;
static Binding binds[MAX_BIND];
static int nbinds, nfibers = 1;
extern Ctx *g_ctx;
int g_trace_threads = 0;
#ifndef _WIN32
#define FIFOEV_WEAK __attribute__((weak))
#else
#define FIFOEV_WEAK
#endif
void gx_fifo_ev(char kind, u32 a, u32 b) FIFOEV_WEAK;
u32 g_resumed_ctx;
void stat_ctx_load(int new_thread);

void ctx_unbind(u32 ctx);
void hle_save_resumed(Ctx *c) { (void)c; ctx_unbind(g_resumed_ctx); }

static Binding *bind_slot(u32 ctx) {
    for (int i = 0; i < nbinds; i++)
        if (binds[i].ctx == ctx) return &binds[i];



    for (int i = 0; i < nbinds; i++)
        if (!binds[i].f) return &binds[i];
    if (nbinds == MAX_BIND) {
        fprintf(stderr, "[ctx] too many contexts:");
        for (int i = 0; i < 24; i++) fprintf(stderr, " %08x%s", binds[i].ctx, binds[i].f ? "*" : "");
        fprintf(stderr, " ...\n"); abort();
    }
    return &binds[nbinds++];
}
static void bind_park(u32 ctx, Fiber *f, jmp_buf *jb, int kind, u32 ipc) {
    *bind_slot(ctx) = (Binding){ctx, f, jb, rd32(ctx + 0x198), rd32(ctx + 4), kind, ipc};
}
static void bind_ctx(u32 ctx, Fiber *f, jmp_buf *jb) { bind_park(ctx, f, jb, PARK_SAVE, 0); }

static Binding *find(u32 ctx) {
    for (int i = 0; i < nbinds; i++) if (binds[i].ctx == ctx && binds[i].f) return &binds[i];
    return 0;
}
void ctx_unbind(u32 ctx) {
    for (int i = 0; i < nbinds; i++) if (binds[i].ctx == ctx) binds[i].f = 0;
}


enum { O_GPR = 0x0, O_CR = 0x80, O_LR = 0x84, O_CTR = 0x88, O_XER = 0x8C, O_FPR = 0x90,
       O_FPSCR = 0x194, O_SRR0 = 0x198, O_SRR1 = 0x19C, O_MODE = 0x1A0, O_STATE = 0x1A2,
       O_GQR = 0x1A4, O_PSF = 0x1C8 };





unsigned long long g_ctx_saves, g_ctx_loads;
#if !defined(GC_MEM_OUTLINE) && !defined(GC_WRITE_WATCH)
#define CTX_FAST(a) ((u32)((a) - 0x80000000u) < 0x02000000u - 0x2C8u)
#else
#define CTX_FAST(a) 0
#endif
void ctx_save_regs(Ctx *c, u32 ctx, u32 srr0, u32 srr1) {
    g_ctx_saves++;
    if (CTX_FAST(ctx)) {
        u8 *m = g_mem + (ctx - 0x80000000u);
        u32 g[32]; for (int i = 0; i < 32; i++) g[i] = __builtin_bswap32(c->r[i]);
        memcpy(m + O_GPR, g, sizeof g);
        u64 f[32], q[32]; for (int i = 0; i < 32; i++) { f[i] = __builtin_bswap64(f64_bits(c->f[i])); q[i] = __builtin_bswap64(f64_bits(c->ps1[i])); }
        memcpy(m + O_FPR, f, sizeof f); memcpy(m + O_PSF, q, sizeof q);
        wr32(ctx + O_CR, ppc_get_cr(c)); wr32(ctx + O_LR, c->lr); wr32(ctx + O_CTR, c->ctr); wr32(ctx + O_XER, ppc_get_xer(c));
        wr32(ctx + O_FPSCR, c->fpscr);
        for (int i = 0; i < 8; i++) wr32(ctx + O_GQR + 4 * i, c->spr[912 + i]);
        wr32(ctx + O_SRR0, srr0); wr32(ctx + O_SRR1, srr1);
        return;
    }
    for (int i = 0; i < 32; i++) wr32(ctx + O_GPR + 4 * i, c->r[i]);
    wr32(ctx + O_CR, ppc_get_cr(c));
    wr32(ctx + O_LR, c->lr);
    wr32(ctx + O_CTR, c->ctr);
    wr32(ctx + O_XER, ppc_get_xer(c));
    for (int i = 0; i < 32; i++) {
        wr64(ctx + O_FPR + 8 * i, f64_bits(c->f[i]));
        wr64(ctx + O_PSF + 8 * i, f64_bits(c->ps1[i]));
    }
    wr32(ctx + O_FPSCR, c->fpscr);
    for (int i = 0; i < 8; i++) wr32(ctx + O_GQR + 4 * i, c->spr[912 + i]);
    wr32(ctx + O_SRR0, srr0);
    wr32(ctx + O_SRR1, srr1);
}

void ctx_load_regs(Ctx *c, u32 ctx) {
    g_ctx_loads++;
    if (CTX_FAST(ctx)) {
        const u8 *m = g_mem + (ctx - 0x80000000u);
        u32 g[32]; memcpy(g, m + O_GPR, sizeof g); for (int i = 0; i < 32; i++) c->r[i] = __builtin_bswap32(g[i]);
        u64 f[32], q[32]; memcpy(f, m + O_FPR, sizeof f); memcpy(q, m + O_PSF, sizeof q);
        for (int i = 0; i < 32; i++) { c->f[i] = f64_from_bits(__builtin_bswap64(f[i])); c->ps1[i] = f64_from_bits(__builtin_bswap64(q[i])); }
    } else {
        for (int i = 0; i < 32; i++) c->r[i] = rd32(ctx + O_GPR + 4 * i);
        for (int i = 0; i < 32; i++) {
            c->f[i] = f64_from_bits(rd64(ctx + O_FPR + 8 * i));
            c->ps1[i] = f64_from_bits(rd64(ctx + O_PSF + 8 * i));
        }
    }
    ppc_set_cr(c, rd32(ctx + O_CR), 0xFF);
    c->lr = rd32(ctx + O_LR);
    c->ctr = rd32(ctx + O_CTR);
    ppc_set_xer(c, rd32(ctx + O_XER));
    c->fpscr = rd32(ctx + O_FPSCR); ppc_fpscr_sync(c);
    for (int i = 0; i < 8; i++) c->spr[912 + i] = rd32(ctx + O_GQR + 4 * i);
    c->msr = rd32(ctx + O_SRR1) | 0x2000;
}


void resume_parked(void);
typedef struct { int kind; u32 ctx, ipc, sp; } ResumeTarget;
ResumeTarget g_rs;
void hle_save_first(Ctx *c, jmp_buf *jb) {
    if (__builtin_expect(g_resume == 2, 0)) {
        bind_ctx(g_rs.ctx, cur, jb);
        resume_parked();
    }
    u32 ctx = c->r[3];
    u32 r3 = c->r[3];
    c->r[3] = 1;
    ctx_save_regs(c, ctx, c->lr, c->msr);
    wr16(ctx + O_STATE, rd16(ctx + O_STATE) & ~2u);
    bind_ctx(ctx, cur, jb);
    if (g_trace_threads) fprintf(stderr, "[ctx] OSSaveContext(%08x) from %08x jb %08x r1 %08x\n", ctx, c->lr, (u32)(uintptr_t)jb, c->r[1]);
    c->r[3] = 0;
    (void)r3;
}









typedef struct { u32 env, sp, lr; Fiber *f; jmp_buf *jb; } SjBind;

#define MAX_SJ 1024
static SjBind sjb[MAX_SJ];
static int sj_next;
unsigned long long g_longjmps, g_longjmps_unbound;
unsigned long long g_coro_starts, g_coro_switches, g_coro_reused;

static int sj_live(const SjBind *b) { return b->jb && rd32(b->env) == b->lr && rd32(b->env + 8) == b->sp; }
void hle_setjmp_first(Ctx *c, jmp_buf *jb) {
    if (__builtin_expect(g_resume == 2, 0)) {
        u32 env = g_rs.ctx; int k = -1;
        for (int i = 0; i < MAX_SJ && k < 0; i++) if (!sjb[i].jb) k = i;
        if (k < 0) k = 0;
        sjb[k] = (SjBind){env, rd32(env + 8), rd32(env), cur, jb};
        resume_parked();
    }
    u32 env = c->r[3];
    int k = -1;
    for (int i = 0; i < MAX_SJ && k < 0; i++) if (sjb[i].jb && sjb[i].env == env) k = i;
    for (int i = 0; i < MAX_SJ && k < 0; i++) if (!sjb[i].jb) k = i;
    for (int i = 0; i < MAX_SJ && k < 0; i++) if (!sj_live(&sjb[i])) k = i;
    if (k < 0) { k = sj_next; sj_next = (sj_next + 1) % MAX_SJ; }
    sjb[k] = (SjBind){env, c->r[1], c->lr, cur, jb};
}
void hle_setjmp_resumed(Ctx *c) { (void)c; }
static Fiber *coro_fiber(void);
static void switch_to(Fiber *to, jmp_buf *jb);
void hle_Longjmp(Ctx *c) {
    u32 env = c->r[3], val = c->r[4];
    c->r[5] = c->lr = rd32(env);
    c->r[6] = rd32(env + 4); ppc_set_cr(c, c->r[6], 0xFF);
    c->r[1] = rd32(env + 8); c->r[2] = rd32(env + 12);
    for (int i = 13; i < 32; i++) c->r[i] = rd32(env + 20 + 4 * (i - 13));
    for (int i = 14; i < 32; i++) c->f[i] = f64_from_bits(rd64(env + 0x60 + 8 * (i - 14)));
    c->f[0] = f64_from_bits(rd64(env + 0xF0));
    c->fpscr = (u32)rd64(env + 0xF0); ppc_fpscr_sync(c);
    c->cr[0] = (u8)((val == 0 ? 2 : (s32)val < 0 ? 8 : 4) | (c->xer_so & 1));
    c->r[3] = val ? val : 1;
    g_longjmps++;
    for (int i = 0; i < MAX_SJ; i++)
        if (sjb[i].jb && sjb[i].f == cur && sjb[i].env == env && sjb[i].sp == c->r[1] && sjb[i].lr == c->lr) longjmp(*sjb[i].jb, 1);
    for (int i = 0; i < MAX_SJ; i++)
        if (sjb[i].jb && sjb[i].env == env && sjb[i].sp == c->r[1] && sjb[i].lr == c->lr) {
            if (sjb[i].f == cur) longjmp(*sjb[i].jb, 1);



            g_coro_switches++;
            switch_to(sjb[i].f, sjb[i].jb);
            fprintf(stderr, "[ctx] coroutine switch returned unexpectedly\n"); abort();
        }



    if (lookup_function(c->lr) && c->r[1] != 0) {
        g_coro_starts++;
        Fiber *f = coro_fiber();
        c->spr[1023] = c->lr;
        if (g_trace_threads) fprintf(stderr, "[ctx] longjmp(%08x) starts a coroutine at %08x (sp %08x) on fiber %d\n",
                                     env, c->lr, c->r[1], f->id);
        switch_to(f, 0);
        fprintf(stderr, "[ctx] coroutine start returned unexpectedly\n"); abort();
    }

    if (g_longjmps_unbound++ < 5)
        fprintf(stderr, "[ctx] longjmp(%08x) without a bound setjmp (lr %08x): registers restored, returning normally\n", env, c->lr);
}


void hle_OSSaveContext(Ctx *c) {
    fprintf(stderr, "[ctx] OSSaveContext called indirectly (lr=%08x); resume will not work\n", c->lr);
    ctx_save_regs(c, c->r[3], c->lr, c->msr);
    c->r[3] = 0;
}


#ifdef _WIN32
static void fiber_entry(void);
static VOID CALLBACK fiber_entry_win(LPVOID p) { (void)p; rt_stack_reserve(); fiber_entry(); }
#endif
static void fiber_entry(void) {
    Ctx *c = g_ctx;

    u32 entry = c->spr[1023];
    if (g_trace_threads) fprintf(stderr, "[ctx] fiber %d starts thread at %08x\n", cur->id, entry);
    call_indirect(c, entry);

    u32 lr = c->lr;
    if (g_trace_threads) fprintf(stderr, "[ctx] thread returned, continuing at lr=%08x\n", lr);
    call_indirect(c, lr);
    fprintf(stderr, "[ctx] thread exit path returned\n");
    abort();
}


static void coro_entry(void) {
    Ctx *c = g_ctx;
    u32 entry = c->spr[1023];
    if (g_trace_threads) fprintf(stderr, "[ctx] fiber %d starts coroutine %08x\n", cur->id, entry);
    call_indirect(c, entry);
    fprintf(stderr, "[ctx] coroutine %08x returned (lr %08x) - a process function must end by jumping back to its "
            "scheduler; stopping\n", entry, c->lr);
    abort();
}
#ifdef _WIN32
static VOID CALLBACK coro_entry_win(LPVOID p) { (void)p; rt_stack_reserve(); coro_entry(); }
#endif
static void ss_entry(void);
#ifdef _WIN32
static VOID CALLBACK ss_entry_win(LPVOID p) { (void)p; rt_stack_reserve(); ss_entry(); }
#endif

static void fiber_make(Fiber *f, int coro) {
    f->coro = coro;
#ifdef _WIN32
    if (f->fib) DeleteFiber(f->fib);
    f->fib = CreateFiberEx(256 << 10, FIBER_STACK, FIBER_FLAG_FLOAT_SWITCH, coro == 2 ? ss_entry_win : coro ? coro_entry_win : fiber_entry_win, f);
    if (!f->fib) { fprintf(stderr, "[ctx] CreateFiberEx failed (%lu)\n", (unsigned long)GetLastError()); abort(); }
#else
    if (!f->stk) f->stk = rt_fiber_stack(FIBER_STACK);
    getcontext(&f->uc);
    f->uc.uc_stack.ss_sp = f->stk;
    f->uc.uc_stack.ss_size = FIBER_STACK;
    f->uc.uc_link = 0;
    makecontext(&f->uc, coro == 2 ? ss_entry : coro ? coro_entry : fiber_entry, 0);
#endif
}
static Fiber *new_fiber(void) {
    Fiber *f = calloc(1, sizeof *f);
    f->id = nfibers++;
    fiber_make(f, 0);
    return f;
}



#define MAX_CORO 4096
static Fiber *coros[MAX_CORO];
static int ncoros;
static int fiber_in_use(Fiber *f) {
    if (f == cur) return 1;
    for (int i = 0; i < nbinds; i++) if (binds[i].f == f) return 1;
    for (int i = 0; i < MAX_SJ; i++) if (sjb[i].f == f && sj_live(&sjb[i])) return 1;
    return 0;
}
static Fiber *coro_fiber(void) {
    for (int i = 0; i < ncoros; i++)
        if (!fiber_in_use(coros[i])) {
            Fiber *f = coros[i];
            for (int k = 0; k < MAX_SJ; k++) if (sjb[k].f == f) sjb[k].jb = 0;
            fiber_make(f, 1);
            g_coro_reused++;
            return f;
        }
    Fiber *f = calloc(1, sizeof *f);
    f->id = nfibers++;
    fiber_make(f, 1);
    if (ncoros < MAX_CORO) coros[ncoros++] = f;
    else if (ncoros == MAX_CORO) { fprintf(stderr, "[ctx] more than %d live coroutines: not recycled any more\n", MAX_CORO); ncoros++; }
    return f;
}

static void switch_to(Fiber *to, jmp_buf *jb) {
    Fiber *from = cur;
    to->wake_jb = jb;
    cur = to;
#ifdef _WIN32
    (void)from;
    SwitchToFiber(to->fib);
#else
    swapcontext(&from->uc, &to->uc);
#endif

    { extern Ctx *g_ctx; ppc_fpscr_sync(g_ctx); }
    if (cur->wake_jb) { jmp_buf *w = cur->wake_jb; cur->wake_jb = 0; longjmp(*w, 1); }
}


















#define SS_WIN 0x10000u
#define MAX_SSP 256
static Fiber *ssp[MAX_SSP];
u32 g_ss_n;
static Fiber *ssf[MAX_SSP];
static int nssf;
static int ss_live[MAX_SSP];
unsigned long long g_ss_starts, g_ss_switches, g_ss_returns, g_ss_dropped, g_ss_reused, g_ss_exits;
static int ss_tr = -1;
static int ss_trace(void) { if (ss_tr < 0) { const char *e = getenv("SS_TRACE"); ss_tr = e ? atoi(e) : 0; } return ss_tr || g_trace_threads; }
static void ss_unpark(Fiber *f) {
    for (u32 i = 0; i < g_ss_n; i++) if (ssp[i] == f) { ssp[i] = ssp[--g_ss_n]; break; }
    f->ss_parked = 0;
}
static void ss_park(Fiber *f, u32 sp) {
    if (g_ss_n >= MAX_SSP) { fprintf(stderr, "[ctx] more than %d guest stacks waiting (stack fibers) - stopping\n", MAX_SSP); abort(); }
    f->ss_sp = sp; f->ss_parked = 1; ssp[g_ss_n++] = f;
}
static u32 ss_dist(const Fiber *f, u32 sp, u32 v) {
    if (v < sp) return ~0u;
    if (f->ss_top ? v > f->ss_top : v - sp >= SS_WIN) return ~0u;
    return v - sp;
}
static Fiber *ss_owner(u32 v, u32 *dist) {
    Fiber *b = 0; u32 bd = ~0u;
    for (u32 i = 0; i < g_ss_n; i++) { u32 d = ss_dist(ssp[i], ssp[i]->ss_sp, v); if (d < bd) { bd = d; b = ssp[i]; } }
    *dist = bd; return b;
}
static int ss_index(const Fiber *f) { for (int i = 0; i < nssf; i++) if (ssf[i] == f) return i; return -1; }
static Fiber *ss_fiber(void) {
    for (int i = 0; i < nssf; i++)
        if (!ss_live[i] && !ssf[i]->ss_parked && !fiber_in_use(ssf[i])) {
            for (int k = 0; k < MAX_SJ; k++) if (sjb[k].f == ssf[i]) sjb[k].jb = 0;
            fiber_make(ssf[i], 2); ss_live[i] = 1; g_ss_reused++; return ssf[i];
        }
    if (nssf == MAX_SSP) { fprintf(stderr, "[ctx] more than %d guest stacks (stack fibers) - stopping\n", MAX_SSP); abort(); }
    Fiber *f = calloc(1, sizeof *f);
    f->id = nfibers++;
    fiber_make(f, 2);
    ss_live[nssf] = 1; ssf[nssf++] = f;
    return f;
}



static u32 g_ss_to;
u32 rt_ss_take_to(void) { u32 v = g_ss_to; g_ss_to = 0; return v; }
static void ss_go(Fiber *to, u32 old) {
    Fiber *me = cur;
    ss_park(me, old);
    if (to->ss_parked) ss_unpark(to);
    switch_to(to, 0);
    me->ss_wait = 0;
}
static void ss_entry(void) {
    Ctx *c = g_ctx;
    Fiber *me = cur;
    u32 entry = me->ss_entry;
    if (ss_trace()) fprintf(stderr, "[ctx] stack fiber %d starts %08x on guest stack %08x\n", me->id, entry, me->ss_top);
    call_indirect(c, entry);
    g_ss_returns++;
    Fiber *cr = me->ss_creator;
    int k = ss_index(me);



    for (int n = 0; n < 8 && c->lr && c->lr != me->ss_lr_in && lookup_function(c->lr); n++) {
        u32 to = c->lr;
        g_ss_exits++;
        if (ss_trace()) fprintf(stderr, "[ctx] stack fiber %d: %08x returned - carries on at its lr %08x\n", me->id, entry, to);
        call_indirect(c, to);
        if (c->lr == to) break;
    }
    if (cr && cr->ss_parked && cr->ss_wait == me) {
        if (ss_trace()) fprintf(stderr, "[ctx] stack fiber %d: %08x returned - fiber %d continues\n", me->id, entry, cr->id);
        if (k >= 0) ss_live[k] = 0;
        me->ss_top = 0;
        ss_unpark(cr);
        g_ss_to = 0;
        switch_to(cr, 0);
        fprintf(stderr, "[ctx] a finished stack fiber was resumed\n"); abort();
    }
    fprintf(stderr, "[ctx] stack fiber %d: the task function %08x (started on guest stack %08x) returned (lr %08x), but the "
            "code that started it has moved on - nothing to return to; stopping\n", me->id, entry, me->ss_top, c->lr);
    abort();
}
void rt_ss_ret(Ctx *c, u32 old) {
    u32 v = c->r[1], d;
    Fiber *b = ss_owner(v, &d);
    if (!b || b == cur || ss_dist(cur, old, v) <= d) return;
    g_ss_switches++;
    if (ss_trace()) fprintf(stderr, "[ctx] return onto guest stack %08x: fiber %d parks (r1 was %08x), fiber %d resumes\n", v, cur->id, old, b->id);
    g_ss_to = c->lr;
    ss_go(b, old);
    g_ss_to = 0;
}



u32 g_ss_boot_sp = 0x816FFFF0u;
static int ss_on_boot_stack(u32 old) { return cur == &main_fiber && old <= g_ss_boot_sp && g_ss_boot_sp - old < SS_WIN; }
int rt_ss_jump(Ctx *c, u32 old, u32 target, u32 lr_in) {
    u32 v = c->r[1], d, dcur = ss_dist(cur, old, v);
    if (dcur == ~0u && v && !ss_on_boot_stack(old) && lookup_function(target)) {
        for (u32 i = 0; i < g_ss_n;) {
            Fiber *f = ssp[i];
            if (f->ss_top == v && f != cur) {
                int k = ss_index(f);
                if (ss_trace()) fprintf(stderr, "[ctx] guest stack %08x started again: parked stack fiber %d dropped\n", v, f->id);
                ss_unpark(f); if (k >= 0) ss_live[k] = 0; g_ss_dropped++;
                continue;
            }
            i++;
        }
        Fiber *f = ss_fiber();
        f->ss_top = v; f->ss_entry = target; f->ss_creator = cur; f->ss_wait = 0; f->ss_parked = 0; f->ss_lr_in = lr_in;
        if (g_ss_starts++ < 3 || ss_trace())
            fprintf(stderr, "[ctx] the game switches guest stacks itself: %08x starts on stack %08x (stack fiber %d, r1 was %08x on fiber %d)\n",
                    target, v, f->id, old, cur->id);
        cur->ss_wait = f;
        g_ss_to = 0;
        ss_go(f, old);
        return 1;
    }
    Fiber *b = ss_owner(v, &d);
    if (!b || b == cur || d >= dcur) return 0;
    g_ss_switches++;
    if (ss_trace()) fprintf(stderr, "[ctx] jump onto guest stack %08x (%08x): fiber %d parks, fiber %d resumes\n", v, target, cur->id, b->id);
    g_ss_to = 0;
    ss_go(b, old);
    return 1;
}

int ctx_stack_fibers(void) { int n = 0; for (int i = 0; i < nssf; i++) n += ss_live[i]; return n + (int)g_ss_n; }
static void ss_forget(void) {
    for (u32 i = 0; i < g_ss_n; i++) ssp[i]->ss_parked = 0;
    g_ss_n = 0;
    for (int i = 0; i < nssf; i++) { ss_live[i] = 0; ssf[i]->ss_parked = 0; ssf[i]->ss_wait = 0; }
    main_fiber.ss_wait = 0;
}

extern unsigned long long g_ctx_cross_fiber_jumps, g_ctx_dsi_ends;
void hle_OSLoadContext(Ctx *c) {
    u32 ctx = c->r[3];
    Binding *b = find(ctx);




    extern int g_ctx_dsi_end_off;
    int dsi_end = b && b->kind == PARK_IRQ && rd32(ctx + O_SRR0) == VEC_DSI_RETURN && !g_ctx_dsi_end_off;
    if (dsi_end) g_ctx_dsi_ends++;
    if (b && !dsi_end && (rd32(ctx + O_SRR0) != b->srr0 || rd32(ctx + 4) != b->sp)) {


        if (g_trace_threads) fprintf(stderr, "[ctx] %08x re-initialized (srr0 %08x->%08x), old fiber %d dropped\n",
                                     ctx, b->srr0, rd32(ctx + O_SRR0), b->f->id);
        b->f = 0; b = 0;
    }
    stat_ctx_load(b == 0);
    if (g_trace_threads) fprintf(stderr, "[ctx] OSLoadContext(%08x) called from %08x, srr0=%08x bound=%d\n",
                                 ctx, c->lr, rd32(ctx + 0x198), b != 0);
    if (gx_fifo_ev) gx_fifo_ev('T', ctx, rd32(ctx + O_SRR0));
    ctx_load_regs(c, ctx);
    wr16(ctx + O_STATE, rd16(ctx + O_STATE) & ~2u);
    g_resumed_ctx = ctx;
    if (b) {
        Fiber *f = b->f; jmp_buf *jb = b->jb;
        if (g_trace_threads) fprintf(stderr, "[ctx] load %08x -> fiber %d (lr=%08x) jb %08x kind %d\n", ctx, f->id, c->lr, (u32)(uintptr_t)jb, b->kind);
        if (f == cur) longjmp(*jb, 1);
        switch_to(f, jb);
    } else {
        Fiber *f = new_fiber();
        c->spr[1023] = rd32(ctx + O_SRR0);
        if (g_trace_threads) fprintf(stderr, "[ctx] load %08x (new thread, entry %08x) -> fiber %d\n",
                                     ctx, c->spr[1023], f->id);
        bind_ctx(ctx, f, 0);
        ctx_unbind(ctx);
        switch_to(f, 0);
    }
    fprintf(stderr, "[ctx] OSLoadContext returned unexpectedly\n");
    abort();
}

void *ctx_current_fiber(void) { return cur; }


unsigned long long g_ctx_cross_fiber_jumps, g_ctx_dsi_ends;
int g_ctx_dsi_end_off;
void ctx_longjmp_home(void *f_, jmp_buf *jb) {
    Fiber *f = f_;
    if (!f || f == cur) longjmp(*jb, 1);
    if (g_ctx_cross_fiber_jumps++ < 3)
        fprintf(stderr, "[ctx] a jump back to a save point on fiber %d from fiber %d: switching fibers first (02 #467)\n", f->id, cur->id);
    switch_to(f, jb);
    abort();
}
void ctx_bind_current(u32 ctx, jmp_buf *jb) { bind_ctx(ctx, cur, jb); }

void ctx_bind_current_at(u32 ctx, jmp_buf *jb, u32 ipc) { if (g_trace_threads > 1) fprintf(stderr, "[ctx] irq park %08x jb %08x r1 %08x\n", ctx, (u32)(uintptr_t)jb, rd32(ctx + 4)); bind_park(ctx, cur, jb, PARK_IRQ, ipc); }




unsigned g_ctx_reboots;
void ctx_reboot(jmp_buf *jb) {
    for (int i = 0; i < nbinds; i++) binds[i].f = 0;
    nbinds = 0;
    memset(sjb, 0, sizeof sjb); sj_next = 0;
    ncoros = 0;
    ss_forget();
    g_resumed_ctx = 0;
    g_ctx_reboots++;
    if (cur == &main_fiber) longjmp(*jb, 1);
    switch_to(&main_fiber, jb);
}




typedef struct { int kind; u32 ctx, pc, r1, lr; int fiber, problem, coro; } Parked;
int ctx_parked(Parked *out, int max) {
    int n = 0;
    Fiber *seen[MAX_BIND + MAX_SJ + 1]; int ns = 0;
    #define SEEN(F) ({ int _s = 0; for (int _k = 0; _k < ns; _k++) _s |= seen[_k] == (F); _s; })
    for (int i = 0; i < nbinds && n < max; i++) {
        Binding *b = &binds[i];
        if (!b->f || !b->jb) continue;



        if (b->kind == PARK_SAVE && (rd32(b->ctx + O_SRR0) != b->srr0 || rd32(b->ctx + 4) != b->sp)) continue;
        if (b->f == cur && b->kind == PARK_IRQ) {
            out[n++] = (Parked){-2, b->ctx, b->ipc, 0, 0, cur->id, 1, cur->coro}; continue;
        }
        u32 c = b->ctx;
        out[n] = (Parked){b->kind, c, b->kind == PARK_SAVE ? rd32(c + O_SRR0) - 4 : b->ipc, rd32(c + O_GPR + 4),
                          rd32(c + O_LR), b->f->id, 0, b->f->coro};
        seen[ns++] = b->f; n++;
    }



    for (int i = 0; i < MAX_SJ; i++) {
        SjBind *j = &sjb[i];
        if (!j->jb || !sj_live(j) || j->f == cur || SEEN(j->f)) continue;
        SjBind *in = j;
        for (int k = 0; k < MAX_SJ; k++) if (sjb[k].jb && sjb[k].f == j->f && sj_live(&sjb[k]) && sjb[k].sp < in->sp) in = &sjb[k];
        if (n < max) { out[n++] = (Parked){3, in->env, in->lr - 4, in->sp, in->lr, in->f->id, 0, in->f->coro}; seen[ns++] = j->f; }
        for (int k = 0; k < MAX_SJ && n < max; k++)
            if (sjb[k].jb && sjb[k].f == j->f && sj_live(&sjb[k]) && &sjb[k] != in)
                out[n++] = (Parked){-1, sjb[k].env, sjb[k].lr - 4, sjb[k].sp, sjb[k].lr, j->f->id, 0, j->f->coro};
    }
    for (int i = 0; i < MAX_SJ && n < max; i++) {
        SjBind *j = &sjb[i];
        if (!j->jb || !sj_live(j)) continue;
        int parked3 = 0; for (int k = 0; k < n; k++) parked3 |= out[k].fiber == j->f->id && (out[k].kind == 3 || out[k].kind == -1) && out[k].ctx == j->env && out[k].r1 == j->sp;
        if (parked3) continue;
        if (j->f == cur || SEEN(j->f)) out[n++] = (Parked){-1, j->env, j->lr - 4, j->sp, j->lr, j->f->id, 0, j->f->coro};
    }
    #undef SEEN
    return n;
}
int ctx_current_fiber_id(void) { return cur ? cur->id : -1; }

void ctx_init(void) {
    main_fiber.id = 0;
#ifdef _WIN32
    main_fiber.fib = ConvertThreadToFiberEx(0, FIBER_FLAG_FLOAT_SWITCH);
#endif
    cur = &main_fiber;
}






int g_rs_ok;
static Fiber *run_f; static jmp_buf *run_jb;
void resume_parked(void) {
    int resume_plan_done(void);
    g_rs_ok = resume_plan_done();
    g_resume = 0;
    switch_to(&main_fiber, 0);
    fprintf(stderr, "[state] a rebuilt thread was woken without its save point\n"); abort();
}
void resume_failed(void) {
    g_rs_ok = 0; g_resume = 0;
    switch_to(&main_fiber, 0);
    fprintf(stderr, "[state] a failed thread rebuild was woken\n"); abort();
}

void resume_irq_park(Ctx *c) {
    (void)c;
    jmp_buf jb; u32 ctx = g_rs.ctx;
    if (setjmp(jb)) { if (ctx) ctx_unbind(ctx); return; }
    if (ctx) bind_park(ctx, cur, &jb, PARK_IRQ, g_rs.ipc);
    else { run_f = cur; run_jb = &jb; }
    resume_parked();
}

int ctx_rebuild_thread(Ctx *c, int coro, u32 fn) {
    Fiber *f = coro ? coro_fiber() : new_fiber();
    c->spr[1023] = fn;
    g_irq_check = 1;
    g_rs_ok = 0;
    switch_to(f, 0);
    return g_rs_ok;
}

void ctx_forget_all(void) {
    for (int i = 0; i < nbinds; i++) binds[i].f = 0;
    nbinds = 0;
    memset(sjb, 0, sizeof sjb); sj_next = 0;
    ncoros = 0;
    ss_forget();
    g_resumed_ctx = 0;
}
int ctx_on_main_fiber(void) { return cur == &main_fiber; }
int ctx_current_is_coro(void) { return cur && cur->coro; }

void ctx_wake_running(void) {
    Fiber *f = run_f; jmp_buf *jb = run_jb; run_f = 0; run_jb = 0;
    if (!f) { fprintf(stderr, "[state] no running thread to continue\n"); abort(); }
    switch_to(f, jb);
    fprintf(stderr, "[state] the loader was woken again\n"); abort();
}

void ctx_sj_rebind(u32 env, u32 sp, u32 lr, void *jb) {
    int k = -1;
    for (int i = 0; i < MAX_SJ && k < 0; i++) if (!sjb[i].jb) k = i;
    if (k < 0) { k = sj_next; sj_next = (sj_next + 1) % MAX_SJ; }
    sjb[k] = (SjBind){env, sp, lr, cur, (jmp_buf *)jb};
}
