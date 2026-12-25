










#ifndef _WIN32
#define _GNU_SOURCE
#endif
#include "prof.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

volatile int g_prof_slot[3];


__thread volatile int *g_prof_phase_p = &g_prof_slot[2];
void prof_register_game_thread(void) { g_prof_phase_p = &g_prof_slot[0]; }
extern unsigned g_vi_fields;
extern volatile int g_in_render;

#define NB (1 << 18)
static uintptr_t keys[NB];
static unsigned meta[NB];
static unsigned counts[NB];
static unsigned long total, lost;
static const char *out_path;
static unsigned prof_from;
#define NSEC 65536
static unsigned short fps[NSEC];
static volatile int active;

static int guest_idle(void) {
    extern unsigned char *g_mem;
    if (!g_mem || g_in_render) return 0;
    const unsigned char *p = g_mem + 0xE4;
    return !(p[0] | p[1] | p[2] | p[3]);
}


static void record_t(uintptr_t pc, unsigned ph, int thread) {
    unsigned f = g_vi_fields;
    if (f < prof_from) return;
    if (ph >= PH_N) ph = PH_GAME;
    if (ph == PH_GAME && !thread && guest_idle()) ph = PH_IDLE;
    ph |= thread == 1 ? 0x80u : thread == 2 ? 0x40u : 0;
    unsigned sec = f / 60;
    if (sec > 0xFFFFFF) sec = 0xFFFFFF;
    unsigned m = ph << 24 | sec;
    total++;
    unsigned h = (unsigned)(((pc >> 2) ^ (m * 0x9E3779B1u)) * 2654435761u) & (NB - 1);
    for (int i = 0; i < 128; i++, h = (h + 1) & (NB - 1)) {
        if (keys[h] == pc && meta[h] == m) { counts[h]++; return; }
        if (!keys[h]) { keys[h] = pc; meta[h] = m; counts[h] = 1; return; }
    }
    lost++;
}
static void record(uintptr_t pc) {
    int t = g_prof_phase_p == &g_prof_slot[0] ? 0 : g_prof_phase_p == &g_prof_slot[1] ? 1 : 2;
    record_t(pc, t == 2 ? PH_GLDRAW : (unsigned)g_prof_phase, t);
}

void prof_frame(void) {
    if (!active) return;
    unsigned s = g_vi_fields / 60;
    if (s < NSEC && fps[s] < 65535) fps[s]++;
}

#ifdef _WIN32
#include <windows.h>
static double now_ms(void) { LARGE_INTEGER f, c; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&c); return c.QuadPart * 1000.0 / f.QuadPart; }
#else
#include <time.h>
static double now_ms(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec * 1e3 + ts.tv_nsec / 1e6; }
#endif
#ifndef _WIN32
#include <signal.h>
#include <sys/time.h>
#include <ucontext.h>
#include <unistd.h>
static void on_prof(int sig, siginfo_t *si, void *uc_) {
    (void)sig; (void)si;
    ucontext_t *uc = uc_;
#if defined(__x86_64__)
    record((uintptr_t)uc->uc_mcontext.gregs[REG_RIP]);
#elif defined(__aarch64__)
    record((uintptr_t)uc->uc_mcontext.pc);
#endif
}
static void start(void) {
    struct sigaction sa; memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = on_prof; sa.sa_flags = SA_SIGINFO | SA_RESTART;
    sigaction(SIGPROF, &sa, 0);
    struct itimerval it = {{0, 1000}, {0, 1000}};
    setitimer(ITIMER_PROF, &it, 0);
}
static void stop(void) { struct itimerval it = {{0, 0}, {0, 0}}; setitimer(ITIMER_PROF, &it, 0); }
static uintptr_t base(void) { extern char __executable_start; return (uintptr_t)&__executable_start; }
static uintptr_t image_base(void) { return 0; }
static const char *clock_kind = "cpu";
void prof_register_gx_thread(void) {}
static unsigned long ticks;
#else
#include <windows.h>
#include <mmsystem.h>
static HANDLE game_thread, sampler;
static volatile HANDLE gx_thread;
static volatile int sampling;
static unsigned long ticks;
void prof_register_gx_thread(void) {
    HANDLE h;
    if (DuplicateHandle(GetCurrentProcess(), GetCurrentThread(), GetCurrentProcess(), &h,
                        THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION, FALSE, 0)) gx_thread = h;
}
static void sample_thread(HANDLE t, int slot) {
    if (SuspendThread(t) == (DWORD)-1) return;
    CONTEXT c; memset(&c, 0, sizeof c);
    c.ContextFlags = CONTEXT_CONTROL;
    if (GetThreadContext(t, &c)) record_t((uintptr_t)c.Rip, (unsigned)g_prof_slot[slot], slot);
    ResumeThread(t);
}
static DWORD WINAPI sampler_main(LPVOID arg) {
    (void)arg;
    timeBeginPeriod(1);
    SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_TIME_CRITICAL);
    while (sampling) {
        Sleep(1);
        ticks++;
        sample_thread(game_thread, 0);
        if (gx_thread) sample_thread(gx_thread, 1);
    }
    timeEndPeriod(1);
    return 0;
}
static void start(void) {
    DuplicateHandle(GetCurrentProcess(), GetCurrentThread(), GetCurrentProcess(), &game_thread,
                    THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION, FALSE, 0);
    sampling = 1;
    sampler = CreateThread(0, 64 << 10, sampler_main, 0, 0, 0);
}
static void stop(void) {
    if (!sampling) return;
    sampling = 0;
    if (sampler && GetCurrentThreadId() != GetThreadId(sampler)) WaitForSingleObject(sampler, 200);
}
static uintptr_t base(void) { return (uintptr_t)GetModuleHandleA(0); }
static uintptr_t image_base(void) {
    const unsigned char *b = (const unsigned char *)GetModuleHandleA(0);
    const IMAGE_NT_HEADERS *nt = (const IMAGE_NT_HEADERS *)(b + ((const IMAGE_DOS_HEADER *)b)->e_lfanew);
    return (uintptr_t)nt->OptionalHeader.ImageBase;
}
static const char *clock_kind = "wall";
#endif

static double t_start, cpu_start;
void prof_init(void) {
    prof_register_game_thread();
    t_start = now_ms();
#ifndef _WIN32
    { struct timespec ts; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &ts); cpu_start = ts.tv_sec * 1e3 + ts.tv_nsec / 1e6; }
#endif
    out_path = getenv("PROFILE");
    if (!out_path || !*out_path) { out_path = 0; return; }
    if (getenv("PROFILE_FROM")) prof_from = (unsigned)atoi(getenv("PROFILE_FROM"));
    active = 1;
    start();
    fprintf(stderr, "[prof] sampling every 1 ms (%s time) -> %s\n", clock_kind, out_path);
}

void prof_dump(void) {
    if (!out_path || !active) return;
    stop();
    active = 0;
    FILE *f = fopen(out_path, "w");
    if (!f) { fprintf(stderr, "[prof] cannot write %s\n", out_path); return; }
    fprintf(f, "# sentinel-profile 2 base %llx imagebase %llx total %lu lost %lu clock %s\n",
            (unsigned long long)base(), (unsigned long long)image_base(), total, lost, clock_kind);





    {
        char exe[1024] = "";
#ifdef _WIN32
        GetModuleFileNameA(NULL, exe, sizeof exe - 1);
#else
        ssize_t n = readlink("/proc/self/exe", exe, sizeof exe - 1); if (n > 0) exe[n] = 0;
#endif
        if (exe[0]) fprintf(f, "# exe %s\n", exe);
    }
    fprintf(f, "# anchor prof_init %llx\n# elapsed_ms %.0f\n", (unsigned long long)(uintptr_t)&prof_init, now_ms() - t_start);


#ifdef _WIN32
    fprintf(f, "# ticks %lu\n", ticks);
#else
    { struct timespec ts; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &ts); fprintf(f, "# cpu_ms %.0f\n", ts.tv_sec * 1e3 + ts.tv_nsec / 1e6 - cpu_start); }
#endif
    for (unsigned s = 0; s < NSEC; s++) if (fps[s]) fprintf(f, "# fps %u %u\n", s, fps[s]);
    for (int i = 0; i < NB; i++)
        if (keys[i]) fprintf(f, "%llx %u %u %u\n", (unsigned long long)keys[i], meta[i] >> 24, meta[i] & 0xFFFFFF, counts[i]);
    fclose(f);
    fprintf(stderr, "[prof] %lu samples written to %s\n", total, out_path);
}
