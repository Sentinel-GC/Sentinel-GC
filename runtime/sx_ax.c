





#include "ppc.h"
#include "sx_host.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

u8 *hw_aram(void);


u64 g_sx_voices;
u64 g_sx_out_peak;


#define SX_FRAME      160
#define SX_BLOCK      32
#define SX_BLOCKS     5
#define SX_LIST_MAX   1024
#define SX_CMD_LIMIT  3000
#define SX_VOICE_MAX  512
#define SX_UPD_PAIRS  64
#define SX_PROG_OLD   0x6a696ce7u


enum { B_ML, B_MR, B_MS, B_AL, B_AR, B_AS, B_BL, B_BR, B_BS, B_COUNT };

static s32 sx_bus[B_COUNT][SX_FRAME];
static u32 sx_hash;
static u32 sx_old_layout;
static u32 sx_comp_count;
static u32 sx_voice_head;
static int sx_warned_cmd, sx_warned_size;


static inline u32 sx_ram(u32 a) { return 0x80000000u | (a & 0x01FFFFFFu); }
static inline s32 sx_clamp16(s64 v) { return v < -32768 ? -32768 : v > 32767 ? 32767 : (s32)v; }

static inline u32 sx_aram8(u32 a) {
    u8 *m = hw_aram();
    return m ? m[a & 0x00FFFFFFu] : 0;
}

static void sx_bus_store(int bus, u32 addr) {
    for (int i = 0; i < SX_FRAME; i++) wr32(sx_ram(addr + 4u * i), (u32)sx_bus[bus][i]);
}
static void sx_bus_add(int bus, u32 addr) {
    for (int i = 0; i < SX_FRAME; i++) sx_bus[bus][i] = (s32)((u32)sx_bus[bus][i] + rd32(sx_ram(addr + 4u * i)));
}
static void sx_bus_load(int bus, u32 addr) {
    for (int i = 0; i < SX_FRAME; i++) sx_bus[bus][i] = (s32)rd32(sx_ram(addr + 4u * i));
}


enum {
    V_NEXT = 0, V_SRC_TYPE = 4, V_COEF_SEL = 5, V_MIXCTL = 6, V_RUNNING = 7, V_STREAM = 8, V_MIX = 9, V_UPD_COUNT = 34,
    V_UPD_ADDR = 39, V_LAST = 41, V_ENV_VOL = 50, V_ENV_STEP = 51, V_LOOPING = 55, V_FORMAT = 56, V_LOOP_ADDR = 57,
    V_END_ADDR = 59, V_CUR_ADDR = 61, V_COEF = 63, V_GAIN = 79, V_PRED = 80, V_HIST1 = 81, V_HIST2 = 82,
    V_RATIO = 83, V_FRAC = 85, V_INPUT = 86, V_LOOP_PRED = 90, V_LOOP_HIST1 = 91, V_LOOP_HIST2 = 92,
    V_LPF_ON = 93, V_LPF_LAST = 94, V_LPF_A0 = 95, V_LPF_B0 = 96, V_LOOP_COUNT = 97,
    V_WORDS_NEW = 98, V_WORDS_OLD = 94
};


static const struct { u8 pair, last; u16 on, ramp; } sx_busdef[B_COUNT] = {
    [B_ML] = { 0, 0, 0x0001, 0x0008 }, [B_MR] = { 1, 3, 0x0002, 0x0008 }, [B_MS] = { 7, 6, 0x0004, 0x0008 },
    [B_AL] = { 2, 1, 0x0010, 0x0040 }, [B_AR] = { 3, 4, 0x0020, 0x0040 }, [B_AS] = { 8, 7, 0x0080, 0x0100 },
    [B_BL] = { 4, 2, 0x0200, 0x0800 }, [B_BR] = { 5, 5, 0x0400, 0x0800 }, [B_BS] = { 6, 8, 0x1000, 0x2000 },
};

typedef struct {
    u16 w[V_WORDS_NEW];
    int old;

    u32 loop, end, cur;
    s32 hist1, hist2;
    u32 pred;
    int ended;
} SxVoice;


static void sx_mixer_control(const SxVoice *v, u32 *on_out, u32 *ramp_out) {
    u32 mc = v->w[V_MIXCTL], on = 0, ramp = 0;
    if (!v->old) {
        for (int b = 0; b < B_COUNT; b++) {
            if (mc & sx_busdef[b].on) {
                on |= 1u << b;
                if (mc & sx_busdef[b].ramp) ramp |= 1u << b;
            }
        }
    } else {

        enum {
            AUX_A = 1u << B_AL | 1u << B_AR, AUX_B = 1u << B_BL | 1u << B_BR,
            A_SUR = 1u << B_AS, B_SUR = 1u << B_BS, M_SUR = 1u << B_MS
        };
        static const u16 extra[2][8] = {
            { 0, AUX_A, AUX_B, AUX_A | AUX_B, M_SUR, AUX_A | A_SUR | M_SUR, AUX_B | B_SUR | M_SUR,
              AUX_A | A_SUR | AUX_B | B_SUR | M_SUR },
            { AUX_B, AUX_A | A_SUR | AUX_B, 0, 0, 0, 0, 0, 0 },
        };
        on = 1u << B_ML | 1u << B_MR | extra[(mc >> 4) & 1][mc & 7];
        if (mc & 0x08) ramp = on;
    }
    *on_out = on; *ramp_out = ramp;
}


static void sx_end_event(SxVoice *v) {
    if (v->w[V_LOOPING]) {
        v->pred = v->w[V_LOOP_PRED] & 0x7F;
        if (v->w[V_STREAM] != 1) {
            v->hist1 = (s16)v->w[V_LOOP_HIST1];
            v->hist2 = (s16)v->w[V_LOOP_HIST2];
        } else {
            v->w[V_LOOP_COUNT] = (u16)(v->w[V_LOOP_COUNT] + 1);
        }
    } else {
        v->w[V_RUNNING] = 0;
        v->ended = 1;
    }
}


static s32 sx_read_sample(SxVoice *v);
static s32 sx_next_sample(void *voice) { return sx_read_sample(voice); }
static s32 sx_read_sample(SxVoice *v) {
    if (v->ended) return 0;

    u32 fmt = v->w[V_FORMAT], unit = fmt & 3;
    u32 idx = (v->pred >> 4) & 7;
    s32 c1 = (s16)v->w[V_COEF + 2 * idx], c2 = (s16)v->w[V_COEF + 2 * idx + 1];
    s32 smp;

    if ((fmt & 0x0C) == 0) {


        u32 byte = sx_aram8(v->cur >> 1);
        s32 nib = (s32)((v->cur & 1) ? byte & 0xF : byte >> 4);
        if (nib > 7) nib -= 16;
        s64 predicted = (0x400 + (s64)c1 * v->hist1 + (s64)c2 * v->hist2) >> 11;
        smp = sx_clamp16((s64)nib * (1 << (v->pred & 0xF)) + predicted);
        v->hist2 = v->hist1; v->hist1 = smp;
        v->cur++;
        int at_end = v->cur == v->end + 1;
        if ((v->cur & 15) == 0) {
            v->pred = sx_aram8(v->cur >> 1) & 0x7F;
            v->cur += 2;
        }
        if (at_end) {
            v->cur = v->loop;
            sx_end_event(v);
        }
        return smp;
    }


    static const u8 shifts[4] = { 11, 0, 16, 0 };
    u32 shift = shifts[(fmt >> 4) & 3];
    s32 raw = 0;
    if (unit == 2) {
        raw = (s16)(sx_aram8(v->cur * 2) << 8 | sx_aram8(v->cur * 2 + 1));
    } else if (unit == 1) {
        raw = (s32)sx_aram8(v->cur);
    } else if (unit == 0) {
        u32 byte = sx_aram8(v->cur >> 1);
        raw = (s32)((v->cur & 1) ? byte & 0xF : byte >> 4);
    }
    s64 gain = (s16)v->w[V_GAIN];
    smp = (s16)(((gain * raw) >> shift) + (((s64)c1 * v->hist1) >> shift) + (((s64)c2 * v->hist2) >> shift));
    v->hist2 = v->hist1; v->hist1 = smp;
    v->cur++;
    if (v->cur == v->end + 1) {
        v->cur = v->loop;
        sx_end_event(v);
    }
    return smp;
}


static void sx_voice_read_block(SxVoice *v, s32 *out) {
    u16 *w = v->w;
    v->loop = ((u32)w[V_LOOP_ADDR] << 16 | w[V_LOOP_ADDR + 1]) & 0x3FFFFFFFu;
    v->end  = ((u32)w[V_END_ADDR] << 16 | w[V_END_ADDR + 1]) & 0x3FFFFFFFu;
    v->cur  = ((u32)w[V_CUR_ADDR] << 16 | w[V_CUR_ADDR + 1]) & 0xBFFFFFFFu;
    v->hist1 = (s16)w[V_HIST1]; v->hist2 = (s16)w[V_HIST2];
    v->pred = w[V_PRED] & 0x7F;
    v->ended = 0;

    s32 h[4];
    for (int i = 0; i < 4; i++) h[i] = (s16)w[V_INPUT + i];

    if (w[V_SRC_TYPE] == 0 || w[V_SRC_TYPE] == 1) {
        u32 ratio = (u32)w[V_RATIO] << 16 | w[V_RATIO + 1];

        if (w[V_SRC_TYPE] != 0 || !sxh_hq_block(w[V_COEF_SEL], ratio, &w[V_FRAC], h, out, SX_BLOCK, sx_next_sample, v)) {
            u64 pos = w[V_FRAC];
            for (int i = 0; i < SX_BLOCK; i++) {
                pos += ratio;
                while (pos >= 0x10000) {
                    h[0] = h[1]; h[1] = h[2]; h[2] = h[3];
                    h[3] = sx_read_sample(v);
                    pos -= 0x10000;
                }
                s64 f = (s64)pos;
                out[i] = (s16)((h[0] * (0x10000 - f) + h[1] * f) >> 16);
            }
            w[V_FRAC] = (u16)pos;
        }
    } else {
        for (int i = 0; i < SX_BLOCK; i++) out[i] = sx_read_sample(v);
        for (int i = 0; i < 4; i++) h[i] = out[SX_BLOCK - 4 + i];
    }
    for (int i = 0; i < 4; i++) w[V_INPUT + i] = (u16)h[i];
    w[V_CUR_ADDR] = (u16)(v->cur >> 16); w[V_CUR_ADDR + 1] = (u16)v->cur;
    w[V_HIST1] = (u16)v->hist1; w[V_HIST2] = (u16)v->hist2;
    w[V_PRED] = (u16)v->pred;
}


static void sx_voice_block(SxVoice *v, u32 addr, int at) {
    u16 *w = v->w;
    s32 smp[SX_BLOCK];
    u32 on, ramp;
    sx_mixer_control(v, &on, &ramp);

    SxhBlock hb; hb.live = 0;
    if (g_sxh_any) sxh_block_begin(&hb, addr, w, on, at);
    sx_voice_read_block(v, smp);
    g_sx_voices++;


    for (int i = 0; i < SX_BLOCK; i++) {
        smp[i] = sx_clamp16(((s64)smp[i] * (s16)w[V_ENV_VOL]) >> 15);
        w[V_ENV_VOL] = (u16)(w[V_ENV_VOL] + w[V_ENV_STEP]);
    }

    if (!v->old && w[V_LPF_ON]) {
        s64 a0 = w[V_LPF_A0], b0 = (s16)w[V_LPF_B0];
        s32 last = (s16)w[V_LPF_LAST];
        for (int i = 0; i < SX_BLOCK; i++) {
            last = sx_clamp16((a0 * smp[i] + b0 * last) >> 15);
            smp[i] = last;
        }
        w[V_LPF_LAST] = (u16)last;
    }


    for (int b = 0; b < B_COUNT; b++) {
        if (!(on & 1u << b)) continue;
        int k = V_MIX + 2 * sx_busdef[b].pair;
        u32 vol = w[k], step = (ramp & 1u << b) ? w[k + 1] : 0;
        s32 add = 0;

        int *sd = hb.live && b <= B_MS ? hb.sd[b] : NULL, *su = hb.live && b <= B_MS ? hb.su[b] : NULL;
        if (sd || su) {
            int dq = hb.dq[b], uq = hb.uq;
            for (int i = 0; i < SX_BLOCK; i++) {
                add = sx_clamp16(((s64)smp[i] * vol) >> 15);
                sx_bus[b][at + i] = (s32)((u32)sx_bus[b][at + i] + (u32)add);
                if (sd) sd[i] += (add * dq + 2048) >> 12;
                if (su) su[i] += (add * uq + 2048) >> 12;
                vol = (vol + step) & 0xFFFF;
            }
        } else
        for (int i = 0; i < SX_BLOCK; i++) {
            add = sx_clamp16(((s64)smp[i] * vol) >> 15);
            sx_bus[b][at + i] = (s32)((u32)sx_bus[b][at + i] + (u32)add);
            vol = (vol + step) & 0xFFFF;
        }
        w[k] = (u16)vol;
        w[V_LAST + sx_busdef[b].last] = (u16)add;
    }

    if (hb.live) sxh_block_end(&hb, smp, w, on);
}



static int sx_word_slot(const SxVoice *v, u32 guest) {
    if (!v->old) return guest < V_WORDS_NEW ? (int)guest : -1;
    if (guest < V_LPF_ON) return (int)guest;
    return guest == V_WORDS_OLD - 1 ? V_LOOP_COUNT : -1;
}



static u32 sx_voice_frame(u32 addr) {
    SxVoice v;
    memset(&v, 0, sizeof v);
    v.old = sx_old_layout != 0;
    u32 words = v.old ? V_WORDS_OLD : V_WORDS_NEW;
    for (u32 g = 0; g < words; g++) v.w[sx_word_slot(&v, g)] = (u16)rd16(sx_ram(addr + 2u * g));

    { extern void bb_voice(u32 a, unsigned running, unsigned fmt, u32 cur, u32 ratio) __attribute__((weak));
      if (bb_voice) bb_voice(addr, v.w[7], v.w[56], (u32)v.w[61] << 16 | v.w[62], (u32)v.w[83] << 16 | v.w[84]); }
    if (g_sxh_any) sxh_trace(addr, v.w, "in ");
    u32 cursor = 0;
    u32 table = (u32)v.w[V_UPD_ADDR] << 16 | v.w[V_UPD_ADDR + 1];
    for (int blk = 0; blk < SX_BLOCKS; blk++) {
        u32 n = v.w[V_UPD_COUNT + blk];
        for (u32 k = cursor; k < cursor + n && k < SX_UPD_PAIRS; k++) {
            int slot = sx_word_slot(&v, rd16(sx_ram(table + 4u * k)));
            if (slot >= 0) v.w[slot] = (u16)rd16(sx_ram(table + 4u * k + 2));
        }
        cursor += n;
        if (v.w[V_RUNNING] == 1) sx_voice_block(&v, addr, blk * SX_BLOCK);
    }

    if (g_sxh_any) sxh_trace(addr, v.w, "out");
    u32 next = (u32)v.w[V_NEXT] << 16 | v.w[V_NEXT + 1];
    for (u32 g = 0; g < words; g++) wr16(sx_ram(addr + 2u * g), v.w[sx_word_slot(&v, g)]);
    return next;
}


static void sx_process_voices(void) {
    u32 addr = sx_voice_head;
    sxh_voices_begin(addr);
    for (int n = 0; addr != 0 && n < SX_VOICE_MAX; n++) addr = sx_voice_frame(addr);
}


static void sx_cmd_frame_start(u32 addr) {
    for (int b = 0; b < B_COUNT; b++) {
        u32 start = rd32(sx_ram(addr + 6u * b));
        u32 step = (u32)(s32)(s16)rd16(sx_ram(addr + 6u * b + 4));
        for (int j = 0; j < SX_FRAME; j++) sx_bus[b][j] = start ? (s32)(start + (u32)j * step) : 0;
    }
    sxh_frame_start();
}

static void sx_cmd_mix_in(u32 addr, const u16 vol[3]) {
    for (int g = 0; g < 3; g++)
        for (int c = 0; c < 3; c++)
            for (int i = 0; i < SX_FRAME; i++) {
                s64 s = (s32)rd32(sx_ram(addr + 4u * (u32)(c * SX_FRAME + i)));
                sx_bus[g * 3 + c][i] = (s32)((u32)sx_bus[g * 3 + c][i] + (u32)((s * vol[g]) >> 15));
            }
}

static void sx_cmd_aux_exchange(int first_bus, u32 wr_addr, u32 rd_addr) {
    if (wr_addr)
        for (int c = 0; c < 3; c++) sx_bus_store(first_bus + c, wr_addr + 4u * SX_FRAME * (u32)c);
    sxh_aux_exchange(first_bus == B_AL ? 0 : 1, rd_addr);
    for (int c = 0; c < 3; c++) sx_bus_add(B_ML + c, rd_addr + 4u * SX_FRAME * (u32)c);
}

static void sx_cmd_output(u32 sur_addr, u32 lr_addr) {
    sxh_output(sx_bus[B_ML], sx_bus[B_MR], sur_addr);
    sx_bus_store(B_MS, sur_addr);
    for (int i = 0; i < SX_FRAME; i++) {
        s32 l = sx_clamp16(sx_bus[B_ML][i]), r = sx_clamp16(sx_bus[B_MR][i]);
        u64 al = (u64)(l < 0 ? -l : l), ar = (u64)(r < 0 ? -r : r);
        if (al > g_sx_out_peak) g_sx_out_peak = al;
        if (ar > g_sx_out_peak) g_sx_out_peak = ar;
        wr16(sx_ram(lr_addr + 4u * i), (u32)r & 0xFFFF);
        wr16(sx_ram(lr_addr + 4u * i + 2), (u32)l & 0xFFFF);
    }
}

static void sx_cmd_compressor(u32 threshold, u32 release, u32 table) {
    int loud = 0;
    for (int i = 0; i < SX_FRAME && !loud; i++) {
        s64 l = sx_bus[B_ML][i], r = sx_bus[B_MR][i];
        loud = (l < 0 ? -l : l) > (s64)threshold || (r < 0 ? -r : r) > (s64)threshold;
    }


    u32 row;
    if (loud) {
        row = sx_comp_count;
        sx_comp_count = release;
    } else if (sx_comp_count > 0) {
        sx_comp_count--;
        row = 11 + sx_comp_count;
    } else {
        return;
    }
    u32 gains = table + row * 2u * SX_FRAME;
    sxh_compressor(gains);
    for (int i = 0; i < SX_FRAME; i++) {
        s64 g = rd16(sx_ram(gains + 2u * i)) & 0xFFFF;
        sx_bus[B_ML][i] = (s32)((sx_bus[B_ML][i] * g) >> 15);
        sx_bus[B_MR][i] = (s32)((sx_bus[B_MR][i] * g) >> 15);
    }
}


static int sx_load_list(u16 *list, u32 addr, u32 size) {
    if (size > SX_LIST_MAX) {
        if (!sx_warned_size) { fprintf(stderr, "[sx] command list of %u words ignored\n", size); sx_warned_size = 1; }
        return 0;
    }
    for (u32 i = 0; i < size; i++) list[i] = (u16)rd16(sx_ram(addr + 2u * i));
    for (u32 i = size; i < SX_LIST_MAX + 1; i++) list[i] = 0x000F;
    return 1;
}

void sx_run_cmdlist(u32 addr, u32 size) {
    static u16 list[SX_LIST_MAX + 1 + 16];
    if (!sx_load_list(list, addr, size)) return;
    sxh_list_begin();
    for (int i = SX_LIST_MAX + 1; i < SX_LIST_MAX + 1 + 16; i++) list[i] = 0x000F;

    u32 p = 0;
#define W16()  (p < SX_LIST_MAX + 16 ? list[p++] : (u16)0x000F)
#define ADDR() (hi = W16(), (u32)hi << 16 | W16())
    for (int count = 0; count < SX_CMD_LIMIT && p < size; count++) {
        u32 hi, a, b;
        u16 cmd = W16();
        sxh_command(cmd);
        switch (cmd) {
        case 0x00: a = ADDR(); sx_cmd_frame_start(a); break;
        case 0x01: {
            u16 vol[3];
            a = ADDR(); vol[0] = W16(); vol[1] = W16(); vol[2] = W16();
            sx_cmd_mix_in(a, vol);
            break;
        }
        case 0x02: sx_voice_head = ADDR(); break;
        case 0x03: sx_process_voices(); break;
        case 0x04: a = ADDR(); b = ADDR(); sx_cmd_aux_exchange(B_AL, a, b); break;
        case 0x05: a = ADDR(); b = ADDR(); sx_cmd_aux_exchange(B_BL, a, b); break;
        case 0x06:
            a = ADDR();
            sxh_main_stored(a);
            for (int c = 0; c < 3; c++) sx_bus_store(B_ML + c, a + 4u * SX_FRAME * (u32)c);
            break;
        case 0x07:
            a = ADDR();
            sxh_main_replaced(a, 0);
            sx_bus_load(B_ML, a);
            memcpy(sx_bus[B_MR], sx_bus[B_ML], sizeof sx_bus[B_MR]);
            memset(sx_bus[B_MS], 0, sizeof sx_bus[B_MS]);
            break;
        case 0x08: p += 10; break;
        case 0x09: a = ADDR(); sx_cmd_aux_exchange(B_BL, 0, a); break;
        case 0x0A: case 0x0B: case 0x0C: break;
        case 0x0D: {
            a = ADDR(); b = W16();
            if (!sx_load_list(list, a, b)) return;
            size = b; p = 0;
            break;
        }
        case 0x0E: a = ADDR(); b = ADDR(); sx_cmd_output(a, b); break;
        case 0x0F: return;
        case 0x10:
            a = ADDR(); b = ADDR();
            sx_bus_store(B_BL, a); sx_bus_store(B_BR, a + 4u * SX_FRAME);
            sxh_return(1, 0, b); sxh_return(1, 1, b + 4u * SX_FRAME);
            sx_bus_load(B_BL, b); sx_bus_load(B_BR, b + 4u * SX_FRAME);
            for (int i = 0; i < SX_FRAME; i++) {
                sx_bus[B_ML][i] = (s32)((u32)sx_bus[B_ML][i] + (u32)sx_bus[B_BL][i]);
                sx_bus[B_MR][i] = (s32)((u32)sx_bus[B_MR][i] + (u32)sx_bus[B_BR][i]);
            }
            break;
        case 0x11:
            a = ADDR();
            sxh_main_replaced(a, 1);
            sx_bus_load(B_MR, a);
            for (int i = 0; i < SX_FRAME; i++) sx_bus[B_ML][i] = (s32)(0u - (u32)sx_bus[B_MR][i]);
            memset(sx_bus[B_MS], 0, sizeof sx_bus[B_MS]);
            break;
        case 0x12: {
            u32 thr = W16(), rel = W16();
            a = ADDR();
            sx_cmd_compressor(thr, rel, a);
            break;
        }
        case 0x13: {
            u32 ad[6];
            for (int i = 0; i < 6; i++) ad[i] = ADDR();
            for (int c = 0; c < 3; c++) sx_bus_store(B_AL + c, ad[0] + 4u * SX_FRAME * (u32)c);
            sx_bus_store(B_BS, ad[1]);
            sxh_return(0, 0, ad[2]); sxh_return(0, 1, ad[3]);
            sx_bus_add(B_ML, ad[2]); sx_bus_add(B_MR, ad[3]);
            sx_bus_add(B_BL, ad[4]); sx_bus_add(B_BR, ad[5]);
            break;
        }
        default:
            if (!sx_warned_cmd) { fprintf(stderr, "[sx] unknown sound command %04x, list stopped\n", cmd); sx_warned_cmd = 1; }
            return;
        }
    }
#undef W16
#undef ADDR
}


static void sx_reset(u32 hash, int old) {
    sx_hash = hash;
    sx_old_layout = old ? 1 : 0;
    sx_comp_count = 0;
    sx_voice_head = 0;
    memset(sx_bus, 0, sizeof sx_bus);
    sxh_program(hash, old);
}

int sx_select_ucode(u32 iram_addr, u32 len) {

    static const u32 known[] = {
        SX_PROG_OLD,
        0x4cb8233bu,
        0xd9d066eau,
        0xeb79c705u,
        0x8a7a05e2u,
    };
    u32 h = 0xFFFFFFFFu;
    for (u32 i = 0; i < len; i++) {
        h ^= rd8(sx_ram(iram_addr + i));
        for (int bit = 0; bit < 8; bit++) h = (h & 1) ? (h >> 1) ^ 0xEDB88320u : h >> 1;
    }
    h = ~h;
    int ax = 0;
    for (unsigned i = 0; i < sizeof known / sizeof known[0]; i++) if (known[i] == h) ax = 1;
    if (getenv("NOAUDIO")) {
        fprintf(stderr, "[sx] sound program %08x: NOAUDIO set, not handled\n", h);
        return 0;
    }
    if (!ax) {
        fprintf(stderr, "[sx] sound program %08x: not an AX program\n", h);
        return 0;
    }
    sx_reset(h, h == SX_PROG_OLD);
    fprintf(stderr, "[sx] sound program %08x: AX%s\n", h, sx_old_layout ? " (old voice layout)" : "");
    return 1;
}

void sx_test_set_layout(int old) { sx_reset(0, old); }



void sx_state_save(StBuf *b) {
    u32 hash = sx_hash; int old = (int)sx_old_layout; u16 comp = (u16)sx_comp_count;
    sb_put(b, "g_ucode", &hash, sizeof hash); sb_put(b, "old_layout", &old, sizeof old); sb_put(b, "compressor_pos", &comp, sizeof comp);
}

void sx_state_load(StRead *r) {
    u32 hash = 0; int old = 0; u16 comp = 0;
    sr_get(r, "g_ucode", &hash, sizeof hash); sr_get(r, "old_layout", &old, sizeof old); sr_get(r, "compressor_pos", &comp, sizeof comp);
    sx_hash = hash; sx_old_layout = old ? 1 : 0; sx_comp_count = comp;
    sxh_program(sx_hash, (int)sx_old_layout);
    sxh_state_loaded();
}
