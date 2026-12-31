











#include "ppc.h"
#include <stdio.h>
#include <string.h>

typedef struct { u32 addr, size, used_blocks, free_bytes, largest; } PoolInfo;

static u32 be32(const u8 *m, u32 o) { return (u32)m[o] << 24 | (u32)m[o + 1] << 16 | (u32)m[o + 2] << 8 | m[o + 3]; }


int poolfull_scan(const u8 *mem, u32 bytes, PoolInfo *out, int max) {
    int n = 0;
    if (!mem || bytes < 0x100) return 0;
    for (u32 a = 0; a + 0x90 <= bytes; a += 4) {
        u32 st = be32(mem, a + 0x30);
        if (st != 0x80000000u + a + 0x90) continue;
        u32 en = be32(mem, a + 0x34), sz = be32(mem, a + 0x38);
        if (en <= st || en - st != sz || sz < 0x1000 || en > 0x80000000u + bytes) continue;
        PoolInfo p = { 0x80000000u + a, sz, 0, 0, 0 };
        u32 q = be32(mem, a + 0x78);
        for (u32 k = 0; k < sz / 16 + 1 && q >= st && q + 16 <= en && !(q & 3); k++) {
            u32 s = be32(mem, q - 0x80000000u + 4);
            if (s > sz) break;
            p.free_bytes += s; if (s > p.largest) p.largest = s;
            q = be32(mem, q - 0x80000000u + 12);
        }
        q = be32(mem, a + 0x80);
        for (u32 k = 0; k < sz / 16 + 1 && q >= st && q + 16 <= en && !(q & 3); k++) {
            if (mem[q - 0x80000000u] != 'H' || mem[q - 0x80000000u + 1] != 'M') break;
            p.used_blocks++;
            q = be32(mem, q - 0x80000000u + 12);
        }
        if (!p.used_blocks) continue;
        if (n < max) out[n] = p;
        n++;
    }
    return n < max ? n : max;
}

int poolfull_full(const PoolInfo *p) { return p->used_blocks >= 64 && p->largest < p->size / 1024; }


int poolfull_note(const u8 *mem, u32 bytes, FILE *f) {
    PoolInfo p[64]; int n = poolfull_scan(mem, bytes, p, 64), said = 0;
    for (int i = 0; i < n; i++) if (poolfull_full(&p[i])) {
        fprintf(f, "[crash] the game's own memory pool at %08x is full (%u KB in all, %u pieces in use, largest free piece %u bytes): "
                   "the game ran out of memory and could not make an object - a cheat that adds objects can do this "
                   "(switch it off, or pick fewer of them, then play again)\n", p[i].addr, p[i].size >> 10, p[i].used_blocks, p[i].largest);
        said++;
    }
    return said;
}

void poolfull_crash_note(void) { extern u8 *g_mem; if (g_mem) poolfull_note(g_mem, 0x01800000u, stderr); }
