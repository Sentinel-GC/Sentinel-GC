

































#include "ppc.h"
#include "modules.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#ifndef _WIN32
#include <unistd.h>
#endif

unsigned long long g_polls;
unsigned long long g_poll_target = ~0ull;
int g_rr_mode;
int g_rr_pending;
static char rr_path[1024];
static unsigned rr_rec_from;

int rr_clip_source(char *path, int n, unsigned *from) {
    if (g_rr_mode != 1 || !rr_path[0]) return 0;
    snprintf(path, (size_t)n, "%s", rr_path); *from = rr_rec_from; return 1;
}



#define RR_SEGS 32
static struct { char path[1024]; unsigned from, to; } rr_segs[RR_SEGS];
static int rr_nsegs;
int rr_clip_segments(int i, char *path, int n, unsigned *from, unsigned *to) {
    if (i < 0 || i >= rr_nsegs) return rr_nsegs;
    int k = (rr_nsegs > RR_SEGS ? rr_nsegs - RR_SEGS : 0) + i;
    if (k >= rr_nsegs) return rr_nsegs;
    snprintf(path, (size_t)n, "%s", rr_segs[k % RR_SEGS].path); *from = rr_segs[k % RR_SEGS].from; *to = rr_segs[k % RR_SEGS].to;
    return rr_nsegs > RR_SEGS ? RR_SEGS : rr_nsegs;
}
static char rr_state_path[1200];
const char *rr_state_to_load(void) { return rr_state_path[0] ? rr_state_path : 0; }
#include <pthread.h>
static FILE *ef;
static pthread_mutex_t ef_mu = PTHREAD_MUTEX_INITIALIZER;
static int ef_ok = 1;
static unsigned long long ef_n, ef_bytes;
static unsigned long long ef_disk; static int ef_pack = -1;
static void efw_finish(void);
int g_rr_direct;

extern u32 g_vi_fields;
static FILE *rf;
static unsigned char wbuf[1 << 16];
static size_t wlen;
#define RR_QUANT 4050ull
static u64 last_t, t_reads, last_poll, pad_calls, last_pad_call, n_rec, cnt[128];
u64 g_rr_gx_sum;
#define gx_sum g_rr_gx_sum
void (*rr_live_start)(void);
static int cont_pending; static u64 cont_off;
static int pe_mode_rec = -1;
static int bp_mode_rec = -1;



static int chain_mode_rec, chain_env = -1;


static int clock1_rec, clock1_env = -1;
int rr_clock1(void) {
    if (g_rr_mode == 2) return clock1_rec;
    if (clock1_env < 0) {
        const char *e = getenv("RR_CLOCK1"), *p = getenv("POLL_FAST");
        clock1_env = !(e && atoi(e) == 0) && !(p && atoi(p) == 0);
    }
    return clock1_env;
}
int irq_chain_on(void) {
    if (g_rr_mode == 2) return chain_mode_rec;
    if (chain_env < 0) { const char *e = getenv("IRQ_CHAIN"); chain_env = !(e && atoi(e) == 0); }
    return chain_env;
}
static u32 last_hi = ~0u, last_lo = ~0u, cur_hi = 0x00808080u, cur_lo = 0x80800000u;

static long tr_a = -1, tr_b = -1;
static void tr(int kind, u64 v) {
    if (tr_a < 0 || (long)n_rec < tr_a || (long)n_rec > tr_b) return;
    extern u32 g_pi_cause, g_pi_mask; extern Ctx *g_ctx;
    fprintf(stderr, "[rr] %llu %c polls=%llu field=%u v=%llu ee=%d cause=%x mask=%x\n", (unsigned long long)n_rec, kind,
            (unsigned long long)g_polls, g_vi_fields, (unsigned long long)v, g_ctx ? (int)((g_ctx->msr >> 15) & 1) : -1,
            g_pi_cause, g_pi_mask);
}

static void wflush(void) { if (rf && wlen) { fwrite(wbuf, 1, wlen, rf); fflush(rf); wlen = 0; } }
static void wbyte(int b) { if (wlen == sizeof wbuf) wflush(); wbuf[wlen++] = (unsigned char)b; }







static int rr_gate_shut, rr_in_rec;
static int rec_open(void) {
    __atomic_store_n(&rr_in_rec, 1, __ATOMIC_SEQ_CST);
    if (__atomic_load_n(&rr_gate_shut, __ATOMIC_SEQ_CST)) { __atomic_store_n(&rr_in_rec, 0, __ATOMIC_SEQ_CST); return 0; }
    return 1;
}
static void rec_shut(void) { __atomic_store_n(&rr_in_rec, 0, __ATOMIC_RELEASE); }
static void rr_gate_close(void) {
    __atomic_store_n(&rr_gate_shut, 1, __ATOMIC_SEQ_CST);
    for (int i = 0; i < 200000 && __atomic_load_n(&rr_in_rec, __ATOMIC_SEQ_CST); i++) {
        struct timespec ts = {0, 1000}; nanosleep(&ts, 0); }
}
static void rr_gate_open(void) { wlen = 0; __atomic_store_n(&rr_gate_shut, 0, __ATOMIC_SEQ_CST); }
static void wvar(u64 v) { do { int b = v & 0x7F; v >>= 7; wbyte(b | (v ? 0x80 : 0)); } while (v); }
static void w64(u64 v) { for (int i = 0; i < 8; i++) wbyte((int)(v >> (8 * i)) & 0xFF); }

static u64 rr_stall_polls(void) {
    static u64 n;
    if (!n) { const char *e = getenv("RR_STALL_POLLS"); n = e ? strtoull(e, 0, 10) : 3000000000ull; if (!n) n = ~0ull >> 2; }
    return n;
}
static void go_live(const char *why);






static int rr_chain_on(void) { static int on = -1; if (on < 0) on = getenv("REPLAY_CHAIN") && atoi(getenv("REPLAY_CHAIN")) > 0; return on; }
static char rp_cur[1100];

static int nk = -2;
static u64 na, nb, nc;










static int rr_mark_q, rr_quiet_start;
void rr_mark_quiet(int q) { rr_mark_q = q; }
int rr_start_quiet(void) { return g_rr_pending == 2 && rr_quiet_start; }


static int rr_piece_start(const char *p) {
    FILE *f = fopen(p, "rb"); if (!f) return -1;
    char b[700]; size_t n = fread(b, 1, sizeof b, f); fclose(f);
    char *bl = NULL; for (size_t i = 0; i + 7 <= n && !bl; i++) if (!memcmp(b + i, "\nbuild ", 7)) bl = b + i;
    if (!bl) return 0;
    char *e = memchr(bl + 1, '\n', n - (size_t)(bl + 1 - b)); if (!e || e + 1 >= b + n) return 0;
    return (unsigned char)e[1];
}
static int rr_session_marked(const char *rep) {
    char base[1100]; snprintf(base, sizeof base, "%s", rep);
    char *s = strstr(base, ".rec.seg"); if (s) s[4] = 0;
    if (rr_piece_start(base) == 's') return 1;
    char p[1120];
    for (int k = 2; k < 1000; k++) {
        snprintf(p, sizeof p, "%s.seg%d", base, k);
        int c = rr_piece_start(p); if (c < 0) break;
        if (c == 's') return 1;
    }
    return 0;
}
static void read_next(void) {
    if (!rf) { nk = EOF; g_poll_target = 0; return; }
    nk = fgetc(rf);
    if (nk == 's') nk = 'S';
    if (nk == EOF) { g_poll_target = 0; return; }
    u64 *dst[3] = {&na, &nb, &nc};
    int nvar = nk == 'I' || nk == 'P' || nk == 'E' || nk == 'S' ? 1 : nk == 'T' || nk == 'C' || nk == 'Q' || nk == 'X' || nk == 'G' || nk == 'Z' ? 2 : nk == 'Y' ? 3 : 0;
    for (int i = 0; i < nvar; i++) {
        u64 v = 0; int s = 0, b;
        do { b = fgetc(rf); if (b == EOF) { nk = EOF; return; } v |= (u64)(b & 0x7F) << s; s += 7; } while (b & 0x80);
        *dst[i] = v;
    }
    if (nk == 'P' || nk == 'C' || nk == 'Q' || nk == 'S') {
        u64 v = 0;
        for (int i = 0; i < 8; i++) { int b = fgetc(rf); if (b == EOF) { nk = EOF; return; } v |= (u64)b << (8 * i); }
        *dst[nk == 'P' || nk == 'S' ? 1 : 2] = v;
    }






    if (nk == 'Z') {
        if (!rr_chain_on()) { nk = EOF; g_poll_target = 0; return; }
        extern int g_pf_hook_state; __atomic_store_n(&g_pf_hook_state, 1, __ATOMIC_SEQ_CST);
        g_poll_target = nb ? ~0ull : last_poll + na;
        return;
    }
    g_poll_target = nk == 'I' ? last_poll + na : nk == EOF ? 0 : g_polls + rr_stall_polls();
}

static void stop(int diverged, const char *why) {
    fprintf(stderr, "[replay] %s at VI field %u (record %llu)\n", why, g_vi_fields, (unsigned long long)n_rec);
    if (ef) fprintf(stderr, "[replay] screen copies: %llu applied from the recording's .efb%s\n", ef_n, ef_ok ? "" : " (stopped early: see above)");
    { extern unsigned long long g_rr_peek_diffs;
#ifndef _WIN32
      extern unsigned long long g_efb_peeks __attribute__((weak));
      unsigned long long pk = &g_efb_peeks ? g_efb_peeks : 0;
#else
      extern unsigned long long g_efb_peeks; unsigned long long pk = g_efb_peeks;
#endif
      if (pk) fprintf(stderr, "[replay] EFB peeks: %llu, live answers different from the recording: %llu\n", pk, g_rr_peek_diffs); }
    fflush(stderr);
    void stats_print(void); stats_print();
    { void smix_report(void) __attribute__((weak)); if (smix_report) smix_report(); }
    void watch_summary(void); watch_summary();
    void hwcov_dump(void); hwcov_dump();
    fflush(stderr);
    _exit(diverged ? 3 : 0);
}

static void jl_go(const char *why);
static long jl_at;
static int jl_done;
static void go_live(const char *why) {
    if (jl_at > 0 && !jl_done) { fprintf(stderr, "[replay] %s at VI field %u\n", why, g_vi_fields); jl_go("the replay could not go further - your controls from here"); return; }





    if (strncmp(why, "END", 3)) { void clip_replay_diverged(const char *) __attribute__((weak)); if (clip_replay_diverged) clip_replay_diverged(why); }
    fprintf(stderr, "[replay] %s at VI field %u: continuing live (REPLAY_CONTINUE)\n", why, g_vi_fields);
    g_rr_mode = 0; g_poll_target = ~0ull; cont_pending = 1;
    if (rr_live_start) rr_live_start();
}







static char rr_base[1024], rr_seg_src[1100]; static int rr_seg;
static int rr_seg_waiting;
static long jl_at = -2, jl_lead, jl_from = -1; static int jl_done;
static void jl_init(void) {
    if (jl_at != -2) return;
    const char *e = getenv("REPLAY_LIVE_AT"), *l = getenv("LEADIN_FIELDS");
    jl_at = e && *e && atol(e) > 0 ? atol(e) : -1; jl_lead = l && atol(l) > 0 ? atol(l) : 0;
    if (jl_at > 0) fprintf(stderr, "[jump] jumping in at VI field %ld: the recording is replayed fast to %ld, then %ld fields with the countdown\n",
                           jl_at, jl_at - jl_lead, jl_lead);
}
int rr_jump_ff(void) {
    jl_init();
    if (jl_at <= 0 || jl_done || g_rr_mode != 2) return 0;
    if (jl_from < 0) jl_from = g_vi_fields;
    return (long)g_vi_fields < jl_at - jl_lead;
}
int rr_jump_percent(void) { return jl_at > 0 && jl_from >= 0 && jl_at - jl_lead > jl_from ? (int)(100 * ((long)g_vi_fields - jl_from) / (jl_at - jl_lead - jl_from)) : 0; }





volatile long g_jump_preroll_left;
int rr_jump_secs_left(void) {
    jl_init();
    if (jl_at <= 0 || jl_done || g_rr_mode != 2 || !jl_lead) return 0;
    long left = jl_at - (long)g_vi_fields + (g_jump_preroll_left > 0 ? g_jump_preroll_left : 0);
    if (left <= 0 || left > jl_lead) return 0;
    return (int)((left * 1001 + 59999) / 60000);
}
int rr_jump_done(void) { return jl_done; }
int rr_jump_active(void) { jl_init(); return jl_at > 0 && !jl_done; }
void state_request_save(const char *path) __attribute__((weak));
static void jl_go(const char *why) {
    jl_done = 1;
    fprintf(stderr, "[jump] VI field %u: your controls from here (%s)\n", g_vi_fields, why);
    pthread_mutex_lock(&ef_mu); if (ef) { fclose(ef); ef = 0; } pthread_mutex_unlock(&ef_mu);
    if (rf) { fclose(rf); rf = 0; }
    g_rr_mode = 0; g_poll_target = ~0ull; cont_pending = 1;
    if (rr_live_start) rr_live_start();
    const char *rec = getenv("REC");
    if (rec && *rec && state_request_save) {
        char sp[1100]; snprintf(sp, sizeof sp, "%s.jump.state", rec);
        { void exi_card_snapshot(const char *) __attribute__((weak)); if (exi_card_snapshot) exi_card_snapshot(rec); }
        snprintf(rr_path, sizeof rr_path, "%s", rec); rr_base[0] = 0; rr_seg = 0;
        rr_seg_src[0] = 0; g_rr_pending = 1; rr_seg_waiting = 1;
        state_request_save(sp);
    }
}
int hostaudio_volume(int set) __attribute__((weak));
volatile long g_jump_preroll_req;
volatile int g_jump_preroll_res;
void rr_jump_poll(void) {
    jl_init();
    {   static int tries, asked;
        if (tries >= 0 && jl_at > 0 && !jl_done && g_rr_mode == 2 && jl_lead) {
            long avail = jl_at - (long)g_vi_fields, d = jl_lead - avail;
            int res = g_jump_preroll_res; g_jump_preroll_res = 0;
            if (res > 0) { tries = -1; fprintf(stderr, "[jump] VI field %u: the countdown ran on a black window first (%ld field(s) before the start)\n", g_vi_fields, (long)asked); }
            else if (d < 30 || avail < 30) tries = -1;
            else if (!g_jump_preroll_req) {
                if (res < 0 && ++tries == 1) fprintf(stderr, "[jump] VI field %u: no picture to show the black countdown on yet - asked again\n", g_vi_fields);
                asked = (int)d; g_jump_preroll_req = d;
            }
        } else if (jl_at > 0 && (jl_done || g_rr_mode != 2)) { tries = -1; g_jump_preroll_req = 0; }
    }
    {   static int muted = -1;
        int ff = rr_jump_ff();
        if (ff && muted < 0 && hostaudio_volume) { muted = hostaudio_volume(-1); hostaudio_volume(0); }
        else if (!ff && muted >= 0 && hostaudio_volume) { hostaudio_volume(muted); muted = -2; } }
    {   static int said;
        if (!said && jl_at > 0 && !jl_done && g_rr_mode == 2 && jl_lead && (long)g_vi_fields >= jl_at - jl_lead) {
            said = 1; fprintf(stderr, "[jump] VI field %u: the countdown starts (%d s), sound on, normal speed\n", g_vi_fields, rr_jump_secs_left()); } }
    if (jl_at > 0 && !jl_done && g_rr_mode == 2 && (long)g_vi_fields >= jl_at) jl_go("the moment you chose");
    {
        static long td = -2; if (td == -2) { const char *e = getenv("REPLAY_TEST_DIVERGE_AT"); td = e ? atol(e) : -1; }
        if (td >= 0 && g_rr_mode == 2 && (long)g_vi_fields >= td && getenv("REPLAY_CONTINUE")) { td = -1; go_live("DIVERGED: asked for by REPLAY_TEST_DIVERGE_AT (a test)"); }
    }
}

static void take(int kind) {
    if (nk == -2) read_next();
    {


        static long until = -2; static unsigned f0;
        if (until == -2) { const char *e = getenv("REPLAY_SECONDS"); until = e && atol(e) > 0 ? atol(e) * 60 : -1; f0 = g_vi_fields; }
        if (until > 0 && g_vi_fields - f0 >= (unsigned)until) stop(0, "END of recording: replay finished (REPLAY_SECONDS reached)");
    }
    if (nk == EOF && jl_at > 0 && !jl_done) { jl_go("the recording ends before the moment you chose"); return; }
    if (nk == EOF) {


        static int cont = -1; if (cont < 0) cont = getenv("REPLAY_CONTINUE") != NULL;
        if (cont) {


            void clip_replay_end(void) __attribute__((weak));
            if (clip_replay_end) clip_replay_end();
            go_live("END of recording");
            return;
        }
        stop(0, "END of recording: replay finished");
    }
    if (nk != kind) {
        char m[96]; snprintf(m, sizeof m, "DIVERGED: the game did '%c' where the recording has '%c'", kind, nk);
        stop(1, m);
    }
    n_rec++;
}

void rr_close(void) {
    if (g_rr_mode == 1) {
        rr_gate_close();
        wflush();
        fprintf(stderr, "[record] closed: %llu records (T=%llu I=%llu P=%llu C=%llu), VI field %u\n",
                (unsigned long long)n_rec, (unsigned long long)cnt['T'], (unsigned long long)cnt['I'],
                (unsigned long long)cnt['P'], (unsigned long long)cnt['C'], g_vi_fields);
        if (cnt['Q']) fprintf(stderr, "[record] players 2-4: %llu controller changes (Q)\n", (unsigned long long)cnt['Q']);
        if (cnt['E']) fprintf(stderr, "[record] draw-done/token events raised when the GX thread got there: %llu checks (E)\n", (unsigned long long)cnt['E']);
        if (cnt['G']) fprintf(stderr, "[record] graphics status reads answered busy, written down (CP_STATUS_NOWAIT): %llu (G)\n", (unsigned long long)cnt['G']);
    }
    if (g_rr_mode == 2 && ef)
        fprintf(stderr, "[replay] screen copies: %llu applied from the recording's .efb%s\n", ef_n, ef_ok ? "" : " (stopped early: see above)");
    pthread_mutex_lock(&ef_mu);
    if (ef && g_rr_mode == 1) {
        efw_finish();
        fprintf(stderr, "[record] screen copies: %llu (%llu KB the GPU wrote into RAM, %llu KB in the recording's .efb%s)\n",
                ef_n, ef_bytes / 1024, ef_disk / 1024, ef_pack ? "" : ", REC_EFB_PACK=0: not packed");
    }
    if (ef) { fclose(ef); ef = NULL; }
    ef_disk = 0;
    pthread_mutex_unlock(&ef_mu);
    if (rf) fclose(rf);
    rf = NULL;
}




extern const char g_engine_version[];
extern const FnEnt g_func_table[];
extern const unsigned g_func_count;
static void rr_build_id(char *out, size_t n) {
    u32 h = 2166136261u;
    for (unsigned i = 0; i < g_func_count; i++) { h ^= g_func_table[i].addr; h *= 16777619u; }
    int gx_pe_async(void);
    int rr_clock1(void);
    int gx_bp_async(void) __attribute__((weak));
    snprintf(out, n, "%s | code %08x (%u functions)%s%s%s%s", g_engine_version, h, g_func_count, gx_pe_async() ? " | peasync" : "",
             irq_chain_on() ? " | irqchain" : "", rr_clock1() ? " | clock1" : "", gx_bp_async && gx_bp_async() ? " | bpasync" : "");
}




static void rr_build_key(const char *id, char *out, size_t n) {
    const char *rt = strstr(id, "rt:"), *code = strstr(id, "| code ");
    if (!rt || !code) { out[0] = 0; return; }
    size_t rl = strcspn(rt, " |");
    snprintf(out, n, "%.*s %s", (int)rl, rt, code);
    char *f = strstr(out, " | bpasync");
    if (f) memmove(f, f + 10, strlen(f + 10) + 1);
}














unsigned long sz_pack_tab(const unsigned char *in, unsigned long n, unsigned char *out, u32 *tab);
int sz_unpack(const unsigned char *in, unsigned long n, unsigned char *out, unsigned long outn);
typedef struct efq { struct efq *next; u8 kind; u32 h[4]; u32 n; u8 data[]; } efq;
static pthread_mutex_t wq_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t wq_cv = PTHREAD_COND_INITIALIZER;
static efq *wq_head, *wq_tail; static unsigned long long wq_bytes; static int wq_stop, wq_run;
static pthread_t wq_th;
static void efw_put(efq *e) {
    pthread_mutex_lock(&wq_mu);
    e->next = 0; if (wq_tail) wq_tail->next = e; else wq_head = e; wq_tail = e; wq_bytes += e->n;
    pthread_cond_signal(&wq_cv); pthread_mutex_unlock(&wq_mu);
}
static void efw_write(FILE *f, efq *e, int behind, u8 **tmp, u8 **zb, unsigned long *cap, u32 *tab) {
    if (e->kind == 'N') { fputc('N', f); ef_disk += 1; return; }
    if (e->kind == 'K') { fputc('K', f); fwrite(e->data, 4, 1, f); ef_disk += 5; return; }
    unsigned long n = e->n, need = n + n / 255 + 64;
    if (ef_pack && !behind && n >= 256) {
        if (*cap < need) { free(*tmp); free(*zb); *tmp = malloc(need); *zb = malloc(need); *cap = *tmp && *zb ? need : 0; }
        if (*cap) {
            u8 *t = *tmp, *b = e->data;
            t[0] = b[0]; t[1] = b[1];
            for (unsigned long j = 2; j < n; j++) t[j] = (u8)(b[j] - b[j - 2]);
            u32 z = (u32)sz_pack_tab(t, n, *zb, tab);
            if (z < n - n / 10) {
                fputc('Z', f); fwrite(e->h, sizeof e->h, 1, f); fwrite(&z, 4, 1, f); fwrite(*zb, 1, z, f);
                ef_disk += 21 + z; return;
            }
        }
    }
    fputc('C', f); fwrite(e->h, sizeof e->h, 1, f); fwrite(e->data, 1, n, f); ef_disk += 17 + n;
}
static void *efw_main(void *arg) {
    FILE *f = arg; u8 *tmp = 0, *zb = 0; unsigned long cap = 0;
    u32 *tab = malloc(sizeof(u32) << 16);
    for (;;) {
        pthread_mutex_lock(&wq_mu);
        while (!wq_head && !wq_stop) pthread_cond_wait(&wq_cv, &wq_mu);
        efq *e = wq_head;
        if (!e) { pthread_mutex_unlock(&wq_mu); break; }
        wq_head = e->next; if (!wq_head) wq_tail = 0;
        int behind = wq_bytes > (64u << 20); wq_bytes -= e->n;
        pthread_mutex_unlock(&wq_mu);
        efw_write(f, e, behind || !tab, &tmp, &zb, &cap, tab);
        free(e);
    }
    free(tmp); free(zb); free(tab);
    return 0;
}
static void efw_start(void) {
    if (ef_pack < 0) { const char *e = getenv("REC_EFB_PACK"); ef_pack = !(e && *e == '0'); }
    wq_stop = 0; wq_run = pthread_create(&wq_th, 0, efw_main, ef) == 0;
}
static void efw_finish(void) {
    if (!wq_run) return;
    pthread_mutex_lock(&wq_mu); wq_stop = 1; pthread_cond_signal(&wq_cv); pthread_mutex_unlock(&wq_mu);
    pthread_join(wq_th, 0); wq_run = 0;
}
static void efb_open(const char *rec, int write) {
    char p[1024]; snprintf(p, sizeof p, "%s.efb", rec);
    ef = fopen(p, write ? "wb" : "rb");
    if (ef && write) efw_start();
    if (!ef && !write) fprintf(stderr, "[replay] no %s (recorded before v1.43k): bytes the GPU wrote into RAM (screen probes) are "
                                   "not in this recording - a game that reads them may diverge\n", p);
}
static void rr_efb_copy_locked(int wrote, u32 dst, u32 rows, u32 rowbytes, u32 stride);
void rr_efb_copy(int wrote, u32 dst, u32 rows, u32 rowbytes, u32 stride) {
    if (!ef || !g_rr_mode) return;
    pthread_mutex_lock(&ef_mu);
    if (ef) rr_efb_copy_locked(wrote, dst, rows, rowbytes, stride);
    pthread_mutex_unlock(&ef_mu);
}
static void rr_efb_copy_locked(int wrote, u32 dst, u32 rows, u32 rowbytes, u32 stride) {
    extern u8 *g_mem;
    if (g_rr_mode == 1) {
        if (!ef_ok) return;
        u64 n = wrote ? (u64)rows * rowbytes : 0;
        efq *e = n > (256u << 20) ? 0 : malloc(sizeof *e + n);
        if (!e) { fprintf(stderr, "[record] screen copy %llu: no memory for %llu bytes - recording stops here\n", ef_n, n); ef_ok = 0; return; }
        e->kind = wrote ? 'C' : 'N'; e->n = (u32)n;
        e->h[0] = dst; e->h[1] = rows; e->h[2] = rowbytes; e->h[3] = stride;
        for (u32 r = 0; wrote && r < rows; r++) {
            u32 a = (dst + r * stride) & 0x01FFFFFFu;
            if (a + rowbytes <= 0x01800000u) memcpy(e->data + (u64)r * rowbytes, g_mem + a, rowbytes); else memset(e->data + (u64)r * rowbytes, 0, rowbytes);
        }
        efw_put(e);
        ef_n++; ef_bytes += n;
        return;
    }
    if (!ef_ok) return;
    int k = fgetc(ef);
    if (k == EOF) { ef_ok = 0; return; }
    if (k == 'N') return;
    u32 h[4], z = 0;
    if ((k != 'C' && k != 'Z') || fread(h, sizeof h, 1, ef) != 1 || h[1] > 4096 || h[2] > 65536 ||
        (k == 'Z' && (fread(&z, 4, 1, ef) != 1 || z > (u64)h[1] * h[2] + (u64)h[1] * h[2] / 255 + 64))) {
        fprintf(stderr, "[replay] EFB copy stream damaged at copy %llu - ignored from here\n", ef_n); ef_ok = 0; return; }
    if (h[0] != dst) fprintf(stderr, "[replay] EFB copy %llu: recorded destination %08x, this run %08x (out of step)\n", ef_n, h[0], dst);
    u64 n = (u64)h[1] * h[2];
    static u8 *buf, *zb; static u64 cap, zcap;
    if (cap < n) { free(buf); buf = malloc(n); cap = buf ? n : 0; }
    if (k == 'Z' && zcap < z) { free(zb); zb = malloc(z); zcap = zb ? z : 0; }
    if (cap < n || (k == 'Z' && zcap < z)) { ef_ok = 0; return; }
    if (k == 'C') { if (fread(buf, 1, n, ef) != n) { ef_ok = 0; return; } }
    else {
        if (fread(zb, 1, z, ef) != z || !sz_unpack(zb, z, buf, n)) {
            fprintf(stderr, "[replay] EFB copy %llu: packed bytes damaged - ignored from here\n", ef_n); ef_ok = 0; return; }
        for (u64 j = 2; j < n; j++) buf[j] = (u8)(buf[j] + buf[j - 2]);
    }
    for (u32 r = 0; r < h[1]; r++) {
        u32 a = (h[0] + r * h[3]) & 0x01FFFFFFu;
        if (a + h[2] <= 0x01800000u) memcpy(g_mem + a, buf + (u64)r * h[2], h[2]);
    }
    ef_n++;
}


static void rr_atexit_once(void) { static int done; if (!done) { done = 1; atexit(rr_close); } }









void rr_segment_end(const char *why) {
    if (g_rr_mode != 1) return;
    if (!rr_base[0]) snprintf(rr_base, sizeof rr_base, "%s", rr_path);
    { char *s = strstr(rr_base, ".rec.seg"); if (s) s[4] = 0; }
    { extern int g_rr_direct;
      if (rec_open()) { tr('Z', g_polls); wbyte('Z'); wvar(g_polls - last_poll); wvar(g_rr_direct ? 1 : 0); n_rec++; rec_shut(); } }
    rr_close();
    { int k = rr_nsegs++ % RR_SEGS;
      snprintf(rr_segs[k].path, sizeof rr_segs[k].path, "%s", rr_path); rr_segs[k].from = rr_rec_from; rr_segs[k].to = g_vi_fields; }
    g_rr_mode = 0;
    snprintf(rr_path, sizeof rr_path, "%s.seg%d", rr_base, ++rr_seg + 1);
    rr_seg_src[0] = 0; g_rr_pending = 1; rr_seg_waiting = 1;
    fprintf(stderr, "[record] %s: this recording ends here; the rest is recorded from that state into %s\n", why, rr_path);
}
int rr_segment_waiting(void) { return rr_seg_waiting && g_rr_pending == 1; }

void rr_segment_at_load(const char *state) {
    if (g_rr_mode == 1) rr_segment_end("a save state is being loaded");
    if (rr_segment_waiting() && state) snprintf(rr_seg_src, sizeof rr_seg_src, "%s", state);
}





static void rr_print_game_settings(void) {
    static const char *const gk[] = {"WIDESCREEN", "WS_ASPECT", "CP_STATUS_NOWAIT", "XFB_TEX", "DVD_SPEED_MBPS", "CPU_TUNE", "AUDIO_CATCHUP", "AUDIO_WAITMIX", 0};
    char ln[512]; size_t n = 0; ln[0] = 0;
    for (int i = 0; gk[i]; i++) { const char *v = getenv(gk[i]);
        if (v && *v && strcmp(v, "default") && !strpbrk(v, " \t\r\n") && n + strlen(gk[i]) + strlen(v) + 3 < sizeof ln)
            n += (size_t)snprintf(ln + n, sizeof ln - n, " %s=%s", gk[i], v); }
    fprintf(stderr, "[record] game settings:%s\n", n ? ln : " (none)");
}



int (*g_state_bg_copy_after)(const char *src, const char *dst);

void rr_segment_source(const char *state) { if (g_rr_pending == 1 && rr_seg_src[0] && state) snprintf(rr_seg_src, sizeof rr_seg_src, "%s", state); }



int rr_chain_armed(void) { return g_rr_mode == 2 && nk == 'Z'; }
const char *rr_chain_due(void) {
    extern int g_rr_direct;
    if (g_rr_mode != 2 || nk != 'Z' || g_polls != last_poll + na || (u64)(g_rr_direct ? 1 : 0) != nb) return 0;
    static char next[1100], st[1200];
    const char *s = strstr(rp_cur, ".rec.seg");
    if (s) snprintf(next, sizeof next, "%.*s.rec.seg%d", (int)(s - rp_cur), rp_cur, atoi(s + 8) + 1);
    else snprintf(next, sizeof next, "%s.seg2", rp_cur);
    snprintf(st, sizeof st, "%s.state", next);
    FILE *t = fopen(next, "rb"), *u = fopen(st, "rb");
    char hdr[8] = {0}, line[512];
    int ok = t && u && fread(hdr, 1, 7, t) == 7 && !memcmp(hdr, "NFREC3\n", 7) && fgets(line, sizeof line, t);
    if (u) fclose(u);
    if (!ok) {
        if (t) fclose(t);
        fprintf(stderr, "[replay] chain: %s (or its .state) is missing - the replay ends with segment %s\n", next, rp_cur);
        nk = EOF; g_poll_target = 0; return 0;
    }
    fprintf(stderr, "[replay] chain: %s ended here (VI field %u) - going on with %s from its state\n", rp_cur, g_vi_fields, next);
    pthread_mutex_lock(&ef_mu);
    if (ef) { fclose(ef); ef = NULL; }
    pthread_mutex_unlock(&ef_mu);
    fclose(rf); rf = t;
    efb_open(next, 0);
    snprintf(rp_cur, sizeof rp_cur, "%s", next);
    snprintf(rr_path, sizeof rr_path, "%s", next);
    g_rr_mode = 0; g_rr_pending = 2; nk = -2; g_poll_target = ~0ull;
    return st;
}

void rr_init(void) {
    const char *rec = getenv("REC"), *rep = getenv("REPLAY");
    if (getenv("RR_TRACE")) sscanf(getenv("RR_TRACE"), "%ld-%ld", &tr_a, &tr_b);
    if (rep) {
        char hdr[8] = {0};
        rf = fopen(rep, "rb");
        snprintf(rp_cur, sizeof rp_cur, "%s", rep);
        if (!rf || fread(hdr, 1, 7, rf) != 7 || (memcmp(hdr, "NFREC2\n", 7) && memcmp(hdr, "NFREC3\n", 7))) {
            fprintf(stderr, "[replay] cannot open %s (or not an NFREC2/3 recording; v1 files need the v1.18 build)\n", rep);
            exit(2);
        }
        if (!memcmp(hdr, "NFREC3\n", 7)) {
            char line[512] = "", me[512];
            if (!fgets(line, sizeof line, rf)) line[0] = 0;
            line[strcspn(line, "\n")] = 0;
            pe_mode_rec = strstr(line, "| peasync") != NULL;
            bp_mode_rec = strstr(line, "| bpasync") != NULL;
            chain_mode_rec = strstr(line, "| irqchain") != NULL;
            clock1_rec = strstr(line, "| clock1") != NULL;
            g_rr_mode = 2;
            rr_build_id(me, sizeof me);
            char k1[256], k2[256];
            rr_build_key(line, k1, sizeof k1); rr_build_key(me, k2, sizeof k2);
            if (strncmp(line, "build ", 6) || !k1[0] || strcmp(k1, k2))
                fprintf(stderr, "[replay] WARNING: recorded by a DIFFERENT build - expect an early DIVERGED.\n"
                        "[replay]   recording: %s\n[replay]   this exe:  %s\n"
                        "[replay]   (a replay needs the same generated code: rebuild the game at the recording's engine, or record again)\n",
                        line[0] ? line + 6 : "?", me);
            else if (strcmp(line + 6, me))
                fprintf(stderr, "[replay] same game code and runtime as the recording (%s; recorded by: %s)\n", k2, line + 6);
            else fprintf(stderr, "[replay] same build as the recording (%s)\n", me);
        } else fprintf(stderr, "[replay] old NFREC2 recording: no build fingerprint, the build cannot be checked\n");
        g_rr_mode = 2;
        efb_open(rep, 0);
        { int k = fgetc(rf); if (k != EOF) ungetc(k, rf);
          if (k == 'S' || k == 's') {





              rr_quiet_start = k == 's' || (strstr(rep, ".rec.seg") != NULL && !rr_session_marked(rep));
              char sp[1100]; snprintf(sp, sizeof sp, "%s.state", rep);
              FILE *t = fopen(sp, "rb");
              if (!t) { fprintf(stderr, "[replay] %s was recorded from a save state, but %s is missing\n", rep, sp); exit(2); }
              fclose(t);
              if (!getenv("STATE_LOAD")) snprintf(rr_state_path, sizeof rr_state_path, "%s:2", sp);
              g_rr_mode = 0; g_rr_pending = 2; snprintf(rr_path, sizeof rr_path, "%s", rep);
              fprintf(stderr, "[replay] %s starts at a save state: booting, loading %s, then replaying from that moment\n", rep, sp);
              return;
          } }
        read_next();
        fprintf(stderr, "[replay] replaying %s (ticker off; time, interrupts and input come from the recording)\n", rep);
    } else if (rec && getenv("STATE_LOAD")) {
        g_rr_pending = 1; snprintf(rr_path, sizeof rr_path, "%s", rec);
        fprintf(stderr, "[record] will record %s from the moment the save state is loaded\n", rec);
    } else if (rec) {
        rf = fopen(rec, "wb"); rr_gate_open();
        if (!rf) { fprintf(stderr, "[record] cannot create %s\n", rec); return; }
        { char id[512]; rr_build_id(id, sizeof id); fprintf(rf, "NFREC3\nbuild %s\n", id); }
        g_rr_mode = 1; rr_rec_from = 0;
        snprintf(rr_path, sizeof rr_path, "%s", rec);
        efb_open(rec, 1);
        rr_atexit_once();
        fprintf(stderr, "[record] recording to %s\n", rec);
        rr_print_game_settings();
    }
}



static u64 q_calls[4], q_last[4];
static u32 q_hi[4] = {0, 0x80000000u, 0x80000000u, 0x80000000u}, q_lo[4];
static u64 cp_idle_n;
void rr_state_loaded(u64 *tb_offset) {
    if (!g_rr_pending) return;
    int mode = g_rr_pending; g_rr_pending = 0;



    g_rr_direct = 0;
    g_polls = 0; last_poll = 0; t_reads = 0; last_t = 0; gx_sum = 0; n_rec = 0;



    cp_idle_n = 0;
    pad_calls = 0; last_pad_call = 0; last_hi = last_lo = ~0u; cur_hi = 0x00808080u; cur_lo = 0x80800000u;
    for (int i = 0; i < 4; i++) { q_calls[i] = q_last[i] = 0; q_hi[i] = i ? 0x80000000u : 0; q_lo[i] = 0; }
    if (mode == 1) {
        rr_seg_waiting = 0;
        rf = fopen(rr_path, "wb"); rr_gate_open();
        if (!rf) { fprintf(stderr, "[record] cannot create %s\n", rr_path); return; }
        { char id[512]; rr_build_id(id, sizeof id); fprintf(rf, "NFREC3\nbuild %s\n", id); }
        wbyte(rr_mark_q ? 's' : 'S'); rr_mark_q = 0; wvar(g_vi_fields); w64(*tb_offset); n_rec++;





        { void exi_card_snapshot(const char *) __attribute__((weak)); if (exi_card_snapshot) exi_card_snapshot(rr_path); }
        g_rr_mode = 1; rr_rec_from = g_vi_fields;
        efb_open(rr_path, 1);
        rr_atexit_once();
        {
            char src[1100], dst[1100]; snprintf(src, sizeof src, "%s", rr_seg_src[0] ? rr_seg_src : getenv("STATE_LOAD") ? getenv("STATE_LOAD") : "");
            rr_seg_src[0] = 0;
            char *col = strrchr(src, ':'); if (col && col > src + 1 && strchr("0123456789.", col[1])) *col = 0;
            snprintf(dst, sizeof dst, "%s.state", rr_path);
            extern int (*g_state_bg_copy_after)(const char *src, const char *dst);
            if (src[0] && g_state_bg_copy_after && g_state_bg_copy_after(src, dst))
                fprintf(stderr, "[record] recording from the save state (VI field %u) to %s - the state is copied to %s once it is written\n",
                        g_vi_fields, rr_path, dst);
            else {
            FILE *a = fopen(src, "rb"), *b = a ? fopen(dst, "wb") : NULL; size_t n; static char buf[1 << 16];
            if (a && b) while ((n = fread(buf, 1, sizeof buf, a)) > 0) fwrite(buf, 1, n, b);
            if (a) { fclose(a); } if (b) { fclose(b); }
            fprintf(stderr, "[record] recording from the save state (VI field %u) to %s - the state is copied to %s%s\n",
                    g_vi_fields, rr_path, dst, a && b ? "" : " (COULD NOT COPY THE STATE)");
            }
            rr_print_game_settings();
        }
    } else {
        g_rr_mode = 2;
        read_next();
        if (nk != 'S') { stop(1, "DIVERGED: a save-state recording must begin with its S record"); return; }
        if (na != g_vi_fields) fprintf(stderr, "[replay] note: the state loaded at VI field %u, the recording's at %llu\n", g_vi_fields, (unsigned long long)na);
        *tb_offset = nb; n_rec++;
        read_next();
        fprintf(stderr, "[replay] replaying %s from the save state (VI field %u; ticker quiet, time and input from the recording)\n", rr_path, g_vi_fields);
    }
}



u64 rr_ticks(u64 real) {
    if (!g_rr_mode) {
        if (cont_pending) { cont_pending = 0; cont_off = last_t > real ? last_t - real : 0; }
        return real + cont_off;
    }
    t_reads++;
    if (g_rr_mode == 1) {
        if (real >= last_t + RR_QUANT) {
            if (rec_open()) { tr('T', real); wbyte('T'); wvar(t_reads); wvar(real - last_t); cnt['T']++; n_rec++; rec_shut(); }
            last_t = real; t_reads = 0;
        } else last_t++;
        return last_t;
    }
    if (nk == 'T' && t_reads == na) {
        tr('T', last_t + nb); take('T'); if (!g_rr_mode) return real; last_t += nb; t_reads = 0; read_next();
    } else if (nk == 'T' && t_reads > na) {

        char m[128];
        snprintf(m, sizeof m, "DIVERGED: %llu clock reads since the last time jump, the recording jumps after %llu",
                 (unsigned long long)t_reads, (unsigned long long)na);


        if (getenv("REPLAY_CONTINUE")) { go_live(m); return real; }
        stop(1, m);
    } else last_t++;
    return last_t;
}




unsigned long long g_rr_peek_diffs;
void rr_efb_peek(u32 *v) {
    if (!ef || !g_rr_mode) return;
    pthread_mutex_lock(&ef_mu);
    if (g_rr_mode == 1) { efq *e = malloc(sizeof *e + 4); if (e) { e->kind = 'K'; e->n = 0; memcpy(e->data, v, 4); efw_put(e); } ef_n++; }
    else if (ef_ok) {
        int k = fgetc(ef); u32 r;
        if (k == 'K' && fread(&r, 4, 1, ef) == 1) {


            if (*v != r) { g_rr_peek_diffs++; if (g_rr_peek_diffs <= 5) fprintf(stderr, "[replay] EFB peek %llu: live %08x, recorded %08x\n", ef_n, *v, r); }
            *v = r; ef_n++; }
        else { if (k != EOF) ungetc(k, ef); fprintf(stderr, "[replay] EFB peek %llu: not in the recording here (out of step)\n", ef_n); }
    }
    pthread_mutex_unlock(&ef_mu);
}
void rr_irq(void) {
    if (g_rr_direct) { g_rr_direct = 0; return; }
    if (g_rr_mode == 1) { if (rec_open()) { tr('I', g_polls); wbyte('I'); wvar(g_polls - last_poll); n_rec++; cnt['I']++; rec_shut(); } last_poll = g_polls; return; }
    if (g_rr_mode == 2) {
        tr('I', g_polls);
        if (nk != 'I' && nk != EOF && nk != -2) {



            { int pk = rf ? fgetc(rf) : EOF; if (pk != EOF) ungetc(pk, rf);
              if (pk == EOF && nk == 'T') {
                  static int c2 = -1; if (c2 < 0) c2 = getenv("REPLAY_CONTINUE") != NULL;
                  if (c2) { void clip_replay_end(void) __attribute__((weak)); if (clip_replay_end) clip_replay_end();
                            go_live("END of recording"); return; }
                  stop(0, "END of recording: replay finished (its last record, a clock read, was written while the session closed)"); } }
            char m[200];
            snprintf(m, sizeof m, "STALLED: the game went idle for %llu polls where the recording continues with '%c' "
                     "(a silent divergence before this point)", (unsigned long long)rr_stall_polls(), nk);
            static int cont = -1; if (cont < 0) cont = getenv("REPLAY_CONTINUE") != NULL;
            if (cont) { go_live(m); return; }
            stop(1, m);
        }
        take('I');
        if (!g_rr_mode) return;
        u64 p = last_poll + na;
        if (p != g_polls) {
            char m[128];
            snprintf(m, sizeof m, "DIVERGED: interrupt check at poll %llu, recorded at poll %llu",
                     (unsigned long long)g_polls, (unsigned long long)p);
            if (getenv("REPLAY_CONTINUE")) { go_live(m); return; }
            stop(1, m);
        }
        last_poll = p;
        read_next();
    }
}


int rr_pe_mode(void) { return pe_mode_rec > 0; }
int rr_bp_mode(void) { return bp_mode_rec > 0; }
void rr_pe(int n) { if (g_rr_mode == 1 && rec_open()) { tr('E', (u64)n); wbyte('E'); wvar((u64)n); n_rec++; cnt['E']++; rec_shut(); } }
int rr_pe_take(void) {
    if (g_rr_mode != 2 || nk != 'E') return 0;
    int n = (int)na; tr('E', na); take('E'); if (!g_rr_mode) return 0; read_next();
    return n;
}






void rr_cp_rec(int busy, u32 word) {
    if (g_rr_mode != 1) return;
    if (!busy) { cp_idle_n++; return; }
    if (rec_open()) { tr('G', cp_idle_n); wbyte('G'); wvar(cp_idle_n); wvar((u64)word); n_rec++; cnt['G']++; rec_shut(); }
    cp_idle_n = 0;
}
int rr_cp_take(u32 *word) {
    if (g_rr_mode != 2) return 0;
    if (nk == -2) read_next();
    if (nk != 'G' || cp_idle_n != na) { cp_idle_n++; return 0; }
    *word = (u32)nb; tr('G', na); take('G'); if (!g_rr_mode) return 0; read_next();
    cp_idle_n = 0; return 1;
}


void rr_pad(int ch, u32 *hi, u32 *lo) {
    if (ch) {
        q_calls[ch]++;
        if (g_rr_mode == 1 && (*hi != q_hi[ch] || *lo != q_lo[ch])) {
            if (rec_open()) { wbyte('Q'); wvar((u64)ch); wvar(q_calls[ch] - q_last[ch]); w64(((u64)*hi << 32) | *lo); n_rec++; cnt['Q']++; rec_shut(); }
            q_last[ch] = q_calls[ch]; q_hi[ch] = *hi; q_lo[ch] = *lo;
        } else if (g_rr_mode == 2) {
            if (nk == 'Q' && na == (u64)ch && q_last[ch] + nb == q_calls[ch]) {
                n_rec++; q_hi[ch] = (u32)(nc >> 32); q_lo[ch] = (u32)nc; q_last[ch] = q_calls[ch];
                read_next();
            }
            *hi = q_hi[ch]; *lo = q_lo[ch];
        }
        return;
    }
    pad_calls++;
    if (g_rr_mode == 1) {
        if (*hi != last_hi || *lo != last_lo) {
            if (rec_open()) { wbyte('P'); wvar(pad_calls - last_pad_call); w64(((u64)*hi << 32) | *lo); n_rec++; cnt['P']++; rec_shut(); }
            last_pad_call = pad_calls; last_hi = *hi; last_lo = *lo;
        }
        return;
    }
    if (g_rr_mode == 2) {
        if (nk == 'P' && last_pad_call + na == pad_calls) {
            n_rec++;
            cur_hi = (u32)(nb >> 32); cur_lo = (u32)nb; last_pad_call = pad_calls;
            read_next();
        }
        *hi = cur_hi; *lo = cur_lo;
    }
}


void rr_gx(u32 val, int size) {
    gx_sum = (gx_sum ^ ((u64)val + (u64)size * 0x9E3779B97F4A7C15ull)) * 0x100000001B3ull;
}




void rr_cheat(int code, int on) { if (g_rr_mode == 1 && rec_open()) { wbyte('X'); wvar((u64)code); wvar((u64)on); n_rec++; cnt['X']++; rec_shut(); } }

void rr_cheat_line(int kind, unsigned a, unsigned b) { if (g_rr_mode == 1 && rec_open()) { wbyte('Y'); wvar((u64)kind); wvar((u64)a); wvar((u64)b); n_rec++; cnt['Y']++; rec_shut(); } }
int rr_cheat_line_next(int *kind, unsigned *a, unsigned *b) {
    if (g_rr_mode != 2) return 0;
    if (nk == -2) read_next();
    if (nk != 'Y') return 0;
    *kind = (int)na; *a = (unsigned)nb; *b = (unsigned)nc; take('Y'); if (g_rr_mode == 2) read_next();
    return 1;
}
int rr_cheat_next(int *code, int *on) {
    if (g_rr_mode != 2) return 0;
    if (nk == -2) read_next();
    if (nk != 'X') return 0;
    *code = (int)na; *on = (int)nb; take('X'); if (g_rr_mode == 2) read_next();
    return 1;
}

void rr_checkpoint(void) {
    if (g_rr_mode == 1) {
        if (rec_open()) { wbyte('C'); wvar(g_vi_fields); wvar(g_polls); w64(gx_sum); n_rec++; cnt['C']++;
            if ((g_vi_fields & 63) == 0) wflush();
            rec_shut(); }
        return;
    }
    if (g_rr_mode == 2) {
        take('C');
        if (!g_rr_mode) return;


        static int igx = -1; if (igx < 0) igx = getenv("RR_IGNORE_GX") && atoi(getenv("RR_IGNORE_GX"));
        if (na != g_vi_fields || nb != g_polls || (!igx && nc != gx_sum)) {
            char m[200];
            snprintf(m, sizeof m, "DIVERGED: checkpoint field %llu/%u, polls %llu/%llu, GX output %s",
                     (unsigned long long)na, g_vi_fields, (unsigned long long)nb, (unsigned long long)g_polls,
                     nc == gx_sum ? "same" : "DIFFERENT");
            stop(1, m);
        }
        if (g_vi_fields % 600 == 0) fprintf(stderr, "[replay] field %u matches the recording\n", g_vi_fields);
        read_next();
    }
}
