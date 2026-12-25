



#pragma once
#define VK_NO_PROTOTYPES
#include "third_party/vulkan/vulkan.h"
#include <stdint.h>

#define VKC_FUNCS(X) \
    X(vkDestroyInstance) X(vkEnumeratePhysicalDevices) X(vkGetPhysicalDeviceProperties) X(vkGetPhysicalDeviceFeatures) \
    X(vkGetPhysicalDeviceQueueFamilyProperties) X(vkGetPhysicalDeviceMemoryProperties) X(vkCreateDevice) X(vkGetDeviceProcAddr) \
    X(vkGetPhysicalDeviceFormatProperties)

#define VKC_DEV_FUNCS(X) \
    X(vkDestroyDevice) X(vkGetDeviceQueue) X(vkDeviceWaitIdle) X(vkQueueSubmit) X(vkQueueWaitIdle) \
    X(vkCreateCommandPool) X(vkDestroyCommandPool) X(vkAllocateCommandBuffers) X(vkFreeCommandBuffers) \
    X(vkBeginCommandBuffer) X(vkEndCommandBuffer) X(vkResetCommandBuffer) \
    X(vkCreateFence) X(vkDestroyFence) X(vkWaitForFences) X(vkResetFences) X(vkGetFenceStatus) \
    X(vkAllocateMemory) X(vkFreeMemory) X(vkMapMemory) X(vkUnmapMemory) X(vkInvalidateMappedMemoryRanges) \
    X(vkCreateBuffer) X(vkDestroyBuffer) X(vkGetBufferMemoryRequirements) X(vkBindBufferMemory) \
    X(vkCreateImage) X(vkDestroyImage) X(vkGetImageMemoryRequirements) X(vkBindImageMemory) \
    X(vkCreateImageView) X(vkDestroyImageView) \
    X(vkCmdPipelineBarrier) X(vkCmdClearColorImage) X(vkCmdClearDepthStencilImage) X(vkCmdCopyImageToBuffer) \
    X(vkCmdCopyBufferToImage) X(vkCmdBlitImage) X(vkCmdCopyImage) \
    X(vkCreateShaderModule) X(vkDestroyShaderModule) X(vkCreatePipelineLayout) X(vkDestroyPipelineLayout) \
    X(vkCreateGraphicsPipelines) X(vkDestroyPipeline) X(vkCreateRenderPass) X(vkDestroyRenderPass) \
    X(vkCreateFramebuffer) X(vkDestroyFramebuffer) X(vkCreateDescriptorSetLayout) X(vkDestroyDescriptorSetLayout) \
    X(vkCreateDescriptorPool) X(vkDestroyDescriptorPool) X(vkResetDescriptorPool) X(vkAllocateDescriptorSets) \
    X(vkUpdateDescriptorSets) X(vkCreateSampler) X(vkDestroySampler) X(vkCreateBufferView) X(vkDestroyBufferView) \
    X(vkCmdBeginRenderPass) X(vkCmdEndRenderPass) X(vkCmdBindPipeline) X(vkCmdBindDescriptorSets) \
    X(vkCmdBindVertexBuffers) X(vkCmdBindIndexBuffer) X(vkCmdDrawIndexed) X(vkCmdDraw) X(vkCmdSetViewport) \
    X(vkCmdSetScissor) X(vkCmdClearAttachments) X(vkCmdPushConstants) \
    X(vkCreateQueryPool) X(vkCmdResetQueryPool) X(vkCmdWriteTimestamp) X(vkGetQueryPoolResults) \
    X(vkCreatePipelineCache) X(vkGetPipelineCacheData) X(vkDestroyPipelineCache) X(vkCmdCopyBuffer) X(vkFlushMappedMemoryRanges)

#define VKC_DECL(n) extern PFN_##n n;
VKC_FUNCS(VKC_DECL)
VKC_DEV_FUNCS(VKC_DECL)
#undef VKC_DECL

typedef struct {
    VkInstance inst;
    VkPhysicalDevice pd;
    VkDevice dev;
    VkQueue q;
    uint32_t qfam;
    VkCommandPool pool;
    VkPhysicalDeviceProperties props;
    VkPhysicalDeviceFeatures feat;
    VkPhysicalDeviceMemoryProperties mem;
    int dual_src, logic_op;
    VkFormat depth_fmt;
} VkCore;
extern VkCore g_vk;

typedef struct { VkBuffer buf; VkDeviceMemory mem; VkDeviceSize size; void *map; VkMemoryPropertyFlags flags; } VkcBuffer;
typedef struct { VkImage img; VkDeviceMemory mem; VkImageView view; VkFormat fmt; int w, h; VkImageLayout layout; VkImageAspectFlags aspect;
                 int blk; VkDeviceSize moff, msize; } VkcImage;



int  vkc_init(PFN_vkGetInstanceProcAddr gip, const char *const *inst_exts, uint32_t n_inst_exts);
void vkc_shutdown(void);
int  vkc_buffer(VkcBuffer *b, VkDeviceSize size, VkBufferUsageFlags usage, VkMemoryPropertyFlags want, VkMemoryPropertyFlags fallback);
void vkc_buffer_free(VkcBuffer *b);
int  vkc_image(VkcImage *im, int w, int h, VkFormat fmt, VkImageUsageFlags usage, VkImageAspectFlags aspect);
int  vkc_image_levels(VkcImage *im, int w, int h, VkFormat fmt, int levels, VkImageUsageFlags usage, VkImageAspectFlags aspect);
void vkc_image_free(VkcImage *im);
VkCommandBuffer vkc_begin(void);
void vkc_submit_wait(VkCommandBuffer cb);
void vkc_transition(VkCommandBuffer cb, VkcImage *im, VkImageLayout to);




typedef struct { unsigned long long alive, peak, blocks, blocks_peak, in_blocks, own, refused, limit; int mode, switched; } VkcMemStats;
void vkc_mem_stats(VkcMemStats *s);
void vkc_mem_report(void);
int  vkc_mem_check(char *why, int n);

int  vkc_readback(VkcImage *im, void *out);





VkResult vkc_qsubmit(const VkSubmitInfo *si, VkFence f);
unsigned vkc_qnext_submit(void); unsigned long long vkc_qsubmit_time(unsigned n); unsigned long long vkc_qclock(void);
VkResult vkc_qpresent(const VkPresentInfoKHR *pi, PFN_vkQueuePresentKHR fn);
void vkc_qdrain(void);


int  vkc_fence_done(VkFence f);
void vkc_fence_wait(VkFence f);
void vkc_fence_reset(VkFence f);
extern unsigned long long g_vk_fence_races, g_vk_fence_waits;
void vkc_qpresent_wait(void);
int  vkc_qthread_on(void);
void vkc_qperf_note(char *o, int n, double frames);
void vkc_qtotals(double *sub_ms, double *pres_ms, double *wait_ms);
