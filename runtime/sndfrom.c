















#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int dvd_route(u32 addr, const char **path, u32 *foff) __attribute__((weak));

#define SF_FILES 256
#define SF_RANGES 4096
static struct { char name[120]; signed char cls; } sf_file[SF_FILES];
static int sf_nfile;
static struct { u32 a, b; int f; } sf_rng[SF_RANGES];
static int sf_nrng, sf_hit, sf_said = -1;


int sndfrom_name_class(const char *path) {
    char n[160]; size_t k = 0;
    for (const char *p = path; p && *p && k + 1 < sizeof n; p++) n[k++] = (char)(*p >= 'A' && *p <= 'Z' ? *p + 32 : *p == '\\' ? '/' : *p);
    n[k] = 0;
    const char *base = strrchr(n, '/') ? strrchr(n, '/') + 1 : n;
    static const char *voices[] = { "voice", "vox", "speech", "serif", "talk", 0 };
    static const char *music[] = { "bgm", "music", "song", "jingle", 0 };
    static const char *effects[] = { "sewave", "sound_effect", "sfx", 0 };
    for (int i = 0; voices[i]; i++) if (strstr(base, voices[i])) return 1;
    for (int i = 0; music[i]; i++) if (strstr(base, music[i])) return 0;
    { size_t l = strlen(base); if (l > 4 && !strcmp(base + l - 4, ".ast")) return 0; }
    if (strstr(n, "/stream/") || !strncmp(n, "stream/", 7)) return 0;
    for (int i = 0; effects[i]; i++) if (strstr(base, effects[i])) return 2;
    if (base[0] == 's' && base[1] == 'e' && (base[2] == '_' || (base[2] >= '0' && base[2] <= '9'))) return 2;
    return -1;
}


static const char *sf_short(const char *path) {
    const char *e = path + strlen(path), *p = e; int slashes = 0;
    while (p > path) { if (p[-1] == '/' || p[-1] == '\\') { if (++slashes == 2) break; } p--; }
    return p;
}
static int sf_file_id(const char *path) {
    path = sf_short(path);
    for (int i = 0; i < sf_nfile; i++) if (!strcmp(sf_file[i].name, path)) return i;
    if (sf_nfile >= SF_FILES) return -1;
    snprintf(sf_file[sf_nfile].name, sizeof sf_file[0].name, "%s", path);
    sf_file[sf_nfile].cls = (signed char)sndfrom_name_class(path);
    return sf_nfile++;
}


static void sf_set(u32 a, u32 b, int f) {
    if (a >= b) return;
    int w = 0;
    static struct { u32 a, b; int f; } out[SF_RANGES + 2];
    int placed = 0;
    for (int i = 0; i < sf_nrng && w < SF_RANGES; i++) {
        u32 ra = sf_rng[i].a, rb = sf_rng[i].b; int rf = sf_rng[i].f;
        if (rb <= a || ra >= b) {
            if (!placed && ra >= b) { out[w].a = a; out[w].b = b; out[w].f = f; w++; placed = 1; }
            if (w < SF_RANGES) { out[w].a = ra; out[w].b = rb; out[w].f = rf; w++; }
            continue;
        }
        if (ra < a && w < SF_RANGES) { out[w].a = ra; out[w].b = a; out[w].f = rf; w++; }
        if (!placed && w < SF_RANGES) { out[w].a = a; out[w].b = b; out[w].f = f; w++; placed = 1; }
        if (rb > b && w < SF_RANGES) { out[w].a = b; out[w].b = rb; out[w].f = rf; w++; }
    }
    if (!placed && w < SF_RANGES) { out[w].a = a; out[w].b = b; out[w].f = f; w++; }
    int n = 0;
    for (int i = 0; i < w; i++) {
        if (n && sf_rng[n - 1].f == out[i].f && sf_rng[n - 1].b == out[i].a) sf_rng[n - 1].b = out[i].b;
        else { sf_rng[n].a = out[i].a; sf_rng[n].b = out[i].b; sf_rng[n].f = out[i].f; n++; }
    }
    sf_nrng = n; sf_hit = 0;
}


void sndfrom_dma(u32 mm, u32 ar, u32 len) {
    const char *path = 0; u32 foff = 0;
    if (!len || ar >= 0x01000000u) return;
    if (len > 0x01000000u - ar) len = 0x01000000u - ar;
    int f = -1;
    if (dvd_route && dvd_route(0x80000000u | (mm & 0x01FFFFFFu), &path, &foff) && path) f = sf_file_id(path);
    sf_set(ar, ar + len, f);
}

static int sf_find(u32 addr) {
    if (sf_hit < sf_nrng && sf_rng[sf_hit].a <= addr && addr < sf_rng[sf_hit].b) return sf_hit;
    int lo = 0, hi = sf_nrng - 1;
    while (lo <= hi) {
        int m = (lo + hi) / 2;
        if (addr < sf_rng[m].a) hi = m - 1;
        else if (addr >= sf_rng[m].b) lo = m + 1;
        else return sf_hit = m;
    }
    return -1;
}


const char *sndfrom_file(u32 addr) {
    int i = sf_find(addr);
    return i >= 0 && sf_rng[i].f >= 0 ? sf_file[sf_rng[i].f].name : 0;
}


int sndfrom_class(u32 addr) {
    static int off = -1;
    if (off < 0) { const char *e = getenv("MUSIC_BY_ORIGIN"); off = e && !strcmp(e, "0"); }
    if (off) return -1;
    int i = sf_find(addr);
    if (i < 0 || sf_rng[i].f < 0) return -1;
    int c = sf_file[sf_rng[i].f].cls;
    if (c >= 0 && sf_said != sf_rng[i].f) {
        static unsigned char said[SF_FILES];
        sf_said = sf_rng[i].f;
        if (!said[sf_said]) { said[sf_said] = 1;
            fprintf(stderr, "[sndfrom] %s -> %s\n", sf_file[sf_said].name, c == 0 ? "music" : c == 1 ? "voices" : "effects"); }
    }
    return c;
}

int sndfrom_ranges(void) { return sf_nrng; }
void sndfrom_reset(void) { sf_nrng = sf_nfile = sf_hit = 0; sf_said = -1; }


void sndfrom_state_save(StBuf *b) {
    size_t cap = 64 + (size_t)sf_nrng * 160, k = 0;
    char *t = malloc(cap);
    if (!t) return;
    for (int i = 0; i < sf_nrng; i++)
        if (sf_rng[i].f >= 0) k += (size_t)snprintf(t + k, cap - k, "%x %x %s\n", sf_rng[i].a, sf_rng[i].b, sf_file[sf_rng[i].f].name);
    sb_put(b, "sndfrom", t, (unsigned long)k);
    free(t);
}

void sndfrom_state_load(StRead *r) {
    unsigned long n = 0, miss = r->missing;
    const char *t = sr_find(r, "sndfrom", &n);
    r->missing = (int)miss;
    sndfrom_reset();
    for (unsigned long i = 0; t && i < n; ) {
        unsigned long e = i;
        while (e < n && t[e] != '\n') e++;
        char line[200]; unsigned long l = e - i < sizeof line - 1 ? e - i : sizeof line - 1;
        memcpy(line, t + i, l); line[l] = 0;
        unsigned a = 0, bb = 0; int used = 0;
        if (sscanf(line, "%x %x %n", &a, &bb, &used) >= 2 && used > 0 && line[used] && a < bb && bb <= 0x01000000u) {
            int f = sf_file_id(line + used);
            if (f >= 0) sf_set(a, bb, f);
        }
        i = e + 1;
    }
}
