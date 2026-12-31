#ifndef _WIN32
#define _GNU_SOURCE
#endif

#include "ppc.h"
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <stdint.h>
#include <stdlib.h>
#include <unistd.h>

extern const u32 g_entry;
extern int g_trace_mmio, g_trace_dvd, g_trace_irq, g_trace_threads;
extern Ctx *g_ctx;
void ctx_init(void); void irq_init(void); void dvd_open(const char *dir);
const u8 *dvd_system_image(u32 *size);

static u32 be32(const u8 *p) { return (u32)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
static u16 be16(const u8 *p) { return (u16)(p[0] << 8 | p[1]); }

extern u32 g_static_end;

static void static_end_add(u32 a, u32 size) { if (a + size > g_static_end) g_static_end = a + size; }
static void load_elf(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) { perror(path); exit(1); }
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    u8 *d = malloc(n);
    if (fread(d, 1, n, f) != (size_t)n) { perror("read"); exit(1); }
    fclose(f);
    if (memcmp(d, "\x7f" "ELF", 4) != 0) {



        u32 bss = be32(d + 0xD8), bsz = be32(d + 0xDC);
        if (bsz) static_end_add(bss, bsz);
        if (bsz) { memset(g_mem + (bss & 0x01FFFFFF), 0, bsz); fprintf(stderr, "[load] %08x..%08x (bss, zeroed first)\n", bss, bss + bsz); }
        for (int i = 0; i < 18; i++) {
            u32 off = be32(d + 4 * i), addr = be32(d + 0x48 + 4 * i), size = be32(d + 0x90 + 4 * i);
            if (!size || !addr) continue;
            memcpy(g_mem + (addr & 0x01FFFFFF), d + off, size); static_end_add(addr, size);
            fprintf(stderr, "[load] %08x..%08x %s\n", addr, addr + size, i < 7 ? "(text)" : "(data)");
        }
        free(d);
        return;
    }
    u32 shoff = be32(d + 0x20); u16 shnum = be16(d + 0x30);
    for (int i = 0; i < shnum; i++) {
        const u8 *s = d + shoff + i * 40;
        u32 type = be32(s + 4), flags = be32(s + 8), addr = be32(s + 12), off = be32(s + 16), size = be32(s + 20);
        if (!(flags & 2) || !size) continue;
        u8 *dst = g_mem + (addr & 0x01FFFFFF);
        if (type == 8) memset(dst, 0, size); else memcpy(dst, d + off, size);
        if (addr >= 0x80000000u && addr < 0x81800000u) static_end_add(addr, size);
        fprintf(stderr, "[load] %08x..%08x %s\n", addr, addr + size, type == 8 ? "(bss)" : "");
    }
    free(d);
}

static void setup_lowmem(void) {

    wr32(0x80000020, 0x0D15EA5E);
    wr32(0x80000024, 1);
    wr32(0x80000028, MEM1_SIZE);
    wr32(0x8000002C, 1);
    wr32(0x80000030, 0);
    wr32(0x80000034, 0x81800000);
    wr32(0x800000EC, 0x81800000);
    wr32(0x800000F0, MEM1_SIZE);
    wr32(0x800000F8, 162000000);
    wr32(0x800000FC, 486000000);
    wr32(0x800030D8, 0);
}

static void setup_disc(void) {
    u32 n;
    const u8 *sys = dvd_system_image(&n);
    for (int i = 0; i < 0x20; i++) wr8(0x80000000u + i, sys[i]);
    u32 fst_off = (u32)sys[0x424] << 24 | sys[0x425] << 16 | sys[0x426] << 8 | sys[0x427];
    u32 fst_size = (u32)sys[0x428] << 24 | sys[0x429] << 16 | sys[0x42A] << 8 | sys[0x42B];
    u32 fst_addr = (0x81800000u - fst_size) & ~31u;
    for (u32 i = 0; i < fst_size; i++) wr8(fst_addr + i, sys[fst_off + i]);
    u32 bi2_addr = (fst_addr - 0x2000) & ~31u;
    for (u32 i = 0; i < 0x2000; i++) wr8(bi2_addr + i, sys[0x440 + i]);
    wr32(0x80000038, fst_addr);
    wr32(0x8000003C, fst_size);
    wr32(0x80000034, bi2_addr);
    wr32(0x800000F4, bi2_addr);
    fprintf(stderr, "[main] FST at %08x (%u bytes), BI2 at %08x\n", fst_addr, fst_size, bi2_addr);
}

#include <signal.h>
void stats_print(void);
void render_init(void);
void audio_close(void);
static void on_term(int sig) { (void)sig; void rr_close(void); rr_close(); stats_print(); audio_close();
    { void clip_movies_at_exit(void) __attribute__((weak)); if (clip_movies_at_exit) clip_movies_at_exit(); }
    { void hwcov_dump(void); hwcov_dump(); }
    { void snd_probe_dump(void), snd_zelda_probe_dump(void), smix_report(void);
      snd_probe_dump(); snd_zelda_probe_dump(); smix_report(); }
    fflush(stderr); _exit(0); }




static volatile int in_crash;
static void crash_report(const char *what, unsigned long long code, unsigned long long pc, unsigned long long base) {
    if (in_crash++) _exit(3);
    extern Ctx *g_ctx;
    fprintf(stderr, "\n[crash] %s (code %llx) at host %llx base %llx", what, code, pc, base);
    if (g_ctx) fprintf(stderr, " | guest lr %08x r1 %08x r3 %08x", g_ctx->lr, g_ctx->r[1], g_ctx->r[3]);
    fprintf(stderr, "\n");
    { void cheats_crash_note(void); cheats_crash_note(); }
    { void poolfull_crash_note(void); poolfull_crash_note(); }
    { void interp_ring_crash(void); interp_ring_crash(); }
    void rr_close(void); rr_close();
    stats_print(); fflush(stderr);
    _exit(3);
}
#ifdef _WIN32
#include <windows.h>
static LONG WINAPI on_crash(EXCEPTION_POINTERS *e) {
    const char *what = e->ExceptionRecord->ExceptionCode == EXCEPTION_ACCESS_VIOLATION ? "access violation" :
                       e->ExceptionRecord->ExceptionCode == EXCEPTION_STACK_OVERFLOW ? "stack overflow" :
                       e->ExceptionRecord->ExceptionCode == EXCEPTION_ILLEGAL_INSTRUCTION ? "illegal instruction" : "exception";
    crash_report(what, e->ExceptionRecord->ExceptionCode, (unsigned long long)(uintptr_t)e->ExceptionRecord->ExceptionAddress,
                 (unsigned long long)(uintptr_t)GetModuleHandleA(0));
    return EXCEPTION_EXECUTE_HANDLER;
}
static void on_abort(int sig) { (void)sig; crash_report("abort", 0, 0, (unsigned long long)(uintptr_t)GetModuleHandleA(0)); }
#include "stackguard.h"
static void install_crash_handlers(void) { rt_stack_reserve(); SetUnhandledExceptionFilter(on_crash); signal(SIGABRT, on_abort); }
#else
#include <ucontext.h>
#include "stackguard.h"
static void on_crash(int sig, siginfo_t *si, void *uc_) {
    extern char __executable_start;
    unsigned long long pc = 0;
#if defined(__x86_64__)
    pc = (unsigned long long)((ucontext_t *)uc_)->uc_mcontext.gregs[REG_RIP];
#endif
    crash_report(sig == SIGSEGV ? "segmentation fault" : sig == SIGBUS ? "bus error" : sig == SIGILL ? "illegal instruction" :
                 sig == SIGFPE ? "arithmetic exception" : "abort", (unsigned long long)(uintptr_t)si->si_addr, pc,
                 (unsigned long long)(uintptr_t)&__executable_start);
}
static void install_crash_handlers(void) {
    if (getenv("NO_CRASH_HANDLER") || getenv("ASAN_OPTIONS")) return;
    rt_stack_reserve();
    struct sigaction sa; memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = on_crash; sa.sa_flags = SA_SIGINFO | SA_RESETHAND | SA_ONSTACK;
    sigaction(SIGSEGV, &sa, 0); sigaction(SIGBUS, &sa, 0); sigaction(SIGILL, &sa, 0); sigaction(SIGFPE, &sa, 0);
    sigaction(SIGABRT, &sa, 0);
}
#endif

#include <pthread.h>
#if !defined(_WIN32)





#include <semaphore.h>
static sem_t term_sem; static volatile sig_atomic_t term_sig;
static void on_term_signal(int sig) { if (!term_sig) { term_sig = sig; sem_post(&term_sem); } }
static void *term_thread(void *arg) { (void)arg; while (sem_wait(&term_sem) != 0) ; on_term(term_sig); return 0; }
#endif
static void *run_timer(void *arg) {
    int secs = (int)(intptr_t)arg;
    for (int i = 0; i < secs * 10; i++) { struct timespec ts = {0, 100000000}; nanosleep(&ts, 0); }
    fprintf(stderr, "[main] RUN_SECONDS=%d reached\n", secs);
    { void interp_ring_crash(void); interp_ring_crash(); void n64fix_status(void); n64fix_status(); }
    { void bench_timeout(void); bench_timeout(); }
    on_term(0);
    return 0;
}







#include <setjmp.h>
static jmp_buf reboot_jb;
static int reboot_armed;
unsigned g_reboots;









u32 g_exec_target;





int dvd_read_host(u32 off, u32 len, u8 *buf);
void dvd_read(u32 off, u32 len, u32 dst);


static u32 load_dol_at(u32 off, u32 *total_out) {
    u8 h[0x100];
    if (!dvd_read_host(off, sizeof h, h)) return 0;
    #define BE(o) ((u32)h[o] << 24 | (u32)h[(o) + 1] << 16 | (u32)h[(o) + 2] << 8 | h[(o) + 3])
    u32 entry = BE(0xE0), bss = BE(0xD8), bss_len = BE(0xDC);
    if ((entry & 0xFE000000u) != 0x80000000u) return 0;
    for (int k = 0; k < 18; k++) {
        u32 addr = BE(0x48 + 4 * k), len = BE(0x90 + 4 * k);
        if (len && (addr & 0xFE000000u) != 0x80000000u) return 0;
    }
    if (bss_len && bss_len < 0x01800000u) for (u32 a = 0; a < bss_len; a++) wr8(bss + a, 0);
    u32 total = 0;
    for (int k = 0; k < 18; k++) {
        u32 fo = BE(4 * k), addr = BE(0x48 + 4 * k), len = BE(0x90 + 4 * k);
        if (len) { dvd_read(off + fo, len, addr); total += len; }
    }
    #undef BE
    *total_out = total;
    return entry;
}
static u32 exec_load_dol(void) {
    u32 pp = rd32(0x800030F0u);
    if (pp < 0x80000000u || pp >= 0x81800000u || rd32(pp) != 1) return 0;
    u32 ap = rd32(pp + 24);
    if (ap < 0x80000000u || ap >= 0x81800000u) return 0;
    u32 blk = ap + rd32(ap + 8), argc = rd32(blk);
    if (blk < 0x80000000u || blk >= 0x81800000u || argc < 1 || argc > 64) return 0;
    char num[16]; u32 sa = ap + rd32(blk + 4), i;
    for (i = 0; i < sizeof num - 1 && rd8(sa + i) >= '0' && rd8(sa + i) <= '9'; i++) num[i] = (char)rd8(sa + i);
    num[i] = 0;
    if (!i || rd8(sa + i) != 0) return 0;
    u32 off = (u32)strtoul(num, 0, 10), total = 0;
    u32 entry = load_dol_at(off, &total);
    if (!entry) return 0;






    u32 nb = rd32(0x800000F4u), dropped = 0;
    if (nb >= 0x80000000u && nb < 0x81800000u && rd32(nb + 8)) {
        u32 nblk = nb + rd32(nb + 8), nargc = rd32(nblk);
        if (nblk >= 0x80000000u && nblk < 0x81800000u && nargc >= 1 && nargc <= 64) {
            u32 s0 = nb + rd32(nblk + 4), k = 0;
            while (k < 15 && num[k] && rd8(s0 + k) == (u8)num[k]) k++;
            if (!num[k] && rd8(s0 + k) == 0) {
                for (u32 j = 1; j < nargc; j++) wr32(nblk + 4 * j, rd32(nblk + 4 * (j + 1)));
                wr32(nblk, nargc - 1);
                dropped = 1;
            }
        }
    }
    { void rt_code_changed(void); rt_code_changed(); }
    fprintf(stderr, "[main] OSExec: loaded the program at disc offset %u (%u bytes, %u argument(s)%s), entry %08x\n", off, total,
            argc - dropped, dropped ? " - the loader's own argument dropped" : "", entry);
    return entry;
}


static int holds_disc_loader(u32 a) {
    u32 n = 0;
    const u8 *sys = dvd_system_image(&n);
    if (!sys || n < 0x2460 + 64) return 1;
    u32 size = (u32)sys[0x2454] << 24 | sys[0x2455] << 16 | sys[0x2456] << 8 | sys[0x2457];
    u32 tr = 0x2460 + size, t0 = tr + 0x100 <= n ? (u32)sys[tr] << 24 | sys[tr + 1] << 16 | sys[tr + 2] << 8 | sys[tr + 3] : 0;


    u32 offs[4] = {tr, t0 >= 0x100 && t0 < 0x1000 ? tr + t0 : tr, 0x2460, 0x2440};
    for (int k = 0; k < 4; k++) {
        u32 off = offs[k], i, m = 256;
        if (off + m > n) continue;
        for (i = 0; i < m && rd8(a + i) == sys[off + i]; i++) {}
        if (i == m) return 1;
    }
    return 0;
}






extern u32 g_last_tgc_off, g_last_tgc_size;
u32 dvd_file_offset(const char *name, u32 *size);
static int holds_tgc_loader(u32 a) {
    u32 sz = 0, off = dvd_file_offset("execD.img", &sz);
    u8 b[256];
    if (!off || sz < sizeof b || !dvd_read_host(off, sizeof b, b)) return 0;
    for (u32 i = 0; i < sizeof b; i++) if (rd8(a + i) != b[i]) return 0;
    return 1;
}
static u32 exec_load_tgc(void) {
    u32 to = g_last_tgc_off;
    u8 t[0x40], h[0x100];
    if (!to || !dvd_read_host(to, sizeof t, t)) return 0;
    #define BT(o) ((u32)t[o] << 24 | (u32)t[(o) + 1] << 16 | (u32)t[(o) + 2] << 8 | t[(o) + 3])
    if (BT(0) != 0xAE0F38A2u) return 0;
    u32 dol = BT(0x1C), dlen = BT(0x20);
    #undef BT
    if (!dol || dol >= g_last_tgc_size || dlen < 0x100 || !dvd_read_host(to + dol, sizeof h, h)) return 0;
    #define BE(o) ((u32)h[o] << 24 | (u32)h[(o) + 1] << 16 | (u32)h[(o) + 2] << 8 | h[(o) + 3])
    u32 entry = BE(0xE0), bss = BE(0xD8), bss_len = BE(0xDC), total = 0;
    if ((entry & 0xFE000000u) != 0x80000000u) return 0;
    for (int k = 0; k < 18; k++) {
        u32 fo = BE(4 * k), addr = BE(0x48 + 4 * k), len = BE(0x90 + 4 * k);
        if (len && ((addr & 0xFE000000u) != 0x80000000u || fo + len > dlen)) return 0;
    }
    if (bss_len && bss_len < 0x01800000u) for (u32 a = 0; a < bss_len; a++) wr8(bss + a, 0);
    for (int k = 0; k < 18; k++) {
        u32 fo = BE(4 * k), addr = BE(0x48 + 4 * k), len = BE(0x90 + 4 * k);
        if (len) { dvd_read(to + dol + fo, len, addr); total += len; }
    }
    #undef BE
    { void rt_code_changed(void); rt_code_changed(); }
    fprintf(stderr, "[main] TGCExec: loaded the program inside the .tgc at disc offset %u (%u bytes), entry %08x\n", to, total, entry);
    return entry;
}






static u32 boot_dol_load(void) {
    u32 off = rd32(0x800030ECu), n = 0;
    const u8 *sys = dvd_system_image(&n);
    if (!off || !sys || n < 0x428) return 0;
    u32 main_off = (u32)sys[0x420] << 24 | sys[0x421] << 16 | sys[0x422] << 8 | sys[0x423];
    if (off == main_off) return 0;
    u32 total = 0, entry = load_dol_at(off, &total);
    if (!entry) { fprintf(stderr, "[main] OSSetBootDol: no DOL at disc offset %u - restarting the main program\n", off); return 0; }
    { void rt_code_changed(void); rt_code_changed(); }
    fprintf(stderr, "[main] restart into another program (OSSetBootDol): the DOL at disc offset %u (%u bytes), entry %08x\n", off, total, entry);
    return entry;
}
unsigned g_execs;
void hle_OSRebootRun(Ctx *c) {
    u32 t = c->r[3], t0 = t, code = rd32(0x817FFFFCu), lo = rd32(0x812FDFF0u), hi = rd32(0x812FDFECu);



    int exec = 0;
    if (t == 0x81300000u && reboot_armed && holds_disc_loader(t)) {
        u32 e = exec_load_dol();
        if (!e) e = boot_dol_load();
        t = e ? e : g_entry; exec = !!e;
    } else if (t == 0x81300000u && reboot_armed && holds_tgc_loader(t)) {
        u32 e = exec_load_tgc();
        if (e) { t = e; exec = 2; }
    }
    int restart = !exec && (t == g_entry || !t || t == 0x81300000u);

    if (exec == 1 && t == g_entry) restart = 1;
    if (restart)
        fprintf(stderr, "[main] the game restarts itself (OSResetSystem: reboot to %08x, reset code %08x, save region %08x-%08x, from %08x)\n",
                t0, code, lo, hi, c->lr);
    else
        fprintf(stderr, "[main] the game starts another program at %08x (%s; save region %08x-%08x)\n", t,
                lookup_function(t) ? "translated" : "no translation - the interpreter runs it", lo, hi);
    if (!reboot_armed) { fprintf(stderr, "[main] restart before the entry point: ignored\n"); return; }
    { void gx_pe_flush(void); gx_pe_flush(); }
    g_exec_target = restart ? 0 : t;
    void ctx_reboot(jmp_buf *jb); ctx_reboot(&reboot_jb);
}


static void state_reboot_main(void) { void ctx_reboot(jmp_buf *jb); ctx_reboot(&reboot_jb); }
extern void (*g_state_reboot)(void);

#if !defined(_WIN32)
#include <mcheck.h>
#endif
int main(int argc, char **argv) {
    { void rr_init(void); rr_init(); }
#if !defined(_WIN32)
    if (getenv("MALLOC_TRACE")) mtrace();
#endif
#if !defined(_WIN32)
    { pthread_t t; sem_init(&term_sem, 0, 0); pthread_create(&t, 0, term_thread, 0);
      signal(SIGTERM, on_term_signal); signal(SIGINT, on_term_signal); }
#else
    signal(SIGTERM, on_term);
    signal(SIGINT, on_term);
#endif
    install_crash_handlers();
    { extern const char g_engine_version[]; fprintf(stderr, "[sys] engine: %s\n", g_engine_version); }
    { void fma_init(void); fma_init(); }
    { void fptrap_init(void); fptrap_init(); }
#ifdef _WIN32
    setvbuf(stderr, 0, _IONBF, 0);
#else
    setvbuf(stderr, 0, _IOLBF, 4096);
#endif
    if (getenv("RUN_SECONDS")) { pthread_t t; pthread_create(&t, 0, run_timer, (void *)(intptr_t)atoi(getenv("RUN_SECONDS"))); }
    if (argc < 3) { fprintf(stderr, "usage: %s Nightfire.elf vdisc_dir [disc_root]\n", argv[0]); return 1; }
    if (getenv("NOTRACE")) g_trace_mmio = 0;
    if (getenv("TRACE_MMIO_ALL")) g_trace_mmio = 2;
    if (getenv("NODVDTRACE")) g_trace_dvd = 0;
    if (getenv("TRACE_IRQ")) g_trace_irq = 1;
    if (getenv("TRACE_THREADS")) g_trace_threads = atoi(getenv("TRACE_THREADS")) > 1 ? 2 : 1;
    g_mem = calloc(1, 0x02000000);
    load_elf(argv[1]);
    setup_lowmem();
    {
        void dvd_set_root(const char *r);
        char rt[1024] = "", p[1100];
        if (argc > 3) snprintf(rt, sizeof rt, "%s", argv[3]);
        else {
            snprintf(p, sizeof p, "%s/root.txt", argv[2]);
            FILE *rf = fopen(p, "r");
            if (rf) { if (fgets(rt, sizeof rt, rf)) rt[strcspn(rt, "\r\n")] = 0; fclose(rf); }
            if (!rt[0]) {
                snprintf(rt, sizeof rt, "%s", argv[1]);
                char *sl = strrchr(rt, '/'), *bs = strrchr(rt, '\\');
                if (bs > sl) sl = bs;
                if (sl) *sl = 0; else snprintf(rt, sizeof rt, ".");
            }
        }
        dvd_set_root(rt);
    }
    dvd_open(argv[2]);
    { void exi_set_default_dir(const char *); exi_set_default_dir(argv[2]); }
    { void state_set_default_dir(const char *); state_set_default_dir(argv[2]); g_state_reboot = state_reboot_main; }
    setup_disc();



    { int cheats_at_boot(void); if (cheats_at_boot()) { void cheats_field(void); cheats_field(); } }
    ctx_init();
    irq_init();
#if defined(_WIN32) || defined(USE_SDL)
    if (!getenv("NOWINDOW")) {
        int platform_init(void); void platform_poll(void);
        extern void (*g_platform_poll)(void);
        int pr = platform_init();
        if (pr == 0) g_platform_poll = platform_poll;
        else if (pr == -2) { fprintf(stderr, "[main] no usable graphics driver; stopping\n"); exit(4); }
        else fprintf(stderr, "[main] no window; running headless\n");
    }
#endif
    { void prof_init(void); prof_init(); }
    render_init();
    static Ctx ctx;
    Ctx *c = &ctx;
    g_ctx = c;
    c->msr = 0x00002032;
    c->spr[920] = 0xE0000000;
    GuestFn entry = lookup_function(g_entry);
    if (setjmp(reboot_jb)) {
        { extern void *g_state_pending; void state_restore(Ctx *c); if (g_state_pending) state_restore(c); }
        u32 xt = g_exec_target;
        if (xt) g_execs++; else g_reboots++;
        if (!xt) {
            load_elf(argv[1]);
            setup_lowmem();
            setup_disc();
        }
        memset(c, 0, sizeof *c);
        g_ctx = c;
        c->msr = 0x00002032;
        c->spr[920] = 0xE0000000;
        { void irq_reboot(void); irq_reboot(); }
        if (xt) {
            { void mmu_set_sdr1(u32 v); mmu_set_sdr1(0); }
            fprintf(stderr, "[main] program %u: entering %08x\n", g_execs, xt);
            c->r[1] = 0x816FFFF0u;
            reboot_armed = 1;
            GuestFn xf = lookup_function(xt);
            if (xf) xf(c); else { void interp_call(Ctx *c, u32 pc); interp_call(c, xt); }
            fprintf(stderr, "[main] entry point returned\n");
            return 0;
        }
        fprintf(stderr, "[main] restart %u: entering %08x again\n", g_reboots, g_entry);
    } else
        fprintf(stderr, "[main] entering %08x\n", g_entry);
    reboot_armed = 1;


    if (!c->r[1]) c->r[1] = 0x816FFFF0u;
    entry(c);
    fprintf(stderr, "[main] entry point returned\n");
    return 0;
}
