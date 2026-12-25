









#include "sp.h"
static inline u32 tbl(void) { u32 v; __asm__ volatile("mftb %0" : "=r"(v)); return v; }
static void bar(u32 *xfb, int row, int len) {
    if (len < 0) len = 0;
    if (len > XFB_W) len = XFB_W;
    u32 on = sp_yuv(255, 255, 255), off = sp_yuv(0, 0, 0);
    for (int y = 40 + row * 110; y < 40 + row * 110 + 70; y++)
        for (int x = 0; x < XFB_W / 2; x++)
            xfb[y * (XFB_W / 2) + x] = (2 * x + 1 < len) ? on : off;
}
#define DI(n) R32(0xCC002030 + 4 * (n))
int main(void) {
    u32 *xfb = (u32 *)XFB_ADDR;
    u32 bg = sp_yuv(32, 32, 32);
    for (int i = 0; i < XFB_W * XFB_H / 2; i++) xfb[i] = bg;
    dcache_flush(xfb, XFB_W * XFB_H * 2);
    vi_init(XFB_ADDR);
    const u32 hlw = R32(0xCC002004) & 0x1FF;
    const u32 arm0 = 0x10000000u | 1u << 16 | 1u, arm1 = 0x10000000u | 264u << 16 | 1u;
    const u32 arm2 = 0x10000000u | 263u << 16 | (hlw + 1);
    DI(3) = 0;
    for (;;) {
        DI(0) = arm0; DI(1) = arm1; DI(2) = arm2;
        int n0 = 0, n1 = 0, n2 = 0, both = 0;
        u32 t0 = tbl();
        while (tbl() - t0 < 81000000u) {
            u32 a = DI(0) & 0x80000000u, c = DI(2) & 0x80000000u;
            if (a && c) both++;
            if (a) { n0++; DI(0) = arm0; }
            if (DI(1) & 0x80000000u) { n1++; DI(1) = arm1; }
            if (c) { n2++; DI(2) = arm2; }
        }
        bar(xfb, 0, (n0 * 320 + 30) / 60);
        bar(xfb, 1, (n1 * 320 + 30) / 60);
        bar(xfb, 2, (n2 * 320 + 30) / 60);
        bar(xfb, 3, both * 320 / 60);
        dcache_flush(xfb, XFB_W * XFB_H * 2);
        vi_show(XFB_ADDR);
    }
}
