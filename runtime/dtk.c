













#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int dvd_read_stream(u32 off, u32 len, u8 *buf);

static int stream_on, stop_at_end, enabled = -1;
static u32 cur_start, cur_len, next_start, next_len, pos;
static s32 hl1, hl2, hr1, hr2;
static s16 blk_pcm[56];
static int blk_i = 28;
static u32 frac;
static s16 prev_l, prev_r, cur_l, cur_r;
static u8 cache[0x8000]; static u32 cache_off = 0xFFFFFFFFu;
u64 g_dtk_frames, g_dtk_starts, g_dtk_missing;

static int on(void) { if (enabled < 0) { const char *e = getenv("DTK"); enabled = !e || atoi(e) != 0; } return enabled; }
static s16 clamp16(s32 v) { return v < -32768 ? -32768 : v > 32767 ? 32767 : (s16)v; }
static s16 dec(s32 bits, s32 q, s32 *h1, s32 *h2) {
    s32 hist = 0;
    switch (q >> 4) {
    case 1: hist = *h1 * 0x3c; break;
    case 2: hist = *h1 * 0x73 - *h2 * 0x34; break;
    case 3: hist = *h1 * 0x62 - *h2 * 0x37; break;
    }
    hist = (hist + 0x20) >> 6;
    if (hist > 0x1fffff) hist = 0x1fffff;
    if (hist < -0x200000) hist = -0x200000;
    s32 cur = (((s16)(bits << 12) >> (q & 0xf)) << 6) + hist;
    *h2 = *h1; *h1 = cur;
    return clamp16(cur >> 6);
}
void dtk_decode_block(const u8 *b, s16 *pcm, s32 *st) {
    for (int i = 0; i < 28; i++) {
        pcm[2 * i] = dec(b[i + 4] & 0xf, b[0], &st[0], &st[1]);
        pcm[2 * i + 1] = dec(b[i + 4] >> 4, b[1], &st[2], &st[3]);
    }
}
static void reset_filter(void) { hl1 = hl2 = hr1 = hr2 = 0; blk_i = 28; }

void dtk_command(u32 cmd, u32 offset, u32 length) {
    if (!on()) return;
    int sub = (cmd >> 16) & 0xFF;
    if (sub == 0x01) { stop_at_end = 0; stream_on = 0; return; }
    if (sub != 0x00) return;
    if (offset == 0 && length == 0) { stop_at_end = 1; return; }
    if (stop_at_end) return;
    next_start = offset; next_len = length;
    if (!stream_on) {
        cur_start = next_start; cur_len = next_len; pos = cur_start; reset_filter(); stream_on = 1; g_dtk_starts++;
        prev_l = prev_r = cur_l = cur_r = 0; frac = 0;
        fprintf(stderr, "[dtk] music stream starts at disc offset %08x (%u KB)\n", offset, length >> 10);
    }
}


u32 dtk_status(int sub, u32 aicr) {
    if (!on()) return 0;
    switch (sub) {
    case 0: return (stream_on && (aicr & 1)) ? 1 : 0;
    case 1: return (pos & ~0x7FFFu) >> 2;
    case 2: return cur_start >> 2;
    case 3: return cur_len;
    }
    return 0;
}

static int next_sample(s16 *l, s16 *r) {
    if (blk_i >= 28) {
        if (!stream_on) return 0;
        if (pos >= cur_start + cur_len) {
            if (stop_at_end) { stop_at_end = 0; stream_on = 0; return 0; }
            pos = cur_start = next_start; cur_len = next_len; reset_filter();
        }
        u32 base = pos & ~(u32)(sizeof cache - 1);
        if (base != cache_off) {
            cache_off = base;
            if (!dvd_read_stream(base, sizeof cache, cache) && !g_dtk_missing++)
                fprintf(stderr, "[dtk] music stream file not on this disc copy (offset %08x): playing silence\n", pos);
        }
        s32 st[4] = {hl1, hl2, hr1, hr2};
        dtk_decode_block(cache + (pos - base), blk_pcm, st);
        hl1 = st[0]; hl2 = st[1]; hr1 = st[2]; hr2 = st[3];
        pos += 32; blk_i = 0;
    }
    *l = blk_pcm[2 * blk_i]; *r = blk_pcm[2 * blk_i + 1]; blk_i++;
    return 1;
}

void dtk_mix(s16 *lr, int frames, int out_rate, u32 aicr, u32 aivr) {
    if (!on() || !stream_on || !(aicr & 1)) return;
    u32 srate = (aicr & 2) ? 48000 : 32000;
    u32 step = (u32)(((u64)srate << 16) / (u32)out_rate);
    s32 vl = (s32)(aivr & 0xFF), vr = (s32)((aivr >> 8) & 0xFF);
    vl += vl >> 7; vr += vr >> 7;
    for (int i = 0; i < frames; i++) {
        frac += step;
        while (frac >= 0x10000) {
            frac -= 0x10000; prev_l = cur_l; prev_r = cur_r;
            if (!next_sample(&cur_l, &cur_r)) { cur_l = cur_r = 0; }
            g_dtk_frames++;
        }
        s32 sl = prev_l + (((s32)(cur_l - prev_l) * (s32)(frac >> 1)) >> 15);
        s32 sr = prev_r + (((s32)(cur_r - prev_r) * (s32)(frac >> 1)) >> 15);
        lr[2 * i] = clamp16(lr[2 * i] + ((sl * vl) >> 8));
        lr[2 * i + 1] = clamp16(lr[2 * i + 1] + ((sr * vr) >> 8));
    }
}


void dtk_state_save(StBuf *b) {
    SB_VAR(b, stream_on); SB_VAR(b, stop_at_end); SB_VAR(b, cur_start); SB_VAR(b, cur_len); SB_VAR(b, next_start);
    SB_VAR(b, next_len); SB_VAR(b, pos); SB_VAR(b, hl1); SB_VAR(b, hl2); SB_VAR(b, hr1); SB_VAR(b, hr2);
    SB_VAR(b, blk_pcm); SB_VAR(b, blk_i); SB_VAR(b, frac); SB_VAR(b, prev_l); SB_VAR(b, prev_r); SB_VAR(b, cur_l); SB_VAR(b, cur_r);
}
void dtk_state_load(StRead *r) {
    SR_VAR(r, stream_on); SR_VAR(r, stop_at_end); SR_VAR(r, cur_start); SR_VAR(r, cur_len); SR_VAR(r, next_start);
    SR_VAR(r, next_len); SR_VAR(r, pos); SR_VAR(r, hl1); SR_VAR(r, hl2); SR_VAR(r, hr1); SR_VAR(r, hr2);
    SR_VAR(r, blk_pcm); SR_VAR(r, blk_i); SR_VAR(r, frac); SR_VAR(r, prev_l); SR_VAR(r, prev_r); SR_VAR(r, cur_l); SR_VAR(r, cur_r);
    cache_off = 0xFFFFFFFFu;
}
