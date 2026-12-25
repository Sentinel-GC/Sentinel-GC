





#include "gx.h"
#define TA 0x80800000u
#define TB 0x80810000u
#define TC 0x80820000u
static const u32 BAR[4] = {0xC86432FFu, 0x20E040FFu, 0x3050F0FFu, 0xFFFFFFFFu};
static void source(float ox, float oy) {
    gx_vertex_colour_channel(); gx_tev_one_stage(0, 0); gx_format_pos_colour();
    for (int i = 0; i < 4; i++) gx_quad_colour(ox + 48 * i, oy, ox + 48 * (i + 1), oy + 128, BAR[i]);
    for (int i = 0; i < 64; i++) gx_quad_colour(ox + 192 + i, oy, ox + 193 + i, oy + 128, (i & 1) ? 0x000000FFu : 0xFFFFFFFFu);
}
static void textured(u32 tex, int w, int h, int fmt, float x, float y) {
    gx_tev_one_stage(1, 1); gx_format_pos_tex(); gx_texture0(tex, w, h, fmt);
    gx_quad_tex(x, y, x + w, y + h);
}
int main(void) {
    vi_init(XFB_ADDR);
    gx_init_fifo();
    gx_setup_2d(XFB_W, XFB_H);
    gx_clear_colour(0x202020FFu);
    for (;;) {
        gx_copy_xfb(XFB_ADDR, XFB_W, XFB_H, 1);
        source(0, 0);
        gx_copy_tex(0, 0, 256, 128, TA, 4, 0, 0, 0);
        gx_copy_tex(0, 0, 256, 128, TB, 4, 0, 1, 0);
        gx_copy_tex(0, 0, 256, 128, TC, 1, 1, 0, 0);
        gx_bp(0x66, 0x001000 | 0x3FF);
        textured(TA, 256, 128, 4, 320, 0);
        textured(TB, 128, 64, 4, 320, 160);
        textured(TC, 256, 128, 1, 0, 160);
        gx_copy_xfb(XFB_ADDR, XFB_W, XFB_H, 0);
        gx_draw_done();
        vi_wait_fields(2);
        vi_show(XFB_ADDR);
    }
}
