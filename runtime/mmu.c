




















#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>

extern Ctx *g_ctx;
extern const u32 g_dsi_handler_ptr __attribute__((weak));
void call_indirect(Ctx *c, u32 addr);
void ctx_save_regs(Ctx *c, u32 ctx, u32 srr0, u32 srr1);
void ctx_bind_current_at(u32 ctx, jmp_buf *jb, u32 ipc); void ctx_unbind(u32 ctx);

int g_mmu_on;
unsigned long long g_mmu_walks, g_mmu_faults, g_mmu_prot_faults, g_mmu_unhandled, g_mmu_tlbie;
#define VSEGS 8
static u8 *vmap[VSEGS << 16];
static u8 vmap_w[VSEGS << 16];
static int mmu_depth;

void mmu_flush_all(void) { memset(vmap, 0, sizeof vmap); memset(vmap_w, 0, sizeof vmap_w); }
void mmu_set_sdr1(u32 v) { g_mmu_on = v != 0; mmu_flush_all(); }
void ppc_tlbie(Ctx *c, u32 ea) {
    (void)c; g_mmu_tlbie++;


    for (u32 pg = (ea >> 12) & 0x3F; pg < (VSEGS << 16); pg += 0x40) { vmap[pg] = 0; vmap_w[pg] = 0; }
}


static u32 pte_find(u32 ea, u32 sr) {
    u32 sdr1 = g_ctx->spr[25];
    u32 htaborg = sdr1 & 0xFFFF0000u, htabmask = sdr1 & 0x1FF;
    u32 vsid = sr & 0x00FFFFFFu, pi = (ea >> 12) & 0xFFFF, api = pi >> 10;
    for (int h = 0; h < 2; h++) {
        u32 hash = ((vsid & 0x7FFFF) ^ pi);
        if (h) hash = ~hash;
        u32 pteg = (htaborg & 0xFE000000u) | ((((htaborg >> 16) & 0x1FF) | ((hash >> 10) & htabmask)) << 16) | ((hash & 0x3FF) << 6);
        for (int i = 0; i < 8; i++) {
            u32 a = 0x80000000u | (pteg + 8 * i), w0 = rd32(a);
            if ((w0 >> 31) && ((w0 >> 7) & 0xFFFFFF) == vsid && ((w0 >> 6) & 1) == (u32)h && (w0 & 0x3F) == api) return a;
        }
    }
    return 0;
}









unsigned long long g_mmu_os_dsi;
static int os_dsi_on(void) { static int on = -1; if (on < 0) { const char *e = getenv("OS_DSI"); on = !(e && *e == '0'); } return on; }
static int dsi_via_os(Ctx *c, u32 ea, u32 dsisr) {
    u32 ctx = rd32(0x800000D4u), h = rd32(0x80003008u);
    if (!ctx || (h >> 24) != 0x80) return 0;
    if (g_mmu_os_dsi++ == 0)
        fprintf(stderr, "[mmu] page fault at %08x: delivered to the game's own OS exception handler %08x (__OSExceptionTable[DSI])\n", ea, h);
    jmp_buf jb;
    Ctx save_, *sv = &save_;
    *sv = *c;
    mmu_depth++;
    ctx_save_regs(c, ctx, c->lr, c->msr);
    wr16(ctx + 0x1A2, rd16(ctx + 0x1A2) | 2);
    ctx_bind_current_at(ctx, &jb, 0);
    if (setjmp(jb)) {
        ctx_unbind(ctx);
        *c = *sv;
        mmu_depth--;
        return 1;
    }
    c->spr[18] = dsisr; c->spr[19] = ea;
    c->msr &= ~0x8000u;
    c->r[3] = 2; c->r[4] = ctx;
    call_indirect(c, h);
    ctx_unbind(ctx);
    *c = *sv;
    mmu_depth--;
    return 1;
}










unsigned long long g_mmu_vec_dsi;
void interp_call(Ctx *c, u32 pc);


jmp_buf *g_vec_dsi_jb;
void *g_vec_dsi_fiber;
int vec_dsi_rfi(u32 t) { if (g_vec_dsi_jb && (t | 0x80000000u) == VEC_DSI_RETURN) ctx_longjmp_home(g_vec_dsi_fiber, g_vec_dsi_jb); return 0; }






static int os_dsi_registered(void) {
    u32 h = rd32(0x80003008u), mc = rd32(0x80003004u), pm = rd32(0x80003038u);
    return (h >> 24) == 0x80 && h != mc && h != pm;
}
static int dsi_via_vector(Ctx *c, u32 ea, u32 dsisr) {
    u32 w = rd32(0x80000300u), ctx = rd32(0x800000D4u);
    if ((w >> 26) != 18 || (w & 3) || !ctx) return 0;
    if (os_dsi_registered()) return 0;
    if (g_mmu_vec_dsi++ == 0)
        fprintf(stderr, "[mmu] page fault at %08x: the game's own DSI vector (0x300 branches to %08x) handles it (its OS "
                "exception table holds the default handler %08x)\n", ea, 0x80000300u + (((int32_t)(w << 6)) >> 6 & ~3), rd32(0x80003008u));
    jmp_buf jb;
    Ctx save_, *sv = &save_;
    *sv = *c;
    mmu_depth++;
    jmp_buf *outer = g_vec_dsi_jb;
    void *outer_f = g_vec_dsi_fiber;
    ctx_bind_current_at(ctx, &jb, 0);
    if (setjmp(jb)) {
        ctx_unbind(ctx);
        g_vec_dsi_jb = outer; g_vec_dsi_fiber = outer_f;
        *c = *sv;
        mmu_depth--;
        return 1;
    }
    g_vec_dsi_jb = &jb; g_vec_dsi_fiber = ctx_current_fiber();
    c->spr[18] = dsisr; c->spr[19] = ea;
    c->spr[26] = VEC_DSI_RETURN; c->spr[27] = c->msr;
    c->msr &= ~0x8030u;
    interp_call(c, 0x80000300u);
    ctx_unbind(ctx);
    g_vec_dsi_jb = outer; g_vec_dsi_fiber = outer_f;
    *c = *sv;
    mmu_depth--;
    return 1;
}

static void dsi(u32 ea, u32 dsisr) {
    Ctx *c = g_ctx;
    u32 hp = &g_dsi_handler_ptr ? g_dsi_handler_ptr : 0, handler = hp ? rd32(hp) : 0;
    static int trace = -1;
    if (trace < 0) trace = getenv("MMU_TRACE") ? atoi(getenv("MMU_TRACE")) : 0;
    if (trace > 0) { trace--; fprintf(stderr, "[mmu] DSI %08x dsisr %08x -> handler %08x (lr %08x)\n", ea, dsisr, handler, c->lr); }
    if (!handler && mmu_depth <= 2 && os_dsi_on() && (dsi_via_vector(c, ea, dsisr) || dsi_via_os(c, ea, dsisr))) return;
    if (!handler || mmu_depth > 2) {
        if (g_mmu_unhandled++ < 5)
            fprintf(stderr, "[unimpl] virtual memory (MMU): page fault at %08x (dsisr %08x) with no game handler known%s\n",
                    ea, dsisr, mmu_depth > 2 ? " (nested faults)" : " (knowngames \"dsi_handler\")");
        return;
    }


    Ctx save_, *sv = &save_;
    mmu_depth++;
    *sv = *c;
    u32 ctx = (c->r[1] - 0x400) & ~7u;
    ctx_save_regs(c, ctx, c->lr, c->msr);
    u32 sp = ctx - 0x100;
    wr32(sp, c->r[1]);
    c->spr[18] = dsisr; c->spr[19] = ea;
    c->r[1] = sp; c->r[3] = 2; c->r[4] = ctx; c->r[5] = dsisr; c->r[6] = ea;
    c->cr[1] &= ~2u;
    c->msr &= ~0x8000u;
    call_indirect(c, handler);
    *c = *sv;
    mmu_depth--;
}






int mmu_fault_depth(void) { return mmu_depth; }


u8 *mmu_ptr(u32 ea, int size, int write) {
    if ((ea >> 28) >= VSEGS || ((ea & 0xFFF) + (u32)size) > 0x1000) return 0;
    u32 pg = ea >> 12;
    if (vmap[pg] && (!write || vmap_w[pg])) return vmap[pg] + (ea & 0xFFF);
    u32 sr = g_ctx->sr[ea >> 28];
    for (int tries = 0; tries < 4; tries++) {
        g_mmu_walks++;
        u32 pa = pte_find(ea, sr);
        if (!pa) { g_mmu_faults++; dsi(ea, 0x40000000u | (write ? 0x02000000u : 0)); continue; }
        u32 w1 = rd32(pa + 4), pp = w1 & 3;
        int key = (g_ctx->msr & 0x4000) ? (sr >> 29) & 1 : (sr >> 30) & 1;
        int can_w = key ? pp == 2 : pp != 3, can_r = !(key && pp == 0);
        if ((write && !can_w) || !can_r) { g_mmu_prot_faults++; dsi(ea, 0x08000000u | (write ? 0x02000000u : 0)); continue; }
        u32 nw1 = w1 | 0x100 | (write ? 0x80 : 0);
        if (nw1 != w1) wr32(pa + 4, nw1);
        u32 phys = (w1 & 0xFFFFF000u) & 0x01FFFFFFu;
        if (phys >= MEM1_SIZE) return 0;
        vmap[pg] = g_mem + phys;
        vmap_w[pg] = can_w && (nw1 & 0x80);
        return vmap[pg] + (ea & 0xFFF);
    }
    return 0;
}


int mmu_rw_bytes(u32 ea, int size, int write, u32 *v) {
    if (!g_mmu_on || (ea >> 28) >= VSEGS) return 0;
    u32 r = 0;
    for (int i = 0; i < size; i++) {
        u8 *p = mmu_ptr(ea + i, 1, write);
        if (!p) return 0;
        if (write) *p = (u8)(*v >> (8 * (size - 1 - i)));
        else r = (r << 8) | *p;
    }
    if (!write) *v = r;
    return 1;
}

void mmu_stats(void) {
    if (!g_mmu_walks && !g_mmu_faults) return;
    fprintf(stderr, "[stats] virtual memory (MMU): %llu page-table walks, %llu page faults handled by the game (%llu for a "
            "store to a read-only page; %llu through its own OS exception table), %llu without a handler, %llu tlbie\n", g_mmu_walks,
            g_mmu_faults + g_mmu_prot_faults, g_mmu_prot_faults, g_mmu_os_dsi, g_mmu_unhandled, g_mmu_tlbie);
    extern unsigned g_state_fault_waits __attribute__((weak));
    if (&g_state_fault_waits && g_state_fault_waits)
        fprintf(stderr, "[stats] save states: %u tries waited because the game was handling a page fault (02 #408)\n", g_state_fault_waits);
}
