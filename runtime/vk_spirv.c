


#include "vk_spirv.h"
#include <string.h>
#include <stdlib.h>

enum { OpTypeInt = 21, OpTypeFloat = 22, OpTypeVector = 23, OpTypeMatrix = 24, DecArrayStride = 6, OpName = 5, OpMemberName = 6, OpTypeImage = 25, OpTypeSampledImage = 27, OpTypeArray = 28, OpConstant = 43, OpTypeStruct = 30, OpTypePointer = 32, OpVariable = 59, OpDecorate = 71, OpMemberDecorate = 72,
       DecBlock = 2, DecBinding = 33, DecDescriptorSet = 34, DecOffset = 35, DimBuffer = 5, SCUniform = 2, SCUniformConstant = 0, SCStorageBuffer = 12 };

static const char *str_at(const unsigned *w, unsigned nw, unsigned *len) {
    const char *s = (const char *)w; size_t max = nw * 4, l = strnlen(s, max); *len = (unsigned)l; return s;
}

int spv_reflect(const unsigned *spv, size_t nwords, SpvReflect *r) {
    memset(r, 0, sizeof *r); r->ubo_binding = -1;
    if (nwords < 5 || spv[0] != 0x07230203) return -1;

    unsigned bound = spv[3];
    const char **name = calloc(bound, sizeof *name);
    int *binding = malloc(bound * sizeof *binding), *block = calloc(bound, sizeof *block);
    unsigned *ptr_to = calloc(bound, sizeof *ptr_to), *ptr_sc = calloc(bound, sizeof *ptr_sc);
    unsigned *arr_of = calloc(bound, sizeof *arr_of), *arr_len = calloc(bound, sizeof *arr_len), *cval = calloc(bound, sizeof *cval);
    unsigned *si_img = calloc(bound, sizeof *si_img), *img_dim = calloc(bound, sizeof *img_dim);
    if (!name || !binding || !block || !ptr_to || !ptr_sc || !arr_of || !arr_len || !cval || !si_img || !img_dim) return -1;
    for (unsigned i = 0; i < bound; i++) binding[i] = -1;
    unsigned *tsize = calloc(bound, sizeof *tsize), *astride = calloc(bound, sizeof *astride), *mtype = calloc(4096, sizeof *mtype);
    struct { unsigned id, member, off; const char *nm; } *mem = calloc(4096, sizeof *mem); int nm = 0;
    struct { unsigned type, id; } var[256]; int nv = 0;
    for (size_t i = 5; i < nwords;) {
        unsigned op = spv[i] & 0xFFFF, wc = spv[i] >> 16; if (!wc) break;
        const unsigned *a = spv + i + 1;
        unsigned len;
        if (op == OpName && a[0] < bound) name[a[0]] = str_at(a + 1, wc - 2, &len);
        else if (op == OpMemberName && nm < 4096) {
            int k = -1; for (int j = 0; j < nm; j++) if (mem[j].id == a[0] && mem[j].member == a[1]) k = j;
            if (k < 0) { k = nm++; mem[k].id = a[0]; mem[k].member = a[1]; mem[k].off = ~0u; }
            mem[k].nm = str_at(a + 2, wc - 3, &len);
        } else if (op == OpMemberDecorate && a[2] == DecOffset && nm < 4096) {
            int k = -1; for (int j = 0; j < nm; j++) if (mem[j].id == a[0] && mem[j].member == a[1]) k = j;
            if (k < 0) { k = nm++; mem[k].id = a[0]; mem[k].member = a[1]; mem[k].nm = 0; }
            mem[k].off = a[3];
        } else if (op == OpDecorate && a[0] < bound) {
            if (a[1] == DecBinding) binding[a[0]] = (int)a[2];
            else if (a[1] == DecArrayStride) astride[a[0]] = a[2];
            else if (a[1] == DecBlock) block[a[0]] = 1;
        } else if (op == OpTypePointer && a[0] < bound) { ptr_to[a[0]] = a[2]; ptr_sc[a[0]] = a[1]; }
        else if ((op == OpTypeInt || op == OpTypeFloat) && a[0] < bound) tsize[a[0]] = a[1] / 8;
        else if (op == OpTypeVector && a[0] < bound && a[1] < bound) tsize[a[0]] = tsize[a[1]] * a[2];
        else if (op == OpTypeMatrix && a[0] < bound) tsize[a[0]] = 16 * a[2];
        else if (op == OpTypeStruct && a[0] < bound) for (unsigned m = 0; m + 2 < wc; m++) {
            int k = -1; for (int j = 0; j < nm; j++) if (mem[j].id == a[0] && mem[j].member == m) k = j;
            if (k >= 0) mtype[k] = a[1 + m];
        }
        else if (op == OpConstant && wc >= 4 && a[1] < bound) cval[a[1]] = a[2];
        else if (op == OpTypeArray && a[0] < bound) { arr_of[a[0]] = a[1]; arr_len[a[0]] = a[2] < bound ? cval[a[2]] : 1;
                                                     tsize[a[0]] = (astride[a[0]] ? astride[a[0]] : (a[1] < bound ? tsize[a[1]] : 0)) * arr_len[a[0]]; }
        else if (op == OpTypeSampledImage && a[0] < bound) si_img[a[0]] = a[1];
        else if (op == OpTypeImage && a[0] < bound) img_dim[a[0]] = a[2];
        else if (op == OpVariable && nv < 256 && a[1] < bound) { var[nv].type = a[0]; var[nv].id = a[1]; nv++; }
        i += wc;
    }

    for (int v = 0; v < nv; v++) {
        unsigned pt = var[v].type, st = pt < bound ? ptr_to[pt] : 0;
        if (pt < bound && ptr_sc[pt] == SCUniform && st && st < bound && block[st]) {
            r->ubo_binding = binding[var[v].id];
            for (int j = 0; j < nm; j++) if (mem[j].id == st && mem[j].nm && r->n_uniforms < SPV_MAX) {
                snprintf(r->uniform[r->n_uniforms].name, sizeof r->uniform[0].name, "%s", mem[j].nm);
                r->uniform[r->n_uniforms].offset = mem[j].off;
                r->uniform[r->n_uniforms].stride = mtype[j] && mtype[j] < bound ? astride[mtype[j]] : 0;
                r->n_uniforms++;
                unsigned sz = mtype[j] && mtype[j] < bound && tsize[mtype[j]] ? tsize[mtype[j]] : 16;
                if (mem[j].off + sz > r->ubo_size) r->ubo_size = mem[j].off + sz;
            }
        } else if (pt < bound && (ptr_sc[pt] == SCUniformConstant || ptr_sc[pt] == SCStorageBuffer) && name[var[v].id] && r->n_bindings < SPV_MAX) {
            snprintf(r->bind[r->n_bindings].name, sizeof r->bind[0].name, "%s", name[var[v].id]);
            r->bind[r->n_bindings].binding = binding[var[v].id];
            unsigned t = st, n = 1; if (t && t < bound && arr_of[t]) { n = arr_len[t]; t = arr_of[t]; }
            unsigned im = t && t < bound && si_img[t] ? si_img[t] : t;
            r->bind[r->n_bindings].count = (int)n;
            r->bind[r->n_bindings].texel_buffer = im && im < bound && img_dim[im] == DimBuffer;
            r->n_bindings++;
        }
    }
    free(name); free(binding); free(block); free(ptr_to); free(ptr_sc); free(mem);
    free(arr_of); free(arr_len); free(cval); free(si_img); free(img_dim); free(tsize); free(astride); free(mtype);
    return 0;
}

int spv_uniform_offset(const SpvReflect *r, const char *name) {
    for (int i = 0; i < r->n_uniforms; i++) if (!strcmp(r->uniform[i].name, name)) return (int)r->uniform[i].offset;
    return -1;
}
int spv_uniform_stride(const SpvReflect *r, const char *name) {
    for (int i = 0; i < r->n_uniforms; i++) if (!strcmp(r->uniform[i].name, name)) return (int)r->uniform[i].stride;
    return 0;
}
int spv_binding(const SpvReflect *r, const char *name) {
    for (int i = 0; i < r->n_bindings; i++) if (!strcmp(r->bind[i].name, name)) return r->bind[i].binding;
    return -1;
}
