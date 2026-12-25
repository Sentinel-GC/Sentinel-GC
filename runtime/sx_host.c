












#include "ppc.h"
#include "sobj.h"
#include "sx_host.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define NS 160
#define NB 32


enum { W_MIXCTL = 6, W_RUNNING = 7, W_STREAM = 8, W_VOL_ML = 9, W_VOL_MR = 11, W_VOL_AL = 13, W_VOL_AR = 15, W_VOL_BL = 17,
       W_VOL_BR = 19, W_VOL_MS = 23, W_ENV = 50, W_LOOPING = 55, W_FORMAT = 56, W_LOOP = 57, W_END = 59, W_CUR = 61,
       W_RATIO = 83, W_LOOP_COUNT = 97 };
enum { ON_ML = 1, ON_MR = 2, ON_MS = 4 };

static inline u32 ram(u32 a) { return 0x80000000u | (a & 0x01FFFFFFu); }
static inline s32 clamp16(s64 v) { return v < -32768 ? -32768 : v > 32767 ? 32767 : (s32)v; }
static inline u32 w32at(const u16 *w, int k) { return (u32)w[k] << 16 | w[k + 1]; }
static inline u32 g16(u32 addr, int word) { return rd16(ram(addr + 2u * (u32)word)) & 0xFFFF; }
static inline u32 g32(u32 addr, int word) { return g16(addr, word) << 16 | g16(addr, word + 1); }

static u32 prog_hash; static int prog_old;
void sxh_program(u32 hash, int old_layout) { prog_hash = hash; prog_old = old_layout; }






static int hq = -1;
static s32 hq_tab[6][128][4];
static const double hq_cut[6] = {0.5, 0.75, 1.0, 0.375, 0.25, 0.1875};
static void hq_make(void) {
    static int made; if (made) return; made = 1;
    for (int c = 0; c < 6; c++)
        for (int ph = 0; ph < 128; ph++) {
            double f = ph / 128.0, w[4], sum = 0, fc = hq_cut[c];
            for (int k = 0; k < 4; k++) {
                double d = (k - 1) - f, ad = fabs(d);
                if (fc >= 1.0) {
                    w[k] = ad < 1 ? 1.5 * ad * ad * ad - 2.5 * ad * ad + 1 : ad < 2 ? -0.5 * ad * ad * ad + 2.5 * ad * ad - 4 * ad + 2 : 0;
                } else {
                    double x = 3.14159265358979 * fc * d, sinc = d == 0 ? 1.0 : sin(x) / x;
                    double win = ad >= 2 ? 0 : 0.42 + 0.5 * cos(3.14159265358979 * d / 2) + 0.08 * cos(2 * 3.14159265358979 * d / 2);
                    w[k] = fc * sinc * win;
                }
                sum += w[k];
            }
            for (int k = 0; k < 4; k++) hq_tab[c][ph][k] = (s32)lround(w[k] / sum * 16384.0);
        }
}
int sxh_hq_on(void) {
    if (hq < 0) { const char *e = getenv("AX_HQ"); hq = e && atoi(e) > 0; if (hq) hq_make(); }
    return hq;
}
void sxh_set_hq(int on) { if (on) hq_make(); hq = on ? 1 : 0; }
static const s32 (*hq_pick(u32 coef_select, u32 ratio))[4] {
    if (!sxh_hq_on()) return NULL;
    int c = coef_select <= 2 ? (int)coef_select : 2;
    if (ratio > 0x10000) {
        double r = ratio / 65536.0, want = hq_cut[c] / r; int best = c;
        for (int i = 0; i < 6; i++) if (hq_cut[i] <= want + 1e-9 && (hq_cut[best] > want + 1e-9 || hq_cut[i] > hq_cut[best])) best = i;
        c = best;
    }
    return hq_tab[c];
}

int sxh_hq_block(u32 coef_select, u32 ratio, u16 *frac, s32 hist[4], s32 *out, int n, s32 (*next)(void *), void *voice) {
    const s32 (*rows)[4] = hq_pick(coef_select, ratio);
    if (!rows) return 0;
    u64 clock = *frac;
    for (int i = 0; i < n; i++) {
        clock += ratio;
        for (u64 owed = clock >> 16; owed; owed--) {
            memmove(hist, hist + 1, 3 * sizeof hist[0]);
            hist[3] = next(voice);
        }
        clock &= 0xFFFF;
        const s32 *row = rows[clock >> 9];
        s64 sum = 8192;
        for (int k = 0; k < 4; k++) sum += (s64)row[k] * hist[k];
        sum >>= 14;
        out[i] = sum > 32767 ? 32767 : sum < -32768 ? -32768 : (s32)sum;
    }
    *frac = (u16)clock;
    return 1;
}





int smix_active(void); int smix_delta_q12(int cls);
void smix_frame(const s16 *l, const s16 *r, const s32 *dl, const s32 *dr, const s32 *ul, const s32 *ur, const s32 *px, int n);
int smix_get(int cls); int smix_up_q12(int cls); int smix_spatial(void); int smix_objects(void); int smix_obj_lift(void);
int smix_spatial_wide(void); int smix_room_gains(int *gl, int *gr); void smix_reset(void);
static int d_l[NS], d_r[NS], d_s[NS], d_on;
static int u_l[NS], u_r[NS];
static int d_s_prev[NS]; static u32 d_s_prev_addr;
static int p_x[SX_ALL * NS], sp_on;
static int so_on; static u32 so_pb[SOBJ_N]; static int so_idle[SOBJ_N];
static unsigned long long so_frames, so_voice_frames, so_bed_frames; static int so_most;
#define SO_FREE 8
static int sobj_slot(u32 pb) {
    int free_k = -1;
    for (int k = 0; k < SOBJ_N; k++) { if (so_pb[k] == pb) { so_idle[k] = 0; return k; } if (!so_pb[k] && free_k < 0) free_k = k; }
    if (free_k >= 0) { so_pb[free_k] = pb; so_idle[free_k] = 0; }
    return free_k;
}
static void sobj_age(void) {
    int busy = 0;
    for (int k = 0; k < SOBJ_N; k++) if (so_pb[k]) { if (++so_idle[k] > SO_FREE) so_pb[k] = 0; else busy++; }
    if (busy > so_most) so_most = busy;
    if (busy) so_frames++;
}
static int rm_on, rm_q12, rm_gl[12], rm_gr[12], rm_ok[2], rm_n[2];
static double rm_fr[2], rm_er[2], rm_eo[2]; static unsigned long long rm_moved[2], rm_frames;
static u32 up_last;
static int up_d_l[NS], up_d_r[NS], up_d_s[NS], up_u_l[NS], up_u_r[NS]; static u32 up_addr;
static const int sp_ang[7] = {-150, -90, -30, 0, 30, 90, 150}, sp_ch[7] = {4, 6, 0, 2, 1, 7, 5};
#define SP_D2R 0.017453293f


int sxh_azimuth(int vl, int vr, int vs, int wide) {
    float f = (float)(vl + vr), p = f > 0 ? (float)(vr - vl) / f : 0, af = p * (wide ? 60.f : 30.f) * SP_D2R;
    float x = f * sinf(af), y = f * cosf(af) - (float)vs * 1.4142136f;
    if (x == 0 && y == 0) return 0;
    return (int)lrintf(atan2f(x, y) / SP_D2R);
}


void sxh_gains(int az, int hq12, int *g) {
    for (int c = 0; c < 12; c++) g[c] = 0;
    int a = az < -150 ? az + 360 : az, k;
    for (k = 0; k < 6 && !(a >= sp_ang[k] && a <= sp_ang[k + 1]); k++) ;
    int a1, a2, c1, c2;
    if (k < 6) { a1 = sp_ang[k]; a2 = sp_ang[k + 1]; c1 = sp_ch[k]; c2 = sp_ch[k + 1]; }
    else { a1 = 150; a2 = 210; c1 = 5; c2 = 4; }
    float t = (float)(a - a1) / (float)(a2 - a1);
    float h = hq12 < 0 ? 0 : hq12 > 4096 ? 1 : hq12 / 4096.f, ge = 32768.f * sqrtf(1 - h), gh = 32768.f * sqrtf(h);
    g[c1] += (int)lrintf(ge * cosf(t * 1.5707963f)); g[c2] += (int)lrintf(ge * sinf(t * 1.5707963f));
    if (gh > 0) {
        float r = 0.5f + 0.5f * sinf(az * SP_D2R), f = 0.5f + 0.5f * cosf(az * SP_D2R);
        float w[4] = {f * (1 - r), f * r, (1 - f) * (1 - r), (1 - f) * r};
        for (int c = 0; c < 4; c++) g[8 + c] = (int)lrintf(gh * sqrtf(w[c]));
    }
}








#define NPAIR 16
static u32 pair_addr[NPAIR]; static int pair_n;
static int hard_side(u32 l, u32 r) {
    if (l > 0x800 && r * 16 < l) return 1;
    if (r > 0x800 && l * 16 < r) return 2;
    return 0;
}
static void pair_scan(u32 addr) {
    struct { u32 a, ratio, vol, len, rel; u16 fmt; int side, used; } c[64]; int n = 0, guard = 0;
    pair_n = 0;
    while (addr && guard++ < 512 && n < 64) {
        u32 l = g16(addr, W_VOL_ML), r = g16(addr, W_VOL_MR);
        int side = g16(addr, W_RUNNING) == 1 && g16(addr, W_LOOPING) ? hard_side(l, r) : 0;
        if (side) { c[n].a = addr; c[n].ratio = g32(addr, W_RATIO); c[n].fmt = (u16)g16(addr, W_FORMAT); c[n].side = side; c[n].used = 0;
                    u32 lo = g32(addr, W_LOOP) & 0x3FFFFFFFu;
                    c[n].len = (g32(addr, W_END) & 0x3FFFFFFFu) - lo;
                    c[n].rel = (g32(addr, W_CUR) & 0x3FFFFFFFu) - lo;
                    c[n].vol = (side == 1 ? l : r) * g16(addr, W_ENV) >> 15; n++; }
        addr = g32(addr, 0);
    }
    for (int i = 0; i < n; i++) for (int j = i + 1; j < n && !c[i].used; j++) {
        if (c[j].used || c[i].side == c[j].side || c[i].ratio != c[j].ratio || c[i].fmt != c[j].fmt || c[i].len != c[j].len) continue;
        u32 d = c[i].rel > c[j].rel ? c[i].rel - c[j].rel : c[j].rel - c[i].rel;
        if (d > 32) continue;
        u32 a = c[i].vol, b = c[j].vol;
        if (a * 4 < b * 3 || b * 4 < a * 3) continue;
        if (pair_n + 2 <= NPAIR) { pair_addr[pair_n++] = c[i].a; pair_addr[pair_n++] = c[j].a; c[i].used = c[j].used = 1; }
    }
}





extern const s32 g_musyx_sv_r13 __attribute__((weak));
extern const u32 g_musyx_sv_size __attribute__((weak)), g_musyx_fx_off __attribute__((weak));
extern Ctx *g_ctx __attribute__((weak));
static int mx_state;
static u32 mx_pb0, mx_pbs, mx_tab, mx_tabs, mx_n, mx_tries, mx_next;
static unsigned long long mx_music, mx_fx;
static u32 pb_seen[16]; static int pb_seen_n;
static u32 mx_gcd(u32 a, u32 b) { while (b) { u32 t = a % b; a = b; b = t; } return a; }
void sxh_musyx_test_reset(void) { mx_state = 0; mx_tries = 0; mx_next = 0; }
static void musyx_find(const u32 *pbs, int n) {
    if (n < 2) return;
    u32 lo = pbs[0], s = 0;
    for (int i = 1; i < n; i++) { if (pbs[i] < lo) lo = pbs[i]; }
    for (int i = 0; i < n; i++) if (pbs[i] != lo) s = mx_gcd(s, pbs[i] > lo ? pbs[i] - lo : lo - pbs[i]);
    if (s < 0xC0 || s > 0x400 || (s & 31)) return;
    for (u32 a = 0x80000000u; a < 0x81800000u; a += 4) {
        if (rd32(a) != lo) continue;
        for (u32 t = 8; t <= 0x400; t += 4) {
            if (rd32(a + t) != lo + s || rd32(a + 2 * t) != lo + 2 * s) continue;
            u32 x = a;
            while (x >= 0x80000000u + t && rd32(x - t) == rd32(x) - s) x -= t;
            u32 k = 0; while (k < 256 && rd32(x + k * t) == rd32(x) + k * s) k++;
            if (k < 4) continue;
            mx_tab = x; mx_tabs = t; mx_pb0 = rd32(x); mx_pbs = s; mx_n = k; mx_state = 1;
            fprintf(stderr, "[musyx] music voices found: %u voices, PBs %08x + n*%x (table %08x step %x)\n", k, mx_pb0, s, x, t);
            return;
        }
    }
}
static int musyx_class(u32 addr) {
    if (!&g_musyx_fx_off || mx_state < 0 || !&g_ctx || !g_ctx) return -1;
    if (mx_state == 0) {
        u32 pbs[16]; int n = 0;
        for (int i = 0; i < pb_seen_n && n < 16; i++) pbs[n++] = pb_seen[i];
        if (++mx_next < 200) return -1;
        mx_next = 0;
        musyx_find(pbs, n);
        if (mx_state == 0 && ++mx_tries >= 30) { mx_state = -1; fprintf(stderr, "[musyx] voice table not found - music follows Effects as before\n"); }
        if (mx_state != 1) return -1;
    }
    if (addr < mx_pb0 || (addr - mx_pb0) % mx_pbs) return -1;
    u32 v = (addr - mx_pb0) / mx_pbs;
    if (v >= mx_n || rd32(mx_tab + v * mx_tabs) != addr) return -1;
    u32 sv = rd32(g_ctx->r[13] + (u32)g_musyx_sv_r13);
    if (sv < 0x80000000u || sv >= 0x81800000u) return -1;
    int fx = rd8(sv + v * g_musyx_sv_size + g_musyx_fx_off);
    if (fx > 1) {
        static int bad; if (++bad > 50) { mx_state = -1; fprintf(stderr, "[musyx] voice flags look wrong - music follows Effects as before\n"); }
        return -1;
    }
    if (fx) mx_fx++; else mx_music++;
    return fx ? 2 : 0;
}
static int voice_class(u32 addr, const u16 *w) {
    for (int i = 0; i < pair_n; i++) if (pair_addr[i] == addr) return 0;
    if (!w[W_STREAM]) { int m = musyx_class(addr); return m >= 0 ? m : 2; }
    u32 l = w[W_VOL_ML], r = w[W_VOL_MR];
    if (l * 4 < r || r * 4 < l) return 0;
    return 1;
}




static int vprobe = -1;
static double rev_e[2], out_e; static unsigned long long rev_frames;
static struct VProbe { u32 start; u16 stream, loop, fmt, mc; u32 ms, left, right, mid, silent; int cls; double mainv, auxv, surrv; u32 sms, dpl2ms; } vp[512];
static unsigned long long vprobe_cmd[0x20];
static void vprobe_dump(void) {
    static int done; if (done++) return;
    u32 tot[3] = {0, 0, 0}; int n = 0;
    for (int i = 0; i < 512; i++) if (vp[i].ms) { n++; tot[vp[i].cls] += vp[i].ms; }
    fprintf(stderr, "[voiceprobe] AX %d sounds; ms by slider: music %u, voices %u, effects %u; program %08x old voice layout %d; commands 07: %llu, 11: %llu, 10: %llu, 13: %llu, 12: %llu\n",
            n, tot[0], tot[1], tot[2], prog_hash, prog_old, vprobe_cmd[0x07], vprobe_cmd[0x11], vprobe_cmd[0x10], vprobe_cmd[0x13], vprobe_cmd[0x12]);
    { char all[400] = ""; int o = 0;
      for (int c = 0; c < 0x20; c++) if (vprobe_cmd[c] && o < 360) o += snprintf(all + o, sizeof all - o, " %02x:%llu", c, vprobe_cmd[c]);
      fprintf(stderr, "[voiceprobe] all commands:%s; sliders %s, placing %s\n", all, d_on ? "on" : "off", sp_on ? "on" : "off"); }
    if (so_frames) fprintf(stderr, "[voiceprobe] objects: sounds as moving objects in %llu frames (at most %d at once); %llu voice-ms on objects, %llu in the bed (no object free)\n", so_frames, so_most, so_voice_frames, so_bed_frames);
    if (mx_music + mx_fx) fprintf(stderr, "[voiceprobe] musyx: %llu music notes / %llu effects classified by the voice flag\n", mx_music, mx_fx);
    fprintf(stderr, "[voiceprobe] room echo: reverb returns aux A %.1f %% + aux B %.1f %% of the output energy (%llu frames)\n",
            out_e > 0 ? 100.0 * rev_e[0] / out_e : 0.0, out_e > 0 ? 100.0 * rev_e[1] / out_e : 0.0, rev_frames);
    if (rm_frames) fprintf(stderr, "[voiceprobe] room echo moved: aux A on %.1f %% of frames, aux B on %.1f %% (%llu frames with room echo on)\n",
                           100.0 * rm_moved[0] / rm_frames, 100.0 * rm_moved[1] / rm_frames, rm_frames);
    for (int k = 0; k < 60; k++) {
        int b = -1;
        for (int i = 0; i < 512; i++) if (vp[i].ms && (k < 40 || vp[i].stream) && (b < 0 || vp[i].ms > vp[b].ms)) b = i;
        if (b < 0) break;
        struct VProbe *v = &vp[b];
        fprintf(stderr, "[voiceprobe] start=%08x stream=%u loop=%u fmt=%02x mc=%04x ms=%u left=%u right=%u mid=%u silent=%u main=%.0f aux=%.0f surr=%.0f sms=%u dpl2=%u -> %s\n",
                v->start, v->stream, v->loop, v->fmt, v->mc, v->ms, v->left, v->right, v->mid, v->silent, v->mainv / v->ms, v->auxv / v->ms,
                v->sms ? v->surrv / v->sms : 0.0, v->sms, v->dpl2ms,
                v->cls == 0 ? "music" : v->cls == 1 ? "voices" : "effects");
        v->ms = 0;
    }
}
void sxh_probe_dump(void) { if (vprobe > 0) vprobe_dump(); }
static void vprobe_note(const u16 *w, u32 on, int cls) {
    u32 st = w32at(w, W_LOOP) ^ ((u32)w[W_STREAM] << 31);
    u32 h = (st * 2654435761u) >> 23;
    for (int k = 0; k < 512; k++, h = (h + 1) & 511) {
        struct VProbe *v = &vp[h];
        if (v->ms && v->start != st) continue;
        if (!v->ms) { v->start = st; v->stream = w[W_STREAM]; v->loop = w[W_LOOPING]; v->fmt = w[W_FORMAT]; v->mc = w[W_MIXCTL]; }
        v->ms++; v->cls = cls;
        u32 l = w[W_VOL_ML], r = w[W_VOL_MR];
        if (!l && !r) v->silent++; else if (l * 4 < r) v->right++; else if (r * 4 < l) v->left++; else v->mid++;
        v->mainv += (double)(l + r) * w[W_ENV] / 65536.0;
        if (on & ON_MS) { v->sms++; v->surrv += (double)w[W_VOL_MS] * w[W_ENV] / 65536.0; }
        if (prog_old && (w[W_MIXCTL] & 0x10)) v->dpl2ms++;
        v->auxv += (double)(w[W_VOL_AL] + w[W_VOL_AR] + w[W_VOL_BL] + w[W_VOL_BR]) * w[W_ENV] / 65536.0;
        return;
    }
}






static FILE *sl_f; static int sl_on = -1;
static struct { u32 addr; u16 running; } sl_tab[512];
static int sl_enabled(void) {
    if (sl_on < 0) { const char *e = getenv("SOUND_LOG"); sl_on = 0;
        if (e && *e && (sl_f = fopen(e, "w"))) { sl_on = 1;
            fprintf(sl_f, "# sentinel sound log 1: field\tvoice\tsample\tfmt\tloop\tstream\tratio\tqueued_ms\tunderruns\n"); } }
    return sl_on;
}
void snd_log_voice(u32 a, unsigned running, u32 cur, unsigned fmt, unsigned loop, unsigned stream, u32 ratio) {
    if (!sl_enabled()) return;
    int k = (a >> 4) & 511;
    int was = sl_tab[k].addr == a ? sl_tab[k].running : 0;
    sl_tab[k].addr = a; sl_tab[k].running = (u16)running;
    if (!running || was) return;
    extern unsigned g_vi_fields __attribute__((weak)); extern unsigned long long g_audio_underruns __attribute__((weak));
    int hostaudio_queued_ms(void) __attribute__((weak));
    fprintf(sl_f, "%u\t%08x\t%08x\t%02x\t%u\t%u\t%08x\t%d\t%llu\n", &g_vi_fields ? g_vi_fields : 0u, a, cur, fmt, loop,
            stream, ratio, hostaudio_queued_ms ? hostaudio_queued_ms() : -1, &g_audio_underruns ? g_audio_underruns : 0ull);
    static unsigned n; if (++n % 64 == 0) fflush(sl_f);
}
void snd_log_close(void) { if (sl_f) { fflush(sl_f); fclose(sl_f); sl_f = NULL; sl_on = 0; } }


static int ax_trace = -1;
static struct { u32 addr; u16 running; } trace_tab[256];
void sxh_trace(u32 a, const u16 *w, const char *when) {
    if (when[0] == 'o' && sl_on > 0) snd_log_voice(a, w[W_RUNNING], w32at(w, W_CUR), w[W_FORMAT], w[W_LOOPING], w[W_STREAM], w32at(w, W_RATIO));
    if (ax_trace < 0) ax_trace = getenv("AX_TRACE") != NULL;
    if (!ax_trace) return;
    int k = (a >> 4) & 255;
    if (trace_tab[k].addr == a && trace_tab[k].running == w[W_RUNNING]) return;
    trace_tab[k].addr = a; trace_tab[k].running = w[W_RUNNING];
    fprintf(stderr, "[ax] voice %08x %s run=%u fmt=%02x stream=%u loop=%u start=%08x end=%08x cur=%08x ratio=%08x vol=%04x mc=%04x lc=%u\n",
            a, when, w[W_RUNNING], w[W_FORMAT], w[W_STREAM], w[W_LOOPING], w32at(w, W_LOOP), w32at(w, W_END), w32at(w, W_CUR),
            w32at(w, W_RATIO), w[W_ENV], w[W_MIXCTL], w[W_LOOP_COUNT]);
}


int g_sxh_any;

void sxh_list_begin(void) {
    int was = d_on; d_on = smix_active(); sp_on = d_on && smix_spatial();
    { int so = sp_on && smix_objects(); if (!so && so_on) memset(so_pb, 0, sizeof so_pb); so_on = so; }
    { int rm = d_on ? smix_room_gains(rm_gl, rm_gr) : 0;
      if (rm && !rm_on) { rm_n[0] = rm_n[1] = 0; rm_ok[0] = rm_ok[1] = 0; rm_fr[0] = rm_fr[1] = 0; }
      rm_on = rm != 0; rm_q12 = rm; }
    if (d_on && !was) { memset(d_l, 0, sizeof d_l); memset(d_r, 0, sizeof d_r); memset(d_s, 0, sizeof d_s);
                        memset(u_l, 0, sizeof u_l); memset(u_r, 0, sizeof u_r); }
    if (!d_on) d_s_prev_addr = 0;
    if (vprobe < 0) { vprobe = getenv("VOICE_PROBE") != NULL; if (vprobe) atexit(vprobe_dump); }
    if (ax_trace < 0) ax_trace = getenv("AX_TRACE") != NULL;
    g_sxh_any = d_on || vprobe > 0 || ax_trace || sl_enabled();
}
void sxh_command(u32 cmd) { if (vprobe > 0 && cmd < 0x20) vprobe_cmd[cmd]++; }

void sxh_frame_start(void) {
    if (d_on) { memset(d_l, 0, sizeof d_l); memset(d_r, 0, sizeof d_r); memset(d_s, 0, sizeof d_s); memset(u_l, 0, sizeof u_l); memset(u_r, 0, sizeof u_r); }
    if (sp_on || rm_on) memset(p_x, 0, sizeof p_x);
    if (so_on) sobj_age();
    up_last = 0;
}

void sxh_voices_begin(u32 head) {
    pb_seen_n = 0;
    if (!(d_on || vprobe > 0)) return;
    if (mx_state == 0 && &g_musyx_fx_off)
        for (u32 q = head; q && pb_seen_n < 16; ) { pb_seen[pb_seen_n++] = q; q = g32(q, 0); if (pb_seen_n > 1 && q == pb_seen[0]) break; }
    pair_scan(head);
}


void sxh_block_begin(SxhBlock *b, u32 addr, const u16 *w, u32 on, int at) {
    memset(b, 0, sizeof *b);
    b->addr = addr; b->at = at;
    int cls = (d_on || vprobe > 0) ? voice_class(addr, w) : 0;
    if (vprobe > 0) vprobe_note(w, on, cls);
    if (!d_on) return;
    b->live = 1;
    int dq = smix_delta_q12(cls), uq = smix_up_q12(cls);
    int dqs = (smix_get(cls) * 4096) / 100 - 4096;

    b->place = sp_on && cls != 0 && !(prog_old && (w[W_MIXCTL] & 0x10));
    b->pqe = dq + 4096; b->pqu = uq;
    if (b->place) {
        b->pv0[0] = (on & ON_ML) ? w[W_VOL_ML] : 0;
        b->pv0[1] = (on & ON_MR) ? w[W_VOL_MR] : 0;
        b->pv0[2] = (on & ON_MS) ? w[W_VOL_MS] : 0;
        dq = -4096; uq = 0; dqs = -4096;
    }
    b->sd[0] = dq ? d_l + at : NULL; b->sd[1] = dq ? d_r + at : NULL; b->sd[2] = dqs ? d_s + at : NULL;
    b->dq[0] = b->dq[1] = dq; b->dq[2] = dqs;
    b->su[0] = uq ? u_l + at : NULL; b->su[1] = uq ? u_r + at : NULL; b->su[2] = NULL;
    b->uq = uq;
}

void sxh_block_end(SxhBlock *b, const s32 *smp, const u16 *w, u32 on) {
    if (!b->live || !b->place) return;
    int *pv0 = b->pv0, pqe = b->pqe, pqu = b->pqu, o = b->at;
    int pv1[3] = {(on & ON_ML) ? w[W_VOL_ML] : 0, (on & ON_MR) ? w[W_VOL_MR] : 0, (on & ON_MS) ? w[W_VOL_MS] : 0};
    if ((pv0[0] | pv0[1] | pv0[2]) && so_on) {
        int k = sobj_slot(b->addr);
        if (k >= 0) {
            float a0 = sqrtf((float)pv0[0] * pv0[0] + (float)pv0[1] * pv0[1] + (float)pv0[2] * pv0[2]),
                  a1 = sqrtf((float)pv1[0] * pv1[0] + (float)pv1[1] * pv1[1] + (float)pv1[2] * pv1[2]);
            float lev = (pqe + pqu) / 4096.f / 32768.f;
            int az = sxh_azimuth(pv0[0], pv0[1], pv0[2], smix_spatial_wide());
            int el = smix_obj_lift() && pqe + pqu > 0 ? sobj_el_for_share((pqu * 4096) / (pqe + pqu)) : 0;
            int *q = p_x + (SX_BED + k) * NS + o, *pos = p_x + (SX_BED + SOBJ_N + k) * NS + o;
            for (int i = 0; i < NB; i++) { float amp = a0 + (a1 - a0) * i / 32.f;
                q[i] += (int)((float)(s16)smp[i] * amp * lev); pos[i] = sobj_pos(az, el); }
            so_voice_frames++;
            pv0[0] = pv0[1] = pv0[2] = 0;
        } else so_bed_frames++;
    }
    if (pv0[0] | pv0[1] | pv0[2]) {
        float a0 = sqrtf((float)pv0[0] * pv0[0] + (float)pv0[1] * pv0[1] + (float)pv0[2] * pv0[2]),
              a1 = sqrtf((float)pv1[0] * pv1[0] + (float)pv1[1] * pv1[1] + (float)pv1[2] * pv1[2]);
        int tot = pqe + pqu, g[12];
        sxh_gains(sxh_azimuth(pv0[0], pv0[1], pv0[2], smix_spatial_wide()), tot > 0 ? (pqu * 4096) / tot : 0, g);
        float lev = tot / 4096.f / 32768.f / 32768.f;
        for (int c = 0; c < 12; c++) {
            if (!g[c]) continue;
            int *q = p_x + c * NS + o;
            for (int i = 0; i < NB; i++) { float amp = a0 + (a1 - a0) * i / 32.f;
                q[i] += (int)((float)(s16)smp[i] * amp * (float)g[c] * lev); }
        }
    }
}





#define RM_MAX_PCT 40
#define RM_WARM 8
static void room_move(int id, int side, const int *t) {
    if (!rm_on) return;
    for (int i = 0; i < NS; i++) rm_fr[id] += (double)t[i] * t[i];
    if (!rm_ok[id]) return;
    int *d = side ? d_r : d_l; const int *g = side ? rm_gr : rm_gl;
    for (int i = 0; i < NS; i++) {
        int m = (int)(((s64)t[i] * rm_q12) >> 12);
        if (!m) continue;
        d[i] -= m;
        for (int c = 4; c < 12; c++) if (g[c]) p_x[c * NS + i] += (int)(((s64)m * g[c]) >> 15);
    }
}
static void room_frame(double out) {
    for (int id = 0; id < 2; id++) {
        if (rm_n[id] == 0) { rm_er[id] = rm_fr[id]; rm_eo[id] = out; } else { rm_er[id] += (rm_fr[id] - rm_er[id]) / 64; rm_eo[id] += (out - rm_eo[id]) / 64; }
        if (rm_n[id] < RM_WARM) rm_n[id]++;
        rm_ok[id] = rm_n[id] >= RM_WARM && rm_er[id] * 100 < rm_eo[id] * RM_MAX_PCT;
        rm_moved[id] += rm_ok[id] && rm_fr[id] > 0; rm_fr[id] = 0;
    }
    rm_frames++;
}

void sxh_return(int id, int side, u32 addr) {
    if (!(vprobe > 0 || rm_on)) return;
    int t[NS];
    for (int i = 0; i < NS; i++) t[i] = (s32)rd32(ram(addr + 4u * (u32)i));
    if (vprobe > 0) for (int i = 0; i < NS; i++) rev_e[id] += (double)t[i] * t[i];
    room_move(id, side, t);
}

void sxh_aux_exchange(int id, u32 rd_addr) {
    int own = up_last && rd_addr == up_last;
    if (!own) { sxh_return(id, 0, rd_addr); sxh_return(id, 1, rd_addr + NS * 4); }
    if (d_on && up_addr && rd_addr == up_addr)
        for (int i = 0; i < NS; i++) { d_l[i] += up_d_l[i]; d_r[i] += up_d_r[i]; d_s[i] += up_d_s[i]; u_l[i] += up_u_l[i]; u_r[i] += up_u_r[i]; }
}



void sxh_main_stored(u32 addr) {
    up_addr = 0; up_last = addr;
    if (d_on) { up_addr = addr; memcpy(up_d_l, d_l, sizeof up_d_l); memcpy(up_d_r, d_r, sizeof up_d_r); memcpy(up_d_s, d_s, sizeof up_d_s);
                memcpy(up_u_l, u_l, sizeof up_u_l); memcpy(up_u_r, u_r, sizeof up_u_r); }
}


void sxh_main_replaced(u32 addr, int opposite) {
    if (!d_on) return;
    int carry = addr == d_s_prev_addr;
    for (int i = 0; i < NS; i++) {
        int v = carry ? d_s_prev[i] : 0;
        d_l[i] = opposite ? -v : v; d_r[i] = v; d_s[i] = 0; u_l[i] = u_r[i] = 0;
    }
}

void sxh_compressor(u32 gains) {
    if (!(d_on || sp_on || rm_on)) return;
    for (int i = 0; i < NS; i++) {
        s64 c = rd16(ram(gains + 2u * (u32)i)) & 0xFFFF;
        if (d_on) { d_l[i] = (int)((d_l[i] * c) >> 15); d_r[i] = (int)((d_r[i] * c) >> 15);
                    u_l[i] = (int)((u_l[i] * c) >> 15); u_r[i] = (int)((u_r[i] * c) >> 15); }
        if (sp_on || rm_on) for (int ch = 0; ch < SX_BED + SOBJ_N; ch++) p_x[ch * NS + i] = (int)((p_x[ch * NS + i] * c) >> 15);
    }
}

void sxh_output(const s32 *ml, const s32 *mr, u32 surround_addr) {
    if (vprobe > 0) { for (int i = 0; i < NS; i++) out_e += (double)ml[i] * ml[i] + (double)mr[i] * mr[i]; rev_frames++; }
    if (rm_on) { double e = 0; for (int i = 0; i < NS; i++) e += (double)ml[i] * ml[i] + (double)mr[i] * mr[i]; room_frame(e); }
    if (!d_on) return;
    s16 hl[NS], hr[NS];
    for (int i = 0; i < NS; i++) { hl[i] = (s16)clamp16(ml[i]); hr[i] = (s16)clamp16(mr[i]); }
    smix_frame(hl, hr, d_l, d_r, u_l, u_r, sp_on || rm_on ? p_x : NULL, NS);
    memcpy(d_s_prev, d_s, sizeof d_s); d_s_prev_addr = surround_addr;
}
void sxh_state_loaded(void) { d_s_prev_addr = 0; smix_reset(); }
