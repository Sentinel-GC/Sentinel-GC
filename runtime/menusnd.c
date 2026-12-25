
















#include <math.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef int16_t s16;

enum { MS_MOVE_N = 10, MS_YES = 10, MS_NO = 11, MS_N = 12 };
static float *snd[MS_N]; static int snd_len[MS_N], snd_rate;
#define VOICES 6
static struct { int k, pos; float g; } voice[VOICES];
static atomic_int voices_busy;
#define RQ 16
static int rq_k[RQ]; static float rq_g[RQ];
static atomic_uint rq_w, rq_r;
static int on = -1, vol = -1, last_move = -1;
static unsigned long long last_move_ms;
unsigned long long g_menusnd_played;
int g_menusnd_last; float g_menusnd_last_gain;

static const double C3 = 130.81;
static double deg(int i) { static const int pent[5] = {0, 2, 4, 7, 9}; return C3 * pow(2.0, (12 * (i / 5) + pent[i % 5]) / 12.0); }


static void note(float *buf, int len, int s, int rate, double f, double dur, double decay, double gain) {
    static const double amp[4] = {1, .3, .1, .04};
    int n = (int)(dur * rate);
    for (int i = 0; i < n && s + i < len; i++) {
        double t = (double)i / rate, v = 0;
        for (int k = 1; k <= 4; k++) v += amp[k - 1] * sin(2 * 3.14159265358979 * f * k * t * (1 + 0.0004 * k)) * exp(-t * decay * k);
        double att = t / 0.008; if (att > 1) att = 1;
        buf[s + i] += (float)(v * att * gain);
    }
}


static float *run(const double *f, int nf, double step, double tail, double decay, double fall, int rate, int *len) {
    int n = (int)((step * nf + tail) * rate);
    float *b = calloc((size_t)n, sizeof *b); if (!b) { *len = 0; return NULL; }
    double g = 1;
    for (int j = 0; j < nf; j++, g *= fall) note(b, n, (int)(j * step * rate), rate, f[j], tail + step * (nf - j), decay, g);
    int fade = (int)(0.15 * rate); for (int i = 0; i < fade && i < n; i++) b[n - 1 - i] *= (float)i / fade;
    static const double tap[6][2] = {{.029, .5}, {.041, .45}, {.067, .4}, {.089, .35}, {.113, .3}, {.151, .25}};
    float *y = malloc((size_t)n * sizeof *y); if (!y) { free(b); *len = 0; return NULL; }
    memcpy(y, b, (size_t)n * sizeof *y);
    for (int k = 0; k < 6; k++) { int d = (int)(tap[k][0] * rate); for (int i = d; i < n; i++) y[i] += (float)(0.35 * tap[k][1]) * b[i - d]; }
    free(b);
    float pk = 0; for (int i = 0; i < n; i++) if (fabsf(y[i]) > pk) pk = fabsf(y[i]);
    if (pk > 0) for (int i = 0; i < n; i++) y[i] *= 0.45f / pk;
    *len = n; return y;
}
int menusnd_on(void) {
    if (on < 0) { const char *e = getenv("MENU_SOUND"); on = !(e && *e == '0'); }
    if (vol < 0) { const char *e = getenv("MENU_SOUND_VOL"); vol = e ? atoi(e) : 70; if (vol < 0) vol = 0; if (vol > 100) vol = 100; }
    return on && vol > 0;
}
void menusnd_set(int enable, int volume) { if (enable >= 0) on = enable; if (volume >= 0) vol = volume > 100 ? 100 : volume; }
int menusnd_volume(void) { menusnd_on(); return vol; }

void menusnd_prepare(int rate) {
    if (!menusnd_on() || rate <= 0 || (snd_rate == rate && snd[0]) || atomic_load(&voices_busy)) return;
    static const int combo[MS_MOVE_N][4] = {{0,1,2,3},{0,2,4,-1},{1,3,5,-1},{0,1,3,-1},{2,3,4,5},{1,2,4,-1},{0,2,3,5},{3,4,5,-1},{2,4,5,-1},{1,2,3,4}};
    static const double step[MS_MOVE_N] = {.06, .08, .07, .06, .05, .07, .06, .08, .07, .05};
    for (int k = 0; k < MS_N; k++) { free(snd[k]); snd[k] = NULL; snd_len[k] = 0; }
    for (int k = 0; k < MS_MOVE_N; k++) {
        double f[4]; int nf = 0; for (int j = 0; j < 4 && combo[k][j] >= 0; j++) f[nf++] = deg(combo[k][j]);
        snd[k] = run(f, nf, step[k], 1.0, 2.5, 0.9, rate, &snd_len[k]);
    }
    { double f[4] = {261.63, 329.63, 392.0, 523.25}; snd[MS_YES] = run(f, 4, .04, 1.0, 3.0, .85, rate, &snd_len[MS_YES]); }
    { double f[1] = {110.0}; snd[MS_NO] = run(f, 1, .1, 1.2, 3.0, .8, rate, &snd_len[MS_NO]); }
    snd_rate = rate;
}
static unsigned long long now_ms(void) {
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return (unsigned long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

void menusnd_play(int kind) {
    if (!menusnd_on()) return;
    int k; float g = 1;
    if (kind == 1) k = MS_YES; else if (kind == 2) k = MS_NO;
    else {
        do k = rand() % MS_MOVE_N; while (k == last_move);
        last_move = k;
        unsigned long long t = now_ms(); if (last_move_ms && t - last_move_ms < 250) g = 0.55f;
        last_move_ms = t;
    }
    g_menusnd_last = k; g_menusnd_last_gain = g;
    unsigned w = atomic_load(&rq_w);
    if (w - atomic_load(&rq_r) >= RQ) return;
    rq_k[w % RQ] = k; rq_g[w % RQ] = g; atomic_store(&rq_w, w + 1);
}

void menusnd_mix(s16 *out, int frames, int rate, int master) {
    unsigned r = atomic_load(&rq_r), w = atomic_load(&rq_w);
    for (; r != w; r++) {
        int k = rq_k[r % RQ]; if (rate != snd_rate || !snd[k]) continue;
        int v = 0; for (int i = 0; i < VOICES; i++) if (voice[i].k < 0) { v = i; break; }
        voice[v].k = k; voice[v].pos = 0; voice[v].g = rq_g[r % RQ]; g_menusnd_played++;
    }
    atomic_store(&rq_r, r);
    float mg = (float)(vol / 100.0 * (master < 0 ? 1 : master / 100.0));
    int busy = 0;
    for (int i = 0; i < VOICES; i++) {
        if (voice[i].k < 0 || rate != snd_rate || !snd[voice[i].k]) { voice[i].k = -1; continue; }
        const float *s = snd[voice[i].k]; int n = snd_len[voice[i].k], p = voice[i].pos;
        float g = voice[i].g * mg * 32767.0f;
        for (int f = 0; f < frames && p < n; f++, p++) {
            int a = (int)(s[p] * g);
            int l = out[2 * f] + a, rr = out[2 * f + 1] + a;
            out[2 * f] = (s16)(l > 32767 ? 32767 : l < -32768 ? -32768 : l);
            out[2 * f + 1] = (s16)(rr > 32767 ? 32767 : rr < -32768 ? -32768 : rr);
        }
        voice[i].pos = p; if (p >= n) voice[i].k = -1; else busy = 1;
    }
    atomic_store(&voices_busy, busy);
}
__attribute__((constructor)) static void menusnd_init(void) { for (int i = 0; i < VOICES; i++) voice[i].k = -1; }
