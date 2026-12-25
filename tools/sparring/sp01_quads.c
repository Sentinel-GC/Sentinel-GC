


#include "gx.h"
static const struct { float x0, y0, x1, y1; u32 c; } Q[4] = {
    { 40,  40, 280, 200, 0xC86432FFu},
    {360,  40, 600, 200, 0x20E040FFu},
    { 40, 280, 280, 440, 0x3050F0FFu},
    {360, 280, 600, 440, 0xFFFFFFFFu},
};
int main(void) {
    vi_init(XFB_ADDR);
    gx_init_fifo();
    gx_setup_2d(XFB_W, XFB_H);
    gx_vertex_colour_channel();
    gx_tev_one_stage(0, 0);
    gx_format_pos_colour();
    gx_clear_colour(0x202020FFu);
    for (;;) {
        gx_copy_xfb(XFB_ADDR, XFB_W, XFB_H, 1);
        for (int i = 0; i < 4; i++) gx_quad_colour(Q[i].x0, Q[i].y0, Q[i].x1, Q[i].y1, Q[i].c);
        gx_copy_xfb(XFB_ADDR, XFB_W, XFB_H, 0);
        gx_draw_done();
        vi_wait_fields(2);
        vi_show(XFB_ADDR);
    }
}
