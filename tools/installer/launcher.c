






#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>

static long long fsize(const wchar_t *p) { WIN32_FILE_ATTRIBUTE_DATA d; if (!GetFileAttributesExW(p, GetFileExInfoStandard, &d)) return -1;
    return ((long long)d.nFileSizeHigh << 32) | d.nFileSizeLow; }
static long long fmtime(const wchar_t *p) { WIN32_FILE_ATTRIBUTE_DATA d; if (!GetFileAttributesExW(p, GetFileExInfoStandard, &d)) return -1;
    ULARGE_INTEGER u; u.LowPart = d.ftLastWriteTime.dwLowDateTime; u.HighPart = d.ftLastWriteTime.dwHighDateTime;
    return (long long)(u.QuadPart / 10000000ULL) - 11644473600LL; }
static int run_hidden(wchar_t *cmd, const wchar_t *cwd) {
    STARTUPINFOW si = {0}; PROCESS_INFORMATION pi; si.cb = sizeof si;
    if (!CreateProcessW(NULL, cmd, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, cwd, &si, &pi)) return -1;
    WaitForSingleObject(pi.hProcess, INFINITE); DWORD c = 1; GetExitCodeProcess(pi.hProcess, &c);
    CloseHandle(pi.hProcess); CloseHandle(pi.hThread); return (int)c;
}
int WINAPI wWinMain(HINSTANCE hi, HINSTANCE prev, LPWSTR args, int show) {
    (void)hi; (void)prev; (void)show;
    wchar_t dir[MAX_PATH], p[MAX_PATH + 64], zip[MAX_PATH + 64], stamp[MAX_PATH + 64], cmd[4096], sys[MAX_PATH];
    DWORD n = GetModuleFileNameW(NULL, dir, MAX_PATH); if (!n || n >= MAX_PATH) return 1;
    wchar_t *s = wcsrchr(dir, L'\\'); if (s) *s = 0;
    swprintf(p, MAX_PATH + 64, L"%ls\\engine\\python\\pythonw.exe", dir);
    if (GetFileAttributesW(p) == INVALID_FILE_ATTRIBUTES) {
        MessageBoxW(NULL, L"Sentinel GC is not set up in this folder yet.\n\nRun SentinelSetup.exe (it puts everything in place).", L"Sentinel GC", MB_OK | MB_ICONINFORMATION);
        return 1;
    }
    swprintf(zip, MAX_PATH + 64, L"%ls\\engine.zip", dir); swprintf(stamp, MAX_PATH + 64, L"%ls\\engine\\engine_zip.stamp", dir);
    long long zs = fsize(zip);
    if (zs > 0) {
        char want[64], have[64] = ""; snprintf(want, sizeof want, "%lld %lld", zs, fmtime(zip));
        FILE *f = _wfopen(stamp, L"r"); if (f) { if (fgets(have, sizeof have, f)) have[strcspn(have, "\r\n")] = 0; fclose(f); }
        if (strcmp(want, have)) {
            GetSystemDirectoryW(sys, MAX_PATH);
            swprintf(cmd, 4096, L"\"%ls\\tar.exe\" -xf \"%ls\" -C \"%ls\\engine\"", sys, zip, dir);
            if (run_hidden(cmd, dir) == 0) { f = _wfopen(stamp, L"w"); if (f) { fprintf(f, "%s\n", want); fclose(f); } }
            else MessageBoxW(NULL, L"The engine update could not be unpacked (is Sentinel already open?). Sentinel opens with the engine it had.", L"Sentinel GC", MB_OK | MB_ICONWARNING);
        }
    }
    SetEnvironmentVariableW(L"PYTHONUTF8", L"1");
    swprintf(cmd, 4096, L"\"%ls\" \"%ls\\engine\\tools\\sentinel_app.py\"%ls%ls", p, dir, (args && *args) ? L" " : L"", args ? args : L"");
    STARTUPINFOW si = {0}; PROCESS_INFORMATION pi; si.cb = sizeof si;
    if (!CreateProcessW(NULL, cmd, NULL, NULL, FALSE, 0, NULL, dir, &si, &pi)) {
        MessageBoxW(NULL, L"Sentinel GC could not start (engine\\python\\pythonw.exe). Run SentinelSetup.exe again to repair it.", L"Sentinel GC", MB_OK | MB_ICONERROR);
        return 1;
    }
    CloseHandle(pi.hProcess); CloseHandle(pi.hThread);
    return 0;
}
