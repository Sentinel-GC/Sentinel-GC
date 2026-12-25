



















#define _FILE_OFFSET_BITS 64
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <errno.h>
#ifdef _WIN32
#include <direct.h>
#define MKDIR(p) _mkdir(p)
#define FSEEK _fseeki64
#else
#include <sys/stat.h>
#define MKDIR(p) mkdir(p, 0755)
#define FSEEK fseeko
#endif

static FILE *iso;
static uint32_t be32(const uint8_t *p) { return (uint32_t)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
static int rd(uint64_t off, void *buf, size_t n) {
    if (FSEEK(iso, (long long)off, SEEK_SET) != 0) return 0;
    return fread(buf, 1, n, iso) == n;
}
#include <setjmp.h>
static jmp_buf survey_jb; static int survey_mode; static const char *survey_err;
static void die(const char *m) {
    if (survey_mode) { survey_err = m; longjmp(survey_jb, 1); }
    fprintf(stderr, "gciso: %s\n", m); exit(1);
}

static uint32_t crc_tab[256];
static void crc_init(void) {
    for (uint32_t i = 0; i < 256; i++) { uint32_t c = i; for (int k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320u ^ (c >> 1) : c >> 1; crc_tab[i] = c; }
}
static uint32_t crc_upd(uint32_t c, const uint8_t *p, size_t n) { while (n--) c = crc_tab[(c ^ *p++) & 255] ^ (c >> 8); return c; }

static uint8_t hdr[0x2440];
static uint8_t *fst; static uint32_t fst_size, n_ent;
static uint32_t dol_off, dol_size, app_size;

static void load(const char *path) {
    iso = fopen(path, "rb");
    if (!iso) { if (survey_mode) die("cannot open"); fprintf(stderr, "gciso: cannot open %s: %s\n", path, strerror(errno)); exit(1); }
    if (!rd(0, hdr, sizeof hdr)) die("file too small for a GameCube disc header");
    if (be32(hdr + 0x1C) != 0xC2339F3Du) die("not a GameCube disc image (magic C2339F3D missing at 0x1C; Wii/RVZ/CISO are not supported yet)");
    dol_off = be32(hdr + 0x420);
    uint32_t fst_off = be32(hdr + 0x424); fst_size = be32(hdr + 0x428);
    uint8_t ah[0x20];
    if (!rd(0x2440, ah, sizeof ah)) die("cannot read the apploader header");
    app_size = 0x20 + be32(ah + 0x14) + be32(ah + 0x18);
    uint8_t dh[0x100];
    if (!rd(dol_off, dh, sizeof dh)) die("cannot read the DOL header");
    dol_size = 0x100;
    for (int i = 0; i < 18; i++) { uint32_t o = be32(dh + 4 * i), s = be32(dh + 0x90 + 4 * i); if (s && o + s > dol_size) dol_size = o + s; }
    if (fst_size == 0 || fst_size > 64u << 20) die("implausible FST size");
    fst = malloc(fst_size);
    if (!fst || !rd(fst_off, fst, fst_size)) die("cannot read the FST");
    n_ent = be32(fst + 8);
    if (n_ent == 0 || (uint64_t)n_ent * 12 > fst_size) die("corrupt FST (entry count)");
}


typedef void (*file_fn)(uint32_t, const char *, uint32_t, uint32_t, void *);
static void walk(file_fn fn, void *ctx) {
    char path[4096]; uint32_t stack_end[64]; size_t stack_len[64]; int depth = 0;
    const char *names = (const char *)fst + n_ent * 12;
    size_t names_max = fst_size - n_ent * 12;
    path[0] = 0;
    size_t plen = 0;
    for (uint32_t i = 1; i < n_ent; i++) {
        while (depth > 0 && i >= stack_end[depth - 1]) { depth--; plen = stack_len[depth]; path[plen] = 0; }
        const uint8_t *e = fst + i * 12;
        uint32_t no = be32(e) & 0xFFFFFF;
        if (no >= names_max) die("corrupt FST (name offset)");
        const char *nm = names + no;
        size_t nl = strnlen(nm, names_max - no);
        if (plen + nl + 2 >= sizeof path) die("path too long");
        size_t base = plen;
        if (plen) path[plen++] = '/';
        memcpy(path + plen, nm, nl); plen += nl; path[plen] = 0;
        if (e[0] & 1) {
            if (depth >= 64) die("FST too deep");
            stack_len[depth] = base; stack_end[depth++] = be32(e + 8);
        } else {
            fn(i, path, be32(e + 4), be32(e + 8), ctx);
            plen = base; path[plen] = 0;
        }
    }
}

static void title(char *out, size_t n) {
    size_t k = 0;
    for (int i = 0; i < 0x3E0 && hdr[0x20 + i] && k + 1 < n; i++) out[k++] = (char)hdr[0x20 + i];
    out[k] = 0;
}
static void count_fn(uint32_t i, const char *p, uint32_t o, uint32_t s, void *c) { (void)i; (void)p; (void)o; ((uint64_t *)c)[0]++; ((uint64_t *)c)[1] += s; }
static void list_fn(uint32_t i, const char *p, uint32_t o, uint32_t s, void *c) { (void)i; (void)c; printf("%10u %10u  %s\n", o, s, p); }

static void mkdirs(char *path) {
    for (char *q = path + 1; *q; q++)
        if (*q == '/' || *q == '\\') { char ch = *q; *q = 0; MKDIR(path); *q = ch; }
}
typedef struct { const char *out; FILE *man; uint64_t files, bytes; } XCtx;
static uint8_t buf[1 << 20];
static uint32_t copy_out(uint64_t off, uint32_t size, const char *dst) {
    char tmp[4600]; snprintf(tmp, sizeof tmp, "%s", dst); mkdirs(tmp);
    FILE *f = fopen(dst, "wb");
    if (!f) { fprintf(stderr, "gciso: cannot create %s: %s\n", dst, strerror(errno)); exit(1); }
    uint32_t crc = 0xFFFFFFFFu, left = size;
    while (left) {
        uint32_t n = left < sizeof buf ? left : (uint32_t)sizeof buf;
        if (!rd(off, buf, n)) die("read error inside the disc image (truncated image?)");
        crc = crc_upd(crc, buf, n);
        if (fwrite(buf, 1, n, f) != n) die("write error (disk full?)");
        off += n; left -= n;
    }
    fclose(f);
    return crc ^ 0xFFFFFFFFu;
}
static void extract_fn(uint32_t i, const char *p, uint32_t o, uint32_t s, void *c) {
    (void)i; XCtx *x = c;
    char dst[4600]; snprintf(dst, sizeof dst, "%s/files/%s", x->out, p);
    uint32_t crc = copy_out(o, s, dst);
    fprintf(x->man, "%08x %10u files/%s\n", crc, s, p);
    if (++x->files % 50 == 0) fprintf(stderr, "gciso: %llu files...\n", (unsigned long long)x->files);
    x->bytes += s;
}


static void find_fn(uint32_t i, const char *p, uint32_t o, uint32_t s, void *c) {
    (void)i; struct { const char *want; uint32_t o, s; int found; } *f = c;
#ifdef _WIN32
    if (!f->found && _stricmp(p, f->want) == 0) { f->o = o; f->s = s; f->found = 1; }
#else
    if (!f->found && strcasecmp(p, f->want) == 0) { f->o = o; f->s = s; f->found = 1; }
#endif
}






#ifdef _WIN32
#include <windows.h>
#else
#include <dirent.h>
#endif
static FILE *csv; static int n_disc, n_fail, n_rel, n_ax, n_custom, n_elf;
static char libs[2048], markers[512], elfs[1024], osbuild[96], dsps[512]; static int rels, maps, thps;








static const struct { uint32_t h; const char *fam; } UC[] = {
    {0x65d6cc6f, "CARD"}, {0xdd7e72d5, "GBA"},
    {0x3ad3b7ac, "AX"}, {0x3daf59b9, "AX"}, {0x4e8a8b21, "AX"}, {0x07f88145, "AX"}, {0xe2136399, "AX"}, {0x3389a79e, "AX"},
    {0x86840740, "Zelda"}, {0x6ca33a6d, "Zelda"}, {0x6ba3b3ea, "Zelda"}, {0x24b22038, "Zelda"}, {0x2fcdf1ec, "Zelda"},
    {0xdf059f68, "Zelda"}, {0x4be6a5cb, "Zelda"}, {0x267fd05a, "Zelda"}, {0x42f64ac4, "Zelda"}, {0x56d36052, "Zelda"},
};
static const char *dsp_name(uint32_t h) {
    switch (h) { case 0xef2927eeu: return "AX"; case 0x9d249624u: case 0x8ffd52ebu: case 0x3860be36u: return "CARD-unlock"; default: return NULL; }
}
static uint32_t crc32_of(const uint8_t *p, size_t n) { return crc_upd(0xFFFFFFFFu, p, n) ^ 0xFFFFFFFFu; }
static void add_word(char *list, size_t cap, const char *w) {
    char key[80]; snprintf(key, sizeof key, ";%s;", w);
    char tmp[2100]; snprintf(tmp, sizeof tmp, ";%s;", list);
    if (strstr(tmp, key)) return;
    size_t l = strlen(list);
    if (l + strlen(w) + 2 < cap) { if (l) strcat(list, ";"); strcat(list, w); }
}
static int has_word(const char *list, const char *w) {
    char key[80], tmp[2100]; snprintf(key, sizeof key, ";%s;", w); snprintf(tmp, sizeof tmp, ";%s;", list);
    return strstr(tmp, key) != NULL;
}
static int dsp_verbose;
static char dsp_dump_dir[4200];
static void dump_program(const char *name, const uint8_t *b, size_t n) {
    if (!dsp_dump_dir[0]) return;
    char p[4300]; snprintf(p, sizeof p, "%s/%s.bin", dsp_dump_dir, name);
    FILE *f = fopen(p, "rb");
    if (f) { fclose(f); return; }
    f = fopen(p, "wb");
    if (f) { fwrite(b, 1, n, f); fclose(f); }
}
static int is_vec(const uint8_t *v) { return v[0] == 0x02 && (v[1] == 0x9F || (v[1] == 0xFF && !v[2] && !v[3])); }

int ucode_identify(const uint8_t *b, size_t n, size_t st, size_t *len) {
    uint32_t h = 0;
    for (size_t k = 0; k < 16384 && st + k < n; k++) {
        h ^= b[st + k]; h = (h << 3) | (h >> 29);
        if ((k & 1) && k >= 255)
            for (size_t u = 0; u < sizeof UC / sizeof UC[0]; u++)
                if (UC[u].h == h) { *len = k + 1; return (int)u; }
    }
    return -1;
}
static void scan_dsp(const uint8_t *b, size_t n) {
    for (size_t i = 0; i + 160 < n; i += 4) {
        if (!(is_vec(b + i + 4) || is_vec(b + i + 8))) continue;


        int k = 0, bad = 0;
        for (int v = 1; v < 8; v++) {
            const uint8_t *q = b + i + 4 * v;
            if (is_vec(q)) k++; else if (q[0] | q[1] | q[2] | q[3]) bad = 1;
        }
        int v0 = is_vec(b + i) || !(b[i] | b[i + 1] | b[i + 2] | b[i + 3]);
        if (bad || k < 5 || !v0) continue;
        size_t len = 0;
        int u = ucode_identify(b, n, i, &len);
        if (u < 0 && is_vec(b + i) && is_vec(b + i + 32)) {
            u = ucode_identify(b, n, i + 4, &len);
            if (u >= 0) i += 4;
        }
        char w[40];
        if (u >= 0) snprintf(w, sizeof w, "%s:%08x", UC[u].fam, UC[u].h);
        else {



            size_t st = i;
            uint32_t f = crc32_of(b + st, 128);
            const char *nm = dsp_name(f);
            if (!nm && dsp_name(crc32_of(b + i + 4, 128))) { st = i + 4; f = crc32_of(b + st, 128); nm = dsp_name(f); }
            if (nm && !strcmp(nm, "AX")) nm = "AX?";
            if (nm) snprintf(w, sizeof w, "%s", nm); else snprintf(w, sizeof w, "dsp-%08x", f);

            if (!nm) { size_t a = st >= 4096 ? st - 4096 : 0, e = st + 16384 < n ? st + 16384 : n; dump_program(w, b + a, e - a); }
        }
        if (dsp_verbose) printf("  0x%08zx  %-22s %s\n", i, w, u >= 0 ? "(Dolphin hash match)" : "");
        if (dsp_verbose && u >= 0) printf("              length %zu bytes\n", len);
        add_word(dsps, sizeof dsps, w);
        i += (u >= 0 ? len : 128) & ~(size_t)3;
    }
}
static void scan_blob(const uint8_t *b, size_t n) {
    scan_dsp(b, n);
    static const char *mk[][2] = {{"JSystem", "JSystem"}, {"JKRHeap", "JSystem"}, {"JASystem", "JAudio"}, {"JAudio", "JAudio"},
        {"MusyX", "MusyX"}, {"Factor 5", "Factor5"}, {"CRI ", "CRI"}, {"ADX", "CRI-ADX"}, {"Sofdec", "CRI-Sofdec"},
        {"RAD Game Tools", "Bink"}, {"Bink", "Bink"}, {"RenderWare", "RenderWare"}, {"EAGL", "EA-EAGL"}, {"Havok", "Havok"},
        {"Criterion", "RenderWare"}, {"HSD", "HAL-HSD"}, {"sysdolphin", "HAL-HSD"}, {"Metrowerks", "CodeWarrior"}};
    for (size_t i = 0; i + 20 < n; i++) {
        if (b[i] == '<' && !memcmp(b + i, "<< Dolphin SDK - ", 17)) {
            char lib[32]; size_t k = 0, j = i + 17;
            while (j < n && k + 1 < sizeof lib && b[j] > ' ' && b[j] < 127) lib[k++] = (char)b[j++];
            lib[k] = 0;
            if (k) add_word(libs, sizeof libs, lib);
            if (!strcmp(lib, "OS") && !osbuild[0]) {
                const char *q = memchr(b + j, ':', n - j > 40 ? 40 : n - j);
                if (q) {
                    size_t m = 0; q += 2;
                    while (m + 1 < sizeof osbuild && q < (const char *)b + n && *q != '(' && *q != '>' && *q) osbuild[m++] = *q++;
                    while (m && osbuild[m - 1] == ' ') m--;
                    osbuild[m] = 0;
                }
            }
        }
        for (size_t m = 0; m < sizeof mk / sizeof mk[0]; m++)
            if (b[i] == (uint8_t)mk[m][0][0] && !memcmp(b + i, mk[m][0], strlen(mk[m][0]))) add_word(markers, sizeof markers, mk[m][1]);
    }
}
static void scan_range(uint64_t off, uint32_t size) {
    if (size > (32u << 20)) return;
    uint8_t *b = malloc(size ? size : 1);
    if (b && rd(off, b, size)) scan_blob(b, size);
    free(b);
}
static void survey_file(uint32_t i, const char *p, uint32_t o, uint32_t s, void *c) {
    (void)i; (void)c;
    size_t l = strlen(p);
    const char *ext = l > 4 ? p + l - 4 : "";
#ifdef _WIN32
#define EQ(a, b) (_stricmp(a, b) == 0)
#else
#define EQ(a, b) (strcasecmp(a, b) == 0)
#endif
    if (EQ(ext, ".rel")) rels++;
    else if (EQ(ext, ".map")) maps++;
    else if (EQ(ext, ".thp")) thps++;
    else if (EQ(ext, ".elf") || EQ(ext, ".dol")) {
        const char *bn = strrchr(p, '/'); bn = bn ? bn + 1 : p;
        add_word(elfs, sizeof elfs, bn);
        scan_range(o, s);
    }
}
static void csv_field(const char *s) {
    fputc('"', csv);
    for (; *s; s++) { if (*s == '"') fputc('"', csv); fputc(*s, csv); }
    fputs("\",", csv);
}
static void survey_one(const char *path) {
    libs[0] = markers[0] = elfs[0] = osbuild[0] = dsps[0] = 0; rels = maps = thps = 0; survey_err = NULL;
    fst = NULL; iso = NULL;
    n_disc++;
    if (setjmp(survey_jb) == 0) {
        load(path);
        char t[0x400]; title(t, sizeof t);
        scan_range(dol_off, dol_size);
        uint64_t c[2] = {0, 0}; walk(count_fn, c);
        walk(survey_file, NULL);


        int ax = 0, zelda = 0, other = 0, axlib = has_word(libs, "AX");
        { char tmp[600]; snprintf(tmp, sizeof tmp, "%s", dsps);
          for (char *t = strtok(tmp, ";"); t; t = strtok(NULL, ";")) {
              if (!strncmp(t, "AX:", 3)) ax = 1;
              else if (!strncmp(t, "Zelda:", 6)) zelda = 1;
              else if (!strncmp(t, "dsp-", 4) || !strcmp(t, "AX?")) other = 1;
          } }
        const char *audio = ax ? "AX (emulated)" : zelda ? "Zelda/JSystem program (not emulated)" :
                            other && axlib ? "AX library, unknown program version (try AX)" :
                            other ? "other DSP program (not emulated)" : "no DSP sound program found";
        int dsp = other;
        n_rel += rels > 0; n_ax += ax; n_custom += !ax && (dsp || zelda); n_elf += strstr(elfs, ".elf") || strstr(elfs, ".ELF");
        csv_field(path); fprintf(csv, "\"%.6s\",", (const char *)hdr); csv_field(t);
        fprintf(csv, "%u,%u,%llu,%.1f,%u,%d,%d,%d,", hdr[6] + 1, hdr[7], (unsigned long long)c[0], c[1] / 1048576.0, dol_size / 1024, rels, maps, thps);
        csv_field(elfs); csv_field(audio); csv_field(dsps); csv_field(libs); csv_field(osbuild); csv_field(markers); fputs("\"ok\"\n", csv);
        printf("%-6.6s %-38.38s %-30s REL %-3d %s\n", (const char *)hdr, t, audio, rels, dsps);
    } else {
        n_fail++;
        csv_field(path); fputs("\"\",\"\",,,,,,,,,,\"\",\"\",\"\",\"\",\"\",\"\",", csv); csv_field(survey_err ? survey_err : "error"); fputc('\n', csv);
        printf("FAILED %s: %s\n", path, survey_err ? survey_err : "error");
    }
    if (iso) fclose(iso);
    free(fst); fst = NULL; iso = NULL;
    fflush(csv); fflush(stdout);
}
static int is_disc(const char *n) {
    size_t l = strlen(n);
    if (l < 5) return 0;
    const char *e = n + l - 4;
    return EQ(e, ".iso") || EQ(e, ".gcm");
}
static void survey_dir(const char *dir, int depth) {
    if (depth > 6) return;
#ifdef _WIN32
    char pat[4200]; snprintf(pat, sizeof pat, "%s\\*", dir);
    WIN32_FIND_DATAA fd; HANDLE h = FindFirstFileA(pat, &fd);
    if (h == INVALID_HANDLE_VALUE) return;
    do {
        if (!strcmp(fd.cFileName, ".") || !strcmp(fd.cFileName, "..")) continue;
        char p[4200]; snprintf(p, sizeof p, "%s\\%s", dir, fd.cFileName);
        if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) survey_dir(p, depth + 1);
        else if (is_disc(fd.cFileName)) survey_one(p);
    } while (FindNextFileA(h, &fd));
    FindClose(h);
#else
    DIR *d = opendir(dir);
    if (!d) return;
    struct dirent *e;
    while ((e = readdir(d))) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        char p[4200]; snprintf(p, sizeof p, "%s/%s", dir, e->d_name);
        DIR *sub = opendir(p);
        if (sub) { closedir(sub); survey_dir(p, depth + 1); }
        else if (is_disc(e->d_name)) survey_one(p);
    }
    closedir(d);
#endif
}
static int survey(const char *dir, const char *out) {
    csv = fopen(out, "w");
    if (!csv) { fprintf(stderr, "gciso: cannot write %s\n", out); return 1; }
    fputs("path,id,title,disc,version,files,data_mb,dol_kb,rel_modules,map_files,thp_movies,executables,audio,dsp_programs,sdk_libraries,os_build,engine_markers,status\n", csv);
    survey_mode = 1;
    {
        snprintf(dsp_dump_dir, sizeof dsp_dump_dir, "%s", out);
        char *sl = strrchr(dsp_dump_dir, '/'), *bs = strrchr(dsp_dump_dir, '\\');
        if (bs > sl) sl = bs;
        if (sl) strcpy(sl + 1, "dsp"); else strcpy(dsp_dump_dir, "dsp");
#ifdef _WIN32
        CreateDirectoryA(dsp_dump_dir, NULL);
#else
        mkdir(dsp_dump_dir, 0777);
#endif
    }
    survey_dir(dir, 0);
    survey_mode = 0;
    fclose(csv);
    printf("\nsurvey: %d discs (%d unreadable) -> %s\n  standard sound program (AX, emulated): %d\n"
           "  other sound program (not emulated):   %d\n  REL modules (not supported):          %d\n"
           "  boot an ELF executable (like Nightfire): %d\n", n_disc, n_fail, out, n_ax, n_custom, n_rel, n_elf);
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 3) {
        fprintf(stderr, "usage: gciso info|list <disc.iso>\n       gciso extract <disc.iso> <outdir>\n"
                        "       gciso survey <folder> [out.csv]   (every .iso/.gcm below folder: SDK libraries, sound, REL, engines)\n"
                        "       gciso dsp <file.dol|.elf|any>      (DSP programs inside a plain file, named by Dolphin's ucode hash)\n"
                        "       gciso file <disc.iso> <path> <out>  (one file, e.g. opening.bnr for the library's banner)\n"
                        "GameCube disc reader (.iso/.gcm): extracts sys/ + files/ + manifest.txt (CRC-32 per file)\n");
        return 2;
    }
    crc_init();
    if (!strcmp(argv[1], "survey"))
        return survey(argv[2], argc >= 4 ? argv[3] : "survey.csv");
    if (!strcmp(argv[1], "dsp")) {
        FILE *f = fopen(argv[2], "rb");
        if (!f) die("cannot open file");
        fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
        uint8_t *b = malloc(n > 0 ? n : 1);
        if (!b || fread(b, 1, n, f) != (size_t)n) die("read failed");
        fclose(f);
        dsps[0] = 0; dsp_verbose = 1; scan_dsp(b, n);
        printf("%s\n", dsps[0] ? dsps : "(no DSP program found)");
        free(b);
        return 0;
    }
    load(argv[2]);
    char t[0x400]; title(t, sizeof t);
    if (!strcmp(argv[1], "info")) {
        uint64_t c[2] = {0, 0}; walk(count_fn, c);
        printf("game id   %.6s\ntitle     %s\ndisc      %u, version %u\ndol       offset 0x%08x size %u\n"
               "apploader size %u\nfst       offset 0x%08x size %u, %u entries\nfiles     %llu (%.1f MB)\n",
               (const char *)hdr, t, hdr[6] + 1, hdr[7], dol_off, dol_size, app_size, be32(hdr + 0x424), fst_size, n_ent,
               (unsigned long long)c[0], c[1] / 1048576.0);
        return 0;
    }
    if (!strcmp(argv[1], "list")) { walk(list_fn, NULL); return 0; }
    if (!strcmp(argv[1], "file") && argc >= 5) {
        struct { const char *want; uint32_t o, s; int found; } f = {argv[3], 0, 0, 0};
        walk(find_fn, &f);
        if (!f.found) { fprintf(stderr, "gciso: %s not on the disc\n", argv[3]); return 1; }
        copy_out(f.o, f.s, argv[4]);
        printf("gciso: %s (%u bytes) -> %s\n", argv[3], f.s, argv[4]);
        return 0;
    }
    if (!strcmp(argv[1], "extract") && argc >= 4) {
        XCtx x = {argv[3], NULL, 0, 0};
        char p[4600];
        snprintf(p, sizeof p, "%s/sys/x", argv[3]); mkdirs(p);
        snprintf(p, sizeof p, "%s/manifest.txt", argv[3]);
        x.man = fopen(p, "w");
        if (!x.man) die("cannot write manifest.txt");
        fprintf(x.man, "# gciso manifest: crc32 size path | game %.6s \"%s\" disc %u version %u\n", (const char *)hdr, t, hdr[6] + 1, hdr[7]);
        struct { const char *name; uint64_t off; uint32_t size; } sys[] = {
            {"boot.bin", 0, 0x440}, {"bi2.bin", 0x440, 0x2000}, {"apploader.img", 0x2440, app_size},
            {"main.dol", dol_off, dol_size}, {"fst.bin", be32(hdr + 0x424), fst_size}};
        for (int i = 0; i < 5; i++) {
            snprintf(p, sizeof p, "%s/sys/%s", argv[3], sys[i].name);
            uint32_t crc = copy_out(sys[i].off, sys[i].size, p);
            fprintf(x.man, "%08x %10u sys/%s\n", crc, sys[i].size, sys[i].name);
        }
        walk(extract_fn, &x);
        fclose(x.man);
        printf("gciso: %.6s \"%s\": %llu files, %.1f MB -> %s (manifest.txt)\n", (const char *)hdr, t,
               (unsigned long long)x.files, x.bytes / 1048576.0, argv[3]);
        return 0;
    }
    fprintf(stderr, "gciso: unknown command %s\n", argv[1]);
    return 2;
}
