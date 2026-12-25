







#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <dirent.h>
#endif

#define GUIDE_MAX 64
#define GUIDE_LINES 40000
#define GUIDE_COLS 120

static struct { char dir[512], title[96]; } G[GUIDE_MAX];
static int G_n = -1;
static char **L; static int L_n, L_open = -1;

static void guide_title_of(const char *meta, char *out, size_t n) {
    snprintf(out, n, "Saved guide");
    FILE *f = fopen(meta, "rb"); if (!f) return;
    char buf[4096]; size_t r = fread(buf, 1, sizeof buf - 1, f); fclose(f); buf[r] = 0;
    char *p = strstr(buf, "\"title\""); if (!p) return;
    p = strchr(p + 7, '"'); if (!p) return; p++;
    size_t k = 0;
    while (*p && *p != '"' && k + 1 < n) {
        if (*p == '\\' && p[1]) p++;
        out[k++] = *p++;
    }
    out[k] = 0;
}

static void guide_add(const char *base, const char *name) {
    if (G_n >= GUIDE_MAX || name[0] == '.') return;
    char meta[600], page[600];
    snprintf(meta, sizeof meta, "%s/%s/meta.json", base, name);
    snprintf(page, sizeof page, "%s/%s/page.txt", base, name);
    FILE *f = fopen(page, "rb"); if (!f) return; fclose(f);
    snprintf(G[G_n].dir, sizeof G[G_n].dir, "%s/%s", base, name);
    guide_title_of(meta, G[G_n].title, sizeof G[G_n].title);
    G_n++;
}


int guide_count(void) {
    if (G_n >= 0) return G_n;
    G_n = 0;
    const char *base = getenv("GUIDES_DIR"); if (!base || !*base) return 0;
#ifdef _WIN32
    char pat[600]; snprintf(pat, sizeof pat, "%s\\*", base);
    WIN32_FIND_DATAA fd; HANDLE h = FindFirstFileA(pat, &fd);
    if (h == INVALID_HANDLE_VALUE) return 0;
    do { if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) guide_add(base, fd.cFileName); } while (FindNextFileA(h, &fd));
    FindClose(h);
#else
    DIR *d = opendir(base); if (!d) return 0;
    struct dirent *e;
    while ((e = readdir(d))) guide_add(base, e->d_name);
    closedir(d);
#endif
    if (G_n) fprintf(stderr, "[guide] %d saved guide page(s) for the in-game menu\n", G_n);
    return G_n;
}
void guide_reload(void) { G_n = -1; }
const char *guide_title(int k) { return k >= 0 && k < guide_count() ? G[k].title : ""; }

static void guide_free(void) { for (int i = 0; i < L_n; i++) free(L[i]); free(L); L = 0; L_n = 0; L_open = -1; }


int guide_open(int k) {
    if (k == L_open) return L_n;
    guide_free();
    if (k < 0 || k >= guide_count()) return 0;
    char p[600]; snprintf(p, sizeof p, "%s/page.txt", G[k].dir);
    FILE *f = fopen(p, "rb"); if (!f) return 0;
    L = calloc(GUIDE_LINES, sizeof *L);
    char line[GUIDE_COLS * 4 + 8];
    while (L && L_n < GUIDE_LINES && fgets(line, sizeof line, f)) {
        size_t n = strlen(line); while (n && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = 0;
        L[L_n] = malloc(n + 1); if (!L[L_n]) break;
        memcpy(L[L_n], line, n + 1); L_n++;
    }
    fclose(f);
    L_open = k;
    return L_n;
}
const char *guide_line(int i) { return i >= 0 && i < L_n ? L[i] : ""; }


int guide_pos(int k) {
    if (k < 0 || k >= guide_count()) return 0;
    char p[600]; snprintf(p, sizeof p, "%s/reading.txt", G[k].dir);
    FILE *f = fopen(p, "rb"); int v = 0; if (f) { if (fscanf(f, "%d", &v) != 1) v = 0; fclose(f); }
    return v < 0 ? 0 : v;
}
void guide_set_pos(int k, int line) {
    if (k < 0 || k >= guide_count()) return;
    char p[600]; snprintf(p, sizeof p, "%s/reading.txt", G[k].dir);
    FILE *f = fopen(p, "wb"); if (f) { fprintf(f, "%d\n", line); fclose(f); }
}
