

















#include "ppc.h"
#include "rt_mkdirs.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>

#include <time.h>
#include <math.h>
#ifdef _WIN32
#include <direct.h>
#endif
#ifdef _WIN32
#define HSEEK(f, o) _fseeki64(f, (long long)(o), SEEK_SET)
#else
#define HSEEK(f, o) fseeko(f, (off_t)(o), SEEK_SET)
#endif
static double hd_now(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec * 1e-9; }
typedef unsigned long long ull;
#pragma pack(push, 1)
typedef struct {
    u64 tex, tlut;
    u16 ow, oh;
    u8 fmt, codec, levels, flags;
    u32 hw, hh;
    u64 off, len;
    u8 layer;
    u8 pad[15];
} HdRec;
#pragma pack(pop)


#define P1 0x9E3779B185EBCA87ull
#define P2 0xC2B2AE3D27D4EB4Full
#define P3 0x165667B19E3779F9ull
#define P4 0x85EBCA77C2B2AE63ull
#define P5 0x27D4EB2F165667C5ull
static inline u64 rotl64(u64 x, int r) { return (x << r) | (x >> (64 - r)); }
static inline u64 hd_rd64(const u8 *p) { u64 v; memcpy(&v, p, 8); return v; }
static inline u32 hd_rd32(const u8 *p) { u32 v; memcpy(&v, p, 4); return v; }
static inline u64 xround(u64 acc, u64 in) { acc += in * P2; acc = rotl64(acc, 31); return acc * P1; }
static inline u64 xmerge(u64 acc, u64 v) { acc ^= xround(0, v); return acc * P1 + P4; }
u64 hd_xxh64(const void *data, size_t n, u64 seed) {
    const u8 *p = data, *e = p + n; u64 h;
    if (n >= 32) {
        u64 v1 = seed + P1 + P2, v2 = seed + P2, v3 = seed, v4 = seed - P1;
        const u8 *lim = e - 32;
        do { v1 = xround(v1, hd_rd64(p)); v2 = xround(v2, hd_rd64(p + 8)); v3 = xround(v3, hd_rd64(p + 16)); v4 = xround(v4, hd_rd64(p + 24)); p += 32; } while (p <= lim);
        h = rotl64(v1, 1) + rotl64(v2, 7) + rotl64(v3, 12) + rotl64(v4, 18);
        h = xmerge(h, v1); h = xmerge(h, v2); h = xmerge(h, v3); h = xmerge(h, v4);
    } else h = seed + P5;
    h += (u64)n;
    while (p + 8 <= e) { h ^= xround(0, hd_rd64(p)); h = rotl64(h, 27) * P1 + P4; p += 8; }
    if (p + 4 <= e) { h ^= (u64)hd_rd32(p) * P1; h = rotl64(h, 23) * P2 + P3; p += 4; }
    while (p < e) { h ^= (*p++) * P5; h = rotl64(h, 11) * P1; }
    h ^= h >> 33; h *= P2; h ^= h >> 29; h *= P3; h ^= h >> 32;
    return h;
}


size_t hd_tex_bytes(int w, int h, int fmt) {
    int bw = 4, bh = 4, bb = 32;
    switch (fmt) {
    case 0: case 8: case 14: bw = 8; bh = 8; break;
    case 1: case 2: case 9: bw = 8; bh = 4; break;
    case 6: bb = 64; break;
    default: break;
    }
    return (size_t)((w + bw - 1) / bw) * ((h + bh - 1) / bh) * bb;
}

#define HD_LAYERS 4
static HdRec *recs; static int nrecs; static FILE *binf[HD_LAYERS];
static int hd_on = -1, hd_nlayers;
static char hd_dir[512];
static char hd_dirs[HD_LAYERS][512];
ull g_hd_layer_hits[HD_LAYERS]; int g_hd_layer_count[HD_LAYERS];
ull g_hd_lookups, g_hd_hits, g_hd_loaded_bytes, g_hd_dropped, g_hd_prewarmed; double g_hd_load_ms_max;
static pthread_mutex_t hd_mx = PTHREAD_MUTEX_INITIALIZER;






enum { HM_OFF, HM_PACKAI, HM_PACK, HM_AI, HM_MINE, HM_N };
static const char *hm_name[HM_N] = {"Original", "Pack + AI", "Pack only", "AI only", "Your choices"};





static char hd_kind[HD_LAYERS];





static int hd_toggle;
static volatile unsigned hd_mask = ~0u;
static volatile int hd_mode = HM_PACKAI, hd_last_hd = HM_PACKAI;
volatile unsigned g_hd_gen;
static unsigned hm_mask(int m) {
    if (!hd_toggle) return m == HM_OFF ? 0u : ~0u;
    unsigned p = 0, f = 0, a = 0, u = 0, k;
    for (int l = 0; l < hd_nlayers; l++) { unsigned b = 1u << l; if (hd_kind[l] == 'p') p |= b; else if (hd_kind[l] == 'f') f |= b; else if (hd_kind[l] == 'a') a |= b; else if (hd_kind[l] == 'u') u |= b; }
    if (m == HM_MINE) return u;
    switch (m) {
    case HM_PACKAI: k = p ? p | f : a; break;
    case HM_PACK: k = p; break;
    case HM_AI: k = a; break;
    default: k = 0;
    }
    return k ? k | u : (m == HM_PACKAI && !p && !a ? u : 0);
}
int hdtex_mode_available(int m) {
    if (m < 0 || m >= HM_N || hd_on != 1) return m == HM_OFF;
    if (m == HM_OFF) return 1;
    unsigned k = hm_mask(m);
    if (!k) return 0;
    if (!hd_toggle) return m == HM_PACKAI;
    if (m == HM_MINE) return k != hm_mask(HM_PACKAI);
    if (m == HM_PACKAI && (k == hm_mask(HM_PACK) || k == hm_mask(HM_AI))) return 0;
    return 1;
}
const char *hdtex_mode_name(int m) { return m == HM_PACKAI && !hd_toggle ? "HD textures" : (m >= 0 && m < HM_N ? hm_name[m] : "?"); }
int hdtex_mode(void) { return hd_on == 1 ? hd_mode : HM_OFF; }
int hdtex_has_layers(void) { return hd_on == 1; }

int hdtex_mode_set(int m) {
    if (hd_on != 1 || m < 0 || m >= HM_N) return -1;
    if (!hdtex_mode_available(m)) {
        if (m == HM_MINE && hm_mask(HM_MINE) && hdtex_mode_available(HM_PACKAI)) m = HM_PACKAI;
        else if (m != HM_PACKAI) return -1;
        else m = hdtex_mode_available(HM_PACK) ? HM_PACK : hdtex_mode_available(HM_AI) ? HM_AI : -1;
        if (m < 0) return -1;
    }
    hd_mask = hm_mask(m);
    if (m != HM_OFF) hd_last_hd = m;
    if (m != hd_mode) { hd_mode = m; g_hd_gen++; }
    fprintf(stderr, "[hdtex] HD textures: %s\n", hdtex_mode_name(m));
    return m;
}
int hdtex_mode_cycle(void) {
    static const int order[HM_N] = {HM_PACKAI, HM_PACK, HM_AI, HM_MINE, HM_OFF};
    int i = 0; while (i < HM_N && order[i] != hdtex_mode()) i++;
    for (int s = 1; s <= HM_N; s++) { int m = order[(i + s) % HM_N]; if (hdtex_mode_available(m)) return hdtex_mode_set(m); }
    return -1;
}
int hdtex_mode_toggle(void) { return hdtex_mode_set(hdtex_mode() != HM_OFF ? HM_OFF : hd_last_hd); }
static int rec_cmp(const void *a, const void *b);
static HdRec *hd_pick(const HdRec *k) {
    HdRec *r = bsearch(k, recs, (size_t)nrecs, sizeof *recs, rec_cmp);
    if (!r) return 0;
    while (r > recs && !rec_cmp(r - 1, k)) r--;
    unsigned m = hd_mask;
    for (; r < recs + nrecs && !rec_cmp(r, k); r++) if (m >> r->layer & 1) return r;
    return 0;
}

static u8 **hd_mem; static u8 *hd_used_mark; static int *hd_order, nhd_order;



typedef struct { u64 tex, tlut; u16 w, h; u8 fmt; unsigned n; } HdMiss;
static HdMiss hd_miss[512]; static int nhd_miss;
static void miss_note(const HdRec *k, int ci) {
    for (int i = 0; i < nhd_miss; i++)
        if (hd_miss[i].tex == k->tex && hd_miss[i].tlut == k->tlut && hd_miss[i].w == k->ow && hd_miss[i].h == k->oh && hd_miss[i].fmt == k->fmt) { hd_miss[i].n++; return; }
    if (nhd_miss < 512) hd_miss[nhd_miss++] = (HdMiss){k->tex, ci ? k->tlut : 0, k->ow, k->oh, k->fmt, 1};
}
static int rec_cmp(const void *a, const void *b) {
    const HdRec *x = a, *y = b;
    if (x->tex != y->tex) return x->tex < y->tex ? -1 : 1;
    if (x->tlut != y->tlut) return x->tlut < y->tlut ? -1 : 1;
    if (x->ow != y->ow) return x->ow - y->ow;
    if (x->oh != y->oh) return x->oh - y->oh;
    return x->fmt - y->fmt;
}
static int rec_cmp_layer(const void *a, const void *b) {
    int c = rec_cmp(a, b);
    return c ? c : ((const HdRec *)a)->layer - ((const HdRec *)b)->layer;
}

static void *prewarm_main(void *arg) {



    (void)arg;
    FILE *fl[HD_LAYERS] = {0};
    for (int l = 0; l < hd_nlayers; l++) { char p[600]; snprintf(p, sizeof p, "%s/hdtex.bin", hd_dirs[l]); fl[l] = fopen(p, "rb"); }
    pthread_mutex_lock(&hd_mx); int n = nhd_order; pthread_mutex_unlock(&hd_mx);
    const char *e = getenv("HDTEX_MB"); u64 budget = (u64)(e && atoi(e) > 0 ? atoi(e) : 1024) << 20, held = 0;
    for (int i = 0; i < n; i++) {
        int r = hd_order[i];
        pthread_mutex_lock(&hd_mx); int skip = hd_mem[r] != 0 || hd_used_mark[r]; pthread_mutex_unlock(&hd_mx);
        if (skip) continue;
        if (held + recs[r].len > budget) break;
        FILE *f = fl[recs[r].layer];
        if (!f) continue;
        u8 *b = malloc((size_t)recs[r].len);
        if (!b) break;
        int ok = HSEEK(f, recs[r].off) == 0 && fread(b, 1, (size_t)recs[r].len, f) == recs[r].len;
        { static int dly = -1; if (dly < 0) { const char *d = getenv("HDTEX_PREWARM_DELAY_MS"); dly = d ? atoi(d) : 0; }
          if (dly > 0) { struct timespec ts = {dly / 1000, (long)(dly % 1000) * 1000000L}; nanosleep(&ts, 0); } }
        pthread_mutex_lock(&hd_mx);
        if (ok && !hd_mem[r] && !hd_used_mark[r]) { hd_mem[r] = b; b = 0; g_hd_prewarmed++; held += recs[r].len; }
        pthread_mutex_unlock(&hd_mx);
        free(b);
    }
    for (int l = 0; l < hd_nlayers; l++) if (fl[l]) fclose(fl[l]);
    return 0;
}

int hdtex_enabled(void) {
    if (hd_on >= 0) return hd_on;
    const char *e = getenv("HDTEX"), *all = getenv("HDTEX_ALL");
    hd_on = 0;
    if ((!e || !atoi(e)) && !(all && *all)) return 0;
    const char *d = getenv("HDTEX_DIR");
    if (all && *all) {
        const char *q = all;
        while (*q && hd_nlayers < HD_LAYERS) {
            const char *e2 = strchr(q, ';'), *eq = strchr(q, '='); size_t L = e2 ? (size_t)(e2 - q) : strlen(q);
            if (eq && eq < q + L && eq - q >= 2) {
                char kind = !strncmp(q, "pack=", 5) ? 'p' : !strncmp(q, "fill=", 5) ? 'f' : !strncmp(q, "ai=", 3) ? 'a' : !strncmp(q, "mine=", 5) ? 'u' : 0;
                size_t dl = (size_t)(q + L - (eq + 1));
                if (kind && dl && dl < sizeof hd_dirs[0]) { memcpy(hd_dirs[hd_nlayers], eq + 1, dl); hd_dirs[hd_nlayers][dl] = 0; hd_kind[hd_nlayers++] = kind; }
            }
            if (!e2) break;
            q = e2 + 1;
        }
        hd_toggle = hd_nlayers > 0;
        d = 0;
    }
    if (!hd_toggle) {
        const char *q = d ? d : "hdtex";
        while (*q && hd_nlayers < HD_LAYERS) {
            const char *e2 = strchr(q, ';'); size_t L = e2 ? (size_t)(e2 - q) : strlen(q);
            if (L && L < sizeof hd_dirs[0]) { memcpy(hd_dirs[hd_nlayers], q, L); hd_dirs[hd_nlayers][L] = 0; hd_nlayers++; }
            if (!e2) break;
            q = e2 + 1;
        }
    }
    if (!hd_nlayers) { hd_nlayers = 1; snprintf(hd_dirs[0], sizeof hd_dirs[0], "hdtex"); }
    snprintf(hd_dir, sizeof hd_dir, "%s", hd_dirs[0]);
    char p[600];
    int total = 0, layers_ok = 0;
    for (int l = 0; l < hd_nlayers; l++) {
        snprintf(p, sizeof p, "%s/hdtex.idx", hd_dirs[l]);
        FILE *f = fopen(p, "rb"); char magic[8]; u32 n = 0;
        if (!f || fread(magic, 1, 8, f) != 8 || memcmp(magic, "SHDIDX1\0", 8) || fread(&n, 4, 1, f) != 1) {
            fprintf(stderr, "[hdtex] HD textures are ON but no converted pack in %s/ - import one with the game card's "
                    "\"Import HD textures\" (tools/hdtex.py); %s\n", hd_dirs[l], hd_nlayers > 1 ? "this layer is skipped" : "using the original textures");
            if (f) fclose(f);
            continue;
        }
        HdRec *nr = realloc(recs, (size_t)(total + n) * sizeof *recs);
        if (!nr) { fclose(f); continue; }
        recs = nr;
        if (fread(recs + total, sizeof *recs, n, f) != n) { fclose(f); fprintf(stderr, "[hdtex] %s damaged - layer skipped\n", p); continue; }
        fclose(f);
        snprintf(p, sizeof p, "%s/hdtex.bin", hd_dirs[l]);
        binf[l] = fopen(p, "rb");
        if (!binf[l]) { fprintf(stderr, "[hdtex] %s missing - layer skipped\n", p); continue; }
        for (u32 i = 0; i < n; i++) recs[total + i].layer = (u8)l;
        total += (int)n; layers_ok++;
    }
    if (!layers_ok || !total) return 0;
    nrecs = total;
    qsort(recs, (size_t)nrecs, sizeof *recs, rec_cmp_layer);
    if (!hd_toggle) {

        int w = 0;
        for (int i = 0; i < nrecs; i++) if (!w || rec_cmp(&recs[i], &recs[w - 1])) recs[w++] = recs[i];
        nrecs = w;
    }
    for (int i = 0; i < nrecs; i++) g_hd_layer_count[recs[i].layer]++;
    hd_mem = calloc((size_t)nrecs, sizeof *hd_mem); hd_used_mark = calloc((size_t)nrecs, 1);
    hd_on = 1;
    {
        const char *sm = getenv("HDTEX_MODE");
        int m = !hd_toggle ? HM_PACKAI : !sm || !*sm || !strcmp(sm, "1") || !strcmp(sm, "fill") ? HM_PACKAI
              : !strcmp(sm, "pack") ? HM_PACK : !strcmp(sm, "ai") ? HM_AI : !strcmp(sm, "mine") ? HM_MINE : HM_OFF;
        if (hd_toggle && (!e || !atoi(e))) m = HM_OFF;
        if (m == HM_OFF) { hd_mode = HM_OFF; hd_mask = 0; }
        else if (hdtex_mode_set(m) < 0) { hd_mode = HM_OFF; hd_mask = 0; }
        if (hd_mode == HM_OFF && hd_toggle) {
            int want = sm && !strcmp(sm, "pack") ? HM_PACK : sm && !strcmp(sm, "ai") ? HM_AI : sm && !strcmp(sm, "mine") ? HM_MINE : HM_PACKAI;
            hd_last_hd = hdtex_mode_available(want) ? want : hdtex_mode_available(HM_PACKAI) ? HM_PACKAI : hdtex_mode_available(HM_PACK) ? HM_PACK : HM_AI;
        }
    }

    const char *pw = getenv("HDTEX_PREWARM");
    for (int l = 0; l < hd_nlayers && (!pw || atoi(pw)) && hd_mode != HM_OFF; l++) {
        snprintf(p, sizeof p, "%s/hdtex_used.txt", hd_dirs[l]);
        FILE *u = fopen(p, "r");
        if (!u) continue;
        if (!hd_order) hd_order = malloc((size_t)nrecs * sizeof *hd_order);
        char line[128];
        while (nhd_order < nrecs && fgets(line, sizeof line, u)) {
            unsigned long long t, tl; unsigned ow, oh, fm;
            if (sscanf(line, "%llx %llx %u %u %u", &t, &tl, &ow, &oh, &fm) != 5) continue;
            HdRec k; memset(&k, 0, sizeof k); k.tex = t; k.tlut = tl; k.ow = (u16)ow; k.oh = (u16)oh; k.fmt = (u8)fm;
            HdRec *r = bsearch(&k, recs, (size_t)nrecs, sizeof *recs, rec_cmp);
            if (!r) continue;
            int id = (int)(r - recs), seen = 0;
            for (int i = 0; i < nhd_order; i++) if (hd_order[i] == id) { seen = 1; break; }
            if (!seen) hd_order[nhd_order++] = id;
        }
        fclose(u);
    }
    if (nhd_order) { pthread_t th; if (pthread_create(&th, 0, prewarm_main, 0) == 0) pthread_detach(th); }
    if (hd_nlayers > 1) {
        fprintf(stderr, "[hdtex] HD textures ON: %d in %d layers (", nrecs, hd_nlayers);
        for (int l = 0; l < hd_nlayers; l++) fprintf(stderr, "%s%s/ %d", l ? ", " : "", hd_dirs[l], g_hd_layer_count[l]);
        fprintf(stderr, "; pre-warming %d used before)\n", nhd_order);
    } else fprintf(stderr, "[hdtex] HD textures ON: %d in %s/ (pre-warming %d used before)\n", nrecs, hd_dir, nhd_order);
    return 1;
}




int hdtex_key(u32 addr, int w, int h, int fmt, const u8 *tmem_tlut, int tlut_bytes, unsigned long long *tex, unsigned long long *tl) {
    extern u8 *g_mem;
    u32 a = addr & 0x01FFFFFFu; size_t n = hd_tex_bytes(w, h, fmt);
    if (a + n > 0x01800000u) return 0;
    *tex = hd_xxh64(g_mem + a, n, 0); *tl = 0;
    if (fmt == 8 || fmt == 9 || fmt == 10) {
        const u8 *t = g_mem + a; int lo = 0x7FFF, hi = 0;
        if (fmt == 8) for (size_t i = 0; i < n; i++) { int x = t[i] >> 4, y = t[i] & 15; if (x < lo) lo = x; if (x > hi) hi = x; if (y < lo) lo = y; if (y > hi) hi = y; }
        else if (fmt == 9) for (size_t i = 0; i < n; i++) { if (t[i] < lo) lo = t[i]; if (t[i] > hi) hi = t[i]; }
        else for (size_t i = 0; i + 1 < n; i += 2) { int x = ((t[i] << 8) | t[i + 1]) & 0x3FFF; if (x < lo) lo = x; if (x > hi) hi = x; }
        if (lo > hi) lo = hi = 0;
        int nb = (hi - lo + 1) * 2;
        if (lo * 2 + nb > tlut_bytes) nb = tlut_bytes - lo * 2;
        *tl = nb > 0 ? hd_xxh64(tmem_tlut + lo * 2, (size_t)nb, 0) : 0;
    }
    return 1;
}











#define STB_IMAGE_WRITE_IMPLEMENTATION
#define STB_IMAGE_WRITE_STATIC
#define STBI_WRITE_NO_STDIO
#include "third_party/stb_image_write.h"
#include <sys/stat.h>
#include <dirent.h>


static void jpg_out(void *ctx, void *data, int size) { fwrite(data, 1, (size_t)size, (FILE *)ctx); }
long hdtex_write_jpg(const char *path, int w, int h, const unsigned char *rgb, int quality) {
    FILE *f = fopen(path, "wb");
    if (!f) return 0;
    int ok = stbi_write_jpg_to_func(jpg_out, f, w, h, 3, rgb, quality);
    long n = ftell(f);
    fclose(f);
    if (!ok || n <= 0) { remove(path); return 0; }
    return n;
}
typedef struct HdItem { struct HdItem *next; char name[96]; int w, h, fmt; double t; u8 *rgba; } HdItem;
static HdItem *hq_head, *hq_tail; static size_t hq_bytes;
static pthread_mutex_t hq_mx = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t hq_cv = PTHREAD_COND_INITIALIZER;
static int hq_started, hq_stop, hq_collect;
static const char *hq_dir, *hq_known;
ull g_hdcollect_written, g_hdcollect_dropped, g_hdcollect_known, g_hdcollect_burst;
#define HQ_SIZES 32
static struct { int w, h, fmt, n, streaming; double t0; } hq_size[HQ_SIZES]; static int hq_nsize;
static void hq_png_put(void *ctx, void *data, int size) { fwrite(data, 1, (size_t)size, (FILE *)ctx); }
static int hq_exists(const char *dir, const char *name) {
    if (!dir || !*dir) return 0;
    char p[700]; snprintf(p, sizeof p, "%s/%s", dir, name);
    struct stat st; return stat(p, &st) == 0;
}
static int hq_size_streaming(int w, int h, int fmt) {
    for (int i = 0; i < hq_nsize; i++) if (hq_size[i].w == w && hq_size[i].h == h && hq_size[i].fmt == fmt) return hq_size[i].streaming;
    return 0;
}
static void hq_write(HdItem *it) {
    if (hq_collect && (hq_size_streaming(it->w, it->h, it->fmt) || hq_exists(hq_known, it->name))) {
        if (!hq_size_streaming(it->w, it->h, it->fmt)) g_hdcollect_known++;
        return;
    }
    char p[700]; snprintf(p, sizeof p, "%s/%s", hq_dir, it->name);
    if (hq_collect && hq_exists(hq_dir, it->name)) { g_hdcollect_known++; return; }
    FILE *f = fopen(p, "wb");
    if (!f) return;
    int ok = stbi_write_png_to_func(hq_png_put, f, it->w, it->h, 4, it->rgba, it->w * 4);
    fclose(f);
    if (ok) { if (hq_collect) g_hdcollect_written++; else { extern unsigned long long g_hddump_written; g_hddump_written++; } }
}
int hdtex_write_png(const char *path, int w, int h, const unsigned char *rgba) {
    FILE *f = fopen(path, "wb");
    if (!f) return 0;
    int ok = stbi_write_png_to_func(hq_png_put, f, w, h, 4, rgba, w * 4);
    fclose(f);
    if (!ok) remove(path);
    return ok;
}
static void *hq_main(void *arg) {
    (void)arg;
    pthread_mutex_lock(&hq_mx);
    for (;;) {
        while (!hq_head && !hq_stop) pthread_cond_wait(&hq_cv, &hq_mx);
        if (!hq_head && hq_stop) break;
        HdItem *it = hq_head;
        double wait = hq_collect ? it->t + 2.0 - hd_now() : 0;
        if (wait > 0 && !hq_stop) {
            pthread_mutex_unlock(&hq_mx);
            struct timespec ts = {0, (long)(fmin(wait, 0.25) * 1e9)}; nanosleep(&ts, 0);
            pthread_mutex_lock(&hq_mx);
            continue;
        }
        hq_head = it->next; if (!hq_head) hq_tail = 0;
        hq_bytes -= (size_t)it->w * it->h * 4;
        pthread_mutex_unlock(&hq_mx);
        hq_write(it);
        free(it->rgba); free(it);
        pthread_mutex_lock(&hq_mx);
    }
    pthread_mutex_unlock(&hq_mx);
    return 0;
}
static pthread_t hq_thread;
static void hq_finish(void) {
    if (!hq_started) return;
    pthread_mutex_lock(&hq_mx); hq_stop = 1; pthread_cond_signal(&hq_cv); pthread_mutex_unlock(&hq_mx);
    pthread_join(hq_thread, 0);
    hq_started = 0;
}




#define HD_COPIES 256
static u32 hdc_lo[HD_COPIES], hdc_hi[HD_COPIES]; static unsigned long long hdc_sum[HD_COPIES]; static int hdc_n, hdc_next;
unsigned long long g_hd_copies_skipped;
static unsigned long long hdc_hash(u32 lo, u32 hi) {
    extern u8 *g_mem;
    unsigned long long h = 1469598103934665603ull;
    if (!g_mem) return 0;
    for (u32 a = lo; a < hi && a < lo + 256 && a < 0x01800000u; a++) h = (h ^ g_mem[a]) * 1099511628211ull;
    return h;
}
void hdtex_note_copy(u32 dst, u32 len) {
    u32 lo = dst & 0x01FFFFFFu, hi = lo + len;
    for (int i = 0; i < hdc_n; i++) if (hdc_lo[i] == lo) { if (hi > hdc_hi[i]) hdc_hi[i] = hi; hdc_sum[i] = hdc_hash(lo, hdc_hi[i]); return; }
    hdc_lo[hdc_next] = lo; hdc_hi[hdc_next] = hi; hdc_sum[hdc_next] = hdc_hash(lo, hi);
    hdc_next = (hdc_next + 1) % HD_COPIES; if (hdc_n < HD_COPIES) hdc_n++;
}


static int hd_from_copy(u32 addr) {
    u32 a = addr & 0x01FFFFFFu;
    for (int i = 0; i < hdc_n; i++) if (a >= hdc_lo[i] && a < hdc_hi[i] && hdc_hash(hdc_lo[i], hdc_hi[i]) == hdc_sum[i]) return 1;
    return 0;
}
int hdtex_is_copy(u32 addr) { return hdc_n && hd_from_copy(addr); }
static int hq_screen_size(int w, int h) {
    static const int sz[][2] = {{320, 224}, {640, 448}, {640, 480}, {320, 240}, {608, 448}, {304, 224}, {640, 528}, {320, 264}};
    for (unsigned i = 0; i < sizeof sz / sizeof sz[0]; i++) if (w == sz[i][0] && h == sz[i][1]) return 1;
    return 0;
}


ull g_hdlearn_written, g_hdlearn_known;
static void hdtex_learn_report(void) {
    fprintf(stderr, "[hdtex] answers: %llu new texture(s) written, %llu already known\n", g_hdlearn_written, g_hdlearn_known);
}
int g_hd_tlut_fmt;
int g_hd_mipped;





static void hd_note_mips(const char *dir, const char *name, unsigned long long id, int m) {
    static unsigned long long *seen; static int nseen, cap; static FILE *f; static int tried;
    unsigned long long k = id * 2 + (m ? 1 : 0);
    for (int i = 0; i < nseen; i++) if (seen[i] == k) return;
    if (nseen >= cap) { cap = cap ? cap * 2 : 1024; unsigned long long *ns = realloc(seen, (size_t)cap * sizeof *seen); if (!ns) return; seen = ns; }
    seen[nseen++] = k;
    if (!f && !tried) { char p[600]; tried = 1; snprintf(p, sizeof p, "%s/texmips.txt", dir); f = fopen(p, "a"); }
    if (f) { fprintf(f, "%s %d\n", name, m ? 1 : 0); fflush(f); }
}
static void hdtex_learn_raw(const char *dir, u32 addr, int w, int h, int fmt, const u8 *tl, int tlb) {
    extern u8 *g_mem;
    unsigned long long tx, th;



    static long long maxn = -1;
    if (maxn < 0) { const char *e = getenv("HDLEARN_MAX"); maxn = e && *e ? atoll(e) : 0; }
    {   static int hooked; if (!hooked) { hooked = 1; atexit(hdtex_learn_report); } }
    if (maxn && (long long)g_hdlearn_written >= maxn) return;
    if (!hdtex_key(addr, w, h, fmt, tl, tlb, &tx, &th)) return;
    static unsigned long long *seen; static int nseen, cap;
    unsigned long long id = tx ^ (th * 0x9E3779B97F4A7C15ull) ^ ((unsigned long long)(w | h << 12 | fmt << 24) << 20);
    for (int i = 0; i < nseen; i++) if (seen[i] == id) return;
    if (nseen >= cap) { cap = cap ? cap * 2 : 1024; seen = realloc(seen, (size_t)cap * sizeof *seen); }
    seen[nseen++] = id;
    char p[700];
    if (fmt == 8 || fmt == 9 || fmt == 10) snprintf(p, sizeof p, "%s/tex1_%dx%d_%016llx_%016llx_%d.raw", dir, w, h, tx, th, fmt);
    else snprintf(p, sizeof p, "%s/tex1_%dx%d_%016llx_%d.raw", dir, w, h, tx, fmt);
    {


        FILE *ex = fopen(p, "rb");
        if (ex) { fclose(ex); g_hdlearn_known++; return; }
    }
    FILE *f = fopen(p, "wb");
    if (!f) return;
    u32 n = (u32)hd_tex_bytes(w, h, fmt), np = (fmt == 8 || fmt == 9 || fmt == 10) && tl ? (u32)tlb : 0;
    u8 hd[16] = {'S', 'R', 'A', 'W', (u8)w, (u8)(w >> 8), (u8)h, (u8)(h >> 8), (u8)fmt, (u8)g_hd_tlut_fmt,
                 (u8)n, (u8)(n >> 8), (u8)(n >> 16), (u8)(n >> 24), 0, 0};
    fwrite(hd, 1, 14, f); fwrite(&np, 4, 1, f);
    fwrite(g_mem + (addr & 0x01FFFFFFu), 1, n, f);
    if (np) fwrite(tl, 1, np, f);
    fclose(f);
    g_hdlearn_written++;
    {
        int dvd_route(u32 addr, const char **path, u32 *foff) __attribute__((weak));
        const char *rp; u32 ro;
        if (dvd_route && dvd_route(addr, &rp, &ro)) {
            char rpth[720]; snprintf(rpth, sizeof rpth, "%s/routes.txt", dir);
            FILE *rf = fopen(rpth, "a");
            const char *nm = strrchr(p, '/'); nm = nm ? nm + 1 : p;
            if (rf) { fprintf(rf, "%.*s.png\t%s\t%u\n", (int)(strlen(nm) - 4), nm, rp, ro); fclose(rf); }
        }
    }
}
static int hq_mode = -1;








static u32 rice_crc(u32 base, int w, int h, int siz, int bpl) {
    int bytes = (w << siz) >> 1; u32 crc = 0;
    if (w <= 0 || h <= 0 || bytes < 4) return 0;
    for (int y = h - 1; y >= 0; y--) {
        u32 esi = 0;
        for (int x = bytes - 4; x >= 0; x -= 4) {
            esi = rd32(base + (u32)((h - 1 - y) * bpl + x)) ^ (u32)x;
            crc = (crc << 4) + ((crc >> 28) & 15);
            crc += esi;
        }
        esi ^= (u32)y;
        crc += esi;
    }
    return crc;
}
static void n64tex_note(const char *path, u32 addr, int w, int h, int fmt, const u8 *tl, int tlb, const u8 *rgba) {
    static u32 g_sys, g_frame; static int ready, off = -1; static FILE *out;
    static unsigned long long *seen; static int nseen, cap;
    if (!ready) {
        ready = 1;
        const char *s = getenv("N64TEX_SYMS"); unsigned a = 0x80137B00u, b = 0x80137B08u;
        if (s) sscanf(s, "%x,%x", &a, &b);
        g_sys = a; g_frame = b; out = fopen(path, "a");
    }
    if (!out) return;
    u32 frame = rd32(g_frame), sys = rd32(g_sys);
    if (!frame || !sys) return;
    static const u32 PIX[2] = {0x1C18, 0x1C08}, TEX[2] = {0x2240, 0x2230};
    u32 pa = addr & 0x1FFFFFFF;
    int tries[2] = {off < 0 ? 0 : off, off < 0 ? 1 : off};
    for (int k = 0; k < 2; k++) {
        int o = tries[k];
        u32 pix = rd32(frame + PIX[o]) & 0x1FFFFFFF;
        if (pa < pix || ((pa - pix) & 0x7FF) || ((pa - pix) >> 11) > 0xFFFF) continue;
        u32 idx = (pa - pix) >> 11, best = 0, bestlast = 0;
        for (int i = 0; i < 2048; i++) {
            u32 t = frame + TEX[o] + (u32)i * 0x6C, pk = rd32(t + 4);
            if (pk == 0xFFFFFFFFu || (pk & 0xFFFF) != idx) continue;
            if ((s16)rd16(t + 0x10) != w || (s16)rd16(t + 0x12) != h) continue;
            u32 last = rd32(t + 0xC);
            if (!best || last >= bestlast) { best = t; bestlast = last; }
        }
        if (!best) continue;
        off = o;
        unsigned long long tx, tlh;
        if (!hdtex_key(addr, w, h, fmt, tl, tlb, &tx, &tlh)) return;
        unsigned long long id = tx ^ (tlh * 0x9E3779B97F4A7C15ull) ^ ((unsigned long long)(w | h << 12 | fmt << 24) << 20);
        for (int i = 0; i < nseen; i++) if (seen[i] == id) return;
        if (nseen >= cap) { cap = cap ? cap * 2 : 1024; seen = realloc(seen, (size_t)cap * sizeof *seen); }
        seen[nseen++] = id;
        char name[120];
        if (fmt == 8 || fmt == 9 || fmt == 10) snprintf(name, sizeof name, "tex1_%dx%d_%016llx_%016llx_%d", w, h, tx, tlh, fmt);
        else snprintf(name, sizeof name, "tex1_%dx%d_%016llx_%d", w, h, tx, fmt);
        u32 nad = rd32(best + 0x14), d0 = rd32(best + 0x24), d1 = rd32(best + 0x28), d2 = rd32(best + 0x2C), d3 = rd32(best + 0x30);
        int x0 = d0 & 0xFFFF, x1 = d0 >> 16, y0 = d1 & 0xFFFF, y1 = d1 >> 16;
        int siz = (d2 >> 22) & 7, nf = (d2 >> 25) & 7, line = (d3 >> 16) & 0xFFFF;
        int tw = ((x1 - x0) >> 2) + 1, th = ((y1 - y0) >> 2) + 1;
        u32 ram = rd32(sys + 0x2C), rbuf = ram ? rd32(ram + 4) : 0, rsize = ram ? rd32(ram + 8) : 0;
        fprintf(out, "%s fmt %d siz %d tile %dx%d line %d addr %06x |", name, nf, siz, tw, th, line, nad);


        u32 rsp = rd32(sys + 0x24 + 4 * 4);
        u32 bases[17]; int nb = 0;
        bases[nb++] = 0;
        for (int sg = 0; rsp && sg < 16; sg++) {
            u32 b = rd32(rsp + 0x3928 + 4 * sg) & 0x00FFFFFF; int dup = 0;
            for (int q = 0; q < nb; q++) dup |= bases[q] == b;
            if (!dup) bases[nb++] = b;
        }
        int Ws[2] = {tw, w}, Hs[2] = {th, h};
        u32 done[64]; int nd = 0;
        for (int q = 0; rbuf && q < nb; q++) for (int a = 0; a < 2; a++) for (int b = 0; b < 2; b++) {
            int W = Ws[a], H = Hs[b];
            if (a && W == Ws[0]) continue;
            if (b && H == Hs[0]) continue;
            int bpls[2] = {line * 8, ((W << siz) + 1) >> 1};
            for (int c = 0; c < 2; c++) {
                if (c && bpls[1] == bpls[0]) continue;
                u32 pa2 = bases[q] + (nad & 0x00FFFFFF);
                if (bpls[c] <= 0 || pa2 + (u32)(bpls[c] * H) > rsize) continue;
                u32 crc = rice_crc(rbuf + pa2, W, H, siz, bpls[c]); int dup = 0;
                for (int z = 0; z < nd; z++) dup |= done[z] == crc;
                if (dup || nd >= 64) continue;
                done[nd++] = crc;
                int same = -1;
                if (rgba && siz == 2 && nf == 0 && W <= w) {
                    same = 0;
                    for (int x = 0; x < W && x < 8; x++) {
                        u32 px = rd16(rbuf + pa2 + 2 * x);
                        int r = ((px >> 11) & 31) * 255 / 31;
                        same += abs(r - rgba[4 * x]) <= 9;
                    }
                }
                fprintf(out, " %08X:%dx%d:%d:%06x%s", crc, W, H, bpls[c], pa2, same < 0 ? "" : same >= 7 ? "*" : "");
            }
        }
        fputc('\n', out); fflush(out);
        return;
    }
}
void hdtex_dump(u32 addr, int w, int h, int fmt, const u8 *tmem_tlut, int tlut_bytes, const u8 *rgba) {
    int mode = hq_mode;
    if (mode < 0) {
        const char *dd = getenv("HDDUMP"), *dc = getenv("HDCOLLECT");
        mode = hq_mode = (dd && *dd) ? 1 : (dc && *dc) ? 2 : 0;
        hq_dir = mode == 1 ? dd : dc; hq_collect = mode == 2; hq_known = getenv("HDCOLLECT_KNOWN");
        if (mode) rt_mkdirs(hq_dir);
    }
    {

        static const char *nm = (const char *)1;
        if (nm == (const char *)1) nm = getenv("N64TEX_MAP");
        if (nm && *nm) n64tex_note(nm, addr, w, h, fmt, tmem_tlut, tlut_bytes, rgba);
    }
    if (hdc_n && hd_from_copy(addr)) { g_hd_copies_skipped++; return; }
    {

        static const char *ld = (const char *)1;
        if (ld == (const char *)1) { ld = getenv("HDLEARN"); if (ld && *ld) rt_mkdirs(ld); }
        if (ld && *ld) hdtex_learn_raw(ld, addr, w, h, fmt, tmem_tlut, tlut_bytes);
    }
    if (!mode || !rgba) return;
    if ((hq_collect || (getenv("HDDUMP_SKIP_MOVIES") && atoi(getenv("HDDUMP_SKIP_MOVIES")))) && hq_screen_size(w, h)) return;
    unsigned long long tx, tl;
    if (!hdtex_key(addr, w, h, fmt, tmem_tlut, tlut_bytes, &tx, &tl)) return;
    static unsigned long long *seen; static int nseen, cap;
    unsigned long long id = tx ^ (tl * 0x9E3779B97F4A7C15ull) ^ ((unsigned long long)(w | h << 12 | fmt << 24) << 20);
    {
        char nm[96];
        if (fmt == 8 || fmt == 9 || fmt == 10) snprintf(nm, sizeof nm, "tex1_%dx%d_%016llx_%016llx_%d", w, h, tx, tl, fmt);
        else snprintf(nm, sizeof nm, "tex1_%dx%d_%016llx_%d", w, h, tx, fmt);
        pthread_mutex_lock(&hq_mx); hd_note_mips(hq_dir, nm, id, g_hd_mipped); pthread_mutex_unlock(&hq_mx);
    }
    for (int i = 0; i < nseen; i++) if (seen[i] == id) return;
    if (nseen >= cap) { cap = cap ? cap * 2 : 1024; seen = realloc(seen, (size_t)cap * sizeof *seen); }
    seen[nseen++] = id;
    double now = hd_now();
    pthread_mutex_lock(&hq_mx);
    static int skip_movies = -1;
    if (skip_movies < 0) skip_movies = getenv("HDDUMP_SKIP_MOVIES") && atoi(getenv("HDDUMP_SKIP_MOVIES"));
    if (hq_collect || skip_movies) {
        int i;
        for (i = 0; i < hq_nsize; i++) if (hq_size[i].w == w && hq_size[i].h == h && hq_size[i].fmt == fmt) break;
        if (i == hq_nsize && hq_nsize < HQ_SIZES) { hq_size[i].w = w; hq_size[i].h = h; hq_size[i].fmt = fmt; hq_size[i].t0 = now; hq_nsize++; }
        if (i < HQ_SIZES) {
            if (now - hq_size[i].t0 > 2.0) { hq_size[i].t0 = now; hq_size[i].n = 0; }
            if (++hq_size[i].n > 24 && !hq_size[i].streaming) { hq_size[i].streaming = 1; g_hdcollect_burst++; }
            if (hq_size[i].streaming) { pthread_mutex_unlock(&hq_mx); return; }
        }
    }
    size_t bytes = (size_t)w * h * 4;
    if (hq_bytes + bytes > (64u << 20)) { g_hdcollect_dropped++; pthread_mutex_unlock(&hq_mx); return; }
    HdItem *it = calloc(1, sizeof *it);
    u8 *copy = it ? malloc(bytes) : 0;
    if (!it || !copy) { free(it); pthread_mutex_unlock(&hq_mx); return; }
    memcpy(copy, rgba, bytes);
    it->rgba = copy; it->w = w; it->h = h; it->fmt = fmt; it->t = now;
    if (fmt == 8 || fmt == 9 || fmt == 10) snprintf(it->name, sizeof it->name, "tex1_%dx%d_%016llx_%016llx_%d.png", w, h, tx, tl, fmt);
    else snprintf(it->name, sizeof it->name, "tex1_%dx%d_%016llx_%d.png", w, h, tx, fmt);
    if (hq_tail) hq_tail->next = it; else hq_head = it;
    hq_tail = it; hq_bytes += bytes;
    if (!hq_started && pthread_create(&hq_thread, 0, hq_main, 0) == 0) { hq_started = 1; atexit(hq_finish); }
    pthread_cond_signal(&hq_cv);
    pthread_mutex_unlock(&hq_mx);
}



int hdtex_test_collect(const char *dir) {
#ifdef _WIN32
    (void)dir; return 0;
#else
    extern u8 *g_mem;
    if (!g_mem) g_mem = calloc(1, 0x02000000);
    char known[600]; snprintf(known, sizeof known, "%s/known", dir);
    setenv("HDCOLLECT", dir, 1); setenv("HDCOLLECT_KNOWN", known, 1); unsetenv("HDDUMP");
    hq_mode = -1;
    hdc_n = hdc_next = 0;
    rt_mkdirs(known);
    u8 *rgba = calloc(320 * 224, 4);
    for (int i = 0; i < 40; i++) {
        u8 *t = g_mem + 0x100000 + (u32)i * 0x40000;
        for (int k = 0; k < 0x40000; k++) t[k] = (u8)(k * 7 + i * 131 + (k >> 8));
    }
    unsigned long long tx, tl;
    hdtex_key(0x100000, 32, 32, 6, 0, 0, &tx, &tl);
    { char p[700]; snprintf(p, sizeof p, "%s/tex1_32x32_%016llx_6.png", known, tx); FILE *f = fopen(p, "wb"); if (f) fclose(f); }
    for (int i = 0; i < 5; i++) hdtex_dump(0x100000 + (u32)i * 0x40000, 32, 32, 6, 0, 0, rgba);
    hdtex_dump(0x100000 + 1 * 0x40000, 32, 32, 6, 0, 0, rgba);
    for (int i = 5; i < 35; i++) hdtex_dump(0x100000 + (u32)i * 0x40000, 16, 64, 6, 0, 0, rgba);
    hdtex_dump(0x100000 + 36 * 0x40000, 320, 224, 6, 0, 0, rgba);
    hdtex_note_copy(0x80000000u + 0x100000 + 37 * 0x40000, 64 * 64 * 4);
    hdtex_dump(0x100000 + 37 * 0x40000, 64, 64, 6, 0, 0, rgba);
    hdtex_note_copy(0x80000000u + 0x100000 + 38 * 0x40000, 64 * 64 * 4);
    for (int k = 0; k < 4096; k++) g_mem[0x100000 + 38 * 0x40000 + k] ^= 0x5A;
    hdtex_dump(0x100000 + 38 * 0x40000, 64, 64, 6, 0, 0, rgba);
    { void hdtex_dump_finish(void); hdtex_dump_finish(); }
    free(rgba);
    int files = 0;
    DIR *d = opendir(dir); struct dirent *e;
    while (d && (e = readdir(d))) files += strncmp(e->d_name, "tex1_", 5) == 0;
    if (d) closedir(d);
    int bad = (files != 5) + (g_hdcollect_written != 5) + (g_hdcollect_known != 1) + (g_hdcollect_burst != 1);
    if (bad) fprintf(stderr, "[hdtex] collect test: %d files, %llu written, %llu known, %llu bursts\n", files, g_hdcollect_written, g_hdcollect_known, g_hdcollect_burst);
    return bad;
#endif
}

void hdtex_dump_finish(void) {
    hq_finish();
    if (g_hd_copies_skipped && (hq_mode > 0 || getenv("HDLEARN")))
        fprintf(stderr, "[hdtex] %llu texture read(s) from copies of the screen skipped (not textures of the game)\n", g_hd_copies_skipped);
    if (hq_collect)
        fprintf(stderr, "[hdtex] collected %llu new textures for the AI into %s (%llu already known, %llu sizes skipped as "
                "movies / animations, %llu dropped while busy)\n", g_hdcollect_written, hq_dir, g_hdcollect_known,
                g_hdcollect_burst, g_hdcollect_dropped);
}









typedef struct { u64 tex; int w, h, fmt; } HdSkip;
static HdSkip hd_skip[256]; static int hd_nskip = -1; ull g_hd_skipped;
static void hd_skip_load(void) {
    hd_nskip = 0;
    const char *e = getenv("HDTEX_SKIP"); if (!e || !*e) return;
    char list[2048]; snprintf(list, sizeof list, "%s", e);
    for (char *p = strtok(list, ";"); p; p = strtok(NULL, ";")) {
        FILE *f = fopen(p, "r"); if (!f) continue;
        char line[256];
        while (fgets(line, sizeof line, f) && hd_nskip < 256) {
            unsigned long long t, tl; int w, h, fm;
            if (line[0] == '#' || sscanf(line, "%llx %llx %d %d %d", &t, &tl, &w, &h, &fm) != 5) continue;
            hd_skip[hd_nskip].tex = t; hd_skip[hd_nskip].w = w; hd_skip[hd_nskip].h = h; hd_skip[hd_nskip].fmt = fm; hd_nskip++;
        }
        fclose(f);
    }
    if (hd_nskip) fprintf(stderr, "[hdtex] %d texture(s) always keep the game's original (HDTEX_SKIP)\n", hd_nskip);
}
static int hd_skipped(const HdRec *k) {
    if (hd_nskip < 0) hd_skip_load();
    for (int i = 0; i < hd_nskip; i++)
        if (hd_skip[i].tex == k->tex && hd_skip[i].w == k->ow && hd_skip[i].h == k->oh && hd_skip[i].fmt == k->fmt) { g_hd_skipped++; return 1; }
    return 0;
}
int hdtex_find(u32 addr, int w, int h, int fmt, const u8 *tmem_tlut, int tlut_bytes) {
    if (!hdtex_enabled() || !hd_mask || w > 1024 || h > 1024) return 0;
    extern u8 *g_mem;
    u32 a = addr & 0x01FFFFFFu; size_t n = hd_tex_bytes(w, h, fmt);
    if (a + n > 0x01800000u) return 0;
    g_hd_lookups++;
    HdRec k; memset(&k, 0, sizeof k);
    k.tex = hd_xxh64(g_mem + a, n, 0); k.ow = (u16)w; k.oh = (u16)h; k.fmt = (u8)fmt;
    if (hd_skipped(&k)) return 0;
    if (fmt == 8 || fmt == 9 || fmt == 10) {
        const u8 *t = g_mem + a; int lo = 0x7FFF, hi = 0;
        if (fmt == 8) for (size_t i = 0; i < n; i++) { int x = t[i] >> 4, y = t[i] & 15; if (x < lo) lo = x; if (x > hi) hi = x; if (y < lo) lo = y; if (y > hi) hi = y; }
        else if (fmt == 9) for (size_t i = 0; i < n; i++) { if (t[i] < lo) lo = t[i]; if (t[i] > hi) hi = t[i]; }
        else for (size_t i = 0; i + 1 < n; i += 2) { int x = ((t[i] << 8) | t[i + 1]) & 0x3FFF; if (x < lo) lo = x; if (x > hi) hi = x; }
        if (lo > hi) lo = hi = 0;
        int nb = (hi - lo + 1) * 2;
        if (lo * 2 + nb > tlut_bytes) nb = tlut_bytes - lo * 2;
        k.tlut = nb > 0 ? hd_xxh64(tmem_tlut + lo * 2, (size_t)nb, 0) : 0;
        HdRec *r = hd_pick(&k);
        u64 exact = k.tlut; k.tlut = ~0ull;
        HdRec *any = hd_pick(&k);
        if (!r || (any && any->layer < r->layer)) r = any;
        k.tlut = exact;
        if (r) { g_hd_hits++; g_hd_layer_hits[r->layer]++; return (int)(r - recs) + 1; }
        k.tlut = nb > 0 ? hd_xxh64(tmem_tlut + lo * 2, (size_t)nb, 0) : 0; miss_note(&k, 1);
        return 0;
    }
    HdRec *r = hd_pick(&k);
    if (r) { g_hd_hits++; g_hd_layer_hits[r->layer]++; return (int)(r - recs) + 1; }
    miss_note(&k, 0);
    return 0;
}



const u8 *hdtex_data(int id, int *w, int *h, int *codec, int *levels) {
    if (id <= 0 || id > nrecs) return 0;
    HdRec *r = &recs[id - 1];
    pthread_mutex_lock(&hd_mx);
    if (!hd_mem[id - 1]) {
        double t0 = hd_now();
        u8 *b = malloc((size_t)r->len);
        FILE *bf = binf[r->layer];
        if (b && bf && HSEEK(bf, r->off) == 0 && fread(b, 1, (size_t)r->len, bf) == r->len) hd_mem[id - 1] = b;
        else free(b);
        double ms = (hd_now() - t0) * 1000; if (ms > g_hd_load_ms_max) g_hd_load_ms_max = ms;
    }
    const u8 *d = hd_mem[id - 1];
    if (d && !hd_used_mark[id - 1]) {
        hd_used_mark[id - 1] = 1;
        if (!hd_order) hd_order = malloc((size_t)nrecs * sizeof *hd_order);
        int seen = 0; for (int i = 0; i < nhd_order; i++) if (hd_order[i] == id - 1) { seen = 1; break; }
        if (!seen && nhd_order < nrecs) hd_order[nhd_order++] = id - 1;
    }
    pthread_mutex_unlock(&hd_mx);
    if (!d) return 0;
    g_hd_loaded_bytes += r->len;
    *w = (int)r->hw; *h = (int)r->hh; *codec = r->codec; *levels = r->levels;
    return d;
}
void hdtex_release(int id) {
    if (id <= 0 || id > nrecs) return;
    pthread_mutex_lock(&hd_mx); free(hd_mem[id - 1]); hd_mem[id - 1] = 0; pthread_mutex_unlock(&hd_mx);
}
u64 hdtex_vram_bytes(int id) { return id > 0 && id <= nrecs ? recs[id - 1].len : 0; }


void hdtex_stats(void) {
    if (hd_on != 1) return;
    char p[600]; snprintf(p, sizeof p, "%s/hdtex_used.txt", hd_dir);
    FILE *u = fopen(p, "w");
    if (u) {
        for (int i = 0; i < nhd_order; i++) {
            HdRec *r = &recs[hd_order[i]];
            fprintf(u, "%016llx %016llx %u %u %u\n", (ull)r->tex, (ull)r->tlut, r->ow, r->oh, r->fmt);
        }
        fclose(u);
    }
    fprintf(stderr, "[hdtex] replaced %llu of %llu textures looked up (%.0f MB of HD data uploaded, %llu pre-warmed, "
            "%llu dropped for the %s MB budget, slowest disk read %.1f ms)\n", g_hd_hits, g_hd_lookups,
            g_hd_loaded_bytes / 1048576.0, g_hd_prewarmed, g_hd_dropped, getenv("HDTEX_MB") ? getenv("HDTEX_MB") : "1024",
            g_hd_load_ms_max);
    if (g_hd_skipped) fprintf(stderr, "[hdtex] %llu look-up(s) kept the game's original texture (HDTEX_SKIP list)\n", g_hd_skipped);
    if (hd_nlayers > 1) {
        fprintf(stderr, "[hdtex] layers:");
        for (int l = 0; l < hd_nlayers; l++) fprintf(stderr, " %s/ %llu replaced (%d textures)", hd_dirs[l], g_hd_layer_hits[l], g_hd_layer_count[l]);
        fprintf(stderr, "\n");
    }
    if (nhd_miss) {
        int idx[512]; for (int i = 0; i < nhd_miss; i++) idx[i] = i;
        for (int i = 0; i < nhd_miss; i++) for (int j = i + 1; j < nhd_miss; j++) if (hd_miss[idx[j]].n > hd_miss[idx[i]].n) { int t = idx[i]; idx[i] = idx[j]; idx[j] = t; }
        fprintf(stderr, "[hdtex] %d different textures had no HD version; most used:", nhd_miss);
        for (int i = 0; i < nhd_miss && i < 8; i++) {
            const HdMiss *m = &hd_miss[idx[i]];
            if (m->fmt >= 8 && m->fmt <= 10) fprintf(stderr, " tex1_%ux%u_%016llx_%016llx_%u (x%u)", m->w, m->h, (ull)m->tex, (ull)m->tlut, m->fmt, m->n);
            else fprintf(stderr, " tex1_%ux%u_%016llx_%u (x%u)", m->w, m->h, (ull)m->tex, m->fmt, m->n);
        }
        fprintf(stderr, "\n");
    }
}




double hdtex_test_prewarm_block(void) {
    if (!hdtex_enabled() || nhd_order < 2) return -1;
    struct timespec ts = {0, 50 * 1000000L}; nanosleep(&ts, 0);
    int id = hd_order[nhd_order - 1] + 1, w, h, c, l;
    double t0 = hd_now(); const u8 *d = hdtex_data(id, &w, &h, &c, &l); double ms = (hd_now() - t0) * 1000;
    return d ? ms : -1;
}

int hdtex_selftest(void) {
    int bad = 0;
    bad += hd_xxh64("", 0, 0) != 0xEF46DB3751D8E999ull;
    bad += hd_xxh64("a", 1, 0) != 0xD24EC4F1A98C6E5Bull;
    bad += hd_xxh64("abc", 3, 0) != 0x44BC2CF5AD770999ull;
    bad += hd_xxh64("Nobody inspects the spammish repetition", 39, 0) != 0xFBCEA83C8A378BF1ull;
    bad += hd_tex_bytes(40, 40, 9) != 1600 || hd_tex_bytes(4, 4, 6) != 64 || hd_tex_bytes(256, 1024, 14) != 131072 || hd_tex_bytes(304, 224, 1) != 68096;
    return bad;
}
void hdtex_state_reset(void) { hdc_n = hdc_next = 0; }
