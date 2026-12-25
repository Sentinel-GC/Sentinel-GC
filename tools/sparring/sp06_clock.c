







#include "sp.h"
static inline u32 tbl(void) { u32 v; __asm__ volatile("mftb %0" : "=r"(v)); return v; }
static inline u32 dec(void) { u32 v; __asm__ volatile("mfdec %0" : "=r"(v)); return v; }
static inline void set_dec(u32 v) { __asm__ volatile("mtdec %0" :: "r"(v)); }
#define TICKS_PER_FRAME 1351351.0f


static void bar(u32 *xfb, int row, int len) {
    if (len < 0) len = 0;
    if (len > XFB_W) len = XFB_W;
    u32 on = sp_yuv(255, 255, 255), off = sp_yuv(0, 0, 0);
    for (int y = 60 + row * 140; y < 60 + row * 140 + 80; y++)
        for (int x = 0; x < XFB_W / 2; x++)
            xfb[y * (XFB_W / 2) + x] = (2 * x + 1 < len) ? on : off;
}
int main(void) {
    u32 *xfb = (u32 *)XFB_ADDR;
    u32 bg = sp_yuv(32, 32, 32);
    for (int i = 0; i < XFB_W * XFB_H / 2; i++) xfb[i] = bg;
    dcache_flush(xfb, XFB_W * XFB_H * 2);
    vi_init(XFB_ADDR);
    for (;;) {
        vi_wait_fields(1);
        set_dec(0x7FFFFFFFu);
        u32 t0 = tbl(), d0 = dec();
        vi_wait_fields(60);
        u32 t1 = tbl(), d1 = dec();
        float tb = (float)(t1 - t0) / 60.0f, dc = (float)(d0 - d1) / 60.0f;
        bar(xfb, 0, (int)(320.0f * tb / TICKS_PER_FRAME + 0.5f));
        bar(xfb, 1, (int)(320.0f * dc / TICKS_PER_FRAME + 0.5f));
        bar(xfb, 2, 320);
        dcache_flush(xfb, XFB_W * XFB_H * 2);
        vi_show(XFB_ADDR);
    }
}
