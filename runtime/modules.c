















#include "modules.h"
#include <stdio.h>
#include <stdlib.h>

static GuestModule *modules;
u32 g_code_epoch = 1;
static unsigned code_gen = 1;
int g_trace_modules = -1;
static int rel_dirty = 1, have_rels;






#define LK_N 16384
static struct { u32 addr, epoch; GuestFn fn; } lk[LK_N];
static u32 lk_epoch = 1;
static int lk_on = -1;
#define ID_N 4096
static GuestModule *by_id[ID_N];
static int ids_built;
void rt_register_module(GuestModule *m) { m->next = modules; modules = m; m->gen = 0; if (m->rel) have_rels = 1; ids_built = 0; lk_epoch++; g_code_epoch++; }
void rt_code_changed(void) { code_gen++; rel_dirty = 1; lk_epoch++; g_code_epoch++; }

int rt_in_code(u32 addr) {
    for (GuestModule *m = modules; m; m = m->next) if (!m->rel && !m->exact && addr >= m->code_lo && addr < m->code_hi) return 1;
    return 0;
}

static int ram_ptr(u32 a) { return a >= 0x80000000u && a < 0x81800000u && !(a & 3); }
#define NMOD_MAX 8192
static GuestModule *idchain_mod[NMOD_MAX], *idchain_next[NMOD_MAX];
static int nidchain;
static void build_ids(void) {
    for (int i = 0; i < ID_N; i++) by_id[i] = 0;
    nidchain = 0;
    for (GuestModule *m = modules; m; m = m->next) if (m->rel) m->rel->slot = -1;
    for (GuestModule *m = modules; m; m = m->next)
        if (m->rel && nidchain < NMOD_MAX) {
            unsigned h = m->rel->id % ID_N;
            idchain_mod[nidchain] = m; idchain_next[nidchain] = by_id[h]; by_id[h] = m; nidchain++;
            m->rel->slot = nidchain - 1;
        }
    ids_built = 1;
}
#define FOR_ID(m, idv) for (GuestModule *m = (ids_built || (build_ids(), 1), by_id[(idv) % ID_N]); m; \
                            m = m->rel->slot >= 0 ? idchain_next[m->rel->slot] : 0)
static void rel_scan(void) {
    rel_dirty = 0;
    if (!have_rels) return;
    int seen_any = 0;
    for (GuestModule *m = modules; m; m = m->next) if (m->rel) m->rel->linked = -m->rel->linked;
    u32 n = rd32(0x800030C8u);
    for (int guard = 0; n && guard < 1024; guard++) {
        if (!ram_ptr(n)) break;
        u32 id = rd32(n), ns = rd32(n + 0x0C), si = rd32(n + 0x10);
        FOR_ID(m, id) {
            RelInfo *r = m->rel;
            if (!r || r->id != id || r->nsec != ns || !ram_ptr(si) || r->linked > 0) continue;
            unsigned s, ok = 1;
            for (s = 0; s < ns && ok; s++) ok = rd32(si + 8 * s + 4) == r->sec[s].size;
            if (!ok) continue;
            int moved = r->linked >= 0;
            for (s = 0; s < ns; s++) {
                u32 a = rd32(si + 8 * s) & ~1u;
                if (r->rb[s] != a) moved = 1;
                r->rb[s] = a;
            }
            if (moved) {
                lk_epoch++;
                u32 code = 0; for (s = 0; s < ns; s++) if (r->sec[s].exec && r->sec[s].size) { code = r->rb[s]; break; }
                fprintf(stderr, "[modules] REL %s (%s) id %u linked: code at %08x (compiled at %08x-%08x)\n", m->name, m->file,
                        id, code, m->code_lo, m->code_hi);
                char sb[400]; int o = 0;
                for (s = 0; s < ns && o < 360; s++)
                    if (r->sec[s].size) o += snprintf(sb + o, sizeof sb - o, " %u:%08x+%x", s, r->rb[s], r->sec[s].size);
                fprintf(stderr, "[modules]   sections:%s\n", sb);
            }
            r->linked = 1; seen_any = 1;
        }
        n = rd32(n + 4);
    }
    for (GuestModule *m = modules; m; m = m->next)
        if (m->rel && m->rel->linked < 0) {
            fprintf(stderr, "[modules] REL %s (%s) id %u unlinked\n", m->name, m->file, m->rel->id);
            m->rel->linked = 0; lk_epoch++;
        }
    (void)seen_any;
}







unsigned long long g_rel_os_addr;
static u32 rel_addr_os(u32 id, int sec, u32 add) {
    static int on = -1;
    if (on < 0) { const char *e = getenv("REL_OS_ADDR"); on = !(e && *e == '0'); }
    if (!on || sec < 0) return 0;
    u32 n = rd32(0x800030C8u);
    for (int guard = 0; n && guard < 1024; guard++) {
        if (!ram_ptr(n)) break;
        if (rd32(n) == id) {
            u32 ns = rd32(n + 0x0C), si = rd32(n + 0x10);
            if ((u32)sec >= ns || !ram_ptr(si)) return 0;
            u32 base = rd32(si + 8 * (u32)sec) & ~1u;
            if (!base) return 0;
            if (g_rel_os_addr++ == 0)
                fprintf(stderr, "[modules] REL id %u (not on the disc as a file - made by the game) linked by the game: section %d at "
                        "%08x - its code runs as run-time code\n", id, sec, base);
            return base + add;
        }
        n = rd32(n + 4);
    }
    return 0;
}








#include "rt_mkdirs.h"
unsigned long long g_rel_captured;
void rt_rel_capture(Ctx *c, u32 fn_addr) {
    (void)fn_addr;
    static int on = -1;
    if (on < 0) { const char *e = getenv("REL_CAPTURE"); on = !(e && *e == '0'); }
    u32 m = c->r[3];
    if (!on || !ram_ptr(m) || m + 0x4C >= 0x81800000u) return;
    u32 id = rd32(m), ns = rd32(m + 0x0C), so = rd32(m + 0x10), ver = rd32(m + 0x1C), io = rd32(m + 0x28), isz = rd32(m + 0x2C);
    u32 lim = 0x81800000u - m;
    if (!id || ver < 1 || ver > 3 || !ns || ns > 255 || so < 0x40 || so >= lim || 8 * ns > lim - so || io >= lim || isz > lim - io || (isz & 7)) return;
    FOR_ID(k, id) if (k->rel->id == id) return;
    u32 end = so + 8 * ns;
    if (end < 0x4C) end = 0x4C;
    for (u32 i = 0; i < ns; i++) {
        u32 off = rd32(m + so + 8 * i) & ~1u, size = rd32(m + so + 8 * i + 4);
        if (!off) continue;
        if (off >= lim || size > lim - off) return;
        if (off + size > end) end = off + size;
    }
    if (io + isz > end) end = io + isz;
    for (u32 k = 0; k < isz / 8; k++) {
        u32 p = rd32(m + io + 8 * k + 4);
        for (;;) {
            if (p >= lim || 8 > lim - p) return;
            u32 typ = rd8(m + p + 2);
            p += 8;
            if (typ == 203) break;
        }
        if (p > end) end = p;
    }
    char dir[32] = "captured_rels", path[64], tmp[72];
    snprintf(path, sizeof path, "%s/rel_%u.rel", dir, id); snprintf(tmp, sizeof tmp, "%s.tmp", path);
    u8 *img = host_ptr(m, end, 0);
    if (!img) return;
    FILE *f = fopen(path, "rb");
    if (f) {
        int same = 0;
        if (!fseek(f, 0, SEEK_END) && (u32)ftell(f) == end && !fseek(f, 0, SEEK_SET)) {
            u8 *old = malloc(end);
            same = old && fread(old, 1, end, f) == end && !memcmp(old, img, end);
            free(old);
        }
        fclose(f);
        if (same) return;
    }
    rt_mkdirs(dir);
    f = fopen(tmp, "wb");
    if (!f || fwrite(img, 1, end, f) != end) { if (f) fclose(f); remove(tmp); fprintf(stderr, "[modules] REL id %u (made by the game): could not be saved to %s\n", id, path); return; }
    fclose(f); remove(path);
    if (rename(tmp, path)) { remove(tmp); return; }
    g_rel_captured++;
    fprintf(stderr, "[modules] REL id %u (made by the game, %u sections, %u KB): saved to %s - the next Update translates it "
            "(until then its code runs as run-time code)\n", id, ns, end >> 10, path);
}

u32 rel_addr(u32 id, int sec, u32 add) {
    for (int pass = 0; pass < 2; pass++) {
        if (pass || rel_dirty) rel_scan();
        FOR_ID(m, id)
            if (m->rel && m->rel->id == id && m->rel->linked > 0 && (unsigned)sec < m->rel->nsec) return m->rel->rb[sec] + add;
    }
    { u32 a = rel_addr_os(id, sec, add); if (a) return a; }
    static int nrep;
    if (nrep++ < 10) fprintf(stderr, "[modules] REL id %u is not linked: relocation to its section %d + %08x unresolved\n", id, sec, add);
    return 0;
}

static int check_resident(GuestModule *m) {
    if (m->gen == code_gen) return m->resident;
    unsigned ok = 0;
    for (unsigned i = 0; i < m->nsamp; i++) ok += rd32(m->samp_addr[i]) == m->samp_val[i];
    int r = m->nsamp && (m->exact ? ok == m->nsamp : ok * 8 >= m->nsamp * 7);
    if (g_trace_modules < 0) g_trace_modules = getenv("TRACE_MODULES") != NULL;
    if (r != m->resident || m->gen == 0)
        if (r || m->gen) fprintf(stderr, "[modules] %s (%s) %s (%u/%u code samples match)\n", m->name, m->file,
                                 r ? "resident" : "no longer resident", ok, m->nsamp);
    m->resident = r; m->gen = code_gen;
    return r;
}

static GuestFn find_in(GuestModule *m, u32 addr) {
    unsigned lo = 0, hi = m->nfuncs;
    while (lo < hi) {
        unsigned mid = (lo + hi) / 2;
        if (m->funcs[mid].addr < addr) lo = mid + 1; else hi = mid;
    }
    return lo < m->nfuncs && m->funcs[lo].addr == addr ? m->funcs[lo].fn : 0;
}

static GuestFn find_in(GuestModule *m, u32 addr);

static GuestFn rel_find(GuestModule *m, u32 addr) {
    if (addr >= m->code_lo && addr < m->code_hi) return find_in(m, addr);
    RelInfo *r = m->rel;
    if (r->linked <= 0) return 0;
    for (unsigned s = 0; s < r->nsec; s++)
        if (r->sec[s].exec && addr - r->rb[s] < r->sec[s].size) return find_in(m, r->sec[s].canon + (addr - r->rb[s]));
    return 0;
}

static GuestFn lookup_slow(u32 addr);
GuestFn lookup_function(u32 addr) {
    if (rel_dirty) rel_scan();
    if (lk_on < 0) { const char *e = getenv("LOOKUP_CACHE"); lk_on = !e || atoi(e) != 0; }
    if (!lk_on) return lookup_slow(addr);
    unsigned h = (addr >> 2) & (LK_N - 1);
    if (lk[h].addr == addr && lk[h].epoch == lk_epoch) return lk[h].fn;
    GuestFn f = lookup_slow(addr);
    lk[h].addr = addr; lk[h].epoch = lk_epoch; lk[h].fn = f;
    return f;
}





static int anyone_has(u32 addr) {
    for (GuestModule *m = modules; m; m = m->next) {
        if (m->rel) { if (rel_find(m, addr)) return 1; continue; }
        if (addr >= m->code_lo && addr < m->code_hi && find_in(m, addr)) return 1;
    }
    return 0;
}
static GuestFn lookup_slow(u32 addr) {
    if (rel_dirty) rel_scan();
    if (!anyone_has(addr)) {
        if (!have_rels) return 0;
        rel_scan();
        if (!anyone_has(addr)) return 0;
    }
    for (GuestModule *m = modules; m; m = m->next)
        if (m->rel) { GuestFn f = rel_find(m, addr); if (f) return f; }
    for (GuestModule *m = modules; m; m = m->next)
        if (!m->rel && addr >= m->code_lo && addr < m->code_hi && check_resident(m)) {
            GuestFn f = find_in(m, addr);
            if (f) return f;
        }


    code_gen++;
    rel_scan();
    for (GuestModule *m = modules; m; m = m->next)
        if (m->rel) { GuestFn f = rel_find(m, addr); if (f) return f; }
    for (GuestModule *m = modules; m; m = m->next)
        if (!m->rel && addr >= m->code_lo && addr < m->code_hi && check_resident(m)) {
            GuestFn f = find_in(m, addr);
            if (f) return f;
        }
    for (GuestModule *m = modules; m; m = m->next) {
        if (m->rel || m->exact) continue;
        GuestFn f = find_in(m, addr);
        if (f) return f;
    }
    return 0;
}



const char *rt_code_module(u32 addr) {
    if (rel_dirty) rel_scan();
    for (GuestModule *m = modules; m; m = m->next) {
        if (m->rel) {
            RelInfo *r = m->rel;
            if (r->linked > 0)
                for (unsigned s = 0; s < r->nsec; s++) if (r->sec[s].exec && addr - r->rb[s] < r->sec[s].size) return "";
            continue;
        }
        if (!m->exact && addr >= m->code_lo && addr < m->code_hi && check_resident(m)) return m->name;
    }
    return NULL;
}



static u32 start_in(GuestModule *m, u32 addr) {
    if (addr < m->code_lo || addr >= m->code_hi || !m->nfuncs) return 0;
    unsigned lo = 0, hi = m->nfuncs;
    while (lo < hi) { unsigned mid = (lo + hi) / 2; if (m->funcs[mid].addr <= addr) lo = mid + 1; else hi = mid; }
    return lo ? m->funcs[lo - 1].addr : 0;
}






#define GFS_N 8192
static struct { u32 addr, epoch, gen, st, canon; } gfs[GFS_N];
static int gfs_on = -1;
static u32 guest_func_start_walk(u32 addr, u32 *canon);
u32 guest_func_start(u32 addr, u32 *canon) {
    if (rel_dirty) rel_scan();
    if (gfs_on < 0) { const char *e = getenv("FUNCSTART_CACHE"); gfs_on = !e || atoi(e) != 0; }
    if (!gfs_on) return guest_func_start_walk(addr, canon);
    unsigned h = (addr >> 2) & (GFS_N - 1);
    if (gfs[h].addr == addr && gfs[h].epoch == lk_epoch && gfs[h].gen == code_gen) {
        if (gfs[h].st && canon) *canon = gfs[h].canon;
        return gfs[h].st;
    }
    u32 c = 0, st = guest_func_start_walk(addr, &c);
    gfs[h].addr = addr; gfs[h].epoch = lk_epoch; gfs[h].gen = code_gen; gfs[h].st = st; gfs[h].canon = c;
    if (st && canon) *canon = c;
    return st;
}
static u32 guest_func_start_walk(u32 addr, u32 *canon) {
    for (GuestModule *m = modules; m; m = m->next) {
        u32 a = addr;
        if (m->rel && !(addr >= m->code_lo && addr < m->code_hi)) {
            RelInfo *r = m->rel; a = 0;
            for (unsigned s = 0; r->linked > 0 && s < r->nsec && !a; s++)
                if (r->sec[s].exec && addr - r->rb[s] < r->sec[s].size) a = r->sec[s].canon + (addr - r->rb[s]);
            if (!a) continue;
        } else if (!m->rel && !check_resident(m)) continue;
        u32 st = start_in(m, a);
        if (st) { if (canon) *canon = a; return st; }
    }
    return 0;
}


u32 guest_code_addr(u32 canon) {
    for (GuestModule *m = modules; m; m = m->next) {
        if (!m->rel || canon < m->code_lo || canon >= m->code_hi) continue;
        RelInfo *r = m->rel;
        for (unsigned s = 0; r->linked > 0 && s < r->nsec; s++)
            if (r->sec[s].exec && canon - r->sec[s].canon < r->sec[s].size) return r->rb[s] + (canon - r->sec[s].canon);
        return 0;
    }
    return canon;
}

void modules_list(void) {
    for (GuestModule *m = modules; m; m = m->next)
        fprintf(stderr, "[modules] %-8s %-22s %6u functions  code %08x-%08x%s\n", m->name, m->file, m->nfuncs,
                m->code_lo, m->code_hi, m->rel ? " (REL, canonical)" : "");
}





char g_last_exe_file[96];
void exe_explain_miss(u32 addr) {
    int any = 0, inrange = 0;
    for (GuestModule *m = modules; m; m = m->next) {
        if (m->rel) continue;
        if (addr >= m->code_lo && addr < m->code_hi) inrange = 1;
        if (check_resident(m)) any = 1;
    }
    if (!any)
        fprintf(stderr, "[modules] executable missing from this build: none of its %s programs is in memory now (the game "
                "replaced its code%s%s) - that program must be recompiled as a module (02 #239)\n", inrange ? "" : "known",
                g_last_exe_file[0] ? "; the last program file it read: " : "", g_last_exe_file);
}



void rel_explain_miss(u32 addr) {
    exe_explain_miss(addr);
    u32 n = rd32(0x800030C8u);
    for (int guard = 0; n && guard < 1024 && ram_ptr(n); guard++) {
        u32 id = rd32(n), ns = rd32(n + 0x0C), si = rd32(n + 0x10);
        for (u32 k = 0; ram_ptr(si) && k < ns && k < 64; k++) {
            u32 off = rd32(si + 8 * k) & ~1u, size = rd32(si + 8 * k + 4);
            if (off && addr >= off && addr < off + size) {
                int have = 0;
                for (GuestModule *m = modules; m; m = m->next) if (m->rel && m->rel->id == id) have = 1;
                fprintf(stderr, "[modules] that address is in REL module id %u (header %08x, section %u at %08x+%x), %s\n",
                        id, n, k, off, size, have ? "which Sentinel compiled - a function inside it was not found (missed entry point)"
                        : "which Sentinel never recompiled (not among the game's .rel files / archives it found at Build)");
                return;
            }
        }
        n = rd32(n + 4);
    }
}




void modules_state_reset(void) {
    for (GuestModule *m = modules; m; m = m->next) if (m->rel) m->rel->linked = 0;
    rt_code_changed();
}
