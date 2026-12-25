







#ifndef CLIPADJ_H
#define CLIPADJ_H
#include <math.h>
#include <stddef.h>
static float clip_gl[256];
static float clip_gl_k = -1e9f;
#if defined(__SSE2__) && !defined(CLIP_ADJ_SCALAR)
#include <emmintrin.h>
#endif
static void clip_adjust(unsigned char *rgba, size_t n, const float a[8]) {
    if (clip_gl_k != a[2]) { clip_gl_k = a[2]; float e = exp2f(-a[2]); for (int i = 0; i < 256; i++) clip_gl[i] = powf(i / 255.0f, e); }
    const float br = a[0], ct = 1 + a[1], sat = 1 + a[3], sh = a[5] * 0.3f, hi = a[6] * 0.3f;
    const float k0 = (1 + 0.08f * a[4]) * 255, k2 = (1 - 0.08f * a[4]) * 255;
    size_t i = 0;
#if defined(__SSE2__) && !defined(CLIP_ADJ_SCALAR)
    const __m128 Z = _mm_setzero_ps(), O = _mm_set1_ps(1), T = _mm_set1_ps(3), H = _mm_set1_ps(0.5f), M = _mm_set1_ps(255),
                 WR = _mm_set1_ps(0.299f), WG = _mm_set1_ps(0.587f), WB = _mm_set1_ps(0.114f), D = _mm_set1_ps(1 / 0.55f), P45 = _mm_set1_ps(0.45f),
                 SH = _mm_set1_ps(sh), HI = _mm_set1_ps(hi), CT = _mm_set1_ps(ct), BR = _mm_set1_ps(br + 0.5f), SAT = _mm_set1_ps(sat),
                 K0 = _mm_set1_ps(k0), K1 = _mm_set1_ps(255), K2 = _mm_set1_ps(k2);
    for (; i + 4 <= n; i += 4) {
        unsigned char *p = rgba + 4 * i;
        __m128 r = _mm_setr_ps(clip_gl[p[0]], clip_gl[p[4]], clip_gl[p[8]], clip_gl[p[12]]);
        __m128 g = _mm_setr_ps(clip_gl[p[1]], clip_gl[p[5]], clip_gl[p[9]], clip_gl[p[13]]);
        __m128 b = _mm_setr_ps(clip_gl[p[2]], clip_gl[p[6]], clip_gl[p[10]], clip_gl[p[14]]);
        __m128 l = _mm_add_ps(_mm_add_ps(_mm_mul_ps(WR, r), _mm_mul_ps(WG, g)), _mm_mul_ps(WB, b));
        __m128 t1 = _mm_min_ps(_mm_max_ps(_mm_mul_ps(l, D), Z), O), t2 = _mm_min_ps(_mm_max_ps(_mm_mul_ps(_mm_sub_ps(l, P45), D), Z), O);
        __m128 s1 = _mm_mul_ps(SH, _mm_sub_ps(O, _mm_mul_ps(_mm_mul_ps(t1, t1), _mm_sub_ps(T, _mm_add_ps(t1, t1)))));
        __m128 s2p = _mm_add_ps(O, _mm_mul_ps(HI, _mm_mul_ps(_mm_mul_ps(t2, t2), _mm_sub_ps(T, _mm_add_ps(t2, t2)))));
        __m128 A = _mm_mul_ps(_mm_mul_ps(_mm_sub_ps(O, s1), s2p), CT);
        __m128 B = _mm_add_ps(_mm_mul_ps(_mm_sub_ps(_mm_mul_ps(s1, s2p), H), CT), BR);
        __m128 l2 = _mm_add_ps(_mm_mul_ps(A, l), B), As = _mm_mul_ps(A, SAT);
        __m128i R = _mm_cvttps_epi32(_mm_add_ps(_mm_min_ps(_mm_max_ps(_mm_mul_ps(_mm_add_ps(l2, _mm_mul_ps(As, _mm_sub_ps(r, l))), K0), Z), M), H));
        __m128i G = _mm_cvttps_epi32(_mm_add_ps(_mm_min_ps(_mm_max_ps(_mm_mul_ps(_mm_add_ps(l2, _mm_mul_ps(As, _mm_sub_ps(g, l))), K1), Z), M), H));
        __m128i Bq = _mm_cvttps_epi32(_mm_add_ps(_mm_min_ps(_mm_max_ps(_mm_mul_ps(_mm_add_ps(l2, _mm_mul_ps(As, _mm_sub_ps(b, l))), K2), Z), M), H));
        __m128i A8 = _mm_and_si128(_mm_loadu_si128((const __m128i *)p), _mm_set1_epi32((int)0xFF000000u));
        __m128i px = _mm_or_si128(_mm_or_si128(R, _mm_slli_epi32(G, 8)), _mm_or_si128(_mm_slli_epi32(Bq, 16), A8));
        _mm_storeu_si128((__m128i *)p, px);
    }
#endif
    for (; i < n; i++) {
        unsigned char *p = rgba + 4 * i;
        float r = clip_gl[p[0]], g = clip_gl[p[1]], b = clip_gl[p[2]];
        float l = 0.299f * r + 0.587f * g + 0.114f * b;
        float t1 = l * (1 / 0.55f), t2 = (l - 0.45f) * (1 / 0.55f);
        t1 = t1 < 0 ? 0 : t1 > 1 ? 1 : t1; t2 = t2 < 0 ? 0 : t2 > 1 ? 1 : t2;
        float s1 = sh * (1 - t1 * t1 * (3 - 2 * t1)), s2p = 1 + hi * (t2 * t2 * (3 - 2 * t2));
        float A = (1 - s1) * s2p * ct, B = (s1 * s2p - 0.5f) * ct + br + 0.5f, l2 = A * l + B, As = A * sat;
        float v[3] = {(l2 + As * (r - l)) * k0, (l2 + As * (g - l)) * 255, (l2 + As * (b - l)) * k2};
        for (int c = 0; c < 3; c++) p[c] = (unsigned char)(int)((v[c] < 0 ? 0 : v[c] > 255 ? 255 : v[c]) + 0.5f);
    }
}
#endif
