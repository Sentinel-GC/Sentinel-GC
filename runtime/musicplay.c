





































#include <math.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef int16_t s16; typedef int32_t s32; typedef uint32_t u32;

int smix_get(int cls) __attribute__((weak)); void smix_set(int cls, int p) __attribute__((weak));

enum { MP_SONGS = 8192, MP_LISTS = 512, MP_Q = 8192, MP_RING = 1 << 16 };
typedef struct { char key[96], game[96], title[128]; int secs, resume  ; char *cover;   } MPSong;
typedef struct { char name[96]; int *idx, n; } MPList;
static MPSong *mp_songs; static int mp_nsongs;
static MPList mp_lists[MP_LISTS]; static int mp_npl, mp_nalb;
static int mp_recent[64], mp_nrecent;
static char mp_dir[1024]; static int mp_loaded;
enum { MP_COVERS = 256 };
static struct { char game[96]; char *path; } mp_cov[MP_COVERS]; static int mp_ncov;


static pthread_mutex_t mp_lock = PTHREAD_MUTEX_INITIALIZER;
static int mp_q[MP_Q], mp_qn, mp_qi = -1, mp_shuffle, mp_repeat = 1;
static atomic_int mp_cmd;
static atomic_int mp_paused, mp_strength = 50, mp_mine, mp_user_music = -1, mp_waiting, mp_song = -1;

static s16 mp_ring[MP_RING * 2];
static atomic_uint mp_w, mp_r, mp_flush_to, mp_flush_gen; static unsigned mp_flush_seen;
static atomic_int mp_rate = 32000; static atomic_uint mp_used;
static atomic_int mp_gain_q12 = 4096;
static double mp_lvl_fast, mp_lvl_ref, mp_silent_s;
unsigned long long g_musicplay_frames;

static char mp_prefs[1024]; static int mp_remember, mp_src = -1;
static void mp_prefs_apply(void);
static int mp_path(char *out, size_t n, const char *name) { return snprintf(out, n, "%s/%s", mp_dir, name) < (int)n; }
static char *mp_tok(char **s) { char *t = *s; if (!t) return NULL; char *e = strchr(t, '\t'); if (e) { *e = 0; *s = e + 1; } else *s = NULL; return t; }
static int mp_find(const char *key) { for (int i = 0; i < mp_nsongs; i++) if (!strcmp(mp_songs[i].key, key)) return i; return -1; }
static void *mp_feeder(void *arg);

int musicplay_available(void) {
    if (!mp_loaded) {
        mp_loaded = 1; const char *d = getenv("SENTINEL_MUSIC_DIR");
        if (!d || !d[0] || strlen(d) >= sizeof mp_dir) return 0;
        strcpy(mp_dir, d);
        char p[1100]; if (!mp_path(p, sizeof p, "lib.txt")) return 0;
        FILE *f = fopen(p, "rb"); if (!f) return 0;
        mp_songs = calloc(MP_SONGS, sizeof *mp_songs);
        static char line[1 << 17];
        while (mp_songs && fgets(line, sizeof line, f)) {
            line[strcspn(line, "\r\n")] = 0; char *s = line, *k = mp_tok(&s);
            if (k && !strcmp(k, "S") && mp_nsongs < MP_SONGS) {
                char *key = mp_tok(&s), *g = mp_tok(&s), *t = mp_tok(&s), *sec = mp_tok(&s);
                if (!key || !g || !t || !key[0] || strchr(key, ' ') || mp_find(key) >= 0) continue;
                MPSong *o = &mp_songs[mp_nsongs++];
                snprintf(o->key, sizeof o->key, "%s", key); snprintf(o->game, sizeof o->game, "%s", g); snprintf(o->title, sizeof o->title, "%s", t);
                o->secs = sec ? atoi(sec) : 0;
            } else if (k && !strcmp(k, "T")) {
                char *key = mp_tok(&s), *sec = mp_tok(&s); int i = key ? mp_find(key) : -1;
                if (i >= 0 && sec) { int v = atoi(sec); mp_songs[i].resume = v > 0 && v < 400000 ? v : 0; }
            } else if (k && !strcmp(k, "K")) {
                char *key = mp_tok(&s), *path = mp_tok(&s); int i = key ? mp_find(key) : -1;
                if (i >= 0 && path && path[0] && !mp_songs[i].cover) mp_songs[i].cover = strdup(path);
            } else if (k && !strcmp(k, "C") && mp_ncov < MP_COVERS) {
                char *g = mp_tok(&s), *path = mp_tok(&s);
                if (!g || !path || !g[0] || !path[0]) continue;
                snprintf(mp_cov[mp_ncov].game, sizeof mp_cov[0].game, "%s", g);
                if ((mp_cov[mp_ncov].path = strdup(path))) mp_ncov++;
            } else if (k && !strcmp(k, "R")) {
                char *keys = s ? s : (char *)"", *sv = NULL;
                for (char *t = strtok_r(keys, " ", &sv); t && mp_nrecent < 64; t = strtok_r(NULL, " ", &sv)) { int i = mp_find(t); if (i >= 0) mp_recent[mp_nrecent++] = i; }
            } else if (k && !strcmp(k, "P") && mp_npl < MP_LISTS / 2) {
                char *name = mp_tok(&s), *keys = s ? s : (char *)"";
                if (!name || !name[0]) continue;
                MPList *pl = &mp_lists[mp_npl]; snprintf(pl->name, sizeof pl->name, "%s", name);
                if (!(pl->idx = calloc(MP_Q, sizeof(int)))) continue;
                char *sv = NULL;
                for (char *t = strtok_r(keys, " ", &sv); t && pl->n < MP_Q; t = strtok_r(NULL, " ", &sv)) { int i = mp_find(t); if (i >= 0) pl->idx[pl->n++] = i; }
                mp_npl++;
            }
        }
        fclose(f);
        for (int i = 0; i < mp_nsongs; i++) {
            int a = mp_npl; while (a < mp_npl + mp_nalb && strcmp(mp_lists[a].name, mp_songs[i].game)) a++;
            if (a == mp_npl + mp_nalb) { if (a >= MP_LISTS || !(mp_lists[a].idx = calloc(MP_Q, sizeof(int)))) continue;
                snprintf(mp_lists[a].name, sizeof mp_lists[a].name, "%s", mp_songs[i].game); mp_nalb++; }
            if (mp_lists[a].n < MP_Q) mp_lists[a].idx[mp_lists[a].n++] = i;
        }
        if (mp_nsongs) { pthread_t th; if (pthread_create(&th, NULL, mp_feeder, NULL) == 0) pthread_detach(th); else mp_nsongs = 0; }
        if (mp_nsongs) mp_prefs_apply();
    }
    return mp_nsongs > 0;
}

int musicplay_count(void) { return musicplay_available() ? mp_nsongs : 0; }
const char *musicplay_title(int i) { return i >= 0 && i < mp_nsongs ? mp_songs[i].title : ""; }
const char *musicplay_game(int i) { return i >= 0 && i < mp_nsongs ? mp_songs[i].game : ""; }
int musicplay_secs(int i) { return i >= 0 && i < mp_nsongs ? mp_songs[i].secs : 0; }

const char *musicplay_cover(int i) {
    if (i < 0 || i >= mp_nsongs) return "";
    if (mp_songs[i].cover) return mp_songs[i].cover;
    for (int k = 0; k < mp_ncov; k++) if (!strcmp(mp_cov[k].game, mp_songs[i].game)) return mp_cov[k].path;
    return "";
}

int musicplay_sources(void) { return musicplay_count() ? 1 + mp_npl + mp_nalb : 0; }
int musicplay_source_kind(int s) { return s <= 0 ? 0 : s <= mp_npl ? 1 : 2; }
const char *musicplay_source_name(int s) { return s <= 0 ? "All songs" : s <= mp_npl + mp_nalb ? mp_lists[s - 1].name : ""; }
int musicplay_source_len(int s) { return s <= 0 ? mp_nsongs : s <= mp_npl + mp_nalb ? mp_lists[s - 1].n : 0; }
int musicplay_source_song(int s, int k) { if (k < 0 || k >= musicplay_source_len(s)) return -1; return s <= 0 ? k : mp_lists[s - 1].idx[k]; }
int musicplay_current(void) { return atomic_load(&mp_song); }
int musicplay_waiting(void) { return atomic_load(&mp_waiting); }
int musicplay_paused(void) { return atomic_load(&mp_paused); }
double musicplay_elapsed(void) { int r = atomic_load(&mp_rate); return r > 0 ? (double)atomic_load(&mp_used) / r : 0; }
int musicplay_mine(void) { return atomic_load(&mp_mine); }
int musicplay_strength(void) { return atomic_load(&mp_strength); }
int musicplay_shuffle(void) { return mp_shuffle; }
int musicplay_repeat(void) { return mp_repeat; }
double musicplay_gain(void) { return atomic_load(&mp_gain_q12) / 4096.0; }

static int smix_music(void) { return smix_get ? smix_get(0) : 100; }
int musicplay_level_pct(void) { int u = atomic_load(&mp_user_music); return atomic_load(&mp_mine) ? (u >= 0 ? u : 100) : smix_music(); }
static void mp_prefs_save(void);
void musicplay_set_strength(int s) { atomic_store(&mp_strength, s < 0 ? 0 : s > 100 ? 100 : s); mp_prefs_save(); }
void musicplay_set_repeat(int r) { mp_repeat = r < 0 || r > 2 ? 1 : r; }
void musicplay_set_shuffle(int s) { mp_shuffle = !!s; }
void musicplay_pause(int p) { atomic_store(&mp_paused, !!p); }
void musicplay_set_mine(int on) {
    on = !!on; if (on == atomic_load(&mp_mine) || (on && !musicplay_count())) return;
    if (on) { atomic_store(&mp_user_music, smix_music()); if (smix_set) smix_set(0, 0); }
    else { int u = atomic_load(&mp_user_music); if (smix_set) smix_set(0, u >= 0 ? u : 100); atomic_store(&mp_user_music, -1); }
    mp_lvl_fast = mp_lvl_ref = 0; mp_silent_s = 0; atomic_store(&mp_gain_q12, 4096);
    atomic_store(&mp_mine, on); mp_prefs_save();
}

int musicplay_music_slider(int pct) {
    if (!atomic_load(&mp_mine)) return 0;
    atomic_store(&mp_user_music, pct < 0 ? 0 : pct > 150 ? 150 : pct); return 1;
}
static void mp_none_locked(void) { mp_qi = -1; atomic_store(&mp_song, -1); atomic_fetch_add(&mp_cmd, 1); }
static void mp_start_locked(int qi) {
    if (mp_qn <= 0) { mp_none_locked(); return; }
    if (qi >= mp_qn) { if (mp_repeat == 0) { mp_none_locked(); return; } qi = 0; }
    if (qi < 0) qi = mp_qn - 1;
    mp_qi = qi; atomic_store(&mp_waiting, 1); atomic_store(&mp_song, mp_q[qi]); atomic_store(&mp_paused, 0); atomic_fetch_add(&mp_cmd, 1);
}
void musicplay_play_source(int s, int from) {
    int n = musicplay_source_len(s); if (!musicplay_count() || n <= 0) return;
    if (n > MP_Q) n = MP_Q;
    if (from < 0 || from >= n) from = 0;
    pthread_mutex_lock(&mp_lock);
    for (int k = 0; k < n; k++) mp_q[k] = musicplay_source_song(s, k);
    mp_qn = n;
    if (mp_shuffle) {
        int t = mp_q[0]; mp_q[0] = mp_q[from]; mp_q[from] = t;
        for (int i = n - 1; i > 1; i--) { int j = 1 + rand() % i; t = mp_q[i]; mp_q[i] = mp_q[j]; mp_q[j] = t; }
        from = 0;
    }
    mp_start_locked(from);
    pthread_mutex_unlock(&mp_lock);
    mp_src = s; mp_prefs_save();
}
void musicplay_play_list(const int *songs, int n, int from) {
    if (!musicplay_count() || n <= 0) return;
    if (n > MP_Q) n = MP_Q;
    if (from < 0 || from >= n) from = 0;
    pthread_mutex_lock(&mp_lock);
    mp_qn = 0; for (int k = 0; k < n; k++) if (songs[k] >= 0 && songs[k] < mp_nsongs) mp_q[mp_qn++] = songs[k]; else if (k < from) from--;
    mp_start_locked(from);
    pthread_mutex_unlock(&mp_lock);
    mp_src = 0; mp_prefs_save();
}
int musicplay_source_playing(void) { return mp_src; }


int musicplay_step_source(int d) {
    int ns = musicplay_sources(); if (ns < 2) return -1;
    int s = mp_src < 1 ? (d > 0 ? 0 : 1) : mp_src;
    s = (s - 1 + d % (ns - 1) + (ns - 1)) % (ns - 1) + 1;
    musicplay_play_source(s, 0);
    return s;
}
int musicplay_remember(void) { return mp_remember; }
void musicplay_set_remember(int on) {
    if (!mp_prefs[0]) { const char *e = getenv("SENTINEL_MUSIC_PREFS"); if (e && strlen(e) < sizeof mp_prefs) strcpy(mp_prefs, e); }
    if (!mp_prefs[0]) return;
    mp_remember = !!on;
    if (mp_remember) mp_prefs_save(); else remove(mp_prefs);
}
static void mp_prefs_save(void) {
    if (!mp_remember || !mp_prefs[0]) return;
    char t[1100]; snprintf(t, sizeof t, "%s.tmp", mp_prefs);
    FILE *f = fopen(t, "w"); if (!f) return;
    fprintf(f, "remember 1\nmine %d\nlist %s\nstrength %d\n", atomic_load(&mp_mine), musicplay_source_name(mp_src < 0 ? 0 : mp_src), atomic_load(&mp_strength));
    fclose(f); remove(mp_prefs); rename(t, mp_prefs);
}
static void mp_prefs_apply(void) {
    const char *e = getenv("SENTINEL_MUSIC_PREFS"); if (!e || !e[0] || strlen(e) >= sizeof mp_prefs) return;
    strcpy(mp_prefs, e);
    FILE *f = fopen(mp_prefs, "r"); if (!f) return;
    char line[256], list[128] = ""; int rem = 0, mine = 0, st = -1;
    while (fgets(line, sizeof line, f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (!strncmp(line, "remember ", 9)) rem = atoi(line + 9);
        else if (!strncmp(line, "mine ", 5)) mine = atoi(line + 5);
        else if (!strncmp(line, "strength ", 9)) st = atoi(line + 9);
        else if (!strncmp(line, "list ", 5)) snprintf(list, sizeof list, "%s", line + 5);
    }
    fclose(f);
    if (!rem) return;
    if (st >= 0) atomic_store(&mp_strength, st < 0 ? 0 : st > 100 ? 100 : st);
    int src = 0; for (int k = 1; k < musicplay_sources(); k++) if (!strcmp(musicplay_source_name(k), list)) { src = k; break; }
    mp_src = src;
    if (mine) { atomic_store(&mp_user_music, smix_music()); if (smix_set) smix_set(0, 0); atomic_store(&mp_mine, 1); musicplay_play_source(src, 0); }
    mp_remember = 1;
}

int musicplay_song_album(int i) {
    if (i < 0 || i >= mp_nsongs) return -1;
    for (int a = mp_npl; a < mp_npl + mp_nalb; a++) if (!strcmp(mp_lists[a].name, mp_songs[i].game)) return a + 1;
    return -1;
}
int musicplay_recent_albums(int *out, int n) {
    int k = 0;
    for (int r = 0; r < mp_nrecent && k < n; r++) {
        int a = musicplay_song_album(mp_recent[r]), dup = 0;
        for (int j = 0; j < k; j++) dup |= out[j] == a;
        if (a > 0 && !dup) out[k++] = a;
    }
    return k;
}
void musicplay_play_next(int song) {
    if (song < 0 || song >= mp_nsongs) return;
    pthread_mutex_lock(&mp_lock);
    if (mp_qn > 0 && mp_qi >= 0 && atomic_load(&mp_song) >= 0) {
        if (mp_qn >= MP_Q) mp_qn = MP_Q - 1;
        memmove(&mp_q[mp_qi + 2], &mp_q[mp_qi + 1], (size_t)(mp_qn - mp_qi - 1) * sizeof mp_q[0]);
        mp_q[mp_qi + 1] = song; mp_qn++;
    } else { mp_q[0] = song; mp_qn = 1; mp_start_locked(0); }
    pthread_mutex_unlock(&mp_lock);
}
int musicplay_upnext(void) {
    pthread_mutex_lock(&mp_lock);
    int r = -1;
    if (atomic_load(&mp_song) >= 0 && mp_qn > 0) {
        if (mp_repeat == 2) r = mp_q[mp_qi]; else if (mp_qi + 1 < mp_qn) r = mp_q[mp_qi + 1]; else if (mp_repeat == 1) r = mp_q[0];
    }
    pthread_mutex_unlock(&mp_lock);
    return r;
}
int musicplay_add(int s, int song) {
    if (musicplay_source_kind(s) != 1 || song < 0 || song >= mp_nsongs) return 0;
    MPList *pl = &mp_lists[s - 1];
    for (int k = 0; k < pl->n; k++) if (pl->idx[k] == song) return 0;
    if (pl->n >= MP_Q) return 0;
    pl->idx[pl->n++] = song;
    char p[1100]; if (!mp_path(p, sizeof p, "add.txt")) return 1;
    FILE *f = fopen(p, "ab"); if (f) { fprintf(f, "%s\t%s\n", pl->name, mp_songs[song].key); fclose(f); }
    return 1;
}
void musicplay_step(int d) { pthread_mutex_lock(&mp_lock); if (mp_qn) mp_start_locked(mp_qi + d); pthread_mutex_unlock(&mp_lock); }
void musicplay_stop(void) { pthread_mutex_lock(&mp_lock); mp_qn = 0; mp_none_locked(); pthread_mutex_unlock(&mp_lock); }


static void mp_sleep_ms(int ms) { struct timespec t = {0, ms * 1000000L}; nanosleep(&t, NULL); }
static void mp_want(const char *key) {
    char a[1100], b[1100];
    if (!mp_path(a, sizeof a, "want.tmp") || !mp_path(b, sizeof b, "want.txt")) return;
    FILE *f = fopen(a, "wb"); if (!f) return;
    fprintf(f, "%s\n", key); fclose(f);
    remove(b); rename(a, b);
}




void *flac_open(FILE *f, int *rate, int *ch); int flac_read(void *h, int16_t *out, int frames); void flac_close(void *h);
void *mp3_open(FILE *f, int *rate, int *ch); int mp3_read(void *h, int16_t *out, int frames); void mp3_close(void *h);
void *ogg_open(FILE *f, int *rate, int *ch); int ogg_read(void *h, int16_t *out, int frames); void ogg_close(void *h);
void *aac_open(FILE *f, int *rate, int *ch); int aac_read(void *h, int16_t *out, int frames); void aac_close(void *h);
typedef struct { void *h; int (*read)(void *, int16_t *, int); void (*close)(void *); } MPDec;
static MPDec mp_dec;
static FILE *mp_open_ready(const char *key, int *rate, int *ch, long *bytes) {
    char p[1100]; if (!mp_path(p, sizeof p, "ready.txt")) return NULL;
    FILE *f = fopen(p, "rb"); if (!f) return NULL;
    char line[2400] = {0}; int ok = fgets(line, sizeof line, f) != NULL; fclose(f);
    if (!ok) return NULL;
    line[strcspn(line, "\r\n")] = 0; char *s = line, *k = mp_tok(&s), *wav = mp_tok(&s), *sz = mp_tok(&s);
    if (!k || !wav || strcmp(k, key)) return NULL;
    FILE *w = fopen(wav, "rb"); if (!w) return NULL;
    unsigned char h[12]; if (fread(h, 1, 12, w) != 12) { fclose(w); return NULL; }
    if (!memcmp(h, "fLaC", 4)) {
        rewind(w); void *d = flac_open(w, rate, ch);
        if (!d) { fclose(w); return NULL; }
        mp_dec = (MPDec){d, flac_read, flac_close}; *bytes = 0;
        return w;
    }
    if (!memcmp(h, "OggS", 4)) {
        rewind(w); void *d = ogg_open(w, rate, ch);
        if (!d) { fclose(w); return NULL; }
        mp_dec = (MPDec){d, ogg_read, ogg_close}; *bytes = 0;
        return w;
    }
    if (!memcmp(h + 4, "ftyp", 4) || (h[0] == 0xff && (h[1] & 0xf6) == 0xf0)) {
        rewind(w); void *d = aac_open(w, rate, ch);
        if (!d) { fclose(w); return NULL; }
        mp_dec = (MPDec){d, aac_read, aac_close}; *bytes = 0;
        return w;
    }
    if (!memcmp(h, "ID3", 3) || (h[0] == 0xff && (h[1] & 0xe6) == 0xe2)) {
        rewind(w); void *d = mp3_open(w, rate, ch);
        if (d) { mp_dec = (MPDec){d, mp3_read, mp3_close}; *bytes = 0; return w; }
        rewind(w); d = aac_open(w, rate, ch);
        if (!d) { fclose(w); return NULL; }
        mp_dec = (MPDec){d, aac_read, aac_close}; *bytes = 0;
        return w;
    }
    if (memcmp(h, "RIFF", 4) || memcmp(h + 8, "WAVE", 4)) { fclose(w); return NULL; }
    int r = 0, c = 0, bits = 0; long data = -1;
    for (int guard = 0; guard < 32; guard++) {
        unsigned char ck[8]; if (fread(ck, 1, 8, w) != 8) break;
        u32 len = ck[4] | ck[5] << 8 | ck[6] << 16 | (u32)ck[7] << 24;
        if (!memcmp(ck, "fmt ", 4)) { unsigned char fm[16]; if (len < 16 || fread(fm, 1, 16, w) != 16) break;
            c = fm[2] | fm[3] << 8; r = (int)(fm[4] | fm[5] << 8 | fm[6] << 16 | (u32)fm[7] << 24); bits = fm[14] | fm[15] << 8;
            if (len > 16) fseek(w, (long)(len - 16 + (len & 1)), SEEK_CUR);
            continue; }
        if (!memcmp(ck, "data", 4)) { data = ftell(w); break; }
        fseek(w, (long)(len + (len & 1)), SEEK_CUR);
    }
    if (data < 0 || (c != 1 && c != 2) || bits != 16 || r < 4000 || r > 192000) { fclose(w); return NULL; }
    *rate = r; *ch = c; *bytes = (sz ? atol(sz) : 0) - data;
    return w;
}
static void mp_flush(void) {
    atomic_store(&mp_flush_to, atomic_load(&mp_w)); atomic_fetch_add(&mp_flush_gen, 1); atomic_store(&mp_used, 0);
}





enum { MP_LONG_SECS = 600, MP_POS_EVERY = 5, MP_POS_HEAD = 15 };
int musicplay_resume_of(int i) { return i >= 0 && i < mp_nsongs ? mp_songs[i].resume : 0; }
static void mp_pos_write(int song, int secs) {
    char p[1100], q[1100]; if (song < 0 || song >= mp_nsongs || !mp_path(p, sizeof p, "pos.txt") || !mp_path(q, sizeof q, "pos.tmp")) return;
    FILE *f = fopen(q, "wb"); if (!f) return;
    fprintf(f, "%s\t%d\n", mp_songs[song].key, secs); fclose(f);
#ifdef _WIN32
    remove(p);
#endif
    if (rename(q, p) != 0) remove(q);
    mp_songs[song].resume = secs;
}

static int mp_pos_value(int song, double elapsed) {
    if (song < 0 || song >= mp_nsongs) return -1;
    int isl = mp_songs[song].secs >= MP_LONG_SECS || mp_songs[song].resume > 0 || elapsed >= MP_LONG_SECS;
    if (!isl) return -1;
    return elapsed < MP_POS_HEAD ? -1 : (int)elapsed;
}
static void *mp_feeder(void *arg) {
    (void)arg;
    int seen = -1, ch = 2, rate = 32000, eof = 0, stall = 0; FILE *f = NULL; long left = 0;
    double pos_base = 0; int pos_last = -1; unsigned pos_at = 0; (void)pos_base;
    static unsigned char raw[8192 * 4];
    for (;;) {
        int cmd = atomic_load(&mp_cmd), song = atomic_load(&mp_song);
        if (cmd != seen) {
            seen = cmd; if (mp_dec.h) { mp_dec.close(mp_dec.h); mp_dec.h = NULL; } if (f) fclose(f); f = NULL; eof = 0; stall = 0; mp_flush();
            atomic_store(&mp_waiting, song >= 0);
            if (song >= 0) mp_want(mp_songs[song].key);
        }
        if (song >= 0 && !f && !eof) {
            if ((f = mp_open_ready(mp_songs[song].key, &rate, &ch, &left))) {
                atomic_store(&mp_rate, rate);
                int from = mp_songs[song].resume;
                if (from > 0 && rate > 0) {
                    long long skip = (long long)from * rate, done = 0;
                    if (!mp_dec.h) {
                        long long by = skip * ch * 2; if (left > 0 && by >= left) by = 0;
                        long cur = ftell(f), end = cur; if (by > 0 && fseek(f, 0, SEEK_END) == 0) { end = ftell(f); fseek(f, cur, SEEK_SET); }
                        if (by > 0 && cur >= 0 && cur + by > end) by = 0;
                        if (by > 0 && fseek(f, (long)by, SEEK_CUR) == 0) { if (left > 0) left -= (long)by; done = skip; }
                    } else {
                        static s16 junk[4096 * 2];
                        while (done < skip && atomic_load(&mp_cmd) == seen) {
                            int want_fr = skip - done > 4096 ? 4096 : (int)(skip - done), fr = mp_dec.read(mp_dec.h, junk, want_fr);
                            if (fr <= 0) break;
                            done += fr;
                        }
                        if (done < skip) {
                            mp_dec.close(mp_dec.h); mp_dec.h = NULL; fclose(f); f = NULL; mp_songs[song].resume = 0; done = 0;
                            if (atomic_load(&mp_cmd) != seen) continue;
                            if (!(f = mp_open_ready(mp_songs[song].key, &rate, &ch, &left))) { mp_sleep_ms(40); continue; }
                        }
                    }
                    if (atomic_load(&mp_cmd) != seen) continue;
                    atomic_store(&mp_used, (unsigned)done);
                    pos_base = (double)done / rate;
                } else pos_base = 0;
                pos_last = -1; pos_at = 0;
                atomic_store(&mp_waiting, 0);
            }
            else { mp_sleep_ms(40); continue; }
        }
        if (!f) { mp_sleep_ms(30); continue; }
        {   unsigned now_s = (unsigned)time(NULL);
            if (now_s - pos_at >= MP_POS_EVERY && !atomic_load(&mp_paused)) { pos_at = now_s;
                int v = mp_pos_value(song, musicplay_elapsed());
                if (v >= 0 && v != pos_last) { pos_last = v; mp_pos_write(song, v); } }
        }
        unsigned w = atomic_load(&mp_w), r = atomic_load(&mp_r), room = MP_RING - (w - r) - 1;
        if (room < 2048) { mp_sleep_ms(10); continue; }
        if (mp_dec.h) {
            static int16_t pcm[4096 * 2];
            int fr = mp_dec.read(mp_dec.h, pcm, room > 4096 ? 4096 : (int)room);
            if (fr <= 0) {
                mp_dec.close(mp_dec.h); mp_dec.h = NULL; eof = 1; fclose(f); f = NULL;
                while (atomic_load(&mp_cmd) == seen && atomic_load(&mp_r) != atomic_load(&mp_w)) mp_sleep_ms(10);
                if (atomic_load(&mp_cmd) == seen && (pos_last >= 0 || mp_songs[song].resume > 0)) { mp_pos_write(song, 0); pos_last = -1; }
                pthread_mutex_lock(&mp_lock);
                if (atomic_load(&mp_cmd) == seen && mp_qn) mp_start_locked(mp_repeat == 2 ? mp_qi : mp_qi + 1);
                pthread_mutex_unlock(&mp_lock);
                continue;
            }
            for (int i = 0; i < fr; i++) { unsigned at = (w + (unsigned)i) % MP_RING; mp_ring[2 * at] = pcm[i * ch]; mp_ring[2 * at + 1] = pcm[i * ch + (ch == 2)]; }
            if (atomic_load(&mp_cmd) == seen) atomic_store(&mp_w, w + (unsigned)fr);
            continue;
        }
        size_t want = (room > 8192 ? 8192 : room) * (size_t)(ch * 2);
        if (left > 0 && (long)want > left) want = (size_t)left;
        want -= want % (size_t)(ch * 2);
        size_t got = want ? fread(raw, 1, want, f) : 0;
        got -= got % (size_t)(ch * 2);
        if (!got) {
            clearerr(f);
            if (left <= 0 || ++stall > 600) {

                eof = 1; fclose(f); f = NULL;
                while (atomic_load(&mp_cmd) == seen && atomic_load(&mp_r) != atomic_load(&mp_w)) mp_sleep_ms(10);
                if (atomic_load(&mp_cmd) == seen && (pos_last >= 0 || mp_songs[song].resume > 0)) { mp_pos_write(song, 0); pos_last = -1; }
                pthread_mutex_lock(&mp_lock);
                if (atomic_load(&mp_cmd) == seen && mp_qn) mp_start_locked(mp_repeat == 2 ? mp_qi : mp_qi + 1);
                pthread_mutex_unlock(&mp_lock);
                continue;
            }
            mp_sleep_ms(15); continue;
        }
        left -= (long)got; stall = 0;
        int fr = (int)(got / (size_t)(ch * 2));
        for (int i = 0; i < fr; i++) {
            s16 a = (s16)(raw[i * ch * 2] | raw[i * ch * 2 + 1] << 8), b = ch == 2 ? (s16)(raw[i * 4 + 2] | raw[i * 4 + 3] << 8) : a;
            unsigned at = (w + (unsigned)i) % MP_RING; mp_ring[2 * at] = a; mp_ring[2 * at + 1] = b;
        }
        if (atomic_load(&mp_cmd) == seen) atomic_store(&mp_w, w + (unsigned)fr);
    }
    return NULL;
}



void musicplay_measure(const s16 *full, const s16 *left, int n, int rate) {
    if (!atomic_load(&mp_mine) || n <= 0 || rate <= 0) return;
    double e = 0; for (int i = 0; i < 2 * n; i++) { double d = (double)full[i] - left[i]; e += d * d; }
    double rms = sqrt(e / (2.0 * n)) / 32768.0, dt = (double)n / rate;
    double k = 1 - exp(-dt / (rms < mp_lvl_fast ? 1.5 : 3.0));
    mp_lvl_fast += (rms - mp_lvl_fast) * k;
    if (rms > 1e-4) { double kr = 1 - exp(-dt / 30.0); mp_lvl_ref = mp_lvl_ref <= 0 ? rms : mp_lvl_ref + (rms - mp_lvl_ref) * kr; mp_silent_s = 0; }
    else mp_silent_s += dt;
    double f = mp_lvl_ref > 0 && mp_silent_s < 20 ? mp_lvl_fast / mp_lvl_ref : 1.0;
    if (f > 1.6) f = 1.6;
    double s = atomic_load(&mp_strength) / 100.0;
    double g = f < 1 ? 1 + s * (f - 1) : 1 + s * 0.35 * (f - 1);
    g = g < 0.05 ? 0.05 : g > 1.0 ? 1.0 : g;
    atomic_store(&mp_gain_q12, (int)lrint(g * 4096));
}


void musicplay_pull(s16 *out, int frames, int rate, int master) {
    if (!mp_nsongs || rate <= 0) return;
    unsigned fg = atomic_load(&mp_flush_gen);
    static double pos;
    if (fg != mp_flush_seen) { mp_flush_seen = fg; atomic_store(&mp_r, atomic_load(&mp_flush_to)); pos = 0; }
    if (atomic_load(&mp_paused) || atomic_load(&mp_song) < 0) return;
    unsigned r = atomic_load(&mp_r), w = atomic_load(&mp_w);
    if (w - r < 2) { if (w != r && atomic_load(&mp_waiting) == 0) atomic_store(&mp_r, w); return; }
    double level = musicplay_level_pct() / 100.0 * (master < 0 ? 1 : master / 100.0) * (atomic_load(&mp_mine) ? atomic_load(&mp_gain_q12) / 4096.0 : 1.0);
    double step = (double)atomic_load(&mp_rate) / rate;
    int i = 0;
    for (; i < frames && w - r >= 2; i++) {
        unsigned a = r % MP_RING, b = (r + 1) % MP_RING;
        for (int c = 0; c < 2; c++) {
            double s = (mp_ring[2 * a + c] + (mp_ring[2 * b + c] - mp_ring[2 * a + c]) * pos) * level;
            s32 v = out[2 * i + c] + (s32)lrint(s);
            out[2 * i + c] = (s16)(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
        }
        pos += step;
        while (pos >= 1.0 && w - r >= 2) { pos -= 1.0; r++; atomic_fetch_add(&mp_used, 1); }
    }
    g_musicplay_frames += (unsigned long long)i;
    if (atomic_load(&mp_flush_gen) == fg) atomic_store(&mp_r, r);
}
