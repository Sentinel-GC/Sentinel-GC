

#include "sp.h"
static const u8 BARS[8][3] = {{255,255,255},{255,255,0},{0,255,255},{0,255,0},{255,0,255},{255,0,0},{0,0,255},{0,0,0}};
int main(void) {
    u32 *xfb = (u32 *)XFB_ADDR;
    for (int y = 0; y < XFB_H; y++)
        for (int x = 0; x < XFB_W / 2; x++) {
            const u8 *c = BARS[(x * 2) / (XFB_W / 8)];
            xfb[y * (XFB_W / 2) + x] = sp_yuv(c[0], c[1], c[2]);
        }
    dcache_flush(xfb, XFB_W * XFB_H * 2);
    vi_init(XFB_ADDR);
    for (;;) { vi_wait_fields(1); vi_show(XFB_ADDR); }
}
