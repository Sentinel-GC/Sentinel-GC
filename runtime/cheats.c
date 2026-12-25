













#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int rt_in_code(u32 addr);
typedef struct { char kind; u32 a, b; } CLine;
typedef struct { char name[96]; int first, n; int said, bad;
                 int on, want;
                 char when[24];
                 u32 *oa, *ov; unsigned char *os; int no, nocap;
                 int rec;
                 int toggle, pulse, pwait;

                 int gone;
                 u32 *ow;


                 struct KT *kt; int nkt;
                 int kdirty;
                 int autoon;
                 char group[40];
                 unsigned runs, held;
 } Code;
static CLine *lines; static int nlines, caplines;
static Code *codes; static int ncodes;
static unsigned char psize[1 << 12];
static unsigned char pdata[1 << 12];



static int cur_data;
static int loaded;
unsigned long long g_cheat_writes, g_cheat_skipped;

static void cl_add(char k, u32 a, u32 b, int sz) {
    if (nlines == caplines) { caplines = caplines ? caplines * 2 : 256; lines = realloc(lines, caplines * sizeof *lines); }
    if (nlines < (int)sizeof psize) psize[nlines] = (unsigned char)sz;
    lines[nlines++] = (CLine){k, a, b};
    if (ncodes) codes[ncodes - 1].n++;
}





typedef struct { int code; char path[160]; u32 off, n; unsigned char *b; } FPatch;
static FPatch *fpat; static int nfpat;
static void fpat_add(const char *path, u32 off, const char *hex) {
    size_t L = strlen(hex) / 2; if (!L || L > 4096) return;
    unsigned char *b = malloc(L); if (!b) return;
    for (size_t i = 0; i < L; i++) { unsigned v; if (sscanf(hex + 2 * i, "%2x", &v) != 1) { free(b); return; } b[i] = (unsigned char)v; }
    fpat = realloc(fpat, (nfpat + 1) * sizeof *fpat);
    FPatch *p = &fpat[nfpat++]; p->code = ncodes - 1; snprintf(p->path, sizeof p->path, "%s", path); p->off = off; p->n = (u32)L; p->b = b;
}
static int path_ends(const char *full, const char *tail) {
    size_t a = strlen(full), b = strlen(tail); if (b > a) return 0;
    for (size_t i = 0; i < b; i++) { char x = full[a - b + i], y = tail[i]; if (x == '\\') x = '/'; if (y == '\\') y = '/';
        if ((x | 0x20) != (y | 0x20) && !(x == '/' && y == '/')) return 0; }
    return a == b || full[a - b - 1] == '/' || full[a - b - 1] == '\\';
}
int cheats_count(void);
static int file_ends_nl(const char *path);

static void load(void);










typedef struct { int pi; u32 lo, hi; } FClus;
static FClus *fclus; static int nfclus, fclus_for = -1; static int *fpat_cl;
typedef struct { int path, cl; u32 lo, hi, gaddr; unsigned char *orig, *cur; } FRead;
enum { FREAD_MAX = 256 };
static FRead fread_r[FREAD_MAX]; static int nfread; static unsigned char *fpat_was; static int fpat_wasn;
static int file_need_locate;
static int (*file_src)(const char *tail, u32 off, u32 n, unsigned char *out);
void cheats_set_file_source(int (*f)(const char *, u32, u32, unsigned char *)) { file_src = f; }
extern u8 *g_mem;
static int path_cmp(const char *a, const char *b) {
    for (;; a++, b++) { int x = *a == '\\' ? '/' : *a | 0x20, y = *b == '\\' ? '/' : *b | 0x20;
                        if (x != y) return x < y ? -1 : 1; if (!*a) return 0; }
}
static int fclus_cmp(const void *x, const void *y) {
    const FPatch *a = &fpat[*(const int *)x], *b = &fpat[*(const int *)y];
    int c = path_cmp(a->path, b->path); return c ? c : a->off < b->off ? -1 : a->off > b->off;
}
static void file_clusters(void) {
    if (fclus_for == nfpat) return;
    free(fclus); free(fpat_cl); fclus = 0; fpat_cl = 0; nfclus = 0; fclus_for = nfpat;
    if (!nfpat) return;
    int *ix = malloc(sizeof(int) * (size_t)nfpat); fpat_cl = calloc((size_t)nfpat, sizeof(int)); fclus = malloc(sizeof(FClus) * (size_t)nfpat);
    if (!ix || !fpat_cl || !fclus) { free(ix); fclus_for = -1; return; }
    for (int i = 0; i < nfpat; i++) ix[i] = i;
    qsort(ix, (size_t)nfpat, sizeof(int), fclus_cmp);
    for (int j = 0; j < nfpat; j++) {
        FPatch *p = &fpat[ix[j]]; FClus *C = nfclus ? &fclus[nfclus - 1] : 0;
        if (!C || path_cmp(fpat[C->pi].path, p->path) || p->off > C->hi + 256 || C->hi - C->lo > (1u << 20)) {
            C = &fclus[nfclus++]; C->pi = ix[j]; C->lo = p->off; C->hi = p->off + p->n;
        } else if (p->off + p->n > C->hi) C->hi = p->off + p->n;
        fpat_cl[ix[j]] = nfclus - 1;
    }
    free(ix);
}
static void file_desired(int pi, u32 lo, u32 hi, const unsigned char *orig, unsigned char *out) {
    memcpy(out, orig, hi - lo);
    for (int i = 0; i < nfpat; i++) {
        FPatch *p = &fpat[i];
        if (p->code < 0 || p->code >= ncodes || !codes[p->code].on || codes[p->code].gone || path_cmp(fpat[pi].path, p->path)) continue;
        u32 a = p->off > lo ? p->off : lo, e1 = p->off + p->n, e = e1 < hi ? e1 : hi;
        if (a < e) memcpy(out + (a - lo), p->b + (a - p->off), e - a);
    }
}
static void fread_drop(int r) { free(fread_r[r].orig); free(fread_r[r].cur); fread_r[r] = fread_r[--nfread]; }


static void fread_add(int cl, int pi, u32 lo, u32 hi, u32 gaddr, const unsigned char *orig, const unsigned char *cur) {
    for (int r = 0; r < nfread; r++) if (fread_r[r].gaddr < gaddr + (hi - lo) && gaddr < fread_r[r].gaddr + (fread_r[r].hi - fread_r[r].lo)) fread_drop(r--);
    if (nfread == FREAD_MAX) fread_drop(0);
    FRead *R = &fread_r[nfread];
    R->orig = malloc(hi - lo); R->cur = malloc(hi - lo);
    if (!R->orig || !R->cur) { free(R->orig); free(R->cur); return; }
    memcpy(R->orig, orig, hi - lo);
    R->path = pi; R->cl = cl; R->lo = lo; R->hi = hi; R->gaddr = gaddr; nfread++;
    if (cur) memcpy(R->cur, cur, hi - lo); else file_desired(pi, lo, hi, R->orig, R->cur);
}
static u32 file_dst;
void cheats_file_dst(u32 gdst) { file_dst = gdst; }
static void file_remember(const char *path, u32 foff, const unsigned char *buf, u32 n) {
    u32 g0 = file_dst ? 0x80000000u | (file_dst & 0x01FFFFFFu) : 0;
    if (!g_mem || !g0 || g0 + n > 0x81800000u) return;
    file_clusters();
    for (int c = 0; c < nfclus; c++) {
        FClus *C = &fclus[c];
        if (!path_ends(path, fpat[C->pi].path)) continue;
        u32 lo = C->lo > foff ? C->lo : foff, e2 = foff + n, hi = C->hi < e2 ? C->hi : e2;
        if (lo < hi) fread_add(c, C->pi, lo, hi, g0 + (lo - foff), buf + (lo - foff), 0);
    }
}
static const unsigned char *bytes_find(const unsigned char *h, size_t hn, const unsigned char *nd, size_t nn) {
    if (nn < 2 || hn < nn) return 0;
    size_t skip[256]; for (int i = 0; i < 256; i++) skip[i] = nn;
    for (size_t i = 0; i + 1 < nn; i++) skip[nd[i]] = nn - 1 - i;
    for (size_t i = 0; i + nn <= hn; i += skip[h[i + nn - 1]]) if (h[i + nn - 1] == nd[nn - 1] && !memcmp(h + i, nd, nn)) return h + i;
    return 0;
}


static int file_locate(void) {
    if (!file_src || !g_mem || !nfpat) return 0;
    file_clusters();
    unsigned char *want = calloc((size_t)nfclus + 1, 1); int added = 0, tried = 0;
    if (!want || !fpat_cl) { free(want); return 0; }
    for (int i = 0; i < nfpat; i++) { int k = fpat[i].code;
        if (k >= 0 && k < ncodes && !codes[k].gone && (codes[k].on || (k < fpat_wasn && fpat_was[k]))) want[fpat_cl[i]] = 1; }
    for (int r = 0; r < nfread; r++) want[fread_r[r].cl] = 0;
    for (int c = 0; c < nfclus && tried < 64; c++) {
        if (!want[c]) continue;
        tried++;
        FClus *C = &fclus[c]; u32 n = C->hi - C->lo, pre = C->lo < 32 ? C->lo : 32, nl = pre + n + 32;
        unsigned char *nd = malloc(nl), *ds = malloc(nl);
        if (nd && ds) {
            int ok = file_src(fpat[C->pi].path, C->lo - pre, nl, nd);
            if (!ok) { pre = 0; nl = n; ok = file_src(fpat[C->pi].path, C->lo, n, nd); }
            if (ok && nl >= 48) {
                memcpy(ds, nd, nl); file_desired(C->pi, C->lo, C->hi, nd + pre, ds + pre);
                int same = !memcmp(nd, ds, nl), found = 0;
                for (int pass = 0; pass < (same ? 1 : 2) && !found; pass++) {
                    const unsigned char *needle = pass ? ds : nd, *q, *at = g_mem, *end = g_mem + 0x01800000u;
                    while (found < 4 && (q = bytes_find(at, (size_t)(end - at), needle, nl))) {
                        u32 ga = 0x80000000u + (u32)(q - g_mem) + pre;
                        fread_add(c, C->pi, C->lo, C->hi, ga, nd + pre, needle + pre);
                        fprintf(stderr, "[codes] %s: its data found in memory at %08x (%u bytes%s)\n", fpat[C->pi].path, ga, n, pass ? ", already changed" : "");
                        found++; added++; at = q + nl;
                    }
                }
                if (!found) fprintf(stderr, "[codes] %s +%x: not in memory as the file has it - the cheat takes effect when the game reads the file again\n", fpat[C->pi].path, C->lo);
            }
        }
        free(nd); free(ds);
    }
    free(want);
    return added;
}
static void file_live(void) {
    if (!nfpat) return;
    if (fpat_wasn < ncodes) {
        unsigned char *w = realloc(fpat_was, (size_t)ncodes + 1); if (!w) return;
        for (int k = fpat_wasn; k < ncodes; k++) w[k] = (unsigned char)codes[k].on;
        int first = !fpat_was; fpat_was = w; fpat_wasn = ncodes; if (first && !file_need_locate) return;
    }
    int changed = 0;
    for (int i = 0; i < nfpat; i++) { int k = fpat[i].code; if (k >= 0 && k < ncodes && fpat_was[k] != (unsigned char)codes[k].on) changed = 1; }
    if (!changed && !file_need_locate) return;
    file_need_locate = 0;
    file_locate();
    for (int k = 0; k < ncodes; k++) fpat_was[k] = (unsigned char)codes[k].on;
    for (int r = 0; r < nfread; r++) {
        FRead *R = &fread_r[r]; u32 n = R->hi - R->lo; unsigned char *now = g_mem + (R->gaddr - 0x80000000u);
        if (memcmp(now, R->cur, n)) {
            fprintf(stderr, "[codes] %s at %08x: the game has changed that memory - the switch takes effect when it reads the file again\n",
                    fpat[R->path].path, R->gaddr);
            fread_drop(r--); continue;
        }
        unsigned char *want = malloc(n); if (!want) continue;
        file_desired(R->path, R->lo, R->hi, R->orig, want);
        if (memcmp(want, R->cur, n)) {
            memcpy(R->cur, want, n); memcpy(now, want, n);
            { extern unsigned g_vi_fields; fprintf(stderr, "[codes] %s: the switch reached the copy in memory (%08x, %u bytes) at VI field %u\n",
                                                   fpat[R->path].path, R->gaddr, n, g_vi_fields); }
        }
        free(want);
    }
}
void cheats_file_read(const char *path, u32 foff, unsigned char *buf, u32 n) {
    if (!loaded) load();
    if (!nfpat) return;
    file_remember(path, foff, buf, n);
    for (int i = 0; i < nfpat; i++) {
        FPatch *p = &fpat[i];
        if (p->code < 0 || p->code >= ncodes || !codes[p->code].on || codes[p->code].gone || !path_ends(path, p->path)) continue;
        u32 a = p->off > foff ? p->off : foff, e1 = p->off + p->n, e2 = foff + n, e = e1 < e2 ? e1 : e2;
        if (a >= e) continue;
        memcpy(buf + (a - foff), p->b + (a - p->off), e - a);
        if (!codes[p->code].said++) fprintf(stderr, "[codes] %s: active (the game read %s)\n", codes[p->code].name, p->path);
    }
}





typedef struct { int k, d, x; char name[96]; } Need;
static Need *needs; static int nneeds, needs_resolved, excl_last = -1;
static void need_add(int k, const char *name, int x) {
    Need *n = realloc(needs, (size_t)(nneeds + 1) * sizeof *needs); if (!n) return;
    needs = n; needs[nneeds].k = k; needs[nneeds].d = -1; needs[nneeds].x = x;
    snprintf(needs[nneeds].name, sizeof needs[nneeds].name, "%s", name);
    char *e = needs[nneeds].name + strlen(needs[nneeds].name); while (e > needs[nneeds].name && (e[-1] == ' ' || e[-1] == '\t')) *--e = 0;
    nneeds++; needs_resolved = 0;
}
static void needs_resolve(void) {
    if (needs_resolved) return;
    needs_resolved = 1;
    for (int i = 0; i < nneeds; i++) {
        needs[i].d = -1;
        for (int j = 0; j < ncodes; j++) if (j != needs[i].k && !codes[j].gone && !strcmp(codes[j].name, needs[i].name)) { needs[i].d = j; break; }
        if (needs[i].d < 0 && needs[i].k >= 0 && needs[i].k < ncodes)
            fprintf(stderr, "[codes] %s: %s \"%s\", which is not in the list - left out\n", codes[needs[i].k].name, needs[i].x ? "excludes" : "needs", needs[i].name);
    }
}
int cheats_is_on(int k);
static int need_by_other(int d, int except) {
    for (int i = 0; i < nneeds; i++) if (!needs[i].x && needs[i].d == d && needs[i].k != except && needs[i].k >= 0 && needs[i].k < ncodes && cheats_is_on(needs[i].k)) return needs[i].k + 1;
    return 0;
}
static void need_off(int k, int depth) {
    if (depth > 8) return;
    for (int i = 0; i < nneeds; i++) { int d = needs[i].d;
        if (needs[i].x || needs[i].k != k || d < 0 || !codes[d].autoon || !cheats_is_on(d) || need_by_other(d, k)) continue;
        codes[d].want = 0; codes[d].autoon = 0;
        need_off(d, depth + 1); }
}



static void excl_apply(int k) {
    for (int i = 0; i < nneeds; i++) { int d = needs[i].d;
        if (!needs[i].x || needs[i].k != k || d < 0 || !cheats_is_on(d)) continue;
        codes[d].want = 0; codes[d].autoon = 0; excl_last = d;
        need_off(d, 0); }
}
static void need_on(int k, int depth) {
    if (depth > 8) return;
    for (int i = 0; i < nneeds; i++) { int d = needs[i].d;
        if (needs[i].x || needs[i].k != k || d < 0 || codes[d].gone) continue;
        if (!cheats_is_on(d)) { codes[d].want = 1; codes[d].autoon = 1; excl_apply(d); }
        need_on(d, depth + 1); }
}
int cheats_need_count(int k) { needs_resolve(); int n = 0; for (int i = 0; i < nneeds; i++) n += !needs[i].x && needs[i].k == k && needs[i].d >= 0; return n; }
const char *cheats_excluded_last(void) { return excl_last >= 0 && excl_last < ncodes ? codes[excl_last].name : 0; }
const char *cheats_needed_by(int k) { needs_resolve(); int j = (k >= 0 && k < ncodes) ? need_by_other(k, -1) : 0; return j ? codes[j - 1].name : 0; }



static int player_base(const char *nm, char *base, size_t bn) {
    const char *d = 0; for (const char *q = strstr(nm, " - "); q; q = strstr(q + 3, " - ")) d = q;
    if (!d) return 0;
    const char *sfx = d + 3;
    if (strcmp(sfx, "Everyone") && !(!strncmp(sfx, "Player ", 7) && sfx[7] >= '1' && sfx[7] <= '4' && !sfx[8])) return 0;
    snprintf(base, bn, "%.*s", (int)(d - nm), nm);
    return 1;
}
static void auto_groups(void) {
    for (int i = 0; i < ncodes; i++) {
        char base[96], b2[96]; int n = 0;
        if (codes[i].group[0] || codes[i].gone || !player_base(codes[i].name, base, sizeof base)) continue;
        for (int pass = 0; pass < 2; pass++)
            for (int j = 0; j < ncodes; j++) {
                if (codes[j].group[0] || codes[j].gone) continue;
                if (player_base(codes[j].name, b2, sizeof b2) ? strcmp(b2, base) : strcmp(codes[j].name, base)) continue;
                if (!pass) n++; else if (n >= 2) snprintf(codes[j].group, sizeof codes[j].group, "%s", base);
            }
    }
}






static char rr_codes[1100], rr_codeson[1100];
static const char *rr_codes_base(const char *r, char *out, int n) {
    snprintf(out, n, "%s", r); char *s = strstr(out, ".rec.seg"); if (s) s[4] = 0; return out;
}
static void rr_codes_keep(const char *p) {
    const char *rec = getenv("REC"); if (!rec || !*rec || !p) return;
    char b[1024], o[1100]; rr_codes_base(rec, b, sizeof b);
    snprintf(o, sizeof o, "%s.codes", b);
    if (strcmp(o, p)) { FILE *i = fopen(p, "rb"), *w = i ? fopen(o, "wb") : NULL; char t[8192]; size_t n;
        if (i && w) while ((n = fread(t, 1, sizeof t, i)) > 0) fwrite(t, 1, n, w);
        if (w) fclose(w); if (i) fclose(i); }
    snprintf(o, sizeof o, "%s.codeson", b);
    FILE *w = fopen(o, "w"); if (!w) return;
    for (int i = 0; i < ncodes; i++) if (codes[i].on) fprintf(w, "%s\n", codes[i].name);
    fclose(w);
}
int cheats_at_boot(void) {

    const char *p = getenv("CODES_FILE"); if (p && *p) return 1;
    const char *r = getenv("REPLAY"); if (!r || !*r) return 0;
    char b[1024], o[1100]; rr_codes_base(r, b, sizeof b); snprintf(o, sizeof o, "%s.codes", b);
    FILE *t = fopen(o, "rb"); if (t) fclose(t); return t != NULL;
}
static void load(void) {
    loaded = 1;
    const char *p = getenv("CODES_FILE");
    const char *on = getenv("CHEATS_ON");
    { const char *r = getenv("REPLAY"); char b[1024];
      if (r && *r) { rr_codes_base(r, b, sizeof b); snprintf(rr_codes, sizeof rr_codes, "%s.codes", b);
          FILE *t = fopen(rr_codes, "rb");
          if (t) { fclose(t); p = rr_codes; snprintf(rr_codeson, sizeof rr_codeson, "%s.codeson", b); on = rr_codeson;
                   fprintf(stderr, "[codes] the recording's own codes: %s\n", rr_codes); } } }
    if (!p || !*p) return;
    FILE *f = fopen(p, "r");
    if (!f) { fprintf(stderr, "[codes] cannot open CODES_FILE %s\n", p); return; }
    static char buf[8448];

    while (fgets(buf, sizeof buf, f)) {
        if (!strchr(buf, '\n') && !feof(f)) {
            fprintf(stderr, "[codes] a line longer than %d characters in %s was left out\n", (int)sizeof buf - 2, p);
            int ch; while ((ch = fgetc(f)) != EOF && ch != '\n') { }
            continue;
        }
        char *s = buf; while (*s == ' ' || *s == '\t') s++;
        s[strcspn(s, "\r\n")] = 0;
        if (*s == '$') {
            codes = realloc(codes, (ncodes + 1) * sizeof *codes);
            memset(&codes[ncodes], 0, sizeof *codes);
            snprintf(codes[ncodes].name, sizeof codes[ncodes].name, "%s", s + 1);
            {
                char *b = strchr(codes[ncodes].name, '{'), *e = b ? strchr(b, '}') : 0;
                if (b && e) { *e = 0; snprintf(codes[ncodes].when, sizeof codes[ncodes].when, "%s", b + 1);
                              while (b > codes[ncodes].name && b[-1] == ' ') b--; *b = 0; }
                codes[ncodes].toggle = !strcmp(codes[ncodes].when, "game cheat");
            }
            codes[ncodes].first = nlines; codes[ncodes].on = 1; codes[ncodes].want = -1; ncodes++;
            continue;
        }
        unsigned a, b; char t[16];
        if (!ncodes) continue;
        if (sscanf(s, "AR %x %x", &a, &b) == 2) cl_add('A', a, b, 0);
        else if (sscanf(s, "DATA AR %x %x", &a, &b) == 2) { if (nlines < (int)sizeof pdata) pdata[nlines] = 1; cl_add('A', a, b, 0); }
        else if (sscanf(s, "GECKO %x %x", &a, &b) == 2) cl_add('G', a, b, 0);
        else if (sscanf(s, "PATCH %x %15s %x", &a, t, &b) == 3)
            cl_add('P', a, b, !strcmp(t, "byte") ? 1 : !strcmp(t, "word") ? 2 : 4);
        else if (!strncmp(s, "KEEP ", 5)) {
            unsigned sz, v; if (sscanf(s + 5, "%x %u %u", &a, &sz, &v) == 3) {
                cl_add('K', (a & 0x01FFFFFFu) | (sz == 1 ? 0u : sz == 2 ? 1u : 2u) << 25 | (strstr(s, " FLOAT") ? 1u << 27 : 0) | (strstr(s, " FULL") ? 1u << 28 : 0), v, 0); } }
        else if (!strncmp(s, "PATH ", 5)) {
            unsigned S, o1, o2; int nn = sscanf(s + 5, "%x %x %x", &S, &o1, &o2);
            if (nn >= 2) cl_add('Q', (S & 0x01FFFFFFu) | (nn == 3 ? 2u << 28 : 1u << 28), (o1 & 0xFFFF) | (nn == 3 ? (o2 & 0xFFFF) << 16 : 0), 0); }
        else if (sscanf(s, "MSNOW %u", &a) == 1) cl_add('G', 0xF8000000u | (a & 15), 0, 0);
        else if (!strncmp(s, "GROUP ", 6)) {
            snprintf(codes[ncodes - 1].group, sizeof codes[ncodes - 1].group, "%s", s + 6);
            char *e = codes[ncodes - 1].group + strlen(codes[ncodes - 1].group); while (e > codes[ncodes - 1].group && (e[-1] == ' ' || e[-1] == '\t')) *--e = 0; }
        else if (!strncmp(s, "NEEDS ", 6)) need_add(ncodes - 1, s + 6, 0);
        else if (!strncmp(s, "EXCLUDES ", 9)) need_add(ncodes - 1, s + 9, 1);
        else if (!strncmp(s, "FILE ", 5)) {
            char fp[160], hx[8200]; unsigned o;
            if (sscanf(s + 5, "%159s %x %8199s", fp, &o, hx) == 3) fpat_add(fp, o, hx);
        }
    }
    fclose(f);


    for (int k = 0; k < ncodes; k++) {
        Code *c = &codes[k]; CLine *L = c->n == 1 ? &lines[c->first] : 0;
        if (!L || L->kind != 'A' || strncmp(c->name, "Found by you: ", 14) || (L->a >> 27 & 7) || (L->a >> 30)) continue;
        u32 sc = L->a >> 25 & 3, v = L->b, isf = 0;
        if (sc == 2 && strstr(c->name, ".0")) { float fv; memcpy(&fv, &v, 4); v = fv > 0 ? (u32)(fv + 0.5f) : 0; isf = 1; }
        else if (sc == 0) v &= 0xFF; else if (sc == 1) v &= 0xFFFF;
        L->kind = 'K'; L->a = (L->a & 0x01FFFFFFu) | sc << 25 | isf << 27; L->b = v;
    }


    if (on && *on) {
        for (int i = 0; i < ncodes; i++) codes[i].on = 0;
        FILE *g = fopen(on, "r"); char ln[160];
        while (g && fgets(ln, sizeof ln, g)) { ln[strcspn(ln, "\r\n")] = 0; for (int i = 0; i < ncodes; i++) if (!strcmp(codes[i].name, ln)) codes[i].on = 1; }
        if (g) fclose(g);
        needs_resolve();
        for (int pass = 0; pass < 8; pass++) for (int i = 0; i < nneeds; i++) { int d = needs[i].d, k = needs[i].k;
            if (needs[i].x) continue;
            if (d >= 0 && k >= 0 && k < ncodes && codes[k].on && !codes[d].on) { codes[d].on = 1; codes[d].autoon = 1; } }
    }
    auto_groups();
    for (int i = 0; i < ncodes; i++) if (codes[i].toggle && codes[i].on) codes[i].pulse = 1;
    int non = 0; for (int i = 0; i < ncodes; i++) non += codes[i].on;
    fprintf(stderr, "[codes] %d code(s) from %s, %d on, applied every field:", ncodes, p, non);
    for (int i = 0; i < ncodes; i++) fprintf(stderr, "%s %s%s", i ? ";" : "", codes[i].name, codes[i].on ? "" : " (off)");
    fprintf(stderr, "\n");
    rr_codes_keep(p);
}
static Code *cur_code;
static int keep_orig(u32 a, int size) {
    Code *c = cur_code; if (!c || c->kt) return -1;
    for (int i = 0; i < c->no; i++) if (c->oa[i] == a && c->os[i] == size) return i;
    if (c->no == c->nocap) { if (c->nocap >= 4096) return -1; c->nocap = c->nocap ? c->nocap * 2 : 16;
        c->oa = realloc(c->oa, c->nocap * sizeof *c->oa); c->ov = realloc(c->ov, c->nocap * sizeof *c->ov); c->os = realloc(c->os, c->nocap);
        c->ow = realloc(c->ow, c->nocap * sizeof *c->ow); }
    c->oa[c->no] = a; c->os[c->no] = (unsigned char)size; c->ov[c->no] = size == 1 ? rd8(a) : size == 2 ? rd16(a) : rd32(a);
    return c->no++;
}

static int ram(u32 a) { a |= 0x80000000u; return a >= 0x80000000u && a < 0x81800000u; }
static int code_write(Code *c, u32 a) {
    if (cur_data || !rt_in_code(a | 0x80000000u)) return 0;
    if (!c->bad++) fprintf(stderr, "[codes] %s: writes into the game's code at %08x - a recompiled game needs a build with this "
                           "patch (skipped)\n", c->name, a | 0x80000000u);
    g_cheat_skipped++;
    return 1;
}
static void w8(Code *c, u32 a, u32 v) { a |= 0x80000000u; if (!ram(a) || code_write(c, a)) return; int i = keep_orig(a, 1); if (c->runs > 1 && rd8(a) != (u8)v) c->held++; wr8(a, (u8)v); if (i >= 0) c->ow[i] = (u8)v; g_cheat_writes++; }
static void w16(Code *c, u32 a, u32 v) { a |= 0x80000000u; if (!ram(a) || code_write(c, a)) return; int i = keep_orig(a, 2); if (c->runs > 1 && rd16(a) != (u16)v) c->held++; wr16(a, (u16)v); if (i >= 0) c->ow[i] = (u16)v; g_cheat_writes++; }
static void w32(Code *c, u32 a, u32 v) { a |= 0x80000000u; if (!ram(a) || code_write(c, a)) return; int i = keep_orig(a, 4); if (c->runs > 1 && rd32(a) != v) c->held++; wr32(a, v); if (i >= 0) c->ow[i] = v; g_cheat_writes++; }
static u32 rd(u32 a, int size) { a |= 0x80000000u; if (!ram(a)) return 0; return size == 0 ? rd8(a) : size == 1 ? rd16(a) : rd32(a); }


static void run_ar(Code *c) {
    int skip = 0;
    for (int i = c->first; i < c->first + c->n; i++) {
        CLine *L = &lines[i];
        if (L->kind != 'A') continue;
        cur_data = i < (int)sizeof pdata && pdata[i];
        u32 addr = L->a, val = L->b;
        if (skip == -2) return;
        if (skip == -1) { if (addr == 0 && val == 0x40000000u) skip = 0; continue; }
        if (skip > 0) { skip--; continue; }
        if (addr == 0) {
            u32 z = val >> 29;
            if (z == 0) return;
            if (z == 2) { skip = 0; continue; }
            if (z == 4 && i + 1 < c->first + c->n) {
                CLine *N = &lines[++i];
                u32 a = N->a & 0x01FFFFFFu, v = N->b; int size = (N->a >> 25) & 3;
                s32 inc = (s32)(int8_t)(val & 0xFF); int cnt = (val >> 8) & 0xFF; s32 ainc = (s16)((val >> 16) & 0xFFFF);
                (void)size;
                for (int k = 0; k < cnt; k++) {
                    if (size == 0) w8(c, a, v); else if (size == 1) w16(c, a, v); else w32(c, a, v);
                    a += (u32)(ainc * (size == 0 ? 1 : size == 1 ? 2 : 4)); v += (u32)inc;
                }
            }
            continue;
        }
        u32 a = addr & 0x01FFFFFFu; int size = (addr >> 25) & 3, type = (addr >> 27) & 7, sub = (addr >> 30) & 3;
        if (type == 0) {
            if (sub == 0) {
                if (size == 0) for (u32 k = 0; k <= (val >> 8); k++) w8(c, a + k, val & 0xFF);
                else if (size == 1) for (u32 k = 0; k <= (val >> 16); k++) w16(c, a + 2 * k, val & 0xFFFF);
                else w32(c, a, val);
            } else if (sub == 1) {
                u32 p = rd(a, 2);
                if (size == 0) w8(c, p + (val >> 8), val & 0xFF);
                else if (size == 1) w16(c, p + (val >> 16) * 2, val & 0xFFFF);
                else w32(c, p, val);
            } else if (sub == 2) {
                if (size == 0) w8(c, a, rd(a, 0) + val);
                else if (size == 1) w16(c, a, rd(a, 1) + val);
                else if (size == 2) w32(c, a, rd(a, 2) + val);
                else { u32 f = rd(a, 2); float x; memcpy(&x, &f, 4); x += (float)val; memcpy(&f, &x, 4); w32(c, a, f); }
            }
            continue;
        }
        u32 cur = rd(a, size > 2 ? 2 : size), want = size == 0 ? (val & 0xFF) : size == 1 ? (val & 0xFFFF) : val;
        int ok;
        switch (type) {
        case 1: ok = cur == want; break;
        case 2: ok = cur != want; break;
        case 3: ok = size == 0 ? (int8_t)cur < (int8_t)want : size == 1 ? (int16_t)cur < (int16_t)want : (s32)cur < (s32)want; break;
        case 4: ok = size == 0 ? (int8_t)cur > (int8_t)want : size == 1 ? (int16_t)cur > (int16_t)want : (s32)cur > (s32)want; break;
        case 5: ok = cur < want; break;
        case 6: ok = cur > want; break;
        default: ok = (cur & want) != 0; break;
        }
        if (!ok) skip = sub == 0 ? 1 : sub == 1 ? 2 : sub == 2 ? -1 : -2;
    }
}










#define C0_BASE 0x80002800u
#define C0_SIZE 0x400u
#define C0_STACK 0x80002FF0u
#define C0_BUDGET 200000u
static int gecko_c0(Code *c, const CLine *L, u32 n) {
    static u32 used; static Code *owner[64]; static u32 at[64]; static int nown; static unsigned char dead[64];
    int k; for (k = 0; k < nown && owner[k] != c; k++) ;
    if (k == nown) {
        if (nown == 64 || used + 8 * n > C0_SIZE) {
            if (!c->bad++) fprintf(stderr, "[codes] %s: no room left for its code (C0) - skipped\n", c->name);
            return 0;
        }
        owner[nown] = c; at[nown++] = C0_BASE + used; used += 8 * n;
    }
    if (dead[k]) return 0;
    u32 pc = at[k];
    for (u32 j = 0; j < n; j++) {
        if (rd32(pc + 8 * j) != L[j].a) wr32(pc + 8 * j, L[j].a);
        if (rd32(pc + 8 * j + 4) != L[j].b) wr32(pc + 8 * j + 4, L[j].b);
    }
    int interp_cheat_call(u32 pc, u32 stack, unsigned budget) __attribute__((weak));
    if (!interp_cheat_call) return 0;
    if (!interp_cheat_call(pc, C0_STACK, C0_BUDGET)) {
        fprintf(stderr, "[codes] %s: its code (C0) ran %u instructions without returning - switched off\n", c->name, C0_BUDGET);
        dead[k] = 1; return 0;
    }
    return 1;
}





static void run_gecko(Code *c) {
    int depth = 0, off = 0;
    u32 ba = 0x80000000u, po = 0x80000000u, gr[16] = {0};
    for (int i = c->first; i < c->first + c->n; i++) {
        CLine *L = &lines[i];
        if (L->kind != 'G') continue;
        u32 x = L->a, y = L->b, t = x >> 24, ad = (x & 0x01FFFFFFu) + ((t & 0x10) ? po : ba);
        int ct = t & 0xEE;
        if (ct == 0xE0) { depth = off = 0; ba = 0x80000000u; po = 0x80000000u; continue; }
        if (ct == 0xE2) {
            int n = (int)(x & 0xFF); if (!n) n = 1;
            depth -= n; if (depth < 0) depth = 0;
            if (off > depth) off = 0;
            continue;
        }
        if (ct >= 0x20 && ct <= 0x2E) {
            if ((x & 1) && depth) { depth--; if (off > depth) off = 0; }
            depth++;
            if (off) continue;
            u32 a = (x & 0x01FFFFFEu) + ((t & 0x10) ? po : ba), cur, v;
            int ok;
            if (ct <= 0x26) { cur = rd(a, 2); v = y;
                ok = ct == 0x20 ? cur == v : ct == 0x22 ? cur != v : ct == 0x24 ? cur > v : cur < v; }
            else { u32 m = ~(y >> 16) & 0xFFFF; cur = rd(a, 1) & m; v = y & 0xFFFF & m;
                ok = ct == 0x28 ? cur == v : ct == 0x2A ? cur != v : ct == 0x2C ? cur > v : cur < v; }
            if (!ok) off = depth;
            continue;
        }
        if (ct == 0xCE) {
            if ((x & 1) && depth) { depth--; if (off > depth) off = 0; }
            depth++;
            if (off) continue;
            u32 r = (t & 0x10) ? po : ba;
            if (!(r >= (y & 0xFFFF0000u) && r < (y << 16))) off = depth;
            continue;
        }
        if (off) continue;
        if (t == 0xF8) {

            u64 rt_tb_last(void); u32 bus = rd(0x800000F8u, 2); u32 per = bus >= 4000 ? bus / 4000 : 40500;
            gr[x & 15] = (u32)(rt_tb_last() / per); continue;
        }
        if (ct >= 0x80 && ct <= 0x88) {
            int N = (int)(x & 15), U = (int)(x >> 20 & 15), Y = (int)(x >> 16 & 15);
            u32 base = (t & 0x10) || (Y & 1) ? po : ba;
            static const int usz[3] = {1, 2, 4};
            if (ct == 0x80) { gr[N] = (x & 0x00100000u) ? y + base : y; continue; }
            if (ct == 0x82 && U <= 2) { u32 a = (Y & 1) ? y + base : y;
                gr[N] = rd(a, U == 0 ? 0 : U == 1 ? 1 : 2); continue; }
            if (ct == 0x84 && U <= 2) { u32 a = (Y & 1) ? y + base : y; int rep = (int)(x >> 4 & 0xFFF) + 1;
                for (int r = 0; r < rep; r++, a += (u32)usz[U]) { if (U == 0) w8(c, a, gr[N]); else if (U == 1) w16(c, a, gr[N]); else w32(c, a, gr[N]); }
                continue; }
            if ((ct == 0x86 && !Y) || ct == 0x88) {
                u32 v = ct == 0x86 ? y : gr[y & 15], r = gr[N]; int T = U; float fa, fb;
                switch (T) {
                case 0: r += v; break; case 1: r *= v; break; case 2: r |= v; break; case 3: r &= v; break; case 4: r ^= v; break;
                case 5: r = v >= 32 ? 0 : r << v; break; case 6: r = v >= 32 ? 0 : r >> v; break;
                case 7: v &= 31; r = v ? (r << v) | (r >> (32 - v)) : r; break; case 8: r = (u32)((int32_t)r >> (v >= 32 ? 31 : v)); break;
                case 9: case 10: memcpy(&fa, &r, 4); memcpy(&fb, &v, 4); fa = T == 9 ? fa + fb : fa * fb; memcpy(&r, &fa, 4); break;
                default: goto unsup;
                }
                gr[N] = r; continue;
            }
          unsup:
            if (!c->bad++) fprintf(stderr, "[codes] %s: Gecko register code %02X %08X is not supported by Sentinel - skipped\n", c->name, t, x);
            g_cheat_skipped++;
            return;
        }
        if ((t & 0xE0) == 0x40) {
            int op = t & 0x06; u32 *reg = (t & 0x08) ? &po : &ba;
            u32 a = y;
            if (x & 0x00010000u) a += (t & 0x10) ? po : ba;
            if (x & 0x00001000u || op == 6) {
                if (!c->bad++) fprintf(stderr, "[codes] %s: Gecko code type %02X with %s is not supported by Sentinel - skipped\n", c->name,
                                       t, op == 6 ? "the code's own address" : "a gecko register");
                g_cheat_skipped++;
                return;
            }
            if (op == 0) {
                u32 v = (a >= 0x80000000u && a < 0x81800000u) ? rd32(a) : 0;
                *reg = (x & 0x00100000u) ? *reg + v : v;
            } else if (op == 2) *reg = (x & 0x00100000u) ? *reg + a : a;
            else w32(c, a, *reg);
            continue;
        }
        switch (ct) {
        case 0x00: for (u32 k = 0; k <= (y >> 16); k++) w8(c, ad + k, y & 0xFF); break;
        case 0x02: for (u32 k = 0; k <= (y >> 16); k++) w16(c, ad + 2 * k, y & 0xFFFF); break;
        case 0x04: w32(c, ad, y); break;
        case 0x06: {
            u32 n = y;
            for (u32 k = 0; k < n && i + 1 < c->first + c->n; k += 8) {
                CLine *N = &lines[++i];
                for (int b = 0; b < 8 && k + (u32)b < n; b++) w8(c, ad + k + (u32)b, (b < 4 ? N->a >> (24 - 8 * b) : N->b >> (24 - 8 * (b - 4))) & 0xFF);
            }
            break;
        }
        case 0xF0: return;
        case 0xC0: {
            u32 n = y; int last = c->first + c->n - 1;
            if (n == 0 || i + (int)n > last || !gecko_c0(c, &lines[i + 1], n)) { g_cheat_skipped++; return; }
            i += (int)n; break;
        }
        default:
            if (!c->bad++) fprintf(stderr, "[codes] %s: Gecko code type %02X is not supported by Sentinel (%s) - skipped\n", c->name,
                                   t & 0xFE, ct == 0xC2 ? "inserts assembly into the game's code: needs a build with it" : "unknown");
            g_cheat_skipped++;
            return;
        }
    }
}



















u32 g_static_end;
#define KP_MAX 1024

typedef struct { u32 s; u16 o1, o2; u8 lv, dead; int score; } KPath;
typedef struct KT { u32 addr, val, cur, best; u8 size, isf, full, drop, waiting; int np, npcap; KPath *p;
                    unsigned runs, held; u32 last; } KT;
typedef struct { u32 a; long w; } KVote;
static int kv_cmp(const void *x, const void *y) { u32 a = ((const KVote *)x)->a, b = ((const KVote *)y)->a; return a < b ? -1 : a > b; }
static u32 static_end(void) { return g_static_end > 0x80003000u && g_static_end < 0x81800000u ? g_static_end : 0x80500000u; }
static int gptr(u32 x) { return x >= 0x80000000u && x < 0x81800000u; }
static u32 kp_follow(const KPath *p) {
    u32 a = rd32(p->s); if (!gptr(a)) return 0;
    if (p->lv == 1) return a + p->o1;
    u32 q = a + p->o1; if (!gptr(q) || (q & 3)) return 0;
    u32 b = rd32(q); if (!gptr(b)) return 0;
    return b + p->o2;
}
static u32 kt_read(u32 a, int size) { return size == 1 ? rd8(a) : size == 2 ? rd16(a) : rd32(a); }

static int kt_plausible(const KT *t, u32 a) {
    if (!gptr(a) || (a & (t->size - 1))) return 0;
    u32 now = kt_read(a, t->size);
    if (t->size == 4 && gptr(now)) return 0;
    if (t->isf) { float f; memcpy(&f, &now, 4); return f == f && f > -1e7f && f < 1e7f && (f == 0 || f > 1e-4f || f < -1e-4f); }
    if (t->size == 4 && now > 0x00FFFFFFu) return 0;
    u32 v = t->full ? (t->best > t->val ? t->best : t->val) : t->val, lim = v * 4 + 1000;
    if (t->size == 1) lim = 0xFF; else if (t->size == 2 && lim > 0xFFFF) lim = 0xFFFF;
    return now <= lim;
}
static void kt_build(Code *c) {
    int nk = 0;
    for (int i = c->first; i < c->first + c->n; i++) nk += lines[i].kind == 'K';
    c->kt = calloc(nk ? nk : 1, sizeof *c->kt); c->nkt = 0;
    for (int i = c->first; i < c->first + c->n; i++) {
        CLine *L = &lines[i];
        if (L->kind == 'K') { KT *t = &c->kt[c->nkt++]; t->addr = (L->a & 0x01FFFFFFu) | 0x80000000u; t->val = t->best = L->b;
                              int sc = L->a >> 25 & 3; t->size = sc == 0 ? 1 : sc == 1 ? 2 : 4; t->isf = L->a >> 27 & 1; t->full = L->a >> 28 & 1; }
        else if (L->kind == 'Q' && c->nkt) { KT *t = &c->kt[c->nkt - 1]; if (t->np >= KP_MAX) continue;
            if (t->np == t->npcap) { t->npcap = t->npcap ? t->npcap * 2 : 64; t->p = realloc(t->p, (size_t)t->npcap * sizeof *t->p); }
            KPath *p = &t->p[t->np++]; p->s = (L->a & 0x01FFFFFFu) | 0x80000000u; p->lv = (u8)(L->a >> 28 ? L->a >> 28 : 1);
            p->o1 = (u16)(L->b & 0xFFFF); p->o2 = (u16)(L->b >> 16); p->score = 0; p->dead = 0; }
    }
    for (int k = 0; k < c->nkt; k++) c->kt[k].cur = c->kt[k].np ? 0 : c->kt[k].addr;
}
static void kt_write(Code *c, KT *t, u32 a, u32 v) {
    if (t->isf) { float f = (float)v; memcpy(&v, &f, 4); }
    if (t->runs > 1 && kt_read(a, t->size) != (t->size == 1 ? (v & 0xFF) : t->size == 2 ? (v & 0xFFFF) : v)) t->held++;
    if (t->size == 1) w8(c, a, v); else if (t->size == 2) w16(c, a, v); else w32(c, a, v);
}
static void run_keep(Code *c) {
    if (!c->kt) kt_build(c);
    int quiet = 0;
    for (int k = 0; k < c->nkt; k++) { KT *t = &c->kt[k]; if (!t->drop && t->runs > 600 && t->held <= t->runs / 20) quiet = 1; }
    for (int k = 0; k < c->nkt; k++) {
        KT *t = &c->kt[k];
        if (t->drop) continue;
        if (quiet && c->nkt > 1 && t->runs > 600 && t->held > t->runs / 20) {
            t->drop = 1; c->kdirty = 1;
            fprintf(stderr, "[codes] %s: %08x left out of the group (the game changes it continuously - a copy, not the value)\n", c->name, t->last ? t->last : t->addr);
            continue;
        }
        t->runs++;
        u32 at = t->addr;
        if (t->np) {
            static u32 res[KP_MAX]; static KVote vt[KP_MAX]; int nv = 0;
            for (int i = 0; i < t->np; i++) { res[i] = t->p[i].dead ? 0 : kp_follow(&t->p[i]);
                if (res[i]) vt[nv++] = (KVote){res[i], 1 + (t->p[i].score > 0 ? t->p[i].score / 600 : 0)}; }
            qsort(vt, (size_t)nv, sizeof *vt, kv_cmp);
            u32 best = 0; long bw = 0;
            for (int i = 0; i < nv; ) { int j = i; long w = 0; while (j < nv && vt[j].a == vt[i].a) w += vt[j++].w;
                if ((w > bw || (w == bw && vt[i].a == t->cur)) && kt_plausible(t, vt[i].a)) { bw = w; best = vt[i].a; }
                i = j; }
            at = best;
            if (at && kt_plausible(t, at)) {
                int alive = 0;
                for (int i = 0; i < t->np; i++) { KPath *p = &t->p[i]; if (p->dead || !res[i]) continue;
                    if (res[i] == at) { if (p->score < 1000000) p->score++; }
                    else if (--p->score < -1800) { p->dead = 1; c->kdirty = 1; } }
                for (int i = 0; i < t->np; i++) alive += !t->p[i].dead;
                (void)alive;
            }
            if (at && at != t->cur) {
                if (t->cur) { fprintf(stderr, "[codes] %s: the value moved %08x -> %08x (the game built it again) - followed\n", c->name, t->cur, at);
                              c->kdirty = 1; if (t->full) t->best = 0; }
                t->cur = at;
            }
        }
        if (!at || !kt_plausible(t, at)) {
            if (!t->waiting) { t->waiting = 1;
                fprintf(stderr, "[codes] %s: %08x does not hold this value now (%s) - not written until it does\n", c->name, at,
                        !at ? "its pointers lead nowhere: loading?" : "something else lives there"); }
            continue;
        }
        if (t->waiting) { t->waiting = 0; fprintf(stderr, "[codes] %s: holding %08x again\n", c->name, at); }
        u32 now = kt_read(at, t->size), v = t->val;
        if (t->full) { u32 nv = now; if (t->isf) { float f; memcpy(&f, &now, 4); nv = f > 0 ? (u32)(f + 0.5f) : 0; }
                       if (nv > t->best) t->best = nv; v = t->best; }
        kt_write(c, t, at, v);
        t->last = at;
    }
}


static int kt_find_paths(u32 a, KPath *out, int max) {
    u32 se = static_end(); int n = 0;
    if (a < se) return 0;
    for (u32 s = 0x80003000u; s < se && n < max / 4; s += 4) { u32 p = rd32(s); if (gptr(p) && p <= a && a - p < 0x1000) out[n++] = (KPath){s, (u16)(a - p), 0, 1, 0, 0}; }
    enum { QMAX = 8192 }; static u32 q[QMAX], qo[QMAX]; int nq = 0;
    for (u32 x = 0x80003000u; x < 0x81800000u && nq < QMAX; x += 4) { u32 p = rd32(x); if (gptr(p) && p <= a && a - p < 0x1000) { q[nq] = x; qo[nq++] = a - p; } }
    for (u32 s = 0x80003000u; s < se && n < max; s += 4) {
        u32 p = rd32(s); if (!gptr(p)) continue;
        int lo = 0, hi = nq;
        while (lo < hi) { int mid = (lo + hi) / 2; if (q[mid] < p) lo = mid + 1; else hi = mid; }
        for (int i = lo; i < nq && q[i] - p < 0x200 && n < max; i++)
            out[n++] = (KPath){s, (u16)(q[i] - p), (u16)qo[i], 2, 0, 0};
    }
    return n;
}
static int keep_text(int k, char *out, int on) {
    Code *c = &codes[k]; int o = snprintf(out, on, "$%s\n", c->name);
    for (int i = c->first; i < c->first + c->n && o < on - 80; i++) {
        CLine *L = &lines[i];
        if (L->kind == 'K') { int sc = L->a >> 25 & 3, fl = (sc == 0 ? 1 : sc == 1 ? 2 : 4) | (int)(L->a >> 27 & 1) << 8 | (int)(L->a >> 28 & 1) << 9;
            int ti = 0; for (int j = c->first; j < i; j++) ti += lines[j].kind == 'K';
            if (c->kt && ti < c->nkt && c->kt[ti].drop) { while (i + 1 < c->first + c->n && lines[i + 1].kind != 'K') i++; continue; }
            o += snprintf(out + o, on - o, "KEEP %08X %d %u%s%s\n", (L->a & 0x01FFFFFFu) | 0x80000000u, fl & 0xFF, L->b, fl >> 8 & 1 ? " FLOAT" : "", fl >> 9 & 1 ? " FULL" : ""); }
        else if (L->kind == 'Q') {
            int ti = -1; for (int j = c->first; j <= i; j++) ti += lines[j].kind == 'K';
            int pi = 0; for (int j = i - 1; j >= c->first && lines[j].kind != 'K'; j--) pi += lines[j].kind == 'Q';
            if (c->kt && ti >= 0 && ti < c->nkt && pi < c->kt[ti].np && c->kt[ti].p[pi].dead) continue;
            u32 s = (L->a & 0x01FFFFFFu) | 0x80000000u; int lv = L->a >> 28 ? (int)(L->a >> 28) : 1;
            if (lv == 2) o += snprintf(out + o, on - o, "PATH %08X %X %X\n", s, L->b & 0xFFFF, L->b >> 16);
            else o += snprintf(out + o, on - o, "PATH %08X %X\n", s, L->b & 0xFFFF);
        }
    }
    return o;
}
static int user_replace(const char *path, const char *name, const char *block) {
    FILE *f = fopen(path, "r"); if (!f) return -1;
    static char buf[1 << 20]; char l[512]; size_t o = 0; int skip = 0, done = 0;
    while (fgets(l, sizeof l, f)) {
        size_t n = strlen(l); while (n && (l[n - 1] == '\n' || l[n - 1] == '\r')) l[--n] = 0;
        if (l[0] == '$') { skip = !strcmp(l + 1, name); if (skip && !done) { size_t bl = strlen(block); if (o + bl < sizeof buf) { memcpy(buf + o, block, bl); o += bl; } done = 1; } }
        if (!skip && o + n + 2 < sizeof buf) { memcpy(buf + o, l, n); o += n; buf[o++] = '\n'; }
    }
    fclose(f); buf[o] = 0;
    if (!done) return -1;
    char tmp[1200]; snprintf(tmp, sizeof tmp, "%s.tmp", path);
    FILE *w = fopen(tmp, "w"); int ok = w && fputs(buf, w) >= 0; if (w && fclose(w)) ok = 0;
    if (!ok || (remove(path), rename(tmp, path))) { remove(tmp); return -1; }
    return 0;
}

void cheats_keep_save(void) {
    extern int g_rr_mode; const char *u = getenv("USER_CODES");
    if (g_rr_mode == 2 || !u || !*u) return;
    static char blk[1 << 16];
    for (int k = 0; k < ncodes; k++) if (codes[k].kdirty && codes[k].kt && !codes[k].gone) {
        codes[k].kdirty = 0; keep_text(k, blk, sizeof blk);
        if (!user_replace(u, codes[k].name, blk)) fprintf(stderr, "[codes] %s: what it learned is saved (%s)\n", codes[k].name, u);
    }
}


void cheats_crash_note(void) {
    extern Ctx *g_ctx; if (!g_ctx || !ncodes) return;
    int said = 0;
    for (int k = 0; k < ncodes; k++) {
        Code *c = &codes[k]; if (!c->on || c->gone || !c->runs) continue;
        u32 vals[16]; int nv = 0;
        for (int i = c->first; i < c->first + c->n && nv < 16; i++) { CLine *L = &lines[i];
            u32 v = L->kind == 'K' || L->kind == 'P' ? L->b : L->kind == 'A' && !(L->a >> 27 & 7) ? L->b : L->kind == 'G' && (L->a >> 24 & 0xEE) == 0x04 ? L->b : 0;
            if (v > 1 && v != 0xFFFFFFFFu) vals[nv++] = v; }
        for (int r = 0; r < 32; r++) for (int i = 0; i < nv; i++) if (g_ctx->r[r] == vals[i]) {
            fprintf(stderr, "[crash] cheat \"%s\" was on and writes %u (%08x) - r%d holds exactly that: the cheat most likely changed "
                    "memory the game uses (switch it off or delete it, then play again)\n", c->name, vals[i], vals[i], r);
            said = 1; r = 32; break; }
    }
    if (!said) { int n = 0; for (int k = 0; k < ncodes; k++) n += codes[k].on && !codes[k].gone && codes[k].runs;
        if (n) fprintf(stderr, "[crash] %d cheat(s) were on (none of their values is in a register)\n", n); }
}



static void set_on(int k, int on) {
    Code *c = &codes[k];
    if (c->on == on) return;
    c->on = on;
    if (c->toggle) { c->pulse = 1; c->no = 0; }
    if (on) c->runs = 0;
    if (!on) { for (int i = c->no - 1; i >= 0; i--) { u32 a = c->oa[i], v = c->ov[i];
                   u32 now = c->os[i] == 1 ? rd8(a) : c->os[i] == 2 ? rd16(a) : rd32(a);
                   if (now != c->ow[i]) continue;
                   if (c->os[i] == 1) wr8(a, (u8)v); else if (c->os[i] == 2) wr16(a, (u16)v); else wr32(a, v); }
               c->no = 0; c->said = 0; }
    extern unsigned g_vi_fields;
    fprintf(stderr, "[codes] %s: switched %s at VI field %u\n", c->name, on ? "on" : "off", g_vi_fields);
}
void cheats_field(void) {
    if (!loaded) load();
    { int rr_cheat_next(int *code, int *on); void rr_cheat(int code, int on); int k, on;
      void rr_cheat_line(int kind, unsigned a, unsigned b); int rr_cheat_line_next(int *kind, unsigned *a, unsigned *b);
      for (int more = 1; more; ) {
          int kd; unsigned a, b; more = 0;
          while (rr_cheat_line_next(&kd, &a, &b)) { more = 1;
              if (kd & 0x100) { codes = realloc(codes, (ncodes + 1) * sizeof *codes); memset(&codes[ncodes], 0, sizeof *codes);
                                snprintf(codes[ncodes].name, sizeof codes[ncodes].name, "Added in the session %d", ncodes + 1);
                                codes[ncodes].first = nlines; codes[ncodes].want = -1; ncodes++; }
              if (ncodes) cl_add((char)(kd & 0xFF), a, b, 0); }
          while (rr_cheat_next(&k, &on)) { more = 1; if (k >= 0 && k < ncodes) set_on(k, on); }
      }
      for (k = 0; k < ncodes; k++) if (codes[k].rec) {
          codes[k].rec = 0;
          for (int i = codes[k].first; i < codes[k].first + codes[k].n; i++) rr_cheat_line(lines[i].kind | (i == codes[k].first ? 0x100 : 0), lines[i].a, lines[i].b);
      }
      { static int tf = -2, tk, ton; extern int g_rr_mode; extern unsigned g_vi_fields;
        if (tf == -2) { const char *e = getenv("CHEAT_TEST_SWITCH"); if (!e || sscanf(e, "%d:%d:%d", &tf, &tk, &ton) != 3) tf = -1; }
        if (tf >= 0 && (g_rr_mode != 2 || getenv("CHEAT_TEST_IN_REPLAY")) && (int)g_vi_fields == tf && tk < ncodes) { void cheats_switch(int, int); cheats_switch(tk, ton); } }
      { static int kf = -2; static unsigned ka, ks, kv; extern unsigned g_vi_fields;
        if (kf == -2) { const char *e = getenv("CHEAT_TEST_KEEP"); if (!e || sscanf(e, "%d:%x:%u:%u", &kf, &ka, &ks, &kv) != 4) kf = -1; }
        if (kf >= 0 && (int)g_vi_fields == kf) { char m[200]; kf = -1; int cheats_find_keep(u32, int, u32, char *, int); cheats_find_keep(ka, (int)ks, kv, m, sizeof m);
                                                 fprintf(stderr, "[codes] test keep: %s\n", m); } }
      for (k = 0; k < ncodes; k++) if (codes[k].want >= 0) { int w = codes[k].want; codes[k].want = -1;
          if (w != codes[k].on) { rr_cheat(k, w); set_on(k, w); } } }
    file_live();
    for (int k = 0; k < ncodes; k++) {
        Code *c = &codes[k];
        if (c->toggle) {
            if (!c->pulse) continue;
            if (c->pulse == 2) {


                int same = c->no > 0;
                for (int i = 0; i < c->no && same; i++) { u32 a = c->oa[i]; same = (c->os[i] == 1 ? rd8(a) : c->os[i] == 2 ? rd16(a) : rd32(a)) == c->ow[i]; }
                if (!same) { c->pulse = 0; c->no = 0; extern unsigned g_vi_fields;
                             fprintf(stderr, "[codes] %s: the game took it at VI field %u\n", c->name, g_vi_fields); continue; }
                if (++c->pwait % 30) continue;
                c->no = 0;
            }
        }
        else if (!c->on) continue;
        cur_code = c; c->runs++;
        unsigned long long before = g_cheat_writes;
        if (c->n && lines[c->first].kind == 'K') run_keep(c);
        else if (c->n && lines[c->first].kind == 'A') { run_ar(c); cur_data = 0; }
        else if (c->n && lines[c->first].kind == 'G') run_gecko(c);
        else for (int i = c->first; i < c->first + c->n; i++) {
            CLine *L = &lines[i]; int sz = i < (int)sizeof psize ? psize[i] : 4;
            if (sz == 1) w8(c, L->a, L->b); else if (sz == 2) w16(c, L->a, L->b); else w32(c, L->a, L->b);
        }
        cur_code = 0;
        if (c->toggle && g_cheat_writes > before) c->pulse = 2;
        if (g_cheat_writes > before && !c->said++) {
            extern unsigned g_vi_fields;
            fprintf(stderr, "[codes] %s: active from VI field %u\n", c->name, g_vi_fields);
        }
    }
}

void cheats_forget(void) { for (int k = 0; k < ncodes; k++) codes[k].no = 0;
    while (nfread) fread_drop(0);
    file_need_locate = 1; }

int cheats_count(void) { if (!loaded) load(); return ncodes; }
const char *cheats_name(int k) { return k >= 0 && k < ncodes ? codes[k].name : ""; }
int cheats_gone(int k) { return k >= 0 && k < ncodes && codes[k].gone; }




static int user_block(const char *path, const char *name, char *out, size_t on) {
    FILE *f = fopen(path, "r"); if (!f) return 0;
    char l[512]; int skip = 0, found = 0; size_t o = 0;
    while (fgets(l, sizeof l, f)) {
        size_t n = strlen(l); while (n && (l[n - 1] == '\n' || l[n - 1] == '\r')) l[--n] = 0;
        if (l[0] == '$') { skip = !strcmp(l + 1, name); found |= skip; }
        if (!skip && out && o + n + 2 < on) { memcpy(out + o, l, n); o += n; out[o++] = '\n'; }
    }
    fclose(f);
    if (out) out[o] = 0;
    return found;
}


int cheats_rename(int k, const char *name, char *msg, int mn) {
    const char *u = getenv("USER_CODES");
    if (k < 0 || k >= ncodes || !name || !*name) return 0;
    char old[96]; snprintf(old, sizeof old, "%s", codes[k].name);
    if (u && *u) {
        FILE *f = fopen(u, "r"); static char buf[1 << 18]; size_t o = 0; int found = 0; char l[512];
        if (f) { while (fgets(l, sizeof l, f)) { size_t n = strlen(l); while (n && (l[n - 1] == '\n' || l[n - 1] == '\r')) l[--n] = 0;
                     if (l[0] == '$' && !found && !strcmp(l + 1, old)) { found = 1; snprintf(l, sizeof l, "$%s", name); n = strlen(l); }
                     if (o + n + 2 < sizeof buf) { memcpy(buf + o, l, n); o += n; buf[o++] = '\n'; } }
                 fclose(f); buf[o] = 0;
                 if (found) { char tmp[1200]; snprintf(tmp, sizeof tmp, "%s.tmp", u); FILE *w = fopen(tmp, "w");
                     int ok = w && fputs(buf, w) >= 0; if (w && fclose(w)) ok = 0;
                     if (!ok || (remove(u), rename(tmp, u))) { remove(tmp); snprintf(msg, mn, "Could not rename it in %s", u); return 0; } } }
    }
    snprintf(codes[k].name, sizeof codes[k].name, "%s", name);
    snprintf(msg, mn, "Named \"%s\"", name);
    return 1;
}
int cheats_deletable(int k) {
    const char *u = getenv("USER_CODES");
    return k >= 0 && k < ncodes && !codes[k].gone && u && *u && user_block(u, codes[k].name, 0, 0);
}
int cheats_delete(int k, char *msg, int mn) {
    const char *u = getenv("USER_CODES");
    if (!cheats_deletable(k)) { snprintf(msg, mn, "\"%s\" came with Sentinel or the game - it can be switched off, not deleted", cheats_name(k)); return 0; }
    static char buf[1 << 18];
    user_block(u, codes[k].name, buf, sizeof buf);
    char tmp[1200]; snprintf(tmp, sizeof tmp, "%s.tmp", u);
    FILE *f = fopen(tmp, "w"); int ok = f && fputs(buf, f) >= 0; if (f && fclose(f)) ok = 0;
    if (!ok || (remove(u), rename(tmp, u))) { remove(tmp); snprintf(msg, mn, "Could not change %s - nothing deleted", u); return 0; }
    if (codes[k].on || codes[k].want == 1) codes[k].want = 0;
    codes[k].gone = 1;
    snprintf(msg, mn, "Deleted \"%s\"", codes[k].name);
    return 1;
}
const char *cheats_when(int k) { return k >= 0 && k < ncodes ? codes[k].when : ""; }
const char *cheats_group(int k) { return k >= 0 && k < ncodes ? codes[k].group : ""; }
int cheats_is_on(int k) { return k >= 0 && k < ncodes && (codes[k].want >= 0 ? codes[k].want : codes[k].on); }
int cheats_blocked(int k) { return k >= 0 && k < ncodes && codes[k].bad > 0; }
void cheats_switch(int k, int on) {
    if (k < 0 || k >= ncodes) return;
    needs_resolve();
    codes[k].want = on ? 1 : 0; codes[k].autoon = 0;
    excl_last = -1;
    if (on) excl_apply(k);
    if (on) need_on(k, 0); else need_off(k, 0);
}
int cheats_save_on(void) {
    cheats_keep_save();
    const char *p = getenv("CHEATS_ON"); if (!p || !*p) return -1;
    char tmp[1100]; snprintf(tmp, sizeof tmp, "%s.tmp", p);
    FILE *f = fopen(tmp, "w"); if (!f) return -1;
    for (int k = 0; k < ncodes; k++) if (cheats_is_on(k)) fprintf(f, "%s\n", codes[k].name);
    if (fclose(f)) return -1;
    remove(p); return rename(tmp, p);
}




int cheats_paste(const char *text, char *msg, int mn) {
    if (!loaded) load();
    if (!text || !*text) { snprintf(msg, mn, "The clipboard is empty - copy a code first"); return -1; }
    char name[96] = ""; int nl = 0, enc = 0, gecko = -1; static CLine tmp[256]; char *dup = strdup(text), *save = 0;
    for (char *ln = strtok_r(dup, "\r\n", &save); ln; ln = strtok_r(0, "\r\n", &save)) {
        while (*ln == ' ' || *ln == '\t') ln++;
        if (!*ln) continue;
        char *p = ln; int isg = -1;
        if (!strncmp(p, "AR ", 3)) { p += 3; isg = 0; } else if (!strncmp(p, "GECKO ", 6)) { p += 6; isg = 1; }
        unsigned a, b; char c1, c2;
        if (sscanf(p, "%8x %8x%c", &a, &b, &c1) >= 2 && strlen(p) >= 17 && nl < 256) {
            if (gecko < 0) gecko = isg >= 0 ? isg : 1;
            tmp[nl++] = (CLine){gecko ? 'G' : 'A', a, b}; continue; }
        if (strlen(p) == 15 && p[4] == '-' && p[9] == '-' && sscanf(p, "%*4[0-9A-Za-z]-%*4[0-9A-Za-z]-%*5[0-9A-Za-z]%c", &c2) <= 0) { enc++; continue; }
        if (!nl && !*name) { snprintf(name, sizeof name, "%s", *p == '$' ? p + 1 : p); continue; }
    }
    free(dup);
    if (!nl) { snprintf(msg, mn, enc ? "This is an encrypted Action Replay code - Sentinel reads Gecko and decrypted codes for now" : "No code found in the clipboard (lines like 04123456 00000063)"); return -1; }
    if (!*name) snprintf(name, sizeof name, "Pasted code %d", ncodes + 1);
    const char *u = getenv("USER_CODES"); int saved = 0;
    if (u && *u) { int nl0 = file_ends_nl(u); FILE *f = fopen(u, "a"); if (f) { if (!nl0) fputc('\n', f); fprintf(f, "$%s\n", name); for (int i = 0; i < nl; i++) fprintf(f, "%s %08X %08X\n", tmp[i].kind == 'G' ? "GECKO" : "AR", tmp[i].a, tmp[i].b); saved = fclose(f) == 0; } }
    codes = realloc(codes, (ncodes + 1) * sizeof *codes); memset(&codes[ncodes], 0, sizeof *codes);
    snprintf(codes[ncodes].name, sizeof codes[ncodes].name, "%s", name); codes[ncodes].first = nlines; codes[ncodes].want = -1;
    codes[ncodes].rec = 1; ncodes++;
    for (int i = 0; i < nl; i++) cl_add(tmp[i].kind, tmp[i].a, tmp[i].b, 0);
    snprintf(msg, mn, "\"%s\" added (%d line%s)%s - switch it on below", name, nl, nl == 1 ? "" : "s", saved ? " and saved for this game" : "");
    return ncodes - 1;
}





enum { FIND_RAM = 0x01800000 };
static u8 *f_prev; static u8 *f_bits[3]; static unsigned long long f_count; static int f_active;
static const int f_sz[3] = {1, 2, 4};
static u32 f_get(const u8 *m, u32 o, int sz) { return sz == 1 ? m[o] : sz == 2 ? (u32)m[o] << 8 | m[o + 1] : (u32)m[o] << 24 | (u32)m[o + 1] << 16 | (u32)m[o + 2] << 8 | m[o + 3]; }
unsigned long long cheats_find_start(void) {
    if (!f_prev) f_prev = malloc(FIND_RAM);
    for (int k = 0; k < 3; k++) if (!f_bits[k]) f_bits[k] = malloc(FIND_RAM / f_sz[k] / 8 + 1);
    if (!f_prev || !f_bits[0] || !f_bits[1] || !f_bits[2]) return 0;
    memcpy(f_prev, g_mem, FIND_RAM);
    f_count = 0;
    for (int k = 0; k < 3; k++) { size_t n = FIND_RAM / f_sz[k]; memset(f_bits[k], 0xFF, n / 8 + 1); f_count += n; }
    f_active = 1;
    return f_count;
}

unsigned long long cheats_find(int how, long long v) {
    if (!f_active && !cheats_find_start()) return 0;
    unsigned long long left = 0;
    for (int k = 0; k < 3; k++) {
        int sz = f_sz[k]; size_t n = FIND_RAM / sz; u8 *bits = f_bits[k];
        for (size_t w = 0; w < n / 8 + 1; w++) {
            if (!bits[w]) continue;
            for (int bit = 0; bit < 8; bit++) {
                if (!(bits[w] >> bit & 1)) continue;
                size_t i = w * 8 + bit; if (i >= n) { bits[w] &= (u8)~(1u << bit); continue; }
                u32 o = (u32)(i * sz), now = f_get(g_mem, o, sz), was = f_get(f_prev, o, sz); int keep;
                switch (how) {
                case 0: { keep = now == (u32)(v & (sz == 1 ? 0xFF : sz == 2 ? 0xFFFF : 0xFFFFFFFFu)) && (sz == 4 || v < (1LL << (8 * sz)));
                          if (!keep && sz == 4) { float fl; memcpy(&fl, &now, 4); keep = fl == (float)v && v != 0; } break; }
                case 1: keep = now != was; break;
                case 2: keep = now == was; break;
                case 3: keep = sz == 4 ? (s32)now > (s32)was : sz == 2 ? (int16_t)now > (int16_t)was : now > was; break;
                default: keep = sz == 4 ? (s32)now < (s32)was : sz == 2 ? (int16_t)now < (int16_t)was : now < was; break;
                }
                if (keep) left++; else bits[w] &= (u8)~(1u << bit);
            }
        }
    }

    for (int k = 2; k >= 1; k--) {
        size_t n = FIND_RAM / f_sz[k];
        for (size_t i = 0; i < n; i++) if (f_bits[k][i >> 3] >> (i & 7) & 1)
            for (int j = 0; j < k; j++) { int per = f_sz[k] / f_sz[j];
                for (int q = 0; q < per; q++) { size_t c = i * per + q; if (f_bits[j][c >> 3] >> (c & 7) & 1) { f_bits[j][c >> 3] &= (u8)~(1u << (c & 7)); left--; } } }
    }
    memcpy(f_prev, g_mem, FIND_RAM);
    f_count = left;
    return left;
}
unsigned long long cheats_find_left(void) { return f_active ? f_count : 0; }

int cheats_find_get(unsigned long long i, u32 *addr, int *size, u32 *val) {
    if (!f_active || i >= f_count) return 0;
    unsigned long long seen = 0;
    for (int k = 2; k >= 0; k--) {
        int sz = f_sz[k]; size_t n = FIND_RAM / sz;
        for (size_t w = 0; w < n / 8 + 1; w++) if (f_bits[k][w]) for (int bit = 0; bit < 8; bit++) if (f_bits[k][w] >> bit & 1) {
            if (seen++ == i) { u32 o = (u32)((w * 8 + bit) * sz); *addr = 0x80000000u | o; *size = sz; *val = f_get(g_mem, o, sz); return 1; }
        }
    }
    return 0;
}


static int file_ends_nl(const char *path) {
    FILE *f = fopen(path, "rb"); if (!f) return 1;
    int ok = 1; if (fseek(f, -1, SEEK_END) == 0) ok = fgetc(f) == '\n';
    fclose(f); return ok;
}
static int keep_isf(u32 addr, int size) {
    if (size != 4) return 0;
    u32 now = rd32(addr | 0x80000000u); float f; memcpy(&f, &now, 4);
    return now > 0x00FFFFFFu && f == f && f > -1e7f && f < 1e7f && (f > 1e-3f || f < -1e-3f);
}
int cheats_find_keep_group(const u32 *addr, const int *size, int n, u32 v, char *msg, int mn) {
    if (!loaded) load();
    if (n < 1) { snprintf(msg, mn, "Nothing to keep"); return -1; }
    if (n > 8) n = 8;
    int isf0 = keep_isf(addr[0], size[0]), npaths = 0;
    char name[96]; snprintf(name, sizeof name, "Found by you: %08X = %u%s%s", addr[0] | 0x80000000u, v, isf0 ? ".0" : "", n > 1 ? " (+ copies)" : "");
    for (int k = 0; k < ncodes; k++) if (!codes[k].gone && !strcmp(codes[k].name, name)) { snprintf(msg, mn, "\"%s\" is already in your cheats", name); return -1; }
    codes = realloc(codes, (ncodes + 1) * sizeof *codes); memset(&codes[ncodes], 0, sizeof *codes);
    Code *c = &codes[ncodes]; snprintf(c->name, sizeof c->name, "%s", name); c->first = nlines; c->want = -1; c->rec = 1; ncodes++;
    for (int i = 0; i < n; i++) {
        u32 a = addr[i] | 0x80000000u; int sz = size[i], isf = keep_isf(a, sz);
        u32 val = sz == 1 ? (v & 0xFF) : sz == 2 ? (v & 0xFFFF) : v;
        cl_add('K', (a & 0x01FFFFFFu) | (u32)(sz == 1 ? 0 : sz == 2 ? 1 : 2) << 25 | (u32)isf << 27, val, 0);
        static KPath ps[KP_MAX]; int np = kt_find_paths(a, ps, KP_MAX); npaths += np;
        for (int j = 0; j < np; j++) cl_add('Q', (ps[j].s & 0x01FFFFFFu) | (u32)ps[j].lv << 28, ps[j].o1 | (u32)ps[j].o2 << 16, 0);
    }
    const char *u = getenv("USER_CODES"); int saved = 0;
    if (u && *u) { static char blk[1 << 16]; keep_text(ncodes - 1, blk, sizeof blk); int nl = file_ends_nl(u);
                   FILE *f = fopen(u, "a"); if (f) { saved = (nl || fputc('\n', f) != EOF) && fputs(blk, f) >= 0; if (fclose(f)) saved = 0; } }
    cheats_switch(ncodes - 1, 1);
    int heap = 0; for (int i = 0; i < n; i++) heap += (addr[i] | 0x80000000u) >= static_end();
    fprintf(stderr, "[codes] %s: kept %d place(s), %d pointer path(s) found (%d place(s) in the heap)\n", name, n, npaths, heap);
    snprintf(msg, mn, "Kept at %u%s from the next frame%s%s", v, isf0 ? " (a decimal value)" : "",
             n > 1 ? " - all the places in one cheat" : "", heap && !npaths ? " (no pointers found: it waits if the game moves it)" : saved ? " - saved for this game" : "");
    return ncodes - 1;
}
int cheats_find_keep(u32 addr, int size, u32 v, char *msg, int mn) { return cheats_find_keep_group(&addr, &size, 1, v, msg, mn); }


int cheats_keep_set(int k, const char *name, int full, char *msg, int mn) {
    if (k < 0 || k >= ncodes) return 0;
    Code *c = &codes[k]; char old[96]; snprintf(old, sizeof old, "%s", c->name);
    int keep = c->n && lines[c->first].kind == 'K';
    if (keep && full >= 0) { for (int i = c->first; i < c->first + c->n; i++) if (lines[i].kind == 'K') lines[i].a = (lines[i].a & ~(1u << 28)) | (u32)(full ? 1 : 0) << 28;
                             for (int j = 0; j < c->nkt; j++) { c->kt[j].full = (u8)(full ? 1 : 0); c->kt[j].best = c->kt[j].val; } }
    if (name && *name) snprintf(c->name, sizeof c->name, "%s", name);
    const char *u = getenv("USER_CODES");
    if (u && *u && keep) { static char blk[1 << 16]; keep_text(k, blk, sizeof blk);
        if (user_replace(u, old, blk)) { snprintf(msg, mn, "Could not change it in %s", u); return 0; } }
    else if (u && *u && name && *name && strcmp(old, name)) { snprintf(c->name, sizeof c->name, "%s", old); return cheats_rename(k, name, msg, mn); }
    snprintf(msg, mn, "Named \"%s\"%s", c->name, keep && full > 0 ? " - kept full (each one's highest)" : "");
    return 1;
}
u32 cheats_keep_value(int k) { return k >= 0 && k < ncodes && codes[k].n && lines[codes[k].first].kind == 'K' ? lines[codes[k].first].b : 0; }
int cheats_is_keep(int k) { return k >= 0 && k < ncodes && codes[k].n && lines[codes[k].first].kind == 'K'; }
int cheats_keep_full(int k) { if (!cheats_is_keep(k)) return 0; return (int)(lines[codes[k].first].a >> 28 & 1); }
int cheats_keep_waiting(int k) {
    if (!cheats_is_keep(k) || !codes[k].kt || !codes[k].on) return 0;
    for (int j = 0; j < codes[k].nkt; j++) if (!codes[k].kt[j].drop && !codes[k].kt[j].waiting) return 0;
    return codes[k].nkt > 0;
}
void cheats_stats(void) {
    cheats_keep_save();
    if (ncodes) fprintf(stderr, "\n[stats] codes: %d code(s), %llu memory writes, %llu skipped (code writes / unsupported types)",
                        ncodes, g_cheat_writes, g_cheat_skipped);
    for (int k = 0; k < ncodes; k++) if (codes[k].runs)
        fprintf(stderr, "\n[stats] code %s: ran %u field(s), the game changed its value %u time(s) and the code put it back",
                codes[k].name, codes[k].runs, codes[k].held);
}
