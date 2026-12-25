











#include "ppc.h"
#include "sx_host.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void ax_run_cmdlist(u32 addr, u32 size); int ax_select_ucode(u32 iram_addr, u32 len);
void ax_state_save(StBuf *b); void ax_state_load(StRead *r);
void ax_probe_dump(void); int ax_hq_on(void); void ax_set_hq(int on);
void sx_run_cmdlist(u32 addr, u32 size); int sx_select_ucode(u32 iram_addr, u32 len);
void sx_state_save(StBuf *b); void sx_state_load(StRead *r);
extern u64 g_ax_voices, g_ax_out_peak, g_sx_voices, g_sx_out_peak;

static int snd_new = -1;
int snd_engine_new(void) {
    if (snd_new < 0) { const char *e = getenv("SOUND_ENGINE"); snd_new = !(e && !strcmp(e, "old")); }
    return snd_new;
}
void snd_test_set_engine(int new_one) { snd_new = new_one ? 1 : 0; }

int snd_ax_select(u32 iram_addr, u32 len) {
    int ok = snd_engine_new() ? sx_select_ucode(iram_addr, len) : ax_select_ucode(iram_addr, len);
    if (ok) fprintf(stderr, "[audio] sound engine: %s\n", snd_engine_new() ? "Sentinel's own" : "the old one (SOUND_ENGINE=old)");
    return ok;
}




static volatile int switch_req; static int ax_running, zel_running;
static char switch_note[64]; static volatile int switch_note_seq;
int snd_engine_toggle_request(void) { if (zel_running || !ax_running) return 0; switch_req = 1; return 1; }
const char *snd_switch_note(int *seq) { *seq = switch_note_seq; return switch_note; }
static void snd_switch_now(void) {
    StBuf b = {0}; int to_new = !snd_engine_new();
    if (to_new) ax_state_save(&b); else sx_state_save(&b);
    if (b.err || !b.p) { free(b.p); return; }
    StRead r = {b.p, b.n, 0};
    snd_new = to_new;
    if (to_new) sx_state_load(&r); else ax_state_load(&r);
    free(b.p);
    snprintf(switch_note, sizeof switch_note, "Sound engine: %s", to_new ? "Sentinel's own" : "the old one"); switch_note_seq++;
    fprintf(stderr, "[audio] sound engine switched while playing: %s\n", to_new ? "Sentinel's own" : "the old one");
}
void snd_ax_run(u32 addr, u32 size) {
    ax_running = 1;
    { static int every = -1; static unsigned n;
      if (every < 0) { const char *e = getenv("SND_SWITCH_EVERY"); every = e ? atoi(e) : 0; }
      if (every > 0 && ++n % (unsigned)every == 0) switch_req = 1; }
    if (switch_req) { switch_req = 0; snd_switch_now(); }
    if (snd_engine_new()) sx_run_cmdlist(addr, size); else ax_run_cmdlist(addr, size);
}
void snd_ax_state_save(StBuf *b) { if (snd_engine_new()) sx_state_save(b); else ax_state_save(b); }
void snd_ax_state_load(StRead *r) { if (snd_engine_new()) sx_state_load(r); else ax_state_load(r); }
void snd_probe_dump(void) { if (snd_engine_new()) sxh_probe_dump(); else ax_probe_dump(); }
int snd_hq_on(void) { return snd_engine_new() ? sxh_hq_on() : ax_hq_on(); }
void snd_set_hq(int on) { ax_set_hq(on); sxh_set_hq(on); }
u64 snd_voices(void) { return g_ax_voices + g_sx_voices; }
u64 snd_out_peak(void) { return g_ax_out_peak > g_sx_out_peak ? g_ax_out_peak : g_sx_out_peak; }


int zelda_select(u32 hash); void zelda_mail(u32 m); void zelda_probe_dump(void);
void zelda_state_save(StBuf *b); void zelda_state_load(StRead *r);
int sj_select(u32 crc); void sj_mail(u32 m); void sj_state_save(StBuf *b); int sj_state_load(StRead *r);
void sjh_probe_dump(void);
extern u64 g_zelda_voices, g_sj_voices;
static int zel_new;


int snd_zelda_select(u32 hash, u32 crc) {
    zel_new = snd_engine_new();
    int ok = zel_new ? sj_select(crc) : zelda_select(hash);
    if (ok) zel_running = 1;
    if (ok) fprintf(stderr, "[audio] sound engine (Zelda family): %s\n", zel_new ? "Sentinel's own" : "the old one (SOUND_ENGINE=old)");
    return ok;
}
void snd_zelda_mail(u32 m) { if (zel_new) sj_mail(m); else zelda_mail(m); }
int snd_zelda_engine_new(void) { return zel_new; }
void snd_zelda_state_save(StBuf *b) { if (zel_new) sj_state_save(b); else zelda_state_save(b); }
static int st_has(StRead *r, const char *tag) { unsigned long m = r->missing; const void *d = sr_find(r, tag, 0); r->missing = m; return d != 0; }
void snd_zelda_state_load(StRead *r) {



    if (st_has(r, "sj")) { if (!zel_new) fprintf(stderr, "[audio] this save state was made with Sentinel's own Zelda-family mixer - its sound runs on it\n"); sj_state_load(r); zel_new = 1; return; }
    if (st_has(r, "expected_cmd_mails")) { if (zel_new) fprintf(stderr, "[audio] this save state was made with the old sound engine - its sound runs on the old one for this session\n"); zelda_state_load(r); zel_new = 0; return; }
    if (zel_new) sj_state_load(r); else zelda_state_load(r);
}
void snd_zelda_probe_dump(void) { zelda_probe_dump(); sjh_probe_dump(); }
u64 snd_zelda_voices(void) { return g_zelda_voices + g_sj_voices; }
