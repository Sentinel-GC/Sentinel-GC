








static int gpu;
static int gpu_scale = 1;

#ifdef SENTINEL_VK
#include "vk_core.h"
#include "vk_spirv.h"
static int vkr;
#define VK_HOOK(...) do { if (vkr) { __VA_ARGS__; } } while (0)
static void vkr_init(void); static void vkr_flush(void); static void vkr_free_texture(unsigned id);
static void vkr_clear(int x, int y, int w, int h, int cu, int au, int zu, const float col[4], float z);
static void vkr_read_efb(int depth, int x, int gy, int w, int h, void *out); static void vkr_read_pic(int xc, void *out);
static void vkr_xc_part(int x0, int y0, int w, int h, int line, int clear); static void vkr_show_rgba(int w, int h, const u8 *rgba);
static void vkr_present(void); static void vkr_pause_take(void);
static unsigned vkr_copy_target(int w, int h); static void vkr_copy_draw(unsigned id, const int ua[4], const int ub[4], const int uc[4], int vw, int vh, const float *clr);
static void vkr_read_tex(unsigned id, int x, int y, int w, int h, void *out);
static int vkr_pal_draw(unsigned dst, unsigned src, int mode, const u32 *pal, int w, int h);
#else
#define VK_HOOK(...) do { } while (0)
#define vkr 0
#endif

static int vc_on, vc_ncmd; static int vc_want(void); static char *vc_shader(const char *vs); static void vc_gl_init(void);



int rr_jump_ff(void) __attribute__((weak));
static int jump_ff_skip(void) { static unsigned n; return rr_jump_ff && rr_jump_ff() && (++n % 20) != 0; }
static int gpu_xform = 1;
static GLuint gpu_vao, gpu_vbo, gpu_fbo, gpu_color, gpu_depth, gpu_xbo, gpu_xtex;
static void efb_pack_to_ram(const u8 *src, int ow, int oh, int fmt, int depth, u32 dst, u32 stride);




typedef struct { GLuint prog; int dual; GLint vp, zr, efb, nst, s0, s1, kon, creg, atest, fog0, fog1, fogc, tex, ztex, dalpha, ind, iref, imtx, isz, tsz, zfrz, fogr, fogk, tscl; } GProg;
static GProg gprog[2], *GP = &gprog[0];
unsigned long long g_gpu_dual_states;
#define gpu_prog GP->prog

static struct { int prog, combo, tex, texhd, copyalloc, maxw, maxh; double mb; } ff;
#define FF_N 8192
static u64 ff_keys[FF_N];
static int ff_seen(u64 k) {
    k |= 1;
    for (u32 i = (u32)(k * 0x9E3779B97F4A7C15ull >> 51), n = 0; n < FF_N; i = (i + 1) & (FF_N - 1), n++) {
        if (ff_keys[i] == k) return 1;
        if (!ff_keys[i]) { ff_keys[i] = k; return 0; }
    }
    return 1;
}
#define u_vp GP->vp
#define u_zr GP->zr
#define u_efb GP->efb
#define u_nst GP->nst
#define u_s0 GP->s0
#define u_s1 GP->s1
#define u_kon GP->kon
#define u_creg GP->creg
#define u_atest GP->atest
#define u_fog0 GP->fog0
#define u_fog1 GP->fog1
#define u_fogc GP->fogc
#define u_tex GP->tex
#define u_ztex GP->ztex
#define u_zfrz GP->zfrz
#define u_fogr GP->fogr
#define u_fogk GP->fogk
#define u_dalpha GP->dalpha
#define u_ind GP->ind
#define u_iref GP->iref
#define u_imtx GP->imtx
#define u_isz GP->isz
#define u_tsz GP->tsz
#define u_tscl GP->tscl
void (*render_gl_present)(unsigned fbo, int w, int h) = 0;
void glr_subcall(void (*fn)(void *), void *arg);
typedef struct { unsigned fbo; int w, h; } GlPresentArgs;
static void gl_present_tramp(void *a) { GlPresentArgs *p = (GlPresentArgs *)a; render_gl_present(p->fbo, p->w, p->h); }
static void gl_window_present(unsigned fbo, int w, int h) {
    if (gl_rec_on) { GlPresentArgs a = {fbo, w, h}; glr_subcall(gl_present_tramp, &a); }
    else render_gl_present(fbo, w, h);
}







#define XSNAP 816
#define GPU_VCAP (MAXV * 2)
#define GPU_ICAP (MAXV * 6)
#define GPU_VW 36
#define GPU_SCAP 256
static u32 xring_base, xring_slots;
static int xring_last = -1;
unsigned long long g_xring_wraps, g_xring_reused;
static int gpu_ring_on(void);




#define PS_SEGS 8
typedef struct { GLenum target; GLuint buf; u8 *map; u32 size, pos; GLsync fence[PS_SEGS]; unsigned pend; unsigned long long wraps, waits; } PStream;
static PStream ps_v, ps_i, ps_x;
static int gpu_persist;
static int gpu_ring = -1;
static int gpu_multibind;
unsigned long long g_ps_waits, g_ps_wraps;
static u32 pstream_alloc(PStream *s, u32 bytes, u32 align);
static int pstream_init(PStream *s, GLenum target, GLuint buf, u32 size);
static GLuint gpu_ibo;
static int gpu_glsafe = 1;
#ifndef GL_TEXTURE_MAX_LEVEL
#define GL_TEXTURE_MAX_LEVEL 0x813D
#endif
#ifndef GL_CLIP_DISTANCE0
#define GL_CLIP_DISTANCE0 0x3000
#endif

static int gpu_nearclip = 1;
static const char *gpu_vs =
    "#version 330 core\n"
    "layout(location=0) in vec4 a_pos; layout(location=1) in vec4 a_nrm; layout(location=2) in vec4 a_col0;\n"
    "layout(location=3) in vec4 a_col1; layout(location=4) in vec4 a_tc01; layout(location=5) in vec4 a_tc23;\n"
    "layout(location=6) in vec4 a_tc45; layout(location=7) in vec4 a_tc67; layout(location=8) in uvec4 a_idx;\n"
    "uniform usamplerBuffer u_xf;\n"
    "uniform vec4 u_vp;   /* wd, ht, x origin, y origin (EFB pixels, after the -342 and scissor offsets) */\n"
    "uniform vec2 u_zr;   /* zrange/2^24, farz/2^24 */\n"
    "uniform vec2 u_efb;  /* EFB width, height */\n"
    "out vec4 v_col0; out vec4 v_col1; out vec3 v_tc[8];\n"
    "out float gl_ClipDistance[1];\n"

    "invariant gl_Position;\n"
    "#define MAT 0\n#define NRM 264\n#define LIT 368\n#define REG 496\n#define POST 528\n#define WS 800\n"
    "int SB;\n"
    "uint X(int i) { return texelFetch(u_xf, SB + i).r; }\n"
    "float F(int i) { return uintBitsToFloat(X(i)); }\n"
    "vec4 mrow(int row, int r) { int b = MAT + (row + r) * 4; return vec4(F(b), F(b + 1), F(b + 2), F(b + 3)); }\n"
    "vec4 unpack8(uint c) { return vec4(float(c >> 24), float((c >> 16) & 255u), float((c >> 8) & 255u), float(c & 255u)); }\n"
    "float light_term(int li, uint ctl, vec3 epos, vec3 enrm) {\n"
    "  int b = LIT + 16 * li;\n"
    "  vec3 lp = vec3(F(b + 10), F(b + 11), F(b + 12)), ld = vec3(F(b + 13), F(b + 14), F(b + 15));\n"
    "  vec3 ca = vec3(F(b + 4), F(b + 5), F(b + 6)), da = vec3(F(b + 7), F(b + 8), F(b + 9));\n"
    "  vec3 l = lp - epos;\n"
    "  uint attn_fn = (ctl >> 9) & 3u, dif_fn = (ctl >> 7) & 3u;\n"
    "  float attn = 1.0, dist2 = dot(l, l), dist = sqrt(dist2);\n"
    "  if (dist > 0.0) l /= dist; else l = enrm;\n"
    "  if (attn_fn == 3u) {\n"
    "    float cs = max(dot(l, ld), 0.0);\n"
    "    float c = ca.x + ca.y * cs + ca.z * cs * cs, d = da.x + da.y * dist + da.z * dist2;\n"
    "    attn = d != 0.0 ? max(0.0, c) / d : 0.0;\n"
    "  } else if (attn_fn == 1u) {\n"
    "    float a = dot(l, enrm) >= 0.0 ? max(0.0, dot(ld, enrm)) : 0.0;\n"
    "    vec3 k = (dif_fn != 0u && dot(da, da) > 0.0) ? normalize(da) : da;\n"
    "    float c = ca.x + ca.y * a + ca.z * a * a, d = k.x + k.y * a + k.z * a * a;\n"
    "    attn = d != 0.0 ? max(0.0, c) / d : 0.0;\n"
    "  }\n"
    "  float dif = dot(l, enrm);\n"
    "  if (dif_fn == 0u) return attn;\n"
    "  if (dif_fn == 2u && dif < 0.0) dif = 0.0;\n"
    "  return attn * dif;\n"
    "}\n"
    "vec4 lit(int ch, vec4 vcol, vec3 epos, vec3 enrm) {\n"
    "  vec4 o = vec4(0.0);\n"
    "  for (int k = 0; k < 2; k++) {\n"
    "    uint ctl = X(REG + 5 + ch + 2 * k);\n"
    "    vec4 m = (ctl & 1u) != 0u ? vcol : unpack8(X(REG + 3 + ch));\n"
    "    if ((ctl & 2u) != 0u) {\n"
    "      vec4 lc = (ctl & 0x40u) != 0u ? vcol : unpack8(X(REG + 1 + ch));\n"
    "      uint mask = ((ctl >> 2) & 15u) | (((ctl >> 11) & 15u) << 4);\n"
    "      for (int li = 0; li < 8; li++) {\n"
    "        if ((mask & (1u << uint(li))) == 0u) continue;\n"
    "        vec4 col = unpack8(X(LIT + 16 * li + 3));\n"
    "        float t = light_term(li, ctl, epos, enrm);\n"
    "        if (k == 0) lc.rgb += col.rgb * t; else lc.a += col.a * t;\n"
    "      }\n"
    "      vec4 l = clamp(lc, 0.0, 255.0);\n"
    "      m = m * (l + vec4(greaterThanEqual(l, vec4(128.0)))) / 256.0;\n"
    "    }\n"
    "    if (k == 0) o.rgb = m.rgb; else o.a = m.a;\n"
    "  }\n"
    "  return o;\n"
    "}\n"
    "vec3 texgen(int n, int row, vec2 traw[8]) {   /* s, t, q: q divided per pixel (render.c to_clip, 02 #210) */\n"
    "  uint info = X(REG + 17 + n);\n"
    "  uint proj = (info >> 1) & 1u, src = (info >> 7) & 31u, type = (info >> 4) & 7u;\n"
    "  if (type == 2u) return vec3(v_col0.rg / 255.0, 1.0);   /* v1.65: the LIT colour (toon ramps; render.c tg_lit) */\n"
    "  if (type == 3u) return vec3(v_col1.rg / 255.0, 1.0);\n"
    "  vec4 i = vec4(0.0, 0.0, 1.0, 1.0);\n"
    "  if (src == 0u) i.xyz = a_pos.xyz; else if (src == 1u) i.xyz = a_nrm.xyz;\n"
    "  else if ((src == 3u || src == 4u) && (a_idx.y & 256u) != 0u) i.xyz = src == 3u ? a_tc45.xyz : vec3(a_tc45.w, a_tc67.xy);   /* v2.02c2 binormals (02 #789) */\n"
    "  else if (src >= 5u && src <= 12u) i.xyz = vec3(traw[src - 5u], 1.0);\n"
    "  vec3 t = vec3(dot(mrow(row, 0), i), dot(mrow(row, 1), i), proj != 0u ? dot(mrow(row, 2), i) : 1.0);\n"
    "  if (type == 0u && (X(POST) & 1u) != 0u) {   /* dual texture transform: render.c texgen */\n"
    "    uint pi = X(POST + 1 + n);\n"
    "    if (((pi >> 8) & 1u) != 0u) { float l = length(t); if (l > 0.0) t /= l; }\n"
    "    int pr = int(pi & 63u); vec3 u;\n"
    "    for (int k = 0; k < 3; k++) { int b = POST + 9 + ((pr + k) & 63) * 4; u[k] = dot(vec3(F(b), F(b + 1), F(b + 2)), t) + F(b + 3); }\n"
    "    t = u;\n"
    "  }\n"
    "  if (((X(WS) >> uint(n)) & 1u) != 0u) t.x = 0.75 * t.x + 0.25 * F(WS + 1 + n) * t.z;   /* v1.55 render.c render_ws_detect */\n"
    "  float q = t.z;\n"
    "  if (q == 0.0) q = 1.0;\n"
    "  return vec3(t.xy, q);\n"
    "}\n"
    "void main() {\n"
    "  vec2 traw[8] = vec2[8](a_tc01.xy, a_tc01.zw, a_tc23.xy, a_tc23.zw, a_tc45.xy, a_tc45.zw, a_tc67.xy, a_tc67.zw);\n"
    "  vec4 c;\n"
    "  if ((a_idx.y & 128u) != 0u) {   /* pre-transformed on the CPU */\n"
    "    c = a_pos; v_col0 = a_col0; v_col1 = a_col1;\n"
    "    for (int i = 0; i < 8; i++) v_tc[i] = vec3(traw[i], i < 4 ? a_nrm[i] : 1.0);   /* q of coords 0-3: gpu_put_vtx */\n"
    "  } else {\n"
    "    SB = int(a_idx.x) * 816;\n"
    "    int pn = int(a_idx.y & 63u);\n"
    "    vec4 p = vec4(a_pos.xyz, 1.0);\n"
    "    vec3 e = vec3(dot(mrow(pn, 0), p), dot(mrow(pn, 1), p), dot(mrow(pn, 2), p));\n"
    "    float P0 = F(REG + 9), P1 = F(REG + 10), P2 = F(REG + 11), P3 = F(REG + 12), P4 = F(REG + 13), P5 = F(REG + 14);\n"
    "    if (X(REG + 15) == 0u) c = vec4(P0 * e.x + P1 * e.z, P2 * e.y + P3 * e.z, P4 * e.z + P5, -e.z);\n"
    "    else c = vec4(P0 * e.x + P1, P2 * e.y + P3, P4 * e.z + P5, 1.0);\n"
    "    vec3 en = vec3(0.0, 0.0, 1.0);\n"
    "    if ((a_idx.y & 64u) != 0u) {\n"
    "      int b = NRM + (pn & 31) * 3;\n"
    "      en = vec3(dot(vec3(F(b), F(b + 1), F(b + 2)), a_nrm.xyz), dot(vec3(F(b + 3), F(b + 4), F(b + 5)), a_nrm.xyz),\n"
    "                dot(vec3(F(b + 6), F(b + 7), F(b + 8)), a_nrm.xyz));\n"
    "      float ln = length(en); if (ln > 0.0) en /= ln;\n"
    "    }\n"
    "    uint nchan = X(REG) & 3u;\n"
    "    v_col0 = lit(0, a_col0, e, en);\n"
    "    v_col1 = (nchan == 0u || nchan > 1u) ? lit(1, a_col1, e, en) : a_col1;\n"
    "    uint ntex = X(REG + 16) & 15u;\n"
    "    for (int i = 0; i < 8; i++) {\n"
    "      int row = int(((i < 4 ? a_idx.z : a_idx.w) >> uint(8 * (i & 3))) & 255u);\n"
    "      v_tc[i] = uint(i) < ntex ? texgen(i, row, traw) : vec3(traw[i], 1.0);\n"
    "    }\n"
    "  }\n"
    "  float cw = c.w;\n"
    "  float sx = c.x * u_vp.x + u_vp.z * cw;   /* screen x * w (linear in clip space) */\n"
    "  float sy = c.y * u_vp.y + u_vp.w * cw;\n"
    "  float d  = c.z * u_zr.x + u_zr.y * cw;   /* depth 0..1 * w */\n"
    "  gl_Position = vec4(sx / u_efb.x * 2.0 - cw, cw - sy / u_efb.y * 2.0, d * 2.0 - cw, cw);\n"




    "  gl_ClipDistance[0] = c.z + cw;\n"

    "}\n";




static const char *gpu_fs =
    "#version 330 core\n"
    "in vec4 v_col0; in vec4 v_col1; in vec3 v_tc[8];\n"

    "uniform sampler2D u_tex[8];\n"
    "uniform int u_nst;\n"
    "uniform ivec4 u_s0[16]; uniform ivec4 u_s1[16]; uniform ivec4 u_kon[16];\n"
    "uniform ivec4 u_creg[4];\n"
    "uniform ivec4 u_atest;   /* r0, r1, c0 | c1<<3, logic */\n"
    "uniform ivec4 u_fog0;    /* type, ortho, bmag, bshift */\n"
    "uniform vec2 u_fog1;     /* A, C */\n"
    "uniform ivec4 u_fogc;    /* fog colour */\n"
    "uniform ivec4 u_ztex;    /* z texture: op (0 off, 1 add, 2 replace), type (u8/u16/u24), bias (24 bit) */\n"
    "uniform vec4 u_fogr;     /* fog range (v1.44c): x = on, y = centre (EFB x), z = internal scale */\n"
    "uniform float u_fogk[11]; /* factor at 0, 32, .. 320 EFB pixels from the centre */\n"
    "uniform vec4 u_zfrz;     /* z-freeze (v1.43p, render.c zslope): the plane in GL window pixels (x, y, constant), w = on */\n"
    "uniform int u_dalpha;    /* constant (destination) alpha BP 0x42: -1 off, else the alpha written to the EFB */\n"
    "uniform ivec4 u_ind;     /* indirect (v1.43m, render.c ind_lookup/ind_stage): any, lookups, texgens, linear-filter mask of the maps */\n"
    "uniform ivec4 u_iref[4]; /* per lookup: map, coord, s shift, t shift */\n"
    "const float EDGE_NUDGE = 0.000000; /* test only (GPU_EDGE_NUDGE=t, indtest): shift NEAREST indirect fetches by -t texel */\n"
    "uniform ivec4 u_imtx[6]; /* matrix m rows 2m, 2m+1: 11-bit entries, w = 17 - scale */\n"
    "uniform ivec4 u_isz[4];  /* setup-unit texcoord sizes (w, h) of coords 2i, 2i+1 */\n"
    "uniform ivec4 u_tsz[4];  /* texture sizes (w, h) of maps 2i, 2i+1 */\n"
    "uniform vec2 u_tscl[16]; /* v1.73 (02 #274): per stage, setup-unit size / texture size (1, 1 unless GXSetTexCoordScaleManually) */\n"
    "layout(location = 0, index = 0) out vec4 o_col;\n"
    "layout(location = 0, index = 1) out vec4 o_src1;   /* dual-source: the TEV alpha, for blending (v1.43i) */\n"
    "vec4 samp(int m, vec2 t) {\n"
    "  if (m == 0) return texture(u_tex[0], t); if (m == 1) return texture(u_tex[1], t);\n"
    "  if (m == 2) return texture(u_tex[2], t); if (m == 3) return texture(u_tex[3], t);\n"
    "  if (m == 4) return texture(u_tex[4], t); if (m == 5) return texture(u_tex[5], t);\n"
    "  if (m == 6) return texture(u_tex[6], t); return texture(u_tex[7], t);\n"
    "}\n"
    "bool cmp(int c, int a, int r) {\n"
    "  if (c == 0) return false; if (c == 1) return a < r; if (c == 2) return a == r; if (c == 3) return a <= r;\n"
    "  if (c == 4) return a > r; if (c == 5) return a != r; if (c == 6) return a >= r; return true;\n"
    "}\n"
    "int clampi(int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }\n"
    "ivec2 isz(int c) { ivec4 v = u_isz[c >> 1]; return (c & 1) != 0 ? v.zw : v.xy; }\n"
    "vec2 tsz(int m) { ivec4 v = u_tsz[m >> 1]; return vec2((m & 1) != 0 ? v.zw : v.xy); }\n"
    "ivec2 ishift(ivec2 v, int sh) { return sh >= 0 ? (v >> sh) : (v << (-sh)); }\n"
    "int packc(ivec3 v, int mode) {   /* TEV compare: R8 / GR16 / BGR24 of the colour inputs (render.c) */\n"
    "  v &= 255; return mode == 0 ? v.r : (mode == 1 ? (v.g << 8 | v.r) : (v.b << 16 | v.g << 8 | v.r));\n"
    "}\n"
    "int combine(int a, int b, int c, int d, int op, ivec3 ca, ivec3 cb) {\n"
    "  int bias = op & 3, sub = (op >> 2) & 1, cl = (op >> 3) & 1, scale = (op >> 4) & 3;\n"
    "  a &= 255; b &= 255; c &= 255;\n"
    "  int r;\n"
    "  if (bias == 3) {\n"
    "    bool cm;\n"
    "    if (scale == 3) cm = sub != 0 ? (a == b) : (a > b);\n"
    "    else { int pa = packc(ca, scale), pb = packc(cb, scale); cm = sub != 0 ? (pa == pb) : (pa > pb); }\n"
    "    r = d + (cm ? c : 0);\n"
    "  }\n"
    "  else {\n"
    "    int cc = c + (c >> 7);\n"
    "    int lerp = (a * (256 - cc) + b * cc) >> 8;\n"
    "    r = sub != 0 ? d - lerp : d + lerp;\n"
    "    r += bias == 1 ? 128 : (bias == 2 ? -128 : 0);\n"
    "    if (scale == 1) r *= 2; else if (scale == 2) r *= 4; else if (scale == 3) r = r / 2;\n"
    "  }\n"
    "  return cl != 0 ? clampi(r, 0, 255) : clampi(r, -1024, 1023);\n"
    "}\n"
    "void main() {\n"
    "  ivec4 lastt = ivec4(255);\n"
    "  ivec4 R[4]; R[0] = u_creg[0]; R[1] = u_creg[1]; R[2] = u_creg[2]; R[3] = u_creg[3];\n"
    "  vec2 tcs[8]; for (int i = 0; i < 8; i++) tcs[i] = v_tc[i].z != 1.0 && v_tc[i].z != 0.0 ? v_tc[i].xy / v_tc[i].z : v_tc[i].xy;\n"
    "  ivec2 fp[8]; ivec3 itx[4]; ivec2 tevc = ivec2(0); int abump = 0;\n"
    "  if (u_ind.x != 0) {\n"
    "    for (int i = 0; i < 8; i++) fp[i] = ivec2(tcs[i] * vec2(isz(i)) * 128.0);\n"
    "    for (int i = 0; i < 4; i++) {\n"
    "      itx[i] = ivec3(0);\n"
    "      if (i >= u_ind.y) continue;\n"
    "      ivec4 r = u_iref[i];\n"
    "      ivec2 c = r.y < u_ind.z ? ivec2(fp[r.y].x >> r.z, fp[r.y].y >> r.w) : ivec2(0);\n"
    "      vec2 cu = ((u_ind.w >> r.x) & 1) != 0 ? vec2(c) / 128.0 : vec2(c >> 7) + 0.5 - EDGE_NUDGE;   /* nearest: exact texel centre */\n"
    "      ivec4 t = ivec4(samp(r.x, cu / tsz(r.x)) * 255.0 + 0.5);\n"
    "      itx[i] = ivec3(t.a, t.b, t.g);\n"
    "    }\n"
    "  }\n"
    "  for (int st = 0; st < u_nst; st++) {\n"
    "    ivec4 s0 = u_s0[st], s1 = u_s1[st], K = u_kon[st];\n"
    "    int map = s0.z & 7, coord = (s0.z >> 3) & 7, ten = (s0.z >> 6) & 1, ren = (s0.z >> 7) & 1, ch = (s0.z >> 8) & 1;\n"
    "    ivec4 tex = ivec4(255), ras = ivec4(0);\n"
    "    int ic = s1.z;\n"
    "    vec2 tcoord = tcs[coord] * u_tscl[st];\n"
    "    if (u_ind.x != 0) {\n"
    "      int cc = coord < u_ind.z ? coord : 0;\n"
    "      int bt = ic & 3, fmt = (ic >> 2) & 3, bs = (ic >> 7) & 3, mid = (ic >> 9) & 15;\n"
    "      ivec2 tr = ivec2(0);\n"
    "      if (bt < u_ind.y) {\n"
    "        ivec3 raw = itx[bt];\n"
    "        if (bs != 0) abump = raw[bs - 1] & (fmt == 1 ? 0xE0 : (fmt == 2 ? 0xF0 : 0xF8));\n"
    "        ivec3 crd = raw & (fmt == 0 ? 255 : (fmt == 1 ? 31 : (fmt == 2 ? 15 : 7)));\n"
    "        int ba = fmt == 0 ? -128 : 1, bias = (ic >> 4) & 7;\n"
    "        if ((bias & 1) != 0) crd.x += ba; if ((bias & 2) != 0) crd.y += ba; if ((bias & 4) != 0) crd.z += ba;\n"
    "        if (mid >= 1 && mid <= 3) {\n"
    "          ivec4 r0 = u_imtx[2 * (mid - 1)], r1 = u_imtx[2 * (mid - 1) + 1];\n"
    "          tr = ishift(ivec2(r0.x * crd.x + r0.y * crd.y + r0.z * crd.z, r1.x * crd.x + r1.y * crd.y + r1.z * crd.z) >> 3, r0.w);\n"
    "        } else if (mid >= 5 && mid <= 7) tr = ishift((fp[cc] * crd.xx) >> 8, u_imtx[2 * (mid - 5)].w);\n"
    "        else if (mid >= 9 && mid <= 11) tr = ishift((fp[cc] * crd.yy) >> 8, u_imtx[2 * (mid - 9)].w);\n"
    "      } else if (bs != 0) abump = 0;\n"
    "      int sw = (ic >> 13) & 7, tw = (ic >> 16) & 7;\n"
    "      ivec2 wc = ivec2(sw == 0 ? fp[cc].x : (sw >= 6 ? 0 : (fp[cc].x & (((256 >> (sw - 1)) << 7) - 1))),\n"
    "                       tw == 0 ? fp[cc].y : (tw >= 6 ? 0 : (fp[cc].y & (((256 >> (tw - 1)) << 7) - 1))));\n"
    "      tevc = (((ic >> 20) & 1) != 0 ? tevc : ivec2(0)) + wc + tr;\n"
    "      tevc = (tevc << 8) >> 8;\n"
    "      if (ic != 0) tcoord = (((u_ind.w >> map) & 1) != 0 ? vec2(tevc) / 128.0 : vec2(tevc >> 7) + 0.5 - EDGE_NUDGE) / tsz(map);\n"
    "    }\n"
    "    if (ten != 0) {\n"
    "      ivec4 t = ivec4(samp(map, tcoord) * 255.0 + 0.5);\n"
    "      tex = ivec4(t[s0.w >> 8 & 3], t[s0.w >> 10 & 3], t[s0.w >> 12 & 3], t[s0.w >> 14 & 3]);\n"
    "      lastt = tex;\n"
    "    }\n"
    "    if (ren != 0) {\n"
    "      ivec4 rc = ivec4(ch == 0 ? v_col0 : v_col1);\n"
    "      ras = ivec4(rc[s0.w & 3], rc[s0.w >> 2 & 3], rc[s0.w >> 4 & 3], rc[s0.w >> 6 & 3]);\n"
    "    } else if (s1.w == 5 || s1.w == 6) {   /* bump alpha */\n"
    "      ivec4 rc = ivec4(0, 0, 0, s1.w == 6 ? (abump | (abump >> 5)) : abump);\n"
    "      ras = ivec4(rc[s0.w & 3], rc[s0.w >> 2 & 3], rc[s0.w >> 4 & 3], rc[s0.w >> 6 & 3]);\n"
    "    }\n"
    "    ivec3 cin[4];\n"
    "    for (int arg = 0; arg < 4; arg++) {\n"
    "      int sel = (s0.x >> (4 * arg)) & 15;\n"
    "      ivec3 v;\n"
    "      if (sel == 0) v = R[0].rgb; else if (sel == 1) v = ivec3(R[0].a); else if (sel == 2) v = R[1].rgb;\n"
    "      else if (sel == 3) v = ivec3(R[1].a); else if (sel == 4) v = R[2].rgb; else if (sel == 5) v = ivec3(R[2].a);\n"
    "      else if (sel == 6) v = R[3].rgb; else if (sel == 7) v = ivec3(R[3].a); else if (sel == 8) v = tex.rgb;\n"
    "      else if (sel == 9) v = ivec3(tex.a); else if (sel == 10) v = ras.rgb; else if (sel == 11) v = ivec3(ras.a);\n"
    "      else if (sel == 12) v = ivec3(255); else if (sel == 13) v = ivec3(128); else if (sel == 14) v = K.rgb;\n"
    "      else v = ivec3(0);\n"
    "      cin[arg] = v;\n"
    "    }\n"
    "    int ain[4];\n"
    "    for (int arg = 0; arg < 4; arg++) {\n"
    "      int sel = (s0.y >> (3 * arg)) & 7;\n"
    "      int v = 0;\n"
    "      if (sel == 0) v = R[0].a; else if (sel == 1) v = R[1].a; else if (sel == 2) v = R[2].a; else if (sel == 3) v = R[3].a;\n"
    "      else if (sel == 4) v = tex.a; else if (sel == 5) v = ras.a; else if (sel == 6) v = K.a;\n"
    "      ain[arg] = v;\n"
    "    }\n"
    "    int cd = (s1.x >> 6) & 3, ad = (s1.y >> 6) & 3;\n"
    "    ivec3 res = ivec3(combine(cin[0].r, cin[1].r, cin[2].r, cin[3].r, s1.x, cin[0], cin[1]),\n"
    "                      combine(cin[0].g, cin[1].g, cin[2].g, cin[3].g, s1.x, cin[0], cin[1]),\n"
    "                      combine(cin[0].b, cin[1].b, cin[2].b, cin[3].b, s1.x, cin[0], cin[1]));\n"
    "    int ares = combine(ain[0], ain[1], ain[2], ain[3], s1.y, cin[0], cin[1]);\n"
    "    if (cd == 0) R[0].rgb = res; else if (cd == 1) R[1].rgb = res; else if (cd == 2) R[2].rgb = res; else R[3].rgb = res;\n"
    "    if (ad == 0) R[0].a = ares; else if (ad == 1) R[1].a = ares; else if (ad == 2) R[2].a = ares; else R[3].a = ares;\n"
    "  }\n"
    "  ivec4 o = clamp(R[0], ivec4(0), ivec4(255));\n"
    "  bool t0 = cmp(u_atest.z & 7, o.a, u_atest.x), t1 = cmp((u_atest.z >> 3) & 7, o.a, u_atest.y);\n"
    "  bool pass = u_atest.w == 0 ? (t0 && t1) : (u_atest.w == 1 ? (t0 || t1) : (u_atest.w == 2 ? (t0 != t1) : (t0 == t1)));\n"
    "  if (!pass) discard;\n"
    "  float zpx = gl_FragCoord.z;\n"
    "  if (u_zfrz.w != 0.0) zpx = clamp(u_zfrz.z + u_zfrz.x * gl_FragCoord.x + u_zfrz.y * gl_FragCoord.y, 0.0, 1.0);   /* z-freeze */\n"
    "  if (u_ztex.x != 0) {   /* z texture (render.c tri_setup) */\n"
    "    int zt = u_ztex.y == 0 ? lastt.a : (u_ztex.y == 1 ? (lastt.a * 256 + lastt.r) : (lastt.r * 65536 + lastt.g * 256 + lastt.b));   /* v2.01p: 8 bit = the low 8 bits, 16 bit = a * 256 + r (render.c) */\n"
    "    float zi = float(zt + u_ztex.z) + (u_ztex.x == 1 ? zpx * 16777215.0 : 0.0);\n"
    "    gl_FragDepth = clamp(zi, 0.0, 16777215.0) / 16777215.0;\n"
    "  } else gl_FragDepth = zpx;\n"
    "  if (u_fog0.x != 0) {\n"
    "    int zs = int(zpx * 16777215.0);\n"
    "    float ze;\n"
    "    if (u_fog0.y == 0) { int den = u_fog0.z - (zs >> u_fog0.w); ze = den != 0 ? u_fog1.x * 16777215.0 / float(den) : 0.0; }\n"
    "    else ze = u_fog1.x * (float(zs) / 16777215.0);\n"
    "    if (u_fogr.x != 0.0) {   /* fog range adjustment (render.c fog_range_factor) */\n"
    "      float d = abs(gl_FragCoord.x / u_fogr.z - u_fogr.y) / 32.0;\n"
    "      if (d >= 10.0) ze *= u_fogk[10];\n"
    "      else { int lo = int(d); ze *= mix(u_fogk[lo], u_fogk[lo + 1], d - float(lo)); }\n"
    "    }\n"
    "    ze = clamp(ze - u_fog1.y, 0.0, 1.0);\n"
    "    if (u_fog0.x == 4) ze = 1.0 - exp2(-8.0 * ze); else if (u_fog0.x == 5) ze = 1.0 - exp2(-8.0 * ze * ze);\n"
    "    else if (u_fog0.x == 6) ze = exp2(-8.0 * (1.0 - ze)); else if (u_fog0.x == 7) { ze = 1.0 - ze; ze = exp2(-8.0 * ze * ze); }\n"
    "    int f = min(int(ze * 256.0), 256);\n"
    "    o.rgb = (o.rgb * (256 - f) + u_fogc.rgb * f) >> 8;\n"
    "  }\n"
    "  o_col = vec4(o) / 255.0;\n"
    "  o_src1 = vec4(o_col.a);\n"
    "  if (u_dalpha >= 0) o_col.a = float(u_dalpha) / 255.0;\n"
    "}\n";

static GLuint gpu_shader(GLenum type, const char *src) {
    GLuint s = glCreateShader(type);
    glShaderSource(s, 1, &src, 0);
    glCompileShader(s);
    GLint ok; glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) { char log[4096]; glGetShaderInfoLog(s, sizeof log, 0, log); fprintf(stderr, "[gl] shader error:\n%s\n", log); exit(1); }
    return s;
}


static void ucache_forget(GLuint prog);
static void gprog_locate(GProg *P, int dual) {
    P->dual = dual;
    ucache_forget(P->prog);
    glUseProgram(P->prog);
#define U(v, n) P->v = glGetUniformLocation(P->prog, n)
    U(vp, "u_vp"); U(zr, "u_zr"); U(efb, "u_efb"); U(nst, "u_nst"); U(s0, "u_s0"); U(s1, "u_s1");
    U(kon, "u_kon"); U(creg, "u_creg"); U(atest, "u_atest"); U(fog0, "u_fog0"); U(fog1, "u_fog1");
    U(fogc, "u_fogc"); U(tex, "u_tex"); U(ztex, "u_ztex"); U(dalpha, "u_dalpha"); U(zfrz, "u_zfrz");
    U(fogr, "u_fogr"); U(fogk, "u_fogk");
    U(ind, "u_ind"); U(iref, "u_iref"); U(imtx, "u_imtx"); U(isz, "u_isz"); U(tsz, "u_tsz"); U(tscl, "u_tscl");
#undef U
    glUniform1i(glGetUniformLocation(P->prog, "u_xf"), 8);
    GLint units[8] = {0, 1, 2, 3, 4, 5, 6, 7};
    glUniform1iv(P->tex, 8, units);
}
static char *gpu_fs_base[2];
static void spec_init(void);
static int gl_has_ext(const char *name) {
    GLint n = 0; glGetIntegerv(GL_NUM_EXTENSIONS, &n);
    for (GLint i = 0; i < n; i++) { const char *x = (const char *)glGetStringi(GL_EXTENSIONS, (GLuint)i); if (x && !strcmp(x, name)) return 1; }
    return 0;
}
static void gpu_init(void) {
    VK_HOOK(vkr_init(); return);
    if (getenv("GPU_SCALE")) gpu_scale = !strcmp(getenv("GPU_SCALE"), "auto") ? as_start(0)
                                       : atoi(getenv("GPU_SCALE")) < 1 ? 1 : atoi(getenv("GPU_SCALE"));

    char *fs1 = strdup(gpu_fs), *fs2 = strdup(gpu_fs);



    if (getenv("GPU_EDGE_NUDGE")) for (int k = 0; k < 2; k++) {
        char *q = strstr(k ? fs2 : fs1, "EDGE_NUDGE = 0.000000");
        if (q) { char num[16]; snprintf(num, sizeof num, "%8.6f", atof(getenv("GPU_EDGE_NUDGE"))); memcpy(q + 13, num, 8); }
    }
    { const char *cut[2] = {"layout(location = 0, index = 1) out vec4 o_src1;", "o_src1 = vec4(o_col.a);"};
      for (int k = 0; k < 2; k++) { char *q = strstr(fs1, cut[k]); if (!q) { fprintf(stderr, "[gl] shader variant: '%s' not found\n", cut[k]); exit(1); }
                                    memset(q, ' ', strlen(cut[k])); } }
    {

        const char *e = getenv("GPU_NEARCLIP"); gpu_nearclip = !(e && atoi(e) == 0);
        if (!gpu_nearclip) {
            char *v = strdup(gpu_vs);
            const char *cut[2] = {"out float gl_ClipDistance[1];", "gl_ClipDistance[0] = c.z + cw;"};
            for (int k = 0; k < 2; k++) { char *q = strstr(v, cut[k]); if (q) memset(q, ' ', strlen(cut[k])); }
            gpu_vs = v;
        }
    }
    if (vc_want() == 2 && !strstr(gpu_vs, "a_snap")) {

        char *v = vc_shader(gpu_vs);
        if (v) gpu_vs = v; else { fprintf(stderr, "[gl] vertex cache: the vertex shader changed - off\n"); vc_on = 0; }
    }
    for (int pv = 0; pv < 2; pv++) {
    GP = &gprog[pv];
        gpu_prog = glCreateProgram();
        glAttachShader(gpu_prog, gpu_shader(GL_VERTEX_SHADER, gpu_vs));
        glAttachShader(gpu_prog, gpu_shader(GL_FRAGMENT_SHADER, pv ? fs2 : fs1));
        glLinkProgram(gpu_prog);
        GLint ok; glGetProgramiv(gpu_prog, GL_LINK_STATUS, &ok);
        if (!ok) { char log[4096]; glGetProgramInfoLog(gpu_prog, sizeof log, 0, log); fprintf(stderr, "[gl] link error:\n%s\n", log); exit(1); }
        gprog_locate(GP, pv);
    }
    GP = &gprog[0]; glUseProgram(gpu_prog);
    gpu_fs_base[0] = fs1; gpu_fs_base[1] = fs2;
    spec_init();
    glGenVertexArrays(1, &gpu_vao); glBindVertexArray(gpu_vao);
    glGenBuffers(1, &gpu_vbo); glBindBuffer(GL_ARRAY_BUFFER, gpu_vbo);
    const int stride = GPU_VW * 4;
    for (int i = 0; i < 8; i++) {
        glEnableVertexAttribArray(i);
        glVertexAttribPointer(i, 4, GL_FLOAT, GL_FALSE, stride, (void *)(intptr_t)(i * 16));
    }
    glEnableVertexAttribArray(8);
    glVertexAttribIPointer(8, 4, GL_UNSIGNED_INT, stride, (void *)(intptr_t)128);
    { const char *e = getenv("GLSAFE"); gpu_glsafe = !(e && atoi(e) == 0); }
    glGenBuffers(1, &gpu_xbo); glBindBuffer(GL_TEXTURE_BUFFER, gpu_xbo);
    { const char *e = getenv("XRING_SLOTS"); xring_slots = e && atoi(e) >= GPU_SCAP ? (u32)atoi(e) : 8192; }






    int persist_try = 0;
    {
        GLint mj = 0, mn = 0; glGetIntegerv(GL_MAJOR_VERSION, &mj); glGetIntegerv(GL_MINOR_VERSION, &mn);
        const char *fk = getenv("GL_FAKE_CAPS"); int fake = fk && *fk, ver = fake ? atoi(fk) : mj * 10 + mn;
        int bs = fn_glBufferStorage && (ver >= 44 || (!fake && gl_has_ext("GL_ARB_buffer_storage")));
        int mb = fn_glBindTextures && (ver >= 44 || (!fake && gl_has_ext("GL_ARB_multi_bind")));
        const char *m = getenv("GLMULTIBIND"), *r = getenv("GLRING"), *pe = getenv("GLPERSIST");
        gpu_multibind = mb && !(m && *m && atoi(m) == 0);
        int want_p = bs && !(pe && *pe && atoi(pe) == 0);
        gpu_ring = r && *r ? atoi(r) == 1 : want_p;
        persist_try = gpu_ring && want_p;
        fprintf(stderr, "[gl] upload: %s (GL %d.%d%s; buffer storage %s, multi-bind %s)\n",
                persist_try ? "persistent streams" : gpu_ring ? "mapped ring (GLRING=1)" : "per-batch buffers (no buffer storage)",
                mj, mn, fake ? ", faked" : "", bs ? "yes" : "no", gpu_multibind ? "yes" : "no");
    }
    glBufferData(GL_TEXTURE_BUFFER, (gpu_ring_on() ? xring_slots : gpu_glsafe ? GPU_SCAP : 1) * XSNAP * 4, 0, GL_STREAM_DRAW);
    glGenTextures(1, &gpu_xtex); glActiveTexture(GL_TEXTURE8); glBindTexture(GL_TEXTURE_BUFFER, gpu_xtex);
    glTexBuffer(GL_TEXTURE_BUFFER, GL_R32UI, gpu_xbo); glActiveTexture(GL_TEXTURE0);
    {
        if (persist_try) {
            GLuint vb2, ib2, xb2; glGenBuffers(1, &vb2); glGenBuffers(1, &ib2); glGenBuffers(1, &xb2);
            int small = getenv("GLRING_SMALL") && atoi(getenv("GLRING_SMALL"));
            int ok = pstream_init(&ps_v, GL_ARRAY_BUFFER, vb2, small ? 2u << 20 : 64u << 20)
                     && pstream_init(&ps_i, GL_ELEMENT_ARRAY_BUFFER, ib2, small ? 1u << 19 : 16u << 20)
                     && pstream_init(&ps_x, GL_TEXTURE_BUFFER, xb2, xring_slots * XSNAP * 4);
            if (ok) {
                gpu_vbo = vb2; gpu_ibo = ib2; gpu_xbo = xb2; gpu_persist = 1;
                glBindBuffer(GL_ARRAY_BUFFER, gpu_vbo);
                for (int i = 0; i < 8; i++) glVertexAttribPointer(i, 4, GL_FLOAT, GL_FALSE, stride, (void *)(intptr_t)(i * 16));
                glVertexAttribIPointer(8, 4, GL_UNSIGNED_INT, stride, (void *)(intptr_t)128);
                glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, gpu_ibo);
                glActiveTexture(GL_TEXTURE8); glBindTexture(GL_TEXTURE_BUFFER, gpu_xtex);
                glTexBuffer(GL_TEXTURE_BUFFER, GL_R32UI, gpu_xbo); glActiveTexture(GL_TEXTURE0);
            }
            if (!ok) { gpu_ring = 0; fprintf(stderr, "[gl] upload: buffer storage refused - per-batch buffers\n"); }
        }
    }
    vc_gl_init();
    if (getenv("GPU_XFORM") && atoi(getenv("GPU_XFORM")) == 0) gpu_xform = 0;
    if (getenv("NOLIGHT")) gpu_xform = 0;

    int W = EFB_W * gpu_scale, H = EFB_H * gpu_scale;
    glGenTextures(1, &gpu_color); glBindTexture(GL_TEXTURE_2D, gpu_color);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, W, H, 0, GL_RGBA, GL_UNSIGNED_BYTE, 0);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);

    glGenTextures(1, &gpu_depth); glBindTexture(GL_TEXTURE_2D, gpu_depth);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_DEPTH_COMPONENT32F, W, H, 0, GL_DEPTH_COMPONENT, GL_FLOAT, 0);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glGenFramebuffers(1, &gpu_fbo); glBindFramebuffer(GL_FRAMEBUFFER, gpu_fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, gpu_color, 0);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_TEXTURE_2D, gpu_depth, 0);
    if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) { fprintf(stderr, "[gl] FBO incomplete\n"); exit(1); }
    glViewport(0, 0, W, H);
    glClearColor(0, 0, 0, 0); glClearDepth(1.0); glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1); glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glFrontFace(GL_CW);



    if (getenv("GPU_NODRAW")) { glEnable(0x8C89  ); fprintf(stderr, "[gl] GPU_NODRAW: rasterization discarded (profiling)\n"); }
    fprintf(stderr, "[gl] GPU renderer ready, internal resolution %dx%d, vertex transform+lighting on the %s\n", W, H, gpu_xform ? "GPU" : "CPU (GPU_XFORM=0)");
}


static GLenum gpu_blend_factor(int f, int is_dst) {
    switch (f) {
    case 0: return GL_ZERO; case 1: return GL_ONE;
    case 2: return is_dst ? GL_SRC_COLOR : GL_DST_COLOR;
    case 3: return is_dst ? GL_ONE_MINUS_SRC_COLOR : GL_ONE_MINUS_DST_COLOR;

    case 4: return GP->dual ? GL_SRC1_ALPHA : GL_SRC_ALPHA;
    case 5: return GP->dual ? GL_ONE_MINUS_SRC1_ALPHA : GL_ONE_MINUS_SRC_ALPHA;
    case 6: return GL_DST_ALPHA; default: return GL_ONE_MINUS_DST_ALPHA;
    }
}
static const GLenum gpu_zfunc[8] = {GL_NEVER, GL_LESS, GL_EQUAL, GL_LEQUAL, GL_GREATER, GL_NOTEQUAL, GL_GEQUAL, GL_ALWAYS};





const u8 *hdtex_data(int id, int *w, int *h, int *codec, int *levels);
void hdtex_release(int id);
extern unsigned long long g_hd_dropped;
static int gpu_upload_hd(TexEnt *tx) {
    static int s3tc = -1;
    if (s3tc < 0) {
        GLint n = 0; s3tc = 0; glGetIntegerv(GL_NUM_EXTENSIONS, &n);
        for (GLint i = 0; i < n; i++) { const char *e = (const char *)glGetStringi(GL_EXTENSIONS, (GLuint)i);
            if (e && (!strcmp(e, "GL_EXT_texture_compression_s3tc") || !strcmp(e, "GL_NV_texture_compression_s3tc"))) s3tc = 1; }
        if (!s3tc) fprintf(stderr, "[hdtex] this graphics driver has no DXT (S3TC) textures - HD textures off\n");
    }
    if (!s3tc) return 0;
    static int bptc = -1;
    if (bptc < 0) {
        GLint n = 0, maj = 3, min = 3; bptc = 0; glGetIntegerv(GL_NUM_EXTENSIONS, &n);
        glGetIntegerv(0x821B, &maj); glGetIntegerv(0x821C, &min);
        if (maj > 4 || (maj == 4 && min >= 2)) bptc = 1;
        for (GLint i = 0; i < n && !bptc; i++) { const char *e = (const char *)glGetStringi(GL_EXTENSIONS, (GLuint)i);
            if (e && !strcmp(e, "GL_ARB_texture_compression_bptc")) bptc = 1; }
    }
    int w, h, codec, levels;
    const u8 *d = hdtex_data(tx->hd, &w, &h, &codec, &levels);
    if (!d) return 0;

    GLenum f = codec == 1 ? GL_COMPRESSED_RGB_S3TC_DXT1_EXT : codec == 2 ? 0x83F2 : codec == 3 ? GL_COMPRESSED_RGBA_S3TC_DXT5_EXT
             : codec == 4 ? 0x83F1 : codec == 7 && bptc ? 0x8E8C : 0;
    if (!f) {
        static int told;
        if (codec == 7 && !told++) fprintf(stderr, "[hdtex] this graphics driver has no BC7 textures (OpenGL 4.2) - textures prepared at Best quality "
                                               "show as the original; choose Standard in the HD textures section, or the Vulkan renderer\n");
        hdtex_release(tx->hd); return 0;
    }
    int bs = codec == 1 || codec == 4 ? 8 : 16;
    u64 need = 0;
    { int lw = w, lh = h; for (int l = 0; l < levels; l++) { need += (u64)((lw + 3) / 4) * ((lh + 3) / 4) * bs; lw = lw > 1 ? lw / 2 : 1; lh = lh > 1 ? lh / 2 : 1; } }
    static u64 budget; if (!budget) { const char *e = getenv("HDTEX_MB"); budget = (u64)(e && atoi(e) > 0 ? atoi(e) : 1024) << 20; }
    while (g_hd_vram + need > budget) {
        TexEnt *v = 0;
        for (int i = 0; i < ntex_cached; i++) { TexEnt *c = &texcache[i]; if (c->hdbytes && c != tx && c->used < frame_no && (!v || c->used < v->used)) v = c; }
        if (!v) break;
        TEX_GL_FREE(v); g_hd_dropped++;
    }
    const u8 *p = d;
    for (int l = 0, lw = w, lh = h; l < levels; l++) {
        GLsizei sz = (GLsizei)(((lw + 3) / 4) * ((lh + 3) / 4) * bs);
        PROF_DO(PH_GLTEX, glCompressedTexImage2D(GL_TEXTURE_2D, l, f, lw, lh, 0, sz, p));
        p += sz; lw = lw > 1 ? lw / 2 : 1; lh = lh > 1 ? lh / 2 : 1;
    }
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, levels - 1);
    hdtex_release(tx->hd);
    tx->hdbytes = (u32)need; g_hd_vram += need;
    return 1;
}


static GLint gl_min_filter(const TexEnt *tx, u32 mode) {
    GLint f = (mode >> 4) & 1 ? GL_LINEAR : GL_NEAREST;
    if (tx->hdbytes) return f == GL_LINEAR ? GL_LINEAR_MIPMAP_LINEAR : GL_NEAREST_MIPMAP_LINEAR;
    if (tx->nlev > 1) { int lin = (mode >> 7) & 1, mip = (mode >> 5) & 3;
                        return lin ? (mip == 1 ? GL_LINEAR_MIPMAP_NEAREST : GL_LINEAR_MIPMAP_LINEAR) : (mip == 1 ? GL_NEAREST_MIPMAP_NEAREST : GL_NEAREST_MIPMAP_LINEAR); }
    return f;
}




static int tex_lod_word(const TexEnt *tx, u32 mode0, u32 mode1) {
    if (tx->hdbytes || tx->nlev <= 1) return 0;
    static int force = -2; if (force == -2) { const char *e = getenv("TEXMIPS_FORCE"); force = e ? atoi(e) : -1; }
    if (force >= 0) return 1 | (force * 16) << 16 | (force * 16) << 24;
    return 1 | (int)((mode0 >> 9) & 0xFF) << 8 | (int)(mode1 & 0xFFFF) << 16;
}
static void gl_set_lod(TexEnt *tx, int lw) {
    if (tx->glp[4] == lw) return;
    tx->glp[4] = lw;
    if (!lw) return;
    float bias = (float)(signed char)((lw >> 8) & 0xFF) / 32.0f, mn = (float)((lw >> 16) & 0xFF) / 16.0f, mx = (float)((lw >> 24) & 0xFF) / 16.0f;
    glTexParameterf(GL_TEXTURE_2D, 0x8501, bias);
    glTexParameterf(GL_TEXTURE_2D, 0x813A, mn);
    glTexParameterf(GL_TEXTURE_2D, 0x813B, mx < mn ? mn : mx);
}
int tex_aniso_level(void) { static int a = -1; if (a < 0) { const char *e = getenv("ANISO"); a = e ? atoi(e) : 0; if (a != 2 && a != 4 && a != 8 && a != 16) a = 0; } return a; }
static void gl_set_aniso(const TexEnt *tx) {
    static float amax = -1;
    int a = tex_aniso_level();
    if (!a || !(tx->hdbytes || tx->nlev > 1)) return;
    if (amax < 0) {
        GLint n = 0; amax = 0; glGetIntegerv(GL_NUM_EXTENSIONS, &n);
        for (GLint i = 0; i < n; i++) { const char *e = (const char *)glGetStringi(GL_EXTENSIONS, (GLuint)i);
            if (e && (!strcmp(e, "GL_EXT_texture_filter_anisotropic") || !strcmp(e, "GL_ARB_texture_filter_anisotropic"))) { glGetFloatv(0x84FF, &amax); break; } }
        fprintf(stderr, amax > 1 ? "[gl] sharper textures at an angle: anisotropic filtering %dx (driver maximum %.0fx)\n"
                                 : "[gl] sharper textures at an angle: this driver has no anisotropic filtering - off (%d, %.0f)\n", a, amax);
    }
    if (amax > 1) glTexParameterf(GL_TEXTURE_2D, 0x84FE, a < amax ? (float)a : amax);
}
static int gl_unit_tex[8] = {-1, -1, -1, -1, -1, -1, -1, -1};
static int gl_active_unit = -1;
static void gpu_bind_texture(int unit, TexEnt *tx, int map) {


    if (!tx) {
        if (gl_unit_tex[unit] == 0) return;
        glActiveTexture(GL_TEXTURE0 + unit); gl_active_unit = unit;
        glBindTexture(GL_TEXTURE_2D, 0); gl_unit_tex[unit] = 0; return;
    }
    if (tx->gl && gl_unit_tex[unit] == (int)tx->gl) {
        u32 mode0 = g_bp[0x80 + tex_reg_ofs[map]];
        GLint filt0 = (mode0 >> 4) & 1 ? GL_LINEAR : GL_NEAREST;
        static const GLint wrap0[4] = {GL_CLAMP_TO_EDGE, GL_REPEAT, GL_MIRRORED_REPEAT, GL_CLAMP_TO_EDGE};
        if (tx->glp[0] == wrap0[mode0 & 3] && tx->glp[1] == wrap0[(mode0 >> 2) & 3] && tx->glp[2] == filt0 && tx->glp[3] == gl_min_filter(tx, mode0)
            && tx->glp[4] == tex_lod_word(tx, mode0, g_bp[0x84 + tex_reg_ofs[map]])) return;
    }
    if (tx->gl && gpu_multibind) {
        u32 m1 = g_bp[0x80 + tex_reg_ofs[map]];
        static const GLint wr1[4] = {GL_CLAMP_TO_EDGE, GL_REPEAT, GL_MIRRORED_REPEAT, GL_CLAMP_TO_EDGE};
        GLint f1 = (m1 >> 4) & 1 ? GL_LINEAR : GL_NEAREST;
        GLint mn1 = gl_min_filter(tx, m1);
        if (tx->glp[0] == wr1[m1 & 3] && tx->glp[1] == wr1[(m1 >> 2) & 3] && tx->glp[2] == f1 && tx->glp[3] == mn1
            && tx->glp[4] == tex_lod_word(tx, m1, g_bp[0x84 + tex_reg_ofs[map]])) {
            glBindTextures((GLuint)unit, 1, &tx->gl);
            gl_unit_tex[unit] = (int)tx->gl; return;
        }
    }
    if (gl_active_unit != unit) { glActiveTexture(GL_TEXTURE0 + unit); gl_active_unit = unit; }
    if (!tx->gl) {
        glGenTextures(1, &tx->gl);
        memset(tx->glp, 0, sizeof tx->glp);
        glBindTexture(GL_TEXTURE_2D, tx->gl);
        if (!(tx->hd && gpu_upload_hd(tx)))
        {   PROF_DO(PH_GLTEX, glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, tx->w, tx->h, 0, GL_RGBA, GL_UNSIGNED_BYTE, tx->rgba));
            if (tx->nlev > 1) {
                const u8 *p = tx->rgba + (size_t)tx->w * tx->h * 4;
                for (int l = 1, lw = tx->w, lh = tx->h; l < tx->nlev; l++) {
                    lw = lw > 1 ? lw / 2 : 1; lh = lh > 1 ? lh / 2 : 1;
                    PROF_DO(PH_GLTEX, glTexImage2D(GL_TEXTURE_2D, l, GL_RGBA8, lw, lh, 0, GL_RGBA, GL_UNSIGNED_BYTE, p));
                    p += (size_t)lw * lh * 4;
                }
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, tx->nlev - 1);
                if (getenv("TEXMIPS_GEN")) glGenerateMipmap(GL_TEXTURE_2D);
            }
        }
        gl_set_aniso(tx);
        ff.tex++; ff.texhd += tx->hdbytes != 0; ff.mb += (tx->hdbytes ? tx->hdbytes : (double)tx->w * tx->h * 4) / 1048576.0;
        if (tx->w * tx->h > ff.maxw * ff.maxh) { ff.maxw = tx->w; ff.maxh = tx->h; }
    } else glBindTexture(GL_TEXTURE_2D, tx->gl);
    gl_unit_tex[unit] = (int)tx->gl;
    u32 mode = g_bp[0x80 + tex_reg_ofs[map]];
    static const GLint wrapm[4] = {GL_CLAMP_TO_EDGE, GL_REPEAT, GL_MIRRORED_REPEAT, GL_CLAMP_TO_EDGE};
    GLint filt = (mode >> 4) & 1 ? GL_LINEAR : GL_NEAREST;

    GLint want[4] = {wrapm[mode & 3], wrapm[(mode >> 2) & 3], filt, gl_min_filter(tx, mode)};

    static const GLenum pn[4] = {GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T, GL_TEXTURE_MAG_FILTER, GL_TEXTURE_MIN_FILTER};
    static int nocache = -1; if (nocache < 0) nocache = getenv("TEXPARAM_CACHE") && !atoi(getenv("TEXPARAM_CACHE"));
    for (int i = 0; i < 4; i++)
        if (nocache || tx->glp[i] != want[i]) { glTexParameteri(GL_TEXTURE_2D, pn[i], want[i]); tx->glp[i] = want[i]; }
    gl_set_lod(tx, tex_lod_word(tx, mode, g_bp[0x84 + tex_reg_ofs[map]]));
}





typedef struct {
    float vp[4], zr[2];
    int sc[4], cull, zen, zfunc, zwrite, blend, bsub, sf, df, cupd, aupd, dal, lop;
    int nst; GLint s0[64], s1[64], kon[64], creg[16], at[4], f0[4]; float f1[2]; GLint fc[4], zt[4];
    GLint ind[4], iref[16], imtx[24], isz[16], tsz[16];
    float tscl[32];
    float zf[4];
    float fr[4], fk[11];
    struct { const void *tx; u64 hash; u32 key0, mode; } tex[8];
} GState;
static GState gs_cur;
static int gs_valid;
unsigned long long g_gpu_draws, g_gpu_prims, g_state_skips, g_gpu_snaps;
static void gpu_flush_batch(void);
static void gpu_invalidate_state(void) { gpu_flush_batch(); gs_valid = 0; }

static unsigned spec_gl_touched;
#include "render_spec.inc"







static void ff_note_state(const GState *g) {
    if (!ff_seen((u64)GP->prog << 40 | 0xFFull << 32)) ff.prog++;
    u32 st = (u32)g->blend | g->bsub << 1 | (g->sf & 7) << 2 | (g->df & 7) << 5 | g->zen << 8 | (g->zfunc & 7) << 9 |
             g->zwrite << 12 | g->cupd << 13 | g->aupd << 14 | (g->dal >= 0) << 15 | (g->cull & 3) << 16 | (u32)GP->dual << 18;
    if (!ff_seen((u64)GP->prog << 40 | (u64)st << 2 | 2)) ff.combo++;
}









static GLuint gl_last_prog;




#define UC_N 2048
typedef struct { GLuint prog; int valid, ind_ok, fk_ok; GState u; } UCache;
static UCache *ucache;
static UCache *ucache_get(GLuint prog, int add) {
    if (!ucache) { if (!add) return 0; ucache = calloc(UC_N, sizeof *ucache); if (!ucache) return 0; }
    for (unsigned i = 0, h = prog * 2654435761u % UC_N; i < 64; i++, h = (h + 1) % UC_N) {
        if (ucache[h].prog == prog) return &ucache[h];
        if (!ucache[h].prog) { if (!add) return 0; ucache[h].prog = prog; ucache[h].valid = ucache[h].ind_ok = ucache[h].fk_ok = 0; return &ucache[h]; }
    }
    return 0;
}
static void ucache_forget(GLuint prog) { UCache *e = ucache_get(prog, 0); if (e) e->valid = e->ind_ok = e->fk_ok = 0; }
unsigned long long g_uc_skips;
static void gl_units_unbind(unsigned id) { for (int i = 0; i < 8; i++) if (gl_unit_tex[i] == (int)id) gl_unit_tex[i] = 0; }
static void gl_units_forget(void) { for (int i = 0; i < 8; i++) gl_unit_tex[i] = -1; gl_active_unit = -1; }
static void vkr_apply_state(const GState *g);
static void gpu_apply_state(const GState *g) {
    VK_HOOK(vkr_apply_state(g); return);
    int S = gpu_scale;
    static int diff_on = -1; if (diff_on < 0) diff_on = !(getenv("GL_DIFF") && !atoi(getenv("GL_DIFF")));
    static int last_S;
    unsigned touched = spec_gl_touched;
    GP = spec_pick(g);

    int full = !diff_on || !gs_valid || touched != spec_gl_touched || last_S != S;
    const GState *P = full ? NULL : &gs_cur;
    if (full) gl_units_forget();
    UCache *UC = diff_on ? ucache_get(GP->prog, 1) : 0;
    const GState *PU = UC && UC->valid ? &UC->u : NULL;
    if (PU && (full || GP->prog != gl_last_prog)) g_uc_skips++;
    if (GP->dual) g_gpu_dual_states++;

    ff_note_state(g);
    if (full) {
        glBindFramebuffer(GL_FRAMEBUFFER, gpu_fbo);
        glViewport(0, 0, EFB_W * S, EFB_H * S);
        last_S = S;
        if (gpu_nearclip) glEnable(GL_CLIP_DISTANCE0);
    }
    if (full || GP->prog != gl_last_prog) { glUseProgram(gpu_prog); gl_last_prog = GP->prog; }
    if (full) { glBindVertexArray(gpu_vao); glBindBuffer(GL_ARRAY_BUFFER, gpu_vbo); }
    #define CH(f) (!P || memcmp(&P->f, &g->f, sizeof g->f))
    #define CU(f) (!PU || memcmp(&PU->f, &g->f, sizeof g->f))
    if (CU(vp)) glUniform4f(u_vp, g->vp[0], g->vp[1], g->vp[2], g->vp[3]);
    if (CU(zr)) glUniform2f(u_zr, g->zr[0], g->zr[1]);
    if (!PU) glUniform2f(u_efb, EFB_W, EFB_H);
    if (full) glEnable(GL_SCISSOR_TEST);
    if (CH(sc)) glScissor(g->sc[0], g->sc[1], g->sc[2], g->sc[3]);


    if (CH(cull)) {
        if (!P || !P->cull != !g->cull) { if (g->cull) glEnable(GL_CULL_FACE); else glDisable(GL_CULL_FACE); }
        if (g->cull) glCullFace(g->cull == 1 ? GL_BACK : g->cull == 2 ? GL_FRONT : GL_FRONT_AND_BACK);
    }
    if (CH(zen) || CH(zfunc) || CH(zwrite)) {
        if (!P || P->zen != g->zen) { if (g->zen) glEnable(GL_DEPTH_TEST); else glDisable(GL_DEPTH_TEST); }
        if (g->zen && (!P || !P->zen || P->zfunc != g->zfunc)) glDepthFunc(gpu_zfunc[g->zfunc]);
        int m_new = g->zen && g->zwrite, m_old = P ? P->zen && P->zwrite : -1;
        if (m_new != m_old) glDepthMask(m_new ? GL_TRUE : GL_FALSE);
    }
    if (CH(blend) || CH(bsub) || CH(sf) || CH(df) || CH(dal)) {
        if (!P || P->blend != g->blend) { if (g->blend) glEnable(GL_BLEND); else glDisable(GL_BLEND); }
        if (g->blend) {

            GLenum asrc = g->dal >= 0 ? GL_ONE : (g->bsub ? GL_ONE : gpu_blend_factor(g->sf, 0));
            GLenum adst = g->dal >= 0 ? GL_ZERO : (g->bsub ? GL_ONE : gpu_blend_factor(g->df, 1));
            if (g->bsub) { glBlendEquationSeparate(GL_FUNC_REVERSE_SUBTRACT, g->dal >= 0 ? GL_FUNC_ADD : GL_FUNC_REVERSE_SUBTRACT); glBlendFuncSeparate(GL_ONE, GL_ONE, asrc, adst); }
            else { glBlendEquation(GL_FUNC_ADD); glBlendFuncSeparate(gpu_blend_factor(g->sf, 0), gpu_blend_factor(g->df, 1), asrc, adst); }
        }
    }
    if (CU(dal)) glUniform1i(u_dalpha, g->dal);
    if (CH(cupd) || CH(aupd)) glColorMask(g->cupd, g->cupd, g->cupd, g->aupd);
    int stn = !PU || PU->nst != g->nst;
    if (stn) glUniform1i(u_nst, g->nst);
    size_t sb = (size_t)g->nst * 4 * sizeof(GLint);
    if (stn || memcmp(PU->s0, g->s0, sb)) glUniform4iv(u_s0, g->nst, g->s0);
    if (stn || memcmp(PU->s1, g->s1, sb)) glUniform4iv(u_s1, g->nst, g->s1);
    if (stn || memcmp(PU->kon, g->kon, sb)) glUniform4iv(u_kon, g->nst, g->kon);
    if (CU(creg)) glUniform4iv(u_creg, 4, g->creg);
    if (CU(ind)) glUniform4iv(u_ind, 1, g->ind);
    int ind_up = g->ind[0] && (!PU || !UC->ind_ok || CU(ind) || CU(iref) || CU(imtx) || CU(isz) || CU(tsz));
    if (ind_up) {
        glUniform4iv(u_iref, 4, g->iref); glUniform4iv(u_imtx, 6, g->imtx); glUniform4iv(u_isz, 4, g->isz); glUniform4iv(u_tsz, 4, g->tsz);
    }
    if (CU(tscl)) glUniform2fv(u_tscl, 16, g->tscl);
    if (CU(at)) glUniform4iv(u_atest, 1, g->at);
    if (CU(f0)) glUniform4iv(u_fog0, 1, g->f0);
    if (CU(f1)) glUniform2f(u_fog1, g->f1[0], g->f1[1]);
    if (CU(fc)) glUniform4iv(u_fogc, 1, g->fc);
    if (CU(zt)) glUniform4iv(u_ztex, 1, g->zt);
    if (CU(zf)) glUniform4f(u_zfrz, g->zf[0], g->zf[1], g->zf[2], g->zf[3]);
    if (CU(fr)) glUniform4f(u_fogr, g->fr[0], g->fr[1], g->fr[2], g->fr[3]);
    int fk_up = g->fr[0] != 0 && (!PU || !UC->fk_ok || CU(fr) || CU(fk));
    if (fk_up) glUniform1fv(u_fogk, 11, g->fk);
    if (UC) {
        GState keep = UC->u;
        UC->u = *g;
        if (!ind_up) { memcpy(UC->u.iref, keep.iref, sizeof keep.iref); memcpy(UC->u.imtx, keep.imtx, sizeof keep.imtx);
                       memcpy(UC->u.isz, keep.isz, sizeof keep.isz); memcpy(UC->u.tsz, keep.tsz, sizeof keep.tsz); }
        else UC->ind_ok = 1;
        if (!fk_up) memcpy(UC->u.fk, keep.fk, sizeof keep.fk); else UC->fk_ok = 1;
        if (!UC->valid) { UC->valid = 1; }
    }
    #undef CU
    #undef CH
    for (int m = 0; m < 8; m++) gpu_bind_texture(m, T.samp[m].tx, m);
}




static void gstate_build(GState *gp) {
    int S = gpu_scale;
    GState g;
    memset(&g, 0, sizeof g);

    float wd = f32x(g_xf[0x101A]), ht = f32x(g_xf[0x101B]), zr = f32x(g_xf[0x101C]);
    float xo = f32x(g_xf[0x101D]), yo = f32x(g_xf[0x101E]), fz = f32x(g_xf[0x101F]);
    int sofs_x = (int)(g_bp[0x59] & 0x3FF) * 2 - 342, sofs_y = (int)((g_bp[0x59] >> 10) & 0x3FF) * 2 - 342;
    g.vp[0] = wd; g.vp[1] = ht; g.vp[2] = xo - 342 - sofs_x; g.vp[3] = yo - 342 - sofs_y;
    g.zr[0] = zr / 16777215.f; g.zr[1] = fz / 16777215.f;

    int sx0, sy0, sx1, sy1; scissor_efb(&sx0, &sy0, &sx1, &sy1);
    sx0 = clampi(sx0, 0, EFB_W); sy0 = clampi(sy0, 0, EFB_H); sx1 = clampi(sx1, -1, EFB_W - 1); sy1 = clampi(sy1, -1, EFB_H - 1);
    g.sc[0] = sx0 * S; g.sc[1] = (EFB_H - 1 - sy1) * S;
    g.sc[2] = (sx1 - sx0 + 1 > 0 ? sx1 - sx0 + 1 : 0) * S; g.sc[3] = (sy1 - sy0 + 1 > 0 ? sy1 - sy0 + 1 : 0) * S;
    g.cull = (g_bp[0x00] >> 14) & 3;
    g.zen = T.zen; g.zfunc = T.zfunc; g.zwrite = T.zwrite;
    g.blend = T.blend; g.bsub = T.bsub; g.sf = T.sf; g.df = T.df;
    if (!g.blend) g.bsub = g.sf = g.df = 0;
    if (!g.zen) g.zfunc = g.zwrite = 0;
    g.cupd = T.cupd; g.aupd = T.aupd; g.lop = T.lop;
    g.dal = (g_bp[0x42] >> 8) & 1 ? (int)(g_bp[0x42] & 0xFF) : -1;

    g.nst = T.nstages;
    for (int st = 0; st < T.nstages; st++) {
        const Stage *P = &T.st[st];
        g.s0[st * 4 + 0] = P->csel[0] | P->csel[1] << 4 | P->csel[2] << 8 | P->csel[3] << 12;
        g.s0[st * 4 + 1] = P->asel[0] | P->asel[1] << 3 | P->asel[2] << 6 | P->asel[3] << 9;
        g.s0[st * 4 + 2] = P->map | P->coord << 3 | (P->tex_en && T.samp[P->map].tx) << 6 | P->ras_en << 7 | (P->chan & 1) << 8;
        g.s0[st * 4 + 3] = P->sw_r[0] | P->sw_r[1] << 2 | P->sw_r[2] << 4 | P->sw_r[3] << 6 |
                         (P->sw_t[0] | P->sw_t[1] << 2 | P->sw_t[2] << 4 | P->sw_t[3] << 6) << 8;
        for (int k = 0; k < 2; k++)
            g.s1[st * 4 + k] = P->bias[k] | P->sub[k] << 2 | P->clamp[k] << 3 | P->scale[k] << 4 | P->dest[k] << 6;
        g.s1[st * 4 + 2] = T.ind_any ? (GLint)T.icmd[st] : 0;
        g.s1[st * 4 + 3] = (P->chan == 5 || P->chan == 6) ? P->chan : 0;
        for (int k = 0; k < 4; k++) g.kon[st * 4 + k] = P->konst[k];
    }
    for (int st = 0; st < 16; st++) { g.tscl[2 * st] = st < T.nstages ? T.st[st].tscl[0] : 1.0f; g.tscl[2 * st + 1] = st < T.nstages ? T.st[st].tscl[1] : 1.0f; }
    for (int r = 0; r < 4; r++) for (int k = 0; k < 4; k++) g.creg[r * 4 + k] = T.creg0[r][k];
    if (T.ind_any) {
        g.ind[0] = 1; g.ind[1] = T.nind; g.ind[2] = T.ntexgen;
        for (int m = 0; m < 8; m++) g.ind[3] |= T.samp[m].linear << m;
        for (int i = 0; i < 4; i++) { g.iref[i * 4] = T.iref_map[i]; g.iref[i * 4 + 1] = T.iref_coord[i]; g.iref[i * 4 + 2] = T.iss[i]; g.iref[i * 4 + 3] = T.its[i]; }
        for (int m = 0; m < 3; m++) for (int r = 0; r < 2; r++) {
            for (int k = 0; k < 3; k++) g.imtx[(2 * m + r) * 4 + k] = T.imtx[m][r][k];
            g.imtx[(2 * m + r) * 4 + 3] = T.ishift[m];
        }
        for (int i = 0; i < 8; i++) {
            g.isz[i * 2] = T.su_w[i]; g.isz[i * 2 + 1] = T.su_h[i];
            g.tsz[i * 2] = T.samp[i].tx ? T.samp[i].tx->w : 1; g.tsz[i * 2 + 1] = T.samp[i].tx ? T.samp[i].tx->h : 1;
        }
    }
    g.at[0] = T.r0; g.at[1] = T.r1; g.at[2] = T.c0 | T.c1 << 3; g.at[3] = T.logic;
    g.f0[0] = T.fog_type; g.f0[1] = T.fog_ortho; g.f0[2] = T.fog_bmag; g.f0[3] = T.fog_bshift;
    g.f1[0] = T.fog_a; g.f1[1] = T.fog_c;
    g.fc[0] = T.fog_col[0]; g.fc[1] = T.fog_col[1]; g.fc[2] = T.fog_col[2];
    if (T.fog_range) { g.fr[0] = 1; g.fr[1] = T.fog_rc; g.fr[2] = (float)S; memcpy(g.fk, T.fog_k, sizeof g.fk); }
    g.zt[0] = T.ztex_op; g.zt[1] = T.ztex_type; g.zt[2] = T.ztex_bias;
    if (T.zfreeze && zslope.valid) {
        g.zf[0] = zslope.dfdx / S; g.zf[1] = -zslope.dfdy / S; g.zf[2] = zslope.f0 + zslope.dfdy * EFB_H; g.zf[3] = 1;
    }
    for (int m = 0; m < 8; m++) {
        const TexEnt *tx = T.samp[m].tx;
        if (!tx) continue;
        g.tex[m].tx = tx; g.tex[m].hash = tx->hash; g.tex[m].key0 = tx->key[0];
        g.tex[m].mode = g_bp[0x80 + tex_reg_ofs[m]] & 0x1F;
    }
    *gp = g;
}
static void gpu_setup_state(void) {
    GState g;
    gstate_build(&g);
    static int nobatch = -1; if (nobatch < 0) nobatch = getenv("NOBATCH") != NULL;
    if (nobatch) { gpu_flush_batch(); gs_valid = 0; }
    if (gs_valid && !memcmp(&g, &gs_cur, sizeof g)) return;
    gpu_flush_batch();
    PROF_DO(PH_GLDRAW, gpu_apply_state(&g));
    gs_cur = g; gs_valid = 1;
}




static u32 gpu_vbuf_mem[GPU_VCAP * GPU_VW];


static u32 *gpu_vbuf = gpu_vbuf_mem; static int gpu_vcap = GPU_VCAP;
static u32 gpu_ibuf[GPU_ICAP];
static u32 gpu_xbuf[GPU_SCAP * XSNAP];
static int gpu_nv, gpu_ni, gpu_ns;






static unsigned gpu_snap_gen, gpu_snap_ws;
static void gpu_reserve(u32 nv, u32 ni) {
    if (gpu_nv + (int)nv > gpu_vcap || gpu_ni + (int)ni > GPU_ICAP || gpu_ns >= GPU_SCAP) gpu_flush_batch();
}

static u32 gpu_snapshot(void) {
    extern unsigned g_xf_gen;
    extern unsigned g_ws_gen;
    if (gpu_persist) {
        if (xring_last >= 0 && gpu_snap_gen == g_xf_gen && gpu_snap_ws == g_ws_gen) { if (!gpu_ns) g_xring_reused++; return (u32)xring_last; }
    } else
    if (gpu_ns && gpu_snap_gen == g_xf_gen && gpu_snap_ws == g_ws_gen) return (gpu_ring_on() ? xring_base : 0) + (u32)gpu_ns - 1;
    if (gpu_ring_on() && !gpu_ns && xring_last >= 0 && gpu_snap_gen == g_xf_gen && gpu_snap_ws == g_ws_gen) {
        g_xring_reused++; return (u32)xring_last;
    }
    u32 *o = &gpu_xbuf[gpu_ns * XSNAP];
    u32 pslot = 0;
    if (gpu_persist) { u32 off = pstream_alloc(&ps_x, XSNAP * 4, XSNAP * 4); pslot = off / (XSNAP * 4); o = (u32 *)(ps_x.map + off); }
    memcpy(o, &g_xf[0x000], 264 * 4);
    memcpy(o + 264, &g_xf[0x400], 104 * 4);
    memcpy(o + 368, &g_xf[0x600], 128 * 4);
    memcpy(o + 496, &g_xf[0x1009], 9 * 4);
    memcpy(o + 505, &g_xf[0x1020], 7 * 4);
    if (render_widescreen()) { float p[6]; render_proj(p); memcpy(o + 505, p, 6 * 4); }
    else if (g_xf[0x1026] == 0) ws_census();
    memcpy(o + 512, &g_xf[0x103F], 9 * 4);
    if (nbt_swap()) for (int n = 0; n < 8; n++) {
        u32 *in = &o[513 + n], src = (*in >> 7) & 31u; if (src == 3 || src == 4) *in = (*in & ~(31u << 7)) | ((7u - src) << 7); }
    static int post_on = -1; if (post_on < 0) post_on = !getenv("POSTTEX") || atoi(getenv("POSTTEX"));
    o[528] = post_on ? g_xf[0x1012] : 0;
    memcpy(o + 529, &g_xf[0x1050], 8 * 4);
    if (o[528] & 1) memcpy(o + 537, &g_xf[0x500], 256 * 4);
    { extern unsigned g_ws_tmask; extern float g_ws_beta[8];
      extern int g_ws_fill; o[800] = g_ws_fill ? 0 : g_ws_tmask; memcpy(o + 801, g_ws_beta, 8 * 4); }
    gpu_snap_gen = g_xf_gen; gpu_snap_ws = g_ws_gen; g_gpu_snaps++;
    if (gpu_persist) { gpu_ns++; xring_last = (int)pslot; return pslot; }
    return (gpu_ring_on() ? xring_base : 0) + (u32)gpu_ns++;
}
static inline void put_f(u32 *o, const float *f, int n) { memcpy(o, f, n * 4); }

static u32 gpu_put_raw(const Vtx *v, u32 snap) {
    u32 *o = &gpu_vbuf[gpu_nv * GPU_VW];
    float pn[8] = {v->pos[0], v->pos[1], v->pos[2], 1, v->nrm[0], v->nrm[1], v->nrm[2], 0};
    put_f(o, pn, 8);
    put_f(o + 8, v->col[0], 4); put_f(o + 12, v->col[1], 4);
    for (int i = 0; i < 8; i++) { put_f(o + 16 + 2 * i, v->tex[i], 2); }
    o[32] = snap;
    o[33] = (u32)(v->pnmtx & 63) | (v->has_nrm ? 64u : 0u);
    if (v->nbt_gpu) {
        float b[6] = {v->nbt[0][0], v->nbt[0][1], v->nbt[0][2], v->nbt[1][0], v->nbt[1][1], v->nbt[1][2]};
        put_f(o + 24, b, 6); o[33] |= 256u;
    }
    o[34] = (u32)(v->texmtx[0] & 255) | (u32)(v->texmtx[1] & 255) << 8 | (u32)(v->texmtx[2] & 255) << 16 | (u32)(v->texmtx[3] & 255) << 24;
    o[35] = (u32)(v->texmtx[4] & 255) | (u32)(v->texmtx[5] & 255) << 8 | (u32)(v->texmtx[6] & 255) << 16 | (u32)(v->texmtx[7] & 255) << 24;
    return (u32)gpu_nv++;
}







typedef struct { u8 kind, attr, mode, fmt, n, cb, dst, reps; u16 size; float sc; u32 base, stride; } VOp;
typedef struct { u32 tmpl[GPU_VW]; u32 lo; int nops, posf, vsize, nmi, nbt; u16 soff[12]; VOp op[12]; } VProg;
static void vprog_init(VProg *P, const VLoad *L) {
    memset(P, 0, sizeof *P);
    float *t = (float *)P->tmpl;
    t[3] = 1;
    for (int k = 8; k < 16; k++) t[k] = 255;
    u32 mi_a = L->mi_a, mi_b = L->mi_b;
    P->tmpl[33] = (mi_a & 63) | (L->nm ? 64u : 0u);
    P->tmpl[34] = ((mi_a >> 6) & 63) | ((mi_a >> 12) & 63) << 8 | ((mi_a >> 18) & 63) << 16 | ((mi_a >> 24) & 63) << 24;
    P->tmpl[35] = (mi_b & 63) | ((mi_b >> 6) & 63) << 8 | ((mi_b >> 12) & 63) << 16 | ((mi_b >> 18) & 63) << 24;
    P->lo = L->lo & 0x1FF;
    P->posf = L->pm && L->pfmt == 4;
    if (L->pm) P->op[P->nops++] = (VOp){0, 0, (u8)L->pm, (u8)L->pfmt, (u8)L->pn, (u8)L->pcb, 0, 1, (u16)(L->pcb * L->pn), L->psc};
    if (vload_nbt_gpu(L)) { P->nbt = P->nops + 1; P->tmpl[33] |= 256u; }
    if (L->nm == 1) P->op[P->nops++] = (VOp){1, 1, 1, (u8)L->nfmt, 3, (u8)L->ncb, 4, 1, (u16)(L->ncb * L->ncnt), L->nsc};
    else if (L->nm) P->op[P->nops++] = (VOp){1, 1, (u8)L->nm, (u8)L->nfmt, 3, (u8)L->ncb, 4, (u8)L->nreps,
                                             (u16)(L->ncb * (L->nreps == 3 ? 3 : L->ncnt)), L->nsc};
    for (int ch = 0; ch < 2; ch++)
        if (L->cm[ch]) P->op[P->nops++] = (VOp){2, (u8)(2 + ch), (u8)L->cm[ch], (u8)L->cfmt[ch], 4, 0, (u8)(8 + 4 * ch), 1, (u16)L->ccb[ch], 0};
    for (int i = 0; i < 8; i++)
        if (L->tm[i]) P->op[P->nops++] = (VOp){3, (u8)(4 + i), (u8)L->tm[i], (u8)L->tfmt[i], (u8)L->tn[i], (u8)L->tcb[i], (u8)(16 + 2 * i), 1,
                                                (u16)(L->tcb[i] * L->tn[i]), L->tsc[i]};

    for (int k = 0; k < P->nops; k++) { P->op[k].base = g_cp[0xA0 + P->op[k].attr] & 0x03FFFFFF; P->op[k].stride = g_cp[0xB0 + P->op[k].attr] & 0xFF; }

    int off = 0;
    for (int i = 0; i < 9; i++) if (P->lo & (1u << i)) off++;
    P->nmi = off;
    for (int k = 0; k < P->nops; k++) {
        P->soff[k] = (u16)off;
        off += P->op[k].mode == 1 ? P->op[k].size : (P->op[k].mode == 2 ? 1 : 2) * P->op[k].reps;
    }
    P->vsize = off;
}


static inline __attribute__((always_inline)) const u8 *vop_ptr(const VOp *v, const u8 **p) {
    if (v->mode == 1) { const u8 *r = *p; *p += v->size; return r; }
    u32 idx;
    if (v->mode == 2) { idx = (*p)[0]; *p += 1; } else { idx = (u32)(*p)[0] << 8 | (*p)[1]; *p += 2; }
    u32 a = 0x80000000u | (v->base + idx * v->stride), off = a & 0x01FFFFFF;
    if (off + v->size <= 0x01800000u) return g_mem + off;
    for (int i = 0; i < v->size && i < 64; i++) idxbuf[i] = (u8)rd8(a + i);
    return idxbuf;
}

static inline __attribute__((always_inline)) void vop_comps(const u8 *q, const VOp *v, float *o) {
    int n = v->n; float sc = v->sc;
    switch (v->fmt) {
    case 0: for (int i = 0; i < n; i++) o[i] = (float)q[i] * sc; break;
    case 1: for (int i = 0; i < n; i++) o[i] = (float)(s8)q[i] * sc; break;
    case 2: for (int i = 0; i < n; i++) o[i] = (float)(u16)(q[2 * i] << 8 | q[2 * i + 1]) * sc; break;
    case 3: for (int i = 0; i < n; i++) o[i] = (float)(s16)(q[2 * i] << 8 | q[2 * i + 1]) * sc; break;
    default: for (int i = 0; i < n; i++) { u32 b = (u32)q[4 * i] << 24 | q[4 * i + 1] << 16 | q[4 * i + 2] << 8 | q[4 * i + 3]; memcpy(&o[i], &b, 4); }
    }
}


static inline int pos_garbage(u32 m) { return m > 0x4B189680u || (m != 0 && m < 0x0DA24260u); }

static inline void vop_nbt(const u8 *q, const VOp *v, u32 *o) {
    VOp w = *v; w.n = 9; float t[9];
    vop_comps(q, &w, t);
    float *of = (float *)o; int sw = nbt_swap() ? 3 : 0;
    for (int i = 0; i < 3; i++) { of[24 + i] = t[3 + ((i + sw) % 6)]; of[27 + i] = t[3 + ((3 + i + sw) % 6)]; }
}
static inline const u8 *gpu_decode_put(const u8 *p, const VProg *P, u32 snap, u32 *slot) {
    u32 *o = &gpu_vbuf[gpu_nv * GPU_VW];
    float *of = (float *)o;
    memcpy(o, P->tmpl, sizeof P->tmpl);
    if (P->lo) {
        u32 lo = P->lo;
        if (lo & 1) o[33] = (o[33] & ~63u) | (*p++ & 63u);
        for (int i = 0; i < 8; i++)
            if (lo & (2 << i)) { u32 *w = &o[34 + (i >> 2)]; int sh = 8 * (i & 3); *w = (*w & ~(255u << sh)) | (u32)*p++ << sh; }
    }
    for (int k = 0; k < P->nops; k++) {
        const VOp *v = &P->op[k];
        const u8 *q = vop_ptr(v, &p);
        if (v->kind == 2) {
            if (v->fmt == 5) { float *c = of + v->dst; c[0] = q[0]; c[1] = q[1]; c[2] = q[2]; c[3] = q[3]; }
            else rd_color(q, v->fmt, of + v->dst);
            continue;
        }
        vop_comps(q, v, of + v->dst);
        if (P->nbt == k + 1) vop_nbt(q, v, o);
        for (int r = 1; r < v->reps; r++) (void)vop_ptr(v, &p);
    }
    if (P->posf) {
        extern unsigned g_pos_comps, g_pos_bad;
        int pn = P->op[0].n;
        for (int i = 0; i < pn; i++) {
            u32 m = o[i] & 0x7FFFFFFFu;
            g_pos_comps++;
            if (pos_garbage(m)) g_pos_bad++;
        }
    }
    o[32] = snap;
    *slot = (u32)gpu_nv++;
    return p;
}




static const u8 *gpu_decode_at(const u8 *p, const VProg *P, u32 snap, u32 n, u32 slot, unsigned *pcomps, unsigned *pbad) {
    const int vs = P->vsize;
    u32 *o0 = &gpu_vbuf[slot * GPU_VW];
    for (u32 i = 0; i < n; i++) { memcpy(o0 + i * GPU_VW, P->tmpl, sizeof P->tmpl); o0[i * GPU_VW + 32] = snap; }
    if (P->lo) {
        for (u32 i = 0; i < n; i++) {
            const u8 *q = p + i * vs; u32 *o = o0 + i * GPU_VW; u32 lo = P->lo;
            if (lo & 1) o[33] = (o[33] & ~63u) | (*q++ & 63u);
            for (int t = 0; t < 8; t++)
                if (lo & (2 << t)) { u32 *w = &o[34 + (t >> 2)]; int sh = 8 * (t & 3); *w = (*w & ~(255u << sh)) | (u32)*q++ << sh; }
        }
    }
    for (int k = 0; k < P->nops; k++) {
        const VOp *v = &P->op[k];
        const u8 *s = p + P->soff[k];
        float *of = (float *)o0 + v->dst;
        if (v->mode >= 2) {
            const u32 base = v->base, stride = v->stride, sz = v->size, i16 = v->mode == 3; const int nc = v->n; const float sc = v->sc;
#define IDX_LOOP(BODY) for (u32 i = 0; i < n; i++, s += vs, of += GPU_VW) { \
                u32 a = 0x80000000u | (base + (i16 ? ((u32)s[0] << 8 | s[1]) : s[0]) * stride), off = a & 0x01FFFFFF; \
                const u8 *q; if (off + sz <= 0x01800000u) q = g_mem + off; else { const u8 *sp = s; q = vop_ptr(v, &sp); } \
                BODY }
            if (v->kind == 2) {
                if (v->fmt == 5) IDX_LOOP(of[0] = q[0]; of[1] = q[1]; of[2] = q[2]; of[3] = q[3];)
                else IDX_LOOP(rd_color(q, v->fmt, of);)
            } else switch (v->fmt) {
            case 0: IDX_LOOP(for (int c = 0; c < nc; c++) of[c] = (float)q[c] * sc;) break;
            case 1: IDX_LOOP(for (int c = 0; c < nc; c++) of[c] = (float)(s8)q[c] * sc;) break;
            case 2: IDX_LOOP(for (int c = 0; c < nc; c++) of[c] = (float)(u16)(q[2 * c] << 8 | q[2 * c + 1]) * sc;) break;
            case 3: IDX_LOOP(for (int c = 0; c < nc; c++) of[c] = (float)(s16)(q[2 * c] << 8 | q[2 * c + 1]) * sc;) break;
            default: IDX_LOOP(for (int c = 0; c < nc; c++) { u32 b = (u32)q[4 * c] << 24 | q[4 * c + 1] << 16 | q[4 * c + 2] << 8 | q[4 * c + 3]; memcpy(&of[c], &b, 4); })
            }
#undef IDX_LOOP
            continue;
        }
        if (v->kind == 2) {
            for (u32 i = 0; i < n; i++, s += vs, of += GPU_VW) rd_color(s, v->fmt, of);
            continue;
        }
        for (u32 i = 0; i < n; i++, s += vs, of += GPU_VW) { const u8 *sp = s, *q = vop_ptr(v, &sp); vop_comps(q, v, of); }
    }
    if (P->nbt) {
        const VOp *v = &P->op[P->nbt - 1];
        const u8 *s = p + P->soff[P->nbt - 1];
        for (u32 i = 0; i < n; i++, s += vs) { const u8 *sp = s, *q = vop_ptr(v, &sp); vop_nbt(q, v, o0 + i * GPU_VW); }
    }
    if (P->posf) {
        int pn = P->op[0].n; unsigned comps = 0, bad = 0;
        for (u32 i = 0; i < n; i++)
            for (int c = 0; c < pn; c++) {
                u32 m = o0[i * GPU_VW + c] & 0x7FFFFFFFu;
                comps++;
                if (pos_garbage(m)) bad++;
            }
        *pcomps += comps; *pbad += bad;
    }
    return p + (size_t)n * vs;
}
static const u8 *gpu_decode_prim(const u8 *p, const VProg *P, u32 snap, u32 n, u32 *first) {
    extern unsigned g_pos_comps, g_pos_bad;
    u32 slot = (u32)gpu_nv;
    p = gpu_decode_at(p, P, snap, n, slot, &g_pos_comps, &g_pos_bad);
    *first = slot;
    gpu_nv += (int)n;
    return p;
}













typedef struct { u32 raw, prog, snap, n, slot, draw, frame, arr; unsigned comps, bad; u8 cont; } VJob;





#define VJ_CAP GPU_VCAP
#define VJ_RAWCAP ((size_t)GPU_VCAP * 160)
#define VJ_PROGCAP 2048
static u8 *vj_raw; static size_t vj_rawn;
static VProg *vj_prog; static int vj_progn; static const VProg *vj_last_src; static unsigned vj_last_gen = ~0u;
static VJob *vj; static int vjn; static u32 vj_verts, vj_woke_at;
int g_vtx_defer_static;
unsigned long long g_vtx_jobs, g_vtx_helper_jobs, g_vtx_resolves, g_vtx_verts, g_vtx_helper_verts, g_vtx_pieces, g_vtx_flush_wakes;
static int vt_threads = -1;
static pthread_mutex_t vt_mx = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t vt_work = PTHREAD_COND_INITIALIZER, vt_done = PTHREAD_COND_INITIALIZER;
static int vq_pub, vq_next, vq_done, vt_sleepers, vt_waiting;
unsigned long long g_vtx_wait_spins, g_vtx_wait_sleeps; double g_vtx_wait_s;
static unsigned vtx_spin_us(void) {
    static int m = -1;
    if (m < 0) { const char *e = getenv("VTX_SPIN_US"); m = e ? atoi(e) : 200; if (m < 0) m = 0; if (m > 5000) m = 5000; }
    return (unsigned)m;
}
static inline void vtx_relax(void) {
#if defined(__x86_64__) || defined(__i386__)
    __builtin_ia32_pause();
#elif defined(__aarch64__)
    __asm__ __volatile__("yield");
#endif
}
static void vj_one(int k) {
    VJob *j = &vj[k];
    gpu_decode_at(vj_raw + j->raw, &vj_prog[j->prog], j->snap, j->n, j->slot, &j->comps, &j->bad);
}
static void *vt_main(void *arg) {
    (void)arg;
    static int dummy_phase; g_prof_phase_p = &dummy_phase;
    pthread_mutex_lock(&vt_mx);
    for (;;) {
        if (vq_next < vq_pub) {
            int k = vq_next, e = k; u32 nv = 0;
            while (e < vq_pub && nv < 256) nv += vj[e++].n;
            vq_next = e;
            pthread_mutex_unlock(&vt_mx);
            {
                static int sl = -1; if (sl < 0) { const char *s = getenv("VTX_TEST_SLOW_US"); sl = s ? atoi(s) : 0; }
                if (sl > 0) { double s0 = perf_now(); while (perf_now() - s0 < sl * 1e-6) vtx_relax(); } }
            for (int i = k; i < e; i++) vj_one(i);
            pthread_mutex_lock(&vt_mx);
            __atomic_add_fetch(&vq_done, e - k, __ATOMIC_RELEASE); g_vtx_helper_jobs += (unsigned long long)(e - k); g_vtx_helper_verts += nv;
            if (vt_waiting && vq_done == vq_pub) pthread_cond_signal(&vt_done);
            continue;
        }
        vt_sleepers++;
        pthread_cond_wait(&vt_work, &vt_mx);
        vt_sleepers--;
    }
    return 0;
}
static int vt_init(void) {
    if (vt_threads >= 0) return vt_threads;
    const char *e = getenv("VTXTHREADS");
    int ncpu = 1;
#ifdef _WIN32
    ncpu = pthread_num_processors_np();
#else
    ncpu = (int)sysconf(_SC_NPROCESSORS_ONLN);
#endif
    vt_threads = e ? atoi(e) : (ncpu >= 6 ? 3 : ncpu >= 4 ? 1 : 0);
    if (vt_threads < 0) vt_threads = 0;
    if (vt_threads > 8) vt_threads = 8;
    if (vt_threads) {
        vj_raw = malloc(VJ_RAWCAP); vj_prog = malloc(VJ_PROGCAP * sizeof *vj_prog); vj = malloc(VJ_CAP * sizeof *vj);
        if (!vj_raw || !vj_prog || !vj) { vt_threads = 0; return 0; }
    }
    for (int i = 1; i <= vt_threads; i++) { pthread_t t; if (pthread_create(&t, 0, vt_main, 0)) { vt_threads = i - 1; break; } }
    if (vt_threads) fprintf(stderr, "[render] vertex decode: GX thread + %d helper thread(s) (VTXTHREADS)\n", vt_threads);
    return vt_threads;
}
static u32 vtx_min(void) {
    static int m = -1;
    if (m < 0) { const char *e = getenv("VTXMIN"); m = e ? atoi(e) : 32; if (m < 1) m = 1; }
    return (u32)m;
}





static u32 vtx_chunk(void) {
    static int m = -1;
    if (m < 0) { const char *e = getenv("VTXCHUNK"); m = e ? atoi(e) : 0; if (m < 0) m = 0; if (m && m < 8) m = 8; }
    return (u32)m;
}
static int gpu_defer_ok(void) {
    int gx_on_worker(void);
    return vt_init() > 0 && (gx_on_worker() || g_vtx_defer_static);
}
void render_vtx_resolve(void);



static int vrs_on = -1; static u64 *vrs_tab[2][2]; static unsigned vrs_cur; static int vrs_frame = -1;
static unsigned long long vrs_v, vrs_full, vrs_stream, vrs_prims, vrs_frames, vrs_bytes;
static inline u64 vrs_mix(u64 h, const u8 *p, size_t n) { for (size_t i = 0; i < n; i++) { h ^= p[i]; h *= 1099511628211ull; } return h; }
static int vrs_has(u64 *T, u64 k) { u32 i = (u32)(k >> 20) & 0x3FFFF; for (int s = 0; s < 64; s++, i = (i + 1) & 0x3FFFF) { if (T[i] == k) return 1; if (!T[i]) return 0; } return 0; }
static void vrs_put(u64 *T, u64 k) { u32 i = (u32)(k >> 20) & 0x3FFFF; for (int s = 0; s < 64; s++, i = (i + 1) & 0x3FFFF) { if (T[i] == k) return; if (!T[i]) { T[i] = k; return; } } }
static void vrs_note(const u8 *p, const VProg *P, u32 n, int frame) {
    if (vrs_on < 0) { const char *e = getenv("VTX_REPEAT_STATS"); vrs_on = e && *e == '1';
        if (vrs_on) for (int a = 0; a < 2; a++) for (int b = 0; b < 2; b++) vrs_tab[a][b] = calloc(1u << 18, 8); }
    if (!vrs_on) return;
    if (frame != vrs_frame) { vrs_frame = frame; vrs_cur ^= 1; memset(vrs_tab[vrs_cur][0], 0, 8u << 18); memset(vrs_tab[vrs_cur][1], 0, 8u << 18); vrs_frames++; }
    size_t bytes = (size_t)n * P->vsize;
    u64 hs = vrs_mix(1469598103934665603ull, p, bytes);
    hs = vrs_mix(hs, (const u8 *)P->op, sizeof P->op[0] * (size_t)P->nops); hs = vrs_mix(hs, (const u8 *)&P->vsize, sizeof P->vsize);
    u64 hf = hs;
    for (int k = 0; k < P->nops; k++) {
        const VOp *v = &P->op[k]; if (v->mode < 2) continue;
        const u8 *s = p + P->soff[k];
        for (u32 i = 0; i < n; i++, s += P->vsize) { const u8 *sp = s, *q = vop_ptr(v, &sp); hf = vrs_mix(hf, q, v->size); }
    }
    hs |= 1; hf |= 1;
    vrs_prims++; vrs_v += n; vrs_bytes += bytes;
    if (vrs_has(vrs_tab[vrs_cur ^ 1][0], hs)) vrs_stream += n;
    if (vrs_has(vrs_tab[vrs_cur ^ 1][1], hf)) vrs_full += n;
    vrs_put(vrs_tab[vrs_cur][0], hs); vrs_put(vrs_tab[vrs_cur][1], hf);
}
void vrs_report(void) {
    if (vrs_on != 1 || !vrs_v) return;
    fprintf(stderr, "[render] vertex repeat (VTX_REPEAT_STATS): %llu frames, %llu primitives, %llu vertices (%.0f a frame, %.1f MB of GPU vertices a frame); "
            "repeating the frame before: %.1f %% exactly (arrays too), %.1f %% by stream + program\n", vrs_frames, vrs_prims, vrs_v,
            (double)vrs_v / (vrs_frames ? vrs_frames : 1), (double)vrs_v * GPU_VW * 4 / (vrs_frames ? vrs_frames : 1) / 1048576.0,
            100.0 * vrs_full / vrs_v, 100.0 * vrs_stream / vrs_v);
}

static const u8 *gpu_defer_prim(const u8 *p, const VProg *P, unsigned gen, u32 snap, u32 n, u32 *first, int draw, int frame) {
    size_t bytes = (size_t)n * P->vsize;
    if (__builtin_expect(vrs_on, 0)) vrs_note(p, P, n, frame);
    u32 ch = vtx_chunk(), pieces = ch && n > ch ? (n + ch - 1) / ch : 1;
    if (vjn + (int)pieces > VJ_CAP || vj_rawn + bytes > VJ_RAWCAP || vj_progn >= VJ_PROGCAP) render_vtx_resolve();
    if (P != vj_last_src || gen != vj_last_gen || !vj_progn) {
        vj_prog[vj_progn++] = *P; vj_last_src = P; vj_last_gen = gen;
    }
    memcpy(vj_raw + vj_rawn, p, bytes);
    for (u32 c = 0, k = 0; c < n; c += (pieces > 1 ? ch : n), k++) {
        u32 m = pieces > 1 ? (n - c < ch ? n - c : ch) : n;
        vj[vjn] = (VJob){(u32)vj_rawn + c * (u32)P->vsize, (u32)(vj_progn - 1), snap, m, (u32)gpu_nv + c, (u32)draw, (u32)frame,
                         g_cp[0xA0] & 0x03FFFFFF, 0, 0, (u8)(k > 0)};
        vjn++;
    }
    if (pieces > 1) g_vtx_pieces += pieces;
    vj_rawn += bytes; vj_verts += n;
    if (vj_verts - vj_woke_at >= 128) {

        pthread_mutex_lock(&vt_mx);
        vq_pub = vjn;
        if (vt_sleepers) pthread_cond_signal(&vt_work);
        pthread_mutex_unlock(&vt_mx);
        vj_woke_at = vj_verts;
    }
    *first = (u32)gpu_nv;
    gpu_nv += (int)n;
    g_vtx_jobs++;
    return p + bytes;
}
void garbage_report(int frame1, int draw, unsigned bad, unsigned comps, u32 arr);

void render_vtx_resolve(void) {
    if (!vjn) return;
    g_vtx_resolves++; g_vtx_verts += vj_verts;
    pthread_mutex_lock(&vt_mx);
    vq_pub = vjn;
    if (vtx_chunk() && vt_sleepers && vq_pub - vq_next >= 2) { g_vtx_flush_wakes++; pthread_cond_broadcast(&vt_work); }
    while (vq_next < vq_pub) {
        int k = vq_next++;
        pthread_mutex_unlock(&vt_mx);
        vj_one(k);
        pthread_mutex_lock(&vt_mx);
        __atomic_add_fetch(&vq_done, 1, __ATOMIC_RELEASE);
    }
    if (vq_done < vq_pub) {




        double w0 = perf_now(); int pub = vq_pub; unsigned us = vtx_spin_us();
        if (us) {
            pthread_mutex_unlock(&vt_mx);
            for (unsigned i = 1; __atomic_load_n(&vq_done, __ATOMIC_ACQUIRE) < pub; i++) {
                vtx_relax();
                if (!(i & 63) && perf_now() - w0 > us * 1e-6) break;
            }
            pthread_mutex_lock(&vt_mx);
        }
        if (vq_done < vq_pub) {
            g_vtx_wait_sleeps++;
            vt_waiting = 1;
            while (vq_done < vq_pub) pthread_cond_wait(&vt_done, &vt_mx);
            vt_waiting = 0;
        } else g_vtx_wait_spins++;
        g_vtx_wait_s += perf_now() - w0;
    }
    vq_pub = vq_next = vq_done = 0;
    pthread_mutex_unlock(&vt_mx);
    for (int i = 0; i < vjn; i++) {
        if (vj[i].cont) continue;
        unsigned comps = vj[i].comps, bad = vj[i].bad;
        for (int k = i + 1; k < vjn && vj[k].cont; k++) { comps += vj[k].comps; bad += vj[k].bad; }
        if (comps) garbage_report((int)vj[i].frame, (int)vj[i].draw, bad, comps, vj[i].arr);
    }
    vjn = 0; vj_rawn = 0; vj_progn = 0; vj_verts = 0; vj_woke_at = 0; vj_last_src = 0;
}

static u32 gpu_put_vtx(const CVtx *v) {
    u32 *o = &gpu_vbuf[gpu_nv * GPU_VW];
    put_f(o, v->c, 4);
    put_f(o + 8, v->col[0], 4); put_f(o + 12, v->col[1], 4);


    float qs[4];
    for (int i = 0; i < 8; i++) {
        float q = v->tc[i][2] != 0 ? v->tc[i][2] : 1;
        float t2[2] = {i < 4 ? v->tc[i][0] : v->tc[i][0] / q, i < 4 ? v->tc[i][1] : v->tc[i][1] / q};
        if (i < 4) qs[i] = q;
        put_f(o + 16 + 2 * i, t2, 2);
    }
    put_f(o + 4, qs, 4);
    o[32] = 0; o[33] = 128; o[34] = o[35] = 0;
    return (u32)gpu_nv++;
}
static void gpu_tri(u32 a, u32 b, u32 c) { gpu_ibuf[gpu_ni++] = a; gpu_ibuf[gpu_ni++] = b; gpu_ibuf[gpu_ni++] = c; }
static unsigned gpu_gen;







#define VRING_BYTES (32u << 20)
#define IRING_BYTES (8u << 20)
static u32 vring_v, iring_off; static int ring_ready;
unsigned long long g_ring_wraps, g_ring_batches;
static int gpu_ring_on(void) {
    if (gpu_ring < 0) { const char *e = getenv("GLRING"); gpu_ring = !(e && *e && atoi(e) == 0); }
    return gpu_ring;
}
static void gpu_ring_put(GLenum target, u32 off, u32 bytes, const void *src) {
    void *p = glMapBufferRange(target, off, bytes, GL_MAP_WRITE_BIT | GL_MAP_UNSYNCHRONIZED_BIT | GL_MAP_INVALIDATE_RANGE_BIT);
    if (p) { memcpy(p, src, bytes); glUnmapBuffer(target); }
    else glBufferSubData(target, off, bytes, src);
}
static void gpu_ring_draw(void) {
    u32 vb = (u32)gpu_nv * GPU_VW * 4, ib = (u32)gpu_ni * 4;
    if (!ring_ready) {
        glBufferData(GL_ARRAY_BUFFER, VRING_BYTES, 0, GL_STREAM_DRAW);
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, IRING_BYTES, 0, GL_STREAM_DRAW);
        ring_ready = 1; vring_v = 0; iring_off = 0;
    }
    if ((vring_v + (u32)gpu_nv) * GPU_VW * 4 > VRING_BYTES || iring_off + ib > IRING_BYTES) {
        glBufferData(GL_ARRAY_BUFFER, VRING_BYTES, 0, GL_STREAM_DRAW);
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, IRING_BYTES, 0, GL_STREAM_DRAW);
        vring_v = 0; iring_off = 0; g_ring_wraps++;
    }
    gpu_ring_put(GL_ARRAY_BUFFER, vring_v * GPU_VW * 4, vb, gpu_vbuf);
    gpu_ring_put(GL_ELEMENT_ARRAY_BUFFER, iring_off, ib, gpu_ibuf);
    glDrawElementsBaseVertex(GL_TRIANGLES, gpu_ni, GL_UNSIGNED_INT, (void *)(intptr_t)iring_off, (GLint)vring_v);
    vring_v += (u32)gpu_nv; iring_off += ib;
    g_ring_batches++;
}

static void ps_wait(PStream *s, int seg) {
    if (!s->fence[seg]) return;
    GLenum r = glClientWaitSync(s->fence[seg], 0, 0);
    if (r == GL_TIMEOUT_EXPIRED) { s->waits++; g_ps_waits++; r = glClientWaitSync(s->fence[seg], GL_SYNC_FLUSH_COMMANDS_BIT, 2000000000ull); }
    glDeleteSync(s->fence[seg]); s->fence[seg] = 0;
}


static u32 pstream_alloc(PStream *s, u32 bytes, u32 align) {
    u32 seg = s->size / PS_SEGS;
    int cur = s->pos ? (int)((s->pos - 1) / seg) : -1;
    u32 off = (s->pos + align - 1) / align * align;
    if (off + bytes > s->size) {
        if (cur >= 0) s->pend |= 1u << cur;
        off = 0; cur = -1; s->wraps++; g_ps_wraps++;
        if (s == &ps_x) xring_last = -1;
    }
    int first = (int)(off / seg), last = (int)((off + bytes - 1) / seg);
    if (cur >= 0 && first != cur) s->pend |= 1u << cur;
    for (int k = first; k <= last; k++) {
        if (k != cur) ps_wait(s, k);
        if (k < last) s->pend |= 1u << k;
    }
    s->pos = off + bytes;
    return off;
}
static void pstream_fence(PStream *s) {
    for (int k = 0; k < PS_SEGS; k++)
        if (s->pend >> k & 1) { if (s->fence[k]) glDeleteSync(s->fence[k]); s->fence[k] = glFenceSync(GL_SYNC_GPU_COMMANDS_COMPLETE, 0); }
    s->pend = 0;
}
static int pstream_init(PStream *s, GLenum target, GLuint buf, u32 size) {
    s->target = target; s->buf = buf; s->size = size; s->pos = 0;
    glBindBuffer(target, buf);
    while (glGetError()) {}
    fn_glBufferStorage(target, size, 0, GL_MAP_WRITE_BIT | GL_MAP_PERSISTENT_BIT | GL_MAP_COHERENT_BIT);
    s->map = glGetError() ? 0 : (u8 *)glMapBufferRange(target, 0, size, GL_MAP_WRITE_BIT | GL_MAP_PERSISTENT_BIT | GL_MAP_COHERENT_BIT);
    return s->map != 0;
}
#include "render_vc.inc"
static void gpu_flush_batch_(void);



#define GL_COLOR_LOGIC_OP 0x0BF2
unsigned long long g_gpu_lop_batches;
static void gpu_flush_batch(void) {
    int lop = 0;
    VK_HOOK(lop = -1);
    if (!lop) lop = gs_valid && gs_cur.lop != 3 && (gpu_ni || vc_ncmd) && fn_glLogicOp;
    if (lop > 0) { glEnable(GL_COLOR_LOGIC_OP); glLogicOp((GLenum)(0x1500 + gs_cur.lop)); g_gpu_lop_batches++; }
    PROF_DO(PH_GLDRAW, gpu_flush_batch_());
    if (lop > 0) glDisable(GL_COLOR_LOGIC_OP);
}
static void gpu_flush_batch_(void) {
    render_vtx_resolve();
    if (!gpu_ni && !vc_ncmd) { gpu_nv = 0; gpu_ns = 0; if (!gpu_persist) xring_last = -1; return; }

    g_gpu_draws++; gpu_gen++;
    VK_HOOK(vkr_flush(); return);
    if (vc_ncmd) {

        vc_gl_draw();
        if (ps_v.pend | ps_i.pend | ps_x.pend) { pstream_fence(&ps_v); pstream_fence(&ps_i); pstream_fence(&ps_x); }
        gpuprof_mark(0, 0);
        if (!gpu_ni) { gpu_nv = 0; gpu_ns = 0; return; }
    }
    if (gpu_persist) {
        u32 vb = (u32)gpu_nv * GPU_VW * 4, ib = (u32)gpu_ni * 4;
        u32 vo = pstream_alloc(&ps_v, vb, GPU_VW * 4), io = pstream_alloc(&ps_i, ib, 4);
        memcpy(ps_v.map + vo, gpu_vbuf, vb); memcpy(ps_i.map + io, gpu_ibuf, ib);

        glDrawElementsBaseVertex(GL_TRIANGLES, gpu_ni, GL_UNSIGNED_INT, (void *)(intptr_t)io, (GLint)(vo / (GPU_VW * 4)));
        if (ps_v.pend | ps_i.pend | ps_x.pend) { pstream_fence(&ps_v); pstream_fence(&ps_i); pstream_fence(&ps_x); }
        gpuprof_mark(0, (u32)gpu_ni / 3);
        g_ring_batches++;
        n_tris += gpu_ni / 3;
        gpu_nv = 0; gpu_ni = 0; gpu_ns = 0;
        return;
    }
    if (!gpu_ibo) glGenBuffers(1, &gpu_ibo);
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, gpu_ibo);
    if (!gpu_ring_on()) glBufferData(GL_ARRAY_BUFFER, gpu_nv * GPU_VW * 4, gpu_vbuf, GL_STREAM_DRAW);





    if (gpu_ns && gpu_ring_on()) {
        glBindBuffer(GL_TEXTURE_BUFFER, gpu_xbo);
        gpu_ring_put(GL_TEXTURE_BUFFER, xring_base * XSNAP * 4, (u32)gpu_ns * XSNAP * 4, gpu_xbuf);
        xring_last = (int)(xring_base + (u32)gpu_ns - 1);
        xring_base += (u32)gpu_ns;
    } else if (gpu_ns) {
        glBindBuffer(GL_TEXTURE_BUFFER, gpu_xbo);
        if (gpu_glsafe) { glBufferData(GL_TEXTURE_BUFFER, GPU_SCAP * XSNAP * 4, 0, GL_STREAM_DRAW);
                          glBufferSubData(GL_TEXTURE_BUFFER, 0, gpu_ns * XSNAP * 4, gpu_xbuf); }
        else glBufferData(GL_TEXTURE_BUFFER, gpu_ns * XSNAP * 4, gpu_xbuf, GL_STREAM_DRAW);
    }
    if (gpu_ring_on()) gpu_ring_draw();
    else {
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, gpu_ni * sizeof(u32), gpu_ibuf, GL_STREAM_DRAW);
        glDrawElements(GL_TRIANGLES, gpu_ni, GL_UNSIGNED_INT, 0);
    }
    gpuprof_mark(0, (u32)gpu_ni / 3);
    n_tris += gpu_ni / 3;
    gpu_nv = 0; gpu_ni = 0; gpu_ns = 0;
    if (gpu_ring_on() && xring_base + GPU_SCAP > xring_slots) {
        glBindBuffer(GL_TEXTURE_BUFFER, gpu_xbo);
        glBufferData(GL_TEXTURE_BUFFER, (GLsizeiptr)xring_slots * XSNAP * 4, 0, GL_STREAM_DRAW);
        xring_base = 0; xring_last = -1; g_xring_wraps++;
    }
}


static void gpu_clear(void) {
    gpu_invalidate_state();
    gpu_gen++;
    u32 ar = g_bp[0x4F], gb = g_bp[0x50], z = g_bp[0x51] & 0xFFFFFF;
    int x0 = g_bp[0x49] & 0x3FF, y0 = (g_bp[0x49] >> 10) & 0x3FF;
    int w = (g_bp[0x4A] & 0x3FF) + 1, h = ((g_bp[0x4A] >> 10) & 0x3FF) + 1;
    int S = gpu_scale;
    VK_HOOK(int cu = (g_bp[0x41] >> 3) & 1, au = (g_bp[0x41] >> 4) & 1, zu = (g_bp[0x40] >> 4) & 1;
            float col[4] = {(ar & 255) / 255.f, (gb >> 8) / 255.f, (gb & 255) / 255.f, (ar >> 8 & 255) / 255.f};
            vkr_clear(x0 * S, (EFB_H - y0 - h) * S, w * S, h * S, cu, au, zu, col, (float)(z / 16777215.0)); gpuprof_mark(4, 0); return);
    glBindFramebuffer(GL_FRAMEBUFFER, gpu_fbo);
    glEnable(GL_SCISSOR_TEST);
    glScissor(x0 * S, (EFB_H - y0 - h) * S, w * S, h * S);
    int cu = (g_bp[0x41] >> 3) & 1, au = (g_bp[0x41] >> 4) & 1, zu = (g_bp[0x40] >> 4) & 1;
    glColorMask(cu, cu, cu, au); glDepthMask(zu ? GL_TRUE : GL_FALSE);
    glClearColor((ar & 255) / 255.f, (gb >> 8) / 255.f, (gb & 255) / 255.f, (ar >> 8 & 255) / 255.f);
    glClearDepth(z / 16777215.0);
    glClear((cu || au ? GL_COLOR_BUFFER_BIT : 0) | (zu ? GL_DEPTH_BUFFER_BIT : 0));
    gpuprof_mark(4, 0);
}







static unsigned efbq_last_rb_gen[2] = {~0u, ~0u};
static void efb_copy_to_texture(u32 v);
static void gpu_readback_rect(int x0, int y0, int w, int h, int depth) {
    gpu_invalidate_state();

    unsigned *last_gen = efbq_last_rb_gen; static int last[2][4];
    if (last_gen[depth] == gpu_gen && x0 >= last[depth][0] && y0 >= last[depth][1] && x0 + w <= last[depth][0] + last[depth][2]
        && y0 + h <= last[depth][1] + last[depth][3]) return;
    last_gen[depth] = gpu_gen; last[depth][0] = x0; last[depth][1] = y0; last[depth][2] = w; last[depth][3] = h;
    int S = gpu_scale, H = EFB_H * S;
    if (x0 < 0) { w += x0; x0 = 0; } if (y0 < 0) { h += y0; y0 = 0; }
    if (x0 + w > EFB_W) w = EFB_W - x0; if (y0 + h > EFB_H) h = EFB_H - y0;
    if (w <= 0 || h <= 0) return;
    static float *buf; static size_t cap;
    size_t need = (size_t)w * S * h * S * 4;
    if (cap < need) { free(buf); cap = need; buf = malloc(cap * sizeof(float) / 4 * (depth ? 1 : 1) + 16); }
    int gy = H - (y0 + h) * S;
#ifdef SENTINEL_VK
    if (vkr) vkr_read_efb(depth, x0 * S, gy, w * S, h * S, buf); else
#endif
    { glBindFramebuffer(GL_FRAMEBUFFER, gpu_fbo);
      glReadPixels(x0 * S, gy, w * S, h * S, depth ? GL_DEPTH_COMPONENT : GL_RGBA, depth ? GL_FLOAT : GL_UNSIGNED_BYTE, buf); }
    if (depth) {
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++) zbuf[y0 + y][x0 + x] = buf[(size_t)(h * S - 1 - y * S) * (w * S) + x * S];
    } else {
        u8 *b8 = (u8 *)buf;
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++) memcpy(efb[y0 + y][x0 + x], b8 + 4 * ((size_t)(h * S - 1 - y * S) * (w * S) + x * S), 4);
    }
}














#define EFBQ_N 64
typedef struct { int readback; u32 v, bp[256]; int x0, y0, w, h, depth; GLsync fence; double ready_at; int need_rr, rr_set, rr_wrote; u32 rr[4]; u32 lo, hi;
                 unsigned long long vkser; } EfbQ;
#ifdef SENTINEL_VK
unsigned long long vkr_async_read(int slot, int depth, int x, int gy, int w, int h);
int vkr_async_done(unsigned long long ser);
const void *vkr_async_map(int slot, unsigned long long ser);
unsigned long long vkr_peek_read(int slot, int depth, int x, int gy);
int vkr_peek_done(unsigned long long ser);
const void *vkr_peek_map(int slot, unsigned long long ser);
int vkr_peek_kick(unsigned long long ser);
#endif
static EfbQ efbq[EFBQ_N]; static GLuint efbq_pbo[EFBQ_N]; static size_t efbq_cap[EFBQ_N];
static int efbq_head, efbq_n, efbq_on_ = -1;
unsigned long long g_efbq_deferred, g_efbq_waited, g_efbq_early; double g_efbq_wait_ms;
static int efbq_on(void) {
    if (efbq_on_ < 0) { const char *e = getenv("GPU_ASYNC_COPY"); efbq_on_ = !(e && atoi(e) == 0); }
    return efbq_on_;
}
static void efbq_land(EfbQ *e, int slot) {
    double t0 = perf_now();
    if (e->readback && e->ready_at > t0) usleep((useconds_t)((e->ready_at - t0) * 1e6));
    if (e->readback) {
        int S = gpu_scale, w = e->w, h = e->h, x0 = e->x0, y0 = e->y0;
        size_t bytes = (size_t)w * S * h * S * 4;
        const u8 *b8;
#ifdef SENTINEL_VK
        if (vkr) { if (!vkr_async_done(e->vkser)) g_efbq_waited++; b8 = (const u8 *)vkr_async_map(slot, e->vkser); } else
#endif
        {
        GLenum r = glClientWaitSync(e->fence, GL_SYNC_FLUSH_COMMANDS_BIT, 0);
        if (r == GL_TIMEOUT_EXPIRED) { g_efbq_waited++; r = glClientWaitSync(e->fence, GL_SYNC_FLUSH_COMMANDS_BIT, 5000000000ull); }
        glDeleteSync(e->fence); e->fence = 0;
        glBindBuffer(GL_PIXEL_PACK_BUFFER, efbq_pbo[slot]);
        b8 = (const u8 *)glMapBufferRange(GL_PIXEL_PACK_BUFFER, 0, (GLsizeiptr)bytes, GL_MAP_READ_BIT);
        }
        if (b8) {
            if (e->depth) { const float *bf = (const float *)b8;
                for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) zbuf[y0 + y][x0 + x] = bf[(size_t)(h * S - 1 - y * S) * (w * S) + x * S]; }
            else for (int y = 0; y < h; y++) for (int x = 0; x < w; x++)
                memcpy(efb[y0 + y][x0 + x], b8 + 4 * ((size_t)(h * S - 1 - y * S) * (w * S) + x * S), 4);
            if (!vkr) glUnmapBuffer(GL_PIXEL_PACK_BUFFER);
        }
        if (!vkr) glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);
        efbq_last_rb_gen[0] = efbq_last_rb_gen[1] = ~0u;
        u32 cur[256]; memcpy(cur, g_bp, sizeof cur); memcpy(g_bp, e->bp, sizeof cur);
        efb_copy_to_texture(e->v);
        memcpy(g_bp, cur, sizeof cur);
    }
    g_efbq_wait_ms += (perf_now() - t0) * 1000;
    if (e->rr_set) { void rr_efb_copy(int, u32, u32, u32, u32); rr_efb_copy(e->rr_wrote, e->rr[0], e->rr[1], e->rr[2], e->rr[3]); }
}

static int efbq_resolve_(int wait) {
    while (efbq_n) {
        EfbQ *e = &efbq[efbq_head];
        if (!wait && e->readback && (e->fence || e->vkser)) {
            if (e->ready_at > perf_now()) return efbq_n;
#ifdef SENTINEL_VK
            if (vkr) { if (!vkr_async_done(e->vkser)) return efbq_n; } else
#endif
            if (glClientWaitSync(e->fence, 0, 0) == GL_TIMEOUT_EXPIRED) return efbq_n;
        }
        if (e->need_rr && !e->rr_set) return efbq_n;
        efbq_land(e, efbq_head);
        efbq_head = (efbq_head + 1) % EFBQ_N; efbq_n--;
    }
    return 0;
}
int render_copies_pending(void) { return efbq_n; }
void render_copies_resolve(void) { if (efbq_n) { gpu_invalidate_state(); PROF_DO(PH_READBACK, efbq_resolve_(1)); } }
int render_copies_poll(void) { return efbq_n ? efbq_resolve_(0) : 0; }

void render_copies_wait(double ms) {
    if (!efbq_n) return;
    EfbQ *e = &efbq[efbq_head];
    if (e->readback && e->fence && !vkr) glClientWaitSync(e->fence, GL_SYNC_FLUSH_COMMANDS_BIT, (GLuint64)(ms * 1e6));
#ifdef SENTINEL_VK
    if (vkr && e->readback && !vkr_async_done(e->vkser)) usleep((useconds_t)(ms * 1000 > 2000 ? 2000 : ms * 1000));
#endif
    if (e->ready_at > perf_now()) usleep((useconds_t)(ms * 1000));
    efbq_resolve_(0);
}

static void efbq_need(u32 a, u32 n) {
    if (!efbq_n) return;
    a &= 0x01FFFFFF;
    for (int i = 0; i < efbq_n; i++) {
        EfbQ *e = &efbq[(efbq_head + i) % EFBQ_N];
        if (e->readback && a < e->hi && e->lo < a + n) { g_efbq_early++; render_copies_resolve(); return; }
    }
}

static void efbq_push_copy(u32 v, int x0, int y0, int w, int h, int depth) {
    if (efbq_n == EFBQ_N) render_copies_resolve();
    gpu_invalidate_state();
    int S = gpu_scale, H = EFB_H * S;
    if (x0 < 0) { w += x0; x0 = 0; } if (y0 < 0) { h += y0; y0 = 0; }
    if (x0 + w > EFB_W) w = EFB_W - x0; if (y0 + h > EFB_H) h = EFB_H - y0;
    int slot = (efbq_head + efbq_n) % EFBQ_N;
    EfbQ *e = &efbq[slot];
    memset(e, 0, sizeof *e);
    { extern int g_rr_mode; e->v = v; memcpy(e->bp, g_bp, sizeof e->bp); e->need_rr = g_rr_mode != 0; }
    { u32 dst = gx_ram_addr(g_bp[0x4B]) & 0x01FFFFFF, stride = (g_bp[0x4D] & 0x3FF) * 32;
      int hh = ((g_bp[0x4A] >> 10) & 0x3FF) + 1; e->lo = dst; e->hi = dst + stride * (u32)((hh + 7) / 4 + 1) + 64; }
#ifdef SENTINEL_VK
    if (vkr && w > 0 && h > 0) {
        e->vkser = vkr_async_read(slot, depth, x0 * S, H - (y0 + h) * S, w * S, h * S);
        if (e->vkser) { e->readback = 1; e->x0 = x0; e->y0 = y0; e->w = w; e->h = h; e->depth = depth;
                        static int dl = -1; if (dl < 0) dl = getenv("GPU_ASYNC_DELAY_MS") ? atoi(getenv("GPU_ASYNC_DELAY_MS")) : 0;
                        if (dl) e->ready_at = perf_now() + dl / 1000.0; }
        else { gpu_readback_rect(x0, y0, w, h, depth); efb_copy_to_texture(v); }
        w = 0;
    }
#endif
    if (w > 0 && h > 0) {
        size_t bytes = (size_t)w * S * h * S * 4;
        if (!efbq_pbo[slot]) glGenBuffers(1, &efbq_pbo[slot]);
        glBindBuffer(GL_PIXEL_PACK_BUFFER, efbq_pbo[slot]);
        if (efbq_cap[slot] < bytes) { glBufferData(GL_PIXEL_PACK_BUFFER, (GLsizeiptr)bytes, 0, GL_STREAM_READ); efbq_cap[slot] = bytes; }
        glBindFramebuffer(GL_FRAMEBUFFER, gpu_fbo);
        int gy = H - (y0 + h) * S;
        if (depth) glReadPixels(x0 * S, gy, w * S, h * S, GL_DEPTH_COMPONENT, GL_FLOAT, 0);
        else glReadPixels(x0 * S, gy, w * S, h * S, GL_RGBA, GL_UNSIGNED_BYTE, 0);
        glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);
        e->fence = glFenceSync(GL_SYNC_GPU_COMMANDS_COMPLETE, 0);
        glFlush();
        e->readback = 1; e->x0 = x0; e->y0 = y0; e->w = w; e->h = h; e->depth = depth;
        { static int dl = -1; if (dl < 0) dl = getenv("GPU_ASYNC_DELAY_MS") ? atoi(getenv("GPU_ASYNC_DELAY_MS")) : 0;
          if (dl) e->ready_at = perf_now() + dl / 1000.0; }
    }
    gs_valid = 0;
    efbq_n++; g_efbq_deferred++;
}


static int efbq_rr(int wrote, u32 dst, u32 rows, u32 rowbytes, u32 stride) {
    if (!efbq_n) return 0;
    EfbQ *last = &efbq[(efbq_head + efbq_n - 1) % EFBQ_N];
    if (!(last->need_rr && !last->rr_set)) {
        if (efbq_n == EFBQ_N) { render_copies_resolve(); return 0; }
        last = &efbq[(efbq_head + efbq_n) % EFBQ_N]; memset(last, 0, sizeof *last); efbq_n++;
    }
    last->rr_set = 1; last->need_rr = 1; last->rr_wrote = wrote;
    last->rr[0] = dst; last->rr[1] = rows; last->rr[2] = rowbytes; last->rr[3] = stride;
    return 1;
}


static GLuint xc_fbo;
static void gpu_readback_from(GLuint fbo);
static void gpu_readback(void) { gpu_readback_from(gpu_fbo); }
static const u8 *gpu_rb_full; static int gpu_rb_W, gpu_rb_H, gpu_rb_S;
static void gpu_readback_from(GLuint fbo) {
    gpu_invalidate_state();
    int S = gpu_scale, W = EFB_W * S, H = EFB_H * S;
    static u8 *buf; static int cap;
    if (cap < W * H * 4) { free(buf); cap = W * H * 4; buf = malloc(cap); }
    gpu_rb_full = buf; gpu_rb_W = W; gpu_rb_H = H; gpu_rb_S = S;
#ifdef SENTINEL_VK
    if (vkr) vkr_read_pic(fbo && fbo == xc_fbo, buf); else
#endif
    { glBindFramebuffer(GL_FRAMEBUFFER, fbo);
      glReadPixels(0, 0, W, H, GL_RGBA, GL_UNSIGNED_BYTE, buf); }
#ifndef NO_PNG
    { const char *fp = getenv("GPU_FULLRES_PNG");
      if (fp && S > 1) { FILE *f = fopen(fp, "wb"); if (f) {
          png_structp png = png_create_write_struct(PNG_LIBPNG_VER_STRING, 0, 0, 0); png_infop info = png_create_info_struct(png);
          png_init_io(png, f); png_set_IHDR(png, info, W, H, 8, PNG_COLOR_TYPE_RGB_ALPHA, PNG_INTERLACE_NONE, PNG_COMPRESSION_TYPE_DEFAULT, PNG_FILTER_TYPE_DEFAULT);
          png_write_info(png, info); for (int y = H - 1; y >= 0; y--) png_write_row(png, buf + (size_t)y * W * 4);
          png_write_end(png, 0); png_destroy_write_struct(&png, &info); fclose(f); } } }
#endif
    for (int y = 0; y < EFB_H; y++)
        for (int x = 0; x < EFB_W; x++) {
            const u8 *p = buf + 4 * ((size_t)(H - 1 - y * S) * W + x * S);
            memcpy(efb[y][x], p, 4);
        }
}




#define GPU_NQ 4
static GLuint gpu_q[GPU_NQ]; static int gpu_q_open = -1, gpu_q_next, gpu_q_pending[GPU_NQ];
double g_gpu_time_ms; unsigned long long g_gpu_time_frames;


static _Atomic unsigned long long gq_acc_ns, gq_acc_n;
static void gpu_query_job(void *a) {
    (void)a;
    if (!gpu_q[0]) { glGenQueries(GPU_NQ, gpu_q); if (!gpu_q[0]) return; }
    if (gpu_q_open >= 0) { glEndQuery(GL_TIME_ELAPSED); gpu_q_pending[gpu_q_open] = 1; gpu_q_open = -1; }
    for (int i = 0; i < GPU_NQ; i++)
        if (gpu_q_pending[i]) {
            GLint ok = 0; glGetQueryObjectiv(gpu_q[i], GL_QUERY_RESULT_AVAILABLE, &ok);
            if (ok) { unsigned long long ns = 0; glGetQueryObjectui64v(gpu_q[i], GL_QUERY_RESULT, &ns);
                      atomic_fetch_add(&gq_acc_ns, ns); atomic_fetch_add(&gq_acc_n, 1); gpu_q_pending[i] = 0; }
        }
    int k = gpu_q_next;
    if (gpu_q_pending[k]) return;
    glBeginQuery(GL_TIME_ELAPSED, gpu_q[k]); gpu_q_open = k; gpu_q_next = (k + 1) % GPU_NQ;
}
void glr_post(void (*fn)(void *), void *arg);
static void gpu_query_frame(void) {
    glr_post(gpu_query_job, 0);
    unsigned long long n = atomic_exchange(&gq_acc_n, 0);
    if (n) { unsigned long long ns = atomic_exchange(&gq_acc_ns, 0);
             g_gpu_time_ms += ns / 1e6; g_gpu_time_frames += n;
             as_gpu_sample(ns / 1e6, 1); for (unsigned long long i = 1; i < n; i++) as_gpu_frame(); }
}










static const char *gpu_copy_vs =
    "#version 330 core\n"
    "void main() { gl_Position = vec4(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0, 0.0, 1.0); }\n";
static const char *gpu_copy_fs =
    "#version 330 core\n"
    "uniform sampler2D u_src;\n"
    "uniform ivec4 u_a;   /* output origin x, y (output pixels), half, depth */\n"
    "uniform ivec4 u_b;   /* copy format, no_alpha, intensity, internal scale */\n"
    "uniform ivec4 u_c;   /* EFB width, height, GL height of the source (EFB_H * scale), 0 */\n"
    "out vec4 o;\n"
    "ivec4 px(int x, int y) {\n"
    "  x = min(x, u_c.x - 1); y = min(y, u_c.y - 1);\n"
    "  ivec2 t = ivec2(x * u_b.w, u_c.z - 1 - y * u_b.w);\n"
    "  if (u_a.w != 0) { float z = texelFetch(u_src, t, 0).r; uint zi = uint(z * 16777215.0 + 0.5);\n"
    "                    return ivec4(int(zi >> 16) & 255, int(zi >> 8) & 255, int(zi) & 255, 255); }\n"
    "  return ivec4(texelFetch(u_src, t, 0) * 255.0 + 0.5);\n"
    "}\n"
    "void main() {\n"
    "  int x = int(gl_FragCoord.x), y = int(gl_FragCoord.y);\n"
    "  if (u_c.w != 0) { x = min(x, (u_c.w & 65535) - 1); y = min(y, (u_c.w >> 16) - 1); }   /* v2.01t: whole tiles, edge pixels repeated (efb_pack_to_ram) */\n"
    "  int sx = u_a.x + x, sy = u_a.y + y;\n"
    "  ivec4 c;\n"
    "  if (u_a.z != 0) c = (px(2 * sx, 2 * sy) + px(2 * sx + 1, 2 * sy) + px(2 * sx, 2 * sy + 1) + px(2 * sx + 1, 2 * sy + 1)) >> 2;\n"
    "  else c = px(sx, sy);\n"
    "  int f = u_b.x; bool dep = u_a.w != 0;\n"
    "  if (u_b.y != 0 && !dep) c.a = 255;\n"
    "  if (u_b.z != 0 && !dep && f <= 3) c.r = min((66 * c.r + 129 * c.g + 25 * c.b + 128) / 256 + 16, 255);\n"
    "  int r = c.r, g = c.g, b = c.b, a = c.a, v;\n"
    "  ivec4 t;\n"
    "  if (dep) {\n"
    "    if (f == 0) { v = (r >> 4) * 17; t = ivec4(v); }\n"
    "    else if (f == 3) t = ivec4(g, g, g, r);\n"
    "    else if (f == 11) t = ivec4(r, r, r, g);\n"
    "    else if (f == 12) t = ivec4(b, b, b, g);\n"
    "    else if (f == 6) t = ivec4(r, g, b, 255);\n"
    "    else if (f == 9) t = ivec4(g);\n"
    "    else if (f == 10) t = ivec4(b);\n"
    "    else t = ivec4(r);\n"
    "  } else {\n"
    "    if (f == 0) { v = (r >> 4) * 17; t = ivec4(v); }\n"
    "    else if (f == 2) { v = (r >> 4) * 17; t = ivec4(v, v, v, (a >> 4) * 17); }\n"
    "    else if (f == 3) t = ivec4(r, r, r, a);\n"
    "    else if (f == 4) t = ivec4((r >> 3) * 255 / 31, (g >> 2) * 255 / 63, (b >> 3) * 255 / 31, 255);\n"
    "    else if (f == 5) {\n"
    "      if (a >= 0xE0) t = ivec4((r >> 3) * 255 / 31, (g >> 3) * 255 / 31, (b >> 3) * 255 / 31, 255);\n"
    "      else t = ivec4((r >> 4) * 17, (g >> 4) * 17, (b >> 4) * 17, (a >> 5) * 255 / 7);\n"
    "    }\n"
    "    else if (f == 6) t = ivec4(r, g, b, a);\n"
    "    else if (f == 7) t = ivec4(a);\n"
    "    else if (f == 9) t = ivec4(g);\n"
    "    else if (f == 10) t = ivec4(b);\n"
    "    else if (f == 11) t = ivec4(g, g, g, r);\n"
    "    else if (f == 12) t = ivec4(b, b, b, g);\n"
    "    else t = ivec4(r);\n"
    "  }\n"
    "  o = vec4(t) / 255.0;\n"
    "}\n";
static void gcopy_relist(void);
static void gpu_tex_delete(unsigned id) {
#ifdef SENTINEL_VK
    if (vkr) { vkr_free_texture(id); return; }
#endif
    glDeleteTextures(1, &id);
}








#define GPOOL 1024
#define GPOOL_BYTES (96u << 20)
static struct { GLuint tex; int w, h; unsigned when; } gpool[GPOOL]; static int gpool_n, gpool_on = -1; static unsigned gpool_bytes;
static unsigned long long g_gpool_reused, g_gpool_new, g_gpool_new_same_frame, g_gpool_new_size, g_gpool_full, g_gpool_aged;
static int gpool_enabled(void) {
    if (gpool_on < 0) { const char *e = getenv("GPU_COPY_POOL"); gpool_on = !(e && *e == '0'); }
    return gpool_on;
}
static void gcopy_tex_retire(GLuint tex, int w, int h) {
    if (!tex) return;
    if (!gpool_enabled()) { gpu_tex_delete(tex); return; }
    for (int i = 0; i < gpool_n; ) {
        if (frame_no - gpool[i].when > 600) { gpu_tex_delete(gpool[i].tex); gpool_bytes -= 4u * gpool[i].w * gpool[i].h; gpool[i] = gpool[--gpool_n]; g_gpool_aged++; } else i++;
    }
    while (gpool_n && (gpool_n == GPOOL || gpool_bytes + 4u * w * h > GPOOL_BYTES)) {
        int o = 0; for (int i = 1; i < gpool_n; i++) if (gpool[i].when < gpool[o].when) o = i;
        gpu_tex_delete(gpool[o].tex); gpool_bytes -= 4u * gpool[o].w * gpool[o].h; gpool[o] = gpool[--gpool_n]; g_gpool_full++;
    }
    { static int dbg = -1; if (dbg < 0) dbg = getenv("GPU_COPY_POOL_DEBUG") != 0; if (dbg) fprintf(stderr, "[copypool] frame %d retire %dx%d\n", frame_no, w, h); }
    gpool_bytes += 4u * w * h;
    gpool[gpool_n].tex = tex; gpool[gpool_n].w = w; gpool[gpool_n].h = h; gpool[gpool_n].when = frame_no; gpool_n++;
}

static GLuint gcopy_tex_get(int w, int h) {
    if (gpool_enabled())
        for (int i = 0; i < gpool_n; i++)
            if (gpool[i].w == w && gpool[i].h == h && frame_no - gpool[i].when >= 1) {
                GLuint t = gpool[i].tex; gpool_bytes -= 4u * w * h; gpool[i] = gpool[--gpool_n]; g_gpool_reused++; return t;
            }
    if (gpool_enabled()) {
        int same = 0; for (int i = 0; i < gpool_n; i++) same |= gpool[i].w == w && gpool[i].h == h;
        if (same) g_gpool_new_same_frame++; else g_gpool_new_size++;
        static int dbg = -1; if (dbg < 0) dbg = getenv("GPU_COPY_POOL_DEBUG") != 0;
        if (dbg) fprintf(stderr, "[copypool] frame %d new %dx%d (%s; pool %d)\n", frame_no, w, h, same ? "same size only retired this frame" : "no such size", gpool_n);
    }
#ifdef SENTINEL_VK
    if (vkr) { ff.copyalloc++; g_gpool_new++; return vkr_copy_target(w, h); }
#endif
    GLuint t; glGenTextures(1, &t);
    glBindTexture(GL_TEXTURE_2D, t);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, 0);

    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, 0);
    ff.copyalloc++; g_gpool_new++;
    return t;
}
static GLuint gcopy_prog, gcopy_fbo, gcopy_vao; static GLint gcu_src, gcu_a, gcu_b, gcu_c;
typedef struct { u32 dst; int xfb, xdirty; int w, h, texfmt, fmt, depth, ram_only, used, ro_until, ro_n, rw, rh, rfmt, ro_ok, tw, th, last_odd, pad; unsigned stride; GLuint tex; TexEnt te; u64 ram_sum; } GCopy;





static u32 gcopy_bytes(const GCopy *c) {
    int f = c->fmt, d = c->depth;
    int bpp = d ? (f == 0 ? 4 : f == 3 || f == 0xB || f == 0xC ? 16 : f == 6 ? 32 : 8)
                : (f == 0 ? 4 : f == 3 || f == 4 || f == 5 || f == 0xB || f == 0xC ? 16 : f == 6 ? 32 : 8);
    int bh = bpp == 4 ? 8 : 4;
    u32 n = (u32)((c->h + bh - 1) / bh) * c->stride, off = c->dst & 0x01FFFFFFu;
    return off >= 0x01800000u ? 0 : off + n > 0x01800000u ? 0x01800000u - off : n;
}
static u64 gcopy_sum(const GCopy *c) {
    u32 n = gcopy_bytes(c); const u8 *p = g_mem + (c->dst & 0x01FFFFFFu);
    u64 h = 0x9E3779B97F4A7C15ull ^ n, a = 0, b = 0; u32 i = 0;
    for (; i + 16 <= n; i += 16) { u64 x, y; memcpy(&x, p + i, 8); memcpy(&y, p + i + 8, 8);
                                   a = (a ^ x) * 0x100000001B3ull + (a >> 29); b = (b + y) * 0xC2B2AE3D27D4EB4Full ^ (b >> 31); }
    for (; i < n; i++) a = (a ^ p[i]) * 0x100000001B3ull;
    return h ^ a ^ (b * 0x165667B19E3779F9ull);
}
unsigned long long g_gpu_copy_stale;
static int gcopy_ram_unchanged(GCopy *c) {
    if (gcopy_sum(c) == c->ram_sum) return 1;
    g_gpu_copy_stale++;
    static int nrep;
    if (nrep++ < 4) fprintf(stderr, "[render] GPU copy at %08x (%dx%d): the game wrote other data there since - dropped, not "
                            "written into RAM (02 #283)\n", c->dst, c->w, c->h);
    return 0;
}






typedef struct { u32 dst; int w, h, fmt, cw, ch; } GCont;
#define NGCONT 16
static GCont gconts[NGCONT]; static int ngcont, gcont_on = -1;
unsigned long long g_gpu_copy_container;
static int gcont_enabled(void) { if (gcont_on < 0) { const char *e = getenv("GPU_COPY_CONTAINER"); gcont_on = !(e && *e == '0'); } return gcont_on; }
static GCont *gcont_find(u32 dst, int texfmt) { for (int i = 0; i < ngcont; i++) if (gconts[i].dst == dst && gconts[i].fmt == texfmt) return &gconts[i]; return 0; }
static void gcont_forget(u32 dst) { for (int i = 0; i < ngcont; i++) if (gconts[i].dst == dst) { gconts[i] = gconts[--ngcont]; return; } }
static void tex_block(int fmt, int *bw, int *bh, int *bytes) {
    switch (fmt) { case 0: case 8: case 0xE: *bw = 8; *bh = 8; break; case 1: case 2: case 9: *bw = 8; *bh = 4; break; default: *bw = 4; *bh = 4; }
    *bytes = fmt == 6 ? 64 : 32;
}

static int gcont_shape_ok(int cw, int ch, int w, int h, int fmt, unsigned stride) {
    int bw, bh, tb; tex_block(fmt, &bw, &bh, &tb);
    if (fmt >= 8 && fmt <= 10) return 0;
    return w >= cw && h >= ch && (w > cw || h > ch) && cw % bw == 0 && ch % bh == 0 && w % bw == 0 && h % bh == 0 &&
           stride == (unsigned)(w / bw * tb) && w <= 1024 && h <= 1024;
}

static int gcont_rest_zero(u32 dst, int cw, int ch, int w, int h, int fmt) {
    int bw, bh, tb; tex_block(fmt, &bw, &bh, &tb);
    u32 pitch = (u32)(w / bw * tb), cb = (u32)(cw / bw * tb), off = dst & 0x01FFFFFFu;
    if (off + pitch * (u32)(h / bh) > 0x01800000u) return 0;
    const u8 *p = g_mem + off;
    for (int r = 0; r < h / bh; r++) {
        const u8 *row = p + (size_t)r * pitch; u32 from = r < ch / bh ? cb : 0;
        for (u32 i = from; i < pitch; i++) if (row[i]) return 0;
    }
    return 1;
}

static void gcont_zero_rgba(int fmt, float out[4]) {
    static const u8 zeros[64]; int bw, bh, tb; tex_block(fmt, &bw, &bh, &tb);
    tx_buf = zeros; tx_base = 0x7FFFFF00u; tx_len = sizeof zeros;
    u8 *px = decode_texture(0x7FFFFF00u, bw, bh, fmt, 0, 0);
    tx_buf = 0;
    for (int i = 0; i < 4; i++) out[i] = px ? px[i] / 255.0f : (i == 3 ? 1.0f : 0.0f);
    free(px);
}
#define NGCOPY 64
static GCopy gcopies[NGCOPY];
static int gcopy_on = -1;
unsigned g_copy_gen;
unsigned long long g_gpu_copies, g_gpu_copy_hits, g_gpu_copy_materialised, g_gpu_copy_back, g_gpu_copy_lone;

static int gcopy_texfmt(int fmt, int depth) {
    if (depth) return fmt == 0 ? 0 : fmt == 3 || fmt == 11 || fmt == 12 ? 3 : fmt == 6 ? 6 : 1;
    switch (fmt) { case 0: return 0; case 2: return 2; case 3: case 11: case 12: return 3; case 4: return 4; case 5: return 5;
                   case 6: return 6; default: return 1; }
}
static void gcopy_init(void) {
    GLuint pr = glCreateProgram();
    glAttachShader(pr, gpu_shader(GL_VERTEX_SHADER, gpu_copy_vs));
    glAttachShader(pr, gpu_shader(GL_FRAGMENT_SHADER, gpu_copy_fs));
    glLinkProgram(pr);
    GLint ok; glGetProgramiv(pr, GL_LINK_STATUS, &ok);
    if (!ok) { fprintf(stderr, "[gl] copy shader link failed: GPU copies off\n"); gcopy_on = 0; return; }
    gcopy_prog = pr;
    gcu_src = glGetUniformLocation(pr, "u_src"); gcu_a = glGetUniformLocation(pr, "u_a");
    gcu_b = glGetUniformLocation(pr, "u_b"); gcu_c = glGetUniformLocation(pr, "u_c");
    glGenFramebuffers(1, &gcopy_fbo); glGenVertexArrays(1, &gcopy_vao);
}









#define NSMALLC 16
static struct { u32 dst; int w, h, tf; int tex_ok; unsigned last; } smallc[NSMALLC];
static int smallc_n, small_on = -1;
unsigned long long g_small_copy_gpu, g_small_copy_learned;
static int smallc_ok(u32 dst) { for (int i = 0; i < smallc_n; i++) if (smallc[i].dst == dst) return smallc[i].tex_ok; return 0; }
static void smallc_copy(u32 dst, int w, int h, int tf) {
    int k = -1, old = 0;
    for (int i = 0; i < smallc_n; i++) { if (smallc[i].dst == dst) { k = i; break; } if (smallc[i].last < smallc[old].last) old = i; }
    if (k < 0) { if (smallc_n < NSMALLC) k = smallc_n++; else { k = old; smallc[k].tex_ok = 0; } smallc[k].dst = dst; }
    smallc[k].w = w; smallc[k].h = h; smallc[k].tf = tf; smallc[k].last = (unsigned)frame_no;
}
static void smallc_read(u32 addr, int w, int h, int fmt) {
    for (int i = 0; i < smallc_n; i++) if (smallc[i].dst == addr) {
        int bw = fmt <= 2 ? 8 : 4, bh = fmt == 0 ? 8 : 4;
        if (!smallc[i].tex_ok && smallc[i].tf == fmt && ((smallc[i].w == w && smallc[i].h == h) ||
            ((smallc[i].w + bw - 1) / bw * bw == w && smallc[i].h == h))) { (void)bh;
            smallc[i].tex_ok = 1; g_small_copy_learned++;
            static int nrep; if (nrep++ < 4) fprintf(stderr, "[render] small screen copies at %08x are read as textures (%dx%d format %d): "
                "they stay on the GPU from now on (v2.01t, SMALL_COPY_GPU=0 off)\n", addr, w, h, fmt); }
        return; }
}
static int gpu_efb_copy(u32 v) {
    if (gcopy_on < 0) { const char *e = getenv("GPU_COPIES"); gcopy_on = !(e && atoi(e) == 0); if (gcopy_on && !vkr) gcopy_init(); }
    if (!gcopy_on) return 0;
    int x0 = g_bp[0x49] & 0x3FF, y0 = (g_bp[0x49] >> 10) & 0x3FF;
    int w = (g_bp[0x4A] & 0x3FF) + 1, h = ((g_bp[0x4A] >> 10) & 0x3FF) + 1;
    int half = (v >> 9) & 1, intensity = (v >> 15) & 1;
    int fmt = ((v >> 4) & 7) | (((v >> 3) & 1) << 3);
    int pixfmt = g_bp[0x43] & 7, depth = pixfmt == 3, no_alpha = pixfmt == 0 || pixfmt == 2;
    int ow = half ? w / 2 : w, oh = half ? h / 2 : h;
    u32 dst = gx_ram_addr(g_bp[0x4B]);
    int small_tile = 0;
    if (ow * oh < 32 * 32) {
        if (small_on < 0) { const char *e = getenv("SMALL_COPY_GPU"); small_on = !(e && atoi(e) == 0); }
        if (!small_on || depth || !smallc_ok(dst)) { if (small_on && !depth) smallc_copy(dst, ow, oh, gcopy_texfmt(fmt, depth)); return 0; }
        g_small_copy_gpu++; small_tile = 1;
    }
    GCopy *c = 0, *free_ = 0, *lru = &gcopies[0];
    for (int i = 0; i < NGCOPY; i++) {
        if (gcopies[i].dst == dst && gcopies[i].tex) { c = &gcopies[i]; break; }
        if (!gcopies[i].tex && !free_) free_ = &gcopies[i];
        if (gcopies[i].used < lru->used) lru = &gcopies[i];
    }




    static int back_on = -1; if (back_on < 0) { const char *e = getenv("GPU_COPY_BACK"); back_on = !(e && atoi(e) == 0); }
    if (c && c->ram_only) { if (!back_on || !c->ro_ok || frame_no < c->ro_until) { c->rw = ow; c->rh = oh; c->rfmt = gcopy_texfmt(fmt, depth); return 0; }
                            c->ram_only = 0; g_gpu_copy_back++; gcopy_relist(); }
    if (!c) { c = free_ ? free_ : lru; if (c->tex) { gcopy_tex_retire(c->tex, c->tw, c->th); c->tex = 0; } memset(c, 0, sizeof *c); c->dst = dst; }
    int tw = ow, th = oh;
    GCont *gk = gcont_enabled() && !small_tile ? gcont_find(dst, gcopy_texfmt(fmt, depth)) : 0;
    int uw = 0;
    if (small_tile) { int tf = gcopy_texfmt(fmt, depth), bw = tf <= 2 ? 8 : 4, bh = tf == 0 ? 8 : 4;
        tw = (ow + bw - 1) / bw * bw; th = oh; (void)bh; uw = ow | (oh << 16); }
    if (gk && gk->cw == ow && gk->ch == oh && gcont_shape_ok(ow, oh, gk->w, gk->h, gk->fmt, (g_bp[0x4D] & 0x3FF) * 32)) { tw = gk->w; th = gk->h; } else gk = 0;
    float zc[4] = {0, 0, 0, 1}; if (gk) gcont_zero_rgba(gk->fmt, zc);
    gpu_invalidate_state();
    gpu_gen++;
#ifdef SENTINEL_VK
    if (vkr) {


        if (!c->tex || c->tw != tw || c->th != th) { if (c->tex) gcopy_tex_retire(c->tex, c->tw, c->th); c->tex = gcopy_tex_get(tw, th); }
        c->w = ow; c->h = oh; c->tw = tw; c->th = th; c->pad = uw != 0; c->fmt = fmt; c->depth = depth; c->texfmt = gcopy_texfmt(fmt, depth);
        c->stride = (g_bp[0x4D] & 0x3FF) * 32; c->used = frame_no;
        int ua[4] = {half ? x0 / 2 : x0, half ? y0 / 2 : y0, half, depth}, ub[4] = {fmt, no_alpha, intensity, gpu_scale},
            uc[4] = {EFB_W, EFB_H, EFB_H * gpu_scale, uw};
        vkr_copy_draw(c->tex, ua, ub, uc, uw ? tw : ow, uw ? th : oh, gk ? zc : 0);
    } else
#endif
    {
    if (!c->tex || c->tw != tw || c->th != th) {
        if (c->tex) gcopy_tex_retire(c->tex, c->tw, c->th);
        c->tex = gcopy_tex_get(tw, th);
    }
    c->w = ow; c->h = oh; c->tw = tw; c->th = th; c->pad = uw != 0; c->fmt = fmt; c->depth = depth; c->texfmt = gcopy_texfmt(fmt, depth);
    c->stride = (g_bp[0x4D] & 0x3FF) * 32; c->used = frame_no;
    glBindFramebuffer(GL_FRAMEBUFFER, gcopy_fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, c->tex, 0);
    glViewport(0, 0, uw ? tw : ow, uw ? th : oh);
    glDisable(GL_SCISSOR_TEST); glDisable(GL_DEPTH_TEST); glDisable(GL_BLEND); glDisable(GL_CULL_FACE);
    glColorMask(1, 1, 1, 1); glDepthMask(GL_FALSE);
    if (gk) { glClearColor(zc[0], zc[1], zc[2], zc[3]); glClear(GL_COLOR_BUFFER_BIT); }
    glDisable(GL_CLIP_DISTANCE0);
    glUseProgram(gcopy_prog);
    glActiveTexture(GL_TEXTURE9); glBindTexture(GL_TEXTURE_2D, depth ? gpu_depth : gpu_color);
    glUniform1i(gcu_src, 9);
    glUniform4i(gcu_a, half ? x0 / 2 : x0, half ? y0 / 2 : y0, half, depth);
    glUniform4i(gcu_b, fmt, no_alpha, intensity, gpu_scale);
    glUniform4i(gcu_c, EFB_W, EFB_H, EFB_H * gpu_scale, uw);
    glBindVertexArray(gcopy_vao);
    glDrawArrays(GL_TRIANGLES, 0, 3);


    if (gpu_glsafe) glBindTexture(GL_TEXTURE_2D, 0);
    glActiveTexture(GL_TEXTURE0);
    }
    gs_valid = 0;

    TexEnt *t = &c->te;
    memset(t, 0, sizeof *t);
    t->key[0] = dst; t->key[1] = (u32)ow; t->key[2] = (u32)oh; t->key[3] = (u32)c->texfmt;
    t->key[1] = (u32)tw; t->key[2] = (u32)th;
    t->w = tw; t->h = th; t->gl = c->tex; t->hash = ++g_copy_gen; t->checked = t->used = frame_no;
    c->ram_sum = gcopy_sum(c);
    g_gpu_copies++; g_efb_copies++;
    gpuprof_mark(2, 0);
    gcopy_relist();
    return 1;
}


static void gcopy_materialise(GCopy *c) {
    static u8 *buf, *src; static size_t cap;
    size_t need = (size_t)c->w * c->h * 4;
    if (cap < need) { free(buf); free(src); cap = need; buf = malloc(cap); src = malloc(cap); }
    gpu_invalidate_state();
#ifdef SENTINEL_VK
    if (vkr) vkr_read_tex(c->tex, 0, 0, c->w, c->h, buf); else
#endif
    { glBindFramebuffer(GL_FRAMEBUFFER, gcopy_fbo);
      glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, c->tex, 0);
      glReadPixels(0, 0, c->w, c->h, GL_RGBA, GL_UNSIGNED_BYTE, buf); }
    gs_valid = 0;
    if (c->xfb) { xfb_rgba_to_ram(buf, c->w, c->h, c->w * 4, c->dst); c->xdirty = 0; c->ram_sum = gcopy_sum(c); return; }
    int f = c->fmt;
    for (size_t i = 0; i < (size_t)c->w * c->h; i++) {
        const u8 *t = buf + 4 * i; u8 *o = src + 4 * i;
        o[0] = t[0]; o[1] = t[1]; o[2] = t[2]; o[3] = t[3];
        if (f == 3 && c->depth) { o[0] = t[3]; o[1] = t[0]; }
        else if (f == 3) { o[0] = t[0]; o[3] = t[3]; }
        else if (f == 11) { if (c->depth) { o[1] = t[3]; o[0] = t[0]; } else { o[0] = t[3]; o[1] = t[0]; } }
        else if (f == 12) { o[1] = t[3]; o[2] = t[0]; }
        else if (f == 7) o[3] = t[0];
        else if (f == 9) o[1] = t[0];
        else if (f == 10) o[2] = t[0];
    }
    efb_pack_to_ram(src, c->w, c->h, f, c->depth, c->dst, c->stride);
}

static u32 gpu_tex_texel(GLuint tex, int x, int y) {
    u8 px[4] = {0};
    gpu_invalidate_state();
#ifdef SENTINEL_VK
    if (vkr) vkr_read_tex(tex, x, y, 1, 1, px); else
#endif
    { glBindFramebuffer(GL_FRAMEBUFFER, gcopy_fbo);
      glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex, 0);
      glReadPixels(x, y, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, px); }
    gs_valid = 0;
    return (u32)px[0] << 24 | (u32)px[1] << 16 | (u32)px[2] << 8 | px[3];
}

void render_ram_written(u32 addr, u32 len) {
    if (efbq_n) render_copies_resolve();
    u32 a = addr & 0x01FFFFFF;
    for (int i = 0; i < NGCOPY; i++) {
        GCopy *c = &gcopies[i];
        if (!c->tex || c->ram_only) continue;
        u32 d = c->dst & 0x01FFFFFF, n = c->stride * (u32)((c->h + 7) / 4 + 1);
        if (a < d + n && d < a + len) { gcopy_tex_retire(c->tex, c->tw, c->th); memset(c, 0, sizeof *c); }
    }
    gcopy_relist();
}

static int gcopy_live[NGCOPY], ngcopy_live, gcopy_any_ro;
static void gcopy_relist(void) {
    ngcopy_live = 0;
    for (int i = 0; i < NGCOPY; i++) if (gcopies[i].tex && !gcopies[i].ram_only) gcopy_live[ngcopy_live++] = i;
}









static GLuint gpal_prog; static GLint gpu_pal_src, gpu_pal_a, gpu_pal_p; static int gpal_on = -1;
unsigned long long g_gpu_copy_pal, g_gpu_copy_pal_draws;
static struct { GLuint tex; int w, h, mode; unsigned src_gen; u32 pal[256]; TexEnt te; } gpals[NGCOPY];
static const char *gpu_pal_fs =
    "#version 330 core\n"
    "uniform sampler2D u_src;\n"
    "uniform ivec4 u_a;   /* x: 4 = C4 from an I4 copy (index = texel >> 4), 8 = C8 from an I8 copy (index = texel) */\n"
    "uniform ivec4 u_pal[64];   /* 256 palette entries R << 24 | G << 16 | B << 8 | A, four per vector */\n"
    "out vec4 o;\n"
    "void main() {\n"
    "  int r = int(texelFetch(u_src, ivec2(gl_FragCoord.xy), 0).r * 255.0 + 0.5);\n"
    "  int i = u_a.x == 4 ? r >> 4 : r;\n"
    "  int e = u_pal[i >> 2][i & 3];\n"
    "  o = vec4(float((e >> 24) & 255), float((e >> 16) & 255), float((e >> 8) & 255), float(e & 255)) / 255.0;\n"
    "}\n";
static int gpal_enabled(void) {
    if (gpal_on < 0) { const char *e = getenv("GPU_COPY_PALETTE"); gpal_on = !(e && atoi(e) == 0); }
    if (gpal_on > 0 && !vkr && !gpal_prog) {
        GLuint pr = glCreateProgram();
        glAttachShader(pr, gpu_shader(GL_VERTEX_SHADER, gpu_copy_vs));
        glAttachShader(pr, gpu_shader(GL_FRAGMENT_SHADER, gpu_pal_fs));
        glLinkProgram(pr);
        GLint ok; glGetProgramiv(pr, GL_LINK_STATUS, &ok);
        if (!ok) { fprintf(stderr, "[gl] palette shader link failed: copies read as colour-index textures go through RAM\n"); gpal_on = 0; return 0; }
        gpal_prog = pr; gpu_pal_src = glGetUniformLocation(pr, "u_src"); gpu_pal_a = glGetUniformLocation(pr, "u_a");
        gpu_pal_p = glGetUniformLocation(pr, "u_pal");
    }
    return gpal_on > 0;
}

static TexEnt *gpal_get(int k, GCopy *c, int fmt, u32 tlut_addr, int tlut_fmt) {
    int mode = fmt == 8 ? 4 : 8, n = fmt == 8 ? 16 : 256;
    u32 pal[256]; memset(pal, 0, sizeof pal);
    for (int i = 0; i < n; i++) { u8 o[4]; tlut_color(tlut_addr, tlut_fmt, (u32)i, o); pal[i] = (u32)o[0] << 24 | (u32)o[1] << 16 | (u32)o[2] << 8 | o[3]; }
    __typeof__(&gpals[0]) g = &gpals[k];
    g_gpu_copy_pal++;
    if (g->tex && g->w == c->w && g->h == c->h && g->mode == mode && g->src_gen == c->te.hash && !memcmp(g->pal, pal, sizeof pal)) {
        g->te.checked = g->te.used = frame_no; return &g->te; }
    if (g->tex && (g->w != c->w || g->h != c->h)) { gcopy_tex_retire(g->tex, g->w, g->h); g->tex = 0; }
    if (!g->tex) { g->tex = gcopy_tex_get(c->w, c->h); g->w = c->w; g->h = c->h; }
    gpu_invalidate_state();
#ifdef SENTINEL_VK
    if (vkr) { if (!vkr_pal_draw(g->tex, c->tex, mode, pal, g->w, g->h)) return 0; } else
#endif
    {
    glBindFramebuffer(GL_FRAMEBUFFER, gcopy_fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, g->tex, 0);
    glViewport(0, 0, g->w, g->h);
    glDisable(GL_SCISSOR_TEST); glDisable(GL_DEPTH_TEST); glDisable(GL_BLEND); glDisable(GL_CULL_FACE);
    glColorMask(1, 1, 1, 1); glDepthMask(GL_FALSE);
    glDisable(GL_CLIP_DISTANCE0);
    glUseProgram(gpal_prog);
    glActiveTexture(GL_TEXTURE9); glBindTexture(GL_TEXTURE_2D, c->tex);
    glUniform1i(gpu_pal_src, 9); glUniform4i(gpu_pal_a, mode, 0, 0, 0); glUniform4iv(gpu_pal_p, 64, (const GLint *)pal);
    glBindVertexArray(gcopy_vao);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    if (gpu_glsafe) glBindTexture(GL_TEXTURE_2D, 0);
    glActiveTexture(GL_TEXTURE0);
    }
    gs_valid = 0;
    g_gpu_copy_pal_draws++; gpuprof_mark(3, 0);
    g->mode = mode; g->src_gen = c->te.hash; memcpy(g->pal, pal, sizeof pal);
    TexEnt *t = &g->te; memset(t, 0, sizeof *t);
    t->key[0] = c->dst; t->key[1] = (u32)g->w; t->key[2] = (u32)g->h; t->key[3] = (u32)fmt;
    t->w = g->w; t->h = g->h; t->gl = g->tex; t->hash = ++g_copy_gen; t->checked = t->used = frame_no;
    return t;
}


static void gpu_xfb_keep(void) {
    u32 dst = gx_ram_addr(g_bp[0x4B]);
    for (int i = 0; i < NGCOPY; i++) if (gcopies[i].dst == dst && gcopies[i].tex && !gcopies[i].xfb) return;
    for (int i = 0; i < NGCOPY; i++) if (gcopies[i].dst == dst && gcopies[i].ram_only) { gcopies[i].ram_only = 0; }
    if (!gpu_efb_copy(6u << 4)) return;
    for (int i = 0; i < NGCOPY; i++) if (gcopies[i].dst == dst && gcopies[i].tex) { gcopies[i].xfb = 1; gcopies[i].xdirty = 1; break; }
}
static int gcopy_xfb_read(u32 dst, u8 *out, int w, int h) {
    for (int k = 0; k < ngcopy_live; k++) { GCopy *c = &gcopies[gcopy_live[k]];
        if (!c->tex || !c->xfb || c->dst != dst || c->w != w || c->h != h) continue;
        gpu_invalidate_state();
#ifdef SENTINEL_VK
        if (vkr) vkr_read_tex(c->tex, 0, 0, w, h, out); else
#endif
        { glBindFramebuffer(GL_FRAMEBUFFER, gcopy_fbo);
          glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, c->tex, 0);
          glReadPixels(0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE, out); }
        gs_valid = 0;
        return 1;
    }
    return 0;
}
static void gcopy_xfb_flush(u32 addr, u32 n) {



    #define XOV(i) (xfbr[i].len && xfbr[i].dirty && addr < xfbr[i].dst + xfbr[i].len && addr + n > xfbr[i].dst)
    int todo[8], nt = 0;
    for (int i = 0; i < 8; i++) if (XOV(i)) {
        if (xfbr_sum(xfbr[i].dst, xfbr[i].w, xfbr[i].h) != xfbr[i].sum) {
            for (int k = 0; k < ngcopy_live; k++) { GCopy *c = &gcopies[gcopy_live[k]]; if (c->xfb && c->dst == xfbr[i].dst) c->xdirty = 0; }
            xfbr[i].len = 0; xfbr[i].dirty = 0;
        } else todo[nt++] = i;
    }
    #undef XOV
    for (int t = 0; t < nt; t++) { int i = todo[t], have = 0;
        for (int k = 0; k < ngcopy_live; k++) { GCopy *c = &gcopies[gcopy_live[k]];
            if (c->tex && c->xfb && c->dst == xfbr[i].dst) { if (c->xdirty) gcopy_materialise(c); have = 1; } }
        if (!have) { xfbr[i].len = 0; xfbr[i].dirty = 0; }
    }
    for (int t = 0; t < nt; t++) { int i = todo[t]; if (xfbr[i].len) { xfbr[i].dirty = 0; xfbr[i].sum = xfbr_sum(xfbr[i].dst, xfbr[i].w, xfbr[i].h); } }
}
static int gcopy_live_at(u32 addr) {
    if (gcopy_on <= 0) return 0;
    for (int k = 0; k < ngcopy_live; k++) { GCopy *c = &gcopies[gcopy_live[k]]; if (c->tex && !c->ram_only && c->dst == addr) return 1; }
    return 0;
}
static TexEnt *gcopy_lookup(u32 addr, int w, int h, int fmt, u32 tlut_addr, int tlut_fmt) {
    if (smallc_n) smallc_read(addr, w, h, fmt);
    { static int ct = -1; if (ct < 0) ct = getenv("COPY_TIMES") != NULL;
      if (ct) for (int i = 0; i < NGCOPY; i++) { GCopy *c = &gcopies[i]; u32 n = c->stride * (u32)((c->h + 3) / 4);
          if (c->dst && addr >= c->dst && addr < c->dst + n) { fprintf(stderr, "[copyread] frame %d copy %08x %dx%d f%d stride %u%s: read +%u %dx%d f%d\n",
              frame_no, c->dst, c->w, c->h, c->texfmt, c->stride, c->ram_only ? " ram" : "", addr - c->dst, w, h, fmt); break; } } }



    if (gcopy_on > 0 && gcopy_any_ro) for (int i = 0; i < NGCOPY; i++) { GCopy *c = &gcopies[i];
        if (c->ram_only && c->dst == addr) { if (!(c->rw == w && c->rh == h && c->rfmt == fmt)) { int u = frame_no + (60 << (c->ro_n < 6 ? c->ro_n : 6));
            if (u > c->ro_until) c->ro_until = u; c->ro_ok = 0; } else c->ro_ok = 1; break; } }
    if (gcopy_on <= 0 || !ngcopy_live) return 0;
    for (int k = 0; k < ngcopy_live; k++) {
        GCopy *c = &gcopies[gcopy_live[k]];
        if (!c->tex || c->ram_only || c->dst != addr || c->xfb) continue;
        if (c->tw == w && c->th == h && c->texfmt == fmt) {
            if ((c->tw == c->w && c->th == c->h) || c->pad) { c->te.checked = c->te.used = frame_no; g_gpu_copy_hits++; return &c->te; }
            if (gcont_rest_zero(c->dst, c->w, c->h, w, h, fmt)) {
                c->te.checked = c->te.used = frame_no; g_gpu_copy_hits++; g_gpu_copy_container++; return &c->te; }
            gcont_forget(c->dst);
        } else if (gcont_enabled() && c->texfmt == fmt && c->tw == c->w && c->th == c->h &&
                   gcont_shape_ok(c->w, c->h, w, h, fmt, c->stride) && gcont_rest_zero(c->dst, c->w, c->h, w, h, fmt)) {


            if (!gcont_find(c->dst, fmt) && ngcont < NGCONT) {
                GCont *k = &gconts[ngcont++]; k->dst = c->dst; k->w = w; k->h = h; k->fmt = fmt; k->cw = c->w; k->ch = c->h;
                static int nrep; if (nrep++ < 8) fprintf(stderr, "[render] GPU copy at %08x (%dx%d format %d) is the top-left of a %dx%d texture: "
                    "later copies there are drawn into one of that size, no RAM copy (v1.99p, GPU_COPY_CONTAINER=0 off)\n", c->dst, c->w, c->h, fmt, w, h);
            }
            if (gcopy_ram_unchanged(c)) { gcopy_materialise(c); g_gpu_copy_materialised++; }
            gcopy_tex_retire(c->tex, c->tw, c->th); memset(c, 0, sizeof *c);
            gcopy_relist();
            return 0;
        }
        if (c->tw == w && c->th == h && c->tw == c->w && c->th == c->h && ((c->texfmt == 0 && fmt == 8) || (c->texfmt == 1 && fmt == 9)) &&
            gpal_enabled()) { TexEnt *pt = gpal_get(gcopy_live[k], c, fmt, tlut_addr, tlut_fmt); if (pt) return pt; }

        if (c->tw != c->w || c->th != c->h) gcont_forget(c->dst);
        static int nrep;
        if (nrep++ < 8) fprintf(stderr, "[render] GPU copy at %08x (%dx%d copy format %d) read as %dx%d texture format %d: "
                                "materialised into RAM, this destination uses RAM copies for a while (v1.96: 60 frames, doubling)\n", addr, c->w, c->h, c->fmt, w, h, fmt);






        static int lone_on = -1; if (lone_on < 0) { const char *e = getenv("GPU_COPY_LONE"); lone_on = !(e && atoi(e) == 0); }
        int rep = !lone_on || (c->last_odd && frame_no - c->last_odd < 120) || c->tw != c->w || c->th != c->h;
        c->last_odd = frame_no ? frame_no : 1;
        if (gcopy_ram_unchanged(c) && !rep) { gcopy_materialise(c); g_gpu_copy_materialised++; g_gpu_copy_lone++; }
        else if (gcopy_ram_unchanged(c)) { gcopy_materialise(c); g_gpu_copy_materialised++; c->ram_only = 1; gcopy_any_ro = 1; c->ro_ok = 0; c->rw = c->w; c->rh = c->h; c->rfmt = c->texfmt;
                                      c->ro_until = frame_no + (60 << (c->ro_n < 6 ? c->ro_n : 6)); c->ro_n++; }
        else { gcopy_tex_retire(c->tex, c->tw, c->th); memset(c, 0, sizeof *c); }
        gcopy_relist();
        return 0;
    }
    return 0;
}











static const char *peekq_fs =
    "#version 330 core\n"
    "uniform sampler2D u_src;\n"
    "uniform ivec4 u_p;   /* x, y: the host pixel */\n"
    "out vec4 o;\n"
    "void main() {\n"
    "  uint b = floatBitsToUint(texelFetch(u_src, u_p.xy, 0).r);\n"
    "  o = vec4(float(b & 255u), float((b >> 8) & 255u), float((b >> 16) & 255u), float(b >> 24)) / 255.0;\n"
    "}\n";
static GLuint peekq_prog, peekq_tex, peekq_fbo, peekq_vao; static GLint peekq_u_src, peekq_u_p; static int peekq_direct = -1;

static int peekq_depth_init(void) {
    if (peekq_direct < 0) { const char *e = getenv("PEEK_DEPTH_DIRECT"); peekq_direct = e && atoi(e) > 0; }
    if (peekq_direct) return 0;
    if (peekq_prog) return 1;
    GLuint pr = glCreateProgram();
    glAttachShader(pr, gpu_shader(GL_VERTEX_SHADER, gpu_copy_vs));
    glAttachShader(pr, gpu_shader(GL_FRAGMENT_SHADER, peekq_fs));
    glLinkProgram(pr);
    GLint ok; glGetProgramiv(pr, GL_LINK_STATUS, &ok);
    if (!ok) { fprintf(stderr, "[gl] late peeks: the depth shader does not link - the depth buffer is read directly\n"); peekq_direct = 1; return 0; }
    peekq_prog = pr;
    peekq_u_src = glGetUniformLocation(pr, "u_src"); peekq_u_p = glGetUniformLocation(pr, "u_p");
    glGenVertexArrays(1, &peekq_vao);
    glGenTextures(1, &peekq_tex);
    glBindTexture(GL_TEXTURE_2D, peekq_tex);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 1, 1, 0, GL_RGBA, GL_UNSIGNED_BYTE, 0);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, 0);
    glGenFramebuffers(1, &peekq_fbo);
    glBindFramebuffer(GL_FRAMEBUFFER, peekq_fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, peekq_tex, 0);
    return 1;
}
#define PEEKQ_N 32
#define PEEKQ_VKSLOT 64
typedef struct { int x, y, z, keep_a; unsigned epoch; GLsync fence; unsigned long long vkser; double ready_at, t0; } PeekQ;
static PeekQ peekq[PEEKQ_N]; static GLuint peekq_pbo[PEEKQ_N]; static int peekq_head, peekq_n;
static int peekq_unflushed;
unsigned long long g_peekq_reads, g_peekq_waited;
void gx_peek_answer(int x, int y, int z, u32 val);
extern unsigned g_peek_epoch;
u32 render_efb_peek(u32 addr);
int render_peeks_pending(void) { return peekq_n; }

static int peekq_take(int wait) {
    PeekQ *e = &peekq[peekq_head];
    u8 px[4]; int have = 0;
    if (e->ready_at > perf_now()) { if (!wait) return 0; usleep((useconds_t)((e->ready_at - perf_now()) * 1e6)); }
#ifdef SENTINEL_VK
    if (vkr) {
        if (!vkr_peek_done(e->vkser)) {
            if (!wait) {
                if (perf_now() - e->t0 > 0.008) { gpu_invalidate_state(); if (vkr_peek_kick(e->vkser)) gs_valid = 0; }
                return 0;
            }
            g_peekq_waited++;
        }
        const void *m = vkr_peek_map(PEEKQ_VKSLOT + peekq_head, e->vkser);
        if (m) { memcpy(px, m, 4); have = 1; }
    } else
#endif
    {
        GLenum r = glClientWaitSync(e->fence, 0, 0);
        if (r == GL_TIMEOUT_EXPIRED) { if (!wait) return 0; g_peekq_waited++; glClientWaitSync(e->fence, GL_SYNC_FLUSH_COMMANDS_BIT, 5000000000ull); }
        glDeleteSync(e->fence); e->fence = 0;
        glBindBuffer(GL_PIXEL_PACK_BUFFER, peekq_pbo[peekq_head]);
        const u8 *m = (const u8 *)glMapBufferRange(GL_PIXEL_PACK_BUFFER, 0, 4, GL_MAP_READ_BIT);
        if (m) { memcpy(px, m, 4); have = 1; glUnmapBuffer(GL_PIXEL_PACK_BUFFER); }
        glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);
    }
    if (have && e->epoch == g_peek_epoch) {
        u32 val;
        if (e->z) { float f; memcpy(&f, px, 4); double d = f * 16777215.0 + 0.5; val = d <= 0 ? 0 : d >= 16777215.0 ? 0xFFFFFFu : (u32)d; }
        else val = (e->keep_a ? (u32)px[3] : 0xFFu) << 24 | (u32)px[0] << 16 | (u32)px[1] << 8 | px[2];
        gx_peek_answer(e->x, e->y, e->z, val);
        { static int dbg = -1; if (dbg < 0) dbg = getenv("PEEK_DEBUG") != NULL;
          if (dbg) fprintf(stderr, "[peek] the %s read at %d,%d = %08x arrived %.1f ms after it was started\n", e->z ? "depth" : "colour", e->x, e->y, val, (perf_now() - e->t0) * 1000); }
    }
    peekq_head = (peekq_head + 1) % PEEKQ_N; peekq_n--;
    return 1;
}
void render_peeks_poll(void) {
    if (peekq_unflushed) { if (!vkr) glFlush(); peekq_unflushed = 0; }
    while (peekq_n && peekq_take(0)) {}
}
void render_peeks_finish(void) { if (peekq_n) gpu_invalidate_state(); while (peekq_n) peekq_take(1); }
static void peekq_start(int x, int y, int z) {
    while (peekq_n && peekq_take(0)) {}
    if (peekq_n == PEEKQ_N) peekq_take(1);
    gpu_invalidate_state();
    int S = gpu_scale, H = EFB_H * S, slot = (peekq_head + peekq_n) % PEEKQ_N;
    PeekQ *e = &peekq[slot];
    memset(e, 0, sizeof *e);
    e->x = x; e->y = y; e->z = z; e->keep_a = (g_bp[0x43] & 7) == 1;
    e->t0 = perf_now(); e->epoch = g_peek_epoch;
#ifdef SENTINEL_VK
    if (vkr) {
        e->vkser = vkr_peek_read(PEEKQ_VKSLOT + slot, z, x * S, H - 1 - y * S);
        if (!e->vkser) { gs_valid = 0; render_efb_peek((u32)z << 22 | (u32)y << 12 | (u32)x << 2); return; }
    } else
#endif
    {
        if (!peekq_pbo[slot]) {
            glGenBuffers(1, &peekq_pbo[slot]);
            glBindBuffer(GL_PIXEL_PACK_BUFFER, peekq_pbo[slot]);
            glBufferData(GL_PIXEL_PACK_BUFFER, 16, 0, GL_STREAM_READ);
        } else glBindBuffer(GL_PIXEL_PACK_BUFFER, peekq_pbo[slot]);
        if (z && peekq_depth_init()) {
            glBindFramebuffer(GL_FRAMEBUFFER, peekq_fbo);
            glViewport(0, 0, 1, 1);
            glDisable(GL_SCISSOR_TEST); glDisable(GL_DEPTH_TEST); glDisable(GL_BLEND); glDisable(GL_CULL_FACE);
            glColorMask(1, 1, 1, 1); glDepthMask(GL_FALSE);
            glDisable(GL_CLIP_DISTANCE0);
            glUseProgram(peekq_prog);
            glActiveTexture(GL_TEXTURE9); glBindTexture(GL_TEXTURE_2D, gpu_depth);
            glUniform1i(peekq_u_src, 9);
            glUniform4i(peekq_u_p, x * S, H - 1 - y * S, 0, 0);
            glBindVertexArray(peekq_vao);
            glDrawArrays(GL_TRIANGLES, 0, 3);
            if (gpu_glsafe) glBindTexture(GL_TEXTURE_2D, 0);
            glActiveTexture(GL_TEXTURE0);
            glReadPixels(0, 0, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, 0);
        } else {
            glBindFramebuffer(GL_FRAMEBUFFER, gpu_fbo);
            if (z) glReadPixels(x * S, H - 1 - y * S, 1, 1, GL_DEPTH_COMPONENT, GL_FLOAT, 0);
            else glReadPixels(x * S, H - 1 - y * S, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, 0);
        }
        glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);
        e->fence = glFenceSync(GL_SYNC_GPU_COMMANDS_COMPLETE, 0);
        peekq_unflushed = 1;
    }
    { static int dl = -1; if (dl < 0) dl = getenv("PEEK_TEST_DELAY_MS") ? atoi(getenv("PEEK_TEST_DELAY_MS")) : 0;
      if (dl) e->ready_at = perf_now() + dl / 1000.0; }
    gs_valid = 0;
    peekq_n++; g_peekq_reads++;
}






static GLuint xc_tex; static int xc_w, xc_h;
static void gpu_xc_part(int x0, int y0, int w, int h, int line, int clear) {
    int S = gpu_scale, W = EFB_W * S, H = EFB_H * S;
    gpu_invalidate_state();
    VK_HOOK(vkr_xc_part(x0, y0, w, h, line, clear); gs_valid = 0; return);
    if (!xc_fbo || xc_w != W || xc_h != H) {
        if (!xc_tex) glGenTextures(1, &xc_tex);
        glBindTexture(GL_TEXTURE_2D, xc_tex);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, W, H, 0, GL_RGBA, GL_UNSIGNED_BYTE, 0);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        if (!xc_fbo) glGenFramebuffers(1, &xc_fbo);
        glBindFramebuffer(GL_FRAMEBUFFER, xc_fbo);
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, xc_tex, 0);
        glDisable(GL_SCISSOR_TEST); glColorMask(1, 1, 1, 1); glClearColor(0, 0, 0, 1); glClear(GL_COLOR_BUFFER_BIT);
        xc_w = W; xc_h = H;
    }
    if (clear) { glBindFramebuffer(GL_FRAMEBUFFER, xc_fbo); glDisable(GL_SCISSOR_TEST); glColorMask(1, 1, 1, 1); glClearColor(0, 0, 0, 1); glClear(GL_COLOR_BUFFER_BIT); }
    if (x0 < 0) x0 = 0;
    if (w > EFB_W - x0) w = EFB_W - x0;
    if (h > EFB_H - y0) h = EFB_H - y0;
    if (h > EFB_H - line) h = EFB_H - line;
    if (w > 0 && h > 0) {
        glBindFramebuffer(GL_READ_FRAMEBUFFER, gpu_fbo);
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, xc_fbo);
        glDisable(GL_SCISSOR_TEST); glColorMask(1, 1, 1, 1);
        glBlitFramebuffer(x0 * S, H - (y0 + h) * S, (x0 + w) * S, H - y0 * S, 0, H - (line + h) * S, w * S, H - line * S,
                          GL_COLOR_BUFFER_BIT, GL_NEAREST);
    }
    glBindFramebuffer(GL_FRAMEBUFFER, gpu_fbo);
    gpu_invalidate_state();
}
static int gpu_present_xc;









volatile int gpu_pause_req, gpu_pause_ok;
static int gpu_last_xc;
static GLuint pause_fbo, pause_tex; static int pause_w, pause_h;
static void gpu_pause_take(void) {
    GLuint src = gpu_present_xc && xc_fbo ? xc_fbo : gpu_fbo;
    int W = EFB_W * gpu_scale, H = EFB_H * gpu_scale;
    if (!pause_fbo || pause_w != W || pause_h != H) {
        if (!pause_tex) glGenTextures(1, &pause_tex);
        glBindTexture(GL_TEXTURE_2D, pause_tex);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, W, H, 0, GL_RGBA, GL_UNSIGNED_BYTE, 0);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        if (!pause_fbo) glGenFramebuffers(1, &pause_fbo);
        glBindFramebuffer(GL_FRAMEBUFFER, pause_fbo);
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, pause_tex, 0);
        pause_w = W; pause_h = H;
    }
    glBindFramebuffer(GL_READ_FRAMEBUFFER, src); glBindFramebuffer(GL_DRAW_FRAMEBUFFER, pause_fbo);
    glDisable(GL_SCISSOR_TEST); glColorMask(1, 1, 1, 1);
    glBlitFramebuffer(0, 0, W, H, 0, 0, W, H, GL_COLOR_BUFFER_BIT, GL_NEAREST);
    glBindFramebuffer(GL_FRAMEBUFFER, gpu_fbo); gpu_invalidate_state();
}
int gpu_present_again(void) {
    if (!gpu || !g_render_enabled) return 0;
    int keep = gpu_present_xc; gpu_present_xc = gpu_last_xc;
    VK_HOOK(vkr_present(); gpu_present_xc = keep; return 1);
    if (!render_gl_present) { gpu_present_xc = keep; return 0; }
    gpu_invalidate_state();
    render_gl_present(gpu_pause_ok && pause_fbo ? pause_fbo : gpu_present_xc && xc_fbo ? xc_fbo : gpu_fbo, EFB_W * gpu_scale, EFB_H * gpu_scale);
    gpu_present_xc = keep;
    glBindFramebuffer(GL_FRAMEBUFFER, gpu_fbo); glBindVertexArray(gpu_vao); gpu_invalidate_state();
    return 1;
}
static void gpu_present(void) {
    {

        static int f = -2, ms; static unsigned n;
        if (f == -2) { const char *e = getenv("GX_DELAY"); f = -1; if (e && sscanf(e, "%d:%d", &f, &ms) != 2) f = -1; }
        if (f >= 0 && ++n == (unsigned)f) {
            extern u32 g_vi_fields; u32 v0 = g_vi_fields;
#ifdef _WIN32
            void __stdcall Sleep(unsigned long); Sleep((unsigned long)ms);
#else
            struct timespec ts = {ms / 1000, (long)(ms % 1000) * 1000000L}; nanosleep(&ts, 0);
#endif
            fprintf(stderr, "[gx] GX_DELAY: the GPU stopped %d ms at frame %d; the game's clock moved %u VI fields meanwhile\n",
                    ms, f, g_vi_fields - v0);
        }
    }
    {


        static int need = -1; static unsigned n; static const char *mark;
        if (need < 0) { mark = getenv("GPU_START_MARK"); const char *e = getenv("START_OK_FRAMES");
                        need = mark && *mark ? (e && atoi(e) > 0 ? atoi(e) : 120) : 0; }
        if (need && ++n >= (unsigned)need) {
            int ok = remove(mark) == 0; const char *api = "OpenGL";
            VK_HOOK(api = "Vulkan");
            fprintf(stderr, "[gpu] start-up OK after %u pictures (%s)%s\n", n, api,
                    ok ? "" : " - the start marker could not be removed");
            need = 0;
        }
    }
    gpu_invalidate_state();
    gpu_last_xc = gpu_present_xc;
    if (gpu_pause_req) {
        int vk = 0; VK_HOOK(vk = 1; vkr_pause_take());
        if (!vk) gpu_pause_take();
        gpu_pause_ok = 1; gpu_pause_req = 0;
    }
    gpuprof_frame_end();
    VK_HOOK(vkr_present(); return);
    double t0 = perf_now();
    if (render_gl_present && !jump_ff_skip()) gl_window_present(gpu_present_xc && xc_fbo ? xc_fbo : gpu_fbo, EFB_W * gpu_scale, EFB_H * gpu_scale);
    else glFinish();
    gpu_query_frame();



    {   static unsigned long long lastp; unsigned long long dp = g_gpu_prims - lastp; lastp = g_gpu_prims;
        if (spec_pump(dp)) { glBindFramebuffer(GL_FRAMEBUFFER, gpu_fbo); glBindVertexArray(gpu_vao); gpu_invalidate_state(); } }

    static double last; static int all = -1, logged; static unsigned fno;
    double now = perf_now(), d = (now - t0) * 1000, fr = last ? (now - last) * 1000 : 0;
    last = now; fno++;
    if (all < 0) all = getenv("FRAMEFIRSTS") && atoi(getenv("FRAMEFIRSTS"));
    int any = ff.prog || ff.combo || ff.tex || ff.copyalloc;
    unsigned long long sb = atomic_exchange(&g_spec_built_now, 0), sus = atomic_exchange(&g_spec_built_us, 0);
    if (((d > 40 && logged < 100) || (all && any)) && (logged++, 1))
        fprintf(stderr, "[slow] frame %u: present %.0f ms (frame %.0f ms); new this frame: %d program(s) first drawn, "
                "%d program+blend/depth combination(s) first used, %d texture(s) created (%d HD, %.1f MB, largest %dx%d), "
                "%d screen-copy texture(s) allocated; shader thread meanwhile: %llu built (%.0f ms), %d queued\n", fno, d, fr,
                ff.prog, ff.combo, ff.tex, ff.texhd, ff.mb, ff.maxw, ff.maxh, ff.copyalloc, sb, sus / 1000.0, spec_queue_len());
    memset(&ff, 0, sizeof ff);
}


static void gpu_show_rgba(int w, int h, const u8 *rgba) {
    VK_HOOK(vkr_show_rgba(w, h, rgba); return);
    static GLuint tex, fbo; static int tw, th;
    int S = gpu_scale;
    gpu_xc_part(0, 0, 0, 0, 0, 0);
    gpu_invalidate_state();
    if (!tex) { glGenTextures(1, &tex); glGenFramebuffers(1, &fbo); }
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
    if (tw != w || th != h) {
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glBindFramebuffer(GL_FRAMEBUFFER, fbo);
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex, 0);
        tw = w; th = h;
    }
    int H = xc_h;
    glBindFramebuffer(GL_READ_FRAMEBUFFER, fbo);
    glBindFramebuffer(GL_DRAW_FRAMEBUFFER, xc_fbo);
    glDisable(GL_SCISSOR_TEST); glColorMask(1, 1, 1, 1);

    glBlitFramebuffer(0, 0, w, h, 0, H, w * S, H - h * S, GL_COLOR_BUFFER_BIT, GL_LINEAR);
    glBindFramebuffer(GL_FRAMEBUFFER, gpu_fbo);
    gpu_invalidate_state();
    int keep = gpu_present_xc;
    gpu_present_xc = 1;
    gpu_present();
    gpu_present_xc = keep;
}




#include "postfx.inc"
static void write_png_px(const char *path, int w, int h, const u8 *px, int rowbytes);
#ifdef SENTINEL_VK
int vkr_filter_test(int f, float str, const float *adj, const char *vs_src, const char *fs_src, int dw, int dh, void *out);
#endif
int render_pf_test(const char *spec) {
    char name[32] = "", out[1024] = ""; int w = 0, h = 0; float str = 1.0f;
    if (!spec || sscanf(spec, "%31[^:]:%d:%d:%1023[^:]:%f", name, &w, &h, out, &str) < 4 || w <= 0 || h <= 0) return 0;
    int f = !strcmp(name, "adjust") ? PF_ADJ : pf_parse(name);
    float adj[8] = {0}; { int v[PA_N] = {0}; const char *e = getenv("PF_TEST_ADJ");
      if (e) sscanf(e, "%d,%d,%d,%d,%d,%d,%d", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5], &v[6]); pf_adj_set(v, adj); }
    u8 *px = malloc((size_t)w * h * 4), *top = malloc((size_t)w * h * 4); int ok = 0;
    if (!px || !top || !f) { free(px); free(top); return 0; }
#ifdef SENTINEL_VK
    if (vkr) ok = vkr_filter_test(f, str, adj, pf_vs, pf_fs[f], w, h, px);
    else
#endif
    if (gpu) {
        static PostFX p; GLuint tex, fbo;
        glGenTextures(1, &tex); glBindTexture(GL_TEXTURE_2D, tex);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, 0);
        glGenFramebuffers(1, &fbo); glBindFramebuffer(GL_DRAW_FRAMEBUFFER, fbo);
        glFramebufferTexture2D(GL_DRAW_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex, 0);
        GLuint src = gpu_present_xc && xc_fbo ? xc_fbo : gpu_fbo;
        gpu_flush_batch(); glDisable(GL_SCISSOR_TEST); glColorMask(1, 1, 1, 1);
        ok = pf_draw(&p, f, str, adj, src, 0, 0, EFB_W * gpu_scale, EFB_H * gpu_scale, fbo, 0, 0, w, h);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, fbo); glReadPixels(0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE, px);
        glBindFramebuffer(GL_FRAMEBUFFER, 0); glDeleteFramebuffers(1, &fbo); glDeleteTextures(1, &tex);
        gpu_invalidate_state();
    }
    if (ok) {
        for (int y = 0; y < h; y++) memcpy(top + (size_t)y * w * 4, px + (size_t)(h - 1 - y) * w * 4, (size_t)w * 4);
        write_png_px(out, w, h, top, w * 4);
        fprintf(stderr, "[filter] test: %s at %dx%d (%s) -> %s\n", f == PF_ADJ ? "adjustments" : pf_label[f], w, h, vkr ? "Vulkan" : "OpenGL", out);
    }
    free(px); free(top);
    return ok;
}
