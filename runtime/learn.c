














#include "ppc.h"
#include "modules.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define LEARN_MAX 512
#define LEARN_SPAN 16384u
#define LEARN_VARIANTS 4

typedef struct { u32 entry, lo, hi; unsigned long long calls, insns; char mod[32]; int kind; u32 *words; u32 nw; } LEnt;
static LEnt le[LEARN_MAX];
static int nle, learn_on = -1, learn_full;
unsigned long long g_learn_new;

const char *rt_code_module(u32 addr);

static int on(void) {
    if (learn_on < 0) { const char *e = getenv("LEARN"); learn_on = !(e && atoi(e) == 0); }
    return learn_on;
}


static u32 *snap(u32 lo, u32 hi, u32 *n) {
    lo &= ~3u; hi = (hi | 3u) + 1;
    if (hi <= lo || hi - lo > LEARN_SPAN) { *n = 0; return NULL; }
    *n = (hi - lo) / 4;
    u32 *w = malloc(sizeof *w * *n);
    if (w) for (u32 k = 0; k < *n; k++) w[k] = rd32(lo + 4 * k);
    return w;
}





void learn_note(u32 entry, u32 lo, u32 hi, unsigned long long insns) {
    if (!on()) return;
    if (entry - 0x80002800u < 0x800u) return;
    if (entry - lo >= LEARN_SPAN) lo = entry;
    if (hi - entry >= LEARN_SPAN) hi = entry;
    int variants = 0;
    for (int i = 0; i < nle; i++) {
        LEnt *e = &le[i];
        if (e->entry != entry) continue;
        if (e->kind == 1) { e->calls++; e->insns += insns; return; }
        variants++;
        u32 nlo = lo < e->lo ? lo : e->lo, nhi = hi > e->hi ? hi : e->hi, n = 0;
        u32 *w = snap(nlo, nhi, &n);
        if (!w) { e->calls++; e->insns += insns; return; }

        u32 off = ((e->lo & ~3u) - (nlo & ~3u)) / 4;
        int same = e->words && off + e->nw <= n && !memcmp(w + off, e->words, sizeof *w * e->nw);
        if (same) {
            if (n != e->nw) { free(e->words); e->words = w; e->nw = n; e->lo = nlo; e->hi = nhi; } else free(w);
            e->calls++; e->insns += insns;
            return;
        }
        free(w);
    }
    if (variants >= LEARN_VARIANTS) return;
    if (nle >= LEARN_MAX) { learn_full = 1; return; }
    const char *m = rt_code_module(entry);
    if (m && !*m) return;
    LEnt *e = &le[nle];
    memset(e, 0, sizeof *e);
    e->entry = entry; e->lo = lo; e->hi = hi; e->calls = 1; e->insns = insns;
    if (m) { e->kind = 1; snprintf(e->mod, sizeof e->mod, "%s", m); }
    else if (entry >= 0x80000000u && entry < 0x81800000u && lo >= 0x80000000u && hi < 0x81800000u) {
        e->kind = 2; e->words = snap(lo, hi, &e->nw);
        if (!e->words) return;
    }
    else return;
    nle++; g_learn_new++;
}



#define BLOCK_MAX 16384
typedef struct { u32 pc, n; u32 *w; } LBlk;
static LBlk lb[BLOCK_MAX];
static int nlb;
void learn_block(u32 pc, const u32 *w, u32 n) {
    if (!on() || nlb >= BLOCK_MAX || !n) return;
    for (int i = 0; i < nlb; i++) if (lb[i].pc == pc && lb[i].n == n && !memcmp(lb[i].w, w, 4 * n)) return;
    u32 *c = malloc(4 * n); if (!c) return;
    memcpy(c, w, 4 * n); lb[nlb].pc = pc; lb[nlb].n = n; lb[nlb].w = c; nlb++;
}


typedef struct { char *line; u32 entry; } Old;

static int same_entry_line(const char *a, const char *b) {
    return !strcmp(a, b);
}

void learn_write(void) {
    if (!on() || (!nle && !nlb)) return;
    const char *path = getenv("LEARN_FILE") ? getenv("LEARN_FILE") : "learned_code.txt";
    Old *old = NULL; int nold = 0, cap = 0;
    FILE *f = fopen(path, "r");
    if (f) {
        static char buf[LEARN_SPAN * 3 + 256];
        while (fgets(buf, sizeof buf, f)) {
            size_t n = strlen(buf); while (n && (buf[n - 1] == '\n' || buf[n - 1] == '\r')) buf[--n] = 0;
            if (!n || buf[0] == '#') continue;
            if (nold == cap) { cap = cap ? cap * 2 : 64; old = realloc(old, sizeof *old * cap); if (!old) { fclose(f); return; } }
            old[nold].line = strdup(buf);
            unsigned a = 0; char k[16], m[40];
            if (sscanf(buf, "%15s %39s %x", k, m, &a) >= 2) old[nold].entry = !strcmp(k, "start") ? a : (u32)strtoul(m, NULL, 16);
            nold++;
        }
        fclose(f);
    }

    int added = 0, total = 0, oldblocks = 0;
    for (int j = 0; j < nold; j++) { if (!strncmp(old[j].line, "block ", 6)) oldblocks++; else total++; }
    char *nl = malloc(LEARN_SPAN * 3 + 256);
    if (!nl) return;
    for (int i = 0; i < nle && total < LEARN_MAX; i++) {
        LEnt *e = &le[i];
        if (e->kind == 1) snprintf(nl, LEARN_SPAN * 3 + 256, "start %s %08x", e->mod, e->entry);
        else {
            if (!e->words || !e->nw) continue;
            int n = snprintf(nl, LEARN_SPAN * 3 + 256, "code %08x %08x", e->entry, e->lo & ~3u);
            for (u32 k = 0; k < e->nw; k++) n += snprintf(nl + n, LEARN_SPAN * 3 + 256 - n, " %08x", e->words[k]);
        }
        int dup = 0, variants = 0;
        for (int j = 0; j < nold; j++) {
            if (same_entry_line(old[j].line, nl)) dup = 1;
            else if (old[j].entry == e->entry && !strncmp(old[j].line, nl, 4)) variants++;
        }
        if (dup || variants >= LEARN_VARIANTS) continue;
        if (nold == cap) { cap = cap ? cap * 2 : 64; Old *o2 = realloc(old, sizeof *old * cap); if (!o2) break; old = o2; }
        old[nold].line = strdup(nl); old[nold].entry = e->entry; nold++; added++; total++;
    }
    for (int i = 0; i < nlb && oldblocks < BLOCK_MAX; i++) {
        int n = snprintf(nl, LEARN_SPAN * 3 + 256, "block %08x", lb[i].pc);
        for (u32 k = 0; k < lb[i].n; k++) n += snprintf(nl + n, LEARN_SPAN * 3 + 256 - n, " %08x", lb[i].w[k]);
        int dup = 0;
        for (int j = 0; j < nold && !dup; j++) dup = !strcmp(old[j].line, nl);
        if (dup) continue;
        if (nold == cap) { cap = cap ? cap * 2 : 64; Old *o2 = realloc(old, sizeof *old * cap); if (!o2) break; old = o2; }
        old[nold].line = strdup(nl); old[nold].entry = lb[i].pc; nold++; added++; oldblocks++;
    }
    free(nl);
    if (added) {
        char tmp[512]; snprintf(tmp, sizeof tmp, "%s.tmp", path);
        FILE *w = fopen(tmp, "w");
        if (w) {
            fprintf(w, "# code this game ran without a translation (runtime/learn.c); the next Update translates it (tools/learncode.py)\n");
            for (int j = 0; j < nold; j++) fprintf(w, "%s\n", old[j].line);
            if (fclose(w) == 0) { remove(path); rename(tmp, path); }
        }
    }
    unsigned long long calls = 0, insns = 0;
    for (int i = 0; i < nle; i++) { calls += le[i].calls; insns += le[i].insns; }
    fprintf(stderr, "[learn] %d routine(s) ran without a translation (%llu calls, %llu instructions interpreted); %d new -> %s%s"
            " - the next Update translates them (%d hot block start(s) of run-time code)\n", nle, calls, insns, added, path,
            learn_full ? " (list full)" : "", nlb);
    for (int j = 0; j < nold; j++) free(old[j].line);
    free(old);
}
