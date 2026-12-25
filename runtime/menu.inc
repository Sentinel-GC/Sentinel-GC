








#include <math.h>
#include "menu_font.inc"

enum { MI_RESUME, MI_SSAVE, MI_SLOAD, MI_VOLUME, MI_MUSIC, MI_VOICE, MI_SFX, MI_CLEAR, MI_SURR, MI_PLACE, MI_ROOM, MI_ROOMDB, MI_MUSICUP, MI_SFXUP, MI_FILL, MI_FADE, MI_HEIGHTS, MI_CENTRE, MI_REARS, MI_NIGHT, MI_KEEPSND, MI_FPS, MI_FULLSCREEN, MI_FILTER, MI_HDTEX, MI_PAUTO, MI_PLIVE, MI_PSTR, MI_PBRIGHT, MI_PCONTRAST, MI_PGAMMA, MI_PSAT, MI_PWARM, MI_PSHADOWS, MI_PHIGH, MI_PRESET, MI_PKEEP, MI_BARGLOW, MI_SHOT, MI_MARK, MI_CLIP, MI_QUIT, MI_N };
static const char *mi_label[MI_N] = {"Resume", "Save state", "Load state", "Volume", "Music", "Voices", "Effects", "Clearer sound", "Surround", "Place sounds one by one", "Room echo around you", "Echo level", "Music height", "Effects height", "Surround fill", "Fade", "Heights level", "Centre level", "Rears level", "Night mode",
                                     "Keep sound settings for this game", "Frame-rate counter", "Fullscreen", "Picture filter", "HD textures",
                                     "Picture: Auto (tune it for me)", "Auto while playing", "Auto strength", "Brightness", "Contrast", "Gamma", "Saturation", "Warmth", "Shadows", "Highlights",
                                     "Picture: back to the game's own", "Keep picture settings for this game", "Glow in the black bars",
                                     "Take a screenshot", "Mark this moment for the developer", "Save the last minute as a clip", "Quit the game"};

#define MENU_FILTER_N 5
static const char *mi_filter[MENU_FILTER_N] = {"Off", "CRT TV", "Scanlines", "Smooth edges", "Sharpen"};
typedef struct {
    int sel, volume, fps, fullscreen, filter;
    int hq, surround, snd_kept, heights, centre, rears, night;
    int music, voice, sfx;
    int place;
    int room, roomdb;
    int musicup, sfxup, fill, fade;

    int hd, hd_avail;

    char hd_label[32];
    int confirm; Uint32 confirm_at;

    unsigned char slot_full[16], slot_lock[16];
    int view, mem_n, mem_req;
    int ctl_pl, ctl_wait, ctl_op, ctl_arg;
    int cht_del;
    int cht_n, cht_op, cht_arg;
    int fname, fname_sel, fname_code;
    int fname_keep, fname_full, fname_val;
    int kb, kb_sel, kb_caps; char kb_buf[44];
    int find, fval, fdig, fop, farg, fres;
    int tab, more, sel2;
    int mu_col, mu_src, mu_open, mu_song;
    int mu_view, mu_adv;
    char mu_q[44];
    int mu_bt, mu_li, mu_pb, mu_pick, mu_pi;
    int gd_read, gd_top, gd_lines;
    int pic_live, pic_str;
    int bar_glow;
    int pic[7], pic_auto, pic_kept;
    int shot, mark, clip, quit;
    int quick, qsel, qact;
    int qundo, qrestart, qhave;
    int qask;
    long qauto[2];
    int qdisc, qdisc_cur;
    long qrw_ago[5]; int qrw_idx[5], qrw_n, qrw_sel;
    char title[96], info[96];


    int slot, st_save, st_load, slot_changed, st_undo;
    char slot_info[96];
    SDL_Surface *thumb;
} MenuState;

static void menu_text(SDL_Surface *s, int x, int y, const char *t, Uint32 rgb, int scale) {
    Uint8 cr = rgb >> 16, cg = rgb >> 8, cb = rgb;
    for (; *t; t++) {
        int c = (unsigned char)*t; if (c < 32 || c > 126) c = '?';
        const unsigned char *g = menu_font + (c - 32) * 18 * 8;
        for (int gy = 0; gy < 18 * scale; gy++)
            for (int gx = 0; gx < 16 * scale; gx++) {
                int px = x + gx, py = y + gy;
                if (px < 0 || py < 0 || px >= s->w || py >= s->h) continue;
                unsigned char b = g[(gy / scale) * 8 + (gx / scale) / 2];
                int a = ((gx / scale) & 1 ? b & 15 : b >> 4) * 17;
                if (!a) continue;
                Uint32 *p = (Uint32 *)((Uint8 *)s->pixels + py * s->pitch) + px;
                Uint8 r = (*p >> 16) & 255, gg = (*p >> 8) & 255, bb = *p & 255;
                r = (Uint8)((cr * a + r * (255 - a)) / 255); gg = (Uint8)((cg * a + gg * (255 - a)) / 255); bb = (Uint8)((cb * a + bb * (255 - a)) / 255);
                *p = 0xFF000000u | (Uint32)r << 16 | (Uint32)gg << 8 | bb;
            }
        x += menu_font_w[c - 32] * scale;
    }
}
static int menu_text_w(const char *t) { int w = 0; for (; *t; t++) { int c = (unsigned char)*t; w += menu_font_w[(c < 32 || c > 126 ? '?' : c) - 32]; } return w; }
static void menu_fill(SDL_Surface *s, int x, int y, int w, int h, Uint32 rgb) {
    SDL_Rect r = {x, y, w, h}; SDL_FillRect(s, &r, 0xFF000000u | rgb);
}


static void mi_value(const MenuState *m, int i, char *v, size_t vn) {
    v[0] = 0;
        if (i == MI_SSAVE) snprintf(v, vn, "< Slot %d >", m->slot < 1 ? 1 : m->slot);
        if (i == MI_SLOAD) { if (m->slot) snprintf(v, vn, "< Slot %d >", m->slot); else snprintf(v, vn, "< Undo last load >"); }
        if (i == MI_VOLUME) snprintf(v, vn, "< %d %% >", m->volume);
        if (i == MI_MUSICUP || i == MI_SFXUP) { int p = i == MI_MUSICUP ? m->musicup : m->sfxup;
            if (m->surround != 12) snprintf(v, vn, "< %d %% > (7.1.4)", p);
            else if (p) snprintf(v, vn, "< %d %% >", p); else snprintf(v, vn, "< ear level >"); }
        if (i == MI_PLACE) snprintf(v, vn, m->surround ? "< %s >" : "< %s > (surround)", m->place ? "on" : "off");
        if (i == MI_ROOM) { if (m->room) snprintf(v, vn, m->surround ? "< %d %% >" : "< %d %% > (surround)", m->room);
                            else snprintf(v, vn, m->surround ? "< off >" : "< off > (surround)"); }
        if (i == MI_ROOMDB) snprintf(v, vn, "< %+d dB >", m->roomdb);
        if (i == MI_FILL) { if (m->fill) snprintf(v, vn, "< %d %% >", m->fill); else snprintf(v, vn, "< off >"); }
        if (i == MI_FADE) { if (m->fade < 0) snprintf(v, vn, "< Front %d >", -m->fade); else if (m->fade > 0) snprintf(v, vn, "< Rear %d >", m->fade);
                            else snprintf(v, vn, "< centre >"); }
        if (i == MI_MUSIC || i == MI_VOICE || i == MI_SFX) { int p = i == MI_MUSIC ? m->music : i == MI_VOICE ? m->voice : m->sfx;
            if (p) snprintf(v, vn, "< %d %% >", p); else snprintf(v, vn, "< off >"); }
        if (i == MI_CLEAR) snprintf(v, vn, "< %s >", m->hq ? "on" : "off");
        if (i == MI_SURR) snprintf(v, vn, "< %s >", m->surround == 12 ? "7.1.4 height" : m->surround == 8 ? "7.1" : m->surround == 6 ? "5.1" : "off (stereo)");
        if (i == MI_HEIGHTS) { if (m->heights <= -40) snprintf(v, vn, "< off >"); else snprintf(v, vn, "< %+d dB >", m->heights); }
        if (i == MI_CENTRE) snprintf(v, vn, "< %+d dB >", m->centre);
        if (i == MI_REARS) snprintf(v, vn, "< %+d dB >", m->rears);
        if (i == MI_NIGHT) snprintf(v, vn, "< %s >", m->night == 2 ? "strong" : m->night == 1 ? "light" : "off");
        if (i == MI_KEEPSND && m->snd_kept) snprintf(v, vn, "saved");
        if (i == MI_FPS) snprintf(v, vn, "< %s >", m->fps ? "on" : "off");
        if (i == MI_FULLSCREEN) snprintf(v, vn, "< %s >", m->fullscreen ? "on" : "off");
        if (i >= MI_PBRIGHT && i <= MI_PHIGH) { int p = m->pic[i - MI_PBRIGHT];
            if (i == MI_PGAMMA) snprintf(v, vn, "< %.2f >", pow(2.0, p / 50.0));
            else if (p) snprintf(v, vn, "< %+d >", p); else snprintf(v, vn, "< 0 >"); }
        if (i == MI_PAUTO && m->pic_auto) snprintf(v, vn, "done");
        if (i == MI_PAUTO && m->pic_live) snprintf(v, vn, "live is on");
        if (i == MI_PLIVE) snprintf(v, vn, "< %s >", m->pic_live ? "on" : "off");
        if (i == MI_BARGLOW) snprintf(v, vn, "< %s >", m->bar_glow ? "on" : "off");
        if (i == MI_PSTR) snprintf(v, vn, "< %d %% >", m->pic_str);
        if (i == MI_PKEEP && m->pic_kept) snprintf(v, vn, "saved");
        if (i == MI_FILTER) snprintf(v, vn, "< %s >", mi_filter[(m->filter % MENU_FILTER_N + MENU_FILTER_N) % MENU_FILTER_N]);
        if (i == MI_HDTEX) {
            if (m->hd_avail & ~1) snprintf(v, vn, "< %s >", m->hd_label[0] ? m->hd_label : "Original");
            else snprintf(v, vn, "%s", !strncmp(m->hd_label, "needs", 5) ? m->hd_label : "none for this game");
        }
}

static void menu_draw(SDL_Surface *s, const MenuState *m) {
    menu_fill(s, 0, 0, s->w, s->h, 0x1c1938);
    menu_fill(s, 0, 0, s->w, 3, 0x6a5fd8);
    menu_text(s, 24, 16, "Paused", 0xf1efff, 1);
    menu_text(s, 24, 38, m->title, 0xa9a4dc, 1);
    int y = 72, lw = s->w > 600 ? 470 : s->w;

    int vis = (s->h - 72 - 64) / 26; if (vis < 4) vis = 4; if (vis > MI_N) vis = MI_N;
    int first = m->sel - vis / 2; if (first > MI_N - vis) first = MI_N - vis; if (first < 0) first = 0;
    if (first > 0) menu_text(s, lw - 28 - menu_text_w("more ^"), 52, "more ^", 0x7d78b5, 1);
    if (first + vis < MI_N) menu_text(s, lw - 28 - menu_text_w("more v"), 72 + vis * 26 - 4, "more v", 0x7d78b5, 1);
    for (int i = first; i < first + vis; i++, y += 26) {
        int on = i == m->sel;
        if (on) menu_fill(s, 12, y - 4, lw - 24, 24, 0x322d63);
        if (on) menu_fill(s, 12, y - 4, 3, 24, 0xffb347);
        menu_text(s, 28, y, mi_label[i], on ? 0xffffff : 0xd8d4f6, 1);
        char v[32]; mi_value(m, i, v, sizeof v);
        if (*v) menu_text(s, lw - 28 - menu_text_w(v), y, v, on ? 0xffb347 : 0xa9a4dc, 1);
    }
    if (lw < s->w && (m->sel == MI_SSAVE || m->sel == MI_SLOAD)) {
        int px = lw + 10, pw = s->w - px - 20, ph = pw * 3 / 4;
        menu_fill(s, px - 2, 70, pw + 4, ph + 4, 0x322d63);
        if (m->thumb) { SDL_Rect d = {px, 72, pw, ph}; SDL_BlitScaled(m->thumb, 0, s, &d); }
        else menu_text(s, px + pw / 2 - menu_text_w("empty") / 2, 72 + ph / 2 - 8, "empty", 0x7d78b5, 1);
        menu_text(s, px, 84 + ph, m->slot_info, 0xd8d4f6, 1);
        menu_text(s, px, 108 + ph, m->sel == MI_SSAVE ? "Enter: save here" : "Enter: load this", 0x7d78b5, 1);
        menu_text(s, px, 130 + ph, "(memory card saves untouched)", 0x7d78b5, 1);
    }
    menu_text(s, 24, s->h - 50, m->info, 0x7d78b5, 1);
    menu_text(s, 24, s->h - 28, "Arrows / d-pad: choose    Enter / A: OK    Esc / B: back", 0x7d78b5, 1);
}


#define MENU_PAD(b) (0x10000 + (b))
static int menu_input(MenuState *m, int key) {
    int dir = 0;
    switch (key) {
    case SDLK_UP: case MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_UP): m->sel = (m->sel + MI_N - 1) % MI_N;
        if (m->sel == MI_SSAVE && (m->slot < 1 || m->slot > 10)) { m->slot = 1; m->slot_changed = 1; } return 0;
    case SDLK_DOWN: case MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_DOWN): m->sel = (m->sel + 1) % MI_N;
        if (m->sel == MI_SSAVE && (m->slot < 1 || m->slot > 10)) { m->slot = 1; m->slot_changed = 1; } return 0;
    case SDLK_LEFT: case MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_LEFT): dir = -1; break;
    case SDLK_RIGHT: case MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_RIGHT): dir = 1; break;
    case SDLK_ESCAPE: case SDLK_F1: case MENU_PAD(SDL_CONTROLLER_BUTTON_B): case MENU_PAD(SDL_CONTROLLER_BUTTON_START): return 1;
    case SDLK_RETURN: case SDLK_KP_ENTER: case SDLK_SPACE: case MENU_PAD(SDL_CONTROLLER_BUTTON_A): dir = 2; break;
    default: return 0;
    }
    switch (m->sel) {
    case MI_RESUME: return dir == 2;
    case MI_SSAVE:
        if (dir == 2) { m->st_save = m->slot < 1 || m->slot > 10 ? 1 : m->slot; return 1; }
        m->slot = ((m->slot < 1 || m->slot > 10 ? 1 : m->slot) - 1 + dir + 10) % 10 + 1; m->slot_changed = 1; return 0;
    case MI_SLOAD:
        if (dir == 2) { m->st_load = m->slot + 1; return 1; }
        m->slot = (m->slot + dir + 13) % 13; m->slot_changed = 1; return 0;
    case MI_VOLUME: if (dir != 2) { m->volume += dir * 10; m->volume = m->volume < 0 ? 0 : m->volume > 100 ? 100 : m->volume; } return 0;
    case MI_MUSIC: case MI_VOICE: case MI_SFX: if (dir != 2) {
        int *p = m->sel == MI_MUSIC ? &m->music : m->sel == MI_VOICE ? &m->voice : &m->sfx;
        *p += dir * 10; *p = *p < 0 ? 0 : *p > 150 ? 150 : *p; m->snd_kept = 0; } return 0;
    case MI_MUSICUP: case MI_SFXUP: if (dir != 2) {
        int *p = m->sel == MI_MUSICUP ? &m->musicup : &m->sfxup;
        *p += dir * 10; *p = *p < 0 ? 0 : *p > 100 ? 100 : *p; m->snd_kept = 0; } return 0;
    case MI_PLACE: m->place = !m->place; m->snd_kept = 0; return 0;
    case MI_ROOM: if (dir != 2) { m->room += dir * 10; m->room = m->room < 0 ? 0 : m->room > 100 ? 100 : m->room; m->snd_kept = 0; } return 0;
    case MI_ROOMDB: if (dir != 2) { m->roomdb += dir; m->roomdb = m->roomdb < -6 ? -6 : m->roomdb > 6 ? 6 : m->roomdb; m->snd_kept = 0; } return 0;
    case MI_FILL: if (dir != 2) { m->fill += dir * 10; m->fill = m->fill < 0 ? 0 : m->fill > 100 ? 100 : m->fill; m->snd_kept = 0; } return 0;
    case MI_FADE: if (dir != 2) { m->fade += dir; m->fade = m->fade < -10 ? -10 : m->fade > 10 ? 10 : m->fade; m->snd_kept = 0; } return 0;
    case MI_CLEAR: m->hq = !m->hq; m->snd_kept = 0; return 0;
    case MI_SURR: m->surround = dir == -1 ? (m->surround == 0 ? 12 : m->surround == 12 ? 8 : m->surround == 8 ? 6 : 0)
                             : (m->surround == 0 ? 6 : m->surround == 6 ? 8 : m->surround == 8 ? 12 : 0);
                  m->snd_kept = 0; return 0;
    case MI_HEIGHTS: if (dir == -1) m->heights = m->heights <= -12 ? -40 : m->heights - 1;
                     else if (dir == 1) m->heights = m->heights <= -40 ? -12 : m->heights >= 12 ? 12 : m->heights + 1;
                     m->snd_kept = 0; return 0;
    case MI_CENTRE: if (dir == -1 && m->centre > -12) m->centre--; if (dir == 1 && m->centre < 12) m->centre++; m->snd_kept = 0; return 0;
    case MI_REARS: if (dir == -1 && m->rears > -12) m->rears--; if (dir == 1 && m->rears < 12) m->rears++; m->snd_kept = 0; return 0;
    case MI_NIGHT: m->night = (m->night + (dir == -1 ? 2 : 1)) % 3; m->snd_kept = 0; return 0;
    case MI_KEEPSND: if (dir == 2) m->snd_kept = 1; return 0;
    case MI_FPS: m->fps = !m->fps; return 0;
    case MI_FULLSCREEN: m->fullscreen = !m->fullscreen; return 0;
    case MI_PAUTO: if (dir == 2 && !m->pic_live) { m->pic_auto = 1; m->pic_kept = 0; } return 0;

    case MI_PLIVE: m->pic_live = !m->pic_live; m->pic_kept = 0;
        if (m->pic_live && m->pic_auto) { memset(m->pic, 0, sizeof m->pic); m->pic_auto = 0; }

        return 0;
    case MI_PSTR: if (dir != 2) { m->pic_str += dir * 10; m->pic_str = m->pic_str < 0 ? 0 : m->pic_str > 100 ? 100 : m->pic_str; m->pic_kept = 0; } return 0;
    case MI_PBRIGHT: case MI_PCONTRAST: case MI_PGAMMA: case MI_PSAT: case MI_PWARM: case MI_PSHADOWS: case MI_PHIGH: if (dir != 2) {
        int *p = &m->pic[m->sel - MI_PBRIGHT]; *p += dir * 5; *p = *p < -50 ? -50 : *p > 50 ? 50 : *p; m->pic_kept = 0; m->pic_auto = 0; } return 0;
    case MI_PRESET: if (dir == 2) { memset(m->pic, 0, sizeof m->pic); m->pic_kept = 0; m->pic_auto = 0; } return 0;
    case MI_PKEEP: if (dir == 2) m->pic_kept = 1; return 0;
    case MI_FILTER: m->filter = (m->filter + (dir == -1 ? MENU_FILTER_N - 1 : 1)) % MENU_FILTER_N; return 0;
    case MI_BARGLOW: m->bar_glow = !m->bar_glow; m->pic_kept = 0; return 0;
    case MI_HDTEX: {
        static const int order[5] = {1, 2, 3, 4, 0};
        if (!(m->hd_avail & ~1)) return 0;
        int i = 0; while (i < 5 && order[i] != m->hd) i++;
        for (int s = 1; s <= 5; s++) { int k = order[((i + (dir == -1 ? -s : s)) % 5 + 5) % 5]; if (m->hd_avail >> k & 1) { m->hd = k; break; } }
        return 0; }
    case MI_SHOT: if (dir == 2) { m->shot = 1; return 1; } return 0;
    case MI_MARK: if (dir == 2) { m->mark = 1; return 1; } return 0;
    case MI_CLIP: if (dir == 2) { m->clip = 1; return 1; } return 0;
    case MI_QUIT: if (dir == 2) { m->quit = 1; return 1; } return 0;
    }
    return 0;
}
