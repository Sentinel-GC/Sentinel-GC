





#include <stdint.h>
#include "wavrate.h"
typedef int16_t s16_wr;
#define s16 s16_wr

int wavrate_put(WavRate *st, const s16 *in, int n, int in_rate, int out_rate, s16 *out, int cap) {
    if (in_rate == out_rate || in_rate <= 0 || out_rate <= 0) {
        int k = n < cap ? n : cap;
        for (int i = 0; i < 2 * k; i++) out[i] = in[i];
        if (n > 0) { st->prev[0] = in[2 * (n - 1)]; st->prev[1] = in[2 * (n - 1) + 1]; st->have = 1; }
        st->frac = 0;
        return k;
    }
    uint32_t step = (uint32_t)(((uint64_t)in_rate << 16) / (uint32_t)out_rate);
    int w = 0;
    if (!st->have && n > 0) { st->prev[0] = in[0]; st->prev[1] = in[1]; st->have = 1; }

    for (;;) {
        uint32_t ip = st->frac >> 16, f = st->frac & 0xFFFF;
        if ((int)ip >= n || w >= cap) break;
        for (int c = 0; c < 2; c++) {
            int32_t a = ip == 0 ? st->prev[c] : in[2 * (ip - 1) + c], b = in[2 * ip + c];
            out[2 * w + c] = (s16)(a + (((b - a) * (int32_t)f) >> 16));
        }
        w++; st->frac += step;
    }
    if (n > 0) { st->prev[0] = in[2 * (n - 1)]; st->prev[1] = in[2 * (n - 1) + 1]; }
    st->frac -= (uint32_t)n << 16 < st->frac ? (uint32_t)n << 16 : st->frac;
    return w;
}
#undef s16
