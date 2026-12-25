







#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#define OV_MAXCH 8

typedef struct { int dims, entries, lookup, *len; float *vq; int *tree, ntree; } OvBook;
typedef struct { int parts, pclass[32], cdim[16], csub[16], cmaster[16], subbook[16][8], mult, values, X[66], order[66]; } OvFloor;
typedef struct { int type, begin, end, psize, nclass, classbook, books[64][8]; } OvRes;
typedef struct { int submaps, steps, mag[256], ang[256], mux[OV_MAXCH], sfloor[16], sres[16]; } OvMap;
typedef struct { int block, map; } OvMode;
typedef struct {
    FILE *f; int ch, rate, bs[2];
    uint8_t *pk; int pklen, pkcap, pos, bit, eop;
    uint8_t seg[255]; int nseg, iseg; uint32_t serial; int have_serial, eos, page_eos; int64_t granule_end, out_total;
    int nbooks, nfloors, nres, nmaps, nmodes; OvBook *book; OvFloor *floor; OvRes *res; OvMap *map; OvMode mode[64];
    float *win[2]; float *buf[OV_MAXCH], *ov[OV_MAXCH]; int prev_n, ovlen, first;
    float *fftre, *fftim, *tw[2]; int16_t *out; int outn, outpos;
    float dbt[256];
} Ov;


static int ov_page(Ov *d) {
    uint8_t h[27];
    for (;;) {
        if (fread(h, 1, 27, d->f) != 27) return 0;
        if (memcmp(h, "OggS", 4)) return 0;
        uint32_t ser = h[14] | h[15] << 8 | h[16] << 16 | (uint32_t)h[17] << 24;
        int64_t gp = 0; for (int i = 7; i >= 0; i--) gp = gp << 8 | h[6 + i];
        int n = h[26]; uint8_t lac[255]; if (fread(lac, 1, n, d->f) != (size_t)n) return 0;
        int body = 0; for (int i = 0; i < n; i++) body += lac[i];
        if (d->have_serial && ser != d->serial) { fseek(d->f, body, SEEK_CUR); continue; }
        if (!d->have_serial) { d->serial = ser; d->have_serial = 1; }
        memcpy(d->seg, lac, n); d->nseg = n; d->iseg = 0;
        if (h[5] & 4) { d->page_eos = 1; d->granule_end = gp; }
        return 1;
    }
}
static int ov_packet(Ov *d) {
    d->pklen = 0;
    for (;;) {
        if (d->iseg >= d->nseg) { if (d->page_eos || !ov_page(d)) return 0; continue; }
        int l = d->seg[d->iseg++];
        if (d->pklen + l > d->pkcap) { d->pkcap = (d->pklen + l) * 2 + 4096; uint8_t *p = realloc(d->pk, d->pkcap); if (!p) return 0; d->pk = p; }
        if (l && fread(d->pk + d->pklen, 1, l, d->f) != (size_t)l) return 0;
        d->pklen += l;
        if (l < 255) { d->pos = 0; d->bit = 0; d->eop = 0; return 1; }
    }
}

static uint32_t ov_bits(Ov *d, int n) {
    uint32_t v = 0;
    for (int i = 0; i < n; i++) {
        if (d->pos >= d->pklen) { d->eop = 1; return v; }
        v |= (uint32_t)((d->pk[d->pos] >> d->bit) & 1) << i;
        if (++d->bit == 8) { d->bit = 0; d->pos++; }
    }
    return v;
}
static int ov_ilog(uint32_t x) { int n = 0; while (x) { n++; x >>= 1; } return n; }
static float ov_float(uint32_t x) { double m = x & 0x1fffff, e = (double)((x & 0x7fe00000) >> 21) - 788; double v = ldexp(m, (int)e); return (float)((x & 0x80000000) ? -v : v); }


#define OV_EMPTY (-0x7fffffff)
static int ov_tree_add(OvBook *b, char *full, int node, int depth, int l, int entry) {
    if (full[node]) return 0;
    int ok = 0;
    for (int c = 0; c < 2 && !ok; c++) {
        int ch = b->tree[node * 2 + c];
        if (depth + 1 == l) { if (ch == OV_EMPTY) { b->tree[node * 2 + c] = -(entry + 1); ok = 1; } continue; }
        if (ch < 0 && ch != OV_EMPTY) continue;
        if (ch == OV_EMPTY) { ch = b->ntree++; b->tree[ch * 2] = b->tree[ch * 2 + 1] = OV_EMPTY; full[ch] = 0; b->tree[node * 2 + c] = ch; }
        ok = ov_tree_add(b, full, ch, depth + 1, l, entry);
    }
    if (ok) { int a = b->tree[node * 2], z = b->tree[node * 2 + 1];
        full[node] = a != OV_EMPTY && (a < 0 || full[a]) && z != OV_EMPTY && (z < 0 || full[z]); }
    return ok;
}
static int ov_book(Ov *d, OvBook *b) {
    if (ov_bits(d, 24) != 0x564342) return 0;
    b->dims = ov_bits(d, 16); b->entries = ov_bits(d, 24); if (!b->dims || !b->entries) return 0;
    b->len = calloc(b->entries, sizeof(int)); if (!b->len) return 0;
    if (!ov_bits(d, 1)) { int sparse = ov_bits(d, 1);
        for (int i = 0; i < b->entries; i++) b->len[i] = (!sparse || ov_bits(d, 1)) ? (int)ov_bits(d, 5) + 1 : 0; }
    else { int cur = 0, l = ov_bits(d, 5) + 1;
        while (cur < b->entries) { int n = ov_bits(d, ov_ilog(b->entries - cur)); if (cur + n > b->entries || l > 32) return 0;
            for (int i = 0; i < n; i++) b->len[cur++] = l; l++; } }

    int used = 0; for (int i = 0; i < b->entries; i++) used += b->len[i] > 0;
    b->tree = malloc(sizeof(int) * 2 * (used * 33 + 2)); char *full = calloc(used * 33 + 2, 1); if (!b->tree || !full) { free(full); return 0; }
    b->ntree = 1; b->tree[0] = b->tree[1] = OV_EMPTY;
    for (int i = 0; i < b->entries; i++) if (b->len[i]) { if (!ov_tree_add(b, full, 0, 0, b->len[i], i) && used > 1) { free(full); return 0; } }
    free(full);
    if (used == 1) for (int i = 0; i < b->entries; i++) if (b->len[i]) { b->tree[0] = b->tree[1] = -(i + 1); }
    b->lookup = ov_bits(d, 4);
    if (b->lookup == 1 || b->lookup == 2) {
        float mn = ov_float(ov_bits(d, 32)), dl = ov_float(ov_bits(d, 32)); int vb = ov_bits(d, 4) + 1, seq = ov_bits(d, 1);
        long nv;
        if (b->lookup == 1) { nv = (long)floor(pow(b->entries, 1.0 / b->dims)); while (pow(nv + 1, b->dims) <= b->entries) nv++; while (nv > 0 && pow(nv, b->dims) > b->entries) nv--; }
        else nv = (long)b->entries * b->dims;
        uint32_t *mul = malloc(sizeof(uint32_t) * (nv ? nv : 1)); if (!mul) return 0;
        for (long i = 0; i < nv; i++) mul[i] = ov_bits(d, vb);
        b->vq = malloc(sizeof(float) * b->entries * b->dims); if (!b->vq) { free(mul); return 0; }
        for (int e = 0; e < b->entries; e++) { float last = 0; long div = 1;
            for (int i = 0; i < b->dims; i++) { long off = b->lookup == 1 ? (e / div) % nv : (long)e * b->dims + i;
                float v = mul[off] * dl + mn + last; if (seq) last = v; b->vq[e * b->dims + i] = v; if (b->lookup == 1) div *= nv; } }
        free(mul);
    } else if (b->lookup) return 0;
    return !d->eop;
}
static int ov_decode(Ov *d, OvBook *b) {
    int n = 0;
    for (int guard = 0; guard < 33; guard++) {
        int c = b->tree[n * 2 + (int)ov_bits(d, 1)];
        if (d->eop) return -1;
        if (c == OV_EMPTY) return -1;
        if (c < 0) return -c - 1;
        n = c;
    }
    return -1;
}


static int ov_setup(Ov *d) {
    d->nbooks = ov_bits(d, 8) + 1; d->book = calloc(d->nbooks, sizeof(OvBook)); if (!d->book) return 0;
    for (int i = 0; i < d->nbooks; i++) if (!ov_book(d, &d->book[i])) return 0;
    for (int i = ov_bits(d, 6) + 1; i > 0; i--) if (ov_bits(d, 16)) return 0;
    d->nfloors = ov_bits(d, 6) + 1; d->floor = calloc(d->nfloors, sizeof(OvFloor)); if (!d->floor) return 0;
    for (int i = 0; i < d->nfloors; i++) { OvFloor *F = &d->floor[i];
        if (ov_bits(d, 16) != 1) return 0;
        F->parts = ov_bits(d, 5); int maxc = -1;
        for (int p = 0; p < F->parts; p++) { F->pclass[p] = ov_bits(d, 4); if (F->pclass[p] > maxc) maxc = F->pclass[p]; }
        for (int c = 0; c <= maxc; c++) { F->cdim[c] = ov_bits(d, 3) + 1; F->csub[c] = ov_bits(d, 2); F->cmaster[c] = F->csub[c] ? (int)ov_bits(d, 8) : -1;
            if (F->cmaster[c] >= d->nbooks) return 0;
            for (int j = 0; j < (1 << F->csub[c]); j++) { F->subbook[c][j] = (int)ov_bits(d, 8) - 1; if (F->subbook[c][j] >= d->nbooks) return 0; } }
        F->mult = ov_bits(d, 2) + 1; int rb = ov_bits(d, 4);
        F->X[0] = 0; F->X[1] = 1 << rb; F->values = 2;
        for (int p = 0; p < F->parts; p++) for (int j = 0; j < F->cdim[F->pclass[p]]; j++) { if (F->values >= 65) return 0; F->X[F->values++] = ov_bits(d, rb); }
        for (int a = 0; a < F->values; a++) F->order[a] = a;
        for (int a = 1; a < F->values; a++) for (int b = a; b > 0 && F->X[F->order[b - 1]] > F->X[F->order[b]]; b--) { int t = F->order[b]; F->order[b] = F->order[b - 1]; F->order[b - 1] = t; }
    }
    d->nres = ov_bits(d, 6) + 1; d->res = calloc(d->nres, sizeof(OvRes)); if (!d->res) return 0;
    for (int i = 0; i < d->nres; i++) { OvRes *R = &d->res[i];
        R->type = ov_bits(d, 16); if (R->type > 2) return 0;
        R->begin = ov_bits(d, 24); R->end = ov_bits(d, 24); R->psize = ov_bits(d, 24) + 1; R->nclass = ov_bits(d, 6) + 1; R->classbook = ov_bits(d, 8);
        if (R->classbook >= d->nbooks) return 0;
        int casc[64];
        for (int c = 0; c < R->nclass; c++) { int lo = ov_bits(d, 3), hi = ov_bits(d, 1) ? (int)ov_bits(d, 5) : 0; casc[c] = hi << 3 | lo; }
        for (int c = 0; c < R->nclass; c++) for (int j = 0; j < 8; j++) { R->books[c][j] = (casc[c] >> j & 1) ? (int)ov_bits(d, 8) : -1; if (R->books[c][j] >= d->nbooks) return 0; }
    }
    d->nmaps = ov_bits(d, 6) + 1; d->map = calloc(d->nmaps, sizeof(OvMap)); if (!d->map) return 0;
    for (int i = 0; i < d->nmaps; i++) { OvMap *M = &d->map[i];
        if (ov_bits(d, 16)) return 0;
        M->submaps = ov_bits(d, 1) ? (int)ov_bits(d, 4) + 1 : 1;
        if (ov_bits(d, 1)) { M->steps = ov_bits(d, 8) + 1; int cb = ov_ilog(d->ch - 1);
            for (int s = 0; s < M->steps; s++) { M->mag[s] = ov_bits(d, cb); M->ang[s] = ov_bits(d, cb); if (M->mag[s] >= d->ch || M->ang[s] >= d->ch || M->mag[s] == M->ang[s]) return 0; } }
        if (ov_bits(d, 2)) return 0;
        for (int c = 0; c < d->ch; c++) M->mux[c] = M->submaps > 1 ? (int)ov_bits(d, 4) : 0;
        for (int s = 0; s < M->submaps; s++) { ov_bits(d, 8); M->sfloor[s] = ov_bits(d, 8); M->sres[s] = ov_bits(d, 8);
            if (M->sfloor[s] >= d->nfloors || M->sres[s] >= d->nres) return 0; }
    }
    d->nmodes = ov_bits(d, 6) + 1;
    for (int i = 0; i < d->nmodes; i++) { d->mode[i].block = ov_bits(d, 1); ov_bits(d, 16); ov_bits(d, 16); d->mode[i].map = ov_bits(d, 8); if (d->mode[i].map >= d->nmaps) return 0; }
    return ov_bits(d, 1) == 1 && !d->eop;
}


static void ov_fft(float *re, float *im, int n) {
    for (int i = 1, j = 0; i < n; i++) { int b = n >> 1; for (; j & b; b >>= 1) j ^= b; j ^= b; if (i < j) { float t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; } }
    for (int len = 2; len <= n; len <<= 1) { double a = -2 * M_PI / len; float wr = (float)cos(a), wi = (float)sin(a);
        for (int i = 0; i < n; i += len) { float cr = 1, ci = 0;
            for (int k = 0; k < len / 2; k++) { int p = i + k, q = p + len / 2; float tr = re[q] * cr - im[q] * ci, ti = re[q] * ci + im[q] * cr;
                re[q] = re[p] - tr; im[q] = im[p] - ti; re[p] += tr; im[p] += ti; float nr = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = nr; } } }
}
static void ov_imdct(Ov *d, int bi, const float *X, float *y) {
    int n = d->bs[bi], M = n / 2, Q = M / 2; float *re = d->fftre, *im = d->fftim, *tw = d->tw[bi];
    for (int k = 0; k < Q; k++) { float a = X[2 * k], b = X[M - 1 - 2 * k], c = tw[2 * k], s = tw[2 * k + 1]; re[k] = a * c - b * s; im[k] = a * s + b * c; }
    ov_fft(re, im, Q);
    float *t = malloc(sizeof(float) * M); if (!t) return;
    for (int k = 0; k < Q; k++) { float c = tw[2 * k], s = tw[2 * k + 1], r = re[k] * c - im[k] * s, i = re[k] * s + im[k] * c; t[2 * k] = r; t[M - 1 - 2 * k] = -i; }
    for (int i = 0; i < M / 2; i++) y[i] = t[i + M / 2];
    for (int i = M / 2; i < 3 * M / 2; i++) y[i] = -t[3 * M / 2 - 1 - i];
    for (int i = 3 * M / 2; i < n; i++) y[i] = -t[i - 3 * M / 2];
    free(t);
}


static int ov_rpoint(int x0, int y0, int x1, int y1, int X) { int dy = y1 - y0, adx = x1 - x0, ady = abs(dy), off = ady * (X - x0) / adx; return dy < 0 ? y0 - off : y0 + off; }
static void ov_line(int x0, int y0, int x1, int y1, int *v, int n) {
    int dy = y1 - y0, adx = x1 - x0, ady = abs(dy), base = dy / adx, x = x0, y = y0, err = 0, sy = dy < 0 ? base - 1 : base + 1;
    ady -= abs(base) * adx; if (x < n) v[x] = y;
    for (x = x0 + 1; x < x1; x++) { err += ady; if (err >= adx) { err -= adx; y += sy; } else y += base; if (x < n) v[x] = y; }
}
static int ov_floor(Ov *d, OvFloor *F, int n2, float *out) {
    static const int range[4] = {256, 128, 86, 64};
    if (!ov_bits(d, 1)) return 0;
    int R = range[F->mult - 1], Y[66], fy[66], st[66], rb = ov_ilog(R - 1), off = 2;
    Y[0] = ov_bits(d, rb); Y[1] = ov_bits(d, rb);
    for (int p = 0; p < F->parts; p++) { int c = F->pclass[p], cd = F->cdim[c], cb = F->csub[c], cs = (1 << cb) - 1, cv = 0;
        if (cb) { cv = ov_decode(d, &d->book[F->cmaster[c]]); if (cv < 0) return 0; }
        for (int j = 0; j < cd; j++) { int bk = F->subbook[c][cv & cs]; cv >>= cb;
            if (bk >= 0) { int v = ov_decode(d, &d->book[bk]); if (v < 0) return 0; Y[off++] = v; } else Y[off++] = 0; } }
    if (d->eop) return 0;
    fy[0] = Y[0]; fy[1] = Y[1]; st[0] = st[1] = 1;
    for (int i = 2; i < F->values; i++) {
        int lo = 0, hi = 1, lx = -1, hx = 1 << 30;
        for (int j = 0; j < i; j++) { if (F->X[j] < F->X[i] && F->X[j] > lx) { lx = F->X[j]; lo = j; } if (F->X[j] > F->X[i] && F->X[j] < hx) { hx = F->X[j]; hi = j; } }
        int pr = ov_rpoint(F->X[lo], fy[lo], F->X[hi], fy[hi], F->X[i]), v = Y[i], hr = R - pr, lr = pr, room = (hr < lr ? hr : lr) * 2;
        if (v) { st[lo] = st[hi] = st[i] = 1;
            if (v >= room) fy[i] = hr > lr ? v - lr + pr : pr - v + hr - 1;
            else fy[i] = (v & 1) ? pr - (v + 1) / 2 : pr + v / 2; }
        else { st[i] = 0; fy[i] = pr; }
    }
    int *line = malloc(sizeof(int) * n2); if (!line) return 0;
    for (int i = 0; i < n2; i++) line[i] = 0;
    int lx = 0, ly = fy[F->order[0]] * F->mult, hx = 0, hy = ly;
    for (int a = 1; a < F->values; a++) { int i = F->order[a]; if (!st[i]) continue;
        hy = fy[i] * F->mult; hx = F->X[i]; ov_line(lx, ly, hx, hy, line, n2); lx = hx; ly = hy; }
    if (hx < n2) ov_line(hx, hy, n2, hy, line, n2);
    for (int i = 0; i < n2; i++) { int v = line[i] < 0 ? 0 : line[i] > 255 ? 255 : line[i]; out[i] = d->dbt[v]; }
    free(line); return 1;
}


static void ov_residue(Ov *d, OvRes *R, float **v, int nch, const int *dnd, int n2) {
    int type = R->type, ch = nch, size = n2; float *iv = NULL; float *vv[OV_MAXCH]; int dd[OV_MAXCH];
    if (type == 2) { int any = 0; for (int c = 0; c < nch; c++) any |= !dnd[c]; if (!any) return;
        iv = calloc((size_t)n2 * nch, sizeof(float)); if (!iv) return; vv[0] = iv; dd[0] = 0; ch = 1; size = n2 * nch; }
    else for (int c = 0; c < nch; c++) { vv[c] = v[c]; dd[c] = dnd[c]; }
    int lb = R->begin < size ? R->begin : size, le = R->end < size ? R->end : size, nread = le - lb;
    OvBook *cb = &d->book[R->classbook]; int cpw = cb->dims, parts = nread / R->psize;
    if (nread > 0 && parts > 0) {
        int *cls = malloc(sizeof(int) * ch * (parts + cpw)); if (!cls) { free(iv); return; }
        for (int pass = 0; pass < 8; pass++) {
            int pc = 0;
            while (pc < parts) {
                if (pass == 0) for (int c = 0; c < ch; c++) if (!dd[c]) { int t = ov_decode(d, cb); if (t < 0) goto done;
                    for (int i = cpw - 1; i >= 0; i--) { cls[c * (parts + cpw) + pc + i] = t % R->nclass; t /= R->nclass; } }
                for (int i = 0; i < cpw && pc < parts; i++, pc++)
                    for (int c = 0; c < ch; c++) if (!dd[c]) {
                        int bk = R->books[cls[c * (parts + cpw) + pc]][pass]; if (bk < 0) continue;
                        OvBook *B = &d->book[bk]; if (!B->vq) continue;
                        int o = lb + pc * R->psize, dims = B->dims;
                        if (type == 0) { int step = R->psize / dims;
                            for (int k = 0; k < step; k++) { int e = ov_decode(d, B); if (e < 0) goto done; for (int j = 0; j < dims; j++) vv[c][o + k + j * step] += B->vq[e * dims + j]; } }
                        else for (int k = 0; k < R->psize;) { int e = ov_decode(d, B); if (e < 0) goto done; for (int j = 0; j < dims && k < R->psize; j++, k++) vv[c][o + k] += B->vq[e * dims + j]; }
                    }
            }
        }
done:   free(cls);
    }
    if (type == 2) { for (int i = 0; i < n2; i++) for (int c = 0; c < nch; c++) v[c][i] = iv[i * nch + c]; free(iv); }
}


static int ov_audio(Ov *d) {
    if (ov_bits(d, 1)) return 0;
    OvMode *md = &d->mode[ov_bits(d, ov_ilog(d->nmodes - 1))]; int bi = md->block, n = d->bs[bi], n2 = n / 2, pw = 0, nw = 0;
    if (bi) { pw = ov_bits(d, 1); nw = ov_bits(d, 1); }
    OvMap *M = &d->map[md->map];
    float *spec[OV_MAXCH], *flr[OV_MAXCH]; int used[OV_MAXCH], dnd[OV_MAXCH];
    for (int c = 0; c < d->ch; c++) { spec[c] = d->buf[c]; flr[c] = d->buf[c] + d->bs[1]; memset(spec[c], 0, sizeof(float) * n2);
        used[c] = ov_floor(d, &d->floor[M->sfloor[M->mux[c]]], n2, flr[c]); }
    for (int c = 0; c < d->ch; c++) dnd[c] = !used[c];
    for (int s = 0; s < M->steps; s++) if (used[M->mag[s]] || used[M->ang[s]]) dnd[M->mag[s]] = dnd[M->ang[s]] = 0;
    for (int s = 0; s < M->submaps; s++) { float *v[OV_MAXCH]; int dd[OV_MAXCH], k = 0;
        for (int c = 0; c < d->ch; c++) if (M->mux[c] == s) { v[k] = spec[c]; dd[k] = dnd[c]; k++; }
        ov_residue(d, &d->res[M->sres[s]], v, k, dd, n2); }
    for (int s = M->steps - 1; s >= 0; s--) { float *m = spec[M->mag[s]], *a = spec[M->ang[s]];
        for (int i = 0; i < n2; i++) { float mv = m[i], av = a[i], nm, na;
            if (mv > 0) { if (av > 0) { nm = mv; na = mv - av; } else { na = mv; nm = mv + av; } }
            else { if (av > 0) { nm = mv; na = mv + av; } else { na = mv; nm = mv - av; } }
            m[i] = nm; a[i] = na; } }
    int pn = d->first ? n : d->prev_n, outn = pn / 4 + n / 4;
    if (d->outn < outn * d->ch) { int16_t *o = realloc(d->out, sizeof(int16_t) * outn * d->ch); if (!o) return 0; d->out = o; }
    float *y = malloc(sizeof(float) * n); if (!y) return 0;

    int ln = bi && !pw ? d->bs[0] : n, rn = bi && !nw ? d->bs[0] : n, ls = n / 4 - ln / 4, le = n / 4 + ln / 4, rs = 3 * n / 4 - rn / 4, re = 3 * n / 4 + rn / 4;
    const float *wl = d->win[ln == d->bs[1] ? 1 : 0], *wr = d->win[rn == d->bs[1] ? 1 : 0];
    int shift = pn / 4 - n / 4;
    for (int c = 0; c < d->ch; c++) {
        if (used[c]) for (int i = 0; i < n2; i++) spec[c][i] *= flr[c][i]; else memset(spec[c], 0, sizeof(float) * n2);
        ov_imdct(d, bi, spec[c], y);
        for (int i = 0; i < n; i++) { float w = i < ls ? 0 : i < le ? wl[i - ls] : i < rs ? 1 : i < re ? wr[re - 1 - i] : 0; y[i] *= w; }
        float *o = d->ov[c];
        for (int i = ls; i < re; i++) { int p = i + shift; if (p >= 0 && p < d->ovlen) o[p] += y[i]; }
        for (int i = 0; i < outn; i++) { float s = o[i] * 32768.f; d->out[i * d->ch + c] = (int16_t)(s > 32767 ? 32767 : s < -32768 ? -32768 : lrintf(s)); }
        memmove(o, o + outn, sizeof(float) * (d->ovlen - outn)); memset(o + d->ovlen - outn, 0, sizeof(float) * outn);
    }
    free(y);
    d->prev_n = n; d->outpos = 0;
    if (d->first) { d->first = 0; d->outn = 0; return 1; }
    d->outn = outn;
    if (d->page_eos && d->iseg >= d->nseg && d->granule_end > 0 && d->out_total + d->outn > d->granule_end) d->outn = (int)(d->granule_end - d->out_total > 0 ? d->granule_end - d->out_total : 0);
    d->out_total += d->outn;
    return 1;
}

void ogg_close(void *h);
void *ogg_open(FILE *f, int *rate, int *ch) {
    Ov *d = calloc(1, sizeof(Ov)); if (!d) return NULL; d->f = f;
    if (!ov_packet(d) || d->pklen < 30 || ov_bits(d, 8) != 1 || memcmp(d->pk + 1, "vorbis", 6)) goto bad;
    d->pos = 7; d->bit = 0;
    if (ov_bits(d, 32) != 0) goto bad;
    d->ch = ov_bits(d, 8); d->rate = ov_bits(d, 32); ov_bits(d, 32); ov_bits(d, 32); ov_bits(d, 32);
    { int b = ov_bits(d, 8); d->bs[0] = 1 << (b & 15); d->bs[1] = 1 << (b >> 4); }
    if (d->ch < 1 || d->ch > OV_MAXCH || d->rate <= 0 || d->bs[0] < 64 || d->bs[1] > 8192 || d->bs[0] > d->bs[1]) goto bad;
    if (!ov_packet(d) || d->pk[0] != 3) goto bad;
    if (!ov_packet(d) || d->pk[0] != 5 || memcmp(d->pk + 1, "vorbis", 6)) goto bad;
    d->pos = 7; d->bit = 0; if (!ov_setup(d)) goto bad;
    for (int i = 0; i < 256; i++) d->dbt[i] = (float)(1.0649863e-07 * pow(1.0 / 1.0649863e-07, i / 255.0));
    for (int b = 0; b < 2; b++) { int n = d->bs[b], h = n / 2; d->win[b] = malloc(sizeof(float) * h); d->tw[b] = malloc(sizeof(float) * n / 2); if (!d->win[b] || !d->tw[b]) goto bad;
        for (int i = 0; i < h; i++) { double s = sin((i + 0.5) / h * M_PI / 2); d->win[b][i] = (float)sin(M_PI / 2 * s * s); }
        int M = n / 2; for (int k = 0; k < M / 2; k++) { double a = -M_PI * (8 * k + 1) / (8.0 * M); d->tw[b][2 * k] = (float)cos(a); d->tw[b][2 * k + 1] = (float)sin(a); } }
    d->fftre = malloc(sizeof(float) * d->bs[1] / 4); d->fftim = malloc(sizeof(float) * d->bs[1] / 4); if (!d->fftre || !d->fftim) goto bad;
    d->ovlen = d->bs[1] * 2;
    for (int c = 0; c < d->ch; c++) { d->buf[c] = malloc(sizeof(float) * d->bs[1] * 2); d->ov[c] = calloc(d->ovlen, sizeof(float)); if (!d->buf[c] || !d->ov[c]) goto bad; }
    d->first = 1; *rate = d->rate; *ch = d->ch; return d;
bad: ogg_close(d); return NULL;
}
int ogg_read(void *h, int16_t *out, int frames) {
    Ov *d = h; int got = 0;
    while (got < frames) {
        if (d->outpos < d->outn) { int k = d->outn - d->outpos; if (k > frames - got) k = frames - got;
            memcpy(out + (size_t)got * d->ch, d->out + (size_t)d->outpos * d->ch, sizeof(int16_t) * k * d->ch); d->outpos += k; got += k; continue; }
        if (d->eos) break;
        if (!ov_packet(d)) { d->eos = 1; break; }
        if (!ov_audio(d)) d->outn = d->outpos = 0;
    }
    return got;
}
void ogg_close(void *h) {
    Ov *d = h; if (!d) return;
    for (int i = 0; d->book && i < d->nbooks; i++) { free(d->book[i].len); free(d->book[i].vq); free(d->book[i].tree); }
    free(d->book); free(d->floor); free(d->res); free(d->map); free(d->pk); free(d->out); free(d->fftre); free(d->fftim);
    for (int b = 0; b < 2; b++) { free(d->win[b]); free(d->tw[b]); }
    for (int c = 0; c < OV_MAXCH; c++) { free(d->buf[c]); free(d->ov[c]); }
    free(d);
}
