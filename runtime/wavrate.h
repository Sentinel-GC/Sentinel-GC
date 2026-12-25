
#ifndef WAVRATE_H
#define WAVRATE_H
#include <stdint.h>
typedef struct { uint32_t frac; int16_t prev[2]; int have; } WavRate;
int wavrate_put(WavRate *st, const int16_t *in, int n, int in_rate, int out_rate, int16_t *out, int cap);
#endif
