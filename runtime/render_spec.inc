









































#include <stdarg.h>
#include <stdatomic.h>
static double perf_now(void);

typedef struct {
    u8 nst, dual, at_on, ac0, ac1, alogic, fog, fog_ortho, fog_range, zt_op, zt_type, zfrz, ind, nind, ntexgen, ind_lin;
    u8 iref[4][4];
    struct { u16 csel, asel, tc, swap; u8 cop, aop, bump, pad; u32 icmd; } st[16];
} SKey;
#define SPEC_VERSION 1

typedef struct SProg { SKey key; u64 hash; GProg gp; _Atomic int state; int queued_urgent, from_cache; double ms;
                       u8 *bin; u32 binfmt, binlen; _Atomic int main_warm;
                       GLuint pend; int pend_bin, seen_now, waited; double t0;
                       u32 combo[16]; _Atomic int ncombo; u16 combo_w; u8 combo_q; } SProg;
enum { SP_QUEUED = 0, SP_READY = 1, SP_FAILED = 2 };
#define SPEC_CAP 4096
static SProg *spec_tab[SPEC_CAP * 2];
static int spec_n;
static int spec_on = -1, spec_sync, spec_threaded;
static int spec_par, spec_inplace, spec_quiet = -1, spec_fresh;
static unsigned long long g_spec_par_started, g_spec_quiet_waits, g_spec_quiet_frames, g_spec_hot_first;
static unsigned long long g_spec_par_blocked; static double g_spec_par_worst_ms; static int spec_switched;
static void spec_par_note(double ms);
#define SPEC_QUEUED_MODE (spec_threaded || spec_par || spec_inplace)
static pthread_mutex_t spec_mx = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t spec_cv = PTHREAD_COND_INITIALIZER;
static SProg *spec_q[SPEC_CAP], *spec_pq[SPEC_CAP]; static int spec_qn, spec_qh, spec_pqn, spec_pqh;
unsigned long long g_spec_hits, g_spec_misses, g_spec_compiled, g_spec_failed, g_spec_cached, g_spec_binary, g_spec_warm;
double g_spec_ms;



static _Atomic unsigned long long g_spec_built_now, g_spec_built_us;


static SProg *spec_rq[SPEC_CAP]; static int spec_rqn, spec_rqh;
unsigned long long g_spec_mainwarm; static double g_spec_mainwarm_ms;
static int spec_queue_len(void) { pthread_mutex_lock(&spec_mx); int n = spec_qn + spec_pqn; pthread_mutex_unlock(&spec_mx); return n; }
static GLuint spec_vs;
static pthread_t spec_thread;
static _Atomic int spec_prewarmed, spec_stopping;
static void spec_load_cache(void);
static void spec_load_combos(const char *path);

static u64 spec_hash(const SKey *k) {
    const u8 *p = (const u8 *)k; u64 h = 1469598103934665603ull;
    for (size_t i = 0; i < sizeof *k; i++) { h ^= p[i]; h *= 1099511628211ull; }
    return h ? h : 1;
}
static int spec_cmp(int c, int a, int r) {
    switch (c) { case 0: return 0; case 1: return a < r; case 2: return a == r; case 3: return a <= r;
                 case 4: return a > r; case 5: return a != r; case 6: return a >= r; default: return 1; }
}
static void spec_key(const GState *g, SKey *k) {
    memset(k, 0, sizeof *k);
    k->nst = (u8)g->nst; k->dual = g->dal >= 0;
    for (int st = 0; st < g->nst && st < 16; st++) {
        k->st[st].csel = (u16)g->s0[st * 4]; k->st[st].asel = (u16)g->s0[st * 4 + 1];
        k->st[st].tc = (u16)g->s0[st * 4 + 2]; k->st[st].swap = (u16)g->s0[st * 4 + 3];
        k->st[st].cop = (u8)g->s1[st * 4]; k->st[st].aop = (u8)g->s1[st * 4 + 1];
        k->st[st].icmd = (u32)g->s1[st * 4 + 2]; k->st[st].bump = (u8)g->s1[st * 4 + 3];
    }

    int c0 = g->at[2] & 7, c1 = (g->at[2] >> 3) & 7, lg = g->at[3], all = 1;
    for (int a = 0; a < 256 && all; a++) {
        int t0 = spec_cmp(c0, a, g->at[0]), t1 = spec_cmp(c1, a, g->at[1]);
        int pass = lg == 0 ? (t0 && t1) : lg == 1 ? (t0 || t1) : lg == 2 ? (t0 != t1) : (t0 == t1);
        if (!pass) all = 0;
    }
    if (!all) { k->at_on = 1; k->ac0 = (u8)c0; k->ac1 = (u8)c1; k->alogic = (u8)lg; }
    k->fog = (u8)g->f0[0];
    if (k->fog) { k->fog_ortho = (u8)g->f0[1]; k->fog_range = g->fr[0] != 0; }
    k->zt_op = (u8)g->zt[0]; if (k->zt_op) k->zt_type = (u8)g->zt[1];
    k->zfrz = g->zf[3] != 0;
    if (g->ind[0]) {
        k->ind = 1; k->nind = (u8)g->ind[1]; k->ntexgen = (u8)g->ind[2]; k->ind_lin = (u8)g->ind[3];
        for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) k->iref[i][j] = (u8)g->iref[i * 4 + j];
    }
}


typedef struct { char *p; size_t n, cap; } SBuf;
static void sb_add(SBuf *b, const char *fmt, ...) {
    va_list ap;
    for (;;) {
        va_start(ap, fmt);
        int m = vsnprintf(b->p + b->n, b->cap - b->n, fmt, ap);
        va_end(ap);
        if (m >= 0 && b->n + (size_t)m < b->cap) { b->n += (size_t)m; return; }
        b->cap = b->cap * 2 + (m > 0 ? (size_t)m : 0) + 4096; b->p = realloc(b->p, b->cap);
    }
}
static const char *spec_csel(int s) {
    static const char *t[16] = {"R0.rgb", "ivec3(R0.a)", "R1.rgb", "ivec3(R1.a)", "R2.rgb", "ivec3(R2.a)", "R3.rgb", "ivec3(R3.a)",
                                "tex.rgb", "ivec3(tex.a)", "ras.rgb", "ivec3(ras.a)", "ivec3(255)", "ivec3(128)", "K.rgb", "ivec3(0)"};
    return t[s & 15];
}
static const char *spec_asel(int s) {
    static const char *t[8] = {"R0.a", "R1.a", "R2.a", "R3.a", "tex.a", "ras.a", "K.a", "0"};
    return t[s & 7];
}
static void spec_swz(char *o, int sw) { const char *c = "rgba"; for (int i = 0; i < 4; i++) o[i] = c[(sw >> (2 * i)) & 3]; o[4] = 0; }


static char *spec_source_raw(const SKey *k);
static char *spec_source(const SKey *k) {
    char *src = spec_source_raw(k);
    static char mark[48] = ""; static int init;
    if (!init) { init = 1; if (getenv("SPEC_FRESH") && atoi(getenv("SPEC_FRESH")))
                     snprintf(mark, sizeof mark, "\n// fresh %ld %d\n", (long)time(0), (int)(perf_now() * 1e6) & 0xFFFFFF); }
    if (!mark[0]) return src;
    size_t a = strlen(src), b = strlen(mark); char *o = malloc(a + b + 1);
    memcpy(o, src, a); memcpy(o + a, mark, b + 1); free(src); return o;
}
static char *spec_source_raw(const SKey *k) {
    const char *base = gpu_fs_base[k->dual];
    const char *m = strstr(base, "void main() {");
    SBuf b = {0};
    b.cap = 32768; b.p = malloc(b.cap); b.p[0] = 0;
    sb_add(&b, "%.*s", (int)(m - base), base);
    sb_add(&b, "void main() {\n  ivec4 lastt = ivec4(255);\n");
    sb_add(&b, "  ivec4 R0 = u_creg[0], R1 = u_creg[1], R2 = u_creg[2], R3 = u_creg[3];\n");
    int need[8] = {0};
    for (int st = 0; st < k->nst; st++) if ((k->st[st].tc >> 6) & 1) need[(k->st[st].tc >> 3) & 7] = 1;
    if (k->ind) for (int i = 0; i < 8; i++) need[i] = 1;
    sb_add(&b, "  vec2 tcs[8];\n");
    for (int i = 0; i < 8; i++)
        if (need[i]) sb_add(&b, "  tcs[%d] = v_tc[%d].z != 1.0 && v_tc[%d].z != 0.0 ? v_tc[%d].xy / v_tc[%d].z : v_tc[%d].xy;\n", i, i, i, i, i, i);
    sb_add(&b, "  ivec2 tevc = ivec2(0); int abump = 0;\n");
    if (k->ind) {
        sb_add(&b, "  const int IND_N = %d, IND_TG = %d, IND_LIN = %d;\n", k->nind, k->ntexgen, k->ind_lin);
        sb_add(&b, "  ivec2 fp[8]; ivec3 itx[4];\n");
        sb_add(&b, "  for (int i = 0; i < 8; i++) fp[i] = ivec2(tcs[i] * vec2(isz(i)) * 128.0);\n");
        for (int i = 0; i < 4; i++) {
            if (i >= k->nind) { sb_add(&b, "  itx[%d] = ivec3(0);\n", i); continue; }
            int rx = k->iref[i][0] & 7, ry = k->iref[i][1], rz = (s8)k->iref[i][2], rw = (s8)k->iref[i][3];
            if (ry < k->ntexgen) sb_add(&b, "  { ivec2 c = ivec2(fp[%d].x >> %d, fp[%d].y >> %d);\n", ry & 7, rz, ry & 7, rw);
            else sb_add(&b, "  { ivec2 c = ivec2(0);\n");
            sb_add(&b, "    vec2 cu = %s;\n", ((k->ind_lin >> rx) & 1) ? "vec2(c) / 128.0" : "vec2(c >> 7) + 0.5 - EDGE_NUDGE");
            sb_add(&b, "    ivec4 t = ivec4(texture(u_tex[%d], cu / tsz(%d)) * 255.0 + 0.5);\n", rx, rx);
            sb_add(&b, "    itx[%d] = ivec3(t.a, t.b, t.g); }\n", i);
        }
    }
    for (int st = 0; st < k->nst; st++) {
        int tc = k->st[st].tc, map = tc & 7, coord = (tc >> 3) & 7, ten = (tc >> 6) & 1, ren = (tc >> 7) & 1, ch = (tc >> 8) & 1;
        int csel = k->st[st].csel, asel = k->st[st].asel, sw = k->st[st].swap, bump = k->st[st].bump;
        u32 ic = k->ind ? k->st[st].icmd : 0;
        int uses_k = 0;
        for (int a = 0; a < 4; a++) if (((csel >> (4 * a)) & 15) == 14 || ((asel >> (3 * a)) & 7) == 6) uses_k = 1;
        sb_add(&b, "  { /* stage %d */\n", st);
        if (uses_k) sb_add(&b, "    ivec4 K = u_kon[%d];\n", st);
        sb_add(&b, "    ivec4 tex = ivec4(255), ras = ivec4(0);\n");
        if (ten || k->ind) sb_add(&b, "    vec2 tcoord = tcs[%d] * u_tscl[%d];\n", coord, st);
        if (k->ind) {
            sb_add(&b, "    const int ic = %d, map = %d, coord = %d;\n", (int)ic, map, coord);
            sb_add(&b, "    int cc = coord < IND_TG ? coord : 0;\n"
                       "    int bt = ic & 3, fmt = (ic >> 2) & 3, bs = (ic >> 7) & 3, mid = (ic >> 9) & 15;\n"
                       "    ivec2 tr = ivec2(0);\n"
                       "    if (bt < IND_N) {\n"
                       "      ivec3 raw = itx[bt];\n"
                       "      if (bs != 0) abump = raw[bs - 1] & (fmt == 1 ? 0xE0 : (fmt == 2 ? 0xF0 : 0xF8));\n"
                       "      ivec3 crd = raw & (fmt == 0 ? 255 : (fmt == 1 ? 31 : (fmt == 2 ? 15 : 7)));\n"
                       "      int ba = fmt == 0 ? -128 : 1, bias = (ic >> 4) & 7;\n"
                       "      if ((bias & 1) != 0) crd.x += ba; if ((bias & 2) != 0) crd.y += ba; if ((bias & 4) != 0) crd.z += ba;\n"
                       "      if (mid >= 1 && mid <= 3) {\n"
                       "        ivec4 r0 = u_imtx[2 * (mid - 1)], r1 = u_imtx[2 * (mid - 1) + 1];\n"
                       "        tr = ishift(ivec2(r0.x * crd.x + r0.y * crd.y + r0.z * crd.z, r1.x * crd.x + r1.y * crd.y + r1.z * crd.z) >> 3, r0.w);\n"
                       "      } else if (mid >= 5 && mid <= 7) tr = ishift((fp[cc] * crd.xx) >> 8, u_imtx[2 * (mid - 5)].w);\n"
                       "      else if (mid >= 9 && mid <= 11) tr = ishift((fp[cc] * crd.yy) >> 8, u_imtx[2 * (mid - 9)].w);\n"
                       "    } else if (bs != 0) abump = 0;\n"
                       "    int sw = (ic >> 13) & 7, tw = (ic >> 16) & 7;\n"
                       "    ivec2 wc = ivec2(sw == 0 ? fp[cc].x : (sw >= 6 ? 0 : (fp[cc].x & (((256 >> (sw - 1)) << 7) - 1))),\n"
                       "                     tw == 0 ? fp[cc].y : (tw >= 6 ? 0 : (fp[cc].y & (((256 >> (tw - 1)) << 7) - 1))));\n"
                       "    tevc = (((ic >> 20) & 1) != 0 ? tevc : ivec2(0)) + wc + tr;\n"
                       "    tevc = (tevc << 8) >> 8;\n");
            if (ic) sb_add(&b, "    tcoord = (((IND_LIN >> map) & 1) != 0 ? vec2(tevc) / 128.0 : vec2(tevc >> 7) + 0.5 - EDGE_NUDGE) / tsz(map);\n");
        }
        char swz[5];
        if (ten) {
            spec_swz(swz, sw >> 8);
            sb_add(&b, "    tex = ivec4(texture(u_tex[%d], tcoord) * 255.0 + 0.5).%s;\n    lastt = tex;\n", map, swz);
        }
        if (ren) { spec_swz(swz, sw & 255); sb_add(&b, "    ras = ivec4(v_col%d).%s;\n", ch, swz); }
        else if (bump == 5 || bump == 6) {
            spec_swz(swz, sw & 255);
            sb_add(&b, "    ras = ivec4(0, 0, 0, %s).%s;\n", bump == 6 ? "abump | (abump >> 5)" : "abump", swz);
        }
        for (int a = 0; a < 4; a++) sb_add(&b, "    ivec3 c%d = %s;\n", a, spec_csel((csel >> (4 * a)) & 15));
        for (int a = 0; a < 4; a++) sb_add(&b, "    int a%d = %s;\n", a, spec_asel((asel >> (3 * a)) & 7));
        int cop = k->st[st].cop, aop = k->st[st].aop;
        sb_add(&b, "    ivec3 res = ivec3(combine(c0.r, c1.r, c2.r, c3.r, %d, c0, c1), combine(c0.g, c1.g, c2.g, c3.g, %d, c0, c1),\n"
                   "                      combine(c0.b, c1.b, c2.b, c3.b, %d, c0, c1));\n", cop, cop, cop);
        sb_add(&b, "    int ares = combine(a0, a1, a2, a3, %d, c0, c1);\n", aop);
        sb_add(&b, "    R%d.rgb = res; R%d.a = ares;\n  }\n", (cop >> 6) & 3, (aop >> 6) & 3);
    }
    sb_add(&b, "  ivec4 o = clamp(R0, ivec4(0), ivec4(255));\n");
    if (k->at_on) {
        static const char *lg[4] = {"t0 && t1", "t0 || t1", "t0 != t1", "t0 == t1"};
        sb_add(&b, "  bool t0 = cmp(%d, o.a, u_atest.x), t1 = cmp(%d, o.a, u_atest.y);\n  if (!(%s)) discard;\n", k->ac0, k->ac1, lg[k->alogic & 3]);
    }
    int need_z = k->fog || k->zt_op || k->zfrz;
    if (need_z) sb_add(&b, "  float zpx = gl_FragCoord.z;\n");
    if (k->zfrz) sb_add(&b, "  zpx = clamp(u_zfrz.z + u_zfrz.x * gl_FragCoord.x + u_zfrz.y * gl_FragCoord.y, 0.0, 1.0);   /* z-freeze */\n");
    if (k->zt_op) {


        sb_add(&b, "  int zt = %s;\n", k->zt_type == 0 ? "lastt.a" : k->zt_type == 1 ? "(lastt.a * 256 + lastt.r)" : "(lastt.r * 65536 + lastt.g * 256 + lastt.b)");
        sb_add(&b, "  float zi = float(zt + u_ztex.z) + %s;\n", k->zt_op == 1 ? "zpx * 16777215.0" : "0.0");
        sb_add(&b, "  gl_FragDepth = clamp(zi, 0.0, 16777215.0) / 16777215.0;\n");
    } else if (k->zfrz) sb_add(&b, "  gl_FragDepth = zpx;\n");

    if (k->fog) {
        sb_add(&b, "  { int zs = int(zpx * 16777215.0);\n    float ze;\n");
        if (k->fog_ortho == 0) sb_add(&b, "    { int den = u_fog0.z - (zs >> u_fog0.w); ze = den != 0 ? u_fog1.x * 16777215.0 / float(den) : 0.0; }\n");
        else sb_add(&b, "    ze = u_fog1.x * (float(zs) / 16777215.0);\n");
        if (k->fog_range)
            sb_add(&b, "    { float d = abs(gl_FragCoord.x / u_fogr.z - u_fogr.y) / 32.0;\n"
                       "      if (d >= 10.0) ze *= u_fogk[10];\n"
                       "      else { int lo = int(d); ze *= mix(u_fogk[lo], u_fogk[lo + 1], d - float(lo)); } }\n");
        sb_add(&b, "    ze = clamp(ze - u_fog1.y, 0.0, 1.0);\n");
        switch (k->fog) {
        case 4: sb_add(&b, "    ze = 1.0 - exp2(-8.0 * ze);\n"); break;
        case 5: sb_add(&b, "    ze = 1.0 - exp2(-8.0 * ze * ze);\n"); break;
        case 6: sb_add(&b, "    ze = exp2(-8.0 * (1.0 - ze));\n"); break;
        case 7: sb_add(&b, "    ze = 1.0 - ze; ze = exp2(-8.0 * ze * ze);\n"); break;
        }
        sb_add(&b, "    int f = min(int(ze * 256.0), 256);\n    o.rgb = (o.rgb * (256 - f) + u_fogc.rgb * f) >> 8; }\n");
    }
    sb_add(&b, "  o_col = vec4(o) / 255.0;\n");
    if (k->dual) sb_add(&b, "  o_src1 = vec4(o_col.a);\n  o_col.a = float(u_dalpha) / 255.0;\n");
    sb_add(&b, "}\n");
    return b.p;
}


static FILE *spec_cf;
static u64 spec_driver;
static int spec_bin = -1;
static GLuint spec_compile_one(GLenum type, const char *src, char *err, size_t errn) {
    GLuint s = glCreateShader(type);
    glShaderSource(s, 1, &src, 0); glCompileShader(s);
    GLint ok = 0; glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) { glGetShaderInfoLog(s, (GLsizei)errn, 0, err); glDeleteShader(s); return 0; }
    return s;
}




static u64 spec_src_hash(const SKey *k) {
    char *src = spec_source(k); u64 h = 1469598103934665603ull;
    for (const char *c = src; *c; c++) { h ^= (u8)*c; h *= 1099511628211ull; }
    { const char *salt = getenv("SPEC_SRC_SALT"); if (salt) for (const char *c = salt; *c; c++) { h ^= (u8)*c; h *= 1099511628211ull; } }
    free(src); return h;
}
static void spec_cache_put(SProg *e) {
    if (!spec_cf) return;
    u32 fmt = 0, len = 0; void *bin = 0;
    if (spec_bin > 0 && e->state == SP_READY) {
        GLint L = 0; glGetProgramiv(e->gp.prog, GL_PROGRAM_BINARY_LENGTH, &L);
        if (L > 0 && L < (64 << 20)) { bin = malloc((size_t)L); GLsizei got = 0; GLenum f = 0;
            glGetProgramBinary(e->gp.prog, L, &got, &f, bin); if (got > 0) { fmt = f; len = (u32)got; } }
    }
    u64 sh = spec_src_hash(&e->key);
    fwrite(&e->key, sizeof e->key, 1, spec_cf); fwrite(&fmt, 4, 1, spec_cf); fwrite(&len, 4, 1, spec_cf); fwrite(&sh, 8, 1, spec_cf);
    if (len) fwrite(bin, 1, len, spec_cf);
    fflush(spec_cf);
    free(bin);
}




















static FILE *spec_combof;
static pthread_mutex_t spec_cmx = PTHREAD_MUTEX_INITIALIZER;
static int spec_combowarm = -1;
unsigned long long g_spec_combo_warm, g_spec_combo_new, g_spec_combo_waits;
static u32 spec_combo_of(const GState *g) {
    return (u32)(g->blend != 0) | (u32)(g->bsub != 0) << 1 | (u32)(g->sf & 7) << 2 | (u32)(g->df & 7) << 5 |
           (u32)(g->zen != 0) << 8 | (u32)(g->zfunc & 7) << 9 | (u32)(g->zwrite != 0) << 12 | (u32)(g->cupd != 0) << 13 |
           (u32)(g->aupd != 0) << 14 | (u32)(g->dal >= 0) << 15 | (u32)(g->cull & 3) << 16;
}
static int spec_combo_add(SProg *e, u32 c) {
    int n = atomic_load(&e->ncombo);
    for (int i = 0; i < n; i++) if (e->combo[i] == c) return 0;
    if (n >= 16) return 0;
    e->combo[n] = c; atomic_store(&e->ncombo, n + 1);
    return 1;
}

static void spec_note_combo(SProg *e, u32 c) {
    static SProg *le; static u32 lc;
    if (!e || (e == le && c == lc)) return;
    le = e; lc = c;
    if (!spec_combo_add(e, c)) return;
    g_spec_combo_new++;
    pthread_mutex_lock(&spec_cmx);
    if (spec_combof) { fwrite(&e->hash, 8, 1, spec_combof); fwrite(&c, 4, 1, spec_combof); fflush(spec_combof); }
    pthread_mutex_unlock(&spec_cmx);
}

static void spec_apply_combo(u32 c) {
    int cull = c >> 16 & 3, zen = c >> 8 & 1, zf = c >> 9 & 7, zw = c >> 12 & 1, bl = c & 1, bs = c >> 1 & 1;
    int sf = c >> 2 & 7, df = c >> 5 & 7, dal = c >> 15 & 1;
    if (cull) { glEnable(GL_CULL_FACE); glCullFace(cull == 1 ? GL_BACK : cull == 2 ? GL_FRONT : GL_FRONT_AND_BACK); }
    else glDisable(GL_CULL_FACE);
    if (zen) { glEnable(GL_DEPTH_TEST); glDepthFunc(gpu_zfunc[zf]); } else glDisable(GL_DEPTH_TEST);
    glDepthMask(zen && zw ? GL_TRUE : GL_FALSE);
    if (bl) {
        glEnable(GL_BLEND);
        GLenum asrc = dal ? GL_ONE : (bs ? GL_ONE : gpu_blend_factor(sf, 0)), adst = dal ? GL_ZERO : (bs ? GL_ONE : gpu_blend_factor(df, 1));
        if (bs) { glBlendEquationSeparate(GL_FUNC_REVERSE_SUBTRACT, dal ? GL_FUNC_ADD : GL_FUNC_REVERSE_SUBTRACT); glBlendFuncSeparate(GL_ONE, GL_ONE, asrc, adst); }
        else { glBlendEquation(GL_FUNC_ADD); glBlendFuncSeparate(gpu_blend_factor(sf, 0), gpu_blend_factor(df, 1), asrc, adst); }
    } else glDisable(GL_BLEND);
    glColorMask(c >> 13 & 1, c >> 13 & 1, c >> 13 & 1, c >> 14 & 1);
}
static GLuint warm_fbo[2], warm_col[2], warm_dep[2], warm_vao[2], warm_vbo[2];
static void spec_warm_obj(int c) {
    if (warm_fbo[c]) { glBindFramebuffer(GL_FRAMEBUFFER, warm_fbo[c]); glBindVertexArray(warm_vao[c]); return; }
    glGenTextures(1, &warm_col[c]); glBindTexture(GL_TEXTURE_2D, warm_col[c]);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 4, 4, 0, GL_RGBA, GL_UNSIGNED_BYTE, 0);
    glGenTextures(1, &warm_dep[c]); glBindTexture(GL_TEXTURE_2D, warm_dep[c]);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_DEPTH_COMPONENT32F, 4, 4, 0, GL_DEPTH_COMPONENT, GL_FLOAT, 0);
    glBindTexture(GL_TEXTURE_2D, 0);
    glGenFramebuffers(1, &warm_fbo[c]); glBindFramebuffer(GL_FRAMEBUFFER, warm_fbo[c]);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, warm_col[c], 0);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_TEXTURE_2D, warm_dep[c], 0);
    glGenVertexArrays(1, &warm_vao[c]); glBindVertexArray(warm_vao[c]);
    glGenBuffers(1, &warm_vbo[c]); glBindBuffer(GL_ARRAY_BUFFER, warm_vbo[c]);
    static u32 zero[3 * GPU_VW];
    glBufferData(GL_ARRAY_BUFFER, sizeof zero, zero, GL_STREAM_DRAW);
    for (int i = 0; i < 8; i++) { glEnableVertexAttribArray(i); glVertexAttribPointer(i, 4, GL_FLOAT, GL_FALSE, GPU_VW * 4, (void *)(intptr_t)(i * 16)); }
    glEnableVertexAttribArray(8); glVertexAttribIPointer(8, 4, GL_UNSIGNED_INT, GPU_VW * 4, (void *)(intptr_t)128);
}
static void spec_warm_tri(SProg *e, int c) {
    __atomic_add_fetch(&spec_gl_touched, 1, __ATOMIC_RELAXED);
    spec_warm_obj(c);
    glViewport(0, 0, 4, 4); glDisable(GL_SCISSOR_TEST); glEnable(GL_DEPTH_TEST); glDepthFunc(GL_LEQUAL); glDepthMask(GL_TRUE);
    glColorMask(1, 1, 1, 1);
    glUseProgram(e->gp.prog);
    glDisable(GL_BLEND); glDrawArrays(GL_TRIANGLES, 0, 3);
    glEnable(GL_BLEND); glBlendEquation(GL_FUNC_ADD);
    if (e->key.dual) glBlendFuncSeparate(GL_SRC1_ALPHA, GL_ONE_MINUS_SRC1_ALPHA, GL_ONE, GL_ZERO);
    else glBlendFuncSeparate(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_ONE, GL_ZERO);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    if (spec_combowarm < 0) spec_combowarm = !(getenv("SPEC_COMBOWARM") && !atoi(getenv("SPEC_COMBOWARM")));
    int nc = spec_combowarm ? atomic_load(&e->ncombo) : 0;
    for (int i = 0; i < nc; i++) {
        spec_apply_combo(e->combo[i]); glDrawArrays(GL_TRIANGLES, 0, 3);
        __atomic_add_fetch(&g_spec_combo_warm, 1, __ATOMIC_RELAXED);
    }
    if (c == 1) e->combo_w = (u16)((1u << nc) - 1);


    if (nc) { glDisable(GL_CULL_FACE); glEnable(GL_DEPTH_TEST); glDepthFunc(GL_LEQUAL); glDepthMask(GL_TRUE); glColorMask(1, 1, 1, 1); }
    glDisable(GL_BLEND); glBindVertexArray(0); glBindFramebuffer(GL_FRAMEBUFFER, 0);
}
static void spec_warm_draw(SProg *e) {
    static int on = -1; if (on < 0) on = !(getenv("SPEC_WARMDRAW") && !atoi(getenv("SPEC_WARMDRAW")));
    if (!on || !spec_threaded) return;
    spec_warm_tri(e, 0);
    g_spec_warm++;
}








static int spec_main_warm_q(int quiet_frame);
static int spec_main_warm_q(int quiet_frame) {
    static int on = -1; static double budget, qbudget;
    if (on < 0) { on = !(getenv("SPEC_MAINWARM") && !atoi(getenv("SPEC_MAINWARM")));
                  budget = getenv("SPEC_MAINWARM_MS") ? atof(getenv("SPEC_MAINWARM_MS")) : 3.0;
                  qbudget = getenv("SPEC_QUIET_MS") ? atof(getenv("SPEC_QUIET_MS")) : 60.0; }
    if (!SPEC_QUEUED_MODE || spec_on <= 0) return 0;
    if (!on && !spec_quiet) return 0;
    double t0 = perf_now(), lim = quiet_frame ? qbudget : budget; int n = 0, kept = 0;
    SProg *later[64]; int nl = 0;
    for (;;) {
        pthread_mutex_lock(&spec_mx);
        SProg *e = 0;
        if (spec_rqn > kept) { e = spec_rq[spec_rqh]; spec_rqh = (spec_rqh + 1) % SPEC_CAP; spec_rqn--; }
        pthread_mutex_unlock(&spec_mx);
        if (!e) break;
        e->combo_q = 0;
        int cw = spec_combowarm > 0 && e->combo_w != (u16)((1u << atomic_load(&e->ncombo)) - 1);
        if (atomic_load(&e->main_warm) && !cw) continue;
        if (!on && !(spec_quiet && e->seen_now)) continue;
        if (spec_quiet && e->seen_now && !quiet_frame) {
            if (nl < 64) { later[nl++] = e; continue; }
            pthread_mutex_lock(&spec_mx); spec_rq[(spec_rqh + spec_rqn++) % SPEC_CAP] = e; pthread_mutex_unlock(&spec_mx);
            break;
        }
        atomic_store(&e->main_warm, 1);
        spec_warm_tri(e, 1); n++; g_spec_mainwarm++;
        if ((perf_now() - t0) * 1000 >= lim) break;
    }
    if (nl) { pthread_mutex_lock(&spec_mx);
              for (int i = 0; i < nl && spec_rqn < SPEC_CAP; i++) spec_rq[(spec_rqh + spec_rqn++) % SPEC_CAP] = later[i];
              pthread_mutex_unlock(&spec_mx); }
    (void)kept;
    if (n) { glUseProgram(0); g_spec_mainwarm_ms += (perf_now() - t0) * 1000; }
    return n;
}



static void spec_build(SProg *e) {
    double t0 = perf_now();
    GLuint p = glCreateProgram();
    GLint ok = 0;
    if (e->bin && e->binlen && spec_bin > 0) {
        glProgramBinary(p, e->binfmt, e->bin, (GLsizei)e->binlen);
        glGetProgramiv(p, GL_LINK_STATUS, &ok);
        if (ok) g_spec_binary++;
    }
    free(e->bin); e->bin = 0;
    int from_source = !ok;
    char err[4096] = "";
    if (!ok) {
        glDeleteProgram(p); p = glCreateProgram();
        if (spec_bin > 0 && glProgramParameteri) glProgramParameteri(p, GL_PROGRAM_BINARY_RETRIEVABLE_HINT, GL_TRUE);
        if (!spec_vs) spec_vs = spec_compile_one(GL_VERTEX_SHADER, gpu_vs, err, sizeof err);
        char *src = spec_source(&e->key);
        GLuint fs = spec_vs ? spec_compile_one(GL_FRAGMENT_SHADER, src, err, sizeof err) : 0;
        if (fs) {
            glAttachShader(p, spec_vs); glAttachShader(p, fs); glLinkProgram(p);
            glGetProgramiv(p, GL_LINK_STATUS, &ok);
            if (!ok) glGetProgramInfoLog(p, sizeof err, 0, err);
            glDetachShader(p, spec_vs); glDetachShader(p, fs); glDeleteShader(fs);
        }
        if (!ok) {
            static int nrep;
            if (nrep++ < 3) fprintf(stderr, "[gl] per-effect shader failed (the ubershader draws it instead): %.600s\n%s", err,
                                    getenv("SPEC_DUMP_FAILED") ? src : "");
            free(src); glDeleteProgram(p);
            g_spec_failed++; atomic_store_explicit(&e->state, SP_FAILED, memory_order_release);
            return;
        }
        free(src);
        g_spec_compiled++;
    }
    if (e->from_cache) g_spec_cached++;
    e->gp.prog = p;
    gprog_locate(&e->gp, e->key.dual);
    spec_warm_draw(e);
    glUseProgram(0);
    e->ms = (perf_now() - t0) * 1000; g_spec_ms += e->ms;
    atomic_fetch_add(&g_spec_built_now, 1); atomic_fetch_add(&g_spec_built_us, (unsigned long long)(e->ms * 1000));
    if (spec_threaded) glFinish();
    atomic_store_explicit(&e->state, SP_READY, memory_order_release);
    if (SPEC_QUEUED_MODE && !atomic_load(&e->main_warm)) {
        pthread_mutex_lock(&spec_mx);
        if (spec_rqn < SPEC_CAP) spec_rq[(spec_rqh + spec_rqn++) % SPEC_CAP] = e;
        pthread_mutex_unlock(&spec_mx);
    }
    if (from_source) spec_cache_put(e);
}



static void spec_par_start(SProg *e) {
    e->t0 = perf_now();
    {
        static int sl = -1; if (sl < 0) { const char *s = getenv("SPEC_TEST_START_MS"); sl = s ? atoi(s) : 0; }
        if (sl > 0) usleep((useconds_t)sl * 1000); }
    GLuint p = glCreateProgram();
    if (e->bin && e->binlen && spec_bin > 0) {
        glProgramBinary(p, e->binfmt, e->bin, (GLsizei)e->binlen); e->pend_bin = 1;
    } else {
        char err[1024] = "";
        if (spec_bin > 0 && glProgramParameteri) glProgramParameteri(p, GL_PROGRAM_BINARY_RETRIEVABLE_HINT, GL_TRUE);
        if (!spec_vs) spec_vs = spec_compile_one(GL_VERTEX_SHADER, gpu_vs, err, sizeof err);
        char *src = spec_source(&e->key);
        GLuint fs = glCreateShader(GL_FRAGMENT_SHADER);
        glShaderSource(fs, 1, (const char *const *)&src, 0); glCompileShader(fs);
        if (spec_vs) glAttachShader(p, spec_vs);
        glAttachShader(p, fs); glLinkProgram(p);
        if (spec_vs) glDetachShader(p, spec_vs);
        glDetachShader(p, fs); glDeleteShader(fs);
        free(src); e->pend_bin = 0;
    }
    free(e->bin); e->bin = 0;
    e->pend = p; g_spec_par_started++;
}
static int spec_par_done(SProg *e) {
    GLint c = 0; glGetProgramiv(e->pend, GL_COMPLETION_STATUS_KHR, &c);
    if (!c) return 0;
    GLint ok = 0; glGetProgramiv(e->pend, GL_LINK_STATUS, &ok);
    GLuint p = e->pend; e->pend = 0;
    if (!ok) {
        glDeleteProgram(p);
        if (e->pend_bin && !spec_par) {
            e->pend_bin = 0; pthread_mutex_lock(&spec_mx); spec_q[(spec_qh + spec_qn++) % SPEC_CAP] = e; pthread_cond_signal(&spec_cv);
            pthread_mutex_unlock(&spec_mx); return 1; }
        if (e->pend_bin) { double s0 = perf_now(); spec_par_start(e); spec_par_note((perf_now() - s0) * 1000); return 0; }
        static int nrep; if (nrep++ < 3) fprintf(stderr, "[gl] per-effect shader failed (the ubershader draws it instead)\n");
        g_spec_failed++; atomic_store_explicit(&e->state, SP_FAILED, memory_order_release); return 1;
    }
    if (e->pend_bin) g_spec_binary++; else g_spec_compiled++;
    if (e->from_cache) g_spec_cached++;
    e->gp.prog = p; gprog_locate(&e->gp, e->key.dual); glUseProgram(0);
    e->ms = (perf_now() - e->t0) * 1000; g_spec_ms += e->ms;
    atomic_fetch_add(&g_spec_built_now, 1); atomic_fetch_add(&g_spec_built_us, (unsigned long long)(e->ms * 1000));
    atomic_store_explicit(&e->state, SP_READY, memory_order_release);
    pthread_mutex_lock(&spec_mx);
    if (spec_rqn < SPEC_CAP) spec_rq[(spec_rqh + spec_rqn++) % SPEC_CAP] = e;
    pthread_mutex_unlock(&spec_mx);
    if (!e->pend_bin) spec_cache_put(e);
    return 1;
}
static SProg *spec_next_queued(void) {
    while (spec_qn || spec_pqn) {
        SProg *e;
        if (spec_qn) { e = spec_q[spec_qh]; spec_qh = (spec_qh + 1) % SPEC_CAP; spec_qn--; }
        else { e = spec_pq[spec_pqh]; spec_pqh = (spec_pqh + 1) % SPEC_CAP; spec_pqn--; }
        if (atomic_load(&e->state) == SP_QUEUED && !e->pend) return e;
    }
    return 0;
}






static void *spec_main(void *arg);
static void spec_stop(void);
static int spec_block_ms(void) { static int m = -1; if (m < 0) { const char *e = getenv("SPEC_BLOCK_MS"); m = e ? atoi(e) : 50; if (m < 0) m = 0; } return m; }
static void spec_go_thread(void) {
    if (spec_threaded || !g_gl_shared_bind) return;
    spec_par = 0; spec_switched = 1; spec_threaded = 1;
    if (pthread_create(&spec_thread, 0, spec_main, 0)) { spec_threaded = 0; spec_par = 1; spec_switched = 0; return; }
    atexit(spec_stop);
    fprintf(stderr, "[gl] the driver's parallel compile held up the picture (%llu program start(s) over %d ms, longest %.0f ms): "
            "the shaders now compile on their own thread (02 #820)\n", g_spec_par_blocked, spec_block_ms(), g_spec_par_worst_ms);
}
static void spec_par_note(double ms) {
    if (ms > g_spec_par_worst_ms) g_spec_par_worst_ms = ms;
    if (!spec_block_ms() || ms <= spec_block_ms()) return;
    if (++g_spec_par_blocked >= 2 && spec_par) spec_go_thread();
}
static SProg *spec_fl[64]; static int spec_nfl;


static int spec_pump(unsigned long long prims_this_frame) {
    if (spec_on <= 0) return 0;
    static int qprims = -1; if (qprims < 0) qprims = getenv("SPEC_QUIET_PRIMS") ? atoi(getenv("SPEC_QUIET_PRIMS")) : 80;
    int quiet = prims_this_frame < (unsigned long long)qprims;
    if (quiet) g_spec_quiet_frames++;
    int drew = 0;
    if (spec_par || spec_nfl) {
        SProg **fl = spec_fl; int nfl = spec_nfl;
        static int maxf = -1; if (maxf < 0) { maxf = getenv("SPEC_INFLIGHT") ? atoi(getenv("SPEC_INFLIGHT")) : 8; if (maxf < 1) maxf = 1; if (maxf > 64) maxf = 64; }
        static int budget = -1; if (budget < 0) { const char *b = getenv("SPEC_START_BUDGET_MS"); budget = b ? atoi(b) : 8; if (budget < 1) budget = 1; }
        for (int i = 0; i < nfl; ) { if (spec_par_done(fl[i])) fl[i] = fl[--nfl]; else i++; }
        double spent = 0;
        pthread_mutex_lock(&spec_mx);
        while (spec_par && nfl < maxf && spent < budget) { SProg *e = spec_next_queued(); if (!e) break; pthread_mutex_unlock(&spec_mx);
                             double s0 = perf_now(); spec_par_start(e); double ms = (perf_now() - s0) * 1000; spent += ms;
                             fl[nfl++] = e; spec_par_note(ms); pthread_mutex_lock(&spec_mx); }
        if (spec_par && !nfl && !spec_qn && !spec_pqn) atomic_store(&spec_prewarmed, 1);
        pthread_mutex_unlock(&spec_mx);
        spec_nfl = nfl;
        drew = 1;
    } else if (spec_inplace) {
        pthread_mutex_lock(&spec_mx); SProg *e = spec_next_queued();
        if (!e && !spec_qn && !spec_pqn) atomic_store(&spec_prewarmed, 1);
        pthread_mutex_unlock(&spec_mx);
        if (e) { spec_build(e); drew = 1; }
    }
    return spec_main_warm_q(quiet) | drew;
}

static SProg *spec_insert(const SKey *k, u64 h, int urgent, int *isnew) {
    u32 i = (u32)h & (SPEC_CAP * 2 - 1);
    while (spec_tab[i]) {
        if (spec_tab[i]->hash == h && !memcmp(&spec_tab[i]->key, k, sizeof *k)) { *isnew = 0; return spec_tab[i]; }
        i = (i + 1) & (SPEC_CAP * 2 - 1);
    }
    *isnew = 1;
    if (spec_n >= SPEC_CAP) return 0;
    SProg *e = calloc(1, sizeof *e);
    e->key = *k; e->hash = h; atomic_store(&e->state, SP_QUEUED);
    spec_tab[i] = e; spec_n++;
    if (urgent) e->seen_now = 1;
    if (SPEC_QUEUED_MODE) {
        if (urgent) { spec_q[(spec_qh + spec_qn++) % SPEC_CAP] = e; e->queued_urgent = 1; }
        else spec_pq[(spec_pqh + spec_pqn++) % SPEC_CAP] = e;
        pthread_cond_signal(&spec_cv);
    }
    return e;
}
static void *spec_main(void *arg) {
    (void)arg;
    if (g_gl_shared_bind(1)) { fprintf(stderr, "[gl] shader thread: could not take its context - shaders compile in place\n");
                               spec_threaded = 0; atomic_store(&spec_prewarmed, 1); return 0; }
    if (!spec_switched) spec_load_cache();




    int pw = !(getenv("SPEC_PREWARM") && !atoi(getenv("SPEC_PREWARM")));
    for (;;) {
        pthread_mutex_lock(&spec_mx);
        if (!pw) spec_pqn = 0;
        if (!spec_qn && !spec_pqn) atomic_store(&spec_prewarmed, 1);
        while (!spec_qn && !spec_pqn && !atomic_load(&spec_stopping)) pthread_cond_wait(&spec_cv, &spec_mx);
        if (atomic_load(&spec_stopping)) { pthread_mutex_unlock(&spec_mx); break; }
        SProg *e;
        if (spec_qn) { e = spec_q[spec_qh]; spec_qh = (spec_qh + 1) % SPEC_CAP; spec_qn--; }
        else { e = spec_pq[spec_pqh]; spec_pqh = (spec_pqh + 1) % SPEC_CAP; spec_pqn--; }
        pthread_mutex_unlock(&spec_mx);
        if (atomic_load(&e->state) != SP_QUEUED) continue;
        spec_build(e);
    }
    g_gl_shared_bind(0);
    return 0;
}


static void spec_stop(void) {
    if (!spec_threaded || atomic_exchange(&spec_stopping, 1)) return;
    pthread_mutex_lock(&spec_mx); pthread_cond_broadcast(&spec_cv); pthread_mutex_unlock(&spec_mx);
    pthread_join(spec_thread, 0);
}
static void spec_open_cache(void) {
    const char *path = getenv("SHADER_CACHE");
    if (!path || !*path || spec_fresh) return;
    const char *gs[3] = {(const char *)glGetString(GL_VENDOR), (const char *)glGetString(GL_RENDERER), (const char *)glGetString(GL_VERSION)};
    u64 h = 1469598103934665603ull;
    for (int i = 0; i < 3; i++) for (const char *c = gs[i] ? gs[i] : ""; *c; c++) { h ^= (u8)*c; h *= 1099511628211ull; }
    for (const char *c = gpu_vs; *c; c++) { h ^= (u8)*c; h *= 1099511628211ull; }
    for (const char *c = gpu_fs_base[1]; *c; c++) { h ^= (u8)*c; h *= 1099511628211ull; }
    h ^= SPEC_VERSION * 0x9E3779B97F4A7C15ull ^ sizeof(SKey);




    spec_driver = h;
}


static void spec_load_combos(const char *path) {
    char cp[1024]; snprintf(cp, sizeof cp, "%s.combos", path);
    FILE *f = fopen(cp, "rb"); int nrec = 0;
    if (f) {
        char hd[8];
        if (fread(hd, 1, 8, f) == 8 && !memcmp(hd, "SCMB1\0\0\0", 8)) {
            u64 h; u32 c;
            while (fread(&h, 8, 1, f) == 1 && fread(&c, 4, 1, f) == 1) {
                pthread_mutex_lock(&spec_mx);
                for (u32 i = (u32)h & (SPEC_CAP * 2 - 1); spec_tab[i]; i = (i + 1) & (SPEC_CAP * 2 - 1))
                    if (spec_tab[i]->hash == h) { nrec += spec_combo_add(spec_tab[i], c); break; }
                pthread_mutex_unlock(&spec_mx);
            }
        }
        fclose(f);
    }
    pthread_mutex_lock(&spec_cmx);
    spec_combof = fopen(cp, "wb");
    if (spec_combof) {
        fwrite("SCMB1\0\0\0", 8, 1, spec_combof);
        pthread_mutex_lock(&spec_mx);
        for (int i = 0; i < SPEC_CAP * 2; i++) { SProg *e = spec_tab[i]; if (!e) continue;
            int n = atomic_load(&e->ncombo);
            for (int j = 0; j < n; j++) { fwrite(&e->hash, 8, 1, spec_combof); fwrite(&e->combo[j], 4, 1, spec_combof); } }
        pthread_mutex_unlock(&spec_mx);
        fflush(spec_combof);
    }
    pthread_mutex_unlock(&spec_cmx);
    if (nrec) fprintf(stderr, "[gl] shader cache: %d draw set-up(s) from earlier sessions for the warm-up draws\n", nrec);
}


static void spec_load_cache(void) {
    const char *path = getenv("SHADER_CACHE");
    if (!path || !*path || spec_fresh) return;
    FILE *f = fopen(path, "rb");
    u8 *data = 0; size_t n = 0;
    if (f) { fseek(f, 0, SEEK_END); long L = ftell(f); fseek(f, 0, SEEK_SET);
             if (L > 0 && L < (512L << 20)) { data = malloc((size_t)L); n = fread(data, 1, (size_t)L, f); } fclose(f); }
    int same = 0, nk = 0, stale = 0;
    SProg **got = calloc(SPEC_CAP, sizeof *got);
    int v2 = data && n >= 16 && !memcmp(data, "SSHC2\0\0\0", 8), v1 = data && n >= 16 && !memcmp(data, "SSHC1\0\0\0", 8);
    if (v1 || v2) {
        u64 drv; memcpy(&drv, data + 8, 8);
        same = v2 && drv == spec_driver;
        size_t p = 16, hdr = sizeof(SKey) + 8 + (v2 ? 8 : 0);
        while (p + hdr <= n) {
            SKey k; u32 fmt, len; u64 sh = 0;
            memcpy(&k, data + p, sizeof k); memcpy(&fmt, data + p + sizeof k, 4); memcpy(&len, data + p + sizeof k + 4, 4);
            if (v2) memcpy(&sh, data + p + sizeof k + 8, 8);
            size_t q = p + hdr;
            if (len > n || q + len > n) break;
            int ok = same && len && sh == spec_src_hash(&k);
            if (len && !ok) stale++;
            int isnew; SProg *e;
            pthread_mutex_lock(&spec_mx);
            e = spec_insert(&k, spec_hash(&k), 0, &isnew);
            if (e && isnew) { e->from_cache = 1; got[nk++] = e; }
            if (e && atomic_load(&e->state) == SP_QUEUED && ok) {
                free(e->bin); e->bin = malloc(len); memcpy(e->bin, data + q, len); e->binfmt = fmt; e->binlen = len;
            }
            pthread_mutex_unlock(&spec_mx);
            p = q + len;
        }
    }
    free(data);
    spec_cf = fopen(path, "wb");
    if (!spec_cf) fprintf(stderr, "[gl] shader cache %s: cannot write\n", path);
    else {
        fwrite("SSHC2\0\0\0", 8, 1, spec_cf); fwrite(&spec_driver, 8, 1, spec_cf);
        pthread_mutex_lock(&spec_mx);
        for (int i = 0; i < nk; i++) {
            u32 fmt = got[i]->bin ? got[i]->binfmt : 0, len = got[i]->bin ? got[i]->binlen : 0;
            u64 sh = len ? spec_src_hash(&got[i]->key) : 0;
            fwrite(&got[i]->key, sizeof got[i]->key, 1, spec_cf); fwrite(&fmt, 4, 1, spec_cf); fwrite(&len, 4, 1, spec_cf);
            fwrite(&sh, 8, 1, spec_cf);
            if (len) fwrite(got[i]->bin, 1, len, spec_cf);
        }
        pthread_mutex_unlock(&spec_mx);
        fflush(spec_cf);
    }
    spec_load_combos(path);
    if (!SPEC_QUEUED_MODE)
        for (int i = 0; i < nk; i++) if (atomic_load(&got[i]->state) == SP_QUEUED) spec_build(got[i]);
    if (nk) fprintf(stderr, "[gl] shader cache: %d per-effect programs from earlier sessions %s; %d compiled again from their "
                    "descriptions (%s)\n", nk, SPEC_QUEUED_MODE ? "queued for building in the background" : "built", stale,
                    !stale ? "the rest from saved binaries" : !same ? "graphics driver changed or an older cache" : "their generated code changed");
    free(got);
}
static void spec_init(void) {
    const char *e = getenv("SPECSHADERS");
    spec_on = !(e && atoi(e) == 0);
    if (!spec_on) { fprintf(stderr, "[gl] per-effect shaders off (SPECSHADERS=0): the ubershader draws everything\n"); return; }
    spec_sync = getenv("GPU_SHADER_SYNC") && atoi(getenv("GPU_SHADER_SYNC"));
    if (spec_bin < 0) {
        GLint n = 0, maj = 3, min = 3; spec_bin = 0; glGetIntegerv(GL_NUM_EXTENSIONS, &n);
        glGetIntegerv(0x821B  , &maj); glGetIntegerv(0x821C  , &min);
        if (maj > 4 || (maj == 4 && min >= 1)) spec_bin = 1;
        for (GLint i = 0; i < n && !spec_bin; i++) { const char *x = (const char *)glGetStringi(GL_EXTENSIONS, (GLuint)i);
            if (x && !strcmp(x, "GL_ARB_get_program_binary")) spec_bin = 1; }
        GLint nf = 0; glGetIntegerv(0x87FE  , &nf);
        if (!glGetProgramBinary || !glProgramBinary || !glProgramParameteri || nf <= 0) spec_bin = 0;
        if (getenv("SPEC_NOBINARY")) spec_bin = 0;
    }
    spec_fresh = getenv("SPEC_FRESH") && atoi(getenv("SPEC_FRESH"));
    {
        const char *b = getenv("SPEC_BUILD"), *w = getenv("SPEC_SWITCH");
        int has_par = 0; GLint n = 0; glGetIntegerv(GL_NUM_EXTENSIONS, &n);
        for (GLint i = 0; i < n; i++) { const char *x = (const char *)glGetStringi(GL_EXTENSIONS, (GLuint)i);
            if (x && (!strcmp(x, "GL_KHR_parallel_shader_compile") || !strcmp(x, "GL_ARB_parallel_shader_compile"))) has_par = 1; }
        if (!spec_sync) {
            if (b && !strcmp(b, "inplace")) spec_inplace = 1;
            else if (b && !strcmp(b, "parallel")) { spec_par = has_par; if (!has_par) fprintf(stderr, "[gl] SPEC_BUILD=parallel: this driver has no parallel shader compile - using the compile thread\n"); }
            else if (!(b && !strcmp(b, "thread"))) spec_par = has_par;
        }
        if (spec_par) {
            if (glMaxShaderCompilerThreadsKHR) glMaxShaderCompilerThreadsKHR(0xFFFFFFFFu);
            else if (glMaxShaderCompilerThreadsARB) glMaxShaderCompilerThreadsARB(0xFFFFFFFFu);
        }
        spec_quiet = !spec_sync && w && !strcmp(w, "quiet");

        fprintf(stderr, "[gl] shader build: %s; new effects switch over %s%s (driver parallel compile: %s)\n",
                spec_sync ? "in place (tests)" : spec_par ? "driver's parallel compile" : spec_inplace ? "in place, after each frame" : "compile thread",
                spec_quiet ? "at the next quiet frame (loading / black screen)" : "as soon as built",
                spec_fresh ? "; FRESH: no shader cache, every effect new" : "", has_par ? "yes" : "no");
    }
    spec_open_cache();
    if (!spec_sync && !spec_par && !spec_inplace && g_gl_shared_bind) {
        spec_threaded = 1;
        if (pthread_create(&spec_thread, 0, spec_main, 0)) spec_threaded = 0;
        else {
            atexit(spec_stop);
            if (getenv("SPEC_PREWARM_WAIT"))
                while (!atomic_load(&spec_prewarmed) && spec_threaded) usleep(1000);
        }
    }
    if (!spec_threaded) spec_load_cache();
    if ((spec_par || spec_inplace) && getenv("SPEC_PREWARM_WAIT")) {
        for (int i = 0; i < 200000 && !atomic_load(&spec_prewarmed); i++) { spec_pump(0); if (spec_par) usleep(200); }
        while (spec_main_warm_q(1)) {}
    }
    fprintf(stderr, "[gl] per-effect shaders on (%s%s)\n", spec_threaded ? "compiled on their own thread" : spec_sync ? "compiled on first use (GPU_SHADER_SYNC)" : spec_par ? "compiled by the driver's own threads" : spec_inplace ? "compiled in place, one per frame after it went out" : "compiled in place, at most 2 per frame",
            spec_bin > 0 ? ", program binaries cached" : "");
}

static GProg *spec_pick(const GState *g) {
    GProg *uber = &gprog[g->dal >= 0];
    if (spec_on <= 0) return uber;
    SKey k; spec_key(g, &k);
    u64 h = spec_hash(&k);
    static SProg *last; static u64 lasth;
    SProg *e;
    if (last && lasth == h && !memcmp(&last->key, &k, sizeof k)) e = last;
    else {
        int isnew;
        pthread_mutex_lock(&spec_mx);
        e = spec_insert(&k, h, 1, &isnew);
        if (e && !isnew && SPEC_QUEUED_MODE && atomic_load(&e->state) == SP_QUEUED && !e->queued_urgent) {
            e->queued_urgent = 1; spec_q[(spec_qh + spec_qn++) % SPEC_CAP] = e; pthread_cond_signal(&spec_cv);
        }
        pthread_mutex_unlock(&spec_mx);
        if (e) { last = e; lasth = h; }
    }
    if (!e) { g_spec_misses++; return uber; }
    if (spec_combowarm < 0) spec_combowarm = !(getenv("SPEC_COMBOWARM") && !atoi(getenv("SPEC_COMBOWARM")));
    u32 cmb = spec_combo_of(g);
    spec_note_combo(e, cmb);
    int st = atomic_load_explicit(&e->state, memory_order_acquire);
    if (st == SP_QUEUED && !SPEC_QUEUED_MODE) {
        static int fr = -1, nfr;
        if (fr != frame_no) { fr = frame_no; nfr = 0; }
        if (spec_sync || nfr < 2) { nfr++; spec_build(e); st = atomic_load(&e->state); __atomic_add_fetch(&spec_gl_touched, 1, __ATOMIC_RELAXED); }
    }
    if (st != SP_READY) { g_spec_misses++; return uber; }
    if (spec_quiet && e->seen_now && !atomic_load(&e->main_warm)) {
        if (!e->waited) { e->waited = 1; g_spec_quiet_waits++; }
        g_spec_misses++; return uber;
    }
    if (spec_combowarm > 0 && SPEC_QUEUED_MODE && !spec_sync) {
        int n = atomic_load(&e->ncombo), i = 0;
        while (i < n && e->combo[i] != cmb) i++;
        if (i < n && !(e->combo_w >> i & 1)) {
            if (!e->combo_q) { e->combo_q = 1; pthread_mutex_lock(&spec_mx);
                               if (spec_rqn < SPEC_CAP) spec_rq[(spec_rqh + spec_rqn++) % SPEC_CAP] = e; pthread_mutex_unlock(&spec_mx); }
            g_spec_combo_waits++; g_spec_misses++; return uber;
        }
    }
    g_spec_hits++;
    if (!e->main_warm) { atomic_store(&e->main_warm, 1);
                         if (SPEC_QUEUED_MODE) g_spec_hot_first++; }
    return &e->gp;
}
static void spec_stats(void) {
    if (spec_on <= 0) return;
    if (spec_sync) {
        int f[6] = {0};
        for (int i = 0; i < SPEC_CAP * 2; i++) { SProg *e = spec_tab[i]; if (!e) continue;
            f[0] |= e->key.at_on; f[1] |= e->key.fog != 0; f[2] |= e->key.zt_op != 0; f[3] |= e->key.zfrz; f[4] |= e->key.ind; f[5] |= e->key.dual; }
        fprintf(stderr, "[spec] features:%s%s%s%s%s%s\n", f[0] ? " discard" : "", f[1] ? " fog" : "", f[2] ? " ztex" : "",
                f[3] ? " zfreeze" : "", f[4] ? " indirect" : "", f[5] ? " dual" : "");
    }
    unsigned long long n = g_spec_hits + g_spec_misses;
    fprintf(stderr, "[gl] per-effect shaders: %d effects, %llu compiled (%.1f ms each on average), %llu from the cache, %llu failed; "
            "%.1f %% of state changes drew with them (the rest: ubershader while compiling); %llu warmed up with a hidden draw (%llu again on the game's own context, %.0f ms; %llu draws in the game's own set-ups, %llu set-ups new this session, %llu draws waited for one)\n", spec_n, g_spec_compiled,
            g_spec_compiled + g_spec_binary ? g_spec_ms / (double)(g_spec_compiled + g_spec_binary) : 0.0, g_spec_cached, g_spec_failed,
            n ? 100.0 * g_spec_hits / n : 0.0, g_spec_warm, g_spec_mainwarm, g_spec_mainwarm_ms, g_spec_combo_warm, g_spec_combo_new, g_spec_combo_waits);
    fprintf(stderr, "[gl] shader switch-over: %s build, %s; %llu new effect(s) waited for a quiet frame (%llu quiet frames); "
            "%llu program(s) first drawn by the game itself, not warmed up before%s\n",
            spec_par ? "parallel" : spec_inplace ? "in-place" : spec_threaded ? "thread" : "sync", spec_quiet ? "quiet" : "now",
            g_spec_quiet_waits, g_spec_quiet_frames, g_spec_hot_first, spec_fresh ? "; FRESH run" : "");
    if (g_spec_par_started || spec_switched)
        fprintf(stderr, "[gl] parallel compile: %llu program start(s), %llu held up the picture over %d ms (longest %.0f ms); switched to "
                "the compile thread: %s (SPEC_BLOCK_MS, 02 #820)\n", g_spec_par_started, g_spec_par_blocked, spec_block_ms(), g_spec_par_worst_ms,
                spec_switched ? "yes" : "no");
}
