




#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <io.h>
#include <windows.h>
#define ge_sync(f) _commit(_fileno(f))
#else
#include <unistd.h>
#define ge_sync(f) fsync(fileno(f))
#endif

#define GE_MAX 64





static size_t ge_read(const char *path, char *buf, size_t cap) {
    FILE *f = fopen(path, "rb"); if (!f) return 0;
    size_t len = fread(buf, 1, cap - 1, f); fclose(f); buf[len] = 0;
    size_t i = 0; while (i < len && (buf[i] == ' ' || buf[i] == '\t' || buf[i] == '\r' || buf[i] == '\n')) i++;
    if (i == len || buf[i] != '{' || !memchr(buf, '}', len)) return 0;
    return len;
}
static int ge_write_synced(const char *path, const char *data, size_t len) {
    FILE *f = fopen(path, "wb"); if (!f) return -1;
    int bad = fwrite(data, 1, len, f) != len; bad |= fflush(f) != 0; bad |= ge_sync(f) != 0;
    return (fclose(f) != 0 || bad) ? -1 : 0;
}
static int ge_swap(const char *tmp, const char *path) {
#ifdef _WIN32
    return MoveFileExA(tmp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) ? 0 : -1;
#else
    return rename(tmp, path);
#endif
}
static int ge_path(char *out, size_t n) {
    const char *d = getenv("SAVESTATE_DIR");
    if (!d || !*d) return -1;
    snprintf(out, n, "%s", d);
    size_t L = strlen(out);
    while (L && (out[L - 1] == '/' || out[L - 1] == '\\')) out[--L] = 0;
    char *s1 = strrchr(out, '/'), *s2 = strrchr(out, '\\'), *s = s1 > s2 ? s1 : s2;
    if (!s) return -1;
    snprintf(s + 1, n - (size_t)(s + 1 - out), "env.json");
    return 0;
}
static const char *ge_str(const char *p, char *out, size_t n) {
    size_t k = 0;
    while (*p && *p != '"') { if (*p == '\\' && p[1]) p++; if (k + 1 < n) out[k++] = *p; p++; }
    out[k] = 0;
    return *p == '"' ? p + 1 : NULL;
}
int game_env_set(const char *key, const char *val) {
    char path[1200], keys[GE_MAX][64], vals[GE_MAX][128]; int n = 0;
    if (ge_path(path, sizeof path)) return -1;
    static char buf[65536]; char bak[1210], tmp[1220]; snprintf(bak, sizeof bak, "%s.bak", path);
    size_t len = ge_read(path, buf, sizeof buf); int good = len > 0;
    FILE *f = NULL;
    if (!good) {
        FILE *t = fopen(path, "rb"); int exists = t != NULL; if (t) fclose(t);
        len = exists ? ge_read(bak, buf, sizeof buf) : 0;
        if (exists) fprintf(stderr, "[safefile] env.json is damaged: %s\n", len ? "its settings are taken from env.json.bak" : "no backup - only this setting is kept");
    }
    if (len) {
        const char *p = buf;
        while ((p = strchr(p, '"'))) {
            if (n == GE_MAX) return -1;
            p = ge_str(p + 1, keys[n], sizeof keys[n]); if (!p) return -1;
            p = strchr(p, ':'); if (!p) return -1;
            while (*++p == ' ' || *p == '\t' || *p == '\n' || *p == '\r') {}
            if (*p != '"') return -1;
            p = ge_str(p + 1, vals[n], sizeof vals[n]); if (!p) return -1;
            n++;
        }
    }
    int i; for (i = 0; i < n && strcmp(keys[i], key); i++) {}
    if (i == n) { if (n == GE_MAX) return -1; snprintf(keys[n], sizeof keys[n], "%s", key); n++; }
    snprintf(vals[i], sizeof vals[i], "%s", val);
    if (good) {
        static char old[65536]; size_t ol = ge_read(path, old, sizeof old);
        snprintf(tmp, sizeof tmp, "%s.tmp", bak);
        if (ol && !ge_write_synced(tmp, old, ol)) ge_swap(tmp, bak);
    }
    snprintf(tmp, sizeof tmp, "%s.tmp", path);
    f = fopen(tmp, "wb"); if (!f) return -1;
    fputs("{", f);
    for (int j = 0; j < n; j++) {
        fprintf(f, "%s\n \"", j ? "," : "");
        for (const char *c = keys[j]; *c; c++) { if (*c == '"' || *c == '\\') fputc('\\', f); fputc(*c, f); }
        fputs("\": \"", f);
        for (const char *c = vals[j]; *c; c++) { if (*c == '"' || *c == '\\') fputc('\\', f); fputc(*c, f); }
        fputs("\"", f);
    }
    fputs("\n}\n", f);
    int bad = fflush(f) != 0; bad |= ge_sync(f) != 0;
    if (fclose(f) || bad) return -1;
    return ge_swap(tmp, path) ? -1 : 0;
}
