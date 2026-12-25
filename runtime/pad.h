
#pragma once
#include <stdint.h>
enum { PADB_DL = 0x1, PADB_DR = 0x2, PADB_DD = 0x4, PADB_DU = 0x8, PADB_Z = 0x10, PADB_R = 0x20, PADB_L = 0x40,
       PADB_A = 0x100, PADB_B = 0x200, PADB_X = 0x400, PADB_Y = 0x800, PADB_START = 0x1000 };
typedef struct { int active; uint16_t buttons; int sx, sy, cx, cy, l, r; } PadLive;
#define PAD_PORTS 4
extern PadLive g_pad_lives[PAD_PORTS];
#define g_pad_live g_pad_lives[0]
int pad_port_present(int ch);
extern void (*g_platform_poll)(void);
