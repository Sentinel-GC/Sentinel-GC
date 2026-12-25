





#pragma once
#define SOBJ_N 16
#define SX_BED 12
#define SX_ALL (SX_BED + 2 * SOBJ_N)
#define SOBJ_POS0 1000


#define SOBJ_EL_MAX 9
static inline int sobj_pos(int az, int el10) { return SOBJ_POS0 + az + 1000 * (el10 < 0 ? 0 : el10 > SOBJ_EL_MAX ? SOBJ_EL_MAX : el10); }
static inline int sobj_el10(int pos) { return pos < 500 ? 0 : (pos - 500) / 1000; }
static inline int sobj_az(int pos) { return pos - SOBJ_POS0 - 1000 * sobj_el10(pos); }


static inline int sobj_el_for_share(int h) {
    static const short edge[9] = {31, 274, 732, 1348, 2048, 2748, 3364, 3822, 4065};
    int e = 0; while (e < 9 && h >= edge[e]) e++; return e;
}



static inline void sobj_pan(int pos, int v, int *l, int *r) {
    int az = sobj_az(pos); if (az > 180) az -= 360; if (az < -180) az += 360;
    if (az > 90) az = 180 - az; else if (az < -90) az = -180 - az;
    float p = az / 90.0f, gl = (1 - p) / 2 + 0.2071f * (1 - p * p), gr = (1 + p) / 2 + 0.2071f * (1 - p * p);
    *l += (int)(v * gl); *r += (int)(v * gr);
}
