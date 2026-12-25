
































#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define AS_CAP 4
#define AS_START 3
#define AS_MIN_WIN 60
#define AS_MAX_WIN 36000
#define AS_SLOW_SHARE 0.25
#define AS_NOHELP_RATIO 0.75
#define AS_ROOM_SHARE 0.95
#define AS_UP_MAX_SLOW 0.05
#define AS_UP_VOTES 2

typedef struct { int scale, cap, windows, vk; double slow_share, room_share, target_fps, gpu_ms, busy; } AsSess;
typedef struct { int valid, scale, next, down_from, up_votes, nodown; double down_share; } AsPrev;
typedef struct { int next, down_from, up_votes, nodown; double down_share; char why[256]; } AsOut;


static void as_next(const AsSess *s, const AsPrev *p, AsOut *o) {
    int sc = s->scale < 1 ? 1 : s->scale > s->cap ? s->cap : s->scale;
    int pdown = p->valid ? p->down_from : 0, pvotes = p->valid ? p->up_votes : 0, nodown = p->valid ? p->nodown : 0;
    double pshare = p->valid ? p->down_share : 0;
    memset(o, 0, sizeof *o);
    o->nodown = nodown;
    if (s->windows < AS_MIN_WIN) {
        o->next = sc; o->down_from = pdown; o->down_share = pshare; o->up_votes = pvotes;
        snprintf(o->why, sizeof o->why, "only %d s of measured play - too little to judge, keeping %dx", s->windows, sc);
        return;
    }
    if (pdown == sc + 1 && sc < s->cap && s->slow_share >= AS_SLOW_SHARE && s->slow_share >= AS_NOHELP_RATIO * pshare) {
        o->next = sc + 1; o->nodown = sc + 1;
        snprintf(o->why, sizeof o->why, "%dx was still slow %.0f %% of the time (%.0f %% at %dx) - a lower resolution did not "
                 "help, the slowdowns are not the graphics card: back to %dx and staying there",
                 sc, 100 * s->slow_share, 100 * pshare, sc + 1, sc + 1);
        return;
    }
    if (s->slow_share >= AS_SLOW_SHARE) {
        if (sc <= 1) { o->next = 1; snprintf(o->why, sizeof o->why, "the graphics card was behind %.0f %% of the time, "
                                             "already at the lowest resolution (1x)", 100 * s->slow_share); return; }
        if (sc == nodown) { o->next = sc; snprintf(o->why, sizeof o->why, "slow %.0f %% of the time, but a lower resolution "
                                                   "did not help before - keeping %dx", 100 * s->slow_share, sc); return; }
        o->next = sc - 1; o->down_from = sc; o->down_share = s->slow_share;
        snprintf(o->why, sizeof o->why, "the graphics card could not keep up %.0f %% of the time (%.1f ms per frame, "
                 "%.0f %% busy) - one step lower", 100 * s->slow_share, s->gpu_ms, 100 * s->busy);
        return;
    }
    if (sc < s->cap && s->room_share >= AS_ROOM_SHARE && s->slow_share < AS_UP_MAX_SLOW) {
        o->up_votes = pvotes + 1;
        if (o->up_votes >= AS_UP_VOTES) {
            o->next = sc + 1; o->up_votes = 0;
            snprintf(o->why, sizeof o->why, "plenty of headroom %d sessions in a row (%.1f ms per frame, %.0f %% busy) - "
                     "one step higher", AS_UP_VOTES, s->gpu_ms, 100 * s->busy);
        } else {
            o->next = sc;
            snprintf(o->why, sizeof o->why, "plenty of headroom (%.1f ms per frame, %.0f %% busy) - one more session like "
                     "this and it goes one step higher", s->gpu_ms, 100 * s->busy);
        }
        return;
    }
    o->next = sc;
    snprintf(o->why, sizeof o->why, "the graphics card kept up (behind %.0f %% of the time, %.1f ms per frame, %.0f %% busy)%s",
             100 * s->slow_share, s->gpu_ms, 100 * s->busy, sc >= s->cap ? " - at the highest resolution" : "");
}


static double as_target_fps(const float *fps, int n) {
    if (n <= 0) return 60;
    float *t = malloc(sizeof(float) * (size_t)n); if (!t) return 60;
    memcpy(t, fps, sizeof(float) * (size_t)n);
    for (int i = 1; i < n; i++) { float v = t[i]; int j = i - 1; while (j >= 0 && t[j] > v) { t[j + 1] = t[j]; j--; } t[j + 1] = v; }
    double p = t[(int)(0.95 * (n - 1))]; free(t);
    static const double snap[] = {25, 30, 50, 60};
    for (int i = 0; i < 4; i++) if (snap[i] >= 0.97 * p) return snap[i];
    return p;
}


static void as_judge(AsSess *s, const float *fps, const float *busy, const float *gms, int n) {
    s->windows = n; s->slow_share = s->room_share = s->gpu_ms = s->busy = 0;
    s->target_fps = as_target_fps(fps, n);
    if (n <= 0) return;
    double grow = (double)(s->scale + 1) * (s->scale + 1) / ((double)s->scale * s->scale);
    int slow = 0, room = 0;
    for (int i = 0; i < n; i++) {
        int behind = fps[i] < 0.93 * s->target_fps;
        if ((behind && busy[i] >= 0.85) || (s->vk && busy[i] >= 0.95)) slow++;
        if (busy[i] * grow < 0.70) room++;
        s->gpu_ms += gms[i]; s->busy += busy[i];
    }
    s->slow_share = (double)slow / n; s->room_share = (double)room / n; s->gpu_ms /= n; s->busy /= n;
}


static const char *as_path(void) { const char *e = getenv("AUTOSCALE_FILE"); return e && *e ? e : "autoscale.json"; }
static int as_num(const char *t, const char *key, double *v) {
    char k[48]; snprintf(k, sizeof k, "\"%s\"", key);
    const char *q = strstr(t, k); if (!q) return 0;
    q += strlen(k); while (*q == ' ' || *q == '\t' || *q == '\r' || *q == '\n') q++;
    if (*q != ':') return 0;
    char *end; *v = strtod(q + 1, &end);
    return end != q + 1;
}

static int as_read(const char *path, int cap, AsPrev *p) {
    memset(p, 0, sizeof *p);
    FILE *f = fopen(path, "rb"); if (!f) return 0;
    char t[4096]; size_t n = fread(t, 1, sizeof t - 1, f); fclose(f); t[n] = 0;
    const char *b = t; while (*b == ' ' || *b == '\t' || *b == '\r' || *b == '\n' || (unsigned char)*b == 0xEF || (unsigned char)*b == 0xBB || (unsigned char)*b == 0xBF) b++;
    double nx, sc, v;
    if (*b != '{' || !strchr(b, '}') || !as_num(b, "next", &nx) || !as_num(b, "scale", &sc) || nx != (int)nx || nx < 1 || nx > cap)
        return -1;
    p->valid = 1; p->next = (int)nx; p->scale = sc >= 1 && sc <= cap ? (int)sc : p->next;
    if (as_num(b, "down_from", &v) && v >= 2 && v <= cap) p->down_from = (int)v;
    if (as_num(b, "down_share", &v) && v >= 0 && v <= 1) p->down_share = v;
    if (as_num(b, "up_votes", &v) && v >= 0 && v < 100) p->up_votes = (int)v;
    if (as_num(b, "nodown", &v) && v >= 1 && v <= cap) p->nodown = (int)v;
    return 1;
}
static int as_write(const char *path, const AsSess *s, const AsOut *o, double secs) {
    char tmp[1024]; snprintf(tmp, sizeof tmp, "%s.tmp", path);
    FILE *f = fopen(tmp, "wb"); if (!f) return 0;
    char why[256]; size_t k = 0;
    for (const char *c = o->why; *c && k < sizeof why - 1; c++) why[k++] = (*c == '"' || *c == '\\' || (unsigned char)*c < 32) ? '\'' : *c;
    why[k] = 0;
    fprintf(f, "{\n  \"version\": 1,\n  \"scale\": %d,\n  \"next\": %d,\n  \"cap\": %d,\n  \"renderer\": \"%s\",\n"
               "  \"seconds\": %.0f,\n  \"windows\": %d,\n  \"target_fps\": %.1f,\n  \"gpu_ms\": %.2f,\n  \"busy\": %.3f,\n"
               "  \"slow_share\": %.3f,\n  \"room_share\": %.3f,\n  \"down_from\": %d,\n  \"down_share\": %.3f,\n"
               "  \"up_votes\": %d,\n  \"nodown\": %d,\n  \"why\": \"%s\"\n}\n",
            s->scale, o->next, s->cap, s->vk ? "vulkan" : "opengl", secs, s->windows, s->target_fps, s->gpu_ms, s->busy,
            s->slow_share, s->room_share, o->down_from, o->down_share, o->up_votes, o->nodown, why);
    int ok = fclose(f) == 0;
    if (!ok) { remove(tmp); return 0; }
    if (rename(tmp, path) != 0) { remove(path); if (rename(tmp, path) != 0) { remove(tmp); return 0; } }
    return 1;
}


static int as_on, as_scale, as_vk; static AsPrev as_prev;
static float *as_wfps, *as_wbusy, *as_wgms; static int as_nw;
static double as_t0, as_secs, as_ms; static int as_frames, as_gframes, as_samples;


static int as_start(int vk) {
    as_vk = vk;
    if (as_on) return as_scale;
    as_on = 1;
    const char *path = as_path();
    int r = as_read(path, AS_CAP, &as_prev);
    as_scale = r == 1 ? as_prev.next : AS_START;
    fprintf(stderr, "[autoscale] GPU_SCALE=auto: %dx (%dx%d) - %s\n", as_scale, 640 * as_scale, 528 * as_scale,
            r == 1 ? "what the last session of this game chose" : r == 0 ? "first session of this game, it learns from here"
                                                                : "the last session's file was damaged - starting over");
    return as_scale;
}
static void as_gpu_sample(double ms, int is_frame) { if (as_on) { as_ms += ms; as_samples++; if (is_frame) as_gframes++; } }
static void as_gpu_frame(void) { if (as_on) as_gframes++; }
static void as_frame(double now) {
    if (!as_on) return;
    if (!as_t0) { as_t0 = now; return; }
    as_frames++;
    double dt = now - as_t0;
    if (dt < 1.0) return;
    if (dt < 5.0 && as_frames >= 5 && as_samples > 0 && as_gframes > 0) {
        if (!as_wfps) { as_wfps = malloc(sizeof(float) * AS_MAX_WIN); as_wbusy = malloc(sizeof(float) * AS_MAX_WIN);
                        as_wgms = malloc(sizeof(float) * AS_MAX_WIN); }
        if (as_wfps && as_wbusy && as_wgms && as_nw < AS_MAX_WIN) {
            double fps = as_frames / dt, gms = as_ms / as_gframes;
            as_wfps[as_nw] = (float)fps; as_wgms[as_nw] = (float)gms; as_wbusy[as_nw] = (float)(gms * fps / 1000.0); as_nw++;
        }
        as_secs += dt;
    }
    as_t0 = now; as_frames = as_gframes = as_samples = 0; as_ms = 0;
}
static void as_finish(void) {
    static int done;
    if (!as_on || done++) return;
    AsSess s = {as_scale, AS_CAP, 0, as_vk, 0, 0, 0, 0, 0};
    as_judge(&s, as_wfps, as_wbusy, as_wgms, as_nw);
    AsOut o; as_next(&s, &as_prev, &o);
    int ok = as_write(as_path(), &s, &o, as_secs);
    fprintf(stderr, "[autoscale] this session at %dx: %d s measured, game pace %.0f fps, GPU %.2f ms per frame, %.0f %% busy, "
            "behind %.0f %% of the time -> next session %dx: %s%s\n", as_scale, as_nw, s.target_fps, s.gpu_ms, 100 * s.busy,
            100 * s.slow_share, o.next, o.why, ok ? "" : " (could not write the file - the next session starts the same way)");
}
