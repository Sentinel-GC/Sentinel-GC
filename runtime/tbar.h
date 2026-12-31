







#pragma once
enum { TB_H = 30, TB_REVEAL = 8  , TB_EDGE = 6, TB_BTN_W = 46, TB_HIDE_MS = 1200, TB_MSG_MS = 3000 };
enum { TBH_NONE, TBH_DRAG, TBH_MIN, TBH_MAX, TBH_CLOSE, TBH_L, TBH_R, TBH_B, TBH_BL, TBH_BR, TBH_TL, TBH_TR };
typedef struct { int shown; unsigned hide_at; } TbarState;


static inline void tbar_mouse(TbarState *t, int x, int y, int w, int in_win, unsigned now) {
    (void)x; (void)w;
    if (in_win && y < TB_REVEAL) { t->shown = 1; t->hide_at = 0; return; }
    if (t->shown && in_win && y < TB_H) { t->hide_at = 0; return; }
    if (t->shown && !t->hide_at) t->hide_at = now + TB_HIDE_MS;
}



static inline int tbar_left_top(TbarState *t, int x, int y, int w, unsigned now) {
    if (y >= TB_REVEAL || y < -200 || x < 0 || x >= w) return 0;
    t->shown = 1; if (!t->hide_at || t->hide_at < now + TB_MSG_MS) t->hide_at = now + TB_MSG_MS;
    return 1;
}
static inline void tbar_message(TbarState *t, unsigned now) { t->shown = 1; if (!t->hide_at || t->hide_at < now + TB_MSG_MS) t->hide_at = now + TB_MSG_MS; }
static inline int tbar_tick(TbarState *t, unsigned now) {
    if (t->shown && t->hide_at && (int)(now - t->hide_at) >= 0) { t->shown = 0; t->hide_at = 0; }
    return t->shown;
}

static inline int tbar_hit(const TbarState *t, int x, int y, int w, int h, int full) {
    if (full) return TBH_NONE;
    if (t->shown && y >= 0 && y < TB_H) {
        if (x >= w - TB_BTN_W) return TBH_CLOSE;
        if (x >= w - 2 * TB_BTN_W) return TBH_MAX;
        if (x >= w - 3 * TB_BTN_W) return TBH_MIN;
        if (x < TB_EDGE) return TBH_TL;
        return TBH_DRAG;
    }
    int l = x < TB_EDGE, r = x >= w - TB_EDGE, b = y >= h - TB_EDGE;
    if (b && l) return TBH_BL;
    if (b && r) return TBH_BR;
    if (l) return TBH_L;
    if (r) return TBH_R;
    if (b) return TBH_B;
    return TBH_NONE;
}






typedef struct { int x, y, w, h; } TbRect;
static inline TbRect tbar_max_toggle(int *maxed, TbRect *saved, TbRect r, TbRect area) {
    if (*maxed && r.x == area.x && r.y == area.y && r.w == area.w && r.h == area.h && saved->w > 0 && saved->h > 0) { *maxed = 0; return *saved; }
    *saved = r; *maxed = 1; return area;
}
