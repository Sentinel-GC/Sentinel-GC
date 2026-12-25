






#include "ppc.h"
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <math.h>

void pi_raise(u32 bits);
void pi_clear(u32 bits);
u32 *hw_regs(void);


static u32 *gx_hwr_p;
static inline u32 *gx_hwr(void) { u32 *p = gx_hwr_p; if (__builtin_expect(!p, 0)) p = gx_hwr_p = hw_regs(); return p; }
#define HWREG(o) (gx_hwr()[(o) >> 2])


GxWgp g_gxw;
#define pipe_buf g_gxw.buf
#define pipe_len g_gxw.len
#define pipe_cap g_gxw.cap
#define pending g_gxw.pending
#define gp g_gxw.gp
#define gp_n g_gxw.gp_n
#define gp_live g_gxw.gp_live
#define imm_skip_n g_gxw.imm_skip_n
#define n_bytes g_gxw.n_bytes
#define gxw_inval() (g_gxw.ok = 0)

int g_trace_gx = 0;
u32 g_cp[256], g_bp[256], g_xf[0x1100];
unsigned g_xf_gen;



unsigned g_rs_gen;
unsigned g_cp_gen;
u32 g_xf_ctl_or;
#define cp_reg g_cp
#define bp_reg g_bp
#define xf_mem g_xf



static void xf_watch(const char *how, u32 xa, u32 n, u32 src) {
    static int on = -1; static u32 lo, hi;
    if (on < 0) { const char *e = getenv("XFWATCH"); on = e && sscanf(e, "%x-%x", &lo, &hi) == 2; }
    if (!on || xa > hi || xa + n <= lo) return;
    fprintf(stderr, "[xfwatch] %s xa %03x n %u src %08x:", how, xa, n, src);
    for (u32 i = 0; i < n && i < 16; i++) fprintf(stderr, " %08x", g_xf[xa + i]);
    fprintf(stderr, "\n");
}
u32 render_primitive(int op, const u8 *data, u32 n);
void render_bp(u32 reg);

void capture_bytes(const u8 *p, u32 n);
static u64 n_prims, n_verts;
unsigned long long gx_prim_count(void) { return n_prims; }


static struct { u8 op; u32 n, vs, vcd_lo, vcd_hi, vat[3]; } lastp;
static int desync_reports;
static const u8 *parse_lo;

static struct { u8 b[12]; u32 len; int depth; } ring[24];
static unsigned ring_pos;
static void report_desync(const char *what, const u8 *p) {
    if (desync_reports++ >= 3) return;
    fprintf(stderr, "[gx] recent commands (oldest first):\n");
    for (unsigned i = 0; i < 24; i++) {
        unsigned k = (ring_pos + i) % 24;
        if (!ring[k].len) continue;
        fprintf(stderr, "[gx]   d%d len %5u:", ring[k].depth, ring[k].len);
        for (int j = 0; j < 12; j++) fprintf(stderr, " %02x", ring[k].b[j]);
        fprintf(stderr, "\n");
    }
    fprintf(stderr, "[gx] DESYNC: %s; last primitive op %02x (vat %d) n=%u vertex size %u, VCD %08x/%08x VAT %08x %08x %08x; next bytes",
            what, lastp.op, lastp.op & 7, lastp.n, lastp.vs, lastp.vcd_lo, lastp.vcd_hi, lastp.vat[0], lastp.vat[1], lastp.vat[2]);
    for (int i = 0; i < 16; i++) fprintf(stderr, " %02x", p[i]);
    fprintf(stderr, "\n");
    if (parse_lo && p > parse_lo) {
        int n = p - parse_lo < 120 ? (int)(p - parse_lo) : 120;
        fprintf(stderr, "[gx] DESYNC: the %d bytes before:", n);
        for (int i = n; i > 0; i--) fprintf(stderr, " %02x", p[-i]);
        fprintf(stderr, "\n");
    }
}


static void pe_update_irq(void) {
    u32 st = HWREG(0x1008) & 0xFFFF;
    if ((st & 0x4) && (st & 0x1)) pi_raise(0x200); else pi_clear(0x200);
    if ((st & 0x8) && (st & 0x2)) pi_raise(0x400); else pi_clear(0x400);
}
static int pe_n;

static int pe_log_on(void) {
    static long v = -2, n; extern unsigned g_vi_fields;
    if (v == -2) { const char *e = getenv("PE_LOG"); v = e ? atol(e) : -1; n = e && strchr(e, ':') ? atol(strchr(e, ':') + 1) : 400; }
    return v >= 0 && g_vi_fields >= (unsigned)v && n-- > 0;
}
#define PE_LOG(...) do { if (pe_log_on()) { extern unsigned g_vi_fields; extern Ctx *g_ctx; \
    fprintf(stderr, "[pelog] VI %u lr %08x: ", g_vi_fields, g_ctx ? g_ctx->lr : 0); fprintf(stderr, __VA_ARGS__); } } while (0)
void pe_status_write(u32 old) {
    u32 v = HWREG(0x1008) & 0xFFFF;
    u32 keep = old & 0xC & ~(v & 0xC);
    HWREG(0x1008) = (HWREG(0x1008) & 0xFFFF0000u) | (v & 0x3) | keep;
    pe_update_irq();
    PE_LOG("status write %04x -> %04x (queued %d)\n", old & 0xFFFF, HWREG(0x1008) & 0xFFFF, pe_n);

    { extern int g_rr_mode; void irq_idle_wake(void); if (pe_n && g_rr_mode != 2) { g_irq_check = 1; irq_idle_wake(); } }
}







unsigned long long g_pe_held, g_pe_merged;




static int pe_irq_pending(u32 st) { return ((st & 0x5) == 0x5) || ((st & 0xA) == 0xA); }
static int pe_blocked(u32 reg, u32 val) {
    u32 st = HWREG(0x1008);
    if ((reg == 0x45 && (val & 2)) || reg == 0x47) return pe_irq_pending(st);
    return 0;
}
static u32 bp_mask = 0xFFFFFF;
static int gx_threaded;
static __thread int gq_is_worker, gq_dl_depth;
static __thread int gq_is_producer;

static void bp_pe_irq_val(u32 reg, u32 val);
static void bp_pe_irq(u32 reg) { bp_pe_irq_val(reg, bp_reg[reg]); }












typedef struct { u64 pos; u32 reg, val; double t; } PeEv;
#define PE_QN 256
static PeEv pe_q[PE_QN]; static int pe_h;
static int pe_async = -1;
static u32 fr_pe[3], fr_mask = 0xFFFFFF;
int gx_pe_async(void) {
    if (pe_async < 0) { extern int g_rr_mode; extern int rr_pe_mode(void);
        if (g_rr_mode == 2) pe_async = rr_pe_mode();
        else { const char *e = getenv("GX_PE_ASYNC"); pe_async = !(e && atoi(e) == 0); } }
    return pe_async;
}
static void pe_enqueue(u64 pos, u32 reg, u32 val);
void gx_pe_deliver(int n);
void gx_sync(void);
#define PE_BP_REACHED 0xF0
static int cp_bp_hit, cp_bp_vis; static u32 bp_gen; static void cp_update_irq(void);
static void bp_pe_irq_val(u32 reg, u32 val) {
    if (reg == PE_BP_REACHED) {
        if (cp_bp_hit && val == (bp_gen & 0xFFFFFF)) { cp_bp_vis = 1; cp_update_irq(); }
        return;
    }
    if (pe_blocked(reg, val)) g_pe_merged++;
    if (reg == 0x45 || reg == 0x47) PE_LOG("raise %s %06x (status %04x)\n", reg == 0x45 ? "draw-done" : "token", val, HWREG(0x1008) & 0xFFFF);
    switch (reg) {
    case 0x45:
        if (val & 2) { HWREG(0x1008) |= 0x8; pe_update_irq(); }
        break;
    case 0x47:
        HWREG(0x100C) = (HWREG(0x100C) & 0xFFFF0000u) | (val & 0xFFFF);
        HWREG(0x1008) |= 0x4; pe_update_irq();
        break;
    case 0x48:
        HWREG(0x100C) = (HWREG(0x100C) & 0xFFFF0000u) | (val & 0xFFFF);
        break;
    }
}
void hwcov(int unit, u32 reg, u32 val);
static void bp_write(u32 v) {
    u32 reg = v >> 24, val = v & 0xFFFFFF;
    hwcov(0, reg, val);


    if (reg == 0xFE) { bp_mask = val; return; }
    bp_reg[reg] = (bp_reg[reg] & ~bp_mask) | (val & bp_mask);
    g_rs_gen++;
    bp_mask = 0xFFFFFF;
    val = bp_reg[reg];
    render_bp(reg);
    if (reg == 0x45 || reg == 0x47 || reg == 0x48) {
        static int nopl = -1; if (nopl < 0) nopl = getenv("GPU_ASYNC_NO_PE_LAND") != NULL;
        void render_copies_resolve(void); if (!nopl) render_copies_resolve();
    }
    if (!gx_threaded) {
        if ((reg == 0x45 || reg == 0x47 || reg == 0x48) && gx_pe_async()) pe_enqueue(0, reg, val);
        else bp_pe_irq(reg);
    }
    else if (gq_dl_depth && (reg == 0x45 || reg == 0x47 || reg == 0x48)) {
        static int nrep;
        if (nrep++ < 3) fprintf(stderr, "[gx] PE draw-done/token write inside a display list is not seen by the game with the GX "
                                "thread - if the game hangs or stutters, run with GX_THREAD=0 (and tell the developer)\n");
    }
}


static int comp_size(int fmt) { return fmt <= 1 ? 1 : fmt <= 3 ? 2 : 4; }
static int col_size(int fmt) { static const int s[8] = {2, 3, 4, 2, 3, 4, 4, 4}; return s[fmt & 7]; }
static int idx_size(int mode) { return mode == 2 ? 1 : mode == 3 ? 2 : 0; }

static int vertex_size_r(const u32 *regs, int vat) {
    u32 lo = regs[0x50], hi = regs[0x60];
    u32 a = regs[0x70 + vat], b = regs[0x80 + vat], c = regs[0x90 + vat];
    int size = 0;
    if (lo & 1) size++;
    for (int i = 0; i < 8; i++) if (lo & (2 << i)) size++;
    int pos = (lo >> 9) & 3, nrm = (lo >> 11) & 3, c0 = (lo >> 13) & 3, c1 = (lo >> 15) & 3;
    if (pos == 1) size += comp_size((a >> 1) & 7) * ((a & 1) ? 3 : 2); else size += idx_size(pos);
    if (nrm) {
        int nbt = (a >> 9) & 1, idx3 = (a >> 31) & 1;
        if (nrm == 1) size += comp_size((a >> 10) & 7) * (nbt ? 9 : 3);
        else size += idx_size(nrm) * ((nbt && idx3) ? 3 : 1);
    }
    if (c0 == 1) size += col_size((a >> 14) & 7); else size += idx_size(c0);
    if (c1 == 1) size += col_size((a >> 18) & 7); else size += idx_size(c1);
    int tfmt[8] = {(a >> 22) & 7, (b >> 1) & 7, (b >> 10) & 7, (b >> 19) & 7, (b >> 28) & 7,
                   (c >> 6) & 7, (c >> 15) & 7, (c >> 24) & 7};
    int tel[8] = {(a >> 21) & 1, b & 1, (b >> 9) & 1, (b >> 18) & 1, (b >> 27) & 1,
                  (c >> 5) & 1, (c >> 14) & 1, (c >> 23) & 1};
    for (int i = 0; i < 8; i++) {
        int m = (hi >> (2 * i)) & 3;
        if (m == 1) size += comp_size(tfmt[i]) * (tel[i] ? 2 : 1); else size += idx_size(m);
    }
    return size;
}





static struct { u32 lo, hi, a, b, c; int size, ok; } vs_c[8];
static int gx_parse_fast_v;
static int vertex_size(int vat) {
    const u32 *r = cp_reg;
    u32 lo = r[0x50], hi = r[0x60], a = r[0x70 + vat], b = r[0x80 + vat], c = r[0x90 + vat];
    __typeof__(&vs_c[0]) e = &vs_c[vat];
    if (e->ok && e->lo == lo && e->hi == hi && e->a == a && e->b == b && e->c == c && gx_parse_fast_v) {
        if (gx_parse_fast_v == 2 && vertex_size_r(r, vat) != e->size) {
            extern unsigned long long g_gx_parse_mismatch;
            if (g_gx_parse_mismatch++ < 8) fprintf(stderr, "[gx] GX-PARSE-FAST MISMATCH: cached vertex size %d for VAT %d, computed %d\n",
                                                   e->size, vat, vertex_size_r(r, vat));
        }
        return e->size;
    }
    e->size = vertex_size_r(r, vat); e->lo = lo; e->hi = hi; e->a = a; e->b = b; e->c = c; e->ok = 1;
    return e->size;
}


static u32 rdbuf32(const u8 *p) { return (u32)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
static u32 run_dl(u32 addr, u32 size, int depth);

static u32 parse_one_(const u8 *p, u32 avail, int depth);




u32 g_draws_top, g_draw_limit;
static int s_top_prim;
#include "prof.h"


static u32 parse_need;
#define NEED(x) do { parse_need = (x); return 0; } while (0)
static u32 parse_one(const u8 *p, u32 avail, int depth) {
    u32 n;
    if (g_prof_phase == PH_GAME) PROF_DO(PH_GX, n = parse_one_(p, avail, depth)); else n = parse_one_(p, avail, depth);
    if (n && p[0] != 0) {
        unsigned k = ring_pos++ % 24;
        memcpy(ring[k].b, p, avail < 12 ? avail : 12); ring[k].len = n; ring[k].depth = depth;
    }
    return n;
}
static u32 parse_one_(const u8 *p, u32 avail, int depth) {
    u8 op = p[0];
    if (!depth && op && (op < 0x80 || op >= 0xC0)) s_top_prim = 0;
    switch (op) {
    case 0x00: return 1;
    case 0x48: return 1;
    case 0x44: return 1;
    case 0x08:
        if (avail < 6) NEED(6);
        cp_reg[p[1]] = rdbuf32(p + 2); hwcov(1, p[1], rdbuf32(p + 2)); g_cp_gen++;
        {
            static int cplog = -1; if (cplog < 0) cplog = getenv("CPLOG") != NULL;
            if (cplog) fprintf(stderr, "[cp] %02x <- %08x%s\n", p[1], rdbuf32(p + 2), depth ? " (display list)" : "");

            static int who_reg = -2; static u32 who_lo, who_hi;
            if (who_reg == -2) { who_reg = -1; const char *e = getenv("CP_WHO");
                if (e && sscanf(e, "%x:%x-%x", (unsigned *)&who_reg, &who_lo, &who_hi) != 3) who_reg = -1; }
            if (who_reg == p[1]) {
                u32 v = rdbuf32(p + 2); extern Ctx *g_ctx; extern u32 g_vi_fields;
                if (v >= who_lo && v < who_hi && g_ctx) {
                    static int nshown; if (nshown++ < 40)
                        fprintf(stderr, "[cpwho] %02x <- %08x at VI field %u, guest lr %08x r1 %08x\n", p[1], v, g_vi_fields,
                                g_ctx->lr, g_ctx->r[1]);
                }
            }
        }
        return 6;
    case 0x10: {
        if (avail < 5) NEED(5);
        u32 h = rdbuf32(p + 1), n = (h >> 16) + 1, xa = h & 0xFFFF;



        if (n > 0x100 || xa + n > 0x1100) { report_desync("XF write longer than XF memory (not executed)", p); return 1; }
        if (avail < 5 + 4 * n) NEED(5 + 4 * n);
        g_xf_gen++; if (xa + n > 0x1000) g_rs_gen++;
        for (u32 i = 0; i < n; i++) if (xa + i < 0x1100) { xf_mem[xa + i] = rdbuf32(p + 5 + 4 * i); hwcov(2, xa + i, xf_mem[xa + i]); }
        if (g_xf_ctl_or) for (u32 r = 0x100E; r <= 0x1011; r++) if (r >= xa && r < xa + n) xf_mem[r] |= g_xf_ctl_or;
        xf_watch("direct", xa, n, 0);
        return 5 + 4 * n;
    }
    case 0x20: case 0x28: case 0x30: case 0x38: {
        if (avail < 5) NEED(5);
        u32 v = rdbuf32(p + 1);
        int arr = 12 + ((op - 0x20) >> 3);
        u32 idx = v >> 16, n = ((v >> 12) & 15) + 1, xa = v & 0xFFF;
        u32 src = 0x80000000u | ((g_cp[0xA0 + arr] & 0x03FFFFFF) + idx * (g_cp[0xB0 + arr] & 0xFF));
        g_xf_gen++; if (xa + n > 0x1000) g_rs_gen++;
        for (u32 i = 0; i < n; i++) if (xa + i < 0x1100) g_xf[xa + i] = rd32(src + 4 * i);
        if (g_xf_ctl_or) for (u32 r = 0x100E; r <= 0x1011; r++) if (r >= xa && r < xa + n) g_xf[r] |= g_xf_ctl_or;
        xf_watch(arr == 12 ? "indexed A (pos mtx)" : arr == 13 ? "indexed B (nrm mtx)" : arr == 14 ? "indexed C (tex mtx)" : "indexed D (light)", xa, n, src);
        return 5;
    }
    case 0x40: {
        if (avail < 9) NEED(9);
        u32 a = rdbuf32(p + 1), sz = rdbuf32(p + 5);
        if ((a & 0x03FFFFFF) + sz > 0x01800000 || sz > (1u << 20)) { report_desync("display list outside RAM", p); return 9; }
        if (depth < 4) run_dl(a, sz, depth + 1);
        return 9;
    }
    case 0x61:
        if (avail < 5) NEED(5);
        bp_write(rdbuf32(p + 1));
        return 5;
    }
    if (op >= 0x80 && op < 0xC0) {
        if (avail < 3) NEED(3);
        u32 n = (u32)p[1] << 8 | p[2];
        u32 vs = vertex_size(op & 7);
        u32 total = 3 + n * vs;
        if (avail < total) NEED(total);
        n_prims++; n_verts += n; hwcov(4, op, 1u << (op & 7));
        lastp.op = op; lastp.n = n; lastp.vs = vs; lastp.vcd_lo = cp_reg[0x50]; lastp.vcd_hi = cp_reg[0x60];
        lastp.vat[0] = cp_reg[0x70 + (op & 7)]; lastp.vat[1] = cp_reg[0x80 + (op & 7)]; lastp.vat[2] = cp_reg[0x90 + (op & 7)];
        if (!depth) {
            if (!s_top_prim) g_draws_top++;
            s_top_prim = 1;
            if (g_draw_limit && g_draws_top > g_draw_limit) return total;
        }
        render_primitive(op, p + 3, n);
        return total;
    }
    report_desync("unknown command", p);
    return 1;
}

static u32 run_dl(u32 addr, u32 size, int depth) {

    u32 phys = addr & 0x01FFFFFFu;
    if (phys + size > 0x02000000u) return 0;
    const u8 *buf = g_mem + phys;
    u32 pos = 0;
    gq_dl_depth++;
    while (pos < size) {
        u32 n = parse_one(buf + pos, size - pos, depth);
        if (!n) break;
        pos += n;
    }
    gq_dl_depth--;
    return pos;
}










#include <pthread.h>
#include <stdatomic.h>
extern int (*g_gl_make_current)(int on);
#define g_gl_make_current_fn g_gl_make_current

int glr_start(int (*make_current)(int)); void glr_stop_thread(void); int glr_active(void);
void glr_subcall(void (*fn)(void *), void *arg);
static void gx_ow_tramp(void *a) { int gx_on_worker(void); *(int *)a = gx_on_worker(); }
static void gx_mc_tramp(void *a) { int *v = (int *)a; *v = g_gl_make_current_fn(*v); }
static int gx_make_current(int on) {
    if (glr_active()) { int v = on; glr_subcall(gx_mc_tramp, &v); return v; }
    return g_gl_make_current_fn(on);
}
#include "prof.h"
typedef struct GxChunk { struct GxChunk *_Atomic next; u32 cap; _Atomic u32 fill; u8 data[]; } GxChunk;
static GxChunk *gq_w, *gq_r;
static u32 gq_rpos;
static u64 gq_pushed;
static _Atomic u64 gq_done;
static _Atomic int gq_sleeping, gq_stop, gq_waiting;
static _Atomic int gq_abandon;
static pthread_mutex_t gq_mx = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t gq_cv = PTHREAD_COND_INITIALIZER, gq_cv_done = PTHREAD_COND_INITIALIZER;
static pthread_t gq_thread;
static u32 fr_cp[256];
static u32 fr_vs[8], fr_vs_ok;
static u64 gq_syncs, gq_records;
double g_gx_wait_s;
double g_gx_wait_cp_s; int g_gx_sync_cp;
#ifdef _WIN32
#include <windows.h>
static double gq_now(void) { LARGE_INTEGER f, c; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&c); return (double)c.QuadPart / f.QuadPart; }
#else
#include <time.h>
static double gq_now(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec * 1e-9; }
#endif

static u64 gq_timeouts, gq_sync_timeouts, gq_sig, gq_sleep_sig;
static void gq_timedwait(pthread_cond_t *cv) {
    struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts);
    ts.tv_nsec += 2000000; if (ts.tv_nsec >= 1000000000) { ts.tv_sec++; ts.tv_nsec -= 1000000000; }
    if (pthread_cond_timedwait(cv, &gq_mx, &ts)) gq_timeouts++;
}
int glr_on_submit_thread(void);


int gx_on_worker(void) { return gq_is_worker || glr_on_submit_thread(); }
static int render_gpu_ready_(void) { extern int render_gpu_ready(void); return render_gpu_ready(); }
int gx_thread_active(void) { return gx_threaded; }
void render_ram_written(u32 addr, u32 len);
enum { GQ_CMDS = 0, GQ_RAMW = 1, GQ_STATE = 2, GQ_XFB = 3, GQ_PEEK = 4, GQ_LEND = 5, GQ_VIFB = 6, GQ_PEEKL = 7 };

static volatile u32 gq_peek_val;
static _Atomic int gq_lent;
static GxChunk *gq_new_chunk(u32 need) {
    u32 cap = need > (4u << 20) ? need : (4u << 20);
    GxChunk *c = malloc(sizeof *c + cap);
    if (!c) { fprintf(stderr, "[gx] out of memory for the GX thread queue\n"); abort(); }
    atomic_store_explicit(&c->next, NULL, memory_order_relaxed); c->cap = cap; atomic_store_explicit(&c->fill, 0, memory_order_relaxed);
    return c;
}













static u32 gq_wf;




#define GQ_BACKLOG_MAX (64ull << 20)
static unsigned long long gq_capped;
static void gq_backlog_cap(void) {
    if (gq_pushed - atomic_load_explicit(&gq_done, memory_order_acquire) <= GQ_BACKLOG_MAX) return;
    if (atomic_load(&gq_lent) || atomic_load(&gq_abandon) || atomic_load(&gq_stop)) return;
    gq_capped++;
    while (gq_pushed - atomic_load_explicit(&gq_done, memory_order_acquire) > GQ_BACKLOG_MAX / 2 && !atomic_load(&gq_abandon) && !atomic_load(&gq_stop)) {
        pthread_mutex_lock(&gq_mx); gq_sig++; pthread_cond_signal(&gq_cv); pthread_mutex_unlock(&gq_mx);
        struct timespec ts = {0, 1000000}; nanosleep(&ts, 0);
    }
}
static u32 gq_open = ~0u;
static int gq_batch = -1;
static void gq_flush(void) {
    gq_is_producer = 1;
    gq_open = ~0u;
    if (atomic_load_explicit(&gq_w->fill, memory_order_relaxed) == gq_wf) return;
    atomic_store_explicit(&gq_w->fill, gq_wf, memory_order_release);




    atomic_thread_fence(memory_order_seq_cst);
    if (atomic_load(&gq_sleeping)) { pthread_mutex_lock(&gq_mx); gq_sig++; pthread_cond_signal(&gq_cv); pthread_mutex_unlock(&gq_mx); }
    gq_backlog_cap();
}
static void gq_put(int kind, const u8 *p, u32 n) {
    u32 need = 4 + n;
    if (gq_wf + need > gq_w->cap) {
        gq_flush();
        GxChunk *c = gq_new_chunk(need);
        atomic_store_explicit(&gq_w->next, c, memory_order_release);
        gq_w = c; gq_wf = 0;
    }
    u32 h = n | (u32)kind << 28;
    memcpy(gq_w->data + gq_wf, &h, 4); memcpy(gq_w->data + gq_wf + 4, p, n);
    if (kind == GQ_CMDS) gq_open = gq_wf;
    gq_wf += need;
    gq_pushed += need; gq_records++;
}
static void gq_push(int kind, const u8 *p, u32 n) {
    gq_put(kind, p, n);
    gq_flush();
}

static void gq_cmds(const u8 *p, u32 n) {
    if (__builtin_expect(gq_batch < 0, 0)) { const char *e = getenv("GQ_BATCH"); gq_batch = e ? atoi(e) : 0;     if (gq_batch < 0) gq_batch = 0; }
    if (!gq_batch) { gq_push(GQ_CMDS, p, n); return; }
    if (gq_open != ~0u && gq_wf + n <= gq_w->cap && ((gq_wf - gq_open - 4) + n) < 0x01000000u) {
        memcpy(gq_w->data + gq_wf, p, n);
        u32 h; memcpy(&h, gq_w->data + gq_open, 4); h += n; memcpy(gq_w->data + gq_open, &h, 4);
        gq_wf += n; gq_pushed += n;
    } else gq_put(GQ_CMDS, p, n);
    if (gq_wf - atomic_load_explicit(&gq_w->fill, memory_order_relaxed) >= (u32)gq_batch) gq_flush();
}

void gx_queue_tick(void) { if (gx_threaded && !gq_is_worker && gq_w && atomic_load_explicit(&gq_w->fill, memory_order_relaxed) != gq_wf) gq_flush(); }
static void gq_exec(const u8 *rec) {
    { static int slow = -1; if (slow < 0) slow = getenv("GQ_TEST_SLOW_US") ? atoi(getenv("GQ_TEST_SLOW_US")) : 0;
      if (slow) { struct timespec ts = {0, (long)slow * 1000}; nanosleep(&ts, 0); } }
    u32 h; memcpy(&h, rec, 4);
    u32 n = h & 0x0FFFFFFF; const u8 *p = rec + 4;
    if (h >> 28 == GQ_RAMW) { u32 a, l; memcpy(&a, p, 4); memcpy(&l, p + 4, 4); render_ram_written(a, l); return; }
    if (h >> 28 == GQ_STATE) { void render_state_worker(int op); u32 op; memcpy(&op, p, 4); render_state_worker((int)op); return; }
    if (h >> 28 == GQ_XFB) { void render_ram_xfb(const u8 *p); render_ram_xfb(p); return; }
    if (h >> 28 == GQ_VIFB) { void render_vi_fb(u32); u32 a; memcpy(&a, p, 4); render_vi_fb(a); return; }
    if (h >> 28 == GQ_PEEK) { u32 render_efb_peek(u32); u32 a; memcpy(&a, p, 4); gq_peek_val = render_efb_peek(a); return; }
    if (h >> 28 == GQ_PEEKL) { void render_efb_peek_late(u32); u32 a; memcpy(&a, p, 4); render_efb_peek_late(a); return; }
    if (h >> 28 == GQ_LEND) {
        if (g_gl_make_current_fn) gx_make_current(0);
        pthread_mutex_lock(&gq_mx);
        atomic_store(&gq_lent, 2); pthread_cond_broadcast(&gq_cv_done);
        while (atomic_load(&gq_lent) != 3) gq_timedwait(&gq_cv);
        atomic_store(&gq_lent, 0);
        pthread_mutex_unlock(&gq_mx);
        if (g_gl_make_current_fn && gx_make_current(1)) fprintf(stderr, "[gx] GX thread: could not take the GL context back\n");
        return;
    }
    u32 pos = 0;
    while (pos < n) { u32 k = parse_one(p + pos, n - pos, 0); if (!k) break; pos += k; }
}
int render_copies_pending(void); int render_copies_poll(void); void render_copies_resolve(void); void render_copies_wait(double ms);
int render_peeks_pending(void); void render_peeks_poll(void);
static _Atomic int pe_watch;
static void gq_publish(u64 done) {
    atomic_fetch_add_explicit(&gq_done, done, memory_order_release);
    { extern int g_rr_mode;
      if (atomic_load_explicit(&pe_watch, memory_order_relaxed) && g_rr_mode != 2) { void irq_idle_wake(void); g_irq_check = 1; irq_idle_wake(); } }
    atomic_thread_fence(memory_order_seq_cst);
    if (atomic_load(&gq_waiting)) { pthread_mutex_lock(&gq_mx); pthread_cond_broadcast(&gq_cv_done); pthread_mutex_unlock(&gq_mx); }
}
static void *gq_main(void *arg) {
    (void)arg;
    u64 held = 0;
    gq_is_worker = 1;
    g_prof_phase_p = &g_prof_slot[1];
    prof_register_gx_thread();
    {   const char *e = getenv("GXSUBMIT");
        if (e && atoi(e) > 0 && g_gl_make_current_fn) {
            if (glr_start(g_gl_make_current_fn) == 0) {
                fprintf(stderr, "[gx] GL submit thread on (GXSUBMIT=1): the GX thread queues its GL calls, a second thread runs them\n");
                int ow = 0; glr_subcall(gx_ow_tramp, &ow);
                if (!ow) fprintf(stderr, "[gl] submit thread: BUG - it counts as the window's thread (would read the window's events)\n");
            }
            else fprintf(stderr, "[gx] GL submit thread: could not start (GXSUBMIT ignored)\n");
        }
        if (!glr_active() && g_gl_make_current_fn && g_gl_make_current_fn(1)) fprintf(stderr, "[gx] GX thread: could not take the GL context\n");
    }
    for (;;) {
        if (render_peeks_pending()) render_peeks_poll();
        u32 f = atomic_load_explicit(&gq_r->fill, memory_order_acquire);
        if (gq_rpos < f) {
            g_prof_phase = PH_GX;
            u32 done = 0;
            while (gq_rpos < f && !atomic_load_explicit(&gq_abandon, memory_order_relaxed)) {
                u32 h; memcpy(&h, gq_r->data + gq_rpos, 4);
                gq_exec(gq_r->data + gq_rpos);
                gq_rpos += 4 + (h & 0x0FFFFFFF); done += 4 + (h & 0x0FFFFFFF);
            }
            if (atomic_load(&gq_abandon)) break;
            { void render_vtx_resolve(void); render_vtx_resolve(); }

            held += done;


            if (render_copies_pending()) { if (atomic_load(&gq_waiting)) render_copies_resolve(); else render_copies_poll(); }
            if (!render_copies_pending()) { gq_publish(held); held = 0; }
            continue;
        }
        if (held) {
            if (atomic_load(&gq_waiting)) render_copies_resolve(); else render_copies_wait(0.5);
            if (!render_copies_pending()) { gq_publish(held); held = 0; }
            continue;
        }
        GxChunk *nx = atomic_load_explicit(&gq_r->next, memory_order_acquire);
        if (nx) {
            if (gq_rpos < atomic_load_explicit(&gq_r->fill, memory_order_acquire)) continue;
            free(gq_r); gq_r = nx; gq_rpos = 0; continue;
        }
        g_prof_phase = PH_IDLE;
        int spun = 0;
        while (spun < 2000 && gq_rpos >= atomic_load_explicit(&gq_r->fill, memory_order_acquire) &&
               !atomic_load_explicit(&gq_r->next, memory_order_acquire) && !atomic_load(&gq_stop)) spun++;
        if (atomic_load(&gq_stop) && gq_rpos >= atomic_load(&gq_r->fill) && !atomic_load(&gq_r->next)) break;
        if (spun < 2000) continue;
        pthread_mutex_lock(&gq_mx);
        atomic_store(&gq_sleeping, 1);
        gq_sleep_sig = gq_sig;
        while (gq_rpos >= atomic_load(&gq_r->fill) && !atomic_load(&gq_r->next) && !atomic_load(&gq_stop)) {
            gq_timedwait(&gq_cv);
            if (render_peeks_pending()) break;
        }
        atomic_store(&gq_sleeping, 0);
        pthread_mutex_unlock(&gq_mx);
    }
    if (glr_active()) glr_stop_thread();
    else if (g_gl_make_current_fn) g_gl_make_current_fn(0);
    return 0;
}
void gq_sync_who(void *ra, double dt, int end);
unsigned long long g_gx_polls_busy;

void gx_sync(void) {
    if (!gx_threaded) { void render_copies_resolve(void); if (render_gpu_ready_()) render_copies_resolve(); return; }
    if (gq_is_worker) return;
    if (atomic_load(&gq_lent) == 2) return;
    gq_flush();
    if (atomic_load_explicit(&gq_done, memory_order_acquire) >= gq_pushed) return;
    gq_syncs++;
    static int who = -1; if (who < 0) who = getenv("GQ_SYNC_WHO") != NULL;
    if (who) gq_sync_who(__builtin_return_address(0), 0, 0);
    double t0 = gq_now();
    PROF_PUSH(PH_GXWAIT);
    { void host_stall_begin(void); host_stall_begin(); }
    for (int i = 0; i < 4000 && atomic_load_explicit(&gq_done, memory_order_acquire) < gq_pushed; i++) ;
    if (atomic_load_explicit(&gq_done, memory_order_acquire) < gq_pushed) {
        pthread_mutex_lock(&gq_mx);
        atomic_store(&gq_waiting, 1);
        while (atomic_load(&gq_done) < gq_pushed) {
            u64 t = gq_timeouts; gq_timedwait(&gq_cv_done);





            if (gq_timeouts != t && atomic_load(&gq_sleeping) && atomic_load(&gq_done) < gq_pushed && gq_sig == gq_sleep_sig) {
                gq_sync_timeouts++;
                if (getenv("GQ_DEBUG")) fprintf(stderr, "[gq] missed: done %llu pushed %llu rpos %u fill %u next %p w %p r %p\n",
                    (unsigned long long)atomic_load(&gq_done), (unsigned long long)gq_pushed, gq_rpos, atomic_load(&gq_r->fill),
                    (void *)atomic_load(&gq_r->next), (void *)gq_w, (void *)gq_r);
                pthread_cond_signal(&gq_cv);
            }
        }
        atomic_store(&gq_waiting, 0);
        pthread_mutex_unlock(&gq_mx);
    }
    { void host_stall_end(void); host_stall_end(); }
    PROF_POP();
    g_gx_wait_s += gq_now() - t0;
    if (g_gx_sync_cp) g_gx_wait_cp_s += gq_now() - t0;
    if (who) gq_sync_who(__builtin_return_address(0), gq_now() - t0, 1);
}


void gq_sync_who(void *ra, double dt, int end) {
    static struct { void *ra; unsigned long long n; double s; } w[16];
    if (end == 2) { for (int i = 0; i < 16 && w[i].ra; i++) fprintf(stderr, "[gq] sync caller %p (gx_sync is at %p): %llu waits, %.2f s\n", w[i].ra, (void *)gx_sync, w[i].n, w[i].s); return; }
    for (int i = 0; i < 16; i++) { if (!w[i].ra) w[i].ra = ra; if (w[i].ra == ra) { if (end) w[i].s += dt; else w[i].n++; return; } }
}



int gx_sync_poll(void) {
    if (!gx_threaded || gq_is_worker || atomic_load(&gq_lent) == 2) return 1;
    gq_flush();
    if (atomic_load_explicit(&gq_done, memory_order_acquire) >= gq_pushed) return 1;
    for (int i = 0; i < 2000 && atomic_load_explicit(&gq_done, memory_order_acquire) < gq_pushed; i++) ;
    if (atomic_load_explicit(&gq_done, memory_order_acquire) >= gq_pushed) return 1;
    g_gx_polls_busy++;
    PROF_PUSH(PH_GXWAIT);
    pthread_mutex_lock(&gq_mx);
    atomic_store(&gq_waiting, 1);
    if (atomic_load(&gq_done) < gq_pushed) {
        struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts);
        ts.tv_nsec += 500000; if (ts.tv_nsec >= 1000000000) { ts.tv_sec++; ts.tv_nsec -= 1000000000; }
        pthread_cond_timedwait(&gq_cv_done, &gq_mx, &ts);
    }
    atomic_store(&gq_waiting, 0);
    pthread_mutex_unlock(&gq_mx);
    PROF_POP();
    return atomic_load_explicit(&gq_done, memory_order_acquire) >= gq_pushed;
}

void gx_ram_written(u32 addr, u32 len) {
    if (!gx_threaded) { render_ram_written(addr, len); return; }
    u8 b[8]; memcpy(b, &addr, 4); memcpy(b + 4, &len, 4);
    gq_push(GQ_RAMW, b, 8);
}
static void pe_enqueue(u64 pos, u32 reg, u32 val) {
    if (pe_n == PE_QN) { gx_sync(); gx_pe_deliver(-2); }
    PeEv *e = &pe_q[(pe_h + pe_n++) % PE_QN];
    e->pos = pos; e->reg = reg; e->val = val; e->t = gq_now();
    PE_LOG("queue BP %02x %06x at %llu (queued %d)\n", reg, val, (unsigned long long)pos, pe_n);
    atomic_store(&pe_watch, 1);

}














unsigned long long g_gpu_late_holds; double g_gpu_late_held_s;
static int pe_held; static double pe_held_t0;
static void pe_late_hold(void) {
    static double lim = -1;
    if (lim < 0) { const char *e = getenv("GPU_LATE_MS"); lim = (e ? atof(e) : 300.0) / 1000.0; }
    if (lim <= 0) return;
    void host_clock_hold_gpu(int on);
    double now = gq_now();
    int late = pe_n && now - pe_q[pe_h].t > lim && !pe_blocked(pe_q[pe_h].reg, pe_q[pe_h].val);
    if (late && !pe_held) { pe_held = 1; pe_held_t0 = now; g_gpu_late_holds++; host_clock_hold_gpu(1); }
    else if (!late && pe_held) { pe_held = 0; g_gpu_late_held_s += now - pe_held_t0; host_clock_hold_gpu(0); }
}






double g_gx_pe_wait_s;
double g_gx_pe_spin_s, g_gx_pe_wait_total_s;
static void pe_wait_count(u64 done) {
    static double last;
    double now = gq_now();
    if (pe_n && pe_q[pe_h].pos > done && rd32(0x800000E4u) == 0) {
        if (last > 0 && now - last < 0.05) { g_gx_pe_wait_s += now - last; g_gx_pe_wait_total_s += now - last; }
        last = now;
    } else last = 0;
}




static void pe_token_count(u64 done) {
    static double last;
    if (pe_n && pe_q[pe_h].pos > done) {
        double now = gq_now();
        if (last > 0 && now - last < 0.05) { g_gx_pe_wait_s += now - last; g_gx_pe_spin_s += now - last; g_gx_pe_wait_total_s += now - last; }
        last = now;
    } else last = 0;
}
void gx_pe_token_poll(void) {
    if (gx_threaded) pe_token_count(atomic_load_explicit(&gq_done, memory_order_acquire));
}
int gx_pe_wait_test(void) {
    double s = g_gx_pe_wait_s, s_sp = g_gx_pe_spin_s, s_tot = g_gx_pe_wait_total_s; int ok = 1;
    pe_n = 1; pe_h = 0; pe_q[0].pos = 100;
    u32 cur = rd32(0x800000E4u); wr32(0x800000E4u, 0);
    pe_wait_count(50); { double t = gq_now(); while (gq_now() - t < 0.001) ; } pe_wait_count(50);
    double a = g_gx_pe_wait_s;
    pe_wait_count(100);
    wr32(0x800000E4u, 0x80001000u); pe_wait_count(50); pe_wait_count(50);
    ok &= a > s && g_gx_pe_wait_s == a;

    pe_token_count(50); { double t = gq_now(); while (gq_now() - t < 0.001) ; } pe_token_count(50);
    double b = g_gx_pe_wait_s;
    pe_token_count(100); pe_token_count(100);
    ok &= b > a && g_gx_pe_wait_s == b && fabs((g_gx_pe_spin_s - s_sp) - (b - a)) < 1e-9 && fabs((g_gx_pe_wait_total_s - s_tot) - (b - s)) < 1e-9;
    wr32(0x800000E4u, cur); pe_n = 0; g_gx_pe_wait_s = s; g_gx_pe_spin_s = s_sp; g_gx_pe_wait_total_s = s_tot;
    return ok;
}
void gx_pe_deliver(int n) {
    extern int g_rr_mode; void rr_pe(int n);
    if (!pe_n) return;
    int k = 0;
    if (n >= 0) {
        for (; k < n && pe_n; k++) {
            PeEv *e = &pe_q[pe_h];
            if (gx_threaded && atomic_load_explicit(&gq_done, memory_order_acquire) < e->pos) gx_sync();
            bp_pe_irq_val(e->reg, e->val); pe_h = (pe_h + 1) % PE_QN; pe_n--;
        }
    } else {
        u64 done = gx_threaded ? atomic_load_explicit(&gq_done, memory_order_acquire) : ~0ull;
        while (pe_n && (n == -2 || pe_q[pe_h].pos <= done)) {
            PeEv *e = &pe_q[pe_h];
            if (n == -1 && pe_blocked(e->reg, e->val)) { static u64 last = ~0ull; if (e->pos != last) { last = e->pos; g_pe_held++; } break; }
            bp_pe_irq_val(e->reg, e->val); pe_h = (pe_h + 1) % PE_QN; pe_n--; k++;
        }
        if (k && g_rr_mode == 1) rr_pe(k);
        pe_late_hold();
        pe_wait_count(done);
    }
    if (!pe_n) atomic_store(&pe_watch, 0);
}
void gx_pe_flush(void) { gx_sync(); gx_pe_deliver(-2); }
static int gx_thread_start(void) {
    extern int render_gpu_ready(void);
    const char *e = getenv("GX_THREAD");
    if ((e && !atoi(e)) || !render_gpu_ready() || !g_gl_make_current_fn || getenv("CAPTURE_FRAME") || getenv("CAPTURE_FILE") ||
        getenv("DRAWLOG") || g_trace_gx) return 0;
    memcpy(fr_cp, cp_reg, sizeof fr_cp); fr_vs_ok = 0;
    gq_w = gq_r = gq_new_chunk(0);
    if (g_gl_make_current_fn(0)) { fprintf(stderr, "[gx] GX thread: could not release the GL context - staying single-threaded\n"); return 0; }
    gx_threaded = 1;
    if (pthread_create(&gq_thread, 0, gq_main, 0)) {
        gx_threaded = 0; g_gl_make_current_fn(1);
        fprintf(stderr, "[gx] GX thread: could not start - staying single-threaded\n");
        return 0;
    }
    fprintf(stderr, "[gx] GX thread on: command parsing + rendering run in parallel with the game (GX_THREAD=0 turns it off)\n");
    return 1;
}





int gx_ctx_borrow(int on) {
    static int held;
    if (!gx_threaded || gq_is_worker) return 0;
    if (on && !held) {
        u8 z[4] = {0};
        atomic_store(&gq_lent, 1);
        gq_push(GQ_LEND, z, 4);
        pthread_mutex_lock(&gq_mx);
        while (atomic_load(&gq_lent) != 2) gq_timedwait(&gq_cv_done);
        pthread_mutex_unlock(&gq_mx);
        if (g_gl_make_current_fn && g_gl_make_current_fn(1)) fprintf(stderr, "[gx] menu: could not take the GL context\n");
        held = 1;
    } else if (!on && held) {
        if (g_gl_make_current_fn) g_gl_make_current_fn(0);
        pthread_mutex_lock(&gq_mx);
        atomic_store(&gq_lent, 3); pthread_cond_broadcast(&gq_cv);
        pthread_mutex_unlock(&gq_mx);
        held = 0;
    }
    return held;
}






static void gx_drain_at_exit(void) {
    u64 target = *(volatile u64 *)&gq_pushed;
    double t0 = gq_now();
    while (atomic_load_explicit(&gq_done, memory_order_acquire) < target && gq_now() - t0 < 3.0) {
        pthread_mutex_lock(&gq_mx); pthread_cond_signal(&gq_cv); pthread_mutex_unlock(&gq_mx);
        struct timespec ts = {0, 1000000}; nanosleep(&ts, 0);
    }
    u64 done = atomic_load(&gq_done);
    if (done < target) {
        atomic_store(&gq_abandon, 1);
        fprintf(stderr, "[gx] exit: the GX thread was still %llu KB of work behind after 3 s (the game kept drawing) - stopped there\n",
                (unsigned long long)((target - done) >> 10));
    }
}
void gx_thread_stop(void) {
    if (!gx_threaded || gq_is_worker) return;
    if (gq_is_producer) gx_sync(); else gx_drain_at_exit();
    atomic_store(&gq_stop, 1);
    pthread_mutex_lock(&gq_mx); pthread_cond_signal(&gq_cv); pthread_mutex_unlock(&gq_mx);
    pthread_join(gq_thread, 0);
    gx_threaded = 0;
    if (g_gl_make_current_fn) g_gl_make_current_fn(1);
    if (getenv("GQ_SYNC_WHO")) gq_sync_who(NULL, 0, 2);
    if (g_gx_polls_busy) fprintf(stderr, "[gx] graphics status reads answered busy without waiting: %llu (CP_STATUS_NOWAIT=1, 02 #413)\n", g_gx_polls_busy);
    if (gq_capped) fprintf(stderr, "[gx] GX thread backlog over 64 MB: the game waited %llu time(s) for it to come down to 32 MB (02 #810)\n", gq_capped);
    fprintf(stderr, "[gx] GX thread: %llu records, %llu waits for draw-done/token, %llu missed wake-ups\n", (unsigned long long)gq_records,
            (unsigned long long)gq_syncs, (unsigned long long)gq_sync_timeouts);
}

static u32 fr_need;



static inline u32 fr_vsize(int vat) {
    if (!(fr_vs_ok & (1u << vat))) { fr_vs[vat] = (u32)vertex_size_r(fr_cp, vat); fr_vs_ok |= 1u << vat; }
    return fr_vs[vat];
}
#define FNEED(x) do { fr_need = (x); return 0; } while (0)
static u32 frame_one(const u8 *p, u32 avail) {
    u8 op = p[0];
    switch (op) {
    case 0x00: case 0x48: case 0x44: return 1;
    case 0x08: if (avail < 6) FNEED(6); fr_cp[p[1]] = rdbuf32(p + 2); if (p[1] >= 0x50 && p[1] < 0xA0) fr_vs_ok = 0; return 6;
    case 0x10: { if (avail < 5) FNEED(5); u32 h = rdbuf32(p + 1), n = (h >> 16) + 1; if (n > 0x100 || (h & 0xFFFF) + n > 0x1100) return 1;
                 if (avail < 5 + 4 * n) FNEED(5 + 4 * n); return 5 + 4 * n; }
    case 0x20: case 0x28: case 0x30: case 0x38: if (avail < 5) FNEED(5); return 5;
    case 0x40: if (avail < 9) FNEED(9); return 9;
    case 0x61: if (avail < 5) FNEED(5); return 5;
    }
    if (op >= 0x80 && op < 0xC0) {
        if (avail < 3) FNEED(3);
        u32 n = (u32)p[1] << 8 | p[2], total = 3 + n * fr_vsize(op & 7);
        if (avail < total) FNEED(total);
        return total;
    }
    return 1;
}


int g_cp_ctrl_written;
static int cp_ctrl_written(void) { return g_cp_ctrl_written; }



static void cp_set_ptrs(u32 rp, u32 wp);
static void cp_put(u32 off, u32 v);
static u32 cp_ptr(u32 off);



#define FIFOEV_N 512
static struct { u32 vi, a, b, lr, thr; char kind; } fifo_ev[FIFOEV_N];
static unsigned fifo_ev_n;
void gx_fifo_ev(char kind, u32 a, u32 b) {
    extern unsigned g_vi_fields; extern Ctx *g_ctx;
    unsigned i = fifo_ev_n++ % FIFOEV_N;
    fifo_ev[i].vi = g_vi_fields; fifo_ev[i].kind = kind; fifo_ev[i].a = a; fifo_ev[i].b = b;
    fifo_ev[i].lr = g_ctx ? g_ctx->lr : 0; fifo_ev[i].thr = g_mem ? rd32(0x800000E4) : 0;
}
static void fifo_ev_dump(void) {
    unsigned n = fifo_ev_n < FIFOEV_N ? fifo_ev_n : FIFOEV_N;
    fprintf(stderr, "[gx] FIFO events before it (oldest first; C = CP control write, L = CP clear, R = pointer register write, "
            "O/o = over the high watermark on/off, U/u = under the low one, I = interrupt taken (exception, PI cause & mask), "
            "T = thread switch, W = gather pipe emptied, B = GP stopped at the breakpoint, K = GP read on):\n");
    for (unsigned k = 0; k < n; k++) {
        unsigned i = (fifo_ev_n - n + k) % FIFOEV_N;
        fprintf(stderr, "[gx]   VI %u %c %08x %08x (lr %08x, thread %08x)\n", fifo_ev[i].vi, fifo_ev[i].kind, fifo_ev[i].a, fifo_ev[i].b, fifo_ev[i].lr, fifo_ev[i].thr);
    }
}
static void gx_parse_pending(void);
static u32 imm_skip_addr = ~0u;









static u32 gpl_addr = ~0u, gpl_n;
unsigned long long g_gx_gather_skips;




static u32 bp_gp_done;
void gx_gather_reset(void) {
    {
        static long flv = -2, fln; extern unsigned g_vi_fields; extern Ctx *g_ctx;
        if (flv == -2) { const char *e = getenv("FIFOREG_LOG"); flv = e ? atol(e) : -1; fln = e && strchr(e, ':') ? atol(strchr(e, ':') + 1) : 400; }
        if (flv >= 0 && g_vi_fields >= (unsigned)flv && fln-- > 0)
            fprintf(stderr, "[fiforeg] VI %u mtspr WPAR (gather pipe emptied, %u bytes were in it) (lr %08x)\n", g_vi_fields, gp_n, g_ctx ? g_ctx->lr : 0);
    }
    gx_fifo_ev('W', gp_n, HWREG(0x3014) & 0x03FFFFFFu);
    gp_n = 0; gp_live = 0;




    bp_gp_done = 0;
}







static int bp_held;








static int bp_async(void) {
    static int m = -1;
    if (m < 0) { extern int g_rr_mode; int rr_bp_mode(void);
        const char *e = getenv("GX_BP_ASYNC");
        m = gx_pe_async() && (g_rr_mode == 2 ? rr_bp_mode() : !(e && atoi(e) == 0)); }
    return m;
}
static int bp_seen(void) { return bp_async() ? cp_bp_vis : cp_bp_hit; }
int gx_bp_async(void) { return bp_async(); }
unsigned long long g_cp_bp_hits;
int gx_cp_bp_status(void) { return bp_seen(); }


int gx_cp_nowait_setting(const char *e) { return !(e && *e && atoi(e) <= 0); }
int gx_cp_status_nowait(void) { return gx_cp_nowait_setting(getenv("CP_STATUS_NOWAIT")); }



int gx_cp_fifo_status(void);
u32 gx_cp_status_busy_word(u32 lo) { return (((u32)gx_cp_fifo_status() & 3u) | (bp_seen() ? 0x10u : 0)) << 16 | (lo & 0xFFFF); }








static int cp_ovf, cp_unf = 1;
static unsigned long long g_cp_ovf_irqs;
static void cp_update_irq(void) {
    u32 cr = HWREG(0x0000) & 0xFFFF;
    if ((bp_seen() && (cr & 0x22) == 0x22) || (cp_ovf && (cr & 4)) || (cp_unf && (cr & 8) && g_cp_ovf_irqs)) pi_raise(0x800);
    else pi_clear(0x800);
}
static u32 cp_fifo_size(void) { u32 b = cp_ptr(0x20), e = cp_ptr(0x24); return e > b ? (e & ~31u) + 32 - b : 0; }
static u32 cp_distance(void) {
    u32 r = cp_ptr(0x38), w = cp_ptr(0x34), n = cp_fifo_size();
    return !n ? 0 : w >= r ? w - r : w + n - r;
}

static void cp_fifo_level(void) {
    u32 d = cp_distance(), hi = cp_ptr(0x28), lo = cp_ptr(0x2C);
    cp_put(0x30, d);
    int ovf = hi && d > hi, unf = d == 0 || d < lo;
    if (ovf && !cp_ovf && (HWREG(0x0000) & 4)) {
        g_cp_ovf_irqs++;
        extern unsigned g_vi_fields;
        if (g_cp_ovf_irqs <= 2)
            fprintf(stderr, "[gx] FIFO high watermark: the game wrote %u KB ahead of the GP waiting at its breakpoint (VI field %u) - "
                    "overflow interrupt, the game waits for the GP like on the hardware\n", d >> 10, g_vi_fields);
    }
    u32 cr = HWREG(0x0000) & 0xFFFF;
    int was = (cp_ovf && (cr & 4)) || (cp_unf && (cr & 8) && g_cp_ovf_irqs);
    if (ovf != cp_ovf) gx_fifo_ev(ovf ? 'O' : 'o', d, cr);
    if (unf != cp_unf) gx_fifo_ev(unf ? 'U' : 'u', d, cr);
    cp_ovf = ovf; cp_unf = unf;
    int now = (cp_ovf && (cr & 4)) || (cp_unf && (cr & 8) && g_cp_ovf_irqs);


    if (now && !was) pi_raise(0x800);
    else if (was && !now) cp_update_irq();
}


void gx_cp_clear(u32 v) {
    u32 cr = HWREG(0x0000) & 0xFFFF;
    gx_fifo_ev('L', v, cr);
    int was = (cp_ovf && (cr & 4)) || (cp_unf && (cr & 8) && g_cp_ovf_irqs);
    if (v & 1) cp_ovf = 0;
    if (v & 2) cp_unf = 0;
    if (was && !((cp_ovf && (cr & 4)) || (cp_unf && (cr & 8) && g_cp_ovf_irqs))) cp_update_irq();
}









int gx_cp_idle(void) { return !(cp_bp_hit && (HWREG(0x0000) & 2) && (cp_distance() || bp_held)); }
int gx_cp_fifo_status(void) {
    return (cp_ovf ? 1 : 0) | ((g_cp_ovf_irqs ? cp_unf : 1) ? 2 : 0);
}

static int bplog_on(void) {
    static long v = -2; extern unsigned g_vi_fields;
    if (v == -2) { const char *e = getenv("GXBP_LOG"); v = e ? atol(e) : -1; }
    return v >= 0 && g_vi_fields >= (unsigned)v && g_vi_fields <= (unsigned)v + 1;
}
static void cp_bp_reached(void) {
    if (!cp_bp_hit) { cp_bp_hit = 1; g_cp_bp_hits++; gxw_inval(); gx_fifo_ev('B', cp_ptr(0x38), cp_ptr(0x34));
        if (bp_async()) pe_enqueue(gx_threaded ? gq_pushed : 0, PE_BP_REACHED, ++bp_gen & 0xFFFFFF);
    }
    cp_update_irq();
}
int g_gxkick_trace;

static int gx_pipe_fast = -1;



static u32 gx_direct_v; static int gx_direct_init_done;
static void gx_direct_init(void) {
    if (gx_direct_init_done) return;
    gx_direct_init_done = 1;
    const char *e = getenv("GX_STORE_DIRECT"), *v = getenv("GX_DIRECT_VERIFY");
    gx_direct_v = (e && atoi(e) == 0) ? 0 : (v && atoi(v)) ? 2 : 1;

    const char *f = getenv("GX_STORE_FAST");
    g_gxw.slow_pipe = !(f && atoi(f) == 0);
}












static const u8 gx_hdr_need[256] = {
    [0x00] = 1, [0x44] = 1, [0x48] = 1, [0x08] = 6, [0x10] = 5, [0x20] = 5, [0x28] = 5, [0x30] = 5, [0x38] = 5,
    [0x40] = 9, [0x61] = 5,
    [0x80 ... 0xBF] = 3,
};
static int gx_parse_fast_v = -1;
static int gx_parse_thread_tried;
unsigned long long g_gx_parse_skips, g_gx_parse_mismatch;
static void gx_parse_fast_table(void) {
    for (int i = 0; i < 256; i++) g_gxw.hdr[i] = gx_parse_fast_v == 1 && gx_parse_thread_tried ? gx_hdr_need[i] : 0;
}
static void gx_parse_fast_init(void) {
    if (gx_parse_fast_v >= 0) return;
    const char *e = getenv("GX_PARSE_FAST"), *v = getenv("GX_PARSE_VERIFY");
    gx_parse_fast_v = (e && atoi(e) == 0) ? 0 : (v && atoi(v)) ? 2 : 1;
    gx_parse_fast_table();
}
void gx_set_parse_fast(int v) { gx_parse_fast_v = v; gx_parse_fast_table(); }
static inline int gx_pipe_fast_on(void) { if (__builtin_expect(gx_pipe_fast < 0, 0)) { const char *e = getenv("GX_PIPE_FAST"); gx_pipe_fast = !e || atoi(e) != 0; } return gx_pipe_fast; }
void gx_set_pipe_fast(int on) { gx_pipe_fast = on; gx_direct_init(); gxw_inval(); }
void gx_store_slow(u32 a, u32 v, int size) { gx_store_pipe(a, v, size); }
void gx_set_store_fast(int v) { gx_direct_init(); g_gxw.slow_pipe = (u32)v; }
void gx_set_store_direct(int v) { gx_direct_init(); gx_direct_v = (u32)v; gxw_inval(); }
void gx_direct_invalidate(void) { gxw_inval(); }
int gx_test_pipe_fast(void) { return gx_pipe_fast; }
unsigned long long gx_test_prims(void) { return n_prims; }
unsigned long long g_gx_fast_cmds, g_gx_fast_bursts;
unsigned long long g_gx_cached_writes, g_gx_direct_stale;
unsigned long long g_gx_rec_writes, g_gx_rec_bursts;

void gx_test_pipe_state(u32 *o) {
    o[0] = gp_n; o[1] = gp_live; o[2] = imm_skip_addr; o[3] = imm_skip_n; o[4] = gpl_addr; o[5] = gpl_n; o[6] = pipe_len; o[7] = pending;
    o[8] = 0; for (u32 i = 0; i < gp_n; i++) o[8] = o[8] * 31 + gp[i];
}




static inline __attribute__((always_inline)) void gx_pi_fifo(u32 *base, u32 *end, u32 *wp) {
    u32 rawend = HWREG(0x3010) & 0x07FFFFFFu;
    *base = HWREG(0x300C) & 0x03FFFFE0u; *end = (rawend & 0x07FFFFE0u) + ((rawend & 31) ? 32 : 0); *wp = HWREG(0x3014) & 0x03FFFFFFu;
}









static int gx_pipe_rec_now(void) {
    u32 *hr = gx_hwr_p;
    if (!(gx_pipe_fast > 0 && hr && cp_ctrl_written() && gx_direct_v == 1 && gp_live == 0)) return 0;
    if (hr[0x0000 >> 2] & 0x10) return 0;
    u32 base, end, wp; gx_pi_fifo(&base, &end, &wp);
    return end > base;
}
static int gx_pipe_ok_now(void) {
    u32 *hr = gx_hwr_p;
    if (!(gx_pipe_fast > 0 && hr && cp_ctrl_written())) return 0;
    u32 cr = hr[0x0000 >> 2];
    if ((cr & 0x11) != 0x11 || ((cr & 2) && cp_bp_hit)) return 0;
    u32 base, end, wp; gx_pi_fifo(&base, &end, &wp);
    u32 pk = (wp & 0xFFFF) << 16 | ((wp >> 16) & 0xFFFF);
    return end > base && imm_skip_addr == wp && hr[0x34 >> 2] == pk && hr[0x38 >> 2] == pk && hr[0x30 >> 2] == 0;
}
#ifndef GC_WRITE_WATCH


static void __attribute__((noinline)) gx_pipe_burst_fast(u32 val, int size, u32 base, u32 end, u32 wp) {
    u8 b[4];
    if (size == 4) { u32 be = __builtin_bswap32(val); memcpy(b, &be, 4); }
    else if (size == 2) { b[0] = (u8)(val >> 8); b[1] = (u8)val; }
    else b[0] = (u8)val;
    memcpy(pipe_buf + pipe_len, b, (size_t)size); pipe_len += (u32)size;
    u32 k = 32 - gp_n;
    memcpy(gp + gp_n, b, k);
    if (wp == gpl_addr) gpl_addr = ~0u;
    memcpy(g_mem + wp, gp, 32); wp += 32;
    if (wp >= end) wp = base;
    gp_n = (u32)size - k; if (gp_n) memcpy(gp, b + k, gp_n);
    HWREG(0x3014) = (HWREG(0x3014) & ~0x03FFFFFFu) | wp;
    n_bytes += (u64)size;
    cp_set_ptrs(wp, wp); imm_skip_addr = wp; imm_skip_n = gp_n; gp_live = gp_n;
    g_gxw.ok = gx_direct_v;
    g_gx_fast_bursts++;
    gx_parse_pending();
}

static void __attribute__((noinline)) gx_pipe_burst_rec(u32 val, int size, u32 base, u32 end, u32 wp) {
    u8 b[4];
    if (size == 4) { u32 be = __builtin_bswap32(val); memcpy(b, &be, 4); }
    else if (size == 2) { b[0] = (u8)(val >> 8); b[1] = (u8)val; }
    else b[0] = (u8)val;
    u32 k = 32 - gp_n;
    memcpy(gp + gp_n, b, k);
    if (wp == gpl_addr) gpl_addr = ~0u;
    memcpy(g_mem + wp, gp, 32); wp += 32;
    if (wp >= end) wp = base;
    gp_n = (u32)size - k; if (gp_n) memcpy(gp, b + k, gp_n);
    HWREG(0x3014) = (HWREG(0x3014) & ~0x03FFFFFFu) | wp;
    n_bytes += (u64)size;
    g_gx_rec_bursts++;
}
#endif


static u32 gx_parse_need(void) {
    const u8 *p = pipe_buf; u32 len = pipe_len; u8 op = p[0];
    u32 h = gx_hdr_need[op];
    if (len < h) return h;
    if (op == 0x10) {
        u32 x = rdbuf32(p + 1), n = (x >> 16) + 1;
        if (n > 0x100 || (x & 0xFFFF) + n > 0x1100) return 0;
        return len < 5 + 4 * n ? 5 + 4 * n : 0;
    }
    if (op >= 0x80 && op < 0xC0) {
        u32 n = (u32)p[1] << 8 | p[2], t = 3 + n * (gx_threaded ? fr_vsize(op & 7) : (u32)vertex_size(op & 7));
        return len < t ? t : 0;
    }
    return 0;
}

u32 g_gx_parse_test_bias;
static int __attribute__((noinline)) gx_parse_predict(void) {
    u32 need = gx_parse_need();
    if (gx_parse_fast_v == 2) {
        if (need) need += g_gx_parse_test_bias;
        u32 len0 = pipe_len;
        g_gx_fast_cmds++; gx_parse_pending();
        int bad = need ? (pending != need || pipe_len != len0) : (pipe_len == len0 && pending > pipe_len);
        if (bad && g_gx_parse_mismatch++ < 8) { extern unsigned g_vi_fields;
            fprintf(stderr, "[gx] GX-PARSE-FAST MISMATCH: predicted %u bytes for the command %02x %02x %02x (%u there), the parse says "
                    "pending %u, %u left (VI field %u)\n", need, pipe_buf[0], len0 > 1 ? pipe_buf[1] : 0, len0 > 2 ? pipe_buf[2] : 0, len0,
                    pending, pipe_len, g_vi_fields); }
        return 1;
    }
    if (!need) return 0;
    pending = need; g_gx_parse_skips++;
    return 1;
}
typedef u32 __attribute__((aligned(1), may_alias)) gx_u32u;
typedef u16 __attribute__((aligned(1), may_alias)) gx_u16u;

static inline __attribute__((always_inline)) void gx_pipe_append_fast(u32 val, int size) {
    if (size == 4) { u32 be = __builtin_bswap32(val); *(gx_u32u *)(pipe_buf + pipe_len) = be; *(gx_u32u *)(gp + gp_n) = be; }
    else if (size == 2) { u16 be = __builtin_bswap16((u16)val); *(gx_u16u *)(pipe_buf + pipe_len) = be; *(gx_u16u *)(gp + gp_n) = be; }
    else { pipe_buf[pipe_len] = (u8)val; gp[gp_n] = (u8)val; }
    pipe_len += (u32)size; gp_n += (u32)size;
    n_bytes += (u64)size;
    imm_skip_n = gp_n; gp_live = gp_n;
    if (pipe_len >= pending) {
        if (gx_parse_fast_v > 0 && gx_parse_thread_tried && gx_parse_predict()) return;
        g_gx_fast_cmds++; gx_parse_pending();
    }
}

#define GX_SUM(val, size) (g_rr_gx_sum = (g_rr_gx_sum ^ ((u64)(val) + (u64)(size) * 0x9E3779B97F4A7C15ull)) * 0x100000001B3ull)

static void __attribute__((noinline)) gx_pipe_write_full(u32 val, int size);
void gx_pipe_write(u32 val, int size) {
    GX_SUM(val, size);

















    u32 *hr = gx_hwr_p;
    if (gx_pipe_fast > 0 && hr && (size == 4 || size == 2 || size == 1) && cp_ctrl_written() && pipe_len + (u32)size <= pipe_cap) {
        u32 cr = hr[0x0000 >> 2];
        if ((cr & 0x11) == 0x11 && !((cr & 2) && cp_bp_hit)) {
            u32 base, end, wp; gx_pi_fifo(&base, &end, &wp);
            u32 pk = (wp & 0xFFFF) << 16 | ((wp >> 16) & 0xFFFF);
            if (end > base && imm_skip_addr == wp && hr[0x34 >> 2] == pk && hr[0x38 >> 2] == pk && hr[0x30 >> 2] == 0) {
                if (gp_n + (u32)size < 32) {
                    g_gxw.ok = gx_direct_v;
                    gx_pipe_append_fast(val, size);
                    return;
                }
#ifndef GC_WRITE_WATCH
                if (!(cr & 2) && !cp_bp_hit && wp + 32 <= end && wp + 32 <= MEM1_SIZE) { gx_pipe_burst_fast(val, size, base, end, wp); return; }
#endif
            }
        }
    }
    gx_pipe_write_full(val, size);
}




void gx_pipe_write_c(u32 val, int size) {
    u32 ok = g_gxw.ok;
    if (ok == 3 && (size == 4 || size == 2 || size == 1)) {
        g_gx_rec_writes++;
        if (gp_n + (u32)size < 32) {
            GX_SUM(val, size);
            u8 *q = gp + gp_n;
            if (size == 4) { u32 be = __builtin_bswap32(val); memcpy(q, &be, 4); }
            else if (size == 2) { q[0] = (u8)(val >> 8); q[1] = (u8)val; }
            else q[0] = (u8)val;
            gp_n += (u32)size; n_bytes += (u64)size;
            return;
        }
#ifndef GC_WRITE_WATCH
        u32 base, end, wp; gx_pi_fifo(&base, &end, &wp);
        if (wp + 32 <= end && wp + 32 <= MEM1_SIZE) { GX_SUM(val, size); gx_pipe_burst_rec(val, size, base, end, wp); return; }
#endif
        gx_pipe_write(val, size); return;
    }
    if (__builtin_expect(ok != 0, 1) && (size == 4 || size == 2 || size == 1)) {
        g_gx_cached_writes++;
        if (ok == 2 && !gx_pipe_ok_now()) {
            if (g_gx_direct_stale++ < 8) { extern unsigned g_vi_fields;
                fprintf(stderr, "[gx] GX-STORE-DIRECT STALE: the cached FIFO fast-path flag was set but its conditions no longer hold "
                        "(VI field %u, CP control %04x, PI wp %08x, CP wp/rp %08x/%08x, imm_skip %08x, bp hit %d) - a writer does not clear it\n",
                        g_vi_fields, HWREG(0x0000) & 0xFFFF, HWREG(0x3014), HWREG(0x34), HWREG(0x38), imm_skip_addr, cp_bp_hit); }
            gxw_inval(); gx_pipe_write(val, size); return;
        }
        if (pipe_len + (u32)size <= pipe_cap) {
            if (gp_n + (u32)size < 32) { GX_SUM(val, size); gx_pipe_append_fast(val, size); return; }
#ifndef GC_WRITE_WATCH
            u32 *hr = gx_hwr_p, cr = hr[0x0000 >> 2];
            u32 base, end, wp; gx_pi_fifo(&base, &end, &wp);
            if (!(cr & 2) && !cp_bp_hit && wp + 32 <= end && wp + 32 <= MEM1_SIZE) { GX_SUM(val, size); gx_pipe_burst_fast(val, size, base, end, wp); return; }
#endif
        }
    }
    gx_pipe_write(val, size);
}
static void __attribute__((noinline)) gx_pipe_write_full_(u32 val, int size);
static void __attribute__((noinline)) gx_pipe_write_full(u32 val, int size) {
    gx_pipe_write_full_(val, size);
    g_gxw.ok = gx_direct_v && gx_pipe_ok_now() ? gx_direct_v : gx_pipe_rec_now() ? 3 : 0;
}
static void __attribute__((noinline)) gx_pipe_write_full_(u32 val, int size) {
    (void)gx_pipe_fast_on(); (void)gx_hwr(); gx_direct_init();








    u32 base, end, wp; gx_pi_fifo(&base, &end, &wp);





    u8 bytes[4]; int nb = size <= 4 ? size : 4;
    if (nb == 4) { u32 be = __builtin_bswap32(val); memcpy(bytes, &be, 4); }
    else for (int i = 0; i < nb; i++) bytes[i] = (u8)(val >> (8 * (nb - 1 - i)));
    if (pipe_len + (u32)nb > pipe_cap) {
        while (pipe_len + (u32)nb > pipe_cap) pipe_cap = pipe_cap ? pipe_cap * 2 : 1 << 16;
        pipe_buf = realloc(pipe_buf, pipe_cap);
        if (!pipe_buf) { fprintf(stderr, "[gx] out of memory for the command buffer\n"); abort(); }
    }
    if (nb == 4) memcpy(pipe_buf + pipe_len, bytes, 4); else memcpy(pipe_buf + pipe_len, bytes, (size_t)nb);
    pipe_len += (u32)nb;
    int bp_reach = 0, bursts = 0;
    u32 bpa = ~0u; int imm_now = 0;
    if (gp_n + (u32)nb >= 32) {
        bpa = (HWREG(0x0000) & 2) && !cp_bp_hit ? ((HWREG(0x3C) & 0xFFFF) << 16 | (HWREG(0x3C) >> 16)) & 0x03FFFFFFu : ~0u;

        imm_now = !cp_ctrl_written() || ((HWREG(0x0000) & 0x11) == 0x11 && !((HWREG(0x0000) & 2) && cp_bp_hit));
    }
    if (end > base && gp_n + (u32)nb < 32) {
        if (nb == 4) memcpy(gp + gp_n, bytes, 4); else memcpy(gp + gp_n, bytes, (size_t)nb);
        gp_n += (u32)nb;
    } else if (end > base) {
        for (int i = 0; i < nb; i++) {
            gp[gp_n++] = bytes[i];
            if (gp_n == 32) {
                if (cp_bp_hit && bp_held && (HWREG(0x0000) & 0x10)) {

                    u32 r0 = cp_ptr(0x38), w0 = cp_ptr(0x34), n0 = cp_fifo_size(), b0 = cp_ptr(0x20);
                    u32 unread = !n0 ? 0 : w0 >= r0 ? w0 - r0 : w0 + n0 - r0;
                    if (n0 && wp >= b0 && wp < b0 + n0 && unread && unread + 32 >= n0) {
                        static unsigned long long nov; extern unsigned g_vi_fields;
                        if (!nov++) { fprintf(stderr, "[gx] FIFO OVERRUN: the game's writes caught up with the GP waiting at its breakpoint "
                                            "(burst at %08x over unread %08x..%08x, VI field %u) - commands lost\n", wp, r0, w0, g_vi_fields);
                                      fifo_ev_dump(); }
                    }
                }
                if (gp_live && !imm_now) { gpl_addr = wp; gpl_n = gp_live; }
                else if (wp == gpl_addr) gpl_addr = ~0u;
                gp_live = 0;
#ifndef GC_WRITE_WATCH
                if (wp + 32 <= end && wp + 32 <= MEM1_SIZE) { memcpy(g_mem + wp, gp, 32); wp += 32; }
                else
#endif
                for (int k = 0; k < 32; k++) { wr8(0x80000000u | wp, gp[k]); wp++; if (wp >= end) wp = base; }
                if (wp >= end) wp = base;
                gp_n = 0;
                bursts++;
                if (wp == bpa) bp_reach = 1;
            }
        }
    }
    if (end > base) HWREG(0x3014) = (HWREG(0x3014) & ~0x03FFFFFFu) | wp;
    else if (!(HWREG(0x0000) & 0x10) && cp_ctrl_written()) {


        static unsigned long long dropped; dropped += size;
        if (dropped == (unsigned long long)size || (dropped & 0xFFFFF) < (unsigned)size)
            fprintf(stderr, "[gx] DROPPED: %llu bytes written to the GPU pipe while it is unlinked and the RAM FIFO window is "
                    "empty (base %08x end %08x wptr %08x)\n", dropped, HWREG(0x300C), HWREG(0x3010), HWREG(0x3014));
    }
    n_bytes += size;


    static u64 n_recorded;
    if (!(HWREG(0x0000) & 0x10) && cp_ctrl_written()) {
        pipe_len -= size;
        if (!n_recorded++ && g_trace_gx) fprintf(stderr, "[gx] display list recording (FIFO unlinked)\n");
        return;
    }



    if (!(HWREG(0x0000) & 0x01) && cp_ctrl_written()) {
        pipe_len -= size;
        if (end > base) cp_put(0x34, wp);
        return;
    }




    if ((HWREG(0x0000) & 2) && cp_bp_hit && cp_ctrl_written()) {


        if (!bp_held && bplog_on()) fprintf(stderr, "[gxbp] held from here: wp %08x gp_n %u bursts %d (parsed prefix %u)\n", wp, gp_n, bursts, bursts ? 0 : gp_n - (u32)nb);
        if (!bp_held) { bp_held = 1; bp_gp_done = bursts ? 0 : gp_n - (u32)nb; }
        else if (bursts) bp_gp_done = 0;
        pipe_len -= size;
        if (end > base) { cp_put(0x34, wp); if (bursts) cp_fifo_level(); }
        return;
    }
    if (end > base) { cp_set_ptrs(wp, wp); imm_skip_addr = wp; imm_skip_n = gp_n; }
    gp_live = gp_n;
    gx_parse_pending();
    if (bp_reach && cp_ctrl_written() && bplog_on()) fprintf(stderr, "[gxbp] breakpoint reached live: wp %08x gp_n %u pending %u pipe %u\n", wp, gp_n, pending, pipe_len);
    if (bp_reach && cp_ctrl_written()) cp_bp_reached();
}

static u32 cp_ptr(u32 off) { u32 w = HWREG(off); return ((w & 0xFFFF) << 16 | (w >> 16)) & 0x03FFFFFFu; }
static void cp_put(u32 off, u32 v) { HWREG(off) = (v & 0xFFFF) << 16 | ((v >> 16) & 0xFFFF); gxw_inval(); }
static void cp_set_ptrs(u32 rp, u32 wp) { cp_put(0x34, wp); cp_put(0x38, rp); HWREG(0x30) = 0; gxw_inval(); }




void gx_cp_kick(void) {
    gxw_inval();
    u32 cr = HWREG(0x0000) & 0xFFFF;
    gx_fifo_ev('C', cr, cp_ptr(0x3C));
    if (!(cr & 2)) { if (cp_bp_hit) bp_gen++; cp_bp_hit = cp_bp_vis = 0; }
    cp_update_irq();
    if (!(cr & 1)) return;
    u32 base = cp_ptr(0x20), end = cp_ptr(0x24), rp = cp_ptr(0x38), wp = cp_ptr(0x34), wp_real;
    int stop_bp = 0;
    if (cr & 2) {
        u32 bp = cp_ptr(0x3C);
        if (rp == bp) { cp_bp_reached(); return; }




        if (cp_bp_hit) { cp_bp_hit = cp_bp_vis = 0; bp_gen++; }
        if (rp != wp && (rp < wp ? (bp > rp && bp <= wp) : (bp > rp || bp <= wp)) && bp >= base && bp <= end + 32) {
            stop_bp = 1;
        }
        if (stop_bp) { wp_real = wp; wp = bp; } else wp_real = wp;
    } else wp_real = wp;
    if (bplog_on()) fprintf(stderr, "[gxbp] kick cr %02x rp %08x wp %08x bp %08x stop %d hit %d held %d gp_n %u done %u skip %08x/%u pipe %u pending %u PIwp %08x\n",
                            cr, rp, wp, (cr & 2) ? cp_ptr(0x3C) : 0, stop_bp, cp_bp_hit, bp_held, gp_n, bp_gp_done, imm_skip_addr, imm_skip_n, pipe_len, pending, HWREG(0x3014) & 0x03FFFFFFu);
    if (rp == wp && bp_held && !cp_bp_hit && (cr & 0x10) && wp_real == (HWREG(0x3014) & 0x03FFFFFFu)) {


        if (gp_n > bp_gp_done) {
            while (pipe_len + gp_n > pipe_cap) { pipe_cap = pipe_cap ? pipe_cap * 2 : 1 << 16; pipe_buf = realloc(pipe_buf, pipe_cap); }
            memcpy(pipe_buf + pipe_len, gp + bp_gp_done, gp_n - bp_gp_done); pipe_len += gp_n - bp_gp_done;
            gx_parse_pending();
        }
        imm_skip_addr = wp_real; imm_skip_n = gp_n;
        bp_held = 0;
        return;
    }
    if (rp == wp || base >= end || end > MEM1_SIZE) return;
    {
        static const char *kd = (const char *)1; if (kd == (const char *)1) kd = getenv("GXKICK_DUMP");
        static unsigned long long nd; nd++;
        if (kd && rp < wp && wp <= MEM1_SIZE) { char fn[512]; snprintf(fn, sizeof fn, "%s/kick_%05llu_%08x.bin", kd, nd, rp);
            FILE *f = fopen(fn, "wb"); if (f) { fwrite(g_mem + rp, 1, wp - rp, f); fclose(f); } }
    }
    if (rp == imm_skip_addr && imm_skip_n && rp < wp && rp + imm_skip_n <= wp) {
        if (getenv("GXKICK_LOG")) fprintf(stderr, "[gxkick] skipping %u bytes at %08x (parsed live in immediate mode)\n", imm_skip_n, rp);
        rp += imm_skip_n;
    }
    imm_skip_addr = ~0u;
    if (gpl_addr != ~0u && rp <= gpl_addr && gpl_addr < (rp <= wp ? wp : ~0u)) {

        if (rp == gpl_addr && rp + gpl_n <= wp) {
            if (getenv("GXKICK_LOG")) fprintf(stderr, "[gxkick] skipping %u bytes at %08x (ran from the previous linked FIFO before the switch)\n", gpl_n, rp);
            rp += gpl_n; g_gx_gather_skips++;
        }
        gpl_addr = ~0u;
    }
    static unsigned long long nkick, nbytes; nkick++;
    {   static int tk = -1; if (tk < 0) tk = getenv("GXKICK_TRACE") ? atoi(getenv("GXKICK_TRACE")) : 0;
        g_gxkick_trace = tk && nkick >= (unsigned long long)tk; }
    static int klog = -1; if (klog < 0) klog = getenv("GXKICK_LOG") ? atoi(getenv("GXKICK_LOG")) : 0;
    if (klog && nkick <= (unsigned long long)klog) {
        extern unsigned g_vi_fields;
        fprintf(stderr, "[gxkick] #%llu VI %u: GP FIFO %08x..%08x read %08x write %08x (%u bytes) | first", nkick, g_vi_fields, base, end, rp, wp,
                wp >= rp ? wp - rp : ((end & ~31u) + 32 - rp) + (wp - base));
        for (int k = 0; k < 12; k++) fprintf(stderr, " %02x", g_mem[(rp + k) & 0x01FFFFFF]);
        fprintf(stderr, " | last");
        for (int k = 40; k > 0; k--) fprintf(stderr, " %02x", g_mem[(wp - k) & 0x01FFFFFF]);
        fprintf(stderr, " | PI wp %08x\n", HWREG(0x3014) & 0x03FFFFFFu);
    }
    for (int part = 0; part < 2; part++) {
        u32 a = rp, b = wp;
        if (rp > wp) { if (part == 0) b = (end & ~31u) + 32; else { a = base; b = wp; } }
        else if (part == 1) break;
        if (b > MEM1_SIZE || a >= b) continue;
        u32 n = b - a;
        while (pipe_len + n > pipe_cap) {
            pipe_cap = pipe_cap ? pipe_cap * 2 : 1 << 16;
            pipe_buf = realloc(pipe_buf, pipe_cap);
            if (!pipe_buf) { fprintf(stderr, "[gx] out of memory for the command buffer\n"); abort(); }
        }
        if (pending && getenv("GXKICK_LOG"))
            fprintf(stderr, "[gxkick] waiting for an incomplete command needing %u bytes (%u here): %02x %02x %02x %02x %02x %02x\n",
                    pending, pipe_len, pipe_buf[0], pipe_buf[1], pipe_buf[2], pipe_buf[3], pipe_buf[4], pipe_buf[5]);
        if (pipe_len && getenv("GXKICK_LOG")) {
            fprintf(stderr, "[gxkick] %u bytes already waiting in the parse buffer before this kick:", pipe_len);
            for (u32 k = 0; k < pipe_len && k < 24; k++) fprintf(stderr, " %02x", pipe_buf[k]);
            fprintf(stderr, "\n");
        }
        memcpy(pipe_buf + pipe_len, g_mem + a, n); pipe_len += n; nbytes += n;
        gx_parse_pending();
    }
    if (stop_bp) gx_fifo_ev('K', rp, wp);
    if (stop_bp) { cp_set_ptrs(wp, wp_real); cp_put(0x30, cp_distance()); cp_bp_reached(); cp_fifo_level(); return; }
    if (bp_held && (cr & 0x10) && wp_real == (HWREG(0x3014) & 0x03FFFFFFu)) {



        if (gp_n > bp_gp_done) {
            while (pipe_len + gp_n > pipe_cap) { pipe_cap = pipe_cap ? pipe_cap * 2 : 1 << 16; pipe_buf = realloc(pipe_buf, pipe_cap); }
            memcpy(pipe_buf + pipe_len, gp + bp_gp_done, gp_n - bp_gp_done); pipe_len += gp_n - bp_gp_done;
            gx_parse_pending();
        }
        imm_skip_addr = wp_real; imm_skip_n = gp_n;
        bp_held = 0;
    }
    gx_fifo_ev('K', rp, wp_real);
    cp_set_ptrs(wp_real, wp_real);
    cp_fifo_level();
    if (nkick == 1) fprintf(stderr, "[gx] multi-buffer FIFO mode: the GP executes RAM buffers handed over by the game "
                            "(first: %08x..%08x)\n", rp, wp);
}




unsigned long long g_gx_aborts;
void gx_fifo_reset(void) {
    extern unsigned g_vi_fields;
    if (g_gx_aborts++ < 4)
        fprintf(stderr, "[gx] GPU ABORT: the game reset the GPU FIFO at VI field %u (GXAbortFrame: its GPU-hang watchdog fired - "
                "the GX thread was too slow for it; dropped %u gather + %u unparsed bytes)\n", g_vi_fields, gp_n, pipe_len);
    gp_n = 0; gp_live = 0; pipe_len = 0; pending = 0;
    gxw_inval();
}
static void gx_parse_pending(void) {

    if (pipe_len < pending) return;
    pending = 0;
    if (!gx_parse_thread_tried) { gx_thread_start(); gx_parse_thread_tried = 1; gx_parse_fast_init(); gx_parse_fast_table(); }
    if (gx_threaded) {
        u32 pos = 0, from = 0;
        while (pos < pipe_len) {
            u32 n = frame_one(pipe_buf + pos, pipe_len - pos);
            if (!n) { pending = fr_need; break; }
            int bp = pipe_buf[pos] == 0x61 && n == 5;
            int pe = bp && (pipe_buf[pos + 1] == 0x45 || pipe_buf[pos + 1] == 0x47 || pipe_buf[pos + 1] == 0x48);
            u32 pev = 0;
            if (bp) {
                u32 r = pipe_buf[pos + 1], raw = (u32)pipe_buf[pos + 2] << 16 | (u32)pipe_buf[pos + 3] << 8 | pipe_buf[pos + 4];
                if (r == 0xFE) fr_mask = raw;
                else { if (pe) { u32 *m = &fr_pe[r == 0x45 ? 0 : r == 0x47 ? 1 : 2]; *m = (*m & ~fr_mask) | (raw & fr_mask); pev = *m; }
                       fr_mask = 0xFFFFFF; }
            }
            pos += n;
            if (pe && gx_pe_async()) {
                gq_cmds(pipe_buf + from, pos - from); from = pos;
                gq_flush();
                pe_enqueue(gq_pushed, pipe_buf[pos - 4], pev);
            } else if (pe) {
                gq_cmds(pipe_buf + from, pos - from); from = pos;
                gx_sync();
                bp_pe_irq(pipe_buf[pos - 4]);
            }
        }
        if (pos > from) gq_cmds(pipe_buf + from, pos - from);
        if (pos) { memmove(pipe_buf, pipe_buf + pos, pipe_len - pos); pipe_len -= pos; }
        return;
    }
    u32 pos = 0;
    parse_lo = pipe_buf;
    extern int g_gxkick_trace;
    while (pos < pipe_len) {
        if (g_gxkick_trace) fprintf(stderr, "[gxtrace] %05x: %02x %02x %02x %02x %02x %02x\n", pos, pipe_buf[pos], pipe_buf[pos + 1],
                                    pipe_buf[pos + 2], pipe_buf[pos + 3], pipe_buf[pos + 4], pipe_buf[pos + 5]);
        u32 n = parse_one(pipe_buf + pos, pipe_len - pos, 0);
        if (!n) { pending = parse_need; break; }
        capture_bytes(pipe_buf + pos, n);
        pos += n;
    }
    if (pos) { memmove(pipe_buf, pipe_buf + pos, pipe_len - pos); pipe_len -= pos; }
}


void gx_replay(const u8 *p, u32 n) {
    u32 pos = 0;
    parse_lo = p;
    while (pos < n) {
        u32 k = parse_one(p + pos, n - pos, 0);
        if (!k) break;
        pos += k;
    }
}

void gx_stats(void) {
    fprintf(stderr, "[gx] %llu bytes, %llu primitives, %llu vertices\n",
            (unsigned long long)n_bytes, (unsigned long long)n_prims, (unsigned long long)n_verts);
    if (g_pe_held || g_pe_merged)
        fprintf(stderr, "[gx] draw-done/token events held until the game acknowledged the previous one: %llu; merged with a pending one: %llu"
                "%s\n", g_pe_held, g_pe_merged, g_pe_merged ? " (a game counting frames in its draw-done callback loses one per merge, 02 #260)" : "");
    if (g_gx_pe_wait_total_s > 0)
        fprintf(stderr, "[gx] game waited for its pictures (GX thread behind): %.2f s in total, %.2f s of it spinning on the token register\n",
                g_gx_pe_wait_total_s, g_gx_pe_spin_s);
    {
        extern unsigned long long g_gx_fifo_bytes;
        fprintf(stderr, "[gx] FIFO writes: %llu bytes from the game, %llu writes through the cached entry, %llu fast commands, %llu fast bursts%s%s\n",
                g_gx_fifo_bytes, g_gx_cached_writes, g_gx_fast_cmds, g_gx_fast_bursts, gx_direct_v == 0 ? " (GX_STORE_DIRECT=0)" : gx_direct_v == 2 ? " (GX_DIRECT_VERIFY)" : "",
                g_gx_direct_stale ? " - STALE cached flags found (see above)" : "");
        if (g_gx_rec_writes) fprintf(stderr, "[gx] FIFO recording (unlinked, multi-buffer): %llu writes + %llu bursts took the short route (v1.99f)\n",
                                     g_gx_rec_writes, g_gx_rec_bursts);
        fprintf(stderr, "[gx] FIFO parse: %llu parse attempts saved by the command-size prediction%s%s\n", g_gx_parse_skips,
                gx_parse_fast_v == 0 ? " (GX_PARSE_FAST=0)" : gx_parse_fast_v == 2 ? " (GX_PARSE_VERIFY)" : "",
                g_gx_parse_mismatch ? " - MISMATCHES found (see above)" : "");
    }
    if (g_cp_bp_hits) fprintf(stderr, "[gx] FIFO breakpoint: the GP stopped %llu times (the game paces frames with it)\n", g_cp_bp_hits);
    if (g_cp_ovf_irqs) fprintf(stderr, "[gx] FIFO high watermark reached %llu times while the GP waited at its breakpoint (the game waited for it)\n", g_cp_ovf_irqs);
    if (desync_reports) fprintf(stderr, "[gx] DESYNC total: %d spot(s) where the command stream could not be read (first 3 shown above)\n", desync_reports);


    fprintf(stderr, "[gx] at exit: CP control %04x, breakpoint %s (%s) at %08x, GP read %08x write %08x, %u byte(s) waiting in the "
            "parse buffer%s, gather pipe %u byte(s), held since a breakpoint: %s\n", HWREG(0x0000) & 0xFFFF,
            (HWREG(0x0000) & 2) ? "on" : "off", cp_bp_hit ? "GP stopped there" : "not reached", cp_ptr(0x3C), cp_ptr(0x38),
            cp_ptr(0x34), pipe_len, pending ? " (an incomplete command)" : "", gp_n, bp_held ? "yes" : "no");
}


void gx_test_bp(u32 v) { u8 b[5] = {0x61, (u8)(v >> 24), (u8)(v >> 16), (u8)(v >> 8), (u8)v}; parse_one(b, 5, 0); }




void gx_state_save(StBuf *b) {
    SB_VAR(b, g_cp); SB_VAR(b, g_bp); SB_VAR(b, g_xf); SB_VAR(b, bp_mask);
    u32 pe[2 * PE_QN + 1]; pe[0] = (u32)pe_n;
    for (int i = 0; i < pe_n; i++) { PeEv *e = &pe_q[(pe_h + i) % PE_QN]; pe[1 + 2 * i] = e->reg; pe[2 + 2 * i] = e->val; }
    sb_put(b, "pe_q", pe, 4 * (1 + 2 * pe_n));
    SB_VAR(b, fr_pe); SB_VAR(b, fr_mask);
    SB_VAR(b, gp); SB_VAR(b, gp_n);
    sb_put(b, "pipe_buf", pipe_buf ? pipe_buf : (u8 *)"", pipe_len); SB_VAR(b, pending);
    SB_VAR(b, cp_bp_hit); SB_VAR(b, cp_bp_vis); SB_VAR(b, bp_held); SB_VAR(b, bp_gp_done); SB_VAR(b, cp_ovf); SB_VAR(b, cp_unf);
    SB_VAR(b, g_cp_ovf_irqs); SB_VAR(b, imm_skip_addr); SB_VAR(b, imm_skip_n); SB_VAR(b, g_cp_ctrl_written);
    SB_VAR(b, gp_live); SB_VAR(b, gpl_addr); SB_VAR(b, gpl_n);
}
void gx_state_load(StRead *r) {
    gxw_inval();
    SR_VAR(r, g_cp); SR_VAR(r, g_bp); SR_VAR(r, g_xf); SR_VAR(r, bp_mask);
    unsigned long n; const u32 *pe = sr_find(r, "pe_q", &n);
    pe_h = 0; pe_n = 0;
    if (pe && n >= 4) {
        int k = (int)pe[0]; if (k > PE_QN || (unsigned long)(4 * (1 + 2 * k)) > n) k = 0;
        double now = gq_now();
        for (int i = 0; i < k; i++) pe_q[i] = (PeEv){0, pe[1 + 2 * i], pe[2 + 2 * i], now};
        pe_n = k;
        if (k) { atomic_store(&pe_watch, 1); g_irq_check = 1; }
    }
    SR_VAR(r, fr_pe); SR_VAR(r, fr_mask);
    SR_VAR(r, gp); SR_VAR(r, gp_n);
    const u8 *pb = sr_find(r, "pipe_buf", &n);
    pipe_len = 0;
    if (pb && n) { if (n > pipe_cap) { pipe_cap = (u32)n; pipe_buf = realloc(pipe_buf, pipe_cap); } memcpy(pipe_buf, pb, n); pipe_len = (u32)n; }
    SR_VAR(r, pending);
    cp_bp_vis = -1; SR_VAR(r, cp_bp_hit); SR_VAR(r, cp_bp_vis); if (cp_bp_vis < 0) cp_bp_vis = cp_bp_hit;
    SR_VAR(r, bp_held); SR_VAR(r, bp_gp_done); SR_VAR(r, cp_ovf); SR_VAR(r, cp_unf);
    SR_VAR(r, g_cp_ovf_irqs); SR_VAR(r, imm_skip_addr); SR_VAR(r, imm_skip_n); SR_VAR(r, g_cp_ctrl_written);
    gp_live = 0; gpl_addr = ~0u; gpl_n = 0;
    SR_VAR(r, gp_live); SR_VAR(r, gpl_addr); SR_VAR(r, gpl_n);
    memcpy(fr_cp, g_cp, sizeof fr_cp); fr_vs_ok = 0;
    g_rs_gen++; g_cp_gen++; g_xf_gen++;
}


unsigned long long g_efb_peeks;














typedef struct { short x, y; int kind; u32 val; double at; } PeekAns;
#define PEEK_ANS 128
#define PEEK_AGE 0.25
#define PEEK_PX_S 600.0
static PeekAns peek_ans[PEEK_ANS]; static unsigned peek_ans_n;
static pthread_mutex_t peek_mx = PTHREAD_MUTEX_INITIALIZER;
unsigned long long g_efb_peeks_late;












#define PA_TRY_N 120
#define PA_TRY_OK 0.85
#define PA_WIN 240
#define PA_LATE_OK 0.60
#define PA_REST 1800
static int peek_late = -1;
static int pa_phase, pa_n, pa_close, pa_rest;
unsigned long long g_peek_auto_ons, g_peek_auto_offs, g_peek_checked, g_peek_close;
typedef struct { short x, y; int kind; u32 given; } PeekPend;
#define PEEK_PEND 64
static PeekPend pend[PEEK_PEND]; static unsigned pend_n;
int gx_peek_late_mode(void) {
    if (peek_late < 0) { const char *e = getenv("PEEK_LATE");
        peek_late = !e || !*e || !strcmp(e, "auto") ? 2 : atoi(e) > 0; }
    return peek_late; }
int gx_peek_late_on(void) { return gx_peek_late_mode() != 0; }
void gx_test_peek_late(int on) { peek_late = on; pa_phase = pa_n = pa_close = pa_rest = 0; }
int gx_peek_close(u32 a, u32 b, int z) {
    if (z) { u32 d = a > b ? a - b : b - a; return d <= 0x40000; }
    for (int s = 0; s < 32; s += 8) { int d = (int)((a >> s) & 255) - (int)((b >> s) & 255); if (d > 4 || d < -4) return 0; }
    return 1;
}

static void pa_note(int close) {
    pa_n++; pa_close += close;
    if (pa_phase == 0 && pa_n >= PA_TRY_N) {
        int ok = pa_close >= PA_TRY_OK * pa_n; pa_phase = ok ? 1 : 2; pa_rest = PA_REST;
        if (ok) { g_peek_auto_ons++;
            if (g_peek_auto_ons == 1) fprintf(stderr, "[peek] fast screen reads switched on by themselves: %d of %d late answers "
                                        "would have been close to the exact one (PEEK_LATE automatic)\n", pa_close, pa_n); }
        pa_n = pa_close = 0;
    } else if (pa_phase == 1 && pa_n >= PA_WIN) {
        if (pa_close < PA_LATE_OK * pa_n) { pa_phase = 2; pa_rest = PA_REST; g_peek_auto_offs++;
            if (g_peek_auto_offs <= 3) fprintf(stderr, "[peek] fast screen reads off for a while: only %d of %d late answers were "
                                         "close to the exact one\n", pa_close, pa_n); }
        pa_n = pa_close = 0;
    }
}

static int pa_late_now(void) {
    int m = gx_peek_late_mode(), r;
    if (m != 2) return m;
    pthread_mutex_lock(&peek_mx);
    if (pa_phase == 2 && --pa_rest <= 0) { pa_phase = 0; pa_n = pa_close = 0; }
    r = pa_phase == 1;
    pthread_mutex_unlock(&peek_mx);
    return r;
}
static void pa_try(u32 would, u32 exact, int z) { pthread_mutex_lock(&peek_mx); if (pa_phase == 0) pa_note(gx_peek_close(would, exact, z)); pthread_mutex_unlock(&peek_mx); }
static void pend_add(int x, int y, int z, u32 given) {
    pthread_mutex_lock(&peek_mx);
    PeekPend *p = &pend[pend_n++ % PEEK_PEND]; p->x = (short)x; p->y = (short)y; p->kind = z ? 2 : 1; p->given = given;
    pthread_mutex_unlock(&peek_mx);
}
int gx_peek_auto_report(char *b, int n) {
    if (gx_peek_late_mode() != 2) return 0;
    snprintf(b, n, "automatic: on %llu time(s), off %llu; %llu of %llu late answers close to the exact one",
             g_peek_auto_ons, g_peek_auto_offs, g_peek_close, g_peek_checked);
    return 1;
}

void gx_peek_answer(int x, int y, int z, u32 val);
void gx_peek_forget(void);
int gx_peek_auto_selftest(char *w, int n) {
    #define AT(c, ...) do { if (!(c)) { snprintf(w, n, __VA_ARGS__); gx_test_peek_late(0); gx_peek_forget(); return 1; } } while (0)
    AT(gx_peek_close(0x800000, 0x840000, 1) && !gx_peek_close(0x800000, 0x840001, 1) && gx_peek_close(0xff102030, 0xfb142434, 0)
       && !gx_peek_close(0xff102030, 0xff102035, 0), "closeness: depth 1/64 of its range, colour 4 per channel");
    gx_test_peek_late(1); AT(pa_late_now(), "PEEK_LATE=1: not late");
    gx_test_peek_late(0); AT(!pa_late_now(), "PEEK_LATE=0: late");
    gx_test_peek_late(2); gx_peek_forget();
    for (int i = 0; i < PA_TRY_N - 1; i++) { AT(!pa_late_now(), "late while trying (read %d)", i); pa_try(0x100000, 0x100000, 1); }
    AT(!pa_late_now(), "late after %d reads (a game that reads rarely must stay exact)", PA_TRY_N - 1);
    pa_try(0x100000, 0x100000, 1);
    AT(pa_late_now(), "not late after %d close reads", PA_TRY_N);
    gx_test_peek_late(2); gx_peek_forget();
    for (int i = 0; i < PA_TRY_N; i++) pa_try(0x100000, i % 5 ? 0x100000 : 0x900000, 1);
    AT(!pa_late_now() && pa_phase == 2, "late with only 80 %% of the tried answers close (phase %d)", pa_phase);
    for (int i = 0; i < PA_REST; i++) pa_late_now();
    AT(pa_phase == 0, "not trying again after %d resting reads (phase %d)", PA_REST, pa_phase);
    for (int i = 0; i < PA_TRY_N; i++) pa_try(0x200, 0x204, 0);
    AT(pa_late_now(), "not late after a second try");

    unsigned long long c0 = g_peek_checked, k0 = g_peek_close;
    pend_add(10, 20, 1, 0x500000); gx_peek_answer(10, 20, 1, 0x500100);
    gx_peek_answer(10, 20, 1, 0x500100);
    pend_add(11, 20, 1, 0x500000); gx_peek_answer(11, 20, 0, 0x500000);
    AT(g_peek_checked - c0 == 1 && g_peek_close - k0 == 1, "a landed read checked %llu late answers (%llu close), want 1 (1)",
       g_peek_checked - c0, g_peek_close - k0);
    for (int i = 0; i < PA_WIN; i++) { pend_add(i, 1, 1, 0x100000); gx_peek_answer(i, 1, 1, i % 10 < 7 ? 0x100000 : 0xF00000); }
    AT(pa_late_now(), "off with 70 %% of a block close (want on down to %.0f %%)", PA_LATE_OK * 100);
    for (int i = 0; i < PA_WIN; i++) { pend_add(i, 2, 1, 0x100000); gx_peek_answer(i, 2, 1, i % 2 ? 0x100000 : 0xF00000); }
    AT(!pa_late_now() && pa_phase == 2, "still late with 50 %% of a block close (a game that needs the exact answer)");
    gx_test_peek_late(2); for (int i = 0; i < PA_TRY_N; i++) pa_try(1, 1, 1);
    gx_peek_forget(); AT(!pa_late_now() && pa_phase == 0, "a loaded state did not start over at trying");
    gx_test_peek_late(0); gx_peek_forget();
    snprintf(w, n, "exact while trying (%d reads), on at %.0f %% close, rests %d reads, off below %.0f %% of a %d block, checked when the read lands",
             PA_TRY_N, PA_TRY_OK * 100, PA_REST, PA_LATE_OK * 100, PA_WIN);
    return 0;
    #undef AT
}

void gx_peek_answer(int x, int y, int z, u32 val) {
    pthread_mutex_lock(&peek_mx);
    for (unsigned i = 0; i < PEEK_PEND; i++) {
        PeekPend *p = &pend[(pend_n + i) % PEEK_PEND];
        if (p->kind != (z ? 2 : 1) || p->x != x || p->y != y) continue;
        int c = gx_peek_close(p->given, val, z); p->kind = 0;
        g_peek_checked++; g_peek_close += c;
        if (peek_late == 2 && pa_phase == 1) pa_note(c);
        break;
    }
    PeekAns *a = &peek_ans[peek_ans_n++ % PEEK_ANS];
    a->x = (short)x; a->y = (short)y; a->kind = z ? 2 : 1; a->val = val; a->at = gq_now();
    pthread_mutex_unlock(&peek_mx);
}

int gx_peek_lookup(int x, int y, int z, u32 *val) {
    int best = -1; double bd = 0, now = gq_now();
    pthread_mutex_lock(&peek_mx);
    for (int i = 0; i < PEEK_ANS; i++) {
        const PeekAns *a = &peek_ans[i];
        double age = now - a->at;
        if (a->kind != (z ? 2 : 1) || age > PEEK_AGE) continue;
        double dx = a->x - x, dy = a->y - y, dt = age * PEEK_PX_S, d = dx * dx + dy * dy + dt * dt;
        if (best < 0 || d < bd) { best = i; bd = d; }
    }
    if (best >= 0) *val = peek_ans[best].val;
    pthread_mutex_unlock(&peek_mx);
    return best >= 0;
}
unsigned g_peek_epoch;
void gx_peek_forget(void) { pthread_mutex_lock(&peek_mx); memset(peek_ans, 0, sizeof peek_ans); memset(pend, 0, sizeof pend);
    g_peek_epoch++; pa_phase = pa_n = pa_close = pa_rest = 0; pthread_mutex_unlock(&peek_mx); }

u32 gx_efb_peek_exact(u32 addr) {
    u32 render_efb_peek(u32);
    if (!gx_threaded) return render_efb_peek(addr);
    gq_push(GQ_PEEK, (const u8 *)&addr, 4); gx_sync();
    return gq_peek_val;
}
u32 gx_efb_peek(u32 addr) {
    void rr_efb_peek(u32 *); extern int g_rr_mode; u32 v = 0;
    int x = (addr >> 2) & 0x3FF, y = (addr >> 12) & 0x3FF, z = (addr >> 22) & 1, late = 0;
    g_efb_peeks++;

    if (gx_threaded && g_rr_mode != 2 && gx_peek_late_on() && x < 640 && y < 528   && gx_peek_lookup(x, y, z, &v)) {
        if (pa_late_now()) {
            if (peek_late == 2) pend_add(x, y, z, v);
            gq_push(GQ_PEEKL, (const u8 *)&addr, 4); g_efb_peeks_late++; late = 1;
        } else { u32 would = v; v = gx_efb_peek_exact(addr); if (peek_late == 2) pa_try(would, v, z); }
    } else v = gx_efb_peek_exact(addr);
    rr_efb_peek(&v);
    { static int dbg = -1; if (dbg < 0) dbg = getenv("PEEK_DEBUG") != NULL;
      if (dbg) { extern unsigned g_vi_fields; fprintf(stderr, "[peek] %s %d,%d = %08x%s field %u\n", z ? "depth" : "colour", x, y, v, late ? " (late)" : "", g_vi_fields); } }
    return v;
}

void gx_ram_xfb(const u8 *rec, u32 n) {
    void render_ram_xfb(const u8 *p);
    if (!gx_threaded) { render_ram_xfb(rec); return; }
    gq_push(GQ_XFB, rec, n);
}


int g_layered_on;
void gx_vi_fb(u32 fb) {
    void render_vi_fb(u32);
    if (!__atomic_load_n(&g_layered_on, __ATOMIC_RELAXED)) return;
    if (!gx_threaded) { render_vi_fb(fb); return; }
    gq_push(GQ_VIFB, (const u8 *)&fb, 4);
}

void gx_state_worker(int op) {
    void render_state_worker(int op);
    if (!gx_threaded) { render_state_worker(op); return; }
    u32 v = (u32)op; gq_push(GQ_STATE, (const u8 *)&v, 4);
    gx_sync();
}


void gx_state_quiesce(int for_load) {
    if (for_load && pe_held) { void host_clock_hold_gpu(int on); pe_held = 0; host_clock_hold_gpu(0); }
    gx_sync();
    gx_state_worker(for_load ? 3 : 1);
}
