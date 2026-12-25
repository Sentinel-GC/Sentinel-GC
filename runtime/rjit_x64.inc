














#if defined(__x86_64__) || defined(_M_X64)
#define RJ_X64 1
#include <stddef.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <sys/mman.h>
#endif




#if defined(_WIN32) || defined(RJIT_MSABI_TEST)
#define RJ_W64 1
#endif
#ifdef RJIT_MSABI_TEST
#define MSA __attribute__((ms_abi))
static MSA void rj_exec_w(Ctx *c, u32 pc, u32 w) { rj_exec(c, pc, w); }
static MSA int rj_call_w(Ctx *c, u32 tg, u32 ret) { return rj_call(c, tg, ret); }
static MSA u32 rjit_blr_w(Ctx *c, u32 pc) { return rjit_blr(c, pc); }
static MSA void rj_irqchk2_w(Ctx *c) { rj_irqchk2(c); }
static MSA u64 rj_s2d_w(u32 b) { return rj_s2d(b); }
static MSA u32 rj_d2s_w(u64 b) { return rj_d2s(b); }
static MSA u64 rj_rd64_w(u32 a) { return rj_rd64(a); }
static MSA void rj_wr64_w(u32 a, u64 v) { rj_wr64(a, v); }
static MSA u32 rj_rd32_w(u32 a) { return rj_rd32(a); }
static MSA u32 rj_rd16_w(u32 a) { return rj_rd16(a); }
static MSA u32 rj_rd8_w(u32 a) { return rj_rd8(a); }
static MSA void rj_wr32_w(u32 a, u32 v) { rj_wr32(a, v); }
static MSA void rj_wr16_w(u32 a, u32 v) { rj_wr16(a, v); }
static MSA void rj_wr8_w(u32 a, u32 v) { rj_wr8(a, v); }
#define HF(f) ((const void *)f##_w)
#else
#define HF(f) ((const void *)f)
#endif

typedef struct { u8 *p; u32 n, cap; int bad; } XB;
static void xb1(XB *x, u32 b) { if (x->n < x->cap) x->p[x->n] = (u8)b; else x->bad = 1; x->n++; }
static void xb4(XB *x, u32 v) { xb1(x, v); xb1(x, v >> 8); xb1(x, v >> 16); xb1(x, v >> 24); }
static void xb8(XB *x, unsigned long long v) { xb4(x, (u32)v); xb4(x, (u32)(v >> 32)); }

enum { XAX, XCX, XDX, XBX, XSP, XBP, XSI, XDI, X8, X9, X10, X11, X12, X13, X14, X15 };
#define OFF_R(n) ((u32)offsetof(Ctx, r) + 4u * (u32)(n))
#define OFF_CR(f) ((u32)offsetof(Ctx, cr) + (u32)(f))
#define OFF_LR ((u32)offsetof(Ctx, lr))
#define OFF_CTR ((u32)offsetof(Ctx, ctr))
#define OFF_SO ((u32)offsetof(Ctx, xer_so))
#define OFF_CA ((u32)offsetof(Ctx, xer_ca))


static void rex(XB *x, int w, int r, int b, int force) {
    u32 v = 0x40 | (w ? 8 : 0) | (r >= 8 ? 4 : 0) | (b >= 8 ? 1 : 0);
    if (v != 0x40 || force) xb1(x, v);
}

static void m_rbx(XB *x, int reg, u32 disp) { xb1(x, 0x80 | ((reg & 7) << 3) | 3); xb4(x, disp); }




static int g_hreg[32];
static int g_rj_fbstat = -1; static unsigned g_rj_fb[4096];
static int cached(u32 d) { return d < 128 && !(d & 3) && g_hreg[d >> 2] >= 0 ? g_hreg[d >> 2] : -1; }

static void op_rm(XB *x, u32 opc, int r, u32 d) {
    int h = cached(d);
    if (h >= 0) { if (opc == 0x8B && h == r) return; rex(x, 0, r, h, 0); xb1(x, opc); xb1(x, 0xC0 | ((r & 7) << 3) | (h & 7)); return; }
    rex(x, 0, r, 0, 0); xb1(x, opc); m_rbx(x, r, d);
}
#define LD(x, r, d) op_rm(x, 0x8B, r, d)
static void ST(XB *x, u32 d, int r) {
    int h = cached(d);
    if (h >= 0) { if (h != r) { rex(x, 0, r, h, 0); xb1(x, 0x89); xb1(x, 0xC0 | ((r & 7) << 3) | (h & 7)); } return; }
    rex(x, 0, r, 0, 0); xb1(x, 0x89); m_rbx(x, r, d);
}
static void LDB(XB *x, int r, u32 d) { rex(x, 0, r, 0, 0); xb1(x, 0x0F); xb1(x, 0xB6); m_rbx(x, r, d); }
static void ST8(XB *x, u32 d, int r) { rex(x, 0, r, 0, r >= 4); xb1(x, 0x88); m_rbx(x, r, d); }
static void mov_ri(XB *x, int r, u32 imm);
static void ST_IMM(XB *x, u32 d, u32 imm) { int h = cached(d); if (h >= 0) { mov_ri(x, h, imm); return; } xb1(x, 0xC7); m_rbx(x, 0, d); xb4(x, imm); }

static void op_rr(XB *x, u32 opc, int dst, int src) { rex(x, 0, src, dst, 0); xb1(x, opc); xb1(x, 0xC0 | ((src & 7) << 3) | (dst & 7)); }

static void op_ri(XB *x, int ext, int r, u32 imm) { rex(x, 0, 0, r, 0); xb1(x, 0x81); xb1(x, 0xC0 | (ext << 3) | (r & 7)); xb4(x, imm); }
static void mov_ri(XB *x, int r, u32 imm) { rex(x, 0, 0, r, 0); xb1(x, 0xB8 + (r & 7)); xb4(x, imm); }
static void test_ri(XB *x, int r, u32 imm) { rex(x, 0, 0, r, 0); xb1(x, 0xF7); xb1(x, 0xC0 | (r & 7)); xb4(x, imm); }

static void sh_ri(XB *x, int ext, int r, int n) { rex(x, 0, 0, r, 0); xb1(x, 0xC1); xb1(x, 0xC0 | (ext << 3) | (r & 7)); xb1(x, (u32)n & 31); }
static void sh_rcl(XB *x, int ext, int r) { rex(x, 0, 0, r, 0); xb1(x, 0xD3); xb1(x, 0xC0 | (ext << 3) | (r & 7)); }
static void unop(XB *x, int ext, int r) { rex(x, 0, 0, r, 0); xb1(x, 0xF7); xb1(x, 0xC0 | (ext << 3) | (r & 7)); }
static void bswap(XB *x, int r) { rex(x, 0, 0, r, 0); xb1(x, 0x0F); xb1(x, 0xC8 + (r & 7)); }
static void setcc(XB *x, int cc, int r) { rex(x, 0, 0, r, r >= 4); xb1(x, 0x0F); xb1(x, 0x90 + cc); xb1(x, 0xC0 | (r & 7)); }
static void movzx8(XB *x, int dst, int src) { rex(x, 0, dst, src, src >= 4); xb1(x, 0x0F); xb1(x, 0xB6); xb1(x, 0xC0 | ((dst & 7) << 3) | (src & 7)); }

static void mem_r15(XB *x, int kind, int r) {
    if (kind == 4) xb1(x, 0x66);
    rex(x, 0, r, X15, kind == 5 && r >= 4);
    switch (kind) {
    case 0: xb1(x, 0x8B); break;
    case 1: xb1(x, 0x0F); xb1(x, 0xB7); break;
    case 2: xb1(x, 0x0F); xb1(x, 0xB6); break;
    case 3: case 4: xb1(x, 0x89); break;
    default: xb1(x, 0x88); break;
    }
    xb1(x, 0x04 | ((r & 7) << 3)); xb1(x, 0x0F);
}
static u32 jcc(XB *x, int cc) { xb1(x, 0x0F); xb1(x, 0x80 + cc); xb4(x, 0); return x->n - 4; }
static u32 jmp(XB *x) { xb1(x, 0xE9); xb4(x, 0); return x->n - 4; }
static void patch(XB *x, u32 slot, u32 to) { u32 rel = to - (slot + 4); if (slot + 4 <= x->cap) memcpy(x->p + slot, &rel, 4); }
enum { CC_B = 2, CC_AE = 3, CC_E = 4, CC_NE = 5, CC_L = 0xC, CC_G = 0xF };


#if RJ_W64
static const int ARG[3] = {XCX, XDX, X8};
#else
static const int ARG[3] = {XDI, XSI, XDX};
#endif
static void arg_ctx(XB *x, int i) { rex(x, 1, XBX, ARG[i], 0); xb1(x, 0x89); xb1(x, 0xC0 | ((XBX & 7) << 3) | (ARG[i] & 7)); }
static void arg_r(XB *x, int i, int r) { if (r != ARG[i]) op_rr(x, 0x89, ARG[i], r); }
static void sync_out(XB *x) { for (int g = 0; g < 32; g++) if (g_hreg[g] >= 0) { int h = g_hreg[g]; rex(x, 0, h, 0, 0); xb1(x, 0x89); m_rbx(x, h, OFF_R(g)); } }
static void sync_in(XB *x) { for (int g = 0; g < 32; g++) if (g_hreg[g] >= 0) { int h = g_hreg[g]; rex(x, 0, h, 0, 0); xb1(x, 0x8B); m_rbx(x, h, OFF_R(g)); } }
static void call_abs(XB *x, const void *fn) {
    rex(x, 1, 0, XAX, 0); xb1(x, 0xB8); xb8(x, (unsigned long long)(uintptr_t)fn);
    xb1(x, 0xFF); xb1(x, 0xD0);
}

static void call_g(XB *x, const void *fn) { sync_out(x); call_abs(x, fn); sync_in(x); }


static void cr_from_flags(XB *x, int f, int sgn) {
    setcc(x, sgn ? CC_L : CC_B, X8); setcc(x, sgn ? CC_G : 7  , X9); setcc(x, CC_E, X10);
    movzx8(x, X8, X8); movzx8(x, X9, X9); movzx8(x, X10, X10);
    sh_ri(x, 4, X8, 3); sh_ri(x, 4, X9, 2); sh_ri(x, 4, X10, 1);
    op_rr(x, 0x09, X8, X9); op_rr(x, 0x09, X8, X10);
    LD(x, X9, OFF_SO); op_ri(x, 4, X9, 1); op_rr(x, 0x09, X8, X9);
    ST8(x, OFF_CR(f), X8);
}
static void cr0_of(XB *x, int r) { op_rr(x, 0x85, r, r); cr_from_flags(x, 0, 1); }


static void ld_mem(XB *x, int lg) {
    op_rr(x, 0x89, XDX, XCX); op_ri(x, 4, XDX, 0x3E000000u | ((1u << lg) - 1u));
    u32 s1 = jcc(x, CC_NE);
    op_rr(x, 0x89, XDX, XCX); sh_ri(x, 5, XDX, 30); op_ri(x, 7, XDX, 1);
    u32 s2 = jcc(x, CC_E);
    op_ri(x, 4, XCX, 0x01FFFFFFu);
    mem_r15(x, lg == 2 ? 0 : lg == 1 ? 1 : 2, XAX);
    if (lg == 2) bswap(x, XAX);
    if (lg == 1) { xb1(x, 0x66); xb1(x, 0xC1); xb1(x, 0xC0); xb1(x, 8); }
    u32 sd = jmp(x);
    patch(x, s1, x->n); patch(x, s2, x->n);
    arg_r(x, 0, XCX);
    call_abs(x, lg == 2 ? HF(rj_rd32) : lg == 1 ? HF(rj_rd16) : HF(rj_rd8));
    patch(x, sd, x->n);
}

static void st_mem(XB *x, int lg) {
    op_rr(x, 0x89, XDX, XCX); op_ri(x, 4, XDX, 0x3E000000u | ((1u << lg) - 1u));
    u32 s1 = jcc(x, CC_NE);
    op_rr(x, 0x89, XDX, XCX); sh_ri(x, 5, XDX, 30); op_ri(x, 7, XDX, 1);
    u32 s2 = jcc(x, CC_E);
    op_ri(x, 4, XCX, 0x01FFFFFFu);
    op_rr(x, 0x89, XDX, XAX);
    if (lg == 2) bswap(x, XDX);
    if (lg == 1) { xb1(x, 0x66); xb1(x, 0xC1); xb1(x, 0xC2); xb1(x, 8); }
    mem_r15(x, lg == 2 ? 3 : lg == 1 ? 4 : 5, XDX);
    u32 sd = jmp(x);
    patch(x, s1, x->n); patch(x, s2, x->n);
#if RJ_W64
    op_rr(x, 0x89, XDX, XAX);
#else
    op_rr(x, 0x89, XSI, XAX); op_rr(x, 0x89, XDI, XCX);
#endif
    call_abs(x, lg == 2 ? HF(rj_wr32) : lg == 1 ? HF(rj_wr16) : HF(rj_wr8));
    patch(x, sd, x->n);
}

static void ea_d(XB *x, int ra, u32 si) { if (ra) { LD(x, XCX, OFF_R(ra)); if (si) op_ri(x, 0, XCX, si); } else mov_ri(x, XCX, si); }
static void ea_x(XB *x, int ra, int rb) { LD(x, XCX, OFF_R(rb)); if (ra) op_rm(x, 0x03, XCX, OFF_R(ra)); }


static int x64_insn(XB *x, u32 w) {
    int op = w >> 26, rd = (w >> 21) & 31, ra = (w >> 16) & 31, rb = (w >> 11) & 31, rc = w & 1;
    u32 si = (u32)(s32)(s16)(w & 0xFFFF), ui = w & 0xFFFF;
    switch (op) {
    case 14: case 15: { u32 imm = op == 14 ? si : ui << 16;
        if (ra) { LD(x, XAX, OFF_R(ra)); if (imm) op_ri(x, 0, XAX, imm); ST(x, OFF_R(rd), XAX); } else ST_IMM(x, OFF_R(rd), imm);
        return 1; }
    case 24: case 25: case 26: case 27: case 28: case 29: {
        u32 imm = (op & 1) ? ui << 16 : ui; int ext = op < 26 ? 1 : op < 28 ? 6 : 4;
        LD(x, XAX, OFF_R(rd)); if (imm || ext == 4) op_ri(x, ext, XAX, imm); ST(x, OFF_R(ra), XAX);
        if (op >= 28) cr0_of(x, XAX);
        return 1; }
    case 23: {
        u32 m = mask32((w >> 6) & 31, (w >> 1) & 31);
        LD(x, XAX, OFF_R(rd)); LD(x, XCX, OFF_R(rb)); sh_rcl(x, 0, XAX); op_ri(x, 4, XAX, m);
        ST(x, OFF_R(ra), XAX); if (rc) cr0_of(x, XAX); return 1; }
    case 19: {
        int xo = (w >> 1) & 0x3FF;
        if (xo == 150) return 1;
        if (xo == 0) { LDB(x, XAX, OFF_CR(ra >> 2)); ST8(x, OFF_CR(rd >> 2), XAX); return 1; }
        int nb = 0, op2, inv = 0;
        switch (xo) {
        case 257: op2 = 0x21; break; case 129: op2 = 0x21; nb = 1; break; case 289: op2 = 0x31; inv = 1; break;
        case 225: op2 = 0x21; inv = 1; break; case 33: op2 = 0x09; inv = 1; break; case 449: op2 = 0x09; break;
        case 417: op2 = 0x09; nb = 1; break; case 193: op2 = 0x31; break;
        default: return 0;
        }
        LDB(x, XAX, OFF_CR(ra >> 2)); if (3 - (ra & 3)) sh_ri(x, 5, XAX, 3 - (ra & 3));
        LDB(x, XCX, OFF_CR(rb >> 2)); if (3 - (rb & 3)) sh_ri(x, 5, XCX, 3 - (rb & 3));
        if (nb) op_ri(x, 6, XCX, 1);
        op_rr(x, (u32)op2, XAX, XCX); if (inv) op_ri(x, 6, XAX, 1); op_ri(x, 4, XAX, 1);
        int sh = 3 - (rd & 3); if (sh) sh_ri(x, 4, XAX, sh);
        LDB(x, XDX, OFF_CR(rd >> 2)); op_ri(x, 4, XDX, ~(1u << sh) & 0xFF); op_rr(x, 0x09, XDX, XAX); ST8(x, OFF_CR(rd >> 2), XDX);
        return 1; }
    case 8: LD(x, XAX, OFF_R(ra)); unop(x, 2, XAX); xb1(x, 0xF9); op_ri(x, 2, XAX, si);
        setcc(x, CC_B, X11); movzx8(x, X11, X11); ST(x, OFF_CA, X11); ST(x, OFF_R(rd), XAX); return 1;
    case 7: LD(x, XAX, OFF_R(ra)); rex(x, 0, XAX, XAX, 0); xb1(x, 0x69); xb1(x, 0xC0); xb4(x, si); ST(x, OFF_R(rd), XAX); return 1;
    case 10: LD(x, XAX, OFF_R(ra)); op_ri(x, 7, XAX, ui); cr_from_flags(x, rd >> 2, 0); return 1;
    case 11: LD(x, XAX, OFF_R(ra)); op_ri(x, 7, XAX, si); cr_from_flags(x, rd >> 2, 1); return 1;
    case 12: case 13:
        LD(x, XAX, OFF_R(ra)); op_ri(x, 0, XAX, si); setcc(x, CC_B, X11); movzx8(x, X11, X11); ST(x, OFF_CA, X11); ST(x, OFF_R(rd), XAX);
        if (op == 13) cr0_of(x, XAX);
        return 1;
    case 21: case 20: {
        int sh = rb, mb = (w >> 6) & 31, me = (w >> 1) & 31; u32 m = mask32(mb, me);
        LD(x, XAX, OFF_R(rd)); if (sh) sh_ri(x, 0, XAX, sh); op_ri(x, 4, XAX, m);
        if (op == 20) { LD(x, XCX, OFF_R(ra)); op_ri(x, 4, XCX, ~m); op_rr(x, 0x09, XAX, XCX); }
        ST(x, OFF_R(ra), XAX); if (rc) cr0_of(x, XAX);
        return 1; }
    case 32: case 34: case 40: case 42:
        ea_d(x, ra, si); ld_mem(x, op == 32 ? 2 : op == 34 ? 0 : 1);
        if (op == 42) { xb1(x, 0x0F); xb1(x, 0xBF); xb1(x, 0xC0); }
        ST(x, OFF_R(rd), XAX); return 1;
    case 33:
        if (!ra || ra == rd) return 0;
        ea_d(x, ra, si); ST(x, OFF_R(ra), XCX);
        ld_mem(x, 2); ST(x, OFF_R(rd), XAX); return 1;
    case 36: case 38: case 44: case 37:
        if (op == 37 && !ra) return 0;
        ea_d(x, ra, si);
        if (op == 37) { LD(x, XAX, OFF_R(rd)); ST(x, OFF_R(ra), XCX); }
        else LD(x, XAX, OFF_R(rd));
        st_mem(x, op == 36 || op == 37 ? 2 : op == 38 ? 0 : 1); return 1;
    case 59: case 63: {
        int frc = (w >> 6) & 31, xo5 = (w >> 1) & 31, xo = (w >> 1) & 0x3FF;
        u32 fa = (u32)offsetof(Ctx, f) + 8u * (u32)ra, fb = (u32)offsetof(Ctx, f) + 8u * (u32)rb, fc = (u32)offsetof(Ctx, f) + 8u * (u32)frc;
        u32 fd = (u32)offsetof(Ctx, f) + 8u * (u32)rd, pd = (u32)offsetof(Ctx, ps1) + 8u * (u32)rd;
        if (rc) return 0;
#define SSE(pfx, opc, xr, d) do { xb1(x, pfx); xb1(x, 0x0F); xb1(x, opc); m_rbx(x, xr, d); } while (0)
        int ar = xo5 == 18 || xo5 == 20 || xo5 == 21 || xo5 == 25;
        if (ar && !(op == 63 && xo5 == 25 && 0)) {
            SSE(0xF2, 0x10, 0, fa);
            if (xo5 == 25) {
                if (op == 59) {
                    rex(x, 1, XAX, 0, 0); xb1(x, 0x8B); m_rbx(x, XAX, fc);
                    xb1(x, 0x48); xb1(x, 0x89); xb1(x, 0xC2);
                    xb1(x, 0x48); xb1(x, 0xB9); xb8(x, 0xFFFFFFFFF8000000ull);
                    xb1(x, 0x48); xb1(x, 0x21); xb1(x, 0xC8);
                    xb1(x, 0x48); xb1(x, 0x81); xb1(x, 0xE2); xb4(x, 0x08000000u);
                    xb1(x, 0x48); xb1(x, 0x01); xb1(x, 0xD0);
                    xb1(x, 0x66); xb1(x, 0x48); xb1(x, 0x0F); xb1(x, 0x6E); xb1(x, 0xC8);
                    xb1(x, 0xF2); xb1(x, 0x0F); xb1(x, 0x59); xb1(x, 0xC1);
                } else SSE(0xF2, 0x59, 0, fc);
            } else SSE(0xF2, xo5 == 18 ? 0x5E : xo5 == 20 ? 0x5C : 0x58, 0, fb);
            if (op == 59) { xb1(x, 0xF2); xb1(x, 0x0F); xb1(x, 0x5A); xb1(x, 0xC0); xb1(x, 0xF3); xb1(x, 0x0F); xb1(x, 0x5A); xb1(x, 0xC0); }
            SSE(0xF2, 0x11, 0, fd);
            if (op == 59) SSE(0xF2, 0x11, 0, pd);
            return 1;
        }



        if (op == 63 && xo == 12) {
            SSE(0xF2, 0x10, 0, fb);
            xb1(x, 0xF2); xb1(x, 0x0F); xb1(x, 0x5A); xb1(x, 0xC0); xb1(x, 0xF3); xb1(x, 0x0F); xb1(x, 0x5A); xb1(x, 0xC0);
            SSE(0xF2, 0x11, 0, fd); SSE(0xF2, 0x11, 0, pd);
            return 1;
        }
        if (op == 63 && xo5 == 23) {
            SSE(0xF2, 0x10, 0, fa); xb1(x, 0x66); xb1(x, 0x0F); xb1(x, 0x57); xb1(x, 0xC9);
            xb1(x, 0x66); xb1(x, 0x0F); xb1(x, 0x2E); xb1(x, 0xC1);
            rex(x, 1, XAX, 0, 0); xb1(x, 0x8B); m_rbx(x, XAX, fb); u32 lt = jcc(x, CC_B);
            rex(x, 1, XAX, 0, 0); xb1(x, 0x8B); m_rbx(x, XAX, fc); patch(x, lt, x->n);
            rex(x, 1, XAX, 0, 0); xb1(x, 0x89); m_rbx(x, XAX, fd);
            return 1;
        }
        if (op == 63 && (xo == 72 || xo == 40 || xo == 264 || xo == 136)) {
            rex(x, 1, XAX, 0, 0); xb1(x, 0x8B); m_rbx(x, XAX, fb);
            if (xo != 72) { xb1(x, 0x48); xb1(x, 0x0F); xb1(x, 0xBA); xb1(x, xo == 40 ? 0xF8 : xo == 264 ? 0xF0 : 0xE8); xb1(x, 63); }
            rex(x, 1, XAX, 0, 0); xb1(x, 0x89); m_rbx(x, XAX, fd);
            return 1;
        }
        if (op == 63 && (xo == 0 || xo == 32)) {
            SSE(0xF2, 0x10, 0, fa);
            xb1(x, 0x66); xb1(x, 0x0F); xb1(x, 0x2E); m_rbx(x, 0, fb);
            mov_ri(x, X8, 1); u32 un = jcc(x, 0xA  );
            mov_ri(x, X8, 8); u32 lt = jcc(x, CC_B);
            mov_ri(x, X8, 4); u32 gt = jcc(x, 7  );
            mov_ri(x, X8, 2);
            patch(x, un, x->n); patch(x, lt, x->n); patch(x, gt, x->n);
            ST8(x, OFF_CR(rd >> 2), X8);
            u32 fo = (u32)offsetof(Ctx, fpscr);
            LD(x, XAX, fo); op_ri(x, 4, XAX, ~0xF000u); sh_ri(x, 4, X8, 12); op_rr(x, 0x09, XAX, X8); ST(x, fo, XAX);
            return 1;
        }
#undef SSE
        return 0; }
    case 48: case 50: case 52: case 54: {
        u32 fo = (u32)offsetof(Ctx, f) + 8u * (u32)rd, po = (u32)offsetof(Ctx, ps1) + 8u * (u32)rd;
        if (op == 48) {
            ea_d(x, ra, si); ld_mem(x, 2); arg_r(x, 0, XAX); call_abs(x, HF(rj_s2d));
            rex(x, 1, XAX, 0, 0); xb1(x, 0x89); m_rbx(x, XAX, fo); rex(x, 1, XAX, 0, 0); xb1(x, 0x89); m_rbx(x, XAX, po);
        } else if (op == 50) {
            ea_d(x, ra, si); arg_r(x, 0, XCX); call_abs(x, HF(rj_rd64));
            rex(x, 1, XAX, 0, 0); xb1(x, 0x89); m_rbx(x, XAX, fo);
        } else if (op == 52) {
            rex(x, 1, ARG[0], 0, 0); xb1(x, 0x8B); m_rbx(x, ARG[0], fo); call_abs(x, HF(rj_d2s));
            ea_d(x, ra, si); st_mem(x, 2);
        } else {
            ea_d(x, ra, si); arg_r(x, 0, XCX); rex(x, 1, ARG[1], 0, 0); xb1(x, 0x8B); m_rbx(x, ARG[1], fo);
            call_abs(x, HF(rj_wr64));
        }
        return 1; }
    case 31: {
        int xo = (w >> 1) & 0x3FF;
        switch (xo) {

#define CA_IN() do { LD(x, XCX, OFF_CA); xb1(x, 0x0F); xb1(x, 0xBA); xb1(x, 0xE1); xb1(x, 0); } while (0)
#define CA_OUT() do { setcc(x, CC_B, X11); movzx8(x, X11, X11); ST(x, OFF_CA, X11); } while (0)
        case 10: LD(x, XAX, OFF_R(ra)); op_rm(x, 0x03, XAX, OFF_R(rb)); CA_OUT(); goto cadone;
        case 8: LD(x, XAX, OFF_R(rb)); op_rm(x, 0x2B, XAX, OFF_R(ra)); setcc(x, CC_AE, X11); movzx8(x, X11, X11); ST(x, OFF_CA, X11); goto cadone;
        case 138: LD(x, XAX, OFF_R(ra)); CA_IN(); op_rm(x, 0x13, XAX, OFF_R(rb)); CA_OUT(); goto cadone;
        case 136: LD(x, XAX, OFF_R(ra)); unop(x, 2, XAX); CA_IN(); op_rm(x, 0x13, XAX, OFF_R(rb)); CA_OUT(); goto cadone;
        case 202: case 200: case 234:
            LD(x, XAX, OFF_R(ra)); if (xo == 200) unop(x, 2, XAX); CA_IN(); op_ri(x, 2, XAX, xo == 234 ? 0xFFFFFFFFu : 0); CA_OUT();
        cadone:
            ST(x, OFF_R(rd), XAX); if (rc) cr0_of(x, XAX); return 1;
#undef CA_IN
#undef CA_OUT
        case 26:
            LD(x, XAX, OFF_R(rd)); mov_ri(x, XDX, 0xFFFFFFFFu);
            xb1(x, 0x0F); xb1(x, 0xBD); xb1(x, 0xC0); xb1(x, 0x0F); xb1(x, 0x44); xb1(x, 0xC2);
            mov_ri(x, XCX, 31); op_rr(x, 0x29, XCX, XAX); ST(x, OFF_R(ra), XCX); if (rc) cr0_of(x, XCX); return 1;
        case 459: {
            LD(x, XCX, OFF_R(rb)); LD(x, XAX, OFF_R(ra)); op_rr(x, 0x85, XCX, XCX); u32 z = jcc(x, CC_E);
            op_rr(x, 0x31, XDX, XDX); unop(x, 6, XCX); u32 d = jmp(x);
            patch(x, z, x->n); op_rr(x, 0x31, XAX, XAX); patch(x, d, x->n);
            ST(x, OFF_R(rd), XAX); if (rc) cr0_of(x, XAX); return 1; }
        case 491: {
            LD(x, XCX, OFF_R(rb)); LD(x, XAX, OFF_R(ra)); op_rr(x, 0x85, XCX, XCX); u32 z = jcc(x, CC_E);
            op_ri(x, 7, XCX, 0xFFFFFFFFu); u32 ok1 = jcc(x, CC_NE); op_ri(x, 7, XAX, 0x80000000u); u32 z2 = jcc(x, CC_E);
            patch(x, ok1, x->n); xb1(x, 0x99); unop(x, 7, XCX); u32 d = jmp(x);
            patch(x, z, x->n); patch(x, z2, x->n); sh_ri(x, 7, XAX, 31); patch(x, d, x->n);
            ST(x, OFF_R(rd), XAX); if (rc) cr0_of(x, XAX); return 1; }
        case 266: LD(x, XAX, OFF_R(ra)); op_rm(x, 0x03, XAX, OFF_R(rb)); ST(x, OFF_R(rd), XAX); if (rc) cr0_of(x, XAX); return 1;
        case 40: LD(x, XAX, OFF_R(rb)); op_rm(x, 0x2B, XAX, OFF_R(ra)); ST(x, OFF_R(rd), XAX); if (rc) cr0_of(x, XAX); return 1;
        case 104: LD(x, XAX, OFF_R(ra)); unop(x, 3, XAX); ST(x, OFF_R(rd), XAX); if (rc) cr0_of(x, XAX); return 1;
        case 235: LD(x, XAX, OFF_R(ra)); LD(x, XCX, OFF_R(rb)); xb1(x, 0x0F); xb1(x, 0xAF); xb1(x, 0xC1); ST(x, OFF_R(rd), XAX); if (rc) cr0_of(x, XAX); return 1;
        case 11: case 75:
            LD(x, XAX, OFF_R(ra)); LD(x, XCX, OFF_R(rb)); xb1(x, 0xF7); xb1(x, xo == 11 ? 0xE1 : 0xE9); ST(x, OFF_R(rd), XDX);
            if (rc) cr0_of(x, XDX);
            return 1;
        case 0: case 32: LD(x, XAX, OFF_R(ra)); op_rm(x, 0x3B, XAX, OFF_R(rb)); cr_from_flags(x, rd >> 2, xo == 0); return 1;
        case 28: case 60: case 444: case 412: case 316: case 124: case 476: case 284: {
            LD(x, XAX, OFF_R(rd)); LD(x, XCX, OFF_R(rb));
            if (xo == 60 || xo == 412) unop(x, 2, XCX);
            op_rr(x, xo == 28 || xo == 60 || xo == 476 ? 0x21 : xo == 316 || xo == 284 ? 0x31 : 0x09, XAX, XCX);
            if (xo == 124 || xo == 476 || xo == 284) unop(x, 2, XAX);
            ST(x, OFF_R(ra), XAX); if (rc) cr0_of(x, XAX); return 1; }
        case 24: case 536: {
            LD(x, XCX, OFF_R(rb)); LD(x, XAX, OFF_R(rd));
            test_ri(x, XCX, 0x20); u32 big = jcc(x, CC_NE);
            sh_rcl(x, xo == 24 ? 4 : 5, XAX); u32 done = jmp(x);
            patch(x, big, x->n); op_rr(x, 0x31, XAX, XAX);
            patch(x, done, x->n);
            ST(x, OFF_R(ra), XAX); if (rc) cr0_of(x, XAX); return 1; }
        case 954: case 922:
            LD(x, XAX, OFF_R(rd)); xb1(x, 0x0F); xb1(x, xo == 954 ? 0xBE : 0xBF); xb1(x, 0xC0);
            ST(x, OFF_R(ra), XAX); if (rc) cr0_of(x, XAX); return 1;
        case 792: {
            LD(x, XAX, OFF_R(rd)); LD(x, XCX, OFF_R(rb)); test_ri(x, XCX, 0x20); u32 nm = jcc(x, CC_E);
            op_rr(x, 0x85, XAX, XAX); setcc(x, 8  , X9); sh_ri(x, 7, XAX, 31); u32 dn = jmp(x);
            patch(x, nm, x->n);
            op_ri(x, 4, XCX, 31); mov_ri(x, XDX, 1); sh_rcl(x, 4, XDX); op_ri(x, 5, XDX, 1);
            op_rr(x, 0x21, XDX, XAX); setcc(x, CC_NE, X8); op_rr(x, 0x85, XAX, XAX); setcc(x, 8, X9);
            rex(x, 0, X8, X9, 1); xb1(x, 0x20); xb1(x, 0xC0 | ((X8 & 7) << 3) | (X9 & 7));
            sh_rcl(x, 7, XAX);
            patch(x, dn, x->n); movzx8(x, X9, X9); ST(x, OFF_CA, X9);
            ST(x, OFF_R(ra), XAX); if (rc) cr0_of(x, XAX); return 1; }
        case 824:
            LD(x, XAX, OFF_R(rd));
            if (rb == 0) { ST_IMM(x, OFF_CA, 0); }
            else {
                op_rr(x, 0x89, XCX, XAX); test_ri(x, XCX, (1u << rb) - 1); setcc(x, CC_NE, X8);
                op_rr(x, 0x85, XCX, XCX); setcc(x, 8  , X9);
                rex(x, 0, X8, X9, 1); xb1(x, 0x20); xb1(x, 0xC0 | ((X8 & 7) << 3) | (X9 & 7));
                movzx8(x, X9, X9); ST(x, OFF_CA, X9);
                sh_ri(x, 7, XAX, rb);
            }
            ST(x, OFF_R(ra), XAX); if (rc) cr0_of(x, XAX); return 1;
        case 23: case 87: case 279: case 343:
            ea_x(x, ra, rb); ld_mem(x, xo == 23 ? 2 : xo == 87 ? 0 : 1);
            if (xo == 343) { xb1(x, 0x0F); xb1(x, 0xBF); xb1(x, 0xC0); }
            ST(x, OFF_R(rd), XAX); return 1;
        case 151: case 215: case 407:
            ea_x(x, ra, rb); LD(x, XAX, OFF_R(rd)); st_mem(x, xo == 151 ? 2 : xo == 215 ? 0 : 1); return 1;
        case 339: case 467: {
            int spr = ra | (rb << 5);
            if (spr != 8 && spr != 9) return 0;
            u32 so = spr == 8 ? OFF_LR : OFF_CTR;
            if (xo == 339) { LD(x, XAX, so); ST(x, OFF_R(rd), XAX); } else { LD(x, XAX, OFF_R(rd)); ST(x, so, XAX); }
            return 1; }
        }
        return 0;
    }
    }
    return 0;
}


static u8 *xm_p; static size_t xm_n, xm_cap;
static u8 *xmem(size_t n) {
    if (!xm_p || xm_n + n > xm_cap) {
        size_t cap = 16u << 20;
#ifdef _WIN32
        u8 *p = VirtualAlloc(NULL, cap, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
#else
        u8 *p = mmap(NULL, cap, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (p == MAP_FAILED) p = NULL;
#endif
        if (!p) return NULL;
        xm_p = p; xm_n = 0; xm_cap = cap;
    }
    u8 *r = xm_p + xm_n; xm_n += (n + 15) & ~(size_t)15;
    return r;
}


static int bc_skip(XB *x, int bo, int bi, u32 *sk) {
    int k = 0;
    if (!(bo & 4)) {
        xb1(x, 0xFF); m_rbx(x, 1, OFF_CTR);
        sk[k++] = jcc(x, (bo & 2) ? CC_NE : CC_E);
    }
    if (!(bo & 16)) {
        xb1(x, 0xF6); m_rbx(x, 0, OFF_CR(bi >> 2)); xb1(x, 1u << (3 - (bi & 3)));
        sk[k++] = jcc(x, (bo & 8) ? CC_E : CC_NE);
    }
    return k;
}


static RjFn x64_region(u32 pc, u32 *nout, u32 *scan) {
    u32 n = 0, w; int at_exit = 0;
    while (n < (u32)rj_max) {
        w = rd32(pc + 4 * n);
        if (kind_of(w) == K_EXIT) { at_exit = 1; break; }
        if (((w >> 26) == 18 && !(w & 1)) || kind_of(w) == K_BLR) { n++; break; }
        n++;
    }
    *scan = n + at_exit; *nout = n;
    if (n < 3) return NULL;
    u32 end = pc + 4 * n;
    static u8 *tmp; static u32 tcap;
    if (tcap < n * 200 + 512) { free(tmp); tcap = n * 200 + 4096; tmp = malloc(tcap); }
    XB xb = {tmp, 0, tcap, 0}, *x = &xb;
    u32 *lab = calloc(n + 1, sizeof *lab);
    typedef struct { u32 slot, target; } Fix;
    Fix *fix = malloc(sizeof(Fix) * (n * 4 + 16)); u32 nf = 0;
    static int noinl = -1; if (noinl < 0) noinl = getenv("RJIT_NOINLINE") != NULL;
    if (g_rj_fbstat < 0) g_rj_fbstat = getenv("RJIT_FALLBACK_STATS") != NULL;

    {
        static int nocache = -1; if (nocache < 0) nocache = getenv("RJIT_NOCACHE") != NULL;
        int cnt[32] = {0};
        for (u32 i = 0; i < n && !nocache; i++) {
            u32 v = rd32(pc + 4 * i); int o = v >> 26;
            if (o == 16 || o == 18 || o == 19 || o == 17) continue;
            int f1 = (v >> 21) & 31, f2 = (v >> 16) & 31, f3 = (v >> 11) & 31;
            if (o >= 48 && o < 56) { if (f2) cnt[f2]++; continue; }
            if (o == 31 || (o >= 7 && o <= 15) || (o >= 20 && o <= 47)) { cnt[f1]++; cnt[f2]++; if (o == 31) cnt[f3]++; }
        }
        static const int HR[4] = {X12, X13, X14, XBP};
        for (int g = 0; g < 32; g++) g_hreg[g] = -1;
        for (int k = 0; k < 4; k++) {
            int best = -1;
            for (int g = 0; g < 32; g++) if (g_hreg[g] < 0 && cnt[g] >= 3 && (best < 0 || cnt[g] > cnt[best])) best = g;
            if (best < 0) break;
            g_hreg[best] = HR[k];
        }
    }


    xb1(x, 0x53); xb1(x, 0x55); xb1(x, 0x41); xb1(x, 0x54); xb1(x, 0x41); xb1(x, 0x55); xb1(x, 0x41); xb1(x, 0x56);
    xb1(x, 0x41); xb1(x, 0x57); xb1(x, 0x48); xb1(x, 0x83); xb1(x, 0xEC); xb1(x, 40);
#if RJ_W64
#ifdef RJIT_MSABI_TEST
    xb1(x, 0x48); xb1(x, 0x89); xb1(x, 0xF9);
#endif
    xb1(x, 0x48); xb1(x, 0x89); xb1(x, 0xCB);
#else
    xb1(x, 0x48); xb1(x, 0x89); xb1(x, 0xFB);
#endif
    { extern u8 *g_mem; xb1(x, 0x49); xb1(x, 0xBF); xb8(x, (unsigned long long)(uintptr_t)g_mem); }
    sync_in(x);
#define EXIT_WITH(v) do { mov_ri(x, XAX, (v)); fix[nf].slot = jmp(x); fix[nf++].target = 0xFFFFFFFFu; } while (0)
#define GOTO_LAB(i) do { fix[nf].slot = jmp(x); fix[nf++].target = (i); } while (0)
#define IRQ() do { arg_ctx(x, 0); call_g(x, HF(rj_irqchk2)); } while (0)
    for (u32 i = 0; i < n; i++) {
        u32 a = pc + 4 * i; w = rd32(a);
        int op = w >> 26;
        lab[i] = x->n;
        if (op == 18) {
            u32 d = w & 0x03FFFFFC; if (d & 0x02000000) d |= 0xFC000000;
            u32 tg = (w & 2) ? d : a + d;
            if (w & 1) {
                arg_ctx(x, 0); mov_ri(x, ARG[1], tg); mov_ri(x, ARG[2], a + 4); call_g(x, HF(rj_call));
                op_rr(x, 0x85, XAX, XAX); u32 ok = jcc(x, CC_NE);
                IRQ(); EXIT_WITH(tg | 1);
                patch(x, ok, x->n);
            } else if (lookup_function(tg)) EXIT_WITH(a);
            else if (tg >= pc && tg < end) { if (tg <= a) IRQ(); GOTO_LAB((tg - pc) / 4); }
            else { if (tg <= a) IRQ(); EXIT_WITH(tg | 1); }
            continue;
        }
        if (kind_of(w) == K_BLR) {
            arg_ctx(x, 0); mov_ri(x, ARG[1], a); call_g(x, HF(rjit_blr));
            fix[nf].slot = jmp(x); fix[nf++].target = 0xFFFFFFFFu;
            continue;
        }
        if (op == 16) {
            int bo = (w >> 21) & 31, bi = (w >> 16) & 31;
            u32 tg = (w & 2) ? (u32)(s32)(s16)(w & 0xFFFC) : a + (u32)(s32)(s16)(w & 0xFFFC);
            u32 sk[2]; int k = bc_skip(x, bo, bi, sk);
            if (w & 1) {
                if (tg == a + 4) ST_IMM(x, OFF_LR, a + 4);
                else {
                    arg_ctx(x, 0); mov_ri(x, ARG[1], tg); mov_ri(x, ARG[2], a + 4); call_g(x, HF(rj_call));
                    op_rr(x, 0x85, XAX, XAX); u32 ok = jcc(x, CC_NE);
                    IRQ(); EXIT_WITH(tg | 1);
                    patch(x, ok, x->n);
                }
            } else if (tg >= pc && tg < end) { if (tg <= a) IRQ(); GOTO_LAB((tg - pc) / 4); }
            else { if (tg <= a) IRQ(); EXIT_WITH(tg | 1); }
            for (int q = 0; q < k; q++) patch(x, sk[q], x->n);
            continue;
        }
        if (noinl || !x64_insn(x, w)) {
            if (g_rj_fbstat) { int o = w >> 26; g_rj_fb[o == 31 || o == 19 || o == 63 || o == 4 || o == 59 ? 64 + ((o == 31 ? 0 : o == 19 ? 1 : o == 63 ? 2 : o == 4 ? 3 : 4) << 10 | ((w >> 1) & 0x3FF)) % 4096 : o]++; }
            arg_ctx(x, 0); mov_ri(x, ARG[1], a); mov_ri(x, ARG[2], w); call_g(x, HF(rj_exec));
        }
    }
    lab[n] = x->n;
    EXIT_WITH(at_exit ? end : end | 1);
    u32 epi = x->n;
    sync_out(x);
    xb1(x, 0x48); xb1(x, 0x83); xb1(x, 0xC4); xb1(x, 40);
    xb1(x, 0x41); xb1(x, 0x5F); xb1(x, 0x41); xb1(x, 0x5E); xb1(x, 0x41); xb1(x, 0x5D); xb1(x, 0x41); xb1(x, 0x5C); xb1(x, 0x5D); xb1(x, 0x5B); xb1(x, 0xC3);
    for (u32 q = 0; q < nf; q++) patch(x, fix[q].slot, fix[q].target == 0xFFFFFFFFu ? epi : lab[fix[q].target]);
#undef EXIT_WITH
#undef GOTO_LAB
#undef IRQ
    free(lab); free(fix);
    if (x->bad) return NULL;
    u8 *code = xmem(x->n);
    if (!code) return NULL;
    memcpy(code, tmp, x->n);
    g_rj_xbytes += x->n;
    return (RjFn)(void *)code;
}
#endif
