




#ifndef SHOTSCORE_H
#define SHOTSCORE_H
#include <math.h>
#define SHOT_DARK 26.0
#define SHOT_FLAT 12.0

static inline void shot_score(const unsigned char *rgb, int w, int h, int stride, double *mean, double *spread) {
    double s = 0, s2 = 0; int n = 0;
    for (int gy = 0; gy < 24; gy++) for (int gx = 0; gx < 32; gx++) {
        int x = (2 * gx + 1) * w / 64, y = (2 * gy + 1) * h / 48;
        const unsigned char *p = rgb + (size_t)y * stride + (size_t)x * 3;
        double l = 0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2];
        s += l; s2 += l * l; n++;
    }
    *mean = n ? s / n : 0;
    double v = n ? s2 / n - *mean * *mean : 0;
    *spread = v > 0 ? sqrt(v) : 0;
}
static inline int shot_poor(const unsigned char *rgb, int w, int h, int stride) {
    double m, sd; shot_score(rgb, w, h, stride, &m, &sd);
    return m < SHOT_DARK || sd < SHOT_FLAT;
}
#endif
