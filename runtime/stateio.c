

#include "ppc.h"
#include "pollfast.h"
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "modules.h"
#include <time.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <direct.h>
#endif
#include "rt_mkdirs.h"
int state_card_on(void);
#define MKDIR_EARLY(p) rt_mkdirs(p)
#define MAX_DEPTH 256
typedef struct { int kind; u32 ctx, pc, r1, lr; int fiber, problem, coro; } Parked;
int ctx_parked(Parked *out, int max);
int ctx_current_fiber_id(void);
int state_chain_fr(u32 pc, u32 r1, u32 lr, u32 *fn, u32 *pcs, u32 *frames, int max);
void state_chain_regs(const u32 *g);
void resume_set_plan(const u32 *fn, const u32 *pc, int n);
void resume_set_sj(int n, const int *frame, const u32 *site, const u32 *env, const u32 *sp, const u32 *lr);
#define MAX_SJ_PLAN 64




#define STATE_MAGIC "SNTLST01"
#define RAM_BYTES 0x01800000u
typedef struct { int kind; u32 ctx, ipc, sp; } ResumeTarget;
extern ResumeTarget g_rs;
extern int g_rr_mode;
extern u32 g_vi_fields;
extern volatile u32 g_irq_pc;
void *g_state_pending;
static unsigned long g_state_pending_n;
static int pending_is_undo;
static int req_kind; static char req_path[1024]; static unsigned req_since;
static int req_auto, req_auto_failed;
unsigned g_state_vm_skips;
static int auto_rebase;
static int rw_rebase;
char g_state_last_msg[256];

static void msg(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
#include <stdarg.h>
volatile int g_state_msg_seq;
static void msg(const char *fmt, ...) {
    va_list a; va_start(a, fmt); vsnprintf(g_state_last_msg, sizeof g_state_last_msg, fmt, a); va_end(a);
    g_state_msg_seq++;
    fprintf(stderr, "[state] %s\n", g_state_last_msg);
}
void platform_thumb_request(void); int platform_thumb_pending(void);
int platform_thumb_get(unsigned char *rgb, int max, int *w, int *h);
static unsigned req_skip;
PF_HOOK_DECL(g_pf_hook_state);
void state_request_save(const char *path) { req_auto = 0; snprintf(req_path, sizeof req_path, "%s", path); req_kind = 1; req_skip = 0; req_since = g_vi_fields; PF_HOOK_SET(g_pf_hook_state); g_irq_check = 1; platform_thumb_request(); }
void state_request_load(const char *path) { req_auto = 0; snprintf(req_path, sizeof req_path, "%s", path); req_kind = 2; req_skip = 0; req_since = g_vi_fields; PF_HOOK_SET(g_pf_hook_state); g_irq_check = 1; }


void rt_state_save(StBuf *b);  void rt_state_load(StRead *r);
void irq_state_save(StBuf *b); void irq_state_load(StRead *r);
void hw_state_save(StBuf *b);  void hw_state_load(StRead *r);
void gx_state_save(StBuf *b);  void gx_state_load(StRead *r);
void render_state_save(StBuf *b); void render_state_load(StRead *r);
void snd_ax_state_save(StBuf *b);  void snd_ax_state_load(StRead *r);
void snd_zelda_state_save(StBuf *b); void snd_zelda_state_load(StRead *r);
void dtk_state_save(StBuf *b); void dtk_state_load(StRead *r);
void sndfrom_state_save(StBuf *b); void sndfrom_state_load(StRead *r);
void exi_state_save(StBuf *b); void exi_state_load(StRead *r); int exi_state_busy(void);
void gx_state_quiesce(int for_load); void gx_state_worker(int op); void gx_sync(void);
void host_clock_hold(int on);
void ctx_save_regs(Ctx *c, u32 ctx, u32 srr0, u32 srr1);
int ctx_current_is_coro(void);
int ctx_rebuild_thread(Ctx *c, int coro, u32 fn);
void ctx_forget_all(void);
void modules_state_reset(void);
void hdtex_state_reset(void);
void exi_state_reinsert(void);
void platform_audio_reset(void);
void (*g_state_reboot)(void);
static void state_reboot(void) { if (g_state_reboot) g_state_reboot(); fprintf(stderr, "[state] no restart point\n"); abort(); }
int capture_active(void);


typedef struct { int kind, coro, n, fiber, nsj; u32 ctx, ipc, sp; u32 fn[MAX_DEPTH], pc[MAX_DEPTH], fr[MAX_DEPTH];
                 int sj_frame[MAX_SJ_PLAN]; u32 sj_site[MAX_SJ_PLAN], sj_env[MAX_SJ_PLAN], sj_sp[MAX_SJ_PLAN], sj_lr[MAX_SJ_PLAN]; } TRec;
#define MAX_THREADS 64
static int thread_map(Ctx *c, TRec *t, int *nt, char *why, int whyn) {
    static Parked p[MAX_THREADS * 4]; int n = ctx_parked(p, MAX_THREADS * 4 - 1), k = 0;
    { int ctx_stack_fibers(void);
      if (ctx_stack_fibers()) { snprintf(why, whyn, "the game switches its own guest stacks (%d stack fibers) - not saved yet", ctx_stack_fibers()); return 0; } }
    for (int i = 0; i < n; i++) {
        TRec *r = &t[k];
        if (p[i].kind == -1) continue;
        if (k >= MAX_THREADS - 1) { snprintf(why, whyn, "too many threads"); return 0; }
        r->fiber = p[i].fiber; r->nsj = 0;
        if (p[i].kind == -2) { snprintf(why, whyn, "an interrupt handler is running"); return 0; }
        if (p[i].problem) { snprintf(why, whyn, "a thread is inside a setjmp of an outer frame"); return 0; }
        if (p[i].kind == 2 && !p[i].pc) { snprintf(why, whyn, "a thread was interrupted where no guest position is known"); return 0; }
        r->kind = p[i].kind; r->coro = p[i].kind == 3 || p[i].coro; r->ctx = p[i].ctx; r->ipc = p[i].pc; r->sp = p[i].r1;
        { static u32 g[32]; int ok = p[i].ctx >= 0x80000000u && p[i].ctx < 0x817FFF00u;
          for (int j = 0; j < 32; j++) g[j] = ok ? rd32(p[i].ctx + 4u * (u32)j) : 0;
          state_chain_regs(ok ? g : 0); }
        r->n = state_chain_fr(p[i].pc, p[i].r1, p[i].kind == 2 ? p[i].lr : 0, r->fn, r->pc, r->fr, MAX_DEPTH);
        state_chain_regs(0);
        if (r->n <= 0) { snprintf(why, whyn, "thread at %08x cannot be described (%d)", p[i].pc, r->n); return 0; }
        k++;
    }
    TRec *r = &t[k];
    r->kind = 0; r->coro = ctx_current_is_coro(); r->ctx = 0; r->ipc = g_irq_pc; r->sp = c->r[1];
    r->fiber = ctx_current_fiber_id(); r->nsj = 0;
    state_chain_regs(c->r);
    r->n = state_chain_fr(g_irq_pc, c->r[1], c->lr, r->fn, r->pc, r->fr, MAX_DEPTH);
    state_chain_regs(0);
    if (r->n <= 0) { snprintf(why, whyn, "the running thread at %08x cannot be described (%d)", g_irq_pc, r->n); return 0; }
    *nt = k + 1;


    for (int i = 0; i < n; i++) {
        if (p[i].kind != -1) continue;
        for (int j = 0; j < *nt; j++) {
            TRec *x = &t[j];
            if (x->fiber != p[i].fiber) continue;
            for (int d = 0; d < x->n; d++)
                if (x->fr[d] == p[i].r1 && x->nsj < MAX_SJ_PLAN) {
                    x->sj_frame[x->nsj] = d; x->sj_site[x->nsj] = p[i].pc; x->sj_env[x->nsj] = p[i].ctx;
                    x->sj_sp[x->nsj] = p[i].r1; x->sj_lr[x->nsj] = p[i].lr; x->nsj++;
                    break;
                }
        }
    }
    return 1;
}

static char *game_id(char *out) { for (int i = 0; i < 6; i++) { int ch = rd8(0x80000000u + i); out[i] = ch >= 32 && ch < 127 ? ch : '?'; } out[6] = 0; return out; }


static void cpu_put(StBuf *b, const Ctx *c) {
    sb_put(b, "cpu.r", c->r, sizeof c->r); sb_put(b, "cpu.f", c->f, sizeof c->f); sb_put(b, "cpu.ps1", c->ps1, sizeof c->ps1);
    sb_put(b, "cpu.cr", c->cr, sizeof c->cr);
    u32 v[9] = {c->lr, c->ctr, c->xer_so, c->xer_ov, c->xer_ca, c->xer_bc, c->fpscr, c->msr, c->reserve};
    sb_put(b, "cpu.regs", v, sizeof v); sb_put(b, "cpu.resaddr", &c->reserve_addr, 4);
    sb_put(b, "cpu.sr", c->sr, sizeof c->sr); sb_put(b, "cpu.spr", c->spr, sizeof c->spr);
}
static int cpu_get(StRead *r, Ctx *c) {
    u32 v[9];
    if (!sr_get(r, "cpu.r", c->r, sizeof c->r) || !sr_get(r, "cpu.regs", v, sizeof v)) return 0;
    sr_get(r, "cpu.f", c->f, sizeof c->f); sr_get(r, "cpu.ps1", c->ps1, sizeof c->ps1); sr_get(r, "cpu.cr", c->cr, sizeof c->cr);
    c->lr = v[0]; c->ctr = v[1]; c->xer_so = v[2]; c->xer_ov = v[3]; c->xer_ca = v[4]; c->xer_bc = v[5]; c->fpscr = v[6]; ppc_fpscr_sync(c);
    c->msr = v[7]; c->reserve = v[8];
    sr_get(r, "cpu.resaddr", &c->reserve_addr, 4);
    sr_get(r, "cpu.sr", c->sr, sizeof c->sr); sr_get(r, "cpu.spr", c->spr, sizeof c->spr);
    return 1;
}

int g_state_in_replay_ok;
unsigned g_state_fault_waits;

static int state_build(Ctx *c, StBuf *b, char *why, int whyn) {
    static TRec t[MAX_THREADS]; int nt = 0;





    if (g_rr_mode == 2 && !g_state_in_replay_ok) { snprintf(why, whyn, "not while a recording is replayed"); return 0; }
    if (capture_active()) { snprintf(why, whyn, "not while a frame capture records"); return 0; }
    if (exi_state_busy()) { snprintf(why, whyn, "the memory card is busy"); return 0; }


    { int mmu_fault_depth(void); extern unsigned g_state_fault_waits;
      if (mmu_fault_depth()) { g_state_fault_waits++; snprintf(why, whyn, "the game is loading a memory page (virtual memory)"); return 0; } }
    if (!thread_map(c, t, &nt, why, whyn)) return 0;





    if (req_auto && g_rr_mode == 1) { extern int g_mmu_on; extern unsigned g_state_vm_skips;
        for (int i = 0; g_mmu_on && i < nt; i++) for (int j = 0; j < t[i].n; j++)
            if (t[i].fn[j] && t[i].fn[j] < 0x80000000u) {
                if (g_state_vm_skips++ < 3) fprintf(stderr, "[state] automatic save skipped for now: thread %d runs code in virtual memory (%08x) - a restart from it might not rebuild\n", i + 1, t[i].fn[j]);
                snprintf(why, whyn, "a thread runs code in virtual memory"); return 0; } }


    if (g_rr_mode == 1) { void rr_segment_end(const char *); rr_segment_end("a save state is being made"); }
    host_clock_hold(1);
    gx_state_quiesce(0);
    char gid[7]; extern const char g_engine_version[];
    sb_put(b, "game", game_id(gid), 6);
    sb_put(b, "engine", g_engine_version, strlen(g_engine_version));
    sb_put(b, "vi", &g_vi_fields, 4);
    { static unsigned char th[2 + 2 + 3 * 200 * 150]; int w = 0, h = 0;
      if (platform_thumb_get(th + 4, 3 * 200 * 150, &w, &h)) { th[0] = (unsigned char)w; th[1] = (unsigned char)(w >> 8);
          th[2] = (unsigned char)h; th[3] = (unsigned char)(h >> 8); sb_put(b, "thumb", th, 4 + 3 * w * h); } }
    sb_put(b, "ram", g_mem, RAM_BYTES);
    cpu_put(b, c);
    rt_state_save(b); irq_state_save(b); hw_state_save(b); gx_state_save(b); render_state_save(b);
    snd_ax_state_save(b); snd_zelda_state_save(b); dtk_state_save(b); exi_state_save(b);
    sndfrom_state_save(b);
    if (state_card_on()) { const unsigned char *exi_card_image(unsigned *); unsigned cn = 0;
        const unsigned char *ci = exi_card_image(&cn); if (ci) sb_put(b, "cardimg", ci, cn); }
    StBuf tb = {0};
    for (int i = 0; i < nt; i++) {
        static const char *kn[] = {"running", "OSSaveContext", "interrupt", "setjmp"};
        fprintf(stderr, "[state]   thread %d: %s, %d frames, outermost %08x, at %08x in %08x%s\n", i + 1,
                t[i].kind >= 0 && t[i].kind <= 3 ? kn[t[i].kind] : "?", t[i].n, t[i].fn[0], t[i].pc[t[i].n - 1], t[i].fn[t[i].n - 1],
                t[i].nsj ? " (+ outer setjmps)" : "");
        u32 h[7] = {(u32)t[i].kind, (u32)t[i].coro, (u32)t[i].n, t[i].ctx, t[i].ipc, t[i].sp, 0};
        sb_put(&tb, "t", h, sizeof h); sb_put(&tb, "fn", t[i].fn, 4 * t[i].n); sb_put(&tb, "pc", t[i].pc, 4 * t[i].n);
        for (int j = 0; j < t[i].nsj; j++) {
            u32 sj[5] = {(u32)t[i].sj_frame[j], t[i].sj_site[j], t[i].sj_env[j], t[i].sj_sp[j], t[i].sj_lr[j]};
            sb_put(&tb, "sj", sj, sizeof sj);
        }
    }
    sb_put(b, "threads", tb.p, tb.n); free(tb.p);
    host_clock_hold(0);
    if (b->err) { snprintf(why, whyn, "out of memory"); return 0; }
    return 1;
}



unsigned long sz_pack(const unsigned char *in, unsigned long n, unsigned char *out);
int sz_unpack(const unsigned char *in, unsigned long n, unsigned char *out, unsigned long outn);
static void undo_save_keep(const char *path);
static int file_write(const char *path, const StBuf *b) {
    unsigned char *z = malloc(b->n + b->n / 64 + 64); if (!z) return 0;
    unsigned long zn = sz_pack(b->p, b->n, z);
    char tmp[1100]; snprintf(tmp, sizeof tmp, "%s.tmp", path);
    FILE *f = fopen(tmp, "wb"); if (!f) { free(z); return 0; }
    u32 flags = 1; unsigned long long raw = b->n;
    int ok = fwrite(STATE_MAGIC, 8, 1, f) == 1 && fwrite(&flags, 4, 1, f) == 1 && fwrite(&raw, 8, 1, f) == 1 &&
             fwrite(z, 1, zn, f) == zn;
    ok = (fclose(f) == 0) && ok; free(z);
    if (!ok) { remove(tmp); return 0; }
    undo_save_keep(path);
    remove(path);
    return rename(tmp, path) == 0;
}
static void *file_read(const char *path, unsigned long *n, char *why, int whyn) {
    FILE *f = fopen(path, "rb"); if (!f) { snprintf(why, whyn, "cannot open %s", path); return 0; }
    char m[8]; u32 flags = 0; unsigned long long raw = 0;
    if (fread(m, 8, 1, f) != 1 || memcmp(m, STATE_MAGIC, 8) || fread(&flags, 4, 1, f) != 1 || fread(&raw, 8, 1, f) != 1 ||
        raw > (1ull << 31)) { fclose(f); snprintf(why, whyn, "not a save state file"); return 0; }
    fseek(f, 0, SEEK_END); long end = ftell(f); fseek(f, 20, SEEK_SET);
    unsigned long zn = (unsigned long)(end - 20);
    unsigned char *z = malloc(zn ? zn : 1), *o = malloc(raw);
    int ok = z && o && fread(z, 1, zn, f) == zn;
    fclose(f);
    if (ok) { if (flags & 1) ok = sz_unpack(z, zn, o, raw); else memcpy(o, z, zn), ok = zn == raw; }
    free(z);
    if (!ok) { free(o); snprintf(why, whyn, "the state file is damaged"); return 0; }
    *n = raw; return o;
}


static void sidecars(const char *path, const StBuf *b, u32 vi, const char *gid, const char *label) {
    char p[1100]; snprintf(p, sizeof p, "%s", path); char *dot = strrchr(p, '.'); if (!dot) return;
    StRead r = {b->p, b->n, 0}; unsigned long tn; const unsigned char *th = sr_find(&r, "thumb", &tn);
    strcpy(dot, ".bmp"); remove(p);
    if (th && tn >= 4) {
        int w = th[0] | th[1] << 8, h = th[2] | th[3] << 8, row = (3 * w + 3) & ~3;
        if (w > 0 && h > 0 && tn >= 4ul + 3ul * w * h) {
            FILE *f = fopen(p, "wb");
            if (f) {
                u32 sz = 54 + row * h; unsigned char hd[54] = {'B', 'M'};
                memcpy(hd + 2, &sz, 4); hd[10] = 54; hd[14] = 40; memcpy(hd + 18, &w, 4); memcpy(hd + 22, &h, 4);
                hd[26] = 1; hd[28] = 24; u32 ds = row * h; memcpy(hd + 34, &ds, 4);
                fwrite(hd, 54, 1, f);
                unsigned char line[3 * 4096 + 4] = {0};
                for (int y = h - 1; y >= 0; y--) {
                    const unsigned char *src = th + 4 + 3 * w * y;
                    for (int x = 0; x < w && x < 4096; x++) { line[3 * x] = src[3 * x + 2]; line[3 * x + 1] = src[3 * x + 1]; line[3 * x + 2] = src[3 * x]; }
                    fwrite(line, row, 1, f);
                }
                fclose(f);
            }
        }
    }
    strcpy(dot, ".json");
    FILE *f = fopen(p, "w");
    if (f) {
        extern const char g_engine_version[]; char when[32]; time_t t = time(0); strftime(when, sizeof when, "%Y-%m-%d %H:%M", localtime(&t));
        fprintf(f, "{\n \"when\": \"%s\",\n \"game\": \"%s\",\n \"vi\": %u,\n%s%s%s \"engine\": \"", when, gid, vi,
                label && *label ? " \"label\": \"" : "", label && *label ? label : "", label && *label ? "\",\n" : "");
        for (const char *e = g_engine_version; *e; e++) fputc(*e == '"' || *e == '\\' ? '\'' : *e, f);
        fprintf(f, "\"\n}\n");
        fclose(f);
    }
}



extern double g_snap_t0;
double g_snap_m[6];
static double snap_now(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec * 1e-9; }
static void snap_mark(int i) { if (g_snap_t0 > 0 && i > 0 && i < 6) g_snap_m[i] = snap_now(); }
static char undo_path[1100];
static int save_to(Ctx *c, const char *path, char *why, int whyn) {
    StBuf b = {0};
    int ok = state_build(c, &b, why, whyn);
    snap_mark(1);
    if (ok && !file_write(path, &b)) { snprintf(why, whyn, "cannot write %s", path); ok = 0; }
    snap_mark(2);
    if (ok) { char gid[7]; sidecars(path, &b, g_vi_fields, game_id(gid), 0); }
    snap_mark(3);
    free(b.p);
    return ok;
}



#include <pthread.h>
volatile int g_state_saving;
typedef struct { StBuf b; char path[1100], gid[7], label[16]; u32 vi; } SaveJob;
static void *save_job(void *arg) {
    SaveJob *j = arg;
    int ok = file_write(j->path, &j->b);
    if (ok) sidecars(j->path, &j->b, j->vi, j->gid, j->label);
    fprintf(stderr, "[state] %s %s\n", j->label, ok ? "saved (in the background)" : "COULD NOT BE WRITTEN (disk full?)");
    free(j->b.p); free(j);
    __atomic_store_n(&g_state_saving, 0, __ATOMIC_SEQ_CST);
    return 0;
}
static int save_async(Ctx *c, const char *path, const char *label, char *why, int whyn) {
    if (__atomic_load_n(&g_state_saving, __ATOMIC_SEQ_CST)) { snprintf(why, whyn, "the last save is still being written"); return 0; }
    SaveJob *j = calloc(1, sizeof *j);
    if (!j) { snprintf(why, whyn, "out of memory"); return 0; }
    if (!state_build(c, &j->b, why, whyn)) { free(j->b.p); free(j); return 0; }
    snprintf(j->path, sizeof j->path, "%s", path); snprintf(j->label, sizeof j->label, "%s", label);
    game_id(j->gid); j->vi = g_vi_fields;
    __atomic_store_n(&g_state_saving, 1, __ATOMIC_SEQ_CST);
    pthread_t th;
    if (pthread_create(&th, 0, save_job, j) != 0) { save_job(j); return 1; }
    pthread_detach(th);
    return 1;
}







int state_card_newer(long card_mtime, long state_mtime) { return card_mtime > 0 && state_mtime > 0 && card_mtime > state_mtime + 2; }
volatile int g_state_card_warn;
volatile int g_state_card_back;
int state_card_on(void) { static int on = -1; if (on < 0) { const char *e = getenv("STATE_CARD"); on = !(e && *e == '0'); } return on; }
static int load_card_newer;
static void card_backup_before_load(const char *card) {
    const char *dir = getenv("SAVE_BACKUP_DIR"); char d[1100], out[1200];
    if (dir && *dir) snprintf(d, sizeof d, "%s", dir);
    else { snprintf(d, sizeof d, "%s", card); char *sl = strrchr(d, '/'), *bs = strrchr(d, '\\'); if (bs > sl) sl = bs; if (sl) *sl = 0; else snprintf(d, sizeof d, "."); }
    MKDIR_EARLY(d);
    time_t now = time(0); struct tm *lt = localtime(&now); char ts[32]; strftime(ts, sizeof ts, "%Y%m%d_%H%M%S", lt);
    snprintf(out, sizeof out, "%s/%s_before-state-load.raw", d, ts);
    FILE *a = fopen(card, "rb"), *b = a ? fopen(out, "wb") : 0; int ok = 0;
    if (a && b) { char buf[65536]; size_t n; ok = 1; while ((n = fread(buf, 1, sizeof buf, a)) > 0) if (fwrite(buf, 1, n, b) != n) ok = 0; }
    if (a) fclose(a); if (b) fclose(b);
    fprintf(stderr, "[state] the memory card was saved after this state: card backed up %s %s\n", ok ? "to" : "FAILED -", out);
}

static const char *state_label(const char *path);
static char load_label[48];




static int quiet_load;
static void rec_continue_from(Ctx *c, const char *path, void *buf, unsigned long n);
static void rec_continue(Ctx *c, const char *path) {
    int rr_segment_waiting(void); if (!rr_segment_waiting()) return;
    char why[160]; unsigned long n; void *buf = file_read(path, &n, why, sizeof why);
    snap_mark(5);
    if (!buf) { fprintf(stderr, "[record] cannot continue from the save (%s): the recording may not replay past it\n", why); return; }
    rec_continue_from(c, path, buf, n);
}

static void rec_continue_from(Ctx *c, const char *path, void *buf, unsigned long n) {
    (void)c;
    int rr_segment_waiting(void); if (!rr_segment_waiting()) { free(buf); return; }
    host_clock_hold(1);
    gx_state_quiesce(1);
    { void rr_segment_at_load(const char *state); rr_segment_at_load(path); }
    { void rr_mark_quiet(int) __attribute__((weak)); if (rr_mark_quiet) rr_mark_quiet(1); }
    g_state_pending = buf; g_state_pending_n = n; pending_is_undo = 0; quiet_load = 1; load_card_newer = 0;
    snprintf(load_label, sizeof load_label, "%s", state_label(path));
    req_kind = 0;
    state_reboot();
}


static void replay_chain(Ctx *c, const char *path) {
    (void)c;
    char why[160]; unsigned long n; void *buf = file_read(path, &n, why, sizeof why);
    if (!buf) { fprintf(stderr, "[replay] chain: cannot read %s (%s)\n", path, why); exit(3); }
    host_clock_hold(1);
    gx_state_quiesce(1);
    g_state_pending = buf; g_state_pending_n = n; pending_is_undo = 0; quiet_load = 1; load_card_newer = 0;
    snprintf(load_label, sizeof load_label, "%s", state_label(path));
    req_kind = 0;
    state_reboot();
}

void state_bg_flush(void);
static int load_begin(Ctx *c, const char *path, char *why, int whyn, int may_skip_undo) {
    state_bg_flush();
    unsigned long n; void *buf = file_read(path, &n, why, whyn);
    if (!buf) return 0;
    StRead r = {buf, n, 0}; unsigned long gl; const char *g = sr_find(&r, "game", &gl); char gid[7];
    if (!g || gl != 6 || memcmp(g, game_id(gid), 6)) { free(buf); snprintf(why, whyn, "this state is from another game"); return 0; }
    if (g_rr_mode == 2) { free(buf); snprintf(why, whyn, "not while a recording is replayed"); return 0; }


    if (exi_state_busy()) { free(buf); snprintf(why, whyn, "the memory card is busy"); return 2; }

    snprintf(undo_path, sizeof undo_path, "%s", path);
    { char *sl = strrchr(undo_path, '/'), *bs = strrchr(undo_path, '\\'); if (bs > sl) sl = bs;
      snprintf(sl ? sl + 1 : undo_path, sizeof undo_path - (sl ? sl + 1 - undo_path : 0), "undo.state"); }
    char w2[160];
    if (strcmp(path, undo_path) && !save_to(c, undo_path, w2, sizeof w2)) {
        if (!may_skip_undo) { free(buf); return 2; }
        fprintf(stderr, "[state] no undo state (%s)\n", w2); undo_path[0] = 0;
    }
    {   const char *exi_card_path(void); const char *cp = exi_card_path(); struct stat sc, ss;
        load_card_newer = cp[0] && !stat(cp, &sc) && !stat(path, &ss) && state_card_newer((long)sc.st_mtime, (long)ss.st_mtime);


        { StRead q = {buf, n, 0}; unsigned long cn; if (state_card_on() && sr_find(&q, "cardimg", &cn)) load_card_newer = 0; }
        if (load_card_newer) { card_backup_before_load(cp); g_state_card_warn++; } }
    host_clock_hold(1);
    gx_state_quiesce(1);
    { void rr_segment_at_load(const char *state); rr_segment_at_load(path); }
    { void rr_mark_quiet(int) __attribute__((weak)); if (rr_mark_quiet) rr_mark_quiet(0); }
    g_state_pending = buf; g_state_pending_n = n; pending_is_undo = 0;
    { int rr_start_quiet(void) __attribute__((weak));
      if (rr_start_quiet && rr_start_quiet()) { quiet_load = 1; load_card_newer = 0; } }
    snprintf(load_label, sizeof load_label, "%s", state_label(path));
    req_kind = 0;
    state_reboot();
    return 0;
}

static void restore_fail(Ctx *c, const char *why) {
    free(g_state_pending); g_state_pending = 0;
    if (!pending_is_undo && undo_path[0]) {
        char w[160]; unsigned long n; void *u = file_read(undo_path, &n, w, sizeof w);
        if (u) {
            msg("could not load the state (%s) - back to where you were", why);
            { void rr_segment_source(const char *); rr_segment_source(undo_path); }
            g_state_pending = u; g_state_pending_n = n; pending_is_undo = 1;
            state_reboot();
        }
    }
    msg("could not load the state (%s) - the game restarts", why);
    host_clock_hold(0);
    (void)c;
    state_reboot();
}

void state_restore(Ctx *c) {
    StRead r = {g_state_pending, g_state_pending_n, 0};
    unsigned long n; const void *ram = sr_find(&r, "ram", &n);
    const u8 *th = sr_find(&r, "threads", &n); unsigned long thn = n;
    if (!ram || !th) { restore_fail(c, "incomplete state"); return; }
    ctx_forget_all();
    memcpy(g_mem, ram, RAM_BYTES);
    rt_state_load(&r); irq_state_load(&r); hw_state_load(&r); gx_state_load(&r); render_state_load(&r);
    snd_ax_state_load(&r); snd_zelda_state_load(&r); dtk_state_load(&r); exi_state_load(&r);
    sndfrom_state_load(&r);
    int card_back = 0;
    {
        unsigned long cn; const unsigned char *ci = state_card_on() ? sr_find(&r, "cardimg", &cn) : NULL;
        const char *exi_card_path(void); int exi_card_restore(const unsigned char *, unsigned);
        const unsigned char *exi_card_image(unsigned *); unsigned cur_n = 0; const unsigned char *cur = exi_card_image(&cur_n);
        if (ci && cur && cn == cur_n && memcmp(ci, cur, cn)) {
            const char *cp = exi_card_path();
            if (cp[0]) card_backup_before_load(cp);
            card_back = exi_card_restore(ci, (unsigned)cn);
            if (card_back) { g_state_card_back++;
                fprintf(stderr, "[state] memory card returned to this state's moment (the card it replaced is in Save backups)\n"); }
        }
    }
    gx_state_worker(2);
    modules_state_reset();
    hdtex_state_reset();

    StRead tr = {th, thn, 0}; unsigned long o = 0; int k = 0, nt = 0;
    TRec *t = malloc(sizeof(TRec) * MAX_THREADS);
    while (o < thn && nt < MAX_THREADS) {
        const u8 *q = th + o; unsigned long l = q[0]; u32 len; memcpy(&len, q + 1 + l, 4);
        const u8 *d = q + 5 + l;
        if (l == 1 && q[1] == 't' && len == 28) { u32 h[7]; memcpy(h, d, 28); TRec *x = &t[nt++];
            x->kind = (int)h[0]; x->coro = (int)h[1]; x->n = (int)h[2]; x->ctx = h[3]; x->ipc = h[4]; x->sp = h[5]; x->nsj = 0;
            if (x->n > MAX_DEPTH || x->n <= 0) { free(t); restore_fail(c, "bad thread record"); return; } }
        else if (l == 2 && !memcmp(q + 1, "fn", 2) && nt) memcpy(t[nt - 1].fn, d, 4 * t[nt - 1].n);
        else if (l == 2 && !memcmp(q + 1, "pc", 2) && nt) memcpy(t[nt - 1].pc, d, 4 * t[nt - 1].n);
        else if (l == 2 && !memcmp(q + 1, "sj", 2) && nt && len == 20 && t[nt - 1].nsj < MAX_SJ_PLAN) {
            TRec *x = &t[nt - 1]; u32 v[5]; memcpy(v, d, 20); int j = x->nsj++;
            x->sj_frame[j] = (int)v[0]; x->sj_site[j] = v[1]; x->sj_env[j] = v[2]; x->sj_sp[j] = v[3]; x->sj_lr[j] = v[4];
        }
        o += 5 + l + len;
    }
    (void)tr;
    if (getenv("STATE_PLAN_DEBUG")) for (k = 0; k < nt; k++) {
        TRec *x = &t[k]; fprintf(stderr, "[plan] thread %d kind %d coro %d ctx %08x ipc %08x sp %08x n %d:", k, x->kind, x->coro, x->ctx, x->ipc, x->sp, x->n);
        for (int j = 0; j < x->n; j++) fprintf(stderr, " %08x@%08x", x->fn[j], x->pc[j]); fprintf(stderr, "\n"); }
    for (k = 0; k < nt; k++) {
        TRec *x = &t[k];
        g_rs.kind = x->kind == 0 ? 2 : x->kind; g_rs.ctx = x->ctx; g_rs.ipc = x->ipc; g_rs.sp = x->sp;
        resume_set_plan(x->fn, x->pc, x->n);
        resume_set_sj(x->nsj, x->sj_frame, x->sj_site, x->sj_env, x->sj_sp, x->sj_lr);
        if (!ctx_rebuild_thread(c, x->coro, guest_code_addr(x->fn[0]) ? guest_code_addr(x->fn[0]) : x->fn[0])) {
            char w[120]; snprintf(w, sizeof w, "thread %d of %d (at %08x) did not resume in this build", k + 1, nt, x->ipc);
            free(t); g_resume = 0; restore_fail(c, w); return;
        }
    }
    free(t);



    int was_quiet = quiet_load;
    if (!quiet_load) exi_state_reinsert();
    platform_audio_reset();
    { unsigned long gl; const char *eng = sr_find(&r, "engine", &gl); extern const char g_engine_version[];
      int same = eng && gl == strlen(g_engine_version) && !memcmp(eng, g_engine_version, gl);
      if (quiet_load) { quiet_load = 0; fprintf(stderr, "[state] the game goes on from %s (recording: a new segment starts here)\n", load_label); } else
      msg("%s loaded%s%s", pending_is_undo ? "back where you were (undo state)" : load_label,
          same ? "" : " - made by another Sentinel version: keep your progress with an in-game save",
          card_back ? " - memory card returned to this state's moment (the newer card is in Save backups)" :
          load_card_newer ? " - OLDER than your memory card's last save: saving in the game now replaces that progress (card backed up)" : "");
      fprintf(stderr, "[state] %d threads rebuilt\n", nt); }
    { extern double g_snap_t0; if (g_snap_t0 > 0) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
        double ms = (ts.tv_sec + ts.tv_nsec * 1e-9 - g_snap_t0) * 1000.0, g_snap_t0_was = g_snap_t0; g_snap_t0 = 0;
        extern double g_snap_ms_max, g_snap_ms_sum; extern unsigned g_snap_n;
        g_snap_n++; g_snap_ms_sum += ms; if (ms > g_snap_ms_max) g_snap_ms_max = ms;
        fprintf(stderr, "[state] snapshot pause: %.0f ms (save + carry on from it)\n", ms);
        {
            double *m = g_snap_m, t0 = g_snap_t0_was, end = t0 + ms / 1000.0;
            if (m[1] >= t0 && m[2] >= m[1] && m[3] >= m[2] && m[4] >= m[3] && m[5] >= m[4] && end >= m[5])
                fprintf(stderr, "[state] snapshot pause parts: build %.0f, compress + write %.0f, picture + notes %.0f, copies to the auto slots %.0f, read back %.0f, restart from it %.0f ms\n",
                        (m[1] - t0) * 1e3, (m[2] - m[1]) * 1e3, (m[3] - m[2]) * 1e3, (m[4] - m[3]) * 1e3, (m[5] - m[4]) * 1e3, (end - m[5]) * 1e3);
            memset(g_snap_m, 0, sizeof g_snap_m);
        } } }
    auto_rebase = 1;
    if (!was_quiet) rw_rebase = 1;

    if (!was_quiet) { void cheats_forget(void); cheats_forget(); }
    { void rr_state_loaded(u64 *tbo); u64 *rt_tb_offset_ptr(void); rr_state_loaded(rt_tb_offset_ptr()); }
    if (!cpu_get(&r, c)) { restore_fail(c, "no registers in the state"); return; }
    free(g_state_pending); g_state_pending = 0;
    g_irq_check = 1;
    { void mmu_set_sdr1(u32 v); mmu_set_sdr1(c->spr[25]); }
    host_clock_hold(0);
    void ctx_wake_running(void); ctx_wake_running();
}




#define MKDIR(p) rt_mkdirs(p)
static char state_dir[1024];
int g_state_slot = 1;
void state_set_default_dir(const char *vdisc) {
    const char *e = getenv("SAVESTATE_DIR");
    if (e && *e) { snprintf(state_dir, sizeof state_dir, "%s", e); return; }
    snprintf(state_dir, sizeof state_dir, "%s", vdisc ? vdisc : ".");
    size_t n = strlen(state_dir); while (n && (state_dir[n - 1] == '/' || state_dir[n - 1] == '\\')) state_dir[--n] = 0;
    char *sl = strrchr(state_dir, '/'), *bs = strrchr(state_dir, '\\'); if (bs > sl) sl = bs;
    if (sl) snprintf(sl + 1, sizeof state_dir - (sl + 1 - state_dir), "states"); else snprintf(state_dir, sizeof state_dir, "states");
}
const char *state_slot_path(int n, const char *ext, char *buf, int bn);
unsigned g_dash_snap_fields = 3600, g_dash_m1, g_dash_m2;
double g_snap_t0, g_snap_ms_max, g_snap_ms_sum; unsigned g_snap_n;
static int au_on_for_dash(void) { const char *e = getenv("AUTOSAVE"); return e && atoi(e) > 0; }
static int copy_bytes(const char *src, const char *dst) {
    FILE *in = fopen(src, "rb"); if (!in) return 0;
    char tmp[1200]; snprintf(tmp, sizeof tmp, "%s.tmp", dst);
    FILE *f = fopen(tmp, "wb"); int ok = f != 0; char b[65536]; size_t k;
    while (ok && (k = fread(b, 1, sizeof b, in)) > 0) ok = fwrite(b, 1, k, f) == k;
    fclose(in); if (f) fclose(f);
    if (ok) { remove(dst); ok = rename(tmp, dst) == 0; }
    return ok;
}



static unsigned dash_slots_due(unsigned *count) {
    static unsigned n; n++; *count = n; unsigned m = 0;
    for (int k = 1; k <= 2; k++) { unsigned every = k == 1 ? g_dash_m1 : g_dash_m2; if (every && !(n % every)) m |= 1u << k; }
    return m;
}
static void dash_copy_mask(const char *snap, unsigned mask, unsigned n) {
    for (int k = 1; k <= 2; k++) {
        if (!(mask & 1u << k)) continue;
        static const char *const ext[] = {".state", ".bmp", ".json"};
        char s[1100], d[1100], base[1100];
        snprintf(base, sizeof base, "%s", snap); char *dot = strrchr(base, '.'); if (dot) *dot = 0;
        for (int x = 0; x < 3; x++) {
            snprintf(s, sizeof s, "%s%s", base, ext[x]);
            state_slot_path(10 + k, ext[x], d, sizeof d);
            FILE *t = fopen(s, "rb"); if (!t) continue; fclose(t);
            copy_bytes(s, d);
        }
        fprintf(stderr, "[state] Auto %d = a copy of snapshot %u\n", k, n);
    }
}
static void dash_copy_to_slots(const char *snap) { unsigned n, m = dash_slots_due(&n); dash_copy_mask(snap, m, n); }







#include <pthread.h>
typedef struct BgJob { struct BgJob *next; int kind; StBuf b; char path[1100], dst[1100], gid[7]; u32 vi; unsigned mask, n; } BgJob;
static pthread_mutex_t bg_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t bg_cv = PTHREAD_COND_INITIALIZER, bg_idle_cv = PTHREAD_COND_INITIALIZER;
static BgJob *bg_head, *bg_tail; static int bg_running, bg_thread_up;
int state_snap_bg_on(void) { const char *e = getenv("STATE_SNAP_BG"); return !(e && *e == '0'); }
static void bg_run(BgJob *j) {
    if (j->kind == 0) {
        int ok = file_write(j->path, &j->b);
        if (ok) { sidecars(j->path, &j->b, j->vi, j->gid, 0); dash_copy_mask(j->path, j->mask, j->n); }
        else fprintf(stderr, "[state] %s COULD NOT BE WRITTEN (disk full?)\n", j->path);
        free(j->b.p);
    } else {
        int ok = copy_bytes(j->path, j->dst);
        fprintf(stderr, "[record] the state is copied to %s%s (in the background)\n", j->dst, ok ? "" : " - COULD NOT COPY THE STATE");
    }
}
static void *bg_main(void *arg) {
    (void)arg;
    pthread_mutex_lock(&bg_mu);
    for (;;) {
        while (!bg_head) pthread_cond_wait(&bg_cv, &bg_mu);
        BgJob *j = bg_head; bg_head = j->next; if (!bg_head) bg_tail = 0; bg_running = 1;
        pthread_mutex_unlock(&bg_mu);
        bg_run(j); free(j);
        pthread_mutex_lock(&bg_mu);
        bg_running = 0;
        if (!bg_head) pthread_cond_broadcast(&bg_idle_cv);
    }
    return 0;
}

void state_bg_flush(void) {
    pthread_mutex_lock(&bg_mu);
    while (bg_head || bg_running) pthread_cond_wait(&bg_idle_cv, &bg_mu);
    pthread_mutex_unlock(&bg_mu);
}
int state_bg_copy_after(const char *src, const char *dst);
static void bg_push(BgJob *j) {
    extern int (*g_state_bg_copy_after)(const char *, const char *);
    g_state_bg_copy_after = state_bg_copy_after;
    pthread_mutex_lock(&bg_mu);
    if (!bg_thread_up) { pthread_t th; if (pthread_create(&th, 0, bg_main, 0) == 0) { pthread_detach(th); bg_thread_up = 1; atexit(state_bg_flush); } }
    if (!bg_thread_up) { pthread_mutex_unlock(&bg_mu); bg_run(j); free(j); return; }
    j->next = 0; if (bg_tail) bg_tail->next = j; else bg_head = j; bg_tail = j;
    pthread_cond_signal(&bg_cv);
    pthread_mutex_unlock(&bg_mu);
}


int state_bg_copy_after(const char *src, const char *dst) {
    pthread_mutex_lock(&bg_mu);
    int pending = 0;
    for (BgJob *q = bg_head; q; q = q->next) if (q->kind == 0 && !strcmp(q->path, src)) pending = 1;
    int busy = bg_running || bg_head;
    pthread_mutex_unlock(&bg_mu);
    if (!pending && !busy) return 0;
    BgJob *j = calloc(1, sizeof *j); if (!j) { state_bg_flush(); return 0; }
    j->kind = 1; snprintf(j->path, sizeof j->path, "%s", src); snprintf(j->dst, sizeof j->dst, "%s", dst);
    bg_push(j);
    return 1;
}

static int save_keep(Ctx *c, const char *path, int dash, void **raw, unsigned long *rawn, char *why, int whyn) {
    BgJob *j = calloc(1, sizeof *j); if (!j) { snprintf(why, whyn, "out of memory"); return 0; }
    if (!state_build(c, &j->b, why, whyn)) { free(j->b.p); free(j); return 0; }
    snap_mark(1);
    void *copy = malloc(j->b.n ? j->b.n : 1);
    if (!copy) { free(j->b.p); free(j); snprintf(why, whyn, "out of memory"); return 0; }
    memcpy(copy, j->b.p, j->b.n); *raw = copy; *rawn = j->b.n;
    snprintf(j->path, sizeof j->path, "%s", path); game_id(j->gid); j->vi = g_vi_fields;
    if (dash) j->mask = dash_slots_due(&j->n);
    bg_push(j);
    snap_mark(2); snap_mark(3); snap_mark(4);
    return 1;
}
const char *state_slot_path(int n, const char *ext, char *buf, int bn) {
    if (!state_dir[0]) state_set_default_dir(0);
    if (n <= 0) snprintf(buf, bn, "%s/undo%s", state_dir, ext);
    else if (n == 11 || n == 12) snprintf(buf, bn, "%s/auto%d%s", state_dir, n - 10, ext);
    else if (n == 13) snprintf(buf, bn, "%s/dashsnap%s", state_dir, ext);
    else if (n == 14) snprintf(buf, bn, "%s/quick%s", state_dir, ext);
    else if (n == 15) snprintf(buf, bn, "%s/undosave%s", state_dir, ext);
    else if (n >= 16 && n <= 20) snprintf(buf, bn, "%s/rewind%d%s", state_dir, n - 15, ext);
    else snprintf(buf, bn, "%s/slot%02d%s", state_dir, n, ext);
    return buf;
}
static const char *state_label(const char *path) {
    static char l[48]; const char *b = strrchr(path, '/'); const char *b2 = strrchr(path, '\\'); if (b2 > b) b = b2; b = b ? b + 1 : path;
    if (!strncmp(b, "slot", 4)) snprintf(l, sizeof l, "save state %d", atoi(b + 4)); else if (!strncmp(b, "undo", 4)) snprintf(l, sizeof l, "undo state");
    else if (!strncmp(b, "auto", 4)) snprintf(l, sizeof l, "Auto %d", atoi(b + 4));
    else if (!strncmp(b, "quick", 5)) snprintf(l, sizeof l, "Quick save");
    else if (!strncmp(b, "rewind", 6)) snprintf(l, sizeof l, "Rewind point");
    else snprintf(l, sizeof l, "state %.30s", b);
    return l;
}


int state_slot_locked(int n) {
    char p[1100]; state_slot_path(n, ".lock", p, sizeof p);
    FILE *f = fopen(p, "rb"); if (!f) return 0; fclose(f); return 1;
}
void state_save_slot(int n) {
    char p[1100]; if (n < 1 || n > 10) n = g_state_slot;
    if (n < 1 || n > 10) n = 1;
    if (state_slot_locked(n)) { msg("Slot %d is locked - not saved (unlock it on the game card in Sentinel, or pick another slot with F6)", n); return; }
    state_slot_path(n, "", p, sizeof p); MKDIR(state_dir);
    state_request_save(state_slot_path(n, ".state", p, sizeof p));
}








static int quick_move(int from, int to);
static int undo_slot_of(const char *path) {
    const char *b = strrchr(path, '/'), *b2 = strrchr(path, '\\'); if (b2 > b) b = b2; b = b ? b + 1 : path;
    if (!strcmp(b, "quick.state")) return 14;
    int n = 0; if (sscanf(b, "slot%2d.state", &n) == 1 && n >= 1 && n <= 10 && strlen(b) == 12) return n;
    return 0;
}
static void undo_save_keep(const char *path) {
    int n = undo_slot_of(path); if (!n) return;
    char sp[1100]; state_slot_path(15, ".slot", sp, sizeof sp);
    FILE *t = fopen(path, "rb"); int had = t != 0; if (t) fclose(t);
    if (had) quick_move(n, 15);
    else { static const char *ext[3] = {".state", ".bmp", ".json"}; for (int x = 0; x < 3; x++) { char q[1100]; state_slot_path(15, ext[x], q, sizeof q); remove(q); } }
    FILE *f = fopen(sp, "w"); if (f) { fprintf(f, "%d%s\n", n, had ? "" : " empty"); fclose(f); }
}
int state_undo_save_slot(int *was_empty) {
    char sp[1100]; state_slot_path(15, ".slot", sp, sizeof sp);
    FILE *f = fopen(sp, "r"); int n = 0; char w[16] = "";
    if (f) { if (fscanf(f, "%d %15s", &n, w) < 1) n = 0; fclose(f); }
    if (was_empty) *was_empty = !strcmp(w, "empty");
    return n == 14 || (n >= 1 && n <= 10) ? n : 0;
}
int state_undo_save(void) {
    int empty = 0, n = state_undo_save_slot(&empty);
    char sp[1100]; state_slot_path(15, ".slot", sp, sizeof sp);
    if (!n) { msg("nothing to undo - no save since Sentinel started keeping them"); return 0; }
    char nm[24]; if (n == 14) snprintf(nm, sizeof nm, "the Quick save"); else snprintf(nm, sizeof nm, "slot %d", n);
    if (n <= 10 && state_slot_locked(n)) { msg("%s is locked - unlock it first", nm); return 0; }
    if (empty) { static const char *ext[3] = {".state", ".bmp", ".json"}; for (int x = 0; x < 3; x++) { char q[1100]; state_slot_path(n, ext[x], q, sizeof q); remove(q); }
                 msg("save undone: %s is empty again", nm); }
    else if (quick_move(15, n)) msg("save undone: %s holds the state from before your last save again", nm);
    else { msg("nothing to undo"); return 0; }
    remove(sp);
    return 1;
}
static int quick_move(int from, int to) {
    static const char *ext[3] = {".state", ".bmp", ".json"}; int ok = 0;
    for (int x = 0; x < 3; x++) {
        char a[1100], b[1100]; state_slot_path(from, ext[x], a, sizeof a); state_slot_path(to, ext[x], b, sizeof b);
        remove(b);
        if (rename(a, b) == 0 && x == 0) ok = 1;
    }
    return ok;
}
void state_quick_save(void) {
    char p[1100]; state_slot_path(14, "", p, sizeof p); MKDIR(state_dir);
    state_request_save(state_slot_path(14, ".state", p, sizeof p));
}
int state_quick_undo(void) { return state_undo_save(); }
long state_slot_mtime(int n);

#define REWIND_N 5
static unsigned rw_field[REWIND_N], rw_pending_field; static int rw_pending = -1, rw_next_slot;
int state_rewind_points(long *ago_secs, int *idx, int max) {
    int n = 0, used[REWIND_N] = {0};
    while (n < max) {
        int best = -1;
        for (int i = 0; i < REWIND_N; i++)
            if (!used[i] && rw_field[i] && rw_field[i] <= g_vi_fields && (best < 0 || rw_field[i] > rw_field[best])) best = i;
        if (best < 0) break;
        used[best] = 1; ago_secs[n] = (long)((g_vi_fields - rw_field[best]) / 60); idx[n] = best; n++;
    }
    return n;
}
void state_load_slot(int n);
static int rw_keep_on_load;




void state_disc_change(void) {
    int dvd_change_now(void);
    if (!dvd_change_now()) return;
    if (g_rr_mode == 1) { char p[1100]; MKDIR(state_dir); snprintf(p, sizeof p, "%s/discchange.state", state_dir); state_request_save(p); }
}
void state_rewind_load(int ring_index) {
    if (ring_index < 0 || ring_index >= REWIND_N || !rw_field[ring_index]) return;
    fprintf(stderr, "[state] rewind: back to VI field %u from %u (%u s of play)\n", rw_field[ring_index], g_vi_fields, (g_vi_fields - rw_field[ring_index]) / 60);
    rw_keep_on_load = 1; state_load_slot(16 + ring_index);
}
int state_quick_exists(void) { return state_slot_mtime(14) != 0; }
static int quick_test_left;
static char jumpin_path[1024];
const char *state_jumpin_path(void) {
    FILE *f = jumpin_path[0] ? fopen(jumpin_path, "rb") : 0;
    if (!f) return 0;
    fclose(f); return jumpin_path;
}
void state_restart(void) {
    const char *p = state_jumpin_path();
    if (!p) { msg("this session did not start from a save state - nothing to restart from"); return; }
    state_request_load(p);
}
void state_load_slot(int n) {
    if (n == 0) rw_keep_on_load = 1;
    char p[1100]; state_slot_path(n, ".state", p, sizeof p);
    FILE *f = fopen(p, "rb"); if (!f) { msg(n ? "save state %d is empty" : "nothing to undo", n); return; } fclose(f);
    state_request_load(p);
}
#include <sys/stat.h>
long state_slot_mtime(int n) {
    char p[1100]; struct stat st;
    return stat(state_slot_path(n, ".state", p, sizeof p), &st) == 0 ? (long)st.st_mtime : 0;
}
int state_newest_slot(int lo, int hi) {
    int best = 0; long bt = 0;
    for (int n = lo; n <= hi; n++) { long t = state_slot_mtime(n); if (t > bt) { bt = t; best = n; } }
    return best;
}
void state_load_newest_auto(void) {
    int n = state_newest_slot(11, 12);
    if (!n) { msg("no auto save yet (Autosave is in the settings)"); return; }
    state_load_slot(n);
}
void state_slot_step(int d) {
    g_state_slot = ((g_state_slot - 1 + d) % 10 + 10) % 10 + 1;
    char p[1100]; FILE *f = fopen(state_slot_path(g_state_slot, ".json", p, sizeof p), "r"); char when[40] = "";
    if (f) { char line[200]; while (fgets(line, sizeof line, f)) { char *w = strstr(line, "\"when\": \""); if (w) { sscanf(w + 9, "%39[^\"]", when); break; } } fclose(f); }
    msg("save state slot %d%s%s", g_state_slot, when[0] ? " - " : " (empty)", when);
}


void state_poll(Ctx *c) {
    static int test = -1; static double t_save, t_load; static char tpath[1024];
    static int st_cfg_busy;
    if (g_rr_mode == 2 && g_irq_pc) {
        const char *rr_chain_due(void), *st = rr_chain_due();
        if (st) { replay_chain(c, st); return; }
    }
    if (test < 0) {
        const char *e = getenv("STATE_TEST"); test = 0;
        if (e && sscanf(e, "%lf:%lf:%1023s", &t_save, &t_load, tpath) == 3) test = 1;
        const char *l = getenv("STATE_LOAD");
        { const char *rr_state_to_load(void); if (!l) l = rr_state_to_load(); }
        if (l) { snprintf(tpath, sizeof tpath, "%s", l); char *col = strrchr(tpath, ':');
                 t_load = 2; if (col && col > tpath + 1 && strchr("0123456789.", col[1])) { t_load = atof(col + 1); *col = 0; }
                 t_save = 0; test = 2; snprintf(jumpin_path, sizeof jumpin_path, "%s", tpath); }
    }
    {

        static int qn = -1; static unsigned qf[16]; static char qa[16][12]; quick_test_left = 0;
        if (qn < 0) { qn = 0; const char *e = getenv("QUICK_TEST");
            while (e && *e && qn < 16) { unsigned f; char a[12]; if (sscanf(e, "%u:%11[a-z0-9]", &f, a) == 2) { qf[qn] = f; snprintf(qa[qn], sizeof qa[qn], "%s", a); qn++; }
                                         e = strchr(e, ','); if (e) e++; } }
        for (int i = 0; i < qn; i++) if (qf[i] && g_vi_fields >= qf[i] && !req_kind) {
            fprintf(stderr, "[state] quick test at VI %u: %s\n", g_vi_fields, qa[i]); qf[i] = 0;
            if (!strcmp(qa[i], "save")) state_quick_save(); else if (!strcmp(qa[i], "load")) state_load_slot(14);
            else if (!strcmp(qa[i], "undosave")) state_quick_undo(); else if (!strcmp(qa[i], "undoload")) state_load_slot(0);
            else if (!strcmp(qa[i], "restart")) state_restart();
            else if (!strncmp(qa[i], "slot", 4)) state_save_slot(atoi(qa[i] + 4));
            else if (!strcmp(qa[i], "disc")) state_disc_change();
            else if (!strcmp(qa[i], "cardpoke")) { void exi_card_test_poke(unsigned) __attribute__((weak)); if (exi_card_test_poke) exi_card_test_poke(g_vi_fields); }
            else if (!strncmp(qa[i], "rewind", 6)) {
                long ago[REWIND_N]; int idx[REWIND_N], n = state_rewind_points(ago, idx, REWIND_N), k = atoi(qa[i] + 6) - 1;
                char l[120] = ""; for (int j = 0; j < n; j++) snprintf(l + strlen(l), sizeof l - strlen(l), "%s%ld s", j ? ", " : "", ago[j]);
                fprintf(stderr, "[state] rewind points: %d (%s)\n", n, l);
                if (k >= 0 && k < n) state_rewind_load(idx[k]);
            }
            break;
        }
        for (int i = 0; i < qn; i++) quick_test_left += qf[i] != 0;
    }
    if (test) {
        if (t_save > 0 && g_vi_fields >= t_save * 60) { state_request_save(tpath); t_save = 0; }
        else if (t_save <= 0 && t_load > 0 && g_vi_fields >= t_load * 60 && !req_kind) { state_request_load(tpath); t_load = 0; }
    }
    {

        static int cp_secs = -1; static char cp_dir[900]; static unsigned cp_next;
        if (cp_secs < 0) {
            const char *e = getenv("STATE_CHECKPOINT"); cp_secs = 0;
            if (e) { snprintf(cp_dir, sizeof cp_dir, "%s", e); char *col = strrchr(cp_dir, ':');
                     if (col && col > cp_dir + 1 && col[1] >= '0' && col[1] <= '9') { cp_secs = atoi(col + 1); *col = 0; } else cp_secs = 60;
                     cp_next = g_vi_fields + cp_secs * 60; }
            st_cfg_busy |= cp_secs > 0;
        }
        if (cp_secs > 0 && g_vi_fields >= cp_next && !req_kind) {
            unsigned sec = g_vi_fields / 60; char p[1100];
            snprintf(p, sizeof p, "%s/cp_%05u.state", cp_dir, sec); MKDIR(cp_dir);
            state_request_save(p);
            cp_next = g_vi_fields + cp_secs * 60;
            static unsigned hist[8]; static int nh;
            hist[nh++ & 7] = sec;
            if (nh > 3) { unsigned old = hist[(nh - 4) & 7]; const char *ext[] = {".state", ".bmp", ".json"};
                          for (int k = 0; k < 3; k++) { snprintf(p, sizeof p, "%s/cp_%05u%s", cp_dir, old, ext[k]); remove(p); } }
        }
    }
    {



        static int au = -1; static unsigned p1, p2, n1, n2;






        static int dash = -1; static unsigned dnext, dm1, dm2, dsnaps;
        if (dash < 0) {
            const char *e = getenv("DASHCAM"), *ca = getenv("CLIP_AUTO"), *ss = getenv("DASH_SNAP_SECS");


            const char *on = getenv("DASH_SNAP");
            dash = on && atoi(on) > 0 && e && atoi(e) > 0 && ca && atoi(ca) > 0 && g_rr_mode == 1 && !getenv("REPLAY");
            unsigned secs = ss && atoi(ss) >= 10 ? (unsigned)atoi(ss) : 60;
            const char *a = getenv("AUTOSAVE1_MIN"), *b = getenv("AUTOSAVE2_MIN");
            dm1 = a && *a ? (unsigned)(atof(a) + 0.5) : 1; dm2 = b && *b ? (unsigned)(atof(b) + 0.5) : 5;
            if (a && *a && !dm1 && atof(a) > 0) dm1 = 1;
            if (b && *b && !dm2 && atof(b) > 0) dm2 = 1;
            g_dash_snap_fields = secs * 60;
            dnext = g_vi_fields + g_dash_snap_fields;
            if (dash) fprintf(stderr, "[state] dash cam snapshots: one every %u s of play (a recording part each); the auto saves are copies: Auto 1 every %u, Auto 2 every %u snapshot(s)\n",
                              secs, dm1, dm2);
            st_cfg_busy |= dash;
        }
        if (dash) {
            extern u32 g_dvd_last_field;
            static unsigned dwait;
            if (auto_rebase) { auto_rebase = 0; dnext = g_vi_fields + g_dash_snap_fields; dwait = 0; }
            if (!req_kind && g_vi_fields >= dnext) {
                if (g_vi_fields - g_dvd_last_field < 60 && (!dwait || g_vi_fields - dwait < 1800)) {
                    if (!dwait) dwait = g_vi_fields;
                    dnext = g_vi_fields + 120;
                } else {
                    char p[1100]; state_slot_path(13, ".state", p, sizeof p);
                    MKDIR(state_dir);
                    state_request_save(p);
                    req_auto = 3; dwait = 0;
                    dnext = g_vi_fields + g_dash_snap_fields;
                }
            }
            if (req_auto_failed == 3) { dnext = g_vi_fields + 900; req_auto_failed = 0; }
            g_dash_m1 = au_on_for_dash() ? dm1 : 0; g_dash_m2 = au_on_for_dash() ? dm2 : 0; (void)dsnaps;
            goto auto_done;
        }
        if (au < 0) {
            const char *e = getenv("AUTOSAVE"); au = e && atoi(e) > 0 && g_rr_mode != 2 && !getenv("REPLAY");
            const char *a = getenv("AUTOSAVE1_MIN"), *b = getenv("AUTOSAVE2_MIN");
            p1 = (unsigned)((a && *a ? atof(a) : 3.5) * 3600 + 0.5); p2 = (unsigned)((b && *b ? atof(b) : 10.0) * 3600 + 0.5);
            n1 = g_vi_fields + p1; n2 = g_vi_fields + p2;
            if (au) fprintf(stderr, "[state] autosave on: Auto 1 every %.1f min, Auto 2 every %.1f min of play%s\n", p1 / 3600.0, p2 / 3600.0,
                            !p1 && !p2 ? " (both off)" : "");
            st_cfg_busy |= au;
        }
        static unsigned wait_from, last_auto;

        if (au && auto_rebase) {


            auto_rebase = 0; n1 = g_vi_fields + p1; n2 = g_vi_fields + p2; wait_from = 0; last_auto = 0;
            if (p1 && p2 && n1 + 3600 > n2 && n2 + 3600 > n1) n1 = n2 + 3600;
            fprintf(stderr, "[state] autosave counts from the loaded moment (VI field %u): Auto 1 at %u, Auto 2 at %u\n",
                    g_vi_fields, p1 ? n1 : 0, p2 ? n2 : 0);
        }
        if (au && !req_kind && (p1 || p2)) {
            if (p1 && p2 && n1 + 3600 > n2 && n2 + 3600 > n1) n1 = n2 + 3600;
            int due = p2 && g_vi_fields >= n2 ? 2 : p1 && g_vi_fields >= n1 ? 1 : 0;
            if (due && last_auto && g_vi_fields - last_auto < 3600) {
                if (due == 1) n1 = last_auto + 3600; else n2 = last_auto + 3600;
                due = 0;
            }
            extern u32 g_dvd_last_field;
            if (due && g_vi_fields - g_dvd_last_field < 60 && (!wait_from || g_vi_fields - wait_from < 1800)) {
                if (!wait_from) wait_from = g_vi_fields;
                if (due == 1) n1 = g_vi_fields + 120; else n2 = g_vi_fields + 120;
                due = 0;
            }
            if (due) wait_from = 0;
            if (due) {
                char p[1100]; state_slot_path(10 + due, "", p, sizeof p); MKDIR(state_dir);
                state_request_save(state_slot_path(10 + due, ".state", p, sizeof p));
                req_auto = due; last_auto = g_vi_fields ? g_vi_fields : 1;
                fprintf(stderr, "[state] Auto %d due at VI field %u\n", due, g_vi_fields);
                if (due == 1) n1 = g_vi_fields + p1; else n2 = g_vi_fields + p2;
            }
        }
        if (au && req_auto_failed) {
            if (req_auto_failed == 1) n1 = g_vi_fields + 900; else n2 = g_vi_fields + 900;
            req_auto_failed = 0;
        }
    }
    auto_done:;
    {







        static int rw = -1; static unsigned rw_secs, rnext, rwait;
        if (rw < 0) {
            const char *e = getenv("REWIND"), *s = getenv("REWIND_SECS");
            rw = e && *e ? atoi(e) > 0 : !getenv("HEADLESS") && !getenv("PAD_SCRIPT");
            rw = rw && g_rr_mode != 2 && !getenv("REPLAY");
            rw_secs = s && atoi(s) >= 5 ? (unsigned)atoi(s) : 60;
            rnext = g_vi_fields + rw_secs * 60;
            if (rw) fprintf(stderr, "[state] rewind on: a rewind point every %u s of play, the last %d kept\n", rw_secs, REWIND_N);
            st_cfg_busy |= rw;
        }
        if (rw) {
            if (rw_rebase) {
                rw_rebase = 0; rnext = g_vi_fields + rw_secs * 60; rwait = 0;


                for (int i = 0; i < REWIND_N; i++) if (rw_field[i] && (!rw_keep_on_load || rw_field[i] > g_vi_fields)) rw_field[i] = 0;
                rw_keep_on_load = 0;
            }
            if (rw_pending >= 0 && !req_kind) {
                if (req_auto_failed == 4) { req_auto_failed = 0; rnext = g_vi_fields + 900; }
                else { rw_field[rw_pending] = rw_pending_field; rw_next_slot = (rw_pending + 1) % REWIND_N; }
                rw_pending = -1;
            }
            if (!req_kind && rw_pending < 0 && g_vi_fields >= rnext) {
                extern u32 g_dvd_last_field;
                if (g_vi_fields - g_dvd_last_field < 60 && (!rwait || g_vi_fields - rwait < 1800)) {
                    if (!rwait) rwait = g_vi_fields;
                    rnext = g_vi_fields + 120;
                } else {
                    char p[1100]; state_slot_path(16 + rw_next_slot, ".state", p, sizeof p);
                    MKDIR(state_dir);
                    rw_pending = rw_next_slot; rw_pending_field = g_vi_fields;
                    state_request_save(p);
                    req_auto = 4; rwait = 0;
                    rnext = g_vi_fields + rw_secs * 60;
                }
            }
        }
    }



    if (!test && !st_cfg_busy && !quick_test_left) {
        int rr_chain_armed(void); if (rr_chain_armed()) goto chain_armed;
        PF_HOOK_CLEAR(g_pf_hook_state);
        if (__atomic_load_n(&req_kind, __ATOMIC_SEQ_CST)) PF_HOOK_SET(g_pf_hook_state);
    }
    chain_armed:
    if (!req_kind || !g_irq_pc) return;
    char why[200] = "";
    int k = req_kind;
    if (k == 1 && req_auto) {
        if (platform_thumb_pending() && g_vi_fields - req_since < 20) return;
        if (req_skip) { req_skip--; return; }
        char lab[16]; if (req_auto == 3) snprintf(lab, sizeof lab, "Snapshot"); else if (req_auto == 4) snprintf(lab, sizeof lab, "Rewind point"); else snprintf(lab, sizeof lab, "Auto %d", req_auto);
        int rr_segment_waiting(void);
        if (g_rr_mode == 1 || rr_segment_waiting()) {
            if (req_auto == 3 || req_auto == 4) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); g_snap_t0 = ts.tv_sec + ts.tv_nsec * 1e-9; }
            if (state_snap_bg_on()) {
                void *raw = 0; unsigned long rawn = 0;
                if (save_keep(c, req_path, req_auto == 3, &raw, &rawn, why, sizeof why)) {
                    req_kind = 0; req_auto = 0; fprintf(stderr, "[state] %s saved (written in the background)\n", lab);
                    snap_mark(5); rec_continue_from(c, req_path, raw, rawn); return; }
            } else
            if (save_to(c, req_path, why, sizeof why)) { int was = req_auto; req_kind = 0; req_auto = 0; fprintf(stderr, "[state] %s saved\n", lab);
                                                          if (was == 3) { dash_copy_to_slots(req_path); snap_mark(4); }
                                                          rec_continue(c, req_path); return; }
        } else
        if (save_async(c, req_path, lab, why, sizeof why)) { req_kind = 0; req_auto = 0; return; }
        req_skip = 255;
        if (g_vi_fields - req_since > 300) { fprintf(stderr, "[state] %s skipped for now: %s (tries again in 15 s)\n", lab, why);
                                             req_auto_failed = req_auto; req_kind = 0; req_auto = 0; }
        return;
    }
    if (k == 1) {
        if (platform_thumb_pending() && g_vi_fields - req_since < 20) return;



        if (req_skip) { req_skip--; return; }
        if (save_to(c, req_path, why, sizeof why)) { req_kind = 0; msg("%s saved", state_label(req_path)); rec_continue(c, req_path); return; }
        req_skip = 255;
    } else {
        if (req_skip) { req_skip--; return; }
        int lr = load_begin(c, req_path, why, sizeof why, g_vi_fields - req_since > 60);
        if (lr == 2 && g_vi_fields - req_since > 300) lr = 0;
        if (lr == 2) { req_skip = 255; return; }
        req_kind = 0;
        msg("cannot load: %s", why); return;
    }
    if (g_vi_fields - req_since > 300) { req_kind = 0; msg("cannot save now: %s", why); }
}
