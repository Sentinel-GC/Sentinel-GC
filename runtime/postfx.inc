











enum { PF_OFF, PF_CRT, PF_SCAN, PF_SMOOTH, PF_SHARP, PF_N };





#define PF_ADJ PF_N
#define PF_ALL (PF_N + 1)
enum { PA_BRIGHT, PA_CONTRAST, PA_GAMMA, PA_SAT, PA_WARM, PA_SHADOWS, PA_HIGHLIGHTS, PA_N };
static const char *pa_env[PA_N] = {"PIC_BRIGHTNESS", "PIC_CONTRAST", "PIC_GAMMA", "PIC_SATURATION", "PIC_WARMTH", "PIC_SHADOWS", "PIC_HIGHLIGHTS"};
static const char *pa_label[PA_N] = {"Brightness", "Contrast", "Gamma", "Saturation", "Warmth", "Shadows", "Highlights"};

static void pf_adj_set(const int v[PA_N], float out[8]) {
    out[0] = v[PA_BRIGHT] / 50.0f * 0.25f; out[1] = v[PA_CONTRAST] / 50.0f * 0.5f; out[2] = v[PA_GAMMA] / 50.0f;
    out[3] = v[PA_SAT] / 50.0f; out[4] = v[PA_WARM] / 50.0f; out[5] = v[PA_SHADOWS] / 50.0f; out[6] = v[PA_HIGHLIGHTS] / 50.0f; out[7] = 0;
}
static int pf_adj_neutral(const float a[8]) { for (int i = 0; i < 8; i++) if (a[i] != 0) return 0; return 1; }




static void pf_auto(const unsigned hist[256], int v[PA_N]) {
    unsigned long long n = 0; for (int i = 0; i < 256; i++) n += hist[i];
    if (!n) return;
    double p1 = 0, p50 = 0, p99 = 1; unsigned long long acc = 0; int got1 = 0, got50 = 0, got99 = 0;
    for (int i = 0; i < 256; i++) { acc += hist[i]; double f = (double)acc / n, x = (i + 0.5) / 256;
        if (!got1 && f >= 0.01) { p1 = x; got1 = 1; } if (!got50 && f >= 0.5) { p50 = x; got50 = 1; } if (!got99 && f >= 0.99) { p99 = x; got99 = 1; } }
    unsigned long long dark = 0, bright = 0; for (int i = 0; i < 21; i++) dark += hist[i]; for (int i = 243; i < 256; i++) bright += hist[i];
    double gv = p50 > 0.02 && p50 < 0.98 && (p50 < 0.35 || p50 > 0.6) ? log(p50) / log(0.45) : 1.0;
    gv = gv < 0.8 ? 0.8 : gv > 1.4 ? 1.4 : gv;
    double lg = log(gv) / log(2.0); v[PA_GAMMA] = (int)lround(lg * 50);
    double q1 = pow(p1, 1 / gv), q99 = pow(p99, 1 / gv), k = q99 - q1 > 0.05 ? 0.94 / (q99 - q1) : 1.0;
    k = k < 0.75 ? 0.75 : k > 1.5 ? 1.5 : k;
    v[PA_CONTRAST] = (int)lround((k - 1) / 0.5 * 50);
    double b = 0.03 - ((q1 - 0.5) * k + 0.5); b = b < -0.15 ? -0.15 : b > 0.15 ? 0.15 : b;
    v[PA_BRIGHT] = (int)lround(b / 0.25 * 50);
    v[PA_SHADOWS] = (double)dark / n > 0.25 ? 15 : 0;
    v[PA_HIGHLIGHTS] = (double)bright / n > 0.10 ? -15 : 0;
    for (int i = 0; i < PA_N; i++) { v[i] = v[i] < -50 ? -50 : v[i] > 50 ? 50 : v[i];
        if (i != PA_SAT && i != PA_WARM && abs(v[i]) < 4) v[i] = 0; }
}

static void pf_hist(const unsigned char *px, int w, int h, int stride, unsigned hist[256]) {
    memset(hist, 0, 256 * sizeof *hist);
    for (int y = 0; y < h; y += 4) for (int x = 0; x < w; x += 4) { const unsigned char *p = px + (size_t)y * stride + x * 4;
        hist[(p[0] * 77 + p[1] * 150 + p[2] * 29) >> 8]++; }
}
#include "picauto.inc"
static const char *pf_key[PF_N] = {"off", "crt", "scanlines", "smooth", "sharpen"};
static const char *pf_label[PF_N] = {"Off", "CRT TV", "Scanlines", "Smooth edges", "Sharpen"};

static int pf_parse(const char *s) {
    if (s) for (int i = 0; i < PF_N; i++) if (!strcmp(s, pf_key[i])) return i;
    return PF_OFF;
}
static float pf_strength_parse(const char *s) {
    return s && !strcmp(s, "low") ? 0.5f : s && !strcmp(s, "high") ? 1.6f : 1.0f;
}

#define PF_GLSL(...) "#version 330 core\n" #__VA_ARGS__
static const char *pf_vs = PF_GLSL(
    out vec2 uv;
    void main() { vec2 p = vec2(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0);
                  uv = p * 0.5 + 0.5; gl_Position = vec4(p, 0.0, 1.0); });
#define PF_HEAD "#version 330 core\nin vec2 uv; out vec4 o; uniform sampler2D src; uniform vec2 insz, outsz; uniform float str;\n" \
                "float luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }\n" \
                "uniform vec4 adj1, adj2;\n" \
                "vec3 pf_adj(vec3 c) {\n" \
                "  if (adj1 == vec4(0.0) && adj2 == vec4(0.0)) return c;\n" \
                "  c = pow(max(c, vec3(0.0)), vec3(exp2(-adj1.z)));\n" \
                "  float l = luma(c);\n" \
                "  c += adj2.y * 0.3 * (1.0 - smoothstep(0.0, 0.55, l)) * (1.0 - c);\n" \
                "  c += adj2.z * 0.3 * smoothstep(0.45, 1.0, l) * c;\n" \
                "  c = (c - 0.5) * (1.0 + adj1.y) + 0.5 + adj1.x;\n" \
                "  c = mix(vec3(luma(c)), c, 1.0 + adj1.w);\n" \
                "  c *= vec3(1.0 + 0.08 * adj2.x, 1.0, 1.0 - 0.08 * adj2.x);\n" \
                "  return clamp(c, 0.0, 1.0);\n" \
                "}\n"
static const char *pf_fs[PF_ALL] = {
    0,

    PF_HEAD
    "void main() {\n"
    "  vec2 c = uv * 2.0 - 1.0; c *= 1.0 + c.yx * c.yx * 0.035 * str; vec2 q = c * 0.5 + 0.5;\n"
    "  if (q.x < 0.0 || q.y < 0.0 || q.x > 1.0 || q.y > 1.0) { o = vec4(0, 0, 0, 1); return; }\n"
    "  vec3 col = texture(src, q).rgb;\n"
    "  float rows = insz.y, y = q.y * rows; float ppr = outsz.y / rows;\n"
    "  float sl = 0.5 + 0.5 * cos(6.2831853 * (fract(y - 0.25) - 0.5));\n"
    "  float depth = 0.45 * str * clamp((ppr - 1.2) / 1.5, 0.0, 1.0);\n"
    "  col *= 1.0 - depth * (1.0 - sl);\n"
    "  int m = int(mod(gl_FragCoord.x, 3.0)); vec3 mask = vec3(m == 0 ? 1.0 : 0.82, m == 1 ? 1.0 : 0.82, m == 2 ? 1.0 : 0.82);\n"
    "  col *= mix(vec3(1.0), mask, 0.6 * min(str, 1.0));\n"
    "  col *= 1.0 + 0.5 * depth + 0.08 * min(str, 1.0);\n"
    "  float v = 1.0 - 0.35 * str * dot(c, c) * 0.5; col *= clamp(v, 0.0, 1.0);\n"
    "  o = vec4(pf_adj(clamp(col, 0.0, 1.0)), 1.0);\n"
    "}\n",

    PF_HEAD
    "void main() {\n"
    "  vec3 col = texture(src, uv).rgb; float rows = insz.y, ppr = outsz.y / rows;\n"
    "  float sl = 0.5 + 0.5 * cos(6.2831853 * (fract(uv.y * rows - 0.25) - 0.5));\n"
    "  float depth = 0.5 * str * clamp((ppr - 1.2) / 1.5, 0.0, 1.0);\n"
    "  col *= (1.0 - depth * (1.0 - sl)) * (1.0 + 0.5 * depth);\n"
    "  o = vec4(pf_adj(clamp(col, 0.0, 1.0)), 1.0);\n"
    "}\n",

    PF_HEAD
    "void main() {\n"
    "  vec2 px = 1.0 / insz;\n"
    "  vec3 cM = texture(src, uv).rgb;\n"
    "  float lM = luma(cM), lNW = luma(texture(src, uv + vec2(-0.5, -0.5) * px).rgb), lNE = luma(texture(src, uv + vec2(0.5, -0.5) * px).rgb),\n"
    "        lSW = luma(texture(src, uv + vec2(-0.5, 0.5) * px).rgb), lSE = luma(texture(src, uv + vec2(0.5, 0.5) * px).rgb);\n"
    "  float lo = min(lM, min(min(lNW, lNE), min(lSW, lSE))), hi = max(lM, max(max(lNW, lNE), max(lSW, lSE)));\n"
    "  if (hi - lo < max(0.0312, hi * 0.125)) { o = vec4(pf_adj(cM), 1.0); return; }\n"
    "  vec2 dir = vec2(-((lNW + lNE) - (lSW + lSE)), (lNW + lSW) - (lNE + lSE));\n"
    "  float red = max((lNW + lNE + lSW + lSE) * 0.03125, 0.0078125);\n"
    "  dir = clamp(dir / (min(abs(dir.x), abs(dir.y)) + red), vec2(-8.0), vec2(8.0)) * px * (0.5 + 0.5 * str);\n"
    "  vec3 a = 0.5 * (texture(src, uv + dir * (1.0 / 3.0 - 0.5)).rgb + texture(src, uv + dir * (2.0 / 3.0 - 0.5)).rgb);\n"
    "  vec3 b = a * 0.5 + 0.25 * (texture(src, uv - dir * 0.5).rgb + texture(src, uv + dir * 0.5).rgb);\n"
    "  float lb = luma(b);\n"
    "  vec3 r = (lb < lo || lb > hi) ? a : b;\n"
    "  o = vec4(pf_adj(mix(cM, r, clamp(0.6 + 0.4 * str, 0.0, 1.0))), 1.0);\n"
    "}\n",

    PF_HEAD
    "void main() {\n"
    "  vec2 px = 1.0 / insz;\n"
    "  vec3 c = texture(src, uv).rgb, n = texture(src, uv + vec2(0, -px.y)).rgb, s = texture(src, uv + vec2(0, px.y)).rgb,\n"
    "       e = texture(src, uv + vec2(px.x, 0)).rgb, w = texture(src, uv + vec2(-px.x, 0)).rgb;\n"
    "  vec3 mn = min(c, min(min(n, s), min(e, w))), mx = max(c, max(max(n, s), max(e, w)));\n"
    "  vec3 amp = sqrt(clamp(min(mn, 2.0 - mx) / max(mx, vec3(1e-4)), 0.0, 1.0));\n"
    "  vec3 wt = -amp / mix(10.0, 5.0, clamp(str * 0.5, 0.0, 1.0));\n"
    "  o = vec4(pf_adj(clamp((c + wt * (n + s + e + w)) / (1.0 + 4.0 * wt), 0.0, 1.0)), 1.0);\n"
    "}\n",

    PF_HEAD
    "void main() { o = vec4(pf_adj(texture(src, uv).rgb), 1.0); }\n",
};

typedef struct {
    GLuint prog[PF_ALL], vao, tex, fbo; int tw, th; int failed[PF_ALL];
} PostFX;

static GLuint pf_compile(GLenum type, const char *src, char *log, int n) {
    GLuint s = glCreateShader(type); glShaderSource(s, 1, &src, 0); glCompileShader(s);
    GLint ok = 0; glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) { glGetShaderInfoLog(s, n, 0, log); glDeleteShader(s); return 0; }
    return s;
}
static int pf_build(PostFX *p, int f) {
    if (p->prog[f] || p->failed[f]) return p->prog[f] != 0;
    char log[512] = "";
    GLuint v = pf_compile(GL_VERTEX_SHADER, pf_vs, log, sizeof log), fr = v ? pf_compile(GL_FRAGMENT_SHADER, pf_fs[f], log, sizeof log) : 0;
    GLuint pr = 0;
    if (v && fr) {
        pr = glCreateProgram(); glAttachShader(pr, v); glAttachShader(pr, fr); glLinkProgram(pr);
        GLint ok = 0; glGetProgramiv(pr, GL_LINK_STATUS, &ok);
        if (!ok) { glGetProgramInfoLog(pr, sizeof log, 0, log); glDeleteProgram(pr); pr = 0; }
    }
    if (v) glDeleteShader(v);
    if (fr) glDeleteShader(fr);
    if (!pr) { p->failed[f] = 1; fprintf(stderr, "[filter] the %s filter could not be built (%s) - showing the picture unfiltered\n", pf_label[f], log); return 0; }
    p->prog[f] = pr;
    if (!p->vao) glGenVertexArrays(1, &p->vao);
    return 1;
}






static int pf_draw(PostFX *p, int f, float str, const float *adj, GLuint src_fbo, int sx, int sy, int sw, int sh,
                   GLuint dst_fbo, int dx, int dy, int dw, int dh) {
    if (f <= PF_OFF || f >= PF_ALL || sw <= 0 || sh <= 0 || !pf_build(p, f)) return 0;
    GLint act = 0, bound = 0; glGetIntegerv(GL_ACTIVE_TEXTURE, &act);
    glActiveTexture(GL_TEXTURE0 + 12); glGetIntegerv(GL_TEXTURE_BINDING_2D, &bound);
    if (!p->tex || p->tw != sw || p->th != sh) {
        if (!p->tex) { glGenTextures(1, &p->tex); glGenFramebuffers(1, &p->fbo); }
        glBindTexture(GL_TEXTURE_2D, p->tex);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, sw, sh, 0, GL_RGBA, GL_UNSIGNED_BYTE, 0);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, p->fbo);
        glFramebufferTexture2D(GL_DRAW_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, p->tex, 0);
        p->tw = sw; p->th = sh;
    }
    glBindFramebuffer(GL_READ_FRAMEBUFFER, src_fbo); glBindFramebuffer(GL_DRAW_FRAMEBUFFER, p->fbo);
    glBlitFramebuffer(sx, sy, sx + sw, sy + sh, 0, 0, sw, sh, GL_COLOR_BUFFER_BIT, GL_NEAREST);
    GLboolean bl = glIsEnabled(GL_BLEND), dt = glIsEnabled(GL_DEPTH_TEST), cf = glIsEnabled(GL_CULL_FACE);
    glDisable(GL_BLEND); glDisable(GL_DEPTH_TEST); glDisable(GL_CULL_FACE);
    glBindFramebuffer(GL_DRAW_FRAMEBUFFER, dst_fbo);
    glViewport(dx, dy, dw, dh);
#ifndef GL_CLIP_DISTANCE0
#define GL_CLIP_DISTANCE0 0x3000
#endif
    glDisable(GL_CLIP_DISTANCE0);
    glUseProgram(p->prog[f]);
    glBindTexture(GL_TEXTURE_2D, p->tex);
    glUniform1i(glGetUniformLocation(p->prog[f], "src"), 12);
    glUniform2f(glGetUniformLocation(p->prog[f], "insz"), (float)sw, (float)sh);
    glUniform2f(glGetUniformLocation(p->prog[f], "outsz"), (float)dw, (float)dh);
    glUniform1f(glGetUniformLocation(p->prog[f], "str"), str);
    { static const float zero[8]; const float *a = adj ? adj : zero;
      glUniform4f(glGetUniformLocation(p->prog[f], "adj1"), a[0], a[1], a[2], a[3]);
      glUniform4f(glGetUniformLocation(p->prog[f], "adj2"), a[4], a[5], a[6], a[7]); }
    glBindVertexArray(p->vao);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    glBindVertexArray(0); glUseProgram(0);
    glBindTexture(GL_TEXTURE_2D, (GLuint)bound); glActiveTexture((GLenum)act);
    if (bl) glEnable(GL_BLEND);
    if (dt) glEnable(GL_DEPTH_TEST);
    if (cf) glEnable(GL_CULL_FACE);
    return 1;
}
