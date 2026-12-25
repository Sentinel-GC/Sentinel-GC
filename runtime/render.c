











#include "ppc.h"
#include "pollfast.h"
#include "prof.h"
#include <math.h>
#ifndef NO_PNG
#include <png.h>
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <pthread.h>

extern u32 g_cp[256], g_bp[256], g_xf[0x1100];
#define EFB_W 640
#define EFB_H 528
static u8 efb[EFB_H][EFB_W][4];
unsigned long long g_efb_copies;
static float zbuf[EFB_H][EFB_W];
static u8 tmem[1 << 20];
static unsigned tmem_gen = 1;



static struct { unsigned gen; u32 lo, hi; } tw_log[64];
static void tmem_wrote(u32 lo, u32 hi) {
    tmem_gen++;
    tw_log[tmem_gen & 63].gen = tmem_gen; tw_log[tmem_gen & 63].lo = lo; tw_log[tmem_gen & 63].hi = hi;
}
#define TMEM_ALL() tmem_wrote(0, (u32)sizeof tmem)

static int tmem_unchanged(unsigned since, u32 lo, u32 hi) {
    if (!since || tmem_gen - since >= 64 || hi > (u32)sizeof tmem || lo >= hi) return 0;
    for (unsigned g = since + 1; g != tmem_gen + 1; g++) {
        if (tw_log[g & 63].gen != g) return 0;
        if (tw_log[g & 63].lo < hi && lo < tw_log[g & 63].hi) return 0;
    }
    return 1;
}
static const char *dump_dir;
static int frame_no, dump_every = 1;
static int frame_no_hc(void) { return frame_no; }
static unsigned long long n_tris, n_pixels;
int g_render_enabled = 1;


static int render_all, raster_on = 1, dump_from;

static int drawlog;
static struct { u64 tested, afail, zfail, written, sum[3]; u32 tris; } dl;
static int shots_raster_wanted(int f), dump_list_n;
static void decide_raster(void) {

    int f = frame_no + 1;

    static int cap = -2; if (cap == -2) cap = getenv("CAPTURE_FRAME") ? atoi(getenv("CAPTURE_FRAME")) : -1;
    raster_on = render_all || (dump_dir && !dump_list_n && f >= dump_from && (f % dump_every == 0 || (f + 1) % dump_every == 0))
                || (cap > 0 && (f == cap || f + 1 == cap)) || shots_raster_wanted(f);
    {
        static long cf = -2; extern unsigned g_vi_fields;
        if (cf == -2) cf = getenv("CAPTURE_FIELD") && !strchr(getenv("CAPTURE_FIELD"), '+') ? atol(getenv("CAPTURE_FIELD")) : -1;
        if (cf == -1 && getenv("CAPTURE_FIELD")) {
            long pad_anchor_field(const char *name); const char *e = getenv("CAPTURE_FIELD"); char an[64];
            snprintf(an, sizeof an, "%.*s", (int)(strchr(e, '+') - e), e);
            long f = pad_anchor_field(an); if (f >= 0) cf = f + atol(strchr(e, '+') + 1);
        }
        if (cf >= 0 && g_vi_fields + 40 >= (unsigned)cf && g_vi_fields <= (unsigned)cf + 60) raster_on = 1;
    }
    static int rev = -2; if (rev == -2) rev = getenv("RASTER_EVERY") ? atoi(getenv("RASTER_EVERY")) : 0;
    if (rev > 0 && (f % rev == 0 || (f + 1) % rev == 0)) raster_on = 1;
}


static inline float f32x(u32 b) { float f; memcpy(&f, &b, 4); return f; }
static inline int clampi(int v, int lo, int hi) { return v < lo ? lo : v > hi ? hi : v; }

typedef struct {
    float pos[3], nrm[3];
    int has_nrm;
    float nbt[2][3]; int has_nbt;
    int nbt_gpu;
    float col[2][4];
    float tex[8][3];
    int pnmtx, texmtx[8];
} Vtx;

typedef struct {
    float x, y, z, w;
    float col[2][4];
    float tc[8][3];
} SVtx;


typedef struct { float c[4]; float col[2][4]; float tc[8][3]; } CVtx;





static inline u32 gx_ram_addr(u32 reg) { return 0x80000000u | ((reg << 5) & 0x01FFFFFFu); }


static float rd_comp(const u8 *p, int fmt, int shift) {
    switch (fmt) {
    case 0: return (float)p[0] / (float)(1 << shift);
    case 1: return (float)(s8)p[0] / (float)(1 << shift);
    case 2: return (float)(u16)(p[0] << 8 | p[1]) / (float)(1 << shift);
    case 3: return (float)(s16)(p[0] << 8 | p[1]) / (float)(1 << shift);
    default: return f32x((u32)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]);
    }
}
static int comp_bytes(int fmt) { return fmt <= 1 ? 1 : fmt <= 3 ? 2 : 4; }
static void rd_color(const u8 *p, int fmt, float out[4]) {
    u32 v;
    switch (fmt) {
    case 0: v = p[0] << 8 | p[1]; out[0] = ((v >> 11) & 31) * 255 / 31.f; out[1] = ((v >> 5) & 63) * 255 / 63.f;
            out[2] = (v & 31) * 255 / 31.f; out[3] = 255; break;
    case 1: case 2: out[0] = p[0]; out[1] = p[1]; out[2] = p[2]; out[3] = 255; break;
    case 3: v = p[0] << 8 | p[1]; out[0] = ((v >> 12) & 15) * 17; out[1] = ((v >> 8) & 15) * 17;
            out[2] = ((v >> 4) & 15) * 17; out[3] = (v & 15) * 17; break;
    case 4: v = p[0] << 16 | p[1] << 8 | p[2]; out[0] = ((v >> 18) & 63) * 255 / 63.f;
            out[1] = ((v >> 12) & 63) * 255 / 63.f; out[2] = ((v >> 6) & 63) * 255 / 63.f; out[3] = (v & 63) * 255 / 63.f; break;
    default: out[0] = p[0]; out[1] = p[1]; out[2] = p[2]; out[3] = p[3]; break;
    }
}
static int color_bytes(int fmt) { static const int s[8] = {2, 3, 4, 2, 3, 4, 4, 4}; return s[fmt & 7]; }


static __thread u8 idxbuf[64];
static inline __attribute__((always_inline)) const u8 *attr_ptr(int attr, int mode, const u8 **p, int direct_size) {
    if (mode == 1) { const u8 *r = *p; *p += direct_size; return r; }
    u32 idx;
    if (mode == 2) { idx = (*p)[0]; *p += 1; } else { idx = (*p)[0] << 8 | (*p)[1]; *p += 2; }
    u32 base = g_cp[0xA0 + attr] & 0x03FFFFFF, stride = g_cp[0xB0 + attr] & 0xFF;
    u32 a = 0x80000000u | (base + idx * stride);
    if ((a & 0x01FFFFFF) + (u32)direct_size <= 0x01800000u) return g_mem + (a & 0x01FFFFFF);
    for (int i = 0; i < direct_size && i < 64; i++) idxbuf[i] = (u8)rd8(a + i);
    return idxbuf;
}




typedef struct {
    u32 lo, mi_a, mi_b;
    int pm, pfmt, pn, pcb; float psc;
    int nm, nfmt, ncb, ncnt, nreps; float nsc;
    int cm[2], cfmt[2], ccb[2];
    int tm[8], tfmt[8], tn[8], tcb[8]; float tsc[8];
} VLoad;






static int nbt_swap(void) { static int s = -1; if (s < 0) { const char *e = getenv("NBT_SWAP_ROWS"); s = e && atoi(e) != 0; } return s; }
static inline int vload_nbt_gpu(const VLoad *L) {
    if (!L->nm || L->ncnt != 9 || (L->nm != 1 && L->nreps != 1)) return 0;
    for (int i = 4; i < 8; i++) if (L->tm[i]) return 0;
    return 1;
}
static void vload_init(VLoad *L, int vat) {
    u32 lo = g_cp[0x50], hi = g_cp[0x60];
    u32 A = g_cp[0x70 + vat], B = g_cp[0x80 + vat], C = g_cp[0x90 + vat];
    L->lo = lo; L->mi_a = g_cp[0x30]; L->mi_b = g_cp[0x40];
    L->pm = (lo >> 9) & 3; L->pfmt = (A >> 1) & 7; L->pn = (A & 1) ? 3 : 2; L->pcb = comp_bytes(L->pfmt);
    L->psc = 1.0f / (float)(1 << ((A >> 4) & 31));
    L->nm = (lo >> 11) & 3; L->nfmt = (A >> 10) & 7; L->ncb = comp_bytes(L->nfmt);
    int nbt = (A >> 9) & 1, idx3 = (A >> 31) & 1;
    L->nsc = 1.0f / (float)(1 << ((L->nfmt == 1) ? 6 : (L->nfmt == 3) ? 14 : 0));
    L->ncnt = nbt ? 9 : 3; L->nreps = (nbt && idx3) ? 3 : 1;
    for (int ch = 0; ch < 2; ch++) {
        L->cm[ch] = (lo >> (13 + 2 * ch)) & 3; L->cfmt[ch] = (A >> (ch ? 18 : 14)) & 7; L->ccb[ch] = color_bytes(L->cfmt[ch]);
    }
    int tfmt[8] = {(A >> 22) & 7, (B >> 1) & 7, (B >> 10) & 7, (B >> 19) & 7, (B >> 28) & 7, (C >> 6) & 7, (C >> 15) & 7, (C >> 24) & 7};
    int tel[8] = {(A >> 21) & 1, B & 1, (B >> 9) & 1, (B >> 18) & 1, (B >> 27) & 1, (C >> 5) & 1, (C >> 14) & 1, (C >> 23) & 1};
    int tsh[8] = {(A >> 25) & 31, (B >> 4) & 31, (B >> 13) & 31, (B >> 22) & 31, C & 31, (C >> 9) & 31, (C >> 18) & 31, (C >> 27) & 31};
    for (int i = 0; i < 8; i++) {
        L->tm[i] = (hi >> (2 * i)) & 3; L->tfmt[i] = tfmt[i]; L->tn[i] = tel[i] ? 2 : 1;
        L->tcb[i] = comp_bytes(tfmt[i]); L->tsc[i] = 1.0f / (float)(1 << tsh[i]);
    }
}

static inline float rd_sc(const u8 *p, int fmt, float sc) {
    switch (fmt) {
    case 0: return (float)p[0] * sc;
    case 1: return (float)(s8)p[0] * sc;
    case 2: return (float)(u16)(p[0] << 8 | p[1]) * sc;
    case 3: return (float)(s16)(p[0] << 8 | p[1]) * sc;
    default: return f32x((u32)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]);
    }
}

static const u8 *decode_vtx(const u8 *p, const VLoad *L, Vtx *v) {
    u32 lo = L->lo, mi_a = L->mi_a, mi_b = L->mi_b;
    v->pnmtx = mi_a & 63;
    v->texmtx[0] = (mi_a >> 6) & 63; v->texmtx[1] = (mi_a >> 12) & 63; v->texmtx[2] = (mi_a >> 18) & 63;
    v->texmtx[3] = (mi_a >> 24) & 63; v->texmtx[4] = mi_b & 63; v->texmtx[5] = (mi_b >> 6) & 63;
    v->texmtx[6] = (mi_b >> 12) & 63; v->texmtx[7] = (mi_b >> 18) & 63;
    if (lo & 0x1FF) {
        if (lo & 1) v->pnmtx = *p++;
        for (int i = 0; i < 8; i++) if (lo & (2 << i)) v->texmtx[i] = *p++;
    }

    if (L->pm) {
        const u8 *q = attr_ptr(0, L->pm, &p, L->pcb * L->pn);
        for (int i = 0; i < L->pn; i++) v->pos[i] = rd_sc(q + i * L->pcb, L->pfmt, L->psc);
        if (L->pfmt == 4) {
            extern unsigned g_pos_comps, g_pos_bad;
            for (int i = 0; i < L->pn; i++) {
                float a = fabsf(v->pos[i]);
                g_pos_comps++;


                if (a != a || a > 1e7f || (a != 0 && a < 1e-30f)) g_pos_bad++;
            }
        }
        if (L->pn == 2) v->pos[2] = 0;
    }

    v->has_nrm = L->nm != 0; v->has_nbt = 0; v->nbt_gpu = vload_nbt_gpu(L);
    if (L->nm) {
        if (L->nm == 1) {
            const u8 *q = attr_ptr(1, 1, &p, L->ncb * L->ncnt);
            for (int i = 0; i < 3; i++) v->nrm[i] = rd_sc(q + i * L->ncb, L->nfmt, L->nsc);
            if (L->ncnt == 9) { v->has_nbt = 1;
                for (int r = 0; r < 2; r++) for (int i = 0; i < 3; i++) v->nbt[r ^ nbt_swap()][i] = rd_sc(q + (3 + 3 * r + i) * L->ncb, L->nfmt, L->nsc); }
        } else {
            for (int r = 0; r < L->nreps; r++) {
                const u8 *q = attr_ptr(1, L->nm, &p, L->ncb * (L->nreps == 3 ? 3 : L->ncnt));
                if (r == 0) for (int i = 0; i < 3; i++) v->nrm[i] = rd_sc(q + i * L->ncb, L->nfmt, L->nsc);
                if (L->ncnt == 9) { v->has_nbt = 1;
                    for (int k = 0; k < 2; k++) { const u8 *qq = L->nreps == 3 ? (r == k + 1 ? q : 0) : (r == 0 ? q + (3 + 3 * k) * L->ncb : 0);
                        if (qq) for (int i = 0; i < 3; i++) v->nbt[k ^ nbt_swap()][i] = rd_sc(qq + i * L->ncb, L->nfmt, L->nsc); } }
            }
        }
    }

    for (int ch = 0; ch < 2; ch++) {
        if (L->cm[ch]) { const u8 *q = attr_ptr(2 + ch, L->cm[ch], &p, L->ccb[ch]); rd_color(q, L->cfmt[ch], v->col[ch]); }
        else { v->col[ch][0] = v->col[ch][1] = v->col[ch][2] = v->col[ch][3] = 255; }
    }

    for (int i = 0; i < 8; i++) {
        v->tex[i][0] = v->tex[i][1] = 0; v->tex[i][2] = 1;
        if (!L->tm[i]) continue;
        int cb = L->tcb[i];
        const u8 *q = attr_ptr(4 + i, L->tm[i], &p, cb * L->tn[i]);
        v->tex[i][0] = rd_sc(q, L->tfmt[i], L->tsc[i]);
        if (L->tn[i] == 2) v->tex[i][1] = rd_sc(q + cb, L->tfmt[i], L->tsc[i]);
    }
    return p;
}


static u32 vload_stride(const VLoad *L) {
    static const u32 isz[4] = {0, 0, 1, 2};
    u32 s = (u32)__builtin_popcount(L->lo & 0x1FF);
    if (L->pm) s += L->pm == 1 ? (u32)(L->pcb * L->pn) : isz[L->pm];
    if (L->nm == 1) s += (u32)(L->ncb * L->ncnt);
    else if (L->nm) s += (u32)L->nreps * isz[L->nm];
    for (int ch = 0; ch < 2; ch++) if (L->cm[ch]) s += L->cm[ch] == 1 ? (u32)L->ccb[ch] : isz[L->cm[ch]];
    for (int i = 0; i < 8; i++) if (L->tm[i]) s += L->tm[i] == 1 ? (u32)(L->tcb[i] * L->tn[i]) : isz[L->tm[i]];
    return s;
}
static void decode_pos(const u8 *p, const VLoad *L, Vtx *v) {
    v->pnmtx = L->mi_a & 63;
    if (L->lo & 1) v->pnmtx = p[0];
    p += __builtin_popcount(L->lo & 0x1FF);
    v->pos[0] = v->pos[1] = v->pos[2] = 0;
    if (L->pm) {
        const u8 *q = attr_ptr(0, L->pm, &p, L->pcb * L->pn);
        for (int i = 0; i < L->pn; i++) v->pos[i] = rd_sc(q + i * L->pcb, L->pfmt, L->psc);
        if (L->pn == 2) v->pos[2] = 0;
    }
}


static void mtx_row(int base_row, int r, float out[4]) {
    for (int i = 0; i < 4; i++) out[i] = f32x(g_xf[(base_row + r) * 4 + i]);
}
static void xform_pos(const Vtx *v, float out[3]) {
    int row = v->pnmtx;
    for (int r = 0; r < 3; r++) {
        float m[4]; mtx_row(row, r, m);
        out[r] = m[0] * v->pos[0] + m[1] * v->pos[1] + m[2] * v->pos[2] + m[3];
    }
}




static int ws_state = -1;
int render_widescreen(void) {
    if (ws_state < 0) { const char *e = getenv("WIDESCREEN"); ws_state = e && atoi(e) != 0;
                        if (ws_state) fprintf(stderr, "[render] widescreen 16:9 on (3D view 4/3 wider; 2D stretched)\n"); }
    return ws_state;
}






static float ws_native;
unsigned long long g_ws_native_views, g_ws_aspect_calls;
float rt_ws_aspect(float a) {
    static int on = -1; if (on < 0) on = !(getenv("WS_ASPECT") && !atoi(getenv("WS_ASPECT")));
    if (!on || !render_widescreen() || !(a > 0.5f && a < 3.0f)) return a;
    float n = a * 4.0f / 3.0f;
    if (!g_ws_aspect_calls++ || n != ws_native)
        fprintf(stderr, "[ws] the game's camera aspect %.4f -> %.4f (it culls and projects at 16:9 itself)\n", a, n);
    ws_native = n;
    return n;
}






#define WST_N 64
static struct { u32 pc; unsigned long long n; } wst[WST_N]; static int wst_n;
static int ws_try_on(u32 pc) {
    static const char *e; static int init; if (!init) { init = 1; e = getenv("WS_TRY"); }
    if (!e || !*e) return 0;
    if (!strcmp(e, "all")) return 1;
    char k[12]; snprintf(k, sizeof k, "%08x", pc);
    const char *f = strstr(e, k); return f && (f == e || f[-1] == ',') && (f[8] == 0 || f[8] == ',');
}
float rt_ws_try(float a, u32 pc) {
    int i; for (i = 0; i < wst_n && wst[i].pc != pc; i++) ;
    if (i == wst_n && wst_n < WST_N) { wst[wst_n].pc = pc; wst_n++; }
    if (i < wst_n) wst[i].n++;
    return ws_try_on(pc) ? rt_ws_aspect(a) : a;
}
static void ws_try_report(void) {
    if (!wst_n) return;
    fprintf(stderr, "[ws] try places:");
    for (int i = 0; i < wst_n; i++) fprintf(stderr, " %08x x%llu%s;", wst[i].pc, wst[i].n, ws_try_on(wst[i].pc) ? " (on)" : "");
    fprintf(stderr, " (tools/opwide.py prove)\n");
}








static int ws_hooks_on(void) {
    static int on = -1; if (on < 0) on = !(getenv("WS_ASPECT") && !atoi(getenv("WS_ASPECT")));
    return on && render_widescreen();
}
unsigned long long g_ws_halftan_calls, g_ws_foot_calls;
float rt_ws_halftan(float x) {
    if (!ws_hooks_on() || !(x > 0.05f && x < 4.0f)) return x;
    if (!g_ws_halftan_calls++) fprintf(stderr, "[ws] the game's own horizontal view (it culls by it) is made 4/3 wider: tan %.4f -> %.4f\n", x, x * 4.0f / 3.0f);
    return x * 4.0f / 3.0f;
}
float rt_ws_footangle(float a) {
    if (!ws_hooks_on() || !(a > 0.05f && a < 1.2f)) return a;
    float n = atanf(tanf(a) * 4.0f / 3.0f);
    if (!g_ws_foot_calls++) fprintf(stderr, "[ws] the game's view-footprint angle (it sizes its terrain table by it): %.4f -> %.4f rad\n", a, n);
    return n;
}
int render_ws_widen(void) {
    if (!render_widescreen() || g_xf[0x1026] != 0) return 0;
    float na = ws_native;
    if (na > 0) {
        float p0 = f32x(g_xf[0x1020]), p2 = f32x(g_xf[0x1022]);
        if (p0 > 1e-6f || p0 < -1e-6f) { float r = p2 / p0; if (r < 0) r = -r;
            if (r > na * 0.97f && r < na * 1.03f) { g_ws_native_views++; return 0; } }
    }
    return 1;
}









unsigned g_ws_tmask, g_ws_gen; float g_ws_beta[8]; unsigned long long g_ws_fixed_states;
void render_ws_detect(void) {
    extern unsigned g_xf_gen, g_cp_gen;
    static unsigned xg = ~0u, cg = ~0u; static int on = -1;
    if (on < 0) on = !(getenv("WS_TEXFIX") && !atoi(getenv("WS_TEXFIX")));
    if (!on || !render_ws_widen()) { if (g_ws_tmask) { g_ws_tmask = 0; g_ws_gen++; } xg = ~0u; return; }
    if (xg == g_xf_gen && cg == g_cp_gen) return;
    xg = g_xf_gen; cg = g_cp_gen;
    u32 mask = 0; float beta[8] = {0};
    int pn = (int)(g_cp[0x30] & 63), ntex = (int)(g_xf[0x103F] & 15);
    double P0 = f32x(g_xf[0x1020]), P1 = f32x(g_xf[0x1021]), PM0[4], PM2[4], C0[4];
    for (int i = 0; i < 4; i++) { PM0[i] = f32x(g_xf[pn * 4 + i]); PM2[i] = f32x(g_xf[(pn + 2) * 4 + i]); C0[i] = P0 * PM0[i] + P1 * PM2[i]; }
    #define D4(a, b) ((a)[0] * (b)[0] + (a)[1] * (b)[1] + (a)[2] * (b)[2] + (a)[3] * (b)[3])
    double pp = D4(PM2, PM2), g11 = D4(C0, C0);
    static int post_on = -1; if (post_on < 0) post_on = !getenv("POSTTEX") || atoi(getenv("POSTTEX"));
    for (int n = 0; n < ntex && n < 8 && pp > 1e-20 && g11 > 1e-20; n++) {
        u32 info = g_xf[0x1040 + n];
        int proj = (info >> 1) & 1, src = (info >> 7) & 31, type = (info >> 4) & 7;
        if (type != 0 || src != 0) continue;
        int row = n < 4 ? (int)((g_cp[0x30] >> (6 + 6 * n)) & 63) : (int)((g_cp[0x40] >> (6 * (n - 4))) & 63);
        double T[3][4], E[3][4];
        for (int r = 0; r < 3; r++) for (int i = 0; i < 4; i++) T[r][i] = f32x(g_xf[(row + r) * 4 + i]);
        if (!proj) { T[2][0] = T[2][1] = T[2][2] = 0; T[2][3] = 1; }
        if ((g_xf[0x1012] & 1) && post_on) {
            u32 pi = g_xf[0x1050 + n];
            if ((pi >> 8) & 1) continue;
            for (int k = 0; k < 3; k++) {
                int b = 0x500 + (((int)(pi & 63) + k) & 63) * 4;
                for (int i = 0; i < 4; i++) E[k][i] = f32x(g_xf[b]) * T[0][i] + f32x(g_xf[b + 1]) * T[1][i] + f32x(g_xf[b + 2]) * T[2][i] + (i == 3 ? f32x(g_xf[b + 3]) : 0);
            }
        } else memcpy(E, T, sizeof E);
        double ee = D4(E[2], E[2]), e0 = D4(E[0], E[0]);
        if (ee < 1e-20 || e0 < 1e-20) continue;
        double k = D4(E[2], PM2) / pp, r2 = 0;
        for (int i = 0; i < 4; i++) r2 += (E[2][i] - k * PM2[i]) * (E[2][i] - k * PM2[i]);
        if (r2 > 1e-6 * ee) continue;
        double g12 = D4(C0, E[2]), g22 = ee, q1 = D4(E[0], C0), q2 = D4(E[0], E[2]), det = g11 * g22 - g12 * g12;
        if (fabs(det) < 1e-9 * g11 * g22) continue;
        double a = (q1 * g22 - q2 * g12) / det, b = (g11 * q2 - g12 * q1) / det, r0 = 0;
        for (int i = 0; i < 4; i++) { double d = E[0][i] - a * C0[i] - b * E[2][i]; r0 += d * d; }
        if (r0 > 1e-6 * e0 || a * a * g11 < 1e-6 * e0) continue;





        if (fabs(k) < 1e-3 || fabs(a) < 1e-2 * fabs(b)) continue;
        mask |= 1u << n; beta[n] = (float)b;
    }
    #undef D4
    if (mask != g_ws_tmask || memcmp(beta, g_ws_beta, sizeof beta)) {
        g_ws_tmask = mask; memcpy(g_ws_beta, beta, sizeof beta); g_ws_gen++;
        if (mask) g_ws_fixed_states++;
    }
}








int g_ws_fill; unsigned long long g_ws_fill_prims;
static void render_ws_fill(const u8 *p, const VLoad *L, u32 n) {
    static int on = -1; if (on < 0) on = !(getenv("WS_FILL") && !atoi(getenv("WS_FILL")));
    int fill = 0;
    if (on && render_ws_widen() && n >= 3 && n <= 8) {
        extern unsigned g_pos_comps, g_pos_bad;
        unsigned sc = g_pos_comps, sb = g_pos_bad;
        float P0 = f32x(g_xf[0x1020]), P1 = f32x(g_xf[0x1021]);
        int left = 0, right = 0, ok = 1;
        static int po = -1; if (po < 0) po = !(getenv("WS_FILL_POS") && !atoi(getenv("WS_FILL_POS")));
        u32 stride = po ? vload_stride(L) : 0;
        for (u32 i = 0; i < n && ok; i++) {


            Vtx v;
            if (stride) { decode_pos(p, L, &v); p += stride; }
            else { memset(&v, 0, sizeof v); p = decode_vtx(p, L, &v); }
            float e[3]; xform_pos(&v, e);
            float w = -e[2], x = P0 * e[0] + P1 * e[2];
            if (!(w > 1e-6f)) { ok = 0; break; }
            float r = x / w;
            if (r > 0.97f && r < 1.03f) right = 1;
            else if (r < -0.97f && r > -1.03f) left = 1;
            else ok = 0;
        }
        g_pos_comps = sc; g_pos_bad = sb;
        fill = ok && left && right;
    }
    if (fill != g_ws_fill) { extern unsigned g_ws_gen; g_ws_fill = fill; g_ws_gen++; }
    if (fill) g_ws_fill_prims++;
}






#define WSC_N 12
static struct { u32 asp_bits; float asp, fov; unsigned long long n; } wsc[WSC_N];
static int wsc_n, wsc_last = -1; static u32 wsc_p0, wsc_p2;
static void ws_census(void) {
    u32 a = g_xf[0x1020], b = g_xf[0x1022];
    if (wsc_last >= 0 && a == wsc_p0 && b == wsc_p2) { wsc[wsc_last].n++; return; }
    wsc_p0 = a; wsc_p2 = b; wsc_last = -1;
    float p0 = f32x(a), p2 = f32x(b); if (!(p0 > 1e-6f || p0 < -1e-6f) || !(p2 > 1e-6f || p2 < -1e-6f)) return;
    float asp = p2 / p0; if (asp < 0) asp = -asp; if (!(asp > 0.3f && asp < 4.0f)) return;
    float fov = 2.0f * atanf(1.0f / (p2 < 0 ? -p2 : p2)) * 57.29578f;
    for (int i = 0; i < wsc_n; i++) if (fabsf(wsc[i].asp - asp) < asp * 1e-4f && fabsf(wsc[i].fov - fov) < 0.05f) { wsc_last = i; wsc[i].n++; return; }
    if (wsc_n < WSC_N) { union { float f; u32 u; } c = {asp}; wsc[wsc_n].asp_bits = c.u; wsc[wsc_n].asp = asp; wsc[wsc_n].fov = fov; wsc[wsc_n].n = 1; wsc_last = wsc_n++; }
}
static void ws_census_report(void) {
    if (!wsc_n) return;
    int ord[WSC_N]; for (int i = 0; i < wsc_n; i++) ord[i] = i;
    for (int i = 0; i < wsc_n; i++) for (int j = i + 1; j < wsc_n; j++) if (wsc[ord[j]].n > wsc[ord[i]].n) { int t = ord[i]; ord[i] = ord[j]; ord[j] = t; }
    fprintf(stderr, "[ws] 3D views:");
    for (int k = 0; k < wsc_n && k < 6; k++) { int i = ord[k]; fprintf(stderr, " aspect %.4f (%08x) %.1f deg x%llu;", wsc[i].asp, wsc[i].asp_bits, wsc[i].fov, wsc[i].n); }
    fprintf(stderr, " (tools/opwide.py)\n");
}
void render_proj(float p[6]) {
    for (int i = 0; i < 6; i++) p[i] = f32x(g_xf[0x1020 + i]);
    if (g_xf[0x1026] == 0) ws_census();
    if (render_ws_widen() && !g_ws_fill) { p[0] *= 0.75f; p[1] *= 0.75f; }
}
static int project(const float e[3], float clip[4]) {
    float p[6]; render_proj(p);
    if (g_xf[0x1026] == 0) {
        clip[0] = p[0] * e[0] + p[1] * e[2];
        clip[1] = p[2] * e[1] + p[3] * e[2];
        clip[2] = p[4] * e[2] + p[5];
        clip[3] = -e[2];
    } else {
        clip[0] = p[0] * e[0] + p[1];
        clip[1] = p[2] * e[1] + p[3];
        clip[2] = p[4] * e[2] + p[5];
        clip[3] = 1.0f;
    }
    return clip[3] > 1e-6f;
}


static void xform_nrm(const Vtx *v, float out[3]) {
    int base = 0x400 + (v->pnmtx & 31) * 3;
    for (int r = 0; r < 3; r++)
        out[r] = f32x(g_xf[base + r * 3]) * v->nrm[0] + f32x(g_xf[base + r * 3 + 1]) * v->nrm[1] + f32x(g_xf[base + r * 3 + 2]) * v->nrm[2];
    float l = sqrtf(out[0] * out[0] + out[1] * out[1] + out[2] * out[2]);
    if (l > 0) for (int r = 0; r < 3; r++) out[r] /= l;
}





static float light_term(int li, int comp_alpha, u32 ctl, const float epos[3], const float enrm[3]) {
    (void)comp_alpha;
    int base = 0x600 + 16 * li;
    float lp[3] = {f32x(g_xf[base + 10]), f32x(g_xf[base + 11]), f32x(g_xf[base + 12])};
    float ld[3] = {f32x(g_xf[base + 13]), f32x(g_xf[base + 14]), f32x(g_xf[base + 15])};
    float ca[3] = {f32x(g_xf[base + 4]), f32x(g_xf[base + 5]), f32x(g_xf[base + 6])};
    float da[3] = {f32x(g_xf[base + 7]), f32x(g_xf[base + 8]), f32x(g_xf[base + 9])};
    float l[3] = {lp[0] - epos[0], lp[1] - epos[1], lp[2] - epos[2]};
    int attn_fn = (ctl >> 9) & 3, dif_fn = (ctl >> 7) & 3;
    float attn = 1.0f;
    float dist2 = l[0] * l[0] + l[1] * l[1] + l[2] * l[2], dist = sqrtf(dist2);
    if (dist > 0) { l[0] /= dist; l[1] /= dist; l[2] /= dist; }
    else { l[0] = enrm[0]; l[1] = enrm[1]; l[2] = enrm[2]; }
    if (attn_fn == 3) {
        float cosang = l[0] * ld[0] + l[1] * ld[1] + l[2] * ld[2];
        if (cosang < 0) cosang = 0;
        float c = ca[0] + ca[1] * cosang + ca[2] * cosang * cosang;
        float d = da[0] + da[1] * dist + da[2] * dist2;
        attn = d != 0 ? fmaxf(0.0f, c) / d : 0.0f;
    } else if (attn_fn == 1) {
        float nl = l[0] * enrm[0] + l[1] * enrm[1] + l[2] * enrm[2];
        float a = nl >= 0 ? fmaxf(0.0f, ld[0] * enrm[0] + ld[1] * enrm[1] + ld[2] * enrm[2]) : 0.0f;
        float k[3] = {da[0], da[1], da[2]};
        if (dif_fn != 0) {


            float kl = sqrtf(k[0] * k[0] + k[1] * k[1] + k[2] * k[2]);
            if (kl > 0) { k[0] /= kl; k[1] /= kl; k[2] /= kl; }
        }
        float c = ca[0] + ca[1] * a + ca[2] * a * a, d = k[0] + k[1] * a + k[2] * a * a;
        attn = d != 0 ? fmaxf(0.0f, c) / d : 0.0f;
    }
    float dif = l[0] * enrm[0] + l[1] * enrm[1] + l[2] * enrm[2];
    if (dif_fn == 0) return attn;
    if (dif_fn == 2 && dif < 0) dif = 0;
    return attn * dif;
}

static int nolight = -1;
static void lit_color(const Vtx *v, int ch, const float epos[3], float out[4]) {
    if (nolight < 0) nolight = getenv("NOLIGHT") != NULL;
    float enrm[3] = {0, 0, 1};
    int have_nrm = 0;
    for (int k = 0; k < 2; k++) {
        u32 ctl = g_xf[0x100E + ch + 2 * k];
        u32 mat = g_xf[0x100C + ch], amb = g_xf[0x100A + ch];
        float m[4], a[4];
        if (ctl & 1) memcpy(m, v->col[ch], sizeof m);
        else { m[0] = mat >> 24; m[1] = (mat >> 16) & 255; m[2] = (mat >> 8) & 255; m[3] = mat & 255; }
        if (ctl & 2) {
            if (ctl & 0x40) memcpy(a, v->col[ch], sizeof a);
            else { a[0] = amb >> 24; a[1] = (amb >> 16) & 255; a[2] = (amb >> 8) & 255; a[3] = amb & 255; }
            float lc[4] = {a[0], a[1], a[2], a[3]};
            if (nolight) { for (int i = 0; i < 4; i++) lc[i] = 255; }
            else {
                u32 mask = ((ctl >> 2) & 15) | (((ctl >> 11) & 15) << 4);
                if (mask && !have_nrm) { if (v->has_nrm) xform_nrm(v, enrm); have_nrm = 1; }
                for (int li = 0; li < 8; li++) {
                    if (!(mask & (1 << li))) continue;
                    u32 col = g_xf[0x600 + 16 * li + 3];
                    float t = light_term(li, k, ctl, epos, enrm);
                    if (k == 0) { lc[0] += (col >> 24) * t; lc[1] += ((col >> 16) & 255) * t; lc[2] += ((col >> 8) & 255) * t; }
                    else lc[3] += (col & 255) * t;
                }
            }
            for (int i = 0; i < 4; i++) {
                float l = lc[i] < 0 ? 0 : lc[i] > 255 ? 255 : lc[i];
                m[i] = m[i] * (l + (l >= 128 ? 1 : 0)) / 256.f;
            }
        }
        if (k == 0) { out[0] = m[0]; out[1] = m[1]; out[2] = m[2]; } else out[3] = m[3];
    }
}



static const float (*tg_lit)[4];
static void texgen(const Vtx *v, const float epos[3], int n, float out[3]) {
    u32 info = g_xf[0x1040 + n];
    int proj = (info >> 1) & 1, src = (info >> 7) & 31, type = (info >> 4) & 7;
    float in[4] = {0, 0, 1, 1};
    if (type == 2 || type == 3) {
        const float *c = tg_lit ? tg_lit[type - 2] : v->col[type - 2];
        out[0] = c[0] / 255.f; out[1] = c[1] / 255.f; out[2] = 1; return;
    }
    if (src == 0) { in[0] = v->pos[0]; in[1] = v->pos[1]; in[2] = v->pos[2]; }
    else if (src == 1) { in[0] = v->nrm[0]; in[1] = v->nrm[1]; in[2] = v->nrm[2]; }



    else if ((src == 3 || src == 4) && v->has_nbt) { const float *b = v->nbt[(src - 3) ^ nbt_swap()]; in[0] = b[0]; in[1] = b[1]; in[2] = b[2]; }
    else if (src >= 5 && src <= 12) { in[0] = v->tex[src - 5][0]; in[1] = v->tex[src - 5][1]; in[2] = 1; }
    int row = v->texmtx[n];
    float r0[4], r1[4], r2[4];
    mtx_row(row, 0, r0); mtx_row(row, 1, r1); mtx_row(row, 2, r2);
    out[0] = r0[0] * in[0] + r0[1] * in[1] + r0[2] * in[2] + r0[3] * in[3];
    out[1] = r1[0] * in[0] + r1[1] * in[1] + r1[2] * in[2] + r1[3] * in[3];
    out[2] = proj ? (r2[0] * in[0] + r2[1] * in[1] + r2[2] * in[2] + r2[3] * in[3]) : 1.0f;
    (void)epos;




    static int post_on = -1; if (post_on < 0) post_on = !getenv("POSTTEX") || atoi(getenv("POSTTEX"));
    if (type == 0 && (g_xf[0x1012] & 1) && post_on) {
        u32 pi = g_xf[0x1050 + n];
        float v3[3] = {out[0], out[1], out[2]};
        if ((pi >> 8) & 1) {
            float l = sqrtf(v3[0] * v3[0] + v3[1] * v3[1] + v3[2] * v3[2]);
            if (l > 0) { v3[0] /= l; v3[1] /= l; v3[2] /= l; }
        }
        int pr = (int)(pi & 63);
        for (int k = 0; k < 3; k++) {
            int b = 0x500 + ((pr + k) & 63) * 4;
            out[k] = f32x(g_xf[b]) * v3[0] + f32x(g_xf[b + 1]) * v3[1] + f32x(g_xf[b + 2]) * v3[2] + f32x(g_xf[b + 3]);
        }
    }
    if (((g_ws_tmask >> n) & 1) && !g_ws_fill) out[0] = 0.75f * out[0] + 0.25f * g_ws_beta[n] * out[2];
}

static int rdebug = -1;

static void tc_store(CVtx *o, int i, const float t[3]);


static int texgen_binormal(void) {
    int ntex = g_xf[0x103F] & 15;
    for (int n = 0; n < ntex && n < 8; n++) { u32 info = g_xf[0x1040 + n], src = (info >> 7) & 31, type = (info >> 4) & 7;
        if ((src == 3 || src == 4) && type != 2 && type != 3) return 1; }
    return 0;
}
static void to_clip(const Vtx *v, CVtx *o) {
    float e[3];
    xform_pos(v, e);
    if (rdebug < 0) rdebug = getenv("RDEBUG") ? atoi(getenv("RDEBUG")) : 0;
    if (rdebug > 0) {
        rdebug--;
        fprintf(stderr, "[rdbg] pos %g %g %g mtx %d -> eye %g %g %g proj %s [%g %g %g %g %g %g] vp %g %g %g %g %g %g\n",
                v->pos[0], v->pos[1], v->pos[2], v->pnmtx, e[0], e[1], e[2], g_xf[0x1026] ? "ortho" : "persp",
                f32x(g_xf[0x1020]), f32x(g_xf[0x1021]), f32x(g_xf[0x1022]), f32x(g_xf[0x1023]), f32x(g_xf[0x1024]), f32x(g_xf[0x1025]),
                f32x(g_xf[0x101A]), f32x(g_xf[0x101B]), f32x(g_xf[0x101C]), f32x(g_xf[0x101D]), f32x(g_xf[0x101E]), f32x(g_xf[0x101F]));
    }
    project(e, o->c);
    int nchan = g_xf[0x1009] & 3;
    for (int ch = 0; ch < 2; ch++) {
        if (ch < nchan || nchan == 0) lit_color(v, ch, e, o->col[ch]);
        else memcpy(o->col[ch], v->col[ch], sizeof o->col[ch]);
    }
    int ntex = g_xf[0x103F] & 15;
    tg_lit = (const float (*)[4])o->col;
    for (int i = 0; i < 8; i++) {
        float t[3] = {v->tex[i][0], v->tex[i][1], 1};
        if (i < ntex) texgen(v, e, i, t);
        tc_store(o, i, t);
    }
    tg_lit = 0;
}
static void tc_store(CVtx *o, int i, const float t[3]) {



        o->tc[i][0] = t[0]; o->tc[i][1] = t[1]; o->tc[i][2] = t[2] != 0 ? t[2] : 1;
}




static void scissor_efb(int *x0, int *y0, int *x1, int *y1) {
    int sofs_x = (int)(g_bp[0x59] & 0x3FF) * 2 - 342, sofs_y = (int)((g_bp[0x59] >> 10) & 0x3FF) * 2 - 342;
    *y0 = (int)(g_bp[0x20] & 0x7FF) - 342 - sofs_y; *x0 = (int)((g_bp[0x20] >> 12) & 0x7FF) - 342 - sofs_x;
    *y1 = (int)(g_bp[0x21] & 0x7FF) - 342 - sofs_y; *x1 = (int)((g_bp[0x21] >> 12) & 0x7FF) - 342 - sofs_x;
}


static void clip_to_screen(const CVtx *v, SVtx *s) {
    float wd = f32x(g_xf[0x101A]), ht = f32x(g_xf[0x101B]), zr = f32x(g_xf[0x101C]);
    float xo = f32x(g_xf[0x101D]), yo = f32x(g_xf[0x101E]), fz = f32x(g_xf[0x101F]);
    float iw = 1.0f / v->c[3];
    int sofs_x = (int)(g_bp[0x59] & 0x3FF) * 2 - 342, sofs_y = (int)((g_bp[0x59] >> 10) & 0x3FF) * 2 - 342;
    s->x = v->c[0] * iw * wd + xo - 342 - sofs_x;
    s->y = v->c[1] * iw * ht + yo - 342 - sofs_y;
    float zn = v->c[2] * iw;
    s->z = (zn * zr + fz) / 16777215.f;
    s->w = iw;
    for (int ch = 0; ch < 2; ch++) for (int k = 0; k < 4; k++) s->col[ch][k] = v->col[ch][k] * iw;
    for (int i = 0; i < 8; i++) { s->tc[i][0] = v->tc[i][0] * iw; s->tc[i][1] = v->tc[i][1] * iw; s->tc[i][2] = v->tc[i][2] == 1 ? iw : v->tc[i][2] * iw; }
}






typedef struct { u32 key[7]; int w, h; u8 *rgba; unsigned gl; u64 hash; int checked, used; int hd; u32 hdbytes; int glp[7]; int nlev; unsigned tgen; unsigned cseq; } TexEnt;

static void texcache_flush(void);
static void gpu_free_texture(unsigned id);
static u64 g_hd_vram;
#define TEX_GL_FREE(t) do { if ((t)->gl) gpu_free_texture((t)->gl); (t)->gl = 0; g_hd_vram -= (t)->hdbytes; (t)->hdbytes = 0; } while (0)
#define TEXCACHE 4096


static TexEnt texcache[TEXCACHE];

#define TEXHASH 16384
static short texhash[TEXHASH];
static unsigned texkey_hash(const u32 *k) { unsigned h = 2166136261u; for (int i = 0; i < 7; i++) h = (h ^ k[i]) * 16777619u; return h; }
static int ntex_cached_(void);
static TexEnt *texhash_find(const u32 *key) {
    for (unsigned h = texkey_hash(key) & (TEXHASH - 1), n = 0; n < TEXHASH; n++, h = (h + 1) & (TEXHASH - 1)) {
        int e = texhash[h];
        if (!e) return 0;
        if (!memcmp(texcache[e - 1].key, key, 7 * sizeof(u32))) return &texcache[e - 1];
    }
    return 0;
}
static void texhash_add(TexEnt *t) {
    for (unsigned h = texkey_hash(t->key) & (TEXHASH - 1); ; h = (h + 1) & (TEXHASH - 1))
        if (!texhash[h]) { texhash[h] = (short)(t - texcache + 1); return; }
}
static void texhash_rebuild(void) {
    memset(texhash, 0, sizeof texhash);
    for (int i = 0, n = ntex_cached_(); i < n; i++) texhash_add(&texcache[i]);
}
static int ntex_cached;
static int ntex_cached_(void) { return ntex_cached; }

static void decode_565(u32 v, u8 *o) { o[0] = ((v >> 11) & 31) * 255 / 31; o[1] = ((v >> 5) & 63) * 255 / 63; o[2] = (v & 31) * 255 / 31; o[3] = 255; }
static void decode_5a3(u32 v, u8 *o) {
    if (v & 0x8000) { o[0] = ((v >> 10) & 31) * 255 / 31; o[1] = ((v >> 5) & 31) * 255 / 31; o[2] = (v & 31) * 255 / 31; o[3] = 255; }
    else { o[0] = ((v >> 8) & 15) * 17; o[1] = ((v >> 4) & 15) * 17; o[2] = (v & 15) * 17; o[3] = ((v >> 12) & 7) * 255 / 7; }
}
static void tlut_color(u32 tlut_addr, int tfmt, u32 idx, u8 *o) {
    u32 a = (tlut_addr + idx * 2) & 0xFFFFF;
    u32 v = tmem[a] << 8 | tmem[a + 1];
    if (tfmt == 0) { o[0] = o[1] = o[2] = v & 0xFF; o[3] = v >> 8; }
    else if (tfmt == 1) decode_565(v, o);
    else decode_5a3(v, o);
}

static unsigned long long tex_alloc_bytes, tex_free_bytes, tex_decodes;




static __thread const u8 *tx_buf;
static __thread u32 tx_base, tx_len;
static inline u32 trd8(u32 a) { return tx_buf ? (a - tx_base < tx_len ? tx_buf[a - tx_base] : 0) : rd8(a); }
static inline u32 trd16(u32 a) { return trd8(a) << 8 | trd8(a + 1); }
static u8 *decode_texture(u32 addr, int w, int h, int fmt, u32 tlut_addr, int tlut_fmt) {
    u8 *out = calloc((size_t)w * h, 4);
    tex_alloc_bytes += (u64)w * h * 4; tex_decodes++;
    int bw, bh;
    switch (fmt) { case 0: case 8: case 0xE: bw = 8; bh = 8; break; case 1: case 2: case 9: bw = 8; bh = 4; break; default: bw = 4; bh = 4; }
    int bpp_bits = (fmt == 0 || fmt == 8 || fmt == 0xE) ? 4 : (fmt == 1 || fmt == 2 || fmt == 9) ? 8 : (fmt == 6) ? 32 : 16;
    int block_bytes = bw * bh * bpp_bits / 8;
    int bx_n = (w + bw - 1) / bw, by_n = (h + bh - 1) / bh;
    u32 p = addr;
    for (int by = 0; by < by_n; by++) for (int bx = 0; bx < bx_n; bx++) {
        if (fmt == 0xE) {
            for (int sub = 0; sub < 4; sub++) {
                u32 c0 = trd16(p), c1 = trd16(p + 2);
                u8 pal[4][4];
                decode_565(c0, pal[0]); decode_565(c1, pal[1]);
                if (c0 > c1) {
                    for (int k = 0; k < 3; k++) { pal[2][k] = (2 * pal[0][k] + pal[1][k]) / 3; pal[3][k] = (pal[0][k] + 2 * pal[1][k]) / 3; }
                    pal[2][3] = pal[3][3] = 255;
                } else {
                    for (int k = 0; k < 3; k++) { pal[2][k] = (pal[0][k] + pal[1][k]) / 2; pal[3][k] = pal[2][k]; }
                    pal[2][3] = 255; pal[3][3] = 0;
                }
                for (int y = 0; y < 4; y++) {
                    u32 row = trd8(p + 4 + y);
                    for (int x = 0; x < 4; x++) {
                        int px = bx * 8 + (sub & 1) * 4 + x, py = by * 8 + (sub >> 1) * 4 + y;
                        if (px < w && py < h) memcpy(out + 4 * (py * w + px), pal[(row >> (6 - 2 * x)) & 3], 4);
                    }
                }
                p += 8;
            }
            continue;
        }
        if (fmt == 6) {
            for (int i = 0; i < 16; i++) {
                int px = bx * 4 + (i & 3), py = by * 4 + (i >> 2);
                u8 a = trd8(p + 2 * i), r = trd8(p + 2 * i + 1), g = trd8(p + 32 + 2 * i), b = trd8(p + 32 + 2 * i + 1);
                if (px < w && py < h) { u8 *o = out + 4 * (py * w + px); o[0] = r; o[1] = g; o[2] = b; o[3] = a; }
            }
            p += 64;
            continue;
        }
        for (int i = 0; i < bw * bh; i++) {
            int px = bx * bw + (i % bw), py = by * bh + (i / bw);
            u8 o[4] = {0, 0, 0, 255};
            u32 v;
            switch (fmt) {
            case 0: v = trd8(p + i / 2); v = (i & 1) ? (v & 15) : (v >> 4); o[0] = o[1] = o[2] = o[3] = v * 17; break;
            case 1: o[0] = o[1] = o[2] = o[3] = trd8(p + i); break;
            case 2: v = trd8(p + i); o[0] = o[1] = o[2] = (v & 15) * 17; o[3] = (v >> 4) * 17; break;
            case 3: o[3] = trd8(p + 2 * i); o[0] = o[1] = o[2] = trd8(p + 2 * i + 1); break;
            case 4: decode_565(trd16(p + 2 * i), o); break;
            case 5: decode_5a3(trd16(p + 2 * i), o); break;
            case 8: v = trd8(p + i / 2); v = (i & 1) ? (v & 15) : (v >> 4); tlut_color(tlut_addr, tlut_fmt, v, o); break;
            case 9: tlut_color(tlut_addr, tlut_fmt, trd8(p + i), o); break;
            case 0xA: tlut_color(tlut_addr, tlut_fmt, trd16(p + 2 * i) & 0x3FFF, o); break;
            default: o[0] = 255; o[1] = 0; o[2] = 255; break;
            }
            if (px < w && py < h) memcpy(out + 4 * (py * w + px), o, 4);
        }
        p += block_bytes;
    }
    return out;
}

static const int tex_reg_ofs[8] = {0, 1, 2, 3, 0x20, 0x21, 0x22, 0x23};
static u64 fnv64(const u8 *p, size_t n, u64 h) {
    size_t i = 0;
    for (; i + 8 <= n; i += 8) { u64 v; memcpy(&v, p + i, 8); h = (h ^ v) * 0x100000001b3ull; h ^= h >> 29; }
    for (; i < n; i++) h = (h ^ p[i]) * 0x100000001b3ull;
    return h;
}





static int texhash_fast = -1;
int tex_hash_fast_on(void) { if (texhash_fast < 0) { const char *e = getenv("TEXHASH_FAST"); texhash_fast = e && e[0] == '1'; } return texhash_fast; }
static u64 lane4_hash(const u8 *p, size_t n, u64 seed) {
    const u64 M = 0x100000001b3ull;
    u64 a = seed, b = seed ^ 0x9e3779b97f4a7c15ull, c = seed ^ 0xc2b2ae3d27d4eb4full, d = seed ^ 0x165667b19e3779f9ull;
    size_t i = 0;
    for (; i + 32 <= n; i += 32) {
        u64 v0, v1, v2, v3; memcpy(&v0, p + i, 8); memcpy(&v1, p + i + 8, 8); memcpy(&v2, p + i + 16, 8); memcpy(&v3, p + i + 24, 8);
        a = (a ^ v0) * M; a ^= a >> 29; b = (b ^ v1) * M; b ^= b >> 29;
        c = (c ^ v2) * M; c ^= c >> 29; d = (d ^ v3) * M; d ^= d >> 29;
    }
    u64 h = ((a * M ^ b) * M ^ c) * M ^ d;
    h ^= (u64)n * 0x9e3779b97f4a7c15ull;
    return fnv64(p + i, n - i, h);
}
static size_t tex_src_bytes(int w, int h, int fmt) {
    int bw, bh;
    switch (fmt) { case 0: case 8: case 0xE: bw = 8; bh = 8; break; case 1: case 2: case 9: bw = 8; bh = 4; break; default: bw = 4; bh = 4; }
    int bpp = (fmt == 0 || fmt == 8 || fmt == 0xE) ? 4 : (fmt == 1 || fmt == 2 || fmt == 9) ? 8 : (fmt == 6) ? 32 : 16;
    return (size_t)((w + bw - 1) / bw) * ((h + bh - 1) / bh) * (bw * bh * bpp / 8);
}
static size_t tex_src_bytes_lv(int w, int h, int fmt, int nlev);





#define NCW 64
static struct { unsigned seq; u32 a, n; } cwr[NCW];
static unsigned g_cw_seq; unsigned long long g_cw_rechecks;
static int cw_on = -1;
static void cw_note(u32 a, u32 n) { g_cw_seq++; cwr[g_cw_seq % NCW].seq = g_cw_seq; cwr[g_cw_seq % NCW].a = a & 0x01FFFFFFu; cwr[g_cw_seq % NCW].n = n; }
static int cw_hit(unsigned since, u32 a, u32 n) {
    if (since == g_cw_seq) return 0;
    if (cw_on < 0) { const char *e = getenv("TEX_COPY_RECHECK"); cw_on = !(e && atoi(e) == 0); }
    if (!cw_on) return 0;
    if (g_cw_seq - since >= NCW) return 1;
    a &= 0x01FFFFFFu;
    for (unsigned q = since + 1; q - 1 != g_cw_seq; q++) { unsigned k = q % NCW; if (cwr[k].seq == q && cwr[k].a < a + n && a < cwr[k].a + cwr[k].n) return 1; }
    return 0;
}
static u64 tex_data_hash_lv(u32 addr, int w, int h, int fmt, int nlev) {
    size_t n = nlev > 1 ? tex_src_bytes_lv(w, h, fmt, nlev) : tex_src_bytes(w, h, fmt);
    u32 off = addr & 0x01FFFFFFu;
    if (off + n > 0x02000000u) n = 0x02000000u - off;
    return tex_hash_fast_on() ? lane4_hash(g_mem + off, n, 0xcbf29ce484222325ull) : fnv64(g_mem + off, n, 0xcbf29ce484222325ull);
}
static u64 tex_data_hash(u32 addr, int w, int h, int fmt) { return tex_data_hash_lv(addr, w, h, fmt, 1); }





int tex_mips_on(void) { static int on = -1; if (on < 0) { const char *e = getenv("TEXMIPS"); on = e && e[0] == '1'; } return on; }
static int tex_levels(u32 mode0, u32 mode1, int w, int h) {
    int minf = (mode0 >> 5) & 7;
    if (!(minf & 3) || (minf & 3) == 3) return 1;
    int maxl = (mode1 >> 8) & 0xFF, n = ((maxl + 15) >> 4) + 1, m = 1;
    for (int s = w > h ? w : h; s > 1; s >>= 1) m++;
    return n < 1 ? 1 : n > m ? m : n > 11 ? 11 : n;
}
static size_t tex_src_bytes_lv(int w, int h, int fmt, int nlev) {
    size_t n = 0;
    for (int l = 0; l < nlev; l++) { n += tex_src_bytes(w, h, fmt); w = w > 1 ? w / 2 : 1; h = h > 1 ? h / 2 : 1; }
    return n;
}
static size_t tex_rgba_bytes_lv(int w, int h, int nlev) {
    size_t n = 0;
    for (int l = 0; l < nlev; l++) { n += (size_t)w * h * 4; w = w > 1 ? w / 2 : 1; h = h > 1 ? h / 2 : 1; }
    return n;
}
unsigned long long g_tex_uploads;
unsigned long long g_nbt_gpu_draws;
static int nbt_gpu_on(void) { static int on = -1; if (on < 0) { const char *e = getenv("NBT_GPU"); on = !e || atoi(e) != 0; } return on; }
unsigned long long g_tex_evictions;
static int g_tex_thrash_said;
static int gpu;
int gx_on_worker(void);
static TexEnt *gcopy_lookup(u32 addr, int w, int h, int fmt, u32 tlut_addr, int tlut_fmt);










static int xfbtex_mode = -1;
static struct { u32 dst, len; int w, h; unsigned frame; u64 sum; int dirty; u8 *rgba; unsigned bind, clean; } xfbr[8];
unsigned long long g_xfbtex_binds, g_xfbtex_to_ram;
static int xfbtex_on(void) {
    if (xfbtex_mode < 0) { const char *e = getenv("XFB_TEX");
        xfbtex_mode = !e || !*e || !strcmp(e, "0") || !strcmp(e, "off") ? 0 : !strcmp(e, "console") || !strcmp(e, "2") ? 2 : 1; }
    return xfbtex_mode;
}

static u64 xfbr_sum(u32 dst, int w, int h) {
    u32 a = (dst + (u32)w * 16) & 0x01FFFFFF, n = (u32)w * 2 * (u32)(h > 16 ? h - 16 : 0);
    if (a + n > 0x01800000) return 1;
    return fnv64(g_mem + a, n, 0x9e3779b97f4a7c15ull) | 1;
}
static void xfbr_note(u32 dst, int w, int h, int dirty) {
    int k = 0;
    for (int i = 0; i < 8; i++) { if (xfbr[i].dst == dst && xfbr[i].len) { k = i; break; } if (xfbr[i].frame < xfbr[k].frame) k = i; }
    if (xfbr[k].dst != dst) { xfbr[k].bind = 0; xfbr[k].clean = 0; }
    xfbr[k].dst = dst; xfbr[k].w = w; xfbr[k].h = h; xfbr[k].len = (u32)w * (u32)h * 2; xfbr[k].frame = (unsigned)frame_no + 1;
    xfbr[k].dirty = dirty; xfbr[k].sum = xfbr_sum(dst, w, h);
}

static int xfbr_hit(u32 addr, u32 n, int w) {
    int hit = 0;
    for (int i = 0; i < 8; i++)
        if (xfbr[i].len && xfbr[i].w == w && addr < xfbr[i].dst + xfbr[i].len && addr + n > xfbr[i].dst &&
            (unsigned)frame_no + 1 - xfbr[i].frame < 600) {


            if (!xfbr[i].dirty && xfbr_sum(xfbr[i].dst, xfbr[i].w, xfbr[i].h) != xfbr[i].sum) { xfbr[i].len = 0; continue; }
            hit = 1;
        }
    return hit;
}

static void xfb_rgba_to_ram(const u8 *rgba, int w, int h, int rowstep, u32 dst) {
    for (int y = 0; y < h; y++) {
        const u8 *r = rgba + (size_t)y * rowstep;
        for (int x = 0; x + 1 < w; x += 2) {
            const u8 *p0 = r + 4 * x, *p1 = p0 + 4;
            int Y0 = 16 + (66 * p0[0] + 129 * p0[1] + 25 * p0[2] + 128) / 256, Y1 = 16 + (66 * p1[0] + 129 * p1[1] + 25 * p1[2] + 128) / 256;
            int cr = (p0[0] + p1[0]) / 2, cg = (p0[1] + p1[1]) / 2, cb = (p0[2] + p1[2]) / 2;
            int U = 128 + (-38 * cr - 74 * cg + 112 * cb + 128) / 256, V = 128 + (112 * cr - 94 * cg - 18 * cb + 128) / 256;
            u32 a = (dst + (u32)(y * w + x) * 2) & 0x01FFFFFF; if (a + 4 > 0x01800000) continue;
            g_mem[a] = (u8)Y0; g_mem[a + 1] = (u8)U; g_mem[a + 2] = (u8)Y1; g_mem[a + 3] = (u8)V;
        }
    }
    g_xfbtex_to_ram++;
}
static int gcopy_xfb_read(u32 dst, u8 *out, int w, int h);




static u8 *xfb_clean_picture(u32 addr, int w, int h) {
    int base = -1;
    for (int i = 0; i < 8; i++) if (xfbr[i].len && xfbr[i].dst == addr && xfbr[i].w == w) base = i;
    if (base < 0) return 0;
    unsigned now = (unsigned)frame_no + 1;
    if (!(xfbr[base].bind && now - xfbr[base].bind <= 3 && xfbr[base].clean))
        xfbr[base].clean = now - xfbr[base].frame <= 30;
    xfbr[base].bind = now;
    if (!xfbr[base].clean) return 0;
    u8 *out = calloc((size_t)w * h, 4); if (!out) return 0;
    for (size_t i = 0; i < (size_t)w * h; i++) out[4 * i + 3] = 255;
    static u8 *tmp; static size_t tcap;
    for (int i = 0; i < 8; i++) {
        if (!xfbr[i].len || xfbr[i].w != w || xfbr[i].dst < addr || (xfbr[i].dst - addr) % ((u32)w * 2)) continue;
        int row = (int)((xfbr[i].dst - addr) / ((u32)w * 2)); if (row >= h) continue;
        if (i != base && now - xfbr[i].frame > now - xfbr[base].frame + 2) continue;
        const u8 *src = xfbr[i].rgba;
        if (gpu) {
            size_t need = (size_t)w * xfbr[i].h * 4; if (tcap < need) { free(tmp); tmp = malloc(need); tcap = tmp ? need : 0; }
            if (!tmp || !gcopy_xfb_read(xfbr[i].dst, tmp, w, xfbr[i].h)) continue;
            src = tmp;
        }
        if (!src) continue;
        int n = xfbr[i].h; if (row + n > h) n = h - row;
        memcpy(out + (size_t)row * w * 4, src, (size_t)n * w * 4);
    }
    return out;
}
static void gpu_xfb_keep(void);
static void gcopy_xfb_flush(u32 addr, u32 n);

int hdtex_find(u32 addr, int w, int h, int fmt, const u8 *tmem_tlut, int tlut_bytes);
static int hd_lookup(u32 addr, int w, int h, int fmt, int ci, u32 tlut_addr) {
    u32 a = tlut_addr & 0xFFFFF; int n = ci ? (fmt == 8 ? 32 : fmt == 9 ? 512 : 32768) : 0;
    if (a + (u32)n > sizeof tmem) n = (int)(sizeof tmem - a);
    return hdtex_find(addr, w, h, fmt, ci ? tmem + a : 0, n);
}


int hdtex_key(u32 addr, int w, int h, int fmt, const u8 *tmem_tlut, int tlut_bytes, unsigned long long *tex, unsigned long long *tl);
unsigned long long g_hddump_written;
void hdtex_dump(u32 addr, int w, int h, int fmt, const u8 *tmem_tlut, int tlut_bytes, const u8 *rgba);
extern int g_hd_tlut_fmt;
extern int g_hd_mipped;
static void hd_dump(u32 addr, int w, int h, int fmt, int ci, u32 tlut_addr, const u8 *rgba) {

    u32 a = tlut_addr & 0xFFFFF; int n = ci ? (fmt == 8 ? 32 : fmt == 9 ? 512 : 32768) : 0;
    if (a + (u32)n > sizeof tmem) n = (int)(sizeof tmem - a);
    hdtex_dump(addr, w, h, fmt, ci ? tmem + a : 0, n, rgba);
}
static void efbq_need(u32 a, u32 n);





static int gcopy_live_at(u32 addr);
static struct { u32 even, src, bp60, bp61, bp62, bp63; int on; } pre_gc[16];
unsigned long long g_tmem_preload_gcopy;
static int pre_gc_off = -1;
static void pre_gc_note(u32 even, u32 src, int live) {
    int k = -1;
    for (int i = 0; i < 16; i++) if (pre_gc[i].on && pre_gc[i].even == even) { k = i; break; }
    if (!live) { if (k >= 0) pre_gc[k].on = 0; return; }
    if (k < 0) for (int i = 0; i < 16; i++) if (!pre_gc[i].on) { k = i; break; }
    if (k < 0) k = 0;
    pre_gc[k].on = 1; pre_gc[k].even = even; pre_gc[k].src = src;
    pre_gc[k].bp60 = g_bp[0x60]; pre_gc[k].bp61 = g_bp[0x61]; pre_gc[k].bp62 = g_bp[0x62]; pre_gc[k].bp63 = g_bp[0x63];
}


#define PRELOAD_KEY 0x40000000u
unsigned long long g_tmem_preloads, g_tmem_preload_draws;
static void tmem_preload(void) {
    u32 src = gx_ram_addr(g_bp[0x60]), even = (g_bp[0x61] & 0x7FFF) * 32, odd = (g_bp[0x62] & 0x7FFF) * 32;
    u32 cnt = g_bp[0x63] & 0x7FFF, type = (g_bp[0x63] >> 15) & 3;
    if (gpu) efbq_need(src, cnt * (type == 3 ? 64 : 32));
    if (pre_gc_off < 0) pre_gc_off = getenv("PRELOAD_GCOPY") && atoi(getenv("PRELOAD_GCOPY")) == 0;
    if (gpu && !pre_gc_off) pre_gc_note(even, src, gcopy_live_at(src));
    if (type != 3)
        for (u32 i = 0; i < cnt * 32 && even + i < sizeof tmem; i++) tmem[even + i] = (u8)rd8(src + i);
    else
        for (u32 l = 0; l < cnt && even + 32 * l + 32 <= sizeof tmem && odd + 32 * l + 32 <= sizeof tmem; l++)
            for (u32 i = 0; i < 32; i++) { tmem[even + 32 * l + i] = (u8)rd8(src + 64 * l + i); tmem[odd + 32 * l + i] = (u8)rd8(src + 64 * l + 32 + i); }
    {   u32 len = cnt * 32, lo = even, hi = even + len;
        if (type == 3) { lo = even < odd ? even : odd; hi = (even > odd ? even : odd) + len; }
        tmem_wrote(lo, hi); }
    g_tmem_preloads++;
}

static void tmem_preloaded(u32 img1, u32 img2, int fmt, u8 *out, size_t n) {
    u32 even = (img1 & 0x7FFF) * 32, odd = (img2 & 0x7FFF) * 32;
    g_tmem_preload_draws++;
    if (fmt != 6 && even + n <= sizeof tmem) { memcpy(out, tmem + even, n); return; }
    for (size_t i = 0; i < n; i++) {
        u32 a = fmt == 6 ? ((i & 32) ? odd : even) + (u32)(i / 64) * 32 + (u32)(i & 31) : even + (u32)i;
        out[i] = tmem[a & (sizeof tmem - 1)];
    }
}

static u8 *decode_texture_lv(u32 addr, int w, int h, int fmt, u32 tlut_addr, int tlut_fmt, int nlev) {
    if (nlev <= 1) return decode_texture(addr, w, h, fmt, tlut_addr, tlut_fmt);
    u8 *out = malloc(tex_rgba_bytes_lv(w, h, nlev));
    if (!out) return decode_texture(addr, w, h, fmt, tlut_addr, tlut_fmt);
    size_t o = 0;
    for (int l = 0; l < nlev; l++) {
        u8 *lv = decode_texture(addr, w, h, fmt, tlut_addr, tlut_fmt);
        memcpy(out + o, lv, (size_t)w * h * 4); free(lv);
        o += (size_t)w * h * 4; addr += (u32)tex_src_bytes(w, h, fmt);
        w = w > 1 ? w / 2 : 1; h = h > 1 ? h / 2 : 1;
    }
    return out;
}
void render_bp(u32 reg);
unsigned long long g_tmem_skips;
static TexEnt *get_texture(int map) {
    int o = tex_reg_ofs[map];
    u32 img0 = g_bp[0x88 + o], img3 = g_bp[0x94 + o], tl = g_bp[0x98 + o];
    int w = (img0 & 0x3FF) + 1, h = ((img0 >> 10) & 0x3FF) + 1, fmt = (img0 >> 20) & 0xF;
    u32 addr = gx_ram_addr(img3);
    u32 tlut_addr = (tl & 0x3FF) << 9; int tlut_fmt = (tl >> 10) & 3;
    int ci = fmt >= 8 && fmt <= 10;
    int pre = (g_bp[0x8C + o] >> 21) & 1;
    int nlev = tex_mips_on() && gpu && !pre ? tex_levels(g_bp[0x80 + o], g_bp[0x84 + o], w, h) : 1;
    static __thread u8 *pbuf; static __thread size_t pcap;
    if (pre && gpu) {
        u32 even = (g_bp[0x8C + o] & 0x7FFF) * 32;
        for (int i = 0; i < 16; i++) if (pre_gc[i].on && pre_gc[i].even == even) {
            TexEnt *ct = gcopy_lookup(pre_gc[i].src, w, h, fmt, tlut_addr, tlut_fmt);
            if (ct) { g_tmem_preload_gcopy++; return ct; }

            u32 s60 = g_bp[0x60], s61 = g_bp[0x61], s62 = g_bp[0x62], s63 = g_bp[0x63];
            g_bp[0x60] = pre_gc[i].bp60; g_bp[0x61] = pre_gc[i].bp61; g_bp[0x62] = pre_gc[i].bp62; g_bp[0x63] = pre_gc[i].bp63;
            pre_gc[i].on = 0;
            tmem_preload();
            g_bp[0x60] = s60; g_bp[0x61] = s61; g_bp[0x62] = s62; g_bp[0x63] = s63;
            break;
        }
    }


    int pcopied = 1; u32 tm_lo = 0, tm_hi = 0;
    if (pre) {
        size_t n = tex_src_bytes(w, h, fmt);
        if (n > pcap) { free(pbuf); pbuf = malloc(n); pcap = pbuf ? n : 0; }
        if (!pbuf) return 0;
        u32 ev = (g_bp[0x8C + o] & 0x7FFF) * 32, od = (g_bp[0x90 + o] & 0x7FFF) * 32;
        if (fmt == 6) { tm_lo = ev < od ? ev : od; tm_hi = (ev > od ? ev : od) + (u32)(n / 2); } else { tm_lo = ev; tm_hi = ev + (u32)n; }
        if (tex_hash_fast_on()) pcopied = 0;
        else tmem_preloaded(g_bp[0x8C + o], g_bp[0x90 + o], fmt, pbuf, n);
        addr = PRELOAD_KEY | (g_bp[0x8C + o] & 0x7FFF) << 5;
    }
    #define PRE_COPY() do { if (pre && !pcopied) { tmem_preloaded(g_bp[0x8C + o], g_bp[0x90 + o], fmt, pbuf, tex_src_bytes(w, h, fmt)); pcopied = 1; } } while (0)
    int xy = 0;
    u8 *xclean = 0;
    if (!pre && !ci && xfbtex_on() && (fmt == 4 || fmt == 5 || fmt == 3)) {
        int any = 0; u32 n = (u32)tex_src_bytes(w, h, fmt);
        for (int i = 0; i < 8; i++) if (xfbr[i].len && xfbr[i].w == w && addr < xfbr[i].dst + xfbr[i].len && addr + n > xfbr[i].dst) any = 1;
        if (any) {
            { static int lg = -1; if (lg < 0) lg = getenv("XFB_TEX_LOG") != NULL;
              static u32 la; static unsigned lf, ln;
              if (lg && (la != addr || (unsigned)frame_no - lf > 3)) {
                  unsigned age = 9999; for (int i = 0; i < 8; i++) if (xfbr[i].len && xfbr[i].dst == addr) age = (unsigned)frame_no + 1 - xfbr[i].frame;
                  fprintf(stderr, "[xfbtex] frame %u: bind %08x %dx%d fmt %d starts (buffer shown %u frames ago; %u binds in the run before)\n", (unsigned)frame_no, addr, w, h, fmt, age, ln); ln = 0; }
              la = addr; lf = (unsigned)frame_no; ln++; }
            if (xfbtex_mode == 1 && (xclean = xfb_clean_picture(addr, w, h)) != 0) { xy = 1; nlev = 1; g_xfbtex_binds++; }
            else { if (gpu) gcopy_xfb_flush(addr, n);
                   if (xfbr_hit(addr, n, w)) g_xfbtex_binds++; }
        }
    }
    if (gpu && !pre) { TexEnt *ct = gcopy_lookup(addr, w, h, fmt, tlut_addr, tlut_fmt); if (ct) return ct; }



    static struct { u32 img0, img3, tl; unsigned gen; u32 key[7]; TexEnt *t; int nlev; } last[8];
    if (!xy && last[map].t && last[map].img0 == img0 && last[map].img3 == img3 && last[map].tl == tl && last[map].nlev == nlev &&
        (!(ci || pre) || last[map].gen == tmem_gen) && last[map].t->checked == frame_no &&
        !memcmp(last[map].t->key, last[map].key, sizeof last[map].key) &&
        (pre || !cw_hit(last[map].t->cseq, addr, (u32)tex_src_bytes_lv(w, h, fmt, nlev)))) {
        last[map].t->used = frame_no;
        return last[map].t;
    }
    u32 pal = 0;
    if (ci) {
        u32 n = (fmt == 8 ? 16 : fmt == 9 ? 256 : 16384) * 2, a = tlut_addr & 0xFFFFF;
        if (a + n > sizeof tmem) n = sizeof tmem - a;
        static struct { u32 a, n; unsigned gen; u32 pal; } pm[16];
        unsigned k = (a >> 5 ^ n) & 15;
        if (pm[k].gen == tmem_gen && pm[k].a == a && pm[k].n == n) pal = pm[k].pal;
        else { pal = (u32)fnv64(tmem + a, n, 0x9e3779b97f4a7c15ull) | 1; pm[k].a = a; pm[k].n = n; pm[k].gen = tmem_gen; pm[k].pal = pal; }
    }
    u32 key[7] = {addr, (u32)w, (u32)h, (u32)fmt | (u32)(nlev > 1 ? nlev : 0) << 8 | (u32)(xy == 1) << 16, ci ? tlut_addr : 0, (u32)tlut_fmt, pal};
    TexEnt *hit = texhash_find(key);
    #define REMEMBER(tt) do { last[map].img0 = img0; last[map].img3 = img3; last[map].tl = tl; last[map].gen = tmem_gen; \
        memcpy(last[map].key, key, sizeof key); last[map].t = (tt); last[map].nlev = nlev; } while (0)
    for (TexEnt *t = hit; t; t = 0) {
        int cwh = t->checked == frame_no && !pre && !xy && cw_hit(t->cseq, addr, (u32)tex_src_bytes_lv(w, h, fmt, nlev));
        if (cwh) g_cw_rechecks++;
        if ((t->checked != frame_no || pre || xy) && pre && !xy && !pcopied && tmem_unchanged(t->tgen, tm_lo, tm_hi)) {
            t->checked = frame_no;
            g_tmem_skips++;
        } else
        if (t->checked != frame_no || pre || xy || cwh) {
            t->checked = frame_no; t->cseq = g_cw_seq;
            PRE_COPY();
            if (pre) t->tgen = tmem_gen;
            if (gpu && !pre) efbq_need(addr, (u32)tex_src_bytes_lv(w, h, fmt, nlev));
            u64 hh; PROF_DO(PH_TEXDEC, hh = xy == 1 ? fnv64(xclean, (size_t)w * h * 4, 0xcbf29ce484222325ull) : pre ? fnv64(pbuf, tex_src_bytes(w, h, fmt), 0xcbf29ce484222325ull) : tex_data_hash_lv(addr, w, h, fmt, nlev));
            if (hh != t->hash) {
                free(t->rgba);
                if (pre) { tx_buf = pbuf; tx_base = addr; tx_len = (u32)tex_src_bytes(w, h, fmt); }
                if (xy == 1) { t->rgba = xclean; xclean = 0; } else PROF_DO(PH_TEXDEC, t->rgba = decode_texture_lv(addr, w, h, fmt, tlut_addr, tlut_fmt, nlev));
                tx_buf = 0;
                g_tex_uploads++;
                t->hash = hh;
                t->hd = gpu && !pre && !xy ? hd_lookup(addr, w, h, fmt, ci, tlut_addr) : 0;
                if (!pre && !xy) { g_hd_tlut_fmt = tlut_fmt; g_hd_mipped = ((g_bp[0x80 + o] >> 5) & 3) != 0; hd_dump(addr, w, h, fmt, ci, tlut_addr, t->rgba); }
                TEX_GL_FREE(t);
            }
        }
        t->used = frame_no;
        REMEMBER(t);
        free(xclean);
        return t;
    }
    TexEnt *t;
    int evicted = 0;
    if (ntex_cached < TEXCACHE) t = &texcache[ntex_cached++];
    else {
        t = &texcache[0];
        for (int i = 1; i < TEXCACHE; i++) if (texcache[i].used < t->used) t = &texcache[i];
        free(t->rgba);
        TEX_GL_FREE(t);
        evicted = 1;
        g_tex_evictions++;
        if (t->used == frame_no && !g_tex_thrash_said) {
            g_tex_thrash_said = 1;
            fprintf(stderr, "[tex] texture cache full: %d textures in use within one frame (frame %u) - textures are decoded again "
                    "every frame from here (slow); TEXCACHE in runtime/render.c\n", TEXCACHE, (unsigned)frame_no);
        }
    }
    if (gpu && !pre) efbq_need(addr, (u32)tex_src_bytes_lv(w, h, fmt, nlev));
    memcpy(t->key, key, sizeof key); t->w = w; t->h = h; t->gl = 0; t->hdbytes = 0; t->nlev = nlev;
    if (evicted) texhash_rebuild(); else texhash_add(t);
    REMEMBER(t);
    t->checked = t->used = frame_no;
    PRE_COPY(); t->tgen = pre ? tmem_gen : 0;
    if (pre) { tx_buf = pbuf; tx_base = addr; tx_len = (u32)tex_src_bytes(w, h, fmt); }
    if (xy == 1) { t->hash = fnv64(xclean, (size_t)w * h * 4, 0xcbf29ce484222325ull); t->rgba = xclean; xclean = 0; }
    else
    PROF_DO(PH_TEXDEC, t->hash = pre ? fnv64(pbuf, tex_src_bytes(w, h, fmt), 0xcbf29ce484222325ull) : tex_data_hash_lv(addr, w, h, fmt, nlev);
                       t->rgba = decode_texture_lv(addr, w, h, fmt, tlut_addr, tlut_fmt, nlev));
    tx_buf = 0;
    g_tex_uploads++;
    t->hd = gpu && !pre && !xy ? hd_lookup(addr, w, h, fmt, ci, tlut_addr) : 0;
    if (!pre && !xy) { g_hd_tlut_fmt = tlut_fmt; g_hd_mipped = ((g_bp[0x80 + o] >> 5) & 3) != 0; hd_dump(addr, w, h, fmt, ci, tlut_addr, t->rgba); }

    static const char *texdump = (const char *)1;
    if (texdump == (const char *)1) texdump = getenv("TEXDUMP");
#ifdef NO_PNG
    texdump = 0;
#endif
    if (texdump) {
#ifndef NO_PNG
        char pth[512]; snprintf(pth, sizeof pth, "%s/tex_%08x_%dx%d_f%d.png", texdump, addr, w, h, fmt);
        FILE *f = fopen(pth, "wb");
        if (f) {
            png_structp png = png_create_write_struct(PNG_LIBPNG_VER_STRING, 0, 0, 0);
            png_infop info = png_create_info_struct(png);
            png_init_io(png, f);
            png_set_IHDR(png, info, w, h, 8, PNG_COLOR_TYPE_RGB_ALPHA, PNG_INTERLACE_NONE, PNG_COMPRESSION_TYPE_DEFAULT, PNG_FILTER_TYPE_DEFAULT);
            png_write_info(png, info);
            for (int y = 0; y < h; y++) png_write_row(png, t->rgba + 4 * y * w);
            png_write_end(png, 0); png_destroy_write_struct(&png, &info); fclose(f);
        }
#endif
    }
    return t;
    #undef PRE_COPY
}
static void texcache_flush(void) {
    for (int i = 0; i < ntex_cached; i++) { tex_free_bytes += (u64)texcache[i].w * texcache[i].h * 4; free(texcache[i].rgba); TEX_GL_FREE(&texcache[i]); }
    ntex_cached = 0;
    memset(texhash, 0, sizeof texhash);
}

static int wrap(int c, int size, int mode) {
    if (mode == 1) { c %= size; return c < 0 ? c + size : c; }
    if (mode == 2) { int p = size * 2; c %= p; if (c < 0) c += p; return c < size ? c : p - 1 - c; }
    return clampi(c, 0, size - 1);
}
static TexEnt *bound_tex[8];
static void bind_textures(void) {
    int nstages = ((g_bp[0x00] >> 10) & 15) + 1;
    for (int i = 0; i < 8; i++) bound_tex[i] = 0;
    for (int st = 0; st < nstages; st++) {
        u32 tref = g_bp[0x28 + st / 2] >> ((st & 1) * 12);
        if ((tref >> 6) & 1) { int map = tref & 7; if (!bound_tex[map]) bound_tex[map] = get_texture(map); }
    }
}
static __attribute__((unused)) void sample(int map, float s, float t, u8 out[4]) {
    TexEnt *tx = bound_tex[map] ? bound_tex[map] : (bound_tex[map] = get_texture(map));
    u32 mode = g_bp[0x80 + tex_reg_ofs[map]];
    int ws = mode & 3, wt = (mode >> 2) & 3, linear = (mode >> 4) & 1;
    float fx = s * tx->w - 0.5f, fy = t * tx->h - 0.5f;
    if (!linear) {
        int x = wrap((int)floorf(fx + 0.5f), tx->w, ws), y = wrap((int)floorf(fy + 0.5f), tx->h, wt);
        memcpy(out, tx->rgba + 4 * (y * tx->w + x), 4);
        return;
    }
    int x0 = (int)floorf(fx), y0 = (int)floorf(fy);
    float ax = fx - x0, ay = fy - y0;
    int xa = wrap(x0, tx->w, ws), xb = wrap(x0 + 1, tx->w, ws), ya = wrap(y0, tx->h, wt), yb = wrap(y0 + 1, tx->h, wt);
    const u8 *p00 = tx->rgba + 4 * (ya * tx->w + xa), *p10 = tx->rgba + 4 * (ya * tx->w + xb);
    const u8 *p01 = tx->rgba + 4 * (yb * tx->w + xa), *p11 = tx->rgba + 4 * (yb * tx->w + xb);
    for (int k = 0; k < 4; k++)
        out[k] = (u8)((p00[k] * (1 - ax) + p10[k] * ax) * (1 - ay) + (p01[k] * (1 - ax) + p11[k] * ax) * ay + 0.5f);
}



static int kreg[4][4], creg[4][4];
static void tev_bp_update(u32 reg) {
    if (reg < 0xE0 || reg > 0xE7) return;
    int i = (reg - 0xE0) >> 1, isbg = reg & 1;
    u32 v = g_bp[reg];
    int a = (s32)(v << 21) >> 21, b = (s32)((v >> 12) << 21) >> 21;
    int (*dst)[4] = (v >> 23) & 1 ? kreg : creg;
    if (isbg) { dst[i][2] = a; dst[i][1] = b; } else { dst[i][0] = a; dst[i][3] = b; }
}
static int kconst(int sel, int comp, int is_alpha) {
    static const int fix[8] = {255, 223, 191, 159, 128, 96, 64, 32};
    if (sel < 8) return fix[sel];
    if (!is_alpha && sel >= 0x0C && sel <= 0x0F) return kreg[sel - 0x0C][comp];
    if (sel >= 0x10) { int k = (sel - 0x10) & 3, c = (sel - 0x10) >> 2; return kreg[k][c] & 255; }
    return 0;
}
static void swap_table(int t, int out[4]) {
    u32 a = g_bp[0xF6 + 2 * t], b = g_bp[0xF7 + 2 * t];
    out[0] = a & 3; out[1] = (a >> 2) & 3; out[2] = b & 3; out[3] = (b >> 2) & 3;
}



typedef struct { TexEnt *tx; int ws, wt, linear; } Samp;
typedef struct {
    int map, coord, tex_en, ras_en, chan;
    int sw_r[4], sw_t[4], konst[4], csel[4], asel[4];
    int bias[2], sub[2], clamp[2], scale[2], dest[2];
    float tscl[2];
} Stage;
static struct {
    int nstages, ntex; Stage st[16]; Samp samp[8]; int creg0[4][4];
    int r0, r1, c0, c1, logic;
    int lop;
    int zen, zfunc, zwrite;
    int ztex_op, ztex_type, ztex_bias;
    int ztex_late_only_off;
    int zearly;
    int at_off_zearly;
    int zfreeze;
    int blend, bsub, sf, df, cupd, aupd;
    int fog_type, fog_ortho, fog_bmag, fog_bshift; float fog_a, fog_c; int fog_col[3];
    int fog_range; float fog_rc, fog_k[11];




    int ind_any, nind, ntexgen;
    int iref_map[4], iref_coord[4], iss[4], its[4];
    int imtx[3][2][3], ishift[3];
    u32 icmd[16];
    int su_w[8], su_h[8];
} T;

#define IC_BT(c) ((c) & 3)
#define IC_FMT(c) (((c) >> 2) & 3)
#define IC_BIAS(c) (((c) >> 4) & 7)
#define IC_BS(c) (((c) >> 7) & 3)
#define IC_MID(c) (((c) >> 9) & 15)
#define IC_SW(c) (((c) >> 13) & 7)
#define IC_TW(c) (((c) >> 16) & 7)
#define IC_FB(c) (((c) >> 20) & 1)

int g_xfb_w = 640, g_xfb_h = 480;







static int xfb_scaling = -1;
void render_set_scaling(int m) { xfb_scaling = m; }
void render_xfb_view(int ww, int wh, int *xw, int *xh, int d[4]) {
    static int fit = -1; if (fit < 0) { const char *e = getenv("XFBFIT"); fit = !e || atoi(e); }
    if (xfb_scaling < 0) { const char *e = getenv("SCALING"); xfb_scaling = e && !strcmp(e, "stretch") ? 1 : e && !strcmp(e, "integer") ? 2 : 0; }
    *xw = fit ? g_xfb_w : 640; *xh = fit ? g_xfb_h : 480;
    int an = render_widescreen() ? 16 : 4, ad = render_widescreen() ? 9 : 3;
    int dw = ww, dh = ww * ad / an;
    if (dh > wh) { dh = wh; dw = wh * an / ad; }
    if (xfb_scaling == 1) { dw = ww; dh = wh; }
    if (xfb_scaling == 2) { int bw = an == 16 ? 854 : 640, k = ww / bw < wh / 480 ? ww / bw : wh / 480; if (k >= 1) { dw = bw * k; dh = 480 * k; } }
    int dx = (ww - dw) / 2, dy = (wh - dh) / 2;
    if (*xh < 480) { int sh = dh * *xh / 480; dy += (dh - sh) / 2; dh = sh; }
    d[0] = dx; d[1] = dy; d[2] = dw; d[3] = dh;
}

int render_test_xfb_view(void) {
    int bad = 0, xw, xh, d[4], sw = g_xfb_w, sh = g_xfb_h, keep0 = xfb_scaling;
    xfb_scaling = 0;
    g_xfb_w = 640; g_xfb_h = 480; render_xfb_view(1280, 960, &xw, &xh, d);
    if (xw != 640 || xh != 480 || d[0] != 0 || d[1] != 0 || d[2] != 1280 || d[3] != 960) bad++;
    g_xfb_w = 608; g_xfb_h = 448; render_xfb_view(1280, 960, &xw, &xh, d);
    if (xw != 608 || xh != 448 || d[0] != 0 || d[2] != 1280 || d[3] != 896 || d[1] != 32) bad++;
    g_xfb_w = 640; g_xfb_h = 448; render_xfb_view(1920, 1080, &xw, &xh, d);
    if (xw != 640 || d[2] != 1440 || d[0] != 240 || d[3] != 1008 || d[1] != 36) bad++;

    int keep = xfb_scaling;
    xfb_scaling = 1; g_xfb_w = 640; g_xfb_h = 480; render_xfb_view(1920, 1080, &xw, &xh, d);
    if (d[0] != 0 || d[1] != 0 || d[2] != 1920 || d[3] != 1080) bad++;
    xfb_scaling = 2; render_xfb_view(1920, 1080, &xw, &xh, d);
    if (d[2] != 1280 || d[3] != 960 || d[0] != 320 || d[1] != 60) bad++;
    xfb_scaling = 2; render_xfb_view(600, 400, &xw, &xh, d);
    if (d[2] != 533 || d[3] != 400) bad++;
    (void)keep; xfb_scaling = keep0;
    g_xfb_w = sw; g_xfb_h = sh;
    return bad;
}
static void fog_range_decode(void) {
    T.fog_rc = (float)((int)(g_bp[0xE8] & 0x3FF) - 342);
    T.fog_k[0] = 1.0f;
    for (int i = 0; i < 10; i++) {
        u32 r = g_bp[0xE9 + i / 2];
        T.fog_k[i + 1] = (float)((i & 1) ? ((r >> 12) & 0xFFF) : (r & 0xFFF)) / 256.0f;
}
    static int fl = -1, nfl; if (fl < 0) fl = getenv("FOGLOG") != NULL;
    if (fl && nfl++ < 3) { fprintf(stderr, "[fog] range centre %.0f, factors", T.fog_rc);
        for (int i = 0; i < 11; i++) fprintf(stderr, " %.3f", T.fog_k[i]); fprintf(stderr, "\n"); }
}
static void tri_setup(void) {
    T.nstages = ((g_bp[0x00] >> 10) & 15) + 1;
    T.ntex = g_xf[0x103F] & 15; if (T.ntex > 8) T.ntex = 8;
    memcpy(T.creg0, creg, sizeof creg);
    for (int st = 0; st < T.nstages; st++) {
        Stage *S = &T.st[st];
        u32 tref = g_bp[0x28 + st / 2] >> ((st & 1) * 12);
        S->map = tref & 7; S->coord = (tref >> 3) & 7; S->tex_en = (tref >> 6) & 1; S->chan = (tref >> 7) & 7;
        S->ras_en = S->chan <= 3;
        u32 cenv = g_bp[0xC0 + 2 * st], aenv = g_bp[0xC1 + 2 * st];
        swap_table(aenv & 3, S->sw_r); swap_table((aenv >> 2) & 3, S->sw_t);
        u32 ksel = g_bp[0xF6 + st / 2];
        int kc_sel = (ksel >> ((st & 1) ? 14 : 4)) & 31, ka_sel = (ksel >> ((st & 1) ? 19 : 9)) & 31;
        S->konst[0] = kconst(kc_sel, 0, 0); S->konst[1] = kconst(kc_sel, 1, 0); S->konst[2] = kconst(kc_sel, 2, 0);
        S->konst[3] = kconst(ka_sel, 3, 1);
        if (kc_sel >= 0x10) S->konst[0] = S->konst[1] = S->konst[2] = kconst(kc_sel, 0, 0);
        for (int arg = 0; arg < 4; arg++) {
            S->csel[arg] = (cenv >> (12 - 4 * arg)) & 15;
            S->asel[arg] = (aenv >> (13 - 3 * arg)) & 7;
        }
        for (int pass = 0; pass < 2; pass++) {
            u32 env = pass ? aenv : cenv;
            S->bias[pass] = (env >> 16) & 3; S->sub[pass] = (env >> 18) & 1; S->clamp[pass] = (env >> 19) & 1;
            S->scale[pass] = (env >> 20) & 3; S->dest[pass] = (env >> 22) & 3;
        }
        if (S->tex_en && !bound_tex[S->map]) bound_tex[S->map] = get_texture(S->map);
    }
    T.ind_any = 0;
    for (int st = 0; st < T.nstages; st++) { T.icmd[st] = g_bp[0x10 + st] & 0x1FFFFF; if (T.icmd[st]) T.ind_any = 1; }
    if (T.ind_any) {
        T.nind = (g_bp[0x00] >> 16) & 7; if (T.nind > 4) T.nind = 4;
        T.ntexgen = g_xf[0x103F] & 15;
        u32 iref = g_bp[0x27];
        for (int i = 0; i < 4; i++) {
            T.iref_map[i] = (iref >> (6 * i)) & 7; T.iref_coord[i] = (iref >> (6 * i + 3)) & 7;
            u32 ss = g_bp[0x25 + i / 2] >> ((i & 1) * 8);
            T.iss[i] = ss & 15; T.its[i] = (ss >> 4) & 15;
            if (i < T.nind && !bound_tex[T.iref_map[i]]) bound_tex[T.iref_map[i]] = get_texture(T.iref_map[i]);
        }
        for (int m = 0; m < 3; m++) {
            u32 a = g_bp[0x06 + 3 * m], b = g_bp[0x07 + 3 * m], c = g_bp[0x08 + 3 * m];
            #define S11(v) ((int)((s32)((v) << 21) >> 21))
            T.imtx[m][0][0] = S11(a); T.imtx[m][1][0] = S11(a >> 11);
            T.imtx[m][0][1] = S11(b); T.imtx[m][1][1] = S11(b >> 11);
            T.imtx[m][0][2] = S11(c); T.imtx[m][1][2] = S11(c >> 11);
            #undef S11
            T.ishift[m] = 17 - (int)(((a >> 22) & 3) | ((b >> 22) & 3) << 2 | ((c >> 22) & 3) << 4);
        }
        for (int i = 0; i < 8; i++) { T.su_w[i] = (g_bp[0x30 + 2 * i] & 0xFFFF) + 1; T.su_h[i] = (g_bp[0x31 + 2 * i] & 0xFFFF) + 1; }
    }
    for (int m = 0; m < 8; m++) {
        u32 mode = g_bp[0x80 + tex_reg_ofs[m]];
        T.samp[m] = (Samp){bound_tex[m], mode & 3, (mode >> 2) & 3, (mode >> 4) & 1};
    }






    for (int st = 0; st < T.nstages; st++) {
        Stage *S = &T.st[st];
        S->tscl[0] = S->tscl[1] = 1.0f;
        const TexEnt *tx = T.samp[S->map].tx;
        if (!S->tex_en || !tx || tx->w <= 0 || tx->h <= 0) continue;
        int sw = (int)(g_bp[0x30 + 2 * S->coord] & 0xFFFF) + 1, sh = (int)(g_bp[0x31 + 2 * S->coord] & 0xFFFF) + 1;
        if (sw != tx->w) S->tscl[0] = (float)sw / (float)tx->w;
        if (sh != tx->h) S->tscl[1] = (float)sh / (float)tx->h;
        if (S->tscl[0] != 1.0f || S->tscl[1] != 1.0f) { void hwcov_gxfeat(int); hwcov_gxfeat(15); }
    }
    u32 ac = g_bp[0xF3];
    T.r0 = ac & 255; T.r1 = (ac >> 8) & 255; T.c0 = (ac >> 16) & 7; T.c1 = (ac >> 19) & 7; T.logic = (ac >> 22) & 3;
    u32 zm = g_bp[0x40], cm = g_bp[0x41];
    T.zen = zm & 1; T.zfunc = (zm >> 1) & 7; T.zwrite = (zm >> 4) & 1;




    T.ztex_op = (g_bp[0xF5] >> 2) & 3; T.ztex_type = g_bp[0xF5] & 3; T.ztex_bias = g_bp[0xF4] & 0xFFFFFF;
    if (T.ztex_op == 3) T.ztex_op = 0;







    {   static int zte = -1; if (zte < 0) { const char *e = getenv("ZTEX_EARLY"); zte = e && atoi(e); }
        T.ztex_late_only_off = 0;
        if (T.ztex_op && (g_bp[0x43] >> 6 & 1) && !zte) { T.ztex_op = 0; T.ztex_late_only_off = 1; } }
    T.zfreeze = (g_bp[0x00] >> 19) & 1;
    T.blend = cm & 1; T.bsub = (cm >> 11) & 1; T.sf = (cm >> 8) & 7; T.df = (cm >> 5) & 7;
    T.cupd = (cm >> 3) & 1; T.aupd = (cm >> 4) & 1;






    {   static int lop_on = -1; if (lop_on < 0) { const char *e = getenv("LOGICOP"); lop_on = !e || atoi(e); }
        T.lop = (lop_on && !T.blend && (cm >> 1 & 1)) ? (int)(cm >> 12 & 15) : 3; }











    {   static int zea = -1; if (zea < 0) { const char *e = getenv("ZEARLY_ALPHA"); zea = e ? atoi(e) : 1; }
        T.zearly = zea && (g_bp[0x43] >> 6 & 1) && T.zen && T.zwrite;
        int unseen = (!T.cupd && !T.aupd) || (T.blend && !T.bsub && T.sf == 0 && T.df == 1);
        T.at_off_zearly = 0;
        if (T.zearly && unseen && zea != 2 && !(T.c0 == 7 && T.c1 == 7 && T.logic == 0)) { T.c0 = T.c1 = 7; T.logic = 0; T.at_off_zearly = 1; } }

    static int nofog = -1;
    if (nofog < 0) nofog = getenv("NOFOG") != NULL;
    u32 p0 = g_bp[0xEE], p3 = g_bp[0xF1];
    T.fog_type = nofog ? 0 : (p3 >> 21) & 7;
    T.fog_ortho = (p3 >> 20) & 1;
    T.fog_a = f32x(((p0 >> 19) & 1) << 31 | ((p0 >> 11) & 0xFF) << 23 | (p0 & 0x7FF) << 12);
    T.fog_c = f32x(((p3 >> 19) & 1) << 31 | ((p3 >> 11) & 0xFF) << 23 | (p3 & 0x7FF) << 12);
    T.fog_bmag = g_bp[0xEF] & 0xFFFFFF; T.fog_bshift = g_bp[0xF0] & 31;
    u32 fc = g_bp[0xF2];
    T.fog_col[0] = (fc >> 16) & 255; T.fog_col[1] = (fc >> 8) & 255; T.fog_col[2] = fc & 255;








    static int frange = -1;
    if (frange < 0) frange = !getenv("FOGRANGE") || atoi(getenv("FOGRANGE"));
    T.fog_range = frange && T.fog_type && ((g_bp[0xE8] >> 10) & 1);
    if (T.fog_range) fog_range_decode();
}
static float fog_range_factor(float x) {
    float d = fabsf(x - T.fog_rc) / 32.0f;
    if (d >= 10) return T.fog_k[10];
    int lo = (int)d;
    return T.fog_k[lo] + (T.fog_k[lo + 1] - T.fog_k[lo]) * (d - (float)lo);
}
static inline void apply_fog(float z, u8 c[4], int x) {
    float ze;
    s32 zs = (s32)(z * 16777215.0f);
    if (!T.fog_ortho) {
        s32 den = T.fog_bmag - (zs >> T.fog_bshift);
        ze = den != 0 ? T.fog_a * 16777215.0f / (float)den : 0.0f;
    } else ze = T.fog_a * (zs / 16777215.0f);
    if (T.fog_range) ze *= fog_range_factor((float)x + 0.5f);
    ze -= T.fog_c;
    if (ze < 0) ze = 0; if (ze > 1) ze = 1;
    switch (T.fog_type) {
    case 4: ze = 1 - exp2f(-8 * ze); break;
    case 5: ze = 1 - exp2f(-8 * ze * ze); break;
    case 6: ze = exp2f(-8 * (1 - ze)); break;
    case 7: ze = 1 - ze; ze = exp2f(-8 * ze * ze); break;
    default: break;
    }
    int f = (int)(ze * 256.0f); if (f > 256) f = 256;
    for (int k = 0; k < 3; k++) c[k] = (u8)((c[k] * (256 - f) + T.fog_col[k] * f) >> 8);
}

static inline void sample_s(const Samp *sp, float s, float t, u8 out[4]) {
    const TexEnt *tx = sp->tx;
    float fx = s * tx->w - 0.5f, fy = t * tx->h - 0.5f;
    if (!sp->linear) {
        int x = wrap((int)floorf(fx + 0.5f), tx->w, sp->ws), y = wrap((int)floorf(fy + 0.5f), tx->h, sp->wt);
        memcpy(out, tx->rgba + 4 * (y * tx->w + x), 4);
        return;
    }
    int x0 = (int)floorf(fx), y0 = (int)floorf(fy);
    float ax = fx - x0, ay = fy - y0;
    int xa = wrap(x0, tx->w, sp->ws), xb = wrap(x0 + 1, tx->w, sp->ws), ya = wrap(y0, tx->h, sp->wt), yb = wrap(y0 + 1, tx->h, sp->wt);
    const u8 *p00 = tx->rgba + 4 * (ya * tx->w + xa), *p10 = tx->rgba + 4 * (ya * tx->w + xb);
    const u8 *p01 = tx->rgba + 4 * (yb * tx->w + xa), *p11 = tx->rgba + 4 * (yb * tx->w + xb);
    for (int k = 0; k < 4; k++)
        out[k] = (u8)((p00[k] * (1 - ax) + p10[k] * ax) * (1 - ay) + (p01[k] * (1 - ax) + p11[k] * ax) * ay + 0.5f);
}

static int g_ztex_last[4];


static inline int ztex_texel(int type, const int *t) {
    return type == 0 ? t[3] : type == 1 ? (t[3] << 8 | t[0]) : (t[0] << 16 | t[1] << 8 | t[2]);
}




static inline void samp_texel(const Samp *sp, int x, int y, u8 out[4]) {
    const TexEnt *tx = sp->tx;
    x = wrap(x, tx->w, sp->ws); y = wrap(y, tx->h, sp->wt);
    memcpy(out, tx->rgba + 4 * (y * tx->w + x), 4);
}


static void ind_lookup(const float tc[8][2], int fp[8][2], int itx[4][3]) {
    for (int c = 0; c < 8; c++) { fp[c][0] = (int)(tc[c][0] * T.su_w[c] * 128.0f); fp[c][1] = (int)(tc[c][1] * T.su_h[c] * 128.0f); }
    for (int i = 0; i < T.nind; i++) {
        const Samp *sp = &T.samp[T.iref_map[i]];
        int c = T.iref_coord[i];
        if (!sp->tx) { itx[i][0] = itx[i][1] = itx[i][2] = 0; continue; }
        int u = c < T.ntexgen ? fp[c][0] >> T.iss[i] : 0, v = c < T.ntexgen ? fp[c][1] >> T.its[i] : 0;
        u8 t[4];
        if (!sp->linear) samp_texel(sp, u >> 7, v >> 7, t);
        else sample_s(sp, u / (128.0f * sp->tx->w), v / (128.0f * sp->tx->h), t);
        itx[i][0] = t[3]; itx[i][1] = t[2]; itx[i][2] = t[1];
    }
}

static inline void ind_stage(u32 ic, int coord, int fp[8][2], int itx[4][3], int tevc[2], int *abump) {
    int cc = coord < T.ntexgen ? coord : 0, tr[2] = {0, 0};
    int bt = IC_BT(ic), fmt = IC_FMT(ic), bs = IC_BS(ic), mid = IC_MID(ic);
    if (bt < T.nind) {
        static const int fmask[4] = {255, 31, 15, 7}, amask[4] = {0xF8, 0xE0, 0xF0, 0xF8};
        int crd[3];
        if (bs) *abump = itx[bt][bs - 1] & amask[fmt];
        for (int k = 0; k < 3; k++) {
            crd[k] = itx[bt][k] & fmask[fmt];
            if (IC_BIAS(ic) >> k & 1) crd[k] += fmt == 0 ? -128 : 1;
        }
        int m = -1;
        if (mid >= 1 && mid <= 3) {
            m = mid - 1;
            for (int r = 0; r < 2; r++) tr[r] = (T.imtx[m][r][0] * crd[0] + T.imtx[m][r][1] * crd[1] + T.imtx[m][r][2] * crd[2]) >> 3;
        } else if (mid >= 5 && mid <= 7) {
            m = mid - 5; tr[0] = (fp[cc][0] * crd[0]) >> 8; tr[1] = (fp[cc][1] * crd[0]) >> 8;
        } else if (mid >= 9 && mid <= 11) {
            m = mid - 9; tr[0] = (fp[cc][0] * crd[1]) >> 8; tr[1] = (fp[cc][1] * crd[1]) >> 8;
        }
        if (m >= 0) { int sh = T.ishift[m]; for (int r = 0; r < 2; r++) tr[r] = sh >= 0 ? tr[r] >> sh : (int)((u32)tr[r] << -sh); }
    } else if (bs) *abump = 0;
    int sw = IC_SW(ic), tw = IC_TW(ic), wc[2];
    wc[0] = sw == 0 ? fp[cc][0] : sw >= 6 ? 0 : fp[cc][0] & (((256 >> (sw - 1)) << 7) - 1);
    wc[1] = tw == 0 ? fp[cc][1] : tw >= 6 ? 0 : fp[cc][1] & (((256 >> (tw - 1)) << 7) - 1);
    for (int r = 0; r < 2; r++) {
        int v = (IC_FB(ic) ? tevc[r] : 0) + wc[r] + tr[r];
        tevc[r] = (int)((u32)v << 8) >> 8;
    }
}
static int pw_dbg;
static inline void tev_pixel(const float col[2][4], const float tc[8][2], u8 out[4]) {
    int regs[4][4];
    memcpy(regs, T.creg0, sizeof regs);
    int fp[8][2], itx[4][3], tevc[2] = {0, 0}, abump = 0;
    if (T.ind_any) ind_lookup(tc, fp, itx);
    for (int st = 0; st < T.nstages; st++) {
        const Stage *S = &T.st[st];
        int tex[4] = {255, 255, 255, 255}, ras[4] = {0, 0, 0, 0};
        u32 ic = T.ind_any ? T.icmd[st] : 0;
        if (T.ind_any) ind_stage(ic, S->coord, fp, itx, tevc, &abump);
        if (pw_dbg && T.ind_any) {
            if (st == 0) { fprintf(stderr, "[pixwho]   tc0 %.4f %.4f tc1 %.4f %.4f su0 %dx%d su1 %dx%d itx0 %d %d %d mtx0 %d %d %d / %d %d %d shift %d\n",
                tc[0][0], tc[0][1], tc[1][0], tc[1][1], T.su_w[0], T.su_h[0], T.su_w[1], T.su_h[1], itx[0][0], itx[0][1], itx[0][2],
                T.imtx[0][0][0], T.imtx[0][0][1], T.imtx[0][0][2], T.imtx[0][1][0], T.imtx[0][1][1], T.imtx[0][1][2], T.ishift[0]); }
            fprintf(stderr, "[pixwho]   stage %d: icmd %06x coord %d map %d -> texel %d,%d (tex %dx%d)\n", st, ic, S->coord, S->map,
                tevc[0] >> 7, tevc[1] >> 7, T.samp[S->map].tx ? T.samp[S->map].tx->w : 0, T.samp[S->map].tx ? T.samp[S->map].tx->h : 0);
        }
        if (S->tex_en && T.samp[S->map].tx) {
            u8 t[4];
            if (ic) { const Samp *sp = &T.samp[S->map];
                      if (!sp->linear) samp_texel(sp, tevc[0] >> 7, tevc[1] >> 7, t);
                      else sample_s(sp, tevc[0] / (128.0f * sp->tx->w), tevc[1] / (128.0f * sp->tx->h), t); }
            else sample_s(&T.samp[S->map], tc[S->coord][0] * S->tscl[0], tc[S->coord][1] * S->tscl[1], t);
            for (int k = 0; k < 4; k++) tex[k] = t[S->sw_t[k]];
            memcpy(g_ztex_last, tex, sizeof tex);
        }
        if (S->ras_en) {
            int c = S->chan & 1; int rc[4];
            for (int k = 0; k < 4; k++) rc[k] = (int)col[c][k];
            for (int k = 0; k < 4; k++) ras[k] = rc[S->sw_r[k]];
        } else if (S->chan == 5 || S->chan == 6) {
            int rc[4] = {0, 0, 0, S->chan == 6 ? abump | abump >> 5 : abump};
            for (int k = 0; k < 4; k++) ras[k] = rc[S->sw_r[k]];
        }
        int cin[4][3];
        for (int arg = 0; arg < 4; arg++) {
            const int *v3; int one;
            switch (S->csel[arg]) {
            case 0: v3 = regs[0]; break; case 2: v3 = regs[1]; break; case 4: v3 = regs[2]; break; case 6: v3 = regs[3]; break;
            case 8: v3 = tex; break; case 10: v3 = ras; break; case 14: v3 = S->konst; break;
            case 1: one = regs[0][3]; goto rep; case 3: one = regs[1][3]; goto rep; case 5: one = regs[2][3]; goto rep;
            case 7: one = regs[3][3]; goto rep; case 9: one = tex[3]; goto rep; case 11: one = ras[3]; goto rep;
            case 12: one = 255; goto rep; case 13: one = 128; goto rep;
            default: one = 0;
            rep: cin[arg][0] = cin[arg][1] = cin[arg][2] = one; continue;
            }
            cin[arg][0] = v3[0]; cin[arg][1] = v3[1]; cin[arg][2] = v3[2];
        }
        int ain[4];
        for (int arg = 0; arg < 4; arg++) {
            switch (S->asel[arg]) {
            case 0: ain[arg] = regs[0][3]; break; case 1: ain[arg] = regs[1][3]; break;
            case 2: ain[arg] = regs[2][3]; break; case 3: ain[arg] = regs[3][3]; break;
            case 4: ain[arg] = tex[3]; break; case 5: ain[arg] = ras[3]; break;
            case 6: ain[arg] = S->konst[3]; break; default: ain[arg] = 0;
            }
        }
        static const int scale_num[4] = {1, 2, 4, 1}, scale_den[4] = {1, 1, 1, 2};
        for (int pass = 0; pass < 2; pass++) {
            int bias = S->bias[pass], sub = S->sub[pass], clamp = S->clamp[pass], scale = S->scale[pass], dest = S->dest[pass];
            int ncomp = pass ? 1 : 3;
            for (int k = 0; k < ncomp; k++) {
                int a, b, c, d;
                if (pass) { a = ain[0] & 255; b = ain[1] & 255; c = ain[2] & 255; d = ain[3]; }
                else { a = cin[0][k] & 255; b = cin[1][k] & 255; c = cin[2][k] & 255; d = cin[3][k]; }
                int r;
                if (bias == 3) {



                    int cmp;
                    if (scale == 3) cmp = sub ? (a == b) : (a > b);
                    else {
                        int pa = cin[0][0] & 255, pb = cin[1][0] & 255;
                        if (scale >= 1) { pa |= (cin[0][1] & 255) << 8; pb |= (cin[1][1] & 255) << 8; }
                        if (scale == 2) { pa |= (cin[0][2] & 255) << 16; pb |= (cin[1][2] & 255) << 16; }
                        cmp = sub ? (pa == pb) : (pa > pb);
                    }
                    r = d + (cmp ? c : 0);
                } else {
                    int cc = c + (c >> 7);
                    int lerp = (a * (256 - cc) + b * cc) >> 8;
                    r = sub ? d - lerp : d + lerp;
                    r += bias == 1 ? 128 : bias == 2 ? -128 : 0;
                    r = r * scale_num[scale] / scale_den[scale];
                }
                r = clamp ? clampi(r, 0, 255) : clampi(r, -1024, 1023);
                if (pass) regs[dest][3] = r; else regs[dest][k] = r;
            }
        }
    }
    for (int k = 0; k < 4; k++) out[k] = (u8)clampi(regs[0][k], 0, 255);
}


static inline int alpha_test(int a) {
    #define CMP(c, r) ((c) == 0 ? 0 : (c) == 1 ? a < r : (c) == 2 ? a == r : (c) == 3 ? a <= r : (c) == 4 ? a > r : (c) == 5 ? a != r : (c) == 6 ? a >= r : 1)
    int t0 = CMP(T.c0, T.r0), t1 = CMP(T.c1, T.r1);
    switch (T.logic) { case 0: return t0 && t1; case 1: return t0 || t1; case 2: return t0 != t1; default: return t0 == t1; }
}
static inline int zcompare(float z, float zb, int func) {
    switch (func) { case 0: return 0; case 1: return z < zb; case 2: return z == zb; case 3: return z <= zb;
                    case 4: return z > zb; case 5: return z != zb; case 6: return z >= zb; default: return 1; }
}
static inline float blend_factor(int f, int is_dst, const u8 *src, const u8 *dst, int k) {
    switch (f) {
    case 0: return 0; case 1: return 1;
    case 2: return is_dst ? src[k] / 255.f : dst[k] / 255.f;
    case 3: return 1 - (is_dst ? src[k] / 255.f : dst[k] / 255.f);
    case 4: return src[3] / 255.f; case 5: return 1 - src[3] / 255.f;
    case 6: return dst[3] / 255.f; default: return 1 - dst[3] / 255.f;
    }
}
static int dl_idx;
static unsigned pd_tested, pd_zfail, fr_draws, fr_hidden;
static int frame_no_hc(void);
static void hidden_check(void) {
    if (fr_draws >= 20 && fr_hidden * 10 >= fr_draws * 9) {
        static int nh; if (nh++ < 3)
            fprintf(stderr, "[render] HIDDEN: %u of %u draws in frame %d failed the depth test on every pixel - a depth "
                    "clear at the near plane? (z texture / erase quad; 02 #118 #230)\n", fr_hidden, fr_draws, frame_no_hc());
    }
    fr_draws = fr_hidden = 0; pd_tested = pd_zfail = 0;
}


u8 logic_op(int op, u8 s, u8 d) {
    switch (op & 15) {
    case 0: return 0;            case 1: return s & d;          case 2: return s & (u8)~d;    case 3: return s;
    case 4: return (u8)~s & d;   case 5: return d;              case 6: return s ^ d;         case 7: return s | d;
    case 8: return (u8)~(s | d); case 9: return (u8)~(s ^ d);   case 10: return (u8)~d;       case 11: return s | (u8)~d;
    case 12: return (u8)~s;      case 13: return (u8)~s | d;    case 14: return (u8)~(s & d); default: return 255;
    }
}






extern u32 g_draws_top;
static u8 (*wsmap)[EFB_W]; static u16 (*wsid)[EFB_W]; static u32 *wsn; static int wsmap_on = -1;
#define WSID_N 65536
static inline void wsmap_mark(int x, int y) {
    if (wsmap_on < 0) { wsmap_on = getenv("WS_MAP") != NULL;
        if (wsmap_on) { wsmap = calloc(EFB_H, EFB_W); wsid = calloc(EFB_H, sizeof *wsid); wsn = calloc(WSID_N, 4); }
        if (!wsmap || !wsid || !wsn) wsmap_on = 0; }
    if (!wsmap_on) return;
    u8 b = g_xf[0x1026] ? 2 : g_ws_fill ? 4 : 1;
    wsmap[y][x] |= b;
    if (b == 2) { u32 id = g_draws_top % WSID_N; if (!id) id = 1; if (wsid[y][x] != id) { wsid[y][x] = (u16)id; wsn[id]++; } }
}
static void wsmap_cleared(int x0, int y0, int w, int h) {
    if (!wsmap) return;
    for (int y = y0; y < y0 + h && y < EFB_H; y++) memset(&wsmap[y][x0], 0, (size_t)(x0 + w <= EFB_W ? w : EFB_W - x0));
}
static void wsmap_write(int w, int h) {
    const char *p = getenv("WS_MAP"); if (!p || !wsmap) return;
    FILE *f = fopen(p, "wb"); if (!f) return;
    fprintf(f, "P5\n%d %d\n255\n", w, h);
    u32 drawn = 0;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) drawn += wsmap[y][x] != 0;
    for (int y = 0; y < h; y++) {
        u8 row[EFB_W];
        for (int x = 0; x < w; x++) {
            u16 id = wsid[y][x]; row[x] = wsmap[y][x];
            if ((row[x] & 2) && id && wsn[id] * 10 < drawn * 9) row[x] |= 16;
        }
        fwrite(row, 1, w, f);
    }
    fclose(f);
}
static inline void write_pixel(int x, int y, float z, const u8 c_in[4]) {
    pd_tested++;
    if (drawlog) dl.tested++;
    if (!alpha_test(c_in[3])) {
        if (T.zearly) {
            if (!zcompare(z, zbuf[y][x], T.zfunc)) { pd_zfail++; if (drawlog) dl.zfail++; return; }
            zbuf[y][x] = z;
        }
        if (drawlog) dl.afail++; return; }
    u8 c[4] = {c_in[0], c_in[1], c_in[2], c_in[3]};
    if (T.fog_type) apply_fog(z, c, x);
    if (T.zen) {
        if (!zcompare(z, zbuf[y][x], T.zfunc)) { pd_zfail++; if (drawlog) dl.zfail++; return; }
        if (T.zwrite) zbuf[y][x] = z;
    }
    u8 *d = efb[y][x];
    u8 o[4];
    if (T.blend) {
        for (int k = 0; k < 4; k++) {
            float v = T.bsub ? d[k] - c[k] : c[k] * blend_factor(T.sf, 0, c, d, k) + d[k] * blend_factor(T.df, 1, c, d, k);
            o[k] = (u8)clampi((int)(v + 0.5f), 0, 255);
        }
    } else if (T.lop != 3) {
        for (int k = 0; k < 4; k++) o[k] = logic_op(T.lop, c[k], d[k]);
    } else memcpy(o, c, 4);
    if (T.cupd) { d[0] = o[0]; d[1] = o[1]; d[2] = o[2]; wsmap_mark(x, y); }



    if (T.aupd) d[3] = (g_bp[0x42] >> 8) & 1 ? (u8)(g_bp[0x42] & 0xFF) : o[3];
    {

        static int px = -2, py;
        if (px == -2) { const char *e = getenv("PIXWHO"); px = -1; if (e) sscanf(e, "%d,%d", &px, &py); }
        if (x == px && y == py)
            fprintf(stderr, "[pixwho] draw %d: tev %3d %3d %3d a%3d -> efb %3d %3d %3d a%3d%s\n", dl_idx + 1, c[0], c[1], c[2], c[3],
                    d[0], d[1], d[2], d[3], T.blend ? " (blended)" : "");
    }
    n_pixels++;
    if (drawlog) { dl.written++; dl.sum[0] += c[0]; dl.sum[1] += c[1]; dl.sum[2] += c[2]; }
}






static struct { float dfdx, dfdy, f0; int valid; } zslope;
static int zfreeze_seen;
unsigned long long g_zfreeze_draws;


static struct { u8 raw[3 * 256]; u32 vsz; VLoad L; int have; } zref;
unsigned long long g_zslope_calls;
static void zslope_from_last3(const u8 *data, u32 vsz, u32 n, const VLoad *L) {
    g_zslope_calls++;
    float o[3][3];
    float wd = f32x(g_xf[0x101A]), ht = f32x(g_xf[0x101B]), zr = f32x(g_xf[0x101C]);
    float xo = f32x(g_xf[0x101D]), yo = f32x(g_xf[0x101E]), fz = f32x(g_xf[0x101F]);
    int sofs_x = (int)(g_bp[0x59] & 0x3FF) * 2 - 342, sofs_y = (int)((g_bp[0x59] >> 10) & 0x3FF) * 2 - 342;
    for (int i = 0; i < 3; i++) {




        Vtx v;
        decode_pos(data + (size_t)(n - 3 + i) * vsz, L, &v);
        float e[3], c[4];
        xform_pos(&v, e); project(e, c);
        if (c[3] == 0) return;
        float iw = 1.0f / c[3];
        o[i][0] = c[0] * iw * wd + xo - 342 - sofs_x;
        o[i][1] = c[1] * iw * ht + yo - 342 - sofs_y;
        o[i][2] = (c[2] * iw * zr + fz) / 16777215.f;
    }
    float dx31 = o[2][0] - o[0][0], dx12 = o[0][0] - o[1][0], dy12 = o[0][1] - o[1][1], dy31 = o[2][1] - o[0][1];
    float DF31 = o[2][2] - o[0][2], DF21 = o[1][2] - o[0][2];
    float a = DF31 * -dy12 - DF21 * dy31, b = dx31 * DF21 + dx12 * DF31, cc = -dx12 * dy31 - dx31 * -dy12;
    if (cc == 0) return;
    zslope.dfdx = -a / cc; zslope.dfdy = -b / cc;
    zslope.f0 = o[0][2] - (o[0][0] * zslope.dfdx + o[0][1] * zslope.dfdy);
    zslope.valid = 1;
}


static inline void tc_pixel(const SVtx *a, const SVtx *b, const SVtx *c, float w0, float w1, float w2, float rw, int ntex,
                            const int tproj[8], float tc[8][2]) {
    for (int i = 0; i < ntex; i++) for (int k = 0; k < 2; k++)
        tc[i][k] = (w0 * a->tc[i][k] + w1 * b->tc[i][k] + w2 * c->tc[i][k]) * rw;
    for (int i = 0; i < ntex; i++) if (tproj[i]) {
        float q = (w0 * a->tc[i][2] + w1 * b->tc[i][2] + w2 * c->tc[i][2]) * rw;
        if (q != 0) { tc[i][0] /= q; tc[i][1] /= q; }
    }
}
static void tc_proj_flags(const SVtx *a, const SVtx *b, const SVtx *c, int tproj[8]) {
    for (int i = 0; i < 8; i++) tproj[i] = a->tc[i][2] != a->w || b->tc[i][2] != b->w || c->tc[i][2] != c->w;
}
static void raster_tri(const SVtx *a, const SVtx *b, const SVtx *c) {

    int cull = (g_bp[0x00] >> 14) & 3;
    float area = (b->x - a->x) * (c->y - a->y) - (c->x - a->x) * (b->y - a->y);
    if (area == 0) return;
    if (cull == 3) return;

    if (cull == 1 && area < 0) return;
    if (cull == 2 && area > 0) return;
    n_tris++;
    if (drawlog) dl.tris++;

    int sx0, sy0, sx1, sy1; scissor_efb(&sx0, &sy0, &sx1, &sy1);
    int minx = (int)floorf(fminf(a->x, fminf(b->x, c->x))), maxx = (int)ceilf(fmaxf(a->x, fmaxf(b->x, c->x)));
    int miny = (int)floorf(fminf(a->y, fminf(b->y, c->y))), maxy = (int)ceilf(fmaxf(a->y, fmaxf(b->y, c->y)));
    minx = clampi(minx, clampi(sx0, 0, EFB_W - 1), EFB_W - 1); maxx = clampi(maxx, 0, clampi(sx1, 0, EFB_W - 1));
    miny = clampi(miny, clampi(sy0, 0, EFB_H - 1), EFB_H - 1); maxy = clampi(maxy, 0, clampi(sy1, 0, EFB_H - 1));
    if (minx > maxx || miny > maxy) return;
    bind_textures();
    tri_setup();
    int ntex = T.ntex, tproj[8];
    tc_proj_flags(a, b, c, tproj);
    float inv = 1.0f / area;
    for (int y = miny; y <= maxy; y++) {
        float py = y + 0.5f;
        for (int x = minx; x <= maxx; x++) {
            float px = x + 0.5f;
            float w0 = ((b->x - px) * (c->y - py) - (c->x - px) * (b->y - py)) * inv;
            float w1 = ((c->x - px) * (a->y - py) - (a->x - px) * (c->y - py)) * inv;
            float w2 = 1 - w0 - w1;
            if (w0 < 0 || w1 < 0 || w2 < 0) continue;
            float iw = w0 * a->w + w1 * b->w + w2 * c->w;
            float rw = 1.0f / iw;
            float z = w0 * a->z + w1 * b->z + w2 * c->z;
            if (T.zfreeze && zslope.valid) z = fminf(fmaxf(zslope.f0 + zslope.dfdx * px + zslope.dfdy * py, 0.0f), 1.0f);
            float col[2][4], tc[8][2];
            for (int ch = 0; ch < 2; ch++) for (int k = 0; k < 4; k++)
                col[ch][k] = (w0 * a->col[ch][k] + w1 * b->col[ch][k] + w2 * c->col[ch][k]) * rw;
            tc_pixel(a, b, c, w0, w1, w2, rw, ntex, tproj, tc);
            u8 out[4];
            { static int px = -2, py; if (px == -2) { const char *e = getenv("PIXWHO"); px = -1; if (e) sscanf(e, "%d,%d", &px, &py); }
              pw_dbg = x == px && y == py; }
            tev_pixel((const float (*)[4])col, (const float (*)[2])tc, out);
            if (T.ztex_op) {
                const int *t = g_ztex_last;






                int zt = ztex_texel(T.ztex_type, t);
                long long zi = (long long)zt + T.ztex_bias + (T.ztex_op == 1 ? (long long)(z * 16777215.f + 0.5f) : 0);
                if (zi < 0) zi = 0; if (zi > 0xFFFFFF) zi = 0xFFFFFF;
                z = (float)zi / 16777215.f;
            }
            write_pixel(x, y, z, out);
        }
    }
}


#define MAXV 0x10000
#include "gl_api.h"
#include "autoscale.inc"
static void gpuprof_mark(int kind, u32 tris); static void gpuprof_frame_end(void);
static void gpuprof_submitted(void);
#include "render_gl.inc"
#include "render_vk.inc"
#include "gpuprof.inc"
static void gl_units_unbind(unsigned id);
static void gpu_free_texture(unsigned id) { if (gpu) { VK_HOOK(vkr_free_texture(id); return); glDeleteTextures(1, &id); gl_units_unbind(id); } }

static void write_png(const char *path, int w, int h);
static int dl_idx;
static CVtx cv[];
unsigned long long g_null_vtx;
static void drawlog_line(int op, u32 n) {
    int idx = ++dl_idx;
    {
        static int vd = -2; if (vd == -2) vd = getenv("DRAWLOG_VTX") ? atoi(getenv("DRAWLOG_VTX")) : -1;
        if (idx == vd) for (u32 i = 0; i < n && i < 4096; i++) { const float *c = cv[i].c; float iw = c[3] != 0 ? 1.0f / c[3] : 0;
            fprintf(stderr, "   v%-4u clip %12.4f %12.4f %12.4f %12.4f | ndc %9.3f %9.3f %9.3f\n", i, c[0], c[1], c[2], c[3], c[0] * iw, c[1] * iw, c[2] * iw); }
    }

    static int snap = -2;
    if (snap == -2) snap = getenv("DRAW_SNAP") ? atoi(getenv("DRAW_SNAP")) : 0;
    if (snap > 0 && idx % snap == 0) { char pth[64]; snprintf(pth, sizeof pth, "snap_%05d.png", idx); write_png(pth, EFB_W, 480); }
    if (!dl.tris) { memset(&dl, 0, sizeof dl); return; }
    TexEnt *t0 = bound_tex[T.st[0].map];
    fprintf(stderr, "[draw %4d] op %02x n %4u tris %4u | px %6llu afail %6llu zfail %6llu wr %6llu avg %3llu %3llu %3llu | "
            "st %d tex0 %s%dx%d fmt %u | chan %08x mat %08x amb %08x | c0 %x%x%x%x a0 %x%x%x%x | z %d%d%d blend %d %d/%d cm %03x%s\n",
            idx, op, n, dl.tris, dl.tested, dl.afail, dl.zfail, dl.written,
            dl.written ? dl.sum[0] / dl.written : 0, dl.written ? dl.sum[1] / dl.written : 0, dl.written ? dl.sum[2] / dl.written : 0,
            T.nstages, T.st[0].tex_en ? "" : "(off)", t0 ? t0->w : 0, t0 ? t0->h : 0,
            (g_bp[0x88 + tex_reg_ofs[T.st[0].map]] >> 20) & 15,
            g_xf[0x100E], g_xf[0x100C], g_xf[0x100A],
            T.st[0].csel[0], T.st[0].csel[1], T.st[0].csel[2], T.st[0].csel[3],
            T.st[0].asel[0], T.st[0].asel[1], T.st[0].asel[2], T.st[0].asel[3],
            T.zen, T.zfunc, T.zwrite, T.blend, T.sf, T.df, g_bp[0x41] & 0xFFF, (T.cupd || T.aupd) ? "" : " NOCOLOR");
    if (T.ind_any) {
        int n = 0; for (int st = 0; st < T.nstages; st++) n += T.icmd[st] != 0;
        fprintf(stderr, "   indirect: %d of %d stage(s) with a command, %d indirect lookup(s) (genmode)\n", n, T.nstages, T.nind);
    }
    static int detail = -2;
    if (detail == -2) detail = getenv("DRAWLOG_DETAIL") ? atoi(getenv("DRAWLOG_DETAIL")) : -1;
    if (idx == detail) {
        for (int st = 0; st < T.nstages; st++) {
            const Stage *S = &T.st[st];
            fprintf(stderr, "   stage %d: map %d coord %d tex %d chan %d | csel %d %d %d %d asel %d %d %d %d | konst %d %d %d %d | "
                    "bias %d/%d sub %d/%d clamp %d/%d scale %d/%d dest %d/%d | ksel reg %06x\n", st, S->map, S->coord, S->tex_en,
                    S->chan, S->csel[0], S->csel[1], S->csel[2], S->csel[3], S->asel[0], S->asel[1], S->asel[2], S->asel[3],
                    S->konst[0], S->konst[1], S->konst[2], S->konst[3], S->bias[0], S->bias[1], S->sub[0], S->sub[1],
                    S->clamp[0], S->clamp[1], S->scale[0], S->scale[1], S->dest[0], S->dest[1], g_bp[0xF6 + st / 2]);
            fprintf(stderr, "      swap ras %d%d%d%d tex %d%d%d%d  cenv %06x aenv %06x tref %06x\n", S->sw_r[0], S->sw_r[1], S->sw_r[2],
                    S->sw_r[3], S->sw_t[0], S->sw_t[1], S->sw_t[2], S->sw_t[3], g_bp[0xC0 + 2 * st], g_bp[0xC1 + 2 * st], g_bp[0x28 + st / 2]);
        }
        fprintf(stderr, "   texmode0 %06x mode1 %06x image0 %06x image3 %06x | texgen0 %08x | fog %06x %06x %06x %06x %06x\n",
                g_bp[0x80], g_bp[0x84], g_bp[0x88], g_bp[0x94], g_xf[0x1040], g_bp[0xEE], g_bp[0xEF], g_bp[0xF0], g_bp[0xF1], g_bp[0xF2]);
        if (((g_bp[0x00] >> 16) & 7) || g_bp[0x10] || g_bp[0x11] || g_bp[0x12] || g_bp[0x13]) {
            fprintf(stderr, "   indirect: stages %u iref(27) %06x ss(25/26) %06x %06x | mtx(06-0E)", (g_bp[0x00] >> 16) & 7,
                    g_bp[0x27], g_bp[0x25], g_bp[0x26]);
            for (int r = 0x06; r <= 0x0E; r++) fprintf(stderr, " %06x", g_bp[r]);
            fprintf(stderr, " | cmd(10-1F)");
            for (int r = 0; r < T.nstages; r++) fprintf(stderr, " %06x", g_bp[0x10 + r]);
            fprintf(stderr, " | su size(30-3F)");
            for (int r = 0; r < 8; r++) fprintf(stderr, " %03x/%03x", g_bp[0x30 + 2 * r] & 0xFFFF, g_bp[0x31 + 2 * r] & 0xFFFF);
            fprintf(stderr, "\n");
        }
        fprintf(stderr, "   creg1 %d,%d,%d,%d creg2 %d,%d,%d,%d creg3 %d,%d,%d,%d (signed 11-bit: games load negatives to subtract)\n",
                creg[1][0], creg[1][1], creg[1][2], creg[1][3], creg[2][0], creg[2][1], creg[2][2], creg[2][3],
                creg[3][0], creg[3][1], creg[3][2], creg[3][3]);
        fprintf(stderr, "   kreg %d,%d,%d,%d | %d,%d,%d,%d | %d,%d,%d,%d | %d,%d,%d,%d   creg0 %d,%d,%d,%d\n",
                kreg[0][0], kreg[0][1], kreg[0][2], kreg[0][3], kreg[1][0], kreg[1][1], kreg[1][2], kreg[1][3],
                kreg[2][0], kreg[2][1], kreg[2][2], kreg[2][3], kreg[3][0], kreg[3][1], kreg[3][2], kreg[3][3],
                creg[0][0], creg[0][1], creg[0][2], creg[0][3]);
        fprintf(stderr, "   scissor TL %06x BR %06x offset %06x (BP 20/21/59)\n", g_bp[0x20], g_bp[0x21], g_bp[0x59]);
        fprintf(stderr, "   alpha test %06x zmode %06x cmode0 %06x cmode1 %06x genmode %06x pe_ctrl(43) %06x ztex(F4/F5) %06x %06x | BP E0-E7:",
                g_bp[0xF3], g_bp[0x40], g_bp[0x41], g_bp[0x42], g_bp[0x00], g_bp[0x43], g_bp[0xF4], g_bp[0xF5]);
        for (int r = 0xE0; r <= 0xE7; r++) fprintf(stderr, " %06x", g_bp[r]);
        { float pr[7], vp[6];
          for (int k = 0; k < 7; k++) memcpy(&pr[k], &g_xf[0x1020 + k], 4);
          for (int k = 0; k < 6; k++) memcpy(&vp[k], &g_xf[0x101A + k], 4);
          fprintf(stderr, "\n   projection %g %g %g %g %g %g type %u | viewport w %g h %g z %g x %g y %g far %g",
                  pr[0], pr[1], pr[2], pr[3], pr[4], pr[5], g_xf[0x1026], vp[0], vp[1], vp[2], vp[3], vp[4], vp[5]); }
        fprintf(stderr, "\n   XF chan: ctl %08x %08x alpha ctl %08x %08x mat %08x %08x amb %08x %08x numchan %u numtex %u\n",
                g_xf[0x100E], g_xf[0x100F], g_xf[0x1010], g_xf[0x1011], g_xf[0x100C], g_xf[0x100D], g_xf[0x100A], g_xf[0x100B],
                g_xf[0x1009], g_xf[0x103F]);
    }
    memset(&dl, 0, sizeof dl);
}



static float clip_dist(const CVtx *v, int plane) { return plane == 0 ? v->c[2] + v->c[3] : v->c[3] - 1e-5f; }
static int clip_poly(const CVtx *in, int n, CVtx *out, int plane) {
    int m = 0;
    for (int i = 0; i < n; i++) {
        const CVtx *a = &in[i], *b = &in[(i + 1) % n];
        float da = clip_dist(a, plane), db = clip_dist(b, plane);
        if (da >= 0) out[m++] = *a;
        if ((da >= 0) != (db >= 0)) {
            float t = da / (da - db);
            const float *fa = (const float *)a, *fb = (const float *)b;
            float *fo = (float *)&out[m++];
            for (unsigned k = 0; k < sizeof(CVtx) / sizeof(float); k++) fo[k] = fa[k] + (fb[k] - fa[k]) * t;
        }
    }
    return m;
}
static void clip_tri(const CVtx *a, const CVtx *b, const CVtx *c) {
    SVtx sv3[8];
    if (clip_dist(a, 0) >= 0 && clip_dist(b, 0) >= 0 && clip_dist(c, 0) >= 0 &&
        clip_dist(a, 1) >= 0 && clip_dist(b, 1) >= 0 && clip_dist(c, 1) >= 0) {
        clip_to_screen(a, &sv3[0]); clip_to_screen(b, &sv3[1]); clip_to_screen(c, &sv3[2]);
        raster_tri(&sv3[0], &sv3[1], &sv3[2]);
        return;
    }
    CVtx p0[8] = {*a, *b, *c}, p1[8];
    int n = clip_poly(p0, 3, p1, 0);
    if (n < 3) return;
    n = clip_poly(p1, n, p0, 1);
    if (n < 3) return;
    for (int i = 0; i < n; i++) clip_to_screen(&p0[i], &sv3[i]);
    for (int i = 1; i + 1 < n; i++) raster_tri(&sv3[0], &sv3[i], &sv3[i + 1]);
}

#include "mdump.inc"
static CVtx cv[MAXV];
unsigned g_pos_comps, g_pos_bad;

void garbage_report(int frame1, int draw, unsigned bad, unsigned comps, u32 arr) {
    if (comps < 24 || bad * 10 < comps) return;
    static int nrep; static unsigned long long nbad_draws;
    nbad_draws++;
    if (nrep++ < 5)
        fprintf(stderr, "[render] GARBAGE vertex data: frame %d draw #%d: %u of %u float position values are impossible "
                "(denormal/NaN/huge) - the array at %08x is probably not vertex data (02 #102)%s\n", frame1,
                draw, bad, comps, arr, nrep == 5 ? "; further draws counted silently" : "");
}







static double geo_frame, geo_draw_max; static int geo_draw_max_idx, geo_draw_idx;
static double tri_screens(const CVtx *a, const CVtx *b, const CVtx *c) {
    if (a->c[3] <= 1e-6f || b->c[3] <= 1e-6f || c->c[3] <= 1e-6f) return 0;
    double ax = a->c[0] / a->c[3], ay = a->c[1] / a->c[3], bx = b->c[0] / b->c[3], by = b->c[1] / b->c[3];
    double cx = c->c[0] / c->c[3], cy = c->c[1] / c->c[3];
    double area = fabs((bx - ax) * (cy - ay) - (cx - ax) * (by - ay)) * 0.5 / 4.0;
    double x0 = fmin(ax, fmin(bx, cx)), x1 = fmax(ax, fmax(bx, cx)), y0 = fmin(ay, fmin(by, cy)), y1 = fmax(ay, fmax(by, cy));
    x0 = fmax(x0, -1); y0 = fmax(y0, -1); x1 = fmin(x1, 1); y1 = fmin(y1, 1);
    if (x1 <= x0 || y1 <= y0) return 0;
    double box = (x1 - x0) * (y1 - y0) / 4.0;
    return area < box ? area : box;
}
static void geo_frame_end(int frame) {
    static int stats = -1;
    if (stats < 0) stats = getenv("GEOM_STATS") != NULL;
    if (stats) fprintf(stderr, "[geom] frame %d: %.1f screens of triangles (largest draw #%d: %.1f)\n", frame, geo_frame,
                       geo_draw_max_idx, geo_draw_max);
    geo_frame = geo_draw_max = 0; geo_draw_idx = 0;
}




#include <time.h>
#ifdef _WIN32


#include <windows.h>
static double perf_now(void) { static double inv; LARGE_INTEGER c; if (!inv) { LARGE_INTEGER f; QueryPerformanceFrequency(&f); inv = 1.0 / f.QuadPart; }
                               QueryPerformanceCounter(&c); return c.QuadPart * inv; }
#else
static double perf_now(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec * 1e-9; }
#endif
double g_perf_prim_total, g_perf_present_total;
static double perf_prim, perf_present, perf_t0; static int perf_frames; static unsigned perf_vi0;
static unsigned long long perf_draws0, perf_prims0, perf_tex0, perf_idle0, perf_all0, perf_under0;
extern unsigned long long g_audio_underruns;
extern volatile unsigned long long g_idle_samples, g_all_samples;
extern unsigned g_vi_fields;
extern unsigned long long g_gpu_draws, g_gpu_prims, g_gpu_dual_states;
#ifndef _WIN32
void pf_perf_note(char *out, int max, double dt) __attribute__((weak));
void pf_mmw_note(char *out, int max, double dt) __attribute__((weak));
#else
void pf_perf_note(char *out, int max, double dt);
void pf_mmw_note(char *out, int max, double dt);
#endif





#ifndef _WIN32
extern unsigned long long g_dvd_bytes __attribute__((weak));
#else
extern unsigned long long g_dvd_bytes;
#endif
int shot_mark_kind(int sound);
unsigned long long g_auto_marks;
volatile unsigned g_menu_pauses;









#ifndef _WIN32
extern double g_host_stall_s __attribute__((weak));
#else
extern double g_host_stall_s;
#endif
typedef struct { float ft, prim, pres, copy, wait, pew, stall, dsub, dpres, dwait, gpu; unsigned prims, draws, tex, ncopy, under, idle, all; } TlFrame;
#define TL_N 256
static TlFrame tl_ring[TL_N]; static unsigned tl_count; static double tl_last; static int tl_dumps;
static double perf_copy; static int perf_ncopy;
static double tl_d(double cur, double *prev) { double d = cur >= *prev ? cur - *prev : cur; *prev = cur; return d; }




static double mb_s_frames, mb_s_prim, mb_s_wait;
void mb_session_report(void) {
    if (mb_s_frames < 1) return;
    fprintf(stderr, "[markbench] session: %.0f frames | per frame ms: GX primitives %.2f; game waited for GX %.2f\n",
            mb_s_frames, mb_s_prim / mb_s_frames, mb_s_wait / mb_s_frames);
}
static void mb_frame(const TlFrame *f) {
    mb_s_frames++; mb_s_prim += f->prim; mb_s_wait += f->wait + f->pew;
    static int n = -1; static struct { unsigned a, b, frames; int st; double ms, prim, pres, copy, wait, stall, gpu, drv; } w[16];
    if (n < 0) { n = 0; const char *e = getenv("BENCH_FIELDS");
                 while (e && *e && n < 16) { unsigned a, b; if (sscanf(e, "%u:%u", &a, &b) == 2 && b > a) { w[n].a = a; w[n].b = b; n++; }
                                             e = strchr(e, ','); if (e) e++; } }
    for (int k = 0; k < n; k++) {
        if (w[k].st == 0 && g_vi_fields >= w[k].a) { w[k].st = 1; continue; }
        if (w[k].st != 1) continue;
        w[k].frames++; w[k].ms += f->ft; w[k].prim += f->prim; w[k].pres += f->pres; w[k].copy += f->copy; w[k].wait += f->wait + f->pew;
        w[k].stall += f->stall; w[k].gpu += f->gpu; w[k].drv += f->dsub + f->dpres;
        if (g_vi_fields >= w[k].b) {
            double fr = w[k].frames;
            w[k].st = 2;
            fprintf(stderr, "[markbench] %d: VI fields %u..%u: %u frames in %.2f s = %.1f frames/s | per frame ms: GX primitives %.2f, present %.2f,"
                    " copies %.2f; game waited for GX %.2f; host stall %.2f; driver %.2f; GPU %.2f\n", k + 1, w[k].a, w[k].b, w[k].frames,
                    w[k].ms / 1000, w[k].ms > 0 ? fr * 1000 / w[k].ms : 0.0, w[k].prim / fr, w[k].pres / fr, w[k].copy / fr, w[k].wait / fr,
                    w[k].stall / fr, w[k].drv / fr, w[k].gpu / fr);
        }
    }
}
static void tl_frame(double now) {
    extern double g_gx_wait_s, g_gx_pe_wait_s;
    static double p_prim, p_pres, p_copy, p_wait, p_pew, p_stall, p_dsub, p_dpres, p_dwait, p_gpu, p_ncopy;
    static unsigned long long p_prims, p_draws, p_tex, p_under, p_idle, p_all;
    TlFrame *f = &tl_ring[tl_count % TL_N];
    double sub = 0, pres = 0, dw = 0;
#ifdef SENTINEL_VK
    if (vkr) vkc_qtotals(&sub, &pres, &dw);
#endif
    f->ft = tl_last > 0 ? (float)((now - tl_last) * 1000.0) : 0; tl_last = now;
    f->prim = (float)(tl_d(g_perf_prim_total, &p_prim) * 1000); f->pres = (float)(tl_d(g_perf_present_total, &p_pres) * 1000);
    f->copy = (float)(tl_d(perf_copy, &p_copy) * 1000); f->ncopy = (unsigned)tl_d(perf_ncopy, &p_ncopy);
    f->wait = (float)(tl_d(g_gx_wait_s, &p_wait) * 1000); f->pew = (float)(tl_d(g_gx_pe_wait_s, &p_pew) * 1000);
    f->stall = (float)(tl_d(&g_host_stall_s ? g_host_stall_s : 0, &p_stall) * 1000);
    f->dsub = (float)tl_d(sub, &p_dsub); f->dpres = (float)tl_d(pres, &p_dpres); f->dwait = (float)tl_d(dw, &p_dwait);
    f->gpu = (float)tl_d(g_gpu_time_ms, &p_gpu);
    f->prims = (unsigned)(g_gpu_prims - p_prims); p_prims = g_gpu_prims; f->draws = (unsigned)(g_gpu_draws - p_draws); p_draws = g_gpu_draws;
    f->tex = (unsigned)(g_tex_uploads - p_tex); p_tex = g_tex_uploads;
    f->under = (unsigned)(g_audio_underruns - p_under); p_under = g_audio_underruns;
    f->idle = (unsigned)(g_idle_samples - p_idle); p_idle = g_idle_samples; f->all = (unsigned)(g_all_samples - p_all); p_all = g_all_samples;
    tl_count++;
    mb_frame(f);
}
static void tl_dump(const char *why) {
    static int on = -1;
    if (on < 0) { const char *e = getenv("SLOW_TIMELINE"); on = !(e && *e == '0'); }
    int gx_thread_active(void);
    if (!on || tl_dumps >= 40 || tl_count < 30 || !&g_host_stall_s) return;
    unsigned n = tl_count < 180 ? tl_count : 180; if (n > TL_N) n = TL_N;
    int id = ++tl_dumps;
    fprintf(stderr, "[slowtl] %d: %s | the last %u frames at VI field %u, renderer %s%s (columns: frame ms | GX prims, present, copies"
            " | game waited for GX, asleep for pictures, host stall | driver submits, presents, GX waited | GPU | prims draws"
            " uploads copies underruns idle/all)\n", id, why, n, g_vi_fields,
#ifdef SENTINEL_VK
            vkr ? "Vulkan" :
#endif
            gpu ? "OpenGL" : "software", gx_thread_active() ? ", GX thread on" : "");
    for (unsigned k = 0; k < n; k++) {
        const TlFrame *f = &tl_ring[(tl_count - n + k) % TL_N];
        fprintf(stderr, "[slowtl] %d %d: %.2f | %.2f %.2f %.2f | %.2f %.2f %.2f | %.2f %.2f %.2f | %.2f | %u %u %u %u %u %u/%u\n", id, (int)k - (int)n + 1,
                f->ft, f->prim, f->pres, f->copy, f->wait, f->pew, f->stall, f->dsub, f->dpres, f->dwait, f->gpu,
                f->prims, f->draws, f->tex, f->ncopy, f->under, f->idle, f->all);
    }
}
void sd_cause(char *out, int n) __attribute__((weak)); double sd_last_short_ms(void) __attribute__((weak)); int sd_mark_reason(unsigned long long, double, int, char *, int) __attribute__((weak));
static void auto_marks(double now) {
    static int on = -1; static double w0, last_frame, last_mark = -1e9; static int wn, best[60], bi; static unsigned long long u0;
    static unsigned long long ia0, aa0; int paced = 0;
    extern int g_rr_mode;
    if (on < 0) { const char *e = getenv("AUTO_MARKS"); on = !(e && *e == '0'); w0 = last_frame = now; u0 = g_audio_underruns; }
    int rec = g_rr_mode == 1;
    if (!on) { last_frame = now; return; }
    static unsigned long long db[2]; static double dbt;
    unsigned long long dnow = &g_dvd_bytes ? g_dvd_bytes : 0;
    if (now - dbt >= 1.0) { db[1] = db[0]; db[0] = dnow; dbt = now; }
    int loading = dnow - db[1] > (1u << 20);
    char why[400] = ""; int kind = -1;


    {

        static int fz = -2; static int fp; if (fz == -2) { const char *e = getenv("AUTO_MARKS_FREEZE"); fz = e ? atoi(e) : -1; fp = e && strchr(e, 'p'); }
        if (fz >= 0 && g_vi_fields / 60 >= (unsigned)fz) { fz = -1; last_frame -= 3.0; w0 -= 3.0; if (fp) g_menu_pauses++; }
    }



    { static unsigned mp; if (g_menu_pauses != mp) { mp = g_menu_pauses; last_frame = now; w0 = now; wn = 0; } }
    if (now - last_frame > 2.0 && !loading) { kind = 0; snprintf(why, sizeof why, "freeze: the picture stood still for %.1f s", now - last_frame); }
    last_frame = now; wn++;
    if (now - w0 >= 1.0) {
        int fps = (int)(wn / (now - w0) + 0.5), usual = 0;
        {

            static const char *sim = (const char *)1; if (sim == (const char *)1) sim = getenv("AUTO_MARKS_SIM");
            if (sim && *sim && g_vi_fields / 60 >= (unsigned)atoi(sim)) {
                const char *c = strchr(sim, ':'); if (c) fps = atoi(c + 1);
                if (c && strchr("0123456789", c[1])) { const char *q = c + 1; while (*q >= '0' && *q <= '9') q++; if (*q == 'u') u0 -= 6; paced = *q == 'g' ? 2 : -1; }
                while (*sim && *sim != ',') sim++;
                if (*sim) sim++;
            }
        }
        for (int i = 0; i < 60; i++) if (best[i] > usual) usual = best[i];



        { unsigned long long ni = g_idle_samples - ia0, na = g_all_samples - aa0;
          if (paced == 0) paced = na >= 8 && ni * 4 >= na; else if (paced < 0) paced = 0; ia0 = g_idle_samples; aa0 = g_all_samples; }




        { static double hs0; double hs = &g_host_stall_s ? g_host_stall_s : 0;
          if (paced > 0 && hs - hs0 >= 0.25 * (now - w0)) paced = 0;
          hs0 = hs; }
        unsigned long long un = g_audio_underruns - u0;
        if (kind < 0 && !loading && !paced && usual >= 20 && fps * 4 < usual * 3) {
            kind = 3; snprintf(why, sizeof why, "slowdown: %d fps (usual %d) | GPU %.1f ms per frame", fps, usual,
                                g_gpu_time_frames ? g_gpu_time_ms / g_gpu_time_frames : 0.0); }


        else if (kind < 0 && sd_mark_reason) { if (sd_mark_reason(un, sd_last_short_ms(), fps, why, (int)sizeof why)) kind = 1; }
        else if (kind < 0 && un >= 4) { kind = 1; snprintf(why, sizeof why, "sound crackled: %llu audio underruns in 1 s (%d fps)", un, fps); }
        if (kind == 1 && sd_cause) { char c[200]; sd_cause(c, sizeof c); if (c[0]) { size_t l = strlen(why); snprintf(why + l, sizeof why - l, " | %s", c); } }
        { static int dbg = -1; if (dbg < 0) dbg = getenv("AUTO_MARKS_DEBUG") != NULL;
          if (dbg && rec) fprintf(stderr, "[automark] 1 s: %d fps, usual %d, %llu underruns, loading %d, rec %d\n", fps, usual, un, loading, g_rr_mode); }
        best[bi++ % 60] = loading ? 0 : fps;
        w0 = now; wn = 0; u0 = g_audio_underruns;
    }
    if (kind >= 0 && now - last_mark >= 20.0) {
        last_mark = now;
        if (rec) { g_auto_marks++; int n = shot_mark_kind(kind); fprintf(stderr, "[mark] %d: AUTOMATIC - %s\n", n, why); }
        if (kind != 0) tl_dump(why);
    }
}





#define SM_MAX 8192
static float sm_ft[SM_MAX]; static int sm_n; static double sm_last;
static unsigned sm_hist[1600]; static unsigned long long sm_tot, sm_uneven_tot; static double sm_jit_tot; static float sm_prev;
static int sm_cmp(const void *a, const void *b) { float x = *(const float *)a, y = *(const float *)b; return x < y ? -1 : x > y; }
void smooth_add(double ms) {
    if (ms <= 0 || ms > 5000) return;
    if (sm_n < SM_MAX) sm_ft[sm_n++] = (float)ms;
    int b = (int)(ms * 4); if (b >= 1600) b = 1599; sm_hist[b]++; sm_tot++;
    if (sm_prev > 0) sm_jit_tot += fabs(ms - sm_prev);
    sm_prev = (float)ms;
}

void smooth_window(char *out, size_t n) {
    out[0] = 0;
    if (sm_n >= 10) {
        static float t[SM_MAX]; memcpy(t, sm_ft, sizeof(float) * sm_n);
        double jit = 0; for (int i = 1; i < sm_n; i++) jit += fabs(sm_ft[i] - sm_ft[i - 1]);
        qsort(t, sm_n, sizeof(float), sm_cmp);
        float med = t[sm_n / 2], p99 = t[(int)(sm_n * 0.99)];
        int k = sm_n / 100 > 0 ? sm_n / 100 : 1; double sl = 0; for (int i = sm_n - k; i < sm_n; i++) sl += t[i];
        int un = 0; for (int i = 0; i < sm_n; i++) un += sm_ft[i] > med * 1.5f;
        sm_uneven_tot += un;
        snprintf(out, n, " | smoothness: frame %.1f ms median, %.1f ms 99%%, 1%% low %.0f fps, jitter %.2f ms, uneven %.1f %%",
                 med, p99, 1000.0 * k / sl, jit / (sm_n - 1), 100.0 * un / sm_n);
    }
    sm_n = 0;
}
void smooth_session(void) {
    if (sm_tot < 10) return;
    unsigned long long c = 0, half = sm_tot / 2, p99 = sm_tot * 99 / 100; double med = 0, q = 0;
    for (int b = 0; b < 1600; b++) { c += sm_hist[b]; if (!med && c > half) med = (b + 0.5) / 4; if (!q && c > p99) { q = (b + 0.5) / 4; break; } }
    fprintf(stderr, "[smooth] session: %llu frames, frame %.1f ms median, %.1f ms 99%%, jitter %.2f ms, uneven %.1f %%\n",
            sm_tot, med, q, sm_tot > 1 ? sm_jit_tot / (sm_tot - 1) : 0.0, 100.0 * sm_uneven_tot / sm_tot);
}
void (*g_vkw_steps_note)(char *o, int n);
static void perf_frame(void) {
    double now = perf_now();
    tl_frame(now);
    auto_marks(now);
    { extern volatile int g_gpuprof_hitch;
      if (g_gpuprof_hitch) g_gpuprof_hitch = 0;
      else if (sm_last > 0) smooth_add((now - sm_last) * 1000.0); }
    sm_last = now;
    if (!perf_t0) { perf_t0 = now; perf_vi0 = g_vi_fields; return; }
    perf_frames++;
    as_frame(now);
    if (now - perf_t0 < 10.0) return;
    double dt = now - perf_t0, fr = perf_frames ? perf_frames : 1;
    unsigned long long ni = g_idle_samples - perf_idle0, na = g_all_samples - perf_all0;
    double idle_ms = na ? (double)ni / na * dt * 1000 / fr : 0;


    int gx_thread_active(void); extern double g_gx_wait_s, g_gx_pe_wait_s;
    static double wait0, pwait0; char gxt_note[160] = "";
    double rest_ms = (dt - perf_prim - perf_present) * 1000 / fr;
    if (gx_thread_active()) {
        snprintf(gxt_note, sizeof gxt_note, " | GX thread: game waited %.2f ms per frame, asleep for finished pictures %.2f ms (02 #351)",
                 (g_gx_wait_s - wait0) * 1000 / fr, (g_gx_pe_wait_s - pwait0) * 1000 / fr);
        rest_ms = dt * 1000 / fr;
    }
    wait0 = g_gx_wait_s; pwait0 = g_gx_pe_wait_s;
    char glc_note[64] = "";
    if (gpu) {
        static unsigned long long glc0; unsigned long long t = 0;
        for (int i = 0; i < GLI_COUNT; i++) t += g_gl_calls[i];
        snprintf(glc_note, sizeof glc_note, " | GL calls %.0f per frame", (t - glc0) / fr);
        glc0 = t;
    }
    char pf_note[1000] = "";
    if (pf_perf_note) pf_perf_note(pf_note, 300, dt);
    if (pf_mmw_note) { size_t l = strlen(pf_note); pf_mmw_note(pf_note + l, (int)(sizeof pf_note - l), dt); }
    {
        extern unsigned long long g_efb_peeks, g_efb_peeks_late; static unsigned long long pk0, pl0;
        if (g_efb_peeks != pk0) { size_t l = strlen(pf_note); snprintf(pf_note + l, sizeof pf_note - l, " | EFB peeks %.1f per frame", (g_efb_peeks - pk0) / fr);
            if (g_efb_peeks_late != pl0) { l = strlen(pf_note); snprintf(pf_note + l, sizeof pf_note - l, " (%.1f without waiting)", (g_efb_peeks_late - pl0) / fr); } }
        pk0 = g_efb_peeks; pl0 = g_efb_peeks_late;
    }
#ifdef SENTINEL_VK
    if (vkr) { size_t l = strlen(pf_note); vkc_qperf_note(pf_note + l, (int)(sizeof pf_note - l), fr); }
    if (vkr && g_vkw_steps_note) { size_t l = strlen(pf_note); g_vkw_steps_note(pf_note + l, (int)(sizeof pf_note - l)); }
#endif
    char sm_note[200]; smooth_window(sm_note, sizeof sm_note);
    fprintf(stderr, "[perf] %.0f s: %.1f fps, %.1f VI/s | per frame: primitives %.2f ms, present %.2f ms, rest (game/audio/idle) %.2f ms"
            " (idle %.2f ms) | %.0f prims, %.0f draws, %.2f texture uploads per frame | EFB copies %.1f per frame, %.2f ms"
            " | GPU %.2f ms per frame | audio underruns %llu%s%s%s%s\n",
            dt, perf_frames / dt, (g_vi_fields - perf_vi0) / dt, perf_prim * 1000 / fr, perf_present * 1000 / fr,
            rest_ms, idle_ms, (g_gpu_prims - perf_prims0) / fr, (g_gpu_draws - perf_draws0) / fr,
            (g_tex_uploads - perf_tex0) / fr, perf_ncopy / fr, perf_copy * 1000 / fr,
            g_gpu_time_frames ? g_gpu_time_ms / g_gpu_time_frames : 0.0,
            g_audio_underruns - perf_under0,
            gxt_note, glc_note, pf_note, sm_note);
    perf_under0 = g_audio_underruns;
    g_gpu_time_ms = 0; g_gpu_time_frames = 0;
    perf_copy = 0; perf_ncopy = 0;
    perf_idle0 = g_idle_samples; perf_all0 = g_all_samples;
    perf_t0 = now; perf_frames = 0; perf_prim = perf_present = 0; perf_vi0 = g_vi_fields;
    perf_draws0 = g_gpu_draws; perf_prims0 = g_gpu_prims; perf_tex0 = g_tex_uploads;
}
static u32 render_primitive_(int op, const u8 *data, u32 n);


unsigned long long g_cpu_prims, g_cpu_verts, g_cpu_lp_prims;
u32 render_primitive(int op, const u8 *data, u32 n) {
    extern volatile int g_in_render;
    double t = perf_now();
    int gt = !gx_on_worker();
    if (gt) g_in_render = 1;
    u32 r; PROF_DO(PH_PRIM, r = render_primitive_(op, data, n));
    if (gt) g_in_render = 0;
    double d = perf_now() - t; perf_prim += d; g_perf_prim_total += d;
    return r;
}



static void gpu_prim_state(void) {
    extern unsigned g_rs_gen;
    static unsigned rs_last = ~0u; static int fp = -1;
    if (fp < 0) fp = !getenv("STATE_FASTPATH") || atoi(getenv("STATE_FASTPATH"));
    if (fp && gs_valid && rs_last == g_rs_gen && !drawlog) { g_state_skips++; return; }
    bind_textures(); tri_setup(); gpu_setup_state(); rs_last = g_rs_gen;
}







static int lp_capture, lp_cap_n; static CVtx lp_cap[4];
static void lp_quad(CVtx q[4]) {
    float wd = fabsf(f32x(g_xf[0x101A])), ht = f32x(g_xf[0x101B]);
    float sx[4], sy[4];
    for (int i = 0; i < 4; i++) { sx[i] = q[i].c[0] / q[i].c[3] * wd; sy[i] = q[i].c[1] / q[i].c[3] * ht; }
    float area = (sx[1] - sx[0]) * (sy[2] - sy[0]) - (sx[2] - sx[0]) * (sy[1] - sy[0]);
    int cull = (g_bp[0x00] >> 14) & 3;
    int flip = (cull == 2) ? area > 0 : area < 0;
    int o[4] = {0, 1, 2, 3};
    if (flip) { o[1] = 3; o[3] = 1; }
    if (lp_capture) { for (int i = 0; i < 4; i++) lp_cap[i] = q[o[i]]; lp_cap_n++; return; }
    if (gpu) {
        u32 b = 0;
        gpu_reserve(4, 6);
        for (int i = 0; i < 4; i++) { u32 k = gpu_put_vtx(&q[o[i]]); if (!i) b = k; }
        gpu_tri(b, b + 1, b + 2); gpu_tri(b, b + 2, b + 3);
    } else { clip_tri(&q[o[0]], &q[o[1]], &q[o[2]]); clip_tri(&q[o[0]], &q[o[2]], &q[o[3]]); }
}
static void lp_offset(CVtx *d, const CVtx *s, float px, float py) {
    float wd = fabsf(f32x(g_xf[0x101A])), ht = fabsf(f32x(g_xf[0x101B]));
    *d = *s;
    if (wd > 0) d->c[0] += px / wd * s->c[3];
    if (ht > 0) d->c[1] += py / ht * s->c[3];
}







static const int LP_TEXOFF_DIV[8] = {0, 16, 8, 4, 2, 1, 1, 1};
static int lp_texoff_on = -1;
static float lp_texoff(int point) {
    if (lp_texoff_on < 0) lp_texoff_on = !getenv("LPTEXOFF") || atoi(getenv("LPTEXOFF"));
    int k = LP_TEXOFF_DIV[(g_bp[0x22] >> (point ? 19 : 16)) & 7];
    return lp_texoff_on && k ? 1.0f / (float)k : 0.0f;
}
static void lp_texadd(CVtx *q, int point, float o, float ds, float dt) {
    for (int i = 0; i < 8; i++)
        if (g_bp[0x30 + 2 * i] >> (point ? 19 : 18) & 1) { q->tc[i][0] += ds * o; q->tc[i][1] += dt * o; }
}
static void lp_line(const CVtx *a, const CVtx *b) {
    if (a->c[3] <= 0 || b->c[3] <= 0) return;
    float hw = (float)(g_bp[0x22] & 0xFF) / 6.0f * 0.5f;
    if (hw <= 0) return;
    float wd = fabsf(f32x(g_xf[0x101A])), ht = fabsf(f32x(g_xf[0x101B]));
    float dx = (b->c[0] / b->c[3] - a->c[0] / a->c[3]) * wd, dy = (b->c[1] / b->c[3] - a->c[1] / a->c[3]) * ht;
    float px = 0, py = 0;
    if (fabsf(dy) > fabsf(dx)) px = hw; else py = hw;
    CVtx q[4];
    lp_offset(&q[0], a, -px, -py); lp_offset(&q[1], b, -px, -py); lp_offset(&q[2], b, px, py); lp_offset(&q[3], a, px, py);
    float o = lp_texoff(0);
    if (o != 0) { lp_texadd(&q[2], 0, o, 1, 0); lp_texadd(&q[3], 0, o, 1, 0); }
    lp_quad(q);
}
static void lp_point(const CVtx *a) {
    if (a->c[3] <= 0) return;
    float h = (float)((g_bp[0x22] >> 8) & 0xFF) / 6.0f * 0.5f;
    if (h <= 0) return;
    CVtx q[4];
    lp_offset(&q[0], a, -h, -h); lp_offset(&q[1], a, h, -h); lp_offset(&q[2], a, h, h); lp_offset(&q[3], a, -h, h);
    float o = lp_texoff(1);
    if (o != 0) { lp_texadd(&q[2], 1, o, 1, 0); lp_texadd(&q[1], 1, o, 1, 1); lp_texadd(&q[0], 1, o, 0, 1); }
    lp_quad(q);
}
int g_lp_drawn;




int render_test_logic_op(void) {
    static const u8 want[16] = {0x0, 0x8, 0x4, 0xC, 0x2, 0xA, 0x6, 0xE, 0x1, 0x9, 0x5, 0xD, 0x3, 0xB, 0x7, 0xF};
    int bad = 0;
    for (int op = 0; op < 16; op++) if ((logic_op(op, 0xCC, 0xAA) & 0x0F) != want[op] || (logic_op(op, 0xCC, 0xAA) >> 4) != want[op]) bad++;
    if (logic_op(7, 0x7F, 0x00) != 0x7F || logic_op(7, 0x7F, 0x80) != 0xFF) bad++;
    u32 keep = g_bp[0x41];
    g_bp[0x41] = 0x007012; tri_setup(); if (T.lop != 7) bad++;
    g_bp[0x41] = 0x007013; tri_setup(); if (T.lop != 3) bad++;
    g_bp[0x41] = 0x007010; tri_setup(); if (T.lop != 3) bad++;
    g_bp[0x41] = 0x001016; tri_setup(); if (T.lop != 1) bad++;
    g_bp[0x41] = keep; tri_setup();
    return bad;
}


int render_test_zearly_alpha(void) {
    u32 k40 = g_bp[0x40], k41 = g_bp[0x41], k43 = g_bp[0x43], kf3 = g_bp[0xF3];
    float kz = zbuf[0][0]; u8 kc[4]; memcpy(kc, efb[0][0], 4);
    int bad = 0;
    const u8 c[4] = {200, 100, 50, 10};
    g_bp[0xF3] = 0x460080;
    g_bp[0x40] = 0x00001F;
    g_bp[0x41] = 0x00F03D;
    g_bp[0x43] = 0x000041; tri_setup();
    if (!T.zearly || !T.at_off_zearly) bad++;
    g_bp[0x41] = 0x00041C; tri_setup();
    if (!T.zearly || T.at_off_zearly || T.c0 != 6) bad++;
    zbuf[0][0] = 1.0f; write_pixel(0, 0, 0.25f, c);
    if (zbuf[0][0] != 0.25f || efb[0][0][0] == 200) bad++;
    g_bp[0x43] = 0x000001; tri_setup();
    zbuf[0][0] = 1.0f; write_pixel(0, 0, 0.25f, c);
    if (T.zearly || zbuf[0][0] != 1.0f) bad++;
    g_bp[0x40] = k40; g_bp[0x41] = k41; g_bp[0x43] = k43; g_bp[0xF3] = kf3; tri_setup();
    zbuf[0][0] = kz; memcpy(efb[0][0], kc, 4);
    return bad;
}

int render_test_ztex_early(void) {
    u32 k43 = g_bp[0x43], kf5 = g_bp[0xF5], kf4 = g_bp[0xF4];
    int bad = 0;
    g_bp[0xF5] = 0x000008; g_bp[0xF4] = 0;
    g_bp[0x43] = 0x000041; tri_setup(); if (T.ztex_op != 0 || !T.ztex_late_only_off) bad++;
    g_bp[0x43] = 0x000001; tri_setup(); if (T.ztex_op != 2 || T.ztex_late_only_off) bad++;
    g_bp[0xF5] = 0x000005; tri_setup(); if (T.ztex_op != 1 || T.ztex_type != 1) bad++;
    g_bp[0xF5] = 0x000000; g_bp[0x43] = 0x000041; tri_setup(); if (T.ztex_op != 0 || T.ztex_late_only_off) bad++;
    g_bp[0x43] = k43; g_bp[0xF5] = kf5; g_bp[0xF4] = kf4; tri_setup();
    {   const int t[4] = {0x12, 0x34, 0x56, 0x78};
        if (ztex_texel(0, t) != 0x78 || ztex_texel(1, t) != 0x7812 || ztex_texel(2, t) != 0x123456) bad++; }
    return bad;
}
int render_test_fog_range(void) {
    static const u32 regs[6] = {0x000696, 0x103100, 0x10c107, 0x11b113, 0x12f125, 0x14713a};
    u32 save[6]; for (int i = 0; i < 6; i++) { save[i] = g_bp[0xE8 + i]; g_bp[0xE8 + i] = regs[i]; }
    fog_range_decode();
    int bad = 0;
    if (T.fog_rc != 320) bad++;
    for (int i = 0; i < 10; i++) if (T.fog_k[i + 1] < T.fog_k[i]) { bad++; break; }
    #define NEAR(a, b) (fabsf((a) - (b)) < 1e-3f)
    if (!NEAR(fog_range_factor(320), 1.0f)) bad++;
    if (!NEAR(fog_range_factor(320 + 320), T.fog_k[10]) || !NEAR(fog_range_factor(0), T.fog_k[10])) bad++;
    if (!NEAR(fog_range_factor(320 + 160), T.fog_k[5]) || !NEAR(T.fog_k[5], 0x113 / 256.0f)) bad++;
    if (!NEAR(fog_range_factor(320 + 176), (T.fog_k[5] + T.fog_k[6]) / 2)) bad++;
    #undef NEAR
    for (int i = 0; i < 6; i++) g_bp[0xE8 + i] = save[i];
    return bad;
}






static u32 prim_tri_indices(u32 prim, u32 n, u32 *o) {
    u32 k = 0;
    switch (prim) {
    case 0x00: case 0x08: for (u32 i = 0; i + 3 < n; i += 4) { o[k++] = i; o[k++] = i + 1; o[k++] = i + 2; o[k++] = i; o[k++] = i + 2; o[k++] = i + 3; } break;
    case 0x10: for (u32 i = 0; i + 2 < n; i += 3) { o[k++] = i; o[k++] = i + 1; o[k++] = i + 2; } break;
    case 0x18: for (u32 i = 0; i + 2 < n; i++) { if (i & 1) { o[k++] = i + 1; o[k++] = i; } else { o[k++] = i; o[k++] = i + 1; } o[k++] = i + 2; } break;
    case 0x20: for (u32 i = 1; i + 1 < n; i++) { o[k++] = 0; o[k++] = i; o[k++] = i + 1; } break;
    }
    return k;
}
int render_test_prims(void) {
    u32 a[64], b[64]; int bad = 0;
    bad += prim_tri_indices(0x00, 8, a) != 12;
    bad += prim_tri_indices(0x08, 8, b) != 12 || memcmp(a, b, 12 * sizeof *a) != 0;
    bad += !(a[0] == 0 && a[1] == 1 && a[2] == 2 && a[3] == 0 && a[4] == 2 && a[5] == 3);
    bad += prim_tri_indices(0x10, 7, a) != 6;
    bad += prim_tri_indices(0x18, 5, a) != 9 || !(a[3] == 2 && a[4] == 1 && a[5] == 3);
    bad += prim_tri_indices(0x20, 5, a) != 9 || !(a[6] == 0 && a[7] == 3 && a[8] == 4);
    bad += prim_tri_indices(0x28, 4, a) != 0;
    return bad;
}


int render_test_lptexoff(void) {
    u32 sx[0x10], sb0 = g_bp[0x00], sb22 = g_bp[0x22], s30 = g_bp[0x30], s32 = g_bp[0x32]; memcpy(sx, &g_xf[0x1010], sizeof sx);
    float wd = 320, ht = -240; memcpy(&g_xf[0x101A], &wd, 4); memcpy(&g_xf[0x101B], &ht, 4);
    g_bp[0x00] = 1u << 14; int bad = 0; lp_capture = 1;
    #define NEAR2(a, b) (fabsf((a) - (b)) < 1e-5f)
    CVtx a, b; memset(&a, 0, sizeof a); memset(&b, 0, sizeof b);
    a.c[0] = -0.5f; a.c[3] = 1; b.c[0] = 0.5f; b.c[3] = 1;
    for (int i = 0; i < 8; i++) { a.tc[i][2] = b.tc[i][2] = 1; }
    g_bp[0x22] = 36 | (12 << 8) | (1u << 16) | (5u << 19);
    g_bp[0x30] = 1u << 18; g_bp[0x32] = 1u << 19;
    lp_cap_n = 0; lp_line(&a, &b);
    for (int i = 0; i < 4; i++) {
        float want = lp_cap[i].c[1] > 0 ? 1.0f / 16 : 0;
        if (!NEAR2(lp_cap[i].tc[0][0], want) || !NEAR2(lp_cap[i].tc[0][1], 0) || !NEAR2(lp_cap[i].tc[1][0], 0)) bad++;
    }
    lp_cap_n = 0; lp_point(&a);
    for (int i = 0; i < 4; i++) {
        float ws = lp_cap[i].c[0] > a.c[0] ? 1 : 0, wt = lp_cap[i].c[1] < a.c[1] ? 1 : 0;
        if (!NEAR2(lp_cap[i].tc[1][0], ws) || !NEAR2(lp_cap[i].tc[1][1], wt) || !NEAR2(lp_cap[i].tc[0][0], 0)) bad++;
    }
    g_bp[0x22] = 36 | (12 << 8);
    lp_cap_n = 0; lp_line(&a, &b);
    for (int i = 0; i < 4; i++) if (!NEAR2(lp_cap[i].tc[0][0], 0)) bad++;
    lp_capture = 0;
    g_bp[0x00] = sb0; g_bp[0x22] = sb22; g_bp[0x30] = s30; g_bp[0x32] = s32; memcpy(&g_xf[0x1010], sx, sizeof sx);
    #undef NEAR2
    return bad;
}
int render_test_lines(void) {
    u32 sx[0x10], sb0 = g_bp[0x00], sb22 = g_bp[0x22]; memcpy(sx, &g_xf[0x1010], sizeof sx);
    float wd = 320, ht = -240; memcpy(&g_xf[0x101A], &wd, 4); memcpy(&g_xf[0x101B], &ht, 4);
    g_bp[0x22] = 36 | (12 << 8); g_bp[0x00] = 1u << 14;
    int bad = 0; lp_capture = 1;
    #define NEAR(a, b) (fabsf((a) - (b)) < 1e-5f)
    CVtx a, b; memset(&a, 0, sizeof a); memset(&b, 0, sizeof b);
    a.c[0] = -0.5f; a.c[1] = 0; a.c[3] = 1; b.c[0] = 0.5f; b.c[1] = 0.1f; b.c[3] = 1;
    lp_cap_n = 0; lp_line(&a, &b);
    float ys[4], xs[4];
    for (int i = 0; i < 4; i++) { xs[i] = lp_cap[i].c[0]; ys[i] = lp_cap[i].c[1]; }
    if (lp_cap_n != 1) bad++;
    else {
        int ok = 1;
        for (int i = 0; i < 4; i++) {
            float x0 = NEAR(xs[i], -0.5f) ? -0.5f : 0.5f, y0 = x0 < 0 ? 0 : 0.1f;
            if (!NEAR(xs[i], x0) || !NEAR(fabsf(ys[i] - y0), 3.0f / 240)) ok = 0;
        }
        bad += !ok;
        float ar = ((xs[1] - xs[0]) * 320) * ((ys[2] - ys[0]) * -240) - ((xs[2] - xs[0]) * 320) * ((ys[1] - ys[0]) * -240);
        bad += !(ar > 0);
    }
    a.c[0] = 0; a.c[1] = -0.5f; a.c[3] = 2; b.c[0] = 0.1f; b.c[1] = 1.0f; b.c[3] = 2;
    lp_cap_n = 0; lp_line(&a, &b);
    if (lp_cap_n != 1 || !NEAR(fabsf(lp_cap[0].c[0] - (lp_cap[0].c[1] < 0 ? 0 : 0.1f)), 2 * 3.0f / 320) ||
        !(NEAR(lp_cap[0].c[1], -0.5f) || NEAR(lp_cap[0].c[1], 1.0f))) bad++;
    g_bp[0x00] = 2u << 14;
    a.c[0] = -0.5f; a.c[1] = 0; a.c[3] = 1; b.c[0] = 0.5f; b.c[1] = 0; b.c[3] = 1;
    lp_cap_n = 0; lp_line(&a, &b);
    if (lp_cap_n == 1) {
        float ar = ((lp_cap[1].c[0] - lp_cap[0].c[0]) * 320) * ((lp_cap[2].c[1] - lp_cap[0].c[1]) * -240) -
                   ((lp_cap[2].c[0] - lp_cap[0].c[0]) * 320) * ((lp_cap[1].c[1] - lp_cap[0].c[1]) * -240);
        bad += !(ar < 0);
    } else bad++;
    a.c[0] = 0.25f; a.c[1] = 0.25f; a.c[3] = 1;
    lp_cap_n = 0; lp_point(&a);
    if (lp_cap_n != 1) bad++;
    else for (int i = 0; i < 4; i++)
        if (!NEAR(fabsf(lp_cap[i].c[0] - 0.25f), 1.0f / 320) || !NEAR(fabsf(lp_cap[i].c[1] - 0.25f), 1.0f / 240)) { bad++; break; }
    g_bp[0x22] = 0; lp_cap_n = 0; lp_line(&a, &b); lp_point(&a);
    bad += lp_cap_n != 0;
    #undef NEAR
    lp_capture = 0; memcpy(&g_xf[0x1010], sx, sizeof sx); g_bp[0x00] = sb0; g_bp[0x22] = sb22;
    return bad;
}

static u32 render_primitive_(int op, const u8 *data, u32 n) {
    { extern void bb_gfx_draw(u32 prim, u32 vat, u32 n) __attribute__((weak));
      if (bb_gfx_draw) bb_gfx_draw(((u32)op & 0x78) >> 3, (u32)op & 7, n); }
    int vat = op & 7, prim = op & 0x78;
    const u8 *p = data;
    static int lines_on = -1;
    if (lines_on < 0) lines_on = !getenv("LINES") || atoi(getenv("LINES"));
    if (prim >= 0x28 && prim <= 0x38) { void hwcov_gxfeat(int); hwcov_gxfeat(11); }
    if (prim >= 0x28 && prim <= 0x38) {
        static int lpl = -1, nl; if (lpl < 0) lpl = getenv("LP_LOG") != NULL;
        if (lpl && nl++ < 200) fprintf(stderr, "[lp] frame %d: primitive %02x, %u vertices, BP22 %06x\n", frame_no + 1, op, n, g_bp[0x22] & 0xFFFFFF);
    }
    if (prim >= 0x28 && prim <= 0x38 && lines_on && ((g_bp[0x22] >> 16) & 0x3F)) {


        int pt = prim >= 0x38, used = 0;
        for (int i = 0; i < 8; i++) used |= (int)(g_bp[0x30 + 2 * i] >> (pt ? 19 : 18) & 1);
        void hwcov_gxfeat(int);
        if (used) hwcov_gxfeat(17);
    }
    if (!g_render_enabled || !raster_on) {


        if (prim >= 0x28 && !(lines_on && prim <= 0x38)) { void unimpl(const char *, const char *, ...);
            unimpl(prim == 0x28 ? "lines" : prim == 0x30 ? "line strip" : prim == 0x38 ? "points" : "primitive type",
                   "primitive %02x drawn as nothing (%u vertices)", op, n); }
        {

            u32 t6[16];
            if (prim < 0x28 && !prim_tri_indices(prim, 6, t6)) { void unimpl(const char *, const char *, ...);
                unimpl("primitive type", "primitive %02x drawn as nothing (%u vertices)", op, n); }
        }
        return 0;
    }
    if (n > MAXV) n = MAXV;
    g_pos_comps = g_pos_bad = 0;
    static int geo_stats = -1;
    if (geo_stats < 0) geo_stats = getenv("GEOM_STATS") != NULL;


    int lp = prim >= 0x28 && prim <= 0x38 && lines_on;
    int bnx = texgen_binormal();
    int gx = gpu && gpu_xform && !lp && !bnx, need_clip = !gx || drawlog || geo_stats;
    static Vtx rv[MAXV];


    extern unsigned g_cp_gen;
    static VLoad vl[8]; static unsigned vl_gen[8] = {~0u, ~0u, ~0u, ~0u, ~0u, ~0u, ~0u, ~0u};
    static VProg vp[8];
    static int fused_on = -1;
    if (fused_on < 0) fused_on = !getenv("FUSED_DECODE") || atoi(getenv("FUSED_DECODE"));
    if (vl_gen[vat] != g_cp_gen || !fused_on) { vload_init(&vl[vat], vat); vprog_init(&vp[vat], &vl[vat]); vl_gen[vat] = g_cp_gen; }
    const VLoad L = vl[vat];
    if (bnx && gpu && gpu_xform && !lp && nbt_gpu_on() && vload_nbt_gpu(&L)) { gx = 1; need_clip = drawlog || geo_stats; g_nbt_gpu_draws++; }

    static int nskip = -1; static int skip_lo[32], skip_hi[32];
    if (nskip < 0) {
        nskip = 0;
        for (const char *e = getenv("DRAW_SKIP"); e && *e && nskip < 32; ) {
            char *q; skip_lo[nskip] = (int)strtol(e, &q, 10); skip_hi[nskip] = skip_lo[nskip];
            if (*q == '-') skip_hi[nskip] = (int)strtol(q + 1, &q, 10);
            nskip++; e = *q == ',' ? q + 1 : q; if (*q != ',') break;
        }
    }


    u32 vbase = 0;
    int vch = -1; u64 vck = 0; u32 vci0 = 0, vcsnap = 0;
    render_ws_detect();
    render_ws_fill(p, &L, n);
    int md = md_draw_begin();
    if (md) need_clip = 1;
    int fused = gx && !need_clip && !drawlog && !nskip && fused_on;
    if (fused) {
        gpu_prim_state();
        gpu_reserve(n, 6 * n);
        u32 snap = gpu_snapshot();
        static int perv = -1; if (perv < 0) perv = getenv("PRIM_DECODE") && !atoi(getenv("PRIM_DECODE"));
        if (vc_on == 1 && !perv) {
            vch = vc_lookup(p, &vp[vat], (u32)prim, n, snap, &vck); vcsnap = snap;
            if (vch == 1) p += (size_t)n * (size_t)vp[vat].vsize;
            else if (vch == 0) { if (gpu_ni) gpu_flush_batch(); vci0 = (u32)gpu_ni; }
            else if (vc_ncmd) gpu_flush_batch();
        }
        if (vch == 1) { }
        else if (vch == 0) p = gpu_decode_prim(p, &vp[vat], snap, n, &vbase);
        else
        if (perv) for (u32 i = 0; i < n; i++) { u32 k; p = gpu_decode_put(p, &vp[vat], snap, &k); if (!i) vbase = k; }



        else if (n >= vtx_min() && gpu_defer_ok()) p = gpu_defer_prim(p, &vp[vat], g_cp_gen * 8u + (unsigned)vat, snap, n, &vbase, geo_draw_idx + 1, frame_no + 1);
        else p = gpu_decode_prim(p, &vp[vat], snap, n, &vbase);
    }
    else { g_cpu_prims++; g_cpu_verts += n; if (lp) g_cpu_lp_prims++; }
    if (!fused)
    for (u32 i = 0; i < n; i++) {
        Vtx *vp = &rv[i];
        vp->pos[0] = vp->pos[1] = vp->pos[2] = 0; vp->nrm[0] = vp->nrm[1] = vp->nrm[2] = 0;
        p = decode_vtx(p, &L, vp);
        const Vtx v = *vp;
        if (need_clip) to_clip(&v, &cv[i]);
        if (md && i < MAXV) xform_pos(&v, md_eye[i]);
        if (drawlog) {
            static int detail = -2;
            if (detail == -2) detail = getenv("DRAWLOG_DETAIL") ? atoi(getenv("DRAWLOG_DETAIL")) : -1;
            if (dl_idx + 1 == detail && i == 0)
                fprintf(stderr, "   XF matidx %08x %08x | VCD %08x %08x VAT %08x %08x %08x matidx %08x %08x arrays pos %08x/%u nrm %08x/%u col %08x/%u tex %08x/%u\n",
                        g_xf[0x1018], g_xf[0x1019], g_cp[0x50], g_cp[0x60], g_cp[0x70 + vat], g_cp[0x80 + vat], g_cp[0x90 + vat], g_cp[0x30], g_cp[0x40],
                        g_cp[0xA0], g_cp[0xB0], g_cp[0xA1], g_cp[0xB1], g_cp[0xA2], g_cp[0xB2], g_cp[0xA4], g_cp[0xB4]);
            if (dl_idx + 1 == detail && i == 0)
                for (int r = 0; r < 3; r++)
                    fprintf(stderr, "   posmtx[%d] row %d: %10.4f %10.4f %10.4f %10.4f\n", v.pnmtx, r, f32x(g_xf[(v.pnmtx + r) * 4]),
                            f32x(g_xf[(v.pnmtx + r) * 4 + 1]), f32x(g_xf[(v.pnmtx + r) * 4 + 2]), f32x(g_xf[(v.pnmtx + r) * 4 + 3]));
            if (dl_idx + 1 == detail && (i < 40 || i + 3 >= n))
                fprintf(stderr, "   v%-3u pos %9.3f %9.3f %9.3f mtx %2d tex %7.3f %7.3f col %3.0f %3.0f %3.0f %3.0f -> clip %10.3f %10.3f %10.3f %10.3f\n",
                        i, v.pos[0], v.pos[1], v.pos[2], v.pnmtx, v.tex[0][0], v.tex[0][1], v.col[0][0], v.col[0][1], v.col[0][2],
                        v.col[0][3], cv[i].c[0], cv[i].c[1], cv[i].c[2], cv[i].c[3]);
        }
    }
    if (md) md_draw_state();
    for (int k = 0; k < nskip; k++)
        if (dl_idx + 1 >= skip_lo[k] && dl_idx + 1 <= skip_hi[k]) { if (drawlog) drawlog_line(op, n); else dl_idx++; return (u32)(p - data); }
    if (gpu && !fused && vc_ncmd) gpu_flush_batch();
    if (gpu && lp) gpu_prim_state();
    else if (gpu && !fused) {
        gpu_prim_state();
        gpu_reserve(n, 6 * n);
        if (gx) { u32 snap = gpu_snapshot(); for (u32 i = 0; i < n; i++) { u32 k = gpu_put_raw(&rv[i], snap); if (!i) vbase = k; } }
        else for (u32 i = 0; i < n; i++) { u32 k = gpu_put_vtx(&cv[i]); if (!i) vbase = k; }
    }
    double geo_d = 0; geo_draw_idx++;






    static u32 vmap[MAXV]; const u32 *vm = NULL; u32 nk = n;
    static int nullvtx = -1; if (nullvtx < 0) { const char *e = getenv("NULLVTX"); nullvtx = !(e && atoi(e) == 0); }
    if (L.pm >= 2 && n && nullvtx && vch != 1) {
        u32 vsz = vload_stride(&L), off = (u32)__builtin_popcount(L.lo & 0x1FF), all = L.pm == 2 ? 0xFFu : 0xFFFFu;
        for (u32 i = 0; i < n; i++) {
            const u8 *q = data + (size_t)i * vsz + off;
            u32 ix = L.pm == 2 ? q[0] : (u32)(q[0] << 8 | q[1]);
            if (ix == all) { if (!vm) { for (u32 k = 0; k < i; k++) vmap[k] = k; vm = vmap; nk = i; } g_null_vtx++; }
            else if (vm) vmap[nk++] = i;
        }
    }
    #define VM(x) (vm ? vm[x] : (x))
    #define TRI(i, j, k) do { u32 i_ = VM(i), j_ = VM(j), k_ = VM(k); if (geo_stats) geo_d += tri_screens(&cv[i_], &cv[j_], &cv[k_]); \
        if (md) md_tri(&cv[i_], &cv[j_], &cv[k_], i_, j_, k_); \
        if (gpu) gpu_tri(vbase + i_, vbase + j_, vbase + k_); else clip_tri(&cv[i_], &cv[j_], &cv[k_]); } while (0)
    if (vch != 1)
    switch (prim) {
    case 0x00: case 0x08: case 0x10: case 0x18: case 0x20: {
        static u32 tix[MAXV * 3 + 6];
        u32 nt = prim_tri_indices(prim, nk, tix);
        for (u32 t = 0; t + 2 < nt; t += 3) TRI(tix[t], tix[t + 1], tix[t + 2]);
        break; }
    case 0x28: if (!lp) goto nolp; for (u32 i = 0; i + 1 < nk; i += 2) lp_line(&cv[VM(i)], &cv[VM(i + 1)]); g_lp_drawn++; break;
    case 0x30: if (!lp) goto nolp; for (u32 i = 0; i + 1 < nk; i++) lp_line(&cv[VM(i)], &cv[VM(i + 1)]); g_lp_drawn++; break;
    case 0x38: if (!lp) goto nolp; for (u32 i = 0; i < nk; i++) lp_point(&cv[VM(i)]); g_lp_drawn++; break;
    nolp:
    default: { void unimpl(const char *, const char *, ...);
        unimpl(prim == 0x28 ? "lines" : prim == 0x30 ? "line strip" : prim == 0x38 ? "points" : "primitive type",
               "primitive %02x drawn as nothing (%u vertices)", op, n); break; }
    }
    #undef TRI
    #undef VM
    if (vch == 0) vc_store(vck, vbase, n, vci0, vcsnap);
    if (g_pos_comps) garbage_report(frame_no + 1, geo_draw_idx, g_pos_bad, g_pos_comps, g_cp[0xA0] & 0x03FFFFFF);
    g_pos_comps = g_pos_bad = 0;
    if ((g_bp[0x00] >> 19) & 1) {
        if (!zfreeze_seen && !zslope.valid && zref.have) zslope_from_last3(zref.raw, zref.vsz, 3, &zref.L);
        zfreeze_seen = 1; g_zfreeze_draws++;
    } else if (n >= 3 && prim <= 0x20 && p > data) {
        u32 vsz = (u32)(p - data) / n;
        if (zfreeze_seen) zslope_from_last3(data, vsz, n, &L);
        else if (vsz <= 256) { memcpy(zref.raw, data + (size_t)(n - 3) * vsz, 3 * vsz); zref.vsz = vsz; zref.L = L; zref.have = 1; }
    }
    geo_frame += geo_d;
    if (geo_d > geo_draw_max) { geo_draw_max = geo_d; geo_draw_max_idx = geo_draw_idx; }
    if (gpu) { g_gpu_prims++; if (drawlog) gpu_flush_batch(); }
    if (pd_tested) { fr_draws++; fr_hidden += pd_zfail == pd_tested; pd_tested = pd_zfail = 0; }
    if (drawlog) drawlog_line(op, n); else dl_idx++;
    return (u32)(p - data);
}








int render_test_post_transform(void) {
    u32 save[0x1100]; memcpy(save, g_xf, sizeof save);
    int bad = 0;
    for (int i = 0; i < 12; i++) g_xf[i] = 0;
    for (int r = 0; r < 3; r++) { float one = 1; memcpy(&g_xf[r * 4 + r], &one, 4); }
    for (int r = 0; r < 3; r++) for (int c = 0; c < 4; c++) {
        float v = c == r ? 0.5f : c == 3 ? 0.25f : 0; memcpy(&g_xf[0x500 + (10 + r) * 4 + c], &v, 4);
    }
    Vtx v; memset(&v, 0, sizeof v); v.nrm[0] = 3; v.nrm[2] = 4; v.texmtx[0] = 0; v.col[0][0] = 51; v.col[0][1] = 102;
    float e[3] = {0, 0, 0}, out[3];
    g_xf[0x1012] = 1;
    g_xf[0x1040] = (1u << 7) | (1u << 1);
    g_xf[0x1050] = 10;
    texgen(&v, e, 0, out);
    if (fabsf(out[0] - 1.75f) > 1e-5f || fabsf(out[1] - 0.25f) > 1e-5f || fabsf(out[2] - 2.25f) > 1e-5f) bad++;
    g_xf[0x1050] = 10 | 0x100;
    texgen(&v, e, 0, out);
    if (fabsf(out[0] - 0.55f) > 1e-5f || fabsf(out[1] - 0.25f) > 1e-5f || fabsf(out[2] - 0.65f) > 1e-5f) bad++;
    g_xf[0x1040] = (2u << 4);
    texgen(&v, e, 0, out);
    if (fabsf(out[0] - 0.2f) > 1e-5f || fabsf(out[1] - 0.4f) > 1e-5f) bad++;
    g_xf[0x1040] = (1u << 7) | (1u << 1); g_xf[0x1012] = 0;
    texgen(&v, e, 0, out);
    if (fabsf(out[0] - 3) > 1e-5f || fabsf(out[2] - 4) > 1e-5f) bad++;
    memcpy(g_xf, save, sizeof save);
    return bad;
}




int render_test_tmem_preload(void) {
    int bad = 0, sg = gpu; gpu = 0;
    u32 sbp[0x100]; memcpy(sbp, g_bp, sizeof sbp);
    const u32 A = 0x01F00000; u8 sram[128]; memcpy(sram, g_mem + A, sizeof sram);
    static u8 stm[0x8000]; memcpy(stm, tmem + 0x2000, sizeof stm);
    #define TPX(t, i, k) ((t) && (t)->rgba ? (t)->rgba[4 * (i) + (k)] : 999)
    for (int i = 0; i < 16; i++) { g_mem[A + 2 * i] = 0xFC; g_mem[A + 2 * i + 1] = 0x00; }
    g_bp[0x60] = A >> 5; g_bp[0x61] = 0x100; g_bp[0x62] = 0; g_bp[0x63] = 1; render_bp(0x63);
    memset(g_mem + A, 0, 32);
    g_bp[0x88] = 3 | 3 << 10 | 5u << 20; g_bp[0x8C] = 0x100 | 1u << 21; g_bp[0x94] = A >> 5; g_bp[0x98] = 0;
    frame_no++;
    TexEnt *t = get_texture(0);
    if (TPX(t, 5, 0) != 255 || TPX(t, 5, 1) != 0 || TPX(t, 5, 3) != 255) bad++;
    for (int i = 0; i < 16; i++) { g_mem[A + 2 * i] = 0x80; g_mem[A + 2 * i + 1] = 0x1F; }
    render_bp(0x63);
    t = get_texture(0);
    if (TPX(t, 5, 2) != 255 || TPX(t, 5, 0) != 0) bad++;
    memset(g_mem + A, 0, 32);
    g_bp[0x8C] = 0x100;
    frame_no++;
    t = get_texture(0);
    if (TPX(t, 5, 2) != 0 || TPX(t, 5, 3) != 0) bad++;
    for (int i = 0; i < 16; i++) {
        g_mem[A + 2 * i] = 0xFF; g_mem[A + 2 * i + 1] = 0x11; g_mem[A + 32 + 2 * i] = 0x22; g_mem[A + 32 + 2 * i + 1] = 0x33;
    }
    g_bp[0x61] = 0x200; g_bp[0x62] = 0x300; g_bp[0x63] = 1 | 3u << 15; render_bp(0x63);
    memset(g_mem + A, 0, 64);
    g_bp[0x88] = 3 | 3 << 10 | 6u << 20; g_bp[0x8C] = 0x200 | 1u << 21; g_bp[0x90] = 0x300;
    frame_no++;
    t = get_texture(0);
    if (TPX(t, 9, 0) != 0x11 || TPX(t, 9, 1) != 0x22 || TPX(t, 9, 2) != 0x33 || TPX(t, 9, 3) != 0xFF) bad++;
    #undef TPX
    memcpy(g_bp, sbp, sizeof sbp); memcpy(g_mem + A, sram, sizeof sram); memcpy(tmem + 0x2000, stm, sizeof stm); TMEM_ALL();
    gpu = sg;
    return bad;
}



int render_test_nbt_gpu(void) {
    VLoad L; int bad = 0;
    memset(&L, 0, sizeof L); L.nm = 1; L.ncnt = 9; L.nreps = 1;           bad += vload_nbt_gpu(&L) != 1;
    L.nm = 2; L.nreps = 1;                                                bad += vload_nbt_gpu(&L) != 1;
    L.nreps = 3;                                                          bad += vload_nbt_gpu(&L) != 0;
    L.nm = 1; L.nreps = 1; L.ncnt = 3;                                    bad += vload_nbt_gpu(&L) != 0;
    L.ncnt = 9; L.tm[5] = 1;                                              bad += vload_nbt_gpu(&L) != 0;
    L.tm[5] = 0; L.tm[3] = 1;                                             bad += vload_nbt_gpu(&L) != 1;
    L.nm = 0;                                                             bad += vload_nbt_gpu(&L) != 0;
    return bad;
}




int render_test_texcache(void) {
    int bad = 0, sg = gpu; gpu = 0;
    u32 sbp[0x100]; memcpy(sbp, g_bp, sizeof sbp);
    const u32 A = 0x01C00000, N = 1500, SZ = 32;
    static u8 sram[1500 * 32]; memcpy(sram, g_mem + A, sizeof sram);
    for (u32 i = 0; i < N; i++) for (u32 b = 0; b < SZ; b++) g_mem[A + i * SZ + b] = (u8)(i * 7 + b);
    g_bp[0x88] = 3 | 3 << 10 | 1u << 20; g_bp[0x8C] = 0; g_bp[0x98] = 0;
    unsigned long long u0, u1, u2;
    frame_no++; u0 = g_tex_uploads;
    for (u32 i = 0; i < N; i++) { g_bp[0x94] = (A + i * SZ) >> 5; get_texture(0); }
    u1 = g_tex_uploads;
    frame_no++;
    for (u32 i = 0; i < N; i++) { g_bp[0x94] = (A + i * SZ) >> 5; get_texture(0); }
    u2 = g_tex_uploads;
    if (u1 - u0 != N) bad++;
    if (u2 - u1 != 0) bad++;
    if (g_tex_thrash_said) bad++;
    memcpy(g_mem + A, sram, sizeof sram); memcpy(g_bp, sbp, sizeof sbp);
    gpu = sg;
    return bad;
}



int render_test_tmem_log(void) {
    int bad = 0, sg = gpu, sf = texhash_fast; gpu = 0; texhash_fast = 1;
    u32 sbp[0x100]; memcpy(sbp, g_bp, sizeof sbp);
    const u32 A = 0x01F00000; static u8 sram[256]; memcpy(sram, g_mem + A, sizeof sram);
    static u8 stm[0x8000], stl[0x400]; memcpy(stm, tmem + 0x1000, sizeof stm); memcpy(stl, tmem + 0x80000, sizeof stl);
    #define TPX(t, i, k) ((t) && (t)->rgba ? (t)->rgba[4 * (i) + (k)] : 999)
    #define FILL(hi, lo) for (int i = 0; i < 64; i++) { g_mem[A + 2 * i] = (hi); g_mem[A + 2 * i + 1] = (lo); }
    FILL(0xFC, 0x00);
    g_bp[0x60] = A >> 5; g_bp[0x61] = 0x100; g_bp[0x62] = 0; g_bp[0x63] = 1; render_bp(0x63);
    g_bp[0x88] = 3 | 3 << 10 | 5u << 20; g_bp[0x8C] = 0x100 | 1u << 21; g_bp[0x94] = A >> 5; g_bp[0x98] = 0;
    frame_no++;
    TexEnt *t = get_texture(0);
    if (TPX(t, 5, 0) != 255 || TPX(t, 5, 2) != 0) bad++;
    unsigned long long sk = g_tmem_skips;
    g_bp[0x64] = (A + 128) >> 5; g_bp[0x65] = (0x80000 >> 9) | 1u << 10; render_bp(0x65);
    t = get_texture(0);
    if (TPX(t, 5, 0) != 255 || g_tmem_skips != sk + 1) bad++;
    FILL(0x80, 0x1F); render_bp(0x63);
    t = get_texture(0);
    if (TPX(t, 5, 2) != 255 || TPX(t, 5, 0) != 0) bad++;
    FILL(0x83, 0xE0);
    g_bp[0x61] = 0xFF; g_bp[0x63] = 2; render_bp(0x63);
    t = get_texture(0);
    if (TPX(t, 5, 1) != 255 || TPX(t, 5, 2) != 0) bad++;
    for (int k = 0; k < 70; k++) render_bp(0x65);
    t = get_texture(0);
    if (TPX(t, 5, 1) != 255) bad++;
    #undef FILL
    #undef TPX
    memcpy(g_bp, sbp, sizeof sbp); memcpy(g_mem + A, sram, sizeof sram);
    memcpy(tmem + 0x1000, stm, sizeof stm); memcpy(tmem + 0x80000, stl, sizeof stl); TMEM_ALL();
    gpu = sg; texhash_fast = sf;
    return bad;
}


int render_test_color_texgen(void) {
    u32 save[0x1100]; memcpy(save, g_xf, sizeof save);
    int bad = 0;
    Vtx v; memset(&v, 0, sizeof v);
    for (int k = 0; k < 4; k++) v.col[0][k] = v.col[1][k] = 255;
    v.pos[2] = -5;
    g_xf[0x1009] = 1;
    g_xf[0x100E] = 2; g_xf[0x1010] = 2;
    g_xf[0x100C] = 0xFFFF00FF; g_xf[0x100A] = 0x80400000;
    g_xf[0x103F] = 1; g_xf[0x1040] = 2u << 4;
    float e[3] = {0, 0, -5}, lit[4];
    lit_color(&v, 0, e, lit);
    CVtx o; memset(&o, 0, sizeof o);
    to_clip(&v, &o);
    if (fabsf(o.tc[0][0] - lit[0] / 255.f) > 1e-4f || fabsf(o.tc[0][1] - lit[1] / 255.f) > 1e-4f) bad++;
    if (fabsf(lit[1] - 255.f) < 1 || o.tc[0][1] > 0.9f) bad++;
    memcpy(g_xf, save, sizeof save);
    return bad;
}




int render_test_projected_texcoords(void) {
    int bad = 0;
    static const float P[3][3] = {{-0.9f, -0.9f, 1.0f}, {0.9f, -0.8f, 8.0f}, {0.0f, 0.9f, 3.0f}};
    CVtx cv3[3]; SVtx sv[3];
    u32 sxf[8]; memcpy(sxf, &g_xf[0x101A], sizeof sxf); u32 s59 = g_bp[0x59];
    float vp[6] = {320, -240, 16777215, 342 + 320, 342 + 240, 16777215};
    memcpy(&g_xf[0x101A], vp, sizeof vp); g_bp[0x59] = (171u << 10) | 171u;
    for (int k = 0; k < 3; k++) {
        memset(&cv3[k], 0, sizeof cv3[k]);
        float w = P[k][2]; cv3[k].c[0] = P[k][0] * w; cv3[k].c[1] = P[k][1] * w; cv3[k].c[2] = -0.5f * w; cv3[k].c[3] = w;
        float u = P[k][0] * 0.5f + 0.5f, v = 0.5f - P[k][1] * 0.5f;
        float tp[3] = {u * w, v * w, w};
        float to[3] = {u, v, 1};
        tc_store(&cv3[k], 0, tp); tc_store(&cv3[k], 1, to);
        clip_to_screen(&cv3[k], &sv[k]);
    }
    int tproj[8]; tc_proj_flags(&sv[0], &sv[1], &sv[2], tproj);
    if (!tproj[0] || tproj[1]) bad++;
    const SVtx *a = &sv[0], *b = &sv[1], *c = &sv[2];
    float area = (b->x - a->x) * (c->y - a->y) - (c->x - a->x) * (b->y - a->y), inv = 1.0f / area;
    float px = (a->x + b->x + c->x) / 3 + 0.25f, py = (a->y + b->y + c->y) / 3 - 0.5f;
    float w0 = ((b->x - px) * (c->y - py) - (c->x - px) * (b->y - py)) * inv;
    float w1 = ((c->x - px) * (a->y - py) - (a->x - px) * (c->y - py)) * inv, w2 = 1 - w0 - w1;
    float rw = 1.0f / (w0 * a->w + w1 * b->w + w2 * c->w), tc[8][2];
    tc_pixel(a, b, c, w0, w1, w2, rw, 2, tproj, tc);
    if (fabsf(tc[0][0] - px / 640.0f) > 1e-3f || fabsf(tc[0][1] - py / 480.0f) > 1e-3f) bad++;
    float o0 = (w0 * a->tc[1][0] + w1 * b->tc[1][0] + w2 * c->tc[1][0]) * rw;
    if (tc[1][0] != o0) bad++;
    memcpy(&g_xf[0x101A], sxf, sizeof sxf); g_bp[0x59] = s59;
    return bad;
}





int render_test_ws_texgen(void) {
    extern unsigned g_xf_gen;
    int bad = 0, save = ws_state; u32 sxf[0x60], sreg[14], scp30 = g_cp[0x30], scp40 = g_cp[0x40];
    memcpy(sxf, g_xf, sizeof sxf); memcpy(sreg, &g_xf[0x1012], 4); memcpy(sreg + 1, &g_xf[0x1020], 7 * 4); memcpy(sreg + 8, &g_xf[0x103F], 4 * 4);
    #define SETR(row, a, b, c, d) do { float t_[4] = {a, b, c, d}; for (int i_ = 0; i_ < 4; i_++) memcpy(&g_xf[(row) * 4 + i_], &t_[i_], 4); } while (0)
    float c = 0.8f, s = 0.6f, P0 = 1.2f, P1 = 0, zero = 0;
    SETR(0, c, 0, s, 1); SETR(1, 0, 1, 0, 2); SETR(2, -s, 0, c, -5);

    SETR(3, 0.5f * P0 * c + 0.5f * s, 0, 0.5f * P0 * s - 0.5f * c, 0.5f * P0 * 1 + 2.5f);
    SETR(4, 0, -0.5f, 0, 0); SETR(5, s, 0, -c, 5);


    SETR(6, 0.48f, -0.35f, 0.01f, 2.1f); SETR(7, 0, 0.5f, 0, 0); SETR(8, 0, -0.7f, -0.7f, 3);
    memcpy(&g_xf[0x1020], &P0, 4); memcpy(&g_xf[0x1021], &P1, 4); memcpy(&g_xf[0x1022], &P0, 4); memcpy(&g_xf[0x1023], &zero, 4);


    { float q = 1e-5f, aa = 0.0003f, bb = 90.0f;
      SETR(9, aa * 0.5f * P0 * c + bb * q * (-s), 0, aa * 0.5f * P0 * s + bb * q * c, aa * 0.5f * P0 + bb * q * (-5));
      SETR(10, 0, -0.5f, 0, 0); SETR(11, q * (-s), 0, q * c, q * (-5)); }
    g_xf[0x1026] = 0; g_xf[0x1012] = 0; g_xf[0x103F] = 3;
    g_xf[0x1040] = (1u << 1); g_xf[0x1041] = (1u << 1); g_xf[0x1042] = (1u << 1);
    g_cp[0x30] = 0u | 3u << 6 | 6u << 12 | 9u << 18; g_cp[0x40] = 0;
    ws_state = 1; g_xf_gen++; render_ws_detect();
    bad += !(g_ws_tmask & 1) || fabsf(g_ws_beta[0] - 0.5f) > 1e-3f;
    bad += (g_ws_tmask >> 1) & 1;
    bad += (g_ws_tmask >> 2) & 1;
    Vtx v; memset(&v, 0, sizeof v); v.pos[0] = 1; v.pos[1] = 2; v.pos[2] = 3; v.texmtx[0] = 3; float e[3] = {0}, o1[3], o0[3];
    texgen(&v, e, 0, o1); { u32 m = g_ws_tmask; g_ws_tmask = 0; texgen(&v, e, 0, o0); g_ws_tmask = m; }
    bad += fabsf(o1[0] - (0.75f * o0[0] + 0.125f * o0[2])) > 1e-4f || o1[1] != o0[1] || o1[2] != o0[2];
    ws_state = 0; g_xf_gen++; render_ws_detect(); bad += g_ws_tmask != 0;
    ws_state = 1; g_xf[0x1026] = 1; g_xf_gen++; render_ws_detect(); bad += g_ws_tmask != 0;
    #undef SETR
    memcpy(g_xf, sxf, sizeof sxf); memcpy(&g_xf[0x1012], sreg, 4); memcpy(&g_xf[0x1020], sreg + 1, 7 * 4); memcpy(&g_xf[0x103F], sreg + 8, 4 * 4);
    g_cp[0x30] = scp30; g_cp[0x40] = scp40; ws_state = save; g_xf_gen++; render_ws_detect();
    return bad;
}


int render_test_widescreen(void) {
    int bad = 0, save = ws_state; u32 sx[7]; memcpy(sx, &g_xf[0x1020], sizeof sx);
    float in[6] = {1.5f, 0.2f, 2.0f, -0.1f, -1.0f, -2.0f}, p[6];
    memcpy(&g_xf[0x1020], in, sizeof in);
    g_xf[0x1026] = 0; ws_state = 1; render_proj(p);
    if (fabsf(p[0] - 1.125f) > 1e-6f || fabsf(p[1] - 0.15f) > 1e-6f || p[2] != 2.0f || p[3] != -0.1f || p[4] != -1.0f || p[5] != -2.0f) bad++;
    g_xf[0x1026] = 1; render_proj(p);
    if (memcmp(p, in, sizeof in)) bad++;
    g_xf[0x1026] = 0; ws_state = 0; render_proj(p);
    if (memcmp(p, in, sizeof in)) bad++;
    int sw = g_xfb_w, sh = g_xfb_h, xw, xh, d[4];
    g_xfb_w = 640; g_xfb_h = 480; ws_state = 1; render_xfb_view(1920, 1080, &xw, &xh, d);
    if (d[0] != 0 || d[1] != 0 || d[2] != 1920 || d[3] != 1080) bad++;
    render_xfb_view(1280, 960, &xw, &xh, d);
    if (d[2] != 1280 || d[3] != 720 || d[1] != 120) bad++;
    g_xfb_w = sw; g_xfb_h = sh; ws_state = save; memcpy(&g_xf[0x1020], sx, sizeof sx);
    return bad;
}

float render_test_gl_viewport_w(void) { return gpu && gs_valid ? gs_cur.vp[0] : 0; }
int render_test_vertex_paths(int cases) {
    u32 save_cp[256]; memcpy(save_cp, g_cp, sizeof save_cp);
    unsigned seed = 0x5EED1234u;
    #define R32() (seed ^= seed << 13, seed ^= seed >> 17, seed ^= seed << 5, seed)
    static u8 vbytes[4096];
    int bad = 0;
    u32 nv0 = (u32)gpu_nv;
    for (int c = 0; c < cases; c++) {
        g_cp[0x50] = R32() & 0x1FFFF; g_cp[0x60] = R32() & 0xFFFF;
        g_cp[0x30] = R32(); g_cp[0x40] = R32() & 0xFFFFFF;
        g_cp[0x70] = R32(); g_cp[0x80] = R32(); g_cp[0x90] = R32();
        if (c & 1) g_cp[0x70] |= 1u << 9 | 1u << 31;
        for (int a = 0; a < 12; a++) { g_cp[0xA0 + a] = 0x00100000u + (R32() & 0xFFFF) * 32; g_cp[0xB0 + a] = R32() & 0xFF; }
        for (u32 i = 0; i < sizeof vbytes; i++) vbytes[i] = (u8)R32();
        for (u32 i = 0; i < 0x10000; i += 4) { u32 v = R32(); memcpy(g_mem + 0x00100000u + (R32() & 0x3FFFFF), &v, 4); }
        VLoad L; VProg P; vload_init(&L, 0); vprog_init(&P, &L);
        const u8 *pa = vbytes, *pb = vbytes;
        for (int k = 0; k < 4; k++) {
            Vtx v; memset(&v, 0, sizeof v);
            gpu_nv = 0; pa = decode_vtx(pa, &L, &v); u32 sa; sa = gpu_put_raw(&v, 7); (void)sa;
            u32 ref[GPU_VW]; memcpy(ref, gpu_vbuf, sizeof ref);
            gpu_nv = 0; u32 sb; pb = gpu_decode_put(pb, &P, 7, &sb);
            int diff = pa != pb;
            for (int w = 0; w < GPU_VW && !diff; w++) {
                u32 x = ref[w], y = gpu_vbuf[w];
                int nan = w < 32 && (x & 0x7FFFFFFFu) > 0x7F800000u && (y & 0x7FFFFFFFu) > 0x7F800000u;
                if (x != y && !nan) diff = 1;
            }
            if (diff) {
                if (bad++ < 3) fprintf(stderr, "[selftest] vertex paths differ: case %d vertex %d VCD %08x %08x VAT %08x %08x %08x "
                                       "(bytes %d vs %d)\n", c, k, g_cp[0x50], g_cp[0x60], g_cp[0x70], g_cp[0x80], g_cp[0x90],
                                       (int)(pa - vbytes), (int)(pb - vbytes));
                break;
            }
        }
        {
            const u8 *pr = vbytes, *ps = vbytes; u32 st = vload_stride(&L);
            for (int k = 0; k < 4; k++) {
                Vtx a, b; memset(&a, 0, sizeof a); pr = decode_vtx(pr, &L, &a); decode_pos(ps, &L, &b); ps += st;
                if (pr != ps || a.pnmtx != b.pnmtx || memcmp(a.pos, b.pos, sizeof a.pos)) {
                    if (bad++ < 3) fprintf(stderr, "[selftest] position-only decode differs: case %d vertex %d (bytes %d vs %d)\n",
                                           c, k, (int)(pr - vbytes), (int)(ps - vbytes));
                    break;
                }
            }
        }
        {
            static u32 ref4[4 * GPU_VW];
            const u8 *pr = vbytes;
            for (int k = 0; k < 4; k++) { Vtx v; memset(&v, 0, sizeof v); gpu_nv = 0; pr = decode_vtx(pr, &L, &v); gpu_put_raw(&v, 7); memcpy(ref4 + k * GPU_VW, gpu_vbuf, GPU_VW * 4); }
            gpu_nv = 0; u32 first; const u8 *pp = gpu_decode_prim(vbytes, &P, 7, 4, &first);
            int diff = pp != pr || first != 0 || gpu_nv != 4;
            for (int w = 0; w < 4 * GPU_VW && !diff; w++) {
                u32 x = ref4[w], y = gpu_vbuf[w];
                int nan = w % GPU_VW < 32 && (x & 0x7FFFFFFFu) > 0x7F800000u && (y & 0x7FFFFFFFu) > 0x7F800000u;
                if (x != y && !nan) diff = 1;
            }
            if (diff && bad++ < 3) fprintf(stderr, "[selftest] primitive decode differs from the reference: case %d VCD %08x %08x "
                                           "VAT %08x %08x %08x (bytes %d vs %d)\n", c, g_cp[0x50], g_cp[0x60], g_cp[0x70], g_cp[0x80],
                                           g_cp[0x90], (int)(pp - vbytes), (int)(pr - vbytes));
        }
    }
    #undef R32
    gpu_nv = (int)nv0;
    memcpy(g_cp, save_cp, sizeof save_cp);
    { extern unsigned g_cp_gen; g_cp_gen++; }
    return bad;
}

static void write_png_px(const char *path, int w, int h, const u8 *px, int rowbytes);
static void write_png(const char *path, int w, int h) { write_png_px(path, w, h, &efb[0][0][0], EFB_W * 4); }
static void write_png_px(const char *path, int w, int h, const u8 *px, int rowbytes) {
#define PX(y, x, c) px[(size_t)(y) * rowbytes + (x) * 4 + (c)]
#ifdef NO_PNG

    char bp[600]; snprintf(bp, sizeof bp, "%s", path);
    char *dot = strrchr(bp, '.'); if (dot) strcpy(dot, ".bmp");
    FILE *bf = fopen(bp, "wb");
    if (!bf) return;
    int stride = (w * 3 + 3) & ~3;
    u32 sz = 54 + (u32)stride * h;
    u8 hd[54] = {'B', 'M'};
    #define PUT32(o, v) do { u32 _v = (v); hd[o] = _v; hd[o+1] = _v >> 8; hd[o+2] = _v >> 16; hd[o+3] = _v >> 24; } while (0)
    PUT32(2, sz); PUT32(10, 54); PUT32(14, 40); PUT32(18, w); PUT32(22, h); hd[26] = 1; hd[28] = 24; PUT32(34, (u32)stride * h);
    #undef PUT32
    fwrite(hd, 1, 54, bf);
    u8 *line = calloc(1, stride);
    for (int y = h - 1; y >= 0; y--) {
        for (int x = 0; x < w; x++) { line[3*x] = PX(y, x, 2); line[3*x+1] = PX(y, x, 1); line[3*x+2] = PX(y, x, 0); }
        fwrite(line, 1, stride, bf);
    }
    free(line); fclose(bf);
#else
    FILE *f = fopen(path, "wb");
    if (!f) return;
    png_structp png = png_create_write_struct(PNG_LIBPNG_VER_STRING, 0, 0, 0);
    png_infop info = png_create_info_struct(png);
    png_init_io(png, f);
    png_set_IHDR(png, info, w, h, 8, PNG_COLOR_TYPE_RGB, PNG_INTERLACE_NONE, PNG_COMPRESSION_TYPE_DEFAULT, PNG_FILTER_TYPE_DEFAULT);
    png_write_info(png, info);
    u8 *row = malloc(w * 3);
    for (int y = 0; y < h; y++) {
        for (int x = 0; x < w; x++) { row[3 * x] = PX(y, x, 0); row[3 * x + 1] = PX(y, x, 1); row[3 * x + 2] = PX(y, x, 2); }
        png_write_row(png, row);
    }
    png_write_end(png, 0);
    png_destroy_write_struct(&png, &info);
    free(row);
    fclose(f);
#endif
#undef PX
}





static void gpu_readback_rect(int x0, int y0, int w, int h, int depth);
void render_efb_set_for_test(int x, int y, const u8 rgba[4], float z) { memcpy(efb[y][x], rgba, 4); zbuf[y][x] = z; }
u32 render_efb_peek(u32 addr) {
    int x = (addr >> 2) & 0x3FF, y = (addr >> 12) & 0x3FF, z = (addr >> 22) & 1;
    if (x >= EFB_W || y >= EFB_H) return 0;
    { void hwcov_gxfeat(int); hwcov_gxfeat(13); }
    { static int said; if (!said++) fprintf(stderr, "[render] the game reads the %s directly (EFB peek at %d,%d): answered from the "
                                            "picture drawn so far (02 #272)\n", z ? "depth buffer" : "screen", x, y); }





    if (gpu) {
        static int tile = -1; if (tile < 0) { const char *e = getenv("PEEK_TILE"); tile = !(e && *e == '0'); }

        if (tile) PROF_DO(PH_READBACK, gpu_readback_rect(x & ~15, y & ~15, 16, 16, z)); else PROF_DO(PH_READBACK, gpu_readback_rect(0, 0, EFB_W, EFB_H, z));
    }
    u32 val;
    if (z) { double d = zbuf[y][x] * 16777215.0 + 0.5; val = d <= 0 ? 0 : d >= 16777215.0 ? 0xFFFFFFu : (u32)d; }
    else {
        const u8 *p = efb[y][x];
        u32 a = (g_bp[0x43] & 7) == 1 ? p[3] : 0xFF;
        val = a << 24 | (u32)p[0] << 16 | (u32)p[1] << 8 | p[2];
    }
    { int gx_peek_late_on(void); void gx_peek_answer(int, int, int, u32);
      if (gx_peek_late_on()) gx_peek_answer(x, y, z, val); }
    return val;
}



static void peekq_start(int x, int y, int z);
void render_efb_peek_late(u32 addr) {
    int x = (addr >> 2) & 0x3FF, y = (addr >> 12) & 0x3FF, z = (addr >> 22) & 1;
    if (x >= EFB_W || y >= EFB_H) return;
    { void hwcov_gxfeat(int); hwcov_gxfeat(13); }
    if (!gpu) { render_efb_peek(addr); return; }
    PROF_DO(PH_READBACK, peekq_start(x, y, z));
}







unsigned g_xfb_copies;
unsigned long long g_ram_xfb_frames;
static void gpu_show_rgba(int w, int h, const u8 *rgba); static int in_dump_list(int f);
static const u8 *ram_rgba; static int ram_w, ram_h;
const u8 *ram_xfb_last(int *w, int *h) { *w = ram_w; *h = ram_h; return ram_rgba; }
void render_ram_xfb(const u8 *p) {
    u32 w, h; memcpy(&w, p, 4); memcpy(&h, p + 4, 4);
    const u8 *yuv = p + 8;
    static u8 *rgba; static size_t cap;
    if ((size_t)w * h * 4 > cap) { cap = (size_t)w * h * 4; rgba = realloc(rgba, cap); if (!rgba) { cap = 0; return; } }
    for (u32 i = 0; i < w * h / 2; i++) {
        if (!(yuv[4 * i] | yuv[4 * i + 1] | yuv[4 * i + 2] | yuv[4 * i + 3])) {
            memcpy(rgba + 8 * i, "\0\0\0\xff\0\0\0\xff", 8); continue; }


        int y0 = yuv[4 * i] - 16, u = yuv[4 * i + 1] - 128, y1 = yuv[4 * i + 2] - 16, v = yuv[4 * i + 3] - 128;
        int rv = 1596 * v, guv = -392 * u - 813 * v, bu = 2017 * u;
        for (int k = 0; k < 2; k++) {
            int yy = 1164 * (k ? y1 : y0);
            int r = (yy + rv) / 1000, g = (yy + guv) / 1000, b = (yy + bu) / 1000;
            u8 *o = rgba + 8 * i + 4 * k;
            o[0] = r < 0 ? 0 : r > 255 ? 255 : r; o[1] = g < 0 ? 0 : g > 255 ? 255 : g; o[2] = b < 0 ? 0 : b > 255 ? 255 : b; o[3] = 255;
        }
    }
    ram_w = (int)w; ram_h = (int)h; ram_rgba = rgba;
    { void hwcov_gxfeat(int); hwcov_gxfeat(12); }
    if (!g_ram_xfb_frames++) fprintf(stderr, "[render] the game writes its pictures into the XFB itself (%ux%u, no copy - e.g. a Bink video): "
                                     "shown from RAM (02 #271)\n", w, h);
    { int ok = w >= 480 && w <= 640 && h >= 400 && h <= 480; g_xfb_w = ok ? (int)w : 640; g_xfb_h = ok ? (int)h : 480; }
    frame_no++;
    if (gpu) { extern volatile int g_in_render; double t = perf_now(); int gt = !gx_on_worker(); if (gt) g_in_render = 1;
               PROF_DO(PH_PRESENT, gpu_show_rgba((int)w, (int)h, rgba)); prof_frame(); if (gt) g_in_render = 0; perf_present += perf_now() - t; }
    perf_frame();
    { void bench_frame(void); bench_frame(); }
    if (dump_dir && (dump_list_n ? in_dump_list(frame_no) : frame_no >= dump_from && frame_no % dump_every == 0)) {
        char path[512]; snprintf(path, sizeof path, "%s/frame_%05d.png", dump_dir, frame_no);
        write_png_px(path, (int)w, (int)h, rgba, (int)w * 4);
    }
    {

        int clip_wants(void) __attribute__((weak)); void clip_picture(const u8 *, int, int, int) __attribute__((weak));
        void clip_test_poll(void) __attribute__((weak));
        if (clip_test_poll) clip_test_poll();
        static int ce = -1; if (ce < 0) ce = getenv("CLIP_OUT") && *getenv("CLIP_OUT") && clip_wants;
        if (ce && clip_wants()) clip_picture(rgba, (int)w, (int)h, (int)w * 4);
    }
}






unsigned long long g_ram_xfb_checks;
static unsigned last_copies = ~0u, last_copy_vi; static u64 last_hash;
void ram_xfb_reset(void) { last_copies = ~0u; last_copy_vi = 0; last_hash = 0; g_ram_xfb_frames = 0; }
const u8 *ram_xfb_last(int *w, int *h);
void ram_xfb_field(u32 vtrdcr, u32 piccfg, u32 t, u32 b) {
    static int on = -1; if (on < 0) { const char *e = getenv("RAMXFB"); on = !e || atoi(e); }
    if (!on) return;
    extern unsigned g_vi_fields;
    static u8 *buf; static size_t cap;
    unsigned c = __atomic_load_n(&g_xfb_copies, __ATOMIC_SEQ_CST);
    if (c != last_copies) { last_copies = c; last_copy_vi = g_vi_fields; last_hash = 0; return; }
    if (g_vi_fields - last_copy_vi < 30) return;
    u32 vtr = vtrdcr >> 16, dcr = vtrdcr & 0xFFFF, pic = piccfg >> 16;
    if (!(dcr & 1)) return;
    int interlaced = !(dcr & 4);
    u32 acv = (vtr >> 4) & 0x3FF, w = ((pic >> 8) & 0x7F) * 16, fs = (pic & 0xFF) * 32;
    u32 h = interlaced ? 2 * acv : acv;
    if (w < 64 || w > 720 || h < 64 || h > 576 || fs < w * 2) return;
    u32 top = (t & 0x00FFFFFFu) << ((t & 0x10000000u) ? 5 : 0), bot = (b & 0x00FFFFFFu) << ((b & 0x10000000u) ? 5 : 0);
    if (!interlaced || !bot) bot = top + fs / 2;
    u32 rows = interlaced ? acv : h;
    if (!top || top + rows * fs > MEM1_SIZE || (interlaced && bot + rows * fs > MEM1_SIZE)) return;
    g_ram_xfb_checks++;
    u64 hs = 0xcbf29ce484222325ull;
    for (u32 y = 0; y < h; y++) {
        const u8 *src = g_mem + (interlaced ? ((y & 1) ? bot : top) + (y >> 1) * fs : top + y * fs);
        for (u32 x = 0; x < w * 2; x += 8) { u64 v; memcpy(&v, src + x, 8); hs = (hs ^ v) * 0x100000001b3ull; }
    }
    if (hs == last_hash) return;
    int first = !last_hash; last_hash = hs;
    if (first && c) return;
    size_t need = 8 + (size_t)w * h * 2;
    if (need > cap) { cap = need; buf = realloc(buf, cap); if (!buf) { cap = 0; return; } }
    memcpy(buf, &w, 4); memcpy(buf + 4, &h, 4);
    for (u32 y = 0; y < h; y++)
        memcpy(buf + 8 + (size_t)y * w * 2, g_mem + (interlaced ? ((y & 1) ? bot : top) + (y >> 1) * fs : top + y * fs), w * 2);
    void gx_ram_xfb(const u8 *rec, u32 n); gx_ram_xfb(buf, (u32)need);
}










static const char *shots_dir;
static int shots_every = 600, shots_max = 1000, shots_timer_taken, shots_jpg;
static unsigned shots_next_field;
static volatile int marks_req;
static int marks_done;
static double shots_t0;
static int *dump_list, dump_list_max; static unsigned dump_exit_at;
#define PCWAV_Q 8
static volatile int pcwav_mark[PCWAV_Q]; static volatile unsigned pcwav_at[PCWAV_Q];


PF_HOOK_DECL(g_pf_hook_field);
void render_field_hook(void) {
    {

        PF_HOOK_CLEAR(g_pf_hook_field);
        int any = dump_exit_at != 0;
        for (int i = 0; i < PCWAV_Q; i++) any |= pcwav_mark[i] != 0;
        if (any) PF_HOOK_SET(g_pf_hook_field);
    }
    for (int i = 0; i < PCWAV_Q; i++) {
        int n = pcwav_mark[i];
        if (!n || g_vi_fields < pcwav_at[i]) continue;
        pcwav_mark[i] = 0;
        char path[600]; snprintf(path, sizeof path, "%s/mark%d_pc.wav", shots_dir, n);
        int hostaudio_save_recent(const char *path, double secs); extern unsigned g_pcclip_underruns, g_pcclip_gap_ms;
        int ok = hostaudio_save_recent(path, 6.0);
        fprintf(stderr, "[mark] %d: your PC's sound output (the last 6 s, as the speakers got it) %s%s", n,
                ok > 0 ? "-> " : "", ok > 0 ? path : ok == 0 ? "not available (no sound device / sound off)" : "COULD NOT WRITE");
        if (ok > 0) {
            fprintf(stderr, " - %u underrun(s), %u ms of silence from them\n", g_pcclip_underruns, g_pcclip_gap_ms);
            char lp[600]; snprintf(lp, sizeof lp, "%s/shots.txt", shots_dir);
            FILE *lf = fopen(lp, "a");
            if (lf) { fprintf(lf, "#pc mark%d underruns=%u gap_ms=%u\n", n, g_pcclip_underruns, g_pcclip_gap_ms); fclose(lf); }
        } else fprintf(stderr, "\n");
    }
    if (dump_exit_at && g_vi_fields >= dump_exit_at) {
        fprintf(stderr, "[render] DUMP_LIST: last frame %d saved, exiting (DUMP_EXIT)\n", dump_list_max);
        { extern void stats_print(void); stats_print(); } fflush(stderr); _exit(0);
    }
}
unsigned long long g_shots_taken;
static double perf_now(void);
static volatile int mark_check, mark_frame;
static volatile unsigned mark_field;




static volatile int mark_kind[256];

static int burst_left, burst_mark; static unsigned burst_next;


#define MARK_KINDS 5
static const char *const MARK_WHAT[MARK_KINDS] = {"looks wrong (F8 / controller Back)", "sounds wrong (F9)", "fix this texture (F10)",
                                                  "slowdown (Ctrl+F8 / controller Back + D-pad Up)", "something happened (Ctrl+F9 / controller Back + D-pad Right)"};
static const char *const MARK_WORD[MARK_KINDS] = {"looks", "sounds", "texture", "slow", "event"};
static volatile int texmark_req;
int shot_mark_kind(int sound) {
    int n = __atomic_add_fetch(&marks_req, 1, __ATOMIC_SEQ_CST);
    if (sound < 0 || sound >= MARK_KINDS) sound = 0;
    mark_kind[n & 255] = sound;
    if (sound == 2) __atomic_store_n(&texmark_req, n, __ATOMIC_SEQ_CST);
    mark_frame = frame_no; mark_field = g_vi_fields; mark_check = n;
    int s = shots_t0 > 0 ? (int)(perf_now() - shots_t0) : 0;
    fprintf(stderr, "[mark] %d at VI field %u (%d:%02d into the run) - %s%s\n", n, g_vi_fields, s / 60, s % 60,
            MARK_WHAT[sound], shots_dir ? "" : " - not recording, so no snapshot (only this log line)");
    if (shots_dir)
        for (int i = 0; i < PCWAV_Q; i++)
            if (!pcwav_mark[i]) { pcwav_at[i] = g_vi_fields + 120; pcwav_mark[i] = n; PF_HOOK_SET(g_pf_hook_field); break; }
    return n;
}
int shot_mark(void) { return shot_mark_kind(0); }
int shots_enabled(void) { return shots_dir != NULL; }


void shots_poll(void) {
    int n = mark_check;
    if (!n || g_vi_fields - mark_field < 60) return;
    mark_check = 0;
    if (frame_no == mark_frame)
        fprintf(stderr, "[mark] %d: the game drew NO new frame in the second after the mark (still frame %d) - the picture "
                "is frozen%s\n", n, frame_no, shots_dir ? "; its snapshot comes with the next frame" : "");
}
static int marks_pending(void) { return __atomic_load_n(&marks_req, __ATOMIC_SEQ_CST) != marks_done; }
static int in_dump_list(int f) {
    for (int i = 0; i < dump_list_n; i++) if (dump_list[i] == f) return 1;
    return 0;
}

static long qoi_write(const char *path, int w, int h) {
    u8 *o = malloc((size_t)w * h * 4 + 22), *p = o;
    if (!o) return 0;
    const u8 hd[14] = {'q', 'o', 'i', 'f', (u8)(w >> 24), (u8)(w >> 16), (u8)(w >> 8), (u8)w,
                       (u8)(h >> 24), (u8)(h >> 16), (u8)(h >> 8), (u8)h, 3, 0};
    memcpy(p, hd, 14); p += 14;





    u8 seen[64][3] = {{0}}, seen_ok[64] = {0}, pr = 0, pg = 0, pb = 0;
    int run = 0;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            u8 r = efb[y][x][0], g = efb[y][x][1], b = efb[y][x][2];
            if (r == pr && g == pg && b == pb) {
                if (++run == 62) { *p++ = 0xC0 | (run - 1); run = 0; }
                continue;
            }
            if (run) { *p++ = 0xC0 | (run - 1); run = 0; }
            int hsh = (r * 3 + g * 5 + b * 7 + 255 * 11) % 64;
            if (seen_ok[hsh] && seen[hsh][0] == r && seen[hsh][1] == g && seen[hsh][2] == b) *p++ = (u8)hsh;
            else {
                seen[hsh][0] = r; seen[hsh][1] = g; seen[hsh][2] = b; seen_ok[hsh] = 1;
                int dr = (signed char)(r - pr), dg = (signed char)(g - pg), db = (signed char)(b - pb);
                int drg = dr - dg, dbg = db - dg;
                if (dr >= -2 && dr <= 1 && dg >= -2 && dg <= 1 && db >= -2 && db <= 1)
                    *p++ = 0x40 | (dr + 2) << 4 | (dg + 2) << 2 | (db + 2);
                else if (dg >= -32 && dg <= 31 && drg >= -8 && drg <= 7 && dbg >= -8 && dbg <= 7) {
                    *p++ = 0x80 | (dg + 32); *p++ = (u8)((drg + 8) << 4 | (dbg + 8));
                } else { *p++ = 0xFE; *p++ = r; *p++ = g; *p++ = b; }
            }
            pr = r; pg = g; pb = b;
        }
    if (run) *p++ = 0xC0 | (run - 1);
    static const u8 end[8] = {0, 0, 0, 0, 0, 0, 0, 1};
    memcpy(p, end, 8); p += 8;
    long n = (long)(p - o);
    FILE *f = fopen(path, "wb");
    if (f) { if (fwrite(o, 1, n, f) != (size_t)n) n = 0; fclose(f); } else n = 0;
    free(o);
    return n;
}




int render_test_qoi(const char *path) {
    static u8 save[64][EFB_W][3];
    int h = 64, bad = 0;
    for (int y = 0; y < h; y++) for (int x = 0; x < EFB_W; x++) { memcpy(save[y][x], efb[y][x], 3); }
    u32 rng = 12345;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < EFB_W; x++) {
            rng = rng * 1103515245u + 12345u;
            int k = (rng >> 16) % 10;
            u8 *e = efb[y][x];
            if (k < 3) { e[0] = e[1] = e[2] = 0; }
            else if (k < 5 && x) memcpy(e, efb[y][x - 1], 3);
            else if (k < 6) { e[0] = (u8)(x * 3); e[1] = (u8)(y * 5); e[2] = (u8)(x + y); }
            else if (k < 8) { static const u8 pal[6][3] = {{200, 0, 0}, {0, 100, 0}, {0, 0, 77}, {255, 255, 255},
                                                            {31, 62, 93}, {128, 64, 32}};
                              memcpy(e, pal[(rng >> 20) % 6], 3); }
            else { e[0] = (u8)(rng >> 8); e[1] = (u8)(rng >> 16); e[2] = (u8)(rng >> 24); }
        }
    efb[0][0][0] = 200; efb[0][0][1] = efb[0][0][2] = 0;
    efb[0][1][0] = efb[0][1][1] = efb[0][1][2] = 0;
    long n = qoi_write(path, EFB_W, h);
    FILE *f = fopen(path, "rb");
    u8 *d = n > 0 ? malloc((size_t)n) : 0;
    if (!f || !d || fread(d, 1, (size_t)n, f) != (size_t)n) { if (f) fclose(f); free(d); return EFB_W * h; }
    fclose(f);
    u8 idx[64][4] = {{0}}, px[4] = {0, 0, 0, 255};
    long pos = 14; int run = 0;
    for (int i = 0; i < EFB_W * h; i++) {
        if (run > 0) run--;
        else if (pos < n - 8) {
            u8 b1 = d[pos++];
            if (b1 == 0xFE) { px[0] = d[pos]; px[1] = d[pos + 1]; px[2] = d[pos + 2]; pos += 3; }
            else if (b1 == 0xFF) { memcpy(px, d + pos, 4); pos += 4; }
            else if ((b1 & 0xC0) == 0x00) memcpy(px, idx[b1], 4);
            else if ((b1 & 0xC0) == 0x40) { px[0] += ((b1 >> 4) & 3) - 2; px[1] += ((b1 >> 2) & 3) - 2; px[2] += (b1 & 3) - 2; }
            else if ((b1 & 0xC0) == 0x80) { u8 b2 = d[pos++]; int vg = (b1 & 0x3F) - 32;
                px[0] += vg - 8 + ((b2 >> 4) & 15); px[1] += vg; px[2] += vg - 8 + (b2 & 15); }
            else run = b1 & 0x3F;
            memcpy(idx[(px[0] * 3 + px[1] * 5 + px[2] * 7 + px[3] * 11) % 64], px, 4);
        }
        const u8 *e = efb[i / EFB_W][i % EFB_W];
        if (px[0] != e[0] || px[1] != e[1] || px[2] != e[2]) bad++;
    }
    free(d);
    for (int y = 0; y < h; y++) for (int x = 0; x < EFB_W; x++) memcpy(efb[y][x], save[y][x], 3);
    return bad;
}

static int shots_raster_wanted(int f) {
    if (dump_dir && dump_list_n && (in_dump_list(f) || in_dump_list(f + 1))) return 1;
    if (!shots_dir || gpu) return 0;
    return marks_pending() || (burst_left > 0 && g_vi_fields + 2 >= burst_next) ||
           (shots_every > 0 && shots_timer_taken < shots_max && g_vi_fields + 8 >= shots_next_field);
}
static void gpu_readback(void);














#define XP_N 4
static struct { u32 base, lb, used; int ext, multi, cont; } xp[XP_N];
static int xp_split; static u32 xp_clock;
extern volatile u32 g_vi_fbs[8]; extern volatile int g_vi_nfbs;
static int vi_shows(u32 a) { for (int i = 0; i < g_vi_nfbs; i++) if (g_vi_fbs[i] == a) return 1; return 0; }
int xfb_part(u32 dst, u32 lb, int h, int drawn, int *line, int *ext) {
    *line = 0; *ext = h;
    if (!lb) return 0;
    xp_clock++;
    for (int i = 0; i < XP_N && drawn; i++) {
        if (!xp[i].lb || xp[i].lb != lb || dst <= xp[i].base || dst >= xp[i].base + (u32)EFB_H * lb || (dst - xp[i].base) % lb) continue;
        if (vi_shows(dst)) continue;
        int l = (int)((dst - xp[i].base) / lb), end = l + h;
        if (l > xp[i].ext) continue;
        if (!xp_split) { xp_split = 1; fprintf(stderr, "[render] split pictures: the game copies each picture to the XFB in parts "
                                               "(line %d of the picture at %08x) - put together and shown when complete (02 #256)\n", l, xp[i].base); }
        xp[i].used = xp_clock; xp[i].multi = 1; xp[i].cont = 1; *line = l;
        int complete = end >= xp[i].ext;
        if (end > xp[i].ext) xp[i].ext = end;
        *ext = xp[i].ext;
        return complete ? 1 : 2;
    }
    int k = 0;
    for (int i = 0; i < XP_N; i++) { if (xp[i].base == dst && xp[i].lb == lb) { k = i; break; } if (xp[i].used < xp[k].used) k = i; }
    if (xp[k].base != dst || xp[k].lb != lb) { xp[k].base = dst; xp[k].lb = lb; xp[k].ext = h; xp[k].multi = 0; }
    else if (xp[k].multi && !xp[k].cont) { xp[k].multi = 0; xp[k].ext = h; }
    xp[k].used = xp_clock; xp[k].cont = 0;
    if (!xp_split) return 0;
    if (xp[k].multi && h < xp[k].ext) return 2;
    if (g_vi_nfbs && !vi_shows(dst)) return 2;
    return 0;
}
void xfb_part_reset(void) { memset(xp, 0, sizeof xp); xp_split = 0; xp_clock = 0; g_vi_nfbs = 0; }











static int lp_on, lp_n, lp_N, lp_pending, lp_said, lp_exits; static u32 lp_dst;
unsigned long long g_layered_hidden;
int layered_pic(u32 dst, int *flush) {
    static int en = -1; if (en < 0) { const char *e = getenv("LAYERED"); en = !e || atoi(e); }
    *flush = 0;
    if (!en) return 0;
    if (dst != lp_dst) {
        if (lp_on) { *flush = lp_pending; if (lp_n > 0) lp_N = lp_n; }
        else if (lp_n >= 2 && lp_dst && vi_shows(lp_dst) && vi_shows(dst)) {
            lp_on = 1; lp_N = lp_n; { extern int g_layered_on; __atomic_store_n(&g_layered_on, 1, __ATOMIC_RELAXED); }
            if (!lp_said++) fprintf(stderr, "[render] layered pictures: the game copies each picture to the XFB in %d steps "
                                    "before showing it - only the finished picture is shown (02 #350)\n", lp_n);
        }
        lp_dst = dst; lp_n = 0; lp_pending = 0;
    }
    lp_n++;
    if (!lp_on) return 0;
    if (lp_n > 16) {
        lp_on = 0; lp_pending = 0;
        if (!lp_exits++) fprintf(stderr, "[render] layered pictures: more than 16 copies to one buffer - every copy is shown again\n");
        return 0;
    }
    int r = 2;
    if (lp_n >= lp_N) { lp_pending = 0; r = 0; }
    else { lp_pending = 1; g_layered_hidden++; }
    {   static int lg = -1; if (lg < 0) lg = getenv("LAYERED_LOG") != NULL;
        if (lg) fprintf(stderr, "[layered] frame %u copy %d of %d to %08x: %s%s\n", frame_no + 1, lp_n, lp_N, dst, r ? "kept" : "shown",
                        *flush ? " (the previous picture's kept layer shown first)" : ""); }
    return r;
}

int layered_vi_due(u32 fb) { if (lp_on && lp_pending && fb == lp_dst) { lp_pending = 0; return 1; } return 0; }
void layered_reset(void) { extern int g_layered_on; g_layered_on = 0; lp_on = lp_n = lp_N = lp_pending = lp_said = lp_exits = 0; lp_dst = 0; g_layered_hidden = 0; }



static int letterbox_line(int ch, int vi_lines, int interlaced) {
    return interlaced && vi_lines == ch && ch >= 200 && ch < 400 ? (480 - ch) / 2 : -1;
}


int render_test_split_pictures(void) {
    int bad = 0, l, e;
    const u32 LB = 1280, A = 0x0025cae0, B = 0x002f8ee0, S = 0x00395300;
    u32 s20 = g_bp[0x20], s21 = g_bp[0x21], s59 = g_bp[0x59];
    xfb_part_reset();

    for (int i = 0; i < 6; i++) if (xfb_part(i & 1 ? B : A, LB, i < 4 ? 448 : 240, 1, &l, &e) != 0) bad++;
    if (xp_split) bad++;

    if (xfb_part(A, LB, 304, 1, &l, &e) != 0 || xfb_part(A + 304 * LB, LB, 304, 0, &l, &e) != 0 || xp_split) bad++;

    xfb_part_reset();
    g_vi_fbs[0] = A; g_vi_fbs[1] = B; g_vi_nfbs = 2;
    for (int f = 0; f < 4; f++) {
        u32 P = f & 1 ? B : A;
        int top = xfb_part(P, LB, 226, 1, &l, &e);
        int clr = xfb_part(S, LB, 16, 0, &l, &e);
        int bot = xfb_part(P + 224 * LB, LB, 226, 1, &l, &e);
        int bl = l, be = e;
        int clr2 = xfb_part(S, LB, 2, 0, &l, &e) | xfb_part(S, LB, 16, 0, &l, &e);
        if (bot != 1 || bl != 224 || be != 450) bad++;
        if (f >= 2 && top != 2) bad++;
        if (f >= 1 && clr != 2) bad++;
        if (clr2 != 2) bad++;
    }

    {   const u32 C = 0x00100000; g_vi_fbs[2] = C; g_vi_nfbs = 3;
        for (int f = 0; f < 2; f++) {
            int s0 = xfb_part(C, LB, 160, 1, &l, &e), s1 = xfb_part(C + 150 * LB, LB, 160, 1, &l, &e);
            int s2 = xfb_part(C + 300 * LB, LB, 160, 1, &l, &e), e2 = e;
            if (s2 != 1 || e2 != 460 || (f && (s0 != 2 || s1 != 2))) bad++;
        }
        g_vi_nfbs = 2;
    }

    g_vi_fbs[1] = A + 304 * LB;
    int r1 = xfb_part(A, LB, 304, 1, &l, &e), r2 = xfb_part(A + 304 * LB, LB, 304, 1, &l, &e);
    int r3 = xfb_part(A, LB, 304, 1, &l, &e), r4 = xfb_part(A + 304 * LB, LB, 304, 1, &l, &e);
    if (r2 == 1 || r3 != 0 || r4 != 0) bad++;
    (void)r1;
    xfb_part_reset();

    if (letterbox_line(304, 304, 1) != 88 || letterbox_line(240, 240, 0) != -1 || letterbox_line(450, 450, 1) != -1 ||
        letterbox_line(304, 448, 1) != -1) bad++;

    int x0, y0, x1, y1;
    g_bp[0x20] = (u32)(226 + 342) | (u32)(0 + 342) << 12; g_bp[0x21] = (u32)(451 + 342) | (u32)(639 + 342) << 12;
    g_bp[0x59] = (u32)((224 + 342) / 2) << 10 | (u32)(342 / 2);
    scissor_efb(&x0, &y0, &x1, &y1);
    if (x0 != 0 || x1 != 639 || y0 != 2 || y1 != 227) bad++;
    g_bp[0x59] = (u32)(342 / 2) << 10 | (u32)(342 / 2);
    scissor_efb(&x0, &y0, &x1, &y1);
    if (y0 != 226 || y1 != 451) bad++;
    g_bp[0x20] = s20; g_bp[0x21] = s21; g_bp[0x59] = s59;
    return bad;
}

int render_test_layered_pictures(void) {
    int bad = 0, f;
    const u32 A = 0x0047a780, B = 0x005067a0, C = 0x00300000;
    u32 keepfbs[8]; int keepn = g_vi_nfbs; for (int i = 0; i < 8; i++) keepfbs[i] = g_vi_fbs[i];
    layered_reset();
    g_vi_fbs[0] = A; g_vi_fbs[1] = B; g_vi_nfbs = 2;

    for (int i = 0; i < 8; i++) if (layered_pic(i & 1 ? B : A, &f) != 0 || f) bad |= 1;
    if (lp_on) bad |= 1;

    layered_reset(); g_vi_fbs[0] = A; g_vi_nfbs = 1;
    for (int i = 0; i < 40; i++) if (layered_pic(A, &f) != 0 || f) bad |= 2;
    if (lp_on) bad |= 2;

    layered_reset(); g_vi_fbs[0] = A; g_vi_fbs[1] = B; g_vi_nfbs = 2;
    int shown = 0, kept = 0, flushes = 0;
    for (int p = 0; p < 10; p++)
        for (int k = 0; k < 4; k++) {
            int r = layered_pic(p & 1 ? B : A, &f); flushes += f;
            if (p >= 1) { if (r != (k == 3 ? 0 : 2)) bad |= 4; shown += r == 0; kept += r == 2; }
        }
    if (!lp_on || shown != 9 || kept != 27 || flushes) bad |= 4;

    int r1 = layered_pic(A, &f), r2 = layered_pic(A, &f), r3 = layered_pic(A, &f);
    if (r1 != 2 || r2 != 2 || r3 != 2) bad |= 8;
    int rb = layered_pic(B, &f);
    if (!f || rb != 2) bad |= 8;
    layered_pic(B, &f); if (layered_pic(B, &f) != 0) bad |= 8;

    layered_pic(A, &f); layered_pic(A, &f);
    if (layered_vi_due(B) || !layered_vi_due(A) || layered_vi_due(A)) bad |= 16;

    layered_reset(); g_vi_fbs[0] = A; g_vi_fbs[1] = B; g_vi_nfbs = 2;
    for (int k = 0; k < 2; k++) layered_pic(A, &f);
    layered_pic(B, &f);
    if (layered_pic(B, &f) != 0) bad |= 32;
    int a1 = layered_pic(A, &f), a2 = layered_pic(A, &f), a3 = layered_pic(A, &f);
    if (a1 != 2 || a2 != 0 || a3 != 0) bad |= 32;
    int b1 = layered_pic(B, &f), b2 = layered_pic(B, &f), b3 = layered_pic(B, &f);
    if (b1 != 2 || b2 != 2 || b3 != 0) bad |= 32;

    for (int i = 0; i < 20; i++) layered_pic(A, &f);
    if (lp_on || layered_pic(A, &f) != 0) bad |= 64;

    layered_reset(); g_vi_fbs[0] = A; g_vi_fbs[1] = B; g_vi_nfbs = 2;
    for (int i = 0; i < 3; i++) layered_pic(C, &f);
    layered_pic(A, &f); layered_pic(C, &f); layered_pic(C, &f); layered_pic(A, &f);
    if (lp_on) bad |= 128;
    layered_reset();
    for (int i = 0; i < 8; i++) g_vi_fbs[i] = keepfbs[i]; g_vi_nfbs = keepn;
    return bad;
}
static int shots_from_xc;






#include "rt_mkdirs.h"
int hdtex_write_png(const char *path, int w, int h, const unsigned char *rgba);
unsigned long long g_texmark_written;
static void texmark_write(int n) {
    const char *base = getenv("TEXMARK_DIR");
    if (!base || !*base) base = shots_dir;
    if (!base || !*base) { fprintf(stderr, "[texmark] mark %d: no folder to write to (TEXMARK_DIR / SHOTS_DIR not set) - only this line\n", n); return; }
    char dir[700]; snprintf(dir, sizeof dir, "%s/mark%d_textures", base, n);
    rt_mkdirs(dir);
    char lp[760]; snprintf(lp, sizeof lp, "%s/textures.txt", dir);
    FILE *lf = fopen(lp, "w");
    if (!lf) { fprintf(stderr, "[texmark] mark %d: COULD NOT WRITE %s\n", n, lp); return; }
    fprintf(lf, "# Sentinel F10 \"fix this texture\" mark %d, frame %u, VI field %u: the textures drawn in that frame\n# <HD pack name> <w>x<h> fmt <f> <hd = an HD replacement was shown | ->\n", n, frame_no, g_vi_fields);
    const char *mx = getenv("TEXMARK_MAX"); int cap = mx && atoi(mx) > 0 ? atoi(mx) : 400, k = 0, skipped = 0;
    for (int i = 0; i < ntex_cached; i++) {
        TexEnt *t = &texcache[i];
        if (t->used != frame_no || !t->rgba || (t->key[0] & PRELOAD_KEY) == PRELOAD_KEY) continue;
        if (k >= cap) { skipped++; continue; }
        int fmt = (int)t->key[3], ci = fmt >= 8 && fmt <= 10;
        u32 a = t->key[4] & 0xFFFFF; int nb = ci ? (fmt == 8 ? 32 : fmt == 9 ? 512 : 32768) : 0;
        if (a + (u32)nb > sizeof tmem) nb = (int)(sizeof tmem - a);
        unsigned long long tx, tl; char name[120];
        if (!hdtex_key(t->key[0], t->w, t->h, fmt, ci ? tmem + a : 0, nb, &tx, &tl)) continue;
        if (ci) snprintf(name, sizeof name, "tex1_%dx%d_%016llx_%016llx_%d", t->w, t->h, tx, tl, fmt);
        else snprintf(name, sizeof name, "tex1_%dx%d_%016llx_%d", t->w, t->h, tx, fmt);
        char pp[900]; snprintf(pp, sizeof pp, "%s/%s.png", dir, name);
        if (hdtex_write_png(pp, t->w, t->h, t->rgba)) g_texmark_written++;
        fprintf(lf, "%s %dx%d fmt %d %s %d\n", name, t->w, t->h, fmt, t->hd ? "hd" : "-", k);
        k++;
    }
    if (skipped) fprintf(lf, "# %d more not written (TEXMARK_MAX %d)\n", skipped, cap);
    fclose(lf);
    fprintf(stderr, "[texmark] mark %d: %d texture(s) drawn in frame %u -> %s%s\n", n, k, frame_no, dir,
            k ? "" : " (none: nothing textured was drawn, or the software renderer skipped this frame)");
}

#include "shotscore.h"
unsigned long long g_shots_poor;
static void shots_frame(int h) {
    if (!shots_dir) return;
    { int rr_jump_active(void) __attribute__((weak)); if (rr_jump_active && rr_jump_active()) return; }
    {
        static const char *tm; static int init;
        if (!init) { init = 1; tm = getenv("SHOTS_TEST_MARKS"); }
        if (tm && *tm && g_vi_fields >= (unsigned)atoi(tm)) {
            const char *q = tm; while (*q >= '0' && *q <= '9') q++;
            shot_mark_kind(*q == 's' ? 1 : *q == 't' ? 2 : *q == 'w' ? 3 : *q == 'e' ? 4 : 0);
            while (*tm && *tm != ',') tm++;
            if (*tm) tm++;
        }
    }
    int mreq = __atomic_load_n(&marks_req, __ATOMIC_SEQ_CST), mark = mreq != marks_done;
    int due = shots_every > 0 && g_vi_fields >= shots_next_field && shots_timer_taken < shots_max;
    int burst = !mark && burst_left > 0 && g_vi_fields >= burst_next;
    if (!mark && !due && !burst) return;
    if (!gpu && !raster_on) return;
    if (gpu) gpu_readback_from(shots_from_xc && xc_fbo ? xc_fbo : gpu_fbo);
    char path[600];
    long n;
    if (shots_jpg) {
        static u8 *rgb; if (!rgb) rgb = malloc((size_t)EFB_W * EFB_H * 3);
        for (int y = 0; y < h; y++) for (int x = 0; x < EFB_W; x++) memcpy(rgb + ((size_t)y * EFB_W + x) * 3, efb[y][x], 3);
        if (rgb && due && !mark && !burst && shot_poor(rgb, EFB_W, h, EFB_W * 3)) {


            if (g_shots_poor++ == 0) fprintf(stderr, "[shots] a near-black / flat play snapshot was not saved (tried again ~1 s later)\n");
            shots_next_field = g_vi_fields + 60;
            return;
        }
        long hdtex_write_jpg(const char *path, int w, int h, const unsigned char *rgb, int quality);
        snprintf(path, sizeof path, "%s/shot_%06d.jpg", shots_dir, frame_no);
        n = rgb ? hdtex_write_jpg(path, EFB_W, h, rgb, 88) : 0;
    } else {
        snprintf(path, sizeof path, "%s/shot_%06d.qoi", shots_dir, frame_no);
        n = qoi_write(path, EFB_W, h);
    }
    if (due) { shots_timer_taken++; shots_next_field = g_vi_fields + shots_every; }
    char kind[40];
    if (mark) {
        marks_done = mreq;
        snprintf(kind, sizeof kind, "mark%d", mreq);
        burst_left = 4; burst_mark = mreq; burst_next = g_vi_fields + 8;
    } else if (burst) {
        snprintf(kind, sizeof kind, "mark%d.b%d", burst_mark, 5 - burst_left);
        burst_left--; burst_next = g_vi_fields + 8;
    } else snprintf(kind, sizeof kind, "timer");
    g_shots_taken++;
    char lp[600]; snprintf(lp, sizeof lp, "%s/shots.txt", shots_dir);
    FILE *lf = fopen(lp, "a");
    if (lf) {
        if (mark) fprintf(lf, "%d %u %s %s\n", frame_no, g_vi_fields, kind, MARK_WORD[mark_kind[mreq & 255] % MARK_KINDS]);
        else fprintf(lf, "%d %u %s\n", frame_no, g_vi_fields, kind);
        fclose(lf);
    }
    if (mark || !n || g_shots_taken <= 1)
        fprintf(stderr, "[shot] frame %d (VI field %u) %s -> %s%s\n", frame_no, g_vi_fields, kind, path,
                n ? "" : " - COULD NOT WRITE (folder missing or disk full?)");
    if (due && shots_timer_taken == shots_max)
        fprintf(stderr, "[shot] %d timed snapshots taken: no more timed ones this run (marks still save one)\n", shots_max);
}






static void fullshots_frame(int xh) {
    static int init, nf, next; static unsigned *fl; static const char *dir;
    if (!init) {
        init = 1; dir = getenv("SHOTS_FULL_DIR"); const char *e = getenv("SHOTS_FULL");
        if (dir && *dir && e && *e) {
            for (const char *s = e; *s; s++) if (*s == ',') nf++;
            fl = calloc((size_t)nf + 1, sizeof *fl); nf = 0;
            for (const char *s = e; *s; ) { fl[nf++] = (unsigned)strtoul(s, 0, 10); while (*s && *s != ',') s++; if (*s) s++; }
            fprintf(stderr, "[fullshot] %d snapshot(s) to draw at full size into %s\n", nf, dir);
        } else dir = 0;
    }
    if (!dir || next >= nf || (unsigned)frame_no < fl[next]) return;
    unsigned f = fl[next];
    while (next < nf && fl[next] <= (unsigned)frame_no) next++;
    if (gpu) gpu_readback_from(shots_from_xc && xc_fbo ? xc_fbo : gpu_fbo);
    int W = gpu && gpu_rb_full ? gpu_rb_W : EFB_W, S = gpu && gpu_rb_full ? gpu_rb_S : 1, H = xh * S;
    u8 *rgb = malloc((size_t)W * H * 3);
    if (rgb) {
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++) {
                const u8 *p = gpu && gpu_rb_full ? gpu_rb_full + ((size_t)(gpu_rb_H - 1 - y) * W + x) * 4 : efb[y][x];
                memcpy(rgb + ((size_t)y * W + x) * 3, p, 3);
            }
        char path[700]; snprintf(path, sizeof path, "%s/full_%u.jpg", dir, f);
        long hdtex_write_jpg(const char *path, int w, int h, const unsigned char *rgb, int quality);
        long n = hdtex_write_jpg(path, W, H, rgb, 92);
        fprintf(stderr, "[fullshot] picture %d (snapshot %u, VI field %u): %dx%d -> %s%s\n", (int)frame_no, f, g_vi_fields, W, H, path, n ? "" : " - COULD NOT WRITE");
        free(rgb);
    }
    if (next >= nf) { fprintf(stderr, "[fullshot] all %d drawn - done\n", nf); fflush(stderr); exit(0); }
}
static void shots_init(void) {
    const char *dl = getenv("DUMP_LIST");
    if (dl && *dl) {
        for (const char *s = dl; *s; s++) if (*s == ',') dump_list_n++;
        dump_list = calloc(dump_list_n + 1, sizeof *dump_list); dump_list_n = 0;
        for (const char *s = dl; *s; ) {
            dump_list[dump_list_n] = atoi(s);
            if (dump_list[dump_list_n] > dump_list_max) dump_list_max = dump_list[dump_list_n];
            dump_list_n++;
            while (*s && *s != ',') s++;
            if (*s) s++;
        }
    }
    shots_dir = getenv("SHOTS_DIR");
    if (shots_dir && !*shots_dir) shots_dir = NULL;
    if (getenv("SHOTS_EVERY")) shots_every = atoi(getenv("SHOTS_EVERY"));
    if (getenv("SHOTS_MAX")) shots_max = atoi(getenv("SHOTS_MAX"));
    shots_jpg = getenv("SHOTS_FORMAT") && !strcmp(getenv("SHOTS_FORMAT"), "jpg");
    shots_next_field = shots_every;
    shots_t0 = perf_now();
    if (shots_dir) {
        char lp[600]; snprintf(lp, sizeof lp, "%s/shots.txt", shots_dir);
        FILE *lf = fopen(lp, "w");
        if (lf) { fprintf(lf, "# frame vi_field kind (render.c shots_frame; tools/shotcompare.py)\n"); fclose(lf); }
        fprintf(stderr, "[shot] snapshots on: %s every %d VI fields (~%d s) and at every mark (F8 / Back = looks wrong, F9 = sounds wrong: picture + 4-frame burst + PC sound)%s\n",
                shots_dir, shots_every, shots_every / 60, lf ? "" : " - FOLDER NOT WRITABLE");
    }
}









static void efb_px(int x, int y, int half, int depth, u8 out[4]) {
    int n = half ? 2 : 1, acc[4] = {0, 0, 0, 0};
    for (int dy = 0; dy < n; dy++)
        for (int dx = 0; dx < n; dx++) {
            int sx = x * n + dx, sy = y * n + dy;
            if (sx >= EFB_W) sx = EFB_W - 1;
            if (sy >= EFB_H) sy = EFB_H - 1;
            if (depth) {
                u32 z = (u32)(zbuf[sy][sx] * 16777215.f + 0.5f);
                acc[0] += (z >> 16) & 255; acc[1] += (z >> 8) & 255; acc[2] += z & 255; acc[3] += 255;
            } else for (int k = 0; k < 4; k++) acc[k] += efb[sy][sx][k];
        }
    for (int k = 0; k < 4; k++) out[k] = (u8)(acc[k] / (n * n));
}


static void efb_pack_to_ram(const u8 *src, int ow, int oh, int fmt, int depth, u32 dst, u32 stride) {
    int bpp = depth ? (fmt == 0 ? 4 : fmt == 3 || fmt == 0xB || fmt == 0xC ? 16 : fmt == 6 ? 32 : 8)
                    : (fmt == 0 ? 4 : fmt == 3 || fmt == 4 || fmt == 5 || fmt == 0xB || fmt == 0xC ? 16 : fmt == 6 ? 32 : 8);
    int bw = bpp == 4 ? 8 : bpp == 8 ? 8 : 4, bh = bpp == 4 ? 8 : 4;
    cw_note(dst, stride * (u32)((oh + bh - 1) / bh) * (bpp == 32 ? 2u : 1u));
    int bx_n = (ow + bw - 1) / bw, by_n = (oh + bh - 1) / bh;
    for (int by = 0; by < by_n; by++) {
        u32 row = dst + (u32)by * stride;
        for (int bx = 0; bx < bx_n; bx++) {
            u8 blk[64]; memset(blk, 0, sizeof blk);
            for (int py = 0; py < bh; py++)
                for (int px = 0; px < bw; px++) {
                    int x = bx * bw + px, y = by * bh + py, i = py * bw + px;
                    const u8 *c = src + 4 * ((size_t)(y < oh ? y : oh - 1) * ow + (x < ow ? x : ow - 1));
                    u8 r = c[0], g = c[1], b = c[2], a = c[3];

                    switch (bpp) {
                    case 4: {
                        u8 q = r >> 4;
                        blk[i / 2] |= (i & 1) ? q : (u8)(q << 4);
                        break; }
                    case 8:
                        blk[i] = depth ? (fmt == 9 ? g : fmt == 0xA ? b : r)
                                       : fmt == 2 ? (u8)((a & 0xF0) | (r >> 4)) : fmt == 7 ? a
                                       : fmt == 9 ? g : fmt == 0xA ? b : r;
                        break;
                    case 16: {
                        u16 o;
                        if (depth) o = fmt == 0xC ? (u16)(g << 8 | b) : fmt == 0xB ? (u16)(g << 8 | r) : (u16)(r << 8 | g);
                        else if (fmt == 3) o = (u16)(a << 8 | r);
                        else if (fmt == 4) o = (u16)(((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3));
                        else if (fmt == 5) o = a >= 0xE0 ? (u16)(0x8000 | ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3))
                                                         : (u16)(((a >> 5) << 12) | ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4));
                        else if (fmt == 0xB) o = (u16)(r << 8 | g);
                        else o = (u16)(g << 8 | b);
                        blk[2 * i] = (u8)(o >> 8); blk[2 * i + 1] = (u8)o;
                        break; }
                    default:
                        blk[2 * i] = depth ? 0xFF : a; blk[2 * i + 1] = r;
                        blk[32 + 2 * i] = g; blk[32 + 2 * i + 1] = b;
                    }
                }
            int bytes = bpp == 32 ? 64 : 32;
            u32 at = row + (u32)bx * bytes;
#ifndef GC_WRITE_WATCH
            u8 *hp = host_ptr(at, bytes, 1);
            if (hp && (at & 0x01FFFFFF) + bytes <= 0x01800000) { memcpy(hp, blk, bytes); continue; }
#endif
            for (int k = 0; k < bytes; k++) wr8(at + k, blk[k]);
        }
    }
    { void hdtex_note_copy(u32 dst, u32 len); hdtex_note_copy(dst, (u32)by_n * stride); }
}

static void efb_copy_to_texture(u32 v) {
    int x0 = g_bp[0x49] & 0x3FF, y0 = (g_bp[0x49] >> 10) & 0x3FF;
    int w = (g_bp[0x4A] & 0x3FF) + 1, h = ((g_bp[0x4A] >> 10) & 0x3FF) + 1;
    int half = (v >> 9) & 1, intensity = (v >> 15) & 1;
    int fmt = ((v >> 4) & 7) | (((v >> 3) & 1) << 3);
    int pixfmt = g_bp[0x43] & 7, depth = pixfmt == 3;
    int no_alpha = pixfmt == 0 || pixfmt == 2;
    u32 dst = gx_ram_addr(g_bp[0x4B]), stride = (g_bp[0x4D] & 0x3FF) * 32;
    int ow = half ? w / 2 : w, oh = half ? h / 2 : h;
    if (ow <= 0 || oh <= 0) return;
    int ox = half ? x0 / 2 : x0, oy = half ? y0 / 2 : y0;

    int bpp = depth ? (fmt == 0 ? 4 : fmt == 3 || fmt == 0xB || fmt == 0xC ? 16 : fmt == 6 ? 32 : 8)
                    : (fmt == 0 ? 4 : fmt == 3 || fmt == 4 || fmt == 5 || fmt == 0xB || fmt == 0xC ? 16 : fmt == 6 ? 32 : 8);
    int bw = bpp == 4 ? 8 : bpp == 8 ? 8 : 4, bh = bpp == 4 ? 8 : 4;
    int bx_n = (ow + bw - 1) / bw, by_n = (oh + bh - 1) / bh;



    static u8 *src; static size_t srccap;
    size_t need = (size_t)ow * oh * 4;
    if (srccap < need) { free(src); srccap = need; src = malloc(need); }
    for (int y = 0; y < oh; y++) {
        if (half && !depth) {
            int sy0 = (oy + y) * 2, sy1 = sy0 + 1;
            if (sy0 >= EFB_H) sy0 = EFB_H - 1;
            if (sy1 >= EFB_H) sy1 = EFB_H - 1;
            const u8 (*r0)[4] = efb[sy0], (*r1)[4] = efb[sy1];
            u8 *c = src + 4 * (size_t)y * ow;
            for (int x = 0; x < ow; x++, c += 4) {
                int sx0 = (ox + x) * 2, sx1 = sx0 + 1;
                if (sx0 >= EFB_W) sx0 = EFB_W - 1;
                if (sx1 >= EFB_W) sx1 = EFB_W - 1;
                for (int k = 0; k < 4; k++) c[k] = (u8)((r0[sx0][k] + r0[sx1][k] + r1[sx0][k] + r1[sx1][k]) >> 2);
            }
        } else if (half && depth) {
            int sy0 = (oy + y) * 2, sy1 = sy0 + 1;
            if (sy0 >= EFB_H) sy0 = EFB_H - 1;
            if (sy1 >= EFB_H) sy1 = EFB_H - 1;
            u8 *c = src + 4 * (size_t)y * ow;
            for (int x = 0; x < ow; x++, c += 4) {
                int sx0 = (ox + x) * 2, sx1 = sx0 + 1;
                if (sx0 >= EFB_W) sx0 = EFB_W - 1;
                if (sx1 >= EFB_W) sx1 = EFB_W - 1;
                u32 z0 = (u32)(zbuf[sy0][sx0] * 16777215.f + 0.5f), z1 = (u32)(zbuf[sy0][sx1] * 16777215.f + 0.5f);
                u32 z2 = (u32)(zbuf[sy1][sx0] * 16777215.f + 0.5f), z3 = (u32)(zbuf[sy1][sx1] * 16777215.f + 0.5f);
                c[0] = (u8)((((z0 >> 16) & 255) + ((z1 >> 16) & 255) + ((z2 >> 16) & 255) + ((z3 >> 16) & 255)) >> 2);
                c[1] = (u8)((((z0 >> 8) & 255) + ((z1 >> 8) & 255) + ((z2 >> 8) & 255) + ((z3 >> 8) & 255)) >> 2);
                c[2] = (u8)(((z0 & 255) + (z1 & 255) + (z2 & 255) + (z3 & 255)) >> 2);
                c[3] = 255;
            }
        } else
            for (int x = 0; x < ow; x++) efb_px(ox + x, oy + y, half, depth, src + 4 * ((size_t)y * ow + x));
        for (int x = 0; x < ow; x++) {
            u8 *c = src + 4 * ((size_t)y * ow + x);
            if (no_alpha && !depth) c[3] = 255;
            if (intensity && !depth && fmt <= 3) {
                int Y = (66 * c[0] + 129 * c[1] + 25 * c[2] + 128) / 256 + 16;
                c[0] = (u8)(Y > 255 ? 255 : Y);
            }
        }
    }
    efb_pack_to_ram(src, ow, oh, fmt, depth, dst, stride);
    g_efb_copies++;
    {

        static int cp = -1; if (cp < 0) cp = getenv("COPY_PROBES") != NULL;
        if (cp && ow * oh <= 16) {
            fprintf(stderr, "[probe] %dx%d at %d,%d fmt %d%s -> %08x:", ow, oh, ox, oy, fmt, depth ? " (depth)" : "", dst);
            for (int i = 0; i < ow * oh; i++) fprintf(stderr, " %02x%02x%02x%02x", src[4 * i], src[4 * i + 1], src[4 * i + 2], src[4 * i + 3]);
            fprintf(stderr, "\n");
        }
    }
}



static void layered_show_kept(void) {
    if (gpu) { extern volatile int g_in_render; double t = perf_now(); int gt = !gx_on_worker(); if (gt) g_in_render = 1;
               int keep = gpu_present_xc; gpu_present_xc = 1; PROF_DO(PH_PRESENT, gpu_present()); gpu_present_xc = keep; prof_frame();
               if (gt) g_in_render = 0; double d = perf_now() - t; perf_present += d; g_perf_present_total += d; }
    perf_frame();
    { void bench_frame(void); bench_frame(); }
}

void render_vi_fb(u32 fb) { if (gpu && layered_vi_due(fb)) layered_show_kept(); }
void render_bp(u32 reg) {
    tev_bp_update(reg);
    if (reg == 0x00) {
        static u32 prev_gen;
        if (((g_bp[0x00] >> 19) & 1) && !((prev_gen >> 19) & 1) && !zfreeze_seen && zref.have)
            zslope_from_last3(zref.raw, zref.vsz, 3, &zref.L);
        prev_gen = g_bp[0x00];
    }
    if (reg == 0x63 && g_bp[0x63]) tmem_preload();
    if (reg == 0x65) {
        u32 src = gx_ram_addr(g_bp[0x64]);
        u32 dst = (g_bp[0x65] & 0x3FF) << 9, cnt = ((g_bp[0x65] >> 10) & 0x7FF) * 32;
        if (gpu) efbq_need(src, cnt);
        for (u32 i = 0; i < cnt && dst + i < sizeof tmem; i++) tmem[dst + i] = (u8)rd8(src + i);
        tmem_wrote(dst, dst + cnt);

    }
    if (reg == 0x52) {
        u32 v = g_bp[0x52];
        int to_xfb = (v >> 14) & 1, clear = (v >> 11) & 1;
        if (!to_xfb) mdump_efb_copy(clear);
        {

            void hdtex_note_copy(u32 dst, u32 len);
            u32 cw = (g_bp[0x4A] & 0x3FF) + 1, chh = ((g_bp[0x4A] >> 10) & 0x3FF) + 1;
            hdtex_note_copy((g_bp[0x4B] & 0xFFFFFF) << 5, cw * chh * 4);
        }
        if (drawlog)
            fprintf(stderr, "[copy] %s src %d,%d %dx%d -> %08x stride %u fmt %u%s%s clear %d gamma %s (color %06x %06x z %06x)\n",
                    to_xfb ? "XFB" : "TEX", g_bp[0x49] & 0x3FF, (g_bp[0x49] >> 10) & 0x3FF, (g_bp[0x4A] & 0x3FF) + 1,
                    ((g_bp[0x4A] >> 10) & 0x3FF) + 1, (g_bp[0x4B] & 0xFFFFFF) << 5, g_bp[0x4D] & 0x3FF,
                    ((v >> 4) & 7) | ((v >> 3) & 1) << 3, (v >> 9) & 1 ? " half" : "", (v >> 15) & 1 ? " intensity" : "", clear,
                    ((const char *[]){"1.0", "1.7", "2.2", "?"})[(v >> 7) & 3], g_bp[0x4F], g_bp[0x50], g_bp[0x51]);
        if (to_xfb && xfbtex_on()) {
            int kx = g_bp[0x49] & 0x3FF, ky = (g_bp[0x49] >> 10) & 0x3FF, kw = (g_bp[0x4A] & 0x3FF) + 1, kh = ((g_bp[0x4A] >> 10) & 0x3FF) + 1;
            u32 kd = gx_ram_addr(g_bp[0x4B]);
            if (kw >= 64 && kh >= 32 && kx + kw <= EFB_W && ky + kh <= EFB_H) {
                if (gpu) { xfbr_note(kd, kw, kh, 1); gpu_xfb_keep(); }
                else { xfb_rgba_to_ram(&efb[ky][kx][0], kw, kh, EFB_W * 4, kd); xfbr_note(kd, kw, kh, 0);
                       for (int i = 0; i < 8; i++) if (xfbr[i].dst == kd && xfbr[i].len) {
                           xfbr[i].rgba = realloc(xfbr[i].rgba, (size_t)kw * kh * 4);
                           if (xfbr[i].rgba) for (int y = 0; y < kh; y++) memcpy(xfbr[i].rgba + (size_t)y * kw * 4, efb[ky + y][kx], (size_t)kw * 4);
                       } }
            }
        }
        int xpart = 0, xline = 0, xext = 0;
        if (to_xfb && gpu) {
            int ch = (int)((g_bp[0x4A] >> 10) & 0x3FF) + 1;
            static unsigned long long prims_at_copy; int drawn = g_gpu_prims != prims_at_copy; prims_at_copy = g_gpu_prims;
            xpart = xfb_part((g_bp[0x4B] & 0xFFFFFF) << 5, (g_bp[0x4D] & 0x3FF) * 32, ch, drawn, &xline, &xext);
            int letterbox = 0;
            if (!xpart) {
                int vi_picture_lines(int *interlaced), il, vl = vi_picture_lines(&il);
                int lb = letterbox_line(ch, vl, il);
                if (lb >= 0) { letterbox = 1; xpart = 1; xline = lb; xext = 480; }
            }
            if (xpart) gpu_xc_part(g_bp[0x49] & 0x3FF, (g_bp[0x49] >> 10) & 0x3FF, (g_bp[0x4A] & 0x3FF) + 1, ch, xline, letterbox);
        }
        if (to_xfb) { extern void bb_xfb(u32 a, u32 w, u32 h) __attribute__((weak));
                      if (bb_xfb) bb_xfb((g_bp[0x4B] & 0xFFFFFF) << 5 & 0x01FFFFE0u, (g_bp[0x4A] & 0x3FF) + 1, ((g_bp[0x4A] >> 10) & 0x3FF) + 1); }
        int lay = 0;
        if (to_xfb && gpu && !xpart) {
            int flush; lay = layered_pic((g_bp[0x4B] & 0xFFFFFF) << 5, &flush);
            if (flush) layered_show_kept();
            if (lay == 2) gpu_xc_part(g_bp[0x49] & 0x3FF, (g_bp[0x49] >> 10) & 0x3FF, (g_bp[0x4A] & 0x3FF) + 1,
                                      ((g_bp[0x4A] >> 10) & 0x3FF) + 1, 0, 0);
        }
        if (to_xfb && xpart == 2) {

        } else if (to_xfb) {
            __atomic_add_fetch(&g_xfb_copies, 1, __ATOMIC_SEQ_CST);


            { int xw = (int)(g_bp[0x4A] & 0x3FF) + 1, xh2 = (int)((g_bp[0x4A] >> 10) & 0x3FF) + 1;
              if (xpart == 1) xh2 = xext;
              int ok = xw >= 480 && xw <= 640 && xh2 >= 400 && xh2 <= 480;
              g_xfb_w = ok ? xw : 640; g_xfb_h = ok ? xh2 : 480; }
            extern void capture_frame_boundary(void);
            capture_frame_boundary();
            mdump_frame_boundary();
            {
                static int tr = -1; if (tr < 0) tr = getenv("TEXRACE") != NULL;
                if (tr) for (int i = 0; i < ntex_cached; i++) {
                    TexEnt *t = &texcache[i];
                    if (t->used != frame_no) continue;
                    u64 hh = tex_data_hash(t->key[0], t->w, t->h, (int)t->key[3]);
                    static int nshown; if (hh != t->hash && nshown++ < 400)
                        fprintf(stderr, "[texrace] frame %u: texture %08x %dx%d fmt %u changed after it was drawn\n", frame_no,
                                t->key[0], t->w, t->h, t->key[3]);
                }
            }
            if (__atomic_load_n(&texmark_req, __ATOMIC_SEQ_CST)) texmark_write(__atomic_exchange_n(&texmark_req, 0, __ATOMIC_SEQ_CST));
            if (raster_on || gpu) geo_frame_end(frame_no + 1);




            hidden_check();
            frame_no++;
            { extern unsigned g_rs_gen; g_rs_gen++; }
            gpu_present_xc = shots_from_xc = xpart == 1;
            if (lay != 2) {
            if (gpu) { extern volatile int g_in_render; double t = perf_now(); int gt = !gx_on_worker(); if (gt) g_in_render = 1; PROF_DO(PH_PRESENT, gpu_present()); prof_frame(); if (gt) g_in_render = 0; double d = perf_now() - t; perf_present += d; g_perf_present_total += d; }
            perf_frame();
            { void bench_frame(void); bench_frame(); }
            }
            { static int ntc = -1; if (ntc < 0) ntc = getenv("NOTEXCACHE") != NULL; if (ntc) texcache_flush(); }
            {
                extern volatile unsigned g_hd_gen; static unsigned hd_seen;
                if (g_hd_gen != hd_seen) { hd_seen = g_hd_gen; TMEM_ALL(); texcache_flush(); frame_no++; }
            }
            int xh = xpart == 1 ? xext : (((g_bp[0x4A] >> 10) & 0x3FF) + 1);
            if (xh <= 0 || xh > EFB_H) xh = 480;
            if (dump_dir && (dump_list_n ? in_dump_list(frame_no) : frame_no >= dump_from && frame_no % dump_every == 0)) {
                char path[512];
                if (gpu) gpu_readback_from(shots_from_xc && xc_fbo ? xc_fbo : gpu_fbo);
                snprintf(path, sizeof path, "%s/frame_%05d.png", dump_dir, frame_no);
                write_png(path, EFB_W, xh);
                if (dump_list_n && frame_no == dump_list_max && getenv("DUMP_EXIT"))
                { dump_exit_at = g_vi_fields + (unsigned)(atoi(getenv("DUMP_EXIT")) > 1 ? atoi(getenv("DUMP_EXIT")) : 0);
                  PF_HOOK_SET(g_pf_hook_field); }
            }
            render_field_hook();


            if (lay != 2) shots_frame(xh);
            if (lay != 2) fullshots_frame(xh);
            {
                int clip_wants(void) __attribute__((weak)); void clip_picture(const u8 *, int, int, int) __attribute__((weak));
                void clip_test_poll(void) __attribute__((weak));
                static int ce = -1; if (ce < 0) ce = getenv("CLIP_OUT") && *getenv("CLIP_OUT") && clip_wants;
                if (clip_test_poll) clip_test_poll();
                { void rr_jump_poll(void) __attribute__((weak)); if (rr_jump_poll) rr_jump_poll(); }
                if (ce && lay != 2 && (gpu || raster_on) && clip_wants()) {
                    if (gpu) { void clip_read_time(double) __attribute__((weak)); double t0 = perf_now();
                               gpu_readback_from(shots_from_xc && xc_fbo ? xc_fbo : gpu_fbo);
                               if (clip_read_time) clip_read_time(perf_now() - t0); }
                    if (gpu && gpu_rb_full && gpu_rb_S > 1)
                        clip_picture(gpu_rb_full + (size_t)(gpu_rb_H - 1) * gpu_rb_W * 4, gpu_rb_W, xh * gpu_rb_S, -gpu_rb_W * 4);
                    else clip_picture(&efb[0][0][0], EFB_W, xh, EFB_W * 4);
                }
            }
            decide_raster();
        } else {
            int wrote_ram = 0;
            if (raster_on || render_all) {
            double tc = perf_now();
            int done = 0;
            if (gpu) PROF_DO(PH_COPY, done = gpu_efb_copy(v));
            if (done) { perf_copy += perf_now() - tc; perf_ncopy++; }
            else if (gpu && efbq_on()) {
                int x0 = g_bp[0x49] & 0x3FF, y0 = (g_bp[0x49] >> 10) & 0x3FF;
                int w = (g_bp[0x4A] & 0x3FF) + 1, h = ((g_bp[0x4A] >> 10) & 0x3FF) + 1;
                PROF_DO(PH_READBACK, efbq_push_copy(v, x0, y0, w + 1, h + 1, (g_bp[0x43] & 7) == 3));
                { static int ct = -1; if (ct < 0) ct = getenv("COPY_TIMES") != NULL;
                  if (ct) fprintf(stderr, "[copyq] %dx%d fmt %u%s dst %08x frame %d\n", w, h, ((v >> 4) & 7) | ((v >> 3) & 1) << 3,
                                  (v >> 9) & 1 ? " half" : "", (unsigned)(g_bp[0x4B] << 5), (int)frame_no); }
                wrote_ram = 1;
                perf_copy += perf_now() - tc; perf_ncopy++;
            }
            else {
            if (gpu) {
                int x0 = g_bp[0x49] & 0x3FF, y0 = (g_bp[0x49] >> 10) & 0x3FF;
                int w = (g_bp[0x4A] & 0x3FF) + 1, h = ((g_bp[0x4A] >> 10) & 0x3FF) + 1;
                PROF_DO(PH_READBACK, gpu_readback_rect(x0, y0, w + 1, h + 1, (g_bp[0x43] & 7) == 3));
            }
            double te = perf_now();
            PROF_DO(PH_COPY, efb_copy_to_texture(v));
            wrote_ram = 1;
            perf_copy += perf_now() - tc; perf_ncopy++;
            { static int ct = -1; if (ct < 0) ct = getenv("COPY_TIMES") != NULL;
              if (ct) fprintf(stderr, "[copytime] %dx%d fmt %u%s: readback %.3f ms, encode %.3f ms\n", (g_bp[0x4A] & 0x3FF) + 1,
                              ((g_bp[0x4A] >> 10) & 0x3FF) + 1, ((v >> 4) & 7) | ((v >> 3) & 1) << 3, (v >> 9) & 1 ? " half" : "",
                              (te - tc) * 1000, (perf_now() - te) * 1000); }
            }
            }
            {
                extern int g_rr_mode;
                if (g_rr_mode) {
                    void rr_efb_copy(int, u32, u32, u32, u32);
                    int fmt = ((v >> 4) & 7) | (((v >> 3) & 1) << 3), depth = (g_bp[0x43] & 7) == 3, half = (v >> 9) & 1;
                    int w = (g_bp[0x4A] & 0x3FF) + 1, h = ((g_bp[0x4A] >> 10) & 0x3FF) + 1;
                    int ow = half ? w / 2 : w, oh = half ? h / 2 : h;
                    int bpp = depth ? (fmt == 0 ? 4 : fmt == 3 || fmt == 0xB || fmt == 0xC ? 16 : fmt == 6 ? 32 : 8)
                                    : (fmt == 0 ? 4 : fmt == 3 || fmt == 4 || fmt == 5 || fmt == 0xB || fmt == 0xC ? 16 : fmt == 6 ? 32 : 8);
                    int bw = bpp == 4 ? 8 : bpp == 8 ? 8 : 4, bh = bpp == 4 ? 8 : 4;
                    u32 rows = ow > 0 && oh > 0 ? (u32)((oh + bh - 1) / bh) : 0, rowbytes = (u32)((ow + bw - 1) / bw) * (bpp == 32 ? 64 : 32);
                    if (!(gpu && efbq_rr(wrote_ram && rows, gx_ram_addr(g_bp[0x4B]), rows, rowbytes, (g_bp[0x4D] & 0x3FF) * 32)))
                        rr_efb_copy(wrote_ram && rows, gx_ram_addr(g_bp[0x4B]), rows, rowbytes, (g_bp[0x4D] & 0x3FF) * 32);
                }
            }
        }
        if (clear && gpu) gpu_clear();
        else if (clear) {
            if (g_bp[0x41] & 8) wsmap_cleared(g_bp[0x49] & 0x3FF, (g_bp[0x49] >> 10) & 0x3FF, (g_bp[0x4A] & 0x3FF) + 1,
                                              ((g_bp[0x4A] >> 10) & 0x3FF) + 1);
            u32 ar = g_bp[0x4F], gb = g_bp[0x50], z = g_bp[0x51] & 0xFFFFFF;
            u8 c[4] = {(u8)(ar & 255), (u8)(gb >> 8), (u8)(gb & 255), (u8)(ar >> 8)};
            int x0 = g_bp[0x49] & 0x3FF, y0 = (g_bp[0x49] >> 10) & 0x3FF;
            int w = (g_bp[0x4A] & 0x3FF) + 1, h = ((g_bp[0x4A] >> 10) & 0x3FF) + 1;
            for (int y = y0; y < y0 + h && y < EFB_H; y++)
                for (int x = x0; x < x0 + w && x < EFB_W; x++) {
                    if (g_bp[0x41] & 8) { efb[y][x][0] = c[0]; efb[y][x][1] = c[1]; efb[y][x][2] = c[2]; }
                    if (g_bp[0x41] & 0x10) efb[y][x][3] = c[3];
                    if (g_bp[0x40] & 0x10) zbuf[y][x] = z / 16777215.f;
                }
        }
    }
}


typedef struct { u8 tmem[1 << 20]; int kreg[4][4], creg[4][4]; } RenderState;
size_t render_state_size(void) { return sizeof(RenderState); }
void render_save_state(void *buf) {
    RenderState *s = buf; memcpy(s->tmem, tmem, sizeof tmem); memcpy(s->kreg, kreg, sizeof kreg); memcpy(s->creg, creg, sizeof creg);
}
void render_load_state(const void *buf) {
    const RenderState *s = buf; memcpy(tmem, s->tmem, sizeof tmem); TMEM_ALL(); memcpy(kreg, s->kreg, sizeof kreg); memcpy(creg, s->creg, sizeof creg);
    texcache_flush();
    { extern unsigned g_rs_gen, g_cp_gen; g_rs_gen++; g_cp_gen++; }
}

void render_init(void) {
    dump_dir = getenv("DUMP_FRAMES");
    if (getenv("DUMP_EVERY")) dump_every = atoi(getenv("DUMP_EVERY"));
    if (getenv("NORENDER")) g_render_enabled = 0;
    render_all = getenv("RENDER_ALL") != NULL;
    if (getenv("DUMP_FROM")) dump_from = atoi(getenv("DUMP_FROM"));
    drawlog = getenv("DRAWLOG") != NULL;
    shots_init();
#ifndef _WIN32
#ifdef SENTINEL_VK
    if (!gpu && getenv("GPU") && getenv("RENDERER") && !strcmp(getenv("RENDERER"), "vulkan")) {
        int vkr_create_headless(void);
        if (vkr_create_headless() == 0) gpu = 1;
        else { fprintf(stderr, "[render] RENDERER=vulkan but no Vulkan device\n"); exit(1); }
    }
#endif
    if (!gpu && getenv("GPU")) {
        int gl_context_create_headless(void);
        if (gl_context_create_headless() == 0) gpu = 1;
        else fprintf(stderr, "[render] GPU=1 but no OpenGL context; using the software renderer\n");
    }
#endif
    if (gpu) { gpu_init(); render_all = 1; }
    decide_raster();
    for (int y = 0; y < EFB_H; y++) for (int x = 0; x < EFB_W; x++) zbuf[y][x] = 1.0f;
}
void render_dump_now(const char *path) {
    if (gpu) render_copies_resolve();
    if (geo_frame > 0) geo_frame_end(frame_no + 1);
    if (gpu) gpu_readback(); write_png(path, EFB_W, 480);
    wsmap_write(EFB_W, 480);
}

void render_use_gpu(void) { gpu = 1; }
int render_gpu_ready(void) { return gpu && g_render_enabled; }
void render_stats(void) {
    smooth_session();
    { void gx_thread_stop(void); gx_thread_stop(); }
    if (gpu) gpuprof_session();
    if (gpu) render_copies_resolve();
    if (gpu) spec_stop();
#ifdef SENTINEL_VK
    if (gpu && vkr) vkr_stats();
#endif
    if (gpu) as_finish();
    if (render_widescreen()) fprintf(stderr, "[render] widescreen: %llu texture state(s) mapped onto the screen corrected for the wider view (02 #235); %llu screen-filling sky polygon(s) stretched to the full width (02 #237)\n", g_ws_fixed_states, g_ws_fill_prims);
    if (render_widescreen() && g_ws_aspect_calls) fprintf(stderr, "[render] widescreen: the game's own camera at 16:9 (value hook, %llu call(s)): %llu projection use(s) left unwidened\n", g_ws_aspect_calls, g_ws_native_views);
    if (gpu && g_efbq_deferred) fprintf(stderr, "[render] non-blocking screen reads: %llu copies, landed in RAM at the next sync "
                                        "(%llu early for a texture read, %llu had to wait for the GPU, %.1f ms waiting in total)\n",
                                        g_efbq_deferred, g_efbq_early, g_efbq_waited, g_efbq_wait_ms);
    fprintf(stderr, "[render] texture decodes/uploads %llu (%llu MB decoded)\n", tex_decodes, tex_alloc_bytes >> 20);
    if (g_tmem_preloads)
        fprintf(stderr, "[render] textures preloaded into TMEM: %llu preloads, %llu binds read from TMEM, %llu binds answered with a GPU-side screen copy (v2.00n, PRELOAD_GCOPY=0 off)\n", g_tmem_preloads, g_tmem_preload_draws, g_tmem_preload_gcopy);
        if (g_tmem_skips) fprintf(stderr, "[render] TMEM binds known unchanged (no copy, no hash; TEXHASH_FAST, v2.00q): %llu\n", g_tmem_skips);
    if (xfbtex_mode > 0)
        fprintf(stderr, "[render] screen read back as a texture (XFB_TEX=%s): %llu binds in kept pictures, %llu pictures written into RAM\n",
                xfbtex_mode == 2 ? "console" : "clean", g_xfbtex_binds, g_xfbtex_to_ram);
    { extern unsigned long long g_ring_batches, g_ring_wraps, g_xring_wraps, g_xring_reused;
      { void vrs_report(void); vrs_report(); }
      { void vc_report(void); vc_report(); }
      { void mb_session_report(void); mb_session_report(); }
      if (g_ring_batches) fprintf(stderr, "[render] upload ring: %llu batches, %llu wraps; snapshot ring: %llu wraps, %llu snapshots reused by the next batch\n",
                                  g_ring_batches, g_ring_wraps, g_xring_wraps, g_xring_reused);
      extern unsigned long long g_ps_wraps, g_ps_waits;
      if (g_ps_wraps || g_ps_waits) fprintf(stderr, "[render] persistent streams: %llu wraps, %llu waits for the GPU\n", g_ps_wraps, g_ps_waits); }
    { extern unsigned long long g_vtx_jobs, g_vtx_helper_jobs, g_vtx_resolves, g_vtx_verts, g_vtx_helper_verts, g_vtx_pieces, g_vtx_flush_wakes;
      if (g_vtx_pieces) fprintf(stderr, "[render] VTXCHUNK: the flush woke the helper threads %llu time(s)\n", g_vtx_flush_wakes);
      if (g_vtx_jobs) fprintf(stderr, "[render] vertex decode queued: %llu primitives / %llu vertices, %llu decode rounds; "
                              "decoded by the helper threads: %llu primitives (%.0f %%); vertices by the helpers: %llu (%.0f %%)%s\n",
                              g_vtx_jobs, g_vtx_verts, g_vtx_resolves, g_vtx_helper_jobs,
                              100.0 * (g_vtx_pieces ? 0 : g_vtx_helper_jobs) / g_vtx_jobs, g_vtx_helper_verts,
                              g_vtx_verts ? 100.0 * g_vtx_helper_verts / g_vtx_verts : 0.0,
                              g_vtx_pieces ? " (VTXCHUNK: primitives shared as pieces - the vertex share is the measure)" : "");
      { extern unsigned long long g_vtx_wait_spins, g_vtx_wait_sleeps; extern double g_vtx_wait_s;
        if (g_vtx_jobs) fprintf(stderr, "[render] flushes that waited for a helper thread: %llu by spinning, %llu asleep; %.0f ms in all "
                                "(VTX_SPIN_US, 02 #818)\n", g_vtx_wait_spins, g_vtx_wait_sleeps, g_vtx_wait_s * 1000); } }
    if (gpu) fprintf(stderr, "[render] GPU: %llu primitives in %llu draw calls (%.1f per draw), %llu state changes with the dual-source shader (constant alpha)\n",
                     g_gpu_prims, g_gpu_draws, g_gpu_draws ? (double)g_gpu_prims / g_gpu_draws : 0.0, g_gpu_dual_states);
    if (gpu) fprintf(stderr, "[render] per-primitive state: %llu of %llu primitives reused the previous state, %llu XF snapshots\n",
                     g_state_skips, g_gpu_prims, g_gpu_snaps);
    if (gpu) fprintf(stderr, "[render] GPU-side EFB copies: %llu made, %llu texture reads, %llu materialised to RAM (%llu lone reads: stayed on the GPU), %llu back on the GPU\n", g_gpu_copies, g_gpu_copy_hits, g_gpu_copy_materialised, g_gpu_copy_lone, g_gpu_copy_back);
    { extern unsigned long long g_small_copy_gpu, g_small_copy_learned;
      if (gpu && (g_small_copy_gpu || g_small_copy_learned)) fprintf(stderr, "[render] small screen copies kept on the GPU: %llu (%llu destination(s) read as textures)\n", g_small_copy_gpu, g_small_copy_learned); }
    if (gpu && g_gpu_copy_pal) fprintf(stderr, "[render] GPU-side palette look-ups (v2.00f): %llu copy reads as colour-index textures stayed on the GPU, %llu palette passes drawn\n", g_gpu_copy_pal, g_gpu_copy_pal_draws);
    { extern unsigned long long g_efb_peeks, g_efb_peeks_late; int gx_peek_late_on(void);
      int gx_peek_auto_report(char *, int); char au[200] = "";
      if (g_efb_peeks && gx_peek_late_on()) {
          if (gx_peek_auto_report(au + 2, sizeof au - 2)) { au[0] = ';'; au[1] = ' '; }
          fprintf(stderr, "[render] EFB peeks: %llu, %llu answered from an earlier read without waiting (PEEK_LATE; %llu reads started, %llu waited for%s)\n",
                  g_efb_peeks, g_efb_peeks_late, g_peekq_reads, g_peekq_waited, au); } }
    if (gpu && gpool_enabled()) fprintf(stderr, "[render] copy textures: %llu new, %llu reused from the pool (v1.99n, GPU_COPY_POOL=0 off); new because: %llu only retired this frame, %llu no such size; pool deleted %llu (full) + %llu (> 10 s)\n", g_gpool_new, g_gpool_reused, g_gpool_new_same_frame, g_gpool_new_size, g_gpool_full, g_gpool_aged);
    if (gpu) spec_stats();
    if (gpu) {
        unsigned long long tot = 0; int idx[GLI_COUNT];
        for (int i = 0; i < GLI_COUNT; i++) { tot += g_gl_calls[i]; idx[i] = i; }
        for (int i = 0; i < GLI_COUNT; i++) for (int j = i + 1; j < GLI_COUNT; j++)
            if (g_gl_calls[idx[j]] > g_gl_calls[idx[i]]) { int t = idx[i]; idx[i] = idx[j]; idx[j] = t; }
        double fr = frame_no > 0 ? frame_no : 1;
        fprintf(stderr, "[gl] driver calls: %.0f per frame (%.1f per draw call); most:", tot / fr, g_gpu_draws ? (double)tot / g_gpu_draws : 0.0);
        int nshow = getenv("GL_CALLS_ALL") ? GLI_COUNT : 8;
        for (int i = 0; i < nshow && g_gl_calls[idx[i]]; i++) fprintf(stderr, " %s %.*f", g_gl_names[idx[i]], nshow > 8 ? 2 : 0, g_gl_calls[idx[i]] / fr);
        fprintf(stderr, " (per frame)\n");
    }
    if (gpu) {
        extern unsigned long long g_glr_calls, g_glr_syncs, g_glr_subcalls, g_glr_full_waits, g_glr_sync_by[GLI_COUNT]; extern double g_glr_sync_ms;
        if (g_glr_calls) {
            double fr = frame_no > 0 ? frame_no : 1;
            fprintf(stderr, "[gl] submit thread: %.0f calls queued per frame, %.1f waited for (%.2f ms per frame), %.1f other context jobs, %llu waits for room; waited for most:",
                    g_glr_calls / fr, g_glr_syncs / fr, g_glr_sync_ms / fr, g_glr_subcalls / fr, g_glr_full_waits);
            for (int k = 0; k < 6; k++) { int b = -1; for (int i = 0; i < GLI_COUNT; i++) if (g_glr_sync_by[i] && (b < 0 || g_glr_sync_by[i] > g_glr_sync_by[b])) b = i;
                                         if (b < 0) break; fprintf(stderr, " %s %.2f", g_gl_names[b], g_glr_sync_by[b] / fr); g_glr_sync_by[b] = 0; }
            fprintf(stderr, " (per frame)\n");
        }
    }
    { void hdtex_stats(void); hdtex_stats(); }
    { void hdtex_dump_finish(void); hdtex_dump_finish(); }
    if (getenv("HDDUMP")) fprintf(stderr, "[hdtex] dumped %llu textures under their Dolphin names into %s\n", g_hddump_written, getenv("HDDUMP"));
    ws_census_report();
    ws_try_report();
    if (g_xfb_w != 640 || g_xfb_h != 480) fprintf(stderr, "[render] picture %dx%d (the game's copy to the screen; the window shows it at full width, 02 #211)\n", g_xfb_w, g_xfb_h);
    hidden_check();
    fprintf(stderr, "[render] frames=%d triangles=%llu pixels=%llu textures_cached=%d efb_copies=%llu\n", frame_no, n_tris, n_pixels,
            ntex_cached, g_efb_copies);
    if (g_cpu_prims || g_zslope_calls)
        fprintf(stderr, "[render] CPU-path primitives: %llu (lines / points %llu), %llu vertices; z-freeze planes computed: %llu (%llu z-freeze draws)\n",
                g_cpu_prims, g_cpu_lp_prims, g_cpu_verts, g_zslope_calls, g_zfreeze_draws);
    if (g_ram_xfb_frames) fprintf(stderr, "[render] pictures shown from RAM (the game wrote the XFB itself, 02 #271): %llu\n", g_ram_xfb_frames);
    if (g_layered_hidden) fprintf(stderr, "[render] layered pictures: %llu unfinished copies not shown (02 #350)\n", g_layered_hidden);
}



u32 render_test_texel_at(int map, int x, int y, int *w, int *h);
u32 render_test_texel0(int map) {
    return render_test_texel_at(map, 0, 0, 0, 0);
}
void render_test_next_frame(void) { frame_no++; }

u32 render_test_texel_at(int map, int x, int y, int *w, int *h) {
    TexEnt *t = get_texture(map);
    if (w) *w = t ? t->w : 0; if (h) *h = t ? t->h : 0;
    if (!t || x >= t->w || y >= t->h) return 0;
    if (!t->rgba && t->gl && gpu) return gpu_tex_texel(t->gl, x, y);
    const u8 *p = t->rgba ? t->rgba + 4 * ((size_t)y * t->w + x) : 0;
    return p ? (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3] : 0;
}




void render_state_save(StBuf *b) {
    SB_VAR(b, tmem); SB_VAR(b, kreg); SB_VAR(b, creg); SB_VAR(b, zslope); SB_VAR(b, zfreeze_seen);
}
void render_state_load(StRead *r) {
    SR_VAR(r, tmem); SR_VAR(r, kreg); SR_VAR(r, creg); SR_VAR(r, zslope); SR_VAR(r, zfreeze_seen);
    zref.have = 0;
}
void render_state_worker(int op) {
    if (op == 1) {
        if (gpu) {
            gpu_invalidate_state();
            for (int i = 0; i < NGCOPY; i++) if (gcopies[i].tex && !gcopies[i].ram_only) {
                if (gcopy_ram_unchanged(&gcopies[i])) gcopy_materialise(&gcopies[i]);
                else { gcopy_tex_retire(gcopies[i].tex, gcopies[i].tw, gcopies[i].th); memset(&gcopies[i], 0, sizeof gcopies[i]); }
            }
            gcopy_relist();
        }
        if (efbq_n) render_copies_resolve();
    } else if (op == 3) {
        if (gpu) gpu_invalidate_state();
        render_ram_written(0, 0x01800000);
    } else if (op == 2) {
        TMEM_ALL();
        texcache_flush();
        frame_no++;
        if (gpu) { gs_valid = 0; gpu_gen++; efbq_last_rb_gen[0] = efbq_last_rb_gen[1] = ~0u; }
        memset(xp, 0, sizeof xp); xp_split = 0; xp_clock = 0;
        perf_vi0 = g_vi_fields;
        { void gx_peek_forget(void); gx_peek_forget(); }
        { extern unsigned g_rs_gen, g_cp_gen, g_xf_gen; g_rs_gen++; g_cp_gen++; g_xf_gen++; }
    }
}
