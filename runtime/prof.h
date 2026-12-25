



#pragma once
enum { PH_GAME, PH_GX, PH_PRIM, PH_TEXDEC, PH_GLDRAW, PH_GLTEX, PH_READBACK, PH_COPY, PH_PRESENT, PH_AUDIO, PH_IDLE,
       PH_GXWAIT,
       PH_N };


extern volatile int g_prof_slot[3];
extern __thread volatile int *g_prof_phase_p;
#define g_prof_phase (*g_prof_phase_p)
#define PROF_DO(p, stmt) do { int _prof_s = g_prof_phase; g_prof_phase = (p); stmt; g_prof_phase = _prof_s; } while (0)
#define PROF_PUSH(p) int _prof_saved = g_prof_phase; g_prof_phase = (p)
#define PROF_POP() (g_prof_phase = _prof_saved)
void prof_frame(void);
void prof_register_gx_thread(void);
void prof_register_game_thread(void);
