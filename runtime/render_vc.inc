















#define VC_SLOTS (1u << 17)
#define VC_CHUNKS 32
#define VC_CMDS 4096
typedef struct { u64 key; u32 voff, ioff, ni, chunk; } VcEnt;
typedef struct { u32 ioff, ni, voff, snap, chunk; } VcCmd;
static int vc_on = -1;
static VcEnt *vc_tab; static u8 *vc_map;
static u32 vc_chunk_bytes, vc_cur = 0, vc_pos;
static unsigned long long vc_last[VC_CHUNKS];

static unsigned long long vc_serial;
#define VC_FENCES 64
static struct { GLsync f; unsigned long long serial; } vc_fq[VC_FENCES]; static int vc_fq_n;
static unsigned long long vc_fenced;
#ifdef SENTINEL_VK
static unsigned long long vr_sub, vr_done; static void vr_submit_wait(void);
#define VC_VK vkr
#else
#define VC_VK 0
#endif
static u32 vc_gen[VC_CHUNKS];
static VcCmd vc_cmd[VC_CMDS];
unsigned long long g_vc_hits, g_vc_miss, g_vc_hit_verts, g_vc_miss_verts, g_vc_reuse, g_vc_waits, g_vc_big, g_vc_draws, g_vc_full, g_vc_fence_now;
static u32 *vc_tgen;
static int vc_want(void) { if (vc_on < 0) { const char *e = getenv("VTXCACHE"); vc_on = e && *e == '1' ? 2 : 0; } return vc_on; }


static unsigned long long vc_bytes(void) {
    const char *e = getenv("VTXCACHE_MB"); unsigned long long mb = e && atoi(e) >= 32 ? (unsigned long long)atoi(e) : 128;
    const char *tk = getenv("VTXCACHE_TEST_KB");
    return tk && atoi(tk) >= 256 ? (unsigned long long)atoi(tk) << 10 : mb << 20;
}

static int vc_table_init(u8 *map, unsigned long long bytes, const char *who, const char *where) {
    vc_tab = calloc(VC_SLOTS, sizeof *vc_tab); vc_tgen = calloc(VC_SLOTS, 4);
    if (!vc_tab || !vc_tgen) { fprintf(stderr, "[%s] vertex cache: no table - off\n", who); return 0; }
    vc_map = map; vc_chunk_bytes = (u32)(bytes / VC_CHUNKS) & ~255u;
    vc_on = 1;
    fprintf(stderr, "[%s] vertex cache on: %llu KB arena (%s), %d chunks (VTXCACHE=1)\n", who, bytes >> 10, where, VC_CHUNKS);
    return 1;
}


static char *vc_shader(const char *vs) {
    const char *a0 = "layout(location=8) in uvec4 a_idx;\n", *b0 = "    SB = int(a_idx.x) * 816;\n";
    const char *pa = strstr(vs, a0), *pb = strstr(vs, b0);
    if (!pa || !pb || pb < pa) return NULL;
    const char *a1 = "layout(location=8) in uvec4 a_idx; layout(location=9) in uint a_snap;\n";
    const char *b1 = "    SB = int(a_idx.x == 0xFFFFFFFFu ? a_snap : a_idx.x) * 816;\n";
    size_t n = strlen(vs) + strlen(a1) + strlen(b1) + 1; char *o = malloc(n), *w = o;
    memcpy(w, vs, (size_t)(pa - vs)); w += pa - vs; strcpy(w, a1); w += strlen(a1);
    const char *s = pa + strlen(a0); memcpy(w, s, (size_t)(pb - s)); w += pb - s; strcpy(w, b1); w += strlen(b1);
    strcpy(w, pb + strlen(b0));
    return o;
}

static u64 vc_key(const u8 *p, const VProg *P, u32 prim, u32 n) {
    u64 h = 0x9E3779B97F4A7C15ull ^ ((u64)n << 32 | prim);
    #define VC_MIX(x) do { h ^= (u64)(x); h *= 0xBF58476D1CE4E5B9ull; h ^= h >> 31; } while (0)
    const u8 *s = p; size_t bytes = (size_t)n * P->vsize, i = 0;
    for (; i + 8 <= bytes; i += 8) { u64 w; memcpy(&w, s + i, 8); VC_MIX(w); }
    { u64 w = 0; memcpy(&w, s + i, bytes - i); VC_MIX(w ^ (bytes - i) << 56); }
    const u32 *tw = (const u32 *)P->tmpl; for (int k = 0; k < (int)(sizeof P->tmpl / 4); k++) VC_MIX(tw[k]);
    VC_MIX(P->vsize); VC_MIX(P->nops); VC_MIX(P->lo); VC_MIX(P->nbt); VC_MIX(P->posf);
    for (int k = 0; k < P->nops; k++) {
        const VOp *v = &P->op[k]; u64 d; memcpy(&d, v, sizeof d < sizeof *v ? sizeof d : sizeof *v); VC_MIX(d);
        VC_MIX(v->base); VC_MIX(v->stride); VC_MIX(v->size); VC_MIX(v->dst); VC_MIX(v->fmt); VC_MIX(v->n); VC_MIX(*(const u32 *)&v->sc);
        if (v->mode < 2) continue;
        const u8 *q0 = p + P->soff[k];
        for (u32 j = 0; j < n; j++, q0 += P->vsize) {
            const u8 *sp = q0, *q = vop_ptr(v, &sp); u32 m = 0;
            for (; m + 8 <= v->size; m += 8) { u64 w; memcpy(&w, q + m, 8); VC_MIX(w); }
            if (m < v->size) { u64 w = 0; memcpy(&w, q + m, v->size - m); VC_MIX(w); }
            for (int r = 1; r < v->reps; r++) { const u8 *q2 = vop_ptr(v, &sp); u64 w = 0; memcpy(&w, q2, v->size < 8 ? v->size : 8); VC_MIX(w); }
        }
    }
    #undef VC_MIX
    return h | 1;
}
static VcEnt *vc_find(u64 key, u32 *slot) {
    u32 i = (u32)(key >> 17) & (VC_SLOTS - 1);
    for (int s = 0; s < 64; s++, i = (i + 1) & (VC_SLOTS - 1)) {
        VcEnt *e = &vc_tab[i];
        if (!e->key || vc_tgen[i] != vc_gen[e->chunk]) { if (slot) *slot = i; if (!e->key) return NULL; continue; }
        if (e->key == key) { if (slot) *slot = i; return e; }
    }
    if (slot) *slot = (u32)(key >> 17) & (VC_SLOTS - 1);
    return NULL;
}





static int vc_victim(void) {
    int best = -1;
    for (int c = 0; c < VC_CHUNKS; c++) if (c != (int)vc_cur && (best < 0 || vc_last[c] < vc_last[best])) best = c;
#ifdef SENTINEL_VK
    if (vkr && vc_last[best] > vr_sub) return -1;
#endif
    for (int i = 0; i < vc_ncmd; i++) if (vc_cmd[i].chunk == (u32)best) return -1;
    return best;
}


static int vc_fits(u32 n) {
    const u32 vs = GPU_VW * 4, base = vc_cur * vc_chunk_bytes;
    u32 vb = (base + vc_pos + vs - 1) / vs * vs;
    if (((vb + n * vs + 3) & ~3u) + n * 24 <= base + vc_chunk_bytes) return 1;
    return vc_victim() >= 0;
}
static void vc_fence_pop(int wait) {
    if (wait) { GLenum r = glClientWaitSync(vc_fq[0].f, 0, 0);
                if (r == GL_TIMEOUT_EXPIRED) { g_vc_waits++; glClientWaitSync(vc_fq[0].f, GL_SYNC_FLUSH_COMMANDS_BIT, 2000000000ull); } }
    glDeleteSync(vc_fq[0].f);
    memmove(vc_fq, vc_fq + 1, (size_t)--vc_fq_n * sizeof vc_fq[0]);
}
static void vc_fence_push(void) {
    if (vc_fq_n == VC_FENCES) vc_fence_pop(1);
    vc_fq[vc_fq_n].f = glFenceSync(GL_SYNC_GPU_COMMANDS_COMPLETE, 0); vc_fq[vc_fq_n++].serial = vc_serial;
    vc_fenced = vc_serial;
}
static void vc_wait_chunk(int c) {
#ifdef SENTINEL_VK
    if (vkr) { if (vc_last[c] > vr_done) { g_vc_waits++; vr_submit_wait(); } return; }
#endif
    unsigned long long s = vc_last[c];
    if (!s) return;
    if (s > vc_fenced) { g_vc_fence_now++; vc_fence_push(); }
    while (vc_fq_n && vc_fq[0].serial <= s) vc_fence_pop(1);
    if (vc_fq_n) vc_fence_pop(1);
}
static int vc_room(u32 vbytes, u32 ibytes, u32 *voff, u32 *ioff) {
    const u32 vs = GPU_VW * 4;
    for (int tries = 0; tries < 2; tries++) {
        u32 base = vc_cur * vc_chunk_bytes, lim = base + vc_chunk_bytes;
        u32 vb = (base + vc_pos + vs - 1) / vs * vs;
        u32 ib = (vb + vbytes + 3) & ~3u;
        if (ib + ibytes <= lim) { *voff = vb / vs; *ioff = ib / 4; vc_pos = ib + ibytes - base; return 1; }
        int best = vc_victim();
        if (best < 0) { g_vc_full++; return 0; }
        vc_wait_chunk(best);

        vc_cur = (u32)best; vc_pos = 0; vc_gen[best]++; g_vc_reuse++;
    }
    return 0;
}
static void vc_cmd_push(u32 ioff, u32 ni, u32 voff, u32 snap, u32 chunk);

static int vc_lookup(const u8 *p, const VProg *P, u32 prim, u32 n, u32 snap, u64 *key) {
    if (vc_on != 1 || (u64)n * GPU_VW * 4 + (u64)n * 24 > vc_chunk_bytes / 4) { if (vc_on == 1) g_vc_big++; return -1; }
    u64 k = vc_key(p, P, prim, n);
    VcEnt *e = vc_find(k, NULL);
    if (e) { g_vc_hits++; g_vc_hit_verts += n; vc_cmd_push(e->ioff, e->ni, e->voff, snap, e->chunk); return 1; }
    if (!vc_fits(n)) { g_vc_full++; return -1; }
    *key = k; return 0;
}

static void vc_store(u64 key, u32 vbase, u32 n, u32 i0, u32 snap) {
    u32 ni = (u32)gpu_ni - i0, voff, ioff;
    if (!ni) { gpu_nv = (int)vbase; return; }
    if (!vc_room(n * GPU_VW * 4, ni * 4, &voff, &ioff)) return;
    u32 *dv = (u32 *)vc_map + (size_t)voff * GPU_VW, *di = (u32 *)vc_map + ioff;
    memcpy(dv, &gpu_vbuf[vbase * GPU_VW], (size_t)n * GPU_VW * 4);
    for (u32 i = 0; i < n; i++) dv[i * GPU_VW + 32] = 0xFFFFFFFFu;
    for (u32 i = 0; i < ni; i++) di[i] = gpu_ibuf[i0 + i] - vbase + voff;

    u32 slot; (void)vc_find(key, &slot);
    vc_tab[slot] = (VcEnt){key, voff, ioff, ni, vc_cur}; vc_tgen[slot] = vc_gen[vc_cur];
    g_vc_miss++; g_vc_miss_verts += n;
    gpu_nv = (int)vbase; gpu_ni = (int)i0;
    vc_cmd_push(ioff, ni, voff, snap, vc_cur);
}
static void vc_cmd_push(u32 ioff, u32 ni, u32 voff, u32 snap, u32 chunk) {
    if (vc_ncmd == VC_CMDS) gpu_flush_batch();
    if (gpu_ni) gpu_flush_batch();
    VcCmd *l = vc_ncmd ? &vc_cmd[vc_ncmd - 1] : NULL;
    if (l && l->snap == snap && l->chunk == chunk && l->ioff + l->ni == ioff) l->ni += ni;


    else vc_cmd[vc_ncmd++] = (VcCmd){ioff, ni, voff, snap, chunk};
#ifdef SENTINEL_VK
    if (vkr) vc_last[chunk] = vr_sub + 1;
    else
#endif
    vc_last[chunk] = vc_serial + 1;
    n_tris += ni / 3;
}

static GLuint vc_gl_buf, vc_gl_vao, vc_gl_ids, vc_gl_indbuf;
static int vc_gl_ind;
static PStream vc_ps_ind;
static void vc_gl_init(void) {
    if (vc_want() != 2) return;
    vc_on = 0;
    if (!gpu_persist || !fn_glBufferStorage) { fprintf(stderr, "[gl] vertex cache: needs the persistent streams (buffer storage) - off\n"); return; }
    unsigned long long bytes = vc_bytes();
    glGenBuffers(1, &vc_gl_buf); glGenVertexArrays(1, &vc_gl_vao);
    glBindVertexArray(vc_gl_vao); glBindBuffer(GL_ARRAY_BUFFER, vc_gl_buf);
    while (glGetError()) {}
    fn_glBufferStorage(GL_ARRAY_BUFFER, (GLsizeiptr)bytes, 0, GL_MAP_WRITE_BIT | GL_MAP_PERSISTENT_BIT | GL_MAP_COHERENT_BIT);
    u8 *map = glGetError() ? 0 : (u8 *)glMapBufferRange(GL_ARRAY_BUFFER, 0, (GLsizeiptr)bytes, GL_MAP_WRITE_BIT | GL_MAP_PERSISTENT_BIT | GL_MAP_COHERENT_BIT);
    if (map) {
        const int stride = GPU_VW * 4;
        for (int i = 0; i < 8; i++) { glEnableVertexAttribArray(i); glVertexAttribPointer(i, 4, GL_FLOAT, GL_FALSE, stride, (void *)(intptr_t)(i * 16)); }
        glEnableVertexAttribArray(8); glVertexAttribIPointer(8, 4, GL_UNSIGNED_INT, stride, (void *)(intptr_t)128);
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, vc_gl_buf);




        GLint mj = 0, mn = 0; glGetIntegerv(GL_MAJOR_VERSION, &mj); glGetIntegerv(GL_MINOR_VERSION, &mn);
        const char *fk = getenv("GL_FAKE_CAPS"), *ie = getenv("VTXCACHE_GL_INDIRECT"); int fake = fk && *fk, ver = fake ? atoi(fk) : mj * 10 + mn;
        vc_gl_ind = fn_glMultiDrawElementsIndirect && fn_glVertexAttribDivisor && !(ie && *ie == '0')
                    && (ver >= 43 || (!fake && gl_has_ext("GL_ARB_multi_draw_indirect") && gl_has_ext("GL_ARB_base_instance")));
        if (vc_gl_ind) {
            glGenBuffers(1, &vc_gl_ids); glBindBuffer(GL_ARRAY_BUFFER, vc_gl_ids);
            u32 *ids = malloc((size_t)xring_slots * 4); for (u32 i = 0; i < xring_slots; i++) ids[i] = i;
            glBufferData(GL_ARRAY_BUFFER, (GLsizeiptr)xring_slots * 4, ids, GL_STREAM_DRAW); free(ids);
            glGenBuffers(1, &vc_gl_indbuf);
            if (!pstream_init(&vc_ps_ind, GL_DRAW_INDIRECT_BUFFER, vc_gl_indbuf, 1u << 20)) vc_gl_ind = 0;
            else { glBindBuffer(GL_ARRAY_BUFFER, vc_gl_ids);
                   glEnableVertexAttribArray(9); glVertexAttribIPointer(9, 1, GL_UNSIGNED_INT, 4, 0); glVertexAttribDivisor(9, 1); }
        }
    }
    glBindVertexArray(gpu_vao); glBindBuffer(GL_ARRAY_BUFFER, gpu_vbo);
    if (!map) { fprintf(stderr, "[gl] vertex cache: no mapped arena - off\n"); return; }
    vc_table_init(map, bytes, "gl", vc_gl_ind ? "a persistent buffer, one draw call a batch" : "a persistent buffer, a draw call each");
}
static u32 vc_gl_snap = 0xFFFFFFFFu;
static void vc_gl_draw(void) {
    glBindVertexArray(vc_gl_vao);
    vc_serial++;
    if (vc_gl_ind) {
        u32 off = pstream_alloc(&vc_ps_ind, (u32)vc_ncmd * 20, 4), *w = (u32 *)(vc_ps_ind.map + off);
        for (int i = 0; i < vc_ncmd; i++, w += 5) {
            const VcCmd *c = &vc_cmd[i];
            w[0] = c->ni; w[1] = 1; w[2] = c->ioff; w[3] = 0; w[4] = c->snap;
            vc_last[c->chunk] = vc_serial;
        }
        glBindBuffer(GL_DRAW_INDIRECT_BUFFER, vc_gl_indbuf);
        glMultiDrawElementsIndirect(GL_TRIANGLES, GL_UNSIGNED_INT, (void *)(intptr_t)off, vc_ncmd, 0);
        if (vc_ps_ind.pend) pstream_fence(&vc_ps_ind);
    } else
    for (int i = 0; i < vc_ncmd; i++) {
        const VcCmd *c = &vc_cmd[i];
        if (c->snap != vc_gl_snap) { glVertexAttribI1ui(9, c->snap); vc_gl_snap = c->snap; }
        glDrawElements(GL_TRIANGLES, (GLsizei)c->ni, GL_UNSIGNED_INT, (void *)(intptr_t)((size_t)c->ioff * 4));

        vc_last[c->chunk] = vc_serial;
    }
    glBindVertexArray(gpu_vao);
    if (vc_serial - vc_fenced >= 16) vc_fence_push();

    g_vc_draws += (unsigned long long)vc_ncmd;
    vc_ncmd = 0;
}
static char vc_rep_fence[64];
void vc_report(void) {
    if (vc_want() == 0) return;
    if (vc_on != 1) return;
    unsigned long long v = g_vc_hit_verts + g_vc_miss_verts;
    fprintf(stderr, "[%s] vertex cache: %llu primitives drawn from it, %llu decoded into it (%.1f %% of %llu vertices from the arena), "
            "%llu chunks reused, %llu waits for the card, %llu too big for it, %llu draws, %llu drawn the old way (arena full)%s\n",
            VC_VK ? "vk" : "gl", g_vc_hits, g_vc_miss, v ? 100.0 * g_vc_hit_verts / v : 0.0, v, g_vc_reuse, g_vc_waits, g_vc_big, g_vc_draws, g_vc_full,
            VC_VK ? "" : (snprintf(vc_rep_fence, sizeof vc_rep_fence, ", %llu fences made for a reuse", g_vc_fence_now), vc_rep_fence));
}

