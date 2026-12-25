#include <stdlib.h>

#include "ppc.h"
#include <stdio.h>
#include <string.h>

static unsigned long long irq_by_bit[32], irq_dec, ctx_loads, ctx_new_threads, faults;
static u32 fault_addr[8];
static char files[256][64];
static unsigned long long file_bytes[256];
static int nfiles;
void gx_stats(void);

void stat_irq(int exc, u32 bits) {
    if (exc == 8) { irq_dec++; return; }
    for (int i = 0; i < 32; i++) if (bits & (1u << i)) irq_by_bit[i]++;
}
void stat_ctx_load(int new_thread) { ctx_loads++; if (new_thread) ctx_new_threads++; }
unsigned long long g_audio_underruns; int g_audio_cushion_ms = 100;
void stat_fault(u32 addr) { if (faults < 8) fault_addr[faults] = addr; faults++; }


#define NFPATHS 4096

static char fpaths[NFPATHS][160]; static int npaths, npaths_lost;
void stat_file_path(const char *rel) {
    for (int i = 0; i < npaths; i++) if (!strcmp(fpaths[i], rel)) return;
    if (npaths < NFPATHS) snprintf(fpaths[npaths++], 160, "%s", rel); else npaths_lost++;
}
void stat_file(const char *name, u32 bytes) {
    for (int i = 0; i < nfiles; i++) if (!strcmp(files[i], name)) { file_bytes[i] += bytes; return; }
    if (nfiles < 256) { snprintf(files[nfiles], 64, "%s", name); file_bytes[nfiles++] = bytes; }
}

unsigned long long g_poll_other_thread;
unsigned long long g_vsync_nowait_frames, g_vsync_switches;
void prof_dump(void);





static void thread_dump(void) {
    u32 cur = rd32(0x800000E4), t = rd32(0x800000DC);
    for (int n = 0; t >= 0x80000000u && t < 0x81800000u && n < 64; n++, t = rd32(t + 0x2FC)) {
        u32 st = rd32(t + 0x2C8) >> 16;
        fprintf(stderr, "[threads] %08x prio %2d %-8s suspend %d waits-on %08x lr %08x pc %08x%s\n", t, (int)rd32(t + 0x2D0),
                st == 1 ? "ready" : st == 2 ? "running" : st == 4 ? "WAITING" : st == 8 ? "moribund" : "?",
                (int)rd32(t + 0x2CC), rd32(t + 0x2DC), rd32(t + 0x84), rd32(t + 0x198), t == cur ? "  <- current" : "");

        fprintf(stderr, "[threads]   calls:");
        u32 sp = rd32(t + 4);
        for (int k = 0; k < 12 && sp >= 0x80000000u && sp < 0x81800000u; k++) {
            u32 nx = rd32(sp);
            if (nx <= sp || nx >= 0x81800000u) break;
            u32 lr = rd32(nx + 4);
            if ((lr >= 0x80003000u && lr < 0x81800000u) || ((lr >> 28) < 8u && &g_mmu_on && g_mmu_on)) fprintf(stderr, " %08x", lr);
            sp = nx;
        }
        fprintf(stderr, "\n");



        if (t != cur) {
            int guest_str(u32 a, char *out, int max);
            char b[120]; int shown = 0; u32 seen[8]; int ns = 0;
            for (u32 a = rd32(t + 4), o = 0; o < 0x800 && shown < 6 && a + o < 0x817FFFFCu && a >= 0x80000000u; o += 4) {
                u32 p = rd32(a + o); int dup = 0;
                for (int k = 0; k < ns; k++) dup |= seen[k] == p;
                if (dup || !guest_str(p, b, sizeof b)) continue;
                if (ns < 8) seen[ns++] = p;
                fprintf(stderr, "%s \"%s\"", shown++ ? "," : "[threads]   text on its stack:", b);
            }
            if (shown) fprintf(stderr, "\n");
        }
    }
}



static void peek_dump(void) {
    const char *e = getenv("PEEK");
    for (const char *p = e; p && *p; ) {
        u32 a = (u32)strtoul(p, (char **)&p, 16), n = 1;
        if (*p == ':') n = (u32)strtoul(p + 1, (char **)&p, 0);
        if (n > 256) n = 256;
        for (u32 i = 0; i < n; i += 4) {
            fprintf(stderr, "[peek] %08x:", a + i * 4);
            for (u32 k = i; k < n && k < i + 4; k++) fprintf(stderr, " %08x", (a + k * 4) >= 0x80000000u && (a + k * 4) < 0x817FFFFCu ? rd32(a + k * 4) : 0);
            fprintf(stderr, "\n");
        }
        while (*p && *p != ',') p++;
        if (*p) p++;
    }
}

void stats_print(void) {
    { void dvd_streams_write(void) __attribute__((weak)); if (dvd_streams_write) dvd_streams_write(); }
    { void exi_stats(void); exi_stats(); }
    { void mmu_stats(void); mmu_stats(); }
    { void interp_stats(void); interp_stats(); }
    { void rt_uw_stats(void) __attribute__((weak)); if (rt_uw_stats) rt_uw_stats(); }
    { extern unsigned g_snap_n __attribute__((weak)); extern double g_snap_ms_sum __attribute__((weak)), g_snap_ms_max __attribute__((weak));
      if (&g_snap_n && g_snap_n)
          fprintf(stderr, "[stats] dash cam snapshots: %u taken, the game stopped %.0f ms each on average, %.0f ms at most\n",
                  g_snap_n, g_snap_ms_sum / g_snap_n, g_snap_ms_max); }
    { extern char g_game_gave_up[]; extern unsigned long long g_game_reports;
      if (g_game_reports) fprintf(stderr, "[stats] the game's own messages: %llu (lines starting [game])\n", g_game_reports);
      if (g_game_gave_up[0]) fprintf(stderr, "[stats] THE GAME GAVE UP: %s\n", g_game_gave_up); }
    { extern unsigned long long g_dvd_closed, g_dvd_open_peak;
      if (g_dvd_closed) fprintf(stderr, "[stats] disc files open at once: at most %llu (closed %llu times to stay under the cap)\n",
                                g_dvd_open_peak, g_dvd_closed); }
    peek_dump();
    thread_dump();
    prof_dump();
    static const char *names[] = {"PI", "RSW", "DI", "SI", "EXI", "AI", "DSP", "MEM", "VI", "PE_TOKEN",
                                  "PE_FINISH", "CP", "DEBUG", "HSP"};
    {


        extern u32 g_pi_cause, g_pi_mask; extern Ctx *g_ctx;
        fprintf(stderr, "[stats] interrupt state: PI cause %05x mask %05x pending+enabled %05x, CPU interrupts %s\n",
                g_pi_cause, g_pi_mask, g_pi_cause & g_pi_mask & 0x3FFE, g_ctx ? ((g_ctx->msr & 0x8000) ? "on" : "OFF") : "?");
    }
    fprintf(stderr, "[stats] interrupts:");
    for (int i = 0; i < 14; i++) if (irq_by_bit[i]) fprintf(stderr, " %s=%llu", names[i], irq_by_bit[i]);
    fprintf(stderr, " DEC=%llu\n", irq_dec);
    if (g_irq_rechecks) fprintf(stderr, "[stats] loop conditions read again after an interrupt at the loop's end: %llu (v1.67, 02 #260)\n", g_irq_rechecks);
    { extern unsigned long long g_irq_chained;
      if (g_irq_chained) fprintf(stderr, "[stats] interrupts taken straight after another one's handler (the source was still pending when it returned): %llu (v1.99p, 02 #365)\n", g_irq_chained); }
    { extern unsigned long long g_idle_rests; extern double g_idle_rest_s;
      if (g_idle_rests) fprintf(stderr, "[stats] heat saver: the game thread slept %.1f s while the game was idle (%llu rests)\n", g_idle_rest_s, g_idle_rests); }
    { extern unsigned long long g_idle_skips; extern double g_idle_skip_s;
      if (g_idle_skips) fprintf(stderr, "[stats] idle-skip: the game's wait loops waited %.1f s instead of spinning (%llu waits)\n", g_idle_skip_s, g_idle_skips); }
    extern unsigned long long g_aid_buffers, g_ax_lists, g_aid_held, g_aid_stale, g_aid_waited, g_aid_dup;
    { extern unsigned long long g_ctx_saves, g_ctx_loads;
      fprintf(stderr, "[stats] thread contexts: %llu saved, %llu loaded\n", g_ctx_saves, g_ctx_loads); }
    extern unsigned long long g_audio_dups_dropped; extern unsigned g_vi_fields;
    fprintf(stderr, "[stats] audio dma buffers=%llu ax command lists=%llu vi_fields=%u\n", g_aid_buffers, g_ax_lists, g_vi_fields);
    {

        void aid_clock(double *, double *); int aid_catchup_on(void); double ran, made; aid_clock(&ran, &made);
        if (ran > 1)
            fprintf(stderr, "[stats] audio clock: %.1f s of sound time dropped after late buffers (%.1f %% of %.1f s; catch-up %s)\n",
                    ran > made ? ran - made : 0, ran > made ? 100.0 * (ran - made) / ran : 0, ran, aid_catchup_on() ? "keeps the schedule" : "off");
    }
    { extern void sd_report(void) __attribute__((weak)); if (sd_report) sd_report(); }
    { extern u64 g_mmio_spin[0x2000];
      int top[3] = {-1, -1, -1};
      for (int i = 0; i < 0x2000; i++) {
          if (!g_mmio_spin[i]) continue;
          for (int k = 0; k < 3; k++)
              if (top[k] < 0 || g_mmio_spin[i] > g_mmio_spin[top[k]]) { for (int j = 2; j > k; j--) top[j] = top[j - 1]; top[k] = i; break; }
      }
      if (top[0] >= 0) {
          fprintf(stderr, "[stats] hardware polls (same register read again, same value):");
          for (int k = 0; k < 3 && top[k] >= 0; k++) fprintf(stderr, " cc00%04x=%llu", top[k] * 4, (unsigned long long)g_mmio_spin[top[k]]);
          fprintf(stderr, "\n");
      } }
    { extern u64 g_late_n[3], g_late_tot[3];
      if (g_late_tot[0] || g_late_tot[1] || g_late_tot[2])
          fprintf(stderr, "[stats] hardware completions late (> 2x their time after due): DI %llu/%llu, AI %llu/%llu, EXI %llu/%llu\n",
                  (unsigned long long)g_late_n[0], (unsigned long long)g_late_tot[0], (unsigned long long)g_late_n[1],
                  (unsigned long long)g_late_tot[1], (unsigned long long)g_late_n[2], (unsigned long long)g_late_tot[2]); }
    { extern u64 g_aram_dmas, g_aram_poll_done, g_aram_late;
      if (g_aram_dmas) fprintf(stderr, "[stats] ARAM DMAs: %llu, finished at a busy-bit poll: %llu, completed late (> 2x "
                               "the transfer time): %llu\n", (unsigned long long)g_aram_dmas,
                               (unsigned long long)g_aram_poll_done, (unsigned long long)g_aram_late); }
    { extern u64 g_dtk_starts, g_dtk_frames, g_dtk_missing;
      if (g_dtk_starts) fprintf(stderr, "[stats] music streamed from the disc: %llu starts, %.0f s played, %llu reads of missing stream files\n",
                                (unsigned long long)g_dtk_starts, (double)g_dtk_frames / 48000.0, (unsigned long long)g_dtk_missing); }
    fprintf(stderr, "[stats] audio buffers held for the game: %llu (answer) + %llu (next address), started without new sound: "
            "%llu, same sound twice in a row (repeats = crackle): %llu\n", g_aid_held, g_aid_waited, g_aid_stale, g_aid_dup);
    if (g_audio_dups_dropped) fprintf(stderr, "[stats] repeated sound buffers not played (crackle removed): %llu\n", g_audio_dups_dropped);
    { extern unsigned long long g_aid_mixwait; if (g_aid_mixwait) fprintf(stderr, "[stats] audio buffers that waited for the game's mix (AUDIO_WAITMIX, v2.00r): %llu\n", g_aid_mixwait); }
    { extern u64 g_audio_frames; u64 snd_voices(void), snd_out_peak(void); u64 g_ax_voices = snd_voices(), g_ax_out_peak = snd_out_peak();
    { extern unsigned long long g_audio_underruns; extern int g_audio_cushion_ms;
      extern unsigned long long g_hostaudio_faded, g_hostaudio_gap_frames, g_hostaudio_slow_frames, g_hostaudio_stretch_frames; int hostaudio_rate(void);
      fprintf(stderr, "[stats] audio underruns (clicks): %llu, output cushion %d ms, faded out/in (no click): %llu, silent gaps %llu ms, played slower to avoid running dry %.1f s, gaps bridged (pitch kept) %llu ms\n", g_audio_underruns, g_audio_cushion_ms, g_hostaudio_faded, g_hostaudio_gap_frames * 1000 / (unsigned)hostaudio_rate(), g_hostaudio_slow_frames / (double)hostaudio_rate(), g_hostaudio_stretch_frames * 1000 / (unsigned)hostaudio_rate()); }
    { extern double g_host_stall_s; extern unsigned long long g_host_stalls;
      fprintf(stderr, "[stats] host stalls (game thread blocked, e.g. waiting for the GX thread): %llu, %.2f s in total\n",
              g_host_stalls, g_host_stall_s);
      if (g_poll_other_thread) fprintf(stderr, "[stats] WARNING: window events read on another thread %llu time(s) (skipped; only the window's own thread may read them)\n", g_poll_other_thread);
      if (g_vsync_switches) fprintf(stderr, "[stats] vsync adaptive by Sentinel: %llu frame(s) shown without waiting for the monitor "
                                    "(late frames the game waited for), %llu switch(es)\n", g_vsync_nowait_frames, g_vsync_switches);
      extern unsigned long long g_clock_paused_ticks, g_clock_dropped_ticks;
      { extern unsigned long long g_clock_held_ticks, g_clock_holds;
        if (g_clock_holds) fprintf(stderr, "[stats] in-game menu: %llu pause(s), %.2f s (the game's clock was held)\n", g_clock_holds, g_clock_held_ticks / 40500000.0); }
      fprintf(stderr, "[stats] elastic clock: game clock paused %.2f s for host stalls (caught up gently), %.2f s skipped (debt over the limit)\n",
              g_clock_paused_ticks / 40500000.0, g_clock_dropped_ticks / 40500000.0);
      { extern unsigned long long g_clock_excess_held_ticks, g_gpu_late_holds; extern double g_gpu_late_held_s;
        if (g_clock_excess_held_ticks || g_gpu_late_holds)
            fprintf(stderr, "[stats] game clock held: %.2f s of stall debt over the limit (no time jump), %llu late GPU frame(s) "
                    "held %.2f s (draw-done/token over GPU_LATE_MS behind)\n", g_clock_excess_held_ticks / 40500000.0,
                    g_gpu_late_holds, g_gpu_late_held_s); } }
      fprintf(stderr, "[stats] audio: %llu voice-ms mixed, output peak %llu, %llu sample frames played\n",
              (unsigned long long)g_ax_voices, (unsigned long long)g_ax_out_peak, (unsigned long long)g_audio_frames); }
    { extern unsigned long long g_aid_48k, g_aid_buffers, g_ax_lists;

      if (g_aid_buffers) fprintf(stderr, "[stats] sound DMA rate: %llu of %llu buffers at 48 kHz%s\n", g_aid_48k,
              g_aid_buffers, g_ax_lists && g_aid_48k * 2 > g_aid_buffers ?
              " - the AX mixer's 32 kHz sound played 1.5x fast (AI rate bit? 02 AI rate)" : ""); }
    { extern u64 g_audio_audible, g_audio_stereo; extern double g_audio_side, g_audio_mid;
      double sm = g_audio_mid > 0 ? 100.0 * g_audio_side / g_audio_mid : 0;
      if (g_audio_audible) fprintf(stderr, "[stats] sound output: %llu audible sample frames, %.1f %% in buffers with left != right, "
              "stereo width (L-R energy vs L+R) %.3f %%%s\n", (unsigned long long)g_audio_audible,
              100.0 * (double)g_audio_stereo / (double)g_audio_audible, sm,
              !g_audio_stereo || sm < 0.5 ? " - MONO the whole run (SRAM sound mode? 02 #123)" : ""); }
    fprintf(stderr, "[stats] context loads=%llu new_threads=%llu\n", ctx_loads, ctx_new_threads);
    { extern unsigned long long g_si_reads; extern u32 g_si_last_field;
      fprintf(stderr, "[stats] controller reads=%llu, last at VI field %u\n", g_si_reads, g_si_last_field); }
    { extern unsigned g_si_polled_mask, g_si_present_mask;
      if (g_si_present_mask & 0xE)
          fprintf(stderr, "[stats] controller ports: players with a controller %s%s%s%s; ports the game polled %s%s%s%s\n",
                  g_si_present_mask & 1 ? "1 " : "", g_si_present_mask & 2 ? "2 " : "", g_si_present_mask & 4 ? "3 " : "",
                  g_si_present_mask & 8 ? "4" : "", g_si_polled_mask & 1 ? "1 " : "", g_si_polled_mask & 2 ? "2 " : "",
                  g_si_polled_mask & 4 ? "3 " : "", g_si_polled_mask & 8 ? "4" : ""); }
    { extern u32 g_aram_top, g_aram_old8, g_aram_mode;
      fprintf(stderr, "[stats] ARAM: the game's size probe chose AR_SIZE mode %u (%s), highest address used %06x (%s)\n",
              g_aram_mode, g_aram_mode == 3 ? "16 MB" : "NOT 16 MB - see 02 #226", g_aram_top,
              g_aram_old8 ? "ARAM_8MB=1: old 8 MB" : "16 MB emulated"); }
    { extern unsigned long long g_ctx_cross_fiber_jumps, g_ctx_dsi_ends;
      if (g_ctx_dsi_ends || g_ctx_cross_fiber_jumps)
          fprintf(stderr, "[stats] page faults ended by the game's own vector code: %llu; jumps back to another fiber's save point: %llu (switched first)\n",
                  g_ctx_dsi_ends, g_ctx_cross_fiber_jumps); }
    { extern unsigned long long g_longjmps, g_longjmps_unbound;
      if (g_longjmps) fprintf(stderr, "[stats] guest longjmps=%llu (%llu without a bound setjmp: returned normally)\n", g_longjmps, g_longjmps_unbound);
      extern unsigned long long g_ss_starts, g_ss_switches, g_ss_returns, g_ss_dropped, g_ss_reused, g_ss_exits;
      if (g_ss_starts || g_ss_switches)
          fprintf(stderr, "[stats] guest stack fibers: %llu started (%llu on a recycled fiber, %llu dead ones dropped), %llu switches, "
                  "%llu task functions returned (%llu went on at their lr: the game's own exit code)\n", g_ss_starts, g_ss_reused,
                  g_ss_dropped, g_ss_switches, g_ss_returns, g_ss_exits);
      extern unsigned long long g_coro_starts, g_coro_switches, g_coro_reused;
      if (g_coro_starts) fprintf(stderr, "[stats] game coroutines (setjmp / longjmp between stacks): %llu started (%llu on a "
                                 "recycled fiber), %llu switches\n", g_coro_starts, g_coro_reused, g_coro_switches); }
    fprintf(stderr, "[stats] bad memory accesses=%llu", faults);
    for (unsigned i = 0; i < faults && i < 8; i++) fprintf(stderr, " %08x", fault_addr[i]);
    { void cheats_stats(void); cheats_stats(); }
    { void snd_log_close(void) __attribute__((weak)); if (snd_log_close) snd_log_close(); }
    { void gxfeat_print(void); gxfeat_print(); }
    fprintf(stderr, "\n[stats] files read (%d):", nfiles);
    for (int i = 0; i < nfiles; i++) fprintf(stderr, " %s(%llu)", files[i], file_bytes[i]);
    if (npaths_lost) fprintf(stderr, "\n[stats] file paths read: %d more not listed (over %d) - Send to the developer cannot pack them", npaths_lost, NFPATHS);
    fprintf(stderr, "\n[stats] file paths read (%d, separated by |):", npaths);
    for (int i = 0; i < npaths; i++) fprintf(stderr, "%s%s", i ? "|" : " ", fpaths[i]);
    fprintf(stderr, "\n");
    gx_stats();
    extern void render_stats(void);
    render_stats();
}
