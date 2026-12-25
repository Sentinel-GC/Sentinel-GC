
















#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
typedef int16_t s16;
#include "sobj.h"

int spatial_start(int game_rate);
void spatial_stop(void);
void spatial_pause(int on);
int spatial_running(void);

#ifndef _WIN32
int spatial_start(int game_rate) { (void)game_rate; return -1; }
void spatial_stop(void) {}
void spatial_pause(int on) { (void)on; }
int spatial_running(void) { return 0; }
#else
#define COBJMACROS
#define INITGUID
#include <windows.h>
#include <initguid.h>
#include <mmdeviceapi.h>
#include <spatialaudioclient.h>

void hostaudio_pullx(s16 *out, s16 *x, int frames);
void hostaudio_pullxo(s16 *out, s16 *x, int frames);
extern volatile int g_sobj_ok;
void sp_gains(int az, int hq, int *g);
void dpl2_decode_n(const s16 *lr, int frames, s16 *out, int rate, int ch);
void dpl2_reset(int rate);
void sdsp_stereo(s16 *lr, int frames, int rate); void sdsp_levels(s16 *out, int frames, int ch, int rate);
void sdsp_side_gain(s16 *x, int count);


static const GUID SP_CLSID_MMDeviceEnumerator = {0xBCDE0395, 0xE52F, 0x467C, {0x8E, 0x3D, 0xC4, 0x57, 0x92, 0x91, 0x69, 0x2E}};
static const GUID SP_IID_IMMDeviceEnumerator = {0xA95664D2, 0x9614, 0x4F35, {0xA7, 0x46, 0xDE, 0x8D, 0xB6, 0x36, 0x17, 0xE6}};

#define NOBJ 12
static const AudioObjectType OBJ[NOBJ] = {
    AudioObjectType_FrontLeft, AudioObjectType_FrontRight, AudioObjectType_FrontCenter, AudioObjectType_LowFrequency,
    AudioObjectType_BackLeft, AudioObjectType_BackRight, AudioObjectType_SideLeft, AudioObjectType_SideRight,
    AudioObjectType_TopFrontLeft, AudioObjectType_TopFrontRight, AudioObjectType_TopBackLeft, AudioObjectType_TopBackRight};

static volatile LONG run, paused;
static HANDLE thr, started_ev;
static volatile LONG start_rc;
static int g_rate;


static double rs_pos;
#define NIN (NOBJ + SOBJ_N)
static float hist[4][NIN];
static int hpos[4][SOBJ_N];
static int dyn_max;

static void pull_frame(float *f, int *pos) {
    s16 st[2], x[SX_ALL], o[NOBJ];
    hostaudio_pullxo(st, x, 1); sdsp_stereo(st, 1, g_rate);
    for (int k = 0; k < SOBJ_N; k++) {
        s16 v = x[SX_BED + k]; sdsp_side_gain(&v, 1); f[NOBJ + k] = v / 32768.0f; pos[k] = x[SX_BED + SOBJ_N + k];
    }
    sdsp_side_gain(x, NOBJ);
    dpl2_decode_n(st, 1, o, g_rate, NOBJ);
    for (int c = 0; c < NOBJ; c++) {
        if (c == 3 || !x[c]) continue;
        int v = o[c] + x[c]; o[c] = (s16)(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
    }
    sdsp_levels(o, 1, NOBJ, g_rate);
    for (int c = 0; c < NOBJ; c++) f[c] = o[c] / 32768.0f;
}

static DWORD WINAPI spatial_thread(LPVOID arg) {
    (void)arg;
    HRESULT hr = CoInitializeEx(NULL, COINIT_MULTITHREADED);
    IMMDeviceEnumerator *en = NULL; IMMDevice *dev = NULL; ISpatialAudioClient *sac = NULL;
    ISpatialAudioObjectRenderStream *st = NULL; ISpatialAudioObject *obj[NOBJ] = {0};
    IAudioFormatEnumerator *fe = NULL; WAVEFORMATEX *fmt = NULL; HANDLE ev = NULL;
    const char *why = "";
    int rc = -1;
    if (FAILED(CoCreateInstance(&SP_CLSID_MMDeviceEnumerator, NULL, CLSCTX_ALL, &SP_IID_IMMDeviceEnumerator, (void **)&en))) { why = "no device enumerator"; goto fail; }
    if (FAILED(IMMDeviceEnumerator_GetDefaultAudioEndpoint(en, eRender, eConsole, &dev))) { why = "no default sound device"; goto fail; }
    if (FAILED(IMMDevice_Activate(dev, &IID_ISpatialAudioClient, CLSCTX_INPROC_SERVER, NULL, (void **)&sac))) { why = "Spatial Sound is off for this device"; goto fail; }
    AudioObjectType mask = AudioObjectType_None;
    if (FAILED(ISpatialAudioClient_GetNativeStaticObjectTypeMask(sac, &mask))) { why = "no static objects"; goto fail; }
    AudioObjectType want = AudioObjectType_None;
    for (int i = 0; i < NOBJ; i++) want |= OBJ[i];
    if ((mask & AudioObjectType_TopFrontLeft) == 0) { why = "the spatial format has no height speakers (turn on \"Dolby Atmos for home theater\")"; goto fail; }
    if (FAILED(ISpatialAudioClient_GetSupportedAudioObjectFormatEnumerator(sac, &fe)) || FAILED(IAudioFormatEnumerator_GetFormat(fe, 0, &fmt)) || !fmt) { why = "no object format"; goto fail; }
    if (fmt->nChannels != 1 || (fmt->wFormatTag != WAVE_FORMAT_IEEE_FLOAT && !(fmt->wFormatTag == WAVE_FORMAT_EXTENSIBLE && fmt->wBitsPerSample == 32))) { why = "object format is not 32-bit float mono"; goto fail; }
    ev = CreateEventW(NULL, FALSE, FALSE, NULL);
    SpatialAudioObjectRenderStreamActivationParams p;
    memset(&p, 0, sizeof p);
    UINT32 maxdyn = 0;
    { const char *e = getenv("OBJECTS"); if (!(e && e[0] == '0') && FAILED(ISpatialAudioClient_GetMaxDynamicObjectCount(sac, &maxdyn))) maxdyn = 0; }
    if (maxdyn > SOBJ_N) maxdyn = SOBJ_N;
    p.ObjectFormat = fmt; p.StaticObjectTypeMask = (AudioObjectType)(want & mask); p.MinDynamicObjectCount = 0;
    p.MaxDynamicObjectCount = maxdyn; p.Category = AudioCategory_GameEffects; p.EventHandle = ev; p.NotifyObject = NULL;
    PROPVARIANT pv; PropVariantInit(&pv);
    pv.vt = VT_BLOB; pv.blob.cbSize = sizeof p; pv.blob.pBlobData = (BYTE *)&p;
    if (FAILED(ISpatialAudioClient_ActivateSpatialAudioStream(sac, &pv, &IID_ISpatialAudioObjectRenderStream, (void **)&st))) {
        maxdyn = 0; p.MaxDynamicObjectCount = 0;
        if (FAILED(ISpatialAudioClient_ActivateSpatialAudioStream(sac, &pv, &IID_ISpatialAudioObjectRenderStream, (void **)&st))) { why = "could not open the spatial stream"; goto fail; }
    }
    dyn_max = (int)maxdyn;
    for (int i = 0; i < NOBJ; i++)
        if (mask & OBJ[i]) ISpatialAudioObjectRenderStream_ActivateSpatialAudioObject(st, OBJ[i], &obj[i]);
    if (FAILED(ISpatialAudioObjectRenderStream_Start(st))) { why = "could not start the spatial stream"; goto fail; }
    rc = 0;
    InterlockedExchange(&start_rc, 0); SetEvent(started_ev);
    fprintf(stderr, "[audio] 7.1.4 height sound through Windows Spatial Sound: %lu Hz float, game sound at %d Hz; %d moving sound objects%s\n",
            (unsigned long)fmt->nSamplesPerSec, g_rate, dyn_max, dyn_max ? "" : " (Windows gave none - effects placed in the bed)");
    double step = (double)g_rate / fmt->nSamplesPerSec;
    memset(hist, 0, sizeof hist); memset(hpos, 0, sizeof hpos); rs_pos = 0; dpl2_reset(g_rate);
    ISpatialAudioObject *dyn[SOBJ_N] = {0};
    unsigned long long dyn_made = 0, dyn_refused = 0, blocks = 0; int log_on = getenv("SPATIAL_LOG") && getenv("SPATIAL_LOG")[0] == '1';
    if (dyn_max) InterlockedExchange((volatile LONG *)&g_sobj_ok, 1);
    while (run) {
        if (WaitForSingleObject(ev, 200) != WAIT_OBJECT_0) continue;
        UINT32 avail = 0, frames = 0;
        if (FAILED(ISpatialAudioObjectRenderStream_BeginUpdatingAudioObjects(st, &avail, &frames))) break;
        BYTE *buf[NOBJ] = {0}; UINT32 len = 0;
        for (int i = 0; i < NOBJ; i++) if (obj[i]) ISpatialAudioObject_GetBuffer(obj[i], &buf[i], &len);

        static float blk[2048][NIN]; static int bpos[2048][SOBJ_N];
        if (frames > 2048) frames = 2048;
        for (UINT32 n = 0; n < frames; n++) {
            float *out = blk[n];
            if (paused) { memset(out, 0, sizeof blk[0]); memset(bpos[n], 0, sizeof bpos[0]); continue; }
            while (rs_pos >= 1.0) {
                memmove(hist[0], hist[1], sizeof hist[0] * 3); memmove(hpos[0], hpos[1], sizeof hpos[0] * 3);
                pull_frame(hist[3], hpos[3]); rs_pos -= 1.0;
            }
            double t = rs_pos;
            for (int c = 0; c < NIN; c++) {
                double y0 = hist[0][c], y1 = hist[1][c], y2 = hist[2][c], y3 = hist[3][c];
                out[c] = (float)(y1 + 0.5 * t * (y2 - y0 + t * (2 * y0 - 5 * y1 + 4 * y2 - y3 + t * (3 * (y1 - y2) + y3 - y0))));
            }
            memcpy(bpos[n], hpos[t < 0.5 ? 1 : 2], sizeof bpos[0]);
            rs_pos += step;
        }
        blocks++;
        for (int k = 0; k < SOBJ_N; k++) {
            int busy = 0, az = 0, el = 0; float pk = 0;
            for (UINT32 n = 0; n < frames; n++) {
                if (bpos[n][k] >= 500) { busy = 1; az = sobj_az(bpos[n][k]); el = sobj_el10(bpos[n][k]); }
                float a = fabsf(blk[n][NOBJ + k]); if (a > pk) pk = a;
            }
            if (!busy && pk == 0) {
                if (dyn[k]) { ISpatialAudioObject_SetEndOfStream(dyn[k], 0); ISpatialAudioObject_Release(dyn[k]); dyn[k] = NULL; }
                continue;
            }
            if (!dyn[k] && k < dyn_max && avail > 0) {
                if (SUCCEEDED(ISpatialAudioObjectRenderStream_ActivateSpatialAudioObject(st, AudioObjectType_Dynamic, &dyn[k]))) { dyn_made++; avail--; }
                else { dyn[k] = NULL; dyn_refused++; }
            }
            BYTE *ob = NULL; UINT32 ol = 0;
            if (dyn[k] && SUCCEEDED(ISpatialAudioObject_GetBuffer(dyn[k], &ob, &ol)) && ob) {
                float r = az * 0.017453293f, e = el * 0.17453293f;
                ISpatialAudioObject_SetPosition(dyn[k], 2.0f * cosf(e) * sinf(r), 2.0f * sinf(e), -2.0f * cosf(e) * cosf(r));
                ISpatialAudioObject_SetVolume(dyn[k], 1.0f);
                for (UINT32 n = 0; n < frames; n++) ((float *)ob)[n] = blk[n][NOBJ + k];
            } else {
                int g[NOBJ]; float se = sinf(el * 0.17453293f); sp_gains(az, (int)(se * se * 4096), g);
                for (int c = 0; c < NOBJ; c++) if (g[c]) for (UINT32 n = 0; n < frames; n++) blk[n][c] += blk[n][NOBJ + k] * g[c] / 32768.0f;
            }
        }
        for (UINT32 n = 0; n < frames; n++) for (int i = 0; i < NOBJ; i++) if (buf[i]) ((float *)buf[i])[n] = blk[n][i];
        ISpatialAudioObjectRenderStream_EndUpdatingAudioObjects(st);
        if (log_on && blocks % 100 == 0) {
            char d[200] = ""; int o = 0, nb = 0;
            for (int k = 0; k < SOBJ_N; k++) if (dyn[k]) { nb++; if (o < 180) o += snprintf(d + o, sizeof d - o, " %d/%d", sobj_az(bpos[frames ? frames - 1 : 0][k]), 10 * sobj_el10(bpos[frames ? frames - 1 : 0][k])); }
            fprintf(stderr, "[spatial] %d moving objects busy (direction/elevation:%s); made %llu, refused %llu\n", nb, d, dyn_made, dyn_refused);
        }
    }
    InterlockedExchange((volatile LONG *)&g_sobj_ok, 0);
    for (int k = 0; k < SOBJ_N; k++) if (dyn[k]) ISpatialAudioObject_Release(dyn[k]);
    if (dyn_max) fprintf(stderr, "[spatial] moving sound objects: %llu given out, %llu refused (sounds then went into the bed)\n", dyn_made, dyn_refused);
    ISpatialAudioObjectRenderStream_Stop(st);
fail:
    if (rc) { fprintf(stderr, "[audio] 7.1.4 height sound not available: %s - playing 7.1 instead\n", why); InterlockedExchange(&start_rc, -1); SetEvent(started_ev); }
    for (int i = 0; i < NOBJ; i++) if (obj[i]) ISpatialAudioObject_Release(obj[i]);
    if (st) ISpatialAudioObjectRenderStream_Release(st);
    if (fmt) {}
    if (fe) IAudioFormatEnumerator_Release(fe);
    if (sac) ISpatialAudioClient_Release(sac);
    if (dev) IMMDevice_Release(dev);
    if (en) IMMDeviceEnumerator_Release(en);
    if (ev) CloseHandle(ev);
    (void)hr; CoUninitialize();
    return 0;
}

int spatial_start(int game_rate) {
    if (thr) return 0;
    g_rate = game_rate > 0 ? game_rate : 32000;
    run = 1; paused = 0; start_rc = -1;
    started_ev = CreateEventW(NULL, TRUE, FALSE, NULL);
    thr = CreateThread(NULL, 0, spatial_thread, NULL, 0, NULL);
    if (!thr) { run = 0; return -1; }
    WaitForSingleObject(started_ev, 3000);
    if (start_rc != 0) { WaitForSingleObject(thr, 2000); CloseHandle(thr); thr = NULL; run = 0; return -1; }
    return 0;
}
void spatial_stop(void) {
    if (!thr) return;
    run = 0; WaitForSingleObject(thr, 2000); CloseHandle(thr); thr = NULL;
}
void spatial_pause(int on) { InterlockedExchange(&paused, on ? 1 : 0); }
int spatial_running(void) { return thr != NULL; }
#endif
