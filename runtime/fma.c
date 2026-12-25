









#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

typedef unsigned __int128 u128;

static inline uint64_t dbits(double d) { uint64_t u; memcpy(&u, &d, 8); return u; }
static inline double bitsd(uint64_t u) { double d; memcpy(&d, &u, 8); return d; }
static inline int msb128(u128 v) {
    uint64_t hi = (uint64_t)(v >> 64), lo = (uint64_t)v;
    return hi ? 127 - __builtin_clzll(hi) : (lo ? 63 - __builtin_clzll(lo) : -1);
}

static inline void decode(double x, uint64_t *m, int *e) {
    uint64_t u = dbits(x) & 0x7FFFFFFFFFFFFFFFull;
    int be = (int)(u >> 52);
    uint64_t f = u & 0xFFFFFFFFFFFFFull;
    if (be) { *m = f | (1ull << 52); *e = be - 1075; }
    else { int s = __builtin_clzll(f) - 11; *m = f << s; *e = -1074 - s; }
}

double fma_soft(double x, double y, double z) {

    if (!isfinite(x) || !isfinite(y) || !isfinite(z) || x == 0 || y == 0) {



        if (isfinite(x) && isfinite(y) && !isfinite(z)) return z;
        return x * y + z;
    }
    int sp = (int)((dbits(x) ^ dbits(y)) >> 63);
    uint64_t mx, my; int ex, ey;
    decode(x, &mx, &ex); decode(y, &my, &ey);
    u128 P = (u128)mx * my;
    int ep = ex + ey;
    int k = 125 - msb128(P); P <<= k; ep -= k;
    u128 S; int es, rs;
    if (z == 0) { S = P; es = ep; rs = sp; }
    else {
        int sz = (int)(dbits(z) >> 63);
        uint64_t mz; int ez;
        decode(z, &mz, &ez);
        u128 Z = (u128)mz << 73; ez -= 73;
        u128 big, small; int eb, sb, ss, d;
        if (ep > ez || (ep == ez && P >= Z)) { big = P; eb = ep; sb = sp; small = Z; ss = sz; d = ep - ez; }
        else { big = Z; eb = ez; sb = sz; small = P; ss = sp; d = ez - ep; }
        if (d >= 128) small = small != 0;
        else if (d) { u128 lost = small & ((((u128)1) << d) - 1); small >>= d; small |= lost != 0; }
        if (sb == ss) S = big + small; else S = big - small;
        if (S == 0) return 0.0;
        es = eb; rs = sb;
    }
    int m = msb128(S);
    int E = es + m;
    int lsb = E - 52 < -1074 ? -1074 : E - 52;
    int sh = lsb - es;
    uint64_t q;
    if (sh <= 0) q = (uint64_t)(S << -sh);
    else if (sh >= 129) q = 0;
    else {
        u128 rem, half;
        if (sh == 128) { q = 0; rem = S; half = ((u128)1) << 127; }
        else { q = (uint64_t)(S >> sh); rem = S & ((((u128)1) << sh) - 1); half = ((u128)1) << (sh - 1); }
        if (rem > half || (rem == half && (q & 1))) q++;
    }
    if (q == (1ull << 53)) { q >>= 1; lsb++; }
    uint64_t bits;
    if (q >= (1ull << 52)) {
        int be = lsb + 1075;
        bits = be >= 2047 ? 0x7FF0000000000000ull : ((uint64_t)be << 52) | (q & 0xFFFFFFFFFFFFFull);
    } else bits = q;
    return bitsd(bits | ((uint64_t)rs << 63));
}

#if defined(__x86_64__) || defined(__i386__)
#include <cpuid.h>
__attribute__((target("fma"))) double fma_hw(double a, double b, double c) { return __builtin_fma(a, b, c); }
static int cpu_has_fma(void) {
    unsigned a, b, c, d;
    if (!__get_cpuid(1, &a, &b, &c, &d)) return 0;
    if (!(c & (1u << 12)) || !(c & (1u << 27)) || !(c & (1u << 28))) return 0;
    unsigned lo, hi;
    __asm__ volatile("xgetbv" : "=a"(lo), "=d"(hi) : "c"(0));
    return (lo & 6) == 6;
}
#else
double fma_hw(double a, double b, double c) { return fma_soft(a, b, c); }
static int cpu_has_fma(void) { return 0; }
#endif

int g_fma_hw;
void fma_init(void) {
    const char *e = getenv("PPC_FMA");
    g_fma_hw = e && !strcmp(e, "soft") ? 0 : e && !strcmp(e, "hw") ? 1 : cpu_has_fma();

    static const double t[][4] = {
        {1.0 + 0x1p-52, 1.0 - 0x1p-53, -1.0, 0x1.ffffffffffffep-54},
        {0x1.fffffffffffffp+0, 0x1.0000000000001p+0, -0x1.0000000000000p+1, 0x1.ffffffffffffep-53},
        {0x1p-1022, 0x1p-52, 0x0p+0, 0x1p-1074},
        {-0x1p-600, 0x1p-600, 0.0, -0.0},
    };
    int bad = 0;
    for (unsigned i = 0; i < sizeof t / sizeof t[0]; i++) {
        double r = g_fma_hw ? fma_hw(t[i][0], t[i][1], t[i][2]) : fma_soft(t[i][0], t[i][1], t[i][2]);
        if (dbits(r) != dbits(t[i][3])) bad++;
    }
    fprintf(stderr, "[sys] fused multiply-add: %s%s\n", g_fma_hw ? "CPU instruction (exact)" : "exact software (no FMA instruction on this CPU)",
            bad ? " - SELF-CHECK FAILED: physics may differ from the GameCube (tell the developer)" : "");
}
