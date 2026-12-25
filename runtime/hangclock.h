





#ifndef HANGCLOCK_H
#define HANGCLOCK_H
static inline int hang_due(unsigned long long *since, unsigned long long now, unsigned long long limit) {
    if (!*since || now < *since) { *since = now ? now : 1; return 0; }
    return limit && now - *since > limit;
}
#endif
