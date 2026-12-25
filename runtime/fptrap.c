








#ifdef __linux__
#define _GNU_SOURCE 1
#endif
#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#ifdef __linux__
#include <fenv.h>
#include <signal.h>
#include <ucontext.h>
#include <string.h>
#endif

static int fp_limit = -1, fp_count, fp_armed;
static unsigned fp_from;
unsigned long long g_fptraps;

#ifdef __linux__
int feenableexcept(int);
static void fp_handler(int sig, siginfo_t *si, void *ctx) {
    (void)sig;
    ucontext_t *uc = (ucontext_t *)ctx;
    extern u32 g_vi_fields; extern Ctx *g_ctx; extern int main(int, char **);
#if defined(__x86_64__)
    char *pc = (char *)uc->uc_mcontext.gregs[REG_RIP];
    if (uc->uc_mcontext.fpregs) uc->uc_mcontext.fpregs->mxcsr |= 0x1F80;
#else
    char *pc = (char *)si->si_addr;
#endif
    g_fptraps++; fp_count++; fp_armed = 0;
    const char *what = si->si_code == FPE_FLTINV ? "invalid operation (NaN made from numbers)" :
                       si->si_code == FPE_FLTDIV ? "division by zero" : "floating-point exception";
    fprintf(stderr, "[fptrap] #%d %s at main%+ld, VI field %u, guest lr %08x (tools/whowrote.py names main+N)\n",
            fp_count, what, (long)(pc - (char *)main), g_vi_fields, g_ctx ? g_ctx->lr : 0);
}
static void fp_arm(void) {
    feclearexcept(FE_ALL_EXCEPT);
    feenableexcept(FE_INVALID);
    fp_armed = 1;
}
#endif


void fptrap_init(void) {
    const char *e = getenv("FPTRAP");
    fp_limit = e ? (atoi(e) > 0 ? atoi(e) : 20) : 0;
    if (!fp_limit) return;
    const char *f = getenv("FPTRAP_FROM"); fp_from = f ? (unsigned)atoi(f) : 0;
#ifdef __linux__
    struct sigaction sa; memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = fp_handler; sa.sa_flags = SA_SIGINFO;
    sigaction(SIGFPE, &sa, 0);
    if (!fp_from) fp_arm();
    fprintf(stderr, "[fptrap] armed: up to %d NaN-making operations reported%s\n", fp_limit, fp_from ? " (from the given VI field)" : "");
#else
    fprintf(stderr, "[fptrap] not available on this OS (Linux cloud replays only)\n");
#endif
}

void fptrap_field(unsigned field) {
#ifdef __linux__
    if (fp_limit > 0 && !fp_armed && fp_count < fp_limit && field >= fp_from) fp_arm();
#else
    (void)field;
#endif
}
