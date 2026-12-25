



#include "ppc.h"
#include "wavrate.h"
#include "sobj.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void (*g_platform_audio)(const s16 *lr, int frames, int rate);
int smix_active(void); int smix_get(int cls); int smix_apply2(s16 *lr, s16 *up, int frames);
int smix_up_get(int cls); int smix_up_any(void); int smix_spatial(void); int smix_room(void);
extern const s16 *g_hostaudio_x;
static FILE *wav; static u32 wav_frames; static int wav_rate, dump_checked;
u64 g_audio_frames;
double g_audio_side, g_audio_mid;
u64 g_audio_audible, g_audio_stereo;

static void wav_header(void) {
    u8 h[44]; u32 data = wav_frames * 4;
    memcpy(h, "RIFF", 4); *(u32 *)(h + 4) = 36 + data; memcpy(h + 8, "WAVEfmt ", 8);
    *(u32 *)(h + 16) = 16; *(u16 *)(h + 20) = 1; *(u16 *)(h + 22) = 2; *(u32 *)(h + 24) = (u32)wav_rate;
    *(u32 *)(h + 28) = (u32)wav_rate * 4; *(u16 *)(h + 32) = 4; *(u16 *)(h + 34) = 16;
    memcpy(h + 36, "data", 4); *(u32 *)(h + 40) = data;
    fseek(wav, 0, SEEK_SET); fwrite(h, 1, 44, wav); fseek(wav, 0, SEEK_END);
}






unsigned long long g_audio_dups_dropped;
static u32 g_audio_raw_hash; static int g_audio_raw_any, g_audio_raw_valid;
int audio_repeat_skip(const s16 *lr, int frames, int can_spare) {
    static u32 last_h; static int last_dup, nodrop = -1; static int last_n;
    if (nodrop < 0) nodrop = getenv("NODUPDROP") != NULL;
    u32 h = 2166136261u; int lo = 32767, hi = -32768;
    int any;
    if (g_audio_raw_valid) { h = g_audio_raw_hash; any = g_audio_raw_any; g_audio_raw_valid = 0; }
    else {
        for (int i = 0; i < 2 * frames; i++) { h = (h ^ (u16)lr[i]) * 16777619u; if (lr[i] < lo) lo = lr[i]; if (lr[i] > hi) hi = lr[i]; }
        any = hi - lo > 64;
    }
    int dup = any && h == last_h && frames == last_n;
    int drop = dup && !last_dup && !nodrop && can_spare;
    last_h = h; last_n = frames; last_dup = dup;
    if (drop) g_audio_dups_dropped++;
    return drop;
}
void audio_close(void) { if (wav) { wav_header(); fclose(wav); wav = NULL; } }

void audio_push(u32 addr, u32 bytes, int rate) {
    if (!dump_checked) {
        dump_checked = 1;
        const char *f = getenv("AUDIO_DUMP");
        if (f && (wav = fopen(f, "wb"))) { extern unsigned g_vi_fields; wav_rate = rate; wav_header(); atexit(audio_close);
            fprintf(stderr, "[audio] AUDIO_DUMP starts at VI field %u\n", g_vi_fields); }
    }
    int n = (int)(bytes / 4);
    if (n <= 0 || n > 8192) return;
    static s16 buf[2 * 8192], pre[2 * 8192], host[2 * 8192], xs[SX_ALL * 8192];
    int sm = smix_active();
    for (int i = 0; i < n; i++) {
        u32 a = 0x80000000u | ((addr + 4 * i) & 0x01FFFFFFu);
        buf[2 * i + 1] = (s16)rd16(a);
        buf[2 * i] = (s16)rd16(a + 2);
    }
    g_audio_frames += (u64)n;
    {
        u32 h = 2166136261u; int lo = 32767, hi = -32768;
        for (int i = 0; i < 2 * n; i++) { h = (h ^ (u16)buf[i]) * 16777619u; if (buf[i] < lo) lo = buf[i]; if (buf[i] > hi) hi = buf[i]; }
        g_audio_raw_hash = h; g_audio_raw_any = hi - lo > 64; g_audio_raw_valid = 1;


        { extern u64 g_audio_audible, g_audio_stereo;
          if (hi - lo > 64) { g_audio_audible += (u64)n; for (int i = 0; i < n; i++) if (buf[2 * i] != buf[2 * i + 1]) { g_audio_stereo += (u64)n; break; }


            extern double g_audio_side, g_audio_mid;
            for (int i = 0; i < n; i++) { double l = buf[2 * i], r = buf[2 * i + 1]; g_audio_side += (l - r) * (l - r); g_audio_mid += (l + r) * (l + r); } } }
        u32 *hw_regs(void); void dtk_mix(s16 *lr, int frames, int out_rate, u32 aicr, u32 aivr);
        if (sm) memcpy(pre, buf, (size_t)n * 4);
        dtk_mix(buf, n, rate, hw_regs()[0x6C00 >> 2], hw_regs()[0x6C04 >> 2]);
    }
    { void clip_audio(const s16 *, int, int) __attribute__((weak));
      if (clip_audio) clip_audio(buf, n, rate); }
    if (wav) {

        static WavRate wr; static s16 wout[2 * 8192 * 2];
        int wn = wavrate_put(&wr, buf, n, rate, wav_rate, wout, 8192 * 2);
        fwrite(wout, 4, (size_t)wn, wav); wav_frames += (u32)wn;
        if ((wav_frames & 0x3FFF) < (u32)wn) { wav_header(); fflush(wav); }
    }
    { static int sim_checked; if (!sim_checked) { sim_checked = 1;
        void (*(hostaudio_sim_hook)(void))(const s16 *, int, int);
        { void (*h)(const s16 *, int, int) = hostaudio_sim_hook(); if (h) g_platform_audio = h; } } }
    if (!g_platform_audio) return;
    if (sm) {
        memcpy(host, pre, (size_t)n * 4);
        int anyup = smix_up_any(), anyx = anyup || smix_spatial() || smix_room();
        if (anyx) memset(xs, 0, (size_t)n * SX_ALL * 2);
        smix_apply2(host, anyx ? xs : NULL, n);
        int mq = smix_get(0), mu = smix_up_get(0);
        for (int i = 0; i < 2 * n; i++) {
            int dtk = buf[i] - pre[i];
            int v = host[i] + (dtk * mq * (100 - mu)) / 10000;
            host[i] = (s16)(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
            if (anyup && mu) {
                int w = (((dtk * mq * mu) / 10000) * 23170 + 16384) >> 15, f = i >> 1, c = 8 + (i & 1);
                for (int k = c; k <= c + 2; k += 2) { int v2 = xs[SX_ALL * f + k] + w; xs[SX_ALL * f + k] = (s16)(v2 > 32767 ? 32767 : v2 < -32768 ? -32768 : v2); }
            }
        }
        {


            static FILE *mf; static int mchk, mrate; static u32 mframes; static WavRate mwr; static s16 mout[2 * 8192 * 2];
            extern u32 g_music_dump_frames; extern int g_music_dump_rate;
            if (!mchk) { mchk = 1; extern unsigned g_vi_fields; const char *f = getenv("MUSIC_DUMP");
                if (f && (mf = fopen(f, "wb"))) { mrate = rate; static const unsigned char z[44] = {0}; fwrite(z, 1, 44, mf);
                    fprintf(stderr, "[audio] MUSIC_DUMP (the music alone, %d / %d / %d %%) starts at VI field %u\n", smix_get(0), smix_get(1), smix_get(2), g_vi_fields); } }
            if (mf) {
                int wn = wavrate_put(&mwr, host, n, rate, mrate, mout, 8192 * 2);
                fwrite(mout, 4, (size_t)wn, mf); mframes += (u32)wn; g_music_dump_frames = mframes; g_music_dump_rate = mrate;
                if ((mframes & 0x3FFF) < (u32)wn) {
                    unsigned char h[44]; u32 db = mframes * 4;
                    memcpy(h, "RIFF", 4); u32 v = 36 + db; memcpy(h + 4, &v, 4); memcpy(h + 8, "WAVEfmt ", 8); v = 16; memcpy(h + 16, &v, 4);
                    u16 w = 1; memcpy(h + 20, &w, 2); w = 2; memcpy(h + 22, &w, 2); v = (u32)mrate; memcpy(h + 24, &v, 4); v = (u32)mrate * 4; memcpy(h + 28, &v, 4);
                    w = 4; memcpy(h + 32, &w, 2); w = 16; memcpy(h + 34, &w, 2); memcpy(h + 36, "data", 4); memcpy(h + 40, &db, 4);
                    long here = ftell(mf); fseek(mf, 0, SEEK_SET); fwrite(h, 1, 44, mf); fseek(mf, here, SEEK_SET); fflush(mf);
                }
            }
        }
        { void musicplay_measure(const s16 *, const s16 *, int, int) __attribute__((weak));
          if (musicplay_measure) musicplay_measure(buf, host, n, rate); }
        g_hostaudio_x = anyx ? xs : NULL;
        g_platform_audio(host, n, rate);
        g_hostaudio_x = NULL;
        return;
    }
    g_platform_audio(buf, n, rate);
}
