
#include "vk_core.h"
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>


#define VQ_N 64
typedef struct { int kind; unsigned seq; uint32_t ncb; VkCommandBuffer cb[4]; VkSemaphore wait, sig; VkPipelineStageFlags ws; VkFence f;
                 VkSwapchainKHR sc; uint32_t idx; PFN_vkQueuePresentKHR fn; unsigned subn; } VqJob;
static VqJob vq_ring[VQ_N]; static unsigned vq_head, vq_tail; static int vq_busy, vq_on = -1, vq_stop, vq_presents;
static pthread_t vq_th; static pthread_mutex_t vq_mx = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t vq_cv = PTHREAD_COND_INITIALIZER, vq_done_cv = PTHREAD_COND_INITIALIZER;
static VkResult vq_last_present = VK_SUCCESS;
static VkFence vq_busy_f;
unsigned long long g_vk_fence_races, g_vk_fence_waits;
static unsigned long long vq_sub_ns, vq_pres_ns, vq_wait_ns, vq_nsub, vq_npres;



#define VQ_TN 256
static struct { unsigned n; unsigned long long t; } vq_subt[VQ_TN]; static unsigned vq_subn;
static pthread_mutex_t vq_tmx = PTHREAD_MUTEX_INITIALIZER;
unsigned vkc_qnext_submit(void) { return vq_subn; }
static void vq_subt_put(unsigned n, unsigned long long t) { pthread_mutex_lock(&vq_tmx); vq_subt[n % VQ_TN].n = n; vq_subt[n % VQ_TN].t = t; pthread_mutex_unlock(&vq_tmx); }
unsigned long long vkc_qsubmit_time(unsigned n) {
    pthread_mutex_lock(&vq_tmx); unsigned long long t = vq_subt[n % VQ_TN].n == n ? vq_subt[n % VQ_TN].t : 0; pthread_mutex_unlock(&vq_tmx);
    return t;
}
static unsigned long long vq_now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (unsigned long long)t.tv_sec * 1000000000ull + t.tv_nsec; }
unsigned long long vkc_qclock(void) { return vq_now(); }
static VkResult vq_run(const VqJob *j) {
    unsigned long long t0 = vq_now(); VkResult r;
    if (j->kind == 1) {
        VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, NULL, j->wait ? 1u : 0u, &j->wait, &j->ws, j->ncb, j->cb, j->sig ? 1u : 0u, &j->sig};
        {
            static int dl = -1; if (dl < 0) { const char *e = getenv("VK_SUBMIT_TEST_DELAY_MS"); dl = e ? atoi(e) : 0; }
            static unsigned k; if (dl > 0 && (k++ & 1)) { struct timespec ts = {dl / 1000, (long)(dl % 1000) * 1000000L}; nanosleep(&ts, NULL); }
        }
        r = vkQueueSubmit(g_vk.q, 1, &si, j->f);
        { unsigned long long t1 = vq_now(); vq_subt_put(j->subn, t1);
          __atomic_add_fetch(&vq_sub_ns, t1 - t0, __ATOMIC_RELAXED); __atomic_add_fetch(&vq_nsub, 1, __ATOMIC_RELAXED); }
        if (r != VK_SUCCESS) { fprintf(stderr, "[vk] submit failed (%d) - the graphics driver lost the device?\n", (int)r); exit(1); }
    } else {
        VkPresentInfoKHR pi = {VK_STRUCTURE_TYPE_PRESENT_INFO_KHR, NULL, j->wait ? 1u : 0u, &j->wait, 1, &j->sc, &j->idx, NULL};
        r = j->fn(g_vk.q, &pi);
        __atomic_add_fetch(&vq_pres_ns, vq_now() - t0, __ATOMIC_RELAXED); __atomic_add_fetch(&vq_npres, 1, __ATOMIC_RELAXED);
    }
    return r;
}
static void *vq_main(void *a) {
    (void)a;
    pthread_mutex_lock(&vq_mx);
    for (;;) {
        while (vq_head == vq_tail && !vq_stop) pthread_cond_wait(&vq_cv, &vq_mx);
        if (vq_head == vq_tail) break;
        VqJob j = vq_ring[vq_tail % VQ_N]; vq_busy = 1; vq_busy_f = j.kind == 1 ? j.f : VK_NULL_HANDLE;
        if (j.seq != vq_tail) { fprintf(stderr, "[vk] driver thread: job %u sent as number %u - out of order\n", j.seq, vq_tail); abort(); }
        pthread_mutex_unlock(&vq_mx);
        VkResult r = vq_run(&j);
        pthread_mutex_lock(&vq_mx);
        if (j.kind == 2) { vq_last_present = r; vq_presents--; }
        vq_tail++; vq_busy = 0; vq_busy_f = VK_NULL_HANDLE;
        pthread_cond_broadcast(&vq_done_cv);
    }
    pthread_mutex_unlock(&vq_mx);
    return NULL;
}
static void vq_report(void) {
    fprintf(stderr, "[vk] fences: %llu wait(s) for a submit still queued on the driver thread, %llu fence call(s) while its submit was queued (must be 0; 02 #412)\n",
            g_vk_fence_waits, g_vk_fence_races);
}
int vkc_qthread_on(void) {
    if (vq_on < 0) {
        const char *e = getenv("VK_SUBMIT_THREAD");
        vq_on = e && atoi(e) > 0;
        if (vq_on) { vq_stop = 0;
            if (pthread_create(&vq_th, NULL, vq_main, NULL)) { vq_on = 0; fprintf(stderr, "[vk] driver thread: could not start (VK_SUBMIT_THREAD ignored)\n"); }
            else { fprintf(stderr, "[vk] driver thread on (VK_SUBMIT_THREAD=1): frames are sent to the graphics card from a 2nd thread\n");
                   static int once; if (!once) { once = 1; atexit(vq_report); } } }
    }
    return vq_on;
}
static void vq_push(const VqJob *j) {
    unsigned long long t0 = 0;
    pthread_mutex_lock(&vq_mx);
    while (vq_head - vq_tail >= VQ_N) { if (!t0) t0 = vq_now(); pthread_cond_wait(&vq_done_cv, &vq_mx); }
    vq_ring[vq_head % VQ_N] = *j; vq_ring[vq_head % VQ_N].seq = vq_head; vq_head++;
    if (j->kind == 2) vq_presents++;
    pthread_cond_signal(&vq_cv);
    pthread_mutex_unlock(&vq_mx);
    if (t0) vq_wait_ns += vq_now() - t0;
}
VkResult vkc_qsubmit(const VkSubmitInfo *si, VkFence f) {
    if (!vkc_qthread_on() || si->commandBufferCount > 4 || si->waitSemaphoreCount > 1 || si->signalSemaphoreCount > 1) {
        if (vq_on > 0) vkc_qdrain();
        unsigned long long t0 = vq_now(); VkResult r = vkQueueSubmit(g_vk.q, 1, si, f);
        unsigned long long t1 = vq_now(); vq_subt_put(vq_subn++, t1);
        vq_sub_ns += t1 - t0; vq_nsub++; return r;
    }
    VqJob j; memset(&j, 0, sizeof j); j.kind = 1; j.ncb = si->commandBufferCount; j.subn = vq_subn++;
    for (uint32_t i = 0; i < j.ncb; i++) j.cb[i] = si->pCommandBuffers[i];
    if (si->waitSemaphoreCount) { j.wait = si->pWaitSemaphores[0]; j.ws = si->pWaitDstStageMask[0]; }
    if (si->signalSemaphoreCount) j.sig = si->pSignalSemaphores[0];
    j.f = f; vq_push(&j);
    return VK_SUCCESS;
}
VkResult vkc_qpresent(const VkPresentInfoKHR *pi, PFN_vkQueuePresentKHR fn) {
    if (!vkc_qthread_on() || pi->swapchainCount != 1 || pi->waitSemaphoreCount > 1) {
        if (vq_on > 0) vkc_qdrain();
        unsigned long long t0 = vq_now(); VkResult r = fn(g_vk.q, pi);
        vq_pres_ns += vq_now() - t0; vq_npres++; return r;
    }
    VqJob j; memset(&j, 0, sizeof j); j.kind = 2; j.wait = pi->waitSemaphoreCount ? pi->pWaitSemaphores[0] : VK_NULL_HANDLE;
    j.sc = pi->pSwapchains[0]; j.idx = pi->pImageIndices[0]; j.fn = fn;
    pthread_mutex_lock(&vq_mx); VkResult r = vq_last_present; vq_last_present = VK_SUCCESS; pthread_mutex_unlock(&vq_mx);
    vq_push(&j);
    return r;
}
static void vq_wait_until(int presents_only) {
    if (vq_on <= 0) return;
    unsigned long long t0 = vq_now();
    pthread_mutex_lock(&vq_mx);
    while (presents_only ? vq_presents > 0 : (vq_head != vq_tail || vq_busy)) pthread_cond_wait(&vq_done_cv, &vq_mx);
    pthread_mutex_unlock(&vq_mx);
    vq_wait_ns += vq_now() - t0;
}
void vkc_qdrain(void) { vq_wait_until(0); }
void vkc_qpresent_wait(void) { vq_wait_until(1); }






static int vq_fence_queued(VkFence f) {
    if (vq_busy && vq_busy_f == f) return 1;
    for (unsigned k = vq_tail + (vq_busy ? 1u : 0u); k != vq_head; k++)
        if (vq_ring[k % VQ_N].kind == 1 && vq_ring[k % VQ_N].f == f) return 1;
    return 0;
}
static int vq_fence_settle(VkFence f, int wait) {
    static int raw = -1;
    if (vq_on <= 0 || !f) return 1;
    if (raw < 0) { const char *e = getenv("VK_FENCE_RAW"); raw = e && atoi(e) > 0; }
    int ok = 1; unsigned long long t0 = 0;
    pthread_mutex_lock(&vq_mx);
    if (raw) { if (vq_fence_queued(f)) g_vk_fence_races++; }
    else if (!wait) ok = !vq_fence_queued(f);
    else while (vq_fence_queued(f)) { if (!t0) { t0 = vq_now(); g_vk_fence_waits++; } pthread_cond_wait(&vq_done_cv, &vq_mx); }
    pthread_mutex_unlock(&vq_mx);
    if (t0) vq_wait_ns += vq_now() - t0;
    return ok;
}
int vkc_fence_done(VkFence f) {
    if (!vq_fence_settle(f, 0)) return 0;
    return vkGetFenceStatus(g_vk.dev, f) == VK_SUCCESS;
}
void vkc_fence_wait(VkFence f) { vq_fence_settle(f, 1); vkWaitForFences(g_vk.dev, 1, &f, VK_TRUE, UINT64_MAX); }
void vkc_fence_reset(VkFence f) { vq_fence_settle(f, 1); vkResetFences(g_vk.dev, 1, &f); }
static void vkc_qstop(void) {
    if (vq_on <= 0) return;
    vkc_qdrain();
    pthread_mutex_lock(&vq_mx); vq_stop = 1; pthread_cond_signal(&vq_cv); pthread_mutex_unlock(&vq_mx);
    pthread_join(vq_th, NULL); vq_on = -1;
}
void vkc_qperf_note(char *o, int n, double frames) {
    static unsigned long long s0, p0, w0, ns0, np0;
    unsigned long long s = __atomic_load_n(&vq_sub_ns, __ATOMIC_RELAXED), p = __atomic_load_n(&vq_pres_ns, __ATOMIC_RELAXED),
                       ns = __atomic_load_n(&vq_nsub, __ATOMIC_RELAXED), np = __atomic_load_n(&vq_npres, __ATOMIC_RELAXED), w = vq_wait_ns;
    if (frames > 0 && n > 0 && (ns != ns0 || np != np0))
        snprintf(o, (size_t)n, " | Vulkan driver per frame: %.1f submits %.2f ms, present %.2f ms%s, GX waited %.2f ms for it",
                 (ns - ns0) / frames, (s - s0) / 1e6 / frames, (p - p0) / 1e6 / frames, vq_on > 0 ? " (2nd thread)" : " (GX thread)", (w - w0) / 1e6 / frames);
    s0 = s; p0 = p; w0 = w; ns0 = ns; np0 = np;
}


void vkc_qtotals(double *sub_ms, double *pres_ms, double *wait_ms) {
    *sub_ms = __atomic_load_n(&vq_sub_ns, __ATOMIC_RELAXED) / 1e6; *pres_ms = __atomic_load_n(&vq_pres_ns, __ATOMIC_RELAXED) / 1e6;
    *wait_ms = vq_wait_ns / 1e6;
}

#define VKC_DEF(n) PFN_##n n;
VKC_FUNCS(VKC_DEF)
VKC_DEV_FUNCS(VKC_DEF)
#undef VKC_DEF
VkCore g_vk;


#define VKB_BLOCK (64ull << 20)
#define VKB_BIG   (16ull << 20)
#define VKB_MAX   256
typedef struct { VkDeviceSize off, len; } VkbRange;
typedef struct { VkDeviceMemory mem; uint32_t type; VkDeviceSize size, used; int nfree, cap; VkbRange *fr; } VkbBlock;
static VkbBlock *vkb[VKB_MAX];
static pthread_mutex_t vkb_mx = PTHREAD_MUTEX_INITIALIZER;
static unsigned long long vk_alive, vk_peak, vk_blocks, vk_blocks_peak, vk_in_blocks, vk_own, vk_refused, vk_limit;
static int vk_mode = -2, vk_switched;
static VkDeviceSize vk_min_align = 1;

static void vkb_count(int d) { vk_alive += d; if (vk_alive > vk_peak) vk_peak = vk_alive; }
static void vkb_mode_read(void) {
    if (vk_mode != -2) return;
    const char *e = getenv("VK_MEMBLOCKS"); vk_mode = e && *e ? (!strcmp(e, "auto") ? -1 : atoi(e) ? 1 : 0) : 1;
    const char *l = getenv("VK_MEMBLOCKS_LIMIT");
    vk_limit = l && atoi(l) > 0 ? (unsigned long long)atoi(l) : g_vk.props.limits.maxMemoryAllocationCount;
    if (!vk_limit) vk_limit = 4096;
    const char *al = getenv("VK_MEMBLOCKS_ALIGN");
    vk_min_align = al && atoi(al) > 0 ? (VkDeviceSize)atoi(al) : 1;
}
static int vkb_wanted(void) {
    vkb_mode_read();
    if (vk_mode >= 0) return vk_mode;
    if (!vk_switched && vk_alive * 2 >= vk_limit) {
        vk_switched = 1;
        fprintf(stderr, "[vk] %llu graphics memory allocations alive (this driver allows %llu): images share 64 MB blocks from now on "
                "(v1.99r, VK_MEMBLOCKS=0 off)\n", vk_alive, vk_limit);
    }
    return vk_switched;
}
static int vkb_room(VkbBlock *k) {
    if (k->nfree < k->cap) return 1;
    int nc = k->cap ? k->cap * 2 : 64; VkbRange *n = realloc(k->fr, (size_t)nc * sizeof *n);
    if (!n) return 0;
    k->fr = n; k->cap = nc; return 1;
}

static int vkb_take(uint32_t type, VkDeviceSize size, VkDeviceSize align, VkDeviceSize *off) {
    if (align < vk_min_align) align = vk_min_align;
    for (int pass = 0; pass < 2; pass++) {
        for (int b = 0; b < VKB_MAX; b++) {
            VkbBlock *k = vkb[b];
            if (!k || k->type != type) continue;
            for (int i = 0; i < k->nfree; i++) {
                VkbRange *r = &k->fr[i];
                VkDeviceSize a = (r->off + align - 1) / align * align;
                if (a + size > r->off + r->len) continue;
                VkDeviceSize end = r->off + r->len, head = a - r->off, tail = end - (a + size);
                if (head && tail) {
                    if (!vkb_room(k)) continue;
                    r = &k->fr[i];
                    memmove(&k->fr[i + 2], &k->fr[i + 1], (size_t)(k->nfree - i - 1) * sizeof *r);
                    k->fr[i].len = head; k->fr[i + 1].off = a + size; k->fr[i + 1].len = tail; k->nfree++;
                } else if (head) r->len = head;
                else if (tail) { r->off = a + size; r->len = tail; }
                else { memmove(r, r + 1, (size_t)(k->nfree - i - 1) * sizeof *r); k->nfree--; }
                k->used += size; *off = a; return b + 1;
            }
        }
        if (pass) break;
        int slot = -1; for (int b = 0; b < VKB_MAX; b++) if (!vkb[b]) { slot = b; break; }
        if (slot < 0 || size > VKB_BLOCK) return 0;
        VkbBlock *k = calloc(1, sizeof *k); if (!k) return 0;
        VkMemoryAllocateInfo mai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, VKB_BLOCK, type};
        if (vkAllocateMemory(g_vk.dev, &mai, NULL, &k->mem) != VK_SUCCESS) { free(k); return 0; }
        k->type = type; k->size = VKB_BLOCK; k->nfree = 0;
        if (!vkb_room(k)) { vkFreeMemory(g_vk.dev, k->mem, NULL); free(k); return 0; }
        k->nfree = 1; k->fr[0].off = 0; k->fr[0].len = VKB_BLOCK;
        vkb[slot] = k; vk_blocks++; if (vk_blocks > vk_blocks_peak) vk_blocks_peak = vk_blocks; vkb_count(1);
    }
    return 0;
}
static void vkb_give(int blk, VkDeviceSize off, VkDeviceSize size) {
    VkbBlock *k = vkb[blk - 1]; if (!k) return;
    int i = 0; while (i < k->nfree && k->fr[i].off < off) i++;
    int joinl = i > 0 && k->fr[i - 1].off + k->fr[i - 1].len == off;
    int joinr = i < k->nfree && off + size == k->fr[i].off;
    if (joinl && joinr) { k->fr[i - 1].len += size + k->fr[i].len; memmove(&k->fr[i], &k->fr[i + 1], (size_t)(k->nfree - i - 1) * sizeof(VkbRange)); k->nfree--; }
    else if (joinl) k->fr[i - 1].len += size;
    else if (joinr) { k->fr[i].off = off; k->fr[i].len += size; }
    else if (vkb_room(k)) { memmove(&k->fr[i + 1], &k->fr[i], (size_t)(k->nfree - i) * sizeof(VkbRange)); k->fr[i].off = off; k->fr[i].len = size; k->nfree++; }

    k->used -= size;
    if (!k->used) {
        int other = 0;
        for (int b = 0; b < VKB_MAX; b++) if (b != blk - 1 && vkb[b] && vkb[b]->type == k->type && !vkb[b]->used) other = 1;
        if (other) { vkFreeMemory(g_vk.dev, k->mem, NULL); free(k->fr); free(k); vkb[blk - 1] = NULL; vk_blocks--; vkb_count(-1); }
    }
}
void vkc_mem_stats(VkcMemStats *s) {
    pthread_mutex_lock(&vkb_mx); vkb_mode_read();
    s->alive = vk_alive; s->peak = vk_peak; s->blocks = vk_blocks; s->blocks_peak = vk_blocks_peak; s->in_blocks = vk_in_blocks;
    s->own = vk_own; s->refused = vk_refused; s->limit = vk_limit; s->mode = vk_mode; s->switched = vk_switched;
    pthread_mutex_unlock(&vkb_mx);
}
void vkc_mem_report(void) {
    VkcMemStats s; vkc_mem_stats(&s);
    fprintf(stderr, "[vk] memory allocations: at most %llu alive (this driver allows %llu); images in shared blocks %llu, own %llu; "
            "blocks at most %llu; refused by the driver %llu (VK_MEMBLOCKS %s)\n", s.peak, s.limit, s.in_blocks, s.own, s.blocks_peak,
            s.refused, s.mode == 1 ? "1: always" : s.mode == 0 ? "0: never" : s.switched ? "auto: switched on" : "auto: not needed");
}
int vkc_mem_check(char *why, int n) {
    int bad = 0; pthread_mutex_lock(&vkb_mx);
    for (int b = 0; b < VKB_MAX && !bad; b++) {
        VkbBlock *k = vkb[b]; if (!k) continue;
        VkDeviceSize fsum = 0;
        for (int i = 0; i < k->nfree; i++) {
            VkbRange *r = &k->fr[i]; fsum += r->len;
            if (!r->len || r->off + r->len > k->size) { snprintf(why, n, "block %d range %d outside the block / empty", b, i); bad = 1; break; }
            if (i && k->fr[i - 1].off + k->fr[i - 1].len > r->off) { snprintf(why, n, "block %d ranges %d/%d overlap or unsorted", b, i - 1, i); bad = 1; break; }
            if (i && k->fr[i - 1].off + k->fr[i - 1].len == r->off) { snprintf(why, n, "block %d ranges %d/%d not joined", b, i - 1, i); bad = 1; break; }
        }
        if (!bad && fsum + k->used != k->size) { snprintf(why, n, "block %d: free %llu + used %llu != %llu", b, (unsigned long long)fsum, (unsigned long long)k->used, (unsigned long long)k->size); bad = 1; }
    }
    pthread_mutex_unlock(&vkb_mx); return bad;
}


static int pick_score(VkPhysicalDevice pd) {
    VkPhysicalDeviceProperties p; vkGetPhysicalDeviceProperties(pd, &p);
    if (p.apiVersion < VK_API_VERSION_1_1) return -1;
    return p.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU ? 4 : p.deviceType == VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU ? 3 :
           p.deviceType == VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU ? 2 : 1;
}

int vkc_init(PFN_vkGetInstanceProcAddr gip, const char *const *inst_exts, uint32_t n_inst_exts) {
    memset(&g_vk, 0, sizeof g_vk);
    PFN_vkCreateInstance ci = (PFN_vkCreateInstance)gip(NULL, "vkCreateInstance");
    if (!ci) { fprintf(stderr, "[vk] no vkCreateInstance\n"); return -1; }
    VkApplicationInfo ai = {VK_STRUCTURE_TYPE_APPLICATION_INFO, NULL, "Project Sentinel", 1, "Sentinel", 1, VK_API_VERSION_1_1};
    VkInstanceCreateInfo ici = {VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, NULL, 0, &ai, 0, NULL, n_inst_exts, inst_exts};
    VkResult r = ci(&ici, NULL, &g_vk.inst);
    if (r != VK_SUCCESS) { fprintf(stderr, "[vk] vkCreateInstance failed (%d)\n", (int)r); return -1; }
#define VKC_LOADI(n) n = (PFN_##n)gip(g_vk.inst, #n); if (!n) { fprintf(stderr, "[vk] missing %s\n", #n); return -1; }
    VKC_FUNCS(VKC_LOADI)
#undef VKC_LOADI
    uint32_t nd = 0; vkEnumeratePhysicalDevices(g_vk.inst, &nd, NULL);
    if (!nd) { fprintf(stderr, "[vk] no Vulkan GPU\n"); return -1; }
    VkPhysicalDevice pds[8]; if (nd > 8) nd = 8; vkEnumeratePhysicalDevices(g_vk.inst, &nd, pds);
    int best = -1, bs = -1;
    const char *e = getenv("VK_DEVICE");
    if (e && *e && atoi(e) >= 0 && (uint32_t)atoi(e) < nd) best = atoi(e);
    else for (uint32_t i = 0; i < nd; i++) { int s = pick_score(pds[i]); if (s > bs) { bs = s; best = (int)i; } }
    if (best < 0) { fprintf(stderr, "[vk] no GPU with Vulkan 1.1\n"); return -1; }
    g_vk.pd = pds[best];
    vkGetPhysicalDeviceProperties(g_vk.pd, &g_vk.props);
    vkGetPhysicalDeviceFeatures(g_vk.pd, &g_vk.feat);
    vkGetPhysicalDeviceMemoryProperties(g_vk.pd, &g_vk.mem);
    uint32_t nq = 0; vkGetPhysicalDeviceQueueFamilyProperties(g_vk.pd, &nq, NULL);
    VkQueueFamilyProperties qf[16]; if (nq > 16) nq = 16; vkGetPhysicalDeviceQueueFamilyProperties(g_vk.pd, &nq, qf);
    g_vk.qfam = UINT32_MAX;
    for (uint32_t i = 0; i < nq; i++) if (qf[i].queueFlags & VK_QUEUE_GRAPHICS_BIT) { g_vk.qfam = i; break; }
    if (g_vk.qfam == UINT32_MAX) { fprintf(stderr, "[vk] no graphics queue\n"); return -1; }
    float prio = 1.0f;
    VkDeviceQueueCreateInfo qci = {VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, NULL, 0, g_vk.qfam, 1, &prio};
    VkPhysicalDeviceFeatures en; memset(&en, 0, sizeof en);
    en.dualSrcBlend = g_vk.feat.dualSrcBlend; en.logicOp = g_vk.feat.logicOp; en.depthClamp = g_vk.feat.depthClamp;
    en.independentBlend = g_vk.feat.independentBlend; en.textureCompressionBC = g_vk.feat.textureCompressionBC;
    en.fragmentStoresAndAtomics = g_vk.feat.fragmentStoresAndAtomics;
    en.samplerAnisotropy = g_vk.feat.samplerAnisotropy;
    en.shaderClipDistance = g_vk.feat.shaderClipDistance;
    g_vk.dual_src = en.dualSrcBlend; g_vk.logic_op = en.logicOp;
    const char *dev_exts[4]; uint32_t ndx = 0;
    if (inst_exts) dev_exts[ndx++] = "VK_KHR_swapchain";
    VkDeviceCreateInfo dci = {VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, NULL, 0, 1, &qci, 0, NULL, ndx, dev_exts, &en};
    r = vkCreateDevice(g_vk.pd, &dci, NULL, &g_vk.dev);
    if (r != VK_SUCCESS) { fprintf(stderr, "[vk] vkCreateDevice failed (%d)\n", (int)r); return -1; }
#define VKC_LOADD(n) n = (PFN_##n)vkGetDeviceProcAddr(g_vk.dev, #n); if (!n) { fprintf(stderr, "[vk] missing %s\n", #n); return -1; }
    VKC_DEV_FUNCS(VKC_LOADD)
#undef VKC_LOADD
    vkGetDeviceQueue(g_vk.dev, g_vk.qfam, 0, &g_vk.q);
    VkCommandPoolCreateInfo pci = {VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, NULL, VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT, g_vk.qfam};
    if (vkCreateCommandPool(g_vk.dev, &pci, NULL, &g_vk.pool) != VK_SUCCESS) return -1;
    g_vk.depth_fmt = VK_FORMAT_D32_SFLOAT;
    fprintf(stderr, "[vk] device: %s (Vulkan %u.%u, GPU %d of %u; dual-source blend %s, logic op %s)\n", g_vk.props.deviceName,
            VK_API_VERSION_MAJOR(g_vk.props.apiVersion), VK_API_VERSION_MINOR(g_vk.props.apiVersion), best, nd,
            g_vk.dual_src ? "yes" : "no", g_vk.logic_op ? "yes" : "no");
    return 0;
}

void vkc_shutdown(void) {
    if (g_vk.dev) { vkc_qstop(); vkDeviceWaitIdle(g_vk.dev);
        for (int b = 0; b < VKB_MAX; b++) if (vkb[b]) { vkFreeMemory(g_vk.dev, vkb[b]->mem, NULL); free(vkb[b]->fr); free(vkb[b]); vkb[b] = NULL; }
        vk_alive = vk_peak = vk_blocks = vk_blocks_peak = vk_in_blocks = vk_own = vk_refused = 0; vk_switched = 0; vk_mode = -2; vkDestroyCommandPool(g_vk.dev, g_vk.pool, NULL); vkDestroyDevice(g_vk.dev, NULL); }
    if (g_vk.inst) vkDestroyInstance(g_vk.inst, NULL);
    memset(&g_vk, 0, sizeof g_vk);
}

static int mem_type(uint32_t bits, VkMemoryPropertyFlags want) {
    for (uint32_t i = 0; i < g_vk.mem.memoryTypeCount; i++)
        if ((bits >> i & 1) && (g_vk.mem.memoryTypes[i].propertyFlags & want) == want) return (int)i;
    return -1;
}

int vkc_buffer(VkcBuffer *b, VkDeviceSize size, VkBufferUsageFlags usage, VkMemoryPropertyFlags want, VkMemoryPropertyFlags fallback) {
    memset(b, 0, sizeof *b);
    VkBufferCreateInfo bci = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, NULL, 0, size, usage, VK_SHARING_MODE_EXCLUSIVE, 0, NULL};
    if (vkCreateBuffer(g_vk.dev, &bci, NULL, &b->buf) != VK_SUCCESS) return -1;
    VkMemoryRequirements mr; vkGetBufferMemoryRequirements(g_vk.dev, b->buf, &mr);
    int t = mem_type(mr.memoryTypeBits, want);
    if (t < 0) t = mem_type(mr.memoryTypeBits, fallback);
    if (t < 0) return -1;
    VkMemoryAllocateInfo mai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, mr.size, (uint32_t)t};
    if (vkAllocateMemory(g_vk.dev, &mai, NULL, &b->mem) != VK_SUCCESS) return -1;
    pthread_mutex_lock(&vkb_mx); vkb_count(1); pthread_mutex_unlock(&vkb_mx);
    vkBindBufferMemory(g_vk.dev, b->buf, b->mem, 0);
    b->size = size; b->flags = g_vk.mem.memoryTypes[t].propertyFlags;
    if (g_vk.mem.memoryTypes[t].propertyFlags & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT) vkMapMemory(g_vk.dev, b->mem, 0, VK_WHOLE_SIZE, 0, &b->map);
    return 0;
}
void vkc_buffer_free(VkcBuffer *b) {
    if (b->map) vkUnmapMemory(g_vk.dev, b->mem);
    if (b->buf) vkDestroyBuffer(g_vk.dev, b->buf, NULL);
    if (b->mem) { vkFreeMemory(g_vk.dev, b->mem, NULL); pthread_mutex_lock(&vkb_mx); vkb_count(-1); pthread_mutex_unlock(&vkb_mx); }
    memset(b, 0, sizeof *b);
}

int vkc_image(VkcImage *im, int w, int h, VkFormat fmt, VkImageUsageFlags usage, VkImageAspectFlags aspect) {
    return vkc_image_levels(im, w, h, fmt, 1, usage, aspect);
}

int vkc_image_levels(VkcImage *im, int w, int h, VkFormat fmt, int levels, VkImageUsageFlags usage, VkImageAspectFlags aspect) {
    memset(im, 0, sizeof *im);
    VkImageCreateInfo ici = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, NULL, 0, VK_IMAGE_TYPE_2D, fmt, {(uint32_t)w, (uint32_t)h, 1}, (uint32_t)(levels < 1 ? 1 : levels), 1,
                             VK_SAMPLE_COUNT_1_BIT, VK_IMAGE_TILING_OPTIMAL, usage, VK_SHARING_MODE_EXCLUSIVE, 0, NULL, VK_IMAGE_LAYOUT_UNDEFINED};
    if (vkCreateImage(g_vk.dev, &ici, NULL, &im->img) != VK_SUCCESS) return -1;
    VkMemoryRequirements mr; vkGetImageMemoryRequirements(g_vk.dev, im->img, &mr);
    int t = mem_type(mr.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    if (t < 0) t = mem_type(mr.memoryTypeBits, 0);
    if (t < 0) return -1;
    VkMemoryAllocateInfo mai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, mr.size, (uint32_t)t};
    VkDeviceSize off = 0;
    pthread_mutex_lock(&vkb_mx);
    int use = mr.size <= VKB_BIG && vkb_wanted();
    if (use && (im->blk = vkb_take((uint32_t)t, mr.size, mr.alignment, &off))) { im->mem = vkb[im->blk - 1]->mem; vk_in_blocks++; }
    else {
        VkResult r = vkAllocateMemory(g_vk.dev, &mai, NULL, &im->mem);
        if (r != VK_SUCCESS) {
            vk_refused++; im->mem = VK_NULL_HANDLE;
            if (mr.size > VKB_BIG || !(im->blk = vkb_take((uint32_t)t, mr.size, mr.alignment, &off))) { pthread_mutex_unlock(&vkb_mx); return -1; }
            im->mem = vkb[im->blk - 1]->mem; vk_in_blocks++;
        } else { vkb_count(1); vk_own++; }
    }
    im->moff = off; im->msize = mr.size;
    pthread_mutex_unlock(&vkb_mx);
    vkBindImageMemory(g_vk.dev, im->img, im->mem, off);
    VkImageViewCreateInfo vci = {VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, NULL, 0, im->img, VK_IMAGE_VIEW_TYPE_2D, fmt,
                                 {VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_IDENTITY},
                                 {aspect, 0, (uint32_t)(levels < 1 ? 1 : levels), 0, 1}};
    if (vkCreateImageView(g_vk.dev, &vci, NULL, &im->view) != VK_SUCCESS) return -1;
    im->fmt = fmt; im->w = w; im->h = h; im->layout = VK_IMAGE_LAYOUT_UNDEFINED; im->aspect = aspect;
    return 0;
}
void vkc_image_free(VkcImage *im) {
    if (im->view) vkDestroyImageView(g_vk.dev, im->view, NULL);
    if (im->img) vkDestroyImage(g_vk.dev, im->img, NULL);
    if (im->blk) { pthread_mutex_lock(&vkb_mx); vkb_give(im->blk, im->moff, im->msize); vk_in_blocks--; pthread_mutex_unlock(&vkb_mx); }
    else if (im->mem) { vkFreeMemory(g_vk.dev, im->mem, NULL); pthread_mutex_lock(&vkb_mx); vkb_count(-1); vk_own--; pthread_mutex_unlock(&vkb_mx); }
    memset(im, 0, sizeof *im);
}

VkCommandBuffer vkc_begin(void) {
    VkCommandBufferAllocateInfo cai = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, NULL, g_vk.pool, VK_COMMAND_BUFFER_LEVEL_PRIMARY, 1};
    VkCommandBuffer cb; vkAllocateCommandBuffers(g_vk.dev, &cai, &cb);
    VkCommandBufferBeginInfo bi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, NULL, VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT, NULL};
    vkBeginCommandBuffer(cb, &bi);
    return cb;
}
void vkc_submit_wait(VkCommandBuffer cb) {
    vkEndCommandBuffer(cb);
    VkFenceCreateInfo fci = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO, NULL, 0};
    VkFence f; vkCreateFence(g_vk.dev, &fci, NULL, &f);
    VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, NULL, 0, NULL, NULL, 1, &cb, 0, NULL};

    vkc_qdrain();
    unsigned long long t0 = vq_now(); VkResult r = vkQueueSubmit(g_vk.q, 1, &si, f);
    vq_sub_ns += vq_now() - t0; vq_nsub++;
    if (r != VK_SUCCESS) { fprintf(stderr, "[vk] submit failed (%d) - the graphics driver lost the device?\n", (int)r); exit(1); }
    vkWaitForFences(g_vk.dev, 1, &f, VK_TRUE, UINT64_MAX);
    vkDestroyFence(g_vk.dev, f, NULL);
    vkFreeCommandBuffers(g_vk.dev, g_vk.pool, 1, &cb);
}

void vkc_transition(VkCommandBuffer cb, VkcImage *im, VkImageLayout to) {
    if (im->layout == to) return;
    VkImageMemoryBarrier b = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, NULL, VK_ACCESS_MEMORY_WRITE_BIT,
                              VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT, im->layout, to,
                              VK_QUEUE_FAMILY_IGNORED, VK_QUEUE_FAMILY_IGNORED, im->img, {im->aspect, 0, VK_REMAINING_MIP_LEVELS, 0, 1}};
    vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 0, NULL, 0, NULL, 1, &b);
    im->layout = to;
}

int vkc_readback(VkcImage *im, void *out) {
    VkDeviceSize sz = (VkDeviceSize)im->w * im->h * 4;
    VkcBuffer st;
    if (vkc_buffer(&st, sz, VK_BUFFER_USAGE_TRANSFER_DST_BIT, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_CACHED_BIT,
                   VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) return -1;
    VkCommandBuffer cb = vkc_begin();
    vkc_transition(cb, im, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    VkBufferImageCopy bic = {0, 0, 0, {im->aspect, 0, 0, 1}, {0, 0, 0}, {(uint32_t)im->w, (uint32_t)im->h, 1}};
    vkCmdCopyImageToBuffer(cb, im->img, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, st.buf, 1, &bic);
    vkc_submit_wait(cb);
    VkMappedMemoryRange mr = {VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE, NULL, st.mem, 0, VK_WHOLE_SIZE};
    vkInvalidateMappedMemoryRanges(g_vk.dev, 1, &mr);
    memcpy(out, st.map, sz);
    vkc_buffer_free(&st);
    return 0;
}
