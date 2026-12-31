


/* Ported from Dolphin (Source/Core/Core/HW/DSPHLE/UCodes/Zelda.cpp, Zelda.h, MailHandler.cpp), */
/* Copyright Dolphin Emulator Project, GPL-2.0-or-later. This file is therefore GPL-2.0-or-later too. */








#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void dsp_push(u32 mail, int irq);
void dsp_rom_mode(void);
void dsp_swap_ucode(u32 iram_mram_addr, u32 iram_size);
void zelda_renderer_setup(u32 vpb_base, u32 coeffs, u32 afc_coeffs, u32 reverb_pb, int light);

enum {
    NO_ARAM = 1, MAKE_DOLBY_LOUDER = 2, LIGHT_PROTOCOL = 4, FOUR_MIXING_DESTS = 8, TINY_VPB = 0x10,
    VOLUME_EXPLICIT_STEP = 0x20, SYNC_PER_FRAME = 0x40, NO_CMD_0D = 0x80, SUPPORTS_GBA_CRYPTO = 0x100,
    WEIRD_CMD_0C = 0x200, COMBINED_CMD_0D = 0x400,
};
static const struct { u32 crc, flags; const char *who; } UC[] = {
    {0x24B22038, LIGHT_PROTOCOL | FOUR_MIXING_DESTS | TINY_VPB | VOLUME_EXPLICIT_STEP | NO_CMD_0D | WEIRD_CMD_0C, "IPL NTSC"},
    {0x6BA3B3EA, LIGHT_PROTOCOL | FOUR_MIXING_DESTS | NO_CMD_0D, "IPL PAL"},
    {0xDF059F68, LIGHT_PROTOCOL | NO_CMD_0D | SUPPORTS_GBA_CRYPTO, "Pikmin 1 demo"},
    {0x4BE6A5CB, LIGHT_PROTOCOL | NO_CMD_0D | SUPPORTS_GBA_CRYPTO, "Pikmin 1 / Animal Crossing"},
    {0x42F64AC4, LIGHT_PROTOCOL | NO_CMD_0D | WEIRD_CMD_0C, "Luigi's Mansion"},
    {0x267FD05A, SYNC_PER_FRAME | NO_CMD_0D, "Pikmin 1 PAL"},
    {0x56D36052, SYNC_PER_FRAME | NO_CMD_0D, "Super Mario Sunshine"},
    {0x86840740, 0, "Wind Waker"},
    {0x2FCDF1EC, MAKE_DOLBY_LOUDER, "Four Swords / Mario Kart DD / Pikmin 2"},
    {0x6CA33A6D, MAKE_DOLBY_LOUDER | COMBINED_CMD_0D, "Twilight Princess / DK Jungle Beat"},
};

#define DSP_INIT        0xDCD10000u
#define DSP_RESUME      0xDCD10001u
#define DSP_SYNC        0xDCD10004u
#define DSP_FRAME_END   0xDCD10005u
#define MAIL_RESUME     0xCDD10000u
#define MAIL_NEW_UCODE  0xCDD10001u
#define MAIL_RESET      0xCDD10002u
#define MAIL_CONTINUE   0xCDD10003u

enum { WAITING, RENDERING, WRITING_CMD, HALTED };
static u32 g_flags; static int g_state;
static u32 expected_cmd_mails;
static u32 cmd_buf[64]; static u32 rd_off, wr_off; static u32 pending_cmds;
static int cmd_can_execute = 1;
static u32 req_frames, cur_frame, cur_voice, voices_per_frame, sync_max_voice;
static u16 skip_flags[256]; static int sync_second_half;
static u32 out_l, out_r; static u16 out_vol;
static int resume_pending;
static int upload_steps = -1; static u32 upload[10];
u64 g_zelda_frames, g_zelda_cmds;
static int trace = -1;

#define TR(...) do { if (trace) fprintf(stderr, __VA_ARGS__); } while (0)


int zelda_select(u32 hash) {
    if (trace < 0) trace = getenv("ZELDA_TRACE") != NULL;
    for (unsigned i = 0; i < sizeof UC / sizeof UC[0]; i++)
        if (UC[i].crc == hash) {
            g_flags = UC[i].flags;
            g_state = WAITING; rd_off = wr_off = pending_cmds = 0; cmd_can_execute = 1;
            req_frames = cur_frame = cur_voice = 0; sync_second_half = 0;
            fprintf(stderr, "[zelda] ucode %08x (%s), flags %03x: sound program emulated (%s)\n", hash, UC[i].who,
                    g_flags, "protocol + renderer");
            if (resume_pending) { resume_pending = 0; dsp_push(DSP_RESUME, 1); return 1; }
            if (g_flags & LIGHT_PROTOCOL) dsp_push(0x88881111u, 0);
            else { dsp_push(DSP_INIT, 1); dsp_push(0xF3551111u, 0); }
            return 1;
        }
    return 0;
}

static int rendering(void) { return cur_frame != req_frames; }
static u32 read32(void) {
    if (rd_off == wr_off) { TR("[zelda] reading too many command params\n"); return 0; }
    u32 v = cmd_buf[rd_off]; rd_off = (rd_off + 1) % 64; return v;
}
static void write32(u32 v) { cmd_buf[wr_off] = v; wr_off = (wr_off + 1) % 64; }

static void ack(int done_rendering, u16 sync) {
    if (g_flags & LIGHT_PROTOCOL) {
        sync = 2 * ((sync >> 8) & 0x7F) + 0x62;
        dsp_push(0x80000000u | sync, 0);
        return;
    }
    dsp_push(done_rendering ? DSP_FRAME_END : DSP_SYNC, 1);
    if (!done_rendering) dsp_push(0xF3550000u | sync, 0);
}

void zelda_prepare_frame(void); void zelda_add_voice(u16 id); void zelda_finalize_frame(u32 lbuf, u32 rbuf, u16 volume);
static void render_audio(void) {
    if (!rendering()) return;
    while (cur_frame < req_frames) {
        if (cur_voice == 0) zelda_prepare_frame();
        u32 n = voices_per_frame < 256 * 16 ? voices_per_frame : 256 * 16;
        while (cur_voice < n) {
            if (cur_voice >= sync_max_voice) return;
            u16 f = skip_flags[cur_voice >> 4];
            if (f & (1u << (15 - (cur_voice & 15)))) zelda_add_voice((u16)cur_voice);
            cur_voice++;
        }
        if (!(g_flags & LIGHT_PROTOCOL)) ack(0, 0xFF00 | cur_frame);
        zelda_finalize_frame(out_l, out_r, out_vol);
        out_l += 0x50 * 2; out_r += 0x50 * 2;
        g_zelda_frames++;
        cur_voice = 0; sync_max_voice = 0; cur_frame++;
    }
    if (!(g_flags & LIGHT_PROTOCOL)) { ack(1, 0); cmd_can_execute = 0; }
    else g_state = WAITING;
}

static void run_pending(void) {
    if (rendering() || !cmd_can_execute) return;
    while (pending_cmds) {
        u32 m = read32();
        if (!(m & 0x80000000u)) continue;
        u32 cmd = (m >> 24) & 0x7F; u16 sync = m >> 16, extra = m & 0xFFFF;
        pending_cmds--; g_zelda_cmds++;
        TR("[zelda] command %02x (%08x)\n", cmd, m);
        switch (cmd) {
        case 0x00: case 0x0A: case 0x0B: case 0x0F: ack(0, sync); break;
        case 0x03: if (!(g_flags & LIGHT_PROTOCOL)) ack(0, sync); break;
        case 0x04: case 0x05: case 0x06: case 0x07: case 0x08: case 0x09:
            fprintf(stderr, "[zelda] command %02x halts this ucode\n", cmd); g_state = HALTED; return;
        case 0x01: {
            voices_per_frame = extra;
            u32 vpb = read32(), coeffs = read32(), afc = read32(), reverb = read32();
            zelda_renderer_setup(vpb, coeffs, afc, reverb, (g_flags & LIGHT_PROTOCOL) != 0);
            ack(0, sync);
            break;
        }
        case 0x02:
            req_frames = (m >> 16) & 0xFF;
            out_vol = m & 0xFFFF;
            out_l = read32(); out_r = read32();
            if (g_flags & COMBINED_CMD_0D) { read32(); read32(); }
            cur_frame = 0; cur_voice = 0;
            if (g_flags & LIGHT_PROTOCOL) { ack(0, req_frames); g_state = RENDERING; }
            else render_audio();
            return;
        case 0x0C:
            if (g_flags & SUPPORTS_GBA_CRYPTO) read32();
            else if (g_flags & WEIRD_CMD_0C) { read32(); read32(); }
            ack(0, sync);
            break;
        case 0x0D:
            if (!(g_flags & NO_CMD_0D)) read32();
            ack(0, sync);
            break;
        case 0x0E: read32(); ack(0, sync); break;
        default:
            fprintf(stderr, "[zelda] unknown command %02x (%08x): halting\n", cmd, m); g_state = HALTED; return;
        }
    }
}

static void mail_default(u32 m) {
    switch (g_state) {
    case WAITING:
        if (m & 0x80000000u) {
            if ((m & 0xFFFF0000u) != 0xCDD10000u) m = 0xCDD10000u | (m & 0xFFFF);
            switch (m) {
            case MAIL_NEW_UCODE:
                cmd_can_execute = 1; run_pending();
                TR("[zelda] ucode being replaced\n");
                upload_steps = 0;
                break;
            case MAIL_RESET: g_state = HALTED; dsp_rom_mode(); break;
            case MAIL_CONTINUE: cmd_can_execute = 1; run_pending(); break;
            default: g_state = HALTED; break;
            }
        } else if (!(m & 0xFFFF)) {
            g_state = rendering() ? RENDERING : HALTED;
            if (g_state == HALTED) fprintf(stderr, "[zelda] sync mail %08x while not rendering: halted\n", m);
        } else { g_state = WRITING_CMD; expected_cmd_mails = m & 0xFFFF; }
        break;
    case RENDERING:
        if (g_flags & SYNC_PER_FRAME) {
            int base = sync_second_half ? 2 : 0;
            skip_flags[base] = m >> 16; skip_flags[base + 1] = m & 0xFFFF;
            if (sync_second_half) sync_max_voice = 0xFFFF;
            render_audio();
            if (sync_second_half) g_state = WAITING;
            sync_second_half = !sync_second_half;
        } else {
            sync_max_voice = (((m >> 16) & 0xF) + 1) << 4;
            skip_flags[(m >> 16) & 0xFF] = m & 0xFFFF;
            render_audio();
            g_state = WAITING;
        }
        break;
    case WRITING_CMD:
        write32(m);
        if (--expected_cmd_mails == 0) { pending_cmds++; g_state = WAITING; run_pending(); }
        break;
    case HALTED:
        TR("[zelda] mail %08x while halted\n", m);
        break;
    }
}

static void mail_light(u32 m) {
    int add = 1;
    switch (g_state) {
    case WAITING:
        write32(m);
        switch ((m >> 24) & 0x7F) {
        case 0x00: expected_cmd_mails = 0; break;
        case 0x01: expected_cmd_mails = 4; break;
        case 0x02: expected_cmd_mails = 2; break;
        case 0x03: add = 0; break;
        case 0x0C: expected_cmd_mails = (g_flags & SUPPORTS_GBA_CRYPTO) ? 1 : (g_flags & WEIRD_CMD_0C) ? 2 : 0; break;
        default: fprintf(stderr, "[zelda] unknown light-protocol command %08x\n", m); break;
        }
        if (expected_cmd_mails) g_state = WRITING_CMD;
        else if (add) { pending_cmds++; run_pending(); }
        break;
    case WRITING_CMD:
        write32(m);
        if (--expected_cmd_mails == 0) { pending_cmds++; g_state = WAITING; run_pending(); }
        break;
    case RENDERING:
        sync_max_voice = 0xFFFFFFFFu;
        memset(skip_flags, 0xFF, sizeof skip_flags);
        render_audio();
        { void dsp_raise_irq(void); dsp_raise_irq(); }
        break;
    case HALTED:
        break;
    }
}

void zelda_mail(u32 m) {
    TR("[zelda] <- cpu %08x (state %d)\n", m, g_state);
    if (upload_steps >= 0) {
        upload[upload_steps++] = m;
        if (upload_steps == 10) {
            upload_steps = -1;
            resume_pending = 1;
            TR("[zelda] next ucode: iram from %08x, %x bytes, start %04x\n", upload[3], upload[4] & 0xFFFF, upload[6] & 0xFFFF);
            dsp_swap_ucode(upload[3], upload[4] & 0xFFFF);
        }
        return;
    }
    if (g_flags & LIGHT_PROTOCOL) mail_light(m); else mail_default(m);
}


#include <stddef.h>
u8 *hw_aram(void);
#define ARAM_SIZE (16u << 20)

typedef struct {
    u16 enabled, done, resampling_ratio, unk_03, reset_vpb, end_reached, use_constant_sample, samples_to_keep_count;
    struct { u16 id; s16 target_volume, current_volume; u16 unk; } channels[6];
    u16 unk_20_28[8];
    u16 dolby_voice_position; s16 dolby_reverb_factor, dolby_volume_current, dolby_volume_target;
    u16 use_dolby_volume, unk_2D, unk_2E, unk_2F;
    u16 current_pos_frac, unk_31, afc_remaining_decoded_samples; s16 constant_sample;
    u16 current_position_h, current_position_l, samples_before_loop, unk_37;
    u16 current_aram_addr_h, current_aram_addr_l, remaining_length_h, remaining_length_l;
    s16 resample_buffer[4];
    s16 variable_fir_history[20];
    s16 biquad_xn1, biquad_xn2, biquad_yn1, biquad_yn2;
    s16 afc_remaining_samples[0x10];
    s16 low_pass_yn1, low_pass_xn1;
    u16 unk_6A_80[0x80 - 0x6A];
    u16 samples_source_type, is_looping; s16 loop_yn1, loop_yn2;
    u16 filter_bits, end_requested, unk_86, unk_87;
    u16 loop_address_h, loop_address_l, loop_start_position_h, loop_start_position_l;
    u16 base_address_h, base_address_l, unk_8E, unk_8F;
    u16 variable_fir_coeffs[20];
    s16 biquad_bn1, biquad_bn2, biquad_an1, biquad_an2;
    u16 low_pass_coeff;
    u16 padding[0xC0];
} VPB;
_Static_assert(offsetof(VPB, current_pos_frac) == 0x30 * 2, "VPB layout");
_Static_assert(offsetof(VPB, afc_remaining_samples) == 0x58 * 2, "VPB layout");
_Static_assert(offsetof(VPB, samples_source_type) == 0x80 * 2, "VPB layout");
_Static_assert(offsetof(VPB, low_pass_coeff) == 0xA8 * 2, "VPB layout");
#define G32(v, f) (((u32)(v)->f##_h << 16) | (v)->f##_l)
#define S32(v, f, x) do { u32 _x = (x); (v)->f##_h = _x >> 16; (v)->f##_l = _x & 0xFFFF; } while (0)
enum { SRC_SQUARE_WAVE = 0, SRC_SAW_WAVE = 1, SRC_SQUARE_WAVE_25PCT = 3, SRC_CONST_PATTERN_0 = 7,
       SRC_CONST_PATTERN_0_VARIABLE_STEP = 10, SRC_CONST_PATTERN_1 = 4, SRC_CONST_PATTERN_2 = 11, SRC_CONST_PATTERN_3 = 12,
       SRC_AFC_LQ_FROM_ARAM = 5, SRC_PCM8_FROM_ARAM = 8, SRC_AFC_HQ_FROM_ARAM = 9, SRC_PCM16_FROM_ARAM = 16,
       SRC_PCM16_FROM_MRAM = 33 };

typedef s16 MixBuf[0x50];
static MixBuf b_fl, b_fr, b_bl, b_br, b_flr, b_frr, b_blr, b_brr, b_u0r, b_u1r, b_u0, b_u1, b_u2;
static int r_prepared; static u32 r_vpb_base, r_reverb_base, r_aram_base;
static s16 sine_table[0x80], const_patterns[0x100], resampling_coeffs[0x100], afc_coeffs[0x20];
static u16 reverb_frames[4]; static s16 last8[4][8];
static int r_light;
u64 g_zelda_voices;

static s32 clamp16(s64 v) { return v < -0x8000 ? -0x8000 : v > 0x7FFF ? 0x7FFF : (s32)v; }
static void copy_from_emu(s16 *dst, u32 addr, u32 n) { for (u32 i = 0; i < n; i++) dst[i] = (s16)rd16(addr + 2 * i); }
static void copy_to_emu(u32 addr, const s16 *src, u32 n) { for (u32 i = 0; i < n; i++) wr16(addr + 2 * i, (u16)src[i]); }
static void vol_inplace(s16 *b, u16 vol, int B) {
    for (int i = 0; i < 0x50; i++) { s32 t = (s32)((u32)b[i] * (u32)vol); t >>= 16 - B; b[i] = (s16)clamp16(t); }
}
static s32 add_ramp(s16 *dst, const s16 *src, s32 vol, s32 step) {
    if (!vol && !step) return vol;
    for (int i = 0; i < 0x50; i++) { dst[i] += ((vol >> 16) * src[i]) >> 16; vol += step; }
    return vol;
}
static void add_vol(s16 *dst, const s16 *src, int count, u16 vol) {
    while (count--) { s32 v = ((s32)*src++ * (s32)vol) >> 15; *dst++ += (s16)clamp16(v); }
}



int smix_active(void); int smix_delta_q12(int cls);
void smix_frame(const s16 *l, const s16 *r, const s32 *dl, const s32 *dr, const s32 *ul, const s32 *ur, const s32 *px, int n);
int smix_up_q12(int cls);
static s32 zd_l[0x50], zd_r[0x50], zu_l[0x50], zu_r[0x50]; static int zd_on;
static void add_ramp_d(s32 *dd, const s16 *src, s32 vol, s32 step, int dq) {
    for (int i = 0; i < 0x50; i++) { dd[i] += ((((vol >> 16) * src[i]) >> 16) * dq) >> 12; vol += step; }
}

static int zelda_voice_class(u16 id, const void *vpb);
static int zprobe = -1;
static s16 *buffer_for_id(u16 id) {
    switch (id) {
    case 0x0D00: return b_fl; case 0x0D60: return b_fr; case 0x0F40: return b_bl; case 0x0CA0: return b_br;
    case 0x0E80: return b_flr; case 0x0EE0: return b_frr; case 0x0C00: return b_blr; case 0x0C50: return b_brr;
    case 0x0DC0: return b_u0r; case 0x0E20: return b_u1r; case 0x09A0: return b_u0; case 0x0FA0: return b_u1;
    case 0x0B00: return b_u2;
    }
    return NULL;
}

void zelda_renderer_setup(u32 vpb_base, u32 coeffs, u32 afc, u32 reverb_pb, int light) {
    r_vpb_base = vpb_base; r_light = light;
    copy_from_emu(resampling_coeffs, coeffs, 0x100);
    copy_from_emu(const_patterns, coeffs + 0x200, 0x100);
    if (!light) copy_from_emu(sine_table, coeffs + 0x400, 0x80);
    copy_from_emu(afc_coeffs, afc, 0x20);
    r_reverb_base = reverb_pb;
}

static void apply_reverb(int post) {
    if (!r_reverb_base) return;
    s16 *rbufs[4] = {b_u0r, b_u1r, b_flr, b_frr};
    for (int k = 0; k < 4; k++) {
        u32 a = r_reverb_base + k * 32;
        u16 enabled = rd16(a), cb_size = rd16(a + 2);
        u32 cb_base = ((u32)rd16(a + 4) << 16) | rd16(a + 6);
        u16 dest_id[2] = {rd16(a + 8), rd16(a + 12)}, dest_vol[2] = {rd16(a + 10), rd16(a + 14)};
        s16 fc[8]; for (int j = 0; j < 8; j++) fc[j] = (s16)rd16(a + 16 + 2 * j);
        if (!enabled) continue;
        u16 idx = reverb_frames[k];
        u32 mram = cb_base + idx * 0x50 * 2;
        if (!post) {
            s16 buf[0x58];
            for (int i = 0; i < 8; i++) buf[i] = last8[k][i];
            copy_from_emu(buf + 8, mram, 0x50);
            for (int i = 0; i < 8; i++) last8[k][i] = buf[0x50 + i];
            #define FILTER() for (int i = 0; i < 0x50; i++) { s32 sm = 0; for (int j = 0; j < 8; j++) sm += (s32)buf[i + j] * fc[j]; buf[i] = (s16)clamp16(sm >> 15); }
            if (enabled & 1) { FILTER(); }
            for (int d = 0; d < 2; d++) {
                if (!dest_id[d]) continue;
                s16 *db = buffer_for_id(dest_id[d]);
                if (db) add_vol(db, buf, 0x50, dest_vol[d]);
            }
            if (enabled & 2) { FILTER(); }
            #undef FILTER
            memcpy(rbufs[k], buf, sizeof(MixBuf));
        } else {
            copy_to_emu(mram, rbufs[k], 0x50);
            reverb_frames[k] = cb_size ? (u16)((idx + 1) % cb_size) : 0;
        }
    }
}

void zelda_prepare_frame(void) {
    if (r_prepared) return;
    memset(b_fl, 0, sizeof b_fl); memset(b_fr, 0, sizeof b_fr);
    zd_on = smix_active(); if (zd_on) { memset(zd_l, 0, sizeof zd_l); memset(zd_r, 0, sizeof zd_r); memset(zu_l, 0, sizeof zu_l); memset(zu_r, 0, sizeof zu_r); }
    vol_inplace(b_bl, 0x6784, 1); vol_inplace(b_br, 0x6784, 1);
    apply_reverb(0);
    add_vol(b_flr, b_blr, 0x50, 0x7FFF);
    add_vol(b_frr, b_blr, 0x50, 0xB820);
    add_vol(b_flr, b_brr + 0x28, 0x28, 0xB820);
    add_vol(b_frr, b_brr + 0x28, 0x28, 0x7FFF);
    memset(b_blr, 0, sizeof b_blr); memset(b_brr, 0, sizeof b_brr);
    s16 *p2 = const_patterns + 2 * 0x40;
    s32 yn2 = p2[0x40 - 2], yn1 = p2[0x40 - 1], v;
    for (int i = 0; i < 0x40; i += 2) {
        v = yn2 * yn1 - (p2[i] << 16); yn2 = yn1; yn1 = p2[i]; p2[i] = (s16)(v >> 16);
        v = 2 * (yn2 * yn1 + (p2[i + 1] << 16)); yn2 = yn1; yn1 = p2[i + 1]; p2[i + 1] = (s16)(v >> 16);
    }
    s16 *p3 = const_patterns + 3 * 0x40;
    yn2 = p3[0x40 - 2]; yn1 = p3[0x40 - 1];
    s16 acc = (s16)yn1;
    s16 step = (s16)(p3[0] + ((yn1 * yn2 + ((yn2 << 16) + yn1)) >> 16));
    step = (s16)((step & 0x1FF) | 0x2000);
    for (s32 i = 0; i < 0x40; i++) p3[i] = (s16)(acc + (i + 1) * step);
    r_prepared = 1;
}

static void fetch_vpb(u16 id, VPB *v) {
    u32 words = (g_flags & TINY_VPB) ? 0x80 : 0xC0;
    u16 *w = (u16 *)v;
    memset(v, 0, sizeof *v);
    for (u32 i = 0; i < words; i++) w[i] = rd16(r_vpb_base + id * words * 2 + 2 * i);
    if (g_flags & TINY_VPB) {
        for (int i = 0; i < 0x40; i++) { w[0x80 + i] = w[0x40 + i]; w[0x40 + i] = 0; }
        for (int i = 0; i < 0x10; i++) { w[0x58 + i] = w[0x30 + i]; w[0x30 + i] = 0; }
        for (int i = 0; i < 0x18; i++) { w[0x30 + i] = w[0x18 + i]; w[0x18 + i] = 0; }
    }
}
static void store_vpb(u16 id, VPB *v) {
    u32 words = (g_flags & TINY_VPB) ? 0x80 : 0xC0;
    u16 *w = (u16 *)v;
    if (g_flags & TINY_VPB) {
        for (int i = 0; i < 0x18; i++) { w[0x18 + i] = w[0x30 + i]; w[0x30 + i] = 0; }
        for (int i = 0; i < 0x10; i++) { w[0x30 + i] = w[0x58 + i]; w[0x58 + i] = 0; }
        for (int i = 0; i < 0x40; i++) { w[0x40 + i] = w[0x80 + i]; w[0x80 + i] = 0; }
    }
    for (u32 i = 0; i < words - 0x40; i++) wr16(r_vpb_base + id * words * 2 + 2 * i, w[i]);
}

static const u8 *aram_ptr(u32 off, u32 size) {
    if (g_flags & NO_ARAM) return NULL;
    (void)r_aram_base;
    if (off >= ARAM_SIZE || size > ARAM_SIZE - off) return NULL;
    return hw_aram() + off;
}
static u16 needed_raw(const VPB *v) { return (u16)((v->current_pos_frac + 0x50 * (u32)v->resampling_ratio) >> 12); }

static void resample(VPB *v, const s16 *src, s16 *dst) {
    u32 ratio = v->resampling_ratio, pos = v->current_pos_frac;
    if ((ratio >> 12) >= 4) {
        for (int i = 0; i < 0x50; i++) { pos += ratio; dst[i] = src[pos >> 12]; }
    } else {
        for (int i = 0; i < 0x50; i++) {
            const s16 *c = &resampling_coeffs[((pos & 0xFFF) >> 6) * 4];
            const s16 *in = &src[pos >> 12];
            s64 acc = 0;
            for (int k = 0; k < 4; k++) acc += (s64)2 * c[k] * in[k];
            dst[i] = (s16)clamp16(acc >> 16);
            pos += ratio;
        }
    }
    for (int i = 0; i < 4; i++) v->resample_buffer[i] = src[(pos >> 12) + i];
    v->constant_sample = dst[0x4F];
    v->current_pos_frac = pos & 0xFFF;
}

static void download_pcm(s16 *dst, VPB *v, u16 n, int bytes) {
    if (v->done) { for (u16 i = 0; i < n; i++) dst[i] = 0; return; }
    if (v->reset_vpb) {
        S32(v, remaining_length, G32(v, loop_start_position) - G32(v, current_position));
        S32(v, current_aram_addr, G32(v, base_address) + G32(v, current_position) * bytes);
    }
    v->end_reached = 0;
    while (n) {
        if (v->end_reached) {
            v->end_reached = 0;
            if (!v->is_looping) { for (u16 i = 0; i < n; i++) dst[i] = 0; v->done = 1; break; }
            S32(v, current_position, G32(v, loop_address));
            S32(v, remaining_length, G32(v, loop_start_position) - G32(v, current_position));
            S32(v, current_aram_addr, G32(v, base_address) + G32(v, current_position) * bytes);
        }
        u32 rem = G32(v, remaining_length);
        u16 cnt = (u16)(rem < n ? rem : n);
        const u8 *p = aram_ptr(G32(v, current_aram_addr), cnt * bytes);
        for (u16 i = 0; i < cnt; i++) {
            if (!p) { *dst++ = 0; continue; }
            if (bytes == 1) *dst++ = (s16)((s8)p[i] << 8);
            else *dst++ = (s16)((p[2 * i] << 8) | p[2 * i + 1]);
        }
        S32(v, remaining_length, rem - cnt);
        S32(v, current_aram_addr, G32(v, current_aram_addr) + cnt * bytes);
        n -= cnt;
        if (!G32(v, remaining_length)) v->end_reached = 1;
    }
}

static void decode_afc(VPB *v, s16 *dst, u32 blocks) {
    u32 addr = G32(v, current_aram_addr);
    const u8 *src = aram_ptr(addr, blocks * v->samples_source_type);
    S32(v, current_aram_addr, addr + blocks * v->samples_source_type);
    if (!src) { memset(dst, 0, blocks * 16 * sizeof(s16)); return; }
    for (u32 b = 0; b < blocks; b++) {
        s16 nib[16];
        s16 delta = (s16)(1 << ((*src >> 4) & 0xF));
        s16 idx = *src & 0xF;
        src++;
        if (v->samples_source_type == SRC_AFC_HQ_FROM_ARAM) {
            for (int i = 0; i < 16; i += 2) { nib[i] = *src >> 4; nib[i + 1] = *src & 0xF; src++; }
            for (int i = 0; i < 16; i++) nib[i] = (s16)((s16)(nib[i] << 12) >> 1);
        } else {
            for (int i = 0; i < 16; i += 4) {
                nib[i] = (*src >> 6) & 3; nib[i + 1] = (*src >> 4) & 3; nib[i + 2] = (*src >> 2) & 3; nib[i + 3] = *src & 3; src++;
            }
            for (int i = 0; i < 16; i++) nib[i] = (s16)((s16)(nib[i] << 14) >> 1);
        }
        s32 yn1 = v->afc_remaining_samples[0xF], yn2 = v->afc_remaining_samples[0xE];
        for (int i = 0; i < 16; i++) {
            s32 sm = delta * nib[i] + yn1 * afc_coeffs[idx * 2] + yn2 * afc_coeffs[idx * 2 + 1];
            sm >>= 11;
            sm = clamp16(sm);
            *dst++ = (s16)sm;
            yn2 = yn1; yn1 = sm;
        }
        v->afc_remaining_samples[0xE] = (s16)yn2; v->afc_remaining_samples[0xF] = (s16)yn1;
    }
}

static void download_afc(s16 *dst, VPB *v, u16 n) {
    if (v->reset_vpb) {
        v->afc_remaining_samples[0xF] = 0; v->afc_remaining_samples[0xE] = 0;
        v->afc_remaining_decoded_samples = 0;
        S32(v, remaining_length, G32(v, loop_start_position));
        S32(v, current_aram_addr, G32(v, base_address));
    }
    if (v->done) { for (u16 i = 0; i < n; i++) dst[i] = 0; return; }
    if (v->afc_remaining_decoded_samples > 0x10) v->afc_remaining_decoded_samples = 0x10;
    for (int guard = 0; guard < 64; guard++) {
        u16 out = v->afc_remaining_decoded_samples < n ? v->afc_remaining_decoded_samples : n;
        s16 *base = &v->afc_remaining_samples[0x10 - v->afc_remaining_decoded_samples];
        for (u16 i = 0; i < out; i++) *dst++ = base[i];
        v->afc_remaining_decoded_samples -= out;
        n -= out;
        if (n == 0) return;
        if (n <= G32(v, remaining_length)) {
            u16 blocks = (u16)((n + 0xF) >> 4), decoded = (u16)(blocks << 4);
            if (decoded < G32(v, remaining_length)) {
                v->afc_remaining_decoded_samples = decoded - n;
                S32(v, remaining_length, G32(v, remaining_length) - decoded);
            } else {
                v->afc_remaining_decoded_samples = (u16)(G32(v, remaining_length) - n);
                S32(v, remaining_length, 0);
            }
            decode_afc(v, dst, blocks);
            if (v->afc_remaining_decoded_samples) {
                for (int i = 0; i < 0x10; i++) v->afc_remaining_samples[i] = dst[decoded - 0x10 + i];
                if (!G32(v, remaining_length) && G32(v, loop_start_position)) {
                    base = v->afc_remaining_samples + ((G32(v, loop_start_position) + 0xF) & 0xF);
                    for (int i = 0; i < v->afc_remaining_decoded_samples; i++) v->afc_remaining_samples[0x10 - i - 1] = *base--;
                }
            }
            return;
        }
        if (G32(v, remaining_length)) {
            n -= (u16)G32(v, remaining_length);
            decode_afc(v, dst, (G32(v, remaining_length) + 0xF) >> 4);
            dst += G32(v, remaining_length);
        }
        if (!v->is_looping) { v->done = 1; for (u16 i = 0; i < n; i++) *dst++ = 0; return; }
        u32 loop_off = (G32(v, loop_address) >> 4) * v->samples_source_type;
        S32(v, current_aram_addr, G32(v, base_address) + loop_off);
        v->afc_remaining_samples[0xE] = v->loop_yn2; v->afc_remaining_samples[0xF] = v->loop_yn1;
        decode_afc(v, v->afc_remaining_samples, 1);
        v->afc_remaining_decoded_samples = (u16)(0x10 - (G32(v, loop_address) & 0xF));
        u32 rl = G32(v, loop_start_position) - v->afc_remaining_decoded_samples - G32(v, loop_address);
        S32(v, remaining_length, rl);
    }
    for (u16 i = 0; i < n; i++) *dst++ = 0;
}

static void download_mram(s16 *dst, VPB *v, u16 n) {
    u32 addr = G32(v, base_address) + v->current_position_h * 2;
    u32 rem = G32(v, remaining_length);
    if (n > rem) {
        s16 last = 0;
        if (rem) { copy_from_emu(dst, addr, rem); last = dst[rem - 1]; }
        for (u32 i = rem; i < n; i++) dst[i] = last;
        v->current_position_h += rem;
        S32(v, remaining_length, 0);
        v->done = 1;
    } else {
        S32(v, remaining_length, rem - n);
        v->samples_before_loop = v->loop_start_position_h - v->current_position_h;
        if (n <= v->samples_before_loop) { copy_from_emu(dst, addr, n); v->current_position_h += n; }
        else {
            copy_from_emu(dst, addr, v->samples_before_loop);
            S32(v, base_address, G32(v, loop_address));
            v->current_position_h = n - v->samples_before_loop;
            copy_from_emu(dst + v->samples_before_loop, G32(v, loop_address), v->current_position_h);
        }
    }
}

static void load_input(s16 *buf, VPB *v) {
    s16 raw[4 + 0x500 + 0x10 + 16];
    for (int i = 0; i < 4; i++) raw[i] = v->resample_buffer[i];
    if (v->use_constant_sample) { for (int i = 0; i < 0x50; i++) buf[i] = v->constant_sample; return; }
    switch (v->samples_source_type) {
    case SRC_SQUARE_WAVE: case SRC_SQUARE_WAVE_25PCT: {
        u32 shift = v->samples_source_type == SRC_SQUARE_WAVE ? 1 : 2, mask = (1u << shift) - 1;
        u32 ratio = (u32)v->resampling_ratio << (shift - 1), pos = (u32)v->current_pos_frac << shift;
        for (int i = 0; i < 0x50; i++) { buf[i] = (s16)(((pos >> 16) & mask) ? 0xC000 : 0x4000); pos += ratio; }
        v->current_pos_frac = (pos >> shift) & 0xFFFF;
        break;
    }
    case SRC_SAW_WAVE: {
        u32 pos = v->current_pos_frac;
        for (int i = 0; i < 0x50; i++) { buf[i] = (s16)(pos & 0xFFFF); pos += v->resampling_ratio >> 1; }
        v->current_pos_frac = pos & 0xFFFF;
        break;
    }
    case SRC_CONST_PATTERN_0: case SRC_CONST_PATTERN_0_VARIABLE_STEP: case SRC_CONST_PATTERN_1:
    case SRC_CONST_PATTERN_2: case SRC_CONST_PATTERN_3: {
        int idx = v->samples_source_type == SRC_CONST_PATTERN_1 ? 1 : v->samples_source_type == SRC_CONST_PATTERN_2 ? 2 :
                  v->samples_source_type == SRC_CONST_PATTERN_3 ? 3 : 0;
        int var = v->samples_source_type == SRC_CONST_PATTERN_0_VARIABLE_STEP;
        s16 *pat = const_patterns + idx * 0x40;
        u32 pos = (u32)v->current_pos_frac << 6, step = (u32)v->resampling_ratio << 5;
        for (int i = 0; i < 0x50; i++) {
            buf[i] = pat[pos >> 16];
            pos = (pos + step) % (0x40u << 16);
            if (var) pos = ((pos << 10) + b_br[i] * v->resampling_ratio) >> 10;
        }
        v->current_pos_frac = (u16)(pos >> 6);
        break;
    }
    case SRC_PCM8_FROM_ARAM: download_pcm(raw + 4, v, needed_raw(v), 1); resample(v, raw, buf); break;
    case SRC_AFC_HQ_FROM_ARAM: case SRC_AFC_LQ_FROM_ARAM: download_afc(raw + 4, v, needed_raw(v)); resample(v, raw, buf); break;
    case SRC_PCM16_FROM_ARAM: download_pcm(raw + 4, v, needed_raw(v), 2); resample(v, raw, buf); break;
    case SRC_PCM16_FROM_MRAM: download_mram(raw + 4, v, needed_raw(v)); resample(v, raw, buf); break;
    default: {
        static int warned;
        if (!warned++) fprintf(stderr, "[zelda] unknown sample source %04x (voice silent)\n", v->samples_source_type);
        memset(buf, 0, sizeof(MixBuf));
        return;
    }
    }
}

static void low_pass(s16 *b, VPB *v) {
    s32 yn1 = v->reset_vpb ? 0 : v->low_pass_yn1, xn1 = v->reset_vpb ? 0 : v->low_pass_xn1, c = v->low_pass_coeff;
    for (int i = 0; i < 0x50; i++) {
        s32 xn0 = b[i];
        s64 t = (s64)(xn0 - xn1) * c; t >>= 7; t += yn1;
        s16 yn0 = (s16)clamp16(t);
        b[i] = yn0; yn1 = yn0; xn1 = xn0;
    }
    v->low_pass_yn1 = (s16)yn1; v->low_pass_xn1 = (s16)xn1;
}
static void biquad(s16 *b, VPB *v) {
    s32 xn1 = v->biquad_xn1, xn2 = v->biquad_xn2, yn1 = v->biquad_yn1, yn2 = v->biquad_yn2;
    for (int i = 0; i < 0x50; i++) {
        s32 xn0 = b[i];
        s64 t = (s64)v->biquad_bn1 * xn1 + (s64)v->biquad_bn2 * xn2 + (s64)v->biquad_an1 * yn1 + (s64)v->biquad_an2 * yn2;
        s16 yn0 = (s16)clamp16(t >> 15);
        b[i] = yn0; xn2 = xn1; xn1 = xn0; yn2 = yn1; yn1 = yn0;
    }
    v->biquad_xn1 = (s16)xn1; v->biquad_xn2 = (s16)xn2; v->biquad_yn1 = (s16)yn1; v->biquad_yn2 = (s16)yn2;
}

static void zprobe_note(u16 id, const VPB *v);
void zelda_add_voice(u16 id) {
    VPB v;
    fetch_vpb(id, &v);
    if (!v.enabled || v.done) return;
    g_zelda_voices++;
    if (zprobe) zprobe_note(id, &v);
    MixBuf in;
    load_input(in, &v);
    if (v.low_pass_coeff) low_pass(in, &v);
    if ((v.filter_bits >> 5) & 1 && (v.biquad_an2 || v.biquad_an1 || v.biquad_bn2 || v.biquad_bn1 != 0x7FFF)) biquad(in, &v);
    if (v.use_dolby_volume) {
        if (v.end_requested) { v.dolby_volume_target = v.dolby_volume_current / 2; if (!v.dolby_volume_target) v.done = 1; }
        u8 x = (v.dolby_voice_position >> 8) & 0x7F, y = v.dolby_voice_position & 0x7F;
        s16 right = sine_table[x], back = sine_table[y], left = sine_table[x ^ 0x7F], front = sine_table[y ^ 0x7F];
        int sh = (g_flags & MAKE_DOLBY_LOUDER) ? 15 : 16;
        s16 q[4] = {(s16)((left * front) >> sh), (s16)((left * back) >> sh), (s16)((right * front) >> sh), (s16)((right * back) >> sh)};
        s16 delta = (s16)(v.dolby_volume_target - v.dolby_volume_current), qd[4], rv[4], rd[4];
        for (int i = 0; i < 4; i++) qd[i] = (s16)(((u16)q[i] * delta) >> sh);
        for (int i = 0; i < 4; i++) q[i] = (s16)((q[i] * v.dolby_volume_current) >> sh);
        for (int i = 0; i < 4; i++) { rv[i] = (s16)((q[i] * v.dolby_reverb_factor) >> sh); rd[i] = (s16)((qd[i] * v.dolby_reverb_factor) >> sh); }
        s16 *bufs[8] = {b_fl, b_bl, b_fr, b_br, b_flr, b_blr, b_frr, b_brr};
        s16 vols[8] = {q[0], q[1], q[2], q[3], rv[0], rv[1], rv[2], rv[3]}, dl[8] = {qd[0], qd[1], qd[2], qd[3], rd[0], rd[1], rd[2], rd[3]};
        int dq = zd_on ? smix_delta_q12(zelda_voice_class(id, &v)) : 0, uq = zd_on ? smix_up_q12(zelda_voice_class(id, &v)) : 0;
        if (dq) { add_ramp_d(zd_l, in, vols[0] << 16, (dl[0] << 16) / 0x50, dq); add_ramp_d(zd_r, in, vols[2] << 16, (dl[2] << 16) / 0x50, dq); }
        if (uq) { add_ramp_d(zu_l, in, vols[0] << 16, (dl[0] << 16) / 0x50, uq); add_ramp_d(zu_r, in, vols[2] << 16, (dl[2] << 16) / 0x50, uq); }
        for (int i = 0; i < 8; i++) add_ramp(bufs[i], in, vols[i] << 16, (dl[i] << 16) / 0x50);
        v.dolby_volume_current = v.dolby_volume_target;
    } else {
        int nch = (g_flags & FOUR_MIXING_DESTS) ? 4 : 6;
        if (v.end_requested) {
            int mute = 1;
            for (int i = 0; i < nch; i++) { v.channels[i].target_volume = v.channels[i].current_volume / 2; mute &= !v.channels[i].target_volume; }
            if (mute) v.done = 1;
        }
        for (int i = 0; i < nch; i++) {
            if (!v.channels[i].id) continue;
            s16 d = (g_flags & VOLUME_EXPLICIT_STEP) ? v.channels[i].target_volume
                                                       : (s16)(v.channels[i].target_volume - v.channels[i].current_volume);
            s32 step = (d << 16) / 0x50;
            if (!v.channels[i].current_volume && !step) continue;
            s16 *db = buffer_for_id(v.channels[i].id);
            if (!db) continue;
            if (zd_on && (db == b_fl || db == b_fr)) {
                int dq = smix_delta_q12(zelda_voice_class(id, &v)), uq = smix_up_q12(zelda_voice_class(id, &v));
                if (dq) add_ramp_d(db == b_fl ? zd_l : zd_r, in, v.channels[i].current_volume << 16, step, dq);
                if (uq) add_ramp_d(db == b_fl ? zu_l : zu_r, in, v.channels[i].current_volume << 16, step, uq);
            }
            s32 nv = add_ramp(db, in, v.channels[i].current_volume << 16, step);
            v.channels[i].current_volume = (s16)(nv >> 16);
        }
    }
    if (!v.use_constant_sample) v.reset_vpb = 0;
    store_vpb(id, &v);
}



int sndfrom_class(u32 addr) __attribute__((weak));
static int zelda_voice_class(u16 id, const void *vpb) {
    const VPB *v = vpb; (void)id;
    int c = sndfrom_class ? sndfrom_class(G32(v, base_address)) : -1;
    return c < 0 ? 2 : c;
}



static struct ZProbe { u32 base; u16 src, loop, dolby, cls; u32 frames, dest_mask; } zp[512];
static void zprobe_dump(void) {
    static int done; if (done++) return;
    u32 tot[3] = {0, 0, 0}; int n = 0;
    for (int i = 0; i < 512; i++) if (zp[i].frames) { n++; tot[zp[i].cls] += zp[i].frames; }
    fprintf(stderr, "[voiceprobe] Zelda ucode %d sounds; frames by slider: music %u, voices %u, effects %u\n", n, tot[0], tot[1], tot[2]);
    for (int k = 0; k < 40; k++) {
        int b = -1;
        for (int i = 0; i < 512; i++) if (zp[i].frames && (b < 0 || zp[i].frames > zp[b].frames)) b = i;
        if (b < 0) break;
        struct ZProbe *z = &zp[b];
        fprintf(stderr, "[voiceprobe] base=%08x src=%04x loop=%u dolby=%u frames=%u dests=%08x -> %s\n", z->base, z->src, z->loop,
                z->dolby, z->frames, z->dest_mask, z->cls == 0 ? "music" : z->cls == 1 ? "voices" : "effects");
        z->frames = 0;
    }
}
void zelda_probe_dump(void) { if (zprobe > 0) zprobe_dump(); }
static void zprobe_note(u16 id, const VPB *v) {
    if (zprobe < 0) { zprobe = getenv("VOICE_PROBE") != NULL; if (zprobe) atexit(zprobe_dump); }
    if (!zprobe) return;
    u32 base = ((u32)v->base_address_h << 16 | v->base_address_l) ^ ((u32)v->samples_source_type << 24);
    u32 h = (base * 2654435761u) >> 23;
    for (int k = 0; k < 512; k++, h = (h + 1) & 511) {
        struct ZProbe *z = &zp[h];
        if (z->frames && z->base != base) continue;
        if (!z->frames) { z->base = base; z->src = v->samples_source_type; z->loop = v->is_looping; z->dolby = v->use_dolby_volume; }
        z->frames++; z->cls = (u16)zelda_voice_class(id, v);
        for (int i = 0; i < 6; i++) {
            u16 c = v->channels[i].id;
            int bit = c == 0x0D00 ? 0 : c == 0x0D60 ? 1 : c == 0x0F40 ? 2 : c == 0x0CA0 ? 3 : c == 0x0E80 ? 4 : c == 0x0EE0 ? 5 :
                      c == 0x0C00 ? 6 : c == 0x0C50 ? 7 : c ? 8 : -1;
            if (bit >= 0 && v->channels[i].current_volume) z->dest_mask |= 1u << bit;
        }
        return;
    }
}

void zelda_finalize_frame(u32 lbuf, u32 rbuf, u16 volume) {
    vol_inplace(b_fl, volume, 4); vol_inplace(b_fr, volume, 4);
    copy_to_emu(lbuf, b_fl, 0x50); copy_to_emu(rbuf, b_fr, 0x50);
    if (zd_on) {
        for (int i = 0; i < 0x50; i++) { zd_l[i] = (s32)(((s64)zd_l[i] * volume) >> 12); zd_r[i] = (s32)(((s64)zd_r[i] * volume) >> 12);
                                         zu_l[i] = (s32)(((s64)zu_l[i] * volume) >> 12); zu_r[i] = (s32)(((s64)zu_r[i] * volume) >> 12); }
        smix_frame(b_fl, b_fr, zd_l, zd_r, zu_l, zu_r, NULL, 0x50);
    }
    apply_reverb(1);
    r_prepared = 0;
}


void zelda_state_save(StBuf *b) {
    SB_VAR(b, g_flags);
    SB_VAR(b, g_state);
    SB_VAR(b, expected_cmd_mails);
    SB_VAR(b, cmd_buf);
    SB_VAR(b, rd_off);
    SB_VAR(b, wr_off);
    SB_VAR(b, pending_cmds);
    SB_VAR(b, cmd_can_execute);
    SB_VAR(b, req_frames);
    SB_VAR(b, cur_frame);
    SB_VAR(b, cur_voice);
    SB_VAR(b, voices_per_frame);
    SB_VAR(b, sync_max_voice);
    SB_VAR(b, skip_flags);
    SB_VAR(b, sync_second_half);
    SB_VAR(b, out_l);
    SB_VAR(b, out_r);
    SB_VAR(b, out_vol);
    SB_VAR(b, resume_pending);
    SB_VAR(b, upload_steps);
    SB_VAR(b, upload);
    SB_VAR(b, b_fl);
    SB_VAR(b, b_fr);
    SB_VAR(b, b_bl);
    SB_VAR(b, b_br);
    SB_VAR(b, b_flr);
    SB_VAR(b, b_frr);
    SB_VAR(b, b_blr);
    SB_VAR(b, b_brr);
    SB_VAR(b, b_u0r);
    SB_VAR(b, b_u1r);
    SB_VAR(b, b_u0);
    SB_VAR(b, b_u1);
    SB_VAR(b, b_u2);
    SB_VAR(b, r_prepared);
    SB_VAR(b, r_vpb_base);
    SB_VAR(b, r_reverb_base);
    SB_VAR(b, r_aram_base);
    SB_VAR(b, sine_table);
    SB_VAR(b, const_patterns);
    SB_VAR(b, resampling_coeffs);
    SB_VAR(b, afc_coeffs);
    SB_VAR(b, reverb_frames);
    SB_VAR(b, last8);
    SB_VAR(b, r_light);
}
void zelda_state_load(StRead *r) {
    SR_VAR(r, g_flags);
    SR_VAR(r, g_state);
    SR_VAR(r, expected_cmd_mails);
    SR_VAR(r, cmd_buf);
    SR_VAR(r, rd_off);
    SR_VAR(r, wr_off);
    SR_VAR(r, pending_cmds);
    SR_VAR(r, cmd_can_execute);
    SR_VAR(r, req_frames);
    SR_VAR(r, cur_frame);
    SR_VAR(r, cur_voice);
    SR_VAR(r, voices_per_frame);
    SR_VAR(r, sync_max_voice);
    SR_VAR(r, skip_flags);
    SR_VAR(r, sync_second_half);
    SR_VAR(r, out_l);
    SR_VAR(r, out_r);
    SR_VAR(r, out_vol);
    SR_VAR(r, resume_pending);
    SR_VAR(r, upload_steps);
    SR_VAR(r, upload);
    SR_VAR(r, b_fl);
    SR_VAR(r, b_fr);
    SR_VAR(r, b_bl);
    SR_VAR(r, b_br);
    SR_VAR(r, b_flr);
    SR_VAR(r, b_frr);
    SR_VAR(r, b_blr);
    SR_VAR(r, b_brr);
    SR_VAR(r, b_u0r);
    SR_VAR(r, b_u1r);
    SR_VAR(r, b_u0);
    SR_VAR(r, b_u1);
    SR_VAR(r, b_u2);
    SR_VAR(r, r_prepared);
    SR_VAR(r, r_vpb_base);
    SR_VAR(r, r_reverb_base);
    SR_VAR(r, r_aram_base);
    SR_VAR(r, sine_table);
    SR_VAR(r, const_patterns);
    SR_VAR(r, resampling_coeffs);
    SR_VAR(r, afc_coeffs);
    SR_VAR(r, reverb_frames);
    SR_VAR(r, last8);
    SR_VAR(r, r_light);
}
