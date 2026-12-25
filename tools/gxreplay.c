#include <time.h>






#include "ppc.h"
#include <stdio.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>

u8 *g_mem;
u8 g_lockedcache[0x4000];
static u32 regs[0x10000 / 4];
u32 *hw_regs(void) { return regs; }
extern u32 g_bp[256];
static int pe_raised; static u32 pe_seen_4f;
static u32 cp_irq_line;
static unsigned long long pe_ram_hash;
void pi_raise(u32 b) {
    if (b == 0x400 && !pe_raised++) {
        pe_seen_4f = g_bp[0x4F] & 0xFFFFFF;
        unsigned long long h = 1469598103934665603ull;
        for (u32 i = 0; i < 0x01800000u; i += 8) { unsigned long long v; memcpy(&v, g_mem + i, 8); h = (h ^ v) * 1099511628211ull; }
        pe_ram_hash = h;
    }
    if (b == 0x800) cp_irq_line = 1;
}
void pi_clear(u32 b) { if (b == 0x800) cp_irq_line = 0; }
u32 mmio_read(u32 a, int s) { (void)a; (void)s; return 0; }


unsigned long long g_gx_fifo_bytes; void gx_pipe_write_c(u32 val, int size);
void mmio_write(u32 a, u32 v, int s) { if ((a & 0xFFFFF000u) == 0xCC008000u) { g_gx_fifo_bytes += s; gx_pipe_write_c(v, s); } }
void mem_fault(u32 a, int s, int w) { (void)a; (void)s; (void)w; }
void capture_bytes(const u8 *p, u32 n) { (void)p; (void)n; }
void capture_frame_boundary(void) {}
void stats_print(void) {}
unsigned g_vi_fields;
const char g_engine_version[] = "gxreplay";
void host_stall_begin(void) {} void host_stall_end(void) {}
void host_clock_hold_gpu(int on) { (void)on; }
Ctx *g_ctx;
void bench_frame(void) {}
volatile unsigned long long g_idle_samples, g_all_samples; volatile int g_in_render;
volatile int g_prof_slot[3]; __thread volatile int *g_prof_phase_p = &g_prof_slot[0]; void prof_frame(void) {} void prof_register_gx_thread(void) {} unsigned long long g_audio_underruns; int hostaudio_save_recent(const char *p, double s) { (void)p; (void)s; return 0; } unsigned g_pcclip_underruns, g_pcclip_gap_ms;
void rr_gx(unsigned v, int s) { (void)v; (void)s; }
u64 g_rr_gx_sum;
void rr_efb_peek(u32 *v) { (void)v; }
volatile int g_irq_check; int rr_pe_mode(void) { return 0; } int rr_bp_mode(void) { return 0; } void rr_pe(int n) { (void)n; }
void irq_idle_wake(void) {}
int g_mmu_on; u8 *mmu_ptr(u32 ea, int size, int write) { (void)ea; (void)size; (void)write; return 0; }
int vi_picture_lines(int *il) { *il = 0; return 0; }
volatile u32 g_vi_fbs[8]; volatile int g_vi_nfbs;
int g_rr_mode; void rr_efb_copy(int w, u32 d, u32 r, u32 rb, u32 st) { (void)w; (void)d; (void)r; (void)rb; (void)st; }
extern u32 g_cp[256], g_bp[256], g_xf[0x1100];
void render_init(void); void render_load_state(const void *); void render_dump_now(const char *);
long pad_anchor_field(const char *n) { (void)n; return -1; }
void render_stats(void); void gx_replay(const u8 *, u32); void gx_stats(void);

void gx_pipe_write(u32 val, int size); extern int g_cp_ctrl_written; void gx_gather_reset(void);
void render_bp_write_for_test(u32 v);
void gx_test_bp(u32 v);



static int st_mode, rec_c; static unsigned long long st_writes, st_mmio;
void gx_pipe_write_c(u32 val, int size);
static void PW(u32 v, int s) { st_writes++; if (rec_c) gx_pipe_write_c(v, s); else if (st_mode >= 2) gx_st(0xCC008000u, v, s); else gx_pipe_write(v, s); }
static void POKED(void) { void gx_direct_invalidate(void); if (st_mode >= 2) gx_direct_invalidate(); }
static int selftest(void) {
    int fails = 0;
    setenv("GX_THREAD", "0", 1);
    g_mem = calloc(1, 0x02000000);
    render_init();

    g_cp_ctrl_written = 1; regs[0] = 0;
    regs[0x300C / 4] = 0; regs[0x3010 / 4] = 0x04000000; regs[0x3014 / 4] = 0x00100000;
    for (u32 i = 0; i < 8; i++) gx_pipe_write(0x3F800000u + i, 4);
    int ok = 1;
    for (u32 i = 0; i < 8; i++) ok &= rd32(0x80100000u + 4 * i) == 0x3F800000u + i;
    ok &= (regs[0x3014 / 4] & 0x03FFFFFF) == 0x00100020;
    printf("selftest fifo: %s (redirected pipe -> RAM, write pointer %08x)\n", ok ? "PASS" : "FAIL", regs[0x3014 / 4]);
    fails += !ok;



    {
        regs[0x3014 / 4] = 0x00300000;
        for (u32 i = 0; i < 9; i++) gx_pipe_write(0xEE, 1);
        gx_gather_reset();
        regs[0x3014 / 4] = 0x00310000;
        for (u32 i = 0; i < 16; i++) gx_pipe_write(0x40000000u + i, 4);
        int rok = 1;
        for (u32 i = 0; i < 16; i++) rok &= rd32(0x80310000u + 4 * i) == 0x40000000u + i;
        rok &= (regs[0x3014 / 4] & 0x03FFFFFF) == 0x00310040;
        printf("selftest gather redirect: %s (first word %08x, write pointer %08x)\n", rok ? "PASS" : "FAIL",
               rd32(0x80310000u), regs[0x3014 / 4]);
        fails += !rok;
    }


    {
        void gx_cp_kick(void);
        #define CPPUT(off, v) (regs[(off) / 4] = ((v) & 0xFFFF) << 16 | (((v) >> 16) & 0xFFFF))
        #define CPGET(off) ((regs[(off) / 4] & 0xFFFF) << 16 | regs[(off) / 4] >> 16)
        int fok = 1; char why[160] = "";

        regs[0] = 0;
        regs[0x300C / 4] = 0x00200000; regs[0x3010 / 4] = 0x00200FFC; regs[0x3014 / 4] = 0x00200000;
        for (u32 i = 0; i < 9; i++) gx_pipe_write(0xA0000000u | i, 4);
        if ((regs[0x3014 / 4] & 0x03FFFFFF) != 0x00200020 || rd32(0x8020001Cu) != 0xA0000007u || rd32(0x80200020u) != 0)
            { fok = 0; snprintf(why, sizeof why, "burst: wptr %08x", regs[0x3014 / 4]); }
        for (u32 i = 9; i < 16; i++) gx_pipe_write(0xA0000000u | i, 4);
        if ((regs[0x3014 / 4] & 0x03FFFFFF) != 0x00200040 || rd32(0x8020003Cu) != 0xA000000Fu) { fok = 0; snprintf(why, sizeof why, "burst 2"); }

        regs[0x3014 / 4] = 0x00200FE0;
        for (u32 i = 0; i < 16; i++) gx_pipe_write(0xB0000000u | i, 4);
        if (rd32(0x80200FFCu) != 0xB0000007u || rd32(0x80200000u) != 0xB0000008u || (regs[0x3014 / 4] & 0x03FFFFFF) != 0x00200020)
            { fok = 0; snprintf(why, sizeof why, "wrap: last %08x first %08x wptr %08x", rd32(0x80200FFCu), rd32(0x80200000u), regs[0x3014 / 4]); }

        memset(g_mem + 0x00300000, 0, 64);
        g_mem[0x00300000] = 0x61; g_mem[0x00300001] = 0x4F; g_mem[0x00300002] = 0x12; g_mem[0x00300003] = 0x34; g_mem[0x00300004] = 0x56;
        CPPUT(0x20, 0x00300000); CPPUT(0x24, 0x00300FFC); CPPUT(0x38, 0x00300000); CPPUT(0x34, 0x00300020);
        regs[0] = 0x01; gx_cp_kick();
        if ((g_bp[0x4F] & 0xFFFFFF) != 0x123456 || CPGET(0x38) != 0x00300020)
            { fok = 0; snprintf(why, sizeof why, "multi-buffer: BP 4F %06x read %08x", g_bp[0x4F] & 0xFFFFFF, CPGET(0x38)); }

        memset(g_mem + 0x00300FE0, 0, 32); memset(g_mem + 0x00300000, 0, 32);
        g_mem[0x00300FFE] = 0x61; g_mem[0x00300FFF] = 0x4F; g_mem[0x00300000] = 0x65; g_mem[0x00300001] = 0x43; g_mem[0x00300002] = 0x21;
        CPPUT(0x38, 0x00300FE0); CPPUT(0x34, 0x00300020);
        regs[0] = 0x00; regs[0] = 0x01; gx_cp_kick();
        if ((g_bp[0x4F] & 0xFFFFFF) != 0x654321) { fok = 0; snprintf(why, sizeof why, "multi-buffer wrap: BP 4F %06x", g_bp[0x4F] & 0xFFFFFF); }

        regs[0x300C / 4] = 0x00400000; regs[0x3010 / 4] = 0x00400FFC; regs[0x3014 / 4] = 0x00400000;
        CPPUT(0x20, 0x00400000); CPPUT(0x24, 0x00400FFC); CPPUT(0x38, 0x00400000); CPPUT(0x34, 0x00400000);
        regs[0] = 0x10;
        gx_pipe_write(0x61, 1); gx_pipe_write(0x4F112233u, 4);
        for (int i = 0; i < 27; i++) gx_pipe_write(0, 1);
        u32 before = g_bp[0x4F] & 0xFFFFFF;
        regs[0] = 0x11; gx_cp_kick();
        if (before == 0x112233 || (g_bp[0x4F] & 0xFFFFFF) != 0x112233)
            { fok = 0; snprintf(why, sizeof why, "read-disabled: before %06x after %06x", before, g_bp[0x4F] & 0xFFFFFF); }


        gx_pipe_write(0x61, 1); gx_pipe_write(0x4F445566u, 4);
        for (int i = 0; i < 27; i++) gx_pipe_write(0, 1);
        u32 imm = g_bp[0x4F] & 0xFFFFFF, wq = regs[0x3014 / 4] & 0x03FFFFFF;
        g_bp[0x4F] = 0; gx_cp_kick();
        if (imm != 0x445566 || CPGET(0x38) != wq || CPGET(0x34) != wq || (g_bp[0x4F] & 0xFFFFFF))
            { fok = 0; snprintf(why, sizeof why, "immediate: BP %06x read %08x write %08x wptr %08x, re-run %06x", imm, CPGET(0x38), CPGET(0x34), wq, g_bp[0x4F] & 0xFFFFFF); }


        {   int gx_cp_bp_status(void);
            regs[0x300C / 4] = 0x00500000; regs[0x3010 / 4] = 0x00500FFC; regs[0x3014 / 4] = 0x00500000;
            CPPUT(0x20, 0x00500000); CPPUT(0x24, 0x00500FFC); CPPUT(0x38, 0x00500000); CPPUT(0x34, 0x00500000);
            regs[0] = 0x11; gx_cp_kick();
            for (int i = 0; i < 32; i++) gx_pipe_write(0, 1);
            CPPUT(0x3C, 0x00500040); regs[0] = 0x33; gx_cp_kick();
            int early = gx_cp_bp_status();
            for (int i = 0; i < 32; i++) gx_pipe_write(0, 1);


            int gx_bp_async(void); void gx_pe_deliver(int n);
            int told_early = gx_bp_async() && (gx_cp_bp_status() || cp_irq_line);

            u32 gx_cp_status_busy_word(u32 lo); u32 bw0 = gx_cp_status_busy_word(0x1234);
            gx_pe_deliver(-1);
            int hit = gx_cp_bp_status(), irq = cp_irq_line;
            u32 bw1 = gx_cp_status_busy_word(0x1234);
            if ((bw1 & 0x1Cu << 16) != 0x10u << 16 || (bw1 & 0xFFFF) != 0x1234 || (gx_bp_async() && (bw0 & 0x10u << 16)))
                { fok = 0; snprintf(why, sizeof why, "busy status answer at the breakpoint: %08x before it was told, %08x after (want bit 4 only after, idle bits clear)", bw0, bw1); }
            g_bp[0x4F] = 0;
            gx_pipe_write(0x61, 1); gx_pipe_write(0x4F778899u, 4);
            for (int i = 0; i < 27; i++) gx_pipe_write(0, 1);
            u32 held = g_bp[0x4F] & 0xFFFFFF;
            regs[0] = 0x11; gx_cp_kick();
            u32 ran = g_bp[0x4F] & 0xFFFFFF;
            if (early || told_early || !hit || !irq || held || ran != 0x778899 || cp_irq_line || gx_cp_bp_status())
                { fok = 0; snprintf(why, sizeof why, "breakpoint: early %d told before the check %d hit %d irq %d held %06x ran %06x irq after %d", early, told_early, hit, irq, held, ran, cp_irq_line); }
        }

        {   int gx_cp_nowait_setting(const char *e);
            int d = gx_cp_nowait_setting(NULL), em = gx_cp_nowait_setting(""), z = gx_cp_nowait_setting("0"), o = gx_cp_nowait_setting("1"), n = gx_cp_nowait_setting("-1");
            if (!d || !em || z || !o || n) { fok = 0; snprintf(why, sizeof why, "CP_STATUS_NOWAIT: unset %d empty %d \"0\" %d \"1\" %d \"-1\" %d (want 1 1 0 1 0)", d, em, z, o, n); }
        }


        {   int gx_cp_bp_status(void), gx_bp_async(void); void gx_pe_deliver(int n);
            if (gx_bp_async()) {
                regs[0x300C / 4] = 0x00500000; regs[0x3010 / 4] = 0x00500FFC; regs[0x3014 / 4] = 0x00500000;
                CPPUT(0x20, 0x00500000); CPPUT(0x24, 0x00500FFC); CPPUT(0x38, 0x00500000); CPPUT(0x34, 0x00500000);
                regs[0] = 0x11; gx_cp_kick();
                CPPUT(0x3C, 0x00500020); regs[0] = 0x33; gx_cp_kick();
                for (int i = 0; i < 32; i++) gx_pipe_write(0, 1);
                regs[0] = 0x11; gx_cp_kick();
                gx_pe_deliver(-1);
                int told = gx_cp_bp_status(), line = cp_irq_line;
                if (told || line) { fok = 0; snprintf(why, sizeof why, "breakpoint off before its event: told %d irq %d (want neither)", told, line); }
            }
        }


        {   int gx_cp_bp_status(void), gx_bp_async(void), gx_cp_idle(void); void gx_pe_deliver(int n);
            if (gx_bp_async()) {
                regs[0x300C / 4] = 0x00500000; regs[0x3010 / 4] = 0x00500FFC; regs[0x3014 / 4] = 0x00500000;
                CPPUT(0x20, 0x00500000); CPPUT(0x24, 0x00500FFC); CPPUT(0x38, 0x00500000); CPPUT(0x34, 0x00500000);
                regs[0] = 0x11; gx_cp_kick();
                CPPUT(0x3C, 0x00500020); regs[0] = 0x33; gx_cp_kick();
                for (int i = 0; i < 32; i++) gx_pipe_write(0, 1);
                gx_pipe_write(0x61, 1); gx_pipe_write(0x4F112233u, 4);
                for (int i = 0; i < 27; i++) gx_pipe_write(0, 1);
                int told = gx_cp_bp_status(), idle = gx_cp_idle();
                gx_pe_deliver(-1);
                int told2 = gx_cp_bp_status(), idle2 = gx_cp_idle();
                regs[0] = 0x11; gx_cp_kick();
                if (told || idle || !told2 || idle2 || !gx_cp_idle())
                    { fok = 0; snprintf(why, sizeof why, "commands behind an untold breakpoint: told %d idle %d, after the check told %d idle %d, off idle %d (want 0 0, 1 0, 1)", told, idle, told2, idle2, gx_cp_idle()); }
            }
        }



        if (fok) {
            int gx_cp_bp_status(void), gx_cp_fifo_status(void);
            regs[0x300C / 4] = 0x00600000; regs[0x3010 / 4] = 0x00600FFC; regs[0x3014 / 4] = 0x00600000;
            CPPUT(0x20, 0x00600000); CPPUT(0x24, 0x00600FFC); CPPUT(0x38, 0x00600000); CPPUT(0x34, 0x00600000);
            CPPUT(0x28, 0x00000200); CPPUT(0x2C, 0x00000040);
            regs[0] = 0x15; gx_cp_kick();
            for (int i = 0; i < 32; i++) gx_pipe_write(0, 1);
            CPPUT(0x3C, 0x00600040); regs[0] = 0x17; gx_cp_kick();
            for (int i = 0; i < 32; i++) gx_pipe_write(0, 1);
            { void gx_pe_deliver(int n); gx_pe_deliver(-1); }
            int hit = gx_cp_bp_status(), irq0 = cp_irq_line;
            g_bp[0x4F] = 0;
            gx_pipe_write(0x61, 1); gx_pipe_write(0x4FAABBCCu, 4);
            for (int i = 0; i < 0x90; i++) gx_pipe_write(0, 4);
            int ovf = gx_cp_fifo_status() & 1, irq1 = cp_irq_line; u32 held = g_bp[0x4F] & 0xFFFFFF;
            regs[0] = 0x1B; gx_cp_kick();
            int irq2 = cp_irq_line;
            regs[0] = 0x19; gx_cp_kick();
            u32 ran = g_bp[0x4F] & 0xFFFFFF; int unf = (gx_cp_fifo_status() >> 1) & 1, irq3 = cp_irq_line;
            regs[0] = 0x15; gx_cp_kick();
            int irq4 = cp_irq_line;
            if (!hit || irq0 || !ovf || !irq1 || held || irq2 || ran != 0xAABBCC || !unf || !irq3 || irq4)
                { fok = 0; snprintf(why, sizeof why, "watermarks: hit %d irq %d/%d/%d/%d/%d overflow %d held %06x ran %06x underflow %d",
                                    hit, irq0, irq1, irq2, irq3, irq4, ovf, held, ran, unf); }
            CPPUT(0x28, 0); CPPUT(0x2C, 0);
        }




        if (fok) {
            int gx_cp_bp_status(void), gx_cp_idle(void);
            const u32 X = 0x00700000, Y = 0x00710000;
            memset(g_mem + X, 0, 0x100); memset(g_mem + Y, 0, 0x100);
            g_mem[X] = 0x61; g_mem[X + 1] = 0x4F; g_mem[X + 2] = 0x01; g_mem[X + 3] = 0x02; g_mem[X + 4] = 0x03;
            g_mem[X + 0x40] = 0x61; g_mem[X + 0x41] = 0x4F; g_mem[X + 0x42] = 0x04; g_mem[X + 0x43] = 0x05; g_mem[X + 0x44] = 0x06;
            CPPUT(0x20, X); CPPUT(0x24, X + 0xFFC); CPPUT(0x38, X); CPPUT(0x34, X + 0x80); CPPUT(0x3C, X + 0x40);
            regs[0] = 0x03; gx_cp_kick();
            { void gx_pe_deliver(int n); gx_pe_deliver(-1); }
            u32 first = g_bp[0x4F] & 0xFFFFFF; int hit = gx_cp_bp_status(), idle_at_bp = gx_cp_idle();
            regs[0x300C / 4] = Y; regs[0x3010 / 4] = Y + 0xFFC; regs[0x3014 / 4] = Y;
            CPPUT(0x20, Y); CPPUT(0x24, Y + 0xFFC); CPPUT(0x38, Y); CPPUT(0x34, Y);
            regs[0] = 0x13; gx_cp_kick();
            gx_pipe_write(0x61, 1); gx_pipe_write(0x4F070809u, 4);
            for (int i = 0; i < 27; i++) gx_pipe_write(0, 1);
            u32 ran = g_bp[0x4F] & 0xFFFFFF; int idle_after = gx_cp_idle();
            if (first != 0x010203 || !hit || idle_at_bp || ran != 0x070809 || !idle_after)
                { fok = 0; snprintf(why, sizeof why, "breakpoint + new FIFO: first %06x hit %d idle at the breakpoint %d, new buffer ran %06x idle %d",
                                    first, hit, idle_at_bp, ran, idle_after); }
            regs[0] = 0x11; gx_cp_kick();
        }



        if (fok) {
            int gx_cp_bp_status(void);
            const u32 Z = 0x00720000;
            regs[0x300C / 4] = Z; regs[0x3010 / 4] = Z + 0xFFC; regs[0x3014 / 4] = Z;
            CPPUT(0x20, Z); CPPUT(0x24, Z + 0xFFC); CPPUT(0x38, Z); CPPUT(0x34, Z);
            regs[0] = 0x11; gx_cp_kick();
            for (int i = 0; i < 32; i++) gx_pipe_write(0, 1);
            CPPUT(0x3C, Z + 0x20); regs[0] = 0x13; gx_cp_kick();
            { void gx_pe_deliver(int n); gx_pe_deliver(-1); }
            int hit = gx_cp_bp_status();
            g_bp[0x4F] = 0;
            gx_pipe_write(0x61, 1); gx_pipe_write(0x4F0A0B0Cu, 4);
            u32 held = g_bp[0x4F] & 0xFFFFFF;
            regs[0] = 0x11; gx_cp_kick();
            u32 ran = g_bp[0x4F] & 0xFFFFFF;
            for (int i = 0; i < 27; i++) gx_pipe_write(0, 1);
            if (!hit || held || ran != 0x0A0B0C)
                { fok = 0; snprintf(why, sizeof why, "held gather bytes: hit %d held %06x ran %06x", hit, held, ran); }
        }





        if (fok) {
            extern unsigned long long g_gx_gather_skips;
            const u32 D = 0x00730000, N = 0x00740000;
            unsigned long long sk0 = g_gx_gather_skips;
            regs[0x300C / 4] = D; regs[0x3010 / 4] = D + 0xFFC; regs[0x3014 / 4] = D;
            CPPUT(0x20, D); CPPUT(0x24, D + 0xFFC); CPPUT(0x38, D); CPPUT(0x34, D);
            regs[0] = 0x11; gx_cp_kick();
            for (int i = 0; i < 30; i++) gx_pipe_write(0, 1);
            gx_pipe_write(0x61, 1); gx_pipe_write(0x4F00614Fu, 4);
            u32 live = g_bp[0x4F] & 0xFFFFFF;
            regs[0x300C / 4] = N; regs[0x3010 / 4] = N + 0xFFC; regs[0x3014 / 4] = N;
            regs[0] = 0x10;
            gx_pipe_write(0x61, 1); gx_pipe_write(0x4F112233u, 4);
            for (int i = 0; i < 24; i++) gx_pipe_write(0, 1);
            g_bp[0x4F] = 0;
            CPPUT(0x20, N); CPPUT(0x24, N + 0xFFC); CPPUT(0x38, N); CPPUT(0x34, N + 0x20);
            regs[0] = 0x01; gx_cp_kick();
            u32 ran = g_bp[0x4F] & 0xFFFFFF;
            if (live != 0x00614F || g_mem[N] != 0x00 || g_mem[N + 3] != 0x61 || ran != 0x112233 || g_gx_gather_skips != sk0 + 1)
                { fok = 0; snprintf(why, sizeof why, "leftover gather bytes after a FIFO switch: live %06x buffer %02x..%02x ran %06x skips %llu",
                                    live, g_mem[N], g_mem[N + 3], ran, g_gx_gather_skips - sk0); }
        }
        regs[0] = 0; regs[0x300C / 4] = regs[0x3010 / 4] = regs[0x3014 / 4] = 0;
        #undef CPPUT
        #undef CPGET
        printf("selftest fifo modes: %s (bursts, wrap, multi-buffer, wrap in buffer, read-disabled, immediate, breakpoint, watermarks, breakpoint + new FIFO, held gather bytes, leftover bytes after a FIFO switch)%s%s\n", fok ? "PASS" : "FAIL",
               fok ? "" : ": ", why);
        fails += !fok;
    }



    {
        extern unsigned long long g_pe_held, g_pe_merged; void gx_pe_deliver(int n); void pe_status_write(u32 old);
        int gx_pe_async(void); void gx_pe_flush(void);
        gx_pe_flush();
        int ctrl_was = g_cp_ctrl_written; g_cp_ctrl_written = 0; gx_gather_reset();
        regs[0x1008 >> 2] = 0x2;
        unsigned long long h0 = g_pe_held, m0 = g_pe_merged;
        for (int k = 0; k < 2; k++) { gx_pipe_write(0x61u << 24 | 0x45u << 16, 4); gx_pipe_write(0x02, 1); }
        gx_pe_deliver(-1);
        int first = (regs[0x1008 >> 2] & 8) != 0, held = g_pe_held > h0;
        u32 old = regs[0x1008 >> 2]; regs[0x1008 >> 2] = 0xA; pe_status_write(old);
        int acked = !(regs[0x1008 >> 2] & 8);
        gx_pe_deliver(-1);
        int second = (regs[0x1008 >> 2] & 8) != 0;
        old = regs[0x1008 >> 2]; regs[0x1008 >> 2] = 0xA; pe_status_write(old);
        gx_pe_deliver(-1);
        int none = !(regs[0x1008 >> 2] & 8), merged = (int)(g_pe_merged - m0);


        regs[0x1008 >> 2] = 0x3;
        gx_pipe_write(0x61u << 24 | 0x47u << 16 | 0xff00u, 4); gx_pipe_write(0x00, 1);
        gx_pipe_write(0x61u << 24 | 0x45u << 16, 4); gx_pipe_write(0x02, 1);
        gx_pe_deliver(-1);
        int tok_first = (regs[0x1008 >> 2] & 0xC) == 0x4;
        old = regs[0x1008 >> 2]; regs[0x1008 >> 2] = old | 0x4; pe_status_write(old);
        gx_pe_deliver(-1);
        int fin_after = (regs[0x1008 >> 2] & 0xC) == 0x8;
        ok = ok && (!gx_pe_async() || (tok_first && fin_after));
        regs[0x1008 >> 2] = 0; g_cp_ctrl_written = ctrl_was;
        printf("selftest draw-done per interrupt: %s (first raised %d, second held %d, acknowledged %d, second raised after it %d, "
               "nothing left %d, merged %d; token then draw-done: token alone %d, finish after its acknowledge %d)\n", ok ? "PASS" : "FAIL", first, held, acked, second, none, merged, tok_first, fin_after);
        fails += !ok;
    }

    regs[0] = 0x11;
    gx_test_bp(0x41000000u | 0x18);
    gx_test_bp(0x43000000u | 1);
    gx_test_bp(0x4F000000u | (0x40 << 8) | 0x10);
    gx_test_bp(0x50000000u | (0x20 << 8) | 0x30);
    gx_test_bp(0x49000000u | 0);
    gx_test_bp(0x4A000000u | (7 << 10) | 7);
    gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
    gx_test_bp(0x4B000000u | (0x00200000 >> 5));
    gx_test_bp(0x4D000000u | 2);
    gx_test_bp(0x52000000u | (1 << 9) | (6 << 4));
    gx_test_bp(0x45000000u | 2);
    u8 want[4] = {0x40, 0x10, 0x20, 0x30};
    ok = rd8(0x80200000u) == want[0] && rd8(0x80200001u) == want[1] && rd8(0x80200020u) == want[2] && rd8(0x80200021u) == want[3]
         && rd8(0x8020001Eu) == want[0] && rd8(0x8020003Fu) == want[3];
    printf("selftest copy: %s (tile bytes %02x %02x .. %02x %02x)\n", ok ? "PASS" : "FAIL", rd8(0x80200000u), rd8(0x80200001u),
           rd8(0x80200020u), rd8(0x80200021u));
    fails += !ok;



    u32 render_test_texel0(int map);
    wr16(0x80310000u, 0xF800); wr16(0x80310020u, 0x07E0);
    for (u32 i = 0; i < 32; i++) wr8(0x80300000u + i, 0);
    gx_test_bp(0x88000000u | 7 | (7 << 10) | (8u << 20));
    gx_test_bp(0x94000000u | (0x00300000u >> 5));
    gx_test_bp(0x98000000u | 0x100 | (1u << 10));
    gx_test_bp(0x64000000u | (0x00310000u >> 5)); gx_test_bp(0x65000000u | 0x100 | (1u << 10));
    u32 c1 = render_test_texel0(0), c1b = render_test_texel0(0);
    gx_test_bp(0x64000000u | (0x00310020u >> 5)); gx_test_bp(0x65000000u | 0x100 | (1u << 10));
    u32 c2 = render_test_texel0(0);
    ok = c1 == 0xFF0000FFu && c1b == c1 && c2 == 0x00FF00FFu;
    printf("selftest palette reload: %s (palette A %08x, again %08x, after reloading B %08x)\n", ok ? "PASS" : "FAIL", c1, c1b, c2);
    fails += !ok;



    {
        u32 keep4f = g_bp[0x4F], keep50 = g_bp[0x50], keep4b = g_bp[0x4B], keep4d = g_bp[0x4D], keep49 = g_bp[0x49], keep4a = g_bp[0x4A];
        gx_test_bp(0x49000000u | 0); gx_test_bp(0x4A000000u | (7 << 10) | 7);
        gx_test_bp(0x88000000u | 7 | (7 << 10) | (4u << 20));
        gx_test_bp(0x94000000u | (0x00330000u >> 5));
        u32 got[2];
        for (int k = 0; k < 2; k++) {
            gx_test_bp(0x4F000000u | (0xFF << 8) | (k ? 0x00 : 0xF8));
            gx_test_bp(0x50000000u | ((k ? 0xFC : 0x00) << 8) | 0x00);
            gx_test_bp(0x4B000000u | (0x00340000u >> 5)); gx_test_bp(0x4D000000u | 2);
            gx_test_bp(0x52000000u | (1 << 11) | (4 << 4));
            gx_test_bp(0x4B000000u | (0x00330000u >> 5)); gx_test_bp(0x4D000000u | 2);
            gx_test_bp(0x52000000u | (4 << 4));
            gx_test_bp(0x45000000u | 2);
            got[k] = render_test_texel0(0);
        }
        int r0 = got[0] >> 24, g0 = (got[0] >> 16) & 255, r1 = got[1] >> 24, g1 = (got[1] >> 16) & 255;
        ok = r0 > 200 && g0 < 40 && g1 > 200 && r1 < 40;
        printf("selftest copy twice a frame: %s (after the first copy %08x, after the second into the same place %08x)\n", ok ? "PASS" : "FAIL", got[0], got[1]);
        fails += !ok;
        gx_test_bp(0x4F000000u | (keep4f & 0xFFFF)); gx_test_bp(0x50000000u | (keep50 & 0xFFFF));
        gx_test_bp(0x4A000000u | (keep4a & 0xFFFFFF)); gx_test_bp(0x4B000000u | (0x00340000u >> 5));
        gx_test_bp(0x52000000u | (1 << 11) | (4 << 4));
        gx_test_bp(0x49000000u | (keep49 & 0xFFFFFF)); gx_test_bp(0x4B000000u | (keep4b & 0xFFFFFF)); gx_test_bp(0x4D000000u | (keep4d & 0xFFFFFF));
    }



    {
        int hwon_seen(const char *), unimpl_seen(const char *), hwnote_seen(const char *), hwcov_gxfeat_seen(int);
        u32 keep41 = g_bp[0x41], keep43 = g_bp[0x43];
        gx_test_bp(0x41000000u | 0x18 | 2 | (3u << 12));
        int on1 = hwon_seen("logic op"), un1 = unimpl_seen("logic op");
        gx_test_bp(0x41000000u | 0x18 | 2 | (6u << 12));
        int un2 = !unimpl_seen("logic op") && hwcov_gxfeat_seen(16);
        gx_test_bp(0x43000000u | 2);
        int nt = hwnote_seen("reduced-colour screen");
        gx_test_bp(0x41000000u | keep41); gx_test_bp(0x43000000u | keep43);
        ok = on1 && !un1 && un2 && nt;
        printf("selftest hardware switches: %s (logic op COPY = switched-on note %d, XOR = emulated, listed as a feature used, no report %d, RGB565 = minor note %d)\n",
               ok ? "PASS" : "FAIL", on1, un2, nt);
        fails += !ok;
    }



    {
        u32 n = 0x5000 + 1, len = 5 + 4 * n;
        u8 *b = calloc(1, len + 9);
        b[0] = 0x10; b[1] = 0x50; b[2] = 0x00; b[3] = 0x00; b[4] = 0x00;
        for (u32 i = 5; i < len; i++) b[i] = 0xEE;
        u8 *q = b + len; q[0] = 0x10; q[1] = 0x00; q[2] = 0x00; q[3] = 0x00; q[4] = 0x3C; q[5] = 0x3F; q[6] = 0x80; q[7] = 0; q[8] = 0;
        g_xf[0x30] = 0x12345678; g_xf[0x1018] = 0x0000003Cu; g_xf[0x3C] = 0;
        gx_replay(b, len + 9);
        ok = g_xf[0x30] == 0x12345678 && g_xf[0x1018] == 0x0000003Cu && g_xf[0x3C] == 0x3F800000u;
        printf("selftest XF overlong write: %s (matrix word %08x, matrix index register %08x, the next write %08x)\n", ok ? "PASS" : "FAIL",
               g_xf[0x30], g_xf[0x1018], g_xf[0x3C]);
        fails += !ok; free(b);
    }


    if (getenv("GPU")) {
        extern unsigned long long g_gpu_copies, g_gpu_copy_hits, g_gpu_copy_materialised;
        unsigned long long m0 = g_gpu_copy_materialised, h0 = g_gpu_copy_hits;
        gx_test_bp(0x49000000u | 0); gx_test_bp(0x4A000000u | (127 << 10) | 127);
        gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
        gx_test_bp(0x4B000000u | (0x00400000u >> 5)); gx_test_bp(0x4D000000u | 32);
        gx_test_bp(0x52000000u | (1 << 9) | (6 << 4));
        gx_test_bp(0x88000000u | 63 | (63 << 10) | (6u << 20));
        gx_test_bp(0x94000000u | (0x00400000u >> 5));
        u32 t1 = render_test_texel0(0);
        int gpu_used = g_gpu_copy_hits > h0;
        gx_test_bp(0x88000000u | 63 | (63 << 10) | (4u << 20));
        render_test_texel0(0);
        ok = gpu_used && t1 == 0x10203040u && g_gpu_copy_materialised == m0 + 1 && rd8(0x80400000u) == 0x40 && rd8(0x80400001u) == 0x10;
        printf("selftest gpu copy: %s (texel %08x, GPU texture used %d, materialised %llu, RAM %02x %02x)\n", ok ? "PASS" : "FAIL",
               t1, gpu_used, g_gpu_copy_materialised - m0, rd8(0x80400000u), rd8(0x80400001u));
        fails += !ok;



        {
            float render_test_gl_viewport_w(void);
            u8 b[256]; int n = 0;
            #define B8(x) (b[n++] = (u8)(x))
            #define B32(x) do { u32 _v = (x); B8(_v >> 24); B8(_v >> 16); B8(_v >> 8); B8(_v); } while (0)
            #define F32(x) do { float _f = (x); u32 _u; memcpy(&_u, &_f, 4); B32(_u); } while (0)
            B8(0x08); B8(0x50); B32(1u << 9);
            B8(0x08); B8(0x60); B32(0);
            B8(0x08); B8(0x70); B32(1u | 4u << 1);
            for (int pass = 0; pass < 2; pass++) {
                B8(0x10); B32(5u << 16 | 0x101A);
                F32(pass ? 300.0f : 200.0f); F32(-120.0f); F32(16777215.0f); F32(662.0f); F32(582.0f); F32(16777215.0f);
                B8(0x90); B8(0); B8(3);
                for (int v = 0; v < 3; v++) { F32((float)v); F32((float)(v & 1)); F32(-1.0f); }
            }
            #undef B8
            #undef B32
            #undef F32
            gx_replay(b, (u32)n);
            float vw = render_test_gl_viewport_w();
            ok = vw == 300.0f;
            printf("selftest state after XF-only change: %s (GL viewport width %.0f, want 300)\n", ok ? "PASS" : "FAIL", vw);
            fails += !ok;
        }


        unsigned long long h1 = g_gpu_copy_hits;
        gx_test_bp(0x50000000u | (0x0C << 8) | 0x30);
        gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
        gx_test_bp(0x4B000000u | (0x00500000u >> 5)); gx_test_bp(0x4D000000u | 16);
        gx_test_bp(0x52000000u | (1 << 9) | (4 << 4));
        gx_test_bp(0x88000000u | 63 | (63 << 10) | (4u << 20));
        gx_test_bp(0x94000000u | (0x00500000u >> 5));
        u32 t2 = render_test_texel0(0);
        ok = g_gpu_copy_hits > h1 && ((t2 >> 16) & 0xFF) == 0x0C && (t2 & 0xFF) == 0xFF;
        printf("selftest gpu copy 565: %s (texel %08x, GPU texture used %d)\n", ok ? "PASS" : "FAIL", t2, (int)(g_gpu_copy_hits > h1));
        fails += !ok;




        if (!getenv("GPU_COPY_CONTAINER")) {
            extern unsigned long long g_gpu_copy_container;
            u32 render_test_texel_at(int map, int x, int y, int *w, int *h);
            u32 D = 0x00600000u; memset(g_mem + D, 0, 128 * 64 * 2);

            gx_test_bp(0x50000000u | (0x77 << 8) | 0x77); gx_test_bp(0x4A000000u | (127 << 10) | 255);
            gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
            gx_test_bp(0x50000000u | (0x0C << 8) | 0x30); gx_test_bp(0x4A000000u | (127 << 10) | 127);
            gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
            unsigned long long m1 = g_gpu_copy_materialised, k1 = g_gpu_copy_container;
            gx_test_bp(0x4B000000u | (D >> 5)); gx_test_bp(0x4D000000u | 32);
            gx_test_bp(0x52000000u | (1 << 9) | (4 << 4));
            gx_test_bp(0x88000000u | 127 | (63 << 10) | (4u << 20));
            gx_test_bp(0x94000000u | (D >> 5));
            u32 r0 = render_test_texel0(0);
            int learned = g_gpu_copy_materialised == m1 + 1 && g_gpu_copy_container == k1;
            gx_test_bp(0x52000000u | (1 << 9) | (4 << 4));
            int w = 0, h = 0;
            u32 c0 = render_test_texel_at(0, 0, 0, &w, &h), c1 = render_test_texel_at(0, 100, 10, 0, 0), c2 = render_test_texel_at(0, 10, 60, 0, 0);
            int gpu_used = g_gpu_copy_container > k1 && g_gpu_copy_materialised == m1 + 1;
            g_mem[D + 64 / 4 * 32] = 0x55;
            unsigned long long k2 = g_gpu_copy_container;
            void render_test_next_frame(void); render_test_next_frame();
            u32 c3 = render_test_texel_at(0, 64, 0, 0, 0);
            int back_to_ram = g_gpu_copy_container == k2 && c3 != 0x000000FFu;

            u32 D2 = 0x00680000u; memset(g_mem + D2, 0, 128 * 64 * 2);

            u32 keep4f = g_bp[0x4F], keep50 = g_bp[0x50];
            gx_test_bp(0x4F000000u | 0xFF00); gx_test_bp(0x50000000u); gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
            gx_test_bp(0x4B000000u | (D2 >> 5)); gx_test_bp(0x4D000000u | 16);
            gx_test_bp(0x52000000u | (1 << 9) | (4 << 4));
            gx_test_bp(0x94000000u | (D2 >> 5));
            render_test_texel0(0);
            gx_test_bp(0x52000000u | (1 << 9) | (4 << 4));
            unsigned long long k3 = g_gpu_copy_container; int w2 = 0;
            render_test_texel_at(0, 0, 0, &w2, 0);
            int other_stride_no = g_gpu_copy_container == k3;
            gx_test_bp(0x4F000000u | (keep4f & 0xFFFF)); gx_test_bp(0x50000000u | (keep50 & 0xFFFF)); gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));


            extern unsigned long long g_gpu_copy_back;
            u32 D3 = 0x00780000u; memset(g_mem + D3, 0, 128 * 64 * 2);
            gx_test_bp(0x4B000000u | (D3 >> 5)); gx_test_bp(0x4D000000u | 32);
            gx_test_bp(0x52000000u | (1 << 9) | (4 << 4));
            gx_test_bp(0x94000000u | (D3 >> 5));
            render_test_texel0(0);
            gx_test_bp(0x52000000u | (1 << 9) | (4 << 4));
            unsigned long long k4 = g_gpu_copy_container;
            render_test_texel0(0);
            int cont3 = g_gpu_copy_container == k4 + 1;
            gx_test_bp(0x88000000u | 63 | (63 << 10) | (4u << 20));
            render_test_texel0(0);
            for (int i = 0; i < 61; i++) render_test_next_frame();
            render_test_texel0(0);
            extern unsigned long long g_gpu_copy_lone;
            unsigned long long b4 = g_gpu_copy_back, h4 = g_gpu_copy_hits, l4 = g_gpu_copy_lone;
            gx_test_bp(0x52000000u | (1 << 9) | (4 << 4));
            int w3 = 0;
            render_test_texel_at(0, 0, 0, &w3, 0);

            int own_shape_back = cont3 && g_gpu_copy_back == b4 + 1 && g_gpu_copy_hits == h4 + 1 && w3 == 64;
            gx_test_bp(0x88000000u | 127 | (63 << 10) | (4u << 20));
            gx_test_bp(0x94000000u | (D >> 5));
            ok = learned && gpu_used && w == 128 && h == 64 && c0 == r0 && ((c0 >> 16) & 0xFF) == 0x0C && c1 == 0x000000FFu && c2 == c0 && back_to_ram
                 && other_stride_no && own_shape_back;
            printf("selftest gpu copy container: %s (learned %d, GPU texture used %d, size %dx%d, copy texel %08x / RAM %08x, rest %08x, "
                   "copy row 60 %08x, a byte in the rest -> RAM %d (texel %08x), another row stride not one %d, read in its own shape -> an "
                   "ordinary copy again %d (width %d))\n", ok ? "PASS" : "FAIL", learned, gpu_used, w, h, c0, r0, c1, c2, back_to_ram, c3, other_stride_no, own_shape_back, w3);
            fails += !ok;
        }





        {
            extern unsigned long long g_gpu_copy_lone, g_efbq_deferred, g_gpu_copy_hits; void render_test_next_frame(void);
            u32 D5 = 0x00880000u; memset(g_mem + D5, 0, 64 * 64 * 2);
            gx_test_bp(0x4F000000u | (0x11 << 8) | 0x22); gx_test_bp(0x50000000u | (0x33 << 8) | 0x44);
            gx_test_bp(0x49000000u | 0); gx_test_bp(0x4A000000u | (63 << 10) | 63);
            gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
            gx_test_bp(0x4B000000u | (D5 >> 5)); gx_test_bp(0x4D000000u | 32);
            #define LCOPY() gx_test_bp(0x52000000u | (4 << 4))
            #define LREAD(W) do { gx_test_bp(0x88000000u | ((W) - 1) | (63 << 10) | (4u << 20)); gx_test_bp(0x94000000u | (D5 >> 5)); render_test_texel0(0); } while (0)
            LCOPY(); unsigned long long h0 = g_gpu_copy_hits; LREAD(64);
            int own_hit = g_gpu_copy_hits == h0 + 1;
            unsigned long long l0 = g_gpu_copy_lone; render_test_next_frame(); LREAD(32);
            int lone = g_gpu_copy_lone == l0 + 1;
            for (int i = 0; i < 200; i++) render_test_next_frame();
            unsigned long long q0 = g_efbq_deferred; LCOPY(); unsigned long long h1 = g_gpu_copy_hits; LREAD(64);
            int stays_gpu = g_efbq_deferred == q0 && g_gpu_copy_hits == h1 + 1;
            render_test_next_frame(); LREAD(32); render_test_next_frame(); LREAD(32);
            unsigned long long q1 = g_efbq_deferred; render_test_next_frame(); LCOPY();
            int repeated_ram = g_efbq_deferred == q1 + 1;
            #undef LCOPY
            #undef LREAD
            ok = own_hit && lone && stays_gpu && repeated_ram;
            printf("selftest gpu copy lone: %s (own shape hit %d, one odd read = lone %d, its next copy stays on the GPU %d, odd reads "
                   "again within 120 frames -> RAM copies %d)\n", ok ? "PASS" : "FAIL", own_hit, lone, stays_gpu, repeated_ram);
            fails += !ok;
        }




        {
            extern unsigned long long g_small_copy_gpu, g_small_copy_learned, g_efbq_deferred, g_gpu_copy_hits; u32 render_test_texel_at(int map, int x, int y, int *w, int *h);
            u32 D6 = 0x00980000u; memset(g_mem + D6, 0, 28 * 26 * 2);
            gx_test_bp(0x4F000000u | (0xFF << 8) | 0xF8); gx_test_bp(0x50000000u | 0);
            gx_test_bp(0x49000000u | 0); gx_test_bp(0x4A000000u | (25 << 10) | 25);
            gx_test_bp(0x4B000000u | (0x00A80000u >> 5)); gx_test_bp(0x4D000000u | 7);
            gx_test_bp(0x52000000u | (1 << 11) | (4 << 4));
            gx_test_bp(0x4B000000u | (D6 >> 5)); gx_test_bp(0x4D000000u | 7);
            unsigned long long g0 = g_small_copy_gpu, q0 = g_efbq_deferred;
            gx_test_bp(0x52000000u | (4 << 4));
            int first_ram = g_small_copy_gpu == g0;
            gx_test_bp(0x88000000u | 27 | (25 << 10) | (4u << 20)); gx_test_bp(0x94000000u | (D6 >> 5));
            render_test_texel0(0);
            int learned = g_small_copy_learned >= 1;
            gx_test_bp(0x52000000u | (4 << 4));
            unsigned long long h0 = g_gpu_copy_hits; int tw = 0, th = 0;
            u32 edge = render_test_texel_at(0, 25, 3, &tw, &th), past = render_test_texel_at(0, 27, 3, 0, 0);
            int on_gpu = g_small_copy_gpu == g0 + 1 && g_gpu_copy_hits > h0 && tw == 28 && th == 26 && edge == past && (edge >> 24) > 200;
            (void)q0;
            gx_test_bp(0x43000000u | 3);
            unsigned long long g1 = g_small_copy_gpu;
            gx_test_bp(0x52000000u | (6 << 4)); gx_test_bp(0x52000000u | (6 << 4));
            int depth_ram = g_small_copy_gpu == g1;
            gx_test_bp(0x43000000u | 1);
            ok = first_ram && learned && on_gpu && depth_ram;
            printf("selftest small gpu copy: %s (first copy to RAM %d, read as whole tiles learned %d, next copy on the GPU as 28x26 with "
                   "the edge repeated %d (%dx%d, edge %08x, past it %08x), depth copies stay in RAM %d)\n", ok ? "PASS" : "FAIL",
                   first_ram, learned, on_gpu, tw, th, edge, past, depth_ram);
            fails += !ok;
        }




        {
            extern unsigned long long g_gpu_copy_pal, g_gpu_copy_materialised; void render_test_next_frame(void);
            u32 render_test_texel_at(int map, int x, int y, int *w, int *h);
            u32 D6 = 0x00900000u, T = 0x00920000u; memset(g_mem + D6, 0, 64 * 64);
            for (u32 i = 0; i < 256; i++) wr16(0x80000000u | (T + 2 * i), 0x001F);
            wr16(0x80000000u | (T + 2 * 5), 0xF800); wr16(0x80000000u | (T + 2 * 0x5A), 0x07E0);
            for (u32 i = 0; i < 256; i++) wr16(0x80000000u | (T + 0x200 + 2 * i), 0xFFE0);
            gx_test_bp(0x98000000u | 0x180 | (1u << 10));
            gx_test_bp(0x64000000u | (T >> 5)); gx_test_bp(0x65000000u | 0x180 | (16u << 10));
            gx_test_bp(0x4F000000u | (0xFF << 8) | 0x5A); gx_test_bp(0x50000000u | (0x00 << 8) | 0x00);
            gx_test_bp(0x49000000u | 0); gx_test_bp(0x4A000000u | (63 << 10) | 63);
            gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
            gx_test_bp(0x4B000000u | (D6 >> 5)); gx_test_bp(0x4D000000u | 8);
            unsigned long long p0 = g_gpu_copy_pal, m0 = g_gpu_copy_materialised;
            render_test_next_frame();
            gx_test_bp(0x52000000u | (0 << 4));
            gx_test_bp(0x88000000u | 63 | (63 << 10) | (8u << 20)); gx_test_bp(0x94000000u | (D6 >> 5));
            u32 c4 = render_test_texel_at(0, 37, 21, 0, 0);
            gx_test_bp(0x64000000u | ((T + 0x200) >> 5)); gx_test_bp(0x65000000u | 0x180 | (16u << 10));
            u32 c4b = render_test_texel_at(0, 37, 21, 0, 0);
            gx_test_bp(0x64000000u | (T >> 5)); gx_test_bp(0x65000000u | 0x180 | (16u << 10));
            u32 c4a = render_test_texel_at(0, 37, 21, 0, 0);
            render_test_next_frame();
            gx_test_bp(0x4F000000u | (0xFF << 8) | 0x0F); gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
            gx_test_bp(0x52000000u | (0 << 4));
            u32 c4c = render_test_texel_at(0, 37, 21, 0, 0);
            gx_test_bp(0x4F000000u | (0xFF << 8) | 0x5A); gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
            render_test_next_frame();
            gx_test_bp(0x52000000u | (1 << 3));
            gx_test_bp(0x88000000u | 63 | (63 << 10) | (9u << 20));
            u32 c8 = render_test_texel_at(0, 50, 60, 0, 0);
            int pal_on = !getenv("GPU_COPY_PALETTE") || atoi(getenv("GPU_COPY_PALETTE"));
            int gpu_side = pal_on ? g_gpu_copy_pal >= p0 + 5 && g_gpu_copy_materialised == m0 : g_gpu_copy_pal == p0;
            ok = c4 == 0xFF0000FFu && c4a == c4 && c4b == 0xFFFF00FFu && c4c == 0x0000FFFFu && c8 == 0x00FF00FFu && gpu_side;
            printf("selftest gpu palette copy: %s (I4 copy as C4 %08x (red), new palette %08x (yellow), the copy redone %08x (blue), R8 copy as C8 %08x (green), "
                   "palette look-ups %llu, materialised %llu%s)\n", ok ? "PASS" : "FAIL", c4, c4b, c4c, c8, g_gpu_copy_pal - p0,
                   g_gpu_copy_materialised - m0, pal_on ? "" : ", GPU_COPY_PALETTE=0");
            fails += !ok;
        }


        {
            extern unsigned long long g_efbq_deferred;
            unsigned long long q0 = g_efbq_deferred;
            for (u32 i = 0; i < 64; i++) wr8(0x80600000u + i, 0);
            gx_test_bp(0x4F000000u | (0x77 << 8) | 0x11); gx_test_bp(0x50000000u | (0x22 << 8) | 0x33);
            gx_test_bp(0x49000000u | 0); gx_test_bp(0x4A000000u | (7 << 10) | 7);
            gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
            gx_test_bp(0x4B000000u | (0x00600000u >> 5)); gx_test_bp(0x4D000000u | 2);
            gx_test_bp(0x52000000u | (1 << 9) | (6 << 4));
            int queued = g_efbq_deferred > q0, untouched = rd8(0x80600000u) == 0;
            gx_test_bp(0x88000000u | 3 | (3 << 10) | (6u << 20));
            gx_test_bp(0x94000000u | (0x00600000u >> 5));
            u32 t3 = render_test_texel0(0);
            int aok = !getenv("GPU_ASYNC_COPY") || atoi(getenv("GPU_ASYNC_COPY"));
            ok = t3 == 0x11223377u && (!aok || (queued && untouched));
            printf("selftest async copy texture: %s (texel %08x, queued %d, RAM untouched before the read %d)\n", ok ? "PASS" : "FAIL",
                   t3, queued, untouched);
            fails += !ok;
        }




        {
            void render_state_worker(int op);
            extern unsigned long long g_gpu_copy_stale;
            unsigned long long s0 = g_gpu_copy_stale;
            gx_test_bp(0x4F000000u | (0x66 << 8) | 0x55); gx_test_bp(0x50000000u | (0x44 << 8) | 0x33);
            gx_test_bp(0x49000000u | 0); gx_test_bp(0x4A000000u | (127 << 10) | 127);
            gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
            for (u32 i = 0; i < 64; i++) { wr8(0x80700000u + i, 0); wr8(0x80740000u + i, 0); }
            gx_test_bp(0x4D000000u | 32);
            gx_test_bp(0x4B000000u | (0x00700000u >> 5)); gx_test_bp(0x52000000u | (1 << 9) | (6 << 4));
            gx_test_bp(0x4B000000u | (0x00740000u >> 5)); gx_test_bp(0x52000000u | (1 << 9) | (6 << 4));
            wr8(0x8070000Au, 0x5A);
            render_state_worker(1);
            int kept = rd8(0x8070000Au) == 0x5A && rd8(0x80700000u) == 0, wrote = rd8(0x80740000u) == 0x66 && rd8(0x80740001u) == 0x55;
            ok = kept && wrote && g_gpu_copy_stale >= s0 + 1;
            printf("selftest stale gpu copy: %s (game's newer bytes kept %d, untouched copy written %d, stale dropped %llu)\n",
                   ok ? "PASS" : "FAIL", kept, wrote, g_gpu_copy_stale - s0);
            fails += !ok;
        }
    }
    {
        int render_test_lptexoff(void);
        int lo = render_test_lptexoff();
        printf("selftest line/point texture offset: %s (%d wrong: a line's + side s + 1/16, a point spans its texture, only enabled coordinates, offset 0 = none)\n", lo ? "FAIL" : "PASS", lo);
        fails += lo != 0;
    }
    {
        int render_test_lines(void);
        int lb = render_test_lines();
        printf("selftest lines: %s (%d wrong: horizontal/vertical line widths, w scaling, winding per cull mode, point, size 0)\n", lb ? "FAIL" : "PASS", lb);
        fails += lb != 0;
    }
    {
        int render_test_prims(void);
        int pb = render_test_prims();
        printf("selftest primitives: %s (%d wrong: quads, QUADS_2 = quads, triangles, strip winding, fan, lines not triangles)\n", pb ? "FAIL" : "PASS", pb);
        fails += pb != 0;
    }
    {
        int render_test_zearly_alpha(void);
        int zb = render_test_zearly_alpha();
        printf("selftest early depth before the alpha test: %s (%d wrong: early = depth written by a pixel the alpha test drops, late = not, unseen draws = alpha test off)\n", zb ? "FAIL" : "PASS", zb);
        fails += zb != 0;
    }
    {
        int render_test_ztex_early(void);
        int zb = render_test_ztex_early();
        printf("selftest z texture and the early depth test: %s (%d wrong: early = not applied, late = applied, ADD / 16 bit decoded)\n", zb ? "FAIL" : "PASS", zb);
        fails += zb != 0;
    }
    {
        int render_test_logic_op(void);
        int lb = render_test_logic_op();
        printf("selftest logic operations: %s (%d wrong: 16 truth tables, HAL's OR 0x7F, decode with blending on / switch off)\n", lb ? "FAIL" : "PASS", lb);
        fails += lb != 0;
    }
    {
        int render_test_fog_range(void);
        int fb = render_test_fog_range();
        printf("selftest fog range: %s (%d wrong: centre, pair order, centre/edge/entry/interpolated factors)\n", fb ? "FAIL" : "PASS", fb);
        fails += fb != 0;
    }
    {
        int hdtex_selftest(void);
        int hb = hdtex_selftest();
        printf("selftest hd texture hash: %s (%d wrong of 5: XXH64 x4, texture sizes)\n", hb ? "FAIL" : "PASS", hb);
        fails += hb != 0;
    }
    if (getenv("HDTEX")) {
        double hdtex_test_prewarm_block(void);
        double ms = hdtex_test_prewarm_block();
        printf("selftest hd pre-warm: %s (game's load took %.1f ms with the pre-warm thread on a slow disk)\n", ms >= 0 && ms < 150 ? "PASS" : "FAIL", ms);
        fails += !(ms >= 0 && ms < 150);
    }
    if (getenv("HDCOLLECT_TEST")) {
        int hdtex_test_collect(const char *dir);
        int cb = hdtex_test_collect(getenv("HDCOLLECT_TEST"));
        printf("selftest hd collect: %s (%d wrong: 5 new files - once each, the known one, the movie burst, the screen-sized picture and a screen copy skipped, a reused copy area collected)\n", cb ? "FAIL" : "PASS", cb);
        fails += cb != 0;
    }
    {
        int render_test_widescreen(void);
        int wb = render_test_widescreen();
        printf("selftest widescreen: %s (%d wrong of 5: perspective widened, 2D untouched, off untouched, 16:9 fill, letterbox)\n", wb ? "FAIL" : "PASS", wb);
        fails += wb != 0;
    }
    {
        int render_test_ws_texgen(void);
        int wt = render_test_ws_texgen();
        printf("selftest widescreen screen-space textures: %s (%d wrong of 6: screen copy corrected b=0.5, shadow map untouched, TP-like near-constant-q shadow untouched (02 #319), off, ortho, CPU texgen s' = 3/4 s + 1/8 q)\n", wt ? "FAIL" : "PASS", wt);
        fails += wt != 0;
    }
    {
        int render_test_tmem_preload(void), render_test_color_texgen(void);
        int tp = render_test_tmem_preload(), ct = render_test_color_texgen();
        printf("selftest tmem preload: %s (%d wrong of 4: one bank from TMEM not RAM, preloaded again, not preloaded = RAM, RGBA8 two banks)\n", tp ? "FAIL" : "PASS", tp);
        printf("selftest colour texgen: %s (%d wrong of 2: texcoord = lit colour, not the vertex colour)\n", ct ? "FAIL" : "PASS", ct);
        int render_test_tmem_log(void);
        int tl = render_test_tmem_log();
        printf("selftest tmem write log: %s (%d wrong of 5: unchanged after a write elsewhere (skipped), same lines preloaded again, an overlapping preload, the log wrapped)\n", tl ? "FAIL" : "PASS", tl);
        fails += tl != 0;
        fails += (tp != 0) + (ct != 0);
        int render_test_nbt_gpu(void);
        int nb = render_test_nbt_gpu();
        printf("selftest binormals on the GPU: %s (%d wrong of 7: direct / one-index NBT yes, three-index / plain normal / tc 4-7 used / no normal no)\n", nb ? "FAIL" : "PASS", nb);
        fails += nb != 0;
        int render_test_texcache(void);
        int tc = render_test_texcache();
        printf("selftest texture cache: %s (%d wrong of 3: 1500 textures decoded once, all still cached the next frame, the cache not full)\n", tc ? "FAIL" : "PASS", tc);
        fails += tc != 0;
    }
    {
        int render_test_split_pictures(void);
        int sp = render_test_split_pictures();
        printf("selftest split pictures: %s (%d wrong: whole pictures untouched, parts put together and shown when complete, scratch copies hidden, back-to-back buffers, letterbox, scissor offset)\n", sp ? "FAIL" : "PASS", sp);
        fails += sp != 0;
    }
    {
        int render_test_layered_pictures(void);
        int lp = render_test_layered_pictures();
        printf("selftest layered pictures: %s (bits wrong %d: 1 one copy per picture, 2 one buffer, 4 four layers, 8 a short picture, "
               "16 the VI's turn, 32 more layers, 64 one buffer drawn over, 128 scratch copies)\n", lp ? "FAIL" : "PASS", lp);
        fails += lp != 0;
    }
    {
        int gx_pe_wait_test(void);
        int ok = gx_pe_wait_test();
        printf("selftest finished-picture wait: %s (counted while the game is idle or spins on the token register, and only until the GX thread reached the event)\n",
               ok ? "PASS" : "FAIL");
        fails += !ok;
    }
    {
        int render_test_xfb_view(void);
        int xv = render_test_xfb_view();
        printf("selftest xfb view: %s (%d wrong of 6: 640x480 unchanged, 608x448 full width, 640x448 centred; SCALING stretch, integer, integer too small)\n", xv ? "FAIL" : "PASS", xv);
        fails += xv != 0;
    }
    {
        int render_test_projected_texcoords(void);
        int pq = render_test_projected_texcoords();
        printf("selftest projected texcoords: %s (%d wrong of 3: flags, projected = screen position, plain unchanged)\n", pq ? "FAIL" : "PASS", pq);
        fails += pq != 0;
    }
    {
        int render_test_qoi(const char *path);
        char qp[64]; snprintf(qp, sizeof qp, "/tmp/gxreplay_qoi_%d.qoi", (int)getpid());
        int qb = render_test_qoi(qp); remove(qp);
        printf("selftest snapshot file: %s (%d of 40960 pixels decode differently)\n", qb ? "FAIL" : "PASS", qb);
        fails += qb != 0;
    }
    {
        int render_test_post_transform(void);
        int pb = render_test_post_transform();
        printf("selftest post transform: %s (%d wrong of 4: plain, normalize, colour texgen untouched, off)\n", pb ? "FAIL" : "PASS", pb);
        fails += pb != 0;
    }


    {
        int mbad = 0;
        g_mem[0x1000] = 0xAB; g_mem[0x01001000] = 0xAB; g_lockedcache[0x1000] = 0xCD;
        for (u32 hi = 0; hi < 256; hi++) {
            u32 a = hi << 24 | 0x1000;
            int ram = hi == 0x00 || hi == 0x01 || hi == 0x80 || hi == 0x81 || hi == 0xC0 || hi == 0xC1;
            u32 want = ram ? 0xAB : (hi >> 4) == 0xE ? 0xCD : 0;
            if (rd8(a) != want || (rd32(a) >> 24) != want) { if (mbad++ < 3) printf("  memory map: %08x reads %02x, want %02x\n", a, rd8(a), want); }
        }
        wr8(0x40001000u, 0x11); wr8(0xC1001000u - 0x01000000u, 0x22);
        if (g_mem[0x1000] != 0x22) mbad++;
        wr32(0xE0001000u, 0x12345678u); wr16(0xE0001004u, 0x9ABC); wr8(0xE0001006u, 0xDE);
        if (g_lockedcache[0x1000] != 0x12 || g_lockedcache[0x1003] != 0x78 || g_lockedcache[0x1004] != 0x9A ||
            g_lockedcache[0x1006] != 0xDE || rd32(0xE0001000u) != 0x12345678u) mbad++;
        printf("selftest memory map: %s (%d of 256 address ranges wrong)\n", mbad ? "FAIL" : "PASS", mbad);
        fails += mbad != 0;
    }

    int render_test_vertex_paths(int cases);
    int vbad = render_test_vertex_paths(3000);
    printf("selftest vertex paths: %s (%d of 3000 random formats differ)\n", vbad ? "FAIL" : "PASS", vbad);
    fails += vbad != 0;

    {   void hwcov(int, u32, u32); int unimpl_seen(const char *); int hwnote_seen(const char *);
        int bad = 0; char w[200] = "";
        hwcov(3, 0xCC000002u, 0x37); hwcov(3, 0xCC000002u, 0x15);
        hwcov(2, 0x1012, 1); hwcov(2, 0x1050, 0x3D);
        hwcov(0, 0x00, 0x044c13);
        hwcov(0, 0x10, 0x06c200);
        if (unimpl_seen("CP control") || unimpl_seen("texture post-transform") || unimpl_seen("indirect textures")
            || hwnote_seen("indirect texture LOD"))
            { bad = 1; snprintf(w, sizeof w, "false report on a harmless setting"); }
        hwcov(2, 0x1051, 0x03);
        hwcov(0, 0x11, 0x06c200 | 1 << 19);
        hwcov(0, 0xE8, 0x696);
        hwcov(3, 0xCC000002u, 0x77);

        if (!bad && !(!unimpl_seen("texture post-transform") && hwnote_seen("indirect texture LOD") && !hwnote_seen("fog range") && unimpl_seen("CP control")))
            { bad = 1; snprintf(w, sizeof w, "post reported %d (want 0) indirect lod %d fog %d cp %d", unimpl_seen("texture post-transform"),
                                hwnote_seen("indirect texture LOD"), hwnote_seen("fog range"), unimpl_seen("CP control")); }
        printf("selftest hardware watch: %s (unemulated features named, harmless settings quiet)%s%s\n", bad ? "FAIL" : "PASS", bad ? ": " : "", w);
        fails += bad;
    }


    {
        void ram_xfb_field(u32, u32, u32, u32); void ram_xfb_reset(void); const u8 *ram_xfb_last(int *, int *);
        extern unsigned g_xfb_copies; extern unsigned long long g_ram_xfb_frames;
        int bad = 0; char w[200] = "";
        const u32 XFB = 0x00500000;
        const u32 VTRDCR = (0x0F06u << 16) | 0x0001u;
        const u32 PIC = (0x2850u << 16) | 0x10F9u;
        const u32 TOP = XFB, BOT = XFB + 1280;
        ram_xfb_reset();
        for (u32 y = 0; y < 480; y++)
            for (u32 x = 0; x < 640; x += 2) { u8 *q = g_mem + XFB + y * 1280 + x * 2; q[0] = 16; q[1] = 128; q[2] = 16; q[3] = 128; }

        for (int f = 0; f < 60; f++) { g_vi_fields++; __atomic_add_fetch(&g_xfb_copies, 1, __ATOMIC_SEQ_CST); g_mem[XFB + 4 * f] ^= 0x40;
                                       ram_xfb_field(VTRDCR, PIC, TOP, BOT); }
        unsigned long long a = g_ram_xfb_frames;

        for (int f = 0; f < 60; f++) g_mem[XFB + 4 * f] = 16;
        for (int f = 0; f < 40; f++) { g_vi_fields++; ram_xfb_field(VTRDCR, PIC, TOP, BOT); }
        unsigned long long b = g_ram_xfb_frames;

        for (u32 y = 0; y < 480; y++)
            for (u32 x = 0; x < 640; x += 2) { u8 *q = g_mem + XFB + y * 1280 + x * 2;
                if (x >= 320) { q[0] = 16; q[1] = 128; q[2] = 16; q[3] = 128; }
                else if (y & 1) { q[0] = 81; q[1] = 90; q[2] = 81; q[3] = 240; } else { q[0] = 235; q[1] = 128; q[2] = 235; q[3] = 128; } }
        g_vi_fields++; ram_xfb_field(VTRDCR, PIC, TOP, BOT);
        unsigned long long c = g_ram_xfb_frames;
        int pw = 0, ph = 0; const u8 *px = ram_xfb_last(&pw, &ph);
        int row0w = px && px[0] > 240 && px[1] > 240 && px[2] > 240;
        int row1r = px && px[640 * 4] > 200 && px[640 * 4 + 1] < 40 && px[640 * 4 + 2] < 40;
        int blk = px && px[400 * 4] <= 1 && px[400 * 4 + 1] <= 1 && px[400 * 4 + 2] <= 1;

        g_vi_fields++; ram_xfb_field(VTRDCR, PIC, TOP, BOT);
        unsigned long long d = g_ram_xfb_frames;
        g_mem[XFB] ^= 1; g_vi_fields++; ram_xfb_field((0x0006u << 16) | 1, PIC, TOP, BOT);
        unsigned long long e = g_ram_xfb_frames;
        if (a || b || c != 1 || pw != 640 || ph != 480 || !row0w || !row1r || !blk || d != 1 || e != 1) {
            bad = 1; snprintf(w, sizeof w, "while copying %llu, unchanged %llu, written %llu (%dx%d, line 0 white %d, line 1 red %d, black %d), same again %llu, VISetBlack %llu",
                              a, b, c, pw, ph, row0w, row1r, blk, d, e);
        }
        printf("selftest picture from RAM: %s (not while copying, only when changed, fields put together, VISetBlack)%s%s\n",
               bad ? "FAIL" : "PASS", bad ? ": " : "", w);
        fails += bad;
    }




    {
        u32 gx_efb_peek(u32);
        int bad = 0; char w[200] = "";
        const u32 TEX = 0x00600000;
        for (int y = 0; y < 8; y++) for (int x = 0; x < 8; x++)
            g_mem[TEX + ((y / 4) * 1 + x / 8) * 32 + (y % 4) * 8 + x % 8] = (x == 6 && y == 2) ? 0xF0 : 0x40;
        u32 res[2] = {0, 0};
        for (int pass = 0; pass < 2; pass++) {
            u8 b[512]; int n = 0;
            #define B8(x) (b[n++] = (u8)(x))
            #define B32(x) do { u32 _v = (x); B8(_v >> 24); B8(_v >> 16); B8(_v >> 8); B8(_v); } while (0)
            #define F32(x) do { float _f = (x); u32 _u; memcpy(&_u, &_f, 4); B32(_u); } while (0)
            #define BP(r, v) do { B8(0x61); B32((u32)(r) << 24 | ((v) & 0xFFFFFFu)); } while (0)
            B8(0x08); B8(0x50); B32(1u << 9);
            B8(0x08); B8(0x60); B32(1u);
            B8(0x08); B8(0x70); B32(1u | 4u << 1 | 1u << 21 | 4u << 22);
            B8(0x08); B8(0x80); B32(0); B8(0x08); B8(0x90); B32(0);
            B8(0x08); B8(0x30); B32(60u << 6); B8(0x08); B8(0x40); B32(0);
            B8(0x10); B32(1u << 16 | 0x1018); B32(60u << 6); B32(0);
            B8(0x10); B32(11u << 16 | 0x0000);
            for (int i = 0; i < 12; i++) F32(i % 5 == 0 ? 1.0f : 0.0f);
            B8(0x10); B32(7u << 16 | 0x00F0);
            for (int i = 0; i < 8; i++) F32(i == 0 || i == 5 ? 1.0f : 0.0f);
            B8(0x10); B32(6u << 16 | 0x1020);
            F32(2.0f / 640); F32(-1.0f); F32(-2.0f / 480); F32(1.0f); F32(0.0f); F32(-0.5f); B32(1);
            B8(0x10); B32(5u << 16 | 0x101A);
            F32(320.0f); F32(-240.0f); F32(16777215.0f); F32(662.0f); F32(582.0f); F32(16777215.0f);
            B8(0x10); B32(0u << 16 | 0x1009); B32(0);
            B8(0x10); B32(0u << 16 | 0x1012); B32(0);
            B8(0x10); B32(1u << 16 | 0x103F); B32(1); B32(5u << 7);
            B8(0x10); B32(0u << 16 | 0x1050); B32(0);
            BP(0x00, 1u | 0u << 4 | 0u << 10);
            BP(0x20, 342u << 12 | 342u); BP(0x21, (342u + 479) << 12 | (342u + 639)); BP(0x59, 171u << 10 | 171u);
            BP(0x40, 0); BP(0x41, 0x18); BP(0x43, 0); BP(0xF3, 7u << 16 | 7u << 19);
            BP(0xF6, 0x4); BP(0xF7, 0xE);
            BP(0x28, 0x40 | 7u << 7);
            BP(0xC0, 15u << 12 | 15u << 8 | 15u << 4 | 8u | 1u << 19);
            BP(0xC1, 7u << 13 | 7u << 10 | 7u << 7 | 4u << 4 | 1u << 19);
            BP(0x80, 0x5); BP(0x84, 0); BP(0x88, 7u | 7u << 10 | 1u << 20); BP(0x94, TEX >> 5);
            if (pass == 0) { BP(0x30, 0); BP(0x31, 0); }
            else { BP(0x30, 7); BP(0x31, 7); }
            float s = pass == 0 ? 6.5f : 6.5f / 8, t = pass == 0 ? 2.5f : 2.5f / 8;
            B8(0x80); B8(0); B8(4);
            float q[4][2] = {{100, 100}, {120, 100}, {120, 120}, {100, 120}};
            for (int v = 0; v < 4; v++) { F32(q[v][0]); F32(q[v][1]); F32(0.0f); F32(s); F32(t); }
            #undef BP
            #undef B8
            #undef B32
            #undef F32
            gx_replay(b, (u32)n);
            res[pass] = gx_efb_peek(0xC8000000u | 110u << 12 | 110u << 2) & 0xFFFFFF;
        }
        if (res[0] != 0xF0F0F0u || res[1] != 0xF0F0F0u) {
            bad = 1; snprintf(w, sizeof w, "texel units %06x, normalized %06x (want f0f0f0 both; 404040 = the wrong texel)", res[0], res[1]);
        }
        printf("selftest texture coordinate scale: %s (setup-unit size 1 = texel coordinates, size = texture = normalized)%s%s\n",
               bad ? "FAIL" : "PASS", bad ? ": " : "", w);
        fails += bad;
    }


    if (!getenv("GPU")) {
        u32 gx_efb_peek(u32); void render_efb_set_for_test(int, int, const u8 *, float);
        int bad = 0; char w[200] = "";
        const u8 c1[4] = {0x12, 0x34, 0x56, 0x78}, c2[4] = {0xAA, 0xBB, 0xCC, 0xDD};
        render_efb_set_for_test(383, 16, c1, 0.25f);
        render_efb_set_for_test(16, 383, c2, 1.0f);
        u32 keep43 = g_bp[0x43];
        g_bp[0x43] = (g_bp[0x43] & ~7u) | 0;
        u32 a = gx_efb_peek(0xC8000000u | 16u << 12 | 383u << 2), b = gx_efb_peek(0xC8000000u | 383u << 12 | 16u << 2);
        u32 za = gx_efb_peek(0xC8400000u | 16u << 12 | 383u << 2), zb = gx_efb_peek(0xC8400000u | 383u << 12 | 16u << 2);
        g_bp[0x43] = (g_bp[0x43] & ~7u) | 1;
        u32 a6 = gx_efb_peek(0xC8000000u | 16u << 12 | 383u << 2);
        u32 off = gx_efb_peek(0xC8000000u | 600u << 12 | 700u << 2);
        g_bp[0x43] = keep43;
        if (a != 0xFF123456u || b != 0xFFAABBCCu || za != 0x400000u || zb != 0xFFFFFFu || a6 != 0x78123456u || off) {
            bad = 1; snprintf(w, sizeof w, "colour %08x %08x (want ff123456 ffaabbcc), depth %06x %06x (want 400000 ffffff), RGBA6 %08x, outside %08x", a, b, za, zb, a6, off);
        }
        printf("selftest EFB peek: %s (colour, depth, alpha by pixel format, coordinates)%s%s\n", bad ? "FAIL" : "PASS", bad ? ": " : "", w);
        fails += bad;
    }




    {
        u32 render_efb_peek(u32); void render_efb_peek_late(u32); void render_peeks_poll(void); int render_peeks_pending(void);
        int gx_peek_lookup(int, int, int, u32 *); void gx_peek_forget(void); void gx_test_peek_late(int); void gx_peek_answer(int, int, int, u32);
        int bad = 0; char w[300] = ""; u32 v = 0;
        u32 ze = 0, ce = 0, zl = 1, cl = 1; int landed = 1, kinds = 1;
        if (getenv("GPU")) {
            u32 k40 = g_bp[0x40], k41 = g_bp[0x41], k49 = g_bp[0x49], k4a = g_bp[0x4A], k4f = g_bp[0x4F], k50 = g_bp[0x50], k51 = g_bp[0x51];
            gx_test_bp(0x40000000u | 0x17); gx_test_bp(0x41000000u | (k41 & 0xFFFFE7) | 0x18);
            gx_test_bp(0x49000000u | 0); gx_test_bp(0x4A000000u | (127 << 10) | 127);
            gx_test_bp(0x4F000000u | (0x40 << 8) | 0x10); gx_test_bp(0x50000000u | (0x20 << 8) | 0x30); gx_test_bp(0x51000000u | 0x123456);
            gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
            const u32 ZA = 0xC8400000u | 60u << 12 | 50u << 2, CA = 0xC8000000u | 60u << 12 | 50u << 2;
            gx_test_peek_late(0);
            ze = render_efb_peek(ZA); ce = render_efb_peek(CA);
            gx_test_peek_late(1); gx_peek_forget();
            render_efb_peek_late(ZA); render_efb_peek_late(CA);
            for (int i = 0; render_peeks_pending() && i < 5000; i++) { render_peeks_poll(); usleep(1000); }
            landed = !render_peeks_pending() && gx_peek_lookup(50, 60, 1, &zl) && gx_peek_lookup(50, 60, 0, &cl);
            gx_peek_forget(); render_efb_peek_late(ZA);
            for (int i = 0; render_peeks_pending() && i < 5000; i++) { render_peeks_poll(); usleep(1000); }
            kinds = gx_peek_lookup(50, 60, 1, &v) && !gx_peek_lookup(50, 60, 0, &v);


            int far_ok = 1; u32 far_l = 0, far_e = 0;
            static const u32 zs[2] = {0xFF715Bu, 0xFFFFFFu};
            for (int k = 0; k < 2; k++) {
                gx_test_bp(0x51000000u | zs[k]); gx_test_bp(0x52000000u | (1 << 11) | (1 << 14));
                gx_test_peek_late(0); far_e = render_efb_peek(ZA);
                gx_test_peek_late(1); gx_peek_forget(); render_efb_peek_late(ZA);
                for (int i = 0; render_peeks_pending() && i < 5000; i++) { render_peeks_poll(); usleep(1000); }
                far_l = ~0u; gx_peek_lookup(50, 60, 1, &far_l);
                if (far_l != far_e || (k == 1 && far_e != 0xFFFFFFu) || (k == 0 && (far_e < 0xFF715Au || far_e > 0xFF715Cu))) { far_ok = 0; break; }
            }
            gx_test_bp(0x40000000u | (k40 & 0xFFFFFF)); gx_test_bp(0x41000000u | (k41 & 0xFFFFFF)); gx_test_bp(0x49000000u | (k49 & 0xFFFFFF));
            gx_test_bp(0x4A000000u | (k4a & 0xFFFFFF)); gx_test_bp(0x4F000000u | (k4f & 0xFFFFFF)); gx_test_bp(0x50000000u | (k50 & 0xFFFFFF));
            gx_test_bp(0x51000000u | (k51 & 0xFFFFFF));
            if (!landed || zl != ze || cl != ce || ze != 0x123456u || (ce & 0xFFFFFF) != 0x102030u || !kinds || !far_ok) {
                bad = 1; snprintf(w, sizeof w, "landed %d: depth %06x (exact %06x, want 123456), colour %08x (exact %08x, want ..102030), kinds apart %d, near / at the far plane %d (late %06x, exact %06x)",
                                  landed, zl, ze, cl, ce, kinds, far_ok, far_l, far_e);
            }
        }
        gx_test_peek_late(1); gx_peek_forget();
        gx_peek_answer(100, 100, 1, 0x111111); gx_peek_answer(140, 100, 1, 0x222222);
        int nearest = gx_peek_lookup(110, 100, 1, &v) && v == 0x111111 && gx_peek_lookup(130, 100, 1, &v) && v == 0x222222;
        int reach = gx_peek_lookup(600, 500, 1, &v) && v == 0x222222;
        int apart = !gx_peek_lookup(100, 100, 0, &v);
        usleep(60000);
        gx_peek_answer(115, 100, 1, 0x333333);
        int newer = gx_peek_lookup(100, 100, 1, &v) && v == 0x333333;
        usleep(300000);
        int aged = !gx_peek_lookup(100, 100, 1, &v);
        gx_test_peek_late(0); gx_peek_forget();
        if (!nearest || !reach || !newer || !aged || !apart) {
            bad = 1; size_t l = strlen(w); snprintf(w + l, sizeof w - l, " table: nearest %d, any distance %d, 60 ms newer beats 15 px nearer %d, gone after 0.25 s %d, depth / colour apart %d", nearest, reach, newer, aged, apart);
        }
        { int gx_peek_auto_selftest(char *, int); char aw[300]; int ab = gx_peek_auto_selftest(aw, sizeof aw);
          printf("selftest auto peek: %s (%s)\n", ab ? "FAIL" : "PASS", aw); fails += ab; }
        printf("selftest late peek: %s (%sthe earlier answer of the same kind nearest in place and time, at any distance, none after 0.25 s)%s%s\n",
               bad ? "FAIL" : "PASS", getenv("GPU") ? "a read started without waiting lands with the exact depth and colour; " : "", bad ? ": " : "", w);
        fails += bad;
    }
    {











        void gx_set_pipe_fast(int on); unsigned long long gx_test_prims(void); void gx_test_pipe_state(u32 *o);
        extern unsigned long long g_gx_fast_cmds, g_gx_fast_bursts, g_cp_bp_hits; void gx_cp_kick(void);
        {
            int gx_test_pipe_fast(void); int on = gx_test_pipe_fast();
            printf("selftest fifo fast path on by default: %s (GX_PIPE_FAST unset -> %d)\n", on == 1 ? "PASS" : "FAIL", on);
            fails += on != 1;
        }
        void gx_set_parse_fast(int v); extern unsigned long long g_gx_parse_skips, g_gx_parse_mismatch;
        enum { NM = 6 };
        for (int sc = 1; sc <= 2; sc++) {
        unsigned long long mis0 = g_gx_parse_mismatch;
        u8 *ram[NM]; u32 r3014[NM], r34[NM], r38[NM], xf[NM][300], bp4f[NM], vcd[NM], st[NM][9]; u32 bpmid[NM]; unsigned long long pr[NM], fc[NM], fb[NM], bh[NM], sum[NM], cw[NM], nw[NM], nm[NM], ps[NM];
        unsigned long long pr0 = gx_test_prims();
        void gx_set_store_direct(int v); extern unsigned long long g_gx_cached_writes, g_gx_direct_stale; extern u64 g_rr_gx_sum;
        unsigned long long stale0 = g_gx_direct_stale;




        for (int mode = 0; mode < NM; mode++) {
            st_mode = mode == 4 ? 2 : mode == 5 ? 1 : mode; gx_set_pipe_fast(mode != 0); gx_set_store_direct(mode == 3 ? 2 : 1);
            gx_set_parse_fast(mode >= 4 ? 1 : mode == 3 ? 2 : 0); unsigned long long ps0 = g_gx_parse_skips;
            g_rr_gx_sum = 0; unsigned long long sum0 = 0, cw0 = g_gx_cached_writes, w0 = st_writes;
            { void gx_fifo_reset(void); gx_fifo_reset(); }
            gx_gather_reset(); g_bp[0x4F] = 0; g_cp[0x50] = 0; g_cp[0x60] = 0;
            memset(g_mem + 0x00200000, 0xCD, 0x10000);
            g_cp_ctrl_written = 1;
            u32 fsz = sc == 1 ? 0x8000 : 0x400;
            regs[0x300C / 4] = 0x00200000; regs[0x3010 / 4] = 0x00200000 + fsz - 4; regs[0x3014 / 4] = 0x00200000;
            regs[0x34 / 4] = regs[0x38 / 4] = 0x00000020; regs[0x30 / 4] = 0;
            regs[0x20 / 4] = 0x00000020; regs[0x24 / 4] = ((fsz - 4) << 16) | 0x0020;
            regs[0x3C / 4] = 0x02000020;
            regs[0] = 0x11;
            POKED();
            unsigned long long fc0 = g_gx_fast_cmds, fb0 = g_gx_fast_bursts, bh0 = g_cp_bp_hits;


            for (u32 i = 0; i < 300; i++) {
                u32 v = 0x3F800000u + i * 0x1111u;
                if (sc == 2 && i == 20) { regs[0] = 0x13; POKED(); gx_cp_kick(); }
                if (sc == 2 && i == 150) {
                    u32 c0 = regs[0];
                    regs[0] = c0 & ~1u; POKED();
                    for (int k = 0; k < 40; k++) PW(0, 1);
                    regs[0] = c0; POKED();
                }
                if (sc == 2 && i == 200) { regs[0] = 0x11; POKED(); gx_cp_kick(); }
                if (i % 150 == 0) { PW(0x10, 1); PW((149u << 16) | i, 4); }
                if (i % 3 == 0) PW(v, 4);
                else if (i % 3 == 1) { PW(v >> 16, 2); PW(v & 0xFFFF, 2); }
                else { for (int k = 3; k >= 0; k--) PW((v >> (8 * k)) & 0xFF, 1); }
            }
            PW(0x61, 1); PW(0x4F0A0B0Cu, 4);
            PW(0x08, 1); PW(0x50, 1); PW(0x00000200u, 4);
            PW(0x08, 1); PW(0x70, 1); PW(0x00000009u, 4);
            PW(0x90, 1); PW(200, 2);
            for (u32 i = 0; i < 600; i++) PW(0x3F000000u + i, 4);


            PW(0x08, 1); PW(0x50, 1); PW(0x00000A00u, 4);
            PW(0x90, 1); PW(10, 2);
            for (u32 i = 0; i < 60; i++) PW(0x3E000000u + i, 4);
            PW(0x08, 1); PW(0x70, 1); PW(0x00001007u, 4);
            PW(0x90, 1); PW(10, 2);
            for (u32 i = 0; i < 45; i++) PW(0x3D000000u + i, 4);
            for (u32 i = 0; i < 40; i++) { PW(0x61, 1); PW(0x4F000000u + i, 4); }


            PW(0x614F0008u, 4); PW(0x77, 1); bpmid[mode] = g_bp[0x4F] & 0xFFFFFF;
            for (int i = 0; i < 29; i++) PW(0, 1);
            ram[mode] = malloc(0x10000); memcpy(ram[mode], g_mem + 0x00200000, 0x10000);
            r3014[mode] = regs[0x3014 / 4]; r34[mode] = regs[0x34 / 4]; r38[mode] = regs[0x38 / 4];
            for (int i = 0; i < 300; i++) xf[mode][i] = g_xf[i];
            pr[mode] = gx_test_prims(); bp4f[mode] = g_bp[0x4F] & 0xFFFFFF; vcd[mode] = g_cp[0x50];
            gx_test_pipe_state(st[mode]);
            fc[mode] = g_gx_fast_cmds - fc0; fb[mode] = g_gx_fast_bursts - fb0;
            bh[mode] = g_cp_bp_hits - bh0;
            sum[mode] = g_rr_gx_sum - sum0; cw[mode] = g_gx_cached_writes - cw0; nw[mode] = st_writes - w0;
            nm[mode] = cw[mode]; ps[mode] = g_gx_parse_skips - ps0;
        }
        int same = 1, drew = pr[0] - pr0 == 3, diffm = 0;
        for (int m = 1; m < NM; m++) {
            int sm = !memcmp(ram[0], ram[m], 0x10000) && r3014[0] == r3014[m] && r34[0] == r34[m] && r38[0] == r38[m]
                     && !memcmp(xf[0], xf[m], sizeof xf[0]) && bp4f[0] == bp4f[m] && vcd[0] == vcd[m]
                     && !memcmp(st[0], st[m], sizeof st[0]) && bh[0] == bh[m] && sum[0] == sum[m] && bpmid[0] == bpmid[m];
            if (!sm && same) diffm = m;
            same &= sm; drew &= pr[m] - pr[m - 1] == 3;
        }
        same &= bh[0] == (sc == 2) && bpmid[0] == 0x000877;
        int took = fc[1] > 40 && fb[1] > 40 && !fc[0] && !fb[0];


        unsigned long long inl = nw[2] - cw[2];
        int took2 = inl > nw[2] / 2 && cw[2] > 100 && cw[3] > nw[3] / 2 && g_gx_direct_stale == stale0;
        int M = diffm ? diffm : 1;
        int dr = -1; for (int i = 0; i < 0x10000; i++) if (ram[0][i] != ram[M][i]) { dr = i; break; }
        int dx = -1; for (int i = 0; i < 300; i++) if (xf[0][i] != xf[M][i]) { dx = i; break; }
        int ds = -1; for (int i = 0; i < 9; i++) if (st[0][i] != st[M][i]) { ds = i; break; }
        printf("selftest fifo fast path %d: %s (fast and full path leave the same RAM FIFO, pointers, XF registers, gather state; draws ran; "
               "fast path taken for %llu completed commands, %llu bursts)%s", sc, same && drew && took ? "PASS" : "FAIL", fc[1], fb[1],
               !same ? ": the fast path left something different" : !drew ? ": the draw did not run" : !took ? ": the fast path was not taken" : "");
        if (!(same && drew && took)) printf(" [mode %d: ram@%x wp %08x/%08x cp %08x/%08x %08x/%08x xf@%d bp %06x/%06x vcd %x/%x prims %llu/%llu/%llu state@%d %x/%x bp stops %llu/%llu sum %llx/%llx]", M, dr, r3014[0], r3014[M], r34[0], r34[M], r38[0], r38[M],
                                    dx, bp4f[0], bp4f[M], vcd[0], vcd[M], pr0, pr[0], pr[M], ds, ds >= 0 ? st[0][ds] : 0, ds >= 0 ? st[M][ds] : 0, bh[0], bh[M], sum[0], sum[M]);
        printf("\n");
        fails += !(same && drew && took);

        printf("selftest fifo direct path %d: %s (generated-code stores at 0xCC008000: same RAM FIFO, pointers, gather state, commands and "
               "replay checksum as gx_pipe_write; %llu of %llu writes appended inline, %llu through the cached entry; verify mode: %llu stale)%s\n",
               sc, same && drew && took2 ? "PASS" : "FAIL", inl, nw[2], cw[2], g_gx_direct_stale - stale0,
               !same ? ": the direct path left something different" : !took2 ? ": the inline append / cached entry was not taken (or a stale flag)" : "");
        fails += !(same && drew && took2);
        {

            int pok = same && drew && cw[4] + 30 < cw[2] && ps[5] > 40 && !ps[0] && !ps[1] && !ps[2] && g_gx_parse_mismatch == mis0;
            printf("selftest fifo parse prediction %d: %s (command sizes predicted instead of parsed: same RAM FIFO, pointers, gather state, "
                   "commands and replay checksum; %llu parses saved by gx.c, %llu (+ inline) with direct stores, cached-entry calls %llu -> %llu; verify: %llu mismatches)%s\n",
                   sc, pok ? "PASS" : "FAIL", ps[5], ps[4], cw[2], cw[4], g_gx_parse_mismatch - mis0,
                   !same ? ": something differs" : !(ps[5] > 40) ? ": the prediction was not used" : g_gx_parse_mismatch != mis0 ? ": the parse disagreed" : !(cw[4] + 30 < cw[2]) ? ": no first write moved inline" : "");
            fails += !pok;
        }
        for (int m = 0; m < NM; m++) free(ram[m]);
        }
        {



            void gx_set_store_direct(int v); void gx_fifo_reset(void); extern u64 g_rr_gx_sum; void gx_cp_kick(void);
            extern unsigned long long g_gx_rec_writes, g_gx_rec_bursts;
            u8 *rm[4]; u32 wp3[4], stt[4][9], xf3[4][4]; u64 sm3[4]; unsigned long long rw[4], rb[4], np[4];
            void gx_pipe_write_c(u32 val, int size);
            for (int mode = 0; mode < 4; mode++) {
                st_mode = mode >= 2 ? 2 : 1; rec_c = mode == 3; gx_set_pipe_fast(mode != 0); gx_set_store_direct(1); gx_set_parse_fast(1);
                gx_fifo_reset(); gx_gather_reset(); g_rr_gx_sum = 0;
                memset(g_mem + 0x00400000, 0xCD, 0x2000);
                g_cp_ctrl_written = 1;
                regs[0x300C / 4] = 0x00400000; regs[0x3010 / 4] = 0x00400000 + 0x1000 - 4; regs[0x3014 / 4] = 0x00400F00;
                regs[0] = 0x00;
                POKED();
                unsigned long long rw0 = g_gx_rec_writes, rb0 = g_gx_rec_bursts, p0 = gx_test_prims();
                for (u32 i = 0; i < 4; i++) { PW(0x10, 1); PW((0u << 16) | i, 4); PW(0x3F800000u + i * 0x10000u, 4); }
                for (u32 i = 0; i < 200; i++) {
                    u32 v = 0x40000000u + i * 0x01010101u;
                    if (i % 3 == 0) PW(v, 4); else if (i % 3 == 1) { PW(v >> 16, 2); PW(v & 0xFFFF, 2); } else { for (int k = 3; k >= 0; k--) PW((v >> (8 * k)) & 0xFF, 1); }
                    if (i % 4 == 0) { PW(0x61, 1); PW(0x4F000000u + i, 4); }
                }
                for (int k = 0; k < 7; k++) PW(0, 1);
                rm[mode] = malloc(0x2000); memcpy(rm[mode], g_mem + 0x00400000, 0x2000);
                wp3[mode] = regs[0x3014 / 4]; gx_test_pipe_state(stt[mode]); stt[mode][2] = 0; sm3[mode] = g_rr_gx_sum;
                rw[mode] = g_gx_rec_writes - rw0; rb[mode] = g_gx_rec_bursts - rb0;

                u32 w = wp3[mode] & 0x03FFFFFF;
                regs[0x20 / 4] = 0x00000040; regs[0x24 / 4] = (0x0FFCu << 16) | 0x0040;
                regs[0x38 / 4] = (0x0F00u << 16) | 0x0040; regs[0x34 / 4] = ((w & 0xFFFF) << 16) | (w >> 16); regs[0x30 / 4] = 0;
                regs[0] = 0x01; POKED(); gx_cp_kick();
                for (int i = 0; i < 4; i++) xf3[mode][i] = g_xf[i];
                np[mode] = gx_test_prims() - p0;
            }
            int same = 1;
            for (int m = 1; m < 4; m++) same &= !memcmp(rm[0], rm[m], 0x2000) && wp3[0] == wp3[m] && !memcmp(stt[0], stt[m], sizeof stt[0]) && sm3[0] == sm3[m] && !memcmp(xf3[0], xf3[m], sizeof xf3[0]);
            int ran = xf3[0][0] == 0x3F800000u && xf3[0][3] == 0x3F830000u && (wp3[0] & 0x03FFFFFF) < 0x00400F00;
            int took = rw[0] == 0 && rb[0] == 0 && rb[2] > 10 && rw[3] > rb[3] + 300;
            int ok = same && ran && took;
            printf("selftest fifo recording fast path: %s (unlinked multi-buffer writes: full path, gx.c entry and generated-code stores leave the same "
                   "RAM, write pointer, gather state, checksum and kicked commands; short route %llu writes + %llu bursts)%s\n",
                   ok ? "PASS" : "FAIL", rw[2], rb[2], !same ? ": something differs" : !ran ? ": the buffer did not wrap / run" : !took ? ": the short route was not taken" : "");
            if (!same) for (int m = 1; m < 4; m++) printf("  mode %d: ram %s wp %08x/%08x sum %llx/%llx xf0 %08x/%08x st %d xf %d\n", m, memcmp(rm[0], rm[m], 0x2000) ? "DIFF" : "same", wp3[0], wp3[m],
                                                      (unsigned long long)sm3[0], (unsigned long long)sm3[m], xf3[0][0], xf3[m][0],
                                                      ({ int d = -1; for (int i = 0; i < 9; i++) if (stt[0][i] != stt[m][i]) { d = i; printf("[st%d %x/%x] ", i, stt[0][i], stt[m][i]); break; } d; }),
                                                      memcmp(xf3[0], xf3[m], sizeof xf3[0]) != 0);
            fails += !ok;
            for (int m = 0; m < 4; m++) free(rm[m]);
            rec_c = 0;
        }
        {

            void gx_set_store_direct(int v); extern unsigned long long g_gx_direct_stale; void gx_fifo_reset(void);
            gx_set_pipe_fast(1); gx_set_store_direct(2); gx_fifo_reset(); gx_gather_reset();
            regs[0x300C / 4] = 0x00200000; regs[0x3010 / 4] = 0x00200000 + 0x8000 - 4; regs[0x3014 / 4] = 0x00200000;
            regs[0x34 / 4] = regs[0x38 / 4] = 0x00000020; regs[0x30 / 4] = 0; regs[0] = 0x11;
            st_mode = 3; unsigned long long s0 = g_gx_direct_stale;
            for (int i = 0; i < 6; i++) PW(0, 1);
            regs[0x3014 / 4] = 0x00200100;
            PW(0, 1);
            int ok = g_gx_direct_stale == s0 + 1;
            printf("selftest fifo direct path verify: %s (a register changed without clearing the cached flag is reported: %llu)\n",
                   ok ? "PASS" : "FAIL", g_gx_direct_stale - s0);
            fails += !ok;
            gx_set_store_direct(1); st_mode = 0;
        }
        {
            extern u32 g_gx_parse_test_bias; extern unsigned long long g_gx_parse_mismatch; void gx_fifo_reset(void); void gx_set_store_direct(int v);
            gx_set_pipe_fast(1); gx_set_store_direct(1); gx_set_parse_fast(2); gx_fifo_reset(); gx_gather_reset();
            regs[0x300C / 4] = 0x00200000; regs[0x3010 / 4] = 0x00200000 + 0x8000 - 4; regs[0x3014 / 4] = 0x00200000;
            regs[0x34 / 4] = regs[0x38 / 4] = 0x00000020; regs[0x30 / 4] = 0; regs[0] = 0x11;
            st_mode = 1; unsigned long long m0 = g_gx_parse_mismatch;
            PW(0x61, 1); PW(0x4F000001u, 4);
            unsigned long long m1 = g_gx_parse_mismatch;
            g_gx_parse_test_bias = 1; PW(0x61, 1); PW(0x4F000002u, 4); g_gx_parse_test_bias = 0;
            int ok = m1 == m0 && g_gx_parse_mismatch == m0 + 1;
            printf("selftest fifo parse verify: %s (GX_PARSE_VERIFY reports a wrong command-size prediction: %llu, a right one: %llu)\n",
                   ok ? "PASS" : "FAIL", g_gx_parse_mismatch - m1, m1 - m0);
            fails += !ok; g_gx_parse_mismatch = m0; st_mode = 0;
        }
        gx_set_pipe_fast(1); gx_set_parse_fast(1);
        regs[0] = 0; regs[0x300C / 4] = regs[0x3010 / 4] = regs[0x3014 / 4] = 0; regs[0x34 / 4] = regs[0x38 / 4] = 0;
        regs[0x20 / 4] = regs[0x24 / 4] = regs[0x3C / 4] = 0;
    }
    printf("selftest: %s\n", fails ? "FAIL" : "PASS");
    return fails ? 1 : 0;
}

int main(int argc, char **argv) {
    { extern int g_vtx_defer_static; g_vtx_defer_static = 1; }
    setenv("RENDER_ALL", "1", 1);
    if (argc == 2 && !strcmp(argv[1], "--selftest")) return selftest();
    if (argc < 3) { fprintf(stderr, "usage: %s capture.gxc out.png\n", argv[0]); return 1; }

    size_t L = strlen(argv[1]);
    int gz = L > 3 && !strcmp(argv[1] + L - 3, ".gz");
    FILE *f;
    if (gz) { char cmd[4200]; snprintf(cmd, sizeof cmd, "gzip -dc '%s'", argv[1]); f = popen(cmd, "r"); }
    else f = fopen(argv[1], "rb");
    if (!f) { perror(argv[1]); return 1; }
    u32 hdr[4];
    if (fread(hdr, sizeof hdr, 1, f) != 1 || hdr[0] != 0x47584331) { fprintf(stderr, "bad capture\n"); return 1; }
    g_mem = calloc(1, 0x02000000);
    void *rs = malloc(hdr[1]);
    u8 *cmds = malloc(hdr[3] ? hdr[3] : 1);
    if (fread(g_cp, sizeof g_cp, 1, f) != 1 || fread(g_bp, sizeof g_bp, 1, f) != 1 || fread(g_xf, sizeof g_xf, 1, f) != 1 ||
        fread(rs, hdr[1], 1, f) != 1 || fread(g_mem, hdr[2], 1, f) != 1 || fread(cmds, 1, hdr[3], f) != hdr[3]) {
        fprintf(stderr, "truncated capture\n"); return 1;
    }
    if (gz) pclose(f); else fclose(f);
    render_init();
    render_load_state(rs);
    void mdump_start_now(void), mdump_finish(void);
    if (getenv("DRAW_LIMIT")) { extern u32 g_draw_limit; g_draw_limit = (u32)atol(getenv("DRAW_LIMIT")); }
    if (getenv("MODELDUMP_FILE")) mdump_start_now();



    if (getenv("XF_FUZZ")) {
        extern u32 g_xf_ctl_or; extern unsigned g_xf_gen;
        unsigned seed = (unsigned)atoi(getenv("XF_FUZZ")) * 2654435761u + 12345;
        #define RND() (seed = seed * 1103515245u + 12345u, (seed >> 8) & 0xFFFF)
        for (int li = 4; li < 8; li++) {
            u32 *L = &g_xf[0x600 + 16 * li];
            float f[12] = {1, 0, 0, 1, 0.002f * (RND() % 8), 0, (float)((int)(RND() % 400) - 200), (float)((int)(RND() % 400) - 200),
                           (float)(-(int)(RND() % 400)), 0, 0, -1};
            float ca[3] = {1, 0, 0};
            L[3] = (RND() << 16 | RND()) | 0xFF;
            memcpy(&L[4], ca, 12); memcpy(&L[7], &f[3], 12); memcpy(&L[10], &f[6], 12); memcpy(&L[13], &f[9], 12);
        }
        #undef RND
        g_xf_ctl_or = 0x7800;
        for (int r = 0x100E; r <= 0x1011; r++) g_xf[r] |= 0x7800;
        g_xf_gen++;
    }

    int rep = getenv("REPLAY_REPEAT") ? atoi(getenv("REPLAY_REPEAT")) : 1;
    struct timespec t0, t1, c0, c1; clock_gettime(CLOCK_MONOTONIC, &t0); clock_gettime(CLOCK_THREAD_CPUTIME_ID, &c0);



    if (getenv("VIA_PIPE")) {
        void gx_thread_stop(void);
        regs[0] = 0x11; g_cp_ctrl_written = 1;
        regs[0x300C >> 2] = regs[0x3010 >> 2] = regs[0x3014 >> 2] = 0;
        if (getenv("VIA_PIPE_FIFO")) {


            regs[0x300C >> 2] = 0x01780000; regs[0x3010 >> 2] = 0x017FFFFC; regs[0x3014 >> 2] = 0x01780000;
            regs[0x34 >> 2] = regs[0x38 >> 2] = 0x00000178; regs[0x30 >> 2] = 0;
        }
        for (int i = 0; i < rep; i++) {
            u32 k = 0;
            for (; k + 4 <= hdr[3]; k += 4) gx_pipe_write((u32)cmds[k] << 24 | cmds[k + 1] << 16 | cmds[k + 2] << 8 | cmds[k + 3], 4);
            for (; k < hdr[3]; k++) gx_pipe_write(cmds[k], 1);
        }

        unsigned long long cp_hash = 1469598103934665603ull;
        { void gx_sync(void); gx_sync();
          for (u32 i = 0; i < 0x01800000u; i += 8) { unsigned long long v; memcpy(&v, g_mem + i, 8); cp_hash = (cp_hash ^ v) * 1099511628211ull; } }
        printf("[pipe] CP status read: RAM %016llx\n", cp_hash);


        { void gx_pe_flush(void); gx_pe_flush(); }
        regs[0x1008 >> 2] = 0x2;
        for (u32 v = 1; v <= 3000; v++) { gx_pipe_write(0x61u << 24 | 0x4Fu << 16 | (v >> 8), 4); gx_pipe_write(v & 0xFF, 1); }
        gx_pipe_write(0x61u << 24 | 0x45u << 16, 4); gx_pipe_write(0x02, 1);


        int deferred = !pe_raised;
        { void gx_pe_deliver(int n); int gx_pe_async(void); unsigned long long spins = 0;
          while (!pe_raised && spins < 2000000000ull) { gx_pe_deliver(-1); spins++; }
          if (!gx_pe_async() && getenv("GX_PE_ASYNC")) deferred = 1; }
        int pe_ok = pe_raised == 1 && pe_seen_4f == 3000 && deferred;
        printf("[pipe] draw-done write returned before the GPU got there: %s\n", deferred ? "yes" : "NO");
        printf("[pipe] draw-done after 3000 commands: interrupt %s, the GPU had executed %u of 3000 -> %s (RAM %016llx)\n",
               pe_raised ? "raised" : "NOT raised", pe_seen_4f, pe_ok ? "PE sync PASS" : "PE sync FAIL", pe_ram_hash);





        if (getenv("PEEK_TEST")) {
            u32 gx_efb_peek(u32), gx_efb_peek_exact(u32); int gx_peek_lookup(int, int, int, u32 *); void gx_peek_forget(void);
            void gx_test_peek_late(int); void gx_queue_tick(void); extern unsigned long long g_efb_peeks_late;
            #define PW(reg, val) do { u32 _v = (val); gx_pipe_write(0x61u << 24 | (u32)(reg) << 16 | (_v >> 8 & 0xFFFF), 4); gx_pipe_write(_v & 0xFF, 1); } while (0)
            #define NOW_MS() ({ struct timespec _t; clock_gettime(CLOCK_MONOTONIC, &_t); _t.tv_sec * 1e3 + _t.tv_nsec / 1e6; })
            PW(0x40, 0x17); PW(0x41, 0x18);
            PW(0x49, 0); PW(0x4A, (127 << 10) | 127);
            PW(0x4F, 0x4010); PW(0x50, 0x2030); PW(0x51, 0x123456);
            PW(0x52, (1 << 11) | (1 << 14));
            gx_test_peek_late(1); gx_peek_forget();
            const u32 ZA = 0xC8400000u | 60u << 12 | 50u << 2;
            unsigned long long l0 = g_efb_peeks_late;
            u32 v1 = gx_efb_peek(ZA);
            int first_exact = g_efb_peeks_late == l0 && v1 == 0x123456u;
            u32 v2 = gx_efb_peek(ZA);
            int second_late = g_efb_peeks_late == l0 + 1 && v2 == v1;
            PW(0x51, 0x654321); PW(0x52, (1 << 11) | (1 << 14));
            u32 v3 = gx_efb_peek(ZA);
            int old_first = g_efb_peeks_late == l0 + 2 && v3 == v1;
            double t_0 = NOW_MS(); u32 v4 = v1;
            for (int i = 0; i < 5000; i++) { u32 x; if (gx_peek_lookup(50, 60, 1, &x) && x != v1) { v4 = x; break; } usleep(1000); }
            double arrive_ms = NOW_MS() - t_0;
            u32 ve = gx_efb_peek_exact(ZA);
            int caught_up = v4 == 0x654321u && ve == v4;
            int slow = getenv("GQ_TEST_SLOW_US") ? atoi(getenv("GQ_TEST_SLOW_US")) : 0;
            for (int i = 0; i < 300; i++) { PW(0x4F, 0x4010); gx_queue_tick(); }
            t_0 = NOW_MS(); unsigned long long l1 = g_efb_peeks_late; u32 v5 = gx_efb_peek(ZA); double late_ms = NOW_MS() - t_0;
            t_0 = NOW_MS(); u32 v6 = gx_efb_peek_exact(ZA); double exact_ms = NOW_MS() - t_0;
            int no_wait = g_efb_peeks_late == l1 + 1 && v5 == ve && v6 == ve && (slow < 1000 || (late_ms < 50 && exact_ms > 150));
            int ok = first_exact && second_late && old_first && caught_up && no_wait;
            printf("[pipe] late peek: %s (first exact %06x: %d; second at once = it: %d; after the picture changed still %06x: %d; the new "
                   "answer %06x came after %.0f ms = the exact read %06x: %d; behind 300 slow records a late peek took %.1f ms, the exact one %.0f ms: %d)\n",
                   ok ? "PASS" : "FAIL", v1, first_exact, second_late, v3, old_first, v4, arrive_ms, ve, caught_up, late_ms, exact_ms, no_wait);
            gx_test_peek_late(0);
            #undef PW
            #undef NOW_MS
        }
        gx_thread_stop();
    } else
    for (int i = 0; i < rep; i++) {


        const char *sw = getenv("HDTEX_TEST_SWITCH");
        if (sw) { int j = 0; const char *q = sw; while (j < i && (q = strchr(q, ','))) { q++; j++; }
                  if (q && j == i && *q >= '0' && *q <= '9') { int hdtex_mode_set(int m); int got = hdtex_mode_set(*q - '0');
                                                               fprintf(stderr, "[replay] draw %d: HD mode %d -> %d\n", i, *q - '0', got); } }



        if (i && getenv("REPLAY_TEST_ARRAYS")) {
            int ne = atoi(getenv("REPLAY_TEST_ARRAYS")); ne = ne < 2 ? 64 : ne & ~1; u32 seen[256]; int ns = 0, swapped = 0;
            for (u32 k = 0; k + 6 <= hdr[3] && ns < 256; k++) {
                if (cmds[k] != 0x08 || cmds[k + 1] < 0xA0 || cmds[k + 1] > 0xAB) continue;
                u32 base = ((u32)cmds[k + 2] << 24 | cmds[k + 3] << 16 | cmds[k + 4] << 8 | cmds[k + 5]) & 0x03FFFFFF;
                u32 st = g_cp[0xB0 + (cmds[k + 1] - 0xA0)] & 0xFF;
                if ((base & 3) || !st || base + (u32)ne * st > 0x01800000u) continue;
                int dup = 0; for (int s = 0; s < ns; s++) dup |= seen[s] == base; if (dup) continue;
                seen[ns++] = base;
                for (int e = 0; e + 1 < ne; e += 2) { u8 t[256]; u8 *a = g_mem + base + (u32)e * st, *b = a + st;
                                                     memcpy(t, a, st); memcpy(a, b, st); memcpy(b, t, st); }
                swapped++;
            }
            if (i == 1) fprintf(stderr, "[replay] test: %d vertex arrays had %d elements swapped in pairs\n", swapped, ne);
        }
        gx_replay(cmds, hdr[3]);


        if (getenv("REPLAY_PRESENT")) { int gpu_present_again(void); gpu_present_again(); }
    }
    clock_gettime(CLOCK_MONOTONIC, &t1); clock_gettime(CLOCK_THREAD_CPUTIME_ID, &c1);
    if (rep > 1) fprintf(stderr, "[replay] %.2f ms per frame (%d runs); this thread's own CPU time %.2f ms per frame (v1.44f: "
                         "= the GX thread's critical path when helpers have free cores)\n",
                         ((t1.tv_sec - t0.tv_sec) * 1e3 + (t1.tv_nsec - t0.tv_nsec) / 1e6) / rep, rep,
                         ((c1.tv_sec - c0.tv_sec) * 1e3 + (c1.tv_nsec - c0.tv_nsec) / 1e6) / rep);
    render_dump_now(argv[2]);
    mdump_finish();
    if (getenv("PF_TEST")) { int render_pf_test(const char *spec); if (!render_pf_test(getenv("PF_TEST"))) fprintf(stderr, "[filter] test: not drawn\n"); }
    gx_stats(); render_stats();
    { extern u32 g_draws_top; fprintf(stderr, "[replay] FIFO draws: %u\n", g_draws_top); }
    { extern unsigned long long g_nbt_gpu_draws; if (g_nbt_gpu_draws) fprintf(stderr, "[replay] binormal-texgen draws on the GPU: %llu\n", g_nbt_gpu_draws); }
    return 0;
}
