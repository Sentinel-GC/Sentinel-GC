








#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sj_host.h"

int smix_active(void); int smix_delta_q12(int cls); int smix_up_q12(int cls);
void smix_frame(const s16 *l, const s16 *r, const s32 *dl, const s32 *dr, const s32 *ul, const s32 *ur, const s32 *px, int n);

#define NF 80
static s32 d_l[NF], d_r[NF], u_l[NF], u_r[NF];
static int on, dq, uq;


static int sjh_class(const u16 *w) { (void)w; return 2; }


static int probe = -1;
static struct Row { u32 base; u16 src, loop, placed, cls; u32 frames, dests; } rows[512];
static void probe_dump(void) {
    static int done; if (done++) return;
    u32 tot[3] = {0, 0, 0}; int n = 0;
    for (int i = 0; i < 512; i++) if (rows[i].frames) { n++; tot[rows[i].cls] += rows[i].frames; }
    fprintf(stderr, "[voiceprobe] Zelda family: %d sounds; frames by slider: music %u, voices %u, effects %u\n", n, tot[0], tot[1], tot[2]);
    for (int k = 0; k < 40; k++) {
        int b = -1;
        for (int i = 0; i < 512; i++) if (rows[i].frames && (b < 0 || rows[i].frames > rows[b].frames)) b = i;
        if (b < 0) break;
        struct Row *z = &rows[b];
        fprintf(stderr, "[voiceprobe] base=%08x src=%04x loop=%u placed=%u frames=%u dests=%08x -> %s\n", z->base, z->src, z->loop,
                z->placed, z->frames, z->dests, z->cls == 0 ? "music" : z->cls == 1 ? "voices" : "effects");
        z->frames = 0;
    }
}
void sjh_probe_dump(void) { if (probe > 0) probe_dump(); }
static void probe_note(const u16 *w, const SjhFields *f) {
    u32 base = ((u32)w[f->base] << 16 | w[f->base + 1]) ^ ((u32)w[f->source] << 24);
    u32 h = (base * 2654435761u) >> 23;
    for (int k = 0; k < 512; k++, h = (h + 1) & 511) {
        struct Row *z = &rows[h];
        if (z->frames && z->base != base) continue;
        if (!z->frames) { z->base = base; z->src = w[f->source]; z->loop = w[f->loops]; z->placed = w[f->placed]; }
        z->frames++; z->cls = (u16)sjh_class(w);
        for (int i = 0; i < 6; i++) {
            u16 c = w[f->sends + 4 * i];
            static const u16 known[8] = { 0x0C00, 0x0C50, 0x0CA0, 0x0D00, 0x0D60, 0x0E80, 0x0EE0, 0x0F40 };
            int bit = c ? 8 : -1;
            for (int j = 0; j < 8; j++) if (c == known[j]) bit = j;
            if (bit >= 0 && w[f->sends + 4 * i + 2]) z->dests |= 1u << bit;
        }
        return;
    }
}


void sjh_frame_start(void) {
    on = smix_active();
    if (on) { memset(d_l, 0, sizeof d_l); memset(d_r, 0, sizeof d_r); memset(u_l, 0, sizeof u_l); memset(u_r, 0, sizeof u_r); }
}


void sjh_voice(const u16 *w, const SjhFields *f) {
    if (probe < 0) { probe = getenv("VOICE_PROBE") != NULL; if (probe) atexit(probe_dump); }
    if (probe) probe_note(w, f);
    dq = uq = 0;
    if (on) { int c = sjh_class(w); dq = smix_delta_q12(c); uq = smix_up_q12(c); }
}


void sjh_main_ramp(int right, const s16 *in, u32 vol, s32 step) {
    if (!(dq | uq)) return;
    s32 *dd = right ? d_r : d_l, *uu = right ? u_r : u_l;
    for (int i = 0; i < NF; i++, vol += (u32)step) {
        s32 x = ((s32)(s16)(vol >> 16) * in[i]) >> 16;
        if (dq) dd[i] += (x * dq) >> 12;
        if (uq) uu[i] += (x * uq) >> 12;
    }
}


void sjh_frame_end(const s16 *l, const s16 *r, u32 volume) {
    if (!on) return;
    for (int i = 0; i < NF; i++) {
        d_l[i] = (s32)(((s64)d_l[i] * volume) >> 12); d_r[i] = (s32)(((s64)d_r[i] * volume) >> 12);
        u_l[i] = (s32)(((s64)u_l[i] * volume) >> 12); u_r[i] = (s32)(((s64)u_r[i] * volume) >> 12);
    }
    smix_frame(l, r, d_l, d_r, u_l, u_r, NULL, NF);
}
