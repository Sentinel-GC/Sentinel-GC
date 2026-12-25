














#include "ppc.h"
#include "wavrate.h"
#include "rt_mkdirs.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <stddef.h>
#include <math.h>

extern unsigned g_vi_fields;
static int clip_state = -1;
static unsigned clip_from, clip_to;
static int clip_fps = 30, clip_w, clip_h, clip_th;
static const char *clip_out;
static unsigned long long clip_vframes, clip_aframes;
static u8 *clip_rgb;
static WavRate clip_wr;
#include "clipsync.h"
static ClipSync clip_cs; static int clip_sync = -1;
int g_clip_active;





static unsigned clip_split, clip_end; static int clip_piece, clip_pieces, clip_exit_hooked, clip_thumbed;
static char clip_base[700], clip_name[720];




static unsigned clip_cut[8][2]; static int clip_ncut;
static int clip_in_cut(unsigned f) { for (int i = 0; i < clip_ncut; i++) if (f >= clip_cut[i][0] && f < clip_cut[i][1]) return 1; return 0; }
static unsigned clip_cut_before(unsigned f) {
    unsigned n = 0; for (int i = 0; i < clip_ncut; i++) if (f > clip_cut[i][0]) n += (f < clip_cut[i][1] ? f : clip_cut[i][1]) - clip_cut[i][0];
    return n; }
static void clip_piece_name(int k) {
    snprintf(clip_name, sizeof clip_name, "%s", clip_base);
    char *dot = strrchr(clip_name, '.'); char ext[16] = ".mp4";
    if (dot && strlen(dot) < sizeof ext) { snprintf(ext, sizeof ext, "%s", dot); *dot = 0; }
    size_t l = strlen(clip_name); snprintf(clip_name + l, sizeof clip_name - l, "_%d%s", k, ext);
    clip_out = clip_name;
}

typedef struct ClipEnc ClipEnc;

static double clip_now(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec * 1e-9; }
static double clip_t0, clip_t_scale, clip_t_enc;
static double clip_t_read;
void clip_read_time(double s) { if (clip_state == 2) clip_t_read += s; }
static int enc_open(const char *path, int w, int h, int fps);
static int enc_video(const u8 *rgbx);
static int enc_audio(const s16 *lr, int n);
static int enc_close(void);
static const char *enc_name = "?";

static void clip_init(void) {
    clip_state = 0;
    clip_out = getenv("CLIP_OUT");
    if (!clip_out || !*clip_out || !getenv("CLIP_TO")) return;
    clip_from = getenv("CLIP_FROM") ? (unsigned)strtoul(getenv("CLIP_FROM"), 0, 0) : 0;
    clip_to = (unsigned)strtoul(getenv("CLIP_TO"), 0, 0);
    if (getenv("CLIP_FPS")) clip_fps = atoi(getenv("CLIP_FPS"));
    if (clip_fps < 10 || clip_fps > 60) clip_fps = 30;
    if (getenv("CLIP_HEIGHT")) clip_th = atoi(getenv("CLIP_HEIGHT"));
    if (clip_th < 0 || clip_th > 2160) clip_th = 0;
    if (getenv("CLIP_FROM") && !strcmp(getenv("CLIP_FROM"), "call")) {
        clip_from = 0xFFFF0000u; clip_to = 0xFFFFFFF0u; }
    if (clip_to <= clip_from) { fprintf(stderr, "[clip] CLIP_TO %u is not after CLIP_FROM %u - no clip\n", clip_to, clip_from); return; }
    clip_split = getenv("CLIP_SPLIT") ? (unsigned)strtoul(getenv("CLIP_SPLIT"), 0, 0) : 0;
    if (clip_split && clip_split < 300) clip_split = 0;
    if (clip_split && clip_to - clip_from > clip_split) {
        clip_end = clip_to;
        clip_pieces = (int)((clip_to - clip_from + clip_split - 1) / clip_split);
        clip_to = clip_end - (unsigned)(clip_pieces - 1) * clip_split;
        snprintf(clip_base, sizeof clip_base, "%s", clip_out);
        clip_piece = 1; clip_piece_name(1);
        fprintf(stderr, "[clip] %d pieces of %.0f s (the last ends at VI field %u)\n", clip_pieces, clip_split / 59.94, clip_end);
    } else clip_split = 0;
    {   const char *e = getenv("CLIP_CUT"); clip_ncut = 0;
        while (e && *e && !clip_split && clip_ncut < 8) {
            char *q; unsigned a = (unsigned)strtoul(e, &q, 10), b = 0;
            if (*q == ':') b = (unsigned)strtoul(q + 1, &q, 10);
            if (b > a && a > clip_from && b < clip_to) { clip_cut[clip_ncut][0] = a; clip_cut[clip_ncut][1] = b; clip_ncut++; }
            if (*q != ',') break; e = q + 1;
        }
        if (clip_ncut) fprintf(stderr, "[clip] %d part(s) cut out (%.1f s): the clip is %.1f s\n", clip_ncut, clip_cut_before(clip_to) / 59.94,
                               (clip_to - clip_from - clip_cut_before(clip_to)) / 59.94);
    }
    clip_state = 1;
    fprintf(stderr, "[clip] will save VI fields %u..%u (%.1f s) to %s\n", clip_from, clip_to, (clip_to - clip_from) / 59.94, clip_out);
}


void clip_from_now(unsigned span) {
    if (clip_state < 0) clip_init();
    if (clip_state != 1 || clip_from != 0xFFFF0000u) return;
    clip_from = g_vi_fields; clip_to = g_vi_fields + span;
    fprintf(stderr, "[clip] starts now: VI fields %u..%u\n", clip_from, clip_to);
}
static int clip_memory_pending(void);
static int mem_state_reset(void);
static unsigned mem_at, mem_k, mem_every = ~0u;
static double mem_secs[64];

static int clip_thumb_early;
static void clip_thumb_write(void) {
    long hdtex_write_jpg(const char *path, int w, int h, const unsigned char *rgb, int quality);
    if (!clip_rgb) return;
    u8 *rgb = malloc((size_t)clip_w * clip_h * 3);
    char jp[700]; snprintf(jp, sizeof jp, "%s", clip_out);
    char *dot = strrchr(jp, '.'); if (dot) strcpy(dot, ".jpg"); else strcat(jp, ".jpg");
    if (rgb) {
        for (size_t k = 0, n = (size_t)clip_w * clip_h; k < n; k++) memcpy(rgb + 3 * k, clip_rgb + 4 * k, 3);
        hdtex_write_jpg(jp, clip_w, clip_h, rgb, 85);
        free(rgb);
    }
}
static void clip_finish(void) {
    if (clip_state != 2) return;
    g_clip_active = 0;
    {
        unsigned long long want = clip_vframes * 48000ULL / (unsigned)clip_fps;
        static const s16 z[2 * 4800];
        while (clip_aframes < want) { int m = want - clip_aframes > 4800 ? 4800 : (int)(want - clip_aframes);
            if (!enc_audio(z, m)) break; clip_aframes += (unsigned long long)m; }
    }
    int ok = enc_close();
    clip_state = 3;
    if (ok && clip_ncut) {
        char jp[740]; snprintf(jp, sizeof jp, "%s", clip_out); char *dot = strrchr(jp, '.');
        if (dot) strcpy(dot, ".jumps.txt"); else strcat(jp, ".jumps.txt");
        FILE *f = fopen(jp, "w");
        if (f) { for (unsigned k = 0; k < mem_k && k < 64; k++) fprintf(f, "%s%.0f", k ? " " : "", mem_secs[k]); fputc('\n', f); fclose(f); }
    }
    fprintf(stderr, "[clip] %s %s: %llu video frames (%.1f s), %.1f s of sound, %dx%d, encoder: %s\n", ok ? "SAVED" : "FAILED",
            clip_out, clip_vframes, clip_vframes / (double)clip_fps, clip_aframes / 48000.0, clip_w, clip_h, enc_name);
    if (clip_cs.silence || clip_cs.stretched)
        fprintf(stderr, "[clip] sound kept in step: %.2f s of silence where the game made no sound, %.1f s played slightly slower or faster\n",
                clip_cs.silence / 48000.0, clip_cs.stretched / 48000.0);
    if (clip_vframes) {
        double all = clip_now() - clip_t0, n = (double)clip_vframes;


        fprintf(stderr, "[clip] time: %.0f s for %.1f s of video (%.1fx its length): %.1f ms a frame - fitting the picture %.1f, the encoder %.1f, waiting for + reading the picture %.1f, the game + GPU %.1f\n",
                all, n / clip_fps, all * clip_fps / n, all * 1e3 / n, clip_t_scale * 1e3 / n, clip_t_enc * 1e3 / n, clip_t_read * 1e3 / n,
                (all - clip_t_scale - clip_t_enc - clip_t_read) * 1e3 / n);
    }
}


int clip_wants(void) {
    if (clip_state < 0) clip_init();
    return (clip_state == 1 || clip_state == 2) && g_vi_fields >= clip_from;
}





static unsigned blend2(unsigned a, unsigned b, unsigned wb) {
    unsigned wa = 256 - wb;
    unsigned rb = (((a & 0xFF00FFu) * wa + (b & 0xFF00FFu) * wb + 0x800080u) >> 8) & 0xFF00FFu;
    unsigned ag = (((a >> 8) & 0xFF00FFu) * wa + ((b >> 8) & 0xFF00FFu) * wb + 0x800080u) & 0xFF00FF00u;
    return rb | ag;
}
static void clip_scale(const u8 *src, int w, int h, ptrdiff_t stride, u8 *dst, int cw, int ch) {
    static int *xo; static unsigned *xw, *line; static int tw = -1, tcw = -1, lw;
    double t = clip_now();
    if (tw != w || tcw != cw) {
        free(xo); free(xw); xo = malloc(sizeof *xo * (size_t)cw); xw = malloc(sizeof *xw * (size_t)cw); tw = w; tcw = cw;
        if (!xo || !xw) { tw = -1; return; }
        for (int x = 0; x < cw; x++) {
            double fx = (x + 0.5) * w / cw - 0.5; int x0 = fx < 0 ? 0 : (int)fx; double tx = fx - x0; if (tx < 0) tx = 0;
            if (x0 + 1 >= w) { x0 = w - 1; tx = 0; }
            xo[x] = x0; xw[x] = (unsigned)(tx * 256 + 0.5);
        }
    }
    if (lw < w + 1) { free(line); line = malloc(sizeof *line * (size_t)(w + 1)); lw = line ? w + 1 : 0; if (!line) return; }
    for (int y = 0; y < ch; y++) {
        double fy = (y + 0.5) * h / ch - 0.5; int y0 = fy < 0 ? 0 : (int)fy, y1 = y0 + 1 < h ? y0 + 1 : y0; double ty = fy - y0; if (ty < 0) ty = 0;
        unsigned wy = (unsigned)(ty * 256 + 0.5);
        const unsigned *r0 = (const unsigned *)(src + (ptrdiff_t)y0 * stride), *r1 = (const unsigned *)(src + (ptrdiff_t)y1 * stride);
        for (int x = 0; x < w; x++) line[x] = blend2(r0[x], r1[x], wy);
        line[w] = line[w - 1];
        unsigned *o = (unsigned *)(dst + (size_t)y * cw * 4);
        for (int x = 0; x < cw; x++) o[x] = blend2(line[xo[x]], line[xo[x] + 1], xw[x]);
    }
    clip_t_scale += clip_now() - t;
}







#include "clipadj.h"
static int clip_adj_on = -1;

void clip_picture(const u8 *px, int w, int h, int stride) {
    if (clip_state < 0) clip_init();
    if (clip_state != 1 && clip_state != 2) return;
    if (g_vi_fields < clip_from) return;
    if (clip_ncut && clip_state == 2 && clip_in_cut(g_vi_fields)) goto ends;
    if (clip_state == 1) {
        clip_w = w & ~1; clip_h = h & ~1;
        if (clip_th >= 240 && clip_th != h) { clip_h = clip_th & ~1; clip_w = (int)((double)w * clip_th / h + 0.5) & ~1; }
        {

            int render_widescreen(void) __attribute__((weak));
            if (render_widescreen && render_widescreen()) clip_w = (int)(clip_h * 16.0 / 9.0 + 0.5) & ~1;
        }
        free(clip_rgb);
        clip_rgb = calloc((size_t)clip_w * clip_h, 4);
        if (!clip_rgb || !enc_open(clip_out, clip_w, clip_h, clip_fps)) {
            fprintf(stderr, "[clip] could not start the video (%s)%s\n", enc_name,
#ifdef _WIN32
                    " - Media Foundation missing (Windows N edition: the Media Feature Pack) or no H.264 encoder"
#else
                    " - is ffmpeg installed?"
#endif
                    );
            clip_state = 0; return;
        }
        clip_state = 2; g_clip_active = 1;
        clip_vframes = clip_aframes = 0; clip_thumbed = 0; clip_thumb_early = 0;
        memset(&clip_cs, 0, sizeof clip_cs);
        clip_t0 = clip_now(); clip_t_scale = clip_t_enc = clip_t_read = 0;
        if (!clip_exit_hooked) { clip_exit_hooked = 1; atexit(clip_finish); }
    }


    if (w == clip_w && h >= clip_h && clip_th == 0) {
        for (int y = 0; y < clip_h; y++) memcpy(clip_rgb + (size_t)y * clip_w * 4, px + (ptrdiff_t)y * stride, (size_t)clip_w * 4);
    } else {
        clip_scale(px, w, h, stride, clip_rgb, clip_w, clip_h);
    }
    {
        if (clip_adj_on < 0) { const char *e = getenv("CLIP_PICTURE"); clip_adj_on = !(e && !strcmp(e, "original")); }
        int pa_clip_numbers(float out[8]) __attribute__((weak));
        float a[8];
        if (clip_adj_on && pa_clip_numbers && pa_clip_numbers(a)) { double t = clip_now(); clip_adjust(clip_rgb, (size_t)clip_w * clip_h, a); clip_t_scale += clip_now() - t; }
    }

    unsigned long long due = (unsigned long long)(g_vi_fields - clip_from - clip_cut_before(g_vi_fields)) * clip_fps * 1000 / 59940 + 1;
    { double t = clip_now();
      while (clip_vframes < due) { if (!enc_video(clip_rgb)) break; clip_vframes++; }
      clip_t_enc += clip_now() - t; }
    {
        unsigned long long mid = (unsigned long long)(clip_to - clip_from - clip_cut_before(clip_to)) * clip_fps * 1000 / 59940 / 2;
        { static int tchk; static unsigned long long tat; if (!tchk) { tchk = 1; const char *e = getenv("CLIP_THUMB_SECS");
              if (e && atof(e) > 0) tat = (unsigned long long)(atof(e) * clip_fps); }
          if (tat) mid = tat; }



        if (!clip_thumbed && !clip_thumb_early && clip_vframes >= (unsigned long long)clip_fps && mid > (unsigned long long)clip_fps) {
            clip_thumb_early = 1; clip_thumb_write();
        }
        if (!clip_thumbed && clip_vframes >= mid) {
            clip_thumbed = 1;
            clip_thumb_write();
        }
    }
ends:
    if (g_vi_fields >= clip_to && clip_split && clip_piece < clip_pieces) {
        clip_finish();
        clip_piece++; clip_piece_name(clip_piece);
        clip_from = clip_to; clip_to = clip_to + clip_split > clip_end ? clip_end : clip_to + clip_split;
        clip_state = 1; mem_state_reset();
        return;
    }
    if (g_vi_fields >= clip_to) {
        clip_finish();
        if (!clip_memory_pending()) { fflush(stderr); exit(0); }
    }
}


void clip_replay_end(void) {
    if (clip_state != 2) return;
    fprintf(stderr, "[clip] the recording ends at VI field %u - the clip ends there\n", g_vi_fields);
    clip_finish();
    if (!clip_memory_pending()) { fflush(stderr); exit(0); }
}




void clip_replay_diverged(const char *why) {
    if (clip_state < 0) clip_init();
    if ((clip_state != 1 && clip_state != 2) || !clip_out || !*clip_out) return;
    fprintf(stderr, "[clip] NOT YOUR PLAY from VI field %u on: the replay left its recording (%s) - %s\n", g_vi_fields, why ? why : "",
            clip_state == 2 ? "the clip ends here" : "no clip is made");
    if (clip_state == 2) clip_finish();
    fflush(stderr); exit(3);
}


void clip_audio(const s16 *lr, int n, int rate) {
    if (!g_clip_active) return;
    if (clip_ncut && clip_in_cut(g_vi_fields)) return;
    static s16 out[2 * 32768];
    if (clip_sync < 0) { const char *e = getenv("CLIP_SYNC"); clip_sync = !e || atoi(e) != 0; }
    int m;
    if (clip_sync) {
        unsigned long long clock = (unsigned long long)(g_vi_fields - clip_from - clip_cut_before(g_vi_fields)) * 48000ULL * 1000 / 59940;
        if (clip_cs.written != clip_aframes) { memset(&clip_cs, 0, sizeof clip_cs); clip_cs.written = clip_aframes; }
        m = clipsync_put(&clip_cs, lr, n, rate, clock, out, 32768);
    } else m = wavrate_put(&clip_wr, lr, n, rate, 48000, out, 32768);
    if (m > 0 && enc_audio(out, m)) clip_aframes += (unsigned long long)m;
    else if (m > 0) clip_cs.written = clip_aframes;
    {
        static int on = -1; static unsigned next;
        if (on < 0) on = getenv("CLIP_AVLOG") && atoi(getenv("CLIP_AVLOG"));
        if (on && g_vi_fields >= next) { next = g_vi_fields + 600;
            double tv = (g_vi_fields - clip_from - clip_cut_before(g_vi_fields)) / 59.94;
            fprintf(stderr, "[clip] av: %.1f s in, sound %.3f s (%+.0f ms), rate %d, silence put in %.3f s, %.1f s played slower / faster\n", tv, clip_aframes / 48000.0,
                    (clip_aframes / 48000.0 - tv) * 1000, rate, clip_cs.silence / 48000.0, clip_cs.stretched / 48000.0); }
    }
}






unsigned g_clip_requests;


unsigned clip_reach_back(unsigned from0) {
    int rr_clip_segments(int, char *, int, unsigned *, unsigned *) __attribute__((weak));
    int ns = rr_clip_segments ? rr_clip_segments(-1, 0, 0, 0, 0) : 0;
    unsigned at = from0;
    for (int i = ns - 1; i >= 0; i--) {
        char sp[1024]; unsigned sf, st;
        if (!rr_clip_segments(i, sp, sizeof sp, &sf, &st) || st <= sf) continue;
        if (st > at + 2 || st + 2 < at) break;
        at = sf;
    }
    return at;
}
int clip_request(void) {
    int rr_clip_source(char *, int, unsigned *);
    char rec[1024]; unsigned from0;
    if (!rr_clip_source(rec, sizeof rec, &from0)) { fprintf(stderr, "[clip] not recording - nothing to save\n"); return 0; }
    int secs = getenv("CLIP_SECONDS") && *getenv("CLIP_SECONDS") ? atoi(getenv("CLIP_SECONDS")) : 300;
    if (secs < 5 || secs > 600) secs = 300;





    unsigned span = (unsigned)(secs * 59.94), to = g_vi_fields, earliest = clip_reach_back(from0);
    unsigned from = to > earliest + span ? to - span : earliest;
    char dir[1100]; snprintf(dir, sizeof dir, "%s", rec);
    char *sl = strrchr(dir, '/'), *bs = strrchr(dir, '\\'); if (bs > sl) sl = bs;
    if (!sl) snprintf(dir, sizeof dir, "."); else *sl = 0;
    char path[1200]; snprintf(path, sizeof path, "%s/../clips", dir);
    rt_mkdirs(path);
    snprintf(path, sizeof path, "%s/../clips/requests.txt", dir);
    FILE *f = fopen(path, "a");
    if (!f) { fprintf(stderr, "[clip] cannot write %s\n", path); return 0; }
    {

        char nm[120] = ""; const char *rn = getenv("CLIP_RETRY_NAME");
        if (rn) { size_t k = 0; for (; rn[k] && k < sizeof nm - 1; k++) nm[k] = (rn[k] == '\t' || rn[k] == '\n' || rn[k] == '\r') ? ' ' : rn[k]; nm[k] = 0; }
        if (nm[0]) fprintf(f, "%s\t%u\t%u\t%lld\t%s\n", rec, from, to, (long long)time(NULL), nm);
        else fprintf(f, "%s\t%u\t%u\t%lld\n", rec, from, to, (long long)time(NULL));
    }
    fclose(f);
    g_clip_requests++;
    fprintf(stderr, "[clip] the last %.0f s (VI fields %u..%u) will be saved as a clip when the game closes\n", (to - from) / 59.94, from, to);
    return (int)((to - from) / 59.94 + 0.5);
}










unsigned g_movie_requests;
static void clip_movie_requests(void);

void clip_movies_at_exit(void) { static int mh; extern int g_clip_movie_hooked; if (g_clip_movie_hooked && !mh) { mh = 1; clip_movie_requests(); } }
int g_clip_movie_hooked;
static void clip_movie_requests(void) {
    { static int once; if (once++) return; }
    int rr_clip_source(char *, int, unsigned *);
    int dvd_movie_stream(int, const char **, u32 *, u32 *, int *) __attribute__((weak));
    const char *e = getenv("MOVIE_CAPTURE");
    char rec[1024]; unsigned from0;
    int dbg = getenv("MOVIE_CAPTURE_DEBUG") != NULL;
    if ((e && *e == '0') || !dvd_movie_stream || !rr_clip_source(rec, sizeof rec, &from0)) {
        if (dbg) fprintf(stderr, "[clip] movie capture: off / no disc tracking / not recording\n");
        return; }
    int n = dvd_movie_stream(-1, 0, 0, 0, 0);
    if (dbg) fprintf(stderr, "[clip] movie capture: %d movie stream(s) this run, the recording from VI field %u, now %u\n", n, from0, g_vi_fields);
    if (n <= 0) return;
    char dir[1100]; snprintf(dir, sizeof dir, "%s", rec);
    char *sl = strrchr(dir, '/'), *bs = strrchr(dir, '\\'); if (bs > sl) sl = bs;
    if (!sl) snprintf(dir, sizeof dir, "."); else *sl = 0;
    char path[1200]; snprintf(path, sizeof path, "%s/../clips", dir); rt_mkdirs(path);
    snprintf(path, sizeof path, "%s/../clips/requests.txt", dir);
    FILE *f = 0;
    int rr_clip_segments(int, char *, int, unsigned *, unsigned *) __attribute__((weak));
    int nseg = rr_clip_segments ? rr_clip_segments(-1, 0, 0, 0, 0) : 0;
    for (int i = 0; i < n; i++) {
        const char *nm; u32 a, b; int whole;



        char seg[1024]; unsigned s0 = from0, s1 = g_vi_fields;
        snprintf(seg, sizeof seg, "%s", rec);
        if (!dvd_movie_stream(i, &nm, &a, &b, &whole)) continue;
        {

            unsigned best = b > a && b > from0 ? (b < g_vi_fields ? b : g_vi_fields) - (a > from0 ? a : from0) : 0;
            if (a >= g_vi_fields) best = 0;
            for (int s = 0; s < nseg; s++) {
                char sp[1024]; unsigned sf, st;
                if (!rr_clip_segments(s, sp, sizeof sp, &sf, &st) || st <= sf || b <= sf || a >= st) continue;
                unsigned ov = (b < st ? b : st) - (a > sf ? a : sf);
                if (ov > best) { best = ov; snprintf(seg, sizeof seg, "%s", sp); s0 = sf; s1 = st; }
            }
            if (!best) {
                if (dbg) fprintf(stderr, "[clip] movie capture: stream %d left out (fields %u..%u: no recording part holds it)\n", i, a, b);
                continue; }
            if (a < s0 || b > s1) whole = 0;
        }


        u32 tail = getenv("MOVIE_CAPTURE_TAIL") ? (u32)atoi(getenv("MOVIE_CAPTURE_TAIL")) : 120;


        u32 end = s1 > s0 + 60 ? s1 - 30 : s1;
        u32 from = a > s0 + 60 ? a - 60 : s0, to = b + tail < end ? b + tail : end;
        for (int k = 0; k < n; k++) {
            const char *n2; u32 a2, b2; int w2;
            if (k != i && dvd_movie_stream(k, &n2, &a2, &b2, &w2) && a2 > a + 60 && a2 < to) to = a2;
        }
        if (!f && !(f = fopen(path, "a"))) return;
        char safe[120]; size_t k = 0; for (; nm[k] && k < sizeof safe - 1; k++) safe[k] = (nm[k] == '\t' || nm[k] == '\n' || nm[k] == '\r') ? ' ' : nm[k]; safe[k] = 0;
        fprintf(f, "%s\t%u\t%u\t%lld\t%s\t%s\n", seg, from, to, (long long)time(NULL), safe, whole ? "movie" : "movie-partial");
        g_movie_requests++;
        fprintf(stderr, "[clip] movie %s (VI fields %u..%u%s) will be kept in the Movies card when the game closes\n", safe, from, to, whole ? "" : ", partly - skipped");
    }
    if (f) fclose(f);
}
unsigned g_clip_auto_requests;
static void clip_auto_request(void) {
    int rr_clip_source(char *, int, unsigned *);
    int rr_clip_segments(int, char *, int, unsigned *, unsigned *) __attribute__((weak));
    char rec[1024]; unsigned from0;
    const char *e = getenv("CLIP_AUTO");
    int pieces = e ? atoi(e) : 0;
    if (pieces <= 0 || pieces > 25 || !rr_clip_source(rec, sizeof rec, &from0)) return;
    int secs = getenv("CLIP_AUTO_SECS") ? atoi(getenv("CLIP_AUTO_SECS")) : 60;
    if (secs < 10 || secs > 600) secs = 60;
    unsigned to = g_vi_fields, span = (unsigned)(secs * 59.94), need = span * (unsigned)pieces;



    enum { MAXP = 33 };
    char paths[MAXP][1024]; unsigned pf[MAXP], pt[MAXP]; int np = 0;
    unsigned cur = to > from0 ? to - from0 : 0, got = cur < need ? cur : need, total = cur;
    snprintf(paths[0], sizeof paths[0], "%s", rec); pf[0] = to - got; pt[0] = to; np = 1;
    int ns = rr_clip_segments ? rr_clip_segments(-1, 0, 0, 0, 0) : 0;
    for (int i = ns - 1; i >= 0 && np < MAXP; i--) {
        char sp[1024]; unsigned sf, st;
        rr_clip_segments(i, sp, sizeof sp, &sf, &st);
        if (st <= sf) continue;
        total += st - sf;
        if (got >= need) continue;
        unsigned take = st - sf < need - got ? st - sf : need - got;
        snprintf(paths[np], sizeof paths[np], "%s", sp); pf[np] = st - take; pt[np] = st; np++; got += take;
    }
    if (total < (unsigned)(30 * 59.94)) { fprintf(stderr, "[clip] dash cam / latest: under 30 s of play - no automatic clip\n"); return; }
    char dir[1100]; snprintf(dir, sizeof dir, "%s", rec);
    char *sl = strrchr(dir, '/'), *bs = strrchr(dir, '\\'); if (bs > sl) sl = bs;
    if (!sl) snprintf(dir, sizeof dir, "."); else *sl = 0;
    char path[1200]; snprintf(path, sizeof path, "%s/../clips", dir);
    rt_mkdirs(path);
    snprintf(path, sizeof path, "%s/../clips/requests.txt", dir);
    FILE *f = fopen(path, "a");
    if (!f) return;
    long long now = (long long)time(NULL);


    char nm[120] = ""; const char *rn = getenv("CLIP_RETRY_NAME");
    if (rn) { size_t k = 0; for (; rn[k] && k < sizeof nm - 1; k++) nm[k] = (rn[k] == '\t' || rn[k] == '\n' || rn[k] == '\r') ? ' ' : rn[k]; nm[k] = 0; }
    for (int k = np - 1; k >= 0; k--)
        if (pt[k] > pf[k]) fprintf(f, "%s\t%u\t%u\t%lld\t%s\tauto\n", paths[k], pf[k], pt[k], now, nm);
    fclose(f);
    g_clip_auto_requests++;
    fprintf(stderr, "[clip] dash cam / latest: the last %.0f s of play (%d recording part(s)) will be saved in %.0f s pieces when the game closes\n",
            got / 59.94, np, span / 59.94);
}








static char mem_path[740]; static int mem_state = -1;




static int mem_state_reset(void) {
    if (mem_state == 2) return 0;
    mem_state = -1; mem_k = 0; return 1;
}
static void mem_next_jump(void) {
    if (mem_every == ~0u) { const char *e = getenv("CLIP_JUMP_EVERY"); mem_every = e ? (unsigned)atoi(e) : 0; }
    if ((!mem_every && !clip_ncut) || !clip_out || !*clip_out) return;
    unsigned prev = mem_k ? mem_at : clip_from;
    unsigned at = !mem_every ? 0xFFFFFFFFu : clip_ncut ? prev + mem_every : clip_from + (mem_k + 1) * mem_every;

    for (int i = 0; i < clip_ncut; i++) {
        unsigned b = clip_cut[i][1];
        if (b > prev && b <= at) { at = b; break; }
        if (at >= clip_cut[i][0] && at < b) { at = b; break; }
    }
    if (at == 0xFFFFFFFFu || at + 600 > clip_to) return;
    if (mem_k < 64) mem_secs[mem_k] = (at - clip_from - clip_cut_before(at)) / 59.94;
    mem_k++; mem_at = at;
    snprintf(mem_path, sizeof mem_path, "%s", clip_out); char *dot = strrchr(mem_path, '.');
    char suf[24]; snprintf(suf, sizeof suf, ".j%u.state", mem_k);
    if (dot) strcpy(dot, suf); else strcat(mem_path, suf);
    remove(mem_path);
    mem_state = 1;
}
static void clip_memory_poll(void) {
    if (mem_state < 0) {
        const char *nost = getenv("CLIP_STATE");
        void state_request_save(const char *) __attribute__((weak));
        mem_state = clip_out && *clip_out && state_request_save && !(nost && !atoi(nost)) ? 1 : 0;
        if (mem_state) { snprintf(mem_path, sizeof mem_path, "%s", clip_out); char *dot = strrchr(mem_path, '.');
                         if (dot) strcpy(dot, ".state"); else strcat(mem_path, ".state"); remove(mem_path); }
        mem_at = clip_from; mem_k = 0;
    }
    if (mem_state == 1 && g_vi_fields >= mem_at) {
        void state_request_save(const char *) __attribute__((weak));
        extern int g_state_in_replay_ok __attribute__((weak));
        if (&g_state_in_replay_ok) g_state_in_replay_ok = 1;
        state_request_save(mem_path); mem_state = 2;
    }
    if (mem_state == 2) clip_memory_pending();
}
static int clip_memory_pending(void) {
    if (mem_state != 2) return 0;
    FILE *f = fopen(mem_path, "rb");
    if (f) { extern int g_state_in_replay_ok __attribute__((weak)); fclose(f); mem_state = 3; if (&g_state_in_replay_ok) g_state_in_replay_ok = 0;
             fprintf(stderr, "[clip] memory saved at VI field %u: %s\n", g_vi_fields, mem_path);
             mem_next_jump(); return mem_state == 2; }
    return 1;
}
void clip_test_poll(void) {
    if (clip_state < 0) clip_init();
    { static int hooked; if (!hooked) { hooked = 1; const char *e = getenv("CLIP_AUTO"); if (e && atoi(e) > 0) atexit(clip_auto_request); } }
    if (!g_clip_movie_hooked) { g_clip_movie_hooked = 1; atexit(clip_movie_requests); }
    if (clip_state == 1 || clip_state == 2) clip_memory_poll();



    if ((clip_state == 1 || clip_state == 2) && clip_out && *clip_out && g_vi_fields >= (clip_end ? clip_end : clip_to) + 600) {
        fprintf(stderr, "[clip] FAILED %s: no picture reached the clip by VI field %u (its end %u) - nothing drawn to record\n",
                clip_out, g_vi_fields, clip_end ? clip_end : clip_to);
        if (clip_state == 2) clip_finish();
        fflush(stderr); exit(4);
    }
    if (clip_state == 3 && clip_out && *clip_out && getenv("CLIP_TO")) {
        static unsigned until; if (!until) until = g_vi_fields + 600;
        if (clip_memory_pending() && g_vi_fields < until) return;
        if (mem_state == 2) fprintf(stderr, "[clip] no memory for this clip: the game never allowed a save state near its start\n");
        fflush(stderr); exit(0);
    }
    { static int qd = -1; static unsigned qat;
      if (qd < 0) { const char *e = getenv("CLIP_TEST_QUIT_AT"); qd = !(e && *e); if (!qd) qat = (unsigned)atoi(e); }
      if (!qd && g_vi_fields >= qat) { qd = 1; fflush(stderr); exit(0); } }
    static int done = -1; static unsigned at;
    if (done < 0) { const char *e = getenv("CLIP_TEST_REQUEST_AT"); done = !(e && *e); if (!done) at = (unsigned)atoi(e); }
    if (!done && g_vi_fields >= at) { done = 1; clip_request(); }
}


#ifdef _WIN32

#define COBJMACROS
#include <windows.h>
#include <mfapi.h>
#include <mfidl.h>
#include <mfreadwrite.h>
#include <mferror.h>

static const GUID G_MFMediaType_Video = {0x73646976, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xaa, 0x00, 0x38, 0x9b, 0x71}};
static const GUID G_MFMediaType_Audio = {0x73647561, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xaa, 0x00, 0x38, 0x9b, 0x71}};
static const GUID G_MFVideoFormat_H264 = {0x34363248, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xaa, 0x00, 0x38, 0x9b, 0x71}};
static const GUID G_MFVideoFormat_RGB32 = {0x00000016, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xaa, 0x00, 0x38, 0x9b, 0x71}};
static const GUID G_MFAudioFormat_AAC = {0x00001610, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xaa, 0x00, 0x38, 0x9b, 0x71}};
static const GUID G_MFAudioFormat_PCM = {0x00000001, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xaa, 0x00, 0x38, 0x9b, 0x71}};
static const GUID G_MF_MT_MAJOR_TYPE = {0x48eba18e, 0xf8c9, 0x4687, {0xbf, 0x11, 0x0a, 0x74, 0xc9, 0xf9, 0x6a, 0x8f}};
static const GUID G_MF_MT_SUBTYPE = {0xf7e34c9a, 0x42e8, 0x4714, {0xb7, 0x4b, 0xcb, 0x29, 0xd7, 0x2c, 0x35, 0xe5}};
static const GUID G_MF_MT_AVG_BITRATE = {0x20332624, 0xfb0d, 0x4d9e, {0xbd, 0x0d, 0xcb, 0xf6, 0x78, 0x6c, 0x10, 0x2e}};
static const GUID G_MF_MT_INTERLACE_MODE = {0xe2724bb8, 0xe676, 0x4806, {0xb4, 0xb2, 0xa8, 0xd6, 0xef, 0xb4, 0x4c, 0xcd}};
static const GUID G_MF_MT_FRAME_SIZE = {0x1652c33d, 0xd6b2, 0x4012, {0xb8, 0x34, 0x72, 0x03, 0x08, 0x49, 0xa3, 0x7d}};
static const GUID G_MF_MT_FRAME_RATE = {0xc459a2e8, 0x3d2c, 0x4e44, {0xb1, 0x32, 0xfe, 0xe5, 0x15, 0x6c, 0x7b, 0xb0}};
static const GUID G_MF_MT_PIXEL_ASPECT_RATIO = {0xc6376a1e, 0x8d0a, 0x4027, {0xbe, 0x45, 0x6d, 0x9a, 0x0a, 0xd3, 0x9b, 0xb6}};
static const GUID G_MF_MT_DEFAULT_STRIDE = {0x644b4e48, 0x1e02, 0x4516, {0xb0, 0xeb, 0xc0, 0x1c, 0xa9, 0xd4, 0x9a, 0xc6}};
static const GUID G_MF_MT_AUDIO_NUM_CHANNELS = {0x37e48bf5, 0x645e, 0x4c5b, {0x89, 0xde, 0xad, 0xa9, 0xe2, 0x9b, 0x69, 0x6a}};
static const GUID G_MF_MT_AUDIO_SAMPLES_PER_SECOND = {0x5faeeae7, 0x0290, 0x4c31, {0x9e, 0x8a, 0xc5, 0x34, 0xf6, 0x8d, 0x9d, 0xba}};
static const GUID G_MF_MT_AUDIO_BITS_PER_SAMPLE = {0xf2deb57f, 0x40fa, 0x4764, {0xaa, 0x33, 0xed, 0x4f, 0x2d, 0x1f, 0xf6, 0x69}};
static const GUID G_MF_MT_AUDIO_AVG_BYTES_PER_SECOND = {0x1aab75c8, 0xcfef, 0x451c, {0xab, 0x95, 0xac, 0x03, 0x4b, 0x8e, 0x17, 0x31}};
static const GUID G_MF_MT_AUDIO_BLOCK_ALIGNMENT = {0x322de230, 0x9eeb, 0x43bd, {0xab, 0x7a, 0xff, 0x41, 0x22, 0x51, 0x54, 0x1d}};
static const GUID G_MF_READWRITE_ENABLE_HARDWARE_TRANSFORMS = {0xa634a91c, 0x822b, 0x41b9, {0xa4, 0x94, 0x4d, 0xe4, 0x64, 0x36, 0x12, 0xb0}};

typedef HRESULT (WINAPI *PFN_MFStartup)(ULONG, DWORD);
typedef HRESULT (WINAPI *PFN_MFShutdown)(void);
typedef HRESULT (WINAPI *PFN_MFCreateMediaType)(IMFMediaType **);
typedef HRESULT (WINAPI *PFN_MFCreateSample)(IMFSample **);
typedef HRESULT (WINAPI *PFN_MFCreateMemoryBuffer)(DWORD, IMFMediaBuffer **);
typedef HRESULT (WINAPI *PFN_MFCreateAttributes)(IMFAttributes **, UINT32);
typedef HRESULT (WINAPI *PFN_MFCreateSinkWriterFromURL)(LPCWSTR, IMFByteStream *, IMFAttributes *, IMFSinkWriter **);
static PFN_MFStartup pMFStartup; static PFN_MFShutdown pMFShutdown; static PFN_MFCreateMediaType pMFCreateMediaType;
static PFN_MFCreateSample pMFCreateSample; static PFN_MFCreateMemoryBuffer pMFCreateMemoryBuffer;
static PFN_MFCreateAttributes pMFCreateAttributes; static PFN_MFCreateSinkWriterFromURL pMFCreateSinkWriterFromURL;
static IMFSinkWriter *mf_w; static DWORD mf_vs, mf_as; static LONGLONG mf_vdur; static int mf_ok;

static UINT64 pack2(UINT32 hi, UINT32 lo) { return ((UINT64)hi << 32) | lo; }

static int enc_open(const char *path, int w, int h, int fps) {
    enc_name = "Windows Media Foundation (H.264 + AAC; the graphics card's video encoder when Windows offers one)";
    HMODULE p = LoadLibraryA("mfplat.dll"), r = LoadLibraryA("mfreadwrite.dll");
    if (!p || !r) return 0;
    pMFStartup = (PFN_MFStartup)GetProcAddress(p, "MFStartup"); pMFShutdown = (PFN_MFShutdown)GetProcAddress(p, "MFShutdown");
    pMFCreateMediaType = (PFN_MFCreateMediaType)GetProcAddress(p, "MFCreateMediaType");
    pMFCreateSample = (PFN_MFCreateSample)GetProcAddress(p, "MFCreateSample");
    pMFCreateMemoryBuffer = (PFN_MFCreateMemoryBuffer)GetProcAddress(p, "MFCreateMemoryBuffer");
    pMFCreateAttributes = (PFN_MFCreateAttributes)GetProcAddress(p, "MFCreateAttributes");
    pMFCreateSinkWriterFromURL = (PFN_MFCreateSinkWriterFromURL)GetProcAddress(r, "MFCreateSinkWriterFromURL");
    if (!pMFStartup || !pMFCreateMediaType || !pMFCreateSample || !pMFCreateMemoryBuffer || !pMFCreateAttributes
        || !pMFCreateSinkWriterFromURL) return 0;
    CoInitializeEx(NULL, COINIT_MULTITHREADED);
    if (FAILED(pMFStartup(0x00020070  , 0))) return 0;
    IMFAttributes *at = NULL;
    pMFCreateAttributes(&at, 1);
    if (at) IMFAttributes_SetUINT32(at, &G_MF_READWRITE_ENABLE_HARDWARE_TRANSFORMS, TRUE);
    WCHAR wp[600]; MultiByteToWideChar(CP_UTF8, 0, path, -1, wp, 600);
    HRESULT hr = pMFCreateSinkWriterFromURL(wp, NULL, at, &mf_w);
    if (at) IMFAttributes_Release(at);
    if (FAILED(hr) || !mf_w) { fprintf(stderr, "[clip] MFCreateSinkWriterFromURL: 0x%08lx\n", (unsigned long)hr); return 0; }

    IMFMediaType *o = NULL, *i = NULL;
    pMFCreateMediaType(&o);
    IMFMediaType_SetGUID(o, &G_MF_MT_MAJOR_TYPE, &G_MFMediaType_Video);
    IMFMediaType_SetGUID(o, &G_MF_MT_SUBTYPE, &G_MFVideoFormat_H264);
    IMFMediaType_SetUINT32(o, &G_MF_MT_AVG_BITRATE, (UINT32)(w * h * fps / 4 > 2000000 ? w * h * fps / 4 : 2000000));
    IMFMediaType_SetUINT32(o, &G_MF_MT_INTERLACE_MODE, 2  );
    IMFMediaType_SetUINT64(o, &G_MF_MT_FRAME_SIZE, pack2((UINT32)w, (UINT32)h));
    IMFMediaType_SetUINT64(o, &G_MF_MT_FRAME_RATE, pack2((UINT32)fps, 1));
    IMFMediaType_SetUINT64(o, &G_MF_MT_PIXEL_ASPECT_RATIO, pack2(1, 1));
    hr = IMFSinkWriter_AddStream(mf_w, o, &mf_vs);
    IMFMediaType_Release(o);
    if (FAILED(hr)) { fprintf(stderr, "[clip] video stream: 0x%08lx\n", (unsigned long)hr); return 0; }
    pMFCreateMediaType(&i);
    IMFMediaType_SetGUID(i, &G_MF_MT_MAJOR_TYPE, &G_MFMediaType_Video);
    IMFMediaType_SetGUID(i, &G_MF_MT_SUBTYPE, &G_MFVideoFormat_RGB32);
    IMFMediaType_SetUINT32(i, &G_MF_MT_INTERLACE_MODE, 2);
    IMFMediaType_SetUINT64(i, &G_MF_MT_FRAME_SIZE, pack2((UINT32)w, (UINT32)h));
    IMFMediaType_SetUINT64(i, &G_MF_MT_FRAME_RATE, pack2((UINT32)fps, 1));
    IMFMediaType_SetUINT64(i, &G_MF_MT_PIXEL_ASPECT_RATIO, pack2(1, 1));
    IMFMediaType_SetUINT32(i, &G_MF_MT_DEFAULT_STRIDE, (UINT32)(w * 4));
    hr = IMFSinkWriter_SetInputMediaType(mf_w, mf_vs, i, NULL);
    IMFMediaType_Release(i);
    if (FAILED(hr)) { fprintf(stderr, "[clip] video input: 0x%08lx\n", (unsigned long)hr); return 0; }

    pMFCreateMediaType(&o);
    IMFMediaType_SetGUID(o, &G_MF_MT_MAJOR_TYPE, &G_MFMediaType_Audio);
    IMFMediaType_SetGUID(o, &G_MF_MT_SUBTYPE, &G_MFAudioFormat_AAC);
    IMFMediaType_SetUINT32(o, &G_MF_MT_AUDIO_BITS_PER_SAMPLE, 16);
    IMFMediaType_SetUINT32(o, &G_MF_MT_AUDIO_SAMPLES_PER_SECOND, 48000);
    IMFMediaType_SetUINT32(o, &G_MF_MT_AUDIO_NUM_CHANNELS, 2);
    IMFMediaType_SetUINT32(o, &G_MF_MT_AUDIO_AVG_BYTES_PER_SECOND, 24000);
    hr = IMFSinkWriter_AddStream(mf_w, o, &mf_as);
    IMFMediaType_Release(o);
    if (FAILED(hr)) { fprintf(stderr, "[clip] sound stream: 0x%08lx (video only)\n", (unsigned long)hr); mf_as = (DWORD)-1; }
    else {
        pMFCreateMediaType(&i);
        IMFMediaType_SetGUID(i, &G_MF_MT_MAJOR_TYPE, &G_MFMediaType_Audio);
        IMFMediaType_SetGUID(i, &G_MF_MT_SUBTYPE, &G_MFAudioFormat_PCM);
        IMFMediaType_SetUINT32(i, &G_MF_MT_AUDIO_BITS_PER_SAMPLE, 16);
        IMFMediaType_SetUINT32(i, &G_MF_MT_AUDIO_SAMPLES_PER_SECOND, 48000);
        IMFMediaType_SetUINT32(i, &G_MF_MT_AUDIO_NUM_CHANNELS, 2);
        IMFMediaType_SetUINT32(i, &G_MF_MT_AUDIO_BLOCK_ALIGNMENT, 4);
        IMFMediaType_SetUINT32(i, &G_MF_MT_AUDIO_AVG_BYTES_PER_SECOND, 48000 * 4);
        hr = IMFSinkWriter_SetInputMediaType(mf_w, mf_as, i, NULL);
        IMFMediaType_Release(i);
        if (FAILED(hr)) { fprintf(stderr, "[clip] sound input: 0x%08lx (video only)\n", (unsigned long)hr); mf_as = (DWORD)-1; }
    }
    hr = IMFSinkWriter_BeginWriting(mf_w);
    if (FAILED(hr)) { fprintf(stderr, "[clip] BeginWriting: 0x%08lx\n", (unsigned long)hr); return 0; }
    mf_vdur = 10000000LL / fps; mf_ok = 1;
    return 1;
}
static int mf_put(DWORD stream, const void *data, DWORD bytes, LONGLONG t, LONGLONG dur) {
    IMFMediaBuffer *b = NULL; IMFSample *s = NULL; BYTE *d = NULL;
    if (FAILED(pMFCreateMemoryBuffer(bytes, &b))) return 0;
    IMFMediaBuffer_Lock(b, &d, NULL, NULL); memcpy(d, data, bytes); IMFMediaBuffer_Unlock(b);
    IMFMediaBuffer_SetCurrentLength(b, bytes);
    pMFCreateSample(&s); IMFSample_AddBuffer(s, b);
    IMFSample_SetSampleTime(s, t); IMFSample_SetSampleDuration(s, dur);
    HRESULT hr = IMFSinkWriter_WriteSample(mf_w, stream, s);
    IMFSample_Release(s); IMFMediaBuffer_Release(b);
    return SUCCEEDED(hr);
}
static int enc_video(const u8 *rgbx) {
    if (!mf_ok) return 0;
    static u8 *bgra; size_t n = (size_t)clip_w * clip_h * 4;
    if (!bgra) bgra = malloc(n);
    for (size_t k = 0; k < n; k += 4) { bgra[k] = rgbx[k + 2]; bgra[k + 1] = rgbx[k + 1]; bgra[k + 2] = rgbx[k]; bgra[k + 3] = 255; }
    return mf_put(mf_vs, bgra, (DWORD)n, (LONGLONG)clip_vframes * mf_vdur, mf_vdur);
}
static int enc_audio(const s16 *lr, int n) {
    if (!mf_ok || mf_as == (DWORD)-1) return 0;
    return mf_put(mf_as, lr, (DWORD)n * 4, (LONGLONG)(clip_aframes * 10000000ULL / 48000), (LONGLONG)n * 10000000LL / 48000);
}
static int enc_close(void) {
    if (!mf_w) return 0;
    HRESULT hr = IMFSinkWriter_Finalize(mf_w);
    IMFSinkWriter_Release(mf_w); mf_w = NULL; mf_ok = 0;
    if (pMFShutdown) pMFShutdown();
    return SUCCEEDED(hr);
}
#else

static FILE *ff_v, *ff_a; static char ff_tmpv[640], ff_tmpa[640], ff_out[600];
static int enc_open(const char *path, int w, int h, int fps) {
    enc_name = "ffmpeg (H.264 + AAC)";
    snprintf(ff_out, sizeof ff_out, "%s", path);
    snprintf(ff_tmpv, sizeof ff_tmpv, "%s.video.mp4", path);
    snprintf(ff_tmpa, sizeof ff_tmpa, "%s.sound.wav", path);
    char cmd[2000];
    snprintf(cmd, sizeof cmd, "ffmpeg -loglevel error -y -f rawvideo -pix_fmt rgba -s %dx%d -r %d -i - -c:v libx264 "
             "-preset veryfast -pix_fmt yuv420p '%s'", w, h, fps, ff_tmpv);
    ff_v = popen(cmd, "w");
    ff_a = fopen(ff_tmpa, "wb");
    if (!ff_v) return 0;
    if (ff_a) { static const u8 z[44]; fwrite(z, 1, 44, ff_a); }
    return 1;
}
static int enc_video(const u8 *rgbx) {
    if (!ff_v) return 0;
    static u8 *f; size_t n = (size_t)clip_w * clip_h * 4;
    if (!f) f = malloc(n);
    memcpy(f, rgbx, n);
    for (size_t k = 3; k < n; k += 4) f[k] = 255;
    return fwrite(f, 1, n, ff_v) == n;
}
static int enc_audio(const s16 *lr, int n) { return ff_a && fwrite(lr, 4, (size_t)n, ff_a) == (size_t)n; }
static void wav_hdr(FILE *f, unsigned frames) {
    unsigned d = frames * 4; u8 h[44];
    memcpy(h, "RIFF", 4); unsigned v = 36 + d; memcpy(h + 4, &v, 4); memcpy(h + 8, "WAVEfmt ", 8);
    v = 16; memcpy(h + 16, &v, 4); unsigned short s = 1; memcpy(h + 20, &s, 2); s = 2; memcpy(h + 22, &s, 2);
    v = 48000; memcpy(h + 24, &v, 4); v = 48000 * 4; memcpy(h + 28, &v, 4); s = 4; memcpy(h + 32, &s, 2); s = 16; memcpy(h + 34, &s, 2);
    memcpy(h + 36, "data", 4); memcpy(h + 40, &d, 4);
    fseek(f, 0, SEEK_SET); fwrite(h, 1, 44, f);
}
static int enc_close(void) {
    int ok = ff_v && pclose(ff_v) == 0; ff_v = NULL;
    if (ff_a) { wav_hdr(ff_a, (unsigned)clip_aframes); fclose(ff_a); ff_a = NULL; }
    if (!ok) return 0;
    char cmd[2400];
    if (clip_aframes) snprintf(cmd, sizeof cmd, "ffmpeg -loglevel error -y -i '%s' -i '%s' -c:v copy -c:a aac -b:a 192k '%s'",
                               ff_tmpv, ff_tmpa, ff_out);
    else snprintf(cmd, sizeof cmd, "ffmpeg -loglevel error -y -i '%s' -c copy '%s'", ff_tmpv, ff_out);
    ok = system(cmd) == 0;
    remove(ff_tmpv); remove(ff_tmpa);
    return ok;
}
#endif
