







#ifndef CHILDGUARD_H
#define CHILDGUARD_H
#ifndef _WIN32
#include <signal.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/prctl.h>
#endif
static inline void rt_child_guard(pid_t parent, unsigned secs) {
    signal(SIGALRM, SIG_DFL);
    alarm(secs ? secs : 5);
#ifdef __linux__
    prctl(PR_SET_PDEATHSIG, SIGKILL);
#endif
    if (getppid() != parent) _exit(4);
}
#endif
#endif
