







#include "gx.h"
#define AMB 0x282828FFu
#define LIGHT 0xA07850FFu
static void light(int i, u32 rgba, const float a[3], const float k[3], const float pos[3], const float dir[3]) {
    u32 b = 0x0600 + 16 * (u32)i;
    gx_xf(b + 3, rgba);
    gx_xf_floats(b + 4, a, 3);
    gx_xf_floats(b + 7, k, 3);
    gx_xf_floats(b + 10, pos, 3);
    gx_xf_floats(b + 13, dir, 3);
}


static void chan(int lit, int mask, int diffuse, int attn) {
    gx_xf(0x100E, 0 | (lit ? 1u << 1 : 0) | (u32)(mask & 15) << 2 | 0 << 6 | (u32)diffuse << 7 | (u32)attn << 9);
}
static const float N1[3] = {0, 0, 1}, N60[3] = {0.8660254f, 0, 0.5f}, NBACK[3] = {0, 0, -1};
static void quad(float x0, float y0, const float n[3]) {
    WGP8(0x80); WGP16(4);
    float x1 = x0 + 120, y1 = y0 + 160;
    float p[4][2] = {{x0, y0}, {x1, y0}, {x1, y1}, {x0, y1}};
    for (int v = 0; v < 4; v++) { WGPF(p[v][0]); WGPF(p[v][1]); WGPF(n[0]); WGPF(n[1]); WGPF(n[2]); }
}
int main(void) {
    vi_init(XFB_ADDR);
    gx_init_fifo();
    gx_setup_2d(XFB_W, XFB_H);
    gx_clear_colour(0x202020FFu);
    gx_tev_one_stage(0, 0);
    gx_cp(0x50, 1 << 9 | 1 << 11);
    gx_cp(0x60, 0);
    gx_cp(0x70, 0 | 4 << 1 | 0 << 9 | 4 << 10);
    gx_xf(0x1008, 0 | 1 << 2);
    gx_xf(0x103F, 0);
    static const float NM[9] = {1, 0, 0, 0, 1, 0, 0, 0, 1};
    gx_xf_floats(0x0400, NM, 9);
    gx_xf(0x1009, 1);
    gx_xf(0x100A, AMB); gx_xf(0x100C, 0xFFFFFFFFu);
    gx_xf(0x1010, 0);
    static const float A1[3] = {1, 0, 0}, K1[3] = {1, 0, 0}, ASPEC[3] = {0, 0, 1};
    static const float FAR[3] = {320, 240, 1.0e7f}, H[3] = {0, 0, 1};
    for (;;) {
        gx_copy_xfb(XFB_ADDR, XFB_W, XFB_H, 1);
        light(0, LIGHT, A1, K1, FAR, H);
        chan(1, 0, 2, 2); quad(30, 60, N1);
        chan(1, 1, 2, 2); quad(180, 60, N1);
        quad(330, 60, N60);
        quad(480, 60, NBACK);
        light(0, LIGHT, ASPEC, K1, FAR, H);
        chan(1, 1, 0, 1); quad(30, 260, N1);
        quad(180, 260, N60);
        quad(330, 260, NBACK);
        gx_copy_xfb(XFB_ADDR, XFB_W, XFB_H, 0);
        gx_draw_done();
        vi_wait_fields(2);
        vi_show(XFB_ADDR);
    }
}
