



#ifndef SP_H
#define SP_H
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32; typedef signed int s32;

#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))


#define XFB_W 640
#define XFB_H 480
#define XFB_ADDR 0x80600000u

static inline void dcache_flush(void *p, u32 n) {
    u32 a = (u32)p & ~31u, e = (u32)p + n;
    for (; a < e; a += 32) __asm__ volatile("dcbf 0,%0" :: "r"(a) : "memory");
    __asm__ volatile("sync" ::: "memory");
}

static inline void vi_init(u32 xfb) {
    u32 phys = xfb & 0x01FFFFFFu;
    R16(0xCC002002) = 0x0002;
    R16(0xCC002002) = 0x0000;
    R16(0xCC002000) = (240 << 4) | 6;
    R32(0xCC002004) = 0x476901ADu;
    R32(0xCC002008) = 0x02EA5140u;
    R32(0xCC00200C) = 0x00030018u;
    R32(0xCC002010) = 0x00020019u;
    R32(0xCC002014) = 0x410C410Cu;
    R32(0xCC002018) = 0x40ED40EDu;
    R32(0xCC00201C) = 0x10000000u | (phys >> 5);
    R32(0xCC002024) = 0x10000000u | ((phys + XFB_W * 2) >> 5);
    R16(0xCC002048) = (u16)((XFB_W / 16) << 8 | (XFB_W / 16) * 2);
    R16(0xCC00204A) = 0x0100;
    R16(0xCC00206C) = 0x0000;
    R16(0xCC002002) = 0x0001;
}

static inline void vi_show(u32 xfb) {
    u32 phys = xfb & 0x01FFFFFFu;
    R32(0xCC00201C) = 0x10000000u | (phys >> 5);
    R32(0xCC002024) = 0x10000000u | ((phys + XFB_W * 2) >> 5);
}
static inline u32 vi_field(void) { return R16(0xCC00202C) & 0x7FF; }
static inline void vi_wait_fields(int n) {
    while (n-- > 0) { while (vi_field() < 200) {} while (vi_field() >= 200) {} }
}



static inline u32 sp_yuv(int r, int g, int b) {
    int y = (66 * r + 129 * g + 25 * b + 128) / 256 + 16;
    int u = (-38 * r - 74 * g + 112 * b + 128) / 256 + 128;
    int v = (112 * r - 94 * g - 18 * b + 128) / 256 + 128;
    return (u32)y << 24 | (u32)u << 16 | (u32)y << 8 | (u32)v;
}
#endif
