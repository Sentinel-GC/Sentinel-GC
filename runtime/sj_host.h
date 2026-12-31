
#ifndef SJ_HOST_H
#define SJ_HOST_H
typedef struct { int base, source, loops, placed, sends; } SjhFields;
void sjh_frame_start(void);
void sjh_voice_at(u32 addr, u32 n);
void sjh_voice(const u16 *w, const SjhFields *f);
void sjh_main_ramp(int right, const s16 *in, u32 vol, s32 step);
void sjh_frame_end(const s16 *l, const s16 *r, u32 volume);
void sjh_probe_dump(void);
#endif
