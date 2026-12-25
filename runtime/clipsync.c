

















#include <stdint.h>
#include <string.h>
#include "clipsync.h"
#define CS_RATE 48000
#define CS_QUIET 1200.0
#define CS_GAP 4800.0
#define CS_KEEP 1200.0
#define CS_SLOW 0.03
#define CS_FAST 0.02
int clipsync_put(ClipSync *st, const int16_t *in, int n, int rate, unsigned long long clock, int16_t *out, int cap) {
    int w = 0;
    if (n <= 0 || rate <= 0 || cap <= 0) return 0;
    double behind = (double)clock - (double)st->written;
    if (!st->started) { st->started = 1; st->lag = behind < CS_GAP ? behind : CS_KEEP; }
    if (behind > CS_GAP) {
        unsigned long long z = (unsigned long long)(behind - CS_KEEP);
        if (z > (unsigned long long)cap) z = (unsigned long long)cap;
        memset(out, 0, (size_t)z * 4);
        w = (int)z; st->written += z; st->silence += z;
        behind -= (double)z; st->lag = behind;
    }
    {
        double a = (double)n * CS_RATE / rate / CS_RATE;
        if (a > 1) a = 1;
        st->lag += (behind - st->lag) * a;
    }
    double r = 1.0;
    if (st->lag > CS_QUIET) r = 1.0 + (st->lag - CS_QUIET) / CS_RATE;
    else if (st->lag < -CS_QUIET) r = 1.0 + (st->lag + CS_QUIET) / CS_RATE;
    if (r > 1.0 + CS_SLOW) r = 1.0 + CS_SLOW;
    if (r < 1.0 - CS_FAST) r = 1.0 - CS_FAST;
    int in_rate = rate;
    if (r != 1.0) { in_rate = (int)(rate / r + 0.5); if (in_rate == CS_RATE) in_rate = CS_RATE - 1; }
    int m = wavrate_put(&st->wr, in, n, in_rate, CS_RATE, out + 2 * w, cap - w);
    if (r != 1.0) st->stretched += (unsigned long long)m;
    st->written += (unsigned long long)m;
    return w + m;
}
