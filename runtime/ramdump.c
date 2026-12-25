









#ifndef RAMDUMP_PARSE_ONLY
#include "ppc.h"
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef RAMDUMP_PARSE_ONLY
#include "rt_mkdirs.h"
#endif

unsigned char *hw_aram(void);

static int on = -1, with_aram, nlist, written, maxn = 300;
static unsigned from, step, to, list[64];
static char dir[900];


int ramdump_parse(const char *e, char *d, int dn, unsigned *f, unsigned *s, unsigned *t, unsigned *l, int *ln) {
    const char *c = strrchr(e, '@');
    *ln = 0; *f = *s = *t = 0;
    if (c && c > e && c[-1] == ':') {
        int n = (int)(c - 1 - e); if (n <= 0 || n >= dn) return 0;
        memcpy(d, e, n); d[n] = 0;
        for (const char *p = c + 1; *p && *ln < 64; ) {
            char *q; unsigned long v = strtoul(p, &q, 10);
            if (q == p) return 0;
            l[(*ln)++] = (unsigned)v; p = *q == ',' ? q + 1 : q;
            if (*q && *q != ',') return 0;
        }
        return *ln > 0;
    }

    const char *p = e + strlen(e); int k = 0; const char *cut[3] = {0, 0, 0};
    while (p > e && k < 3) { p--; if (*p == ':') cut[k++] = p; }
    if (k < 2) return 0;
    const char *dend; unsigned v[3]; int nv;
    if (k == 3 && cut[2] > e + 1) {
        nv = 3; dend = cut[2];
    } else { nv = 2; dend = cut[1]; }
    for (int i = 0; i < nv; i++) {
        const char *s0 = (nv == 3 ? cut[2 - i] : cut[1 - i]) + 1;
        char *q; v[i] = (unsigned)strtoul(s0, &q, 10);
        if (q == s0 || (*q && *q != ':')) {
            if (nv == 3) { nv = 2; dend = cut[1]; i = -1; continue; }
            return 0;
        }
    }
    int n = (int)(dend - e); if (n <= 0 || n >= dn) return 0;
    memcpy(d, e, n); d[n] = 0;
    *f = v[0]; *s = v[1]; *t = nv == 3 ? v[2] : 0;
    return *s > 0;
}

int ramdump_due(unsigned field, unsigned f, unsigned s, unsigned t, const unsigned *l, int ln) {
    if (ln) { for (int i = 0; i < ln; i++) if (l[i] == field) return 1; return 0; }
    return field >= f && (!t || field <= t) && (field - f) % s == 0;
}

#ifndef RAMDUMP_PARSE_ONLY
static void cfg(void) {
    on = 0;
    const char *e = getenv("RAMDUMP");
    if (!e || !*e) return;
    if (!ramdump_parse(e, dir, sizeof dir, &from, &step, &to, list, &nlist)) {
        fprintf(stderr, "[ramdump] cannot read RAMDUMP=%s (dir:from:step[:to] or dir:@f1,f2,...)\n", e); return;
    }
    const char *a = getenv("RAMDUMP_ARAM"); with_aram = a && atoi(a) > 0;
    const char *m = getenv("RAMDUMP_MAX"); if (m && atoi(m) > 0) maxn = atoi(m);
    rt_mkdirs(dir);
    on = 1;
    if (nlist) fprintf(stderr, "[ramdump] %d snapshot field(s) into %s%s\n", nlist, dir, with_aram ? " (+ ARAM)" : "");
    else fprintf(stderr, "[ramdump] a snapshot every %u fields from %u%s into %s%s\n", step, from, to ? " (to a limit)" : "",
                 dir, with_aram ? " (+ ARAM)" : "");
}

static void put(const char *what, unsigned field, const void *p, unsigned long n) {
    char path[1000]; snprintf(path, sizeof path, "%s/%s_%06u.bin", dir, what, field);
    FILE *f = fopen(path, "wb");
    if (!f) { fprintf(stderr, "[ramdump] cannot write %s\n", path); on = 0; return; }
    int ok = fwrite(p, 1, n, f) == n; ok = fclose(f) == 0 && ok;
    if (!ok) { fprintf(stderr, "[ramdump] writing %s failed (disk full?) - snapshots stop\n", path); on = 0; }
}

void ramdump_field(unsigned field) {
    if (on < 0) cfg();
    if (!on || !ramdump_due(field, from, step, to, list, nlist)) return;
    if (written >= maxn) { fprintf(stderr, "[ramdump] %d snapshots written - the limit (RAMDUMP_MAX); no more\n", maxn); on = 0; return; }
    put("ram", field, g_mem, 0x01800000);
    if (on && with_aram) put("aram", field, hw_aram(), 0x01000000);
    written++;
}
#endif
