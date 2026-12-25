







#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "mp3tab.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
static const int mp3_freqs[3] = {44100, 48000, 32000};


typedef struct { uint32_t code; uint8_t len, x, y; } MHuff;
static MHuff *mp3_hl[16]; static int mp3_hn[16]; static int mp3_ready;
static float mp3_pow43[8207], mp3_win[4][36], mp3_cos36[36][18], mp3_cos12[12][6], mp3_synN[64][32], mp3_D[512];
static void mp3_init(void) {
    if (mp3_ready) return;
    const uint8_t *L = mp3_hufflens, *S = mp3_huffsym;
    for (int t = 1; t <= 15; t++) {
        int n = mp3_huffsize1[t - 1] + 1; MHuff *h = malloc(sizeof *h * (size_t)n); uint64_t code = 0;
        for (int j = 0; j < n; j++) { h[j].len = L[j]; h[j].code = (uint32_t)(code >> 0); h[j].x = S[j] >> 4; h[j].y = S[j] & 15; code += (uint64_t)1 << (32 - L[j]); }
        mp3_hl[t] = h; mp3_hn[t] = n; L += n; S += n;
    }
    for (int i = 0; i < 8207; i++) mp3_pow43[i] = (float)pow(i, 4.0 / 3.0);
    for (int i = 0; i < 36; i++) {
        mp3_win[0][i] = (float)sin(M_PI / 36 * (i + 0.5));
        mp3_win[1][i] = i < 18 ? (float)sin(M_PI / 36 * (i + 0.5)) : i < 24 ? 1.0f : i < 30 ? (float)sin(M_PI / 12 * (i - 18 + 0.5)) : 0.0f;
        mp3_win[3][i] = i < 6 ? 0.0f : i < 12 ? (float)sin(M_PI / 12 * (i - 6 + 0.5)) : i < 18 ? 1.0f : (float)sin(M_PI / 36 * (i + 0.5));
        mp3_win[2][i] = i < 12 ? (float)sin(M_PI / 12 * (i + 0.5)) : 0.0f;
        for (int k = 0; k < 18; k++) mp3_cos36[i][k] = (float)cos(M_PI / 72 * (2 * i + 1 + 18) * (2 * k + 1));
    }
    for (int i = 0; i < 12; i++) for (int k = 0; k < 6; k++) mp3_cos12[i][k] = (float)cos(M_PI / 24 * (2 * i + 1 + 6) * (2 * k + 1));
    for (int i = 0; i < 64; i++) for (int k = 0; k < 32; k++) mp3_synN[i][k] = (float)cos((16 + i) * (2 * k + 1) * M_PI / 64);
    for (int i = 0; i < 257; i++) { float v = (float)mp3_enwindow[i] / 65536.0f; mp3_D[i] = v; if (i) mp3_D[512 - i] = (i & 63) ? -v : v; }
    mp3_ready = 1;
}

typedef struct {
    uint8_t *data; size_t size, pos;
    uint8_t res[4096]; int resn;
    const uint8_t *bp; size_t bitpos, bitend;
    int rate, ch;
    float over[2][32][18];
    float V[2][1024]; int voff[2];
    int16_t out[1152 * 2]; int out_n, out_pos;
    int first; long skip, total, done;
} Mp3;

static uint32_t mb(Mp3 *d, int n) {
    uint32_t v = 0;
    for (int i = 0; i < n; i++) { v <<= 1; if (d->bitpos < d->bitend) v |= (d->bp[d->bitpos >> 3] >> (7 - (d->bitpos & 7))) & 1; d->bitpos++; }
    return v;
}
static int mp3_huff(Mp3 *d, int t, int *x, int *y) {
    MHuff *h = mp3_hl[t]; int n = mp3_hn[t];
    uint32_t peek = 0; size_t save = d->bitpos;
    for (int i = 0; i < 32; i++) { peek <<= 1; size_t b = save + (size_t)i; if (b < d->bitend) peek |= (d->bp[b >> 3] >> (7 - (b & 7))) & 1; }
    for (int j = 0; j < n; j++) {
        uint32_t m = h[j].len >= 32 ? 0xffffffffu : ~(0xffffffffu >> h[j].len);
        if ((peek & m) == h[j].code) { d->bitpos = save + h[j].len; *x = h[j].x; *y = h[j].y; return 0; }
    }
    return -1;
}

typedef struct { int p23, bigv, gg, sfc, ws, bt, mixed, tsel[3], sbg[3], r0, r1, preflag, sfs, c1t; } Gr;

static int mp3_frame(Mp3 *d) {
    for (;;) {
        if (d->pos + 4 > d->size) return -1;
        const uint8_t *h = d->data + d->pos;
        if (h[0] != 0xff || (h[1] & 0xe0) != 0xe0) { d->pos++; continue; }
        int ver = (h[1] >> 3) & 3, layer = (h[1] >> 1) & 3, prot = !(h[1] & 1), bri = h[2] >> 4, sri = (h[2] >> 2) & 3, pad = (h[2] >> 1) & 1;
        if (ver == 1 || layer != 1 || bri == 0 || bri == 15 || sri == 3) { d->pos++; continue; }
        int lsf = ver != 3, m25 = ver == 0, mode = h[3] >> 6, mext = (h[3] >> 4) & 3, nch = mode == 3 ? 1 : 2;
        int sr = mp3_freqs[sri] >> (lsf + m25), br = mp3_bitrate[lsf * 45 + 2 * 15 + bri];
        int flen = (lsf ? 72000 : 144000) * br / sr + pad;
        if (flen < 21 || d->pos + (size_t)flen > d->size) { if (d->pos + (size_t)flen > d->size && flen >= 21) return -1; d->pos++; continue; }
        if (d->pos + (size_t)flen + 2 <= d->size) {
            const uint8_t *n2 = d->data + d->pos + flen; if (!(n2[0] == 0xff && (n2[1] & 0xe0) == 0xe0) && d->pos + (size_t)flen + 4 < d->size) { d->pos++; continue; }
        }
        if (!d->rate) { d->rate = sr; d->ch = nch; }
        if (sr != d->rate) { d->pos += flen; continue; }
        int sis = lsf ? (nch == 1 ? 9 : 17) : (nch == 1 ? 17 : 32), off = 4 + (prot ? 2 : 0);
        const uint8_t *si = h + off; size_t sib = 0;
#define SB(n) ({ uint32_t _v = 0; for (int _i = 0; _i < (n); _i++) { _v = _v << 1 | ((si[sib >> 3] >> (7 - (sib & 7))) & 1); sib++; } _v; })
        int mdb = (int)SB(lsf ? 8 : 9); SB(lsf ? (nch == 1 ? 1 : 2) : (nch == 1 ? 5 : 3));
        int scfsi[2][4] = {{0}}; if (!lsf) for (int c = 0; c < nch; c++) for (int b = 0; b < 4; b++) scfsi[c][b] = (int)SB(1);
        int ngr = lsf ? 1 : 2; Gr G[2][2]; memset(G, 0, sizeof G);
        for (int g = 0; g < ngr; g++) for (int c = 0; c < nch; c++) {
            Gr *q = &G[g][c];
            q->p23 = (int)SB(12); q->bigv = (int)SB(9); q->gg = (int)SB(8); q->sfc = (int)SB(lsf ? 9 : 4); q->ws = (int)SB(1);
            if (q->ws) { q->bt = (int)SB(2); q->mixed = (int)SB(1); for (int r = 0; r < 2; r++) q->tsel[r] = (int)SB(5); for (int w = 0; w < 3; w++) q->sbg[w] = (int)SB(3);
                         q->r0 = q->bt == 2 && !q->mixed ? 8 : 7; q->r1 = 20 - q->r0; }
            else { for (int r = 0; r < 3; r++) q->tsel[r] = (int)SB(5); q->r0 = (int)SB(4); q->r1 = (int)SB(3); }
            if (!lsf) q->preflag = (int)SB(1);
            q->sfs = (int)SB(1); q->c1t = (int)SB(1);
        }
#undef SB
        if (!d->first) {
            d->first = 1; const uint8_t *x = h + off + sis;
            if (off + sis + 8 <= flen && (!memcmp(x, "Xing", 4) || !memcmp(x, "Info", 4))) {
                uint32_t fl = (uint32_t)x[4] << 24 | x[5] << 16 | x[6] << 8 | x[7], frames = 0; int o = 8;
                if (fl & 1) { frames = (uint32_t)x[o] << 24 | x[o + 1] << 16 | x[o + 2] << 8 | x[o + 3]; o += 4; }
                if (fl & 2) o += 4; if (fl & 4) o += 100; if (fl & 8) o += 4;
                int delay = 0, padding = 0;
                if (off + sis + o + 24 <= flen && (!memcmp(x + o, "LAME", 4) || !memcmp(x + o, "Lavc", 4) || !memcmp(x + o, "Lavf", 4))) {
                    delay = x[o + 21] << 4 | x[o + 22] >> 4; padding = (x[o + 22] & 15) << 8 | x[o + 23]; }
                d->skip = delay + 529;
                if (frames) d->total = (long)frames * (lsf ? 576 : 1152) - delay - padding;
                d->pos += flen; continue;
            }
        }

        int mdlen = flen - off - sis; if (mdlen < 0) { d->pos += flen; continue; }
        uint8_t buf[4096 + 2048]; int have = d->resn;
        memcpy(buf, d->res, (size_t)have); memcpy(buf + have, h + off + sis, (size_t)mdlen);
        int total = have + mdlen, start = have - mdb;
        int keep = total > 4096 ? 4096 : total; memcpy(d->res, buf + total - keep, (size_t)keep); d->resn = keep;
        d->pos += flen;
        if (start < 0) {
            memset(d->out, 0, sizeof d->out); d->out_n = 576 * ngr; d->out_pos = 0; return 0; }
        d->bp = buf + start; d->bitpos = 0; d->bitend = (size_t)(total - start) * 8;
        int si8 = sri + 3 * (lsf + m25); const uint8_t *bl = mp3_bandlong + 22 * si8, *bs = mp3_bandshort + 13 * si8;
        static float xr[2][576]; static int sf_l[2][22], sf_s[2][13][3], isv[2][576];
        int prev_l[2][22] = {{0}};
        for (int g = 0; g < ngr; g++) {
            int nz[2] = {0, 0};
            for (int c = 0; c < nch; c++) {
                Gr *q = &G[g][c]; size_t p2s = d->bitpos;

                if (!lsf) {
                    int s1 = mp3_slen[q->sfc], s2 = mp3_slen[16 + q->sfc];
                    if (q->ws && q->bt == 2) {
                        int sfb = 0;
                        if (q->mixed) { for (; sfb < 8; sfb++) sf_l[c][sfb] = (int)mb(d, s1); for (int b = 3; b < 6; b++) for (int w = 0; w < 3; w++) sf_s[c][b][w] = (int)mb(d, s1); }
                        else for (int b = 0; b < 6; b++) for (int w = 0; w < 3; w++) sf_s[c][b][w] = (int)mb(d, s1);
                        for (int b = 6; b < 12; b++) for (int w = 0; w < 3; w++) sf_s[c][b][w] = (int)mb(d, s2);
                        for (int w = 0; w < 3; w++) sf_s[c][12][w] = 0;
                    } else {
                        static const int grp[5] = {0, 6, 11, 16, 21};
                        for (int k = 0; k < 4; k++) for (int b = grp[k]; b < grp[k + 1]; b++)
                            sf_l[c][b] = g == 1 && scfsi[c][k] ? prev_l[c][b] : (int)mb(d, k < 2 ? s1 : s2);
                        sf_l[c][21] = 0;
                    }
                    for (int b = 0; b < 22; b++) prev_l[c][b] = sf_l[c][b];
                } else {
                    int sfc = q->sfc, slen[4] = {0}, ti, is_r = (mode == 1 && (mext & 1)) && c == 1;
                    if (!is_r) {
                        if (sfc < 400) { slen[0] = (sfc >> 4) / 5; slen[1] = (sfc >> 4) % 5; slen[2] = (sfc & 15) >> 2; slen[3] = sfc & 3; ti = 0; }
                        else if (sfc < 500) { sfc -= 400; slen[0] = (sfc >> 2) / 5; slen[1] = (sfc >> 2) % 5; slen[2] = sfc & 3; ti = 1; }
                        else { sfc -= 500; slen[0] = sfc / 3; slen[1] = sfc % 3; ti = 2; q->preflag = 1; }
                    } else {
                        sfc >>= 1;
                        if (sfc < 180) { slen[0] = sfc / 36; slen[1] = (sfc % 36) / 6; slen[2] = (sfc % 36) % 6; ti = 3; }
                        else if (sfc < 244) { sfc -= 180; slen[0] = (sfc % 64) >> 4; slen[1] = (sfc % 16) >> 2; slen[2] = sfc % 4; ti = 4; }
                        else { sfc -= 244; slen[0] = sfc / 3; slen[1] = sfc % 3; ti = 5; }
                    }
                    int bti = q->ws && q->bt == 2 ? (q->mixed ? 2 : 1) : 0, vals[54], nv = 0;
                    for (int k = 0; k < 4; k++) { int n = mp3_lsfnsf[ti * 12 + bti * 4 + k]; for (int i = 0; i < n; i++) vals[nv++] = (int)mb(d, slen[k]); }
                    int vi = 0;
                    if (bti == 0) { for (int b = 0; b < 21; b++) sf_l[c][b] = vi < nv ? vals[vi++] : 0; sf_l[c][21] = 0; }
                    else {
                        int b0 = 0; if (bti == 2) { for (int b = 0; b < 6; b++) sf_l[c][b] = vals[vi++]; b0 = 3; }
                        for (int b = b0; b < 12; b++) for (int w = 0; w < 3; w++) sf_s[c][b][w] = vi < nv ? vals[vi++] : 0;
                        for (int w = 0; w < 3; w++) sf_s[c][12][w] = 0;
                    }
                }

                size_t end = p2s + (size_t)q->p23; if (end > d->bitend) end = d->bitend;
                int is[576]; memset(is, 0, sizeof is);
                int r1s, r2s;
                if (q->ws) { r1s = q->bt == 2 && !q->mixed ? 3 * (bs[0] + bs[1] + bs[2]) : 0; if (!r1s) { for (int b = 0; b < 8; b++) r1s += bl[b]; } r2s = 576; }
                else { r1s = 0; for (int b = 0; b <= q->r0 && b < 22; b++) r1s += bl[b]; r2s = r1s; for (int b = q->r0 + 1; b <= q->r0 + q->r1 + 1 && b < 22; b++) r2s += bl[b]; }
                int bv = q->bigv * 2; if (bv > 576) bv = 576;
                int i = 0;
                for (; i < bv && d->bitpos < end; i += 2) {
                    int ts = q->tsel[i < r1s ? 0 : i < r2s ? 1 : 2], vt = mp3_huffdata[ts * 2], lb = mp3_huffdata[ts * 2 + 1], x = 0, y = 0;
                    if (vt) { if (mp3_huff(d, vt, &x, &y)) break;
                              if (x == 15 && lb) x += (int)mb(d, lb); if (x && mb(d, 1)) x = -x;
                              if (y == 15 && lb) y += (int)mb(d, lb); if (y && mb(d, 1)) y = -y; }
                    is[i] = x; is[i + 1] = y;
                }
                for (; i + 4 <= 576 && d->bitpos < end; ) {
                    int v = -1;
                    if (q->c1t) v = 15 - (int)mb(d, 4);
                    else {
                        uint32_t peek = 0; size_t s0 = d->bitpos;
                        for (int k = 0; k < 6; k++) { size_t b = s0 + (size_t)k; peek = peek << 1 | (b < d->bitend ? (d->bp[b >> 3] >> (7 - (b & 7))) & 1 : 0); }
                        for (int k = 0; k < 16; k++) { int L = mp3_quadbits[k]; if ((peek >> (6 - L)) == mp3_quadcodes[k]) { v = k; d->bitpos = s0 + (size_t)L; break; } }
                        if (v < 0) break;
                    }
                    int qv[4] = {(v >> 3) & 1, (v >> 2) & 1, (v >> 1) & 1, v & 1};
                    for (int k = 0; k < 4; k++) if (qv[k] && mb(d, 1)) qv[k] = -qv[k];
                    if (d->bitpos > end) break;
                    for (int k = 0; k < 4; k++) is[i + k] = qv[k];
                    i += 4;
                }
                nz[c] = i;
                d->bitpos = end;

                double gain = pow(2.0, 0.25 * (q->gg - 210)); float sfm = q->sfs ? 1.0f : 0.5f;
                int sfb = 0, bend = bl[0], shortpart = q->ws && q->bt == 2, longlim = q->mixed ? 36 : (shortpart ? 0 : 576);
                for (int k = 0; k < 576; k++) {
                    int a = is[k] < 0 ? -is[k] : is[k]; isv[c][k] = is[k];
                    if (!a) { xr[c][k] = 0; continue; }
                    double v = mp3_pow43[a > 8206 ? 8206 : a];
                    if (k < longlim) {
                        while (k >= bend && sfb < 21) { sfb++; bend += bl[sfb]; }
                        v *= gain * pow(2.0, -sfm * (sf_l[c][sfb] + q->preflag * mp3_pretab[22 + sfb]));
                    } else {
                        int b = 0, s = 0; while (b < 12 && k >= s + 3 * bs[b]) { s += 3 * bs[b]; b++; }
                        int w = (k - s) / bs[b];
                        v *= pow(2.0, 0.25 * (q->gg - 210 - 8 * q->sbg[w])) * pow(2.0, -sfm * sf_s[c][b][w]);
                    }
                    xr[c][k] = (float)(is[k] < 0 ? -v : v);
                }
            }

            if (nch == 2 && mode == 1) {
                Gr *q = &G[g][1]; int ms = mext & 2, ist = mext & 1, isstart = 576;
                if (ist) {
                    if (!(q->ws && q->bt == 2)) {
                        int last = 0; for (int k = 575; k >= 0; k--) if (isv[1][k]) { last = k + 1; break; }
                        int s = 0, b = 0; while (b < 22 && s + bl[b] <= last - 1 + (last ? 1 : 0)) { s += bl[b]; b++; } (void)0;
                        s = 0; for (b = 0; b < 22 && s < last; b++) s += bl[b];
                        isstart = s;
                        int bb = b, ss = s;
                        for (; bb < 22; bb++) {
                            int pos = bb < 21 ? sf_l[1][bb] : sf_l[1][20];
                            int illegal = lsf ? 0 : (pos == 7);
                            for (int k = ss; k < ss + bl[bb] && k < 576; k++) {
                                float m = xr[0][k];
                                if (illegal) { if (ms) { float r = xr[1][k]; xr[0][k] = (m + r) * 0.70710678118654752f; xr[1][k] = (m - r) * 0.70710678118654752f; } continue; }
                                if (!lsf) { double t = tan(pos * M_PI / 12); xr[0][k] = (float)(m * t / (1 + t)); xr[1][k] = (float)(m / (1 + t)); if (pos == 6) { xr[0][k] = m; xr[1][k] = 0; } }
                                else { double io = (q->sfc & 1) ? 0.840896415253714 : 0.707106781186548;
                                       if (pos == 0) xr[1][k] = m; else if (pos & 1) { xr[0][k] = (float)(m * pow(io, (pos + 1) / 2)); xr[1][k] = m; } else { xr[1][k] = (float)(m * pow(io, pos / 2)); } }
                            }
                            ss += bl[bb];
                        }
                    }
                }
                if (ms) for (int k = 0; k < isstart; k++) { float m = xr[0][k], s = xr[1][k]; xr[0][k] = (m + s) * 0.70710678118654752f; xr[1][k] = (m - s) * 0.70710678118654752f; }
            }
            (void)nz;

            static const float Ci[8] = {-0.6f, -0.535f, -0.33f, -0.185f, -0.095f, -0.041f, -0.0142f, -0.0037f};
            for (int c = 0; c < nch; c++) {
                Gr *q = &G[g][c]; float *x = xr[c]; int shortb = q->ws && q->bt == 2;
                if (shortb) {
                    float tmp[576]; int k0 = q->mixed ? 36 : 0, s = 0, b = 0;
                    memcpy(tmp, x, sizeof tmp);
                    for (b = 0, s = 0; b < 13; s += 3 * bs[b], b++) {
                        if (s < k0) continue;
                        for (int w = 0; w < 3; w++) for (int j = 0; j < bs[b]; j++) if (s + 3 * j + w < 576) x[s + 3 * j + w] = tmp[s + w * bs[b] + j];
                    }
                }
                int sbl = shortb ? (q->mixed ? 1 : 0) : 31;
                for (int sb = 0; sb < sbl; sb++) for (int k = 0; k < 8; k++) {
                    double cs = 1 / sqrt(1 + Ci[k] * Ci[k]), ca = Ci[k] * cs;
                    float lo = x[18 * sb + 17 - k], hi = x[18 * (sb + 1) + k];
                    x[18 * sb + 17 - k] = (float)(lo * cs - hi * ca); x[18 * (sb + 1) + k] = (float)(hi * cs + lo * ca);
                }
                float ts[18][32];
                for (int sb = 0; sb < 32; sb++) {
                    float y[36]; int bt = q->ws ? q->bt : 0; if (q->ws && q->bt == 2 && q->mixed && sb < 2) bt = 0;
                    const float *X = x + 18 * sb;
                    if (bt == 2) {
                        memset(y, 0, sizeof y);
                        for (int w = 0; w < 3; w++) for (int i = 0; i < 12; i++) {
                            double a = 0; for (int k = 0; k < 6; k++) a += X[3 * k + w] * mp3_cos12[i][k];
                            y[6 + 6 * w + i] += (float)(a * mp3_win[2][i]);
                        }
                    } else for (int i = 0; i < 36; i++) { double a = 0; for (int k = 0; k < 18; k++) a += X[k] * mp3_cos36[i][k]; y[i] = (float)(a * mp3_win[bt][i]); }
                    for (int i = 0; i < 18; i++) { float v = y[i] + d->over[c][sb][i]; d->over[c][sb][i] = y[18 + i]; ts[i][sb] = (sb & 1) && (i & 1) ? -v : v; }
                }
                for (int t = 0; t < 18; t++) {
                    float *V = d->V[c]; d->voff[c] = (d->voff[c] - 64) & 1023; float *v = V;
                    int o = d->voff[c];
                    for (int i = 0; i < 64; i++) { double a = 0; for (int k = 0; k < 32; k++) a += mp3_synN[i][k] * ts[t][k]; v[(o + i) & 1023] = (float)a; }
                    for (int j = 0; j < 32; j++) {
                        double a = 0;
                        for (int i = 0; i < 8; i++) {
                            a += v[(o + 128 * i + j) & 1023] * mp3_D[64 * i + j];
                            a += v[(o + 128 * i + 96 + j) & 1023] * mp3_D[64 * i + 32 + j];
                        }
                        double s = a * 32768.0; int iv = (int)lrint(s);
                        d->out[((g * 18 + t) * 32 + j) * nch + c] = (int16_t)(iv > 32767 ? 32767 : iv < -32768 ? -32768 : iv);
                    }
                }
            }
        }
        d->out_n = 576 * ngr; d->out_pos = 0;
        return 0;
    }
}

void *mp3_open(FILE *f, int *rate, int *ch) {
    mp3_init();
    if (fseek(f, 0, SEEK_END)) return NULL;
    long n = ftell(f); if (n < 64 || n > 400L * 1024 * 1024) return NULL;
    rewind(f);
    Mp3 *d = calloc(1, sizeof *d); if (!d) return NULL;
    d->data = malloc((size_t)n); d->size = (size_t)n;
    if (!d->data || fread(d->data, 1, (size_t)n, f) != (size_t)n) { free(d->data); free(d); return NULL; }
    if (!memcmp(d->data, "ID3", 3) && n > 10) d->pos = 10 + ((size_t)(d->data[6] & 127) << 21 | (size_t)(d->data[7] & 127) << 14 | (size_t)(d->data[8] & 127) << 7 | (d->data[9] & 127)) + (d->data[5] & 0x10 ? 10 : 0);
    size_t p0 = d->pos;
    if (mp3_frame(d) || !d->rate) { free(d->data); free(d); return NULL; }
    (void)p0;
    *rate = d->rate; *ch = d->ch;
    return d;
}
int mp3_read(void *hd, int16_t *out, int frames) {
    Mp3 *d = hd; int got = 0;
    while (got < frames) {
        if (d->out_pos >= d->out_n && mp3_frame(d)) break;
        if (d->skip > 0) { long k = d->out_n - d->out_pos; if (k > d->skip) k = d->skip; d->out_pos += (int)k; d->skip -= k; continue; }
        int k = d->out_n - d->out_pos; if (k > frames - got) k = frames - got;
        if (d->total > 0) { if (d->done >= d->total) break; if (d->done + k > d->total) k = (int)(d->total - d->done); }
        d->done += k;
        memcpy(out + (size_t)got * d->ch, d->out + (size_t)d->out_pos * d->ch, (size_t)k * d->ch * sizeof(int16_t));
        d->out_pos += k; got += k;
    }
    return got;
}
void mp3_close(void *hd) { Mp3 *d = hd; if (!d) return; free(d->data); free(d); }
