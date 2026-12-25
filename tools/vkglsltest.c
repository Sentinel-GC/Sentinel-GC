


#include <stdio.h>
#include <stdlib.h>
#include "vk_spirv.h"
int vkglsl_compile(const char *, const char *, unsigned **, size_t *, unsigned **, size_t *, char *, size_t);
static char *rd(const char *p) {
    FILE *f = fopen(p, "rb"); if (!f) { perror(p); exit(2); }
    fseek(f, 0, SEEK_END); long n = ftell(f); rewind(f);
    char *b = malloc(n + 1); if (fread(b, 1, n, f) != (size_t)n) exit(2); b[n] = 0; fclose(f); return b;
}
int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: vkglsltest vs.glsl fs.glsl\n"); return 2; }
    unsigned *spv[2]; size_t n[2]; char err[8192];
    if (vkglsl_compile(rd(argv[1]), rd(argv[2]), &spv[0], &n[0], &spv[1], &n[1], err, sizeof err)) { printf("FAIL %s\n", err); return 1; }
    for (int s = 0; s < 2; s++) {
        SpvReflect r; if (spv_reflect(spv[s], n[s], &r)) { printf("FAIL reflect\n"); return 1; }
        printf("stage %s words %zu ubo %d size %u\n", s ? "fs" : "vs", n[s], r.ubo_binding, r.ubo_size);
        for (int i = 0; i < r.n_uniforms; i++) printf("u %s %u %u\n", r.uniform[i].name, r.uniform[i].offset, r.uniform[i].stride);
        for (int i = 0; i < r.n_bindings; i++) printf("b %s %d %d %d\n", r.bind[i].name, r.bind[i].binding, r.bind[i].count, r.bind[i].texel_buffer);
    }
    return 0;
}
