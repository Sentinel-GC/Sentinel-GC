



#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
u32 g_ww_lo = 1, g_ww_hi = 0;
static u32 from_field, to_field = ~0u;
int main(int, char **);
#define OFS(p) ((long)((char *)(p) - (char *)main))
#define NW 64
static void *who[NW]; static unsigned long long hits[NW]; static u32 last_field[NW], last_addr[NW]; static int nwho;
extern u32 g_vi_fields;
void watch_summary(void) {
    static int done; if (done || g_ww_hi <= g_ww_lo) return; done = 1;
    for (int i = 0; i < nwho; i++)
        fprintf(stderr, "[watch] writer main%+ld: %llu stores, last at VI field %u (%08x)\n", OFS(who[i]), hits[i],
                last_field[i], last_addr[i]);
}
__attribute__((constructor)) static void ww_init(void) {
    const char *e = getenv("WWATCH");
    if (e && sscanf(e, "%x-%x", &g_ww_lo, &g_ww_hi) == 2) {
        g_ww_lo &= 0x01FFFFFF; g_ww_hi &= 0x01FFFFFF;
        if (getenv("WWATCH_FROM")) from_field = (u32)atoi(getenv("WWATCH_FROM"));
        if (getenv("WWATCH_TO")) to_field = (u32)atoi(getenv("WWATCH_TO"));
        fprintf(stderr, "[watch] stores to %08x-%08x, VI fields %u-%u\n", g_ww_lo, g_ww_hi, from_field, to_field);
        atexit(watch_summary);
    }
}
void write_watch_hit(u32 a, u32 v, int size, void *ret) {
    if (g_vi_fields < from_field || g_vi_fields > to_field) return;
    for (int i = 0; i < nwho; i++) if (who[i] == ret) { hits[i]++; last_field[i] = g_vi_fields; last_addr[i] = a; return; }
    if (nwho < NW) { who[nwho] = ret; hits[nwho] = 1; last_field[nwho] = g_vi_fields; last_addr[nwho++] = a; }
    fprintf(stderr, "[watch] new writer main%+ld: wr%d %08x <- %08x (VI field %u)\n", OFS(ret), size * 8, a, v, g_vi_fields);
}
