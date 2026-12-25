











#ifdef SENTINEL_VK
#include "vk_core.h"
int vkr_window_init(PFN_vkGetInstanceProcAddr gip, const char *const *exts, unsigned n);
VkCommandBuffer vkr_frame_begin(VkImage *src, int *w, int *h);
void vkr_frame_end(VkSemaphore wait, VkSemaphore sig);
void vkr_frame_flush(void);
extern void (*render_vk_present)(void);
void render_xfb_view(int ww, int wh, int *xw, int *xh, int d[4]);
int vkr_read_shown(int x, int gy, int w, int h, void *out);
int vkr_lum_request(int x, int gy, int w, int h); int vkr_lum_take(unsigned char *out);
void vkr_shown_size(int *w, int *h);
VkImage vkr_filter_run(VkCommandBuffer *cbp, int f, float str, const float *adj, const char *vs_src, const char *fs_src, int sx, int sy, int sw, int sh, int dw, int dh);

static VkSurfaceKHR vkw_surf;
static VkSwapchainKHR vkw_sc;
static VkImage vkw_img[8]; static uint32_t vkw_n; static VkFormat vkw_fmt; static VkExtent2D vkw_ext;
static VkSemaphore vkw_acq[3], vkw_done[8]; static unsigned vkw_fno;
static VkPresentModeKHR vkw_mode;
static PFN_vkGetPhysicalDeviceSurfaceSupportKHR p_SurfSupport;
static PFN_vkGetPhysicalDeviceSurfaceCapabilitiesKHR p_SurfCaps;
static PFN_vkGetPhysicalDeviceSurfaceFormatsKHR p_SurfFormats;
static PFN_vkGetPhysicalDeviceSurfacePresentModesKHR p_SurfModes;
static PFN_vkCreateSwapchainKHR p_CreateSwapchain;
static PFN_vkDestroySwapchainKHR p_DestroySwapchain;
static PFN_vkGetSwapchainImagesKHR p_GetSwapchainImages;
static PFN_vkAcquireNextImageKHR p_AcquireNextImage;
static PFN_vkQueuePresentKHR p_QueuePresent;
static PFN_vkCreateSemaphore p_CreateSemaphore;
static PFN_vkDestroySemaphore p_DestroySemaphore;

static int vkw_swapchain(void) {
    vkc_qdrain(); vkDeviceWaitIdle(g_vk.dev);
    VkSurfaceCapabilitiesKHR caps; p_SurfCaps(g_vk.pd, vkw_surf, &caps);
    int ww, wh; SDL_Vulkan_GetDrawableSize(win, &ww, &wh);
    VkExtent2D ext = caps.currentExtent.width != 0xFFFFFFFFu ? caps.currentExtent : (VkExtent2D){(uint32_t)ww, (uint32_t)wh};
    if (!ext.width || !ext.height) return 1;
    uint32_t nf = 0; p_SurfFormats(g_vk.pd, vkw_surf, &nf, NULL);
    VkSurfaceFormatKHR fm[32]; if (nf > 32) nf = 32; p_SurfFormats(g_vk.pd, vkw_surf, &nf, fm);
    VkSurfaceFormatKHR f = fm[0];
    for (uint32_t i = 0; i < nf; i++) if (fm[i].format == VK_FORMAT_B8G8R8A8_UNORM || fm[i].format == VK_FORMAT_R8G8B8A8_UNORM) { f = fm[i]; break; }
    uint32_t nimg = caps.minImageCount + 1; if (caps.maxImageCount && nimg > caps.maxImageCount) nimg = caps.maxImageCount; if (nimg > 8) nimg = 8;
    VkSwapchainKHR old = vkw_sc;
    VkSwapchainCreateInfoKHR ci = {VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR, NULL, 0, vkw_surf, nimg, f.format, f.colorSpace, ext, 1,
        VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT, VK_SHARING_MODE_EXCLUSIVE, 0, NULL, caps.currentTransform,
        VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR, vkw_mode, VK_TRUE, old};
    if (!(caps.supportedCompositeAlpha & VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR)) ci.compositeAlpha = VK_COMPOSITE_ALPHA_INHERIT_BIT_KHR;
    if (p_CreateSwapchain(g_vk.dev, &ci, NULL, &vkw_sc) != VK_SUCCESS) { vkw_sc = old; return -1; }
    if (old) p_DestroySwapchain(g_vk.dev, old, NULL);
    vkw_n = 8; p_GetSwapchainImages(g_vk.dev, vkw_sc, &vkw_n, vkw_img);
    vkw_fmt = f.format; vkw_ext = ext;
    return 0;
}



static void vkw_capture(int ww, int wh) {
    int w, h; vkr_shown_size(&w, &h);
    int scale = w / 640; if (scale < 1) scale = 1;
    int xw, xh, d[4]; render_xfb_view(ww, wh, &xw, &xh, d);
    int cw = xw * scale, ch = xh * scale;
    unsigned char *px = cw > 0 && ch > 0 ? malloc((size_t)cw * ch * 4) : 0;
    int got = px && vkr_read_shown(0, h - ch, cw, ch, px);
    if (pa_auto_req) { if (got) pa_auto_from(px, cw, ch); pa_auto_req = 0; pa_auto_done = got; }
    if (menu_bg_req) menu_bg_take(got ? px : NULL, cw, ch, d, ww, wh);
    if (thumb_req && !thumb_ready) {
        if (got) pic_thumb(px, cw, ch, thumb_rgb, &thumb_w, &thumb_h);
        thumb_ready = 1;
    }
    if (shot_req) {
        shot_req = 0;
        if (got) shot_save(px, cw, ch);
        else { shot_done = 2; fprintf(stderr, "[shot] screenshot FAILED: the picture could not be read (%dx%d of %dx%d)\n", cw, ch, w, h); }
    }
    free(px);
}


static VkcImage vkw_oimg[OVL_N]; static VkcBuffer vkw_obuf[OVL_N][3]; static unsigned vkw_over[OVL_N]; static int vkw_oslot[OVL_N];
static void vkw_overlays(VkCommandBuffer cb, VkImage dst, int ww, int wh) {
    { int pw = 0, ph = 0; SDL_GetWindowSize(win, &pw, &ph); tb_scale = pw > 0 ? (float)ww / pw : 1; }
    Ovl ov[OVL_N]; int no = ovl_collect(ov);
    if (no) {
        VkImageMemoryBarrier wb = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, NULL, VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_TRANSFER_WRITE_BIT,
            VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_QUEUE_FAMILY_IGNORED, VK_QUEUE_FAMILY_IGNORED, dst,
            {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &wb);
    }
    for (int i = 0; i < no; i++) {
        const Ovl *o = &ov[i]; int K = o->kind, r[4];
        VkcImage *im = &vkw_oimg[K];
        if (im->img && (im->w != o->w || im->h != o->h)) { vkc_qdrain(); vkDeviceWaitIdle(g_vk.dev); vkc_image_free(im); }
        if (!im->img) {
            if (vkc_image(im, o->w, o->h, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT,
                          VK_IMAGE_ASPECT_COLOR_BIT)) { im->img = VK_NULL_HANDLE; continue; }
            vkw_over[K] = 0;
        }
        if (vkw_over[K] != o->ver) {
            int k = vkw_oslot[K] = (vkw_oslot[K] + 1) % 3;
            VkcBuffer *b = &vkw_obuf[K][k];
            if (!b->buf && vkc_buffer(b, ovl_cap(K) * 4, VK_BUFFER_USAGE_TRANSFER_SRC_BIT,
                                      VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT,
                                      VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT)) { b->buf = VK_NULL_HANDLE; continue; }
            if (!b->map) continue;
            memcpy(b->map, o->px, (size_t)o->w * o->h * 4);
            VkMappedMemoryRange mr = {VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE, NULL, b->mem, 0, VK_WHOLE_SIZE};
            vkFlushMappedMemoryRanges(g_vk.dev, 1, &mr);
            vkc_transition(cb, im, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
            VkBufferImageCopy bic = {0, 0, 0, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {0, 0, 0}, {(uint32_t)o->w, (uint32_t)o->h, 1}};
            vkCmdCopyBufferToImage(cb, b->buf, im->img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bic);
            vkw_over[K] = o->ver;
        }
        vkc_transition(cb, im, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
        ovl_place(K, ww, wh, o->w, o->h, r);
        if (o->runs && o->nruns > 0) {
            VkImageBlit *bs = malloc(sizeof *bs * (size_t)o->nruns); int nb = 0;
            for (int q = 0; bs && q < o->nruns; q++) {
                int y = o->runs[3 * q], x0 = o->runs[3 * q + 1], x1 = o->runs[3 * q + 2];
                int X0 = r[0] + x0 * r[2] / o->w, X1 = r[0] + x1 * r[2] / o->w, d0 = r[1] + y * r[3] / o->h, d1 = r[1] + (y + 1) * r[3] / o->h;
                if (X1 <= X0 || d1 <= d0) continue;
                bs[nb++] = (VkImageBlit){{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{x0, y, 0}, {x1, y + 1, 1}},
                                          {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{X0, d0, 0}, {X1, d1, 1}}};
            }
            if (nb) vkCmdBlitImage(cb, im->img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, dst, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, (uint32_t)nb, bs, VK_FILTER_NEAREST);
            free(bs);
            continue;
        }
        VkImageBlit bl = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, 0, 0}, {o->w, o->h, 1}},
                          {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{r[0], r[1], 0}, {r[0] + r[2], r[1] + r[3], 1}}};
        vkCmdBlitImage(cb, im->img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, dst, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bl, K == OVL_MENU ? VK_FILTER_LINEAR : VK_FILTER_NEAREST);
    }
}




static VkcImage vkw_bgimg; static VkcBuffer vkw_bgbuf[3]; static int vkw_bgslot; static unsigned vkw_bgver = ~0u;
static int vkw_bgw, vkw_bgh, vkw_bgpx, vkw_bgpy, vkw_bgok, vkw_bgdw = -1, vkw_bgdh = -1;
static void vkw_blit_clipped(VkCommandBuffer cb, VkImage dst, float sx0, float sy0, float sx1, float sy1, float X0, float Y0, float X1, float Y1, int ww, int wh) {
    float kx = (sx1 - sx0) / (X1 - X0), ky = (sy1 - sy0) / (Y1 - Y0);
    if (X0 < 0) { sx0 += (0 - X0) * kx; X0 = 0; }
    if (Y0 < 0) { sy0 += (0 - Y0) * ky; Y0 = 0; }
    if (X1 > ww) { sx1 -= (X1 - ww) * kx; X1 = (float)ww; }
    if (Y1 > wh) { sy1 -= (Y1 - wh) * ky; Y1 = (float)wh; }
    int a0 = (int)lroundf(sx0), a1 = (int)lroundf(sx1), b0 = (int)lroundf(sy0), b1 = (int)lroundf(sy1);
    int c0 = (int)lroundf(X0), c1 = (int)lroundf(X1), e0 = (int)lroundf(Y0), e1 = (int)lroundf(Y1);
    if (a1 <= a0 || b1 <= b0 || c1 <= c0 || e1 <= e0) return;
    VkImageBlit bl = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{a0, b0, 0}, {a1, b1, 1}}, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{c0, e0, 0}, {c1, e1, 1}}};
    vkCmdBlitImage(cb, vkw_bgimg.img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, dst, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bl, VK_FILTER_LINEAR);
}
static int vkw_bar_glow(VkCommandBuffer cb, VkImage dst, int x, int y, int w, int h, int ww, int wh) {
    if (vkw_bgver != bgs.ver || vkw_bgdw != w || vkw_bgdh != h) {
        static unsigned char img[(BG_W + 2 * BG_MAXPAD) * (BG_H + 2 * BG_MAXPAD) * 4];
        vkw_bgver = bgs.ver; vkw_bgdw = w; vkw_bgdh = h;
        vkw_bgok = bg_build(&bgs, w, h, bg_reach, bg_sat, img, (int)sizeof img, &vkw_bgw, &vkw_bgh, &vkw_bgpx, &vkw_bgpy);
        if (vkw_bgok) {
            if (!vkw_bgimg.img && vkc_image(&vkw_bgimg, BG_W + 2 * BG_MAXPAD, BG_H + 2 * BG_MAXPAD, VK_FORMAT_R8G8B8A8_UNORM,
                                             VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT, VK_IMAGE_ASPECT_COLOR_BIT)) { vkw_bgimg.img = VK_NULL_HANDLE; vkw_bgok = 0; return 0; }
            int k = vkw_bgslot = (vkw_bgslot + 1) % 3; VkcBuffer *b = &vkw_bgbuf[k];
            if (!b->buf && vkc_buffer(b, sizeof img, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT,
                                      VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT)) { b->buf = VK_NULL_HANDLE; vkw_bgok = 0; return 0; }
            if (!b->map) { vkw_bgok = 0; return 0; }
            memcpy(b->map, img, (size_t)vkw_bgw * vkw_bgh * 4);
            VkMappedMemoryRange mr = {VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE, NULL, b->mem, 0, VK_WHOLE_SIZE};
            vkFlushMappedMemoryRanges(g_vk.dev, 1, &mr);
            vkc_transition(cb, &vkw_bgimg, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
            VkBufferImageCopy bic = {0, 0, 0, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {0, 0, 0}, {(uint32_t)vkw_bgw, (uint32_t)vkw_bgh, 1}};
            vkCmdCopyBufferToImage(cb, b->buf, vkw_bgimg.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bic);
        }
    }
    if (!vkw_bgok) return 0;
    vkc_transition(cb, &vkw_bgimg, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    float sx = (float)w / BG_W, sy = (float)h / BG_H;
    float cy0 = y + bgs.top * sy, cy1 = y + h - bgs.bot * sy;
    vkw_blit_clipped(cb, dst, 0, 0, (float)vkw_bgw, (float)vkw_bgh, x - vkw_bgpx * sx, cy0 - vkw_bgpy * sy, x + w + vkw_bgpx * sx, cy1 + vkw_bgpy * sy, ww, wh);
    return 1;
}
static void vkw_bar_bands(VkCommandBuffer cb, VkImage dst, int x, int y, int w, int h, int ww, int wh) {
    float sx = (float)w / BG_W, sy = (float)h / BG_H;
    float cy0 = y + bgs.top * sy, cy1 = y + h - bgs.bot * sy;
    float X0 = x - vkw_bgpx * sx, X1 = x + w + vkw_bgpx * sx, Y0 = cy0 - vkw_bgpy * sy, Y1 = cy1 + vkw_bgpy * sy;
    float k = vkw_bgh / (Y1 - Y0);
    (void)X0; (void)X1;
    if (bgs.top > 1) { float a = (float)y, b = y + (bgs.top - 1) * sy;
        vkw_blit_clipped(cb, dst, vkw_bgpx, (a - Y0) * k, vkw_bgpx + BG_W, (b - Y0) * k, (float)x, a, (float)(x + w), b, ww, wh); }
    if (bgs.bot > 1) { float a = y + h - (bgs.bot - 1) * sy, b = (float)(y + h);
        vkw_blit_clipped(cb, dst, vkw_bgpx, (a - Y0) * k, vkw_bgpx + BG_W, (b - Y0) * k, (float)x, a, (float)(x + w), b, ww, wh); }
}




enum { VKW_QPW, VKW_ACQ, VKW_CAP, VKW_REC, VKW_END, VKW_QP, VKW_NSTEP };
static unsigned long long vkw_step_ns[VKW_NSTEP], vkw_step_frames;
static unsigned long long vkw_ns(void) { return (unsigned long long)((double)SDL_GetPerformanceCounter() * 1e9 / (double)SDL_GetPerformanceFrequency()); }
static void vkw_steps_note(char *o, int n) {
    static unsigned long long s0[VKW_NSTEP], f0;
    unsigned long long fr = vkw_step_frames - f0;
    if (fr && n > 0) {
        double d[VKW_NSTEP]; for (int i = 0; i < VKW_NSTEP; i++) d[i] = (vkw_step_ns[i] - s0[i]) / 1e6 / (double)fr;
        snprintf(o, (size_t)n, " | showing a picture per frame: last present %.2f ms, acquire %.2f, captures %.2f, recording %.2f, submit %.2f, present call %.2f",
                 d[VKW_QPW], d[VKW_ACQ], d[VKW_CAP], d[VKW_REC], d[VKW_END], d[VKW_QP]);
    }
    for (int i = 0; i < VKW_NSTEP; i++) s0[i] = vkw_step_ns[i];
    f0 = vkw_step_frames;
}
static void vkw_present(void) {
    static int need_new;
    unsigned long long vt = vkw_ns(), vt1;
#define VKW_STEP(k) (vt1 = vkw_ns(), vkw_step_ns[k] += vt1 - vt, vt = vt1)
    if (need_new || !vkw_sc) { int r = vkw_swapchain(); if (r) { vkr_frame_end(VK_NULL_HANDLE, VK_NULL_HANDLE); if (r < 0) fprintf(stderr, "[vk] swapchain failed\n"); goto poll; } need_new = 0; }
    {   int ww, wh; SDL_Vulkan_GetDrawableSize(win, &ww, &wh);
        if ((uint32_t)ww != vkw_ext.width || (uint32_t)wh != vkw_ext.height) { if (vkw_swapchain() < 0) { vkr_frame_end(VK_NULL_HANDLE, VK_NULL_HANDLE); goto poll; } } }
    uint32_t idx;
    VkSemaphore acq = vkw_acq[vkw_fno++ % 3];
    vkr_frame_flush();
    vkc_qpresent_wait();
    VKW_STEP(VKW_QPW); vkw_step_frames++;
    VkResult r = p_AcquireNextImage(g_vk.dev, vkw_sc, UINT64_MAX, acq, VK_NULL_HANDLE, &idx);
    VKW_STEP(VKW_ACQ);
    if (r == VK_ERROR_OUT_OF_DATE_KHR) { need_new = 1; vkr_frame_end(VK_NULL_HANDLE, VK_NULL_HANDLE); goto poll; }
    if (r != VK_SUCCESS && r != VK_SUBOPTIMAL_KHR) { vkr_frame_end(VK_NULL_HANDLE, VK_NULL_HANDLE); goto poll; }
    pa_load(); pa_live_load();
    if ((thumb_req && !thumb_ready) || shot_req || pa_auto_req || menu_bg_req) vkw_capture((int)vkw_ext.width, (int)vkw_ext.height);
    if ((pa_live_on > 0 && !menu_active) || bg_active()) {
        static unsigned char lum[PL_W * PL_H * 4]; static Uint32 next;
        if (vkr_lum_take(lum)) bg_thumb(lum);
        Uint32 now = SDL_GetTicks();
        if ((Sint32)(now - next) >= 0) { int w, h; vkr_shown_size(&w, &h); int sc = w / 640; if (sc < 1) sc = 1;
            int xw, xh, d[4]; render_xfb_view((int)vkw_ext.width, (int)vkw_ext.height, &xw, &xh, d);
            if (vkr_lum_request(0, h - xh * sc, xw * sc, xh * sc)) next = now + (bg_active() ? 50 : 500); }
    }
    VKW_STEP(VKW_CAP);
    {
        VkImage src; int w, h;
        VkCommandBuffer cb = vkr_frame_begin(&src, &w, &h);
        int scale = w / 640, ww = (int)vkw_ext.width, wh = (int)vkw_ext.height;
        int xw, xh, d[4]; render_xfb_view(ww, wh, &xw, &xh, d);
        int vis_h = xh * scale;
        if (pf_mode < 0) {
            pf_mode = pf_parse(getenv("PICTURE_FILTER")); pf_str = pf_strength_parse(getenv("FILTER_STRENGTH"));
            if (pf_mode) fprintf(stderr, "[filter] picture filter: %s (strength %.1f, Vulkan)\n", pf_label[pf_mode], pf_str);
        }

        int fe = pf_effective();
        VkImage fimg = fe > 0 && d[2] > 0 && d[3] > 0 ? vkr_filter_run(&cb, fe, pf_str, pf_adjv, pf_vs, pf_fs[fe], 0, h - vis_h, xw * scale, vis_h, d[2], d[3]) : VK_NULL_HANDLE;
        pf_drawn = fimg != VK_NULL_HANDLE;
        VkImageSubresourceRange rc = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
        VkImageMemoryBarrier b0 = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, NULL, 0, VK_ACCESS_TRANSFER_WRITE_BIT, VK_IMAGE_LAYOUT_UNDEFINED,
                                   VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_QUEUE_FAMILY_IGNORED, VK_QUEUE_FAMILY_IGNORED, vkw_img[idx], rc};
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &b0);
        VkClearColorValue black = {{0, 0, 0, 1}};
        vkCmdClearColorImage(cb, vkw_img[idx], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &black, 1, &rc);
        VkImageMemoryBarrier b1 = b0; b1.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT; b1.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &b1);


        int dx = d[0], dy = d[1], dw = d[2], dh = d[3];
        int bgb = bg_active() && dw > 0 && dh > 0 && vkw_bar_glow(cb, vkw_img[idx], dx, wh - dy - dh, dw, dh, ww, wh);
        if (bgb) { VkImageMemoryBarrier wb = b1; wb.srcAccessMask = wb.dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT; wb.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
                   vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &wb); }
        if (dw > 0 && dh > 0 && fimg) {
            VkImageBlit bl = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, 0, 0}, {dw, dh, 1}},
                              {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{dx, wh - dy, 0}, {dx + dw, wh - dy - dh, 1}}};
            vkCmdBlitImage(cb, fimg, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, vkw_img[idx], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bl, VK_FILTER_NEAREST);
        } else if (dw > 0 && dh > 0) {
            VkImageBlit bl = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, h - vis_h, 0}, {xw * scale, h, 1}},
                              {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{dx, wh - dy, 0}, {dx + dw, wh - dy - dh, 1}}};
            vkCmdBlitImage(cb, src, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, vkw_img[idx], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bl, VK_FILTER_LINEAR);
        }
        if (bgb && bg_bands > 0 && (bgs.top > 1 || bgs.bot > 1)) {
            VkImageMemoryBarrier wb = b1; wb.srcAccessMask = wb.dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT; wb.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
            vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &wb);
            vkw_bar_bands(cb, vkw_img[idx], dx, wh - dy - dh, dw, dh, ww, wh);
        }
        vkw_overlays(cb, vkw_img[idx], ww, wh);
        VkImageMemoryBarrier b2 = b1; b2.dstAccessMask = 0; b2.newLayout = VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, 0, 0, NULL, 0, NULL, 1, &b2);
        VKW_STEP(VKW_REC);
        vkr_frame_end(acq, vkw_done[idx]);
        VKW_STEP(VKW_END);
        VkPresentInfoKHR pi = {VK_STRUCTURE_TYPE_PRESENT_INFO_KHR, NULL, 1, &vkw_done[idx], 1, &vkw_sc, &idx, NULL};
        r = vkc_qpresent(&pi, p_QueuePresent);
        if (r == VK_ERROR_OUT_OF_DATE_KHR || r == VK_SUBOPTIMAL_KHR) need_new = 1;
        VKW_STEP(VKW_QP);
    }
#undef VKW_STEP
    { static Uint32 t0; static int n; Uint32 now = SDL_GetTicks(); n++;
      if (!t0) t0 = now;
      if (now - t0 >= 1000) { fps_now = (int)(n * 1000 / (now - t0)); n = 0; t0 = now; } }
poll:
    { int gx_on_worker(void); if (!gx_on_worker()) platform_poll(); }
}
static int vkw_no_context(int on) { (void)on; return 0; }


static int vkw_init(int hidden) {
    if (SDL_Vulkan_LoadLibrary(NULL) != 0) { fprintf(stderr, "[vk] no Vulkan library (%s)\n", SDL_GetError()); return -1; }
    PFN_vkGetInstanceProcAddr gip = (PFN_vkGetInstanceProcAddr)SDL_Vulkan_GetVkGetInstanceProcAddr();
    unsigned nx = 0; const char *xs[16];
    if (!gip || !SDL_Vulkan_GetInstanceExtensions(win, &nx, NULL) || nx > 16 || !SDL_Vulkan_GetInstanceExtensions(win, &nx, xs)) {
        fprintf(stderr, "[vk] no Vulkan window support (%s)\n", SDL_GetError()); return -1; }
    if (vkr_window_init(gip, xs, nx)) return -1;
#define VKW_I(v, n) v = (void *)gip(g_vk.inst, n)
#define VKW_D(v, n) v = (void *)vkGetDeviceProcAddr(g_vk.dev, n)
    VKW_I(p_SurfSupport, "vkGetPhysicalDeviceSurfaceSupportKHR"); VKW_I(p_SurfCaps, "vkGetPhysicalDeviceSurfaceCapabilitiesKHR");
    VKW_I(p_SurfFormats, "vkGetPhysicalDeviceSurfaceFormatsKHR"); VKW_I(p_SurfModes, "vkGetPhysicalDeviceSurfacePresentModesKHR");
    VKW_D(p_CreateSwapchain, "vkCreateSwapchainKHR"); VKW_D(p_DestroySwapchain, "vkDestroySwapchainKHR");
    VKW_D(p_GetSwapchainImages, "vkGetSwapchainImagesKHR"); VKW_D(p_AcquireNextImage, "vkAcquireNextImageKHR");
    VKW_D(p_QueuePresent, "vkQueuePresentKHR"); VKW_D(p_CreateSemaphore, "vkCreateSemaphore"); VKW_D(p_DestroySemaphore, "vkDestroySemaphore");
#undef VKW_I
#undef VKW_D
    if (!p_SurfSupport || !p_SurfCaps || !p_SurfFormats || !p_SurfModes || !p_CreateSwapchain || !p_AcquireNextImage || !p_QueuePresent || !p_CreateSemaphore) {
        fprintf(stderr, "[vk] the driver lacks the window functions\n"); return -1; }
    if (!SDL_Vulkan_CreateSurface(win, g_vk.inst, &vkw_surf)) { fprintf(stderr, "[vk] no window surface (%s)\n", SDL_GetError()); return -1; }
    VkBool32 ok = VK_FALSE; p_SurfSupport(g_vk.pd, g_vk.qfam, vkw_surf, &ok);
    if (!ok) { fprintf(stderr, "[vk] this GPU's graphics queue cannot show pictures in the window\n"); return -1; }
    uint32_t nm = 0; VkPresentModeKHR modes[16]; p_SurfModes(g_vk.pd, vkw_surf, &nm, NULL); if (nm > 16) nm = 16; p_SurfModes(g_vk.pd, vkw_surf, &nm, modes);
    int has[4] = {0}; for (uint32_t i = 0; i < nm; i++) if ((int)modes[i] < 4) has[modes[i]] = 1;
    int want = vsync_mode(getenv("VSYNC"), hidden);
    vkw_mode = want == 0 ? (has[VK_PRESENT_MODE_IMMEDIATE_KHR] ? VK_PRESENT_MODE_IMMEDIATE_KHR : has[VK_PRESENT_MODE_MAILBOX_KHR] ? VK_PRESENT_MODE_MAILBOX_KHR : VK_PRESENT_MODE_FIFO_KHR)
             : want < 0 && has[VK_PRESENT_MODE_FIFO_RELAXED_KHR] ? VK_PRESENT_MODE_FIFO_RELAXED_KHR : VK_PRESENT_MODE_FIFO_KHR;
    VkSemaphoreCreateInfo si = {VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO, NULL, 0};
    for (int i = 0; i < 3; i++) p_CreateSemaphore(g_vk.dev, &si, NULL, &vkw_acq[i]);
    for (int i = 0; i < 8; i++) p_CreateSemaphore(g_vk.dev, &si, NULL, &vkw_done[i]);
    if (vkw_swapchain() < 0) { fprintf(stderr, "[vk] swapchain failed\n"); return -1; }
    fprintf(stderr, "[sdl] vsync %s (Vulkan present mode %s)\n", vkw_mode == VK_PRESENT_MODE_FIFO_KHR ? "on" : vkw_mode == VK_PRESENT_MODE_FIFO_RELAXED_KHR ? "adaptive" : "off",
            vkw_mode == VK_PRESENT_MODE_FIFO_KHR ? "FIFO" : vkw_mode == VK_PRESENT_MODE_FIFO_RELAXED_KHR ? "FIFO_RELAXED" : vkw_mode == VK_PRESENT_MODE_MAILBOX_KHR ? "MAILBOX" : "IMMEDIATE");
    render_vk_present = vkw_present;
    { extern void (*g_vkw_steps_note)(char *o, int n); g_vkw_steps_note = vkw_steps_note; }
    g_gl_make_current = vkw_no_context;
    return 0;
}
#endif
