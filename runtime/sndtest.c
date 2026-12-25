



















#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define ST_FLAG  0x80001800u
#define ST_ARG   0x80001804u
#define ST_FN    0x80001808u
#define ST_TRAMP 0x80001810u
#define ST_DONE  0x800018E0u
#define ST_RES   0x800018E4u
#define ST_A2    0x800018E8u
#define ST_A3    0x800018ECu
#define ST_MODE  0x800018F0u
#define ST_STR   0x80001900u

extern unsigned g_vi_fields;
u32 g_music_dump_frames;
int g_music_dump_rate;
unsigned g_sndtest_songs;

static int st_on = -1, st_n, st_k = -1, st_stage, st_busy, st_called, st_swap;
static u32 st_play, st_stop, st_start, st_secs = 40, st_next, st_gap = 120, st_play_at, st_a2, st_a3;
static int st_ids[512];
static char st_strs[4096]; static const char *st_str[64]; static int st_nstr;

static void st_parse(void) {
    const char *e = getenv("SOUND_TEST");
    st_on = 0;
    if (!e || !*e) return;
    char buf[1024]; snprintf(buf, sizeof buf, "%s", e);
    for (char *tok = strtok(buf, ";"); tok; tok = strtok(NULL, ";")) {
        char *v = strchr(tok, '='); if (!v) continue; *v++ = 0;
        if (!strcmp(tok, "play")) st_play = (u32)strtoul(v, 0, 0);
        else if (!strcmp(tok, "stop")) st_stop = (u32)strtoul(v, 0, 0);
        else if (!strcmp(tok, "secs")) st_secs = (u32)atoi(v);
        else if (!strcmp(tok, "start")) st_start = (u32)atoi(v);
        else if (!strcmp(tok, "gap")) st_gap = (u32)atoi(v);
        else if (!strcmp(tok, "a2")) st_a2 = (u32)strtoul(v, 0, 0);
        else if (!strcmp(tok, "swap")) st_swap = atoi(v);
        else if (!strcmp(tok, "a3")) st_a3 = (u32)strtoul(v, 0, 0);
        else if (!strcmp(tok, "strs")) { snprintf(st_strs, sizeof st_strs, "%s", v);
            for (char *q = st_strs; q && *q && st_nstr < 64; ) { st_str[st_nstr++] = q; q = strchr(q, '|'); if (q) *q++ = 0; } }
        else if (!strcmp(tok, "ids")) {
            char *d = strchr(v, '-');
            if (d && !strchr(v, ',')) { int a = atoi(v), b = atoi(d + 1); for (int i = a; i <= b && st_n < 512; i++) st_ids[st_n++] = i; }
            else for (char *p = v; *p && st_n < 512; ) { st_ids[st_n++] = (int)strtol(p, &p, 0); while (*p == ',') p++; }
        }
    }
    if (st_nstr) { st_n = 0; for (int i = 0; i < st_nstr; i++) st_ids[st_n++] = i; }

    if (!st_play || !st_n) { fprintf(stderr, "[sndtest] SOUND_TEST without play= or ids= - off\n"); return; }





    static const u32 code[] = {0x3D808000u, 0x7C0802A6u, 0x900C180Cu, 0x38000000u, 0x900C1800u, 0x806C1804u, 0x808C18E8u,
                               0x80AC18ECu, 0x816C1808u, 0x7D6903A6u, 0x4E800421u, 0x3D808000u, 0x906C18E4u, 0x38000001u,
                               0x900C18E0u, 0x800C180Cu, 0x7C0803A6u, 0x4E800020u};





    static const u32 swp[] = {0x3D808000u, 0x7C0802A6u, 0x816C1808u, 0x7C005800u, 0x4C820020u,
                              0x900C180Cu, 0x38000000u, 0x900C1800u, 0x800C18F0u, 0x2C000000u,
                              0x40820028u, 0x388C1900u, 0x88040000u, 0x98030000u, 0x38630001u, 0x38840001u, 0x2C000000u,
                              0x4082FFECu, 0x38000001u, 0x48000008u, 0x38000002u, 0x900C18E0u, 0x800C180Cu, 0x7C0803A6u,
                              0x4E800020u};
    if (st_swap) for (unsigned i = 0; i < sizeof swp / 4; i++) wr32(ST_TRAMP + 4u * i, swp[i]);
    else for (unsigned i = 0; i < sizeof code / 4; i++) wr32(ST_TRAMP + 4u * i, code[i]);
    wr32(ST_FLAG, 0); wr32(ST_DONE, 0);
    st_on = 1;
    fprintf(stderr, "[sndtest] sound test: %d song(s) through the game's own function %08x (stop %08x), %u s each, from VI field %u\n",
            st_n, st_play, st_stop, st_secs, st_start);
}
static void st_call(u32 fn, u32 a1, u32 a2, u32 a3) {
    wr32(ST_DONE, 0); wr32(ST_ARG, a1); wr32(ST_A2, a2); wr32(ST_A3, a3); wr32(ST_FN, fn); wr32(ST_FLAG, 1); st_busy = 1;
}

void sndtest_field(void) {
    if (st_on < 0) st_parse();
    if (!st_on || g_vi_fields < st_start) return;
    if (st_busy) {
        if (st_stage == 2 && !st_called && !rd32(ST_FLAG)) {
            st_called = 1;
            fprintf(stderr, "[sndtest] the game made the call at VI field %u\n", g_vi_fields);
            { void clip_from_now(unsigned span) __attribute__((weak)); if (clip_from_now) clip_from_now(54000); }
        }
        if (!rd32(ST_DONE)) return;
        if (st_swap && st_stage == 2) {


            extern const char *g_movie_read_path; extern u32 g_movie_read_field;
            static const char *ours; static u32 since;
            if (!since) since = g_vi_fields;
            if (!ours && g_movie_read_path && g_movie_read_field >= since - 2) ours = g_movie_read_path;
            int other = ours && g_movie_read_path != ours, quiet = ours && g_vi_fields - g_movie_read_field > 300;
            if (!other && !quiet && !(!ours && g_vi_fields - since > 1800)) return;
            wr32(ST_RES, ours ? 1u : 0u);
            if (other) fprintf(stderr, "[sndtest] the game went on to its next movie at VI field %u\n", g_vi_fields);
        }
        st_busy = 0;
        if (st_stage == 2) {
            fprintf(stderr, "[sndtest] song %d: the game's function answered %d\n", st_ids[st_k], (int)rd32(ST_RES));
            st_next = g_vi_fields + (u32)(st_secs * 59.94); st_stage = 3;
        }
    }
    if (st_stage == 1) {
        if (g_vi_fields < st_play_at) return;
        u32 a1 = (u32)st_ids[st_k];
        if (st_nstr) { const char *t = st_str[st_k]; u32 k = 0;
            for (; t[k] && k < 250; k++) wr8(ST_STR + k, (u8)t[k]); wr8(ST_STR + k, 0); a1 = ST_STR; }
        fprintf(stderr, "[sndtest] song %d starts at VI field %u, music sample %u (rate %d)%s%s\n", st_ids[st_k], g_vi_fields,
                g_music_dump_frames, g_music_dump_rate, st_nstr ? ": " : "", st_nstr ? st_str[st_k] : "");
        if (st_swap) wr32(ST_MODE, 0);
        st_call(st_play, a1, st_a2, st_a3);
        g_sndtest_songs++; st_stage = 2; st_called = 0;
        return;
    }
    if (st_k >= 0 && (st_stage != 3 || g_vi_fields < st_next)) return;
    if (++st_k >= st_n) {
        fprintf(stderr, "[sndtest] done: %d song(s) at VI field %u, music sample %u\n", st_n, g_vi_fields, g_music_dump_frames);
        fflush(stderr); st_on = 0; exit(0);
    }
    st_stage = 1; st_play_at = 0;
    if (st_stop) { st_call(st_stop, 0, 0, 0); st_play_at = g_vi_fields + st_gap; }
}
