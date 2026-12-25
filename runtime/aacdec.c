








#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "aactab.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#define AAC_MAXCH 8
enum { ONLY_LONG, LONG_START, EIGHT_SHORT, LONG_STOP };
enum { ZERO_HCB = 0, NOISE_HCB = 13, INT_HCB2 = 14, INT_HCB = 15 };
static const int aac_rates[13] = {96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350};

typedef struct { int *t, n; } AHuff;
static AHuff aac_hsf, aac_hsp[11]; static int aac_ready;
static float aac_sine_l[1024], aac_sine_s[128], aac_kbd_l[1024], aac_kbd_s[128], aac_pow43[8192], aac_twl[1024], aac_tws[128];
#define AH_EMPTY (-0x7fffffff)
static void ah_build(AHuff *h, const void *codes, int wide, const uint8_t *bits, int n) {
    h->t = malloc(sizeof(int) * 2 * (n * 20 + 2)); h->n = 1; h->t[0] = h->t[1] = AH_EMPTY;
    for (int s = 0; s < n; s++) { uint32_t c = wide ? ((const uint32_t *)codes)[s] : ((const uint16_t *)codes)[s]; int l = bits[s], node = 0;
        for (int i = l - 1; i >= 0; i--) { int b = (c >> i) & 1, *slot = &h->t[node * 2 + b];
            if (!i) { *slot = -(s + 1); break; }
            if (*slot == AH_EMPTY) { *slot = h->n; h->t[h->n * 2] = h->t[h->n * 2 + 1] = AH_EMPTY; h->n++; }
            node = *slot; } }
}
static void kbd(float *w, double alpha, int n) {
    double *c = malloc(sizeof(double) * (n + 1)), sum = 0, a2 = (alpha * M_PI / n) * (alpha * M_PI / n);
    for (int i = 0; i <= n; i++) { double t = i * (double)(n - i) * a2, b = 1; for (int j = 50; j > 0; j--) b = b * t / ((double)j * j) + 1; sum += b; c[i] = sum; }
    for (int i = 0; i < n; i++) w[i] = (float)sqrt(c[i] / sum);
    free(c);
}
static void aac_init(void) {
    if (aac_ready) return; aac_ready = 1;
    ah_build(&aac_hsf, aac_sf_code, 1, aac_sf_bits, 121);
    for (int i = 0; i < 11; i++) ah_build(&aac_hsp[i], aac_codes[i], 0, aac_bits[i], aac_cbsize[i]);
    for (int i = 0; i < 1024; i++) aac_sine_l[i] = (float)sin(M_PI / 2048 * (i + 0.5));
    for (int i = 0; i < 128; i++) aac_sine_s[i] = (float)sin(M_PI / 256 * (i + 0.5));
    kbd(aac_kbd_l, 4, 1024); kbd(aac_kbd_s, 6, 128);
    for (int i = 0; i < 8192; i++) aac_pow43[i] = (float)pow(i, 4.0 / 3);
    for (int k = 0; k < 512; k++) { double a = -M_PI * (8 * k + 1) / (8.0 * 1024); aac_twl[2 * k] = (float)cos(a); aac_twl[2 * k + 1] = (float)sin(a); }
    for (int k = 0; k < 64; k++) { double a = -M_PI * (8 * k + 1) / (8.0 * 128); aac_tws[2 * k] = (float)cos(a); aac_tws[2 * k + 1] = (float)sin(a); }
}


static void a_fft(float *re, float *im, int n) {
    for (int i = 1, j = 0; i < n; i++) { int b = n >> 1; for (; j & b; b >>= 1) j ^= b; j ^= b; if (i < j) { float t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; } }
    for (int len = 2; len <= n; len <<= 1) { double a = -2 * M_PI / len;
        for (int k = 0; k < len / 2; k++) { float cr = (float)cos(a * k), ci = (float)sin(a * k);
            for (int i = 0; i < n; i += len) { int p = i + k, q = p + len / 2; float tr = re[q] * cr - im[q] * ci, ti = re[q] * ci + im[q] * cr;
                re[q] = re[p] - tr; im[q] = im[p] - ti; re[p] += tr; im[p] += ti; } } }
}
static void a_imdct(const float *X, float *y, int n) {
    int M = n / 2, Q = M / 2; const float *tw = n == 2048 ? aac_twl : aac_tws; float re[512], im[512], t[1024], sc = 2.0f / n;
    for (int k = 0; k < Q; k++) { float a = X[2 * k], b = X[M - 1 - 2 * k], c = tw[2 * k], s = tw[2 * k + 1]; re[k] = a * c - b * s; im[k] = a * s + b * c; }
    a_fft(re, im, Q);
    for (int k = 0; k < Q; k++) { float c = tw[2 * k], s = tw[2 * k + 1]; t[2 * k] = (re[k] * c - im[k] * s) * sc; t[M - 1 - 2 * k] = -(re[k] * s + im[k] * c) * sc; }
    for (int i = 0; i < M / 2; i++) y[i] = t[i + M / 2];
    for (int i = M / 2; i < 3 * M / 2; i++) y[i] = -t[3 * M / 2 - 1 - i];
    for (int i = 3 * M / 2; i < n; i++) y[i] = -t[i - 3 * M / 2];
}


typedef struct { int seq, shape, max_sfb, ngroups, glen[8], nwin; } Ics;
typedef struct {
    FILE *f; int mp4, ch, rate, sfi, chcfg, obj;
    uint32_t *off, *size; long nsamp, isamp; long skip, total, given;
    uint8_t *fb; int fblen, fbcap, bp;
    float ov[AAC_MAXCH][1024]; int pshape[AAC_MAXCH];
    float spec[2][1024]; Ics ics[2]; int cb[2][128], sf[2][128];
    int16_t out[1024 * AAC_MAXCH]; int outn, outpos, eof, cur; uint32_t rnd;
} Aac;
static uint32_t gb(Aac *d, int n) { uint32_t v = 0; for (int i = 0; i < n; i++) { int p = d->bp >> 3; v = v << 1 | (p < d->fblen ? (d->fb[p] >> (7 - (d->bp & 7))) & 1 : 0); d->bp++; } return v; }
static int hd(Aac *d, const AHuff *h) { int n = 0; for (int g = 0; g < 32; g++) { int c = h->t[n * 2 + (int)gb(d, 1)]; if (c == AH_EMPTY) return -1; if (c < 0) return -c - 1; n = c; } return -1; }

static int ics_info(Aac *d, Ics *s) {
    gb(d, 1); s->seq = gb(d, 2); s->shape = gb(d, 1);
    if (s->seq == EIGHT_SHORT) { s->max_sfb = gb(d, 4); int grp = gb(d, 7); s->ngroups = 1; s->glen[0] = 1; s->nwin = 8;
        for (int i = 0; i < 7; i++) { if (grp & (1 << (6 - i))) s->glen[s->ngroups - 1]++; else s->glen[s->ngroups++] = 1; }
        if (s->max_sfb > aac_nswb_short[d->sfi]) return 0; }
    else { s->max_sfb = gb(d, 6); s->ngroups = 1; s->glen[0] = 1; s->nwin = 1;
        if (gb(d, 1)) return 0;
        if (s->max_sfb > aac_nswb_long[d->sfi]) return 0; }
    return 1;
}
static int ics_tns_pulse_spec(Aac *d, int c, int global) {
    Ics *s = &d->ics[c]; int sh = s->seq == EIGHT_SHORT, nb = s->max_sfb, *cbv = d->cb[c], *sfv = d->sf[c];
    const uint16_t *swb = sh ? aac_swb_short[d->sfi] : aac_swb_long[d->sfi];

    for (int g = 0; g < s->ngroups; g++) { int k = 0, lb = sh ? 3 : 5, esc = (1 << lb) - 1;
        while (k < nb) { int cbn = gb(d, 4), len = 0, inc; if (cbn == 12) return 0;
            do { inc = gb(d, lb); len += inc; } while (inc == esc && d->bp < d->fblen * 8);
            if (k + len > nb) return 0; for (int i = 0; i < len; i++) cbv[g * 16 + k++] = cbn; } }

    int gsf = global, gis = 0, gns = global - 90, first_noise = 1;
    for (int g = 0; g < s->ngroups; g++) for (int b = 0; b < nb; b++) { int cbn = cbv[g * 16 + b], *v = &sfv[g * 16 + b];
        if (cbn == ZERO_HCB) { *v = 0; continue; }
        if (cbn == INT_HCB || cbn == INT_HCB2) { int x = hd(d, &aac_hsf); if (x < 0) return 0; gis += x - 60; *v = gis; continue; }
        if (cbn == NOISE_HCB) { if (first_noise) { gns += (int)gb(d, 9) - 256; first_noise = 0; } else { int x = hd(d, &aac_hsf); if (x < 0) return 0; gns += x - 60; } *v = gns; continue; }
        int x = hd(d, &aac_hsf); if (x < 0) return 0; gsf += x - 60; *v = gsf; }

    int np = 0, pst = 0, poff[4] = {0}, pamp[4] = {0};
    if (gb(d, 1)) { if (sh) return 0; np = gb(d, 2) + 1; pst = gb(d, 6); for (int i = 0; i < np; i++) { poff[i] = gb(d, 5); pamp[i] = gb(d, 4); } }

    int tn[8] = {0}, tlen[8][4], tord[8][4], tdir[8][4]; float tco[8][4][32];
    if (gb(d, 1)) for (int w = 0; w < s->nwin; w++) { tn[w] = gb(d, sh ? 1 : 2); if (!tn[w]) continue; int res = gb(d, 1);
        for (int f = 0; f < tn[w]; f++) { tlen[w][f] = gb(d, sh ? 4 : 6); tord[w][f] = gb(d, sh ? 3 : 5); tdir[w][f] = 0;
            if (tord[w][f]) { tdir[w][f] = gb(d, 1); int comp = gb(d, 1), bits = res + 3 - comp;
                double iqp = ((1 << (res + 2)) - 0.5) / (M_PI / 2), iqm = ((1 << (res + 2)) + 0.5) / (M_PI / 2);
                for (int i = 0; i < tord[w][f]; i++) { int v = gb(d, bits); if (v & (1 << (bits - 1))) v -= 1 << bits;
                    tco[w][f][i] = (float)sin(v / (v >= 0 ? iqp : iqm)); } } } }
    if (gb(d, 1)) return 0;

    int q[1024]; memset(q, 0, sizeof q);
    for (int g = 0, w0 = 0; g < s->ngroups; w0 += s->glen[g], g++) for (int b = 0; b < nb; b++) { int cbn = cbv[g * 16 + b];
        if (cbn == ZERO_HCB || cbn >= NOISE_HCB) continue;
        int quad = cbn <= 4, sgn = cbn == 1 || cbn == 2 || cbn == 5 || cbn == 6, lav = (int[]){0, 1, 1, 2, 2, 4, 4, 7, 7, 12, 12, 16}[cbn], mod = sgn ? 2 * lav + 1 : lav + 1;
        for (int w = w0; w < w0 + s->glen[g]; w++) for (int k = swb[b]; k < swb[b + 1]; k += quad ? 4 : 2) {
            int idx = hd(d, &aac_hsp[cbn - 1]); if (idx < 0) return 0; int v[4], nv = quad ? 4 : 2;
            if (quad) { v[0] = idx / 27; v[1] = idx / 9 % 3; v[2] = idx / 3 % 3; v[3] = idx % 3; } else { v[0] = idx / mod; v[1] = idx % mod; }
            for (int i = 0; i < nv; i++) { if (sgn) v[i] -= lav; else if (v[i] && gb(d, 1)) v[i] = -v[i]; }
            if (cbn == 11) for (int i = 0; i < 2; i++) if (v[i] == 16 || v[i] == -16) { int n = 0; while (gb(d, 1) && n < 9) n++; if (n > 8) return 0;
                int e = (1 << (n + 4)) + (int)gb(d, n + 4); v[i] = v[i] < 0 ? -e : e; }
            for (int i = 0; i < nv; i++) q[(sh ? w * 128 : 0) + k + i] = v[i];
        } }
    if (np) { int k = swb[pst < nb ? pst : nb]; for (int i = 0; i < np; i++) { k += poff[i]; if (k < 1024) q[k] += q[k] > 0 ? pamp[i] : -pamp[i]; } }

    float *x = d->spec[c]; memset(x, 0, sizeof(float) * 1024);
    for (int g = 0, w0 = 0; g < s->ngroups; w0 += s->glen[g], g++) for (int b = 0; b < nb; b++) { int cbn = cbv[g * 16 + b];
        if (cbn == ZERO_HCB || cbn == INT_HCB || cbn == INT_HCB2) continue;
        float gain = (float)pow(2.0, 0.25 * (sfv[g * 16 + b] - 100));
        for (int w = w0; w < w0 + s->glen[g]; w++) { int o = sh ? w * 128 : 0;
            if (cbn == NOISE_HCB) { float e = 0; for (int k = swb[b]; k < swb[b + 1]; k++) { d->rnd = d->rnd * 1664525u + 1013904223u; x[o + k] = (float)(int32_t)d->rnd; e += x[o + k] * x[o + k]; }
                float sc = (float)pow(2.0, 0.25 * (sfv[g * 16 + b])) / sqrtf(e > 0 ? e : 1); for (int k = swb[b]; k < swb[b + 1]; k++) x[o + k] *= sc; continue; }
            for (int k = swb[b]; k < swb[b + 1]; k++) { int v = q[o + k], a = abs(v); float m = a < 8192 ? aac_pow43[a] : (float)pow(a, 4.0 / 3); x[o + k] = (v < 0 ? -m : m) * gain; } } }

    int tmax = sh ? aac_tns_short[d->sfi] : aac_tns_long[d->sfi], nsw = sh ? aac_nswb_short[d->sfi] : aac_nswb_long[d->sfi];
    for (int w = 0; w < s->nwin; w++) { int top = nsw; float *xs = x + (sh ? w * 128 : 0);
        for (int f = 0; f < tn[w]; f++) { int bot = top - tlen[w][f]; if (bot < 0) bot = 0; int ord = tord[w][f];
            if (ord) { float lpc[32], tmp[32];
                for (int m = 0; m < ord; m++) { for (int i = 0; i < m; i++) tmp[i] = lpc[i] + tco[w][f][m] * lpc[m - 1 - i]; for (int i = 0; i < m; i++) lpc[i] = tmp[i]; lpc[m] = tco[w][f][m]; }
                int mx = tmax < nb ? tmax : nb, st = swb[bot < mx ? bot : mx], en = swb[top < mx ? top : mx], size = en - st, inc = 1, p = st;
                if (tdir[w][f]) { inc = -1; p = en - 1; }
                float hist[32] = {0};
                for (int m = 0; m < size; m++, p += inc) { float y = xs[p]; for (int i = 0; i < ord; i++) y -= lpc[i] * hist[i];
                    for (int i = ord - 1; i > 0; i--) hist[i] = hist[i - 1]; hist[0] = y; xs[p] = y; } }
            top = bot; } }
    return 1;
}
static void stereo(Aac *d, int msp, const int *ms) {
    Ics *s = &d->ics[0]; int sh = s->seq == EIGHT_SHORT; const uint16_t *swb = sh ? aac_swb_short[d->sfi] : aac_swb_long[d->sfi];
    for (int g = 0, w0 = 0; g < s->ngroups; w0 += s->glen[g], g++) for (int b = 0; b < s->max_sfb; b++) {
        int cr = d->cb[1][g * 16 + b], cl = d->cb[0][g * 16 + b], use = msp == 2 || (msp == 1 && ms[g * 16 + b]);
        for (int w = w0; w < w0 + s->glen[g]; w++) { int o = sh ? w * 128 : 0;
            if (cr == INT_HCB || cr == INT_HCB2) { float sc = (float)pow(2.0, -0.25 * d->sf[1][g * 16 + b]) * (cr == INT_HCB ? 1 : -1) * (use ? -1 : 1);
                for (int k = swb[b]; k < swb[b + 1]; k++) d->spec[1][o + k] = d->spec[0][o + k] * sc; }
            else if (use && cl < NOISE_HCB && cr < NOISE_HCB) for (int k = swb[b]; k < swb[b + 1]; k++) { float m = d->spec[0][o + k], sd = d->spec[1][o + k]; d->spec[0][o + k] = m + sd; d->spec[1][o + k] = m - sd; } } }
}
static void synth(Aac *d, int c, int oc) {
    Ics *s = &d->ics[c]; float buf[2048], y[2048]; int ps = d->pshape[oc];
    const float *ll = ps ? aac_kbd_l : aac_sine_l, *ls = ps ? aac_kbd_s : aac_sine_s, *rl = s->shape ? aac_kbd_l : aac_sine_l, *rs = s->shape ? aac_kbd_s : aac_sine_s;
    memset(buf, 0, sizeof buf);
    if (s->seq == EIGHT_SHORT) { for (int w = 0; w < 8; w++) { a_imdct(d->spec[c] + w * 128, y, 256);
            const float *L = w ? rs : ls; for (int i = 0; i < 128; i++) { buf[448 + w * 128 + i] += y[i] * L[i]; buf[448 + w * 128 + 128 + i] += y[128 + i] * rs[127 - i]; } } }
    else { a_imdct(d->spec[c], y, 2048);
        for (int i = 0; i < 1024; i++) buf[i] = s->seq == LONG_STOP ? (i < 448 ? 0 : i < 576 ? y[i] * ls[i - 448] : y[i]) : y[i] * ll[i];
        for (int i = 0; i < 1024; i++) { int j = 1024 + i; buf[j] = s->seq == LONG_START ? (i < 448 ? y[j] : i < 576 ? y[j] * rs[127 - (i - 448)] : 0) : y[j] * rl[1023 - i]; } }
    int map6[6] = {2, 0, 1, 4, 5, 3}, och = d->ch >= 6 && d->ch <= 8 && oc < 6 ? map6[oc] : oc;
    for (int i = 0; i < 1024; i++) { float v = d->ov[oc][i] + buf[i]; v = v > 32767 ? 32767 : v < -32768 ? -32768 : v; d->out[i * d->ch + och] = (int16_t)lrintf(v); d->ov[oc][i] = buf[1024 + i]; }
    d->pshape[oc] = s->shape;
}
static int raw_block(Aac *d) {
    int oc = 0; memset(d->out, 0, sizeof(int16_t) * 1024 * d->ch);
    for (int guard = 0; guard < 64; guard++) {
        int id = gb(d, 3); if (d->bp > d->fblen * 8) break;
        if (id == 7) break;
        if (id == 0 || id == 3) { gb(d, 4); int gg = gb(d, 8); if (!ics_info(d, &d->ics[0])) return 0; if (!ics_tns_pulse_spec(d, 0, gg)) return 0; }
        else if (id == 1) { gb(d, 4); int cw = gb(d, 1), msp = 0, ms[128] = {0};
            if (cw) { if (!ics_info(d, &d->ics[0])) return 0; d->ics[1] = d->ics[0]; msp = gb(d, 2);
                if (msp == 1) for (int g = 0; g < d->ics[0].ngroups; g++) for (int b = 0; b < d->ics[0].max_sfb; b++) ms[g * 16 + b] = gb(d, 1); }
            for (int c = 0; c < 2; c++) { int gg = gb(d, 8); if (!cw && !ics_info(d, &d->ics[c])) return 0; if (!ics_tns_pulse_spec(d, c, gg)) return 0; }
            if (cw) stereo(d, msp, ms);
            if (oc + 1 < d->ch) { synth(d, 0, oc); synth(d, 1, oc + 1); } oc += 2; continue; }
        else if (id == 4) { gb(d, 4); int al = gb(d, 1), n = gb(d, 8); if (n == 255) n += gb(d, 8); if (al) d->bp = (d->bp + 7) & ~7; d->bp += n * 8; continue; }
        else if (id == 6) { int n = gb(d, 4); if (n == 15) n += gb(d, 8) - 1; d->bp += n * 8; continue; }
        else return 0;
        if (oc < d->ch) synth(d, 0, oc); oc++;
    }
    return 1;
}


static uint32_t be32(const uint8_t *p) { return (uint32_t)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
static int asc(Aac *d, const uint8_t *p, int n) {
    d->fb = (uint8_t *)p; d->fblen = n; d->bp = 0;
    int obj = gb(d, 5); if (obj == 31) obj = 32 + gb(d, 6);
    int fi = gb(d, 4); int rate = fi == 15 ? (int)gb(d, 24) : fi < 13 ? aac_rates[fi] : 0; int cc = gb(d, 4);
    if (obj == 5 || obj == 29) { int efi = gb(d, 4); if (efi == 15) gb(d, 24); obj = gb(d, 5); }
    d->fb = NULL; d->fblen = 0;
    if (obj != 2 || !rate || cc < 1 || cc > 7) return 0;
    d->obj = obj; d->rate = rate; d->chcfg = cc; d->ch = cc == 7 ? 8 : cc;
    d->sfi = 0; while (d->sfi < 12 && aac_rates[d->sfi] > rate * 1.04) d->sfi++;
    return 1;
}
static int box_find(FILE *f, long start, long end, const char *type, long *bs, long *be) {
    long p = start;
    while (p + 8 <= end) { uint8_t h[16]; fseek(f, p, SEEK_SET); if (fread(h, 1, 8, f) != 8) return 0;
        uint64_t sz = be32(h); int hl = 8;
        if (sz == 1) { if (fread(h + 8, 1, 8, f) != 8) return 0; sz = (uint64_t)be32(h + 8) << 32 | be32(h + 12); hl = 16; } else if (sz == 0) sz = end - p;
        if (sz < 8 || p + (long)sz > end) return 0;
        if (!memcmp(h + 4, type, 4)) { *bs = p + hl; *be = p + (long)sz; return 1; }
        p += (long)sz; }
    return 0;
}
static uint8_t *box_read(FILE *f, long s, long e) { uint8_t *b = malloc(e - s + 1); if (!b) return NULL; fseek(f, s, SEEK_SET); if (fread(b, 1, e - s, f) != (size_t)(e - s)) { free(b); return NULL; } return b; }
static int mp4_open(Aac *d) {
    FILE *f = d->f; fseek(f, 0, SEEK_END); long end = ftell(f), ms, me, ts, te;
    if (!box_find(f, 0, end, "moov", &ms, &me)) return 0;
    for (long p = ms; box_find(f, p, me, "trak", &ts, &te); p = te) {
        long a, b, a2, b2, a3, b3, s0, s1;
        if (!box_find(f, ts, te, "mdia", &a, &b) || !box_find(f, a, b, "minf", &a2, &b2) || !box_find(f, a2, b2, "stbl", &a3, &b3)) continue;
        if (!box_find(f, a3, b3, "stsd", &s0, &s1)) continue;
        uint8_t *sd = box_read(f, s0, s1); if (!sd) return 0; long n = s1 - s0;

        int ok = 0;
        if (n > 16 + 28 && !memcmp(sd + 12, "mp4a", 4)) {
            for (long q = 16 + 28; q + 8 <= n; ) { long bl = be32(sd + q); if (bl < 8 || q + bl > n) break;
                if (!memcmp(sd + q + 4, "esds", 4)) { const uint8_t *e = sd + q + 12, *ee = sd + q + bl;
                    while (e < ee) { int tag = *e++; long len = 0; for (int i = 0; i < 4 && e < ee; i++) { int c = *e++; len = len << 7 | (c & 0x7f); if (!(c & 0x80)) break; }
                        if (tag == 3) { int fl = e[2]; e += 3; if (fl & 0x80) e += 2; if (fl & 0x40) e += 1 + *e; if (fl & 0x20) e += 2; continue; }
                        if (tag == 4) { e += 13; continue; }
                        if (tag == 5) { ok = asc(d, e, (int)len); break; }
                        e += len; } }
                q += bl; } }
        free(sd); if (!ok) continue;

        long zs, ze, cs, ce, hs, h_e; int co64 = 0;
        if (!box_find(f, a3, b3, "stsz", &zs, &ze) || !box_find(f, a3, b3, "stsc", &hs, &h_e)) return 0;
        if (!box_find(f, a3, b3, "stco", &cs, &ce)) { if (!box_find(f, a3, b3, "co64", &cs, &ce)) return 0; co64 = 1; }
        uint8_t *z = box_read(f, zs, ze), *c = box_read(f, cs, ce), *h = box_read(f, hs, h_e); if (!z || !c || !h) { free(z); free(c); free(h); return 0; }
        uint32_t fixed = be32(z + 4); long cnt = be32(z + 8), nch = be32(c + 4), nst = be32(h + 4);
        d->off = malloc(sizeof(uint32_t) * (cnt + 1)); d->size = malloc(sizeof(uint32_t) * (cnt + 1));
        if (!d->off || !d->size || (!fixed && 12 + cnt * 4 > ze - zs)) { free(z); free(c); free(h); return 0; }
        long si = 0;
        for (long ci = 0; ci < nch && si < cnt; ci++) { uint64_t o = co64 ? (uint64_t)be32(c + 8 + ci * 8) << 32 | be32(c + 12 + ci * 8) : be32(c + 8 + ci * 4);
            long spc = 1; for (long k = 0; k < nst; k++) if ((long)be32(h + 8 + k * 12) <= ci + 1) spc = be32(h + 12 + k * 12);
            for (long k = 0; k < spc && si < cnt; k++, si++) { d->size[si] = fixed ? fixed : be32(z + 12 + si * 4); d->off[si] = (uint32_t)o; o += d->size[si]; } }
        d->nsamp = si; free(z); free(c); free(h);

        long es, ee2, ls, le, mh, mhe;
        uint32_t mts = 0, mvts = 0; uint64_t dur = 0; int64_t mt = 0;
        if (box_find(f, a, b, "mdhd", &mh, &mhe)) { uint8_t *m = box_read(f, mh, mhe); if (m) { mts = m[0] ? be32(m + 20) : be32(m + 12); free(m); } }
        { long vs, ve; if (box_find(f, ms, me, "mvhd", &vs, &ve)) { uint8_t *m = box_read(f, vs, ve); if (m) { mvts = m[0] ? be32(m + 20) : be32(m + 12); free(m); } } }
        if (box_find(f, ts, te, "edts", &es, &ee2) && box_find(f, es, ee2, "elst", &ls, &le)) { uint8_t *l = box_read(f, ls, le);
            if (l && be32(l + 4) >= 1) { if (l[0]) { dur = (uint64_t)be32(l + 8) << 32 | be32(l + 12); mt = (int64_t)((uint64_t)be32(l + 16) << 32 | be32(l + 20)); }
                else { dur = be32(l + 8); mt = (int32_t)be32(l + 12); } }
            free(l); }
        if (mt > 0 && mts) d->skip = (long)(mt * (int64_t)d->rate / mts);
        if (dur && mvts) d->total = (long)(dur * d->rate / mvts);
        d->mp4 = 1; return 1;
    }
    return 0;
}
static int next_frame(Aac *d) {
    if (d->mp4) { if (d->isamp >= d->nsamp) return 0; uint32_t n = d->size[d->isamp];
        if ((int)n > d->fbcap) { d->fbcap = n + 1024; uint8_t *p = realloc(d->fb, d->fbcap); if (!p) return 0; d->fb = p; }
        fseek(d->f, d->off[d->isamp++], SEEK_SET); if (fread(d->fb, 1, n, d->f) != n) return 0; d->fblen = n; d->bp = 0; return 1; }
    uint8_t h[9];
    for (int guard = 0; guard < 1 << 16; guard++) {
        if (fread(h, 1, 7, d->f) != 7) return 0;
        if (h[0] != 0xff || (h[1] & 0xf6) != 0xf0) { fseek(d->f, -6, SEEK_CUR); continue; }
        int len = (h[3] & 3) << 11 | h[4] << 3 | h[5] >> 5, crc = !(h[1] & 1), hl = crc ? 9 : 7;
        if (crc && fread(h + 7, 1, 2, d->f) != 2) return 0;
        if (len < hl) continue;
        int n = len - hl; if (n > d->fbcap) { d->fbcap = n + 1024; uint8_t *p = realloc(d->fb, d->fbcap); if (!p) return 0; d->fb = p; }
        if (fread(d->fb, 1, n, d->f) != (size_t)n) return 0; d->fblen = n; d->bp = 0; return 1;
    }
    return 0;
}
void aac_close(void *h);
void *aac_open(FILE *f, int *rate, int *ch) {
    aac_init();
    Aac *d = calloc(1, sizeof(Aac)); if (!d) return NULL; d->f = f; d->rnd = 0x1f2e3d4c;
    uint8_t h[12]; rewind(f); if (fread(h, 1, 12, f) != 12) goto bad;
    if (!memcmp(h + 4, "ftyp", 4)) { if (!mp4_open(d)) goto bad; }
    else { long st = 0; if (!memcmp(h, "ID3", 3)) st = 10 + ((h[6] & 0x7f) << 21 | (h[7] & 0x7f) << 14 | (h[8] & 0x7f) << 7 | (h[9] & 0x7f));
        fseek(f, st, SEEK_SET); uint8_t a[7]; if (fread(a, 1, 7, f) != 7 || a[0] != 0xff || (a[1] & 0xf6) != 0xf0) goto bad;
        int prof = a[2] >> 6, fi = a[2] >> 2 & 15, cc = (a[2] & 1) << 2 | a[3] >> 6;
        if (prof != 1 || fi > 12 || cc < 1 || cc > 7) goto bad;
        d->rate = aac_rates[fi]; d->sfi = fi; d->chcfg = cc; d->ch = cc == 7 ? 8 : cc; fseek(f, st, SEEK_SET); }
    *rate = d->rate; *ch = d->ch; return d;
bad: aac_close(d); return NULL;
}
int aac_read(void *h, int16_t *out, int frames) {
    Aac *d = h; int got = 0;
    while (got < frames) {
        if (d->outpos < d->outn) { int k = d->outn - d->outpos; if (k > frames - got) k = frames - got;
            if (d->total && d->given + k > d->total) k = (int)(d->total - d->given); if (k <= 0) { d->eof = 1; break; }
            memcpy(out + (size_t)got * d->ch, d->out + (size_t)d->outpos * d->ch, sizeof(int16_t) * k * d->ch); d->outpos += k; got += k; d->given += k; continue; }
        if (d->eof || !next_frame(d)) { d->eof = 1; break; }
        if (!raw_block(d)) memset(d->out, 0, sizeof(int16_t) * 1024 * d->ch);
        d->outn = 1024; d->outpos = 0;
        if (d->skip) { int s = d->skip > 1024 ? 1024 : (int)d->skip; d->skip -= s; d->outpos = s; }
    }
    return got;
}
void aac_close(void *h) { Aac *d = h; if (!d) return; free(d->off); free(d->size); free(d->fb); free(d); }
