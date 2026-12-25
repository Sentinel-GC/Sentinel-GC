




#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    FILE *f;
    uint8_t buf[1 << 16]; int n, pos;
    uint64_t acc; int bits;
    int rate, ch, bps, maxblock;
    int32_t *sub[8];
    int16_t *out; int out_n, out_pos;
    int eof;
} Flac;

static int fl_byte(Flac *d) {
    if (d->pos >= d->n) { d->n = (int)fread(d->buf, 1, sizeof d->buf, d->f); d->pos = 0; if (d->n <= 0) { d->eof = 1; return -1; } }
    return d->buf[d->pos++];
}
static uint32_t fl_bits(Flac *d, int k) {
    if (!k) return 0;
    while (d->bits < k) { int b = fl_byte(d); if (b < 0) { b = 0; } d->acc = d->acc << 8 | (uint64_t)b; d->bits += 8; }
    d->bits -= k;
    return (uint32_t)((d->acc >> d->bits) & (k == 32 ? 0xffffffffu : ((1u << k) - 1)));
}
static int32_t fl_sbits(Flac *d, int k) { if (!k) return 0; uint32_t v = fl_bits(d, k); return (int32_t)(v << (32 - k)) >> (32 - k); }
static uint32_t fl_unary(Flac *d) { uint32_t n = 0; while (!fl_bits(d, 1)) { if (d->eof || ++n > (1u << 20)) return n; } return n; }
static void fl_align(Flac *d) { d->bits -= d->bits % 8; }


static void fl_utf8(Flac *d) {
    uint32_t b = fl_bits(d, 8); int n = 0;
    while (b & 0x80 && n < 7) { b <<= 1; n++; }
    for (int i = 1; i < n; i++) fl_bits(d, 8);
}
static int fl_residual(Flac *d, int32_t *r, int bs, int order) {
    int method = (int)fl_bits(d, 2), po = (int)fl_bits(d, 4), np = 1 << po, pb = method ? 5 : 4, esc = method ? 31 : 15;
    if (method > 1) return -1;
    int k = order;
    for (int p = 0; p < np; p++) {
        int cnt = (po == 0 ? bs : bs >> po) - (p == 0 ? order : 0);
        if (cnt < 0) return -1;
        int par = (int)fl_bits(d, pb);
        if (par == esc) { int nb = (int)fl_bits(d, 5); for (int i = 0; i < cnt; i++) r[k++] = fl_sbits(d, nb); }
        else for (int i = 0; i < cnt; i++) { uint32_t q = fl_unary(d), v = q << par | fl_bits(d, par); r[k++] = (int32_t)(v >> 1) ^ -(int32_t)(v & 1); }
    }
    return 0;
}
static int fl_subframe(Flac *d, int32_t *s, int bs, int bps) {
    if (fl_bits(d, 1)) return -1;
    int type = (int)fl_bits(d, 6), wasted = 0;
    if (fl_bits(d, 1)) { wasted = 1; while (!fl_bits(d, 1)) { if (d->eof) return -1; wasted++; } bps -= wasted; }
    if (bps <= 0 || bps > 32) return -1;
    if (type == 0) { int32_t v = fl_sbits(d, bps); for (int i = 0; i < bs; i++) s[i] = v; }
    else if (type == 1) { for (int i = 0; i < bs; i++) s[i] = fl_sbits(d, bps); }
    else if (type >= 8 && type <= 12) {
        int o = type - 8; if (o > bs) return -1;
        for (int i = 0; i < o; i++) s[i] = fl_sbits(d, bps);
        if (fl_residual(d, s, bs, o)) return -1;
        for (int i = o; i < bs; i++) {
            int64_t p = o == 0 ? 0 : o == 1 ? s[i - 1] : o == 2 ? 2LL * s[i - 1] - s[i - 2] : o == 3 ? 3LL * s[i - 1] - 3LL * s[i - 2] + s[i - 3]
                      : 4LL * s[i - 1] - 6LL * s[i - 2] + 4LL * s[i - 3] - s[i - 4];
            s[i] = (int32_t)(s[i] + p);
        }
    } else if (type >= 32) {
        int o = type - 31; if (o > bs) return -1;
        for (int i = 0; i < o; i++) s[i] = fl_sbits(d, bps);
        int prec = (int)fl_bits(d, 4) + 1; if (prec == 16) return -1;
        int shift = fl_sbits(d, 5); if (shift < 0) return -1;
        int32_t c[32]; for (int i = 0; i < o; i++) c[i] = fl_sbits(d, prec);
        if (fl_residual(d, s, bs, o)) return -1;
        for (int i = o; i < bs; i++) { int64_t a = 0; for (int j = 0; j < o; j++) a += (int64_t)c[j] * s[i - 1 - j]; s[i] += (int32_t)(a >> shift); }
    } else return -1;
    if (wasted) for (int i = 0; i < bs; i++) s[i] = (int32_t)((uint32_t)s[i] << wasted);
    return 0;
}
static int fl_frame(Flac *d) {
    fl_align(d);
    uint32_t sync = 0;
    for (int tries = 0; ; tries++) {
        int b = fl_byte(d); if (b < 0 || tries > (1 << 22)) return -1;
        sync = (sync << 8 | (uint32_t)b) & 0xffff;
        if ((sync & 0xfffe) == 0xfff8) break;
    }
    d->acc = 0; d->bits = 0;
    int bsc = (int)fl_bits(d, 4), src = (int)fl_bits(d, 4), cha = (int)fl_bits(d, 4), ssc = (int)fl_bits(d, 3); fl_bits(d, 1);
    fl_utf8(d);
    int bs = bsc == 1 ? 192 : bsc >= 2 && bsc <= 5 ? 576 << (bsc - 2) : bsc == 6 ? (int)fl_bits(d, 8) + 1 : bsc == 7 ? (int)fl_bits(d, 16) + 1 : bsc >= 8 ? 256 << (bsc - 8) : 0;
    if (src == 12) fl_bits(d, 8); else if (src == 13 || src == 14) fl_bits(d, 16);
    fl_bits(d, 8);
    static const int ssz[8] = {0, 8, 12, 0, 16, 20, 24, 32};
    int bps = ssc ? ssz[ssc] : d->bps, nch = cha < 8 ? cha + 1 : 2;
    if (bs <= 0 || bs > d->maxblock || !bps || nch > 8) return -1;
    for (int c = 0; c < nch; c++) {
        int b2 = bps + ((cha == 8 && c == 1) || (cha == 9 && c == 0) || (cha == 10 && c == 1));
        if (fl_subframe(d, d->sub[c], bs, b2)) return -1;
    }
    fl_align(d); fl_bits(d, 16);
    int32_t *L = d->sub[0], *R = d->sub[nch > 1 ? 1 : 0];
    if (cha == 8) for (int i = 0; i < bs; i++) R[i] = L[i] - R[i];
    else if (cha == 9) for (int i = 0; i < bs; i++) L[i] += R[i];
    else if (cha == 10) for (int i = 0; i < bs; i++) { int32_t m = L[i] << 1 | (R[i] & 1), s = R[i]; L[i] = (m + s) >> 1; R[i] = (m - s) >> 1; }
    int oc = d->ch, sh = bps - 16;
    for (int i = 0; i < bs; i++) for (int c = 0; c < oc; c++) {
        int32_t v = (c ? R : L)[i]; v = sh > 0 ? v >> sh : v << -sh;
        d->out[i * oc + c] = (int16_t)(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
    }
    d->out_n = bs; d->out_pos = 0;
    return 0;
}

void *flac_open(FILE *f, int *rate, int *ch) {
    Flac *d = calloc(1, sizeof *d); if (!d) return NULL;
    d->f = f;
    if (fl_bits(d, 32) != 0x664c6143u) { free(d); return NULL; }
    for (int last = 0; !last; ) {
        last = (int)fl_bits(d, 1); int type = (int)fl_bits(d, 7); uint32_t len = fl_bits(d, 24);
        if (d->eof) { free(d); return NULL; }
        if (type == 0 && len >= 34) {
            fl_bits(d, 16); d->maxblock = (int)fl_bits(d, 16); fl_bits(d, 24); fl_bits(d, 24);
            d->rate = (int)fl_bits(d, 20); int c = (int)fl_bits(d, 3) + 1; d->bps = (int)fl_bits(d, 5) + 1;
            fl_bits(d, 32); fl_bits(d, 4); for (uint32_t i = 18; i < len; i++) fl_bits(d, 8);
            d->ch = c > 2 ? 2 : c;
        } else for (uint32_t i = 0; i < len; i++) { fl_bits(d, 8); if (d->eof) { free(d); return NULL; } }
    }
    if (!d->rate || !d->maxblock || d->maxblock > 65535 || d->bps < 4) { free(d); return NULL; }
    for (int c = 0; c < 8; c++) if (!(d->sub[c] = calloc((size_t)d->maxblock, sizeof(int32_t)))) { for (int k = 0; k < c; k++) free(d->sub[k]); free(d); return NULL; }
    d->out = calloc((size_t)d->maxblock * 2, sizeof(int16_t));
    *rate = d->rate; *ch = d->ch;
    return d;
}
int flac_read(void *h, int16_t *out, int frames) {
    Flac *d = h; int got = 0;
    while (got < frames) {
        if (d->out_pos >= d->out_n && fl_frame(d)) break;
        int k = d->out_n - d->out_pos; if (k > frames - got) k = frames - got;
        memcpy(out + (size_t)got * d->ch, d->out + (size_t)d->out_pos * d->ch, (size_t)k * d->ch * sizeof(int16_t));
        d->out_pos += k; got += k;
    }
    return got;
}
void flac_close(void *h) { Flac *d = h; if (!d) return; for (int c = 0; c < 8; c++) free(d->sub[c]); free(d->out); free(d); }
