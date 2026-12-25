





#include <glslang/Public/ShaderLang.h>
#include <glslang/Public/ResourceLimits.h>
#include <SPIRV/GlslangToSpv.h>
#include <cstring>
#include <cstdlib>
#include <cstdio>
#include <string>
#include <vector>
#include <mutex>

static std::once_flag g_once;

extern "C" int vkglsl_compile(const char *vs_src, const char *fs_src, unsigned **vs_spv, size_t *vs_words,
                              unsigned **fs_spv, size_t *fs_words, char *err, size_t errlen) {
    std::call_once(g_once, [] { glslang::InitializeProcess(); });
    const EShMessages msg = (EShMessages)(EShMsgSpvRules | EShMsgVulkanRules);
    glslang::TShader vs(EShLangVertex), fs(EShLangFragment);
    glslang::TShader *sh[2] = {&vs, &fs};
    const char *src[2] = {vs_src, fs_src};
    for (int i = 0; i < 2; i++) {
        sh[i]->setStrings(&src[i], 1);
        sh[i]->setEnvInput(glslang::EShSourceGlsl, i ? EShLangFragment : EShLangVertex, glslang::EShClientVulkan, 100);
        sh[i]->setEnvClient(glslang::EShClientVulkan, glslang::EShTargetVulkan_1_1);
        sh[i]->setEnvTarget(glslang::EShTargetSpv, glslang::EShTargetSpv_1_3);
        sh[i]->setEnvInputVulkanRulesRelaxed();
        sh[i]->setAutoMapLocations(true);
        sh[i]->setAutoMapBindings(true);


        sh[i]->setShiftBinding(glslang::EResTexture, i ? 0 : 16);
        sh[i]->setShiftBinding(glslang::EResSampler, i ? 0 : 16);
        sh[i]->setShiftBinding(glslang::EResSsbo, i ? 0 : 16);
        sh[i]->setGlobalUniformBlockName("SentinelU");
        sh[i]->setGlobalUniformSet(0);
        sh[i]->setGlobalUniformBinding(0);
        if (!sh[i]->parse(GetDefaultResources(), 330, ECoreProfile, false, false, msg)) {
            snprintf(err, errlen, "%s shader: %s", i ? "fragment" : "vertex", sh[i]->getInfoLog());
            return -1;
        }
    }
    glslang::TProgram prog;
    prog.addShader(&vs); prog.addShader(&fs);
    if (!prog.link(msg) || !prog.mapIO()) { snprintf(err, errlen, "link: %s", prog.getInfoLog()); return -1; }
    std::vector<unsigned> out[2];
    glslang::SpvOptions opt; opt.disableOptimizer = true;
    glslang::GlslangToSpv(*prog.getIntermediate(EShLangVertex), out[0], &opt);
    glslang::GlslangToSpv(*prog.getIntermediate(EShLangFragment), out[1], &opt);
    unsigned **dst[2] = {vs_spv, fs_spv}; size_t *n[2] = {vs_words, fs_words};
    for (int i = 0; i < 2; i++) {
        *dst[i] = (unsigned *)malloc(out[i].size() * 4);
        if (!*dst[i]) return -1;
        memcpy(*dst[i], out[i].data(), out[i].size() * 4);
        *n[i] = out[i].size();
    }
    return 0;
}
