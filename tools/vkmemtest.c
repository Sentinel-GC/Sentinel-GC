

#include "vk_core.h"
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define USAGE (VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT)
static int fail(const char *c, const char *w) { printf("vkmemtest %s: FAIL %s\n", c, w); return 1; }


static int distinct(VkcImage *im, int n, char *why) {
    VkCommandBuffer cb = vkc_begin();
    for (int i = 0; i < n; i++) {
        vkc_transition(cb, &im[i], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
        VkClearColorValue cc = {{(i & 255) / 255.f, ((i >> 8) & 255) / 255.f, 0.5f, 1.f}};
        VkImageSubresourceRange r = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
        vkCmdClearColorImage(cb, im[i].img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &cc, 1, &r);
    }
    vkc_submit_wait(cb);
    for (int i = 0; i < n; i++) {
        unsigned char *px = malloc((size_t)im[i].w * im[i].h * 4);
        vkc_readback(&im[i], px);
        for (int k = 0; k < im[i].w * im[i].h; k++)
            if (px[4 * k] != (i & 255) || px[4 * k + 1] != ((i >> 8) & 255)) {
                sprintf(why, "image %d pixel %d reads %02x%02x - another image's memory", i, k, px[4 * k], px[4 * k + 1]); free(px); return 1; }
        free(px);
    }
    return 0;
}

int main(int argc, char **argv) {
    const char *c = argc > 1 ? argv[1] : "blocks";
    void *h = dlopen("libvulkan.so.1", RTLD_NOW);
    if (!h) { printf("vkmemtest %s: SKIP (no Vulkan loader)\n", c); return 2; }
    PFN_vkGetInstanceProcAddr gip = (PFN_vkGetInstanceProcAddr)dlsym(h, "vkGetInstanceProcAddr");
    if (vkc_init(gip, NULL, 0)) { printf("vkmemtest %s: SKIP (no Vulkan device)\n", c); return 2; }
    char why[200] = ""; VkcMemStats s;
    static VkcImage im[3000];
    if (!strcmp(c, "subtime")) {

        unsigned long long queued[8]; unsigned n0 = vkc_qnext_submit();
        for (int i = 0; i < 8; i++) {
            VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, NULL, 0, NULL, NULL, 0, NULL, 0, NULL};
            queued[i] = vkc_qclock(); vkc_qsubmit(&si, VK_NULL_HANDLE);
        }
        vkc_qdrain();
        for (int i = 0; i < 8; i++) {
            unsigned long long t = vkc_qsubmit_time(n0 + (unsigned)i);
            if (!t) { sprintf(why, "submit %d has no hand-over time", i); return fail(c, why); }
            double late = (double)(t - queued[i]) / 1e6;
            if (i > 0 && t < vkc_qsubmit_time(n0 + (unsigned)i - 1)) { sprintf(why, "submit %d handed over before submit %d", i, i - 1); return fail(c, why); }
            if ((i & 1) && late < 55) { sprintf(why, "submit %d (delayed 60 ms) handed over %.1f ms after it was queued - the queue time, not the driver's", i, late); return fail(c, why); }
        }
        if (vkc_qsubmit_time(n0 + 100)) return fail(c, "a submit that was never made has a time");
        printf("vkmemtest subtime: PASS (8 submits through the driver thread, each one's time = when the driver got it; the delayed ones 60 ms+ after queueing)\n");
        return 0;
    }
    if (!strcmp(c, "blocks")) {
        for (int i = 0; i < 3000; i++)
            if (vkc_image(&im[i], 16 + i % 7, 16 + i % 5, i % 3 == 1 ? VK_FORMAT_R8_UNORM : VK_FORMAT_R8G8B8A8_UNORM, USAGE, VK_IMAGE_ASPECT_COLOR_BIT)) return fail(c, "image refused");
        vkc_mem_stats(&s);
        if (s.alive > 8) { sprintf(why, "%llu allocations alive for 3000 images (want a few blocks)", s.alive); return fail(c, why); }
        for (int i = 0; i < 3000; i++) {
            VkMemoryRequirements mr; vkGetImageMemoryRequirements(g_vk.dev, im[i].img, &mr);
            VkDeviceSize al = mr.alignment > 256 ? mr.alignment : 256;
            if (!im[i].blk || im[i].moff % al) { sprintf(why, "image %d not in a block or offset %llu not aligned to %llu", i, (unsigned long long)im[i].moff, (unsigned long long)al); return fail(c, why); }
        }
        { static VkcImage rgba[200]; int n = 0; for (int i = 0; i < 3000 && n < 200; i++) if (i % 3 != 1) rgba[n++] = im[i];
          if (distinct(rgba, n, why)) return fail(c, why); }
        unsigned long long b0 = s.blocks;
        for (int i = 0; i < 3000; i += 2) vkc_image_free(&im[i]);
        for (int i = 0; i < 3000; i += 2) vkc_image(&im[i], 16 + i % 7, 16 + i % 5, VK_FORMAT_R8G8B8A8_UNORM, USAGE, VK_IMAGE_ASPECT_COLOR_BIT);
        vkc_mem_stats(&s);
        if (s.blocks > b0) { sprintf(why, "freed ranges not reused: %llu blocks after free + allocate, %llu before", s.blocks, b0); return fail(c, why); }
        if (vkc_mem_check(why, sizeof why)) return fail(c, why);
        for (int i = 0; i < 3000; i++) vkc_image_free(&im[i]);
        vkc_mem_stats(&s);
        if (s.blocks > 1 || vkc_mem_check(why, sizeof why)) { if (!*why) sprintf(why, "%llu blocks left after freeing everything (keep 1)", s.blocks); return fail(c, why); }
        for (int i = 0; i < 40; i++) vkc_image(&im[i], 1024, 1024, VK_FORMAT_R8G8B8A8_UNORM, USAGE, VK_IMAGE_ASPECT_COLOR_BIT);
        vkc_mem_stats(&s); unsigned long long many = s.blocks;
        for (int i = 0; i < 40; i++) vkc_image_free(&im[i]);
        vkc_mem_stats(&s);
        if (many < 3 || s.blocks > 1) { sprintf(why, "160 MB of images made %llu blocks; %llu left after freeing them (want >= 3, then 1)", many, s.blocks); return fail(c, why); }
        printf("vkmemtest blocks: PASS (3000 images in %llu blocks, aligned, 200 cleared and read back apart, freed ranges reused, 1 block kept)\n", b0);
    } else if (!strcmp(c, "auto")) {
        for (int i = 0; i < 100; i++) if (vkc_image(&im[i], 32, 32, VK_FORMAT_R8G8B8A8_UNORM, USAGE, VK_IMAGE_ASPECT_COLOR_BIT)) return fail(c, "image refused");
        vkc_mem_stats(&s);
        int own = 0; for (int i = 0; i < 100; i++) own += !im[i].blk;
        if (!s.switched || own < 28 || own > 34 || s.peak >= 64) { sprintf(why, "switched %d, %d own allocations, peak %llu (want ~32 own, peak < 64)", s.switched, own, s.peak); return fail(c, why); }
        if (distinct(im, 100, why)) return fail(c, why);
        printf("vkmemtest auto: PASS (%d own allocations, blocks after half the limit of 64, peak %llu)\n", own, s.peak);
    } else if (!strcmp(c, "off")) {
        for (int i = 0; i < 100; i++) vkc_image(&im[i], 32, 32, VK_FORMAT_R8G8B8A8_UNORM, USAGE, VK_IMAGE_ASPECT_COLOR_BIT);
        vkc_mem_stats(&s);
        for (int i = 0; i < 100; i++) if (im[i].blk) return fail(c, "an image went into a block with VK_MEMBLOCKS=0");
        if (s.alive != 100) { sprintf(why, "%llu allocations for 100 images", s.alive); return fail(c, why); }
        printf("vkmemtest off: PASS (100 images, 100 allocations)\n");
    } else if (!strcmp(c, "big")) {
        if (vkc_image(&im[0], 4096, 2048, VK_FORMAT_R8G8B8A8_UNORM, USAGE, VK_IMAGE_ASPECT_COLOR_BIT)) return fail(c, "image refused");
        vkc_image(&im[1], 64, 64, VK_FORMAT_R8G8B8A8_UNORM, USAGE, VK_IMAGE_ASPECT_COLOR_BIT);
        if (im[0].blk || !im[1].blk) return fail(c, "a 32 MB image went into a block, or a small one did not");
        printf("vkmemtest big: PASS (a 32 MB image has its own allocation, a small one is in a block)\n");
    } else if (!strcmp(c, "random")) {
        srand(7); int live = 0;
        for (int it = 0; it < 20000; it++) {
            int i = rand() % 600;
            if (im[i].img) { vkc_image_free(&im[i]); live--; }
            else { int w = 8 << (rand() % 6), hh = 8 << (rand() % 6); if (vkc_image(&im[i], w, hh, VK_FORMAT_R8G8B8A8_UNORM, USAGE, VK_IMAGE_ASPECT_COLOR_BIT)) return fail(c, "image refused"); live++; }
            if (it % 500 == 0 && vkc_mem_check(why, sizeof why)) return fail(c, why);
        }
        if (vkc_mem_check(why, sizeof why)) return fail(c, why);
        int n = 0; static VkcImage pick[300]; for (int i = 0; i < 600 && n < 300; i++) if (im[i].img) pick[n++] = im[i];
        if (distinct(pick, n < 150 ? n : 150, why)) return fail(c, why);
        vkc_mem_stats(&s);
        printf("vkmemtest random: PASS (20000 allocations / frees, free lists sorted + joined, %d live images apart, %llu blocks)\n", live, s.blocks);
    } else return fail(c, "unknown case");
    vkc_mem_report();
    return 0;
}
