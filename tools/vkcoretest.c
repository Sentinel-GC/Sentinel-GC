


#include "vk_core.h"
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int main(void) {
    void *h = dlopen("libvulkan.so.1", RTLD_NOW);
    if (!h) { printf("vkcoretest: SKIP (no Vulkan loader)\n"); return 2; }
    PFN_vkGetInstanceProcAddr gip = (PFN_vkGetInstanceProcAddr)dlsym(h, "vkGetInstanceProcAddr");
    if (vkc_init(gip, NULL, 0)) { printf("vkcoretest: SKIP (no Vulkan device)\n"); return 2; }
    int W = 640 * 2, H = 528 * 2, bad = 0;
    VkcImage col, dep;
    if (vkc_image(&col, W, H, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
                  VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT, VK_IMAGE_ASPECT_COLOR_BIT) ||
        vkc_image(&dep, W, H, g_vk.depth_fmt, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
                  VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT, VK_IMAGE_ASPECT_DEPTH_BIT)) { printf("vkcoretest: FAIL images\n"); return 1; }
    VkCommandBuffer cb = vkc_begin();
    vkc_transition(cb, &col, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    vkc_transition(cb, &dep, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    VkClearColorValue cc = {{0x12 / 255.f, 0x34 / 255.f, 0x56 / 255.f, 0x78 / 255.f}};
    VkImageSubresourceRange cr = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}, dr = {VK_IMAGE_ASPECT_DEPTH_BIT, 0, 1, 0, 1};
    vkCmdClearColorImage(cb, col.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &cc, 1, &cr);
    VkClearDepthStencilValue dc = {0.5f, 0};
    vkCmdClearDepthStencilImage(cb, dep.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &dc, 1, &dr);
    vkc_submit_wait(cb);
    unsigned char *px = malloc((size_t)W * H * 4); float *dz = malloc((size_t)W * H * 4);
    vkc_readback(&col, px); vkc_readback(&dep, dz);
    for (int i = 0; i < W * H; i++) if (px[4 * i] != 0x12 || px[4 * i + 1] != 0x34 || px[4 * i + 2] != 0x56 || px[4 * i + 3] != 0x78) { bad++; break; }
    if (bad) printf("  FAIL colour clear read back wrong (%02x %02x %02x %02x)\n", px[0], px[1], px[2], px[3]);
    int dbad = 0; for (int i = 0; i < W * H; i++) if (dz[i] != 0.5f) { dbad++; break; }
    if (dbad) { printf("  FAIL depth clear read back %f\n", dz[0]); bad++; }

    VkcBuffer up; vkc_buffer(&up, (VkDeviceSize)W * H * 4, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    unsigned char *u = up.map; for (int i = 0; i < W * H * 4; i++) u[i] = (unsigned char)(i * 7 + (i / (W * 4)));
    cb = vkc_begin();
    vkc_transition(cb, &col, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    VkBufferImageCopy bic = {0, 0, 0, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {0, 0, 0}, {(uint32_t)W, (uint32_t)H, 1}};
    vkCmdCopyBufferToImage(cb, up.buf, col.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bic);
    vkc_submit_wait(cb);
    vkc_readback(&col, px);
    if (memcmp(px, u, (size_t)W * H * 4)) { printf("  FAIL buffer -> image -> read back differs\n"); bad++; }
    vkc_buffer_free(&up); vkc_image_free(&col); vkc_image_free(&dep); free(px); free(dz);
    vkc_shutdown();
    printf("vkcoretest: %s\n", bad ? "FAIL" : "PASS (device, 1280x1056 RGBA8 + D32 cleared and read back exactly, upload round trip byte for byte)");
    return bad ? 1 : 0;
}
