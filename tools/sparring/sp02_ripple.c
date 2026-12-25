






#include "gx.h"
#define BASE 0x80800000u
#define IND1 0x80801000u
#define IND2 0x80803000u
static void checker(void) {
    volatile u8 *p = (volatile u8 *)BASE;
    for (int ty = 0; ty < 64; ty += 4) for (int tx = 0; tx < 64; tx += 8)
        for (int y = ty; y < ty + 4; y++) for (int x = tx; x < tx + 8; x++) *p++ = ((x / 8 + y / 8) & 1) ? 255 : 0;
    dcache_flush((void *)BASE, 64 * 64);
}
static void fill(u32 a, u8 v) {
    for (u32 i = 0; i < 64 * 64 * 2; i++) ((volatile u8 *)a)[i] = v;
    dcache_flush((void *)a, 64 * 64 * 2);
}
static void texmap(int m, u32 addr, int fmt, u32 tmem) {
    gx_bp(0x80 + (u32)m, 0);
    gx_bp(0x84 + (u32)m, 0);
    gx_bp(0x88 + (u32)m, 63 | 63 << 10 | (u32)fmt << 20);
    gx_bp(0x8C + (u32)m, tmem >> 5 | 3 << 15 | 3 << 18);
    gx_bp(0x90 + (u32)m, (tmem + 0x4000) >> 5 | 3 << 15 | 3 << 18);
    gx_bp(0x94 + (u32)m, (addr & 0x01FFFFFFu) >> 5);
}
static void matrix(int m, int a00, int a10, int a01, int a11, int a02, int a12, int exp) {
    u32 b = 0x06 + 3 * (u32)m;
    gx_bp(b,     ((u32)a00 & 0x7FF) | ((u32)a10 & 0x7FF) << 11 | ((u32)exp & 3) << 22);
    gx_bp(b + 1, ((u32)a01 & 0x7FF) | ((u32)a11 & 0x7FF) << 11 | ((u32)(exp >> 2) & 3) << 22);
    gx_bp(b + 2, ((u32)a02 & 0x7FF) | ((u32)a12 & 0x7FF) << 11 | ((u32)(exp >> 4) & 3) << 22);
}
int main(void) {
    vi_init(XFB_ADDR);
    gx_init_fifo();
    gx_setup_2d(XFB_W, XFB_H);
    gx_clear_colour(0x202020FFu);
    checker(); fill(IND1, 160); fill(IND2, 96);
    gx_tev_one_stage(1, 1); gx_format_pos_tex();
    gx_xf(0x1009, 1); gx_xf(0x100E, 0); gx_xf(0x1010, 0);
    gx_bp(0x00, 1 | 1 << 4 | 0 << 10 | 1 << 16);
    gx_bp(0x30, 63); gx_bp(0x31, 63);
    gx_bp(0x27, 1 | 0 << 3);
    gx_bp(0x25, 0);
    matrix(0, 512, 0, 0, 0, 0, 0, 15);
    matrix(1, 0, 0, 0, 512, 0, 0, 15);
    texmap(0, BASE, 1, 0x00000);
    texmap(1, IND1, 3, 0x08000);
    for (;;) {
        gx_copy_xfb(XFB_ADDR, XFB_W, XFB_H, 1);
        gx_bp(0x10, 0);
        gx_quad_tex(64, 96, 192, 224);
        gx_bp(0x66, 0x001000 | 0x3FF);
        texmap(1, IND1, 3, 0x08000);
        gx_bp(0x10, 0 | 0 << 2 | 3 << 4 | 1 << 9);
        gx_quad_tex(256, 96, 384, 224);
        gx_bp(0x66, 0x001000 | 0x3FF);
        texmap(1, IND2, 3, 0x08000);
        gx_bp(0x10, 0 | 0 << 2 | 3 << 4 | 2 << 9);
        gx_quad_tex(448, 96, 576, 224);
        gx_copy_xfb(XFB_ADDR, XFB_W, XFB_H, 0);
        gx_draw_done();
        vi_wait_fields(2);
        vi_show(XFB_ADDR);
    }
}
