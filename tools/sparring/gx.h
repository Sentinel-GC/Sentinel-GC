


#ifndef SP_GX_H
#define SP_GX_H
#include "sp.h"

#define WGP8(v)  (*(volatile u8 *)0xCC008000 = (u8)(v))
#define WGP16(v) (*(volatile u16 *)0xCC008000 = (u16)(v))
#define WGP32(v) (*(volatile u32 *)0xCC008000 = (u32)(v))
static inline void WGPF(float f) { union { float f; u32 u; } x; x.f = f; WGP32(x.u); }

static inline void gx_bp(u32 reg, u32 val) { WGP8(0x61); WGP32(reg << 24 | (val & 0xFFFFFF)); }
static inline void gx_cp(u32 reg, u32 val) { WGP8(0x08); WGP8(reg); WGP32(val); }
static inline void gx_xf(u32 addr, u32 val) { WGP8(0x10); WGP32(addr); WGP32(val); }
static inline void gx_xff(u32 addr, float f) { WGP8(0x10); WGP32(addr); WGPF(f); }
static inline void gx_xf_floats(u32 addr, const float *f, int n) {
    WGP8(0x10); WGP32((u32)(n - 1) << 16 | addr); for (int i = 0; i < n; i++) WGPF(f[i]);
}

#define FIFO_ADDR 0x80700000u
#define FIFO_SIZE 0x10000u

static inline void gx_flush(void) { for (int i = 0; i < 8; i++) WGP32(0); __asm__ volatile("sync" ::: "memory"); }

static inline void gx_init_fifo(void) {
    u32 b = FIFO_ADDR & 0x01FFFFFFu, e = b + FIFO_SIZE - 4;
    for (u32 a = FIFO_ADDR; a < FIFO_ADDR + FIFO_SIZE; a += 4) *(volatile u32 *)a = 0;
    dcache_flush((void *)FIFO_ADDR, FIFO_SIZE);
    R16(0xCC000002) = 0;
    R16(0xCC000020) = b & 0xFFFF; R16(0xCC000022) = b >> 16;
    R16(0xCC000024) = e & 0xFFFF; R16(0xCC000026) = e >> 16;
    u32 hi = FIFO_SIZE - 0x4000, lo = FIFO_SIZE / 2;
    R16(0xCC000028) = hi & 0xFFFF; R16(0xCC00002A) = hi >> 16;
    R16(0xCC00002C) = lo & 0xFFFF; R16(0xCC00002E) = lo >> 16;
    R16(0xCC000030) = 0; R16(0xCC000032) = 0;
    R16(0xCC000034) = b & 0xFFFF; R16(0xCC000036) = b >> 16;
    R16(0xCC000038) = b & 0xFFFF; R16(0xCC00003A) = b >> 16;
    R32(0xCC00300C) = b; R32(0xCC003010) = e + 4; R32(0xCC003014) = b;
    u32 hid2; __asm__ volatile("mfspr %0, 920" : "=r"(hid2));
    hid2 |= 0x40000000u; __asm__ volatile("mtspr 920, %0" :: "r"(hid2));
    __asm__ volatile("mtspr 921, %0" :: "r"(0x0C008000u));
    __asm__ volatile("isync" ::: "memory");
    R16(0xCC000002) = 0x0011;
}



static const float IDENT34[12] = {1,0,0,0, 0,1,0,0, 0,0,1,0};
static inline void gx_setup_2d(int w, int h) {

    for (u32 r = 1; r <= 4; r++) gx_bp(r, 0x666666);
    gx_bp(0x53, 0x595000); gx_bp(0x54, 0x000015);
    gx_bp(0x43, 0x000000);
    gx_bp(0x40, 0x000000);
    gx_bp(0x41, 0x000018);
    gx_bp(0xF3, 0x3F0000);
    gx_bp(0xF6, 0x000004); gx_bp(0xF7, 0x00000E);
    gx_bp(0xF8, 0x000004); gx_bp(0xF9, 0x00000E); gx_bp(0xFA, 0x000004); gx_bp(0xFB, 0x00000E); gx_bp(0xFC, 0x000004); gx_bp(0xFD, 0x00000E);
    gx_bp(0x20, (342 << 12) | 342);
    gx_bp(0x21, ((u32)(342 + w - 1) << 12) | (u32)(342 + h - 1));
    gx_bp(0x59, (342 >> 1) << 10 | (342 >> 1));
    gx_xf(0x1005, 0);
    gx_xf_floats(0x0000, IDENT34, 12);
    gx_xf_floats(0x00F0, IDENT34, 12);
    gx_xf(0x1018, 0 | 60 << 6 | 60 << 12 | 60 << 18 | 60 << 24);
    gx_cp(0x30, 0 | 60 << 6 | 60 << 12 | 60 << 18 | 60 << 24);
    float vp[6] = { w / 2.0f, -h / 2.0f, 16777215.0f, 342.0f + w / 2.0f, 342.0f + h / 2.0f, 16777215.0f };
    gx_xf_floats(0x101A, vp, 6);
    float pr[7] = { 2.0f / w, -1.0f, -2.0f / h, 1.0f, -1.0f, 0.0f, 0 };
    union { float f; u32 u; } t1; t1.u = 1; pr[6] = t1.f;
    gx_xf_floats(0x1020, pr, 7);
}


static inline void gx_vertex_colour_channel(void) {
    gx_xf(0x1009, 1);
    gx_xf(0x100E, 0x0001);
    gx_xf(0x1010, 0x0001);
}


static inline void gx_tev_one_stage(int texture, int ntexgen) {
    gx_bp(0x00, (u32)ntexgen | 1 << 4 | 0 << 10);
    gx_bp(0x28, texture ? (0 | 0 << 3 | 1 << 6 | 0 << 7) : (7 | 7 << 3 | 0 << 6 | 0 << 7));
    gx_bp(0xC0, texture ? 0x08FFF8 : 0x08FFFA);
    gx_bp(0xC1, texture ? 0x08FFC0 : 0x08FFD0);
}


static inline void gx_format_pos_colour(void) {
    gx_cp(0x50, 1 << 9 | 1 << 13);
    gx_cp(0x60, 0);
    gx_cp(0x70, 0 | 4 << 1 | 1 << 13 | 5 << 14);
    gx_xf(0x1008, 1);
    gx_xf(0x103F, 0);
}
static inline void gx_format_pos_tex(void) {
    gx_cp(0x50, 1 << 9);
    gx_cp(0x60, 1);
    gx_cp(0x70, 0 | 4 << 1 | 1 << 21 | 4 << 22);
    gx_xf(0x1008, 0 | 1 << 4);
    gx_xf(0x103F, 1);
    gx_xf(0x1040, 5 << 7);
    gx_xf(0x1050, 61);
}

static inline void gx_quad_colour(float x0, float y0, float x1, float y1, u32 rgba) {
    WGP8(0x80); WGP16(4);
    WGPF(x0); WGPF(y0); WGP32(rgba);
    WGPF(x1); WGPF(y0); WGP32(rgba);
    WGPF(x1); WGPF(y1); WGP32(rgba);
    WGPF(x0); WGPF(y1); WGP32(rgba);
}
static inline void gx_quad_tex(float x0, float y0, float x1, float y1) {
    WGP8(0x80); WGP16(4);
    WGPF(x0); WGPF(y0); WGPF(0); WGPF(0);
    WGPF(x1); WGPF(y0); WGPF(1); WGPF(0);
    WGPF(x1); WGPF(y1); WGPF(1); WGPF(1);
    WGPF(x0); WGPF(y1); WGPF(0); WGPF(1);
}


static inline void gx_texture0(u32 addr, int w, int h, int fmt) {
    gx_bp(0x80, 0 | 0 << 2 | 0 << 4 | 0 << 5);
    gx_bp(0x84, 0);
    gx_bp(0x88, (u32)(w - 1) | (u32)(h - 1) << 10 | (u32)fmt << 20);
    gx_bp(0x8C, 0 | 3 << 15 | 3 << 18);
    gx_bp(0x90, 0x4000 >> 5 | 3 << 15 | 3 << 18);
    gx_bp(0x94, (addr & 0x01FFFFFFu) >> 5);
    gx_bp(0x30, (u32)(w - 1)); gx_bp(0x31, (u32)(h - 1));
}

static inline void gx_clear_colour(u32 rgba) {
    gx_bp(0x4F, (rgba & 0xFF) << 8 | rgba >> 24); gx_bp(0x50, (rgba >> 8) & 0xFFFF); gx_bp(0x51, 0xFFFFFF);
}


static inline void gx_copy_tex(int x, int y, int w, int h, u32 dst, int fmt, int intensity, int half, int clear) {
    gx_bp(0x49, (u32)x | (u32)y << 10);
    gx_bp(0x4A, (u32)(w - 1) | (u32)(h - 1) << 10);
    gx_bp(0x4B, (dst & 0x01FFFFFFu) >> 5);
    int bw = half ? w / 2 : w, bpp = (fmt == 1) ? 1 : 2;
    int blocks = (fmt == 1) ? (bw + 7) / 8 : (bw + 3) / 4;
    (void)bpp;
    gx_bp(0x4D, (u32)blocks);
    gx_bp(0x52, (u32)((fmt & 7) << 4 | ((fmt >> 3) & 1) << 3 | (half ? 1 << 9 : 0) | (clear ? 1 << 11 : 0) | (intensity ? 1 << 15 : 0) | 1 << 16 | 3));
}
static inline void gx_copy_xfb(u32 xfb, int w, int h, int clear) {
    gx_bp(0x49, 0); gx_bp(0x4A, (u32)(w - 1) | (u32)(h - 1) << 10);
    gx_bp(0x4B, (xfb & 0x01FFFFFFu) >> 5);
    gx_bp(0x4D, (u32)(w * 2 / 32));
    gx_bp(0x4E, 256);
    gx_bp(0x52, 1 << 14 | (clear ? 1 << 11 : 0) | 3);
}
static inline void gx_draw_done(void) { gx_bp(0x45, 2); gx_flush(); }
#endif
