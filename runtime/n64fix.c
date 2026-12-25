
















#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "modules.h"

#define MAXH 32
void n64fix_status(void);
static int nh = -1;
static u32 ha[MAXH], ho[MAXH], hn[MAXH];
static u32 g_system = 0x80137B00u;

void n64fix_field(void) {
    if (nh == 0) return;
    if (nh < 0) {
        nh = 0;
        const char *e = getenv("N64_HACKS"), *s = getenv("N64_SYMS");
        if (s && *s) g_system = (u32)strtoul(s, 0, 16);
        while (e && *e && nh < MAXH) {
            unsigned a, o, n;
            if (sscanf(e, "%x:%x:%x", &a, &o, &n) == 3) { ha[nh] = a; ho[nh] = o; hn[nh] = n; nh++; }
            while (*e && *e != ',') e++;
            if (*e) e++;
        }
        if (nh) fprintf(stderr, "[n64] %d code hack(s) for this ROM (N64_HACKS)\n", nh);
        if (!nh) return;
    }
    u32 sys = rd32(g_system);
    if (!ram_hi(sys)) return;
    u32 cpu = rd32(sys + 0x24);
    if (!ram_hi(cpu)) return;
    {
        static u32 pk_a = 1, pk_n; static u32 last[64];
        if (pk_a == 1) { const char *pe = getenv("N64_PEEK"); pk_a = 0; if (pe) { unsigned a_, n_; if (sscanf(pe, "%x:%u", &a_, &n_) == 2) { pk_a = a_; pk_n = n_ > 64 ? 64 : n_; } } }
        u32 ram = rd32(sys + 0x2C), buf = ram ? rd32(ram + 4) : 0;
        if (pk_a && ram_hi(buf)) {
            int ch = 0; u32 w[64];
            for (u32 i = 0; i < pk_n; i++) { w[i] = rd32(buf + (pk_a & 0x7FFFFF) + 4 * i); ch |= w[i] != last[i]; last[i] = w[i]; }
            if (ch) { extern unsigned int g_vi_fields; fprintf(stderr, "[n64] peek %08x @VI %u:", pk_a, g_vi_fields); for (u32 i = 0; i < pk_n; i++) fprintf(stderr, " %08x", w[i]); fputc('\n', stderr); }
        }
    }
    { static int ev = -1; extern unsigned int g_vi_fields; if (ev < 0) ev = getenv("N64_STATUS_EVERY") ? atoi(getenv("N64_STATUS_EVERY")) : 0;
      if (ev > 0 && g_vi_fields % (unsigned)ev == 0) n64fix_status(); }
    u32 cnt = rd32(cpu + 0x11EA4);
    if (cnt > 32) return;
    for (int i = 0; i < nh; i++) {
        int have = 0;
        for (u32 k = 0; k < cnt; k++) have |= rd32(cpu + 0x11EA8 + 12 * k) == ha[i];
        if (have || cnt >= 32) continue;
        u32 p = cpu + 0x11EA8 + 12 * cnt;
        wr32(p, ha[i]); wr32(p + 4, ho[i]); wr32(p + 8, hn[i]);
        wr32(cpu + 0x11EA4, ++cnt);
        static int said;
        if (!said++) fprintf(stderr, "[n64] code hack %08x: %08x -> %08x put into the emulator's list\n", ha[i], ho[i], hn[i]);
    }
}









static u8 *rom; static u32 rom_n, rc_base, rc_off, rc_size; static int rc_state = -1;
int n64fix_read(u32 a, int size, u32 *v) {
    if (rc_state == 0) return 0;
    if (rc_state < 0) {
        rc_state = 0;
        const char *e = getenv("N64_ROMCODE"), *s = getenv("N64_SYMS");
        if (s && *s) g_system = (u32)strtoul(s, 0, 16);
        unsigned b, o, n; char path[512];
        if (!e || sscanf(e, "%x:%x:%x:%511s", &b, &o, &n, path) != 4) return 0;
        FILE *f = fopen(path, "rb");
        if (!f) { fprintf(stderr, "[n64] N64_ROMCODE: cannot open %s\n", path); return 0; }
        fseek(f, 0, SEEK_END); rom_n = (u32)ftell(f); fseek(f, 0, SEEK_SET);
        rom = malloc(rom_n ? rom_n : 1);
        if (!rom || fread(rom, 1, rom_n, f) != rom_n) { fclose(f); free(rom); rom = 0; return 0; }
        fclose(f);
        rc_base = b & 0x03FFFFFFu; rc_off = o; rc_size = n; rc_state = 1;
        fprintf(stderr, "[n64] code window %08x-%08x read from the cartridge at %06x (%s, %u bytes; N64_ROMCODE)\n",
                b, b + n - 1, o, path, rom_n);
    }
    u32 sys = rd32(g_system);
    if (!ram_hi(sys)) return 0;
    u32 ram = rd32(sys + 0x2C);
    if (!ram_hi(ram)) return 0;
    u32 off = a - rd32(ram + 4);
    if (off + 4 < rc_base || off - (rc_base - 4) + (u32)size > rc_size + 4) return 0;
    u32 r = rc_off - 4 + (off - (rc_base - 4)), x = 0;
    if (r + (u32)size > rom_n) return 0;
    for (int i = 0; i < size; i++) x = x << 8 | rom[r + i];
    static unsigned long long n; if (!n++) fprintf(stderr, "[n64] first code read from the cartridge window: %08x\n", a);
    *v = x;
    return 1;
}


void n64fix_status(void) {
    if (!getenv("N64_STATUS")) return;
    u32 sys = rd32(g_system); if (!ram_hi(sys)) return;
    u32 cpu = rd32(sys + 0x24); if (!ram_hi(cpu)) return;
    extern unsigned int g_vi_fields;
    fprintf(stderr, "[n64] status @VI %u: nPC %08x nWaitPC %08x ra %08x sp %08x mode %08x callLast %08x retLast %08x\n", g_vi_fields,
            rd32(cpu + 0x28), rd32(cpu + 0x2C), rd32(cpu + 0x13C), rd32(cpu + 0x12C), rd32(cpu), rd32(cpu + 0x30), rd32(cpu + 0x38));
    { u32 fr = rd32(sys); if (ram_hi(fr)) fprintf(stderr, "[n64]   frame: N64 frames drawn %u\n", rd32(fr + 0x88)); }
    { u32 rsp = rd32(sys + 0x24 + 4 * 4); if (ram_hi(rsp)) fprintf(stderr, "[n64]   rsp ucode type %d version %u vertices %u | audio ucode %d\n", (int)rd32(rsp + 0x3920), rd32(rsp + 0x3924), rd32(rsp + 0x391C), (int)rd32(rsp + 0x38D0)); }
    fprintf(stderr, "[n64]   gpr (memory copies): v0 %08x a0 %08x s0 %08x t7 %08x at %08x\n", rd32(cpu + 0x54), rd32(cpu + 0x64), rd32(cpu + 0xC4), rd32(cpu + 0xBC), rd32(cpu + 0x4C));
    if (getenv("N64_STATUS") && atoi(getenv("N64_STATUS")) >= 2) {
        u32 lib = rd32(sys + 0x58), ram = rd32(sys + 0x2C), buf = ram ? rd32(ram + 4) : 0;
        if (ram_hi(lib) && ram_hi(buf)) {
            fprintf(stderr, "[n64]   library flag %08x exc %08x addr:", rd32(lib), rd32(lib + 0x10));
            for (int i = 0; i < 10; i++) fprintf(stderr, " %08x", rd32(lib + 0x40 + 4 * i));
            u32 run = rd32(buf + (rd32(lib + 0x40 + 4 * 8) & 0x7FFFFF)), rq = rd32(buf + (rd32(lib + 0x40 + 4 * 4) & 0x7FFFFF));
            fprintf(stderr, "\n[n64]   running thread %08x", run);
            if ((run & 0xFF800000u) == 0x80000000u) { u32 t = buf + (run & 0x7FFFFF); fprintf(stderr, " pri %d state %04x id %d pc %08x", (int)rd32(t + 4), rd16(t + 0x10), (int)rd32(t + 0x14), rd32(t + 0x11C)); }
            fprintf(stderr, " | run queue:");
            for (int k = 0; k < 8 && (rq & 0xFF800000u) == 0x80000000u; k++) { u32 t = buf + (rq & 0x7FFFFF);
                fprintf(stderr, " %08x(pri %d id %d pc %08x)", rq, (int)rd32(t + 4), (int)rd32(t + 0x14), rd32(t + 0x11C)); rq = rd32(t); }
            fputc('\n', stderr);
            u32 aq = rd32(buf + (rd32(lib + 0x40 + 4 * 5) & 0x7FFFFF));
            fprintf(stderr, "[n64]   threads:");
            for (int k = 0; k < 16 && (aq & 0xFF800000u) == 0x80000000u; k++) { u32 t = buf + (aq & 0x7FFFFF);
                fprintf(stderr, " id%d(pri %d st %x pc %08x q %08x)", (int)rd32(t + 0x14), (int)rd32(t + 4), rd16(t + 0x10), rd32(t + 0x11C), rd32(t + 8));
                aq = rd32(t + 0xC); }
            fputc('\n', stderr);
        }
        fprintf(stderr, "[n64]   retrace %u used %u | CP0 status %08x cause %08x | tick %u | bException %d\n", rd32(cpu + 0xB5C), rd32(cpu + 0xB60),
                rd32(cpu + 0xA40 + 12 * 8 + 4), rd32(cpu + 0xA40 + 13 * 8 + 4), rd32(cpu + 4), (int)rd32(sys + 8));
    }
}







GuestFn g_n64fix_test_fn;
static float rdf(u32 a) { u32 v = rd32(a); float f; memcpy(&f, &v, 4); return f; }
static void wrf(u32 a, float f) { u32 v; memcpy(&v, &f, 4); wr32(a, v); }
void rt_n64_projection(Ctx *c, u32 fn_addr) {
    static int busy, on = -1, said;
    if (on < 0) on = !(getenv("N64_PROJ") && atoi(getenv("N64_PROJ")) == 0);
    if (busy || !on || c->r[5] != 1 || !c->r[6]) return;
    u32 ma = c->r[4];
    double M[4][4], V[4][4], P[4][4];
    for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) M[i][j] = rdf(ma + 16 * i + 4 * j);

    double off = fabs(M[0][1]) + fabs(M[0][2]) + fabs(M[1][0]) + fabs(M[1][2]) + fabs(M[3][0]) + fabs(M[3][1]) + fabs(M[0][3]) + fabs(M[1][3]);
    double s = sqrt(M[0][3] * M[0][3] + M[1][3] * M[1][3] + M[2][3] * M[2][3]);
    if (s < 1e-9 || off < 1e-6 * (fabs(M[0][0]) + fabs(M[1][1]) + 1e-9)) return;
    double v2[4];
    for (int i = 0; i < 4; i++) v2[i] = -M[i][3] / s;
    double cc[2], ab[2];
    for (int k = 0; k < 2; k++) {
        cc[k] = M[0][k] * v2[0] + M[1][k] * v2[1] + M[2][k] * v2[2];
        double u[4], n;
        for (int i = 0; i < 4; i++) u[i] = M[i][k] - cc[k] * v2[i];
        n = sqrt(u[0] * u[0] + u[1] * u[1] + u[2] * u[2]);
        if (n < 1e-12) return;
        ab[k] = n;
        for (int i = 0; i < 4; i++) V[i][k] = u[i] / n;
    }
    double e = M[0][2] * v2[0] + M[1][2] * v2[1] + M[2][2] * v2[2], f = M[3][2] - e * v2[3];
    for (int i = 0; i < 4; i++) { V[i][2] = v2[i]; V[i][3] = i == 3; }
    memset(P, 0, sizeof P);
    P[0][0] = ab[0]; P[1][1] = ab[1]; P[2][0] = cc[0]; P[2][1] = cc[1]; P[2][2] = e; P[2][3] = -s; P[3][2] = f;
    double err = 0, mag = 0;
    for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) {
        double t = 0; for (int k = 0; k < 4; k++) t += V[i][k] * P[k][j];
        err += fabs(t - M[i][j]); mag += fabs(M[i][j]);
    }
    if (err > 1e-4 * mag) {
        if (!said++) fprintf(stderr, "[n64] projection matrix with extra terms that is not perspective x camera (left as it is; error %g)\n", err / mag);
        return;
    }
    if (said < 1) { said = 1; fprintf(stderr, "[n64] projection matrix holds the camera: split into perspective + camera (the emulator's own two-matrix path; N64_PROJ=0 off)\n"); }
    GuestFn fs = g_n64fix_test_fn ? g_n64fix_test_fn : lookup_function(fn_addr);
    if (!fs) return;
    u32 save[12]; memcpy(save, c->r, sizeof save);
    for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) wrf(ma + 16 * i + 4 * j, (float)P[i][j]);
    busy = 1; fs(c); busy = 0;
    memcpy(c->r, save, sizeof save);
    for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) wrf(ma + 16 * i + 4 * j, (float)V[i][j]);
    c->r[6] = 0;
}




void rt_n64_tlut(Ctx *c, u32 pc) {
    static int on = -1, said;
    if (on < 0) on = !(getenv("N64_TLUT") && atoi(getenv("N64_TLUT")) == 0);
    if (!on) return;
    u32 fr = c->r[30], gbi = rd32(fr + 0x78);
    if (!gbi) return;
    u32 w0 = rd32(gbi - 8), w1 = rd32(gbi - 4);
    if ((w0 >> 24) != 0xF0 || ((w1 >> 14) & 0x3FF) + 1 != c->r[27]) return;
    u32 sl = (w0 >> 12) & 0xFFF, tl = w0 & 0xFFF, sh = (w1 >> 12) & 0xFFF;
    if (!sl && !tl) return;
    if ((sh >> 2) < (sl >> 2)) return;
    u32 width = rd32(fr + 0xE0);
    u32 off = ((tl >> 2) * width + (sl >> 2)) * 2;
    if (!said++) fprintf(stderr, "[n64] palette loaded from inside its image (LOADTLUT entries %u..%u): read from there (N64_TLUT=0 off)\n", sl >> 2, sh >> 2);
    c->r[31] += off;
    c->r[27] = (sh >> 2) - (sl >> 2) + 1;
}


















GuestFn (*g_n64fix_test_lookup)(u32 addr);
static double fx16(u32 wi, u32 wf, int hi) {
    s32 i = (s16)(hi ? wi >> 16 : wi & 0xFFFF);
    u32 f = hi ? wf >> 16 : wf & 0xFFFF;
    return ((double)i * 65536.0 + f) / 65536.0;
}
static double sxt(u32 v, int bits) { s32 x = (s32)(v << (32 - bits)) >> (32 - bits); return x; }


enum { RT_R, RT_G, RT_B, RT_A, RT_S, RT_T, RT_W, RT_Z, RT_N };
typedef struct {
    int cmd, tile, level;
    double yh, ym, yl, y0, xh, xm, xl, dxh, dxm, dxl;
    double v[RT_N], dx[RT_N], de[RT_N];
} RdpTri;
int n64_rdptri_words(u32 cmd) { cmd &= 0xFF; return cmd < 0xC8 || cmd > 0xCF ? 0 : 8 + (cmd & 4 ? 16 : 0) + (cmd & 2 ? 16 : 0) + (cmd & 1 ? 4 : 0); }
int n64_rdptri_decode(const u32 *w, int n, RdpTri *t) {
    if (n < 8 || n != n64_rdptri_words(w[0] >> 24)) return 0;
    memset(t, 0, sizeof *t);
    t->cmd = w[0] >> 24; t->level = (w[0] >> 19) & 7; t->tile = (w[0] >> 16) & 7;
    t->yl = sxt(w[0] & 0x3FFF, 14) / 4; t->ym = sxt((w[1] >> 16) & 0x3FFF, 14) / 4; t->yh = sxt(w[1] & 0x3FFF, 14) / 4;
    t->y0 = floor(t->yh);
    t->xl = sxt(w[2], 28) / 65536; t->dxl = sxt(w[3], 30) / 65536;
    t->xh = sxt(w[4], 28) / 65536; t->dxh = sxt(w[5], 30) / 65536;
    t->xm = sxt(w[6], 28) / 65536; t->dxm = sxt(w[7], 30) / 65536;
    const u32 *p = w + 8;
    if (t->cmd & 4) {
        for (int k = 0; k < 4; k++) {
            int wi = k >> 1, hi = !(k & 1);
            t->v[RT_R + k] = fx16(p[wi], p[4 + wi], hi);
            t->dx[RT_R + k] = fx16(p[2 + wi], p[6 + wi], hi);
            t->de[RT_R + k] = fx16(p[8 + wi], p[12 + wi], hi);
        }
        p += 16;
    }
    if (t->cmd & 2) {
        for (int k = 0; k < 3; k++) {
            int wi = k >> 1, hi = !(k & 1);
            t->v[RT_S + k] = fx16(p[wi], p[4 + wi], hi);
            t->dx[RT_S + k] = fx16(p[2 + wi], p[6 + wi], hi);
            t->de[RT_S + k] = fx16(p[8 + wi], p[12 + wi], hi);
        }
        p += 16;
    }
    if (t->cmd & 1) { t->v[RT_Z] = (s32)p[0] / 65536.0; t->dx[RT_Z] = (s32)p[1] / 65536.0; t->de[RT_Z] = (s32)p[2] / 65536.0; }
    return 1;
}

double n64_rdptri_xh(const RdpTri *t, double y) { return t->xh + t->dxh * (y - t->y0); }
double n64_rdptri_xo(const RdpTri *t, double y) { return y < t->ym ? t->xm + t->dxm * (y - t->y0) : t->xl + t->dxl * (y - t->ym); }
double n64_rdptri_attr(const RdpTri *t, int k, double x, double y) {
    return t->v[k] + t->de[k] * (y - t->y0) + t->dx[k] * (x - n64_rdptri_xh(t, y));
}

int n64_rdptri_rows(const RdpTri *t, double *y, int maxrow) {
    if (!(t->yl > t->yh) || maxrow < 4) return 0;
    double ym = t->ym < t->yh ? t->yh : t->ym > t->yl ? t->yl : t->ym;
    int n = 0;
    double step = (t->yl - t->yh) / (maxrow - 3); if (step < 4) step = 4;
    y[n++] = t->yh;
    for (double c = t->yh + step; c < t->yl - 0.01 && n < maxrow - 2; c += step) {
        if (ym > y[n - 1] + 0.01 && ym < c - 0.01) y[n++] = ym;
        y[n++] = c;
    }
    if (ym > y[n - 1] + 0.01 && ym < t->yl - 0.01) y[n++] = ym;
    y[n++] = t->yl;
    return n;
}

void rt_n64_rdptri(Ctx *c, u32 pc) {
    static int on = -1, lg, said, said2, flip;
    if (on < 0) { on = !(getenv("N64_RDPTRI") && atoi(getenv("N64_RDPTRI")) == 0); lg = getenv("N64_RDPTRI_LOG") && atoi(getenv("N64_RDPTRI_LOG"));
                  flip = getenv("N64_RDPTRI_FLIP") ? atoi(getenv("N64_RDPTRI_FLIP")) : 0; }
    if (!on) return;
    if (flip > 0) { extern unsigned int g_vi_fields; if ((g_vi_fields / (unsigned)flip) & 1) return; }
    u32 pp = c->r[4], gbi = rd32(pp);
    if (!ram_hi(gbi) || rd32(gbi) >> 24 != 0xB4) return;
    u32 first = rd32(gbi + 4);
    int need = n64_rdptri_words(first >> 24);
    if (!need) return;
    u32 w[44], q = gbi; int n = 0;
    for (;;) {
        u32 op = rd32(q) >> 24, want = n == 0 ? 0xB4u : n == need - 1 ? 0xB3u : (n & 1) ? 0xB2u : 0xB4u;
        if (op != want) {
            if (!said2++) fprintf(stderr, "[n64] a G_RDPHALF_1 starts an RDP triangle (%08x) but the commands after it are not one: left alone\n", first);
            return;
        }
        w[n++] = rd32(q + 4);
        if (n == need) break;
        q += 8;
    }
    u32 last = q;
    RdpTri t;
    if (!n64_rdptri_decode(w, n, &t)) return;
    u32 sys = rd32(g_system), fr = ram_hi(sys) ? rd32(sys) : 0;
    if (!ram_hi(fr)) return;
    GuestFn (*look)(u32) = g_n64fix_test_lookup ? g_n64fix_test_lookup : lookup_function;
    GuestFn set_mode = look(0x80020020u), draw_reset = look(0x80020308u), draw = look(rd32(fr + 0x130));
    if (!set_mode || !draw_reset || !draw) return;
    if (!said++) fprintf(stderr, "[n64] raw RDP triangle (opcode %02x) in the display list: drawn through the emulator's triangle path (N64_RDPTRI=0 off)\n", t.cmd);

    int sizex = (s32)rd32(fr + 0x3C4B8), gcx = (s32)rd32(fr + 0x3C4BC), sizey = (s32)rd32(fr + 0x3C4C0), gcy = (s32)rd32(fr + 0x3C4C4);
    if (sizex < 2 || sizey < 2 || gcx < 2 || gcy < 2) sizex = 320, sizey = 240, gcx = 640, gcy = 480;
    double rows[40]; int nr = n64_rdptri_rows(&t, rows, 40);
    if (lg) fprintf(stderr, "[n64] rdptri %02x tile %d y %.2f %.2f %.2f x h %.2f%+.3f m %.2f%+.3f l %.2f%+.3f | rgba %.0f %.0f %.0f %.0f | stw %.1f %.1f %.1f | z %.1f | rows %d\n",
                    t.cmd, t.tile, t.yh, t.ym, t.yl, t.xh, t.dxh, t.xm, t.dxm, t.xl, t.dxl, t.v[0], t.v[1], t.v[2], t.v[3], t.v[RT_S], t.v[RT_T], t.v[RT_W], t.v[RT_Z], nr);
    if (nr >= 2) {
        u32 omh = rd32(fr + 0x90 + 4 * 5), persp = (t.cmd & 2) && (omh & 0x80000);
        double px[80], py[80], pw[80], wmax = 0;
        for (int i = 0; i < nr; i++) {
            px[2 * i] = n64_rdptri_xh(&t, rows[i]); px[2 * i + 1] = n64_rdptri_xo(&t, rows[i]);
            py[2 * i] = py[2 * i + 1] = rows[i];
            for (int k = 0; k < 2; k++) { pw[2 * i + k] = persp ? n64_rdptri_attr(&t, RT_W, px[2 * i + k], rows[i]) : 1; if (pw[2 * i + k] > wmax) wmax = pw[2 * i + k]; }
        }
        if (!(wmax > 0)) wmax = 1;

        static Ctx sv; memcpy(&sv, c, sizeof sv);
        u32 geom = rd32(fr + 0x94), tex1 = rd32(fr + 0x98), tex2 = rd32(fr + 0x9C), nmode = rd32(fr + 0x8C), etype = rd32(fr + 0x3C51C);
        u32 vp[4], pm[16]; static u8 vtx[80 * 0x1C];
        for (int i = 0; i < 4; i++) vp[i] = rd32(fr + 0xB8 + 4 * i);
        for (int i = 0; i < 16; i++) pm[i] = rd32(fr + 0x3C7A0 + 4 * i);
        for (u32 i = 0; i < sizeof vtx; i++) vtx[i] = rd8(fr + 0x358 + i);
        u32 sp = (c->r[1] - 0x1000) & ~15u, prim = sp + 0x100;
#define RT_CALL(fn, a, b, d) do { c->r[1] = sp; c->r[3] = (a); c->r[4] = (b); c->r[5] = (d); fn(c); } while (0)
        u32 ngeom = (t.cmd & 4 ? 0x202u : 0) | (t.cmd & 1 ? 1u : 0);
        u32 ntex2 = t.cmd & 2 ? 1u | (u32)t.tile << 8 | (u32)t.level << 11 : 0;
        RT_CALL(set_mode, fr, 1, ngeom);
        RT_CALL(set_mode, fr, 2, 0xFFFFFFFFu);
        RT_CALL(set_mode, fr, 3, ntex2);

        for (int i = 0; i < 16; i++) wrf(fr + 0x3C7A0 + 4 * i, 0);
        wrf(fr + 0x3C7A0 + 0, 1); wrf(fr + 0x3C7A0 + 20, 1);
        if (t.cmd & 1) { wrf(fr + 0x3C7A0 + 40, 1); wrf(fr + 0x3C7A0 + 60, 1); wr32(fr + 0x3C51C, 1); }
        else { wrf(fr + 0x3C7A0 + 44, -0.5f); wrf(fr + 0x3C7A0 + 56, -1); wr32(fr + 0x3C51C, 0); }
        wr32(fr + 0x8C, rd32(fr + 0x8C) | 0x24000000u);
        wrf(fr + 0xB8, 0); wrf(fr + 0xBC, 0); wrf(fr + 0xC0, (float)gcx); wrf(fr + 0xC4, (float)gcy);
        RT_CALL(draw_reset, fr, 0x40000 | 0x10000 | 4 | 8 | 0x20, 0);
        double tscale = 65536.0 / 65535.0 * ((omh & 0x80000) ? 1.0 : 2.0);
        for (int i = 0; i < 2 * nr; i++) {
            u32 v = fr + 0x358 + 0x1C * i;
            double W = pw[i] > wmax * 1e-3 ? pw[i] : wmax * 1e-3, e = wmax / W;
            double xn = 2 * px[i] / (sizex - 1) - 1, yn = 1 - 2 * py[i] / (sizey - 1);
            double s = 0, tt = 0;
            if (t.cmd & 2) {
                double S = n64_rdptri_attr(&t, RT_S, px[i], py[i]), T = n64_rdptri_attr(&t, RT_T, px[i], py[i]);
                if (persp) { s = S / W * 1024; tt = T / W * 1024; }
                else { s = S / 32; tt = T / 32; }
            }
            wrf(v + 0, 0); wrf(v + 4, (float)(s * tscale)); wrf(v + 8, (float)(tt * tscale));
            if (t.cmd & 1) {
                double z = n64_rdptri_attr(&t, RT_Z, px[i], py[i]) / 32768.0; z = z < 0 ? 0 : z > 1 ? 1 : z;
                wrf(v + 0xC, (float)xn); wrf(v + 0x10, (float)yn); wrf(v + 0x14, (float)(z - 1));
            } else { wrf(v + 0xC, (float)(xn * e)); wrf(v + 0x10, (float)(yn * e)); wrf(v + 0x14, (float)-e); }
            for (int k = 0; k < 4; k++) {
                double a = t.cmd & 4 ? n64_rdptri_attr(&t, RT_R + k, px[i], py[i]) : 255;
                wr8(v + 0x18 + k, (u8)(a < 0 ? 0 : a > 255 ? 255 : a + 0.5));
            }
        }
        int nc = 0;
        for (int i = 0; i + 1 < nr; i++) {
            u8 a = 2 * i, tri[6] = {a, (u8)(a + 1), (u8)(a + 3), a, (u8)(a + 3), (u8)(a + 2)};
            for (int k = 0; k < 6; k++) wr8(prim + 4 + nc + k, tri[k]);
            nc += 6;
        }
        wr32(prim, nc);
        RT_CALL(draw, fr, prim, 0);

        RT_CALL(set_mode, fr, 1, geom);
        RT_CALL(set_mode, fr, 2, tex1);
        RT_CALL(set_mode, fr, 3, tex2);
        for (int i = 0; i < 16; i++) wr32(fr + 0x3C7A0 + 4 * i, pm[i]);
        for (int i = 0; i < 4; i++) wr32(fr + 0xB8 + 4 * i, vp[i]);
        for (u32 i = 0; i < sizeof vtx; i++) wr8(fr + 0x358 + i, vtx[i]);
        wr32(fr + 0x3C51C, etype);
        wr32(fr + 0x8C, (rd32(fr + 0x8C) & ~0x2400000Eu) | (nmode & 0x2400000Eu));
        RT_CALL(draw_reset, fr, 0x40000 | 0x10000 | 4 | 8 | 0x20, 0);
#undef RT_CALL
        memcpy(c, &sv, sizeof sv);
    }
    wr32(pp, last);
}
