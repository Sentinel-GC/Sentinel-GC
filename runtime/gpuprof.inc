























#define GP_MAX 6144
#define GP_SIGS 512
enum { GPK_DRAW, GPK_BLEND, GPK_COPY, GPK_PAL, GPK_CLEAR, GPK_END, GPK_IDLE, GPK_N };
static const char *gp_kind_name[GPK_N] = {"draws (no blending)", "draws (blended)", "screen copies", "palette passes", "clears", "after the last draw", "IDLE"};
static double gp_cpu[GP_MAX]; static int gp_subbed;
static int gp_on = -1, gp_every = 300, gp_state;
static unsigned gp_frames_seen;
static int gp_n;
static u8 gp_kind[GP_MAX]; static u32 gp_sig[GP_MAX]; static u32 gp_tris[GP_MAX];
static struct { u32 key; double ns; unsigned long long n, tris; double ns_win; } gp_s[GP_SIGS];
static double gp_kns[GPK_N], gp_kns_win[GPK_N]; static unsigned gp_meas, gp_meas_win;
volatile int g_gpuprof_hitch;
unsigned long long g_gpuprof_frames;
#ifdef SENTINEL_VK
static VkQueryPool gp_vqp;
#endif
static GLuint gp_q[GP_MAX];
static int gpuprof_enabled(void) {
    if (gp_on < 0) { const char *e = getenv("GPUPROF"); gp_on = e && atoi(e) > 0;
                     const char *v = getenv("GPUPROF_EVERY"); if (v && atoi(v) > 0) gp_every = atoi(v);
                     if (gp_on) fprintf(stderr, "[gpuprof] on: one frame in %d measured on the graphics card (where its time goes)\n", gp_every); }
    return gp_on > 0;
}
static u32 gp_signature(int *blended) {
    u32 b = g_bp[0x41];
    int blend = b & 1, sf = (b >> 8) & 7, df = (b >> 5) & 7, stages = ((g_bp[0x00] >> 10) & 15) + 1, ntex = (g_bp[0x00] >> 4) & 15;
    u32 i0 = g_bp[0x88]; int tw = (i0 & 0x3FF) + 1, th = ((i0 >> 10) & 0x3FF) + 1, tf = (i0 >> 20) & 0xF;
    int z = g_bp[0x40] & 1, zw = (g_bp[0x40] >> 4) & 1;
    *blended = blend;
    u32 k = (u32)blend | (u32)sf << 1 | (u32)df << 4 | (u32)stages << 7 | (u32)(ntex ? 1 : 0) << 11 | (u32)z << 12 | (u32)zw << 13;
    if (ntex) k ^= ((u32)tw * 2654435761u) ^ ((u32)th * 40503u << 3) ^ ((u32)tf << 27);
    return k ? k : 1;
}
static char gp_text[GP_SIGS][96];
static void gp_stamp_backend(int i) {
#ifdef SENTINEL_VK
    if (vkr) { vkCmdWriteTimestamp(vr_cmd(), VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, gp_vqp, (uint32_t)i); gp_cpu[i] = -1; return; }
#endif
    glQueryCounter(gp_q[i], GL_TIMESTAMP);
    gp_cpu[i] = perf_now() * 1e9;
}

static unsigned gp_subn[GP_MAX];
static void gpuprof_submitted(void) {
    if (gp_state != 1) return;
#ifdef SENTINEL_VK
    static int queued = -1; if (queued < 0) queued = getenv("GPUPROF_QUEUED_TIME") && atoi(getenv("GPUPROF_QUEUED_TIME")) > 0;
    if (vkr && !queued) {

        unsigned n = vkc_qnext_submit();
        for (int i = gp_subbed; i <= gp_n; i++) if (gp_cpu[i] == -1) { gp_cpu[i] = -2; gp_subn[i] = n; }
        gp_subbed = gp_n + 1; return;
    }
#endif
    double now = perf_now() * 1e9;
    for (int i = gp_subbed; i <= gp_n; i++) if (gp_cpu[i] < 0) gp_cpu[i] = now;
    gp_subbed = gp_n + 1;
}

static void gpuprof_mark(int kind, u32 tris) {
    if (gp_state != 1 || gp_n >= GP_MAX - 1) return;
    u32 sig = 0; char txt[96] = "";
    if (kind == GPK_DRAW) {
        int bl; sig = gp_signature(&bl); if (bl) kind = GPK_BLEND;
        u32 i0 = g_bp[0x88], b = g_bp[0x41]; int ntex = (g_bp[0x00] >> 4) & 15, st = (int)((g_bp[0x00] >> 10) & 15) + 1;
        static const char *fac[8] = {"0", "1", "srcclr", "1-srcclr", "srca", "1-srca", "dsta", "1-dsta"};
        char tex[40] = "no texture", bl_t[40] = "opaque";
        if (ntex) snprintf(tex, sizeof tex, "texture %dx%d format %d", (int)(i0 & 0x3FF) + 1, (int)((i0 >> 10) & 0x3FF) + 1, (int)((i0 >> 20) & 0xF));
        if (b & 1) snprintf(bl_t, sizeof bl_t, "blend %s/%s", fac[(b >> 8) & 7], fac[(b >> 5) & 7]);
        snprintf(txt, sizeof txt, "%s, %d TEV stage%s, %s, depth %s", bl_t, st, st > 1 ? "s" : "", tex, (g_bp[0x40] & 1) ? "on" : "off");
    }
    int i = ++gp_n;
    gp_kind[i] = (u8)kind; gp_sig[i] = sig; gp_tris[i] = tris;
    if (sig) {
        unsigned h = sig % GP_SIGS;
        for (int p = 0; p < GP_SIGS; p++, h = (h + 1) % GP_SIGS) {
            if (gp_s[h].key == sig) break;
            if (!gp_s[h].key) { gp_s[h].key = sig; snprintf(gp_text[h], sizeof gp_text[h], "%s", txt); break; }
        }
    }
    gp_stamp_backend(i);
}

static void gp_take(const unsigned long long *t) {
    double tot = 0, off = 0; int have = 0;
    for (int i = 0; i <= gp_n; i++) if (gp_cpu[i] >= 0) { double o = (double)t[i] - gp_cpu[i]; if (!have || o < off) off = o; have = 1; }
    for (int i = 1; i <= gp_n; i++) {
        double d = t[i] > t[i - 1] ? (double)(t[i] - t[i - 1]) : 0;
        tot += d;
        if (have && gp_cpu[i] >= 0) {
            double idle = gp_cpu[i] + off - (double)t[i - 1];
            if (idle > d) idle = d;
            if (idle > 0) { d -= idle; gp_kns[GPK_IDLE] += idle; gp_kns_win[GPK_IDLE] += idle; }
        }
        gp_kns[gp_kind[i]] += d; gp_kns_win[gp_kind[i]] += d;
        if (gp_sig[i]) {
            unsigned h = gp_sig[i] % GP_SIGS;
            for (int p = 0; p < GP_SIGS; p++, h = (h + 1) % GP_SIGS)
                if (gp_s[h].key == gp_sig[i]) { gp_s[h].ns += d; gp_s[h].ns_win += d; gp_s[h].n++; gp_s[h].tris += gp_tris[i]; break; }
        }
    }
    (void)tot;
    gp_meas++; gp_meas_win++; g_gpuprof_frames++;
}
static void gp_try_read(void) {
    unsigned long long t[GP_MAX];
#ifdef SENTINEL_VK
    if (vkr) {
        VkResult r = vkGetQueryPoolResults(g_vk.dev, gp_vqp, 0, (uint32_t)gp_n + 1, sizeof(unsigned long long) * (gp_n + 1), t, 8, VK_QUERY_RESULT_64_BIT);
        if (r != VK_SUCCESS) return;
        for (int i = 0; i <= gp_n; i++) t[i] = (unsigned long long)(t[i] * vr_ts_ns);
        for (int i = 0; i <= gp_n; i++)
            if (gp_cpu[i] == -2) { unsigned long long s = vkc_qsubmit_time(gp_subn[i]); gp_cpu[i] = s ? (double)s : -1; }
        gp_take(t); gp_state = 0; return;
    }
#endif
    GLint ok = 0; glGetQueryObjectiv(gp_q[gp_n], GL_QUERY_RESULT_AVAILABLE, &ok);
    if (!ok) return;
    for (int i = 0; i <= gp_n; i++) glGetQueryObjectui64v(gp_q[i], GL_QUERY_RESULT, &t[i]);
    gp_take(t); gp_state = 0;
}
static void gpuprof_window(void);

static void gpuprof_frame_end(void) {
    if (!gpuprof_enabled()) return;
    if (gp_state == 1) {

        int i = ++gp_n; gp_kind[i] = GPK_END; gp_sig[i] = 0; gp_tris[i] = 0; gp_stamp_backend(i);
        gp_state = 2; g_gpuprof_hitch = 1;
#ifdef SENTINEL_VK
        if (vkr) vr_submit(0, VK_NULL_HANDLE, VK_NULL_HANDLE);
#endif
        return;
    }
    { static double wt; double now = perf_now(); if (!wt) wt = now;
      if (now - wt >= 10.0) { wt = now; gpuprof_window(); } }
    if (gp_state == 2) { gp_try_read(); return; }
    if (++gp_frames_seen < (unsigned)gp_every) return;
    gp_frames_seen = 0;
#ifdef SENTINEL_VK
    if (vkr) {
        if (!gp_vqp) { VkQueryPoolCreateInfo qi = {VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO, NULL, 0, VK_QUERY_TYPE_TIMESTAMP, GP_MAX, 0};
                       if (vkCreateQueryPool(g_vk.dev, &qi, NULL, &gp_vqp) != VK_SUCCESS) { gp_on = 0; return; } }
        vr_rp_end(); vkCmdResetQueryPool(vr_cmd(), gp_vqp, 0, GP_MAX);
    } else
#endif
    if (!gp_q[0]) { glGenQueries(GP_MAX, gp_q); if (!gp_q[0]) { gp_on = 0; return; } }
    gp_n = 0; gp_state = 1; gp_subbed = 0;
    gp_stamp_backend(0);
}

static void gp_line(char *o, size_t n, double *kns, unsigned meas, int win) {
    double tot = 0; for (int k = 0; k < GPK_IDLE; k++) tot += kns[k];
    int l = snprintf(o, n, "%.2f ms per frame on the graphics card =", tot / meas / 1e6);
    for (int k = 0; k < GPK_IDLE; k++) if (kns[k] > 0) l += snprintf(o + l, n - l, " %s %.2f +", gp_kind_name[k], kns[k] / meas / 1e6);
    if (l > 0 && o[l - 1] == '+') o[--l] = 0;
    if (kns[GPK_IDLE] > 0) l += snprintf(o + l, n - l, "| idle %.2f ms (the card waited for our commands)", kns[GPK_IDLE] / meas / 1e6);
    int top = win ? 3 : 12; int used[12] = {0};
    for (int r = 0; r < top; r++) {
        int best = -1; double bv = 0;
        for (int h = 0; h < GP_SIGS; h++) {
            double v = win ? gp_s[h].ns_win : gp_s[h].ns; int u = 0;
            for (int q = 0; q < r; q++) u |= used[q] == h + 1;
            if (!u && v > bv) { bv = v; best = h; }
        }
        if (best < 0) break;
        used[r] = best + 1;
        if (win) l += snprintf(o + l, n - l, "%s %.2f ms: %s", r ? ";" : " | heaviest:", bv / meas / 1e6, gp_text[best]);
        else fprintf(stderr, "[gpuprof]   %5.2f ms per frame (%4.1f %%), %5.1f batches, %6.0f triangles: %s\n", bv / meas / 1e6,
                     tot > 0 ? bv * 100 / tot : 0, (double)gp_s[best].n / meas, (double)gp_s[best].tris / meas, gp_text[best]);
    }
}
static void gpuprof_window(void) {
    if (gp_on <= 0 || !gp_meas_win) return;
    char o[900]; gp_line(o, sizeof o, gp_kns_win, gp_meas_win, 1);
    fprintf(stderr, "[gpuprof] 10 s: %u measured frame(s): %s\n", gp_meas_win, o);
    memset(gp_kns_win, 0, sizeof gp_kns_win); for (int h = 0; h < GP_SIGS; h++) gp_s[h].ns_win = 0; gp_meas_win = 0;
}
static void gpuprof_session(void) {
    if (gp_on <= 0 || !gp_meas) return;
    char o[600]; double tot = 0; for (int k = 0; k < GPK_IDLE; k++) tot += gp_kns[k];
    fprintf(stderr, "[gpuprof] session: %u measured frames, average %.2f ms per frame on the graphics card (busy; + %.2f ms idle, waiting for our commands); heaviest draw states:\n", gp_meas, tot / gp_meas / 1e6, gp_kns[GPK_IDLE] / gp_meas / 1e6);
    gp_line(o, sizeof o, gp_kns, gp_meas, 0);
    fprintf(stderr, "[gpuprof] session split: %s\n", o);
}
