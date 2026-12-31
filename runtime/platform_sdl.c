












#if defined(_WIN32) || defined(USE_SDL)
#define SDL_MAIN_HANDLED
#include <SDL2/SDL.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <time.h>
#include <math.h>
#include <stdatomic.h>
#include "gl_api.h"
#include "pad.h"
#ifndef GAME_TITLE
extern const char g_game_title[];

#define GAME_TITLE g_game_title
#endif

void render_use_gpu(void);
extern void (*render_gl_present)(unsigned fbo, int w, int h);
void stats_print(void);

static SDL_Window *win;
static SDL_GLContext glctx, glctx2;
static SDL_Window *win2;
static SDL_Joystick *rawjoy;
static int input_logged;
static int fullscreen;
#include "tbar.h"
static TbarState tbs; static int tb_on = -1, tb_hover = TBH_NONE; static float tb_scale = 1;



static int tb_maxed; static TbRect tb_saved;
static void tb_max_click(void) {
    if (!win) return;
    if (SDL_GetWindowFlags(win) & SDL_WINDOW_MAXIMIZED) { SDL_RestoreWindow(win); tb_maxed = 0; fprintf(stderr, "[window] restored (Windows' maximise)\n"); return; }
    TbRect r; SDL_GetWindowPosition(win, &r.x, &r.y); SDL_GetWindowSize(win, &r.w, &r.h);
    int di = SDL_GetWindowDisplayIndex(win); SDL_Rect u;
    if (di < 0 || SDL_GetDisplayUsableBounds(di, &u) != 0) { SDL_MaximizeWindow(win); fprintf(stderr, "[window] maximise left to Windows (screen area unknown: %s)\n", SDL_GetError()); return; }
    TbRect area = {u.x, u.y, u.w, u.h}, n = tbar_max_toggle(&tb_maxed, &tb_saved, r, area);
    SDL_SetWindowSize(win, n.w, n.h); SDL_SetWindowPosition(win, n.x, n.y);
    fprintf(stderr, "[window] %s with the title strip: %dx%d at %d,%d\n", tb_maxed ? "maximised" : "back to its size", n.w, n.h, n.x, n.y);
}


#include "controls.inc"

#include "menu.inc"
#include "menu2.inc"
#define STB_IMAGE_STATIC
#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_JPEG
#define STBI_ONLY_BMP
#define STBI_ONLY_PNG
#define STBI_NO_LINEAR
#define STBI_NO_HDR
#include "third_party/stb_image.h"
#include <dirent.h>
#include <sys/stat.h>
#include "vk_probe.inc"
#include "postfx.inc"
#include "barglow.h"
static int menu_active;
static BarGlow bgs; static Uint32 pl_live_last;
static PostFX pfx; static int pf_mode = -1, pf_drawn; static float pf_str = 1.0f;

static int pa_val[PA_N], pa_loaded; static float pf_adjv[8]; static volatile int pa_auto_req, pa_auto_done;
static void pa_load(void) {
    if (pa_loaded) return;
    pa_loaded = 1; int any = 0;
    for (int i = 0; i < PA_N; i++) { const char *e = getenv(pa_env[i]); int v = e && *e ? atoi(e) : 0;
        pa_val[i] = v < -50 ? -50 : v > 50 ? 50 : v; any |= pa_val[i] != 0; }
    pf_adj_set(pa_val, pf_adjv);
    if (any) fprintf(stderr, "[picture] adjustments: brightness %+d, contrast %+d, gamma %+d, saturation %+d, warmth %+d, shadows %+d, highlights %+d\n",
                     pa_val[0], pa_val[1], pa_val[2], pa_val[3], pa_val[4], pa_val[5], pa_val[6]);
}
static int pf_effective(void) { return pf_mode > 0 ? pf_mode : pf_adj_neutral(pf_adjv) ? 0 : PF_ADJ; }


static PicLive pa_live; static int pa_live_on = -1, pa_str = 100;
static void pa_live_load(void) {
    if (pa_live_on >= 0) return;
    const char *e = getenv("PIC_AUTO"); pa_live_on = e && !strcmp(e, "live");
    pa_str = pa_strength_parse(getenv("PIC_AUTO_STRENGTH"));
    if (pa_live_on || pa_str != 100) fprintf(stderr, "[picture] Auto while playing: %s, strength %d %%\n", pa_live_on ? "on" : "off", pa_str);
}
static void pa_apply(void) { int v[PA_N]; pl_combine(pa_live_on > 0 ? &pa_live : NULL, pa_val, v); pf_adj_set(v, pf_adjv); }

int pa_clip_numbers(float out[8]) { pa_load(); memcpy(out, pf_adjv, sizeof pf_adjv); return !pf_adj_neutral(out); }
static void pa_live_feed(const unsigned char *px, int w, int h) {
    if (pl_sample(&pa_live, px, w, h, pa_str)) pa_apply();
    { static int dbg = -1; if (dbg < 0) dbg = getenv("PIC_AUTO_DEBUG") != NULL;
      if (dbg) { int mx = 0, lit = 0; long sum = 0; for (int i = 0; i < w * h * 4; i++) if ((i & 3) != 3) { if (px[i] > mx) mx = px[i]; sum += px[i]; if (px[i] > 20) lit++; }
                 fprintf(stderr, "[picture] live thumbnail: mean %.1f, %d of %d channel values lit\n", sum / (3.0 * w * h), lit, 3 * w * h);
                 fprintf(stderr, "[picture] live sample %d (skipped %d): brightest %d, now %+.1f %+.1f %+.1f\n", pa_live.samples, pa_live.skipped,
                         mx, pa_live.cur[0], pa_live.cur[1], pa_live.cur[2]); } }
    { static int logged; if (!logged && pa_live.samples >= 4) { logged = 1; int v[PA_N]; pl_combine(&pa_live, pa_val, v);
        fprintf(stderr, "[picture] Auto while playing: brightness %+d, contrast %+d, gamma %+d, shadows %+d, highlights %+d (after %d samples)\n",
                v[0], v[1], v[2], v[5], v[6], pa_live.samples); } }
}

static int bg_active(void) { bg_load(); return bg_on > 0 && !menu_active; }
static void bg_thumb(const unsigned char *p) {
    Uint32 now = SDL_GetTicks();
    if (pa_live_on > 0 && !menu_active && now - pl_live_last >= 450) { pl_live_last = now; pa_live_feed(p, PL_W, PL_H); }
    if (bg_active()) bg_feed(&bgs, p, PL_W, PL_H, now, bg_bands > 0);
}


static GLuint pl_fbo, pl_rb, pl_pbo; static GLsync pl_sync; static Uint32 pl_next;
static void gl_live_tick(GLuint src, int x, int y, int w, int h) {
    if (pl_sync) {
        GLenum r = glClientWaitSync(pl_sync, 0, 0);
        if (r != GL_ALREADY_SIGNALED && r != GL_CONDITION_SATISFIED) return;
        glDeleteSync(pl_sync); pl_sync = 0;
        glBindBuffer(GL_PIXEL_PACK_BUFFER, pl_pbo);
        const unsigned char *p = glMapBufferRange(GL_PIXEL_PACK_BUFFER, 0, PL_W * PL_H * 4, GL_MAP_READ_BIT);
        if (p) { bg_thumb(p); glUnmapBuffer(GL_PIXEL_PACK_BUFFER); }
        glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);
        return;
    }
    Uint32 now = SDL_GetTicks(); if ((Sint32)(now - pl_next) < 0 || w <= 0 || h <= 0) return;
    pl_next = now + (bg_active() ? 50 : 500);
    if (!pl_fbo) {
        glGenRenderbuffers(1, &pl_rb); glBindRenderbuffer(GL_RENDERBUFFER, pl_rb); glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA8, PL_W, PL_H);
        glGenFramebuffers(1, &pl_fbo); glBindFramebuffer(GL_DRAW_FRAMEBUFFER, pl_fbo);
        glFramebufferRenderbuffer(GL_DRAW_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_RENDERBUFFER, pl_rb);
        glGenBuffers(1, &pl_pbo); glBindBuffer(GL_PIXEL_PACK_BUFFER, pl_pbo); glBufferData(GL_PIXEL_PACK_BUFFER, PL_W * PL_H * 4, NULL, GL_STREAM_READ);
        glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);
    }
    glBindFramebuffer(GL_READ_FRAMEBUFFER, src); glBindFramebuffer(GL_DRAW_FRAMEBUFFER, pl_fbo);
    glBlitFramebuffer(x, y, x + w, y + h, 0, 0, PL_W, PL_H, GL_COLOR_BUFFER_BIT, GL_LINEAR);
    { static int dbg = -1; if (dbg < 0) dbg = getenv("PIC_AUTO_DEBUG") != NULL; GLenum er = dbg ? glGetError() : 0;
      if (er) fprintf(stderr, "[picture] live: the shrink failed (GL error 0x%x, picture %dx%d at %d,%d)\n", er, w, h, x, y); }
    glBindFramebuffer(GL_READ_FRAMEBUFFER, pl_fbo);
    glBindBuffer(GL_PIXEL_PACK_BUFFER, pl_pbo); glPixelStorei(GL_PACK_ALIGNMENT, 4);
    glReadPixels(0, 0, PL_W, PL_H, GL_RGBA, GL_UNSIGNED_BYTE, 0);
    glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);
    pl_sync = glFenceSync(GL_SYNC_GPU_COMMANDS_COMPLETE, 0);
    { static int dbg = -1; if (dbg < 0) dbg = getenv("PIC_AUTO_DEBUG") != NULL;
      if (dbg) { unsigned char *f = malloc((size_t)w * h * 4); glBindFramebuffer(GL_READ_FRAMEBUFFER, src);
        if (f) { glReadPixels(x, y, w, h, GL_RGBA, GL_UNSIGNED_BYTE, f); long sm = 0; for (long i = 0; i < (long)w * h * 4; i++) if ((i & 3) != 3) sm += f[i];
                 fprintf(stderr, "[picture] live check: the whole picture %dx%d has mean %.1f\n", w, h, sm / (3.0 * w * h)); free(f); } } }
    glBindFramebuffer(GL_READ_FRAMEBUFFER, src); glBindFramebuffer(GL_DRAW_FRAMEBUFFER, 0);
}

static void pa_auto_from(const unsigned char *px, int w, int h) {
    unsigned hist[256]; pf_hist(px, w, h, w * 4, hist);
    pa_live_load(); pf_auto(hist, pa_val); pa_scale(pa_val, pa_str); pa_apply();
    fprintf(stderr, "[picture] Auto: brightness %+d, contrast %+d, gamma %+d, shadows %+d, highlights %+d (from a %dx%d picture)\n",
            pa_val[0], pa_val[1], pa_val[2], pa_val[5], pa_val[6], w, h);
}
static volatile int fps_show = -1, shot_req, shot_done, fps_now;

static volatile int thumb_req, thumb_ready; static unsigned char thumb_rgb[3 * 200 * 150]; static int thumb_w, thumb_h;
extern int g_state_slot; extern volatile int g_state_msg_seq; extern char g_state_last_msg[];
void state_save_slot(int n); void state_load_slot(int n); void state_slot_step(int d);

int hdtex_enabled(void); int hdtex_has_layers(void); int hdtex_mode(void); int hdtex_mode_set(int m); int hdtex_mode_cycle(void);
int hdtex_mode_toggle(void); int hdtex_mode_available(int m); const char *hdtex_mode_name(int m);
static char hd_label[64]; static volatile Uint32 hd_label_until;
static char hd_title[96]; static volatile int hd_title_seq;
static void hd_note(int got, int want) {
    if (!hdtex_has_layers()) snprintf(hd_label, sizeof hd_label, "No HD textures for this game");
    else if (got < 0) snprintf(hd_label, sizeof hd_label, "HD textures: no %s for this game", hdtex_mode_name(want));
    else snprintf(hd_label, sizeof hd_label, "HD textures: %s", hdtex_mode_name(got));
    snprintf(hd_title, sizeof hd_title, "%s", hd_label); hd_title_seq++;
    hd_label_until = SDL_GetTicks() + 2500; if (!hd_label_until) hd_label_until = 1;
    fprintf(stderr, "[hdtex] key: %s\n", hd_label);
}
void state_load_newest_auto(void); long state_slot_mtime(int n); int state_newest_slot(int lo, int hi); extern volatile int g_state_saving;
const char *state_slot_path(int n, const char *ext, char *buf, int bn);







static SDL_GameController *pads[PAD_PORTS];
#define pad (pads[0])
static SDL_GameController *cur_gc;
static int gc_btn(int b) { return SDL_GameControllerGetButton(cur_gc, (SDL_GameControllerButton)b); }
static int gc_axis(int a) { return SDL_GameControllerGetAxis(cur_gc, (SDL_GameControllerAxis)a); }
static void keyboard_into(PadLive *p) {
    const Uint8 *k = SDL_GetKeyboardState(0);
#define KEY(a) (k[keymap[a]] != 0)
    if (KEY(ACT_A)) p->buttons |= PADB_A;
    if (KEY(ACT_B)) p->buttons |= PADB_B;
    if (KEY(ACT_X)) p->buttons |= PADB_X;
    if (KEY(ACT_Y)) p->buttons |= PADB_Y;
    if (KEY(ACT_Z)) p->buttons |= PADB_Z;
    if (KEY(ACT_START)) p->buttons |= PADB_START;
    if (KEY(ACT_DU)) p->buttons |= PADB_DU;
    if (KEY(ACT_DD)) p->buttons |= PADB_DD;
    if (KEY(ACT_DL)) p->buttons |= PADB_DL;
    if (KEY(ACT_DR)) p->buttons |= PADB_DR;
    if (KEY(ACT_L)) { p->l = 255; p->buttons |= PADB_L; }
    if (KEY(ACT_R)) { p->r = 255; p->buttons |= PADB_R; }
    if (KEY(ACT_SU)) p->sy = 255; if (KEY(ACT_SD)) p->sy = 0;
    if (KEY(ACT_SL)) p->sx = 0;   if (KEY(ACT_SR)) p->sx = 255;
    if (KEY(ACT_CU)) p->cy = 255; if (KEY(ACT_CD)) p->cy = 0;
    if (KEY(ACT_CL)) p->cx = 0;   if (KEY(ACT_CR)) p->cx = 255;
#undef KEY
}
static void rawjoy_into(PadLive *p) {


    int nb = SDL_JoystickNumButtons(rawjoy), na = SDL_JoystickNumAxes(rawjoy);
#define JB(i) (i < nb && SDL_JoystickGetButton(rawjoy, i))
    if (JB(0)) p->buttons |= PADB_A;
    if (JB(2)) p->buttons |= PADB_B;
    if (JB(1)) p->buttons |= PADB_X;
    if (JB(3)) p->buttons |= PADB_Y;
    if (JB(5)) p->buttons |= PADB_Z;
    if (JB(4)) { p->l = 255; p->buttons |= PADB_L; }
    if (JB(7) || JB(9)) p->buttons |= PADB_START;
    Uint8 hat = SDL_JoystickNumHats(rawjoy) ? SDL_JoystickGetHat(rawjoy, 0) : 0;
    if (hat & SDL_HAT_UP) p->buttons |= PADB_DU;
    if (hat & SDL_HAT_DOWN) p->buttons |= PADB_DD;
    if (hat & SDL_HAT_LEFT) p->buttons |= PADB_DL;
    if (hat & SDL_HAT_RIGHT) p->buttons |= PADB_DR;
    const int dz = deadzone;
    int lx = na > 0 ? SDL_JoystickGetAxis(rawjoy, 0) : 0, ly = na > 1 ? SDL_JoystickGetAxis(rawjoy, 1) : 0;
    int rx = na > 4 ? SDL_JoystickGetAxis(rawjoy, 3) : na > 2 ? SDL_JoystickGetAxis(rawjoy, 2) : 0;
    int ry = na > 4 ? SDL_JoystickGetAxis(rawjoy, 4) : na > 3 ? SDL_JoystickGetAxis(rawjoy, 3) : 0;
    if (abs(lx) > dz || abs(ly) > dz) { p->sx = axis8(lx); p->sy = axis8(-1 - ly); }
    if (abs(rx) > dz || abs(ry) > dz) { p->cx = axis8(rx); p->cy = axis8(-1 - ry); }
    if (JB(6)) { p->r = 255; p->buttons |= PADB_R; }
#undef JB
}




static int menu_active;
#include "quickpad.h"
static QpState qps = {PADB_START, 0, 0, 0};
static int qp_undo;
static void qp_filter(PadLive *p) {
    extern unsigned g_vi_fields;
    { const char *e = getenv("QUICK_PANEL"); qps.key = e && atoi(e) == 0 && *e == '0' ? 0 : g_qp_key; }
    p->buttons = (uint16_t)qp_step(&qps, p->buttons, menu_active, g_vi_fields);

}
static void update_pad(void) {
    for (int pl = 0; pl < PAD_PORTS; pl++) {
        PadLive p = {0};
        p.sx = p.sy = p.cx = p.cy = 128;
        if (keyboard_player == pl) keyboard_into(&p);
        if (pads[pl]) { cur_gc = pads[pl]; pad_from_controller_p(pl, &p, gc_btn, gc_axis); }
        if (pl == 0 && !pads[0] && rawjoy) rawjoy_into(&p);
        if (pl == 0 && (pad || rawjoy) && !input_logged && (p.buttons || p.sx != 128 || p.sy != 128)) {
            input_logged = 1;
            fprintf(stderr, "[input] first controller input received (buttons %04x stick %d,%d)\n", p.buttons, p.sx, p.sy);
        }
        p.active = pl == 0 || pads[pl] || keyboard_player == pl;
        if (pl == 0) qp_filter(&p);
        g_pad_lives[pl] = p;
    }
}


static char player_guid[PAD_PORTS][40];
static void players_load(void) {
    const char *p = getenv("PLAYERS_FILE"); FILE *f = p && *p ? fopen(p, "r") : 0;
    if (!f) return;
    char line[256];
    while (fgets(line, sizeof line, f)) {
        int n; char g[40];
        if (sscanf(line, " %d = %39s", &n, g) == 2 && n >= 1 && n <= PAD_PORTS) snprintf(player_guid[n - 1], sizeof player_guid[0], "%s", g);
    }
    fclose(f);
}
static void players_save(void) {
    const char *p = getenv("PLAYERS_FILE"); FILE *f = p && *p ? fopen(p, "w") : 0;
    if (!f) return;
    fprintf(f, "# which controller plays as which player (Sentinel, v1.60) - player = controller id  name\n");
    for (int i = 0; i < PAD_PORTS; i++) if (player_guid[i][0])
        fprintf(f, "%d = %s %s\n", i + 1, player_guid[i], pads[i] && SDL_GameControllerName(pads[i]) ? SDL_GameControllerName(pads[i]) : "");
    fclose(f);
}
static void title_note(const char *msg);
static int pad_slot_of(SDL_JoystickID id) {
    for (int i = 0; i < PAD_PORTS; i++) if (pads[i] && SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(pads[i])) == id) return i;
    return -1;
}







#define GC_WAIT_N 8
static SDL_GameController *gc_wait[GC_WAIT_N];
static int gc_rest[GC_WAIT_N][6], gc_rest_ok[GC_WAIT_N];
static int seat_controller(SDL_GameController *gc, const char *guid) {
    int taken[PAD_PORTS];
    for (int s = 0; s < PAD_PORTS; s++) taken[s] = pads[s] != 0;
    int slot = seat_pick(taken, player_guid, guid);
    if (slot < 0) { fprintf(stderr, "[input]   (all four players taken)\n"); return -1; }
    pads[slot] = gc; pad_org_ok[slot] = 0; pad_tpeak_reset(slot);
    pad_is_gc[slot] = name_is_gamecube(SDL_GameControllerName(gc));
    snprintf(player_guid[slot], sizeof player_guid[0], "%s", guid);
    fprintf(stderr, "[input] controller: %s -> player %d%s\n", SDL_GameControllerName(gc), slot + 1, pad_is_gc[slot] ? " (GameCube layout)" : "");
    char t[160]; snprintf(t, sizeof t, "CONTROLLER %d CONNECTED (%s)", slot + 1, SDL_GameControllerName(gc) ? SDL_GameControllerName(gc) : "controller");
    title_note(t);
    if (slot == 0 && rawjoy) { SDL_JoystickClose(rawjoy); rawjoy = 0; }
    return slot;
}
static int gc_waiting(SDL_JoystickID id) {
    for (int i = 0; i < GC_WAIT_N; i++) if (gc_wait[i] && SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(gc_wait[i])) == id) return 1;
    return 0;
}
static void gc_wait_poll(void) {
    static const SDL_GameControllerButton any[] = {SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_X,
                                                   SDL_CONTROLLER_BUTTON_Y, SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER};
    for (int i = 0; i < GC_WAIT_N; i++) {
        if (!gc_wait[i]) continue;
        if (!SDL_GameControllerGetAttached(gc_wait[i])) { SDL_GameControllerClose(gc_wait[i]); gc_wait[i] = 0; gc_rest_ok[i] = 0; continue; }
        int on = 0;
        for (unsigned b = 0; b < sizeof any / sizeof *any; b++) on |= SDL_GameControllerGetButton(gc_wait[i], any[b]);


        static const SDL_GameControllerAxis ax[4] = {SDL_CONTROLLER_AXIS_LEFTX, SDL_CONTROLLER_AXIS_LEFTY,
                                                     SDL_CONTROLLER_AXIS_RIGHTX, SDL_CONTROLLER_AXIS_RIGHTY};
        for (int k = 0; k < 4; k++) {
            int v = SDL_GameControllerGetAxis(gc_wait[i], ax[k]);
            if (!gc_rest_ok[i]) gc_rest[i][k] = v;
            else if (abs(v - gc_rest[i][k]) > 12000) on = 1;
        }
        if (!gc_rest_ok[i]) {
            gc_rest[i][4] = SDL_GameControllerGetAxis(gc_wait[i], SDL_CONTROLLER_AXIS_TRIGGERLEFT);
            gc_rest[i][5] = SDL_GameControllerGetAxis(gc_wait[i], SDL_CONTROLLER_AXIS_TRIGGERRIGHT);
        }
        gc_rest_ok[i] = 1;
        if (!on) continue;
        char guid[40];
        SDL_JoystickGetGUIDString(SDL_JoystickGetGUID(SDL_GameControllerGetJoystick(gc_wait[i])), guid, sizeof guid);
        int seat = seat_controller(gc_wait[i], guid);
        if (seat >= 0) { pad_origin_set(seat, gc_rest[i]); gc_wait[i] = 0; gc_rest_ok[i] = 0; players_save(); }
    }
}




static void open_controller(void) {
    static int loaded; if (!loaded) { loaded = 1; players_load(); }
    int n = SDL_NumJoysticks(), changed = 0;
    fprintf(stderr, "[input] %d joystick device(s)\n", n);
    for (int i = 0; i < n; i++) {
        char guid[40];
        SDL_JoystickGetGUIDString(SDL_JoystickGetDeviceGUID(i), guid, sizeof guid);
        fprintf(stderr, "[input]   #%d %s  guid %s  gamepad mapping: %s\n", i, SDL_JoystickNameForIndex(i) ? SDL_JoystickNameForIndex(i) : "?",
                guid, SDL_IsGameController(i) ? "yes" : "NO");
        SDL_JoystickID jid = SDL_JoystickGetDeviceInstanceID(i);
        if (!SDL_IsGameController(i) || pad_slot_of(jid) >= 0 || gc_waiting(jid)) continue;
        SDL_GameController *gc = SDL_GameControllerOpen(i);
        if (!gc) continue;
        if (name_is_gamecube(SDL_GameControllerName(gc))) {
            int w = 0; while (w < GC_WAIT_N && gc_wait[w]) w++;
            if (w < GC_WAIT_N) { gc_wait[w] = gc; fprintf(stderr, "[input]   GameCube controller port: joins on its first button press or stick move\n"); continue; }
        }
        if (seat_controller(gc, guid) >= 0) changed = 1; else SDL_GameControllerClose(gc);
    }
    if (changed) players_save();
    if (!pad && !rawjoy && n > 0 && !SDL_IsGameController(0) && (rawjoy = SDL_JoystickOpen(0)))
        fprintf(stderr, "[input] no gamepad mapping: using %s with a generic layout (%d axes, %d buttons, %d hats)\n",
                SDL_JoystickName(rawjoy), SDL_JoystickNumAxes(rawjoy), SDL_JoystickNumButtons(rawjoy), SDL_JoystickNumHats(rawjoy));
    if (!n) fprintf(stderr, "[input] no controller found (keyboard only); plug it in any time, it is picked up live\n");
}
static void close_detached(void) {
    for (int i = 0; i < PAD_PORTS; i++)
        if (pads[i] && !SDL_GameControllerGetAttached(pads[i])) {
            fprintf(stderr, "[input] player %d's controller unplugged\n", i + 1);
            char t[96]; snprintf(t, sizeof t, "CONTROLLER %d DISCONNECTED", i + 1); title_note(t);
            SDL_GameControllerClose(pads[i]); pads[i] = 0; pad_is_gc[i] = 0;
        }
    if (rawjoy && !SDL_JoystickGetAttached(rawjoy)) { SDL_JoystickClose(rawjoy); rawjoy = 0; }
}

static void players_line(char *o, size_t n) {
    size_t k = 0; o[0] = 0;
    for (int i = 0; i < PAD_PORTS && k < n; i++) {
        const char *nm = pads[i] ? SDL_GameControllerName(pads[i]) : 0;
        if (!nm && keyboard_player != i && !(i == 0 && rawjoy)) continue;
        k += (size_t)snprintf(o + k, n - k, "%sP%d %s%s", k ? "  " : "", i + 1, nm ? nm : i == 0 && rawjoy ? "joystick" : "keyboard",
                              nm && keyboard_player == i ? "+kb" : "");
    }
}






static Uint32 title_reset_at;
static void title_note(const char *msg) {
    char t[220]; snprintf(t, sizeof t, "%s  -  %s", GAME_TITLE, msg);
    if (win) SDL_SetWindowTitle(win, t);
    title_reset_at = SDL_GetTicks() + 3000; if (!title_reset_at) title_reset_at = 1;
}
static HotKeys hotkeys, hotkeys_snd, hotkeys_lrz;
static volatile int hold_pct;
static void do_mark(int sound) {
    int shot_mark_kind(int), shots_enabled(void);
    int n = shot_mark_kind(sound);
    char t[200];
    static const char *const what[5] = {"looks wrong", "sounds wrong", "fix this texture", "slowdown", "something happened"};
    snprintf(t, sizeof t, "%s  -  MARK %d SAVED (%s)%s", GAME_TITLE, n, what[sound >= 0 && sound < 5 ? sound : 0],
             sound == 2 ? " - the textures on screen saved for the developer" : shots_enabled() ? " - picture + sound saved" : "");
    SDL_SetWindowTitle(win, t);
    title_reset_at = SDL_GetTicks() + 3000; if (!title_reset_at) title_reset_at = 1;
}

static void do_clip(void) {
    int clip_request(void);
    int s = clip_request();
    char t[200];
    if (s) snprintf(t, sizeof t, "%s  -  CLIP: the last %d s will be saved when you close the game", GAME_TITLE, s);
    else snprintf(t, sizeof t, "%s  -  no clip: this session is not being recorded", GAME_TITLE);
    SDL_SetWindowTitle(win, t);
    title_reset_at = SDL_GetTicks() + 3000; if (!title_reset_at) title_reset_at = 1;
}
static void menu_run(void);
enum { MENU_W = 720, MENU_H = 660 };


enum { MENU2_W = 1280, MENU2_MAXH = 1100, MENU2_SIDE = 440 };
static int menu_mode, menu_ow = MENU_W, menu_oh = MENU_H;


static volatile int menu_bg_req; static unsigned char *menu_pic; static int menu_pic_w, menu_pic_h, menu_pic_d[4], menu_win_w, menu_win_h;
static void menu_bg_take(const unsigned char *px, int w, int h, const int d[4], int ww, int wh) {
    free(menu_pic); menu_pic = px && w > 0 && h > 0 ? malloc((size_t)w * h * 4) : 0;
    if (menu_pic) memcpy(menu_pic, px, (size_t)w * h * 4);
    menu_pic_w = w; menu_pic_h = h; memcpy(menu_pic_d, d, sizeof menu_pic_d); menu_win_w = ww; menu_win_h = wh; menu_bg_req = 0;
    if (menu_pic) {

        unsigned long long sum = 0; size_t n = (size_t)w * h, step = n / 4096 + 1, k = 0;
        for (size_t i = 0; i < n; i += step, k++) sum += (unsigned)menu_pic[i * 4] + menu_pic[i * 4 + 1] + menu_pic[i * 4 + 2];
        fprintf(stderr, "[menu] background picture %dx%d, mean brightness %.1f\n", w, h, k ? sum / (3.0 * k) : 0.0);
        const char *dp = getenv("MENU_BG_DUMP");
        FILE *f = dp && *dp ? fopen(dp, "wb") : 0;
        if (f) { fprintf(f, "P6\n%d %d\n255\n", w, h);
                 for (int y = h - 1; y >= 0; y--) for (int x = 0; x < w; x++) fwrite(menu_pic + ((size_t)y * w + x) * 4, 1, 3, f);
                 fclose(f); }
    }
}
static void menu_in_picture(const SDL_Surface *canvas);
static int key_is_mapped(SDL_Scancode sc) {
    for (int i = 0; i < ACT_N; i++) if (keymap[i] == sc) return 1;
    return 0;
}






static SDL_AudioDeviceID audio_dev;
static int audio_reopen;
int spatial_start(int game_rate); void spatial_stop(void); void spatial_pause(int on); int spatial_running(void);
static void platform_quit(void) {
    static int quitting;
    if (quitting++) exit(0);
    stats_print();
    if (audio_dev) { SDL_PauseAudioDevice(audio_dev, 1); SDL_CloseAudioDevice(audio_dev); audio_dev = 0; }
    spatial_stop();
    if (glctx) { glFinish(); SDL_GL_MakeCurrent(win, NULL); }
    if (glctx2) { SDL_GL_DeleteContext(glctx2); glctx2 = NULL; }
    if (glctx) { SDL_GL_DeleteContext(glctx); glctx = NULL; }
    if (win2) { SDL_DestroyWindow(win2); win2 = NULL; }
    if (win) { SDL_DestroyWindow(win); win = NULL; }
    fprintf(stderr, "[sdl] closed: graphics driver released in order\n"); fflush(stderr);
    SDL_Quit();
    exit(0);
}
int platform_jump_preroll(long fields);
static int menu_active;



extern volatile int gpu_pause_req, gpu_pause_ok;
static int menu_pending; static Uint32 menu_pending_t;
static int menu_quick;
static void menu_request(void) {
    if (menu_pending) return;
    gpu_pause_ok = 0; gpu_pause_req = 1; menu_pending = 1; menu_pending_t = SDL_GetTicks();
}
static void menu_request_quick(void) { if (menu_pending) return; menu_quick = 1; menu_request(); }
void platform_poll(void) {
    if (!win || menu_active) return;
    {
        extern unsigned long long g_poll_other_thread; static _Atomic(unsigned long long) owner;
        unsigned long long me = (unsigned long long)SDL_ThreadID(), z = 0;
        if (!atomic_compare_exchange_strong(&owner, &z, me) && z != me) { g_poll_other_thread++; return; }
    }
    if (menu_pending && (gpu_pause_ok || SDL_TICKS_PASSED(SDL_GetTicks(), menu_pending_t + 250))) {
        menu_pending = 0; gpu_pause_req = 0; menu_run(); return;
    }
    {

        extern volatile long g_jump_preroll_req; extern volatile int g_jump_preroll_res;
        long d = g_jump_preroll_req;
        if (d > 0) { g_jump_preroll_req = 0; g_jump_preroll_res = platform_jump_preroll(d) ? 1 : -1; return; }
    }
    {
        static int f = -2; extern unsigned int g_vi_fields;
        if (f == -2) { const char *t = getenv("MENU_TEST_OPEN"); double ms; f = t && sscanf(t, "%d:%lf", &f, &ms) == 2 ? f : -1; }
        if (f >= 0 && g_vi_fields >= (unsigned)f) { f = -1; menu_request(); }
    }
    {
        static int sf[2] = {-2, -2}; extern unsigned int g_vi_fields;
        if (sf[0] == -2) { const char *t = getenv("SHOT_TEST_AT"); sf[0] = sf[1] = -1;
                           if (t && *t) { sf[0] = atoi(t); const char *c = strchr(t, ','); if (c) sf[1] = atoi(c + 1); } }
        for (int k = 0; k < 2; k++) if (sf[k] >= 0 && g_vi_fields >= (unsigned)sf[k] && !shot_req) { sf[k] = -1; shot_req = 1; break; }
    }
    if (title_reset_at && SDL_TICKS_PASSED(SDL_GetTicks(), title_reset_at)) { title_reset_at = 0; SDL_SetWindowTitle(win, GAME_TITLE); }
    if (shot_done) {
        char t[200]; snprintf(t, sizeof t, "%s  -  %s", GAME_TITLE, shot_done == 1 ? "SCREENSHOT SAVED" : "screenshot failed");
        shot_done = 0; SDL_SetWindowTitle(win, t); title_reset_at = SDL_GetTicks() + 3000; if (!title_reset_at) title_reset_at = 1;
    }
    { void shots_poll(void); shots_poll(); }
    {   static int hseen = 0;
        if (hd_title_seq != hseen) { hseen = hd_title_seq; char t[400]; snprintf(t, sizeof t, "%s  -  %s", GAME_TITLE, hd_title);
            SDL_SetWindowTitle(win, t); title_reset_at = SDL_GetTicks() + 3000; if (!title_reset_at) title_reset_at = 1; } }
    {   static int seen = 0;
        if (g_state_msg_seq != seen) { seen = g_state_msg_seq; char t[400]; snprintf(t, sizeof t, "%s  -  %s", GAME_TITLE, g_state_last_msg);
            SDL_SetWindowTitle(win, t); title_reset_at = SDL_GetTicks() + 3000; if (!title_reset_at) title_reset_at = 1; } }
    static Uint32 cursor_moved = 0; static int cursor_shown = 1;
    if (cursor_shown && SDL_GetTicks() - cursor_moved > 2000 && SDL_GetMouseFocus() == win) { SDL_ShowCursor(SDL_DISABLE); cursor_shown = 0; }
    if (tb_on > 0) {
        static int tw = -1, warped, was; extern unsigned g_vi_fields;
        if (tw < 0) tw = getenv("TBAR_TEST") ? atoi(getenv("TBAR_TEST")) : 0;
        if (tw > 0 && !warped && g_vi_fields >= (unsigned)tw) { int W, H; SDL_GetWindowSize(win, &W, &H); warped = 1;
            fprintf(stderr, "[window] test: the mouse to the top edge (%d, 1)\n", W / 2); SDL_WarpMouseInWindow(win, W / 2, 1);
            SDL_Event m = {0}; m.type = SDL_MOUSEMOTION; m.motion.windowID = SDL_GetWindowID(win); m.motion.x = W / 2; m.motion.y = 1; SDL_PushEvent(&m); }
        int now_on = tbs.shown; if (now_on != was) { was = now_on; fprintf(stderr, "[window] title strip %s\n", now_on ? "shown" : "hidden"); }
    }
    if (tb_on > 0) {
        static char tseen[256]; const char *tt = SDL_GetWindowTitle(win);
        if (tt && strcmp(tt, tseen)) { if (tseen[0] && strcmp(tt, GAME_TITLE)) tbar_message(&tbs, SDL_GetTicks()); snprintf(tseen, sizeof tseen, "%s", tt); }
    }
    SDL_Event e;
    while (SDL_PollEvent(&e)) {
        switch (e.type) {
        case SDL_MOUSEMOTION:
            cursor_moved = SDL_GetTicks(); if (!cursor_shown) { SDL_ShowCursor(SDL_ENABLE); cursor_shown = 1; }
            if (tb_on > 0 && e.motion.windowID == SDL_GetWindowID(win)) {
                int W, H; SDL_GetWindowSize(win, &W, &H);
                tbar_mouse(&tbs, e.motion.x, e.motion.y, W, 1, SDL_GetTicks());
                int h = tbar_hit(&tbs, e.motion.x, e.motion.y, W, H, fullscreen);
                tb_hover = h == TBH_MIN || h == TBH_MAX || h == TBH_CLOSE ? h : TBH_NONE;
                if (tbs.shown) cursor_moved = SDL_GetTicks();
            }
            break;
        case SDL_MOUSEBUTTONUP:
            if (tb_on > 0 && e.button.button == SDL_BUTTON_LEFT && e.button.windowID == SDL_GetWindowID(win)) {
                int W, H; SDL_GetWindowSize(win, &W, &H);
                switch (tbar_hit(&tbs, e.button.x, e.button.y, W, H, fullscreen)) {
                case TBH_MIN: SDL_MinimizeWindow(win); break;
                case TBH_MAX: tb_max_click(); break;
                case TBH_CLOSE: fprintf(stderr, "[window] closed with the title strip's x\n"); platform_quit(); break;
                default: break;
                }
            }
            break;
        case SDL_QUIT: platform_quit();
        case SDL_WINDOWEVENT:

            if (e.window.event == SDL_WINDOWEVENT_CLOSE && e.window.windowID == SDL_GetWindowID(win)) { platform_quit(); }
            if (e.window.event == SDL_WINDOWEVENT_LEAVE && tb_on > 0) {
                int gx, gy, wx, wy, W, H; SDL_GetGlobalMouseState(&gx, &gy); SDL_GetWindowPosition(win, &wx, &wy); SDL_GetWindowSize(win, &W, &H);
                if (!fullscreen && tbar_left_top(&tbs, gx - wx, gy - wy, W, SDL_GetTicks())) { cursor_moved = SDL_GetTicks(); }
                else tbar_mouse(&tbs, -1, -1, 0, 0, SDL_GetTicks());
                tb_hover = TBH_NONE; }
            break;
        case SDL_KEYDOWN:
            if (e.key.keysym.scancode == SDL_SCANCODE_ESCAPE || e.key.keysym.scancode == SDL_SCANCODE_F1) {
                static int menu_on = -1; if (menu_on < 0) menu_on = !(getenv("INGAME_MENU") && !atoi(getenv("INGAME_MENU")));
                if (menu_on) { menu_request(); break; }
                if (e.key.keysym.scancode == SDL_SCANCODE_ESCAPE) { platform_quit(); }
            }
            if (e.key.keysym.scancode == SDL_SCANCODE_F12 && !e.key.repeat) shot_req = 1;
            if (!e.key.repeat) {
                SDL_Scancode sc = e.key.keysym.scancode;
                if (sc == SDL_SCANCODE_F5 && !key_is_mapped(sc)) { int state_undo_save(void); if (e.key.keysym.mod & KMOD_SHIFT) state_undo_save(); else state_save_slot(g_state_slot); }
                if (sc == SDL_SCANCODE_F7 && !key_is_mapped(sc)) { if (e.key.keysym.mod & KMOD_SHIFT) state_load_newest_auto(); else state_load_slot(g_state_slot); }
                if (sc == SDL_SCANCODE_F6 && !key_is_mapped(sc)) state_slot_step((e.key.keysym.mod & KMOD_SHIFT) ? -1 : 1);
            }
            if (e.key.keysym.scancode == SDL_SCANCODE_F11) {
                fullscreen = !fullscreen;
                SDL_SetWindowFullscreen(win, fullscreen ? SDL_WINDOW_FULLSCREEN_DESKTOP : 0);
            }
            {   int ctrl = (e.key.keysym.mod & KMOD_CTRL) != 0;
            if (e.key.keysym.scancode == SDL_SCANCODE_F8 && !e.key.repeat && !key_is_mapped(SDL_SCANCODE_F8)) do_mark(ctrl ? 3 : 0);
            if (e.key.keysym.scancode == SDL_SCANCODE_F9 && !e.key.repeat && !key_is_mapped(SDL_SCANCODE_F9)) do_mark(ctrl ? 4 : 1); }
            if (e.key.keysym.scancode == SDL_SCANCODE_F10 && !e.key.repeat && !key_is_mapped(SDL_SCANCODE_F10)) do_mark(2);
            if (e.key.keysym.scancode == SDL_SCANCODE_F4 && !e.key.repeat && !key_is_mapped(SDL_SCANCODE_F4)) do_clip();
            if (e.key.keysym.scancode == SDL_SCANCODE_F3 && !e.key.repeat && !key_is_mapped(SDL_SCANCODE_F3)) {
                int snd_engine_toggle_request(void);
                if (!snd_engine_toggle_request()) { snprintf(hd_label, sizeof hd_label, "Sound engine: restart to switch (this game)"); hd_label_until = SDL_GetTicks() + 2500; if (!hd_label_until) hd_label_until = 1; }
            }
            if (!e.key.repeat) {



                SDL_Scancode sc = e.key.keysym.scancode; int md = keyhot_mods_of(e.key.keysym.mod);
                static const int pick[KH_N] = {-1, -1, 1, 2, 3, 0};
                for (int h = 0; h < KH_N; h++) {
                    if (keyhot[h].sc == SDL_SCANCODE_UNKNOWN || keyhot[h].sc != sc || keyhot[h].mods != md) continue;
                    if (!md && key_is_mapped(sc)) break;
                    hdtex_enabled();
                    int got = !hdtex_has_layers() ? -1 : h == 0 ? hdtex_mode_cycle() : h == 1 ? hdtex_mode_toggle() : hdtex_mode_set(pick[h]);
                    hd_note(got, pick[h] < 0 ? 1 : pick[h]);
                    break;
                }
            }
            break;
        case SDL_JOYDEVICEADDED:
            fprintf(stderr, "[input] device connected (index %d)\n", e.jdevice.which);
            open_controller(); break;
        case SDL_JOYDEVICEREMOVED:
            fprintf(stderr, "[input] device disconnected\n");
            close_detached();
            open_controller(); break;
        }
    }


    gc_wait_poll();
    if (pad) {
        Uint32 now = SDL_GetTicks();
        int mb = hot_button(0, 0), sm = hot_button(0, 1);
        int back = mb >= 0 && SDL_GameControllerGetButton(pad, (SDL_GameControllerButton)mb) && !pad_button_used_p(0, mb);
        if (hot_back(&hotkeys, back, now)) do_mark(4);
        {

            int dp = SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_UP) | SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_DOWN) << 1 |
                     SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_LEFT) << 2 | SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_RIGHT) << 3;
            int k = hot_combo(&hotkeys, back ? dp : 0), blk = g_hot_dpad_block;
            int lrz = 0;
            if (mark_lrz_on(pad_is_gc[0])) {
                PadLive t = {0}; t.sx = t.sy = t.cx = t.cy = 128;
                int saved = g_hot_dpad_block; g_hot_dpad_block = 0;
                cur_gc = pad; pad_from_controller_p(0, &t, gc_btn, gc_axis);
                g_hot_dpad_block = saved;
                lrz = (t.buttons & (PADB_L | PADB_R | PADB_Z)) == (PADB_L | PADB_R | PADB_Z);

            }
            hot_back(&hotkeys_lrz, lrz, now);
            if (lrz && musicplay_count && musicplay_count() > 0) {
                static int dp_was; int press = dp & ~dp_was; dp_was = dp;
                int moved = 0;
                if (press && !musicplay_mine()) {
                    musicplay_set_mine(1); if (musicplay_current() < 0 && !(press & 3)) { musicplay_play_source(musicplay_source_playing() > 0 ? musicplay_source_playing() : 0, 0); press = 0; moved = 1; } }
                if (press & 8) { musicplay_step(1); moved = 1; } else if (press & 4) { musicplay_step(-1); moved = 1; }
                else if (press & 2) moved = musicplay_step_source(1) >= 0 ? 2 : 0; else if (press & 1) moved = musicplay_step_source(-1) >= 0 ? 2 : 0;
                if (moved) { int c = musicplay_current();
                    if (moved == 2) snprintf(hd_label, sizeof hd_label, "Music: %s", musicplay_source_name(musicplay_source_playing()));
                    else if (c < 0) snprintf(hd_label, sizeof hd_label, "Music: nothing more to play"); else hd_label[0] = 0;
                    if (hd_label[0]) { hd_label_until = SDL_GetTicks() + 2500; if (!hd_label_until) hd_label_until = 1; } }
                k = hot_combo(&hotkeys_lrz, 0);
            } else k = hot_combo(&hotkeys_lrz, lrz ? dp : 0);
            (void)k;
            g_hot_dpad_block = blk || hotkeys_lrz.back_held;
            {


                PadLive t = {0}; t.sx = t.sy = t.cx = t.cy = 128;
                int saved = g_hot_dpad_block; g_hot_dpad_block = 0;
                cur_gc = pad; pad_from_controller_p(0, &t, gc_btn, gc_axis);
                g_hot_dpad_block = saved;
                static HotLupZ lupz;
                if (hot_lup_z(&lupz, (t.buttons & PADB_L) && !(t.buttons & PADB_R), (dp & 1) != 0, (t.buttons & PADB_Z) != 0, now)) do_mark(4);
            }
        }
        int snd = sm >= 0 && SDL_GameControllerGetButton(pad, (SDL_GameControllerButton)sm) && !pad_button_used_p(0, sm);
        if (hot_back(&hotkeys_snd, snd, now)) do_mark(1);
        int sb = hot_button(0, 2), start = sb >= 0 && SDL_GameControllerGetButton(pad, (SDL_GameControllerButton)sb), pct;
        int menu_on = !(getenv("INGAME_MENU") && !atoi(getenv("INGAME_MENU")));


        int fire = hot_start(&hotkeys, start && menu_on && !qp_holding(g_pad_lives[0].buttons), now, &pct);
        hold_pct = pct;
        if (fire) { hold_pct = 0; menu_request(); }
    } else hold_pct = 0;
    update_pad();
    if (qps.req) { qps.req = 0; if (!(getenv("INGAME_MENU") && !atoi(getenv("INGAME_MENU")))) menu_request_quick(); }
}




static SDL_AudioDeviceID audio_dev;
static void menu_slot_refresh(MenuState *m) {
    char p[1100];
    if (m->thumb) { SDL_FreeSurface(m->thumb); m->thumb = 0; }
    m->thumb = SDL_LoadBMP(state_slot_path(m->slot, ".bmp", p, sizeof p));


    char name[16];
    if (m->slot == 0) snprintf(name, sizeof name, "Undo"); else if (m->slot == 14) snprintf(name, sizeof name, "Quick"); else if (m->slot == 15) snprintf(name, sizeof name, "Undo save"); else if (m->slot >= 11) snprintf(name, sizeof name, "Auto %d", m->slot - 10);
    else snprintf(name, sizeof name, "Slot %d", m->slot);
    long t = state_slot_mtime(m->slot);
    if (!t) snprintf(m->slot_info, sizeof m->slot_info, "%s: empty", name);
    else {


        time_t tt = (time_t)t; long ago = (long)time(0) - t; char hm[16] = "", when[40] = ""; struct tm *lt = localtime(&tt);
        if (lt) strftime(hm, sizeof hm, "%H:%M", lt);
        if (ago < 60) snprintf(when, sizeof when, "just now");
        else if (ago < 3600) snprintf(when, sizeof when, "%ld min ago", ago / 60);
        else if (ago < 86400) snprintf(when, sizeof when, "%ld h ago", ago / 3600);
        else if (lt) strftime(when, sizeof when, "%Y-%m-%d", lt);
        { int state_slot_locked(int n);
          snprintf(m->slot_info, sizeof m->slot_info, "%s: %s (%s)%s%s", name, when, hm, state_newest_slot(1, 12) == m->slot ? "  NEWEST" : "",
                   m->slot >= 1 && m->slot <= 10 && state_slot_locked(m->slot) ? "  LOCKED" : ""); }
    }
    (void)p;
    m->slot_changed = 0;
}

static Uint32 *m2_bgbuf, *m2_picbuf, *m2_canvas; static int m2_cw, m2_ch;
static unsigned char *m2_thumbs[16];

static void m2_build_bg(void) {
    int CW = MENU2_W, ww = menu_win_w > 0 ? menu_win_w : 1280, wh = menu_win_h > 0 ? menu_win_h : 720;
    int CH = (int)((double)CW * wh / ww + 0.5); if (CH < 600) CH = 600; if (CH > MENU2_MAXH) CH = MENU2_MAXH;
    m2_cw = CW; m2_ch = CH;
    free(m2_bgbuf); free(m2_picbuf); free(m2_canvas);
    m2_bgbuf = malloc((size_t)CW * CH * 4); m2_picbuf = malloc((size_t)CW * CH * 4); m2_canvas = malloc((size_t)CW * CH * 4);
    if (!m2_bgbuf || !m2_picbuf || !m2_canvas) return;
    int rx = menu_pic_d[0], rw = menu_pic_d[2], rh = menu_pic_d[3], ry = wh - menu_pic_d[1] - rh;
    for (int y = 0; y < CH; y++) for (int x = 0; x < CW; x++) {
        int wx = (int)((x + 0.5) * ww / CW), wy = (int)((y + 0.5) * wh / CH); Uint32 q = 0xFF000000u;
        if (menu_pic && rw > 0 && rh > 0 && wx >= rx && wx < rx + rw && wy >= ry && wy < ry + rh) {
            int px = (wx - rx) * menu_pic_w / rw, py = menu_pic_h - 1 - (wy - ry) * menu_pic_h / rh;
            const unsigned char *c = menu_pic + 4 * ((size_t)py * menu_pic_w + px);
            q = 0xFF000000u | (Uint32)c[2] << 16 | (Uint32)c[1] << 8 | c[0];
        }
        m2_picbuf[(size_t)y * CW + x] = q;
    }

    int bw = (CW + 15) / 16, bh = (CH + 15) / 16; float *sm = calloc((size_t)bw * bh * 3, sizeof *sm);
    if (!sm) return;
    for (int by = 0; by < bh; by++) for (int bx = 0; bx < bw; bx++) {
        double r = 0, g = 0, b = 0; int n = 0;
        for (int y = by * 16; y < by * 16 + 16 && y < CH; y++) for (int x = bx * 16; x < bx * 16 + 16 && x < CW; x++) {
            Uint32 q = m2_picbuf[(size_t)y * CW + x]; r += q & 255; g += q >> 8 & 255; b += q >> 16 & 255; n++; }
        float *o = sm + 3 * ((size_t)by * bw + bx); o[0] = (float)(r / n); o[1] = (float)(g / n); o[2] = (float)(b / n);
    }
    for (int y = 0; y < CH; y++) for (int x = 0; x < CW; x++) {
        double fx = (x + 0.5) / 16 - 0.5, fy = (y + 0.5) / 16 - 0.5; int x0 = (int)floor(fx), y0 = (int)floor(fy); double ax = fx - x0, ay = fy - y0;
        int xa = x0 < 0 ? 0 : x0 >= bw ? bw - 1 : x0, xb = x0 + 1 >= bw ? bw - 1 : x0 + 1 < 0 ? 0 : x0 + 1, ya = y0 < 0 ? 0 : y0 >= bh ? bh - 1 : y0, yb = y0 + 1 >= bh ? bh - 1 : y0 + 1 < 0 ? 0 : y0 + 1;
        double v[3];
        for (int k = 0; k < 3; k++) {
            double a = sm[3 * ((size_t)ya * bw + xa) + k] * (1 - ax) + sm[3 * ((size_t)ya * bw + xb) + k] * ax;
            double b = sm[3 * ((size_t)yb * bw + xa) + k] * (1 - ax) + sm[3 * ((size_t)yb * bw + xb) + k] * ax;
            v[k] = a * (1 - ay) + b * ay;
        }
        double shade = 0.42 - 0.12 * fabs((double)y / CH - 0.45);
        int r = (int)(v[0] * shade + 28 * 0.5), g = (int)(v[1] * shade + 25 * 0.5), b = (int)(v[2] * shade + 56 * 0.5);
        m2_bgbuf[(size_t)y * CW + x] = 0xFF000000u | (Uint32)(b > 255 ? 255 : b) << 16 | (Uint32)(g > 255 ? 255 : g) << 8 | (r > 255 ? 255 : r);
    }
    free(sm);
}
static void menu_slot_refresh(MenuState *m);
static void m2_load_slots(MenuState *m, M2Bg *b) {
    int keep = m->slot;
    for (int s = 0; s < 16; s++) {
        if (s == 13) continue;
        m->slot = s; menu_slot_refresh(m);
        { int state_slot_locked(int n); m->slot_full[s] = state_slot_mtime(s) != 0; m->slot_lock[s] = s >= 1 && s <= 10 && state_slot_locked(s); }
        const char *c = strchr(m->slot_info, ':'); snprintf(b->slot_text[s], sizeof b->slot_text[s], "%s", c ? c + 2 : m->slot_info);
        free(m2_thumbs[s]); m2_thumbs[s] = 0; b->thumb[s] = 0;
        if (m->thumb) {
            SDL_Surface *t = SDL_ConvertSurfaceFormat(m->thumb, SDL_PIXELFORMAT_RGB24, 0);
            if (t && (m2_thumbs[s] = malloc((size_t)t->w * t->h * 3))) {
                for (int y = 0; y < t->h; y++) memcpy(m2_thumbs[s] + (size_t)y * t->w * 3, (Uint8 *)t->pixels + y * t->pitch, (size_t)t->w * 3);
                b->thumb[s] = m2_thumbs[s]; b->tw[s] = t->w; b->th[s] = t->h;
            }
            if (t) SDL_FreeSurface(t);
        }
    }
    m->slot = keep; menu_slot_refresh(m);
}
static void m2_show(const MenuState *m, const M2Bg *b);


typedef struct { char path[600]; long t; int shot; } MemFile;
static MemFile m2_mf[MEM_MAX]; static unsigned char *m2_mem[MEM_MAX], *m2_big; static int m2_mem_next;
static int m2_mem_cmp(const void *a, const void *b) { long x = ((const MemFile *)a)->t, y = ((const MemFile *)b)->t; return x < y ? 1 : x > y ? -1 : 0; }
static void m2_mem_scan(MenuState *m, M2Bg *b) {
    static MemFile all[600]; int n = 0;
    char dirs[2400] = ""; const char *e;
    if ((e = getenv("SCREENSHOT_DIR")) && *e) snprintf(dirs, sizeof dirs, "!%s", e);
    if ((e = getenv("MEMORIES_DIRS")) && *e) { size_t l = strlen(dirs); snprintf(dirs + l, sizeof dirs - l, ";%s", e); }
    else if ((e = getenv("SHOTS_DIR")) && *e) { size_t l = strlen(dirs); snprintf(dirs + l, sizeof dirs - l, ";%s", e); }
    for (char *d = dirs; d && *d; ) {
        char *nx = strchr(d, ';'); if (nx) *nx++ = 0;
        int shot = *d == '!'; if (shot) d++;
        DIR *dd = *d ? opendir(d) : 0; struct dirent *de;
        while (dd && (de = readdir(dd)) && n < (int)(sizeof all / sizeof all[0])) {
            const char *x = strrchr(de->d_name, '.');
            if (!x || (strcmp(x, ".jpg") && strcmp(x, ".JPG") && strcmp(x, ".bmp"))) continue;
            MemFile *f = &all[n]; snprintf(f->path, sizeof f->path, "%s/%s", d, de->d_name);
            struct stat st; if (stat(f->path, &st)) continue;
            f->t = (long)st.st_mtime; f->shot = shot; n++;
        }
        if (dd) closedir(dd);
        d = nx;
    }
    qsort(all, n, sizeof all[0], m2_mem_cmp);
    if (n > MEM_MAX) n = MEM_MAX;
    for (int k = 0; k < MEM_MAX; k++) { free(m2_mem[k]); m2_mem[k] = 0; b->mem[k] = 0; }
    for (int k = 0; k < n; k++) {
        m2_mf[k] = all[k];
        time_t tt = all[k].t; struct tm *lt = localtime(&tt); char when[40]; strftime(when, sizeof when, "%a %b %d, %H:%M", lt);
        snprintf(b->mem_text[k], sizeof b->mem_text[k], "%s  -  %s", all[k].shot ? "Screenshot" : "Snapshot", when);
    }
    m->mem_n = n; m2_mem_next = 0;
}
static unsigned char *m2_cov; static char m2_cov_path[1024];

static unsigned char *m2_mem_decode(const char *path, int w, int h, int *ow, int *oh) {
    int iw, ih, c; unsigned char *px = stbi_load(path, &iw, &ih, &c, 3);
    if (!px) return 0;
    double k = fmin((double)w / iw, (double)h / ih); if (k > 1) k = 1;
    int dw = (int)(iw * k), dh = (int)(ih * k); if (dw < 1) dw = 1; if (dh < 1) dh = 1;
    unsigned char *o = malloc((size_t)dw * dh * 3);
    if (o) for (int y = 0; y < dh; y++) for (int x = 0; x < dw; x++) {
        int x0 = x * iw / dw, x1 = (x + 1) * iw / dw, y0 = y * ih / dh, y1 = (y + 1) * ih / dh, sx = x1 - x0 > 4 ? (x1 - x0) / 4 : 1, sy = y1 - y0 > 4 ? (y1 - y0) / 4 : 1;
        unsigned r = 0, g = 0, bb = 0, nn = 0;
        for (int yy = y0; yy < y1 || yy == y0; yy += sy) for (int xx = x0; xx < x1 || xx == x0; xx += sx) {
            const unsigned char *q = px + 3 * ((size_t)(yy < ih ? yy : ih - 1) * iw + (xx < iw ? xx : iw - 1)); r += q[0]; g += q[1]; bb += q[2]; nn++; if (xx >= x1) break; }
        unsigned char *d = o + 3 * ((size_t)y * dw + x); d[0] = (unsigned char)(r / nn); d[1] = (unsigned char)(g / nn); d[2] = (unsigned char)(bb / nn);
    }
    stbi_image_free(px); *ow = dw; *oh = dh;
    return o;
}

static int m2_mem_work(MenuState *m, M2Bg *b) {
    if (m->mem_req == 1) { m->mem_req = 0; m2_mem_scan(m, b); return 1; }
    if (m->mem_req == 2) {
        m->mem_req = 0; free(m2_big); m2_big = 0; b->big = 0;
        if (m->sel2 < m->mem_n && (m2_big = m2_mem_decode(m2_mf[m->sel2].path, MENU2_W, MENU2_MAXH, &b->bigw, &b->bigh))) b->big = m2_big;
        return 1;
    }
    if (m->tab == TAB_MUSIC && musicplay_cover && musicplay_current) {
        int cur = musicplay_current(); const char *p = cur >= 0 ? musicplay_cover(cur) : "";
        if (strcmp(p, m2_cov_path)) {
            snprintf(m2_cov_path, sizeof m2_cov_path, "%s", p); free(m2_cov); m2_cov = 0; b->mu_cov = 0;
            if (p[0] && (m2_cov = m2_mem_decode(p, 400, 400, &b->mu_cw, &b->mu_ch))) b->mu_cov = m2_cov;
            return 1;
        }
    }
    if (m->tab == TAB_MUSIC && musicplay_sources && musicplay_cover) {
        static unsigned char *th[256]; static char tried[256]; int ns = musicplay_sources();
        for (int s = 1; s < ns && s < 256; s++) if (!tried[s] && musicplay_source_kind(s) == 2) {
            tried[s] = 1; const char *p = musicplay_cover(musicplay_source_song(s, 0));
            if (p[0] && (th[s] = m2_mem_decode(p, 120, 170, &b->mu_thw[s], &b->mu_thh[s]))) b->mu_th[s] = th[s];
            return 1;
        }
    }
    if (m->tab == TAB_MEMORIES && m2_mem_next < m->mem_n) {
        int k = m2_mem_next++;
        if ((m2_mem[k] = m2_mem_decode(m2_mf[k].path, 320, 180, &b->mw[k], &b->mh[k]))) b->mem[k] = m2_mem[k];
        return 1;
    }
    return 0;
}
static void m2_mem_free(M2Bg *b) { free(m2_cov); m2_cov = 0; m2_cov_path[0] = 0; b->mu_cov = 0; for (int k = 0; k < MEM_MAX; k++) { free(m2_mem[k]); m2_mem[k] = 0; b->mem[k] = 0; } free(m2_big); m2_big = 0; b->big = 0; }


static void m2_ctl_fill(M2Bg *b) {
    for (int p = 0; p < 4; p++) {
        b->ctl_has[p] = pads[p] != 0 || keyboard_player == p;
        if (pads[p]) snprintf(b->ctl_dev[p], sizeof b->ctl_dev[p], "%s", SDL_GameControllerName(pads[p]) ? SDL_GameControllerName(pads[p]) : "Controller");
        else snprintf(b->ctl_dev[p], sizeof b->ctl_dev[p], "%s", keyboard_player == p ? "Keyboard (keys: the Sentinel app)" : "");
        b->ctl_gc[p] = pad_is_gc[p];
        const int *l = layout_of(p);
        for (int i = 0; i < PB_N; i++) snprintf(b->ctl_btn[p][i], sizeof b->ctl_btn[p][i], "%s", pad_label(l[i], pad_is_gc[p]));
        b->ctl_stick[p] = stick_main_p[p]; b->ctl_dz[p] = (deadzone_p[p] * 100 + 16383) / 32767; b->ctl_own[p] = p == 0 || own_p[p];
    }
    b->ctl_all = strstr(controls_path(), "controls_all") != 0;
    snprintf(b->ctl_quick, sizeof b->ctl_quick, "%s", g_qp_key == PADB_START ? "Start" : g_qp_key == PADB_X ? "X" : g_qp_key == PADB_Y ? "Y" : "Off");
}
static void m2_ctl_key(int pl, const char *what, char *k, size_t n) {
    if (!strncmp(what, "Pad ", 4) && pad_is_gc[pl] && strcmp(what, "Pad Stick")) snprintf(k, n, "GC %s", what);
    else if (pl) snprintf(k, n, "P%d %s", pl + 1, what); else snprintf(k, n, "%s", what);
}
static int m2_ctl_write_player(int pl) {
    char k[48], w[40]; int bad = 0; const int *l = layout_of(pl);
    for (int i = 0; i < PB_N; i++) { snprintf(w, sizeof w, "Pad %s", act_names[i]); m2_ctl_key(pl, w, k, sizeof k); bad |= controls_file_set(controls_path(), k, pad_str(l[i])); }
    m2_ctl_key(pl, "Pad Stick", k, sizeof k); bad |= controls_file_set(controls_path(), k, stick_main_p[pl] ? "right" : "left");
    char v[16]; snprintf(v, sizeof v, "%d", (deadzone_p[pl] * 100 + 16383) / 32767); m2_ctl_key(pl, "Deadzone", k, sizeof k); bad |= controls_file_set(controls_path(), k, v);
    return bad;
}
static void m2_ctl_own(int pl) { if (pl && !own_p[pl] && !pad_is_gc[pl]) { own_p[pl] = 1; m2_ctl_write_player(pl); } }
static void m2_ctl_op(MenuState *m, M2Bg *b) {
    int pl = m->ctl_pl & 3, op = m->ctl_op, bad = 0; char k[48];
    m->ctl_op = 0; b->ctl_note[0] = 0;
    if (op == CTLOP_BIND) {
        if (!pads[pl]) snprintf(b->ctl_note, sizeof b->ctl_note, pl == keyboard_player ? "Player %d plays on the keyboard - change its keys in the Sentinel app" : "Player %d has no controller - plug one in", pl + 1);
        else m->ctl_wait = m->ctl_arg + 1;
    } else if (op == CTLOP_STICK) {
        m2_ctl_own(pl); stick_main_p[pl] ^= 1;
        m2_ctl_key(pl, "Pad Stick", k, sizeof k); bad = controls_file_set(controls_path(), k, stick_main_p[pl] ? "right" : "left");
    } else if (op == CTLOP_DZ) {
        m2_ctl_own(pl); int pc = (deadzone_p[pl] * 100 + 16383) / 32767 + m->ctl_arg; pc = pc < 0 ? 0 : pc > 60 ? 60 : pc;
        deadzone_p[pl] = pc * 32767 / 100; char v[16]; snprintf(v, sizeof v, "%d", pc);
        m2_ctl_key(pl, "Deadzone", k, sizeof k); bad = controls_file_set(controls_path(), k, v);
    } else if (op == CTLOP_SAME && pl) {
        if (own_p[pl]) {
            own_p[pl] = 0; memcpy(padmap_p[pl], padmap_p[0], sizeof padmap_p[0]); stick_main_p[pl] = stick_main_p[0]; deadzone_p[pl] = deadzone_p[0];
            char w[40]; for (int i = 0; i < PB_N; i++) { snprintf(w, sizeof w, "P%d Pad %s", pl + 1, act_names[i]); bad |= controls_file_set(controls_path(), w, NULL); }
            snprintf(w, sizeof w, "P%d Pad Stick", pl + 1); bad |= controls_file_set(controls_path(), w, NULL);
            snprintf(w, sizeof w, "P%d Deadzone", pl + 1); bad |= controls_file_set(controls_path(), w, NULL);
        } else { own_p[pl] = 1; bad = m2_ctl_write_player(pl); }
    } else if (op == CTLOP_QUICK) {
        static const unsigned ks[4] = {PADB_START, PADB_X, PADB_Y, 0}; int i = 0;
        while (i < 3 && ks[i] != g_qp_key) i++;
        g_qp_key = ks[(i + (m->ctl_arg < 0 ? 3 : 1)) % 4];
        bad = controls_file_set(controls_path(), "Quick panel", qp_key_name(g_qp_key));
        snprintf(b->ctl_note, sizeof b->ctl_note, g_qp_key ? "Quick panel: hold L, R and Z, then press %s" : "Quick panel: off (hold Start for the menu)",
                 g_qp_key == PADB_START ? "Start" : g_qp_key == PADB_X ? "X" : "Y");
    } else if (op == CTLOP_STD) {
        if (pad_is_gc[pl]) memcpy(padmap_gc, padmap_gc_std, sizeof padmap_gc); else { m2_ctl_own(pl); memcpy(padmap_p[pl], padmap_std, sizeof padmap_std); }
        stick_main_p[pl] = 0; deadzone_p[pl] = 7000;
        if (pl || pad_is_gc[pl]) own_p[pl] = own_p[pl] || pl;
        bad = m2_ctl_write_player(pl);
        snprintf(b->ctl_note, sizeof b->ctl_note, "Player %d: the standard buttons again", pl + 1);
    }
    if (bad) snprintf(b->ctl_note, sizeof b->ctl_note, "Could not save to the controls file (%s) - the change works until you quit", controls_path());
    if (op && op != CTLOP_BIND) fprintf(stderr, "[input] controls changed in the in-game menu (player %d)\n", pl + 1);
    m2_ctl_fill(b);
}

static int m2_ctl_capture(MenuState *m, M2Bg *b, const SDL_Event *e) {
    int pl = m->ctl_pl & 3, v = PAD_NONE, i = m->ctl_wait - 1;
    if (!pads[pl]) { m->ctl_wait = 0; return 0; }
    SDL_JoystickID id = SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(pads[pl]));
    if (e->type == SDL_CONTROLLERBUTTONDOWN && e->cbutton.which == id) v = e->cbutton.button;
    else if (e->type == SDL_CONTROLLERAXISMOTION && e->caxis.which == id && e->caxis.value > 20000 &&
             (e->caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERLEFT || e->caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERRIGHT)) v = PAD_AXIS(e->caxis.axis);
    else return e->type == SDL_CONTROLLERBUTTONDOWN || e->type == SDL_CONTROLLERAXISMOTION;
    m2_ctl_own(pl);
    int *map = pad_is_gc[pl] ? padmap_gc : padmap_p[pl]; map[i] = v;
    char k[48], w[40]; snprintf(w, sizeof w, "Pad %s", act_names[i]); m2_ctl_key(pl, w, k, sizeof k);
    int bad = controls_file_set(controls_path(), k, pad_str(v));
    m->ctl_wait = 0; m2_ctl_fill(b);
    snprintf(b->ctl_note, sizeof b->ctl_note, bad ? "Could not save to the controls file - the change works until you quit" : "GameCube %s is now %s", ctl_gcname[i], pad_label(v, pad_is_gc[pl]));
    fprintf(stderr, "[input] controls: player %d GameCube %s = %s (in-game menu)\n", pl + 1, act_names[i], pad_str(v));
    return 1;
}


int cheats_count(void); const char *cheats_name(int k); const char *cheats_when(int k); int cheats_is_on(int k);
int cheats_blocked(int k); void cheats_switch(int k, int on); int cheats_save_on(void);
static void m2_cht_fill(MenuState *m, M2Bg *b) {
    const char *cheats_group(int k);
    static M2Cheat list[1024];
    int n = cheats_count(), j = 0;
    for (int pass = 0; pass < 2; pass++)
        for (int k = 0; k < n && j < 1024; k++) {
            int ls = !strcmp(cheats_when(k), "level select");
            if (ls != !pass) continue;
            { int cheats_gone(int k); if (cheats_gone(k)) continue; }
            list[j].idx = k; list[j].name = cheats_name(k); list[j].when = cheats_when(k); list[j].group = cheats_group(k);
            list[j].on = cheats_is_on(k); list[j].blocked = cheats_blocked(k); j++;
        }
    m->cht_n = m2_cht_rows(b, list, j);
}
static void m2_cht_op(MenuState *m, M2Bg *b) {
    int op = m->cht_op; m->cht_op = 0; b->cht_note[0] = 0;
    if (op && op != 2 && op != 3 && m->cht_arg < m->cht_n && b->cht_hdr[m->cht_arg]) {
        if (op == 1) {
            char g[40]; snprintf(g, sizeof g, "%s", b->cht_name[m->cht_arg]);
            if (!strcmp(b->cht_open, g)) b->cht_open[0] = 0; else snprintf(b->cht_open, sizeof b->cht_open, "%s", g);
            m2_cht_fill(m, b);
            for (int j = 0; j < m->cht_n; j++) if (b->cht_hdr[j] && !strcmp(b->cht_name[j], g)) m->sel2 = j;
        }
        m->cht_del = 0;
        return;
    }
    if (op == 1 && m->cht_arg < m->cht_n) {
        int j = m->cht_arg, k = b->cht_idx[j];
        if (b->cht_blocked[j]) snprintf(b->cht_note, sizeof b->cht_note, "\"%s\" changes the game's code - it needs a build of the game with it", b->cht_name[j]);
        else { int cheats_need_count(int k); const char *cheats_needed_by(int k);
               cheats_switch(k, !cheats_is_on(k));

               int nn = cheats_is_on(k) ? cheats_need_count(k) : 0; const char *by = cheats_is_on(k) ? 0 : cheats_needed_by(k);
               char more[260] = "";
               if (nn) snprintf(more, sizeof more, " - with the %d cheat%s it needs", nn, nn == 1 ? "" : "s");
               else if (by) snprintf(more, sizeof more, " - \"%.90s\" needs it and may not work fully now", by);
               { const char *cheats_excluded_last(void); const char *ex = cheats_is_on(k) ? cheats_excluded_last() : 0; size_t ml = strlen(more);
                 if (ex) snprintf(more + ml, sizeof more - ml, " - \"%.60s\" is off now (not both at once)", ex); }
               snprintf(b->cht_note, sizeof b->cht_note, "%s: %s%s%s", b->cht_name[j], cheats_is_on(k) ? "on" : by ? "off" : "off - the values it changed are put back",
                        more, cheats_save_on() ? " (for this session)" : ""); }
    } else if ((op == 4 || op == 5) && m->cht_arg < m->cht_n) {
        int cheats_deletable(int k), cheats_delete(int k, char *msg, int mn); int j = m->cht_arg, k = b->cht_idx[j];
        if (op == 5) {
            if (cheats_deletable(k)) snprintf(b->cht_note, sizeof b->cht_note, "Press X again to delete \"%s\" (it cannot be undone)", b->cht_name[j]);
            else { m->cht_del = 0; snprintf(b->cht_note, sizeof b->cht_note, "\"%s\" came with Sentinel or the game - switch it off with A", b->cht_name[j]); }
        } else if (cheats_delete(k, b->cht_note, sizeof b->cht_note)) {
            cheats_save_on(); m2_cht_fill(m, b); if (m->sel2 > m->cht_n) m->sel2 = m->cht_n;
        }
    } else if (op == 6 && m->cht_arg < m->cht_n) {
        int cheats_deletable(int k), cheats_is_keep(int k), cheats_keep_full(int k); unsigned cheats_keep_value(int k);
        int j = m->cht_arg, k = b->cht_idx[j];
        if (!cheats_deletable(k)) snprintf(b->cht_note, sizeof b->cht_note, "\"%s\" came with Sentinel or the game - its name stays", b->cht_name[j]);
        else { m->fname = 1; m->fname_code = k; m->fname_keep = cheats_is_keep(k); m->fname_full = cheats_keep_full(k);
               m->fname_val = (int)cheats_keep_value(k); m->fname_sel = m->fname_keep ? 0 : 1; m->kb = 0; }
    } else if (op == 3) {
        int cheats_paste(const char *text, char *msg, int mn); char *t = SDL_GetClipboardText();
        cheats_paste(t, b->cht_note, sizeof b->cht_note); if (t) SDL_free(t);
    } else if (op == 2) {
        for (int k = 0; k < cheats_count(); k++) if (cheats_is_on(k)) cheats_switch(k, 0);
        snprintf(b->cht_note, sizeof b->cht_note, "Every cheat off%s", cheats_save_on() ? " (for this session)" : "");
    }
    m2_cht_fill(m, b);
}

unsigned long long cheats_find_start(void); unsigned long long cheats_find(int how, long long v); unsigned long long cheats_find_left(void);
int cheats_find_get(unsigned long long i, unsigned *addr, int *size, unsigned *val); int cheats_find_keep(unsigned addr, int size, unsigned v, char *msg, int mn);
static int m2_find_started;
static int m2_keep_fval, m2_keep_find;
int cheats_gone(int k);
static unsigned m2_kept_addr;
static void m2_find_fill(MenuState *m, M2Bg *b) {
    b->f_left = m2_find_started ? (long long)cheats_find_left() : -1; m->fres = 0;
    if (b->f_left > 0 && b->f_left <= 6) for (int k = 0; k < b->f_left; k++) if (cheats_find_get((unsigned long long)k, &b->f_addr[k], &b->f_size[k], &b->f_val[k])) m->fres++;
}
static void m2_find_op(MenuState *m, M2Bg *b) {
    int op = m->fop; m->fop = 0; b->cht_note[0] = 0;
    if (op == 1) { cheats_find_start(); m2_find_started = 1; snprintf(b->cht_note, sizeof b->cht_note, "Started over: every place in memory - play a bit, then search"); }
    else if (op == 2) {
        if (!m2_find_started) { cheats_find_start(); m2_find_started = 1;
            if (m->farg) { snprintf(b->cht_note, sizeof b->cht_note, "Remembered memory as it is now - play a bit, come back and choose again"); m2_find_fill(m, b); return; } }
        unsigned long long left = cheats_find(m->farg, m->fval);
        snprintf(b->cht_note, sizeof b->cht_note, "%llu place%s left", left, left == 1 ? "" : "s");
    } else if ((op == 3 || op == 7) && m->farg < m->fres) {


        int cheats_find_keep_group(const unsigned *addr, const int *size, int n, unsigned v, char *msg, int mn);
        int k = op == 3 ? cheats_find_keep_group(b->f_addr, b->f_size, m->fres, (unsigned)m->fval, b->cht_note, sizeof b->cht_note)
                        : cheats_find_keep(b->f_addr[m->farg], b->f_size[m->farg], (unsigned)m->fval, b->cht_note, sizeof b->cht_note);
        if (k >= 0) { cheats_save_on(); m2_cht_fill(m, b); m->fname = 1; m->fname_sel = 1; m->fname_code = k; m->fname_keep = 1; m->fname_full = 0;
                      m->fname_val = m->fval; m->kb = 0; m2_kept_addr = b->f_addr[m->farg]; }
    } else if (op == 6) {
        int cheats_keep_set(int k, const char *name, int full, char *msg, int mn); char nm[96] = "";
        if (m->farg >= 1 && m->farg <= 5) { if (m->fname_keep && m->fname_full) snprintf(nm, sizeof nm, "%s (full)", find_names[m->farg - 1]);
                                             else if (m->fname_keep) snprintf(nm, sizeof nm, "%s (%d)", find_names[m->farg - 1], m->fname_val);
                                             else snprintf(nm, sizeof nm, "%s", find_names[m->farg - 1]); }
        else if (m->farg == 7) snprintf(nm, sizeof nm, "%s", m->kb_buf);
        for (int k = 0; nm[0] && k < cheats_count(); k++) if (k != m->fname_code && !cheats_gone(k) && !strcmp(cheats_name(k), nm)) {
            size_t L = strlen(nm); snprintf(nm + (L > 80 ? 80 : L), sizeof nm - (L > 80 ? 80 : L), " %d", m->fname_code + 1); break; }
        if ((nm[0] || m->fname_keep) && cheats_keep_set(m->fname_code, nm[0] ? nm : 0, m->fname_keep ? m->fname_full : -1, b->cht_note, sizeof b->cht_note)) { cheats_save_on(); m2_cht_fill(m, b); }
    }
    m2_find_fill(m, b);
}



int platform_jump_preroll(long fields) {
    extern volatile long g_jump_preroll_left;
    void host_clock_hold(int on); int gx_ctx_borrow(int on), gpu_present_again(void);
    if (!win) return 0;
    gx_ctx_borrow(1);
    g_jump_preroll_left = fields;
    if (!gpu_present_again()) { g_jump_preroll_left = 0; gx_ctx_borrow(0); return 0; }
    host_clock_hold(1);
    { int rr_jump_secs_left(void) __attribute__((weak));
      fprintf(stderr, "[jump] the black countdown starts at %d\n", rr_jump_secs_left ? rr_jump_secs_left() : 0); }
    Uint32 t0 = SDL_GetTicks(), ms = (Uint32)(fields * 1001 / 60);
    for (;;) {
        Uint32 el = SDL_GetTicks() - t0; if (el >= ms) break;
        g_jump_preroll_left = fields - (long)el * 60 / 1001; if (g_jump_preroll_left < 1) g_jump_preroll_left = 1;
        SDL_PumpEvents();
        gpu_present_again();
        SDL_Delay(15);
    }
    g_jump_preroll_left = 0;
    host_clock_hold(0);
    gx_ctx_borrow(0);
    return 1;
}
static void menu_run(void) {
    void host_clock_hold(int on); int hostaudio_volume(int set);
    MenuState m = {0};
    menu_active = 1;
    m.volume = hostaudio_volume(-1); m.fps = fps_show > 0; m.fullscreen = fullscreen; m.filter = pf_mode > 0 ? pf_mode : 0;
    pa_load(); memcpy(m.pic, pa_val, sizeof m.pic);
    pa_live_load(); m.pic_live = pa_live_on > 0; m.pic_str = pa_str;
    bg_load(); m.bar_glow = bg_on > 0;
    hdtex_enabled(); m.hd = hdtex_mode(); m.hd_avail = 0;
    for (int k = 0; k < 5; k++) if (hdtex_mode_available(k)) m.hd_avail |= 1 << k;
    snprintf(m.hd_label, sizeof m.hd_label, "%s", hdtex_mode_name(m.hd));
    { int snd_hq_on(void); int dpl2_mode(void); m.hq = snd_hq_on(); m.surround = dpl2_mode(); }
    { double sdsp_get(const char *k); m.heights = (int)sdsp_get("LVL_HEIGHTS"); m.centre = (int)sdsp_get("LVL_FC");
      m.rears = (int)sdsp_get("LVL_REARS"); m.night = (int)sdsp_get("NIGHT"); }
    { int smix_get(int c); m.music = smix_get(0); m.voice = smix_get(1); m.sfx = smix_get(2); }
    if (musicplay_mine && musicplay_level_pct && musicplay_mine()) m.music = musicplay_level_pct();
    { int smix_up_get(int c), dpl2_fill(void); double sdsp_get(const char *k);
      m.musicup = smix_up_get(0); m.sfxup = smix_up_get(2); m.fill = dpl2_fill(); m.fade = (int)sdsp_get("FADE"); }
    { int smix_spatial_get(void); m.place = smix_spatial_get(); }
    { int smix_room_get(void), smix_roomdb_get(void); m.room = smix_room_get(); m.roomdb = smix_roomdb_get(); }
    snprintf(m.title, sizeof m.title, "%s", GAME_TITLE);
    m.slot = g_state_slot; menu_slot_refresh(&m);
    { extern int g_rr_mode;
      char pls[80]; players_line(pls, sizeof pls);
      snprintf(m.info, sizeof m.info, "%d fps%s%s%s", fps_now, g_rr_mode == 1 ? "  -  recording" : "", pls[0] ? "  -  " : "", pls); }
    host_clock_hold(1);




    { void hostaudio_hold(int on), menusnd_prepare(int rate); int hostaudio_rate(void);
      menusnd_prepare(hostaudio_rate()); hostaudio_hold(1); }
    int gx, gy, gw, gh; SDL_GetWindowPosition(win, &gx, &gy); SDL_GetWindowSize(win, &gw, &gh);
    const int W = MENU_W, H = MENU_H;





    int gx_ctx_borrow(int on), gpu_present_again(void);
    int inpic = 0;
    { const char *e = getenv("MENU_WINDOW");
      if (!(e && atoi(e))) { gx_ctx_borrow(1); inpic = gpu_present_again(); if (!inpic) gx_ctx_borrow(0); } }

    int tiles = 0; M2Bg m2b; memset(&m2b, 0, sizeof m2b);
    { const char *e = getenv("MENU_STYLE"); tiles = inpic && !(e && !strcmp(e, "list")); }
    if (tiles) {
        menu_bg_req = 1; gpu_present_again(); menu_bg_req = 0;
        m2_build_bg(); m2b.bg = m2_bgbuf; m2b.pic = m2_picbuf; m2b.bw = m2_cw; m2b.bh = m2_ch;
        m2_load_slots(&m, &m2b); m2_ctl_fill(&m2b); m2_cht_fill(&m, &m2b);
        if (!m2_canvas) tiles = 0;


        m.fval = m2_keep_fval;
        if (m2_keep_find && m2_find_started) { m.tab = TAB_CHEATS; m.find = 1; m.sel2 = 1; m2_find_fill(&m, &m2b); }
    }
    {
        const char *state_jumpin_path(void); int state_quick_exists(void);
        if (menu_quick && tiles) { m.quick = 1; m.qsel = 0; m.qundo = qp_undo; m.qrestart = state_jumpin_path() != 0; m.qhave = state_quick_exists();
                                   for (int k = 0; k < 2; k++) { long t = state_slot_mtime(11 + k), ago = (long)time(0) - t; m.qauto[k] = t ? (ago > 0 ? ago : 1) : 0; }
                                   int state_rewind_points(long *, int *, int); m.qrw_n = state_rewind_points(m.qrw_ago, m.qrw_idx, 5); m.qrw_sel = 0;
                                   int dvd_disc_count(void), dvd_current_disc(void); m.qdisc = dvd_disc_count(); m.qdisc_cur = dvd_current_disc(); }
        menu_quick = 0;
    }
    trig_n = 0; trig_last[0] = trig_last[1] = 0;
    int compare = 0;
    SDL_Window *mw = inpic ? 0 : SDL_CreateWindow("Paused", gx + (gw - W) / 2, gy + (gh - H) / 2, W, H,
                                      SDL_WINDOW_BORDERLESS | SDL_WINDOW_ALWAYS_ON_TOP | SDL_WINDOW_SKIP_TASKBAR);
    SDL_Surface *canvas = SDL_CreateRGBSurfaceWithFormat(0, W, H, 32, SDL_PIXELFORMAT_ARGB8888);
    fprintf(stderr, "[menu] opened (game paused)%s\n", inpic ? " - in the picture" : "");
    Uint32 test_close = 0;
    { const char *t = getenv("MENU_TEST_OPEN"); int f; double ms; if (t && sscanf(t, "%d:%lf", &f, &ms) == 2) test_close = SDL_GetTicks() + (Uint32)ms; }
    int done = 0, dirty = 1; Uint32 last_axis = 0;
    while (!done) {
        if (dirty && canvas && inpic) {
            if (tiles) m2_show(&m, &m2b);
            else { menu_draw(canvas, &m); menu_in_picture(canvas); }
            gpu_present_again();
            dirty = 0;
        }
        if (dirty && mw && canvas) {
            menu_draw(canvas, &m);
            SDL_Surface *ws = SDL_GetWindowSurface(mw);
            if (ws) { SDL_BlitSurface(canvas, 0, ws, 0); SDL_UpdateWindowSurface(mw); }
            dirty = 0;
        }
        if (test_close && (Sint32)(SDL_GetTicks() - test_close) >= 0) break;
        {
            static int tk_n = -1; static Uint32 tk_next;
            if (tk_n < 0) { const char *t = getenv("MENU_TEST_KEYS"); tk_n = t ? atoi(t) : 0; tk_next = SDL_GetTicks() + 400; }
            if (test_close && tk_n > 0 && (Sint32)(SDL_GetTicks() - tk_next) >= 0) {
                SDL_Event k; memset(&k, 0, sizeof k); k.type = SDL_KEYDOWN; k.key.keysym.sym = SDLK_DOWN; SDL_PushEvent(&k);
                tk_n--; tk_next = SDL_GetTicks() + 400; }
        }
        SDL_Event e;
        if (tiles && m2_mem_work(&m, &m2b)) { dirty = 1; if (!SDL_PollEvent(&e)) continue; }
        else if (!SDL_WaitEventTimeout(&e, 100)) {
            if (tiles && m.tab == TAB_MUSIC && musicplay_current && musicplay_current() >= 0) { static Uint32 mu_t; if (SDL_GetTicks() - mu_t >= 500) { mu_t = SDL_GetTicks(); dirty = 1; } }
            continue;
        }
        int key = 0;
        if (e.type == SDL_QUIT || (e.type == SDL_WINDOWEVENT && e.window.event == SDL_WINDOWEVENT_CLOSE && e.window.windowID == SDL_GetWindowID(win))) { m.quit = 1; done = 1; }
        else if (tiles && m.tab == TAB_PICTURE && ((e.type == SDL_KEYDOWN && e.key.keysym.sym == SDLK_y) || (e.type == SDL_CONTROLLERBUTTONDOWN && e.cbutton.button == SDL_CONTROLLER_BUTTON_Y))) {
            if (!compare) { static const int zero[PA_N]; compare = 1; pf_adj_set(zero, pf_adjv); dirty = 1; } }
        else if ((e.type == SDL_KEYUP && e.key.keysym.sym == SDLK_y) || (e.type == SDL_CONTROLLERBUTTONUP && e.cbutton.button == SDL_CONTROLLER_BUTTON_Y)) {
            if (compare) { compare = 0; pa_apply(); dirty = 1; } }
        else if (tiles && m.ctl_wait && (e.type == SDL_CONTROLLERBUTTONDOWN || e.type == SDL_CONTROLLERAXISMOTION)) {
            if (m2_ctl_capture(&m, &m2b, &e)) dirty = 1; }
        else if (tiles && m.kb && e.type == SDL_TEXTINPUT) { menu2_text(&m, e.text.text); dirty = 1; }
        else if (e.type == SDL_KEYDOWN) key = e.key.keysym.sym;
        else if (e.type == SDL_CONTROLLERBUTTONDOWN) key = MENU_PAD(e.cbutton.button);
        else if (tiles && e.type == SDL_CONTROLLERAXISMOTION && (e.caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERLEFT || e.caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERRIGHT)) {



            int r = e.caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERRIGHT;
            key = menu_trigger_tab_dev((int)e.caxis.which, r, e.caxis.value, SDL_GetTicks());
        }
        else if (tiles && e.type == SDL_CONTROLLERAXISMOTION && e.caxis.axis == SDL_CONTROLLER_AXIS_LEFTX && SDL_GetTicks() - last_axis > 220) {
            if (e.caxis.value < -20000) { key = MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_LEFT); last_axis = SDL_GetTicks(); }
            if (e.caxis.value > 20000) { key = MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_RIGHT); last_axis = SDL_GetTicks(); }
        }
        else if (e.type == SDL_CONTROLLERAXISMOTION && e.caxis.axis == SDL_CONTROLLER_AXIS_LEFTY && SDL_GetTicks() - last_axis > 220) {
            if (e.caxis.value < -20000) { key = MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_UP); last_axis = SDL_GetTicks(); }
            if (e.caxis.value > 20000) { key = MENU_PAD(SDL_CONTROLLER_BUTTON_DPAD_DOWN); last_axis = SDL_GetTicks(); }
        }
        else if (e.type == SDL_WINDOWEVENT && (e.window.event == SDL_WINDOWEVENT_EXPOSED || e.window.event == SDL_WINDOWEVENT_SIZE_CHANGED)) dirty = 1;
        else if (e.type == SDL_JOYDEVICEADDED || e.type == SDL_JOYDEVICEREMOVED) { close_detached(); open_controller(); }
        if (key) {
            int hdm = m.hd;
            int vol = m.volume, fs = m.fullscreen, fp = m.fps, pf = m.filter, hq = m.hq, sur = m.surround, kept = m.snd_kept,
                hts = m.heights, ctr = m.centre, rrs = m.rears, nit = m.night, mus = m.music, voi = m.voice, sfx = m.sfx,
                mup = m.musicup, sup = m.sfxup, fil = m.fill, fad = m.fade, plc = m.place, rmp = m.room, rmd = m.roomdb;
            MenuState m0 = m;
            int closed = tiles ? menu2_input(&m, key) : menu_input(&m, key);
            if (closed) done = 1;
            {

                void menusnd_play(int kind);
                MenuState a = m0, z = m; a.thumb = z.thumb = NULL; a.confirm_at = z.confirm_at = 0;
                int changed = closed || memcmp(&a, &z, sizeof a) != 0;
                int yes = key == SDLK_RETURN || key == SDLK_KP_ENTER || key == MENU_PAD(SDL_CONTROLLER_BUTTON_A);
                int no = key == SDLK_ESCAPE || key == SDLK_BACKSPACE || key == MENU_PAD(SDL_CONTROLLER_BUTTON_B);
                if (no) menusnd_play(2); else if (yes && changed) menusnd_play(1); else if (changed) menusnd_play(0);
            }
            if (tiles && m.ctl_op) m2_ctl_op(&m, &m2b);
            if (tiles && m.cht_op) m2_cht_op(&m, &m2b);
            if (tiles && m.fop) m2_find_op(&m, &m2b);
            { static int kb_was; if (m.kb != kb_was) { kb_was = m.kb; if (m.kb) SDL_StartTextInput(); else SDL_StopTextInput(); } }
            if (m.slot_changed) menu_slot_refresh(&m);
            if (m.volume != vol) hostaudio_volume(m.volume);
            if (m.fps != fp) fps_show = m.fps;
            if (m.hq != hq) { void snd_set_hq(int on); snd_set_hq(m.hq); fprintf(stderr, "[audio] clearer sound %s (in-game menu)\n", m.hq ? "on" : "off"); }
            if (m.surround != sur) { void dpl2_set_mode(int m); dpl2_set_mode(m.surround); audio_reopen = 1;
                                     fprintf(stderr, "[audio] surround %s (in-game menu)\n", m.surround == 12 ? "7.1.4 height" : m.surround == 8 ? "7.1" : m.surround == 6 ? "5.1" : "off"); }
            { void sdsp_set(const char *k, double v);
              if (m.heights != hts) sdsp_set("LVL_HEIGHTS", m.heights); if (m.centre != ctr) sdsp_set("LVL_FC", m.centre);
              if (m.rears != rrs) sdsp_set("LVL_REARS", m.rears); if (m.night != nit) sdsp_set("NIGHT", m.night); }
            { void smix_set(int c, int p);
              if (m.music != mus && !(musicplay_music_slider && musicplay_music_slider(m.music))) smix_set(0, m.music); if (m.voice != voi) smix_set(1, m.voice); if (m.sfx != sfx) smix_set(2, m.sfx); }
            { void smix_up_set(int c, int p), dpl2_set_fill(int p), sdsp_set(const char *k, double v);
              if (m.musicup != mup) smix_up_set(0, m.musicup); if (m.sfxup != sup) smix_up_set(2, m.sfxup);
              if (m.fill != fil) dpl2_set_fill(m.fill); if (m.fade != fad) sdsp_set("FADE", m.fade); }
            if (m.place != plc) { int smix_spatial_set(int on); smix_spatial_set(m.place);
                                  fprintf(stderr, "[audio] sounds placed one by one %s (in-game menu)\n", m.place ? "on" : "off"); }
            if (m.room != rmp || m.roomdb != rmd) { void smix_room_set(int p), smix_roomdb_set(int d);
                                  smix_room_set(m.room); smix_roomdb_set(m.roomdb);
                                  fprintf(stderr, "[audio] room echo around you %d %%, echo level %+d dB (in-game menu)\n", m.room, m.roomdb); }
            if (m.snd_kept && !kept) { int game_env_set(const char *k, const char *v);
                                       int ok = game_env_set("AX_HQ", m.hq ? "1" : "default") == 0 &&
                                                game_env_set("SURROUND", m.surround == 12 ? "714" : m.surround == 8 ? "71" : m.surround == 6 ? "1" : "default") == 0;
                                       { char b[16]; snprintf(b, sizeof b, "%d", m.heights); ok &= game_env_set("LVL_HEIGHTS", m.heights ? b : "default") == 0;
                                         snprintf(b, sizeof b, "%d", m.centre); ok &= game_env_set("LVL_FC", m.centre ? b : "default") == 0;
                                         snprintf(b, sizeof b, "%d", m.rears); ok &= game_env_set("LVL_REARS", m.rears ? b : "default") == 0;
                                         ok &= game_env_set("NIGHT", m.night == 2 ? "strong" : m.night == 1 ? "light" : "default") == 0;
                                         snprintf(b, sizeof b, "%d", m.music); ok &= game_env_set("MUSIC_VOL", m.music != 100 ? b : "default") == 0;
                                         snprintf(b, sizeof b, "%d", m.voice); ok &= game_env_set("VOICE_VOL", m.voice != 100 ? b : "default") == 0;
                                         snprintf(b, sizeof b, "%d", m.sfx); ok &= game_env_set("SFX_VOL", m.sfx != 100 ? b : "default") == 0;
                                         snprintf(b, sizeof b, "%d", m.musicup); ok &= game_env_set("MUSIC_UP", m.musicup ? b : "default") == 0;
                                         snprintf(b, sizeof b, "%d", m.sfxup); ok &= game_env_set("SFX_UP", m.sfxup ? b : "default") == 0;
                                         snprintf(b, sizeof b, "%d", m.fill); ok &= game_env_set("FILL", m.fill ? b : "default") == 0;
                                         snprintf(b, sizeof b, "%d", m.fade); ok &= game_env_set("FADE", m.fade ? b : "default") == 0;
                                         ok &= game_env_set("SPATIAL", m.place ? "1" : "default") == 0;
                                         snprintf(b, sizeof b, "%d", m.room); ok &= game_env_set("ROOM_ECHO", m.room ? b : "default") == 0;
                                         snprintf(b, sizeof b, "%d", m.roomdb); ok &= game_env_set("ROOM_ECHO_DB", m.roomdb ? b : "default") == 0; }
                                       if (!ok) m.snd_kept = 0;
                                       fprintf(stderr, "[audio] sound settings %s for this game (env.json)\n", ok ? "kept" : "could NOT be kept"); }
            if (memcmp(m.pic, pa_val, sizeof m.pic) && !m.pic_auto) { memcpy(pa_val, m.pic, sizeof m.pic); pa_apply(); }
            if (m.pic_live != (pa_live_on > 0) || m.pic_str != pa_str) {
                if (m.pic_live && !(pa_live_on > 0)) memset(&pa_live, 0, sizeof pa_live);
                if (m.pic_str != pa_str) for (int i = 0; i < PA_N; i++) pa_live.cur[i] = pa_live.cur[i] * m.pic_str / (pa_str ? pa_str : 100);
                pa_live_on = m.pic_live; pa_str = m.pic_str; pa_apply();
                fprintf(stderr, "[picture] Auto while playing: %s, strength %d %% (in-game menu)\n", pa_live_on ? "on" : "off", pa_str); }
            if (m.pic_auto == 1) {
                m.pic_auto = 2; pa_auto_done = 0; pa_auto_req = 1;
                if (inpic) gpu_present_again();
                if (pa_auto_done) memcpy(m.pic, pa_val, sizeof m.pic);
                else { pa_auto_req = 0; m.pic_auto = 0; fprintf(stderr, "[picture] Auto: no picture to measure (the menu's own window)\n"); }
            }
            if (m.pic_kept == 1) { int game_env_set(const char *k, const char *v); int ok = 1; char b[16];
                for (int i = 0; i < PA_N; i++) { snprintf(b, sizeof b, "%d", m.pic[i]); ok &= game_env_set(pa_env[i], m.pic[i] ? b : "default") == 0; }
                ok &= game_env_set("PIC_AUTO", m.pic_live ? "live" : "default") == 0;
                snprintf(b, sizeof b, "%d", m.pic_str); ok &= game_env_set("PIC_AUTO_STRENGTH", m.pic_str != 100 ? b : "default") == 0;
                ok &= game_env_set("BAR_GLOW", m.bar_glow ? "default" : "0") == 0;
                m.pic_kept = ok ? 2 : 0;
                fprintf(stderr, "[picture] picture settings %s for this game (env.json)\n", ok ? "kept" : "could NOT be kept"); }
            if (m.bar_glow != (bg_on > 0)) { bg_on = m.bar_glow; bgs.have = 0; bgs.top = bgs.bot = 0;
                fprintf(stderr, "[picture] glow in the black bars: %s (in-game menu)\n", bg_on ? "on" : "off"); }
            if (m.filter != pf) { pf_mode = m.filter; fprintf(stderr, "[filter] picture filter: %s (in-game menu)\n", pf_label[pf_mode]); }
            if (m.hd != hdm) { int got = hdtex_mode_set(m.hd); if (got >= 0) m.hd = got; else m.hd = hdm;
                               snprintf(m.hd_label, sizeof m.hd_label, "%s", hdtex_mode_name(m.hd));
                               fprintf(stderr, "[hdtex] HD textures: %s (in-game menu)\n", m.hd_label); }
            if (m.fullscreen != fs) { fullscreen = m.fullscreen; SDL_SetWindowFullscreen(win, fullscreen ? SDL_WINDOW_FULLSCREEN_DESKTOP : 0);
                                      if (mw) SDL_RaiseWindow(mw); }
            dirty = 1;
        }
    }
    if (compare) pa_apply();
    if (tiles) { m2_keep_fval = m.fval; m2_keep_find = m.tab == TAB_CHEATS && m.find; }
    if (inpic) { menu_in_picture(0); menu_mode = 0; gpu_present_again(); gx_ctx_borrow(0); }
    if (tiles) { for (int s = 0; s < 13; s++) { free(m2_thumbs[s]); m2_thumbs[s] = 0; } free(menu_pic); menu_pic = 0; m2_mem_free(&m2b); }
    if (canvas) SDL_FreeSurface(canvas);
    if (mw) SDL_DestroyWindow(mw);
    SDL_RaiseWindow(win);
    menu_active = 0;
    gpu_pause_ok = 0;
    { extern unsigned long long g_menusnd_played; fprintf(stderr, "[menu] closed%s%s%s%s (harp sounds so far: %llu)\n", m.quit ? " - quit" : "", m.shot ? " - screenshot" : "", m.mark ? " - mark" : "", m.clip ? " - clip" : "", g_menusnd_played); }
    { extern volatile unsigned g_menu_pauses; g_menu_pauses++; }
    if (m.quit) { platform_quit(); }
    { void hostaudio_hold(int on); hostaudio_hold(0); }
    if (audio_dev) SDL_PauseAudioDevice(audio_dev, 0);
    host_clock_hold(0);
    if (m.shot) shot_req = 1;
    if (m.mark) do_mark(0);
    if (m.clip) do_clip();
    if (m.thumb) SDL_FreeSurface(m.thumb);
    if (m.st_save) { g_state_slot = m.st_save; state_save_slot(m.st_save); }
    if (m.st_load) { if (m.st_load > 1 && m.st_load <= 11) g_state_slot = m.st_load - 1; state_load_slot(m.st_load - 1); }
    if (m.st_undo) { int state_undo_save(void); state_undo_save(); }
    if (m.st_load || m.st_save || m.st_undo) qp_undo = 0;
    if (m.qact) {
        extern unsigned g_vi_fields; void state_quick_save(void); int state_quick_undo(void); void state_restart(void);
        fprintf(stderr, "[menu] quick panel: %s\n", m.qact == QR_UNDO ? "undo" : m.qact == QR_RESTART ? "restart" : m.qact == QR_QSAVE ? "quick save" :
                m.qact == QR_QLOAD ? "quick load" : m.qact == QR_AUTO1 ? "load Auto 1" : m.qact == QR_AUTO2 ? "load Auto 2" : m.qact == QR_REWIND ? "rewind" : m.qact == QR_DISC ? "change disc" : "back to the game");
        switch (m.qact) {
        case QR_UNDO: if (qp_undo == 2) state_quick_undo(); else state_load_slot(0); qp_undo = 0; break;
        case QR_RESTART: state_restart(); qp_undo = 1; break;
        case QR_QSAVE: state_quick_save(); qp_undo = 2; break;
        case QR_QLOAD: state_load_slot(14); qp_undo = 1; break;
        case QR_AUTO1: case QR_AUTO2: state_load_slot(m.qact == QR_AUTO1 ? 11 : 12); qp_undo = 1; break;
        case QR_REWIND: { void state_rewind_load(int); int s = m.qrw_sel < 0 || m.qrw_sel >= m.qrw_n ? 0 : m.qrw_sel;
                          fprintf(stderr, "[menu] rewind: %ld s of play back\n", m.qrw_ago[s]); state_rewind_load(m.qrw_idx[s]); qp_undo = 1; break; }
        case QR_DISC: { void state_disc_change(void); state_disc_change(); break; }
        default: qp_hand_on(&qps, g_vi_fields); break;
        }
    }
}


static int vs_auto;
static double vs_refresh_ms = 1000.0 / 60;
extern unsigned long long g_vsync_nowait_frames, g_vsync_switches;

int vsync_mode(const char *vs, int hidden_window) {
    if (hidden_window) return 0;
    if (!vs || !*vs) return -1;
    return atoi(vs) ? 1 : 0;
}








typedef struct { int off, hist, fast, need, since_on, switches; } VsyncAuto;
int vsync_auto_step(VsyncAuto *s, double block_ms, double wait_ms, double frame_ms, double refresh_ms) {
    if (!s->need) s->need = 120;
    if (!s->off) {
        int bound = block_ms > 0.15 * refresh_ms && wait_ms > 0.15 * refresh_ms;
        s->hist = ((s->hist << 1) | bound) & 0xFF;
        s->since_on++;
        if (__builtin_popcount((unsigned)s->hist) >= 3) {
            s->off = 1; s->hist = 0; s->fast = 0; s->switches++;
            if (s->switches > 1 && s->since_on < 600) { s->need *= 2; if (s->need > 3600) s->need = 3600; }
        }
    } else {
        s->fast = frame_ms <= refresh_ms * 1.1 ? s->fast + 1 : 0;
        if (s->fast >= s->need) { s->off = 0; s->since_on = 0; s->hist = 0; s->switches++; }
    }
    return s->off;
}







static void pic_thumb(const unsigned char *px, int tw, int th, unsigned char *out, int *pw, int *ph) {
    int ow = 200, oh = ow * th / tw; if (oh > 150) { oh = 150; ow = oh * tw / th; }
    if (ow < 1) ow = 1; if (oh < 1) oh = 1;
    for (int y = 0; y < oh; y++)
        for (int x = 0; x < ow; x++) {
            int x0 = x * tw / ow, x1 = (x + 1) * tw / ow, y0 = y * th / oh, y1 = (y + 1) * th / oh, n = 0;
            unsigned r = 0, g = 0, b = 0;
            for (int yy = y0; yy < y1; yy++) for (int xx = x0; xx < x1; xx++) {
                const unsigned char *q = px + 4 * ((size_t)(th - 1 - yy) * tw + xx); r += q[0]; g += q[1]; b += q[2]; n++; }
            unsigned char *o = out + 3 * (y * ow + x); if (!n) n = 1;
            o[0] = (unsigned char)(r / n); o[1] = (unsigned char)(g / n); o[2] = (unsigned char)(b / n);
        }
    *pw = ow; *ph = oh;
}



enum { OVL_FPS, OVL_SAVING, OVL_HD, OVL_HOLD, OVL_JUMP, OVL_BLACK, OVL_TBAR, OVL_TTXT, OVL_TBTN, OVL_COUNT, OVL_MENU, OVL_SONG  , OVL_N };
#include "count_font.inc"
enum { COUNT_W = 620, COUNT_H = CF_H, COUNT_RUNS = 8192 };
static void ovl_place(int kind, int ww, int wh, int w, int h, int r[4]) {
    int k = wh >= 1400 ? 2 : 1;
    r[2] = w * k; r[3] = h * k;
    switch (kind) {
    case OVL_FPS:    r[0] = 8; r[1] = 8; break;
    case OVL_SAVING: r[0] = ww - 8 - r[2]; r[1] = wh - 8 - r[3]; break;
    case OVL_HD:     r[0] = ww - 8 - r[2]; r[1] = 8; break;
    case OVL_SONG:   r[0] = ww - 14 * k - r[2]; r[1] = 40 * k; break;
    case OVL_BLACK:  r[0] = 0; r[1] = 0; r[2] = ww; r[3] = wh; break;
    case OVL_TBAR:   r[0] = 0; r[1] = 0; r[2] = ww; r[3] = (int)(TB_H * tb_scale + 0.5); break;
    case OVL_TTXT:   r[2] = (int)(w * tb_scale + 0.5); r[3] = (int)(h * tb_scale + 0.5); r[0] = 0; r[1] = 0; break;
    case OVL_TBTN:   r[2] = (int)(w * tb_scale + 0.5); r[3] = (int)(h * tb_scale + 0.5); r[0] = ww - r[2]; r[1] = 0; break;
    case OVL_JUMP:   r[2] = w * k * 2; r[3] = h * k * 2; if (r[2] > ww * 9 / 10) { r[2] = ww * 9 / 10; r[3] = r[2] * h / w; }
                     r[0] = (ww - r[2]) / 2; r[1] = (wh - r[3]) / 2; break;
    case OVL_COUNT:  r[3] = wh * 45 / 100; r[2] = r[3] * w / h; r[0] = (ww - r[2]) / 2; r[1] = (wh - r[3]) / 2; break;
    case OVL_MENU:
        if (menu_mode == 1) { r[0] = 0; r[1] = 0; r[2] = ww; r[3] = wh; break; }
        if (menu_mode == 2) { r[3] = wh; r[2] = (int)((double)w * wh / h + 0.5); r[0] = ww - r[2]; r[1] = 0; break; }
        {
        double f = ww * 0.94 / w < wh * 0.94 / h ? ww * 0.94 / w : wh * 0.94 / h;
        if (f > k) f = k;
        r[2] = (int)(w * f); r[3] = (int)(h * f); r[0] = (ww - r[2]) / 2; r[1] = (wh - r[3]) / 2; break; }
    default:         r[0] = (ww - r[2]) / 2; r[1] = 16; break;
    }
}




static void disc_draw(const unsigned char *src, int sn, double ang, unsigned *dst, int stride, int n) {
    double c = cos(ang), s = sin(ang), r = n / 2.0;
    for (int y = 0; y < n; y++)
        for (int x = 0; x < n; x++) {
            double dx = x + 0.5 - r, dy = y + 0.5 - r, d2 = dx * dx + dy * dy;
            if (d2 > r * r) continue;
            unsigned pr, pg, pb, pa;
            if (src) {
                pr = pg = pb = pa = 0;
                for (int k = 0; k < 4; k++) {
                    double ex = dx + (k & 1 ? 0.25 : -0.25), ey = dy + (k & 2 ? 0.25 : -0.25);
                    double u = (c * ex + s * ey) / r, v = (-s * ex + c * ey) / r;
                    int sx = (int)((u * 0.5 + 0.5) * sn), sy = (int)((v * 0.5 + 0.5) * sn);
                    if (sx < 0) sx = 0; if (sx >= sn) sx = sn - 1; if (sy < 0) sy = 0; if (sy >= sn) sy = sn - 1;
                    const unsigned char *q = src + 4 * (sy * sn + sx);
                    pr += q[0] * q[3]; pg += q[1] * q[3]; pb += q[2] * q[3]; pa += q[3];
                }
                if (pa) { pr /= pa; pg /= pa; pb /= pa; }
                pa /= 4;
            } else {
                double rr = sqrt(d2) / r, a = atan2(dy, dx) - ang;
                a -= 6.283185307179586 * floor(a / 6.283185307179586);
                if (rr < 0.16) continue;
                unsigned g = rr < 0.32 ? 120 : a < 0.7 ? 235 : 175;
                pr = pg = pb = g; pa = 255;
            }
            if (!pa) continue;
            unsigned *o = dst + y * stride + x, bg = *o;
            unsigned br = bg & 255, bgc = bg >> 8 & 255, bb = bg >> 16 & 255;
            pr = (pr * pa + br * (255 - pa)) / 255; pg = (pg * pa + bgc * (255 - pa)) / 255; pb = (pb * pa + bb * (255 - pa)) / 255;
            *o = 0xFF000000u | pb << 16 | pg << 8 | pr;
        }
}


static Uint32 tbar_flag(void) {
    const char *e = getenv("TITLE_BAR");
    tb_on = !(e && !strcmp(e, "windows")) && !(getenv("HIDDENWINDOW") && atoi(getenv("HIDDENWINDOW")));
    return tb_on ? SDL_WINDOW_BORDERLESS : 0;
}
static SDL_HitTestResult SDLCALL tbar_hittest(SDL_Window *w, const SDL_Point *pt, void *data) {
    (void)data; int W, H; SDL_GetWindowSize(w, &W, &H);
    int full = fullscreen || (SDL_GetWindowFlags(w) & SDL_WINDOW_FULLSCREEN);
    switch (tbar_hit(&tbs, pt->x, pt->y, W, H, full)) {
    case TBH_DRAG: return SDL_HITTEST_DRAGGABLE;
    case TBH_L: return SDL_HITTEST_RESIZE_LEFT;   case TBH_R: return SDL_HITTEST_RESIZE_RIGHT;
    case TBH_B: return SDL_HITTEST_RESIZE_BOTTOM; case TBH_BL: return SDL_HITTEST_RESIZE_BOTTOMLEFT;
    case TBH_BR: return SDL_HITTEST_RESIZE_BOTTOMRIGHT; case TBH_TL: return SDL_HITTEST_RESIZE_TOPLEFT;
    default: return SDL_HITTEST_NORMAL;
    }
}


typedef struct { int kind, w, h; unsigned ver; const Uint32 *px; const short *runs; int nruns; } Ovl;

enum { OVL_MAXPX = 300 * 48 };
static Uint32 ovl_small[OVL_COUNT][OVL_MAXPX], ovl_menu_px[MENU2_W * MENU2_MAXH];
static Uint32 ovl_count_px[COUNT_W * COUNT_H]; static short ovl_count_runs[3 * COUNT_RUNS]; static int ovl_count_nruns;
enum { SONG_W = 400, SONG_H = 92 };
static Uint32 ovl_song_px[SONG_W * SONG_H]; static short ovl_song_runs[3 * SONG_H];
static Uint32 *const ovl_px[OVL_N] = {ovl_small[0], ovl_small[1], ovl_small[2], ovl_small[3], ovl_small[4], ovl_small[5], ovl_small[6], ovl_small[7], ovl_small[8], ovl_count_px, ovl_menu_px, ovl_song_px};
static unsigned ovl_ver[OVL_N];
static int menu_inpic;
static size_t ovl_cap(int K) { return K == OVL_MENU ? (size_t)MENU2_W * MENU2_MAXH : K == OVL_COUNT ? (size_t)COUNT_W * COUNT_H : K == OVL_SONG ? (size_t)SONG_W * SONG_H : OVL_MAXPX; }
static void menu_in_picture(const SDL_Surface *canvas) {
    if (!canvas) { menu_inpic = 0; return; }
    for (int y = 0; y < MENU_H; y++) {
        const Uint32 *row = (const Uint32 *)((const Uint8 *)canvas->pixels + y * canvas->pitch);
        for (int x = 0; x < MENU_W; x++) { Uint32 q = row[x]; ovl_menu_px[y * MENU_W + x] = 0xFF000000u | (q & 0x0000FF00u) | (q >> 16 & 0xFF) | (q & 0xFF) << 16; }
    }
    menu_mode = 0; menu_ow = MENU_W; menu_oh = MENU_H;
    ovl_ver[OVL_MENU]++; menu_inpic = 1;
}
static void m2_show(const MenuState *m, const M2Bg *b) {
    if (!m2_canvas) return;
    int bar = m->tab == TAB_PICTURE;
    MC c = {m2_canvas, bar ? MENU2_SIDE : m2_cw, m2_ch};
    menu2_draw(&c, m, b);
    memcpy(ovl_menu_px, m2_canvas, (size_t)c.w * c.h * 4);
    menu_mode = bar ? 2 : 1; menu_ow = c.w; menu_oh = c.h;
    ovl_ver[OVL_MENU]++; menu_inpic = 1;
}


static void tbar_paint_btns(int maxd) {
    Uint32 *px = ovl_px[OVL_TBTN]; const int W = 3 * TB_BTN_W, H = TB_H; const Uint32 BG = 0xFF161a1cu, INK = 0xFFe0e0e0u;
    for (int i = 0; i < W * H; i++) px[i] = BG;
    for (int b = 0; b < 3; b++) {
        int x0 = b * TB_BTN_W, hov = tb_hover == (b == 0 ? TBH_MIN : b == 1 ? TBH_MAX : TBH_CLOSE);
        if (hov) for (int y = 0; y < H; y++) for (int x = 0; x < TB_BTN_W; x++) px[y * W + x0 + x] = b == 2 ? 0xFF2311e8u : 0xFF3a3f42u;
        int cx = x0 + TB_BTN_W / 2, cy = H / 2;
#define PUT(X, Y) do { int X_ = (X), Y_ = (Y); if (X_ >= 0 && X_ < W && Y_ >= 0 && Y_ < H) px[Y_ * W + X_] = INK; } while (0)
        if (b == 0) for (int x = -5; x <= 5; x++) PUT(cx + x, cy);
        if (b == 1) { int s = maxd ? 4 : 5, dx = maxd ? -1 : 0, dy = maxd ? 1 : 0;
            for (int k = -s; k <= s; k++) { PUT(cx + dx + k, cy + dy - s); PUT(cx + dx + k, cy + dy + s); PUT(cx + dx - s, cy + dy + k); PUT(cx + dx + s, cy + dy + k); }
            if (maxd) for (int k = -s; k <= s; k++) { if (k > -s + 2 || 1) PUT(cx + 2 + k, cy - 2 - s); PUT(cx + 2 + s, cy - 2 + k); } }
        if (b == 2) for (int k = -5; k <= 5; k++) { PUT(cx + k, cy + k); PUT(cx + k, cy - k); PUT(cx + k + 1, cy + k); PUT(cx + k + 1, cy - k); }
#undef PUT
    }
    ovl_ver[OVL_TBTN]++;
}
static void ovl_paint(int K, int w, int h, Uint32 bg, int tx, int ty, const char *t, Uint32 rgb, int bar) {
    SDL_Surface *s = w * h <= OVL_MAXPX ? SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ABGR8888) : 0;
    if (!s) return;
    SDL_FillRect(s, 0, bg);
    if (bar > 0) { SDL_Rect r = {0, 20, bar, 4}; SDL_FillRect(s, &r, 0xFF7ad2ffu); }
    menu_text(s, tx, ty, t, rgb, 1);
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            Uint32 q = ((Uint32 *)((Uint8 *)s->pixels + y * s->pitch))[x];
            ovl_px[K][y * w + x] = (q & 0xFF00FF00u) | (q >> 16 & 0xFF) | (q & 0xFF) << 16;
        }
    SDL_FreeSurface(s);
    ovl_ver[K]++;
}

enum { SAVE_DISC_N = 128 };
static const unsigned char *save_disc(void) {
    static int tried; static unsigned char *px;
    if (tried) return px;
    tried = 1;
    const char *p = getenv("SAVE_ICON");
    FILE *f = p && *p ? fopen(p, "rb") : 0;
    if (!f) return 0;
    unsigned char h[8]; static unsigned char buf[SAVE_DISC_N * SAVE_DISC_N * 4];
    if (fread(h, 1, 8, f) == 8 && !memcmp(h, "SDI1", 4) && (h[4] | h[5] << 8) == SAVE_DISC_N && (h[6] | h[7] << 8) == SAVE_DISC_N &&
        fread(buf, 1, sizeof buf, f) == sizeof buf) px = buf;
    else fprintf(stderr, "[sdl] save icon %s not usable - the generic disc is shown\n", p);
    fclose(f);
    return px;
}




static void count_paint(int secs) {
    char t[16]; snprintf(t, sizeof t, "%d", secs > 99 ? 99 : secs < 0 ? 0 : secs);
    int nd = (int)strlen(t), tw = 0;
    for (int k = 0; k < nd; k++) tw += cf_w[t[k] - '0'];
    int ox = (COUNT_W - tw) / 2, nr = 0;
    if (ox < 0) ox = 0;
    for (size_t i = 0; i < (size_t)COUNT_W * COUNT_H; i++) ovl_count_px[i] = 0xFF000000u;
    for (int k = 0; k < nd; k++) {
        int d = t[k] - '0';
        for (int q = cf_off[d]; q < cf_off[d + 1]; q++) {
            int y = cf_runs[4 * q], x0 = ox + cf_runs[4 * q + 1], x1 = ox + cf_runs[4 * q + 2];
            Uint32 col = cf_runs[4 * q + 3] ? 0xFF3C3CFFu : 0xFF000070u;
            if (y >= COUNT_H || x0 >= COUNT_W) continue;
            if (x1 > COUNT_W) x1 = COUNT_W;
            for (int x = x0; x < x1; x++) ovl_count_px[y * COUNT_W + x] = col;
            if (nr < COUNT_RUNS) { ovl_count_runs[3 * nr] = (short)y; ovl_count_runs[3 * nr + 1] = (short)x0; ovl_count_runs[3 * nr + 2] = (short)x1; nr++; }
        }
        ox += cf_w[d];
    }
    ovl_count_nruns = nr;
}





static SDL_mutex *song_mu;
static unsigned char *song_cov; static int song_cov_w, song_cov_h, song_cov_for = -1, song_cov_want = -1; static volatile int song_cov_ver;
static int song_cov_read(void *arg) {
    int i = (int)(intptr_t)arg, w = 0, h = 0; const char *p = musicplay_cover ? musicplay_cover(i) : "";
    unsigned char *t = p && p[0] ? m2_mem_decode(p, 160, 160, &w, &h) : 0;
    SDL_LockMutex(song_mu);
    if (song_cov_want == i) { free(song_cov); song_cov = t; song_cov_w = w; song_cov_h = h; song_cov_for = i; song_cov_ver++; t = 0; }
    SDL_UnlockMutex(song_mu);
    free(t);
    return 0;
}
#include "songcard.inc"
static void song_card_paint(int i) {
    SDL_LockMutex(song_mu);
    int have = song_cov && song_cov_for == i;
    songcard_draw(ovl_song_px, musicplay_title(i), musicplay_game(i), have ? song_cov : 0, song_cov_w, song_cov_h);
    SDL_UnlockMutex(song_mu);
    ovl_ver[OVL_SONG]++;
}
static int song_card(Ovl *o, int ww, int wh) {
    static int shown = -2, off = -1, ver_seen; static Uint32 t0;
    if (off < 0) { const char *e = getenv("NOW_PLAYING_CARD"); off = e && e[0] == '0'; }
    if (!song_mu && !off) song_mu = SDL_CreateMutex();
    if (off || !song_mu || !musicplay_count || !musicplay_current || !musicplay_mine || musicplay_count() <= 0) return 0;
    int cur = musicplay_mine() ? musicplay_current() : -1; Uint32 now = SDL_GetTicks();
    if (cur != shown) {
        shown = cur; t0 = 0;
        if (cur >= 0 && !menu_inpic) {
            SDL_LockMutex(song_mu); int have = song_cov_for == cur; song_cov_want = cur; SDL_UnlockMutex(song_mu);
            if (!have) { SDL_Thread *th = SDL_CreateThread(song_cov_read, "song cover", (void *)(intptr_t)cur); if (th) SDL_DetachThread(th); }
            ver_seen = song_cov_ver; song_card_paint(cur); t0 = now ? now : 1;
        }
    }
    if (!t0 || menu_inpic) { if (menu_inpic) t0 = 0; return 0; }
    if (ver_seen != song_cov_ver) { ver_seen = song_cov_ver; song_card_paint(shown); }
    int k = wh >= 1400 ? 2 : 1, sh = songcard_shown(now - t0);
    if (!sh || ww < (SONG_W + 28) * k || wh < (SONG_H + 60) * k) { if (!sh) t0 = 0; return 0; }
    int nr = songcard_runs(ovl_song_runs, sh);
    if (!nr) return 0;
    *o = (Ovl){OVL_SONG, SONG_W, SONG_H, ovl_ver[OVL_SONG], ovl_song_px, ovl_song_runs, nr};
    return 1;
}
static int ovl_collect(Ovl *o) {
    int n = 0;
    {

        extern volatile int g_state_card_warn; static int seen;
        if (g_state_card_warn != seen) { seen = g_state_card_warn;
            snprintf(hd_label, sizeof hd_label, "Older than your card save - backed up");
            hd_label_until = SDL_GetTicks() + 6000; if (!hd_label_until) hd_label_until = 1; }
        extern volatile int g_state_card_back; static int seen_back;
        if (g_state_card_back != seen_back) { seen_back = g_state_card_back;
            snprintf(hd_label, sizeof hd_label, "Card set back - newer card backed up");
            hd_label_until = SDL_GetTicks() + 6000; if (!hd_label_until) hd_label_until = 1; }
    }
#define OVL_ADD(K, W, H) if (ovl_ver[K]) o[n++] = (Ovl){K, W, H, ovl_ver[K], ovl_px[K], 0, 0}
    {


        int rr_jump_ff(void) __attribute__((weak)), rr_jump_percent(void) __attribute__((weak)), rr_jump_secs_left(void) __attribute__((weak));





        static int wait_on;
        extern volatile long g_jump_preroll_left;
        if (g_jump_preroll_left > 0) {
            if (!ovl_ver[OVL_BLACK]) { for (int i = 0; i < 4; i++) ovl_px[OVL_BLACK][i] = 0xFF000000u; ovl_ver[OVL_BLACK] = 1; }
            o[n++] = (Ovl){OVL_BLACK, 2, 2, ovl_ver[OVL_BLACK], ovl_px[OVL_BLACK], 0, 0};
        }
        if (rr_jump_ff && rr_jump_ff()) {
            static int pshown = -1; int p = rr_jump_percent(); if (p > 99) p = 99;
            if (p != pshown) { pshown = p; char t[64]; snprintf(t, sizeof t, "Please wait for the game to start");
                               ovl_paint(OVL_JUMP, 300, 24, 0xFF000000u, 8, 3, t, 0xffd27a, p * 3); }
            if (!ovl_ver[OVL_BLACK]) { for (int i = 0; i < 4; i++) ovl_px[OVL_BLACK][i] = 0xFF000000u; ovl_ver[OVL_BLACK] = 1; }
            if (!wait_on) { wait_on = 1; extern unsigned g_vi_fields; fprintf(stderr, "[jump] wait screen on at VI field %u (the window is black: \"Please wait for the game to start\")\n", g_vi_fields); }
            o[n++] = (Ovl){OVL_BLACK, 2, 2, ovl_ver[OVL_BLACK], ovl_px[OVL_BLACK], 0, 0};
            OVL_ADD(OVL_JUMP, 300, 24);
        } else if (wait_on == 1) { wait_on = 2; extern unsigned g_vi_fields; fprintf(stderr, "[jump] wait screen off at VI field %u (the game's picture is back)\n", g_vi_fields); }
        int sl = rr_jump_secs_left ? rr_jump_secs_left() : 0;
        if (sl > 0) {
            static int cshown = -1;
            if (sl != cshown) { cshown = sl; count_paint(sl); ovl_ver[OVL_COUNT]++; }
            o[n++] = (Ovl){OVL_COUNT, COUNT_W, COUNT_H, ovl_ver[OVL_COUNT], ovl_count_px, ovl_count_runs, ovl_count_nruns};
        }
    }
    if (fps_show < 0) fps_show = getenv("SHOW_FPS") && atoi(getenv("SHOW_FPS"));
    {   int sd_meter_on(void); double sd_last_short_ms(void);
        int meter = sd_meter_on();
        if (fps_show || meter) {
            static int shown = -1, dshown = -1;
            int d = meter ? (int)(sd_last_short_ms() / 10 + 0.5) * 10 : 0, w = meter ? 236 : 96;
            if (shown != fps_now || dshown != d) {
                shown = fps_now; dshown = d; char t[48];
                if (meter) snprintf(t, sizeof t, "%d fps  sound -%d ms/s", fps_now, d); else snprintf(t, sizeof t, "%d fps", fps_now);
                ovl_paint(OVL_FPS, w, 24, 0xFF000000u, 6, 3, t, meter ? (d <= 40 ? 0x7cf0a0 : d <= 150 ? 0xffd27a : 0xff8a80)
                                                              : fps_now >= 55 ? 0x7cf0a0 : fps_now >= 40 ? 0xffd27a : 0xff8a80, 0);
            }
            OVL_ADD(OVL_FPS, w, 24);
        }
    }
    {

        static Uint32 until; Uint32 now = SDL_GetTicks();
        if (__atomic_load_n(&g_state_saving, __ATOMIC_SEQ_CST)) until = now + 1500;
        if (until && (Sint32)(until - now) > 0) {
            ovl_paint(OVL_SAVING, 140, 40, 0xFF201830u, 50, 11, "Saving...", 0x7ad2ff, 0);
            disc_draw(save_disc(), SAVE_DISC_N, now * 0.0063, (unsigned *)ovl_px[OVL_SAVING] + 2 * 140 + 6, 140, 36);
            OVL_ADD(OVL_SAVING, 140, 40);
        } else until = 0;
    }
    { const char *snd_switch_note(int *seq); static int seen; int q; const char *t = snd_switch_note(&q);
      if (q != seen) { seen = q; snprintf(hd_label, sizeof hd_label, "%s", t); hd_label_until = SDL_GetTicks() + 2500; if (!hd_label_until) hd_label_until = 1; } }
    if (hd_label_until && (Sint32)(hd_label_until - SDL_GetTicks()) > 0) {
        static char lshown[64];
        if (strcmp(lshown, hd_label)) { snprintf(lshown, sizeof lshown, "%s", hd_label); ovl_paint(OVL_HD, 300, 24, 0xFF201830u, 8, 3, lshown, 0xffd27a, 0); }
        OVL_ADD(OVL_HD, 300, 24);
    } else hd_label_until = 0;
    if (hold_pct >= 12) {
        static int hshown = -1; int q = hold_pct / 5 * 5;
        if (q != hshown) { hshown = q; ovl_paint(OVL_HOLD, 200, 24, 0xFF201830u, 6, 2, "Hold Start: pause menu", 0xffffff, 2 * q); }
        OVL_ADD(OVL_HOLD, 200, 24);
    }
    { int ww_ = 0, wh_ = 0; if (win) { SDL_GetWindowSize(win, &ww_, &wh_); ww_ = (int)(ww_ * tb_scale); wh_ = (int)(wh_ * tb_scale); } if (song_card(&o[n], ww_, wh_)) n++; }
    if (menu_inpic) OVL_ADD(OVL_MENU, menu_ow, menu_oh);

    if (tb_on > 0 && !fullscreen && tbar_tick(&tbs, SDL_GetTicks())) {
        static char tshown[256]; static int hshown = -1, mshown = -1;
        const char *tt = win ? SDL_GetWindowTitle(win) : GAME_TITLE; int maxd = win && (tb_maxed || (SDL_GetWindowFlags(win) & SDL_WINDOW_MAXIMIZED)) ? 1 : 0;
        const Uint32 BG = 0xFF161a1cu;
        if (!ovl_ver[OVL_TBAR]) { for (int i = 0; i < 4; i++) ovl_px[OVL_TBAR][i] = BG; ovl_ver[OVL_TBAR] = 1; }
        if (strcmp(tshown, tt ? tt : "")) { snprintf(tshown, sizeof tshown, "%s", tt ? tt : ""); ovl_paint(OVL_TTXT, 480, TB_H, 0xFF1c1a16u, 12, 9, tshown, 0xe9dcc5, 0); }
        if (tb_hover != hshown || maxd != mshown) { hshown = tb_hover; mshown = maxd; tbar_paint_btns(maxd); }
        o[n++] = (Ovl){OVL_TBAR, 2, 2, ovl_ver[OVL_TBAR], ovl_px[OVL_TBAR], 0, 0};
        OVL_ADD(OVL_TTXT, 480, TB_H);
        OVL_ADD(OVL_TBTN, 3 * TB_BTN_W, TB_H);
    }
#undef OVL_ADD
    return n;
}





long hdtex_write_jpg(const char *path, int w, int h, const unsigned char *rgb, int quality);
static void shot_save(const unsigned char *px, int w, int h) {
    const char *fmt = getenv("SCREENSHOT_FORMAT"); int jpg = fmt && !strcmp(fmt, "jpg");
    const char *dir = getenv("SCREENSHOT_DIR"); char p[1024]; time_t tt = time(0); struct tm *lt = localtime(&tt);
    char stamp[32]; strftime(stamp, sizeof stamp, "%Y%m%d_%H%M%S", lt);
    for (int k = 1; k < 100; k++) {
        char sfx[8] = ""; if (k > 1) snprintf(sfx, sizeof sfx, "_%d", k);
        snprintf(p, sizeof p, "%s%sshot_%s%s.%s", dir && *dir ? dir : "", dir && *dir ? "/" : "", stamp, sfx, jpg ? "jpg" : "bmp");
        FILE *t = fopen(p, "rb"); if (!t) break; fclose(t);
    }
    int ok = 0;
    if (jpg) {
        unsigned char *rgb = w > 0 && h > 0 ? malloc((size_t)w * h * 3) : 0;
        if (rgb) {
            for (int y = 0; y < h; y++) { const unsigned char *s = px + (size_t)(h - 1 - y) * w * 4; unsigned char *d = rgb + (size_t)y * w * 3;
                for (int x = 0; x < w; x++) { d[3 * x] = s[4 * x]; d[3 * x + 1] = s[4 * x + 1]; d[3 * x + 2] = s[4 * x + 2]; } }
            ok = hdtex_write_jpg(p, w, h, rgb, 92) > 0;
            free(rgb);
        }
    } else {
        SDL_Surface *s = w > 0 && h > 0 ? SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ABGR8888) : 0;
        if (!s) { shot_done = 2; return; }
        for (int y = 0; y < h; y++) memcpy((Uint8 *)s->pixels + y * s->pitch, px + (size_t)(h - 1 - y) * w * 4, (size_t)w * 4);
        ok = SDL_SaveBMP(s, p) == 0;
        SDL_FreeSurface(s);
    }
    fprintf(stderr, "[shot] screenshot %s: %s (%dx%d)\n", ok ? "saved" : "FAILED", p, w, h);
    snprintf(hd_label, sizeof hd_label, ok ? "Screenshot saved (game card: Saves)" : "Screenshot failed");
    hd_label_until = SDL_GetTicks() + 2500; if (!hd_label_until) hd_label_until = 1;
    shot_done = ok ? 1 : 2;

}




static GLuint bg_tex, bg_fbo; static unsigned bg_built = ~0u; static int bg_w, bg_h, bg_px, bg_py, bg_okb;
static void gl_bar_glow(GLuint src, int dx, int dy, int dw, int dh, int ww, int wh, int out[6]) {
    (void)ww; (void)wh;
    if (dw <= 0 || dh <= 0) return;
    if (bg_built != bgs.ver) {
        static unsigned char img[(BG_W + 2 * BG_MAXPAD) * (BG_H + 2 * BG_MAXPAD) * 4];
        bg_built = bgs.ver;
        bg_okb = bg_build(&bgs, dw, dh, bg_reach, bg_sat, img, (int)sizeof img, &bg_w, &bg_h, &bg_px, &bg_py);
        if (bg_okb) {
            if (!bg_tex) { glGenTextures(1, &bg_tex); glGenFramebuffers(1, &bg_fbo); }
            glBindTexture(GL_TEXTURE_2D, bg_tex);
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, bg_w, bg_h, 0, GL_RGBA, GL_UNSIGNED_BYTE, img);
            glBindFramebuffer(GL_READ_FRAMEBUFFER, bg_fbo);
            glFramebufferTexture2D(GL_READ_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, bg_tex, 0);
        }
    }
    if (!bg_okb) { glBindFramebuffer(GL_READ_FRAMEBUFFER, src); return; }
    float sx = (float)dw / BG_W, sy = (float)dh / BG_H;
    int cy0 = dy + (int)lroundf(bgs.bot * sy), cy1 = dy + dh - (int)lroundf(bgs.top * sy);
    int X0 = dx - (int)lroundf(bg_px * sx), X1 = dx + dw + (int)lroundf(bg_px * sx);
    int Y0 = cy0 - (int)lroundf(bg_py * sy), Y1 = cy1 + (int)lroundf(bg_py * sy);
    glBindFramebuffer(GL_READ_FRAMEBUFFER, bg_fbo);
    glBlitFramebuffer(0, bg_h, bg_w, 0, X0, Y0, X1, Y1, GL_COLOR_BUFFER_BIT, GL_LINEAR);
    { static int dbg = -1, n; if (dbg < 0) dbg = getenv("BAR_GLOW_DEBUG") != NULL;
      if (dbg && n++ % 60 == 0) fprintf(stderr, "[barglow] window %dx%d, picture %d,%d %dx%d (bottom-up), glow %d,%d..%d,%d, image %dx%d margin %d/%d, bands %d/%d\n",
                                        ww, wh, dx, dy, dw, dh, X0, Y0, X1, Y1, bg_w, bg_h, bg_px, bg_py, bgs.top, bgs.bot); }
    glBindFramebuffer(GL_READ_FRAMEBUFFER, src);
    out[0] = bg_bands > 0 && (bgs.top || bgs.bot); out[1] = X0; out[2] = Y0; out[3] = X1; out[4] = Y1; out[5] = 0;
}
static void gl_bar_bands(int dx, int dy, int dw, int dh, const int p[6]) {
    float sy = (float)dh / BG_H; int Y0 = p[2], Y1 = p[4]; (void)dw;
    glBindFramebuffer(GL_READ_FRAMEBUFFER, bg_fbo);

    if (bgs.top > 1) { int a = dy + dh - (int)lroundf((bgs.top - 1) * sy), b = dy + dh;

        float r0 = (float)(Y1 - b) * bg_h / (Y1 - Y0), r1 = (float)(Y1 - a) * bg_h / (Y1 - Y0);
        glBlitFramebuffer(0, (int)lroundf(r1), bg_w, (int)lroundf(r0), p[1], a, p[3], b, GL_COLOR_BUFFER_BIT, GL_LINEAR); }
    if (bgs.bot > 1) { int a = dy, b = dy + (int)lroundf((bgs.bot - 1) * sy);
        float r0 = (float)(Y1 - b) * bg_h / (Y1 - Y0), r1 = (float)(Y1 - a) * bg_h / (Y1 - Y0);
        glBlitFramebuffer(0, (int)lroundf(r1), bg_w, (int)lroundf(r0), p[1], a, p[3], b, GL_COLOR_BUFFER_BIT, GL_LINEAR); }
}
static void present(unsigned fbo, int w, int h) {
    int ww, wh;
    SDL_GL_GetDrawableSize(win, &ww, &wh);
    int scale = w / 640;

    void render_xfb_view(int ww, int wh, int *xw, int *xh, int d[4]);
    int xw, xh, d[4]; render_xfb_view(ww, wh, &xw, &xh, d);
    int vis_h = xh * scale, dx = d[0], dy = d[1], dw = d[2], dh = d[3];
    glBindFramebuffer(GL_READ_FRAMEBUFFER, fbo);
    glBindFramebuffer(GL_DRAW_FRAMEBUFFER, 0);
    glDisable(GL_SCISSOR_TEST);
    glColorMask(1, 1, 1, 1);
    glClearColor(0, 0, 0, 1);
    glClear(GL_COLOR_BUFFER_BIT);
    if (pf_mode < 0) {
        pf_mode = pf_parse(getenv("PICTURE_FILTER")); pf_str = pf_strength_parse(getenv("FILTER_STRENGTH"));
        if (pf_mode) fprintf(stderr, "[filter] picture filter: %s (strength %.1f)\n", pf_label[pf_mode], pf_str);
    }
    pa_load();
    if (menu_bg_req) {
        int cw = xw * scale; unsigned char *px = cw > 0 && vis_h > 0 ? malloc((size_t)cw * vis_h * 4) : 0;
        if (px) { glPixelStorei(GL_PACK_ALIGNMENT, 4); glReadPixels(0, h - vis_h, cw, vis_h, GL_RGBA, GL_UNSIGNED_BYTE, px); }
        int dd[4] = {dx, dy, dw, dh}; menu_bg_take(px, cw, vis_h, dd, ww, wh); free(px);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, fbo);
    }
    if (pa_auto_req) {
        int cw = xw * scale; unsigned char *px = cw > 0 && vis_h > 0 ? malloc((size_t)cw * vis_h * 4) : 0;
        if (px) { glPixelStorei(GL_PACK_ALIGNMENT, 4); glReadPixels(0, h - vis_h, cw, vis_h, GL_RGBA, GL_UNSIGNED_BYTE, px);
                  pa_auto_from(px, cw, vis_h); free(px); }
        glBindFramebuffer(GL_READ_FRAMEBUFFER, fbo);
        pa_auto_req = 0; pa_auto_done = 1;
    }
    pa_live_load();
    if ((pa_live_on > 0 && !menu_active) || bg_active()) gl_live_tick(fbo, 0, h - vis_h, xw * scale, vis_h);
    int bgb[6] = {0}; if (bg_active()) gl_bar_glow(fbo, dx, dy, dw, dh, ww, wh, bgb);
    { int fe = pf_effective();
      pf_drawn = fe && pf_draw(&pfx, fe, pf_str, pf_adjv, fbo, 0, h - vis_h, xw * scale, vis_h, 0, dx, dy, dw, dh); }
    if (!pf_drawn) glBlitFramebuffer(0, h - vis_h, xw * scale, h, dx, dy, dx + dw, dy + dh, GL_COLOR_BUFFER_BIT, GL_LINEAR);
    if (bgb[0]) gl_bar_bands(dx, dy, dw, dh, bgb);

    { static Uint32 t0; static int n; Uint32 now = SDL_GetTicks(); n++;
      if (!t0) t0 = now;
      if (now - t0 >= 1000) { fps_now = (int)(n * 1000 / (now - t0)); n = 0; t0 = now; } }
    {
        { int pw = 0, ph = 0; SDL_GetWindowSize(win, &pw, &ph); tb_scale = pw > 0 ? (float)ww / pw : 1; }
        Ovl ov[OVL_N]; int no = ovl_collect(ov);
        static GLuint otex[OVL_N], ofbo[OVL_N]; static unsigned over[OVL_N];
        for (int i = 0; i < no; i++) {
            const Ovl *o = &ov[i]; int K = o->kind, r[4];
            if (!otex[K]) { glGenTextures(1, &otex[K]); glGenFramebuffers(1, &ofbo[K]); }
            if (over[K] != o->ver) {
                over[K] = o->ver;
                glBindTexture(GL_TEXTURE_2D, otex[K]);
                glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, o->w, o->h, 0, GL_RGBA, GL_UNSIGNED_BYTE, o->px);
                glBindFramebuffer(GL_READ_FRAMEBUFFER, ofbo[K]);
                glFramebufferTexture2D(GL_READ_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, otex[K], 0);
            }
            ovl_place(K, ww, wh, o->w, o->h, r);
            glBindFramebuffer(GL_READ_FRAMEBUFFER, ofbo[K]);
            if (o->runs) {
                for (int q = 0; q < o->nruns; q++) {
                    int y = o->runs[3 * q], x0 = o->runs[3 * q + 1], x1 = o->runs[3 * q + 2];
                    int X0 = r[0] + x0 * r[2] / o->w, X1 = r[0] + x1 * r[2] / o->w, d0 = r[1] + y * r[3] / o->h, d1 = r[1] + (y + 1) * r[3] / o->h;
                    if (X1 > X0 && d1 > d0) glBlitFramebuffer(x0, y, x1, y + 1, X0, wh - d1, X1, wh - d0, GL_COLOR_BUFFER_BIT, GL_NEAREST);
                }
            } else
            glBlitFramebuffer(0, o->h, o->w, 0, r[0], wh - r[1] - r[3], r[0] + r[2], wh - r[1], GL_COLOR_BUFFER_BIT, K == OVL_MENU ? GL_LINEAR : GL_NEAREST);
        }
    }
    if (thumb_req && !thumb_ready) {
        int rx = dx, ry = dy, tw = dw, th = dh;
        if (pf_drawn) { rx = 0; ry = 0; tw = pfx.tw; th = pfx.th; }
        unsigned char *px = tw > 0 && th > 0 ? malloc((size_t)tw * th * 4) : 0;
        if (px) {
            glBindFramebuffer(GL_READ_FRAMEBUFFER, pf_drawn ? pfx.fbo : 0);
            glPixelStorei(GL_PACK_ALIGNMENT, 4);
            glReadPixels(rx, ry, tw, th, GL_RGBA, GL_UNSIGNED_BYTE, px);
            pic_thumb(px, tw, th, thumb_rgb, &thumb_w, &thumb_h); free(px);
        }
        thumb_ready = 1;
    }
    if (shot_req) {
        shot_req = 0;
        int rx = dx, ry = dy;
        if (pf_drawn) { rx = 0; ry = 0; dw = pfx.tw; dh = pfx.th; }
        unsigned char *px = dw > 0 && dh > 0 ? malloc((size_t)dw * dh * 4) : 0;
        if (px) {
            glBindFramebuffer(GL_READ_FRAMEBUFFER, pf_drawn ? pfx.fbo : 0);
            glPixelStorei(GL_PACK_ALIGNMENT, 4);
            glReadPixels(rx, ry, dw, dh, GL_RGBA, GL_UNSIGNED_BYTE, px);
            shot_save(px, dw, dh); free(px);
        } else shot_done = 2;
    }
    if (vs_auto) {
        extern double g_gx_wait_s, g_gx_pe_wait_s;
        static VsyncAuto va; static Uint64 t_prev; static double wait_prev, block_prev; static int cur_off;
        double pf = (double)SDL_GetPerformanceFrequency() / 1000.0; Uint64 t0 = SDL_GetPerformanceCounter();
        double wsum = g_gx_wait_s + g_gx_pe_wait_s;
        double w = (wsum - wait_prev) * 1000.0; wait_prev = wsum;
        int off = vsync_auto_step(&va, block_prev, w, t_prev ? (double)(t0 - t_prev) / pf : 1000.0, vs_refresh_ms);
        t_prev = t0;
        if (off != cur_off) {
            SDL_GL_SetSwapInterval(off ? 0 : vs_auto);
            cur_off = off;
            if (g_vsync_switches++ < 6) fprintf(stderr, "[sdl] vsync: %s\n", off ? "frames are late and the game waits for them - shown "
                                                "without waiting for the monitor (adaptive by Sentinel)" : "the game keeps up again - waiting for the monitor");
        }
        if (off) g_vsync_nowait_frames++;
        SDL_GL_SwapWindow(win);
        block_prev = (double)(SDL_GetPerformanceCounter() - t0) / pf;
    } else
    SDL_GL_SwapWindow(win);
    glBindFramebuffer(GL_FRAMEBUFFER, fbo);
    { int gx_on_worker(void); if (!gx_on_worker()) platform_poll(); }
}

#include "vk_window.inc"
static void *getproc(const char *n) { return SDL_GL_GetProcAddress(n); }


static int sdl_make_current(int on) { if (!on) glFlush(); return SDL_GL_MakeCurrent(win, on ? glctx : NULL); }
static int sdl_shared_bind(int on) { return SDL_GL_MakeCurrent(win2, on ? glctx2 : NULL); }





typedef int16_t s16;
int hostaudio_push(const s16 *lr, int frames, int rate); void hostaudio_pull(s16 *out, int frames); void hostaudio_reset(int rate);
void hostaudio_pullx(s16 *out, s16 *x, int frames); void sdsp_side_gain(s16 *x, int count);



static void side_add(s16 *o, const s16 *x, int frames, int ch) {
    for (int i = 0; i < frames; i++, o += ch, x += 12) {
        int hl = (x[8] + x[10]) * 23170 >> 15, hr = (x[9] + x[11]) * 23170 >> 15;
        int v[8] = {x[0] + hl, x[1] + hr, x[2], 0, x[4], x[5], x[6], x[7]};
        if (ch == 6) { v[4] += x[6]; v[5] += x[7]; }
        for (int c = 0; c < ch && c < 8; c++) { int w = o[c] + v[c]; o[c] = (s16)(w > 32767 ? 32767 : w < -32768 ? -32768 : w); }
    }
}
static SDL_AudioDeviceID audio_dev; static int audio_rate, audio_failed, audio_ch = 2;
void dpl2_decode_n(const s16 *lr, int frames, s16 *out, int rate, int ch); void dpl2_reset(int rate); int dpl2_mode(void);
static void SDLCALL audio_cb(void *ud, Uint8 *stream, int len) {
    (void)ud;
    void sdsp_stereo(s16 *lr, int frames, int rate); void sdsp_levels(s16 *out, int frames, int ch, int rate);
    int sdsp_headphones(void); void sdsp_binaural(const s16 *in8, int frames, s16 *out2, int rate);
    if (audio_ch == 2 && sdsp_headphones()) {
        static s16 st2[2 * 2048], s8[8 * 2048], x2[12 * 2048]; int frames = len / 4;
        for (int done = 0; done < frames;) {
            int n = frames - done > 2048 ? 2048 : frames - done;
            hostaudio_pullx(st2, x2, n); sdsp_stereo(st2, n, audio_rate); sdsp_side_gain(x2, 12 * n);
            dpl2_decode_n(st2, n, s8, audio_rate, 8); side_add(s8, x2, n, 8); sdsp_levels(s8, n, 8, audio_rate);
            sdsp_binaural(s8, n, (s16 *)stream + 2 * done, audio_rate);
            done += n;
        }
        return;
    }
    if (audio_ch != 6 && audio_ch != 8) { hostaudio_pull((s16 *)stream, len / 4);
        sdsp_stereo((s16 *)stream, len / 4, audio_rate); sdsp_levels((s16 *)stream, len / 4, 2, audio_rate); return; }

    static s16 st[2 * 4096], xs[12 * 4096]; int frames = len / (2 * audio_ch);
    for (int done = 0; done < frames;) {
        int n = frames - done > 4096 ? 4096 : frames - done;
        hostaudio_pullx(st, xs, n); sdsp_stereo(st, n, audio_rate); sdsp_side_gain(xs, 12 * n);
        dpl2_decode_n(st, n, (s16 *)stream + audio_ch * done, audio_rate, audio_ch);
        side_add((s16 *)stream + audio_ch * done, xs, n, audio_ch);
        sdsp_levels((s16 *)stream + audio_ch * done, n, audio_ch, audio_rate);
        done += n;
    }
}
static void audio_out(const s16 *lr, int frames, int rate) {
    extern int g_turbo;
    if (audio_failed || g_turbo > 1) return;
    if ((!audio_dev && !spatial_running()) || rate != audio_rate || audio_reopen) {
        audio_reopen = 0;
        if (audio_dev) { SDL_CloseAudioDevice(audio_dev); audio_dev = 0; }
        spatial_stop();
        int sdsp_headphones(void);
        if (dpl2_mode() == 12 && !sdsp_headphones()) {
            hostaudio_reset(rate);
            if (spatial_start(rate) == 0) { audio_rate = rate; audio_ch = 12; hostaudio_push(lr, frames, rate); return; }
        }
        if (!SDL_WasInit(SDL_INIT_AUDIO) && SDL_InitSubSystem(SDL_INIT_AUDIO) != 0) {
            fprintf(stderr, "[sdl] audio init failed: %s\n", SDL_GetError()); audio_failed = 1; return;
        }
        SDL_AudioSpec want = {0}, have;
        int mode = dpl2_mode(); if (mode == 12) mode = 8; if (sdsp_headphones()) mode = 0;

        want.freq = rate; want.format = AUDIO_S16SYS; want.channels = mode ? mode : 2; want.samples = 512; want.callback = audio_cb;
        hostaudio_reset(rate); dpl2_reset(rate);

        audio_dev = SDL_OpenAudioDevice(NULL, 0, &want, &have, mode ? SDL_AUDIO_ALLOW_CHANNELS_CHANGE : 0);
        if (!audio_dev) { fprintf(stderr, "[sdl] no audio device: %s\n", SDL_GetError()); audio_failed = 1; return; }
        if (mode && have.channels != want.channels) {
            int got = have.channels, use = got >= mode ? mode : got >= 6 ? 6 : 2;
            SDL_CloseAudioDevice(audio_dev); want.channels = use;
            audio_dev = SDL_OpenAudioDevice(NULL, 0, &want, &have, 0);
            if (!audio_dev) { fprintf(stderr, "[sdl] no audio device: %s\n", SDL_GetError()); audio_failed = 1; return; }
            if (use < mode) fprintf(stderr, "[sdl] %s asked for, but the sound device has %d channels - playing %s\n",
                                    mode == 8 ? "7.1" : "5.1", got, use == 6 ? "5.1" : "stereo");
        }
        audio_ch = (want.channels == 6 || want.channels == 8) && have.channels == want.channels ? want.channels : 2;
        audio_rate = rate;
        SDL_PauseAudioDevice(audio_dev, 0);
        fprintf(stderr, "[sdl] audio: %d Hz %s, %s (callback, fade on shortage)\n", have.freq,
                audio_ch == 8 ? "7.1 surround (Pro Logic II decode)" : audio_ch == 6 ? "5.1 surround (Pro Logic II decode)" : "stereo", "Windows' default sound device");
    }
    hostaudio_push(lr, frames, rate);
}


int platform_init(void) {
    SDL_SetMainReady();
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");
    if (musicplay_count) musicplay_count();
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_GAMECONTROLLER | SDL_INIT_JOYSTICK | SDL_INIT_EVENTS) != 0) {
        fprintf(stderr, "[sdl] init failed: %s\n", SDL_GetError());
        return -1;
    }
    if (getenv("VKPROBE") && atoi(getenv("VKPROBE"))) { int rc = vk_probe(); fflush(stderr); exit(rc ? 3 : 0); }
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);
    SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);
    int render_widescreen(void);

    int disp = getenv("DISPLAY_INDEX") ? atoi(getenv("DISPLAY_INDEX")) - 1 : 0;
    if (disp < 0 || disp >= SDL_GetNumVideoDisplays()) disp = 0;
    int use_vk = 0;
#ifdef SENTINEL_VK

    if (getenv("RENDERER") && !strcmp(getenv("RENDERER"), "vulkan")) {
        win = SDL_CreateWindow(GAME_TITLE, SDL_WINDOWPOS_CENTERED_DISPLAY(disp), SDL_WINDOWPOS_CENTERED_DISPLAY(disp), 1280,
                               render_widescreen() ? 720 : 960, SDL_WINDOW_VULKAN | SDL_WINDOW_RESIZABLE | SDL_WINDOW_ALLOW_HIGHDPI | tbar_flag() |
                               (getenv("HIDDENWINDOW") && atoi(getenv("HIDDENWINDOW")) ? SDL_WINDOW_HIDDEN : 0));
        if (!win) fprintf(stderr, "[vk] no Vulkan window: %s\n", SDL_GetError());
        if (win && vkw_init(getenv("HIDDENWINDOW") && atoi(getenv("HIDDENWINDOW"))) == 0) use_vk = 1;
        else {
            fprintf(stderr, "[sdl] Vulkan renderer not available on this PC - using OpenGL\n");
            if (win) SDL_DestroyWindow(win);
            win = NULL;
        }
    }
    if (!use_vk)
#endif
    win = SDL_CreateWindow(GAME_TITLE, SDL_WINDOWPOS_CENTERED_DISPLAY(disp), SDL_WINDOWPOS_CENTERED_DISPLAY(disp), 1280,
                           render_widescreen() ? 720 : 960,
                           SDL_WINDOW_OPENGL | SDL_WINDOW_RESIZABLE | SDL_WINDOW_ALLOW_HIGHDPI | tbar_flag() |
                           (getenv("HIDDENWINDOW") && atoi(getenv("HIDDENWINDOW")) ? SDL_WINDOW_HIDDEN : 0));

    if (!win) { fprintf(stderr, "[sdl] window failed: %s\n", SDL_GetError()); return -1; }
    if (tb_on > 0 && SDL_SetWindowHitTest(win, tbar_hittest, NULL) != 0) {
        fprintf(stderr, "[window] own title strip not possible here (%s) - the normal title bar\n", SDL_GetError());
        SDL_SetWindowBordered(win, SDL_TRUE); tb_on = 0;
    } else if (tb_on > 0) fprintf(stderr, "[window] auto-hide title strip (mouse to the top edge; TITLE_BAR=windows for the normal bar)\n");
    fprintf(stderr, "[window] system title bar: %s\n", SDL_GetWindowFlags(win) & SDL_WINDOW_BORDERLESS ? "none" : "shown");



    if (!(SDL_GetWindowFlags(win) & SDL_WINDOW_HIDDEN)) {
        SDL_SetHint(SDL_HINT_FORCE_RAISEWINDOW, "1");
        SDL_RaiseWindow(win);
        fprintf(stderr, "[window] raised in front of the app\n");
    }
    if (getenv("FULLSCREEN") && atoi(getenv("FULLSCREEN"))) { fullscreen = 1; SDL_SetWindowFullscreen(win, SDL_WINDOW_FULLSCREEN_DESKTOP); }
    if (!use_vk) {
    glctx = SDL_GL_CreateContext(win);
    if (!glctx) { fprintf(stderr, "[sdl] OpenGL 3.3 context failed: %s\n", SDL_GetError()); return -1; }




    {
        int want = vsync_mode(getenv("VSYNC"), getenv("HIDDENWINDOW") && atoi(getenv("HIDDENWINDOW")));
        if (want == -1 && SDL_GL_SetSwapInterval(-1) != 0) want = 1;
        if (want != -1) SDL_GL_SetSwapInterval(want);
        if (!getenv("VSYNC") || !*getenv("VSYNC")) {
            vs_auto = want ? want : 0;
            SDL_DisplayMode dm; if (SDL_GetWindowDisplayMode(win, &dm) == 0 && dm.refresh_rate > 0) vs_refresh_ms = 1000.0 / dm.refresh_rate;
        }
        fprintf(stderr, "[sdl] vsync %s%s\n", want == -1 ? "adaptive" : want ? "on" : "off",
                vs_auto ? " (late frames shown without waiting - adaptive by Sentinel)" : "");
    }
    if (gl_load(getproc)) {




        const char *rn = fn_glGetString ? (const char *)fn_glGetString(GL_RENDERER) : NULL;
        const char *vn = fn_glGetString ? (const char *)fn_glGetString(GL_VERSION) : NULL;
        const char *vd = fn_glGetString ? (const char *)fn_glGetString(GL_VENDOR) : NULL;
        fprintf(stderr, "[sdl] missing OpenGL functions: the driver gave OpenGL %s (%s / %s), 3.3 is needed\n",
                vn ? vn : "?", rn ? rn : "?", vd ? vd : "?");
        char msg[700];
        snprintf(msg, sizeof msg, "The graphics driver did not provide OpenGL 3.3.\n\nWindows gave: OpenGL %s (%s, %s).\n\n"
                 "This usually means the graphics card driver is not active (it crashed, is updating, or Windows "
                 "is using \"Microsoft Basic Display Adapter\").\nRestart the PC; if it keeps happening, reinstall "
                 "the graphics driver (Device Manager > Display adapters).", vn ? vn : "?", rn ? rn : "?", vd ? vd : "?");
        SDL_GL_DeleteContext(glctx); glctx = NULL;
        SDL_DestroyWindow(win); win = NULL;
        if (!(getenv("HIDDENWINDOW") && atoi(getenv("HIDDENWINDOW")))) {
            char cap[240]; snprintf(cap, sizeof cap, "%s - graphics driver", GAME_TITLE);
            SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, cap, msg, NULL);
        }
        return -2;
    }



    if (!getenv("GL_NOSHARED")) {
        win2 = SDL_CreateWindow("sentinel-shaders", 0, 0, 1, 1, SDL_WINDOW_OPENGL | SDL_WINDOW_HIDDEN);
        if (win2) {
            SDL_GL_SetAttribute(SDL_GL_SHARE_WITH_CURRENT_CONTEXT, 1);
            glctx2 = SDL_GL_CreateContext(win2);
            SDL_GL_SetAttribute(SDL_GL_SHARE_WITH_CURRENT_CONTEXT, 0);
            SDL_GL_MakeCurrent(win, glctx);
            if (glctx2) { SDL_GL_MakeCurrent(win2, NULL); SDL_GL_MakeCurrent(win, glctx); g_gl_shared_bind = sdl_shared_bind; }
            else fprintf(stderr, "[sdl] no shared context for the shader compile thread: %s\n", SDL_GetError());
        }
    }
    fprintf(stderr, "[sdl] window ready: %s / %s\n", (const char *)glGetString(GL_RENDERER), (const char *)glGetString(GL_VERSION));
    {
        char brand[49] = "?";
#if defined(__x86_64__) || defined(__i386__)
        unsigned r[12];
        for (unsigned i = 0; i < 3; i++)
            __asm__ volatile("cpuid" : "=a"(r[4*i]), "=b"(r[4*i+1]), "=c"(r[4*i+2]), "=d"(r[4*i+3]) : "a"(0x80000002u + i), "c"(0));
        memcpy(brand, r, 48); brand[48] = 0;
#endif
        const char *b = brand; while (*b == ' ') b++;
        fprintf(stderr, "[sys] CPU %s, %d logical cores, %d MB RAM | GPU %s (%s), driver GL %s\n", b, SDL_GetCPUCount(),
                SDL_GetSystemRAM(), (const char *)glGetString(GL_RENDERER), (const char *)glGetString(GL_VENDOR),
                (const char *)glGetString(GL_VERSION));
    }
    }
#ifdef SENTINEL_VK
    if (use_vk) fprintf(stderr, "[sdl] window ready: Vulkan, %s | [sys] %d logical cores, %d MB RAM\n", g_vk.props.deviceName,
                        SDL_GetCPUCount(), SDL_GetSystemRAM());
#endif
    load_controls();
    {   /* community mappings (SDL_GameControllerDB, zlib licence) for pads SDL doesn't know: next to the exe */
        char *base = SDL_GetBasePath(); char path[1024];
        snprintf(path, sizeof path, "%sgamecontrollerdb.txt", base ? base : "");
        int nm = SDL_GameControllerAddMappingsFromFile(path);
        fprintf(stderr, "[input] %s: %d mappings\n", path, nm);
        if (base) SDL_free(base);
    }
    open_controller();
    render_use_gpu();
    if (!use_vk) { render_gl_present = present; g_gl_make_current = sdl_make_current; }
    { extern void (*g_platform_audio)(const s16 *, int, int); if (!getenv("NOAUDIO")) g_platform_audio = audio_out; }
    update_pad();
    return 0;
}
void platform_thumb_request(void) { thumb_ready = 0; thumb_w = thumb_h = 0; thumb_req = win != 0; }
int platform_thumb_pending(void) { return thumb_req && !thumb_ready; }
int platform_thumb_get(unsigned char *rgb, int max, int *w, int *h) {
    if (!thumb_ready || !thumb_w || 3 * thumb_w * thumb_h > max) return 0;
    memcpy(rgb, thumb_rgb, 3 * thumb_w * thumb_h); *w = thumb_w; *h = thumb_h; thumb_req = 0;
    return 1;
}

void platform_audio_reset(void) {
    void hostaudio_reset(int rate); int hostaudio_rate(void);
    if (audio_dev) SDL_PauseAudioDevice(audio_dev, 1);
    spatial_pause(1);
    hostaudio_reset(hostaudio_rate());
    if (audio_dev) SDL_PauseAudioDevice(audio_dev, 0);
    spatial_pause(0);
}
#else
void platform_audio_reset(void) { void hostaudio_reset(int rate); int hostaudio_rate(void); hostaudio_reset(hostaudio_rate()); }
void platform_thumb_request(void) {}
int platform_thumb_pending(void) { return 0; }
int platform_thumb_get(unsigned char *rgb, int max, int *w, int *h) { (void)rgb; (void)max; (void)w; (void)h; return 0; }
#endif
