












#include <stdio.h>
#include <string.h>
#include <stdlib.h>

typedef const char *(*gr_str_fn)(unsigned addr, char *buf, int n);




int gr_format(char *out, int n, const char *fmt, const unsigned *ints, int nint, const double *fl, int nfl, gr_str_fn str) {
    int o = 0, ii = 0, fi = 0;
    if (n <= 0) return 0;
    out[0] = 0;
    for (const char *p = fmt; *p && o < n - 1; p++) {
        if (*p != '%') { out[o++] = *p; continue; }
        const char *st = p++;
        while (*p && strchr("-+ #0", *p)) p++;
        while (*p >= '0' && *p <= '9') p++;
        if (*p == '.') { p++; while (*p >= '0' && *p <= '9') p++; }
        int ll = 0;
        while (*p == 'h' || *p == 'l') { if (*p == 'l') ll++; p++; }
        if (!*p) break;
        char spec[24]; int sl = (int)(p - st);
        if (sl > 16) sl = 16;
        memcpy(spec, st, sl);
        char *sp = spec + sl;
        while (sp > spec && (sp[-1] == 'h' || sp[-1] == 'l')) sp--;
        char piece[256]; piece[0] = 0;
        char cv = *p;
        if (cv == '%') { strcpy(piece, "%"); }
        else if (strchr("diuxXoc", cv)) {
            unsigned long long v;
            if (ll >= 2) {
                if (ii & 1) ii++;
                v = (ii + 1 < nint) ? ((unsigned long long)ints[ii] << 32) | ints[ii + 1] : 0; ii += 2;
                if (ii > nint) { strcpy(piece, "?"); goto put; }
                sp[0] = 'l'; sp[1] = 'l'; sp[2] = cv; sp[3] = 0;
                if (cv == 'd' || cv == 'i') snprintf(piece, sizeof piece, spec, (long long)v);
                else snprintf(piece, sizeof piece, spec, v);
            } else {
                if (ii >= nint) { strcpy(piece, "?"); ii++; goto put; }
                unsigned v32 = ints[ii++];
                sp[0] = cv; sp[1] = 0;
                if (cv == 'd' || cv == 'i') snprintf(piece, sizeof piece, spec, (int)v32);
                else if (cv == 'c') snprintf(piece, sizeof piece, spec, (int)(unsigned char)v32);
                else snprintf(piece, sizeof piece, spec, v32);
            }
        } else if (cv == 's' || cv == 'p') {
            if (ii >= nint) { strcpy(piece, "?"); ii++; goto put; }
            unsigned a = ints[ii++];
            if (cv == 'p') snprintf(piece, sizeof piece, "%08x", a);
            else { char sb[200]; const char *s = str ? str(a, sb, sizeof sb) : 0; sp[0] = 's'; sp[1] = 0;
                   snprintf(piece, sizeof piece, spec, s ? s : "(bad address)"); }
        } else if (strchr("fFeEgG", cv)) {
            if (fi >= nfl) { strcpy(piece, "?"); fi++; goto put; }
            sp[0] = cv; sp[1] = 0;
            snprintf(piece, sizeof piece, spec, fl[fi++]);
        } else {
            int k = (int)(p - st) + 1; if (k > 255) k = 255; memcpy(piece, st, k); piece[k] = 0;
        }
    put:
        for (char *q = piece; *q && o < n - 1; q++) out[o++] = *q;
    }
    out[o] = 0;
    return o;
}

#ifndef GR_FORMAT_ONLY
#include "ppc.h"

#define REPORT_MAX 3000
char g_game_gave_up[300];
unsigned long long g_game_reports;

static const char *guest_str(unsigned a, char *buf, int n) {
    if (a < 0x80000000u || a >= 0x81800000u) return 0;
    int k = 0;
    for (; k < n - 1 && a + k < 0x81800000u; k++) { buf[k] = (char)rd8(a + k); if (!buf[k]) break; }
    buf[k] = 0;
    return buf;
}

void rt_report(Ctx *c, int kind, u32 at) {
    static char last[300]; static unsigned long long repeats, printed;
    extern unsigned g_vi_fields;
    char fmt[300], text[600];
    unsigned ints[8]; double fl[8];
    int first = kind == 1 ? 5 : 3;
    if (!guest_str(R(first), fmt, sizeof fmt)) snprintf(fmt, sizeof fmt, "(message at %08x)", (unsigned)R(first));
    int ni = 0;
    for (int r = first + 1; r <= 10; r++) ints[ni++] = R(r);
    for (int f = 0; f < 8; f++) fl[f] = F(f + 1);
    gr_format(text, sizeof text, fmt, ints, ni, fl, 8, guest_str);
    for (char *q = text; *q; q++) if (*q == '\n' || *q == '\r') *q = ' ';
    int L = (int)strlen(text);
    while (L && text[L - 1] == ' ') text[--L] = 0;
    if (!L) return;
    g_game_reports++;
    if (kind == 2 && !g_game_gave_up[0]) snprintf(g_game_gave_up, sizeof g_game_gave_up, "%s", text);
    if (!strcmp(text, last)) { repeats++; return; }
    if (repeats) { fprintf(stderr, "[game] (the line above %llu more time(s))\n", repeats); repeats = 0; }
    snprintf(last, sizeof last, "%s", text);
    if (kind != 2 && printed >= REPORT_MAX) return;
    if (++printed == REPORT_MAX && kind != 2) fprintf(stderr, "[game] (%d messages - no more are printed this session)\n", REPORT_MAX);
    if (kind == 1) {
        char file[120];
        if (!guest_str(R(3), file, sizeof file)) strcpy(file, "?");
        fprintf(stderr, "[game panic] field %u: %s:%u %s\n", g_vi_fields, file, (unsigned)R(4), text);
    } else if (kind == 2)
        fprintf(stderr, "[game gave up] field %u: %s  (the game's own error routine at %08x; called from %08x)\n",
                g_vi_fields, text, (unsigned)at, (unsigned)c->lr);
    else
        fprintf(stderr, "[game] %s\n", text);
}
#endif
