

#ifndef POLLFAST_H
#define POLLFAST_H
#if defined(__x86_64__) || defined(__i386__)
#include <x86intrin.h>
static inline unsigned long long pf_cycles(void) { return __rdtsc(); }
#else
static inline unsigned long long pf_cycles(void) { return 0; }
#endif

extern unsigned long long g_pf_checks, g_pf_ticks, g_pf_clk_chk, g_pf_clk_mftb, g_pf_clk_other, g_pf_cyc_chk, g_pf_cyc_mftb;
extern unsigned long long g_pf_mmw[256], g_pf_mmw_pipe;
extern int g_pf_in_chk;

extern int g_poll_fast;
extern int g_pf_once; extern u64 g_pf_now;
extern int g_pf_hook_probe, g_pf_hook_state, g_pf_hook_field, g_pf_hook_stall;




#ifdef _WIN32
#define PF_HOOK_DECL(f) extern int f
#define PF_HOOK_HAVE(f) 1
#else
#define PF_HOOK_DECL(f) extern int f __attribute__((weak))
#define PF_HOOK_HAVE(f) (&(f) != 0)
#endif
#define PF_HOOK_SET(f) do { if (PF_HOOK_HAVE(f)) __atomic_store_n(&(f), 1, __ATOMIC_SEQ_CST); } while (0)
#define PF_HOOK_CLEAR(f) do { if (PF_HOOK_HAVE(f)) __atomic_store_n(&(f), 0, __ATOMIC_SEQ_CST); } while (0)
#endif
