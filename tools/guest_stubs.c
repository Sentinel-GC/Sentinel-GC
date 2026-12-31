




#include "ppc.h"
GuestFn lookup_function(u32 a) { (void)a; return 0; }
void rt_code_changed(void) {}
volatile int g_irq_check;
int g_idle_skip; void idle_spin(u32 pc) { (void)pc; }
unsigned long long g_polls, g_poll_target = ~0ull;
int g_rr_direct;
unsigned long long rr_ticks(unsigned long long real) { return real; }
volatile unsigned g_irq_taken; unsigned long long g_irq_rechecks;
volatile int g_resume; u32 resume_take(Ctx *c, u32 fn) { (void)c; (void)fn; return 0; } void resume_miss(u32 pc) { (void)pc; } int resume_sj_rearm(u32 s) { (void)s; return 0; } void resume_sj_bind(void *jb) { (void)jb; } void resume_irq_park(Ctx *c) { (void)c; } u32 resume_next_addr(u32 a) { return a; }
void audit_irq_hook(Ctx *c) __attribute__((weak));
void ppc_check_irq(Ctx *c) { g_irq_check = 0; if (audit_irq_hook) audit_irq_hook(c); }
void dec_write(u32 v) { (void)v; }
u32 dec_read(void) { return 0; }
u32 mmio_read(u32 a, int s) { (void)a; (void)s; return 0; }
void mmio_write(u32 a, u32 v, int s) { (void)a; (void)v; (void)s; }
void stat_fault(u32 a) { (void)a; }
int g_gather_resets;
void gx_gather_reset(void) { g_gather_resets++; }

void rel_explain_miss(u32 addr) { (void)addr; }
int g_mmu_on;
u8 *mmu_ptr(u32 ea, int size, int write) { (void)ea; (void)size; (void)write; return 0; }
void mmu_set_sdr1(u32 v) { (void)v; }
void interp_call(Ctx *c, u32 pc) { (void)c; (void)pc; }
void interp_call_ret(Ctx *c, u32 pc, u32 ret_) { (void)c; (void)pc; (void)ret_; }
int g_interp_cont;
int g_pf_hook_stall = 1;


void gx_store_slow(u32 a, u32 v, int s) { mmio_write(a, v, s); }
