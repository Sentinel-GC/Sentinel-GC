


























#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/stat.h>
#include "pins.h"

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <commctrl.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <shellapi.h>
#include <objbase.h>
#define SEP "\\"
#define SEPC '\\'
#else
#include <dirent.h>
#include <errno.h>
#include <sys/wait.h>
#include <unistd.h>
#define SEP "/"
#define SEPC '/'
#endif

#define PAY_MAGIC "SNTLPAY1"
#define APP_NAME "Project Sentinel"
#define SHOW_NAME "Sentinel GC"
#define REG_KEY "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\ProjectSentinel"
#define REG_UNINST "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\"
#define REG_APP "Software\\ProjectSentinel"


typedef struct { uint32_t h[8]; uint64_t n; uint8_t b[64]; size_t bl; } Sha;
static const uint32_t SK[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,
    0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,
    0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,
    0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
#define ROR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))
static void sha_block(Sha *s, const uint8_t *p) {
    uint32_t w[64], a, b, c, d, e, f, g, h;
    for (int i = 0; i < 16; i++) w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 | (uint32_t)p[4 * i + 2] << 8 | p[4 * i + 3];
    for (int i = 16; i < 64; i++) {
        uint32_t s0 = ROR(w[i - 15], 7) ^ ROR(w[i - 15], 18) ^ (w[i - 15] >> 3), s1 = ROR(w[i - 2], 17) ^ ROR(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    a = s->h[0]; b = s->h[1]; c = s->h[2]; d = s->h[3]; e = s->h[4]; f = s->h[5]; g = s->h[6]; h = s->h[7];
    for (int i = 0; i < 64; i++) {
        uint32_t t1 = h + (ROR(e, 6) ^ ROR(e, 11) ^ ROR(e, 25)) + ((e & f) ^ (~e & g)) + SK[i] + w[i];
        uint32_t t2 = (ROR(a, 2) ^ ROR(a, 13) ^ ROR(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
        h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    s->h[0] += a; s->h[1] += b; s->h[2] += c; s->h[3] += d; s->h[4] += e; s->h[5] += f; s->h[6] += g; s->h[7] += h;
}
static void sha_init(Sha *s) {
    static const uint32_t H0[8] = {0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    memcpy(s->h, H0, sizeof H0); s->n = 0; s->bl = 0;
}
static void sha_add(Sha *s, const void *v, size_t n) {
    const uint8_t *p = v; s->n += n;
    while (n) { size_t k = 64 - s->bl; if (k > n) k = n; memcpy(s->b + s->bl, p, k); s->bl += k; p += k; n -= k;
                if (s->bl == 64) { sha_block(s, s->b); s->bl = 0; } }
}
static void sha_hex(Sha *s, char out[65]) {
    uint64_t bits = s->n * 8; uint8_t pad = 0x80, z = 0, L[8];
    sha_add(s, &pad, 1); while (s->bl != 56) sha_add(s, &z, 1);
    for (int i = 0; i < 8; i++) L[i] = (uint8_t)(bits >> (56 - 8 * i));
    sha_add(s, L, 8);
    for (int i = 0; i < 8; i++) sprintf(out + 8 * i, "%08x", s->h[i]);
}
static int sha_file(const char *path, char out[65]);


static char g_dir[1024];
static void ui_line(const char *s);
static void ui_progress(int pct);
static void say(const char *fmt, ...) {
    char m[2048]; va_list ap; va_start(ap, fmt); vsnprintf(m, sizeof m, fmt, ap); va_end(ap);
    ui_line(m);
    if (g_dir[0]) {
        char p[1200]; snprintf(p, sizeof p, "%s" SEP "setup_log.txt", g_dir);
        FILE *f = fopen(p, "a");
        if (f) { time_t t = time(NULL); char ts[32]; strftime(ts, sizeof ts, "%Y-%m-%d %H:%M:%S", localtime(&t));
                 fprintf(f, "%s [installer] %s\n", ts, m); fclose(f); }
    }
}


#ifdef _WIN32
static wchar_t *W(const char *s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0); wchar_t *w = malloc(sizeof(wchar_t) * (n ? n : 1));
    if (n) MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n); else w[0] = 0; return w;
}
static void U8(const wchar_t *w, char *out, int cap) { if (!WideCharToMultiByte(CP_UTF8, 0, w, -1, out, cap, NULL, NULL)) out[0] = 0; }
static FILE *xfopen(const char *p, const char *m) { wchar_t *a = W(p), *b = W(m); FILE *f = _wfopen(a, b); free(a); free(b); return f; }
static int is_dir(const char *p) { wchar_t *w = W(p); DWORD a = GetFileAttributesW(w); free(w); return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY); }
static int is_file(const char *p) { wchar_t *w = W(p); DWORD a = GetFileAttributesW(w); free(w); return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY); }
static int mk1(const char *p) { wchar_t *w = W(p); int ok = CreateDirectoryW(w, NULL) || GetLastError() == ERROR_ALREADY_EXISTS; free(w); return ok; }
static int rm_file(const char *p) { wchar_t *w = W(p); SetFileAttributesW(w, FILE_ATTRIBUTE_NORMAL); int ok = DeleteFileW(w); free(w); return ok; }
static int rm_dir1(const char *p) { wchar_t *w = W(p); int ok = RemoveDirectoryW(w); free(w); return ok; }
static long long file_size(const char *p) { wchar_t *w = W(p); WIN32_FILE_ATTRIBUTE_DATA d; int ok = GetFileAttributesExW(w, GetFileExInfoStandard, &d); free(w);
    return ok ? ((long long)d.nFileSizeHigh << 32) | d.nFileSizeLow : -1; }
static long long file_mtime(const char *p) { wchar_t *w = W(p); WIN32_FILE_ATTRIBUTE_DATA d; int ok = GetFileAttributesExW(w, GetFileExInfoStandard, &d); free(w);
    if (!ok) return -1; ULARGE_INTEGER u; u.LowPart = d.ftLastWriteTime.dwLowDateTime; u.HighPart = d.ftLastWriteTime.dwHighDateTime;
    return (long long)(u.QuadPart / 10000000ULL) - 11644473600LL; }
typedef void (*Each)(const char *name, int dir, void *ctx);
static void list_dir(const char *p, Each cb, void *ctx) {
    char q[1200]; snprintf(q, sizeof q, "%s\\*", p); wchar_t *w = W(q); WIN32_FIND_DATAW fd; HANDLE h = FindFirstFileW(w, &fd); free(w);
    if (h == INVALID_HANDLE_VALUE) return;
    do { char n[600]; U8(fd.cFileName, n, sizeof n); if (strcmp(n, ".") && strcmp(n, ".."))
             cb(n, (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) && !(fd.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT), ctx); }
    while (FindNextFileW(h, &fd));
    FindClose(h);
}
static int self_path(char *out, int cap) { wchar_t w[1024]; DWORD n = GetModuleFileNameW(NULL, w, 1024); if (!n || n >= 1024) return 0; U8(w, out, cap); return 1; }
static int g_cancel;

typedef void (*OnLine)(const char *line, void *ctx);
static int run_cmd(const char *cmdline, const char *cwd, OnLine on_line, void *ctx, const char *watch, long long watch_size, int p0, int p1) {
    SECURITY_ATTRIBUTES sa = {sizeof sa, NULL, TRUE}; HANDLE rd, wr;
    if (!CreatePipe(&rd, &wr, &sa, 0)) return -1;
    SetHandleInformation(rd, HANDLE_FLAG_INHERIT, 0);
    STARTUPINFOW si; PROCESS_INFORMATION pi; memset(&si, 0, sizeof si); si.cb = sizeof si;
    si.dwFlags = STARTF_USESTDHANDLES; si.hStdOutput = wr; si.hStdError = wr; si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    wchar_t *cl = W(cmdline), *cw = cwd ? W(cwd) : NULL;
    BOOL ok = CreateProcessW(NULL, cl, NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, cw, &si, &pi);
    free(cl); free(cw); CloseHandle(wr);
    if (!ok) { CloseHandle(rd); return -1; }
    char buf[4096], line[4096]; int ll = 0;
    for (;;) {
        DWORD avail = 0;
        if (!PeekNamedPipe(rd, NULL, 0, NULL, &avail, NULL)) break;
        if (!avail) {
            if (watch && watch_size > 0) { long long s = file_size(watch); if (s > 0) ui_progress(p0 + (int)((p1 - p0) * (s > watch_size ? 1.0 : (double)s / watch_size))); }
            if (g_cancel) TerminateProcess(pi.hProcess, 1);
            if (WaitForSingleObject(pi.hProcess, 150) == WAIT_OBJECT_0) { if (!PeekNamedPipe(rd, NULL, 0, NULL, &avail, NULL) || !avail) break; }
            continue;
        }
        DWORD got = 0; if (!ReadFile(rd, buf, sizeof buf, &got, NULL) || !got) break;
        for (DWORD i = 0; i < got; i++) {
            if (buf[i] == '\r') continue;
            if (buf[i] == '\n' || ll == (int)sizeof line - 1) { line[ll] = 0; if (ll && on_line) on_line(line, ctx); ll = 0; }
            if (buf[i] != '\n') line[ll++] = buf[i];
        }
    }
    if (ll && on_line) { line[ll] = 0; on_line(line, ctx); }
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 1; GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess); CloseHandle(pi.hThread); CloseHandle(rd);
    return (int)code;
}
static void q(char *out, int cap, const char *s) { snprintf(out, cap, "\"%s\"", s); }
static const char *tar_exe(void) { static char t[600]; if (!t[0]) { wchar_t w[300]; GetSystemDirectoryW(w, 300); char d[600]; U8(w, d, sizeof d); snprintf(t, sizeof t, "%s\\tar.exe", d); } return t; }
static const char *curl_exe(void) { static char t[600]; if (!t[0]) { wchar_t w[300]; GetSystemDirectoryW(w, 300); char d[600]; U8(w, d, sizeof d); snprintf(t, sizeof t, "%s\\curl.exe", d); } return t; }
static const char *env(const char *k) { static char v[4][1024]; static int i; wchar_t *wk = W(k), wv[1024]; DWORD n = GetEnvironmentVariableW(wk, wv, 1024); free(wk);
    if (!n || n >= 1024) return NULL; i = (i + 1) % 4; U8(wv, v[i], sizeof v[i]); return v[i]; }
#else
static FILE *xfopen(const char *p, const char *m) { return fopen(p, m); }
static int is_dir(const char *p) { struct stat st; return !lstat(p, &st) && S_ISDIR(st.st_mode); }
static int is_file(const char *p) { struct stat st; return !stat(p, &st) && S_ISREG(st.st_mode); }
static int mk1(const char *p) { return !mkdir(p, 0755) || errno == EEXIST; }
static int rm_file(const char *p) { return !unlink(p); }
static int rm_dir1(const char *p) { return !rmdir(p); }
static long long file_size(const char *p) { struct stat st; return stat(p, &st) ? -1 : (long long)st.st_size; }
static long long file_mtime(const char *p) { struct stat st; return stat(p, &st) ? -1 : (long long)st.st_mtime; }
typedef void (*Each)(const char *name, int dir, void *ctx);
static void list_dir(const char *p, Each cb, void *ctx) {
    DIR *d = opendir(p); if (!d) return; struct dirent *e; char c[1200];
    while ((e = readdir(d))) { if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        snprintf(c, sizeof c, "%s/%s", p, e->d_name); cb(e->d_name, is_dir(c), ctx); }
    closedir(d);
}
static int g_cancel_unused_posix;
static int self_path(char *out, int cap) { ssize_t n = readlink("/proc/self/exe", out, cap - 1); if (n <= 0) return 0; out[n] = 0; return 1; }
static int g_cancel;
typedef void (*OnLine)(const char *line, void *ctx);
static int run_cmd(const char *cmdline, const char *cwd, OnLine on_line, void *ctx, const char *watch, long long watch_size, int p0, int p1) {
    (void)watch; (void)watch_size; (void)p0; (void)p1; (void)g_cancel; (void)g_cancel_unused_posix;
    char full[4096]; snprintf(full, sizeof full, "cd '%s' && %s 2>&1", cwd ? cwd : ".", cmdline);
    FILE *p = popen(full, "r"); if (!p) return -1;
    char line[4096];
    while (fgets(line, sizeof line, p)) { size_t n = strlen(line); while (n && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = 0; if (n && on_line) on_line(line, ctx); }
    int st = pclose(p); return WIFEXITED(st) ? WEXITSTATUS(st) : 1;
}
static void q(char *out, int cap, const char *s) { snprintf(out, cap, "'%s'", s); }
static const char *tar_exe(void) { return "tar"; }
static const char *curl_exe(void) { return "curl"; }
static const char *env(const char *k) { return getenv(k); }
#endif

static int sha_file(const char *path, char out[65]) {
    FILE *f = xfopen(path, "rb"); if (!f) return 0;
    Sha s; sha_init(&s); static uint8_t b[1 << 16]; size_t n;
    while ((n = fread(b, 1, sizeof b, f))) sha_add(&s, b, n);
    fclose(f); sha_hex(&s, out); return 1;
}
static int mkdirs(const char *p) {
    char t[1024]; snprintf(t, sizeof t, "%s", p); size_t n = strlen(t);
    for (size_t i = 1; i < n; i++) if (t[i] == '/' || t[i] == '\\') { if (i == 2 && t[1] == ':') continue; char c = t[i]; t[i] = 0; mk1(t); t[i] = c; }
    return mk1(t) && is_dir(t);
}
static void join(char *out, int cap, const char *a, const char *b) { snprintf(out, cap, "%s" SEP "%s", a, b); }
static int copy_file(const char *from, const char *to, long long limit) {
    FILE *a = xfopen(from, "rb"); if (!a) return 0; FILE *b = xfopen(to, "wb"); if (!b) { fclose(a); return 0; }
    static char buf[1 << 16]; long long left = limit; size_t n; int ok = 1;
    while ((n = fread(buf, 1, (limit >= 0 && left < (long long)sizeof buf) ? (size_t)left : sizeof buf, a)) > 0) {
        if (fwrite(buf, 1, n, b) != n) { ok = 0; break; } if (limit >= 0) { left -= (long long)n; if (!left) break; } }
    fclose(a); if (fclose(b)) ok = 0; return ok;
}

typedef struct { const char *base; int fails; } RmCtx;
static void rm_tree(const char *p, int *fails);
static void rm_each(const char *name, int dir, void *v) {
    RmCtx *c = v; char x[1200]; join(x, sizeof x, c->base, name);
    if (dir) rm_tree(x, &c->fails); else if (!rm_file(x) && !rm_dir1(x)) c->fails++;
}
static void rm_tree(const char *p, int *fails) {
    if (!is_dir(p)) { if (is_file(p) && !rm_file(p)) (*fails)++; return; }
    RmCtx c = {p, 0}; list_dir(p, rm_each, &c); *fails += c.fails;
    if (!rm_dir1(p)) (*fails)++;
}


typedef struct { char desktop[1024], startmenu[1024], profile[1024], temp[1024]; } Places;
static int places(Places *pl) {
    memset(pl, 0, sizeof *pl);
    const char *fake = env("SENTINEL_SETUP_HOME");
    if (fake) { snprintf(pl->profile, sizeof pl->profile, "%s", fake); join(pl->desktop, sizeof pl->desktop, fake, "Desktop");
                join(pl->startmenu, sizeof pl->startmenu, fake, "StartMenu"); join(pl->temp, sizeof pl->temp, fake, "Temp");
                mkdirs(pl->desktop); mkdirs(pl->startmenu); mkdirs(pl->temp); return 1; }
#ifdef _WIN32
    wchar_t w[MAX_PATH];
    if (SHGetFolderPathW(NULL, CSIDL_DESKTOPDIRECTORY, NULL, 0, w) == S_OK) U8(w, pl->desktop, sizeof pl->desktop);
    if (SHGetFolderPathW(NULL, CSIDL_PROGRAMS, NULL, 0, w) == S_OK) U8(w, pl->startmenu, sizeof pl->startmenu);
    if (SHGetFolderPathW(NULL, CSIDL_PROFILE, NULL, 0, w) == S_OK) U8(w, pl->profile, sizeof pl->profile);
    DWORD n = GetTempPathW(MAX_PATH, w); if (n) { if (w[n - 1] == L'\\') w[n - 1] = 0; U8(w, pl->temp, sizeof pl->temp); }
    return pl->profile[0] != 0;
#else
    const char *h = getenv("HOME"); if (!h) return 0;
    snprintf(pl->profile, sizeof pl->profile, "%s", h); join(pl->desktop, sizeof pl->desktop, h, "Desktop");
    join(pl->startmenu, sizeof pl->startmenu, h, "StartMenu"); snprintf(pl->temp, sizeof pl->temp, "/tmp"); return 1;
#endif
}



typedef struct { int side; char key[64], name[400], old[400]; } Ident;
static void ident_of(const char *dir, int side, Ident *id) {
    memset(id, 0, sizeof *id); id->side = side;
    if (!side) { snprintf(id->key, sizeof id->key, "ProjectSentinel"); snprintf(id->name, sizeof id->name, "%s", SHOW_NAME); snprintf(id->old, sizeof id->old, "%s", APP_NAME); return; }
    uint32_t h = 2166136261u;
    size_t n = strlen(dir); while (n > 1 && (dir[n - 1] == '\\' || dir[n - 1] == '/')) n--;
    for (size_t i = 0; i < n; i++) { unsigned char c = (unsigned char)dir[i]; if (c >= 'A' && c <= 'Z') c += 32; if (c == '\\') c = '/'; h = (h ^ c) * 16777619u; }
    snprintf(id->key, sizeof id->key, "ProjectSentinel_%08x", h);
    const char *b = dir + n; while (b > dir && b[-1] != '\\' && b[-1] != '/') b--;
    char base[300]; snprintf(base, sizeof base, "%.*s", (int)(dir + n - b), b);
    for (char *c = base; *c; c++) if (strchr("<>:\"/\\|?*", *c)) *c = '_';
    snprintf(id->name, sizeof id->name, "%s (%s)", SHOW_NAME, base); snprintf(id->old, sizeof id->old, "%s (%s)", APP_NAME, base);
}
static int read_side(const char *dir) {
    char p[1200], l[600] = ""; snprintf(p, sizeof p, "%s" SEP "sentinel_install.json", dir);
    FILE *f = xfopen(p, "r"); if (!f) { snprintf(p, sizeof p, "%s" SEP "sentinel_uninstalled.json", dir); f = xfopen(p, "r"); } if (!f) return 0;
    size_t n = fread(l, 1, sizeof l - 1, f); l[n] = 0; fclose(f);
    return strstr(l, "\"side\": 1") != NULL;
}


static int make_shortcut(const char *lnk, const char *target, const char *workdir, const char *icon) {
#ifdef _WIN32
    if (env("SENTINEL_SETUP_HOME")) goto fake;
    IShellLinkW *sl = NULL; IPersistFile *pf = NULL; int ok = 0;
    if (FAILED(CoCreateInstance(&CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER, &IID_IShellLinkW, (void **)&sl))) return 0;
    wchar_t *t = W(target), *wd = W(workdir), *ic = W(icon), *l = W(lnk);
    IShellLinkW_SetPath(sl, t); IShellLinkW_SetWorkingDirectory(sl, wd); IShellLinkW_SetIconLocation(sl, ic, 0);
    IShellLinkW_SetDescription(sl, L"Sentinel GC - GameCube discs in, PC games out");
    if (SUCCEEDED(IShellLinkW_QueryInterface(sl, &IID_IPersistFile, (void **)&pf))) { ok = SUCCEEDED(IPersistFile_Save(pf, l, TRUE)); IPersistFile_Release(pf); }
    IShellLinkW_Release(sl); free(t); free(wd); free(ic); free(l);
    return ok;
fake:;
#endif
    FILE *f = xfopen(lnk, "w"); if (!f) return 0;
    fprintf(f, "target=%s\nworkdir=%s\nicon=%s\n", target, workdir, icon); return !fclose(f);
}
static void fake_reg_path_k(char *out, int cap, const Ident *id) {
    char f[120]; if (id && id->side) snprintf(f, sizeof f, "registry_%s.txt", id->key); else snprintf(f, sizeof f, "registry.txt");
    join(out, cap, env("SENTINEL_SETUP_HOME"), f); }
static void fake_reg_path(char *out, int cap) { fake_reg_path_k(out, cap, NULL); }
static int reg_write(const char *dir, long long kb, const Ident *id) {
    char exe[1200], icon[1200], unin[1400];
    join(exe, sizeof exe, dir, "Sentinel.exe"); join(icon, sizeof icon, dir, "Sentinel.ico");
    snprintf(unin, sizeof unin, "\"%s" SEP "Uninstall Project Sentinel.exe\" /uninstall \"%s\"", dir, dir);
#ifdef _WIN32
    if (!env("SENTINEL_SETUP_HOME")) {
        char kp[200]; snprintf(kp, sizeof kp, "%s%s", REG_UNINST, id->key); wchar_t *wkp = W(kp);
        HKEY k; int bad = RegCreateKeyExW(HKEY_CURRENT_USER, wkp, 0, NULL, 0, KEY_WRITE, NULL, &k, NULL); free(wkp); if (bad) return 0;
#define RS(name, val) do { wchar_t *wv = W(val); RegSetValueExW(k, L##name, 0, REG_SZ, (const BYTE *)wv, (DWORD)((wcslen(wv) + 1) * 2)); free(wv); } while (0)
        RS("DisplayName", id->name); RS("DisplayVersion", SETUP_VERSION); RS("Publisher", SHOW_NAME); RS("DisplayIcon", icon);
        RS("InstallLocation", dir); RS("UninstallString", unin);
        DWORD one = 1, sz = (DWORD)kb; RegSetValueExW(k, L"NoModify", 0, REG_DWORD, (const BYTE *)&one, 4);
        RegSetValueExW(k, L"NoRepair", 0, REG_DWORD, (const BYTE *)&one, 4); RegSetValueExW(k, L"EstimatedSize", 0, REG_DWORD, (const BYTE *)&sz, 4);
        RegCloseKey(k);
        if (!id->side && !RegCreateKeyExW(HKEY_CURRENT_USER, L"" REG_APP, 0, NULL, 0, KEY_WRITE, NULL, &k, NULL)) { RS("InstallDir", dir); RegCloseKey(k); }
#undef RS
        return 1;
    }
#endif
    char p[1200]; fake_reg_path_k(p, sizeof p, id); FILE *f = xfopen(p, "w"); if (!f) return 0;
    fprintf(f, "DisplayName=%s\nDisplayVersion=%s\nInstallLocation=%s\nUninstallString=%s\nEstimatedSize=%lld\n", id->name, SETUP_VERSION, dir, unin, kb);
    return !fclose(f);
}
static void reg_remove(const Ident *id) {
#ifdef _WIN32
    if (!env("SENTINEL_SETUP_HOME")) {
        char kp[200]; snprintf(kp, sizeof kp, "%s%s", REG_UNINST, id->key); wchar_t *wkp = W(kp); RegDeleteKeyW(HKEY_CURRENT_USER, wkp); free(wkp);
        if (!id->side) RegDeleteKeyW(HKEY_CURRENT_USER, L"" REG_APP);
        return; }
#endif
    char p[1200]; fake_reg_path_k(p, sizeof p, id); rm_file(p);
}
static int reg_install_dir(char *out, int cap) {
    out[0] = 0;
#ifdef _WIN32
    if (!env("SENTINEL_SETUP_HOME")) {
        HKEY k; wchar_t w[1024]; DWORD n = sizeof w, ty;
        if (RegOpenKeyExW(HKEY_CURRENT_USER, L"" REG_APP, 0, KEY_READ, &k)) return 0;
        if (!RegQueryValueExW(k, L"InstallDir", NULL, &ty, (BYTE *)w, &n) && ty == REG_SZ) U8(w, out, cap);
        RegCloseKey(k); return out[0] != 0;
    }
#endif
    char p[1200]; fake_reg_path(p, sizeof p); FILE *f = xfopen(p, "r"); if (!f) return 0;
    char l[1200]; while (fgets(l, sizeof l, f)) if (!strncmp(l, "InstallLocation=", 16)) { l[strcspn(l, "\r\n")] = 0; snprintf(out, cap, "%s", l + 16); }
    fclose(f); return out[0] != 0;
}


static int is_sentinel(const char *dir) {
    char p[1200]; join(p, sizeof p, dir, "sentinel_install.json"); if (is_file(p)) return 1;
    snprintf(p, sizeof p, "%s" SEP "engine" SEP "tools" SEP "sentinel_app.py", dir); return is_file(p);
}
typedef struct { int n; } CountCtx;
static void count_each(const char *name, int dir, void *v) { (void)name; (void)dir; ((CountCtx *)v)->n++; }
static int dir_entries(const char *dir) { CountCtx c = {0}; list_dir(dir, count_each, &c); return c.n; }



static void pick_target(const char *chosen, char *out, int cap) {
    char c[1024]; snprintf(c, sizeof c, "%s", chosen); size_t n = strlen(c);
    while (n > 3 && (c[n - 1] == '\\' || c[n - 1] == '/')) c[--n] = 0;
    const char *base = strrchr(c, SEPC); base = base ? base + 1 : c;
    Places pl; places(&pl);
    char parent[1024]; snprintf(parent, sizeof parent, "%s", c); char *ps = strrchr(parent, SEPC); if (ps) *ps = 0;
    int special = !strcmp(c, pl.profile) || !strcmp(parent, pl.profile);
    char un[1200]; snprintf(un, sizeof un, "%s" SEP "sentinel_uninstalled.json", c);
    if (is_sentinel(c) || is_file(un) || !strcmp(base, APP_NAME) || (!special && is_dir(c) && dir_entries(c) == 0 && n > 3)) snprintf(out, cap, "%s", c);
    else if (is_dir(c) || n <= 3) snprintf(out, cap, "%s%s%s", c, (n && (c[n - 1] == '\\' || c[n - 1] == '/')) ? "" : SEP, APP_NAME);
    else snprintf(out, cap, "%s", c);
}

static int safe_to_remove(const char *dir) {
    Places pl; places(&pl);
    size_t n = strlen(dir); if (n <= 3) return 0;
    if (!is_sentinel(dir)) return 0;
    size_t pn = strlen(pl.profile);
    if (pn && n <= pn && !strncmp(pl.profile, dir, n)) return 0;
    return 1;
}


static int payload_find(const char *exe, long long *off, long long *len) {
    FILE *f = xfopen(exe, "rb"); if (!f) return 0;
    unsigned char t[16]; int ok = 0;
    if (!fseek(f, -16, SEEK_END) && fread(t, 1, 16, f) == 16 && !memcmp(t + 8, PAY_MAGIC, 8)) {
        long long o = 0; for (int i = 7; i >= 0; i--) o = (o << 8) | t[i];
        long long end = ftell(f) - 16;
        if (o > 0 && o < end) { *off = o; *len = end - o; ok = 1; }
    }
    fclose(f); return ok;
}
static int extract_range(const char *exe, long long off, long long len, const char *to) {
    FILE *a = xfopen(exe, "rb"); if (!a) return 0; FILE *b = xfopen(to, "wb"); if (!b) { fclose(a); return 0; }
    int ok = !fseek(a, (long)off, SEEK_SET); static char buf[1 << 16]; long long left = len;
#ifdef _WIN32
    ok = !_fseeki64(a, off, SEEK_SET);
#endif
    while (ok && left > 0) { size_t k = left > (long long)sizeof buf ? sizeof buf : (size_t)left; size_t n = fread(buf, 1, k, a);
        if (!n || fwrite(buf, 1, n, b) != n) { ok = 0; break; } left -= (long long)n; }
    fclose(a); if (fclose(b)) ok = 0; return ok && left == 0;
}


static void line_to_log(const char *l, void *ctx) { (void)ctx; say("  %s", l); }
typedef struct { int ready, failed; char why[512]; int lines; } SetupCtx;
static void setup_line(const char *l, void *v) {
    SetupCtx *c = v; say("  %s", l); c->lines++;
    ui_progress(55 + (c->lines > 80 ? 35 : c->lines * 35 / 80));
    if (strstr(l, "[setup] READY")) c->ready = 1;
    if (strstr(l, "[setup] FAILED")) { c->failed = 1; snprintf(c->why, sizeof c->why, "%s", strstr(l, "FAILED") + 6); }
}
static int download(const char *url, const char *dest, long long size, int p0, int p1) {
    const char *mirror = env("SENTINEL_SETUP_MIRROR");
    if (mirror) { const char *b = strrchr(url, '/'); char src[1200]; join(src, sizeof src, mirror, b ? b + 1 : url);
                  int ok = copy_file(src, dest, -1); ui_progress(p1); return ok; }
    char cmd[3000], qd[1200], qu[1200]; q(qd, sizeof qd, dest); q(qu, sizeof qu, url);



    for (int relaxed = 0; relaxed < 2; relaxed++) {
        snprintf(cmd, sizeof cmd, "\"%s\" -L --fail -sS --retry 3%s -o %s %s", curl_exe(), relaxed ? " --ssl-no-revoke" : "", qd, qu);
        if (run_cmd(cmd, NULL, line_to_log, NULL, dest, size, p0, p1) == 0 && file_size(dest) > 0) return 1;
        if (!relaxed) { rm_file(dest); say("The download did not start - trying once more without the certificate revocation lookup (the file is still checked)..."); }
    }
    return 0;
}
static int tar_x(const char *archive, const char *into, const char *flags) {
    char cmd[3000], qa[1200], qi[1200]; q(qa, sizeof qa, archive); q(qi, sizeof qi, into);
    snprintf(cmd, sizeof cmd, "\"%s\" %s %s -C %s", tar_exe(), flags, qa, qi);
    return run_cmd(cmd, NULL, line_to_log, NULL, NULL, 0, 0, 0) == 0;
}

static const char *KEEP[] = {"games", NULL};
static const char *KEEP_TOP[] = {"engine"  , "import", "Saves drop here", "Save backups", "Screenshots", "Dolphin HD Textures drop here",
                                 "sentinel_settings.json", "survey", NULL};


static int setup_run(const char *chosen, int desktop_icon, int side, char *done_dir, int cap) {
    char dir[1024]; pick_target(chosen, dir, sizeof dir);
    int update = is_sentinel(dir);
    if (update && read_side(dir)) side = 1;
    Ident id; ident_of(dir, side, &id);
    if (!mkdirs(dir)) { say("Could not make the folder %s - pick another folder.", dir); return 0; }
    snprintf(g_dir, sizeof g_dir, "%s", dir); snprintf(done_dir, cap, "%s", dir);
    say("%s Sentinel GC %s in %s", update ? "Updating" : "Installing", SETUP_VERSION, dir);
    if (update) say("Your games, imported discs, saves and settings stay as they are.");
    if (side) say("A separate copy: it gets its own Start menu and Apps-list entry (\"%s\"); your main install stays as it is.", id.name);
    ui_progress(2);


    char self[1024], tmp[1200], p[1200];
    long long off, len;
    if (!self_path(self, sizeof self) || !payload_find(self, &off, &len)) { say("This setup file is incomplete (no files inside it) - download SentinelSetup.exe again."); return 0; }
    join(tmp, sizeof tmp, dir, "setup_files.tar");
    say("Unpacking Sentinel (%lld MB)...", len >> 20);
    if (!extract_range(self, off, len, tmp) || !tar_x(tmp, dir, "-xf")) { rm_file(tmp);
        say("Could not unpack the files. If Sentinel GC is open, close it and press Try again."); return 0; }
    rm_file(tmp);
    join(p, sizeof p, dir, "Uninstall Project Sentinel.exe");
    if (strcmp(self, p) && !copy_file(self, p, off)) say("(could not write the uninstaller - Windows' Apps list will not offer Uninstall)");
    ui_progress(15);


    char ez[1200], eng[1200];
    join(ez, sizeof ez, dir, "engine.zip"); join(eng, sizeof eng, dir, "engine");
    if (!is_file(ez)) { say("engine.zip is missing from this setup file - download SentinelSetup.exe again."); return 0; }
    mkdirs(eng);
    say("Unpacking the engine...");
    if (!tar_x(ez, eng, "-xf")) { say("Could not unpack the engine. If Sentinel GC is open, close it and press Try again."); return 0; }
    join(p, sizeof p, eng, "engine_zip.stamp");
    FILE *f = xfopen(p, "w"); if (f) { fprintf(f, "%lld %lld\n", file_size(ez), file_mtime(ez)); fclose(f); }
    ui_progress(25);


    char py[1200];
    snprintf(py, sizeof py, "%s" SEP "python" SEP "python.exe", eng);
    if (is_file(py)) say("Python is already here.");
    else {
        char dl[1200], tgz[1200]; snprintf(dl, sizeof dl, "%s" SEP "toolchain" SEP "downloads", eng); mkdirs(dl); join(tgz, sizeof tgz, dl, "python.tar.gz");
        say("Downloading Python (%d MB)...", (int)(PY_SIZE >> 20));
        if (!download(PY_URL, tgz, PY_SIZE, 25, 45)) { say("The download failed - check the internet connection and press Try again."); return 0; }
        char h[65]; if (!sha_file(tgz, h) || strcmp(h, PY_SHA256)) { rm_file(tgz);
            say("The Python download was damaged or changed (its checksum did not match) - deleted. Press Try again."); return 0; }
        say("Python checksum OK, unpacking...");
        if (!tar_x(tgz, eng, "-xzf") || !is_file(py)) { say("Could not unpack Python."); return 0; }
    }
    ui_progress(50);


    say("Getting the compiler Sentinel builds games with (about 150 MB the first time)...");
    char cmd[3000], qpy[1200], qst[1200]; const char *fakepy = env("SENTINEL_SETUP_PYTHON");
    snprintf(p, sizeof p, "%s" SEP "tools" SEP "setup_sentinel.py", eng); q(qst, sizeof qst, p);
    if (fakepy) snprintf(qpy, sizeof qpy, "%s", fakepy); else q(qpy, sizeof qpy, py);
    snprintf(cmd, sizeof cmd, "%s %s install", qpy, qst);
#ifdef _WIN32
    SetEnvironmentVariableW(L"PYTHONUTF8", L"1");
#endif
    SetupCtx sc; memset(&sc, 0, sizeof sc);
    int rc = run_cmd(cmd, dir, setup_line, &sc, NULL, 0, 0, 0);
    if (rc || !sc.ready) { say("Setup could not finish:%s", sc.failed ? sc.why : " (see the lines above)"); say("Press Try again; if it fails again, send this window's text (or setup_log.txt) to the developer."); return 0; }
    ui_progress(92);


    Places pl; places(&pl);
    char exe[1200], ico[1200], lnk[1200];
    join(exe, sizeof exe, dir, "Sentinel.exe"); join(ico, sizeof ico, dir, "Sentinel.ico");
    char ln[460]; snprintf(ln, sizeof ln, "%s.lnk", id.old);
    join(lnk, sizeof lnk, pl.startmenu, ln); rm_file(lnk); join(lnk, sizeof lnk, pl.desktop, ln); rm_file(lnk);
    snprintf(ln, sizeof ln, "%s.lnk", id.name);
    join(lnk, sizeof lnk, pl.startmenu, ln);
    if (!make_shortcut(lnk, exe, dir, ico)) say("(could not add the Start menu entry)");
    join(lnk, sizeof lnk, pl.desktop, ln);
    if (desktop_icon && !make_shortcut(lnk, exe, dir, ico)) say("(could not add the Desktop icon)");
    join(p, sizeof p, dir, "sentinel_uninstalled.json"); rm_file(p);
    join(p, sizeof p, dir, "sentinel_install.json");
    f = xfopen(p, "w");
    if (f) { time_t t = time(NULL); fprintf(f, "{\"version\": \"%s\", \"installed\": %lld, \"desktop_icon\": %d, \"side\": %d, \"key\": \"%s\"}\n",
                                         SETUP_VERSION, (long long)t, desktop_icon, side, id.key); fclose(f); }
    reg_write(dir, 250 * 1024, &id);
    ui_progress(100);
    say("Done. \"%s\" is in the Start menu%s.", id.name, desktop_icon ? " and on your Desktop" : "");
    return 1;
}


typedef struct { char n[512][260]; int k; } Names;
static void collect(const char *name, int d, void *v) { (void)d; Names *l = v; if (l->k < 512) snprintf(l->n[l->k++], 260, "%s", name); }
static int kept(const char *name, const char **keep) { for (; *keep; keep++) if (!strcmp(name, *keep)) return 1; return 0; }
static int remove_except(const char *base, const char **keep) {
    Names *l = calloc(1, sizeof *l); int fails = 0; char p[1200];
    if (!l) return 1;
    list_dir(base, collect, l);
    for (int i = 0; i < l->k; i++) { if (kept(l->n[i], keep)) continue; join(p, sizeof p, base, l->n[i]); rm_tree(p, &fails); }
    free(l); return fails;
}
static int uninstall_run(const char *dir, int all) {
    if (!safe_to_remove(dir)) { say("%s does not look like a Project Sentinel folder - nothing was removed.", dir); return 0; }
    Places pl; places(&pl); char p[1200], ln[460]; int fails = 0;
    Ident id; ident_of(dir, read_side(dir), &id);
    for (int o = 0; o < 2; o++) {
        snprintf(ln, sizeof ln, "%s.lnk", o ? id.old : id.name);
        join(p, sizeof p, pl.desktop, ln); rm_file(p);
        join(p, sizeof p, pl.startmenu, ln); rm_file(p); }
    reg_remove(&id);
    g_dir[0] = 0;
    if (all) { rm_tree(dir, &fails);
               if (fails) say("Removed Sentinel GC (%d file(s) were in use and stay).", fails); else say("Removed Sentinel GC and everything in its folder.");
               return 1; }
    char eng[1200]; join(eng, sizeof eng, dir, "engine");
    fails += remove_except(eng, KEEP);
    fails += remove_except(dir, KEEP_TOP);


    join(p, sizeof p, dir, "sentinel_uninstalled.json");
    FILE *f = xfopen(p, "w"); if (f) { fprintf(f, "{\"side\": %d, \"key\": \"%s\"}\n", id.side, id.key); fclose(f); }
    if (fails) say("Removed Sentinel GC (%d file(s) were in use and stay).", fails);
    else say("Removed Sentinel GC. Your games, imported discs, saves and screenshots are still in %s.", dir);
    return 1;
}


#ifndef _WIN32
static void ui_line(const char *s) { printf("%s\n", s); fflush(stdout); }
static void ui_progress(int pct) { (void)pct; }
int main(int argc, char **argv) {
    if (argc >= 3 && !strcmp(argv[1], "install")) {
        int desk = 1, side = 0; for (int i = 3; i < argc; i++) { if (!strcmp(argv[i], "--no-desktop")) desk = 0; if (!strcmp(argv[i], "--side")) side = 1; }
        char done[1024]; int ok = setup_run(argv[2], desk, side, done, sizeof done);
        printf("RESULT %s %s\n", ok ? "OK" : "FAILED", done); return ok ? 0 : 1;
    }
    if (argc >= 3 && !strcmp(argv[1], "uninstall")) { int ok = uninstall_run(argv[2], argc >= 4 && !strcmp(argv[3], "--all")); printf("RESULT %s\n", ok ? "OK" : "FAILED"); return ok ? 0 : 1; }
    if (argc >= 3 && !strcmp(argv[1], "sha256")) { char h[65]; if (!sha_file(argv[2], h)) return 1; printf("%s\n", h); return 0; }
    if (argc >= 3 && !strcmp(argv[1], "target")) { char t[1024]; pick_target(argv[2], t, sizeof t); printf("%s\n", t); return 0; }
    if (argc >= 3 && !strcmp(argv[1], "safe")) { printf("%d\n", safe_to_remove(argv[2])); return 0; }
    if (argc >= 2 && !strcmp(argv[1], "lastdir")) { char d[1024]; reg_install_dir(d, sizeof d); printf("%s\n", d); return 0; }
    if (argc >= 3 && !strcmp(argv[1], "ident")) { Ident id; ident_of(argv[2], argc >= 4 && !strcmp(argv[3], "--side"), &id); printf("%s|%s\n", id.key, id.name); return 0; }
    fprintf(stderr, "usage: setup install <dir> [--no-desktop] [--side] | ident <dir> [--side] | uninstall <dir> [--all] | sha256 <file> | target <dir> | safe <dir> | lastdir\n");
    return 2;
}
#else

enum { ID_DIR = 101, ID_BROWSE, ID_DESK, ID_GO, ID_CANCEL, ID_LOG, ID_BAR, ID_HEAD, ID_SUB, ID_SIDE, ID_YT, ID_PAT };




#define YOUTUBE_URL L"https://www.youtube.com/@Dr.TraskGC"
#define PATREON_URL L"https://www.patreon.com/SentinelGC"
#define HDR 96
#define WM_LINE (WM_APP + 1)
#define WM_PROG (WM_APP + 2)
#define WM_DONE (WM_APP + 3)
static HWND g_wnd, g_log, g_bar, g_dirbox, g_go, g_cancel_btn, g_desk, g_browse, g_sub, g_sidechk;
static char g_main_dir[1024];
static HFONT g_font, g_big, g_title; static HICON g_logo;
static int g_busy, g_ok, g_mode_uninstall;
static char g_done_dir[1024], g_uninstall_dir[1024];
static void ui_line(const char *s) { if (g_wnd) PostMessageW(g_wnd, WM_LINE, 0, (LPARAM)_strdup(s)); }
static void ui_progress(int pct) { if (g_wnd) PostMessageW(g_wnd, WM_PROG, (WPARAM)pct, 0); }
static void log_append(const char *s) {
    wchar_t *w = W(s); int n = GetWindowTextLengthW(g_log);
    SendMessageW(g_log, EM_SETSEL, n, n); SendMessageW(g_log, EM_REPLACESEL, FALSE, (LPARAM)w); SendMessageW(g_log, EM_REPLACESEL, FALSE, (LPARAM)L"\r\n");
    free(w);
}
static DWORD WINAPI worker(LPVOID arg) {
    (void)arg; CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    int ok;
    if (g_mode_uninstall) ok = uninstall_run(g_uninstall_dir, SendMessageW(g_desk, BM_GETCHECK, 0, 0) == BST_CHECKED);
    else { wchar_t w[1024]; GetWindowTextW(g_dirbox, w, 1024); char d[1024]; U8(w, d, sizeof d);
           ok = setup_run(d, SendMessageW(g_desk, BM_GETCHECK, 0, 0) == BST_CHECKED, SendMessageW(g_sidechk, BM_GETCHECK, 0, 0) == BST_CHECKED,
                          g_done_dir, sizeof g_done_dir); }
    CoUninitialize();
    PostMessageW(g_wnd, WM_DONE, (WPARAM)ok, 0); return 0;
}
static void browse(void) {
    IFileOpenDialog *d = NULL;
    if (FAILED(CoCreateInstance(&CLSID_FileOpenDialog, NULL, CLSCTX_INPROC_SERVER, &IID_IFileOpenDialog, (void **)&d))) return;
    DWORD o = 0; IFileOpenDialog_GetOptions(d, &o); IFileOpenDialog_SetOptions(d, o | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM);
    IFileOpenDialog_SetTitle(d, L"Where should Sentinel GC go?");
    if (SUCCEEDED(IFileOpenDialog_Show(d, g_wnd))) {
        IShellItem *it; if (SUCCEEDED(IFileOpenDialog_GetResult(d, &it))) { wchar_t *p; if (SUCCEEDED(IShellItem_GetDisplayName(it, SIGDN_FILESYSPATH, &p))) {
            char u[1024], t[1024]; U8(p, u, sizeof u); pick_target(u, t, sizeof t); wchar_t *wt = W(t); SetWindowTextW(g_dirbox, wt); free(wt); CoTaskMemFree(p); }
            IShellItem_Release(it); }
    }
    IFileOpenDialog_Release(d);
}
static void refresh_mode(void) {
    if (g_mode_uninstall) return;
    wchar_t w[1024]; GetWindowTextW(g_dirbox, w, 1024); char d[1024], t[1024]; U8(w, d, sizeof d); pick_target(d, t, sizeof t);
    int up = is_sentinel(t);
    if (up && read_side(t)) SendMessageW(g_sidechk, BM_SETCHECK, BST_CHECKED, 0);
    SetWindowTextW(g_go, up ? L"Update" : L"Install");
    SetWindowTextW(g_sub, up ? L"Sentinel is already here: Update keeps your games, imported discs, saves and settings."
                             : L"Sentinel and everything it needs go into this folder (about 400 MB; a few minutes on first install).");
}
static HWND mk(const wchar_t *cls, const wchar_t *txt, DWORD st, int x, int y, int w, int h, int id) {
    HWND c = CreateWindowExW(0, cls, txt, WS_CHILD | WS_VISIBLE | st, x, y, w, h, g_wnd, (HMENU)(INT_PTR)id, GetModuleHandleW(NULL), NULL);
    SendMessageW(c, WM_SETFONT, (WPARAM)g_font, TRUE); return c;
}
static LRESULT CALLBACK wndproc(HWND h, UINT m, WPARAM wp, LPARAM lp) {
    switch (m) {
    case WM_CREATE: {
        g_wnd = h;
        NONCLIENTMETRICSW nm = {sizeof nm}; SystemParametersInfoW(SPI_GETNONCLIENTMETRICS, sizeof nm, &nm, 0);
        g_font = CreateFontIndirectW(&nm.lfMessageFont); nm.lfMessageFont.lfHeight = nm.lfMessageFont.lfHeight * 3 / 2; nm.lfMessageFont.lfWeight = FW_SEMIBOLD;
        g_big = CreateFontIndirectW(&nm.lfMessageFont);
        nm.lfMessageFont.lfHeight = nm.lfMessageFont.lfHeight * 3 / 2; g_title = CreateFontIndirectW(&nm.lfMessageFont);
        g_logo = (HICON)LoadImageW(GetModuleHandleW(NULL), MAKEINTRESOURCEW(1), IMAGE_ICON, 64, 64, 0);
        g_sub = mk(L"STATIC", L"", 0, 20, 48 + HDR, 600, 36, ID_SUB);
        if (g_mode_uninstall) {
            wchar_t *wd = W(g_uninstall_dir); wchar_t t[1400]; swprintf(t, 1400, L"Removes the program from %ls. Your games, imported discs, saves and screenshots are kept.", wd); free(wd);
            SetWindowTextW(g_sub, t);
            g_desk = mk(L"BUTTON", L"Also delete my games, imported discs, saves and screenshots", BS_AUTOCHECKBOX, 20, 92 + HDR, 600, 24, ID_DESK);
        } else {
            g_dirbox = mk(L"EDIT", L"", WS_BORDER | ES_AUTOHSCROLL, 20, 92 + HDR, 500, 26, ID_DIR);
            g_browse = mk(L"BUTTON", L"Browse...", 0, 530, 91 + HDR, 90, 28, ID_BROWSE);
            g_desk = mk(L"BUTTON", L"Put a Sentinel GC icon on the Desktop", BS_AUTOCHECKBOX, 20, 122 + HDR, 600, 22, ID_DESK);
            SendMessageW(g_desk, BM_SETCHECK, BST_CHECKED, 0);
            g_sidechk = mk(L"BUTTON", L"Separate copy (side by side): its own Start menu and Apps-list entry - your main install stays as it is",
                           BS_AUTOCHECKBOX, 20, 144 + HDR, 600, 22, ID_SIDE);
            Places pl; places(&pl); char d[1024], t[1024];
            if (reg_install_dir(g_main_dir, sizeof g_main_dir) && !is_sentinel(g_main_dir)) g_main_dir[0] = 0;
            if (g_main_dir[0]) snprintf(d, sizeof d, "%s", g_main_dir); else join(d, sizeof d, pl.profile, APP_NAME);
            pick_target(d, t, sizeof t); wchar_t *wt = W(t); SetWindowTextW(g_dirbox, wt); free(wt);
        }
        g_bar = mk(PROGRESS_CLASSW, L"", 0, 20, 172 + HDR, 600, 16, ID_BAR); SendMessageW(g_bar, PBM_SETRANGE, 0, MAKELPARAM(0, 100));
        g_log = mk(L"EDIT", L"", WS_BORDER | WS_VSCROLL | ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL, 20, 196 + HDR, 600, 180, ID_LOG);
        g_go = mk(L"BUTTON", g_mode_uninstall ? L"Uninstall" : L"Install", BS_DEFPUSHBUTTON, 410, 390 + HDR, 100, 30, ID_GO);
        g_cancel_btn = mk(L"BUTTON", L"Cancel", 0, 520, 390 + HDR, 100, 30, ID_CANCEL);
        mk(L"BUTTON", L"\u25B6  Sentinel GC on YouTube", 0, 20, 390 + HDR, 200, 30, ID_YT);
        if (PATREON_URL[0]) mk(L"BUTTON", L"\u2665  Support on Patreon", 0, 228, 390 + HDR, 150, 30, ID_PAT);
        refresh_mode();
        return 0; }
    case WM_PAINT: {
        PAINTSTRUCT ps; HDC dc = BeginPaint(h, &ps); RECT cr; GetClientRect(h, &cr);
        for (int x = 0; x < cr.right; x += 2) { int t = x * 255 / (cr.right ? cr.right : 1);
            HBRUSH b = CreateSolidBrush(RGB(0x24 + (0x5b - 0x24) * t / 255, 0x1d + (0x4b - 0x1d) * t / 255, 0x5c + (0xd6 - 0x5c) * t / 255));
            RECT r = {x, 0, x + 2, HDR}; FillRect(dc, &r, b); DeleteObject(b); }
        if (g_logo) DrawIconEx(dc, 20, (HDR - 64) / 2, g_logo, 64, 64, 0, NULL, DI_NORMAL);
        SetBkMode(dc, TRANSPARENT); HFONT of = SelectObject(dc, g_title);
        SetTextColor(dc, RGB(255, 255, 255)); RECT tr = {100, 14, cr.right - 20, 54}; DrawTextW(dc, L"Sentinel", -1, &tr, DT_LEFT | DT_SINGLELINE | DT_VCENTER);
        SIZE sz; GetTextExtentPoint32W(dc, L"Sentinel ", 9, &sz);
        SetTextColor(dc, RGB(0xc8, 0xc2, 0xf2)); RECT gr = {100 + sz.cx, 14, cr.right - 20, 54}; DrawTextW(dc, L"GC", -1, &gr, DT_LEFT | DT_SINGLELINE | DT_VCENTER);
        SelectObject(dc, g_font); SetTextColor(dc, RGB(0xe6, 0xe3, 0xff));
        RECT sr = {100, 54, cr.right - 20, 80}; DrawTextW(dc, g_mode_uninstall ? L"Uninstall" : L"GameCube discs in, PC games out  \u00B7  Setup", -1, &sr, DT_LEFT | DT_SINGLELINE | DT_VCENTER);
        SelectObject(dc, of); EndPaint(h, &ps); return 0; }
    case WM_COMMAND:
        if (LOWORD(wp) == ID_YT || LOWORD(wp) == ID_PAT) { ShellExecuteW(NULL, L"open", LOWORD(wp) == ID_YT ? YOUTUBE_URL : PATREON_URL, NULL, NULL, SW_SHOWNORMAL); return 0; }
        if (LOWORD(wp) == ID_DIR && HIWORD(wp) == EN_CHANGE) refresh_mode();
        else if (LOWORD(wp) == ID_BROWSE && !g_busy) browse();
        else if (LOWORD(wp) == ID_SIDE && !g_busy && SendMessageW(g_sidechk, BM_GETCHECK, 0, 0) == BST_CHECKED && g_main_dir[0]) {
            wchar_t w[1024]; GetWindowTextW(g_dirbox, w, 1024); char d[1024], t[1024]; U8(w, d, sizeof d); pick_target(d, t, sizeof t);
            if (!_stricmp(t, g_main_dir)) {
                char n[1100]; for (int i = 2; i < 10; i++) { snprintf(n, sizeof n, "%s (copy %d)", g_main_dir, i); if (!is_sentinel(n)) break; }
                wchar_t *wn = W(n); SetWindowTextW(g_dirbox, wn); free(wn); } }
        else if (LOWORD(wp) == ID_GO) {
            if (g_ok && !g_mode_uninstall) {
                char exe[1200]; join(exe, sizeof exe, g_done_dir, "Sentinel.exe"); wchar_t *we = W(exe), *wd = W(g_done_dir);
                ShellExecuteW(NULL, L"open", we, NULL, wd, SW_SHOWNORMAL); free(we); free(wd); DestroyWindow(h); return 0; }
            if (g_ok) { DestroyWindow(h); return 0; }
            if (g_busy) return 0;
            g_busy = 1; g_cancel = 0; EnableWindow(g_go, FALSE); if (g_browse) EnableWindow(g_browse, FALSE); if (g_dirbox) EnableWindow(g_dirbox, FALSE); EnableWindow(g_desk, FALSE); if (g_sidechk) EnableWindow(g_sidechk, FALSE);
            SetWindowTextW(g_log, L"");
            CloseHandle(CreateThread(NULL, 0, worker, NULL, 0, NULL));
        } else if (LOWORD(wp) == ID_CANCEL) {
            if (g_busy) { if (MessageBoxW(h, L"Stop the setup? You can run it again later.", L"Sentinel GC", MB_YESNO | MB_ICONQUESTION) == IDYES) g_cancel = 1; }
            else DestroyWindow(h);
        }
        return 0;
    case WM_LINE: log_append((char *)lp); free((char *)lp); return 0;
    case WM_PROG: SendMessageW(g_bar, PBM_SETPOS, wp, 0); return 0;
    case WM_DONE:
        g_busy = 0; g_ok = (int)wp;
        if (g_ok && !g_mode_uninstall) log_append(PATREON_URL[0] ? "Thank you for installing Sentinel GC! Videos, news and help: Sentinel GC on YouTube (button below) - and Patreon if you'd like to support it."
                                                       : "Thank you for installing Sentinel GC! Videos, news and help: Sentinel GC on YouTube (the button below).");
        if (g_ok) { SetWindowTextW(g_go, g_mode_uninstall ? L"Close" : L"Open Sentinel GC"); SetWindowPos(g_go, NULL, 380, 390 + HDR, 132, 30, SWP_NOZORDER);
                    SetWindowTextW(g_cancel_btn, L"Close"); EnableWindow(g_go, TRUE); }
        else { EnableWindow(g_go, TRUE); if (g_browse) EnableWindow(g_browse, TRUE); if (g_dirbox) EnableWindow(g_dirbox, TRUE); EnableWindow(g_desk, TRUE); if (g_sidechk) EnableWindow(g_sidechk, TRUE);
               SetWindowTextW(g_go, g_mode_uninstall ? L"Uninstall" : L"Try again"); }
        return 0;
    case WM_CLOSE: if (g_busy) { SendMessageW(h, WM_COMMAND, ID_CANCEL, 0); return 0; } break;
    case WM_DESTROY: PostQuitMessage(0); return 0;
    }
    return DefWindowProcW(h, m, wp, lp);
}


int WINAPI wWinMain(HINSTANCE hi, HINSTANCE prev, LPWSTR cmd, int show) {
    (void)prev; (void)cmd;
    int argc; wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (argc >= 3 && !wcscmp(argv[1], L"/uninstall")) {
        char self[1024], d[1024]; self_path(self, sizeof self); U8(argv[2], d, sizeof d);
        Places pl; places(&pl); char tmpexe[1200]; join(tmpexe, sizeof tmpexe, pl.temp, "SentinelUninstall.exe");
        if (copy_file(self, tmpexe, -1)) {
            wchar_t *wt = W(tmpexe), args[1400]; swprintf(args, 1400, L"/uninstall2 \"%ls\"", argv[2]);
            ShellExecuteW(NULL, L"open", wt, args, NULL, SW_SHOWNORMAL); free(wt); return 0; }
        snprintf(g_uninstall_dir, sizeof g_uninstall_dir, "%s", d); g_mode_uninstall = 1;
    } else if (argc >= 3 && !wcscmp(argv[1], L"/uninstall2")) {
        U8(argv[2], g_uninstall_dir, sizeof g_uninstall_dir); g_mode_uninstall = 1;
        char self[1024]; self_path(self, sizeof self); wchar_t *ws = W(self); MoveFileExW(ws, NULL, MOVEFILE_DELAY_UNTIL_REBOOT); free(ws);
    }
    LocalFree(argv);
    CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    INITCOMMONCONTROLSEX ic = {sizeof ic, ICC_PROGRESS_CLASS | ICC_STANDARD_CLASSES}; InitCommonControlsEx(&ic);
    WNDCLASSEXW wc = {sizeof wc}; wc.lpfnWndProc = wndproc; wc.hInstance = hi; wc.lpszClassName = L"SentinelSetup";
    wc.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW); wc.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1);
    wc.hIcon = LoadIconW(hi, MAKEINTRESOURCEW(1)); wc.hIconSm = wc.hIcon;
    RegisterClassExW(&wc);
    RECT r = {0, 0, 640, 436 + HDR}; AdjustWindowRect(&r, WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX, FALSE);
    HWND h = CreateWindowExW(0, L"SentinelSetup", g_mode_uninstall ? L"Uninstall Sentinel GC" : L"Sentinel GC setup",
                             WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX, CW_USEDEFAULT, CW_USEDEFAULT, r.right - r.left, r.bottom - r.top, NULL, NULL, hi, NULL);
    ShowWindow(h, show); UpdateWindow(h);
    MSG msg; while (GetMessageW(&msg, NULL, 0, 0) > 0) { if (!IsDialogMessageW(h, &msg)) { TranslateMessage(&msg); DispatchMessageW(&msg); } }
    CoUninitialize();
    return 0;
}
#endif
