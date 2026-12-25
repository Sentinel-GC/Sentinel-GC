






#ifndef STACKGUARD_H
#define STACKGUARD_H
#define RT_STACK_SPARE (64u << 10)
#ifdef _WIN32
#include <windows.h>
static inline void rt_stack_reserve(void) { ULONG g = RT_STACK_SPARE; SetThreadStackGuarantee(&g); }
#else
#include <signal.h>
#include <stdlib.h>
#include <sys/mman.h>
static inline void rt_stack_reserve(void) {
    static __thread int done; if (done) return; done = 1;
    stack_t ss; ss.ss_sp = malloc(RT_STACK_SPARE + 16384); ss.ss_size = RT_STACK_SPARE + 16384; ss.ss_flags = 0;
    if (ss.ss_sp) sigaltstack(&ss, 0);
}
static inline void *rt_fiber_stack(size_t n) {
    unsigned char *m = mmap(0, n + RT_STACK_SPARE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_STACK, -1, 0);
    if (m == MAP_FAILED) return 0;
    mprotect(m, RT_STACK_SPARE, PROT_NONE);
    return m + RT_STACK_SPARE;
}
#endif
#endif
