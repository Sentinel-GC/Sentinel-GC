

















#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "sobj.h"
typedef int16_t s16; typedef int32_t s32; typedef uint32_t u32;

enum { SMIX_MUSIC, SMIX_VOICE, SMIX_SFX, SMIX_N };
static const char *const env_names[SMIX_N] = {"MUSIC_VOL", "VOICE_VOL", "SFX_VOL"};
static const char *const up_names[SMIX_N] = {"MUSIC_UP", "VOICE_UP", "SFX_UP"};
static int pct[SMIX_N] = {-1, -1, -1}, upct[SMIX_N] = {-1, -1, -1};

static int clamp_pct(int v) { return v < 0 ? 0 : v > 150 ? 150 : v; }
static void load(void) {
    for (int c = 0; c < SMIX_N; c++) if (pct[c] < 0) {
        const char *e = getenv(env_names[c]);
        char *end = NULL; long v = e && e[0] ? strtol(e, &end, 10) : 100;
        pct[c] = e && e[0] && end && end != e && !*end ? clamp_pct((int)v) : 100;
    }
    for (int c = 0; c < SMIX_N; c++) if (upct[c] < 0) {
        const char *e = getenv(up_names[c]);
        char *end = NULL; long v = e && e[0] ? strtol(e, &end, 10) : 0;
        upct[c] = e && e[0] && end && end != e && !*end ? (v < 0 ? 0 : v > 100 ? 100 : (int)v) : 0;
    }
}
int smix_up_get(int cls) { load(); return cls >= 0 && cls < SMIX_N ? upct[cls] : 0; }
void smix_up_set(int cls, int p) { load(); if (cls >= 0 && cls < SMIX_N) upct[cls] = p < 0 ? 0 : p > 100 ? 100 : p; }
int smix_up_any(void) { load(); return upct[0] || upct[1] || upct[2]; }





static int spatial_on = -1, spatial_wide = -1;
int dpl2_mode(void); int sdsp_headphones(void);
int smix_spatial_set(int on) { spatial_on = on ? 1 : 0; return spatial_on; }
int smix_spatial_wide(void) { if (spatial_wide < 0) { const char *e = getenv("SPATIAL_WIDE"); spatial_wide = e && e[0] == '1'; } return spatial_wide; }
int smix_spatial_get(void) { if (spatial_on < 0) { const char *e = getenv("SPATIAL"); spatial_on = e && e[0] == '1'; } return spatial_on; }
int smix_spatial(void) {
    if (!smix_spatial_get()) return 0;
    int m = dpl2_mode();
    return (m == 6 || m == 8 || m == 12) && !sdsp_headphones();
}




volatile int g_sobj_ok;


int smix_obj_lift(void) { static int lift = -1; if (lift < 0) { const char *e = getenv("OBJECTS_LIFT"); lift = !(e && e[0] == '0'); } return lift; }
int smix_objects(void) {
    static int force = -1, off = -1;
    if (force < 0) { const char *e = getenv("SOBJ_FORCE"); force = e && e[0] == '1'; }
    if (off < 0) { const char *e = getenv("OBJECTS"); off = e && e[0] == '0'; }
    return !off && (g_sobj_ok || force);
}





static int room_pct = -1, room_db = -99;
static int env_int(const char *n, int def, int lo, int hi) {
    const char *e = getenv(n); char *end = NULL; long v = e && e[0] ? strtol(e, &end, 10) : def;
    if (!(e && e[0] && end && end != e && !*end)) return def;
    return v < lo ? lo : v > hi ? hi : (int)v;
}
int smix_room_get(void) { if (room_pct < 0) room_pct = env_int("ROOM_ECHO", 0, 0, 100); return room_pct; }
void smix_room_set(int p) { room_pct = p < 0 ? 0 : p > 100 ? 100 : p; }
int smix_roomdb_get(void) { if (room_db == -99) room_db = env_int("ROOM_ECHO_DB", 0, -6, 6); return room_db; }
void smix_roomdb_set(int d) { room_db = d < -6 ? -6 : d > 6 ? 6 : d; }
int smix_room(void) {
    if (!smix_room_get()) return 0;
    int m = dpl2_mode();
    return (m == 6 || m == 8 || m == 12) && !sdsp_headphones();
}

int smix_room_gains(int *gl, int *gr) {
    static const int dbq15[13] = {16423, 18426, 20675, 23198, 26029, 29205, 32768, 36766, 41251, 46286, 51934, 58272, 65383};
    for (int c = 0; c < 12; c++) gl[c] = gr[c] = 0;
    if (!smix_room()) return 0;
    int m = dpl2_mode(), g = dbq15[smix_roomdb_get() + 6];


    int a = m == 12 ? 16384 : m == 8 ? 23170 : 32768, v = (int)(((long long)g * a) >> 15);
    gl[4] = gr[5] = v;
    if (m != 6) gl[6] = gr[7] = v;
    if (m == 12) { gl[8] = gl[10] = gr[9] = gr[11] = v; }
    return (smix_room_get() * 4096) / 100;
}
int smix_get(int cls) { load(); return cls >= 0 && cls < SMIX_N ? pct[cls] : 100; }
void smix_set(int cls, int p) { load(); if (cls >= 0 && cls < SMIX_N) pct[cls] = clamp_pct(p); }
#include <stdio.h>
unsigned long long g_smix_frames, g_smix_matched, g_smix_pushed;
static int reported;
static void report(void) {
    if (reported != 1) return; reported = 2;
    fprintf(stderr, "[soundmix] music %d %% voices %d %% effects %d %%: %llu frames kept, %llu of %llu played frames adjusted (%.0f %%)\n",
            pct[0], pct[1], pct[2], g_smix_frames, g_smix_matched, g_smix_pushed, g_smix_pushed ? 100.0 * g_smix_matched / g_smix_pushed : 0.0);
}
int smix_active(void) {
    load();
    int on = pct[0] != 100 || pct[1] != 100 || pct[2] != 100 || upct[0] || upct[1] || upct[2] || smix_spatial() || smix_room();
    if (on && !reported) { reported = 1; atexit(report); }
    return on;
}

int smix_delta_q12(int cls) { return (smix_get(cls) * (100 - smix_up_get(cls)) * 4096) / 10000 - 4096; }

int smix_up_q12(int cls) { return (smix_get(cls) * smix_up_get(cls) * 4096) / 10000; }


#define NREC 96

#define MAXN 160
#define NX SX_ALL

typedef struct { int n, used, up, px; u32 key; s16 l[MAXN], r[MAXN]; s32 dl[MAXN], dr[MAXN], ul[MAXN], ur[MAXN], p[NX][MAXN]; } Rec;
static Rec rec[NREC]; static int rec_next;
static u32 key4(const s16 *l, const s16 *r, int stride) {
    u32 h = 2166136261u;
    for (int i = 0; i < 4; i++) { h = (h ^ (uint16_t)l[i * stride]) * 16777619u; h = (h ^ (uint16_t)r[i * stride]) * 16777619u; }
    return h;
}


void smix_frame(const s16 *l, const s16 *r, const s32 *dl, const s32 *dr, const s32 *ul, const s32 *ur, const s32 *px, int n) {
    if (n < 8 || n > MAXN) return;
    int any = 0, anyup = 0, anyp = 0;
    for (int i = 0; i < n && !any; i++) any = dl[i] || dr[i];
    for (int i = 0; ul && ur && i < n && !anyup; i++) anyup = ul[i] || ur[i];
    for (int i = 0; px && i < NX * n && !anyp; i++) anyp = px[i] != 0;
    any |= anyup | anyp;
    if (!any) return;
    int varies = 0;
    for (int i = 1; i < n && !varies; i++) varies = l[i] != l[0] || r[i] != r[0];
    if (!varies) return;
    Rec *x = &rec[rec_next]; rec_next = (rec_next + 1) % NREC;
    x->n = n; x->used = 0;
    memcpy(x->l, l, n * sizeof *l); memcpy(x->r, r, n * sizeof *r);
    memcpy(x->dl, dl, n * sizeof *dl); memcpy(x->dr, dr, n * sizeof *dr);
    x->up = anyup; if (anyup) { memcpy(x->ul, ul, n * sizeof *ul); memcpy(x->ur, ur, n * sizeof *ur); }
    x->px = anyp; if (anyp) for (int c = 0; c < NX; c++) memcpy(x->p[c], px + c * n, n * sizeof *px);
    x->key = key4(l, r, 1);
    g_smix_frames++;
}

static inline s16 sat(s32 v) { return v > 32767 ? 32767 : v < -32768 ? -32768 : (s16)v; }




static Rec *pend; static int pend_off;
static void put(s16 *lr, s16 *xs, int at, const Rec *x, int from, int m) {
    for (int t = 0; t < m; t++) {
        lr[2 * (at + t)] = sat(lr[2 * (at + t)] + x->dl[from + t]); lr[2 * (at + t) + 1] = sat(lr[2 * (at + t) + 1] + x->dr[from + t]);
        if (!xs) {
            if (x->px) { const s32 *q[NX]; for (int c = 0; c < NX; c++) q[c] = x->p[c] + from + t;
                s32 c2 = (*q[2] * 23170) >> 15, hl = ((*q[8] + *q[10]) * 23170) >> 15, hr = ((*q[9] + *q[11]) * 23170) >> 15;
                lr[2 * (at + t)] = sat(lr[2 * (at + t)] + *q[0] + c2 + *q[4] + *q[6] + hl);
                lr[2 * (at + t) + 1] = sat(lr[2 * (at + t) + 1] + *q[1] + c2 + *q[5] + *q[7] + hr);
                for (int k = 0; k < SOBJ_N; k++) {
                    s32 v = *q[SX_BED + k], ps = *q[SX_BED + SOBJ_N + k]; if (!v || ps < 500) continue;
                    int ol = 0, orr = 0; sobj_pan(ps, v, &ol, &orr);
                    lr[2 * (at + t)] = sat(lr[2 * (at + t)] + ol); lr[2 * (at + t) + 1] = sat(lr[2 * (at + t) + 1] + orr); } }
            continue;
        }
        s16 *o = xs + NX * (at + t);
        if (x->up) {
            s32 ul = (x->ul[from + t] * 23170 + 16384) >> 15, ur = (x->ur[from + t] * 23170 + 16384) >> 15;
            o[8] = sat(o[8] + ul); o[10] = sat(o[10] + ul); o[9] = sat(o[9] + ur); o[11] = sat(o[11] + ur);
        }
        if (x->px) { for (int c = 0; c < SX_BED + SOBJ_N; c++) o[c] = sat(o[c] + x->p[c][from + t]);
                     for (int c = SX_BED + SOBJ_N; c < NX; c++) if (x->p[c][from + t]) o[c] = (s16)x->p[c][from + t]; }
    }
}
int smix_apply2(s16 *lr, s16 *xs, int frames) {
    g_smix_pushed += (unsigned long long)frames;
    int done = 0, i = 0;
    if (pend) {
        int m = pend->n - pend_off < frames ? pend->n - pend_off : frames, ok = m > 0;
        for (int t = 0; t < m && ok; t++) ok = lr[2 * t] == pend->l[pend_off + t] && lr[2 * t + 1] == pend->r[pend_off + t];
        if (ok) {
            put(lr, xs, 0, pend, pend_off, m);
            done += m; i = m;
            pend_off += m; if (pend_off < pend->n) { g_smix_matched += (unsigned long long)done; return done; }
        }
        pend = NULL;
    }
    for (; i + 4 <= frames; ) {
        u32 k = key4(lr + 2 * i, lr + 2 * i + 1, 2);
        Rec *hit = NULL;
        for (int j = 0; j < NREC && !hit; j++) {
            Rec *x = &rec[j];
            if (!x->n || x->key != k) continue;
            int m = x->n < frames - i ? x->n : frames - i, ok = m >= 16 || m == x->n;
            for (int t = 0; t < m && ok; t++) ok = lr[2 * (i + t)] == x->l[t] && lr[2 * (i + t) + 1] == x->r[t];
            if (ok) hit = x;
        }
        if (!hit) { i++; continue; }
        int m = hit->n < frames - i ? hit->n : frames - i;
        put(lr, xs, i, hit, 0, m);
        hit->used = 1; done += m; i += m;
        if (m < hit->n) { pend = hit; pend_off = m; }
    }
    g_smix_matched += (unsigned long long)done;
    return done;
}
int smix_apply(s16 *lr, int frames) { return smix_apply2(lr, NULL, frames); }
void smix_report(void) { report(); }
void smix_reset(void) { memset(rec, 0, sizeof rec); rec_next = 0; pend = NULL; }
