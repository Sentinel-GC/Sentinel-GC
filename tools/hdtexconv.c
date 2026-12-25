

















/* Reads the zip itself (stored + deflate; PNG + zlib from stb_image, DXT encoder stb_dxt - both public domain). */

#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_PNG
#define STBI_NO_STDIO
#include "third_party/stb_image.h"
#define STB_DXT_IMPLEMENTATION
#include "third_party/stb_dxt.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <math.h>
#include <dirent.h>
#include <sys/stat.h>

#ifdef _WIN32
#include <direct.h>
#endif
#include "rt_mkdirs.h"
#define MKDIR(d) rt_mkdirs(d)
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;

#pragma pack(push, 1)
typedef struct {
    u64 tex;
    u64 tlut;
    u16 ow, oh;
    u8 fmt;
    u8 codec;
    u8 levels;
    u8 flags;
    u32 hw, hh;
    u64 off, len;
    u8 pad[16];
} Rec;
#pragma pack(pop)


static FILE *zf;
static u32 rd16(const u8 *p) { return p[0] | p[1] << 8; }
static u32 rd32(const u8 *p) { return p[0] | p[1] << 8 | p[2] << 16 | (u32)p[3] << 24; }
static u64 rd64(const u8 *p) { return rd32(p) | (u64)rd32(p + 4) << 32; }
#ifdef _WIN32
#define FSEEK _fseeki64
#define FTELL _ftelli64
#else
#define FSEEK fseeko
#define FTELL ftello
#endif
typedef struct { char name[512]; u32 method; u64 csize, usize, lho; char *path; } ZEnt;
static ZEnt *zents; static int nz, zcap;


static void dir_walk(const char *root, const char *rel, int depth) {
    char full[1024]; snprintf(full, sizeof full, "%s%s%s", root, rel[0] ? "/" : "", rel);
    DIR *d = opendir(full);
    if (!d || depth > 12) { if (d) closedir(d); return; }
    struct dirent *e;
    while ((e = readdir(d))) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        char r2[512], f2[1024]; struct stat st;
        snprintf(r2, sizeof r2, "%s%s%s", rel, rel[0] ? "/" : "", e->d_name);
        snprintf(f2, sizeof f2, "%s/%s", root, r2);
        if (stat(f2, &st)) continue;
        if (S_ISDIR(st.st_mode)) { dir_walk(root, r2, depth + 1); continue; }
        if (nz >= zcap) { zcap = zcap ? zcap * 2 : 4096; zents = realloc(zents, (size_t)zcap * sizeof *zents); }
        ZEnt *z = &zents[nz++]; memset(z, 0, sizeof *z);
        snprintf(z->name, sizeof z->name, "%s", r2); z->path = strdup(f2); z->usize = z->csize = (u64)st.st_size;
    }
    closedir(d);
}
static int zip_open(const char *path) {
    struct stat dst;
    if (!stat(path, &dst) && S_ISDIR(dst.st_mode)) {
        dir_walk(path, "", 0);
        if (!nz) { fprintf(stderr, "hdtexconv: the folder %s is empty\n", path); return 0; }
        return 1;
    }
    zf = fopen(path, "rb");
    if (!zf) { fprintf(stderr, "hdtexconv: cannot open %s\n", path); return 0; }
    FSEEK(zf, 0, SEEK_END); long long n = FTELL(zf);
    long long tail = n < 65557 + 20 ? n : 65557 + 20;
    u8 *t = malloc((size_t)tail);
    FSEEK(zf, n - tail, SEEK_SET);
    if (n <= 22 || fread(t, 1, (size_t)tail, zf) != (size_t)tail) { fprintf(stderr, "hdtexconv: %s is not a zip\n", path); return 0; }
    long long e = -1;
    for (long long i = tail - 22; i >= 0; i--) if (rd32(t + i) == 0x06054b50) { e = i; break; }
    if (e < 0) { fprintf(stderr, "hdtexconv: no zip directory found (not a zip, or damaged)\n"); return 0; }
    u64 cnt = rd16(t + e + 10), cdoff = rd32(t + e + 16), cdsize = rd32(t + e + 12);
    if (cnt == 0xFFFF || cdoff == 0xFFFFFFFFu || cdsize == 0xFFFFFFFFu) {
        if (e < 20 || rd32(t + e - 20) != 0x07064b50) { fprintf(stderr, "hdtexconv: zip64 locator missing\n"); return 0; }
        u64 z64 = rd64(t + e - 20 + 8); u8 h[56];
        FSEEK(zf, (long long)z64, SEEK_SET);
        if (fread(h, 1, 56, zf) != 56 || rd32(h) != 0x06064b50) { fprintf(stderr, "hdtexconv: zip64 directory damaged\n"); return 0; }
        cnt = rd64(h + 32); cdsize = rd64(h + 40); cdoff = rd64(h + 48);
    }
    free(t);
    u8 *cd = malloc((size_t)cdsize);
    FSEEK(zf, (long long)cdoff, SEEK_SET);
    if (!cd || fread(cd, 1, (size_t)cdsize, zf) != (size_t)cdsize) { fprintf(stderr, "hdtexconv: cannot read the zip directory\n"); return 0; }
    zents = calloc((size_t)cnt + 1, sizeof *zents);
    size_t p = 0;
    for (u64 i = 0; i < cnt; i++) {
        if (p + 46 > cdsize || rd32(cd + p) != 0x02014b50) { fprintf(stderr, "hdtexconv: zip directory damaged at entry %llu\n", (unsigned long long)i); return 0; }
        ZEnt *z = &zents[nz];
        z->method = rd16(cd + p + 10); z->csize = rd32(cd + p + 20); z->usize = rd32(cd + p + 24);
        u32 nl = rd16(cd + p + 28), xl = rd16(cd + p + 30), cl = rd16(cd + p + 32);
        z->lho = rd32(cd + p + 42);
        const u8 *x = cd + p + 46 + nl, *xe = x + xl;
        while (x + 4 <= xe) {
            u32 id = rd16(x), sz = rd16(x + 2); const u8 *v = x + 4;
            if (id == 1) {
                if (z->usize == 0xFFFFFFFFu && v + 8 <= x + 4 + sz) { z->usize = rd64(v); v += 8; }
                if (z->csize == 0xFFFFFFFFu && v + 8 <= x + 4 + sz) { z->csize = rd64(v); v += 8; }
                if (z->lho == 0xFFFFFFFFu && v + 8 <= x + 4 + sz) { z->lho = rd64(v); }
            }
            x += 4 + sz;
        }
        u32 k = nl < sizeof z->name - 1 ? nl : sizeof z->name - 1;
        memcpy(z->name, cd + p + 46, k); z->name[k] = 0;
        for (char *c = z->name; *c; c++) if (*c == '\\') *c = '/';
        p += 46 + nl + xl + cl;
        if (k && z->name[k - 1] != '/') nz++;
    }
    free(cd);
    return 1;
}
static u8 *zip_read(const ZEnt *z, int *outlen) {
    u8 h[30];
    if (z->path) {
        if (z->usize > 0x7FFFFFFF) return 0;
        FILE *f = fopen(z->path, "rb"); if (!f) return 0;
        u8 *b = malloc(z->usize ? (size_t)z->usize : 1);
        size_t n = b ? fread(b, 1, (size_t)z->usize, f) : 0; fclose(f);
        if (!b || n != (size_t)z->usize) { free(b); return 0; }
        *outlen = (int)n; return b;
    }
    if (z->csize > 0x7FFFFFFF || z->usize > 0x7FFFFFFF) return 0;
    FSEEK(zf, (long long)z->lho, SEEK_SET);
    if (fread(h, 1, 30, zf) != 30 || rd32(h) != 0x04034b50) return 0;
    FSEEK(zf, (long long)(z->lho + 30 + rd16(h + 26) + rd16(h + 28)), SEEK_SET);
    u8 *c = malloc(z->csize ? (size_t)z->csize : 1);
    if (!c || fread(c, 1, (size_t)z->csize, zf) != (size_t)z->csize) { free(c); return 0; }
    if (z->method == 0) { *outlen = (int)z->csize; return c; }
    u8 *o = z->method == 8 ? (u8 *)stbi_zlib_decode_noheader_malloc((const char *)c, (int)z->csize, outlen) : 0;
    free(c);
    return o;
}


typedef struct { u32 w, h, fmt, mip, has_m; u64 tex, tlut; int tlut_kind; char base[160]; } DName;
static int hex16(const char *s, u64 *v) {
    u64 x = 0;
    for (int i = 0; i < 16; i++) { int c = s[i]; if (!isxdigit(c) || isupper(c)) return 0; x = x << 4 | (u64)(c <= '9' ? c - '0' : c - 'a' + 10); }
    *v = x; return 1;
}
static int parse_name(const char *path, DName *d) {
    const char *n = strrchr(path, '/'); n = n ? n + 1 : path;
    memset(d, 0, sizeof *d);
    const char *s = n;
    if (strncmp(s, "tex1_", 5)) return 0;
    s += 5;
    char *e; d->w = (u32)strtoul(s, &e, 10); if (e == s || *e != 'x') return 0; s = e + 1;
    d->h = (u32)strtoul(s, &e, 10); if (e == s || *e != '_') return 0; s = e + 1;
    if (!strncmp(s, "m_", 2)) { d->has_m = 1; s += 2; }
    if (!hex16(s, &d->tex) || s[16] != '_') return 0;
    s += 17;
    if (s[0] == '$' && s[1] == '_') { d->tlut_kind = 2; s += 2; }
    else if (strlen(s) > 17 && hex16(s, &d->tlut) && s[16] == '_') { d->tlut_kind = 1; s += 17; }
    d->fmt = (u32)strtoul(s, &e, 10); if (e == s) return 0; s = e;
    if (!strncmp(s, "_arb", 4)) s += 4;
    if (!strncmp(s, "_mip", 4)) { d->mip = (u32)strtoul(s + 4, &e, 10); if (e == s + 4 || d->mip == 0) return 0; s = e; }
    int dds = !strcmp(s, ".dds") || !strcmp(s, ".DDS");
    if (!dds && strcmp(s, ".png") && strcmp(s, ".PNG")) return 0;
    if (d->fmt > 14 || d->w == 0 || d->h == 0 || d->w > 1024 || d->h > 1024) return 0;
    snprintf(d->base, sizeof d->base, "%ux%u_%016llx_%016llx_%d_%u", d->w, d->h, (unsigned long long)d->tex,
             (unsigned long long)d->tlut, d->tlut_kind, d->fmt);
    return dds ? 2 : 1;
}


typedef struct { int w, h; u8 *px; } Img;
static Img half(const Img *a) {
    Img b; b.w = a->w > 1 ? a->w / 2 : 1; b.h = a->h > 1 ? a->h / 2 : 1; b.px = malloc((size_t)b.w * b.h * 4);
    for (int y = 0; y < b.h; y++) for (int x = 0; x < b.w; x++) for (int c = 0; c < 4; c++) {
        int x0 = x * 2 < a->w ? x * 2 : a->w - 1, x1 = x * 2 + 1 < a->w ? x * 2 + 1 : x0;
        int y0 = y * 2 < a->h ? y * 2 : a->h - 1, y1 = y * 2 + 1 < a->h ? y * 2 + 1 : y0;
        int s = a->px[(y0 * a->w + x0) * 4 + c] + a->px[(y0 * a->w + x1) * 4 + c] + a->px[(y1 * a->w + x0) * 4 + c] + a->px[(y1 * a->w + x1) * 4 + c];
        b.px[(y * b.w + x) * 4 + c] = (u8)((s + 2) / 4);
    }
    return b;
}


/* finer colour: smooth gradients, no blotchy blocks in the AI textures). Encoder: tools/bc7enc (Rich Geldreich, MIT / */
/* public domain), built with the converter. DDS files from a pack are still copied as they are. */
void sentinel_bc7_init(void); void sentinel_bc7_block(unsigned char *out, const unsigned char *rgba, int quality);
int sentinel_bc7_unpack(const unsigned char *block, unsigned char *rgba);
static int g_bc7, g_bc7_quality = 1;
static size_t dxt_size(int w, int h, int codec) { return (size_t)((w + 3) / 4) * ((h + 3) / 4) * (codec == 1 ? 8 : 16); }
static void dxt_encode(const Img *m, int codec, u8 *out) {
    u8 blk[64];
    for (int by = 0; by < m->h; by += 4) for (int bx = 0; bx < m->w; bx += 4) {
        for (int y = 0; y < 4; y++) for (int x = 0; x < 4; x++) {
            int sx = bx + x < m->w ? bx + x : m->w - 1, sy = by + y < m->h ? by + y : m->h - 1;
            memcpy(blk + (y * 4 + x) * 4, m->px + ((size_t)sy * m->w + sx) * 4, 4);
        }
        if (codec == 7) sentinel_bc7_block(out, blk, g_bc7_quality);
        else stb_compress_dxt_block(out, blk, codec == 3, STB_DXT_HIGHQUAL);
        out += codec == 1 ? 8 : 16;
    }
}
static int opaque(const Img *m) { for (size_t i = 0; i < (size_t)m->w * m->h; i++) if (m->px[i * 4 + 3] != 255) return 0; return 1; }





typedef struct { int w, h, levels, codec; const u8 *data; size_t len; const char *why; } Dds;
static int mask_shift(u32 m) { int s = 0; if (!m) return 0; while (!(m & 1)) { m >>= 1; s++; } return s; }
static int dds_parse(const u8 *b, size_t n, Dds *o) {
    memset(o, 0, sizeof *o);
    if (n < 128 || memcmp(b, "DDS ", 4) || rd32(b + 4) != 124) { o->why = "not a DDS file"; return 0; }
    o->h = (int)rd32(b + 12); o->w = (int)rd32(b + 16);
    u32 mips = rd32(b + 28), pff = rd32(b + 80), cc = rd32(b + 84), bits = rd32(b + 88);
    if ((rd32(b + 112) & 0x200) || (rd32(b + 116) & 0x200000)) { o->why = "cube map / volume texture"; return 0; }
    size_t hdr = 128;
    o->levels = mips ? (int)mips : 1; if (o->levels > 16) o->levels = 16;
    if ((pff & 4) && cc == 0x30315844) {
        if (n < 148) { o->why = "DX10 header cut short"; return 0; }
        u32 dx = rd32(b + 128); hdr = 148;
        o->codec = dx == 71 || dx == 72 ? 4 : dx == 74 || dx == 75 ? 2 : dx == 77 || dx == 78 ? 3 : dx == 98 || dx == 99 ? 7
                 : dx == 28 || dx == 29 ? -1 : dx == 87 || dx == 91 ? -2 : 0;
        if (!o->codec) { o->why = "DXGI format not supported"; return 0; }
    } else if (pff & 4) {
        o->codec = cc == 0x31545844 ? 4 : (cc == 0x32545844 || cc == 0x33545844) ? 2 : (cc == 0x34545844 || cc == 0x35545844) ? 3 : 0;
        if (!o->codec) { o->why = "compression (FourCC) not supported"; return 0; }
    } else if ((pff & 0x40) && bits == 32) o->codec = -3;
    else { o->why = "pixel format not supported"; return 0; }
    o->data = b + hdr; o->len = n - hdr;
    if (o->codec > 0) {
        size_t need = 0; int lw = o->w, lh = o->h, l;
        for (l = 0; l < o->levels; l++) { size_t sz = dxt_size(lw, lh, o->codec == 4 ? 1 : 3);
            if (need + sz > o->len) break;
            need += sz; lw = lw > 1 ? lw / 2 : 1; lh = lh > 1 ? lh / 2 : 1; }
        if (!l) { o->why = "data shorter than its size"; return 0; }
        o->levels = l; o->len = need;
    } else if (o->len < (size_t)o->w * o->h * 4) { o->why = "data shorter than its size"; return 0; }
    return 1;
}

static u8 *dds_rgba(const u8 *b, const Dds *o) {
    u8 *px = malloc((size_t)o->w * o->h * 4);
    u32 rm, gm, bm, am;
    if (o->codec == -1) { rm = 0xFF; gm = 0xFF00; bm = 0xFF0000; am = 0xFF000000u; }
    else if (o->codec == -2) { rm = 0xFF0000; gm = 0xFF00; bm = 0xFF; am = 0xFF000000u; }
    else { rm = rd32(b + 92); gm = rd32(b + 96); bm = rd32(b + 100); am = (rd32(b + 80) & 1) ? rd32(b + 104) : 0; }
    int rs = mask_shift(rm), gs = mask_shift(gm), bsh = mask_shift(bm), as = mask_shift(am);
    for (size_t i = 0; i < (size_t)o->w * o->h; i++) {
        u32 v = rd32(o->data + i * 4);
        px[i * 4] = (u8)((v & rm) >> rs); px[i * 4 + 1] = (u8)((v & gm) >> gs); px[i * 4 + 2] = (u8)((v & bm) >> bsh);
        px[i * 4 + 3] = am ? (u8)((v & am) >> as) : 255;
    }
    return px;
}


typedef struct { DName d; int ent; int mips[16]; int dds; } Tex;
static int cmp_base(const void *a, const void *b) { return strcmp(((const Tex *)a)->d.base, ((const Tex *)b)->d.base); }



static int g_max_scale;
static int convert(const char *zip, const char *gameid, const char *out, int quiet) {
    if (!zip_open(zip)) return 1;
    char p[1024];
    MKDIR(out);
    snprintf(p, sizeof p, "%s/hdtex_report.txt", out);
    FILE *rep = fopen(p, "w");
    if (!rep) { fprintf(stderr, "hdtexconv: cannot write into %s\n", out); return 1; }
    Tex *tx = calloc((size_t)nz + 1, sizeof *tx); int nt = 0;
    int n_png = 0, n_skip = 0, n_dds = 0, n_other_game = 0, n_mipfiles = 0;
    DName *names = calloc((size_t)nz + 1, sizeof *names); int *kind = calloc((size_t)nz + 1, sizeof *kind);
    char first[64] = "";
    for (int i = 0; i < nz; i++) {
        const char *nm = zents[i].name;
        const char *sl = strchr(nm, '/');
        if (sl && !first[0]) { size_t k = (size_t)(sl - nm) < sizeof first - 1 ? (size_t)(sl - nm) : sizeof first - 1; memcpy(first, nm, k); first[k] = 0; }
        if (gameid[0] && sl && strncmp(nm, gameid, strlen(gameid)) && strstr(nm, gameid) == 0) n_other_game++;
        int k = parse_name(nm, &names[i]); kind[i] = k;
        const char *lower = nm + strlen(nm) - 4;
        if (k == 0) { if (strlen(nm) > 4 && (!strcmp(lower, ".png") || !strcmp(lower, ".PNG") || !strcmp(lower, ".dds"))) { n_skip++; fprintf(rep, "skipped (Dolphin ignores this name too): %s\n", nm); } continue; }
        if (k == 2) n_dds++; else n_png++;
        if (names[i].mip) { n_mipfiles++; continue; }
        tx[nt].d = names[i]; tx[nt].ent = i; tx[nt].dds = k == 2; for (int m = 0; m < 16; m++) tx[nt].mips[m] = -1; tx[nt].mips[0] = i; nt++;
    }
    if (gameid[0] && first[0] && strcmp(first, gameid)) {
        fprintf(rep, "WARNING: the pack's top folder is %s, the game is %s\n", first, gameid);
        if (!quiet) printf("WARNING: this pack is for %s, the game is %s - converting anyway (textures that do not match are simply unused)\n", first, gameid);
    }
    qsort(tx, (size_t)nt, sizeof *tx, cmp_base);
    for (int i = 0; i < nz; i++) if (kind[i] == 1 && names[i].mip) {
        Tex key; key.d = names[i]; Tex *t = bsearch(&key, tx, (size_t)nt, sizeof *tx, cmp_base);
        if (t && names[i].mip < 16) t->mips[names[i].mip] = i;
    }
    snprintf(p, sizeof p, "%s/hdtex.bin", out);
    FILE *bin = fopen(p, "wb");
    snprintf(p, sizeof p, "%s/hdtex.idx", out);
    FILE *idx = fopen(p, "wb");
    if (!bin || !idx) { fprintf(stderr, "hdtexconv: cannot write hdtex.bin / hdtex.idx in %s\n", out); return 1; }
    fwrite("SHDTEX1\0", 1, 8, bin);
    u64 off = 8, total_vram = 0, total_rgba = 0;
    Rec *recs = calloc((size_t)nt + 1, sizeof *recs); int nr = 0, n_bad = 0, n_own_mips = 0;
    int n_dds_used = 0;
    for (int t = 0; t < nt; t++) {
        if (!quiet && (t % 250 == 0 || t == nt - 1)) { printf("[hdtex] %d/%d textures\n", t + 1, nt); fflush(stdout); }
        int len; u8 *png = zip_read(&zents[tx[t].ent], &len);
        int w = 0, h = 0, ch; u8 *px = 0;
        if (tx[t].dds && png) {
            Dds dd;
            if (!dds_parse(png, (size_t)len, &dd)) { n_bad++; fprintf(rep, "skipped (DDS: %s): %s\n", dd.why, zents[tx[t].ent].name); free(png); continue; }
            if (dd.codec > 0) {
                u64 start = off;
                fwrite(dd.data, 1, dd.len, bin); off += dd.len; total_vram += dd.len; total_rgba += (u64)dd.w * dd.h * 4;
                Rec *r = &recs[nr++];
                r->tex = tx[t].d.tex; r->tlut = tx[t].d.tlut_kind == 2 ? ~0ull : tx[t].d.tlut_kind == 1 ? tx[t].d.tlut : 0;
                r->ow = (u16)tx[t].d.w; r->oh = (u16)tx[t].d.h; r->fmt = (u8)tx[t].d.fmt; r->codec = (u8)dd.codec; r->levels = (u8)dd.levels;
                r->flags = tx[t].d.has_m ? 1 : 0; r->hw = (u32)dd.w; r->hh = (u32)dd.h; r->off = start; r->len = off - start;
                n_dds_used++; free(png);
                if (!quiet && (t % 100 == 0 || t == nt - 1)) { printf("  %d / %d textures converted\n", t + 1, nt); fflush(stdout); }
                continue;
            }
            px = dds_rgba(png, &dd); w = dd.w; h = dd.h;
        } else px = png ? stbi_load_from_memory(png, len, &w, &h, &ch, 4) : 0;
        free(png);
        if (!px) { n_bad++; fprintf(rep, "skipped (cannot read the PNG): %s\n", zents[tx[t].ent].name); continue; }
        Img lv[16]; int nl = 1; lv[0] = (Img){w, h, px};
        int own = 1, used_own = 0;
        while (g_max_scale > 0 && lv[0].w > g_max_scale * (int)tx[t].d.w && lv[0].w > 1 && lv[0].h > 1) {
            Img hf = half(&lv[0]); free(lv[0].px); lv[0] = hf; own = 0;
        }
        for (int m = 1; m < 16 && (lv[nl - 1].w > 1 || lv[nl - 1].h > 1); m++) {
            int ew = lv[nl - 1].w > 1 ? lv[nl - 1].w / 2 : 1, eh = lv[nl - 1].h > 1 ? lv[nl - 1].h / 2 : 1;
            Img im = {0, 0, 0};
            if (own && tx[t].mips[m] >= 0) {
                int l2; u8 *p2 = zip_read(&zents[tx[t].mips[m]], &l2); int w2, h2, c2;
                u8 *x2 = p2 ? stbi_load_from_memory(p2, l2, &w2, &h2, &c2, 4) : 0; free(p2);
                if (x2 && w2 == ew && h2 == eh) { im = (Img){w2, h2, x2}; used_own++; } else { if (x2) stbi_image_free(x2); own = 0; }
            } else own = 0;
            if (!im.px) im = half(&lv[nl - 1]);
            lv[nl++] = im;
        }
        if (used_own) n_own_mips++;
        int codec = g_bc7 ? 7 : opaque(&lv[0]) ? 1 : 3;
        u64 start = off;
        for (int l = 0; l < nl; l++) {
            size_t sz = dxt_size(lv[l].w, lv[l].h, codec); u8 *buf = malloc(sz);
            dxt_encode(&lv[l], codec, buf); fwrite(buf, 1, sz, bin); off += sz; total_vram += sz; free(buf);
            total_rgba += (u64)lv[l].w * lv[l].h * 4;
            if (l == 0) stbi_image_free(lv[l].px); else free(lv[l].px);
        }
        Rec *r = &recs[nr++];
        r->tex = tx[t].d.tex; r->tlut = tx[t].d.tlut_kind == 2 ? ~0ull : tx[t].d.tlut_kind == 1 ? tx[t].d.tlut : 0;
        r->ow = (u16)tx[t].d.w; r->oh = (u16)tx[t].d.h; r->fmt = (u8)tx[t].d.fmt; r->codec = (u8)codec; r->levels = (u8)nl;
        r->flags = tx[t].d.has_m ? 1 : 0; r->hw = (u32)lv[0].w; r->hh = (u32)lv[0].h; r->off = start; r->len = off - start;
        if (!quiet && (t % 100 == 0 || t == nt - 1)) { printf("  %d / %d textures converted\n", t + 1, nt); fflush(stdout); }
    }
    fwrite("SHDIDX1\0", 1, 8, idx); u32 c = (u32)nr; fwrite(&c, 4, 1, idx); fwrite(recs, sizeof *recs, (size_t)nr, idx);
    fclose(bin); fclose(idx);
    fprintf(rep, "pack: %s\ngame: %s (pack folder %s)\ntextures: %d converted (%d use the pack's own mip levels, missing "
            "levels are made here), %d unreadable, %d names skipped, %d DDS files (%d copied as GPU blocks), %d mip files used\n"
            "video memory if every texture were loaded: %.0f MB compressed (%.0f MB as plain RGBA)\n",
            zip, gameid, first, nr, n_own_mips, n_bad, n_skip, n_dds, n_dds_used, n_mipfiles, total_vram / 1048576.0, total_rgba / 1048576.0);
    fclose(rep);
    printf("hdtexconv: %d HD textures converted (%d names skipped, %d from DDS, %d unreadable); %.0f MB on disk / in "
           "video memory at most (plain RGBA would be %.0f MB). Report: %s/hdtex_report.txt\n",
           nr, n_skip, n_dds_used, n_bad, total_vram / 1048576.0, total_rgba / 1048576.0, out);
    (void)n_other_game;
    return nr ? 0 : 1;
}










#define STB_IMAGE_WRITE_IMPLEMENTATION
#define STBI_WRITE_NO_STDIO
#include "third_party/stb_image_write.h"

#define XP1 0x9E3779B185EBCA87ull
#define XP2 0xC2B2AE3D27D4EB4Full
#define XP3 0x165667B19E3779F9ull
#define XP4 0x85EBCA77C2B2AE63ull
#define XP5 0x27D4EB2F165667C5ull
static u64 xrotl(u64 x, int r) { return (x << r) | (x >> (64 - r)); }
static u64 xrnd(u64 acc, u64 in) { acc += in * XP2; acc = xrotl(acc, 31); return acc * XP1; }
static u64 xmrg(u64 acc, u64 v) { acc ^= xrnd(0, v); return acc * XP1 + XP4; }
static u64 xxh64(const u8 *p, size_t n) {
    const u8 *e = p + n; u64 h;
    if (n >= 32) {
        u64 v1 = XP1 + XP2, v2 = XP2, v3 = 0, v4 = 0 - XP1; const u8 *lim = e - 32;
        do { v1 = xrnd(v1, rd64(p)); v2 = xrnd(v2, rd64(p + 8)); v3 = xrnd(v3, rd64(p + 16)); v4 = xrnd(v4, rd64(p + 24)); p += 32; } while (p <= lim);
        h = xrotl(v1, 1) + xrotl(v2, 7) + xrotl(v3, 12) + xrotl(v4, 18);
        h = xmrg(h, v1); h = xmrg(h, v2); h = xmrg(h, v3); h = xmrg(h, v4);
    } else h = XP5;
    h += (u64)n;
    while (p + 8 <= e) { h ^= xrnd(0, rd64(p)); h = xrotl(h, 27) * XP1 + XP4; p += 8; }
    if (p + 4 <= e) { h ^= (u64)rd32(p) * XP1; h = xrotl(h, 23) * XP2 + XP3; p += 4; }
    while (p < e) { h ^= (*p++) * XP5; h = xrotl(h, 11) * XP1; }
    h ^= h >> 33; h *= XP2; h ^= h >> 29; h *= XP3; h ^= h >> 32;
    return h;
}


static int gx_block(int fmt, int *bw, int *bh) {
    switch (fmt) {
    case 0: case 8: case 14: *bw = 8; *bh = 8; return 4;
    case 1: case 2: case 9: *bw = 8; *bh = 4; return 8;
    case 3: case 4: case 5: case 10: *bw = 4; *bh = 4; return 16;
    case 6: *bw = 4; *bh = 4; return 32;
    default: return 0;
    }
}
static size_t gx_bytes(int w, int h, int fmt) {
    int bw, bh, b = gx_block(fmt, &bw, &bh);
    return b ? (size_t)((w + bw - 1) / bw) * ((h + bh - 1) / bh) * (bw * bh * b / 8) : 0;
}
static u32 be16(const u8 *p) { return (u32)p[0] << 8 | p[1]; }
static u32 be32(const u8 *p) { return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3]; }
static void gx565(u32 v, u8 *o) { o[0] = ((v >> 11) & 31) * 255 / 31; o[1] = ((v >> 5) & 63) * 255 / 63; o[2] = (v & 31) * 255 / 31; o[3] = 255; }
static void gx5a3(u32 v, u8 *o) {
    if (v & 0x8000) { o[0] = ((v >> 10) & 31) * 255 / 31; o[1] = ((v >> 5) & 31) * 255 / 31; o[2] = (v & 31) * 255 / 31; o[3] = 255; }
    else { o[0] = ((v >> 8) & 15) * 17; o[1] = ((v >> 4) & 15) * 17; o[2] = (v & 15) * 17; o[3] = ((v >> 12) & 7) * 255 / 7; }
}
static void gxpal(const u8 *pal, int npal, int tfmt, u32 idx, u8 *o) {
    u32 v = (int)idx < npal ? be16(pal + 2 * idx) : 0;
    if (tfmt == 0) { o[0] = o[1] = o[2] = v & 0xFF; o[3] = v >> 8; }
    else if (tfmt == 1) gx565(v, o);
    else gx5a3(v, o);
}

static u8 *gx_decode(const u8 *p, int w, int h, int fmt, const u8 *pal, int npal, int tfmt) {
    int bw, bh, bits = gx_block(fmt, &bw, &bh);
    if (!bits) return 0;
    u8 *out = calloc((size_t)w * h, 4);
    int bxn = (w + bw - 1) / bw, byn = (h + bh - 1) / bh, bb = bw * bh * bits / 8;
    for (int by = 0; by < byn; by++) for (int bx = 0; bx < bxn; bx++, p += bb) {
        if (fmt == 14) {
            for (int sub = 0; sub < 4; sub++) {
                const u8 *s = p + 8 * sub; u32 c0 = be16(s), c1 = be16(s + 2); u8 pl[4][4];
                gx565(c0, pl[0]); gx565(c1, pl[1]);
                for (int k = 0; k < 3; k++) {
                    if (c0 > c1) { pl[2][k] = (2 * pl[0][k] + pl[1][k]) / 3; pl[3][k] = (pl[0][k] + 2 * pl[1][k]) / 3; }
                    else { pl[2][k] = pl[3][k] = (pl[0][k] + pl[1][k]) / 2; }
                }
                pl[2][3] = 255; pl[3][3] = c0 > c1 ? 255 : 0;
                for (int y = 0; y < 4; y++) for (int x = 0; x < 4; x++) {
                    int px = bx * 8 + (sub & 1) * 4 + x, py = by * 8 + (sub >> 1) * 4 + y;
                    if (px < w && py < h) memcpy(out + 4 * ((size_t)py * w + px), pl[(s[4 + y] >> (6 - 2 * x)) & 3], 4);
                }
            }
            continue;
        }
        for (int i = 0; i < bw * bh; i++) {
            int px = bx * bw + i % bw, py = by * bh + i / bw; u8 o[4] = {0, 0, 0, 255}; u32 v;
            switch (fmt) {
            case 0: v = p[i / 2]; v = (i & 1) ? (v & 15) : (v >> 4); o[0] = o[1] = o[2] = o[3] = (u8)(v * 17); break;
            case 1: o[0] = o[1] = o[2] = o[3] = p[i]; break;
            case 2: v = p[i]; o[0] = o[1] = o[2] = (u8)((v & 15) * 17); o[3] = (u8)((v >> 4) * 17); break;
            case 3: o[3] = p[2 * i]; o[0] = o[1] = o[2] = p[2 * i + 1]; break;
            case 4: gx565(be16(p + 2 * i), o); break;
            case 5: gx5a3(be16(p + 2 * i), o); break;
            case 6: o[3] = p[2 * i]; o[0] = p[2 * i + 1]; o[1] = p[32 + 2 * i]; o[2] = p[32 + 2 * i + 1]; break;
            case 8: v = p[i / 2]; v = (i & 1) ? (v & 15) : (v >> 4); gxpal(pal, npal, tfmt, v, o); break;
            case 9: gxpal(pal, npal, tfmt, p[i], o); break;
            case 10: gxpal(pal, npal, tfmt, be16(p + 2 * i) & 0x3FFF, o); break;
            }
            if (px < w && py < h) memcpy(out + 4 * ((size_t)py * w + px), o, 4);
        }
    }
    return out;
}

static u64 gx_tlut_hash(const u8 *t, size_t n, int fmt, const u8 *pal, int npal) {
    int lo = 0x7FFF, hi = 0;
    if (fmt == 8) for (size_t i = 0; i < n; i++) { int x = t[i] >> 4, y = t[i] & 15; if (x < lo) lo = x; if (x > hi) hi = x; if (y < lo) lo = y; if (y > hi) hi = y; }
    else if (fmt == 9) for (size_t i = 0; i < n; i++) { if (t[i] < lo) lo = t[i]; if (t[i] > hi) hi = t[i]; }
    else for (size_t i = 0; i + 1 < n; i += 2) { int x = (int)(be16(t + i) & 0x3FFF); if (x < lo) lo = x; if (x > hi) hi = x; }
    if (lo > hi) lo = hi = 0;
    if (hi >= npal) hi = npal - 1;
    return hi >= lo ? xxh64(pal + 2 * lo, (size_t)(hi - lo + 1) * 2) : 0;
}
static void gx_name(char *o, size_t on, int w, int h, int fmt, const u8 *tex, const u8 *pal, int npal) {
    size_t n = gx_bytes(w, h, fmt);
    if (fmt == 8 || fmt == 9 || fmt == 10)
        snprintf(o, on, "tex1_%dx%d_%016llx_%016llx_%d.png", w, h, (unsigned long long)xxh64(tex, n),
                 (unsigned long long)gx_tlut_hash(tex, n, fmt, pal, npal), fmt);
    else snprintf(o, on, "tex1_%dx%d_%016llx_%d.png", w, h, (unsigned long long)xxh64(tex, n), fmt);
}

static void bleed(u8 *px, int w, int h) {
    size_t n = (size_t)w * h, known = 0;
    for (size_t i = 0; i < n; i++) known += px[4 * i + 3] > 0;
    if (known == 0 || known == n) return;
    u8 *f = malloc(n), *nf = malloc(n); u8 *cur = malloc(n * 4);
    for (size_t i = 0; i < n; i++) f[i] = px[4 * i + 3] > 0;
    for (int pass = 0; pass < 64 && known < n; pass++) {
        memcpy(cur, px, n * 4); memcpy(nf, f, n);
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
            size_t i = (size_t)y * w + x; if (f[i]) continue;
            int acc[3] = {0, 0, 0}, c = 0;
            for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++) {
                int yy = y + dy, xx = x + dx; if ((!dx && !dy) || yy < 0 || yy >= h || xx < 0 || xx >= w) continue;
                size_t j = (size_t)yy * w + xx; if (!f[j]) continue;
                acc[0] += cur[4 * j]; acc[1] += cur[4 * j + 1]; acc[2] += cur[4 * j + 2]; c++;
            }
            if (c) { for (int k = 0; k < 3; k++) px[4 * i + k] = (u8)(acc[k] / c); nf[i] = 1; known++; }
        }
        memcpy(f, nf, n);
    }
    free(f); free(nf); free(cur);
}

static void png_put(void *ctx, void *data, int size) { fwrite(data, 1, (size_t)size, (FILE *)ctx); }
static int png_save(const char *path, const u8 *rgba, int w, int h, int comp) {
    FILE *f = fopen(path, "wb"); if (!f) return 0;
    int ok = stbi_write_png_to_func(png_put, f, w, h, comp, rgba, w * comp);
    return (fclose(f) == 0) & ok;
}
static u8 *file_read(const char *path, size_t *n) {
    FILE *f = fopen(path, "rb"); if (!f) return 0;
    FSEEK(f, 0, SEEK_END); long long sz = FTELL(f); FSEEK(f, 0, SEEK_SET);
    if (sz < 0 || sz > (1ll << 31)) { fclose(f); return 0; }
    u8 *b = malloc((size_t)sz + 1); *n = fread(b, 1, (size_t)sz, f); fclose(f);
    return b;
}
static u8 *png_load(const char *path, int *w, int *h) {
    size_t n; u8 *b = file_read(path, &n); if (!b) return 0;
    int c; u8 *px = stbi_load_from_memory(b, (int)n, w, h, &c, 4); free(b); return px;
}




static int shpg_fmt(int t) {
    switch (t) { case 30: return 14; case 25: return 9; case 22: return 6; case 21: return 5; case 24: return 8;
                 case 26: return 4; case 28: return 1; case 27: return 3; default: return -1; }
}
typedef struct { u64 *k; size_t cap, n; } KSet;
static int kset_add(KSet *s, u64 k) {
    if (!k) k = 1;
    if (s->n * 2 >= s->cap) {
        size_t nc = s->cap ? s->cap * 2 : 8192; u64 *nk = calloc(nc, 8);
        for (size_t i = 0; i < s->cap; i++) if (s->k[i]) { size_t j = s->k[i] & (nc - 1); while (nk[j]) j = (j + 1) & (nc - 1); nk[j] = s->k[i]; }
        free(s->k); s->k = nk; s->cap = nc;
    }
    size_t j = k & (s->cap - 1);
    while (s->k[j]) { if (s->k[j] == k) return 0; j = (j + 1) & (s->cap - 1); }
    s->k[j] = k; s->n++; return 1;
}
static int shpg_extract(const char *src, const char *out) {
    nz = 0; dir_walk(src, "", 0);
    if (!nz) { fprintf(stderr, "hdtexconv: no files in %s\n", src); return 1; }
    MKDIR(out);
    KSet seen = {0}; int files = 0, entries = 0, bad = 0, written = 0, failed = 0;
    for (int fi = 0; fi < nz; fi++) {
        size_t n; u8 *d = file_read(zents[fi].path, &n);
        if (!d) continue;
        int infile = 0;
        for (size_t i = 0; i + 16 <= n; i++) {
            if (memcmp(d + i, "SHPG", 4)) continue;
            u32 cnt = be32(d + i + 8);
            if (cnt == 0 || cnt >= 4096 || i + 16 + 8ull * cnt > n) { bad++; continue; }
            infile = 1;
            for (u32 k = 0; k < cnt; k++) {
                size_t e = i + be32(d + i + 16 + 8 * k + 4);
                if (e + 16 > n) { bad++; continue; }
                int fmt = shpg_fmt(d[e]); if (fmt < 0) continue;
                int w = (int)be16(d + e + 4), h = (int)be16(d + e + 6);
                if (w <= 0 || h <= 0 || w > 1024 || h > 1024) continue;
                size_t tb = gx_bytes(w, h, fmt);
                if (e + 16 + tb > n) { bad++; continue; }
                const u8 *pal = 0; int npal = 0, tf = 2;
                if (fmt == 8 || fmt == 9) {
                    size_t a = e + ((size_t)d[e + 1] << 16 | (size_t)d[e + 2] << 8 | d[e + 3]);
                    if (a == e || a + 16 > n) { bad++; continue; }
                    tf = d[a] == 48 ? 0 : d[a] == 49 ? 1 : 2; npal = (int)be16(d + a + 4);
                    if (a + 16 + 2ull * npal > n || npal <= 0) { bad++; continue; }
                    pal = d + a + 16;
                }
                entries++;
                char name[128], path[1200]; gx_name(name, sizeof name, w, h, fmt, d + e + 16, pal, npal);
                if (!kset_add(&seen, xxh64((const u8 *)name, strlen(name)))) continue;
                u8 *px = gx_decode(d + e + 16, w, h, fmt, pal, npal, tf);
                if (!px) continue;
                bleed(px, w, h);
                snprintf(path, sizeof path, "%s/%s", out, name);
                if (png_save(path, px, w, h, 4)) written++; else failed++;
                free(px);
                if (written % 200 == 0 && written) printf("[shpg] %d textures\n", written), fflush(stdout);
            }
            i += 3;
        }
        files += infile; free(d);
    }
    printf("[shpg] %d different textures from %d entries in %d files (%d unreadable blocks, %d not written) -> %s\n",
           written, entries, files, bad, failed, out);
    free(seen.k);
    return written ? 0 : 1;
}








static int retro_fmt(u32 f) {
    static const int m[11] = {0, 1, 2, 3, 8, 9, 10, 4, 5, 6, 14};
    return f < 11 ? m[f] : -1;
}

static int retro_txtr(const u8 *u, size_t n, const char *out, KSet *seen, int *bad) {
    if (n < 12) { (*bad)++; return 0; }
    int fmt = retro_fmt(be32(u)), w = (int)be16(u + 4), h = (int)be16(u + 6);
    if (fmt < 0 || w <= 0 || h <= 0 || w > 1024 || h > 1024) { (*bad)++; return 0; }
    size_t o = 12; const u8 *pal = 0; int npal = 0, tf = 2;
    if (fmt == 8 || fmt == 9 || fmt == 10) {
        if (o + 8 > n) { (*bad)++; return 0; }
        u32 pf = be32(u + o); npal = (int)be16(u + o + 4) * (int)be16(u + o + 6); o += 8;
        if (pf > 2 || npal <= 0 || o + 2ull * npal > n) { (*bad)++; return 0; }
        tf = (int)pf; pal = u + o; o += 2ull * npal;
    }
    size_t tb = gx_bytes(w, h, fmt);
    if (o + tb > n) { (*bad)++; return 0; }
    char name[128], path[1200]; gx_name(name, sizeof name, w, h, fmt, u + o, pal, npal);
    if (!kset_add(seen, xxh64((const u8 *)name, strlen(name)))) return 0;
    u8 *px = gx_decode(u + o, w, h, fmt, pal, npal, tf);
    if (!px) { (*bad)++; return 0; }
    bleed(px, w, h);
    snprintf(path, sizeof path, "%s/%s", out, name);
    int ok = png_save(path, px, w, h, 4);
    free(px);
    return ok;
}





static long lzo1x_dec(const u8 *src, size_t n, u8 *out, size_t cap, size_t at) {
    size_t ip = 0, op = at; int state = 0;
#define LZ_NEED(k) do { if (ip + (k) > n) return -1; } while (0)
#define LZ_RUN(base, var) do { size_t z_ = 0; LZ_NEED(1); while (src[ip] == 0) { z_++; ip++; LZ_NEED(1); } var = (base) + z_ * 255 + src[ip++]; } while (0)
    if (n == 0) return 0;
    if (src[0] >= 18) {
        size_t L = src[0] - 17; ip = 1; LZ_NEED(L); if (op + L > cap) return -1;
        memcpy(out + op, src + ip, L); ip += L; op += L; state = L >= 4 ? 4 : (int)L;
    }
    while (ip < n) {
        u32 t = src[ip++]; size_t L, dist; int S;
        if (t < 16) {
            if (state == 0) {
                if (t) L = 3 + t; else { LZ_RUN(15, L); L += 3; }
                LZ_NEED(L); if (op + L > cap) return -1;
                memcpy(out + op, src + ip, L); ip += L; op += L; state = 4; continue;
            }
            LZ_NEED(1); S = t & 3; size_t D = (t >> 2) & 3, H = src[ip++];
            if (state < 4) { L = 2; dist = (H << 2) + D + 1; } else { L = 3; dist = (H << 2) + D + 2049; }
        } else if (t < 32) {
            if (t & 7) L = 2 + (t & 7); else { LZ_RUN(7, L); L += 2; }
            LZ_NEED(2); size_t le = src[ip] | (src[ip + 1] << 8); ip += 2;
            dist = 16384 + ((t & 8) << 11) + (le >> 2); S = (int)(le & 3);
            if (dist == 16384) break;
        } else if (t < 64) {
            if (t & 31) L = 2 + (t & 31); else { LZ_RUN(31, L); L += 2; }
            LZ_NEED(2); size_t le = src[ip] | (src[ip + 1] << 8); ip += 2;
            dist = (le >> 2) + 1; S = (int)(le & 3);
        } else {
            LZ_NEED(1); L = (t < 128 ? 3 + ((t >> 5) & 1) : 5 + ((t >> 5) & 3));
            dist = ((size_t)src[ip++] << 3) + ((t >> 2) & 7) + 1; S = t & 3;
        }
        if (dist > op || op + L > cap) return -1;
        for (size_t k = 0; k < L; k++) out[op + k] = out[op - dist + k];
        op += L;
        if (S) { LZ_NEED((size_t)S); if (op + S > cap) return -1; memcpy(out + op, src + ip, S); ip += S; op += S; }
        state = S;
    }
#undef LZ_NEED
#undef LZ_RUN
    return (long)(op - at);
}

static u8 *retro_lzo(const u8 *b, u32 sz, int *ul) {
    if (sz < 6) return 0;
    u32 want = be32(b); if (want == 0 || want > (64u << 20)) return 0;
    u8 *u = (u8 *)malloc(want + 64); if (!u) return 0;
    size_t o = 4, have = 0;
    while (have < want && o + 2 <= sz) {
        int s = (int16_t)be16(b + o); o += 2;
        if (s < 0) { s = -s; if (o + s > sz || have + s > want + 64) { free(u); return 0; } memcpy(u + have, b + o, s); have += s; o += s; }
        else { if (o + s > sz) { free(u); return 0; } long w = lzo1x_dec(b + o, (size_t)s, u, want + 64, have); if (w < 0) { free(u); return 0; } have += (size_t)w; o += s; }
    }
    if (have < want) { free(u); return 0; }
    *ul = (int)want; return u;
}
static int retro_extract(const char *src, const char *out) {
    nz = 0; dir_walk(src, "", 0);
    if (!nz) { fprintf(stderr, "hdtexconv: no files in %s\n", src); return 1; }
    MKDIR(out);
    KSet seen = {0}; int paks = 0, txtr = 0, bad = 0, written = 0;
    for (int fi = 0; fi < nz; fi++) {
        size_t n; u8 *d = file_read(zents[fi].path, &n);
        if (!d) continue;
        if (n < 16 || be16(d) != 3 || be16(d + 2) != 5 || be32(d + 4) != 0) { free(d); continue; }
        size_t o = 8; u32 nn = be32(d + o); o += 4;
        int okp = nn < 100000;
        for (u32 i = 0; okp && i < nn; i++) { if (o + 12 > n) { okp = 0; break; } o += 12 + be32(d + o + 8); }
        if (!okp || o + 4 > n) { free(d); continue; }
        u32 cnt = be32(d + o); o += 4;
        if (cnt > 200000 || o + 20ull * cnt > n) { free(d); continue; }
        paks++;
        for (u32 i = 0; i < cnt; i++, o += 20) {
            if (memcmp(d + o + 4, "TXTR", 4)) continue;
            u32 comp = be32(d + o), sz = be32(d + o + 12), off = be32(d + o + 16);
            if ((size_t)off + sz > n || sz < 4) { bad++; continue; }
            txtr++;
            if (comp) {
                int ul = 0; u32 want = be32(d + off);
                u8 *u = (u8 *)stbi_zlib_decode_malloc((const char *)d + off + 4, (int)sz - 4, &ul);
                if (!u || (u32)ul != want) {
                    free(u); u = retro_lzo(d + off, sz, &ul);
                    if (!u || (u32)ul != want) { bad++; free(u); continue; }
                }
                written += retro_txtr(u, (size_t)ul, out, &seen, &bad);
                free(u);
            } else written += retro_txtr(d + off, sz, out, &seen, &bad);
            if (written && written % 500 == 0) printf("[retro] %d textures\n", written), fflush(stdout);
        }
        free(d);
    }
    printf("[retro] %d different textures from %d TXTR resources in %d PAK archives (%d unreadable) -> %s\n", written, txtr, paks, bad, out);
    free(seen.k);
    return written ? 0 : 1;
}






typedef struct { char name[160]; int ok; const char *why; double psnr, shift, edge, alpha, sharp; int w, h, W, H;
                 int text, comps_o, comps_h, holes_o, holes_h; double shape, grain; } JRes;
static double lum(const u8 *p) { return (0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2]) * p[3] / 255.0; }
static double sobel(const u8 *px, int w, int h, int x, int y) {
#define L(xx, yy) lum(px + 4 * ((size_t)((yy) < 0 ? 0 : (yy) >= h ? h - 1 : (yy)) * w + ((xx) < 0 ? 0 : (xx) >= w ? w - 1 : (xx))))
    double gx = L(x + 1, y - 1) + 2 * L(x + 1, y) + L(x + 1, y + 1) - L(x - 1, y - 1) - 2 * L(x - 1, y) - L(x - 1, y + 1);
    double gy = L(x - 1, y + 1) + 2 * L(x, y + 1) + L(x + 1, y + 1) - L(x - 1, y - 1) - 2 * L(x, y - 1) - L(x + 1, y - 1);
#undef L
    return sqrt(gx * gx + gy * gy);
}

















static int art_like(const u8 *o, int w, int h) {
    if (w < 256 || h < 256 || (w < 512 && h < 512) || w > 2.5 * h || h > 2.5 * w) return 0;
    long op = 0, mag = 0, dark = 0; double mean = 0, var = 0; long n = (long)w * h;
    for (long i = 0; i < n; i++) { const u8 *q = o + 4 * i; if (q[3] > 200) op++; mean += q[0] + q[1] + q[2];
        if (q[0] > 230 && q[1] < 30 && q[2] > 230) mag++;
        if (q[0] + q[1] + q[2] < 24) dark++; }
    if (op < 0.9 * n || mag > n / 200 || dark > n * 0.97) return 0;
    mean /= n;
    for (long i = 0; i < n; i += 7) { double d = o[4 * i] + o[4 * i + 1] + o[4 * i + 2] - mean; var += d * d; }
    if (var / (n / 7.0) < 400) return 0;
    double inner = 0, wrap = 0; long ni = 0, nw = 0;
#define PX(x, y) (o + 4 * ((long)(y) * w + (x)))
#define DIF(a, b) (abs((a)[0] - (b)[0]) + abs((a)[1] - (b)[1]) + abs((a)[2] - (b)[2]))
    for (int y = 0; y < h; y += 2) { wrap += DIF(PX(0, y), PX(w - 1, y)); nw++;
        for (int x = 1; x < w; x += 37) { inner += DIF(PX(x - 1, y), PX(x, y)); ni++; } }
    for (int x = 0; x < w; x += 2) { wrap += DIF(PX(x, 0), PX(x, h - 1)); nw++;
        for (int y = 1; y < h; y += 37) { inner += DIF(PX(x, y - 1), PX(x, y)); ni++; } }
#undef PX
#undef DIF
    inner /= ni ? ni : 1; wrap /= nw ? nw : 1;
    if (wrap >= 2.5 * (inner + 1.0)) return 1;

    double em = 0, ev = 0; long ne = 0;
    for (int x = 0; x < w; x += 3) { const u8 *a = o + 4 * x, *b = o + 4 * ((long)(h - 1) * w + x);
        em += a[0] + a[1] + a[2] + b[0] + b[1] + b[2]; ne += 2; }
    for (int y = 0; y < h; y += 3) { const u8 *a = o + 4 * ((long)y * w), *b = o + 4 * ((long)y * w + w - 1);
        em += a[0] + a[1] + a[2] + b[0] + b[1] + b[2]; ne += 2; }
    em /= ne;
    for (int x = 0; x < w; x += 3) { const u8 *a = o + 4 * x, *b = o + 4 * ((long)(h - 1) * w + x);
        double d1 = a[0] + a[1] + a[2] - em, d2 = b[0] + b[1] + b[2] - em; ev += d1 * d1 + d2 * d2; }
    for (int y = 0; y < h; y += 3) { const u8 *a = o + 4 * ((long)y * w), *b = o + 4 * ((long)y * w + w - 1);
        double d1 = a[0] + a[1] + a[2] - em, d2 = b[0] + b[1] + b[2] - em; ev += d1 * d1 + d2 * d2; }
    ev /= ne;
    return ev < 60 && var / (n / 7.0) > 2000;
}

static int noise_like(const u8 *o, int w, int h) {
    if ((long)w * h < 256 || w < 8 || h < 8) return 0;
    double c[2] = {0, 0};
    for (int dir = 0; dir < 2; dir++) {
        double sa = 0, sb = 0, saa = 0, sbb = 0, sab = 0; long n = 0;
        for (int y = 0; y + (dir == 1) < h; y++)
            for (int x = 0; x + (dir == 0) < w; x++) {
                const u8 *p = o + 4 * ((size_t)y * w + x), *q = dir == 0 ? p + 4 : p + 4 * (size_t)w;
                if (p[3] < 16 || q[3] < 16) continue;
                double a = 0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2], b = 0.299 * q[0] + 0.587 * q[1] + 0.114 * q[2];
                sa += a; sb += b; saa += a * a; sbb += b * b; sab += a * b; n++;
            }
        if (n < 128) return 0;
        double va = saa / n - (sa / n) * (sa / n), vb = sbb / n - (sb / n) * (sb / n);
        if (va < 4 || vb < 4) return 0;
        c[dir] = (sab / n - (sa / n) * (sb / n)) / sqrt(va * vb);
    }
    return c[0] < 0.15 && c[1] < 0.15;
}
static int text_like(const u8 *o, int w, int h) {
    size_t n = (size_t)w * h, vis = 0, flat = 0, abin = 0, apart = 0;
    static u8 seen[4096];
    memset(seen, 0, sizeof seen);
    int ncol = 0;
    for (size_t i = 0; i < n; i++) {
        const u8 *p = o + 4 * i;
        abin += p[3] == 0 || p[3] == 255; apart += p[3] < 255;
        if (!p[3]) continue;
        vis++;
        int q = (p[0] >> 4) << 8 | (p[1] >> 4) << 4 | (p[2] >> 4);
        if (!seen[q]) { seen[q] = 1; ncol++; }
    }
    if (!vis) return 0;
    for (int y = 1; y < h - 1; y++) for (int x = 1; x < w - 1; x++) {
        const u8 *c = o + 4 * ((size_t)y * w + x); int same = 1;
        for (int dy = -1; dy <= 1 && same; dy++) for (int dx = -1; dx <= 1; dx++)
            if (memcmp(c, o + 4 * ((size_t)(y + dy) * w + x + dx), 4)) { same = 0; break; }
        flat += same;
    }
    double ff = (double)flat / (double)((w > 2 && h > 2) ? (size_t)(w - 2) * (h - 2) : 1);
    if (ncol <= 48 && ff > 0.35) return 1;
    if (apart && abin * 100 >= n * 95 && ncol <= 96 && ff > 0.2) return 1;
    return 0;
}
static int otsu(const u8 *o, size_t n) {
    double hist[256] = {0}, tot = 0, sum = 0;
    for (size_t i = 0; i < n; i++) { if (!o[4 * i + 3]) continue; int l = (int)(0.299 * o[4 * i] + 0.587 * o[4 * i + 1] + 0.114 * o[4 * i + 2]); hist[l]++; tot++; sum += l; }
    double wb = 0, sb = 0, best = -1; int t = 128;
    for (int k = 0; k < 256; k++) {
        wb += hist[k]; if (!wb) continue;
        double wf = tot - wb; if (!wf) break;
        sb += k * hist[k];
        double mb = sb / wb, mf = (sum - sb) / wf, v = wb * wf * (mb - mf) * (mb - mf);
        if (v > best) { best = v; t = k; }
    }
    return t;
}
static void ink_mask(const u8 *o, int w, int h, int use_alpha, int thr, u8 *m) {
    for (size_t i = 0; i < (size_t)w * h; i++) {
        const u8 *p = o + 4 * i;
        m[i] = use_alpha ? p[3] >= 128 : (p[3] >= 128 && (0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2]) > thr);
    }
}
static int count_shapes(const u8 *m, int w, int h, int val, int holes_only) {

    size_t n = (size_t)w * h; int *st = malloc(n * sizeof *st); u8 *v = calloc(n, 1); int c = 0;
    for (size_t s0 = 0; s0 < n; s0++) {
        if (v[s0] || m[s0] != val) continue;
        int sp = 0, size = 0, border = 0; st[sp++] = (int)s0; v[s0] = 1;
        while (sp) {
            int i = st[--sp], x = i % w, y = i / w; size++;
            if (x == 0 || y == 0 || x == w - 1 || y == h - 1) border = 1;
            int nb[4] = {x > 0 ? i - 1 : -1, x < w - 1 ? i + 1 : -1, y > 0 ? i - w : -1, y < h - 1 ? i + w : -1};
            for (int k = 0; k < 4; k++) if (nb[k] >= 0 && !v[nb[k]] && m[nb[k]] == val) { v[nb[k]] = 1; st[sp++] = nb[k]; }
        }
        if (size > 1 && (!holes_only || !border)) c++;
    }
    free(st); free(v);
    return c;
}

static const char *text_check(const u8 *o, const u8 *dn, int w, int h, const u8 *hd, int W, int H, JRes *r) {
    size_t n = (size_t)w * h, apart = 0;
    for (size_t i = 0; i < n; i++) apart += o[4 * i + 3] < 128;
    int use_alpha = apart > n / 50, thr = use_alpha ? 0 : otsu(o, n);
    u8 *mo = malloc(n), *mh = malloc(n);
    ink_mask(o, w, h, use_alpha, thr, mo); ink_mask(dn, w, h, use_alpha, thr, mh);
    size_t ink = 0, mis = 0;
    for (size_t i = 0; i < n; i++) { ink += mo[i]; mis += mo[i] != mh[i]; }
    if (ink * 2 > n) {
        for (size_t i = 0; i < n; i++) { mo[i] ^= 1; mh[i] ^= 1; }
        ink = n - ink;
    }
    r->shape = ink ? (double)mis / (double)ink : 0;
    r->comps_o = count_shapes(mo, w, h, 1, 0); r->comps_h = count_shapes(mh, w, h, 1, 0);
    r->holes_o = count_shapes(mo, w, h, 0, 1); r->holes_h = count_shapes(mh, w, h, 0, 1);

    int s = W / w; double gs = 0; size_t gn = 0;
    for (int y = 1; y < h - 1; y++) for (int x = 1; x < w - 1; x++) {
        const u8 *c = o + 4 * ((size_t)y * w + x); int same = 1;
        for (int dy = -1; dy <= 1 && same; dy++) for (int dx = -1; dx <= 1; dx++)
            if (memcmp(c, o + 4 * ((size_t)(y + dy) * w + x + dx), 4)) { same = 0; break; }
        if (!same || c[3] < 128) continue;
        double m = 0, m2 = 0; int k = 0;
        for (int yy = 0; yy < s; yy++) for (int xx = 0; xx < s; xx++) {
            const u8 *q = hd + 4 * ((size_t)(y * s + yy) * W + x * s + xx);
            double l = 0.299 * q[0] + 0.587 * q[1] + 0.114 * q[2]; m += l; m2 += l * l; k++;
        }
        m /= k; gs += sqrt(fmax(0, m2 / k - m * m)); gn++;
    }
    r->grain = gn ? gs / gn : 0;
    free(mo); free(mh);
    (void)H;
    int tol_c = r->comps_o >= 10 ? r->comps_o / 10 : 0, tol_h = r->holes_o >= 10 ? r->holes_o / 10 : 0;
    if (ink && (r->shape > 0.08 || mis * 50 > n)) return "text: letters changed shape";
    if (abs(r->comps_o - r->comps_h) > tol_c || abs(r->holes_o - r->holes_h) > tol_h) return "text: letters merged or split";
    if (r->grain > 6) return "text: grain on flat colours";
    if (r->sharp < 1.05) return "text: not crisper";
    return 0;
}
static int judge_one(const u8 *o, int w, int h, const u8 *hd, int W, int H, JRes *r) {
    r->w = w; r->h = h; r->W = W; r->H = H; r->why = "";
    size_t n = (size_t)w * h; int s = W / w;
    if (w <= 16 && h <= 16) { r->why = "tiny"; return 0; }
    if (s < 2 || W != s * w || H != s * h) { r->why = "wrong size"; return 0; }
    u8 *dn = malloc(n * 4);
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        u32 acc[4] = {0, 0, 0, 0};
        for (int yy = 0; yy < s; yy++) for (int xx = 0; xx < s; xx++) { const u8 *q = hd + 4 * ((size_t)(y * s + yy) * W + x * s + xx); for (int k = 0; k < 4; k++) acc[k] += q[k]; }
        for (int k = 0; k < 4; k++) dn[4 * ((size_t)y * w + x) + k] = (u8)((acc[k] + s * s / 2) / (s * s));
    }
    double vis = 0, mo[3] = {0}, md[3] = {0}, se = 0, ad = 0; size_t amis = 0, transp = 0;
    for (size_t i = 0; i < n; i++) {
        int a = o[4 * i + 3]; ad += abs(a - dn[4 * i + 3]); transp += a < 255;
        amis += (a >= 128) != (dn[4 * i + 3] >= 128);
        if (!a) continue;
        vis++;
        for (int k = 0; k < 3; k++) { double d = (double)o[4 * i + k] - dn[4 * i + k]; mo[k] += o[4 * i + k]; md[k] += dn[4 * i + k]; se += d * d; }
    }
    r->alpha = ad / n;
    if (vis < 1) { free(dn); r->why = "invisible"; return 0; }
    double lo = 0, ld = 0;
    r->shift = 0;
    for (int k = 0; k < 3; k++) { mo[k] /= vis; md[k] /= vis; double d = fabs(mo[k] - md[k]); if (d > r->shift) r->shift = d; }
    lo = 0.299 * mo[0] + 0.587 * mo[1] + 0.114 * mo[2]; ld = 0.299 * md[0] + 0.587 * md[1] + 0.114 * md[2];
    double mse = se / (vis * 3); r->psnr = mse < 1e-9 ? 99 : 10 * log10(255.0 * 255.0 / mse);

    double so = 0, sd = 0, soo = 0, sdd = 0, sod = 0;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        double a = sobel(o, w, h, x, y), b = sobel(dn, w, h, x, y);
        so += a; sd += b; soo += a * a; sdd += b * b; sod += a * b;
    }
    double eo = so / n, cov = sod / n - (so / n) * (sd / n), va = soo / n - eo * eo, vb = sdd / n - (sd / n) * (sd / n);
    r->edge = (va > 1e-6 && vb > 1e-6) ? cov / sqrt(va * vb) : 1;

    double eh = 0, eb = 0; int cnt = 0, step = W > 512 ? 2 : 1;
    {
        int bw = W, bh = H; u8 *bil = malloc((size_t)bw * bh * 4);
        for (int y = 0; y < bh; y++) for (int x = 0; x < bw; x++) {
            double fx = (x + 0.5) / s - 0.5, fy = (y + 0.5) / s - 0.5; int x0 = (int)floor(fx), y0 = (int)floor(fy); double tx = fx - x0, ty = fy - y0;
            for (int k = 0; k < 4; k++) {
#define P(xx, yy) o[4 * ((size_t)((yy) < 0 ? 0 : (yy) >= h ? h - 1 : (yy)) * w + ((xx) < 0 ? 0 : (xx) >= w ? w - 1 : (xx))) + k]
                double v = (1 - ty) * ((1 - tx) * P(x0, y0) + tx * P(x0 + 1, y0)) + ty * ((1 - tx) * P(x0, y0 + 1) + tx * P(x0 + 1, y0 + 1));
#undef P
                bil[4 * ((size_t)y * bw + x) + k] = (u8)(v + 0.5);
            }
        }
        for (int y = 1; y < H - 1; y += step) for (int x = 1; x < W - 1; x += step) { eh += sobel(hd, W, H, x, y); eb += sobel(bil, bw, bh, x, y); cnt++; }
        free(bil);
    }
    r->sharp = eb > 1e-6 ? eh / eb : 1;
    const char *tw = 0;
    r->text = text_like(o, w, h);
    if (r->text) tw = text_check(o, dn, w, h, hd, W, H, r);
    free(dn);
    int ok = 0;
    if (lo > 20 && ld < lo * 0.35) r->why = "black output";
    else if (eo < (r->text ? 1.0 : 3.0)) r->why = "plain";
    else if (r->shift > 10) r->why = "colour shift";
    else if (r->psnr < 22) r->why = "picture changed";
    else if (r->edge < 0.55) r->why = "edges changed";
    else if (transp && (r->alpha > 16 || amis > n / 25)) r->why = "see-through parts changed";
    else if (!transp && amis) r->why = "see-through parts added";
    else if (r->sharp < 0.9) r->why = "blurrier";
    else if (tw) r->why = tw;
    else ok = 1;
    (void)cnt;
    return ok;
}
static void sheet_cell(u8 *sh, int SW, int cx, int cy, const u8 *src, int w, int h, int box) {
    int sc = w > h ? w : h;
    for (int y = 0; y < box; y++) for (int x = 0; x < box; x++) {
        int sx = x * sc / box, sy = y * sc / box; u8 *d = sh + 4 * ((size_t)(cy + y) * SW + cx + x);
        u8 bg = ((x / 8 + y / 8) & 1) ? 90 : 60;
        if (sx >= w || sy >= h) { d[0] = d[1] = d[2] = 30; d[3] = 255; continue; }
        const u8 *p = src + 4 * ((size_t)sy * w + sx);
        for (int k = 0; k < 3; k++) d[k] = (u8)((p[k] * p[3] + bg * (255 - p[3])) / 255);
        d[3] = 255;
    }
}








#define GRAIN_FROM 0.15
#define GRAIN_SPAN 0.35
#define GRAIN_MIN 2.0
static void hp3(const float *src, int w, int h, float *dst) {
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) for (int k = 0; k < 3; k++) {
        float s = 0;
        for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++) {
            int yy = y + dy < 0 ? 0 : y + dy >= h ? h - 1 : y + dy, xx = x + dx < 0 ? 0 : x + dx >= w ? w - 1 : x + dx;
            s += src[3 * ((size_t)yy * w + xx) + k];
        }
        dst[3 * ((size_t)y * w + x) + k] = src[3 * ((size_t)y * w + x) + k] - s / 9.0f;
    }
}
static float mean5(const float *e, int w, int h, int x, int y) {
    float s = 0; int n = 0;
    for (int dy = -2; dy <= 2; dy++) for (int dx = -2; dx <= 2; dx++) {
        int yy = y + dy < 0 ? 0 : y + dy >= h ? h - 1 : y + dy, xx = x + dx < 0 ? 0 : x + dx >= w ? w - 1 : x + dx;
        s += e[(size_t)yy * w + xx]; n++;
    }
    return s / n;
}
static double grain_restore(const u8 *o, int w, int h, const u8 *hd, int W, int H, u8 *out) {
    int s = W / w; size_t n = (size_t)w * h;
    memcpy(out, hd, (size_t)W * H * 4);
    if (s < 2 || W != s * w || H != s * h) return 0;
    float *fo = malloc(n * 3 * sizeof *fo), *fd = malloc(n * 3 * sizeof *fd), *ho = malloc(n * 3 * sizeof *ho),
          *hdn = malloc(n * 3 * sizeof *hdn), *eo = malloc(n * sizeof *eo), *ed = malloc(n * sizeof *ed), *add = calloc(n * 3, sizeof *add);
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        size_t i = (size_t)y * w + x; u32 acc[3] = {0, 0, 0};
        for (int yy = 0; yy < s; yy++) for (int xx = 0; xx < s; xx++) { const u8 *q = hd + 4 * ((size_t)(y * s + yy) * W + x * s + xx); for (int k = 0; k < 3; k++) acc[k] += q[k]; }
        for (int k = 0; k < 3; k++) { fo[3 * i + k] = o[4 * i + k]; fd[3 * i + k] = (float)acc[k] / (s * s); }
    }
    hp3(fo, w, h, ho); hp3(fd, w, h, hdn);
    for (size_t i = 0; i < n; i++) {
        eo[i] = fabsf(0.299f * ho[3 * i] + 0.587f * ho[3 * i + 1] + 0.114f * ho[3 * i + 2]);
        ed[i] = fabsf(0.299f * hdn[3 * i] + 0.587f * hdn[3 * i + 1] + 0.114f * hdn[3 * i + 2]);
    }
    double wsum = 0;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        size_t i = (size_t)y * w + x;
        float Eo = mean5(eo, w, h, x, y), Ed = mean5(ed, w, h, x, y);
        if (Eo < GRAIN_MIN || o[4 * i + 3] < 128) continue;
        float loss = (Eo - Ed) / Eo, wt = (float)((loss - GRAIN_FROM) / GRAIN_SPAN);
        wt = wt < 0 ? 0 : wt > 1 ? 1 : wt;
        wsum += wt;
        for (int k = 0; k < 3; k++) add[3 * i + k] = (ho[3 * i + k] - hdn[3 * i + k]) * wt;
    }
    if (wsum > 0) for (int Y = 0; Y < H; Y++) for (int X = 0; X < W; X++) {
        double fx = (X + 0.5) / s - 0.5, fy = (Y + 0.5) / s - 0.5;
        fx = fx < 0 ? 0 : fx > w - 1 ? w - 1 : fx; fy = fy < 0 ? 0 : fy > h - 1 ? h - 1 : fy;
        int x0 = (int)fx, y0 = (int)fy, x1 = x0 + 1 < w ? x0 + 1 : x0, y1 = y0 + 1 < h ? y0 + 1 : y0; double tx = fx - x0, ty = fy - y0;
        u8 *p = out + 4 * ((size_t)Y * W + X);
        for (int k = 0; k < 3; k++) {
#define A(xx, yy) add[3 * ((size_t)(yy) * w + (xx)) + k]
            double v = p[k] + (1 - ty) * ((1 - tx) * A(x0, y0) + tx * A(x1, y0)) + ty * ((1 - tx) * A(x0, y1) + tx * A(x1, y1));
#undef A
            p[k] = (u8)(v < 0 ? 0 : v > 255 ? 255 : v + 0.5);
        }
    }
    free(fo); free(fd); free(ho); free(hdn); free(eo); free(ed); free(add);
    return wsum / n;
}


static int judge(const char *orig, const char *hd, const char *out, const char *hd2) {
    nz = 0; dir_walk(orig, "", 0);
    MKDIR(out);
    int n_ok = 0, n_keep = 0, n_miss = 0, n_black = 0, total = 0;
    char path[1200]; snprintf(path, sizeof path, "%s/judge_report.txt", out);
    FILE *rep = fopen(path, "w");
    if (!rep) { fprintf(stderr, "hdtexconv: cannot write %s\n", path); return 1; }
    enum { BOX = 96, COLS = 6, MAXS = 60 };
    int SW = COLS * (2 * BOX + 8), SH = ((MAXS + COLS - 1) / COLS) * (BOX + 8), ns = 0;
    u8 *sh = calloc((size_t)SW * SH, 4);
    const char *whys[] = {"tiny", "plain", "black output", "colour shift", "picture changed", "edges changed",
                          "see-through parts changed", "see-through parts added", "blurrier", "wrong size", "invisible", "no HD file", "unreadable",
                          "text: letters changed shape", "text: letters merged or split", "text: grain on flat colours", "text: not crisper"};
    enum { NWHY = 17 };
    int nwhy[NWHY] = {0}, n_text = 0, n_text_ok = 0, n_model2 = 0, n_grain = 0;
    const char *ge = getenv("HDTEX_GRAIN"); int grain_on = !(ge && !strcmp(ge, "0"));
    for (int i = 0; i < nz; i++) {
        const char *nm = strrchr(zents[i].name, '/'); nm = nm ? nm + 1 : zents[i].name;
        size_t L = strlen(nm);
        if (strncmp(nm, "tex1_", 5) || L < 5 || strcmp(nm + L - 4, ".png")) continue;
        total++;
        JRes r; memset(&r, 0, sizeof r); snprintf(r.name, sizeof r.name, "%s", nm);
        int w, h, W, H; u8 *o = png_load(zents[i].path, &w, &h), *q = 0;
        snprintf(path, sizeof path, "%s/%s", hd, nm);
        if (o) q = png_load(path, &W, &H);
        int ok = 0, second = 0;
        if (!o) r.why = "unreadable";
        else if (!q) { r.why = "no HD file"; n_miss++; }
        else ok = judge_one(o, w, h, q, W, H, &r);
        if (o && hd2) {
            char p2[1200]; snprintf(p2, sizeof p2, "%s/%s", hd2, nm);
            int W2, H2; u8 *q2 = png_load(p2, &W2, &H2);
            if (q2) {
                JRes r2; memset(&r2, 0, sizeof r2); snprintf(r2.name, sizeof r2.name, "%s", nm);
                int ok2 = judge_one(o, w, h, q2, W2, H2, &r2);
                if ((ok2 && (!ok || r2.sharp > r.sharp)) || (!q && !ok)) {
                    r = r2; ok = ok2; second = 1; snprintf(path, sizeof path, "%s", p2);
                    if (!q) n_miss--;
                    stbi_image_free(q); q = q2; W = W2; H = H2;
                } else stbi_image_free(q2);
            }
        }
        n_text += r.text; n_text_ok += r.text && ok; n_model2 += ok && second;
        double gr = 0;
        if (ok) {
            char dst[1200]; snprintf(dst, sizeof dst, "%s/%s", out, nm);
            u8 *gp = 0;
            if (grain_on && !r.text && (gp = malloc((size_t)W * H * 4))) gr = grain_restore(o, w, h, q, W, H, gp);
            if (gr >= 0.01) {
                if (png_save(dst, gp, W, H, 4)) { n_ok++; n_grain++; } else { ok = 0; r.why = "unreadable"; }
            } else {
                gr = 0;
                size_t fn; u8 *fb = file_read(path, &fn); FILE *f = fb ? fopen(dst, "wb") : 0;
                if (f && fwrite(fb, 1, fn, f) == fn && !fclose(f)) n_ok++; else { ok = 0; r.why = "unreadable"; if (f) fclose(f); }
                free(fb);
            }
            free(gp);
        }
        if (!ok) {
            n_keep++; n_black += !strcmp(r.why, "black output");
            for (int k = 0; k < NWHY; k++) if (!strcmp(r.why, whys[k])) nwhy[k]++;
            if (o && q && ns < MAXS && strcmp(r.why, "tiny") && strcmp(r.why, "plain")) {
                int cx = (ns % COLS) * (2 * BOX + 8), cy = (ns / COLS) * (BOX + 8);
                sheet_cell(sh, SW, cx, cy, o, w, h, BOX); sheet_cell(sh, SW, cx + BOX, cy, q, W, H, BOX); ns++;
            }
        }
        fprintf(rep, "%s %s %s psnr=%.1f shift=%.1f edge=%.2f alpha=%.1f sharp=%.2f %dx%d->%dx%d", ok ? "HD  " : "KEEP",
                r.name, ok ? "" : r.why, r.psnr, r.shift, r.edge, r.alpha, r.sharp, r.w, r.h, r.W, r.H);
        if (r.text) fprintf(rep, " text shape=%.3f shapes=%d/%d holes=%d/%d grain=%.1f", r.shape, r.comps_o, r.comps_h, r.holes_o, r.holes_h, r.grain);
        if (gr > 0) fprintf(rep, " grain=%.0f%%", 100 * gr);
        fprintf(rep, "%s\n", second ? " model=drawn-art" : "");
        free(o); stbi_image_free(q);
        if (total % 100 == 0) printf("[judge] %d/%d\n", total, nz), fflush(stdout);
    }
    fprintf(rep, "\nsummary: %d HD, %d keep the original (", n_ok, n_keep);
    for (int k = 0; k < NWHY; k++) if (nwhy[k]) fprintf(rep, "%s %d; ", whys[k], nwhy[k]);
    if (n_text) fprintf(rep, "text / menus: %d, %d HD; ", n_text, n_text_ok);
    if (n_model2) fprintf(rep, "drawn-art model chosen for %d; ", n_model2);
    if (n_grain) fprintf(rep, "grain restored on %d; ", n_grain);
    fprintf(rep, ")\n");
    fclose(rep);
    if (ns) { snprintf(path, sizeof path, "%s/judge_sheet.png", out); png_save(path, sh, SW, ((ns + COLS - 1) / COLS) * (BOX + 8), 4); }
    free(sh);
    printf("[judge] %d of %d textures use the HD version (%d with the original's grain put back), %d keep the original (%d with no HD file, %d black outputs). "
           "Report: %s/judge_report.txt\n", n_ok, total, n_grain, n_keep, n_miss, n_black, out);
    return total ? 0 : 1;
}




static int alpha_split(const char *orig, const char *out) {
    nz = 0; dir_walk(orig, "", 0); MKDIR(out);
    int n = 0;
    for (int i = 0; i < nz; i++) {
        const char *nm = strrchr(zents[i].name, '/'); nm = nm ? nm + 1 : zents[i].name;
        size_t L = strlen(nm);
        if (strncmp(nm, "tex1_", 5) || L < 5 || strcmp(nm + L - 4, ".png")) continue;
        int w, h; u8 *px = png_load(zents[i].path, &w, &h);
        if (!px) continue;
        size_t np = (size_t)w * h, part = 0, zero = 0;
        for (size_t k = 0; k < np; k++) { part += px[4 * k + 3] < 255; zero += px[4 * k + 3] == 0; }
        if (part && zero < np && (w > 16 || h > 16)) {
            u8 *g = malloc(np * 3);
            for (size_t k = 0; k < np; k++) g[3 * k] = g[3 * k + 1] = g[3 * k + 2] = px[4 * k + 3];
            char path[1200]; snprintf(path, sizeof path, "%s/%s", out, nm);
            n += png_save(path, g, w, h, 3);
            free(g);
        }
        stbi_image_free(px);
    }
    printf("[alpha] %d textures with see-through parts\n", n);
    return 0;
}
static int alpha_merge(const char *hd, const char *ahd) {
    nz = 0; dir_walk(ahd, "", 0);
    int n = 0, bad = 0;
    for (int i = 0; i < nz; i++) {
        const char *nm = strrchr(zents[i].name, '/'); nm = nm ? nm + 1 : zents[i].name;
        if (strncmp(nm, "tex1_", 5)) continue;
        char path[1200]; snprintf(path, sizeof path, "%s/%s", hd, nm);
        int w, h, aw, ah; u8 *px = png_load(path, &w, &h), *a = px ? png_load(zents[i].path, &aw, &ah) : 0;
        if (px && a && aw == w && ah == h) {
            double mean = 0;
            for (size_t k = 0; k < (size_t)w * h; k++) mean += a[4 * k];
            if (mean > 0) {
                for (size_t k = 0; k < (size_t)w * h; k++) px[4 * k + 3] = a[4 * k];
                if (png_save(path, px, w, h, 4)) n++; else bad++;
            } else bad++;
        } else if (px) bad++;
        stbi_image_free(px); stbi_image_free(a);
    }
    printf("[alpha] %d HD textures got their AI-upscaled outline (%d kept the plain one)\n", n, bad);
    return 0;
}










static u8 *yaz0_dec(const u8 *b, size_t n, size_t off, size_t *outn) {
    if (off + 16 > n || memcmp(b + off, "Yaz0", 4)) return 0;
    u32 size = be32(b + off + 4);
    if (size == 0 || size > (256u << 20)) return 0;
    u8 *o = malloc(size); size_t s = off + 16, d = 0;
    while (d < size) {
        if (s >= n) { free(o); return 0; }
        u8 code = b[s++];
        for (int bit = 0; bit < 8 && d < size; bit++) {
            if (code & (0x80 >> bit)) { if (s >= n) { free(o); return 0; } o[d++] = b[s++]; }
            else {
                if (s + 1 >= n) { free(o); return 0; }
                u32 b1 = b[s], b2 = b[s + 1]; s += 2;
                size_t dist = ((b1 & 15) << 8 | b2) + 1, cnt = b1 >> 4;
                if (cnt == 0) { if (s >= n) { free(o); return 0; } cnt = (size_t)b[s++] + 0x12; } else cnt += 2;
                if (dist > d) { free(o); return 0; }
                for (size_t k = 0; k < cnt && d < size; k++, d++) o[d] = o[d - dist];
            }
        }
    }
    *outn = size; return o;
}
static u8 *yay0_dec(const u8 *b, size_t n, size_t off, size_t *outn) {
    if (off + 16 > n || memcmp(b + off, "Yay0", 4)) return 0;
    u32 size = be32(b + off + 4), lnk = be32(b + off + 8), chk = be32(b + off + 12);
    if (size == 0 || size > (256u << 20) || off + lnk > n || off + chk > n) return 0;
    u8 *o = malloc(size); size_t m = off + 16, l = off + lnk, c = off + chk, d = 0; u32 mask = 0; int bits = 0;
    while (d < size) {
        if (!bits) { if (m + 4 > n) { free(o); return 0; } mask = be32(b + m); m += 4; bits = 32; }
        if (mask & 0x80000000u) { if (c >= n) { free(o); return 0; } o[d++] = b[c++]; }
        else {
            if (l + 2 > n) { free(o); return 0; }
            u32 v = be16(b + l); l += 2;
            size_t dist = (v & 0xFFF) + 1, cnt = v >> 12;
            if (cnt == 0) { if (c >= n) { free(o); return 0; } cnt = (size_t)b[c++] + 0x12; } else cnt += 2;
            if (dist > d) { free(o); return 0; }
            for (size_t k = 0; k < cnt && d < size; k++, d++) o[d] = o[d - dist];
        }
        mask <<= 1; bits--;
    }
    *outn = size; return o;
}
static int unpack_write(const char *out, const char *rel, size_t off, const u8 *d, size_t n) {
    char nm[700], p[1400]; size_t k = 0;
    for (const char *c = rel; *c && k < 600; c++) nm[k++] = (*c == '/' || *c == '\\') ? '#' : *c;
    nm[k] = 0;
    if (off != (size_t)-1) snprintf(p, sizeof p, "%s/%s@%zx.u", out, nm, off); else snprintf(p, sizeof p, "%s/%s.u", out, nm);
    FILE *f = fopen(p, "wb"); if (!f) return 0;
    int ok = fwrite(d, 1, n, f) == n; fclose(f); return ok;
}
static int unpack_inner(const char *out, const char *rel, const u8 *b, size_t n, int depth, int *count) {
    for (size_t i = 0; i + 16 <= n; i += 4) {
        if (b[i] != 'Y' || b[i + 1] != 'a' || (b[i + 2] != 'z' && b[i + 2] != 'y') || b[i + 3] != '0') continue;
        size_t dn = 0; u8 *dd = b[i + 2] == 'z' ? yaz0_dec(b, n, i, &dn) : yay0_dec(b, n, i, &dn);
        if (!dd) continue;
        char r2[700]; snprintf(r2, sizeof r2, "%s@%zx", rel, i);
        if (unpack_write(out, r2, (size_t)-1, dd, dn)) (*count)++;
        if (depth < 2) unpack_inner(out, r2, dd, dn, depth + 1, count);
        free(dd);
    }
    return 0;
}
static int unpack_dir(const char *src, const char *out) {
    nz = 0; dir_walk(src, "", 0); MKDIR(out);
    int count = 0;
    for (int fi = 0; fi < nz; fi++) {
        size_t n; u8 *b = file_read(zents[fi].path, &n);
        if (!b) continue;
        if (n >= 16 && (!memcmp(b, "Yaz0", 4) || !memcmp(b, "Yay0", 4))) {
            size_t dn = 0; u8 *dd = b[2] == 'z' ? yaz0_dec(b, n, 0, &dn) : yay0_dec(b, n, 0, &dn);
            if (dd) {
                if (unpack_write(out, zents[fi].name, (size_t)-1, dd, dn)) count++;
                unpack_inner(out, zents[fi].name, dd, dn, 1, &count);
                free(dd);
            }
        } else unpack_inner(out, zents[fi].name, b, n, 1, &count);
        free(b);
        if (fi % 100 == 0) { printf("[unpack] %d/%d files\n", fi, nz); fflush(stdout); }
    }
    printf("[unpack] %d compressed blocks unpacked from %d files -> %s\n", count, nz, out);
    return 0;
}


typedef struct {
    char name[80]; int kind;
    int dh, ptr_off, ptr_bits, c;
    int fmt_off, fmt_bits, fmt_map[256];
    int pal_kind, pal_off, pal_bits, pal_c, has_pal;
    int tf_off, tf_bits, tf_map[256], tf_const;
    int ninv, inv_off[96], inv_val[96];
    int wa, wr, ta, tr, wmax;
    int nmagic; u32 magic[8]; int next_; char ext[8][12]; int lenhdr;
    int found;
} Recipe;
static u32 rd_be(const u8 *b, size_t n, long long at, int bits, int *ok) {
    int nb = bits / 8;
    if (at < 0 || (size_t)at + nb > n) { *ok = 0; return 0; }
    u32 v = 0; for (int i = 0; i < nb; i++) v = v << 8 | b[at + i];
    *ok = 1; return v;
}
static int recipe_load(const char *path, Recipe *r) {
    size_t n; u8 *t = file_read(path, &n); if (!t) return 0;
    t[n] = 0;
    memset(r, 0, sizeof *r);
    for (int i = 0; i < 256; i++) r->fmt_map[i] = r->tf_map[i] = -1;
    r->ptr_bits = 32; r->fmt_bits = 8; r->pal_bits = 32; r->tf_off = 9999; r->tf_const = 2; r->wa = 2; r->ta = 1; r->wmax = 1024;
    char *save = 0;
    for (char *line = strtok_r((char *)t, "\n", &save); line; line = strtok_r(0, "\n", &save)) {
        char key[32]; int off = 0;
        if (sscanf(line, "%31s %n", key, &off) < 1 || key[0] == '#') continue;
        char *v = line + off;
        if (!strcmp(key, "name")) snprintf(r->name, sizeof r->name, "%s", v);
        else if (!strcmp(key, "kind")) r->kind = !strncmp(v, "direct", 6) ? 0 : !strncmp(v, "ptrW", 4) ? 1 : 2;
        else if (!strcmp(key, "dh")) r->dh = atoi(v);
        else if (!strcmp(key, "ptr")) sscanf(v, "%d %d %d", &r->ptr_off, &r->ptr_bits, &r->c);
        else if (!strcmp(key, "fmt")) sscanf(v, "%d %d", &r->fmt_off, &r->fmt_bits);
        else if (!strcmp(key, "fmt_map")) { int a, b2, k; char *p = v; while (sscanf(p, "%d=%d%n", &a, &b2, &k) == 2) { if (a >= 0 && a < 256) r->fmt_map[a] = b2; p += k; } }
        else if (!strcmp(key, "pal")) { char kd[16]; if (sscanf(v, "%15s %d %d %d", kd, &r->pal_off, &r->pal_bits, &r->pal_c) == 4) { r->has_pal = 1; r->pal_kind = !strcmp(kd, "direct") ? 0 : !strcmp(kd, "ptrW") ? 1 : 2; } }
        else if (!strcmp(key, "tlut")) sscanf(v, "%d %d", &r->tf_off, &r->tf_bits);
        else if (!strcmp(key, "tlut_const")) r->tf_const = atoi(v);
        else if (!strcmp(key, "tlut_map")) { int a, b2, k; char *p = v; while (sscanf(p, "%d=%d%n", &a, &b2, &k) == 2) { if (a >= 0 && a < 256) r->tf_map[a] = b2; p += k; } }
        else if (!strcmp(key, "inv")) { int a, b2, k; char *p = v; while (r->ninv < 96 && sscanf(p, "%d:%d%n", &a, &b2, &k) == 2) { r->inv_off[r->ninv] = a; r->inv_val[r->ninv++] = b2; p += k; } }
        else if (!strcmp(key, "walign")) sscanf(v, "%d %d", &r->wa, &r->wr);
        else if (!strcmp(key, "talign")) sscanf(v, "%d %d", &r->ta, &r->tr);
        else if (!strcmp(key, "wmax")) r->wmax = atoi(v);
        else if (!strcmp(key, "scope_magic")) { unsigned m; int k; char *p = v; while (r->nmagic < 8 && sscanf(p, "%x%n", &m, &k) == 1) { r->magic[r->nmagic++] = m; p += k; } }
        else if (!strcmp(key, "scope_ext")) { char e[12]; int k; char *p = v; while (r->next_ < 8 && sscanf(p, "%11s%n", e, &k) == 1) { snprintf(r->ext[r->next_++], 12, "%s", e); p += k; } }
        else if (!strcmp(key, "scope_lenhdr")) r->lenhdr = atoi(v);
    }
    free(t);
    if (r->wa <= 0) r->wa = 2;
    if (r->ta <= 0) r->ta = 1;
    return r->name[0] != 0;
}

static int recipe_at(const Recipe *r, const u8 *b, size_t n, size_t W, int *w, int *h, int *fmt, size_t *T, long long *P, int *tf) {
    for (int i = 0; i < r->ninv; i++) { long long q = (long long)W + r->inv_off[i]; if (q < 0 || (size_t)q >= n || b[q] != r->inv_val[i]) return 0; }
    int ok; u32 fv = rd_be(b, n, (long long)W + r->fmt_off, r->fmt_bits, &ok);
    if (!ok || fv > 255 || r->fmt_map[fv] < 0) return 0;
    *fmt = r->fmt_map[fv];
    *w = (int)be16(b + W); *h = (int)rd_be(b, n, (long long)W + r->dh, 16, &ok);
    if (!ok || *w < 4 || *h < 4 || *w > r->wmax || *h > r->wmax) return 0;
    long long t;
    if (r->kind == 0) t = (long long)W + r->c;
    else { u32 v = rd_be(b, n, (long long)W + r->ptr_off, r->ptr_bits, &ok); if (!ok) return 0; t = (r->kind == 1 ? (long long)W : 0) + v + r->c; }
    size_t tb = gx_bytes(*w, *h, *fmt);
    if (t < 0 || !tb || (size_t)t + tb > n || (t % r->ta + r->ta) % r->ta != r->tr) return 0;
    *T = (size_t)t; *P = -1; *tf = r->tf_const;
    if (*fmt == 8 || *fmt == 9 || *fmt == 10) {
        if (!r->has_pal) return 0;
        long long p;
        if (r->pal_kind == 0) p = (long long)W + r->pal_c;
        else { u32 v = rd_be(b, n, (long long)W + r->pal_off, r->pal_bits, &ok); if (!ok) return 0; p = (r->pal_kind == 1 ? (long long)W : 0) + v + r->pal_c; }
        if (p < 0 || (size_t)p + 2 > n) return 0;
        *P = p;
        if (r->tf_off != 9999) { u32 tv = rd_be(b, n, (long long)W + r->tf_off, r->tf_bits ? r->tf_bits : 8, &ok); if (!ok || tv > 255 || r->tf_map[tv] < 0) return 0; *tf = r->tf_map[tv]; }
    }
    return 1;
}


static double structure(const u8 *px, int w, int h) {
    double sx = 0, sy = 0, sxx = 0, syy = 0, sxy = 0; size_t n = 0;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        const u8 *a = px + 4 * ((size_t)y * w + x);
        double la = a[0] * 0.299 + a[1] * 0.587 + a[2] * 0.114 + a[3] * 0.25;
        for (int k = 0; k < 2; k++) {
            int xx = x + (k == 0), yy = y + (k == 1);
            if (xx >= w || yy >= h) continue;
            const u8 *b = px + 4 * ((size_t)yy * w + xx);
            double lb = b[0] * 0.299 + b[1] * 0.587 + b[2] * 0.114 + b[3] * 0.25;
            sx += la; sy += lb; sxx += la * la; syy += lb * lb; sxy += la * lb; n++;
        }
    }
    if (n < 16) return 1;
    double vx = sxx / n - (sx / n) * (sx / n), vy = syy / n - (sy / n) * (sy / n);
    if (vx < 1 || vy < 1) return 1;
    return (sxy / n - (sx / n) * (sy / n)) / sqrt(vx * vy);
}

static void orig_ext(const char *name, char *ext, size_t en) {
    char t[700]; snprintf(t, sizeof t, "%s", name);
    size_t L = strlen(t);
    if (L > 2 && !strcmp(t + L - 2, ".u")) { t[L - 2] = 0; char *at = strchr(t, '@'); if (at) *at = 0; }
    const char *sl = strrchr(t, '/'); const char *hs = strrchr(t, '#'); const char *base = sl > hs ? sl : hs; base = base ? base + 1 : t;
    const char *dot = strrchr(base, '.');
    snprintf(ext, en, "%s", dot ? dot : "");
    for (char *c = ext; *c; c++) *c = (char)tolower((unsigned char)*c);
}
static int in_scope(const Recipe *r, const u8 *b, size_t n, const char *ext) {
    if (!r->nmagic && !r->next_ && !r->lenhdr) return 1;
    if (n >= 4) for (int i = 0; i < r->nmagic; i++) if (be32(b) == r->magic[i]) return 1;
    for (int i = 0; i < r->next_; i++) if (!strcmp(ext, r->ext[i])) return 1;
    if (r->lenhdr && n >= 8 && be32(b) == n) return 1;
    return 0;
}
static int extract_dirs(const char *rdir, const char *out, char **dirs, int ndirs) {
    Recipe *rs = calloc(64, sizeof *rs); int nr = 0;
    {   DIR *d = opendir(rdir); struct dirent *e;
        while (d && (e = readdir(d)) && nr < 64) {
            size_t L = strlen(e->d_name);
            if (L < 5 || strcmp(e->d_name + L - 4, ".txt")) continue;
            char p[1200]; snprintf(p, sizeof p, "%s/%s", rdir, e->d_name);
            if (recipe_load(p, &rs[nr])) nr++;
        }
        if (d) closedir(d); }
    if (!nr) { printf("[extract] no recipes in %s\n", rdir); free(rs); return 1; }




    const char *names_path = getenv("EXTRACT_NAMES"); FILE *names = names_path && *names_path ? fopen(names_path, "w") : NULL;
    if (names_path && *names_path && !names) { printf("[extract] cannot write %s\n", names_path); free(rs); return 1; }
    int max_out = getenv("EXTRACT_MAX") && atoi(getenv("EXTRACT_MAX")) > 0 ? atoi(getenv("EXTRACT_MAX")) : 60000, stopped = 0;
    double max_mb = getenv("EXTRACT_MAX_MB") && atof(getenv("EXTRACT_MAX_MB")) > 0 ? atof(getenv("EXTRACT_MAX_MB")) : 4096, out_bytes = 0;
    if (!names) MKDIR(out);
    KSet seen = {0}; int written = 0, files = 0, noise = 0;
    for (int di = 0; di < ndirs && !stopped; di++) {
        nz = 0; dir_walk(dirs[di], "", 0);
        for (int fi = 0; fi < nz && !stopped; fi++) {
            size_t n; u8 *b = file_read(zents[fi].path, &n);
            if (!b) continue;
            files++;
            char ext[12]; orig_ext(zents[fi].name, ext, sizeof ext);
            for (int ri = 0; ri < nr && !stopped; ri++) {
                Recipe *r = &rs[ri];
                if (!in_scope(r, b, n, ext)) continue;
                for (size_t W = (size_t)r->wr; W + 8 <= n; W += (size_t)r->wa) {
                    if (written >= max_out || out_bytes > max_mb * 1048576.0) { stopped = 1; break; }
                    int w, h, fmt, tf; size_t T; long long P;
                    if (!recipe_at(r, b, n, W, &w, &h, &fmt, &T, &P, &tf)) continue;
                    const u8 *pal = 0; int npal = 0;
                    if (P >= 0) { pal = b + P; npal = fmt == 8 ? 16 : fmt == 9 ? 256 : 16384; if ((size_t)P + 2u * npal > n) npal = (int)((n - (size_t)P) / 2); }
                    char name[128], path[1300]; gx_name(name, sizeof name, w, h, fmt, b + T, pal, npal);
                    if (!kset_add(&seen, xxh64((const u8 *)name, strlen(name)))) continue;
                    u8 *px = gx_decode(b + T, w, h, fmt, pal, npal, tf);
                    if (!px) continue;
                    if (w * h >= 64 && structure(px, w, h) < 0.25) { noise++; free(px); continue; }
                    if (names) { fprintf(names, "%s\n", name); written++; r->found++; free(px); continue; }
                    bleed(px, w, h);
                    snprintf(path, sizeof path, "%s/%s", out, name);
                    if (png_save(path, px, w, h, 4)) { written++; r->found++; FILE *sf = fopen(path, "rb"); if (sf) { fseek(sf, 0, SEEK_END); out_bytes += (double)ftell(sf); fclose(sf); } }
                    free(px);
                }
            }
            free(b);
            if (fi % 200 == 0) { printf("[extract] %d/%d files, %d textures\n", fi, nz, written); fflush(stdout); }
        }
    }
    for (int ri = 0; ri < nr; ri++) printf("[extract] recipe %s: %d textures\n", rs[ri].name, rs[ri].found);
    printf("[extract] %d different textures from %d files with %d recipe(s) -> %s (%d noise skipped: bytes that only looked like a texture)\n", written, files, nr, out, noise);
    if (names) fclose(names);
    if (stopped) printf("[extract] STOPPED at %d textures (the limit in number or size): more than a disc holds - a recipe is reading bytes that only look like textures\n", written);
    free(seen.k); free(rs);
    return stopped ? 3 : written ? 0 : 1;
}

static int selftest(void) {
    int bad = 0; DName d;
    bad += parse_name("GM4E01/Tracks/tex1_256x1024_m_53eece5a707117bc_14.png", &d) != 1 || d.w != 256 || d.h != 1024 || !d.has_m || d.tex != 0x53eece5a707117bcull || d.fmt != 14 || d.tlut_kind;
    bad += parse_name("x/tex1_40x40_dbc78f60b9650351_93b1933ffb884485_9.png", &d) != 1 || d.tlut_kind != 1 || d.tlut != 0x93b1933ffb884485ull || d.fmt != 9;
    bad += parse_name("x/tex1_16x16_m_04ec7cc33af3482e_4_arb_mip1.png", &d) != 1 || d.mip != 1 || d.fmt != 4;
    bad += parse_name("x/tex1_32x32_0123456789abcdef_$_8.png", &d) != 1 || d.tlut_kind != 2 || d.fmt != 8;
    bad += parse_name("x/tex1_256x128_7bcf2e39dfc1d67d_14 - Copie.png", &d) != 0;
    bad += parse_name("x/GM4E01_620cb36f_14.png", &d) != 0;
    bad += parse_name("x/tex1_64x64_0123456789abcdef_6.dds", &d) != 2;
    {
        u8 b[200]; memset(b, 0, sizeof b); memcpy(b, "DDS ", 4); b[4] = 124; b[12] = 4; b[16] = 4; b[28] = 3; b[80] = 4; memcpy(b + 84, "DXT5", 4);
        Dds o; bad += !dds_parse(b, 128 + 16 * 3, &o) || o.codec != 3 || o.levels != 3 || o.len != 48;
        bad += !dds_parse(b, 128 + 16 + 5, &o) || o.levels != 1;
        memcpy(b + 84, "DX10", 4); b[128] = 98;
        bad += !dds_parse(b, 148 + 16, &o) || o.codec != 7;
        memset(b + 84, 0, 4); b[80] = 0x41; b[88] = 32; b[92+2] = 0xFF; b[96+1] = 0xFF; b[100] = 0xFF; b[104+3] = 0xFF;
        memset(b + 128, 0, 64); b[128] = 0x10; b[129] = 0x20; b[130] = 0x30; b[131] = 0x40;
        bad += !dds_parse(b, 128 + 64, &o) || o.codec != -3;
        u8 *rgba = dds_rgba(b, &o); bad += rgba[0] != 0x30 || rgba[1] != 0x20 || rgba[2] != 0x10 || rgba[3] != 0x40; free(rgba);
        bad += dds_parse(b, 100, &o) != 0;
    }
    Img a = {3, 3, malloc(36)}; for (int i = 0; i < 36; i++) a.px[i] = (u8)(i * 7);
    Img b = half(&a); bad += b.w != 1 || b.h != 1;
    u8 out[16]; Img red = {4, 4, malloc(64)}; for (int i = 0; i < 16; i++) { red.px[i*4] = 255; red.px[i*4+1] = 0; red.px[i*4+2] = 0; red.px[i*4+3] = 255; }
    dxt_encode(&red, 1, out); bad += rd16(out) != 0xF800;
    bad += dxt_size(5, 5, 1) != 32 || dxt_size(4, 4, 3) != 16 || !opaque(&red);
    {


        sentinel_bc7_init();
        u8 px[64], back[64], blk[16]; int worst = 0, worst2 = 0;
        for (int i = 0; i < 16; i++) { px[i*4] = (u8)(i * 16); px[i*4+1] = (u8)(200 - i * 8); px[i*4+2] = (u8)(40 + i * 4); px[i*4+3] = 255; }
        Img ramp = {4, 4, px};
        dxt_encode(&ramp, 7, blk);
        bad += !sentinel_bc7_unpack(blk, back) || dxt_size(4, 4, 7) != 16;
        for (int i = 0; i < 64; i++) { int d = abs((int)px[i] - (int)back[i]); if (d > worst) worst = d; }
        for (int i = 0; i < 16; i++) { px[i*4] = 30; px[i*4+1] = 140; px[i*4+2] = 220; px[i*4+3] = (i == 0 || i == 3 || i == 12 || i == 15) ? 0 : 255; }
        dxt_encode(&ramp, 7, blk);
        bad += !sentinel_bc7_unpack(blk, back);
        for (int i = 0; i < 64; i++) { int d = abs((int)px[i] - (int)back[i]); if ((i & 3) != 3 && px[i|3] == 0) continue; if (d > worst2) worst2 = d; }
        if (worst > 4 || worst2 > 4) printf("BC7 read back off by %d (ramp) / %d (cut-out)\n", worst, worst2);
        bad += worst > 4 || worst2 > 4;
    }
    printf("hdtexconv selftest: %s (%d wrong)\n", bad ? "FAIL" : "PASS", bad);
    free(a.px); free(b.px); free(red.px);
    return bad != 0;
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--selftest")) return selftest();
    if (argc == 4 && !strcmp(argv[1], "--shpg")) return shpg_extract(argv[2], argv[3]);
    if (argc == 4 && !strcmp(argv[1], "--retro")) return retro_extract(argv[2], argv[3]);
    if (argc == 4 && !strcmp(argv[1], "--unpack")) return unpack_dir(argv[2], argv[3]);
    if (argc >= 5 && !strcmp(argv[1], "--extract")) return extract_dirs(argv[2], argv[3], argv + 4, argc - 4);
    if (argc == 4 && !strcmp(argv[1], "--alpha-split")) return alpha_split(argv[2], argv[3]);
    if (argc == 4 && !strcmp(argv[1], "--alpha-merge")) return alpha_merge(argv[2], argv[3]);
    if ((argc == 5 || argc == 6) && !strcmp(argv[1], "--judge")) return judge(argv[2], argv[3], argv[4], argc == 6 ? argv[5] : 0);
    if (argc == 3 && !strcmp(argv[1], "--noise")) {
        nz = 0; dir_walk(argv[2], "", 0);
        for (int i = 0; i < nz; i++) {
            const char *nm = strrchr(zents[i].name, '/'); nm = nm ? nm + 1 : zents[i].name;
            if (strncmp(nm, "tex1_", 5)) continue;
            int w, h; u8 *o = png_load(zents[i].path, &w, &h);
            if (o && noise_like(o, w, h) && !text_like(o, w, h)) printf("%s\n", nm);
            stbi_image_free(o);
        }
        return 0;
    }
    if (argc == 3 && !strcmp(argv[1], "--artlike")) {
        nz = 0; dir_walk(argv[2], "", 0);
        for (int i = 0; i < nz; i++) {
            const char *nm = strrchr(zents[i].name, '/'); nm = nm ? nm + 1 : zents[i].name;
            if (strncmp(nm, "tex1_", 5)) continue;
            int w, h; u8 *o = png_load(zents[i].path, &w, &h);
            if (o && art_like(o, w, h) && !noise_like(o, w, h) && !text_like(o, w, h)) printf("%s\n", nm);
            stbi_image_free(o);
        }
        return 0;
    }
    if (argc == 3 && !strcmp(argv[1], "--textlike")) {
        nz = 0; dir_walk(argv[2], "", 0);
        for (int i = 0; i < nz; i++) {
            const char *nm = strrchr(zents[i].name, '/'); nm = nm ? nm + 1 : zents[i].name;
            if (strncmp(nm, "tex1_", 5)) continue;
            int w, h; u8 *o = png_load(zents[i].path, &w, &h);
            if (o && (w > 16 || h > 16) && text_like(o, w, h)) printf("%s\n", nm);
            stbi_image_free(o);
        }
        return 0;
    }
    if (argc < 4) {
        printf("hdtexconv: convert a Dolphin HD texture pack (zip) for Sentinel (v1.45)\n"
               "usage: hdtexconv <pack.zip | pack folder> <GAMEID> <out dir> [--quiet] [--max-scale N]\n"
               "       hdtexconv --shpg <disc files folder> <out dir>     (EA SHPG textures -> Dolphin-named PNGs)\n"
               "       hdtexconv --retro <disc files folder> <out dir>    (Retro Studios PAK textures, Metroid Prime -> Dolphin-named PNGs)\n"
               "       hdtexconv --judge <originals> <upscaled> <out dir> [<2nd upscale>] (keep only the HD textures that are better)\n"
               "       hdtexconv --textlike <folder>                      (the text / menu textures, one per line)\n"
               "       hdtexconv --artlike <folder>                       (the whole pictures - concept art, title screens - one per line)\n"
               "       hdtexconv --alpha-split <originals> <out> | --alpha-merge <upscaled> <upscaled outlines>\n"
               "       hdtexconv --unpack <files> <out dir>              (Yaz0 / Yay0 blocks decompressed, for texlearn.py)\n"
               "       hdtexconv --extract <recipes dir> <out dir> <dir> [<dir>...]   (textures by learned recipes)\n"
               "       hdtexconv --selftest\n"
               "writes <out dir>/hdtex.bin + hdtex.idx (read by the game when HD textures are on) and hdtex_report.txt\n");
        return 2;
    }
    int quiet = 0;
    for (int i = 4; i < argc; i++) {
        if (!strcmp(argv[i], "--quiet")) quiet = 1;
        else if (!strcmp(argv[i], "--bc7")) { g_bc7 = 1; sentinel_bc7_init(); }
        else if (!strcmp(argv[i], "--max-scale") && i + 1 < argc) g_max_scale = atoi(argv[++i]);
    }
    return convert(argv[1], argv[2], argv[3], quiet);
}
