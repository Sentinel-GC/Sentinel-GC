
#pragma once
#include <stdint.h>
#include <string.h>
#if defined(__SSE2__)
#include <emmintrin.h>
#endif
#include <stdlib.h>
#if defined(__SSE__) || defined(__x86_64__) || defined(_M_X64)
#include <xmmintrin.h>
#endif
#include <math.h>

extern int g_fma_hw;
double fma_hw(double a, double b, double c);
double fma_soft(double a, double b, double c);
#if defined(__FMA__)




static inline double ppc_fma(double a, double b, double c) { return __builtin_fma(a, b, c); }
#else
static inline double ppc_fma(double a, double b, double c) { return g_fma_hw ? fma_hw(a, b, c) : fma_soft(a, b, c); }
#endif
#define fma(a, b, c) ppc_fma((a), (b), (c))

typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
typedef int8_t s8; typedef int16_t s16; typedef int32_t s32; typedef int64_t s64;

typedef struct Ctx {
    u32 r[32];
    double f[32];
    double ps1[32];
    u8 cr[8];
    u32 lr, ctr;
    u32 xer_so, xer_ov, xer_ca, xer_bc;
    u32 fpscr, msr;
    u32 sr[16];
    u32 spr[1024];
    u32 reserve, reserve_addr;
} Ctx;

typedef void (*GuestFn)(Ctx *);


#define MEM1_SIZE 0x01800000u
extern u8 *g_mem;
extern u8 g_lockedcache[0x4000];

u32  mmio_read(u32 addr, int size);
void mmio_write(u32 addr, u32 val, int size);
void mem_fault(u32 addr, int size, int write);

#define LIKELY(x) __builtin_expect(!!(x), 1)

#ifdef GC_MEM_OUTLINE
#define MEMFN static __attribute__((noinline))
#else
#define MEMFN static inline
#endif


#ifndef _WIN32
#define MMU_WEAK __attribute__((weak))
#else
#define MMU_WEAK
#endif
extern int g_mmu_on MMU_WEAK;
u8 *mmu_ptr(u32 ea, int size, int write) MMU_WEAK;
static inline u8 *host_ptr(u32 a, int size, int write) {
    u32 hi = a >> 24;
    if (LIKELY(hi == 0x80 || hi == 0x81 || hi == 0xC0 || hi == 0xC1 || hi == 0x00 || hi == 0x01))
        return g_mem + (a & 0x01FFFFFFu);
    if ((a >> 28) == 0xE)
        return g_lockedcache + (a & 0x3FFF);
    if ((a >> 28) < 8u && &g_mmu_on && g_mmu_on)


        return mmu_ptr(a, size, write);
    return 0;
}

#ifdef GC_MEM_OUTLINE
static inline int ram_hi(u32 a) { u32 hi = a >> 24; return ((hi & 0x3E) == 0) & ((hi & 0xC0) != 0x40); }
#endif
#ifdef GC_WRITE_WATCH
void write_watch_hit(u32 a, u32 v, int size, void *ret);
extern u32 g_ww_lo, g_ww_hi;
#define WW(a, v, n) do { if (((a) & 0x01FFFFFFu) - g_ww_lo < g_ww_hi - g_ww_lo) write_watch_hit((a), (v), (n), __builtin_return_address(0)); } while (0)
#else
#define WW(a, v, n) do { } while (0)
#endif










typedef struct GxWgp {
    u8 *buf; u32 len, cap;
    u32 pending;
    u32 gp_n, gp_live, imm_skip_n;
    u32 ok;
    u64 n_bytes;
    u8 gp[32];





    u8 hdr[256];




    u32 slow_pipe;
} GxWgp;
void gx_store_slow(u32 a, u32 v, int size) MMU_WEAK;
extern GxWgp g_gxw;
extern u64 g_rr_gx_sum;
extern unsigned long long g_gx_fifo_bytes;

static inline __attribute__((always_inline)) int gxw_try(u32 v, int size) {
    GxWgp *g = &g_gxw;
    u32 n = g->gp_n, l = g->len, nl = l + (u32)size;
    if (g->ok == 3) {
        if (n + (u32)size >= 32) return 0;
        g_rr_gx_sum = (g_rr_gx_sum ^ ((u64)v + (u64)size * 0x9E3779B97F4A7C15ull)) * 0x100000001B3ull;
        typedef u32 __attribute__((aligned(1), may_alias)) u32r_; typedef u16 __attribute__((aligned(1), may_alias)) u16r_;
        if (size == 4) *(u32r_ *)(g->gp + n) = __builtin_bswap32(v);
        else if (size == 2) *(u16r_ *)(g->gp + n) = __builtin_bswap16((u16)v);
        else g->gp[n] = (u8)v;
        g->gp_n = n + (u32)size; g->n_bytes += (u64)size;
        return 1;
    }
    if (!(g->ok == 1 && n + (u32)size < 32 && nl <= g->cap)) return 0;
    if (nl >= g->pending) {
        if (g->pending || l) return 0;
        u32 h = g->hdr[(size == 4 ? v >> 24 : size == 2 ? v >> 8 : v) & 0xFF];
        if (nl >= h) return 0;
        g->pending = h;
    }
    g_rr_gx_sum = (g_rr_gx_sum ^ ((u64)v + (u64)size * 0x9E3779B97F4A7C15ull)) * 0x100000001B3ull;

    typedef u32 __attribute__((aligned(1), may_alias)) u32u_; typedef u16 __attribute__((aligned(1), may_alias)) u16u_;
    if (size == 4) { u32 be = __builtin_bswap32(v); *(u32u_ *)(g->buf + l) = be; *(u32u_ *)(g->gp + n) = be; }
    else if (size == 2) { u16 be = __builtin_bswap16((u16)v); *(u16u_ *)(g->buf + l) = be; *(u16u_ *)(g->gp + n) = be; }
    else { g->buf[l] = (u8)v; g->gp[n] = (u8)v; }
    g->len = nl; n += (u32)size; g->gp_n = n; g->imm_skip_n = n; g->gp_live = n;
    g->n_bytes += (u64)size;
    return 1;
}
#if defined(GC_MEM_OUTLINE) || defined(GC_WRITE_WATCH)

MEMFN u32 rd8(u32 a)  { u8 *p = host_ptr(a, 1, 0); return p ? *p : mmio_read(a, 1); }
MEMFN u32 rd16(u32 a) { u8 *p = host_ptr(a, 2, 0); u16 v; if (!p) return mmio_read(a, 2); memcpy(&v, p, 2); return __builtin_bswap16(v); }
MEMFN u32 rd32(u32 a) { u8 *p = host_ptr(a, 4, 0); u32 v; if (!p) return mmio_read(a, 4); memcpy(&v, p, 4); return __builtin_bswap32(v); }
MEMFN void wr8(u32 a, u32 v)  { WW(a, v, 1); u8 *p = host_ptr(a, 1, 1); if (!p) { mmio_write(a, v & 0xFF, 1); return; } *p = (u8)v; }
MEMFN void wr16(u32 a, u32 v) { WW(a, v, 2); u8 *p = host_ptr(a, 2, 1); u16 x = __builtin_bswap16((u16)v); if (!p) { mmio_write(a, v & 0xFFFF, 2); return; } memcpy(p, &x, 2); }
MEMFN void wr32(u32 a, u32 v) { WW(a, v, 4); u8 *p = host_ptr(a, 4, 1); u32 x = __builtin_bswap32(v); if (!p) { mmio_write(a, v, 4); return; } memcpy(p, &x, 4); }
#else





static __attribute__((noinline, cold, unused)) u32 mem_rd_slow(u32 a, int size) {
    u8 *p = host_ptr(a, size, 0);
    if (!p) return mmio_read(a, size);
    if (size == 1) return *p;
    if (size == 2) { u16 v; memcpy(&v, p, 2); return __builtin_bswap16(v); }
    u32 v; memcpy(&v, p, 4); return __builtin_bswap32(v);
}
static __attribute__((noinline, cold, unused)) void mem_wr_slow(u32 a, u32 v, int size) {




    if ((a & 0xFFFFF000u) == 0xCC008000u && &gx_store_slow) {
        gx_store_slow(a, size == 1 ? (v & 0xFF) : size == 2 ? (v & 0xFFFF) : v, size);
        return;
    }
    u8 *p = host_ptr(a, size, 1);
    if (!p) { mmio_write(a, size == 1 ? (v & 0xFF) : size == 2 ? (v & 0xFFFF) : v, size); return; }
    if (size == 1) { *p = (u8)v; return; }
    if (size == 2) { u16 x = __builtin_bswap16((u16)v); memcpy(p, &x, 2); return; }
    u32 x = __builtin_bswap32(v); memcpy(p, &x, 4);
}
static inline int ram_hi(u32 a) { u32 hi = a >> 24; return ((hi & 0x3E) == 0) & ((hi & 0xC0) != 0x40); }





#define RAM80(a) ((u32)((a) - 0x80000000u) < 0x02000000u)
static inline u32 rd8(u32 a)  { if (LIKELY(RAM80(a))) return g_mem[a - 0x80000000u]; return mem_rd_slow(a, 1); }
static inline u32 rd16(u32 a) { if (LIKELY(RAM80(a))) { u16 v; memcpy(&v, g_mem + (a - 0x80000000u), 2); return __builtin_bswap16(v); } return mem_rd_slow(a, 2); }
static inline u32 rd32(u32 a) { if (LIKELY(RAM80(a))) { u32 v; memcpy(&v, g_mem + (a - 0x80000000u), 4); return __builtin_bswap32(v); } return mem_rd_slow(a, 4); }
static inline void wr8(u32 a, u32 v)  { if (LIKELY(RAM80(a))) { g_mem[a - 0x80000000u] = (u8)v; return; } mem_wr_slow(a, v, 1); }
static inline void wr16(u32 a, u32 v) { if (LIKELY(RAM80(a))) { u16 x = __builtin_bswap16((u16)v); memcpy(g_mem + (a - 0x80000000u), &x, 2); return; } mem_wr_slow(a, v, 2); }
static inline void wr32(u32 a, u32 v) { if (LIKELY(RAM80(a))) { u32 x = __builtin_bswap32(v); memcpy(g_mem + (a - 0x80000000u), &x, 4); return; } mem_wr_slow(a, v, 4); }
#endif
MEMFN u64 rd64(u32 a) { return ((u64)rd32(a) << 32) | rd32(a + 4); }
MEMFN void wr64(u32 a, u64 v) { wr32(a, (u32)(v >> 32)); wr32(a + 4, (u32)v); }
static inline u32 rd32le(u32 a) { return __builtin_bswap32(rd32(a)); }
static inline u32 rd16le(u32 a) { return __builtin_bswap16((u16)rd16(a)); }
static inline void wr32le(u32 a, u32 v) { wr32(a, __builtin_bswap32(v)); }
static inline void wr16le(u32 a, u32 v) { wr16(a, __builtin_bswap16((u16)v)); }
static inline void mem_zero32(u32 a) { a &= ~31u; for (int i = 0; i < 32; i += 4) wr32(a + i, 0); }



static inline __attribute__((always_inline)) void gx_store_pipe(u32 a, u32 v, int size) {
    if (g_gxw.slow_pipe && gxw_try(v, size)) { g_gx_fifo_bytes += (unsigned long long)size; return; }
    mmio_write(a, v, size);
}




static inline __attribute__((always_inline)) void gx_st(u32 a, u32 v, int size) {
#ifndef GC_WRITE_WATCH
    if (LIKELY((a & 0xFFFFF000u) == 0xCC008000u)) {
        v = size == 1 ? (v & 0xFF) : size == 2 ? (v & 0xFFFF) : v;
        if (gxw_try(v, size)) { g_gx_fifo_bytes += (unsigned long long)size; return; }
        mmio_write(a, v, size);
        return;
    }
#endif
    if (size == 4) wr32(a, v); else if (size == 2) wr16(a, v); else wr8(a, v);
}
static inline __attribute__((always_inline)) void gx_st64(u32 a, u64 v) { gx_st(a, (u32)(v >> 32), 4); gx_st(a + 4, (u32)v, 4); }




















static __attribute__((noinline, unused)) double f32_from_bits_exact(u32 b) {
    u64 x = b, e = (x >> 23) & 0xFF, frac = x & 0x007FFFFFu, d;
    if (__builtin_expect(e != 0, 1) && e != 255) {
        u64 y = !(e >> 7), z = y << 61 | y << 60 | y << 59;
        d = ((x & 0xC0000000u) << 32) | z | ((x & 0x3FFFFFFFu) << 29);
    } else if (e == 0 && frac) {
        e = 1023 - 126;
        do { frac <<= 1; e--; } while (!(frac & 0x00800000u));
        d = ((x & 0x80000000u) << 32) | (e << 52) | ((frac & 0x007FFFFFu) << 29);
    } else {
        u64 y = e >> 7, z = y << 61 | y << 60 | y << 59;
        d = ((x & 0xC0000000u) << 32) | z | ((x & 0x3FFFFFFFu) << 29);
    }
    double r; memcpy(&r, &d, 8); return r;
}


#if defined(_WIN32)
extern int g_f32_fast;
#define F32_FAST_ON (g_f32_fast)
#else
extern int g_f32_fast __attribute__((weak));
#define F32_FAST_ON (!&g_f32_fast || g_f32_fast)
#endif
static inline __attribute__((always_inline)) double f32_from_bits(u32 b) {
    if (__builtin_expect(((b >> 23) & 0xFF) - 1u < 254u, 1) && __builtin_expect(F32_FAST_ON, 1)) {
        float f; memcpy(&f, &b, 4); return (double)f;
    }
    return f32_from_bits_exact(b);
}
static inline __attribute__((always_inline)) u32 f32_bits(double v) {
    u64 x; memcpy(&x, &v, 8);
    u32 e = (u32)((x >> 52) & 0x7FF);
    if (__builtin_expect(e > 896, 1) || !(x & 0x7FFFFFFFFFFFFFFFull))
        return (u32)(((x >> 32) & 0xC0000000u) | ((x >> 29) & 0x3FFFFFFFu));
    if (e >= 874) {
        u32 t = (u32)(0x80000000u | ((x & 0x000FFFFFFFFFFFFFull) >> 21));
        return (t >> (905 - e)) | (u32)((x >> 32) & 0x80000000u);
    }
    return (u32)(((x >> 32) & 0xC0000000u) | ((x >> 29) & 0x3FFFFFFFu));
}



static inline __attribute__((always_inline)) double ppc_f25(double d) {
    u64 b; memcpy(&b, &d, 8); b = (b & 0xFFFFFFFFF8000000ull) + (b & 0x0000000008000000ull); memcpy(&d, &b, 8); return d;
}
static inline __attribute__((always_inline)) u32 f32_bits_ftz(double v) {
    u64 x; memcpy(&x, &v, 8);
    u32 e = (u32)((x >> 52) & 0x7FF);
    if (e > 896 || !(x & 0x7FFFFFFFFFFFFFFFull))
        return (u32)(((x >> 32) & 0xC0000000u) | ((x >> 29) & 0x3FFFFFFFu));
    return (u32)((x >> 32) & 0x80000000u);
}
static inline double f64_from_bits(u64 b) { double d; memcpy(&d, &b, 8); return d; }
static inline u64 f64_bits(double d) { u64 b; memcpy(&b, &d, 8); return b; }

#define RDF32(a) f32_from_bits(rd32(a))
#define WRF32(a, v) wr32((a), f32_bits(v))
#define RDF64(a) f64_from_bits(rd64(a))
#define WRF64(a, v) wr64((a), f64_bits(v))
#define FBITS(n) f64_bits(c->f[n])
#define SETFBITS(n, v) (c->f[n] = f64_from_bits(v))
#define RNDS(x) ((double)(float)(x))


#define R(n) c->r[n]
#define F(n) c->f[n]
#define P1(n) c->ps1[n]
#define ROTL(x, n) (((u32)(x) << ((n) & 31)) | ((u32)(x) >> ((32 - ((n) & 31)) & 31)))
#define CRB(bi) ((c->cr[(bi) >> 2] >> (3 - ((bi) & 3))) & 1)
#define SETCRB(bi, v) (c->cr[(bi) >> 2] = (u8)((c->cr[(bi) >> 2] & ~(1 << (3 - ((bi) & 3)))) | ((v) << (3 - ((bi) & 3)))))
#define SETCR0(v) (c->cr[0] = (u8)(((s32)(v) < 0 ? 8 : (s32)(v) > 0 ? 4 : 2) | (c->xer_so & 1)))
#define CMPS(f, a, b) (c->cr[f] = (u8)(((s32)(a) < (s32)(b) ? 8 : (s32)(a) > (s32)(b) ? 4 : 2) | (c->xer_so & 1)))
#define CMPU(f, a, b) (c->cr[f] = (u8)(((u32)(a) < (u32)(b) ? 8 : (u32)(a) > (u32)(b) ? 4 : 2) | (c->xer_so & 1)))
#define SETOV(x) do { s64 _v = (x); c->xer_ov = (_v != (s64)(s32)_v); c->xer_so |= c->xer_ov; } while (0)

static inline void FCMP(Ctx *c, int f, double a, double b) {
    u8 v = (a < b) ? 8 : (a > b) ? 4 : (a == b) ? 2 : 1;
    c->cr[f] = v;
    c->fpscr = (c->fpscr & ~0xF000u) | ((u32)v << 12);
}




static inline void ppc_fprf(Ctx *c, double v, int single) {
    u32 k;
    if (v != v) k = 0x11;
    else if (v == 0) k = signbit(v) ? 0x12 : 0x02;
    else if (isinf(v)) k = v < 0 ? 0x09 : 0x05;
    else k = (v < 0 ? 0x08 : 0x04) | ((single ? fabs(v) < 1.17549435e-38 : fabs(v) < 2.2250738585072014e-308) ? 0x10 : 0);
    c->fpscr = (c->fpscr & ~0x1F000u) | (k << 12);
}

static inline u32 ppc_divw(u32 a, u32 b) {
    if (b == 0 || (a == 0x80000000u && b == 0xFFFFFFFFu))
        return ((s32)a < 0) ? 0xFFFFFFFFu : 0;
    return (u32)((s32)a / (s32)b);
}
static inline u32 ppc_sraw(Ctx *c, u32 s, u32 b) {
    if (b & 0x20) { c->xer_ca = (s32)s < 0; return (s32)s < 0 ? 0xFFFFFFFFu : 0; }
    u32 sh = b & 31;
    u32 r = (u32)((s32)s >> sh);
    c->xer_ca = ((s32)s < 0) && sh && (s & ((1u << sh) - 1));
    return r;
}
static inline int ppc_trap_cond(int to, u32 a, u32 b) {
    return ((to & 16) && (s32)a < (s32)b) || ((to & 8) && (s32)a > (s32)b) || ((to & 4) && a == b) ||
           ((to & 2) && a < b) || ((to & 1) && a > b);
}
double ppc_frsqrte(double x);
double ppc_fres(double x);

u32  ppc_get_cr(Ctx *c);
void ppc_set_cr(Ctx *c, u32 v, u32 crm);
u32  ppc_get_xer(Ctx *c);
void ppc_set_xer(Ctx *c, u32 v);
u32  ppc_mfspr(Ctx *c, int spr);
void ppc_mtspr(Ctx *c, int spr, u32 v);
u32  ppc_mftb(Ctx *c, int spr);
void ppc_mtmsr(Ctx *c, u32 v);
void ppc_mtmsr_at(Ctx *c, u32 v, u32 pc);
void ppc_mtfsf(Ctx *c, u32 fm, u32 v);









static inline int ppc_fpscr_sync(Ctx *c) {
#if defined(__SSE__) || defined(__x86_64__) || defined(_M_X64)
    static int off = -1, rnoff = -1;
    if (off < 0) { const char *e = getenv("FPSCR_NI"); off = e && *e == '0'; e = getenv("FPSCR_RN"); rnoff = e && *e == '0'; }
    if (!c) return 0;



    static const unsigned rc[4] = {0x0000u, 0x6000u, 0x4000u, 0x2000u};
    unsigned want = ((c->fpscr & 0x4u) && !off ? 0x8040u : 0u) | (rnoff ? 0u : rc[c->fpscr & 3u]);
    unsigned cur = _mm_getcsr();
    if ((cur & 0xE040u) != want) { _mm_setcsr((cur & ~0xE040u) | want); return (want & 0x8040u) && !(cur & 0x8040u); }
    return 0;
#else
    (void)c; return 0;
#endif
}
s32  ppc_fctiw(Ctx *c, double d, int trunc);
void ppc_fcr1(Ctx *c);
void psq_load_slow(Ctx *c, u32 ea, int fd, int w, int i);
void psq_store_slow(Ctx *c, u32 ea, int fs, int w, int i);



static inline void psq_load_fast(Ctx *c, u32 ea, int fd, int w, int i) {
    if (LIKELY(!(c->spr[912 + i] & 0x40000u))) {
        c->f[fd] = f32_from_bits(rd32(ea));
        c->ps1[fd] = w ? 1.0 : f32_from_bits(rd32(ea + 4));
        return;
    }
    psq_load_slow(c, ea, fd, w, i);
}
static inline void psq_store_fast(Ctx *c, u32 ea, int fs, int w, int i) {
    if (LIKELY(!(c->spr[912 + i] & 0x4u))) {
        wr32(ea, f32_bits_ftz(c->f[fs]));
        if (!w) wr32(ea + 4, f32_bits_ftz(c->ps1[fs]));
        return;
    }
    psq_store_slow(c, ea, fs, w, i);
}









extern int g_psq_fast;



static inline __attribute__((always_inline)) double psq_p2(int n) { u64 b = (u64)(1023 + n) << 52; double d; memcpy(&d, &b, 8); return d; }
static inline __attribute__((always_inline)) int psq_sx6(u32 v) { return (int)((v & 0x3F) ^ 0x20) - 0x20; }
static inline __attribute__((always_inline)) u32 psq_q(double v, double m, double lo, double hi) {
    double x = v * m;
    if (x < lo) x = lo;
    if (x > hi) x = hi;
    return (u32)(s32)x;
}


static inline __attribute__((always_inline)) u8 *psq_ptr(u32 ea, u32 n) {
    if (LIKELY(ram_hi(ea))) { u32 o = ea & 0x01FFFFFFu; return o <= 0x02000000u - n ? g_mem + o : 0; }
    if ((ea >> 28) == 0xE) { u32 o = ea & 0x3FFFu; return o <= 0x4000u - n ? g_lockedcache + o : 0; }
    return 0;
}
static __attribute__((noinline, unused)) u8 *psq_ptr_x(u32 ea, u32 n) { return psq_ptr(ea, n); }







static __attribute__((noinline, unused)) void psq_load_qnt(Ctx *c, u32 ea, int fd, int w, int i, u32 g) {
    u8 *p = psq_ptr(ea, 4);
    if (LIKELY(p != 0)) {
        u32 v; memcpy(&v, p, 4); v = __builtin_bswap32(v);
        double s = psq_p2(-psq_sx6(g >> 24));
        switch ((g >> 16) & 3) {
        case 0: c->f[fd] = (u8)(v >> 24) * s; c->ps1[fd] = w ? 1.0 : (u8)(v >> 16) * s; return;
        case 1: c->f[fd] = (u16)(v >> 16) * s; c->ps1[fd] = w ? 1.0 : (u16)v * s; return;
        case 2: c->f[fd] = (s8)(v >> 24) * s; c->ps1[fd] = w ? 1.0 : (s8)(v >> 16) * s; return;
        default: c->f[fd] = (s16)(v >> 16) * s; c->ps1[fd] = w ? 1.0 : (s16)v * s; return;
        }
    }
    psq_load_slow(c, ea, fd, w, i);
}
static __attribute__((noinline, unused)) void psq_pair_rare(Ctx *c, int fd, u32 hi, u32 lo) { c->f[fd] = f32_from_bits(hi); c->ps1[fd] = f32_from_bits(lo); }
static inline __attribute__((always_inline)) void psq_load_inl(Ctx *c, u32 ea, int fd, int w, int i) {
    u32 g = c->spr[912 + i];
    if (LIKELY(!(g & 0x40000u))) {
        u8 *p;
        if (LIKELY((u32)(ea - 0x80000000u) <= 0x02000000u - (w ? 4u : 8u))) p = g_mem + (ea - 0x80000000u);
        else if (!(p = psq_ptr_x(ea, w ? 4 : 8))) { psq_load_slow(c, ea, fd, w, i); return; }
        {
            if (w) { u32 v; memcpy(&v, p, 4); c->f[fd] = f32_from_bits(__builtin_bswap32(v)); c->ps1[fd] = 1.0; return; }
            u64 q; memcpy(&q, p, 8); q = __builtin_bswap64(q);
            u32 hi = (u32)(q >> 32), lo = (u32)q;
#if defined(__SSE2__)


            u64 e_ = q & 0x7F8000007F800000ull;
            u64 bad_ = ((e_ + 0x0080000000800000ull) | (~((e_ | 0x8000000080000000ull) - 0x0080000000800000ull)
                        & ((q & 0x007FFFFF007FFFFFull) + 0x7FFFFFFF7FFFFFFFull))) & 0x8000000080000000ull;
            if (LIKELY(!bad_)) {
                __m128d d = _mm_cvtps_pd(_mm_castsi128_ps(_mm_cvtsi64_si128((long long)(q << 32 | q >> 32))));
                c->f[fd] = _mm_cvtsd_f64(d); c->ps1[fd] = _mm_cvtsd_f64(_mm_unpackhi_pd(d, d));
                return;
            }
            psq_pair_rare(c, fd, hi, lo);
            return;
#else
            c->f[fd] = f32_from_bits(hi);
            c->ps1[fd] = f32_from_bits(lo);
            return;
#endif
        }
    } else { psq_load_qnt(c, ea, fd, w, i, g); return; }
    psq_load_slow(c, ea, fd, w, i);
}
static __attribute__((noinline, unused)) void psq_store_qnt(Ctx *c, u32 ea, int fs, int w, int i, u32 g) {
    u8 *p = psq_ptr(ea, 4);
    if (LIKELY(p != 0)) {
        double m = psq_p2(psq_sx6(g >> 8));
        switch (g & 3) {
        case 0: p[0] = (u8)psq_q(c->f[fs], m, 0, 255); if (!w) p[1] = (u8)psq_q(c->ps1[fs], m, 0, 255); return;
        case 2: p[0] = (u8)psq_q(c->f[fs], m, -128, 127); if (!w) p[1] = (u8)psq_q(c->ps1[fs], m, -128, 127); return;
        case 1: { u16 x = __builtin_bswap16((u16)psq_q(c->f[fs], m, 0, 65535)); memcpy(p, &x, 2);
                  if (!w) { x = __builtin_bswap16((u16)psq_q(c->ps1[fs], m, 0, 65535)); memcpy(p + 2, &x, 2); } return; }
        default: { u16 x = __builtin_bswap16((u16)psq_q(c->f[fs], m, -32768, 32767)); memcpy(p, &x, 2);
                   if (!w) { x = __builtin_bswap16((u16)psq_q(c->ps1[fs], m, -32768, 32767)); memcpy(p + 2, &x, 2); } return; }
        }
    }
    psq_store_slow(c, ea, fs, w, i);
}
static inline __attribute__((always_inline)) void psq_store_inl(Ctx *c, u32 ea, int fs, int w, int i) {
    u32 g = c->spr[912 + i];
    if (LIKELY(!(g & 0x4u))) {
        u32 a = f32_bits_ftz(c->f[fs]);
        if (w) { wr32(ea, a); return; }
        u32 b = f32_bits_ftz(c->ps1[fs]);
        u8 *p;
        if (LIKELY((u32)(ea - 0x80000000u) <= 0x02000000u - 8u)) p = g_mem + (ea - 0x80000000u);
        else if (!(p = psq_ptr_x(ea, 8))) { wr32(ea, a); wr32(ea + 4, b); return; }
        u64 q = __builtin_bswap64((u64)a << 32 | b); memcpy(p, &q, 8);
        return;
    }
    psq_store_qnt(c, ea, fs, w, i, g);
}
#ifndef GC_WRITE_WATCH
static __attribute__((noinline, unused)) void psq_load_fast_ool(Ctx *c, u32 ea, int fd, int w, int i) { psq_load_fast(c, ea, fd, w, i); }
static __attribute__((noinline, unused)) void psq_store_fast_ool(Ctx *c, u32 ea, int fs, int w, int i) { psq_store_fast(c, ea, fs, w, i); }
#define psq_load(c, ea, fd, w, i) (LIKELY(g_psq_fast) ? psq_load_inl((c), (ea), (fd), (w), (i)) : psq_load_fast_ool((c), (ea), (fd), (w), (i)))
#define psq_store(c, ea, fs, w, i) (LIKELY(g_psq_fast) ? psq_store_inl((c), (ea), (fs), (w), (i)) : psq_store_fast_ool((c), (ea), (fs), (w), (i)))
#else
#define psq_load psq_load_fast
#define psq_store psq_store_fast
#endif
void ppc_lswi(Ctx *c, u32 ea, int rd, int n);
void ppc_stswi(Ctx *c, u32 ea, int rs, int n);
void ppc_lswx(Ctx *c, u32 ea, int rd);
void ppc_stswx(Ctx *c, u32 ea, int rs);
void ppc_dcbi(Ctx *c, u32 ea);
void ppc_icbi(Ctx *c, u32 ea);
void ppc_tlbie(Ctx *c, u32 ea);
void mmu_flush_all(void);
void ppc_sc(Ctx *c, u32 pc);
void ppc_rfi(Ctx *c);
void ppc_rfi_jump(Ctx *c);
extern volatile int g_irq_check;

extern volatile unsigned g_irq_taken; extern unsigned long long g_irq_rechecks;
#define IRQCHK_TAKEN(d) ((d) != g_irq_taken)



extern volatile int g_resume;
u32 resume_take(Ctx *c, u32 fn);
void resume_miss(u32 pc);
int resume_sj_rearm(u32 site);
void resume_sj_bind(void *jb);


typedef struct { unsigned char *p; unsigned long n, cap; int err; } StBuf;
typedef struct { const unsigned char *p; unsigned long n; int missing; } StRead;

#include <stdio.h>
#include <stdlib.h>
#define sb_note(...) fprintf(stderr, __VA_ARGS__)
static inline void sb_put(StBuf *b, const char *tag, const void *data, unsigned long n) {
    unsigned long tl = strlen(tag), need = b->n + 1 + tl + 4 + n;
    if (need > b->cap) {
        unsigned long cap = b->cap ? b->cap : 1 << 20;
        while (cap < need) cap *= 2;
        unsigned char *q = realloc(b->p, cap);
        if (!q) { b->err = 1; return; }
        b->p = q; b->cap = cap;
    }
    b->p[b->n++] = (unsigned char)tl; memcpy(b->p + b->n, tag, tl); b->n += tl;
    u32 len = (u32)n; memcpy(b->p + b->n, &len, 4); b->n += 4;
    memcpy(b->p + b->n, data, n); b->n += n;
}
static inline const void *sr_find(StRead *r, const char *tag, unsigned long *n) {
    unsigned long tl = strlen(tag), o = 0;
    while (o + 5 <= r->n) {
        unsigned long l = r->p[o]; u32 len; memcpy(&len, r->p + o + 1 + l, 4);
        if (l == tl && !memcmp(r->p + o + 1, tag, tl)) { if (n) *n = len; return r->p + o + 5 + l; }
        o += 1 + l + 4 + len;
    }
    r->missing++;
    return 0;
}
static inline int sr_get(StRead *r, const char *tag, void *data, unsigned long n) {
    unsigned long len; const void *d = sr_find(r, tag, &len);
    if (!d) { sb_note( "[state] load: no %s in this state (kept as it is)\n", tag); return 0; }
    if (len != n) { sb_note( "[state] load: %s has %lu bytes, this build %lu (kept as it is)\n", tag, len, n); r->missing++; return 0; }
    memcpy(data, d, n);
    return 1;
}

#define SB_VAR(b, v) sb_put((b), #v, &(v), sizeof(v))
#define SR_VAR(r, v) sr_get((r), #v, &(v), sizeof(v))
void ppc_check_irq(Ctx *c);

extern unsigned long long g_polls, g_poll_target;
extern volatile u32 g_irq_pc;
#define IRQCHK() do { if (__builtin_expect(g_irq_check | (++g_polls >= g_poll_target), 0)) { g_irq_pc = 0; ppc_check_irq(c); } } while (0)





extern int g_idle_skip;
void idle_spin(u32 pc);
#define IDLEW(p) do { if (__builtin_expect(g_idle_skip, 0)) idle_spin(p); } while (0)
#define IRQCHKP(p) do { if (__builtin_expect(g_irq_check | (++g_polls >= g_poll_target), 0)) { g_irq_pc = (p); ppc_check_irq(c); } } while (0)
#include <setjmp.h>
#ifdef _WIN32



#undef setjmp
#define setjmp(b) _setjmp((b), NULL)
#endif





void ctx_longjmp_home(void *fiber, jmp_buf *jb) __attribute__((noreturn));
void *ctx_current_fiber(void);
#define VEC_DSI_RETURN 0x80001FF0u
void hle_save_first(Ctx *c, jmp_buf *jb);
void hle_save_resumed(Ctx *c);
void hle_setjmp_first(Ctx *c, jmp_buf *jb);
void hle_setjmp_resumed(Ctx *c);
void ppc_trap(Ctx *c, u32 pc);
void ppc_unimpl(Ctx *c, u32 pc, u32 insn);
void ppc_fell_off(Ctx *c, u32 pc);
void ppc_fell_off_ret(Ctx *c, u32 pc, u32 ret);
void call_indirect(Ctx *c, u32 addr);
void ppc_jump_in(Ctx *c, u32 addr, u32 lo, u32 len, u32 lr_in);






extern u32 g_uw_pc;
void rt_uw_throw(Ctx *c);
void rt_uw_at(Ctx *c, u32 lo, u32 len);
#define UWCHK(lo, len) if (__builtin_expect(g_uw_pc != 0, 0)) { rt_uw_at(c, lo, len); return; }
GuestFn lookup_function(u32 addr);
