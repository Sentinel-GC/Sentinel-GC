

#pragma once
#include "ppc.h"

extern int g_sxh_any;

typedef struct {
    int live, place, at;
    u32 addr;
    int *sd[3]; int dq[3];
    int *su[3]; int uq;
    int pv0[3], pqe, pqu;
} SxhBlock;

void sxh_program(u32 hash, int old_layout);
int  sxh_hq_on(void);
void sxh_set_hq(int on);



int sxh_hq_block(u32 coef_select, u32 ratio, u16 *frac, s32 hist[4], s32 *out, int n, s32 (*next)(void *), void *voice);
int  sxh_azimuth(int vl, int vr, int vs, int wide);
void sxh_gains(int az, int hq12, int *g);
void sxh_musyx_test_reset(void);
void sxh_probe_dump(void);
void sxh_trace(u32 addr, const u16 *w, const char *when);

void sxh_list_begin(void);
void sxh_command(u32 cmd);
void sxh_frame_start(void);
void sxh_voices_begin(u32 head);
void sxh_block_begin(SxhBlock *b, u32 addr, const u16 *w, u32 on, int at);
void sxh_block_end(SxhBlock *b, const s32 *smp, const u16 *w, u32 on);
void sxh_return(int id, int side, u32 addr);
void sxh_aux_exchange(int id, u32 rd_addr);
void sxh_main_stored(u32 addr);
void sxh_main_replaced(u32 addr, int opposite);
void sxh_compressor(u32 gains);
void sxh_output(const s32 *ml, const s32 *mr, u32 surround_addr);
void sxh_state_loaded(void);
