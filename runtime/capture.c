


#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

extern u32 g_cp[256], g_bp[256], g_xf[0x1100];
size_t render_state_size(void);
void render_save_state(void *buf);

static int want = -1, frames, recording;
static long list_f[64]; static int n_list, i_list;
static u8 *cmds, *start_state;
static size_t ncmd, capcmd;
static u32 s_cp[256], s_bp[256], s_xf[0x1100];

void capture_bytes(const u8 *p, u32 n) {
    if (!recording) return;
    if (ncmd + n > capcmd) { capcmd = (ncmd + n) * 2; cmds = realloc(cmds, capcmd); }
    memcpy(cmds + ncmd, p, n); ncmd += n;
}

void capture_frame_boundary(void) {


    static long want_field = -2; static char anchor[64]; static long after;
    if (want_field == -2) {
        const char *e = getenv("CAPTURE_FIELD"); want_field = -1;


        const char *l = getenv("CAPTURE_FIELDS");
        for (const char *q = l; q && *q && n_list < 64; ) {
            list_f[n_list++] = atol(q);
            while (*q && *q != ',') q++;
            if (*q == ',') q++;
        }
        if (n_list) { e = NULL; want_field = list_f[0]; }
        if (e && strchr(e, '+')) { snprintf(anchor, sizeof anchor, "%.*s", (int)(strchr(e, '+') - e), e); after = atol(strchr(e, '+') + 1); }
        else if (e) want_field = atol(e);
    }
    if (anchor[0] && want_field < 0) {
        long pad_anchor_field(const char *name); long f = pad_anchor_field(anchor);
        if (f >= 0) want_field = f + after;
        else { frames++; return; }
    }
    if (want < 0) { const char *e = getenv("CAPTURE_FRAME"); want = e ? atoi(e) : 0; }
    if (want_field >= 0 && !want) {
        extern unsigned g_vi_fields;
        if (g_vi_fields >= (unsigned)want_field) want = frames + 2;
        else { frames++; return; }
    }
    if (!want) return;
    frames++;
    if (frames == want - 1 || (want == 1 && frames == 0)) {   }
    if (frames == want - 1) {
        recording = 1; ncmd = 0;
        memcpy(s_cp, g_cp, sizeof s_cp); memcpy(s_bp, g_bp, sizeof s_bp); memcpy(s_xf, g_xf, sizeof s_xf);
        start_state = malloc(render_state_size()); render_save_state(start_state);
        return;
    }
    if (frames == want && recording) {
        recording = 0;
        const char *path = getenv("CAPTURE_FILE") ? getenv("CAPTURE_FILE") : "capture.gxc";
        char lp[1100];
        if (n_list) { snprintf(lp, sizeof lp, "%s_%ld.gxc", path, list_f[i_list]); path = lp; }
        FILE *f = fopen(path, "wb");
        u32 hdr[4] = {0x47584331  , (u32)render_state_size(), MEM1_SIZE, (u32)ncmd};
        fwrite(hdr, sizeof hdr, 1, f);
        fwrite(s_cp, sizeof s_cp, 1, f); fwrite(s_bp, sizeof s_bp, 1, f); fwrite(s_xf, sizeof s_xf, 1, f);
        fwrite(start_state, render_state_size(), 1, f);
        fwrite(g_mem, MEM1_SIZE, 1, f);
        fwrite(cmds, 1, ncmd, f);
        fclose(f);
        fprintf(stderr, "[capture] frame %d: %zu command bytes -> %s\n", want, ncmd, path);
        if (n_list && ++i_list < n_list) {
            free(start_state); start_state = NULL;
            want_field = list_f[i_list]; want = 0;
            return;
        }
        if (getenv("CAPTURE_EXIT")) { extern void stats_print(void); stats_print(); _exit(0); }
    }
}
int capture_active(void) { return recording; }
