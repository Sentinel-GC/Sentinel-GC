






























#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static FILE *bb_f;
static FILE *af; static int ast;
static int bb_state;
static unsigned bb_last_field = 3600;

static int bb_on(void) {
    if (bb_state) return bb_state > 0;
    const char *p = getenv("BLACKBOX");
    bb_state = -1;
    if (p && *p) {
        bb_f = fopen(p, "w");
        if (bb_f) {
            bb_state = 1;
            setvbuf(bb_f, NULL, _IOFBF, 1 << 20);
            const char *n = getenv("BLACKBOX_FIELDS");
            if (n) bb_last_field = (unsigned)strtoul(n, NULL, 10);
            fprintf(bb_f, "# sentinel black box 2\n");
        }
    }
    return bb_state > 0;
}

static void bb_line(const char *sub, int n, u32 a, u32 b, u32 c, u32 d) {
    extern unsigned g_vi_fields;
    if (!bb_on()) return;
    if (g_vi_fields > bb_last_field) {
        if (bb_f) fflush(bb_f);
        bb_state = -1;
        return;
    }
    switch (n) {
    case 1: fprintf(bb_f, "%s %x\n", sub, a); break;
    case 2: fprintf(bb_f, "%s %x %x\n", sub, a, b); break;
    case 3: fprintf(bb_f, "%s %x %x %x\n", sub, a, b, c); break;
    default: fprintf(bb_f, "%s %x %x %x %x\n", sub, a, b, c, d); break;
    }
}

u32 bb_hash(const u8 *p, u32 n) {
    u32 h = 2166136261u;
    for (u32 i = 0; i < n; i++) h = (h ^ p[i]) * 16777619u;
    return h;
}

static const u8 *bb_ram(u32 a, u32 n);


static u32 bb_pins[32]; static int bb_npins = -1;
static void bb_pin_field(void) {
    if (bb_npins < 0) {
        bb_npins = 0;
        const char *e = getenv("BLACKBOX_PINS");
        for (const char *q = e; q && *q && bb_npins < 32; ) {
            bb_pins[bb_npins++] = (u32)strtoul(q, NULL, 16);
            while (*q && *q != ',') q++;
            if (*q == ',') q++;
        }
    }
    for (int i = 0; i < bb_npins; i++) {
        const u8 *p = bb_ram(bb_pins[i] & 0x01FFFFFCu, 4);
        if (p) bb_line("pin", 2, bb_pins[i], (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3], 0, 0);
    }
}


static void bb_pinset_field(unsigned field) {
    static int st; static u32 (*ps)[4]; static int n;
    if (!st) {
        st = 1;
        const char *e = getenv("BLACKBOX_PINSET");
        FILE *f = e && *e ? fopen(e, "r") : NULL;
        u32 a, b, c, z; int cap = 0; char line[128];
        while (f && fgets(line, sizeof line, f)) {
            int k = sscanf(line, "%x %x %x %x", &a, &b, &c, &z);
            if (k < 3) continue;
            if (k < 4 || (z != 1 && z != 2)) z = 4;
            if (n == cap) { cap = cap ? cap * 2 : 256; ps = realloc(ps, (size_t)cap * sizeof *ps); if (!ps) { n = 0; break; } }
            ps[n][0] = a; ps[n][1] = b; ps[n][2] = c; ps[n][3] = z; n++;
        }
        if (f) fclose(f);
    }
    for (int i = 0; i < n; i++)
        if (ps[i][0] == field) {
            u32 z = ps[i][3], v = ps[i][2];
            u8 *p = (u8 *)bb_ram(ps[i][1] & (0x01FFFFFFu & ~(z - 1)), z);
            for (u32 k = 0; p && k < z; k++) p[k] = (u8)(v >> (8 * (z - 1 - k)));
        }
}
void bb_vi(unsigned field) {
    bb_pinset_field(field);
    bb_line("vi", 1, field, 0, 0, 0);
    bb_pin_field();
    if (bb_f) fflush(bb_f);
    if (bb_f && bb_state < 0 && getenv("BLACKBOX_EXIT")) { if (af) fflush(af); _exit(0); }
}
void bb_dvd_data(u32 off, u32 len, const u8 *buf) {
    while (len) {
        u32 n = 0x8000 - (off & 0x7FFF);
        if (n > len) n = len;
        bb_line("dvd", 3, off, n, bb_hash(buf, n), 0);
        off += n; buf += n; len -= n;
    }
}
static unsigned g_vi_fields_now(void) { extern unsigned g_vi_fields; return g_vi_fields; }
static u32 bb_who(void) { extern Ctx *g_ctx; return g_ctx ? g_ctx->lr : 0; }
static void bb_line_who(const char *sub, int n, u32 a, u32 b, u32 c, u32 d) {
    extern unsigned g_vi_fields;
    if (!bb_on() || g_vi_fields > bb_last_field) { bb_line(sub, n, a, b, c, d); return; }
    if (n == 1) fprintf(bb_f, "%s %x @%x\n", sub, a, bb_who());
    else fprintf(bb_f, "%s %x %x %x %x @%x\n", sub, a, b, c, d, bb_who());
}
static const u8 *bb_ram(u32 a, u32 n) {
    a &= 0x01FFFFFFu;
    return g_mem && n && a + n <= 0x01800000u ? g_mem + a : NULL;
}
static u32 bb_axlist_size;
void bb_mail_to_dsp(u32 m) {
    bb_line_who("mail>", 1, m, 0, 0, 0);
    if (bb_axlist_size) {
        u32 n = bb_axlist_size; const u8 *p = bb_ram(m & 0x01FFFFE0u, n);
        bb_axlist_size = 0;
        if (p) bb_line("axlist", 2, n, bb_hash(p, n), 0, 0);
        return;
    }
    if ((m >> 16) == 0xBABE && (m & 0xFFFF) && (m & 0xFFFF) <= 0x4000) bb_axlist_size = m & 0xFFFF;
}
void bb_mail_from_dsp(u32 m) { bb_line("mail<", 1, m, 0, 0, 0); }
void bb_aram(u32 dir, u32 mm, u32 ar, u32 len) { bb_line_who("aram", 4, dir, mm, ar, len); }
void bb_ai(u32 addr, u32 blocks, u32 rate) {
    bb_line("ai", 3, addr, blocks, rate, 0);
    const u8 *p = bb_ram(addr & 0x01FFFFE0u, blocks * 32);
    if (!p) return;
    {

        if (!ast) { const char *e = getenv("BLACKBOX_AUDIO"); ast = e && *e && (af = fopen(e, "wb")) ? 1 : -1; }
        if (ast > 0 && bb_state > 0) fwrite(p, 1, blocks * 32, af);
    }
    int lo = 32767, hi = -32768;
    for (u32 i = 0; i + 1 < blocks * 32; i += 2) { int v = (short)(p[i] << 8 | p[i + 1]); if (v < lo) lo = v; if (v > hi) hi = v; }
    u32 span = (u32)(hi - lo), level = 0;
    while (span) { level++; span >>= 1; }
    bb_line("aiblk", 2, bb_hash(p, blocks * 32), level, 0, 0);
}
void bb_pad(int ch, u32 hi, u32 lo) {
    static u32 last_hi = 1, last_lo = 1;
    if (ch || (hi == last_hi && lo == last_lo)) return;
    last_hi = hi; last_lo = lo;
    bb_line("pad", 3, 0, hi, lo, 0);
}





static u32 bb_dsp_last[6], bb_dsp_polls[6]; static int bb_dsp_seen[6];
void bb_dsp_read(u32 reg, u32 v) {
    if (bb_state < 0) return;
    unsigned k = ((reg & 0xFFFF) - 0x5000) >> 1;
    if (k > 5) return;
    if (bb_dsp_seen[k] && bb_dsp_last[k] == v) { bb_dsp_polls[k]++; return; }
    if (!bb_on() || g_vi_fields_now() > bb_last_field) { bb_dsp_seen[k] = 1; bb_dsp_last[k] = v; return; }
    fprintf(bb_f, "dsp? %x %x %x @%x\n", reg & 0xFFFF, v, bb_dsp_polls[k], bb_who());
    bb_dsp_seen[k] = 1; bb_dsp_last[k] = v; bb_dsp_polls[k] = 0;
}
void bb_int(u32 cause) { static u32 last; if (cause != last) bb_line("int", 1, cause, 0, 0, 0); last = cause; }
void bb_card(u32 cmd, u32 page) { bb_line("card", 2, cmd, page, 0, 0); }


static u32 gfx_draws, gfx_verts, gfx_hash = 2166136261u;
void bb_gfx_draw(u32 prim, u32 vat, u32 n) {
    if (bb_state < 0 || !n) return;
    gfx_draws++; gfx_verts += n; gfx_hash = (gfx_hash ^ (prim << 24 | vat << 16 | (n & 0xFFFF))) * 16777619u;
}
void bb_xfb(u32 addr, u32 w, u32 h) {
    bb_line("xfb", 3, addr, w, h, 0);
    bb_line("gfx", 3, gfx_draws, gfx_verts, gfx_hash, 0);
    gfx_draws = gfx_verts = 0; gfx_hash = 2166136261u;
}

static struct { u32 addr; u16 running; } bb_voices[512];
void bb_voice(u32 a, unsigned running, unsigned fmt, u32 cur, u32 ratio) {
    unsigned k = (a >> 5) & 511;
    int was = bb_voices[k].addr == a && bb_voices[k].running == 1;
    bb_voices[k].addr = a; bb_voices[k].running = (u16)running;
    if (running == 1 && !was) bb_line("voice", 3, fmt, cur, ratio, 0);
}
void bb_close(void) { if (bb_f) { fflush(bb_f); fclose(bb_f); bb_f = NULL; } if (af) { fflush(af); fclose(af); af = NULL; } }
