
















#ifndef BARGLOW_H
#define BARGLOW_H
#include <math.h>
#include <stdlib.h>
#include <string.h>
#define BG_W 64
#define BG_H 36
#define BG_MAXPAD 48
typedef struct {
    float acc[BG_H][BG_W][3];
    int have;
    int top, bot;
    int cand_top, cand_bot; unsigned since_top, since_bot;
    unsigned ver;
} BarGlow;
static int bg_row_black(const unsigned char *row, int w) {
    for (int x = 0; x < w; x++) { const unsigned char *p = row + 4 * x; if (p[0] > 14 || p[1] > 14 || p[2] > 14) return 0; }
    return 1;
}

static void bg_feed(BarGlow *g, const unsigned char *px, int w, int h, unsigned now_ms, int bands) {
    if (w != BG_W || h != BG_H) return;
    const float ease = g->have ? 0.6f : 1.0f;
    for (int y = 0; y < BG_H; y++) {
        const unsigned char *row = px + (size_t)(BG_H - 1 - y) * BG_W * 4;
        for (int x = 0; x < BG_W; x++) for (int c = 0; c < 3; c++)
            g->acc[y][x][c] += (row[4 * x + c] / 255.0f - g->acc[y][x][c]) * ease;
    }
    g->have = 1;
    int t = 0, b = 0;
    if (bands) {
        while (t < BG_H / 3 && bg_row_black(px + (size_t)(BG_H - 1 - t) * BG_W * 4, BG_W)) t++;
        while (b < BG_H / 3 && bg_row_black(px + (size_t)b * BG_W * 4, BG_W)) b++;
        if (t < 2) t = 0;
        if (b < 2) b = 0;
        if (t == BG_H / 3 && b == BG_H / 3 && bg_row_black(px + (size_t)(BG_H / 2) * BG_W * 4, BG_W)) t = b = 0;
    }

    if (t < g->top) g->top = t;
    if (t != g->cand_top) { g->cand_top = t; g->since_top = now_ms; }
    else if (t > g->top && now_ms - g->since_top >= 1000) g->top = t;
    if (b < g->bot) g->bot = b;
    if (b != g->cand_bot) { g->cand_bot = b; g->since_bot = now_ms; }
    else if (b > g->bot && now_ms - g->since_bot >= 1000) g->bot = b;
    g->ver++;
}



static int bg_build(const BarGlow *g, int pw, int ph, int reach_lv, int sat_lv, unsigned char *out, int cap, int *ow, int *oh, int *padx, int *pady) {
    if (!g->have || reach_lv <= 0 || pw <= 0 || ph <= 0) return 0;
    int ch = BG_H - g->top - g->bot; if (ch < 4) return 0;
    float sx = (float)pw / BG_W, sy = (float)ph / BG_H;
    float reach = 26.0f * 4.6f * reach_lv / 5.0f * (ph / 1080.0f > 0.5f ? ph / 1080.0f : 0.5f);
    int px = (int)ceilf(reach / sx) + 1, py = (int)ceilf(reach / sy) + 1;
    if (py < g->top + 1) py = g->top + 1;
    if (py < g->bot + 1) py = g->bot + 1;
    if (px > BG_MAXPAD) px = BG_MAXPAD;
    if (py > BG_MAXPAD) py = BG_MAXPAD;
    int w = BG_W + 2 * px, h = ch + 2 * py;
    if (w * h * 4 > cap) return 0;

    static float bl[BG_H][BG_W][3];
    for (int y = 0; y < ch; y++) for (int x = 0; x < BG_W; x++) for (int c = 0; c < 3; c++) {
        float s = 0, n = 0;
        for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++) {
            int yy = y + dy, xx = x + dx; if (yy < 0 || yy >= ch || xx < 0 || xx >= BG_W) continue;
            float k = (dy ? 1 : 2) * (dx ? 1 : 2); s += g->acc[g->top + yy][xx][c] * k; n += k;
        }
        bl[y][x][c] = s / n;
    }
    const float st = sat_lv / 5.0f, alpha = fminf(1.0f, 0.72f * st), satb = 1.3f + 0.15f * (st > 1 ? st - 1 : 0);
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        int cx = x - px, cy = y - py;
        float ox = cx < 0 ? -cx - 0.5f : cx >= BG_W ? cx - BG_W + 0.5f : 0, oy = cy < 0 ? -cy - 0.5f : cy >= ch ? cy - ch + 0.5f : 0;
        float d = sqrtf((ox * sx) * (ox * sx) + (oy * sy) * (oy * sy));
        float f = d >= reach ? 0 : 1 - d / reach; f = f * f * alpha;
        if (cx < 0) cx = 0; if (cx >= BG_W) cx = BG_W - 1; if (cy < 0) cy = 0; if (cy >= ch) cy = ch - 1;
        const float *c = bl[cy][cx]; float l = 0.299f * c[0] + 0.587f * c[1] + 0.114f * c[2];
        unsigned char *o = out + ((size_t)y * w + x) * 4;
        for (int k = 0; k < 3; k++) { float v = (l + (c[k] - l) * satb) * f; o[k] = (unsigned char)(v <= 0 ? 0 : v >= 1 ? 255 : v * 255 + 0.5f); }
        o[3] = 255;
    }
    *ow = w; *oh = h; *padx = px; *pady = py;
    return 1;
}

static int bg_on = -1, bg_bands = -1, bg_reach = 5, bg_sat = 5;
static void bg_load(void) {
    if (bg_on >= 0) return;
    const char *e = getenv("BAR_GLOW"); bg_on = !(e && *e == '0');
    e = getenv("BAR_GLOW_BANDS"); bg_bands = !(e && *e == '0');
    e = getenv("BAR_GLOW_REACH"); if (e && *e) { int v = atoi(e); bg_reach = v < 0 ? 0 : v > 20 ? 20 : v; }
    e = getenv("BAR_GLOW_SAT"); if (e && *e) { int v = atoi(e); bg_sat = v < 1 ? 1 : v > 10 ? 10 : v; }
}
#endif
