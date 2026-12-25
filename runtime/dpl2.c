

















#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef int16_t s16;

#define DLY_MAX 1024
static struct {
    int rate;
    double pc, ps, pl, pr, plr;
    double a;
    float dl[DLY_MAX], dr[DLY_MAX], dh[DLY_MAX]; int di, dn, dn8, dnh;
} D;

void dpl2_reset(int rate) {
    memset(&D, 0, sizeof D);
    D.rate = rate > 0 ? rate : 32000;
    D.a = 1.0 - exp(-1.0 / (0.040 * D.rate));
    D.dn = (int)(0.010 * D.rate); D.dn8 = (int)(0.008 * D.rate); D.dnh = (int)(0.005 * D.rate);
    if (D.dn + D.dn8 >= DLY_MAX) { D.dn = DLY_MAX / 2; D.dn8 = DLY_MAX / 4; }
}





static double g_fill = -1;
static double fill(void) {
    if (g_fill < 0) { const char *e = getenv("FILL"); double v = e && *e ? atof(e) : 0; g_fill = v < 0 ? 0 : v > 100 ? 1 : v / 100; }
    return g_fill;
}
void dpl2_set_fill(int pct) { g_fill = pct < 0 ? 0 : pct > 100 ? 1 : pct / 100.0; }
int dpl2_fill(void) { return (int)lrint(fill() * 100); }

static inline s16 sat(double v) { return v > 32767 ? 32767 : v < -32768 ? -32768 : (s16)lrint(v); }



void dpl2_decode_n(const s16 *lr, int frames, s16 *out, int rate, int ch) {
    if (rate != D.rate || D.a == 0) dpl2_reset(rate);
    const double k = 0.7071067811865476, fl_amb = 1 + 3 * fill(), fl_h = 1 + fill();
    for (int i = 0; i < frames; i++) {
        double l = lr[2 * i], r = lr[2 * i + 1];
        double c = (l + r) * 0.5, s = (l - r) * 0.5;
        D.pc += D.a * (c * c - D.pc); D.ps += D.a * (s * s - D.ps);
        D.pl += D.a * (l * l - D.pl); D.pr += D.a * (r * r - D.pr);
        D.plr += D.a * (l * r - D.plr);
        double tot = D.pc + D.ps + 1e-3;
        double wc = (D.pc - D.ps) / tot, ws = -wc;
        if (wc < 0) wc = 0;
        if (ws < 0) ws = 0;
        wc *= wc < 0.25 ? wc / 0.25 : 1;
        ws *= ws < 0.25 ? ws / 0.25 : 1;
        double fc = wc * c * 2 * k;
        double fl = l - wc * c - ws * s, fr = r - wc * c + ws * s;



        double ls = (0.8165 * l - 0.5774 * r) / 1.3939, rs = (0.5774 * l - 0.8165 * r) / 1.3939;
        double amb = 0.25 * (1 - ws) * fl_amb;


        double bal = (D.pl - D.pr) / (D.pl + D.pr + 1e-3);
        double gl = sqrt(1 + bal), gr = sqrt(1 - bal);
        double bl = ws * ls * gl + amb * s, br = ws * rs * gr - amb * s;
        D.dl[D.di] = (float)bl; D.dr[D.di] = (float)br; D.dh[D.di] = (float)s;
        int ri = D.di - D.dn; if (ri < 0) ri += DLY_MAX;
        D.di = (D.di + 1) % DLY_MAX;
        s16 *o = out + ch * i;
        o[0] = sat(fl); o[1] = sat(fr); o[2] = sat(fc); o[3] = 0;
        if (ch == 8) {
            int bi = ri - D.dn8; if (bi < 0) bi += DLY_MAX;
            o[4] = sat(D.dl[bi] * k); o[5] = sat(D.dr[bi] * k); o[6] = sat(D.dl[ri] * k); o[7] = sat(D.dr[ri] * k);
        } else if (ch == 12) {
            int bi = ri - D.dn8; if (bi < 0) bi += DLY_MAX;
            int hi = D.di - 1 - D.dnh; if (hi < 0) hi += DLY_MAX;


            double bal2 = 2 * sqrt(D.pl * D.pr) / (D.pl + D.pr + 1e-3);
            double rho = D.plr / (sqrt(D.pl * D.pr) + 1e-3);
            double diff = (1 - fabs(rho)) * bal2; if (diff < 0) diff = 0;
            double h = 0.5 * diff * fl_h;

            o[4] = sat(D.dl[bi] * k); o[5] = sat(D.dr[bi] * k); o[6] = sat(D.dl[ri] * k); o[7] = sat(D.dr[ri] * k);
            o[8] = sat(h * D.dh[hi]); o[9] = sat(-h * D.dh[hi]);
            o[10] = sat(h * D.dh[bi]); o[11] = sat(-h * D.dh[bi]);
        } else { o[4] = sat(D.dl[ri]); o[5] = sat(D.dr[ri]); }
    }
}

void dpl2_decode(const s16 *lr, int frames, s16 *out, int rate) { dpl2_decode_n(lr, frames, out, rate, 6); }




static int g_mode = -1;
int dpl2_mode(void) {
    if (g_mode < 0) { const char *e = getenv("SURROUND"); g_mode = !e || !e[0] || !strcmp(e, "0") ? 0 : !strcmp(e, "71") ? 8 : !strcmp(e, "714") ? 12 : 6; }
    return g_mode;
}
void dpl2_set_mode(int m) { g_mode = m == 6 || m == 8 || m == 12 ? m : 0; }
int dpl2_on(void) { return dpl2_mode() != 0; }
