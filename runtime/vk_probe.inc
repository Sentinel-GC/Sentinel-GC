







#define VK_NO_PROTOTYPES
#include "third_party/vulkan/vulkan.h"
#include <SDL2/SDL_vulkan.h>

static const char *vkp_type(VkPhysicalDeviceType t) {
    return t == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU ? "discrete" : t == VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU ? "integrated" :
           t == VK_PHYSICAL_DEVICE_TYPE_CPU ? "software" : t == VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU ? "virtual" : "other";
}

static int vk_probe(void) {
    fprintf(stderr, "[vk] Vulkan check (VKPROBE=1)\n");
    if (SDL_Vulkan_LoadLibrary(NULL) != 0) { fprintf(stderr, "[vk] RESULT no Vulkan: the Vulkan library could not be loaded (%s)\n", SDL_GetError()); return 1; }
    PFN_vkGetInstanceProcAddr gip = (PFN_vkGetInstanceProcAddr)SDL_Vulkan_GetVkGetInstanceProcAddr();
    if (!gip) { fprintf(stderr, "[vk] RESULT no Vulkan: vkGetInstanceProcAddr missing\n"); return 1; }
#define IP(n) PFN_##n n = (PFN_##n)gip(inst, #n)
    VkInstance inst = VK_NULL_HANDLE;
    PFN_vkEnumerateInstanceVersion eiv = (PFN_vkEnumerateInstanceVersion)gip(NULL, "vkEnumerateInstanceVersion");
    PFN_vkCreateInstance ci = (PFN_vkCreateInstance)gip(NULL, "vkCreateInstance");
    uint32_t iver = VK_API_VERSION_1_0; if (eiv) eiv(&iver);
    fprintf(stderr, "[vk] loader: Vulkan %u.%u.%u\n", VK_API_VERSION_MAJOR(iver), VK_API_VERSION_MINOR(iver), VK_API_VERSION_PATCH(iver));

    SDL_Window *w = SDL_CreateWindow("sentinel-vulkan-check", 0, 0, 64, 64, SDL_WINDOW_VULKAN | SDL_WINDOW_HIDDEN);
    unsigned int nx = 0; const char *xs[16];
    if (w && SDL_Vulkan_GetInstanceExtensions(w, &nx, NULL) && nx <= 16) SDL_Vulkan_GetInstanceExtensions(w, &nx, xs); else nx = 0;
    VkApplicationInfo ai = {VK_STRUCTURE_TYPE_APPLICATION_INFO, NULL, "Project Sentinel", 1, "Sentinel", 1,
                            iver >= VK_API_VERSION_1_2 ? VK_API_VERSION_1_2 : iver >= VK_API_VERSION_1_1 ? VK_API_VERSION_1_1 : VK_API_VERSION_1_0};
    VkInstanceCreateInfo ici = {VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, NULL, 0, &ai, 0, NULL, nx, xs};
    VkResult r = ci ? ci(&ici, NULL, &inst) : VK_ERROR_INITIALIZATION_FAILED;
    if (r != VK_SUCCESS) { fprintf(stderr, "[vk] RESULT no Vulkan: vkCreateInstance failed (%d)\n", (int)r); return 1; }
    IP(vkEnumeratePhysicalDevices); IP(vkGetPhysicalDeviceProperties); IP(vkGetPhysicalDeviceFeatures);
    IP(vkGetPhysicalDeviceQueueFamilyProperties); IP(vkGetPhysicalDeviceMemoryProperties); IP(vkEnumerateDeviceExtensionProperties);
    IP(vkGetPhysicalDeviceProperties2); IP(vkGetPhysicalDeviceFormatProperties); IP(vkDestroyInstance);
    IP(vkGetPhysicalDeviceSurfaceSupportKHR); IP(vkGetPhysicalDeviceSurfacePresentModesKHR); IP(vkGetPhysicalDeviceSurfaceFormatsKHR);
    IP(vkDestroySurfaceKHR);
    VkSurfaceKHR surf = VK_NULL_HANDLE;
    int have_surf = w && SDL_Vulkan_CreateSurface(w, inst, &surf);
    uint32_t nd = 0; vkEnumeratePhysicalDevices(inst, &nd, NULL);
    VkPhysicalDevice pd[8]; if (nd > 8) nd = 8; vkEnumeratePhysicalDevices(inst, &nd, pd);
    fprintf(stderr, "[vk] %u GPU(s)%s\n", nd, have_surf ? "" : " (no window surface: cannot ask about showing pictures)");
    int usable = 0;
    for (uint32_t d = 0; d < nd; d++) {
        VkPhysicalDeviceProperties p; vkGetPhysicalDeviceProperties(pd[d], &p);
        VkPhysicalDeviceDriverProperties drv = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES, NULL};
        VkPhysicalDeviceProperties2 p2 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, &drv};
        if (vkGetPhysicalDeviceProperties2 && p.apiVersion >= VK_API_VERSION_1_2) vkGetPhysicalDeviceProperties2(pd[d], &p2);
        fprintf(stderr, "[vk] GPU %u: %s (%s), Vulkan %u.%u.%u, driver %s %s (version %u)\n", d, p.deviceName, vkp_type(p.deviceType),
                VK_API_VERSION_MAJOR(p.apiVersion), VK_API_VERSION_MINOR(p.apiVersion), VK_API_VERSION_PATCH(p.apiVersion),
                drv.driverName[0] ? drv.driverName : "?", drv.driverInfo[0] ? drv.driverInfo : "", p.driverVersion);
        VkPhysicalDeviceFeatures f; vkGetPhysicalDeviceFeatures(pd[d], &f);
        fprintf(stderr, "[vk]   features: dual-source blend %d, logic op %d, depth clamp %d, independent blend %d, wide lines %d, large points %d, "
                "BC textures %d, anisotropy %d, fragment stores %d, shader clip distance %d, geometry shader %d\n",
                f.dualSrcBlend, f.logicOp, f.depthClamp, f.independentBlend, f.wideLines, f.largePoints, f.textureCompressionBC,
                f.samplerAnisotropy, f.fragmentStoresAndAtomics, f.shaderClipDistance, f.geometryShader);
        fprintf(stderr, "[vk]   limits: texture 2D %u, texel buffer %u elements, uniform buffer %u B, push constants %u B, colour attachments %u, "
                "line width %.0f-%.0f, point size %.0f-%.0f, timestamp period %.2f ns\n",
                p.limits.maxImageDimension2D, p.limits.maxTexelBufferElements, p.limits.maxUniformBufferRange, p.limits.maxPushConstantsSize,
                p.limits.maxColorAttachments, p.limits.lineWidthRange[0], p.limits.lineWidthRange[1], p.limits.pointSizeRange[0],
                p.limits.pointSizeRange[1], p.limits.timestampPeriod);
        VkPhysicalDeviceMemoryProperties mp; vkGetPhysicalDeviceMemoryProperties(pd[d], &mp);
        double vram = 0, bar = 0;
        for (uint32_t h = 0; h < mp.memoryHeapCount; h++) if (mp.memoryHeaps[h].flags & VK_MEMORY_HEAP_DEVICE_LOCAL_BIT) vram += mp.memoryHeaps[h].size / 1048576.0;
        for (uint32_t t = 0; t < mp.memoryTypeCount; t++) {
            VkMemoryPropertyFlags fl = mp.memoryTypes[t].propertyFlags;
            if ((fl & VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT) && (fl & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT))
                { double s = mp.memoryHeaps[mp.memoryTypes[t].heapIndex].size / 1048576.0; if (s > bar) bar = s; }
        }
        fprintf(stderr, "[vk]   memory: %.0f MB on the card, %.0f MB of it writable by the CPU directly (%u heaps, %u types)\n",
                vram, bar, mp.memoryHeapCount, mp.memoryTypeCount);
        uint32_t ne = 0; vkEnumerateDeviceExtensionProperties(pd[d], NULL, &ne, NULL);
        VkExtensionProperties *ep = calloc(ne ? ne : 1, sizeof *ep); vkEnumerateDeviceExtensionProperties(pd[d], NULL, &ne, ep);
        static const char *want[] = {"VK_KHR_swapchain", "VK_KHR_push_descriptor", "VK_KHR_dynamic_rendering", "VK_EXT_extended_dynamic_state",
                                     "VK_EXT_extended_dynamic_state2", "VK_EXT_extended_dynamic_state3", "VK_EXT_custom_border_color",
                                     "VK_EXT_shader_stencil_export", "VK_KHR_maintenance4", "VK_EXT_graphics_pipeline_library",
                                     "VK_KHR_present_wait", "VK_EXT_memory_budget", "VK_EXT_line_rasterization"};
        fprintf(stderr, "[vk]   extensions (%u):", ne);
        int swap = 0;
        for (unsigned k = 0; k < sizeof want / sizeof *want; k++) {
            int has = 0; for (uint32_t i = 0; i < ne; i++) if (!strcmp(ep[i].extensionName, want[k])) has = 1;
            if (k == 0) swap = has;
            fprintf(stderr, " %s %s;", want[k] + 3, has ? "yes" : "no");
        }
        fprintf(stderr, "\n");
        free(ep);
        uint32_t nq = 0; vkGetPhysicalDeviceQueueFamilyProperties(pd[d], &nq, NULL);
        VkQueueFamilyProperties qf[16]; if (nq > 16) nq = 16; vkGetPhysicalDeviceQueueFamilyProperties(pd[d], &nq, qf);
        int gq = -1;
        for (uint32_t q = 0; q < nq; q++) {
            VkBool32 pres = VK_FALSE;
            if (have_surf) vkGetPhysicalDeviceSurfaceSupportKHR(pd[d], q, surf, &pres);
            if ((qf[q].queueFlags & VK_QUEUE_GRAPHICS_BIT) && (pres || !have_surf) && gq < 0) gq = (int)q;
        }
        VkFormatProperties fp; vkGetPhysicalDeviceFormatProperties(pd[d], VK_FORMAT_D24_UNORM_S8_UINT, &fp);
        int d24 = (fp.optimalTilingFeatures & VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT) != 0;
        fprintf(stderr, "[vk]   graphics+present queue family: %d of %u; 24-bit depth (D24S8): %s\n", gq, nq, d24 ? "yes" : "no (D32 instead)");
        if (have_surf) {
            uint32_t npm = 0; vkGetPhysicalDeviceSurfacePresentModesKHR(pd[d], surf, &npm, NULL);
            VkPresentModeKHR pm[8]; if (npm > 8) npm = 8; vkGetPhysicalDeviceSurfacePresentModesKHR(pd[d], surf, &npm, pm);
            fprintf(stderr, "[vk]   present modes:");
            for (uint32_t i = 0; i < npm; i++)
                fprintf(stderr, " %s", pm[i] == VK_PRESENT_MODE_FIFO_KHR ? "FIFO(vsync)" : pm[i] == VK_PRESENT_MODE_MAILBOX_KHR ? "MAILBOX" :
                        pm[i] == VK_PRESENT_MODE_IMMEDIATE_KHR ? "IMMEDIATE(no-vsync)" : pm[i] == VK_PRESENT_MODE_FIFO_RELAXED_KHR ? "FIFO_RELAXED(adaptive)" : "other");
            uint32_t nf = 0; vkGetPhysicalDeviceSurfaceFormatsKHR(pd[d], surf, &nf, NULL);
            fprintf(stderr, "; %u surface format(s)\n", nf);
        }
        int ok = swap && gq >= 0 && VK_API_VERSION_MINOR(p.apiVersion) >= 1;
        fprintf(stderr, "[vk]   %s\n", ok ? "usable for a Sentinel Vulkan renderer (Vulkan 1.1+, swapchain, graphics queue)" : "NOT usable (needs Vulkan 1.1, swapchain and a graphics queue)");
        usable += ok;
    }
    if (have_surf) vkDestroySurfaceKHR(inst, surf, NULL);
    vkDestroyInstance(inst, NULL);
    if (w) SDL_DestroyWindow(w);
    fprintf(stderr, "[vk] RESULT %s\n", usable ? "Vulkan usable" : nd ? "Vulkan present but not usable" : "no Vulkan GPU");
#undef IP
    return usable ? 0 : 1;
}
