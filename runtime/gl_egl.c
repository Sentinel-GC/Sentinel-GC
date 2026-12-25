

#ifndef _WIN32
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include "gl_api.h"

typedef void *EGLDisplay, *EGLConfig, *EGLContext, *EGLSurface;
typedef int EGLint;
#define EGL_SURFACE_TYPE 0x3033
#define EGL_PBUFFER_BIT 0x0001
#define EGL_RENDERABLE_TYPE 0x3040
#define EGL_OPENGL_BIT 0x0008
#define EGL_RED_SIZE 0x3024
#define EGL_GREEN_SIZE 0x3023
#define EGL_BLUE_SIZE 0x3022
#define EGL_NONE 0x3038
#define EGL_OPENGL_API 0x30A2
#define EGL_CONTEXT_MAJOR_VERSION 0x3098
#define EGL_CONTEXT_MINOR_VERSION 0x30FB
#define EGL_CONTEXT_OPENGL_PROFILE_MASK 0x30FD
#define EGL_CONTEXT_OPENGL_CORE_PROFILE_BIT 0x0001
#define EGL_PLATFORM_SURFACELESS_MESA 0x31DD

static void *(*p_eglGetProcAddress)(const char *);
static void *getproc(const char *n) { return p_eglGetProcAddress(n); }

static EGLDisplay egl_dpy; static EGLContext egl_ctx, egl_ctx2; static void *egl_make, *egl_bindapi;
static int egl_make_current(int on) {
    if (!on) glFlush();
    return ((int (*)(EGLDisplay, EGLSurface, EGLSurface, EGLContext))egl_make)(egl_dpy, 0, 0, on ? egl_ctx : 0) ? 0 : -1;
}
static int egl_shared_bind(int on) {
    if (on) ((int (*)(EGLint))egl_bindapi)(EGL_OPENGL_API);
    return ((int (*)(EGLDisplay, EGLSurface, EGLSurface, EGLContext))egl_make)(egl_dpy, 0, 0, on ? egl_ctx2 : 0) ? 0 : -1;
}
int gl_context_create_headless(void) {
    void *lib = dlopen("libEGL.so.1", RTLD_NOW);
    if (!lib) { fprintf(stderr, "[gl] libEGL.so.1 not found\n"); return -1; }
#define LOAD(name) void *name = dlsym(lib, #name)
    LOAD(eglGetPlatformDisplay); LOAD(eglGetDisplay); LOAD(eglInitialize); LOAD(eglBindAPI); LOAD(eglChooseConfig);
    LOAD(eglCreateContext); LOAD(eglMakeCurrent);
    p_eglGetProcAddress = (void *(*)(const char *))dlsym(lib, "eglGetProcAddress");
    EGLDisplay dpy = 0;
    if (eglGetPlatformDisplay)
        dpy = ((EGLDisplay (*)(EGLint, void *, const intptr_t *))eglGetPlatformDisplay)(EGL_PLATFORM_SURFACELESS_MESA, 0, 0);
    if (!dpy) dpy = ((EGLDisplay (*)(void *))eglGetDisplay)(0);
    EGLint maj, min;
    if (!dpy || !((int (*)(EGLDisplay, EGLint *, EGLint *))eglInitialize)(dpy, &maj, &min)) {
        fprintf(stderr, "[gl] eglInitialize failed\n"); return -1;
    }
    ((int (*)(EGLint))eglBindAPI)(EGL_OPENGL_API);
    EGLint cattr[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_BIT, EGL_NONE};
    EGLConfig cfg; EGLint n = 0;
    if (!((int (*)(EGLDisplay, const EGLint *, EGLConfig *, EGLint, EGLint *))eglChooseConfig)(dpy, cattr, &cfg, 1, &n) || !n) {

        EGLint any[] = {EGL_RENDERABLE_TYPE, EGL_OPENGL_BIT, EGL_NONE};
        ((int (*)(EGLDisplay, const EGLint *, EGLConfig *, EGLint, EGLint *))eglChooseConfig)(dpy, any, &cfg, 1, &n);
        if (!n) cfg = 0;
    }
    EGLint xattr[] = {EGL_CONTEXT_MAJOR_VERSION, 3, EGL_CONTEXT_MINOR_VERSION, 3,
                      EGL_CONTEXT_OPENGL_PROFILE_MASK, EGL_CONTEXT_OPENGL_CORE_PROFILE_BIT, EGL_NONE};
    EGLContext ctx = ((EGLContext (*)(EGLDisplay, EGLConfig, EGLContext, const EGLint *))eglCreateContext)(dpy, cfg, 0, xattr);
    if (!ctx) { fprintf(stderr, "[gl] eglCreateContext (3.3 core) failed\n"); return -1; }
    if (!((int (*)(EGLDisplay, EGLSurface, EGLSurface, EGLContext))eglMakeCurrent)(dpy, 0, 0, ctx)) {
        fprintf(stderr, "[gl] eglMakeCurrent failed\n"); return -1;
    }
    if (gl_load(getproc)) return -1;
    egl_dpy = dpy; egl_ctx = ctx; egl_make = eglMakeCurrent; g_gl_make_current = egl_make_current; egl_bindapi = eglBindAPI;
    if (!getenv("GL_NOSHARED")) {
        egl_ctx2 = ((EGLContext (*)(EGLDisplay, EGLConfig, EGLContext, const EGLint *))eglCreateContext)(dpy, cfg, ctx, xattr);
        if (egl_ctx2) g_gl_shared_bind = egl_shared_bind;
    }
    fprintf(stderr, "[gl] EGL %d.%d, %s / %s\n", maj, min, (const char *)glGetString(GL_RENDERER), (const char *)glGetString(GL_VERSION));
    return 0;
}
#endif
