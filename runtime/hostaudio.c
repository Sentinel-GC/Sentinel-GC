





















#include <math.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "sobj.h"
typedef int16_t s16;

extern unsigned long long g_audio_underruns; extern int g_audio_cushion_ms;
int audio_repeat_skip(const s16 *lr, int frames, int can_spare);
unsigned long long g_hostaudio_faded, g_hostaudio_gap_frames;


#define RING (1 << 15)
#define FADE 64
static s16 ring[RING * 2];






#define NXC 12


static s16 ring_x[RING * SX_ALL]; static int x_used;
const s16 *g_hostaudio_x;
static inline s16 sat16(int v) { return (s16)(v > 32767 ? 32767 : v < -32768 ? -32768 : v); }


void hostaudio_fold_stereo(const s16 *x, int *l, int *r) {
    *l = x[0] + (x[2] * 23170 >> 15) + x[4] + x[6] + ((x[8] + x[10]) * 23170 >> 15);
    *r = x[1] + (x[2] * 23170 >> 15) + x[5] + x[7] + ((x[9] + x[11]) * 23170 >> 15);
}
static atomic_uint wpos, rpos;
static atomic_int playing;
static int fade_in_left, fade_on = -1, volume = -1, rate_now, xf_left;
int hostaudio_volume(int set) {
    if (volume < 0) { const char *v = getenv("VOLUME"); volume = v ? atoi(v) : 100; }
    if (set >= 0) volume = set > 100 ? 100 : set;
    return volume;
}
static double drc_max = -1, drc_frac;







static int smooth_on = -1; static double sm_level = -1, sm_rr = 1.0;
unsigned long long g_hostaudio_exact_frames;
void hostaudio_set_smooth(int on) { smooth_on = on; sm_level = -1; sm_rr = 1.0; }
double hostaudio_test_rate;
static double last_rr = 1.0; double hostaudio_last_rate(void) { return last_rr; }
unsigned long long g_hostaudio_slow_frames;
int hostaudio_rate(void) { return rate_now ? rate_now : 32000; }

static unsigned level(void) { return atomic_load(&wpos) - atomic_load(&rpos); }
static unsigned ms_frames(int ms) { return (unsigned)rate_now * (unsigned)ms / 1000u; }


int hostaudio_queued_ms(void) { int r = hostaudio_rate(); return r ? (int)(level() * 1000ull / (unsigned)r) : 0; }

void hostaudio_set_fade(int on) { fade_on = on; }
static void bridge_reset(void);
void hostaudio_set_drc(double pct) { drc_max = pct / 100.0; }
void hostaudio_reset(int rate) {
    atomic_store(&wpos, 0); atomic_store(&rpos, 0); atomic_store(&playing, 0); fade_in_left = 0; rate_now = rate; drc_frac = 0;
    sm_level = -1; sm_rr = 1.0; bridge_reset();
}


unsigned long long g_hostaudio_made_frames;
int hostaudio_push(const s16 *lr, int frames, int rate) {
    g_hostaudio_made_frames += (unsigned long long)(frames > 0 ? frames : 0);
    if (fade_on < 0) { const char *f = getenv("HOSTAUDIO_FADE"); fade_on = !(f && *f == '0'); }
    if (volume < 0) { const char *v = getenv("VOLUME"); volume = v ? atoi(v) : 100; }
    if (drc_max < 0) { const char *d = getenv("HOSTAUDIO_DRC"); drc_max = (d ? atof(d) : 1.5) / 100.0; }
    if (rate != rate_now) hostaudio_reset(rate);
    unsigned q = level(), cush = ms_frames(g_audio_cushion_ms);
    if (q > cush * 5 / 2 || q + (unsigned)frames > RING) return 1;
    if (audio_repeat_skip(lr, frames, atomic_load(&playing) && q >= cush)) return 1;
    unsigned w = atomic_load(&wpos);





    int vol = volume;
    {   int rr_jump_ff(void) __attribute__((weak));
        static int was_ff;
        int ff = rr_jump_ff && rr_jump_ff();
        if (ff) vol = 0;
        else if (was_ff && fade_on) fade_in_left = FADE;
        was_ff = ff; }
    for (int i = 0; i < frames; i++) {
        unsigned k = ((w + (unsigned)i) & (RING - 1)) * 2;
        ring[k] = (s16)(lr[2 * i] * vol / 100); ring[k + 1] = (s16)(lr[2 * i + 1] * vol / 100);
    }
    if (g_hostaudio_x) x_used = 1;
    if (x_used)
        for (int i = 0; i < frames; i++) {
            unsigned k = ((w + (unsigned)i) & (RING - 1)) * SX_ALL;
            for (int c = 0; c < SX_ALL; c++)
                ring_x[k + c] = !g_hostaudio_x ? 0 : c < SX_BED + SOBJ_N ? (s16)(g_hostaudio_x[SX_ALL * i + c] * vol / 100) : g_hostaudio_x[SX_ALL * i + c];
        }
    atomic_store(&wpos, w + (unsigned)frames);
    return 0;
}

static void hostaudio_pull_inner(s16 *out, s16 *up, int frames);
static void pc_ring_add(const s16 *out, int frames);
static void pc_ring_underrun(unsigned frames);
static unsigned pull_off;
static void pc_ring_underrun_at(unsigned off, unsigned frames) { pull_off = off; pc_ring_underrun(frames); pull_off = 0; }

void hostaudio_pull(s16 *out, int frames) {
    if (!x_used) { hostaudio_pull_inner(out, NULL, frames); pc_ring_add(out, frames); return; }
    static s16 xb[SX_ALL * 1024];
    for (int done = 0; done < frames;) {
        int n = frames - done > 1024 ? 1024 : frames - done;
        hostaudio_pull_inner(out + 2 * done, xb, n);
        for (int i = 0; i < n; i++) {
            int l, r; hostaudio_fold_stereo(xb + SX_ALL * i, &l, &r);
            for (int k = 0; k < SOBJ_N; k++) {
                int v = xb[SX_ALL * i + SX_BED + k], ps = xb[SX_ALL * i + SX_BED + SOBJ_N + k]; if (!v || ps < 500) continue;
                sobj_pan(ps, v, &l, &r);
            }
            out[2 * (done + i)] = sat16(out[2 * (done + i)] + l); out[2 * (done + i) + 1] = sat16(out[2 * (done + i) + 1] + r);
        }
        done += n;
    }
    pc_ring_add(out, frames);
}

void hostaudio_pullxo(s16 *out, s16 *x, int frames) {
    if (!x_used) memset(x, 0, (size_t)frames * SX_ALL * 2);
    hostaudio_pull_inner(out, x_used ? x : NULL, frames); pc_ring_add(out, frames);
}
void hostaudio_pullx(s16 *out, s16 *x, int frames) {
    static s16 xa[SX_ALL * 1024];
    for (int done = 0; done < frames;) {
        int n = frames - done > 1024 ? 1024 : frames - done;
        hostaudio_pullxo(out + 2 * done, xa, n);
        for (int i = 0; i < n; i++) memcpy(x + NXC * (done + i), xa + SX_ALL * i, NXC * 2);
        done += n;
    }
}





static atomic_int hold;
void hostaudio_hold(int on) { atomic_store(&hold, on); }
void menusnd_mix(s16 *out, int frames, int rate, int master) __attribute__((weak));
void musicplay_pull(s16 *out, int frames, int rate, int master) __attribute__((weak));
static void hostaudio_pull_game(s16 *out, s16 *up, int frames);
static void hostaudio_pull_inner(s16 *out, s16 *up, int frames) {
    if (atomic_load(&hold)) { memset(out, 0, (size_t)frames * 4); if (up) memset(up, 0, (size_t)frames * SX_ALL * 2); }
    else hostaudio_pull_game(out, up, frames);
    if (volume < 0) hostaudio_volume(-1);
    if (musicplay_pull) musicplay_pull(out, frames, rate_now ? rate_now : 32000, volume);
    if (menusnd_mix) menusnd_mix(out, frames, rate_now ? rate_now : 32000, volume);
}








#define HIST 2048
static s16 hist[HIST * 2]; static unsigned hist_w;
static int stretch_ms = -1, cc_on, cc_p, cc_t, cc_len; static s16 cc_buf[HIST * 2];
unsigned long long g_hostaudio_stretch_frames;


static int stretch_env(void) { const char *e = getenv("HOSTAUDIO_STRETCH"); return e ? atoi(e) : 0; }
void hostaudio_set_stretch(int ms) { stretch_ms = ms; cc_on = 0; }
int hostaudio_get_stretch(void) { if (stretch_ms < 0) stretch_ms = stretch_env(); return stretch_ms; }
static void bridge_reset(void) { cc_on = 0; hist_w = 0; xf_left = 0; }
static void hist_add(const s16 *o, int n) {
    for (int i = 0; i < n; i++) { unsigned k = ((hist_w + (unsigned)i) & (HIST - 1)) * 2; hist[k] = o[2 * i]; hist[k + 1] = o[2 * i + 1]; }
    hist_w += (unsigned)n;
}
static int bridge_start(void) {
    if (stretch_ms < 0) stretch_ms = stretch_env();
    if (stretch_ms <= 0 || !fade_on || !rate_now) return 0;
    int pmin = (int)ms_frames(5), pmax = (int)ms_frames(20), win = (int)ms_frames(8);
    if (pmin < 16) pmin = 16; if (2 * pmax + win > HIST) pmax = (HIST - win) / 2;
    int need = 2 * pmax + win; if (hist_w < (unsigned)need) return 0;
    cc_len = need;
    for (int i = 0; i < need; i++) { unsigned k = ((hist_w - (unsigned)need + (unsigned)i) & (HIST - 1)) * 2; cc_buf[2 * i] = hist[k]; cc_buf[2 * i + 1] = hist[k + 1]; }
    double best = -2; int bp = pmin;
    for (int p = pmin; p <= pmax; p++) {
        double xy = 0, xx = 0, yy = 0;
        for (int i = need - win; i < need; i++) {
            double x = cc_buf[2 * i] + cc_buf[2 * i + 1], y = cc_buf[2 * (i - p)] + cc_buf[2 * (i - p) + 1];
            xy += x * y; xx += x * x; yy += y * y;
        }
        double c = xx > 0 && yy > 0 ? xy / sqrt(xx * yy) : 0;
        if (c > best + 1e-9) { best = c; bp = p; }
    }
    cc_p = bp; cc_t = 0; cc_on = 1;
    return 1;
}


static int bridge_sample(int t, int ch) {
    int p = cc_p, k = t % p, ov = p / 4, base = cc_len - p;
    double v = cc_buf[2 * (base + k) + ch];
    if (k >= p - ov) { double w = (double)(k - (p - ov) + 1) / (ov + 1); v = v * (1 - w) + cc_buf[2 * (base - p + k) + ch] * w; }
    if (t < 16) { double w = (t + 1) / 17.0; v = v * w + cc_buf[2 * (cc_len - 1) + ch] * (1 - w); }
    int full = (int)ms_frames(30), end = (int)ms_frames(stretch_ms);
    if (t >= end) return 0;
    if (t > full && end > full) v = v * (double)(end - t) / (double)(end - full);
    return (int)(v < 0 ? v - 0.5 : v + 0.5);
}

static int bridge_fill(s16 *out, int n) {
    if (!cc_on) return 0;
    int end = (int)ms_frames(stretch_ms), i = 0;
    for (; i < n && cc_t < end; i++, cc_t++) { out[2 * i] = sat16(bridge_sample(cc_t, 0)); out[2 * i + 1] = sat16(bridge_sample(cc_t, 1)); }
    if (cc_t >= end) cc_on = 0;
    g_hostaudio_stretch_frames += (unsigned)i;
    return i;
}
static void hostaudio_pull_game(s16 *out, s16 *up, int frames) {
    unsigned q = level();
    if (up) memset(up, 0, (size_t)frames * SX_ALL * 2);
    if (!atomic_load(&playing)) {
        unsigned need = ms_frames(g_audio_cushion_ms);
        if (fade_on > 0 && g_audio_underruns) need = need / 2 > ms_frames(40) ? need / 2 : ms_frames(40);
        if (q < need || q < (unsigned)frames) {
            int b = bridge_fill(out, frames);
            memset(out + 2 * b, 0, (size_t)(frames - b) * 4);
            if (g_audio_underruns && b < frames) { g_hostaudio_gap_frames += (unsigned)(frames - b); pc_ring_underrun_at((unsigned)b, (unsigned)(frames - b)); }
            return;
        }
        atomic_store(&playing, 1); fade_in_left = fade_on ? FADE : 0;
        xf_left = cc_on ? FADE : 0;
    }




    double rr = 1.0;
    if (smooth_on < 0) { const char *e = getenv("AUDIO_SMOOTH"); smooth_on = e && *e == '1'; }
    if (smooth_on && drc_max > 0) {
        double c = (double)ms_frames(g_audio_cushion_ms);
        double a = (double)frames / (0.25 * (double)rate_now); if (a > 1) a = 1;
        sm_level = sm_level < 0 ? (double)q : sm_level + ((double)q - sm_level) * a;
        double e = c > 0 ? 2.0 * (sm_level - c) / c : 0, target = 1.0;
        if (e < -1) e = -1; if (e > 1) e = 1;

        if (e < -0.3) target = 1.0 - 0.001 + drc_max * (e + 0.3) / 0.7;
        else if (e > 0.3) target = 1.0 + 0.001 + drc_max * (e - 0.3) / 0.7;
        if (target < 1.0 - drc_max) target = 1.0 - drc_max; if (target > 1.0 + drc_max) target = 1.0 + drc_max;
        double step = 0.01 * (double)frames / (double)rate_now;
        if (target > sm_rr + step) sm_rr += step; else if (target < sm_rr - step) sm_rr -= step; else sm_rr = target;
        if (sm_rr == 1.0) drc_frac = 0;
        rr = sm_rr;
    } else if (drc_max > 0) {
        double c = (double)ms_frames(g_audio_cushion_ms), e = c > 0 ? 2.0 * ((double)q - c) / c : 0;
        if (e < -1) e = -1; if (e > 1) e = 1;
        rr = 1.0 + drc_max * e;
    }
    if (hostaudio_test_rate > 0) rr = hostaudio_test_rate;
    last_rr = rr;
    unsigned r = atomic_load(&rpos);
    int have = frames; double pos = drc_frac;
    for (int i = 0; i < frames; i++, pos += rr) {
        unsigned i0 = (unsigned)pos;
        if (i0 + (rr != 1.0 || pos != (double)i0) >= q) { have = i; break; }
        unsigned k = ((r + i0) & (RING - 1)) * 2;
        if (pos == (double)i0) { out[2 * i] = ring[k]; out[2 * i + 1] = ring[k + 1];
                                 if (up) memcpy(up + SX_ALL * i, ring_x + (k / 2) * SX_ALL, SX_ALL * 2); continue; }
        unsigned k1 = ((r + i0 + 1) & (RING - 1)) * 2; double f = pos - i0;
        if (smooth_on && i0 + 2 < q) {
            unsigned km = ((r + i0 - 1) & (RING - 1)) * 2, k2 = ((r + i0 + 2) & (RING - 1)) * 2;
            for (int ch = 0; ch < 2; ch++) {
                double y0 = ring[km + ch], y1 = ring[k + ch], y2 = ring[k1 + ch], y3 = ring[k2 + ch];
                double v = y1 + 0.5 * f * (y2 - y0 + f * (2 * y0 - 5 * y1 + 4 * y2 - y3 + f * (3 * (y1 - y2) + y3 - y0)));
                out[2 * i + ch] = sat16((int)(v < 0 ? v - 0.5 : v + 0.5));
            }
        } else {
        out[2 * i] = (s16)(ring[k] + (ring[k1] - ring[k]) * f); out[2 * i + 1] = (s16)(ring[k + 1] + (ring[k1 + 1] - ring[k + 1]) * f);
        }
        if (up) for (int c = 0; c < SX_ALL; c++) { s16 a = ring_x[(k / 2) * SX_ALL + c], b = ring_x[(k1 / 2) * SX_ALL + c];
                                                   up[SX_ALL * i + c] = c < SX_BED + SOBJ_N ? (s16)(a + (b - a) * f) : (f < 0.5 ? a : b); }
    }
    unsigned used = (unsigned)pos; if (used > q) used = q;
    drc_frac = have < frames ? 0 : pos - used;
    atomic_store(&rpos, r + used);
    if (rr < 0.995) g_hostaudio_slow_frames += (unsigned)have;
    if (rr == 1.0 && drc_frac == 0) g_hostaudio_exact_frames += (unsigned)have;
    for (int i = 0; i < have && fade_in_left > 0; i++, fade_in_left--) {
        int g = FADE - fade_in_left;
        if (xf_left > 0) {
            out[2 * i] = sat16((out[2 * i] * g + bridge_sample(cc_t, 0) * (FADE - g)) / FADE);
            out[2 * i + 1] = sat16((out[2 * i + 1] * g + bridge_sample(cc_t, 1) * (FADE - g)) / FADE);
            cc_t++; if (--xf_left == 0) cc_on = 0;
        } else { out[2 * i] = (s16)(out[2 * i] * g / FADE); out[2 * i + 1] = (s16)(out[2 * i + 1] * g / FADE); }
        if (up) for (int c = 0; c < NXC; c++) up[NXC * i + c] = (s16)(up[NXC * i + c] * g / FADE);
    }
    if (!fade_in_left) { xf_left = 0; cc_on = cc_on && have < frames; }
    hist_add(out, have);
    if (have < frames) {
        if (bridge_start()) {
            g_hostaudio_faded++;
            int b = bridge_fill(out + 2 * have, frames - have);
            memset(out + 2 * (have + b), 0, (size_t)(frames - have - b) * 4); if (up) memset(up + NXC * have, 0, (size_t)(frames - have) * NXC * 2);
            g_hostaudio_gap_frames += (unsigned)(frames - have - b);
            pc_ring_underrun_at((unsigned)(have + b), (unsigned)(frames - have - b));
            g_audio_underruns++;
            if (g_audio_cushion_ms < 140) g_audio_cushion_ms += 20;
            atomic_store(&playing, 0);
            return;
        }
        if (fade_on) {
            int n = have < FADE ? have : FADE;
            for (int i = 0; i < n; i++) {
                int j = have - n + i, g = n - i;
                out[2 * j] = (s16)(out[2 * j] * g / (n + 1)); out[2 * j + 1] = (s16)(out[2 * j + 1] * g / (n + 1));
                if (up) for (int c = 0; c < NXC; c++) up[NXC * j + c] = (s16)(up[NXC * j + c] * g / (n + 1));
            }
            g_hostaudio_faded++;
        }
        memset(out + 2 * have, 0, (size_t)(frames - have) * 4); if (up) memset(up + NXC * have, 0, (size_t)(frames - have) * NXC * 2);
        g_hostaudio_gap_frames += (unsigned)(frames - have);
        pc_ring_underrun_at((unsigned)have, (unsigned)(frames - have));
        g_audio_underruns++;
        if (g_audio_cushion_ms < 140) g_audio_cushion_ms += 20;
        atomic_store(&playing, 0);
    }
}


#define PCR (32000 * 8)
static s16 pc_ring[PCR * 2];
static atomic_uint pc_pos;
static unsigned ur_at[256], ur_len[256]; static atomic_uint ur_n;
static void pc_ring_underrun(unsigned frames) {
    unsigned n = atomic_load(&ur_n);
    unsigned at = atomic_load(&pc_pos) + pull_off;
    if (n && ur_at[(n - 1) & 255] + ur_len[(n - 1) & 255] == at) { ur_len[(n - 1) & 255] += frames; return; }
    ur_at[n & 255] = at; ur_len[n & 255] = frames; atomic_store(&ur_n, n + 1);
}
static void pc_ring_add(const s16 *out, int frames) {
    unsigned p = atomic_load(&pc_pos);
    for (int i = 0; i < frames; i++) { unsigned k = ((p + (unsigned)i) % PCR) * 2; pc_ring[k] = out[2 * i]; pc_ring[k + 1] = out[2 * i + 1]; }
    atomic_store(&pc_pos, p + (unsigned)frames);
}

unsigned g_pcclip_underruns, g_pcclip_gap_ms;
int hostaudio_save_recent(const char *path, double secs) {
    unsigned end = atomic_load(&pc_pos), rate = (unsigned)hostaudio_rate();
    if (!end) return 0;
    unsigned n = (unsigned)(secs * rate); if (n > end) n = end; if (n > PCR) n = PCR;
    g_pcclip_underruns = 0; g_pcclip_gap_ms = 0;
    for (unsigned k = atomic_load(&ur_n), i = k > 256 ? k - 256 : 0; i < k; i++)
        if (ur_at[i & 255] + ur_len[i & 255] > end - n) { g_pcclip_underruns++; g_pcclip_gap_ms += ur_len[i & 255] * 1000u / rate; }
    FILE *f = fopen(path, "wb");
    if (!f) return -1;
    uint32_t data = n * 4, v;
    unsigned char h[44];
    memcpy(h, "RIFF", 4); v = 36 + data; memcpy(h + 4, &v, 4); memcpy(h + 8, "WAVEfmt ", 8);
    v = 16; memcpy(h + 16, &v, 4); h[20] = 1; h[21] = 0; h[22] = 2; h[23] = 0; v = rate; memcpy(h + 24, &v, 4);
    v = rate * 4; memcpy(h + 28, &v, 4); h[32] = 4; h[33] = 0; h[34] = 16; h[35] = 0; memcpy(h + 36, "data", 4); memcpy(h + 40, &data, 4);
    fwrite(h, 1, 44, f);
    for (unsigned i = end - n; i != end; i++) fwrite(&pc_ring[(i % PCR) * 2], 4, 1, f);
    fclose(f);
    return 1;
}


#include <pthread.h>
#include <time.h>
static FILE *sim_up;
static FILE *sim_obj;
static FILE *sim_wav; static unsigned sim_frames; static int sim_rate; static pthread_mutex_t sim_mx = PTHREAD_MUTEX_INITIALIZER;
static void sim_header(void) {
    unsigned char h[44]; uint32_t data = sim_frames * 4, v;
    memcpy(h, "RIFF", 4); v = 36 + data; memcpy(h + 4, &v, 4); memcpy(h + 8, "WAVEfmt ", 8);
    v = 16; memcpy(h + 16, &v, 4); h[20] = 1; h[21] = 0; h[22] = 2; h[23] = 0; v = (uint32_t)sim_rate; memcpy(h + 24, &v, 4);
    v = (uint32_t)sim_rate * 4; memcpy(h + 28, &v, 4); h[32] = 4; h[33] = 0; h[34] = 16; h[35] = 0;
    memcpy(h + 36, "data", 4); memcpy(h + 40, &data, 4);
    fseek(sim_wav, 0, SEEK_SET); fwrite(h, 1, 44, sim_wav); fseek(sim_wav, 0, SEEK_END); fflush(sim_wav);
}
static double sim_now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec * 1e-9; }
static void *sim_thread(void *arg) {
    (void)arg; static s16 buf[512 * 2];
    double t0 = sim_now(), period = 512.0 / sim_rate; unsigned long long n = 0;
    for (;;) {
        double due = t0 + (double)(n + 1) * period, now = sim_now();
        if (due > now) { struct timespec s = {(time_t)(due - now), (long)((due - now - (time_t)(due - now)) * 1e9)}; nanosleep(&s, NULL); }
        static s16 xbuf[512 * NXC], xall[512 * SX_ALL];
        if (sim_obj) {
            hostaudio_pullxo(buf, xall, 512);
            for (int i = 0; i < 512; i++) memcpy(xbuf + NXC * i, xall + SX_ALL * i, NXC * 2);
            if (!sim_up) for (int i = 0; i < 512; i++) { int l, r; hostaudio_fold_stereo(xbuf + NXC * i, &l, &r); buf[2 * i] = sat16(buf[2 * i] + l); buf[2 * i + 1] = sat16(buf[2 * i + 1] + r); }
        } else if (sim_up) { hostaudio_pullx(buf, xbuf, 512);
                      for (int i = 0; i < 512; i++) { int l, r; hostaudio_fold_stereo(xbuf + NXC * i, &l, &r); buf[2 * i] = sat16(buf[2 * i] + l); buf[2 * i + 1] = sat16(buf[2 * i + 1] + r); } }
        else hostaudio_pull(buf, 512);
        n++;
        if (sim_up) { pthread_mutex_lock(&sim_mx); fwrite(xbuf, 2 * NXC, 512, sim_up); pthread_mutex_unlock(&sim_mx); }
        if (sim_obj) { pthread_mutex_lock(&sim_mx); for (int i = 0; i < 512; i++) fwrite(xall + SX_ALL * i + SX_BED, 2, 2 * SOBJ_N, sim_obj); pthread_mutex_unlock(&sim_mx); }
        pthread_mutex_lock(&sim_mx);
        if (sim_wav) { fwrite(buf, 4, 512, sim_wav); sim_frames += 512; if ((n & 31) == 0) sim_header(); }
        pthread_mutex_unlock(&sim_mx);
    }
    return NULL;
}
static void sim_push(const s16 *lr, int frames, int rate) {
    static int started;
    if (!started) {
        started = 1; sim_rate = rate; hostaudio_reset(rate);
        const char *f = getenv("HOSTAUDIO_SIM");
        if (f && *f && strcmp(f, "1")) { sim_wav = fopen(f, "wb"); if (sim_wav) sim_header(); }
        { const char *u = getenv("HOSTAUDIO_SIM_X"); if (u && *u) sim_up = fopen(u, "wb"); }
        { const char *u = getenv("HOSTAUDIO_SIM_OBJ"); if (u && *u) sim_obj = fopen(u, "wb"); }
        pthread_t th; pthread_create(&th, NULL, sim_thread, NULL); pthread_detach(th);
        fprintf(stderr, "[audio] HOSTAUDIO_SIM: simulated sound card, %d Hz, 512-frame pulls%s%s\n", rate,
                sim_wav ? ", writing " : "", sim_wav ? f : "");
    }
    hostaudio_push(lr, frames, rate);
}
void hostaudio_sim_close(void) { pthread_mutex_lock(&sim_mx); if (sim_wav) { sim_header(); fclose(sim_wav); sim_wav = NULL; }
    if (sim_up) { fclose(sim_up); sim_up = NULL; } if (sim_obj) { fclose(sim_obj); sim_obj = NULL; } pthread_mutex_unlock(&sim_mx); }

void (*hostaudio_sim_hook(void))(const s16 *, int, int) {
    const char *f = getenv("HOSTAUDIO_SIM");
    if (!f || !*f) return NULL;
    atexit(hostaudio_sim_close);
    return sim_push;
}
