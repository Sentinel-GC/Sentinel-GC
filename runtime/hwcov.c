







#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>

static const char *path;
static int on = -1;
static struct { unsigned long long n; u32 bits; } bp[256], cp[256], xf[0x1100], mm[0x4000], prim[32];

static int enabled(void) {
    if (on < 0) { path = getenv("HWCOV"); on = path != NULL; if (on) { void hwcov_dump(void); atexit(hwcov_dump); } }
    return on;
}
static void hwwatch(int unit, u32 reg, u32 val);




static const u32 hw_care_bp[8] = {
    0x00000001u | 0xFFFF0000u, 0, 0x0000000Eu | 0x00040000u, 0, 0, 0, 0, 0x00000100u | 0x00020000u | 0x00200000u };
static int hw_fast = -1;
static inline int hw_cares(int unit, u32 reg) {
    switch (unit) {
    case 0: reg &= 0xFF; return hw_care_bp[reg >> 5] >> (reg & 31) & 1;
    case 2: return reg == 0x1012 || reg - 0x1050u < 8;
    case 3: return (reg & 0xFFFC) == 0x0000;
    default: return 0;
    }
}
void hwcov(int unit, u32 reg, u32 val) {
    if (__builtin_expect(hw_fast > 0, 1) && !hw_cares(unit, reg)) return;
    if (hw_fast < 0) { const char *e = getenv("POLL_FAST"); hw_fast = !(e && atoi(e) == 0) && !enabled(); }
    hwwatch(unit, reg, val);
    if (!enabled()) return;
    switch (unit) {
    case 0: reg &= 0xFF; bp[reg].n++; bp[reg].bits |= val; break;
    case 1: reg &= 0xFF; cp[reg].n++; cp[reg].bits |= val; break;
    case 2: if (reg < 0x1100) { xf[reg].n++; xf[reg].bits |= val; } break;
    case 3: reg = (reg & 0xFFFF) >> 2; mm[reg].n++; mm[reg].bits |= val; break;
    case 4: reg = (reg >> 3) & 31; prim[reg].n++; prim[reg].bits |= val; break;
    }
}
static void put(FILE *f, const char *name, int n, int step, void *arr, int stride) {
    fprintf(f, " \"%s\": {", name);
    int first = 1;
    for (int i = 0; i < n; i++) {
        struct { unsigned long long n; u32 bits; } *e = (void *)((char *)arr + (size_t)i * stride);
        if (!e->n) continue;
        fprintf(f, "%s\"%x\": [%llu, %u]", first ? "" : ", ", i * step, e->n, e->bits);
        first = 0;
    }
    fprintf(f, "}");
}
void hwcov_dump(void) {
    static int done;
    if (!enabled() || done) return;
    done = 1;
    FILE *f = fopen(path, "w");
    if (!f) { fprintf(stderr, "[hwcov] cannot write %s\n", path); return; }
    fprintf(f, "{\n");
    put(f, "bp", 256, 1, bp, sizeof bp[0]); fprintf(f, ",\n");
    put(f, "cp", 256, 1, cp, sizeof cp[0]); fprintf(f, ",\n");
    put(f, "xf", 0x1100, 1, xf, sizeof xf[0]); fprintf(f, ",\n");
    put(f, "mmio", 0x4000, 4, mm, sizeof mm[0]); fprintf(f, ",\n");
    put(f, "prim", 32, 8, prim, sizeof prim[0]); fprintf(f, "\n}\n");
    fclose(f);
    fprintf(stderr, "[hwcov] hardware coverage written to %s\n", path);
}

#define NUNIMPL 64
static const char *ukeys[NUNIMPL]; static unsigned long long ucount[NUNIMPL]; static int nu;
void unimpl(const char *key, const char *fmt, ...) {
    for (int i = 0; i < nu; i++) if (ukeys[i] == key || !strcmp(ukeys[i], key)) { ucount[i]++; return; }
    if (nu < NUNIMPL) { ukeys[nu] = key; ucount[nu++] = 1; }
    char m[256]; va_list ap; va_start(ap, fmt); vsnprintf(m, sizeof m, fmt, ap); va_end(ap);
    fprintf(stderr, "[unimpl] %s: %s (not emulated; reported once)\n", key, m);
}

int unimpl_seen(const char *key) { for (int i = 0; i < nu; i++) if (!strcmp(ukeys[i], key)) return 1; return 0; }

static const char *nkeys[NUNIMPL]; static int nn;
void hwnote(const char *key, const char *fmt, ...) {
    for (int i = 0; i < nn; i++) if (nkeys[i] == key || !strcmp(nkeys[i], key)) return;
    if (nn < NUNIMPL) nkeys[nn++] = key;
    char m[256]; va_list ap; va_start(ap, fmt); vsnprintf(m, sizeof m, fmt, ap); va_end(ap);
    fprintf(stderr, "[hwnote] %s: %s (minor, not emulated; reported once)\n", key, m);
}
int hwnote_seen(const char *key) { for (int i = 0; i < nn; i++) if (!strcmp(nkeys[i], key)) return 1; return 0; }





static const char *okeys[NUNIMPL]; static int no_;
void hwon(const char *key, const char *fmt, ...) {
    for (int i = 0; i < no_; i++) if (okeys[i] == key || !strcmp(okeys[i], key)) return;
    if (no_ < NUNIMPL) okeys[no_++] = key;
    char m[256]; va_list ap; va_start(ap, fmt); vsnprintf(m, sizeof m, fmt, ap); va_end(ap);
    fprintf(stderr, "[hwon] %s: %s (switched on, not emulated - no effect so far; reported once)\n", key, m);
}
int hwon_seen(const char *key) { for (int i = 0; i < no_; i++) if (!strcmp(okeys[i], key)) return 1; return 0; }

static u32 hwcov_lr(void) { extern Ctx *g_ctx; return g_ctx ? g_ctx->lr : 0; }

void hwcov_pe_read(u32 off) {





    if (off >= 0x1010 && off <= 0x1014)
        unimpl("bounding box", "the game read the GPU's bounding box (PE %04x, from code at %08x) - not emulated: it gets 0 "
               "(used e.g. to measure how much of something is on screen)", off, hwcov_lr());
    else if (off >= 0x1018 && off <= 0x102C)
        hwnote("pixel counters", "the game read the GPU's pixel counters (PE %04x, from code at %08x): they stay 0 "
               "(performance figures for a debug display)", off, hwcov_lr());
}








static u32 xf_dualtex, xf_post[8] = {0x3D, 0x3D, 0x3D, 0x3D, 0x3D, 0x3D, 0x3D, 0x3D};
static void post_check(void) {
    return;
    if (!(xf_dualtex & 1)) return;
    for (int i = 0; i < 8; i++)
        if ((xf_post[i] & 0x13F) != 0x3D) {
            unimpl("texture post-transform", "texture coordinate %d uses post-transform matrix %u%s (XF %04x = %x): "
                   "not applied - scrolling, projected or environment-mapped textures may be misplaced", i,
                   (xf_post[i] & 0x3F) + 64, (xf_post[i] & 0x100) ? " with normalize" : "", 0x1050 + i, xf_post[i]);
            return;
        }
}



static const struct { const char *name, *status; } gxfeat_tab[] = {
    {"z-freeze (co-planar decals/shadows)", "emulated v1.43p"},  {"constant destination alpha", "emulated"},
    {"z textures", "emulated"},                             {"screen copies to textures (EFB copy)", "emulated"},
    {"indirect textures", "emulated v1.43m"},                     {"texture post-transform", "emulated v1.43t"},
    {"GX FIFO breakpoint", "emulated"},                    {"fog", "emulated"},
    {"multisampling", "drawn without"},                           {"indirect texture LOD", "full detail only"},
    {"fog range adjustment", "emulated v1.44c"},              {"lines / points", "emulated v1.44c"},
    {"pictures the CPU writes into the XFB (videos)", "emulated v1.73"}, {"the CPU reads the screen / depth (EFB peek)", "emulated v1.73"},
    {"the console's text font (IPL ROM)", "Sentinel's own font v1.73"}, {"texture coordinates in texels (setup-unit scale)", "emulated v1.73"},
    {"pixel logic operations (OR / AND / XOR ... instead of blending)", "emulated v2.01o"},
    {"line / point texture-coordinate offsets", "emulated v2.01q"},
};
#define GXF_LOGICOP 16
#define GXF_LPTEXOFF 17
static volatile u32 gxfeat_bits;
static void gxfeat(int i) { gxfeat_bits |= 1u << i; }
void hwcov_gxfeat(int i) { gxfeat(i); }
int hwcov_gxfeat_seen(int i) { return (int)(gxfeat_bits >> i & 1); }
void gxfeat_print(void) {
    if (no_) {
        fprintf(stderr, "\n[stats] switched on but not emulated (no effect so far):");
        for (int i = 0; i < no_; i++) fprintf(stderr, "%s %s%s", i ? ";" : "", okeys[i],
                                              unimpl_seen(okeys[i]) || hwnote_seen(okeys[i]) ? " (later needed - see [unimpl]/[hwnote])" : "");
    }
    if (!gxfeat_bits) return;
    fprintf(stderr, "\n[stats] graphics features used:");
    int first = 1;
    for (unsigned i = 0; i < sizeof gxfeat_tab / sizeof *gxfeat_tab; i++)
        if (gxfeat_bits >> i & 1) { fprintf(stderr, "%s %s (%s)", first ? "" : ";", gxfeat_tab[i].name, gxfeat_tab[i].status); first = 0; }
}
static void hwwatch(int unit, u32 reg, u32 val) {
    if (unit == 0) {
        if (reg == 0x00 && (val >> 19 & 1)) gxfeat(0);
        else if (reg == 0x00 && (val >> 9 & 1)) gxfeat(8);
        else if (reg == 0x42 && (val >> 8 & 1)) gxfeat(1);
        else if (reg == 0xF5 && (val & 3)) gxfeat(2);
        else if (reg == 0x52 && !(val >> 14 & 1)) gxfeat(3);
        else if (reg >= 0x10 && reg <= 0x1F && (val >> 9 & 0xF)) { gxfeat(4); if (val >> 19 & 1) gxfeat(9); }
        else if (reg == 0xF1 && (val >> 21 & 7)) gxfeat(7);
        else if (reg == 0xE8 && (val >> 10 & 1)) gxfeat(10);
    } else if (unit == 2 && reg == 0x1012 && (val & 1)) gxfeat(5);
    else if (unit == 3 && (reg & 0xFFFC) == 0x0000 && (val & 2)) gxfeat(6);
    switch (unit) {
    case 0:


        if (reg >= 0x10 && reg <= 0x1F && (val >> 19 & 1))
            hwnote("indirect texture LOD", "TEV stage %u takes its texture detail level from the indirect coordinate (BP %02x "
                   "= %06x): drawn at full detail", reg - 0x10, reg, val);
        else if (reg == 0x00 && (val >> 9 & 1))
            hwnote("multisampling", "anti-aliased rendering switched on (BP 00 = %06x bit 9): drawn without multisampling",
                   val);


        else if (reg == 0x41) {
            if (val & 2) {
                u32 op = (val >> 12) & 15;
                if (!(val & 1) && op != 3)
                    gxfeat(GXF_LOGICOP);
                else hwon("logic op", "logic operations enabled (BP 41 = %06x) but %s", val, (val & 1) ? "blending takes priority"
                          : "set to COPY = normal drawing");
            }
            if (val & 4) {
                extern u32 g_bp[256];
                u32 pf = g_bp[0x43] & 7;
                if (pf == 1 || pf == 2) hwnote("dither", "dithering on a reduced-colour screen (format %u): drawn without it", pf);

            }
        }
        else if (reg == 0x43 && ((val & 7) == 1 || (val & 7) == 2))
            hwnote("reduced-colour screen", "the game draws into a %s screen (BP 43 = %06x): drawn at full colour (smoother "
                   "gradients than on the console; no colour banding)", (val & 7) == 1 ? "6-bit-per-channel (RGBA6)" :
                   "16-bit (RGB565, used with anti-aliasing)", val);

        break;
    case 2:
        if (reg == 0x1012) { xf_dualtex = val; post_check(); }
        else if (reg >= 0x1050 && reg <= 0x1057) { xf_post[reg - 0x1050] = val; post_check(); }
        break;
    case 3:
        if ((reg & 0xFFFC) == 0x0000 && (val & 0xFFC0))
            unimpl("CP control", "CP control register bits %04x (0xCC000002 = %04x) are not emulated", val & 0xFFC0, val & 0xFFFF);
        break;
    }
}
