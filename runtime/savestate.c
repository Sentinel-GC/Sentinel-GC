








#include "ppc.h"
#include "pollfast.h"
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "modules.h"

#define MAX_DEPTH 256

volatile int g_resume;
static u32 plan_fn[MAX_DEPTH], plan_pc[MAX_DEPTH];
static int plan_n, plan_i, plan_bad;
#define MAX_SJ_PLAN 64
static struct { int frame; u32 site, env, sp, lr; } plan_sj[MAX_SJ_PLAN];
static int plan_nsj, sj_pick = -1;









static int plan_drop[MAX_DEPTH], plan_ndrop;
static int merge_split_frames(u32 *fn, u32 *pc, int n) {
    static int on = -1; if (on < 0) { const char *e = getenv("STATE_MERGE"); on = !(e && *e == '0'); }
    plan_ndrop = 0;
    if (!on) return n;
    static int idx[MAX_DEPTH];
    for (int k = 0; k < n; k++) idx[k] = k;
    int i = 0;
    while (i + 1 < n) {
        u32 at = guest_code_addr(pc[i]), next = guest_code_addr(fn[i + 1]);


        u32 w = at && at - 0x80000000u < 0x01800000u ? rd32(at) : 0, op = w >> 26;
        int jump = (op == 18 && !(w & 3)) || (op == 16 && !(w & 3)) ||
                   (op == 19 && ((w >> 1) & 0x3ff) == 528 && !(w & 1));
        u32 t = op == 18 ? pc[i] + (u32)(((s32)(w << 6)) >> 6) : op == 16 ? pc[i] + (u32)(s32)(s16)(w & 0xfffc) : fn[i + 1];
        if (jump && t == fn[i + 1] && next && !lookup_function(next) && guest_func_start(next, 0) == fn[i]) {
            fprintf(stderr, "[state] frames %08x / %08x joined (a jump %08x -> %08x between pieces an older build had "
                    "split; one function in this build)\n", fn[i], fn[i + 1], pc[i], t);
            pc[i] = pc[i + 1];
            plan_drop[plan_ndrop++] = idx[i + 1];
            memmove(fn + i + 1, fn + i + 2, (n - i - 2) * sizeof(u32)); memmove(pc + i + 1, pc + i + 2, (n - i - 2) * sizeof(u32));
            memmove(idx + i + 1, idx + i + 2, (n - i - 2) * sizeof(int));
            n--;
            continue;
        }
        i++;
    }
    return n;
}


void resume_set_plan(const u32 *fn, const u32 *pc, int n) {
    if (n > MAX_DEPTH) n = MAX_DEPTH;
    memcpy(plan_fn, fn, n * sizeof(u32)); memcpy(plan_pc, pc, n * sizeof(u32));
    n = merge_split_frames(plan_fn, plan_pc, n);
    plan_n = n; plan_i = 0; plan_bad = 0; plan_nsj = 0; sj_pick = -1;
    g_resume = n > 0;
}


void resume_set_sj(int n, const int *frame, const u32 *site, const u32 *env, const u32 *sp, const u32 *lr) {
    plan_nsj = n > MAX_SJ_PLAN ? MAX_SJ_PLAN : n;
    for (int i = 0; i < plan_nsj; i++) { int f = frame[i];
                                         for (int k = 0; k < plan_ndrop; k++) if (plan_drop[k] <= frame[i]) f--;
                                         plan_sj[i].frame = f; plan_sj[i].site = site[i]; plan_sj[i].env = env[i];
                                         plan_sj[i].sp = sp[i]; plan_sj[i].lr = lr[i]; }
}
int resume_sj_rearm(u32 site) {
    for (int i = 0; i < plan_nsj; i++)
        if (plan_sj[i].frame == plan_i - 1 && plan_sj[i].site == site) { sj_pick = i; return 1; }
    return 0;
}
void resume_sj_bind(void *jb) {
    void ctx_sj_rebind(u32 env, u32 sp, u32 lr, void *jb);
    if (sj_pick >= 0) ctx_sj_rebind(plan_sj[sj_pick].env, plan_sj[sj_pick].sp, plan_sj[sj_pick].lr, jb);
    sj_pick = -1;
}
void resume_miss(u32 pc) {
    if (!pc) return;
    fprintf(stderr, "[state] resume: no resume point at %08x in this build - cannot resume this thread\n", pc);
    plan_bad = 1; g_resume = 0;
    void resume_failed(void); resume_failed();
}


int resume_plan_done(void) { return !plan_bad && plan_i == plan_n; }
int resume_plan_left(void) { return plan_n - plan_i; }
int resume_plan_sj_frame(int i) { return i >= 0 && i < plan_nsj ? plan_sj[i].frame : -1; }



u32 resume_next_addr(u32 addr) {
    if (!g_resume || plan_i >= plan_n) return addr;
    u32 a = guest_code_addr(plan_fn[plan_i]);
    return a ? a : addr;
}
u32 resume_take(Ctx *c, u32 fn) {
    (void)c;
    if (!g_resume || plan_i >= plan_n) return 0;
    if (plan_fn[plan_i] != fn) {
        fprintf(stderr, "[state] resume: frame %d expected function %08x, entered %08x - cannot resume this thread\n",
                plan_i, plan_fn[plan_i], fn);
        plan_bad = 1; g_resume = 0;
        void resume_failed(void); resume_failed();
        return 0;
    }
    u32 pc = plan_pc[plan_i++];
    if (plan_i == plan_n) g_resume = 2;
    return pc;
}




#include "modules.h"
typedef struct { int kind; u32 ctx, pc, r1, lr; int fiber, problem, coro; } Parked;
int ctx_parked(Parked *out, int max);
int ctx_current_fiber_id(void);








extern const u32 g_code_patch_words[] __attribute__((weak));
static int patched_word(u32 a, u32 *v) {
    static int on = -1; if (on < 0) { const char *e = getenv("STATE_PATCH_WORDS"); on = !(e && *e == '0'); }
    if (!g_code_patch_words || !on) return 0;
    for (const u32 *p = g_code_patch_words; p[0]; p += 2) if (p[0] == a) { *v = p[1]; return 1; }
    return 0;
}
static u32 guest_word(u32 a) {
    int mmu_rw_bytes(u32 ea, int size, int write, u32 *v); u32 v = 0;
    if (patched_word(a, &v)) return v;
    if ((a >> 28) < 8u) return mmu_rw_bytes(a, 4, 0, &v) ? v : 0;
    return (a >= 0x80000000u && a < 0x81800000u) ? rd32(a) : 0;
}
static u32 code_word(u32 canon) { u32 a = guest_code_addr(canon); return a ? guest_word(a) : 0; }
static int lr_saved_at(u32 fn, u32 pc) {
    for (u32 a = fn; a < pc && a < fn + 0x400; a += 4) if ((code_word(a) & 0xFC1FFFFFu) == 0x7C0802A6u) return 1;
    return 0;
}






static int lr_kept_reg(u32 fn, u32 pc) {
    u32 m = 0; int x = -1;
    for (u32 a = fn; a < pc && a < fn + 0x400; a += 4) { u32 w = code_word(a);
        if ((w & 0xFC1FFFFFu) == 0x7C0802A6u) { m = a; x = (int)((w >> 21) & 31); break; } }
    if (x < 13) return 0;
    for (u32 a = m + 4; a < pc && a < fn + 0x400; a += 4) { u32 w = code_word(a), op = w >> 26, rs = (w >> 21) & 31, ra = (w >> 16) & 31;
        if (ra == 1 && ((op == 36 && (int)rs == x) || (op == 47 && (int)rs <= x))) return 0; }
    return x;
}


static const u32 *chain_gpr;
void state_chain_regs(const u32 *g) { chain_gpr = g; }
static int reg_saved(u32 fn, u32 pc, int x, u32 frame, u32 *v) {
    int stwu = 0;
    for (u32 a = fn; a < pc && a < fn + 0x400; a += 4) { u32 w = code_word(a), op = w >> 26, rs = (w >> 21) & 31, ra = (w >> 16) & 31;
        if ((w & 0xFFFF0000u) == 0x94210000u) { stwu = 1; continue; }
        if (!stwu || ra != 1 || !frame) continue;
        s32 d = (s32)(s16)(w & 0xFFFF);
        if (op == 36 && (int)rs == x) { *v = rd32(frame + (u32)d); return 1; }
        if (op == 47 && (int)rs <= x) { *v = rd32(frame + (u32)d + 4u * (u32)(x - (int)rs)); return 1; } }
    return 0;
}
static int frameless_at(u32 fn, u32 pc) {
    for (u32 a = fn; a < pc && a < fn + 0x400; a += 4) if ((code_word(a) & 0xFFFF0000u) == 0x94210000u) return 0;
    return 1;
}




static int piece_scan(u32 p, u32 x, u32 *call, int *calls, u32 *tails, u32 *tsite, int *nt, u32 *ind) {
    u32 ba = guest_code_addr(p); *calls = 0; *nt = 0; *ind = 0;
    u32 lw = 0, lac = 0, a;
    for (a = ba; ba && a < ba + 0x40000; a += 4) {
        u32 ac = 0; if (guest_func_start(a, &ac) != p) break;
        lw = guest_word(a); lac = ac;
        u32 w = lw, t = 0, c3 = 0;
        if (w >> 26 == 18) t = (w & 2 ? 0 : a) + (u32)(((s32)(w << 6)) >> 6 & ~3);
        else if (w >> 26 == 16) t = (w & 2 ? 0 : a) + (u32)(s32)(s16)(w & 0xFFFC);
        else if (w >> 26 == 19 && ((w >> 1) & 0x3FF) == 528 && !(w & 1) && !*ind) *ind = ac;
        if (!t) continue;
        u32 st = guest_func_start(t, &c3);
        if (!st || c3 != st) continue;
        if (w & 1) { if (st == x) { *call = ac; (*calls)++; } }
        else if (st != p && *nt < 32) { tails[*nt] = st; tsite[(*nt)++] = ac; }
    }





    if (ba && lac && *nt < 32) {
        u32 c4 = 0, st = guest_func_start(a, &c4);
        u32 xo = (lw >> 1) & 0x3FF;
        int ends = (lw >> 26 == 18 && !(lw & 1)) || (lw >> 26 == 19 && (xo == 16 || xo == 528) && ((lw >> 21) & 0x14) == 0x14 && !(lw & 1));
        if (st && c4 == st && st != p && !ends) { tails[*nt] = st; tsite[(*nt)++] = lac; }
    }
    return 0;
}
int state_piece_path(u32 b, u32 x, u32 *pf, u32 *ps);
static int ram_points_to(u32 x) {
    u32 rx = guest_code_addr(x); if (!rx) rx = x;
    for (u32 a = 0x80003100u; a < 0x81800000u; a += 4) if (rd32(a) == rx) return 1;
    return 0;
}
static int piece_back(const u32 *q, const u32 *from, const u32 *site, int hit, u32 hsite, u32 *pf, u32 *ps) {
    u32 chain[8], sites[8]; int m = 0; u32 s2 = hsite;
    for (int k = hit; k >= 0 && m < 8; k = (int)from[k]) { chain[m] = q[k]; sites[m++] = s2; s2 = site[k]; if (from[k] == ~0u) break; }
    for (int j = 0; j < m; j++) { pf[j] = chain[m - 1 - j]; ps[j] = sites[m - 1 - j]; }
    return m;
}
static int piece_path(u32 b, u32 x, u32 *pf, u32 *ps) {
    u32 q[64], from[64], site[64]; int qh = 0, qn = 0, ind_node = -1; u32 ind_site = 0;
    q[qn] = b; from[qn] = ~0u; site[qn++] = 0;
    for (; qh < qn; qh++) {
        u32 call, tails[32], ts[32], ind; int calls, nt;
        piece_scan(q[qh], x, &call, &calls, tails, ts, &nt, &ind);
        int hit = -1; u32 hsite = 0;
        if (calls == 1) { hit = qh; hsite = call; }
        else if (calls > 1) return -1;
        for (int k = 0; k < nt && hit < 0; k++) if (tails[k] == x) { hit = qh; hsite = ts[k]; }
        if (ind && ind_node < 0) { ind_node = qh; ind_site = ind; }
        if (hit >= 0) return piece_back(q, from, site, hit, hsite, pf, ps);
        for (int k = 0; k < nt && qn < 64; k++) {
            int seen = 0; for (int j = 0; j < qn; j++) seen |= q[j] == tails[k];
            int depth = 0; for (int j = qh; j >= 0 && from[j] != ~0u; j = (int)from[j]) depth++;
            if (!seen && depth < 7) { q[qn] = tails[k]; from[qn] = (u32)qh; site[qn++] = ts[k]; }
        }
    }


    if (ind_node >= 0 && (ram_points_to(x) || qn == 1)) return piece_back(q, from, site, ind_node, ind_site, pf, ps);
    return 0;
}

int state_piece_path(u32 b, u32 x, u32 *pf, u32 *ps) { return piece_path(b, x, pf, ps); }

int state_chain_fr(u32 pc, u32 r1, u32 lr, u32 *fn, u32 *pcs, u32 *frames, int max);
int state_chain(u32 pc, u32 r1, u32 lr, u32 *fn, u32 *pcs, int max) { return state_chain_fr(pc, r1, lr, fn, pcs, 0, max); }

int state_chain_fr(u32 pc, u32 r1, u32 lr, u32 *fn, u32 *pcs, u32 *frames, int max) {
    u32 tf[MAX_DEPTH], tp[MAX_DEPTH], tr[MAX_DEPTH]; int n = 0;
    u32 canon = 0, st = guest_func_start(pc, &canon);
    if (!st) return -1;
    tr[n] = r1; tf[n] = st; tp[n++] = canon;
    u32 f = r1;
    { int kr = lr_kept_reg(st, canon); if (kr && chain_gpr) lr = chain_gpr[kr]; else if (kr) return -5; }
    if (lr && (lr_kept_reg(st, canon) || !lr_saved_at(st, canon))) {
        u32 c2 = 0, s2 = guest_func_start(lr - 4, &c2);
        if (s2) {
            int fl = frameless_at(st, canon);
            u32 cf = fl ? r1 : rd32(r1);
            tr[0] = fl ? 0 : r1; tr[n] = cf; tf[n] = s2; tp[n++] = c2; f = cf;
        }
    }
    for (int d = 0; d < MAX_DEPTH - 2 && f >= 0x80000000u && f < 0x817FFFF8u; d++) {
        u32 nf = rd32(f);
        if (nf <= f || nf >= 0x817FFFF8u) break;
        u32 ret = rd32(nf + 4), c2 = 0, s2;
        { int kr = lr_kept_reg(tf[n - 1], tp[n - 1]);
          if (kr) { u32 v = 0; int got = 0;
              for (int j = n - 2; j >= 0 && !got; j--) got = reg_saved(tf[j], tp[j], kr, tr[j], &v);
              if (!got) { if (!chain_gpr) return -5; v = chain_gpr[kr]; }
              ret = v; } }
        s2 = ret ? guest_func_start(ret - 4, &c2) : 0;
        if (!s2) {
            if (ret >= 0x80003100u && ret < 0x81800000u && rd32(nf) && !guest_code_addr(ret - 4)) return -3;
            break;
        }
        u32 wa = guest_code_addr(c2), w = wa ? guest_word(wa) : 0;
        if (!((w >> 26 == 18 && (w & 1)) || (w >> 26 == 19 && (w & 1) && (((w >> 1) & 0x3FF) == 16 || ((w >> 1) & 0x3FF) == 528)))) {



            u32 up = rd32(nf);
            if (up > nf && up < 0x817FFFF8u && rd32(up + 4) && guest_func_start(rd32(up + 4) - 4, &c2)) {
                static int said; if (said++ < 3)
                    fprintf(stderr, "[state] chain cut: the return address %08x follows no call (%08x there) but the stack goes on - not describable\n", ret, w);
                return -6;
            }
            break;
        }
        tr[n] = nf; tf[n] = s2; tp[n++] = c2;
        f = nf;
        if (n >= max) return -2;
    }




    for (int i = 0; i + 1 < n; i++) {
        u32 wa = guest_code_addr(tp[i + 1]), w = wa ? guest_word(wa) : 0;
        if (!(w >> 26 == 18 && (w & 1))) continue;
        u32 t = (w & 2 ? 0 : wa) + (u32)(((s32)(w << 6)) >> 6 & ~3), tc = 0, ts = guest_func_start(t, &tc);
        if (ts == tf[i]) continue;
        u32 pf[8], ps[8]; int np = piece_path(ts, tf[i], pf, ps);
        if (np <= 0 || n + np >= MAX_DEPTH || n + np > max) {
            static int said; if (said++ < 3)
                fprintf(stderr, "[state] chain link not proven: %08x calls %08x at %08x, but the next frame is %08x (%s)\n",
                        tf[i + 1], ts, tp[i + 1], tf[i], np < 0 ? "called from several places there" : "no path to it found");
            return -4;
        }
        for (int k = n - 1; k > i; k--) { tf[k + np] = tf[k]; tp[k + np] = tp[k]; tr[k + np] = tr[k]; }
        for (int j = 0; j < np; j++) { tf[i + np - j] = pf[j]; tp[i + np - j] = ps[j]; tr[i + np - j] = 0; }
        n += np; i += np - 1;
    }
    for (int i = 0; i < n; i++) { fn[i] = tf[n - 1 - i]; pcs[i] = tp[n - 1 - i]; if (frames) frames[i] = tr[n - 1 - i]; }
    return n;
}



PF_HOOK_DECL(g_pf_hook_probe);
void state_probe(Ctx *c) {
    static int done = -1; static double at;
    if (done < 0) { const char *e = getenv("STATE_PROBE"); done = !e; at = e ? atof(e) : 0; }
    if (done) { PF_HOOK_CLEAR(g_pf_hook_probe); return; }
    extern u32 g_vi_fields;
    if (g_vi_fields < at * 60) return;
    extern volatile u32 g_irq_pc;
    if (!g_irq_pc) return;
    done = 1;
    Parked p[64]; int n = ctx_parked(p, 64), ok = 0, bad = 0;
    u32 fn[MAX_DEPTH], pc[MAX_DEPTH];
    int d = state_chain(g_irq_pc, c->r[1], c->lr, fn, pc, MAX_DEPTH);
    fprintf(stderr, "[state] probe at VI %u: the running fiber %d is at %08x, %d frames%s\n", g_vi_fields,
            ctx_current_fiber_id(), g_irq_pc, d, d > 0 ? "" : " - NOT resumable");
    if (d > 0) { ok++; fprintf(stderr, "[state]   chain:"); for (int i = 0; i < d; i++) fprintf(stderr, " %08x@%08x", fn[i], pc[i]); fprintf(stderr, "\n"); } else bad++;
    for (int i = 0; i < n; i++) {
        static const char *kn[] = {"running", "OSSaveContext", "interrupt", "setjmp"};
        int k = p[i].kind;
        int dd = p[i].problem || (k == 2 && !p[i].pc) ? -9 : state_chain(p[i].pc, p[i].r1, k == 2 ? p[i].lr : 0, fn, pc, MAX_DEPTH);
        fprintf(stderr, "[state]   fiber %d %s ctx %08x at %08x: %s", p[i].fiber, k >= 0 && k <= 3 ? kn[k] : "outer setjmp",
                p[i].ctx, p[i].pc, dd > 0 ? "" : p[i].problem ? "NOT resumable (a live setjmp in an outer frame)" :
                k == 2 && !p[i].pc ? "NOT resumable (interrupted at a place with no guest position)" : "NOT resumable");
        if (dd > 0) { ok++; fprintf(stderr, "%d frames:", dd); for (int j = 0; j < dd; j++) fprintf(stderr, " %08x@%08x", fn[j], pc[j]); }
        else bad++;
        fprintf(stderr, "\n");
    }
    fprintf(stderr, "[state] probe: %d of %d threads / coroutines describable as resume plans%s\n", ok, ok + bad,
            bad ? " - a save state would wait for a better moment" : "");
}
