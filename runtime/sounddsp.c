


















#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef int16_t s16;

enum { C_FL, C_FR, C_FC, C_LFE, C_BL, C_BR, C_SL, C_SR, C_TFL, C_TFR, C_TBL, C_TBR, C_N };
static const char *lvl_key[C_N] = {"LVL_FL", "LVL_FR", "LVL_FC", "LVL_LFE", "LVL_BL", "LVL_BR", "LVL_SL", "LVL_SR",
                                   "LVL_TFL", "LVL_TFR", "LVL_TBL", "LVL_TBR"};
static struct {
    int ready, rate;
    double lvl[C_N], rears, heights, bass, treble; int night;
    double fade, bal;
    double gain[C_N], gain2[2];
    double b[2][5], z[2][2][2];
    int tone_on, gain_on;
    double env, ngain;
    int loud, dialog, phones;
    double lms, lgain;
    double db[5], dz[2];
} P;

static double envd(const char *k, double lo, double hi) {
    const char *e = getenv(k); if (!e || !*e || !strcmp(e, "default")) return 0;
    double v = atof(e); return v < lo ? lo : v > hi ? hi : v;
}
static void shelf(double *b, int high, double f0, double db, int rate) {
    double A = pow(10, db / 40), w = 2 * M_PI * f0 / rate, cw = cos(w), sw = sin(w), al = sw / 2 * sqrt(2);
    double sa = 2 * sqrt(A) * al, b0, b1, b2, a0, a1, a2;
    if (!high) { b0 = A * ((A + 1) - (A - 1) * cw + sa); b1 = 2 * A * ((A - 1) - (A + 1) * cw); b2 = A * ((A + 1) - (A - 1) * cw - sa);
                 a0 = (A + 1) + (A - 1) * cw + sa; a1 = -2 * ((A - 1) + (A + 1) * cw); a2 = (A + 1) + (A - 1) * cw - sa; }
    else { b0 = A * ((A + 1) + (A - 1) * cw + sa); b1 = -2 * A * ((A - 1) + (A + 1) * cw); b2 = A * ((A + 1) + (A - 1) * cw - sa);
           a0 = (A + 1) - (A - 1) * cw + sa; a1 = 2 * ((A - 1) - (A + 1) * cw); a2 = (A + 1) - (A - 1) * cw - sa; }
    b[0] = b0 / a0; b[1] = b1 / a0; b[2] = b2 / a0; b[3] = a1 / a0; b[4] = a2 / a0;
}
static void recompute(void) {
    for (int c = 0; c < C_N; c++) {
        double db = P.lvl[c] + ((c >= C_BL && c <= C_SR) ? P.rears : 0) + (c >= C_TFL ? P.heights : 0);
        if (db < -40) db = -40;
        if (db > 12) db = 12;
        P.gain[c] = pow(10, db / 20);
    }
    {
        double tf = P.fade / 10, tb = P.bal / 10;
        double gf = sqrt(1 - tf), gr = sqrt(1 + tf), gl = sqrt(1 - tb), gR = sqrt(1 + tb);
        static const int front[3] = {C_FL, C_FR, C_FC}, rear[4] = {C_BL, C_BR, C_SL, C_SR};
        static const int left[5] = {C_FL, C_BL, C_SL, C_TFL, C_TBL}, right[5] = {C_FR, C_BR, C_SR, C_TFR, C_TBR};
        P.gain2[0] = P.gain[C_FL] * gl; P.gain2[1] = P.gain[C_FR] * gR;
        if (tf != 0) { for (int k = 0; k < 3; k++) P.gain[front[k]] *= gf; for (int k = 0; k < 4; k++) P.gain[rear[k]] *= gr; }
        if (tb != 0) { for (int k = 0; k < 5; k++) { P.gain[left[k]] *= gl; P.gain[right[k]] *= gR; } }
    }
    P.gain_on = fabs(P.gain2[0] - 1) > 1e-9 || fabs(P.gain2[1] - 1) > 1e-9;
    for (int c = 0; c < C_N; c++) if (fabs(P.gain[c] - 1) > 1e-9) P.gain_on = 1;
    P.tone_on = P.bass != 0 || P.treble != 0;
    if (P.rate) {
        double A = pow(10, (P.dialog == 2 ? 8 : 4) / 40.0), w = 2 * M_PI * 2000 / P.rate, al = sin(w) / 2, cw = cos(w), a0 = 1 + al / A;
        P.db[0] = (1 + al * A) / a0; P.db[1] = -2 * cw / a0; P.db[2] = (1 - al * A) / a0; P.db[3] = -2 * cw / a0; P.db[4] = (1 - al / A) / a0;
    }
    if (P.rate) { shelf(P.b[0], 0, 200, P.bass, P.rate); shelf(P.b[1], 1, 4000, P.treble, P.rate); }
}
static void init(int rate) {
    if (!P.ready) {
        for (int c = 0; c < C_N; c++) P.lvl[c] = envd(lvl_key[c], -12, 12);
        P.rears = envd("LVL_REARS", -12, 12); P.heights = envd("LVL_HEIGHTS", -40, 12);
        P.bass = envd("TONE_BASS", -6, 6); P.treble = envd("TONE_TREBLE", -6, 6);
        P.fade = envd("FADE", -10, 10); P.bal = envd("BALANCE", -10, 10);
        const char *n = getenv("NIGHT"); P.night = n && !strcmp(n, "strong") ? 2 : n && !strcmp(n, "light") ? 1 : 0;
        const char *dl = getenv("DIALOG"); P.dialog = dl && !strcmp(dl, "strong") ? 2 : dl && !strcmp(dl, "light") ? 1 : 0;
        const char *lo = getenv("LOUDNESS"); P.loud = lo && lo[0] == '1';
        const char *hp = getenv("HEADPHONES"); P.phones = hp && hp[0] == '1';
        P.lgain = 1; P.lms = 0;
        P.ngain = 1; P.ready = 1;
    }
    if (rate != P.rate) { P.rate = rate; memset(P.z, 0, sizeof P.z); }
    recompute();
}

void sdsp_set(const char *key, double v) {
    if (!P.ready) init(P.rate ? P.rate : 32000);
    if (!strcmp(key, "LVL_HEIGHTS")) P.heights = v; else if (!strcmp(key, "LVL_REARS")) P.rears = v;
    else if (!strcmp(key, "LVL_FC")) P.lvl[C_FC] = v; else if (!strcmp(key, "NIGHT")) P.night = (int)v;
    else if (!strcmp(key, "DIALOG")) P.dialog = (int)v; else if (!strcmp(key, "LOUDNESS")) P.loud = v != 0;
    else if (!strcmp(key, "HEADPHONES")) P.phones = v != 0;
    else if (!strcmp(key, "FADE")) P.fade = v < -10 ? -10 : v > 10 ? 10 : v;
    else if (!strcmp(key, "BALANCE")) P.bal = v < -10 ? -10 : v > 10 ? 10 : v;
    recompute();
}
double sdsp_get(const char *key) {
    if (!P.ready) init(P.rate ? P.rate : 32000);
    if (!strcmp(key, "LVL_HEIGHTS")) return P.heights; if (!strcmp(key, "LVL_REARS")) return P.rears;
    if (!strcmp(key, "LVL_FC")) return P.lvl[C_FC]; if (!strcmp(key, "NIGHT")) return P.night;
    if (!strcmp(key, "DIALOG")) return P.dialog; if (!strcmp(key, "LOUDNESS")) return P.loud; if (!strcmp(key, "HEADPHONES")) return P.phones;
    if (!strcmp(key, "FADE")) return P.fade; if (!strcmp(key, "BALANCE")) return P.bal;
    return 0;
}
int sdsp_active(int rate) { if (!P.ready || rate != P.rate) init(rate); return P.tone_on || P.night || P.gain_on || P.loud || P.dialog || P.phones; }
int sdsp_headphones(void) { if (!P.ready) init(P.rate ? P.rate : 32000); return P.phones; }

static inline s16 sat(double v) { return v > 32767 ? 32767 : v < -32768 ? -32768 : (s16)lrint(v); }


void sdsp_stereo(s16 *lr, int frames, int rate) {
    if (!P.ready || rate != P.rate) init(rate);
    if (!P.tone_on && !P.night && !P.loud && !P.dialog) return;
    const double la = 1 - exp(-1.0 / (3.0 * rate)), lg = 1 - exp(-1.0 / (10.0 * rate)), target = pow(10, -20 / 20.0) * 32768;
    const double thr = pow(10, -24 / 20.0) * 32768, ratio = P.night == 2 ? 4 : 2, mk = pow(10, (P.night == 2 ? 6 : 3) / 20.0);
    const double att = 1 - exp(-1.0 / (0.010 * rate)), rel = 1 - exp(-1.0 / (0.300 * rate));
    for (int i = 0; i < frames; i++) {
        double x[2] = {lr[2 * i], lr[2 * i + 1]};
        if (P.loud) {
            double ms = (x[0] * x[0] + x[1] * x[1]) * 0.5;
            if (ms > 1e3) P.lms += la * (ms - P.lms);
            double want = P.lms > 1 ? target / sqrt(P.lms) : 1;
            if (want > 3.16) want = 3.16;
            if (want < 0.316) want = 0.316;
            P.lgain += lg * (want - P.lgain);
            x[0] *= P.lgain; x[1] *= P.lgain;
        }
        if (P.dialog) {
            double m = (x[0] + x[1]) * 0.5, *b = P.db, *z = P.dz, y = b[0] * m + z[0];
            z[0] = b[1] * m - b[3] * y + z[1]; z[1] = b[2] * m - b[4] * y;
            x[0] += y - m; x[1] += y - m;
        }
        if (P.tone_on)
            for (int ch = 0; ch < 2; ch++)
                for (int f = 0; f < 2; f++) {
                    double *b = P.b[f], *z = P.z[ch][f], y = b[0] * x[ch] + z[0];
                    z[0] = b[1] * x[ch] - b[3] * y + z[1]; z[1] = b[2] * x[ch] - b[4] * y; x[ch] = y;
                }
        if (P.night) {
            double lvl = fabs(x[0]) > fabs(x[1]) ? fabs(x[0]) : fabs(x[1]);
            P.env += (lvl > P.env ? att : rel) * (lvl - P.env);
            double g = P.env > thr ? pow(P.env / thr, 1 / ratio - 1) : 1;
            P.ngain += (g < P.ngain ? att : rel) * (g - P.ngain);
            for (int ch = 0; ch < 2; ch++) {
                double y = x[ch] * P.ngain * mk, a = fabs(y), lim = 30000;
                if (a > lim) y = (y > 0 ? 1 : -1) * (lim + (32767 - lim) * tanh((a - lim) / (32767 - lim)));
                x[ch] = y;
            }
        }
        lr[2 * i] = sat(x[0]); lr[2 * i + 1] = sat(x[1]);
    }
}



void sdsp_side_gain(s16 *x, int count) {
    if (!P.loud && !P.night) return;
    double g = (P.loud ? P.lgain : 1) * (P.night ? P.ngain * pow(10, (P.night == 2 ? 6 : 3) / 20.0) : 1);
    for (int i = 0; i < count; i++) x[i] = sat(x[i] * g);
}

void sdsp_levels(s16 *out, int frames, int ch, int rate) {
    if (!P.ready || rate != P.rate) init(rate);
    if (!P.gain_on) return;
    static const int map2[2] = {C_FL, C_FR}, map6[6] = {C_FL, C_FR, C_FC, C_LFE, C_BL, C_BR},
                     map8[8] = {C_FL, C_FR, C_FC, C_LFE, C_BL, C_BR, C_SL, C_SR};
    const int *map = ch == 6 ? map6 : ch == 8 ? map8 : NULL;
    (void)map2;
    if (ch == 2) { for (int i = 0; i < frames; i++) { out[2 * i] = sat(out[2 * i] * P.gain2[0]); out[2 * i + 1] = sat(out[2 * i + 1] * P.gain2[1]); } return; }
    for (int i = 0; i < frames; i++)
        for (int c = 0; c < ch; c++) out[i * ch + c] = sat(out[i * ch + c] * P.gain[map ? map[c] : c]);
}




#define BIN_DLY 64
static struct { int rate; float hist[8][BIN_DLY]; int hi; double lp_far[8], lp_rear[8][2]; } B;
void sdsp_binaural(const s16 *in8, int frames, s16 *out2, int rate) {
    static const double ang[8] = {-30, 30, 0, 0, -110, 110, -90, 90};
    if (B.rate != rate) { memset(&B, 0, sizeof B); B.rate = rate; }
    double cf = 1 - exp(-2 * M_PI * 2500.0 / rate), cr = 1 - exp(-2 * M_PI * 7000.0 / rate);
    for (int i = 0; i < frames; i++) {
        double L = 0, R = 0;
        for (int c = 0; c < 8; c++) {
            double x = in8[8 * i + c];
            B.hist[c][B.hi] = (float)x;
            if (c == 3) { L += 0.5 * x; R += 0.5 * x; continue; }
            double a = ang[c] * M_PI / 180, sn = sin(a), rear = fabs(ang[c]) > 90;
            if (rear) { B.lp_rear[c][0] += cr * (x - B.lp_rear[c][0]); x = B.lp_rear[c][0]; }
            int d = (int)(fabs(sn) * 0.0006 * rate); if (d >= BIN_DLY) d = BIN_DLY - 1;
            double xf = B.hist[c][(B.hi - d + BIN_DLY) % BIN_DLY];
            if (rear) xf = x;
            B.lp_far[c] += cf * (xf - B.lp_far[c]);
            double near = 0.5 + 0.5 * fabs(sn), far = 1 - 0.6 * fabs(sn);
            double vnear = x * near, vfar = (fabs(sn) > 0.05 ? B.lp_far[c] : xf) * far;
            if (c == 2) { L += 0.7071 * x; R += 0.7071 * x; continue; }
            if (sn < 0) { L += vnear; R += vfar; } else { R += vnear; L += vfar; }
        }
        B.hi = (B.hi + 1) % BIN_DLY;
        out2[2 * i] = sat(L * 0.6); out2[2 * i + 1] = sat(R * 0.6);
    }
}
