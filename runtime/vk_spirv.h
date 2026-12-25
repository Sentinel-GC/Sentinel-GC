
#pragma once
#include <stddef.h>
#include <stdio.h>
#define SPV_MAX 64
typedef struct {
    int ubo_binding;
    unsigned ubo_size;
    int n_uniforms; struct { char name[32]; unsigned offset, stride; } uniform[SPV_MAX];

    int n_bindings; struct { char name[32]; int binding, count, texel_buffer; } bind[SPV_MAX];

} SpvReflect;
int spv_reflect(const unsigned *spv, size_t nwords, SpvReflect *r);
int spv_uniform_offset(const SpvReflect *r, const char *name);
int spv_uniform_stride(const SpvReflect *r, const char *name);
int spv_binding(const SpvReflect *r, const char *name);
