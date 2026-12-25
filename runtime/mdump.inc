



















static volatile int md_arm_req;
static int md_on;
static long md_want_field = -2;
static float md_eye[MAXV][3];
typedef struct { u32 addr, w, h, fmt, tl; } MdTex;
static MdTex md_tex[1024];
static int md_ntex;
static u8 *md_tb, *md_rb; static size_t md_tn, md_tcap, md_rn, md_rcap;
static u32 md_ntri, md_draws, md_cur_draw, md_d2;
typedef struct { float p[4]; u32 n; } MdProj;
static MdProj md_proj[64]; static int md_nproj;
static u32 *md_dproj; static size_t md_ndp, md_dpcap;
static int md_cur_tex, md_cur_coord;




#define MDMAT_N 394
static u32 *md_mats; static size_t md_matn, md_matcap;
static u64 *md_mhash; static size_t md_mhn, md_mhcap;
static u32 *md_drec; static size_t md_drn, md_drcap;
static u32 *md_2dl; static size_t md_2dn, md_2dcap;
static u8 *md_cpy; static size_t md_cpn, md_cpcap;

static void md_put(u8 **b, size_t *n, size_t *cap, const void *p, size_t k) {
    if (*n + k > *cap) { size_t c = (*n + k) * 2 + 4096; u8 *q = realloc(*b, c); if (!q) return; *b = q; *cap = c; }
    memcpy(*b + *n, p, k); *n += k;
}


void mdump_efb_copy(int clear) { if (!md_on) return; u8 c = (u8)(clear != 0); md_put(&md_cpy, &md_cpn, &md_cpcap, &c, 1); }
void mdump_arm(void) { md_arm_req = 1; }
static int md_hold;
void mdump_start_now(void) { md_on = 1; md_hold = 1; }
int mdump_active(void) { return md_on; }
static int md_texture_map(int map);



static int md_texture(void) {
    int ntev = (int)((g_bp[0x00] >> 10) & 0xF) + 1;
    for (int st = 0; st < ntev; st++) {
        u32 tref = (g_bp[0x28 + (st >> 1)] >> ((st & 1) * 12)) & 0xFFF;
        if (!((tref >> 6) & 1)) continue;
        int t = md_texture_map((int)(tref & 7));
        if (t >= 0) { md_cur_coord = (int)((tref >> 3) & 7); return t; }
    }
    md_cur_coord = (int)((g_bp[0x28] >> 3) & 7);
    return -1;
}
static int md_texture_map(int map) {
    int o = tex_reg_ofs[map];
    if ((g_bp[0x8C + o] >> 21) & 1) return -1;
    u32 img0 = g_bp[0x88 + o], img3 = g_bp[0x94 + o], tl = g_bp[0x98 + o];
    u32 w = (img0 & 0x3FF) + 1, h = ((img0 >> 10) & 0x3FF) + 1, fmt = (img0 >> 20) & 0xF, addr = gx_ram_addr(img3);
    u32 tlut_addr = (tl & 0x3FF) << 9; int tlut_fmt = (tl >> 10) & 3, ci = fmt >= 8 && fmt <= 10;
    for (int i = 0; i < md_ntex; i++)
        if (md_tex[i].addr == addr && md_tex[i].w == w && md_tex[i].h == h && md_tex[i].fmt == fmt && (!ci || md_tex[i].tl == tl)) return i;
    if (md_ntex >= (int)(sizeof md_tex / sizeof *md_tex) || (addr & 0x01FFFFFFu) + tex_src_bytes((int)w, (int)h, (int)fmt) > 0x01800000u) return -1;


    const TexEnt *tx = T.samp[map].tx; u8 *rgba = NULL;
    if (tx && tx->w == (int)w && tx->h == (int)h && tx->rgba) { rgba = malloc((size_t)w * h * 4); if (rgba) memcpy(rgba, tx->rgba, (size_t)w * h * 4); }
    else if (tx && gpu && !vkr && tx->gl && tx->w == (int)w && tx->h == (int)h && !tx->rgba && (rgba = malloc((size_t)w * h * 4))) {
        gpu_invalidate_state();
        glBindFramebuffer(GL_FRAMEBUFFER, gcopy_fbo);
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tx->gl, 0);
        glReadPixels(0, 0, (int)w, (int)h, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
        glBindFramebuffer(GL_FRAMEBUFFER, gpu_fbo); gs_valid = 0;
    }
    if (!rgba) rgba = decode_texture(addr, (int)w, (int)h, (int)fmt, tlut_addr, tlut_fmt);
    if (!rgba) return -1;
    unsigned long long kt = 0, kl = 0;
    u32 a = tlut_addr & 0xFFFFF; int n = ci ? (fmt == 8 ? 32 : fmt == 9 ? 512 : 32768) : 0;
    if (a + (u32)n > sizeof tmem) n = (int)(sizeof tmem - a);
    int hdtex_is_copy(u32 addr);
    if (!hdtex_is_copy(addr)) hdtex_key(addr, (int)w, (int)h, (int)fmt, ci ? tmem + a : 0, n, &kt, &kl);
    u32 m0 = g_bp[0x80 + o], hd[4] = {w, h, fmt, (m0 & 3) | ((m0 >> 2) & 3) << 2};
    md_put(&md_tb, &md_tn, &md_tcap, hd, sizeof hd); md_put(&md_tb, &md_tn, &md_tcap, &kt, 8); md_put(&md_tb, &md_tn, &md_tcap, &kl, 8);
    md_put(&md_tb, &md_tn, &md_tcap, rgba, (size_t)w * h * 4);
    free(rgba);
    md_tex[md_ntex] = (MdTex){addr, w, h, fmt, tl};
    return md_ntex++;
}

static int md_draw_begin(void) {
    if (!md_on) return 0;
    if (g_xf[0x1026] != 0) { md_d2++; u32 dn = (u32)dl_idx + 1; md_put((u8 **)&md_2dl, &md_2dn, &md_2dcap, &dn, 4); return 0; }
    md_cur_draw = md_draws++;
    {   float p[4]; for (int k = 0; k < 4; k++) memcpy(&p[k], &g_xf[0x1020 + k], 4);
        int j = 0; while (j < md_nproj && memcmp(md_proj[j].p, p, sizeof p)) j++;
        if (j == md_nproj && md_nproj < 64) { memcpy(md_proj[j].p, p, sizeof p); md_proj[j].n = 0; md_nproj++; }
        if (j < md_nproj) md_proj[j].n++;
        u32 pj = (u32)j; md_put((u8 **)&md_dproj, &md_ndp, &md_dpcap, &pj, 4); }
    md_cur_tex = -1; md_cur_coord = 0;
    return 1;
}

static void gpu_prim_state(void);
static void md_draw_state(void) {
    if (!md_on) return;
    if (gpu) gpu_prim_state(); else { bind_textures(); tri_setup(); }
    GState g; gstate_build(&g);
    md_cur_tex = md_texture();
    u32 m[MDMAT_N]; int n = 0;
    #define MW(x) (m[n++] = (u32)(x))
    #define MA(a, k) do { for (int i_ = 0; i_ < (k); i_++) MW((a)[i_]); } while (0)
    #define MF(a, k) do { for (int i_ = 0; i_ < (k); i_++) { u32 w_; memcpy(&w_, &(a)[i_], 4); MW(w_); } } while (0)
    MW(g.nst); MA(g.s0, 64); MA(g.s1, 64); MA(g.kon, 64); MA(g.creg, 16); MA(g.at, 4); MA(g.f0, 4); MF(g.f1, 2); MA(g.fc, 4); MA(g.zt, 4);
    MA(g.ind, 4); MA(g.iref, 16); MA(g.imtx, 24); MA(g.isz, 16); MA(g.tsz, 16); MF(g.tscl, 32); MF(g.fr, 4); MF(g.fk, 11);
    MW(g.dal); MW(g.cull); MW(g.zen); MW(g.zfunc); MW(g.zwrite); MW(g.blend); MW(g.bsub); MW(g.sf); MW(g.df); MW(g.cupd); MW(g.aupd); MW(g.lop);
    MF(g.vp, 4); MF(g.zr, 2);
    { float pz[2]; memcpy(&pz[0], &g_xf[0x1024], 4); memcpy(&pz[1], &g_xf[0x1025], 4); MF(pz, 2); }
    int used[8] = {0};
    for (int st = 0; st < g.nst && st < 16; st++) if ((g.s0[st * 4 + 2] >> 6) & 1) used[g.s0[st * 4 + 2] & 7] = 1;
    if (g.ind[0]) for (int i = 0; i < g.ind[1] && i < 4; i++) used[g.iref[i * 4] & 7] = 1;
    for (int k = 0; k < 8; k++) MW(used[k] ? md_texture_map(k) : -1);
    for (int k = 0; k < 8; k++) MW(g_bp[0x80 + tex_reg_ofs[k]]);
    for (int k = 0; k < 8; k++) MW(g_bp[0x84 + tex_reg_ofs[k]]);
    #undef MW
    #undef MA
    #undef MF
    if (n != MDMAT_N) { fprintf(stderr, "[modeldump] material has %d words, not %d\n", n, MDMAT_N); return; }
    u64 h = 1469598103934665603ull; for (int i = 0; i < MDMAT_N; i++) h = (h ^ m[i]) * 1099511628211ull;
    u32 mi = 0, nm = (u32)(md_matn / (MDMAT_N * 4));
    while (mi < nm && (md_mhash[mi] != h || memcmp(md_mats + (size_t)mi * MDMAT_N, m, sizeof m))) mi++;
    if (mi == nm) { md_put((u8 **)&md_mats, &md_matn, &md_matcap, m, sizeof m); md_put((u8 **)&md_mhash, &md_mhn, &md_mhcap, &h, 8); }
    u32 rec[4] = {mi, (u32)md_cur_coord, (u32)dl_idx + 1, (u32)md_cpn};
    md_put((u8 **)&md_drec, &md_drn, &md_drcap, rec, sizeof rec);
}

#define MD_VF 39
static void md_tri(const CVtx *a, const CVtx *b, const CVtx *c, u32 ia, u32 ib, u32 ic) {
    if (ia >= MAXV || ib >= MAXV || ic >= MAXV) return;
    struct { int32_t t; u32 d; float v[3 * MD_VF]; } r;
    const CVtx *cv3[3] = {a, b, c}; const u32 ix[3] = {ia, ib, ic};
    r.t = md_cur_tex; r.d = md_cur_draw;
    for (int k = 0; k < 3; k++) {
        float *o = r.v + MD_VF * k; const CVtx *v = cv3[k];
        memcpy(o, md_eye[ix[k]], 12); memcpy(o + 3, v->c, 16); memcpy(o + 7, v->col[0], 16); memcpy(o + 11, v->col[1], 16);
        memcpy(o + 15, v->tc, 96);
    }
    md_put(&md_rb, &md_rn, &md_rcap, &r, sizeof r); md_ntri++;
}
static void md_write(void) {
    const char *path = getenv("MODELDUMP_FILE") ? getenv("MODELDUMP_FILE") : "model.smdl";
    FILE *f = fopen(path, "wb");
    if (f) {
        u32 hd[4] = {0x4C444D53  , 3, (u32)md_ntex, md_ntri};
        fwrite(hd, sizeof hd, 1, f);
        u32 vw[3] = {md_draws, md_d2, (u32)md_nproj}; fwrite(vw, sizeof vw, 1, f);
        for (int j = 0; j < md_nproj; j++) { fwrite(md_proj[j].p, 4, 4, f); fwrite(&md_proj[j].n, 4, 1, f); }
        u32 nd = (u32)(md_ndp / 4); fwrite(&nd, 4, 1, f); if (md_ndp) fwrite(md_dproj, 1, md_ndp, f);

        u32 mh[2] = {(u32)(md_matn / (MDMAT_N * 4)), MDMAT_N}; fwrite(mh, sizeof mh, 1, f); if (md_matn) fwrite(md_mats, 1, md_matn, f);
        u32 nr = (u32)(md_drn / 16); fwrite(&nr, 4, 1, f); if (md_drn) fwrite(md_drec, 1, md_drn, f);
        u32 n2 = (u32)(md_2dn / 4); fwrite(&n2, 4, 1, f); if (md_2dn) fwrite(md_2dl, 1, md_2dn, f);
        u32 nc = (u32)md_cpn; fwrite(&nc, 4, 1, f); if (md_cpn) fwrite(md_cpy, 1, md_cpn, f);
        if (md_tn) fwrite(md_tb, 1, md_tn, f); if (md_rn) fwrite(md_rb, 1, md_rn, f); fclose(f);
    }
    fprintf(stderr, "[modeldump] %u triangle(s) from %u 3D draw(s) (%u 2D), %d texture(s), %d camera(s) -> %s%s\n", md_ntri, md_draws, md_d2, md_ntex, md_nproj, path, f ? "" : " (cannot write)");
    free(md_tb); free(md_rb); free(md_dproj); md_tb = md_rb = 0; md_dproj = 0; md_tn = md_tcap = md_rn = md_rcap = md_ndp = md_dpcap = 0;
    free(md_mats); free(md_drec); free(md_2dl); free(md_mhash); free(md_cpy); md_cpy = 0; md_cpn = md_cpcap = 0; md_mats = md_drec = md_2dl = 0; md_mhash = 0; md_matn = md_matcap = md_drn = md_drcap = md_2dn = md_2dcap = md_mhn = md_mhcap = 0;
    md_ntex = 0; md_ntri = md_draws = md_d2 = 0; md_nproj = 0;
    if (getenv("MODELDUMP_EXIT")) { extern void stats_print(void); stats_print(); _exit(0); }
}

void mdump_frame_boundary(void) {
    if (md_hold) return;
    if (md_on) { md_on = 0; md_write(); }
    if (md_want_field == -2) { const char *e = getenv("MODELDUMP_FIELD"); md_want_field = e ? atol(e) : -1; }
    if (md_want_field >= 0) { extern unsigned g_vi_fields; if (g_vi_fields >= (unsigned)md_want_field) { md_want_field = -1; md_arm_req = 1; } }
    if (md_arm_req) { md_arm_req = 0; md_on = 1; }
}
void mdump_finish(void) { if (md_on) { md_on = 0; md_hold = 0; md_write(); } }
