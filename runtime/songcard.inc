



enum { SC_W = 400, SC_H = 92, SC_R = 18, SC_SHOW_MS = 4500, SC_WIPE_MS = 280 };
static int songcard_inset(int y) {
    double d = y < SC_R ? SC_R - y - 0.5 : y >= SC_H - SC_R ? y - (SC_H - SC_R) + 0.5 : 0;
    return d > 0 ? (int)ceil(SC_R - sqrt(SC_R * SC_R - d * d)) : 0;
}

static void songcard_draw(Uint32 *px, const char *title, const char *album, const unsigned char *cov, int cw, int ch) {
    MC c = {px, SC_W, SC_H};
    for (int q = 0; q < SC_W * SC_H; q++) px[q] = 0xFF2d1416u;
    mc_rrect(&c, 0, 0, SC_W, SC_H, SC_R, MC_PANEL, 255, 0);
    mc_rrect(&c, 0.75, 0.75, SC_W - 1.5, SC_H - 1.5, SC_R - 0.75, MC_LINE, 255, 1.5);
    const int cx = 12, cy = 12, cs = SC_H - 24;
    mc_rrect(&c, cx, cy, cs, cs, 8, MC_DEEP, 255, 0);
    if (cov && cw > 0 && ch > 0) m2_rgb_fit(&c, cx + 2, cy + 2, cs - 4, cs - 4, cov, cw, ch, 0);
    else mc_icon(&c, IC_MUSIC, cx + cs * 0.22, cy + cs * 0.22, cs * 0.56 / 24.0, MC_DIM);
    mc_rrect(&c, cx, cy, cs, cs, 8, MC_LINE, 255, 1);
    const int tx = cx + cs + 14, tw = SC_W - tx - 16;
    mc_circle(&c, tx + 4, 21, 3.5, MC_GO, 255, 0);
    mc_text(&c, MF_SMALL, tx + 14, 13, "Now playing", MC_GO, 255);
    mc_text_fit(&c, MF_ROWB, tx, 33, tw, title && title[0] ? title : "?", MC_TEXT, 255);
    mc_text_fit(&c, MF_SMALL, tx, 62, tw, album ? album : "", MC_MUTED, 255);
}

static int songcard_runs(short *runs, int shown) {
    int n = 0, x0min = SC_W - (int)((long)SC_W * (shown < 0 ? 0 : shown > 1000 ? 1000 : shown) / 1000);
    for (int y = 0; y < SC_H; y++) { int in = songcard_inset(y), x0 = in > x0min ? in : x0min, x1 = SC_W - in;
        if (x1 > x0) { runs[3 * n] = (short)y; runs[3 * n + 1] = (short)x0; runs[3 * n + 2] = (short)x1; n++; } }
    return n;
}

static int songcard_shown(unsigned dt) {
    if (dt >= SC_SHOW_MS) return 0;
    double f = dt < SC_WIPE_MS ? (double)dt / SC_WIPE_MS : dt > SC_SHOW_MS - SC_WIPE_MS ? (double)(SC_SHOW_MS - dt) / SC_WIPE_MS : 1;
    f = 1 - (1 - f) * (1 - f) * (1 - f);
    return (int)(f * 1000 + 0.5);
}
