






















enum { ACT_A, ACT_B, ACT_X, ACT_Y, ACT_Z, ACT_L, ACT_R, ACT_START, ACT_DU, ACT_DD, ACT_DL, ACT_DR,
       ACT_SU, ACT_SD, ACT_SL, ACT_SR, ACT_CU, ACT_CD, ACT_CL, ACT_CR, ACT_N };
static const char *act_names[ACT_N] = {"A", "B", "X", "Y", "Z", "L", "R", "Start", "DpadUp", "DpadDown", "DpadLeft",
                                       "DpadRight", "StickUp", "StickDown", "StickLeft", "StickRight", "CUp", "CDown",
                                       "CLeft", "CRight"};
static SDL_Scancode keymap[ACT_N] = {
    SDL_SCANCODE_SPACE, SDL_SCANCODE_LSHIFT, SDL_SCANCODE_R, SDL_SCANCODE_F, SDL_SCANCODE_Q, SDL_SCANCODE_LCTRL,
    SDL_SCANCODE_E, SDL_SCANCODE_RETURN, SDL_SCANCODE_1, SDL_SCANCODE_2, SDL_SCANCODE_3, SDL_SCANCODE_4,
    SDL_SCANCODE_W, SDL_SCANCODE_S, SDL_SCANCODE_A, SDL_SCANCODE_D, SDL_SCANCODE_UP, SDL_SCANCODE_DOWN,
    SDL_SCANCODE_LEFT, SDL_SCANCODE_RIGHT};


#define PB_N 12
#define PAD_NONE (-1)
#define PAD_AXIS(a) (-2 - (a))
#define PAD_IS_AXIS(v) ((v) <= -2)
#define PAD_AXIS_OF(v) (-2 - (v))

static int padmap_p[4][PB_N] = {{
    SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_Y,
    SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, PAD_AXIS(SDL_CONTROLLER_AXIS_TRIGGERLEFT), PAD_AXIS(SDL_CONTROLLER_AXIS_TRIGGERRIGHT),
    SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_CONTROLLER_BUTTON_DPAD_DOWN,
    SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT}};
#define padmap (padmap_p[0])
static const uint16_t pb_bits[PB_N] = {PADB_A, PADB_B, PADB_X, PADB_Y, PADB_Z, PADB_L, PADB_R, PADB_START,
                                       PADB_DU, PADB_DD, PADB_DL, PADB_DR};


static int padmap_gc[PB_N] = {
    SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_Y,
    SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, PAD_AXIS(SDL_CONTROLLER_AXIS_TRIGGERLEFT), PAD_AXIS(SDL_CONTROLLER_AXIS_TRIGGERRIGHT),
    SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_CONTROLLER_BUTTON_DPAD_DOWN,
    SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT};

static const int padmap_std[PB_N] = {
    SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_Y,
    SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, PAD_AXIS(SDL_CONTROLLER_AXIS_TRIGGERLEFT), PAD_AXIS(SDL_CONTROLLER_AXIS_TRIGGERRIGHT),
    SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_CONTROLLER_BUTTON_DPAD_DOWN,
    SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT};
static const int padmap_gc_std[PB_N] = {
    SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_Y,
    SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, PAD_AXIS(SDL_CONTROLLER_AXIS_TRIGGERLEFT), PAD_AXIS(SDL_CONTROLLER_AXIS_TRIGGERRIGHT),
    SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_CONTROLLER_BUTTON_DPAD_DOWN,
    SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT};
static int pad_is_gc[4];
static int name_is_gamecube(const char *n) {
    if (!n) return 0;
    for (const char *p = n; *p; p++) if (!SDL_strncasecmp(p, "gamecube", 8) || !SDL_strncasecmp(p, "game cube", 9)) return 1;
    return 0;
}



#define HOT_N 3

static unsigned g_qp_key = PADB_START;
static const char *qp_key_name(unsigned k) { return k == PADB_START ? "start" : k == PADB_X ? "x" : k == PADB_Y ? "y" : "off"; }
#define HOT_FOLLOW_START (-100)
static const char *hot_names[HOT_N] = {"Mark", "MarkSound", "Pause"};
static int hotmap[2][HOT_N] = {{SDL_CONTROLLER_BUTTON_BACK, PAD_NONE, HOT_FOLLOW_START}, {PAD_NONE, PAD_NONE, HOT_FOLLOW_START}};
static int *layout_of(int pl) { return pad_is_gc[pl & 3] ? padmap_gc : padmap_p[pl & 3]; }
static int hot_button(int pl, int h) {
    int v = hotmap[pad_is_gc[pl & 3] ? 1 : 0][h];
    if (v == HOT_FOLLOW_START) { v = layout_of(pl)[ACT_START]; if (PAD_IS_AXIS(v)) v = PAD_NONE; }
    return v;
}


#define KH_N 6
enum { KH_SHIFT = 1, KH_CTRL = 2, KH_ALT = 4 };
static const char *keyhot_names[KH_N] = {"HdCycle", "HdToggle", "HdPackAi", "HdPack", "HdAi", "HdOff"};
static struct { SDL_Scancode sc; int mods; } keyhot[KH_N] = {{SDL_SCANCODE_T, 0}, {SDL_SCANCODE_Y, 0}, {SDL_SCANCODE_5, 0},
                                                             {SDL_SCANCODE_6, 0}, {SDL_SCANCODE_7, 0}, {SDL_SCANCODE_8, 0}};
static void trim(char **s);
static int keyhot_parse(const char *v, SDL_Scancode *sc, int *mods) {
    char b[64]; snprintf(b, sizeof b, "%s", v); *mods = 0;
    if (!SDL_strcasecmp(b, "none")) { *sc = SDL_SCANCODE_UNKNOWN; return 1; }
    char *p = b, *plus;
    while ((plus = strchr(p, '+')) && plus[1]) {
        *plus = 0; char *m = p; trim(&m);
        if (!SDL_strcasecmp(m, "shift")) *mods |= KH_SHIFT; else if (!SDL_strcasecmp(m, "ctrl")) *mods |= KH_CTRL;
        else if (!SDL_strcasecmp(m, "alt")) *mods |= KH_ALT; else return 0;
        p = plus + 1;
    }
    trim(&p);
    *sc = SDL_GetScancodeFromName(p);
    return *sc != SDL_SCANCODE_UNKNOWN;
}
static int keyhot_mods_of(SDL_Keymod m) { return (m & KMOD_SHIFT ? KH_SHIFT : 0) | (m & KMOD_CTRL ? KH_CTRL : 0) | (m & KMOD_ALT ? KH_ALT : 0); }
static void keyhot_str(int h, char *out, size_t n) {
    if (keyhot[h].sc == SDL_SCANCODE_UNKNOWN) { snprintf(out, n, "none"); return; }
    snprintf(out, n, "%s%s%s%s", keyhot[h].mods & KH_SHIFT ? "Shift+" : "", keyhot[h].mods & KH_CTRL ? "Ctrl+" : "",
             keyhot[h].mods & KH_ALT ? "Alt+" : "", SDL_GetScancodeName(keyhot[h].sc));
}
static int stick_main_p[4];
static int deadzone_p[4] = {7000, 7000, 7000, 7000};
#define stick_main (stick_main_p[0])
#define deadzone (deadzone_p[0])
static int own_p[4];
static int keyboard_player;

static void trim(char **s) {
    while (isspace((unsigned char)**s)) (*s)++;
    for (char *e = *s + strlen(*s); e > *s && isspace((unsigned char)e[-1]); ) *--e = 0;
}

static const char *pad_str(int v) {
    return v == PAD_NONE ? "none" : v == HOT_FOLLOW_START ? "start" : PAD_IS_AXIS(v)
        ? SDL_GameControllerGetStringForAxis((SDL_GameControllerAxis)PAD_AXIS_OF(v))
        : SDL_GameControllerGetStringForButton((SDL_GameControllerButton)v);
}
static void write_hot_gc(FILE *f) {
    fprintf(f, "Quick panel = %s\n", qp_key_name(g_qp_key));
    for (int h = 0; h < HOT_N; h++) fprintf(f, "Pad %s = %s\n", hot_names[h], pad_str(hotmap[0][h]));
    for (int i = 0; i < PB_N; i++) fprintf(f, "GC Pad %s = %s\n", act_names[i], pad_str(padmap_gc[i]));
    for (int h = 0; h < HOT_N; h++) fprintf(f, "GC Pad %s = %s\n", hot_names[h], pad_str(hotmap[1][h]));
    for (int h = 0; h < KH_N; h++) { char b[64]; keyhot_str(h, b, sizeof b); fprintf(f, "Shortcut %s = %s\n", keyhot_names[h], b); }
}
static void write_default_controls(const char *path) {
    FILE *f = fopen(path, "w");
    if (!f) return;
    fprintf(f, "# Game controls. The Sentinel window's Controls page writes these for you; by hand: edit and restart.\n"
               "# Keyboard: GameCube action = key (SDL names: Space, Left Shift, Return, A..Z, 0..9, Up, Left Ctrl, Keypad 8 ...)\n"
               "# Controller: Pad <button> = a b x y back start leftshoulder rightshoulder leftstick rightstick dpup dpdown\n"
               "#   dpleft dpright lefttrigger righttrigger none.  Pad Stick = left|right (main stick).  Deadzone = percent.\n"
               "# F8 = MARK a moment for the developer (looks wrong), F9 = sounds wrong; player 1's controller: Back (short press) =\n"
               "#   mark, Start held 4 s = pause menu (Pad Mark / MarkSound / Pause lines). Players 2-4: \"P2 Pad A = b\" lines;\n"
               "#   \"Keyboard Player = 2\" moves the keyboard. GameCube controllers (adapter): \"GC Pad ...\" lines.\n");
    for (int i = 0; i < ACT_N; i++) fprintf(f, "%s = %s\n", act_names[i], SDL_GetScancodeName(keymap[i]));
    for (int i = 0; i < PB_N; i++)
        fprintf(f, "Pad %s = %s\n", act_names[i], padmap[i] == PAD_NONE ? "none" : PAD_IS_AXIS(padmap[i])
                ? SDL_GameControllerGetStringForAxis((SDL_GameControllerAxis)PAD_AXIS_OF(padmap[i]))
                : SDL_GameControllerGetStringForButton((SDL_GameControllerButton)padmap[i]));
    fprintf(f, "Pad Stick = %s\nDeadzone = %d\n", stick_main ? "right" : "left", (deadzone * 100 + 16383) / 32767);
    write_hot_gc(f);
    fclose(f);
}


static int load_controls_file(const char *path, int write_if_missing) {
    FILE *f = fopen(path, "r");
    if (!f) { if (write_if_missing) write_default_controls(path); return -1; }
    char line[256];
    int n = 0;
    for (int pass = 0; pass < 2; pass++) {
    if (pass) { for (int q = 1; q < 4; q++) { memcpy(padmap_p[q], padmap_p[0], sizeof padmap_p[0]);
                                              stick_main_p[q] = stick_main_p[0]; deadzone_p[q] = deadzone_p[0]; }
                rewind(f); }
    while (fgets(line, sizeof line, f)) {
        if (line[0] == '#') continue;
        char *eq = strchr(line, '=');
        if (!eq) continue;
        *eq = 0;
        char *k = line, *v = eq + 1;
        trim(&k); trim(&v);
        int pl = 0, gcl = 0;
        if ((k[0] == 'G' || k[0] == 'g') && (k[1] == 'C' || k[1] == 'c') && k[2] == ' ') { gcl = 1; k += 3; trim(&k); }
        if ((k[0] == 'P' || k[0] == 'p') && k[1] >= '2' && k[1] <= '4' && k[2] == ' ') { pl = k[1] - '1'; k += 3; trim(&k); own_p[pl] = 1; }
        if ((pl != 0) != (pass != 0)) continue;
        if (gcl && pass) continue;
        if (gcl && SDL_strncasecmp(k, "pad ", 4)) { fprintf(stderr, "[input] controls: 'GC' lines are controller lines ('GC Pad ...'), not '%s'\n", k); continue; }
        if (!SDL_strncasecmp(k, "shortcut ", 9)) {
            char *nm = k + 9; trim(&nm); int h = 0;
            while (h < KH_N && SDL_strcasecmp(nm, keyhot_names[h])) h++;
            SDL_Scancode sc; int md;
            if (h == KH_N) fprintf(stderr, "[input] controls: unknown shortcut '%s'\n", nm);
            else if (pl || gcl) fprintf(stderr, "[input] controls: keyboard shortcuts have no player / GC prefix ('%s')\n", nm);
            else if (keyhot_parse(v, &sc, &md)) { keyhot[h].sc = sc; keyhot[h].mods = md; n++; }
            else fprintf(stderr, "[input] controls: unknown key '%s' for Shortcut %s (a key, or Shift / Ctrl / Alt + a key)\n", v, nm);
            continue;
        }
        if (!SDL_strcasecmp(k, "quick panel")) {
            unsigned q = !SDL_strcasecmp(v, "start") ? PADB_START : !SDL_strcasecmp(v, "x") ? PADB_X : !SDL_strcasecmp(v, "y") ? PADB_Y :
                         !SDL_strcasecmp(v, "off") ? 0 : 1;
            if (q == 1) fprintf(stderr, "[input] controls: Quick panel must be start, x, y or off, not '%s'\n", v);
            else { g_qp_key = q; n++; }
            continue;
        }
        if (!SDL_strcasecmp(k, "keyboard player")) {
            int kp = atoi(v);
            if (kp >= 1 && kp <= 4) { keyboard_player = kp - 1; n++; }
            else fprintf(stderr, "[input] controls: Keyboard Player must be 1-4, not '%s'\n", v);
            continue;
        }
        int pad = 0;
        if (!SDL_strncasecmp(k, "pad ", 4)) { pad = 1; k += 4; trim(&k); }
        if (pad && !SDL_strcasecmp(k, "stick")) {
            if (!SDL_strcasecmp(v, "left")) { stick_main_p[pl] = 0; n++; }
            else if (!SDL_strcasecmp(v, "right")) { stick_main_p[pl] = 1; n++; }
            else fprintf(stderr, "[input] controls: Pad Stick must be left or right, not '%s'\n", v);
            continue;
        }
        if (!pad && !SDL_strcasecmp(k, "deadzone")) {
            int pc = atoi(v);
            if (pc >= 0 && pc <= 60) { deadzone_p[pl] = pc * 32767 / 100; n++; }
            else fprintf(stderr, "[input] controls: Deadzone %s out of range (0-60)\n", v);
            continue;
        }
        int found = 0;
        if (pad) for (int h = 0; h < HOT_N; h++) {
            if (SDL_strcasecmp(k, hot_names[h])) continue;
            found = 1;
            SDL_GameControllerButton b = SDL_GameControllerGetButtonFromString(v);
            if (pl) fprintf(stderr, "[input] controls: shortcuts are player 1's only ('P%d Pad %s')\n", pl + 1, k);
            else if (!SDL_strcasecmp(v, "none")) { hotmap[gcl][h] = PAD_NONE; n++; }
            else if (b != SDL_CONTROLLER_BUTTON_INVALID) { hotmap[gcl][h] = (h == 2 && b == SDL_CONTROLLER_BUTTON_START) ? HOT_FOLLOW_START : b; n++; }
            else fprintf(stderr, "[input] controls: unknown controller button '%s' for Pad %s\n", v, k);
        }
        int *map = gcl ? padmap_gc : padmap_p[pl];
        for (int i = 0; i < (pad ? PB_N : ACT_N); i++) {
            if (SDL_strcasecmp(k, act_names[i])) continue;
            found = 1;
            if (!pad && pl) { fprintf(stderr, "[input] controls: keyboard keys have no player prefix ('P%d %s')\n", pl + 1, k); }
            else if (!pad) {
                SDL_Scancode sc = SDL_GetScancodeFromName(v);
                if (sc != SDL_SCANCODE_UNKNOWN) { keymap[i] = sc; n++; }
                else fprintf(stderr, "[input] controls: unknown key '%s' for %s\n", v, k);
            } else if (!SDL_strcasecmp(v, "none")) {
                map[i] = PAD_NONE; n++;
            } else {
                SDL_GameControllerButton b = SDL_GameControllerGetButtonFromString(v);
                SDL_GameControllerAxis a = SDL_GameControllerGetAxisFromString(v);
                if (b != SDL_CONTROLLER_BUTTON_INVALID) { map[i] = b; n++; }
                else if (a == SDL_CONTROLLER_AXIS_TRIGGERLEFT || a == SDL_CONTROLLER_AXIS_TRIGGERRIGHT) { map[i] = PAD_AXIS(a); n++; }
                else fprintf(stderr, "[input] controls: unknown controller button '%s' for Pad %s\n", v, k);
            }
        }
        if (!found) fprintf(stderr, "[input] controls: unknown name '%s%s'\n", pad ? "Pad " : "", k);
    }
    }
    fclose(f);
    return n;
}




static int controls_file_set(const char *path, const char *key, const char *val) {
    FILE *f = fopen(path, "r"); size_t cap = 1 << 16, len = 0; char *out = malloc(cap), line[256]; int done = 0;
    if (!out) { if (f) fclose(f); return -1; }
    out[0] = 0;
    #define CF_ADD(t) do { size_t l_ = strlen(t); if (len + l_ + 1 >= cap) { cap = (cap + l_) * 2; char *n_ = realloc(out, cap); if (!n_) { free(out); if (f) fclose(f); return -1; } out = n_; } memcpy(out + len, t, l_ + 1); len += l_; } while (0)
    while (f && fgets(line, sizeof line, f)) {
        char k[256]; const char *eq = line[0] != '#' ? strchr(line, '=') : 0;
        if (eq) { size_t kl = (size_t)(eq - line); memcpy(k, line, kl); k[kl] = 0; char *kk = k; trim(&kk);
                  if (!SDL_strcasecmp(kk, key)) { if (val && !done) { char b[300]; snprintf(b, sizeof b, "%s = %s\n", key, val); CF_ADD(b); } done = 1; continue; } }
        CF_ADD(line);
        if (len && out[len - 1] != '\n') CF_ADD("\n");
    }
    if (f) fclose(f);
    if (val && !done) { char b[300]; snprintf(b, sizeof b, "%s = %s\n", key, val); CF_ADD(b); }
    #undef CF_ADD
    char tmp[1100]; snprintf(tmp, sizeof tmp, "%s.tmp", path);
    FILE *w = fopen(tmp, "w"); int ok = w && fwrite(out, 1, len, w) == len; if (w) ok &= fclose(w) == 0;
    free(out);
    if (!ok) return -1;
    remove(path);
    return rename(tmp, path);
}
static const char *controls_path(void) { const char *p = getenv("CONTROLS"); return p && *p ? p : "controls.txt"; }

static const char *pad_label(int v, int gc) {
    if (v == PAD_NONE) return "none";
    if (PAD_IS_AXIS(v)) return PAD_AXIS_OF(v) == SDL_CONTROLLER_AXIS_TRIGGERLEFT ? (gc ? "L" : "LT") : (gc ? "R" : "RT");
    switch (v) {
    case SDL_CONTROLLER_BUTTON_A: return "A"; case SDL_CONTROLLER_BUTTON_B: return "B"; case SDL_CONTROLLER_BUTTON_X: return "X"; case SDL_CONTROLLER_BUTTON_Y: return "Y";
    case SDL_CONTROLLER_BUTTON_BACK: return "Back"; case SDL_CONTROLLER_BUTTON_START: return "Start"; case SDL_CONTROLLER_BUTTON_GUIDE: return "Guide";
    case SDL_CONTROLLER_BUTTON_LEFTSHOULDER: return gc ? "L button" : "LB"; case SDL_CONTROLLER_BUTTON_RIGHTSHOULDER: return gc ? "Z" : "RB";
    case SDL_CONTROLLER_BUTTON_LEFTSTICK: return "Left stick press"; case SDL_CONTROLLER_BUTTON_RIGHTSTICK: return "Right stick press";
    case SDL_CONTROLLER_BUTTON_DPAD_UP: return "D-pad up"; case SDL_CONTROLLER_BUTTON_DPAD_DOWN: return "D-pad down";
    case SDL_CONTROLLER_BUTTON_DPAD_LEFT: return "D-pad left"; case SDL_CONTROLLER_BUTTON_DPAD_RIGHT: return "D-pad right";
    }
    return pad_str(v);
}
static void load_controls(void) {
    const char *p = getenv("CONTROLS");
    int n = load_controls_file(p && *p ? p : "controls.txt", !(p && *p));
    if (p && *p) fprintf(stderr, "[input] controls: %s (%d settings)\n", p, n);
}


static int pad_button_used_p(int pl, int sdl_button) {
    const int *m = layout_of(pl);
    for (int i = 0; i < PB_N; i++) if (m[i] == sdl_button) return 1;
    return 0;
}
static int pad_button_used(int sdl_button) { return pad_button_used_p(0, sdl_button); }






typedef struct { Uint32 back_down; int back_held, combo, dpad_was; Uint32 start_down; int start_held, start_fired, b_was; } HotKeys;
#define HOT_MARK_MAX_MS 1000
#define HOT_PAUSE_MS 4000
static int hot_back(HotKeys *h, int down, Uint32 now) {
    if (down && !h->back_held) { h->back_held = 1; h->combo = 0; h->back_down = now ? now : 1; return 0; }
    if (!down && h->back_held) { h->back_held = 0; return !h->combo && now - h->back_down < HOT_MARK_MAX_MS; }
    return 0;
}



volatile int g_hot_dpad_block;
static int hot_combo(HotKeys *h, int dpad) {
    int fresh = dpad & ~h->dpad_was; h->dpad_was = dpad;
    g_hot_dpad_block = h->back_held;
    if (!h->back_held || !fresh) return -1;
    h->combo = 1;
    return fresh & 1 ? 3 : fresh & 2 ? 0 : fresh & 4 ? 1 : 4;
}








static int hot_lrz_b(HotKeys *h, int lrz, int b) {
    int on = lrz && b, fire = on && !h->b_was;
    h->b_was = on; if (fire) h->combo = 1;
    return fire;
}




typedef struct { int up_was, z_was; unsigned armed; } HotLupZ;
static int hot_lup_z(HotLupZ *h, int l_only, int up, int z, unsigned now) {
    int fire = 0;
    if (l_only && up && !h->up_was) h->armed = now + 1500 ? now + 1500 : 1;
    if (h->armed && z && !h->z_was && (int)(h->armed - now) > 0) { h->armed = 0; fire = 1; }
    if (h->armed && (int)(h->armed - now) <= 0) h->armed = 0;
    h->up_was = up; h->z_was = z;
    return fire;
}
static int mark_lrz_on(int is_gc) {
    static int m = -2;
    if (m == -2) { const char *e = getenv("MARK_LRZ"); m = e && *e ? atoi(e) : -1; }
    return m == 1 || (m == -1 && is_gc);
}
static int hot_start(HotKeys *h, int down, Uint32 now, int *pct) {
    *pct = 0;
    if (!down) { h->start_held = h->start_fired = 0; return 0; }
    if (!h->start_held) { h->start_held = 1; h->start_down = now; }
    Uint32 t = now - h->start_down;
    if (h->start_fired) return 0;
    *pct = (int)(t * 100 / HOT_PAUSE_MS); if (*pct > 100) *pct = 100;
    if (t >= HOT_PAUSE_MS) { h->start_fired = 1; return 1; }
    return 0;
}

static int axis8(int v) { int r = 128 + v / 256; return r < 0 ? 0 : r > 255 ? 255 : r; }


static void pad_from_controller_p(int pl, PadLive *p, int (*btn)(int), int (*axis)(int));





static int seat_pick(const int taken[PAD_PORTS], char remembered[PAD_PORTS][40], const char *guid) {
    if (!taken[0]) return 0;
    for (int s = 0; s < PAD_PORTS; s++) if (!taken[s] && !strcmp(remembered[s], guid)) return s;
    for (int s = 0; s < PAD_PORTS; s++) if (!taken[s] && !remembered[s][0]) return s;
    for (int s = 0; s < PAD_PORTS; s++) if (!taken[s]) return s;
    return -1;
}
static void pad_from_controller(PadLive *p, int (*btn)(int), int (*axis)(int)) { pad_from_controller_p(0, p, btn, axis); }







static int pad_org[4][6], pad_org_ok[4];
static int origin_on(void) { static int on = -1; if (on < 0) { const char *e = getenv("PAD_ORIGIN"); on = !e || atoi(e) != 0; } return on; }
static void pad_origin_set(int pl, const int v[6]) {
    pl &= 3;
    for (int k = 0; k < 6; k++) {
        int lim = k < 4 ? 9830 : 16384;
        pad_org[pl][k] = (k < 4 ? abs(v[k]) : v[k]) <= lim ? v[k] : 0;
    }
    pad_org_ok[pl] = origin_on();
}
static int org_stick(int pl, int k, int v) {
    if (!pad_org_ok[pl & 3]) return v;
    int r = v - pad_org[pl & 3][k];
    return r > 32767 ? 32767 : r < -32768 ? -32768 : r;
}
static int org_trigger8(int pl, int k, int raw) {
    if (!pad_org_ok[pl & 3]) { int a = raw / 128; return a < 0 ? 0 : a; }
    int o = pad_org[pl & 3][k], span = 32767 - o;
    if (span < 1024) span = 1024;
    int t = raw - o; if (t <= 0) return 0;
    int a = (int)((long)t * 255 / span);
    return a < 16 ? 0 : a > 255 ? 255 : a;
}







static int pad_tpeak[4][2], pad_tpeak_logged[4][2];
static void pad_tpeak_reset(int pl) { pl &= 3; pad_tpeak[pl][0] = pad_tpeak[pl][1] = pad_tpeak_logged[pl][0] = pad_tpeak_logged[pl][1] = 0; }
static int trig_full(int pl, int k, int raw) {
    pl &= 3;
    int o = pad_org_ok[pl] ? pad_org[pl][k] : 0, full = 32767 - o;
    if (full < 1024) full = 1024;
    int t = raw - o, *pk = &pad_tpeak[pl][k & 1];
    if (t <= 0) return 0;
    if (t > *pk) {
        *pk = t;
        int tenth = (int)(t * 10L / full);
        if (tenth > pad_tpeak_logged[pl][k & 1]) {
            pad_tpeak_logged[pl][k & 1] = tenth;
            fprintf(stderr, "[input] player %d trigger %c peak %d %% of the axis\n", pl + 1, k == 4 ? 'L' : 'R', (int)(t * 100L / full));
        }
    }
    int top = *pk > full * 3 / 4 ? *pk : full * 3 / 4;
    return t * 10L >= top * 9L || (long)t * 255 / full > 230;
}
static void pad_from_controller_p(int pl, PadLive *p, int (*btn)(int), int (*axis)(int)) {
    pl &= 3;
    const int *map = layout_of(pl);
    for (int i = 0; i < PB_N; i++) {
        int m = map[i], analog = -1, down = 0;
        if (m == PAD_NONE) continue;
        if (pl == 0 && g_hot_dpad_block && pb_bits[i] & (PADB_DU | PADB_DD | PADB_DL | PADB_DR)) continue;
        if (PAD_IS_AXIS(m)) { int ax_ = PAD_AXIS_OF(m);
            analog = ax_ == SDL_CONTROLLER_AXIS_TRIGGERLEFT ? org_trigger8(pl, 4, axis(ax_)) :
                     ax_ == SDL_CONTROLLER_AXIS_TRIGGERRIGHT ? org_trigger8(pl, 5, axis(ax_)) :
                     (axis(ax_) / 128 < 0 ? 0 : axis(ax_) / 128);
            down = ax_ == SDL_CONTROLLER_AXIS_TRIGGERLEFT ? trig_full(pl, 4, axis(ax_)) :
                   ax_ == SDL_CONTROLLER_AXIS_TRIGGERRIGHT ? trig_full(pl, 5, axis(ax_)) : analog > 230; }
        else down = btn(m) != 0;
        if (i == ACT_L || i == ACT_R) {
            int *v = i == ACT_L ? &p->l : &p->r, a = analog >= 0 ? analog : down ? 255 : 0;
            if (a > *v) *v = a;
        }
        if (down) p->buttons |= pb_bits[i];
    }
    int lx = org_stick(pl, 0, axis(SDL_CONTROLLER_AXIS_LEFTX)), ly = org_stick(pl, 1, axis(SDL_CONTROLLER_AXIS_LEFTY));
    int rx = org_stick(pl, 2, axis(SDL_CONTROLLER_AXIS_RIGHTX)), ry = org_stick(pl, 3, axis(SDL_CONTROLLER_AXIS_RIGHTY));
    int sm = stick_main_p[pl], dz = deadzone_p[pl];
    int mx = sm ? rx : lx, my = sm ? ry : ly, cx = sm ? lx : rx, cy = sm ? ly : ry;


    if (abs(mx) > dz || abs(my) > dz) { p->sx = axis8(mx); p->sy = axis8(-1 - my); }
    if (abs(cx) > dz || abs(cy) > dz) { p->cx = axis8(cx); p->cy = axis8(-1 - cy); }
}
