










#include "ppc.h"
#include "sj_host.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

u8 *hw_aram(void);
void dsp_push(u32 mail, int irq);
void dsp_raise_irq(void);
void dsp_rom_mode(void);
void dsp_swap_ucode(u32 addr, u32 len);


u64 g_sj_frames;
u64 g_sj_cmds;
u64 g_sj_voices;


enum { REL_NONE, REL_FRAME, REL_16 };


typedef struct { u16 blk, fld, n; } SjSeg;

typedef struct {
    u32 crc;
    u8 full;
    u8 release;
    u8 sends;
    u8 step_given;
    u8 par0c, par0d, par02;
    u8 shift;
    u16 stride;
    u16 kept;
    const SjSeg *layout;
} SjVersion;

static const SjSeg sj_layout_c0[] = { { 0x00, 0x00, 0xC0 }, { 0, 0, 0 } };
static const SjSeg sj_layout_80[] = {
    { 0x00, 0x00, 0x18 }, { 0x18, 0x30, 0x18 }, { 0x30, 0x58, 0x10 }, { 0x40, 0x80, 0x40 }, { 0, 0, 0 }
};

#define SJ_C0 0x180, 0x80, sj_layout_c0
#define SJ_80 0x100, 0x40, sj_layout_80


static const SjVersion sj_versions[] = {

    { 0,           0, REL_NONE,  4, 1,     2, 0, 2, 16, SJ_80 },
    { 0,           0, REL_NONE,  4, 0,     0, 0, 2, 16, SJ_C0 },
    { 0,           0, REL_NONE,  6, 0,     2, 0, 2, 16, SJ_C0 },
    { 0,           0, REL_NONE,  6, 0,     1, 0, 2, 16, SJ_C0 },
    { 0,           1, REL_FRAME, 6, 0,     0, 0, 2, 16, SJ_C0 },
    { 0,           1, REL_16,    6, 0,     0, 1, 2, 16, SJ_C0 },
    { 0x2730FC18u, 1, REL_16,    6, 0,     0, 1, 2, 15, SJ_C0 },
    { 0x92945BBFu, 1, REL_16,    6, 0,     0, 1, 4, 15, SJ_C0 },
};
#define SJ_NVERSIONS ((int)(sizeof sj_versions / sizeof sj_versions[0]))


#define SJ_FRAME      80
#define SJ_VOICE_MAX  4096
#define SJ_FLAG_WORDS 256
#define SJ_CMD_WORDS  5
#define SJ_QUEUE      64
#define SJ_LOOP_LIMIT 64
#define SJ_IN_MAX     (0x1500 + 8)
#define SJ_ARAM_SIZE  0x01000000u


enum {
    B_SP1, B_SP3, B_ERL, B_ERR, B_RR, B_ML, B_MR, B_X0, B_X1, B_EML, B_EMR, B_RL, B_SP2, B_COUNT, B_NONE = -1
};
static const u16 sj_buf_id[B_COUNT] = {
    [B_SP1] = 0x09A0, [B_SP3] = 0x0B00, [B_ERL] = 0x0C00, [B_ERR] = 0x0C50, [B_RR] = 0x0CA0, [B_ML] = 0x0D00,
    [B_MR] = 0x0D60, [B_X0] = 0x0DC0, [B_X1] = 0x0E20, [B_EML] = 0x0E80, [B_EMR] = 0x0EE0, [B_RL] = 0x0F40,
    [B_SP2] = 0x0FA0,
};
static const u8 sj_echo_feed[4] = { B_X0, B_X1, B_EML, B_EMR };

typedef struct { u32 w[SJ_CMD_WORDS]; u32 n; } SjCmd;


enum { G_IDLE, G_COMMAND, G_RELEASE };

static struct {

    u32 hash;
    s32 version;
    u32 stopped;
    u32 held;
    u32 handed_over;
    u32 other_left, other_addr, other_len;

    u32 grp, grp_left, grp_have;
    SjCmd cur;
    u32 rel_first;
    SjCmd queue[SJ_QUEUE];
    u32 q_head, q_count;

    u32 rendering, started, frames, frame, voice, released, out_l, out_r, volume, allow_irq;
    u16 flags[SJ_FLAG_WORDS];

    u32 nvoices, voice_addr, echo_addr;
    s16 resample[64][4];
    s16 pattern[4][64];
    s16 placing[128];
    s16 afc[16][2];

    s16 buf[B_COUNT][SJ_FRAME];
    u32 echo_pos[4];
    s16 echo_last[4][8];
} sj;

static int sj_trace = -1;
static int sj_warned_source, sj_warned_cmd, sj_warned_queue;


static inline s32 sj_clamp16(s64 v) { return v < -32768 ? -32768 : v > 32767 ? 32767 : (s32)v; }
static inline const SjVersion *sj_ver(void) { return &sj_versions[sj.version]; }

static int sj_tracing(void) {
    if (sj_trace < 0) sj_trace = getenv("JSYS_TRACE") != NULL;
    return sj_trace;
}


static inline u32 sj_aram8(u32 a) {
    u8 *m = hw_aram();
    return (m && a < SJ_ARAM_SIZE) ? m[a] : 0;
}
static inline s32 sj_aram16(u32 a) {
    u8 *m = hw_aram();
    return (m && a < SJ_ARAM_SIZE - 1) ? (s16)(m[a] << 8 | m[a + 1]) : 0;
}

static int sj_buffer(u32 id) {
    for (int b = 0; b < B_COUNT; b++) if (sj_buf_id[b] == id) return b;
    return B_NONE;
}


static void sj_add(s16 *dst, const s16 *src, u32 gain, int n) {
    for (int i = 0; i < n; i++) dst[i] = (s16)(dst[i] + sj_clamp16(((s64)src[i] * (s32)gain) >> 15));
}

static void sj_stop(const char *why, u32 v) {
    if (!sj.stopped) fprintf(stderr, "[sj] %s (%08x): the sound program stops\n", why, v);
    sj.stopped = 1;
}


enum {
    V_ON = 0x00, V_FINISHED = 0x01, V_RATIO = 0x02, V_FRESH = 0x04, V_AT_END = 0x05, V_HOLD = 0x06,
    V_SENDS = 0x08, V_PLACE = 0x28, V_PL_ECHO = 0x29, V_PL_NOW = 0x2A, V_PL_GOAL = 0x2B, V_PLACED = 0x2C,
    V_FRAC = 0x30, V_OWED = 0x32, V_HOLD_VAL = 0x33, V_POS = 0x34, V_RUN = 0x36, V_NEXT = 0x38, V_LEFT = 0x3A,
    V_LAST4 = 0x3C, V_FB_MEM = 0x54, V_STORE = 0x58, V_FA_OUT = 0x68, V_FA_IN = 0x69,
    V_SOURCE = 0x80, V_LOOPS = 0x81, V_LOOP_H1 = 0x82, V_LOOP_H2 = 0x83, V_FB_ON = 0x84, V_STOP = 0x85,
    V_LOOP_TO = 0x88, V_END = 0x8A, V_BASE = 0x8C, V_FB_COEF = 0xA4, V_FA_COEF = 0xA8,
    V_WORDS = 0xC0
};

typedef struct { u16 w[V_WORDS]; } SjVoice;

static inline u32 sj_v32(const SjVoice *v, int f) { return (u32)v->w[f] << 16 | v->w[f + 1]; }
static inline void sj_v32set(SjVoice *v, int f, u32 x) { v->w[f] = (u16)(x >> 16); v->w[f + 1] = (u16)x; }

static void sj_voice_load(SjVoice *v, u32 addr) {
    memset(v, 0, sizeof *v);
    for (const SjSeg *s = sj_ver()->layout; s->n; s++) {
        for (u32 i = 0; i < s->n; i++) v->w[s->fld + i] = (u16)rd16(addr + 2u * (s->blk + i));
    }
}


static void sj_voice_store(const SjVoice *v, u32 addr) {
    u32 kept = sj_ver()->kept;
    for (const SjSeg *s = sj_ver()->layout; s->n; s++) {
        for (u32 i = 0; i < s->n && s->blk + i < kept; i++) wr16(addr + 2u * (s->blk + i), v->w[s->fld + i]);
    }
}


static void sj_wave(SjVoice *v, s16 *out) {
    u32 src = v->w[V_SOURCE], r = v->w[V_RATIO], f = v->w[V_FRAC], p;
    switch (src) {
    case 0:
        p = f * 2;
        for (int i = 0; i < SJ_FRAME; i++, p += r) out[i] = (p & 0x10000u) ? -0x4000 : 0x4000;
        v->w[V_FRAC] = (u16)(p / 2);
        break;
    case 3:
        p = f * 4;
        for (int i = 0; i < SJ_FRAME; i++, p += r * 2) out[i] = (p & 0x30000u) ? -0x4000 : 0x4000;
        v->w[V_FRAC] = (u16)(p / 4);
        break;
    case 1:
        p = f;
        for (int i = 0; i < SJ_FRAME; i++, p += r / 2) out[i] = (s16)p;
        v->w[V_FRAC] = (u16)p;
        break;
    default: {
        static const u8 which[13] = { [7] = 0, [4] = 1, [11] = 2, [12] = 3, [10] = 0 };
        const s16 *pat = sj.pattern[which[src]];
        p = f * 64;
        for (int i = 0; i < SJ_FRAME; i++) {
            out[i] = pat[(p >> 16) & 63];
            p = (p + r * 32) & 0x3FFFFFu;
            if (src == 10) p = (u32)(p * 1024u + (u32)((s32)sj.buf[B_RR][i] * (s32)r)) / 1024u;
        }
        v->w[V_FRAC] = (u16)(p / 64);
        break;
    }
    }
}



static void sj_fetch_pcm(SjVoice *v, s16 *out, u32 n, u32 bytes) {
    u32 end = sj_v32(v, V_END), base = sj_v32(v, V_BASE), loop_to = sj_v32(v, V_LOOP_TO);
    u32 next, left, loops = 0, k = 0;
    int finished = 0;
    if (v->w[V_FRESH]) {
        u32 pos = sj_v32(v, V_POS);
        left = end - pos; next = base + pos * bytes;
    } else {
        next = sj_v32(v, V_NEXT); left = sj_v32(v, V_LEFT);
    }
    while (k < n) {
        if (left == 0) {
            if (!v->w[V_LOOPS]) { finished = 1; break; }
            if (++loops > SJ_LOOP_LIMIT) break;
            sj_v32set(v, V_POS, loop_to);
            left = end - loop_to; next = base + loop_to * bytes;
            continue;
        }
        out[k++] = bytes == 1 ? (s16)((s8)sj_aram8(next) * 256) : (s16)sj_aram16(next);
        next += bytes; left--;
    }
    while (k < n) out[k++] = 0;
    if (finished) v->w[V_FINISHED] = 1;
    v->w[V_AT_END] = (n != 0 && left == 0 && !finished) ? 1 : 0;
    sj_v32set(v, V_NEXT, next); sj_v32set(v, V_LEFT, left);
}


static void sj_afc_group(u32 addr, u32 gbytes, s16 *out, s16 *h) {
    if (!hw_aram() || addr >= SJ_ARAM_SIZE || gbytes > SJ_ARAM_SIZE - addr) {
        memset(out, 0, 16 * sizeof *out);
        return;
    }
    u32 head = sj_aram8(addr);
    s32 scale = (s16)(1u << (head >> 4)), c0 = sj.afc[head & 15][0], c1 = sj.afc[head & 15][1];
    s32 h1 = h[0], h2 = h[1];
    for (int i = 0; i < 16; i++) {
        s32 code;
        if (gbytes == 9) {
            u32 b = sj_aram8(addr + 1 + i / 2);
            code = (s32)((i & 1 ? b : b >> 4) & 15);
            code = (code >= 8 ? code - 16 : code) * 2048;
        } else {
            u32 b = sj_aram8(addr + 1 + i / 4);
            code = (s32)((b >> (6 - 2 * (i & 3))) & 3);
            code = (code >= 2 ? code - 4 : code) * 8192;
        }
        s32 acc = (s32)((u32)(scale * code) + (u32)(c0 * h1) + (u32)(c1 * h2));
        s32 s = sj_clamp16(acc >> 11);
        out[i] = (s16)s; h2 = h1; h1 = s;
    }
    h[0] = (s16)h1; h[1] = (s16)h2;
}

static void sj_fetch_afc(SjVoice *v, s16 *out, u32 n, u32 gbytes) {
    u32 end = sj_v32(v, V_END), base = sj_v32(v, V_BASE), loop_to = sj_v32(v, V_LOOP_TO);
    u32 next, left, left0, owed, loops = 0, k = 0;
    s16 *store = (s16 *)&v->w[V_STORE];
    s16 grp[16], h[2];
    if (v->w[V_FRESH]) {
        store[14] = store[15] = 0; owed = 0; left = end; next = base;
    } else {
        next = sj_v32(v, V_NEXT); left = sj_v32(v, V_LEFT); owed = v->w[V_OWED] > 16 ? 16 : v->w[V_OWED];
    }
    left0 = left;
    for (;;) {
        while (k < n && owed) out[k++] = store[16 - owed--];
        if (k >= n) break;
        if (left == 0) {
            if (!v->w[V_LOOPS]) {
                v->w[V_FINISHED] = 1; left = left0;
                break;
            }
            if (++loops > SJ_LOOP_LIMIT) break;
            next = base + (loop_to / 16) * gbytes;
            h[0] = (s16)v->w[V_LOOP_H1]; h[1] = (s16)v->w[V_LOOP_H2];
            sj_afc_group(next, gbytes, grp, h);
            memcpy(store, grp, sizeof grp);
            store[15] = h[0]; store[14] = h[1];
            next += gbytes;
            owed = 16 - (loop_to & 15);
            left = end - loop_to >= owed ? end - loop_to - owed : 0;
            continue;
        }
        h[0] = store[15]; h[1] = store[14];
        sj_afc_group(next, gbytes, grp, h);
        next += gbytes;
        store[15] = h[0]; store[14] = h[1];
        u32 valid = left < 16 ? left : 16, take = valid < n - k ? valid : n - k;
        left -= valid;
        memcpy(out + k, grp, take * sizeof *grp);
        k += take;
        owed = valid - take;
        if (owed) {
            memcpy(store, grp, sizeof grp);
            if (valid < 16) memmove(store + 16 - owed, grp + take, owed * sizeof *grp);
        }
    }
    while (k < n) out[k++] = 0;
    v->w[V_OWED] = (u16)owed;
    sj_v32set(v, V_NEXT, next); sj_v32set(v, V_LEFT, left);
}


static void sj_fetch_ram(SjVoice *v, s16 *out, u32 n) {
    u32 p = v->w[V_POS], e = v->w[V_END], base = sj_v32(v, V_BASE), left = sj_v32(v, V_LEFT), k = 0;
    if (n > left) {
        s16 last = 0;
        for (; k < left; k++) out[k] = last = (s16)rd16(base + (p + k) * 2);
        for (; k < n; k++) out[k] = last;
        p += left; left = 0;
        v->w[V_FINISHED] = 1;
    } else {
        u32 run = (u16)(e - p);
        v->w[V_RUN] = (u16)run;
        if (n <= run) {
            for (; k < n; k++) out[k] = (s16)rd16(base + (p + k) * 2);
            p += n;
        } else {
            u32 wrap = sj_v32(v, V_LOOP_TO);
            for (; k < run; k++) out[k] = (s16)rd16(base + (p + k) * 2);
            for (; k < n; k++) out[k] = (s16)rd16(wrap + (k - run) * 2);
            p = n - run;
        }
        left -= n;
    }
    v->w[V_POS] = (u16)p;
    sj_v32set(v, V_LEFT, left);
}



enum { FETCH_AFC, FETCH_PCM, FETCH_RAM };
static const struct SjFetched { u8 source, how, unit; } sj_fetched[] = {
    {  5, FETCH_AFC, 5 },
    {  9, FETCH_AFC, 9 },
    {  8, FETCH_PCM, 1 },
    { 16, FETCH_PCM, 2 },
    { 33, FETCH_RAM, 2 },
};
static const struct SjFetched *sj_fetched_kind(u32 src) {
    for (u32 i = 0; i < sizeof sj_fetched / sizeof *sj_fetched; i++) if (sj_fetched[i].source == src) return &sj_fetched[i];
    return NULL;
}

static void sj_voice_input(SjVoice *v, s16 *out) {
    static s16 line[SJ_IN_MAX];
    u32 src = v->w[V_SOURCE], r = v->w[V_RATIO], p0 = v->w[V_FRAC];
    if (v->w[V_HOLD]) {
        for (int i = 0; i < SJ_FRAME; i++) out[i] = (s16)v->w[V_HOLD_VAL];
        return;
    }
    switch (src) {
    case 0: case 1: case 3: case 4: case 7: case 10: case 11: case 12:
        sj_wave(v, out);
        return;
    default:
        break;
    }
    const struct SjFetched *kind = sj_fetched_kind(src);
    if (!kind) {
        if (!sj_warned_source) fprintf(stderr, "[sj] unknown sound source %u: silence\n", src);
        sj_warned_source = 1;
        memset(out, 0, SJ_FRAME * sizeof *out);
        return;
    }
    u32 n = (u16)((p0 + SJ_FRAME * r) >> 12);
    s16 *in = line + 4;
    for (int i = 0; i < 4; i++) line[i] = (s16)v->w[V_LAST4 + i];
    switch (kind->how) {
    case FETCH_AFC: sj_fetch_afc(v, in, n, kind->unit); break;
    case FETCH_PCM: sj_fetch_pcm(v, in, n, kind->unit); break;
    default:        sj_fetch_ram(v, in, n); break;
    }

    if (r >= 0x4000) {
        for (u32 i = 0; i < SJ_FRAME; i++) out[i] = line[(p0 + (i + 1) * r) >> 12];
    } else {
        for (u32 i = 0; i < SJ_FRAME; i++) {
            u32 p = p0 + i * r;
            const s16 *row = sj.resample[(p >> 6) & 63], *l = line + (p >> 12);
            s64 sum = (s64)row[0] * l[0] + (s64)row[1] * l[1] + (s64)row[2] * l[2] + (s64)row[3] * l[3];
            out[i] = (s16)sj_clamp16((2 * sum) >> 16);
        }
    }
    u32 pe = p0 + SJ_FRAME * r;
    for (int i = 0; i < 4; i++) v->w[V_LAST4 + i] = (u16)line[(pe >> 12) + i];
    v->w[V_HOLD_VAL] = (u16)out[SJ_FRAME - 1];
    v->w[V_FRAC] = (u16)(pe & 0xFFF);
}


static void sj_voice_filters(SjVoice *v, s16 *x) {
    u32 c = v->w[V_FA_COEF];
    if (c) {
        s32 out = (s16)v->w[V_FA_OUT], in = (s16)v->w[V_FA_IN];
        if (v->w[V_FRESH]) out = in = 0;
        for (int i = 0; i < SJ_FRAME; i++) {
            s32 cur = x[i];
            out = sj_clamp16((((s64)(cur - in) * (s32)c) >> 7) + out);
            in = cur;
            x[i] = (s16)out;
        }
        v->w[V_FA_OUT] = (u16)out; v->w[V_FA_IN] = (u16)in;
    }
    const u16 *k = &v->w[V_FB_COEF];
    if ((v->w[V_FB_ON] & 0x20) && !(k[0] == 0x7FFF && k[1] == 0 && k[2] == 0 && k[3] == 0)) {
        s32 k1 = (s16)k[0], k2 = (s16)k[1], m1 = (s16)k[2], m2 = (s16)k[3];
        s32 in1 = (s16)v->w[V_FB_MEM], in2 = (s16)v->w[V_FB_MEM + 1];
        s32 out1 = (s16)v->w[V_FB_MEM + 2], out2 = (s16)v->w[V_FB_MEM + 3];
        for (int i = 0; i < SJ_FRAME; i++) {
            s32 out = sj_clamp16(((s64)k1 * in1 + (s64)k2 * in2 + (s64)m1 * out1 + (s64)m2 * out2) >> 15);
            in2 = in1; in1 = x[i]; out2 = out1; out1 = out;
            x[i] = (s16)out;
        }
        v->w[V_FB_MEM] = (u16)in1; v->w[V_FB_MEM + 1] = (u16)in2;
        v->w[V_FB_MEM + 2] = (u16)out1; v->w[V_FB_MEM + 3] = (u16)out2;
    }
}



static s16 sj_ramp(int b, s16 vol, s16 change, const s16 *in) {
    s32 step = ((s32)change * 65536) / SJ_FRAME;
    u32 acc = (u32)vol << 16;
    s16 *dst = sj.buf[b];
    if (b == B_ML || b == B_MR) sjh_main_ramp(b == B_MR, in, acc, step);
    for (int i = 0; i < SJ_FRAME; i++, acc += (u32)step) {
        s32 w = (s16)(acc >> 16);
        dst[i] = (s16)(dst[i] + ((w * in[i]) >> 16));
    }
    return (s16)(acc >> 16);
}

static void sj_mix_sends(SjVoice *v, const s16 *in) {
    const SjVersion *ver = sj_ver();
    if (v->w[V_STOP]) {
        int all0 = 1;
        for (int k = 0; k < ver->sends; k++) {
            u16 *s = &v->w[V_SENDS + 4 * k];
            s[1] = (u16)((s16)s[2] / 2);
            if (s[1]) all0 = 0;
        }
        if (all0) v->w[V_FINISHED] = 1;
    }
    for (int k = 0; k < ver->sends; k++) {
        u16 *s = &v->w[V_SENDS + 4 * k];
        int b = sj_buffer(s[0]);
        if (b == B_NONE) continue;
        s16 change = ver->step_given ? (s16)s[1] : (s16)(s[1] - s[2]);
        s[2] = (u16)sj_ramp(b, (s16)s[2], change, in);
    }
}

static void sj_mix_placed(SjVoice *v, const s16 *in) {
    int h = sj_ver()->shift;
    u32 x = (v->w[V_PLACE] >> 8) & 0x7F, y = v->w[V_PLACE] & 0x7F;
    if (v->w[V_STOP]) {
        v->w[V_PL_GOAL] = (u16)((s16)v->w[V_PL_NOW] / 2);
        if (!v->w[V_PL_GOAL]) v->w[V_FINISHED] = 1;
    }
    s32 now = (s16)v->w[V_PL_NOW], diff = (s16)(v->w[V_PL_GOAL] - v->w[V_PL_NOW]), share = (s16)v->w[V_PL_ECHO];
    s32 side[2] = { sj.placing[x ^ 0x7F], sj.placing[x] };
    s32 depth[2] = { sj.placing[y ^ 0x7F], sj.placing[y] };
    static const u8 corner[2][2] = { { B_ML, B_RL }, { B_MR, B_RR } };
    static const u8 feed[2][2] = { { B_EML, B_ERL }, { B_EMR, B_ERR } };

    for (int s = 0; s < 2; s++) {
        for (int d = 0; d < 2; d++) {
            s32 gain = (s16)((side[s] * depth[d]) >> h);
            s32 start = (s16)((gain * now) >> h), change = (s16)((gain * diff) >> h);
            sj_ramp(corner[s][d], (s16)start, (s16)change, in);
            sj_ramp(feed[s][d], (s16)((start * share) >> h), (s16)((change * share) >> h), in);
        }
    }
    v->w[V_PL_NOW] = v->w[V_PL_GOAL];
}


static void sj_voice(u32 n) {
    SjVoice v;
    s16 x[SJ_FRAME];
    u32 addr = sj.voice_addr + n * sj_ver()->stride;
    if (rd16(addr + 2 * V_ON) == 0 || rd16(addr + 2 * V_FINISHED) != 0) return;
    sj_voice_load(&v, addr);
    sj_voice_input(&v, x);
    sj_voice_filters(&v, x);
    sjh_voice_at(addr, n);
    { static const SjhFields f = { V_BASE, V_SOURCE, V_LOOPS, V_PLACED, V_SENDS }; sjh_voice(v.w, &f); }
    if (v.w[V_PLACED]) sj_mix_placed(&v, x);
    else sj_mix_sends(&v, x);
    if (!v.w[V_HOLD]) v.w[V_FRESH] = 0;
    sj_voice_store(&v, addr);
    g_sj_voices++;
}


static void sj_echo_start(void) {
    if (!sj.echo_addr) return;
    for (int u = 0; u < 4; u++) {
        u32 a = sj.echo_addr + 32u * u, mode = rd16(a);
        if (!mode) continue;
        s16 x[8 + SJ_FRAME + 8], f[SJ_FRAME + 8], g[SJ_FRAME], t[8];
        u32 ring = rd32(a + 4) + sj.echo_pos[u] * (2u * SJ_FRAME);
        memcpy(x, sj.echo_last[u], sizeof sj.echo_last[u]);
        for (int i = 0; i < SJ_FRAME; i++) x[8 + i] = (s16)rd16(ring + 2u * i);
        memcpy(sj.echo_last[u], x + SJ_FRAME, sizeof sj.echo_last[u]);
        for (int j = 0; j < 8; j++) t[j] = (s16)rd16(a + 16 + 2u * j);
        const s16 *d = x, *heard = d, *fed = d;
        if (mode & 1) {
            for (int i = 0; i < SJ_FRAME; i++) {
                s64 sum = 0;
                for (int j = 0; j < 8; j++) sum += (s64)t[j] * x[i + j];
                f[i] = (s16)sj_clamp16(sum >> 15);
            }
            heard = fed = f;
        }
        if (mode & 2) {
            if (!(mode & 1)) memcpy(f, d, SJ_FRAME * sizeof *f);
            memcpy(f + SJ_FRAME, x + SJ_FRAME, 8 * sizeof *f);
            for (int i = 0; i < SJ_FRAME; i++) {
                s64 sum = 0;
                for (int j = 0; j < 8; j++) sum += (s64)t[j] * f[i + j];
                g[i] = (s16)sj_clamp16(sum >> 15);
            }
            fed = g;
        }
        for (int s = 0; s < 2; s++) {
            u32 id = rd16(a + 8 + 4u * s), gain = rd16(a + 10 + 4u * s);
            int b = sj_buffer(id);
            if (b != B_NONE) sj_add(sj.buf[b], heard, gain, SJ_FRAME);
        }
        memcpy(sj.buf[sj_echo_feed[u]], fed, SJ_FRAME * sizeof *fed);
    }
}

static void sj_echo_end(void) {
    if (!sj.echo_addr) return;
    for (int u = 0; u < 4; u++) {
        u32 a = sj.echo_addr + 32u * u;
        if (!rd16(a)) continue;
        u32 len = rd16(a + 2), ring = rd32(a + 4) + sj.echo_pos[u] * (2u * SJ_FRAME);
        const s16 *src = sj.buf[sj_echo_feed[u]];
        for (int i = 0; i < SJ_FRAME; i++) wr16(ring + 2u * i, (u16)src[i]);
        sj.echo_pos[u] = len ? (sj.echo_pos[u] + 1) % len : 0;
    }
}


static void sj_patterns_step(void) {
    s16 *p = sj.pattern[2], *q = sj.pattern[3], old[64];
    memcpy(old, p, sizeof old);
    for (int i = 0; i < 64; i += 2) {
        s32 a = old[(i + 62) & 63], b = old[(i + 63) & 63];
        p[i] = (s16)(((u32)(a * b) - ((u32)old[i] << 16)) >> 16);
        p[i + 1] = (s16)(2u * ((u32)(b * old[i]) + ((u32)old[i + 1] << 16)) >> 16);
    }
    s32 a = q[62], b = q[63];
    u32 s = (u16)(q[0] + (s16)(((u32)(a * b) + ((u32)a << 16) + (u32)b) >> 16));
    s = (s & 0x1FF) | 0x2000;
    for (u32 i = 0; i < 64; i++) q[i] = (s16)((u32)b + (i + 1) * s);
}

static void sj_frame_start(void) {
    sjh_frame_start();
    memset(sj.buf[B_ML], 0, sizeof sj.buf[B_ML]);
    memset(sj.buf[B_MR], 0, sizeof sj.buf[B_MR]);
    for (int i = 0; i < SJ_FRAME; i++) {
        sj.buf[B_RL][i] = (s16)sj_clamp16(((s32)sj.buf[B_RL][i] * 0x6784) >> 15);
        sj.buf[B_RR][i] = (s16)sj_clamp16(((s32)sj.buf[B_RR][i] * 0x6784) >> 15);
    }
    sj_echo_start();
    sj_add(sj.buf[B_EML], sj.buf[B_ERL], 0x7FFF, SJ_FRAME);
    sj_add(sj.buf[B_EML], sj.buf[B_ERR] + SJ_FRAME / 2, 0xB820, SJ_FRAME / 2);
    sj_add(sj.buf[B_EMR], sj.buf[B_ERL], 0xB820, SJ_FRAME);
    sj_add(sj.buf[B_EMR], sj.buf[B_ERR] + SJ_FRAME / 2, 0x7FFF, SJ_FRAME / 2);
    memset(sj.buf[B_ERL], 0, sizeof sj.buf[B_ERL]);
    memset(sj.buf[B_ERR], 0, sizeof sj.buf[B_ERR]);
    sj_patterns_step();
}

static void sj_frame_end(void) {
    u32 off = sj.frame * (2u * SJ_FRAME);
    s16 hl[SJ_FRAME], hr[SJ_FRAME];
    for (int i = 0; i < SJ_FRAME; i++) {
        hl[i] = (s16)sj_clamp16(((s64)sj.buf[B_ML][i] * (s32)sj.volume) >> 12);
        hr[i] = (s16)sj_clamp16(((s64)sj.buf[B_MR][i] * (s32)sj.volume) >> 12);
        wr16(sj.out_l + off + 2u * i, (u16)hl[i]);
        wr16(sj.out_r + off + 2u * i, (u16)hr[i]);
    }
    sjh_frame_end(hl, hr, sj.volume);
    sj_echo_end();
    g_sj_frames++;
}



static void sj_render_go(void) {
    const SjVersion *ver = sj_ver();
    while (sj.rendering) {
        if (!sj.started) { sj_frame_start(); sj.started = 1; }
        for (; sj.voice < sj.nvoices; sj.voice++) {
            if (sj.voice >= sj.released) return;
            if (sj.flags[sj.voice >> 4] & (0x8000u >> (sj.voice & 15))) sj_voice(sj.voice);
        }
        if (ver->full) {
            dsp_push(0xDCD10004u, 1);
            dsp_push(0xF355FF00u + sj.frame, 0);
        }
        sj_frame_end();
        sj.frame++; sj.voice = 0; sj.released = 0; sj.started = 0;
        if (sj.allow_irq) { dsp_raise_irq(); sj.allow_irq = 0; }
        if (sj.frame >= sj.frames) {
            sj.rendering = 0;
            if (ver->full) { dsp_push(0xDCD10005u, 1); sj.held = 1; }
        } else if (!ver->full && sj.nvoices) {
            return;
        }
    }
}


static void sj_done(u32 word) {
    if (sj_ver()->full) {
        dsp_push(0xDCD10004u, 1);
        dsp_push(0xF3550000u + (word >> 16), 0);
    } else {
        dsp_push(0x80000062u + 2u * ((word >> 24) & 0x7F), 0);
    }
}

static void sj_setup(const SjCmd *c) {
    u32 tables = c->w[2], afc = c->w[3];
    sj.nvoices = (c->w[0] & 0xFFFF) > SJ_VOICE_MAX ? SJ_VOICE_MAX : (c->w[0] & 0xFFFF);
    sj.voice_addr = c->w[1];
    sj.echo_addr = c->w[4];
    for (u32 i = 0; i < 256; i++) sj.resample[i / 4][i % 4] = (s16)rd16(tables + 2 * i);
    for (u32 i = 0; i < 256; i++) sj.pattern[i / 64][i % 64] = (s16)rd16(tables + 0x200 + 2 * i);
    for (u32 i = 0; i < 128; i++) sj.placing[i] = sj_ver()->full ? (s16)rd16(tables + 0x400 + 2 * i) : 0;
    for (u32 i = 0; i < 32; i++) sj.afc[i / 2][i % 2] = (s16)rd16(afc + 2 * i);
}

static u32 sj_param_count(u32 cmd) {
    const SjVersion *ver = sj_ver();
    switch (cmd) {
    case 0x01: return 4;
    case 0x02: return ver->par02;
    case 0x0C: return ver->par0c;
    case 0x0D: return ver->par0d;
    case 0x0E: return 1;
    default:   return 0;
    }
}

static void sj_command(const SjCmd *c) {
    const SjVersion *ver = sj_ver();
    u32 word = c->w[0], cmd = (word >> 24) & 0x7F;
    g_sj_cmds++;
    if (sj_tracing()) {
        fprintf(stderr, "[sj] command %02x:", cmd);
        for (u32 i = 0; i < c->n; i++) fprintf(stderr, " %08x", c->w[i]);
        fprintf(stderr, "\n");
    }
    switch (cmd) {
    case 0x00: case 0x0A: case 0x0B: case 0x0C: case 0x0D: case 0x0E: case 0x0F:
        sj_done(word);
        break;
    case 0x01:
        sj_setup(c);
        sj_done(word);
        break;
    case 0x02:
        sj.frames = (word >> 16) & 0xFF;
        sj.volume = word & 0xFFFF;
        sj.out_l = c->w[1]; sj.out_r = c->w[2];
        if (!ver->full) sj_done(0x80000000u | sj.frames << 16);
        if (!sj.frames) break;
        sj.rendering = 1; sj.started = 0; sj.frame = 0; sj.voice = 0; sj.released = 0;
        if (ver->full) sj_render_go();
        break;
    case 0x03:
        if (ver->full) sj_done(word);
        break;
    default:
        if (!sj_warned_cmd) { fprintf(stderr, "[sj] unknown sound command %02x\n", cmd); sj_warned_cmd = 1; }
        sj_stop("unknown command", word);
        break;
    }
}


static void sj_run_queue(void) {
    while (sj.q_count && !sj.rendering && !sj.held && !sj.stopped) {
        SjCmd c = sj.queue[sj.q_head];
        sj.q_head = (sj.q_head + 1) % SJ_QUEUE; sj.q_count--;
        sj_command(&c);
    }
    if (sj.stopped) sj.q_count = 0;
}

static void sj_enqueue(const SjCmd *c) {
    if (!(c->w[0] & 0x80000000u)) return;
    if (sj.q_count >= SJ_QUEUE) {
        if (!sj_warned_queue) fprintf(stderr, "[sj] too many waiting commands, one dropped\n");
        sj_warned_queue = 1;
        return;
    }
    sj.queue[(sj.q_head + sj.q_count++) % SJ_QUEUE] = *c;
    sj_run_queue();
}


static void sj_control(u32 mail) {
    switch (mail & 0xFFFF) {
    case 0x0001:
        sj.held = 0;
        sj_run_queue();
        sj.other_left = 10;
        break;
    case 0x0002:
        sj.stopped = 1;
        dsp_rom_mode();
        break;
    case 0x0003:
        sj.held = 0;
        sj_run_queue();
        break;
    default:
        sj.stopped = 1;
        break;
    }
}

static void sj_mail_full(u32 mail) {
    const SjVersion *ver = sj_ver();
    if (sj.other_left) {
        u32 k = 10 - sj.other_left--;
        if (k == 3) sj.other_addr = mail;
        if (k == 4) sj.other_len = mail & 0xFFFF;
        if (!sj.other_left) {
            sj.handed_over = 1;
            dsp_swap_ucode(sj.other_addr, sj.other_len);
        }
        return;
    }
    switch (sj.grp) {
    case G_COMMAND:
        if (sj.grp_have < SJ_CMD_WORDS) sj.cur.w[sj.grp_have] = mail;
        sj.grp_have++;
        if (--sj.grp_left == 0) {
            sj.grp = G_IDLE;
            sj.cur.n = sj.grp_have < SJ_CMD_WORDS ? sj.grp_have : SJ_CMD_WORDS;
            sj_enqueue(&sj.cur);
        }
        return;
    case G_RELEASE:
        if (ver->release == REL_FRAME) {
            if (--sj.grp_left) { sj.rel_first = mail; return; }
            sj.flags[0] = (u16)(sj.rel_first >> 16); sj.flags[1] = (u16)sj.rel_first;
            sj.flags[2] = (u16)(mail >> 16); sj.flags[3] = (u16)mail;
            sj.released = SJ_VOICE_MAX;
        } else {
            u32 word_no = (mail >> 16) & 0xFF;
            sj.flags[word_no] = (u16)mail;
            sj.released = ((word_no & 0xF) + 1) * 16;
        }
        sj.grp = G_IDLE;
        sj_render_go();
        sj_run_queue();
        return;
    default:
        break;
    }
    if (mail & 0x80000000u) { sj_control(mail); return; }
    if (mail & 0xFFFF) {
        sj.grp = G_COMMAND; sj.grp_left = mail & 0xFFFF; sj.grp_have = 0;
        memset(&sj.cur, 0, sizeof sj.cur);
    } else if (!sj.rendering) {
        sj_stop("voice release while nothing is rendered", mail);
    } else {
        sj.grp = G_RELEASE; sj.grp_left = ver->release == REL_FRAME ? 2 : 1;
    }
}

static void sj_mail_short(u32 mail) {
    if (sj.rendering) {
        memset(sj.flags, 0xFF, sizeof sj.flags);
        sj.released = SJ_VOICE_MAX;
        sj.allow_irq = 1;
        sj_render_go();
        return;
    }
    if (sj.grp == G_IDLE) {
        u32 cmd = (mail >> 24) & 0x7F;
        if (cmd == 0x03) return;
        memset(&sj.cur, 0, sizeof sj.cur);
        sj.cur.w[0] = mail; sj.grp_have = 1;
        sj.grp_left = sj_param_count(cmd);
        sj.grp = G_COMMAND;
    } else {
        sj.cur.w[sj.grp_have++] = mail;
        sj.grp_left--;
    }
    if (!sj.grp_left) {
        sj.grp = G_IDLE;
        sj.cur.n = sj.grp_have;
        sj_command(&sj.cur);
    }
}


void sj_mail(u32 mail) {
    if (sj.version < 0 || sj.version >= SJ_NVERSIONS) return;
    if (sj_tracing()) fprintf(stderr, "[sj] mail %08x%s\n", mail, sj.stopped ? " (stopped)" : "");
    if (sj.stopped || sj.handed_over) return;
    if (sj_ver()->full) sj_mail_full(mail);
    else sj_mail_short(mail);
}


static int sj_start(int row, u32 id) {
    if (sj.handed_over && sj.hash == id) {
        sj.handed_over = 0;
        dsp_push(0xDCD10001u, 1);
        return 1;
    }
    memset(&sj, 0, sizeof sj);
    sj.hash = id; sj.version = row;
    if (sj_versions[row].full) {
        dsp_push(0xDCD10000u, 1);
        dsp_push(0xF3551111u, 0);
    } else {
        dsp_push(0x88881111u, 0);
    }
    if (sj_tracing()) fprintf(stderr, "[sj] sound program %08x: JSystem, %s mails\n", id,
                              sj_versions[row].full ? "FULL" : "SHORT");
    return 1;
}


int sj_select(u32 crc) {
    for (int i = 0; crc && i < SJ_NVERSIONS; i++) if (sj_versions[i].crc == crc) return sj_start(i, crc);
    sj.version = -1;
    return 0;
}
int sj_versions_count(void) { return SJ_NVERSIONS; }
int sj_test_select(int row) {
    if (row >= 0 && row < SJ_NVERSIONS) return sj_start(row, 0xF0000000u | (u32)row);
    sj.version = -1;
    return 0;
}

void sj_state_save(StBuf *b) {
    SB_VAR(b, sj);
}
int sj_state_load(StRead *r) {
    int got = SR_VAR(r, sj) != 0;
    if (sj.version >= SJ_NVERSIONS) sj.version = -1;
    return got;
}
