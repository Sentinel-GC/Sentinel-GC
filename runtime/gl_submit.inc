












#include <pthread.h>
#include <stdatomic.h>
#include <string.h>
#include <stdlib.h>
#include <stddef.h>
#include <time.h>

GLREC_TLS int gl_rec_on;
static unsigned glr_size = 16u << 20;
#define GLR_SIZE glr_size
#define GLR_WRAP 0xFFFFu
#define GLR_MAXCOPY (GLR_SIZE / 4)
typedef struct { unsigned short id, flags; unsigned size; } GlrHdr;
typedef struct { void *q; void (*fn)(void *); _Atomic int *done; } GlrSync;
static unsigned char *glr_buf;
static _Atomic unsigned long long glr_w, glr_r;
static pthread_mutex_t glr_mx = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t glr_cv_c = PTHREAD_COND_INITIALIZER, glr_cv_p = PTHREAD_COND_INITIALIZER;
static _Atomic int glr_csleep, glr_psleep, glr_stop, glr_alive;
static pthread_t glr_th;
static void glr_run(unsigned id, void *p);
unsigned long long g_glr_calls, g_glr_syncs, g_glr_bytes, g_glr_full_waits, g_glr_subcalls;
unsigned long long g_glr_sync_by[GLI_COUNT];
double g_glr_sync_ms;
static int (*glr_make_current)(int);
static unsigned long long glr_test_slow_us = ~0ull;

static double glr_now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void glr_timedwait(pthread_cond_t *cv) {
    struct timespec t; clock_gettime(CLOCK_REALTIME, &t);
    t.tv_nsec += 1000000; if (t.tv_nsec >= 1000000000) { t.tv_sec++; t.tv_nsec -= 1000000000; }
    pthread_cond_timedwait(cv, &glr_mx, &t);
}
static void glr_wake_consumer(void) {
    atomic_thread_fence(memory_order_seq_cst);
    if (atomic_load(&glr_csleep)) { pthread_mutex_lock(&glr_mx); pthread_cond_broadcast(&glr_cv_c); pthread_mutex_unlock(&glr_mx); }
}
static void glr_wake_producer(void) {
    atomic_thread_fence(memory_order_seq_cst);
    if (atomic_load(&glr_psleep)) { pthread_mutex_lock(&glr_mx); pthread_cond_broadcast(&glr_cv_p); pthread_mutex_unlock(&glr_mx); }
}

static void glr_room(unsigned long long need) {
    unsigned long long w = atomic_load_explicit(&glr_w, memory_order_relaxed);
    if (w + need - atomic_load_explicit(&glr_r, memory_order_acquire) <= GLR_SIZE) return;
    g_glr_full_waits++;
    for (int i = 0; i < 2000; i++) if (w + need - atomic_load_explicit(&glr_r, memory_order_acquire) <= GLR_SIZE) return;
    pthread_mutex_lock(&glr_mx);
    atomic_store(&glr_psleep, 1);
    while (w + need - atomic_load(&glr_r) > GLR_SIZE) glr_timedwait(&glr_cv_p);
    atomic_store(&glr_psleep, 0);
    pthread_mutex_unlock(&glr_mx);
}


static void glr_put_(unsigned id, unsigned flags, const void *q, unsigned qsize, unsigned nb, const void *data, unsigned poff) {
    unsigned qa = (qsize + 7) & ~7u, total = (unsigned)sizeof(GlrHdr) + qa + ((nb + 7) & ~7u);
    unsigned long long w = atomic_load_explicit(&glr_w, memory_order_relaxed);
    unsigned pos = (unsigned)(w % GLR_SIZE);
    if (pos + total > GLR_SIZE) {
        glr_room((GLR_SIZE - pos) + total);
        GlrHdr *h = (GlrHdr *)(glr_buf + pos); h->id = GLR_WRAP; h->flags = 0; h->size = GLR_SIZE - pos;
        w += GLR_SIZE - pos; pos = 0;
        atomic_store_explicit(&glr_w, w, memory_order_release);
    } else glr_room(total);
    GlrHdr *h = (GlrHdr *)(glr_buf + pos);
    h->id = (unsigned short)id; h->flags = (unsigned short)flags; h->size = total;
    unsigned char *pl = glr_buf + pos + sizeof(GlrHdr);
    memcpy(pl, q, qsize);
    if (nb) { memcpy(pl + qa, data, nb); void *np = pl + qa; memcpy(pl + poff, &np, sizeof np); }
    g_glr_calls++; g_glr_bytes += total;
    atomic_store_explicit(&glr_w, w + total, memory_order_release);
    glr_wake_consumer();
}
static void glr_put(unsigned id, const void *q, unsigned qsize, unsigned nb, const void *data, unsigned poff) {
    glr_put_(id, 0, q, qsize, nb, data, poff);
}
static void glr_wait_done(_Atomic int *done) {
    double t0 = glr_now_ms();
    for (int i = 0; i < 4000 && !atomic_load_explicit(done, memory_order_acquire); i++) ;
    if (!atomic_load_explicit(done, memory_order_acquire)) {
        pthread_mutex_lock(&glr_mx);
        atomic_store(&glr_psleep, 1);
        while (!atomic_load(done)) glr_timedwait(&glr_cv_p);
        atomic_store(&glr_psleep, 0);
        pthread_mutex_unlock(&glr_mx);
    }
    g_glr_sync_ms += glr_now_ms() - t0;
}

static void glr_sync(unsigned id, void *q) {
    _Atomic int done = 0;
    GlrSync s = {q, 0, &done};
    g_glr_syncs++; if (id < GLI_COUNT) g_glr_sync_by[id]++;
    glr_put_(id, 1, &s, sizeof s, 0, 0, 0);
    glr_wait_done(&done);
}


void glr_subcall(void (*fn)(void *), void *arg) {
    if (!gl_rec_on || !atomic_load(&glr_alive)) { fn(arg); return; }
    _Atomic int done = 0;
    GlrSync s = {arg, fn, &done};
    g_glr_subcalls++;
    glr_put_(0, 1, &s, sizeof s, 0, 0, 0);
    glr_wait_done(&done);
}

typedef struct { void (*fn)(void *); void *arg; } GlrPost;
void glr_post(void (*fn)(void *), void *arg) {
    if (!gl_rec_on || !atomic_load(&glr_alive)) { fn(arg); return; }
    GlrPost q = {fn, arg};
    g_glr_subcalls++;
    glr_put_(0, 2, &q, sizeof q, 0, 0, 0);
}

static void glr_nop(void *a) { (void)a; }
void glr_finish(void) { glr_subcall(glr_nop, 0); }

static __thread int glr_is_submit;
int glr_on_submit_thread(void) { return glr_is_submit; }
static void *glr_main(void *arg) {
    _Atomic int *started = (_Atomic int *)arg;
    glr_is_submit = 1;
    int bad = glr_make_current && glr_make_current(1);
    atomic_store(started, bad ? 2 : 1);
    if (bad) return 0;
    { const char *e = getenv("SUBMIT_TEST_SLOW_US"); glr_test_slow_us = e ? strtoull(e, 0, 10) : 0; }
    for (;;) {
        unsigned long long r = atomic_load_explicit(&glr_r, memory_order_relaxed);
        if (r == atomic_load_explicit(&glr_w, memory_order_acquire)) {
            int spun = 0;
            while (spun < 2000 && r == atomic_load_explicit(&glr_w, memory_order_acquire) && !atomic_load(&glr_stop)) spun++;
            if (r != atomic_load_explicit(&glr_w, memory_order_acquire)) continue;
            if (atomic_load(&glr_stop)) break;
            pthread_mutex_lock(&glr_mx);
            atomic_store(&glr_csleep, 1);
            while (r == atomic_load(&glr_w) && !atomic_load(&glr_stop)) glr_timedwait(&glr_cv_c);
            atomic_store(&glr_csleep, 0);
            pthread_mutex_unlock(&glr_mx);
            continue;
        }
        unsigned pos = (unsigned)(r % GLR_SIZE);
        GlrHdr *h = (GlrHdr *)(glr_buf + pos);
        unsigned size = h->size;
        if (h->id != GLR_WRAP) {
            void *pl = glr_buf + pos + sizeof(GlrHdr);
            if (glr_test_slow_us) { double t = glr_now_ms() + glr_test_slow_us / 1e3; while (glr_now_ms() < t) ; }
            if (h->flags & 1) {
                GlrSync *s = (GlrSync *)pl;
                _Atomic int *done = s->done;
                if (s->fn) s->fn(s->q); else glr_run(h->id, s->q);
                atomic_store_explicit(&glr_r, r + size, memory_order_release);
                atomic_store_explicit(done, 1, memory_order_release);
                glr_wake_producer();
                continue;
            }
            if (h->flags & 2) { GlrPost *q = (GlrPost *)pl; q->fn(q->arg); }
            else glr_run(h->id, pl);
        }
        atomic_store_explicit(&glr_r, r + size, memory_order_release);
        if (atomic_load_explicit(&glr_psleep, memory_order_relaxed)) glr_wake_producer();
    }
    if (glr_make_current) glr_make_current(0);
    return 0;
}


int glr_start(int (*make_current)(int)) {
    { const char *e = getenv("SUBMIT_RING_KB"); if (e && atoi(e) >= 1) glr_size = (unsigned)atoi(e) << 10; }
    if (!glr_buf && !(glr_buf = (unsigned char *)malloc(GLR_SIZE))) return -1;
    glr_make_current = make_current;
    atomic_store(&glr_w, 0); atomic_store(&glr_r, 0); atomic_store(&glr_stop, 0);
    static _Atomic int started; atomic_store(&started, 0);
    if (pthread_create(&glr_th, 0, glr_main, (void *)&started)) return -1;
    while (!atomic_load(&started)) { struct timespec t = {0, 100000}; nanosleep(&t, 0); }
    if (atomic_load(&started) == 2) { pthread_join(glr_th, 0); return -1; }
    atomic_store(&glr_alive, 1);
    gl_rec_on = 1;
    return 0;
}

void glr_stop_thread(void) {
    if (!atomic_load(&glr_alive)) return;
    gl_rec_on = 0;
    atomic_store(&glr_stop, 1);
    pthread_mutex_lock(&glr_mx); pthread_cond_broadcast(&glr_cv_c); pthread_mutex_unlock(&glr_mx);
    pthread_join(glr_th, 0);
    atomic_store(&glr_alive, 0);
}
int glr_active(void) { return atomic_load(&glr_alive); }
