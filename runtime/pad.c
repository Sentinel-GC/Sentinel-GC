





















#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pad.h"

PadLive g_pad_lives[PAD_PORTS];
void (*g_platform_poll)(void);

extern u32 g_vi_fields;

typedef struct { u32 field, buttons; int sx, sy, anchor; u32 trig; } Step;
#define MAX_STEPS 4096
static Step steps_p[PAD_PORTS][MAX_STEPS];
static int n_steps_p[PAD_PORTS] = {-1, -1, -1, -1};
static int cur_port;
#define steps (steps_p[cur_port])
#define n_steps (n_steps_p[cur_port])
static struct { char name[64]; u32 field; int fired; } anchors[16];
static int n_anchors;

long pad_anchor_field(const char *name) {
    for (int i = 0; i < n_anchors; i++) if (anchors[i].fired && !strcmp(anchors[i].name, name)) return (long)anchors[i].field;
    return -1;
}

void pad_dvd_read(const char *path) {
    for (int i = 0; i < n_anchors; i++)
        if (!anchors[i].fired && strstr(path, anchors[i].name)) {
            anchors[i].fired = 1; anchors[i].field = g_vi_fields;
            fprintf(stderr, "[pad] anchor @%s fired at VI field %u\n", anchors[i].name, g_vi_fields);
        }
}


int pad_anchors_pending(void) {
    for (int i = 0; i < n_anchors; i++) if (!anchors[i].fired) return 1;
    return 0;
}


enum { B_DL = 0x1, B_DR = 0x2, B_DD = 0x4, B_DU = 0x8, B_Z = 0x10, B_R = 0x20, B_L = 0x40,
       B_A = 0x100, B_B = 0x200, B_X = 0x400, B_Y = 0x800, B_START = 0x1000 };

static void parse_step(char *tok, int cur_anchor);

static void parse_script(void) {
    n_steps = 0;
    static const char *names[PAD_PORTS] = {"PAD_SCRIPT", "PAD_SCRIPT_P2", "PAD_SCRIPT_P3", "PAD_SCRIPT_P4"};
    const char *s = getenv(names[cur_port]);
    if (!s) return;
    char *dup = strdup(s), *save = NULL;
    int cur_anchor = -1, dropped = 0;
    for (char *tok = strtok_r(dup, ",", &save); tok; tok = strtok_r(NULL, ",", &save)) {
        if (tok[0] == '@') {
            if (n_anchors < 16) {
                snprintf(anchors[n_anchors].name, sizeof anchors[0].name, "%s", tok + 1);
                cur_anchor = n_anchors++;
            }
            continue;
        }

        unsigned rf, rt, re, rh; char rb[64];
        if (sscanf(tok, "%u-%u/%u+%u:%63s", &rf, &rt, &re, &rh, rb) == 5 && re > 0 && rh < re) {
            char one[96];
            for (unsigned f = rf; f < rt; f += re) {
                for (int k = 0; k < 2; k++) {
                    if (n_steps >= MAX_STEPS) { dropped++; continue; }
                    snprintf(one, sizeof one, "%u:%s", k ? f + rh : f, k ? "" : rb);
                    parse_step(one, cur_anchor);
                }
            }
            continue;
        }
        if (n_steps >= MAX_STEPS) { dropped++; continue; }
        parse_step(tok, cur_anchor);
    }
    free(dup);
    if (!cur_port) fprintf(stderr, "[pad] script with %d steps, %d anchors\n", n_steps, n_anchors);
    else fprintf(stderr, "[pad] player %d script with %d steps\n", cur_port + 1, n_steps);
    if (dropped) fprintf(stderr, "[pad] WARNING: %d steps beyond the %d-step limit were dropped\n", dropped, MAX_STEPS);
}

static void parse_step(char *tok, int cur_anchor) {
    {
        Step st = {0, 0, 0x80, 0x80, cur_anchor, 0};
        char *colon = strchr(tok, ':');
        st.field = (u32)strtoul(tok, NULL, 0);
        if (colon) {
            char *save2 = NULL;
            for (char *b = strtok_r(colon + 1, "+", &save2); b; b = strtok_r(NULL, "+", &save2)) {
                static const struct { const char *n; u32 bit; } map[] = {
                    {"A", B_A}, {"B", B_B}, {"X", B_X}, {"Y", B_Y}, {"START", B_START}, {"Z", B_Z},
                    {"L", B_L}, {"R", B_R}, {"DU", B_DU}, {"DD", B_DD}, {"DL", B_DL}, {"DR", B_DR}};
                int ok = 0;
                for (unsigned i = 0; i < sizeof map / sizeof *map; i++)
                    if (!strcmp(b, map[i].n)) { st.buttons |= map[i].bit; ok = 1; }
                if (!strcmp(b, "SU")) { st.sy = 0xFF; ok = 1; }
                if (!strcmp(b, "SD")) { st.sy = 0x00; ok = 1; }
                if (!strcmp(b, "SL")) { st.sx = 0x00; ok = 1; }
                if (!strcmp(b, "SR")) { st.sx = 0xFF; ok = 1; }



                if (!strcmp(b, "LA")) { st.trig |= 0xFFu << 8; st.buttons |= B_L; ok = 1; }
                if (!strcmp(b, "RA")) { st.trig |= 0xFFu; st.buttons |= B_R; ok = 1; }
                if (!ok) fprintf(stderr, "[pad] unknown button '%s' in PAD_SCRIPT\n", b);
            }
        }
        steps[n_steps++] = st;
    }
}

static void pad_input_(int ch, u32 *hi, u32 *lo);
static void pad_input_more(int ch, u32 *hi, u32 *lo);
void pad_input(int ch, u32 *hi, u32 *lo) {
    void rr_pad(int ch, u32 *hi, u32 *lo);
    if (ch == 0) pad_input_(0, hi, lo); else pad_input_more(ch & 3, hi, lo);
    rr_pad(ch & 3, hi, lo);
}


int pad_port_present(int ch) {
    if (ch == 0) return 1;
    cur_port = ch; if (n_steps < 0) parse_script(); int scripted = n_steps > 0; cur_port = 0;
    return scripted || g_pad_lives[ch].active;
}
static void pad_input_more(int ch, u32 *hi, u32 *lo) {
    cur_port = ch;
    if (n_steps < 0) parse_script();
    int ns = n_steps; Step cur = {0, 0, 0x80, 0x80, -1, 0};
    for (int i = 0; i < ns; i++) if (g_vi_fields >= steps[i].field) cur = steps[i];
    cur_port = 0;
    if (ns > 0) { *hi = (cur.buttons | 0x80) << 16 | (u32)cur.sx << 8 | (u32)cur.sy; *lo = 0x80800000u | cur.trig; return; }
    const PadLive *p = &g_pad_lives[ch];
    if (!p->active) { *hi = 0x80000000u; *lo = 0; return; }
    *hi = (u32)(p->buttons | 0x80) << 16 | (u32)p->sx << 8 | (u32)p->sy;
    *lo = (u32)p->cx << 24 | (u32)p->cy << 16 | (u32)p->l << 8 | (u32)p->r;
}

static void pad_input_(int ch, u32 *hi, u32 *lo) {
    cur_port = 0;
    if (n_steps < 0) parse_script();
    static int last = -1;
    Step cur = {0, 0, 0x80, 0x80, -1, 0};
    int idx = -1;
    int last_fired = -1;
    for (int k = 0; k < n_anchors; k++) if (anchors[k].fired) last_fired = k;
    for (int i = 0; i < n_steps; i++) {
        int a = steps[i].anchor;
        if (a < last_fired) continue;
        if (a >= 0 && !anchors[a].fired) break;
        if (g_vi_fields >= steps[i].field + (a >= 0 ? anchors[a].field : 0)) { cur = steps[i]; idx = i; }
    }
    if (idx != last) {
        if (idx >= 0) fprintf(stderr, "[pad] field %u: buttons %04x stick %02x,%02x\n", g_vi_fields, cur.buttons, cur.sx, cur.sy);
        last = idx;
    }
    (void)ch;
    { extern int g_bench_drive; void bench_drive(u32 *, u32 *); if (g_bench_drive) { bench_drive(hi, lo); return; } }
    if (g_pad_live.active && n_steps == 0) {
        const PadLive *p = &g_pad_live;
        *hi = (u32)(p->buttons | 0x80) << 16 | (u32)p->sx << 8 | (u32)p->sy;
        *lo = (u32)p->cx << 24 | (u32)p->cy << 16 | (u32)p->l << 8 | (u32)p->r;
        return;
    }
    *hi = (cur.buttons | 0x80) << 16 | (u32)cur.sx << 8 | (u32)cur.sy;
    *lo = 0x80800000u | cur.trig;
}
