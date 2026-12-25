











#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#ifndef _WIN32
#include <unistd.h>
#endif

int g_bench_drive;
void set_turbo(int t);
extern int g_turbo;
extern unsigned g_vi_fields;
extern unsigned long long g_gpu_draws, g_gpu_prims, g_tex_uploads;
unsigned long long gx_prim_count(void);
void stats_print(void);
void audio_close(void);
void render_dump_now(const char *path);

static int active = -1, phase, hot, secs = 40, prims3d = 3500;
static unsigned min_field;
static double t_phase, t_last;
static unsigned long long prims_last;
static double ft[20000]; static int nft;
static double sum_prim0, sum_present0; static unsigned vi0;
static unsigned long long draws0, gprims0, tex0, cprims0;
extern double g_perf_prim_total, g_perf_present_total;
extern volatile unsigned long long g_idle_samples, g_all_samples;
static unsigned long long idle0, all0;

static double now_s(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec * 1e-9; }
static int cmp(const void *a, const void *b) { double x = *(const double *)a, y = *(const double *)b; return x < y ? -1 : x > y; }

int bench_active(void) {
    if (active < 0) {
        active = getenv("BENCH") != NULL;
        if (active) {
            if (getenv("BENCH_SECS")) secs = atoi(getenv("BENCH_SECS"));
            if (getenv("BENCH_3D_PRIMS")) prims3d = atoi(getenv("BENCH_3D_PRIMS"));
            if (getenv("BENCH_MIN_FIELD")) min_field = (unsigned)atoi(getenv("BENCH_MIN_FIELD"));
            int t = getenv("BENCH_TURBO") ? atoi(getenv("BENCH_TURBO")) : 6;
            set_turbo(t);

            fprintf(stderr, "[bench] settings: BENCH_SECS=%d BENCH_TURBO=%d BENCH_3D_PRIMS=%d BENCH_MIN_FIELD=%u BENCH_NAME=%s\n", secs, t,
                    prims3d, min_field, getenv("BENCH_NAME") ? getenv("BENCH_NAME") : "default");
            fprintf(stderr, "[bench] phase 0: fast-forward x%d through the menus\n", t);
        }
    }
    return active;
}

void bench_frame(void) {
    if (!bench_active()) return;
    double t = now_s();
    unsigned long long pr = gx_prim_count(), dp = pr - prims_last;
    prims_last = pr;
    if (phase == 0) {
        int pad_anchors_pending(void);
        hot = dp > (unsigned long long)prims3d && g_vi_fields >= min_field && !pad_anchors_pending() ? hot + 1 : 0;
        if (hot >= 60) {
            set_turbo(1);
            phase = 1; t_phase = t;
            fprintf(stderr, "[bench] phase 1: 3D reached at VI field %u, real time, 5 s warm-up\n", g_vi_fields);
        }
    } else if (phase == 1) {
        if (t - t_phase >= 5.0) {
            phase = 2; t_phase = t; t_last = t; nft = 0;
            g_bench_drive = 1;
            sum_prim0 = g_perf_prim_total; sum_present0 = g_perf_present_total; vi0 = g_vi_fields;
            idle0 = g_idle_samples; all0 = g_all_samples;
            draws0 = g_gpu_draws; gprims0 = g_gpu_prims; tex0 = g_tex_uploads; cprims0 = pr;
            fprintf(stderr, "[bench] phase 2: measuring %d s\n", secs);
        }
    } else if (phase == 2) {
        if (nft < 20000) ft[nft++] = t - t_last;

        static const char *shots = (const char *)1; static int nshot;
        if (shots == (const char *)1) shots = getenv("BENCH_SHOTS");

        if (shots && nshot < 6 && t - t_phase >= secs * (nshot + 0.5) / 6.0) {
            char pth[512]; snprintf(pth, sizeof pth, "%s/shot_%d.png", shots, ++nshot);
            render_dump_now(pth);
            fprintf(stderr, "[bench] screenshot %s\n", pth);
        }
        t_last = now_s();
        if (t - t_phase >= secs) {
            double dt = t - t_phase, fr = nft ? nft : 1;
            qsort(ft, nft, sizeof ft[0], cmp);
            double p50 = nft ? ft[nft / 2] : 0, p99 = nft ? ft[(int)(nft * 0.99)] : 0, worst = nft ? ft[nft - 1] : 0;
            const char *cfg = getenv("BENCH_NAME") ? getenv("BENCH_NAME") : "default";
            double fps = nft / dt, rest = (dt - (g_perf_prim_total - sum_prim0) - (g_perf_present_total - sum_present0)) * 1000 / fr;
            double idle = g_all_samples > all0 ? (double)(g_idle_samples - idle0) / (g_all_samples - all0) * dt * 1000 / fr : 0.0;

            int stut = 0;
            for (int i = 0; i < nft; i++) if (ft[i] > 2 * p50 && ft[i] > 0.025) stut++;
            fprintf(stderr, "[bench] RESULT %s: %.1f fps avg | frame ms median %.1f, 99%% %.1f, worst %.1f | VI %.1f/s |"
                    " per frame: primitives %.2f ms, present %.2f ms, rest %.2f ms (idle %.2f ms) | %.0f prims (%.0f GX), %.0f draws, %.2f tex uploads"
                    " | stutters %d\n",
                    cfg, fps, p50 * 1000, p99 * 1000, worst * 1000, (g_vi_fields - vi0) / dt,
                    (g_perf_prim_total - sum_prim0) * 1000 / fr, (g_perf_present_total - sum_present0) * 1000 / fr, rest, idle,
                    (g_gpu_prims - gprims0) / fr, (pr - cprims0) / fr, (g_gpu_draws - draws0) / fr, (g_tex_uploads - tex0) / fr, stut);

            const char *sp = getenv("BENCH_SUMMARY");
            FILE *sf = sp ? fopen(sp, "a") : NULL;
            if (sf) {


                double frame_ms = fps > 0 ? 1000 / fps : 0;
                const char *speed = fps >= 58 ? "full speed" : frame_ms - idle <= frame_ms - 1000.0 / 60 ? "the game's own frame rate (it is waiting, not slow)"
                                                                                                      : "SLOWER than the console";
                const char *smooth = stut == 0 ? "smooth" : stut <= 3 ? "a few small hitches" : "noticeable stutter";
                fprintf(sf, "%-14s %5.1f fps - %s, %s (%d hitches in %d s). Your PC was busy %d%% of each frame.\n", cfg, fps, speed,
                        smooth, stut, secs, (int)(100 * (1 - idle * fps / 1000) + 0.5));
                fclose(sf);
            }
            stats_print(); audio_close(); fflush(stderr);
            _exit(0);
        }
    }
}



void bench_drive(u32 *hi, u32 *lo) {
    unsigned f = g_vi_fields % 1200;
    int sx = 0x80, sy = 0x80, cx = 0x80, cy = 0x80;
    if (f < 480) cx = 0xA8;
    else if (f < 540) cy = 0xB0;
    else if (f < 600) cy = 0x50;
    else if (f < 1080) cx = 0x58;
    else if (f < 1140) cy = 0x50;
    else cy = 0xB0;
    *hi = 0x0080u << 16 | (u32)sx << 8 | (u32)sy;
    *lo = (u32)cx << 24 | (u32)cy << 16;
}


void bench_timeout(void) {
    if (active == 1)
        fprintf(stderr, "[bench] FAILED %s: time limit reached in phase %d (%s)\n", getenv("BENCH_NAME") ? getenv("BENCH_NAME") : "default",
                phase, phase == 0 ? "the menus were never passed - the game may be too slow for the input script" : "measurement incomplete");
    const char *sp = active == 1 ? getenv("BENCH_SUMMARY") : NULL;
    FILE *sf = sp ? fopen(sp, "a") : NULL;
    if (sf) {
        fprintf(sf, "%-14s did not finish (%s) - send the developer the bench folder.\n", getenv("BENCH_NAME") ? getenv("BENCH_NAME") : "default",
                phase == 0 ? "never got past the menus" : "measurement cut short");
        fclose(sf);
    }
}
