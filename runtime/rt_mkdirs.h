





#ifndef RT_MKDIRS_H
#define RT_MKDIRS_H
#include <string.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <direct.h>
#define RT_MKDIR1(p) _mkdir(p)
#else
#define RT_MKDIR1(p) mkdir(p, 0755)
#endif
static inline int rt_mkdirs(const char *path) {
    char p[1024];
    size_t n = path ? strlen(path) : 0;
    if (!n || n >= sizeof p) return -1;
    memcpy(p, path, n + 1);
    while (n > 1 && (p[n - 1] == '/' || p[n - 1] == '\\')) p[--n] = 0;
    for (size_t i = 1; i < n; i++) {
        if (p[i] != '/' && p[i] != '\\') continue;
        if (p[i - 1] == ':' || p[i - 1] == '/' || p[i - 1] == '\\') continue;
        char c = p[i]; p[i] = 0; RT_MKDIR1(p); p[i] = c;
    }
    RT_MKDIR1(p);
    struct stat st;
    return stat(p, &st) == 0 && (st.st_mode & S_IFDIR) ? 0 : -1;
}
#endif
