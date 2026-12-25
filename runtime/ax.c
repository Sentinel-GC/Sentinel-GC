

/* Ported from Dolphin (Source/Core/Core/HW/DSPHLE/UCodes/AX.cpp, AXVoice.h, AXStructs.h and */
/* Source/Core/Core/DSP/DSPAccelerator.cpp), Copyright Dolphin Emulator Project, GPL-2.0-or-later. */
/* This file is therefore GPL-2.0-or-later too. */











#include "ppc.h"
#include "sobj.h"
#include <math.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

u8 *hw_aram(void);


typedef struct { u16 volume, volume_delta; } VolumeData;
typedef struct {
    VolumeData main_left, main_right, auxA_left, auxA_right, auxB_left, auxB_right;
    VolumeData auxB_surround, main_surround, auxA_surround;
} PBMixer;
typedef struct { u16 on, addrMemHigh, addrMemLow, offsetLeft, offsetRight, targetLeft, targetRight; } PBITD;
typedef struct { u16 num_updates[5]; u16 data_hi, data_lo; } PBUpdates;
typedef struct { s16 main_left, auxA_left, auxB_left, main_right, auxA_right, auxB_right, main_surround,
                 auxA_surround, auxB_surround; } PBDpop;
typedef struct { s16 cur_volume, cur_volume_delta; } PBVolEnv;
typedef struct { u16 looping, sample_format, loop_addr_hi, loop_addr_lo, end_addr_hi, end_addr_lo,
                 cur_addr_hi, cur_addr_lo; } PBAudioAddr;
typedef struct { s16 coefs[16]; u16 gain, pred_scale; s16 yn1, yn2; } PBADPCM;
typedef struct { u16 ratio_hi, ratio_lo, cur_addr_frac; s16 last_samples[4]; } PBSRC;
typedef struct { u16 pred_scale, yn1, yn2; } PBADPCMLoop;
typedef struct { u16 on; s16 yn1; u16 a0; s16 b0; } PBLPF;
typedef struct {
    u16 next_pb_hi, next_pb_lo, this_pb_hi, this_pb_lo;
    u16 src_type, coef_select, mixer_control, running, is_stream;
    PBMixer mixer;
    PBITD itd;
    PBUpdates updates;
    PBDpop dpop;
    PBVolEnv vol_env;
    u16 unknown3[3];
    PBAudioAddr audio_addr;
    PBADPCM adpcm;
    PBSRC src;
    PBADPCMLoop adpcm_loop_info;
    PBLPF lpf;
    u16 loop_counter;
    u16 padding[24];
} AXPB;
#define HILO(name) (((u32)(name##_hi) << 16) | (name##_lo))
#define PB_WORDS_USED ((int)(offsetof(AXPB, padding) / 2))

enum { MIX_MAIN_L = 0x1, MIX_MAIN_L_RAMP = 0x2, MIX_MAIN_R = 0x4, MIX_MAIN_R_RAMP = 0x8, MIX_MAIN_S = 0x10,
       MIX_MAIN_S_RAMP = 0x20, MIX_AUXA_L = 0x40, MIX_AUXA_L_RAMP = 0x80, MIX_AUXA_R = 0x100,
       MIX_AUXA_R_RAMP = 0x200, MIX_AUXA_S = 0x400, MIX_AUXA_S_RAMP = 0x800, MIX_AUXB_L = 0x1000,
       MIX_AUXB_L_RAMP = 0x2000, MIX_AUXB_R = 0x4000, MIX_AUXB_R_RAMP = 0x8000, MIX_AUXB_S = 0x10000,
       MIX_AUXB_S_RAMP = 0x20000, MIX_ALL_RAMPS = 0xAAAAAA };

static u32 g_ucode;
static int old_layout;


#define NS (5 * 32)
static int main_l[NS], main_r[NS], main_s[NS], auxa_l[NS], auxa_r[NS], auxa_s[NS], auxb_l[NS], auxb_r[NS], auxb_s[NS];
static u16 cmdlist[512];
static u16 compressor_pos;
u64 g_ax_voices;

static inline u32 ram(u32 a) { return 0x80000000u | (a & 0x01FFFFFFu); }
static inline s16 clamp16(s64 v) { return v < -0x8000 ? -0x8000 : v > 0x7FFF ? 0x7FFF : (s16)v; }
static void rd_ints(int *dst, u32 a, int n) { for (int i = 0; i < n; i++) dst[i] = (s32)rd32(ram(a + 4 * i)); }
static void wr_ints(u32 a, const int *src, int n) { for (int i = 0; i < n; i++) wr32(ram(a + 4 * i), (u32)src[i]); }


typedef struct {
    u32 start, end, cur;
    u16 format;
    s16 yn1, yn2, gain;
    u16 pred_scale;
    int stopped;
    AXPB *pb;
} Acc;

static u8 aram_rd(u32 a) { u8 *ar = hw_aram(); return ar ? ar[a & 0xFFFFFF] : 0; }
static void acc_set_cur(Acc *a, u32 v) { a->cur = v & 0xBFFFFFFFu; }
static void acc_set_yn2(Acc *a, s16 v) { a->yn2 = v; a->stopped = 0; }

static u16 acc_cur_sample(Acc *a) {
    u16 v = 0;
    switch (a->format & 3) {
    case 0: v = aram_rd(a->cur >> 1); v = (a->cur & 1) ? (v & 0xF) : (v >> 4); break;
    case 1: v = aram_rd(a->cur); break;
    case 2: v = (u16)((aram_rd(a->cur * 2) << 8) | aram_rd(a->cur * 2 + 1)); break;
    default: break;
    }
    return v;
}

static void acc_end_exception(Acc *a) {
    AXPB *pb = a->pb;
    if (pb->audio_addr.looping) {
        a->pred_scale = pb->adpcm_loop_info.pred_scale & 0x7F;
        if (pb->is_stream != 1) { a->yn1 = (s16)pb->adpcm_loop_info.yn1; acc_set_yn2(a, (s16)pb->adpcm_loop_info.yn2); }
        else { acc_set_yn2(a, a->yn2); pb->loop_counter++; }
    } else {
        pb->running = 0;
    }
}

static s16 acc_read_sample(Acc *a, const s16 *coefs) {
    if (a->stopped) return 0;
    s16 raw = (s16)acc_cur_sample(a);
    int ci = (a->pred_scale >> 4) & 7;
    s32 c1 = coefs[ci * 2], c2 = coefs[ci * 2 + 1];
    s16 val = 0;
    int step = 0;
    switch ((a->format >> 2) & 3) {
    case 0: {
        raw &= 0xF;
        int scale = 1 << (a->pred_scale & 0xF);
        if (raw >= 8) raw -= 16;
        s32 v = scale * raw + ((0x400 + c1 * a->yn1 + c2 * a->yn2) >> 11);
        val = clamp16(v);
        step = 2;
        a->yn2 = a->yn1; a->yn1 = val;
        a->cur += 1;
        if ((a->end & 0xF) == 0 && a->cur == a->end) a->cur = a->start + 1;
        else if ((a->end & 0xF) == 1 && a->cur == a->end - 1) a->cur = a->start;
        else if ((a->cur & 15) == 0) { a->pred_scale = aram_rd((a->cur & ~15u) >> 1) & 0x7F; a->cur += 2; step += 2; }
        break;
    }
    case 1: case 2: case 3: {
        int sh = 0;
        switch ((a->format >> 4) & 3) { case 0: sh = 11; break; case 1: sh = 0; break; case 2: sh = 16; break; }
        s32 v = (((s32)a->gain * raw) >> sh) + ((c1 * a->yn1) >> sh) + ((c2 * a->yn2) >> sh);
        val = (s16)v;
        a->yn2 = a->yn1; a->yn1 = val;
        step = 2;
        if (((a->format >> 2) & 3) != 1) a->cur += 1;
        break;
    }
    }
    if (a->cur == a->end + step - 1) {
        a->cur = a->start;
        a->stopped = 1;
        acc_end_exception(a);
    }
    acc_set_cur(a, a->cur);
    return val;
}









static int ax_hq = -1;
static s32 hq_tab[6][128][4];
static const double hq_cut[6] = {0.5, 0.75, 1.0, 0.375, 0.25, 0.1875};
static void hq_init(void) {
    for (int c = 0; c < 6; c++)
        for (int ph = 0; ph < 128; ph++) {
            double f = ph / 128.0, w[4], sum = 0, fc = hq_cut[c];
            for (int k = 0; k < 4; k++) {
                double d = (k - 1) - f, ad = fabs(d);
                if (fc >= 1.0) {

                    w[k] = ad < 1 ? 1.5 * ad * ad * ad - 2.5 * ad * ad + 1 : ad < 2 ? -0.5 * ad * ad * ad + 2.5 * ad * ad - 4 * ad + 2 : 0;
                } else {
                    double x = 3.14159265358979 * fc * d, sinc = d == 0 ? 1.0 : sin(x) / x;
                    double win = ad >= 2 ? 0 : 0.42 + 0.5 * cos(3.14159265358979 * d / 2) + 0.08 * cos(2 * 3.14159265358979 * d / 2);
                    w[k] = fc * sinc * win;
                }
                sum += w[k];
            }
            for (int k = 0; k < 4; k++) hq_tab[c][ph][k] = (s32)lround(w[k] / sum * 16384.0);
        }
}
int ax_hq_on(void) {
    if (ax_hq < 0) { const char *e = getenv("AX_HQ"); ax_hq = e && atoi(e) > 0; if (ax_hq) hq_init(); }
    return ax_hq;
}
void ax_test_set_hq(int on) { ax_hq = on; if (on) hq_init(); }
void ax_set_hq(int on) { static int made; if (on && !made) { hq_init(); made = 1; } ax_hq = on ? 1 : 0; }
static const s32 (*hq_pick(int coef_select, u32 ratio))[4] {
    int c = coef_select <= 2 ? coef_select : 2;
    if (ratio > 0x10000) {
        double r = ratio / 65536.0, want = hq_cut[c] / r; int best = c;
        for (int i = 0; i < 6; i++) if (hq_cut[i] <= want + 1e-9 && (hq_cut[best] > want + 1e-9 || hq_cut[i] > hq_cut[best])) best = i;
        c = best;
    }
    return hq_tab[c];
}

static u32 resample(Acc *acc, AXPB *pb, s16 *out, u32 count, s16 *last, u32 pos, u32 ratio, int srctype) {
    if (srctype == 0 && ax_hq_on()) {
        s16 t[4]; for (int k = 0; k < 4; k++) t[k] = last[k];
        const s32 (*tab)[4] = hq_pick(pb->coef_select, ratio);
        for (u32 i = 0; i < count; i++) {
            pos += ratio;
            while (pos >= 0x10000) { t[0] = t[1]; t[1] = t[2]; t[2] = t[3]; t[3] = acc_read_sample(acc, pb->adpcm.coefs); pos -= 0x10000; }
            const s32 *c = tab[(pos & 0xFFFF) >> 9];
            s64 a = (s64)c[0] * t[0] + (s64)c[1] * t[1] + (s64)c[2] * t[2] + (s64)c[3] * t[3];
            out[i] = clamp16((a + 8192) >> 14);
        }
        for (int k = 0; k < 4; k++) last[k] = t[k];
        return pos;
    }
    if (srctype == 0 || srctype == 1) {
        s16 t[4]; u32 idx = 0;
        for (int k = 0; k < 4; k++) t[idx++ & 3] = last[k];
        for (u32 i = 0; i < count; i++) {
            pos += ratio;
            while (pos >= 0x10000) { t[idx++ & 3] = acc_read_sample(acc, pb->adpcm.coefs); pos -= 0x10000; }
            u16 fr = pos & 0xFFFF, inv = (u16)-fr;
            s16 s;
            if (fr) { s32 s0 = t[idx++ & 3], s1 = t[idx++ & 3]; s = (s16)((s0 * inv + s1 * fr) >> 16); idx += 2; }
            else { s = t[idx++ & 3]; idx += 3; }
            out[i] = s;
        }
        last[3] = t[--idx & 3]; last[2] = t[--idx & 3]; last[1] = t[--idx & 3]; last[0] = t[--idx & 3];
    } else {
        for (u32 i = 0; i < count; i++) out[i] = acc_read_sample(acc, pb->adpcm.coefs);
        memcpy(last, out + count - 4, 8);
    }
    return pos;
}

static void get_input(AXPB *pb, s16 *samples, u32 count) {
    Acc acc = {0};
    acc.pb = pb;
    acc.start = HILO(pb->audio_addr.loop_addr) & 0x3FFFFFFFu;
    acc.end = HILO(pb->audio_addr.end_addr) & 0x3FFFFFFFu;
    acc_set_cur(&acc, HILO(pb->audio_addr.cur_addr));
    acc.format = pb->audio_addr.sample_format;
    acc.yn1 = pb->adpcm.yn1; acc_set_yn2(&acc, pb->adpcm.yn2);
    acc.gain = (s16)pb->adpcm.gain;
    acc.pred_scale = pb->adpcm.pred_scale & 0x7F;
    u32 pos = resample(&acc, pb, samples, count, pb->src.last_samples, pb->src.cur_addr_frac, HILO(pb->src.ratio),
                       pb->src_type);
    pb->src.cur_addr_frac = pos & 0xFFFF;
    pb->audio_addr.cur_addr_hi = (u16)(acc.cur >> 16);
    pb->audio_addr.cur_addr_lo = (u16)acc.cur;
    pb->adpcm.yn1 = acc.yn1; pb->adpcm.yn2 = acc.yn2;
    pb->adpcm.pred_scale = acc.pred_scale;
}




int smix_active(void); int smix_delta_q12(int cls);
void smix_frame(const s16 *l, const s16 *r, const s32 *dl, const s32 *dr, const s32 *ul, const s32 *ur, const s32 *px, int n);
int smix_get(int cls); int smix_up_q12(int cls); int smix_spatial(void); int smix_objects(void); int smix_obj_lift(void); int smix_spatial_wide(void); int smix_room_gains(int *gl, int *gr);
static int d_l[5 * 32], d_r[5 * 32], d_s[5 * 32], d_on;
static int u_l[5 * 32], u_r[5 * 32];
static int d_s_prev[5 * 32]; static u32 d_s_prev_addr;




static int p_x[SX_ALL * 5 * 32], sp_on;






static int so_on; static u32 so_pb[SOBJ_N]; static int so_idle[SOBJ_N]; static u32 cur_pb;
static unsigned long long so_frames, so_voice_frames, so_bed_frames; static int so_most;
#define SO_FREE 8
static int sobj_slot(u32 pb) {
    int free_k = -1;
    for (int k = 0; k < SOBJ_N; k++) { if (so_pb[k] == pb) { so_idle[k] = 0; return k; } if (!so_pb[k] && free_k < 0) free_k = k; }
    if (free_k >= 0) { so_pb[free_k] = pb; so_idle[free_k] = 0; }
    return free_k;
}
static void sobj_age(void) {
    int busy = 0;
    for (int k = 0; k < SOBJ_N; k++) if (so_pb[k]) { if (++so_idle[k] > SO_FREE) so_pb[k] = 0; else busy++; }
    if (busy > so_most) so_most = busy;
    if (busy) so_frames++;
}
static int rm_on, rm_q12, rm_gl[12], rm_gr[12], rm_ok[2], rm_n[2];
static double rm_fr[2], rm_er[2], rm_eo[2]; static unsigned long long rm_moved[2], rm_frames;
static u32 up_last;
static const int sp_ang[7] = {-150, -90, -30, 0, 30, 90, 150}, sp_ch[7] = {4, 6, 0, 2, 1, 7, 5};
#define SP_D2R 0.017453293f


int sp_azimuth(int vl, int vr, int vs, int wide) {
    float f = (float)(vl + vr), p = f > 0 ? (float)(vr - vl) / f : 0, af = p * (wide ? 60.f : 30.f) * SP_D2R;
    float x = f * sinf(af), y = f * cosf(af) - (float)vs * 1.4142136f;
    if (x == 0 && y == 0) return 0;
    return (int)lrintf(atan2f(x, y) / SP_D2R);
}


void sp_gains(int az, int hq, int *g) {
    for (int c = 0; c < 12; c++) g[c] = 0;
    int a = az < -150 ? az + 360 : az, k;
    for (k = 0; k < 6 && !(a >= sp_ang[k] && a <= sp_ang[k + 1]); k++) ;
    int a1, a2, c1, c2;
    if (k < 6) { a1 = sp_ang[k]; a2 = sp_ang[k + 1]; c1 = sp_ch[k]; c2 = sp_ch[k + 1]; }
    else { a1 = 150; a2 = 210; c1 = 5; c2 = 4; }
    float t = (float)(a - a1) / (float)(a2 - a1);
    float h = hq < 0 ? 0 : hq > 4096 ? 1 : hq / 4096.f, ge = 32768.f * sqrtf(1 - h), gh = 32768.f * sqrtf(h);
    g[c1] += (int)lrintf(ge * cosf(t * 1.5707963f)); g[c2] += (int)lrintf(ge * sinf(t * 1.5707963f));
    if (gh > 0) {
        float r = 0.5f + 0.5f * sinf(az * SP_D2R), f = 0.5f + 0.5f * cosf(az * SP_D2R);
        float w[4] = {f * (1 - r), f * r, (1 - f) * (1 - r), (1 - f) * r};
        for (int c = 0; c < 4; c++) g[8 + c] = (int)lrintf(gh * sqrtf(w[c]));
    }
}
static void mix_add(int *out, const s16 *in, u32 count, VolumeData *vd, s16 *dpop, int ramp, int *sd, int dq, int *su, int uq) {
    u16 vol = vd->volume, delta = ramp ? vd->volume_delta : 0;
    for (u32 i = 0; i < count; i++) {
        s64 s = ((s64)in[i] * vol) >> 15;
        s16 s16v = clamp16((s32)s);
        out[i] += s16v;
        if (sd) sd[i] += (s16v * dq + 2048) >> 12;
        if (su) su[i] += (s16v * uq + 2048) >> 12;
        vol += delta;
        *dpop = s16v;
    }
    vd->volume = vol;
}


static int voice_class(u32 pb_addr, const AXPB *pb);
static int vprobe; static void vprobe_note(const AXPB *pb, int cls);
static void pair_scan(u32 pb_addr);

static u32 mixer_bits(u32 mc) {
    u32 r = 0;
    if (old_layout) {
        if (mc & 0x10) {
            r |= MIX_MAIN_L | MIX_MAIN_R;
            if ((mc & 6) == 0) r |= MIX_AUXB_L | MIX_AUXB_R;
            if ((mc & 7) == 1) r |= MIX_AUXA_L | MIX_AUXA_R | MIX_AUXA_S;
        } else {
            r |= MIX_MAIN_L | MIX_MAIN_R;
            if (mc & 1) r |= MIX_AUXA_L | MIX_AUXA_R;
            if (mc & 2) r |= MIX_AUXB_L | MIX_AUXB_R;
            if (mc & 4) { r |= MIX_MAIN_S; if (r & MIX_AUXA_L) r |= MIX_AUXA_S; if (r & MIX_AUXB_L) r |= MIX_AUXB_S; }
        }
        if (mc & 8) r |= MIX_ALL_RAMPS;
        return r;
    }
    if (mc & 0x0001) r |= MIX_MAIN_L;
    if (mc & 0x0002) r |= MIX_MAIN_R;
    if (mc & 0x0004) r |= MIX_MAIN_S;
    if (mc & 0x0008) r |= MIX_MAIN_L_RAMP | MIX_MAIN_R_RAMP | MIX_MAIN_S_RAMP;
    if (mc & 0x0010) r |= MIX_AUXA_L;
    if (mc & 0x0020) r |= MIX_AUXA_R;
    if (mc & 0x0040) r |= MIX_AUXA_L_RAMP | MIX_AUXA_R_RAMP;
    if (mc & 0x0080) r |= MIX_AUXA_S;
    if (mc & 0x0100) r |= MIX_AUXA_S_RAMP;
    if (mc & 0x0200) r |= MIX_AUXB_L;
    if (mc & 0x0400) r |= MIX_AUXB_R;
    if (mc & 0x0800) r |= MIX_AUXB_L_RAMP | MIX_AUXB_R_RAMP;
    if (mc & 0x1000) r |= MIX_AUXB_S;
    if (mc & 0x2000) r |= MIX_AUXB_S_RAMP;
    return r;
}

static void process_voice(AXPB *pb, int ms, u32 m, int cls) {
    if (pb->running != 1) return;
    g_ax_voices++;
    s16 smp[32];
    get_input(pb, smp, 32);
    for (int i = 0; i < 32; i++) {
        s32 v = ((s32)smp[i] * (s32)pb->vol_env.cur_volume) >> 15;
        smp[i] = clamp16(v);
        pb->vol_env.cur_volume += pb->vol_env.cur_volume_delta;
    }
    if (!old_layout && pb->lpf.on)
        for (int i = 0; i < 32; i++)
            pb->lpf.yn1 = smp[i] = clamp16(((s32)pb->lpf.a0 * smp[i] + (s32)pb->lpf.b0 * pb->lpf.yn1) >> 15);
    int o = ms * 32;
    int dq = d_on ? smix_delta_q12(cls) : 0, uq = d_on ? smix_up_q12(cls) : 0;
    int dqs = d_on ? (smix_get(cls) * 4096) / 100 - 4096 : 0;

    int place = sp_on && cls != 0 && !(old_layout && (pb->mixer_control & 0x10));
    int pv0[3] = {0, 0, 0}, pqe = dq + 4096, pqu = uq;
    if (place) {
        pv0[0] = (m & MIX_MAIN_L) ? pb->mixer.main_left.volume : 0;
        pv0[1] = (m & MIX_MAIN_R) ? pb->mixer.main_right.volume : 0;
        pv0[2] = (m & MIX_MAIN_S) ? pb->mixer.main_surround.volume : 0;
        dq = -4096; uq = 0; dqs = -4096;
    }
#define MIX(F, BUF, VD, DP) if (m & MIX_##F) mix_add(BUF + o, smp, 32, &pb->mixer.VD, &pb->dpop.DP, (m & MIX_##F##_RAMP) != 0, NULL, 0, NULL, 0)
#define MIXD(F, BUF, VD, DP, DB, Q, UB) if (m & MIX_##F) mix_add(BUF + o, smp, 32, &pb->mixer.VD, &pb->dpop.DP, (m & MIX_##F##_RAMP) != 0, Q ? DB + o : NULL, Q, uq && UB ? UB + o : NULL, uq)
    int *no_up = NULL;
    MIXD(MAIN_L, main_l, main_left, main_left, d_l, dq, u_l);
    MIXD(MAIN_R, main_r, main_right, main_right, d_r, dq, u_r);
    MIXD(MAIN_S, main_s, main_surround, main_surround, d_s, dqs, no_up);
#undef MIXD
    if (place && (pv0[0] | pv0[1] | pv0[2]) && so_on) {
        int k = sobj_slot(cur_pb);
        if (k >= 0) {
            int pv1[3] = {(m & MIX_MAIN_L) ? pb->mixer.main_left.volume : 0, (m & MIX_MAIN_R) ? pb->mixer.main_right.volume : 0,
                          (m & MIX_MAIN_S) ? pb->mixer.main_surround.volume : 0};
            float a0 = sqrtf((float)pv0[0] * pv0[0] + (float)pv0[1] * pv0[1] + (float)pv0[2] * pv0[2]),
                  a1 = sqrtf((float)pv1[0] * pv1[0] + (float)pv1[1] * pv1[1] + (float)pv1[2] * pv1[2]);
            float lev = (pqe + pqu) / 4096.f / 32768.f;
            int az = sp_azimuth(pv0[0], pv0[1], pv0[2], smix_spatial_wide());
            int el = smix_obj_lift() && pqe + pqu > 0 ? sobj_el_for_share((pqu * 4096) / (pqe + pqu)) : 0;
            int *q = p_x + (SX_BED + k) * NS + o, *pos = p_x + (SX_BED + SOBJ_N + k) * NS + o;
            for (int i = 0; i < 32; i++) { float amp = a0 + (a1 - a0) * i / 32.f;
                q[i] += (int)((float)smp[i] * amp * lev); pos[i] = sobj_pos(az, el); }
            so_voice_frames++;
            pv0[0] = pv0[1] = pv0[2] = 0;
        } else so_bed_frames++;
    }
    if (place && (pv0[0] | pv0[1] | pv0[2])) {
        int pv1[3] = {(m & MIX_MAIN_L) ? pb->mixer.main_left.volume : 0, (m & MIX_MAIN_R) ? pb->mixer.main_right.volume : 0,
                      (m & MIX_MAIN_S) ? pb->mixer.main_surround.volume : 0};
        float a0 = sqrtf((float)pv0[0] * pv0[0] + (float)pv0[1] * pv0[1] + (float)pv0[2] * pv0[2]),
              a1 = sqrtf((float)pv1[0] * pv1[0] + (float)pv1[1] * pv1[1] + (float)pv1[2] * pv1[2]);
        int tot = pqe + pqu, g[12];
        sp_gains(sp_azimuth(pv0[0], pv0[1], pv0[2], smix_spatial_wide()), tot > 0 ? (pqu * 4096) / tot : 0, g);
        float lev = tot / 4096.f / 32768.f / 32768.f;
        for (int c = 0; c < 12; c++) {
            if (!g[c]) continue;
            int *q = p_x + c * NS + o;
            for (int i = 0; i < 32; i++) { float amp = a0 + (a1 - a0) * i / 32.f;
                q[i] += (int)((float)smp[i] * amp * (float)g[c] * lev); }
        }
    }
    MIX(AUXA_L, auxa_l, auxA_left, auxA_left);
    MIX(AUXA_R, auxa_r, auxA_right, auxA_right);
    MIX(AUXA_S, auxa_s, auxA_surround, auxA_surround);
    MIX(AUXB_L, auxb_l, auxB_left, auxB_left);
    MIX(AUXB_R, auxb_r, auxB_right, auxB_right);
    MIX(AUXB_S, auxb_s, auxB_surround, auxB_surround);
#undef MIX
}

static void read_pb(u32 a, AXPB *pb) {
    u16 *w = (u16 *)pb;
    memset(pb, 0, sizeof *pb);
    if (!old_layout) { for (int i = 0; i < PB_WORDS_USED; i++) w[i] = (u16)rd16(ram(a + 2 * i)); return; }
    int lpf = (int)(offsetof(AXPB, lpf) / 2), lc = (int)(offsetof(AXPB, loop_counter) / 2);
    for (int i = 0; i < lpf; i++) w[i] = (u16)rd16(ram(a + 2 * i));
    for (int i = lc; i < PB_WORDS_USED; i++) w[i] = (u16)rd16(ram(a + 2 * (i - (lc - lpf))));
}
static void write_pb(u32 a, const AXPB *pb) {
    const u16 *w = (const u16 *)pb;
    if (!old_layout) { for (int i = 0; i < PB_WORDS_USED; i++) wr16(ram(a + 2 * i), w[i]); return; }
    int lpf = (int)(offsetof(AXPB, lpf) / 2), lc = (int)(offsetof(AXPB, loop_counter) / 2);
    for (int i = 0; i < lpf; i++) wr16(ram(a + 2 * i), w[i]);
    for (int i = lc; i < PB_WORDS_USED; i++) wr16(ram(a + 2 * (i - (lc - lpf))), w[i]);
}


static int ax_trace = -1;
static struct { u32 addr; u16 running; } trace_tab[256];
static void trace_voice(u32 a, const AXPB *pb, const char *when) {
    if (ax_trace < 0) ax_trace = getenv("AX_TRACE") != NULL;
    if (!ax_trace) return;
    int k = (a >> 4) & 255;
    if (trace_tab[k].addr == a && trace_tab[k].running == pb->running) return;
    trace_tab[k].addr = a; trace_tab[k].running = pb->running;
    fprintf(stderr, "[ax] voice %08x %s run=%u fmt=%02x stream=%u loop=%u start=%08x end=%08x cur=%08x ratio=%08x vol=%04x mc=%04x lc=%u\n",
            a, when, pb->running, pb->audio_addr.sample_format, pb->is_stream, pb->audio_addr.looping,
            HILO(pb->audio_addr.loop_addr), HILO(pb->audio_addr.end_addr), HILO(pb->audio_addr.cur_addr),
            HILO(pb->src.ratio), (u16)pb->vol_env.cur_volume, pb->mixer_control, pb->loop_counter);
}


void snd_log_voice(u32 a, unsigned running, u32 cur, unsigned fmt, unsigned loop, unsigned stream, u32 ratio) __attribute__((weak));
static void sound_log(u32 a, const AXPB *pb) {
    if (snd_log_voice) snd_log_voice(a, pb->running, HILO(pb->audio_addr.cur_addr), pb->audio_addr.sample_format,
                                     pb->audio_addr.looping, pb->is_stream, HILO(pb->src.ratio));
}

static u32 pb_seen[16]; static int pb_seen_n;
extern const u32 g_musyx_fx_off __attribute__((weak)); static int mx_state; extern Ctx *g_ctx __attribute__((weak));
static void process_pb_list(u32 pb_addr) {
    AXPB pb;
    int guard = 0;
    pb_seen_n = 0;
    if (mx_state == 0 && &g_musyx_fx_off && (d_on || vprobe > 0)) for (u32 q = pb_addr; q && pb_seen_n < 16; ) { pb_seen[pb_seen_n++] = q; AXPB t; read_pb(q, &t); q = HILO(t.next_pb); if (pb_seen_n > 1 && q == pb_seen[0]) break; }
    if (d_on || vprobe > 0) pair_scan(pb_addr);
    while (pb_addr && guard++ < 512) {
        read_pb(pb_addr, &pb);
        { extern void bb_voice(u32 a, unsigned running, unsigned fmt, u32 cur, u32 ratio) __attribute__((weak));
          if (bb_voice) bb_voice(pb_addr, pb.running, pb.audio_addr.sample_format, HILO(pb.audio_addr.cur_addr), HILO(pb.src.ratio)); }
        trace_voice(pb_addr, &pb, "in ");
        u16 upd[64];
        u32 ua = HILO(pb.updates.data);
        for (int i = 0; i < 64; i++) upd[i] = ua ? (u16)rd16(ram(ua + 2 * i)) : 0;
        for (int ms = 0; ms < 5; ms++) {
            u32 start = 0;
            for (int i = 0; i < ms; i++) start += pb.updates.num_updates[i];
            u32 cnt = pb.updates.num_updates[ms];
            if (start < 32 && cnt <= 32 - start)
                for (u32 i = start; i < start + cnt; i++) {
                    u16 off = upd[2 * i], val = upd[2 * i + 1];
                    if (off < sizeof(AXPB) / 2) ((u16 *)&pb)[off] = val;
                }
            if (vprobe) vprobe_note(&pb, voice_class(pb_addr, &pb));
            cur_pb = pb_addr;
            process_voice(&pb, ms, mixer_bits(pb.mixer_control), d_on ? voice_class(pb_addr, &pb) : 0);
        }
        trace_voice(pb_addr, &pb, "out");
        sound_log(pb_addr, &pb);
        write_pb(pb_addr, &pb);
        pb_addr = HILO(pb.next_pb);
    }
}









#define NPAIR 16
static u32 pair_addr[NPAIR]; static int pair_n;
static int hard_side(const AXPB *pb) {
    u32 l = pb->mixer.main_left.volume, r = pb->mixer.main_right.volume;
    if (l > 0x800 && r * 16 < l) return 1;
    if (r > 0x800 && l * 16 < r) return 2;
    return 0;
}
static void pair_scan(u32 pb_addr) {
    struct { u32 a, ratio, vol, len, rel; u16 fmt; int side, used; } c[64]; int n = 0, guard = 0;
    AXPB pb;
    pair_n = 0;
    while (pb_addr && guard++ < 512 && n < 64) {
        read_pb(pb_addr, &pb);
        int side = pb.running == 1 && pb.audio_addr.looping ? hard_side(&pb) : 0;
        if (side) { c[n].a = pb_addr; c[n].ratio = HILO(pb.src.ratio); c[n].fmt = pb.audio_addr.sample_format; c[n].side = side; c[n].used = 0;
                    u32 lo = HILO(pb.audio_addr.loop_addr) & 0x3FFFFFFFu;
                    c[n].len = (HILO(pb.audio_addr.end_addr) & 0x3FFFFFFFu) - lo;
                    c[n].rel = (HILO(pb.audio_addr.cur_addr) & 0x3FFFFFFFu) - lo;
                    c[n].vol = (side == 1 ? pb.mixer.main_left.volume : pb.mixer.main_right.volume) * (u32)(u16)pb.vol_env.cur_volume >> 15; n++; }
        pb_addr = HILO(pb.next_pb);
    }
    for (int i = 0; i < n; i++) for (int j = i + 1; j < n && !c[i].used; j++) {
        if (c[j].used || c[i].side == c[j].side || c[i].ratio != c[j].ratio || c[i].fmt != c[j].fmt || c[i].len != c[j].len) continue;
        u32 d = c[i].rel > c[j].rel ? c[i].rel - c[j].rel : c[j].rel - c[i].rel;
        if (d > 32) continue;
        u32 a = c[i].vol, b = c[j].vol;
        if (a * 4 < b * 3 || b * 4 < a * 3) continue;
        if (pair_n + 2 <= NPAIR) { pair_addr[pair_n++] = c[i].a; pair_addr[pair_n++] = c[j].a; c[i].used = c[j].used = 1; }
    }
}







extern const s32 g_musyx_sv_r13 __attribute__((weak));
extern const u32 g_musyx_sv_size __attribute__((weak)), g_musyx_fx_off __attribute__((weak));

static u32 mx_pb0, mx_pbs, mx_tab, mx_tabs, mx_n, mx_tries, mx_next;
static unsigned long long mx_music, mx_fx;
static u32 mx_gcd(u32 a, u32 b) { while (b) { u32 t = a % b; a = b; b = t; } return a; }
void musyx_test_reset(void) { mx_state = 0; mx_tries = 0; mx_next = 0; }

static void musyx_find(const u32 *pbs, int n) {
    if (n < 2) return;
    u32 lo = pbs[0], s = 0;
    for (int i = 1; i < n; i++) { if (pbs[i] < lo) lo = pbs[i]; }
    for (int i = 0; i < n; i++) if (pbs[i] != lo) s = mx_gcd(s, pbs[i] > lo ? pbs[i] - lo : lo - pbs[i]);
    if (s < 0xC0 || s > 0x400 || (s & 31)) return;
    for (u32 a = 0x80000000u; a < 0x81800000u; a += 4) {
        if (rd32(a) != lo) continue;
        for (u32 t = 8; t <= 0x400; t += 4) {
            if (rd32(a + t) != lo + s || rd32(a + 2 * t) != lo + 2 * s) continue;
            u32 x = a;
            while (x >= 0x80000000u + t && rd32(x - t) == rd32(x) - s) x -= t;
            u32 k = 0; while (k < 256 && rd32(x + k * t) == rd32(x) + k * s) k++;
            if (k < 4) continue;
            mx_tab = x; mx_tabs = t; mx_pb0 = rd32(x); mx_pbs = s; mx_n = k; mx_state = 1;
            fprintf(stderr, "[musyx] music voices found: %u voices, PBs %08x + n*%x (table %08x step %x)\n", k, mx_pb0, s, x, t);
            return;
        }
    }
}

static int musyx_class(u32 pb_addr) {
    if (!&g_musyx_fx_off || mx_state < 0 || !&g_ctx || !g_ctx) return -1;
    if (mx_state == 0) {
        u32 pbs[16]; int n = 0;
        for (int i = 0; i < pb_seen_n && n < 16; i++) pbs[n++] = pb_seen[i];
        if (++mx_next < 200) return -1;
        mx_next = 0;
        musyx_find(pbs, n);
        if (mx_state == 0 && ++mx_tries >= 30) { mx_state = -1; fprintf(stderr, "[musyx] voice table not found - music follows Effects as before\n"); }
        if (mx_state != 1) return -1;
    }
    if (pb_addr < mx_pb0 || (pb_addr - mx_pb0) % mx_pbs) return -1;
    u32 v = (pb_addr - mx_pb0) / mx_pbs;
    if (v >= mx_n || rd32(mx_tab + v * mx_tabs) != pb_addr) return -1;
    u32 sv = rd32(g_ctx->r[13] + (u32)g_musyx_sv_r13);
    if (sv < 0x80000000u || sv >= 0x81800000u) return -1;
    int fx = rd8(sv + v * g_musyx_sv_size + g_musyx_fx_off);
    if (fx > 1) {
        static int bad; if (++bad > 50) { mx_state = -1; fprintf(stderr, "[musyx] voice flags look wrong - music follows Effects as before\n"); }
        return -1;
    }
    if (fx) mx_fx++; else mx_music++;
    return fx ? 2 : 0;
}
static int voice_class(u32 pb_addr, const AXPB *pb) {
    for (int i = 0; i < pair_n; i++) if (pair_addr[i] == pb_addr) return 0;
    if (!pb->is_stream) { int m = musyx_class(pb_addr); return m >= 0 ? m : 2; }
    u32 l = pb->mixer.main_left.volume, r = pb->mixer.main_right.volume;
    if (l * 4 < r || r * 4 < l) return 0;
    return 1;
}




static int vprobe = -1;
static double rev_e[2], out_e; static unsigned long long rev_frames;
static struct VProbe { u32 start; u16 stream, loop, fmt, mc; u32 ms, left, right, mid, silent; int cls; double mainv, auxv, surrv; u32 sms, dpl2ms; } vp[512];
static unsigned long long vprobe_cmd[0x20];
static void vprobe_dump(void) {
    static int done; if (done++) return;
    u32 tot[3] = {0, 0, 0}; int n = 0;
    for (int i = 0; i < 512; i++) if (vp[i].ms) { n++; tot[vp[i].cls] += vp[i].ms; }
    fprintf(stderr, "[voiceprobe] AX %d sounds; ms by slider: music %u, voices %u, effects %u; ucode %08x old_layout %d; commands: set_lr %llu opposite_lr %llu auxb_lr %llu send_aux_mix %llu compressor %llu\n",
            n, tot[0], tot[1], tot[2], g_ucode, old_layout, vprobe_cmd[0x07], vprobe_cmd[0x11], vprobe_cmd[0x10], vprobe_cmd[0x13], vprobe_cmd[0x12]);
    { char all[400] = ""; int o = 0;
      for (int c = 0; c < 0x20; c++) if (vprobe_cmd[c] && o < 360) o += snprintf(all + o, sizeof all - o, " %02x:%llu", c, vprobe_cmd[c]);
      fprintf(stderr, "[voiceprobe] all commands:%s; sliders %s, placing %s\n", all, d_on ? "on" : "off", sp_on ? "on" : "off"); }
    if (so_frames) fprintf(stderr, "[voiceprobe] objects: sounds as moving objects in %llu frames (at most %d at once); %llu voice-ms on objects, %llu in the bed (no object free)\n", so_frames, so_most, so_voice_frames, so_bed_frames);
    if (mx_music + mx_fx) fprintf(stderr, "[voiceprobe] musyx: %llu music notes / %llu effects classified by the voice flag\n", mx_music, mx_fx);
    fprintf(stderr, "[voiceprobe] room echo: reverb returns aux A %.1f %% + aux B %.1f %% of the output energy (%llu frames)\n",
            out_e > 0 ? 100.0 * rev_e[0] / out_e : 0.0, out_e > 0 ? 100.0 * rev_e[1] / out_e : 0.0, rev_frames);
    if (rm_frames) fprintf(stderr, "[voiceprobe] room echo moved: aux A on %.1f %% of frames, aux B on %.1f %% (%llu frames with room echo on)\n",
                           100.0 * rm_moved[0] / rm_frames, 100.0 * rm_moved[1] / rm_frames, rm_frames);
    for (int k = 0; k < 60; k++) {
        int b = -1;
        for (int i = 0; i < 512; i++) if (vp[i].ms && (k < 40 || vp[i].stream) && (b < 0 || vp[i].ms > vp[b].ms)) b = i;
        if (b < 0) break;
        struct VProbe *v = &vp[b];
        fprintf(stderr, "[voiceprobe] start=%08x stream=%u loop=%u fmt=%02x mc=%04x ms=%u left=%u right=%u mid=%u silent=%u main=%.0f aux=%.0f surr=%.0f sms=%u dpl2=%u -> %s\n",
                v->start, v->stream, v->loop, v->fmt, v->mc, v->ms, v->left, v->right, v->mid, v->silent, v->mainv / v->ms, v->auxv / v->ms,
                v->sms ? v->surrv / v->sms : 0.0, v->sms, v->dpl2ms,
                v->cls == 0 ? "music" : v->cls == 1 ? "voices" : "effects");
        v->ms = 0;
    }
}
void ax_probe_dump(void) { if (vprobe > 0) vprobe_dump(); }
static void vprobe_note(const AXPB *pb, int cls) {
    if (vprobe < 0) { vprobe = getenv("VOICE_PROBE") != NULL; if (vprobe) atexit(vprobe_dump); }
    if (!vprobe || pb->running != 1) return;
    u32 st = HILO(pb->audio_addr.loop_addr) ^ ((u32)pb->is_stream << 31);
    u32 h = (st * 2654435761u) >> 23;
    for (int k = 0; k < 512; k++, h = (h + 1) & 511) {
        struct VProbe *v = &vp[h];
        if (v->ms && v->start != st) continue;
        if (!v->ms) { v->start = st; v->stream = pb->is_stream; v->loop = pb->audio_addr.looping; v->fmt = pb->audio_addr.sample_format; v->mc = pb->mixer_control; }
        v->ms++; v->cls = cls;
        u32 l = pb->mixer.main_left.volume, r = pb->mixer.main_right.volume;
        if (!l && !r) v->silent++; else if (l * 4 < r) v->right++; else if (r * 4 < l) v->left++; else v->mid++;
        v->mainv += (double)(l + r) * (u16)pb->vol_env.cur_volume / 65536.0;
        { u32 bits = mixer_bits(pb->mixer_control);
          if (bits & MIX_MAIN_S) { v->sms++; v->surrv += (double)pb->mixer.main_surround.volume * (u16)pb->vol_env.cur_volume / 65536.0; }
          if (old_layout && (pb->mixer_control & 0x10)) v->dpl2ms++; }
        v->auxv += (double)(pb->mixer.auxA_left.volume + pb->mixer.auxA_right.volume + pb->mixer.auxB_left.volume + pb->mixer.auxB_right.volume) * (u16)pb->vol_env.cur_volume / 65536.0;
        return;
    }
}


static void setup(u32 a) {
    int *bufs[9] = {main_l, main_r, main_s, auxa_l, auxa_r, auxa_s, auxb_l, auxb_r, auxb_s};
    for (int i = 0; i < 9; i++) {
        s32 v = (s32)(((u32)rd16(ram(a + 6 * i)) << 16) | rd16(ram(a + 6 * i + 2)));
        s16 d = (s16)rd16(ram(a + 6 * i + 4));
        for (int j = 0; j < NS; j++) bufs[i][j] = v ? v + j * d : 0;
    }
    if (d_on) { memset(d_l, 0, sizeof d_l); memset(d_r, 0, sizeof d_r); memset(d_s, 0, sizeof d_s); memset(u_l, 0, sizeof u_l); memset(u_r, 0, sizeof u_r); }
    if (sp_on || rm_on) memset(p_x, 0, sizeof p_x);
    if (so_on) sobj_age();
    up_last = 0;
}
static void dl_and_vol_mix(u32 a, u16 vm, u16 va, u16 vb) {
    int *b[3][3] = {{main_l, main_r, main_s}, {auxa_l, auxa_r, auxa_s}, {auxb_l, auxb_r, auxb_s}};
    u16 vol[3] = {vm, va, vb};
    for (int i = 0; i < 3; i++) {
        u32 p = a;
        for (int j = 0; j < 3; j++)
            for (int k = 0; k < NS; k++, p += 4) b[i][j][k] += (s32)(((s64)(s32)rd32(ram(p)) * vol[i]) >> 15);
    }
}
static int up_d_l[NS], up_d_r[NS], up_d_s[NS], up_u_l[NS], up_u_r[NS]; static u32 up_addr;


static void rev_note(int id, const int *t) { if (vprobe > 0) for (int i = 0; i < NS; i++) rev_e[id] += (double)t[i] * t[i]; }






#define RM_MAX_PCT 40
#define RM_WARM 8
static void room_move(int id, int side, const int *t) {
    if (!rm_on) return;
    for (int i = 0; i < NS; i++) rm_fr[id] += (double)t[i] * t[i];
    if (!rm_ok[id]) return;
    int *d = side ? d_r : d_l; const int *g = side ? rm_gr : rm_gl;
    for (int i = 0; i < NS; i++) {
        int m = (int)(((s64)t[i] * rm_q12) >> 12);
        if (!m) continue;
        d[i] -= m;
        for (int c = 4; c < 12; c++) if (g[c]) p_x[c * NS + i] += (int)(((s64)m * g[c]) >> 15);
    }
}
static void room_frame(double out) {
    for (int id = 0; id < 2; id++) {
        if (rm_n[id] == 0) { rm_er[id] = rm_fr[id]; rm_eo[id] = out; } else { rm_er[id] += (rm_fr[id] - rm_er[id]) / 64; rm_eo[id] += (out - rm_eo[id]) / 64; }
        if (rm_n[id] < RM_WARM) rm_n[id]++;
        rm_ok[id] = rm_n[id] >= RM_WARM && rm_er[id] * 100 < rm_eo[id] * RM_MAX_PCT;
        rm_moved[id] += rm_ok[id] && rm_fr[id] > 0; rm_fr[id] = 0;
    }
    rm_frames++;
}
static void mix_aux(int id, u32 wa, u32 ra) {
    int *b[3];
    if (id == 0) { b[0] = auxa_l; b[1] = auxa_r; b[2] = auxa_s; } else { b[0] = auxb_l; b[1] = auxb_r; b[2] = auxb_s; }
    if (wa) for (int i = 0; i < 3; i++, wa += NS * 4) wr_ints(wa, b[i], NS);
    int t[NS], own = up_last && ra == up_last;

    rd_ints(t, ra, NS); for (int i = 0; i < NS; i++) main_l[i] += t[i]; if (!own) { rev_note(id, t); room_move(id, 0, t); }
    rd_ints(t, ra + NS * 4, NS); for (int i = 0; i < NS; i++) main_r[i] += t[i]; if (!own) { rev_note(id, t); room_move(id, 1, t); }
    rd_ints(t, ra + 2 * NS * 4, NS); for (int i = 0; i < NS; i++) main_s[i] += t[i];
    if (d_on && up_addr && ra == up_addr)
        for (int i = 0; i < NS; i++) { d_l[i] += up_d_l[i]; d_r[i] += up_d_r[i]; d_s[i] += up_d_s[i]; u_l[i] += up_u_l[i]; u_r[i] += up_u_r[i]; }
}



static void upload_lrs(u32 a) {
    wr_ints(a, main_l, NS); wr_ints(a + NS * 4, main_r, NS); wr_ints(a + 2 * NS * 4, main_s, NS);
    up_addr = 0; up_last = a;
    if (d_on) { up_addr = a; memcpy(up_d_l, d_l, sizeof up_d_l); memcpy(up_d_r, d_r, sizeof up_d_r); memcpy(up_d_s, d_s, sizeof up_d_s);
                memcpy(up_u_l, u_l, sizeof up_u_l); memcpy(up_u_r, u_r, sizeof up_u_r); }
}
static void set_main_lr(u32 a) {
    int t[NS]; rd_ints(t, a, NS);
    for (int i = 0; i < NS; i++) { main_l[i] = t[i]; main_r[i] = t[i]; main_s[i] = 0; }
    int carry = d_on && a == d_s_prev_addr;
    if (d_on) for (int i = 0; i < NS; i++) { d_l[i] = d_r[i] = carry ? d_s_prev[i] : 0; d_s[i] = 0; u_l[i] = u_r[i] = 0; }
}
static void set_opposite_lr(u32 a) {
    int t[NS]; rd_ints(t, a, NS);
    for (int i = 0; i < NS; i++) { main_l[i] = -t[i]; main_r[i] = t[i]; main_s[i] = 0; }
    int carry = d_on && a == d_s_prev_addr;
    if (d_on) for (int i = 0; i < NS; i++) { d_l[i] = carry ? -d_s_prev[i] : 0; d_r[i] = carry ? d_s_prev[i] : 0; d_s[i] = 0; u_l[i] = u_r[i] = 0; }
}
static void compressor(u16 thr, u16 rel, u32 table) {
    int trig = 0;
    for (int i = 0; i < NS && !trig; i++) trig = abs(main_l[i]) > thr || abs(main_r[i]) > thr;
    u32 fb = NS * 2, off;
    if (trig) { off = compressor_pos * fb; compressor_pos = rel; }
    else if (compressor_pos) { compressor_pos--; off = (11 + compressor_pos) * fb; }
    else return;
    for (int i = 0; i < NS; i++) {
        u16 c = (u16)rd16(ram(table + off + 2 * i));
        main_l[i] = (int)(((s64)main_l[i] * c) >> 15);
        main_r[i] = (int)(((s64)main_r[i] * c) >> 15);
        if (d_on) { d_l[i] = (int)(((s64)d_l[i] * c) >> 15); d_r[i] = (int)(((s64)d_r[i] * c) >> 15);
                    u_l[i] = (int)(((s64)u_l[i] * c) >> 15); u_r[i] = (int)(((s64)u_r[i] * c) >> 15); }
        if (sp_on || rm_on) for (int ch = 0; ch < SX_BED + SOBJ_N; ch++) p_x[ch * NS + i] = (int)(((s64)p_x[ch * NS + i] * c) >> 15);
    }
}
u64 g_ax_out_peak;
static void output(u32 surround, u32 lr) {
    if (vprobe > 0) { for (int i = 0; i < NS; i++) out_e += (double)main_l[i] * main_l[i] + (double)main_r[i] * main_r[i]; rev_frames++; }
    if (rm_on) { double e = 0; for (int i = 0; i < NS; i++) e += (double)main_l[i] * main_l[i] + (double)main_r[i] * main_r[i]; room_frame(e); }
    wr_ints(surround, main_s, NS);
    for (int i = 0; i < NS; i++) {
        s16 l = clamp16(main_l[i]), r = clamp16(main_r[i]);
        wr16(ram(lr + 4 * i), (u16)r);
        wr16(ram(lr + 4 * i + 2), (u16)l);
        u32 p = (u32)(l < 0 ? -l : l); if (p > g_ax_out_peak) g_ax_out_peak = p;
    }
    if (d_on) {
        s16 hl[NS], hr[NS];
        for (int i = 0; i < NS; i++) { hl[i] = clamp16(main_l[i]); hr[i] = clamp16(main_r[i]); }
        smix_frame(hl, hr, d_l, d_r, u_l, u_r, sp_on || rm_on ? p_x : NULL, NS);
        memcpy(d_s_prev, d_s, sizeof d_s); d_s_prev_addr = surround;
    }
}
static void mix_auxb_lr(u32 ul, u32 dl) {
    wr_ints(ul, auxb_l, NS); wr_ints(ul + NS * 4, auxb_r, NS);
    int t[NS];
    rd_ints(t, dl, NS); for (int i = 0; i < NS; i++) { auxb_l[i] = t[i]; main_l[i] += t[i]; } rev_note(1, t); room_move(1, 0, t);
    rd_ints(t, dl + NS * 4, NS); for (int i = 0; i < NS; i++) { auxb_r[i] = t[i]; main_r[i] += t[i]; } rev_note(1, t); room_move(1, 1, t);
}
static void send_aux_and_mix(u32 auxa_up, u32 auxb_s_up, u32 ml, u32 mr, u32 bl, u32 br) {
    wr_ints(auxa_up, auxa_l, NS); wr_ints(auxa_up + NS * 4, auxa_r, NS); wr_ints(auxa_up + 2 * NS * 4, auxa_s, NS);
    wr_ints(auxb_s_up, auxb_s, NS);
    int *dst[4] = {main_l, main_r, auxb_l, auxb_r}; u32 src[4] = {ml, mr, bl, br};
    int t[NS];
    for (int k = 0; k < 4; k++) { rd_ints(t, src[k], NS); for (int i = 0; i < NS; i++) dst[k][i] += t[i]; if (k < 2) { rev_note(0, t); room_move(0, k, t); } }
}

static int copy_cmdlist(u32 a, u32 size) {
    if (size >= 512) { fprintf(stderr, "[ax] command list too large (%u)\n", size); return 0; }
    for (u32 i = 0; i < size; i++) cmdlist[i] = (u16)rd16(ram(a + 2 * i));
    return 1;
}

static int unknown_reported;
void ax_run_cmdlist(u32 addr, u32 size) {
    if (!copy_cmdlist(addr, size)) return;
    { int was = d_on; d_on = smix_active(); sp_on = d_on && smix_spatial();
      { int so = sp_on && smix_objects(); if (!so && so_on) memset(so_pb, 0, sizeof so_pb); so_on = so; }
      { int rm = d_on ? smix_room_gains(rm_gl, rm_gr) : 0;
        if (rm && !rm_on) { rm_n[0] = rm_n[1] = 0; rm_ok[0] = rm_ok[1] = 0; rm_fr[0] = rm_fr[1] = 0; }
        rm_on = rm != 0; rm_q12 = rm; }
      if (d_on && !was) { memset(d_l, 0, sizeof d_l); memset(d_r, 0, sizeof d_r); memset(d_s, 0, sizeof d_s);
                          memset(u_l, 0, sizeof u_l); memset(u_r, 0, sizeof u_r); }
      if (!d_on) d_s_prev_addr = 0; }
    u32 i = 0, pb_addr = 0;
#define A32() (i += 2, ((u32)cmdlist[i - 2] << 16) | cmdlist[i - 1])
    for (int guard = 0; guard < 4096; guard++) {
        if (i >= 512) return;
        u16 cmd = cmdlist[i++];
        if (vprobe > 0 && cmd < 0x20) vprobe_cmd[cmd]++;
        switch (cmd) {
        case 0x00: setup(A32()); break;
        case 0x01: { u32 a = A32(); u16 vm = cmdlist[i++], va = cmdlist[i++], vb = cmdlist[i++]; dl_and_vol_mix(a, vm, va, vb); break; }
        case 0x02: pb_addr = A32(); break;
        case 0x03: process_pb_list(pb_addr); break;
        case 0x04: case 0x05: { u32 w = A32(), r = A32(); mix_aux(cmd - 4, w, r); break; }
        case 0x06: upload_lrs(A32()); break;
        case 0x07: set_main_lr(A32()); break;
        case 0x08: i += 10; break;
        case 0x09: mix_aux(1, 0, A32()); break;
        case 0x0A: case 0x0B: case 0x0C: break;
        case 0x0D: { u32 a = A32(); u16 sz = cmdlist[i++]; if (!copy_cmdlist(a, sz)) return; i = 0; break; }
        case 0x0E: { u32 s = A32(), lr = A32(); output(s, lr); break; }
        case 0x0F: return;
        case 0x10: { u32 u = A32(), d = A32(); mix_auxb_lr(u, d); break; }
        case 0x11: set_opposite_lr(A32()); break;
        case 0x12: { u16 thr = cmdlist[i++], fr = cmdlist[i++]; compressor(thr, fr, A32()); break; }
        case 0x13: { u32 a = A32(), b = A32(), c = A32(), d = A32(), e = A32(), f = A32(); send_aux_and_mix(a, b, c, d, e, f); break; }
        default:
            if (!unknown_reported++) fprintf(stderr, "[ax] unknown command %04x in list at %08x\n", cmd, addr);
            return;
        }
    }
#undef A32
}


int ax_select_ucode(u32 iram_addr, u32 len) {
    u32 h = 0;
    for (u32 k = 0; k < len; k++) { h ^= rd8(ram(iram_addr + k)); h = (h << 3) | (h >> 29); }
    g_ucode = h;
    old_layout = (h == 0x4e8a8b21);
    static const u32 known[] = {0x07f88145, 0x4e8a8b21, 0x3ad3b7ac, 0x3daf59b9, 0xe2136399, 0x3389a79e};
    int ok = 0;
    for (unsigned k = 0; k < sizeof known / sizeof *known; k++) ok |= known[k] == h;
    if (getenv("NOAUDIO")) ok = 0;
    fprintf(stderr, "[ax] ucode hash %08x: %s\n", h, ok ? "AX - audio emulated" :
            "not an AX ucode - another sound program handler may take it (see the next [zelda] line; none = no audio)");
    memset(main_l, 0, sizeof main_l); compressor_pos = 0;
    return ok;
}


void ax_test_set_layout(int old) { old_layout = old; g_ucode = old ? 0x4e8a8b21 : 0x07f88145; }


void ax_state_save(StBuf *b) { SB_VAR(b, g_ucode); SB_VAR(b, old_layout); SB_VAR(b, compressor_pos); }
void smix_reset(void);
void ax_state_load(StRead *r) { SR_VAR(r, g_ucode); SR_VAR(r, old_layout); SR_VAR(r, compressor_pos);
    d_s_prev_addr = 0; smix_reset(); }
