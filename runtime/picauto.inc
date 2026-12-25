












#define PL_W 64
#define PL_H 36
typedef struct {
    int hist_v[3][PA_N]; int nhist;
    float cur[PA_N];
    float mid_settled; int cut_run;
    int fast;
    int samples, skipped;
} PicLive;
static int pa_strength_parse(const char *s) { int v = s && *s ? atoi(s) : 100; return v < 0 ? 0 : v > 100 ? 100 : v; }
static void pa_scale(int v[PA_N], int strength) {
    for (int i = 0; i < PA_N; i++) v[i] = (int)lround(v[i] * strength / 100.0);
}
static int pl_med3(int a, int b, int c) { return a > b ? (b > c ? b : a > c ? c : a) : (a > c ? a : b > c ? c : b); }

static int pl_sample(PicLive *L, const unsigned char *px, int w, int h, int strength) {
    unsigned hist[256]; memset(hist, 0, sizeof hist);
    unsigned long long sum = 0; unsigned n = 0;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { const unsigned char *p = px + ((size_t)y * w + x) * 4;
        int l = (p[0] * 77 + p[1] * 150 + p[2] * 29) >> 8; hist[l]++; sum += (unsigned)l; n++; }
    if (!n) return 0;
    float mid = (float)sum / n / 255.0f;
    if (mid < 0.03f) { L->skipped++; return 0; }
    int v[PA_N] = {0}; pf_auto(hist, v); pa_scale(v, strength);
    memcpy(L->hist_v[L->nhist % 3], v, sizeof v); L->nhist++; L->samples++;
    if (L->samples == 1) L->mid_settled = mid;


    float d = mid - L->mid_settled; if (d < 0) d = -d;
    L->cut_run = d > 0.18f ? L->cut_run + 1 : 0;
    if (L->cut_run == 2) { for (int j = 0; j < 3; j++) memcpy(L->hist_v[j], v, sizeof v); L->fast = 4; }
    int t[PA_N];
    for (int i = 0; i < PA_N; i++)
        t[i] = L->nhist >= 3 ? pl_med3(L->hist_v[0][i], L->hist_v[1][i], L->hist_v[2][i]) : v[i];
    float k = L->fast > 0 ? 0.55f : 0.25f;
    if (L->fast > 0) L->fast--;
    L->mid_settled += (mid - L->mid_settled) * k;
    int changed = 0;
    for (int i = 0; i < PA_N; i++) {
        float old = L->cur[i]; L->cur[i] += (t[i] - L->cur[i]) * k;
        if ((int)lround(old) != (int)lround(L->cur[i])) changed = 1;
    }
    return changed;
}

static void pl_combine(const PicLive *L, const int own[PA_N], int out[PA_N]) {
    for (int i = 0; i < PA_N; i++) { int v = own[i] + (L ? (int)lround(L->cur[i]) : 0); out[i] = v < -50 ? -50 : v > 50 ? 50 : v; }
}
