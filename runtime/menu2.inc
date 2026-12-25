









#include "menu_font2.inc"

typedef struct { Uint32 *p; int w, h; } MC;


static inline void mc_put(MC *c, int x, int y, Uint32 rgb, int a) {
    if ((unsigned)x >= (unsigned)c->w || (unsigned)y >= (unsigned)c->h || a <= 0) return;
    Uint32 *o = c->p + (size_t)y * c->w + x, q = *o;
    if (a >= 255) { *o = 0xFF000000u | (rgb & 0xFF) << 16 | (rgb & 0xFF00) | (rgb >> 16 & 0xFF); return; }
    unsigned r = q & 255, g = q >> 8 & 255, b = q >> 16 & 255;
    r = (((rgb >> 16) & 255) * a + r * (255 - a)) / 255; g = (((rgb >> 8) & 255) * a + g * (255 - a)) / 255; b = ((rgb & 255) * a + b * (255 - a)) / 255;
    *o = 0xFF000000u | b << 16 | g << 8 | r;
}
static inline double mc_clamp01(double v) { return v < 0 ? 0 : v > 1 ? 1 : v; }

static double mc_sd_rbox(double px, double py, double cx, double cy, double hw, double hh, double r) {
    double qx = fabs(px - cx) - hw + r, qy = fabs(py - cy) - hh + r;
    double ox = qx > 0 ? qx : 0, oy = qy > 0 ? qy : 0, in = qx > qy ? qx : qy;
    return sqrt(ox * ox + oy * oy) + (in < 0 ? in : 0) - r;
}

static void mc_rrect(MC *c, double x, double y, double w, double h, double r, Uint32 rgb, int a, double ring) {
    if (r > w / 2) r = w / 2; if (r > h / 2) r = h / 2;
    int x0 = (int)floor(x - 1), y0 = (int)floor(y - 1), x1 = (int)ceil(x + w + 1), y1 = (int)ceil(y + h + 1);
    double cx = x + w / 2, cy = y + h / 2;
    for (int py = y0; py < y1; py++) for (int px = x0; px < x1; px++) {
        double d = mc_sd_rbox(px + 0.5, py + 0.5, cx, cy, w / 2, h / 2, r);
        double cov = mc_clamp01(0.5 - d);
        if (ring > 0) cov *= mc_clamp01(0.5 + d + ring);
        if (cov > 0) mc_put(c, px, py, rgb, (int)(a * cov + 0.5));
    }
}
static void mc_circle(MC *c, double cx, double cy, double r, Uint32 rgb, int a, double ring) {
    for (int py = (int)(cy - r - 1); py <= (int)(cy + r + 1); py++) for (int px = (int)(cx - r - 1); px <= (int)(cx + r + 1); px++) {
        double d = hypot(px + 0.5 - cx, py + 0.5 - cy) - r, cov = mc_clamp01(0.5 - d);
        if (ring > 0) cov *= mc_clamp01(0.5 + d + ring);
        if (cov > 0) mc_put(c, px, py, rgb, (int)(a * cov + 0.5));
    }
}
static void mc_line(MC *c, double x0, double y0, double x1, double y1, double wd, Uint32 rgb, int a) {
    int bx0 = (int)(fmin(x0, x1) - wd - 1), bx1 = (int)(fmax(x0, x1) + wd + 1), by0 = (int)(fmin(y0, y1) - wd - 1), by1 = (int)(fmax(y0, y1) + wd + 1);
    double dx = x1 - x0, dy = y1 - y0, ll = dx * dx + dy * dy;
    for (int py = by0; py <= by1; py++) for (int px = bx0; px <= bx1; px++) {
        double qx = px + 0.5 - x0, qy = py + 0.5 - y0, t = ll > 0 ? mc_clamp01((qx * dx + qy * dy) / ll) : 0;
        double d = hypot(qx - t * dx, qy - t * dy) - wd / 2, cov = mc_clamp01(0.5 - d);
        if (cov > 0) mc_put(c, px, py, rgb, (int)(a * cov + 0.5));
    }
}
static void mc_poly(MC *c, const double *xy, int n, Uint32 rgb, int a) {
    double mnx = 1e9, mxx = -1e9, mny = 1e9, mxy = -1e9;
    for (int i = 0; i < n; i++) { mnx = fmin(mnx, xy[2 * i]); mxx = fmax(mxx, xy[2 * i]); mny = fmin(mny, xy[2 * i + 1]); mxy = fmax(mxy, xy[2 * i + 1]); }
    for (int py = (int)mny; py <= (int)mxy; py++) for (int px = (int)mnx; px <= (int)mxx; px++) {
        int in = 0;
        for (int s = 0; s < 16; s++) {
            double sx = px + (s % 4 + 0.5) / 4, sy = py + (s / 4 + 0.5) / 4; int w = 0;
            for (int i = 0, j = n - 1; i < n; j = i++) {
                double xi = xy[2 * i], yi = xy[2 * i + 1], xj = xy[2 * j], yj = xy[2 * j + 1];
                if ((yi > sy) != (yj > sy) && sx < (xj - xi) * (sy - yi) / (yj - yi) + xi) w ^= 1;
            }
            in += w;
        }
        if (in) mc_put(c, px, py, rgb, a * in / 16);
    }
}
static int mc_text_w(int f, const char *t) { int w = 0; for (; *t; t++) { int ch = (unsigned char)*t; if (ch < 32 || ch > 126) ch = '?'; w += mfonts[f].g[ch - 32].adv; } return w; }

static int mc_text(MC *c, int f, int x, int y, const char *t, Uint32 rgb, int a) {
    const MFont *F = &mfonts[f];
    for (; *t; t++) {
        int ch = (unsigned char)*t; if (ch < 32 || ch > 126) ch = '?';
        const MGlyph *g = &F->g[ch - 32]; const unsigned char *s = F->px + g->off;
        for (int gy = 0; gy < g->h; gy++) for (int gx = 0; gx < g->w; gx++) { int v = s[gy * g->w + gx]; if (v) mc_put(c, x + g->xo + gx, y + g->yo + gy, rgb, v * a / 255); }
        x += g->adv;
    }
    return x;
}
static void mc_text_r(MC *c, int f, int xr, int y, const char *t, Uint32 rgb, int a) { mc_text(c, f, xr - mc_text_w(f, t), y, t, rgb, a); }

static void mc_text_fit(MC *c, int f, int x, int y, int w, const char *t, Uint32 rgb, int a) {
    if (mc_text_w(f, t) <= w) { mc_text(c, f, x, y, t, rgb, a); return; }
    char b[160]; size_t n = strlen(t); if (n > sizeof b - 4) n = sizeof b - 4;
    while (n > 0) { memcpy(b, t, n); strcpy(b + n, "..."); if (mc_text_w(f, b) <= w) break; n--; }
    mc_text(c, f, x, y, b, rgb, a);
}


enum { MC_TEXT = 0xf1efff, MC_MUTED = 0xa9a4dc, MC_DIM = 0x7d78b5, MC_PANEL = 0x27234f, MC_PANEL2 = 0x322d63, MC_LINE = 0x3d3878,
       MC_ACC = 0x8f84ff, MC_ACC2 = 0x5b4fb0, MC_DEEP = 0x16142d, MC_GO = 0x3fbf6f, MC_STOP = 0xf2665e, MC_WORK = 0xffb347, MC_CODE = 0xd6d3ff };


enum { IC_PLAY, IC_SOUND, IC_PICTURE, IC_SAVES, IC_CHEATS, IC_CONTROLS, IC_MEMORIES, IC_SLIDERS, IC_WAND, IC_GUIDE, IC_MUSIC };
static void mc_icon(MC *c, int ic, double x, double y, double s, Uint32 rgb) {
    double w = 2 * s;
    #define P(a) (x + (a) * s)
    #define Q(b) (y + (b) * s)
    switch (ic) {
    case IC_PLAY: { double t[6] = {P(8), Q(5), P(19), Q(12), P(8), Q(19)}; mc_poly(c, t, 3, rgb, 255); break; }
    case IC_SOUND: { double t[12] = {P(4), Q(10), P(8), Q(10), P(13), Q(6), P(13), Q(18), P(8), Q(14), P(4), Q(14)}; mc_poly(c, t, 6, rgb, 255);
        for (int k = 0; k < 2; k++) { double r = (k ? 7 : 3.6) * s, cx = P(13), cy = Q(12);
            for (double an = -0.85; an < 0.85; an += 0.05) mc_line(c, cx + r * cos(an), cy + r * sin(an), cx + r * cos(an + 0.05), cy + r * sin(an + 0.05), w, rgb, 255); }
        break; }
    case IC_PICTURE: mc_circle(c, P(12), Q(12), 4 * s, rgb, 255, w);
        for (int k = 0; k < 8; k++) { double an = k * 0.785398; mc_line(c, P(12) + 7 * s * cos(an), Q(12) + 7 * s * sin(an), P(12) + 9.5 * s * cos(an), Q(12) + 9.5 * s * sin(an), w, rgb, 255); }
        break;
    case IC_SAVES: mc_rrect(c, P(5), Q(3), 14 * s, 18 * s, 2 * s, rgb, 255, w); mc_rrect(c, P(8), Q(3), 8 * s, 6 * s, 0, rgb, 255, w); mc_rrect(c, P(8), Q(14), 8 * s, 7 * s, 0, rgb, 255, w); break;
    case IC_CHEATS: { double t[20]; for (int k = 0; k < 10; k++) { double r = (k & 1 ? 4 : 9.5) * s, an = -1.5708 + k * 0.628318; t[2 * k] = P(12) + r * cos(an); t[2 * k + 1] = Q(12.5) + r * sin(an); }
        mc_poly(c, t, 10, rgb, 255); break; }
    case IC_CONTROLS: mc_rrect(c, P(2.5), Q(7), 19 * s, 10 * s, 5 * s, rgb, 255, w); mc_line(c, P(8), Q(10), P(8), Q(14), w, rgb, 255); mc_line(c, P(6), Q(12), P(10), Q(12), w, rgb, 255);
        mc_circle(c, P(15.5), Q(11), 1.2 * s, rgb, 255, 0); mc_circle(c, P(17.5), Q(13), 1.2 * s, rgb, 255, 0); break;
    case IC_MEMORIES: mc_rrect(c, P(3), Q(5), 18 * s, 14 * s, 2 * s, rgb, 255, w); { double t[6] = {P(5), Q(17), P(10), Q(11), P(14), Q(17)}; mc_poly(c, t, 3, rgb, 255); }
        mc_circle(c, P(16), Q(9.5), 1.6 * s, rgb, 255, 0); break;
    case IC_GUIDE: mc_rrect(c, P(3), Q(4), 8.5 * s, 16 * s, 2 * s, rgb, 255, w); mc_rrect(c, P(12.5), Q(4), 8.5 * s, 16 * s, 2 * s, rgb, 255, w);
        for (int k = 0; k < 3; k++) { mc_line(c, P(5), Q(8 + 3.5 * k), P(9.5), Q(8 + 3.5 * k), w, rgb, 255); mc_line(c, P(14.5), Q(8 + 3.5 * k), P(19), Q(8 + 3.5 * k), w, rgb, 255); } break;
    case IC_MUSIC: mc_circle(c, P(7.5), Q(17.5), 3.4 * s, rgb, 255, 0); mc_circle(c, P(17), Q(15.5), 3.4 * s, rgb, 255, 0);
        mc_line(c, P(10.6), Q(17.5), P(10.6), Q(5.5), w, rgb, 255); mc_line(c, P(20.1), Q(15.5), P(20.1), Q(3.5), w, rgb, 255);
        mc_line(c, P(10.6), Q(5.5), P(20.1), Q(3.5), 2.8 * s, rgb, 255); break;
    case IC_SLIDERS: for (int k = 0; k < 3; k++) { double yy = Q(6 + 6 * k), kx = P(k == 0 ? 15 : k == 1 ? 9 : 17); mc_line(c, P(4), yy, P(20), yy, w, rgb, 255); mc_circle(c, kx, yy, 2.4 * s, rgb, 255, 0); } break;
    case IC_WAND: mc_line(c, P(4), Q(20), P(15), Q(9), 2.6 * s, rgb, 255);
        mc_line(c, P(17), Q(3), P(17), Q(6), w, rgb, 255); mc_line(c, P(20), Q(7), P(23), Q(7), w, rgb, 255); mc_line(c, P(13), Q(4), P(14), Q(5), w, rgb, 255); mc_line(c, P(21), Q(11), P(22), Q(12), w, rgb, 255); break;
    }
    #undef P
    #undef Q
}

static int mc_chip(MC *c, int x, int y, const char *t, Uint32 bg) {
    int w = mc_text_w(MF_SMALL, t) + 16; if (w < 26) w = 26;
    mc_rrect(c, x, y, w, 26, 13, bg, 255, 0);
    mc_text(c, MF_SMALL, x + (w - mc_text_w(MF_SMALL, t)) / 2, y + 5, t, MC_DEEP, 255);
    return x + w;
}
static int mc_hint(MC *c, int x, int y, const char *chip, Uint32 bg, const char *t) {
    x = mc_chip(c, x, y, chip, bg) + 8; return mc_text(c, MF_ROW, x, y + 3, t, MC_MUTED, 255) + 22;
}
static int mc_hint_w(const char *chip, const char *t) { int w = mc_text_w(MF_SMALL, chip) + 16; if (w < 26) w = 26; return w + 8 + mc_text_w(MF_ROW, t) + 22; }
static void mc_toggle(MC *c, int x, int y, int on) {
    mc_rrect(c, x, y, 44, 24, 12, on ? MC_GO : MC_LINE, 255, 0); mc_circle(c, x + (on ? 32 : 12), y + 12, 9, MC_TEXT, 255, 0);
}

static void mc_slider(MC *c, int x, int y, int w, double frac, int centred) {
    frac = mc_clamp01(frac);
    mc_rrect(c, x, y - 4, w, 8, 4, MC_LINE, 255, 0);
    double k = x + frac * w;
    if (centred) { double m = x + w / 2.0; mc_rrect(c, fmin(m, k), y - 4, fabs(k - m), 8, 4, MC_ACC, 255, 0); mc_rrect(c, m - 1, y - 8, 2, 16, 0, MC_MUTED, 200, 0); }
    else mc_rrect(c, x, y - 4, k - x, 8, 4, MC_ACC, 255, 0);
    mc_circle(c, k, y, 12, MC_ACC, 90, 0); mc_circle(c, k, y, 9, MC_TEXT, 255, 0);
}


enum { TAB_GAME, TAB_SOUND, TAB_PICTURE, TAB_SAVES, TAB_CHEATS, TAB_CONTROLS, TAB_MEMORIES, TAB_GUIDE, TAB_MUSIC, TAB_N };
static const char *tab_name[TAB_N] = {"Game", "Sound", "Picture", "Saves", "Cheats", "Controls", "Memories", "Guide", "Music"};
static const int tab_icon[TAB_N] = {IC_PLAY, IC_SOUND, IC_PICTURE, IC_SAVES, IC_CHEATS, IC_CONTROLS, IC_MEMORIES, IC_GUIDE, IC_MUSIC};


int musicplay_count(void) __attribute__((weak)); int musicplay_sources(void) __attribute__((weak));
const char *musicplay_source_name(int s) __attribute__((weak)); int musicplay_source_len(int s) __attribute__((weak));
int musicplay_source_kind(int s) __attribute__((weak)); int musicplay_source_song(int s, int k) __attribute__((weak));
const char *musicplay_title(int i) __attribute__((weak)); const char *musicplay_game(int i) __attribute__((weak));
int musicplay_secs(int i) __attribute__((weak)); int musicplay_current(void) __attribute__((weak)); int musicplay_waiting(void) __attribute__((weak));
int musicplay_paused(void) __attribute__((weak)); double musicplay_elapsed(void) __attribute__((weak)); int musicplay_mine(void) __attribute__((weak));
int musicplay_strength(void) __attribute__((weak)); int musicplay_shuffle(void) __attribute__((weak)); int musicplay_repeat(void) __attribute__((weak));
void musicplay_play_source(int s, int from) __attribute__((weak)); void musicplay_step(int d) __attribute__((weak));
void musicplay_pause(int p) __attribute__((weak)); void musicplay_stop(void) __attribute__((weak)); void musicplay_set_mine(int on) __attribute__((weak));
void musicplay_set_strength(int s) __attribute__((weak)); void musicplay_set_shuffle(int s) __attribute__((weak)); void musicplay_set_repeat(int r) __attribute__((weak));
static int mu_have(void) { return musicplay_count && musicplay_count() > 0; }
const char *musicplay_cover(int i) __attribute__((weak));


int musicplay_source_playing(void) __attribute__((weak)); int musicplay_remember(void) __attribute__((weak)); void musicplay_set_remember(int on) __attribute__((weak));
double musicplay_gain(void) __attribute__((weak)); int musicplay_level_pct(void) __attribute__((weak)); int musicplay_music_slider(int pct) __attribute__((weak));
int musicplay_song_album(int i) __attribute__((weak)); int musicplay_recent_albums(int *out, int n) __attribute__((weak));
void musicplay_play_next(int song) __attribute__((weak)); int musicplay_step_source(int d) __attribute__((weak)); void musicplay_play_list(const int *songs, int n, int from) __attribute__((weak)); int musicplay_upnext(void) __attribute__((weak)); int musicplay_add(int s, int song) __attribute__((weak));
static int mu_left(const MenuState *m, int *src, int *hdr, int max); static void m2_kb_draw(MC *c, const MenuState *m, const char *hint); static int m2_kb_input(MenuState *m, int key);
enum { MU_PLAY, MU_PREV, MU_NEXT, MU_SHUF, MU_REP, MU_TABS, MU_MINE, MU_VOL, MU_REM, MU_ADV, MU_AMATCH, MU_AHEIGHT, MU_BTAB, MU_N };
static const int mu_row[5] = {MU_PREV, MU_PLAY, MU_NEXT, MU_SHUF, MU_REP};
static int mu_pos(int sel) { for (int k = 0; k < 5; k++) if (mu_row[k] == sel) return k; return -1; }
static void mu_mine(const MenuState *m, int on) {
    if (!on && musicplay_mine()) { musicplay_set_mine(0); musicplay_stop(); }
    else if (on && !musicplay_mine()) { musicplay_set_mine(1); if (musicplay_current() < 0) musicplay_play_source(m->mu_src, 0); }
}
int guide_count(void); const char *guide_title(int k); int guide_open(int k); const char *guide_line(int i);
int guide_pos(int k); void guide_set_pos(int k, int line);
#define CHT_MAX 160

enum { CTL_PLAYER = 0, CTL_STICK = 13, CTL_DZ, CTL_SAME, CTL_STD, CTL_QUICK, CTL_N };
enum { CTLOP_PLAYER = 1, CTLOP_BIND, CTLOP_STICK, CTLOP_DZ, CTLOP_SAME, CTLOP_STD, CTLOP_QUICK };
static const char *ctl_gcname[12] = {"A", "B", "X", "Y", "Z", "L", "R", "Start", "D-pad up", "D-pad down", "D-pad left", "D-pad right"};
#define MEM_MAX 60
#define MI2_MORE (MI_N + 1)
static const int tab_game[] = {MI_RESUME, MI_SSAVE, MI_SLOAD, MI_SHOT, MI_MARK, MI_CLIP, MI_FPS, MI_FULLSCREEN, MI_HDTEX, MI_QUIT};
static const int tab_sound[] = {MI_VOLUME, MI_MUSIC, MI_VOICE, MI_SFX, MI_SURR, MI2_MORE, MI_KEEPSND};
static const int tab_more[] = {MI_PLACE, MI_MUSICUP, MI_SFXUP, MI_FILL, MI_FADE, MI_HEIGHTS, MI_CENTRE, MI_REARS, MI_ROOM, MI_ROOMDB, MI_CLEAR, MI_NIGHT, MI_KEEPSND};
static const int tab_pic[] = {MI_PAUTO, MI_PLIVE, MI_PSTR, MI_PBRIGHT, MI_PCONTRAST, MI_PGAMMA, MI_PSAT, MI_PWARM, MI_PSHADOWS, MI_PHIGH, MI_FILTER, MI_BARGLOW, MI_PRESET, MI_PKEEP};
#define NOF(a) (int)(sizeof a / sizeof a[0])

static int m2_items(const MenuState *m, const int **it) {
    switch (m->tab) {
    case TAB_GAME: *it = tab_game; return NOF(tab_game);
    case TAB_SOUND: if (m->more) { *it = tab_more; return NOF(tab_more); } *it = tab_sound; return NOF(tab_sound);
    case TAB_PICTURE: *it = tab_pic; return NOF(tab_pic);
    }
    if (m->tab == TAB_MEMORIES) { *it = 0; return m->mem_n; }
    if (m->tab == TAB_GUIDE) { *it = 0; return guide_count(); }
    if (m->tab == TAB_MUSIC) { *it = 0; return MU_N; }
    if (m->tab == TAB_CONTROLS) { *it = 0; return CTL_N; }
    if (m->tab == TAB_CHEATS && m->find) { *it = 0; return 7 + m->fres; }
    if (m->tab == TAB_CHEATS) { *it = 0; return m->cht_n + 3; }
    *it = 0; return 15;
}

static const char *m2_label(int i) {
    switch (i) {
    case MI_SHOT: return "Screenshot"; case MI_MARK: return "Mark for the developer"; case MI_CLIP: return "Save a clip"; case MI_KEEPSND: return "Keep for this game";
    case MI_PAUTO: return "Auto"; case MI_PRESET: return "Reset"; case MI_PKEEP: return "Keep for this game";
    case MI_FILTER: return "Filter"; case MI_BARGLOW: return "Glow in the bars"; case MI_PLACE: return "Place sounds one by one"; case MI_ROOM: return "Room echo";
    case MI2_MORE: return "More sound settings"; case MI_QUIT: return "Quit the game"; case MI_SSAVE: return "Save state"; case MI_SLOAD: return "Load state";
    }
    return i < MI_N ? mi_label[i] : "";
}

static int m2_slider(const MenuState *m, int i, double *f, int *centred) {
    *centred = 0;
    switch (i) {
    case MI_VOLUME: *f = m->volume / 100.0; return 1;
    case MI_MUSIC: *f = m->music / 150.0; return 1; case MI_VOICE: *f = m->voice / 150.0; return 1; case MI_SFX: *f = m->sfx / 150.0; return 1;
    case MI_MUSICUP: *f = m->musicup / 100.0; return 1; case MI_SFXUP: *f = m->sfxup / 100.0; return 1;
    case MI_FILL: *f = m->fill / 100.0; return 1; case MI_ROOM: *f = m->room / 100.0; return 1;
    case MI_ROOMDB: *f = (m->roomdb + 6) / 12.0; *centred = 1; return 1; case MI_FADE: *f = (m->fade + 10) / 20.0; *centred = 1; return 1;
    case MI_HEIGHTS: *f = m->heights <= -40 ? 0 : (m->heights + 12) / 24.0; *centred = 1; return 1;
    case MI_CENTRE: *f = (m->centre + 12) / 24.0; *centred = 1; return 1; case MI_REARS: *f = (m->rears + 12) / 24.0; *centred = 1; return 1;
    }
    if (i == MI_PSTR) { *f = m->pic_str / 100.0; return 1; }
    if (i >= MI_PBRIGHT && i <= MI_PHIGH) { *f = (m->pic[i - MI_PBRIGHT] + 50) / 100.0; *centred = 1; return 1; }
    return 0;
}
static int m2_toggle(const MenuState *m, int i, int *on) {
    switch (i) {
    case MI_FPS: *on = m->fps; return 1; case MI_FULLSCREEN: *on = m->fullscreen; return 1; case MI_CLEAR: *on = m->hq; return 1;
    case MI_PLACE: *on = m->place; return 1; case MI_KEEPSND: *on = m->snd_kept; return 1; case MI_PKEEP: *on = m->pic_kept != 0; return 1;
    }
    return 0;
}

static void m2_value(const MenuState *m, int i, char *v, size_t n) {
    char t[48]; mi_value(m, i, t, sizeof t);
    char *s = t; if (*s == '<') s++; while (*s == ' ') s++;
    size_t l = strlen(s); while (l && (s[l - 1] == ' ' || s[l - 1] == '>')) s[--l] = 0;
    char *g = strstr(s, " > "); if (g) memmove(g, g + 2, strlen(g + 2) + 1);
    snprintf(v, n, "%s", s);
}
static const int m2_slot_order[15] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 0, 14, 15};


typedef struct { const Uint32 *bg; const Uint32 *pic; int bw, bh;
                 const unsigned char *thumb[16]; int tw[16], th[16];
                 char slot_text[16][48];

                 const unsigned char *mem[MEM_MAX]; int mw[MEM_MAX], mh[MEM_MAX]; char mem_text[MEM_MAX][64];
                 const unsigned char *big; int bigw, bigh;

                 char ctl_dev[4][56], ctl_btn[4][12][24]; int ctl_has[4], ctl_gc[4], ctl_stick[4], ctl_dz[4], ctl_own[4], ctl_all; char ctl_note[96], ctl_quick[24];

                 char cht_name[CHT_MAX][96], cht_when[CHT_MAX][24]; int cht_on[CHT_MAX], cht_blocked[CHT_MAX], cht_idx[CHT_MAX]; char cht_note[224];

                 int cht_hdr[CHT_MAX], cht_gn[CHT_MAX], cht_gon[CHT_MAX], cht_in[CHT_MAX]; char cht_open[40];

                 long long f_left; unsigned f_addr[6], f_val[6]; int f_size[6];

                 const unsigned char *mu_cov; int mu_cw, mu_ch;
                 const unsigned char *mu_th[256]; int mu_thw[256], mu_thh[256]; } M2Bg;
static void m2_header(MC *c, const MenuState *m) {
    int W = c->w;
    mc_text_fit(c, MF_HEAD, 48, 30, 320, m->title, MC_TEXT, 255);
    mc_text_fit(c, MF_ROW, 48, 66, 320, m->info, MC_MUTED, 255);
    int n = TAB_N, tw = W >= 1180 ? 92 : 84, x0 = (W - n * tw) / 2 + 60; if (x0 < 390) x0 = 390;
    mc_chip(c, x0 - 44, 40, "L", MC_MUTED);
    for (int t = 0; t < n; t++) {
        int x = x0 + t * tw, on = t == m->tab;
        if (on) { mc_rrect(c, x + 14, 20, 64, 64, 18, MC_ACC, 60, 0); mc_rrect(c, x + 20, 26, 52, 52, 16, MC_ACC2, 255, 0); }
        else mc_rrect(c, x + 20, 26, 52, 52, 16, MC_PANEL, 230, 0);
        mc_icon(c, tab_icon[t], x + 30, 36, 32 / 24.0, on ? MC_TEXT : MC_MUTED);
        mc_text(c, MF_ROWB, x + 46 - mc_text_w(MF_ROWB, tab_name[t]) / 2, 86, tab_name[t], on ? MC_TEXT : MC_MUTED, 255);
    }
    mc_chip(c, x0 + n * tw + 14, 40, "R", MC_MUTED);
}
static void m2_footer(MC *c, const MenuState *m, const char *left) {
    int y = c->h - 44, W = c->w;
    if (left && *left) mc_text_fit(c, MF_ROW, 48, y + 3, W / 2 - 60, left, MC_DIM, 255);
    if (m->tab == TAB_MUSIC && m->mu_view == 1 && mu_have()) {
        const char *hb[6][2]; int k = 0;
        if (m->kb) return;
        if (m->mu_pick) { hb[k][0] = "A"; hb[k++][1] = "Add"; hb[k][0] = "B"; hb[k++][1] = "Cancel"; }
        else {
            if (m->mu_col == 2 && m->mu_song >= 0) { hb[k][0] = "A"; hb[k++][1] = "Play now"; hb[k][0] = "X"; hb[k++][1] = "Play next"; hb[k][0] = "Y"; hb[k++][1] = "Add to playlist"; }
            else { hb[k][0] = "A"; hb[k++][1] = m->mu_col == 2 ? "Choose" : m->mu_col == 1 ? "Open" : "Choose"; }
            if (m->mu_bt == 3 && m->mu_col == 2 && m->mu_song < 0) { k = 0; hb[k][0] = "A"; hb[k++][1] = "Type a search"; }
            hb[k][0] = "L R"; hb[k++][1] = "Playlists - Albums - Songs - Search"; hb[k][0] = "B"; hb[k++][1] = m->mu_col == 2 && mu_left(m, (int[256]){0}, (int[256]){0}, 256) ? "Back" : "Back to game";
        }
        int w = 0; for (int i = 0; i < k; i++) w += mc_hint_w(hb[i][0], hb[i][1]);
        int x = (W - w) / 2 + 11;
        for (int i = 0; i < k; i++) x = mc_hint(c, x, y, hb[i][0], !strcmp(hb[i][0], "A") ? MC_GO : !strcmp(hb[i][0], "B") ? MC_STOP : !strcmp(hb[i][0], "L R") ? MC_MUTED : MC_CODE, hb[i][1]);
        return;
    }
    const char *h[4][2]; int n = 0;
    if (m->tab == TAB_SAVES) { h[n][0] = "A"; h[n++][1] = "Load"; h[n][0] = "X"; h[n++][1] = "Save here"; }
    else if (m->tab == TAB_MEMORIES) { h[n][0] = "A"; h[n++][1] = "Show it large"; }
    else if (m->tab == TAB_GUIDE && m->gd_read) { h[n][0] = "< >"; h[n++][1] = "Page"; h[n][0] = "B"; h[n++][1] = "Back to the list"; }
    else if (m->tab == TAB_GUIDE) { h[n][0] = "A"; h[n++][1] = "Read it"; }
    else if (m->tab == TAB_MUSIC && m->mu_view == 1 && m->mu_col == 1) { h[n][0] = "A"; h[n++][1] = m->mu_open ? "Play this song" : "Show its songs"; }
    else if (m->tab == TAB_MUSIC && m->mu_view == 0 && m->sel2 == MU_TABS) { h[n][0] = "< >"; h[n++][1] = "Now playing / Browse"; }
    else if (m->tab == TAB_MUSIC && m->mu_view == 0 && (m->sel2 == MU_VOL || m->sel2 == MU_AMATCH || m->sel2 == MU_AHEIGHT)) { h[n][0] = "< >"; h[n++][1] = "Less / more"; }
    else if (m->tab == TAB_MUSIC && m->mu_view == 0 && m->sel2 == MU_ADV) { h[n][0] = "A"; h[n++][1] = "Open"; }
    else if (m->tab == TAB_MUSIC) { h[n][0] = "A"; h[n++][1] = "Choose"; }
    else { h[n][0] = "A"; h[n++][1] = "Choose"; h[n][0] = "< >"; h[n++][1] = "Change"; }
    h[n][0] = "B"; h[n++][1] = m->more ? "Back to Sound" : m->find ? "Back to Cheats" : m->tab == TAB_MUSIC && m->mu_open ? "Back to the lists" : m->tab == TAB_MUSIC && m->mu_adv ? "Back" : m->tab == TAB_MUSIC ? "Back to game" : "Back to the game"; h[n][0] = "L R"; h[n++][1] = "Tabs";
    int w = 0; for (int i = 0; i < n; i++) w += mc_hint_w(h[i][0], h[i][1]);
    int x = W - 48 - w + 22;
    for (int i = 0; i < n; i++) x = mc_hint(c, x, y, h[i][0], !strcmp(h[i][0], "A") ? MC_GO : !strcmp(h[i][0], "B") ? MC_STOP : !strcmp(h[i][0], "L R") ? MC_MUTED : MC_CODE, h[i][1]);
}



static int m2_offscreen;
static void m2_inside(const MC *c, int x, int y, int w, int h) { if (x < 0 || y < 0 || x + w > c->w || y + h > c->h) m2_offscreen++; }
static void m2_tile(MC *c, int x, int y, int w, int h, int sel) {
    m2_inside(c, x, y, w, h);
    if (sel) { mc_rrect(c, x - 6, y - 6, w + 12, h + 12, 22, MC_ACC, 50, 0); mc_rrect(c, x, y, w, h, 18, MC_ACC2, 235, 0); mc_rrect(c, x, y, w, h, 18, MC_ACC, 255, 2.5); }
    else { mc_rrect(c, x, y, w, h, 18, MC_PANEL, 215, 0); mc_rrect(c, x, y, w, h, 18, MC_LINE, 255, 1); }
}

static void m2_row(MC *c, const MenuState *m, int i, int x, int y, int w, int h, int sel) {
    m2_inside(c, x, y, w, h);
    if (sel) { mc_rrect(c, x - 4, y - 4, w + 8, h + 8, 14, MC_ACC, 45, 0); mc_rrect(c, x, y, w, h, 12, MC_ACC2, 200, 0); mc_rrect(c, x, y, w, h, 12, MC_ACC, 255, 2); }
    int ty = y + (h - mfonts[MF_ROW].line) / 2, lw = w * 40 / 100;
    mc_text_fit(c, MF_ROW, x + 16, ty, i == MI2_MORE ? w - 60 : lw - 16, m2_label(i), i == MI_QUIT ? MC_STOP : MC_TEXT, 255);
    double f; int cen, on; char v[48];
    if (m2_slider(m, i, &f, &cen)) {
        m2_value(m, i, v, sizeof v);
        mc_slider(c, x + lw, y + h / 2, w - lw - 96, f, cen);
        mc_text_r(c, MF_ROW, x + w - 16, ty, v, MC_MUTED, 255);
    } else if (m2_toggle(m, i, &on)) {
        if (i == MI_KEEPSND || i == MI_PKEEP) { if (on) mc_text_r(c, MF_ROW, x + w - 16, ty, "saved", MC_GO, 255); else mc_text_r(c, MF_ROW, x + w - 16, ty, "A: keep", MC_MUTED, 255); }
        else mc_toggle(c, x + w - 60, y + (h - 24) / 2, on);
    } else if (i == MI2_MORE) {
        mc_text_r(c, MF_HEAD, x + w - 16, y + (h - mfonts[MF_HEAD].line) / 2, ">", MC_TEXT, 255);
    } else { m2_value(m, i, v, sizeof v); mc_text_r(c, MF_ROW, x + w - 16, ty, v, sel ? MC_WORK : MC_MUTED, 255); }
}





static struct { int id, held[2]; } trig_dev[8]; static int trig_n;
static Uint32 trig_last[2];
static int menu_trigger_tab_dev(int dev, int right, int value, Uint32 now) {
    int k = 0; while (k < trig_n && trig_dev[k].id != dev) k++;
    if (k == trig_n) { if (trig_n == 8) k = 7; else trig_n++; trig_dev[k].id = dev; trig_dev[k].held[0] = trig_dev[k].held[1] = 0; }
    int *h = &trig_dev[k].held[right];
    if (value > 20000 && !*h) {
        *h = 1;
        if (trig_last[right] && now - trig_last[right] < 180) return 0;
        trig_last[right] = now ? now : 1;
        return MENU_PAD(right ? SDL_CONTROLLER_BUTTON_RIGHTSHOULDER : SDL_CONTROLLER_BUTTON_LEFTSHOULDER);
    }
    if (value < 8000) *h = 0;
    return 0;
}
static int menu_trigger_tab(int right, int value) { return menu_trigger_tab_dev(0, right, value, SDL_GetTicks()); }

long state_slot_mtime(int n); int state_newest_slot(int lo, int hi);
static int m2_save_target(const MenuState *m) {
    int old = 0; long ot = 0;
    for (int s = 1; s <= 10; s++) if (!m->slot_lock[s] && !m->slot_full[s]) return s;
    for (int s = 1; s <= 10; s++) if (!m->slot_lock[s]) { long t = state_slot_mtime(s); if (!old || t < ot) { old = s; ot = t; } }
    return old ? old : 1;
}
static void m2_game_slot(MenuState *m, int item) {
    int s = item == MI_SSAVE ? m2_save_target(m) : item == MI_SLOAD ? state_newest_slot(1, 12) : -1;
    if (item == MI_SLOAD && s <= 0) s = 1;
    if (s >= 0 && s != m->slot) { m->slot = s; m->slot_changed = 1; }
}
static void m2_page_game(MC *c, const MenuState *m, const M2Bg *b) {

    int W = c->w, top = 150, gap = 18, cw = (W - 96 - 3 * gap) / 4, avail = c->h - top - 80 - 54 - 2 * gap;
    int bh = avail * 60 / 100, sh = avail - bh;
    if (bh > 380) bh = 380; if (sh > 260) sh = 260;
    for (int k = 0; k < NOF(tab_game); k++) {
        int i = tab_game[k], x, y, w, h, sel = k == m->sel2;
        if (k == 0) { x = 48; y = top; w = 2 * cw + gap; h = bh; }
        else if (k <= 2) { x = 48 + (k + 1) * (cw + gap); y = top; w = cw; h = bh; }
        else if (k <= 6) { x = 48 + (k - 3) * (cw + gap); y = top + bh + gap; w = cw; h = sh; }
        else {


            int ns = NOF(tab_game) - 7; w = (W - 96 - (ns - 1) * gap) / ns;
            x = 48 + (k - 7) * (w + gap); y = top + bh + gap + sh + gap; h = 54; }
        m2_tile(c, x, y, w, h, sel);
        if (i == MI_RESUME) {
            mc_icon(c, IC_PLAY, x + 18, y + 16, 2.0, MC_TEXT);
            mc_text(c, MF_BIG, x + 24, y + h - 78, "Resume", MC_TEXT, 255);
            mc_text(c, MF_ROW, x + 26, y + h - 36, "Back to the game  -  Start", MC_MUTED, 255);
            continue;
        }
        if (k >= 7) {
            char v[48]; m2_value(m, i, v, sizeof v);
            mc_text(c, MF_MED, x + 20, y + (h - mfonts[MF_MED].line) / 2, m2_label(i), i == MI_QUIT ? MC_STOP : MC_TEXT, 255);
            if (*v) mc_text_r(c, MF_ROW, x + w - 20, y + (h - mfonts[MF_ROW].line) / 2, v, sel ? MC_WORK : MC_MUTED, 255);
            continue;
        }
        mc_text(c, MF_MED, x + 20, y + 18, m2_label(i), MC_TEXT, 255);
        char v[64] = "";
        if (i == MI_SSAVE || i == MI_SLOAD) {
            int s = m->slot; snprintf(v, sizeof v, "%s", s >= 0 && s < 16 ? b->slot_text[s] : "");
            const unsigned char *t = s >= 0 && s < 16 ? b->thumb[s] : 0;
            int px = x + 20, py = y + 70, pw = w - 40, ph = h - 90;
            if (ph > 20) {
                if (t) for (int yy = 0; yy < ph; yy++) for (int xx = 0; xx < pw; xx++) {
                    const unsigned char *q = t + 3 * ((size_t)(yy * b->th[s] / ph) * b->tw[s] + xx * b->tw[s] / pw);
                    mc_put(c, px + xx, py + yy, (Uint32)q[0] << 16 | q[1] << 8 | q[2], 255);
                } else { mc_rrect(c, px, py, pw, ph, 8, MC_DEEP, 255, 0); mc_text(c, MF_ROW, px + pw / 2 - mc_text_w(MF_ROW, "empty") / 2, py + ph / 2 - 10, "empty", MC_DIM, 255); }
            }
            if (sel) { char sl[40]; if (s == 0) snprintf(sl, sizeof sl, "X  <  Undo load  >  Y"); else if (s >= 11) snprintf(sl, sizeof sl, "X  <  Auto %d  >  Y", s - 10); else snprintf(sl, sizeof sl, "X  <  Slot %d  >  Y", s);
                       mc_text_r(c, MF_ROWB, x + w - 20, y + 20, sl, MC_WORK, 255); }
        } else { int on; if (m2_toggle(m, i, &on)) mc_toggle(c, x + w - 64, y + 18, on); }
        if (!*v) { if (i == MI_SHOT) snprintf(v, sizeof v, "F12  -  saved to the game card"); else if (i == MI_MARK) snprintf(v, sizeof v, "F8  -  \"what happened here?\""); else if (i == MI_CLIP) snprintf(v, sizeof v, "F4  -  the last minute, made when you close");
                   else if (i == MI_FPS || i == MI_FULLSCREEN) { int on; m2_toggle(m, i, &on); snprintf(v, sizeof v, "%s", on ? "On" : "Off"); } }
        mc_text_fit(c, MF_ROW, x + 20, y + 46, w - 40, v, MC_MUTED, 255);
    }
}
static int m2_rows_cols;
static void m2_page_rows(MC *c, const MenuState *m, const int *it, int n, int cols, const char *head) {
    m2_rows_cols = cols;
    int W = c->w, top = head ? 176 : 150, gap = 18, cw = (W - 96 - (cols - 1) * gap) / cols, per = (n + cols - 1) / cols;
    int rh = (c->h - top - 100) / (per > 0 ? per : 1); if (rh > 62) rh = 62; if (rh < (cols == 1 ? 30 : 40)) rh = cols == 1 ? 30 : 40;
    int x0 = 48; if (cols == 1 && cw > 860) { x0 = (W - 860) / 2; cw = 860; }
    if (head) { mc_text(c, MF_ROW, 48, 140, "<  Sound   /", MC_MUTED, 255); mc_text(c, MF_ROWB, 48 + mc_text_w(MF_ROW, "<  Sound   / "), 140, head, MC_TEXT, 255); }
    for (int col = 0; col < cols; col++) {
        int x = x0 + col * (cw + gap), k0 = col * per, k1 = k0 + per > n ? n : k0 + per;
        if (k1 <= k0) continue;
        mc_rrect(c, x, top - 12, cw, (k1 - k0) * rh + 24, 20, MC_PANEL, 205, 0); mc_rrect(c, x, top - 12, cw, (k1 - k0) * rh + 24, 20, MC_LINE, 255, 1);
        for (int k = k0; k < k1; k++) m2_row(c, m, it[k], x + 12, top + (k - k0) * rh + 3, cw - 24, rh - 6, k == m->sel2);
    }
}
static void m2_page_saves(MC *c, const MenuState *m, const M2Bg *b) {
    int W = c->w, top = 150, gap = 14, cols = 5, cw = (W - 96 - (cols - 1) * gap) / cols, ph = cw * 9 / 16; if (ph > (c->h - top - 160) / 3 - 30) ph = (c->h - top - 160) / 3 - 30;
    for (int k = 0; k < 15; k++) {
        int s = m2_slot_order[k], row = k < 10 ? k / 5 : 2, col = k < 10 ? k % 5 : k - 10, sel = k == m->sel2;
        int x = 48 + col * (cw + gap), y = top + row * (ph + 46 + gap), w = cw, h = ph + 46;
        m2_tile(c, x, y, w, h, sel);
        const unsigned char *t = b->thumb[s];
        if (t) for (int yy = 0; yy < ph - 8; yy++) for (int xx = 0; xx < w - 12; xx++) {
            const unsigned char *q = t + 3 * ((size_t)(yy * b->th[s] / (ph - 8)) * b->tw[s] + xx * b->tw[s] / (w - 12));
            mc_put(c, x + 6 + xx, y + 6 + yy, (Uint32)q[0] << 16 | q[1] << 8 | q[2], 255);
        } else { mc_rrect(c, x + 6, y + 6, w - 12, ph - 8, 10, MC_DEEP, 230, 0); mc_text(c, MF_ROW, x + w / 2 - mc_text_w(MF_ROW, "empty") / 2, y + ph / 2 - 8, "empty", MC_DIM, 255); }
        char nm[16]; if (s == 0) snprintf(nm, sizeof nm, "Undo load"); else if (s == 14) snprintf(nm, sizeof nm, "Quick"); else if (s == 15) snprintf(nm, sizeof nm, "Undo save"); else if (s >= 11) snprintf(nm, sizeof nm, "Auto %d", s - 10); else snprintf(nm, sizeof nm, "%d", s);
        mc_rrect(c, x + 10, y + 10, mc_text_w(MF_ROWB, nm) + 14, 24, 8, MC_DEEP, 190, 0); mc_text(c, MF_ROWB, x + 17, y + 12, nm, MC_TEXT, 255);
        if (t) mc_text_fit(c, MF_SMALL, x + 10, y + ph + 6, w - 20, b->slot_text[s], MC_MUTED, 255);
    }
}

static void m2_rgb_fit(MC *c, int x, int y, int w, int h, const unsigned char *t, int tw, int th, int cover) {
    double sx = (double)w / tw, sy = (double)h / th, k = cover ? fmax(sx, sy) : fmin(sx, sy);
    int dw = (int)(tw * k), dh = (int)(th * k), ox = x + (w - dw) / 2, oy = cover == 2 ? y : y + (h - dh) / 2;
    for (int yy = (oy < y ? y : oy); yy < y + h && yy < oy + dh; yy++) for (int xx = (ox < x ? x : ox); xx < x + w && xx < ox + dw; xx++) {
        const unsigned char *q = t + 3 * ((size_t)((yy - oy) * th / dh) * tw + (xx - ox) * tw / dw);
        mc_put(c, xx, yy, (Uint32)q[0] << 16 | q[1] << 8 | q[2], 255);
    }
}
static void m2_page_memories(MC *c, const MenuState *m, const M2Bg *b) {
    int W = c->w, top = 150, gap = 14, cols = 5, cw = (W - 96 - (cols - 1) * gap) / cols, ph = cw * 9 / 16, rh = ph + 34 + gap;
    int rows = (c->h - top - 80) / rh; if (rows < 1) rows = 1;
    if (!m->mem_n) {
        mc_text(c, MF_MED, 48, top + 10, "No pictures of this game yet.", MC_TEXT, 255);
        mc_text(c, MF_ROW, 48, top + 44, "Screenshots (F12, or Screenshot on the Game tab) and the snapshots Sentinel takes while you play show up here.", MC_MUTED, 255);
        return;
    }
    int row0 = m->sel2 / cols - rows + 1; if (row0 < 0) row0 = 0;
    for (int k = row0 * cols; k < m->mem_n && k < (row0 + rows) * cols; k++) {
        int x = 48 + (k % cols) * (cw + gap), y = top + (k / cols - row0) * rh, sel = k == m->sel2;
        m2_tile(c, x, y, cw, ph + 34, sel);
        if (b->mem[k]) m2_rgb_fit(c, x + 6, y + 6, cw - 12, ph - 6, b->mem[k], b->mw[k], b->mh[k], 1);
        else { mc_rrect(c, x + 6, y + 6, cw - 12, ph - 6, 10, MC_DEEP, 230, 0); mc_text(c, MF_SMALL, x + cw / 2 - mc_text_w(MF_SMALL, "...") / 2, y + ph / 2 - 6, "...", MC_DIM, 255); }
        mc_text_fit(c, MF_SMALL, x + 10, y + ph + 8, cw - 20, b->mem_text[k], sel ? MC_TEXT : MC_MUTED, 255);
    }
    if (row0 > 0) mc_text_r(c, MF_SMALL, W - 48, 132, "more above", MC_DIM, 255);
    if ((row0 + rows) * cols < m->mem_n) mc_text_r(c, MF_SMALL, W - 48, c->h - 72, "more below", MC_DIM, 255);
}
static void m2_page_view(MC *c, const MenuState *m, const M2Bg *b) {
    for (size_t k = 0; k < (size_t)c->w * c->h; k++) c->p[k] = 0xFF0c0a14u;
    int k = m->sel2;
    if (b->big) m2_rgb_fit(c, 0, 0, c->w, c->h - 64, b->big, b->bigw, b->bigh, 0);
    else if (k < m->mem_n && b->mem[k]) m2_rgb_fit(c, 0, 0, c->w, c->h - 64, b->mem[k], b->mw[k], b->mh[k], 0);
    char t[96]; snprintf(t, sizeof t, "%d of %d  -  %s", k + 1, m->mem_n, k < m->mem_n ? b->mem_text[k] : "");
    mc_text(c, MF_ROW, 48, c->h - 44, t, MC_MUTED, 255);
    int x = c->w - 48 - mc_hint_w("< >", "Previous / next") - mc_hint_w("B", "Back to Memories") + 22;
    x = mc_hint(c, x, c->h - 47, "< >", MC_CODE, "Previous / next"); mc_hint(c, x, c->h - 47, "B", MC_STOP, "Back to Memories");
}


static int m2_guide_rows(const MC *c) { int r = (c->h - 150 - 70) / 24; return r < 4 ? 4 : r; }
static void m2_page_guide(MC *c, const MenuState *m) {
    int W = c->w, top = 150, n = guide_count();
    if (!n) {
        mc_text(c, MF_MED, 48, top + 10, "No saved guide pages for this game yet.", MC_TEXT, 255);
        mc_text(c, MF_ROW, 48, top + 44, "In Sentinel: this game's Details, Guide tab - add a link and press Save a copy. It shows up here.", MC_MUTED, 255);
        return;
    }
    if (!m->gd_read) {
        for (int k = 0; k < n && k < 12; k++) {
            int y = top + k * 56, sel = k == m->sel2;
            m2_tile(c, 48, y, W - 96, 46, sel);
            mc_icon(c, IC_GUIDE, 62, y + 11, 1.0, sel ? MC_TEXT : MC_MUTED);
            mc_text_fit(c, MF_ROWB, 100, y + 12, W - 180, guide_title(k), sel ? MC_TEXT : MC_MUTED, 255);
        }
        return;
    }
    int rows = m2_guide_rows(c), lines = m->gd_lines;
    mc_text_fit(c, MF_ROWB, 48, top - 22, W - 96, guide_title(m->sel2), MC_TEXT, 255);
    mc_rrect(c, 40, top + 4, W - 80, rows * 24 + 16, 14, MC_DEEP, 200, 0);
    for (int i = 0; i < rows && m->gd_top + i < lines; i++)
        mc_text_fit(c, MF_SMALL, 56, top + 12 + i * 24, W - 112, guide_line(m->gd_top + i), MC_TEXT, 255);
    char t[64]; snprintf(t, sizeof t, "line %d of %d", lines ? m->gd_top + 1 : 0, lines);
    mc_text_r(c, MF_SMALL, W - 48, top - 20, t, MC_DIM, 255);
}







static void mu_glyph(MC *c, int g, double x, double y, double s, Uint32 col) {
    switch (g) {
    case MU_PREV: { double t[6] = {x + s, y - s, x + s, y + s, x - s * 0.35, y}; mc_poly(c, t, 3, col, 255); mc_rrect(c, x - s, y - s, s * 0.4, 2 * s, 1, col, 255, 0); break; }
    case MU_NEXT: { double t[6] = {x - s, y - s, x - s, y + s, x + s * 0.35, y}; mc_poly(c, t, 3, col, 255); mc_rrect(c, x + s * 0.6, y - s, s * 0.4, 2 * s, 1, col, 255, 0); break; }
    case MU_PLAY: { double t[6] = {x - s * 0.6, y - s, x - s * 0.6, y + s, x + s, y}; mc_poly(c, t, 3, col, 255); break; }
    case MU_PLAY + 100: mc_rrect(c, x - s * 0.8, y - s, s * 0.55, 2 * s, 2, col, 255, 0); mc_rrect(c, x + s * 0.25, y - s, s * 0.55, 2 * s, 2, col, 255, 0); break;
    case MU_SHUF: {
        double w = s * 0.22, a = s * 0.45;
        mc_line(c, x - s, y - s * 0.6, x + s * 0.55, y + s * 0.6, w, col, 255); mc_line(c, x - s, y + s * 0.6, x + s * 0.55, y - s * 0.6, w, col, 255);
        double t1[6] = {x + s, y - s * 0.6, x + s - a, y - s * 0.6 - a, x + s - a, y - s * 0.6 + a}; mc_poly(c, t1, 3, col, 255);
        double t2[6] = {x + s, y + s * 0.6, x + s - a, y + s * 0.6 - a, x + s - a, y + s * 0.6 + a}; mc_poly(c, t2, 3, col, 255);
        break; }
    case MU_REP: {
        double a = s * 0.45;
        mc_rrect(c, x - s, y - s * 0.6, 2 * s, s * 1.2, s * 0.5, col, 255, s * 0.22);
        double t[6] = {x + s * 0.55, y - s * 0.6, x + s * 0.55 - a, y - s * 0.6 - a, x + s * 0.55 - a, y - s * 0.6 + a}; mc_poly(c, t, 3, col, 255);
        break; }
    }
}
static const char *mu_strength_word(int s) { return s <= 0 ? "Off" : s <= 30 ? "Light" : s <= 60 ? "Gentle" : "Strong"; }
static void mu_focus(MC *c, int x, int y, int w, int h) {
    mc_rrect(c, x - 10, y, w + 20, h, 14, MC_ACC2, 150, 0); mc_rrect(c, x - 10, y, w + 20, h, 14, MC_ACC, 255, 2);
}
static void mu_rowtext(MC *c, int x, int y, int h, int w, const char *t, const char *d) {
    mc_text_fit(c, MF_ROWB, x, y + h / 2 - 22, w, t, MC_TEXT, 255);
    mc_text_fit(c, MF_SMALL, x, y + h / 2 + 2, w, d, MC_MUTED, 255);
}
static void mu_seg(MC *c, int x, int y, int w, int h, const char *a, const char *b, int on) {
    mc_rrect(c, x, y, w, h, h / 2, MC_DEEP, 255, 0); mc_rrect(c, x, y, w, h, h / 2, MC_LINE, 255, 1);
    mc_rrect(c, x + (on ? w / 2 : 0), y, w / 2, h, h / 2, MC_GO, 255, 0);
    const char *l[2] = {a, b};
    for (int k = 0; k < 2; k++) mc_text(c, k == on ? MF_ROWB : MF_ROW, x + k * w / 2 + (w / 2 - mc_text_w(k == on ? MF_ROWB : MF_ROW, l[k])) / 2, y + (h - mfonts[MF_ROW].line) / 2, l[k], k == on ? 0x0b2414 : MC_TEXT, 255);
}



enum { MU_HPL = 1, MU_HGAME, MU_HRECENT, MU_HALB };
static int mu_left(const MenuState *m, int *src, int *hdr, int max) {
    int n = 0, ns = musicplay_sources();
    if (m->mu_bt >= 2) return 0;
    if (m->mu_bt == 1) { for (int s = 1; s < ns && n < max; s++) if (musicplay_source_kind(s) == 2) { hdr[n] = n ? 0 : MU_HALB; src[n++] = s; } return n; }
    int first = 1, game = -1;
    for (int s = 1; s < ns && n < max; s++) if (musicplay_source_kind(s) == 1) { hdr[n] = first ? MU_HPL : 0; first = 0; src[n++] = s; }
    for (int s = 1; s < ns; s++) if (musicplay_source_kind(s) == 2 && m->title[0] && !strcmp(musicplay_source_name(s), m->title)) game = s;
    if (game > 0 && n < max) { hdr[n] = MU_HGAME; src[n++] = game; }
    int rec[8], nr = musicplay_recent_albums ? musicplay_recent_albums(rec, 8) : 0, k = 0;
    for (int i = 0; i < nr && k < 4 && n < max; i++) if (rec[i] != game) { hdr[n] = k ? 0 : MU_HRECENT; src[n++] = rec[i]; k++; }
    return n;
}
static int mu_shown(const MenuState *m) {
    int src[256], hdr[256], n = mu_left(m, src, hdr, 256);
    if (m->mu_bt >= 2 || !n) return 0;
    return src[m->mu_li < 0 ? 0 : m->mu_li >= n ? n - 1 : m->mu_li];
}
#include <ctype.h>
static int mu_has(const char *hay, const char *q) {
    size_t n = strlen(q); if (!n) return 1;
    for (; *hay; hay++) { size_t k = 0; while (k < n && hay[k] && tolower((unsigned char)hay[k]) == tolower((unsigned char)q[k])) k++; if (k == n) return 1; }
    return 0;
}
static int mu_items(const MenuState *m, const int **out) {
    static int L[8192]; int n = 0;
    if (m->mu_bt == 3) {
        const char *q = m->kb ? m->kb_buf : m->mu_q;
        if (q[0]) for (int i = 0; i < musicplay_count() && n < 8192; i++) if (mu_has(musicplay_title(i), q) || mu_has(musicplay_game(i), q)) L[n++] = i;
    } else { int s = mu_shown(m), ln = musicplay_source_len(s); for (int k = 0; k < ln && n < 8192; k++) L[n++] = musicplay_source_song(s, k); }
    *out = L; return n;
}
static void mu_cover(MC *c, const M2Bg *b, int s, int x, int y, int w, int h) {
    const unsigned char *t = b && s > 0 && s < 256 ? b->mu_th[s] : 0;
    mc_rrect(c, x, y, w, h, 4, MC_DEEP, 255, 0);
    if (t) m2_rgb_fit(c, x, y, w, h, t, b->mu_thw[s], b->mu_thh[s], 2);
    else mc_icon(c, IC_MUSIC, x + w * 0.2, y + h * 0.2, w * 0.6 / 24.0, MC_DIM);
}
static void mu_browse(MC *c, const MenuState *m, const M2Bg *b) {
    int W = c->w, top = 136, bot = c->h - 64, cur = musicplay_current();
    {
        static const char *bt[4] = {"Playlists", "Albums", "All songs", "Search"};
        int x = 348, w = 4 * 118, f = m->mu_col == 0 && m->sel2 == MU_BTAB;
        if (f) { mc_rrect(c, x - 6, top - 6, w + 12, 50, 25, MC_GO, 60, 0); mc_rrect(c, x - 4, top - 4, w + 8, 46, 23, MC_GO, 255, 2); }
        mc_rrect(c, x, top, w, 38, 19, MC_DEEP, 255, 0); mc_rrect(c, x, top, w, 38, 19, MC_LINE, 255, 1);
        mc_rrect(c, x + m->mu_bt * 118, top, 118, 38, 19, MC_GO, 255, 0);
        for (int k = 0; k < 4; k++) { int on = k == m->mu_bt, fo = on ? MF_ROWB : MF_ROW;
            mc_text(c, fo, x + k * 118 + (118 - mc_text_w(fo, bt[k])) / 2, top + (38 - mfonts[MF_ROW].line) / 2, bt[k], on ? 0x0b2414 : MC_TEXT, 255); }
        m2_inside(c, x, top, w, 38);
    }
    if (cur >= 0) {
        int w = 320, x = W - 48 - w; char t[160]; int el = (int)musicplay_elapsed();
        mc_rrect(c, x, top - 4, w, 46, 12, MC_PANEL, 220, 0); mc_rrect(c, x, top - 4, w, 46, 12, MC_LINE, 255, 1);
        mu_cover(c, b, musicplay_song_album ? musicplay_song_album(cur) : -1, x + 8, top + 1, 36, 36);
        snprintf(t, sizeof t, "%s  -  %d:%02d", musicplay_title(cur), el / 60, el % 60);
        mc_text_fit(c, MF_ROWB, x + 54, top + (38 - mfonts[MF_ROW].line) / 2, w - 90, t, MC_TEXT, 255);
        mu_glyph(c, musicplay_paused() ? MU_PLAY : MU_PLAY + 100, x + w - 18, top + 19, 6, MC_TEXT);
    }
    mc_rrect(c, 48, top + 54, W - 96, 1, 0, MC_LINE, 255, 0);
    int src[256], hdr[256], nl = mu_left(m, src, hdr, 256), y0 = top + 70;
    static const char *hn[5] = {"", "PLAYLISTS", "THIS GAME", "RECENT ALBUMS", "ALBUMS"};
    int rx = 48;
    if (m->mu_bt < 2) {
        int lw = 360, ih = 50, hh = 32, y = y0, sel = m->mu_li < 0 ? 0 : m->mu_li >= nl ? nl - 1 : m->mu_li;
        int ys[256], tot = 0; for (int i = 0; i < nl; i++) { if (hdr[i]) tot += hh; ys[i] = tot; tot += ih; }
        int off = 0; if (nl && ys[sel] + ih > bot - y0) off = ys[sel] + ih - (bot - y0);
        if (!nl) { mc_text(c, MF_SMALL, 64, y + 8, hn[m->mu_bt ? MU_HALB : MU_HPL], MC_DIM, 255);
                   mc_text_fit(c, MF_ROW, 64, y + 40, lw - 32, m->mu_bt ? "No albums" : "Make playlists on Sentinel's Music page", MC_MUTED, 255); }
        for (int i = 0; i < nl; i++) {
            int yy = y0 + ys[i] - off; if (yy < y0 - 4 || yy + ih > bot + 4) continue;
            if (hdr[i] && yy - hh >= y0 - 4) mc_text(c, MF_SMALL, 64, yy - hh + 8, hn[hdr[i]], MC_DIM, 255);
            int on = m->mu_col == 1 && i == sel, s = src[i], kd = musicplay_source_kind(s); char cnt[16];
            m2_inside(c, 48, yy, lw, ih - 6);
            if (on) { mc_rrect(c, 48, yy, lw, ih - 6, 12, MC_GO, 40, 0); mc_rrect(c, 48, yy, lw, ih - 6, 12, MC_GO, 255, 2.5); }
            else if (i == sel) mc_rrect(c, 48, yy, lw, ih - 6, 12, MC_PANEL, 200, 0);
            if (kd == 2) mu_cover(c, b, s, 62, yy + 4, 30, 36);
            else { mc_rrect(c, 60, yy + 5, 34, 34, 8, MC_PANEL2, 255, 0); mc_icon(c, IC_MUSIC, 66, yy + 11, 22 / 24.0, MC_MUTED); }
            mc_text_fit(c, MF_ROW, 108, yy + (ih - 6 - mfonts[MF_ROW].line) / 2, lw - 120, musicplay_source_name(s), MC_TEXT, 255);
            snprintf(cnt, sizeof cnt, "%d", musicplay_source_len(s));
            mc_text_r(c, MF_ROW, 48 + lw - 14, yy + (ih - 6 - mfonts[MF_ROW].line) / 2, cnt, MC_DIM, 255);
        }
        mc_rrect(c, 48 + lw + 18, top + 55, 1, bot - top - 55, 0, MC_LINE, 255, 0);
        rx = 48 + lw + 38;
    }

    const int *L; int s = mu_shown(m), n = mu_items(m, &L), rw = W - 48 - rx, secs = 0, nxt = musicplay_upnext ? musicplay_upnext() : -1;
    for (int k = 0; k < n; k++) secs += musicplay_secs(L[k]);
    if (m->mu_bt == 3) {
        const char *q = m->kb ? m->kb_buf : m->mu_q; int f = m->mu_col == 2 && m->mu_song < 0; char t[96];
        m2_inside(c, rx, y0 + 10, rw, 50);
        mc_rrect(c, rx, y0 + 10, rw, 50, 25, MC_DEEP, 255, 0); mc_rrect(c, rx, y0 + 10, rw, 50, 25, f ? MC_GO : MC_LINE, 255, f ? 2.5 : 1);
        mc_text_fit(c, MF_MED, rx + 24, y0 + 10 + (50 - mfonts[MF_MED].line) / 2, rw - 260, q[0] ? q : "Search your songs and games", q[0] ? MC_TEXT : MC_DIM, 255);
        if (q[0]) { snprintf(t, sizeof t, "%d %s", n, n == 1 ? "song" : "songs"); mc_text_r(c, MF_ROW, rx + rw - 24, y0 + 10 + (50 - mfonts[MF_ROW].line) / 2, t, MC_MUTED, 255); }
    } else {   int cv = 84, al[4], na = 0;
        for (int k = 0; k < n && na < 4; k++) { int a = musicplay_song_album(L[k]), d = 0; for (int j = 0; j < na; j++) d |= al[j] == a; if (!d && a > 0) al[na++] = a; }
        if (na >= 4) for (int q = 0; q < 4; q++) mu_cover(c, b, al[q], rx + (q % 2) * cv / 2, y0 + (q / 2) * cv / 2, cv / 2 - 1, cv / 2 - 1);
        else mu_cover(c, b, na ? al[0] : -1, rx, y0, cv, cv);
        char t[80]; int h = secs / 3600, mn = secs / 60 % 60;
        if (h) snprintf(t, sizeof t, "%d %s  -  %d h %d min", n, n == 1 ? "song" : "songs", h, mn); else snprintf(t, sizeof t, "%d %s  -  %d min", n, n == 1 ? "song" : "songs", secs ? mn ? mn : 1 : 0);
        mc_text_fit(c, MF_MED, rx + cv + 18, y0 + 12, rw - cv - 300, musicplay_source_name(s), MC_TEXT, 255);
        mc_text(c, MF_ROW, rx + cv + 18, y0 + 48, t, MC_MUTED, 255);
        int bx = rx + rw - 260, by = y0 + 22, pb = m->mu_col == 2 && m->mu_song < 0;
        for (int k = 0; k < 2; k++) {
            int x = k ? bx + 124 : bx, w = k ? 136 : 112, f = pb && m->mu_pb == k;
            m2_inside(c, x, by, w, 40);
            if (f) mc_rrect(c, x - 5, by - 5, w + 10, 50, 25, MC_GO, 70, 0);
            mc_rrect(c, x, by, w, 40, 20, k ? MC_PANEL : MC_GO, 255, 0); mc_rrect(c, x, by, w, 40, 20, f ? MC_TEXT : k ? MC_LINE : MC_GO, 255, f ? 2 : 1);
            if (!k) { mu_glyph(c, MU_PLAY, x + 30, by + 20, 7, 0x0b2414); mc_text(c, MF_ROWB, x + 46, by + (40 - mfonts[MF_ROW].line) / 2, "Play", 0x0b2414, 255); }
            else { mu_glyph(c, MU_SHUF, x + 30, by + 20, 8, MC_WORK); mc_text(c, MF_ROW, x + 48, by + (40 - mfonts[MF_ROW].line) / 2, "Shuffle", MC_TEXT, 255); }
        }
    }
    int ly = y0 + (m->mu_bt == 3 ? 78 : 104), rh = 56, rows = (bot - ly) / rh; if (rows < 1) rows = 1;
    if (m->mu_bt == 3 && !n) mc_text(c, MF_ROW, rx + 24, ly + 10, (m->kb ? m->kb_buf : m->mu_q)[0] ? "No songs match" : "Press A to type", MC_MUTED, 255);
    int sel = m->mu_song, first = (sel < 0 ? 0 : sel) - rows / 2; if (first > n - rows) first = n - rows; if (first < 0) first = 0;
    for (int k = 0; k < rows && first + k < n; k++) {
        int i = first + k, yy = ly + k * rh, h = rh - 6, sg = L[i], on = m->mu_col == 2 && i == sel, play = sg == cur && cur >= 0;
        m2_inside(c, rx, yy, rw, h);
        mc_rrect(c, rx, yy, rw, h, 10, play ? MC_GO : MC_PANEL, play ? 70 : (k % 2 ? 0 : 110), 0);
        if (on) mc_rrect(c, rx, yy, rw, h, 10, MC_GO, 255, 2.5);
        mu_cover(c, b, musicplay_song_album(sg), rx + 14, yy + 5, 34, h - 10);
        mc_text_fit(c, MF_ROW, rx + 62, yy + 4, rw - 200, musicplay_title(sg), MC_TEXT, 255);
        mc_text_fit(c, MF_SMALL, rx + 62, yy + 28, rw - 200, musicplay_game(sg), MC_MUTED, 255);
        int sc = musicplay_secs(sg); char t[16] = ""; if (sc) snprintf(t, sizeof t, "%d:%02d", sc / 60, sc % 60);
        mc_text_r(c, MF_ROW, rx + rw - 16, yy + (h - mfonts[MF_ROW].line) / 2, t, MC_MUTED, 255);
        if (sg == nxt && !play) { int tw = mc_text_w(MF_SMALL, "next") + 16, tx = rx + rw - 80 - tw;
            mc_rrect(c, tx, yy + h / 2 - 11, tw, 22, 11, MC_WORK, 50, 0); mc_text(c, MF_SMALL, tx + 8, yy + h / 2 - 8, "next", MC_WORK, 255); }
    }
    if (m->mu_pick) {
        int ps[256], np = 0; for (int q = 1; q < musicplay_sources() && np < 256; q++) if (musicplay_source_kind(q) == 1) ps[np++] = q;
        int w = 460, h = 90 + (np ? (np > 8 ? 8 : np) * 46 : 40), x = (W - w) / 2, y = (c->h - h) / 2;
        mc_rrect(c, 0, 0, W, c->h, 0, 0x000000, 120, 0);
        mc_rrect(c, x, y, w, h, 18, MC_PANEL, 250, 0); mc_rrect(c, x, y, w, h, 18, MC_LINE, 255, 1);
        int sg = m->mu_song >= 0 && m->mu_song < n ? L[m->mu_song] : -1; char t[160]; snprintf(t, sizeof t, "Add \"%s\" to", musicplay_title(sg));
        mc_text_fit(c, MF_ROWB, x + 22, y + 20, w - 44, t, MC_TEXT, 255);
        if (!np) mc_text_fit(c, MF_ROW, x + 22, y + 60, w - 44, "No playlists yet - make one on Sentinel's Music page", MC_MUTED, 255);
        int f = m->mu_pi - 3 < 0 ? 0 : m->mu_pi - 3; if (f > np - 8) f = np - 8; if (f < 0) f = 0;
        for (int k = 0; k < 8 && f + k < np; k++) { int yy = y + 62 + k * 46, on = f + k == m->mu_pi;
            if (on) { mc_rrect(c, x + 14, yy, w - 28, 40, 10, MC_GO, 40, 0); mc_rrect(c, x + 14, yy, w - 28, 40, 10, MC_GO, 255, 2); }
            mc_text_fit(c, MF_ROW, x + 30, yy + (40 - mfonts[MF_ROW].line) / 2, w - 60, musicplay_source_name(ps[f + k]), MC_TEXT, 255); }
    }
    if (m->kb) m2_kb_draw(c, m, "Type a song or game - or use your keyboard");
}
static void m2_page_music(MC *c, const MenuState *m, const M2Bg *b) {
    int W = c->w, top = 136, bot = c->h - 64;
    if (!mu_have()) {
        mc_text(c, MF_MED, 48, top + 10, "No songs here yet.", MC_TEXT, 255);
        mc_text_fit(c, MF_ROW, 48, top + 44, W - 96, "In Sentinel: the Music page - Bring in music. Your songs and playlists show up here the next time you play.", MC_MUTED, 255);
        return;
    }
    int cur = musicplay_current(), pf = m->mu_col == 0 && m->sel2 == MU_TABS;

    m2_inside(c, 48, top, 280, 38);
    if (pf) { mc_rrect(c, 42, top - 6, 292, 50, 25, MC_ACC, 60, 0); mc_rrect(c, 44, top - 4, 288, 46, 23, MC_ACC, 255, 2); }
    mu_seg(c, 48, top, 280, 38, "Now playing", "Browse", m->mu_view);
    int y0 = top + 58;
    if (m->mu_view == 1) { mu_browse(c, m, b); return; }

    int x = 48, art = bot - y0 - 168; if (art > 360) art = 360; if (art < 120) art = 120;
    int lw = art < 290 ? 290 : art, ax = x, y = y0;
    const unsigned char *cov = cur >= 0 && b ? b->mu_cov : 0;
    m2_inside(c, ax, y, art, art);
    mc_rrect(c, ax, y, art, art, 12, MC_DEEP, 255, 0);
    if (cov) m2_rgb_fit(c, ax, y, art, art, cov, b->mu_cw, b->mu_ch, 2);
    else mc_icon(c, IC_MUSIC, ax + art / 2 - art * 0.18, y + art / 2 - art * 0.18, art * 0.36 / 24.0, cur >= 0 ? MC_ACC : MC_DIM);
    y += art + 12;
    char sub[200];
    if (cur < 0) snprintf(sub, sizeof sub, "Pick a list in Browse, or press play");
    else if (musicplay_waiting()) snprintf(sub, sizeof sub, "Getting the song ready...");
    else { int s = musicplay_source_playing ? musicplay_source_playing() : -1;
           if (s > 0) snprintf(sub, sizeof sub, "%s  -  from \"%s\"", musicplay_game(cur), musicplay_source_name(s)); else snprintf(sub, sizeof sub, "%s", musicplay_game(cur)); }
    mc_text_fit(c, MF_MED, x, y, lw, cur >= 0 ? musicplay_title(cur) : "Nothing playing", MC_TEXT, 255);
    mc_text_fit(c, MF_ROW, x, y + 32, lw, sub, MC_MUTED, 255);
    y += 62;
    {   int secs = cur >= 0 ? musicplay_secs(cur) : 0, el = cur >= 0 ? (int)musicplay_elapsed() : 0; char t1[16], t2[16] = "";
        if (secs && el > secs) el = secs;
        snprintf(t1, sizeof t1, "%d:%02d", el / 60, el % 60);
        if (secs) snprintf(t2, sizeof t2, "-%d:%02d", (secs - el) / 60, (secs - el) % 60);
        int bx = x + 44, bw = lw - 96;
        mc_text(c, MF_SMALL, x, y, t1, MC_MUTED, 255); mc_text_r(c, MF_SMALL, x + lw, y, t2, MC_MUTED, 255);
        mc_rrect(c, bx, y + 8, bw, 5, 2.5, MC_LINE, 255, 0);
        if (secs) mc_rrect(c, bx, y + 8, bw * mc_clamp01((double)el / secs), 5, 2.5, MC_TEXT, 255, 0); }
    y += 28;
    {   int cy = y + 36, gap = lw / 5;
        for (int k = 0; k < 5; k++) {
            int g = mu_row[k], cx = x + gap / 2 + k * gap, play = g == MU_PLAY, r = play ? 30 : 22, sel = m->mu_col == 0 && m->sel2 == g;
            int lit = (g == MU_SHUF && musicplay_shuffle()) || (g == MU_REP && musicplay_repeat());
            m2_inside(c, cx - r - 6, cy - r - 6, 2 * r + 12, 2 * r + 12);
            if (sel) { mc_circle(c, cx, cy, r + 7, MC_ACC, 60, 0); mc_circle(c, cx, cy, r + 3, MC_ACC, 255, 3); }
            if (play) mc_circle(c, cx, cy, r, MC_TEXT, 255, 0); else if (sel) mc_circle(c, cx, cy, r, MC_ACC2, 235, 0);
            mu_glyph(c, play && cur >= 0 && !musicplay_paused() ? MU_PLAY + 100 : g, cx, cy, play ? 11 : 8, play ? MC_DEEP : lit ? MC_GO : sel ? MC_TEXT : MC_MUTED);
            if (g == MU_REP && musicplay_repeat() == 2) mc_text(c, MF_SMALL, cx + 8, cy - 3, "1", MC_GO, 255);
            if (lit) mc_circle(c, cx, cy + r - 4, 2.5, MC_GO, 255, 0);
        }
    }

    int rx = x + lw + 44, rw = W - 48 - rx, n = m->mu_adv ? 3 : 4, rh = (bot - y0 - (m->mu_adv ? 50 : 80)) / n; if (rh > 64) rh = 64; if (rh < 46) rh = 46;
    int ry = y0;
    if (m->mu_adv) { mc_text(c, MF_ROWB, rx, ry + 6, "<  Advanced", MC_TEXT, 255); ry += 44; }
    for (int i = 0; i < n; i++, ry += rh) {
        int it = m->mu_adv ? (i == 0 ? MU_AMATCH : i == 1 ? MU_AHEIGHT : -1) : (i == 0 ? MU_MINE : i == 1 ? MU_VOL : i == 2 ? MU_REM : MU_ADV);
        int sel = m->mu_col == 0 && it >= 0 && m->sel2 == it, cw = 230, cx = rx + rw - cw, cyy = ry + rh / 2;
        if (it == MU_ADV) {
            ry += 14; int h = rh + 4; m2_inside(c, rx, ry, rw, h);
            if (sel) mu_focus(c, rx + 10, ry, rw - 20, h);
            else { mc_rrect(c, rx, ry, rw, h, 14, MC_PANEL, 200, 0); mc_rrect(c, rx, ry, rw, h, 14, MC_LINE, 255, 1); }
            mc_icon(c, IC_SLIDERS, rx + 16, ry + h / 2 - 12, 1.0, MC_MUTED);
            char d[160]; int st = musicplay_strength();
            snprintf(d, sizeof d, "Loudness matching: %s (%d %%)  -  Music height %d %%  -  live meter", mu_strength_word(st), st, m->musicup);
            mu_rowtext(c, rx + 56, ry, h, rw - 100, "Advanced", d);
            double t[6] = {rx + rw - 26, cyy + 14 - 5, rx + rw - 26, cyy + 14 + 5, rx + rw - 18, cyy + 14}; mc_poly(c, t, 3, MC_MUTED, 255);
            {
                int hy = ry + h + 18, hx = rx; if (hy + 26 > bot) break;
                hx = mc_text(c, MF_ROW, hx, hy + 3, "During play: hold", MC_MUTED, 255) + 10;
                static const char *ch[3] = {"L", "R", "Z"};
                for (int q = 0; q < 3; q++) { hx = mc_chip(c, hx, hy, ch[q], MC_CODE) + 6; }
                hx = mc_text(c, MF_ROW, hx + 4, hy + 3, "+", MC_MUTED, 255) + 10;
                hx = mc_chip(c, hx, hy, "< >", MC_CODE) + 8; hx = mc_text(c, MF_ROW, hx, hy + 3, "song", MC_MUTED, 255) + 18;
                hx = mc_chip(c, hx, hy, "^ v", MC_CODE) + 8; mc_text(c, MF_ROW, hx, hy + 3, "album  -  no need to open this menu", MC_MUTED, 255);
            }
            break;
        }
        m2_inside(c, rx, ry, rw, rh);
        if (sel) mu_focus(c, rx, ry + 2, rw, rh - 4);
        if (i + 1 < n && !sel) mc_rrect(c, rx, ry + rh - 1, rw, 1, 0, MC_LINE, 255, 0);
        char d[200], v[24] = "";
        switch (it) {
        case MU_MINE: mu_rowtext(c, rx, ry, rh, rw - cw - 20, "Game's music", "Mute the game's own music and play yours in its place");
            mu_seg(c, cx, cyy - 18, cw, 36, "Original", "Play mine", musicplay_mine()); break;
        case MU_VOL: mu_rowtext(c, rx, ry, rh, rw - cw - 20, "Music volume", "Same Music slider as the Sound tab");
            mc_slider(c, cx + 10, cyy, cw - 80, m->music / 150.0, 0); snprintf(v, sizeof v, "%d %%", m->music); break;
        case MU_REM: { int s = musicplay_source_playing ? musicplay_source_playing() : -1; char t[140];
            snprintf(t, sizeof t, "Remember for %s", m->title[0] ? m->title : "this game");
            if (musicplay_mine()) snprintf(d, sizeof d, "Next time this game starts with \"%s\" and Play mine", musicplay_source_name(s < 0 ? 0 : s));
            else snprintf(d, sizeof d, "Next time this game starts with its own music");
            mu_rowtext(c, rx, ry, rh, rw - 90, t, d); mc_toggle(c, rx + rw - 50, cyy - 12, musicplay_remember && musicplay_remember()); break; }
        case MU_AMATCH: { int st = musicplay_strength();
            mu_rowtext(c, rx, ry, rh, rw - cw - 20, "Loudness matching", "Your song gets quieter where the game's music would - never louder than the slider");
            mc_slider(c, cx - 30, cyy, cw - 80, st / 100.0, 0); snprintf(v, sizeof v, "%s %d %%", st ? mu_strength_word(st) : "", st); if (!st) snprintf(v, sizeof v, "Off"); break; }
        case MU_AHEIGHT: mu_rowtext(c, rx, ry, rh, rw - cw - 20, "Music height", "How much of the music comes from the height speakers (the Sound tab's setting)");
            mc_slider(c, cx + 10, cyy, cw - 80, m->musicup / 100.0, 0); snprintf(v, sizeof v, "%d %%", m->musicup); break;
        default: {
            double g = musicplay_gain ? musicplay_gain() : 1; if (!musicplay_mine() || cur < 0) g = 0;
            mu_rowtext(c, rx, ry, rh, rw - cw - 20, "Live meter", musicplay_mine() && cur >= 0 ? "How loud your song plays right now, following the game's music" : "Shows while your songs play");
            mc_rrect(c, cx + 10, cyy - 5, cw - 70, 10, 5, MC_LINE, 255, 0); mc_rrect(c, cx + 10, cyy - 5, (cw - 70) * mc_clamp01(g), 10, 5, MC_GO, 255, 0);
            snprintf(v, sizeof v, "%d %%", (int)(g * 100 + 0.5)); break; }
        }
        if (v[0]) mc_text_r(c, MF_ROW, rx + rw, cyy - mfonts[MF_ROW].line / 2, v, sel ? MC_WORK : MC_MUTED, 255);
    }
}

static void m2_page_controls(MC *c, const MenuState *m, const M2Bg *b) {
    int W = c->w, top = 140, pl = m->ctl_pl & 3, lw = 270, gx = 48 + lw + 20, gw = W - gx - 48;
    for (int p = 0; p < 4; p++) {
        int y = top + p * 96, sel = m->sel2 == CTL_PLAYER && p == pl, on = p == pl;
        if (sel) m2_tile(c, 48, y, lw, 84, 1);
        else { mc_rrect(c, 48, y, lw, 84, 16, on ? MC_PANEL2 : MC_PANEL, 220, 0); mc_rrect(c, 48, y, lw, 84, 16, on ? MC_ACC : MC_LINE, 255, on ? 2 : 1); }
        char t[16]; snprintf(t, sizeof t, "Player %d", p + 1);
        mc_text(c, MF_MED, 66, y + 14, t, MC_TEXT, 255);
        mc_circle(c, 70, y + 56, 4, b->ctl_has[p] ? MC_GO : MC_DIM, 255, 0);
        mc_text_fit(c, MF_SMALL, 82, y + 48, lw - 44, b->ctl_has[p] ? b->ctl_dev[p] : "Plug in a controller", MC_MUTED, 255);
    }
    mc_text_fit(c, MF_SMALL, 48, top + 4 * 96 + 6, lw, "A controller you plug in takes the next free player.", MC_DIM, 255);
    mc_rrect(c, gx, top, gw, c->h - top - 80, 20, MC_PANEL, 205, 0); mc_rrect(c, gx, top, gw, c->h - top - 80, 20, MC_LINE, 255, 1);
    char hd[96]; snprintf(hd, sizeof hd, "Player %d buttons", pl + 1);
    mc_text(c, MF_MED, gx + 20, top + 16, hd, MC_TEXT, 255);
    mc_text_r(c, MF_SMALL, gx + gw - 20, top + 22, b->ctl_gc[pl] ? "GameCube controller layout (every GameCube controller)" : b->ctl_all ? "Saved at once - the controls of all games" : "Saved at once - this game's own controls", MC_DIM, 255);
    int cols = 4, cw = (gw - 40 - 3 * 12) / cols, bh = 58, y0 = top + 56;
    for (int i = 0; i < 12; i++) {
        int x = gx + 20 + (i % cols) * (cw + 12), y = y0 + (i / cols) * (bh + 12), sel = m->sel2 == i + 1, wait = m->ctl_wait == i + 1;
        if (sel) { mc_rrect(c, x - 3, y - 3, cw + 6, bh + 6, 14, MC_ACC, 50, 0); mc_rrect(c, x, y, cw, bh, 12, MC_ACC2, 230, 0); mc_rrect(c, x, y, cw, bh, 12, MC_ACC, 255, 2); }
        else { mc_rrect(c, x, y, cw, bh, 12, MC_DEEP, 200, 0); mc_rrect(c, x, y, cw, bh, 12, MC_LINE, 255, 1); }
        Uint32 chip = i == 0 ? MC_GO : i == 1 ? MC_STOP : i == 4 ? MC_ACC : i == 7 ? MC_CODE : i >= 5 ? MC_MUTED : MC_CODE;
        const char *nm = i < 8 ? ctl_gcname[i] : i == 8 ? "Up" : i == 9 ? "Down" : i == 10 ? "Left" : "Right";
        int tx = x + 10 + (mc_text_w(MF_SMALL, nm) + 16 < 26 ? 26 : mc_text_w(MF_SMALL, nm) + 16) + 10;
        mc_chip(c, x + 10, y + 16, nm, chip);
        mc_text_fit(c, MF_ROWB, tx, y + 10, x + cw - 10 - tx, wait ? "Press a button..." : b->ctl_btn[pl][i], wait ? MC_WORK : MC_TEXT, 255);
        mc_text_fit(c, MF_SMALL, tx, y + 32, x + cw - 10 - tx, i >= 8 ? "D-pad" : i == 5 || i == 6 ? "trigger" : "button", MC_DIM, 255);
    }
    const char *lab[5] = {"Main stick", "Stick dead zone", "Same buttons as player 1", "Back to the standard buttons", "Quick panel: L + R held +"};
    int ry = y0 + 3 * (bh + 12) + 6, rw = (gw - 40 - 12) / 2;
    for (int k = 0; k < 5; k++) {
        int i = CTL_STICK + k, x = gx + 20 + (k % 2) * (rw + 12), y = ry + (k / 2) * 52, sel = m->sel2 == i, dis = i == CTL_SAME && pl == 0;
        if (sel) { mc_rrect(c, x, y, rw, 44, 12, MC_ACC2, 220, 0); mc_rrect(c, x, y, rw, 44, 12, MC_ACC, 255, 2); }
        else mc_rrect(c, x, y, rw, 44, 12, MC_DEEP, 200, 0);
        mc_text(c, MF_ROW, x + 14, y + 12, lab[k], dis ? MC_DIM : MC_TEXT, 255);
        char v[40] = "";
        if (i == CTL_STICK) snprintf(v, sizeof v, "%s", b->ctl_stick[pl] ? "Right stick" : "Left stick");
        if (i == CTL_DZ) { mc_slider(c, x + rw - 200, y + 22, 130, b->ctl_dz[pl] / 60.0, 0); snprintf(v, sizeof v, "%d %%", b->ctl_dz[pl]); }
        if (i == CTL_SAME) { if (dis) snprintf(v, sizeof v, "(players 2 - 4)"); else mc_toggle(c, x + rw - 58, y + 10, !b->ctl_own[pl]); }
        if (i == CTL_STD) snprintf(v, sizeof v, "press A");
        if (i == CTL_QUICK) { snprintf(v, sizeof v, "%s", b->ctl_quick); m2_inside(c, x, y, rw, 44); }
        if (*v) mc_text_r(c, MF_ROW, x + rw - 14, y + 12, v, sel ? MC_WORK : MC_MUTED, 255);
    }
    if (b->ctl_note[0]) mc_text_fit(c, MF_ROW, gx + 20, c->h - 112, gw - 40, b->ctl_note, MC_WORK, 255);
}




typedef struct { const char *name, *when, *group; int on, blocked, idx; } M2Cheat;
static int m2_cht_rows(M2Bg *b, const M2Cheat *c, int n) {
    int j = 0;
    for (int k = 0; k < n && j < CHT_MAX; k++) {
        const char *g = c[k].group ? c[k].group : "";
        if (*g) {
            int first = 1; for (int i = 0; i < k; i++) if (c[i].group && !strcmp(c[i].group, g)) { first = 0; break; }
            if (!first) continue;
            int tot = 0, on = 0; for (int i = k; i < n; i++) if (c[i].group && !strcmp(c[i].group, g)) { tot++; on += c[i].on != 0; }
            b->cht_hdr[j] = 1; b->cht_in[j] = 0; b->cht_gn[j] = tot; b->cht_gon[j] = on; b->cht_idx[j] = c[k].idx; b->cht_on[j] = 0; b->cht_blocked[j] = 0;
            snprintf(b->cht_name[j], sizeof b->cht_name[j], "%s", g); b->cht_when[j][0] = 0; j++;
            if (strcmp(b->cht_open, g)) continue;
        }
        for (int i = k; i < n && j < CHT_MAX; i++) {
            if (*g ? !(c[i].group && !strcmp(c[i].group, g)) : i != k) continue;
            b->cht_hdr[j] = 0; b->cht_in[j] = *g != 0; b->cht_gn[j] = b->cht_gon[j] = 0; b->cht_idx[j] = c[i].idx;
            snprintf(b->cht_name[j], sizeof b->cht_name[j], "%s", c[i].name ? c[i].name : "");
            snprintf(b->cht_when[j], sizeof b->cht_when[j], "%s", c[i].when ? c[i].when : "");
            b->cht_on[j] = c[i].on; b->cht_blocked[j] = c[i].blocked; j++;
        }
    }
    return j;
}

static void m2_page_cheats(MC *c, const MenuState *m, const M2Bg *b) {
    int W = c->w, top = 140, n = m->cht_n;
    if (!n) mc_text(c, MF_ROW, 48, c->h - 110, "No cheats for this game yet: copy a Gecko code (e.g. from a cheat site) and choose Paste a code.", MC_MUTED, 255);
    int rh = 56, rows = (c->h - top - 90) / rh, k0 = m->sel2 - rows + 1; if (k0 < 0) k0 = 0;
    for (int r = 0; r < rows && k0 + r <= n + 2; r++) {
        int k = k0 + r, y = top + r * rh, sel = k == m->sel2, w = W - 96;
        if (sel) { mc_rrect(c, 44, y - 4, w + 8, rh - 2, 16, MC_ACC, 45, 0); mc_rrect(c, 48, y, w, rh - 10, 14, MC_ACC2, 225, 0); mc_rrect(c, 48, y, w, rh - 10, 14, MC_ACC, 255, 2); }
        else { mc_rrect(c, 48, y, w, rh - 10, 14, MC_PANEL, 210, 0); mc_rrect(c, 48, y, w, rh - 10, 14, MC_LINE, 255, 1); }
        if (k == n) { mc_text(c, MF_ROWB, 66, y + 5, "Find a new cheat", MC_TEXT, 255);
                      mc_text(c, MF_SMALL, 66, y + 26, "Search the game's memory for a number you see (rings, lives, health) and keep it", MC_MUTED, 255); continue; }
        if (k == n + 1) { mc_text(c, MF_ROWB, 66, y + 5, "Paste a code", MC_TEXT, 255);
                      mc_text(c, MF_SMALL, 66, y + 26, "A Gecko or decrypted Action Replay code you copied (the first line may be its name)", MC_MUTED, 255); continue; }
        if (k == n + 2) { mc_text(c, MF_ROWB, 66, y + 12, "Turn every cheat off", MC_TEXT, 255); continue; }
        if (b->cht_hdr[k]) {
            int open = !strcmp(b->cht_open, b->cht_name[k]); char sub[96]; const char *lab = open ? "close" : "open";
            if (b->cht_gon[k]) snprintf(sub, sizeof sub, "%d cheat%s  -  %d on", b->cht_gn[k], b->cht_gn[k] == 1 ? "" : "s", b->cht_gon[k]);
            else snprintf(sub, sizeof sub, "%d cheat%s", b->cht_gn[k], b->cht_gn[k] == 1 ? "" : "s");
            mc_text_fit(c, MF_ROWB, 66, y + 5, w - 400, b->cht_name[k], MC_TEXT, 255);
            mc_text_fit(c, MF_SMALL, 66, y + 26, w - 400, sub, b->cht_gon[k] ? MC_WORK : MC_MUTED, 255);
            int tw = mc_text_w(MF_SMALL, lab) + 16; mc_rrect(c, 48 + w - 24 - tw, y + 12, tw, 22, 6, MC_DEEP, 230, 0); mc_text(c, MF_SMALL, 48 + w - 24 - tw + 8, y + 15, lab, MC_CODE, 255);
            continue;
        }
        int bl = b->cht_blocked[k]; const char *wh = b->cht_when[k]; int ind = b->cht_in[k] ? 28 : 0;
        mc_text_fit(c, MF_ROWB, 66 + ind, y + 5, w - 400 - ind, b->cht_name[k], bl ? MC_DIM : MC_TEXT, 255);
        char sub[96];
        if (bl) snprintf(sub, sizeof sub, "Changes the game's code - needs a build of the game with it");
        else if (!strcmp(wh, "level select")) snprintf(sub, sizeof sub, "The developers' own menu, left on the disc (a level select / test menu)");
        else if (!strcmp(wh, "permanent")) snprintf(sub, sizeof sub, "Saved to the memory card for good");
        else if (*wh) snprintf(sub, sizeof sub, "Takes effect at the %s", wh);
        else snprintf(sub, sizeof sub, "Works from the next frame");
        mc_text_fit(c, MF_SMALL, 66 + ind, y + 26, w - 400 - ind, sub, MC_MUTED, 255);
        if (*wh && !bl) { int tw = mc_text_w(MF_SMALL, wh) + 16; Uint32 col = !strcmp(wh, "permanent") ? MC_WORK : MC_CODE;
                          mc_rrect(c, 48 + w - 90 - tw, y + 12, tw, 22, 6, MC_DEEP, 230, 0); mc_text(c, MF_SMALL, 48 + w - 90 - tw + 8, y + 15, wh, col, 255); }
        if (bl) mc_rrect(c, 48 + w - 66, y + 11, 44, 24, 12, 0x26234a, 255, 0); else mc_toggle(c, 48 + w - 66, y + 11, b->cht_on[k]);
    }
    if (b->cht_note[0]) mc_text_fit(c, MF_ROW, 48, c->h - 78, W - 96, b->cht_note, MC_WORK, 255);
}


static const char *find_names[6] = {"Infinite health", "Infinite ammo", "Infinite lives", "Stop the timer", "Keep the money", "Type a name ..."};




static const char kb_keys[41] = "1234567890QWERTYUIOPASDFGHJKL-ZXCVBNM.'!";
static const char *kb_bottom[4] = {"Aa", "Space", "Delete", "Done"};
static void menu2_text(MenuState *m, const char *s);

static void m2_kb_draw(MC *c, const MenuState *m, const char *hint) {
    int W = c->w; char t[96];
    int kw = 760, kh = 96 + 5 * 58 + 40, kx = (W - kw) / 2, ky = (c->h - kh) / 2;
    mc_rrect(c, kx, ky, kw, kh, 20, MC_PANEL, 252, 0); mc_rrect(c, kx, ky, kw, kh, 20, MC_ACC, 255, 2);
    mc_rrect(c, kx + 24, ky + 20, kw - 48, 56, 12, MC_DEEP, 240, 0);
    snprintf(t, sizeof t, "%s_", m->kb_buf); mc_text_fit(c, MF_MED, kx + 40, ky + 34, kw - 80, m->kb_buf[0] ? t : hint, m->kb_buf[0] ? MC_TEXT : MC_DIM, 255);
    for (int k = 0; k < 44; k++) {
        int r = k < 40 ? k / 10 : 4, col = k < 40 ? k % 10 : k - 40, w = k < 40 ? 64 : 166, x = kx + 26 + col * (k < 40 ? 71 : 177), y = ky + 92 + r * 58, s2 = m->kb_sel == k;
        mc_rrect(c, x, y, w, 50, 10, s2 ? MC_WORK : MC_DEEP, s2 ? 255 : 230, 0);
        char key[8]; if (k < 40) { char ch2 = kb_keys[k]; if (!m->kb_caps && ch2 >= 'A' && ch2 <= 'Z') ch2 = (char)(ch2 + 32); key[0] = ch2; key[1] = 0; }
        else snprintf(key, sizeof key, "%s", kb_bottom[k - 40]);
        mc_text(c, k < 40 ? MF_MED : MF_ROW, x + w / 2 - mc_text_w(k < 40 ? MF_MED : MF_ROW, key) / 2, y + (k < 40 ? 10 : 14), key, s2 ? MC_DEEP : MC_TEXT, 255);
    }
    mc_text(c, MF_SMALL, kx + 26, ky + kh - 30, "A type  -  B delete  -  Start done  -  or type on your keyboard (Enter done, Esc back)", MC_DIM, 255);
}

static int m2_kb_input(MenuState *m, int key) {
    int up = key == SDLK_UP || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_UP), dn = key == SDLK_DOWN || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_DOWN);
    int lf = key == SDLK_LEFT || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_LEFT), rt = key == SDLK_RIGHT || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_RIGHT);
    int k = m->kb_sel, done = key == SDLK_RETURN || key == SDLK_KP_ENTER || key == MENU_PAD(SDL_CONTROLLER_BUTTON_START);
    size_t n = strlen(m->kb_buf);
    if (lf) k = k < 40 ? (k % 10 ? k - 1 : k + 9) : (k > 40 ? k - 1 : 43);
    if (rt) k = k < 40 ? (k % 10 < 9 ? k + 1 : k - 9) : (k < 43 ? k + 1 : 40);
    if (up) k = k < 10 ? 40 + (k * 4) / 10 : k < 40 ? k - 10 : 30 + ((k - 40) * 10) / 4;
    if (dn) k = k < 30 ? k + 10 : k < 40 ? 40 + ((k - 30) * 4) / 10 : ((k - 40) * 10) / 4;
    m->kb_sel = k;
    if (key == MENU_PAD(SDL_CONTROLLER_BUTTON_A)) {
        if (k < 40) { char s[2] = {kb_keys[k], 0}; if (!m->kb_caps && s[0] >= 'A' && s[0] <= 'Z') s[0] = (char)(s[0] + 32);
                      menu2_text(m, s); if (m->kb_caps == 1 && s[0] != ' ') m->kb_caps = 0; }
        else if (k == 40) m->kb_caps = !m->kb_caps;
        else if (k == 41) { menu2_text(m, " "); m->kb_caps = 1; }
        else if (k == 42) { if (n) m->kb_buf[n - 1] = 0; }
        else done = 1;
    }
    if (key == SDLK_BACKSPACE || key == MENU_PAD(SDL_CONTROLLER_BUTTON_B)) {
        if (n) m->kb_buf[n - 1] = 0; else if (key == MENU_PAD(SDL_CONTROLLER_BUTTON_B)) m->kb = 0; }
    if (key == SDLK_ESCAPE) m->kb = 0;
    if (done) { m->kb = 0; return 1; }
    return 0;
}
static void menu2_text(MenuState *m, const char *s) {
    for (; s && *s; s++) { size_t n = strlen(m->kb_buf); unsigned char ch = (unsigned char)*s;
        if (ch < 0x20 || ch > 0x7E || ch == '$' || ch == '{' || ch == '}' || n + 1 >= sizeof m->kb_buf) continue;
        m->kb_buf[n] = (char)ch; m->kb_buf[n + 1] = 0; }
}
static void m2_name_chooser(MC *c, const MenuState *m) {
    int W = c->w, cw = 620, ch = 112 + 7 * 50 + 30, cx = (W - cw) / 2, cy = (c->h - ch) / 2; char t[120];
    for (size_t k = 0; k < (size_t)c->w * c->h; k++) { Uint32 q = c->p[k]; c->p[k] = 0xFF000000u | (q >> 1 & 0x7F7F7F); }
    mc_rrect(c, cx, cy, cw, ch, 20, MC_PANEL, 250, 0); mc_rrect(c, cx, cy, cw, ch, 20, MC_ACC, 255, 2);
    mc_text(c, MF_HEAD, cx + 28, cy + 22, "What is it?", MC_TEXT, 255);
    mc_text(c, MF_ROW, cx + 28, cy + 66, "The name it gets in your cheats  (B: leave it as it is)", MC_MUTED, 255);
    for (int k = m->fname_keep ? 0 : 1; k < 7; k++) {
        int yy = cy + 104 + k * 50, s2 = m->fname_sel == k;
        if (s2) { mc_rrect(c, cx + 20, yy, cw - 40, 42, 12, MC_ACC2, 230, 0); mc_rrect(c, cx + 20, yy, cw - 40, 42, 12, MC_ACC, 255, 2); }
        if (k == 0) { snprintf(t, sizeof t, m->fname_full ? "<  Keep it full (each one's highest)  >" : "<  Keep it at %d  >", m->fname_val);
                      mc_text(c, MF_ROWB, cx + 40, yy + 11, t, s2 ? MC_TEXT : MC_MUTED, 255); continue; }
        mc_text(c, MF_ROW, cx + 40, yy + 11, find_names[k - 1], s2 ? MC_TEXT : MC_MUTED, 255);
    }
    mc_text(c, MF_SMALL, cx + 28, cy + ch - 34, m->fname_keep ? "Left / right on the first row: keep it at the number, or full" : "Up / down, A = this name", MC_DIM, 255);
    if (m->kb) m2_kb_draw(c, m, "Type a name - or use your keyboard");
}
static const char *find_how[5] = {"It is exactly this number", "It changed", "It did not change", "It went up", "It went down"};
static void m2_page_find(MC *c, const MenuState *m, const M2Bg *b) {
    int W = c->w, top = 136, lw = 520, rx = 48 + lw + 24, rw = W - rx - 48;
    mc_text(c, MF_ROW, 48, top - 2, "<  Cheats   /", MC_MUTED, 255); mc_text(c, MF_ROWB, 48 + mc_text_w(MF_ROW, "<  Cheats   / "), top - 2, "Find a new cheat", MC_TEXT, 255);

    int y = top + 34, sel = m->sel2 == 0;
    if (sel) { mc_rrect(c, 44, y - 4, lw + 8, 76, 18, MC_ACC, 45, 0); mc_rrect(c, 48, y, lw, 68, 16, MC_ACC2, 220, 0); mc_rrect(c, 48, y, lw, 68, 16, MC_ACC, 255, 2); }
    else { mc_rrect(c, 48, y, lw, 68, 16, MC_PANEL, 215, 0); mc_rrect(c, 48, y, lw, 68, 16, MC_LINE, 255, 1); }
    mc_text(c, MF_ROWB, 66, y + 10, "The number now", MC_TEXT, 255);
    mc_text(c, MF_SMALL, 66, y + 36, m->fdig ? "Up / down change the digit, left / right move, A done" : "A: change it (rings, lives, health ...)", MC_MUTED, 255);
    for (int d = 0; d < 5; d++) {
        int dx = 48 + lw - 22 - (5 - d) * 38, val = (m->fval / (int)pow(10, 4 - d)) % 10, on = m->fdig == d + 1;
        mc_rrect(c, dx, y + 12, 32, 44, 8, on ? MC_WORK : MC_DEEP, on ? 255 : 230, 0);
        char t[4]; snprintf(t, sizeof t, "%d", val); mc_text(c, MF_HEAD, dx + 16 - mc_text_w(MF_HEAD, t) / 2, y + 17, t, on ? MC_DEEP : MC_TEXT, 255);
    }
    for (int k = 0; k < 6; k++) {
        int yy = y + 82 + k * 50, s2 = m->sel2 == k + 1;
        if (s2) { mc_rrect(c, 48, yy, lw, 42, 12, MC_ACC2, 220, 0); mc_rrect(c, 48, yy, lw, 42, 12, MC_ACC, 255, 2); }
        else mc_rrect(c, 48, yy, lw, 42, 12, MC_PANEL, 210, 0);
        mc_text(c, MF_ROW, 66, yy + 11, k < 5 ? find_how[k] : "Start over (everything in memory again)", MC_TEXT, 255);
        if (k == 0) { char t[24]; snprintf(t, sizeof t, "= %d", m->fval); mc_text_r(c, MF_ROW, 48 + lw - 18, yy + 11, t, MC_MUTED, 255); }
    }

    mc_rrect(c, rx, y, rw, c->h - y - 84, 18, MC_PANEL, 205, 0); mc_rrect(c, rx, y, rw, c->h - y - 84, 18, MC_LINE, 255, 1);
    char t[96];
    if (b->f_left < 0) {
        mc_text(c, MF_MED, rx + 20, y + 18, "How it works", MC_TEXT, 255);
        const char *h[5] = {"1  Set the number you see (e.g. 42 rings) and choose", "    \"It is exactly this number\".", "2  Play until it changes, pause, set the new number", "    and search again. Each search narrows it down.",
                            "3  With a handful left: pick one and keep it at a number."};
        for (int i = 0; i < 5; i++) mc_text(c, MF_ROW, rx + 20, y + 58 + i * 28, h[i], MC_MUTED, 255);
        mc_text(c, MF_SMALL, rx + 20, y + 58 + 5 * 28 + 10, "No number to see (a timer, speed)? Use changed / went up / went down.", MC_DIM, 255);
    } else {
        snprintf(t, sizeof t, "%lld place%s in memory left", b->f_left, b->f_left == 1 ? "" : "s");
        mc_text(c, MF_MED, rx + 20, y + 18, t, b->f_left && b->f_left <= 6 ? MC_GO : MC_TEXT, 255);
        if (b->f_left > 6) mc_text(c, MF_ROW, rx + 20, y + 54, "Play on, then search again - shown when 6 or fewer are left.", MC_MUTED, 255);
        if (!b->f_left) mc_text(c, MF_ROW, rx + 20, y + 54, "None fit - Start over and try another search.", MC_WORK, 255);
        for (int k = 0; k < m->fres; k++) {
            int yy = y + 56 + k * 52, s2 = m->sel2 == 7 + k;
            if (s2) { mc_rrect(c, rx + 16, yy, rw - 32, 44, 12, MC_ACC2, 220, 0); mc_rrect(c, rx + 16, yy, rw - 32, 44, 12, MC_ACC, 255, 2); }
            else mc_rrect(c, rx + 16, yy, rw - 32, 44, 12, MC_DEEP, 210, 0);
            snprintf(t, sizeof t, "%08X  (%d-bit)", b->f_addr[k], b->f_size[k] * 8); mc_text(c, MF_ROW, rx + 32, yy + 12, t, MC_CODE, 255);
            snprintf(t, sizeof t, "now %u", b->f_val[k]); mc_text(c, MF_ROW, rx + 250, yy + 12, t, MC_TEXT, 255);
            snprintf(t, sizeof t, s2 ? (m->fres > 1 ? "A: keep all at %d" : "A: keep it at %d") : "keep at %d", m->fval); mc_text_r(c, MF_ROW, rx + rw - 32, yy + 12, t, s2 ? MC_WORK : MC_MUTED, 255);
        }
    }
    if (b->cht_note[0]) mc_text_fit(c, MF_ROW, 48, c->h - 78, W - 96, b->cht_note, MC_WORK, 255);
}



static void m2_page_picture_side(MC *c, const MenuState *m) {
    int W = c->w, H = c->h, n = NOF(tab_pic), x0 = 22, x1 = W - 22;
    int i = tab_pic[m->sel2 < n ? m->sel2 : 0];
    mc_text(c, MF_HEAD, x0, 18, "Picture", MC_TEXT, 255);
    mc_text_r(c, MF_SMALL, x1, 30, "L / R: other tabs", MC_DIM, 255);
    mc_text_fit(c, MF_SMALL, x0, 64, x1 - x0, m->pic_auto ? "Auto measured this picture - adjust from here" : "The whole picture stays in view", MC_DIM, 255);
    int top = 96, hints = 4 * 26 + 14, detail = 108, rh = (H - top - detail - hints) / n; if (rh > 46) rh = 46; if (rh < 26) rh = 26;
    for (int k = 0; k < n; k++) {
        int j = tab_pic[k], y = top + k * rh, sel = k == m->sel2; char vv[32];
        if (j >= MI_PBRIGHT && j <= MI_PHIGH) { int p = m->pic[j - MI_PBRIGHT]; if (j == MI_PGAMMA) snprintf(vv, sizeof vv, "%.2f", pow(2.0, p / 50.0)); else snprintf(vv, sizeof vv, "%+d", p); if (!p && j != MI_PGAMMA) snprintf(vv, sizeof vv, "0"); }
        else if (j == MI_FILTER || j == MI_PLIVE || j == MI_PSTR || j == MI_BARGLOW) m2_value(m, j, vv, sizeof vv); else snprintf(vv, sizeof vv, "%s", j == MI_PAUTO ? (m->pic_live ? "live" : "tune") : j == MI_PRESET ? "original" : m->pic_kept ? "saved" : "keep");
        if (sel) { mc_rrect(c, x0 - 8, y, x1 - x0 + 16, rh - 4, 10, MC_ACC, 70, 0); mc_rrect(c, x0 - 8, y, x1 - x0 + 16, rh - 4, 10, MC_ACC, 255, 2); }
        else if (j == MI_PAUTO) mc_rrect(c, x0 - 8, y, x1 - x0 + 16, rh - 4, 10, MC_WORK, 40, 0);
        int ty = y + (rh - 4 - mfonts[MF_ROW].line) / 2;
        mc_text(c, sel ? MF_ROWB : MF_ROW, x0 + 6, ty, m2_label(j), sel ? MC_TEXT : MC_MUTED, 255);
        mc_text_r(c, MF_ROW, x1 - 8, ty, vv, sel ? MC_CODE : MC_DIM, 255);
    }

    int dy = top + n * rh + 10; double f; int cen; char v[48]; m2_value(m, i, v, sizeof v);
    mc_rrect(c, x0 - 8, dy, x1 - x0 + 16, detail - 16, 12, MC_PANEL, 200, 0);
    mc_text_fit(c, MF_MED, x0 + 6, dy + 10, x1 - x0 - 100, m2_label(i), MC_TEXT, 255);
    if (m2_slider(m, i, &f, &cen)) { mc_text_r(c, MF_MED, x1 - 8, dy + 10, v, MC_TEXT, 255); mc_slider(c, x0 + 6, dy + 56, x1 - x0 - 12, f, cen); }
    else mc_text_fit(c, MF_ROW, x0 + 6, dy + 50, x1 - x0 - 12, i == MI_PAUTO ? (m->pic_live ? "Live is tuning the picture (Auto while playing)" : "A: measure the picture and tune it") : i == MI_PRESET ? "A: back to the game's own picture" :
                     i == MI_PKEEP ? (m->pic_kept ? "Saved for this game" : "A: keep for this game") : v, MC_WORK, 255);
    int hy = H - hints + 4;
    mc_hint(c, x0, hy, "^ v", MC_CODE, "Choose a setting"); hy += 26;
    mc_hint(c, x0, hy, "< >", MC_CODE, "Change it"); hy += 26;
    mc_hint(c, x0, hy, "Y", MC_WORK, "Hold: the game's own picture"); hy += 26;
    mc_hint(c, x0, hy, "B", MC_STOP, "Back to the game");
}

static void m2_pic_box(MC *c, int x, int y, int w, int h, const unsigned char *t, int tw, int th, const Uint32 *pic, int pw, int ph) {
    mc_rrect(c, x - 2, y - 2, w + 4, h + 4, 8, MC_LINE, 255, 0);
    for (int yy = 0; yy < h; yy++) for (int xx = 0; xx < w; xx++) {
        Uint32 rgb;
        if (t) { const unsigned char *q = t + 3 * ((size_t)(yy * th / h) * tw + xx * tw / w); rgb = (Uint32)q[0] << 16 | q[1] << 8 | q[2]; }
        else if (pic) { Uint32 q = pic[(size_t)(yy * ph / h) * pw + xx * pw / w]; rgb = (q & 255) << 16 | (q & 0xFF00) | (q >> 16 & 255); }
        else rgb = MC_DEEP;
        mc_put(c, x + xx, y + yy, rgb, 255);
    }
}
static void m2_confirm(MC *c, const MenuState *m, const M2Bg *b) {
    for (size_t k = 0; k < (size_t)c->w * c->h; k++) { Uint32 q = c->p[k]; c->p[k] = 0xFF000000u | (q >> 1 & 0x7F7F7F); }
    int W = 700, H = 380, x = (c->w - W) / 2, y = (c->h - H) / 2, s = m->slot < 0 || m->slot > 15 || m->slot == 13 ? 0 : m->slot;
    mc_rrect(c, x - 8, y - 8, W + 16, H + 16, 28, MC_ACC, 40, 0);
    mc_rrect(c, x, y, W, H, 22, MC_PANEL, 250, 0); mc_rrect(c, x, y, W, H, 22, MC_ACC, 255, 2);
    char t1[96], nm[24];
    if (s == 0) snprintf(nm, sizeof nm, "Undo load"); else if (s == 14) snprintf(nm, sizeof nm, "the Quick save"); else if (s >= 11) snprintf(nm, sizeof nm, "Auto %d", s - 10); else snprintf(nm, sizeof nm, "slot %d", s);
    if (m->confirm == 3) snprintf(t1, sizeof t1, "Undo your last save?"); else if (m->confirm == 1) snprintf(t1, sizeof t1, "Save over %s?", nm); else snprintf(t1, sizeof t1, "Load %s?", nm);
    mc_text(c, MF_HEAD, x + 32, y + 26, t1, MC_TEXT, 255);
    int pw = 280, ph = 158, py = y + 86;
    if (m->confirm == 3) {
        m2_pic_box(c, x + 32, py, pw, ph, b->thumb[15], b->tw[15], b->th[15], 0, 0, 0);
        mc_text_fit(c, MF_ROWB, x + 32, py + ph + 10, pw, b->slot_text[15], MC_TEXT, 255);
        mc_text_fit(c, MF_ROW, x + 340, py + 10, W - 372, "Your last save replaced this state.", MC_TEXT, 255);
        mc_text_fit(c, MF_ROW, x + 340, py + 38, W - 372, "It goes back into its slot; the save", MC_MUTED, 255);
        mc_text_fit(c, MF_ROW, x + 340, py + 62, W - 372, "you made is dropped. Play goes on.", MC_MUTED, 255);
    } else if (m->confirm == 1) {
        m2_pic_box(c, x + 32, py, pw, ph, 0, 0, 0, b->pic, b->bw, b->bh);
        mc_text(c, MF_ROWB, x + 32, py + ph + 10, "Now (this is saved)", MC_TEXT, 255);
        mc_text_r(c, MF_HEAD, x + W / 2 + 10, py + ph / 2 - 16, ">", MC_MUTED, 255);
        m2_pic_box(c, x + W - 32 - pw, py, pw, ph, b->thumb[s], b->tw[s], b->th[s], 0, 0, 0);
        mc_text_fit(c, MF_ROW, x + W - 32 - pw, py + ph + 10, pw, b->slot_text[s], MC_MUTED, 255);
        mc_text(c, MF_ROW, x + 32, y + H - 92, "The state in this slot is replaced for good.", MC_WORK, 255);
    } else {
        m2_pic_box(c, x + 32, py, pw, ph, b->thumb[s], b->tw[s], b->th[s], 0, 0, 0);
        mc_text_fit(c, MF_ROWB, x + 32, py + ph + 10, pw, b->slot_text[s], MC_TEXT, 255);
        mc_text_fit(c, MF_ROW, x + 340, py + 10, W - 372, "Play continues from this moment.", MC_TEXT, 255);
        mc_text_fit(c, MF_ROW, x + 340, py + 38, W - 372, "What you did since then is lost -", MC_MUTED, 255);
        mc_text_fit(c, MF_ROW, x + 340, py + 62, W - 372, "\"Undo load\" on the Saves tab brings it back.", MC_MUTED, 255);
    }
    int bx = x + 32, by = y + H - 56;
    bx = mc_hint(c, bx, by, "A", MC_GO, m->confirm == 3 ? "Yes, put it back" : m->confirm == 1 ? "Yes, save over it" : "Yes, load it");
    mc_hint(c, bx, by, "B", MC_STOP, "No, go back");
}



enum { QR_UNDO = 1, QR_RESTART, QR_QSAVE, QR_QLOAD, QR_MENU, QR_BACK, QR_AUTO1, QR_AUTO2, QR_REWIND, QR_DISC, QR_GUIDE, QR_N };
static int m2_quick_rows(const MenuState *m, int *r) {
    int n = 0;
    if (m->qundo) r[n++] = QR_UNDO;
    if (m->qrestart) r[n++] = QR_RESTART;
    r[n++] = QR_QSAVE;
    if (m->qhave) r[n++] = QR_QLOAD;
    if (m->qrw_n > 0) r[n++] = QR_REWIND;
    if (m->qauto[0] > 0) r[n++] = QR_AUTO1;
    if (m->qauto[1] > 0) r[n++] = QR_AUTO2;
    if (m->qdisc > 1) r[n++] = QR_DISC;
    if (guide_count() > 0) r[n++] = QR_GUIDE;
    r[n++] = QR_MENU; r[n++] = QR_BACK;
    return n;
}
static const char *m2_quick_label(const MenuState *m, int row) {
    switch (row) {
    case QR_UNDO: return m->qundo == 2 ? "Undo quick save (the one before it is back)" : "Undo: back to where you were";
    case QR_RESTART: return "Restart from where you jumped in";
    case QR_QSAVE: return m->qhave ? "Quick save (replaces the last one)" : "Quick save";
    case QR_QLOAD: return "Quick load";
    case QR_MENU: return "Open the menu (every save slot)";
    case QR_GUIDE: return "Read your guide";
    case QR_AUTO1: case QR_AUTO2: {
        static char t[2][64]; int k = row == QR_AUTO2; long ago = m->qauto[k];
        if (ago < 60) snprintf(t[k], sizeof t[k], "Load Auto %d (just now)", k + 1);
        else if (ago < 3600) snprintf(t[k], sizeof t[k], "Load Auto %d (%ld min ago)", k + 1, ago / 60);
        else snprintf(t[k], sizeof t[k], "Load Auto %d (%ld h %ld min ago)", k + 1, ago / 3600, ago / 60 % 60);
        return t[k];
    }
    case QR_REWIND: {
        static char t[80]; long a = m->qrw_ago[m->qrw_sel < 0 || m->qrw_sel >= m->qrw_n ? 0 : m->qrw_sel], mn = (a + 30) / 60;
        char when[32]; snprintf(when, sizeof when, "%s%ld min ago", mn < 1 ? "under " : "", mn < 1 ? 1L : mn);
        if (m->qrw_n > 1) snprintf(t, sizeof t, "Rewind   < %s >", when); else snprintf(t, sizeof t, "Rewind %s", when);
        return t;
    }
    case QR_DISC: { static char t[48]; snprintf(t, sizeof t, "Change disc (put in disc %d)", m->qdisc_cur ? 1 : 2); return t; }
    default: return "Back to the game";
    }
}


static int m2_quick_asks(int row) { return row == QR_QSAVE || row == QR_QLOAD || row == QR_AUTO1 || row == QR_AUTO2 || row == QR_REWIND || row == QR_DISC; }
static const char *m2_quick_question(const MenuState *m, const char **note) {
    switch (m->qask) {
    case QR_QSAVE: *note = m->qhave ? "It replaces the last Quick save. Undo puts that one back." : "Saves this moment."; return "Quick SAVE now?";
    case QR_QLOAD: *note = "The game jumps back to your Quick save. Undo brings you back here."; return "Quick LOAD now?";
    case QR_REWIND: {
        static char q[64]; long mn = (m->qrw_ago[m->qrw_sel] + 30) / 60;
        *note = "The game jumps back to that moment. Undo brings you back here.";
        if (mn < 1) snprintf(q, sizeof q, "Rewind under a minute?"); else snprintf(q, sizeof q, "Rewind %ld minute%s?", mn, mn == 1 ? "" : "s");
        return q;
    }
    case QR_DISC: { static char q[40]; snprintf(q, sizeof q, "Put in disc %d?", m->qdisc_cur ? 1 : 2);
        *note = "As on the console: the cover opens, the discs swap, the cover closes. For when the game asks for the other disc."; return q; }
    default: *note = "The game jumps back to that automatic save. Undo brings you back here."; return m->qask == QR_AUTO2 ? "Load Auto 2 now?" : "Load Auto 1 now?";
    }
}
static void m2_quick_panel(MC *c, const MenuState *m) {
    int r[QR_N], n = m2_quick_rows(m, r), rh = n > 8 ? 44 : n > 6 ? 50 : 58,     W = 640, H = 96 + n * rh + 70, x = (c->w - W) / 2, y = (c->h - H) / 2;
    if (m->qask) {
        const char *note = "", *q = m2_quick_question(m, &note);
        H = 250; y = (c->h - H) / 2;
        mc_rrect(c, x - 8, y - 8, W + 16, H + 16, 28, MC_ACC, 40, 0);
        mc_rrect(c, x, y, W, H, 22, MC_PANEL, 250, 0); mc_rrect(c, x, y, W, H, 22, MC_ACC, 255, 2);
        m2_inside(c, x, y, W, H);
        mc_text(c, MF_HEAD, x + 32, y + 30, q, MC_TEXT, 255);
        mc_text_fit(c, MF_ROW, x + 32, y + 104, W - 64, note, MC_MUTED, 255);
        int bx = x + 32, by = y + H - 56;
        bx = mc_hint(c, bx, by, "A", MC_GO, m->qask == QR_QSAVE ? "Yes, save" : m->qask == QR_REWIND ? "Yes, rewind" : m->qask == QR_DISC ? "Yes, change disc" : "Yes, load");
        mc_hint(c, bx, by, "B", MC_STOP, "No, go back");
        return;
    }
    m2_inside(c, x, y, W, H);
    mc_rrect(c, x - 8, y - 8, W + 16, H + 16, 28, MC_ACC, 40, 0);
    mc_rrect(c, x, y, W, H, 22, MC_PANEL, 250, 0); mc_rrect(c, x, y, W, H, 22, MC_ACC, 255, 2);
    mc_text(c, MF_HEAD, x + 32, y + 26, "Quick", MC_TEXT, 255);
    for (int i = 0; i < n; i++) {
        int ry = y + 84 + i * rh, sel = i == m->qsel;
        if (sel) { mc_rrect(c, x + 20, ry, W - 40, rh - 8, 14, MC_ACC, 230, 0); }
        m2_inside(c, x + 20, ry, W - 40, rh - 8);
        mc_text_fit(c, sel ? MF_ROWB : MF_ROW, x + 40, ry + 12, W - 80, m2_quick_label(m, r[i]), sel ? MC_TEXT : MC_MUTED, 255);
    }
    int bx = x + 32, by = y + H - 56;
    bx = mc_hint(c, bx, by, "A", MC_GO, "Choose");
    mc_hint(c, bx, by, "B", MC_STOP, "Back to the game");
}

static void menu2_draw(MC *c, const MenuState *m, const M2Bg *b) {
    if (m->quick) {
        if (b->bg) memcpy(c->p, b->bg, (size_t)c->w * c->h * 4); else for (size_t k = 0; k < (size_t)c->w * c->h; k++) c->p[k] = 0xFF2d1c1c;
        m2_quick_panel(c, m); return;
    }
    if (m->tab == TAB_PICTURE) {
        int x0 = b->bw - c->w;
        for (int y = 0; y < c->h; y++) for (int x = 0; x < c->w; x++) {
            Uint32 q = b->pic && x0 + x >= 0 && x0 + x < b->bw && y < b->bh ? b->pic[(size_t)y * b->bw + x0 + x] : 0xFF000000u;
            c->p[(size_t)y * c->w + x] = q;
        }
        mc_rrect(c, 8, 8, c->w - 16, c->h - 16, 20, MC_DEEP, 215, 0);
        mc_rrect(c, 8, 8, c->w - 16, c->h - 16, 20, MC_ACC, 110, 1);
        m2_page_picture_side(c, m);
        return;
    }
    if (b->bg) memcpy(c->p, b->bg, (size_t)c->w * c->h * 4); else for (size_t k = 0; k < (size_t)c->w * c->h; k++) c->p[k] = 0xFF2d1c1c;
    m2_header(c, m);
    const int *it; int n = m2_items(m, &it);
    if (m->tab == TAB_GAME) { m2_page_game(c, m, b); m2_footer(c, m, "Save / Load state: X / Y choose the slot"); }


    else if (m->tab == TAB_SOUND && m->more) { m2_page_rows(c, m, it, n, 1, "More sound settings (every surround / height control)"); m2_footer(c, m, "You hear every change at once"); }
    else if (m->tab == TAB_SOUND) { m2_page_rows(c, m, it, n, 1, 0); m2_footer(c, m, "You hear every change at once"); }
    else if (m->tab == TAB_SAVES) { m2_page_saves(c, m, b); m2_footer(c, m, m->slot_info); }
    else if (m->tab == TAB_CHEATS && m->find) { m2_page_find(c, m, b); m2_footer(c, m, "A on a result: keep them all in one cheat  -  Y: only that one"); }
    else if (m->tab == TAB_CHEATS) { m2_page_cheats(c, m, b); m2_footer(c, m, m->cht_n ? "Switched cheats are remembered for this game  -  Y: rename  -  X twice: delete one you added" : ""); }
    if (m->tab == TAB_CHEATS && m->fname) m2_name_chooser(c, m);
    else if (m->tab == TAB_CONTROLS) { m2_page_controls(c, m, b); m2_footer(c, m, m->ctl_wait ? "Press the controller button you want (Esc: cancel)" : "Changes work at once"); }
    else if (m->tab == TAB_MEMORIES) { if (m->view) { m2_page_view(c, m, b); return; } m2_page_memories(c, m, b); m2_footer(c, m, m->mem_n ? "Newest first" : ""); }
    else if (m->tab == TAB_GUIDE) { m2_page_guide(c, m); m2_footer(c, m, m->gd_read ? "Up / down: a line" : guide_count() ? "Your own copies, saved in Sentinel" : ""); }
    else if (m->tab == TAB_MUSIC) { m2_page_music(c, m, b); m2_footer(c, m, ""); }
    if (m->confirm) m2_confirm(c, m, b);
}





static int m2_ask(MenuState *m, int kind) { m->confirm = kind; m->confirm_at = SDL_GetTicks(); return 0; }
static int m2_save_or_ask(MenuState *m) {
    int s = m->slot < 1 || m->slot > 10 ? 1 : m->slot;
    if (m->slot_lock[s]) { snprintf(m->slot_info, sizeof m->slot_info, "Slot %d is locked - unlock it on the game card, or pick another slot", s); return 0; }
    if (!m->slot_full[s]) { m->st_save = s; return 1; }
    m->slot = s; return m2_ask(m, 1);
}
static int m2_load_or_ask(MenuState *m) {
    if (m->slot < 0 || m->slot > 14 || m->slot == 13 || !m->slot_full[m->slot]) { snprintf(m->slot_info, sizeof m->slot_info, "This slot is empty - nothing to load"); return 0; }
    return m2_ask(m, 2);
}
static int menu2_input(MenuState *m, int key) {
    if (m->quick) {
        int r[QR_N], qn = m2_quick_rows(m, r);
        int up = key == SDLK_UP || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_UP), dn = key == SDLK_DOWN || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_DOWN);
        if (m->qask) {
            if (key == SDLK_RETURN || key == SDLK_KP_ENTER || key == MENU_PAD(SDL_CONTROLLER_BUTTON_A)) { m->qact = m->qask; m->qask = 0; return 1; }
            if (key == SDLK_ESCAPE || key == SDLK_BACKSPACE || key == MENU_PAD(SDL_CONTROLLER_BUTTON_B)) m->qask = 0;
            return 0;
        }
        if (up) { m->qsel = (m->qsel + qn - 1) % qn; return 0; }
        if (dn) { m->qsel = (m->qsel + 1) % qn; return 0; }
        {
            int lt = key == SDLK_LEFT || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_LEFT), rt = key == SDLK_RIGHT || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_RIGHT);
            if ((lt || rt) && m->qsel >= 0 && m->qsel < qn && r[m->qsel] == QR_REWIND && m->qrw_n > 0) {
                m->qrw_sel += lt ? 1 : -1;
                if (m->qrw_sel < 0) m->qrw_sel = 0;
                if (m->qrw_sel >= m->qrw_n) m->qrw_sel = m->qrw_n - 1;
                return 0;
            }
        }
        if (key == SDLK_ESCAPE || key == SDLK_BACKSPACE || key == MENU_PAD(SDL_CONTROLLER_BUTTON_B)) { m->qact = QR_BACK; return 1; }
        if (key == SDLK_RETURN || key == SDLK_KP_ENTER || key == SDLK_SPACE || key == MENU_PAD(SDL_CONTROLLER_BUTTON_A)) {
            int a = r[m->qsel < 0 || m->qsel >= qn ? qn - 1 : m->qsel];
            if (a == QR_MENU) { m->quick = 0; m->qact = 0; m->tab = 0; m->sel2 = 0; return 0; }
            if (a == QR_GUIDE) { m->quick = 0; m->qact = 0; m->tab = TAB_GUIDE; m->sel2 = 0; m->gd_read = 0;
                                 if (guide_count() == 1) { m->gd_lines = guide_open(0); m->gd_top = guide_pos(0); if (m->gd_top >= m->gd_lines) m->gd_top = 0; m->gd_read = 1; } return 0; }
            if (m2_quick_asks(a)) { m->qask = a; return 0; }
            m->qact = a; return 1;
        }
        return 0;
    }
    const int *it; int n = m2_items(m, &it);
    if (m->confirm) {
        if (SDL_GetTicks() - m->confirm_at < 350) return 0;
        int yes = key == SDLK_RETURN || key == SDLK_KP_ENTER || key == SDLK_SPACE || key == SDLK_y || key == MENU_PAD(SDL_CONTROLLER_BUTTON_A);
        int no = key == SDLK_ESCAPE || key == SDLK_BACKSPACE || key == SDLK_n || key == MENU_PAD(SDL_CONTROLLER_BUTTON_B);
        if (no) { m->confirm = 0; return 0; }
        if (!yes) return 0;
        int k = m->confirm; m->confirm = 0;
        if (k == 1) { m->st_save = m->slot; return 1; }
        if (k == 3) { m->st_undo = 1; return 1; }
        m->st_load = m->slot + 1; return 1;
    }
    int tabd = 0;
    switch (key) {
    case SDLK_TAB: case SDLK_e: case SDLK_PAGEDOWN: case MENU_PAD(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER): tabd = 1; break;
    case SDLK_q: case SDLK_PAGEUP: case MENU_PAD(SDL_CONTROLLER_BUTTON_LEFTSHOULDER): tabd = -1; break;
    }
    if (tabd && m->view) return 0;
    if (tabd && m->tab == TAB_MUSIC && m->mu_view == 1 && mu_have() && !m->mu_pick && !m->kb && m->mu_bt + tabd >= 0 && m->mu_bt + tabd <= 3) {
        m->mu_bt += tabd; m->mu_li = 0; m->mu_song = -1; if (m->mu_col) m->mu_col = m->mu_bt >= 2 ? 2 : 1; return 0; }
    if (tabd && m->tab == TAB_MUSIC && (m->mu_pick || m->kb)) return 0;
    if (tabd) { if (m->tab == TAB_GUIDE && m->gd_read) guide_set_pos(m->sel2, m->gd_top);
                m->tab = (m->tab + tabd + TAB_N) % TAB_N; m->more = 0; m->find = 0; m->fdig = 0; m->sel2 = 0; m->gd_read = 0; m->slot_changed = 1; if (m->tab == TAB_MEMORIES) m->mem_req = 1; return 0; }
    if (m->ctl_wait) { if (key == SDLK_ESCAPE || key == SDLK_BACKSPACE) m->ctl_wait = 0; return 0; }
    if (m->tab == TAB_MEMORIES && m->view) {
        int lf = key == SDLK_LEFT || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_LEFT), rt = key == SDLK_RIGHT || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_RIGHT);
        if (lf && m->sel2 > 0) { m->sel2--; m->mem_req = 2; }
        else if (rt && m->sel2 + 1 < m->mem_n) { m->sel2++; m->mem_req = 2; }
        else if (key == SDLK_ESCAPE || key == SDLK_BACKSPACE || key == SDLK_RETURN || key == MENU_PAD(SDL_CONTROLLER_BUTTON_B) || key == MENU_PAD(SDL_CONTROLLER_BUTTON_A)) m->view = 0;
        return 0;
    }
    if (m->tab == TAB_CHEATS && m->fname && m->kb) {
        if (m2_kb_input(m, key) && m->kb_buf[0]) { m->fop = 6; m->farg = 7; m->fname = 0; }
        return 0;
    }
    if (m->tab == TAB_CHEATS && m->fname) {
        int up = key == SDLK_UP || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_UP), dn = key == SDLK_DOWN || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_DOWN);
        int lf = key == SDLK_LEFT || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_LEFT), rt = key == SDLK_RIGHT || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_RIGHT);
        int ok = key == SDLK_RETURN || key == SDLK_KP_ENTER || key == SDLK_SPACE || key == MENU_PAD(SDL_CONTROLLER_BUTTON_A);
        int lo = m->fname_keep ? 0 : 1;
        if (m->fname_sel < lo) m->fname_sel = lo;
        if (up && m->fname_sel > lo) m->fname_sel--;
        if (dn && m->fname_sel < 6) m->fname_sel++;
        if (m->fname_sel == 0 && (lf || rt || ok)) { m->fname_full = !m->fname_full; return 0; }
        if (ok && m->fname_sel == 6) { m->kb = 1; m->kb_sel = 10; m->kb_caps = 1; m->kb_buf[0] = 0; return 0; }
        if (ok) { m->fop = 6; m->farg = m->fname_sel; m->fname = 0; }
        if (key == SDLK_ESCAPE || key == SDLK_BACKSPACE || key == MENU_PAD(SDL_CONTROLLER_BUTTON_B)) { m->fop = 6; m->farg = 0; m->fname = 0; }
        return 0;
    }
    if (m->tab == TAB_MUSIC && m->kb && m->mu_view == 1) {
        m2_kb_input(m, key); snprintf(m->mu_q, sizeof m->mu_q, "%s", m->kb_buf); m->mu_song = -1; return 0; }
    if (key == SDLK_ESCAPE || key == SDLK_BACKSPACE || key == MENU_PAD(SDL_CONTROLLER_BUTTON_B)) {
        if (m->more) { m->more = 0; for (int k = 0; k < NOF(tab_sound); k++) if (tab_sound[k] == MI2_MORE) m->sel2 = k; return 0; }
        if (m->find) { if (m->fdig) { m->fdig = 0; return 0; } m->find = 0; m->sel2 = m->cht_n; return 0; }
        if (m->tab == TAB_GUIDE && m->gd_read) { guide_set_pos(m->sel2, m->gd_top); m->gd_read = 0; return 0; }
        if (m->tab == TAB_MUSIC && m->mu_open) { m->mu_open = 0; return 0; }
        if (m->tab == TAB_MUSIC && m->mu_adv) { m->mu_adv = 0; m->sel2 = MU_ADV; return 0; }
        if (m->tab == TAB_MUSIC && m->mu_view == 1 && m->mu_pick) { m->mu_pick = 0; return 0; }
        if (m->tab == TAB_MUSIC && m->mu_view == 1 && m->mu_col == 2 && mu_left(m, (int[256]){0}, (int[256]){0}, 256)) { m->mu_col = 1; return 0; }
        return 1;
    }
    if (key == SDLK_F1 || key == MENU_PAD(SDL_CONTROLLER_BUTTON_START)) return 1;
    int up = key == SDLK_UP || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_UP), dn = key == SDLK_DOWN || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_DOWN);
    int lf = key == SDLK_LEFT || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_LEFT), rt = key == SDLK_RIGHT || key == MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_RIGHT);
    int ok = key == SDLK_RETURN || key == SDLK_KP_ENTER || key == SDLK_SPACE || key == MENU_PAD(SDL_CONTROLLER_BUTTON_A);
    int xk = key == SDLK_x || key == MENU_PAD(SDL_CONTROLLER_BUTTON_X);
    if (m->tab == TAB_SAVES) {
        int k = m->sel2;
        if (lf) k = k > 0 ? k - 1 : 14; if (rt) k = k < 14 ? k + 1 : 0;
        if (up) k = k >= 10 ? k - 5 : k >= 5 ? k - 5 : k; if (dn) k = k + 5 <= 14 ? k + 5 : k;
        if (k != m->sel2) { m->sel2 = k; m->slot = m2_slot_order[k]; m->slot_changed = 1; return 0; }
        if (ok && m->slot == 15) { if (!m->slot_full[15]) { snprintf(m->slot_info, sizeof m->slot_info, "Nothing to undo - no save replaced a state yet"); return 0; } return m2_ask(m, 3); }
        if (ok) return m2_load_or_ask(m);
        if (xk && m->slot >= 1 && m->slot <= 10) return m2_save_or_ask(m);
        return 0;
    }
    if (m->tab == TAB_CHEATS && m->find) {
        if (m->fdig) {
            int p = (int)pow(10, 5 - m->fdig), d = m->fval / p % 10;
            if (up) m->fval += d == 9 ? -9 * p : p;
            if (dn) m->fval -= d == 0 ? -9 * p : p;
            if (lf && m->fdig > 1) m->fdig--;
            if (rt && m->fdig < 5) m->fdig++;
            if (ok) m->fdig = 0;
            return 0;
        }
        if (up && m->sel2 > 0) { m->sel2 = m->sel2 == 7 ? 6 : m->sel2 - 1; return 0; }
        if (dn && m->sel2 + 1 < n) { m->sel2++; return 0; }
        if (rt && m->sel2 >= 1 && m->sel2 <= 6 && m->fres) { m->sel2 = 7; return 0; }
        if (lf && m->sel2 >= 7) { m->sel2 = 1; return 0; }
        if ((key == SDLK_y || key == MENU_PAD(SDL_CONTROLLER_BUTTON_Y)) && m->sel2 >= 7) { m->fop = 7; m->farg = m->sel2 - 7; return 0; }
        if (!ok) return 0;
        if (m->sel2 == 0) { m->fdig = 5; return 0; }
        if (m->sel2 <= 5) { m->fop = 2; m->farg = m->sel2 - 1; return 0; }
        if (m->sel2 == 6) { m->fop = 1; return 0; }
        m->fop = 3; m->farg = m->sel2 - 7; return 0;
    }
    if (m->tab == TAB_CHEATS) {
        if (up && m->sel2 > 0) m->sel2--;
        if (dn && m->sel2 + 1 < n) m->sel2++;
        if (ok && m->sel2 == m->cht_n) { m->find = 1; m->sel2 = 0; m->fop = 4; return 0; }
        if (up || dn) m->cht_del = 0;
        if ((key == SDLK_y || key == MENU_PAD(SDL_CONTROLLER_BUTTON_Y)) && m->sel2 < m->cht_n) { m->cht_del = 0; m->cht_op = 6; m->cht_arg = m->sel2; return 0; }
        if (xk && m->sel2 < m->cht_n) {
            if (m->cht_del == m->sel2 + 1) { m->cht_op = 4; m->cht_arg = m->sel2; m->cht_del = 0; }
            else { m->cht_del = m->sel2 + 1; m->cht_op = 5; m->cht_arg = m->sel2; }
            return 0;
        }
        if (ok) { m->cht_del = 0; m->cht_op = m->sel2 == m->cht_n + 1 ? 3 : m->sel2 == m->cht_n + 2 ? 2 : 1; m->cht_arg = m->sel2; }
        return 0;
    }
    if (m->tab == TAB_CONTROLS) {
        int k = m->sel2;
        if (k == CTL_PLAYER) {
            if (up || dn) { m->ctl_pl = (m->ctl_pl + (dn ? 1 : 3)) & 3; m->ctl_op = CTLOP_PLAYER; return 0; }
            if (rt) m->sel2 = 1;
            return 0;
        }
        if (k >= 1 && k <= 12) {
            int c0 = (k - 1) % 4, r0 = (k - 1) / 4;
            if (lf) { m->sel2 = c0 ? k - 1 : CTL_PLAYER; return 0; }
            if (rt) { if (c0 < 3) m->sel2 = k + 1; return 0; }
            if (up) { if (r0) m->sel2 = k - 4; return 0; }
            if (dn) { m->sel2 = r0 < 2 ? k + 4 : (c0 < 2 ? CTL_STICK : CTL_DZ); return 0; }
            if (ok) { m->ctl_op = CTLOP_BIND; m->ctl_arg = k - 1; }
            return 0;
        }
        int c0 = (k - CTL_STICK) % 2, r0 = (k - CTL_STICK) / 2;
        if (up) { m->sel2 = r0 ? k - 2 : (c0 ? 11 : 9); return 0; }
        if (dn) { if (!r0 || (r0 == 1 && !c0)) m->sel2 = k + 2; return 0; }
        if (k == CTL_QUICK && (lf || rt || ok)) { m->ctl_op = CTLOP_QUICK; m->ctl_arg = lf ? -1 : 1; return 0; }
        if (k == CTL_DZ && (lf || rt)) { m->ctl_op = CTLOP_DZ; m->ctl_arg = lf ? -3 : 3; return 0; }
        if (lf) { m->sel2 = c0 ? k - 1 : CTL_PLAYER; return 0; }
        if (rt) { if (!c0) m->sel2 = k + 1; return 0; }
        if (ok) m->ctl_op = k == CTL_STICK ? CTLOP_STICK : k == CTL_SAME ? (m->ctl_pl ? CTLOP_SAME : 0) : k == CTL_STD ? CTLOP_STD : 0;
        return 0;
    }
    if (m->tab == TAB_GUIDE) {
        int bk = key == SDLK_ESCAPE || key == SDLK_BACKSPACE || key == MENU_PAD(SDL_CONTROLLER_BUTTON_B);
        if (m->gd_read) {
            int rows = 18, last = m->gd_lines - 1; if (last < 0) last = 0;
            if (up) m->gd_top--; if (dn) m->gd_top++; if (lf) m->gd_top -= rows; if (rt) m->gd_top += rows;
            if (m->gd_top > last) m->gd_top = last; if (m->gd_top < 0) m->gd_top = 0;
            if (bk || ok) { guide_set_pos(m->sel2, m->gd_top); m->gd_read = 0; }
            return 0;
        }
        if (up && m->sel2 > 0) m->sel2--; if (dn && m->sel2 + 1 < n) m->sel2++;
        if (ok && n) { m->gd_lines = guide_open(m->sel2); m->gd_top = guide_pos(m->sel2); if (m->gd_top >= m->gd_lines) m->gd_top = 0; m->gd_read = 1; }
        return 0;
    }
    if (m->tab == TAB_MUSIC) {
        if (!mu_have()) return 0;
        if (m->mu_view == 1) {
            const int *L; int src[256], hdr[256], nl = mu_left(m, src, hdr, 256), s = mu_shown(m), n = mu_items(m, &L);
            if (m->kb) { m2_kb_input(m, key); snprintf(m->mu_q, sizeof m->mu_q, "%s", m->kb_buf); m->mu_song = -1; return 0; }
            int xk = key == SDLK_x || key == MENU_PAD(SDL_CONTROLLER_BUTTON_X), yk = key == SDLK_y || key == MENU_PAD(SDL_CONTROLLER_BUTTON_Y);
            if (m->mu_pick) {
                int np = 0, pick = -1; for (int q = 1; q < musicplay_sources(); q++) if (musicplay_source_kind(q) == 1) { if (np == m->mu_pi) pick = q; np++; }
                if (up && m->mu_pi > 0) m->mu_pi--;
                if (dn && m->mu_pi + 1 < np) m->mu_pi++;
                if (ok) { if (pick > 0 && m->mu_song >= 0 && m->mu_song < n) musicplay_add(pick, L[m->mu_song]); m->mu_pick = 0; }
                return 0;
            }
            if (m->mu_col == 0) {
                if (m->sel2 != MU_BTAB) {
                    if (lf) { m->mu_view = 0; return 0; }
                    if (rt) { m->sel2 = MU_BTAB; return 0; }
                } else {
                    if (lf) { if (m->mu_bt > 0) { m->mu_bt--; m->mu_li = 0; m->mu_song = -1; } else m->sel2 = MU_TABS; return 0; }
                    if (rt && m->mu_bt < 3) { m->mu_bt++; m->mu_li = 0; m->mu_song = -1; return 0; }
                }
                if (dn || (ok && m->sel2 == MU_BTAB)) { int l = mu_left(m, src, hdr, 256); m->mu_col = l ? 1 : 2; if (!l) { m->mu_song = -1; m->mu_pb = 0; } }
                return 0;
            }
            if (m->mu_col == 1) {
                if (up) { if (m->mu_li > 0) { m->mu_li--; m->mu_song = -1; } else { m->mu_col = 0; m->sel2 = MU_BTAB; } return 0; }
                if (dn && m->mu_li + 1 < nl) { m->mu_li++; m->mu_song = -1; return 0; }
                if (rt || ok) { m->mu_col = 2; m->mu_song = ok && n ? 0 : -1; m->mu_pb = 0; }
                return 0;
            }
            if (up) { if (m->mu_song >= 0) m->mu_song--; else { m->mu_col = 0; m->sel2 = MU_BTAB; } return 0; }
            if (dn && m->mu_song + 1 < n) { m->mu_song++; return 0; }
            if (m->mu_song < 0 && m->mu_bt == 3) {
                if (ok) { m->kb = 1; m->kb_sel = 10; m->kb_caps = 0; snprintf(m->kb_buf, sizeof m->kb_buf, "%s", m->mu_q); }
                return 0;
            }
            if (m->mu_song < 0) {
                if (rt && m->mu_pb == 0) { m->mu_pb = 1; return 0; }
                if (lf) { if (m->mu_pb == 1) m->mu_pb = 0; else if (nl) m->mu_col = 1; return 0; }
                if (ok && n) { musicplay_set_shuffle(m->mu_pb == 1); musicplay_set_mine(1); musicplay_play_source(s, m->mu_pb == 1 ? rand() % n : 0); }
                return 0;
            }
            if (lf && nl) { m->mu_col = 1; return 0; }
            if (ok) { musicplay_set_mine(1); if (m->mu_bt == 3) musicplay_play_list(L, n, m->mu_song); else musicplay_play_source(s, m->mu_song); }
            if (xk && musicplay_play_next) { musicplay_set_mine(1); musicplay_play_next(L[m->mu_song]); }
            if (yk) { m->mu_pick = 1; m->mu_pi = 0; }
            return 0;
        }
        m->mu_col = 0;
        int p = mu_pos(m->sel2), last = m->mu_adv ? MU_AHEIGHT : MU_ADV;
        if (p >= 0) {
            if (lf && p > 0) { m->sel2 = mu_row[p - 1]; return 0; }
            if (rt && p < 4) { m->sel2 = mu_row[p + 1]; return 0; }
            if (up) { m->sel2 = last; return 0; }
        } else if (m->sel2 == MU_TABS) {
            if (rt || ok) { m->mu_view = 1; m->mu_song = -1; return 0; }
            if (dn) { m->sel2 = m->mu_adv ? MU_AMATCH : MU_MINE; return 0; }
            return 0;
        } else {
            static const int down[MU_N] = {[MU_MINE] = MU_VOL, [MU_VOL] = MU_REM, [MU_REM] = MU_ADV, [MU_ADV] = MU_PLAY, [MU_AMATCH] = MU_AHEIGHT, [MU_AHEIGHT] = MU_PLAY};
            static const int upto[MU_N] = {[MU_MINE] = MU_TABS, [MU_VOL] = MU_MINE, [MU_REM] = MU_VOL, [MU_ADV] = MU_REM, [MU_AMATCH] = MU_TABS, [MU_AHEIGHT] = MU_AMATCH};
            if (up) { m->sel2 = upto[m->sel2]; return 0; }
            if (dn) { m->sel2 = down[m->sel2]; return 0; }
            int d = rt ? 1 : lf ? -1 : 0;
            switch (m->sel2) {
            case MU_MINE: if (d) mu_mine(m, d > 0); else if (ok) mu_mine(m, !musicplay_mine()); return 0;
            case MU_VOL: if (d) { m->music += d * 10; m->music = m->music < 0 ? 0 : m->music > 150 ? 150 : m->music; m->snd_kept = 0; } return 0;
            case MU_REM: if (musicplay_set_remember && (d || ok)) musicplay_set_remember(d ? d > 0 : !musicplay_remember()); return 0;
            case MU_ADV: if (ok) { m->mu_adv = 1; m->sel2 = MU_AMATCH; } return 0;
            case MU_AMATCH: if (d) musicplay_set_strength(musicplay_strength() + d * 10); return 0;
            case MU_AHEIGHT: if (d) { m->musicup += d * 10; m->musicup = m->musicup < 0 ? 0 : m->musicup > 100 ? 100 : m->musicup; m->snd_kept = 0; } return 0;
            }
            return 0;
        }
        if (!ok) return 0;
        switch (m->sel2) {
        case MU_PLAY: if (musicplay_current() < 0) { musicplay_set_mine(1); musicplay_play_source(m->mu_src, 0); } else musicplay_pause(!musicplay_paused()); break;
        case MU_NEXT: musicplay_step(1); break;
        case MU_PREV: musicplay_step(-1); break;
        case MU_SHUF: musicplay_set_shuffle(!musicplay_shuffle()); break;
        case MU_REP: musicplay_set_repeat((musicplay_repeat() + 1) % 3); break;
        }
        return 0;
    }
    if (m->tab == TAB_MEMORIES) {
        int k = m->sel2;
        if (lf && k > 0) k--; if (rt && k + 1 < n) k++; if (up && k >= 5) k -= 5; if (dn && k + 5 < n) k += 5;
        m->sel2 = k;
        if (ok && n) { m->view = 1; m->mem_req = 2; }
        return 0;
    }
    if (m->tab == TAB_GAME) {




        static const int L_[] = {0, 0, 1, 6, 3, 4, 5, 9, 7, 8}, R_[] = {1, 2, 0, 4, 5, 6, 3, 8, 9, 7},
                         U_[] = {7, 8, 9, 0, 0, 1, 2, 3, 5, 6}, D_[] = {3, 5, 6, 7, 8, 8, 9, 0, 1, 2};
        _Static_assert(NOF(L_) == NOF(tab_game) && NOF(R_) == NOF(tab_game) && NOF(U_) == NOF(tab_game) && NOF(D_) == NOF(tab_game),
                       "Game tab: one move per tile in each table");
        int k = m->sel2, nk = k;




        if (lf) nk = L_[k]; if (rt) nk = R_[k]; if (up) nk = U_[k]; if (dn) nk = D_[k];
        if (nk != k) { m->sel2 = nk; m2_game_slot(m, it[nk]); return 0; }


        int yk = key == SDLK_y || key == MENU_PAD(SDL_CONTROLLER_BUTTON_Y);
        if ((xk || yk) && it[k] == MI_SSAVE) { int s0 = m->slot < 1 || m->slot > 10 ? 1 : m->slot; m->slot = (s0 - 1 + (yk ? 1 : 9)) % 10 + 1; m->slot_changed = 1; return 0; }
        if ((xk || yk) && it[k] == MI_SLOAD) { m->slot = (m->slot + (yk ? 1 : 12)) % 13; m->slot_changed = 1; return 0; }
    } else if (m->tab == TAB_PICTURE) {
        if (up || dn) { m->sel2 = (m->sel2 + (dn ? 1 : n - 1)) % n; return 0; }
    } else {
        int k = m->sel2;
        if (up) { m->sel2 = (k + n - 1) % n; return 0; }
        if (dn) { m->sel2 = (k + 1) % n; return 0; }
        if ((lf || rt) && it[k] == MI2_MORE) return 0;
        if (ok && it[k] == MI2_MORE) { m->more = 1; m->sel2 = 0; return 0; }
    }
    if (m->sel2 >= n) m->sel2 = n - 1;
    int item = it[m->sel2];
    if (item >= MI_N) return 0;
    m->sel = item;
    if (ok && item == MI_SSAVE) return m2_save_or_ask(m);
    if (ok && item == MI_SLOAD) return m2_load_or_ask(m);
    int k2 = ok ? SDLK_RETURN : lf ? SDLK_LEFT : rt ? SDLK_RIGHT : 0;
    if (!k2) return 0;
    if ((item == MI_KEEPSND || item == MI_PKEEP) && !ok) return 0;
    return menu_input(m, k2);
}
