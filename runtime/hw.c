

#include "ppc.h"
#include "pollfast.h"

#ifndef _WIN32
#define N64FIX_WEAK __attribute__((weak))
#else
#define N64FIX_WEAK
#endif
void n64fix_field(void) N64FIX_WEAK;
void ramdump_field(unsigned) N64FIX_WEAK;
int n64fix_read(u32 a, int size, u32 *v) N64FIX_WEAK;
void gx_vi_fb(u32 fb) N64FIX_WEAK;
void gx_fifo_ev(char kind, u32 a, u32 b) N64FIX_WEAK;
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static int hw_env_on(const char *n) { const char *v = getenv(n); return v && *v && strcmp(v, "0") != 0; }

extern int g_trace_mmio;
extern volatile int g_irq_check;
extern u32 g_pi_cause, g_pi_mask;
void pi_raise(u32 bits);
void pi_clear(u32 bits);
void exi_reg_write(u32 off, u32 old);
void exi_tick(void);
void dvd_command(u32 *regs);
u64 host_tb(void);




static u32 regs[0x10000 / 4] = { [0x5008 >> 2] = 0x0004 };
u32 *hw_regs(void) { return regs; }
void gx_pipe_write(u32 val, int size);
void gx_pipe_write_c(u32 val, int size);
void pe_status_write(u32 old);
static u8 seen_r[0x10000 / 4], seen_w[0x10000 / 4];
#define REG(o) regs[(o) >> 2]
#define TRACE(seen, fmt, ...) do { if (g_trace_mmio == 2 || (g_trace_mmio == 1 && !seen[(addr & 0xFFFF) >> 2] && (seen[(addr & 0xFFFF) >> 2] = 1))) fprintf(stderr, fmt, __VA_ARGS__); } while (0)

enum { PI_INT_DI = 0x4, PI_INT_EXI = 0x10, PI_INT_DSP = 0x40, PI_INT_VI = 0x100 };

static void si_poll(void);
static void aid_tick(int once, u64 now);
static void di_tick_t(int once, u64 now);
static void aram_tick_t(int once, u64 now);
static void di_tick(void) { di_tick_t(0, 0); }
static void aram_tick(void) { aram_tick_t(0, 0); }





int g_pf_once; u64 g_pf_now;





int rr_clock1(void) __attribute__((weak));
int pf_once_mode(int rr_mode) { return rr_mode == 0 ? g_poll_fast : (rr_clock1 && rr_clock1()); }
int g_poll_fast;




int g_pf_hook_probe = 1, g_pf_hook_state = 1, g_pf_hook_field = 1, g_pf_hook_stall = 1;
u32 g_vi_fields;

static void mem_watch(void) {
    static int n = -1; static u32 addrs[16], last[16];
    if (n < 0) {
        n = 0;
        const char *e = getenv("MEMWATCH");
        for (char *p = (char *)e; p && *p && n < 16; ) { addrs[n] = (u32)strtoul(p, &p, 16); last[n] = ~0u - 1; n++; if (*p == ',') p++; else break; }
    }
    for (int i = 0; i < n; i++) {
        u32 v = rd32(addrs[i]);
        if (v != last[i]) { fprintf(stderr, "[watch] field %u: %08x = %08x\n", g_vi_fields, addrs[i], v); last[i] = v; }
    }
}

static u64 vi_next;
#define VI_FIELD_TICKS (40500000ull / 60)
static int vi_di_every_field(void) {
    static int on = -1; if (on < 0) { const char *e = getenv("VI_DI_EVERY_FIELD"); on = e && atoi(e) > 0; }
    return on;
}
static void vi_update_irq(void) {
    int any = 0;
    for (int i = 0; i < 4; i++) if (REG(0x2030 + 4 * i) & 0x80000000u) any = 1;
    if (any) pi_raise(PI_INT_VI); else pi_clear(PI_INT_VI);
}
void vi_tick(void) {
    { void gx_queue_tick(void); gx_queue_tick(); }
    if (!g_poll_fast || g_pf_hook_field) { void render_field_hook(void); render_field_hook(); }
    if (!g_poll_fast || g_pf_hook_stall) { void host_stall_inject(void); host_stall_inject(); }
    int once = g_pf_once; u64 now = 0;
    if (once) g_pf_now = now = host_tb();
    aid_tick(once, now);
    di_tick_t(once, now);
    aram_tick_t(once, now);
    exi_tick();
    if (!once) now = host_tb();
    if (!vi_next) vi_next = now + VI_FIELD_TICKS;
    if (now < vi_next) return;
    vi_next += VI_FIELD_TICKS;
    if (now > vi_next + 4 * VI_FIELD_TICKS) vi_next = now + VI_FIELD_TICKS;
    {




        int whole = (REG(0x2000) & 0x0004) || (REG(0x206C) >> 16 & 1) || vi_di_every_field();
        int second = (g_vi_fields + 1) & 1;
        u32 hlw = REG(0x2004) & 0x1FF;
        for (int i = 0; i < 4; i++) {
            u32 *r = &REG(0x2030 + 4 * i);
            if (!(*r & 0x10000000u)) continue;
            u32 v = (*r >> 16) & 0x3FF, h = *r & 0x3FF;



            u32 hl = v ? (v - 1) * 2 + (hlw && h > hlw) : 0;
            if (whole || (v >= 1 && v <= 525 && (hl >= 525) == second)) *r |= 0x80000000u;
        }
    }
    vi_update_irq();
    g_vi_fields++;
    { void fptrap_field(unsigned f); fptrap_field(g_vi_fields); }
    { extern Ctx *g_ctx; static int said;
      if (ppc_fpscr_sync(g_ctx) && !said++) fprintf(stderr, "[cpu] the game set non-IEEE floating point (FPSCR NI): tiny "
                                                   "(denormal) results become 0 as on the console\n"); }
    { extern void bb_vi(unsigned f) __attribute__((weak)); if (bb_vi) bb_vi(g_vi_fields); }
    { extern void sd_field(void) __attribute__((weak)); if (sd_field) sd_field(); }
    { void dvd_field(void) __attribute__((weak)); if (dvd_field) dvd_field(); }
    { void rr_checkpoint(void); rr_checkpoint(); }
    { void cheats_field(void); cheats_field(); }
    { if (ramdump_field) ramdump_field(g_vi_fields); }
    { if (n64fix_field) n64fix_field(); }
    { void ram_xfb_field(u32, u32, u32, u32); ram_xfb_field(REG(0x2000), REG(0x2048), REG(0x201C), REG(0x2024)); }
    { void sndtest_field(void); sndtest_field(); }
    { extern void (*g_platform_poll)(void); if (g_platform_poll) g_platform_poll(); }
    { void host_menu_test_pause(unsigned f); host_menu_test_pause(g_vi_fields); }
    si_poll();
    mem_watch();
}






static u32 vi_beam(void) {
    u64 now = host_tb(), start = vi_next ? vi_next - VI_FIELD_TICKS : 0;
    u64 t = now > start ? now - start : 0;
    if (t >= VI_FIELD_TICKS) t = VI_FIELD_TICKS - 1;
    u64 hl = t * 525 / VI_FIELD_TICKS + ((g_vi_fields & 1) ? 525 : 0);
    u32 vct = (u32)(hl / 2) + 1, hct = (u32)((hl & 1) * 429 + (t * 525 * 429 / VI_FIELD_TICKS) % 429) + 1;
    return vct << 16 | hct;
}


static u8 *aram;
u8 *hw_aram(void) { if (!aram) aram = calloc(1, 0x01000000); return aram; }
void snd_ax_run(u32 addr, u32 size);
int snd_ax_select(u32 iram_addr, u32 len);
void audio_push(u32 addr, u32 bytes, int rate);
static int ax_active;
static void dsp_update_irq(void);
static u32 dsp_mail = 0x8071FEED;
static int dsp_mail_full = 1;
static u32 dsp_csr_prev = 0x0004;

static void dsp_update_irq(void) {
    u32 v = REG(0x5008) & 0xFFFF;
    if (((v & 0x20) && (v & 0x40)) || ((v & 0x08) && (v & 0x10)) || ((v & 0x80) && (v & 0x100)))
        pi_raise(PI_INT_DSP);
    else pi_clear(PI_INT_DSP);
}


u64 g_late_n[3], g_late_tot[3];
void late_note(int k, u64 now, u64 due, u64 dur) { g_late_tot[k]++; if (now - due > dur) g_late_n[k]++; }
static u64 aram_done_tb;
u64 g_aram_dmas, g_aram_poll_done, g_aram_late; static u64 aram_dur;
u64 aram_dma_ticks(u32 len) { return (u64)(len / 32) * 246 / 12 + 1; }
static void aram_complete(void) {
    aram_done_tb = 0;
    REG(0x5008) = (REG(0x5008) & ~0x200u) | 0x20;
    dsp_csr_prev = (dsp_csr_prev & ~0x200u) | 0x20;
    dsp_update_irq();
}
static void aram_dma(void) {
    hw_aram();






    u32 mm = REG(0x5020) & 0x03FFFFE0u, ar = REG(0x5024) & 0x03FFFFE0u, cnt = REG(0x5028);
    u32 mode = REG(0x5010) & 7;
    u32 len = cnt & 0x7FFFFFE0u;
    { extern void bb_aram(u32 dir, u32 mm, u32 ar, u32 len) __attribute__((weak)); if (bb_aram) bb_aram(cnt >> 31, mm, ar, len); }
    { static int t = -1; if (t < 0) t = getenv("ARAM_TRACE") != NULL;
      if (t) fprintf(stderr, "[aram] %s mm %08x aram %06x len %x\n", (cnt & 0x80000000u) ? "ARAM->RAM" : "RAM->ARAM", mm, ar, len); }
    static int old8 = -1;
    if (old8 < 0) old8 = hw_env_on("ARAM_8MB");
    { extern u32 g_aram_top, g_aram_old8; u32 e = ar + (len ? len - 1 : 0);
      e = old8 ? e & 0x00FFFFFFu : (mode == 4 ? e & ~0x400000u : e);
      if (len && e < 0x01000000u && e > g_aram_top) g_aram_top = e; g_aram_old8 = old8;
      extern u32 g_aram_mode; g_aram_mode = mode; }
    if (!(cnt & 0x80000000u)) {
        extern void sndfrom_dma(u32 mm, u32 ar, u32 len) __attribute__((weak));
        u32 a0 = old8 ? ar & 0x00FFFFFFu : (mode == 4 ? ar & ~0x400000u : ar);
        if (sndfrom_dma) sndfrom_dma(mm, a0, len);
    }
    for (u32 i = 0; i < len; i++) {
        u32 a = ar + i;
        if (old8) a &= 0x00FFFFFFu;
        else if (mode == 4) a &= ~0x400000u;
        if (cnt & 0x80000000u) wr8(0x80000000u | (mm + i), a < 0x01000000u ? aram[a] : 0);
        else if (a < 0x01000000u) aram[a] = (u8)rd8(0x80000000u | (mm + i));
    }






    static int instant = -1;
    if (instant < 0) instant = getenv("ARAM_INSTANT") != NULL;
    g_aram_dmas++;
    if (aram_done_tb) aram_complete();
    if (instant) { aram_complete(); return; }
    REG(0x5008) |= 0x200; dsp_csr_prev |= 0x200;
    aram_dur = aram_dma_ticks(len);
    aram_done_tb = host_tb() + aram_dur;
}
static void aram_tick_t(int once, u64 now_once) {
    u64 now = once ? now_once : host_tb();
    if (!aram_done_tb || now < aram_done_tb) return;
    if (now - aram_done_tb > aram_dur) g_aram_late++;
    aram_complete();
}





static u64 aid_next; static u32 aid_period, aid_left;









static u64 aid_debt, aid_on_ticks, aid_on_since, aid_made_ticks;
void aid_clock(double *ran_s, double *made_s) {
    u64 on = aid_on_ticks + (aid_next && aid_on_since ? host_tb() - aid_on_since : 0);
    u64 made = aid_made_ticks > aid_period ? aid_made_ticks - aid_period : 0;
    *ran_s = on / 40500000.0; *made_s = made / 40500000.0;
}
static int aid_catchup = -1;
int aid_catchup_on(void) { if (aid_catchup < 0) { const char *e = getenv("AUDIO_CATCHUP"); aid_catchup = e && atoi(e) > 0; } return aid_catchup; }
extern u64 g_ax_lists;
u64 g_aid_buffers, g_aid_held, g_aid_stale;









static int aid_addr_set, aid_prog_streak;
static u64 aid_wait_since;






static int aid_mix_streak; static u64 aid_lists_at_fire, aid_mix_since;
u64 g_aid_mixwait;
static int aid_waitmix = -1;
int aid_waitmix_on(void) { if (aid_waitmix < 0) { const char *e = getenv("AUDIO_WAITMIX"); aid_waitmix = e && atoi(e) > 0; } return aid_waitmix; }
u64 g_aid_waited, g_aid_dup;
u64 g_aid_48k;
static void aid_fire(void) {
    u32 len = REG(0x5034) & 0x7FFF;
    if (!len) len = 1;
    if (aid_addr_set) { if (aid_prog_streak < 1000000) aid_prog_streak++; } else aid_prog_streak = 0;
    aid_addr_set = 0;
    u32 rate = (REG(0x6C00) & 0x40) ? 32000 : 48000;
    { extern void bb_ai(u32 addr, u32 blocks, u32 rate) __attribute__((weak)); if (bb_ai) bb_ai((((REG(0x5030) >> 16) & 0x03FF) << 16) | (REG(0x5030) & 0xFFE0), len, rate); }
    { if (rate == 48000) g_aid_48k++; }
    aid_period = (u32)((u64)len * 32 / 4 * 40500000ull / rate);
    aid_left = len;
    { static u64 last_lists, last_tb; static int checked, on; extern unsigned g_vi_fields;
      if (!checked) { checked = 1; on = getenv("AUDIO_TRACE") != NULL; }
      if (on && g_ax_lists == last_lists && g_ax_lists)
          fprintf(stderr, "[audio] no new AX list for this buffer: field %u, host +%.1f ms since last buffer\n",
                  g_vi_fields, (double)(host_tb() - last_tb) / 40500.0);
      last_lists = g_ax_lists; last_tb = host_tb(); }
    { static u64 ll; if (g_ax_lists && g_ax_lists == ll) { g_aid_stale++; aid_mix_streak = 0; } else if (aid_mix_streak < 1000000) aid_mix_streak++;
      ll = g_ax_lists; aid_lists_at_fire = g_ax_lists; }
    {
        u32 a = 0x80000000u | (((REG(0x5030) >> 16) & 0x03FF) << 16) | (REG(0x5030) & 0xFFE0), h = 2166136261u;
        int lo = 32767, hi = -32768;
        for (u32 i = 0; i < len * 32; i += 4) {
            u32 v = rd32(a + i); h = (h ^ v) * 16777619u;
            int l = (s16)(v >> 16), r = (s16)v; if (l < lo) lo = l; if (l > hi) hi = l; if (r < lo) lo = r; if (r > hi) hi = r;
        }
        int any = hi - lo > 64;
        static u32 last_h; static int last_any;
        if (any && last_any && h == last_h) g_aid_dup++;
        last_h = h; last_any = any != 0;
    }
    audio_push((((REG(0x5030) >> 16) & 0x03FF) << 16) | (REG(0x5030) & 0xFFE0), len * 32, (int)rate);
    REG(0x5008) |= 0x08; dsp_csr_prev |= 0x08;
    g_aid_buffers++; aid_made_ticks += aid_period;
    dsp_update_irq();
}
static void aid_control_write(u32 old) {
    int was = old & 0x8000, now = REG(0x5034) & 0x8000;
    if (now && !was) { aid_fire(); aid_next = host_tb() + aid_period; aid_debt = 0; aid_on_since = host_tb(); }
    if (!now && was) { aid_on_ticks += aid_on_since ? host_tb() - aid_on_since : 0; aid_on_since = 0; aid_next = 0; aid_debt = 0; }
}
static void aid_tick(int once, u64 now) {
    if (!aid_next) return;
    u64 t = once ? now : host_tb();
    if (!aid_on_since) { aid_on_since = t; aid_made_ticks = aid_period; }
    if (t < aid_next) return;






    { static int hold = -1; if (hold < 0) { const char *e = getenv("AID_HOLD"); hold = !e || atoi(e) != 0; }
      if (hold && (REG(0x5008) & 0x18) == 0x18 && t < aid_next + 8ull * aid_period) {
          static u64 held_for; if (held_for != aid_next) { held_for = aid_next; g_aid_held++; } return; }

      static int wait_addr = -1; if (wait_addr < 0) { const char *e = getenv("AID_ADDR_WAIT"); wait_addr = !e || atoi(e) != 0; }
      if (hold && wait_addr && aid_prog_streak >= 8 && !aid_addr_set) {
          if (!aid_wait_since) { aid_wait_since = t; g_aid_waited++; }
          if (t < aid_wait_since + aid_period) return;
      }
      if (aid_waitmix_on() && aid_mix_streak >= 3 && g_ax_lists == aid_lists_at_fire) {
          if (!aid_mix_since) { aid_mix_since = t; g_aid_mixwait++; }
          if (t < aid_mix_since + aid_period) return;
      } }
    aid_wait_since = 0; aid_mix_since = 0;
    late_note(1, t, aid_next, aid_period);
    aid_fire();
    u64 sched = aid_next - aid_debt + aid_period;
    aid_next += aid_period; aid_debt = 0;




    { static int sp = -1; if (sp < 0) { const char *e = getenv("AID_SPACING"); sp = e ? atoi(e) : 500; }
      u64 min_next = t + (u64)aid_period * (u64)sp / 1000;
      if (aid_catchup_on()) {
          aid_next = sched > min_next ? sched : min_next; aid_debt = aid_next - sched;
      } else if (aid_next < min_next) aid_next = min_next; }
    if (t > aid_next - aid_debt + 8ull * aid_period) {
        aid_next = t + aid_period; aid_debt = 0; }
}

static u32 dsp_rx[8]; static int dsp_rx_n;
static u32 boot_iram_mmem, boot_iram_len, boot_iram_addr;
int g_trace_dsp = 1;
static u32 crc32_mem(u32 addr, u32 len) {
    u32 crc = 0xFFFFFFFF;
    for (u32 i = 0; i < len; i++) {
        crc ^= rd8(addr + i);
        for (int k = 0; k < 8; k++) crc = (crc >> 1) ^ (0xEDB88320u & -(crc & 1));
    }
    return ~crc;
}
static void dsp_send(u32 mail) {
    dsp_mail = mail; dsp_mail_full = 1;
    REG(0x5008) |= 0x80;
    dsp_csr_prev |= 0x80;
    dsp_update_irq();
    if (g_trace_dsp && mail != 0xDCD10002 && mail != 0xDCD10001) fprintf(stderr, "[dsp] -> cpu %08x\n", mail);
}
static int dsp_booted;



static u32 mq_mail[64]; static u8 mq_irq[64]; static int mq_head, mq_n; static int cur_irq_on_pop;
void dsp_raise_irq(void) { REG(0x5008) |= 0x80; dsp_csr_prev |= 0x80; dsp_update_irq(); }
void dsp_push(u32 mail, int irq) {
    if (g_trace_dsp > 1) fprintf(stderr, "[dsp] -> cpu %08x (queued%s)\n", mail, irq ? ", irq" : "");
    if (!dsp_mail_full && mq_n == 0) {
        dsp_mail = mail; dsp_mail_full = 1; cur_irq_on_pop = 0;
        if (irq) dsp_raise_irq();
        return;
    }
    if (irq) { if (mq_n) mq_irq[(mq_head + mq_n - 1) & 63] = 1; else cur_irq_on_pop = 1; }
    if (mq_n < 64) { mq_mail[(mq_head + mq_n) & 63] = mail; mq_irq[(mq_head + mq_n) & 63] = 0; mq_n++; }
    else fprintf(stderr, "[dsp] mailbox queue overflow, mail %08x dropped\n", mail);
}
static void dsp_mail_popped(void) {
    { extern void bb_mail_from_dsp(u32 m) __attribute__((weak)); if (bb_mail_from_dsp) bb_mail_from_dsp(dsp_mail); }
    dsp_mail_full = 0;
    int irq = cur_irq_on_pop; cur_irq_on_pop = 0;
    if (mq_n) {
        dsp_mail = mq_mail[mq_head]; cur_irq_on_pop = mq_irq[mq_head];
        mq_head = (mq_head + 1) & 63; mq_n--; dsp_mail_full = 1;
    }
    if (irq) dsp_raise_irq();
}
enum { DSPM_ROM, DSPM_AX, DSPM_ZELDA, DSPM_CARD, DSPM_OTHER };
static int dsp_mode;
int snd_zelda_select(u32 hash, u32 crc); void snd_zelda_mail(u32 m);
static u32 ector_mem(u32 addr, u32 len) {
    u32 h = 0;
    for (u32 k = 0; k < len; k++) { h ^= rd8((addr | 0x80000000u) + k); h = (h << 3) | (h >> 29); }
    return h;
}
static u32 dsp_rom_cmd;
void dsp_rom_mode(void) { dsp_booted = 0; dsp_rx_n = 0; dsp_rom_cmd = 0; dsp_mode = DSPM_ROM; }
static int dsp_tasks_env = -1;
int dsp_tasks_on(void) { if (dsp_tasks_env < 0) { const char *e = getenv("DSP_TASKS"); dsp_tasks_env = !(e && atoi(e) == 0); } return dsp_tasks_env; }

void dsp_swap_ucode(u32 iram, u32 len) {
    u32 h = ector_mem(iram, len);
    fprintf(stderr, "[dsp] ucode switch: %08x len %x, hash %08x, crc32 %08x\n", iram, len, h, crc32_mem(iram | 0x80000000u, len));
    dsp_booted = 1; dsp_rx_n = 0;
    if (snd_zelda_select(h, crc32_mem(iram | 0x80000000u, len))) { dsp_mode = DSPM_ZELDA; return; }
    dsp_mode = DSPM_CARD;
    dsp_push(0xDCD10000u, 1);
}



static int ax_expect_addr; static u32 ax_list_len;
u64 g_ax_lists;
#include "prof.h"
static void dsp_mail_from_cpu_(u32 m);
static void dsp_mail_from_cpu(u32 m) { PROF_DO(PH_AUDIO, dsp_mail_from_cpu_(m)); }
static void dsp_mail_from_cpu_(u32 m) {
    { extern void bb_mail_to_dsp(u32 m) __attribute__((weak)); if (bb_mail_to_dsp) bb_mail_to_dsp(m); }
    if (dsp_booted && dsp_mode == DSPM_ZELDA) { snd_zelda_mail(m); return; }
    if (dsp_booted && dsp_mode == DSPM_CARD) {
        if (g_trace_dsp) fprintf(stderr, "[dsp] <- cpu %08x (card unlock program): DSP_DONE\n", m);
        dsp_push(0xDCD10003u, 1); dsp_rom_mode(); return;
    }
    if (dsp_booted) {
        if (ax_expect_addr) { ax_expect_addr = 0; g_ax_lists++; if (ax_active) snd_ax_run(m, ax_list_len); dsp_send(0xDCD10002); return; }
        if ((m >> 16) == 0xBABE) { ax_expect_addr = 1; ax_list_len = m & 0xFFFF; return; }
        if (m == 0xCDD10000) { dsp_send(0xDCD10001); return; }






        if ((m == 0xCDD10001 || m == 0xCDD10002) && dsp_tasks_on()) {
            if (g_trace_dsp) fprintf(stderr, "[dsp] <- cpu %08x: %s\n", m, m == 0xCDD10001 ? "switch to the next task (back to the ROM for its boot mails)" : "task cancelled (DSP_DONE, back to the ROM: 8071FEED)");
            ax_expect_addr = 0;
            if (m == 0xCDD10002) { dsp_push(0xDCD10003u, 1); dsp_rom_mode(); dsp_push(0x8071FEEDu, 0); }
            else dsp_rom_mode();
            return;
        }
        if ((m >> 16) == 0xCDD1) return;
    }
    if (g_trace_dsp) fprintf(stderr, "[dsp] <- cpu %08x\n", m);




    int pair_ok;
    if (!dsp_booted && dsp_tasks_on()) {
        if (!dsp_rom_cmd) { if ((m >> 16) == 0x80F3) dsp_rom_cmd = m; return; }
        dsp_rx[dsp_rx_n++ & 7] = dsp_rom_cmd; dsp_rx[dsp_rx_n++ & 7] = m; dsp_rom_cmd = 0; pair_ok = 1;
    } else { dsp_rx[dsp_rx_n++ & 7] = m; pair_ok = (dsp_rx_n & 1) == 0; }
    if (dsp_rx_n >= 2) {
        u32 cmd = dsp_rx[(dsp_rx_n - 2) & 7], arg = m;
        if (!dsp_booted && (cmd >> 16) == 0x80F3 && pair_ok) {
            switch (cmd) {
            case 0x80F3A001: boot_iram_mmem = arg; break;
            case 0x80F3C002: boot_iram_addr = arg; break;
            case 0x80F3A002: boot_iram_len = arg; break;
            case 0x80F3D001:
                fprintf(stderr, "[dsp] boot ucode: mmem %08x len %x dsp-addr %x start %x, crc32 %08x\n",
                        boot_iram_mmem, boot_iram_len, boot_iram_addr, arg,
                        crc32_mem(boot_iram_mmem | 0x80000000u, boot_iram_len));
                ax_active = snd_ax_select(boot_iram_mmem, boot_iram_len);
                dsp_booted = 1;
                dsp_rx_n = 0;
                dsp_mode = DSPM_AX;
                if (!ax_active && snd_zelda_select(ector_mem(boot_iram_mmem, boot_iram_len), crc32_mem(boot_iram_mmem | 0x80000000u, boot_iram_len))) { dsp_mode = DSPM_ZELDA; break; }
                dsp_send(0xDCD10000);
                break;
            }
        }
    }
}







u32 g_dsp_init_stub_mails;
static u32 dsp_init_stub_mail(void) {
    u32 hi = 0, lo = 0; int have_hi = 0;
    if ((((u32)rd8(0x81000000u) << 8) | rd8(0x81000001u)) != 0x029F) return 0;
    for (u32 a = 0x81000000u; a < 0x81000080u; a += 2) {
        u32 op = ((u32)rd8(a) << 8) | rd8(a + 1), imm = ((u32)rd8(a + 2) << 8) | rd8(a + 3);
        if (op == 0x16FC) { hi = imm; have_hi = 1; a += 2; }
        else if (op == 0x16FD && have_hi) { lo = imm; return ((hi | 0x8000u) << 16) | lo; }
    }
    return 0;
}

static void dsp_csr_write(void) {
    u32 v = REG(0x5008) & 0xFFFF;
    u32 w1c = v & 0xA8;
    v = (v & ~0xA8u) | (dsp_csr_prev & 0xA8 & ~w1c);
    if ((dsp_csr_prev & 4) && !(v & 4)) {
        u32 stub = (v & 0x800) ? 0 : dsp_init_stub_mail();
        dsp_mail = stub ? stub : 0x8071FEED; dsp_mail_full = 1;
        if (stub) { g_dsp_init_stub_mails++; if (g_trace_dsp) fprintf(stderr, "[dsp] started without its ROM (CSR bit 11 clear): the OS start-up program at 01000000 answers %08x\n", stub); }
        if (dsp_booted) fprintf(stderr, "[dsp] reset: waiting for a new ucode upload\n");
        dsp_booted = 0; dsp_rx_n = 0; dsp_rom_cmd = 0; ax_expect_addr = 0; dsp_mode = DSPM_ROM; mq_n = 0; cur_irq_on_pop = 0;
    }
    v &= ~1u;
    v &= ~0x400u;
    v = (v & ~0x200u) | (aram_done_tb ? 0x200u : 0);
    REG(0x5008) = (REG(0x5008) & 0xFFFF0000u) | v;
    dsp_csr_prev = v;
    dsp_update_irq();
}


static void di_update_irq(void) {
    u32 sr = REG(0x6000), cv = REG(0x6004);
    if (((sr & 0x10) && (sr & 0x08)) || ((sr & 0x04) && (sr & 0x02)) || ((sr & 0x40) && (sr & 0x20)) ||
        ((cv & 0x4) && (cv & 0x2)))
        pi_raise(PI_INT_DI);
    else pi_clear(PI_INT_DI);
}
static u32 di_prev_sr;
static u64 di_done_tb, di_dur;
static u32 di_cvr_int;
void di_cover(int open) {
    REG(0x6004) = (REG(0x6004) & 0x2) | (u32)(open & 1) | 4; di_cvr_int = 4;
    di_update_irq();
}

static void di_write(u32 off) {
    if (off == 0x6000) {
        u32 v = REG(0x6000);
        u32 keep = di_prev_sr & 0x54 & ~(v & 0x54);
        REG(0x6000) = (v & 0x2B) | keep;
        di_prev_sr = REG(0x6000);
    } else if (off == 0x6004) {
        u32 v = REG(0x6004);
        extern int g_di_cover_open __attribute__((weak));

        REG(0x6004) = (v & 0x2) | (u32)((&g_di_cover_open ? g_di_cover_open : 0) & 1) | (di_cvr_int & ~(v & 4));
        di_cvr_int = REG(0x6004) & 4;
    } else if (off == 0x601C && (REG(0x601C) & 1) && !di_done_tb) {



        u32 len = REG(0x6018);
        dvd_command(regs);
        static int mbps = -1;
        if (mbps < 0) { const char *e = getenv("DVD_SPEED_MBPS"); mbps = e ? atoi(e) : 16; }
        u64 delay = 40500000ull * 3 / 10000;
        if (mbps > 0) delay += (u64)len * 40500000ull / ((u64)mbps << 20);
        if (getenv("DVD_INSTANT")) delay = 0;
        di_done_tb = host_tb() + delay; di_dur = delay;
        if (!delay) di_tick();
    }
    di_update_irq();
}
static void di_tick_t(int once, u64 now_once) {
    u64 now;
    if (!di_done_tb || (now = once ? now_once : host_tb()) < di_done_tb) return;
    late_note(0, now, di_done_tb, di_dur);
    di_done_tb = 0;
    REG(0x601C) &= ~1u;
    { extern int g_di_cmd_error __attribute__((weak));
      if (&g_di_cmd_error && g_di_cmd_error) { g_di_cmd_error = 0; REG(0x6000) |= 0x04; di_prev_sr = REG(0x6000); di_update_irq(); return; } }
    REG(0x6000) |= 0x10;
    di_prev_sr = REG(0x6000);
    di_update_irq();
}


static u64 ai_start_tb;
static u32 ai_base;
static u32 ai_samples(void) {
    if (!(REG(0x6C00) & 1)) return ai_base;
    u32 rate = (REG(0x6C00) & 0x40) ? 32000 : 48000;
    return ai_base + (u32)((host_tb() - ai_start_tb) * rate / 40500000ull);
}
static u32 ai_prev_cr;
static void ai_write(u32 off) {
    if (off == 0x6C00) {
        u32 v = REG(0x6C00);
        if ((v & 1) && !(ai_prev_cr & 1)) ai_start_tb = host_tb();
        if (!(v & 1) && (ai_prev_cr & 1)) ai_base = ai_samples();
        if (v & 0x20) { ai_base = 0; ai_start_tb = host_tb(); REG(0x6C00) &= ~0x20u; }
        ai_prev_cr = REG(0x6C00);
    }
}








enum { PI_INT_SI = 0x8 };
void pad_input(int ch, u32 *hi, u32 *lo);
int pad_port_present(int ch);
static void si_update_irq(void) {
    u32 cc = REG(0x6434);
    if (((cc & 0x80000000u) && (cc & 0x40000000u)) || ((cc & 0x10000000u) && (cc & 0x08000000u)))
        pi_raise(PI_INT_SI);
    else pi_clear(PI_INT_SI);
}
static u8 si_buf_get(int i) { return (u8)(REG(0x6480 + (i & ~3)) >> (24 - 8 * (i & 3))); }
static void si_buf_put(int i, u8 b) {
    u32 *r = &REG(0x6480 + (i & ~3)); int sh = 24 - 8 * (i & 3);
    *r = (*r & ~(0xFFu << sh)) | ((u32)b << sh);
}
static void si_transfer(void) {
    u32 cc = REG(0x6434);
    int ch = (cc >> 1) & 3, inlen = (cc >> 8) & 0x7F;
    if (!inlen) inlen = 128;
    u8 cmd = si_buf_get(0), resp[16] = {0};
    int n = 0;
    u32 hi = 0x80000000u, lo = 0;
    pad_input(ch, &hi, &lo);
    { extern void bb_pad(int ch, u32 hi, u32 lo) __attribute__((weak)); if (bb_pad) bb_pad(ch, hi, lo); }
    if (!(hi & 0x80000000u)) { extern unsigned g_si_present_mask; g_si_present_mask |= 1u << ch; }
    if (!(hi & 0x80000000u)) {
        switch (cmd) {
        case 0x00: case 0xFF: resp[0] = 0x09; resp[1] = 0x00; resp[2] = 0x00; n = 3; break;
        case 0x41: case 0x42:
            resp[0] = 0x00; resp[1] = 0x80; resp[2] = resp[3] = resp[4] = resp[5] = 0x80; n = 10; break;
        case 0x40:
            for (int i = 0; i < 4; i++) { resp[i] = hi >> (24 - 8 * i); resp[4 + i] = lo >> (24 - 8 * i); }
            n = 8; break;
        default: n = 0;
        }
    }
    if (n) {
        for (int i = 0; i < inlen && i < 16; i++) si_buf_put(i, resp[i]);
    } else {
        cc |= 0x20000000u;
        REG(0x6438) |= 0x08000000u >> (8 * ch);
    }
    cc = (cc & ~1u) | 0x80000000u;
    REG(0x6434) = cc;
    si_update_irq();
}
static u32 si_cc_prev;
unsigned long long g_si_reads; u32 g_si_last_field;
u32 g_aram_top, g_aram_old8, g_aram_mode;
static void si_write(u32 off, u32 old) {
    { static int tr = -1, n; if (tr < 0) tr = hw_env_on("SI_TRACE");
      extern Ctx *g_ctx; extern u32 g_vi_fields;
      if (tr && off != 0x6480 && n++ < 300) fprintf(stderr, "[si] field %u: write %04x = %08x guest lr %08x\n", g_vi_fields, off,
                                                     REG(off), g_ctx ? g_ctx->lr : 0); }
    if (off == 0x6434) {
        u32 v = REG(0x6434);
        u32 keep = si_cc_prev & 0xB0000000u & ~(v & 0xB0000000u);
        REG(0x6434) = (v & ~0xB0000000u) | keep;
        if (v & 1) si_transfer();
        si_cc_prev = REG(0x6434);
        si_update_irq();
    } else if (off == 0x6438) {






        static int si_old = -1;
        if (si_old < 0) si_old = hw_env_on("SI_OLD");
        u32 v = REG(0x6438);
        REG(0x6438) = si_old ? 0 : old & ~(v & 0x0F0F0F0Fu) & ~0x80000000u & ~0x10101010u;
    }
}
unsigned g_si_polled_mask, g_si_present_mask;
static void si_poll(void) {
    u32 en = (REG(0x6430) >> 4) & 0xF;
    int any = 0;
    for (int ch = 0; ch < 4; ch++) {
        if (!(en & (8 >> ch))) continue;
        u32 hi, lo;
        pad_input(ch, &hi, &lo);
        { extern void bb_pad(int ch, u32 hi, u32 lo) __attribute__((weak)); if (bb_pad) bb_pad(ch, hi, lo); }
        g_si_polled_mask |= 1u << ch; if (!(hi & 0x80000000u)) g_si_present_mask |= 1u << ch;
        REG(0x6404 + 12 * ch) = hi; REG(0x6408 + 12 * ch) = lo;
        REG(0x6438) |= 0x20000000u >> (8 * ch);
        any = 1;
    }
    if (any) { REG(0x6434) |= 0x10000000u; si_cc_prev = REG(0x6434); si_update_irq(); }
}
#ifndef _WIN32
#include <execinfo.h>
#endif
static void si_read_inhi(u32 off) {
    int ch = (off - 0x6404) / 12;
    static int dbg = 0;
#ifndef _WIN32
    if (getenv("SI_BT") && dbg++ == 200) { void *bt[16]; int n = backtrace(bt, 16); backtrace_symbols_fd(bt, n, 2); }
#else
    (void)dbg;
#endif
    { static int tr = -1, n; if (tr < 0) tr = hw_env_on("SI_TRACE");
      extern Ctx *g_ctx; extern u32 g_vi_fields;
      if (tr && n++ < 400) fprintf(stderr, "[si] field %u: read in-hi ch%d (RDST %s) guest lr %08x\n", g_vi_fields, ch,
                                   (REG(0x6438) & (0x20000000u >> (8 * ch))) ? "set" : "clear", g_ctx ? g_ctx->lr : 0); }
    { extern u32 g_vi_fields; extern unsigned long long g_si_reads; extern u32 g_si_last_field;
      g_si_reads++; g_si_last_field = g_vi_fields; }
    REG(0x6438) &= ~(0x20000000u >> (8 * ch));
    if (!(REG(0x6438) & 0x20202020u)) { REG(0x6434) &= ~0x10000000u; si_cc_prev = REG(0x6434); si_update_irq(); }
}


static u32 read_word(u32 off) {
    switch (off) {
    case 0x0000: {






        void gx_sync(void); int gx_sync_poll(void);





        int gx_cp_status_nowait(void) __attribute__((weak)); u32 gx_cp_status_busy_word(u32 lo) __attribute__((weak));
        static int nowait = -1; if (nowait < 0) nowait = gx_cp_status_nowait ? gx_cp_status_nowait() : 0;
        extern int g_rr_mode; void rr_cp_rec(int busy, u32 word); int rr_cp_take(u32 *word);
        extern int g_gx_sync_cp __attribute__((weak));
        if (g_rr_mode == 2) {
            u32 w = 0; if (rr_cp_take(&w) == 1) return w;
            gx_sync();
        } else if (nowait && gx_cp_status_busy_word) {
            if (!gx_sync_poll()) {


                u32 w = gx_cp_status_busy_word(regs[0] & 0xFFFF);
                rr_cp_rec(1, w); return w;
            }
            rr_cp_rec(0, 0);
        } else { if (&g_gx_sync_cp) g_gx_sync_cp = 1; gx_sync(); if (&g_gx_sync_cp) g_gx_sync_cp = 0; }
        int gx_cp_bp_status(void);
        int gx_cp_fifo_status(void);
        int gx_cp_idle(void);
        return ((gx_cp_idle() ? 0x000Cu : 0) | (u32)gx_cp_fifo_status() | (gx_cp_bp_status() ? 0x10u : 0)) << 16 | (regs[0] & 0xFFFF);
    }
    case 0x1010: case 0x1014: case 0x1018: case 0x101C: case 0x1020: case 0x1024: case 0x1028: case 0x102C: {
        void hwcov_pe_read(u32); hwcov_pe_read(off); return regs[off >> 2];
    }
    case 0x100C: {
        void gx_pe_token_poll(void); gx_pe_token_poll(); return regs[off >> 2];
    }
    case 0x3000: return g_pi_cause;
    case 0x3004: return g_pi_mask;
    case 0x302C: return 0x246500B1;
    case 0x202C: return vi_beam();
    case 0x6C08: return ai_samples();
    case 0x5014: return regs[0x5014 >> 2] | 1;
    case 0x5038: return aid_left & 0x7FFF;


    case 0x5004: return ((dsp_mail_full ? 0x8000u : 0) | ((dsp_mail >> 16) & 0x7FFFu)) << 16 | (dsp_mail & 0xFFFF);
    }
    return regs[off >> 2];
}

volatile u32 g_vi_fbs[8]; volatile int g_vi_nfbs;

int vi_picture_lines(int *interlaced) {
    u32 vtr = REG(0x2000) >> 16, dcr = REG(0x2000) & 0xFFFF;
    int acv = (int)((vtr >> 4) & 0x3FF);
    *interlaced = !(dcr & 4);
    if (!(dcr & 1)) return 0;
    return (dcr & 4) ? acv : acv * 2;
}
u64 g_mmio_spin[0x2000];
int g_rjv_hw; u32 g_rjv_hwaddr;

u32 mmio_read(u32 addr, int size) {
    { extern int g_rjv_dry; if (__builtin_expect(g_rjv_dry, 0)) { if ((addr >> 25) == (0xCC000000u >> 25) && !g_rjv_hw) { g_rjv_hwaddr = addr; g_rjv_hw = 1; } return 0; } }
    if ((addr >> 16) == 0xCC00) {
        u32 off = addr & 0xFFFC;




        if (off == 0x5008 && aram_done_tb && (size == 4 || (addr & 2))) {
            static int on = -1;
            if (on < 0) { const char *e = getenv("ARAMPOLL"); on = !(e && atoi(e) == 0); }
            if (on) { int was = aram_done_tb != 0; aram_tick(); if (was && !aram_done_tb) g_aram_poll_done++; }
        }
        u32 v = read_word(off);
        {


            static u32 spin_off = ~0u, spin_val;
            if (off == spin_off && v == spin_val) g_mmio_spin[(off >> 2) & 0x1FFF]++;
            else { spin_off = off; spin_val = v; }
        }
        if (off >= 0x5000 && off <= 0x5008) {
            extern void bb_dsp_read(u32 reg, u32 v) __attribute__((weak));
            if (bb_dsp_read) {
                if (size == 4) { bb_dsp_read(off, v >> 16); bb_dsp_read(off | 2, v & 0xFFFF); }
                else if (size == 2) bb_dsp_read(addr & 0xFFFE, (addr & 2) ? (v & 0xFFFF) : (v >> 16));
            }
        }
        if (off == 0x5004 && (size == 4 || (addr & 2))) dsp_mail_popped();
        if (off >= 0x6404 && off < 0x6430 && (off - 0x6404) % 12 == 0) si_read_inhi(off);
        TRACE(seen_r, "[mmio] r%d %08x -> %08x\n", size * 8, addr, v);
        if (size == 2) v = (addr & 2) ? (v & 0xFFFF) : (v >> 16);
        if (size == 1) v = (v >> (24 - 8 * (addr & 3))) & 0xFF;
        return v;
    }
    if ((addr & 0xFF000000u) == 0xC8000000u) {
        u32 gx_efb_peek(u32); u32 v = gx_efb_peek(addr & ~3u);
        if (size == 2) v = (addr & 2) ? (v & 0xFFFF) : (v >> 16);
        if (size == 1) v = (v >> (24 - 8 * (addr & 3))) & 0xFF;
        return v;
    }
    { int mmu_rw_bytes(u32 ea, int size, int write, u32 *v); u32 v; if (mmu_rw_bytes(addr, size, 0, &v)) return v; }
    { u32 v; if (n64fix_read && n64fix_read(addr, size, &v)) return v; }
    mem_fault(addr, size, 0);
    return 0;
}

unsigned long long g_gx_fifo_bytes;
unsigned long long g_pf_mmw[256], g_pf_mmw_pipe;



void pf_mmw_note(char *out, int max, double dt) {
    static unsigned long long w0[256], p0;
    if (dt <= 0) dt = 1;
    int n = snprintf(out, max, " | writes outside RAM/s: GX FIFO %.0f", (g_pf_mmw_pipe - p0) / dt);
    for (int i = 0; i < 256 && n < max - 24; i++)
        if (g_pf_mmw[i] != w0[i]) n += snprintf(out + n, max - n, ", %02X %.0f", i, (g_pf_mmw[i] - w0[i]) / dt);
    p0 = g_pf_mmw_pipe;
    for (int i = 0; i < 256; i++) w0[i] = g_pf_mmw[i];
}
static void mmio_write_rest(u32 addr, u32 val, int size);




void mmio_write(u32 addr, u32 val, int size) {
    { extern int g_rjv_dry; if (__builtin_expect(g_rjv_dry, 0)) { if ((addr >> 25) == (0xCC000000u >> 25) && !g_rjv_hw) { g_rjv_hwaddr = addr; g_rjv_hw = 1; } return; } }
    if ((addr & 0xFFFFF000u) == 0xCC008000u) { g_pf_mmw_pipe++; g_gx_fifo_bytes += size; gx_pipe_write_c(val, size); return; }
    g_pf_mmw[addr >> 24]++;
    mmio_write_rest(addr, val, size);
}
static void __attribute__((noinline)) mmio_write_rest(u32 addr, u32 val, int size) {
    if ((addr >> 16) == 0xCC00) {
        g_gxw.ok = 0;
        TRACE(seen_w, "[mmio] w%d %08x <- %08x\n", size * 8, addr, val);
        {

            static int cplog = -1; static int ncp;
            if (cplog < 0) cplog = getenv("CP_LOG") ? atoi(getenv("CP_LOG")) : 0;
            if (cplog && (addr & 0xFFFFFF00u) == 0xCC000000u && ncp++ < cplog) {
                extern unsigned g_vi_fields;
                fprintf(stderr, "[cp] w%d %08x <- %08x (VI %u)\n", size * 8, addr, val, g_vi_fields);
            }
        }
        { void hwcov(int, u32, u32); hwcov(3, addr, size == 4 ? val : size == 2 ? ((addr & 2) ? val : val << 16) : val << (24 - 8 * (addr & 3))); }
        u32 off = addr & 0xFFFC;
        u32 *r = &regs[off >> 2];
        u32 old = *r;
        if (off == 0x3018 && (val & 1)) { void gx_fifo_reset(void); gx_fifo_reset(); }
        if (off == 0x0000 || (off >= 0x300C && off <= 0x3014) || (off >= 0x0020 && off <= 0x003C)) {

            static long flv = -2; static long fln; extern unsigned g_vi_fields;
            if (flv == -2) { const char *e = getenv("FIFOREG_LOG"); flv = e ? atol(e) : -1; fln = e && strchr(e, ':') ? atol(strchr(e, ':') + 1) : 400; }
            if (flv >= 0 && g_vi_fields >= (unsigned)flv && fln-- > 0) {
                extern Ctx *g_ctx;
                fprintf(stderr, "[fiforeg] VI %u w%d %08x <- %08x (lr %08x)\n", g_vi_fields, size * 8, addr, val, g_ctx ? g_ctx->lr : 0);
            }
        }
        if (((off >= 0x300C && off <= 0x3014) || (off >= 0x0020 && off <= 0x003C)) && gx_fifo_ev) gx_fifo_ev('R', addr, val);
        if (size == 4) *r = val;
        else if (size == 2) *r = (addr & 2) ? ((*r & 0xFFFF0000u) | val) : ((*r & 0xFFFF) | (val << 16));
        else { int sh = 24 - 8 * (addr & 3); *r = (*r & ~(0xFFu << sh)) | (val << sh); }
        if (off == 0x0000) { extern int g_cp_ctrl_written; g_cp_ctrl_written = 1;
                             if (size == 4 || (addr & 2)) { void gx_cp_kick(void); gx_cp_kick(); } }
        if (off == 0x0004 && (size == 4 || (addr & 2))) { void gx_cp_clear(u32); gx_cp_clear(size == 4 ? val & 0xFFFF : val); }
        if (off == 0x3000) { g_pi_cause &= ~(val & 0x2); }
        else if (off == 0x1008) pe_status_write(old);
        else if (off == 0x3004) { g_pi_mask = *r; g_irq_check = 1; }
        else if (off >= 0x2030 && off <= 0x203C) vi_update_irq();
        else if (off == 0x201C && (size == 4 || (addr & 2))) {
            u32 fb = (*r & 0x00FFFFFFu) << ((*r & 0x10000000u) ? 5 : 0);
            int have = 0; for (int i = 0; i < g_vi_nfbs; i++) if (g_vi_fbs[i] == fb) have = 1;
            if (!have) { if (g_vi_nfbs < 8) g_vi_fbs[g_vi_nfbs++] = fb; else { for (int i = 0; i < 7; i++) g_vi_fbs[i] = g_vi_fbs[i + 1]; g_vi_fbs[7] = fb; } }
            if (gx_vi_fb) gx_vi_fb(fb);
        }
        else if (off == 0x5028 && (size == 4 || (addr & 2))) aram_dma();
        else if (off == 0x5030 && (size == 4 || (addr & 2))) aid_addr_set = 1;
        else if (off == 0x5008) { dsp_csr_write(); }
        else if (off == 0x5034 && (size == 4 || (addr & 2))) aid_control_write(old);
        else if (off == 0x5000 && (size == 4 || (addr & 2))) { dsp_mail_from_cpu(REG(0x5000)); REG(0x5000) &= 0x7FFFFFFFu; }
        else if (off >= 0x6000 && off < 0x6040) di_write(off);
        else if (off >= 0x6800 && off < 0x683C) exi_reg_write(off, old);
        else if (off >= 0x6C00 && off < 0x6C20) ai_write(off);
        else if (off == 0x6430 || off == 0x6434 || off == 0x6438) si_write(off, old);
        return;
    }
    { int mmu_rw_bytes(u32 ea, int size, int write, u32 *v); if (mmu_rw_bytes(addr, size, 1, &val)) return; }
    mem_fault(addr, size, 1);
}


void hw_state_save(StBuf *b) {
    SB_VAR(b, regs); sb_put(b, "aram", hw_aram(), 0x01000000);
    SB_VAR(b, vi_next); SB_VAR(b, g_vi_fields);
    u32 fbs[9]; for (int i = 0; i < 8; i++) fbs[i] = g_vi_fbs[i]; fbs[8] = (u32)g_vi_nfbs; sb_put(b, "g_vi_fbs", fbs, sizeof fbs);
    SB_VAR(b, dsp_mail); SB_VAR(b, dsp_mail_full); SB_VAR(b, dsp_csr_prev); SB_VAR(b, dsp_rx); SB_VAR(b, dsp_rx_n);
    SB_VAR(b, boot_iram_mmem); SB_VAR(b, boot_iram_len); SB_VAR(b, boot_iram_addr); SB_VAR(b, dsp_booted); SB_VAR(b, dsp_mode);
    SB_VAR(b, mq_mail); SB_VAR(b, mq_irq); SB_VAR(b, mq_head); SB_VAR(b, mq_n); SB_VAR(b, cur_irq_on_pop);
    SB_VAR(b, ax_active); SB_VAR(b, ax_expect_addr); SB_VAR(b, ax_list_len);
    SB_VAR(b, aram_done_tb); SB_VAR(b, aram_dur);
    SB_VAR(b, aid_next); SB_VAR(b, aid_debt); SB_VAR(b, aid_period); SB_VAR(b, aid_left); SB_VAR(b, aid_addr_set); SB_VAR(b, aid_prog_streak);
    SB_VAR(b, aid_wait_since); SB_VAR(b, ai_start_tb); SB_VAR(b, ai_base); SB_VAR(b, ai_prev_cr);
    SB_VAR(b, di_prev_sr); SB_VAR(b, di_done_tb); SB_VAR(b, di_dur); SB_VAR(b, si_cc_prev);
    { void dvd_state_get(u32 *) __attribute__((weak)); u32 dv[4] = {0, 0, 0, 0}; if (dvd_state_get) dvd_state_get(dv); sb_put(b, "dvd_disc", dv, sizeof dv); SB_VAR(b, di_cvr_int); }
}
void hw_state_load(StRead *r) {
    g_gxw.ok = 0;
    SR_VAR(r, regs); sr_get(r, "aram", hw_aram(), 0x01000000);
    SR_VAR(r, vi_next); SR_VAR(r, g_vi_fields);
    u32 fbs[9];
    if (sr_get(r, "g_vi_fbs", fbs, sizeof fbs)) { for (int i = 0; i < 8; i++) g_vi_fbs[i] = fbs[i]; g_vi_nfbs = (int)fbs[8]; }
    SR_VAR(r, dsp_mail); SR_VAR(r, dsp_mail_full); SR_VAR(r, dsp_csr_prev); SR_VAR(r, dsp_rx); SR_VAR(r, dsp_rx_n);
    SR_VAR(r, boot_iram_mmem); SR_VAR(r, boot_iram_len); SR_VAR(r, boot_iram_addr); SR_VAR(r, dsp_booted); SR_VAR(r, dsp_mode);
    SR_VAR(r, mq_mail); SR_VAR(r, mq_irq); SR_VAR(r, mq_head); SR_VAR(r, mq_n); SR_VAR(r, cur_irq_on_pop);
    SR_VAR(r, ax_active); SR_VAR(r, ax_expect_addr); SR_VAR(r, ax_list_len);
    SR_VAR(r, aram_done_tb); SR_VAR(r, aram_dur);
    aid_debt = 0; SR_VAR(r, aid_next); SR_VAR(r, aid_debt); aid_on_since = aid_on_ticks = aid_made_ticks = 0;     SR_VAR(r, aid_period); SR_VAR(r, aid_left); SR_VAR(r, aid_addr_set); SR_VAR(r, aid_prog_streak);
    SR_VAR(r, aid_wait_since); SR_VAR(r, ai_start_tb); SR_VAR(r, ai_base); SR_VAR(r, ai_prev_cr);
    SR_VAR(r, di_prev_sr); SR_VAR(r, di_done_tb); SR_VAR(r, di_dur); SR_VAR(r, si_cc_prev);
    { void dvd_state_set(const u32 *) __attribute__((weak)); u32 dv[4] = {0, 0, 0, 0}; sr_get(r, "dvd_disc", dv, sizeof dv); if (dvd_state_set) dvd_state_set(dv); di_cvr_int = 0; SR_VAR(r, di_cvr_int); }
}
