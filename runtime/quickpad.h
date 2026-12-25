




#pragma once
#include <stdint.h>
#include "pad.h"




#define QP_HOLD (PADB_L | PADB_R | PADB_Z)
typedef struct { unsigned key; int start_was, req; unsigned pulse_until; } QpState;
static inline unsigned qp_step(QpState *q, unsigned buttons, int menu_open, unsigned vi) {
    unsigned k = q->key ? q->key : PADB_START;
    int start = (buttons & k) != 0, lr = (buttons & QP_HOLD) == QP_HOLD;
    if (q->key && lr) {
        if (start && !q->start_was && !menu_open) q->req = 1;
        buttons &= ~k;
    }
    q->start_was = start;
    if (q->pulse_until && vi < q->pulse_until) buttons |= k;
    else q->pulse_until = 0;
    return buttons;
}
static inline int qp_holding(unsigned buttons) { return (buttons & QP_HOLD) == QP_HOLD; }
static inline void qp_hand_on(QpState *q, unsigned vi) { q->pulse_until = vi + 4; }
