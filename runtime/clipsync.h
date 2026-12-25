
#ifndef CLIPSYNC_H
#define CLIPSYNC_H
#include <stdint.h>
#include "wavrate.h"
typedef struct { WavRate wr; double lag; unsigned long long written, silence, stretched; int started; } ClipSync;
int clipsync_put(ClipSync *st, const int16_t *in, int n, int rate, unsigned long long clock, int16_t *out, int cap);
#endif
