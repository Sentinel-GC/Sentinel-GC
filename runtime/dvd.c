
#include <strings.h>
#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { u32 off, size; char *path; FILE *fp; int warned; unsigned long long used;
                 int in_image; u32 base; } DiscFile;
static DiscFile *files;
static int nfiles;
static u8 *sysimg;
static u32 sysimg_size;
int g_trace_dvd = 1;
u32 g_dvd_last_field;
unsigned long long g_dvd_bytes;

void stat_file(const char *name, u32 bytes);



static char disc_root[1024] = ".";

/* is a file that was NOT unpacked - its bytes are read straight from the disc image the game was imported from, at */
/* that byte offset. The image's path is the one line of <vdisc>/image.txt (DISC_IMAGE overrides it). `path` stays the */
/* name the file would have under the disc root, so everything that goes by names (statistics, cheats, pad-script */

static char disc_image[1024];
unsigned long long g_dvd_image_bytes;
int g_dvd_image_files;
void dvd_set_root(const char *r) { snprintf(disc_root, sizeof disc_root, "%s", r); }
static int is_abs(const char *p) { return p[0] == '/' || p[0] == '\\' || (p[0] && p[1] == ':'); }
static char disc_dir0[1024];
void dvd_open(const char *dir) {
    char p[1024];
    if (!disc_dir0[0]) snprintf(disc_dir0, sizeof disc_dir0, "%s", dir);
    snprintf(p, sizeof p, "%s/system.bin", dir);
    FILE *f = fopen(p, "rb");
    if (!f) { perror(p); exit(1); }
    fseek(f, 0, SEEK_END); sysimg_size = ftell(f); fseek(f, 0, SEEK_SET);
    sysimg = malloc(sysimg_size);
    if (fread(sysimg, 1, sysimg_size, f) != sysimg_size) { perror("system.bin"); exit(1); }
    fclose(f);
    snprintf(p, sizeof p, "%s/disc.idx", dir);
    f = fopen(p, "r");
    if (!f) { perror(p); exit(1); }
    {   const char *e = getenv("DISC_IMAGE"); char ip[1100];
        snprintf(ip, sizeof ip, "%s/image.txt", dir);
        FILE *im = e && *e ? NULL : fopen(ip, "r");
        if (e && *e) snprintf(disc_image, sizeof disc_image, "%s", e);
        else if (im) { if (!fgets(disc_image, sizeof disc_image, im)) disc_image[0] = 0; fclose(im); }
        disc_image[strcspn(disc_image, "\r\n")] = 0;
    }
    unsigned fo, fs;
    if (fscanf(f, "%d %u %u\n", &nfiles, &fo, &fs) != 3) exit(1);
    files = calloc(nfiles, sizeof *files);
    for (int i = 0; i < nfiles; i++) {
        char path[1024];
        if (fscanf(f, "%u %u %1023[^\n]\n", &files[i].off, &files[i].size, path) != 3) exit(1);
        if (!strcmp(path, "-")) { files[i].path = 0; continue; }
        int optional = path[0] == '?';
        const char *rel = path + optional;
        if (path[0] == '@') {
            char *bar = strchr(path, '|');
            if (!bar) { fprintf(stderr, "[dvd] disc.idx: bad image line: %s\n", path); exit(1); }
            files[i].in_image = 1; files[i].base = (u32)strtoul(path + 1, NULL, 10);
            rel = bar + 1; g_dvd_image_files++;
        }
        char full[2048];
        if (is_abs(rel)) snprintf(full, sizeof full, "%s", rel);
        else snprintf(full, sizeof full, "%s/%s", disc_root, rel);
        files[i].path = strdup(full);
        files[i].warned = optional ? -1 : 0;
    }
    fclose(f);
    fprintf(stderr, "[dvd] disc root: %s\n", disc_root);
    fprintf(stderr, "[dvd] virtual disc: %d files\n", nfiles);
    if (g_dvd_image_files) {
        FILE *t = disc_image[0] ? fopen(disc_image, "rb") : NULL;
        if (t) fclose(t);
        fprintf(stderr, "[dvd] %d of them are read from the disc image %s%s\n", g_dvd_image_files,
                disc_image[0] ? disc_image : "(no image named: vdisc/image.txt is missing)",
                t ? "" : " - THE IMAGE CANNOT BE OPENED: those files will read as zeros (moved or renamed? Import the game again, or set its place in image.txt)");
    }
    { void cheats_set_file_source(int (*f)(const char *, u32, u32, unsigned char *)); int dvd_file_bytes(const char *, u32, u32, unsigned char *);
      cheats_set_file_source(dvd_file_bytes); }
}

const u8 *dvd_system_image(u32 *size) { *size = sysimg_size; return sysimg; }



u32 g_last_tgc_off, g_last_tgc_size;
u32 dvd_file_offset(const char *name, u32 *size) {
    for (int i = 0; i < nfiles; i++) {
        const char *p = files[i].path; if (!p) continue;
        const char *b = p;
        for (const char *q = p; *q; q++) if (*q == '/' || *q == '\\') b = q + 1;
        if (!strcasecmp(b, name)) { if (size) *size = files[i].size; return files[i].off; }
    }
    return 0;
}






static int dvd_max_open, n_open;
static unsigned long long use_clock;
unsigned long long g_dvd_closed, g_dvd_open_peak;
int g_dvd_open_now(void) { return n_open; }
static void close_one(DiscFile *df) { if (df->fp) { fclose(df->fp); df->fp = 0; n_open--; g_dvd_closed++; } }
static FILE *file_handle(DiscFile *df) {
    df->used = ++use_clock;
    if (df->fp) return df->fp;
    if (!dvd_max_open) { const char *e = getenv("DVD_MAX_OPEN"); dvd_max_open = e && atoi(e) > 0 ? atoi(e) : 256;     }
    while (n_open >= dvd_max_open) {
        DiscFile *old = 0;
        for (int i = 0; i < nfiles; i++) if (files[i].fp && (!old || files[i].used < old->used)) old = &files[i];
        if (!old) { n_open = 0; break; }
        close_one(old);
    }
    const char *host = df->in_image ? disc_image : df->path;
    df->fp = fopen(host, "rb");
    if (!df->fp && n_open) {
        for (int i = 0; i < nfiles; i++) close_one(&files[i]);
        df->fp = fopen(host, "rb");
    }
    if (df->fp && ++n_open > (int)g_dvd_open_peak) g_dvd_open_peak = n_open;
    return df->fp;
}









#define ROUTE_N 8192
static struct { u32 dst, len, foff; const char *path; } route[ROUTE_N];
static unsigned route_w;
static void dvd_route_note(u32 dst, u32 len, const char *path, u32 foff) {
    if (!dst || !len) return;
    unsigned k = route_w % ROUTE_N;
    route[k].dst = dst & 0x01FFFFFFu; route[k].len = len; route[k].foff = foff; route[k].path = path;
    route_w++;
}
int dvd_route(u32 addr, const char **path, u32 *foff) {
    addr &= 0x01FFFFFFu;
    unsigned n = route_w < ROUTE_N ? route_w : ROUTE_N;
    for (unsigned i = 1; i <= n; i++) {
        unsigned k = (route_w - i) % ROUTE_N;
        if (addr >= route[k].dst && addr - route[k].dst < route[k].len) { *path = route[k].path; *foff = route[k].foff + (addr - route[k].dst); return 1; }
    }
    return 0;
}






#define STRM_N 512
static struct { const char *path; unsigned long long bytes; u32 reads, seq, first, last, next; int quiet; } strm[STRM_N];
static int nstrm;
static void strm_note(const char *path, u32 foff, u32 len, int quiet) {
    extern u32 g_vi_fields;
    int i = 0; while (i < nstrm && strm[i].path != path) i++;
    if (i == nstrm) { if (nstrm == STRM_N) return; nstrm++; strm[i].path = path; strm[i].first = g_vi_fields; strm[i].next = ~0u; }
    strm[i].bytes += len; strm[i].reads++; strm[i].last = g_vi_fields; strm[i].quiet |= quiet;
    if (foff == strm[i].next || (foff > strm[i].next && foff - strm[i].next < 0x10000)) strm[i].seq++;
    strm[i].next = foff + len;
}





static int dvd_movie_ext(const char *p) {
    static const char *ext[] = {".thp", ".vid", ".mad", ".h4m", ".bik", ".sfd", ".mpg", ".mpeg", ".m2v", ".mo", ".mobi", ".mvd", ".vp6", ".avi", ".mov", 0};
    const char *d = strrchr(p, '.'); if (!d) return 0;
    for (int i = 0; ext[i]; i++) if (!strcasecmp(d, ext[i])) return 1;
    return 0;
}
int dvd_movie_stream(int i, const char **name, u32 *first, u32 *last, int *whole) {
    int n = 0;
    for (int k = 0; k < nstrm; k++) {
        if (strm[k].quiet || !dvd_movie_ext(strm[k].path) || strm[k].reads < 16 || strm[k].seq * 100 < strm[k].reads * 60
            || strm[k].last - strm[k].first < 180) continue;
        if (n++ != i) continue;
        const char *b = strrchr(strm[k].path, '/'), *c = strrchr(strm[k].path, '\\'); if (c > b) b = c;
        *name = b ? b + 1 : strm[k].path; *first = strm[k].first; *last = strm[k].last;
        unsigned long long size = 0;
        for (int f = 0; f < nfiles; f++) if (files[f].path == strm[k].path) { size = files[f].size; break; }
        *whole = size && strm[k].bytes * 10 >= size * 9;
        return n;
    }
    return n;
}
void dvd_streams_write(void) {
    if (!nstrm || (getenv("STREAMS") && !atoi(getenv("STREAMS")))) return;
    enum { MAXL = 2048 };
    static char key[MAXL][200]; static unsigned long long kb[MAXL]; static unsigned ks[MAXL], kr[MAXL], kq[MAXL], kn[MAXL], kd[MAXL]; int nk = 0;
    FILE *f = fopen("streams.txt", "r"); char line[512];
    while (f && fgets(line, sizeof line, f) && nk < MAXL) {
        if (line[0] == '#') continue;
        char nm[200]; unsigned long long b; unsigned s, r, q, n, d;
        if (sscanf(line, "%199[^\t]\t%llu\t%u\t%u\t%u\t%u\t%u", nm, &b, &s, &r, &q, &n, &d) == 7) {
            snprintf(key[nk], 200, "%s", nm); kb[nk] = b; ks[nk] = s; kr[nk] = r; kq[nk] = q; kn[nk] = n; kd[nk] = d; nk++; }
    }
    if (f) fclose(f);
    size_t rl = strlen(disc_root);
    for (int i = 0; i < nstrm; i++) {
        if (strm[i].bytes < 65536) continue;
        const char *p = strm[i].path; if (!strncmp(p, disc_root, rl) && (p[rl] == '/' || p[rl] == '\\')) p += rl + 1;
        unsigned secs = (strm[i].last - strm[i].first) / 60, pct = strm[i].reads ? strm[i].seq * 100 / strm[i].reads : 0;
        int k = 0; while (k < nk && strcmp(key[k], p)) k++;
        if (k == nk) { if (nk == MAXL) continue; nk++; snprintf(key[k], 200, "%s", p); kb[k] = 0; ks[k] = 0; kr[k] = 0; kq[k] = 0; kn[k] = 0; kd[k] = 0; }
        if (strm[i].bytes > kb[k]) kb[k] = strm[i].bytes;
        if (secs > ks[k] || kn[k] == 0) { ks[k] = secs > ks[k] ? secs : ks[k]; kd[k] = pct; }
        if (strm[i].reads > kr[k]) kr[k] = strm[i].reads;
        kq[k] |= (unsigned)strm[i].quiet; kn[k]++;
    }
    f = fopen("streams.txt.tmp", "w"); if (!f) return;
    fprintf(f, "# Sentinel streams (dvd.c, v2.01s): disc file, bytes, seconds read over, reads, music stream, runs seen, %% sequential\n");
    for (int k = 0; k < nk; k++) fprintf(f, "%s\t%llu\t%u\t%u\t%u\t%u\t%u\n", key[k], kb[k], ks[k], kr[k], kq[k], kn[k], kd[k]);
    fclose(f);
    remove("streams.txt"); rename("streams.txt.tmp", "streams.txt");
    fprintf(stderr, "[dvd] streams.txt: %d disc files read this run (route tracking for music + movies)\n", nstrm);
}








const char *g_movie_read_path; u32 g_movie_read_field;
static void movie_player_note(const char *path) {
    static const char *done[64]; static int nd;
    for (int i = 0; i < nd; i++) if (done[i] == path) return;
    if (nd < 64) done[nd++] = path; else return;
    const char *bn = strrchr(path, '/') ? strrchr(path, '/') + 1 : path;
    char lb[96]; size_t bl = strlen(bn); if (bl < 4 || bl >= sizeof lb) return;
    for (size_t i = 0; i <= bl; i++) lb[i] = (char)(bn[i] >= 'A' && bn[i] <= 'Z' ? bn[i] + 32 : bn[i]);
    u32 sps[72]; int ns = 0; extern Ctx *g_ctx;
    if (g_ctx) sps[ns++] = g_ctx->r[1];
    for (u32 t = rd32(0x800000DC), n = 0; t >= 0x80000000u && t < 0x81800000u && n < 64; n++, t = rd32(t + 0x2FC)) sps[ns++] = rd32(t + 4);
    for (int s = 0; s < ns; s++) {
        u32 f[26]; int nf = 0; f[nf++] = sps[s];
        if (f[0] < 0x80000000u || f[0] >= 0x81800000u) continue;
        while (nf < 26) { u32 nx = rd32(f[nf - 1]); if (nx <= f[nf - 1] || nx >= 0x81800000u || nx - f[nf - 1] > 0x10000u) break; f[nf++] = nx; }
        if (nf < 3) continue;
        u32 best = 0; int bj = -1;
        for (u32 a = f[0]; a + bl < f[nf - 1]; a++) {
            u32 i = 0;
            for (; i < bl; i++) { u32 ch = rd8(a + i); if (ch >= 'A' && ch <= 'Z') ch += 32; if (ch != (u8)lb[i]) break; }
            if (i < bl) continue;
            int j = 0; while (j + 1 < nf && !(a >= f[j] && a < f[j + 1])) j++;
            if (j >= 1 && j + 1 < nf && j > bj) { bj = j; best = a; }
        }
        if (bj < 0)
            for (u32 a = f[0]; a + 4 <= f[nf - 1]; a += 4) {
                u32 p = rd32(a), i = 0;
                if (p < 0x80000000u || p >= 0x81800000u) continue;
                char t[128]; int k = 0; for (; k < 127; k++) { u32 ch = rd8(p + (u32)k); if (!ch || ch < 0x20 || ch >= 0x7F) break; t[k] = (char)(ch >= 'A' && ch <= 'Z' ? ch + 32 : ch); } t[k] = 0;
                if (k < (int)bl || !strstr(t, lb)) continue;
                (void)i;
                int j = 0; while (j + 1 < nf && !(a >= f[j] && a < f[j + 1])) j++;
                if (j >= 1 && j + 1 < nf && j > bj) { bj = j; best = p; }
            }
        if (bj >= 0) {
            u32 a = best; int j = bj;
            u32 ret = rd32(f[j] + 4), insn = ret >= 0x80003004u && ret < 0x81800000u ? rd32(ret - 4) : 0;
            if ((insn >> 26) != 18 || (insn & 3) != 1) {
                fprintf(stderr, "[movie] %s: named in a stack frame, but its player was called through a pointer (%08x at %08x) - not learned\n", bn, insn, ret - 4);
                return;
            }
            u32 tgt = (ret - 4) + (u32)(((s32)((insn & 0x03FFFFFCu) << 6)) >> 6);
            u32 st = a; while (st > a - 120) { u32 ch = rd8(st - 1); if (ch < 0x20 || ch >= 0x7F) break; st--; }
            char sp[128]; int k = 0; for (u32 q = st; k < 127; q++, k++) { u32 ch = rd8(q); if (ch < 0x20 || ch >= 0x7F) break; sp[k] = (char)ch; } sp[k] = 0;
            size_t rn = strlen(disc_root);
            const char *rel = !strncmp(path, disc_root, rn) && (path[rn] == '/' || path[rn] == '\\') ? path + rn + 1 : path;
            fprintf(stderr, "[movie] %s: the game's player is %08x (called from %08x, the file spelled \"%s\")\n", bn, tgt, ret - 4, sp);
            char key[300]; snprintf(key, sizeof key, "%s\t%s\t%08x\t", rel, sp, tgt);
            int have = 0;
            { FILE *r = fopen("movieplayers.txt", "r"); char ln[512];
              if (r) { while (!have && fgets(ln, sizeof ln, r)) have = !strncmp(ln, key, strlen(key)); fclose(r); } }
            FILE *o = have ? 0 : fopen("movieplayers.txt", "a");
            if (o) { fprintf(o, "%s\t%s\t%08x\t%08x\t%08x\n", rel, sp, tgt, rd32(tgt), ret - 4); fclose(o); }
            return;
        }
    }
    fprintf(stderr, "[movie] %s: its name (or a pointer to it) is on no thread's stack - the player not learned\n", bn);
}
static int disc_read(u32 off, u32 len, u8 *buf, int quiet, u32 dst) {
    int ok = 1;
    memset(buf, 0, len);
    u32 end = off + len;
    if (off < sysimg_size) {
        u32 n = (end < sysimg_size ? end : sysimg_size) - off;
        memcpy(buf, sysimg + off, n);
    }

    int lo = 0, hi = nfiles;
    while (lo < hi) { int m = (lo + hi) / 2; if (files[m].off + files[m].size <= off) lo = m + 1; else hi = m; }
    for (int i = lo; i < nfiles && files[i].off < end; i++) {
        DiscFile *df = &files[i];
        u32 a = off > df->off ? off : df->off;
        u32 b = end < df->off + df->size ? end : df->off + df->size;
        if (a >= b) continue;
        if (!df->path) {
            ok = 0;
            if (!quiet && !df->warned++) fprintf(stderr, "[dvd] read of file not copied yet (disc offset %08x)\n", df->off);
            continue;
        }
        if (!file_handle(df)) {
            ok = 0;
            memset(buf + (a - off), 0, b - a);
            if (quiet) continue;
            if (df->warned <= 0) {
                if (df->warned < 0) fprintf(stderr, "[dvd] read of file not copied yet (disc offset %08x): %s\n", df->off, df->path);
                else perror(df->in_image ? disc_image : df->path);
                df->warned = 1;
            }
            continue;
        }
        fseek(df->fp, (long)(df->base + (a - df->off)), SEEK_SET);
        if (fread(buf + (a - off), 1, b - a, df->fp) != b - a) fprintf(stderr, "[dvd] short read %s\n", df->path);
        if (df->in_image) g_dvd_image_bytes += b - a;
        { void cheats_file_read(const char *path, u32 foff, unsigned char *buf, u32 n);
          void cheats_file_dst(u32 gdst);
          cheats_file_dst(dst ? dst + (a - off) : 0);
          cheats_file_read(df->path, a - df->off, buf + (a - off), b - a); cheats_file_dst(0); }
        strm_note(df->path, a - df->off, b - a, quiet == 2);
        if (!quiet && dvd_movie_ext(df->path)) movie_player_note(df->path);
        if (!quiet && dvd_movie_ext(df->path)) { extern u32 g_vi_fields; g_movie_read_path = df->path; g_movie_read_field = g_vi_fields; }
        if (quiet) continue;
        { extern u32 g_vi_fields; g_dvd_last_field = g_vi_fields; g_dvd_bytes += b - a; }
        stat_file(strrchr(df->path, '/') ? strrchr(df->path, '/') + 1 : df->path, b - a);
        { void stat_file_path(const char *rel); size_t n = strlen(disc_root);
          stat_file_path(!strncmp(df->path, disc_root, n) && (df->path[n] == '/' || df->path[n] == '\\') ? df->path + n + 1 : df->path); }
        {
            static const char *bt = (const char *)1;
            if (bt == (const char *)1) bt = getenv("DVD_BT");
            extern Ctx *g_ctx;
            if (bt && strstr(df->path, bt) && g_ctx) {
                fprintf(stderr, "[dvd] %s +%x read from: lr %08x", df->path, a - df->off, g_ctx->lr);
                u32 sp = g_ctx->r[1];
                for (int k = 0; k < 16 && sp > 0x80000000u && sp < 0x81800000u; k++) {
                    fprintf(stderr, " <- %08x", rd32(sp + 4));
                    sp = rd32(sp);
                }
                fprintf(stderr, "\n");
            }
        }
        if (g_trace_dvd) { extern u32 g_vi_fields;
            fprintf(stderr, "[dvd] read %s +%x len %x -> %08x (VI %u)\n",
                    strrchr(df->path, '/') ? strrchr(df->path, '/') + 1 : df->path, a - df->off, b - a, dst, g_vi_fields); }
        dvd_route_note(dst ? dst + (a - off) : 0, b - a, df->path, a - df->off);
        { void pad_dvd_read(const char *path); pad_dvd_read(df->path); }
        {
            extern char g_last_exe_file[96];
            const char *bn = strrchr(df->path, '/') ? strrchr(df->path, '/') + 1 : df->path;
            size_t L = strlen(bn);
            char ext[5] = {0}; for (int i = 0; i < 4 && L > 4; i++) ext[i] = (char)(bn[L - 4 + i] | 0x20);
            if (L > 4 && (!strcmp(ext, ".elf") || !strcmp(ext, ".dol")))
                snprintf(g_last_exe_file, sizeof g_last_exe_file, "%s", bn);
            if (L > 4 && !strcmp(ext, ".tgc")) { g_last_tgc_off = df->off; g_last_tgc_size = df->size; }
        }
    }
    return ok;
}


int dvd_file_bytes(const char *tail, u32 off, u32 n, unsigned char *out) {
    size_t tn = strlen(tail);
    for (int i = 0; i < nfiles; i++) {
        DiscFile *df = &files[i];
        if (!df->path) continue;
        size_t pn = strlen(df->path); if (tn > pn) continue;
        int same = 1;
        for (size_t k = 0; k < tn && same; k++) { char x = df->path[pn - tn + k], y = tail[k]; if (x == '\\') x = '/'; if (y == '\\') y = '/';
                                                  if ((x | 0x20) != (y | 0x20) && !(x == '/' && y == '/')) same = 0; }
        if (!same || !(pn == tn || df->path[pn - tn - 1] == '/' || df->path[pn - tn - 1] == '\\')) continue;
        if (off > df->size || n > df->size - off) return 0;
        FILE *fp = file_handle(df); if (!fp) return 0;
        fseek(fp, (long)(df->base + off), SEEK_SET);
        return fread(out, 1, n, fp) == n;
    }
    return 0;
}
int dvd_read_host(u32 off, u32 len, u8 *buf) { return disc_read(off, len, buf, 1, 0); }
int dvd_read_stream(u32 off, u32 len, u8 *buf) { return disc_read(off, len, buf, 2, 0); }


void dvd_read(u32 off, u32 len, u32 dst) {
    u8 *buf = malloc(len ? len : 1);
    disc_read(off, len, buf, 0, dst);
    { extern void bb_dvd_data(u32 off, u32 len, const u8 *buf) __attribute__((weak)); if (bb_dvd_data) bb_dvd_data(off, len, buf); }
    for (u32 i = 0; i < len; i++) wr8(dst + i, buf[i]);
    { void gx_ram_written(u32 addr, u32 len); gx_ram_written(dst, len); }
    free(buf);
}

void dvd_motor_stopped(void);
int g_di_cmd_error;
void dvd_command(u32 *regs) {
#define DR(o) regs[(o) >> 2]
    u32 cmd = DR(0x6008), a1 = DR(0x600C), a2 = DR(0x6010);
    u32 mar = DR(0x6014) | 0x80000000u, len = DR(0x6018);
    {   extern int g_di_cmd_error, g_di_cover_open;
        u32 op = cmd >> 24;
        if (g_di_cover_open && (op == 0xA8 || op == 0xAB || op == 0xE1)) { static unsigned nref; if (nref++ < 5) fprintf(stderr, "[dvd] command %08x refused: the disc cover is open\n", cmd);
                                                                            g_di_cmd_error = 1; DR(0x6018) = len; return; }
        if (op == 0xE0) { DR(0x6020) = g_di_cover_open ? 0x01023A00u : 0; return; }
    }
    switch (cmd >> 24) {
    case 0x12: {
        static const u8 info[32] = {0, 0, 0, 2, 0x20, 0x02, 0x04, 0x02, 0x61};
        for (int i = 0; i < 32 && i < (int)len; i++) wr8(mar + i, info[i]);
        DR(0x6018) = 0;
        break;
    }
    case 0xA8:
        if ((cmd & 0xFF) == 0x40) dvd_read(0, 0x20, mar);
        else dvd_read(a1 << 2, len, mar);
        DR(0x6018) = 0;
        break;
    case 0xAB: break;
    case 0xE0: DR(0x6020) = 0; break;
    case 0xE1: fprintf(stderr, "[dvd] audio stream play %08x offset %08x len %08x\n", cmd, a1 << 2, a2);
        { void dtk_command(u32 cmd, u32 offset, u32 length); dtk_command(cmd, a1 << 2, a2); }
        break;
    case 0xE2: { static int n; if (n++ < 5) fprintf(stderr, "[dvd] audio stream status %08x\n", cmd);
        u32 dtk_status(int sub, u32 aicr); DR(0x6020) = dtk_status((cmd >> 16) & 0xFF, regs[0x6C00 >> 2]); break; }
    case 0xE3: dvd_motor_stopped(); break;
    case 0xE4: fprintf(stderr, "[dvd] audio buffer config %08x\n", cmd); break;
    default:
        fprintf(stderr, "[dvd] unknown command %08x %08x %08x\n", cmd, a1, a2);
    }
}










typedef struct { DiscFile *files; int nfiles; u8 *sysimg; u32 sysimg_size; char root[1024], image[1024]; int image_files, loaded; } DiscSet;
static DiscSet dset[2];
static int dcur, dcount = -1;
int g_di_cover_open;
static int chg_stage; static u32 chg_at;
static char disc2_dir[1100];
int dvd_disc_count(void) {
    if (dcount < 0) {
        char p[1200]; snprintf(disc2_dir, sizeof disc2_dir, "%s", disc_dir0);
        char *sl = strrchr(disc2_dir, '/'), *bs = strrchr(disc2_dir, '\\'); if (bs > sl) sl = bs;
        if (sl) snprintf(sl + 1, sizeof disc2_dir - (size_t)(sl + 1 - disc2_dir), "vdisc2"); else snprintf(disc2_dir, sizeof disc2_dir, "vdisc2");
        const char *e = getenv("DISC2"); if (e && *e) snprintf(disc2_dir, sizeof disc2_dir, "%s", e);
        snprintf(p, sizeof p, "%s/disc.idx", disc2_dir);
        FILE *f = fopen(p, "r"); dcount = f ? 2 : 1; if (f) fclose(f);
        if (dcount == 2) fprintf(stderr, "[dvd] this game has a second disc: %s (changed when the game asks for it)\n", disc2_dir);
    }
    return dcount;
}
int dvd_current_disc(void) { return dcur; }
static void set_store(int k) {
    DiscSet *s = &dset[k]; s->files = files; s->nfiles = nfiles; s->sysimg = sysimg; s->sysimg_size = sysimg_size;
    snprintf(s->root, sizeof s->root, "%s", disc_root); snprintf(s->image, sizeof s->image, "%s", disc_image);
    s->image_files = g_dvd_image_files; s->loaded = 1;
}
static void set_load(int k) {
    DiscSet *s = &dset[k]; files = s->files; nfiles = s->nfiles; sysimg = s->sysimg; sysimg_size = s->sysimg_size;
    snprintf(disc_root, sizeof disc_root, "%s", s->root); snprintf(disc_image, sizeof disc_image, "%s", s->image);
    g_dvd_image_files = s->image_files;
}

void dvd_select(int k) {
    if (k == dcur || k < 0 || k > 1 || (k == 1 && dvd_disc_count() < 2)) return;
    for (int i = 0; i < nfiles; i++) close_one(&files[i]);
    route_w = 0;
    set_store(dcur);
    if (dset[k].loaded) set_load(k);
    else {
        char rt[1024] = "", p[1200];
        snprintf(p, sizeof p, "%s/root.txt", disc2_dir);
        FILE *rf = fopen(p, "r"); if (rf) { if (fgets(rt, sizeof rt, rf)) rt[strcspn(rt, "\r\n")] = 0; fclose(rf); }
        if (rt[0]) dvd_set_root(rt);
        files = 0; nfiles = 0; sysimg = 0; sysimg_size = 0; disc_image[0] = 0; g_dvd_image_files = 0;
        dvd_open(disc2_dir);
        set_store(k);
    }
    dcur = k;
    fprintf(stderr, "[dvd] disc %d is in the drive now (%s)\n", k + 1, disc_root);
}
void di_cover(int open) __attribute__((weak));
static void change_start(const char *why) {
    if (chg_stage || dvd_disc_count() < 2) return;
    { const char *e = getenv("DISC_AUTO_CHANGE"); if (e && atoi(e) == 0 && strcmp(why, "test") && strcmp(why, "you chose Change disc")) return; }
    extern u32 g_vi_fields;
    chg_stage = 1; chg_at = g_vi_fields + 30;
    fprintf(stderr, "[dvd] disc change: %s - the cover opens in 0.5 s, disc %d goes in 1 s later\n", why, 2 - dcur);
}
void dvd_motor_stopped(void) { change_start("the game stopped the motor (it asks for the other disc)"); }

int dvd_change_now(void) { if (chg_stage || dvd_disc_count() < 2) return 0; change_start("you chose Change disc"); return chg_stage != 0; }
void dvd_field(void) {
    extern u32 g_vi_fields;
    static long test_at = -2;
    if (test_at == -2) { const char *e = getenv("DISC_CHANGE_AT"); test_at = e && *e ? atol(e) : -1; }
    if (test_at >= 0 && g_vi_fields >= (u32)test_at) { test_at = -1; change_start("test"); }
    if (!chg_stage || g_vi_fields < chg_at) return;
    if (chg_stage == 1) { g_di_cover_open = 1; if (di_cover) di_cover(1); chg_stage = 2; chg_at = g_vi_fields + 60;
                          fprintf(stderr, "[dvd] the disc cover is open (disc %d out)\n", dcur + 1); }
    else { dvd_select(1 - dcur); g_di_cover_open = 0; if (di_cover) di_cover(0); chg_stage = 0;
           fprintf(stderr, "[dvd] the disc cover is closed with disc %d in\n", dcur + 1); }
}
void dvd_state_get(u32 *v) { v[0] = (u32)dcur; v[1] = (u32)chg_stage; v[2] = chg_at; v[3] = (u32)g_di_cover_open; }
void dvd_state_set(const u32 *v) { dvd_select((int)v[0]); chg_stage = (int)v[1]; chg_at = v[2]; g_di_cover_open = (int)v[3]; }
