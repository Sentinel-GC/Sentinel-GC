






















#ifdef SENTINEL_VK
#ifndef _WIN32
#include <dlfcn.h>
#endif
static VkcBuffer vc_arena, vc_inst; static void vc_vk_init(void);
#define VR_UBO_MAX 4096
#define VR_TEX_MAX 16384
static VkcImage vr_color, vr_depth, vr_xc, vr_dummy, vr_pause;
static VkRenderPass vr_rp;
static VkFramebuffer vr_fb;
static VkDescriptorSetLayout vr_dsl;
static VkPipelineLayout vr_pl, vr_cpl;
static VkShaderModule vr_vs, vr_fs[3], vr_cvs, vr_cfs;



#define VR_NF 2
typedef struct { VkFence fence; int busy; unsigned long long serial; VkCommandBuffer cb, ucb; VkDescriptorPool pool;
                 VkcBuffer vb, ib, ub, up; u32 upos; VkQueryPool qp; int timed; } VrSlot;
static VkPipelineCache vr_pcache; static double vr_ts_ns;
static VrSlot vr_slot[VR_NF]; static int vr_cur;
static unsigned long long vr_sub, vr_done;
#define vr_dpool vr_slot[vr_cur].pool
#define vr_vb vr_slot[vr_cur].vb
#define vr_ib vr_slot[vr_cur].ib
#define vr_ub vr_slot[vr_cur].ub
static VkcBuffer vr_xb, vr_stage;
static u32 vr_vpos, vr_ipos, vr_upos, vr_sets;
#define VR_DC 64
static struct { VkImageView v[8]; VkSampler s[8]; VkDescriptorSet set; } vr_dc[VR_DC];
static VkCommandBuffer vr_vbib_cb;
static int vr_dcn; static unsigned vr_dcr; unsigned long long g_vk_set_reuse, g_vk_set_made;


static double perf_now(void);
double g_vk_t_pipe, g_vk_t_set, g_vk_t_draw; unsigned long long g_vk_t_n;
double g_vk_t_wait, g_vk_t_newtex, g_vk_t_newimg, g_vk_t_apply; unsigned long long g_vk_n_newtex, g_vk_n_apply;
static int vr_direct = -1; static int vr_direct_want(void); static int vr_small_streams(void); static void vr_vtx_aim(void);
unsigned long long g_vk_vtx_inplace, g_vk_vtx_copied, g_vk_vtx_carried;
static VkCommandBuffer vr_cb;
unsigned long long g_vk_waits, g_vk_frames, g_vk_upload_sync;
static int vr_in_rp, vr_W, vr_H, vr_dual_warned, vr_aniso;
int tex_aniso_level(void);
static VkSampler vr_samp[256];
#define VR_PIPES 16384
static struct { u32 key; VkShaderModule fs; VkPipeline p; int pend; } vr_pipes[VR_PIPES]; static int vr_npipes;
static VkPipeline vr_cpipes[8];
static struct { VkcImage im; int live; VkFramebuffer fb; } *vr_tex; static int vr_ntex;
static struct { unsigned id; unsigned long long after; } vr_freeq[VR_TEX_MAX]; static int vr_nfree;
static VkImageView vr_views[8]; static VkSampler vr_samps[8];
static GState vr_g; static int vr_g_dirty = 1, vr_ubo_valid; static u32 vr_ubo_off; static const void *vr_ubo_sp;
static VkDescriptorSet vr_set; static int vr_set_valid; static VkImageView vr_set_views[8]; static VkSampler vr_set_samps[8];
static VkPipeline vr_bound_pipe;

enum { VU_VP, VU_ZR, VU_EFB, VU_NST, VU_S0, VU_S1, VU_KON, VU_CREG, VU_ATEST, VU_FOG0, VU_FOG1, VU_FOGC, VU_ZTEX, VU_FOGR,
       VU_FOGK, VU_ZFRZ, VU_DALPHA, VU_IND, VU_IREF, VU_IMTX, VU_ISZ, VU_TSZ, VU_TSCL, VU_N };
static const char *const vr_uname[VU_N] = {"u_vp", "u_zr", "u_efb", "u_nst", "u_s0", "u_s1", "u_kon", "u_creg", "u_atest", "u_fog0",
    "u_fog1", "u_fogc", "u_ztex", "u_fogr", "u_fogk", "u_zfrz", "u_dalpha", "u_ind", "u_iref", "u_imtx", "u_isz", "u_tsz", "u_tscl"};
static int vr_uoff[VU_N], vr_ustr[VU_N]; static u32 vr_ubo_size, vr_ubo_step;
static int vr_b_tex = -1, vr_b_xf = -1, vr_b_ubo = -1;
static char *vr_vs_text;

int vkglsl_compile(const char *, const char *, unsigned **, size_t *, unsigned **, size_t *, char *, size_t);
static void vkr_read(VkcImage *im, int x, int gy, int w, int h, void *out);

static void vr_die(const char *what) { fprintf(stderr, "[vk] %s\n", what); exit(1); }
static _Atomic int vr_pcache_dirty;
static pthread_mutex_t vr_pcache_mx = PTHREAD_MUTEX_INITIALIZER;
unsigned long long g_vk_pcache_saves;


static void vr_pcache_save(void) {
    if (!vr_pcache || !atomic_load(&vr_pcache_dirty) || !g_vk.dev) return;
    pthread_mutex_lock(&vr_pcache_mx);
    atomic_store(&vr_pcache_dirty, 0);
    size_t n = 0; void *d = NULL;
    if (vkGetPipelineCacheData(g_vk.dev, vr_pcache, &n, NULL) == VK_SUCCESS && n && (d = malloc(n)) &&
        vkGetPipelineCacheData(g_vk.dev, vr_pcache, &n, d) == VK_SUCCESS) {
        FILE *f = fopen("vkpipelines.bin.tmp", "wb");
        if (f) { int ok = fwrite(d, 1, n, f) == n; fclose(f); if (ok) { remove("vkpipelines.bin"); rename("vkpipelines.bin.tmp", "vkpipelines.bin"); g_vk_pcache_saves++; } }
    }
    free(d);
    pthread_mutex_unlock(&vr_pcache_mx);
}

static int vr_no_context(int on) { (void)on; return 0; }
#ifndef _WIN32
int vkr_create_headless(void) {
    void *h = dlopen("libvulkan.so.1", RTLD_NOW);
    if (!h) { fprintf(stderr, "[vk] libvulkan.so.1 not found\n"); return -1; }
    PFN_vkGetInstanceProcAddr gip = (PFN_vkGetInstanceProcAddr)dlsym(h, "vkGetInstanceProcAddr");
    if (!gip || vkc_init(gip, NULL, 0)) return -1;
    vkr = 1;
    g_gl_make_current = vr_no_context;
    return 0;
}
#else
int vkr_create_headless(void) { return -1; }
#endif



static VkCommandBuffer vr_cmd(void) {
    if (!vr_cb) {
        vr_cb = vkc_begin();
        VrSlot *S = &vr_slot[vr_cur];
        if (S->qp && !S->timed) { vkCmdResetQueryPool(vr_cb, S->qp, 0, 2); vkCmdWriteTimestamp(vr_cb, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, S->qp, 0); S->timed = 1; }
    }
    return vr_cb;
}
static void vr_rp_end(void) { if (vr_in_rp) { vkCmdEndRenderPass(vr_cb); vr_in_rp = 0; } }
static void vr_rp_begin(void) {
    if (vr_in_rp) return;
    VkCommandBuffer cb = vr_cmd();
    vkc_transition(cb, &vr_color, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
    vkc_transition(cb, &vr_depth, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL);
    VkRenderPassBeginInfo bi = {VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, NULL, vr_rp, vr_fb, {{0, 0}, {(uint32_t)vr_W, (uint32_t)vr_H}}, 0, NULL};
    vkCmdBeginRenderPass(cb, &bi, VK_SUBPASS_CONTENTS_INLINE);
    vr_in_rp = 1; vr_bound_pipe = VK_NULL_HANDLE; vr_set_valid = 0;
    VkViewport vp = {0, 0, (float)vr_W, (float)vr_H, 0, 1};
    vkCmdSetViewport(cb, 0, 1, &vp);
}
static void vr_frees(void) {
    int keep = 0;
    for (int i = 0; i < vr_nfree; i++) {
        unsigned id = vr_freeq[i].id;
        if (!id || (int)id > vr_ntex || !vr_tex[id - 1].live) continue;
        int named = 0; for (int m = 0; m < 8; m++) named |= vr_views[m] == vr_tex[id - 1].im.view;
        if (named || vr_freeq[i].after > vr_done) { vr_freeq[keep++] = vr_freeq[i]; continue; }
        if (vr_tex[id - 1].fb) { vkDestroyFramebuffer(g_vk.dev, vr_tex[id - 1].fb, NULL); vr_tex[id - 1].fb = VK_NULL_HANDLE; }
        vkc_image_free(&vr_tex[id - 1].im); vr_tex[id - 1].live = 0;
    }
    vr_nfree = keep;
}






#define VR_PARTS 16
static struct { VkFence f; VkCommandBuffer cb, ucb; unsigned long long serial; int slot, used; } vr_part[VR_PARTS];
static int vr_nowait = -1; unsigned long long g_vk_parts, g_vk_parts_full;
static void vr_parts_retire(int slot, int wait) {
    for (int i = 0; i < VR_PARTS; i++) {
        if (!vr_part[i].used || vr_part[i].slot != slot) continue;
        if (!vkc_fence_done(vr_part[i].f)) { if (!wait) continue; g_vk_waits++; vkc_fence_wait(vr_part[i].f); }
        vkc_fence_reset(vr_part[i].f);
        if (vr_part[i].cb) vkFreeCommandBuffers(g_vk.dev, g_vk.pool, 1, &vr_part[i].cb);
        if (vr_part[i].ucb) vkFreeCommandBuffers(g_vk.dev, g_vk.pool, 1, &vr_part[i].ucb);
        vr_part[i].cb = vr_part[i].ucb = VK_NULL_HANDLE; vr_part[i].used = 0;
    }
}
static int vr_part_pending(unsigned long long ser) {
    for (int i = 0; i < VR_PARTS; i++)
        if (vr_part[i].used && vr_part[i].serial <= ser && !vkc_fence_done(vr_part[i].f)) return 1;
    return 0;
}
static void vr_part_wait(unsigned long long ser) {
    for (int i = 0; i < VR_PARTS; i++)
        if (vr_part[i].used && vr_part[i].serial <= ser && !vkc_fence_done(vr_part[i].f))
            { g_vk_waits++; vkc_fence_wait(vr_part[i].f); }
}
static void vr_submit(int all, VkSemaphore wait, VkSemaphore sig);

static int vr_submit_part(void) {
    VrSlot *S = &vr_slot[vr_cur];
    if (!vr_cb && !S->ucb) return 1;
    int i = 0; while (i < VR_PARTS && vr_part[i].used) i++;
    if (i == VR_PARTS) { vr_parts_retire(vr_cur, 0); for (int k = 0; k < VR_NF; k++) if (k != vr_cur) vr_parts_retire(k, 0);
                         i = 0; while (i < VR_PARTS && vr_part[i].used) i++; }
    if (i == VR_PARTS) { g_vk_parts_full++; return 0; }
    if (!vr_part[i].f) { VkFenceCreateInfo fi = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO, NULL, 0}; if (vkCreateFence(g_vk.dev, &fi, NULL, &vr_part[i].f) != VK_SUCCESS) return 0; }
    VkCommandBuffer cbs[2]; uint32_t n = 0;
    if (S->ucb) { vkEndCommandBuffer(S->ucb); cbs[n++] = S->ucb; }
    if (vr_cb) { vr_rp_end(); vkEndCommandBuffer(vr_cb); cbs[n++] = vr_cb; }
    VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, NULL, 0, NULL, NULL, n, cbs, 0, NULL};
    gpuprof_submitted();
    VkResult r = vkc_qsubmit(&si, vr_part[i].f);
    if (r != VK_SUCCESS) { fprintf(stderr, "[vk] submit failed (%d) - the graphics driver lost the device?\n", (int)r); exit(1); }
    vr_part[i].cb = vr_cb; vr_part[i].ucb = S->ucb; vr_part[i].serial = ++vr_sub; vr_part[i].slot = vr_cur; vr_part[i].used = 1;
    vr_cb = VK_NULL_HANDLE; S->ucb = VK_NULL_HANDLE;
    vr_bound_pipe = VK_NULL_HANDLE; vr_set_valid = 0; vr_ubo_valid = 0;
    vr_vbib_cb = VK_NULL_HANDLE;
    g_vk_parts++;
    return 1;
}
static int vkr_present_early_on(void); extern unsigned long long g_vk_early;
static int vr_nowait_on(void) { if (vr_nowait < 0) { const char *e = getenv("VK_COPY_NOWAIT"); vr_nowait = e && atoi(e) > 0; } return vr_nowait; }
static void vr_slot_wait(int k) {
    VrSlot *S = &vr_slot[k];
    if (!S->busy) { vr_parts_retire(k, 1); return; }
    if (!vkc_fence_done(S->fence)) { g_vk_waits++; double w0 = perf_now(); vkc_fence_wait(S->fence); g_vk_t_wait += perf_now() - w0; }
    vkc_fence_reset(S->fence);
    if (S->cb) vkFreeCommandBuffers(g_vk.dev, g_vk.pool, 1, &S->cb);
    if (S->ucb) vkFreeCommandBuffers(g_vk.dev, g_vk.pool, 1, &S->ucb);
    S->cb = S->ucb = VK_NULL_HANDLE; S->busy = 0;
    vkResetDescriptorPool(g_vk.dev, S->pool, 0); S->upos = 0;
    if (S->timed == 2) { uint64_t t[2];
        if (vkGetQueryPoolResults(g_vk.dev, S->qp, 0, 2, sizeof t, t, 8, VK_QUERY_RESULT_64_BIT) == VK_SUCCESS && t[1] > t[0])
            { g_gpu_time_ms += (double)(t[1] - t[0]) * vr_ts_ns / 1e6; as_gpu_sample((double)(t[1] - t[0]) * vr_ts_ns / 1e6, 0); } }
    S->timed = 0;
    vr_parts_retire(k, 1);
    if (S->serial > vr_done) vr_done = S->serial;
}


static void vr_submit(int all, VkSemaphore wait, VkSemaphore sig) {
    VrSlot *S = &vr_slot[vr_cur];
    const u8 *carry = vr_direct > 0 && gpu_nv && (u8 *)gpu_vbuf != (u8 *)gpu_vbuf_mem ? (const u8 *)gpu_vbuf : NULL;
    if (carry) render_vtx_resolve();
    if (vr_cb || S->ucb) {
        VkCommandBuffer cbs[2]; uint32_t n = 0;
        if (S->ucb) { vkEndCommandBuffer(S->ucb); cbs[n++] = S->ucb; }
        if (vr_cb) { vr_rp_end(); if (S->timed == 1) { vkCmdWriteTimestamp(vr_cb, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, S->qp, 1); S->timed = 2; }
                     vkEndCommandBuffer(vr_cb); cbs[n++] = vr_cb; }
        VkPipelineStageFlags ws = VK_PIPELINE_STAGE_TRANSFER_BIT;
        VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, NULL, wait ? 1u : 0u, &wait, &ws, n, cbs, sig ? 1u : 0u, &sig};
        gpuprof_submitted();
        VkResult r = vkc_qsubmit(&si, S->fence);
        if (r != VK_SUCCESS) { fprintf(stderr, "[vk] submit failed (%d) - the graphics driver lost the device?\n", (int)r); exit(1); }
        S->cb = vr_cb; S->busy = 1; S->serial = ++vr_sub; vr_cb = VK_NULL_HANDLE;
    } else if (wait || sig) {
        VkPipelineStageFlags ws = VK_PIPELINE_STAGE_TRANSFER_BIT;
        VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, NULL, wait ? 1u : 0u, &wait, &ws, 0, NULL, sig ? 1u : 0u, &sig};
        vkc_qsubmit(&si, S->fence); S->busy = 1; S->serial = ++vr_sub;
    }
    if (all) for (int k = 0; k < VR_NF; k++) vr_slot_wait(k);
    else { vr_cur = (vr_cur + 1) % VR_NF; vr_slot_wait(vr_cur); }
    vr_vpos = vr_ipos = vr_upos = 0; vr_ubo_valid = 0; vr_sets = 0; vr_set_valid = 0; vr_bound_pipe = VK_NULL_HANDLE;
    vr_dcn = 0;
    vr_vbib_cb = VK_NULL_HANDLE;
    vr_frees();
    if (vr_direct > 0) {
        if (carry) {
            memmove(vr_vb.map, carry, (size_t)gpu_nv * GPU_VW * 4); g_vk_vtx_carried++;
            gpu_vbuf = (u32 *)vr_vb.map;
            VkDeviceSize room = vr_vb.size / (GPU_VW * 4); gpu_vcap = room < GPU_VCAP ? (int)room : GPU_VCAP;
        } else vr_vtx_aim();
    }
}




static int vr_direct_want(void) { const char *e = getenv("VK_VTX_DIRECT"); return !e || atoi(e) > 0; }


static int vr_small_streams(void) { static int s = -1; if (s < 0) { const char *e = getenv("VK_TEST_SMALL_STREAMS"); s = e && atoi(e) > 0; } return s; }
static void vr_vtx_aim(void) {
    if (vr_direct < 0) vr_direct = vr_direct_want() && (vr_vb.flags & VK_MEMORY_PROPERTY_HOST_CACHED_BIT) && vr_vb.map ? 1 : 0;
    if (vr_direct <= 0 || gpu_nv) return;
    const u32 st = GPU_VW * 4;
    if (vr_vb.size - vr_vpos < (VkDeviceSize)MAXV * st) { vr_submit(0, VK_NULL_HANDLE, VK_NULL_HANDLE); return; }
    gpu_vbuf = (u32 *)((u8 *)vr_vb.map + vr_vpos);
    VkDeviceSize room = (vr_vb.size - vr_vpos) / st;
    gpu_vcap = room < GPU_VCAP ? (int)room : GPU_VCAP;
}
static void vr_submit_wait(void) { vr_submit(1, VK_NULL_HANDLE, VK_NULL_HANDLE); }

static VkShaderModule vr_module(const unsigned *spv, size_t words) {
    VkShaderModuleCreateInfo ci = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, NULL, 0, words * 4, spv};
    VkShaderModule m; if (vkCreateShaderModule(g_vk.dev, &ci, NULL, &m) != VK_SUCCESS) vr_die("shader module refused");
    return m;
}
static char *vr_replace(const char *src, const char *from, const char *to) {
    const char *q = strstr(src, from); if (!q) { fprintf(stderr, "[vk] shader text: '%s' not found\n", from); exit(1); }
    size_t a = (size_t)(q - src), lf = strlen(from), lt = strlen(to), n = strlen(src);
    char *o = malloc(n - lf + lt + 1); memcpy(o, src, a); memcpy(o + a, to, lt); memcpy(o + a + lt, q + lf, n - a - lf + 1);
    return o;
}

static const char *vr_clear_vs =
    "#version 330 core\n"
    "void main() { gl_Position = vec4(gl_VertexIndex == 1 ? 3.0 : -1.0, gl_VertexIndex == 2 ? 3.0 : -1.0, 0.0, 1.0); }\n";
static const char *vr_clear_fs =
    "#version 330 core\n"
    "layout(push_constant) uniform PC { vec4 c; float z; } pc;\n"
    "out vec4 o;\n"
    "void main() { o = pc.c; gl_FragDepth = pc.z; }\n";

static void vkr_init(void) {
    if (getenv("GPU_SCALE")) gpu_scale = !strcmp(getenv("GPU_SCALE"), "auto") ? as_start(1)
                                       : atoi(getenv("GPU_SCALE")) < 1 ? 1 : atoi(getenv("GPU_SCALE"));
    if (getenv("GPU_XFORM") && atoi(getenv("GPU_XFORM")) == 0) gpu_xform = 0;
    if (getenv("NOLIGHT")) gpu_xform = 0;
    gpu_persist = 0; gpu_ring = 1;
    gprog[0].dual = 0; gprog[1].dual = 1;
    { const char *e = getenv("XRING_SLOTS"); xring_slots = e && atoi(e) >= GPU_SCAP ? (u32)atoi(e) : 8192; }
    u32 maxb = g_vk.props.limits.maxStorageBufferRange;
    if ((u64)xring_slots * XSNAP * 4 > maxb) xring_slots = maxb / (XSNAP * 4);
    if (xring_slots < GPU_SCAP * 2) vr_die("this Vulkan driver's storage buffers are too small for the XF snapshots");
    vr_W = EFB_W * gpu_scale; vr_H = EFB_H * gpu_scale;



    char *v0 = vr_replace(gpu_vs, "d * 2.0 - cw, cw);", "d, cw);");
    char *v1 = vr_replace(v0, "uniform usamplerBuffer u_xf;", "layout(std430) readonly buffer XF { uint w[]; } u_xf;");
    char *v2 = vr_replace(v1, "texelFetch(u_xf, SB + i).r", "u_xf.w[SB + i]");
    char *vs = vr_replace(v2, "#version 330 core\n", "#version 430 core\n");
    free(v0); free(v1); free(v2);
    vc_vk_init();
    if (vc_on == 1 && !strstr(vs, "a_snap")) {
        char *b = vc_shader(vs);
        if (!b) { fprintf(stderr, "[vk] vertex cache: the vertex shader changed - off\n"); vc_on = 0; }
        else { free(vs); vs = b; }
    }
    {
        const char *e = getenv("GPU_NEARCLIP");
        if (!g_vk.feat.shaderClipDistance || (e && atoi(e) == 0)) {
            char *a = vr_replace(vs, "  gl_ClipDistance[0] = c.z + cw;\n", ""), *b = vr_replace(a, "out float gl_ClipDistance[1];\n", "");
            free(vs); free(a); vs = b;
            if (!g_vk.feat.shaderClipDistance) fprintf(stderr, "[vk] no clip distances on this graphics card: things behind the near plane may show (02 #452)\n");
        }
    }

    char *fsb = vr_replace(gpu_fs, "uniform sampler2D u_tex[8];", "layout(binding = 1) uniform sampler2D u_tex[8];");
    char *fs2 = vr_replace(fsb, "#version 330 core\n", "#version 420 core\n"), *fs1 = strdup(fs2);
    free(fsb);
    if (getenv("GPU_EDGE_NUDGE")) for (int k = 0; k < 2; k++) {
        char *q = strstr(k ? fs2 : fs1, "EDGE_NUDGE = 0.000000");
        if (q) { char num[16]; snprintf(num, sizeof num, "%8.6f", atof(getenv("GPU_EDGE_NUDGE"))); memcpy(q + 13, num, 8); }
    }
    { const char *cut[2] = {"layout(location = 0, index = 1) out vec4 o_src1;", "o_src1 = vec4(o_col.a);"};
      for (int k = 0; k < 2; k++) { char *q = strstr(fs1, cut[k]); if (!q) vr_die("shader variant line not found"); memset(q, ' ', strlen(cut[k])); } }
    SpvReflect rv, rf; char err[8192];
    for (int v = 0; v < 2; v++) {
        unsigned *a, *b; size_t na, nb;
        if (vkglsl_compile(vs, v ? fs2 : fs1, &a, &na, &b, &nb, err, sizeof err)) { fprintf(stderr, "[vk] shader error:\n%s\n", err); exit(1); }
        if (!v) { vr_vs = vr_module(a, na); spv_reflect(a, na, &rv); spv_reflect(b, nb, &rf); }
        vr_fs[v] = vr_module(b, nb);
        free(a); free(b);
    }
    if (!g_vk.dual_src) {
        char *f3 = vr_replace(fs1, "if (u_dalpha >= 0) o_col.a = float(u_dalpha) / 255.0;", ""); unsigned *a, *b; size_t na, nb;
        if (vkglsl_compile(vs, f3, &a, &na, &b, &nb, err, sizeof err)) { fprintf(stderr, "[vk] shader error:\n%s\n", err); exit(1); }
        vr_fs[2] = vr_module(b, nb); free(a); free(b); free(f3);
    }
    { unsigned *a, *b; size_t na, nb;
      if (vkglsl_compile(vr_clear_vs, vr_clear_fs, &a, &na, &b, &nb, err, sizeof err)) { fprintf(stderr, "[vk] clear shader error:\n%s\n", err); exit(1); }
      vr_cvs = vr_module(a, na); vr_cfs = vr_module(b, nb); free(a); free(b); }
    gpu_fs_base[0] = fs1; gpu_fs_base[1] = fs2; vr_vs_text = vs;
    for (int i = 0; i < VU_N; i++) {
        vr_uoff[i] = spv_uniform_offset(&rf, vr_uname[i]); vr_ustr[i] = spv_uniform_stride(&rf, vr_uname[i]);
        if (vr_uoff[i] < 0) { vr_uoff[i] = spv_uniform_offset(&rv, vr_uname[i]); vr_ustr[i] = spv_uniform_stride(&rv, vr_uname[i]); }
    }
    vr_ubo_size = rf.ubo_size > rv.ubo_size ? rf.ubo_size : rv.ubo_size;
    if (vr_ubo_size > VR_UBO_MAX) vr_die("uniform block too big");
    { u32 al = (u32)g_vk.props.limits.minUniformBufferOffsetAlignment; if (al < 16) al = 16; vr_ubo_step = (vr_ubo_size + al - 1) / al * al; }
    vr_b_ubo = rf.ubo_binding >= 0 ? rf.ubo_binding : rv.ubo_binding;
    vr_b_tex = spv_binding(&rf, "u_tex"); vr_b_xf = spv_binding(&rv, "u_xf");
    if (vr_b_ubo < 0 || vr_b_tex < 0 || vr_b_xf < 0) vr_die("shader resources not found in the SPIR-V");

    VkDescriptorSetLayoutBinding lb[3] = {
        {(uint32_t)vr_b_ubo, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, 1, VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT, NULL},
        {(uint32_t)vr_b_tex, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 8, VK_SHADER_STAGE_FRAGMENT_BIT, NULL},
        {(uint32_t)vr_b_xf, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_VERTEX_BIT, NULL}};
    VkDescriptorSetLayoutCreateInfo dl = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, NULL, 0, 3, lb};
    if (vkCreateDescriptorSetLayout(g_vk.dev, &dl, NULL, &vr_dsl) != VK_SUCCESS) vr_die("descriptor layout refused");
    VkPipelineLayoutCreateInfo pl = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, NULL, 0, 1, &vr_dsl, 0, NULL};
    if (vkCreatePipelineLayout(g_vk.dev, &pl, NULL, &vr_pl) != VK_SUCCESS) vr_die("pipeline layout refused");
    VkPushConstantRange pcr = {VK_SHADER_STAGE_FRAGMENT_BIT, 0, 32};
    VkPipelineLayoutCreateInfo cpl = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, NULL, 0, 0, NULL, 1, &pcr};
    if (vkCreatePipelineLayout(g_vk.dev, &cpl, NULL, &vr_cpl) != VK_SUCCESS) vr_die("pipeline layout refused");
    VkDescriptorPoolSize ps[3] = {{VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, 4096}, {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 8 * 4096},
                                  {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 4096}};
    VkDescriptorPoolCreateInfo dp = {VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, NULL, 0, 4096, 3, ps};
    for (int k = 0; k < VR_NF; k++) {
        if (vkCreateDescriptorPool(g_vk.dev, &dp, NULL, &vr_slot[k].pool) != VK_SUCCESS) vr_die("descriptor pool refused");
        VkFenceCreateInfo fci = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO, NULL, 0};
        if (vkCreateFence(g_vk.dev, &fci, NULL, &vr_slot[k].fence) != VK_SUCCESS) vr_die("fence refused");
        VkQueryPoolCreateInfo qi = {VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO, NULL, 0, VK_QUERY_TYPE_TIMESTAMP, 2, 0};
        if (g_vk.props.limits.timestampComputeAndGraphics && vkCreateQueryPool(g_vk.dev, &qi, NULL, &vr_slot[k].qp) != VK_SUCCESS) vr_slot[k].qp = VK_NULL_HANDLE;
    }
    vr_ts_ns = g_vk.props.limits.timestampPeriod;
    {
        FILE *f = fopen("vkpipelines.bin", "rb"); void *data = NULL; long n = 0;
        if (f) { fseek(f, 0, SEEK_END); n = ftell(f); rewind(f); if (n > 0 && (data = malloc((size_t)n)) && fread(data, 1, (size_t)n, f) != (size_t)n) { free(data); data = NULL; n = 0; } fclose(f); }
        VkPipelineCacheCreateInfo pc = {VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO, NULL, 0, data ? (size_t)n : 0, data};
        if (vkCreatePipelineCache(g_vk.dev, &pc, NULL, &vr_pcache) != VK_SUCCESS) {
            pc.initialDataSize = 0; pc.pInitialData = NULL; vkCreatePipelineCache(g_vk.dev, &pc, NULL, &vr_pcache); }
        free(data);
        atexit(vr_pcache_save);
    }

    if (vkc_image(&vr_color, vr_W, vr_H, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
                  VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT, VK_IMAGE_ASPECT_COLOR_BIT) ||
        vkc_image(&vr_depth, vr_W, vr_H, g_vk.depth_fmt, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
                  VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT, VK_IMAGE_ASPECT_DEPTH_BIT)) vr_die("EFB images refused");
    VkAttachmentDescription at[2] = {
        {0, VK_FORMAT_R8G8B8A8_UNORM, VK_SAMPLE_COUNT_1_BIT, VK_ATTACHMENT_LOAD_OP_LOAD, VK_ATTACHMENT_STORE_OP_STORE, VK_ATTACHMENT_LOAD_OP_DONT_CARE,
         VK_ATTACHMENT_STORE_OP_DONT_CARE, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL},
        {0, g_vk.depth_fmt, VK_SAMPLE_COUNT_1_BIT, VK_ATTACHMENT_LOAD_OP_LOAD, VK_ATTACHMENT_STORE_OP_STORE, VK_ATTACHMENT_LOAD_OP_DONT_CARE,
         VK_ATTACHMENT_STORE_OP_DONT_CARE, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL}};
    VkAttachmentReference cr = {0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL}, dr = {1, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL};
    VkSubpassDescription sp = {0, VK_PIPELINE_BIND_POINT_GRAPHICS, 0, NULL, 1, &cr, NULL, &dr, 0, NULL};
    VkRenderPassCreateInfo rp = {VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO, NULL, 0, 2, at, 1, &sp, 0, NULL};
    if (vkCreateRenderPass(g_vk.dev, &rp, NULL, &vr_rp) != VK_SUCCESS) vr_die("render pass refused");
    VkImageView views[2] = {vr_color.view, vr_depth.view};
    VkFramebufferCreateInfo fb = {VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO, NULL, 0, vr_rp, 2, views, (uint32_t)vr_W, (uint32_t)vr_H, 1};
    if (vkCreateFramebuffer(g_vk.dev, &fb, NULL, &vr_fb) != VK_SUCCESS) vr_die("framebuffer refused");

    VkMemoryPropertyFlags hv = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    for (int k = 0; k < VR_NF; k++)
        if (vkc_buffer(&vr_slot[k].vb, vr_small_streams() ? 10u << 20 : 48u << 20, VK_BUFFER_USAGE_VERTEX_BUFFER_BIT,
                       vr_direct_want() ? hv | VK_MEMORY_PROPERTY_HOST_CACHED_BIT : hv, hv) ||
            vkc_buffer(&vr_slot[k].ib, vr_small_streams() ? 2u << 20 : 12u << 20, VK_BUFFER_USAGE_INDEX_BUFFER_BIT, hv, hv) ||
            vkc_buffer(&vr_slot[k].ub, 8u << 20, VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT, hv, hv) ||
            vkc_buffer(&vr_slot[k].up, 32u << 20, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, hv, hv)) vr_die("buffers refused");
    if (
        vkc_buffer(&vr_xb, (VkDeviceSize)xring_slots * XSNAP * 4, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, hv, hv) ||
        vkc_buffer(&vr_stage, (VkDeviceSize)vr_W * vr_H * 4, VK_BUFFER_USAGE_TRANSFER_DST_BIT | VK_BUFFER_USAGE_TRANSFER_SRC_BIT,
                   VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_CACHED_BIT, hv)) vr_die("buffers refused");

    int an = tex_aniso_level(); float amax = g_vk.props.limits.maxSamplerAnisotropy;
    if (an && !g_vk.feat.samplerAnisotropy) { fprintf(stderr, "[vk] sharper textures at an angle: this device has no anisotropic filtering - off\n"); an = 0; }
    else if (an) fprintf(stderr, "[vk] sharper textures at an angle: anisotropic filtering %dx (device maximum %.0fx)\n", an, amax);
    vr_aniso = an;
    for (int k = 0; k < 256; k++) {
        static const VkSamplerAddressMode wm[4] = {VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, VK_SAMPLER_ADDRESS_MODE_REPEAT,
                                                   VK_SAMPLER_ADDRESS_MODE_MIRRORED_REPEAT, VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE};
        VkFilter f = (k >> 4) & 1 ? VK_FILTER_LINEAR : VK_FILTER_NEAREST;
        int ak = (k >> 7) & 1 && an;
        VkSamplerCreateInfo si = {VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO, NULL, 0, f, f, (k >> 6) & 1 ? VK_SAMPLER_MIPMAP_MODE_NEAREST : VK_SAMPLER_MIPMAP_MODE_LINEAR,
                                  wm[k & 3], wm[(k >> 2) & 3], VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, 0, ak ? VK_TRUE : VK_FALSE,
                                  ak ? (an < amax ? (float)an : amax) : 1, VK_FALSE, VK_COMPARE_OP_ALWAYS, 0, (k >> 5) & 1 ? 16.0f : 0.0f,
                                  VK_BORDER_COLOR_FLOAT_TRANSPARENT_BLACK, VK_FALSE};
        if (vkCreateSampler(g_vk.dev, &si, NULL, &vr_samp[k]) != VK_SUCCESS) vr_die("sampler refused");
    }

    {   VkCommandBuffer cb = vr_cmd();
        vkc_transition(cb, &vr_color, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL); vkc_transition(cb, &vr_depth, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
        VkClearColorValue c0 = {{0, 0, 0, 0}}; VkClearDepthStencilValue d1 = {1.0f, 0};
        VkImageSubresourceRange rc = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}, rd = {VK_IMAGE_ASPECT_DEPTH_BIT, 0, 1, 0, 1};
        vkCmdClearColorImage(cb, vr_color.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &c0, 1, &rc);
        vkCmdClearDepthStencilImage(cb, vr_depth.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &d1, 1, &rd);
        if (vkc_image(&vr_dummy, 1, 1, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT, VK_IMAGE_ASPECT_COLOR_BIT))
            vr_die("texture refused");
        vkc_transition(cb, &vr_dummy, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
        vkCmdClearColorImage(cb, vr_dummy.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &c0, 1, &rc);
        vkc_transition(cb, &vr_dummy, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
        vr_submit_wait(); }
    gpu_fbo = 0; xc_fbo = 0;
    if (!g_vk.dual_src) fprintf(stderr, "[vk] this device has no dual-source blending: blended constant-alpha draws are drawn twice (colour, then alpha)\n");
    fprintf(stderr, "[gl] GPU renderer ready (Vulkan), internal resolution %dx%d, vertex transform+lighting on the %s; "
            "uniform block %u bytes, %u XF snapshot slots\n", vr_W, vr_H, gpu_xform ? "GPU" : "CPU (GPU_XFORM=0)", vr_ubo_size, xring_slots);
}


static VkBlendFactor vr_bf(int f, int is_dst, int dual) {
    switch (f) {
    case 0: return VK_BLEND_FACTOR_ZERO; case 1: return VK_BLEND_FACTOR_ONE;
    case 2: return is_dst ? VK_BLEND_FACTOR_SRC_COLOR : VK_BLEND_FACTOR_DST_COLOR;
    case 3: return is_dst ? VK_BLEND_FACTOR_ONE_MINUS_SRC_COLOR : VK_BLEND_FACTOR_ONE_MINUS_DST_COLOR;
    case 4: return dual ? VK_BLEND_FACTOR_SRC1_ALPHA : VK_BLEND_FACTOR_SRC_ALPHA;
    case 5: return dual ? VK_BLEND_FACTOR_ONE_MINUS_SRC1_ALPHA : VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA;
    case 6: return VK_BLEND_FACTOR_DST_ALPHA; default: return VK_BLEND_FACTOR_ONE_MINUS_DST_ALPHA;
    }
}
static u32 vr_pipe_key(const GState *g, int dual, int pass) {
    return (u32)pass << 19 | (u32)(g->cull & 3) | (u32)g->zen << 2 | (u32)(g->zfunc & 7) << 3 | (u32)g->zwrite << 6 | (u32)g->blend << 7 | (u32)g->bsub << 8 |
           (u32)(g->sf & 7) << 9 | (u32)(g->df & 7) << 12 | (u32)(g->dal >= 0) << 15 | (u32)g->cupd << 16 | (u32)g->aupd << 17 | (u32)dual << 18 |
           (u32)((g->lop ^ 3) & 15) << 21;
}
static _Thread_local int vr_lop = 3;
static VkPipeline vr_make_pipe(VkShaderModule vs, VkShaderModule fs, VkPipelineLayout lay, int tev, int cull, int zen, int zfunc, int zwrite,
                               const VkPipelineColorBlendAttachmentState *cb) {
    VkPipelineShaderStageCreateInfo st[2] = {
        {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, NULL, 0, VK_SHADER_STAGE_VERTEX_BIT, vs, "main", NULL},
        {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, NULL, 0, VK_SHADER_STAGE_FRAGMENT_BIT, fs, "main", NULL}};
    VkVertexInputBindingDescription vb[2] = {{0, GPU_VW * 4, VK_VERTEX_INPUT_RATE_VERTEX}, {1, 4, VK_VERTEX_INPUT_RATE_INSTANCE}};
    VkVertexInputAttributeDescription va[10];
    for (int i = 0; i < 8; i++) { va[i].location = (uint32_t)i; va[i].binding = 0; va[i].format = VK_FORMAT_R32G32B32A32_SFLOAT; va[i].offset = (uint32_t)i * 16; }
    va[8].location = 8; va[8].binding = 0; va[8].format = VK_FORMAT_R32G32B32A32_UINT; va[8].offset = 128;
    va[9].location = 9; va[9].binding = 1; va[9].format = VK_FORMAT_R32_UINT; va[9].offset = 0;
    int vcb = vc_on == 1;
    VkPipelineVertexInputStateCreateInfo vi = {VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO, NULL, 0, tev ? (vcb ? 2u : 1u) : 0, vb, tev ? (vcb ? 10u : 9u) : 0, va};
    VkPipelineInputAssemblyStateCreateInfo ia = {VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO, NULL, 0, VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST, VK_FALSE};
    VkPipelineViewportStateCreateInfo vp = {VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, NULL, 0, 1, NULL, 1, NULL};
    static const VkCullModeFlags cm[4] = {VK_CULL_MODE_NONE, VK_CULL_MODE_BACK_BIT, VK_CULL_MODE_FRONT_BIT, VK_CULL_MODE_FRONT_AND_BACK};
    VkPipelineRasterizationStateCreateInfo rs = {VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, NULL, 0, VK_FALSE, VK_FALSE,
        VK_POLYGON_MODE_FILL, cm[cull & 3], VK_FRONT_FACE_COUNTER_CLOCKWISE, VK_FALSE, 0, 0, 0, 1.0f};
    VkPipelineMultisampleStateCreateInfo ms = {VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, NULL, 0, VK_SAMPLE_COUNT_1_BIT, VK_FALSE, 0, NULL, VK_FALSE, VK_FALSE};
    static const VkCompareOp zf[8] = {VK_COMPARE_OP_NEVER, VK_COMPARE_OP_LESS, VK_COMPARE_OP_EQUAL, VK_COMPARE_OP_LESS_OR_EQUAL,
                                      VK_COMPARE_OP_GREATER, VK_COMPARE_OP_NOT_EQUAL, VK_COMPARE_OP_GREATER_OR_EQUAL, VK_COMPARE_OP_ALWAYS};
    VkPipelineDepthStencilStateCreateInfo ds = {VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO, NULL, 0, zen ? VK_TRUE : VK_FALSE,
        zen && zwrite ? VK_TRUE : VK_FALSE, zf[zfunc & 7], VK_FALSE, VK_FALSE, {0}, {0}, 0, 1};


    if (vr_lop != 3 && !g_vk.logic_op) { static int said; if (!said++) fprintf(stderr, "[vk] this graphics device offers no pixel logic operations: such draws are plain copies (shadow / darkening passes can come out wrong)\n"); }
    VkPipelineColorBlendStateCreateInfo cbs = {VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO, NULL, 0,
        vr_lop != 3 && g_vk.logic_op ? VK_TRUE : VK_FALSE, (VkLogicOp)(vr_lop & 15), 1, cb, {0, 0, 0, 0}};
    VkDynamicState dyn[2] = {VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR};
    VkPipelineDynamicStateCreateInfo dy = {VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO, NULL, 0, 2, dyn};
    VkGraphicsPipelineCreateInfo pci = {VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, NULL, 0, 2, st, &vi, &ia, NULL, &vp, &rs, &ms, &ds, &cbs, &dy,
                                        lay, vr_rp, 0, VK_NULL_HANDLE, -1};
    VkPipeline p;
    if (vkCreateGraphicsPipelines(g_vk.dev, vr_pcache, 1, &pci, NULL, &p) != VK_SUCCESS) vr_die("pipeline refused");
    atomic_store(&vr_pcache_dirty, 1);
    return p;
}







static pthread_mutex_t vs_mx = PTHREAD_MUTEX_INITIALIZER; static pthread_cond_t vs_cv = PTHREAD_COND_INITIALIZER;
typedef struct { u32 key; VkShaderModule fs; VkPipeline p; } VPJob;
#define VP_JOBS 4096
static VPJob vp_q[VP_JOBS], vp_done[VP_JOBS]; static int vp_qh, vp_qn, vp_dn, vp_async = -1;
static pthread_mutex_t vp_dmx = PTHREAD_MUTEX_INITIALIZER;
unsigned long long g_vk_pipe_bg, g_vk_pipe_ubdraws, g_vk_pipe_prewarm, g_vk_pipe_cached, g_vk_pipe_midswitch, g_vk_pipe_midrefill;


static FILE *vp_cf; static pthread_mutex_t vp_cf_mx = PTHREAD_MUTEX_INITIALIZER;
static VkPipeline vr_make_pipe_key(VkShaderModule fs, u32 key) {
    int pass = (int)(key >> 19 & 3), cull = (int)(key & 3), zen = (int)(key >> 2 & 1), zfunc = (int)(key >> 3 & 7), zwrite = (int)(key >> 6 & 1);
    int blend = (int)(key >> 7 & 1), bsub = (int)(key >> 8 & 1), sf = (int)(key >> 9 & 7), df = (int)(key >> 12 & 7), dal = (int)(key >> 15 & 1);
    int cupd = (int)(key >> 16 & 1), aupd = (int)(key >> 17 & 1), dual = (int)(key >> 18 & 1);
    VkPipelineColorBlendAttachmentState cb; memset(&cb, 0, sizeof cb);
    cb.colorWriteMask = (cupd && pass != 2 ? VK_COLOR_COMPONENT_R_BIT | VK_COLOR_COMPONENT_G_BIT | VK_COLOR_COMPONENT_B_BIT : 0) |
                        (aupd && pass != 1 ? VK_COLOR_COMPONENT_A_BIT : 0);
    if (blend && pass != 2) {
        cb.blendEnable = VK_TRUE;
        VkBlendFactor asrc = dal ? VK_BLEND_FACTOR_ONE : (bsub ? VK_BLEND_FACTOR_ONE : vr_bf(sf, 0, dual));
        VkBlendFactor adst = dal ? VK_BLEND_FACTOR_ZERO : (bsub ? VK_BLEND_FACTOR_ONE : vr_bf(df, 1, dual));
        if (bsub) { cb.colorBlendOp = VK_BLEND_OP_REVERSE_SUBTRACT; cb.alphaBlendOp = dal ? VK_BLEND_OP_ADD : VK_BLEND_OP_REVERSE_SUBTRACT;
                    cb.srcColorBlendFactor = cb.dstColorBlendFactor = VK_BLEND_FACTOR_ONE; }
        else { cb.colorBlendOp = cb.alphaBlendOp = VK_BLEND_OP_ADD; cb.srcColorBlendFactor = vr_bf(sf, 0, dual); cb.dstColorBlendFactor = vr_bf(df, 1, dual); }
        cb.srcAlphaBlendFactor = asrc; cb.dstAlphaBlendFactor = adst;
    }
    vr_lop = (int)(key >> 21 & 15) ^ 3;
    VkPipeline p = vr_make_pipe(vr_vs, fs, vr_pl, 1, cull, zen, zfunc, pass == 1 ? 0 : zwrite, &cb);
    vr_lop = 3;
    return p;
}
static unsigned vr_pipe_slot(u32 key, VkShaderModule fs) {
    unsigned h = (unsigned)((key * 2654435761u) ^ (unsigned)((uintptr_t)fs >> 4) * 40503u) & (VR_PIPES - 1);
    while ((vr_pipes[h].p || vr_pipes[h].pend) && !(vr_pipes[h].key == key && vr_pipes[h].fs == fs)) h = (h + 1) & (VR_PIPES - 1);
    return h;
}
static void vp_drain(void) {
    if (!__atomic_load_n(&vp_dn, __ATOMIC_ACQUIRE)) return;
    pthread_mutex_lock(&vp_dmx);
    for (int i = 0; i < vp_dn; i++) {
        VPJob *d = &vp_done[i]; unsigned h = vr_pipe_slot(d->key, d->fs);
        if (vr_pipes[h].p) { vkDestroyPipeline(g_vk.dev, d->p, NULL); continue; }
        if (!vr_pipes[h].pend) {
            if (vr_npipes >= VR_PIPES * 3 / 4) { vkDestroyPipeline(g_vk.dev, d->p, NULL); continue; }
            vr_pipes[h].key = d->key; vr_pipes[h].fs = d->fs; vr_npipes++;
        }
        vr_pipes[h].p = d->p; vr_pipes[h].pend = 0;
    }
    __atomic_store_n(&vp_dn, 0, __ATOMIC_RELEASE);
    pthread_mutex_unlock(&vp_dmx);
}
static void vp_build(VPJob *j) {
    j->p = vr_make_pipe_key(j->fs, j->key);
    for (;;) {
        pthread_mutex_lock(&vp_dmx);
        if (vp_dn < VP_JOBS) { vp_done[vp_dn] = *j; __atomic_store_n(&vp_dn, vp_dn + 1, __ATOMIC_RELEASE); pthread_mutex_unlock(&vp_dmx); break; }
        pthread_mutex_unlock(&vp_dmx); usleep(1000);
    }
    __atomic_add_fetch(&g_vk_pipe_bg, 1, __ATOMIC_RELAXED);
}
static void vp_queue(u32 key, VkShaderModule fs) {
    if (vp_qn < VP_JOBS) { VPJob *j = &vp_q[(vp_qh + vp_qn++) % VP_JOBS]; j->key = key; j->fs = fs; j->p = VK_NULL_HANDLE; pthread_cond_signal(&vs_cv); }
}
struct VSpec;
static void vp_combo_put(struct VSpec *e, u32 key);




static VkPipeline vr_pipe(const GState *g, int dual, int pass, VkShaderModule fs, struct VSpec *effect) {
    u32 key = vr_pipe_key(g, dual, pass);
    unsigned h = vr_pipe_slot(key, fs);
    if (vr_pipes[h].p) return vr_pipes[h].p;
    if (vr_pipes[h].pend) return VK_NULL_HANDLE;
    if (vr_npipes >= VR_PIPES * 3 / 4) vr_die("too many pipeline combinations");
    ff.combo++;
    if (effect) vp_combo_put(effect, key);
    if (effect && vp_async > 0) {
        pthread_mutex_lock(&vs_mx);
        int room = vp_qn < VP_JOBS;
        if (room) { vp_queue(key, fs); vr_pipes[h].key = key; vr_pipes[h].fs = fs; vr_pipes[h].pend = 1; vr_npipes++; }
        pthread_mutex_unlock(&vs_mx);
        if (room) return VK_NULL_HANDLE;
    }
    VkPipeline p = vr_make_pipe_key(fs, key);
    vr_pipes[h].key = key; vr_pipes[h].fs = fs; vr_pipes[h].p = p; vr_npipes++;
    return p;
}


static unsigned vr_tex_new_lv(int w, int h, const u8 *rgba, int nlev);
static unsigned vr_tex_new(int w, int h, const u8 *rgba) { return vr_tex_new_lv(w, h, rgba, 1); }

static unsigned vr_tex_new_lv_(int w, int h, const u8 *rgba, int nlev);
static unsigned vr_tex_new_lv(int w, int h, const u8 *rgba, int nlev) {
    double t0 = perf_now(); unsigned r = vr_tex_new_lv_(w, h, rgba, nlev); g_vk_t_newtex += perf_now() - t0; g_vk_n_newtex++; return r;
}
static unsigned vr_tex_new_lv_(int w, int h, const u8 *rgba, int nlev) {
    if (nlev < 1) nlev = 1;
    int slot = -1;
    for (int i = 0; i < vr_ntex; i++) if (!vr_tex[i].live) { int queued = 0; for (int k = 0; k < vr_nfree; k++) queued |= vr_freeq[k].id == (unsigned)i + 1; if (!queued) { slot = i; break; } }
    if (slot < 0) {
        if (vr_ntex == VR_TEX_MAX) vr_die("too many textures");
        if (!vr_tex) vr_tex = calloc(VR_TEX_MAX, sizeof *vr_tex);
        slot = vr_ntex++;
    }
    VkcImage *im = &vr_tex[slot].im;
    double ti = perf_now();
    if (vkc_image_levels(im, w, h, VK_FORMAT_R8G8B8A8_UNORM, nlev, VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT, VK_IMAGE_ASPECT_COLOR_BIT)) vr_die("texture refused");
    g_vk_t_newimg += perf_now() - ti;
    vr_tex[slot].live = 1;
    VrSlot *S = &vr_slot[vr_cur];
    VkBufferImageCopy lc[12]; u32 bytes = 0;
    for (int l = 0, lw = w, lh = h; l < nlev && l < 12; l++) {
        lc[l] = (VkBufferImageCopy){bytes, 0, 0, {VK_IMAGE_ASPECT_COLOR_BIT, (uint32_t)l, 0, 1}, {0, 0, 0}, {(uint32_t)lw, (uint32_t)lh, 1}};
        bytes += (u32)lw * lh * 4; lw = lw > 1 ? lw / 2 : 1; lh = lh > 1 ? lh / 2 : 1;
    }
    if (nlev > 12) nlev = 12;
    u32 off = (S->upos + 15) & ~15u;
    if (off + bytes <= S->up.size) {

        memcpy((u8 *)S->up.map + off, rgba, bytes); S->upos = off + bytes;
        if (!S->ucb) S->ucb = vkc_begin();
        vkc_transition(S->ucb, im, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
        for (int l = 0; l < nlev; l++) lc[l].bufferOffset += off;
        vkCmdCopyBufferToImage(S->ucb, S->up.buf, im->img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, (uint32_t)nlev, lc);
        vkc_transition(S->ucb, im, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
        return (unsigned)slot + 1;
    }
    g_vk_upload_sync++;
    VkcBuffer st;
    if (vkc_buffer(&st, (VkDeviceSize)bytes, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT,
                   VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) vr_die("staging buffer refused");
    memcpy(st.map, rgba, (size_t)bytes);
    VkCommandBuffer cb = vkc_begin();
    vkc_transition(cb, im, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    vkCmdCopyBufferToImage(cb, st.buf, im->img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, (uint32_t)nlev, lc);
    vkc_transition(cb, im, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    vkc_submit_wait(cb);
    vkc_buffer_free(&st);
    return (unsigned)slot + 1;
}



static unsigned vkr_upload_hd(TexEnt *tx) {
    if (!g_vk.feat.textureCompressionBC) {
        static int said; if (!said++) fprintf(stderr, "[hdtex] this Vulkan driver has no BC (DXT) textures - HD textures off\n");
        return 0;
    }
    int w, h, codec, levels;
    const u8 *d = hdtex_data(tx->hd, &w, &h, &codec, &levels);
    if (!d) return 0;

    VkFormat f = codec == 1 ? VK_FORMAT_BC1_RGB_UNORM_BLOCK : codec == 2 ? VK_FORMAT_BC2_UNORM_BLOCK : codec == 3 ? VK_FORMAT_BC3_UNORM_BLOCK
               : codec == 4 ? VK_FORMAT_BC1_RGBA_UNORM_BLOCK : codec == 7 ? VK_FORMAT_BC7_UNORM_BLOCK : VK_FORMAT_UNDEFINED;
    if (f == VK_FORMAT_UNDEFINED || levels < 1) { hdtex_release(tx->hd); return 0; }
    int bs = codec == 1 || codec == 4 ? 8 : 16;
    u64 need = 0;
    { int lw = w, lh = h; for (int l = 0; l < levels; l++) { need += (u64)((lw + 3) / 4) * ((lh + 3) / 4) * bs; lw = lw > 1 ? lw / 2 : 1; lh = lh > 1 ? lh / 2 : 1; } }
    static u64 budget; if (!budget) { const char *e = getenv("HDTEX_MB"); budget = (u64)(e && atoi(e) > 0 ? atoi(e) : 1024) << 20; }
    while (g_hd_vram + need > budget) {
        TexEnt *v = 0;
        for (int i = 0; i < ntex_cached; i++) { TexEnt *c = &texcache[i]; if (c->hdbytes && c != tx && c->used < frame_no && (!v || c->used < v->used)) v = c; }
        if (!v) break;
        TEX_GL_FREE(v); g_hd_dropped++;
    }
    int slot = -1;
    for (int i = 0; i < vr_ntex; i++) if (!vr_tex[i].live) { int queued = 0; for (int k = 0; k < vr_nfree; k++) queued |= vr_freeq[k].id == (unsigned)i + 1; if (!queued) { slot = i; break; } }
    if (slot < 0) {
        if (vr_ntex == VR_TEX_MAX) vr_die("too many textures");
        if (!vr_tex) vr_tex = calloc(VR_TEX_MAX, sizeof *vr_tex);
        slot = vr_ntex++;
    }
    VkcImage *im = &vr_tex[slot].im;
    if (vkc_image_levels(im, w, h, f, levels, VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT, VK_IMAGE_ASPECT_COLOR_BIT)) {
        static int said; if (!said++) fprintf(stderr, "[hdtex] the Vulkan driver refused an HD texture (format %d) - originals for those\n", (int)f);
        if (im->img || im->view || im->mem) vkc_image_free(im);
        hdtex_release(tx->hd); return 0;
    }
    vr_tex[slot].live = 1;
    VkBufferImageCopy bc[16]; int nb = 0;
    VrSlot *S = &vr_slot[vr_cur];
    u32 off = (S->upos + 15) & ~15u;
    VkcBuffer st = {0}; VkCommandBuffer cb; int stream = off + need <= S->up.size;
    u8 *dst;
    if (stream) { dst = (u8 *)S->up.map + off; if (!S->ucb) S->ucb = vkc_begin(); cb = S->ucb; }
    else {
        g_vk_upload_sync++;
        if (vkc_buffer(&st, (VkDeviceSize)need, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT,
                       VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) vr_die("staging buffer refused");
        dst = st.map; off = 0; cb = vkc_begin();
    }
    memcpy(dst, d, (size_t)need);
    { u64 o = off; int lw = w, lh = h;
      for (int l = 0; l < levels && nb < 16; l++) {
          bc[nb++] = (VkBufferImageCopy){o, 0, 0, {VK_IMAGE_ASPECT_COLOR_BIT, (uint32_t)l, 0, 1}, {0, 0, 0}, {(uint32_t)lw, (uint32_t)lh, 1}};
          o += (u64)((lw + 3) / 4) * ((lh + 3) / 4) * bs; lw = lw > 1 ? lw / 2 : 1; lh = lh > 1 ? lh / 2 : 1;
      } }
    vkc_transition(cb, im, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    vkCmdCopyBufferToImage(cb, stream ? S->up.buf : st.buf, im->img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, (uint32_t)nb, bc);
    vkc_transition(cb, im, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    if (stream) S->upos = off + (u32)need;
    else { vkc_submit_wait(cb); vkc_buffer_free(&st); }
    hdtex_release(tx->hd);
    tx->hdbytes = (u32)need; g_hd_vram += need;
    return (unsigned)slot + 1;
}
static void vkr_free_texture(unsigned id) {
    if (!id || (int)id > vr_ntex || !vr_tex[id - 1].live) return;
    if (vr_nfree == VR_TEX_MAX) vr_submit_wait();
    if (vr_nfree < VR_TEX_MAX) { vr_freeq[vr_nfree].id = id; vr_freeq[vr_nfree].after = vr_sub + 1; vr_nfree++; }
}
static void vkr_read_efb(int depth, int x, int gy, int w, int h, void *out) { vkr_read(depth ? &vr_depth : &vr_color, x, gy, w, h, out); }
static void vkr_read_pic(int xc, void *out) { vkr_read(xc && vr_xc.img ? &vr_xc : &vr_color, 0, 0, vr_W, vr_H, out); }


static struct { u32 key; int lw; VkSampler s; } vr_lsamp[1024]; static int vr_nlsamp;
static VkSampler vr_lod_sampler(int k, int lw) {
    unsigned h = ((unsigned)k * 2654435761u ^ (unsigned)lw * 40503u) & 1023;
    for (int n = 0; n < 1024; n++, h = (h + 1) & 1023) {
        if (vr_lsamp[h].s && vr_lsamp[h].key == (u32)k && vr_lsamp[h].lw == lw) return vr_lsamp[h].s;
        if (!vr_lsamp[h].s) break;
    }
    if (vr_nlsamp >= 768) return vr_samp[k];
    static const VkSamplerAddressMode wm[4] = {VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, VK_SAMPLER_ADDRESS_MODE_REPEAT,
                                               VK_SAMPLER_ADDRESS_MODE_MIRRORED_REPEAT, VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE};
    VkFilter f = (k >> 4) & 1 ? VK_FILTER_LINEAR : VK_FILTER_NEAREST;
    float bias = (float)(signed char)((lw >> 8) & 0xFF) / 32.0f, mn = (float)((lw >> 16) & 0xFF) / 16.0f, mx = (float)((lw >> 24) & 0xFF) / 16.0f;
    float lim = g_vk.props.limits.maxSamplerLodBias; if (bias > lim) bias = lim; if (bias < -lim) bias = -lim;
    int ak = (k >> 7) & 1 && vr_aniso; float amax = g_vk.props.limits.maxSamplerAnisotropy;
    VkSamplerCreateInfo si = {VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO, NULL, 0, f, f, (k >> 6) & 1 ? VK_SAMPLER_MIPMAP_MODE_NEAREST : VK_SAMPLER_MIPMAP_MODE_LINEAR,
                              wm[k & 3], wm[(k >> 2) & 3], VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, bias, ak ? VK_TRUE : VK_FALSE,
                              ak ? (vr_aniso < amax ? (float)vr_aniso : amax) : 1, VK_FALSE, VK_COMPARE_OP_ALWAYS, mn, mx < mn ? mn : mx,
                              VK_BORDER_COLOR_FLOAT_TRANSPARENT_BLACK, VK_FALSE};
    VkSampler s;
    if (vkCreateSampler(g_vk.dev, &si, NULL, &s) != VK_SUCCESS) return vr_samp[k];
    vr_lsamp[h].key = (u32)k; vr_lsamp[h].lw = lw; vr_lsamp[h].s = s; vr_nlsamp++;
    return s;
}
static void vr_unit(int m, VkImageView *view, VkSampler *samp) {
    TexEnt *tx = T.samp[m].tx;
    if (!tx) { *view = vr_dummy.view; *samp = vr_samp[0]; return; }
    if (!tx->gl) {
        tx->gl = tx->hd ? vkr_upload_hd(tx) : 0;
        if (!tx->gl) tx->gl = vr_tex_new_lv(tx->w, tx->h, tx->rgba, tx->nlev);
        memset(tx->glp, 0, sizeof tx->glp);
        ff.tex++; ff.texhd += tx->hdbytes != 0; ff.mb += (tx->hdbytes ? tx->hdbytes : (double)tx->w * tx->h * 4) / 1048576.0;
        if (tx->w * tx->h > ff.maxw * ff.maxh) { ff.maxw = tx->w; ff.maxh = tx->h; }
    }
    u32 mode = g_bp[0x80 + tex_reg_ofs[m]];
    *view = vr_tex[tx->gl - 1].im.view;
    int mips = tx->hdbytes || tx->nlev > 1;
    int sk = (mode & 3) | ((mode >> 2) & 3) << 2 | ((mode >> 4) & 1) << 4 | (mips ? 32 : 0)
             | (!tx->hdbytes && tx->nlev > 1 && ((mode >> 5) & 3) == 1 ? 64 : 0) | (mips && vr_aniso ? 128 : 0);
    int lw = tex_lod_word(tx, mode, g_bp[0x84 + tex_reg_ofs[m]]);
    *samp = lw ? vr_lod_sampler(sk, lw) : vr_samp[sk];
}


static const int *vr_uo = vr_uoff, *vr_us = vr_ustr;
static void vr_put(u8 *d, int u, const void *src, int elem, int n) {
    if (vr_uo[u] < 0) return;
    if (n == 1 || vr_us[u] == 0 || vr_us[u] == elem) { memcpy(d + vr_uo[u], src, (size_t)elem * n); return; }
    for (int i = 0; i < n; i++) memcpy(d + vr_uo[u] + i * vr_us[u], (const u8 *)src + i * elem, (size_t)elem);
}
static void vr_fill_ubo(u8 *d, const GState *g) {
    float efb[2] = {EFB_W, EFB_H};
    vr_put(d, VU_VP, g->vp, 16, 1); vr_put(d, VU_ZR, g->zr, 8, 1); vr_put(d, VU_EFB, efb, 8, 1);
    vr_put(d, VU_NST, &g->nst, 4, 1);
    vr_put(d, VU_S0, g->s0, 16, 16); vr_put(d, VU_S1, g->s1, 16, 16); vr_put(d, VU_KON, g->kon, 16, 16);
    vr_put(d, VU_CREG, g->creg, 16, 4); vr_put(d, VU_ATEST, g->at, 16, 1); vr_put(d, VU_FOG0, g->f0, 16, 1);
    vr_put(d, VU_FOG1, g->f1, 8, 1); vr_put(d, VU_FOGC, g->fc, 16, 1); vr_put(d, VU_ZTEX, g->zt, 16, 1);
    vr_put(d, VU_FOGR, g->fr, 16, 1); vr_put(d, VU_FOGK, g->fk, 4, 11); vr_put(d, VU_ZFRZ, g->zf, 16, 1);
    vr_put(d, VU_DALPHA, &g->dal, 4, 1); vr_put(d, VU_IND, g->ind, 16, 1); vr_put(d, VU_IREF, g->iref, 16, 4);
    vr_put(d, VU_IMTX, g->imtx, 16, 6); vr_put(d, VU_ISZ, g->isz, 16, 4); vr_put(d, VU_TSZ, g->tsz, 16, 4);
    vr_put(d, VU_TSCL, g->tscl, 8, 16);
}





typedef struct VSpec { SKey key; u64 hash; _Atomic int state; VkShaderModule fs; int uoff[VU_N], ustr[VU_N]; u32 usize;
                       _Atomic int claimed; int from_cache, promoted; unsigned *spv; u32 nspv;
                       u32 *ck; int nck, cap_ck, nck_loaded; } VSpec;
#define VS_CAP 8192
static VSpec *vs_tab[VS_CAP * 2]; static int vs_n, vs_on = -1, vs_sync;
static VSpec *vs_q[VS_CAP]; static int vs_qh, vs_qn;






static VSpec *vs_pq[VS_CAP]; static int vs_pqh, vs_pqn;
static FILE *vs_cf; static u64 vs_driver; static pthread_mutex_t vs_cf_mx = PTHREAD_MUTEX_INITIALIZER;
static _Atomic int vs_prewarmed;
unsigned long long g_vk_spec_cached, g_vk_spec_from_spv;
static u64 vs_fnv(u64 h, const void *p, size_t n) { const u8 *c = p; while (n--) { h ^= *c++; h *= 1099511628211ull; } return h; }
static void vs_cache_put(const VSpec *e, const unsigned *spv, u32 nw) {
    if (!vs_cf || !spv || !nw) return;
    u64 sh = spec_src_hash(&e->key);
    pthread_mutex_lock(&vs_cf_mx);
    fwrite(&e->key, sizeof e->key, 1, vs_cf); fwrite(&sh, 8, 1, vs_cf); fwrite(&nw, 4, 1, vs_cf); fwrite(spv, 4, nw, vs_cf);
    fflush(vs_cf);
    pthread_mutex_unlock(&vs_cf_mx);
}
static int vp_nloaded_ck(const VSpec *e) { return e->nck_loaded; }
static void vp_combo_put(struct VSpec *e, u32 key) {
    for (int i = 0; i < e->nck; i++) if (e->ck[i] == key) return;
    if (e->nck == e->cap_ck) {
        int nc = e->cap_ck ? e->cap_ck * 2 : 4; u32 *n = malloc((size_t)nc * 4); if (!n) return;
        if (e->nck) memcpy(n, e->ck, (size_t)e->nck * 4);
        e->ck = n; e->cap_ck = nc;
    }
    e->ck[e->nck] = key; __atomic_store_n(&e->nck, e->nck + 1, __ATOMIC_RELEASE);
    if (!vp_cf) return;
    pthread_mutex_lock(&vp_cf_mx);
    fwrite(&e->hash, 8, 1, vp_cf); fwrite(&key, 4, 1, vp_cf); fflush(vp_cf);
    pthread_mutex_unlock(&vp_cf_mx);
}
static VSpec *vr_spec_cur;
unsigned long long g_vk_spec_built, g_vk_spec_failed, g_vk_spec_draws, g_vk_uber_draws;
static void vs_build(VSpec *e) {
    if (atomic_exchange(&e->claimed, 1)) return;
    char *src = NULL, err[4096]; unsigned *a = NULL, *b; size_t na = 0, nb; int ok = 0, cached = 0;
    if (e->spv) { b = e->spv; nb = e->nspv; e->spv = NULL; cached = 1; }
    else src = spec_source(&e->key);
    if (cached || vkglsl_compile(vr_vs_text, src, &a, &na, &b, &nb, err, sizeof err) == 0) {
        SpvReflect rf; spv_reflect(b, nb, &rf);
        int bt = spv_binding(&rf, "u_tex");
        if ((rf.ubo_binding < 0 || rf.ubo_binding == vr_b_ubo) && (bt < 0 || bt == vr_b_tex) && rf.ubo_size <= vr_ubo_size) {
            for (int i = 0; i < VU_N; i++) { e->uoff[i] = spv_uniform_offset(&rf, vr_uname[i]); e->ustr[i] = spv_uniform_stride(&rf, vr_uname[i]); }
            e->usize = rf.ubo_size;
            VkShaderModuleCreateInfo ci = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, NULL, 0, nb * 4, b};
            ok = vkCreateShaderModule(g_vk.dev, &ci, NULL, &e->fs) == VK_SUCCESS;
        }
        if (ok && !cached) vs_cache_put(e, b, (u32)nb);
        if (ok && cached) __atomic_add_fetch(&g_vk_spec_from_spv, 1, __ATOMIC_RELAXED);
        free(a); free(b);
    } else { static int nrep; if (nrep++ < 3) fprintf(stderr, "[vk] effect shader failed (the ubershader draws it):\n%.600s\n", err); }
    free(src);
    if (ok) __atomic_add_fetch(&g_vk_spec_built, 1, __ATOMIC_RELAXED); else __atomic_add_fetch(&g_vk_spec_failed, 1, __ATOMIC_RELAXED);
    if (ok && e->from_cache && vp_async > 0) {
        int n = __atomic_load_n(&e->nck, __ATOMIC_ACQUIRE); u32 *ck = e->ck;
        pthread_mutex_lock(&vs_mx);
        for (int i = 0; i < n && i < vp_nloaded_ck(e); i++) { vp_queue(ck[i], e->fs); g_vk_pipe_prewarm++; }
        pthread_mutex_unlock(&vs_mx);
    }
    atomic_store_explicit(&e->state, ok ? SP_READY : SP_FAILED, memory_order_release);
}
static void *vs_main(void *arg) {
    (void)arg;
    for (;;) {
        pthread_mutex_lock(&vs_mx);
        while (!vs_qn && !vs_pqn && !vp_qn) {
            atomic_store(&vs_prewarmed, 1);
            struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts); ts.tv_sec += 20;
            if (pthread_cond_timedwait(&vs_cv, &vs_mx, &ts) && !vs_qn && !vs_pqn && !vp_qn) {
                pthread_mutex_unlock(&vs_mx); vr_pcache_save(); pthread_mutex_lock(&vs_mx);
            }
        }
        if (vp_qn) {
            VPJob j = vp_q[vp_qh]; vp_qh = (vp_qh + 1) % VP_JOBS; vp_qn--;
            pthread_mutex_unlock(&vs_mx);
            vp_build(&j);
            continue;
        }
        VSpec *e;
        if (vs_qn) { e = vs_q[vs_qh]; vs_qh = (vs_qh + 1) % VS_CAP; vs_qn--; }
        else { e = vs_pq[vs_pqh]; vs_pqh = (vs_pqh + 1) % VS_CAP; vs_pqn--; }
        pthread_mutex_unlock(&vs_mx);
        vs_build(e);
    }
    return NULL;
}
static VSpec *vs_insert(const SKey *k, u64 h) {
    unsigned i = (unsigned)(h % (VS_CAP * 2));
    while (vs_tab[i] && !(vs_tab[i]->hash == h && !memcmp(&vs_tab[i]->key, k, sizeof *k))) i = (i + 1) % (VS_CAP * 2);
    if (vs_tab[i]) return vs_tab[i];
    if (vs_n >= VS_CAP) return NULL;
    VSpec *e = calloc(1, sizeof *e); if (!e) return NULL;
    e->key = *k; e->hash = h; vs_tab[i] = e; vs_n++;
    return e;
}
static void vs_open_cache(void) {
    const char *path = getenv("SHADER_CACHE");
    if (!path || !*path) return;
    int fresh = getenv("SPEC_FRESH") && atoi(getenv("SPEC_FRESH"));
    int pw = !(getenv("SPEC_PREWARM") && !atoi(getenv("SPEC_PREWARM")));
    char vp[1024]; snprintf(vp, sizeof vp, "%s.vk", path);
    u64 h = 1469598103934665603ull;
    h = vs_fnv(h, &g_vk.props.vendorID, 4); h = vs_fnv(h, &g_vk.props.deviceID, 4); h = vs_fnv(h, &g_vk.props.driverVersion, 4);
    h = vs_fnv(h, vr_vs_text, strlen(vr_vs_text));
    vs_driver = h ^ (SPEC_VERSION * 0x9E3779B97F4A7C15ull) ^ sizeof(SKey);
    u8 *data = NULL; size_t n = 0;
    FILE *f = fresh ? NULL : fopen(vp, "rb");
    if (f) { fseek(f, 0, SEEK_END); long L = ftell(f); fseek(f, 0, SEEK_SET);
             if (L > 0 && L < (256L << 20) && (data = malloc((size_t)L))) n = fread(data, 1, (size_t)L, f); fclose(f); }
    int nk = 0, nspv = 0, stale = 0;
    VSpec **got = calloc(VS_CAP, sizeof *got);
    if (data && n >= 16 && !memcmp(data, "SVKC1\0\0\0", 8) && got) {
        u64 drv; memcpy(&drv, data + 8, 8);
        size_t p = 16, hdr = sizeof(SKey) + 8 + 4;
        while (p + hdr <= n && nk < VS_CAP) {
            SKey k; u64 sh; u32 nw;
            memcpy(&k, data + p, sizeof k); memcpy(&sh, data + p + sizeof k, 8); memcpy(&nw, data + p + sizeof k + 8, 4);
            size_t q = p + hdr;
            if (nw > (16u << 20) || q + (size_t)nw * 4 > n) break;
            VSpec *e = vs_insert(&k, spec_hash(&k));
            if (e && !e->from_cache) {
                e->from_cache = 1; got[nk++] = e;
                if (drv == vs_driver && nw && sh == spec_src_hash(&k) && (e->spv = malloc((size_t)nw * 4))) {
                    memcpy(e->spv, data + q, (size_t)nw * 4); e->nspv = nw; nspv++;
                } else stale++;
            }
            p = q + (size_t)nw * 4;
        }
    }
    free(data);
    vs_cf = fopen(vp, "wb");
    if (!vs_cf) fprintf(stderr, "[vk] shader cache %s: cannot write\n", vp);
    else {
        fwrite("SVKC1\0\0\0", 8, 1, vs_cf); fwrite(&vs_driver, 8, 1, vs_cf);
        for (int i = 0; i < nk; i++) if (got[i]->spv) vs_cache_put(got[i], got[i]->spv, got[i]->nspv);
        fflush(vs_cf);
    }
    {
        char cp[1024]; snprintf(cp, sizeof cp, "%s.vk.combos", path);
        u8 *cd = NULL; size_t cn = 0;
        FILE *cf = fresh ? NULL : fopen(cp, "rb");
        if (cf) { fseek(cf, 0, SEEK_END); long L = ftell(cf); fseek(cf, 0, SEEK_SET);
                  if (L > 0 && L < (64L << 20) && (cd = malloc((size_t)L))) cn = fread(cd, 1, (size_t)L, cf); fclose(cf); }
        vp_cf = fopen(cp, "wb");
        if (vp_cf) fwrite("SVKP1\0\0\0", 8, 1, vp_cf);
        if (cd && cn >= 8 && !memcmp(cd, "SVKP1\0\0\0", 8))
            for (size_t q = 8; q + 12 <= cn; q += 12) {
                u64 eh; u32 key; memcpy(&eh, cd + q, 8); memcpy(&key, cd + q + 8, 4);
                for (int i = 0; i < nk; i++) if (got[i]->hash == eh) { vp_combo_put(got[i], key); got[i]->nck_loaded = got[i]->nck; break; }
            }
        free(cd);
        for (int i = 0; i < nk; i++) g_vk_pipe_cached += (unsigned long long)got[i]->nck_loaded;
    }
    g_vk_spec_cached = (unsigned long long)nk;
    if (!vs_sync && pw) {
        pthread_mutex_lock(&vs_mx);
        if (nk) atomic_store(&vs_prewarmed, 0);
        for (int i = 0; i < nk && vs_pqn < VS_CAP; i++) vs_pq[(vs_pqh + vs_pqn++) % VS_CAP] = got[i];
        pthread_cond_signal(&vs_cv); pthread_mutex_unlock(&vs_mx);
    }
    if (nk) fprintf(stderr, "[vk] shader cache: %d per-effect shaders from earlier sessions %s; %d from saved SPIR-V, %d "
                    "compiled again (%s)\n", nk, vs_sync ? "built when first used" : pw ? "queued for building in the background"
                    : "built when first used (SPEC_PREWARM=0)", nspv, stale, stale ? "graphics driver or generator changed" : "none changed");
    free(got);
}
static VSpec *vr_spec_pick(const GState *g) {
    if (vs_on < 0) {
        const char *e = getenv("SPECSHADERS"); vs_on = !(e && atoi(e) == 0);
        vs_sync = getenv("GPU_SHADER_SYNC") && atoi(getenv("GPU_SHADER_SYNC"));
        if (vs_on && !vs_sync) { pthread_t th; if (pthread_create(&th, NULL, vs_main, NULL)) vs_sync = 1; else pthread_detach(th); }
        { const char *pa = getenv("PIPE_ASYNC"); vp_async = vs_on && !vs_sync && !(pa && atoi(pa) == 0); }
        if (vs_on) fprintf(stderr, "[vk] per-effect shaders on (%s)\n", vs_sync ? "built on first use" : "built on their own thread");
        if (vs_on) vs_open_cache();
        {



            const char *e = getenv("VK_PREBUILD");
            if (!(e && atoi(e) == 0)) { int vr_pal_init(void); double t0 = perf_now();
                int okp = vr_pal_init();
                fprintf(stderr, "[vk] screen-copy and palette pipelines made at start-up (%.0f ms%s; VK_PREBUILD=0: when first used)\n",
                        (perf_now() - t0) * 1000, okp ? "" : ", palette not available"); }
        }
        if (vs_on && !vs_sync && getenv("SPEC_PREWARM_WAIT"))
            while (!atomic_load(&vs_prewarmed)) usleep(1000);
    }
    if (!vs_on) return NULL;
    SKey k; spec_key(g, &k);
    if (k.dual && !g_vk.dual_src) return NULL;
    u64 h = spec_hash(&k);
    static VSpec *last; static u64 lasth;
    VSpec *e = NULL;
    if (last && lasth == h && !memcmp(&last->key, &k, sizeof k)) e = last;
    else {
        int had = vs_n; e = vs_insert(&k, h);
        if (!e) return NULL;
        if (vs_n != had || (e->from_cache && !e->promoted)) {
            e->promoted = 1;
            if (vs_sync) vs_build(e);
            else { pthread_mutex_lock(&vs_mx); if (vs_qn < VS_CAP) vs_q[(vs_qh + vs_qn++) % VS_CAP] = e; pthread_cond_signal(&vs_cv); pthread_mutex_unlock(&vs_mx); }
        }
        last = e; lasth = h;
    }
    return atomic_load_explicit(&e->state, memory_order_acquire) == SP_READY ? e : NULL;
}







static int vr_dual;
unsigned long long g_vk_dual_draws, g_vk_two_draws, g_vk_dal_draws;
static void vkr_apply_state_(const GState *g);
static void vkr_apply_state(const GState *g) {
    double t0 = perf_now(); vkr_apply_state_(g); g_vk_t_apply += perf_now() - t0; g_vk_n_apply++;
}
static void vkr_apply_state_(const GState *g) {
    vr_dual = g->dal >= 0 && g_vk.dual_src;
    GP = &gprog[vr_dual];
    if (vr_dual) g_gpu_dual_states++;
    ff_note_state(g);
    vr_g = *g; vr_g_dirty = 1; vr_ubo_valid = 0;
    vr_spec_cur = vr_spec_pick(g);
    for (int m = 0; m < 8; m++) vr_unit(m, &vr_views[m], &vr_samps[m]);
}



static void vc_vk_init(void) {
    if (vc_want() != 2) return;
    vc_on = 0;
    VkDeviceSize bytes = (VkDeviceSize)vc_bytes();
    VkMemoryPropertyFlags hv = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    if (vkc_buffer(&vc_arena, bytes, VK_BUFFER_USAGE_VERTEX_BUFFER_BIT | VK_BUFFER_USAGE_INDEX_BUFFER_BIT,
                   hv | VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, hv) || !vc_arena.map) {
        fprintf(stderr, "[vk] vertex cache: no memory for its %llu KB arena - off\n", (unsigned long long)bytes >> 10); return; }
    if (vkc_buffer(&vc_inst, (VkDeviceSize)xring_slots * 4, VK_BUFFER_USAGE_VERTEX_BUFFER_BIT, hv, hv) || !vc_inst.map) {
        vkc_buffer_free(&vc_arena); fprintf(stderr, "[vk] vertex cache: no identity buffer - off\n"); return; }
    for (u32 i = 0; i < xring_slots; i++) ((u32 *)vc_inst.map)[i] = i;
    vc_table_init((u8 *)vc_arena.map, bytes, "vk", (vc_arena.flags & VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT) ? "on the graphics card" : "in PC memory");
}
static void vc_draw(VkCommandBuffer cb) {
    VkDeviceSize z = 0;
    vkCmdBindVertexBuffers(cb, 0, 1, &vc_arena.buf, &z);
    vkCmdBindIndexBuffer(cb, vc_arena.buf, 0, VK_INDEX_TYPE_UINT32);
    vr_vbib_cb = VK_NULL_HANDLE;
    for (int i = 0; i < vc_ncmd; i++) {

        vkCmdDrawIndexed(cb, vc_cmd[i].ni, 1, vc_cmd[i].ioff, 0, vc_cmd[i].snap);
        vc_last[vc_cmd[i].chunk] = vr_sub + 1;
    }
    g_vc_draws += (unsigned long long)vc_ncmd;
}
static void vkr_flush(void) {
    u32 vb = (u32)gpu_nv * GPU_VW * 4, ib = (u32)gpu_ni * 4;
    if (vr_vpos + vb > vr_vb.size || vr_ipos + ib > vr_ib.size || vr_upos + vr_ubo_step > vr_ub.size || vr_sets >= (vr_small_streams() ? 8u : 4096u)) vr_submit(0, VK_NULL_HANDLE, VK_NULL_HANDLE);
    if (gpu_ns) {
        memcpy((u8 *)vr_xb.map + (size_t)xring_base * XSNAP * 4, gpu_xbuf, (size_t)gpu_ns * XSNAP * 4);
        xring_last = (int)(xring_base + (u32)gpu_ns - 1);
        xring_base += (u32)gpu_ns;
    }
    vr_rp_begin();
    VkCommandBuffer cb = vr_cb;
    int dual = vr_dual, two = vr_g.dal >= 0 && vr_g.blend && !g_vk.dual_src;
    if (vr_g.dal >= 0 && vr_g.blend) { g_vk_dal_draws++; if (dual) g_vk_dual_draws++; else if (two) g_vk_two_draws++; }
    VSpec *sp = two ? NULL : vr_spec_cur;
    vp_drain();
    double t0 = perf_now();
    VkPipeline p = sp ? vr_pipe(&vr_g, dual, two, sp->fs, sp) : VK_NULL_HANDLE;
    VSpec *waited = NULL;
    if (sp && !p) { waited = sp; sp = NULL; g_vk_pipe_ubdraws++; }
    if (!p) p = vr_pipe(&vr_g, dual, two, vr_fs[two ? 2 : dual], NULL);
    if (p != vr_bound_pipe) { vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, p); vr_bound_pipe = p; }
    if (sp) g_vk_spec_draws++; else g_vk_uber_draws++;
    if (vr_ubo_valid && vr_ubo_sp != sp) g_vk_pipe_midswitch++;
    if (!vr_ubo_valid || vr_ubo_sp != sp) {
        if (vr_ubo_valid) g_vk_pipe_midrefill++;
        vr_ubo_sp = sp;
        vr_uo = sp ? sp->uoff : vr_uoff; vr_us = sp ? sp->ustr : vr_ustr;
        u8 *d = (u8 *)vr_ub.map + vr_upos; memset(d, 0, vr_ubo_size); vr_fill_ubo(d, &vr_g);
        vr_uo = vr_uoff; vr_us = vr_ustr;
        vr_ubo_off = vr_upos; vr_upos += vr_ubo_step; vr_ubo_valid = 1;
    }
    double t1 = perf_now();
    VkImageView *views = vr_views; VkSampler *samps = vr_samps;
    if (!vr_set_valid || memcmp(views, vr_set_views, sizeof vr_set_views) || memcmp(samps, vr_set_samps, sizeof vr_set_samps)) {




      int hit = -1;
      for (int k = 0; k < vr_dcn; k++) if (!memcmp(vr_dc[k].v, views, sizeof vr_dc[k].v) && !memcmp(vr_dc[k].s, samps, sizeof vr_dc[k].s)) { hit = k; break; }
      if (hit >= 0) { vr_set = vr_dc[hit].set; g_vk_set_reuse++;
                      memcpy(vr_set_views, views, sizeof vr_set_views); memcpy(vr_set_samps, samps, sizeof vr_set_samps); vr_set_valid = 1; }
      else {
        VkDescriptorSetAllocateInfo ai = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, NULL, vr_dpool, 1, &vr_dsl};
        if (vkAllocateDescriptorSets(g_vk.dev, &ai, &vr_set) != VK_SUCCESS) vr_die("descriptor set refused");
        vr_sets++; g_vk_set_made++;
        VkDescriptorBufferInfo ubi = {vr_ub.buf, 0, vr_ubo_size}, xbi = {vr_xb.buf, 0, VK_WHOLE_SIZE};
        VkDescriptorImageInfo ii[8];
        for (int m = 0; m < 8; m++) { ii[m].sampler = samps[m]; ii[m].imageView = views[m]; ii[m].imageLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL; }
        VkWriteDescriptorSet w[3] = {
            {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, vr_set, (uint32_t)vr_b_ubo, 0, 1, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, NULL, &ubi, NULL},
            {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, vr_set, (uint32_t)vr_b_tex, 0, 8, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, ii, NULL, NULL},
            {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, vr_set, (uint32_t)vr_b_xf, 0, 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, NULL, &xbi, NULL}};
        vkUpdateDescriptorSets(g_vk.dev, 3, w, 0, NULL);
        memcpy(vr_set_views, views, sizeof vr_set_views); memcpy(vr_set_samps, samps, sizeof vr_set_samps); vr_set_valid = 1;
        { int k = vr_dcn < VR_DC ? vr_dcn++ : (int)(vr_dcr++ % VR_DC);
          memcpy(vr_dc[k].v, views, sizeof vr_dc[k].v); memcpy(vr_dc[k].s, samps, sizeof vr_dc[k].s); vr_dc[k].set = vr_set; }
      }
    }
    vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, vr_pl, 0, 1, &vr_set, 1, &vr_ubo_off);
    double t2 = perf_now();
    VkRect2D sc = {{vr_g.sc[0], vr_g.sc[1]}, {(uint32_t)(vr_g.sc[2] > 0 ? vr_g.sc[2] : 0), (uint32_t)(vr_g.sc[3] > 0 ? vr_g.sc[3] : 0)}};
    if (sc.offset.x < 0) sc.offset.x = 0; if (sc.offset.y < 0) sc.offset.y = 0;
    vkCmdSetScissor(cb, 0, 1, &sc);
    if (vc_ncmd) {
        VkDeviceSize z0 = 0; vkCmdBindVertexBuffers(cb, 1, 1, &vc_inst.buf, &z0);
        vc_draw(cb);
        if (two) { p = vr_pipe(&vr_g, 0, 2, vr_fs[0], NULL); vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, p); vr_bound_pipe = p;
                   vc_draw(cb); g_gpu_dual_states++; }
        { double t3 = perf_now(); g_vk_t_pipe += t1 - t0; g_vk_t_set += t2 - t1; g_vk_t_draw += t3 - t2; g_vk_t_n++; }
        gpuprof_mark(0, 0);
        vc_ncmd = 0; gpu_nv = 0; gpu_ni = 0; gpu_ns = 0;
        g_ring_batches++;
        if (xring_base + GPU_SCAP > xring_slots) { vr_submit_wait(); xring_base = 0; xring_last = -1; g_xring_wraps++; }
        vr_vtx_aim();
        return;
    }
    if ((u8 *)gpu_vbuf != (u8 *)vr_vb.map + vr_vpos) { memcpy((u8 *)vr_vb.map + vr_vpos, gpu_vbuf, vb); g_vk_vtx_copied++; }
    else g_vk_vtx_inplace++;
    memcpy((u8 *)vr_ib.map + vr_ipos, gpu_ibuf, ib);


    if (vr_vbib_cb != cb) { VkDeviceSize z = 0; vkCmdBindVertexBuffers(cb, 0, 1, &vr_vb.buf, &z);
                            if (vc_on == 1) vkCmdBindVertexBuffers(cb, 1, 1, &vc_inst.buf, &z);
                            vkCmdBindIndexBuffer(cb, vr_ib.buf, 0, VK_INDEX_TYPE_UINT32); vr_vbib_cb = cb; }
    uint32_t fi = vr_ipos / 4; int32_t vo = (int32_t)(vr_vpos / (GPU_VW * 4));
    vkCmdDrawIndexed(cb, (uint32_t)gpu_ni, 1, fi, vo, 0);
    if (two) { p = vr_pipe(&vr_g, 0, 2, vr_fs[0], NULL); vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, p); vr_bound_pipe = p;
               vkCmdDrawIndexed(cb, (uint32_t)gpu_ni, 1, fi, vo, 0); g_gpu_dual_states++; }
    { double t3 = perf_now(); g_vk_t_pipe += t1 - t0; g_vk_t_set += t2 - t1; g_vk_t_draw += t3 - t2; g_vk_t_n++; }
    gpuprof_mark(0, (u32)gpu_ni / 3);
    vr_vpos += vb; vr_ipos += (ib + 255) & ~255u;
    g_ring_batches++;
    n_tris += gpu_ni / 3;
    gpu_nv = 0; gpu_ni = 0; gpu_ns = 0;
    if (xring_base + GPU_SCAP > xring_slots) { vr_submit_wait(); xring_base = 0; xring_last = -1; g_xring_wraps++; }
    vr_vtx_aim();


    static int swap = -1; if (swap < 0) swap = getenv("PIPE_TEST_SWAP") && atoi(getenv("PIPE_TEST_SWAP"));
    if (waited && swap) while (!vr_pipe(&vr_g, dual, 0, waited->fs, waited)) { usleep(500); vp_drain(); }
}



static void vkr_clear(int x, int y, int w, int h, int cu, int au, int zu, const float col[4], float z) {
    if (x < 0) { w += x; x = 0; } if (y < 0) { h += y; y = 0; }
    if (x + w > vr_W) w = vr_W - x; if (y + h > vr_H) h = vr_H - y;
    if (w <= 0 || h <= 0 || !(cu || au || zu)) return;
    vr_rp_begin();
    VkClearRect r = {{{x, y}, {(uint32_t)w, (uint32_t)h}}, 0, 1};
    if (cu == au) {
        VkClearAttachment a[2]; int n = 0;
        if (cu) { a[n].aspectMask = VK_IMAGE_ASPECT_COLOR_BIT; a[n].colorAttachment = 0; memcpy(a[n].clearValue.color.float32, col, 16); n++; }
        if (zu) { a[n].aspectMask = VK_IMAGE_ASPECT_DEPTH_BIT; a[n].colorAttachment = 0; a[n].clearValue.depthStencil.depth = z; a[n].clearValue.depthStencil.stencil = 0; n++; }
        vkCmdClearAttachments(vr_cb, (uint32_t)n, a, 1, &r);
        return;
    }
    int k = cu | au << 1 | zu << 2;
    if (!vr_cpipes[k]) {
        VkPipelineColorBlendAttachmentState cb; memset(&cb, 0, sizeof cb);
        cb.colorWriteMask = (cu ? VK_COLOR_COMPONENT_R_BIT | VK_COLOR_COMPONENT_G_BIT | VK_COLOR_COMPONENT_B_BIT : 0) | (au ? VK_COLOR_COMPONENT_A_BIT : 0);
        vr_cpipes[k] = vr_make_pipe(vr_cvs, vr_cfs, vr_cpl, 0, 0, zu, 7, zu, &cb);
        ff.combo++;
    }
    vkCmdBindPipeline(vr_cb, VK_PIPELINE_BIND_POINT_GRAPHICS, vr_cpipes[k]); vr_bound_pipe = vr_cpipes[k];
    vkCmdSetScissor(vr_cb, 0, 1, &r.rect);
    float pc[5] = {col[0], col[1], col[2], col[3], z};
    vkCmdPushConstants(vr_cb, vr_cpl, VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof pc, pc);
    vkCmdDraw(vr_cb, 3, 1, 0, 0);
}


static void vkr_read(VkcImage *im, int x, int gy, int w, int h, void *out) {
    VkCommandBuffer cb = vr_cmd();
    vr_rp_end();
    VkImageLayout keep = im->layout;
    vkc_transition(cb, im, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    VkBufferImageCopy bic = {0, 0, 0, {im->aspect, 0, 0, 1}, {x, gy, 0}, {(uint32_t)w, (uint32_t)h, 1}};
    vkCmdCopyImageToBuffer(cb, im->img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, vr_stage.buf, 1, &bic);
    if (keep != VK_IMAGE_LAYOUT_UNDEFINED) vkc_transition(cb, im, keep);
    vr_submit_wait();
    VkMappedMemoryRange mr = {VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE, NULL, vr_stage.mem, 0, VK_WHOLE_SIZE};
    vkInvalidateMappedMemoryRanges(g_vk.dev, 1, &mr);
    memcpy(out, vr_stage.map, (size_t)w * h * 4);
}


static void vkr_xc_part(int x0, int y0, int w, int h, int line, int clear) {
    int S = gpu_scale, W = vr_W, H = vr_H;
    VkCommandBuffer cb = vr_cmd();
    vr_rp_end();
    VkClearColorValue black = {{0, 0, 0, 1}}; VkImageSubresourceRange rc = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
    if (!vr_xc.img) {
        if (vkc_image(&vr_xc, W, H, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT |
                      VK_IMAGE_USAGE_SAMPLED_BIT, VK_IMAGE_ASPECT_COLOR_BIT)) vr_die("picture image refused");
        clear = 1; xc_fbo = 1;
    }
    vkc_transition(cb, &vr_xc, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    if (clear) vkCmdClearColorImage(cb, vr_xc.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &black, 1, &rc);
    if (x0 < 0) x0 = 0;
    if (w > EFB_W - x0) w = EFB_W - x0;
    if (h > EFB_H - y0) h = EFB_H - y0;
    if (h > EFB_H - line) h = EFB_H - line;
    if (w > 0 && h > 0) {
        vkc_transition(cb, &vr_color, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
        VkImageBlit b = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{x0 * S, H - (y0 + h) * S, 0}, {(x0 + w) * S, H - y0 * S, 1}},
                         {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, H - (line + h) * S, 0}, {w * S, H - line * S, 1}}};
        vkCmdBlitImage(cb, vr_color.img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, vr_xc.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &b, VK_FILTER_NEAREST);
    }
}


extern volatile int gpu_pause_ok;
static VkcImage *vr_shown(void) {
    if (gpu_pause_ok && vr_pause.img) return &vr_pause;
    return gpu_present_xc && vr_xc.img ? &vr_xc : &vr_color;
}
static void vkr_pause_take(void) {
    VkcImage *src = gpu_present_xc && vr_xc.img ? &vr_xc : &vr_color;
    VkCommandBuffer cb = vr_cmd();
    vr_rp_end();
    if (vr_pause.img && (vr_pause.w != src->w || vr_pause.h != src->h)) { vkc_qdrain(); vkDeviceWaitIdle(g_vk.dev); vkc_image_free(&vr_pause); }
    if (!vr_pause.img && vkc_image(&vr_pause, src->w, src->h, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
                                   VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT, VK_IMAGE_ASPECT_COLOR_BIT)) {
        vr_pause.img = VK_NULL_HANDLE; return;
    }
    vkc_transition(cb, src, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    vkc_transition(cb, &vr_pause, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    VkImageBlit b = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, 0, 0}, {src->w, src->h, 1}},
                     {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, 0, 0}, {src->w, src->h, 1}}};
    vkCmdBlitImage(cb, src->img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, vr_pause.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &b, VK_FILTER_NEAREST);
}
static void vkr_show_rgba(int w, int h, const u8 *rgba) {
    vkr_xc_part(0, 0, 0, 0, 0, 0);
    unsigned id = vr_tex_new(w, h, rgba);
    VkcImage *im = &vr_tex[id - 1].im;
    VkCommandBuffer cb = vr_cmd();
    vkc_transition(cb, im, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    vkc_transition(cb, &vr_xc, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    int S = gpu_scale, H = vr_H;
    VkImageBlit b = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, 0, 0}, {w, h, 1}},
                     {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, H, 0}, {w * S, H - h * S, 1}}};
    vkCmdBlitImage(cb, im->img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, vr_xc.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &b, VK_FILTER_LINEAR);
    vkr_free_texture(id);
    int keep = gpu_present_xc; gpu_present_xc = 1; gpu_present(); gpu_present_xc = keep;
}



static VkRenderPass vr_crp;
static VkDescriptorSetLayout vr_cdsl; static VkPipelineLayout vr_cpl2; static VkPipeline vr_cpipe;
static VkShaderModule vr_gvs, vr_gfs; static int vr_c_ubo = -1, vr_c_src = -1, vr_c_off[3]; static u32 vr_c_size;
void vr_copy_init(void) {
    char err[8192]; unsigned *a, *b; size_t na, nb;
    char *vs = vr_replace(gpu_copy_vs, "gl_VertexID", "gl_VertexIndex"); char *vs2 = vr_replace(vs, "gl_VertexID", "gl_VertexIndex");
    if (vkglsl_compile(vs2, gpu_copy_fs, &a, &na, &b, &nb, err, sizeof err)) { fprintf(stderr, "[vk] copy shader error:\n%s\n", err); exit(1); }
    free(vs); free(vs2);
    SpvReflect rf; spv_reflect(b, nb, &rf);
    vr_gvs = vr_module(a, na); vr_gfs = vr_module(b, nb); free(a); free(b);
    vr_c_ubo = rf.ubo_binding; vr_c_src = spv_binding(&rf, "u_src"); vr_c_size = rf.ubo_size;
    vr_c_off[0] = spv_uniform_offset(&rf, "u_a"); vr_c_off[1] = spv_uniform_offset(&rf, "u_b"); vr_c_off[2] = spv_uniform_offset(&rf, "u_c");
    if (vr_c_ubo < 0 || vr_c_src < 0 || vr_c_off[0] < 0 || vr_c_off[1] < 0 || vr_c_off[2] < 0) vr_die("copy shader resources not found");
    VkDescriptorSetLayoutBinding lb[2] = {
        {(uint32_t)vr_c_ubo, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL},
        {(uint32_t)vr_c_src, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL}};
    VkDescriptorSetLayoutCreateInfo dl = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, NULL, 0, 2, lb};
    if (vkCreateDescriptorSetLayout(g_vk.dev, &dl, NULL, &vr_cdsl) != VK_SUCCESS) vr_die("copy layout refused");
    VkPipelineLayoutCreateInfo pl = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, NULL, 0, 1, &vr_cdsl, 0, NULL};
    if (vkCreatePipelineLayout(g_vk.dev, &pl, NULL, &vr_cpl2) != VK_SUCCESS) vr_die("copy layout refused");
    VkAttachmentDescription at = {0, VK_FORMAT_R8G8B8A8_UNORM, VK_SAMPLE_COUNT_1_BIT, VK_ATTACHMENT_LOAD_OP_DONT_CARE, VK_ATTACHMENT_STORE_OP_STORE,
        VK_ATTACHMENT_LOAD_OP_DONT_CARE, VK_ATTACHMENT_STORE_OP_DONT_CARE, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
    VkAttachmentReference cr = {0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
    VkSubpassDescription sp = {0, VK_PIPELINE_BIND_POINT_GRAPHICS, 0, NULL, 1, &cr, NULL, NULL, 0, NULL};
    VkRenderPassCreateInfo rp = {VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO, NULL, 0, 1, &at, 1, &sp, 0, NULL};
    if (vkCreateRenderPass(g_vk.dev, &rp, NULL, &vr_crp) != VK_SUCCESS) vr_die("copy render pass refused");
    VkPipelineColorBlendAttachmentState cb; memset(&cb, 0, sizeof cb); cb.colorWriteMask = 15;
    VkRenderPass keep = vr_rp; vr_rp = vr_crp;
    VkPipeline p = vr_make_pipe(vr_gvs, vr_gfs, vr_cpl2, 0, 0, 0, 7, 0, &cb);
    ff.combo++;
    vr_rp = keep; vr_cpipe = p;
}
static unsigned vkr_copy_target(int w, int h) {
    if (!vr_cpipe) vr_copy_init();
    int slot = -1;
    for (int i = 0; i < vr_ntex; i++) if (!vr_tex[i].live) { int queued = 0; for (int k = 0; k < vr_nfree; k++) queued |= vr_freeq[k].id == (unsigned)i + 1; if (!queued) { slot = i; break; } }
    if (slot < 0) { if (vr_ntex == VR_TEX_MAX) vr_die("too many textures"); if (!vr_tex) vr_tex = calloc(VR_TEX_MAX, sizeof *vr_tex); slot = vr_ntex++; }
    VkcImage *im = &vr_tex[slot].im;
    if (vkc_image(im, w, h, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT,
                  VK_IMAGE_ASPECT_COLOR_BIT)) vr_die("copy texture refused");
    VkFramebufferCreateInfo fb = {VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO, NULL, 0, vr_crp, 1, &im->view, (uint32_t)w, (uint32_t)h, 1};
    if (vkCreateFramebuffer(g_vk.dev, &fb, NULL, &vr_tex[slot].fb) != VK_SUCCESS) vr_die("copy framebuffer refused");
    vr_tex[slot].live = 1;
    return (unsigned)slot + 1;
}

static void vkr_copy_draw(unsigned id, const int ua[4], const int ub[4], const int uc[4], int vw, int vh, const float *clr) {
    VkcImage *dst = &vr_tex[id - 1].im, *src = ua[3] ? &vr_depth : &vr_color;
    VrSlot *S = &vr_slot[vr_cur];
    if (vr_upos + vr_ubo_step > vr_ub.size || vr_sets >= 4096) vr_submit(0, VK_NULL_HANDLE, VK_NULL_HANDLE);
    VkCommandBuffer cb = vr_cmd();
    vr_rp_end();
    vkc_transition(cb, src, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    vkc_transition(cb, dst, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
    u8 *d = (u8 *)vr_ub.map + vr_upos; memset(d, 0, vr_c_size);
    memcpy(d + vr_c_off[0], ua, 16); memcpy(d + vr_c_off[1], ub, 16); memcpy(d + vr_c_off[2], uc, 16);
    uint32_t off = vr_upos; vr_upos += vr_ubo_step;
    VkDescriptorSet set; VkDescriptorSetAllocateInfo ai = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, NULL, S->pool, 1, &vr_cdsl};
    if (vkAllocateDescriptorSets(g_vk.dev, &ai, &set) != VK_SUCCESS) vr_die("descriptor set refused");
    vr_sets++;
    VkDescriptorBufferInfo bi = {vr_ub.buf, 0, vr_c_size};
    VkDescriptorImageInfo ii = {vr_samp[0], src->view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
    VkWriteDescriptorSet w[2] = {
        {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, set, (uint32_t)vr_c_ubo, 0, 1, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, NULL, &bi, NULL},
        {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, set, (uint32_t)vr_c_src, 0, 1, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, &ii, NULL, NULL}};
    vkUpdateDescriptorSets(g_vk.dev, 2, w, 0, NULL);
    VkRenderPassBeginInfo rb = {VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, NULL, vr_crp, vr_tex[id - 1].fb, {{0, 0}, {(uint32_t)dst->w, (uint32_t)dst->h}}, 0, NULL};
    vkCmdBeginRenderPass(cb, &rb, VK_SUBPASS_CONTENTS_INLINE);
    if (clr) { VkClearAttachment ca = {VK_IMAGE_ASPECT_COLOR_BIT, 0, {{{clr[0], clr[1], clr[2], clr[3]}}}};
               VkClearRect cr = {{{0, 0}, {(uint32_t)dst->w, (uint32_t)dst->h}}, 0, 1};
               vkCmdClearAttachments(cb, 1, &ca, 1, &cr); }
    if (vw <= 0 || vw > dst->w) vw = dst->w; if (vh <= 0 || vh > dst->h) vh = dst->h;
    VkViewport vp = {0, 0, (float)vw, (float)vh, 0, 1}; VkRect2D sc = {{0, 0}, {(uint32_t)vw, (uint32_t)vh}};
    vkCmdSetViewport(cb, 0, 1, &vp); vkCmdSetScissor(cb, 0, 1, &sc);
    vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, vr_cpipe);
    vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, vr_cpl2, 0, 1, &set, 1, &off);
    vkCmdDraw(cb, 3, 1, 0, 0);
    vkCmdEndRenderPass(cb);
    vkc_transition(cb, dst, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    vr_bound_pipe = VK_NULL_HANDLE; vr_set_valid = 0;
}



static VkDescriptorSetLayout vr_pdsl; static VkPipelineLayout vr_ppl; static VkPipeline vr_ppipe; static int vr_pfail;
static int vr_p_ubo = -1, vr_p_src = -1, vr_p_off[2]; static u32 vr_p_size;
int vr_pal_init(void) {
    if (vr_ppipe || vr_pfail) return vr_ppipe != VK_NULL_HANDLE;
    if (!vr_cpipe) vr_copy_init();
    char err[8192]; unsigned *a, *b; size_t na, nb;
    char *vs = vr_replace(gpu_copy_vs, "gl_VertexID", "gl_VertexIndex"); char *vs2 = vr_replace(vs, "gl_VertexID", "gl_VertexIndex");
    int bad = vkglsl_compile(vs2, gpu_pal_fs, &a, &na, &b, &nb, err, sizeof err);
    free(vs); free(vs2);
    if (bad) { vr_pfail = 1; fprintf(stderr, "[vk] palette shader error (copies read as colour-index textures go through RAM):\n%s\n", err); return 0; }
    SpvReflect rf; spv_reflect(b, nb, &rf);
    VkShaderModule m1 = vr_module(a, na), m2 = vr_module(b, nb); free(a); free(b);
    vr_p_ubo = rf.ubo_binding; vr_p_src = spv_binding(&rf, "u_src"); vr_p_size = rf.ubo_size;
    vr_p_off[0] = spv_uniform_offset(&rf, "u_a"); vr_p_off[1] = spv_uniform_offset(&rf, "u_pal");
    if (vr_p_ubo < 0 || vr_p_src < 0 || vr_p_off[0] < 0 || vr_p_off[1] < 0 || vr_p_size > vr_ubo_step || (u32)vr_p_off[1] + 1024 > vr_p_size) {
        vr_pfail = 1; fprintf(stderr, "[vk] palette shader resources not as expected (ubo %d src %d size %u step %u): copies read as colour-index textures go through RAM\n",
                              vr_p_ubo, vr_p_src, vr_p_size, (unsigned)vr_ubo_step); return 0; }
    VkDescriptorSetLayoutBinding lb[2] = {
        {(uint32_t)vr_p_ubo, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL},
        {(uint32_t)vr_p_src, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL}};
    VkDescriptorSetLayoutCreateInfo dl = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, NULL, 0, 2, lb};
    if (vkCreateDescriptorSetLayout(g_vk.dev, &dl, NULL, &vr_pdsl) != VK_SUCCESS) vr_die("palette layout refused");
    VkPipelineLayoutCreateInfo pl = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, NULL, 0, 1, &vr_pdsl, 0, NULL};
    if (vkCreatePipelineLayout(g_vk.dev, &pl, NULL, &vr_ppl) != VK_SUCCESS) vr_die("palette layout refused");
    VkPipelineColorBlendAttachmentState cb; memset(&cb, 0, sizeof cb); cb.colorWriteMask = 15;
    VkRenderPass keep = vr_rp; vr_rp = vr_crp;
    vr_ppipe = vr_make_pipe(m1, m2, vr_ppl, 0, 0, 0, 7, 0, &cb);
    ff.combo++;
    vr_rp = keep;
    return 1;
}
static int vkr_pal_draw(unsigned id, unsigned srcid, int mode, const u32 *pal, int w, int h) {
    if (!vr_pal_init()) return 0;
    if (!srcid || (int)srcid > vr_ntex || !vr_tex[srcid - 1].live) return 0;
    VkcImage *dst = &vr_tex[id - 1].im, *src = &vr_tex[srcid - 1].im;
    VrSlot *S = &vr_slot[vr_cur];
    if (vr_upos + vr_ubo_step > vr_ub.size || vr_sets >= 4096) vr_submit(0, VK_NULL_HANDLE, VK_NULL_HANDLE);
    VkCommandBuffer cb = vr_cmd();
    vr_rp_end();
    vkc_transition(cb, src, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    vkc_transition(cb, dst, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
    u8 *d = (u8 *)vr_ub.map + vr_upos; memset(d, 0, vr_p_size);
    int ua[4] = {mode, 0, 0, 0}; memcpy(d + vr_p_off[0], ua, 16); memcpy(d + vr_p_off[1], pal, 1024);
    uint32_t off = vr_upos; vr_upos += vr_ubo_step;
    VkDescriptorSet set; VkDescriptorSetAllocateInfo ai = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, NULL, S->pool, 1, &vr_pdsl};
    if (vkAllocateDescriptorSets(g_vk.dev, &ai, &set) != VK_SUCCESS) vr_die("descriptor set refused");
    vr_sets++;
    VkDescriptorBufferInfo bi = {vr_ub.buf, 0, vr_p_size};
    VkDescriptorImageInfo ii = {vr_samp[0], src->view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
    VkWriteDescriptorSet wr[2] = {
        {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, set, (uint32_t)vr_p_ubo, 0, 1, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, NULL, &bi, NULL},
        {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, set, (uint32_t)vr_p_src, 0, 1, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, &ii, NULL, NULL}};
    vkUpdateDescriptorSets(g_vk.dev, 2, wr, 0, NULL);
    VkRenderPassBeginInfo rb = {VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, NULL, vr_crp, vr_tex[id - 1].fb, {{0, 0}, {(uint32_t)dst->w, (uint32_t)dst->h}}, 0, NULL};
    vkCmdBeginRenderPass(cb, &rb, VK_SUBPASS_CONTENTS_INLINE);
    VkViewport vp = {0, 0, (float)w, (float)h, 0, 1}; VkRect2D sc = {{0, 0}, {(uint32_t)w, (uint32_t)h}};
    vkCmdSetViewport(cb, 0, 1, &vp); vkCmdSetScissor(cb, 0, 1, &sc);
    vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, vr_ppipe);
    vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, vr_ppl, 0, 1, &set, 1, &off);
    vkCmdDraw(cb, 3, 1, 0, 0);
    vkCmdEndRenderPass(cb);
    vkc_transition(cb, dst, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    vr_bound_pipe = VK_NULL_HANDLE; vr_set_valid = 0;
    return 1;
}
static void vkr_read_tex(unsigned id, int x, int y, int w, int h, void *out) {
    if (!id || (int)id > vr_ntex || !vr_tex[id - 1].live) { memset(out, 0, (size_t)w * h * 4); return; }
    vkr_read(&vr_tex[id - 1].im, x, y, w, h, out);
}






static VkcImage vr_pfin, vr_pfout; static VkFramebuffer vr_pffb;
static VkPipeline vr_pfpipe[8]; static int vr_pffail[8], vr_pfub[8] = {-1, -1, -1, -1, -1, -1, -1, -1}, vr_pfsrc[8], vr_pfoff[8][5]; static u32 vr_pfsize[8];
static VkDescriptorSetLayout vr_pfdsl[8]; static VkPipelineLayout vr_pfpl[8];
static int vr_pf_build(int f, const char *vs_src, const char *fs_src) {
    if (vr_pfpipe[f] || vr_pffail[f]) return vr_pfpipe[f] != VK_NULL_HANDLE;
    if (!vr_cpipe) vr_copy_init();
    char err[8192]; unsigned *a, *b; size_t na, nb;
    char *vs = strstr(vs_src, "gl_VertexID") ? vr_replace(vs_src, "gl_VertexID", "gl_VertexIndex") : strdup(vs_src);
    while (strstr(vs, "gl_VertexID")) { char *t = vr_replace(vs, "gl_VertexID", "gl_VertexIndex"); free(vs); vs = t; }
    int bad = vkglsl_compile(vs, fs_src, &a, &na, &b, &nb, err, sizeof err);
    free(vs);
    if (bad) { vr_pffail[f] = 1; fprintf(stderr, "[filter] picture filter %d could not be built for Vulkan - showing the picture unfiltered\n%s\n", f, err); return 0; }
    SpvReflect rf; spv_reflect(b, nb, &rf);
    VkShaderModule mv = vr_module(a, na), mf = vr_module(b, nb); free(a); free(b);
    static const char *un[5] = {"insz", "outsz", "str", "adj1", "adj2"};
    vr_pfub[f] = rf.ubo_binding; vr_pfsrc[f] = spv_binding(&rf, "src"); vr_pfsize[f] = rf.ubo_size;
    for (int i = 0; i < 5; i++) vr_pfoff[f][i] = spv_uniform_offset(&rf, un[i]);
    if (vr_pfub[f] < 0 || vr_pfsrc[f] < 0) { vr_pffail[f] = 1; fprintf(stderr, "[filter] picture filter %d: shader resources not found - unfiltered\n", f); return 0; }
    VkDescriptorSetLayoutBinding lb[2] = {
        {(uint32_t)vr_pfub[f], VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL},
        {(uint32_t)vr_pfsrc[f], VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL}};
    VkDescriptorSetLayoutCreateInfo dl = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, NULL, 0, 2, lb};
    if (vkCreateDescriptorSetLayout(g_vk.dev, &dl, NULL, &vr_pfdsl[f]) != VK_SUCCESS) { vr_pffail[f] = 1; return 0; }
    VkPipelineLayoutCreateInfo pl = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, NULL, 0, 1, &vr_pfdsl[f], 0, NULL};
    if (vkCreatePipelineLayout(g_vk.dev, &pl, NULL, &vr_pfpl[f]) != VK_SUCCESS) { vr_pffail[f] = 1; return 0; }
    VkPipelineColorBlendAttachmentState cb; memset(&cb, 0, sizeof cb); cb.colorWriteMask = 15;
    VkRenderPass keep = vr_rp; vr_rp = vr_crp;
    vr_pfpipe[f] = vr_make_pipe(mv, mf, vr_pfpl[f], 0, 0, 0, 7, 0, &cb);
    ff.combo++;
    vr_rp = keep;
    return 1;
}




VkImage vkr_filter_run(VkCommandBuffer *cbp, int f, float str, const float *adj, const char *vs_src, const char *fs_src,
                       int sx, int sy, int sw, int sh, int dw, int dh) {
    if (f <= 0 || f >= 8 || !fs_src || sw <= 0 || sh <= 0 || dw <= 0 || dh <= 0 || !vr_pf_build(f, vs_src, fs_src)) return VK_NULL_HANDLE;
    if (vr_upos + vr_ubo_step > vr_ub.size || vr_sets >= 4096) { vr_submit(0, VK_NULL_HANDLE, VK_NULL_HANDLE); *cbp = vr_cmd(); }
    VkCommandBuffer cb = *cbp;
    VkcImage *src = vr_shown();
    if (vr_pfin.w != sw || vr_pfin.h != sh || vr_pfout.w != dw || vr_pfout.h != dh) {
        if (vr_pfin.img || vr_pfout.img) {

            vkc_qdrain(); vkDeviceWaitIdle(g_vk.dev);
            if (vr_pffb) vkDestroyFramebuffer(g_vk.dev, vr_pffb, NULL), vr_pffb = VK_NULL_HANDLE;
            if (vr_pfin.img) vkc_image_free(&vr_pfin);
            if (vr_pfout.img) vkc_image_free(&vr_pfout);
        }
        if (vkc_image(&vr_pfin, sw, sh, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT, VK_IMAGE_ASPECT_COLOR_BIT) ||
            vkc_image(&vr_pfout, dw, dh, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT, VK_IMAGE_ASPECT_COLOR_BIT)) {
            fprintf(stderr, "[filter] the Vulkan driver refused the picture filter images - unfiltered\n"); vr_pffail[f] = 1; return VK_NULL_HANDLE; }
        VkFramebufferCreateInfo fb = {VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO, NULL, 0, vr_crp, 1, &vr_pfout.view, (uint32_t)dw, (uint32_t)dh, 1};
        if (vkCreateFramebuffer(g_vk.dev, &fb, NULL, &vr_pffb) != VK_SUCCESS) { vr_pffail[f] = 1; return VK_NULL_HANDLE; }
    }
    vr_rp_end();
    vkc_transition(cb, src, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    vkc_transition(cb, &vr_pfin, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    VkImageCopy ic = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {sx, sy, 0}, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {0, 0, 0}, {(uint32_t)sw, (uint32_t)sh, 1}};
    vkCmdCopyImage(cb, src->img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, vr_pfin.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &ic);
    vkc_transition(cb, &vr_pfin, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    vkc_transition(cb, &vr_pfout, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
    VrSlot *S = &vr_slot[vr_cur];
    u8 *d = (u8 *)vr_ub.map + vr_upos; memset(d, 0, vr_pfsize[f]);
    float in2[2] = {(float)sw, (float)sh}, out2[2] = {(float)dw, (float)dh};
    if (vr_pfoff[f][0] >= 0) memcpy(d + vr_pfoff[f][0], in2, 8);
    if (vr_pfoff[f][1] >= 0) memcpy(d + vr_pfoff[f][1], out2, 8);
    if (vr_pfoff[f][2] >= 0) memcpy(d + vr_pfoff[f][2], &str, 4);
    if (adj) { if (vr_pfoff[f][3] >= 0) memcpy(d + vr_pfoff[f][3], adj, 16); if (vr_pfoff[f][4] >= 0) memcpy(d + vr_pfoff[f][4], adj + 4, 16); }
    uint32_t off = vr_upos; vr_upos += vr_ubo_step;
    VkDescriptorSet set; VkDescriptorSetAllocateInfo ai = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, NULL, S->pool, 1, &vr_pfdsl[f]};
    if (vkAllocateDescriptorSets(g_vk.dev, &ai, &set) != VK_SUCCESS) return VK_NULL_HANDLE;
    vr_sets++;
    VkDescriptorBufferInfo bi = {vr_ub.buf, 0, vr_pfsize[f]};
    VkDescriptorImageInfo ii = {vr_samp[16], vr_pfin.view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
    VkWriteDescriptorSet w[2] = {
        {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, set, (uint32_t)vr_pfub[f], 0, 1, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, NULL, &bi, NULL},
        {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, set, (uint32_t)vr_pfsrc[f], 0, 1, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, &ii, NULL, NULL}};
    vkUpdateDescriptorSets(g_vk.dev, 2, w, 0, NULL);
    VkRenderPassBeginInfo rb = {VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, NULL, vr_crp, vr_pffb, {{0, 0}, {(uint32_t)dw, (uint32_t)dh}}, 0, NULL};
    vkCmdBeginRenderPass(cb, &rb, VK_SUBPASS_CONTENTS_INLINE);
    VkViewport vp = {0, 0, (float)dw, (float)dh, 0, 1}; VkRect2D sc = {{0, 0}, {(uint32_t)dw, (uint32_t)dh}};
    vkCmdSetViewport(cb, 0, 1, &vp); vkCmdSetScissor(cb, 0, 1, &sc);
    vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, vr_pfpipe[f]);
    vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, vr_pfpl[f], 0, 1, &set, 1, &off);
    vkCmdDraw(cb, 3, 1, 0, 0);
    vkCmdEndRenderPass(cb);
    vkc_transition(cb, &vr_pfout, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    vr_bound_pipe = VK_NULL_HANDLE; vr_set_valid = 0;
    return vr_pfout.img;
}




#define VR_AQ_N 96
static VkcBuffer vr_aq[VR_AQ_N];
unsigned long long vkr_async_read(int slot, int depth, int x, int gy, int w, int h) {
    VkDeviceSize bytes = (VkDeviceSize)w * h * 4;
    if (slot < 0 || slot >= VR_AQ_N || w <= 0 || h <= 0) return 0;
    if (vr_aq[slot].size < bytes) {
        if (vr_aq[slot].buf) vkc_buffer_free(&vr_aq[slot]);
        if (vkc_buffer(&vr_aq[slot], bytes, VK_BUFFER_USAGE_TRANSFER_DST_BIT, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_CACHED_BIT,
                       VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) { memset(&vr_aq[slot], 0, sizeof vr_aq[slot]); return 0; }
    }
    VkCommandBuffer cb = vr_cmd();
    vr_rp_end();
    VkcImage *im = depth ? &vr_depth : &vr_color;
    VkImageLayout keep = im->layout;
    vkc_transition(cb, im, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    VkBufferImageCopy bic = {0, 0, 0, {im->aspect, 0, 0, 1}, {x, gy, 0}, {(uint32_t)w, (uint32_t)h, 1}};
    vkCmdCopyImageToBuffer(cb, im->img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, vr_aq[slot].buf, 1, &bic);
    if (keep != VK_IMAGE_LAYOUT_UNDEFINED) vkc_transition(cb, im, keep);
    if (!(vr_nowait_on() && vr_submit_part()))
        vr_submit(0, VK_NULL_HANDLE, VK_NULL_HANDLE);
    return vr_sub;
}
int vkr_async_done(unsigned long long ser) {
    if (!ser || vr_done >= ser) return 1;
    if (vr_part_pending(ser)) return 0;
    for (int k = 0; k < VR_NF; k++)
        if (vr_slot[k].busy && vr_slot[k].serial <= ser && !vkc_fence_done(vr_slot[k].fence)) return 0;
    return 1;
}
const void *vkr_async_map(int slot, unsigned long long ser) {
    if (slot < 0 || slot >= VR_AQ_N || !vr_aq[slot].map || !ser) return NULL;
    if (vr_done < ser) { vr_part_wait(ser); for (int k = 0; k < VR_NF; k++) if (vr_slot[k].busy && vr_slot[k].serial <= ser) vr_slot_wait(k); }
    VkMappedMemoryRange mr = {VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE, NULL, vr_aq[slot].mem, 0, VK_WHOLE_SIZE};
    vkInvalidateMappedMemoryRanges(g_vk.dev, 1, &mr);
    return vr_aq[slot].map;
}





unsigned long long vkr_peek_read(int slot, int depth, int x, int gy) {
    if (slot < 0 || slot >= VR_AQ_N) return 0;
    if (vr_aq[slot].size < 16 &&
        vkc_buffer(&vr_aq[slot], 16, VK_BUFFER_USAGE_TRANSFER_DST_BIT, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_CACHED_BIT,
                   VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) { memset(&vr_aq[slot], 0, sizeof vr_aq[slot]); return 0; }
    VkCommandBuffer cb = vr_cmd();
    vr_rp_end();
    VkcImage *im = depth ? &vr_depth : &vr_color;
    VkImageLayout keep = im->layout;
    vkc_transition(cb, im, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    VkBufferImageCopy bic = {0, 0, 0, {im->aspect, 0, 0, 1}, {x, gy, 0}, {1, 1, 1}};
    vkCmdCopyImageToBuffer(cb, im->img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, vr_aq[slot].buf, 1, &bic);
    if (keep != VK_IMAGE_LAYOUT_UNDEFINED) vkc_transition(cb, im, keep);
    return vr_sub + 1;
}
int vkr_peek_done(unsigned long long ser) { return ser && ser <= vr_sub && vkr_async_done(ser); }


int vkr_peek_kick(unsigned long long ser) { if (!ser || ser <= vr_sub) return 0; vr_submit(0, VK_NULL_HANDLE, VK_NULL_HANDLE); return 1; }
const void *vkr_peek_map(int slot, unsigned long long ser) {
    if (ser > vr_sub) vr_submit(0, VK_NULL_HANDLE, VK_NULL_HANDLE);
    return vkr_async_map(slot, ser);
}

int vkr_filter_test(int f, float str, const float *adj, const char *vs_src, const char *fs_src, int dw, int dh, void *out) {
    if (!vkr) return 0;
    VkCommandBuffer cb = vr_cmd();
    VkcImage *src = gpu_present_xc && vr_xc.img ? &vr_xc : &vr_color;
    if (!vkr_filter_run(&cb, f, str, adj, vs_src, fs_src, 0, 0, src->w, src->h, dw, dh)) return 0;
    int rows = (int)(vr_stage.size / ((VkDeviceSize)dw * 4)); if (rows < 1) return 0;
    for (int y = 0; y < dh; y += rows)
        vkr_read(&vr_pfout, 0, y, dw, y + rows > dh ? dh - y : rows, (u8 *)out + (size_t)y * dw * 4);
    return 1;
}
static void vkr_stats(void) {
    vkc_mem_report();
    fprintf(stderr, "[vk] screen copies sent without waiting: %llu (VK_COPY_NOWAIT %s, v1.99s D3); no free part %llu\n", g_vk_parts,
            vr_nowait_on() ? "1: on" : "off: each waited for the older frame", g_vk_parts_full);
    fprintf(stderr, "[vk] frames whose drawing went to the card before the wait for a free screen picture: %llu (VK_PRESENT_EARLY %s, v2.00p)\n",
            g_vk_early, vkr_present_early_on() ? "1: on" : "off");
    fprintf(stderr, "[vk] %llu frames; draws: %llu by per-effect shaders, %llu by the ubershader; effects built %llu (%llu failed); "
            "%llu waits for an older frame, %llu waited texture uploads; %d pipelines\n", g_vk_frames, g_vk_spec_draws, g_vk_uber_draws,
            g_vk_spec_built, g_vk_spec_failed, g_vk_waits, g_vk_upload_sync, vr_npipes);
    fprintf(stderr, "[vk] texture sets: %llu made, %llu reused within a submission (v2.01w)\n", g_vk_set_made, g_vk_set_reuse);


    fprintf(stderr, "[vk] GX thread time (02 #817): waiting for the card %.0f ms in %llu waits (%.2f ms a frame); new textures %llu at "
            "%.0f us each (image + memory %.0f us); state changes %llu at %.1f us each\n", g_vk_t_wait * 1e3, g_vk_waits,
            g_vk_frames ? g_vk_t_wait * 1e3 / g_vk_frames : 0.0, g_vk_n_newtex, g_vk_n_newtex ? g_vk_t_newtex * 1e6 / g_vk_n_newtex : 0.0,
            g_vk_n_newtex ? g_vk_t_newimg * 1e6 / g_vk_n_newtex : 0.0, g_vk_n_apply, g_vk_n_apply ? g_vk_t_apply * 1e6 / g_vk_n_apply : 0.0);
    if (g_vk_t_n) fprintf(stderr, "[vk] draw time on the GX thread: %llu draws, per draw %.2f us pipeline choice, %.2f us texture set, "
                          "%.2f us vertices + recording (v2.01w)\n", g_vk_t_n, g_vk_t_pipe * 1e6 / g_vk_t_n, g_vk_t_set * 1e6 / g_vk_t_n,
                          g_vk_t_draw * 1e6 / g_vk_t_n);
    fprintf(stderr, "[vk] vertices decoded straight into the stream: %llu draws, copied there %llu, batches moved to a new stream %llu "
            "(VK_VTX_DIRECT %s%s, 02 #819)\n", g_vk_vtx_inplace, g_vk_vtx_copied, g_vk_vtx_carried, vr_direct > 0 ? "on" : "off",
            vr_direct > 0 ? "" : (vr_vb.flags & VK_MEMORY_PROPERTY_HOST_CACHED_BIT) || !vr_direct_want() ? "" : ": no cached memory for it");
    fprintf(stderr, "[vk] blended constant-alpha draws: %llu of %llu with dual-source blending, %llu drawn twice (colour, then alpha)%s\n",
            g_vk_dual_draws, g_vk_dal_draws, g_vk_two_draws, g_vk_dual_draws + g_vk_two_draws == g_vk_dal_draws ? "" : " - SOME WITH NEITHER (wrong alpha)");

    fprintf(stderr, "[vk] per-effect shaders: %d effects, %llu built (%llu from saved SPIR-V), %llu from earlier sessions, "
            "%llu failed; pipeline cache saved %llu time(s) while running\n", vs_n, g_vk_spec_built, g_vk_spec_from_spv,
            g_vk_spec_cached, g_vk_spec_failed, g_vk_pcache_saves);
    fprintf(stderr, "[vk] effect pipelines (D2): %llu built on the shader thread (%llu pre-warmed of %llu remembered set-ups); "
            "%llu draws by the ubershader while theirs was built (%s); %llu program changes mid-state, %llu uniform blocks refilled\n",
            g_vk_pipe_bg, g_vk_pipe_prewarm, g_vk_pipe_cached, g_vk_pipe_ubdraws, vp_async > 0 ? "on" : "off: built on first use",
            g_vk_pipe_midswitch, g_vk_pipe_midrefill);
}


void (*render_vk_present)(void) = 0;
int vkr_window_init(PFN_vkGetInstanceProcAddr gip, const char *const *exts, unsigned n) {
    if (vkc_init(gip, exts, n)) return -1;
    vkr = 1;
    return 0;
}
VkCommandBuffer vkr_frame_begin(VkImage *src, int *w, int *h) {
    VkCommandBuffer cb = vr_cmd();
    vr_rp_end();
    VkcImage *im = vr_shown();
    vkc_transition(cb, im, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    *src = im->img; *w = im->w; *h = im->h;
    return cb;
}


void vkr_shown_size(int *w, int *h) { VkcImage *im = vr_shown(); *w = im->w; *h = im->h; }


static VkcImage vr_lum; static VkcBuffer vr_lumb; static unsigned long long vr_lum_ser; static int vr_lum_busy, vr_lum_bad;
int vkr_lum_request(int x, int gy, int w, int h) {
    if (vr_lum_busy || vr_lum_bad) return 0;
    VkcImage *im = vr_shown();
    if (w <= 0 || h <= 0 || x < 0 || gy < 0 || x + w > im->w || gy + h > im->h) return 0;
    if (!vr_lum.img) {
        if (vkc_image(&vr_lum, 64, 36, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT, VK_IMAGE_ASPECT_COLOR_BIT)
            || vkc_buffer(&vr_lumb, 64 * 36 * 4, VK_BUFFER_USAGE_TRANSFER_DST_BIT, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_CACHED_BIT,
                          VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) {
            vr_lum_bad = 1; fprintf(stderr, "[picture] Auto while playing: no small image on this card - off\n"); return 0; }
    }
    VkCommandBuffer cb = vr_cmd();
    vr_rp_end();
    VkImageLayout keep = im->layout;
    vkc_transition(cb, im, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    vkc_transition(cb, &vr_lum, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    VkImageBlit b = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{x, gy, 0}, {x + w, gy + h, 1}},
                     {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, 0, 0}, {64, 36, 1}}};
    vkCmdBlitImage(cb, im->img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, vr_lum.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &b, VK_FILTER_LINEAR);
    vkc_transition(cb, &vr_lum, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    VkBufferImageCopy bic = {0, 0, 0, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {0, 0, 0}, {64, 36, 1}};
    vkCmdCopyImageToBuffer(cb, vr_lum.img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, vr_lumb.buf, 1, &bic);
    if (keep != VK_IMAGE_LAYOUT_UNDEFINED) vkc_transition(cb, im, keep);
    vr_lum_ser = vr_sub + 1; vr_lum_busy = 1;
    return 1;
}
int vkr_lum_take(unsigned char *out) {
    if (!vr_lum_busy || vr_done < vr_lum_ser) return 0;
    VkMappedMemoryRange mr = {VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE, NULL, vr_lumb.mem, 0, VK_WHOLE_SIZE};
    vkInvalidateMappedMemoryRanges(g_vk.dev, 1, &mr);
    memcpy(out, vr_lumb.map, 64 * 36 * 4);
    vr_lum_busy = 0;
    return 1;
}
int vkr_read_shown(int x, int gy, int w, int h, void *out) {
    VkcImage *im = vr_shown();
    if (w <= 0 || h <= 0 || x < 0 || gy < 0 || x + w > im->w || gy + h > im->h) return 0;
    vkr_read(im, x, gy, w, h, out);
    return 1;
}











static int vr_early = -1; unsigned long long g_vk_early;
static int vkr_present_early_on(void) { if (vr_early < 0) { const char *e = getenv("VK_PRESENT_EARLY"); vr_early = e && atoi(e) > 0; } return vr_early; }
void vkr_frame_flush(void) {
    if (!vkr_present_early_on() || (!vr_cb && !vr_slot[vr_cur].ucb)) return;
    if (vr_submit_part()) g_vk_early++;
}
void vkr_frame_end(VkSemaphore wait, VkSemaphore sig) { vr_submit(0, wait, sig); g_vk_frames++; g_gpu_time_frames++; as_gpu_frame(); }
static void vkr_present(void) {
    if (render_vk_present && !jump_ff_skip()) render_vk_present();
    else { vkr_frame_flush();
           vr_submit(0, VK_NULL_HANDLE, VK_NULL_HANDLE); g_vk_frames++; g_gpu_time_frames++; as_gpu_frame(); }
    memset(&ff, 0, sizeof ff);
}
#endif
