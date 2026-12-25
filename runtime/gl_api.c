
#include "gl_api.h"
#include <stdio.h>
#undef GL_ALIAS
#define GL_DEF(r, n, a) r (GLAPIENTRY *fn_##n) a;
GL_FUNCS(GL_DEF)
GL_FUNCS_OPT(GL_DEF)
#undef GL_DEF
unsigned long long g_gl_calls[GLI_COUNT];
#define GL_NAME(r, n, a) #n,
const char *const g_gl_names[GLI_COUNT] = { GL_FUNCS(GL_NAME) GL_FUNCS_OPT(GL_NAME) };
#undef GL_NAME
int (*g_gl_make_current)(int on);
int (*g_gl_shared_bind)(int on);
#include "gl_submit.inc"
#include "gl_rec.inc"
int gl_load(void *(*getproc)(const char *name)) {
    int missing = 0;
#define GL_GET(r, n, a) fn_##n = (r (GLAPIENTRY *) a)getproc(#n); if (!fn_##n) { fprintf(stderr, "[gl] missing %s\n", #n); missing++; }
    GL_FUNCS(GL_GET)
#undef GL_GET
#define GL_OPT(r, n, a) fn_##n = (r (GLAPIENTRY *) a)getproc(#n);
    GL_FUNCS_OPT(GL_OPT)
#undef GL_OPT
    return missing;
}
