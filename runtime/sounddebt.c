




















#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define SD_LINE_MS 30
#define SD_LINES 120

extern unsigned long long g_hostaudio_made_frames;
int hostaudio_rate(void);
extern double g_host_stall_s, g_gx_wait_s, g_gx_wait_cp_s, g_idle_rest_s;
extern unsigned g_vi_fields;
extern unsigned long long g_aid_buffers, g_ax_lists;
extern int g_rr_mode;
extern volatile unsigned g_menu_pauses;

enum { SD_CP, SD_GX, SD_STALL, SD_CPU, SD_WORK, SD_NC };
static const char *sd_names[SD_NC] = {"drawing (status reads)", "drawing (other waits)", "other host waits", "no CPU given", "game work"};
static int sd_on = -1, sd_lines;
static double sd_t0, sd_cpu0, sd_st0, sd_gx0, sd_cp0, sd_rest0;
static unsigned long long sd_made0, sd_buf0, sd_list0;
static double sd_stale_tot;
static double sd_debt, sd_max_debt, sd_limit = -1, sd_short_tot, sd_cause_tot[SD_NC], sd_secs;
static unsigned sd_menu0;
static int sd_last_cause = -1; static double sd_last_short, sd_last_ms[SD_NC];
static int sd_started;

static double sd_wall(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec * 1e-9; }
static double sd_tcpu(void) { struct timespec t; clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t); return t.tv_sec + t.tv_nsec * 1e-9; }




double sd_stale_ms(unsigned long long bufs, unsigned long long lists, int ax_game, double made_ms) {
    if (!ax_game || !bufs || lists >= bufs) return 0;
    return (double)(bufs - lists) * made_ms / (double)bufs;
}

int sd_second(double wall_ms, double made_ms, double cp_ms, double gx_ms, double stall_ms, double cpu_ms, double rest_ms,
              double ms[SD_NC], double *short_ms) {
    double gx_other = gx_ms - cp_ms; if (gx_other < 0) gx_other = 0;
    double other = stall_ms - gx_ms; if (other < 0) other = 0;
    double starved = wall_ms - cpu_ms - stall_ms - rest_ms; if (starved < 0) starved = 0;
    ms[SD_CP] = cp_ms; ms[SD_GX] = gx_other; ms[SD_STALL] = other; ms[SD_CPU] = starved; ms[SD_WORK] = cpu_ms;
    double s = wall_ms - made_ms; *short_ms = s > 0 ? s : 0;

    int c = SD_CP; for (int k = 1; k < SD_WORK; k++) if (ms[k] > ms[c]) c = k;
    if (ms[c] < *short_ms * 0.5 && cpu_ms > wall_ms * 0.85) c = SD_WORK;
    return c;
}
const char *sd_cause_name(int c) { return c >= 0 && c < SD_NC ? sd_names[c] : "unknown"; }

void sd_cause(char *out, int n) {
    out[0] = 0;
    if (sd_last_cause >= 0 && sd_last_short >= SD_LINE_MS)
        snprintf(out, (size_t)n, "sound %.0f ms short - cause: %s (status reads %.0f, other drawing waits %.0f, host %.0f, no CPU %.0f, game work %.0f ms)",
                 sd_last_short, sd_names[sd_last_cause], sd_last_ms[SD_CP], sd_last_ms[SD_GX], sd_last_ms[SD_STALL], sd_last_ms[SD_CPU], sd_last_ms[SD_WORK]);
}
double sd_last_short_ms(void) { return sd_started ? sd_last_short : 0; }



int sd_mark_reason(unsigned long long underruns, double short_ms, int fps, char *why, int n) {
    if (underruns >= 4) { snprintf(why, (size_t)n, "sound crackled: %llu audio underruns in 1 s (%d fps)", underruns, fps); return 1; }
    if (short_ms >= 150) { snprintf(why, (size_t)n, "sound fell behind (%d fps)", fps); return 1; }
    return 0;
}
double sd_debt_ms(void) { return sd_debt; }
int sd_meter_on(void) { static int m = -1; if (m < 0) { const char *e = getenv("SOUND_METER"); m = e && atoi(e) > 0; } return m; }

static void sd_mark(double now) {
    sd_t0 = now; sd_cpu0 = sd_tcpu(); sd_st0 = g_host_stall_s; sd_gx0 = g_gx_wait_s; sd_cp0 = g_gx_wait_cp_s;
    sd_rest0 = g_idle_rest_s; sd_made0 = g_hostaudio_made_frames; sd_menu0 = g_menu_pauses; sd_buf0 = g_aid_buffers; sd_list0 = g_ax_lists;
}
void sd_field(void) {
    if (sd_on < 0) {
        const char *e = getenv("SOUND_DEBT"); sd_on = !(e && *e == '0') && g_rr_mode != 2;
        const char *l = getenv("SOUND_DEBT_LIMIT"); if (l) sd_limit = atof(l);
        if (sd_on) sd_mark(sd_wall());
    }
    if (!sd_on) return;
    if (!sd_started) {
        if (g_hostaudio_made_frames) { sd_started = 1; sd_mark(sd_wall()); }
        return;
    }
    double now = sd_wall();
    if (now - sd_t0 < 1.0) return;
    if (g_menu_pauses != sd_menu0) { sd_mark(now); return; }
    int rate = hostaudio_rate(); if (rate <= 0) rate = 32000;
    double wall = (now - sd_t0) * 1000, made = (double)(g_hostaudio_made_frames - sd_made0) * 1000.0 / rate;
    double stale = sd_stale_ms(g_aid_buffers - sd_buf0, g_ax_lists - sd_list0, g_ax_lists > 0, made);
    made -= stale;
    sd_stale_tot += stale;
    double ms[SD_NC], sh;
    int c = sd_second(wall, made, (g_gx_wait_cp_s - sd_cp0) * 1000, (g_gx_wait_s - sd_gx0) * 1000, (g_host_stall_s - sd_st0) * 1000,
                      (sd_tcpu() - sd_cpu0) * 1000, (g_idle_rest_s - sd_rest0) * 1000, ms, &sh);
    sd_debt += wall - made; if (sd_debt < 0) sd_debt = 0;
    if (sd_debt > sd_max_debt) sd_max_debt = sd_debt;
    sd_secs += wall / 1000;
    sd_last_cause = c; sd_last_short = sh; memcpy(sd_last_ms, ms, sizeof ms);
    if (sh >= SD_LINE_MS) {
        sd_short_tot += sh; sd_cause_tot[c] += sh;
        char stale_note[48]; snprintf(stale_note, sizeof stale_note, ", %.0f ms of it played stale", stale);
        if (sd_lines++ < SD_LINES)
            fprintf(stderr, "[sounddebt] game second %u: the game made %.0f ms of sound in %.0f ms (%.0f ms short%s, debt %.0f ms) - cause: %s"
                    " | game thread ms: status reads %.0f, other drawing waits %.0f, other host waits %.0f, no CPU given %.0f, game work %.0f\n",
                    g_vi_fields / 60, made, wall, sh, stale >= 1 ? stale_note : "", sd_debt, sd_names[c], ms[SD_CP], ms[SD_GX], ms[SD_STALL], ms[SD_CPU], ms[SD_WORK]);
    }
    sd_mark(now);
}

void sd_report(void) {
    if (sd_on <= 0 || !sd_started || sd_secs < 1) return;
    fprintf(stderr, "[sounddebt] session: %.0f s judged, %.1f s of sound short (%.1f %%), largest debt %.0f ms | short by cause (s):",
            sd_secs, sd_short_tot / 1000, 100.0 * sd_short_tot / 1000 / sd_secs, sd_max_debt);
    for (int k = 0; k < SD_NC; k++) fprintf(stderr, " %s %.1f%s", sd_names[k], sd_cause_tot[k] / 1000, k + 1 < SD_NC ? "," : "");
    fprintf(stderr, " | played stale (no new sound list) %.1f s%s\n", sd_stale_tot / 1000, sd_lines > SD_LINES ? " (only the first lines written)" : "");
    if (sd_limit >= 0)
        fprintf(stderr, "[sounddebt] limit %.0f ms: %s (largest debt %.0f ms)\n", sd_limit, sd_max_debt > sd_limit ? "FAIL" : "PASS", sd_max_debt);
}
